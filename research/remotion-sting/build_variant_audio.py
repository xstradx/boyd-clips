"""Audio for the Remotion intro variants (src/Variants.tsx).

Reuses the real CC0 recordings and the placement helpers from
research/blender/build_sting_audio.py. Each variant is a cue sheet of
(sound, frame, gain, mode) with 0-based frames at 30 fps, matching the hit and
landing frames exported by Variants.tsx:

  onset  - the recording's first transient lands on the frame (gavel blows)
  peak   - whoosh trimmed to end just past its peak, peak 15 ms before the frame

Run:  python build_variant_audio.py   (writes public/<variant>.wav)
"""
import sys
import wave
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "blender"))
import build_sting_audio as a  # noqa: E402

FPS = 30
CUES = {
    # SWING: hits 20, 30; the other Ts drop at 36/40 (settle ~44/48); star lands 54
    "swing": [
        ("whoosh_c", 20, 0.35, "peak"), ("gavel_1blow", 20, 1.0, "onset"),
        ("whoosh_c", 30, 0.35, "peak"), ("gavel_1blow", 30, 1.0, "onset"),
        ("whoosh_c", 43, 0.25, "peak"), ("whoosh_c", 47, 0.22, "peak"),
        ("whoosh_a", 54, 0.40, "peak"),
    ],
    # STRIKES: hits 14, 24, 34; star lands 47
    "strikes": [
        ("whoosh_c", 14, 0.30, "peak"), ("gavel_1blow", 14, 0.90, "onset"),
        ("whoosh_c", 24, 0.30, "peak"), ("gavel_1blow", 24, 0.95, "onset"),
        ("whoosh_c", 34, 0.34, "peak"), ("gavel_1blow", 34, 1.00, "onset"),
        ("whoosh_a", 47, 0.40, "peak"),
    ],
    # BIGHIT: letters land ~8-14, rise ends 32, hit 39, star apex ~49, lands 60
    "bighit": [
        ("whoosh_c", 8, 0.28, "peak"), ("whoosh_c", 11, 0.25, "peak"), ("whoosh_c", 14, 0.22, "peak"),
        ("whoosh_b", 32, 0.22, "peak"),
        ("gavel_1blow", 39, 1.0, "onset"), ("gavel_1blow", 39, 0.6, "onset"),
        ("whoosh_a", 49, 0.30, "peak"), ("whoosh_c", 60, 0.35, "peak"),
        ("gavel_1blow", 60, 0.22, "onset"),
    ],
    # TOPPLE (double): letters land ~9-15, hits 30 + 40 (real double strike,
    # 325 ms apart vs 333 ms in picture), star lands 64. 96 frames.
    "topple": [
        ("whoosh_c", 9, 0.26, "peak"), ("whoosh_c", 12, 0.23, "peak"), ("whoosh_c", 15, 0.20, "peak"),
        ("whoosh_c", 30, 0.30, "peak"), ("gavel_2blow", 30, 1.0, "onset"),
        ("whoosh_c", 40, 0.22, "peak"),
        ("whoosh_a", 64, 0.40, "peak"),
    ],
}
DURATION_S = 3.0
DURATIONS = {"topple": 3.2}   # seconds, where a variant runs longer


def build(name: str, cues) -> Path:
    total = int(DURATIONS.get(name, DURATION_S) * a.SR)
    buf = [0.0] * total
    lead = int(a.LEAD_MS / 1000 * a.SR)
    for snd, frame, gain, mode in cues:
        d = a.read_wav(a.SFX / f"{snd}.wav")
        t = int(frame / FPS * a.SR)
        if mode == "onset":
            a.mix(buf, d, t - a.first_onset(d), gain)
        else:
            w, pk = a.shape_whoosh(d, tail_ms=70.0, fade_ms=55.0) if snd != "whoosh_c" else a.shape_whoosh(d)
            a.mix(buf, w, t - pk - lead, gain)
    peak = max(abs(v) for v in buf) or 1.0
    scale = 10 ** (-3.0 / 20) / peak
    out = HERE / "public" / f"{name}.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(a.SR)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(v * scale * 32767))))
                               for v in buf))
    print(f"{out.name}: {len(cues)} cues, raw peak {peak:.3f} -> -3 dBFS")
    return out


if __name__ == "__main__":
    for n, c in CUES.items():
        build(n, c)
