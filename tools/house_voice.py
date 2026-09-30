"""The intro narration: several whole takes, measured, and the most human one kept (2026-09-30).

Nathan pointed at Isaac's "How I Actually Make AI Voice Sound Real" (https://youtu.be/KhQTKG3Xtbs: a designed channel
voice, eleven_multilingual_v2, looser stability, more style, delivery marks in the script, several takes). A first
build stitched one take per sentence; Nathan: "sounded a little un natural". Measured the same day
(research/voice/voice_matrix.py, 36 narrations of two scripts): sentence stitching flattens the pitch from phrase to
phrase (0.9 semitones vs ~2 in the reference narration), and takes of ONE script with ONE setting range from flat
(0.4) to human (2.7) - so no setting is reliably good, and one take is a coin flip. Consistency comes from selection:

- TAKES whole-paragraph takes (no seams), looser settings, a little faster (whole reads ran ~2.8 words/s vs ~3.1).
- Each take is measured (tools/voice_metrics.py): UTMOS naturalness, Whisper word check, phrase-to-phrase pitch
  movement, rate variation, words/s.
- A take that drops words is out; the rest are ranked against the reference narration's ranges and the best kept.
- Dead gaps over 0.6 s inside the take are shortened (a "..." keeps its beat); high-pass + light compression.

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
SETTINGS = {"stability": 0.3, "similarity_boost": 0.7, "style": 0.6, "use_speaker_boost": True, "speed": 1.12}
TAKES = 4
SR = 44100
# the reference narration (8 windows of 18 s): pitch movement 0.9-4.3 st (median ~2), rate variation 0.09-0.41,
# 2.3-3.9 words/s (median ~3.1)
REF_MOVE, REF_WPS = 2.0, 3.1


def sentences(script: str) -> list[str]:
    """Split after . ! ? (an ellipsis "..." stays inside its sentence as a beat)."""
    parts = re.split(r"(?<=[.!?])(?<!\.\.\.)\s+(?=[A-Z0-9\"'])", " ".join(script.split()))
    return [p for p in parts if p.strip()]


def _norm(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", s.lower().replace("-", " ")).split()


def _tts(key: str, voice_id: str, text: str) -> bytes:
    body = {"text": text, "model_id": MODEL, "voice_settings": SETTINGS}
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


def _tighten(x: np.ndarray, keep_s: float = 0.6, thr: float = 0.012) -> np.ndarray:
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


def score(m: dict, script: str) -> tuple[bool, float]:
    """(usable, how close to human narration). Unusable: words missing. Higher is better."""
    want = set(_norm(script))
    miss = len(want - set(_norm(m.get("text", "")))) / max(1, len(want))
    usable = miss <= 0.12
    move = m.get("f0_move") or 0.0
    rv = m.get("rate_var") or 0.0
    s = (m["utmos"] - 4.0) * 2                        # naturalness (the synthetic takes sit at ~4.2-4.5)
    s += min(move, 3.0) / REF_MOVE                    # phrase-to-phrase movement, the robotic tell when it is flat
    s -= max(0.0, move - 3.5) * 0.5                   # ...but not a sing-song read
    s -= abs(m["wps"] - REF_WPS) * 0.8                # pace
    s -= 0.5 if not 0.09 <= rv <= 0.41 else 0.0       # rate that never changes (or lurches)
    return usable, round(s - miss * 5, 3)


def make_narration(script: str, voice_id: str, out: str | Path, workdir: str | Path, key: str | None = None) -> dict:
    """Generate TAKES whole takes, measure them, keep the most human; writes `out` (mp3), returns the record."""
    import librosa
    from voice_metrics import measure
    key = key or open(os.path.expanduser("~/.claude/secrets/elevenlabs_api_key")).read().strip()
    wd = Path(workdir) / "vo_takes"
    wd.mkdir(parents=True, exist_ok=True)
    takes = []
    for k in range(TAKES):
        p = wd / f"take_{k}.mp3"
        p.write_bytes(_tts(key, voice_id, script))
        x = _tighten(_trim(_decode(p)))
        m = measure(librosa.resample(x, orig_sr=SR, target_sr=16000), str(wd / "_m.wav"))
        usable, s = score(m, script)
        takes.append({"take": p.name, "x": x, "usable": usable, "score": s, **{k_: v for k_, v in m.items()}})
    pool = [t for t in takes if t["usable"]] or takes
    best = max(pool, key=lambda t: t["score"])
    raw = wd / "best.f32"
    best["x"].astype(np.float32).tofile(raw)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(raw),
                    "-af", "highpass=f=80,acompressor=threshold=-20dB:ratio=2:attack=5:release=80",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    raw.unlink()
    rec = {"model": MODEL, "settings": SETTINGS, "chosen": best["take"], "all_usable": all(t["usable"] for t in takes),
           "takes": [{k_: v for k_, v in t.items() if k_ != "x"} for t in takes]}
    json.dump(rec, open(wd / "takes.json", "w", encoding="utf-8"), indent=1)
    return rec
