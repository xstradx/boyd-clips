"""Offline release execution controls; all state and media are isolated."""
import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from PIL import Image

from boydclips import readiness
from boydclips.release_dispatch import DispatchError, ReleaseDispatcher, import_pair, intent_digest
from boydclips.release_queue import ReleaseQueue, slot_utc


NOW = datetime(2030, 1, 1, 12, tzinfo=timezone.utc)


@pytest.fixture
def prepared(tmp_path):
    state = sqlite3.connect(":memory:")
    state.execute("CREATE TABLE ledger(id INTEGER PRIMARY KEY,case_key TEXT,decision TEXT,reason TEXT,artifact_hash TEXT,decided_at TEXT)")
    image = tmp_path / "thumb.png"
    Image.new("RGB", (1280, 720), "navy").save(image)
    paths = {}
    for kind, day in (("longform", "2030-01-02"), ("short", "2030-01-03")):
        video = tmp_path / (kind + ".mp4")
        video.write_bytes(kind.encode() + b" exact selected video")
        vh, th = readiness.sha256_file(video), readiness.sha256_file(image)
        review = {"status": "accepted", "source": "explicit_operator", "reviewed_by": "Human editor",
                  "reviewed_at": "2029-12-31T11:00:00Z", "evidence": "Exact file reviewed.", "video_sha256": vh}
        packet = {"channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA", "case_key": "source:100", "kind": kind, "title": "A real courtroom exchange", "description": "Actual hearing.",
                  "tags": ["court"], "audience": "not_made_for_kids", "schedule": {"at": slot_utc(day)},
                  "video": {"path": str(video), "sha256": vh}, "thumbnail": {"path": str(image), "sha256": th, "status": "accepted"},
                  "cut_review": review, "thumbnail_review": {**review, "thumbnail_sha256": th},
                  "never_published": True,
                  "release_approval": {"approved_by": "Nathan", "source": "explicit_operator", "approved_at": "2029-12-31T12:00:00Z",
                                       "evidence": "Release these exact selected files."}}
        packet["release_approval"]["release_hash"] = readiness.release_packet_hash(packet)
        path = tmp_path / (kind + ".json")
        path.write_text(json.dumps(packet), encoding="utf-8")
        paths[kind] = path
    descriptor = tmp_path / "pair.json"
    descriptor.write_text(json.dumps({"pair_key": "pair", "case_key": "source:100", "first_day": "2030-01-02",
        "channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA", "pairing_verified": True, "pairing_evidence": "Same source hearing.",
        "longform_packet": str(paths["longform"]), "short_packet": str(paths["short"])}), encoding="utf-8")
    queue = ReleaseQueue(tmp_path / "queue.sqlite3")
    import_pair(queue, descriptor, state_conn=state, probe=False)
    yield queue, state, paths, descriptor
    queue.close()
    state.close()


class FakePublisher:
    def __init__(self):
        self.calls = []
        self.statuses = {}
        self.on_thumbnail = None

    def get_authenticated_channel_id(self):
        return "UCT5Fde6OzBSFRmxw5mPn2CA"

    def get_video_status(self, remote_id):
        self.calls.append(("get", remote_id))
        return {"id": remote_id, "snippet": {"channelId": "UCT5Fde6OzBSFRmxw5mPn2CA"}, "status": dict(self.statuses[remote_id])}

    def upload_private(self, video, title, description, *, upload_key, journal, tags):
        self.calls.append(("upload", upload_key))
        remote_id = "FULL_ID" if upload_key.endswith("longform") else "SHORT_ID"
        journal.save_upload(upload_key, {"phase": "uploaded", "remote_id": remote_id})
        self.statuses[remote_id] = {"privacyStatus": "private"}
        return SimpleNamespace(remote_id=remote_id)

    def set_thumbnail(self, remote_id, path):
        self.calls.append(("thumbnail", remote_id))
        if self.on_thumbnail:
            self.on_thumbnail()

    def schedule_existing(self, remote_id, publish_at, *, never_published, now=None):
        self.calls.append(("schedule", remote_id))
        assert never_published is True and datetime.fromisoformat(publish_at.replace("Z", "+00:00")) > (now or NOW)
        self.statuses[remote_id] = {"privacyStatus": "private", "publishAt": publish_at}
        return {"video_id": remote_id, "publish_at": publish_at, "verified": True}


