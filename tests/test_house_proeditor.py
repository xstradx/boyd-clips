"""The pro-editor changes (2026-10-03): push-ins as a list, the planner prompt without its anchors, the watch-back
(tools/house_watch.py) and the revision it feeds (house_plan.py --revise). Synthetic data only, no brain, no render.

Nathan 2026-10-03: "why not just be the pro editer that edits bassed off knowing this like the back of their hand".
"""
import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import house_plan as hp  # noqa: E402
import house_watch as hw  # noqa: E402
from test_house_plan import base_plan  # noqa: E402


# ------------------------------------------------------------------ the planner prompt: no anchors left
def test_planner_prompt_is_a_toolbox_not_a_template():
    text = hp.PLAN_SYSTEM.format(rules=hp.spec_rules())
    assert "fixed format" not in text                           # the old "THE VIDEO (fixed format...)" framing
    assert "Example (the nurse case)" not in text               # a verbatim script the planner copied the shape of
    assert "one slow push-in" not in text and "pushes" in text
    assert "toolbox, not a checklist" in text and "END where the story ends" in text


def test_plan_schema_takes_a_list_of_pushes():
    assert hp.PLAN_SCHEMA["properties"]["pushes"]["type"] == "array"
    assert "pushes" in hp.PLAN_SCHEMA["required"] and "push" not in hp.PLAN_SCHEMA["properties"]


# ------------------------------------------------------------------ pushes
def test_pushes_are_clipped_to_the_edit_and_overlaps_dropped():
    plan = base_plan(pushes=[[100.0, 110.0, "admission"], [105.0, 120.0, "overlaps"], [170.0, 200.0, "climax"],
                             [190.0, 199.0, "after the edit"]])
    n = hp.Notes()
    hp.fix_ranges(plan, n)
    assert plan["pushes"] == [[100.0, 110.0, "admission"], [170.0, 180.0, "climax"]]
    assert any("overlaps" in d for d in n.dropped) and any("outside the edit" in d for d in n.dropped)


def test_a_one_push_plan_from_before_is_still_read():
    plan = base_plan(push=[150.0, 160.0], push_why="climax")
    hp.fix_ranges(plan, hp.Notes())
    assert "push" not in plan and plan["pushes"] == [[150.0, 160.0, "climax"]]


# ------------------------------------------------------------------ the revision's input
def test_watch_notes_text_carries_times_and_the_verdict():
    w = {"verdict": "revise", "viewer_summary": "drags early", "opening": {"works": True, "note": "hooks"},
         "ending": {"works": False, "note": "trails"},
         "notes": [{"final_s": 37.2, "src_a": 3600, "src_b": 3838, "kind": "drag", "severity": "high",
                    "problem": "same plea five times", "fix": "cut to 3765"},
                   {"final_s": 12.0, "src_a": -1, "src_b": -1, "kind": "opening", "severity": "low",
                    "problem": "x", "fix": "y"}]}
    t = hp.watch_notes_text(w)
    assert "verdict: revise" in t and "ending: does NOT work - trails" in t
    assert "video 37.2s, source 3600.0-3838.0: same plea five times -> fix: cut to 3765" in t
    assert "no source time" in t


def test_render_stamp_matches_the_renderers_plan_stamp(tmp_path):
    plan, words = tmp_path / "EDIT_PLAN.json", tmp_path / "words_large.json"
    plan.write_text("{}", encoding="utf-8")
    words.write_text("[]", encoding="utf-8")
    import hashlib
    h = hashlib.sha256(plan.read_bytes())
    h.update(words.read_bytes())                                # house_longform.plan_stamp(): plan + words
    assert hp.render_stamp(plan, words) == h.hexdigest() == hw.render_stamp(plan, words)


