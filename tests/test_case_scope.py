"""Scope and collision regressions from the October 4 local production audit."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from boydclips import case_lock, cli, house, pipeline


@pytest.fixture(autouse=True)
def locks(tmp_path, monkeypatch):
    monkeypatch.setattr(case_lock, "LOCK_DIR", tmp_path / "locks")
    monkeypatch.delenv(case_lock.ENV, raising=False)


def test_shared_lock_matches_all_case_folder_variants(tmp_path):
    for suffix in ("short_only", "house", "package", "short_only_repair_1"):
        assert case_lock.folder_key(tmp_path / f"2025-10-06_QfKjHJ1A4KM_8182_{suffix}") == "QfKjHJ1A4KM:8182"


def test_independent_writer_refused_different_case_allowed(tmp_path, monkeypatch):
    with case_lock.hold("video:100") as path:
        owner = path.read_bytes()
        monkeypatch.delenv(case_lock.ENV)
        with pytest.raises(case_lock.CaseBusyError):
            with case_lock.hold("video:100"):
                pytest.fail("second writer entered")
        with case_lock.hold("video:200"):
            pass
        assert path.read_bytes() == owner
    assert not path.exists()


def test_child_tool_inherits_only_the_owning_lock(tmp_path):
    with case_lock.hold("video:100") as path:
        with case_lock.hold("video:100"):
            assert path.exists()
        assert path.exists(), "child exit must not release the parent's lock"
    assert not path.exists()


def test_lock_released_on_failure_and_old_locks_not_deleted():
    with pytest.raises(ValueError):
        with case_lock.hold("video:100"):
            raise ValueError("failure")
    with case_lock.hold("video:100"):
        pass
    case_lock.LOCK_DIR.mkdir(exist_ok=True)
    legacy = case_lock.LOCK_DIR / "video_100.lock"
    legacy.write_text('{"pid": 123}', encoding="utf-8")
    with pytest.raises(case_lock.CaseBusyError):
        with case_lock.hold("video:100"):
            pass
    assert legacy.read_text() == '{"pid": 123}'


@pytest.mark.parametrize("command,attribute", [(cli.cmd_house, "dir"), (cli.cmd_package, "review_dir")])
def test_cli_conflict_fails_before_any_command_body(tmp_path, monkeypatch, command, attribute):
    target = tmp_path / "2025-10-06_QfKjHJ1A4KM_8182_short_only"
    with case_lock.folder(target):
        monkeypatch.delenv(case_lock.ENV)
        # No other command arguments are present; entering the body would fail.
        assert command(argparse.Namespace(**{attribute: str(target)})) == 75
    assert not target.exists()


def test_short_only_never_calls_longform_packaging_or_planning(tmp_path, monkeypatch):
    from test_short_only import test_short_only_bundle_has_one_cover_and_review_receipt
    from boydclips import locked_packaging
    monkeypatch.setattr(pipeline.Pipeline, "analyzer", property(lambda self: None), raising=False)
    monkeypatch.setattr(pipeline.Pipeline, "_case_package", lambda *a: pytest.fail("A/B/C ran during Short-only"))
    monkeypatch.setattr(pipeline.Pipeline, "_house_plan", lambda *a: pytest.fail("house ran during Short-only"))
    seen = []
    def case_file(self, review, key, vid, source, offset, case, **kwargs):
        seen.append(kwargs)
        return case
    monkeypatch.setattr(pipeline.Pipeline, "_with_case_file", case_file)
    test_short_only_bundle_has_one_cover_and_review_receipt(tmp_path, monkeypatch, True)
    assert seen == [{"concepts": False}]


def test_named_case_no_output_is_failure_but_dry_run_is_not(monkeypatch):
    class Fake:
        cfg = SimpleNamespace(get=lambda *a: "manual")
        def run_case(self, *a, **kw): return None
        def close(self): pass
        def cleanup(self): pass
    monkeypatch.setattr(cli, "Pipeline", Fake)
    monkeypatch.setattr(cli, "setup_logging", lambda *a: None)
    args = argparse.Namespace(case="video:100", short_only=True, daily=False, moment=None,
                              dry_run=False, verbose=False, limit=None, revisit_reason=None)
    assert cli.cmd_run(args) == 1
    args.dry_run = True
    assert cli.cmd_run(args) == 0


def test_receipt_names_the_actual_case_not_a_globbed_folder(tmp_path, monkeypatch):
    review = tmp_path / "review"
    class Fake:
        cfg = SimpleNamespace(get=lambda *a: "manual")
        def run_at(self, *a, **kw):
            return {"case_key": "video:100", "review_dir": review, "short": {"title": "Kept"}}
        def close(self): pass
        def cleanup(self): pass
    monkeypatch.setattr(cli, "Pipeline", Fake)
    monkeypatch.setattr(cli, "setup_logging", lambda *a: None)
    args = argparse.Namespace(case=None, at="video:105", short_only=True, daily=False, moment=None,
                              dry_run=False, verbose=False, limit=None, revisit_reason=None,
                              receipt=str(tmp_path / "receipt.json"))
    assert cli.cmd_run(args) == 0
    assert json.loads(Path(args.receipt).read_text()) == {
        "requested": "video:105", "results": [{"case_key": "video:100", "review_dir": str(review.resolve())}]}
