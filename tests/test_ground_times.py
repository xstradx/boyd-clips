"""The scorer's quotes are verbatim; its timestamps are not. Ground them."""
from boydclips import analyze
from boydclips.transcribe import Word


def _words():
    text = ("court is calling the case. the only reason you're before me is because you had a vape pen "
            "so you got arrested and that's how you ended up before me. don't put jesus on me. here's the thing.")
    return [Word(t=round(6900 + i * 0.5, 3), w=w) for i, w in enumerate(text.split())]


def test_quote_time_is_found_inside_the_span():
    ws = _words()
    t = analyze.find_quote_time(ws, "The only reason you're before me is because you had a vape pen", 6800, 7600)
    assert t == 6900 + 5 * 0.5
    assert analyze.find_quote_time(ws, "words that never occur anywhere at all", 6800, 7600) is None


def test_ground_case_times_moves_late_timestamps_to_their_quotes():
    ws = _words()
    case = {"start_s": 6650.0, "end_s": 7529.0,
            "hook_quote": "The only reason you're before me is because you had a vape pen, so you got arrested",
            "hook_start_s": 7566.0,
            "editorial": {"money_moment_s": 7561.0,
                          "money_moment": "Boyd cuts through: \"Don't put Jesus on me. Here's the thing\" and more"},
            "short_segments": [{"beat": "hook", "start_s": 7566.0, "end_s": 7582.0,
                                "quote": "the only reason you're before me is because you had a vape pen"}]}
    notes = analyze.ground_case_times(case, ws)
    assert case["hook_start_s"] == 6902.5
    assert case["editorial"]["money_moment_s"] == 6900 + 30 * 0.5   # "don't" is token 30
    seg = case["short_segments"][0]
    assert seg["start_s"] == 6902.5 and abs((seg["end_s"] - seg["start_s"]) - 16.0) < 1e-6
    assert len(notes) == 3


def test_ground_case_times_leaves_close_timestamps_alone():
    ws = _words()
    case = {"start_s": 6650.0, "end_s": 7529.0, "hook_quote": "don't put jesus on me", "hook_start_s": 6911.0}
    assert analyze.ground_case_times(case, ws) == []
    assert case["hook_start_s"] == 6911.0


# ---------------------------------------------------------------------------
# 2026-09-28 audit: an unverified model time was kept silently. A paraphrased
# money moment stayed at 1600 s, outside a 990-1100 s case.


def _marketplace_words():
    return [Word(1000 + i, w) for i, w in enumerate(
        "why did you sell the rental on facebook marketplace i was hired for a job".split())]


def test_paraphrased_money_moment_outside_the_case_is_cleared_and_flagged(caplog):
    import logging
    case = {"start_s": 990, "end_s": 1100, "hook_quote": "Why did you sell it on Marketplace?",
            "hook_start_s": 1590.0, "editorial": {"money_moment": "he says he was hired",
                                                  "money_moment_s": 1600.0}}
    with caplog.at_level(logging.WARNING, logger="boydclips"):
        analyze.ground_case_times(case, _marketplace_words())
    assert case["editorial"]["money_moment_s"] is None
    # The hook's opening words ("why did you sell") are there, so it grounds.
    assert case["hook_start_s"] == 1000
    warnings = case["grounding_warnings"]
    assert any("money_moment quote not found" in w for w in warnings)
    assert any("money_moment_s 1600.0 is outside" in w for w in warnings)
    assert not any("hook" in w for w in warnings)
    assert sum("grounding:" in r.message for r in caplog.records) == len(warnings) == 2


def test_unverified_hook_outside_the_case_is_clamped():
    case = {"start_s": 990, "end_s": 1100, "hook_quote": "a line nobody ever said out loud",
            "hook_start_s": 1590.0}
    analyze.ground_case_times(case, _marketplace_words())
    assert case["hook_start_s"] == 1100              # clamped to the nearest case edge
    assert any("hook_quote not found" in w for w in case["grounding_warnings"])
    assert any("clamped to 1100.0" in w for w in case["grounding_warnings"])


def test_unverified_time_inside_the_case_is_kept_but_flagged():
    case = {"start_s": 990, "end_s": 1100, "hook_quote": "a line nobody ever said out loud",
            "hook_start_s": 1050.0,
            "editorial": {"money_moment": "a paraphrase", "money_moment_s": 1060.0}}
    analyze.ground_case_times(case, _marketplace_words())
    assert case["hook_start_s"] == 1050.0 and case["editorial"]["money_moment_s"] == 1060.0
    assert len(case["grounding_warnings"]) == 2


def test_verified_times_carry_no_warning():
    """Negative control: quotes found inside the case -> moved, no warnings."""
    case = {"start_s": 990, "end_s": 1100, "hook_quote": "why did you sell the rental",
            "hook_start_s": 1590.0,
            "editorial": {"money_moment": 'he says "i was hired for a job"', "money_moment_s": 1600.0}}
    notes = analyze.ground_case_times(case, _marketplace_words())
    assert case["hook_start_s"] == 1000 and case["editorial"]["money_moment_s"] == 1009
    assert case["grounding_warnings"] == [] and len(notes) == 2


def test_short_segment_outside_the_case_is_dropped_inside_is_kept():
    case = {"start_s": 990, "end_s": 1100,
            "short_segments": [
                {"beat": "hook", "quote": "why did you sell the rental", "start_s": 1590.0, "end_s": 1600.0},
                {"beat": "turn", "quote": "something paraphrased entirely", "start_s": 1650.0, "end_s": 1660.0},
                {"beat": "button", "quote": "also paraphrased here", "start_s": 1080.0, "end_s": 1090.0},
            ]}
    analyze.ground_case_times(case, _marketplace_words())
    assert [s["beat"] for s in case["short_segments"]] == ["hook", "button"]
    assert case["short_segments"][0]["start_s"] == 1000
    assert any("short_segments.turn" in w and "dropped" in w for w in case["grounding_warnings"])
    assert any("short_segments.button" in w and "unverified" in w for w in case["grounding_warnings"])


def test_quote_found_in_the_padding_is_still_held_to_the_case():
    """Found 60 s after the case end (inside the 90 s search pad): the quote is
    real but it is not in this case, so the hook is clamped and flagged."""
    words = [Word(1160 + i, w) for i, w in enumerate("you sold it on marketplace".split())]
    case = {"start_s": 990, "end_s": 1100, "hook_quote": "you sold it on marketplace",
            "hook_start_s": 1050.0}
    analyze.ground_case_times(case, words)
    assert case["hook_start_s"] == 1100
    assert any("outside the case" in w for w in case["grounding_warnings"])
