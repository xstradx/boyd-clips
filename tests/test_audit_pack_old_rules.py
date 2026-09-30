"""2026-09-29 packaging audit: the old route's prompts and notes must not contradict the
approved case-file method (spec/SPEC.md section 5, NATHAN_RULES R64/R65)."""
import importlib.util
import json
from pathlib import Path

from boydclips import cover_gen, locked_packaging

ROOT = Path(__file__).resolve().parents[1]


def _package_case():
    spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_title_prompt_drops_judge_boyd_verb_formula_and_carries_rejections():
    p = _flat(locked_packaging.TITLE_PROMPT)
    # old: "Titles: 15-70 characters, third person, present tense: Judge Boyd + a strong verb ..."
    assert "Judge Boyd + a strong verb" not in p
    # old: A_thumb = "her verdict on the person ... else her bluntest line" (scolding lines won)
    assert "bluntest line" not in p
    for rejected in ("THIS IS YOUR ATTORNEY", "THAT'S NOT A MISTAKE", "TRIAL DAY IN CHAINS"):
        assert rejected in p
    assert "YOU ARE EXTREMELY HIGH" in p and "She Showed Up to Court High on Meth" in p


def test_click_critic_no_longer_rewards_the_judge_scolding():
    p = _flat(locked_packaging.CLICK_PROMPT)
    # old: "Big words that state what happens to the person, or the judge's blunt judgment of them, score 7+"
    assert "blunt judgment" not in p
    assert "THAT'S NOT A MISTAKE" in p and "THIS IS YOUR ATTORNEY" in p
    assert "knows what they are about to watch" in p


def _record(orientations):
    return {"approve_command": "boyd thumbs --approve", "estimated_images": len(orientations),
            "model": "fake", "recipe": "r",
            "frames": {"source_frame": {"path": "f.png", "hearing_s": 1.0}},
            "plan": [{"step": f"s{i}", "kind": "composite", "arrow": False, "text": "X",
                      "prompt_file": "p.txt", "orientation": o} for i, o in enumerate(orientations)]}


def test_pending_note_is_the_short_cover_and_points_long_form_to_the_package(tmp_path):
    """2026-09-29: the landscape A/B/C plan is gone from cover_gen; the note that
    reaches the Desktop offers only the Short cover and names PACKAGE.txt."""
    md = tmp_path / "PENDING.md"
    cover_gen._write_pending_md(md, _record(["portrait"]))
    text = md.read_text(encoding="utf-8")
    assert text.startswith("# SHORT COVER - GENERATION PENDING")
    assert "PACKAGE.txt" in text and "package_case" in text
    assert "A_base" not in text and "arrow" not in text.lower()
    assert not hasattr(cover_gen, "prompt_a_base") and not hasattr(cover_gen, "verify_landscape")


def test_package_case_censors_and_refuses_defendant_name(tmp_path):
    m = _package_case()
    review = tmp_path / "2023-07-18_x_1"
    out = m._package_dir(review)
    out.mkdir(parents=True)
    review.mkdir()
    (review / "package_input.json").write_text(json.dumps(
        {"case_key": "x:1", "video": "x", "section": "s.mp4", "offset": 0.0,
         "short_plan": "p.txt", "transcript": "t.json"}), encoding="utf-8")
    concepts = {"defendant": "man in orange",
                "A": {"angle": "the moment", "title": "He Told the Judge This Is Bullshit", "words": "THIS IS BULLSHIT",
                      "highlight": "BULLSHIT", "quote": True, "defendant_frame": None, "boyd_frame": None},
                "B": {"angle": "before / after", "title": "He Walked In Free", "left_label": "WALKED IN",
                      "right_label": "LEFT CUFFED", "before_frame": None, "after_frame": None},
                "C": {"angle": "the fact", "title": "Third Strike", "words": "THIRD STRIKE", "frame": None},
                "why_click": {"A": "x", "B": "x", "C": "x"}}
    (out / "concepts.json").write_text(json.dumps(concepts), encoding="utf-8")
    plan = m.prepare(review)
    c = plan["concepts"]
    assert "BULLSHIT" not in c["thumb_text"].upper() and "bullshit" not in c["title"].lower()
    assert c["A"]["words"].upper().endswith(c["A"]["highlight"].upper())    # highlight still a suffix
    assert "bullshit" not in (out / "PLAN.json").read_text(encoding="utf-8").lower()

    (review / "manifest.json").write_text(json.dumps({"case": {"defendant_name": "Juan Delgado"}}),
                                          encoding="utf-8")
    named = json.loads(json.dumps(concepts))
    named["B"]["title"] = "Delgado Tells Judge Boyd No"
    (out / "concepts.json").write_text(json.dumps(named), encoding="utf-8")
    try:
        m.prepare(review)
    except ValueError as exc:
        assert "Delgado" in str(exc)
    else:
        raise AssertionError("a defendant name in the title must be refused")
