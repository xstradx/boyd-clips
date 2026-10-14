import json
from contextlib import contextmanager
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from boydclips import llm
from boydclips import planning_agent as a
from boydclips.llm import UsageFallbackBackend


def router(tmp_path):
    p = Mock(model="opus", cli_runs=0, supports_images=True)
    f = Mock(model="sol", cli_runs=0, supports_images=True, last_usage={})
    p.name, f.name = "claude_cli", "codex_cli"
    return UsageFallbackBackend(p, f, tmp_path / "quota.json")


def test_quota_uses_structured_proposals_and_actual_local_write(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "model_vision_enabled", lambda: True)
    b = router(tmp_path)
    b.fallback.complete.return_value = {"files": [{"name": "CASE_FILE.md", "content": "Verified source facts."}],
                                        "limitations": ["No continuous audio playback"]}
    monkeypatch.setattr(a, "build_backend", lambda _: b)
    monkeypatch.setattr(a.subprocess, "run", lambda *args, **kwargs:
        subprocess.CompletedProcess([], 1, stdout="You've hit your limit", stderr=""))
    proc = a.run(["claude", "-p", "Write the case file"], None, tmp_path, tmp_path, "casefile",
                 permitted_files=["CASE_FILE.md"])
    assert proc.returncode == 0
    assert (tmp_path / "CASE_FILE.md").read_text() == "Verified source facts."
    record = json.loads((tmp_path / "casefile.route.json").read_text())
    assert record["model"] == "sol"
    assert record["write_method"] == "structured_proposals_applied_locally"
    assert record["limitations"] == ["No continuous audio playback"]
    assert "no local tools" in b.fallback.complete.call_args.args[0]


def test_unknown_failure_does_not_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "model_vision_enabled", lambda: True)
    b = router(tmp_path)
    monkeypatch.setattr(a, "build_backend", lambda _: b)
    monkeypatch.setattr(a.subprocess, "run", lambda *args, **kwargs:
        subprocess.CompletedProcess([], 1, stdout="unclassified failure", stderr=""))
    proc = a.run(["claude", "-p", "Write the case file"], None, tmp_path, tmp_path, "casefile")
    assert proc.returncode == 1
    b.fallback.complete.assert_not_called()


@pytest.mark.parametrize("files", [
    [{"name": "../STATE.md", "content": "bad"}],
    [{"name": "CASE_FILE.md", "content": ""}],
    [{"name": "concepts.json", "content": "invalid json"}],
    [{"name": "CASE_FILE.md", "content": "one"}, {"name": "CASE_FILE.md", "content": "two"}],
    [{"name": "CASE_FILE.md", "content": "good"}, {"name": "concepts.json", "content": "[1]"}],
])
def test_bad_proposal_writes_nothing(tmp_path, files):
    with pytest.raises(ValueError):
        a.apply_proposals(tmp_path, files)
    assert list(tmp_path.iterdir()) == []


def test_casefile_only_cannot_overwrite_concepts(tmp_path):
    with pytest.raises(ValueError):
        a.apply_proposals(tmp_path, [{"name": "concepts.json", "content": "{}"}], {"CASE_FILE.md"})


# ---- the sdk route (profile api): same prompt, no tools, source text supplied, spend in the case-scoped ledger ----------
# A real SdkBackend over a fake client: no network, the real cap and ledger code.

