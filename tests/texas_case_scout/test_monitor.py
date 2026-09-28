import copy
import hashlib
import json
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest

from texas_case_scout import cli
from texas_case_scout.models import CandidateCase
from texas_case_scout.monitor import (
    MonitorStore, SOURCE_THREAD_ID, extract_leads, monitor_database_path,
    production_status, validate_review, write_board,
)
from texas_case_scout.store import CandidateStore, StoreError

STAMP = "2026-09-12T18:00:00+00:00"


def structured_message(incidents):
    payload = {"type": "TX_BODYCAM_MONITOR_V1", "incidents": incidents}
    return "Daily result.\n```tx-bodycam-monitor-v1\n" + json.dumps(payload) + "\n```"


def snapshot(text, *, message_id="message-1", has_more=False, truncated=False,
             updated_at=100.0):
    return {
        "thread": {"id": SOURCE_THREAD_ID, "updatedAt": updated_at},
        "page": {"hasMore": has_more, "nextCursor": None},
        "turns": [{"items": [{
            "type": "agentMessage", "id": message_id,
            "text": text, "truncated": truncated,
        }]}],
    }


def recording(recording_id, url, *, officer="Officer A", camera=None,
              method="metadata_only", event_match="MATCHED", access="PUBLIC_PAGE"):
    return {
        "recording_id": recording_id, "url": url, "agency": "Example Police",
        "officer_id": officer, "camera_id": camera, "recording_type": "BODYCAM",
        "duration_seconds": 300, "access": access,
        "inspection": {"method": method, "checked_at": STAMP,
                       "event_match": event_match,
                       "coverage": "FULL" if method == "playback" else "UNKNOWN",
                       "observations": "Official page identifies this camera and event."},
        "source_urls": [url],
    }


def review(tmp_path, recordings=None):
    recordings = recordings or [
        recording("a", "https://police.example/video-a"),
        recording("b", "https://police.example/video-b", officer="Officer B"),
        recording("c", "https://police.example/video-c", officer="Officer C"),
    ]
    urls = [item["url"] for item in recordings]
    return {
        "schema_version": 1, "review_id": str(uuid4()), "checked_at": STAMP,
        "lead_ref": None, "case_link": None, "title": "Example incident",
        "identity": {
            "incident_key": "example|2026-09-10|100-main", "incident_number": None,
            "date": "2026-09-10", "approximate_time": "12:00",
            "location": "100 Main Street", "description": "One specific police response.",
            "agencies": ["Example Police"], "source_urls": [urls[0]],
        },
        "sources": [{"url": url, "title": f"Official media {index}"}
                    for index, url in enumerate(urls)],
        "searches": [{"query": "bounded query", "outcome": "Official pages located.",
                      "source_urls": urls}],
        "recordings": recordings,
        "inventory": {
            "basis": "OFFICIAL_PARTIAL", "source_urls": [urls[0]],
            "expected_cameras": [{
                "camera_key": f"example:{item['camera_id'] or item['officer_id']}:{item['recording_type']}",
                "agency": item["agency"], "officer_id": item["officer_id"],
                "camera_id": item["camera_id"], "recording_type": item["recording_type"],
                "publicly_obtainable": "YES", "recording_ids": [item["recording_id"]],
            } for item in recordings],
            "known_missing": [],
            "notes": "Official publisher pages identify these cameras, not every responder.",
        },
        "local_assets": [],
        "sync": {"status": "NOT_CHECKED", "method": None, "checked_at": None,
                 "recording_ids": [], "evidence_path": None,
                 "notes": "No local files or sync evidence."},
        "missing_information": ["Complete responding-camera inventory is unknown."],
    }


def test_structured_contract_accepts_unscored_and_empty_messages():
    leads, error = extract_leads(structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "Lead text", "score": None}
    ]))
    assert error is None and leads[0]["score"] is None
    assert extract_leads(structured_message([])) == ([], None)


def test_snapshot_import_is_replay_safe_and_preserves_unparsed(tmp_path):
    path = tmp_path / "monitor.db"
    content = structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "Lead", "score": 90}
    ])
    with MonitorStore(path) as store:
        first = store.import_snapshot(snapshot(content))
        replay = store.import_snapshot(snapshot(content))
        unparsed = store.import_snapshot(snapshot("ordinary answer", message_id="message-2"))
        queue = store.list_queue(include_unparsed=True)
    assert (first["new_messages"], first["new_leads"]) == (1, 1)
    assert (replay["new_messages"], replay["new_leads"]) == (0, 0)
    assert unparsed["unparsed_message_ids"] == []
    assert unparsed["nonlead_message_ids"] == ["message-2"]
    assert queue["unparsed_messages"][0]["message"]["text"] == "ordinary answer"


