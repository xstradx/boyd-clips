"""package_case: three different pictures with reacting faces, and no padded clash.

Nathan 2026-10-05, after the first unattended run on two new hearings ("1 2 and 3 pls"): the pizza case file said
"there is no heated argument in this hearing" and still made B (two calm faces, "SHE ASKS WHY / HE HAS NO ANSWER");
the wrong-way case's A and C were the same man at the same size with different words; every face was calm, and a flat
face won 0 of 6 in his frame test. Each hold below has a negative control that must pass.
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
    return {"who": who, "t": 12.0, "expression": expression, "burst": __file__, "why": "eyes up, caught mid-denial"}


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
    pc.validate_new_concepts(concepts())
    res = check(tmp_path, concepts())
    assert res["failed"] == [] and res["no_clash"] == [] and res["all_calm"] == [] and res["same_picture"] == {}


@pytest.mark.parametrize("value", ["NONE", "none - no raised voices, just tension", ""])
def test_b_is_held_when_the_hearing_has_no_real_clash(tmp_path, value):
    c = concepts(); c["B"]["clash_seen"] = value
    res = check(tmp_path, c)
    assert res["no_clash"] == ["B"] and res["failed"] == ["B"]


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


def test_a_held_b_needs_no_picture_plan_but_a_and_c_still_do():
    c = concepts(); c["B"]["clash_seen"] = "NONE"; del c["B"]["picture"]; del c["B"]["faces"]
    pc.validate_new_concepts(c)
    del c["C"]["picture"]
    with pytest.raises(ValueError, match="picture"):
        pc.validate_new_concepts(c)


def test_c_that_repeats_a_s_picture_is_held_and_a_different_picture_passes(tmp_path):
    c = concepts(); c["C"]["picture"] = "defendant close"
    res = check(tmp_path, c)
    assert res["same_picture"] == {"C": "A"} and res["failed"] == ["C"]
    c["C"]["picture"] = "defendant wide"
    assert check(tmp_path, c)["failed"] == []


def test_with_b_held_c_may_share_b_s_picture_but_not_a_s(tmp_path):
    c = concepts(); c["B"]["clash_seen"] = "NONE"; c["C"]["picture"] = "both faces"
    res = check(tmp_path, c)
    assert res["same_picture"] == {} and res["failed"] == ["B"]


def test_a_slot_whose_faces_are_all_calm_is_held_and_one_reacting_face_is_enough(tmp_path):
    c = concepts(); c["C"]["faces"] = [face("calm")]
    res = check(tmp_path, c)
    assert res["all_calm"] == ["C"] and res["failed"] == ["C"]
    c["B"]["faces"] = [face("calm"), face("calm", "boyd")]
    assert check(tmp_path, c)["all_calm"] == ["B", "C"]
    c["B"]["faces"] = [face("calm"), face("skeptical", "boyd")]     # Boyd calling the lie carries a calm defendant
    c["C"]["faces"] = [face("smug")]
    assert check(tmp_path, c)["failed"] == []


def test_the_rewrite_is_told_why_a_picture_was_held(tmp_path, monkeypatch):
    review = tmp_path / "2025-05-05_x_8583_short_only"; review.mkdir()
    out = pc._package_dir(review); out.mkdir()
    c = concepts(); c["C"]["picture"] = "defendant close"; c["A"]["faces"] = [face("calm")]
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    (out / "CASE_FILE.md").write_text("case", encoding="utf-8")
    res = check(out, c)
    prompts = []
    monkeypatch.setattr(pc.subprocess, "run", lambda cmd, **kw: prompts.append(kw.get("input") or cmd[2]) or
                        pc.subprocess.CompletedProcess(cmd, 0, "", ""))
    pc._rewrite(review, res["failed"], res)
    assert "every face on it is calm" in prompts[0] and "repeats A's picture" in prompts[0]


def test_a_face_needs_a_real_burst_sheet_and_a_known_expression():
    c = concepts(); c["A"]["faces"][0]["burst"] = str(ROOT / "no_such_burst.jpg")
    with pytest.raises(ValueError, match="burst"):
        pc.validate_new_concepts(c)
    c = concepts(); c["A"]["faces"][0]["expression"] = "neutral"
    with pytest.raises(ValueError, match="expression"):
        pc.validate_new_concepts(c)
    c = concepts(); c["B"]["clash_seen"] = ""
    with pytest.raises(ValueError, match="clash_seen"):
        pc.validate_new_concepts(c)


def test_legacy_plans_without_picture_keys_are_not_held(tmp_path):
    c = concepts()
    for k in "ABC":
        c[k].pop("picture"); c[k].pop("faces")
    c["B"].pop("clash_seen")
    assert check(tmp_path, c)["failed"] == []


def test_the_writer_is_asked_for_a_burst_three_pictures_and_an_honest_clash():
    src = Path(pc.__file__).read_text(encoding="utf-8")
    for needle in ("Three different pictures", "Faces that react", "pull a burst", 'B.clash_seen to "{NO_CLASH}"'):
        assert needle in src
    assert "give B the strongest honest tension" not in src     # the old instruction that padded B
    for k in ("picture", "faces", "clash_seen"):
        assert f'"{k}"' in pc.CONCEPTS_SCHEMA


def test_a_picture_with_a_description_after_it_still_counts():
    # the 2026-10-05 pizza re-run wrote "defendant close - the defendant alone, head and chest filling most of the frame"
    c = concepts(); c["A"]["picture"] = "defendant close - the defendant alone, head and chest filling the frame"
    c["C"]["picture"] = "Defendant close: a different moment"
    pc.validate_new_concepts(c)
    assert pc.picture_holds(c)["same_picture"] == {"C": "A"}
    c["C"]["picture"] = "a close-up of the judge"
    with pytest.raises(ValueError, match="picture"):
        pc.validate_new_concepts(c)


def test_a_calm_main_face_is_not_rescued_by_a_reacting_inset(tmp_path):
    # pizza re-run 2026-10-05: A = the defendant big and calm, Boyd's skeptical face "as a small inset, or dropped"
    c = concepts(); c["A"]["faces"] = [face("calm"), face("skeptical", "boyd")]
    assert pc.picture_holds(c)["all_calm"] == ["A"]
    c["A"]["faces"] = [face("skeptical", "boyd"), face("calm")]; c["A"]["picture"] = "boyd close"; c["C"]["picture"] = "defendant wide"
    assert pc.picture_holds(c)["all_calm"] == []
