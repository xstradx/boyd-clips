#!/usr/bin/env python
"""Arc stitcher: join several rendered house segments (and cards, the sting, an intro, an outro) into one long-form.

    python tools/house_arc.py ARC.json                  # check, render, measure; writes OUT, OUT.timeline.json, chapters
    python tools/house_arc.py ARC.json --check          # stamps, identity and chapters only (no render)
    python tools/house_arc.py ARC.json --allow-identity-mismatch "why"   # test arcs only; recorded in the timeline

ARC.json (relative paths are relative to the arc file):

    {"identity": {"so": "1150025", "cause_numbers": ["2022 CR 5859"]},   # optional; default: the first segment's
     "out": "arc.mp4",
     "first_chapter": "Cold open",       # the 0:00 chapter when the first part carries no chapter
     "crossfade_s": 0.3, "target_lufs": -14.0,
     "parts": [
       {"id": "cold", "kind": "segment", "render": ".../house_longform.mp4", "slice": "cold_open"},
       {"id": "sting", "kind": "clip", "file": "D:/Boyd Clips/boyd-brand/sting_topple.mp4"},
       {"id": "s1", "kind": "segment", "render": "...", "slice": "body", "src_range": [10780.0, 11489.4],
        "chapter": "Sept. 2022: the first hearing"},
       {"id": "jump1", "kind": "card", "file": "jump1.mp4", "chapter": "Oct. 2024: two years later"},
       {"id": "answer", "kind": "segment", "render": "...", "src_range": [6859.9, 6891.7], "ruling": true}],
     "overlays": [{"file": "card.png", "part": "s1", "at": 3.0, "dur": 2.5}]}

A segment is a slice of a finished house render. It is read through the render's <render>.timeline.json (written by
tools/house_longform.py): "slice" names one of its parts (cold_open, sting, intro, body, outro, all; default body),
"range" [a, b] is seconds inside that part, and "src_range" [a, b] is source-stream seconds (body only, via body_src).
Optional "timeline", "plan", "words" and "records" override where those files are looked up.

Refusals (the render does not start):
- stale: the timeline's plan_sha256 is not sha256(plan bytes + words_large.json bytes) - the same stamp
  house_longform.py writes - so the plan or words changed after the render; or the timeline describes a file of
  another length. A clip or card may carry <file>.stamp.json {"inputs": {path: sha256}}; a changed input refuses it.
- identity: every segment must carry a records-verified identity (RECORDS.json next to its plan, the plan's "records",
  or the part's "records" path) that shares the arc's SO number, or a cause number when no SO is on either side.
- chapters: chapters come from the parts marked "chapter" (the jump points). A chapter may not name or sit on the
  ruling (a part marked "ruling"); YouTube needs 0:00 first, three or more chapters and 10 s each.

Audio: every part is gain-normalised to target_lufs (integrated, measured on the part itself), equal-power
crossfades of crossfade_s at each join use the real audio either side of the cut when the source file has it, and a
join whose short-term loudness steps more than MAX_JUMP_LU is ridden on the longer side. Video: hard cuts on the
frame grid; a slice edge that is a part boundary of its render is moved to the measured cut frame (the timeline's
part times are audio lengths and can sit a frame off the picture cut).
After the render every number is measured again on the finished file: loudness per part and per join, black, frozen
and duplicate frames and dead air at each join, and a contact sheet of the frames either side of each join.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")      # no BLAS work here; its thread pools only cost memory
import numpy as np  # noqa: E402

FPS = 30
W, H = 1920, 1080
SR = 48000
TARGET_LUFS = -14.0
LUFS_TOL = 1.0
MAX_JUMP_LU = 1.5
XF_DEFAULT = 0.3
XF_MIN, XF_MAX = 0.2, 0.4
JOIN_WIN_S = 4.0            # short-term loudness window either side of a join
JOIN_GUARD_S = 0.2          # the crossfade zone left out of both windows
RIDE_HOLD_S, RIDE_RAMP_S = 4.0, 3.0
BLACK_Y = 18.0              # mean luma (0-255) under this is a black frame
FROZEN_DIFF = 0.25          # mean abs luma diff under this between neighbours is a repeated frame (reported)
MATCH_DIFF = 4.0            # sampled output vs source, mean abs full-range luma at 320x180; not temporal proof
DEAD_DB, DEAD_MAX_S = -45.0, 0.5
CHAPTER_MIN_S = 10
RULING_LEAD_S = 10.0        # no chapter may start this close before the ruling, or inside it
SPOILER = re.compile(r"\b(rul(ing|es|ed)|verdict|sentenc\w*|revok\w*|revocation|grant\w*|den(y|ies|ied)|dismiss\w*|"
                     r"decision|decides?|decided|outcome|answer|result|fate|acquit\w*|guilty|convict\w*)\b", re.I)


class Refused(SystemExit):
    """The arc cannot be built as written. The message says which part and why."""

    def __init__(self, msg):
        super().__init__("REFUSED: " + msg)
        self.msg = msg


# ---------------------------------------------------------------- media helpers

def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=kw.pop("text", True), **kw)


def probe(path) -> dict:
    r = _run(["ffprobe", "-v", "error", "-show_entries",
              "stream=codec_type,start_time,r_frame_rate,width,height,nb_frames,duration,pix_fmt,"
              "color_space,color_range,color_transfer,color_primaries:format=duration,start_time",
              "-of", "json", str(path)])
    if r.returncode:
        raise Refused(f"cannot read {path}: {r.stderr.strip()[:200]}")
    j = json.loads(r.stdout)
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    num, den = (v or {}).get("r_frame_rate", "30/1").split("/")
    fmt0 = float(j["format"].get("start_time", 0) or 0)
    fps = float(num) / float(den or 1)
    v0 = float((v or {}).get("start_time", fmt0) or fmt0) - fmt0
    dur = float(j["format"]["duration"])
    a0 = float((a or {}).get("start_time", fmt0) or fmt0) - fmt0
    try:
        aend = a0 + float((a or {})["duration"])
    except (KeyError, TypeError, ValueError):
        aend = dur
    try:                                     # the picture can end frames before the audio (timeline parts are audio)
        vend = v0 + int((v or {})["nb_frames"]) / fps
    except (KeyError, TypeError, ValueError):
        try:
            vend = v0 + float((v or {})["duration"])
        except (KeyError, TypeError, ValueError):
            vend = dur
    return {"dur": dur, "fps": fps, "has_audio": a is not None, "has_video": v is not None,
            "w": (v or {}).get("width"), "h": (v or {}).get("height"), "v0": v0, "vend": min(vend, dur + 1e-6),
            "a0": a0, "aend": min(aend, dur + 1e-6),
            **{k: (v or {}).get(k) for k in ("pix_fmt", "color_space", "color_range", "color_transfer", "color_primaries")}}


def read_audio(path, start: float, dur: float, *, info=None) -> np.ndarray:
    """dur seconds of 48 kHz stereo float audio; declared absence/EOF can pad, decoder failures cannot."""
    n = int(round(dur * SR))
    out = np.zeros((n, 2), np.float32)
    if n <= 0:
        return out
    info = info if info is not None else probe(path)
    if not info["has_audio"]:
        return out  # Explicitly absent stream, not an attempted decode replaced with silence.
    t0 = max(start, 0.0)
    a0, aend = float(info.get("a0", 0.0)), float(info.get("aend", info["dur"]))
    overlap = max(0.0, min(t0 + dur, aend) - max(t0, a0))
    if overlap <= 1.0 / SR:
        return out  # A requested handle entirely outside the declared audio interval.
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(start, 0):.6f}", "-i", str(path), "-t", f"{dur:.6f}",
                         "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or r.stderr.strip():
        raise Refused(f"audio decode failed for {path}: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    if len(r.stdout) % (2 * np.dtype(np.float32).itemsize):
        raise Refused(f"audio decode for {path}: malformed stereo PCM ({len(r.stdout)} bytes)")
    a = np.frombuffer(r.stdout, np.float32)
    a = a.reshape(-1, 2)
    if not len(a):
        raise Refused(f"audio decode for {path}: no samples inside the declared audio interval")
    if not np.isfinite(a).all():
        raise Refused(f"audio decode for {path}: non-finite PCM samples")
    # AAC duration/skip padding can differ by a codec frame; allow that known granularity, not an arbitrary gap.
    if len(a) + 2048 < int(round(overlap * SR)):
        raise Refused(f"audio decode for {path}: incomplete PCM ({len(a)} samples for {overlap:.3f} s)")
    m = min(n, len(a))
    out[:m] = a[:m]
    return out


def loudness(arr: np.ndarray) -> dict:
    """EBU R128 integrated loudness (LUFS) and true peak (dBTP) of a float stereo array, by ffmpeg's ebur128."""
    if len(arr) < int(0.45 * SR):
        return {"I": None, "TP": None}
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       input=np.ascontiguousarray(arr, np.float32).tobytes(), capture_output=True)
    err = r.stderr.decode("utf-8", "replace")
    if r.returncode or re.search(r"\b(?:error|failed|invalid data)\b", err, re.I):
        raise Refused(f"loudness measurement failed: {err[-300:].strip()}")
    at = err.rfind("Summary:")
    if at < 0:
        raise Refused("loudness measurement is missing its required summary")
    summ = err[at:]
    mi = re.search(r"I:\s+(-?[\d.]+|-inf)\s+LUFS", summ)
    mp = re.search(r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS", summ)
    if not mi or not mp:
        raise Refused("loudness measurement summary is missing integrated loudness or true peak")
    i_ = float(mi.group(1)) if mi.group(1) != "-inf" else -70.0
    tp = float(mp.group(1)) if mp.group(1) != "-inf" else -120.0
    return {"I": i_, "TP": tp}


def grid_filter(t0: float, ss: float, fps: float) -> str:
    """Frames on the time grid from t0: frame k is whatever the source shows at t0 + k/fps. A source with a missing
    timestamp (the games render drops one at 13.53 s) keeps its timing; counting frames would slide a frame."""
    return f"setpts=PTS-{t0 - ss:.6f}/TB,fps={fps:.6f}:start_time=0:round=near"


def _small_frames(path, f0, n, fps, size, filters, allow_short=False) -> np.ndarray:
    """Decode complete frames only; an explicit EOF allowance is for cut refinement, never join verification."""
    w, h = size
    t0 = max(f0, 0) / fps
    ss = max(t0 - 0.5 / fps, 0.0)
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ss:.6f}", "-i", str(path), "-frames:v", str(n),
                        "-vf", grid_filter(t0, ss, fps) + "," + filters, "-fps_mode", "passthrough",
                        "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode or r.stderr.strip():
        raise Refused(f"frame decode failed for {path}: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    a = np.frombuffer(r.stdout, np.uint8)
    if a.size % (w * h):
        raise Refused(f"frame decode for {path}: partial frame bytes ({a.size} bytes, {w * h} per frame)")
    k = a.size // (w * h)
    if k > n or (not allow_short and k != n):
        raise Refused(f"frame decode for {path}: expected {n} frames, got {k}")
    return a.reshape(k, h, w).astype(np.float32)


def gray_frames(path, f0: int, n: int, fps=FPS, size=(320, 180), *, allow_short=False) -> np.ndarray:
    """The original gray conversion for cut/black/freeze checks; mandatory windows must decode in full."""
    w, h = size
    return _small_frames(path, f0, n, fps, size, f"scale={w}:{h},format=gray", allow_short)


def comparison_frames(path, f0: int, n: int, fps=FPS, size=(320, 180), *, info=None) -> tuple[np.ndarray, dict]:
    """Compare in one matrix and 0..255 luma units, without guessing the transform that minimizes error.

    Untagged YUV uses the documented FFmpeg decoding defaults, not an assertion about its actual provenance.
    In particular house_cards.Out encodes RGB24 to untagged yuv420p through that default conversion.
    The YUV step is required: scale directly to format=gray does not normalize the matrix.
    """
    info = info if info is not None else probe(path)
    declared_matrix, declared_range = info.get("color_space"), info.get("color_range")
    absent = (None, "unknown", "unspecified")
    matrix = "bt601" if declared_matrix in absent else declared_matrix
    matrix = {"smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020"}.get(matrix, matrix)
    if matrix not in ("bt601", "bt709", "fcc", "smpte240m", "bt2020"):
        raise Refused(f"cannot normalize frame comparison matrix {declared_matrix!r} for {path}")
    pix = info.get("pix_fmt") or ""
    full_pixels = pix.startswith(("rgb", "bgr", "gbr", "yuvj"))
    input_range = ("pc" if full_pixels else "tv") if declared_range in absent else declared_range
    if input_range not in ("pc", "tv"):
        raise Refused(f"cannot normalize frame comparison range {declared_range!r} for {path}")
    w, h = size
    filters = (f"scale={w}:{h}:in_color_matrix={matrix}:out_color_matrix=bt709:"
               f"in_range={input_range}:out_range=tv,format=yuv420p,extractplanes=y")
    y = _small_frames(path, f0, n, fps, size, filters)
    full = np.clip((y - 16.0) * (255.0 / 219.0), 0.0, 255.0)
    semantics = {"declared_matrix": declared_matrix, "input_matrix": matrix,
                 "matrix_origin": "ffmpeg_default" if declared_matrix in absent else "stream_metadata",
                 "declared_range": declared_range, "input_range": input_range,
                 "range_origin": ("pixel_format_default" if full_pixels else "ffmpeg_default")
                 if declared_range in absent else "stream_metadata",
                 "output_matrix": "bt709", "luma_units": "full_range_0_255", "size": [w, h]}
    return full, semantics


def refine_cut(path, t: float, fps: float, v0: float = 0.0, span: int = 4) -> float:
    """The picture cut nearest t: the frame boundary inside +-span frames with the biggest change between the
    frames either side of it. Returns the time of the first frame after the cut."""
    g = int(round((t - v0) * fps))
    f0 = max(g - span - 1, 0)
    fr = gray_frames(path, f0, 2 * span + 2, fps, allow_short=True)
    if len(fr) < 3:
        return v0 + g / fps
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))      # d[i] = change from frame f0+i to f0+i+1
    i = int(np.argmax(d))
    return v0 + (f0 + i + 1) / fps


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- identity

