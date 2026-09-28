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
import re
import subprocess
from pathlib import Path
from typing import Any, Sequence

VERSION = "render-watch-2026-09-28-v3"

STEP_S = 1.5
TILE_W, TILE_H = 360, 640
COLS, ROWS = 4, 2
LABEL_H = 34
RULER_FRAC = 0.20                      # a face centre outside +/-20 % of the tile width is off-centre
RULER_PX = int(TILE_W * RULER_FRAC)
FIX_WINDOW_S = 2.0                     # a caption fix matches words within this distance of its t

PROMPT = """You are a picky short-form video editor doing the last look at a finished
YouTube Short before it posts. The channel clips Judge Stephanie Boyd's public
court livestream. You are given contact sheets of frames from the RENDERED
Short, each frame labelled with its time in seconds (and CUT-/CUT+ for the
frames either side of an edit, SIDE where the caption moves to the other
half, OPEN for the first second, END CARD, LAST),
plus the edit plan: every kept line with its time in the Short and the
speaker the pipeline attributed it to.

The intended picture:
- a fixed 50/50 vertical stack: the DEFENDANT fills the TOP half, JUDGE BOYD
  (black robe, flag and county seal behind her) fills the BOTTOM half;
- each person is centred left-to-right in their own half, face fully in frame;
- captions are 2-4 word white cards with the spoken word in red, sitting just
  above the divider when the defendant (top) is speaking and just below it
  when Boyd (bottom) is speaking - a caption belongs on the half of the
  person whose words it is;
- a GREY caption centred ON the divider (straddling the seam) is someone who
  is in neither tile - a lawyer, the clerk, a probation officer (speaker
  "other" in the plan). It is NOT the defendant's line and NOT Boyd's;
- each kept line's "caption" field says where that caption was drawn
  ("above", "below", or "seam" = grey on the divider). The position and
  colour are measured on the pixels by a separate gate, and grey is hard to
  tell from white in these small frames, so take the field as fact. Your
  caption job is whether that placement matches who is ACTUALLY speaking;
- short punch-ins (a zoom on a key line) are intentional; a soft blurred band
  at the edge of a tile is intentional fill when the subject was re-centred;
- the Short ends on the payoff line, then a "FULL VIDEO OUT NOW" end card.

The speaker labels in the plan come from automatic attribution and CAN BE
WRONG. Do not trust them over the picture: judge who is talking from the
dialogue logic and from whose mouth is open / who is visibly speaking in the
frames around that caption.

Centring ruler: each half carries small marks on its top and bottom edges -
cyan = the tile's centre line, magenta = 20 % of the tile width either side.
Judge centring against the marks, not by feel. Framing is about the CROP,
not the person's movement:
- the face centre sits outside the magenta marks in most frames of a stretch
  (the crop is placed wrong) = critical;
- the person briefly leans or turns out of the band for one or two frames
  while the crop holds = minor;
- the crop slowly sliding to follow a person who moved is intentional (a
  subtle eased pan), not a fault - unless it jitters or overshoots.

Look at every frame. Report each real problem as {t, what, severity}:
- critical = Nathan would reject the Short on sight. Examples: the wrong
  person in a tile or the same person in both; a face cut off by a crop, or a
  crop that keeps a face off-centre (see the ruler); a caption on the half of the person who is NOT
  saying those words; a caption covering eyes or mouth; a frozen, black,
  duplicated or garbage tile; a smeared or blurred person in frames MORE than
  1 s apart (a lasting fault); the end card covering the punchline while it
  is still being said; text that is unreadable.
- minor = noticeable but would not stop the post (a slightly soft frame, a
  caption a little close to a chin, an awkward but acceptable crop, motion
  blur on a person who is moving - a lean, a turn, a gesture - seen in one
  frame or in frames under 1 s apart: that is the court's webcam, not the
  edit).
Report a blur and a caption problem as separate issues, each with its own
severity.
Name the time of the frame that shows it and say exactly what is wrong and on
which half. For a caption on the wrong half, also give caption_fixes: the
exact caption words of the misattributed stretch (as spoken, in order), a t
inside it, and who really says them (boyd / defendant / other). Do not report things that are fine. Do not invent problems you
cannot see; if the Short is clean, return an empty issues list.

Then the first-second verdict: looking only at the OPEN frames and the first
caption, would a stranger scrolling past stop on this opening? stops_scroll
true/false and one sentence why. If the opening frames are visually broken or
dead (black, frozen, nobody visible, no caption), also add a critical issue at
t=0.

summary: one or two sentences, the editor's overall read.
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
                "required": ["t", "what", "severity"],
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
                side = {"center": "seam"}.get(str(c.get("side") or "center"), str(c.get("side")))
                if side not in sides:
                    sides.append(side)
        rows.append({"t": [t0, t1], "speaker": beat.get("speaker"), "text": beat.get("text"),
                     **({"caption": "/".join(sides)} if sides else {}),
                     **({"key_line": True} if beat.get("key") else {})})
    return rows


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
    fs = result.get("first_second") or {}
    out = [f"  watch: {'PASS' if result.get('ok') else 'HOLD'} - {result.get('summary') or ''}".rstrip(),
           f"  first second: {'stops' if fs.get('stops_scroll') else 'does NOT stop'} a scroller - {fs.get('why', '')}"]
    out += [f"  CRITICAL {float(i['t']):.1f}s: {i['what']}" for i in result.get("critical") or []]
    out += [f"  minor {float(i['t']):.1f}s: {i['what']}" for i in result.get("minor") or []]
    return out


def watch(analyzer: Any, video: Path, plan: dict[str, Any], duration: float,
          out_dir: Path, end_card_s: float | None = None) -> dict[str, Any]:
    """Sample, build the sheets, ask the brain, write render_watch.json."""
    samples = sample_times(duration, cut_points(plan.get("segments") or []), end_card_s,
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
    user = json.dumps({
        "duration_s": round(duration, 2),
        "cuts_s": cut_points(plan.get("segments") or []),
        "end_card_s": end_card_s,
        "layout": {"top": "defendant", "bottom": "boyd"},
        "sheets": [{"file": p.name, "frames": [f"{t:.2f}" for t, _ in samples[k * COLS * ROWS:(k + 1) * COLS * ROWS]]}
                   for k, p in enumerate(sheets)],
        "kept_lines": lines,
    }, ensure_ascii=False)
    reply = analyzer.render_watch(user, sheets)
    result = verdict(reply)
    result.update({"version": VERSION, "sheets": [str(p) for p in sheets], "frames": len(samples),
                   "lines": len(lines), "raw": reply})
    (out_dir / "render_watch.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
