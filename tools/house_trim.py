"""Where the house long-form cuts silence: tools/house_longform.py builds its SEGS here and tools/house_plan.py's caption
mirror uses the same code, so the planner's body times match the render.

The hearing plays in order; only a silence over GAP s between transcript words is cut, with KEEP s of air left on
each side (spec/HOUSE_EDIT.md, "Real court"). That trusts one model's word times. 2026-09-30, jumpsuit case
(3S7qk31dXdU:1): large-v3 missed a quiet "No, ma'am"-like reply at 612.6-613.1 and timed the end of "segregation" early
(speech to 535.15, cut at 534.88), so the render dropped the reply and said "admin segregate".

With the plan's "trim_edge_db" (tools/house_plan.py writes -50.0 into new plans; older plans keep the word-only rule and
render exactly as before), each cut edge then moves outward while the source audio there is still above that level
(or 12 dB over the span's own noise floor, whichever is higher), at most MAX_EXT s, plus PAD s of air. A cut that
shrinks under MIN_CUT s is not made at all.

A plan's optional "cuts" [[a, b, why], ...] (source seconds inside the edit) leave out a stretch that only repeats
what was already shown or is pure paperwork: the words that start inside a cut are dropped before the segments are
built (their captions go with them), and after widen() every segment is clipped out of the cuts. Without "cuts"
nothing changes.
"""
from __future__ import annotations

import re
import subprocess

import numpy as np

GAP, KEEP = 1.0, 0.3          # tools/house_longform.py: a silence over GAP s is cut, KEEP s of air kept each side
HOP = 0.02                    # loudness frame, s
SR = 16000
MAX_EXT = 0.8                 # an edge moves at most this far into the silence
PAD = 0.08                    # air kept past the last loud frame
MIN_CUT = 0.25                # a cut shorter than this after widening is not worth the jump
FLOOR_MARGIN = 12.0           # dB over the span's 5th-percentile level: a hissy line never counts as speech
WORD_FIXES = {"zoom": "Zoom"}  # caption word fixes every plan gets (its own "word_fixes" come on top)


def segments(words: list[dict], e0: float, e1: float, gap: float = GAP, keep: float = KEEP,
             *, protected=()) -> list[tuple]:
    """Automatic silence cuts never cross a selected source citation.

    Keep the whole pause when its removal would intersect cited evidence.
    Explicit editorial cuts are still applied separately and validated by the
    source-story gate; this does not bless a missing word or ruling.
    """
    segs, a_ = [], e0
    ew = [x for x in words if e0 <= x["t"] < e1]
    for x, y in zip(ew, ew[1:]):
        if y["t"] - x["e"] > gap:
            ca, cb = x["e"] + keep, y["t"] - keep
            if any(ca < b and cb > a for a, b in protected):
                continue
            segs.append((a_, x["e"] + keep))
            a_ = y["t"] - keep
    segs.append((a_, e1))
    return segs