def _norm_cause(c: str) -> str:
    s = re.sub(r"[^0-9A-Z]", "", str(c).upper())
    m = re.fullmatch(r"(\d{4})(CR|CV|PF|DC)0*(\d+)([A-Z]*)", s)
    return f"{m.group(1)}{m.group(2)}{int(m.group(3))}{m.group(4)}" if m else s


def _norm_so(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def read_identity(obj: dict | None, where: str) -> dict | None:
    if not isinstance(obj, dict):
        return None
    so = _norm_so(obj.get("so") or obj.get("so_number") or obj.get("sid"))
    causes = obj.get("cause_numbers") or obj.get("causes") or ([obj["cause"]] if obj.get("cause") else [])
    causes = sorted({_norm_cause(c) for c in causes if c})
    if not so and not causes:
        return None
    return {"so": so or None, "causes": causes, "name": obj.get("name"), "from": where}


def same_person(a: dict, b: dict) -> tuple[bool, str]:
    if a.get("so") and b.get("so"):
        return (a["so"] == b["so"], f"SO {b['so']} vs arc SO {a['so']}")
    shared = set(a.get("causes") or []) & set(b.get("causes") or [])
    if shared:
        return True, "shares cause " + ", ".join(sorted(shared))
    return False, f"no shared SO or cause number (part {b.get('so') or b.get('causes')}, arc {a.get('so') or a.get('causes')})"


# ---------------------------------------------------------------- parts

def _p(base: Path, x) -> Path | None:
    if not x:
        return None
    p = Path(x)
    return p if p.is_absolute() else (base / p)


def plan_stamp(plan: Path, words: Path | None) -> str:
    """The stamp tools/house_longform.py writes: sha256(plan bytes + words_large.json bytes if present)."""
    h = hashlib.sha256(plan.read_bytes())
    if words is not None and words.is_file():
        h.update(words.read_bytes())
    return h.hexdigest()


def body_to_time(body_src, a: float, b: float) -> tuple[float, float]:
    """Source seconds [a, b] -> body seconds, through the timeline's body_src samples (every 0.5 s of the body)."""
    pts = [(float(x), float(y)) for x, y in body_src]
    if not pts:
        raise Refused("the timeline has no body_src to place src_range")
    t0 = t1 = None
    for i, (bt, st) in enumerate(pts):
        nxt = pts[i + 1] if i + 1 < len(pts) else None
        step = (nxt[1] - st) if nxt else 0.5
        contiguous = nxt is None or abs(step - (nxt[0] - bt)) < 0.06
        if t0 is None and (st >= a - 1e-6 or (contiguous and st <= a < st + step)):
            t0 = bt + max(0.0, a - st) if st <= a else bt
        if st <= b + 1e-6:
            t1 = bt + (min(b - st, nxt[0] - bt if nxt else 0.5) if contiguous else 0.0)
    if t0 is None or t1 is None or t1 <= t0:
        raise Refused(f"src_range {a}-{b} is not inside this body (body covers {pts[0][1]}-{pts[-1][1]})")
    return t0, t1


def resolve_segment(part: dict, base: Path) -> dict:
    pid = part.get("id", "?")
    render = _p(base, part.get("render"))
    if not render or not render.is_file():
        raise Refused(f"part {pid}: render {render} does not exist")
    tl_path = _p(base, part.get("timeline")) or render.with_name(render.name + ".timeline.json")
    if not tl_path.is_file():
        raise Refused(f"part {pid}: {render.name} has no timeline ({tl_path}) - unstamped renders are not stitched")
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    info = probe(render)
    if abs(info["dur"] - float(tl.get("total_s", -1))) > 0.1:
        raise Refused(f"part {pid}: the timeline describes a {tl.get('total_s')} s file but {render.name} is "
                      f"{info['dur']:.3f} s - it belongs to another render")
    plan = _p(base, part.get("plan"))
    if plan is None:
        lay = tl_path.parent / "layers.json"
        cand = [tl_path.parent / "EDIT_PLAN.json"]
        try:
            cand.insert(0, Path(json.loads(lay.read_text(encoding="utf-8")).get("plan")))
        except (OSError, ValueError, TypeError):
            pass
        plan = next((c for c in cand if c and c.is_file()), None)
    if plan is None or not plan.is_file():
        raise Refused(f"part {pid}: cannot find the plan {render.name} was rendered from")
    words = _p(base, part.get("words")) or plan.with_name("words_large.json")
    stamp_now = plan_stamp(plan, words)
    if stamp_now != tl.get("plan_sha256"):
        raise Refused(f"part {pid}: STALE - {render.name} was rendered from plan stamp {str(tl.get('plan_sha256'))[:12]}"
                      f" but {plan.name} + {words.name} now stamp {stamp_now[:12]}; re-render it")
    pj = json.loads(plan.read_text(encoding="utf-8"))
    rec_path = _p(base, part.get("records")) or plan.with_name("RECORDS.json")
    ident = None
    if rec_path.is_file():
        ident = read_identity(json.loads(rec_path.read_text(encoding="utf-8")), str(rec_path))
    side_records = plan.with_name("RECORDS.json")
    if side_records.is_file():                   # the render's own records (the intro reads them): edited since = stale
        want = tl.get("records_sha256")
        if want and sha256_file(side_records) != want:
            raise Refused(f"part {pid}: STALE - {side_records} changed after {render.name} was rendered; re-render it")
        if not want and side_records.stat().st_mtime > render.stat().st_mtime + 1:
            raise Refused(f"part {pid}: STALE - {side_records} was edited after {render.name} was rendered "
                          f"({time.strftime('%Y-%m-%d %H:%M', time.localtime(side_records.stat().st_mtime))} vs "
                          f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(render.stat().st_mtime))}); re-render it")
    if ident is None:
        ident = read_identity(pj.get("records"), f"{plan}#records")
    sl = part.get("slice", "body")
    parts = tl["parts"]
    if sl == "all":
        p0, p1 = 0.0, info["dur"]
    elif sl in parts:
        p0, p1 = float(parts[sl][0]), float(parts[sl][1])
    else:
        raise Refused(f"part {pid}: slice {sl!r} is not one of {list(parts)} or 'all'")
    edges_are_cuts = [sl != "all" and p0 > 0, sl != "all" and p1 < info["dur"] - 0.05]
    if part.get("src_range"):
        if sl != "body":
            raise Refused(f"part {pid}: src_range needs slice body")
        a, b = map(float, part["src_range"])
        t0, t1 = body_to_time(tl.get("body_src", []), a, b)
        lo, hi = p0 + t0, p0 + t1
        edges_are_cuts = [t0 < 0.26 and edges_are_cuts[0], (p1 - hi) < 0.26 and edges_are_cuts[1]]
    elif part.get("range"):
        a, b = map(float, part["range"])
        lo, hi = p0 + a, min(p0 + b, p1)
        edges_are_cuts = [a <= 0 and edges_are_cuts[0], hi >= p1 - 1e-6 and edges_are_cuts[1]]
    else:
        lo, hi = p0, p1
    record_files = list({p.resolve() for p in (rec_path, side_records) if p.is_file()})
    return {"file": render, "lo": lo, "hi": hi, "refine": edges_are_cuts, "info": info, "identity": ident,
            "record_files": record_files,
            "stamp": {"timeline": str(tl_path), "plan": str(plan), "words": str(words), "plan_sha256": stamp_now},
            "slice": sl, "body_src": tl.get("body_src") if sl == "body" else None, "body0": p0,
            "flow_join": (tl.get("joins") or {}).get("mode") == "flow"}


