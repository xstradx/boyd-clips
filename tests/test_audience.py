"""Audience evidence reaches the Short edit brain, and the hook alternatives it
passed over are kept with the plan for the next Studio read
(research/AUDIENCE_LESSONS.md, 2026-10-07)."""
from __future__ import annotations

from boydclips import audience, payoff_editor as editor
from test_hook_cold_open import HOOK, STORY, SCRIPT, script_case


def test_the_editor_brief_is_the_marked_block(tmp_path):
    p = tmp_path / "L.md"
    p.write_text("# x\nnot this\n<!-- editor-brief:start -->\n- held: a new question\n<!-- editor-brief:end -->\ntail",
                 encoding="utf-8")
    assert audience.editor_brief(p) == "- held: a new question"
    p.write_text("no markers here", encoding="utf-8")                        # negative: no block, no brief
    assert audience.editor_brief(p) == ""
    assert audience.editor_brief(tmp_path / "missing.md") == ""              # negative: no file, no brief


def test_the_repo_brief_reaches_the_edit_payload():
    brief = audience.editor_brief()
    # The 2026-10-08 full-channel pull moved the Shorts drop-off finding from
    # "Seconds 4-7" to the beat right after the hook (second 2-5).
    assert "YouTube Studio" in brief and "second 2-5" in brief
    payload = editor.edit_payload({"banger": {}}, [{"n": 0, "text": "x"}], [])
    assert payload["audience_evidence"] == brief
    assert list(payload).index("audience_evidence") < list(payload).index("lines")


def test_hook_alternatives_are_kept_with_the_plan():
    case, words, speakers = script_case()
    alt_text = SCRIPT[8][1]

    def choose(rows, err):
        n = {r["text"]: r["n"] for r in rows}
        return {"strategy": {"viewer_question": "why a crowbar?", "why_they_stay": "x", "beats": [],
                             "hook_alternatives": [{"line": n[alt_text], "why_not": "answers before it asks"},
                                                   {"line": 99999, "why_not": "not a line"}]},
                "hook_line": n[HOOK], "keep": [n[t] for t in STORY], "reason": "y"}

    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=choose)
    assert plan.ok, plan.refusal
    alts = plan.story["hook_alternatives"]
    assert [a["text"] for a in alts] == [alt_text]                            # the bad line number is dropped
    assert alts[0]["why_not"] == "answers before it asks" and alts[0]["speaker"] == "boyd"


def test_no_alternatives_leaves_no_key():
    case, words, speakers = script_case()

    def choose(rows, err):
        n = {r["text"]: r["n"] for r in rows}
        return {"strategy": {"viewer_question": "q", "why_they_stay": "x", "beats": []},
                "hook_line": n[HOOK], "keep": [n[t] for t in STORY], "reason": "y"}

    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=choose)
    assert plan.ok and "hook_alternatives" not in plan.story
