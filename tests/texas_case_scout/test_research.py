from copy import deepcopy
from dataclasses import asdict, replace
import json
from uuid import uuid4

import pytest

from texas_case_scout.cli import main
from texas_case_scout.config import load_config
from texas_case_scout.models import CandidateCase, SourceReference
from texas_case_scout.research import ARREST_FIELDS, MEDIA_TYPES, render_report, validate_report
from texas_case_scout.store import CandidateStore, StoreError

STAMP = "2026-09-10T21:00:00+00:00"
URL = "https://example.invalid/official-release"


def case():
    return CandidateCase(title="Synthetic murder case", defendant_name="Jane Doe", county="Test",
        case_status="concluded", conclusion_date="2026-08-01", conviction_date="2026-08-01",
        crime="murder", development_date_basis="explicit", created_at="2026-09-10T20:00:00Z",
        updated_at="2026-09-10T20:00:00Z", sources=[SourceReference(URL, "Fixture")])


def report(candidate=None):
    candidate = candidate or case()
    return dict(schema_version=1, case_id=candidate.case_id, subject_name=candidate.defendant_name,
        checked_at=STAMP, status="SENTENCED_APPEAL_CHECK_NEEDED",
        conclusion=dict(stage="SENTENCED", reason="Release confirms sentence.", fact_ids=["sentence"]),
        appeal=dict(status="NO_ACTIVE_APPEAL_FOUND", fact_ids=[], limitations="Index only; docket review needed.",
            checks=[dict(query='"Jane Doe" appeal', method="public_web_index", checked_at=STAMP,
                source_urls=[], outcome="No matched record found", limitations="Not a complete docket check")]),
        sources=[asdict(SourceReference(URL, "Official fixture", kind="disposition", retrieved_at=STAMP))],
        facts=[dict(id="sentence", field="sentence", value="40 years", source_urls=[URL]),
               dict(id="arrest", field="arrest_date_time", value="2020-05-01, exact time unknown", source_urls=[URL])],
        arrest_fields={field: ["arrest"] if field == "arrest_date_time" else [] for field in ARREST_FIELDS},
        arrest_story=[dict(order=1, when="2020-05-01", text="Police arrested the defendant.", fact_ids=["arrest"], source_urls=[URL])],
        media={kind:dict(rating="UNKNOWN", reason="No supporting evidence.", fact_ids=[]) for kind in MEDIA_TYPES},
        missing_information=["Arrest time and complete appeal docket"])


@pytest.mark.parametrize("bad", [
    lambda r:r["facts"][0].update(source_urls=[]),
    lambda r:r["facts"][0].update(source_urls=["https://unlisted.invalid"]),
    lambda r:r["facts"].append(deepcopy(r["facts"][0])),
    lambda r:r["appeal"].update(status="NO APPEAL"),
    lambda r:r["appeal"].update(status="NO_APPEAL"),
    lambda r:r["appeal"].update(checks=[]),
    lambda r:r["appeal"].update(status="ACTIVE_APPEAL_FOUND"),
    lambda r:r.update(status="FINISHED_STRONG_CANDIDATE"),
    lambda r:r["conclusion"].update(stage="CONVICTED"),
    lambda r:r["arrest_fields"].pop("swat"),
    lambda r:r["arrest_story"][0].update(fact_ids=["unproven"]),
    lambda r:r["arrest_story"][0].update(source_urls=[]),
    lambda r:r["arrest_story"][0].update(order=2),
    lambda r:r["media"].pop("BODYCAM"),
    lambda r:r["media"]["BODYCAM"].update(rating="HIGH"),
    lambda r:r["media"]["BODYCAM"].update(rating="EXISTS"),
    lambda r:r["media"]["BODYCAM"].update(available=True),
    lambda r:r.update(checked_at="2026-09-10"),
])
def test_reject_unsupported_facts_statuses_and_media_claims(bad):
    r = report()
    bad(r)
    with pytest.raises(ValueError):
        validate_report(r)


def test_missing_fields_are_unknown_and_prediction_has_provenance():
    r = report()
    r["media"]["BODYCAM"] = dict(rating="MEDIUM", reason="Arrest interaction may have been recorded.", fact_ids=["arrest"])
    validate_report(r)
    assert r["arrest_fields"]["swat"] == []
    assert r["appeal"]["status"] == "NO_ACTIVE_APPEAL_FOUND"


