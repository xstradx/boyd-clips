"""tools/package_case.py - three angles, the method Nathan approved 2026-09-29 ("fire, i need
every future thumbnail to come out like this ... kill the older version")."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


F = {"t": 100.0, "box": [0, 0, 640, 360]}
CONCEPTS = {"defendant": "the young man in the red polo",
            "A": {"angle": "the moment", "title": "Judge Boyd Had a 20-Year-Old Handcuffed in the Middle of His Hearing",
                  "words": "PLACE THE HANDCUFFS ON HIM", "highlight": "HANDCUFFS ON HIM", "quote": True,
                  "defendant_frame": F, "boyd_frame": F, "defendant_look": "stunned", "boyd_look": "finger raised"},
            "B": {"angle": "before / after", "title": "He Walked Into Court Free and Left in Handcuffs",
                  "left_label": "WALKED IN FREE", "right_label": "LEFT IN CUFFS", "before_frame": F,
                  "after_frame": F, "after_detail": "silver cuffs, deputy walking him out"},
            "C": {"angle": "the fact", "title": "20 Years Old and Testing Positive for Cocaine and Meth on Probation",
                  "words": "COCAINE AND METH", "frame": F, "look": "blank stare"},
            "why_click": {"A": "x", "B": "x", "C": "x"}}
FRAMES = {k: f"{k}.png" for k in ("A_defendant", "A_boyd", "B_before", "B_after", "C")}


def test_package_dir_drops_short_only(tmp_path):
    m = _mod()
    assert m._package_dir(tmp_path / "2023-07-18_x_1_short_only").name == "2023-07-18_x_1_package"


def test_three_angles_are_three_pitches():
    m = _mod()
    s = m.slots(CONCEPTS)
    assert len({v["title"] for v in s.values()}) == 3 and len({v["thumb_text"] for v in s.values()}) == 3
    b = m._briefs(CONCEPTS, FRAMES)
    assert str(m.WINNER) in b["A"][0] and b["A"][2] == "“PLACE THE HANDCUFFS ON HIM”"   # quoted line
    assert "before/after split" in b["B"][1] and "LEFT IN CUFFS" in b["B"][1]
    assert "stark close-up" in b["C"][1] and "COCAINE AND METH" in b["C"][1]
    for _inputs, brief, _text in b.values():
        assert "never redraw" in brief and "never place her in the courtroom" in brief


def test_b_without_a_consequence_frame_is_the_defendant_alone():
    m = _mod()
    b = m._briefs(CONCEPTS, {**FRAMES, "B_after": None})["B"]
    assert "ONE person only" in b[1] and str(m.WINNER) in b[0]


def test_the_old_single_concept_prompt_is_gone():
    src = (ROOT / "tools" / "package_case.py").read_text(encoding="utf-8")
    assert "c_style" not in src and "THE THREE ANGLES" in src
    for bad in ("THEN THIS IS YOUR ATTORNEY", "SPRAY-PAINTED HER RIMS", "THAT'S NOT A MISTAKE"):
        assert bad in src                                     # the rejected words stay as warnings


def test_run_after_render_writes_package_note(tmp_path, monkeypatch):
    m = _mod()
    review = tmp_path / "2023-07-18_x_1"
    review.mkdir()
    monkeypatch.setattr(m, "casefile", lambda r: None)
    monkeypatch.setattr(m, "prepare", lambda r: {"concepts": CONCEPTS, "frames": {}, "slots": m.slots(CONCEPTS)})
    plan = m.run_after_render(review, "x:1", "x", tmp_path / "s.mp4", 0.0)
    note = (review / "PACKAGE.txt").read_text(encoding="utf-8")
    assert "WALKED IN FREE / LEFT IN CUFFS" in note and "COCAINE AND METH" in note and "--only A" in note
    assert json.loads((review / "package_input.json").read_text())["case_key"] == "x:1"
    assert plan["slots"]["C"]["title"].startswith("20 Years Old")
