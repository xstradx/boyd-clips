"""A requested case-file mugshot must never be silently dropped by the alternate opening route."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_plan as hp
from boydclips.house import render_cmds
from boydclips.llm import validate
from boydclips.narrated_open import OPENING_BRIEF


@pytest.mark.parametrize("mode", ["narrated", "dialogue"])
def test_alternate_opening_cannot_discard_requested_mugshot(mode):
    n = hp.Notes()
    hp.check_opening_mode({"opening": {"mode": mode, "reason": "This hearing needs direct context first"},
                          "intro": {"mugshot": "verified-photo.jpg"}}, n)
    assert any("intro.mugshot" in s for s in n.blockers)


def test_casefile_route_accepts_its_mugshot():
    n = hp.Notes()
    hp.check_opening_mode({"intro": {"mugshot": "verified-photo.jpg"}}, n)
    assert not n.blockers


def test_narrated_opening_without_casefile_request_is_still_supported():
    n = hp.Notes()
    hp.check_opening_mode({"opening": {"mode": "narrated"}, "intro": {}}, n)
    assert not n.blockers


@pytest.mark.parametrize("schema", [hp.PLAN_SCHEMA, hp.EDIT_SCHEMA])
def test_casefile_answer_is_not_forced_to_select_an_alternate_opening(schema):
    # Isolate this field so unrelated required plan fields cannot obscure the regression.
    opening_schema = {"type": "object", "additionalProperties": False,
                      "properties": {"opening": schema["properties"]["opening"]},
                      "required": [k for k in schema["required"] if k == "opening"]}
    assert validate({}, opening_schema) == []
    assert validate({"opening": {"mode": "invalid"}}, opening_schema)


def test_longform_prompt_permits_source_dialogue_without_forcing_casefile_recipe():
    prompt = hp.PLAN_SYSTEM.format(rules=hp.spec_rules())
    assert OPENING_BRIEF not in prompt
    assert "opening.mode='dialogue'" in prompt
    assert "Omit the optional opening field" not in prompt
    assert "The intro block remains source-check metadata" not in prompt


def test_dialogue_does_not_lint_absent_narration_or_resurrect_scenes():
    n=hp.Notes()
    hp.check_narration({}, {'opening':{'mode':'dialogue'}}, [], n)
    assert n.blockers == []
    from intro_scenes import scenes_of
    assert scenes_of({'scenes':[]}) == []
    assert len(scenes_of({'beats':{}})) == 5


@pytest.mark.parametrize("alternate", [False, True])
def test_casefile_and_existing_alternate_routes_stay_distinct(tmp_path, alternate):
    plan = {"intro": {"vo_script": "The case-file narration", "scenes": [{"kind": "desk"}]}}
    if alternate:
        plan["opening"] = {"mode": "narrated", "script": "An explicitly selected alternate opening"}
    (tmp_path / "EDIT_PLAN.json").write_text(json.dumps(plan), encoding="utf-8")
    commands = render_cmds(tmp_path)
    stages = [stage for stage, _ in commands]
    assert ("opening" in stages) is alternate
    intro_command = dict(commands)["intro"]
    assert any(Path(arg).name == "house_intro.py" for arg in intro_command)
    assert "--approve-voice" not in intro_command


@pytest.mark.parametrize("mugshot", [None, "verified-photo.jpg"])
@pytest.mark.parametrize("repair", [False, True])
def test_watch_revision_retains_attached_photo_before_each_check(monkeypatch, mugshot, repair):
    rendered = {"intro": {"vo_script": "Current narration"}}
    if mugshot:
        rendered["intro"]["mugshot"] = mugshot
    base = {"opening": {"mode": "narrated", "script": "Obsolete route"}, "intro": {}}
    seen, prompts = [], []

    def call(label, system, user, schema, cache):
        prompts.append(user)
        return {"intro": {}, "editor_notes": "Trimmed repetition"}

    def check(plan, *args):
        seen.append(plan["intro"].get("mugshot"))
        n = hp.Notes()
        if repair and len(seen) == 1:
            n.blockers.append("Fix the synthetic test's unrelated caption problem")
        return n

    monkeypatch.setattr(hp, "assemble", lambda *args: {"intro": {"vo_script": "Edited narration"}})
    monkeypatch.setattr(hp, "run_checks", check)
    plan, notes, answer = hp.revise_from_watch(call, {}, "date", [], [], "system", "user", base,
                                              {"verdict": "revise"}, rendered)
    assert seen == [mugshot] * (2 if repair else 1)
    assert plan["intro"].get("mugshot") == mugshot
    sent_base = json.loads(prompts[0].split("=== YOUR PLAN ANSWER (revise this; same shape) ===\n")[1]
                          .split("\n\n=== THE PLAN AS IT WAS RENDERED")[0])
    assert "opening" not in sent_base
    assert base["opening"]["script"] == "Obsolete route"  # Do not mutate the saved answer.
    if mugshot:
        assert mugshot in prompts[0]


def test_watch_revision_starts_from_current_alternate_opening(monkeypatch):
    current = {"mode": "narrated", "script": "The selected alternate"}
    prompts = []

    def call(label, system, user, schema, cache):
        prompts.append(user)
        return {"intro": {}, "opening": current, "editor_notes": "Preserved intro"}

    monkeypatch.setattr(hp, "assemble", lambda prep, answer, date: dict(answer))
    monkeypatch.setattr(hp, "run_checks", lambda *args: hp.Notes())
    plan, _, _ = hp.revise_from_watch(call, {}, "date", [], [], "system", "user", {"intro": {}},
                                      {"verdict": "revise"}, {"intro": {}, "opening": current})
    assert plan["opening"] == current
    assert current["script"] in prompts[0]
    assert "mugshot" not in plan["intro"]
