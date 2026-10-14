"""Durable, approval-bound release pairs. This module never contacts a platform.

One slot per calendar day, at 10:00 America/Chicago: a long-form followed by
its Short on the following day. Remote observations and the Short's related
video verification are independent of approval; neither implies the other.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from zoneinfo import ZoneInfo

LOCAL_ZONE = "America/Chicago"
STATES = frozenset({"planned", "approved", "blocked", "uploading", "uploaded_private", "scheduled", "public"})


class QueueError(RuntimeError):
    pass


class QueueConflict(QueueError):
    pass


class DryRunError(QueueError):
    pass


def _day(value: date | str) -> date:
    if isinstance(value, datetime):
        raise ValueError("use a calendar date for a release slot")
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _instant(value: datetime | str | None = None) -> datetime:
    value = datetime.now(timezone.utc) if value is None else value
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return value.astimezone(timezone.utc)


def utc_timestamp(value: datetime | str | None = None) -> str:
    return _instant(value).isoformat(timespec="seconds").replace("+00:00", "Z")


def slot_utc(day: date | str) -> str:
    """The fixed local 10 AM slot; UTC changes automatically with DST."""
    return utc_timestamp(datetime.combine(_day(day), time(10), ZoneInfo(LOCAL_ZONE)))


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS release_pairs (
 pair_key TEXT PRIMARY KEY, case_key TEXT NOT NULL,
 approved INTEGER NOT NULL DEFAULT 0, approval_evidence TEXT NOT NULL DEFAULT '',
 hold_reason TEXT NOT NULL DEFAULT '', ambiguous INTEGER NOT NULL DEFAULT 0,
 pairing_verified INTEGER NOT NULL DEFAULT 0, pairing_evidence TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_entries (
 entry_id TEXT PRIMARY KEY, pair_key TEXT NOT NULL REFERENCES release_pairs(pair_key),
 kind TEXT NOT NULL CHECK(kind IN ('longform','short')), case_key TEXT NOT NULL,
 file_path TEXT NOT NULL, asset_sha256 TEXT NOT NULL, approved_sha256 TEXT,
 metadata_json TEXT NOT NULL, slot_local_date TEXT NOT NULL,
 slot_utc TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
 remote_id TEXT, remote_observed_at TEXT, last_privacy TEXT, observed_publish_at TEXT,
 related_video_id TEXT, related_verified_at TEXT,
 attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL,
 retry_at TEXT, lease_owner TEXT, lease_token TEXT, lease_until TEXT,
 pending_action TEXT, needs_reconcile INTEGER NOT NULL DEFAULT 0,
 last_error TEXT NOT NULL DEFAULT '', block_reason TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
 UNIQUE(pair_key,kind)
);
CREATE UNIQUE INDEX IF NOT EXISTS release_remote_unique ON release_entries(remote_id) WHERE remote_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS release_uploads (
 upload_key TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""


class ReleaseQueue:
    """Use an existing state connection or a DB path; dry_run never creates one.

    An externally supplied connection must have no transaction in progress.
    The caller retains ownership of that connection. A queue opened by path
    owns and closes its own connection. All queue mutations are atomic.
    """
    def __init__(self, db: str | Path | sqlite3.Connection, *, dry_run: bool = False):
        self.dry_run = dry_run
        self._owns = not isinstance(db, sqlite3.Connection)
        self.conn: sqlite3.Connection | None
        if isinstance(db, sqlite3.Connection):
            self.conn = db
        else:
            path = Path(db).resolve()
            if dry_run:
                # mode=ro alone can create WAL/SHM sidecars. Immutable reads do
                # not; refuse an active journal rather than show a stale plan.
                for suffix in ("-wal", "-journal"):
                    journal = Path(str(path)+suffix)
                    if journal.is_file() and journal.stat().st_size:
                        raise QueueError("dry run requires a checkpointed database; an active journal is present")
                self.conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True) if path.is_file() else None
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                self.conn = sqlite3.connect(path, timeout=15)
        if not dry_run:
            assert self.conn is not None
            if self.conn.in_transaction:
                raise QueueError("finish the existing transaction before opening the release queue")
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def close(self) -> None:
        if self._owns and self.conn is not None:
            self.conn.close()
            self.conn = None

    def __enter__(self) -> ReleaseQueue:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _has_tables(self) -> bool:
        return bool(self.conn and self.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='release_entries'").fetchone())

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        if self.dry_run:
            raise DryRunError("dry run cannot change release state")
        assert self.conn is not None
        if self.conn.in_transaction:
            raise QueueError("release operation cannot commit another transaction")
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
        except BaseException:
            self.conn.rollback()
            raise
        else:
            self.conn.commit()

    def _rows(self, where: str = "", params: tuple = ()) -> list[dict[str, Any]]:
        if not self._has_tables():
            return []
        assert self.conn is not None
        cur = self.conn.execute("SELECT e.*,p.approved,p.approval_evidence,p.hold_reason,p.ambiguous,"
            "p.pairing_verified,p.pairing_evidence FROM release_entries e JOIN release_pairs p "
            "ON e.pair_key=p.pair_key " + where + " ORDER BY e.slot_utc,e.entry_id", params)
        names = [x[0] for x in cur.description]
        out = [dict(zip(names, row)) for row in cur.fetchall()]
        for row in out:
            row["metadata"] = json.loads(row.pop("metadata_json"))
        return out

    def entries(self, pair_key: str | None = None) -> list[dict[str, Any]]:
        return self._rows("WHERE e.pair_key=?", (pair_key,)) if pair_key is not None else self._rows()

    def get(self, entry_id: str) -> dict[str, Any] | None:
        rows = self._rows("WHERE e.entry_id=?", (entry_id,))
        return rows[0] if rows else None

    def plan_pair(self, first_day: date | str, *, pair_key: str | None = None) -> list[dict[str, str]]:
        existing = self.entries(pair_key) if pair_key else []
        if existing:
            return [{k: row[k] for k in ("kind", "slot_local_date", "slot_utc")} for row in existing]
        occupied = {row["slot_local_date"] for row in self.entries()}
        if self.conn is not None and self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='release_timing_slots'").fetchone():
            occupied.update(_instant(row[0]).astimezone(ZoneInfo(LOCAL_ZONE)).date().isoformat()
                            for row in self.conn.execute("SELECT slot_utc FROM release_timing_slots"))
        first = _day(first_day)
        while first.isoformat() in occupied or (first + timedelta(days=1)).isoformat() in occupied:
            first += timedelta(days=1)
        return [{"kind": kind, "slot_local_date": (first + timedelta(days=i)).isoformat(),
                 "slot_utc": slot_utc(first + timedelta(days=i))} for i, kind in enumerate(("longform", "short"))]

    def enqueue_pair(self, pair_key: str, case_key: str, longform: dict, short: dict,
                     first_day: date | str, *, approved: bool = False, approval_evidence: str = "",
                     hold_reason: str = "", ambiguous: bool = False, pairing_verified: bool = False,
                     pairing_evidence: str = "", max_attempts: int = 3,
                     expected_slots: dict[str, str] | None = None) -> list[dict[str, Any]]:
        if not pair_key.strip() or not case_key.strip():
            raise ValueError("pair_key and case_key are required")
        if not 1 <= max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10")
        assets = {"longform": longform, "short": short}
        if expected_slots is not None and set(expected_slots) != set(assets):
            raise ValueError("expected_slots must name both longform and short")
        checked_slots = ({kind:utc_timestamp(value) for kind,value in expected_slots.items()}
                         if expected_slots is not None else None)
        for asset in assets.values():
            if not asset.get("file_path") or not re.fullmatch(r"[a-fA-F0-9]{64}", str(asset.get("sha256", ""))):
                raise ValueError("each release asset needs a file_path and exact SHA256")
            if asset.get("state", "planned") not in {"planned", "uploaded_private", "scheduled", "public"}:
                raise ValueError("invalid initial remote state")
            if asset.get("state", "planned") != "planned" and not asset.get("remote_id"):
                raise ValueError("an observed remote state needs a remote ID")
        if approved and not approval_evidence.strip():
            raise ValueError("approval needs explicit operator evidence")
        differing = len({str(a.get("case_key") or case_key) for a in assets.values()}) > 1
        if differing and not (pairing_verified and pairing_evidence.strip()):
            ambiguous = True
        now = utc_timestamp()
        slots = self.plan_pair(first_day, pair_key=pair_key)
        rows = []
        for slot in slots:
            kind = slot["kind"]
            asset = assets[kind]
            state = "approved" if approved else "planned"
            # Imported remote IDs must be read back before their status is trusted.
            if asset.get("remote_id"):
                state = "uploaded_private"
            rows.append({"entry_id": f"{pair_key}:{kind}", "pair_key": pair_key, "kind": kind,
                "case_key": str(asset.get("case_key") or case_key), "file_path": str(asset["file_path"]),
                "asset_sha256": asset["sha256"].lower(), "approved_sha256": asset["sha256"].lower() if approved else None,
                "metadata": dict(asset.get("metadata") or {}), **slot, "state": state,
                "remote_id": asset.get("remote_id") or None, "approved": bool(approved),
                "approval_evidence": approval_evidence, "hold_reason": hold_reason, "ambiguous": bool(ambiguous),
                "pairing_verified": bool(pairing_verified), "pairing_evidence": pairing_evidence,
                "needs_reconcile": int(bool(asset.get("remote_id"))), "max_attempts": max_attempts})
        if self.dry_run:
            return [dict(row, dry_run=True) for row in rows]
        with self._tx() as conn:
            existing = self.entries(pair_key)
            if existing:
                for old, new in zip(existing, rows):
                    if any(old[k] != new[k] for k in ("case_key", "file_path", "asset_sha256", "metadata")):
                        raise QueueConflict("existing release asset changed; create a reviewed revision instead")
                    if new["remote_id"] and old["remote_id"] != new["remote_id"]:
                        raise QueueConflict("existing release has a different remote ID")
                return existing
            # The preview can race a timing-only reservation or another pair.
            # Allocate again while holding the same SQLite writer lock that
            # the timing-only path uses to check these entries.
            for row, slot in zip(rows,self.plan_pair(first_day,pair_key=pair_key)):
                row.update(slot)
            if checked_slots is not None and any(row["slot_utc"] != checked_slots[row["kind"]] for row in rows):
                raise QueueConflict("release dates changed after approval preflight; review the new slots")
            conn.execute("INSERT INTO release_pairs VALUES (?,?,?,?,?,?,?,?,?,?)", (pair_key,case_key,int(approved),
                approval_evidence,hold_reason,int(ambiguous),int(pairing_verified),pairing_evidence,now,now))
            for row in rows:
                conn.execute("INSERT INTO release_entries (entry_id,pair_key,kind,case_key,file_path,asset_sha256,"
                    "approved_sha256,metadata_json,slot_local_date,slot_utc,state,remote_id,max_attempts,needs_reconcile,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tuple(row[k] for k in ("entry_id","pair_key","kind","case_key",
                    "file_path","asset_sha256","approved_sha256")) + (json.dumps(row["metadata"],sort_keys=True),) +
                    tuple(row[k] for k in ("slot_local_date","slot_utc","state","remote_id","max_attempts","needs_reconcile")) + (now,))
        return self.entries(pair_key)

    def approve_pair(self, pair_key: str, approval_evidence: str, expected_hashes: dict[str, str]) -> list[dict]:
        if not approval_evidence.strip():
            raise ValueError("approval needs explicit operator evidence")
        with self._tx() as conn:
            rows = self.entries(pair_key)
            if len(rows) != 2 or any(expected_hashes.get(r["kind"], "").lower() != r["asset_sha256"] for r in rows):
                raise QueueConflict("approval hashes do not match the complete pair")
            conn.execute("UPDATE release_pairs SET approved=1,approval_evidence=?,updated_at=? WHERE pair_key=?",
                         (approval_evidence,utc_timestamp(),pair_key))
            conn.execute("UPDATE release_entries SET approved_sha256=asset_sha256,state=CASE WHEN state='planned' "
                         "THEN 'approved' ELSE state END,updated_at=? WHERE pair_key=?", (utc_timestamp(),pair_key))
        return self.entries(pair_key)

    def hold_pair(self, pair_key: str, reason: str) -> None:
        if not reason.strip():
            raise ValueError("a hold needs a reason")
        with self._tx() as conn:
            if not self.entries(pair_key):
                raise QueueError("unknown release pair")
            conn.execute("UPDATE release_pairs SET hold_reason=?,updated_at=? WHERE pair_key=?",(reason,utc_timestamp(),pair_key))

    def get_upload(self, upload_key: str) -> dict | None:
        if not self._has_tables():
            return None
        assert self.conn is not None
        row = self.conn.execute("SELECT payload FROM release_uploads WHERE upload_key=?",(upload_key,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_upload(self, upload_key: str, state: dict, *, lease_token: str | None = None,
                    lease_seconds: int = 300, now: datetime | str | None = None) -> None:
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("upload heartbeat lease must be bounded")
        payload = json.dumps(state,sort_keys=True,ensure_ascii=False)
        with self._tx() as conn:
            if lease_token:
                self._guard(upload_key,lease_token,require_active=True,now=now)
            old = self.get_upload(upload_key) or {}
            if old.get("remote_id") and state.get("remote_id") != old["remote_id"]:
                raise QueueConflict("cannot erase or replace an upload's durable remote ID")
            entry = self.get(upload_key)
            if entry and state.get("remote_id") and entry["remote_id"] and state["remote_id"] != entry["remote_id"]:
                raise QueueConflict("journal receipt conflicts with the release entry remote ID")
            if entry and state.get("artifact_sha256") and state["artifact_sha256"] != entry["asset_sha256"]:
                raise QueueConflict("journal artifact differs from the approved release asset")
            conn.execute("INSERT INTO release_uploads VALUES (?,?,?) ON CONFLICT(upload_key) DO UPDATE "
                         "SET payload=excluded.payload,updated_at=excluded.updated_at",(upload_key,payload,utc_timestamp(now)))
            if lease_token:
                conn.execute("UPDATE release_entries SET lease_until=?,updated_at=? WHERE entry_id=?",
                    (utc_timestamp(_instant(now)+timedelta(seconds=lease_seconds)),utc_timestamp(now),upload_key))

    def renew_lease(self, entry_id: str, lease_token: str, *, lease_seconds: int = 300,
                    now: datetime | str | None = None) -> None:
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("renewed lease must be bounded")
        with self._tx() as conn:
            self._guard(entry_id,lease_token,require_active=True,now=now)
            conn.execute("UPDATE release_entries SET lease_until=?,updated_at=? WHERE entry_id=?",
                (utc_timestamp(_instant(now)+timedelta(seconds=lease_seconds)),utc_timestamp(now),entry_id))

    def journal_for(self, entry_id: str, lease_token: str, *, lease_seconds: int = 300,
                    clock: Callable[[], datetime | str] | None = None) -> _LeaseJournal:
        """Publisher adapter: each journal write checks ownership and heartbeats."""
        if lease_seconds < 300 or lease_seconds > 3600:
            raise ValueError("publisher lease must be between 300 and 3600 seconds")
        self._guard(entry_id,lease_token,require_active=True,now=clock() if clock else None)
        return _LeaseJournal(self,entry_id,lease_token,lease_seconds,clock)

    bound_journal = journal_for

    def validate_asset(self, entry_id: str) -> None:
        row = self.get(entry_id)
        if row is None:
            raise QueueError("unknown release entry")
        try:
            actual = file_sha256(row["file_path"])
        except OSError as exc:
            raise QueueError(f"release asset is unavailable: {exc}") from exc
        if actual != row["asset_sha256"]:
            raise QueueError("release asset bytes changed after approval")

    def _action(self, row: dict, now: str) -> tuple[str | None, str]:
        if row["hold_reason"]:
            return None, "held: " + row["hold_reason"]
        if row["ambiguous"]:
            return None, "pair relationship requires explicit source verification"
        if not row["approved"] or row["approved_sha256"] != row["asset_sha256"]:
            return None, "exact release asset has not been approved"
        if row["lease_until"] and row["lease_until"] > now:
            return None, "leased by " + str(row["lease_owner"])
        if row["retry_at"] and row["retry_at"] > now:
            return None, "waiting for bounded retry"
        expired = bool(row["lease_token"])
        journal = self.get_upload(row["entry_id"]) or {}
        if row["attempts"] >= row["max_attempts"] and not (not row["remote_id"] and journal.get("remote_id")):
            return None, "retry limit reached; operator reconciliation required"
        if row["remote_id"] or journal.get("remote_id"):
            if expired or row["needs_reconcile"] or (not row["remote_id"] and journal.get("remote_id")):
                return "reconcile", ""
        elif row["state"] == "uploading" or expired or row["state"] == "blocked":
            if journal.get("session_uri") and row["state"] != "blocked":
                return "upload_private", ""
            return None, (row["block_reason"] if row["state"] == "blocked" and row["block_reason"] else
                          "upload outcome uncertain; reconcile before any new upload")
        if row["state"] == "public":
            if row["kind"] == "longform":
                return None, row["block_reason"]
            full = self.get(f"{row['pair_key']}:longform")
            if not full or full["state"] != "public" or not full["remote_observed_at"]:
                return None, "public Short still lacks its verified public paired full video"
            if row["related_video_id"] != full["remote_id"] or not row["related_verified_at"]:
                return "link_related", ""
            return None, ""
        if row["state"] == "scheduled":
            return ("verify_public", "") if now >= row["slot_utc"] else (None, "waiting for scheduled slot")
        if row["state"] == "blocked":
            return None, row["block_reason"]
        if row["kind"] == "short":
            longform = self.get(f"{row['pair_key']}:longform")
            if not longform or longform["state"] != "public" or not longform["remote_observed_at"]:
                return None, "paired full video has not been verified public"
            if row["remote_id"] and (row["related_video_id"] != longform["remote_id"] or not row["related_verified_at"]):
                return "link_related", ""
        if row["slot_utc"] <= now:
            return None, "release slot passed; choose and approve a replacement slot"
        if not row["remote_id"]:
            return "upload_private", ""
        return "schedule", ""

    def claim_next(self, owner: str, now: datetime | str | None = None, lease_seconds: int = 300) -> dict | None:
        if not owner.strip() or not 1 <= lease_seconds <= 3600:
            raise ValueError("owner and a bounded lease are required")
        instant = _instant(now)
        stamp = utc_timestamp(instant)

        def choose(conn: sqlite3.Connection | None) -> dict | None:
            for row in self.entries():
                # A worker that disappeared during an operation consumed a
                # recovery attempt even if it never called fail(). Count each
                # expired lease once, and retain uncertainty in the state.
                if row["lease_token"] and row["lease_until"] <= stamp and row["pending_action"]:
                    row["attempts"] += 1
                    if conn is not None:
                        conn.execute("UPDATE release_entries SET attempts=?,pending_action=NULL WHERE entry_id=?",
                                     (row["attempts"],row["entry_id"]))
                    row["pending_action"] = None
                action, reason = self._action(row,stamp)
                if action is None:
                    if conn is not None and row["block_reason"] != reason:
                        conn.execute("UPDATE release_entries SET block_reason=? WHERE entry_id=?",(reason,row["entry_id"]))
                    continue
                if not self.dry_run and action in {"upload_private","schedule","link_related"}:
                    try:
                        self.validate_asset(row["entry_id"])
                    except QueueError as exc:
                        assert conn is not None
                        conn.execute("UPDATE release_entries SET state='blocked',block_reason=?,lease_owner=NULL,"
                            "lease_token=NULL,lease_until=NULL WHERE entry_id=?",(str(exc),row["entry_id"]))
                        continue
                token = None if self.dry_run else uuid.uuid4().hex
                journal = self.get_upload(row["entry_id"]) or {}
                row["remote_id"] = row["remote_id"] or journal.get("remote_id")
                if conn is not None:
                    conn.execute("UPDATE release_entries SET lease_owner=?,lease_token=?,lease_until=?,pending_action=?,"
                        "block_reason='',state=CASE WHEN ?='upload_private' THEN 'uploading' ELSE state END,"
                        "remote_id=COALESCE(remote_id,?),updated_at=? WHERE entry_id=?",(owner,token,
                        utc_timestamp(instant+timedelta(seconds=lease_seconds)),action,action,row["remote_id"],stamp,row["entry_id"]))
                return dict(row,action=action,lease_token=token,dry_run=self.dry_run)
            return None

        if self.dry_run:
            return choose(None)
        with self._tx() as conn:
            return choose(conn)

    def _guard(self, entry_id: str, lease_token: str | None, *, require_active: bool = False,
               now: datetime | str | None = None) -> dict:
        row = self.get(entry_id)
        if not row:
            raise QueueError("unknown release entry")
        if row["lease_token"] and lease_token != row["lease_token"]:
            raise QueueConflict("release lease is owned by another worker")
        if lease_token and lease_token != row["lease_token"]:
            raise QueueConflict("release lease is stale")
        if require_active and (not lease_token or not row["lease_until"] or row["lease_until"] <= utc_timestamp(now)):
            raise QueueConflict("release lease expired; reconcile before sending")
        return row

    def release_claim(self, entry_id: str, lease_token: str, *, reason: str = "", now: datetime | str | None = None,
                      retry_after_s: int = 300, external_started: bool = False) -> dict:
        """Defer a missing capability before sending; this is not a failed attempt.

        Once an external action starts, use fail() or a durable receipt instead.
        Existing upload journals survive this deferral unchanged.
        """
        if external_started:
            raise QueueError("an external action needs reconciliation, not an unattempted deferral")
        if not 1 <= retry_after_s <= 86400:
            raise ValueError("deferred retry must be bounded")
        with self._tx() as conn:
            row = self._guard(entry_id,lease_token)
            journal = self.get_upload(entry_id) or {}
            state = "approved" if row["state"] == "uploading" and not journal else row["state"]
            conn.execute("UPDATE release_entries SET state=?,block_reason=?,retry_at=?,"
                "lease_owner=NULL,lease_token=NULL,lease_until=NULL,pending_action=NULL,updated_at=? WHERE entry_id=?",
                (state,reason,utc_timestamp(_instant(now)+timedelta(seconds=retry_after_s)),utc_timestamp(now),entry_id))
        return self.get(entry_id)  # type: ignore[return-value]

    def record_upload(self, entry_id: str, remote_id: str, *, lease_token: str | None = None,
                      now: datetime | str | None = None) -> dict:
        if not remote_id.strip():
            raise ValueError("remote ID required")
        with self._tx() as conn:
            row = self._guard(entry_id,lease_token)
            journal = self.get_upload(entry_id) or {}
            if journal.get("remote_id") and journal["remote_id"] != remote_id:
                raise QueueConflict("upload receipt conflicts with its durable journal remote ID")
            if row["remote_id"] and row["remote_id"] != remote_id:
                raise QueueConflict("remote ID differs from the recorded upload")
            conn.execute("UPDATE release_entries SET remote_id=?,state='uploaded_private',needs_reconcile=1,"
                "attempts=0,retry_at=NULL,lease_owner=NULL,lease_token=NULL,lease_until=NULL,pending_action=NULL,"
                "updated_at=? WHERE entry_id=?",(remote_id,utc_timestamp(now),entry_id))
        return self.get(entry_id)  # type: ignore[return-value]

    def record_remote(self, entry_id: str, remote_id: str, privacy: str, *, publish_at: datetime | str | None = None,
                      related_video_id: str | None = None, lease_token: str | None = None,
                      now: datetime | str | None = None) -> dict:
        if not remote_id.strip() or privacy not in {"public","private","unlisted"}:
            raise ValueError("a remote ID and observed privacy are required")
        stamp = utc_timestamp(now)
        published = utc_timestamp(publish_at) if publish_at is not None else None
        with self._tx() as conn:
            row = self._guard(entry_id,lease_token)
            journal = self.get_upload(entry_id) or {}
            if journal.get("remote_id") and journal["remote_id"] != remote_id:
                raise QueueConflict("remote observation conflicts with its durable journal remote ID")
            if row["remote_id"] and row["remote_id"] != remote_id:
                raise QueueConflict("remote observation belongs to a different video")
            state = "public" if privacy == "public" else "scheduled" if published else "uploaded_private"
            reason = ""
            if privacy == "unlisted":
                state,reason = "blocked","unexpected unlisted privacy; operator reconciliation required"
            elif privacy == "private" and published and published != row["slot_utc"]:
                state,reason = "blocked","remote schedule differs from the reserved slot"
            related_at = None
            if row["kind"] == "short" and related_video_id:
                full = self.get(f"{row['pair_key']}:longform")
                if full and full["state"] == "public" and full["remote_observed_at"] and related_video_id == full["remote_id"]:
                    related_at = stamp
            if row["kind"] == "short" and state in {"scheduled", "public"}:
                full = self.get(f"{row['pair_key']}:longform")
                linked = related_video_id if related_video_id is not None else row["related_video_id"]
                verified = related_at or (row["related_verified_at"] if linked == row["related_video_id"] else None)
                if not full or full["state"] != "public" or not full["remote_observed_at"] or linked != full["remote_id"] or not verified:
                    reason = "observed Short release lacks a verified public full video and related link"
                    if state == "scheduled":
                        state = "blocked"
            retry = utc_timestamp(_instant(now)+timedelta(seconds=60)) if state == "scheduled" and stamp >= row["slot_utc"] else None
            unchanged = state == row["state"]
            failures = row["attempts"] if unchanged else 0
            if row["pending_action"] == "verify_public" and state == "scheduled" and stamp >= row["slot_utc"]:
                failures += 1
                if failures >= row["max_attempts"]:
                    state,reason = "blocked","public verification retry limit reached; remote video remains private"
            conn.execute("UPDATE release_entries SET remote_id=?,state=?,remote_observed_at=?,last_privacy=?,"
                "observed_publish_at=?,related_video_id=COALESCE(?,related_video_id),related_verified_at=COALESCE(?,related_verified_at),"
                "needs_reconcile=0,attempts=?,retry_at=?,"
                "lease_owner=NULL,lease_token=NULL,lease_until=NULL,pending_action=NULL,"
                "block_reason=?,last_error='',updated_at=? WHERE entry_id=?",(remote_id,state,stamp,privacy,published,
                related_video_id,related_at,failures,retry,reason,stamp,entry_id))
        return self.get(entry_id)  # type: ignore[return-value]
    def record_related(self, entry_id: str, related_video_id: str, *, verified: bool,
                       lease_token: str | None = None, now: datetime | str | None = None) -> dict:
        if verified is not True:
            raise QueueError("related video must be read back from the platform")
        with self._tx() as conn:
            row = self._guard(entry_id,lease_token)
            full = self.get(f"{row['pair_key']}:longform")
            if row["kind"] != "short" or not row["remote_id"] or not full or full["state"] != "public" or not full["remote_observed_at"] or full["remote_id"] != related_video_id:
                raise QueueError("Short must link to its verified public paired full video")
            conn.execute("UPDATE release_entries SET related_video_id=?,related_verified_at=?,attempts=0,"
                "lease_owner=NULL,lease_token=NULL,lease_until=NULL,pending_action=NULL,block_reason='',updated_at=? WHERE entry_id=?",
                (related_video_id,utc_timestamp(now),utc_timestamp(now),entry_id))
        return self.get(entry_id)  # type: ignore[return-value]

    def fail(self, entry_id: str, error: str, *, lease_token: str | None = None, safe_to_retry: bool = False,
             now: datetime | str | None = None) -> dict:
        with self._tx() as conn:
            row = self._guard(entry_id,lease_token)
            journal = self.get_upload(entry_id) or {}
            known_remote = row["remote_id"] or journal.get("remote_id")
            unknown = not known_remote and not safe_to_retry
            failures = row["attempts"] + 1
            state = "blocked" if unknown or failures >= row["max_attempts"] else (
                "approved" if row["state"] == "uploading" else row["state"])
            reason = "upload outcome uncertain; reconcile before any new upload" if unknown else (
                "retry limit reached; operator reconciliation required" if state == "blocked" else "")
            retry = utc_timestamp(_instant(now)+timedelta(seconds=min(3600,30*2**max(0,failures-1))))
            conn.execute("UPDATE release_entries SET state=?,last_error=?,block_reason=?,retry_at=?,"
                "needs_reconcile=?,attempts=?,lease_owner=NULL,lease_token=NULL,lease_until=NULL,pending_action=NULL,updated_at=? WHERE entry_id=?",
                (state,error,reason,retry,int(bool(known_remote) and not safe_to_retry),failures,utc_timestamp(now),entry_id))
        return self.get(entry_id)  # type: ignore[return-value]


class _LeaseJournal:
    """Narrow journal capability; session URIs stay out of release reports."""
    def __init__(self, queue: ReleaseQueue, entry_id: str, lease_token: str, lease_seconds: int,
                 clock: Callable[[], datetime | str] | None):
        self.queue,self.entry_id,self.lease_token = queue,entry_id,lease_token
        self.lease_seconds,self.clock = lease_seconds,clock

    def get_upload(self, upload_key: str) -> dict | None:
        if upload_key != self.entry_id:
            raise QueueConflict("upload journal belongs to a different release entry")
        with self.queue._tx():
            self.queue._guard(self.entry_id,self.lease_token,require_active=True,now=self.clock() if self.clock else None)
            return self.queue.get_upload(upload_key)

    def check_lease(self, upload_key: str) -> None:
        if upload_key != self.entry_id:
            raise QueueConflict("upload journal belongs to a different release entry")
        self.queue.renew_lease(self.entry_id,self.lease_token,lease_seconds=self.lease_seconds,
                               now=self.clock() if self.clock else None)

    def save_upload(self, upload_key: str, state: dict) -> None:
        if upload_key != self.entry_id:
            raise QueueConflict("upload journal belongs to a different release entry")
        self.queue.save_upload(upload_key,state,lease_token=self.lease_token,lease_seconds=self.lease_seconds,
                               now=self.clock() if self.clock else None)
