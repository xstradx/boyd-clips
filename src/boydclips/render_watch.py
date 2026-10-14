"""Watch the render: a picky editor looks at the finished Short with the story.

Every other check on a finished Short is text or numbers. This one samples the
rendered picture (one frame every 1.5 s, both sides of every cut, the first
second, the end card and the last second) into timestamped contact sheets,
pairs them with the kept lines (speaker and time), and asks a vision-capable
brain call to review it the way Nathan would: wrong face, a caption on the
wrong person, a caption over a face, a frozen or black tile, a mushy upscale,
the end card over the punchline, an opening that gives a stranger no reason
to stay.

A critical issue holds the Short with the reason; minor ones are listed. A
caption on the wrong half that the editor can name word for word comes back as
a caption fix: those words are relabelled, the captions re-planned and the
Short rendered once more (watch_and_repair); only a second failure holds.
"""

from __future__ import annotations

import json
import hashlib
import math
import re
import subprocess
from pathlib import Path
from typing import Any, Sequence

VERSION = "render-watch-2026-10-04-v5"

STEP_S = 1.5
TILE_W, TILE_H = 360, 640
COLS, ROWS = 4, 2
LABEL_H = 34
RULER_FRAC = 0.20                      # a face centre outside +/-20 % of the tile width is off-centre
RULER_PX = int(TILE_W * RULER_FRAC)
FIX_WINDOW_S = 2.0                     # a caption fix matches words within this distance of its t
MAX_VISUAL_MOMENTS = 6
MAX_SOURCE_IMAGES = 2

