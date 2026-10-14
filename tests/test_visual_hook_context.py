"""Visual observations may inform a hook without creating dialogue or bypassing source guards."""
from pathlib import Path
import sys

import pytest

from boydclips import payoff_editor as editor
from boydclips.short_align import AWord

LAW = "I'm telling you, that's the law."
REPLY = "I did not know and the people working there did not know."
SUMMARY = "You struck a person who was just trying to do their job."
SCRIPT = [
    (100.0, 104.5, "boyd", "Tell me why you ignored the directions you were given that day."),
    (106.0, 109.0, "defendant", "I only wanted to vote and go home."),
    (110.0, 110.86, "boyd", LAW),
    (111.1, 115.0, "defendant", REPLY),
    (115.8, 120.0, "boyd", "Let me tell you what it says here in the police report."),
    (122.0, 127.0, "boyd", SUMMARY),
    (132.0, 137.0, "defendant", "I signed that statement but I want you to hear my explanation."),
    (142.0, 148.0, "boyd", "I am ordering two years of deferred adjudication and a five hundred dollar fine."),
]


def fixture(tmp_path):
    words, speakers = [], {}
    for a, b, speaker, sentence in SCRIPT:
        tokens = sentence.split()
        step = (b - a) / len(tokens)
        for i, token in enumerate(tokens):
            speakers[len(words)] = speaker
            words.append(AWord(a + i * step, token, a + (i + 1) * step))
    evidence = tmp_path / "reviewed frame.jpg"
    evidence.write_bytes(b"fixture marker; only file existence is tested here")
    case = {"video_id": "fx", "start_s": 99.0, "end_s": 150.0,
            "banger": {"start_s": 122.0, "end_s": 148.0, "score": 8, "flavour": "other",
                       "why": "existing dialogue candidate", "exchange": [SUMMARY],
                       "start_quote": SUMMARY, "end_quote": SCRIPT[-1][3]}}
    case["case_file"] = visual_file(evidence)
    return case, words, speakers, evidence


def visual_file(evidence, *, source="fx", span="109.9-120.2", quote=LAW):
    return f'''# Case file
Source: `{source}`, source seconds.

## Verified visual moments
1. **{span}: argument and visible reaction.**
   - Transcript: "{quote}" at110.0-110.86.
   - Visible action: a person approaches and places a hand on the speaker's arm.
   - Evidence frame: [Reviewed frame](<{evidence.as_posix()}>).
   - No arrest or motive is established.

## The story
The defendant disputes the report and receives deferred adjudication.
'''


def choose(rows, _error, *, early=True):
    n = {row["text"]: row["n"] for row in rows}
    return {"strategy": {"viewer_question": "What happens when he disputes the rule?", "beats": [],
                         "why_they_stay": "The reply and visible interaction change the exchange."},
            "hook_line": n[LAW], "hook_end": n[REPLY],
            "keep": [n[text] for _a, _b, _s, text in SCRIPT if early or text not in (SCRIPT[0][3], SCRIPT[1][3])],
            "reason": "Keep the documented interaction with its dialogue."}


def test_numbered_visual_item_keeps_nested_evidence_and_transcript_context(tmp_path):
    case, words, speakers, _ = fixture(tmp_path)
    lines = editor._banger_lines(case, words, speakers)
    items = editor.case_file_items(case["case_file"])
    assert len(items) == 1 and "Evidence frame" in items[0]["text"]
    events = editor._verified_visual_events(case["case_file"], lines, "fx:99")
    assert len(events) == 1
    assert events[0]["lines"] == [2, 3, 4] and events[0]["quoted_lines"] == [2]
    cited = editor._case_file_citations(case["case_file"], lines, "fx:99")
    assert cited[3] == ["verified visual moment 1"]  # reply/context is visible to the editor too
    anchor = editor.case_file_banger(case, words, speakers, "fx:99")
    assert anchor["case_file_item"] == "verified visual moment 1" and anchor["start_s"] == 110.0
    assert anchor["exchange"] == [LAW]  # visual description never becomes spoken dialogue


@pytest.mark.parametrize("defect", ["wrong_case", "outside_source", "unsupported_quote", "altered_word", "missing_file", "no_link", "no_source"])
def test_unsupported_visual_observation_cannot_tag_or_widen_a_hook(tmp_path, defect):
    case, words, speakers, evidence = fixture(tmp_path)
    if defect == "wrong_case":
        case["case_file"] = visual_file(evidence, source="another_video")
    elif defect == "outside_source":
        case["case_file"] = visual_file(evidence, span="900.0-920.0")
    elif defect == "unsupported_quote":
        case["case_file"] = visual_file(evidence, quote="Deputy, arrest that man immediately.")
    elif defect == "altered_word":
        case["case_file"] = visual_file(evidence, quote=LAW.replace("law", "rule"))
    elif defect == "missing_file":
        evidence.unlink()
    elif defect == "no_link":
        case["case_file"] = case["case_file"].replace(f"[Reviewed frame](<{evidence.as_posix()}>)", "uninspected")
    else:
        case["case_file"] = case["case_file"].replace("Source: `fx`, source seconds.", "")
    lines = editor._banger_lines(case, words, speakers)
    assert editor._verified_visual_events(case["case_file"], lines, "fx:99") == []
    assert editor._case_file_citations(case["case_file"], lines, "fx:99") == {}
    assert editor.case_file_banger(case, words, speakers, "fx:99") is None
    assert editor._hook_end_ok(lines, [2, 3], speakers, list(range(len(lines)))) == "it changes speaker"


