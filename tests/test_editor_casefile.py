"""The Short editor cuts from the CASE FILE (2026-09-29).

The thumbnail side writes CASE_FILE.md (tools/package_case.py casefile()) from
the whole hearing: the story, the most shocking facts with times and verbatim
proof, Boyd's strongest lines ranked, what is on camera. The Short editor used
to build around one keyword-scored banger and opened the nurse Short
(Of3WRJrWw0U:6925) on "This is why you're going in custody." without "You are
extremely high today." until Nathan forced it with --hook.

Each change here fails on the v20 editor and passes on v21; every check has a
negative control.
"""
from __future__ import annotations

import pytest

from boydclips import momentrun, payoff_editor as editor
from boydclips.short_align import AWord

HOOK_A = "This is why you're going in custody."
HOOK_B = "You are extremely high today."
CATCH_Q = "And when you're drug tested today, what are you going to be positive for?"
ENDING = "I know this is going to help you, deputy take her into custody now."
STORY = [
    ("other", "Your honor, the plea agreement is two years of deferred adjudication.", 0.9),
    ("boyd", CATCH_Q, 0.9),
    ("defendant", "Drugs.", 0.9),
    ("boyd", "So, what type of drugs are we talking about?", 0.9),
    ("defendant", "Meth, I used it yesterday before court.", 0.9),
    ("boyd", "So, when's the last time you used meth?", 0.9),
    ("defendant", "Twenty four hours ago.", 0.9),
] + [("other", f"Condition number {i} is standard community supervision paperwork.", 0.9) for i in range(8)] + [
    ("boyd", HOOK_A, 0.1),                  # Boyd runs straight on: the same thought
    ("boyd", HOOK_B, 0.9),
    ("boyd", "If I let you walk out of here you are going to use more meth.", 0.9),
    ("defendant", "Couldn't you give me the benefit of the doubt?", 0.9),
    ("boyd", ENDING, 0.9),
]
KEEP = [STORY[k][1] for k in range(1, 7)] + [STORY[k][1] for k in range(-3, 0)]


def build(script=STORY, t0=100.0, step=0.34):
    """Words, speakers and each line's (start, end) for a (speaker, text, gap_after) script."""
    words, speakers, spans = [], {}, []
    t = t0
    for spk, text, gap in script:
        start = t
        for tok in text.split():
            words.append(AWord(round(t, 3), tok, round(t + 0.25, 3)))
            speakers[len(words) - 1] = spk
            t += step
        spans.append((start, words[-1].e))
        t += gap
    return words, speakers, spans


def banger_case(script=STORY):
    words, speakers, spans = build(script)
    h = next(i for i, row in enumerate(script) if row[1] == HOOK_A)
    banger = {"start_s": spans[h][0], "end_s": spans[-1][1] + 0.8, "score": 8,
              "flavour": "consequence_on_camera", "why": "fixture",
              "exchange": [row[1] for row in script[h:]],
              "start_quote": "This is why you're going in custody",
              "end_quote": " ".join(ENDING.split()[-6:])}
    return {"start_s": 99.0, "end_s": words[-1].t + 2.0, "banger": banger}, words, speakers, spans


def silences(words):
    return [[w.e, n.t] for w, n in zip(words, words[1:]) if n.t - w.e >= 0.06] + [[words[-1].e, words[-1].e + 3]]


def chooser(keep_texts, hook_text, hook_end_text=None, seen=None):
    def choose(rows, err):
        if seen is not None:
            seen.append(rows)
        n = {r["text"]: r["n"] for r in rows}
        out = {"strategy": {"viewer_question": "why custody?", "why_they_stay": "x", "beats": []},
               "hook_line": n[hook_text], "keep": [n[t] for t in keep_texts], "reason": "y"}
        if hook_end_text is not None:
            out["hook_end"] = n[hook_end_text]
        return out
    return choose


