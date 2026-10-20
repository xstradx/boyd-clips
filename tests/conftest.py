"""Suite-wide guard: tests never launch a real headless `claude -p`.

Since 2026-09-29 every render ends with tools/package_case.py writing a case
file through `claude -p`, so any test that drives the pipeline end to end would
spend real model calls and minutes per test (about 20 did). The guard answers
those calls with a failure, which package_case already treats as non-fatal.
A test that wants to exercise the call patches subprocess.run itself.
"""
import subprocess

_real_run = subprocess.run


_HOUSE_TOOLS = ("house_prep.py", "house_plan.py", "house_intro.py", "house_longform.py", "run_chunks.py")


def _guarded_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and cmd and "claude" in str(cmd[0]).lower() and "-p" in cmd:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="headless claude blocked in tests")
    # The house long-form tools (pipeline._house_plan with output.longform.house_edit on) transcribe, track and
    # render for minutes; pipeline tests driven by the real config would start them. Refused like claude -p.
    if isinstance(cmd, (list, tuple)) and any(str(x).replace("\\", "/").endswith(_HOUSE_TOOLS) for x in cmd[1:3]):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="house long-form tools blocked in tests")
    return _real_run(cmd, *args, **kwargs)


subprocess.run = _guarded_run


import pytest  # noqa: E402

@pytest.fixture(autouse=True)
def _isolated_shared_budget(monkeypatch,tmp_path_factory):
    """A real reservation algorithm over test accounting, never the live ledger."""
    import json
    from types import SimpleNamespace
    from boydclips import shared_budget
    canonical=shared_budget.load_runner()
    root=tmp_path_factory.mktemp('shared-test-accounting')
    (root/'cost-ledger.json').write_text(json.dumps({'authorized_limit_usd':str(canonical.LIMIT),'calls':[]}),encoding='utf-8')
    test_runner=SimpleNamespace(**{name:getattr(canonical,name) for name in (
        'read_ledger','reserve','write_json','exclusive_lock','now','committed','LIMIT','RESERVE','validate_ledger')})
    test_runner.ROOT=root;test_runner.LEDGER=root/'cost-ledger.json';test_runner.LOCK=root/'paid-call.lock'
    monkeypatch.setattr(shared_budget,'load_runner',lambda:test_runner)
    return test_runner


@pytest.fixture(autouse=True)
def _face_gate_passes_unless_a_test_says_otherwise(monkeypatch):
    """boydclips.face_gate asks a vision model (a headless claude call); tests get a pass unless they patch
    face_gate.check themselves."""
    try:
        from boydclips import face_gate
    except Exception:  # noqa: BLE001 - a broken import is the import tests' business
        return
    monkeypatch.setattr(face_gate, "check", lambda generated, sources, backend=None:
                        {"ok": True, "faces": [], "why": "", "version": "test"})


@pytest.fixture(autouse=True)
def _no_real_anthropic_calls(monkeypatch):
    """SdkBackend._stream is the one place a real Anthropic request leaves the process. Under the live
    `analysis.profile: api` a test that builds the configured backend would otherwise spend API credit (the key is
    in config/.env). A fake client (any object not from the anthropic package) still works."""
    try:
        from boydclips import llm
    except Exception:  # noqa: BLE001 - a broken import is the import tests' business
        return
    real = llm.SdkBackend._stream

    def guarded(namespace, kwargs):
        if type(namespace).__module__.split(".")[0] == "anthropic":
            raise AssertionError("a test reached the real Anthropic API: give the backend a fake client")
        return real(namespace, kwargs)

    monkeypatch.setattr(llm.SdkBackend, "_stream", staticmethod(guarded))


@pytest.fixture
def claude_cli_planning(monkeypatch):
    """planning_agent on the opus route (the agentic `claude -p` writer) whatever analysis.profile is live, for
    tests that drive it through a patched subprocess.run. The sdk route has its own tests (test_planning_agent.py)."""
    from types import SimpleNamespace
    from boydclips import planning_agent
    # Explicit legacy fake-tool control, not a production policy override.
    monkeypatch.setattr(planning_agent, "model_vision_enabled", lambda: True)
    monkeypatch.setattr(planning_agent, "build_backend",
                        lambda cfg: SimpleNamespace(name="claude_cli", model="claude-opus-5-5"))


# The owned-process runner also launches house tools. Keep the same production
# guards when testing that path; no real model or long-form process in a test.
from boydclips import house as _guard_house, process as _guard_process
_real_owned_run = _guard_process.run_process


def _guarded_owned_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and any(str(x).replace("\\", "/").endswith(_HOUSE_TOOLS) for x in cmd[1:3]):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="house tools blocked in tests")
    if isinstance(cmd, (list, tuple)) and cmd and "claude" in str(cmd[0]).lower() and "-p" in cmd:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="headless claude blocked in tests")
    return _real_owned_run(cmd, *args, **kwargs)


_guard_process.run_process = _guarded_owned_run
_guard_house.run_process = _guarded_owned_run


@pytest.fixture
def source_selection_passes(monkeypatch):
    """For tests of produce() AFTER the source-selection gate (2026-10-20).

    Since mid-October produce() first runs Pipeline._ensure_source_selection: a
    safety pass, a known audio quality, a saved source-comparison artifact and a
    Short-viability check. Tests of the Short/long-form ordering, packaging and
    failure records predate that gate and stub every other stage; this fixture
    stands in for a passed selection so they keep testing what they were written
    for. The gate itself is tested in test_source_selection_integration.py and
    test_daily_v1_selection.py, which do not use this fixture."""
    from boydclips import pipeline

    def passed(self, docket, case):
        case.setdefault("short_viability", {"ok": True, "reason": "test: selection gate stubbed"})

    monkeypatch.setattr(pipeline.Pipeline, "_ensure_source_selection", passed)
    # produce() re-checks the saved selection against the final windows; the
    # receipt is the selector's (tested separately), so stand in for it too.
    receipt = {"decision": {"exchange": [], "reason": "test: selection stubbed"}, "test_stub": True}
    monkeypatch.setattr(pipeline.Pipeline, "_selection_source",
                        lambda self, docket, case: ({"words": []}, None))
    monkeypatch.setattr(pipeline.source_selection, "require_current", lambda *a, **k: dict(receipt))
    monkeypatch.setattr(pipeline.source_selection, "require_story_spans", lambda *a, **k: None)
