"""The hook plays first (Nathan 2026-09-29): "the crow bar one the hook needs
to be stronger for example it should start with her saying why are you going to
a church thinking its okay to break in with a crowbar ... all of the shorts need
a really strong hook or people instantly swipe away".

The brain names hook_line; the Short opens on it - on the spot when the story
already starts there (or within its first 3 s), else as a cold open followed by
the story in order. A cold open as the FIRST segments is the one reordering the
verifier accepts. Each check has a positive and a negative control.
"""
from __future__ import annotations

import copy

import pytest

from boydclips import layout, payoff_editor as editor, render
from boydclips.render import Segment
from boydclips.short_align import AWord

HOOK = "So why are you going to a church and thinking it's okay to use a crowbar to go in?"
SCRIPT = [
    ("boyd", "Good morning, we are here on the motion to revoke your probation today."),
    ("boyd", "Tell me what happened at the church on Sunday night after they closed."),
    ("other", "Judge, the allegation is that he used a crowbar to get into the pantry."),
    ("defendant", "I just went over there to get something to eat because I was hungry."),
    ("boyd", "They have a food pantry that gives food away on certain days of the week."),
    ("defendant", "Yes ma'am, but it was closed that night and I did not have anything."),
    ("boyd", HOOK),
    ("defendant", "In order to get something to eat, that was it, to get something to eat."),
    ("boyd", "No, you used a crowbar, and it does not matter that it is a church."),
    ("boyd", "I am revoking your probation and I sentence you to two years in state jail."),
]


def script_case(lines=SCRIPT, first=1, last=8, t0=100.0, step=0.34, gap=0.9):
    words, speakers, starts = [], {}, []
    t = t0
    for spk, text in lines:
        starts.append(t)
        for tok in text.split():
            words.append(AWord(round(t, 3), tok, round(t + 0.25, 3)))
            speakers[len(words) - 1] = spk
            t += step
        t += gap
    end_word = [w for w in words if w.t < starts[last + 1]][-1]
    banger = {"start_s": starts[first], "end_s": end_word.t + 0.8, "score": 8, "flavour": "caught_lie",
              "why": "fixture", "exchange": [text for _s, text in lines[first:last + 1]],
              "start_quote": " ".join(lines[first][1].split()[:6]),
              "end_quote": " ".join(lines[last][1].split()[-6:])}
    return {"start_s": 99.0, "end_s": words[-1].t + 2.0, "banger": banger}, words, speakers


def silences(words):
    """Every gap between words as measured silence (the audio-fitted path)."""
    return [[w.e, n.t] for w, n in zip(words, words[1:]) if n.t - w.e >= 0.06] + [[words[-1].e, words[-1].e + 3]]


def chooser(keep_texts, hook_text, log=None):
    def choose(rows, err):
        if log is not None:
            log.append(err)
        n = {r["text"]: r["n"] for r in rows}
        return {"strategy": {"viewer_question": "why a crowbar?", "why_they_stay": "x", "beats": []},
                "hook_line": n[hook_text], "keep": [n[t] for t in keep_texts], "reason": "y"}
    return choose


STORY = [SCRIPT[k][1] for k in (1, 2, 3, 4, 5, 7, 8, 9)]


# ---------------------------------------------------------------- cold open

@pytest.mark.parametrize("measured", [False, True])
def test_a_late_hook_plays_first_as_a_cold_open_then_the_story_in_order(measured):
    case, words, speakers = script_case()
    cfg = {"verified_audio_silences": silences(words)} if measured else {}
    plan = editor.plan_short(case, "fx:100", words, cfg, speakers=speakers, choose=chooser(STORY, HOOK))
    assert plan.ok, plan.refusal
    assert plan.cold_open and not plan.cold_open["repeated"]
    assert plan.beats[0]["role"] == "hook" and plan.beats[0]["text"] == HOOK and plan.beats[0]["speaker"] == "boyd"
    assert plan.beats[1]["text"].startswith("Tell me what happened")         # then the story from its start
    hook_start = next(w.t for w in words if w.w == "So")
    assert abs(plan.segments[0].start_s - hook_start) < 0.2                   # the Short starts on the hook
    n = plan.cold_open["n_segments"]
    story = [s.start_s for s in plan.segments[n:]]
    assert story == sorted(story) and plan.segments[n].start_s < plan.segments[0].start_s
    assert editor.verify_banger(plan, words, case, cfg) is not None           # the one reorder verifies
    assert any(c["reason"].startswith("cold open") for c in plan.interior_cuts)
    # the hook is not played twice
    assert sum(1 for b in plan.beats if b["text"] == HOOK) == 1
    # captions, speakers, mutes and punch-ins follow the played order
    ts = [w["t"] for w in plan.word_stream]
    assert ts == sorted(ts)
    assert " ".join(w["w"] for w in plan.word_stream[:len(HOOK.split())]) == HOOK
    assert all(w["speaker"] == "boyd" for w in plan.word_stream[:len(HOOK.split())])
    hook_words = len(HOOK.split())
    assert hook_words in editor.caption_hard_breaks(plan, plan.word_stream, cfg)   # no card runs across the jump
    crowbar = next(w for w in words if w.w == "crowbar" and w.t > hook_start)
    (a, _b), = render.map_spans_to_timeline([(crowbar.t, crowbar.e)], plan.segments)
    assert a < plan.cold_open["end_s"] - plan.cold_open["start_s"] + 0.5      # a mute there lands in the cold open
    focus, punch = layout.banger_punch_plan(plan.as_dict(), {"punch_ins": {"enabled": True}})
    assert len(focus) == len(plan.segments)
    assert plan.story["hook_line"] == HOOK
    assert "cold open" in editor.describe(plan)


