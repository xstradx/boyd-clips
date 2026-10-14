"""Exact selected releases require human reviews and explicit user authorization."""
import json
import sqlite3

import pytest
from PIL import Image

from boydclips import readiness


@pytest.fixture
def release(tmp_path):
    video = tmp_path / "chosen.mp4"
    video.write_bytes(b"one exact reviewed video")
    thumbnail = tmp_path / "chosen.png"
    Image.new("RGB", (1280, 720), "navy").save(thumbnail)
    video_hash = readiness.sha256_file(video)
    thumb_hash = readiness.sha256_file(thumbnail)
    review = {"status": "accepted", "source": "explicit_operator", "reviewed_by": "Human editor",
              "reviewed_at": "2026-10-14T09:00:00Z", "evidence": "Operator recorded the exact-cut review.",
              "video_sha256": video_hash}
    data = {"case_key": "source:100", "kind": "longform", "title": "A source-backed courtroom story",
            "description": "The selected hearing and its real outcome.", "tags": ["court"],
            "audience": "not_made_for_kids", "schedule": {"at": "2026-10-15T08:00:00-05:00"},
            "video": {"path": video.name, "sha256": video_hash},
            "thumbnail": {"path": thumbnail.name, "sha256": thumb_hash, "status": "accepted"},
            "cut_review": dict(review),
            "thumbnail_review": {**review, "thumbnail_sha256": thumb_hash},
            "release_approval": {"approved_by": "Nathan", "source": "explicit_operator",
                                 "approved_at": "2026-10-14T10:00:00Z", "evidence": "Publish this selected package."}}
    data["release_approval"]["release_hash"] = readiness.release_packet_hash(data)
    path = tmp_path / "release.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE ledger(id INTEGER PRIMARY KEY, case_key TEXT, decision TEXT, reason TEXT,
                            artifact_hash TEXT, decided_at TEXT);
        CREATE TABLE story_sources(story_id TEXT, video_id TEXT, start_s REAL, end_s REAL);
        CREATE TABLE story_decisions(story_id TEXT, decision TEXT, reason TEXT, recorded_at TEXT);
        CREATE TABLE stories(story_id TEXT, review_state TEXT, ineligible_reason TEXT, last_updated TEXT);
        CREATE TABLE story_artifacts(story_id TEXT, sha256 TEXT, editorial_status TEXT, note TEXT, created_at TEXT);
    """)
    yield path, data, conn
    conn.close()


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_readonly_preflight_does_not_create_approval_or_change_packet(release):
    path, data, conn = release
    before = path.read_bytes()
    conn.execute("PRAGMA query_only=ON")
    result = readiness.check_release_preflight(path, conn=conn, probe=False)
    assert result["status"] == "release_preflight_passed"
    assert result["release_hash"] == data["release_approval"]["release_hash"]
    assert result["video"]["path"] == str(path.parent / "chosen.mp4")
    assert path.read_bytes() == before
    assert conn.execute("SELECT count(*) FROM ledger").fetchone()[0] == 0


def test_enforced_preflight_never_silently_skips_state(release):
    path, _, _ = release
    with pytest.raises(readiness.ReadinessError, match="state connection"):
        readiness.check_release_preflight(path, probe=False)
    conn = sqlite3.connect(":memory:")
    try:
        with pytest.raises(readiness.ReadinessError, match="existing approval/rejection ledger"):
            readiness.check_release_preflight(path, conn=conn, probe=False)
    finally:
        conn.close()


@pytest.mark.parametrize("key", ["cut_review", "thumbnail_review", "release_approval"])
def test_missing_review_or_release_authorization_stops(release, key):
    path, data, conn = release
    del data[key]
    save(path, data)
    with pytest.raises(readiness.ReadinessError):
        readiness.check_release_preflight(path, conn=conn, probe=False)


@pytest.mark.parametrize("status", ["not_reviewed", "UNREVIEWED", "candidate", "rejected", "reviewed"])
def test_file_integrity_never_substitutes_for_accepted_cut_review(release, status):
    path, data, conn = release
    data["cut_review"]["status"] = status
    save(path, data)
    with pytest.raises(readiness.ReadinessError, match="cut_review is not accepted"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


@pytest.mark.parametrize("key", ["title", "description", "tags", "schedule", "case_key", "kind", "audience"])
def test_metadata_changes_invalidate_exact_release_approval(release, key):
    path, data, conn = release
    data[key] = {"title": "A different title", "description": "Different description", "tags": ["other"],
                 "schedule": {"at": "2026-10-16T08:00:00-05:00"}, "case_key": "source:200",
                 "kind": "short", "audience": "made_for_kids"}[key]
    save(path, data)
    with pytest.raises(readiness.ReadinessError):
        readiness.check_release_preflight(path, conn=conn, probe=False)


@pytest.mark.parametrize("kind", ["video", "thumbnail"])
def test_same_path_changed_bytes_invalidate_release(release, kind):
    path, data, conn = release
    (path.parent / data[kind]["path"]).write_bytes(b"replaced bytes")
    with pytest.raises(readiness.ReadinessError, match="hash changed"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_new_hash_cannot_reuse_review_for_prior_cut(release):
    path, data, conn = release
    (path.parent / data["video"]["path"]).write_bytes(b"new candidate")
    data["video"]["sha256"] = readiness.sha256_file(path.parent / data["video"]["path"])
    data["release_approval"]["release_hash"] = readiness.release_packet_hash(data)
    save(path, data)
    with pytest.raises(readiness.ReadinessError, match="exact selected video_sha256"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_ai_review_is_not_a_human_receipt(release):
    path, data, conn = release
    data["cut_review"]["reviewed_by"] = "Codex"
    save(path, data)
    with pytest.raises(readiness.ReadinessError, match="human review"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


@pytest.mark.parametrize("field,value", [("approved_by", "agent"), ("source", "queue"), ("evidence", "")])
def test_queue_or_agent_cannot_authorize_release(release, field, value):
    path, data, conn = release
    data["release_approval"][field] = value
    save(path, data)
    with pytest.raises(readiness.ReadinessError, match="Nathan's explicit approval"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


@pytest.mark.parametrize("rejected_at", ["2026-10-14T11:00:00Z", "2026-10-14T10:00:00Z", "2026-10-14"])
def test_new_case_rejection_overrides_old_hash_approval(release, rejected_at):
    path, data, conn = release
    conn.execute("INSERT INTO ledger VALUES(1, ?, 'approved', '', ?, '2026-10-14T10:00:00Z')",
                 (data["case_key"], data["release_approval"]["release_hash"]))
    conn.execute("INSERT INTO ledger VALUES(2, ?, 'rejected', 'Nathan rejected this cut', NULL, ?)",
                 (data["case_key"], rejected_at))
    with pytest.raises(readiness.ReadinessError, match="rejection|unambiguous"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_fresh_explicit_approval_and_new_cut_review_can_resolve_rejection(release):
    path, data, conn = release
    conn.execute("INSERT INTO ledger VALUES(1, ?, 'rejected', 'prior cut rejected', NULL, '2026-10-14T08:00:00Z')",
                 (data["case_key"],))
    assert readiness.check_release_preflight(path, conn=conn, probe=False)["status"] == "release_preflight_passed"


def test_new_release_permission_without_new_cut_review_cannot_clear_rejection(release):
    path, data, conn = release
    conn.execute("INSERT INTO ledger VALUES(1, ?, 'rejected', 'cut rejected', NULL, '2026-10-14T09:30:00Z')",
                 (data["case_key"],))
    with pytest.raises(readiness.ReadinessError, match="rejection overrides"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_story_rejection_found_by_source_identity_without_packet_story_id(release):
    path, data, conn = release
    conn.execute("INSERT INTO story_sources VALUES('story1', 'source', 90, 200)")
    conn.execute("INSERT INTO story_decisions VALUES('story1', 'SHORT_REJECTED_BY_USER', 'rejected alias', '2026-10-14T11:00:00Z')")
    with pytest.raises(readiness.ReadinessError, match="story rejection overrides"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_rejected_exact_artifact_found_by_hash_even_under_other_case_alias(release):
    path, data, conn = release
    conn.execute("INSERT INTO story_artifacts VALUES('story2', ?, 'NEEDS_USER_REEDIT', 'rejected bytes', '2026-10-14T11:00:00Z')",
                 (data["video"]["sha256"],))
    with pytest.raises(readiness.ReadinessError, match="artifact rejection"):
        readiness.check_release_preflight(path, conn=conn, probe=False)


def test_platform_id_assignment_does_not_change_approved_content(release):
    path, data, conn = release
    expected = readiness.release_packet_hash(data)
    data["youtube_video_id"] = "uploaded-later"
    assert readiness.release_packet_hash(data) == expected


def test_default_checks_actual_media_probe(release, monkeypatch):
    path, _, conn = release
    called = []
    monkeypatch.setattr(readiness, "probe_video", lambda p: called.append(p) or {"duration_s": 60})
    result = readiness.check_release_preflight(path, conn=conn)
    assert len(called) == 1 and result["video"]["probe"]["duration_s"] == 60


def test_media_changed_during_probe_cannot_keep_old_approval(release, monkeypatch):
    path, _, conn = release
    def changed(video):
        video.write_bytes(b"replacement during probe")
        return {"duration_s": 60}
    monkeypatch.setattr(readiness, "probe_video", changed)
    with pytest.raises(readiness.ReadinessError, match="changed during release preflight"):
        readiness.check_release_preflight(path, conn=conn)