def case_file(spans, script=STORY, strongest_quote=f"{HOOK_A} {HOOK_B}", strongest_at=None):
    """A CASE_FILE.md in package_case's shape, its times taken from the fixture."""
    h = next(i for i, row in enumerate(script) if row[1] == HOOK_A)
    c = next(i for i, row in enumerate(script) if row[1] == CATCH_Q)
    at = spans[h][0] if strongest_at is None else strongest_at
    return f"""# CASE FILE - fx:99

## 1. The story

She admits meth the day before her plea; Boyd takes her into custody.

## 2. The 5 most shocking facts (verbatim)

1. **Boyd calls it - {spans[h][0]:.1f}-{spans[h + 1][1]:.1f}.**
   "{HOOK_A} {HOOK_B}"
2. **The admission, dragged out - {spans[c][0]:.1f}-{spans[c + 5][1]:.1f}.**
   Boyd: "{CATCH_Q}" ... Defendant: "Twenty four hours ago."

## 3. What we SEE

- A deputy steps in behind her.

## 4. Boyd's strongest reactions

1. {at:.1f} "{strongest_quote}" - the whole video in one line.
2. {spans[c][0]:.1f} "{CATCH_Q}"
"""


# ------------------------------------------------ 1. the hook is a complete thought

@pytest.mark.parametrize("measured", [False, True])
def test_a_hook_boyd_runs_straight_on_from_opens_with_both_sentences(measured):
    """The nurse miss: the brain named "This is why you're going in custody."
    and the cold open cut "You are extremely high today.", said 0.2 s later."""
    case, words, speakers, _spans = banger_case()
    cfg = {"verified_audio_silences": silences(words)} if measured else {}
    plan = editor.plan_short(case, "fx:99", words, cfg, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert plan.ok, plan.refusal
    assert plan.cold_open["text"] == f"{HOOK_A} {HOOK_B}"
    assert [b["text"] for b in plan.beats[:2]] == [HOOK_A, HOOK_B]
    assert [b["role"] for b in plan.beats[:3]] == ["hook", "hook", "opener"]
    assert plan.story["hook_line"] == f"{HOOK_A} {HOOK_B}"
    n_hook = len(HOOK_A.split()) + len(HOOK_B.split())
    assert " ".join(w["w"] for w in plan.word_stream[:n_hook]) == f"{HOOK_A} {HOOK_B}"
    editor.verify_banger(plan, words, case, cfg)                       # the one reorder still verifies


@pytest.mark.parametrize("change", ["pause", "other_speaker", "all_right", "long"])
def test_a_new_thought_after_the_hook_is_not_pulled_into_it(change):
    script = list(STORY)
    h = next(i for i, row in enumerate(script) if row[1] == HOOK_A)
    if change == "pause":                                              # 1.0 s: Boyd stopped
        script[h] = ("boyd", HOOK_A, 0.9)
    elif change == "other_speaker":                                    # the defendant answers
        script[h + 1] = ("defendant", HOOK_B, 0.9)
    elif change == "all_right":                                        # "All right." starts a new thought
        script.insert(h + 1, ("boyd", "All right.", 0.1))
    else:                                                              # a run-on past one breath
        script[h + 1] = ("boyd", "You are extremely high today and you have been high at every single "
                                 "hearing this whole year in my court.", 0.9)
    case, words, speakers, _ = banger_case(script)
    lines = editor._banger_lines(case, words, speakers)
    k = next(i for i, ln in enumerate(lines) if ln.text == HOOK_A)
    assert editor._complete_hook(lines, [k], speakers, words) == [k]
    # positive control on the same helper: the unchanged script completes
    case0, words0, speakers0, _ = banger_case()
    lines0 = editor._banger_lines(case0, words0, speakers0)
    k0 = next(i for i, ln in enumerate(lines0) if ln.text == HOOK_A)
    assert editor._complete_hook(lines0, [k0], speakers0, words0) == [k0, k0 + 1]


def test_the_brains_hook_end_closes_the_hook_but_a_wild_one_is_ignored():
    script = list(STORY)
    h = next(i for i, row in enumerate(script) if row[1] == HOOK_A)
    script[h] = ("boyd", HOOK_A, 0.6)                                  # 0.7 s: code alone would stop
    case, words, speakers, _ = banger_case(script)
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=chooser(KEEP, HOOK_A, hook_end_text=HOOK_B))
    assert plan.ok, plan.refusal
    assert plan.cold_open["text"] == f"{HOOK_A} {HOOK_B}"
    alone = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert alone.ok and alone.cold_open["text"] == HOOK_A              # control: no hook_end, no pause rule
    # a hook_end on the defendant's plea two lines on is not a hook
    wild = editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                             choose=chooser(KEEP, HOOK_A, hook_end_text="Couldn't you give me the benefit of the doubt?"))
    assert wild.ok, wild.refusal
    assert wild.cold_open["text"] == HOOK_A
    note = next(n for n in wild.notes if n.startswith("Edit:"))
    assert "hook_end" in note and "ignored (it changes speaker)" in note


