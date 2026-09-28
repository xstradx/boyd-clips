# -*- coding: utf-8 -*-
"""tools/reverse_edit.py: the sample-level measurements on signals with known edits.

Pure numpy (no downloads, no ffmpeg): a speech-like source (noise bursts with
syllable envelopes over room tone), a 'Short' cut from it with known offsets,
fades and a crossfade, and an unrelated signal that must not match.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import reverse_edit as R  # noqa: E402

SR = R.SR


def _source(seconds=30.0, seed=1):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    room = 0.002 * rng.standard_normal(n)
    env = np.zeros(n)
    t = 0.0
    while t < seconds - 0.5:
        d = rng.uniform(0.08, 0.3)                      # a syllable
        a, b = int(t * SR), int((t + d) * SR)
        env[a:b] = np.hanning(b - a) * rng.uniform(0.2, 0.6)
        t += d + rng.choice([0.02, 0.05, 0.4, 0.9], p=[0.5, 0.3, 0.15, 0.05])
    from scipy.signal import butter, sosfilt
    voice = sosfilt(butter(4, [120, 3500], btype="band", fs=SR, output="sos"), rng.standard_normal(n))
    return (room + env * voice).astype(np.float32)


def _piece(p, src):
    return src[int(round(p[0] * SR)):int(round(p[1] * SR))].astype(np.float64)


@pytest.fixture(scope="module")
def made():
    src = _source()
    # piece 1: src 2.0-6.0 ; hard cut ; piece 2: src 10.0-14.0 with a 20 ms
    # sequential fade out + 20 ms fade in into piece 3: src 18.5-22.0
    p1, p2, p3 = _piece((2.0, 6.0), src), _piece((10.0, 14.0), src), _piece((18.5, 22.0), src)
    k = int(0.020 * SR)
    p2[-k:] *= np.linspace(1, 0, k, endpoint=False)
    p3[:k] *= np.linspace(0, 1, k, endpoint=False)
    short = np.concatenate([p1, p2, p3]).astype(np.float32)
    return src, short


def test_fine_offset_is_sample_accurate(made):
    src, short = made
    f = R.fine_piece(short, src, 0.5, 3.5, 2.0 + 0.003)       # coarse guess 3 ms off
    assert f is not None
    assert abs(f["o"] - 2.0) < 0.0002                          # < 0.2 ms
    assert f["evar"] > 0.95


def test_hard_cut_junction(made):
    src, short = made
    pa = {"o": 2.0, "gain": 1.0}
    pb = {"o": 10.0 - 4.0, "gain": 1.0}
    e = R.edge_fit(short, src, pa, pb, 3.7, 4.3)
    assert abs(e["cut_t"] - 4.0) < 0.001
    assert e["fade_out_ms"] == 0 and e["fade_in_ms"] == 0


def test_sequential_fades_measured(made):
    src, short = made
    pa = {"o": 10.0 - 4.0, "gain": 1.0}
    pb = {"o": 18.5 - 8.0, "gain": 1.0}
    e = R.edge_fit(short, src, pa, pb, 7.7, 8.3)
    assert abs(e["cut_t"] - 8.0) < 0.002
    assert e["curve"] == "sequential"
    assert e["fade_out_ms"] == 20 and e["fade_in_ms"] == 20


def test_crossfade_measured():
    src = _source(seed=2)
    a, b = _piece((1.0, 5.04), src), _piece((12.0, 16.0), src)
    L = int(0.040 * SR)
    w = np.linspace(0, 1, L, endpoint=False)
    short = np.concatenate([a[:-L], a[-L:] * (1 - w) + b[:L] * w, b[L:]]).astype(np.float32)
    J = (len(a) - L / 2) / SR                                  # centre of the overlap
    pa = {"o": 1.0, "gain": 1.0}
    pb = {"o": 12.0 - (len(a) - L) / SR, "gain": 1.0}
    e = R.edge_fit(short, src, pa, pb, J - 0.3, J + 0.3)
    assert e["curve"] == "crossfade"
    assert e["overlap_ms"] == 40
    assert abs(e["cut_t"] - J) < 0.002


def test_unrelated_audio_is_not_explained():
    src = _source(seed=3)
    other = _source(seed=4)
    f = R.fine_piece(other, src, 1.0, 4.0, 5.0)
    assert f is None or f["evar"] < R.EVAR_MIN


def test_weighted_percentile():
    assert R.wpercentile([1, 2, 3], [1, 1, 100], [0.5])[0] == pytest.approx(3.0, abs=0.05)