def test_a_cold_open_hook_is_never_replayed_where_it_was_said():
    # Studio retention 2026-10-07: every Short that replayed its cold open lost
    # the most viewers of the video in the 5 s after the replay.
    case, words, speakers = script_case()
    keep = STORY[:5] + [HOOK] + STORY[5:]                                     # the brain kept the hook in the story too
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=chooser(keep, HOOK))
    assert plan.ok, plan.refusal
    assert plan.cold_open and not plan.cold_open["repeated"]
    assert [b["text"] for b in plan.beats].count(HOOK) == 1                  # cold open only
    editor.verify_banger(plan, words, case)
    bad = copy.deepcopy(plan)                                                 # negative: a replay smuggled in
    n = bad.cold_open["n_segments"]
    bad.segments.append(copy.deepcopy(bad.segments[0]))
    bad.segments[n:] = sorted(bad.segments[n:], key=lambda s: s.start_s)
    with pytest.raises(editor.ShortPlanError):
        editor.verify_banger(bad, words, case)


def test_a_hook_where_the_story_starts_opens_the_short_with_no_reorder():
    lines = SCRIPT[:6] + [("boyd", "All right.")] + SCRIPT[6:]
    case, words, speakers = script_case(lines, 1, 9)
    keep = ["All right.", HOOK] + STORY[5:]
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=chooser(keep, HOOK))
    assert plan.ok, plan.refusal
    assert not plan.cold_open                                                  # the setup (< 3 s) is dropped
    assert plan.beats[0]["text"] == HOOK and "All right." not in [b["text"] for b in plan.beats]
    starts = [s.start_s for s in plan.segments]
    assert starts == sorted(starts)


# ---------------------------------------------------------------- the verifier

def _cold_plan():
    case, words, speakers = script_case()
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=chooser(STORY, HOOK))
    assert plan.ok, plan.refusal
    return plan, words, case


def test_only_the_first_segments_may_be_out_of_order():
    plan, words, case = _cold_plan()
    editor.verify_banger(plan, words, case)                                     # positive control
    n = plan.cold_open["n_segments"]
    cold, story = plan.segments[:n], plan.segments[n:]
    assert len(story) >= 2

    second = copy.deepcopy(plan)                                               # a second reorder
    second.segments = cold + story + [story[0]]
    with pytest.raises(editor.ShortPlanError, match="2 times - only the cold open"):
        editor.verify_banger(second, words, case)

    late = copy.deepcopy(plan)                                                 # the hook moved off the front
    late.segments = [story[0]] + cold + story[1:]
    with pytest.raises(editor.ShortPlanError, match="cold open"):
        editor.verify_banger(late, words, case)

    undeclared = copy.deepcopy(plan)                                           # reorder with no cold open
    undeclared.cold_open = {}
    with pytest.raises(editor.ShortPlanError, match="reorder"):
        editor.verify_banger(undeclared, words, case)

    long = copy.deepcopy(plan)                                                 # a "cold open" that is the story
    long.cold_open = dict(plan.cold_open, n_segments=n + 1)
    long.segments = [Segment(story[-1].start_s, story[-1].end_s)] + story[:-1]
    with pytest.raises(editor.ShortPlanError):
        editor.verify_banger(long, words, case)


# ---------------------------------------------------------------- the hook check

@pytest.mark.parametrize("text", [
    "Good morning, we are here on the motion to revoke your probation today.",   # greeting / paperwork
    "All right.",                                                                  # filler
    "Please call the office.",                                                     # reporting instructions
    "No.",                                                                         # too short / acknowledgment
])
def test_a_filler_opening_is_not_a_hook(text):
    lines = [("boyd", text)] + SCRIPT[1:]
    case, words, speakers = script_case(lines)
    lns = editor._banger_lines(case, words, speakers)
    assert editor.hook_problem([lns[0]], speakers)


def test_any_known_source_speaker_can_carry_a_hook_but_unknown_labels_cannot():
    """The brain picks the hook; code does not second-guess it with a word
    list (its "act" vocabulary had to be patched per case)."""
    case, words, speakers = script_case()
    lns = editor._banger_lines(case, words, speakers)
    by_text = {ln.text: ln for ln in lns}
    assert editor.hook_problem([by_text[HOOK]], speakers) is None
    assert editor.hook_problem([by_text[SCRIPT[1][1]]], speakers) is None
    assert editor.hook_problem([by_text[SCRIPT[2][1]]], speakers) is None
    assert editor.hook_problem([by_text[SCRIPT[3][1]]], speakers) is None
    unknown = {i: "unknown" for i in speakers}
    assert "unknown source speaker" in editor.hook_problem([by_text[HOOK]], unknown)


