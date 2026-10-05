"""Audio for sting_v3.py - the v2 builder, re-timed to v3's frames.

Same real CC0 gavel and whooshes, same placement rules (see
build_sting_audio.py); only the frame numbers and output path change.

Run:  python research/blender/build_sting_audio_v3.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_sting_audio as a  # noqa: E402

a.F_LAND = (10, 13, 16)      # sting_v3.F_T_IN landings
a.F_HIT1, a.F_HIT2 = 27, 37
a.F_STAR_LAUNCH, a.F_STAR_LAND = 37, 57
a.F_END = 90
a.OUT = Path(__file__).resolve().parent / "renders" / "sting_v3.wav"

if __name__ == "__main__":
    raise SystemExit(a.main())
