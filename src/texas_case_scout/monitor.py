"""Replay-safe local bridge from untrusted monitor messages to footage evidence."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from .models import _text, _timestamp, utc_now
from .normalize import canonical_url, identity_text
from .research import _keys
from .store import StoreError

SOURCE_THREAD_ID = "6aa22579-71e8-83e9-bc3f-8d54ff19490d"
APPLICATION_ID = 0x54534D31  # TSM1
SCHEMA_VERSION = 1
STRUCTURED_BLOCK = re.compile(
    r"```tx-bodycam-monitor-v1\s*\n(?P<json>.*?)\n```", re.I | re.S
)
HEADING = re.compile(r"(?m)^\s*(?:\*\*)?(?P<number>\d+)\.\s*(?:\*\*)?(?P<title>[^\n]+)")
SCORE = re.compile(r"\b(?P<score>\d{1,3})/100\b")

RECORDING_TYPES = frozenset({
    "BODYCAM", "DASHCAM", "INTERVIEW_VIDEO", "INTERVIEW_AUDIO",
    "SURVEILLANCE_VIDEO", "BOOKING_VIDEO", "COURT_EXHIBIT", "OTHER",
})
ACCESS_STATES = frozenset({"PUBLIC_DIRECT", "PUBLIC_PAGE", "ACCESS_BLOCKED", "REMOVED", "UNKNOWN"})
INSPECTION_METHODS = frozenset({"metadata_only", "sampled_frames", "playback"})
EVENT_MATCHES = frozenset({"MATCHED", "AMBIGUOUS", "WRONG_EVENT"})
INVENTORY_BASES = frozenset({"OFFICIAL_COMPLETE", "OFFICIAL_PARTIAL", "INFERRED", "UNKNOWN"})
PUBLIC_STATES = frozenset({"YES", "NO", "UNKNOWN"})
LINK_BASES = frozenset({"case_number", "incident_number", "source_url", "incident_date_agency_location"})


def digest(value) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def file_digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def monitor_database_path(scout_database_path: Path) -> Path:
    path = Path(scout_database_path)
    return path.with_name(f"{path.stem}.monitor.sqlite3")


def media_identity(url: str) -> str:
    canonical = canonical_url(url)
    host = (urlsplit(canonical).hostname or "").lower()
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}:
        from .youtube import video_id
        return "youtube:" + video_id(canonical)
    return "url:" + canonical


def incident_identity(review: dict) -> str:
    identity = review["identity"]
    agencies = sorted(identity_text(agency) for agency in identity["agencies"])
    if identity["incident_number"]:
        basis = {"agencies": agencies,
                 "incident_number": identity_text(identity["incident_number"])}
    else:
        basis = {"agencies": agencies, "date": identity["date"],
                 "location": identity_text(identity["location"])}
    return digest(basis)


def _optional_text(value, label: str) -> None:
    if value is not None:
        _text(value, label)


def _source_urls(sources: list[dict]) -> set[str]:
    if not isinstance(sources, list) or not sources:
        raise ValueError("review requires at least one factual source")
    urls: set[str] = set()
    for source in sources:
        _keys(source, "url title", "monitor source")
        _text(source["title"], "source title")
        url = canonical_url(source["url"])
        if "chatgpt.com" in url:
            raise ValueError("monitor chat is not a factual source")
        if url in urls:
            raise ValueError("review source URLs must be unique")
        urls.add(url)
    return urls


def _refs(values, urls: set[str], label: str, *, required: bool = True) -> None:
    if not isinstance(values, list) or (required and not values):
        raise ValueError(f"{label} requires source URLs")
    if any(not isinstance(value, str) or canonical_url(value) not in urls for value in values):
        raise ValueError(f"{label} references an uncatalogued source URL")


def _structured_leads(text: str) -> list[dict] | None:
    blocks = list(STRUCTURED_BLOCK.finditer(text))
    if not blocks:
        return None
    if len(blocks) != 1:
        raise ValueError("monitor message must contain at most one structured block")
    data = json.loads(blocks[0].group("json"))
    _keys(data, "type incidents", "structured monitor payload")
    if data["type"] != "TX_BODYCAM_MONITOR_V1":
        raise ValueError("unsupported structured monitor payload type")
    incidents = data["incidents"]
    if not isinstance(incidents, list) or not 0 <= len(incidents) <= 10:
        raise ValueError("structured monitor payload requires 0 to 10 incidents")
    seen = set()
    parsed = []
    for incident in incidents:
        _keys(incident, "incident_key title text score", "structured monitor incident")
        for key in ("incident_key", "title", "text"):
            _text(incident[key], key)
        if incident["incident_key"] in seen:
            raise ValueError("duplicate incident_key in structured monitor payload")
        seen.add(incident["incident_key"])
        score = incident["score"]
        if score is not None and (type(score) is not int or not 0 <= score <= 100):
            raise ValueError("monitor score must be an integer from 0 to 100 or null")
        parsed.append(dict(incident))
    return parsed


def _legacy_leads(text: str) -> list[dict]:
    """Parse old numbered score headings. This remains an inbox fallback."""
    headings = []
    for match in HEADING.finditer(text):
        scored = SCORE.search(match["title"])
        if scored:
            headings.append((match, int(scored["score"])))
    result = []
    for index, (match, score) in enumerate(headings):
        end = headings[index + 1][0].start() if index + 1 < len(headings) else len(text)
        title = re.sub(r"\s*[—–-]\s*\d{1,3}/100.*$", "", match["title"])
        title = title.replace("**", "").strip()
        result.append({
            "incident_key": f"legacy:{match['number']}:{digest(title)[:12]}",
            "title": title,
            "text": text[match.start():end].strip(),
            "score": score,
        })
    return result


def extract_leads(text: str) -> tuple[list[dict], str | None]:
    """Return parsed leads plus an error retained beside every unparsed message."""
    try:
        structured = _structured_leads(text)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        return [], f"structured payload invalid: {exc}"
    if structured is not None:
        return structured, None
    legacy = _legacy_leads(text)
    return (legacy, None) if legacy else ([], "no supported lead payload found")


def _validate_recording(recording: dict, urls: set[str], checked) -> None:
    _keys(recording, "recording_id url agency officer_id camera_id recording_type duration_seconds access inspection source_urls", "recording")
    for key in ("recording_id", "agency"):
        _text(recording[key], key)
    url = canonical_url(recording["url"])
    if url not in urls:
        raise ValueError("recording URL must be catalogued as a source")
    for key in ("officer_id", "camera_id"):
        _optional_text(recording[key], key)
    if recording["recording_type"] not in RECORDING_TYPES:
        raise ValueError("invalid recording type")
    duration = recording["duration_seconds"]
    if duration is not None and (type(duration) not in {int, float} or duration <= 0):
        raise ValueError("duration_seconds must be positive or null")
    if recording["access"] not in ACCESS_STATES:
        raise ValueError("invalid recording access")
    _refs(recording["source_urls"], urls, "recording")
    inspection = recording["inspection"]
    _keys(inspection, "method checked_at event_match coverage observations", "recording inspection")
    if inspection["method"] not in INSPECTION_METHODS or inspection["event_match"] not in EVENT_MATCHES:
        raise ValueError("invalid inspection method or event match")
    if inspection["coverage"] not in {"FULL", "EXCERPT", "UNKNOWN"}:
        raise ValueError("invalid recording coverage")
    if _timestamp(inspection["checked_at"]) > checked:
        raise ValueError("recording inspection cannot follow review")
    _text(inspection["observations"], "inspection observations")
    if (recording["recording_type"] in {"BODYCAM", "DASHCAM"}
            and not (recording["officer_id"] or recording["camera_id"])
            and not re.search(r"\b(?:unknown|obscured|not visible|not legible)\b",
                              inspection["observations"], re.I)):
        raise ValueError("unknown police-camera identity must be explicit in observations")
    if inspection["method"] == "metadata_only" and inspection["coverage"] != "UNKNOWN":
        raise ValueError("metadata alone cannot establish recording coverage")
    if inspection["method"] == "sampled_frames" and inspection["coverage"] != "EXCERPT":
        raise ValueError("sampled frames establish only an excerpt")


def validate_review(review: dict) -> None:
    _keys(review, "schema_version review_id checked_at lead_ref case_link title identity sources searches recordings inventory local_assets sync missing_information", "monitor review")
    if review["schema_version"] != SCHEMA_VERSION:
        raise ValueError("unsupported monitor review schema")
    try:
        if str(UUID(review["review_id"])) != review["review_id"]:
            raise ValueError
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("review_id must be a canonical UUID") from exc
    checked = _timestamp(review["checked_at"])
    _text(review["title"], "title")
    urls = _source_urls(review["sources"])

    lead_ref = review["lead_ref"]
    if lead_ref is not None:
        _keys(lead_ref, "lead_id lead_sha256", "lead reference")
        for key in ("lead_id", "lead_sha256"):
            if not isinstance(lead_ref[key], str) or not re.fullmatch(r"[0-9a-f]{64}", lead_ref[key]):
                raise ValueError(f"invalid {key}")

    case_link = review["case_link"]
    if case_link is not None:
        _keys(case_link, "case_id match_basis notes", "canonical case link")
        try:
            if str(UUID(case_link["case_id"])) != case_link["case_id"]:
                raise ValueError
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("invalid linked case_id") from exc
        _text(case_link["notes"], "case link notes")
        if not isinstance(case_link["match_basis"], list) or not case_link["match_basis"]:
            raise ValueError("case link requires a non-name identity basis")
        for basis in case_link["match_basis"]:
            _keys(basis, "field value source_urls", "case link basis")
            if basis["field"] not in LINK_BASES:
                raise ValueError("names alone cannot link a monitor review to Scout")
            _text(basis["value"], "case link value")
            _refs(basis["source_urls"], urls, "case link")

    identity = review["identity"]
    _keys(identity, "incident_key incident_number date approximate_time location description agencies source_urls", "incident identity")
    for key in ("incident_key", "description"):
        _text(identity[key], key)
    for key in ("incident_number", "approximate_time", "location"):
        _optional_text(identity[key], key)
    if identity["date"] is not None and date.fromisoformat(identity["date"]).isoformat() != identity["date"]:
        raise ValueError("incident date must use YYYY-MM-DD")
    if not isinstance(identity["agencies"], list) or not identity["agencies"]:
        raise ValueError("incident requires at least one agency")
    for agency in identity["agencies"]:
        _text(agency, "agency")
    identity_agencies = {identity_text(agency) for agency in identity["agencies"]}
    if not identity["incident_number"] and not (identity["date"] and identity["location"]):
        raise ValueError("incident identity requires a number or date plus location")
    _refs(identity["source_urls"], urls, "incident identity")

    if not isinstance(review["searches"], list) or not review["searches"]:
        raise ValueError("review requires a bounded search log")
    for search in review["searches"]:
        _keys(search, "query outcome source_urls", "monitor search")
        _text(search["query"], "query")
        _text(search["outcome"], "outcome")
        _refs(search["source_urls"], urls, "search", required=False)

    if not isinstance(review["recordings"], list):
        raise ValueError("recordings must be a list")
    recording_ids = set()
    recordings_by_id = {}
    recording_urls = set()
    for recording in review["recordings"]:
        _validate_recording(recording, urls, checked)
        if recording["recording_id"] in recording_ids:
            raise ValueError("duplicate recording_id")
        recording_ids.add(recording["recording_id"])
        recordings_by_id[recording["recording_id"]] = recording
        if identity_text(recording["agency"]) not in identity_agencies:
            raise ValueError("recording agency must belong to the incident")
        media_id = media_identity(recording["url"])
        if media_id in recording_urls:
            raise ValueError("duplicate recording media identity")
        recording_urls.add(media_id)

    _validate_inventory(review["inventory"], urls, recordings_by_id, identity_agencies)
    local_ids = _validate_local_assets(review["local_assets"], recording_ids, checked)
    _validate_sync(review["sync"], recording_ids, local_ids, checked)
    if not isinstance(review["missing_information"], list) or not review["missing_information"]:
        raise ValueError("review must state remaining limitations")
    for item in review["missing_information"]:
        _text(item, "missing information")


def _validate_inventory(inventory: dict, urls: set[str], recordings: dict,
                        identity_agencies: set[str]) -> None:
    _keys(inventory, "basis source_urls expected_cameras known_missing notes", "camera inventory")
    if inventory["basis"] not in INVENTORY_BASES:
        raise ValueError("invalid inventory basis")
    _text(inventory["notes"], "inventory notes")
    _refs(inventory["source_urls"], urls, "camera inventory",
          required=inventory["basis"] != "UNKNOWN")
    if not isinstance(inventory["expected_cameras"], list) or not isinstance(inventory["known_missing"], list):
        raise ValueError("camera inventory lists are required")
    camera_keys = set()
    for camera in inventory["expected_cameras"]:
        _keys(camera, "camera_key agency officer_id camera_id recording_type publicly_obtainable recording_ids", "expected camera")
        for key in ("camera_key", "agency"):
            _text(camera[key], key)
        if identity_text(camera["agency"]) not in identity_agencies:
            raise ValueError("expected camera agency must belong to the incident")
        if camera["camera_key"] in camera_keys:
            raise ValueError("duplicate expected camera key")
        camera_keys.add(camera["camera_key"])
        for key in ("officer_id", "camera_id"):
            _optional_text(camera[key], key)
        if camera["recording_type"] not in RECORDING_TYPES or camera["publicly_obtainable"] not in PUBLIC_STATES:
            raise ValueError("invalid expected camera classification")
        if camera["recording_type"] in {"BODYCAM", "DASHCAM"} and not (
                camera["officer_id"] or camera["camera_id"]):
            raise ValueError("expected police camera requires an officer or camera identifier")
        if not isinstance(camera["recording_ids"], list) or any(
                value not in recordings for value in camera["recording_ids"]):
            raise ValueError("expected camera references an unknown recording")
        for recording_id in camera["recording_ids"]:
            recording = recordings[recording_id]
            expected = (identity_text(camera["agency"]), identity_text(camera["officer_id"]),
                        identity_text(camera["camera_id"]), camera["recording_type"])
            actual = (identity_text(recording["agency"]), identity_text(recording["officer_id"]),
                      identity_text(recording["camera_id"]), recording["recording_type"])
            if expected != actual:
                raise ValueError("expected camera fields must match referenced recordings")
    for missing in inventory["known_missing"]:
        _keys(missing, "camera_key reason publicly_obtainable source_urls", "known missing camera")
        _text(missing["camera_key"], "missing camera key")
        _text(missing["reason"], "missing camera reason")
        if missing["publicly_obtainable"] not in PUBLIC_STATES:
            raise ValueError("invalid missing-camera availability")
        _refs(missing["source_urls"], urls, "known missing camera")
    if inventory["basis"] == "OFFICIAL_COMPLETE" and not inventory["expected_cameras"]:
        raise ValueError("official complete inventory cannot be empty")


def _validate_local_assets(local_assets: list[dict], recording_ids: set[str], checked) -> set[str]:
    if not isinstance(local_assets, list):
        raise ValueError("local_assets must be a list")
    local_ids = set()
    for asset in local_assets:
        _keys(asset, "recording_id path sha256 bytes duration_seconds probe_checked_at probe_evidence_path", "local asset")
        recording_id = asset["recording_id"]
        if recording_id not in recording_ids or recording_id in local_ids:
            raise ValueError("local asset must reference one unique recording")
        local_ids.add(recording_id)
        path = Path(asset["path"])
        evidence_path = Path(asset["probe_evidence_path"])
        if not path.is_absolute() or not path.is_file():
            raise ValueError("local asset path must be an existing absolute file")
        if type(asset["bytes"]) is not int or asset["bytes"] <= 0 or path.stat().st_size != asset["bytes"]:
            raise ValueError("local asset byte count must match the file")
        if not isinstance(asset["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]):
            raise ValueError("local asset requires a SHA-256 digest")
        if file_digest(path) != asset["sha256"]:
            raise ValueError("local asset SHA-256 does not match the file")
        if type(asset["duration_seconds"]) not in {int, float} or asset["duration_seconds"] <= 0:
            raise ValueError("local asset duration must be positive")
        if _timestamp(asset["probe_checked_at"]) > checked:
            raise ValueError("local probe cannot follow review")
        if not evidence_path.is_absolute() or not evidence_path.is_file():
            raise ValueError("probe evidence path must be an existing absolute file")
    return local_ids


def _validate_sync(sync: dict, recording_ids: set[str], local_ids: set[str], checked) -> None:
    _keys(sync, "status method checked_at recording_ids evidence_path notes", "sync evidence")
    if sync["status"] not in {"VERIFIED", "FAILED", "NOT_CHECKED"}:
        raise ValueError("invalid sync status")
    _text(sync["notes"], "sync notes")
    if not isinstance(sync["recording_ids"], list) or any(
            value not in recording_ids for value in sync["recording_ids"]):
        raise ValueError("sync references an unknown recording")
    if sync["status"] == "VERIFIED":
        _text(sync["method"], "sync method")
        if _timestamp(sync["checked_at"]) > checked:
            raise ValueError("sync check cannot follow review")
        evidence = Path(sync["evidence_path"])
        if not evidence.is_absolute() or not evidence.is_file():
            raise ValueError("verified sync requires an existing evidence file")
        if len(set(sync["recording_ids"])) < 2 or not set(sync["recording_ids"]).issubset(local_ids):
            raise ValueError("verified sync requires at least two local recordings")
    elif any(sync[key] is not None for key in ("method", "checked_at", "evidence_path")) or sync["recording_ids"]:
        raise ValueError("unchecked or failed sync cannot carry verified evidence")


def _matched_recordings(review: dict) -> list[dict]:
    return [recording for recording in review["recordings"]
            if recording["access"] in {"PUBLIC_DIRECT", "PUBLIC_PAGE", "ACCESS_BLOCKED"}
            and recording["inspection"]["event_match"] == "MATCHED"]


def _inventory_camera_keys(review: dict, recordings: list[dict]) -> set[str]:
    eligible = {recording["recording_id"] for recording in recordings}
    return {camera["camera_key"] for camera in review["inventory"]["expected_cameras"]
            if camera["recording_type"] in {"BODYCAM", "DASHCAM"}
            and eligible.intersection(camera["recording_ids"])}


def production_status(review: dict | None) -> str:
    """Derive acquisition state. Never infer edit readiness from remote URLs."""
    if review is None:
        return "UNREVIEWED"
    matched = _matched_recordings(review)
    if not matched:
        if any(r["inspection"]["event_match"] == "WRONG_EVENT" for r in review["recordings"]):
            return "WRONG_EVENT"
        if review["recordings"]:
            return "METADATA_ONLY"
        return "SEARCHED_NOT_LOCATED"
    blocked_keys = _inventory_camera_keys(
        review, [recording for recording in matched if recording["access"] == "ACCESS_BLOCKED"])
    playable = [recording for recording in matched
                if recording["access"] in {"PUBLIC_DIRECT", "PUBLIC_PAGE"}
                and recording["inspection"]["method"] == "playback"]
    playable_keys = _inventory_camera_keys(review, playable)
    if not playable:
        return "ACCESS_BLOCKED_MULTI_ANGLE" if len(blocked_keys) >= 2 else "METADATA_ONLY"
    located_status = "LOCATED_MULTI_ANGLE" if len(playable_keys) >= 2 else "LOCATED_SINGLE_ANGLE"
    if not review["local_assets"]:
        return located_status

    # This bridge can validate file identity and retain probe/sync receipts, but
    # cannot establish codec usability, truthful synchronization, or edit coverage.
    # Production readiness belongs to the existing media tools and human review.
    return "INCOMPLETE"


class MonitorStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        try:
            self._initialize()
        except Exception:
            self.conn.close()
            raise

    def _initialize(self) -> None:
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            app = self.conn.execute("PRAGMA application_id").fetchone()[0]
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            objects = self.conn.execute(
                "SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            tables = {row["name"] for row in objects if row["type"] == "table"}
            if app == 0 and version == 0 and not objects:
                self.conn.execute("CREATE TABLE messages (message_id TEXT NOT NULL, sha TEXT NOT NULL, received_at TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)), parse_status TEXT NOT NULL, parse_error TEXT, PRIMARY KEY(message_id,sha))")
                self.conn.execute("CREATE TABLE leads (lead_id TEXT PRIMARY KEY, message_id TEXT NOT NULL, message_sha TEXT NOT NULL, incident_key TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, score INTEGER, sha TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, active INTEGER NOT NULL)")
                self.conn.execute("CREATE TABLE reviews (review_id TEXT NOT NULL, checked_at TEXT NOT NULL, payload TEXT NOT NULL CHECK(json_valid(payload)), PRIMARY KEY(review_id,checked_at))")
                self.conn.execute("CREATE TABLE acknowledgements (message_id TEXT NOT NULL, sha TEXT NOT NULL, acknowledged_at TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(message_id,sha))")
                self.conn.execute("CREATE INDEX idx_monitor_leads_active ON leads(active,first_seen)")
                self.conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                self.conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif app != APPLICATION_ID or version != SCHEMA_VERSION or tables != {"messages", "leads", "reviews", "acknowledgements"}:
                raise StoreError("not a supported TX BODYCAM monitor inbox; no migration performed")
            if self.conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise StoreError("TX BODYCAM monitor inbox failed SQLite quick_check")
            expected = {
                "messages": (["message_id", "sha", "received_at", "payload", "parse_status", "parse_error"], [1, 2, 0, 0, 0, 0]),
                "leads": (["lead_id", "message_id", "message_sha", "incident_key", "title", "text", "score", "sha", "first_seen", "last_seen", "active"], [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
                "reviews": (["review_id", "checked_at", "payload"], [1, 2, 0]),
                "acknowledgements": (["message_id", "sha", "acknowledged_at", "reason"], [1, 2, 0, 0]),
            }
            for table, (names, primary_keys) in expected.items():
                columns = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
                if [column["name"] for column in columns] != names or [column["pk"] for column in columns] != primary_keys:
                    raise StoreError("not a supported TX BODYCAM monitor inbox schema")
            index_columns = self.conn.execute(
                "PRAGMA index_info(idx_monitor_leads_active)"
            ).fetchall()
            if [row["name"] for row in index_columns] != ["active", "first_seen"]:
                raise StoreError("TX BODYCAM monitor inbox index schema does not match V1")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.conn.close()

    def import_snapshot(self, snapshot: dict) -> dict:
        if not isinstance(snapshot, dict) or snapshot.get("thread", {}).get("id") != SOURCE_THREAD_ID:
            raise ValueError("snapshot must come from the configured TX BODYCAM thread")
        snapshot_revision = snapshot["thread"].get("updatedAt")
        if type(snapshot_revision) not in {int, float} or snapshot_revision <= 0:
            raise ValueError("snapshot thread.updatedAt revision is missing")
        page = snapshot.get("page")
        if not isinstance(page, dict) or type(page.get("hasMore")) is not bool:
            raise ValueError("snapshot page metadata is missing")
        if page["hasMore"]:
            raise ValueError("snapshot is incomplete; read all pages before import")
        turns = snapshot.get("turns")
        if not isinstance(turns, list) or not turns:
            raise ValueError("snapshot turns are missing")
        messages = []
        for turn in turns:
            if not isinstance(turn, dict) or not isinstance(turn.get("items"), list):
                raise ValueError("snapshot turn items are missing")
            for item in turn["items"]:
                if not isinstance(item, dict) or item.get("type") != "agentMessage":
                    continue
                if item.get("truncated"):
                    raise ValueError("truncated monitor message; reread with a larger output limit")
                _text(item.get("id"), "message ID")
                _text(item.get("text"), "message text")
                messages.append(item)
        if not messages:
            raise ValueError("snapshot contains no assistant messages")

        now = utc_now()
        new_messages = new_leads = updated_leads = 0
        unparsed = []
        nonlead = []
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            stored_revision = self.conn.execute(
                "SELECT MAX(CAST(json_extract(payload,'$._snapshot_updated_at') AS REAL)) FROM messages"
            ).fetchone()[0]
            if stored_revision is not None and snapshot_revision < stored_revision:
                raise ValueError("snapshot is older than the last imported thread revision")
            for item in messages:
                message_sha = digest(item["text"])
                stored_item = {**item, "_snapshot_updated_at": snapshot_revision}
                if self.conn.execute(
                        "SELECT 1 FROM messages WHERE message_id=? AND sha=?",
                        (item["id"], message_sha)).fetchone():
                    self.conn.execute(
                        "UPDATE messages SET payload=? WHERE message_id=? AND sha=? "
                        "AND json_extract(payload,'$._snapshot_updated_at') IS NULL",
                        (json.dumps(stored_item, ensure_ascii=False), item["id"], message_sha),
                    )
                    continue
                parsed, parse_error = extract_leads(item["text"])
                status = ("PARSED" if parse_error is None else
                          "NO_LEADS" if parse_error == "no supported lead payload found" else "UNPARSED")
                self.conn.execute("INSERT INTO messages VALUES (?,?,?,?,?,?)", (
                    item["id"], message_sha, now, json.dumps(stored_item, ensure_ascii=False),
                    status, parse_error,
                ))
                new_messages += 1
                self.conn.execute("UPDATE leads SET active=0 WHERE message_id=?", (item["id"],))
                if status == "UNPARSED":
                    unparsed.append(item["id"])
                elif status == "NO_LEADS":
                    nonlead.append(item["id"])
                for index, piece in enumerate(parsed):
                    lead_id = digest([SOURCE_THREAD_ID, item["id"], index, piece["incident_key"]])
                    piece_sha = digest(piece)
                    existed = self.conn.execute("SELECT 1 FROM leads WHERE lead_id=?", (lead_id,)).fetchone()
                    new_leads += not bool(existed)
                    updated_leads += bool(existed)
                    self.conn.execute(
                        "INSERT INTO leads VALUES (?,?,?,?,?,?,?,?,?,?,1) "
                        "ON CONFLICT(lead_id) DO UPDATE SET message_sha=excluded.message_sha, incident_key=excluded.incident_key, title=excluded.title, text=excluded.text, score=excluded.score, sha=excluded.sha, last_seen=excluded.last_seen, active=1",
                        (lead_id, item["id"], message_sha, piece["incident_key"],
                         piece["title"], piece["text"], piece["score"], piece_sha, now, now),
                    )
        return {
            "status": "monitor_synced", "new_messages": new_messages,
            "new_leads": new_leads, "updated_leads": updated_leads,
            "unparsed_message_ids": unparsed,
            "nonlead_message_ids": nonlead,
            "warning": "Chat claims and scores remain untrusted. Review footage evidence before linking or production use.",
        }

    def unparsed_messages(self, *, include_acknowledged: bool = False) -> list[dict]:
        rows = self.conn.execute(
            "SELECT m.message_id,m.sha,m.received_at,m.payload,m.parse_status,m.parse_error,"
            "a.acknowledged_at,a.reason FROM messages m LEFT JOIN acknowledgements a "
            "ON a.message_id=m.message_id AND a.sha=m.sha "
            "WHERE m.parse_status IN ('NO_LEADS','UNPARSED') ORDER BY m.received_at,m.message_id"
        )
        result = [{
            "message_id": row["message_id"], "sha": row["sha"],
            "received_at": row["received_at"], "parse_status": row["parse_status"],
            "parse_error": row["parse_error"], "acknowledged_at": row["acknowledged_at"],
            "acknowledgement_reason": row["reason"],
            "message": json.loads(row["payload"]),
        } for row in rows]
        return result if include_acknowledged else [row for row in result if row["acknowledged_at"] is None]

    def acknowledge_message(self, message_id: str, reason: str) -> dict:
        _text(message_id, "message_id")
        _text(reason, "acknowledgement reason")
        row = self.conn.execute(
            "SELECT sha,parse_status FROM messages WHERE message_id=? "
            "ORDER BY received_at DESC,rowid DESC LIMIT 1", (message_id,),
        ).fetchone()
        if row is None:
            raise ValueError("monitor message not found")
        if row["parse_status"] == "PARSED":
            raise ValueError("parsed lead messages do not need acknowledgement")
        acknowledged_at = utc_now()
        with self.conn:
            self.conn.execute(
                "INSERT INTO acknowledgements VALUES (?,?,?,?) "
                "ON CONFLICT(message_id,sha) DO UPDATE SET acknowledged_at=excluded.acknowledged_at,reason=excluded.reason",
                (message_id, row["sha"], acknowledged_at, reason),
            )
        return {"message_id": message_id, "sha": row["sha"],
                "parse_status": row["parse_status"], "acknowledged_at": acknowledged_at}

    def _latest_reviews(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT r.payload FROM reviews r JOIN "
            "(SELECT review_id,MAX(checked_at) checked_at FROM reviews GROUP BY review_id) latest "
            "ON latest.review_id=r.review_id AND latest.checked_at=r.checked_at"
        )
        return [json.loads(row[0]) for row in rows]

    def list_queue(self, *, include_unparsed: bool = False) -> dict:
        attached = {}
        bundles = []
        for review in self._latest_reviews():
            ref = review["lead_ref"]
            current = True
            if ref:
                row = self.conn.execute(
                    "SELECT sha,active FROM leads WHERE lead_id=?", (ref["lead_id"],)
                ).fetchone()
                current = bool(row and row["active"] and row["sha"] == ref["lead_sha256"])
                attached[ref["lead_id"]] = current
            bundles.append({
                "review": review,
                "review_current": current,
                "production_status": production_status(review) if current else "STALE_REVIEW",
            })
        leads = []
        for row in self.conn.execute(
                "SELECT * FROM leads WHERE active=1 ORDER BY first_seen,lead_id"):
            item = dict(row)
            item["review_current"] = attached.get(item["lead_id"], False)
            item["production_status"] = "REVIEWED" if item["review_current"] else "UNREVIEWED"
            item["source_chat_url"] = f"https://chatgpt.com/c/{SOURCE_THREAD_ID}"
            item["queries"] = generate_queries(item)
            leads.append(item)
        result = {"source_thread_id": SOURCE_THREAD_ID, "bundles": bundles, "leads": leads}
        if include_unparsed:
            result["unparsed_messages"] = self.unparsed_messages()
            all_nonlead = self.unparsed_messages(include_acknowledged=True)
            result["nonlead_message_count"] = len(all_nonlead)
            result["acknowledged_nonlead_count"] = sum(
                message["acknowledged_at"] is not None for message in all_nonlead)
            result["message_revision_count"] = self.conn.execute(
                "SELECT COUNT(*) FROM messages"
            ).fetchone()[0]
        return result

    def save_reviews(self, reviews: list[dict], cases=None) -> int:
        if not isinstance(reviews, list) or not 1 <= len(reviews) <= 10:
            raise ValueError("review batch must contain 1 to 10 manifests")
        seen = set()
        for review in reviews:
            validate_review(review)
            if review["review_id"] in seen:
                raise ValueError("duplicate review_id in batch")
            seen.add(review["review_id"])
            link = review["case_link"]
            # Pending/active canonical cases are allowed. This checks identity only;
            # it does not mutate the canonical candidate or its scoring route.
            if link is not None and (cases is None or cases.get(link["case_id"]) is None):
                raise ValueError("linked canonical case must exist in Scout")
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            for review in reviews:
                identity_sha = incident_identity(review)
                for existing in self._latest_reviews():
                    existing_sha = incident_identity(existing)
                    if existing_sha == identity_sha and existing["review_id"] != review["review_id"]:
                        raise ValueError("same incident must reuse its existing review_id")
                    if existing["review_id"] == review["review_id"] and existing_sha != identity_sha:
                        raise ValueError("review_id cannot move to a different incident")
                ref = review["lead_ref"]
                if ref:
                    row = self.conn.execute(
                        "SELECT sha FROM leads WHERE lead_id=? AND active=1", (ref["lead_id"],)
                    ).fetchone()
                    if row is None or row["sha"] != ref["lead_sha256"]:
                        raise ValueError("review must reference the current monitor lead")
                prior = self.conn.execute(
                    "SELECT checked_at FROM reviews WHERE review_id=? ORDER BY checked_at DESC LIMIT 1",
                    (review["review_id"],),
                ).fetchone()
                if prior and _timestamp(prior[0]) > _timestamp(review["checked_at"]):
                    raise ValueError("cannot replace a newer review")
                checked_at = _timestamp(review["checked_at"]).astimezone(timezone.utc).isoformat()
                payload = dict(review, checked_at=checked_at)
                self.conn.execute(
                    "INSERT INTO reviews VALUES (?,?,?) "
                    "ON CONFLICT(review_id,checked_at) DO UPDATE SET payload=excluded.payload",
                    (review["review_id"], checked_at,
                     json.dumps(payload, ensure_ascii=False, allow_nan=False)),
                )
        return len(reviews)


def generate_queries(lead: dict) -> list[str]:
    subject = lead["title"].replace('"', " ")
    return [
        f'"{subject}" (bodycam OR dashcam OR "police video")',
        f'"{subject}" ("raw footage" OR "critical incident" OR evidence)',
        f'site:youtube.com "{subject}" (bodycam OR police)',
    ]


def write_board(queue: dict, out: Path) -> dict:
    priority = {name: index for index, name in enumerate((
        "INCOMPLETE", "LOCATED_MULTI_ANGLE", "ACCESS_BLOCKED_MULTI_ANGLE", "LOCATED_SINGLE_ANGLE",
        "METADATA_ONLY", "SEARCHED_NOT_LOCATED", "WRONG_EVENT", "STALE_REVIEW",
    ))}
    bundles = sorted(queue["bundles"], key=lambda item: (
        priority.get(item["production_status"], 99), item["review"]["title"].casefold(),
    ))
    counts = {name: sum(item["production_status"] == name for item in bundles)
              for name in priority}
    data = {
        "generated_at": utc_now(),
        "objective": "Prioritize source-backed incidents with enough distinct police-camera footage for one multi-angle video.",
        "source_thread_id": SOURCE_THREAD_ID,
        "counts": counts,
        "bundles": bundles,
        "unreviewed_leads": [lead for lead in queue["leads"] if not lead["review_current"]],
        "unparsed_messages": queue.get("unparsed_messages", []),
        "message_revision_count": queue.get("message_revision_count"),
        "nonlead_message_count": queue.get("nonlead_message_count"),
        "acknowledged_nonlead_count": queue.get("acknowledged_nonlead_count"),
    }
    lines = [
        "# TX BODYCAM footage bridge", "", data["objective"], "",
        "Chat scores are hints. Status comes from reviewed URLs, camera identity, event matching, inventory, and local evidence.",
        "This bridge never emits READY_TO_EDIT. Local assets remain INCOMPLETE pending media-tool and editorial verification.", "",
        f"Message revisions: {data['message_revision_count']}. Non-lead messages: {data['nonlead_message_count']} ({data['acknowledged_nonlead_count']} acknowledged). Unresolved malformed/non-lead messages: {len(data['unparsed_messages'])}.", "",
        " | ".join(f"{key}: {value}" for key, value in counts.items()), "",
    ]
    for item in bundles:
        review = item["review"]
        inventory = review["inventory"]
        matched = _matched_recordings(review)
        distinct = len(_inventory_camera_keys(review, matched))
        lines += [
            f"## {review['title']}", "", f"**{item['production_status']}**", "",
            f"Checked: {review['checked_at']}. Distinct located police-camera angles: {distinct}. Local assets: {len(review['local_assets'])}.", "",
            f"Inventory basis: **{inventory['basis']}**. {inventory['notes']}", "",
        ]
        if inventory["basis"] != "OFFICIAL_COMPLETE":
            lines += ["Complete responding-camera inventory remains unknown.", ""]
        for recording in review["recordings"]:
            label = recording["officer_id"] or recording["camera_id"] or recording["recording_id"]
            inspection = recording["inspection"]
            lines.append(
                f"- [{label} / {recording['recording_type']}]({recording['url']}): "
                f"{recording['access']}; {inspection['method']}; {inspection['event_match']}; "
                f"{inspection['coverage']}; {recording['duration_seconds']} seconds."
            )
        lines += ["", *[f"- Missing: {value}" for value in review["missing_information"]], ""]
    if data["unreviewed_leads"]:
        lines += ["## Unreviewed monitor leads", ""]
        for lead in data["unreviewed_leads"]:
            score = "unscored" if lead["score"] is None else f"chat score {lead['score']}/100"
            lines.append(f"- `{lead['lead_id']}` — {lead['title']} ({score})")
        lines.append("")
    if data["unparsed_messages"]:
        lines += ["## Unparsed messages", ""]
        for message in data["unparsed_messages"]:
            lines.append(f"- `{message['message_id']}`: {message['parse_error']}")
        lines.append("")
    out.mkdir(parents=True, exist_ok=True)
    (out / "FOOTAGE.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out / "FOOTAGE.md").write_text("\n".join(lines), encoding="utf-8")
    return data