def resolve_clip(part: dict, base: Path) -> dict:
    pid = part.get("id", "?")
    f = _p(base, part.get("file"))
    if not f or not f.is_file():
        raise Refused(f"part {pid}: file {f} does not exist")
    side = f.with_name(f.name + ".stamp.json")
    stamp = None
    if side.is_file():
        st = json.loads(side.read_text(encoding="utf-8"))
        for ip, want in (st.get("inputs") or {}).items():
            ipp = _p(side.parent, ip)
            if not ipp.is_file() or sha256_file(ipp) != want:
                raise Refused(f"part {pid}: STALE - {f.name} was made from {ip}, which changed since")
        stamp = {"sidecar": str(side), "inputs": st.get("inputs")}
    info = probe(f)
    rng = part.get("range") or [0.0, info["dur"]]
    ident = None
    rp = _p(base, part.get("records"))
    if rp and rp.is_file():
        ident = read_identity(json.loads(rp.read_text(encoding="utf-8")), str(rp))
    return {"file": f, "lo": float(rng[0]), "hi": min(float(rng[1]), info["dur"]), "refine": [False, False],
            "record_files": [rp.resolve()] if rp and rp.is_file() else [],
            "info": info, "identity": ident, "stamp": stamp, "slice": None, "body_src": None, "body0": 0.0}


# ---------------------------------------------------------------- the arc