def test_the_schema_asks_for_hook_end():
    assert "hook_end" in editor.EDIT_SCHEMA["required"]
    assert editor.EDIT_SCHEMA["properties"]["hook_end"] == {"type": "integer"}


# ------------------------------------------------ 2. the brain sees the case file

def test_rows_carry_the_case_files_citations_grounded_in_the_transcript():
    case, words, speakers, spans = banger_case()
    case["case_file"] = case_file(spans)
    seen: list = []
    editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A, seen=seen))
    rows = {r["text"]: r for r in seen[0]}
    assert "Boyd's strongest line 1" in rows[HOOK_A]["case_file"] and "shocking fact 1" in rows[HOOK_A]["case_file"]
    assert "Boyd's strongest line 1" in rows[HOOK_B]["case_file"]
    assert "shocking fact 2" in rows[CATCH_Q]["case_file"] and "Boyd's strongest line 2" in rows[CATCH_Q]["case_file"]
    assert "shocking fact 2" in rows["Twenty four hours ago."]["case_file"]
    assert "case_file" not in rows[STORY[9][1]]                        # paperwork is not cited
    # negative control: no case file, no tags
    del case["case_file"]
    seen.clear()
    editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A, seen=seen))
    assert not any("case_file" in r for r in seen[0])


def test_a_case_file_line_that_is_not_where_it_says_is_not_cited():
    """The transcript is the ground truth: a quote cited ~50 s from where it
    was said is not tagged there."""
    case, words, speakers, spans = banger_case()
    wrong = spans[1][0]                                                 # the catch, ~50 s before the hook
    assert spans[15][0] - wrong > 30
    case["case_file"] = f"""## The 5 most shocking facts
1. **Boyd calls it - {wrong:.1f}-{wrong + 3:.1f}.** "{HOOK_A} {HOOK_B}"

## Boyd's strongest reactions
1. "{HOOK_A} {HOOK_B}" - no time given
"""
    seen: list = []
    editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A, seen=seen))
    rows = {r["text"]: r for r in seen[0]}
    assert "shocking fact 1" not in rows[HOOK_A].get("case_file", "")
    assert "Boyd's strongest line 1" in rows[HOOK_A]["case_file"]      # found anywhere: a long quote, no time


def test_the_payload_puts_the_case_file_first_and_the_examples_last():
    case = {"banger": {"flavour": "consequence_on_camera", "why": "w", "exchange": ["x"]},
            "case_file": "## Boyd's strongest reactions\n1. 7804 \"What the fuck is this.\""}
    rows = [{"n": 1, "speaker": "boyd", "seconds": 1.0, "text": "hi"}]
    payload = editor.edit_payload(case, rows, ["EXAMPLE 1"], "too short")
    assert list(payload) == ["case_file", "moment", "audience_evidence", "lines", "examples",
                             "previous_cut_rejected_because"]
    assert "fuck" not in payload["case_file"] and "What the" in payload["case_file"]   # censored like the rows
    assert payload["lines"] is rows and payload["moment"]["flavour"] == "consequence_on_camera"
    no_file = editor.edit_payload({"banger": case["banger"]}, rows, ["EXAMPLE 1"])
    assert list(no_file) == ["moment", "audience_evidence", "lines", "examples"]


