"""Audit 2026-09-29: a judged moment is not cut to a retired length band.

momentrun trimmed any moment over 90 s at the TAIL (CONTENT_SPEC Form B's old
band). spec/SPEC.md §4 has no set length - the only ceiling is YouTube's
Shorts maximum - and the tail is where the consequence lands (SPEC §2 test 4),
so a 150 s moment lost its ending.
"""
from boydclips import momentrun, payoff_editor


def _judged(start_off, end_off):
    return {
        "is_boyd": True, "safe_to_publish": True, "out_of_pocket": 90,
        "hook_quote": "Why would you bring a crowbar to a church?",
        "why": "caught lying, then taken into custody",
        "clip_start_offset_s": start_off, "clip_end_offset_s": end_off,
        "_c": {"video_id": "zHchVGBX9iA", "start_s": 1000.0},
    }


def test_a_150_s_moment_keeps_its_ending():
    case = momentrun.moment_to_case(_judged(0, 150))
    assert case["end_s"] == 1150.0                      # old code: 1090.0 (payoff cut)
    assert case["short_segments"][0]["end_s"] == 1150.0


def test_the_only_ceiling_is_the_shorts_maximum():
    assert momentrun.MAX_CLIP_S == payoff_editor.MAX_S == 180.0
    # control: past YouTube's ceiling it is still trimmed, head kept
    case = momentrun.moment_to_case(_judged(10, 400))
    assert case["start_s"] == 1010.0
    assert case["end_s"] - case["start_s"] == 180.0
