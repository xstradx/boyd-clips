"""package_case: three different pictures with reacting faces, and no padded clash.

Nathan 2026-10-05, after the first unattended run on two new hearings ("1 2 and 3 pls"): the pizza case file said
"there is no heated argument in this hearing" and still made B (two calm faces, "SHE ASKS WHY / HE HAS NO ANSWER");
the wrong-way case's A and C were the same man at the same size with different words; every face was calm, and a flat
face won 0 of 6 in his frame test. Each hold below has a negative control that must pass.

2026-10-12 (Nathan's creative-restrictions audit): a repeated picture, an all-calm slot, a picture or expression word
outside the writer's lists, a slot with no faces and a title that opens with Judge Boyd are ADVICE - recorded under the
"advisory" key of stranger_check, never in "failed", never raising. Still hard: a B the writer declared has no clash
(nothing true to show), a face's burst sheet that does not exist, quotes nobody said, length limits.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import package_case as pc


def face(expression="wide-eyed", who="defendant"):
    return {"who": who, "t": 12.0, "expression": expression,
            "burst": str(ROOT / "tests/fixtures/face_gate/profile_face_crisp.jpg"), "why": "local image fixture"}


def concepts():
    c = {"defendant": "the man in blue", "why_click": dict.fromkeys("ABC", "reason")}
    for k, pic in zip("ABC", ("defendant close", "both faces", "boyd close")):
        c[k] = {"title": f"He Told the Judge It Wasn't His Car {k}", "angle": f"bet {k}", "composition": f"layout {k}",
                "words": "IT WASN'T MINE", "highlight": "MINE", "viewer_promise": f"promise {k}",
                "support": [{"t": 12.0, "detail": "he denies it", "kind": "spoken", "source": "transcript 12 s"}],
                "left_label": "SHE SHOWS THE VIDEO", "right_label": "HE STILL DENIES IT",
                "picture": pic, "faces": [face()]}
    c["A"].update({"bet": pc.BOYD_QUESTION, "speaker": "boyd", "quote": True, "words": "WHOSE CAR WAS IT?", "highlight": "WAS IT?",
                   "support": [{"t": 12.0, "detail": "Boyd asks whose car it was", "kind": "spoken", "source": "transcript 12 s"}]})
    c["B"]["clash_seen"] = "he talks over her at 12 s"
    c["B"]["faces"] = [face("angry"), face("skeptical", "boyd")]
    c["producer_selection"] = {"slot": "A", "reason": "r", "strongest_alternative": "C", "why_not_alternative": "w",
                               "distinctness": dict.fromkeys("ABC", "d")}
    return c


def critic(prompt, opts):
    return {k: {"score": 8, "about": "a man denying his car", "reason": "clear"} for k in opts}


def check(tmp_path, c):
    return pc.stranger_check(tmp_path, c, critics=[("stub", critic)])


def test_a_plan_with_a_clash_three_pictures_and_reacting_faces_passes(tmp_path):
    assert pc.validate_new_concepts(concepts()) == {}
    res = check(tmp_path, concepts())
    assert res["failed"] == [] and res["no_clash"] == [] and res["all_calm"] == [] and res["same_picture"] == {}
    assert res["advisory"] == {"judge_first": [], "all_calm": [], "same_picture": {}}


@pytest.mark.parametrize("value", ["NONE", "none - no raised voices, just tension"])
def test_b_is_held_when_the_writer_declares_the_hearing_has_no_real_clash(tmp_path, value):
    c = concepts(); c["B"]["clash_seen"] = value
    res = check(tmp_path, c)
    assert res["no_clash"] == ["B"] and res["failed"] == ["B"]


@pytest.mark.parametrize("value", ["", "   ", None, "__missing__"])
def test_a_b_with_no_declared_clash_is_a_normal_concept(tmp_path, value):
    """2026-10-12: clash_seen is no longer required. Only an explicit NONE holds B; a blank or missing one does not."""
    c = concepts()
    if value == "__missing__":
        del c["B"]["clash_seen"]
    else:
        c["B"]["clash_seen"] = value
    assert pc.validate_new_concepts(c) == {}
    res = check(tmp_path, c)
    assert res["no_clash"] == [] and res["failed"] == []
    assert pc.producer_choice({**c, "producer_selection": {**c["producer_selection"], "slot": "B"}}) == "B"


def test_a_held_b_is_never_rewritten_into_an_invented_clash(tmp_path, monkeypatch):
    review = tmp_path / "2024-01-05_x_6000_short_only"; review.mkdir()
    out = pc._package_dir(review); out.mkdir()
    c = concepts(); c["B"]["clash_seen"] = "NONE"
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    monkeypatch.setattr(pc, "_transcript_of", lambda r: None)
    asked = []
    monkeypatch.setattr(pc, "_rewrite", lambda r, failed, res: asked.append(failed))
    res = pc.vet(review, critics=[("stub", critic)], rounds=2)
    assert asked == [] and res["failed"] == ["B"]


def test_the_producer_cannot_recommend_a_held_b():
    c = concepts(); c["B"]["clash_seen"] = "NONE"; c["producer_selection"]["slot"] = "B"
    with pytest.raises(ValueError, match="held"):
        pc.producer_choice(c)


def test_a_held_b_needs_no_picture_plan_and_no_slot_needs_a_picture_word():
    c = concepts(); c["B"]["clash_seen"] = "NONE"; del c["B"]["picture"]; del c["B"]["faces"]
    pc.validate_new_concepts(c)
    del c["C"]["picture"]                           # a missing picture word is the writer's choice now
    pc.validate_new_concepts(c)
    c["C"]["faces"][0]["burst"] = str(ROOT / "no_such_burst.jpg")      # but a face still needs its real burst sheet
    with pytest.raises(ValueError, match="burst"):
        pc.validate_new_concepts(c)


def test_c_that_repeats_a_s_picture_is_advice_and_a_different_picture_has_none(tmp_path):
    c = concepts(); c["C"]["picture"] = "defendant close"
    res = check(tmp_path, c)
    assert res["same_picture"] == {"C": "A"} and res["advisory"]["same_picture"] == {"C": "A"} and res["failed"] == []
    assert "repeats A's picture" in pc.advisory_notes(res)["C"][0]
    c["C"]["picture"] = "defendant wide"
    res = check(tmp_path, c)
    assert res["failed"] == [] and res["advisory"]["same_picture"] == {}


def test_with_b_held_c_may_share_b_s_picture_but_not_a_s(tmp_path):
    c = concepts(); c["B"]["clash_seen"] = "NONE"; c["C"]["picture"] = "both faces"
    res = check(tmp_path, c)
    assert res["same_picture"] == {} and res["failed"] == ["B"]


def test_a_slot_whose_faces_are_all_calm_is_advice_and_one_reacting_face_has_none(tmp_path):
    c = concepts(); c["C"]["faces"] = [face("calm")]
    res = check(tmp_path, c)
    assert res["all_calm"] == ["C"] and res["advisory"]["all_calm"] == ["C"] and res["failed"] == []
    assert "every face on it is calm" in pc.advisory_notes(res)["C"][0]
    c["B"]["faces"] = [face("calm"), face("calm", "boyd")]
    res = check(tmp_path, c)
    assert res["all_calm"] == ["B", "C"] and res["failed"] == []
    c["B"]["faces"] = [face("calm"), face("skeptical", "boyd")]     # Boyd calling the lie carries a calm defendant
    c["C"]["faces"] = [face("smug")]
    res = check(tmp_path, c)
    assert res["failed"] == [] and res["advisory"]["all_calm"] == []


def test_the_rewrite_calls_a_picture_habit_advice_not_the_reason_a_slot_failed(tmp_path, monkeypatch, claude_cli_planning):
    review = tmp_path / "2025-05-05_x_8583_short_only"; review.mkdir()
    out = pc._package_dir(review); out.mkdir()
    c = concepts(); c["C"]["picture"] = "defendant close"; c["A"]["faces"] = [face("calm")]
    c["C"]["title"] = "He Told the Judge It Wasn't His Car, Then She Played the Video of Him Driving It Away"   # over 70
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    (out / "CASE_FILE.md").write_text("case", encoding="utf-8")
    res = check(out, c)
    assert res["failed"] == ["C"] and res["advisory"]["all_calm"] == ["A"] and res["advisory"]["same_picture"] == {"C": "A"}
    prompts = []
    monkeypatch.setattr(pc.subprocess, "run", lambda cmd, **kw: prompts.append(kw.get("input") or cmd[2]) or
                        pc.subprocess.CompletedProcess(cmd, 0, "", ""))
    pc._rewrite(review, res["failed"], res)
    assert "over 70" in prompts[0]                                                   # the real reason
    assert "ADVICE ONLY, not a reason it failed" in prompts[0] and "repeats A's picture" in prompts[0]
    assert "every face on it is calm" not in prompts[0]                              # A did not fail: its note is not sent


def test_a_face_still_needs_a_real_burst_sheet_but_any_expression_word_is_allowed():
    c = concepts(); c["A"]["faces"][0]["burst"] = str(ROOT / "no_such_burst.jpg")
    with pytest.raises(ValueError, match="burst"):
        pc.validate_new_concepts(c)
    c = concepts(); c["A"]["faces"][0]["burst"] = ""
    with pytest.raises(ValueError, match="burst"):
        pc.validate_new_concepts(c)
    c = concepts(); c["A"]["faces"][0]["expression"] = "neutral"      # outside the usual list: allowed, recorded
    assert pc.validate_new_concepts(c) == {"expression_unlisted": {"A": ["neutral"]}}
    for blank in ("", "  ", None, 3):                                   # but a face must say what it shows
        c = concepts(); c["A"]["faces"][0]["expression"] = blank
        with pytest.raises(ValueError, match="expression"):
            pc.validate_new_concepts(c)
    c = concepts(); c["A"]["faces"] = ["not a face"]
    with pytest.raises(ValueError, match="expression"):
        pc.validate_new_concepts(c)


def test_a_calm_main_face_and_an_object_led_picture_without_faces_now_validate(tmp_path):
    """The positive controls for the 2026-10-12 repair: both used to raise or hold."""
    c = concepts()
    c["C"]["faces"] = [face("calm")]                                    # calm primary face
    c["B"]["picture"] = "the signed plea paper held up to the camera"   # object-led, outside the picture list
    c["B"]["faces"] = []                                                # and no face at all
    del c["A"]["faces"]                                                 # faces absent entirely
    notes = pc.validate_new_concepts(c)
    assert notes == {"picture_unlisted": {"B": "the signed plea paper held up to the camera"}}
    res = check(tmp_path, c)
    assert res["failed"] == [] and res["all_calm"] == ["C"]
    assert res["advisory"]["picture_unlisted"] == {"B": "the signed plea paper held up to the camera"}
    assert "outside the usual list" in pc.advisory_notes(res)["B"][0]


def test_a_quote_nobody_said_still_fails_when_every_picture_choice_is_free(tmp_path):
    """Negative control for the repair: the accuracy checks did not move. The hearing has Boyd's question and the
    defendant's line; a C quote that is in neither is held, while a calm face and a faceless picture are not."""
    words = [{"t": 12.0 + i * 0.4, "w": w} for i, w in enumerate("Whose car was it? I never touched her".split())]
    transcript = tmp_path / "hearing.transcript.json"
    transcript.write_text(json.dumps({"video_id": "x", "words": words}), encoding="utf-8")
    c = concepts()
    c["C"]["faces"] = [face("calm")]
    c["B"]["faces"] = []
    assert pc.validate_new_concepts(c, transcript) == {}
    c["C"]["words"] = "\u201cI NEVER TOUCHED HER\u201d"                     # said, word for word
    assert pc.stranger_check(tmp_path, c, critics=[("stub", critic)], transcript=transcript)["failed"] == []
    c["C"]["words"] = "\u201cI NEVER LAID A HAND ON HER\u201d"              # never said
    res = pc.stranger_check(tmp_path, c, critics=[("stub", critic)], transcript=transcript)
    assert res["unsaid_quotes"] == {"C": ["I NEVER LAID A HAND ON HER"]} and res["failed"] == ["C"]
    c["A"]["words"] = "WHY WAS IT YOUR CAR?"                               # a claimed Boyd question she never asked
    with pytest.raises(ValueError, match="word for word"):
        pc.validate_new_concepts(c, transcript)