def assembly_input_paths(A: dict) -> list[Path]:
    """Only the actual declared assembly files and their per-case provenance; no global dependency inventory."""
    paths = {}

    def add(value):
        if value is None:
            raise Refused("assembly input has no declared file path")
        path = Path(value).resolve()
        if not path.is_file():
            raise Refused(f"assembly input is missing: {path}")
        paths[os.path.normcase(str(path))] = path

    for r in A["parts"]:
        add(r["file"])
        audio = r.get("spec", {}).get("audio")
        if isinstance(audio, dict) and audio.get("file"):
            add(_p(A["base"], audio["file"]))
        for path in r.get("record_files", []):
            add(path)
        stamp = r.get("stamp") or {}
        for key in ("timeline", "plan", "words", "sidecar"):
            if stamp.get(key):
                add(stamp[key])
        if stamp.get("sidecar"):
            for path in stamp.get("inputs") or {}:
                add(_p(Path(stamp["sidecar"]).parent, path))
    for overlay in A["arc"].get("overlays") or []:
        add(_p(A["base"], overlay["file"]))
    return sorted(paths.values(), key=lambda p: os.path.normcase(str(p)))


def assembly_input_hashes(A: dict) -> dict[str, str]:
    return {str(path): sha256_file(path) for path in assembly_input_paths(A)}

def trim_repeated_flow_head(previous: dict, current: dict) -> None:
    """Keep the mixed intro-to-body transition once when rejoining a flow render.

    Flow timeline parts overlap: the intro already includes the first body speech
    under its card dissolve. The shared frames belong to the preceding intro;
    restarting the body at its nominal start repeats that speech. Explicit range
    selections and other slice pairs retain their authored timing.
    """
    if not (previous.get("flow_join") and current.get("flow_join")
            and previous.get("slice") == "intro" and current.get("slice") == "body"
            and previous.get("file") == current.get("file")):
        return
    if any(p.get("spec", {}).get(key) for p in (previous, current) for key in ("range", "src_range")):
        return
    repeated = int(round((previous["hi"] - current["lo"]) * FPS))
    if repeated <= 0:
        return
    if repeated >= current["n"]:
        raise Refused(f"part {current['id']}: flow intro contains the entire body slice")
    current["lo"] += repeated / FPS
    current["n"] -= repeated
    current["flow_overlap_removed_frames"] = repeated


def load_arc(arc_path: Path, allow_mismatch: str | None = None, refine=True) -> dict:
    arc = json.loads(arc_path.read_text(encoding="utf-8"))
    base = arc_path.resolve().parent
    parts = arc.get("parts") or []
    if not parts:
        raise Refused("the arc has no parts")
    ids = [p.get("id") or f"p{i:02d}" for i, p in enumerate(parts)]
    if len(set(ids)) != len(ids):
        raise Refused("part ids repeat")
    res = []
    for pid, p in zip(ids, parts):
        p = dict(p, id=pid)
        kind = p.get("kind", "segment")
        r = resolve_segment(p, base) if kind == "segment" else resolve_clip(p, base)
        r.update(id=pid, kind=kind, chapter=p.get("chapter"), ruling=p.get("ruling") or False, spec=p)
        res.append(r)
    # identity: every segment is the arc's person
    arc_id = read_identity(arc.get("identity"), f"{arc_path}#identity")
    first = next((r for r in res if r["kind"] == "segment"), None)
    if arc_id is None and first is not None:
        if first["identity"] is None:
            if not allow_mismatch:
                raise Refused(f"part {first['id']}: no records-verified identity (RECORDS.json next to its plan, the "
                              "plan's 'records', or the part's 'records') - cannot prove the arc is one person")
        arc_id = first["identity"]
    problems = []
    for r in res:
        if r["kind"] != "segment" and r["identity"] is None:
            continue
        if r["identity"] is None:
            problems.append(f"part {r['id']}: no records-verified identity")
            continue
        ok, why = same_person(arc_id or {}, r["identity"])
        if not ok:
            problems.append(f"part {r['id']}: different person - {why}")
    if problems and not allow_mismatch:
        raise Refused("identity: " + "; ".join(problems))
    # frame grid
    t = 0.0
    for index, r in enumerate(res):
        fps, v0 = r["info"]["fps"] or FPS, r["info"]["v0"]
        lo, hi = r["lo"], r["hi"]
        if refine and r["refine"][0]:
            lo = refine_cut(r["file"], lo, fps, v0)
        if refine and r["refine"][1]:
            hi = refine_cut(r["file"], hi, fps, v0)
        hi = min(hi, r["info"]["vend"])
        f_lo = int(round((lo - v0) * fps))
        f_hi = int(round((hi - v0) * fps))
        lo_s, hi_s = v0 + f_lo / fps, v0 + f_hi / fps
        n = int(round((hi_s - lo_s) * FPS))
        if n < 1:
            raise Refused(f"part {r['id']}: empty ({lo:.3f}-{hi:.3f})")
        r.update(lo=lo_s, hi=lo_s + n / FPS, n=n)
        if index:
            trim_repeated_flow_head(res[index - 1], r)
        r.update(out_in=t, out_out=t + r["n"] / FPS)
        t = r["out_out"]
    total = t
    chapters = compute_chapters(res, arc.get("first_chapter"))
    return {"arc": arc, "path": arc_path, "base": base, "parts": res, "total": total, "identity": arc_id,
            "identity_problems": problems, "identity_override": allow_mismatch if problems else None,
            "chapters": chapters}


def part_time(r: dict, spec: dict, what: str) -> float:
    """Output seconds of a moment inside part r: {"at": seconds into the part} or {"src": source-stream second}."""
    if spec.get("src") is not None:
        if not r.get("body_src"):
            raise Refused(f"part {r['id']}: {what} gives a source second but the part is not a body slice")
        bt, _ = body_to_time(r["body_src"], float(spec["src"]), float(spec["src"]) + 0.5)
        t = r["out_in"] + (r["body0"] + bt - r["lo"])
    else:
        t = r["out_in"] + float(spec.get("at", 0.0))
    if not r["out_in"] - 1e-6 <= t <= r["out_out"] + 1e-6:
        raise Refused(f"part {r['id']}: {what} at {t:.2f} s falls outside the part ({r['out_in']:.2f}-{r['out_out']:.2f})")
    return t


def ruling_spans(r: dict) -> list:
    """Where the ruling plays, in output seconds: "ruling": true (the whole part), [a, b] source seconds, or
    {"at": [a, b]} part seconds."""
    v = r.get("ruling")
    if not v:
        return []
    if v is True:
        return [(r["out_in"], r["out_out"])]
    if isinstance(v, dict) and v.get("at"):
        a, b = v["at"]
        return [(r["out_in"] + float(a), r["out_in"] + float(b))]
    a, b = v
    return [(part_time(r, {"src": a}, "ruling"), part_time(r, {"src": b}, "ruling"))]


