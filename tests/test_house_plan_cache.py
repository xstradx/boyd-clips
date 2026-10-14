"""tools/house_plan.py brain-answer reuse: a retry reuses the answer to the exact same request, anything else asks
the model again (fake backend only; no model is ever called)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_plan as hp  # noqa: E402

SCHEMA = {"type": "object", "required": ["edit", "notes"],
          "properties": {"edit": {"type": "array"}, "notes": {"type": "string"}}}


class FakeBackend:
    name, model, last_route = "fake", "fake-model", "test"

    def __init__(self, answers=None, fail=False):
        self.calls, self.fail = [], fail
        self.answers = list(answers or [])

    def complete(self, sys_, user_, schema, label):
        self.calls.append((sys_, user_, label))
        if self.fail:
            raise RuntimeError("model down")
        return self.answers.pop(0) if self.answers else {"edit": [1, 2], "notes": f"answer {len(self.calls)}"}


def ask(cp, be, sys_="SYS", user_="USER", schema=SCHEMA, backend_name="codex", model="m1", fresh=False):
    return hp.cached_brain_call(cp, "house_plan", sys_, user_, schema, be, backend_name, model, fresh=fresh)


@pytest.fixture
def cp(tmp_path):
    return tmp_path / "brain_plan.json"


def test_exact_repeat_makes_no_second_call_and_keeps_provenance(cp):
    be = FakeBackend()
    first, src1 = ask(cp, be)
    again, src2 = ask(cp, be)
    assert (src1, src2) == ("model", "cache") and len(be.calls) == 1
    assert again == first
    rec = json.loads(cp.read_text(encoding="utf-8"))
    assert rec["status"] == "answered" and rec["selected_backend"] == "codex" and rec["selected_model"] == "m1"
    assert rec["backend"] == "fake" and rec["model"] == "fake-model" and rec["written"]
    assert rec["prompt_sha256"] == hp._sha256("SYS\nUSER")       # what --reuse-brain matches on
    assert not cp.with_name(cp.name + ".tmp").exists()


@pytest.mark.parametrize("change", [
    {"sys_": "SYS2"}, {"user_": "USER2"}, {"backend_name": "anthropic"}, {"model": "m2"},
    {"schema": {**SCHEMA, "required": ["edit"]}},
])
def test_each_changed_input_asks_again(cp, change):
    be = FakeBackend()
    ask(cp, be)
    _, src = ask(cp, be, **change)
    assert src == "model" and len(be.calls) == 2
    _, src = ask(cp, be, **change)                     # and the new answer is now the saved one
    assert src == "cache" and len(be.calls) == 2


def test_fresh_override_always_calls(cp):
    be = FakeBackend()
    ask(cp, be)
    res, src = ask(cp, be, fresh=True)
    assert src == "model" and len(be.calls) == 2 and res["notes"] == "answer 2"
    assert json.loads(cp.read_text(encoding="utf-8"))["fresh"] is True


def test_caller_mutation_never_reaches_saved_answer(cp):
    be = FakeBackend()
    res, _ = ask(cp, be)
    res.pop("notes")                                   # plan_and_edit pops editor_notes the same way
    hit, _ = ask(cp, be)
    assert hit["notes"] == "answer 1"
    hit["edit"].append(99)
    hit2, _ = ask(cp, be)
    assert hit2["edit"] == [1, 2] and len(be.calls) == 1


@pytest.mark.parametrize("content", [
    "not json", "[]", '{"status": "answered"}',
    "TRUNCATED",                                        # a half-written record
    "MISSING_KEY",                                      # answer lacks a required key
    "UNFINISHED",                                       # status is not answered
])
def test_malformed_cache_never_passes(cp, content):
    be = FakeBackend()
    ask(cp, be)
    rec = json.loads(cp.read_text(encoding="utf-8"))
    if content == "TRUNCATED":
        content = cp.read_text(encoding="utf-8")[:-20]
    elif content == "MISSING_KEY":
        rec["answer"].pop("notes")
        content = json.dumps(rec)
    elif content == "UNFINISHED":
        rec["status"] = "started"
        content = json.dumps(rec)
    cp.write_text(content, encoding="utf-8")
    _, src = ask(cp, be)
    assert src == "model" and len(be.calls) == 2


def test_old_record_without_full_identity_is_a_miss(cp):
    """Before 2026-10-12 a record held only prompt_sha256 + backend/model; normal mode does not trust it."""
    cp.write_text(json.dumps({"prompt_sha256": hp._sha256("SYS\nUSER"), "label": "house_plan",
                              "answer": {"edit": [], "notes": "old"}, "backend": "codex", "model": "m1"}),
                  encoding="utf-8")
    be = FakeBackend()
    res, src = ask(cp, be)
    assert src == "model" and len(be.calls) == 1 and res["notes"] == "answer 1"


def test_failed_call_writes_nothing(cp):
    with pytest.raises(RuntimeError):
        ask(cp, FakeBackend(fail=True))
    assert not cp.exists() and not cp.with_name(cp.name + ".tmp").exists()
    be = FakeBackend()
    _, src = ask(cp, be)                               # the retry asks; nothing false was left to reuse
    assert src == "model" and len(be.calls) == 1


def test_failed_call_keeps_no_other_request_as_success(cp):
    ask(cp, FakeBackend())
    with pytest.raises(RuntimeError):
        ask(cp, FakeBackend(fail=True), user_="CHANGED")
    be = FakeBackend()
    _, src = ask(cp, be, user_="CHANGED")
    assert src == "model" and len(be.calls) == 1


@pytest.mark.parametrize("bad", [None, "text", {"edit": []}, {"edit": "wrong type", "notes": 7}])
def test_answer_that_misses_the_schema_is_returned_but_never_saved(cp, bad):
    be = FakeBackend(answers=[bad])
    res, src = ask(cp, be)
    assert res == bad and src == "model" and not cp.exists()
    _, src = ask(cp, be)
    assert src == "model" and len(be.calls) == 2


def test_reuse_brain_and_fresh_brain_are_exclusive():
    with pytest.raises(SystemExit):
        hp.main(["nowhere", "--reuse-brain", "--fresh-brain"])
