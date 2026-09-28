from copy import deepcopy
from dataclasses import asdict, replace
from importlib.resources import files
import json
from uuid import uuid4

import pytest

from texas_case_scout.availability import generate_queries, is_current, render_report, research_digest, validate_availability
from texas_case_scout.cli import main
from texas_case_scout.models import CandidateCase, SourceReference
from texas_case_scout.research import ARREST_FIELDS, MEDIA_TYPES
from texas_case_scout.store import CandidateStore, StoreError

STAMP = "2026-09-10T22:00:00Z"
URL = "https://example.invalid/case-evidence"


def candidate():
    c = CandidateCase(title="Synthetic case", defendant_name="Jane Doe", county="Test",
        created_at="2026-09-10T20:00:00Z", updated_at="2026-09-10T21:00:00Z")
    research = dict(schema_version=1, case_id=c.case_id, subject_name=c.defendant_name,
        checked_at="2026-09-10T21:00:00Z", status="SENTENCED_APPEAL_CHECK_NEEDED",
        conclusion=dict(stage="SENTENCED", reason="Synthetic sentence release.", fact_ids=["sentence"]),
        appeal=dict(status="NOT_CHECKED", checks=[], fact_ids=[], limitations="Docket unreviewed."),
        sources=[asdict(SourceReference(URL, "Fixture release", retrieved_at=c.updated_at))],
        facts=[dict(id="sentence", field="sentence", value="Life", source_urls=[URL])],
        arrest_fields={key: [] for key in ARREST_FIELDS}, arrest_story=[],
        media={key:dict(rating="UNKNOWN", reason="Unverified.", fact_ids=[]) for key in MEDIA_TYPES},
        missing_information=["Docket and arrest"])
    return replace(c, research=research)


def report(c=None):
    c = c or candidate()
    return dict(schema_version=1, case_id=c.case_id, subject_name=c.defendant_name,
        checked_at=STAMP, research_sha256=research_digest(c.research), review_status="CHECKED",
        sources=[asdict(SourceReference(URL, "Publisher fixture", kind="footage", retrieved_at=STAMP))],
        checks=[dict(query='"Jane Doe" bodycam -site:youtube.com', method="public_web_index",
            checked_at=STAMP, source_urls=[URL], outcome="Found a report of video.", limitations="Content not inspected.")],
        leads=[dict(id="incident", media_type="BODYCAM", scope="INCIDENT", event="2020 incident; separate from later arrest",
            level="PUBLISHER_REPORT", summary="Publisher reports released incident video.", source_urls=[URL],
            media_url=None, inspection=None, limitations="No inspection or proof of complete coverage.")],
        custodians=[dict(name="Synthetic Police", role="Incident response", media_types=["BODYCAM"],
            basis="AGENCY_ROLE_INFERENCE", reason="Responding agency is a lead only.", source_urls=[URL],
            retention="UNKNOWN", access="UNKNOWN")], missing_information=["Arrest video, retention and access unknown."])


@pytest.mark.parametrize("bad", [
    lambda r:r["leads"][0].update(source_urls=[]),
    lambda r:r["leads"][0].update(source_urls=["https://unlisted.invalid"]),
    lambda r:r["leads"][0].update(level="EXISTS"),
    lambda r:r["leads"][0].update(level="PUBLIC_CLIP_INSPECTED"),
    lambda r:r["leads"][0].update(level="NEWS_COVERAGE_ONLY"),
    lambda r:r["leads"][0].update(media_type="CAMERA"),
    lambda r:r["leads"][0].update(scope="UNKNOWN"),
    lambda r:r["leads"][0].update(event=" "),
    lambda r:r["leads"][0].update(inspection={}),
    lambda r:r["leads"].append(deepcopy(r["leads"][0])),
    lambda r:r["leads"][0].update(media_url="file:///secret"),
    lambda r:r["leads"][0].update(media_url="https://user:password@example.invalid/video"),
    lambda r:r["leads"][0].update(media_url="https://www.youtube.com/watch?v=fixture"),
    lambda r:r["sources"][0].update(url="https://www.youtube-nocookie.com/embed/fixture"),
    lambda r:r["sources"].append(deepcopy(r["sources"][0])),
    lambda r:r["sources"][0].update(retrieved_at="2026-09-11T00:00:00Z"),
    lambda r:r["custodians"][0].update(source_urls=[]),
    lambda r:r["custodians"][0].update(retention="AVAILABLE"),
    lambda r:r["custodians"][0].update(access="RELEASABLE"),
    lambda r:r["checks"][0].update(method="official_docket"),
    lambda r:r["checks"][0].update(source_urls=["https://unlisted.invalid"]),
    lambda r:r["checks"][0].update(checked_at="2026-09-11T00:00:00Z"),
    lambda r:r.update(checks=[]),
    lambda r:r.update(review_status="NO_FOOTAGE_EXISTS"),
    lambda r:r.update(review_status="HELD_PENDING_SENTENCE"),
    lambda r:r.update(research_sha256="bad"),
    lambda r:r.update(checked_at="2026-09-10"),
    lambda r:r.update(schema_version=True),
    lambda r:r.update(missing_information=[]),
])
def test_reject_unsupported_provenance_availability_and_access_claims(bad):
    r = report()
    bad(r)
    with pytest.raises(ValueError):
        validate_availability(r)


