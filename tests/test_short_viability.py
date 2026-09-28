"""A hearing is judged Short-viable from its transcript BEFORE any download.

oL6lV6gCyOc:5182 (2026-09-28): banger 6, downloaded, long-form rendered, then
the Short HELD. The banger started before the hearing window; only its last
20 s were inside it - the Short had no hook. (There is no length floor any
more: a Short with a hook and a payoff is viable at any length that fits.)
"""
from types import SimpleNamespace
from unittest.mock import Mock

from boydclips import banger_finder as bf
from boydclips import payoff_editor
from boydclips.transcribe import Transcript, Word

EXCHANGE = [
    "why didn't you report to probation last month?",
    "i was working a double shift at the plant.",
    "you were not working, the plant told your officer you quit.",
    "no ma'am i was covering for my cousin that week.",
    "your cousin does not work there and never has.",
    "he does, he started in the summer on nights.",
    "then why is there no record of him anywhere at all?",
    "i don't know what they wrote down about him.",
    "you keep making excuses every single time you come in here.",
    "i am trying to do everything you told me to do.",
    "you missed four reports and two drug tests in a row.",
    "i know but my car broke down on the highway.",
    "the bus stops right in front of the probation office.",
    "i didn't have the money for the bus that week.",
    "you had money for the concert, it's on your facebook.",
    "that was a gift from my girlfriend for my birthday.",
]
SENTENCE = "i am sentencing you to eight months in the county jail."


def _words(lines, start=100.0, step=0.35, gap=0.5):
    words, t = [], start
    for line in lines:
        for w in line.split():
            words.append(Word(round(t, 3), w))
            t += step
        t += gap
    return words


def _case(words, start, end, banger_start, banger_end, start_quote, end_quote, flavour="caught_lie"):
    return {"start_s": start, "end_s": end,
            "banger": {"start_s": banger_start, "end_s": banger_end, "score": 8, "flavour": flavour,
                       "why": "x", "exchange": [], "start_quote": start_quote,
                       "end_quote": end_quote}}


CFG: dict = {}


def test_a_full_exchange_with_a_sentence_is_viable():
    words = _words(EXCHANGE + [SENTENCE])
    case = _case(words, 99.0, words[-1].t + 5, 100.0, words[-12].t, "why didn't you report to probation",
                 "gift from my girlfriend for my birthday")
    v = payoff_editor.viability(case, "vid:99", words, CFG)
    assert v["ok"], v["reason"]
    assert 0 < v["duration_s"] <= payoff_editor.MAX_S
    assert v["hook"].startswith("why didn't you report")
    assert "eight months" in v["payoff"] and v["payoff_kind"] == "sentence"


def test_a_banger_mostly_outside_the_hearing_is_not_viable():
    """The 5182 shape: the hearing window starts near the end of the banger."""
    words = _words(EXCHANGE + [SENTENCE])
    tail_start = words[-40].t                                   # ~15 s of exchange left in the window
    case = _case(words, tail_start, words[-1].t + 5, 100.0, words[-12].t,
                 "why didn't you report to probation", "gift from my girlfriend for my birthday")
    v = payoff_editor.viability(case, "vid:5182", words, CFG)
    assert not v["ok"] and "the hook" in v["reason"]


def test_scheduling_for_the_first_three_seconds_is_not_a_hook():
    opener = "you need to call the office and check in every week at the front desk downstairs."
    words = _words([opener] + EXCHANGE[1:] + [SENTENCE])
    case = _case(words, 99.0, words[-1].t + 5, 100.0, words[-12].t, "you need to call the office",
                 "gift from my girlfriend for my birthday", flavour="visible_foolery")
    v = payoff_editor.viability(case, "vid:99", words, CFG)
    assert not v["ok"] and v["reason"].startswith("no hook in the first 3 s")
    # positive control: a bare "All right." before the question still leaves a hook inside 3 s
    words = _words(["all right."] + EXCHANGE + [SENTENCE])
    case = _case(words, 99.0, words[-1].t + 5, 100.0, words[-12].t, "all right",
                 "gift from my girlfriend for my birthday", flavour="visible_foolery")
    v = payoff_editor.viability(case, "vid:99", words, CFG)
    assert v["ok"], v["reason"]
    assert v["hook"].startswith("why didn't you report")


def _pipe(tmp_path):
    from boydclips import pipeline
    from boydclips.config import load_config
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.work = tmp_path
    pipe._analyzer = Mock()
    (tmp_path / "vid").mkdir()
    return pipe


def test_the_pick_stamps_viability_and_drops_a_hearing_that_cannot_make_a_short(tmp_path, monkeypatch):
    words = _words(EXCHANGE + [SENTENCE])
    banger = {"video_id": "vid", "start_s": 100.0, "end_s": words[-12].t, "score": 8,
              "flavour": "caught_lie", "why": "x", "exchange": [],
              "start_quote": "why didn't you report to probation",
              "end_quote": "gift from my girlfriend for my birthday"}
    monkeypatch.setattr(bf, "find", lambda *a, **k: {"version": bf.VERSION, "bangers": [banger],
                                                     "ungrounded": [], "errors": []})
    safe = {"safety_pass": True, "safety_rule_violations": []}
    whole = {"start_s": 99.0, "end_s": words[-1].t + 5, "audio_quality": 5, "safety": safe}
    tail = {"start_s": words[-40].t, "end_s": words[-1].t + 5, "audio_quality": 5, "safety": dict(safe)}
    out = _pipe(tmp_path)._apply_bangers(SimpleNamespace(video_id="vid"), Transcript("vid", words),
                                         [whole, tail])
    by = {c["start_s"]: c for c in out}
    assert by[99.0]["eligible"] and by[99.0]["short_viability"]["ok"]
    assert not by[tail["start_s"]]["eligible"]
    assert by[tail["start_s"]]["ineligible_reason"].startswith("no Short: the banger starts before")
