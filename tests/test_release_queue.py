from datetime import datetime, timezone
import hashlib
import sqlite3

import pytest

from boydclips import release_queue as rq


NOW = "2026-10-14T12:00:00Z"


def assets(tmp_path, label="a"):
    out = []
    for kind in ("longform", "short"):
        path = tmp_path / f"{label}-{kind}.mp4"
        path.write_bytes(f"approved {label} {kind}".encode())
        out.append({"file_path": str(path), "sha256": rq.file_sha256(path),
                    "metadata": {"title": f"{label} {kind}", "description": "Court hearing"}})
    return out


def enqueue(queue, tmp_path, pair="pair", **kwargs):
    longform, short = assets(tmp_path,pair)
    return queue.enqueue_pair(pair,"case:1",longform,short,"2026-10-15",**kwargs)


def approved(queue, tmp_path, **kwargs):
    return enqueue(queue,tmp_path,approved=True,approval_evidence="Nathan authorized this exact pair",**kwargs)


def test_dst_slots_have_one_local_time_and_change_utc_offset():
    assert rq.slot_utc("2026-10-31") == "2026-10-31T15:00:00Z"
    assert rq.slot_utc("2026-11-01") == "2026-11-01T16:00:00Z"
    assert rq.slot_utc("2027-03-13") == "2027-03-13T16:00:00Z"
    assert rq.slot_utc("2027-03-14") == "2027-03-14T15:00:00Z"
    with pytest.raises(ValueError):
        rq.slot_utc("2026-02-30")
    with pytest.raises(ValueError):
        rq.utc_timestamp(datetime(2026,10,14,10))
    with pytest.raises(ValueError):
        rq.slot_utc(datetime(2026,10,14,10,tzinfo=timezone.utc))


