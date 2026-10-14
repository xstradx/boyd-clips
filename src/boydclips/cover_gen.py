"""The Short's vertical cover, generated from a real hearing frame, behind a spend gate - and the image runner tools/package_case.py uses.

New covers use the current case's real frames and current editorial direction.
Historical style images are optional explicit references. Preserve the channel's
recognizable defendant-top / Boyd-bottom layout and typography, with no arrow.
Long-form thumbnails are planned in tools/package_case.py, which shares this
module's image runner. Saved approved compositions are not silently replaced.

Three steps, and only the middle one spends anything:

  prepare()        the daily/case run. Picks the frame with the existing frame
                   prep (thumbnail.prepare_packaging_frames - native pixels, no
                   upscaling), writes the cover prompt, copy, inputs and their
                   hashes, and a PENDING record. Generates NOTHING.
  generate()       only from `boyd thumbs ... --approve`. Runs the plan through
                   a pluggable runner (Codex CLI by default, FakeRunner in
                   tests), QCs the image (image_gen measurements), resizes to
                   delivery size and writes a receipt.
  record_review()  `boyd thumbs ... --reviewed`: Nathan's full-size and
                   phone-size look, bound to the exact bytes. Approval and
                   publish refuse without it.
"""
from __future__ import annotations

import copy as _copy
import hashlib
import json
import logging
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageOps

from .face_gate import FACE_BRIEF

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
STEP_ORDER = ("cover",)
FINAL_NAMES = {"cover": "short_cover.jpg"}
COVER_LAYOUT = "defendant_top_boyd_bottom"

DEFAULTS: dict[str, Any] = {
    # codex_cli: `codex exec` with the built-in image tool (image_gen.run_codex).
    "runner": "codex_cli",
    # The model `codex exec -m` receives. null = the Codex CLI's own default.
    # Not analysis.model: that names the Claude brain, which `codex exec -m`
    # would reject.
    "codex_model": None,
    "effort": "medium",
    "timeout_s": 900,
    # One approval covers at most this many generated images (the cover).
    "max_images_per_approval": 1,
    "style_refs": {
        "short": [],
    },
    # Moore recipe: red circle around the defendant on the cover. Not decided
    # on 2026-09-28 (only the arrow was) - a setting, reported as open.
    "cover_circle": True,
    "min_size": {"landscape": [1280, 720], "cover": [900, 1600]},
    "aspect_tolerance": 0.02,
    # Attachments are staged no larger than this; a 1920x1080 frame passes whole.
    "stage_max_side": 2048,
    # QC (advisory; the human review decides).
    # SFace cosine to the hearing crop. Approved Moore set: Boyd 0.878-0.908,
    # defendant 0.802-0.827; crowbar (Boyd copied from the style ref)
    # 0.670-0.688. Was 0.55, which passed the copied face.
    "identity_min": 0.70,
    # boyd_from_source: generated Boyd must look more like the hearing crop
    # than like the style reference's Boyd by this SFace margin (crowbar:
    # copied the ref at -0.015; the cover came from the hearing at +0.369).
    "boyd_source_margin": 0.10,
    "style_boyd_ref": "assets/reference/style_audit_the_court.jpg",
    "ocr_min_recall": 0.6,
    "text_margin_frac": 0.02,
    "text_min_height_frac": 0.05,
    "max_text_face_overlap": 0.10,
}


from .creative_direction import current as creative_direction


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


def package_copy(pkg: dict[str, Any]) -> dict[str, Any]:
    """The cover's words, read from the package (never rewritten here):
    short_cover_text (the brain's cover_text, else B_thumb)."""
    return {"cover": {"text": require_cover_text(pkg.get("short_cover_text"))}}


