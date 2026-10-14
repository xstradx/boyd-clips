"""Watch the finished house long-form the way a viewer would, and say whether it needs another edit.

Nathan 2026-10-03: *"why not just be the pro editer that edits bassed off knowing this like the back of their hand"*,
and on the old watch step: "I 'watch' through frames, the transcript and timing ... fix these limits". The planner's
editor pass only reads the plan; nothing looked at the render. This does, deliberately and the same way every time:

- the picture: a frame every STEP_S seconds of the whole video, plus one just after every shot change and every
  overlay, on labelled contact sheets (video time, part, source second, shot);
- the sound: every caption line from the render's own subtitle file (body.ass), on the video clock;
- the pacing, measured: how long each shot holds, the longest stretches with no shot change and no graphic, how
  long each part runs.

A vision call selected by analysis.watch_backend (Codex, or the main backend; the main backend is also the
fallback, and must support images) reviews it as a stranger on YouTube - does the
opening hook, where would they leave, what is confusing, does every graphic help, does it end where the story ends -
and answers ship or revise, with notes pinned to video time and source seconds. `house_plan.py --revise WATCH.json`
turns the notes into one revision of the plan; `boyd house DIR --stage render` runs the loop (render -> watch ->
revise -> render -> watch) once.

    python tools/house_watch.py HOUSE_DIR [--video FINAL.mp4] [--reuse]

Writes HOUSE_DIR/_watch/ (sheets, WATCH.json, WATCH.txt). Exit 0 = ship, 5 = revise, 2 = could not watch.
A passing watch is evidence about the video, not proof it is good: Nathan still watches it.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import logging
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

LOG = logging.getLogger("house_watch")
VERSION = "house-watch-2026-10-03-v1"
STEP_S = 5.0                 # one frame every 5 s of the whole video
MIN_GAP_S = 1.2              # extra frames closer than this to a kept one are dropped
SETTLE_S = 1.3               # a shot-change frame is taken this long after the change
TILE_W, TILE_H, LABEL_H = 400, 225, 30
COLS, ROWS = 5, 4            # 20 frames a sheet
QUIET_S = 25.0               # a stretch this long with no shot change and no graphic is listed for the editor
from boydclips.house import WATCH_NOT_REVIEWED_RC, owner_hold, render_provenance

RC_SHIP, RC_REVISE, RC_FAIL, RC_NOT_WATCHED = 0, 5, 2, WATCH_NOT_REVIEWED_RC

from boydclips.creative_direction import current as creative_direction

SYSTEM = creative_direction() + "\n\n" + """You are the senior editor of Texas Trial Tracker, a YouTube channel that turns Judge Stephanie Boyd's
Zoom-streamed hearings into documentary-style long-form videos. The video below is RENDERED - this is the last look
before the owner sees it. Watch it the way a stranger scrolling YouTube would, who has never seen a court clip.

You get: contact sheets of frames from the finished video (each labelled with its video time, the part - COLD OPEN,
STING, INTRO, BODY, OUTRO - and for the body the source second and the shot), every caption line on the video clock
(that is what is said), the plan's story beats and graphics, and pacing that was measured (shot lengths, the longest
stretches with no shot change and no graphic).