def test_legacy_plans_without_picture_keys_are_not_held(tmp_path):
    c = concepts()
    for k in "ABC":
        c[k].pop("picture"); c[k].pop("faces")
    c["B"].pop("clash_seen")
    assert check(tmp_path, c)["failed"] == []


def test_new_writer_keeps_three_promises_without_forced_roles_or_unseen_expressions():
    src = Path(pc.__file__).read_text(encoding="utf-8")
    for needle in ("THREE distinct, source-backed viewer promises", "pending_manual_selection", "Never invent an expression or a burst path"):
        assert needle in src
    assert "give B the strongest honest tension" not in src     # the old instruction that padded B
    for k in ("picture", "faces", "frame_selection_status"):
        assert f'"{k}"' in pc.CONCEPTS_SCHEMA
    assert '"clash_seen"' not in pc.CONCEPTS_SCHEMA


def test_a_picture_with_a_description_after_it_still_counts():
    # the 2026-10-05 pizza re-run wrote "defendant close - the defendant alone, head and chest filling most of the frame"
    c = concepts(); c["A"]["picture"] = "defendant close - the defendant alone, head and chest filling the frame"
    c["C"]["picture"] = "Defendant close: a different moment"
    pc.validate_new_concepts(c)
    assert pc.picture_holds(c)["same_picture"] == {"C": "A"}
    c["C"]["picture"] = "a close-up of the judge"                       # outside the list: allowed, recorded
    assert pc.validate_new_concepts(c) == {"picture_unlisted": {"C": "a close-up of the judge"}}


