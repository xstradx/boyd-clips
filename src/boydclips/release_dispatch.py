"""Bounded release execution. Planning is read-only; platform work needs apply.

The queue owns IDs, leases and slots. Existing exact human review packets own
content authorization. Studio handoffs remain pending until a matching fresh
saved-state receipt is observed; a browser attempt is never success.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from . import readiness
from .release_queue import QueueError, ReleaseQueue, slot_utc, utc_timestamp

HELD_VIDEO_IDS = frozenset({"5uEuEMxDCrY"})
TTT_CHANNEL_ID = "UCT5Fde6OzBSFRmxw5mPn2CA"
INTENT_KEYS = ("requestId", "entryId", "operation", "videoId", "channelId", "caseKey",
               "kind", "slotUtc", "longFormVideoId", "artifactSha256", "releaseHash")
SUCCESS = frozenset({"verified_success", "verified_no_op"})


class DispatchError(RuntimeError):
    pass


SHORT_SCHEDULING_BLOCK = (
    "Short scheduling is disabled: pre-release dependency monitoring and its safe "
    "response are not deployed. An approved packet cannot override this deployment hold."
)


def _require_schedule_deployment(kind: str, operation: str) -> None:
    if kind == "short" and operation == "schedule":
        raise DispatchError(SHORT_SCHEDULING_BLOCK)


def _instant(value: Any) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise DispatchError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _asset_signature(path: Path) -> tuple:
    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def intent_digest(intent: dict) -> str:
    payload = {key: intent.get(key) for key in INTENT_KEYS}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def open_state_readonly(path: Path) -> sqlite3.Connection:
    """Never construct Store: that constructor migrates production state."""
    path = Path(path).resolve()
    if not path.is_file():
        raise DispatchError("existing approval state database is missing")
    for suffix in ("-wal", "-journal"):
        journal = Path(str(path) + suffix)
        if journal.exists() and journal.stat().st_size:
            raise DispatchError("approval state has an active journal; wait for its writer to finish")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _check_holds(case_key: str, remote_id: str | None, holds: Any) -> None:
    for hold in holds or ():
        if not isinstance(hold, dict):
            raise DispatchError("release hold registry is malformed")
        if (hold.get("case_key") and hold["case_key"] == case_key) or (remote_id and hold.get("remote_id") == remote_id):
            raise DispatchError("current editorial HOLD: " + str(hold.get("reason") or "Nathan's review required"))


def _existing_upload_binding(queue: ReleaseQueue, packet: dict, checked: dict, entry_id: str) -> str | None:
    binding = packet.get("existing_upload")
    remote_id = packet.get("youtube_video_id") or (binding or {}).get("remote_id")
    if not remote_id:
        return None
    if not isinstance(binding, dict) or any(binding.get(key) != value for key, value in {
            "remote_id": remote_id, "channel_id": TTT_CHANNEL_ID,
            "video_sha256": checked["video"]["sha256"], "release_hash": checked["release_hash"]}.items()):
        raise DispatchError("existing upload needs a receipt bound to its exact ID, channel, video hash and release hash")
    if not str(binding.get("evidence") or "").strip():
        raise DispatchError("existing upload binding needs its evidence")
    if binding.get("source") == "uploader_journal":
        journal = queue.get_upload(entry_id) or {}
        if journal.get("remote_id") != remote_id or journal.get("artifact_sha256") != checked["video"]["sha256"]:
            raise DispatchError("existing upload does not match the durable uploader journal")
    elif binding.get("source") == "explicit_operator":
        who = str(binding.get("recorded_by") or "").strip().casefold()
        if not who or who in {"ai", "agent", "claude", "codex", "model", "automated"}:
            raise DispatchError("existing upload binding needs its human operator")
        _instant(binding.get("recorded_at"))
    else:
        raise DispatchError("existing upload binding must come from an operator or durable uploader journal")
    return str(remote_id)


def import_pair(queue: ReleaseQueue, descriptor_path: Path, *, state_conn: sqlite3.Connection,
                probe: bool = True, holds: Any = None) -> list[dict]:
    path = Path(descriptor_path).resolve()
    descriptor = json.loads(path.read_text(encoding="utf-8"))
    descriptor.setdefault("channel_id", TTT_CHANNEL_ID)
    for key in ("pair_key", "case_key", "first_day", "channel_id"):
        if not isinstance(descriptor.get(key), str) or not descriptor[key].strip():
            raise DispatchError(f"pair descriptor needs {key}")
    if descriptor["channel_id"] != TTT_CHANNEL_ID:
        raise DispatchError("this queue is authorized only for the Texas Trial Tracker channel")
    if descriptor.get("pairing_verified") is not True or not str(descriptor.get("pairing_evidence") or "").strip():
        raise DispatchError("pair relationship needs explicit source verification and evidence")
    slots = {row["kind"]: row["slot_utc"] for row in queue.plan_pair(
        descriptor["first_day"], pair_key=descriptor["pair_key"])}
    assets, evidence = {}, []
    for kind in ("longform", "short"):
        packet_path = Path(descriptor[kind + "_packet"])
        packet_path = (packet_path if packet_path.is_absolute() else path.parent / packet_path).resolve()
        checked = readiness.check_release_preflight(packet_path, conn=state_conn, probe=probe)
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        if packet.get("channel_id") != descriptor["channel_id"]:
            raise DispatchError("approved packet must bind the exact target channel ID")
        if checked["kind"] != kind:
            raise DispatchError("packet kind differs from its pair position")
        if utc_timestamp((checked.get("schedule") or {}).get("at")) != slots[kind]:
            raise DispatchError("approved packet schedule differs from the reserved 10 AM Central slot")
        remote_id = _existing_upload_binding(queue, packet, checked, descriptor["pair_key"] + ":" + kind)
        _check_holds(checked["case_key"], remote_id, holds)
        if remote_id in HELD_VIDEO_IDS or str(checked["case_key"]).split(":")[0] in HELD_VIDEO_IDS:
            raise DispatchError("this video remains on Nathan's explicit HOLD")
        assets[kind] = {"file_path": checked["video"]["path"], "sha256": checked["video"]["sha256"],
            "case_key": checked["case_key"], "remote_id": remote_id,
            "metadata": {"packet_path": str(packet_path), "release_hash": checked["release_hash"],
                "channel_id": descriptor["channel_id"], "never_published": packet.get("never_published") is True}}
        evidence.append(checked["approval"]["evidence"])
    conn = queue.conn
    if conn is not None and conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_timing_slots'").fetchone():
        for kind, reserved_slot in slots.items():
            reserved = conn.execute("SELECT video_id FROM release_timing_slots WHERE slot_utc=?", (reserved_slot,)).fetchone()
            if reserved and reserved[0] != assets[kind].get("remote_id"):
                raise DispatchError("pair import collides with a reserved timing-only daily slot")
    return queue.enqueue_pair(descriptor["pair_key"], descriptor["case_key"], assets["longform"], assets["short"],
        descriptor["first_day"], approved=True, approval_evidence=" | ".join(evidence),
        pairing_verified=True, pairing_evidence=descriptor["pairing_evidence"], expected_slots=slots)


class ReleaseDispatcher:
    def __init__(self, queue: ReleaseQueue, *, state_conn: sqlite3.Connection,
                 publisher_factory: Callable[[], Any] | None = None,
                 clock: Callable[[], datetime] | None = None, probe: bool = True,
                 held_remote_ids: Any = None, holds_provider: Callable[[], Any] | None = None,
                 state_connection_factory: Callable[[], sqlite3.Connection] | None = None):
        self.queue, self.state_conn = queue, state_conn
        self.publisher_factory = publisher_factory
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.probe = probe
        self.held_remote_ids = HELD_VIDEO_IDS | frozenset(held_remote_ids or ())
        self.holds_provider = holds_provider or (lambda: ())
        self.state_connection_factory = state_connection_factory
        self._publisher: Any = None

    def _preflight(self, row: dict) -> dict:
        metadata = row["metadata"]
        _check_holds(row["case_key"], row.get("remote_id"), self.holds_provider())
        if row.get("remote_id") in self.held_remote_ids or row["case_key"].split(":")[0] in self.held_remote_ids:
            raise DispatchError("this video remains on Nathan's explicit HOLD")
        if row.get("hold_reason") or row.get("ambiguous") or not row.get("approved"):
            raise DispatchError("release pair is held, ambiguous, or unapproved")
        if metadata.get("channel_id") != TTT_CHANNEL_ID:
            raise DispatchError("release must target the authorized Texas Trial Tracker channel ID")
        packet_path = Path(metadata["packet_path"])
        packet_bytes = packet_path.read_bytes()
        packet = json.loads(packet_bytes)
        signatures = {}
        for kind in ("video", "thumbnail"):
            asset_path = Path(packet[kind]["path"])
            asset_path = (asset_path if asset_path.is_absolute() else packet_path.parent / asset_path).resolve()
            signatures[str(asset_path)] = _asset_signature(asset_path)
        conn = self.state_connection_factory() if self.state_connection_factory else self.state_conn
        try:
            result = readiness.check_release_preflight(Path(metadata["packet_path"]), conn=conn, probe=self.probe)
        finally:
            if self.state_connection_factory:
                conn.close()
        if packet_path.read_bytes() != packet_bytes or any(_asset_signature(Path(path)) != signature for path, signature in signatures.items()):
            raise DispatchError("release packet or assets changed while preflight was running")
        if packet.get("channel_id") != metadata["channel_id"]:
            raise DispatchError("approved packet must bind the exact target channel ID")
        if (result["release_hash"] != metadata.get("release_hash") or result["kind"] != row["kind"]
                or result["case_key"] != row["case_key"] or result["video"]["sha256"] != row["asset_sha256"]
                or Path(result["video"]["path"]).resolve() != Path(row["file_path"]).resolve()):
            raise DispatchError("queue no longer matches the exact approved release packet")
        if utc_timestamp((result.get("schedule") or {}).get("at")) != row["slot_utc"]:
            raise DispatchError("approved packet schedule differs from queue slot")
        result["_packet_sha256"] = hashlib.sha256(packet_bytes).hexdigest()
        result["_asset_signatures"] = signatures
        return result

    def _current_authorization(self, row: dict, checked: dict) -> None:
        """Cheap per-request fence; full hashes/probes stay at action boundaries."""
        current = self.queue.get(row["entry_id"])
        if not current or not current.get("approved") or current.get("hold_reason") or current.get("ambiguous") \
                or current.get("approved_sha256") != current.get("asset_sha256"):
            raise DispatchError("release approval or queue hold changed during this action")
        if any(current.get(key) != row.get(key) for key in ("case_key", "kind", "slot_utc", "asset_sha256", "metadata")):
            raise DispatchError("release identity changed during this action")
        _check_holds(current["case_key"], current.get("remote_id"), self.holds_provider())
        if current.get("remote_id") in self.held_remote_ids:
            raise DispatchError("this video remains on Nathan's explicit HOLD")
        packet_bytes = Path(row["metadata"]["packet_path"]).read_bytes()
        if hashlib.sha256(packet_bytes).hexdigest() != checked["_packet_sha256"]:
            raise DispatchError("exact approved release packet changed during this action")
        if any(_asset_signature(Path(path)) != signature for path, signature in checked["_asset_signatures"].items()):
            raise DispatchError("approved asset changed during this action")
        packet = json.loads(packet_bytes)
        approved_at, cut_at = _instant(checked["approval"]["approved_at"]), _instant(packet["cut_review"]["reviewed_at"])
        conn = self.state_connection_factory() if self.state_connection_factory else self.state_conn
        try:
            for rejection in readiness._release_rejections(conn, packet):
                rejected_at = _instant(rejection.get("at"))
                if approved_at <= rejected_at or cut_at <= rejected_at:
                    raise DispatchError("current approval ledger rejects this release: " + str(rejection.get("reason") or "review required"))
        finally:
            if self.state_connection_factory:
                conn.close()

    def check(self, pair_key: str | None = None) -> list[dict]:
        results = []
        for row in self.queue.entries(pair_key):
            try:
                checked = self._preflight(row)
                results.append({"entry_id": row["entry_id"],
                    "status": "blocked" if row["kind"] == "short" else "preflight_passed",
                    "release_hash": checked["release_hash"], "content_preflight": "passed",
                    **({"reason": SHORT_SCHEDULING_BLOCK} if row["kind"] == "short" else {})})
            except (readiness.ReadinessError, DispatchError, OSError, KeyError, ValueError) as exc:
                results.append({"entry_id": row["entry_id"], "status": "blocked", "reason": str(exc)})
        return results

    def _backend(self) -> Any:
        if self._publisher is None and self.publisher_factory is not None:
            self._publisher = self.publisher_factory()
        return self._publisher

    def _tables(self) -> sqlite3.Connection:
        if self.queue.dry_run or self.queue.conn is None:
            raise DispatchError("intent persistence needs explicit apply")
        conn = self.queue.conn
        if conn.in_transaction:
            raise DispatchError("finish the current transaction before writing dispatch receipts")
        conn.execute("CREATE TABLE IF NOT EXISTS release_dispatch_intents (request_id TEXT PRIMARY KEY, "
            "entry_id TEXT NOT NULL, operation TEXT NOT NULL, intent_json TEXT NOT NULL, "
            "created_at TEXT NOT NULL, receipt_json TEXT, consumed_at TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS release_dispatch_checkpoints (request_id TEXT PRIMARY KEY, "
                     "intent_digest TEXT NOT NULL, checked_at TEXT NOT NULL, phase TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS release_timing_slots (slot_utc TEXT PRIMARY KEY, "
                     "video_id TEXT NOT NULL, request_id TEXT NOT NULL UNIQUE)")
        if "phase" not in {column[1] for column in conn.execute("PRAGMA table_info(release_dispatch_checkpoints)")}:
            conn.execute("ALTER TABLE release_dispatch_checkpoints ADD COLUMN phase TEXT NOT NULL DEFAULT 'unknown'")
        conn.commit()
        return conn

    def pending_intents(self) -> list[dict]:
        conn = self.queue.conn
        if conn is None or not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                           "AND name='release_dispatch_intents'").fetchone():
            return []
        return [json.loads(row[0]) for row in conn.execute(
            "SELECT intent_json FROM release_dispatch_intents WHERE consumed_at IS NULL ORDER BY created_at")]

    def _timing_row(self, intent: dict) -> dict:
        path = Path(intent["authorizationPath"])
        if hashlib.sha256(path.read_bytes()).hexdigest() != intent.get("authorizationSha256"):
            raise DispatchError("timing authorization changed after its request was prepared")
        request = json.loads(path.read_text(encoding="utf-8"))
        for field, key in (("videoId", "video_id"), ("channelId", "channel_id"), ("caseKey", "case_key"),
                           ("kind", "kind"), ("slotUtc", "slot_utc"), ("requestId", "request_id")):
            matches = utc_timestamp(intent.get(field)) == utc_timestamp(request.get(key)) if field == "slotUtc" else intent.get(field) == request.get(key)
            if not matches:
                raise DispatchError("timing intent differs from its exact authorization: " + field)
        if request.get("scope") != "timing_only_existing_scheduled_video" or request.get("operation") != "schedule_existing" \
                or request.get("kind") != "longform" or request.get("timezone") != "America/Chicago" \
                or request.get("channel_id") != TTT_CHANNEL_ID or not str(request.get("approval_evidence") or "").strip():
            raise DispatchError("timing authorization must name only the approved existing long-form schedule")
        local_day = _instant(request["slot_utc"]).astimezone(ZoneInfo("America/Chicago")).date().isoformat()
        if utc_timestamp(request["slot_utc"]) != slot_utc(local_day):
            raise DispatchError("timing request is outside the daily 10 AM Central slot")
        _check_holds(request["case_key"], request["video_id"], self.holds_provider())
        if request["video_id"] in self.held_remote_ids:
            raise DispatchError("this video remains on Nathan's explicit HOLD")
        target_slot = utc_timestamp(request["slot_utc"])
        if any(row["slot_utc"] == target_slot and row.get("remote_id") != request["video_id"] for row in self.queue.entries()):
            raise DispatchError("timing request collides with a reserved daily slot")
        conn = self.queue.conn
        if conn is not None and conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_timing_slots'").fetchone():
            reserved = conn.execute("SELECT request_id FROM release_timing_slots WHERE slot_utc=?", (target_slot,)).fetchone()
            if reserved and reserved[0] != intent["requestId"]:
                raise DispatchError("timing request collides with another timing authorization")
        return {"entry_id": intent["entryId"], "remote_id": request["video_id"], "kind": "longform",
                "case_key": request["case_key"], "slot_utc": target_slot, "lease_token": None}

    def prepare_timing(self, request_path: Path, *, apply: bool = False) -> dict:
        """A separate timing-only authorization cannot approve or upload content."""
        path = Path(request_path).resolve()
        request = json.loads(path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        prior = request.get("prior_observation") or {}
        prior_slot = utc_timestamp(prior["local_date"] + "T" + prior["local_time"] + ":00" + prior["offset"])
        if prior.get("visibility") != "scheduled":
            raise DispatchError("timing-only request must identify an already scheduled video")
        intent = {"requestId": request["request_id"], "entryId": "timing:" + request["request_id"], "operation": "schedule",
            "videoId": request["video_id"], "channelId": request["channel_id"], "caseKey": request["case_key"],
            "kind": request["kind"], "slotUtc": utc_timestamp(request["slot_utc"]), "longFormVideoId": None,
            "artifactSha256": None, "releaseHash": None, "scope": "timing_only_existing_scheduled_video",
            "expectedBefore": {"visibility": "scheduled", "scheduledUtc": prior_slot},
            "approval": {"mode": "existing_video_schedule", "approved": True, "held": False,
                "videoId": request["video_id"], "channelId": request["channel_id"], "slotUtc": utc_timestamp(request["slot_utc"]),
                "scope": "timing_only_existing_scheduled_video",
                "evidenceRef": str(path) + "#sha256:" + digest, "evidence": request["approval_evidence"]},
            "authorizationPath": str(path), "authorizationSha256": digest, "createdAt": utc_timestamp(self.clock())}
        self._timing_row(intent)
        if _instant(intent["slotUtc"]) <= self.clock():
            raise DispatchError("timing-only slot has passed; never move a public release or apply a past timestamp")
        if apply:
            conn = self._tables()
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._timing_row(intent)
                existing = conn.execute("SELECT intent_json,consumed_at FROM release_dispatch_intents WHERE request_id=?",
                                        (intent["requestId"],)).fetchone()
                if existing:
                    prior_intent = json.loads(existing[0])
                    if prior_intent.get("authorizationSha256") != digest:
                        raise DispatchError("timing request ID already belongs to a different authorization")
                    if existing[1]:
                        conn.commit()
                        return {"status": "already_observed", "request_id": intent["requestId"]}
                    intent = prior_intent
                else:
                    intent["intentDigest"] = intent_digest(intent)
                    conn.execute("INSERT INTO release_timing_slots VALUES (?,?,?)", (intent["slotUtc"], intent["videoId"], intent["requestId"]))
                    conn.execute("INSERT INTO release_dispatch_intents VALUES (?,?,?,?,?,NULL,NULL)",
                        (intent["requestId"], intent["entryId"], "schedule", json.dumps(intent, sort_keys=True), intent["createdAt"]))
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        else:
            intent["intentDigest"] = intent_digest(intent)
        return {"status": "studio_pending" if apply else "dry_run", "intent": intent,
                "note": "Timing-only request: fresh scheduled state, Save and reload remain unverified."}

    def _handoff(self, row: dict, checked: dict) -> dict:
        full = self.queue.get(row["pair_key"] + ":longform") if row["kind"] == "short" else None
        intent = {"requestId": uuid.uuid4().hex, "entryId": row["entry_id"], "operation": row["action"],
            "videoId": row.get("remote_id"), "channelId": row["metadata"]["channel_id"],
            "caseKey": row["case_key"], "kind": row["kind"], "slotUtc": row["slot_utc"],
            "longFormVideoId": full.get("remote_id") if full else None,
            "longFormCaseKey": full.get("case_key") if full else None,
            "pairingVerified": bool(row.get("pairing_verified")), "pairingEvidence": row.get("pairing_evidence"),
            "pairVerification": {"verified": bool(row.get("pairing_verified")), "shortCaseKey": row["case_key"],
                "longFormCaseKey": full.get("case_key") if full else None,
                "reason": row.get("pairing_evidence"), "evidenceRef": row.get("pairing_evidence")},
            "artifactSha256": row["asset_sha256"], "releaseHash": checked["release_hash"],
            "approval": {"approved": True, "held": False, "artifactSha256": row["asset_sha256"],
                "releaseHash": checked["release_hash"], "revision": checked["release_hash"], "currentRevision": checked["release_hash"]},
            "createdAt": utc_timestamp(self.clock())}
        conn = self._tables()
        for pending in self.pending_intents():
            if pending["entryId"] == intent["entryId"] and pending["operation"] == intent["operation"]:
                if any(pending.get(k) != intent.get(k) for k in INTENT_KEYS if k != "requestId"):
                    raise DispatchError("outstanding Studio intent conflicts with current release")
                intent = pending
                break
        else:
            intent["intentDigest"] = intent_digest(intent)
            conn.execute("INSERT INTO release_dispatch_intents VALUES (?,?,?,?,?,NULL,NULL)",
                (intent["requestId"], row["entry_id"], row["action"], json.dumps(intent, sort_keys=True), intent["createdAt"]))
            conn.commit()
        self.queue.release_claim(row["entry_id"], row["lease_token"], reason="Studio saved-state verification pending",
                                 now=self.clock())
        return {"entry_id": row["entry_id"], "status": "studio_pending", "intent": intent,
                "reason": "No supported API action is available; use the user's browser and observe the saved state."}

    def _remote(self, row: dict, backend: Any) -> dict:
        result = backend.get_video_status(row["remote_id"])
        if result.get("id") != row["remote_id"] or (result.get("snippet") or {}).get("channelId") != row["metadata"]["channel_id"]:
            raise DispatchError("remote status does not match exact video and channel IDs")
        return result

    def _public_full(self, row: dict, backend: Any) -> dict | None:
        if row["kind"] != "short":
            return None
        full = self.queue.get(row["pair_key"] + ":longform")
        if not full or not full.get("remote_id") or full["metadata"]["channel_id"] != row["metadata"]["channel_id"]:
            raise DispatchError("Short has no unambiguous same-channel paired full video")
        self._preflight(full)
        remote = self._remote(full, backend)
        status = remote.get("status") or {}
        self.queue.record_remote(full["entry_id"], full["remote_id"], status.get("privacyStatus"),
                                 publish_at=status.get("publishAt"), now=self.clock())
        if (remote.get("status") or {}).get("privacyStatus") != "public":
            raise DispatchError("paired full video is not actually public")
        return full

    def dispatch(self, *, apply: bool = False, owner: str = "release-cli", limit: int = 1) -> list[dict]:
        if not 1 <= limit <= 20:
            raise DispatchError("dispatch limit must be between 1 and 20")
        if not apply:
            # Even a writable queue must not be claimed by the planning path.
            rows = self.check()
            return [{"status": "dry_run", "checks": rows, "entries": self.queue.entries(),
                     "pending_intents": self.pending_intents(), "note": "No state changes or platform calls performed."}]
        if self.queue.dry_run:
            raise DispatchError("apply needs a writable release queue")
        results = []
        for _ in range(limit):
            row = self.queue.claim_next(owner, now=self.clock())
            if row is None:
                break
            external_started = False
            backend, previous_guard = None, None
            try:
                checked = self._preflight(row)
                action = row["action"]
                _require_schedule_deployment(row["kind"], action)
                if action in {"upload_private", "schedule"} and _instant(row["slot_utc"]) <= self.clock():
                    raise DispatchError("release slot passed; a new exact slot needs approval")
                backend = self._backend()
                upload_disabled = action == "upload_private" and backend is not None and hasattr(backend, "cfg") and (
                    not backend.cfg.get("publish.youtube.enabled") or not backend.cfg.get("publish.youtube.api_audited", False))
                if action == "link_related" or backend is None or upload_disabled:
                    results.append(self._handoff(row, checked))
                    continue
                def guard() -> None:
                    self.queue.renew_lease(row["entry_id"], row["lease_token"], now=self.clock())
                    self._current_authorization(row, checked)
                previous_guard = getattr(backend, "lease_guard", None)
                backend.lease_guard = guard
                if action in {"upload_private", "schedule"}:
                    self._public_full(row, backend)
                if action == "upload_private":
                    if backend.get_authenticated_channel_id() != TTT_CHANNEL_ID:
                        raise DispatchError("upload credentials belong to a different YouTube channel")
                    self._preflight(row)
                    guard()
                    external_started = True
                    journal = self.queue.journal_for(row["entry_id"], row["lease_token"], clock=self.clock)
                    uploaded = backend.upload_private(Path(checked["video"]["path"]), checked["title"], checked["description"],
                        upload_key=row["entry_id"], journal=journal, tags=checked["tags"])
                    remote = self._remote(dict(row, remote_id=uploaded.remote_id), backend)
                    guard()
                    status = remote.get("status") or {}
                    if status.get("privacyStatus") != "private":
                        self.queue.record_remote(row["entry_id"], uploaded.remote_id, status.get("privacyStatus"),
                            publish_at=status.get("publishAt"), lease_token=row["lease_token"], now=self.clock())
                        self.queue.hold_pair(row["pair_key"], "Upload reconciliation observed unexpected non-private privacy")
                        raise DispatchError("upload observed non-private privacy; held for reconciliation without changing the remote video")
                    updated = self.queue.record_upload(row["entry_id"], uploaded.remote_id,
                        lease_token=row["lease_token"], now=self.clock())
                    results.append({"entry_id": row["entry_id"], "status": "uploaded_private", "remote_id": updated["remote_id"]})
                elif action in {"reconcile", "verify_public", "schedule"}:
                    remote = self._remote(row, backend)
                    status = remote.get("status") or {}
                    privacy = status.get("privacyStatus")
                    if action == "schedule" and privacy == "private":
                        # Never infer never-published from privacy alone. The API
                        # adapter also rejects a past timestamp and checks readback.
                        upload = self.queue.get_upload(row["entry_id"]) or {}
                        own_private_upload = upload.get("phase") == "uploaded" and upload.get("remote_id") == row["remote_id"]
                        if row["metadata"].get("never_published") is not True and not own_private_upload:
                            raise DispatchError("existing private video's never-published status is unverified")
                        self._preflight(row)
                        guard()
                        external_started = True
                        backend.set_thumbnail(row["remote_id"], Path(checked["thumbnail"]["path"]))
                        self._preflight(row)
                        self._public_full(row, backend)
                        guard()
                        verified = backend.schedule_existing(row["remote_id"], row["slot_utc"],
                            never_published=True)
                        if verified.get("verified") is not True or verified.get("video_id") != row["remote_id"] \
                                or utc_timestamp(verified.get("publish_at")) != row["slot_utc"]:
                            raise DispatchError("API did not verify the exact requested schedule")
                        privacy, status = "private", {"publishAt": row["slot_utc"]}
                    guard()
                    updated = self.queue.record_remote(row["entry_id"], row["remote_id"], privacy,
                        publish_at=status.get("publishAt"), lease_token=row["lease_token"], now=self.clock())
                    results.append({"entry_id": row["entry_id"], "status": updated["state"], "remote_id": row["remote_id"]})
                else:
                    raise DispatchError("unsupported release action: " + action)
            except Exception as exc:
                current = self.queue.get(row["entry_id"])
                if current and current.get("lease_token") == row["lease_token"]:
                    if not external_started:
                        self.queue.release_claim(row["entry_id"], row["lease_token"], reason=str(exc), now=self.clock())
                    else:
                        self.queue.fail(row["entry_id"], str(exc), lease_token=row["lease_token"],
                                        safe_to_retry=type(exc).__name__ == "UploadRetryRequired", now=self.clock())
                results.append({"entry_id": row["entry_id"], "status": "blocked", "reason": str(exc)})
            finally:
                if backend is not None:
                    backend.lease_guard = previous_guard
        return results

    def checkpoint(self, payload: dict, *, apply: bool = False) -> dict:
        """The Studio before-Save callback: persist and recheck current holds."""
        intent = payload.get("intent", payload)
        pending = {item["requestId"]: item for item in self.pending_intents()}
        if not isinstance(intent, dict) or pending.get(intent.get("requestId")) != intent:
            raise DispatchError("checkpoint must name the exact outstanding Studio intent")
        _require_schedule_deployment(intent.get("kind"), intent.get("operation"))
        digest = intent_digest(intent)
        phase = payload.get("phase", "before_save")
        timing = (intent.get("approval") or {}).get("mode") == "existing_video_schedule"
        if payload.get("intentDigest", digest) != digest or phase not in ({"before_save", "before_timing_edit"} if timing else {"before_save"}):
            raise DispatchError("checkpoint phase or binding does not match the before-Save request")
        row = self._timing_row(intent) if timing else self.queue.get(intent["entryId"])
        if row is None or row.get("lease_token"):
            raise DispatchError("checkpoint entry is missing or owned by another worker")
        checked = {"release_hash": None} if timing else self._preflight(row)
        if checked["release_hash"] != intent["releaseHash"] or row.get("remote_id") != intent["videoId"]:
            raise DispatchError("checkpoint intent no longer matches the current release")
        if intent["operation"] == "schedule" and _instant(intent["slotUtc"]) <= self.clock():
            raise DispatchError("release slot passed before Studio Save")
        if intent["operation"] not in {"schedule", "link_related"}:
            raise DispatchError("checkpoint is only for an approved Studio mutation")
        stamp = utc_timestamp(self.clock())
        if apply:
            conn = self._tables()
            conn.execute("INSERT INTO release_dispatch_checkpoints VALUES (?,?,?,?) ON CONFLICT(request_id) DO UPDATE "
                         "SET intent_digest=excluded.intent_digest,checked_at=excluded.checked_at,phase=excluded.phase",
                         (intent["requestId"], digest, stamp, phase))
            conn.commit()
        return {"persisted": apply, "approvalRevalidated": True, "intentDigest": digest,
                "checkedAt": stamp, "phase": phase, "dry_run": not apply}

    def observe(self, receipt: dict, *, apply: bool = False) -> dict:
        """Consume only the outstanding bound Studio intent, never arbitrary IDs."""
        request_id = receipt.get("requestId")
        pending = {intent["requestId"]: intent for intent in self.pending_intents()}
        intent = pending.get(request_id)
        if intent is None:
            raise DispatchError("no outstanding Studio intent for this receipt (or receipt already consumed)")
        _require_schedule_deployment(intent.get("kind"), intent.get("operation"))
        timing = (intent.get("approval") or {}).get("mode") == "existing_video_schedule"
        row = self._timing_row(intent) if timing else self.queue.get(intent["entryId"])
        if row is None:
            raise DispatchError("Studio receipt has no release entry")
        checked = {"release_hash": None} if timing else self._preflight(row)
        if checked["release_hash"] != intent.get("releaseHash"):
            raise DispatchError("Studio intent belongs to an older release revision")
        for key in INTENT_KEYS:
            if receipt.get(key) != intent.get(key):
                raise DispatchError("Studio receipt binding mismatch: " + key)
        if receipt.get("intentDigest") != intent_digest(intent) or receipt.get("intent") != intent:
            raise DispatchError("Studio receipt does not bind the complete saved intent")
        if receipt.get("status") not in SUCCESS or receipt.get("verified") is not True or receipt.get("persistedReadback") is not True:
            return {"status": "studio_pending", "request_id": request_id, "reason": receipt.get("message") or receipt.get("status")}
        if (receipt["status"] == "verified_success" and receipt.get("changed") is not True) or (
                receipt["status"] == "verified_no_op" and receipt.get("changed") is not False):
            raise DispatchError("Studio receipt has inconsistent change status")
        after = receipt.get("after") or {}
        if after.get("videoId") != intent["videoId"] or after.get("channelId") != intent["channelId"]:
            raise DispatchError("Studio readback belongs to a different video or channel")
        now, observed = self.clock(), _instant(after.get("observedAt"))
        if observed < _instant(intent["createdAt"]) or observed > now + timedelta(seconds=30) or now - observed > timedelta(minutes=5):
            raise DispatchError("Studio readback is stale or precedes the request")
        if receipt.get("changed") is True:
            conn = self.queue.conn
            has_table = conn is not None and conn.execute("SELECT 1 FROM sqlite_master WHERE name='release_dispatch_checkpoints'").fetchone()
            checkpoint = conn.execute("SELECT intent_digest,checked_at,phase FROM release_dispatch_checkpoints WHERE request_id=?",
                                      (request_id,)).fetchone() if has_table else None
            if (not checkpoint or checkpoint[0] != intent_digest(intent) or _instant(checkpoint[1]) > observed
                    or checkpoint[2] != "before_save" or now - _instant(checkpoint[1]) > timedelta(minutes=5)):
                raise DispatchError("Studio save lacks its fresh persisted approval checkpoint")
        dom = after.get("dom")
        if not isinstance(dom, str) or not dom or hashlib.sha256(dom.encode("utf-8")).hexdigest() != after.get("domSha256"):
            raise DispatchError("Studio readback lacks its exact DOM evidence")
        operation = intent["operation"]
        privacy = str(after.get("visibility") or "").casefold()
        privacy = "private" if privacy == "scheduled" else privacy
        if operation == "schedule" and (privacy != "private" or utc_timestamp(after.get("scheduledUtc")) != row["slot_utc"]):
            raise DispatchError("Studio did not persist the exact requested private schedule")
        if operation == "verify_public" and privacy != "public":
            raise DispatchError("Studio has not verified this video public")
        if row["kind"] == "short" and operation in {"link_related", "schedule", "verify_public"}:
            full = self.queue.get(row["pair_key"] + ":longform")
            if not full or full["state"] != "public" or after.get("relatedVideoId") != full.get("remote_id"):
                raise DispatchError("Short lacks its exact verified public long-form and saved related video")
            observation = receipt.get("longFormObservation") or {}
            public_at = _instant(observation.get("observedAt"))
            public_dom = observation.get("dom")
            if (observation.get("videoId") != full["remote_id"] or observation.get("channelId") != intent["channelId"]
                    or observation.get("visibility") != "public" or public_at < _instant(intent["createdAt"])
                    or public_at > now + timedelta(seconds=30) or now - public_at > timedelta(minutes=5)
                    or not isinstance(public_dom, str) or not public_dom
                    or hashlib.sha256(public_dom.encode("utf-8")).hexdigest() != observation.get("domSha256")):
                raise DispatchError("Short receipt lacks fresh exact public-long-form evidence")
        if not apply:
            return {"status": "dry_run", "request_id": request_id, "receipt_valid": True}
        if self.queue.dry_run:
            raise DispatchError("observe apply needs a writable queue")
        if row.get("lease_token"):
            raise DispatchError("release currently leased; retry observation after the worker completes")
        self._timing_row(intent) if timing else self._preflight(row)
        if timing:
            if operation != "schedule":
                raise DispatchError("timing-only request cannot perform another operation")
        elif operation == "link_related":
            self.queue.record_related(row["entry_id"], after["relatedVideoId"], verified=True, now=observed)
        elif operation in {"reconcile", "verify_public", "schedule"}:
            self.queue.record_remote(row["entry_id"], intent["videoId"], privacy,
                publish_at=after.get("scheduledUtc"), related_video_id=after.get("relatedVideoId"), now=observed)
        else:
            raise DispatchError("this Studio operation has no supported receipt transition")
        conn = self._tables()
        conn.execute("UPDATE release_dispatch_intents SET receipt_json=?,consumed_at=? WHERE request_id=? AND consumed_at IS NULL",
            (json.dumps(receipt, sort_keys=True), utc_timestamp(now), request_id))
        conn.commit()
        return {"status": "observed_verified", "request_id": request_id, "entry_id": row["entry_id"], "timing_only": timing}


def cmd_release(args: Any) -> int:
    """CLI boundary: no network or queue/state writes unless --apply is present."""
    from .config import load_config
    cfg = load_config()
    state_path = Path(args.state_db) if args.state_db else cfg.path("paths.state_db")
    queue_path = Path(args.queue_db) if args.queue_db else state_path.with_name("release_queue.sqlite3")
    apply = bool(getattr(args, "apply", False))
    conn = None
    try:
        with ReleaseQueue(queue_path, dry_run=not apply) as queue:
            if args.release_command == "list":
                result: Any = {"entries": queue.entries(args.pair), "dry_run": True}
            else:
                conn = open_state_readonly(state_path)
                def factory() -> Any:
                    from .publish import TOKEN_PATH, YouTubePublisher
                    # Existing credentials only. Never initiate an OAuth flow.
                    return YouTubePublisher(cfg, journal=queue, allow_interactive_auth=False) if TOKEN_PATH.is_file() else None
                dispatcher = ReleaseDispatcher(queue, state_conn=conn, publisher_factory=factory,
                    holds_provider=lambda: load_config().get("publish.release_holds", []),
                    state_connection_factory=lambda: open_state_readonly(state_path))
                if args.release_command == "import":
                    result = {"entries": import_pair(queue, Path(args.descriptor), state_conn=conn,
                        holds=load_config().get("publish.release_holds", [])), "dry_run": not apply}
                elif args.release_command == "check":
                    result = dispatcher.check(args.pair)
                elif args.release_command == "dispatch":
                    result = dispatcher.dispatch(apply=apply, limit=args.limit)
                elif args.release_command == "observe":
                    result = dispatcher.observe(json.loads(Path(args.receipt).read_text(encoding="utf-8")), apply=apply)
                elif args.release_command == "checkpoint":
                    result = dispatcher.checkpoint(json.loads(Path(args.intent).read_text(encoding="utf-8")), apply=apply)
                elif args.release_command == "timing":
                    result = dispatcher.prepare_timing(Path(args.request), apply=apply)
                else:
                    raise DispatchError("unknown release command")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if isinstance(result, list) and any(item.get("status") == "blocked" for item in result):
            return 1
        return 0
    except (DispatchError, QueueError, readiness.ReadinessError, OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    finally:
        if conn is not None:
            conn.close()


def add_release_parser(sub: Any) -> None:
    release = sub.add_parser("release", help="durable exact-approved pairs; read-only unless --apply")
    commands = release.add_subparsers(dest="release_command", required=True)
    for name in ("import", "check", "list", "dispatch", "timing", "checkpoint", "observe"):
        command = commands.add_parser(name)
        command.add_argument("--queue-db", help="release queue SQLite path (default beside state DB)")
        command.add_argument("--state-db", help="existing approval/rejection DB; always opened read-only")
        if name in {"import", "dispatch", "timing", "checkpoint", "observe"}:
            command.add_argument("--apply", action="store_true", help="explicitly allow this command's state/platform changes")
        if name == "import":
            command.add_argument("descriptor", help="pair JSON pointing to two already-reviewed exact release packets")
        if name in {"check", "list"}:
            command.add_argument("--pair", default=None)
        if name == "dispatch":
            command.add_argument("--limit", type=int, default=1, help="bounded actions this run (1-20)")
        if name == "observe":
            command.add_argument("receipt", help="saved Studio adapter JSON receipt matching an outstanding intent")
        if name == "checkpoint":
            command.add_argument("intent", help="Studio before-Save checkpoint payload; output is the callback acknowledgement")
        if name == "timing":
            command.add_argument("request", help="explicit timing-only authorization for an existing scheduled video")
        command.set_defaults(func=cmd_release)