Judge it as a pro editor in this niche (the owner: "be the pro editor that edits based off knowing this like the
back of their hand"; "remember you're telling a story with your editing"; "don't just add stuff"; "if you can make
the video more entertaining then always go ahead and do that"):
- Opening: do the cold open and the intro make a stranger need to know what happens? Does the cold open give away
  what the intro then teases? Does the intro feel built for THIS case, or like the same intro every video (the
  owner: "is that still a template?? id want it to make it")? Its scenes are listed; they can be re-composed.
- Retention: where would a viewer leave? A long hold on one face while the talk goes nowhere, paperwork, the same
  thing said twice, a stretch nobody would explain to a friend. Say what would fix it there.
- Clarity: is there a moment a stranger would not understand (who is who, a term, what was just decided)?
- Graphics: does each one tell the viewer something the footage and captions don't? Is any covering a face, on the
  wrong person, unreadable, or contradicting what is said?
- Climax and ending: does the climax land clean on a face? Does the video end where the story ends - on the beat that
  lands - or trail into procedure?
- Defects you can see: a black or frozen frame, a caption over a face, a broken shot. Two-shots SLIDE in and out
  over about half a second, so a frame within ~1 s of a shot change can show a split part-way across: that is the
  transition, not a defect. Call a split broken only when frames well inside the shot show it.

The current body-layout constraint in spec/HOUSE_EDIT.md is to keep both people visible, with at most one
full-screen single shot per segment. A sustained two-shot follows that choice; do not recommend repeated
speaker switching. Judge pacing from the substance and propose cuts at complete thoughts within that layout.

The hearing is real court: it plays in order and is never re-ordered; a fix can leave out a stretch, change where the
story starts or ends, choose which face is held, add or drop a push-in, a graphic or a report page, or change the
intro or cold open. Every fact on screen must be said in the hearing - the intro's facts were already checked against
the full transcript (their sources are listed; the captions only cover the edited part), so do not call a listed
fact unsupported. Do not invent problems: if it works, say ship.
Verdict "revise" only when a change would clearly make it better for a viewer; small taste points go in notes with
severity "low" and do not by themselves justify a revision."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "viewer_summary", "opening", "ending", "notes"],
    "properties": {
        "verdict": {"type": "string", "enum": ["ship", "revise"]},
        "viewer_summary": {"type": "string"},
        "opening": {"type": "object", "additionalProperties": False, "required": ["works", "note"],
                    "properties": {"works": {"type": "boolean"}, "note": {"type": "string"}}},
        "ending": {"type": "object", "additionalProperties": False, "required": ["works", "note"],
                   "properties": {"works": {"type": "boolean"}, "note": {"type": "string"}}},
        "notes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["final_s", "src_a", "src_b", "kind", "severity", "problem", "fix"],
            "properties": {
                "final_s": {"type": "number"},
                "src_a": {"type": "number"}, "src_b": {"type": "number"},      # -1 outside the body
                "kind": {"type": "string", "enum": ["opening", "drag", "confusing", "graphic", "defect", "climax",
                                                    "ending", "other"]},
                "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                "problem": {"type": "string"}, "fix": {"type": "string"}}}},
    },
}


# ------------------------------------------------------------------ the timeline
def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


class Timeline:
    """<final>.timeline.json (written by house_longform.py finish / timeline): parts, body -> source map, shots."""

    def __init__(self, rec: dict):
        self.rec = rec
        self.parts = {k: tuple(v) for k, v in rec["parts"].items()}
        self.b0 = self.parts["body"][0]
        self.body_t = [x[0] for x in rec["body_src"]]
        self.src_t = [x[1] for x in rec["body_src"]]
        self.shots = rec["shots"]
        self.inserts = rec.get("inserts", [])           # [video start, video end, src a, src b, "replay"]

    def part(self, t: float) -> str:
        for k in ("cold_open", "sting", "intro", "body", "outro"):
            a, b = self.parts[k]
            if a <= t < b:
                return k
        return "outro"

    def src_of(self, t: float) -> float | None:
        """Source second shown at video time t (body only)."""
        if self.part(t) != "body":
            return None
        for f0, f1, sa, sb, _ in self.inserts:          # inside a replay: the moment being replayed
            if f0 <= t < f1:
                rw = max(0.0, (f1 - f0) - (sb - sa))         # the rewind first (it shows the moment's end), then it
                return round(sb if t - f0 < rw else sa + (t - f0 - rw), 2)
        i = bisect.bisect_right(self.body_t, t - self.b0) - 1
        return self.src_t[max(0, i)]

    def final_of(self, s: float) -> float | None:
        """Video time where source second s is shown; the next shown second when s was trimmed; None outside."""
        if not self.src_t or s < self.src_t[0] - 0.5 or s > self.src_t[-1] + 0.5:
            return None
        i = bisect.bisect_left(self.src_t, s)
        i = min(i, len(self.src_t) - 1)
        return self.b0 + self.body_t[i]

    def shot_at(self, t: float) -> str:
        for f0, f1, *_ in self.inserts:
            if f0 <= t < f1:
                return "replay"
        for a, b, kind in self.shots:
            if a <= t < b:
                return kind
        return ""


# ------------------------------------------------------------------ inputs
def parse_ass(path: Path) -> list[tuple[float, float, str]]:
    """Dialogue lines of an .ass file as (start, end, text) in seconds, override tags and line breaks removed."""
    out = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        f = line.split(",", 9)
        if len(f) < 10:
            continue

        def sec(x):
            h, m, s = x.strip().split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
        text = re.sub(r"\{[^}]*\}", "", f[9]).replace("\\N", " ").replace("\\n", " ").strip()
        if text:
            out.append((sec(f[1]), sec(f[2]), " ".join(text.split())))
    return sorted(out)


def resolve(house: Path, video: Path | None) -> tuple[Path, Path]:
    """(the final video, the folder it was rendered in - holds the plan, body.ass and the timeline)."""
    if video is None:
        rj = house / "RENDER.json"
        if rj.is_file():
            video = Path(json.loads(rj.read_text(encoding="utf-8"))["final"])
        else:
            video = house / "house_longform.mp4"
    if not video.is_file():
        raise SystemExit(f"house_watch: no rendered video at {video}")
    return video, video.parent


def ensure_timeline(video: Path, wdir: Path) -> Timeline:
    tl = video.with_name(video.name + ".timeline.json")
    if not tl.is_file():                       # rendered before the finish wrote it: make it from the plan (no render)
        LOG.info("no %s; writing it with house_longform.py timeline", tl.name)
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "house_longform.py"), "timeline",
                            "--plan", str(wdir / "EDIT_PLAN.json"), "--out", video.name],
                           capture_output=True, text=True, errors="replace")
        if r.returncode or not tl.is_file():
            raise SystemExit(f"house_watch: could not write the timeline ({r.returncode}): {r.stderr[-800:]}")
    return Timeline(json.loads(tl.read_text(encoding="utf-8")))