def test_a_calm_main_face_is_not_rescued_by_a_reacting_inset(tmp_path):
    # pizza re-run 2026-10-05: A = the defendant big and calm, Boyd's skeptical face "as a small inset, or dropped"
    c = concepts(); c["A"]["faces"] = [face("calm"), face("skeptical", "boyd")]
    assert pc.picture_holds(c)["all_calm"] == ["A"]
    c["A"]["faces"] = [face("skeptical", "boyd"), face("calm")]; c["A"]["picture"] = "boyd close"; c["C"]["picture"] = "defendant wide"
    assert pc.picture_holds(c)["all_calm"] == []


def test_generate_does_not_hold_a_slot_for_a_picture_or_title_habit(tmp_path, monkeypatch, capsys):
    """generate() holds only the slots in stranger_check's "failed": a repeated picture, an all-calm slot and a title
    that opens with Judge Boyd leave all three slots on to the image step (2026-10-12)."""
    review = tmp_path / "2025-06-06_x_9_short_only"; review.mkdir()
    out = pc._package_dir(review); out.mkdir()
    c = concepts(); c["C"]["picture"] = "defendant close"; c["A"]["faces"] = [face("calm")]
    c["A"]["title"] = "Judge Boyd Asks Why the Car Was His"
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    monkeypatch.setattr(pc, "_transcript_of", lambda r: None)
    monkeypatch.setattr(pc, "_critics", lambda schema=None: [("stub", critic)])

    class Reached(Exception):
        pass

    def prepare(r):
        raise Reached

    monkeypatch.setattr(pc, "prepare", prepare)
    from boydclips.cover_gen import FakeRunner
    with pytest.raises(Reached):                        # past the hold gate: nothing was held
        pc.generate(review, [], runner=FakeRunner())
    assert "HELD" not in capsys.readouterr().out
    saved = json.loads((out / "concepts.json").read_text(encoding="utf-8"))["stranger_check"]
    assert saved["failed"] == [] and saved["advisory"]["judge_first"] == ["A"]
    c["C"]["title"] = "x" * 71                          # control: a real defect still holds its slot
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    with pytest.raises(Reached):                        # A and B still proceed, so generate gets to prepare
        pc.generate(review, [], runner=FakeRunner())
    assert "HELD C" in capsys.readouterr().out