def dispatcher(prepared, backend=None, now=NOW):
    queue, state, _, _ = prepared
    return ReleaseDispatcher(queue, state_conn=state, publisher_factory=(lambda: backend), clock=lambda: now, probe=False)


def _ready_private_short(prepared):
    queue = prepared[0]
    queue.record_remote("pair:longform", "FULL_ID", "public", now=NOW)
    queue.record_upload("pair:short", "SHORT_ID", now=NOW)
    queue.record_remote("pair:short", "SHORT_ID", "private", now=NOW)
    queue.record_related("pair:short", "FULL_ID", verified=True, now=NOW)


@pytest.mark.parametrize("api_available", [False, True])
def test_short_schedule_deployment_hold_prevents_api_and_studio_handoff(prepared, api_available):
    _ready_private_short(prepared)
    backend = FakePublisher() if api_available else None
    d = dispatcher(prepared, backend)
    d.publisher_factory = lambda: pytest.fail("Short scheduling must stop before backend creation")
    result = d.dispatch(apply=True)
    assert result[0]["status"] == "blocked"
    assert "pre-release dependency monitoring" in result[0]["reason"]
    assert prepared[0].get("pair:short")["state"] == "uploaded_private"
    assert d.pending_intents() == []
    assert backend is None or backend.calls == []


def test_short_preflight_reports_deployment_hold_even_for_approved_content(prepared):
    rows = {r["entry_id"]: r for r in dispatcher(prepared).check()}
    assert rows["pair:longform"]["status"] == "preflight_passed"
    assert rows["pair:short"]["content_preflight"] == "passed"
    assert rows["pair:short"]["status"] == "blocked"
    assert "cannot override" in rows["pair:short"]["reason"]


@pytest.mark.parametrize("operation", ["checkpoint", "observe"])
def test_old_short_schedule_intent_cannot_authorize_save_or_apply_receipt(prepared, operation):
    _ready_private_short(prepared)
    queue = prepared[0]
    d = dispatcher(prepared)
    # Reproduce an outstanding intent saved before the deployment hold existed.
    row = queue.claim_next("legacy-intent", now=NOW)
    assert row["action"] == "schedule" and row["kind"] == "short"
    intent = d._handoff(row, d._preflight(row))["intent"]
    before = queue.conn.total_changes
    with pytest.raises(DispatchError, match="pre-release dependency monitoring"):
        if operation == "checkpoint":
            d.checkpoint(intent, apply=True)
        else:
            d.observe(receipt_for(intent), apply=True)
    assert queue.conn.total_changes == before
    assert queue.get("pair:short")["state"] == "uploaded_private"


def test_default_dispatch_performs_no_state_or_network_mutation(prepared):
    queue, state, _, _ = prepared
    changes = queue.conn.total_changes
    d = ReleaseDispatcher(queue, state_conn=state, publisher_factory=lambda: pytest.fail("network factory called"),
                          clock=lambda: NOW, probe=False)
    assert d.dispatch()[0]["status"] == "dry_run"
    assert queue.conn.total_changes == changes
    assert not queue.conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_dispatch_intents'").fetchone()


def test_default_queue_does_not_create_missing_database(tmp_path):
    path = tmp_path / "missing" / "queue.db"
    with ReleaseQueue(path, dry_run=True) as queue:
        assert queue.entries() == []
    assert not path.parent.exists()


def test_private_upload_reconciles_and_schedules_same_id_once(prepared):
    backend = FakePublisher()
    d = dispatcher(prepared, backend)
    results = d.dispatch(apply=True, limit=5)
    assert [r["status"] for r in results] == ["uploaded_private", "uploaded_private", "scheduled"]
    assert [call for call in backend.calls if call[0] == "upload"] == [("upload", "pair:longform")]
    assert [call for call in backend.calls if call[0] == "schedule"] == [("schedule", "FULL_ID")]
    assert prepared[0].get("pair:longform")["remote_id"] == "FULL_ID"
    assert d.dispatch(apply=True, limit=5) == []