def test_acknowledgement_is_bound_to_exact_message_revision(tmp_path):
    path = tmp_path / "monitor.db"
    with MonitorStore(path) as store:
        store.import_snapshot(snapshot("ordinary answer"))
        first = store.list_queue(include_unparsed=True)["unparsed_messages"][0]
        store.acknowledge_message("message-1", "Reviewed setup text; no incident lead.")
        assert store.list_queue(include_unparsed=True)["unparsed_messages"] == []
        changed = snapshot("ordinary answer changed")
        store.import_snapshot(changed)
        current = store.list_queue(include_unparsed=True)["unparsed_messages"]
    assert len(current) == 1 and current[0]["sha"] != first["sha"]


def test_empty_structured_message_is_parsed_not_unparsed(tmp_path):
    with MonitorStore(tmp_path / "monitor.db") as store:
        result = store.import_snapshot(snapshot(structured_message([])))
        queue = store.list_queue(include_unparsed=True)
    assert result["new_messages"] == 1 and result["new_leads"] == 0
    assert result["unparsed_message_ids"] == [] and queue["unparsed_messages"] == []


@pytest.mark.parametrize("change", ["truncated", "has_more", "missing_turns"])
def test_incomplete_snapshot_is_refused_atomically(tmp_path, change):
    data = snapshot("**1. Example — 90/100**\ntext")
    if change == "truncated":
        data["turns"][0]["items"][0]["truncated"] = True
    elif change == "has_more":
        data["page"]["hasMore"] = True
    else:
        del data["turns"]
    with MonitorStore(tmp_path / "monitor.db") as store:
        with pytest.raises(ValueError):
            store.import_snapshot(data)
        assert store.list_queue()["leads"] == []


def test_foreign_monitor_database_is_refused(tmp_path):
    path = tmp_path / "foreign.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE unrelated(value TEXT)")
    with pytest.raises(StoreError, match="not a supported TX BODYCAM"):
        MonitorStore(path)


def test_matching_table_names_with_wrong_schema_are_refused(tmp_path):
    path = tmp_path / "lookalike.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE messages(value TEXT)")
        connection.execute("CREATE TABLE leads(value TEXT)")
        connection.execute("CREATE TABLE reviews(value TEXT)")
        connection.execute("CREATE TABLE acknowledgements(value TEXT)")
        connection.execute("CREATE INDEX idx_monitor_leads_active ON leads(value)")
        connection.execute("PRAGMA application_id=1414745393")
        connection.execute("PRAGMA user_version=1")
    with pytest.raises(StoreError, match="schema"):
        MonitorStore(path)


def test_missing_required_index_is_refused(tmp_path):
    path = tmp_path / "missing-index.db"
    with MonitorStore(path):
        pass
    with sqlite3.connect(path) as connection:
        connection.execute("DROP INDEX idx_monitor_leads_active")
    with pytest.raises(StoreError, match="index schema"):
        MonitorStore(path)


def test_three_metadata_urls_are_never_ready(tmp_path):
    value = review(tmp_path)
    validate_review(value)
    assert production_status(value) == "METADATA_ONLY"


def test_age_blocked_distinct_camera_pages_get_explicit_blocked_status(tmp_path):
    value = review(tmp_path, [
        recording("a", "https://police.example/a", officer="Officer A", access="ACCESS_BLOCKED"),
        recording("b", "https://police.example/b", officer="Officer B", access="ACCESS_BLOCKED"),
    ])
    validate_review(value)
    assert production_status(value) == "ACCESS_BLOCKED_MULTI_ANGLE"


def test_multiple_uploads_of_one_angle_count_once(tmp_path):
    value = review(tmp_path, [
        recording("mirror-a", "https://police.example/a", officer="Officer A", method="playback"),
        recording("mirror-b", "https://video.example/a", officer="Officer A", method="playback"),
    ])
    value["inventory"]["expected_cameras"] = [{
        "camera_key": "example:Officer A:BODYCAM", "agency": "Example Police",
        "officer_id": "Officer A", "camera_id": None, "recording_type": "BODYCAM",
        "publicly_obtainable": "YES", "recording_ids": ["mirror-a", "mirror-b"],
    }]
    validate_review(value)
    assert production_status(value) == "LOCATED_SINGLE_ANGLE"


