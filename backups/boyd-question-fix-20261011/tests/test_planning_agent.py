import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest

from boydclips import planning_agent as a
from boydclips.llm import UsageFallbackBackend


def router(tmp_path):
    p = Mock(model="opus", cli_runs=0, supports_images=True)
    f = Mock(model="sol", cli_runs=0, supports_images=True, last_usage={})
    p.name, f.name = "claude_cli", "codex_cli"
    return UsageFallbackBackend(p, f, tmp_path / "quota.json")


def test_quota_uses_structured_proposals_and_actual_local_write(tmp_path, monkeypatch):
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


def test_existing_copy_is_preserved_before_rewrite(tmp_path):
    old = tmp_path / "CASE_FILE.md"
    old.write_text("Original user edit.")
    a.apply_proposals(tmp_path, [{"name": "CASE_FILE.md", "content": "Updated source facts."}])
    assert old.read_text() == "Updated source facts."
    assert next(tmp_path.glob("CASE_FILE.md.*.bak")).read_text() == "Original user edit."