def test_existing_public_id_is_observed_without_upload_or_reschedule(prepared):
    queue = prepared[0]
    queue.record_upload("pair:longform", "EXISTING", now=NOW)
    backend = FakePublisher()
    backend.statuses["EXISTING"] = {"privacyStatus": "public"}
    result = dispatcher(prepared, backend).dispatch(apply=True)
    assert result[0]["status"] == "public"
    assert backend.calls == [("get", "EXISTING")]


def test_stale_approval_blocks_before_upload(prepared):
    queue, _, paths, _ = prepared
    data = json.loads(paths["longform"].read_text())
    data["title"] = "Changed after approval"
    paths["longform"].write_text(json.dumps(data))
    backend = FakePublisher()
    result = dispatcher(prepared, backend).dispatch(apply=True)
    assert result[0]["status"] == "blocked"
    assert backend.calls == []
    assert not queue.get("pair:longform")["remote_id"]


def test_rejection_between_thumbnail_and_schedule_stops_release(prepared):
    queue, state, _, _ = prepared
    queue.record_upload("pair:longform", "FULL_ID", now=NOW)
    queue.record_remote("pair:longform", "FULL_ID", "private", now=NOW)
    backend = FakePublisher()
    backend.statuses["FULL_ID"] = {"privacyStatus": "private"}
    def reject():
        state.execute("INSERT INTO ledger VALUES (1,'source:100','rejected','Latest cut rejected',NULL,'2030-01-01T10:00:00Z')")
        state.commit()
    backend.on_thumbnail = reject
    assert dispatcher(prepared, backend).dispatch(apply=True)[0]["status"] == "blocked"
    assert ("thumbnail", "FULL_ID") in backend.calls
    assert not any(call[0] == "schedule" for call in backend.calls)


def test_missing_api_creates_persisted_pending_intent_without_attempt_burn(prepared):
    queue = prepared[0]
    result = dispatcher(prepared).dispatch(apply=True)
    assert result[0]["status"] == "studio_pending"
    assert result[0]["intent"]["operation"] == "upload_private"
    assert len(dispatcher(prepared).pending_intents()) == 1
    assert queue.get("pair:longform")["attempts"] == 0
    assert queue.get("pair:longform")["remote_id"] is None


def receipt_for(intent, now=NOW):
    dom = "Observed exact Studio saved state"
    return {**{k: intent.get(k) for k in ("requestId", "entryId", "operation", "videoId", "channelId", "caseKey", "kind",
                                        "slotUtc", "longFormVideoId", "artifactSha256", "releaseHash")},
        "intent": intent, "intentDigest": intent_digest(intent), "status": "verified_success", "verified": True,
        "persistedReadback": True, "changed": True, "after": {"videoId": intent["videoId"], "channelId": intent["channelId"],
            "visibility": "scheduled", "scheduledUtc": intent["slotUtc"], "observedAt": now.isoformat(),
            "dom": dom, "domSha256": hashlib.sha256(dom.encode()).hexdigest()}}


def schedule_intent(prepared):
    queue = prepared[0]
    queue.record_upload("pair:longform", "FULL_ID", now=NOW)
    queue.record_remote("pair:longform", "FULL_ID", "private", now=NOW)
    d = dispatcher(prepared)
    intent = d.dispatch(apply=True)[0]["intent"]
    d.checkpoint(intent, apply=True)
    return d, intent


def test_exact_fresh_saved_schedule_receipt_applies_once(prepared):
    d, intent = schedule_intent(prepared)
    receipt = receipt_for(intent)
    before = prepared[0].conn.total_changes
    assert d.observe(receipt)["status"] == "dry_run"
    assert prepared[0].conn.total_changes == before
    assert d.observe(receipt, apply=True)["status"] == "observed_verified"
    assert prepared[0].get("pair:longform")["state"] == "scheduled"
    with pytest.raises(DispatchError, match="already consumed"):
        d.observe(receipt, apply=True)


@pytest.mark.parametrize("field,value", [("videoId", "OTHER"), ("channelId", "OTHER"), ("slotUtc", "2030-02-01T16:00:00Z"),
                                        ("artifactSha256", "0" * 64), ("requestId", "OTHER")])