def test_pairs_reserve_only_one_post_per_day_and_enqueue_is_idempotent(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    first = approved(q,tmp_path)
    second = approved(q,tmp_path,pair="other")
    assert [x["slot_local_date"] for x in first] == ["2026-10-15","2026-10-16"]
    assert [x["slot_local_date"] for x in second] == ["2026-10-17","2026-10-18"]
    assert approved(q,tmp_path) == first
    changed = assets(tmp_path,"changed")
    with pytest.raises(rq.QueueConflict):
        q.enqueue_pair("pair","case:1",*changed,"2026-10-15")
    assert len(q.entries()) == 4


def test_approval_is_explicit_and_bound_to_both_hashes(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    rows = enqueue(q,tmp_path)
    assert q.claim_next("worker",NOW) is None
    with pytest.raises(ValueError):
        q.approve_pair("pair","",{x["kind"]:x["asset_sha256"] for x in rows})
    with pytest.raises(rq.QueueConflict):
        q.approve_pair("pair","yes",{"longform":"f"*64,"short":rows[1]["asset_sha256"]})
    q.approve_pair("pair","Nathan: publish this pair",{x["kind"]:x["asset_sha256"] for x in rows})
    assert q.claim_next("worker",NOW)["action"] == "upload_private"


def test_holds_and_ambiguous_cross_case_relationship_block(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,hold_reason="Nathan deferred this case")
    assert q.claim_next("worker",NOW) is None
    longform,short = assets(tmp_path,"different")
    short["case_key"] = "other-defendant:2"
    q.enqueue_pair("different","case:1",longform,short,"2026-10-20",approved=True,approval_evidence="yes")
    assert q.entries("different")[0]["ambiguous"] == 1
    assert q.claim_next("worker",NOW) is None
    q.enqueue_pair("verified","case:1",longform,short,"2026-10-22",approved=True,approval_evidence="yes",
        pairing_verified=True,pairing_evidence="Verified related co-defendants, source hearing at 5200 seconds")
    assert q.claim_next("worker",NOW)["pair_key"] == "verified"


def test_dryrun_does_not_create_database_or_mutate_existing_bytes(tmp_path):
    missing = tmp_path/"missing"/"state.db"
    dry = rq.ReleaseQueue(missing,dry_run=True)
    assert dry.entries() == []
    assert len(enqueue(dry,tmp_path)) == 2
    assert not missing.parent.exists()
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    q.close()
    path = tmp_path/"state.db"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    with rq.ReleaseQueue(path,dry_run=True) as dry:
        assert dry.claim_next("preview",NOW)["action"] == "upload_private"
        assert dry.get("pair:longform")["state"] == "approved"
        with pytest.raises(rq.DryRunError):
            dry.save_upload("x",{"phase":"intent"})
        with pytest.raises(rq.DryRunError):
            dry.hold_pair("pair","reason")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_asset_tampering_blocks_before_external_action(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    rows = approved(q,tmp_path)
    for row in rows:
        from pathlib import Path
        Path(row["file_path"]).write_bytes(b"different footage")
    assert q.claim_next("worker",NOW) is None
    assert "bytes changed" in q.get("pair:longform")["block_reason"]
    for row in rows:
        with pytest.raises(rq.QueueError,match="bytes changed"):
            q.validate_asset(row["entry_id"])


def test_lease_exclusion_crash_with_no_remote_id_never_reuploads(tmp_path):
    path = tmp_path/"state.db"
    q = rq.ReleaseQueue(path)
    approved(q,tmp_path)
    lease = q.claim_next("first",NOW,30)
    other = rq.ReleaseQueue(path)
    second = other.claim_next("second",NOW,30)
    assert second is None
    assert other.claim_next("third","2026-10-14T12:00:31Z") is None
    assert "uncertain" in other.get(lease["entry_id"])["block_reason"]
    with pytest.raises(rq.QueueConflict):
        q.record_upload(lease["entry_id"],"long-id",lease_token="wrong-token")


def test_journal_remote_id_survives_crash_and_routes_to_reconciliation(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=1)
    lease = q.claim_next("first",NOW,30)
    q.save_upload(lease["entry_id"],{"phase":"uploaded","remote_id":"long-id"})
    q.close()
    q = rq.ReleaseQueue(tmp_path/"state.db")
    recovered = q.claim_next("restart","2026-10-14T12:00:31Z")
    assert recovered["action"] == "reconcile"
    assert recovered["remote_id"] == "long-id"
    assert q.get(recovered["entry_id"])["remote_id"] == "long-id"
    with pytest.raises(rq.QueueConflict):
        q.save_upload(lease["entry_id"],{"phase":"intent"})


def test_saved_session_is_resumed_but_an_intent_without_session_is_held(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    lease = q.claim_next("first",NOW,30)
    q.save_upload(lease["entry_id"],{"phase":"session","session_uri":"https://upload.invalid/saved-session"})
    resumed = q.claim_next("restart","2026-10-14T12:00:31Z")
    assert resumed["action"] == "upload_private"
    assert resumed["lease_token"] != lease["lease_token"]
    with pytest.raises(rq.QueueConflict):
        q.record_upload(lease["entry_id"],"late-id",lease_token=lease["lease_token"])


def test_known_remote_id_is_never_uploaded_again_and_requires_observation(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    longform,short = assets(tmp_path)
    longform.update(remote_id="existing-long",state="public")
    q.enqueue_pair("pair","case",longform,short,"2026-10-15",approved=True,approval_evidence="yes")
    item = q.claim_next("worker",NOW)
    assert item["action"] == "reconcile"
    assert q.get(item["entry_id"])["remote_observed_at"] is None
    q.record_remote(item["entry_id"],"existing-long","private",lease_token=item["lease_token"],now=NOW)
    assert q.claim_next("worker",NOW)["action"] == "schedule"


def test_short_requires_public_full_then_verified_exact_related_id(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    q.record_upload("pair:longform","long-id",now=NOW)
    q.record_remote("pair:longform","long-id","private",publish_at=rq.slot_utc("2026-10-15"),now=NOW)
    q.record_upload("pair:short","short-id",now=NOW)
    q.record_remote("pair:short","short-id","private",now=NOW)
    assert q.claim_next("worker",NOW) is None
    with pytest.raises(rq.QueueError):
        q.record_related("pair:short","long-id",verified=True,now=NOW)
    q.record_remote("pair:longform","long-id","public",now="2026-10-15T15:00:01Z")
    item = q.claim_next("worker","2026-10-15T15:01:00Z")
    assert item["action"] == "link_related"
    with pytest.raises(rq.QueueError):
        q.record_related(item["entry_id"],"wrong-long",verified=True,lease_token=item["lease_token"])
    with pytest.raises(rq.QueueError):
        q.record_related(item["entry_id"],"long-id",verified=False,lease_token=item["lease_token"])
    q.record_related(item["entry_id"],"long-id",verified=True,lease_token=item["lease_token"])
    item = q.claim_next("worker","2026-10-15T15:01:00Z")
    assert item["action"] == "schedule"
    q.record_remote(item["entry_id"],"short-id","private",publish_at=rq.slot_utc("2026-10-16"),
        lease_token=item["lease_token"],now="2026-10-15T15:01:00Z")
    assert q.get(item["entry_id"])["state"] == "scheduled"


def test_observed_bad_schedule_and_related_id_fail_closed(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    row = q.record_remote("pair:longform","long-id","private",publish_at="2026-10-15T16:00:00Z",now=NOW)
    assert row["state"] == "blocked" and "differs" in row["block_reason"]
    row = q.record_remote("pair:short","short-id","private",publish_at=rq.slot_utc("2026-10-16"),now=NOW)
    assert row["state"] == "blocked" and "related link" in row["block_reason"]


def test_retries_are_bounded_and_success_clears_attempts(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=2)
    first = q.claim_next("worker",NOW)
    q.fail(first["entry_id"],"safe preflight transient",lease_token=first["lease_token"],safe_to_retry=True,now=NOW)
    second = q.claim_next("worker","2026-10-14T12:00:31Z")
    assert second["entry_id"] == first["entry_id"]
    q.fail(second["entry_id"],"again",lease_token=second["lease_token"],safe_to_retry=True,now="2026-10-14T12:00:31Z")
    row = q.get(first["entry_id"])
    assert row["attempts"] == 2 and row["state"] == "blocked"
    q.record_remote(first["entry_id"],"found-id","private",now=NOW)
    assert q.get(first["entry_id"])["attempts"] == 0


def test_unknown_upload_failure_is_not_automatically_retryable(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    item = q.claim_next("worker",NOW)
    q.fail(item["entry_id"],"connection lost after send",lease_token=item["lease_token"],now=NOW)
    assert q.get(item["entry_id"])["state"] == "blocked"
    assert "uncertain" in q.get(item["entry_id"])["block_reason"]


def test_existing_state_connection_is_not_closed_or_committed_accidentally(tmp_path):
    conn = sqlite3.connect(tmp_path/"state.db")
    conn.execute("CREATE TABLE unrelated (value TEXT)")
    conn.execute("INSERT INTO unrelated VALUES ('pending')")
    with pytest.raises(rq.QueueError):
        rq.ReleaseQueue(conn)
    assert conn.in_transaction
    conn.rollback()
    q = rq.ReleaseQueue(conn)
    q.close()
    assert conn.execute("SELECT count(*) FROM unrelated").fetchone()[0] == 0


def test_missed_slot_needs_an_explicit_new_plan(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    q.record_upload("pair:longform","long-id",now=NOW)
    q.record_remote("pair:longform","long-id","private",now=NOW)
    item = q.claim_next("worker","2026-10-15T15:01:00Z")
    assert item is None
    assert "slot passed" in q.get("pair:longform")["block_reason"]


def test_successful_unchanged_reconcile_does_not_reset_mutation_retry_budget(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=2)
    q.record_upload("pair:longform","long-id",now=NOW)
    q.record_remote("pair:longform","long-id","private",now=NOW)
    schedule = q.claim_next("worker",NOW)
    assert schedule["action"] == "schedule"
    q.fail(schedule["entry_id"],"schedule timed out",lease_token=schedule["lease_token"],now=NOW)
    check = q.claim_next("worker","2026-10-14T12:00:31Z")
    assert check["action"] == "reconcile"
    q.record_remote(check["entry_id"],"long-id","private",lease_token=check["lease_token"],now="2026-10-14T12:00:31Z")
    assert q.get(check["entry_id"])["attempts"] == 1
    schedule = q.claim_next("worker","2026-10-14T12:00:32Z")
    q.fail(schedule["entry_id"],"schedule timed out again",lease_token=schedule["lease_token"],now="2026-10-14T12:00:32Z")
    assert q.get(schedule["entry_id"])["state"] == "blocked"
    assert q.get(schedule["entry_id"])["attempts"] == 2


def test_missing_capability_defers_without_spending_retry_budget(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    item = q.claim_next("worker",NOW)
    q.release_claim(item["entry_id"],item["lease_token"],reason="Studio action awaiting authorized operator",now=NOW)
    row = q.get(item["entry_id"])
    assert row["attempts"] == 0 and row["state"] == "approved" and row["lease_token"] is None
    assert q.claim_next("worker",NOW) is None
    assert q.claim_next("worker","2026-10-14T12:05:01Z")["action"] == "upload_private"


def test_journal_receipt_binding_rejects_different_remote_ids(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    item = q.claim_next("worker",NOW)
    q.save_upload(item["entry_id"],{"phase":"uploaded","remote_id":"durable-id"})
    with pytest.raises(rq.QueueConflict,match="durable journal"):
        q.record_upload(item["entry_id"],"different-id",lease_token=item["lease_token"])
    with pytest.raises(rq.QueueConflict,match="durable journal"):
        q.record_remote(item["entry_id"],"different-id","private",lease_token=item["lease_token"])
    assert q.get(item["entry_id"])["remote_id"] is None


def test_upload_journal_heartbeats_and_rejects_a_stale_owner(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    item = q.claim_next("worker",NOW,30)
    journal = q.journal_for(item["entry_id"],item["lease_token"],lease_seconds=300,
                            clock=lambda:"2026-10-14T12:00:20Z")
    journal.save_upload(item["entry_id"],{"phase":"session","session_uri":"https://upload.invalid/session"})
    assert q.get(item["entry_id"])["lease_until"] == "2026-10-14T12:05:20Z"
    assert q.claim_next("other","2026-10-14T12:00:31Z") is None
    recovered = q.claim_next("other","2026-10-14T12:05:21Z")
    assert recovered["action"] == "upload_private"
    with pytest.raises(rq.QueueConflict):
        journal.save_upload(item["entry_id"],{"phase":"uploaded","remote_id":"stale-owner-id"})
    assert q.get_upload(item["entry_id"])["phase"] == "session"


def test_overdue_public_verification_is_bounded_even_on_successful_reads(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=2)
    q.record_remote("pair:longform","long-id","private",publish_at=rq.slot_utc("2026-10-15"),now=NOW)
    for stamp in ("2026-10-15T15:00:01Z","2026-10-15T15:01:02Z"):
        item = q.claim_next("worker",stamp)
        assert item["action"] == "verify_public"
        q.record_remote(item["entry_id"],"long-id","private",publish_at=rq.slot_utc("2026-10-15"),
            lease_token=item["lease_token"],now=stamp)
    assert q.get("pair:longform")["state"] == "blocked"
    assert q.claim_next("worker","2026-10-15T15:03:00Z") is None


def test_public_short_missing_related_verification_remains_visible(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    q.record_remote("pair:longform","long-id","public",now=NOW)
    q.record_remote("pair:short","short-id","public",related_video_id="wrong-id",now=NOW)
    assert "related link" in q.get("pair:short")["block_reason"]
    item = q.claim_next("worker","2026-10-20T12:00:00Z")
    assert item["action"] == "link_related" and item["remote_id"] == "short-id"
    assert q.get("pair:short")["state"] == "public"
    q.record_related(item["entry_id"],"long-id",verified=True,lease_token=item["lease_token"])
    assert q.claim_next("worker","2026-10-20T12:00:01Z") is None
    assert q.get("pair:short")["block_reason"] == ""


def test_dryrun_wal_database_never_creates_source_sidecars(tmp_path):
    path = tmp_path/"state.db"
    q = rq.ReleaseQueue(path)
    approved(q,tmp_path)
    q.conn.execute("PRAGMA journal_mode=WAL")
    q.close()
    before = {x.name:x.read_bytes() for x in tmp_path.iterdir() if x.name.startswith("state.db")}
    with rq.ReleaseQueue(path,dry_run=True) as dry:
        assert len(dry.entries()) == 2
    after = {x.name:x.read_bytes() for x in tmp_path.iterdir() if x.name.startswith("state.db")}
    assert after == before


def test_dryrun_refuses_active_wal_instead_of_an_incomplete_snapshot(tmp_path):
    path = tmp_path/"state.db"
    q = rq.ReleaseQueue(path)
    q.conn.execute("PRAGMA journal_mode=WAL")
    approved(q,tmp_path)
    before = {x.name:x.read_bytes() for x in tmp_path.iterdir() if x.name.startswith("state.db")}
    with pytest.raises(rq.QueueError,match="active journal"):
        rq.ReleaseQueue(path,dry_run=True)
    after = {x.name:x.read_bytes() for x in tmp_path.iterdir() if x.name.startswith("state.db")}
    assert after == before


def test_expired_session_resumptions_consume_a_bounded_recovery_budget(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=2)
    item = q.claim_next("worker",NOW,30)
    q.save_upload(item["entry_id"],{"phase":"session","session_uri":"https://upload.invalid/session"})
    assert q.claim_next("restart","2026-10-14T12:00:31Z",30)["action"] == "upload_private"
    assert q.claim_next("restart-again","2026-10-14T12:01:02Z",30) is None
    assert q.get(item["entry_id"])["attempts"] == 2
    assert q.claim_next("restart-more","2026-10-14T12:02:00Z",30) is None
    assert q.get(item["entry_id"])["attempts"] == 2


def test_bound_journal_get_save_and_check_are_fenced_on_expiration_and_reclaim(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path)
    clock = [NOW]
    item = q.claim_next("worker",clock[0],300)
    journal = q.bound_journal(item["entry_id"],item["lease_token"],clock=lambda:clock[0])
    journal.save_upload(item["entry_id"],{"phase":"session","session_uri":"https://upload.invalid/session"})
    clock[0] = "2026-10-14T12:05:01Z"
    for operation in (lambda:journal.get_upload(item["entry_id"]),
                      lambda:journal.save_upload(item["entry_id"],{"phase":"uploaded","remote_id":"late-id"}),
                      lambda:journal.check_lease(item["entry_id"])):
        with pytest.raises(rq.QueueConflict):
            operation()
    replacement = q.claim_next("replacement",clock[0],300)
    assert replacement["action"] == "upload_private"
    for operation in (lambda:journal.get_upload(item["entry_id"]),
                      lambda:journal.save_upload(item["entry_id"],{"phase":"uploaded","remote_id":"late-id"}),
                      lambda:journal.check_lease(item["entry_id"])):
        with pytest.raises(rq.QueueConflict):
            operation()
    assert q.get_upload(item["entry_id"])["phase"] == "session"


def test_saved_final_id_recovers_after_dispatcher_failure_without_any_new_upload(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    approved(q,tmp_path,max_attempts=1)
    item = q.claim_next("worker",NOW)
    q.save_upload(item["entry_id"],{"phase":"uploaded","remote_id":"completed-id"})
    q.fail(item["entry_id"],"worker crashed after saved final receipt",lease_token=item["lease_token"],now=NOW)
    assert q.get(item["entry_id"])["needs_reconcile"] == 1
    recovered = q.claim_next("restart","2026-10-14T12:00:31Z")
    assert recovered["action"] == "reconcile" and recovered["remote_id"] == "completed-id"
    q.record_remote(recovered["entry_id"],"completed-id","private",lease_token=recovered["lease_token"],now=NOW)
    assert q.get(item["entry_id"])["state"] == "uploaded_private"


def test_timing_only_reservation_occupies_the_daily_slot_for_normal_pairs(tmp_path):
    q = rq.ReleaseQueue(tmp_path/"state.db")
    q.conn.execute("CREATE TABLE release_timing_slots (slot_utc TEXT PRIMARY KEY,video_id TEXT,request_id TEXT UNIQUE)")
    q.conn.execute("INSERT INTO release_timing_slots VALUES (?,?,?)",(rq.slot_utc("2026-10-15"),"existing-video","move"))
    q.conn.commit()
    assert q.plan_pair("2026-10-15")[0]["slot_local_date"] == "2026-10-16"
    rows = approved(q,tmp_path)
    assert [r["slot_local_date"] for r in rows] == ["2026-10-16","2026-10-17"]
    assert q.conn.execute("SELECT count(*) FROM release_entries e JOIN release_timing_slots t ON e.slot_utc=t.slot_utc").fetchone()[0] == 0


def test_enqueue_rechecks_a_concurrent_timing_reservation_under_its_writer_lock(tmp_path,monkeypatch):
    path = tmp_path/"state.db"
    q = rq.ReleaseQueue(path)
    q.conn.execute("CREATE TABLE release_timing_slots (slot_utc TEXT PRIMARY KEY,video_id TEXT,request_id TEXT UNIQUE)")
    q.conn.commit()
    original = q.plan_pair
    observed_transactions = []

    def reserve_after_preview(*args,**kwargs):
        result = original(*args,**kwargs)
        observed_transactions.append(q.conn.in_transaction)
        if not q.conn.in_transaction:
            # A second worker wins this date after the first worker's preview,
            # but before its BEGIN IMMEDIATE. The transactional allocation
            # must see the new reservation and move both pair dates together.
            with sqlite3.connect(path) as competitor:
                competitor.execute("INSERT INTO release_timing_slots VALUES (?,?,?)",
                                   (rq.slot_utc("2026-10-16"),"existing-video","concurrent-move"))
        return result

    monkeypatch.setattr(q,"plan_pair",reserve_after_preview)
    rows = approved(q,tmp_path)
    assert observed_transactions == [False,True]
    assert [r["slot_local_date"] for r in rows] == ["2026-10-17","2026-10-18"]
    assert q.conn.execute("SELECT count(*) FROM release_entries e JOIN release_timing_slots t ON e.slot_utc=t.slot_utc").fetchone()[0] == 0


def test_approved_slots_are_not_silently_changed_by_a_concurrent_reservation(tmp_path,monkeypatch):
    path = tmp_path/"state.db"
    q = rq.ReleaseQueue(path)
    q.conn.execute("CREATE TABLE release_timing_slots (slot_utc TEXT PRIMARY KEY,video_id TEXT,request_id TEXT UNIQUE)")
    q.conn.commit()
    expected = {row["kind"]:row["slot_utc"] for row in q.plan_pair("2026-10-15")}
    original = q.plan_pair

    def reserve_after_approved_preview(*args,**kwargs):
        result = original(*args,**kwargs)
        if not q.conn.in_transaction:
            with sqlite3.connect(path) as competitor:
                competitor.execute("INSERT INTO release_timing_slots VALUES (?,?,?)",
                                   (rq.slot_utc("2026-10-16"),"existing-video","concurrent-move"))
        return result

    monkeypatch.setattr(q,"plan_pair",reserve_after_approved_preview)
    with pytest.raises(rq.QueueConflict,match="changed after approval"):
        approved(q,tmp_path,expected_slots=expected)
    assert q.entries() == []
    assert q.conn.execute("SELECT count(*) FROM release_pairs").fetchone()[0] == 0
    assert q.conn.execute("SELECT count(*) FROM release_timing_slots").fetchone()[0] == 1