def test_uninventoried_obscured_camera_does_not_inflate_angle_count(tmp_path):
    value = review(tmp_path, [
        recording("known", "https://police.example/known", officer=None,
                  camera="CAM-1", method="playback"),
        recording("obscured", "https://police.example/obscured", officer=None,
                  camera=None, method="playback"),
    ])
    value["recordings"][1]["inspection"]["observations"] = (
        "Playback verifies a bodycam, but device identity is obscured."
    )
    value["inventory"]["expected_cameras"] = [value["inventory"]["expected_cameras"][0]]
    validate_review(value)
    assert production_status(value) == "LOCATED_SINGLE_ANGLE"


def test_duplicate_url_and_wrong_event_controls(tmp_path):
    duplicate = review(tmp_path, [
        recording("a", "https://police.example/same", officer="Officer A"),
        recording("b", "https://police.example/other", officer="Officer B"),
    ])
    duplicate["recordings"][1]["url"] = "https://police.example/same"
    duplicate["recordings"][1]["source_urls"] = ["https://police.example/same"]
    with pytest.raises(ValueError, match="duplicate recording media identity"):
        validate_review(duplicate)
    wrong = review(tmp_path, [
        recording("a", "https://police.example/wrong", event_match="WRONG_EVENT")
    ])
    validate_review(wrong)
    assert production_status(wrong) == "WRONG_EVENT"


def test_youtube_url_aliases_cannot_fake_two_angles(tmp_path):
    value = review(tmp_path, [
        recording("a", "https://www.youtube.com/watch?v=abcdefghijk", officer="Officer A"),
        recording("b", "https://youtu.be/abcdefghijk", officer="Officer B"),
    ])
    with pytest.raises(ValueError, match="duplicate recording media identity"):
        validate_review(value)


def test_recording_from_another_agency_is_refused(tmp_path):
    value = review(tmp_path)
    value["recordings"][0]["agency"] = "Other Police"
    with pytest.raises(ValueError, match="belong to the incident"):
        validate_review(value)


def test_reviews_go_stale_when_same_message_changes(tmp_path):
    first_text = structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "First", "score": 90}
    ])
    second_text = structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "Changed", "score": 90}
    ])
    with MonitorStore(tmp_path / "monitor.db") as store:
        store.import_snapshot(snapshot(first_text, updated_at=100))
        lead = store.list_queue()["leads"][0]
        value = review(tmp_path)
        value["lead_ref"] = {"lead_id": lead["lead_id"], "lead_sha256": lead["sha"]}
        store.save_reviews([value])
        assert store.list_queue()["bundles"][0]["review_current"] is True
        store.import_snapshot(snapshot(second_text, updated_at=200))
        queue = store.list_queue()
    assert queue["bundles"][0]["production_status"] == "STALE_REVIEW"


def test_older_unseen_message_revision_cannot_reactivate_stale_lead(tmp_path):
    current = structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "NEW", "score": None}
    ])
    older = structured_message([
        {"incident_key": "agency:event", "title": "Incident", "text": "OLD", "score": None}
    ])
    with MonitorStore(tmp_path / "monitor.db") as store:
        store.import_snapshot(snapshot(current, updated_at=200))
        with pytest.raises(ValueError, match="older than"):
            store.import_snapshot(snapshot(older, updated_at=150))
        lead = store.list_queue()["leads"][0]
    assert lead["text"] == "NEW"