def fmt_ts(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def compute_chapters(parts: list, first_title: str | None) -> dict:
    """YouTube chapters from the jump points (parts with "chapter"). Refuses a chapter that names or marks the ruling."""
    marks = []
    for r in parts:
        if r.get("chapter"):
            marks.append((r["out_in"], str(r["chapter"]), r["id"]))
        for c in (r.get("spec") or {}).get("chapters") or []:      # chapters inside a part, e.g. a witness
            marks.append((part_time(r, c, f"chapter {c.get('title')!r}"), str(c["title"]), r["id"]))
    marks.sort(key=lambda x: x[0])
    if not marks:
        return {"list": [], "youtube_valid": False, "note": "no part marks a chapter"}
    if int(marks[0][0] + 0.5) > 0:
        marks.insert(0, (0.0, first_title or "Cold open", parts[0]["id"]))
    rulings = [(a, b, r["id"]) for r in parts for a, b in ruling_spans(r)]
    out = []
    for t, title, pid in marks:
        if SPOILER.search(title):
            raise Refused(f"chapter {title!r} (part {pid}) names the ruling - chapters must not mark it")
        for a, b, rid in rulings:
            if a - RULING_LEAD_S <= t < b:
                raise Refused(f"chapter {title!r} at {fmt_ts(t)} sits on the ruling (part {rid} at {fmt_ts(a)}) - "
                              "chapters must not mark it")
        ts = int(math.floor(t + 0.5))                      # whole seconds, within 0.5 s of the jump point
        if out and ts - out[-1]["t"] < CHAPTER_MIN_S:
            raise Refused(f"chapter {title!r} at {fmt_ts(ts)} is under {CHAPTER_MIN_S} s after {out[-1]['title']!r}")
        out.append({"t": ts, "ts": fmt_ts(ts), "title": title, "part": pid, "t_exact": round(t, 3)})
    total = parts[-1]["out_out"]
    if out and total - out[-1]["t"] < CHAPTER_MIN_S:
        raise Refused(f"the last chapter {out[-1]['title']!r} is under {CHAPTER_MIN_S} s long")
    valid = len(out) >= 3
    return {"list": out, "youtube_valid": valid,
            "note": "" if valid else f"only {len(out)} chapter(s); YouTube shows chapters from 3 up - none published"}


# ---------------------------------------------------------------- audio

def audio_source(r: dict, base: Path) -> tuple[Path | None, float, float]:
    """(file, where this part's audio starts in it, that file's length). A part may take its audio from another
    file ("audio": {"file": ..., "start": s}) - a silent card over the hearing's own lead-in or room sound."""
    a = r["spec"].get("audio")
    if isinstance(a, dict) and a.get("file"):
        f = _p(base, a["file"])
        if not f.is_file():
            raise Refused(f"part {r['id']}: audio file {f} does not exist")
        inf = probe(f)
        if not inf["has_audio"]:
            raise Refused(f"part {r['id']}: audio file {f} has no audio")
        return f, float(a.get("start", 0.0)), inf["dur"]
    if r["info"]["has_audio"]:
        return r["file"], r["lo"], r["info"]["dur"]
    return None, 0.0, 0.0


def build_audio(A: dict, xf: float, target: float, log=print) -> tuple[np.ndarray, list]:
    parts = A["parts"]
    total_n = int(round(A["total"] * SR))
    half = xf / 2
    for r in parts:
        r["afile"], r["a_lo"], adur = audio_source(r, A["base"])
        r["L"] = min(half, max(r["a_lo"], 0.0)) if r["afile"] else 0.0
        r["R"] = min(half, max(adur - (r["a_lo"] + r["n"] / FPS), 0.0)) if r["afile"] else 0.0
    for i, r in enumerate(parts):
        r["fade_in"] = 0.005 if i == 0 else max(r["L"] + parts[i - 1]["R"], XF_MIN)
        r["fade_out"] = 0.01 if i == len(parts) - 1 else max(r["R"] + parts[i + 1]["L"], XF_MIN)
    if parts:
        parts[0]["L"], parts[-1]["R"] = 0.0, 0.0
    streams = []
    for r in parts:
        core = read_audio(r["afile"], r["a_lo"], r["n"] / FPS) if r["afile"] else \
            np.zeros((int(round(r["n"] / FPS * SR)), 2), np.float32)
        m = loudness(core)
        r["lufs_in"], r["tp_in"] = m["I"], m["TP"]
        silent = m["I"] is None or m["I"] <= -60
        level = r["spec"].get("level") or ("as_mastered" if r["kind"] == "sting" else "normalize")
        r["exempt"] = None
        if level == "as_mastered":
            r["exempt"] = "as mastered (" + (r["spec"].get("level_why") or "brand sting: sparse hits, -14 LUFS would "
                                                                            "need ~12 dB of limiting") + ")"
        elif silent and r is parts[-1]:
            r["exempt"] = "silent end screen"
        elif level in ("match_next", "match_prev"):
            r["exempt"] = f"level matched to the {level[6:]} part"
        elif silent:
            log(f"  WARNING part {r['id']} is silent mid-video (dead air): give it an 'audio' file and start")
        g = 0.0 if (silent or r["exempt"]) else max(-20.0, min(20.0, target - m["I"]))
        r["gain_db"], r["silent"] = round(g, 2), silent
        r["edge_silence"] = edge_silence(core)
        lead = read_audio(r["afile"], r["a_lo"] - r["L"], r["L"]) if r["L"] > 0 else np.zeros((0, 2), np.float32)
        tail = read_audio(r["afile"], r["a_lo"] + r["n"] / FPS, r["R"]) if r["R"] > 0 else np.zeros((0, 2), np.float32)
        s = np.concatenate([lead, core, tail]) * np.float32(10 ** (g / 20))
        start = int(round(r["out_in"] * SR)) - len(lead)
        streams.append([r, start, s])
        log(f"  audio {r['id']:<10} {r['n'] / FPS:7.2f} s  measured {m['I'] if m['I'] is not None else 'n/a':>6} LUFS"
            f"  gain {g:+6.2f} dB  handles {r['L']:.2f}/{r['R']:.2f} s")

    for i, (r, start, s) in enumerate(streams):          # "match_next"/"match_prev": the neighbour's gain
        lv = r["spec"].get("level")
        if lv in ("match_next", "match_prev"):
            k = i + 1 if lv == "match_next" else i - 1
            if not 0 <= k < len(streams):
                raise Refused(f"part {r['id']}: level {lv} has no such neighbour")
            g = streams[k][0]["gain_db"]
            streams[i][2] = s * np.float32(10 ** ((g - r["gain_db"]) / 20))
            r["gain_db"] = g
            log(f"  level {r['id']} matched to {streams[k][0]['id']}: gain {g:+.2f} dB")

    def fade(r, s):
        n_in, n_out = int(round(r["fade_in"] * SR)), int(round(r["fade_out"] * SR))
        out = s.copy()
        if n_in > 0:
            x = np.linspace(0, 1, min(n_in, len(out)), dtype=np.float32)
            out[: len(x)] *= np.sin(x * np.pi / 2)[:, None]
        if n_out > 0:
            x = np.linspace(1, 0, min(n_out, len(out)), dtype=np.float32)
            out[len(out) - len(x):] *= np.sin(x * np.pi / 2)[:, None]
        return out

    def mix(ss):
        buf = np.zeros((total_n, 2), np.float32)
        for r, start, s in ss:
            s = fade(r, s)
            a, b = max(start, 0), min(start + len(s), total_n)
            if b > a:
                buf[a:b] += s[a - start: b - start]
        return buf

    buf = mix(streams)
    rides, ride_total = [], {}
    for _ in range(3):                                   # ride the joins that step more than MAX_JUMP_LU
        js = join_loudness(buf, parts)
        bad = [j for j in js if j["jump_lu"] is not None and abs(j["jump_lu"]) > MAX_JUMP_LU and not j["exempt"]]
        if not bad:
            break
        for j in bad:
            k = j["index"]
            a_, b_ = parts[k - 1], parts[k]
            # ride the longer side so the short part (sting, card) keeps its own level
            if (a_["n"] >= b_["n"]) and not a_["silent"]:
                side, r_, delta = "tail", a_, j["after"] - j["before"]
            else:
                side, r_, delta = "head", b_, j["before"] - j["after"]
            key = (k, r_["id"])                          # at most 6 dB of ride per join, however many passes
            done = ride_total.get(key, 0.0)
            delta = max(-6.0 - done, min(6.0 - done, delta))
            if abs(delta) < 0.05:
                continue
            ride_total[key] = done + delta
            st = next(x for x in streams if x[0] is r_)
            n = len(st[2])
            env = np.zeros(n, np.float32)
            hold, ramp = int(RIDE_HOLD_S * SR), int(RIDE_RAMP_S * SR)
            if side == "head":
                lead = int(round(r_["L"] * SR))
                e = np.concatenate([np.ones(lead + hold), np.linspace(1, 0, ramp)])[:n]
                env[: len(e)] = e
            else:
                tail = int(round(r_["R"] * SR))
                e = np.concatenate([np.linspace(0, 1, ramp), np.ones(hold + tail)])[-n:]
                env[n - len(e):] = e
            st[2] = st[2] * (10 ** (delta * env / 20))[:, None].astype(np.float32)
            rides.append({"join": j["at"], "part": r_["id"], "side": side, "db": round(delta, 2)})
            log(f"  ride  join {j['index']} at {j['at']:.2f} s: {r_['id']} {side} {delta:+.2f} dB "
                f"(step was {j['jump_lu']:+.2f} LU)")
        buf = mix(streams)
    # peak safety: keep true peak under -1 dBTP with a gentle limiter only if needed
    m = loudness(buf)
    if m["TP"] is not None and m["TP"] > -1.0:
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                            "-af", "alimiter=limit=0.84:attack=3:release=60:level=disabled", "-f", "f32le", "-"],
                           input=buf.tobytes(), capture_output=True)
        lim = np.frombuffer(r.stdout, np.float32)
        lim = lim[: lim.size - lim.size % 2].reshape(-1, 2)
        if len(lim) >= total_n - SR // 10:
            out = np.zeros_like(buf)
            out[: min(total_n, len(lim))] = lim[:total_n]
            buf = out
            log(f"  limiter: true peak was {m['TP']:+.2f} dBTP")
    return buf, rides