def _display(text: str) -> str:
    """The words as printed: a sentence-final period is dropped (Moore printed
    REPORTING IS SO EASY, not REPORTING IS SO EASY.). Words never change."""
    text = " ".join(str(text).split())
    return text[:-1] if text.endswith(".") and not text.endswith("..") else text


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
    sheets = ((f"Input {_style_numbers(inputs)} is an optional style reference." if one_sheet
               else f"Inputs {_style_numbers(inputs)} are optional style references.")
              if any(r["role"] == "style_ref" for r in inputs) else
              "No historical style image is supplied. Choose details for this case within the channel's branding.")
    return creative_direction() + "\n\n" + f"""Use case: compositing / identity-preserve.
Create ONE finished vertical YouTube Shorts cover, exact 9:16 portrait, 1080x1920 or proportional high resolution. Input {src} is the real hearing and the ONLY source of people. {sheets} Reference images never supply people, expressions or wording. Input {_n(inputs, 'identity_defendant')} is an unaltered crop of input {src} showing the defendant (the {frames['defendant_side']} Zoom panel); input {_n(inputs, 'identity_boyd')} is an unaltered crop of input {src} showing Judge Stephanie Boyd. Output one cover only, no grid or user interface.
Layout: the defendant in a tight recognizable photographic head-and-shoulders crop in the TOP half; Judge Stephanie Boyd, in her black robe, in the BOTTOM half. Both centred, the same size. Exclude attorneys and all bystanders. {_faces_rule(frames, src)} Preserve their photographic likeness, hair, skin and clothing; no idealized portraits. {FACE_BRIEF}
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
    return rows


def _step(step: str, kind: str, label: str, orientation: str, arrow: bool,
          inputs: list[dict[str, Any]], brief: str, text: str, edit_of: str | None = None) -> dict[str, Any]:
    return {"step": step, "kind": kind, "label": label, "orientation": orientation, "arrow": arrow,
            "edit_of": edit_of, "inputs": inputs, "text": text,
            "prompt_file": f"prompts/{step}.txt", "prompt_sha256": _text_sha(brief), "_brief": brief,
            "native": f"native/{step}.png",
            "final": FINAL_NAMES.get(step)}


def short_tiles(review_dir: Path) -> dict[str, str]:
    """{"boyd": crop, "defendant": crop} the Short verified (short_render_result.json short_editor.tiles:
    top = defendant, bottom = Boyd), or {} when the folder has no verified tiles."""
    path = Path(review_dir) / "short_render_result.json"
    try:
        tiles = (json.loads(path.read_text(encoding="utf-8")).get("short_editor") or {}).get("tiles") or {}
    except (OSError, ValueError):
        return {}
    if not tiles.get("ok"):
        return {}
    roles = {str((tiles.get(k) or {}).get("role")): (tiles.get(k) or {}).get("crop") for k in ("top", "bottom")}
    return ({"boyd": roles["boyd"], "defendant": roles["defendant"]}
            if roles.get("boyd") and roles.get("defendant") else {})


def prepare(source: Path, offset: float, case: dict[str, Any], pkg: dict[str, Any],
            review_dir: Path, tcfg: dict[str, Any] | None = None, *,
            manifest_name: str = "manifest.json") -> dict[str, Any]:
    """Write the PENDING Short-cover generation package. Calls no image model.

    The cover text is validated before a single frame is extracted, so a bad
    package stops here, not after renders."""
    from . import thumbnail

    s = settings(tcfg)
    copy = package_copy(pkg)
    # A cover the click check left under CLICK_MIN is flagged on its step, never
    # held: an AI score is advice (spec/SPEC.md section 5), Nathan decides at --approve.
    scores = (pkg.get("click_check") or {}).get("scores") or {}
    weak = list((pkg.get("click_check") or {}).get("weak") or [])
    advisory = {k: f"click check {scores.get(k, {}).get('score')}: {scores.get(k, {}).get('reason')}"
                for k in weak if k == "cover"}
    review_dir = Path(review_dir)
    thumbs = review_dir / THUMBS
    inputs_dir = thumbs / "inputs"
    style_short = _style_inputs(s, "short", inputs_dir)
    # The defendant's face should fit the Short's title (brain-chosen look);
    # Boyd is searched for mid-sentence facing the lens (2026-09-29).
    look_case = {**case, "defendant_look": pkg.get("defendant_look") or case.get("defendant_look"),
                 "look_headline": str(pkg.get("short_title") or "")}
    if not look_case.get("short_tiles"):
        look_case["short_tiles"] = short_tiles(review_dir)
    frames = thumbnail.prepare_packaging_frames(source, offset, look_case, inputs_dir, tcfg or {})
    source_frame = Path(frames["source_frame"])
    ident = {role: _identity_crop(Path(frames[role]), frames["faces"][role],
                                  inputs_dir / f"identity_{role}.png")
             for role in ("defendant", "boyd")}
    src_row = {"role": "source_frame", "path": str(source_frame.resolve()), "sha256": sha256(source_frame)}
    def_row = {"role": "identity_defendant", "path": ident["defendant"]["path"],
               "sha256": ident["defendant"]["sha256"]}
    boyd_row = {"role": "identity_boyd", "path": ident["boyd"]["path"], "sha256": ident["boyd"]["sha256"]}

    c_inputs = [src_row, *style_short, def_row, boyd_row]
    steps = [_step("cover", "composite", "cover", "portrait", False, c_inputs,
                   prompt_cover(copy, c_inputs, frames, s) + STYLE_FREEDOM, copy["cover"]["text"])]
    if advisory:
        steps[0]["advisory"] = advisory["cover"]
        log.info("  Short cover copy scored low (advice only, not held): %s", advisory["cover"])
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
        "recipe": "prompts/editorial_direction.md", "approved_cover": None,
        "rules": {"arrow": "none on the Short cover (Nathan 2026-09-28: arrow is \"A only\")",
                  "short_cover": "defendant top, Judge Boyd bottom (2026-09-28)",
                  "long_form": "not planned here - tools/package_case.py (spec/SPEC.md section 5)",
                  "spend": "nothing is generated until `boyd thumbs ... --approve`"},
        "runner": s["runner"], "model": model_label(s),
        "estimated_images": len(steps), "approve_command": approve,
        "advisory": advisory,
        "frames": frame_record, "copy": copy,
        "settings": {"cover_circle": s.get("cover_circle")},
        "plan": steps,
    }
    pending_path = thumbs / "PENDING.json"
    _write_json(pending_path, record)
    _write_pending_md(thumbs / "PENDING.md", record)
    log.info("  Short cover: generation PENDING (nothing generated) -> %s", pending_path)
    return {"record": record, "path": str(pending_path.resolve()), "sha256": sha256(pending_path)}


def _write_pending_md(path: Path, record: dict[str, Any]) -> None:
    lines = ["# SHORT COVER - GENERATION PENDING", "",
             "Nothing has been generated. Generation spends image credits and needs Nathan's approval.",
             "Long-form titles + thumbnails are not here: see PACKAGE.txt (tools/package_case.py).",
             "", f"Approve:  {record['approve_command']}",
             f"Images planned: {record['estimated_images']} ({record['model']})",
             f"Recipe: {record['recipe']}", "",
             f"Source frame: {record['frames']['source_frame']['path']} "
             f"(hearing t={record['frames']['source_frame'].get('hearing_s')}s, native, not upscaled)", "",
             "| step | kind | text | prompt |", "|---|---|---|---|"]
    for row in record["plan"]:
        text = f"ADVISORY ({row['advisory']}) {row['text']}" if row.get("advisory") else row["text"]
        lines.append(f"| {row['step']} | {row['kind']} | {text} | {row['prompt_file']} |")
    path.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")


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
            file = Path(str(item.get("path") or ""))
            if not file.is_file():
                raise CoverGenError(f"{step} input {item.get('role')} is missing: {file}")
            if sha256(file) != item.get("sha256"):
                raise CoverGenError(f"{step} input {item.get('role')} changed after it was recorded")
        if row.get("kind") == "composite":
            for role in ("source_frame", "identity_defendant", "identity_boyd"):
                if role not in roles:
                    raise CoverGenError(f"{step} composite has no {role} input")
        _require_step_shape(step, row)
    cover = (record.get("copy") or {}).get("cover") or {}
    if "cover" in steps:
        require_cover_text(cover.get("text"))
    return record


def _require_step_shape(step: str, row: dict[str, Any]) -> None:
    """The only generation step is the Short cover: a composite with no arrow.
    The old landscape steps (A_base, B, C, A) were retired 2026-09-29."""
    if step != "cover":
        raise CoverGenError(f"generation step {step!r} is not the Short cover; the old landscape A/B/C "
                            "route was retired 2026-09-29 (long-form: tools/package_case.py)")
    if (row.get("kind"), bool(row.get("arrow")), row.get("edit_of")) != ("composite", False, None):
        raise CoverGenError(f"the cover step must be a composite with no arrow, got "
                            f"{row.get('kind')}/arrow={row.get('arrow')}/edit_of={row.get('edit_of')}")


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
    """One `codex exec` session per image through image_gen.run_codex.

    The session is told to call the built-in image tool exactly once with the
    attachments as reference/input images, save the PNG, and report JSON. This
    is the only object in the pipeline that can spend image credits: generate()
    (`boyd thumbs --approve`, the Short cover) and tools/package_case.py
    (`boyd package ... --approve`, the long-form A/B/C) construct it.
    """
    name = "codex_cli"
    uses_model_vision = True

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
        from . import image_gen
        if reason := image_gen.generation_route_blocker(self):
            raise CoverGenError(reason)
        workdir.mkdir(parents=True, exist_ok=True)
        schema = workdir / "generation_schema.json"
        schema.write_text(json.dumps(GEN_SCHEMA), encoding="utf-8")
        cfg = {"model": self.s.get("codex_model"), "effort": self.s.get("effort", "medium"),
               "timeout_s": self.s.get("timeout_s", 900),
               "stage_max_side": self.s.get("stage_max_side", 2048)}
        attachments = [(f"input_{i}_{label}", Path(p)) for i, (label, p) in enumerate(job.inputs, 1)]
        prompt = self.prompt(job)
        data = image_gen.run_codex(prompt, attachments, workdir, cfg, schema=schema)
        return {"file": workdir / str(data.get("file") or job.out_name),
                "images_generated_total": int(data.get("images_generated_total") or 0),
                "notes": data.get("notes"), "log": data.get("_log"),
                "runner_prompt_sha256": _text_sha(prompt)}


class FakeRunner:
    """Deterministic stand-in for tests and dry runs. Spends nothing.

    Fits the first input to the model's native size (1672x941 / 941x1672,
    what image_gen returned for Moore) and paints the copy in a band."""
    name = "fake"
    uses_model_vision = False
    model = "fake-image-model"

    def __init__(self, native_landscape=(1672, 941), native_portrait=(941, 1672)):
        self.native = {"landscape": native_landscape, "portrait": native_portrait}
        self.calls: list[Job] = []

    @staticmethod
    def _band(im: Image.Image, text: str) -> None:
        d = ImageDraw.Draw(im)
        w, h = im.size
        top = int(h * 0.80)
        d.rectangle((0, top, w, h), fill=(12, 12, 14))
        d.text((int(w * 0.08), top + int(h * 0.05)), text, fill=(255, 255, 255))

    def generate(self, job: Job, workdir: Path) -> dict[str, Any]:
        self.calls.append(job)
        workdir.mkdir(parents=True, exist_ok=True)
        with Image.open(job.inputs[0][1]) as raw:
            im = ImageOps.fit(raw.convert("RGB"), self.native[job.orientation])
        self._band(im, job.text)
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

    Off-aspect input is centre-cropped first (landscape for tools/package_case.py,
    9:16 for the Short cover)."""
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
    """Measured checks on one generated image (image_gen).

    Advisory evidence for Nathan's review, never a silent pass: face identity
    against the unaltered source crops, OCR of the exact copy at feed size, type
    over a face, and the layout rule (cover: defendant top / Boyd bottom)."""
    import cv2
    from . import image_gen as td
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
    report["gates"] = gates
    report["ok"] = all(g["ok"] for g in gates)
    return report


