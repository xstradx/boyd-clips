# -*- coding: utf-8 -*-
"""Build config/boyd_voice_reference.npy - Judge Boyd's VOICE, for the Short's
speaker attribution (src/boydclips/diarize.voice_windows).

The face reference (config/boyd_reference.npy, tools/identity.py) says which
TILE is hers. This says which VOICE is hers, the same way across hearings:

  for every cached hearing section (work/<vid>/*.mp4):
    1. find Boyd's face by recognition (short_tiles.identify) - skip the
       section when she is not verified;
    2. her lip motion over the first 4 minutes (diarize.face_motion);
    3. ECAPA embeddings of the speech windows (diarize._ecapa_windows);
    4. her voice there = the mean embedding of the windows where her lips
       move most (top 15 %);
  then keep the sections that agree with the medoid section (cosine >= 0.55)
  and average them.

Built 2026-09-28 from 21 of 25 sections; checked on three HELD-OUT hearings
(Moore Y3UGSc7Cx3Q, RC Curtis 06RuZWBg1EM, handcuffs h0UH9b8ymco): Boyd's
windows 0.38-0.41 mean cosine, the defendant's 0.07-0.15.

    python tools/build_boyd_voice_reference.py [--exclude VID,VID] [--out PATH]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import diarize, render, short_tiles  # noqa: E402


def section_voice(path: Path, span_s: float = 240.0):
    d = render.probe_duration(path)
    span = min(d, span_s)
    tid = short_tiles.identify(path, 0.0, [span * (k + 0.5) / 10 for k in range(10)])
    if not tid.boyd_face:
        return None, tid.refusal
    t, e = diarize.face_motion(path, 0.0, (0.0, span), tid.boyd_face)
    z = diarize._smooth(diarize._robust_z(e), 5)
    c, X = diarize._ecapa_windows(path, 0.0, (0.0, span))
    if not len(c):
        return None, "no speech"
    v = np.interp(c, t, z)
    top = v >= np.quantile(v, 0.85)
    cb = X[top].mean(axis=0)
    return cb / np.linalg.norm(cb), f"{int(top.sum())} windows"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=str(ROOT / "work"))
    ap.add_argument("--exclude", default="")
    ap.add_argument("--out", default=str(diarize.VOICE_REFERENCE))
    args = ap.parse_args()
    exclude = {x for x in args.exclude.split(",") if x}
    cents = []
    for p in sorted(Path(args.work).glob("*/*.mp4")):
        if p.parent.name in exclude:
            continue
        vec, note = section_voice(p)
        print(f"{p.name:45s} {'OK ' if vec is not None else 'skip'} {note}")
        if vec is not None:
            cents.append(vec)
    if len(cents) < 3:
        print("too few sections with a verified Boyd")
        return 1
    C = np.stack(cents)
    sim = C @ C.T
    med = int(np.argmax(sim.sum(axis=1)))
    keep = sim[med] >= 0.55
    ref = C[keep].mean(axis=0)
    ref /= np.linalg.norm(ref)
    np.save(args.out, ref)
    print(f"reference from {int(keep.sum())}/{len(C)} sections -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