def test_burst_requires_a_real_decodable_image_and_remains_source_unverified(tmp_path):
    c = concepts()
    c["A"]["faces"][0]["burst"] = __file__
    with pytest.raises(ValueError, match="not a decodable image"):
        pc.validate_new_concepts(c)
    from PIL import Image
    truncated = tmp_path / "truncated.jpg"
    Image.new("RGB", (64, 64), "white").save(truncated)
    truncated.write_bytes(truncated.read_bytes()[:-30])
    c["A"]["faces"][0]["burst"] = str(truncated)
    with pytest.raises(ValueError, match="not a decodable image"):
        pc.validate_new_concepts(c)
    fake = tmp_path / "fake.jpg"
    fake.write_text("text masquerading as image")
    c["A"]["faces"][0]["burst"] = str(fake)
    with pytest.raises(ValueError, match="not a decodable image"):
        pc.validate_new_concepts(c)
    c = concepts()
    pc.validate_new_concepts(c)
    assert c["evidence_validation"]["support_contents_verified"] is False
    assert c["evidence_validation"]["status"] == "structural_only"


def test_pending_text_concepts_create_no_frames_or_invented_expressions(tmp_path, monkeypatch):
    review = tmp_path / "fresh-review"
    review.mkdir()
    out = pc._package_dir(review)
    out.mkdir()
    c = concepts()
    c["frame_selection_status"] = "pending_manual_selection"
    for slot in "ABC":
        c[slot]["faces"] = []
        for key in ("frame", "defendant_frame", "boyd_frame", "before_frame", "after_frame", "look"):
            c[slot][key] = None
    (out / "concepts.json").write_text(json.dumps(c))
    monkeypatch.setattr(pc, "_load", lambda *a: {"section": "existing-source.mp4"})
    monkeypatch.setattr(pc, "_frame", lambda *a, **k: pytest.fail("pending frame selection extracted invented frame"))
    plan = pc.prepare(review)
    assert plan["frames"] == {} and plan["generation_status"] == "generation_pending"
    assert json.loads((out / "PENDING.json").read_text())["selection_status"] == "pending_manual_selection"
    c["A"]["faces"] = [face()]
    with pytest.raises(ValueError, match="do not invent frames or expressions"):
        pc.validate_new_concepts(c)
    c["A"]["faces"] = []
    c["C"]["support"][0]["kind"] = "visual"
    with pytest.raises(ValueError, match="cannot claim new visual/audio inspection"):
        pc.validate_new_concepts(c)