def test_the_prompt_cuts_from_the_case_file_and_keeps_examples_as_evidence_only():
    p = editor.EDIT_PROMPT
    assert editor.EDIT_VERSION != "brain-edit-2026-09-29-v20-storybeforehook"
    assert "`case_file`" in p and "Cut from that" in p
    assert "verified visual moment" in p and "whole thought" in " ".join(p.split()) and "surrounding dialogue" in p
    assert "You are extremely high today" not in p and "nurse Short" not in p
    assert "KEEPS THE CATCH" in p and "KEEPS THE CONSEQUENCE" in p and "loops into the hook" in p
    # the rival examples come after everything that decides the cut, as evidence only
    assert p.index("`examples`") > p.index("`case_file`") > -1
    assert p.index("`examples`") > p.index("hook_line:")
    assert "NOT a template" in p and "not the model to copy" in p
    assert not p.startswith("You cut a YouTube Short from Judge Boyd's courtroom livestream.\n\n`examples`")


# ------------------------------------------------ 3. no banger: the case file anchors

def moment_case(script=STORY):
    words, speakers, spans = build(script)
    judged = {"_c": {"video_id": "fx", "start_s": 99.0}, "is_boyd": True, "safe_to_publish": True,
              "clip_start_offset_s": 0.0, "clip_end_offset_s": words[-1].t + 2.0 - 99.0,
              "hook_quote": HOOK_A, "why": "high in court", "out_of_pocket": 8}
    case = momentrun.moment_to_case(judged)
    assert "banger" not in case                                         # the moment route has none
    return case, words, speakers, spans


def test_a_moment_with_no_banger_is_anchored_on_the_case_files_strongest_line():
    case, words, speakers, spans = moment_case()
    refused = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert not refused.ok and "no banger" in refused.refusal           # control: no case file, no Short
    case["case_file"] = case_file(spans)
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert plan.ok, plan.refusal
    assert plan.banger["source"] == "case_file" and plan.banger["case_file_item"] == "Boyd's strongest line 1"
    assert plan.banger["flavour"] == "consequence_on_camera"           # "in custody"
    assert abs(plan.banger["start_s"] - spans[15][0]) < 0.05
    assert plan.cold_open["text"] == f"{HOOK_A} {HOOK_B}"
    assert any("case file's Boyd's strongest line 1" in n for n in plan.notes)
    assert "case file's Boyd's strongest line 1" in editor.describe(plan)
    # the transcript-only pre-plan (pipeline step 1) is not refused either
    pre = editor.plan_short(case, "fx:99", words, {}, brain_trims=True)
    assert pre.ok, pre.refusal


def test_the_anchor_skips_a_case_file_line_the_transcript_does_not_have():
    case, words, speakers, spans = moment_case()
    case["case_file"] = case_file(spans, strongest_quote="You lied to this court about every single thing")
    anchor = editor.case_file_banger(case, words, speakers)
    assert anchor["case_file_item"] == "Boyd's strongest line 2"       # line 1 is not in the hearing
    assert anchor["start_quote"].startswith("And when you're drug tested")
    # nothing in the case file is in the hearing: a refusal that says so, not a guess
    case["case_file"] = "## Boyd's strongest reactions\n1. 7000 \"Nothing like this was ever said in here\""
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert not plan.ok and "case file" in plan.refusal


def test_a_banger_stays_the_anchor_when_the_case_has_one():
    case, words, speakers, spans = banger_case()
    case["case_file"] = case_file(spans)
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=chooser(KEEP, HOOK_A))
    assert plan.ok and "source" not in plan.banger and plan.banger["score"] == 8


# ------------------------------------------------ the parser reads both real layouts