PROMPT = """You are a picky short-form video editor taking the last look at a finished
YouTube Short of Judge Stephanie Boyd's public court livestream before it posts.
You get contact sheets of frames from the RENDERED Short, each labelled with its
time in seconds (CUT-/CUT+ either side of an edit, SIDE where the caption moves
halves, OPEN for the first second, END CARD, LAST), and the edit plan: every
kept line with its time and the speaker the pipeline attributed it to. These
are sampled stills, not continuous playback or an audio review. Do not claim
you watched or listened to the entire video.

When present, story gives the existing plan's viewer question, hook, payoff,
and selected visual_moments. Each moment's output_ranges_s maps its source
observation to the finished Short. These are relevant source observations,
not a requirement to show every overlapping event. Use the viewer question,
hook, payoff and exchange to decide whether an action is actually promised
or necessary to understand this cut. Judge whether the picture communicates
that story, not only whether two faces fit inside their tiles.
Source evidence images, when supplied, are explicitly listed separately from
the rendered sheets and appended AFTER them. They show the original source,
not the Short: never count an action visible only there as visible in the
render. Their availability does not prove an interpretation such as arrest.
Missing or unattached evidence is labelled. Do not invent what it shows.
If matched rendered frames demonstrate that the crop hides a relevant promised action
needed to understand the exchange, report the problem with the output time
and the source evidence supporting it. A moment absent between sampled frames
is not proof the edit omitted it; report that uncertainty in the summary,
not as an established critical defect.

The intended picture:
- a fixed 50/50 vertical stack: the DEFENDANT fills the TOP half, JUDGE BOYD
  (black robe, flag and county seal behind her) the BOTTOM half, each centred
  left-to-right with the face fully in frame;
- captions are 2-4 word white cards with the spoken word in red, just above
  the divider when the defendant speaks and just below it when Boyd speaks;
- a GREY caption ON the divider is someone in neither tile - a lawyer, the
  clerk, probation (speaker "other"), not the defendant or Boyd;
- a "centre" caption field means the house style for this Short draws EVERY
  caption white and centred on the divider, whoever speaks (Nathan,
  2026-10-05): its placement says nothing about the speaker; never report a
  centred caption for its side;
- each kept line's "caption" field ("above", "below", "seam") says where its
  caption was drawn; a separate gate measured it on the pixels, so take it as
  fact. Your caption job is whether that placement matches who is ACTUALLY
  speaking. The speaker labels CAN BE WRONG: judge who talks from the dialogue
  and from whose mouth moves in the frames around that caption;
- short punch-ins are intentional; so is a soft blurred band at a tile edge
  (fill after re-centring) and a slow eased pan following a person who moved,
  unless it jitters or overshoots;
- the Short ends on the payoff line, then its requested end card. A local Short
  without a related long-form may end with "TEXAS TRIAL TRACKER".

Centring ruler: marks on each half's top and bottom edges - cyan = the tile's
centre line, magenta = 20 % of the tile width either side. The ruler is a crop
guide, not an automatic failure. A wider frame may intentionally keep a deputy,
object, gesture or physical action visible. When the important faces remain
readable and the action benefits, off-centre alone is not a critical defect.
A person leaning out for one or two frames while the crop holds is minor.

Report each real problem as {t, what, severity}, naming the frame time, what is
wrong and on which half:
- critical = Nathan would reject the Short on sight: the wrong person in a
  tile or the same person in both; a face cut off or made unreadable by the
  crop; a promised physical action demonstrably hidden by the crop; a caption
  on the half of the person NOT saying it; a caption covering
  eyes or mouth; a frozen, black, duplicated or garbage tile; a smeared or
  blurred person in frames MORE than
  1 s apart (a lasting fault); the end card covering the punchline while it
  is said; unreadable text.
- minor = noticeable but would not stop the post: a slightly soft frame, a
  caption close to a chin, an awkward but acceptable crop, motion blur on a
  moving person seen in one frame or in frames under 1 s apart (the court's
  webcam, not the edit).
A blur and a caption problem are separate issues. For a caption on the wrong
half, also give caption_fixes: the exact caption words of the misattributed
stretch (as spoken, in order), a t inside it, and who really says them (boyd /
defendant / other). Use an empty caption_fixes array for an issue with no
caption attribution repair. Report only what you can see; a clean Short has no issues.

first_second: looking only at the OPEN frames and the first caption, would a
stranger scrolling past stop? If the opening is visually broken or dead (black,
frozen, nobody visible, no caption), also add a critical issue at t=0.
summary: one or two sentences, your overall read.
"""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "t": {"type": "number"},
                    "what": {"type": "string"},
                    "severity": {"type": "string", "enum": ["critical", "minor"]},
                    "caption_fixes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "t": {"type": "number"},
                                "speaker": {"type": "string", "enum": ["boyd", "defendant", "other"]},
                            },
                            "required": ["text", "t", "speaker"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["t", "what", "severity", "caption_fixes"],
                "additionalProperties": False,
            },
        },
        "first_second": {
            "type": "object",
            "properties": {
                "stops_scroll": {"type": "boolean"},
                "why": {"type": "string"},
            },
            "required": ["stops_scroll", "why"],
            "additionalProperties": False,
        },
        "summary": {"type": "string"},
    },
    "required": ["issues", "first_second", "summary"],
    "additionalProperties": False,
}


# ----------------------------------------------------------------- sampling


def cut_points(segments: Sequence[Sequence[float]]) -> list[float]:
    """Output-timeline times of the interior joins between source segments."""
    cuts, acc = [], 0.0
    for a, b in segments[:-1]:
        acc += float(b) - float(a)
        cuts.append(round(acc, 3))
    return cuts


def side_changes(captions: Sequence[dict[str, Any]]) -> list[float]:
    """Output times where the caption moves to the other half: exactly where a
    caption on the wrong person shows (v5 crowbar: his "to get something to
    eat." stayed under Boyd for 1.2 s between two grid frames)."""
    times, prev = [], None
    for card in captions:
        side = card.get("side")
        if prev is not None and side != prev and card.get("start_s") is not None:
            times.append(float(card["start_s"]) + 0.1)
        prev = side
    return times