def edge_silence(core: np.ndarray) -> list:
    """Seconds of silence (50 ms windows under DEAD_DB) at the start and at the end of a part's own audio."""
    x = core.mean(axis=1) if len(core) else np.zeros(0, np.float32)
    win = int(0.05 * SR)
    n = len(x) // win
    if n == 0:
        return [0.0, 0.0]
    rms = 20 * np.log10(np.maximum(np.sqrt((x[: n * win].reshape(n, win) ** 2).mean(axis=1)), 1e-9))
    quiet = rms < DEAD_DB
    lead = int(np.argmin(quiet)) if not quiet.all() else n
    tail = int(np.argmin(quiet[::-1])) if not quiet.all() else n
    return [round(lead * 0.05, 2), round(tail * 0.05, 2)]


def join_loudness(buf: np.ndarray, parts: list) -> list:
    out = []
    for k in range(1, len(parts)):
        a_, b_ = parts[k - 1], parts[k]
        J = b_["out_in"]
        wb = min(JOIN_WIN_S, a_["n"] / FPS)
        wa = min(JOIN_WIN_S, b_["n"] / FPS)
        x0, x1 = int((J - wb) * SR), int((J - JOIN_GUARD_S) * SR)
        y0, y1 = int((J + JOIN_GUARD_S) * SR), int((J + wa) * SR)
        lb = loudness(buf[max(x0, 0):x1])["I"] if x1 - x0 > 0.45 * SR else None
        la = loudness(buf[y0:y1])["I"] if y1 - y0 > 0.45 * SR else None
        ok = lb is not None and la is not None and lb > -60 and la > -60
        ex = a_.get("exempt") or b_.get("exempt") or ("silent part" if (a_.get("silent") or b_.get("silent")) else None)
        out.append({"index": k, "at": round(J, 3), "from": a_["id"], "to": b_["id"],
                    "before": lb, "after": la, "jump_lu": round(la - lb, 2) if ok else None,
                    "exempt": ex or None})
    return out


# ---------------------------------------------------------------- video

def render_video(A: dict, wav: Path, out: Path, preset="fast", crf=17, log=print):
    parts, base = A["parts"], A["base"]
    args = ["ffmpeg", "-v", "error", "-stats", "-y"]
    chains = []
    for i, r in enumerate(parts):
        fps = r["info"]["fps"] or FPS
        ss = max(r["lo"] - 0.5 / fps, 0.0)
        args += ["-threads", "2", "-ss", f"{ss:.6f}", "-t", f"{r['n'] / FPS + 3 / fps:.6f}", "-i", str(r["file"])]
        f = f"[{i}:v]" + grid_filter(r["lo"], ss, FPS)          # time-true: gaps keep their timing
        f += (f",scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
              f"format=yuv420p,trim=end_frame={r['n']},setpts=PTS-STARTPTS[v{i}]")
        chains.append(f)
    n_in = len(parts)
    args += ["-i", str(wav)]
    a_idx = n_in
    n_in += 1
    chains.append("".join(f"[v{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[base]")
    cur = "base"
    ovl_rec = []
    by_id = {r["id"]: r for r in parts}
    for k, o in enumerate(A["arc"].get("overlays") or []):
        f = _p(base, o["file"])
        if not f or not f.is_file():
            raise Refused(f"overlay {k}: {f} does not exist")
        if o.get("part"):
            if o["part"] not in by_id:
                raise Refused(f"overlay {k}: no part {o['part']!r}")
            t0 = part_time(by_id[o["part"]], o, f"overlay {k}")
        else:
            t0 = float(o.get("at", 0))
        d = float(o["dur"])
        if f.suffix.lower() in (".png", ".jpg", ".jpeg"):
            args += ["-loop", "1", "-t", f"{d:.3f}", "-i", str(f)]
        else:
            args += ["-t", f"{d:.3f}", "-i", str(f)]
        chains.append(f"[{n_in}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.4f}/TB[o{k}];"
                      f"[{cur}][o{k}]overlay=x={o.get('x', 0)}:y={o.get('y', 0)}:eof_action=pass:"
                      f"enable='between(t,{t0:.4f},{t0 + d:.4f})'[c{k}]")
        cur = f"c{k}"
        n_in += 1
        ovl_rec.append({"file": str(f), "at": round(t0, 3), "dur": d})
    gpath = out.with_name(out.stem + ".filter.txt")
    gpath.write_text(";\n".join(chains), encoding="utf-8")
    args += ["-/filter_complex", str(gpath),                 # ffmpeg 7+: read the graph from the file
             # HOUSE_ARC_THREADS caps the encoder when another render shares the machine (default 12)
             "-filter_complex_threads", "4", "-threads", os.environ.get("HOUSE_ARC_THREADS", "12"),
             "-map", f"[{cur}]", "-map", f"{a_idx}:a", "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "320k", "-ar", str(SR),
             "-movflags", "+faststart", "-frames:v", str(sum(r["n"] for r in parts)), str(out)]
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode and ("malloc" in r.stderr or "opening encoder" in r.stderr):
        # a busy machine (other renders) can refuse x264's buffers: once more with fewer threads
        log("  encoder could not get memory; retrying with 4 threads")
        args[args.index("-threads", args.index("-/filter_complex")) + 1] = "4"
        r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"render failed: {r.stderr[-1500:]}")
    log(f"  video rendered in {time.time() - t0:.0f} s")
    return ovl_rec


# ---------------------------------------------------------------- measurement of the finished file

