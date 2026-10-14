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


# ------------------------------------------------------------------ broll (Nathan 2026-10-12): licensed, labelled stock

def broll_lib(tmp_path):
    """A synthetic B-roll catalog with real files (the test never touches D: or config/broll_library.json)."""
    (tmp_path / "seat.jpg").write_bytes(b"jpg")
    (tmp_path / "night.mp4").write_bytes(b"mp4")
    lic = {"source_url": "https://example.test/a", "creator": "Someone", "license": "Pexels License",
           "license_url": "https://www.pexels.com/license/"}
    return {"seat": dict(lic, id="seat", kind="photo", file=str(tmp_path / "seat.jpg"), description="an empty seat"),
            "night": dict(lic, id="night", kind="video", file=str(tmp_path / "night.mp4"), usable=[0.0, 10.0],
                          default_in=2.0, description="a lone car at night")}


def broll_scenes(**night):
    return [{"kind": "live", "at": ""}, {"kind": "freeze", "at": "man"},
            {"kind": "broll", "at": "charged", "asset": "seat"},
            dict({"kind": "broll", "at": "state", "asset": "night", "src": [0.0, 7.5]}, **night),
            {"kind": "card", "at": "prison"}]


def test_broll_scenes_play_with_a_licensed_asset(tmp_path):
    lib = broll_lib(tmp_path)
    assert isc.problems(broll_scenes(), library=lib) == []
    assert "broll" in isc.SCENE_KINDS and isc.BROLL_LABEL == "ILLUSTRATIVE IMAGERY"


def test_broll_rules(tmp_path):
    lib = broll_lib(tmp_path)

    def fails(scenes, needle, library=lib):
        got = isc.problems(scenes, library=library)
        assert any(needle in b for b in got), (needle, got)

    sc = broll_scenes()
    fails([dict(sc[2], at="")] + sc[:2] + sc[3:], "cannot be the first scene")
    fails(sc[:2] + [dict(sc[2], at=w) for w in ("a", "b", "c", "d")] + sc[4:], "more than 3 broll")
    fails(sc[:2] + [dict(sc[2], asset="beach")] + sc[3:], "not in config/broll_library.json")
    no_lic = {k: dict(v) for k, v in lib.items()}
    no_lic["seat"]["license_url"] = ""
    fails(sc, "has no license_url", no_lic)
    gone = {k: dict(v) for k, v in lib.items()}
    gone["seat"]["file"] = str(tmp_path / "missing.jpg")
    fails(sc, "is missing", gone)
    fails(broll_scenes(src=[8.0, 12.0]), "outside the asset's usable range")
    fails(broll_scenes(src=[5.0, 5.0]), "must start before it ends")
    fails(sc[:2] + [dict(sc[2], src=[0.0, 2.0])] + sc[3:], "is a photo")
    fails(broll_scenes(label=False), "label is always drawn")     # the label cannot be turned off
    fails(sc, "cannot be read", "the B-roll library x cannot be read (OSError: gone)")
    # the existing rules still hold around broll scenes
    fails([sc[0], sc[2], sc[1]] + sc[3:], "freeze must come right after live")
    fails(sc[:2] + [{"kind": "desk", "at": "x"}, sc[2], {"kind": "paper", "at": "y"}, sc[4]], "paper must come right after desk")
    fails(sc[:2] + [sc[4], sc[2]], "card must be the last scene")


def test_a_video_broll_clip_comes_from_src_or_the_default_in_point(tmp_path):
    lib = broll_lib(tmp_path)
    assert isc.broll_clip({"src": [1.0, 4.0]}, lib["night"], 9.0) == (1.0, 4.0)
    assert isc.broll_clip({}, lib["night"], 5.0) == (2.0, 7.0)            # default_in 2.0 for its slot
    assert isc.broll_clip({}, lib["night"], 30.0) == (2.0, 10.0)          # never past the usable range


def test_the_planner_checks_broll_scenes_and_their_slot(tmp_path, monkeypatch):
    lib = broll_lib(tmp_path)
    monkeypatch.setattr(isc, "broll_library", lambda path=None: lib)
    monkeypatch.setattr(hp, "broll_library", lambda path=None: lib)
    assert blockers(composed(scenes=broll_scenes())) == []
    # "state" -> "prison" is ~21 words (~7 s) of narration: 4 s of video is far too short
    assert any("give it a longer src" in b for b in blockers(composed(scenes=broll_scenes(src=[0.0, 4.0]))))
    assert any("not in config/broll_library.json" in b
               for b in blockers(composed(scenes=broll_scenes(asset="beach"))))
    p = composed(scenes=broll_scenes())
    p["intro"]["scenes"][2]["at"] = "elephant"                              # a broll word must be in the narration
    assert any("occurs 0 times" in b for b in blockers(p))


def test_the_planner_is_told_about_broll_and_the_library():
    props = hp.PLAN_SCHEMA["properties"]["intro"]["properties"]["scenes"]["items"]["properties"]
    assert "asset" in props and props["src"]["type"] == "array"
    text = hp.PLAN_SYSTEM.format(rules=hp.spec_rules())
    assert "B-ROLL LIBRARY" in text and "ILLUSTRATIVE IMAGERY" in text and "never a fixed second" in text
    for aid in isc.broll_library():                                         # the catalog itself reaches the prompt
        assert aid in text


def test_the_renderer_draws_every_scene_by_index_for_its_dissolves():
    src = (TOOLS / "house_intro.py").read_text(encoding="utf-8")
    assert "draw_piece(SCENES[i_ - 1][\"kind\"]" not in src             # the desk dissolve drew broll as the card
    assert "prev_ = draw_scene(i_ - 1, t, live_)" in src
    assert 'if x_["kind"] in ("replay", "broll"):' in src                  # the soft whoosh into each broll
