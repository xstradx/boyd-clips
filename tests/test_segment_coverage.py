"""analyze.uncovered_spans: long stretches of speech that no segmented case covers get segmented again.

3yrs1a4NKhs (2026-10-01): the one-pass segmenter returned nothing between 8405 and 11978 s, where the 55-minute
Galvan sentencing sat in captions running at ~170 words a minute.
"""
from boydclips.analyze import uncovered_spans
from boydclips.transcribe import Word


def _speech(a: float, b: float, per_min: float = 170.0) -> list[Word]:
    step = 60.0 / per_min
    out, t = [], a
    while t < b:
        out.append(Word(t, "word"))
        t += step
    return out


def test_a_skipped_hearing_is_found():
    words = _speech(8000, 12200)
    cases = [{"start_s": 8051, "end_s": 8171}, {"start_s": 8248, "end_s": 8405}, {"start_s": 11978, "end_s": 12152}]
    assert uncovered_spans(cases, words) == [(8405.0, 11978.0)]


def test_short_gaps_and_quiet_recesses_are_left_alone():
    words = _speech(0, 1000) + _speech(1000, 2400, per_min=8) + _speech(2400, 3000)
    cases = [{"start_s": 0, "end_s": 980}, {"start_s": 1300, "end_s": 1400}, {"start_s": 2400, "end_s": 3000}]
    # 980-1300 is only 320 s; 1400-2400 is 1000 s of near silence (a recess)
    assert uncovered_spans(cases, words) == []


def test_overlapping_cases_do_not_open_a_false_gap():
    words = _speech(0, 2000)
    cases = [{"start_s": 0, "end_s": 1500}, {"start_s": 200, "end_s": 400}, {"start_s": 1500, "end_s": 2000}]
    assert uncovered_spans(cases, words) == []