def measure_final(out: Path, A: dict, sheet: Path | None = None, target: float = TARGET_LUFS) -> dict:
    parts = A["parts"]
    info = probe(out)
    if not info["has_video"]:
        raise Refused(f"finished file has no video stream: {out}")
    if not info["has_audio"]:
        raise Refused(f"finished file has no required audio stream: {out}")
    total = A["total"]
    audio = read_audio(out, 0.0, info["dur"], info=info)
    per_part = []
    for r in parts:
        seg = audio[int(r["out_in"] * SR): int(r["out_out"] * SR)]
        m = loudness(seg)
        ok = m["I"] is not None and (abs(m["I"] - target) <= LUFS_TOL or bool(r.get("exempt")))
        per_part.append({"id": r["id"], "out_in": round(r["out_in"], 3), "out_out": round(r["out_out"], 3),
                         "lufs": m["I"], "tp": m["TP"], "ok": bool(ok), "exempt": r.get("exempt"),
                         "silent_mid_video": bool(r.get("silent") and not r.get("exempt"))})
    joins = join_loudness(audio, parts)
    whole = loudness(audio)
    sheet_rows = []
    for j in joins:
        f = int(round(j["at"] * FPS))
        fr = gray_frames(out, f - 3, 6)
        means = [float(x.mean()) for x in fr]
        diffs = [float(np.abs(fr[i + 1] - fr[i]).mean()) for i in range(len(fr) - 1)]
        black = [f - 3 + i for i, m in enumerate(means) if m < BLACK_Y]
        frozen = [f - 3 + i + 1 for i, d in enumerate(diffs) if d < FROZEN_DIFF]
        cut_diff = diffs[2] if len(diffs) > 2 else None             # frame f-1 -> f, the cut itself
        # dead air: longest run of 50 ms windows under DEAD_DB within +-0.6 s of the join
        a0, a1 = int((j["at"] - 0.6) * SR), int((j["at"] + 0.6) * SR)
        seg = audio[max(a0, 0):a1].mean(axis=1)
        win = int(0.05 * SR)
        rms = [20 * math.log10(max(float(np.sqrt(np.mean(seg[i:i + win] ** 2))), 1e-9))
               for i in range(0, len(seg) - win + 1, win)]
        run = best = 0
        for v in rms:
            run = run + 1 if v < DEAD_DB else 0
            best = max(best, run)
        a_, b_ = parts[j["index"] - 1], parts[j["index"]]
        inherited = min(a_.get("edge_silence", [0, 0])[1], 0.6) + min(b_.get("edge_silence", [0, 0])[0], 0.6)
        # what those six frames should be: the outgoing part's last three, the incoming part's first three
        fa, fb = a_["info"]["fps"] or FPS, b_["info"]["fps"] or FPS
        exp_a = gray_frames(a_["file"], int(round((a_["hi"] - a_["info"]["v0"]) * fa)) - 3, 3, fa)
        exp_b = gray_frames(b_["file"], int(round((b_["lo"] - b_["info"]["v0"]) * fb)), 3, fb)
        expected = list(exp_a) + list(exp_b)
        under = [o for o in (A.get("overlay_spans") or []) if o[0] - 0.2 < j["at"] < o[1] + 0.2]
        # gray_frames is strict, but keep the count gate here too: a substituted decoder cannot turn missing
        # mandatory frames into an overlay exemption or a smaller comparison window.
        if (len(fr), len(exp_a), len(exp_b)) != (6, 3, 3):
            raise Refused(f"join {j['index']}: mandatory frame counts are {len(fr)}/{len(exp_a)}/{len(exp_b)}, need 6/3/3")
        semantics = None
        if under:
            match, within, comparison_status = [None] * 6, None, "UNKNOWN_OVERLAY"
        else:
            observed, out_semantics = comparison_frames(out, f - 3, 6, info=info)
            want_a, a_semantics = comparison_frames(a_["file"], int(round((a_["hi"] - a_["info"]["v0"]) * fa)) - 3,
                                                   3, fa, info=a_["info"])
            want_b, b_semantics = comparison_frames(b_["file"], int(round((b_["lo"] - b_["info"]["v0"]) * fb)),
                                                   3, fb, info=b_["info"])
            if (len(observed), len(want_a), len(want_b)) != (6, 3, 3):
                raise Refused(f"join {j['index']}: normalized comparison is missing mandatory frames")
            wanted = np.concatenate((want_a, want_b))
            raw_match = np.abs(observed - wanted).mean(axis=(1, 2))
            match = [round(float(m), 2) for m in raw_match]
            within = bool(np.all(raw_match < MATCH_DIFF))
            comparison_status = "WITHIN_TOLERANCE" if within else "MISMATCH"
            semantics = {"final": out_semantics, "outgoing": a_semantics, "incoming": b_semantics}
        exp_black = [f - 3 + i for i, e in enumerate(expected) if float(e.mean()) < BLACK_Y]
        made_black = [x for x in black if x not in exp_black]
        j.update(frame=f, luma=[round(m, 1) for m in means], black_frames=black, repeated_frames=frozen,
                 frames_vs_source=match, frames_within_tolerance=within,
                 frames_exact=False if within is False else None, frame_alignment="NOT_ESTABLISHED",
                 frame_comparison_status=comparison_status, frame_comparison_semantics=semantics,
                 frame_counts={"final": len(fr), "outgoing": len(exp_a), "incoming": len(exp_b)},
                 black_in_parts=exp_black, black_made_by_join=made_black,
                 cut_change=round(cut_diff, 2) if cut_diff is not None else None, dead_air_s=round(best * 0.05, 2),
                 dead_air_in_parts_s=round(inherited, 2))
        made_by_join = j["dead_air_s"] > DEAD_MAX_S and j["dead_air_s"] > inherited + 0.1
        # quiet running into a silent end screen is that screen's design, not air the join made
        into_silent_end = j["exempt"] == "silent end screen"
        made_by_join = made_by_join and not into_silent_end
        definite_ok = bool(not made_black and not made_by_join
                           and (j["exempt"] or j["jump_lu"] is None or abs(j["jump_lu"]) <= MAX_JUMP_LU))
        j["ok"] = False if not definite_ok or within is False else (None if within is None else True)
        j["notes"] = ([f"dead air {j['dead_air_s']} s " + ("runs into the silent end screen" if into_silent_end
                                                         else "comes from the parts' own edges")]
                      if j["dead_air_s"] > DEAD_MAX_S and not made_by_join else []) + \
                     ([f"black frames {exp_black} are in the parts themselves (their own fade)"] if exp_black else []) + \
                     ([f"loudness step not judged: {j['exempt']}"] if j["exempt"] else []) + \
                      (["UNKNOWN_OVERLAY: source comparison incomplete; candidate retained, technical approval blocked"]
                       if under else []) + \
                      ["six sampled frames within tolerance do not establish exact temporal alignment"]
        if sheet is not None:
            sheet_rows.append((j, f))
    if sheet is not None and sheet_rows:
        contact_sheet(out, sheet_rows, sheet)
    duration_ok = abs(info["dur"] - total) < 0.1
    failed_joins = [j["index"] for j in joins if j["ok"] is False]
    unknown_joins = [j["index"] for j in joins if j["ok"] is None]
    failed_parts = [p["id"] for p in per_part if not p["ok"]]
    technical_status = ("FAIL" if failed_joins or failed_parts or not duration_ok else
                        "CHECKS_INCOMPLETE" if unknown_joins else "PASS")
    return {"duration_s": round(info["dur"], 3), "expected_s": round(total, 3),
            "duration_ok": duration_ok, "technical_status": technical_status,
            "definite_failure_joins": failed_joins, "unknown_joins": unknown_joins, "definite_failure_parts": failed_parts,
            "verification_scope": "duration/audio and six frames per join; full-video decode, temporal alignment and editorial review not established",
            "integrated_lufs": whole["I"], "true_peak_dbtp": whole["TP"], "parts": per_part, "joins": joins,
            "all_parts_ok": all(p["ok"] for p in per_part), "all_joins_ok": all(j["ok"] is True for j in joins)}