def test_names_cannot_link_but_active_scout_case_can(tmp_path):
    candidate = CandidateCase(title="Active case", defendant_name="Same Name", case_status="pending")
    cases_path = tmp_path / "cases.db"
    with CandidateStore(cases_path) as cases:
        cases.save(candidate)
        value = review(tmp_path)
        value["case_link"] = {"case_id": candidate.case_id, "match_basis": [{
            "field": "subject_name", "value": "Same Name",
            "source_urls": [value["sources"][0]["url"]],
        }], "notes": "Name only."}
        with MonitorStore(tmp_path / "monitor.db") as monitor:
            with pytest.raises(ValueError, match="names alone"):
                monitor.save_reviews([value], cases={candidate.case_id: candidate})
            value["case_link"]["match_basis"][0]["field"] = "incident_date_agency_location"
            value["case_link"]["notes"] = "Date, agency, and location match sourced event facts."
            assert monitor.save_reviews([value], cases={candidate.case_id: candidate}) == 1
    # The monitor link does not mutate or score the pending canonical case.
    with CandidateStore(cases_path) as cases:
        restored = cases.get(candidate.case_id)
    assert restored.case_status == "pending" and restored.evaluation is None


def test_fake_media_and_empty_receipts_never_yield_ready(tmp_path):
    recordings = [
        recording("a", "https://police.example/a", officer="Officer A", method="playback"),
        recording("b", "https://police.example/b", officer="Officer B", method="playback"),
        recording("c", "https://police.example/c", officer="Officer C", method="playback"),
    ]
    value = review(tmp_path, recordings)
    value["inventory"]["basis"] = "OFFICIAL_COMPLETE"
    evidence = tmp_path / "probe.json"
    evidence.write_text("{}", encoding="utf-8")
    sync = tmp_path / "sync.json"
    sync.write_text("{}", encoding="utf-8")
    assets = []
    for item in recordings:
        path = tmp_path / f"{item['recording_id']}.mp4"
        path.write_bytes(("video-" + item["recording_id"]).encode())
        assets.append({
            "recording_id": item["recording_id"], "path": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
            "duration_seconds": 300, "probe_checked_at": STAMP,
            "probe_evidence_path": str(evidence.resolve()),
        })
    value["local_assets"] = assets
    assert production_status(value) == "INCOMPLETE"
    value["sync"] = {"status": "VERIFIED", "method": "bwc_sync plus independent clock",
                     "checked_at": STAMP, "recording_ids": ["a", "b", "c"],
                     "evidence_path": str(sync.resolve()), "notes": "All three files aligned."}
    validate_review(value)
    assert production_status(value) == "INCOMPLETE"


def test_same_agency_and_date_different_locations_persist_separately(tmp_path):
    first = review(tmp_path)
    second = copy.deepcopy(first)
    second["review_id"] = str(uuid4())
    second["identity"]["incident_key"] = "example|2026-09-10|200-other"
    second["identity"]["location"] = "200 Other Street"
    second["title"] = "Different incident"
    with MonitorStore(tmp_path / "monitor.db") as store:
        assert store.save_reviews([first, second]) == 2
        queue = store.list_queue()
    assert len(queue["bundles"]) == 2


def test_same_incident_must_reuse_review_id(tmp_path):
    first = review(tmp_path)
    duplicate = copy.deepcopy(first)
    duplicate["review_id"] = str(uuid4())
    duplicate["title"] = "Renamed presentation of same incident"
    with MonitorStore(tmp_path / "monitor.db") as store:
        store.save_reviews([first])
        with pytest.raises(ValueError, match="reuse its existing review_id"):
            store.save_reviews([duplicate])
        assert len(store.list_queue()["bundles"]) == 1


def test_real_snapshot_contains_eleven_legacy_leads(tmp_path):
    path = Path("state/texas_case_scout/monitor/snapshots/2026-09-12-initial.json")
    if not path.exists():
        pytest.skip("captured read_thread snapshot is not present")
    with MonitorStore(tmp_path / "monitor.db") as store:
        result = store.import_snapshot(json.loads(path.read_text(encoding="utf-8")))
        queue = store.list_queue(include_unparsed=True)
    assert result["new_leads"] == 11
    assert len(queue["leads"]) == 11
    assert len(queue["unparsed_messages"]) == 4


def test_cli_derives_sidecar_and_reports_unparsed(tmp_path, capsys):
    cases = tmp_path / "cases.sqlite3"
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps(snapshot("ordinary answer")), encoding="utf-8")
    assert cli.main(["--db", str(cases), "monitor", "import", "--input", str(source)]) == 0
    assert monitor_database_path(cases).exists()
    capsys.readouterr()
    out = tmp_path / "report"
    assert cli.main(["--db", str(cases), "monitor", "report", "--out", str(out)]) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["unparsed_count"] == 1
    assert "ordinary answer" in (out / "FOOTAGE.json").read_text(encoding="utf-8")