def test_the_brain_repicks_when_its_hook_is_filler():
    case, words, speakers = script_case()
    log: list[str] = []
    hooks = iter([SCRIPT[0][1], SCRIPT[0][1], HOOK])

    def choose(rows, err):
        return chooser(STORY, next(hooks), log)(rows, err)

    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=choose)
    assert plan.ok, plan.refusal
    assert log[0] == "" and "filler or paperwork" in log[1]
    assert "filler or paperwork" in log[2]
    assert plan.beats[0]["text"] == HOOK


@pytest.mark.parametrize("hook_speaker", ["boyd", "defendant", "other"])
def test_any_speaker_hook_keeps_source_identity_whole_line_and_story_order(hook_speaker):
    script = [(hook_speaker if text == HOOK else speaker, text) for speaker, text in SCRIPT]
    case, words, speakers = script_case(script)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=chooser(STORY, HOOK))
    assert plan.ok, plan.refusal
    assert plan.beats[0]["text"] == HOOK and plan.beats[0]["speaker"] == hook_speaker
    assert plan.cold_open
    n = plan.cold_open["n_segments"]
    after_hook = plan.segments[n:]
    assert [s.start_s for s in after_hook] == sorted(s.start_s for s in after_hook)
    assert editor.verify_banger(plan, words, case, {}) is not None
    invalid = copy.deepcopy(plan)
    invalid.cold_open = {}  # Other-speaker permission does not authorize undeclared chronology changes.
    with pytest.raises(editor.ShortPlanError, match="reorder"):
        editor.verify_banger(invalid, words, case, {})


def test_rule_fallback_preserves_a_known_other_speaker_opener():
    case, words, speakers = script_case(first=2)
    case["banger"]["flavour"] = "visible_foolery"  # This flavour starts on the selected source exchange.
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.beats[0]["speaker"] == "other" and plan.beats[0]["text"] == SCRIPT[2][1]
    assert editor.verify_banger(plan, words, case, {}) is not None


def test_a_brain_that_keeps_picking_filler_falls_back_with_the_reason():
    case, words, speakers = script_case()
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers,
                             choose=chooser(STORY, SCRIPT[0][1]))
    assert plan.ok, plan.refusal
    note = next(n for n in plan.notes if n.startswith("Edit:"))
    assert "rule cut (brain cut rejected" in note and "filler or paperwork" in note
    assert not plan.cold_open


def test_the_prompt_and_schema_ask_for_the_hook():
    assert "hook_line" in editor.EDIT_SCHEMA["required"]
    assert "hook_line" in editor.EDIT_PROMPT and "OPENS on this line" in editor.EDIT_PROMPT


def test_the_hook_opens_on_its_first_real_word_not_all_right():
    """h0UH9b8ymco:2000: the brain's hook was 'all right diabetes the last time
    I checked ...' (unpunctuated captions); the Short opens on 'diabetes'."""
    lines = list(SCRIPT)
    lines[6] = ("boyd", "All right so why did you use a crowbar to go in?")
    case, words, speakers = script_case(lines)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers,
                             choose=chooser(STORY, lines[6][1]))
    assert plan.ok, plan.refusal
    assert plan.beats[0]["role"] == "hook" and plan.beats[0]["text"] == "so why did you use a crowbar to go in?"
    assert plan.word_stream[0]["w"] == "so"
    first = next(w for w in words if w.w == "so")
    assert abs(plan.segments[0].start_s - first.t) < 0.1


# ------------------------------------------------ the brain sees the whole hearing

def test_a_catch_minutes_before_the_moment_reaches_the_brain():
    """Of3WRJrWw0U:6925 (2026-09-29): the brain saw 90 s back, so the "Drugs."
    exchange 3 minutes before the custody explanation never reached it and the
    Short shipped at 19 s. Nathan: "why was it so short"."""
    catch = ("boyd", "So what are you going to be positive for today when we test you?")
    filler = [("other", f"Condition number {i} is standard community supervision paperwork.") for i in range(40)]
    lines = [catch] + filler + SCRIPT[1:]
    case, words, speakers = script_case(lines, first=len(lines) - 9, last=len(lines) - 2, gap=5.0)
    case["start_s"] = 90.0
    seen = []

    def choose(rows, err):
        seen.append({r["text"] for r in rows})
        n = {r["text"]: r["n"] for r in rows}
        return {"strategy": {"viewer_question": "x", "why_they_stay": "x", "beats": []},
                "hook_line": n[HOOK], "keep": [n[t] for t in STORY], "reason": "y"}
    t_catch = words[0].t
    t_moment = case["banger"]["start_s"]
    assert t_moment - t_catch > 180                      # control: the catch is > 3 min before
    editor.plan_short(case, "fx:90", words, {}, speakers=speakers, choose=choose)
    assert seen and catch[1] in seen[0]


def test_the_prompt_tells_the_brain_to_keep_the_catch():
    assert "Read the WHOLE hearing" in editor.EDIT_PROMPT
    assert "second exchange" not in editor.EDIT_PROMPT
