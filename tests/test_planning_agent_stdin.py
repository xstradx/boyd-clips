"""planning_agent sends the prompt on stdin (2026-10-08: `boyd package` failed with "[WinError 206] The filename
or extension is too long" - the whole case-file prompt was an argv argument) and appends the shared direction once."""
from __future__ import annotations

import subprocess
from types import SimpleNamespace

from boydclips import planning_agent as pa


def _run(tmp_path, monkeypatch, prompt):
    # Legacy fake-tool route remains testable with an explicit policy opt-in.
    monkeypatch.setattr(pa, "model_vision_enabled", lambda: True)
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(cmd=cmd, input=kw.get("input"))
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")
    monkeypatch.setattr(pa.subprocess, "run", fake_run)
    monkeypatch.setattr(pa, "build_backend", lambda cfg: SimpleNamespace(name="claude_cli", model="claude-opus-5-5"))
    monkeypatch.setattr(pa, "current", lambda: "SHARED DIRECTION TEXT")
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read", "--output-format", "text"]
    proc = pa.run(cmd, {}, tmp_path, tmp_path / "out", "casefile")
    return proc, seen


def test_a_long_prompt_travels_on_stdin_not_argv(tmp_path, monkeypatch):
    prompt = "SHARED DIRECTION TEXT\n\n" + "x" * 45_000
    proc, seen = _run(tmp_path, monkeypatch, prompt)
    assert proc.returncode == 0
    assert sum(len(a) for a in seen["cmd"]) < 1000                    # argv stays far under the 32,767 cap
    assert seen["cmd"][:2] == ["claude", "-p"] and "--model" in seen["cmd"] and "--allowedTools" in seen["cmd"]
    assert seen["input"].startswith(prompt) and len(seen["input"]) > 45_000
    assert seen["input"].count("SHARED DIRECTION TEXT") == 1          # not appended a second time


def test_a_short_prompt_still_gets_the_direction_once(tmp_path, monkeypatch):
    _proc, seen = _run(tmp_path, monkeypatch, "Write the case file.")
    assert seen["input"].startswith("Write the case file.")
    assert seen["input"].count("SHARED DIRECTION TEXT") == 1          # control: added when the caller omitted it
