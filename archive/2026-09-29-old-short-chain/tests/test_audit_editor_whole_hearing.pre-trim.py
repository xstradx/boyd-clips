"""Audit 2026-09-29: rules that still blinded the Short editor or refused
good material after the whole-hearing fix (1d663ee).

1. Lines outside the aligned region were hidden from the brain as "mumbled":
   short_align marked every word outside the ~95 s region aligned=False, and
   payoff_editor._mumbled read that as "not heard". On Of3WRJrWw0U:6925 that
   hid 126 of the 196 lines in the story lookback, including the catch
   ("So, what type of drugs?", "When's the last time you used meth?").
2. A dangling jail line ("... two years in state jail or") refused the whole
   case even though the banger's own catch is a complete ending (SPEC §2 test
   4); WQMMqJp9s0g:2456 was made ineligible at pick time this way.
3. refine.fit_to_limit defaulted to 58 s ("under YouTube's 60").
"""
from __future__ import annotations

from boydclips import payoff_editor as editor, refine, short_align
from boydclips.short_align import AWord


def _words(lines, t0=100.0, step=0.34, gap=0.9):
    words, speakers, starts = [], {}, []
    t = t0
    for spk, text in lines:
        starts.append(t)
        for tok in text.split():
            words.append(AWord(round(t, 3), tok, round(t + 0.25, 3)))
            speakers[len(words) - 1] = spk
            t += step
        t += gap
    return words, speakers, starts


# ------------------------------------------- 1. unmeasured lines reach the brain

CATCH = [("boyd", "So what type of drugs are you going to be positive for?"),
         ("defendant", "I'm on meth and fentanyl."),
         ("boyd", "When's the last time you used meth?")]


def _region_aligned(words, region):
    """What short_align.apply returns: words in `region` measured (and here all
    heard), every other word untouched."""
    idx = [i for i, w in enumerate(words) if region[0] <= w.t <= region[1]]
    matched = {i: (words[i].t, words[i].e, False) for i in idx}
    out, _summary = short_align.apply(words, idx, matched)
    return out


def test_words_outside_the_aligned_region_are_not_marked_unheard():
    words, _spk, starts = _words(CATCH + [("boyd", "You are going into custody today, this is why.")] * 3)
    region = (starts[3] - 0.1, words[-1].t + 1.0)
    out = _region_aligned(words, region)
    outside = [w for w in out if w.t < region[0]]
    inside = [w for w in out if w.t >= region[0]]
    assert outside and all(not w.measured for w in outside)
    assert inside and all(w.measured and w.aligned for w in inside)


def test_a_catch_outside_the_aligned_region_is_not_hidden_as_mumble():
    words, _spk, starts = _words(CATCH + [("boyd", "You are going into custody today, this is why.")] * 3)
    out = _region_aligned(words, (starts[3] - 0.1, words[-1].t + 1.0))
    case = {"start_s": 99.0, "end_s": out[-1].t + 2.0}
    lines = editor._banger_lines(case, out)
    heard_known = any(w.aligned for w in out)
    question = next(L for L in lines if L.text.startswith("When's the last time"))
    assert heard_known
    assert not editor._mumbled(question, out, heard_known)
    # negative control: inside the region, a line the aligner did not hear is mumble
    unheard = [AWord(w.t, w.w, w.e, False, measured=True) for w in out]
    unheard[-1] = AWord(out[-1].t, out[-1].w, out[-1].e, True)         # something was heard
    assert editor._mumbled(question, unheard, True)


