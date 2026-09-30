"""The real recogniser on the nurse hearing (Of3WRJrWw0U:6925). Opt-in: it
loads faster-whisper large-v3 and hears ~10 minutes of audio (about 25 s
cold on the RTX 5080, measured 2026-09-29).

    BOYD_REAL_ASR=1 python -m pytest -q tests/test_hearing_asr_real.py
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from boydclips import hearing_asr
from boydclips.transcribe import get_transcript

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work" / "Of3WRJrWw0U"
SECTION = WORK / "Of3WRJrWw0U_6925_6901.00-7873.00.mp4"

pytestmark = pytest.mark.skipif(
    os.environ.get("BOYD_REAL_ASR") != "1" or not SECTION.is_file()
    or not (WORK / "Of3WRJrWw0U.transcript.json").is_file(),
    reason="set BOYD_REAL_ASR=1 (and keep the nurse section + transcript on disk) to run the model")


def _text(words, a, b):
    return " ".join(re.sub(r"[^a-z0-9' ]", "", w.w.lower()) for w in words if a <= w.t <= b)


def test_nurse_window_is_heard_right(tmp_path):
    words = hearing_asr.transcribe_window(SECTION, 6901.0, 7227.0, 7850.0, cache_dir=tmp_path)
    assert "meth and vitamins" in _text(words, 7640, 7660)          # captions: "math and veteran."
    assert "marijuana and what else" in _text(words, 7603, 7620)    # captions: "Marilyn. And what else?"
    assert "who knows what will end up happening" in _text(words, 7800, 7830)
    assert all(w.aligned and w.measured and w.e >= w.t for w in words)
    assert sum(w.sent_end for w in words if 7800 <= w.t <= 7830) >= 5  # real sentence edges in the ending

    captions = get_transcript("Of3WRJrWw0U", WORK)
    merged, rec = hearing_asr.hearing_transcript(captions, SECTION, 6901.0, 7227.0, 7850.0, cache_dir=tmp_path)
    assert rec["used"] and "math" not in _text(merged.words, 7640, 7660)
    # her one-word answers Whisper drops are kept from the captions
    assert "positive for drugs well" in _text(merged.words, 7630, 7645)
    assert "more meth no and who knows" in _text(merged.words, 7800, 7830)