# ---------------------------------------------------------------- generation


def _plan_order(record: dict[str, Any], only: list[str] | None) -> list[str]:
    # A step's old "blocked" flag (PENDING.json written before 2026-10-05) is ignored:
    # a click score never holds a cover.
    steps = [row["step"] for row in record["plan"]]
    wanted = set(steps)
    if only:
        wanted = set()
        for item in only:
            key = "cover" if item.lower() in ("cover", "short") else item
            if key not in steps:
                raise CoverGenError(f"{item!r} is not in this package's plan {steps} (the Short cover is the "
                                    "only step; long-form A/B/C: boyd package DIR --approve)")
            wanted.add(key)
    return [s for s in STEP_ORDER if s in wanted]


def generate(pending_path: str | Path, runner, *, max_images: int, only: list[str] | None = None,
             qc: Callable[..., dict[str, Any]] | None = None,
             s: dict[str, Any] | None = None,
             face_check: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Generate the approved package. The ONLY function here that calls a runner.

    Refuses before any call when the plan needs more images than the approval
    allows. Every call is logged before it starts, so an interrupted run still
    shows what may have been spent."""
    s = s or configured_settings()
    pending_path = Path(pending_path)
    from .image_gen import generation_route_blocker
    if reason := generation_route_blocker(runner):
        # Do not mutate hash-bound PENDING.json or accepted output. The sidecar
        # explains the separate native-tool handoff without claiming it ran.
        _write_json(pending_path.with_name("GENERATION_ROUTE_PENDING.json"),
                    {"status": PENDING, "reason": reason, "pending_path": str(pending_path.resolve()),
                     "runner": runner.name, "model": runner.model, "images_generated_total": 0})
        raise CoverGenError(reason)
    record = check_pending(pending_path)
    thumbs = pending_path.parent
    review_dir = thumbs.parent
    steps = {row["step"]: row for row in record["plan"]}
    order = _plan_order(record, only)
    if len(order) > int(max_images):
        raise CoverGenError(f"this approval covers {max_images} image(s); the plan needs {len(order)} ({order})")
    qc = qc or quality_checks
    from .llm import model_vision_enabled
    if not model_vision_enabled():
        from .face_gate import local_review as face_check
    elif face_check is None:
        from .face_gate import check as face_check
    ledger_path = thumbs / "generation_log.json"
    ledger = _read_json(ledger_path) if ledger_path.is_file() else {"calls": []}
    images_total = calls = 0
    receipts: dict[str, str] = {}
    refs = {"defendant": Path(record["frames"]["identity_defendant"]["path"]),
            "boyd": Path(record["frames"]["identity_boyd"]["path"])}
    for step in order:
        row = steps[step]
        brief = (thumbs / row["prompt_file"]).read_text(encoding="utf-8")
        job_inputs = [(item["role"], Path(item["path"])) for item in row["inputs"]]
        job = Job(step=step, kind=row["kind"], orientation=row["orientation"], brief=brief,
                  text=row["text"], inputs=job_inputs, out_name=f"{step}.png", arrow=bool(row["arrow"]))
        # Real, natural faces or the image is made again while the approval's images last (face_gate; Nathan
        # 2026-10-01: "make sure that never happens to any thumbnail"). The last image is kept with the failed
        # verdict in its QC, so readiness blocks it until a person accepts or it is remade.
        face_verdicts: list[dict[str, Any]] = []
        while True:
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
            if native.exists():
                # A new unreviewed trial must not overwrite an earlier native
                # image that an approval/receipt may still reference.
                native = native.with_name(f"{native.stem}.candidate.{sha256(produced)[:16]}.{len(ledger['calls'])}{native.suffix}")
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
            destination = review_dir / final_name
            if destination.exists():
                destination = thumbs / "candidates" / f"{step}.{sha256(native)[:16]}.{len(ledger['calls'])}.jpg"
            output = normalize(native, destination, size)
            face_verdicts.append(face_check(Path(output["path"]), [p for p in refs.values() if p.is_file()]))
            if face_verdicts[-1].get("ok") is None or face_verdicts[-1]["ok"] or images_total >= int(max_images):
                break
        ctx = {"text": row["text"], "refs": refs, "orientation": orientation,
               "runner_notes": result.get("notes")}
        try:
            qc_report = qc(step, Path(output["path"]), ctx, s)
        except Exception as exc:  # noqa: BLE001 - QC is evidence; its absence is recorded, not hidden
            qc_report = {"ok": False, "gates": [{"gate": "qc_ran", "ok": False, "detail": str(exc)}]}
        face = face_verdicts[-1]
        if measurement := face.get("sharpness_measurement"):
            qc_report.setdefault("gates", []).append({"gate": "face_sharpness", "ok": measurement.get("ok"),
                                                       "status": measurement["status"],
                                                       "detail": measurement.get("reason") or str(face.get("sharpness", []))})
        qc_report.setdefault("gates", []).append({"gate": "faces_natural", "ok": face["ok"],
                                                  "status": face.get("status", "reviewed"),
                                                  "detail": face["why"] or f"{len(face_verdicts)} image(s)"})
        if face["ok"] is None:
            qc_report["ok"] = False
            qc_report["review_status"] = "manual_review_required"
        elif not face["ok"]:
            qc_report["ok"] = False
        inputs_rec = [dict(item) for item in row["inputs"]]
        receipt = {
            "receipt_type": RECEIPT_TYPE, "mode": MODE, "step": step, "label": row["label"],
            "kind": row["kind"], "orientation": orientation, "arrow": bool(row["arrow"]),
            "prompt": brief, "prompt_sha256": _text_sha(brief), "prompt_file": row["prompt_file"],
            "runner_prompt_sha256": result.get("runner_prompt_sha256"),
            "runner": runner.name, "model": runner.model,
            "inputs": inputs_rec,
            "source_frame": next((i for i in inputs_rec if i["role"] == "source_frame"), None),
            "style_refs": [i for i in inputs_rec if i["role"] == "style_ref"],
            "copy": {"text": row["text"]},
            "native": {"path": str(native.resolve()), "sha256": sha256(native), "size": native_size,
                       "geometry_error": geometry_error},
            "output": output if row.get("final") else None,
            "preview": output if not row.get("final") else None,
            "qc": qc_report,
            "face_review": face, "review_status": "manual_review_required" if face["ok"] is None else "reviewed",
            "images_generated_total": used, "runner_notes": result.get("notes"),
            "runner_log": str(result.get("log")) if result.get("log") else None,
            "pending_sha256": sha256(pending_path), "generated_at": _now(),
        }
        receipt_path = thumbs / "receipts" / f"{step}.json"
        if receipt_path.exists():
            receipt_path = receipt_path.with_name(f"{step}.candidate.{output['sha256'][:16]}.{len(ledger['calls'])}.json")
        _write_json(receipt_path, receipt)
        receipts[step] = str(receipt_path.resolve())
        if images_total > int(max_images):
            raise CoverGenError(f"the runner reported {images_total} image(s), over the approved {max_images}; "
                                "stopped - reconcile generation_log.json before any rerun")
    summary = {"mode": MODE, "pending_path": str(pending_path.resolve()), "steps": order,
               "receipts": receipts, "images_generated_total": images_total, "model_calls_used": calls,
               "runner": runner.name, "model": runner.model, "generated_at": _now()}
    all_receipts = {step: str(p.resolve()) for step in STEP_ORDER
                    if (p := thumbs / "receipts" / f"{step}.json").is_file()}
    all_receipts.update(receipts)
    summary["all_receipts"] = all_receipts
    summary["qc_failures"] = {step: [g["gate"] for g in (_read_json(Path(p)).get("qc") or {}).get("gates", [])
                                     if not g.get("ok")]
                              for step, p in all_receipts.items()}
    sheet = review_sheet(review_dir, receipts=receipts)
    summary["review_sheet"] = str(sheet) if sheet else None
    _write_json(thumbs / "GENERATED.json", summary)
    return summary


def review_sheet(review_dir: Path, *, receipts: dict[str, str] | None = None) -> Path | None:
    """The generated cover at review size, with every failing QC gate and
    runner note under it - cropped to what it holds."""
    import textwrap
    from PIL import ImageFont
    review_dir = Path(review_dir)
    finals = {k: review_dir / v for k, v in FINAL_NAMES.items() if (review_dir / v).is_file()}
    for key, path in (receipts or {}).items():
        candidate = (_read_json(Path(path)).get("output") or {}).get("path")
        if candidate and Path(candidate).is_file():
            finals[key] = Path(candidate)
    if not finals:
        return None
    thumbs = review_dir / THUMBS
    copy = (_read_json(thumbs / "PENDING.json").get("copy") or {}) if (thumbs / "PENDING.json").is_file() else {}
    font = ImageFont.load_default(size=16)
    cols = [("cover", (405, 720))]
    sheet = Image.new("RGB", (sum(size[0] + 10 for _k, size in cols), 2400), "black")
    d = ImageDraw.Draw(sheet)
    x = bottom = 0
    for key, (w, h) in cols:
        title = (copy.get(key) or {}).get("title") or ""
        head = f"{key}: {title}" if title else ("Short cover" if key == "cover" else key)
        lines = [(t, "white") for t in textwrap.wrap(head, w // 9)]
        for step in [key]:
            receipt = Path(receipts[step]) if receipts and step in receipts else thumbs / "receipts" / f"{step}.json"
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
    for block in (((outputs.get("short") or {}).get("vertical_thumbnail") or {}),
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
            selected = short.get("vertical_thumbnail") or {}
            if isinstance(selected, dict) and selected.get("file_path"):
                short["vertical_thumbnail_candidate"] = vertical
            else:
                short["vertical_thumbnail"] = vertical
            short["vertical_thumbnail_required"] = True
        if "short_cover" in outputs:
            selected = outputs.get("short_cover") or {}
            if isinstance(selected, dict) and selected.get("file_path"):
                outputs["short_cover_candidate"] = vertical
            else:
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
    return rec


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
    for item in rec.get("inputs") or []:
        source = Path(str(item.get("path") or ""))
        if not source.is_file() or sha256(source) != item.get("sha256"):
            raise CoverGenError(f"Short cover source input is missing or changed: {item.get('role')}")
    native = rec["native"]
    native_path = Path(str(native.get("path") or ""))
    if not native_path.is_file() or sha256(native_path) != native["sha256"]:
        raise CoverGenError("Short cover native output is missing or changed")
    if rec.get("arrow") or vertical.get("arrow"):
        raise CoverGenError("the Short cover carries no arrow")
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
    """Record the human look at the generated Short cover, bound to its hash.
    (The long-form case-file A/B/C review is readiness.record_case_package_review.)"""
    manifest_path = Path(manifest_path)
    data = _read_json(manifest_path)
    outputs = data.get("outputs") or {}
    current: dict[str, str] = {}
    receipts: dict[str, str] = {}
    short = outputs.get("short") or {}
    candidate = short.get("vertical_thumbnail_candidate") or outputs.get("short_cover_candidate")
    vertical = candidate or short.get("vertical_thumbnail") or outputs.get("short_cover") or {}
    if candidate:
        for other in (short.get("vertical_thumbnail_candidate"), outputs.get("short_cover_candidate")):
            if other and any(other.get(k) != vertical.get(k) for k in ("file_path", "sha256", "receipt_path", "short_sha256")):
                raise CoverGenError("candidate cover copies do not carry the same exact media binding")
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
    if isinstance(vertical, dict) and vertical.get("mode") == MODE:
        cover_item = items["cover"]
        targets = (short.get("vertical_thumbnail_candidate"), outputs.get("short_cover_candidate")) if candidate else (
            short.get("vertical_thumbnail"), outputs.get("short_cover"))
        for target in targets:
            if isinstance(target, dict) and target.get("mode") == MODE:
                target["visual_review"] = {"full_size": "passed", "phone_size": "passed",
                                           "sha256": cover_item["sha256"], "reviewer": reviewer,
                                           "reviewed_at": stamp, "items": {"cover": cover_item}}
        if candidate:
            # Only this explicit, hash-bound manual review promotes a new
            # candidate. Generation alone preserves the prior selected review.
            if short:
                short["vertical_thumbnail"] = vertical
                short.pop("vertical_thumbnail_candidate", None)
            if "short_cover" in outputs or "short_cover_candidate" in outputs:
                outputs["short_cover"] = vertical
                outputs.pop("short_cover_candidate", None)
    _write_json(manifest_path, data)
    return review


def status(manifest_path: Path) -> dict[str, Any]:
    """What `boyd thumbs` prints without flags. Reads only; spends nothing."""
    data = _read_json(Path(manifest_path))
    outputs = data.get("outputs") or {}
    short = outputs.get("short") or {}
    vertical = short.get("vertical_thumbnail") or outputs.get("short_cover") or {}
    pending, _ = _find_pending(data)
    case_package = data.get("case_package") if isinstance(data.get("case_package"), dict) else {}
    report: dict[str, Any] = {"manifest": str(Path(manifest_path).resolve()),
                              "cover": vertical.get("generation_status") if vertical.get("mode") == MODE else vertical.get("layout"),
                              "long_form_package": case_package.get("dir") or case_package.get("error"),
                              "pending_package": pending}
    candidate = short.get("vertical_thumbnail_candidate") or outputs.get("short_cover_candidate")
    if isinstance(candidate, dict):
        report["candidate"] = {"file_path": candidate.get("file_path"), "sha256": candidate.get("sha256"),
                               "receipt_path": candidate.get("receipt_path"), "review_status": "manual_review_required"}
    if pending and Path(pending).is_file():
        record = _read_json(Path(pending))
        report.update(estimated_images=record.get("estimated_images"), model=record.get("model"),
                      approve_command=record.get("approve_command"),
                      steps=[{k: row[k] for k in ("step", "kind", "text", "prompt_file")}
                             for row in record.get("plan") or []])
    report["visual_review"] = {"case_file_A/B/C": bool((case_package.get("visual_review") or {}).get("items")),
                               "cover": bool((vertical.get("visual_review") or {}).get("items"))}
    return report