NURSE_STYLE = """## 2. The 5 most shocking facts (verbatim, both transcripts agree unless noted)

1. **Boyd calls it on the record's edge - 7804.1-7807.2.**
   "This is why you're going in custody. You are extremely high today."
2. **She's jailed to stop her using - 7808-7817.**
   "And if I allow you to walk out of here, what's going to end up happening is you're
   going to use more meth."

Runner-up: the minors conditions.

## 4. Boyd's strongest reactions

1. 7804-7807 "This is why you're going in custody. You are extremely high today." - the
   whole video in one line.
2. 7606-7652 the slow drug-test squeeze, "And what else?" / "So, what type of drugs?"
"""
HANDCUFF_STYLE = """## The 5 most shocking facts (with proof)

| # | Fact | Time | Verbatim proof |
|---|---|---|---|
| 1 | Handcuffed mid-hearing, right after the "10 years" line | 6761.2-6765.3 | "Deputy Laura could you do me a favor could you place the handcuffs on him please" |
| 2 | Tested positive for cocaine and meth | 6653-6662 | "testing positive for cocaine and meth" |

## Boyd's strongest reactions (ranked)

1. 6761.2: "Deputy Laura could you do me a favor could you place the handcuffs on him please" (calm)
2. 6721.5: "why are you doing nothing on this probation in this court other than using drugs" (f_6722)
"""


def test_the_parser_reads_numbered_items_and_table_rows_strongest_first():
    items = editor.case_file_items(NURSE_STYLE)
    assert [(i["kind"], i["rank"]) for i in items] == [
        ("Boyd's strongest line", 1), ("Boyd's strongest line", 2), ("shocking fact", 1), ("shocking fact", 2)]
    assert "whole video in one line" in items[0]["text"]                # continuation lines join the item
    assert "use more meth" in items[3]["text"] and "Runner-up" not in items[3]["text"]
    assert editor._cf_quotes(items[2]["text"]) == ["This is why you're going in custody. You are extremely high today."]
    assert editor._cf_times(items[2]["text"], 7000, 7900) == [7804.1, 7807.2]
    rows = editor.case_file_items(HANDCUFF_STYLE)
    assert [(i["kind"], i["rank"]) for i in rows] == [
        ("Boyd's strongest line", 1), ("Boyd's strongest line", 2), ("shocking fact", 1), ("shocking fact", 2)]
    assert editor._cf_quotes(rows[2]["text"]) == [
        "Deputy Laura could you do me a favor could you place the handcuffs on him please"]   # "10 years" < 3 words
    assert editor._cf_times(rows[0]["text"], 6500, 7100) == [6761.2]    # f_6722 is a frame file, not a time
    assert editor._cf_times(rows[1]["text"], 6500, 7100) == [6721.5]
    assert editor.case_file_items("# Just a story\nNo ranked sections here.") == []


# ------------------------------------------------ the ruling minutes later reaches the brain

RULING = "I don't know what people don't understand when I say no contact."


def test_boyds_ruling_17_minutes_after_the_moment_reaches_the_brain(monkeypatch):
    """P12xYrfnaeU:2236 (2026-09-29): Boyd's strongest line was the ruling ~17 min after
    the moment, past the old opener + 480 s reach; the brain only had a lawyer to open on."""
    script = STORY[:-1] + [("other", "Nothing further from the state, Judge.", 1000.0),
                           ("boyd", RULING, 0.9), ("boyd", ENDING, 0.9)]
    case, words, speakers, spans = banger_case(script)
    r = next(i for i, row in enumerate(script) if row[1] == RULING)
    case["case_file"] = (f"# CASE FILE\n\n## Boyd's strongest reactions\n\n1. {spans[r][0]:.1f} \"{RULING}\"\n")
    seen = []
    editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                      choose=chooser(KEEP[:-1], HOOK_A, seen=seen))
    assert seen and any(row["text"] == RULING for row in seen[0])
    ruling_row = next(row for row in seen[0] if row["text"] == RULING)
    assert "Boyd's strongest line 1" in ruling_row.get("case_file", "")
    # control: at the old reach the ruling never reached the brain
    monkeypatch.setitem(editor.BANGER_DEFAULTS, "story_lookahead_s", 480.0)
    seen.clear()
    editor.plan_short(case, "fx:99", words, {}, speakers=speakers,
                      choose=chooser(KEEP[:-1], HOOK_A, seen=seen))
    assert seen and not any(row["text"] == RULING for row in seen[0])
