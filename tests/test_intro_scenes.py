"""The composed case-file intro (2026-10-03): tools/intro_scenes.py rules, the planner's check_scenes on top of them,
and the planner schema / assembly. Synthetic data only.

Nathan 2026-10-03: "is that still a template?? id want it to make it".
"""
import copy
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import house_plan as hp  # noqa: E402
import intro_scenes as isc  # noqa: E402
from test_house_plan import base_plan  # noqa: E402

VO = ("A man stands before Judge Boyd, charged with driving while intoxicated again. The state offers five years of "
      "probation and a two thousand dollar fine. But he could face up to ten years in prison.")


def composed(**kw):
    sc = [{"kind": "replay", "at": "", "a": 150.0, "b": 154.0, "tile": "defendant"},
          {"kind": "live", "at": "man"}, {"kind": "freeze", "at": "stands"},
          {"kind": "desk", "at": "state"}, {"kind": "card", "at": "prison"}]
    sc = kw.pop("scenes", sc)
    plan = base_plan()
    plan["intro"]["vo_script"] = VO
    plan["intro"]["scenes"] = sc
    plan["intro"].update(kw)
    return plan


def blockers(plan):
    n = hp.Notes()
    hp.check_scenes(plan["intro"], plan, n)
    return n.blockers


def test_a_plan_without_scenes_plays_the_classic_order():
    sc = isc.scenes_of({"beats": {"freeze": "man", "desk": "state", "paper": "fine", "card": "prison"}})
    assert [x["kind"] for x in sc] == ["live", "freeze", "desk", "paper", "card"] and sc[0]["at"] == ""
    assert isc.problems(sc) == []


def test_a_composed_intro_that_opens_on_a_replay_passes():
    assert blockers(composed()) == []


def test_playability_rules():
    def kinds_fail(scenes, needle):
        assert any(needle in b for b in isc.problems(scenes)), (scenes, isc.problems(scenes))
    kinds_fail([{"kind": "freeze", "at": ""}], "right after live")
    kinds_fail([{"kind": "live", "at": ""}, {"kind": "paper", "at": "x"}], "right after desk")
    kinds_fail([{"kind": "live", "at": ""}, {"kind": "card", "at": "x"}, {"kind": "desk", "at": "y"}], "last scene")
    kinds_fail([{"kind": "live", "at": "x"}], "must be empty")
    kinds_fail([{"kind": "live", "at": ""}, {"kind": "desk", "at": ""}], "needs the narration word")
    kinds_fail([{"kind": "live", "at": ""}, {"kind": "desk", "at": "a"}, {"kind": "desk", "at": "b"}], "at most once")
    kinds_fail([{"kind": "live", "at": ""}, {"kind": "montage", "at": "a"}], "unknown")
    rp = {"kind": "replay", "a": 10.0, "b": 12.0, "tile": "defendant"}
    kinds_fail([{"kind": "live", "at": ""}] + [dict(rp, at=w) for w in "abc"], "more than 2 replays")
    kinds_fail([dict(rp, at="", b=30.0)], "must be 1.5-8 s")
    kinds_fail([dict(rp, at="", tile="jury")], "defendant or boyd")


def test_a_replay_must_be_real_footage():
    p = composed()
    p["intro"]["scenes"][0].update(a=5.0, b=9.0)             # before the span (10-200)
    assert any("outside the footage" in b for b in blockers(p))
    p = composed(defendant_off=None)
    p["defendant_off"] = [[151.0, 152.0]]                    # his tile is black inside the replay
    assert any("while it is black" in b for b in blockers(p))


def test_scene_words_once_in_order():
    p = composed()
    p["intro"]["scenes"][3]["at"] = "stands"                 # used twice
    p["intro"]["scenes"][2]["at"] = "probation"               # and now out of order
    b = blockers(p)
    assert any("order" in x for x in b)
    p = composed()
    p["intro"]["scenes"][4]["at"] = "elephant"
    assert any("occurs 0 times" in x for x in blockers(p))


def test_an_intro_without_a_desk_needs_no_case_file():
    p = composed(scenes=[{"kind": "live", "at": ""}, {"kind": "freeze", "at": "man"},
                         {"kind": "card", "at": "prison"}], file_lines=[], circle="", paper_lines=[])
    n = hp.Notes()
    hp.check_intro_layout(p["intro"], n)
    assert not any("circle" in b or "z1" in b for b in n.blockers)
    p["intro"]["scenes"].insert(2, {"kind": "desk", "at": "state"})
    n = hp.Notes()
    hp.check_intro_layout(p["intro"], n)
    assert any("circle" in b for b in n.blockers)            # with a desk, the circled line is required again


def test_schema_and_assembly_carry_scenes():
    props = hp.PLAN_SCHEMA["properties"]["intro"]["properties"]
    assert "scenes" in props and "beats" not in props
    assert props["scenes"]["items"]["properties"]["kind"]["enum"] == list(isc.SCENE_KINDS)
    text = hp.PLAN_SYSTEM.format(rules=hp.spec_rules())
    assert "COMPOSED BY YOU" in text and "not the default" in text


def test_the_planner_and_the_renderer_share_one_rule_set():
    src = (TOOLS / "house_intro.py").read_text(encoding="utf-8")
    assert "from intro_scenes import problems as scene_problems, scenes_of" in src
    assert hp.scene_problems is isc.problems and hp.scenes_of is isc.scenes_of


def test_classic_plans_still_check_through_check_beats():
    p = base_plan()
    n = hp.Notes()
    hp.check_beats(copy.deepcopy(p["intro"]), n)
    assert n.blockers == []


def test_a_verified_name_needs_the_freeze_that_shows_it():
    p = composed(scenes=[{"kind": "live", "at": ""}, {"kind": "desk", "at": "state"}, {"kind": "card", "at": "prison"}],
                 name_verified=True)
    assert any("name and age" in b for b in blockers(p))
    p["intro"]["name_verified"] = False
    assert not any("name and age" in b for b in blockers(p))


def test_a_replay_shorter_than_its_narration_slot_is_blocked():
    # the opening replay runs under "A man" only if the next scene comes right away; here "live" lands late
    p = composed()
    p["intro"]["scenes"][0].update(a=150.0, b=151.6)          # 1.6 s clip
    p["intro"]["scenes"][1]["at"] = "dollar"                  # ~20 words later
    p["intro"]["scenes"][2]["at"] = "fine"
    p["intro"]["scenes"][3]["at"] = "could"
    assert any("lengthen it" in b for b in blockers(p))
