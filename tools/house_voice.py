"""The intro narration, made the way Isaac's "How I Actually Make AI Voice Sound Real" does it (Nathan 2026-09-30:
"Use this technique", https://youtu.be/KhQTKG3Xtbs).

- eleven_multilingual_v2 (v3 drifts the voice), a little faster, lower stability, ~70% similarity, more style.
- A few words at a time: every sentence is generated three times; each take comes out with a slightly different
  tone and pace, and stitching the best take of each sentence is what takes the flat "one AI read" feel away.
- The script carries its own delivery: CAPS on the word to lean on, "..." for a beat, "!" where it earns it.
- Edit: trim each take, tight gaps between sentences, a real pause before the last line (the payoff), a high-pass
  to clean the low end.

A take is kept only if its transcription contains the sentence's words; among the kept takes that are
close to the quickest read, the most expressive one (widest pitch range) is used. Pauses inside a take are capped at
0.3 s.

  from house_voice import make_narration
  make_narration(script, voice_id, "vo_intro.mp3", workdir)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

import numpy as np

MODEL = "eleven_multilingual_v2"
SETTINGS = {"stability": 0.35, "similarity_boost": 0.7, "style": 0.5, "use_speaker_boost": True, "speed": 1.08}
TAKES = 3
SR = 44100
GAP_S, QUESTION_GAP_S, PAYOFF_GAP_S = 0.16, 0.28, 0.45


def sentences(script: str) -> list[str]:
    """Split after . ! ? (an ellipsis "..." stays inside its sentence as a beat)."""
    parts = re.split(r"(?<=[.!?])(?<!\.\.\.)\s+(?=[A-Z0-9\"'])", " ".join(script.split()))
    return [p for p in parts if p.strip()]


def _norm(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", s.lower().replace("-", " ")).split()


def _tts(key: str, voice_id: str, text: str, prev: str, nxt: str) -> bytes:
    body = {"text": text, "model_id": MODEL, "voice_settings": SETTINGS,
            "previous_text": prev or None, "next_text": nxt or None}
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_192",
                                 data=json.dumps(body).encode(),
                                 headers={"xi-api-key": key, "Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=180).read()


def _decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def _trim(x: np.ndarray, thr: float = 0.012) -> np.ndarray:
    nz = np.nonzero(np.abs(x) > thr)[0]
    if not len(nz):
        return x
    a, b = max(0, nz[0] - int(SR * 0.02)), min(len(x), nz[-1] + int(SR * 0.06))
    return x[a:b]


def _tighten(x: np.ndarray, keep_s: float = 0.3, thr: float = 0.012) -> np.ndarray:
    """Shorten every pause inside a take to keep_s (a "..." still gets its beat, a dead gap does not)."""
    win = int(SR * 0.02)
    q = np.convolve((np.abs(x) < thr).astype(np.float32), np.ones(win) / win, "same") > 0.98
    edges = np.flatnonzero(np.diff(np.r_[0, q.astype(np.int8), 0]))     # quiet runs as [start, end) pairs
    keep, out, i = int(SR * keep_s), [], 0
    for a, b in zip(edges[::2], edges[1::2]):
        if b - a > keep:
            out += [x[i:a + keep // 2]]
            i = b - keep // 2
    out.append(x[i:])
    return np.concatenate(out)


def _pitch_range(x: np.ndarray) -> float:
    import librosa
    y = librosa.resample(x, orig_sr=SR, target_sr=16000)
    f0, _, _ = librosa.pyin(y, fmin=60, fmax=400, sr=16000)
    f0 = f0[~np.isnan(f0)]
    if len(f0) < 10:
        return 0.0
    st = 12 * np.log2(f0 / np.median(f0))
    return float(np.percentile(st, 95) - np.percentile(st, 5))


def make_narration(script: str, voice_id: str, out: str | Path, workdir: str | Path, key: str | None = None) -> dict:
    """Generate, pick and stitch; writes `out` (mp3) and returns a record of the takes used."""
    from faster_whisper import WhisperModel
    key = key or open(os.path.expanduser("~/.claude/secrets/elevenlabs_api_key")).read().strip()
    wd = Path(workdir) / "vo_takes"
    wd.mkdir(parents=True, exist_ok=True)
    asr = WhisperModel("small", device="cpu", compute_type="int8")
    sents = sentences(script)
    chosen, record = [], []
    for i, s in enumerate(sents):
        prev, nxt = " ".join(sents[:i])[-300:], " ".join(sents[i + 1:])[:300]
        want = set(_norm(s))
        cands = []
        for k in range(TAKES):
            p = wd / f"s{i:02d}_t{k}.mp3"
            p.write_bytes(_tts(key, voice_id, s, prev, nxt))
            x = _tighten(_trim(_decode(p)))
            heard = " ".join(seg.text for seg in asr.transcribe(str(p))[0])
            got = set(_norm(heard))
            miss = len(want - got) / max(1, len(want))
            cands.append({"take": p.name, "x": x, "dur": len(x) / SR, "miss": round(miss, 2), "heard": heard.strip()})
        ok = [c for c in cands if c["miss"] <= 0.15] or sorted(cands, key=lambda c: c["miss"])[:1]
        fastest = min(c["dur"] for c in ok)
        good = [c for c in ok if c["dur"] <= fastest * 1.15]    # expressive, but never the slow dramatic read
        for c in good:
            c["range"] = _pitch_range(c["x"])
        best = max(good, key=lambda c: c["range"])
        chosen.append(best["x"])
        record.append({"sentence": s, "take": best["take"], "pitch_range_st": round(best["range"], 1),
                       "takes": [{k: c[k] for k in ("take", "dur", "miss", "heard")} for c in cands]})
    parts = []
    for i, x in enumerate(chosen):
        parts.append(x)
        if i < len(chosen) - 1:
            gap = PAYOFF_GAP_S if i == len(chosen) - 2 else QUESTION_GAP_S if sents[i].rstrip().endswith("?") else GAP_S
            parts.append(np.zeros(int(SR * gap), np.float32))
    y = np.concatenate(parts)
    f = int(SR * 0.01)
    y[:f] *= np.linspace(0, 1, f)
    y[-f:] *= np.linspace(1, 0, f)
    raw = wd / "stitched.f32"
    y.astype(np.float32).tofile(raw)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(raw),
                    "-af", "highpass=f=80,acompressor=threshold=-20dB:ratio=2:attack=5:release=80",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    raw.unlink()
    json.dump(record, open(wd / "takes.json", "w", encoding="utf-8"), indent=1)
    return {"model": MODEL, "settings": SETTINGS, "takes_per_sentence": TAKES, "sentences": record}