def test_receipt_cannot_apply_to_other_intent_or_asset(prepared, field, value):
    d, intent = schedule_intent(prepared)
    receipt = receipt_for(intent)
    receipt[field] = value
    with pytest.raises(DispatchError):
        d.observe(receipt, apply=True)
    assert prepared[0].get("pair:longform")["state"] == "uploaded_private"


def test_missing_persisted_readback_stays_pending(prepared):
    d, intent = schedule_intent(prepared)
    receipt = receipt_for(intent)
    receipt["persistedReadback"] = False
    assert d.observe(receipt, apply=True)["status"] == "studio_pending"
    assert len(d.pending_intents()) == 1


def test_stale_readback_is_refused(prepared):
    d, intent = schedule_intent(prepared)
    with pytest.raises(DispatchError, match="stale"):
        d.observe(receipt_for(intent, NOW - timedelta(minutes=6)), apply=True)


def test_wrong_remote_channel_never_schedules(prepared):
    queue = prepared[0]
    queue.record_upload("pair:longform", "FULL_ID", now=NOW)
    backend = FakePublisher()
    backend.get_video_status = lambda remote_id: {"id": remote_id, "snippet": {"channelId": "OTHER"}, "status": {"privacyStatus": "private"}}
    assert dispatcher(prepared, backend).dispatch(apply=True)[0]["status"] == "blocked"
    assert backend.calls == []


def test_import_cannot_rewrite_approved_schedule_to_fit_queue(prepared):
    queue, state, paths, descriptor = prepared
    data = json.loads(descriptor.read_text())
    data["pair_key"] = "different"
    data["first_day"] = "2030-02-01"
    descriptor.write_text(json.dumps(data))
    before = paths["longform"].read_bytes()
    with pytest.raises(DispatchError, match="schedule differs"):
        import_pair(queue, descriptor, state_conn=state, probe=False)
    assert paths["longform"].read_bytes() == before


def test_short_upload_rechecks_actual_public_full_video(prepared):
    queue = prepared[0]
    queue.record_remote("pair:longform", "FULL_ID", "public", now=NOW)
    backend = FakePublisher()
    backend.statuses["FULL_ID"] = {"privacyStatus": "private"}
    result = dispatcher(prepared, backend).dispatch(apply=True)
    assert result[0]["status"] == "blocked"
    assert not any(call[0] == "upload" for call in backend.calls)


def test_receipt_with_unverified_related_link_never_releases_short(prepared):
    queue = prepared[0]
    queue.record_remote("pair:longform", "FULL_ID", "public", now=NOW)
    queue.record_upload("pair:short", "SHORT_ID", now=NOW)
    queue.record_remote("pair:short", "SHORT_ID", "private", now=NOW)
    d = dispatcher(prepared)
    intent = d.dispatch(apply=True)[0]["intent"]
    assert intent["operation"] == "link_related"
    receipt = receipt_for(intent)
    receipt["after"]["visibility"] = "private"
    receipt["after"]["scheduledUtc"] = None
    receipt["after"]["relatedVideoId"] = "FULL_ID"
    with pytest.raises((DispatchError, ValueError)):
        d.observe(receipt, apply=True)
    assert not queue.get("pair:short")["related_verified_at"]


def test_upload_credentials_must_match_approved_ttt_channel(prepared):
    backend = FakePublisher()
    backend.get_authenticated_channel_id = lambda: "UC_OTHER"
    result = dispatcher(prepared, backend).dispatch(apply=True)
    assert result[0]["status"] == "blocked"
    assert backend.calls == []


def test_descriptor_cannot_redirect_approved_upload_to_another_channel(prepared):
    queue, state, _, descriptor = prepared
    data = json.loads(descriptor.read_text())
    data["channel_id"] = "UC_OTHER"
    descriptor.write_text(json.dumps(data))
    with pytest.raises(DispatchError, match="only for the Texas"):
        import_pair(queue, descriptor, state_conn=state, probe=False)


