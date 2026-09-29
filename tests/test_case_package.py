"""tools/package_case.py - the approved title + thumbnail method (spec/SPEC.md section 5)."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CONCEPTS = {"title": "Inmate Tries to Fire His Lawyer on the Day of His Trial", "thumb_text": "WANTS A NEW LAWYER",
            "highlight": "A NEW LAWYER", "defendant": "the man in the red jail jumpsuit",
            "key_detail": "the waist chain", "frames": {"A_defendant": 70, "A_boyd": 135, "B": 70, "C": 70},
            "c_style": "box", "why_click": "x"}


def test_package_dir_drops_short_only(tmp_path):
    m = _mod()
    assert m._package_dir(tmp_path / "2023-07-18_x_1_short_only").name == "2023-07-18_x_1_package"


def test_briefs_are_three_different_looks():
    m = _mod()
    frames = {k: f"{k}.png" for k in ("A_defendant", "A_boyd", "B", "C")}
    b = m._briefs(CONCEPTS, frames)
    assert set(b) == {"A", "B", "C"}
    assert str(m.WINNER) in b["A"][0] and str(m.WINNER) in b["B"][0]      # A and B follow the winner
    assert str(m.WINNER) not in b["C"][0] and "boxed caption" in b["C"][1]   # C is a different style
    assert "ONE person only" in b["B"][1]                                    # B = defendant alone
    for _, brief in b.values():
        assert "WANTS A NEW LAWYER" in brief and "red jail jumpsuit" in brief
        assert "never redraw" in brief                                       # no invented expressions


def test_rejected_words_are_in_the_casefile_prompt():
    src = (ROOT / "tools" / "package_case.py").read_text(encoding="utf-8")
    for bad in ("THEN THIS IS YOUR ATTORNEY", "SPRAY-PAINTED HER RIMS", "THAT'S NOT A MISTAKE"):
        assert bad in src


def test_run_after_render_writes_package_note(tmp_path, monkeypatch):
    m = _mod()
    review = tmp_path / "2023-07-18_x_1"
    review.mkdir()
    monkeypatch.setattr(m, "casefile", lambda r: None)
    monkeypatch.setattr(m, "prepare", lambda r: {"concepts": CONCEPTS, "frames": {}})
    plan = m.run_after_render(review, "x:1", "x", tmp_path / "s.mp4", 0.0)
    note = (review / "PACKAGE.txt").read_text(encoding="utf-8")
    assert "WANTS A NEW LAWYER" in note and "--approve" in note
    assert json.loads((review / "package_input.json").read_text())["case_key"] == "x:1"
    assert plan["concepts"]["title"] == CONCEPTS["title"]