def render_stamp(plan_path: Path, words_path: Path) -> str:
    """house_longform.plan_stamp(): the plan file's bytes + the words file's bytes."""
    h = hashlib.sha256(plan_path.read_bytes())
    h.update(words_path.read_bytes() if words_path.is_file() else b"")
    return h.hexdigest()


def media_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


# ------------------------------------------------------------------ what to look at
def overlay_times(plan: dict, tl: Timeline) -> list[tuple[float, str]]:
    """Video time of every graphic in the body (source 'at' mapped through the timeline)."""
    out = []
    for o in plan.get("overlays", []):
        if o.get("at") is None:
            continue
        t = tl.final_of(float(o["at"]))
        if t is not None:
            label = o["payload"][0] if o["kind"] in ("popup", "banner") else o["payload"][-1]
            out.append((t, f"{o['kind']}: {label}"))
    for p in plan.get("pages", []):
        t = tl.final_of(float(p["on"]))
        if t is not None:
            out.append((t, f"page: {p['title']}"))
    for f0, f1, sa, sb, _ in tl.inserts:
        out.append((f0, f"replay of src {sa:.0f}-{sb:.0f} (rewind, then the moment again)"))
    for r in plan.get("punches", []):
        t = tl.final_of(float(r[0]))
        if t is not None:
            out.append((t, "punch-in"))
    return sorted(out)


