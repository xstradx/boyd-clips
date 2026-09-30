"""Measure how human a narration sounds (research, 2026-09-30).

Nathan on the TTT narration: "Idk the best way to completely get this right and consistent but please figure it out".
Claude cannot listen, so this measures what listeners react to:
  utmos      UTMOS22 predicted naturalness (1-5), trained on human ratings of synthetic speech
  f0_range   pitch range in semitones (5th-95th percentile) - monotone reads are narrow
  f0_move    how much the pitch level moves from phrase to phrase (std of phrase medians, semitones)
  rate_var   how much the speaking rate changes between phrases (coefficient of variation of words/s)
  pauses     pauses between words over 120 ms per 10 s, and their mean length
Phrases are Whisper's segments.

  python tools/voice_metrics.py FILE [FILE ...] [--window 15]
"""
import argparse
import json
import sys

import librosa
import numpy as np
import torch

_UT = None
_ASR = None


def utmos(y16: np.ndarray) -> float:
    global _UT
    if _UT is None:
        _UT = torch.hub.load("tarepan/SpeechMOS:v1.2.0", "utmos22_strong", trust_repo=True).eval()
    with torch.no_grad():
        return float(_UT(torch.from_numpy(y16).unsqueeze(0), 16000))


def measure(y16: np.ndarray, tmp="_vm.wav") -> dict:
    import soundfile as sf
    from faster_whisper import WhisperModel
    global _ASR
    if _ASR is None:
        _ASR = WhisperModel("small", device="cpu", compute_type="int8")
    sf.write(tmp, y16, 16000)
    segs = list(_ASR.transcribe(tmp, word_timestamps=True)[0])
    words = [w for s in segs for w in s.words]
    f0, _, _ = librosa.pyin(y16, fmin=60, fmax=400, sr=16000)
    t = librosa.times_like(f0, sr=16000)
    ok = ~np.isnan(f0)
    st = 12 * np.log2(f0[ok] / np.median(f0[ok])) if ok.sum() > 10 else np.array([0.0])
    meds, rates = [], []
    for s in segs:
        m = ok & (t >= s.start) & (t < s.end)
        if m.sum() > 5:
            meds.append(12 * np.log2(np.median(f0[m]) / np.median(f0[ok])))
        n = len(s.words or [])
        if s.end - s.start > 0.4 and n:
            rates.append(n / (s.end - s.start))
    gaps = [b.start - a.end for a, b in zip(words, words[1:]) if b.start - a.end > 0.12]
    dur = len(y16) / 16000
    return {"utmos": round(utmos(y16), 2),
            "f0_range": round(float(np.percentile(st, 95) - np.percentile(st, 5)), 1),
            "f0_move": round(float(np.std(meds)), 2) if len(meds) > 1 else None,
            "rate_var": round(float(np.std(rates) / np.mean(rates)), 2) if len(rates) > 1 else None,
            "wps": round(len(words) / dur, 2),
            "pauses_per_10s": round(len(gaps) / dur * 10, 1),
            "pause_mean": round(float(np.mean(gaps)), 2) if gaps else 0.0,
            "text": " ".join(s.text.strip() for s in segs)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--window", type=float, default=0.0, help="score in windows of N s (0 = whole file)")
    a = ap.parse_args()
    for f in a.files:
        y, _ = librosa.load(f, sr=16000)
        if a.window:
            n = int(a.window * 16000)
            for i in range(0, len(y) - n + 1, n):
                print(json.dumps({"file": f, "at": i // 16000, **measure(y[i:i + n])}))
        else:
            print(json.dumps({"file": f, **measure(y)}))
        sys.stdout.flush()