def test_revise_refuses_without_the_answer_the_plan_was_rendered_from(tmp_path):
    house = tmp_path / "2025-06-03_Of3WRJrWw0U_6925_house"
    house.mkdir()
    for f in ("words_large.json", "track.npz"):
        (house / f).write_bytes(b"[]")
    plan = {"x": 1}
    plan["plan_check"] = {"planner_sha256": hp.plan_fingerprint(plan)}
    (house / "EDIT_PLAN.json").write_text(json.dumps(plan), encoding="utf-8")
    (house / "WATCH.json").write_text(json.dumps({"verdict": "revise", "notes": []}), encoding="utf-8")
    with pytest.raises(SystemExit, match="brain_final.json does not belong"):
        hp.main([str(house), "--revise", str(house / "WATCH.json")])
    # the answer exists but the watch is of another version of the plan
    (house / "_plan_check" / "brain_final.json").write_text(json.dumps(
        {"planner_sha256": plan["plan_check"]["planner_sha256"], "answer": {}}), encoding="utf-8")
    (house / "WATCH.json").write_text(json.dumps({"verdict": "revise", "notes": [],
                                                  "timeline": {"plan_sha256": "stale"}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="another version"):
        hp.main([str(house), "--revise", str(house / "WATCH.json")])


# ------------------------------------------------------------------ the watch-back
def _timeline():
    # cold 0-5, sting 5-8, intro 8-30, body 30-130 (100 s), outro 130-136; source 1000.. with a trim at body 50 s
    body_src = [[i / 2, 1000 + i / 2 + (20 if i / 2 >= 50 else 0)] for i in range(200)]
    return hw.Timeline({"total_s": 136.0, "plan_sha256": "x",
                        "parts": {"cold_open": [0, 5], "sting": [5, 8], "intro": [8, 30], "body": [30, 130],
                                  "outro": [130, 136]},
                        "body_src": body_src,
                        "shots": [[30, 40, "defendant"], [40, 100, "boyd"], [100, 130, "both"]]})


def test_timeline_maps_video_time_and_source_both_ways():
    tl = _timeline()
    assert tl.part(2) == "cold_open" and tl.part(20) == "intro" and tl.part(60) == "body" and tl.part(133) == "outro"
    assert tl.src_of(20) is None and tl.src_of(30) == 1000 and tl.src_of(79.9) == pytest.approx(1049.5)
    assert tl.src_of(80.0) == pytest.approx(1070.0)                     # after the trim
    assert tl.final_of(1010) == pytest.approx(40.0)
    assert tl.final_of(1055) == pytest.approx(80.0)                     # a trimmed second -> the next one shown
    assert tl.final_of(500) is None and tl.shot_at(50) == "boyd"


def test_samples_cover_the_video_and_settle_after_shot_changes():
    tl = _timeline()
    ts = hw.sample_times(tl, [(70.0, "banner: X")])
    assert ts[0] < 1 and ts[-1] > 130 and all(b - a >= hw.MIN_GAP_S - 1e-9 for a, b in zip(ts, ts[1:]))
    assert 100 + hw.SETTLE_S in ts                                      # the shot once it has settled
    assert not any(100 <= t < 100 + hw.SETTLE_S for t in ts)            # never mid-slide (uniform ones moved too)
    assert any(abs(t - 71.0) < 0.01 for t in ts)                        # the graphic once it is up


def test_quiet_stretches_are_measured_not_guessed():
    tl = _timeline()
    q = hw.quiet_stretches(tl, [(70.0, "banner: X")])
    assert q == [(40, 70.0), (70.0, 100), (100, 130)]                   # 60 s of Boyd split by the banner
    assert hw.quiet_stretches(tl, []) == [(40, 100), (100, 130)]
    assert hw.quiet_stretches(tl, [(70.0, "a"), (90.0, "b")]) == [(40, 70.0), (100, 130)]   # under 25 s: not listed


def test_parse_ass_reads_dialogue_without_tags(tmp_path):
    p = tmp_path / "body.ass"
    p.write_text("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                 "Dialogue: 0,0:00:01.50,0:00:03.00,Default,,0,0,0,,{\\an2}Did you drink,\\Nbefore court?\n"
                 "Dialogue: 0,0:01:00.00,0:01:02.00,Default,,0,0,0,,Yes.\n", encoding="utf-8")
    assert hw.parse_ass(p) == [(1.5, 3.0, "Did you drink, before court?"), (60.0, 62.0, "Yes.")]


def test_the_watch_input_lists_intro_sources_so_true_facts_are_not_called_unsupported():
    tl = _timeline()
    plan = base_plan(story=[[1000, 1010, "hook", "x"]], cold_open=[1100, 1104])
    plan["intro"]["sources"] = {"three years in jail": "476.8-489.9", "date": "stream date"}
    text = hw.watch_input(plan, tl, [(1.0, 2.0, "hello")], [], [Path("sheet_01.jpg")], [0.5, 5.5])
    assert "three years in jail  <- transcript 476.8-489.9" in text and "stream date" not in text
    assert "0:31.0  hello" in text                                      # captions on the video clock


def test_verdict_is_held_to_its_notes(tmp_path, monkeypatch):
    """A 'revise' with only low notes ships; a 'ship' with a high note is revised (main's rule)."""
    def run(reply):
        house = tmp_path / "h"
        (house / "_watch").mkdir(parents=True, exist_ok=True)
        video = tmp_path / "v.mp4"
        video.write_bytes(b"x")
        (tmp_path / "EDIT_PLAN.json").write_text(json.dumps(base_plan()), encoding="utf-8")
        (tmp_path / "body.ass").write_text("", encoding="utf-8")
        tl = _timeline()
        tl.rec["plan_sha256"] = hw.render_stamp(tmp_path / "EDIT_PLAN.json", tmp_path / "words_large.json")
        monkeypatch.setattr(hw, "ensure_timeline", lambda v, w: tl)
        monkeypatch.setattr(hw, "media_duration", lambda p: 136.0)
        monkeypatch.setattr(hw, "build_sheets", lambda *a: [])

        class B:
            supports_images = True

            def complete(self, *a, **k):
                return reply
        import boydclips.llm as llm
        monkeypatch.setattr(llm, "build_backend", lambda cfg, log=None: B())
        rc = hw.main([str(house), "--video", str(video)])
        return rc, json.loads((house / "_watch" / "WATCH.json").read_text(encoding="utf-8"))

    low = {"final_s": 1, "src_a": -1, "src_b": -1, "kind": "other", "severity": "low", "problem": "p", "fix": "f"}
    base = {"viewer_summary": "s", "opening": {"works": True, "note": ""}, "ending": {"works": True, "note": ""}}
    rc, res = run(dict(base, verdict="revise", notes=[low]))
    assert rc == hw.RC_SHIP and res["verdict"] == "ship"
    rc, res = run(dict(base, verdict="ship", notes=[dict(low, severity="high")]))
    assert rc == hw.RC_REVISE and res["verdict"] == "revise"