def test_clash_none_hold_follows_explicit_concept_not_slot_identity(tmp_path):
    c = concepts()
    del c["B"]["clash_seen"]
    c["C"]["clash_seen"] = "NONE - this proposed clash never happened"
    c["producer_selection"]["slot"] = "A"
    result = check(tmp_path, c)
    assert result["failed"] == ["C"] and result["no_clash"] == ["C"]


def test_refused_fresh_proposal_stays_pending_on_disk_and_cannot_resume_as_frames(tmp_path, monkeypatch):
    import subprocess
    from boydclips import llm, planning_agent
    review = tmp_path / "fresh-review"
    review.mkdir()
    out = pc._package_dir(review)
    info = {"section": "source.mp4", "transcript": str(tmp_path / "missing-transcript.json"),
            "offset": 0, "case_key": "x:1", "video": "x"}
    monkeypatch.setattr(pc, "_load", lambda *a: info)
    monkeypatch.setattr(pc, "_rival", lambda *a: "not supplied")
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    def propose(*args, **kwargs):
        (out / "concepts.json").write_text(json.dumps(concepts()))  # invalidly claims reviewed faces
        return subprocess.CompletedProcess([], 0, "", "")
    monkeypatch.setattr(planning_agent, "run", propose)
    with pytest.raises(ValueError, match="do not invent frames or expressions"):
        pc.casefile(review)
    assert json.loads((out / "concepts.json").read_text())["frame_selection_status"] == "pending_manual_selection"
    monkeypatch.setattr(pc, "_frame", lambda *a, **k: pytest.fail("refused proposal resumed frame extraction"))
    with pytest.raises(ValueError, match="do not invent frames or expressions"):
        pc.prepare(review)