def sample_times(duration: float, cuts: Sequence[float], end_card_s: float | None = None,
                 step: float = STEP_S, sides: Sequence[float] = ()) -> list[tuple[float, list[str]]]:
    """(time, tags) for every frame the editor looks at, sorted, near-duplicates merged."""
    last = max(0.0, duration - 0.05)
    raw: list[tuple[float, str]] = []
    t = 0.0
    while t < duration:
        raw.append((t, ""))
        t += step
    raw += [(x, "OPEN") for x in (0.0, 0.33, 0.67, 1.0)]
    for c in cuts:
        raw += [(c - 0.12, "CUT-"), (c + 0.12, "CUT+")]
    raw += [(s, "SIDE") for s in sides]
    if end_card_s is not None:
        raw.append((end_card_s + 0.3, "END CARD"))
    raw += [(duration - 1.0, "LAST"), (duration - 0.5, "LAST"), (last, "LAST")]

    merged: list[list[Any]] = []
    for t, tag in sorted((min(max(0.0, t), last), tag) for t, tag in raw):
        if merged and t - merged[-1][0] < 0.2:
            if tag and not merged[-1][1]:
                merged[-1][0] = round(t, 2)          # a tagged moment beats a grid frame
            if tag and tag not in merged[-1][1]:
                merged[-1][1].append(tag)
            continue
        merged.append([round(t, 2), [tag] if tag else []])
    return [(t, tags) for t, tags in merged]


def plan_lines(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Kept lines with their time in the Short (from the placed word stream)
    and where their caption cards were drawn. The placement is stated, not
    left for the brain to read off 360-px frames: on 2ke8yWbgfnk:5258 it saw
    the lawyer's grey seam cards (#BEBEBE, measured on the render) as white
    cards on the defendant's half and held a correct Short."""
    words = plan.get("word_stream") or []
    cards = plan.get("captions") or []
    centred = bool(cards) and all(str(c.get("side") or "center") == "center" for c in cards)
    rows = []
    for beat in plan.get("beats") or []:
        a, b = float(beat["start_s"]), float(beat["end_s"])
        inside = [w for w in words if a - 1e-3 <= float(w.get("src_t", -1)) <= b + 1e-3]
        if not inside:
            continue
        t0, t1 = round(float(inside[0]["t"]), 2), round(float(inside[-1]["e"]), 2)
        sides = []
        for c in cards:
            if c.get("start_s") is not None and t0 - 0.05 <= float(c["start_s"]) < t1:
                side = ("centre" if centred else
                        {"center": "seam"}.get(str(c.get("side") or "center"), str(c.get("side"))))
                if side not in sides:
                    sides.append(side)
        rows.append({"t": [t0, t1], "speaker": beat.get("speaker"), "text": beat.get("text"),
                     **({"caption": "/".join(sides)} if sides else {}),
                     **({"key_line": True} if beat.get("key") else {})})
    return rows


def story_context(plan: dict[str, Any]) -> tuple[dict[str, Any], list[Path]]:
    """Bound existing story context and attach up to two available source stills.

    Selected moments are supplied by the plan, not inferred from dialogue here.
    Evidence availability is checked locally; that is not event verification.
    """
    story = plan.get("story") or {}
    if not isinstance(story, dict):
        return {}, []
    compact = {key: story[key][:500] for key in ("viewer_question", "hook_line", "payoff_line")
               if isinstance(story.get(key), str) and story[key]}
    check = story.get("opening_check")
    if isinstance(check, dict) and check.get("line"):
        # the stranger test of the opening line, so the watch judges the same opening (2026-10-08)
        compact["opening_check"] = {"line": str(check["line"])[:300], "pass": bool(check.get("pass")),
                                    "reason": str(check.get("reason") or "")[:300]}
    segments = []
    elapsed = 0.0
    for segment in plan.get("segments") or []:
        try:
            start, end = map(float, segment)
        except (ValueError, TypeError):
            continue
        if math.isfinite(start) and math.isfinite(end) and end > start:
            segments.append((start, end, elapsed))
            elapsed += end - start
    images: list[Path] = []
    moments = []
    selected = story.get("visual_moments") or []
    for moment in (selected if isinstance(selected, list) else [])[:MAX_VISUAL_MOMENTS]:
        if not isinstance(moment, dict) or not isinstance(moment.get("detail"), str):
            continue
        try:
            start, end = float(moment["start_s"]), float(moment["end_s"])
        except (KeyError, ValueError, TypeError):
            continue
        if not math.isfinite(start) or not math.isfinite(end) or end <= start:
            continue
        ranges = [[round(t + max(a, start) - a, 3), round(t + min(b, end) - a, 3)]
                  for a, b, t in segments if max(a, start) < min(b, end)]
        speed = float(plan.get("output_speed", 1.0))
        shift = float(plan.get("opening_duration_s", 0.0))
        ranges = [[round(shift + a / speed, 3), round(shift + b / speed, 3)] for a, b in ranges]
        if not ranges:
            continue
        evidence = []
        refs = moment.get("evidence") or []
        for ref in (refs if isinstance(refs, list) else [])[:4]:
            if not isinstance(ref, str):
                continue
            path = Path(ref)
            record = {"file": ref, "status": "missing_or_nonlocal"}
            if path.is_absolute() and path.is_file():
                if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                    record["status"] = "reference_not_attached"
                elif path in images:
                    record["status"] = "attached_source_image"
                elif len(images) >= MAX_SOURCE_IMAGES:
                    record["status"] = "not_attached_image_limit"
                else:
                    from PIL import Image
                    try:
                        if path.stat().st_size > 10 * 1024 * 1024:
                            raise ValueError("source image exceeds 10 MiB")
                        with Image.open(path) as image:
                            if image.format not in {"JPEG", "PNG", "WEBP"}:
                                raise ValueError("unsupported source image")
                            image.verify()
                    except (OSError, ValueError, Image.DecompressionBombError):
                        record["status"] = "invalid_or_oversized_image"
                    else:
                        images.append(path)
                        record["status"] = "attached_source_image"
            evidence.append(record)
        moments.append({"start_s": start, "end_s": end, "detail": moment["detail"][:700],
                        "output_ranges_s": ranges[:8], "evidence": evidence})
    if moments:
        compact["visual_moments"] = moments
    return compact, images


# ------------------------------------------------------------------ frames


def extract_frames(video: Path, times: Sequence[float], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, t in enumerate(times):
        p = out_dir / f"f{k:03d}.png"
        # The container can run a few frames past the last video frame (the
        # audio is longer), so a frame asked for in the last ~0.3 s is taken
        # from slightly earlier rather than missing.
        for back in (0.0, 0.15, 0.3, 0.6):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, t - back):.3f}", "-i", str(video),
                            "-frames:v", "1", "-vf", f"scale={TILE_W}:{TILE_H}", str(p)],
                           capture_output=True)
            if p.exists():
                break
        if not p.exists():
            raise RuntimeError(f"could not extract a frame at {t:.2f}s from {video}")
        paths.append(p)
    return paths