def loudness(src, offset: float, s0: float, s1: float) -> np.ndarray:
    """dBFS of the source audio in HOP s frames from source second s0 to s1 (mono, 16 kHz)."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{s0 - offset:.3f}", "-t", f"{s1 - s0:.3f}",
                          "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)
    n = int(round(SR * HOP))
    k = len(x) // n
    if k == 0:
        raise RuntimeError(f"no audio decoded from {src} at {s0}-{s1}")
    fr = x[: k * n].reshape(k, n)
    return 10 * np.log10(np.mean(fr * fr, 1) + 1e-12)


def threshold(db: np.ndarray, edge_db: float) -> float:
    return max(float(edge_db), float(np.percentile(db, 5)) + FLOOR_MARGIN)


def widen(segs: list[tuple], db: np.ndarray, s0: float, edge_db: float) -> list[tuple]:
    """Move every interior cut edge out of audio still above the threshold (see the module doc). The edit's own start
    and end never move."""
    if len(segs) < 2:
        return list(segs)
    thr = threshold(db, edge_db)

    def loud(t):
        i = int(np.floor((t - s0) / HOP + 1e-9))
        return 0 <= i < len(db) and db[i] > thr

    out = [[a, b] for a, b in segs]
    for i in range(len(out) - 1):
        b0, a0 = out[i][1], out[i + 1][0]
        b = b0
        while b < a0 and b - b0 < MAX_EXT and loud(b):          # the kept part runs on while it is still speech
            b += HOP
        if b > b0:
            b = min(a0, b + PAD)
        a = a0
        while a > b and a0 - a < MAX_EXT and loud(a - HOP):     # the next part starts where its speech starts
            a -= HOP
        if a < a0:
            a = max(b, a - PAD)
        out[i][1] = round(b, 3) if b != b0 else b0              # an edge that did not move keeps its exact value
        out[i + 1][0] = round(a, 3) if a != a0 else a0
    merged = []
    for a, b in out:
        if merged and a - merged[-1][1] < MIN_CUT:              # widened into each other: the silence just plays
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [tuple(s) for s in merged]


HONORIFICS = {"mr", "mr.", "ms", "ms.", "mrs", "mrs.", "miss", "dr", "dr.", "detective", "officer", "deputy",
              "sergeant", "sgt", "sgt."}


def drop_masked(words: list[dict], names) -> list[dict]:
    """Caption words with every masked name LEFT OUT (Nathan 2026-10-12: "Just leave it out" - "[her name]" looked
    unfinished). A title right before the name goes with it ("Mr. Garza?" -> "?" moves onto the word before), the
    name's own end punctuation (. ? !) moves onto the previous kept word, commas drop. Audio is never touched.
    house_longform.py (the captions) and house_plan.py (their mirror) both call this, so they always agree."""
    out: list[dict] = []
    for x in words:
        core = x["w"].strip(".,?!")
        if core not in names:
            out.append(x)
            continue
        if out and out[-1]["w"].lower().rstrip(",") in HONORIFICS:
            out.pop()
        end = "".join(ch for ch in x["w"][len(x["w"].rstrip(".,?!")):] if ch in ".?!")
        if end and out and not out[-1]["w"].endswith((".", "?", "!")):
            out[-1] = dict(out[-1], w=out[-1]["w"].rstrip(",") + end)
    return out


_TITLES = "|".join(sorted({h.rstrip(".") for h in HONORIFICS}, key=len, reverse=True))
NAME_PLACEHOLDER = re.compile(rf",?\s*(?:\b(?:{_TITLES})\.?\s+)?\[[^\[\]]*\bnames?\b[^\[\]]*\],?", re.IGNORECASE)


def strip_name_placeholders(text: str) -> str:
    """A caption fix's text with every name placeholder ("[name]", "[her name]", a title before it) LEFT OUT, the
    same as drop_masked does for heard words (backpack 2026-10-13: a fix carrying "Good luck to you, Ms. [name]."
    rendered the placeholder). "[inaudible]" and other non-name placeholders are kept."""
    out = NAME_PLACEHOLDER.sub("", str(text))
    out = re.sub(r"\s+([.,?!])", r"\1", out)
    return " ".join(out.split()).lstrip(",. ")


def drop_bracket_words(words: list[dict]) -> list[dict]:
    """Heard words without the transcript's bracket placeholders ("[name]", "[inaudible]"). A title right before a
    name placeholder goes with it ("Ms. [name] stated" read "Ms. stated", shotgun 2026-10-13) and the name's end
    punctuation moves onto the previous kept word, as drop_masked does for real names."""
    out: list[dict] = []
    for x in words:
        if "[" not in x["w"]:
            out.append(x)
            continue
        if re.search(r"\bnames?\b", x["w"], re.IGNORECASE) and out \
                and out[-1]["w"].lower().rstrip(",") in HONORIFICS:
            out.pop()
        end = "".join(ch for ch in x["w"][len(x["w"].rstrip(".,?!")):] if ch in ".?!")
        if end and out and not out[-1]["w"].endswith((".", "?", "!")):
            out[-1] = dict(out[-1], w=out[-1]["w"].rstrip(",") + end)
    return out


def cut_words(words: list[dict], cuts) -> list[dict]:
    """The words that start outside every cut (see the module doc)."""
    if not cuts:
        return words
    return [x for x in words if not any(c[0] <= x["t"] < c[1] for c in cuts)]


def clip_cuts(segs: list[tuple], cuts) -> list[tuple]:
    """The kept spans with every cut taken out; a piece left shorter than MIN_CUT is not kept."""
    if not cuts:
        return segs
    out = list(segs)
    for c in sorted(cuts, key=lambda c: c[0]):
        a, b = float(c[0]), float(c[1])
        nxt = []
        for s0, s1 in out:
            if s1 <= a or s0 >= b:
                nxt.append((s0, s1))
                continue
            if a - s0 >= MIN_CUT:
                nxt.append((s0, a))
            if s1 - b >= MIN_CUT:
                nxt.append((b, s1))
        out = nxt
    return out


def soft(x: np.ndarray, sr: int, cut_hz: float = 7000.0) -> np.ndarray:
    """Round off a sound effect's top end (one-pole low-pass near 7 kHz) and give it a 4 ms fade-in. Nathan 2026-09-30:
    "the sounds are also a little loud i feel like they could be more refined". Used by the intro and the body."""
    a = float(np.exp(-2 * np.pi * cut_hz / sr))
    try:
        from scipy.signal import lfilter
        y = lfilter([1 - a], [1, -a], x.astype(np.float64)).astype(x.dtype)
    except ImportError:
        y = np.empty_like(x)
        acc = 0.0
        for i, v in enumerate(x):
            acc = (1 - a) * v + a * acc
            y[i] = acc
    f = min(len(y), int(sr * 0.004))
    y[:f] *= np.linspace(0, 1, f)
    return y