class _FakeStream:
    def __init__(self, owner):
        self.owner = owner

    @contextmanager
    def stream(self, **kw):
        self.owner.calls.append(kw)
        u = SimpleNamespace(input_tokens=1000, output_tokens=500, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        msg = SimpleNamespace(usage=u, stop_reason="end_turn", model=kw["model"],
                              content=[SimpleNamespace(type="text", text=json.dumps(self.owner.reply))])
        yield SimpleNamespace(get_final_message=lambda: msg)


class _FakeClient:
    def __init__(self, reply):
        self.calls, self.reply = [], reply
        self.messages = _FakeStream(self)
        self.beta = SimpleNamespace(messages=_FakeStream(self))


def sdk_backend(tmp_path, reply, cap=15.0):
    return llm.SdkBackend("claude-opus-5-5", "high", 1000, cap_usd=cap, cap_unscoped_usd=0,
                          ledger=tmp_path / "spend.json", client=_FakeClient(reply))


def no_subprocess(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the sdk route must not launch claude -p")
    monkeypatch.setattr(a.subprocess, "run", boom)


def hearing(tmp_path):
    """A case record with a transcript; ffprobe and ffmpeg are never called (no frames on the sdk route)."""
    words = [{"t": 100.0 + i * 0.5, "w": w} for i, w in enumerate("Why are you pointing guns in people's faces?".split())]
    (tmp_path / "t.json").write_text(json.dumps({"words": words}), encoding="utf-8")
    return {"section": "section.mp4", "offset": 90.0, "transcript": "t.json", "case_key": "vid:100"}


def test_sdk_route_writes_the_proposals_and_bills_the_case_ledger(tmp_path, monkeypatch):
    be = sdk_backend(tmp_path, {"files": [{"name": "CASE_FILE.md", "content": "Verified source facts."}],
                                "limitations": ["No frames were shown"]})
    monkeypatch.setattr(a, "build_backend", lambda _: be)
    monkeypatch.setattr(a, "current", lambda: "SHARED DIRECTION")
    no_subprocess(monkeypatch)
    import boydclips.narrated_open as narrated
    monkeypatch.setattr(narrated, "duration", lambda p: 60.0)
    monkeypatch.setattr(narrated, "run", lambda *args, **kw: pytest.fail("no frame is extracted for a text-only backend"))
    out = tmp_path / "pkg"
    with llm.case_scope("vid:100"):
        proc = a.run(["claude", "-p", "Write the case file"], None, tmp_path, out, "casefile",
                     case_context=hearing(tmp_path), permitted_files=["CASE_FILE.md"])
    assert proc.returncode == 0 and "CASE_FILE.md" in proc.stdout
    assert (out / "CASE_FILE.md").read_text() == "Verified source facts."
    assert not (out / "frames_seen").exists()
    kw = be.client.beta.messages.owner.calls[0]
    system, user = kw["system"][0]["text"], kw["messages"][0]["content"][0]["text"]
    assert system.startswith("Write the case file") and system.count("SHARED DIRECTION") == 1    # the CLI's prompt + direction
    assert "You have no local tools" in system and "no image, frame, audio or video is shown to you" in system
    ctx = json.loads(user)
    assert ctx["frames"] == [] and "transcript text only" in ctx["inspection_scope"]
    assert [w["w"] for w in ctx["transcript_words"]][:3] == ["Why", "are", "you"]                # the source text travels
    schema = kw["output_config"]["format"]["schema"]
    assert schema["properties"]["files"]["items"]["properties"]["name"]["enum"] == ["CASE_FILE.md"]
    route = json.loads((out / "casefile.route.json").read_text())
    assert route["backend"] == "sdk" and route["model"] == "claude-opus-5-5" and route["reason"] == "primary"
    assert route["write_method"] == "structured_proposals_applied_locally" and route["limitations"] == ["No frames were shown"]
    assert route["token_usage"]["case"] == "vid:100" and route["token_usage"]["usd"] == pytest.approx(0.014)
    assert llm.ledger_total("vid:100", tmp_path / "spend.json") == pytest.approx(0.014)      # the case-scoped ledger


def test_disabled_vision_cli_writer_supplies_text_and_writes_bounded_proposal(tmp_path, monkeypatch):
    calls = []

    def complete(system, user, schema, label, **kwargs):
        calls.append((system, json.loads(user), schema, label, kwargs))
        return {"files": [{"name": "CASE_FILE.md", "content": "Verified transcript-backed facts."}],
                "limitations": ["Visual review is unresolved"]}

    backend = SimpleNamespace(name="claude_cli", model="configured-opus", last_usage={}, complete=complete)
    monkeypatch.setattr(a, "build_backend", lambda _: backend)
    monkeypatch.setattr(a, "model_vision_enabled", lambda: False)
    no_subprocess(monkeypatch)
    import boydclips.narrated_open as narrated
    monkeypatch.setattr(narrated, "duration", lambda path: 60.0)
    monkeypatch.setattr(narrated, "run", lambda *args, **kwargs: pytest.fail("text writer extracted frames"))
    out = tmp_path / "pkg"
    with llm.case_scope("vid:100"):
        proc = a.run(["claude", "-p", "Write case facts", "--allowedTools", "Bash Read Write"], None,
                     tmp_path, out, "casefile", case_context=hearing(tmp_path), permitted_files=["CASE_FILE.md"])
    assert proc.returncode == 0
    assert (out / "CASE_FILE.md").read_text() == "Verified transcript-backed facts."
    assert not (out / "concepts.json").exists() and not (out / "frames_seen").exists()
    system, context, schema, label, kwargs = calls[0]
    assert len(calls) == 1 and kwargs == {}
    assert "You have no local tools" in system and "no image, frame, audio or video is shown" in system
    assert context["frames"] == [] and context["transcript_words"][0]["w"] == "Why"
    assert "transcript text only" in context["inspection_scope"]
    assert schema["properties"]["files"]["items"]["properties"]["name"]["enum"] == ["CASE_FILE.md"]
    assert label == "casefile_text"
    route = json.loads((out / "casefile.route.json").read_text())
    assert route["backend"] == "claude_cli" and route["model"] == "configured-opus"
    assert route["limitations"] == ["Visual review is unresolved"]


def test_disabled_vision_text_writer_preserves_usage_fallback_without_tools(tmp_path, monkeypatch):
    backend = router(tmp_path)
    backend.primary.complete.side_effect = llm.UsageLimitError("subscription exhausted")
    backend.fallback.complete.return_value = {
        "files": [{"name": "CASE_FILE.md", "content": "Fallback text evidence."}],
        "limitations": ["No images were supplied"]}
    reserved = []
    backend.on_fallback = lambda: reserved.append("fallback")
    monkeypatch.setattr(a, "build_backend", lambda _: backend)
    monkeypatch.setattr(a, "model_vision_enabled", lambda: False)
    no_subprocess(monkeypatch)
    proc = a.run(["claude", "-p", "Write case facts"], None, tmp_path, tmp_path / "pkg", "casefile",
                 permitted_files=["CASE_FILE.md"])
    assert proc.returncode == 0 and reserved == ["fallback"]
    assert backend.primary.complete.call_count == backend.fallback.complete.call_count == 1
    assert backend.primary.complete.call_args.kwargs == backend.fallback.complete.call_args.kwargs == {}
    route = json.loads((tmp_path / "pkg" / "casefile.route.json").read_text())
    assert route["backend"] == "codex_cli" and route["model"] == "sol"
    assert route["reason"] == "subscription_usage_exhausted"
    assert (tmp_path / "pkg" / "CASE_FILE.md").read_text() == "Fallback text evidence."


def test_disabled_text_writer_unknown_error_never_switches_or_writes(tmp_path, monkeypatch):
    backend = router(tmp_path)
    backend.primary.complete.side_effect = llm.BackendError("unclassified failure")
    monkeypatch.setattr(a, "build_backend", lambda _: backend)
    monkeypatch.setattr(a, "model_vision_enabled", lambda: False)
    no_subprocess(monkeypatch)
    out = tmp_path / "pkg"
    with pytest.raises(llm.BackendError, match="unclassified failure"):
        a.run(["claude", "-p", "Write case facts"], None, tmp_path, out, "casefile")
    backend.fallback.complete.assert_not_called()
    assert list(out.iterdir()) == []


def test_sdk_route_rewrites_concepts_from_the_existing_file(tmp_path, monkeypatch):
    out = tmp_path / "pkg"
    out.mkdir()
    (out / "concepts.json").write_text('{"A": {"words": "OLD?"}}', encoding="utf-8")
    new = json.dumps({"A": {"words": "NEW?"}})
    be = sdk_backend(tmp_path, {"files": [{"name": "concepts.json", "content": new}], "limitations": []})
    monkeypatch.setattr(a, "build_backend", lambda _: be)
    no_subprocess(monkeypatch)
    with llm.case_scope("vid:100"):
        proc = a.run(["claude", "-p", "Rewrite slot A"], None, tmp_path, out, "rewrite", permitted_files=["concepts.json"])
    assert proc.returncode == 0 and json.loads((out / "concepts.json").read_text()) == {"A": {"words": "NEW?"}}
    assert json.loads(be.client.beta.messages.owner.calls[0]["messages"][0]["content"][0]["text"])["existing_files"] \
        == {"concepts.json": '{"A": {"words": "OLD?"}}'}
    assert next(out.glob("concepts.json.*.bak")).read_text() == '{"A": {"words": "OLD?"}}'      # the old copy is kept


def test_sdk_route_stops_at_the_case_cap_and_never_falls_back_to_the_cli(tmp_path, monkeypatch):
    be = sdk_backend(tmp_path, {"files": [{"name": "CASE_FILE.md", "content": "x"}], "limitations": []}, cap=1.0)
    llm.ledger_add("vid:100", 1.5, tmp_path / "spend.json")                                      # the case is over its cap
    monkeypatch.setattr(a, "build_backend", lambda _: be)
    no_subprocess(monkeypatch)
    out = tmp_path / "pkg"
    with llm.case_scope("vid:100"), pytest.raises(llm.ApiCapError, match="API cap reached for vid:100"):
        a.run(["claude", "-p", "Write the case file"], None, tmp_path, out, "casefile")
    assert be.client.beta.messages.owner.calls == [] and list(out.iterdir()) == []                # no call, nothing written
    with llm.case_scope("vid:200"):                                                              # another case is unaffected
        assert a.run(["claude", "-p", "Write the case file"], None, tmp_path, out, "casefile").returncode == 0


def test_sdk_route_refuses_a_bad_proposal_and_writes_nothing(tmp_path, monkeypatch):
    be = sdk_backend(tmp_path, {"files": [{"name": "concepts.json", "content": "not json"}], "limitations": []})
    monkeypatch.setattr(a, "build_backend", lambda _: be)
    no_subprocess(monkeypatch)
    out = tmp_path / "pkg"
    with llm.case_scope("vid:100"), pytest.raises(ValueError):
        a.run(["claude", "-p", "Rewrite"], None, tmp_path, out, "rewrite", permitted_files=["concepts.json"])
    assert list(out.iterdir()) == []


def test_claude_cli_route_still_runs_the_cli_and_never_calls_the_sdk(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "model_vision_enabled", lambda: True)
    # control for the sdk tests: the opus profile (claude_cli) keeps the agentic writer
    be = SimpleNamespace(name="claude_cli", model="claude-opus-5-5", complete=Mock(side_effect=AssertionError("no sdk call")))
    monkeypatch.setattr(a, "build_backend", lambda _: be)
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(cmd=cmd, input=kw.get("input"))
        return subprocess.CompletedProcess(cmd, 0, stdout="written", stderr="")
    monkeypatch.setattr(a.subprocess, "run", fake_run)
    proc = a.run(["claude", "-p", "Write the case file", "--allowedTools", "Bash"], None, tmp_path, tmp_path / "pkg", "casefile")
    assert proc.stdout == "written" and seen["input"].startswith("Write the case file") and "--model" in seen["cmd"]
    assert json.loads((tmp_path / "pkg" / "casefile.route.json").read_text())["backend"] == "claude_cli"


def test_a_backend_that_is_neither_claude_cli_nor_sdk_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "build_backend", lambda _: SimpleNamespace(name="codex_cli", model="deepseek-v4-pro"))
    with pytest.raises(RuntimeError, match="claude_cli with optional Codex fallback, or sdk"):
        a.run(["claude", "-p", "Write the case file"], None, tmp_path, tmp_path, "casefile")


def test_the_suite_blocks_a_request_to_the_real_anthropic_api(tmp_path):
    # conftest guard: under the live api profile a test that builds the configured backend must not spend credit
    anthropic = pytest.importorskip("anthropic")
    be = llm.SdkBackend("claude-opus-5-5", "high", 100, ledger=tmp_path / "spend.json",
                        client=anthropic.Anthropic(api_key="not-a-real-key"))
    with pytest.raises(AssertionError, match="real Anthropic API"):
        be.complete("system", "user", {"type": "object"}, "guard_test")


def test_existing_copy_is_preserved_before_rewrite(tmp_path):
    old = tmp_path / "CASE_FILE.md"
    old.write_text("Original user edit.")
    a.apply_proposals(tmp_path, [{"name": "CASE_FILE.md", "content": "Updated source facts."}])
    assert old.read_text() == "Updated source facts."
    assert next(tmp_path.glob("CASE_FILE.md.*.bak")).read_text() == "Original user edit."
