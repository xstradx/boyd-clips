"""Tighten the pauses between narration sentences to a natural length, keeping every word.

The pause at each sentence end (a word ending in . ? !) is measured on the audio itself (speech offset to next onset
at -50 dBFS on a 10 ms envelope); silence is removed from its middle with a 10 ms crossfade so the breath-tails stay.
Writes the new take and its word times (the old times shifted by what was removed before each word).

usage: python tighten_vo.py vo_intro.mp3 vo_words.json out_dir [gap_s]
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

src, words_p, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
GAP = float(sys.argv[4]) if len(sys.argv) > 4 else 0.28
SR = 44100
x = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", str(SR), "-f", "f32le",
                                  "-"], capture_output=True, check=True).stdout, np.float32).copy()
words = json.load(open(words_p))
k = SR // 100
n = len(x) // k
env = 20 * np.log10(np.sqrt((x[: n * k].reshape(n, k) ** 2).mean(1)) + 1e-9)
loud = env > -50

cuts = []   # (cut_start_s, removed_s)
report = []
for i in range(len(words) - 1):
    if not words[i][0].rstrip('"').endswith((".", "?", "!")):
        continue
    a, b = words[i][2], words[i + 1][1]
    lo, hi = int((a - 0.25) * 100), int((b + 0.25) * 100)
    # the longest quiet run inside the window is the pause
    best, run0 = (0, 0), None
    for f in range(lo, min(hi, n)):
        if not loud[f]:
            run0 = f if run0 is None else run0
            if f + 1 - run0 > best[1] - best[0]:
                best = (run0, f + 1)
        else:
            run0 = None
    o, on = best[0] / 100, best[1] / 100
    gap = on - o
    rm = max(0.0, gap - GAP)
    report.append({"after": words[i][0], "gap_before": round(gap, 3), "gap_after": round(gap - rm, 3)})
    if rm > 0:
        mid = o + 0.06 + (gap - 0.06 - 0.04 - rm) / 2     # keep 60 ms of tail and 40 ms before the onset at least
        cuts.append((mid, rm))

y, last, X = [], 0, int(0.01 * SR)
for c0, rm in cuts:
    i0, i1 = int(c0 * SR), int((c0 + rm) * SR)
    seg = x[last:i0].copy()
    if y:                                              # crossfade into the previous piece's tail
        fade = np.linspace(0, 1, X, dtype=np.float32)
        y[-1][-X:] = y[-1][-X:] * (1 - fade) + seg[:X] * fade
        seg = seg[X:]
    y.append(seg)
    last = i1 - X
seg = x[last:].copy()
fade = np.linspace(0, 1, X, dtype=np.float32)
y[-1][-X:] = y[-1][-X:] * (1 - fade) + seg[:X] * fade
y.append(seg[X:])
y = np.concatenate(y)


def shift(t):
    return t - sum(rm for c0, rm in cuts if c0 < t)


new_words = [[w[0], round(shift(w[1]), 3), round(shift(w[2]), 3)] for w in words]
out.mkdir(parents=True, exist_ok=True)
y.astype(np.float32).tofile(out / "vo_tight.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i",
                str(out / "vo_tight.f32"), "-c:a", "libmp3lame", "-b:a", "320k", str(out / "vo_intro.mp3")], check=True)
json.dump(new_words, open(out / "vo_words.json", "w"))
print(json.dumps({"cuts": [(round(a, 3), round(r, 3)) for a, r in cuts], "gaps": report,
                  "len_before": round(len(x) / SR, 3), "len_after": round(len(y) / SR, 3)}, indent=1))
