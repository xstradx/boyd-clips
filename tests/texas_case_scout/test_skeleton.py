from dataclasses import replace
from importlib.resources import files
import json
import sqlite3

import pytest

from texas_case_scout import SCHEMA_VERSION, SYSTEM_VERSION
from texas_case_scout.cli import main
from texas_case_scout.config import load_config
from texas_case_scout.models import CandidateCase, SourceReference
from texas_case_scout.store import APPLICATION_ID, CandidateStore, StoreError


def example_case():
    return CandidateCase(
        title="Synthetic concluded case — test fixture only",
        county="Example County", court="Example District Court", case_number="TEST-001",
        defendant_name="Synthetic Person", charges=["Example charge"],
        case_status="concluded", conclusion_date="2026-09-01", disposition="Example disposition",
        sources=[SourceReference(url="https://example.invalid/cases/1", title="Synthetic source")],
    )


def default_data():
    return json.loads(files("texas_case_scout").joinpath("defaults/TEXAS_CASE_SCOUT_V1.json").read_text())


def test_packaged_defaults_are_versioned_offline_and_side_effect_free(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_config()
    assert cfg.system_version == "TEXAS_CASE_SCOUT_V1"
    assert cfg.schema_version == SCHEMA_VERSION
    assert cfg.database_path == tmp_path / "state/texas_case_scout/v1/cases.sqlite3"
    assert default_data()["capabilities"]["live_discovery"] is True
    assert default_data()["capabilities"]["research"] is True
    assert cfg.config_version == 4
    assert cfg.youtube_enabled and cfg.scoring_enabled
    assert default_data()["capabilities"]["records_requests"] is False
    assert list(tmp_path.iterdir()) == []


def test_custom_config_and_db_override_paths(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    path = config_dir / "scout.json"
    path.write_text(json.dumps(default_data()))
    assert load_config(path).database_path == config_dir / "state/texas_case_scout/v1/cases.sqlite3"
    assert load_config(path, database_path=tmp_path / "custom.db").database_path == tmp_path / "custom.db"


@pytest.mark.parametrize("key,value", [
    ("system_version", "BOYD_EDITORIAL_V2"), ("config_version", 5),
    ("schema_version", True), ("jurisdiction", "CA"), ("database_path", ""),
    ("database_path", ":memory:"), ("unexpected", 1),
])
def test_invalid_config_rejected(tmp_path, key, value):
    data = default_data()
    data[key] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_config(path)


@pytest.mark.parametrize("capability", ["live_discovery", "research", "youtube_search", "scoring", "records_requests"])
def test_phase_one_cannot_enable_capabilities(tmp_path, capability):
    data = default_data()
    data["config_version"] = 1
    data.pop("discovery")
    data["capabilities"]["live_discovery"] = False
    data["capabilities"]["research"] = False
    data["capabilities"]["youtube_search"] = False
    data["capabilities"]["scoring"] = False
    data["capabilities"][capability] = True
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="false"):
        load_config(path)


def test_candidate_json_roundtrip_and_unknown_defaults():
    case = example_case()
    assert CandidateCase.from_dict(json.loads(json.dumps(case.to_dict()))) == case
    assert case.arrest_research_status == "not_researched"
    assert case.footage_likelihood == "unknown"
    assert case.online_footage_status == case.youtube_saturation_status == "not_checked"
    assert case.opportunity_score is case.youtube_video_count is case.scoring_version is None
    assert case.case_id != example_case().case_id


@pytest.mark.parametrize("changes", [
    {"title": " "}, {"case_id": "../../pipeline.db"}, {"jurisdiction": "FL"},
    {"schema_version": 2}, {"charges": "Example"}, {"case_status": "convicted"},
    {"conclusion_date": "2026-02-30"}, {"case_status": "pending"},
    {"created_at": "2026-09-01T12:00:00"}, {"updated_at": "2000-01-01T00:00:00+00:00"},
    {"sources": ["https://example.invalid"]}, {"opportunity_score": 0},
    {"youtube_video_count": 0}, {"footage_likelihood": "likely"},
])
def test_invalid_or_unperformed_candidate_claims_rejected(changes):
    with pytest.raises(ValueError):
        replace(example_case(), **changes)


def test_source_and_unknown_fields_rejected():
    with pytest.raises(ValueError):
        SourceReference(url="file:///local", title="Bad source")
    with pytest.raises(ValueError):
        CandidateCase.from_dict({"title": "Synthetic", "boyd_score": 100})


def test_persistence_reopen_update_identity_and_parameterized_lookup(tmp_path):
    path = tmp_path / "scout/cases.db"
    case = example_case()
    with CandidateStore(path) as store:
        store.save(case)
        store.save(case)
        assert store.count() == 1
        assert store.get("' OR 1=1 --") is None
        assert store.get("missing") is None
    updated = replace(case, title="Updated synthetic title", updated_at="2099-01-01T00:00:00+00:00")
    with CandidateStore(path) as reopened:
        assert reopened.get(case.case_id) == case
        reopened.save(updated)
        assert reopened.list_candidates() == [updated]
        assert reopened.count() == 1
    with sqlite3.connect(path) as connection:
        assert connection.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("SELECT jurisdiction, case_status FROM candidates").fetchone() == ("TX", "concluded")


def test_invalid_update_rolls_back_and_nested_mutation_is_revalidated(tmp_path):
    case = example_case()
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(case)
        with pytest.raises(StoreError, match="immutable"):
            store.save(replace(case, created_at="2000-01-01T00:00:00+00:00"))
        assert store.get(case.case_id) == case
        case.charges.append(123)
        with pytest.raises(ValueError):
            store.save(case)
        assert store.get(case.case_id).charges == ["Example charge"]


@pytest.mark.parametrize("database_kind", ["boyd", "view_only", "future"])
def test_foreign_and_future_databases_are_refused_unchanged(tmp_path, database_kind):
    path = tmp_path / "foreign.db"
    with sqlite3.connect(path) as conn:
        if database_kind == "boyd":
            conn.execute("CREATE TABLE cases (case_key TEXT PRIMARY KEY, payload TEXT)")
            conn.execute("INSERT INTO cases VALUES ('boyd-fixture', '{}')")
        elif database_kind == "view_only":
            conn.execute("CREATE VIEW unrelated AS SELECT 1")
        else:
            conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            conn.execute("PRAGMA user_version = 2")
    before = path.read_bytes()
    with pytest.raises(StoreError):
        CandidateStore(path)
    assert path.read_bytes() == before


def test_cli_scout_show_refresh_and_missing_case(tmp_path, capsys):
    path = tmp_path / "cases.db"
    args = ["--db", str(path)]
    assert main(args + ["scout"]) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["status"] == "scaffold_only"
    assert response["discovery_performed"] is False
    assert response["candidate_count"] == 0
    case = example_case()
    with CandidateStore(path) as store:
        store.save(case)
    assert main(args + ["show", case.case_id]) == 0
    assert json.loads(capsys.readouterr().out) == case.to_dict()
    before = path.read_bytes()
    assert main(args + ["refresh", case.case_id]) == 3
    assert json.loads(capsys.readouterr().out)["refresh_performed"] is False
    assert path.read_bytes() == before
    for command in ("show", "refresh"):
        assert main(args + [command, "missing"]) == 1
        assert json.loads(capsys.readouterr().err)["status"] == "not_found"


def test_cli_missing_database_and_bad_config_leave_no_store(tmp_path, capsys):
    path = tmp_path / "absent.db"
    assert main(["--db", str(path), "show", "missing"]) == 1
    assert not path.exists()
    assert json.loads(capsys.readouterr().err)["status"] == "not_found"
    bad = tmp_path / "bad.json"
    bad.write_text("{bad json")
    assert main(["--config", str(bad), "--db", str(path), "scout"]) == 2
    assert json.loads(capsys.readouterr().err)["status"] == "error"
    assert not path.exists()


def test_cli_help_and_required_subcommand_do_not_create_files(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as result:
        main(["--help"])
    assert result.value.code == 0
    assert "refresh" in capsys.readouterr().out
    with pytest.raises(SystemExit) as result:
        main([])
    assert result.value.code == 2
    assert list(tmp_path.iterdir()) == []
