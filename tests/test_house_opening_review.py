"""Pre-delivery opening review (tools/house_opening_review.py; Nathan 2026-10-12, "review the
rendered opening and intro-to-court transition with audio"). Synthetic signals and frames only."""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_opening_review as hor  # noqa: E402

FPS = 30.0


# ---------------------------------------------------------------------------- audio helpers

def _lowpass(x: np.ndarray, taps: int) -> np.ndarray:
    k = np.hanning(taps + 2)[1:-1]
    return np.convolve(x, k / k.sum(), mode="same")


def _word(rng, sr: int, dur: float, taps: int = 5) -> np.ndarray:
    """A speech-like burst: band-limited noise under a syllable envelope."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    env = np.sin(np.pi * t / dur) ** 2 * (0.6 + 0.4 * np.sin(2 * np.pi * 4.0 * t) ** 2)
    return (_lowpass(rng.standard_normal(n), taps) * env * 0.3).astype(np.float64)


def _speech(rng, sr: int, seconds: float, taps: int = 5) -> np.ndarray:
    """Words of 0.2-0.5 s separated by short pauses, plus a faint noise floor."""
    out = []
    total = 0
    while total < seconds * sr:
        w = _word(rng, sr, rng.uniform(0.2, 0.5), taps)
        gap = np.zeros(int(rng.uniform(0.03, 0.12) * sr))
        out += [w, gap]
        total += len(w) + len(gap)
    x = np.concatenate(out)[: int(seconds * sr)]
    return x + rng.standard_normal(len(x)) * 1e-4


# ---------------------------------------------------------------------------- 1. replayed audio

def test_replay_detected():
    sr = 8000
    rng = np.random.default_rng(1)
    x = _speech(rng, sr, 8.0)
    cut, lag = int(5.0 * sr), int(0.6 * sr)
    y = np.concatenate([x[:cut], x[cut - lag:cut], x[cut:]])     # the 0.6 s before 5.0 plays twice
    ev = hor.find_audio_replays(y, sr, thr=0.98)
    assert len(ev) == 1, ev
    e = ev[0]
    assert e["lag_s"] == pytest.approx(0.6, abs=0.002)
    assert e["start"] == pytest.approx(5.0, abs=0.12)
    assert e["end"] == pytest.approx(5.6, abs=0.12)
    assert e["corr"] > 0.99


def test_natural_repeated_word_not_detected():
    """The same word said twice is different audio: no replay even at a looser threshold."""
    sr = 8000
    rng = np.random.default_rng(2)
    a = _speech(rng, sr, 3.0)
    word1 = _word(np.random.default_rng(10), sr, 0.45)
    word2 = _word(np.random.default_rng(11), sr, 0.45) * 1.1   # same shape and spectrum, new take
    gap = np.zeros(int(0.15 * sr))
    y = np.concatenate([a, word1, gap, word2, gap, _speech(rng, sr, 2.0)])
    assert hor.find_audio_replays(y, sr, thr=0.98) == []
    assert hor.find_audio_replays(y, sr, thr=0.9) == []


def test_sustained_tone_is_not_a_replay():
    """A periodic tone correlates with itself at every period; the sharp-peak test rejects it."""
    sr = 8000
    t = np.arange(int(3.0 * sr)) / sr
    tone = 0.3 * np.sin(2 * np.pi * 220.0 * t) + 0.1 * np.sin(2 * np.pi * 440.0 * t)
    assert hor.find_audio_replays(tone, sr, thr=0.98) == []


def test_replay_at_sub_sample_lag_needs_the_fine_rate():
    """19 frames = 30400 samples at 48 kHz but 5066.67 at 8 kHz. The 8 kHz search finds the
    candidate; the 48 kHz re-measure gives the true ~1.0 correlation."""
    fsr, sr = 48000, 8000
    rng = np.random.default_rng(3)
    x = _speech(rng, fsr, 6.0, taps=9)
    cut, lag = int(4.0 * fsr), 30400
    y = np.concatenate([x[:cut], x[cut - lag:cut], x[cut:]])
    y8 = _lowpass(y, 11)[::6]
    ev = hor.find_audio_replays(y8, sr, fine=y, fine_sr=fsr)
    assert len(ev) == 1, ev
    assert ev[0]["lag_s"] == pytest.approx(lag / fsr, abs=1e-4)
    assert ev[0]["corr"] > 0.995
    assert ev[0]["start"] == pytest.approx(4.0, abs=0.12)


# ---------------------------------------------------------------------------- 2. picture replays

def _texture(rng, w: int, h: int, cells=(24, 14)) -> np.ndarray:
    base = rng.integers(0, 255, (cells[1], cells[0])).astype(np.float32)
    return np.clip(cv2.resize(base, (w, h), interpolation=cv2.INTER_CUBIC), 0, 255)


def _pan_frames(rng, n: int, w: int = 96, h: int = 54, step: int = 2) -> list[np.ndarray]:
    big = _texture(rng, w + step * n + 4, h, cells=(80, 14))
    return [big[:, i * step:i * step + w].astype(np.uint8) for i in range(n)]


def test_static_stretch_is_not_a_backward_jump():
    rng = np.random.default_rng(4)
    moving = _pan_frames(rng, 60)
    still = [moving[-1].copy() for _ in range(90)]
    more = _pan_frames(np.random.default_rng(5), 60)
    frames = np.stack(moving + still + more)
    assert hor.find_picture_replays(frames, FPS) == []


def test_replayed_moving_run_detected():
    rng = np.random.default_rng(6)
    src = _pan_frames(rng, 140)
    seq = src[:80] + src[61:140]                 # at index 80 the picture jumps back 19 frames
    ev = hor.find_picture_replays(np.stack(seq), FPS)
    assert len(ev) == 1, ev
    e = ev[0]
    assert e["offset_frames"] == 19
    assert e["start"] == pytest.approx(80 / FPS, abs=1.5 / FPS)
    assert e["frames"] == 19
    assert e["source_start"] == pytest.approx(61 / FPS, abs=1.5 / FPS)


# ---------------------------------------------------------------------------- 3. frozen holds

def _live(rng, n: int, w: int = 192, h: int = 108) -> list[np.ndarray]:
    """Footage with its own motion: a fixed background with blobs that move independently."""
    bg = _texture(rng, w, h)
    out = []
    pos = rng.uniform(20, 80, (6, 2))
    vel = rng.uniform(-3, 3, (6, 2))
    for _ in range(n):
        f = bg.copy()
        pos += vel
        for (x, y) in pos:
            cv2.circle(f, (int(x) % w, int(y) % h), 9, 255.0, -1)
        out.append(f.astype(np.uint8))
    return out


def _push(still: np.ndarray, n: int, zoom_to: float = 1.06) -> list[np.ndarray]:
    h, w = still.shape
    out = []
    for i in range(n):
        z = 1.0 + (zoom_to - 1.0) * i / max(1, n - 1)
        m = cv2.getRotationMatrix2D((w / 2, h / 2), 0.0, z)
        out.append(cv2.warpAffine(still, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT))
    return out


def test_frozen_run_longer_than_limit_detected():
    rng = np.random.default_rng(7)
    still = _texture(rng, 192, 108).astype(np.uint8)
    frames = _live(rng, 60) + [still] * 240 + _live(np.random.default_rng(8), 60)   # 2 s / 8 s / 2 s
    holds = hor.find_frozen_holds(np.stack(frames), FPS, speech=[(0.0, 12.0)], freeze_limit=6.0)
    assert len(holds) == 1, holds
    h = holds[0]
    assert h["start"] == pytest.approx(2.0, abs=0.2)
    assert h["end"] == pytest.approx(10.0, abs=0.2)
    assert h["with_speech"] and h["style"] == "frozen frame"


def test_push_on_one_still_counts_as_a_hold_but_live_footage_does_not():
    rng = np.random.default_rng(9)
    still = _texture(rng, 192, 108).astype(np.uint8)
    frames = _live(rng, 45) + _push(still, 225) + _live(np.random.default_rng(12), 240)   # 1.5 / 7.5 / 8 s
    holds = hor.find_frozen_holds(np.stack(frames), FPS, speech=[(0.0, 17.0)], freeze_limit=6.0)
    assert len(holds) == 1, holds
    assert holds[0]["start"] == pytest.approx(1.5, abs=0.25)
    assert holds[0]["end"] == pytest.approx(9.0, abs=0.25)
    assert holds[0]["style"] == "still with push/pan"


def test_short_still_and_silent_still():
    rng = np.random.default_rng(13)
    still = _texture(rng, 192, 108).astype(np.uint8)
    frames = np.stack(_live(rng, 30) + [still] * 120 + _live(np.random.default_rng(14), 30))   # 4 s still
    assert hor.find_frozen_holds(frames, FPS, speech=[(0.0, 6.0)], freeze_limit=6.0) == []
    frames = np.stack(_live(rng, 30) + [still] * 240 + _live(np.random.default_rng(15), 30))   # 8 s, no speech
    holds = hor.find_frozen_holds(frames, FPS, speech=[], freeze_limit=6.0)
    assert len(holds) == 1 and not holds[0]["with_speech"]


# ---------------------------------------------------------------------------- 4. repeated words

def _w(text, s, e):
    return {"w": text, "s": s, "e": e, "p": 0.9}


def test_repeated_words():
    words = [_w("in", 30.5, 30.7), _w("prison.", 30.7, 31.0), _w("All", 31.3, 31.5), _w("right", 31.5, 31.7),
             _w("Alright,", 32.0, 32.4), _w("you", 32.5, 32.6), _w("entered", 32.7, 33.0),
             _w("the", 40.0, 40.1), _w("the", 40.2, 40.3), _w("plea", 44.0, 44.3), _w("plea", 48.0, 48.3)]
    reps = hor.find_repeated_words(words)
    phrases = [(r["phrase"], r["first"][0]) for r in reps]
    assert ("all right", 31.3) in phrases            # "All right" / "Alright" normalise alike
    assert ("the", 40.0) in phrases
    assert all(r["phrase"] != "plea" for r in reps)  # 4 s apart: not an immediate repeat


def test_parse_allow():
    assert hor.parse_allow(["16-24.5", "30.0 - 31"]) == [(16.0, 24.5), (30.0, 31.0)]
    with pytest.raises(ValueError):
        hor.parse_allow(["sixteen"])
