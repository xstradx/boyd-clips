"""Slot A is Boyd's question (Nathan 2026-10-11).

On why the long-form thumbnails were bad: "use a line from in there with judge Boyd grilling him and put quotations
and a question mark and it would do good and then you make the title make sense with it". Every Short cover he liked
was her own grilling question in quotes ("HITTING YOUR MOM?", "POINTING GUNS IN PEOPLE'S FACES?"). tools/package_case.py
now plans A as that question and holds an A that is not her real words, not a question, not quoted, or not hers. B (the
clash) and C (the fact) may still quote the defendant. Each refusal below has a positive control that passes.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import package_case as pc  # noqa: E402

HEARING = [
    # (source second, line) - the captions punctuate the way whisper does
    (100.0, "Why are you pointing guns in people's faces?"),
    (108.0, "I was scared, ma'am. I didn't mean it."),
    (200.0, "You hit your mom."),
    (206.0, "Sir, you were hitting your mom?"),
    (300.0, "What the f***ing hell were you thinking?"),
    (400.0, "That was my self-defense and nobody can tell me different."),
    (500.0, "And then after you shoot the house, what do you do?"),            # 11 words; 9 without "And then"
    (520.0, "Why did you tell the deputy that you never saw it?"),             # 11 words
]


def transcript(tmp_path, hearing=HEARING) -> Path:
    words = []
    for start, line in hearing:
        for i, w in enumerate(line.split()):
            words.append({"t": start + i * 0.4, "w": w})
    path = tmp_path / "hearing.transcript.json"
    path.write_text(json.dumps({"video_id": "x", "words": words}), encoding="utf-8")
    return path


def face():
    return {"who": "boyd", "t": 100.0, "expression": "skeptical",
            "burst": str(ROOT / "tests/fixtures/face_gate/profile_face_crisp.jpg"), "why": "local image fixture"}


def concepts(words="POINTING GUNS IN PEOPLE'S FACES?", at=100.0, **a):
    c = {"defendant": "the man in blue", "why_click": dict.fromkeys("ABC", "reason")}
    for k, pic in zip("ABC", ("both faces", "defendant close", "boyd close")):
        c[k] = {"title": f"Man Accused of Threatening Neighbors Faces Judge Boyd {k}", "angle": f"bet {k}",
                "composition": f"layout {k}", "words": "HE WON'T BACK DOWN", "highlight": "DOWN",
                "viewer_promise": f"promise {k}", "left_label": "HE LIED", "right_label": "SHE KNEW",
                "support": [{"t": 100.0, "detail": "he answers", "kind": "spoken", "source": "transcript 100 s"}],
                "picture": pic, "faces": [face()]}
    c["A"].update({"bet": pc.BOYD_QUESTION, "speaker": "boyd", "quote": True, "words": words, "highlight": "FACES?",
                   "support": [{"t": at, "detail": f'Boyd asks: "{words}"', "kind": "spoken", "source": "transcript"}]})
    c["A"].update(a)
    c["B"]["clash_seen"] = "he talks over her at 108 s"
    c["B"]["faces"] = [face(), {**face(), "who": "defendant", "expression": "angry"}]
    c["producer_selection"] = {"slot": "A", "reason": "r", "strongest_alternative": "C", "why_not_alternative": "w",
                               "distinctness": dict.fromkeys("ABC", "d")}
    return c


def critic(prompt, opts):
    return {k: {"score": 8, "about": "a man grilled by a judge", "reason": "clear"} for k in opts}


def check(tmp_path, c, with_transcript=True, hearing=HEARING):
    return pc.stranger_check(tmp_path, c, critics=[("stub", critic)],
                             transcript=transcript(tmp_path, hearing) if with_transcript else None)


# ---- accepted -----------------------------------------------------------------------------------------------

def test_a_boyd_question_is_accepted(tmp_path):
    pc.validate_new_concepts(concepts(), transcript(tmp_path))
    res = check(tmp_path, concepts())
    assert res["boyd_question"] == {} and res["unsaid_quotes"] == {} and res["failed"] == []
    assert res["quote_check_ran"] is True


def test_a_trimmed_run_of_her_sentence_is_accepted_and_a_masked_curse_matches_what_she_said(tmp_path):
    # "Sir, you were hitting your mom?" -> "HITTING YOUR MOM?"; "What the f***ing hell ..." keeps its mask
    assert check(tmp_path, concepts("HITTING YOUR MOM?", at=206.0))["failed"] == []
    assert check(tmp_path, concepts("WHAT THE F***ING HELL?", at=300.0))["boyd_question"] == {}


def test_the_question_is_checked_without_a_transcript_too(tmp_path):
    res = check(tmp_path, concepts(), with_transcript=False)
    assert res["quote_check_ran"] is False and res["boyd_question"] == {} and res["failed"] == []
    bad = check(tmp_path, concepts("WHY NOT", ), with_transcript=False)
    assert bad["failed"] == ["A"]


def test_the_critic_sees_the_quotation_marks(tmp_path):
    seen = []

    def spy(prompt, opts):
        seen.append(opts["A"]["thumbnail_words"])
        return critic(prompt, opts)

    pc.stranger_check(tmp_path, concepts(), critics=[("stub", spy)])
    assert seen[0] == "“POINTING GUNS IN PEOPLE'S FACES?”"


def test_the_nine_word_question_nathan_approved_is_accepted(tmp_path):
    # 2026-10-11: "AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?" - her "And then after you shoot the house, what do you
    # do?" without the leading "And then". 9 words was refused by the old 5-word cap.
    words = "AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?"
    assert len(words.split()) == 9
    pc.validate_new_concepts(concepts(words, at=500.0), transcript(tmp_path))
    res = check(tmp_path, concepts(words, at=500.0))
    assert res["too_wordy"] == [] and res["boyd_question"] == {} and res["failed"] == []


def test_ten_words_pass_and_eleven_words_are_refused(tmp_path):
    ten = "DID YOU TELL THE DEPUTY THAT YOU NEVER SAW IT?"        # her 11-word question without "Why"
    eleven = "WHY DID YOU TELL THE DEPUTY THAT YOU NEVER SAW IT?"
    assert (len(ten.split()), len(eleven.split())) == (10, 11) == (pc.MAX_QUESTION_WORDS, pc.MAX_QUESTION_WORDS + 1)
    assert check(tmp_path, concepts(ten, at=520.0))["failed"] == []
    res = check(tmp_path, concepts(eleven, at=520.0))
    assert res["too_wordy"] == ["A"] and res["failed"] == ["A"] and res["boyd_question"] == {}   # the cap, not the quote


def test_the_ten_word_cap_is_only_for_boyd_s_question(tmp_path):
    # a saved A without the bet keeps the old 5-word cap, and C is still held at 6
    nine = "AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?"
    legacy = concepts()
    legacy["A"].pop("bet"), legacy["A"].pop("speaker")
    legacy["A"]["words"] = nine
    assert check(tmp_path, legacy)["too_wordy"] == ["A"]
    c = concepts(nine, at=500.0)
    c["C"]["words"] = "ONE TWO THREE FOUR FIVE SIX SEVEN"
    assert check(tmp_path, c)["too_wordy"] == ["C"]
    assert (pc.word_cap("A", c["A"]), pc.word_cap("A", legacy["A"]), pc.word_cap("A"), pc.word_cap("C")) == (10, 5, 5, 6)


@pytest.mark.parametrize("filler", pc.LEADING_FILLER)
def test_a_leading_filler_may_be_dropped_from_her_sentence(tmp_path, filler):
    # she says "<Filler>, after you shoot the house, what do you do?"; the thumbnail starts at "AFTER"
    hearing = [(500.0, f"{filler.capitalize()}, after you shoot the house, what do you do?")]
    words = "AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?"
    res = check(tmp_path, concepts(words, at=500.0), hearing=hearing)
    assert res["boyd_question"] == {} and res["failed"] == []
    # control: a filler she did not say in front is not her sentence
    other = [(500.0, "Please tell me, after you shoot the house, what do you do?")]
    assert check(tmp_path, concepts("WELL AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?", at=500.0), hearing=other)["failed"] == ["A"]


def test_a_word_dropped_from_the_middle_of_her_sentence_is_still_refused(tmp_path):
    # "the house" cut out of the middle is not her sentence, with or without a leading filler cut as well
    for words in ("AFTER YOU SHOOT, WHAT DO YOU DO?", "AFTER YOU SHOOT THE HOUSE, WHAT YOU DO?"):
        res = check(tmp_path, concepts(words, at=500.0))
        assert res["failed"] == ["A"] and "word for word" in res["boyd_question"]["A"][0]
    # a filler in the middle is part of what she said: cutting it out is a mid-sentence drop too
    mid = [(500.0, "After you shoot the house, and what do you do?")]
    res = check(tmp_path, concepts("AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?", at=500.0), hearing=mid)
    assert res["failed"] == ["A"] and "word for word" in res["boyd_question"]["A"][0]
    assert check(tmp_path, concepts("AFTER YOU SHOOT THE HOUSE, AND WHAT DO YOU DO?", at=500.0), hearing=mid)["failed"] == []


# ---- refused ------------------------------------------------------------------------------------------------

def test_a_line_that_was_never_said_is_refused(tmp_path):
    res = check(tmp_path, concepts("WHY WOULD YOU BRING A GUN?"))
    assert res["failed"] == ["A"] and "word for word" in res["boyd_question"]["A"][0]
    with pytest.raises(ValueError, match="word for word"):
        pc.validate_new_concepts(concepts("WHY WOULD YOU BRING A GUN?"), transcript(tmp_path))


def test_a_reworded_or_filled_in_question_is_refused(tmp_path):
    # the real words are "hitting your mom"; "HIT YOUR MOM" and a filled-in noun are not her words
    assert check(tmp_path, concepts("HIT YOUR MOM?", at=206.0))["failed"] == ["A"]
    assert check(tmp_path, concepts("POINTING GUNS AT PEOPLE?"))["failed"] == ["A"]


def test_a_line_that_is_not_a_question_is_refused(tmp_path):
    res = check(tmp_path, concepts("POINTING GUNS IN PEOPLE'S FACES"))
    assert res["failed"] == ["A"] and 'ending with "?"' in res["boyd_question"]["A"][0]
    assert check(tmp_path, concepts("POINTING GUNS IN PEOPLE'S FACES!"))["failed"] == ["A"]
    assert check(tmp_path, concepts("HITTING? YOUR MOM?", at=206.0))["failed"] == ["A"]


def test_a_statement_she_made_does_not_become_a_question_by_adding_a_mark(tmp_path):
    # captions have her saying "You hit your mom." - the "?" would change what she said
    res = check(tmp_path, concepts("YOU HIT YOUR MOM?", at=200.0))
    assert res["failed"] == ["A"] and "statement" in " ".join(res["boyd_question"]["A"])
    assert check(tmp_path, concepts("YOU WERE HITTING YOUR MOM?", at=206.0))["failed"] == []


def test_quotation_marks_are_required(tmp_path):
    res = check(tmp_path, concepts(quote=False))
    assert res["failed"] == ["A"] and "quotation marks" in res["boyd_question"]["A"][0]


def test_the_speaker_must_be_boyd_and_the_defendants_line_is_not_slot_a(tmp_path):
    for speaker in ("defendant", "", None):
        res = check(tmp_path, concepts("I WAS SCARED, MA'AM?", at=108.0, speaker=speaker))
        assert res["failed"] == ["A"] and "speaker must be boyd" in res["boyd_question"]["A"][0]
    assert check(tmp_path, concepts(speaker="Judge Boyd"))["failed"] == []


def test_a_cited_second_that_is_not_where_she_says_it_is_refused(tmp_path):
    res = check(tmp_path, concepts(at=900.0))
    assert res["failed"] == ["A"] and "not where she says it" in " ".join(res["boyd_question"]["A"])


def test_support_needs_a_spoken_row():
    c = concepts()
    c["A"]["support"][0]["kind"] = "visual"
    assert any("spoken" in i for i in pc.boyd_question_issues(c["A"]))


def test_a_need_not_be_boyd_s_question_but_a_claimed_question_must_be_accurate():
    """2026-10-12 (creative-restrictions repair): Boyd's question is an available treatment, not a requirement for
    slot A. Whatever slot claims the bet is still held to the checks that keep it true."""
    c = concepts()
    for key in ("bet", "speaker"):
        del c["A"][key]
    c["A"]["words"], c["A"]["quote"] = "IT WASN'T MINE", False             # the defendant's own words, no bet
    pc.validate_new_concepts(c)                                             # no longer raises
    c = concepts()
    c["A"]["words"] = "POINTING GUNS IN PEOPLE'S FACES"                     # claims the bet, but is not a question
    with pytest.raises(ValueError, match="new concept A"):
        pc.validate_new_concepts(c)
    c = concepts()
    c["C"].update({"bet": pc.BOYD_QUESTION, "speaker": "defendant", "quote": True, "words": "WHY DID YOU HIT HER?"})
    with pytest.raises(ValueError, match="new concept C"):                  # the claim is checked in any slot
        pc.validate_new_concepts(c)


def test_a_refused_question_fails_the_slot_without_a_rewrite_unless_asked(tmp_path, monkeypatch):
    review = tmp_path / "2024-02-02_x_5_short_only"
    review.mkdir()
    out = pc._package_dir(review)
    out.mkdir()
    (out / "concepts.json").write_text(json.dumps(concepts("WHY WOULD YOU BRING A GUN?")), encoding="utf-8")
    monkeypatch.setattr(pc, "_transcript_of", lambda r: transcript(tmp_path))
    asked = []
    monkeypatch.setattr(pc, "_rewrite", lambda r, failed, res: asked.append(failed))
    res = pc.vet(review, critics=[("stub", critic)])
    assert asked == [] and res["failed"] == ["A"]


def test_the_rewrite_is_told_what_was_wrong_with_the_question(tmp_path, monkeypatch):
    from boydclips import planning_agent
    review = tmp_path / "2024-02-02_x_5_short_only"
    review.mkdir()
    out = pc._package_dir(review)
    out.mkdir()
    (out / "CASE_FILE.md").write_text("case", encoding="utf-8")
    c = concepts("WHY WOULD YOU BRING A GUN?")
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    res = check(out, c)
    prompts = []

    class Done:
        stdout, stderr, returncode = "", "", 0

    monkeypatch.setattr(planning_agent, "run", lambda cmd, *a, **k: prompts.append(cmd[2]) or Done())
    pc._rewrite(review, res["failed"], res)
    assert "NOT A VALID BOYD QUESTION" in prompts[0] and "word for word" in prompts[0]
    assert "Preserve an explicitly planned bet" in prompts[0]


# ---- the defendant's own line stays available to B and C, and older A plans are untouched ----------------------------

def test_the_defendants_line_may_still_be_c_words_or_a_b_label_when_it_was_said(tmp_path):
    c = concepts()
    c["C"]["words"] = "“NOBODY CAN TELL ME DIFFERENT”"
    c["B"]["left_label"], c["B"]["right_label"] = "“MY SELF-DEFENSE”", "SHE ISN'T BUYING IT"
    res = check(tmp_path, c)
    assert res["unsaid_quotes"] == {} and res["failed"] == []


def test_an_invented_defendant_quote_in_c_or_b_is_still_refused(tmp_path):
    c = concepts()
    c["C"]["words"] = "“I NEVER TOUCHED HER”"
    res = check(tmp_path, c)
    assert res["unsaid_quotes"] == {"C": ["I NEVER TOUCHED HER"]} and res["failed"] == ["C"]


def test_an_older_saved_a_without_the_bet_is_not_held_to_the_question_rules(tmp_path):
    c = concepts()
    for key in ("bet", "speaker"):
        del c["A"][key]
    c["A"]["words"], c["A"]["quote"] = "I WAS SCARED", True
    res = check(tmp_path, c)
    assert res["boyd_question"] == {} and res["failed"] == []
    c["A"]["words"] = "IT WASN'T MINE"
    res = check(tmp_path, c)
    assert res["boyd_question"] == {} and res["failed"] == ["A"]  # ordinary quote truth still applies


def test_an_explicit_question_can_use_c_without_a_fixed_slot_role(tmp_path):
    c = concepts()
    c["C"] = dict(c["A"])
    c["A"].pop("bet")
    c["A"].pop("speaker")
    c["A"]["words"], c["A"]["quote"] = "I WAS SCARED", True
    assert pc.word_cap("C", c["C"]) == pc.MAX_QUESTION_WORDS
    assert check(tmp_path, c)["failed"] == []


# ---- writer and critic wording ----------------------------------------------------------------------------------------

def test_guard_keeps_the_quote_marks_a_writer_typed_into_the_words(tmp_path):
    review = tmp_path / "2024-02-02_x_5_short_only"
    review.mkdir()
    c = concepts("“POINTING GUNS IN PEOPLE'S FACES?”", quote=False)
    guarded = pc._guard(c, review)
    assert guarded["A"]["words"] == "POINTING GUNS IN PEOPLE'S FACES?" and guarded["A"]["quote"] is True
    assert check(tmp_path, guarded)["failed"] == []


def test_question_is_optional_for_new_proposals_and_keeps_verbatim_accuracy():
    src = (ROOT / "tools" / "package_case.py").read_text(encoding="utf-8")
    for needle in ("A concept intentionally using Boyd's question", "contiguous verbatim words", "No slot has a mandatory question"):
        assert needle in src
    assert '"bet": "boyd_question"' not in pc.CONCEPTS_SCHEMA
    assert '"speaker": null' in pc.CONCEPTS_SCHEMA


def test_the_writer_and_the_docs_say_ten_words_and_name_the_fillers():
    assert "at most 5 words" in pc.CONCEPTS_SCHEMA  # generic A; explicit Boyd questions still allow ten
    src = (ROOT / "tools" / "package_case.py").read_text(encoding="utf-8")
    assert "at most {MAX_QUESTION_WORDS} words" in src and "{LEADING_FILLER_TEXT}" in src
    assert pc.LEADING_FILLER_TEXT == "and then, and, so, well, okay"
    for doc in ("spec/SPEC.md", "docs/THUMBNAIL_CRAFT.md"):
        text = (ROOT / doc).read_text(encoding="utf-8")
        line = next(x for x in text.splitlines() if "Boyd's own grilling question" in x or "Slot A is Boyd's question" in x)
        assert "at most 10 words" in line and "leading filler" in line and "at most 5 words" not in line, doc


def test_the_rewrite_names_the_boyd_question_cap(tmp_path, monkeypatch):
    from boydclips import planning_agent
    review = tmp_path / "2024-02-02_x_5_short_only"
    review.mkdir()
    out = pc._package_dir(review)
    out.mkdir()
    (out / "CASE_FILE.md").write_text("case", encoding="utf-8")
    c = concepts("WHY DID YOU TELL THE DEPUTY THAT YOU NEVER SAW IT?", at=520.0)
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    res = check(out, c)
    prompts = []

    class Done:
        stdout, stderr, returncode = "", "", 0

    monkeypatch.setattr(planning_agent, "run", lambda cmd, *a, **k: prompts.append(cmd[2]) or Done())
    pc._rewrite(review, res["failed"], res)
    assert "too many words to read on a phone (A at most 5, or 10 for Boyd's question" in prompts[0]


def test_the_critic_is_told_a_quoted_question_need_not_explain_the_case():
    for note in (pc.STRANGER_NOTE, pc.THUMB_ALONE_NOTE):
        assert "question" in note and "answer" in note
    assert "not an explanation" in pc.STRANGER_NOTE and "need to know" in pc.STRANGER_NOTE
    assert "leave the answer open" in pc.THUMB_ALONE_NOTE
    assert pc.STRANGER_VERSION.endswith("boyd-question")
