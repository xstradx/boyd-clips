"""Banger finder: quotes are proven against the captions, and the pick rule is
safety + audio + a banger inside the hearing (spec/SPEC.md §3)."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from boydclips import banger_finder as bf
from boydclips import payoff_editor
from boydclips.transcribe import Transcript, Word

TEXT = ("why did you not report to probation well my father got sick and there was a hail storm "
        "well this goes back to 2017 i don't believe the pandemic started in 2017 "
        "all right we will recall this case in two weeks")


def _tr(text=TEXT, start=100.0):
    return Transcript("vid", [Word(start + i, w) for i, w in enumerate(text.split())])


def test_ground_uses_quote_positions_not_model_times():
    raw = {"start_quote": "why did you not report", "end_quote": "pandemic started in 2017",
           "exchange": ["a", "b"], "flavour": "caught_lie", "why": "x", "score": 9}
    b = bf.ground(raw, _tr(), 0, 1000)
    assert b.start_s == 100.0
    words = TEXT.split()
    assert b.end_s == pytest.approx(100.0 + words.index("started") + 2 + 0.8)


@pytest.mark.parametrize("start, end", [
    ("why did you steal the car", "pandemic started in 2017"),      # invented
    ("pandemic started in 2017", "why did you not report"),        # out of order
    ("why", "2017"),                                                 # too short to prove
])
def test_ground_rejects_quotes_not_in_the_captions(start, end):
    raw = {"start_quote": start, "end_quote": end, "exchange": [], "flavour": "", "why": "", "score": 9}
    assert bf.ground(raw, _tr(), 0, 1000) is None


def test_find_drops_ungrounded_records_errors_and_dedupes_overlaps():
    good = {"start_quote": "why did you not report", "end_quote": "pandemic started in 2017",
            "exchange": [], "flavour": "caught_lie", "why": "x", "score": 9}
    fake = {**good, "start_quote": "you stole the judge's gavel"}
    analyzer = SimpleNamespace(find_bangers=Mock(return_value={"bangers": [good, fake]}))
    long = _tr(TEXT + " " + " ".join(["filler"] * 400))
    res = bf.find(analyzer, long, 0, 520, workers=1)
    assert len(res["bangers"]) == 1                  # same exchange seen by overlapping windows
    assert res["ungrounded"] and res["ungrounded"][0]["start_quote"] == "you stole the judge's gavel"
    boom = SimpleNamespace(find_bangers=Mock(side_effect=RuntimeError("cli down")))
    assert bf.find(boom, long, 0, 520, workers=1)["errors"]


def _pipe(tmp_path, found):
    from boydclips import pipeline
    from boydclips.config import load_config
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.work = tmp_path
    pipe._analyzer = Mock()
    (tmp_path / "vid").mkdir()
    return pipe, SimpleNamespace(video_id="vid")


def _case(start, end, safe=True, audio=5, total=90.0):
    return {"start_s": start, "end_s": end, "audio_quality": audio, "total_score": total,
            "eligible": True, "ineligible_reason": "",
            "safety": {"safety_pass": safe, "safety_rule_violations": [] if safe else ["R1"]}}


@pytest.mark.parametrize("flavour", ["caught_lie", "what_they_did", "reversal"])
def test_pick_rule_is_safety_audio_and_a_banger(tmp_path, monkeypatch, flavour):
    banger = {"video_id": "vid", "start_s": 120.0, "end_s": 150.0, "score": 8, "flavour": flavour,
              "why": "x", "exchange": [], "start_quote": "why did you not report", "end_quote": "q"}
    weak = {**banger, "start_s": 320.0, "end_s": 330.0, "score": 4}
    monkeypatch.setattr(bf, "find", lambda *a, **k: {"version": bf.VERSION, "bangers": [banger, weak],
                                                     "ungrounded": [], "errors": []})
    monkeypatch.setattr(payoff_editor, "viability", lambda *a, **k: {"ok": True, "reason": ""})
    pipe, docket = _pipe(tmp_path, None)
    cases = [_case(100, 200, total=10.0),           # rubric hated it, has a banger -> picked
             _case(300, 400, total=99.0),           # rubric loved it, only a weak banger -> dropped
             _case(110, 210, safe=False),           # banger but unsafe -> stays rejected
             _case(115, 205, audio=1)]              # banger but inaudible -> dropped
    out = pipe._apply_bangers(docket, _tr(), cases)
    by_start = {c["start_s"]: c for c in out}
    assert by_start[100]["eligible"] and by_start[100]["total_score"] == 80.0
    assert by_start[100]["hook_start_s"] == 120.0 and by_start[100]["rubric_total"] == 10.0
    assert not by_start[300]["eligible"] and "no banger" in by_start[300]["ineligible_reason"]
    assert not by_start[110]["eligible"]
    assert not by_start[115]["eligible"] and "audio" in by_start[115]["ineligible_reason"]
    assert out[0]["start_s"] == 100 and out[0]["rank"] == 1
    assert (tmp_path / "vid" / "bangers.json").is_file()


def test_half_read_stream_fails_loudly(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, "find", lambda *a, **k: {"version": bf.VERSION, "bangers": [], "ungrounded": [],
                                                     "errors": [{"window": [0, 300], "error": "x"}]})
    pipe, docket = _pipe(tmp_path, None)
    with pytest.raises(RuntimeError, match="window"):
        pipe._apply_bangers(docket, _tr(), [_case(100, 200)])


def test_end_time_uses_the_caption_entry_holding_the_last_word():
    # auto-captions often hold several words per entry; the end must not overshoot
    words = [Word(0.0, "why did you"), Word(1.0, "not report"), Word(2.0, "to probation"),
             Word(3.0, "i don't believe"), Word(4.0, "that at all"), Word(5.0, "next case")]
    raw = {"start_quote": "why did you not report", "end_quote": "i don't believe that",
           "exchange": [], "flavour": "caught_lie", "why": "x", "score": 8}
    b = bf.ground(raw, Transcript("v", words), 0, 10)
    assert b.start_s == 0.0 and b.end_s == pytest.approx(4.0 + 0.8)


def test_jury_segments_are_not_read_and_never_picked(tmp_path, monkeypatch):
    seen = {}
    banger = {"video_id": "vid", "start_s": 120.0, "end_s": 150.0, "score": 9, "flavour": "argues_back",
              "why": "x", "exchange": [], "start_quote": "q", "end_quote": "q"}

    def fake_find(*a, **k):
        seen["only"] = k.get("only")
        return {"version": bf.VERSION, "bangers": [banger], "ungrounded": [], "errors": []}
    monkeypatch.setattr(bf, "find", fake_find)
    pipe, docket = _pipe(tmp_path, None)
    jury = {**_case(100, 200), "proceeding_type": "trial_segment"}
    plea = {**_case(400, 500), "proceeding_type": "plea"}
    out = pipe._apply_bangers(docket, _tr(), [jury, plea])
    assert seen["only"] == [(370.0, 530.0)]
    by = {c["start_s"]: c for c in out}
    assert not by[100]["eligible"] and "jury" in by[100]["ineligible_reason"]


def test_find_only_reads_the_given_spans():
    analyzer = SimpleNamespace(find_bangers=Mock(return_value={"bangers": []}))
    long = _tr(" ".join(["word"] * 2000), start=0.0)
    bf.find(analyzer, long, only=[(100.0, 200.0), (1500.0, 1600.0)], workers=1)
    texts = [c.args[0] for c in analyzer.find_bangers.call_args_list]
    assert len(texts) == 2 and all("[01:40]" in texts[0] or "[25:00]" in t for t in texts)


def test_the_finder_reads_what_they_did_and_the_turn_but_not_a_charge_read_out():
    # Nathan 2026-10-05 on Judge Fleischer's "Mom Left 7-Week-Old Baby In Car To Shoplift" / "She thought she was going
    # home": "its a whole other angle of entertainment". The v3 prompt only knew behaviour, and its test rules 1-2 and the
    # NEVER list rejected the drunk-with-infant hearing outright (1n5On7C6-UU, a live run 2026-10-05).
    p = bf.PROMPT
    for flavour in ("what_they_did", "reversal"):
        assert f"- {flavour}:" in p
    assert "what_they_did and reversal pass 1-2" in p
    assert "argues_back, caught_lie, what_they_did and reversal are the top" in p
    flat = " ".join(p.split())
    assert "unless it overturns what they expected on camera" in flat
    assert "a serious charge or sad fact that is only read out with no reaction from Boyd" in flat
    assert bf.VERSION == "banger-finder-2026-10-05-v4"