def sample_times(tl: Timeline, graphics: list[tuple[float, str]]) -> list[float]:
    """The frames the editor sees: every moment that matters (a shot once it has settled, each graphic once it is
    up, the start of every part, the last second) first, then a frame every STEP_S seconds wherever those leave a
    gap. No frame is taken mid-slide."""
    total = tl.rec["total_s"]
    # a shot-change frame once a split's slide-in (house_longform SLIDE 0.45 s) has settled: a frame at +0.6 s caught
    # the sneaker case's 8:55 split mid-slide and the editor called it broken (2026-10-03)
    key = [a + SETTLE_S for a, b, _ in tl.shots if b - a > SETTLE_S + 0.5]
    key += [t + 1.0 for t, _ in graphics]                              # each graphic once it is up
    key += [a + 0.4 for a, b in tl.parts.values()]                     # the first moments of every part
    key.append(total - 0.6)
    even = [k * STEP_S + 0.5 for k in range(int(total // STEP_S) + 1)]
    starts = [a for a, b, _ in tl.shots]

    def settle(t):
        i = bisect.bisect_right(starts, t) - 1
        return starts[i] + SETTLE_S if i >= 0 and t < starts[i] + SETTLE_S else t

    kept: list[float] = []
    for t in sorted(settle(x) for x in key if 0 <= x < total):
        if not kept or t - kept[-1] >= MIN_GAP_S:
            kept.append(t)
    for t in (settle(x) for x in even if 0 <= x < total):
        i = bisect.bisect_left(kept, t)
        near = [abs(kept[j] - t) for j in (i - 1, i) if 0 <= j < len(kept)]
        if not near or min(near) >= MIN_GAP_S:
            kept.insert(i, t)
    return kept


def quiet_stretches(tl: Timeline, graphics: list[tuple[float, str]]) -> list[tuple[float, float]]:
    """Body stretches of QUIET_S or more with no shot change and no graphic appearing, longest first."""
    a0, a1 = tl.parts["body"]
    events = sorted({a for a, b, _ in tl.shots} | {t for t, _ in graphics} | {a0, a1})
    gaps = [(x, y) for x, y in zip(events, events[1:]) if y - x >= QUIET_S and a0 <= x < a1]
    return sorted(gaps, key=lambda g: g[0] - g[1])


def frame_label(t: float, tl: Timeline) -> str:
    part = tl.part(t)
    if part != "body":
        return f"{fmt(t)} {part.upper().replace('_', ' ')}"
    s = tl.src_of(t)
    return f"{fmt(t)} BODY src {s:.0f} {tl.shot_at(t)}"


def intro_scenes(intro: dict) -> list[dict]:
    """The intro's scenes; the classic order for a plan without them."""
    if intro.get("scenes"):
        return intro["scenes"]
    b = intro.get("beats", {})
    return [{"kind": "live", "at": ""}] + [{"kind": k, "at": b.get(k, "")} for k in ("freeze", "desk", "paper", "card")]


def build_sheets(video: Path, times: list[float], tl: Timeline, out_dir: Path) -> list[Path]:
    from PIL import Image, ImageDraw, ImageFont
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("sheet_*.jpg"):
        old.unlink()
    try:
        font = ImageFont.truetype("arialbd.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    per = COLS * ROWS
    sheets = []
    for s in range(0, len(times), per):
        chunk = times[s:s + per]
        sheet = Image.new("RGB", (COLS * TILE_W, ROWS * (TILE_H + LABEL_H)), (30, 30, 30))
        draw = ImageDraw.Draw(sheet)
        for k, t in enumerate(chunk):
            x, y = (k % COLS) * TILE_W, (k // COLS) * (TILE_H + LABEL_H)
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                                "-vf", f"scale={TILE_W}:{TILE_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               capture_output=True)
            if len(r.stdout) == TILE_W * TILE_H * 3:
                sheet.paste(Image.frombytes("RGB", (TILE_W, TILE_H), r.stdout), (x, y + LABEL_H))
            else:
                draw.text((x + 10, y + LABEL_H + 90), "NO FRAME", fill=(255, 80, 80), font=font)
            draw.text((x + 6, y + 6), frame_label(t, tl), fill=(255, 225, 0), font=font)
        p = out_dir / f"sheet_{s // per + 1:02d}.jpg"
        sheet.save(p, quality=85)
        sheets.append(p)
    return sheets


def watch_input(plan: dict, tl: Timeline, captions: list[tuple[float, float, str]],
                graphics: list[tuple[float, str]], sheets: list[Path], times: list[float]) -> str:
    """Everything the editor reads besides the pictures, as plain text."""
    def source_label(t):
        source = tl.src_of(t)
        # Dissolves overlap adjacent parts. The first body shot can begin
        # while the sting is still visible, where no hearing second applies.
        return f"{source:.0f}" if source is not None else "transition"

    b0 = tl.b0
    parts = ", ".join(f"{k.replace('_', ' ')} {fmt(a)}-{fmt(b)} ({b - a:.0f} s)" for k, (a, b) in tl.parts.items())
    lines = [f"VIDEO: {fmt(tl.rec['total_s'])} total. Parts: {parts}.", "",
             "STORY BEATS (source seconds -> video time):"]
    for st in plan.get("story", []):
        v = tl.final_of(st[0])
        lines.append(f"  {st[2]:10s} src {st[0]:.0f}-{st[1]:.0f}  video {fmt(v) if v is not None else '-'}  {st[3]}")
    cold = plan.get("cold_open_parts") or [plan["cold_open"]]
    opening = plan.get("opening") or {}
    if opening.get("mode") == "narrated":
        # This mode replaces the courtroom cold open and omits the case-file
        # intro. Supplying the unused intro script misdescribed the render.
        lines += ["", "COLD OPEN: narrated setup", f"OPENING NARRATION: {opening.get('script', '')}",
                  "CASE-FILE INTRO: omitted by the selected opening mode.", "OPENING FACT SOURCES:"]
        lines += [f"  {s.get('fact', '')} <- transcript {s.get('a')}-{s.get('b')}"
                  for s in opening.get("source_evidence", [])] or ["  none listed"]
    else:
        lines += ["", "COLD OPEN: source " + " + ".join(f"{a:.1f}-{b:.1f}" for a, b in cold)]
        if not opening:
            lines += [f"INTRO NARRATION: {plan.get('intro', {}).get('vo_script', '')}",
                      "INTRO SCENES: " + " -> ".join(
                          x["kind"] + (f"@{x['at']}" if x.get("at") else "")
                          for x in intro_scenes(plan.get("intro") or {})),
                      "INTRO FACT SOURCES (checked against the full hearing transcript):"]
            src = (plan.get("intro") or {}).get("sources") or {}
            lines += [f"  {fact} <- transcript {where}" for fact, where in
                      (src.items() if isinstance(src, dict) else []) if fact != "date"] or ["  none listed"]
        else:
            lines += ["CASE-FILE INTRO: omitted by the selected opening mode."]
    lines += ["",
              "GRAPHICS IN THE BODY (video time):"]
    lines += [f"  {fmt(t)}  {g}" for t, g in graphics] or ["  none"]
    shot_lens = [b - a for a, b, _ in tl.shots]
    lines += ["", f"SHOTS: {len(tl.shots)} in the body; median {sorted(shot_lens)[len(shot_lens) // 2]:.1f} s, "
              f"longest {max(shot_lens):.1f} s." if shot_lens else "SHOTS: none measured"]
    longest = sorted(tl.shots, key=lambda r: r[0] - r[1])[:6]
    for a, b, kind in longest:
        lines.append(f"  {fmt(a)}-{fmt(b)} ({b - a:.0f} s) on {kind}, src {source_label(a + 0.1)}")
    quiet = quiet_stretches(tl, graphics)
    lines += ["", f"QUIET STRETCHES (>= {QUIET_S:.0f} s with no shot change and no graphic): {len(quiet)}"]
    lines += [f"  {fmt(a)}-{fmt(b)} ({b - a:.0f} s), src {source_label(a + 0.1)}-{source_label(b - 0.1)}"
              for a, b in quiet[:8]]
    lines += ["", "CAPTIONS (what is said; video time):"]
    for a, b, text in captions:
        lines.append(f"  {fmt(b0 + a)}  {text}")
    lines += ["", "SHEETS: " + "; ".join(
        f"{p.name} = {fmt(times[k * COLS * ROWS])}-{fmt(times[min(len(times), (k + 1) * COLS * ROWS) - 1])}"
        for k, p in enumerate(sheets))]
    return "\n".join(lines)


# ------------------------------------------------------------------ the judge
def judge_call(user: str, sheets: list[Path]) -> tuple[dict | None, str]:
    """One review by the configured judge - a different model from the planner (analysis.watch_backend, default
    Codex gpt-6.1-sol on Nathan's ChatGPT login). If it fails, the main backend reviews instead and the verdict says
    which judge it came from. (None, why) when nothing could watch."""
    from boydclips.config import load_config
    from boydclips.llm import BackendError, CodexCliBackend, build_backend, model_vision_enabled
    if not model_vision_enabled():
        return None, "model_vision_disabled"
    cfg = load_config()
    tries = []
    wb = cfg.get("analysis.watch_backend", "codex_cli")
    if wb not in ("codex_cli", "main"):
        LOG.error("analysis.watch_backend %r is not codex_cli or main; using the main backend", wb)
    if wb == "codex_cli":
        tries.append((f"codex_cli {cfg.get('analysis.watch_model', 'gpt-6.1-sol')}",
                      lambda: CodexCliBackend(model=cfg.get("analysis.watch_model", "gpt-6.1-sol"),
                                              effort=cfg.get("analysis.watch_effort", "high"),
                                              timeout_s=int(cfg.get("analysis.watch_timeout_s", 900)), attempts=1,
                                              log=LOG, provider=None)))
    tries.append((f"{cfg.get('analysis.backend')} {cfg.get('analysis.model')} (fallback)",
                  lambda: build_backend(cfg, log=LOG)))
    for name, make in tries:
        try:
            backend = make()
            if not getattr(backend, "supports_images", False):
                LOG.error("judge %s cannot see images", name)
                continue
            LOG.info("watch-back call (%s, %d sheets) ...", name, len(sheets))
            return backend.complete(SYSTEM, user, SCHEMA, "house_watch", images=sheets), name
        except (BackendError, OSError) as exc:
            LOG.error("judge %s failed: %s", name, str(exc)[:400])
    return None, "none"


# ------------------------------------------------------------------ main
def record_not_reviewed(house: Path, video: Path, video_sha256: str) -> None:
    """Preserve old verdicts as history and write the current unresolved state."""
    out_dir = house / "_watch"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ("WATCH.json", "WATCH.txt"):
        old = out_dir / name
        if old.is_file():
            data = old.read_bytes()
            digest = hashlib.sha256(data).hexdigest()[:16]
            historical = old.with_name(f"{old.stem}.model-vision-history.{digest}{old.suffix}")
            if not historical.exists():
                historical.write_bytes(data)
    reason = "Nathan disabled Claude/Codex vision; visual/editorial review remains unresolved."
    result = {"version": VERSION, "verdict": "not_reviewed", "ok": None,
              "judge": "none", "video": str(video), "video_sha256": video_sha256,
              "skipped": "model_vision_disabled",
              "reason": reason, "editorial_review_required": True}
    (out_dir / "WATCH.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out_dir / "WATCH.txt").write_text(
        f"WATCH-BACK NOT REVIEWED ({video})\n{reason}\n"
        "Run local media checks; review the exact video with audio before approval.\n",
        encoding="utf-8")


def review_text(res: dict) -> str:
    out = [f"WATCH-BACK {res['verdict'].upper()}  ({res['video']})", f"judge: {res.get('judge', '?')}", "",
           res["viewer_summary"], "",
           f"opening: {'works' if res['opening']['works'] else 'DOES NOT WORK'} - {res['opening']['note']}",
           f"ending:  {'works' if res['ending']['works'] else 'DOES NOT WORK'} - {res['ending']['note']}", ""]
    for x in res["notes"]:
        src = f"src {x['src_a']:.0f}-{x['src_b']:.0f}" if x["src_b"] > 0 else "outside the body"
        out.append(f"[{x['severity']:6s} {x['kind']:9s}] {fmt(x['final_s'])} ({src}): {x['problem']}")
        out.append(f"{'':19s}fix: {x['fix']}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("house_dir", type=Path)
    ap.add_argument("--video", type=Path, default=None, help="the final video (default: RENDER.json's)")
    ap.add_argument("--reuse", action="store_true",
                    help="reuse the saved answer when the inputs are identical (no model call)")
    ap.add_argument("--no-brain", action="store_true", help="build the sheets and the input only")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    house = a.house_dir.resolve()
    if owner_hold(house) or (a.video is not None and owner_hold(a.video)):
        LOG.error("Nathan HOLD: this case is excluded until he asks to resume")
        return RC_FAIL
    video, wdir = resolve(house, a.video)
    try:
        provenance = render_provenance(video, house)
        tl = Timeline(provenance["timeline"])
        if abs(media_duration(video) - tl.rec["total_s"]) > 0.5:
            raise ValueError(f"the timeline does not match {video}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        LOG.error("render provenance failed: %s", exc)
        return RC_FAIL
    from boydclips.llm import model_vision_enabled
    if not a.no_brain and not model_vision_enabled():
        record_not_reviewed(house, video, provenance["final_sha256"])
        LOG.info("Claude/Codex vision disabled: %s is NOT reviewed", video)
        return RC_NOT_WATCHED
    plan_path = wdir / "EDIT_PLAN.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    stamp = render_stamp(plan_path, wdir / "words_large.json")
    if tl.rec.get("plan_sha256") != stamp:
        LOG.error("the timeline was written for another version of %s; the video may be stale", plan_path)
        return RC_FAIL
    if abs(media_duration(video) - tl.rec["total_s"]) > 0.5:
        LOG.error("the timeline does not match %s (re-rendered since?)", video)
        return RC_FAIL
    ass = wdir / "body.ass"
    if not ass.is_file():
        LOG.error("no %s - the captions are what the editor hears", ass)
        return RC_FAIL
    captions = parse_ass(ass)
    graphics = overlay_times(plan, tl)
    times = sample_times(tl, graphics)
    out_dir = house / "_watch"
    for stale in ("WATCH.json", "WATCH.txt"):  # a failed watch must not leave the last verdict looking current
        (out_dir / stale).unlink(missing_ok=True)
    LOG.info("watch: %d frames over %s, %d caption lines, %d graphics", len(times), fmt(tl.rec["total_s"]),
             len(captions), len(graphics))
    sheets = build_sheets(video, times, tl, out_dir)
    user = watch_input(plan, tl, captions, graphics, sheets, times)
    (out_dir / "watch_input.txt").write_text(SYSTEM + "\n\n=====USER=====\n" + user, encoding="utf-8")
    if a.no_brain:                             # not watched: never the ship code
        LOG.info("--no-brain: %d sheets and the input are in %s (NOT watched)", len(sheets), out_dir)
        return RC_NOT_WATCHED
    sha = hashlib.sha256((SYSTEM + user).encode("utf-8"))
    for p in sheets:
        sha.update(p.read_bytes())
    sha = sha.hexdigest()
    saved_p = out_dir / "brain_watch.json"
    saved = json.loads(saved_p.read_text(encoding="utf-8")) if saved_p.is_file() else None
    if a.reuse and saved and saved.get("input_sha256") == sha:
        reply, judge = saved["answer"], saved.get("judge", "unknown (saved)")
        LOG.info("--reuse: the saved answer is for these exact inputs")
    else:
        reply, judge = judge_call(user, sheets)
        if reply is None:
            return RC_FAIL
        saved_p.write_text(json.dumps({"input_sha256": sha, "answer": reply, "judge": judge}, indent=1,
                                      ensure_ascii=False), encoding="utf-8")
    res = dict(reply)
    # a "revise" with no medium/high note is a ship; a high note with "ship" is still a revise
    weight = {x["severity"] for x in res["notes"]}
    broken_frame = not res["opening"]["works"] or not res["ending"]["works"]
    if res["verdict"] == "revise" and not weight & {"high", "medium"} and not broken_frame:
        res["verdict"] = "ship"
        res["verdict_note"] = "revise with only low notes -> ship"
    elif res["verdict"] == "ship" and ("high" in weight or broken_frame):
        res["verdict"] = "revise"
        res["verdict_note"] = "ship with a high note or an opening/ending that does not work -> revise"
    res.update({"version": VERSION, "judge": judge, "video": str(video), "frames": len(times),
                "sheets": [str(p) for p in sheets],
                "timeline": {"path": str(video.with_name(video.name + ".timeline.json")), "plan_sha256": stamp}})
    (out_dir / "WATCH.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / "WATCH.txt").write_text(review_text(res), encoding="utf-8")
    # Keep review observations as evidence. Repeated taste notes do not automatically become standing rules.
    # (Nathan 2026-10-04: "did you fix the root causes of that?")
    try:
        log_p = ROOT / "state" / "watch_log.jsonl"
        log_p.parent.mkdir(exist_ok=True)
        with open(log_p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"house": house.name, "video": str(video), "judge": judge, "verdict": res["verdict"],
                                 "revised_plan": bool(plan.get("watch_revision")),
                                 "opening_works": res["opening"]["works"], "ending_works": res["ending"]["works"],
                                 "notes": [{k: x[k] for k in ("kind", "severity", "problem")} for x in res["notes"]]},
                                ensure_ascii=False) + "\n")
    except OSError as exc:
        LOG.warning("could not append to the watch log: %s", exc)
    LOG.info("watch-back: %s (%d notes) -> %s", res["verdict"].upper(), len(res["notes"]), out_dir / "WATCH.txt")
    return RC_SHIP if res["verdict"] == "ship" else RC_REVISE


def scoped_main(argv=None) -> int:
    """main() with this case's model calls billed to its own spend ledger entry / cap."""
    from boydclips import case_lock, llm
    args = [x for x in (argv if argv is not None else sys.argv[1:]) if not x.startswith("-")]
    folder = Path(args[0]) if args else Path(".")
    with llm.case_scope(case_lock.folder_key(folder)):
        return main(argv)


if __name__ == "__main__":
    raise SystemExit(scoped_main())