def test_inspected_clips_require_specific_evidence_and_cannot_prove_audio_from_frames():
    r = report()
    lead = r["leads"][0]
    lead.update(level="PUBLIC_CLIP_INSPECTED", media_url="https://example.invalid/clip.mp4",
        inspection=dict(method="sampled_frames", checked_at=STAMP, observations="Camera overlay and street visible.", coverage="EXCERPT"))
    validate_availability(r)
    lead["inspection"]["coverage"] = "FULL"
    with pytest.raises(ValueError, match="full"):
        validate_availability(r)
    lead["inspection"]["coverage"] = "EXCERPT"
    lead["media_type"] = "911_AUDIO"
    with pytest.raises(ValueError, match="audio"):
        validate_availability(r)
    lead["inspection"]["method"] = "playback"
    lead["inspection"]["observations"] = "Heard the incident call in this synthetic fixture."
    validate_availability(r)


def test_no_result_is_bounded_unknown_and_missing_fields_are_explicit():
    r = report()
    r.update(leads=[], custodians=[])
    r["checks"][0].update(source_urls=[], outcome="No attributable result in these two queries.")
    validate_availability(r)
    assert "UNKNOWN" == report()["custodians"][0]["retention"]


def test_persistence_reopen_replay_sources_and_research_invalidation(tmp_path):
    c = candidate()
    r = report(c)
    path = tmp_path / "cases.db"
    with CandidateStore(path) as store:
        store.save(c)
        saved = store.save_availability_batch([r])[0]
        assert saved.case_id == c.case_id and saved.first_seen == c.first_seen
        assert saved.research == c.research and is_current(saved)
        assert saved.online_footage_status == "reviewed" and saved.youtube_saturation_status == "not_checked"
        assert saved.opportunity_score is None and len(saved.sources) == 1
        assert store.save_availability_batch([r])[0] == saved
    with CandidateStore(path) as store:
        restored = store.get(c.case_id)
        assert restored.availability == r
        merged, matched = store.ingest(replace(c, case_id=str(uuid4()), research=None,
            sources=[SourceReference(URL, "Same release")]))
        assert matched and merged.availability == r and store.count() == 1
        newer = deepcopy(c.research)
        newer.update(checked_at="2026-09-10T23:00:00Z")
        changed = store.save_research_batch([newer])[0]
        assert changed.availability == r and not is_current(changed)
        with pytest.raises(ValueError, match="current research"):
            store.save_availability_batch([r])
        output = render_report([changed])
        assert "**False**" in output and "PUBLISHER_REPORT" in output and URL in output


def test_batch_rolls_back_missing_wrong_subject_and_same_name_other_case(tmp_path):
    c, other = candidate(), candidate()
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(c)
        with pytest.raises(StoreError):
            store.save_availability_batch([report(c), report(other)])
        assert store.get(c.case_id).availability is None
        store.save(other)
        wrong = report(other)
        wrong["research_sha256"] = research_digest(c.research)
        with pytest.raises(ValueError, match="current research"):
            store.save_availability_batch([report(c), wrong])
        assert store.get(c.case_id).availability is None
        wrong = report(c)
        wrong["subject_name"] = "Other Person"
        with pytest.raises(ValueError, match="identity"):
            store.save_availability_batch([wrong])


def test_batch_bounds_duplicates_and_staleness(tmp_path):
    c = candidate()
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(c)
        for rows in ([], [report(c)] * 11, [report(c)] * 2):
            with pytest.raises(ValueError):
                store.save_availability_batch(rows)
        latest = report(c)
        latest["checked_at"] = "2026-09-10T23:00:00Z"
        store.save_availability_batch([latest])
        with pytest.raises(ValueError, match="newer"):
            store.save_availability_batch([report(c)])
        assert store.get(c.case_id).availability == latest


def test_pending_cases_remain_held_and_cannot_generate_media_queries(tmp_path):
    c = candidate()
    research = deepcopy(c.research)
    research.update(status="ACTIVE_PROSECUTION")
    research["conclusion"]["stage"] = "CONVICTED"
    c = replace(c, research=research)
    with pytest.raises(ValueError, match="pending"):
        generate_queries(c)
    with CandidateStore(tmp_path / "cases.db") as store:
        store.save(c)
        r = report(c)
        with pytest.raises(ValueError, match="held"):
            store.save_availability_batch([r])
        r.update(review_status="HELD_PENDING_SENTENCE", leads=[], custodians=[], checks=[])
        saved = store.save_availability_batch([r])[0]
        assert saved.online_footage_status == "not_checked" and is_current(saved)


def test_cli_plan_import_show_and_legacy_gate(tmp_path, capsys):
    c = candidate()
    path = tmp_path / "cases.db"
    data = tmp_path / "availability.json"
    data.write_text(json.dumps([report(c)]), encoding="utf-8")
    missing = tmp_path / "missing.db"
    assert main(["--db", str(missing), "footage", "--input", str(data)]) == 2
    assert not missing.exists()
    with CandidateStore(path) as store:
        store.save(c)
    before = path.read_bytes()
    assert main(["--db", str(path), "footage", "--queries", c.case_id]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert len(plan["queries"]) == 2 and plan["search_performed"] is False
    assert all("-site:youtube.com" in q for q in plan["queries"])
    assert path.read_bytes() == before
    assert main(["--db", str(path), "footage", "--queries", str(uuid4())]) == 1
    capsys.readouterr()
    assert main(["--db", str(path), "footage", "--input", str(data)]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1
    assert main(["--db", str(path), "show", c.case_id]) == 0
    assert json.loads(capsys.readouterr().out)["availability"] == report(c)
    config = json.loads(files("texas_case_scout").joinpath("defaults/TEXAS_CASE_SCOUT_V1.json").read_text(encoding="utf-8"))
    config["config_version"] = 2
    config["capabilities"]["research"] = False
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps(config), encoding="utf-8")
    assert main(["--config", str(legacy), "--db", str(path), "footage", "--input", str(data)]) == 2
