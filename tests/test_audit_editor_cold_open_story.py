"""Of3WRJrWw0U:6925 re-run on v19 (2026-09-29): the brain saw the catch
("what are you going to be positive for? ... Drugs.") minutes before the
custody line but dropped it, reasoning that keeping it "would open the Short
on the clerk's question". The hook plays first as a cold open wherever it
sits; the story then plays in order from its earliest kept line, which need
not be Boyd. It also planned to end on "How long do I have to be gone?" to
loop into the hook, and the question trim cut that line off.
"""
from __future__ import annotations

from boydclips import payoff_editor as editor
from boydclips.short_align import AWord

HOOK = "This is why you are going into custody, you are extremely high today."
LINES = [
    ("other", "Ma'am, when you get drug tested today what are you going to be positive for?"),
    ("defendant", "Drugs, I used meth yesterday before I came to court today."),
    ("boyd", "So you used meth the day before your plea hearing in my court?"),
    ("defendant", "Yes ma'am, I was stressed out about everything going on."),
    ("other", "Judge, the plea agreement is three years deferred adjudication probation."),
    ("other", "She will waive her rights and sign the conditions of community supervision."),
    ("boyd", "Before I accept this, I need you to look at the camera for me please."),
    ("boyd", HOOK),
    ("defendant", "Couldn't you give me the benefit of the doubt, I am trying to change."),
    ("boyd", "No, this is going to help you get clean before you hurt yourself."),
    ("defendant", "How long do I have to be gone from my kids?"),
]
STORY = [LINES[k][1] for k in (0, 1, 2, 3, 7, 8, 9, 10)]


def _case(lines=LINES, first=2, last=9):
    words, speakers, starts = [], {}, []
    t = 100.0
    for spk, text in lines:
        starts.append(t)
        for tok in text.split():
            words.append(AWord(round(t, 3), tok, round(t + 0.25, 3)))
            speakers[len(words) - 1] = spk
            t += 0.34
        t += 0.9
    end_word = [w for w in words if w.t < starts[last + 1]][-1]
    banger = {"start_s": starts[first], "end_s": end_word.t + 0.8, "score": 8, "flavour": "caught_lie",
              "why": "fixture", "exchange": [text for _s, text in lines[first:last + 1]],
              "start_quote": " ".join(lines[first][1].split()[:6]),
              "end_quote": " ".join(lines[last][1].split()[-6:])}
    return {"start_s": 99.0, "end_s": words[-1].t + 2.0, "banger": banger}, words, speakers


def _chooser(keep_texts, hook_text, errors):
    def choose(rows, err):
        errors.append(err)
        n = {r["text"]: r["n"] for r in rows}
        return {"strategy": {"viewer_question": "why custody?", "why_they_stay": "x", "beats": []},
                "hook_line": n[hook_text], "keep": [n[t] for t in keep_texts], "reason": "y"}
    return choose


def test_a_story_that_starts_before_the_hook_on_a_non_boyd_line_is_accepted():
    case, words, speakers = _case()
    keep = STORY[:-1]                                   # ends on Boyd's statement
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(keep, HOOK, errors))
    assert plan.ok, plan.refusal
    assert errors == [""], errors                       # accepted on the first attempt
    assert plan.cold_open and plan.beats[0]["role"] == "hook" and plan.beats[0]["speaker"] == "boyd"
    story = [b for b in plan.beats if b["role"] != "hook"]
    assert story[0]["speaker"] == "other" and "positive for" in story[0]["text"]
    assert any("Drugs" in b["text"] for b in story)


def test_a_question_the_cold_open_hook_answers_may_end_the_short():
    case, words, speakers = _case()
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(STORY, HOOK, errors))
    assert plan.ok, plan.refusal
    assert plan.cold_open
    assert plan.beats[-1]["text"] == "How long do I have to be gone from my kids?"


def test_without_a_cold_open_a_question_ending_is_still_trimmed():
    """Negative control: the story starts on the hook (no cold open), so the
    question is not a loop into a cold open and is trimmed as before."""
    case, words, speakers = _case()
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(STORY[4:], HOOK, errors))
    assert plan.ok, plan.refusal
    assert not plan.cold_open
    assert not plan.beats[-1]["text"].endswith("?")


def test_boyds_own_question_never_ends_the_short_even_with_a_cold_open():
    lines = list(LINES)
    lines[10] = ("boyd", "How long do you think you can keep doing this to your kids?")
    case, words, speakers = _case(lines)
    story = STORY[:-1] + [lines[10][1]]
    errors: list[str] = []
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=_chooser(story, HOOK, errors))
    assert plan.ok, plan.refusal
    assert plan.cold_open and not plan.beats[-1]["text"].endswith("?")


def test_the_prompt_says_the_story_may_start_before_the_hook():
    assert "plays FIRST wherever it sits" in editor.EDIT_PROMPT
    assert "need not be Boyd" in editor.EDIT_PROMPT
    assert editor.EDIT_VERSION.startswith("brain-edit-2026-09-29-v20")