def contact_sheet(out: Path, rows, path: Path):
    from PIL import Image, ImageDraw, ImageFont
    tw, th = 384, 216
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    sheet = Image.new("RGB", (tw * 4 + 260, th * len(rows)), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    for y, (j, f) in enumerate(rows):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(f - 2.5, 0) / FPS:.6f}", "-i", str(out),
                            "-frames:v", "4", "-vf", grid_filter(max(f - 2, 0) / FPS, max(f - 2.5, 0) / FPS, FPS)
                            + f",scale={tw}:{th}", "-fps_mode", "passthrough",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True)
        a = np.frombuffer(r.stdout, np.uint8)
        k = a.size // (tw * th * 3)
        fr = a[: k * tw * th * 3].reshape(k, th, tw, 3)
        for x in range(k):
            sheet.paste(Image.fromarray(fr[x]), (260 + x * tw, y * th))
        d.line([(260 + 2 * tw - 1, y * th), (260 + 2 * tw - 1, (y + 1) * th)], fill=(255, 60, 60), width=3)
        jl = "n/a" if j["jump_lu"] is None else f"{j['jump_lu']:+.2f} LU"
        d.multiline_text((8, y * th + 8), f"join {j['index']}  {fmt_ts(j['at'])}\n{j['at']:.3f} s\n{j['from']}\n-> {j['to']}\n"
                         f"step {jl}\nblack {len(j['black_frames'])}\ndead {j['dead_air_s']} s",
                         fill=(255, 255, 255) if j["ok"] else (255, 90, 90), font=font, spacing=4)
    sheet.save(path, quality=88)


# ---------------------------------------------------------------- main

def stitch(arc_path: Path, out: Path | None = None, check_only=False, allow_mismatch: str | None = None,
           preset=None, log=print) -> dict:
    t_start = time.time()
    recipe_hash = sha256_file(arc_path)
    A = load_arc(arc_path, allow_mismatch)
    if sha256_file(arc_path) != recipe_hash:
        raise Refused("arc recipe changed while its parts were being resolved")
    arc = A["arc"]
    out = out or _p(A["base"], arc.get("out")) or arc_path.with_suffix(".mp4")
    xf = float(arc.get("crossfade_s", XF_DEFAULT))
    if not XF_MIN <= xf <= XF_MAX:
        raise Refused(f"crossfade_s {xf} is outside {XF_MIN}-{XF_MAX} s")
    target = float(arc.get("target_lufs", TARGET_LUFS))
    if A["identity_override"]:
        log("  WARNING identity check overridden: " + A["identity_override"] + " | " + "; ".join(A["identity_problems"]))
    log(f"arc {arc_path.name}: {len(A['parts'])} parts, {A['total']:.2f} s, chapters "
        + ", ".join(f"{c['ts']} {c['title']}" for c in A["chapters"]["list"]))
    if check_only:
        return {"ok": True, "total_s": A["total"], "chapters": A["chapters"], "identity": A["identity"]}
    source_hashes = assembly_input_hashes(A)
    out.parent.mkdir(parents=True, exist_ok=True)
    buf, rides = build_audio(A, xf, target, log)
    wav = out.with_name(out.stem + ".mix.wav")
    import wave
    with wave.open(str(wav), "wb") as w:                  # 24-bit PCM: the mix the encoder gets
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(SR)
        w.writeframes(_to24((np.clip(buf, -1, 1) * 8388607.0).astype(np.int32)))
    ovl = render_video(A, wav, out, preset=preset or arc.get("x264_preset", "fast"), log=log)
    A["overlay_spans"] = [(o["at"], o["at"] + o["dur"]) for o in ovl]
    sheet = out.with_name(out.stem + ".joins.jpg")
    meas = measure_final(out, A, sheet, target)
    if sha256_file(arc_path) != recipe_hash:
        raise Refused("arc recipe changed during assembly; no acceptance receipt written")
    after_hashes = assembly_input_hashes(A)
    changed = [path for path in source_hashes if after_hashes.get(path) != source_hashes[path]]
    if after_hashes.keys() != source_hashes.keys() or changed:
        raise Refused("assembly inputs changed during assembly; no acceptance receipt written: "
                      + ", ".join(changed or sorted(set(after_hashes) ^ set(source_hashes))))
    chapters_txt = out.with_name(out.stem + ".chapters.txt")
    ch = A["chapters"]
    chapters_txt.write_text(("\n".join(f"{c['ts']} {c['title']}" for c in ch["list"]) + "\n") if ch["youtube_valid"]
                            else f"# {ch['note']}\n", encoding="utf-8")
    rec = {"final": str(out), "final_sha256": sha256_file(out),
           "arc": str(arc_path.resolve()), "arc_sha256": recipe_hash, "source_sha256": source_hashes,
           "made": time.strftime("%Y-%m-%d %H:%M:%S"), "total_s": round(A["total"], 3), "fps": FPS,
           "identity": A["identity"], "identity_override": A["identity_override"],
           "identity_problems": A["identity_problems"],
           "crossfade_s": xf, "target_lufs": target,
           "parts": [{"id": r["id"], "kind": r["kind"], "file": str(r["file"]), "slice": r["slice"],
                      "file_in": round(r["lo"], 4), "file_out": round(r["hi"], 4), "frames": r["n"],
                      "out_in": round(r["out_in"], 4), "out_out": round(r["out_out"], 4),
                      "src": _src_span(r), "chapter": r["chapter"], "ruling": r["ruling"],
                      "lufs_before": r.get("lufs_in"), "gain_db": r.get("gain_db"), "silent": r.get("silent"),
                      "level_exempt": r.get("exempt"), "edge_silence_s": r.get("edge_silence"),
                      "stamp": r["stamp"], "identity": r["identity"],
                      "render_size": r["file"].stat().st_size, "render_mtime": r["file"].stat().st_mtime}
                     for r in A["parts"]],
           "rides": rides, "overlays": ovl, "chapters": ch, "chapters_txt": str(chapters_txt),
           "measured": meas, "joins_sheet": str(sheet), "seconds": round(time.time() - t_start, 1)}
    tl = out.with_name(out.name + ".timeline.json")
    tl.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    try:
        wav.unlink()
    except OSError:
        pass
    log(f"done {out}: {meas['duration_s']} s (expected {meas['expected_s']}), integrated {meas['integrated_lufs']} "
        f"LUFS, TP {meas['true_peak_dbtp']} dBTP, parts ok {meas['all_parts_ok']}, joins ok {meas['all_joins_ok']}")
    return rec


def _to24(i32: np.ndarray) -> bytes:
    b = i32.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3]
    return np.ascontiguousarray(b).tobytes()


def _src_span(r) -> list | None:
    if not r.get("body_src"):
        return None
    t0, t1 = r["lo"] - r["body0"], r["hi"] - r["body0"]
    pts = [(float(a), float(b)) for a, b in r["body_src"]]
    s = [b for a, b in pts if t0 - 0.26 <= a <= t1 + 0.01]
    return [round(min(s), 2), round(max(s), 2)] if s else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("arc")
    ap.add_argument("--out")
    ap.add_argument("--check", action="store_true", help="validate stamps, identity and chapters only")
    ap.add_argument("--allow-identity-mismatch", metavar="REASON",
                    help="test arcs only: stitch parts of different people; the reason is recorded in the timeline")
    ap.add_argument("--preset", help="x264 preset (default fast)")
    a = ap.parse_args(argv)
    try:
        rec = stitch(Path(a.arc), Path(a.out) if a.out else None, a.check, a.allow_identity_mismatch, a.preset)
    except Refused as e:
        print(str(e.code), file=sys.stderr)
        return 2
    if a.check:
        print("CHECK_OK")
        return 0
    m = rec["measured"]
    print("ARC_OK" if (m["all_parts_ok"] and m["all_joins_ok"] and m["duration_ok"]) else "ARC_MEASURED_WITH_FAILURES")
    return 0 if (m["all_parts_ok"] and m["all_joins_ok"] and m["duration_ok"]) else 1


if __name__ == "__main__":
    sys.exit(main())
