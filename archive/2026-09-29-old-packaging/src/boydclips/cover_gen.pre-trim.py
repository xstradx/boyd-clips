"""Thumbnails generated from real hearing frames: the Moore recipe, behind a spend gate.

Every cover Nathan loved was image-model generation from a real hearing frame
plus a style reference - recipe
`out/review/2026-09-21_Moore-final-package/evidence/thumbnail-prompts.md`,
approved cover `assets/reference/short_cover_moore.png`. The local compositor
that replaced it was rejected 2026-09-24 ("you ruined those short thumbnails")
and has been removed; this module is the only thumbnail route.

Decided 2026-09-28 and encoded here: the red arrow goes on the A (Audit)
thumbnail ONLY - B, C and the Short cover carry none; the Short cover puts the
DEFENDANT on top and Judge Boyd on the bottom.

SUPERSEDED for the long-form 2026-09-29 (spec/SPEC.md section 5, R64/R65): the
long-form A/B/C are now three different LOOKS from tools/package_case.py (A two
faces in the winner style, B the defendant alone, C a different style), not one
base image with text swaps and an arrow. The landscape steps below remain only
for packages already on disk; the Short cover step is still this route.

Three steps, and only the middle one spends anything:

  prepare()        the daily/case run. Picks the frame with the existing frame
                   prep (thumbnail.prepare_packaging_frames - native pixels, no
                   upscaling), writes the prompts, the copy, the inputs and
                   their hashes, and a PENDING record. Generates NOTHING.
  generate()       only from `boyd thumbs ... --approve`. Runs the plan through
                   a pluggable runner (Codex CLI by default, FakeRunner in
                   tests), QCs every image with tools/thumb_direct.py's checks,
                   resizes to delivery size and writes one receipt per image.
  record_review()  `boyd thumbs ... --reviewed`: Nathan's full-size and
                   phone-size look, bound to the exact bytes. Approval and
                   publish refuse without it.

The plan for a full pair is five images:

  A_base  composite: real frame + Audit the Court style ref, A copy, no arrow
  B       text-only edit of A_base -> B copy          (the A/B/C test stays matched)
  C       text-only edit of A_base -> C copy
  A       arrow-only edit of A_base: the red arrow on the defendant, added LAST
  cover   composite: real frame + the Shorts style refs, defendant top, no arrow
"""
from __future__ import annotations

import copy as _copy
import hashlib
import json
import logging
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFilter, ImageOps

log = logging.getLogger("boydclips.cover_gen")

ROOT = Path(__file__).resolve().parents[2]

MODE = "generated-from-frames-2026-09-28-v1"
PENDING = "generation_pending"
GENERATED = "generated"
PENDING_TYPE = "boyd-thumbnail-generation-pending-v1"
RECEIPT_TYPE = "boyd-thumbnail-generation-receipt-v1"
REVIEW_TYPE = "boyd-thumbnail-visual-review-v1"
RECIPE = "out/review/2026-09-21_Moore-final-package/evidence/thumbnail-prompts.md"
APPROVED_COVER = "assets/reference/short_cover_moore.png"
THUMBS = "thumbs"
LANDSCAPE = (1280, 720)
COVER = (1080, 1920)
STEP_ORDER = ("A_base", "B", "C", "A", "cover")
EDITS_OF_BASE = ("B", "C", "A")
FINAL_NAMES = {"A": "A.jpg", "B": "B.jpg", "C": "C.jpg", "cover": "short_cover.jpg"}
COVER_LAYOUT = "defendant_top_boyd_bottom"

DEFAULTS: dict[str, Any] = {
    # codex_cli: `codex exec` with the built-in image tool (tools/thumb_direct.run_codex).
    "runner": "codex_cli",
    # The model `codex exec -m` receives. null = the Codex CLI's own default.
    # Deliberately NOT packaging.thumbnail.direct.model: that key names the
    # Claude brain (claude-opus-5-5), which `codex exec -m` would reject.
    "codex_model": None,
    "effort": "medium",
    "timeout_s": 900,
    # One approval covers at most this many generated images (5 = a full pair).
    "max_images_per_approval": 5,
    # The landscape ref has Boyd's head blurred out: the unmasked one showed
    # her in red glasses from another hearing and the model copied that face
    # (crowbar A_base: SFace 0.673 to the hearing crop, 0.688 to the ref).
    "style_refs": {
        "landscape": ["assets/reference/style_audit_the_court_no_boyd.jpg"],
        "short": ["docs/reference/SHORTS-THUMBNAIL-REFERENCE-2026-09-19.png",
                  "docs/reference/SHORTS-THUMBNAIL-REFERENCE-2026-09-19-B.png"],
    },
    # Moore recipe: A/B/C text in the lower 22 %. NATHAN_RULES R33 says top of
    # frame - an open question for Nathan, so it is a setting, not a decision.
    "text_band": "lower",
    # Moore recipe: red circle around the defendant on the cover. Not decided
    # on 2026-09-28 (only the arrow was) - a setting, reported as open.
    "cover_circle": True,
    "min_size": {"landscape": [1280, 720], "cover": [900, 1600]},
    "aspect_tolerance": 0.02,
    # Attachments are staged no larger than this; a 1920x1080 frame passes whole.
    "stage_max_side": 2048,
    # Arrow presence: the largest vivid-red blob (hue) an edit ADDED to A_base,
    # as a fraction of a 320x180 feed-size frame.
    "arrow_min_frac": 0.002,
    "arrow_absent_max_frac": 0.0008,
    # thumb_direct QC (advisory; the human review decides).
    # SFace cosine to the hearing crop. Approved Moore set: Boyd 0.878-0.908,
    # defendant 0.802-0.827; crowbar A/B/C Boyd (copied from the style ref)
    # 0.670-0.688. Was 0.55, which passed the copied face.
    "identity_min": 0.70,
    # boyd_from_source: generated Boyd must look more like the hearing crop
    # than like the style reference's Boyd by this SFace margin (crowbar:
    # A_base -0.015 copied the ref; cover +0.369 came from the hearing).
    "boyd_source_margin": 0.10,
    "style_boyd_ref": "assets/reference/style_audit_the_court.jpg",
    "ocr_min_recall": 0.6,
    "text_margin_frac": 0.02,
    "text_min_height_frac": 0.05,
    "max_text_face_overlap": 0.10,
    "max_edit_face_diff": 14.0,
}


class CoverGenError(ValueError):
    """A generation package is incomplete, stale, over budget or unreviewed."""


# ---------------------------------------------------------------- small helpers


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CoverGenError(f"not readable JSON: {path}") from exc
    if not isinstance(data, dict):
        raise CoverGenError(f"not a JSON object: {path}")
    return data


