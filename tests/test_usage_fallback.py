import json
from unittest.mock import Mock

import pytest

from boydclips.llm import (BackendError, RefusalError, UsageLimitError,
                          UsageFallbackBackend, usage_exhausted)


def brain(model, result=None, error=None):
    b = Mock(model=model, name="brain", supports_images=True, cli_runs=0, last_usage={})
    b.name = "claude_cli" if model == "opus" else "codex_cli"
    b.complete.side_effect = error
    b.complete.return_value = result or {"keep": [1, 2]}
    return b


def test_quota_preserves_contract_and_avoids_repeated_primary(tmp_path):
    p = brain("opus", error=UsageLimitError("exhausted"))
    f = brain("sol")
    b = UsageFallbackBackend(p, f, tmp_path / "quota.json")
    args = ("same editorial brief", "same source", {"type": "object"}, "edit")
    images = [tmp_path / "frame.png"]
    assert b.complete(*args, images=images) == {"keep": [1, 2]}
    assert p.complete.call_args == f.complete.call_args
    assert b.model == "sol"
    assert b.last_route["reason"] == "subscription_usage_exhausted"
    b.complete(*args, images=images)
    assert p.complete.call_count == 1
    # A separate process/tool reuses the short cooldown.
    other = UsageFallbackBackend(p, f, tmp_path / "quota.json")
    other.complete(*args)
    assert p.complete.call_count == 1


@pytest.mark.parametrize("error", [RefusalError("declined"), BackendError("bad JSON"),
                                  BackendError("timeout"), BackendError("exit 1")])
def test_nonquota_failure_never_switches(tmp_path, error):
    p, f = brain("opus", error=error), brain("sol")
    b = UsageFallbackBackend(p, f, tmp_path / "quota.json")
    with pytest.raises(type(error)):
        b.complete("s", "u", {}, "edit")
    f.complete.assert_not_called()
    assert not b.state.exists()


def test_success_and_expired_marker_use_primary(tmp_path):
    p, f = brain("opus"), brain("sol")
    b = UsageFallbackBackend(p, f, tmp_path / "quota.json")
    b.state.write_text(json.dumps({"primary": "opus", "until": 0}))
    b.complete("s", "u", {}, "edit")
    f.complete.assert_not_called()
    assert b.model == "opus"


def test_explicit_exhaustion_only():
    assert usage_exhausted("You've hit your limit · resets 7pm")
    assert usage_exhausted("usage limit reached")
    assert usage_exhausted("Your usage limit has been reached")
    assert usage_exhausted("You've reached your usage limit")
    assert not usage_exhausted("I cannot help with this request")
    assert not usage_exhausted("token count exceeded the context window")


def test_fallback_reserves_a_real_call_and_cannot_exceed_budget(tmp_path, monkeypatch):
    from boydclips import analyze
    from boydclips.config import Config
    primary, fallback = brain("opus", error=UsageLimitError("quota")), brain("sol")
    backend = UsageFallbackBackend(primary, fallback, tmp_path / "quota.json")
    monkeypatch.setattr(analyze, "build_backend", lambda *a, **kw: backend)
    a = analyze.Analyzer(Config({"analysis": {"model": "opus", "max_model_calls_per_run": 1}}))
    with pytest.raises(analyze.ModelCallLimitError):
        a._complete("edit", "v1", "s", "u", {})
    fallback.complete.assert_not_called()
    assert a.usage_events[-1]["status"] == "failed"


def test_receipt_names_actual_fallback_author(tmp_path, monkeypatch):
    from boydclips import analyze
    from boydclips.config import Config
    primary, fallback = brain("opus", error=UsageLimitError("quota")), brain("sol")
    backend = UsageFallbackBackend(primary, fallback, tmp_path / "quota.json")
    monkeypatch.setattr(analyze, "build_backend", lambda *a, **kw: backend)
    a = analyze.Analyzer(Config({"analysis": {"model": "opus", "max_model_calls_per_run": 2}}))
    a._complete("edit", "v1", "s", "u", {})
    assert a.calls_used == 2
    event = a.usage_events[-1]
    assert event["model"] == "sol" and event["backend"] == "codex_cli"
    assert event["route"]["primary_model"] == "opus"


def test_real_backend_classes_count_both_cli_runs(tmp_path, monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm.shutil, "which", lambda name: name)
    primary = llm.ClaudeCliBackend("opus", attempts=1)
    fallback = llm.CodexCliBackend("sol", attempts=1)
    def limited(*args, **kwargs):
        raise llm.UsageLimitError("quota")
    monkeypatch.setattr(primary, "_invoke", limited)
    monkeypatch.setattr(fallback, "_invoke", lambda *args: '{"keep": [1, 2]}')
    backend = llm.UsageFallbackBackend(primary, fallback, tmp_path / "quota.json")
    schema = {"type": "object", "properties": {"keep": {"type": "array", "items": {"type": "integer"}}},
              "required": ["keep"]}
    assert backend.cli_runs == 0
    backend.complete("s", "u", schema, "edit")
    assert backend.cli_runs == 2 and backend.model == "sol"


def test_readiness_requires_fallback_provenance(tmp_path, monkeypatch):
    from boydclips import readiness
    from boydclips.config import Config
    from test_daily_v1_readiness import make_bundle
    path, _, _ = make_bundle(tmp_path)
    data = json.loads(path.read_text())
    primary = data["models"]["analysis_model"]
    cfg = Config({"analysis": {"model": primary, "fallback": {"enabled": True, "model": "sol"}}})
    monkeypatch.setattr("boydclips.config.load_config", lambda: cfg)
    data["models"]["analysis_model"] = "sol"
    with pytest.raises(readiness.ReadinessError, match="production reasoning model"):
        readiness._require_qc(data)
    data["usage"] = {"model_calls": [{"model": "sol", "status": "complete",
        "route": {"primary_model": primary, "reason": "subscription_usage_exhausted"}}]}
    readiness._require_qc(data)
    data["models"]["analysis_model"] = "unapproved-model"
    with pytest.raises(readiness.ReadinessError, match="production reasoning model"):
        readiness._require_qc(data)


@pytest.mark.parametrize("rc,envelope,error", [
    (1, {"is_error": True, "result": "You've hit your limit · resets 7pm"}, UsageLimitError),
    (0, {"is_error": True, "result": "Your usage limit has been reached"}, UsageLimitError),
    (1, {"is_error": True, "stop_reason": "refusal", "result": "usage limit reached"}, RefusalError),
    (0, {"is_error": True, "stop_reason": "refusal", "result": "declined"}, RefusalError),
])
def test_actual_claude_adapter_classifies_stdout_errors(monkeypatch, rc, envelope, error):
    from types import SimpleNamespace
    from boydclips import llm
    monkeypatch.setattr(llm.shutil, "which", lambda _: "claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda *a, **kw:
        SimpleNamespace(returncode=rc, stdout=json.dumps(envelope), stderr=""))
    b = llm.ClaudeCliBackend("opus", attempts=1)
    with pytest.raises(error):
        b._invoke("s", "u", "edit", 1, None)
