"""h0UH9b8ymco:11381 (2026-10-01): the brain ended the Short on the
defendant's answer to the drug-test question - Boyd: "What are the results
going to be?" / him: "Dirty, man." The under-3-words fragment rule trimmed
the answer, then the question, and the Short shipped ending on Boyd's set-up
("Tell the truth, shame the devil") with the payoff cut off.
"""
from __future__ import annotations

from boydclips import payoff_editor as editor

from test_audit_editor_cold_open_story import HOOK, LINES, STORY, _case, _chooser

QUESTION = "So what are the results going to be?"
ANSWER = "Dirty, man."


def _lines(prev, last):
    return list(LINES[:10]) + [prev, last]


def test_a_two_word_answer_to_the_question_before_it_ends_the_short():
    lines = _lines(("boyd", QUESTION), ("defendant", ANSWER))
    case, words, speakers = _case(lines)
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(STORY[:-1] + [QUESTION, ANSWER], HOOK, errors))
    assert plan.ok, plan.refusal
    assert errors == [""], errors
    assert [b["text"] for b in plan.beats[-2:]] == [QUESTION, ANSWER]


def test_a_two_word_line_that_answers_nothing_is_still_trimmed():
    """Negative control: the line before it is a statement, so the two words
    are a fragment and are trimmed as before."""
    statement = "This is going to help you get clean."
    lines = _lines(("boyd", statement), ("defendant", "Okay, ma'am."))
    case, words, speakers = _case(lines)
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(STORY[:-1] + [statement, "Okay, ma'am."], HOOK, errors))
    assert plan.ok, plan.refusal
    assert plan.beats[-1]["text"] != "Okay, ma'am."