def _resolve(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def settings(tcfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """DEFAULTS overlaid with `packaging.thumbnail.generate`."""
    s = _copy.deepcopy(DEFAULTS)
    given = dict(((tcfg or {}).get("generate") or {}))
    for key, value in given.items():
        if isinstance(value, dict) and isinstance(s.get(key), dict):
            s[key] = {**s[key], **value}
        else:
            s[key] = value
    return s


def configured_settings() -> dict[str, Any]:
    from .config import load_config
    return settings(load_config().get("packaging.thumbnail", {}) or {})


def model_label(s: dict[str, Any]) -> str:
    if s.get("runner") == "codex_cli":
        return f"codex_cli:{s.get('codex_model') or 'codex-default'}"
    return str(s.get("runner"))


# ---------------------------------------------------------------- copy


def require_cover_text(text: Any) -> str:
    """The Short cover stamp: 1-5 words, checked BEFORE any render or frame grab."""
    words = str(text or "").split()
    if not 1 <= len(words) <= 5:
        raise CoverGenError(f"Short cover text must be 1-5 words, got {len(words)}: {text!r}")
    return " ".join(words).upper()


def package_copy(pkg: dict[str, Any], *, landscape: bool = True) -> dict[str, Any]:
    """The copy each image carries, read from the package (never rewritten here).

    A = Boyd's spoken line (the A pair's thumbnail_text), B = B_thumb, C = C_banner
    (locked_packaging puts the brain-written B_thumb/C_banner into the B/C pairs),
    cover = short_cover_text (B_thumb when present).
    """
    out: dict[str, Any] = {"cover": {"text": require_cover_text(pkg.get("short_cover_text"))}}
    if landscape:
        from . import locked_packaging
        pairs = locked_packaging.validate(pkg)
        for label in "ABC":
            pair = pairs[label]
            out[label] = {"text": pair["thumbnail_text"], "title": pair["title"],
                          "yellow": pair["thumbnail_yellow"],
                          "yellow_words": list(pair["thumbnail_yellow_words"]),
                          "quoted": label == "A"}
    return out


def _display(text: str) -> str:
    """The words as printed: a sentence-final period is dropped (Moore printed
    REPORTING IS SO EASY, not REPORTING IS SO EASY.). Words never change."""
    text = " ".join(str(text).split())
    return text[:-1] if text.endswith(".") and not text.endswith("..") else text


def _colour_phrase(text: str, yellow_words: list[str]) -> str:
    wanted = {_display(w).upper() for w in yellow_words}
    tokens = _display(text).split()
    yellow = [t for t in tokens if t.upper() in wanted]
    white = [t for t in tokens if t.upper() not in wanted]
    if not yellow:
        return "all white"
    if not white:
        return "all bright yellow"
    return f"white {' '.join(white)}, bright yellow {' '.join(yellow)}"


def _width_share(text: str) -> int:
    """Moore: 8 MONTHS (8 chars) ~65 % of the width, DIDN'T REPORT (13) ~85 %."""
    return max(55, min(90, 65 + (len(text) - 8) * 4))


def cover_lines(text: str) -> tuple[list[str], list[str]]:
    """Two compact lines balanced by length (Moore: REPORTING / IS SO EASY) and
    the words printed red (Moore: SO EASY - the back half)."""
    tokens = text.split()
    if len(tokens) == 1:
        return [text], tokens
    best = min(range(1, len(tokens)),
               key=lambda i: abs(len(" ".join(tokens[:i])) - len(" ".join(tokens[i:]))))
    lines = [" ".join(tokens[:best]), " ".join(tokens[best:])]
    return lines, tokens[len(tokens) - max(1, len(tokens) // 2):]


# ---------------------------------------------------------------- templates


def _n(inputs: list[dict[str, Any]], role: str, nth: int = 0) -> int:
    hits = [i for i, row in enumerate(inputs, 1) if row["role"] == role]
    return hits[nth]


def _style_numbers(inputs: list[dict[str, Any]]) -> str:
    nums = [str(i) for i, row in enumerate(inputs, 1) if row["role"] == "style_ref"]
    return nums[0] if len(nums) == 1 else ", ".join(nums[:-1]) + " and " + nums[-1]


def _band(s: dict[str, Any]) -> str:
    """Where the words go. Nathan 2026-09-28 on top vs bottom: "depends" -
    so `auto` lets the image decide, never over a face."""
    band = s.get("text_band", "auto")
    if band == "lower":
        return "the lower 22% under both faces"
    if band == "top":
        return "the top 22% above both faces"
    return ("whichever horizontal band - the top 22% or the lower 22% - has open space "
            "and keeps every letter off both faces (use the lower band when both are open)")


STYLE_FREEDOM = (" Style note: placement, size, colour split and treatment above are the house "
                 "defaults - if a different choice clearly makes THIS image stronger and more "
                 "clickable, make it. Never change: the real people's likeness and expressions, "
                 "the exact words, text never over a face, no invented props or events.")


def _faces_rule(frames: dict[str, Any], src: int) -> str:
    """Faces come from the hearing only, with the look the frame search picked
    (Boyd mid-sentence facing the lens, the defendant fitting the title)."""
    look = (frames.get("expression") or {}).get("defendant_profile")
    why = f" Boyd's frame was picked mid-sentence facing the camera, the defendant's for looking {look}:" if look else ""
    return (f"Faces, brows, mouths and gaze come ONLY from input {src}, never a style reference.{why} "
            f"{'keep' if look else 'Keep'} them exactly, never softened to neutral.")


def prompt_a_base(copy: dict[str, Any], inputs: list[dict[str, Any]], frames: dict[str, Any],
                  s: dict[str, Any]) -> str:
    a = copy["A"]
    shown = f'"{_display(a["text"])}"' if a.get("quoted") else _display(a["text"])
    quote_rule = "Include quotation marks as shown. " if a.get("quoted") else ""
    return f"""Use case: compositing / identity-preserve.
Create one finished YouTube long-form thumbnail, exact 16:9 landscape, 1920x1080. Input {_n(inputs, 'source_frame')} is the actual hearing frame and is the ONLY source for the people and court. Input {_n(inputs, 'style_ref')} is STYLE ONLY: an Audit the Court thumbnail, for photographic treatment and typography; never copy its people, words, arrow or layout marks. Input {_n(inputs, 'identity_defendant')} is an unaltered crop of input {_n(inputs, 'source_frame')} showing the defendant (the {frames['defendant_side']} Zoom panel); input {_n(inputs, 'identity_boyd')} is an unaltered crop of input {_n(inputs, 'source_frame')} showing Judge Stephanie Boyd. They only identify who is who.
Recompose tight authentic closeups from input {_n(inputs, 'source_frame')}: the defendant on the left; Judge Stephanie Boyd, in her black robe, on the right; heads level. Only these two people; exclude attorneys, officers and background bystanders. {_faces_rule(frames, _n(inputs, 'source_frame'))} Keep each person's exact photographic likeness, age, skin, hair and clothing; no AI beautification. Crop their actual photographs and modestly clarify exposure; natural colour, no pale or blue skin, no harsh white on faces. Both heads large, fully visible with breathing room, no hard crop through an arm. Honest courtroom photographic background from their original panels, clean edge-to-edge composition, no black letterbox, no Zoom/name labels, no bright green border.
Keep eyes and mouths clear. Put the following EXACT text in ONE horizontal line in {_band(s)}: {shown}. {quote_rule}Bold heavy sans-serif, {_colour_phrase(a['text'], a['yellow_words'])}, thick black outline and subtle black separation like the style reference. Large phone-readable text, at least 6% margin. No other words, no icons, no arrow, no circle, no watermark, no invented bars or props."""


def prompt_text_edit(label: str, copy: dict[str, Any], s: dict[str, Any]) -> str:
    item = copy[label]
    return f"""Use case: text-localization, exact text-only edit.
Edit the supplied finished landscape thumbnail (input 1). Preserve the entire photograph, the two people's identities, expressions, positions, clothing, backgrounds, color, lighting, crop, and all image details exactly. Do not redraw the faces. Keep exact 16:9 landscape.
Remove the existing quotation and replace it with exactly: {_display(item['text'])}
No quotation marks. One horizontal line, centered in the SAME text band, massive bold heavy sans-serif, {_colour_phrase(item['text'], item['yellow_words'])}, thick black outline and soft black separation matching the original style. The phrase should occupy about {_width_share(_display(item['text']))}% of the width, leaving a generous safe margin. Keep both faces fully clear. Do not add any other words, arrow, circle, logo or props. Text only change."""


def prompt_arrow(frames: dict[str, Any], s: dict[str, Any]) -> str:
    return """Use case: exact single-element edit.
Edit the supplied finished landscape thumbnail (input 1). Preserve the entire photograph, both people's identities, expressions, positions, clothing, backgrounds, color, lighting, crop, the existing text and all image details exactly. Do not redraw the faces or the text. Keep exact 16:9 landscape.
Add exactly ONE simple arrow, vivid red with a fine black edge like the arrow in the style reference (input 2), placed in open background and pointing at the defendant - the person on the LEFT. The arrow tip stops just short of him. The arrow never touches or covers any face, eye or mouth, and never covers the text. Change nothing else: no circle, no second arrow, no words, labels, logos or props."""


def prompt_cover(copy: dict[str, Any], inputs: list[dict[str, Any]], frames: dict[str, Any],
                 s: dict[str, Any]) -> str:
    text = _display(copy["cover"]["text"])
    lines, red = cover_lines(text)
    red_set = {w.upper() for w in red}
    white = [w for w in text.split() if w.upper() not in red_set]
    colour = (f"white {' '.join(white)}, vivid red {' '.join(red)}" if white
              else f"vivid red {' '.join(red)}")
    layout_lines = "TWO compact lines" if len(lines) == 2 else "ONE compact line"
    circle = (f"A vivid-red circle with a slightly thick clean stroke surrounds the defendant's head "
              f"and upper shoulders in the TOP half, not across his face. Circle stays fully inside the "
              f"image and clear of the text.\n") if s.get("cover_circle", True) else ""
    src = _n(inputs, "source_frame")
    one_sheet = sum(r['role'] == 'style_ref' for r in inputs) == 1
    sheets = (f"Input {_style_numbers(inputs)} is a sheet" if one_sheet
              else f"Inputs {_style_numbers(inputs)} are sheets")
    return f"""Use case: compositing / identity-preserve.
Create ONE finished vertical YouTube Shorts cover, exact 9:16 portrait, 1080x1920 or proportional high resolution. Input {src} is the real hearing and the ONLY source of people. {sheets} of saved Shorts cover STYLE references, not people or text to reuse. Input {_n(inputs, 'identity_defendant')} is an unaltered crop of input {src} showing the defendant (the {frames['defendant_side']} Zoom panel); input {_n(inputs, 'identity_boyd')} is an unaltered crop of input {src} showing Judge Stephanie Boyd. Output one cover only, no grid or user interface.
Layout: the defendant in a tight recognizable photographic head-and-shoulders crop in the TOP half; Judge Stephanie Boyd, in her black robe, in the BOTTOM half. Both centred, the same size. Exclude attorneys and all bystanders. {_faces_rule(frames, src)} Preserve their photographic likeness, hair, skin and clothing; no idealized portraits. Keep the source's honest softness, not AI-sharpened plastic texture.
Use each subject's real courtroom background, no invented furniture or prison bars. Large fully visible faces, both eyes and mouths clear. Source screenshot crops reassembled vertically, no black letterbox bars, Zoom branding, green outlines or name labels.
Place exactly this headline across the middle seam in {layout_lines}:
{chr(10).join(lines)}
Heavy uppercase bold sans serif, {colour}, thick black outline and modest black shadow. No quotation marks, no other words.
{circle}No arrow anywhere on the cover. No extra effects, badges, borders, logos or fake glowing skin. Compose with comfortable safe margins."""


# ---------------------------------------------------------------- preparation


def _identity_crop(tile_path: Path, face: Any, out: Path) -> dict[str, Any]:
    """Head-and-shoulders crop around the measured face, NATIVE pixels, never resized."""
    x, y, w, h = (float(v) for v in face)
    with Image.open(tile_path) as im:
        box = (max(0, round(x - 1.0 * w)), max(0, round(y - 0.8 * h)),
               min(im.width, round(x + 2.0 * w)), min(im.height, round(y + 2.6 * h)))
        crop = im.crop(box).convert("RGB")
    crop.save(out)
    return {"path": str(out.resolve()), "sha256": sha256(out), "box_in_tile": list(box),
            "size": list(crop.size), "face_px": [round(w), round(h)], "resized": False}


def _style_inputs(s: dict[str, Any], kind: str, dest: Path) -> list[dict[str, Any]]:
    rows = []
    for i, raw in enumerate(s["style_refs"].get(kind) or [], 1):
        src = _resolve(raw)
        if not src.is_file():
            raise CoverGenError(f"{kind} style reference is missing: {src}")
        target = dest / f"style_{kind}_{i}{src.suffix.lower()}"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        rows.append({"role": "style_ref", "path": str(target.resolve()), "sha256": sha256(target),
                     "origin": str(raw)})
    if not rows:
        raise CoverGenError(f"no {kind} style reference configured (packaging.thumbnail.generate.style_refs.{kind})")
    return rows


def _step(step: str, kind: str, label: str, orientation: str, arrow: bool,
          inputs: list[dict[str, Any]], brief: str, text: str, edit_of: str | None = None) -> dict[str, Any]:
    return {"step": step, "kind": kind, "label": label, "orientation": orientation, "arrow": arrow,
            "edit_of": edit_of, "inputs": inputs, "text": text,
            "prompt_file": f"prompts/{step}.txt", "prompt_sha256": _text_sha(brief), "_brief": brief,
            "native": f"native/{step}.png",
            "final": FINAL_NAMES.get(step)}


def prepare(source: Path, offset: float, case: dict[str, Any], pkg: dict[str, Any],
            review_dir: Path, tcfg: dict[str, Any] | None = None, *,
            landscape: bool = True, cover: bool = True,
            manifest_name: str = "manifest.json") -> dict[str, Any]:
    """Write the PENDING generation package. Calls no image model.

    The copy (including the <=4-word cover text) is validated before a single
    frame is extracted, so a bad package stops here, not after renders.
    """
    from . import thumbnail

    s = settings(tcfg)
    copy = package_copy(pkg, landscape=landscape)
    # Nathan 2026-09-28 on the crowbar set: "the only one i think would even
    # work is the 90 days in custdy one". A pair the click check left under
    # CLICK_MIN is not worth image credits: its step is BLOCKED in the plan
    # (the render and the other images carry on; --approve skips it).
    weak = [] if s.get("allow_weak_copy") else list((pkg.get("click_check") or {}).get("weak") or [])
    scores = (pkg.get("click_check") or {}).get("scores") or {}
    blocked = {k: f"click check {scores.get(k, {}).get('score')}: {scores.get(k, {}).get('reason')}"
               for k in weak}
    review_dir = Path(review_dir)
    thumbs = review_dir / THUMBS
    inputs_dir = thumbs / "inputs"
    style_land = _style_inputs(s, "landscape", inputs_dir) if landscape else []
    style_short = _style_inputs(s, "short", inputs_dir) if cover else []
    # The defendant's face should fit the titles (brain-chosen look); Boyd is
    # searched for mid-sentence facing the lens (2026-09-29).
    look_case = {**case, "defendant_look": pkg.get("defendant_look") or case.get("defendant_look"),
                 "look_headline": " ".join(p.get("title", "") for p in pkg.get("packaging_pairs") or [])}
    frames = thumbnail.prepare_packaging_frames(source, offset, look_case, inputs_dir, tcfg or {})
    source_frame = Path(frames["source_frame"])
    ident = {role: _identity_crop(Path(frames[role]), frames["faces"][role],
                                  inputs_dir / f"identity_{role}.png")
             for role in ("defendant", "boyd")}
    src_row = {"role": "source_frame", "path": str(source_frame.resolve()), "sha256": sha256(source_frame)}
    def_row = {"role": "identity_defendant", "path": ident["defendant"]["path"],
               "sha256": ident["defendant"]["sha256"]}
    boyd_row = {"role": "identity_boyd", "path": ident["boyd"]["path"], "sha256": ident["boyd"]["sha256"]}
    base_row = {"role": "edit_base", "step": "A_base"}

    steps: list[dict[str, Any]] = []
    if landscape:
        a_inputs = [src_row, style_land[0], def_row, boyd_row]
        steps.append(_step("A_base", "composite", "A", "landscape", False, a_inputs,
                           prompt_a_base(copy, a_inputs, frames, s) + STYLE_FREEDOM, copy["A"]["text"]))
        for label in "BC":
            steps.append(_step(label, "text_edit", label, "landscape", False, [dict(base_row)],
                               prompt_text_edit(label, copy, s), copy[label]["text"], edit_of="A_base"))
        steps.append(_step("A", "arrow_edit", "A", "landscape", True, [dict(base_row), style_land[0]],
                           prompt_arrow(frames, s), copy["A"]["text"], edit_of="A_base"))
    if cover:
        c_inputs = [src_row, *style_short, def_row, boyd_row]
        steps.append(_step("cover", "composite", "cover", "portrait", False, c_inputs,
                           prompt_cover(copy, c_inputs, frames, s) + STYLE_FREEDOM, copy["cover"]["text"]))
    if blocked:
        if all(label in blocked for label in "ABC"):
            blocked["A_base"] = "A, B and C are all blocked"
        for row in steps:
            if row["step"] in blocked:
                row["blocked"] = blocked[row["step"]]
        log.warning("  thumbnails: BLOCKED for weak copy (no credits spent on them): %s",
                    "; ".join(f"{k} - {v}" for k, v in blocked.items()))
    for row in steps:
        brief = row.pop("_brief")
        (thumbs / row["prompt_file"]).parent.mkdir(parents=True, exist_ok=True)
        (thumbs / row["prompt_file"]).write_text(brief, encoding="utf-8")

    manifest_path = (review_dir / manifest_name).resolve()
    approve = f'boyd thumbs --manifest "{manifest_path}" --approve'
    frame_record = {
        "source_frame": {"path": src_row["path"], "sha256": src_row["sha256"],
                         "size": frames.get("frame_size"), "video_s": frames.get("frame_video_s"),
                         "hearing_s": frames.get("frame_source_s"), "source_video": frames.get("source_video")},
        "identity_defendant": ident["defendant"], "identity_boyd": ident["boyd"],
        "tiles": frames.get("tiles"), "faces": frames.get("faces"),
        "subject_side": frames.get("subject_side"), "side_source": frames.get("side_source"),
        "defendant_side": frames.get("defendant_side"),
        "upscaled": False,
    }
    record = {
        "receipt_type": PENDING_TYPE, "status": PENDING, "mode": MODE, "created_at": _now(),
        "case_key": case.get("case_key"), "manifest_path": str(manifest_path),
        "recipe": RECIPE, "approved_cover": APPROVED_COVER,
        "rules": {"arrow": "A only (Nathan 2026-09-28: \"A only\"); B, C and the Short cover carry none",
                  "short_cover": "defendant top, Judge Boyd bottom (2026-09-28)",
                  "spend": "nothing is generated until `boyd thumbs ... --approve`"},
        "runner": s["runner"], "model": model_label(s),
        "estimated_images": sum(1 for row in steps if not row.get("blocked")), "approve_command": approve,
        "blocked": blocked,
        "frames": frame_record, "copy": copy,
        "settings": {"text_band": s.get("text_band"), "cover_circle": s.get("cover_circle")},
        "plan": steps,
    }
    pending_path = thumbs / "PENDING.json"
    _write_json(pending_path, record)
    _write_pending_md(thumbs / "PENDING.md", record)
    log.info("  thumbnails: generation PENDING (%d image(s) planned, nothing generated) -> %s",
             len(steps), pending_path)
    return {"record": record, "path": str(pending_path.resolve()), "sha256": sha256(pending_path)}


OLD_LANDSCAPE_NOTE = (
    "**OLD PACKAGING - not the answer for the long-form.** The A/B/C rows below are the pre-2026-09-29 "
    "route (one base image, text swaps, arrow on A). Long-form titles and thumbnails now come from the "
    "case-file method (spec/SPEC.md section 5): read PACKAGE.txt and approve with `boyd package DIR "
    "--approve`. Do not spend credits on these A/B/C rows unless Nathan asks for them.")


def _write_pending_md(path: Path, record: dict[str, Any]) -> None:
    # 2026-09-29 audit: this note is copied to the Desktop as THUMBNAILS-PENDING.md and
    # was the only thumbnail instruction Nathan saw next to PACKAGE.txt, offering a
    # 5-image approve for the superseded A/B/C as if it were the plan. Say so up front.
    old = any(row.get("orientation") == "landscape" for row in record.get("plan") or [])
    lines = ["# THUMBNAILS - GENERATION PENDING", "",
             *([OLD_LANDSCAPE_NOTE, ""] if old else []),
             "Nothing has been generated. Generation spends image credits and needs Nathan's approval.",
             "", f"Approve:  {record['approve_command']}",
             f"Images planned: {record['estimated_images']} ({record['model']})",
             f"Recipe: {record['recipe']}", "",
             f"Source frame: {record['frames']['source_frame']['path']} "
             f"(hearing t={record['frames']['source_frame'].get('hearing_s')}s, native, not upscaled)", "",
             "| step | kind | arrow | text | prompt |", "|---|---|---|---|---|"]
    for row in record["plan"]:
        text = f"BLOCKED ({row['blocked']}) {row['text']}" if row.get("blocked") else row["text"]
        lines.append(f"| {row['step']} | {row['kind']} | {'yes' if row['arrow'] else 'no'} | "
                     f"{text} | {row['prompt_file']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def pending_block(prepared: dict[str, Any], pkg: dict[str, Any]) -> dict[str, Any]:
    """The manifest's outputs.thumbnail while generation waits for approval."""
    record = prepared["record"]
    variants = {}
    from . import locked_packaging
    pairs = locked_packaging.validate(pkg)
    for label in "ABC":
        pair = pairs[label]
        variants[label] = {"title": pair["title"], "thumbnail_text": pair["thumbnail_text"],
                           "thumbnail_yellow": pair["thumbnail_yellow"],
                           "thumbnail_yellow_words": pair["thumbnail_yellow_words"],
                           "recipe": "arrow_edit" if label == "A" else "text_edit",
                           "arrow": label == "A"}
    return {"mode": MODE, "status": "candidate", "generation_status": PENDING, "complete": False, "review": "required",
            "pending_path": prepared["path"], "pending_sha256": prepared["sha256"],
            "recommended_pair": pkg.get("recommended_pair"),
            "file_path": None, "candidates": {}, "variants": variants,
            "approve_command": record["approve_command"],
            "estimated_images": record["estimated_images"],
            "images_generated_total": 0, "model_calls_used": 0}


def bind_cover(review_dir: Path, pkg: dict[str, Any], short_path: Path) -> dict[str, Any]:
    """The Short's vertical_thumbnail record while the cover waits for approval."""
    pending_path = Path(review_dir) / THUMBS / "PENDING.json"
    base = {"mode": MODE, "generation_status": PENDING, "file_path": None, "arrow": False,
            "layout": COVER_LAYOUT, "hook_text": pkg.get("short_cover_text"),
            "short_path": str(Path(short_path).resolve()),
            "short_sha256": sha256(Path(short_path)) if Path(short_path).is_file() else None}
    if not pending_path.is_file():
        return {**base, "blocker": "no prepared generation package: the frame prep did not run for this case"}
    record = _read_json(pending_path)
    if not any(row.get("step") == "cover" for row in record.get("plan") or []):
        return {**base, "blocker": "the prepared generation package has no cover step"}
    return {**base, "step": "cover", "pending_path": str(pending_path.resolve()),
            "pending_sha256": sha256(pending_path), "hook_text": record["copy"]["cover"]["text"],
            "approve_command": record.get("approve_command")}


# ---------------------------------------------------------------- pending checks


def check_pending(pending_path: str | Path, expected_sha: str | None = None) -> dict[str, Any]:
    """Prove a PENDING package can be generated exactly as recorded."""
    path = Path(pending_path)
    if not path.is_file():
        raise CoverGenError(f"thumbnail generation package is missing: {path}")
    if expected_sha and sha256(path) != expected_sha:
        raise CoverGenError("thumbnail generation package changed after it was recorded")
    record = _read_json(path)
    if record.get("receipt_type") != PENDING_TYPE or record.get("mode") != MODE:
        raise CoverGenError(f"not a thumbnail generation package: {path}")
    thumbs = path.parent
    plan = record.get("plan") or []
    steps = {row.get("step"): row for row in plan}
    if not steps:
        raise CoverGenError("thumbnail generation package has an empty plan")
    for step, row in steps.items():
        prompt = thumbs / str(row.get("prompt_file") or "")
        if not prompt.is_file():
            raise CoverGenError(f"prompt for {step} is missing: {prompt}")
        if _text_sha(prompt.read_text(encoding="utf-8")) != row.get("prompt_sha256"):
            raise CoverGenError(f"prompt for {step} changed after it was recorded")
        roles = [item.get("role") for item in row.get("inputs") or []]
        for item in row.get("inputs") or []:
            if item.get("role") == "edit_base":
                if item.get("step") not in steps:
                    raise CoverGenError(f"{step} edits {item.get('step')}, which is not in the plan")
                continue
            file = Path(str(item.get("path") or ""))
            if not file.is_file():
                raise CoverGenError(f"{step} input {item.get('role')} is missing: {file}")
            if sha256(file) != item.get("sha256"):
                raise CoverGenError(f"{step} input {item.get('role')} changed after it was recorded")
        if row.get("kind") == "composite":
            for role in ("source_frame", "style_ref", "identity_defendant", "identity_boyd"):
                if role not in roles:
                    raise CoverGenError(f"{step} composite has no {role} input")
        _require_step_shape(step, row)
    cover = (record.get("copy") or {}).get("cover") or {}
    if "cover" in steps:
        require_cover_text(cover.get("text"))
    return record


def _require_step_shape(step: str, row: dict[str, Any]) -> None:
    """Arrow on A only; B and C are text-only edits of A_base; A is an arrow-only edit."""
    kind, arrow, edit_of = row.get("kind"), row.get("arrow"), row.get("edit_of")
    expected = {"A_base": ("composite", False, None), "B": ("text_edit", False, "A_base"),
                "C": ("text_edit", False, "A_base"), "A": ("arrow_edit", True, "A_base"),
                "cover": ("composite", False, None)}
    if step not in expected:
        raise CoverGenError(f"unknown generation step {step!r}")
    if (kind, bool(arrow), edit_of) != expected[step]:
        raise CoverGenError(
            f"step {step} is {kind}/arrow={arrow}/edit_of={edit_of}; the rule is "
            f"{expected[step][0]}/arrow={expected[step][1]}/edit_of={expected[step][2]} "
            "(arrow on A only; B and C are text-only edits of A)")


# ---------------------------------------------------------------- runners


GEN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["file", "images_generated_total", "notes"],
    "properties": {"file": {"type": "string"}, "images_generated_total": {"type": "integer"},
                   "notes": {"type": "string"}},
}


@dataclass
class Job:
    step: str
    kind: str
    orientation: str
    brief: str
    text: str
    inputs: list[tuple[str, Path]]
    out_name: str
    arrow: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class CodexRunner:
    """One `codex exec` session per image through tools/thumb_direct.run_codex.

    The session is told to call the built-in image tool exactly once with the
    attachments as reference/input images, save the PNG, and report JSON. This
    is the only object in the pipeline that can spend image credits, and only
    generate() - reachable from `boyd thumbs --approve` - constructs it.
    """
    name = "codex_cli"

    def __init__(self, s: dict[str, Any]):
        self.s = s
        self.model = model_label(s)

    def prompt(self, job: Job) -> str:
        legend = "\n".join(f"  input {i}: {label} ({Path(p).name})" for i, (label, p) in enumerate(job.inputs, 1))
        edit = (" Input 1 is the finished image being edited: start from it, not from a blank canvas."
                if job.kind != "composite" else "")
        return f"""You are generating ONE image for the Texas Trial Tracker YouTube channel (Judge Stephanie Boyd, 187th District Court). Use the built-in image_gen tool exactly ONCE.
Attached input images, in order:
{legend}
Pass them to the image tool as reference/input images (referenced_image_paths) in exactly that order.{edit} Follow the brief below: its words, people and facts exactly; style as its style note allows.
After the tool returns, copy the generated PNG to ./{job.out_name} in the current working directory with one shell command. Do not resize, crop, recompress or edit it.
Reply ONLY with the JSON object the output schema requires: file (the file name you saved), images_generated_total (how many images the image tool produced in this session), notes (one line).

BRIEF
{job.brief}
"""

    def generate(self, job: Job, workdir: Path) -> dict[str, Any]:
        td = _thumb_direct()
        workdir.mkdir(parents=True, exist_ok=True)
        schema = workdir / "generation_schema.json"
        schema.write_text(json.dumps(GEN_SCHEMA), encoding="utf-8")
        cfg = {"model": self.s.get("codex_model"), "effort": self.s.get("effort", "medium"),
               "timeout_s": self.s.get("timeout_s", 900),
               "stage_max_side": self.s.get("stage_max_side", 2048)}
        attachments = [(f"input_{i}_{label}", Path(p)) for i, (label, p) in enumerate(job.inputs, 1)]
        prompt = self.prompt(job)
        data = td.run_codex(prompt, attachments, workdir, cfg, schema=schema)
        return {"file": workdir / str(data.get("file") or job.out_name),
                "images_generated_total": int(data.get("images_generated_total") or 0),
                "notes": data.get("notes"), "log": data.get("_log"),
                "runner_prompt_sha256": _text_sha(prompt)}


class FakeRunner:
    """Deterministic stand-in for tests and dry runs. Spends nothing.

    Composites fit the source frame to the model's native size (1672x941 /
    941x1672, what image_gen returned for Moore) and paint the copy; text edits
    repaint only the text band of their base; the arrow edit paints a red arrow
    in the top-left open area.
    """
    name = "fake"
    model = "fake-image-model"

    def __init__(self, native_landscape=(1672, 941), native_portrait=(941, 1672),
                 extra_arrow_on: tuple[str, ...] = ()):
        self.native = {"landscape": native_landscape, "portrait": native_portrait}
        self.extra_arrow_on = set(extra_arrow_on)
        self.calls: list[Job] = []

    @staticmethod
    def _band(im: Image.Image, text: str) -> None:
        d = ImageDraw.Draw(im)
        w, h = im.size
        top = int(h * 0.80)
        d.rectangle((0, top, w, h), fill=(12, 12, 14))
        d.text((int(w * 0.08), top + int(h * 0.05)), text, fill=(255, 255, 255))

    @staticmethod
    def _arrow(im: Image.Image) -> None:
        w, h = im.size
        d = ImageDraw.Draw(im)
        pts = [(0.05 * w, 0.10 * h), (0.16 * w, 0.10 * h), (0.16 * w, 0.06 * h),
               (0.24 * w, 0.14 * h), (0.16 * w, 0.22 * h), (0.16 * w, 0.18 * h), (0.05 * w, 0.18 * h)]
        d.polygon(pts, fill=(235, 20, 20), outline=(0, 0, 0))

    def generate(self, job: Job, workdir: Path) -> dict[str, Any]:
        self.calls.append(job)
        workdir.mkdir(parents=True, exist_ok=True)
        size = self.native[job.orientation]
        with Image.open(job.inputs[0][1]) as raw:
            base = raw.convert("RGB")
        if job.kind == "composite":
            im = ImageOps.fit(base, size)
            self._band(im, job.text)
        else:
            im = base.resize(size) if base.size != size else base.copy()
            if job.kind == "text_edit":
                self._band(im, job.text)
            elif job.kind == "arrow_edit":
                self._arrow(im)
        if job.step in self.extra_arrow_on:
            self._arrow(im)
        out = workdir / job.out_name
        im.save(out)
        return {"file": out, "images_generated_total": 1, "notes": "fake runner - no model call",
                "log": None, "runner_prompt_sha256": _text_sha(job.brief)}


def make_runner(s: dict[str, Any]):
    kind = str(s.get("runner") or "codex_cli")
    if kind == "codex_cli":
        return CodexRunner(s)
    if kind == "fake":
        return FakeRunner()
    raise CoverGenError(f"unknown thumbnail generation runner {kind!r}")


def _thumb_direct():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import thumb_direct  # noqa: E402
    return thumb_direct


# ---------------------------------------------------------------- measurement


def check_geometry(path: Path, orientation: str, s: dict[str, Any] | None = None) -> list[int]:
    """Aspect ratio (16:9 landscape, 9:16 cover) within tolerance, and a minimum size."""
    s = s or DEFAULTS
    with Image.open(path) as im:
        w, h = im.size
    want = 16 / 9 if orientation == "landscape" else 9 / 16
    if abs((w / h) / want - 1) > float(s.get("aspect_tolerance", 0.02)):
        raise CoverGenError(f"{Path(path).name} is {w}x{h}; {orientation} needs "
                            f"{'16:9' if orientation == 'landscape' else '9:16'}")
    mw, mh = (s.get("min_size") or DEFAULTS["min_size"])["landscape" if orientation == "landscape" else "cover"]
    if w < int(mw) or h < int(mh):
        raise CoverGenError(f"{Path(path).name} is {w}x{h}, below the {mw}x{mh} minimum")
    return [w, h]


def normalize(src: Path, dst: Path, size: tuple[int, int]) -> dict[str, Any]:
    """The model's native image -> exact delivery size, JPEG q95 under 2 MB.

    Off-aspect input is centre-cropped first (thumb_direct.normalize_to_1280,
    generalised to the 9:16 cover)."""
    with Image.open(src) as raw:
        im = raw.convert("RGB")
    w, h = im.size
    note = f"{w}x{h}"
    target = size[0] / size[1]
    if abs((w / h) / target - 1) > 0.02:
        if w / h > target:
            nw = int(round(h * target)); x0 = (w - nw) // 2; im = im.crop((x0, 0, x0 + nw, h))
        else:
            nh = int(round(w / target)); y0 = (h - nh) // 2; im = im.crop((0, y0, w, y0 + nh))
        note += " centre-cropped"
    im = im.resize(size, Image.Resampling.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    quality = 95
    while True:
        im.save(dst, "JPEG", quality=quality, subsampling=0, optimize=True)
        if dst.stat().st_size <= 2_000_000 or quality <= 80:
            break
        quality -= 3
    return {"path": str(dst.resolve()), "sha256": sha256(dst), "size": list(size),
            "from": note, "jpeg_quality": quality, "bytes": dst.stat().st_size}


def _red(arr):
    """Vivid arrow red by HUE, not by channel thresholds.

    Measured on the approved Moore set: a channel rule (r>190, g<80, b<80)
    fires on the orange jail shirt (195,65,20 - hue ~15 deg) whenever an edit
    re-renders it, and called Moore's arrow-free B an arrow. Hue within ~8 deg
    of pure red at high saturation and value does not."""
    import cv2
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV_FULL).astype(int)      # hue 0-255
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h <= 6) | (h >= 249)) & (s >= 170) & (v >= 140)


def arrow_measure(image: Path, base: Path) -> dict[str, Any]:
    """The red mark an edit ADDED to its base, at 320x180 (feed size).

    Red already in the base is dilated out first, so this measures what the
    edit drew. `largest_blob_frac` (one connected red shape) is what readiness
    reads: an arrow is one blob; re-render speckle is not. Controls, measured:
    Moore B and C vs A (no arrow) 0.0000; the Audit the Court style
    reference's arrow 0.0037."""
    import cv2
    import numpy as np
    size = (320, 180)
    with Image.open(image) as a, Image.open(base) as b:
        a_arr = np.asarray(a.convert("RGB").resize(size))
        b_arr = np.asarray(b.convert("RGB").resize(size))
    base_red = Image.fromarray((_red(b_arr) * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))
    added = _red(a_arr) & ~(np.asarray(base_red) > 0)
    n, _lab, stats, _ = cv2.connectedComponentsWithStats(added.astype(np.uint8), 8)
    largest = int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
    return {"added_red_frac": round(float(added.mean()), 5),
            "largest_blob_frac": round(largest / float(added.size), 5), "grid": list(size)}


_FACE_WORDS = r"(?:face|faces|expression|expressions|identity|likeness|features)"
_NOTE_BAD = (
    re.compile(r"\b" + _FACE_WORDS + r"\b[^.;]{0,60}?\b(?:differ(?:s|ed|ent)?|changed|altered|lost|"
               r"not (?:preserved|kept|match(?:ed)?|the same))\b", re.I),
    re.compile(r"(?<!not )(?<!n't )(?<!never )\b(?:changed|altered|redrew|redrawn)\b[^.;]{0,40}?\b"
               + _FACE_WORDS + r"\b", re.I),
)


def runner_note_problem(notes: Any) -> str | None:
    """The runner's own words when it reports a face/expression/identity that
    differs from the source (crowbar A_base: "Boyd's expression differs from
    the source" sat in runner_notes while every gate passed)."""
    text = str(notes or "")
    for pattern in _NOTE_BAD:
        hit = pattern.search(text)
        if hit:
            return hit.group(0)
    return None


def quality_checks(step: str, final: Path, ctx: dict[str, Any], s: dict[str, Any]) -> dict[str, Any]:
    """tools/thumb_direct.py's checks, applied to one generated image.

    Advisory evidence for Nathan's review, never a silent pass: face identity
    against the unaltered source crops, OCR of the exact copy at feed size, type
    over a face, edit fidelity of the faces against A_base, and the layout rule
    (defendant left / Boyd right; cover: defendant top / Boyd bottom)."""
    import cv2
    import numpy as np
    td = _thumb_direct()
    gates: list[dict[str, Any]] = []

    def gate(name: str, ok: bool, detail: str) -> None:
        gates.append({"gate": name, "ok": bool(ok), "detail": detail})

    bgr = cv2.imread(str(final))
    h, w = bgr.shape[:2]
    report: dict[str, Any] = {"step": step, "file": str(final)}
    tg = td.text_geometry(bgr, {"text_margin_frac": s["text_margin_frac"]})
    report["text_geometry"] = tg
    gate("text_present", tg.get("found", False), "bright outlined type found" if tg.get("found") else "none found")
    gate("text_inside_frame", tg.get("found", False) and not tg.get("touches_margin", True),
         f"bbox {tg.get('bbox')}")
    gate("text_size", tg.get("height_frac", 0) >= float(s["text_min_height_frac"]),
         f"tallest block {tg.get('height_frac', 0):.1%} of height")
    words = td.ocr_words(bgr, 336)
    report["ocr_336"] = words
    expected = td._norm_tokens(str(ctx.get("text", "")))
    recovered = td.recovered_copy_words(expected, [t for t, _ in words])
    recall = len(recovered) / len(expected) if expected else 0.0
    gate("text_readable_336", recall >= float(s["ocr_min_recall"]),
         f"OCR recovered {recall:.0%} of {expected!r}")
    critical = [i for i, wd in enumerate(expected)
                if wd in {"not", "no", "never", "without"} or wd.endswith("n't") or any(c.isdigit() for c in wd)]
    gate("critical_copy_words_visible", all(i in recovered for i in critical),
         "negations and numbers recovered" if all(i in recovered for i in critical)
         else f"missing {[expected[i] for i in critical if i not in recovered]}")
    style_boyd = _resolve(s["style_boyd_ref"]) if s.get("style_boyd_ref") else None
    fi = td.faces_and_identity(bgr, ctx.get("refs") or {}, {"identity_min": s["identity_min"]},
                               others={"boyd": style_boyd} if style_boyd else None)
    report["faces"] = fi
    faces = fi.get("faces", [])
    gate("faces_found", len(faces) >= 2, f"{len(faces)} large face(s)")
    gate("faces_not_cut", all(not f["cut_by_frame"] for f in faces), "no large face cut by the frame")
    best: dict[str, dict[str, Any]] = {}
    for f in faces:
        if f.get("match") and f["cosine"] > best.get(f["match"], {}).get("cosine", -1):
            best[f["match"]] = f
    for who in ("defendant", "boyd"):
        cos = best.get(who, {}).get("cosine", 0.0)
        gate(f"identity_{who}", cos >= float(s["identity_min"]), f"SFace cosine {cos:.2f}")
    if style_boyd:
        cos = best.get("boyd", {}).get("cosine", 0.0)
        other = best.get("boyd", {}).get("cosine_other", {}).get("boyd")
        margin = None if other is None else cos - other
        gate("boyd_from_source", margin is not None and margin >= float(s["boyd_source_margin"]),
             "no Boyd to compare" if margin is None else
             f"hearing {cos:.3f} - style-ref Boyd {other:.3f} = {margin:+.3f} (min {s['boyd_source_margin']})")
    bad_note = runner_note_problem(ctx.get("runner_notes"))
    gate("runner_notes_clean", not bad_note, f"runner said: {bad_note}" if bad_note else "no face/identity warning")
    if "defendant" in best and "boyd" in best:
        d, b = best["defendant"]["box"], best["boyd"]["box"]
        if ctx.get("orientation") == "portrait":
            gate("layout_defendant_top", d[1] < b[1], f"defendant y={d[1]}, Boyd y={b[1]}")
        else:
            gate("layout_defendant_left", d[0] < b[0], f"defendant x={d[0]}, Boyd x={b[0]}")
    if tg.get("found") and faces:
        overlap = td.text_face_overlap(tg, faces)
        gate("text_clear_of_faces", overlap < float(s["max_text_face_overlap"]), f"overlap {overlap:.0%}")
    base = ctx.get("base_final")
    if base and Path(base).is_file():
        base_bgr = cv2.resize(cv2.imread(str(base)), (w, h))
        diffs = []
        for f in (td.faces_and_identity(base_bgr, {}, {"identity_min": 0}).get("faces") or []):
            x, y, fw, fh = f["box"]
            a = bgr[max(0, y):y + fh, max(0, x):x + fw].astype("int16")
            b2 = base_bgr[max(0, y):y + fh, max(0, x):x + fw].astype("int16")
            if a.size:
                diffs.append(float(np.abs(a - b2).mean()))
        worst = max(diffs) if diffs else 999.0
        gate("edit_keeps_faces", worst <= float(s["max_edit_face_diff"]),
             f"worst face mean-abs diff vs A_base {worst:.1f} (max {s['max_edit_face_diff']})")
    report["gates"] = gates
    report["ok"] = all(g["ok"] for g in gates)
    return report


# ---------------------------------------------------------------- generation


def _plan_order(record: dict[str, Any], only: list[str] | None, thumbs: Path) -> list[str]:
    blocked = {row["step"] for row in record["plan"] if row.get("blocked")}
    steps = [row["step"] for row in record["plan"]]
    if not only:
        return [s for s in STEP_ORDER if s in steps and s not in blocked]
    if blocked & {("cover" if i.lower() in ("cover", "short") else i.upper() if i.lower() != "a_base" else "A_base")
                  for i in only}:
        raise CoverGenError(f"{sorted(blocked)} failed the click check and are blocked; rewrite the copy first")
    wanted = set()
    for item in only:
        key = "cover" if item.lower() in ("cover", "short") else item.upper() if item.lower() != "a_base" else "A_base"
        if key not in steps:
            raise CoverGenError(f"{item!r} is not in this package's plan {steps}")
        wanted.add(key)
    if "A_base" in wanted:          # the edits are of A_base: a new base means new edits
        wanted |= {s for s in EDITS_OF_BASE if s in steps}
    if wanted & set(EDITS_OF_BASE) and "A_base" not in wanted:
        receipt = thumbs / "receipts" / "A_base.json"
        native = thumbs / "native" / "A_base.png"
        if not (receipt.is_file() and native.is_file()
                and _read_json(receipt).get("native", {}).get("sha256") == sha256(native)):
            raise CoverGenError("B, C and A are edits of A_base, which has not been generated; include A_base")
    return [s for s in STEP_ORDER if s in wanted]


def generate(pending_path: str | Path, runner, *, max_images: int, only: list[str] | None = None,
             qc: Callable[..., dict[str, Any]] | None = None,
             s: dict[str, Any] | None = None) -> dict[str, Any]:
    """Generate the approved package. The ONLY function that calls a runner.

    Refuses before any call when the plan needs more images than the approval
    allows. Every call is logged before it starts, so an interrupted run still
    shows what may have been spent."""
    s = s or configured_settings()
    pending_path = Path(pending_path)
    record = check_pending(pending_path)
    thumbs = pending_path.parent
    review_dir = thumbs.parent
    steps = {row["step"]: row for row in record["plan"]}
    order = _plan_order(record, only, thumbs)
    if len(order) > int(max_images):
        raise CoverGenError(f"this approval covers {max_images} image(s); the plan needs {len(order)} ({order})")
    qc = qc or quality_checks
    ledger_path = thumbs / "generation_log.json"
    ledger = _read_json(ledger_path) if ledger_path.is_file() else {"calls": []}
    images_total = calls = 0
    receipts: dict[str, str] = {}
    refs = {"defendant": Path(record["frames"]["identity_defendant"]["path"]),
            "boyd": Path(record["frames"]["identity_boyd"]["path"])}
    for step in order:
        row = steps[step]
        brief = (thumbs / row["prompt_file"]).read_text(encoding="utf-8")
        job_inputs: list[tuple[str, Path]] = []
        edit_base = None
        for item in row["inputs"]:
            if item["role"] == "edit_base":
                base_native = thumbs / "native" / f"{item['step']}.png"
                if not base_native.is_file():
                    raise CoverGenError(f"{step} needs {item['step']} first")
                edit_base = {"step": item["step"], "path": str(base_native.resolve()),
                             "sha256": sha256(base_native)}
                job_inputs.append(("edit_base", base_native))
            else:
                job_inputs.append((item["role"], Path(item["path"])))
        job = Job(step=step, kind=row["kind"], orientation=row["orientation"], brief=brief,
                  text=row["text"], inputs=job_inputs, out_name=f"{step}.png", arrow=bool(row["arrow"]))
        entry = {"step": step, "runner": runner.name, "model": runner.model, "started_at": _now(),
                 "status": "in_flight"}
        ledger["calls"].append(entry)
        _write_json(ledger_path, ledger)
        result = runner.generate(job, thumbs / "work" / step)
        used = int(result.get("images_generated_total") or 0)
        images_total += used
        calls += 1
        entry.update(status="returned", images_generated_total=used, finished_at=_now(),
                     log=str(result.get("log")) if result.get("log") else None)
        _write_json(ledger_path, ledger)
        produced = Path(result["file"])
        if not produced.is_file():
            raise CoverGenError(f"runner reported {produced} for {step}, but no file exists")
        native = thumbs / row["native"]
        native.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(produced) as im:
            im.convert("RGB").save(native, "PNG")
        orientation = row["orientation"]
        geometry_error = None
        try:
            native_size = check_geometry(native, orientation, s)
        except CoverGenError as exc:
            geometry_error = str(exc)
            with Image.open(native) as im:
                native_size = list(im.size)
        size = LANDSCAPE if orientation == "landscape" else COVER
        final_name = row.get("final") or f"thumbs/native/{step}_{size[0]}.jpg"
        output = normalize(native, review_dir / final_name, size)
        measure = None
        if step in EDITS_OF_BASE and edit_base:
            measure = arrow_measure(Path(output["path"]), Path(edit_base["path"]))
        base_final = review_dir / THUMBS / "native" / f"A_base_{LANDSCAPE[0]}.jpg" if step in EDITS_OF_BASE else None
        ctx = {"text": row["text"], "refs": refs, "orientation": orientation,
               "base_final": str(base_final) if base_final else None, "runner_notes": result.get("notes")}
        try:
            qc_report = qc(step, Path(output["path"]), ctx, s)
        except Exception as exc:  # noqa: BLE001 - QC is evidence; its absence is recorded, not hidden
            qc_report = {"ok": False, "gates": [{"gate": "qc_ran", "ok": False, "detail": str(exc)}]}
        inputs_rec = [dict(item) if item["role"] != "edit_base" else {**edit_base, "role": "edit_base"}
                      for item in row["inputs"]]
        receipt = {
            "receipt_type": RECEIPT_TYPE, "mode": MODE, "step": step, "label": row["label"],
            "kind": row["kind"], "orientation": orientation, "arrow": bool(row["arrow"]),
            "prompt": brief, "prompt_sha256": _text_sha(brief), "prompt_file": row["prompt_file"],
            "runner_prompt_sha256": result.get("runner_prompt_sha256"),
            "runner": runner.name, "model": runner.model,
            "inputs": inputs_rec,
            "source_frame": next((i for i in inputs_rec if i["role"] == "source_frame"), None),
            "style_refs": [i for i in inputs_rec if i["role"] == "style_ref"],
            "edit_base": edit_base,
            "copy": {"text": row["text"]},
            "native": {"path": str(native.resolve()), "sha256": sha256(native), "size": native_size,
                       "geometry_error": geometry_error},
            "output": output if row.get("final") else None,
            "preview": output if not row.get("final") else None,
            "arrow_measure": measure,
            "qc": qc_report,
            "images_generated_total": used, "runner_notes": result.get("notes"),
            "runner_log": str(result.get("log")) if result.get("log") else None,
            "pending_sha256": sha256(pending_path), "generated_at": _now(),
        }
        receipt_path = thumbs / "receipts" / f"{step}.json"
        _write_json(receipt_path, receipt)
        receipts[step] = str(receipt_path.resolve())
        if images_total > int(max_images):
            raise CoverGenError(f"the runner reported {images_total} image(s), over the approved {max_images}; "
                                "stopped - reconcile generation_log.json before any rerun")
    summary = {"mode": MODE, "pending_path": str(pending_path.resolve()), "steps": order,
               "receipts": receipts, "images_generated_total": images_total, "model_calls_used": calls,
               "runner": runner.name, "model": runner.model, "generated_at": _now()}
    all_receipts = {p.stem: str(p.resolve()) for p in sorted((thumbs / "receipts").glob("*.json"))}
    summary["all_receipts"] = all_receipts
    summary["qc_failures"] = {step: [g["gate"] for g in (_read_json(Path(p)).get("qc") or {}).get("gates", [])
                                     if not g.get("ok")]
                              for step, p in all_receipts.items()}
    sheet = review_sheet(review_dir)
    summary["review_sheet"] = str(sheet) if sheet else None
    _write_json(thumbs / "GENERATED.json", summary)
    return summary


def review_sheet(review_dir: Path) -> Path | None:
    """Each image at review size and feed size, its title under it, and every
    failing QC gate and runner note - cropped to what it holds."""
    import textwrap
    from PIL import ImageFont
    review_dir = Path(review_dir)
    finals = {k: review_dir / v for k, v in FINAL_NAMES.items() if (review_dir / v).is_file()}
    if not finals:
        return None
    thumbs = review_dir / THUMBS
    copy = (_read_json(thumbs / "PENDING.json").get("copy") or {}) if (thumbs / "PENDING.json").is_file() else {}
    font = ImageFont.load_default(size=16)
    cols = [(k, (640, 360)) for k in "ABC" if k in finals] + ([("cover", (405, 720))] if "cover" in finals else [])
    sheet = Image.new("RGB", (sum(size[0] + 10 for _k, size in cols), 2400), "black")
    d = ImageDraw.Draw(sheet)
    x = bottom = 0
    for key, (w, h) in cols:
        title = (copy.get(key) or {}).get("title") or ""
        head = f"{key}: {title}" if title else ("Short cover" if key == "cover" else key)
        lines = [(t, "white") for t in textwrap.wrap(head, w // 9)]
        # A/B/C are edits of A_base: its failures and notes are listed under A.
        for step in (["A_base", key] if key == "A" else [key]):
            receipt = thumbs / "receipts" / f"{step}.json"
            rec = _read_json(receipt) if receipt.is_file() else {}
            tag = f"{step} " if step != key else ""
            lines += [(t, (255, 90, 90)) for g in (rec.get("qc") or {}).get("gates", []) if not g.get("ok")
                      for t in textwrap.wrap(f"FAIL {tag}{g['gate']}: {g.get('detail', '')}", w // 9)]
            if rec.get("runner_notes"):
                lines += [(t, (170, 170, 170)) for t in textwrap.wrap(f"{tag}runner: {rec['runner_notes']}", w // 9)]
        with Image.open(finals[key]) as im:
            rgb = im.convert("RGB")
            sheet.paste(rgb.resize((w, h)), (x, 4))
            y = h + 10
            if key != "cover":
                sheet.paste(rgb.resize((168, 94)), (x, y))
                d.text((x + 176, y + 38), "feed size", fill=(170, 170, 170), font=font)
                y += 100
        for text, colour in lines:
            d.text((x + 2, y), text, fill=colour, font=font)
            y += 20
        bottom = max(bottom, y + 6)
        x += w + 10
    out = thumbs / "review_sheet.jpg"
    sheet.crop((0, 0, sheet.width, bottom)).save(out, quality=90)
    return out


# ---------------------------------------------------------------- manifest binding


def _find_pending(data: dict[str, Any]) -> tuple[str | None, str | None]:
    outputs = data.get("outputs") or {}
    for block in ((outputs.get("thumbnail") or {}), ((outputs.get("short") or {}).get("vertical_thumbnail") or {}),
                  (outputs.get("short_cover") or {})):
        if isinstance(block, dict) and block.get("mode") == MODE and block.get("pending_path"):
            return block["pending_path"], block.get("pending_sha256")
    return None, None


def approve_and_generate(manifest_path: Path, runner, *, max_images: int, only: list[str] | None = None,
                         qc: Callable[..., dict[str, Any]] | None = None,
                         s: dict[str, Any] | None = None) -> dict[str, Any]:
    """`boyd thumbs --approve`: generate this manifest's package and bind the results."""
    manifest_path = Path(manifest_path)
    data = _read_json(manifest_path)
    pending, expected = _find_pending(data)
    if not pending:
        raise CoverGenError(f"{manifest_path} has no pending thumbnail generation package")
    check_pending(pending, expected)
    summary = generate(pending, runner, max_images=max_images, only=only, qc=qc, s=s)
    apply_generation(manifest_path, summary)
    return summary


def apply_generation(manifest_path: Path, summary: dict[str, Any]) -> dict[str, Any]:
    manifest_path = Path(manifest_path)
    data = _read_json(manifest_path)
    outputs = data.setdefault("outputs", {})
    receipts = {k: _read_json(Path(v)) for k, v in (summary.get("all_receipts") or {}).items()}
    block = outputs.get("thumbnail")
    if isinstance(block, dict) and block.get("mode") == MODE:
        have = {k for k in "ABC" if k in receipts}
        if have:
            candidates = {k: receipts[k]["output"]["path"] for k in sorted(have)}
            for k in have:
                block["variants"][k].update(receipt_path=summary["all_receipts"][k],
                                            sha256=receipts[k]["output"]["sha256"],
                                            arrow=receipts[k]["arrow"])
            complete = have == set("ABC") and "A_base" in receipts
            block.update(generation_status=GENERATED if complete else PENDING, complete=complete,
                         candidates=candidates,
                         file_path=candidates.get(block.get("recommended_pair") or "", None),
                         base_receipt_path=summary["all_receipts"].get("A_base"),
                         generation_path=str((Path(summary["pending_path"]).parent / "GENERATED.json").resolve()),
                         runner=summary["runner"], model=summary["model"], visual_review=None,
                         images_generated_total=int(block.get("images_generated_total") or 0)
                         + int(summary["images_generated_total"]),
                         model_calls_used=int(block.get("model_calls_used") or 0)
                         + int(summary["model_calls_used"]))
    if "cover" in receipts:
        rec = receipts["cover"]
        short = outputs.get("short") or {}
        short_path = Path(str(short.get("file_path") or ""))
        vertical = {
            "mode": MODE, "generation_status": GENERATED, "step": "cover",
            "file_path": rec["output"]["path"], "sha256": rec["output"]["sha256"],
            "width": rec["output"]["size"][0], "height": rec["output"]["size"][1],
            "receipt_path": summary["all_receipts"]["cover"], "hook_text": rec["copy"]["text"],
            "arrow": False, "layout": COVER_LAYOUT,
            "pending_path": summary["pending_path"], "pending_sha256": rec["pending_sha256"],
            "short_path": str(short_path.resolve()) if short.get("file_path") else None,
            "short_sha256": sha256(short_path) if short_path.is_file() else None,
            "runner": rec["runner"], "model": rec["model"], "visual_review": None,
        }
        if short:
            short["vertical_thumbnail"] = vertical
            short["vertical_thumbnail_required"] = True
        if "short_cover" in outputs:
            outputs["short_cover"] = vertical
    _write_json(manifest_path, data)
    if isinstance(outputs.get("thumbnail"), dict) and outputs.get("short"):
        from . import readiness
        try:
            readiness.stamp_manifest(manifest_path)
        except readiness.ReadinessError as exc:
            log.warning("  thumbnails: manifest re-stamp incomplete: %s", exc)
    return data


# ---------------------------------------------------------------- readiness checks


def _receipt(path: Any, step: str) -> dict[str, Any]:
    if not path:
        raise CoverGenError(f"generated {step} has no receipt")
    rec = _read_json(Path(str(path)))
    if rec.get("receipt_type") != RECEIPT_TYPE or rec.get("step") != step:
        raise CoverGenError(f"{path} is not the generation receipt for {step}")
    if _text_sha(str(rec.get("prompt") or "")) != rec.get("prompt_sha256") or not rec.get("prompt"):
        raise CoverGenError(f"{step} receipt prompt does not match its hash")
    if not rec.get("model") or not rec.get("runner"):
        raise CoverGenError(f"{step} receipt does not name its runner and model")
    for item in rec.get("inputs") or []:
        if not item.get("sha256"):
            raise CoverGenError(f"{step} receipt input {item.get('role')} has no hash")
    native = rec.get("native") or {}
    if not native.get("sha256") or not native.get("size"):
        raise CoverGenError(f"{step} receipt has no native output hash")
    try:
        _require_step_shape(step, {"kind": rec.get("kind"), "arrow": rec.get("arrow"),
                                   "edit_of": (rec.get("edit_base") or {}).get("step")})
    except CoverGenError:
        raise
    if rec.get("kind") == "composite":
        if not (rec.get("source_frame") or {}).get("sha256"):
            raise CoverGenError(f"{step} receipt records no source hearing frame")
        if not rec.get("style_refs"):
            raise CoverGenError(f"{step} receipt records no style reference")
    return rec


def verify_landscape(block: dict[str, Any], s: dict[str, Any] | None = None) -> dict[str, str]:
    """Generated A/B/C: receipts, the arrow rule, edit lineage, geometry, hashes."""
    s = s or configured_settings()
    if block.get("generation_status") != GENERATED or block.get("complete") is not True:
        raise CoverGenError("A/B/C thumbnails are not generated yet")
    candidates = block.get("candidates") or {}
    if set(candidates) != set("ABC"):
        raise CoverGenError("generated set needs A, B and C")
    base = _receipt(block.get("base_receipt_path"), "A_base")
    base_sha = base["native"]["sha256"]
    out: dict[str, str] = {}
    for label in "ABC":
        variant = (block.get("variants") or {}).get(label) or {}
        rec = _receipt(variant.get("receipt_path"), label)
        path = Path(str(candidates[label]))
        if not path.is_file():
            raise CoverGenError(f"thumbnail {label} is missing: {path}")
        digest = sha256(path)
        if digest != (rec.get("output") or {}).get("sha256") or digest != variant.get("sha256"):
            raise CoverGenError(f"thumbnail {label} is not the file its generation receipt recorded")
        if (rec.get("edit_base") or {}).get("sha256") != base_sha:
            raise CoverGenError(f"thumbnail {label} is not an edit of this set's A_base")
        if (rec.get("copy") or {}).get("text") != variant.get("thumbnail_text"):
            raise CoverGenError(f"thumbnail {label} was generated with different copy")
        check_geometry(path, "landscape", s)
        with Image.open(path) as im:
            if list(im.size) != list(LANDSCAPE):
                raise CoverGenError(f"thumbnail {label} is {im.size}, not the delivery size {LANDSCAPE}")
        frac = float((rec.get("arrow_measure") or {}).get("largest_blob_frac", -1))
        if label == "A" and frac < float(s["arrow_min_frac"]):
            raise CoverGenError(f"thumbnail A has no measurable red arrow ({frac:.4f} < {s['arrow_min_frac']})")
        if label in "BC" and not 0 <= frac <= float(s["arrow_absent_max_frac"]):
            raise CoverGenError(f"thumbnail {label} carries an arrow-like red mark ({frac:.4f}); arrow is A only")
        out[label] = str(path.resolve())
    if len({sha256(Path(p)) for p in out.values()}) != 3:
        raise CoverGenError("A/B/C must be three different images")
    return out


def verify_cover(vertical: dict[str, Any], short_path: Path | None, s: dict[str, Any] | None = None) -> None:
    s = s or configured_settings()
    if vertical.get("generation_status") != GENERATED:
        raise CoverGenError("the Short cover is not generated yet")
    rec = _receipt(vertical.get("receipt_path"), "cover")
    path = Path(str(vertical.get("file_path") or ""))
    if not path.is_file():
        raise CoverGenError(f"Short cover is missing: {path}")
    digest = sha256(path)
    if digest != (rec.get("output") or {}).get("sha256") or digest != vertical.get("sha256"):
        raise CoverGenError("Short cover is not the file its generation receipt recorded")
    if rec.get("arrow") or vertical.get("arrow"):
        raise CoverGenError("the Short cover carries no arrow (arrow is A only)")
    require_cover_text(rec["copy"]["text"])
    check_geometry(path, "portrait", s)
    if short_path is not None and vertical.get("short_sha256") != sha256(Path(short_path)):
        raise CoverGenError("Short cover is not bound to the current Short")


def verify_pending_cover(vertical: dict[str, Any], short_path: Path | None) -> dict[str, Any]:
    if vertical.get("blocker"):
        raise CoverGenError(f"Short cover cannot be generated: {vertical['blocker']}")
    record = check_pending(vertical.get("pending_path") or "", None)
    if not any(row["step"] == "cover" for row in record["plan"]):
        raise CoverGenError("the generation package has no cover step")
    if record["copy"]["cover"]["text"] != vertical.get("hook_text"):
        raise CoverGenError("Short cover text differs from the generation package")
    if short_path is not None and vertical.get("short_sha256") != sha256(Path(short_path)):
        raise CoverGenError("pending Short cover is not bound to the current Short")
    return record


def verify_review(review: Any, current: dict[str, str]) -> None:
    """Nathan's full-size AND phone-size review, bound to the exact bytes."""
    items = (review or {}).get("items") if isinstance(review, dict) else None
    if not items:
        raise CoverGenError("thumbnails need Nathan's full-size and phone-size visual review "
                            "(boyd thumbs ... --reviewed)")
    for label, path in current.items():
        item = items.get(label) or {}
        if item.get("full_size") != "passed" or item.get("phone_size") != "passed":
            raise CoverGenError(f"{label} needs full-size and phone-size visual review")
        if item.get("sha256") != sha256(Path(path)):
            raise CoverGenError(f"{label} changed after its visual review")


def record_review(manifest_path: Path, *, reviewer: str = "Nathan",
                  accept_qc_failures: bool = False) -> dict[str, Any]:
    """Record the human look at every generated image, bound to its hash."""
    manifest_path = Path(manifest_path)
    data = _read_json(manifest_path)
    outputs = data.get("outputs") or {}
    current: dict[str, str] = {}
    receipts: dict[str, str] = {}
    block = outputs.get("thumbnail")
    if isinstance(block, dict) and block.get("mode") == MODE:
        current.update(verify_landscape(block))
        receipts.update({k: block["variants"][k]["receipt_path"] for k in "ABC"})
    short = outputs.get("short") or {}
    vertical = short.get("vertical_thumbnail") or outputs.get("short_cover") or {}
    if isinstance(vertical, dict) and vertical.get("mode") == MODE:
        verify_cover(vertical, Path(short["file_path"]) if short.get("file_path") else None)
        current["cover"] = str(Path(vertical["file_path"]).resolve())
        receipts["cover"] = vertical["receipt_path"]
    if not current:
        raise CoverGenError("nothing generated to review")
    failures = {k: [g["gate"] for g in (_read_json(Path(p)).get("qc") or {}).get("gates", []) if not g.get("ok")]
                for k, p in receipts.items()}
    failures = {k: v for k, v in failures.items() if v}
    if failures and not accept_qc_failures:
        raise CoverGenError(f"QC flagged {failures}; look at them, then rerun with --accept-qc-failures "
                            "to record that you reviewed them anyway")
    stamp = _now()
    items = {k: {"path": p, "sha256": sha256(Path(p)), "full_size": "passed", "phone_size": "passed"}
             for k, p in current.items()}
    review = {"review_type": REVIEW_TYPE, "reviewer": reviewer, "reviewed_at": stamp, "items": items,
              "qc_failures_accepted": failures}
    thumbs_dir = Path(next(iter(receipts.values()))).parent.parent
    _write_json(thumbs_dir / "REVIEW.json", review)
    if isinstance(block, dict) and block.get("mode") == MODE:
        block["visual_review"] = {**review, "items": {k: v for k, v in items.items() if k in "ABC"}}
    if isinstance(vertical, dict) and vertical.get("mode") == MODE:
        cover_item = items["cover"]
        for target in (short.get("vertical_thumbnail"), outputs.get("short_cover")):
            if isinstance(target, dict) and target.get("mode") == MODE:
                target["visual_review"] = {"full_size": "passed", "phone_size": "passed",
                                           "sha256": cover_item["sha256"], "reviewer": reviewer,
                                           "reviewed_at": stamp, "items": {"cover": cover_item}}
    _write_json(manifest_path, data)
    return review


def status(manifest_path: Path) -> dict[str, Any]:
    """What `boyd thumbs` prints without flags. Reads only; spends nothing."""
    data = _read_json(Path(manifest_path))
    outputs = data.get("outputs") or {}
    block = outputs.get("thumbnail") or {}
    short = outputs.get("short") or {}
    vertical = short.get("vertical_thumbnail") or outputs.get("short_cover") or {}
    pending, _ = _find_pending(data)
    report: dict[str, Any] = {"manifest": str(Path(manifest_path).resolve()),
                              "thumbnails": block.get("generation_status") if block.get("mode") == MODE else block.get("mode"),
                              "cover": vertical.get("generation_status") if vertical.get("mode") == MODE else vertical.get("layout"),
                              "pending_package": pending}
    if pending and Path(pending).is_file():
        record = _read_json(Path(pending))
        report.update(estimated_images=record.get("estimated_images"), model=record.get("model"),
                      approve_command=record.get("approve_command"),
                      steps=[{k: row[k] for k in ("step", "kind", "arrow", "text", "prompt_file")}
                             for row in record.get("plan") or []])
    report["visual_review"] = {"A/B/C": bool((block.get("visual_review") or {}).get("items")),
                               "cover": bool((vertical.get("visual_review") or {}).get("items"))}
    return report