def contact_sheets(frames: Sequence[Path], samples: Sequence[tuple[float, list[str]]],
                   out_dir: Path) -> list[Path]:
    """COLSxROWS tiles per sheet, each with a time/tag strip above the picture."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("arialbd.ttf", 24)
    except OSError:
        font = ImageFont.load_default()
    per = COLS * ROWS
    sheets = []
    for s in range(0, len(frames), per):
        chunk = list(zip(frames[s:s + per], samples[s:s + per]))
        sheet = Image.new("RGB", (COLS * TILE_W, ROWS * (TILE_H + LABEL_H)), (40, 40, 40))
        draw = ImageDraw.Draw(sheet)
        for k, (path, (t, tags)) in enumerate(chunk):
            x, y = (k % COLS) * TILE_W, (k // COLS) * (TILE_H + LABEL_H)
            draw.text((x + 8, y + 4), f"t={t:.2f}s " + " ".join(tags), fill=(255, 230, 0), font=font)
            with Image.open(path) as im:
                sheet.paste(im.convert("RGB"), (x, y + LABEL_H))
            # A centring ruler on the outer edge of each half: the centre line
            # and the +/-RULER_FRAC bands, so "is the face centred" is read
            # against marks, not guessed.
            top = y + LABEL_H
            for edge in (top, top + TILE_H // 2 - 10, top + TILE_H // 2 + 1, top + TILE_H - 10):
                for dx, colour in ((0, (0, 255, 255)), (-RULER_PX, (255, 0, 255)), (RULER_PX, (255, 0, 255))):
                    cx = x + TILE_W // 2 + dx
                    draw.rectangle([cx - 1, edge, cx + 1, edge + 9], fill=colour)
            draw.line([(x, y), (x, y + TILE_H + LABEL_H)], fill=(0, 0, 0), width=2)
        p = out_dir / f"watch_sheet_{s // per + 1:02d}.jpg"
        sheet.save(p, quality=88)
        sheets.append(p)
    return sheets


# ------------------------------------------------------------------ review


def verdict(reply: dict[str, Any]) -> dict[str, Any]:
    issues = sorted(reply.get("issues") or [], key=lambda i: float(i.get("t", 0)))
    critical = [i for i in issues if i.get("severity") == "critical"]
    minor = [i for i in issues if i.get("severity") != "critical"]
    return {"ok": not critical, "critical": critical, "minor": minor,
            "first_second": reply.get("first_second"), "summary": reply.get("summary")}


def hold_reason(result: dict[str, Any]) -> str:
    if result.get("skipped"):
        return "render watch: " + str(result.get("reason") or "visual/editorial review remains unresolved")
    return "render watch: " + "; ".join(f"{float(i['t']):.1f}s {i['what']}" for i in result["critical"])


def _tokens(text: str) -> list[str]:
    return [k for k in (re.sub(r"[^a-z0-9]", "", t.lower()) for t in str(text).split()) if k]


def caption_fixes(result: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The fixes when EVERY critical issue carries caption fixes, else None
    (any other critical issue is not repairable here and holds)."""
    critical = result.get("critical") or []
    if not critical or not all(i.get("caption_fixes") for i in critical):
        return None
    return [f for i in critical for f in i["caption_fixes"]]