def test_the_brain_brief_includes_the_catch_minutes_before_the_aligned_region():
    story = [("boyd", "Tell me why you tested positive on your last visit."),
             ("defendant", "Somebody put something in my drink at a party."),
             ("boyd", "Nobody puts meth in your drink by accident, ma'am."),
             ("defendant", "I swear I didn't know it was in there."),
             ("boyd", "You are extremely high today and you are going into custody."),
             ("boyd", "I am revoking your bond and you will stay in the county jail.")]
    filler = [("other", f"Condition number {i} is standard community supervision paperwork.") for i in range(30)]
    lines = CATCH + filler + story
    words, speakers, starts = _words(lines, gap=5.0)
    first = len(CATCH) + len(filler)
    region = (starts[first] - 95.0, words[-1].t + 5.0)      # pipeline: pre-plan start - 95 s
    out = _region_aligned(words, region)
    assert words[0].t < region[0] - 60                        # control: the catch is outside the region
    end_word = out[-1]
    case = {"start_s": 99.0, "end_s": end_word.t + 2.0,
            "banger": {"start_s": starts[first], "end_s": end_word.t + 0.8, "score": 8,
                       "flavour": "caught_lie", "why": "fixture",
                       "exchange": [t for _s, t in story],
                       "start_quote": " ".join(story[0][1].split()[:6]),
                       "end_quote": " ".join(story[-1][1].split()[-6:])}}
    seen = []

    def choose(rows, err):
        seen.append({r["text"] for r in rows})
        return {"strategy": {"viewer_question": "x", "why_they_stay": "x", "beats": []},
                "hook_line": -1, "keep": [], "reason": "y"}

    editor.plan_short(case, "fx:99", out, {}, speakers=speakers, choose=choose)
    assert seen and CATCH[2][1] in seen[0] and CATCH[0][1] in seen[0]


# ------------------------------- 2. a dangling jail line falls back to the catch

EXCHANGE = [("boyd", "So why did you stop reporting to your probation officer for five months?"),
            ("defendant", "I thought the office would call me back and I was working every single day."),
            ("boyd", "You thought they would call you, that is not how reporting works at all."),
            ("defendant", "My phone was stolen in March so I could not call anybody about it."),
            ("boyd", "I do not believe a word of that story and neither does anybody in this room.")]


def _dangling_case(sentence):
    lines = EXCHANGE + [("boyd", sentence)]
    words, speakers, starts = _words(lines)
    last = len(EXCHANGE) - 1
    end_word = [w for w in words if w.t < starts[last + 1]][-1]
    banger = {"start_s": starts[0], "end_s": end_word.t + 0.8, "score": 6, "flavour": "caught_lie",
              "why": "fixture", "exchange": [t for _s, t in EXCHANGE],
              "start_quote": " ".join(EXCHANGE[0][1].split()[:6]),
              "end_quote": " ".join(EXCHANGE[last][1].split()[-6:])}
    return {"start_s": 99.0, "end_s": words[-1].t + 2.0, "banger": banger}, words, speakers


def test_a_dangling_jail_line_ends_on_the_catch_instead_of_refusing_the_case():
    case, words, speakers = _dangling_case("I will sentence you to two years in state jail or")
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.anchor["kind"] == "catch"
    assert plan.beats[-1]["text"].startswith("I do not believe a word")
    assert "state jail or" not in plan.body_text
    # and at pick time the case stays eligible
    assert editor.viability(case, "fx:99", words, {})["ok"]


def test_a_complete_jail_line_is_still_the_ending():
    case, words, speakers = _dangling_case("I am revoking your probation and I sentence you to two years in state jail.")
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.anchor["kind"] == "sentence" and "two years in state jail" in plan.anchor["note"]


# -------------------------------------------------- 3. no 58 s default length

def test_fit_to_limit_has_no_58_second_default():
    assert refine.LIMIT_S == editor.MAX_S
    silences = [(k * 10.0 + 9.0, k * 10.0 + 10.0) for k in range(12)]
    segs = [(0.0, 89.0)]                                     # a 89 s refined plan
    out, notes = refine.fit_to_limit(segs, silences)
    assert out == [(0.0, 89.0)] and not notes
    # positive control: an explicit limit still trims to a real boundary
    out, notes = refine.fit_to_limit(segs, silences, limit=58.0)
    assert sum(b - a for a, b in out) <= 58.0 and notes