def test_fresh_exact_public_related_receipt_is_required_and_accepted(prepared):
    queue = prepared[0]
    queue.record_remote("pair:longform", "FULL_ID", "public", now=NOW)
    queue.record_upload("pair:short", "SHORT_ID", now=NOW)
    queue.record_remote("pair:short", "SHORT_ID", "private", now=NOW)
    d = dispatcher(prepared)
    intent = d.dispatch(apply=True)[0]["intent"]
    d.checkpoint(intent, apply=True)
    receipt = receipt_for(intent)
    receipt["after"].update(visibility="private", scheduledUtc=None, relatedVideoId="FULL_ID")
    dom = "Verified full video public by exact ID"
    receipt["longFormObservation"] = {"videoId": "FULL_ID", "channelId": intent["channelId"],
        "visibility": "public", "observedAt": NOW.isoformat(), "dom": dom,
        "domSha256": hashlib.sha256(dom.encode()).hexdigest()}
    assert d.observe(receipt, apply=True)["status"] == "observed_verified"
    assert queue.get("pair:short")["related_verified_at"]


def test_durable_remote_id_survives_crash_before_queue_upload_receipt(prepared):
    queue = prepared[0]
    backend = FakePublisher()
    original = backend.upload_private
    def lost_ack(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("worker crashed after remote ID was journalled")
    backend.upload_private = lost_ack
    d = dispatcher(prepared, backend)
    assert d.dispatch(apply=True)[0]["status"] == "blocked"
    assert queue.get_upload("pair:longform")["remote_id"] == "FULL_ID"
    later = NOW + timedelta(minutes=10)
    assert dispatcher(prepared, backend, later).dispatch(apply=True)[0]["status"] == "uploaded_private"
    assert [call for call in backend.calls if call[0] == "upload"] == [("upload", "pair:longform")]


def test_release_cli_mutations_require_explicit_apply():
    import argparse
    from boydclips.release_dispatch import add_release_parser
    parser = argparse.ArgumentParser()
    add_release_parser(parser.add_subparsers(dest="command", required=True))
    for command, rest in (("import", ["pair.json"]), ("dispatch", []), ("observe", ["receipt.json"])):
        assert parser.parse_args(["release", command, *rest]).apply is False
        assert parser.parse_args(["release", command, *rest, "--apply"]).apply is True


def test_browser_save_requires_persisted_fresh_checkpoint(prepared):
    queue = prepared[0]
    queue.record_upload("pair:longform", "FULL_ID", now=NOW)
    queue.record_remote("pair:longform", "FULL_ID", "private", now=NOW)
    d = dispatcher(prepared)
    intent = d.dispatch(apply=True)[0]["intent"]
    receipt = receipt_for(intent)
    assert d.checkpoint(intent)["persisted"] is False
    with pytest.raises(DispatchError, match="checkpoint"):
        d.observe(receipt, apply=True)
    ack = d.checkpoint({"intent": intent, "phase": "before_save", "intentDigest": intent_digest(intent)}, apply=True)
    assert ack["persisted"] is True and ack["approvalRevalidated"] is True
    assert d.observe(receipt, apply=True)["status"] == "observed_verified"


def test_new_hold_after_intent_blocks_browser_checkpoint(prepared):
    d, intent = schedule_intent(prepared)
    d.holds_provider = lambda: [{"case_key": "source:100", "reason": "Nathan paused this story"}]
    with pytest.raises(DispatchError, match="current editorial HOLD"):
        d.checkpoint(intent, apply=True)


def test_live_hold_registry_overrides_valid_existing_approval(prepared):
    backend = FakePublisher()
    d = dispatcher(prepared, backend)
    d.holds_provider = lambda: [{"case_key": "source:100", "reason": "Explicit current hold"}]
    assert d.dispatch(apply=True)[0]["status"] == "blocked"
    assert backend.calls == []


def test_linking_existing_public_short_is_allowed_after_its_release_slot(prepared):
    queue = prepared[0]
    queue.record_remote("pair:longform", "FULL_ID", "public", now=NOW)
    queue.record_remote("pair:short", "SHORT_ID", "public", now=NOW)
    d = dispatcher(prepared, now=NOW + timedelta(days=10))
    result = d.dispatch(apply=True)
    assert result[0]["status"] == "studio_pending"
    assert result[0]["intent"]["operation"] == "link_related"


def test_unexpected_public_upload_is_observed_and_pair_held(prepared):
    backend = FakePublisher()
    original = backend.upload_private
    def accidental_public(*args, **kwargs):
        result = original(*args, **kwargs)
        backend.statuses[result.remote_id] = {"privacyStatus": "public"}
        return result
    backend.upload_private = accidental_public
    result = dispatcher(prepared, backend).dispatch(apply=True)
    assert result[0]["status"] == "blocked"
    row = prepared[0].get("pair:longform")
    assert row["state"] == "public" and row["hold_reason"]
    assert not any(call[0] == "schedule" for call in backend.calls)


def test_unbound_existing_remote_id_cannot_redirect_content_approval(prepared, tmp_path):
    _, state, paths, descriptor = prepared
    packet = json.loads(paths["longform"].read_text())
    packet["youtube_video_id"] = "UNBOUND_ID"
    paths["longform"].write_text(json.dumps(packet))
    with ReleaseQueue(tmp_path / "another.db") as queue:
        with pytest.raises(DispatchError, match="existing upload needs a receipt"):
            import_pair(queue, descriptor, state_conn=state, probe=False)
        assert queue.entries() == []


def bound_existing_packet(path, remote_id="EXISTING_ID"):
    packet = json.loads(path.read_text())
    packet["existing_upload"] = {"remote_id": remote_id, "channel_id": packet["channel_id"],
        "video_sha256": packet["video"]["sha256"], "source": "explicit_operator", "recorded_by": "Human editor",
        "recorded_at": "2029-12-31T11:30:00Z", "evidence": "Recorded upload receipt for this exact file."}
    packet["youtube_video_id"] = remote_id
    digest = readiness.release_packet_hash(packet)
    packet["existing_upload"]["release_hash"] = digest
    packet["release_approval"]["release_hash"] = digest
    path.write_text(json.dumps(packet))
    return packet


def test_bound_operator_existing_upload_can_be_imported(prepared, tmp_path):
    _, state, paths, descriptor = prepared
    bound_existing_packet(paths["longform"])
    with ReleaseQueue(tmp_path / "another.db") as queue:
        rows = import_pair(queue, descriptor, state_conn=state, probe=False)
        assert rows[0]["remote_id"] == "EXISTING_ID"
        assert rows[0]["needs_reconcile"] == 1


@pytest.mark.parametrize("field,value", [("remote_id", "OTHER"), ("channel_id", "OTHER"), ("video_sha256", "0" * 64),
                                        ("release_hash", "0" * 64), ("recorded_by", "Codex")])
def test_existing_upload_binding_cannot_be_swapped(prepared, tmp_path, field, value):
    _, state, paths, descriptor = prepared
    packet = bound_existing_packet(paths["longform"])
    packet["existing_upload"][field] = value
    paths["longform"].write_text(json.dumps(packet))
    with ReleaseQueue(tmp_path / "another.db") as queue:
        with pytest.raises((DispatchError, readiness.ReadinessError)):
            import_pair(queue, descriptor, state_conn=state, probe=False)


@pytest.fixture
def timing_request(prepared, tmp_path):
    path = tmp_path / "timing.json"
    path.write_text(json.dumps({"request_id": "explicit-timing", "operation": "schedule_existing", "video_id": "YlUpaM0uBbA",
        "channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA", "kind": "longform", "case_key": "target:100", "slot_utc": slot_utc("2030-01-04"),
        "timezone": "America/Chicago", "scope": "timing_only_existing_scheduled_video", "approval_evidence": "Move this exact scheduled long-form to 10 AM Central.",
        "prior_observation": {"visibility": "scheduled", "local_date": "2030-01-04", "local_time": "08:00", "offset": "-06:00"}}))
    return path


def test_timing_only_default_is_readonly_and_creates_no_content_approval(prepared, timing_request):
    queue, state, paths, _ = prepared
    before, packet = queue.conn.total_changes, paths["longform"].read_bytes()
    d = dispatcher(prepared)
    assert d.prepare_timing(timing_request)["status"] == "dry_run"
    assert d.pending_intents() == []
    assert queue.conn.total_changes == before
    assert paths["longform"].read_bytes() == packet


def test_timing_only_intent_checkpoint_and_verified_receipt_touch_no_pair_content(prepared, timing_request):
    queue = prepared[0]
    before = queue.entries()
    d = dispatcher(prepared)
    intent = d.prepare_timing(timing_request, apply=True)["intent"]
    assert intent["approval"]["mode"] == "existing_video_schedule"
    assert intent["artifactSha256"] is None and intent["releaseHash"] is None
    first = d.checkpoint({"intent": intent, "phase": "before_timing_edit"}, apply=True)
    assert first["persisted"] is True
    receipt = receipt_for(intent)
    with pytest.raises(DispatchError, match="checkpoint"):
        d.observe(receipt, apply=True)
    assert d.checkpoint({"intent": intent, "phase": "before_save"}, apply=True)["phase"] == "before_save"
    assert d.observe(receipt, apply=True)["timing_only"] is True
    assert queue.entries() == before


def test_timing_only_request_cannot_move_public_video(prepared, timing_request):
    d = dispatcher(prepared)
    intent = d.prepare_timing(timing_request, apply=True)["intent"]
    d.checkpoint(intent, apply=True)
    receipt = receipt_for(intent)
    receipt.update(status="verified_no_op", changed=False)
    receipt["after"].update(visibility="public", scheduledUtc=None)
    with pytest.raises(DispatchError, match="exact requested private schedule"):
        d.observe(receipt, apply=True)


def test_timing_authorization_changes_or_past_slot_fail_closed(prepared, timing_request):
    d = dispatcher(prepared)
    intent = d.prepare_timing(timing_request, apply=True)["intent"]
    data = json.loads(timing_request.read_text())
    data["video_id"] = "OTHER_ID"
    timing_request.write_text(json.dumps(data))
    with pytest.raises(DispatchError, match="authorization changed"):
        d.checkpoint(intent, apply=True)
    late = dispatcher(prepared, now=NOW + timedelta(days=10))
    with pytest.raises(DispatchError, match="slot has passed"):
        late.prepare_timing(timing_request, apply=True)


def test_readonly_state_creates_no_wal_sidecars_and_refuses_active_journal(tmp_path):
    from boydclips.release_dispatch import open_state_readonly
    path = tmp_path / "state.db"
    with sqlite3.connect(path) as source:
        source.execute("CREATE TABLE ledger(id INTEGER)")
    conn = open_state_readonly(path)
    assert conn.execute("SELECT count(*) FROM ledger").fetchone() == (0,)
    conn.close()
    assert not (tmp_path / "state.db-wal").exists()
    assert not (tmp_path / "state.db-shm").exists()
    (tmp_path / "state.db-wal").write_bytes(b"active transaction")
    with pytest.raises(DispatchError, match="active journal"):
        open_state_readonly(path)


def test_external_new_rejection_is_seen_by_fresh_preflight_connection(prepared, tmp_path):
    from boydclips.release_dispatch import open_state_readonly
    queue, state, _, _ = prepared
    path = tmp_path / "live-state.db"
    with sqlite3.connect(path) as destination:
        state.backup(destination)
    queue.record_upload("pair:longform", "FULL_ID", now=NOW)
    queue.record_remote("pair:longform", "FULL_ID", "private", now=NOW)
    backend = FakePublisher()
    backend.statuses["FULL_ID"] = {"privacyStatus": "private"}
    def reject():
        with sqlite3.connect(path) as writer:
            writer.execute("INSERT INTO ledger VALUES(1,'source:100','rejected','New external rejection',NULL,'2030-01-01T10:00:00Z')")
    backend.on_thumbnail = reject
    d = dispatcher(prepared, backend)
    d.state_connection_factory = lambda: open_state_readonly(path)
    assert d.dispatch(apply=True)[0]["status"] == "blocked"
    assert not any(call[0] == "schedule" for call in backend.calls)


def test_two_timing_authorizations_cannot_reserve_same_daily_slot(prepared, timing_request, tmp_path):
    d = dispatcher(prepared)
    d.prepare_timing(timing_request, apply=True)
    data = json.loads(timing_request.read_text())
    data.update(request_id="different-request", video_id="OTHER_VIDEO")
    second = tmp_path / "second-timing.json"
    second.write_text(json.dumps(data))
    with pytest.raises(DispatchError, match="another timing authorization"):
        d.prepare_timing(second, apply=True)


def test_timing_accepts_equivalent_millisecond_utc_and_normalizes_intent(prepared, timing_request):
    data = json.loads(timing_request.read_text())
    data["slot_utc"] = data["slot_utc"].replace("Z", ".000Z")
    timing_request.write_text(json.dumps(data))
    d = dispatcher(prepared)
    intent = d.prepare_timing(timing_request, apply=True)["intent"]
    assert intent["slotUtc"].endswith("00Z") and ".000" not in intent["slotUtc"]
    d.checkpoint(intent, apply=True)
    assert d.observe(receipt_for(intent), apply=True)["timing_only"] is True


def test_swapping_both_existing_ids_still_invalidates_human_release_approval(prepared, tmp_path):
    _, state, paths, descriptor = prepared
    packet = bound_existing_packet(paths["longform"])
    packet["youtube_video_id"] = packet["existing_upload"]["remote_id"] = "OTHER_ID"
    paths["longform"].write_text(json.dumps(packet))
    with ReleaseQueue(tmp_path / "another.db") as queue:
        with pytest.raises(readiness.ReadinessError):
            import_pair(queue, descriptor, state_conn=state, probe=False)


def test_pair_import_cannot_take_reserved_timing_only_daily_slot(prepared):
    queue, state, _, descriptor = prepared
    queue.conn.execute("CREATE TABLE release_timing_slots(slot_utc TEXT PRIMARY KEY,video_id TEXT,request_id TEXT)")
    queue.conn.execute("INSERT INTO release_timing_slots VALUES(?,?,?)", (slot_utc("2030-01-02"), "OTHER_VIDEO", "timing-reserved"))
    queue.conn.commit()
    with pytest.raises(DispatchError, match="reserved timing-only"):
        import_pair(queue, descriptor, state_conn=state, probe=False)


@pytest.mark.parametrize("revocation", ["hold", "rejection", "packet_change", "asset_change"])
def test_each_upload_request_guard_stops_new_revocation_before_next_chunk(prepared, revocation):
    _, state, paths, _ = prepared
    backend, holds = FakePublisher(), []
    d = dispatcher(prepared, backend)
    d.holds_provider = lambda: holds
    def between_chunks(*args, **kwargs):
        if revocation == "hold":
            holds.append({"case_key": "source:100", "reason": "Nathan paused this upload"})
        elif revocation == "rejection":
            state.execute("INSERT INTO ledger VALUES(1,'source:100','rejected','New cut rejection',NULL,'2030-01-01T10:00:00Z')")
            state.commit()
        elif revocation == "packet_change":
            packet = json.loads(paths["longform"].read_text())
            packet["description"] = "Changed while upload is running"
            paths["longform"].write_text(json.dumps(packet))
        else:
            packet = json.loads(paths["longform"].read_text())
            from pathlib import Path
            Path(packet["video"]["path"]).write_bytes(b"Changed media during upload")
        backend.lease_guard()
        backend.calls.append(("forbidden_next_chunk", revocation))
        pytest.fail("The revoked next upload chunk must never execute")
    backend.upload_private = between_chunks
    assert d.dispatch(apply=True)[0]["status"] == "blocked"
    assert not any(call[0] == "forbidden_next_chunk" for call in backend.calls)


def test_never_published_claim_is_bound_to_human_release_approval(prepared, tmp_path):
    _, state, paths, descriptor = prepared
    packet = bound_existing_packet(paths["longform"])
    packet["never_published"] = False
    digest = readiness.release_packet_hash(packet)
    packet["existing_upload"]["release_hash"] = packet["release_approval"]["release_hash"] = digest
    packet["never_published"] = True
    paths["longform"].write_text(json.dumps(packet))
    with ReleaseQueue(tmp_path / "another.db") as queue:
        with pytest.raises(readiness.ReadinessError):
            import_pair(queue, descriptor, state_conn=state, probe=False)