def apply_caption_fixes(word_stream: list[dict[str, Any]], fixes: Sequence[dict[str, Any]]
                        ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Relabel the words each fix names: the run of words whose tokens equal
    the fix text, nearest its t (within FIX_WINDOW_S). Only words whose label
    differs change. Returns (changed words, fixes that matched no run)."""
    toks = [(k, tok) for k, w in enumerate(word_stream) for tok in _tokens(w.get("w", ""))]
    changed, unmatched = [], []
    for fix in fixes:
        want, t = _tokens(fix.get("text", "")), float(fix.get("t", 0.0))
        best = None
        for s in range(len(toks) - len(want) + 1 if want else 0):
            if [tok for _, tok in toks[s:s + len(want)]] != want:
                continue
            ks = sorted({k for k, _ in toks[s:s + len(want)]})
            a, b = float(word_stream[ks[0]]["t"]), float(word_stream[ks[-1]]["e"])
            dist = max(0.0, a - t, t - b)
            if dist <= FIX_WINDOW_S and (best is None or dist < best[0]):
                best = (dist, ks)
        if best is None:
            unmatched.append(fix)
            continue
        for k in best[1]:
            w = word_stream[k]
            if w.get("speaker") != fix["speaker"]:
                changed.append({"t": w["t"], "w": w["w"], "from": w.get("speaker"), "to": fix["speaker"]})
                w["speaker"] = fix["speaker"]
    return changed, unmatched


def watch_and_repair(watch_fn: Any, rerender: Any, word_stream: list[dict[str, Any]]
                     ) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """Watch; when every critical issue is a caption on the wrong half that
    the editor named word for word, relabel those words, re-render ONCE
    (rerender() -> a hold reason or None) and watch again.
    Returns (last watch result, repair record or None, re-render hold reason)."""
    watched = watch_fn()
    if watched.get("skipped"):
        return watched, None, None
    fixes = None if watched["ok"] else caption_fixes(watched)
    if not fixes:
        return watched, None, None
    changed, unmatched = apply_caption_fixes(word_stream, fixes)
    repair = {"fixes": fixes, "relabelled": changed, "unmatched": unmatched, "rerendered": False,
              "first_watch": {k: v for k, v in watched.items() if k != "raw"}}
    if unmatched or not changed:
        return watched, repair, None
    failure = rerender()
    repair["rerendered"] = True
    if failure:
        return watched, repair, failure
    return watch_fn(), repair, None


def review_lines(result: dict[str, Any] | None) -> list[str]:
    """REVIEW.txt lines: the first-second verdict and every listed issue."""
    if not result:
        return []
    if result.get("skipped"):
        return [f"  watch: NOT RUN ({result['skipped']}) - {result.get('reason') or ''}"
                " - editorial review required before approval"]
    fs = result.get("first_second") or {}
    out = [f"  watch: {'PASS' if result.get('ok') else 'HOLD'} - {result.get('summary') or ''}".rstrip(),
           f"  first second: {'stops' if fs.get('stops_scroll') else 'does NOT stop'} a scroller - {fs.get('why', '')}"]
    out += [f"  CRITICAL {float(i['t']):.1f}s: {i['what']}" for i in result.get("critical") or []]
    out += [f"  minor {float(i['t']):.1f}s: {i['what']}" for i in result.get("minor") or []]
    return out


def watch(analyzer: Any, video: Path, plan: dict[str, Any], duration: float,
          out_dir: Path, end_card_s: float | None = None) -> dict[str, Any]:
    """Sample, build the sheets, ask the brain, write render_watch.json."""
    from .llm import model_vision_enabled
    if not model_vision_enabled():
        if not video.is_file():
            raise RuntimeError(f"render watch: no rendered video at {video}")
        out_dir.mkdir(parents=True, exist_ok=True)
        receipt = out_dir / "render_watch.json"
        if receipt.is_file():
            data = receipt.read_bytes()
            digest = hashlib.sha256(data).hexdigest()[:16]
            historical = receipt.with_name(f"render_watch.model-vision-history.{digest}.json")
            if not historical.exists():
                historical.write_bytes(data)
        result = {"version": VERSION, "ok": None, "skipped": "model_vision_disabled",
                  "reason": "Nathan disabled Claude/Codex vision; visual/editorial review remains unresolved.",
                  "video": str(video), "critical": [], "minor": [],
                  "editorial_review_required": True, "frames": 0, "sheets": []}
        receipt.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    speed = float(plan.get("output_speed", 1.0))
    shift = float(plan.get("opening_duration_s", 0.0))
    cuts = [shift + t / speed for t in cut_points(plan.get("segments") or [])]
    if shift:
        cuts.insert(0, shift)
    samples = sample_times(duration, cuts, end_card_s,
                           sides=side_changes(plan.get("captions") or []))
    frame_dir = out_dir / "_watch_frames"
    frames = extract_frames(video, [t for t, _ in samples], frame_dir)
    try:
        sheets = contact_sheets(frames, samples, out_dir)
    finally:
        for f in frames:
            f.unlink(missing_ok=True)
        try:
            frame_dir.rmdir()
        except OSError:
            pass
    lines = plan_lines(plan)
    story, source_images = story_context(plan)
    evidence_images = [{"file": str(path), "image_index": len(sheets) + k + 1,
                        "kind": "source_evidence_not_rendered_short"} for k, path in enumerate(source_images)]
    payload = {
        "duration_s": round(duration, 2),
        "cuts_s": cuts,
        "end_card_s": end_card_s,
        "layout": {"top": "defendant", "bottom": "boyd"},
        "sheets": [{"file": p.name, "image_index": k + 1,
                    "frames": [f"{t:.2f}" for t, _ in samples[k * COLS * ROWS:(k + 1) * COLS * ROWS]]}
                   for k, p in enumerate(sheets)],
        "kept_lines": lines,
    }
    if story:
        payload["story"] = story
    if evidence_images:
        payload["source_evidence_images"] = evidence_images
    user = json.dumps(payload, ensure_ascii=False)
    reply = analyzer.render_watch(user, [*sheets, *source_images])
    result = verdict(reply)
    result.update({"version": VERSION, "sheets": [str(p) for p in sheets], "frames": len(samples),
                   "lines": len(lines), "raw": reply,
                   "review_scope": "sampled rendered frames with selected source evidence; no audio review"})
    if story:
        result["story"] = story
    if evidence_images:
        result["source_evidence_images"] = evidence_images
    (out_dir / "render_watch.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
