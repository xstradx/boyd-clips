"""Body moves added 2026-10-03 (the liked B sample): punch-ins, replays, the slam style of a stakes banner - the
planner's checks and the watch-back's timeline. Synthetic data only."""
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import house_plan as hp  # noqa: E402
import house_watch as hw  # noqa: E402
from test_house_plan import base_plan  # noqa: E402


def test_punches_are_clipped_capped_and_never_on_a_push():
    plan = base_plan(pushes=[[100.0, 110.0, "build"]],
                     punches=[[105.0, 107.0, "on the push"], [120.0, 140.0, "too long"], [150.0, 151.0, "a"],
                              [152.0, 153.0, "b"], [154.0, 155.0, "c"], [156.0, 157.0, "d"], [190.0, 191.0, "out"]])
    n = hp.Notes()
    hp.fix_ranges(plan, n)
    assert [p[:2] for p in plan["punches"]] == [[120.0, 126.0], [150.0, 151.0], [152.0, 153.0], [154.0, 155.0]]
    assert any("overlaps a push-in" in d for d in n.dropped)
    assert any("more than 4" in d for d in n.dropped) and any("outside the edit" in d for d in n.dropped)


def test_replays_must_be_whole_moments_that_stay_in_the_video():
    plan = base_plan(cuts=[[60.0, 70.0, "paperwork"]],
                     replays=[[20.0, 25.0, "good"], [28.0, 33.0, "too close"], [58.0, 64.0, "cut"],
                              [100.0, 101.0, "too short"], [5.0, 9.0, "outside"], [150.0, 154.0, "good 2"],
                              [170.0, 175.0, "a third"]])
    n = hp.Notes()
    hp.fix_ranges(plan, n)
    assert [r[:2] for r in plan["replays"]] == [[20.0, 25.0], [150.0, 154.0]]
    for why in ("within 10 s", "cut out", "must be 2-8 s", "outside the edit", "more than 2"):
        assert any(why in d for d in n.dropped), why


def test_a_slam_banner_is_short_and_typed_ones_unchanged():
    plan = base_plan(overlays=[{"kind": "banner", "at": 155.0, "dur": 3.0, "payload": ["UP TO TEN YEARS PRISON", "slam"],
                                "said_at": 154.0},
                               {"kind": "banner", "at": 160.0, "dur": 3.0, "payload": ["TEN YEARS", "slam"],
                                "said_at": 159.0}])
    n = hp.Notes()
    hp.fix_overlay_text(plan, n)
    assert [o["payload"][0] for o in plan["overlays"]] == ["TEN YEARS"]
    assert any("too long to slam" in d for d in n.dropped)


def test_schema_and_assembly_carry_the_moves():
    props = hp.PLAN_SCHEMA["properties"]
    assert {"punches", "replays"} <= set(hp.PLAN_SCHEMA["required"])
    assert props["banners"]["items"]["properties"]["style"]["enum"] == ["typed", "slam"]
    text = hp.PLAN_SYSTEM.format(rules=hp.spec_rules())
    assert "A push builds; a punch hits." in text and "tagged REPLAY" in text


def _timeline_with_a_replay():
    # body 30-136: the original 100 s body, plus a 6 s replay inserted at video 80 (rewind 1 s + 5 s moment)
    body_src = [[i / 2 + (6 if i / 2 >= 50 else 0), 1000 + i / 2] for i in range(200)]
    return hw.Timeline({"total_s": 142.0, "plan_sha256": "x",
                        "parts": {"cold_open": [0, 5], "sting": [5, 8], "intro": [8, 30], "body": [30, 136],
                                  "outro": [136, 142]},
                        "body_src": body_src, "inserts": [[80.0, 86.0, 1045.0, 1050.0, "replay"]],
                        "shots": [[30, 80, "boyd"], [86, 136, "defendant"]]})


def test_the_timeline_knows_a_replay_and_maps_around_it():
    tl = _timeline_with_a_replay()
    assert tl.shot_at(81.0) == "replay" and tl.part(83.0) == "body"
    assert tl.src_of(80.5) == pytest.approx(1050.0)                      # the rewind shows the moment's end
    assert tl.src_of(85.0) == pytest.approx(1049.0)                      # the moment again
    assert tl.src_of(90.0) == pytest.approx(1054.0)                      # after the replay: the hearing again
    assert tl.final_of(1054.0) == pytest.approx(90.0)                    # first showing, shifted past the insert
    g = hw.overlay_times(base_plan(punches=[[1010.0, 1012.0, "x"]]), tl)
    assert any("replay of src 1045-1050" in x for _, x in g) and any(x == "punch-in" for _, x in g)