def test_all_six_statuses_have_valid_evidence_paths():
    for status, stage, appeal in [
        ("UNKNOWN", "UNKNOWN", "NOT_CHECKED"),
        ("CONVICTION_OR_SENTENCE_UNVERIFIED", "CONVICTED", "UNKNOWN"),
        ("ACTIVE_PROSECUTION", "CONVICTED", "NOT_CHECKED"),
        ("ACTIVE_APPEAL_FOUND", "SENTENCED", "ACTIVE_APPEAL_FOUND"),
        ("FINISHED_STRONG_CANDIDATE", "SENTENCED", "NO_ACTIVE_APPEAL_FOUND"),
        ("SENTENCED_APPEAL_CHECK_NEEDED", "SENTENCED", "NO_ACTIVE_APPEAL_FOUND"),
    ]:
        r = report()
        r.update(status=status)
        r["conclusion"]["stage"] = stage
        r["appeal"].update(status=appeal, fact_ids=["sentence"])
        r["appeal"]["checks"][0].update(method="official_docket", source_urls=[URL])
        validate_report(r)


def test_research_persists_reopens_and_discovery_replay_preserves_status(tmp_path):
    candidate = case()
    r = report(candidate)
    r.update(status="ACTIVE_PROSECUTION")
    r["conclusion"]["stage"] = "CONVICTED"
    r["appeal"]["status"] = "NOT_CHECKED"
    path = tmp_path / "cases.db"
    with CandidateStore(path) as store:
        store.save(candidate)
        store.save_research_batch([r])
    with CandidateStore(path) as store:
        current = store.get(candidate.case_id)
        assert current.research == r and current.first_seen == candidate.first_seen
        assert current.case_status == "pending" and current.conclusion_date is None
        replay, merged = store.ingest(replace(candidate, case_id=str(uuid4())))
        assert merged and store.count() == 1
        assert replay.research == r and replay.case_status == "pending"
        assert replay.youtube_saturation_status == "not_checked" and replay.opportunity_score is None
        output = render_report([replay])
        assert URL in output and "Unknown arrest fields" in output and "not availability" in output


def test_batch_is_atomic_existing_only_and_cannot_cross_case_identity(tmp_path):
    candidate = case()
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(candidate)
        with pytest.raises(StoreError):
            store.save_research_batch([report(candidate), report()])
        assert store.get(candidate.case_id).research is None
        wrong = report(candidate)
        wrong["subject_name"] = "Different Defendant"
        with pytest.raises(ValueError, match="identity"):
            store.save_research_batch([wrong])
        assert store.count() == 1


def test_bound_duplicate_and_stale_reports_rejected(tmp_path):
    candidate = case()
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(candidate)
        for rows in [[], [report(candidate)] * 11, [report(candidate)] * 2]:
            with pytest.raises(ValueError):
                store.save_research_batch(rows)
        r = report(candidate)
        r["checked_at"] = "2026-09-10T22:00:00Z"
        store.save_research_batch([r])
        with pytest.raises(ValueError, match="newer"):
            store.save_research_batch([report(candidate)])


def test_cli_import_and_legacy_config_research_gate(tmp_path, capsys):
    candidate = case()
    path = tmp_path / "cases.db"
    data = tmp_path / "reports.json"
    data.write_text(json.dumps([report(candidate)]))
    with CandidateStore(path) as store:
        store.save(candidate)
    assert main(["--db", str(path), "research", "--input", str(data)]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1
    from importlib.resources import files
    config = json.loads(files("texas_case_scout").joinpath("defaults/TEXAS_CASE_SCOUT_V1.json").read_text())
    config["config_version"] = 2
    config["capabilities"]["research"] = False
    config["capabilities"]["youtube_search"] = False
    config["capabilities"]["scoring"] = False
    cfg = tmp_path / "legacy.json"
    cfg.write_text(json.dumps(config))
    assert not load_config(cfg).research_enabled
    assert main(["--config", str(cfg), "--db", str(path), "research", "--input", str(data)]) == 2
    missing = tmp_path / "missing.db"
    assert main(["--db", str(missing), "research", "--input", str(data)]) == 2
    assert not missing.exists()
