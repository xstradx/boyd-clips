"""package_case.stranger_check: a title over 70 characters fails like a weak one (Nathan's title ceiling).

Redo set 2 (2026-10-01): the case-file writer wrote 83- and 86-character B/C titles for repack_tbcRFeUd8Ts_4960 and
the stranger test passed them at 7/10 because this route only checked YouTube's 100.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def _concepts(b_title: str) -> dict:
    return {"A": {"title": "She Said She Quit Cocaine, Then Admitted Using Every Week", "words": "TIMING YOUR USE"},
            "B": {"title": b_title, "left_label": "SAYS SHE'S DONE", "right_label": "ONCE OR TWICE A WEEK"},
            "C": {"title": "Her Son May Have to Identify Her Body, the Judge Warned", "words": "IDENTIFY HER BODY"}}


def _critic(prompt, opts):
    return {k: {"score": 8, "about": "a woman caught using drugs on bond", "reason": "clear"} for k in opts}


def test_an_83_character_title_fails(tmp_path):
    long_b = "60-Year-Old Tells the Judge She's Done With Cocaine, Then Admits She Uses Every Week"
    assert len(long_b) > 70
    res = pc.stranger_check(tmp_path, _concepts(long_b), critics=[("stub", _critic)])
    assert res["too_long"] == ["B"] and res["failed"] == ["B"]


def test_a_70_character_title_passes(tmp_path):
    b = "She Said She Quit Cocaine. Two Minutes Later: Once or Twice a Week"
    assert len(b) <= 70
    res = pc.stranger_check(tmp_path, _concepts(b), critics=[("stub", _critic)])
    assert res["too_long"] == [] and res["failed"] == []


def test_a_seven_word_a_caption_fails_and_wrapped_b_labels_of_six_pass(tmp_path):
    # birthday A rendered as one small line; B's two-line labels of 6 words read fine at phone size
    c = _concepts("She Said She Quit Cocaine. Two Minutes Later: Once or Twice a Week")
    c["A"]["words"] = "JUDGE CATCHES HER COCAINE DRUG TEST TRICK"
    c["B"]["right_label"] = "2 MIN LATER: COCAINE EVERY WEEK"
    res = pc.stranger_check(tmp_path, c, critics=[("stub", _critic)])
    assert res["too_wordy"] == ["A"] and res["failed"] == ["A"]
