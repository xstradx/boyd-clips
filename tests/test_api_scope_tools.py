"""Standalone tools and the pipeline bill model calls to their own case, never the shared daily bucket."""
import json
import sys
from pathlib import Path

import pytest

from boydclips import llm
from test_api_spend import SCHEMA, backend

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

KEY = "F8XrPJKyRE0:10271"


@pytest.fixture(autouse=True)
def _clean():
    llm.set_case("")
    yield
    llm.set_case("")


def _ledger(tmp_path):
    return json.loads((tmp_path / "spend.json").read_text())


def _call(be):
    be.complete("sys", "user", SCHEMA, "t")


def test_case_scope_restores_previous():
    assert llm.spend_key().startswith("unscoped:")
    with llm.case_scope("a:1"):
        assert llm.spend_key() == "a:1"
    assert llm.spend_key().startswith("unscoped:")


def test_house_plan_scopes_to_case(tmp_path, monkeypatch):
    import house_plan
    be = backend(tmp_path)
    folder = tmp_path / "2023-11-06_F8XrPJKyRE0_10271_house"
    folder.mkdir()
    monkeypatch.setattr(house_plan, "_main_locked", lambda a: (_call(be), 0)[1])
    assert house_plan.main([str(folder)]) == 0
    assert list(_ledger(tmp_path)) == [KEY]
    assert llm.spend_key().startswith("unscoped:")        # cleared at exit


def test_package_case_scopes_to_case(tmp_path, monkeypatch):
    import package_case
    be = backend(tmp_path)
    folder = tmp_path / "2023-11-06_F8XrPJKyRE0_10271"
    folder.mkdir()
    monkeypatch.setattr(package_case, "_main_locked", lambda a, r: (_call(be), 0)[1])
    monkeypatch.setattr(sys, "argv", ["package_case.py", "casefile", str(folder)])
    assert package_case.main() == 0
    assert list(_ledger(tmp_path)) == [KEY]
    assert llm.spend_key().startswith("unscoped:")


def test_house_watch_scopes_to_case(tmp_path, monkeypatch):
    import house_watch
    be = backend(tmp_path)
    folder = tmp_path / "2023-11-06_F8XrPJKyRE0_10271_house"
    folder.mkdir()
    monkeypatch.setattr(house_watch, "main", lambda argv=None: (_call(be), 0)[1])
    assert house_watch.scoped_main([str(folder), "--reuse"]) == 0
    assert list(_ledger(tmp_path)) == [KEY]
    assert llm.spend_key().startswith("unscoped:")


def test_docket_level_call_stays_unscoped(tmp_path):
    be = backend(tmp_path)
    be.cap_unscoped_usd = 0
    _call(be)
    assert [k.split(":")[0] for k in _ledger(tmp_path)] == ["unscoped"]


def test_pipeline_clears_case_after_attempt(monkeypatch):
    from boydclips import pipeline
    seen = {}

    def fake(self, *a, **k):
        llm.set_case("v:1")
        seen["inside"] = llm.spend_key()
        raise RuntimeError("boom")

    monkeypatch.setattr(pipeline.Pipeline, "_produce_attempt_scoped", fake)
    with pytest.raises(RuntimeError):
        pipeline.Pipeline._produce_attempt(object.__new__(pipeline.Pipeline), None, None, None)
    assert seen["inside"] == "v:1"
    assert llm.spend_key().startswith("unscoped:")