@pytest.mark.parametrize("early", [True, False])
def test_brain_can_choose_law_exchange_with_its_verified_visual_context(tmp_path, early):
    case, words, speakers, _ = fixture(tmp_path)
    seen = []
    def pick(rows, error):
        seen.append((rows, error))
        return choose(rows, error, early=early)
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=pick)
    assert plan.ok, plan.refusal
    assert any(note.startswith("Edit: brain") for note in plan.notes), plan.notes
    assert plan.story["hook_line"] == f"{LAW} {REPLY}"
    assert plan.beats[0]["speaker"] == "boyd" and plan.beats[1]["speaker"] == "defendant"
    assert plan.beats[0]["text"] == LAW and plan.beats[1]["text"] == REPLY
    editor.verify_banger(plan, words, case)
    assert all(row["start_s"] < row["end_s"] for row in seen[0][0])
    assert "verified visual moment" in next(row for row in seen[0][0] if row["text"] == REPLY)["case_file"]
    assert all(beat["focus"] == "duo" for beat in plan.beats)  # accepted layout default survives
    event, = plan.story["visual_moments"]
    assert event["start_s"] == 109.9 and event["end_s"] == 120.2
    assert "No arrest" in event["detail"] and event["evidence"]
    assert "visual_moments" in plan.as_dict()["story"]
    assert len(seen) == 1, seen


def test_no_evidence_keeps_the_existing_dialogue_fallback(tmp_path):
    case, words, speakers, evidence = fixture(tmp_path)
    evidence.unlink()
    case["case_file"] += f'\n## Boyd strongest lines\n1. 122.0-127.0 "{SUMMARY}"\n'
    anchor = editor.case_file_banger(case, words, speakers, "fx:99")
    assert anchor["case_file_item"] == "Boyd's strongest line 1"
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=choose)
    assert plan.ok, plan.refusal
    assert any("brain cut rejected" in note for note in plan.notes), plan.notes
    fallback = editor.plan_short(case, "fx:99", words, {}, speakers=speakers)
    assert fallback.ok and plan.beats[0]["text"] == fallback.beats[0]["text"]


def test_verified_event_does_not_override_speaker_source_or_duration_guards(tmp_path):
    case, words, speakers, evidence = fixture(tmp_path)
    lines = editor._banger_lines(case, words, speakers)
    events = editor._verified_visual_events(case["case_file"], lines, "fx:99")
    cands = list(range(len(lines)))
    assert editor._hook_end_ok(lines, [2, 3], speakers, cands, events) is None
    assert editor._hook_end_ok(lines, [2, 3, 4, 5], speakers, cands, events) == "it changes speaker"
    assert editor._hook_end_ok(lines, [2, 3], speakers, [2], events) == "a line in it was not offered"
    assert editor.hook_problem([lines[3]], speakers) is None
    unknown = {index: "unknown" for index in speakers}
    assert "unknown source speaker" in editor.hook_problem([lines[3]], unknown)
    assert "too short" in editor.hook_problem([lines[2]], speakers)
    long_event = editor._verified_visual_events(visual_file(evidence, span="109.9-127.2"), lines, "fx:99")
    assert "runs past" in editor._hook_end_ok(lines, [2, 3, 4, 5], speakers, cands, long_event)
    lines[3].window = 1
    assert editor._hook_end_ok(lines, [2, 3], speakers, cands, events) == "it changes hearing"


def test_unselected_event_and_legacy_case_add_no_visual_evidence_to_story(tmp_path):
    case, words, speakers, _ = fixture(tmp_path)
    def late(rows, error):
        by_text = {row["text"]: row["n"] for row in rows}
        return {"hook_line": by_text[SUMMARY], "hook_end": by_text[SUMMARY],
                "keep": [by_text[row[3]] for row in SCRIPT[5:]], "reason": "The later exchange fits this cut.",
                "strategy": {"viewer_question": "What is the consequence?", "beats": []}}
    plan = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=late)
    assert plan.ok and "visual_moments" not in plan.story, plan.refusal
    assert set(plan.story) == {"viewer_question", "hook_line", "payoff_line"}
    del case["case_file"]
    legacy = editor.plan_short(case, "fx:99", words, {}, speakers=speakers, choose=late)
    assert legacy.ok and legacy.story == plan.story


def test_editor_prompts_compare_visual_context_without_an_old_case_recipe():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import house_plan
    assert "verified visual moment" in editor.EDIT_PROMPT
    assert "names what happened" not in editor.EDIT_PROMPT
    assert "nurse Short" not in editor.EDIT_PROMPT
    assert "neither a ranked line nor a visual event automatically wins" in house_plan.PLAN_SYSTEM
    assert "Transcript words establish what was said" in house_plan.PLAN_SYSTEM
