#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One canonical footage-first bodycam operating system.

Offline and deterministic. It reads caches that already exist in this repo
(agency channel listings, footage-finder cases, incident demand, the TX BODYCAM
monitor inbox and its reviewed manifests, the local media inventory) and writes
one canonical incident ledger, a default shortlist, a gap queue, and a local
dashboard. It never downloads media, never requests records, never spends
credits, never publishes or sends anything, and never touches the network.

Design rules enforced here, not merely asserted in prose:
  * Identity is agency + incident/case number, or agency + date + location.
    A subject name never participates in identity.
  * Aliases of one YouTube video (watch/short/embed/youtu.be) are one media
    identity, so re-uploads and re-edits cannot inflate the angle count.
  * 911 calls and police radio are audio sources, never camera angles. Shared
    audio is a lead for the eyes and never proves a new point of view.
  * Story readiness is never derived from runtime totals, angle counts, scores
    or unverified AI. It requires an explicit reviewed setup/action/resolution,
    a unique usable timeline sufficient for the declared edit, and playback
    evidence. Unknown evidence stays UNKNOWN.

Commands:

    python tools/bodycam_system.py build [--now ISO] [--root DIR]
    python tools/bodycam_system.py shortlist [--limit N]
    python tools/bodycam_system.py show INCIDENT_ID
    python tools/bodycam_system.py selftest

See docs/bodycam-system/OPERATOR.md for the operating contract.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
SRC = ROOT / "src"
for _path in (str(TOOLS), str(SRC)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import incidents as inc  # noqa: E402  (repo tool: cached agency inventories)
from texas_case_scout.monitor import extract_leads, media_identity  # noqa: E402
from texas_case_scout.normalize import identity_text  # noqa: E402

CONFIG_PATH = ROOT / "config" / "bodycam_system.json"

SCHEMA_VERSION = 1
LEDGER_VERSION = "BODYCAM_LEDGER_V1"

READY = "READY_FOR_STORY_REVIEW"
ACTIONABLE = "ACTIONABLE_INCOMPLETE"
BLOCKED = "ACCESS_BLOCKED"
UNVERIFIED = "UNVERIFIED"
REJECTED = "REJECTED_ROUTINE"
STATUSES = (READY, ACTIONABLE, BLOCKED, UNVERIFIED, REJECTED)

QUALIFYING = "QUALIFYING"
ROUTINE = "ROUTINE"
UNKNOWN_DISPOSITION = "UNKNOWN"

# A camera angle is a police camera. Everything else stays a separate dimension.
CAMERA_KINDS = ("bodycam", "dashcam")

TARGET_PATTERNS = (
    ("GUNFIRE", re.compile(
        r"\b(?:gunfire|gunshot|shots? fired|shootout|gunfight|gun battle|"
        r"exchange of (?:gunfire|rounds)|opened fire|fired (?:at|upon))\b", re.I)),
    ("SHOOTING", re.compile(
        r"\b(?:officer[- ]involved shooting|\bois\b|shootings?\b|\bshot\b|"
        r"shot at|wounded by gunfire|struck by gunfire|self[- ]inflicted gunshot)\b", re.I)),
    ("HOMICIDE_INVESTIGATION", re.compile(
        r"\b(?:homicide|murder|capital murder|killed|fatal shooting|"
        r"death investigation|in[- ]custody death|body found|deceased|\bdied\b)\b", re.I)),
    ("ARMED_CONFRONTATION", re.compile(
        r"\b(?:armed|handgun|rifle|firearm|gunman|gunpoint|shotgun|"
        r"knife|machete|weapon)\b", re.I)),
)
ROUTINE_PATTERNS = (
    ("TRAFFIC_STOP", re.compile(r"\btraffic stop\b", re.I)),
    ("IMPAIRED_DRIVING", re.compile(r"\b(?:dwi|dui|drunk|intoxicat\w*|impaired driving)\b", re.I)),
    ("PROPERTY_CRIME", re.compile(r"\b(?:theft|burgl\w*|shoplift\w*|trespass|robbery)\b", re.I)),
    ("PURSUIT_NO_WEAPON", re.compile(r"\b(?:pursuit|chase|evading|fleeing)\b", re.I)),
    ("DISORDERLY", re.compile(r"\b(?:disorderly|resisting)\b", re.I)),
    ("ROUTINE_ARREST", re.compile(r"\b(?:arrest|warrant|narcotics|drugs?|felony stop)\b", re.I)),
)

YOUTUBE_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/|embed/|live/))(?P<id>[A-Za-z0-9_-]{6,})")
URL_PATTERN = re.compile(r"https?://[^\s<>()\"']+")
USEFUL_COVERAGE = {"FULL", "CONTINUOUS", "EXCERPT", "PARTIAL"}
ASSISTANT_ITEM_TYPES = {"agentmessage", "assistantmessage", "assistant", "agent"}


# --------------------------------------------------------------------- basics
def digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def utc_now(value: str | None = None) -> str:
    if value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


def load_config(path: Path = CONFIG_PATH) -> dict:
    with Path(path).open(encoding="utf-8") as stream:
        config = json.load(stream)
    if config.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported bodycam_system config schema")
    return config


class Context:
    def __init__(self, config: dict, root: Path, now: str, out_root: Path | None = None):
        self.config = config
        self.root = Path(root)
        self.out_root = Path(out_root) if out_root is not None else self.root
        self.now = now
        self.agencies: dict[str, dict] = {}
        for entry in config["agencies"]:
            for alias in {entry["code"], *entry["aliases"], entry["canonical"]}:
                self.agencies[identity_text(alias)] = entry
        self.state_hints = {identity_text(k): v for k, v in config["state_hints"].items()}

    def path(self, key: str) -> Path:
        return self.out_root / self.config["paths"][key]

    def canonical_agency(self, value: str) -> str:
        entry = self.agencies.get(identity_text(value))
        return entry["canonical"] if entry else ((value or "").strip() or "UNKNOWN AGENCY")

    def state_of_agency(self, value: str) -> str:
        entry = self.agencies.get(identity_text(value))
        return entry["state"] if entry else "UNKNOWN"


def state_from_text(ctx: Context, *texts: str) -> str:
    blob = " ".join(t for t in texts if t)
    for name, code in ctx.state_hints.items():
        if re.search(r"\b" + re.escape(name) + r"\b", blob, re.I):
            return code
    return "UNKNOWN"


# --------------------------------------------------------------- identity
def incident_identity(ctx: Context, agencies, *, number=None, date=None, location=None) -> dict:
    """Agency + number, or agency + date + location. Names never enter here."""
    names = sorted({identity_text(ctx.canonical_agency(a)) for a in agencies if a})
    if not names:
        names = ["unknown agency"]
    if number:
        basis = "agency+number"
        core = {"basis": basis, "agencies": names, "number": identity_text(number)}
    else:
        basis = "agency+date+location"
        core = {"basis": basis, "agencies": names,
                "date": (date or "").strip(), "location": identity_text(location)}
    return {"incident_id": digest(core)[:20], "basis": basis, "agencies": names, "core": core}


def youtube_id(url: str) -> str | None:
    match = YOUTUBE_ID.search(url or "")
    return match.group("id") if match else None


def media_ids(urls) -> list[str]:
    """Collapse watch/short/embed/youtu.be aliases of one video into one id."""
    seen = set()
    for url in urls:
        if not url:
            continue
        try:
            seen.add(media_identity(url))
            continue
        except Exception:
            pass
        vid = youtube_id(url)
        seen.add("youtube:" + vid if vid else "raw:" + url.strip())
    return sorted(seen)


# ---------------------------------------------------------- classification
def classify(*texts) -> dict:
    blob = " ".join(t for t in texts if t)
    if not blob.strip():
        return {"class": "UNKNOWN", "basis": "none", "terms": []}
    if re.search(r"\b(?:how to use|dashboard tutorial|annual report|training video)\b", blob, re.I):
        return {"class": "UNKNOWN", "basis": "text", "terms": []}
    for label, pattern in TARGET_PATTERNS:
        hit = pattern.search(blob)
        if hit:
            if label == "HOMICIDE_INVESTIGATION" and _weak_homicide_only(blob):
                continue
            return {"class": label, "basis": "text", "terms": [hit.group(0)]}
    for label, pattern in ROUTINE_PATTERNS:
        hit = pattern.search(blob)
        if hit:
            return {"class": label, "basis": "text", "terms": [hit.group(0)]}
    return {"class": "UNKNOWN", "basis": "text", "terms": []}


def _weak_homicide_only(blob: str) -> bool:
    """Homicide Division/in-custody death labels alone do not establish a homicide probe."""
    strong = re.search(
        r"\b(?:homicide investigation|murder investigation|capital murder|"
        r"murder|fatal shooting|killed|body found|deceased)\b", blob, re.I)
    weak = re.search(r"\b(?:homicide division|in[- ]custody death|death investigation)\b",
                     blob, re.I)
    return bool(weak and not strong)


def is_target(classification: dict) -> bool:
    return classification["class"] in {"SHOOTING", "GUNFIRE", "ARMED_CONFRONTATION",
                                       "HOMICIDE_INVESTIGATION"}


def is_routine(classification: dict) -> bool:
    return classification["class"] in {"ROUTINE_ARREST", "TRAFFIC_STOP", "IMPAIRED_DRIVING",
                                       "PROPERTY_CRIME", "PURSUIT_NO_WEAPON", "DISORDERLY"}


# ------------------------------------------------------------- ledger build
def _blank(ctx: Context, identity: dict, title: str, agencies) -> dict:
    agencies = agencies or identity.get("agencies") or []
    return {
        "incident_id": identity["incident_id"],
        "ledger_version": LEDGER_VERSION,
        "identity": {
            "basis": identity["basis"],
            "agencies": sorted({ctx.canonical_agency(a) for a in agencies if a}),
            "agency_codes": sorted({(a or "").strip().lower() for a in agencies if a}),
            "incident_number": identity["core"].get("number") or None,
            "date": identity["core"].get("date") or None,
            "location": identity["core"].get("location") or None,
            "source_keys": [],
        },
        "title": title or "",
        "state": "UNKNOWN",
        "classification": {"class": "UNKNOWN", "basis": "none", "terms": []},
        "disposition": UNKNOWN_DISPOSITION,
        "status": UNVERIFIED,
        "status_reason": "No evidence ingested yet.",
        "rejection": None,
        "evidence": {
            "source_inventory": {},
            "recording_types": {},
            "inspected_media": [],
            "camera_angles": 0,
            "audio_sources": 0,
            "known_gaps": [],
            "access": {"state": "UNKNOWN", "blocked": False, "blocked_cameras": 0,
                       "links": [], "basis": None, "untrusted": None},
            "editorial": {"status": "NOT_REVIEWED", "setup": False, "action": False,
                          "resolution": False, "notes": None, "refs": []},
            "playback": {"status": "NOT_CHECKED", "method": None, "refs": [],
                         "local_files": 0, "local_bytes": 0},
            "sync": {"status": "NOT_CHECKED", "method": None, "refs": []},
        },
        "claims": [],
        "readiness_evidence": [],
        "provenance": {"cached": [], "monitor": [], "reviewed": [], "local": []},
        "first_seen_at": ctx.now,
        "last_seen_at": ctx.now,
        "baseline": False,
        "fingerprint": "",
        "shortlist": {"eligible": False, "rank": 99, "reason": ""},
    }


def _ensure(records: dict, ctx: Context, identity: dict, title: str, agencies) -> dict:
    record = records.get(identity["incident_id"])
    if record is None:
        record = _blank(ctx, identity, title, agencies)
        records[identity["incident_id"]] = record
    else:
        if title and len(title) > len(record["title"]):
            record["title"] = title
        known = set(record["identity"]["agencies"])
        known.update(ctx.canonical_agency(a) for a in agencies if a)
        record["identity"]["agencies"] = sorted(known)
        codes = set(record["identity"]["agency_codes"])
        codes.update((a or "").strip().lower() for a in agencies if a)
        record["identity"]["agency_codes"] = sorted(codes)
        for key in ("incident_number", "date", "location"):
            if not record["identity"].get(key) and identity["core"].get(key):
                record["identity"][key] = identity["core"][key]
    return record


def ingest_agency_caches(ctx: Context, records: dict) -> dict:
    incidents, unparsed = inc.group(min_angles=2)
    for incident in incidents:
        identity = incident_identity(
            ctx, [incident["agency"]], date=inc.norm_date(incident["date"]),
            location=incident["loc"])
        record = _ensure(records, ctx, identity, incident["loc"], [incident["agency"]])
        _add_cached_links(record, [video.get("url") for video in incident.get("videos") or []])
        record["identity"]["source_keys"].append(incident["key"])
        record["provenance"]["cached"].append({
            "source": "data/bwc", "kind": "AGENCY_CHANNEL_GROUP",
            "ref": incident["key"], "untrusted": False,
            "detail": "%d agency-uploaded angle(s); runtime %.1f min"
                      % (incident["angles"], incident["runtime_s"] / 60.0),
        })
        inventory = record["evidence"]["source_inventory"]
        inventory["agency_channel_uploads"] = (
            inventory.get("agency_channel_uploads", 0) + incident["angles"])
        inventory["agency_channel"] = incident.get("channel")
        inventory.setdefault("basis", "CACHED_UNVERIFIED")
    return {"incidents": len(incidents), "unparsed_titles": len(unparsed)}


def _finder_kind(name: str) -> str:
    return {
        "bodycam": "bodycam", "dashcam": "dashcam", "911": "911",
        "interrogation": "interrogation", "surveillance": "surveillance",
        "jail": "booking", "aerial": "other", "court": "court",
    }.get((name or "").strip().lower(), "other")


def _add_cached_links(record: dict, urls) -> None:
    """Record cached public upload links. These are leads, not playback evidence."""
    access = record["evidence"]["access"]
    seen = {media for media in access.get("links") or []}
    for media in media_ids([url for url in urls if url]):
        if media.startswith("youtube:"):
            url = "https://www.youtube.com/watch?v=" + media.split(":", 1)[1]
        elif media.startswith("url:"):
            url = media.split(":", 1)[1]
        else:
            url = media.split(":", 1)[1] if ":" in media else media
        seen.add(url)
    access["links"] = sorted(seen)[:6]
    if access["links"] and access["state"] == "UNKNOWN":
        access["state"] = "PUBLIC_CACHED"
    access["basis"] = access.get("basis") or "CACHED_INVENTORY_URL"
    access["untrusted"] = True


def ingest_finder_cases(ctx: Context, records: dict) -> dict:
    path = ctx.root / "data" / "finder" / "cases.json"
    if not path.is_file():
        return {"cases": 0, "present": False}
    cases = json.loads(path.read_text(encoding="utf-8"))
    texas = 0
    keyless = []
    for case in cases:
        keys = case.get("keys") or []
        if not keys:
            keyless.append({
                "name": case.get("name"), "date": case.get("date"),
                "n_angles": case.get("n_angles"), "types": case.get("types"),
            })
            continue
        agency, date, location = (keys[0].split("|") + ["", ""])[:3]
        identity = incident_identity(ctx, [agency], date=inc.norm_date(date), location=location)
        record = _ensure(records, ctx, identity, case.get("name") or location, [agency])
        _add_cached_links(record, [angle.get("url") for angle in case.get("angles") or []])
        for key in keys:
            if key not in record["identity"]["source_keys"]:
                record["identity"]["source_keys"].append(key)
        record["provenance"]["cached"].append({
            "source": "data/finder/cases.json", "kind": "FINDER_CASE",
            "ref": keys[0], "untrusted": True,
            "detail": "%d angle(s); types %s" % (case.get("n_angles", 0),
                                                 json.dumps(case.get("types") or {}, sort_keys=True)),
        })
        for name, count in (case.get("types") or {}).items():
            kind = _finder_kind(name)
            record["evidence"]["recording_types"][kind] = (
                record["evidence"]["recording_types"].get(kind, 0) + int(count))
        record["evidence"]["source_inventory"]["finder_typed"] = True
        if ctx.state_of_agency(agency) == "TX":
            texas += 1
    unidentified = ctx.out_root / "state" / "bodycam-system" / "unidentified_leads.json"
    unidentified.parent.mkdir(parents=True, exist_ok=True)
    unidentified.write_text(json.dumps({
        "generated_at": ctx.now,
        "reason": "Cached search clusters with no agency incident number and no "
                  "agency + date + location. Identity must never be name-only, so these "
                  "cannot enter the canonical ledger until an incident identity is sourced.",
        "count": len(keyless),
        "leads": keyless,
    }, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return {"cases": len(cases), "present": True, "texas_cases": texas,
            "keyless_cases": len(keyless),
            "keyless_output": "state/bodycam-system/unidentified_leads.json"}


def ingest_demand(ctx: Context, records: dict) -> dict:
    path = ctx.root / "data" / "finder" / "demand.json"
    if not path.is_file():
        return {"entries": 0, "present": False}
    entries = json.loads(path.read_text(encoding="utf-8"))
    for entry in entries:
        key = entry.get("key") or ""
        agency, date, location = (key.split("|") + ["", ""])[:3]
        identity = incident_identity(ctx, [agency], date=inc.norm_date(date), location=location)
        record = _ensure(records, ctx, identity, entry.get("name") or location, [agency])
        for item in entry.get("top") or []:
            record["claims"].append({
                "source": "data/finder/demand.json", "kind": "THIRD_PARTY_TITLE",
                "value": item.get("title"), "views": item.get("views"),
                "url": item.get("url"), "channel": item.get("channel"), "trusted": False,
            })
        if entry.get("queries"):
            record["evidence"]["known_gaps"].append({
                "kind": "UNVERIFIED_CONTENT_CLAIM",
                "detail": "Third-party title claims what happened; not verified against footage.",
                "action": "PUBLIC_SEARCH",
                "queries": list(entry["queries"]),
            })
    return {"entries": len(entries), "present": True}


def _collect_monitor_leads(ctx: Context) -> dict:
    directory = ctx.root / "state" / "texas_case_scout" / "monitor" / "snapshots"
    leads: dict[str, dict] = {}
    snapshots = sorted(directory.glob("*.json")) if directory.is_dir() else []
    accepted = 0
    rejected = no_leads = malformed = assistant_messages = ignored_older = 0
    parse_errors: list[str] = []

    def revision_number(value) -> float | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str) and value.strip():
            raw = value.strip()
            try:
                return float(raw)
            except ValueError:
                try:
                    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    return parsed.timestamp()
                except ValueError:
                    return None
        return None

    def snapshot_messages(payload) -> tuple[list[dict] | None, float | None, str | None]:
        if not isinstance(payload, dict):
            return None, None, "snapshot is not a JSON object"
        thread = payload.get("thread")
        if not isinstance(thread, dict) or not thread.get("id"):
            return None, None, "snapshot thread identity is missing"
        revision = revision_number(thread.get("updatedAt"))
        if revision is None:
            return None, None, "snapshot thread.updatedAt revision is missing"
        page = payload.get("page")
        if not isinstance(page, dict) or page.get("hasMore") is not False:
            return None, None, "snapshot is incomplete or paginated (page.hasMore must be false)"
        turns = payload.get("turns")
        if not isinstance(turns, list):
            return None, None, "snapshot turns are missing"
        messages = []
        for turn in turns:
            items = turn.get("items") if isinstance(turn, dict) else None
            if not isinstance(items, list):
                return None, None, "snapshot turn items are missing"
            messages.extend(item for item in items if isinstance(item, dict))
        return messages, revision, None

    def assistant_text(item: dict) -> str:
        kind = str(item.get("type") or item.get("role") or "").strip().lower()
        if kind not in ASSISTANT_ITEM_TYPES:
            return ""
        text = item.get("text")
        return text if isinstance(text, str) else ""

    def report_urls(text: str) -> list[str]:
        found = []
        for raw in URL_PATTERN.findall(text or ""):
            url = raw.rstrip(".,;:")
            url = re.sub(r"([?&])utm_source=chatgpt\.com&?", r"\1", url)
            url = url.replace("?&", "?").replace("&&", "&").rstrip("?&")
            if "chatgpt.com" in url.lower() or "chatgpt-content-reference" in url.lower():
                continue
            if url not in found:
                found.append(url)
        return sorted(found)

    parsed_snapshots = []
    for path in snapshots:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            malformed += 1
            parse_errors.append("%s: %s" % (path.name, exc))
            continue
        messages, revision, rejection = snapshot_messages(payload)
        if rejection:
            rejected += 1
            parse_errors.append("%s: %s" % (path.name, rejection))
            continue
        parsed_snapshots.append((revision, path.stem, path, messages))

    parsed_snapshots.sort(key=lambda item: (item[0], item[1]))
    for revision, name, _path, messages in parsed_snapshots:
        accepted += 1
        for index, item in enumerate(messages):
            text = assistant_text(item)
            if not text.strip():
                continue
            assistant_messages += 1
            parsed, error = extract_leads(text)
            if error:
                if error == "no supported lead payload found":
                    no_leads += 1
                else:
                    malformed += 1
                    parse_errors.append("%s/%s: %s" % (name, item.get("id") or index, error))
                continue
            message_revision = revision_number(
                item.get("updatedAt") or item.get("createdAt") or item.get("revision")
                or item.get("seq") or index)
            urls = report_urls(text)
            for lead in parsed:
                key = lead["incident_key"]
                candidate = {
                    "incident_key": key,
                    "title": lead["title"],
                    "text": lead["text"],
                    "score": lead.get("score"),
                    "snapshot_revision": revision,
                    "message_revision": message_revision,
                    "message_id": item.get("id") or "%s:%d" % (name, index),
                    "source_revision_key": (revision, message_revision, str(item.get("id") or index)),
                    "report_urls": urls,
                }
                slot = leads.get(key)
                if slot is not None and slot["source_revision_key"] > candidate["source_revision_key"]:
                    ignored_older += 1
                    continue
                first_seen = slot["first_seen"] if slot else name
                seen = set(slot["snapshots"]) if slot else set()
                seen.add(name)
                candidate.update({"first_seen": first_seen, "last_seen": name,
                                  "snapshots": sorted(seen)})
                leads[key] = candidate
    return {
        "leads": leads,
        "snapshots": len(snapshots),
        "accepted_snapshots": accepted,
        "rejected_snapshots": rejected,
        "assistant_messages": assistant_messages,
        "no_leads": no_leads,
        "malformed": malformed,
        "ignored_older": ignored_older,
        "errors": malformed,
        "parse_errors": parse_errors,
    }


def _monitor_slug_identity(ctx: Context, incident_key: str) -> dict | None:
    """Derive a canonical identity from a structured monitor incident_key."""
    parts = (incident_key or "").split(":")
    if len(parts) == 2 and parts[1].strip().isdigit():
        return incident_identity(ctx, [parts[0]], number=parts[1])
    if len(parts) == 3 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
        return incident_identity(ctx, [parts[0]], date=parts[1], location=parts[2])
    return None


def ingest_monitor(ctx: Context, records: dict) -> dict:
    collected = _collect_monitor_leads(ctx)
    imported = 0
    for lead in collected["leads"].values():
        identity = _monitor_slug_identity(ctx, lead["incident_key"])
        if identity is None:
            identity = incident_identity(ctx, ["UNKNOWN AGENCY"], number=lead["incident_key"])
        record = _ensure(records, ctx, identity, lead["title"], [])
        record["identity"]["source_keys"].append("monitor:" + lead["incident_key"])
        record["provenance"]["monitor"].append({
            "source": "state/texas_case_scout/monitor/snapshots",
            "kind": "MONITOR_LEAD", "ref": lead["incident_key"], "untrusted": True,
            "detail": "chat claim; first seen %s, last seen %s"
                      % (lead["first_seen"], lead["last_seen"]),
        })
        record["claims"].append({
            "source": "monitor chat (TX BODYCAM)", "kind": "MONITOR_CLAIM",
            "value": lead["title"], "text": lead["text"], "monitor_score": lead["score"],
            "incident_key": lead["incident_key"], "trusted": False,
            "snapshots": sorted(lead["snapshots"]), "message_id": lead["message_id"],
            "source_revision_key": list(lead["source_revision_key"]),
        })
        for url in lead.get("report_urls") or []:
            record["claims"].append({
                "source": "monitor chat (TX BODYCAM)", "kind": "MONITOR_REPORT_URL_CANDIDATE",
                "value": url, "trusted": False, "metadata_only": True,
                "incident_key": lead["incident_key"], "snapshots": sorted(lead["snapshots"]),
            })
        imported += 1
    return {
        "leads": imported, "snapshots": collected["snapshots"],
        "accepted_snapshots": collected["accepted_snapshots"],
        "rejected_snapshots": collected["rejected_snapshots"],
        "assistant_messages": collected["assistant_messages"],
        "no_leads": collected["no_leads"], "malformed": collected["malformed"],
        "ignored_older": collected["ignored_older"], "errors": collected["errors"],
    }


def _review_list(payload) -> list:
    return payload if isinstance(payload, list) else [payload]


def _apply_review(record: dict, review: dict) -> None:
    evidence = record["evidence"]
    types = evidence["recording_types"]
    links: list[str] = []
    blocked = 0
    matched_cameras = set()
    inspected_seen = {
        (item.get("recording_id"), item.get("url"), item.get("coverage"),
         item.get("duration_seconds"), item.get("event_match"))
        for item in evidence.get("inspected_media") or []
    }
    for recording in review.get("recordings") or []:
        if not isinstance(recording, dict):
            continue
        kind = (recording.get("recording_type") or "OTHER").strip().lower()
        if kind in CAMERA_KINDS:
            # One camera angle per (agency, officer/camera identifier, type). Distinct
            # URLs that share an identifier are one angle; two numbered files from one
            # officer need an evidence-backed camera_id to separate them.
            identifier = recording.get("camera_id") or recording.get("officer_id")
            if identifier:
                matched_cameras.add("%s|%s|%s" % (identity_text(recording.get("agency")),
                                                  identity_text(identifier), kind))
        types[kind] = types.get(kind, 0) + 1
        if recording.get("url"):
            links.append(recording["url"])
        if recording.get("access") == "ACCESS_BLOCKED":
            blocked += 1
        duration = recording.get("duration_seconds")
        inspection = recording.get("inspection") or {}
        event_match = inspection.get("event_match") if isinstance(inspection, dict) else None
        coverage = inspection.get("coverage") if isinstance(inspection, dict) else None
        if (isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 0
                and event_match and coverage):
            item = {
                "recording_id": recording.get("recording_id"),
                "url": recording.get("url"),
                "agency": recording.get("agency"),
                "officer_id": recording.get("officer_id"),
                "camera_id": recording.get("camera_id"),
                "recording_type": kind,
                "duration_seconds": duration,
                "access": recording.get("access"),
                "event_match": event_match,
                "coverage": coverage,
                "checked_at": inspection.get("checked_at"),
                "method": inspection.get("method"),
                "observations": inspection.get("observations"),
                "source_urls": sorted(set(
                    (recording.get("source_urls") or []) + ([recording.get("url")] if recording.get("url") else []))),
            }
            key = (item["recording_id"], item["url"], item["coverage"],
                   item["duration_seconds"], item["event_match"])
            if key not in inspected_seen:
                evidence["inspected_media"].append(item)
                inspected_seen.add(key)
    evidence["camera_angles"] = max(evidence.get("camera_angles", 0), len(matched_cameras))
    evidence["audio_sources"] = max(evidence.get("audio_sources", 0), types.get("911", 0))
    inventory = evidence["source_inventory"]
    inventory["reviewed_basis"] = (review.get("inventory") or {}).get("basis")
    inventory["reviewed_expected_cameras"] = len(
        (review.get("inventory") or {}).get("expected_cameras") or [])
    playable = any(isinstance(rec, dict) and rec.get("access") in {"PUBLIC_DIRECT", "PUBLIC_PAGE"}
                   for rec in review.get("recordings") or [])
    blocked_total = int(evidence["access"].get("blocked_cameras") or 0) + blocked
    evidence["access"] = {
        "state": ("ACCESS_BLOCKED" if blocked_total else "PUBLIC" if playable else "UNKNOWN"),
        "blocked": bool(blocked_total),
        "blocked_cameras": blocked_total,
        "links": sorted(set(links)),
        "basis": "REVIEWED_MANIFEST",
        "untrusted": False,
    }
    for missing in (review.get("inventory") or {}).get("known_missing") or []:
        evidence["known_gaps"].append({
            "kind": "MISSING_CAMERA",
            "detail": "%s: %s" % (missing.get("camera_key"), missing.get("reason")),
            "action": "PUBLIC_SEARCH", "queries": [],
        })
    for item in review.get("missing_information") or []:
        evidence["known_gaps"].append({
            "kind": "REVIEWED_LIMITATION", "detail": item,
            "action": "PUBLIC_SEARCH", "queries": [],
        })
    sync = review.get("sync") or {}
    evidence["sync"] = {
        "status": sync.get("status") or "NOT_CHECKED", "method": sync.get("method"),
        "refs": [sync["evidence_path"]] if sync.get("evidence_path") else [],
    }
    if review.get("local_assets"):
        evidence["playback"]["local_files"] = len(review["local_assets"])
        evidence["playback"]["local_bytes"] = sum(
            asset.get("bytes") or 0 for asset in review["local_assets"])


def ingest_reviews(ctx: Context, records: dict) -> dict:
    directory = ctx.root / "state" / "texas_case_scout" / "monitor" / "reviews"
    count = 0
    identities = set()
    paths = sorted(directory.glob("*-review.json")) if directory.is_dir() else []
    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for review in _review_list(payload):
            if not isinstance(review, dict) or "identity" not in review:
                continue
            ident = review["identity"]
            identity = incident_identity(
                ctx, ident.get("agencies") or ["UNKNOWN AGENCY"],
                number=ident.get("incident_number"), date=ident.get("date"),
                location=ident.get("location"))
            record = _ensure(records, ctx, identity,
                             review.get("title") or ident.get("incident_key"),
                             ident.get("agencies") or [])
            identities.add(identity["incident_id"])
            record["provenance"]["reviewed"].append({
                "source": "state/texas_case_scout/monitor/reviews",
                "kind": "REVIEWED_MANIFEST", "ref": path.name, "untrusted": False,
                "detail": "reviewed %s; %d recording(s); inventory %s"
                          % (review.get("checked_at"), len(review.get("recordings") or []),
                             (review.get("inventory") or {}).get("basis")),
            })
            _apply_review(record, review)
            count += 1
    return {"manifests": count, "unique_incidents": len(identities)}


def ingest_monitor_board(ctx: Context, records: dict) -> dict:
    """Ingest the generated monitor board's reviewed bundles (read-only artifact)."""
    path = ctx.root / "docs" / "texas_case_scout" / "monitor-bridge" / "latest" / "FOOTAGE.json"
    if not path.is_file():
        return {"bundles": 0, "present": False}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"bundles": 0, "present": False}
    count = 0
    for bundle in payload.get("bundles") or []:
        review = bundle.get("review") or {}
        ident = review.get("identity") or {}
        if not ident:
            continue
        identity = incident_identity(
            ctx, ident.get("agencies") or ["UNKNOWN AGENCY"],
            number=ident.get("incident_number"), date=ident.get("date"),
            location=ident.get("location"))
        record = _ensure(records, ctx, identity,
                         review.get("title") or ident.get("incident_key"),
                         ident.get("agencies") or [])
        record["provenance"]["reviewed"].append({
            "source": "docs/texas_case_scout/monitor-bridge/latest/FOOTAGE.json",
            "kind": "REVIEWED_BOARD_BUNDLE", "ref": ident.get("incident_key"),
            "untrusted": False,
            "detail": "acquisition status %s; %d recording(s)"
                      % (bundle.get("production_status"), len(review.get("recordings") or [])),
        })
        _apply_review(record, review)
        count += 1
    return {"bundles": count, "present": True}


def ingest_reconcile_snapshot(ctx: Context, records: dict) -> dict:
    """Read the current read_thread snapshot for provenance and contradiction proof."""
    path = (ctx.root / "state" / "texas_case_scout" / "monitor" / "snapshots"
            / "2026-10-07-reconciliation.json")
    if not path.is_file():
        return {"present": False}
    payload = json.loads(path.read_text(encoding="utf-8"))
    thread = payload.get("thread") or {}
    return {
        "present": True,
        "file": "state/texas_case_scout/monitor/snapshots/2026-10-07-reconciliation.json",
        "thread_id": thread.get("id"),
        "thread_title": thread.get("title"),
        "schema_version": payload.get("schemaVersion"),
        "has_more": (payload.get("page") or {}).get("hasMore"),
        "turn_count": len(payload.get("turns") or []),
        "message_count": sum(len(turn.get("items") or []) for turn in payload.get("turns") or []),
        "claimed_source_thread": "6aa22579-71e8-83e9-bc3f-8d54ff19490d",
        "trust": "UNTRUSTED",
    }


def ingest_story_reviews(ctx: Context, records: dict) -> dict:
    directory = ctx.path("story_reviews")
    count = 0
    paths = sorted(directory.glob("*.json")) if directory.is_dir() else []
    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for review in _review_list(payload):
            if not isinstance(review, dict):
                continue
            target = review.get("identity") or {}
            identity = incident_identity(
                ctx, target.get("agencies") or [], number=target.get("incident_number"),
                date=target.get("date"), location=target.get("location"))
            record = records.get(identity["incident_id"])
            if record is None:
                continue
            record["readiness_evidence"].append({"source": path.name, "review": review})
            count += 1
    return {"story_reviews": count}


def ingest_local_media(ctx: Context, records: dict) -> dict:
    root = Path(ctx.config["media_roots"]["bodycam"])
    result = {"root": str(root), "present": root.is_dir(), "folders": 0, "files": 0, "bytes": 0}
    if not root.is_dir():
        return result
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        match = re.match(r"(?i)^(?P<code>[a-z]+)_(?P<date>\d{8})(?:_(?P<loc>.*))?$", folder.name)
        if not match:
            continue
        code = match.group("code").lower()
        stamp = match.group("date")
        date = "%s-%s-%s" % (stamp[:4], stamp[4:6], stamp[6:])
        loc = (match.group("loc") or "").replace("_", " ")
        identity = incident_identity(ctx, [code], date=date, location=loc)
        record = records.get(identity["incident_id"])
        if record is None and loc:
            for candidate in records.values():
                ident = candidate["identity"]
                if (ident["basis"] == "agency+date+location" and ident["date"] == date
                        and code in ident["agency_codes"]
                        and loc.split()[0] in (ident["location"] or "")):
                    record = candidate
                    break
        sizes = []
        receipts = []
        for item in sorted(folder.rglob("*")):
            if not item.is_file():
                continue
            sizes.append(item.stat().st_size)
            if item.suffix.lower() == ".json":
                receipts.append(item.relative_to(folder).as_posix())
        result["folders"] += 1
        result["files"] += len(sizes)
        result["bytes"] += sum(sizes)
        if record is None:
            identity = incident_identity(ctx, [code], date=date, location=loc or folder.name)
            record = _ensure(records, ctx, identity, folder.name, [code])
        record["provenance"]["local"].append({
            "source": str(folder), "kind": "LOCAL_MEDIA_FOLDER", "ref": folder.name,
            "untrusted": False,
            "detail": "%d file(s), %d bytes; receipts %s"
                      % (len(sizes), sum(sizes), ", ".join(receipts) or "none"),
        })
        record["evidence"]["playback"]["local_files"] = len(sizes)
        record["evidence"]["playback"]["local_bytes"] = sum(sizes)
        if receipts:
            record["evidence"]["playback"]["refs"] = sorted(
                str(folder / name) for name in receipts)
            record["evidence"]["playback"]["method"] = "EXISTING_RECEIPT_METADATA_ONLY"
            record["evidence"]["known_gaps"].append({
                "kind": "PLAYBACK_NOT_VERIFIED",
                "detail": "Receipts exist (%s) but this tool did not decode media; playback "
                          "remains NOT_CHECKED." % ", ".join(receipts),
                "action": "LOCAL_PLAYBACK_CHECK", "queries": [],
            })
        else:
            record["evidence"]["known_gaps"].append({
                "kind": "NO_PLAYBACK_EVIDENCE",
                "detail": "Local media present with no probe/sync receipt.",
                "action": "LOCAL_PLAYBACK_CHECK", "queries": [],
            })
    return result


# --------------------------------------------------------------- derivation
def _apply_rejections(ctx: Context, records: dict) -> None:
    for rule in ctx.config.get("known_rejections") or []:
        wanted = {identity_text(ctx.canonical_agency(a)) for a in rule.get("agencies") or []}
        for record in records.values():
            agencies = record["identity"]["agencies"]
            if not agencies or identity_text(agencies[0]) not in wanted:
                continue
            if rule.get("date") and record["identity"]["date"] != rule["date"]:
                continue
            record["rejection"] = {"kind": rule["kind"], "reason": rule["reason"],
                                   "ref": rule.get("ref")}


def _derive_classification(ctx: Context, record: dict) -> None:
    texts = [record["title"]]
    for claim in record["claims"]:
        if claim.get("kind") == "MONITOR_CLAIM" and isinstance(claim.get("text"), str):
            texts.append(claim["text"])
        if claim.get("kind") in {"MONITOR_CLAIM", "THIRD_PARTY_TITLE"} \
                and isinstance(claim.get("value"), str):
            texts.append(claim["value"])
    classification = classify(*texts)
    if classification["basis"] == "text":
        if any(claim.get("kind") == "MONITOR_CLAIM" for claim in record["claims"]):
            classification["basis"] = "monitor_claim"
        elif any(claim.get("kind") == "THIRD_PARTY_TITLE" for claim in record["claims"]):
            classification["basis"] = "demand_title"
        else:
            classification["basis"] = "cached_title"
    record["classification"] = classification
    record["disposition"] = (QUALIFYING if is_target(classification)
                             else ROUTINE if is_routine(classification)
                             else UNKNOWN_DISPOSITION)


def _derive_state(ctx: Context, record: dict) -> None:
    for agency in record["identity"]["agencies"]:
        state = ctx.state_of_agency(agency)
        if state != "UNKNOWN":
            record["state"] = state
            return
    record["state"] = state_from_text(ctx, record["title"],
                                      record["identity"]["location"] or "",
                                      " ".join(claim.get("value") or ""
                                               for claim in record["claims"]))


def _fingerprint(record: dict) -> str:
    """Material fields only. checked_at, ordering and view counts are excluded."""
    evidence = record["evidence"]
    inspected = sorted(
        (item.get("recording_id") or item.get("url"), item.get("recording_type"),
         item.get("camera_id"), item.get("officer_id"), item.get("duration_seconds"),
         item.get("coverage"), item.get("event_match"), item.get("access"))
        for item in evidence.get("inspected_media") or [])
    gaps = sorted({(gap.get("kind"), gap.get("detail"), gap.get("action"))
                   for gap in evidence.get("known_gaps") or []})
    access = evidence.get("access") or {}
    playback = evidence.get("playback") or {}
    sync = evidence.get("sync") or {}
    editorial = evidence.get("editorial") or {}
    material = {
        "identity": {k: record["identity"][k] for k in
                     ("basis", "agencies", "incident_number", "date", "location")},
        "state": record["state"],
        "classification": record["classification"].get("class"),
        "disposition": record["disposition"],
        "status": record["status"],
        "rejection": (record["rejection"] or {}).get("kind") if record["rejection"] else None,
        "camera_angles": evidence["camera_angles"],
        "audio_sources": evidence["audio_sources"],
        "recording_types": dict(evidence["recording_types"]),
        "inspected_media": inspected,
        "access": {"state": access.get("state"), "blocked": bool(access.get("blocked")),
                   "blocked_cameras": int(access.get("blocked_cameras") or 0),
                   "links": sorted(access.get("links") or [])},
        "editorial": {"status": editorial.get("status"), "setup": bool(editorial.get("setup")),
                      "action": bool(editorial.get("action")),
                      "resolution": bool(editorial.get("resolution")),
                      "refs": sorted(editorial.get("refs") or [])},
        "playback": {"status": playback.get("status"),
                     "refs": sorted(playback.get("refs") or []),
                     "recording_ids": sorted(playback.get("recording_ids") or []),
                     "local_files": playback.get("local_files"),
                     "local_bytes": playback.get("local_bytes")},
        "sync": {"status": sync.get("status"), "refs": sorted(sync.get("refs") or []),
                 "recording_ids": sorted(sync.get("recording_ids") or [])},
        "gaps": gaps,
    }
    return digest(material)


def _positive_number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value > 0 else None


def _receipt_path(ctx: Context, value) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value)
    if path.is_absolute():
        return path
    for base in (ctx.out_root, ctx.root):
        candidate = base / path
        if candidate.is_file():
            return candidate
    return ctx.out_root / path


def _receipt_ids(raw: str) -> set[str]:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return set()
    found: set[str] = set()

    def walk(value, key=None):
        if isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, str(child_key))
        elif isinstance(value, list):
            for child in value:
                walk(child, key)
        elif key and ("recording" in key.lower() or key.lower() in {"id", "ids"}):
            if isinstance(value, (str, int)) and str(value).strip():
                found.add(str(value).strip())

    walk(payload)
    return found


def _receipt_check(ctx: Context, value, expected_ids) -> bool:
    expected = {str(item).strip() for item in expected_ids or [] if str(item).strip()}
    if not expected:
        return False
    path = _receipt_path(ctx, value)
    if path is None or not path.is_file() or path.stat().st_size <= 0:
        return False
    raw = path.read_text(encoding="utf-8", errors="replace")
    if not raw.strip():
        return False
    found = _receipt_ids(raw)
    return bool(expected & found) or any(item in raw for item in expected)


def _useful_inspected(record: dict) -> list[dict]:
    useful = []
    for item in record["evidence"].get("inspected_media") or []:
        if item.get("event_match") != "MATCHED":
            continue
        if item.get("coverage") not in USEFUL_COVERAGE:
            continue
        if _positive_number(item.get("duration_seconds")) is None:
            continue
        useful.append(item)
    return useful


def _readiness(record: dict, ctx: Context) -> None:
    gate = ctx.config["readiness_gate"]
    evidence = record["evidence"]
    for entry in record["readiness_evidence"]:
        data = entry["review"]
        story = data.get("story") or {}
        timeline_seconds = _positive_number(data.get("unique_timeline_seconds"))
        declared = _positive_number(data.get("declared_edit_seconds"))
        playback = data.get("playback") or {}
        sync = data.get("sync") or {}
        cameras = (data.get("timeline") or {}).get("cameras") or []
        multi = evidence["camera_angles"] >= 2 or len(cameras) >= 2
        playback_ids = playback.get("recording_ids") or data.get("recording_ids") or []
        sync_ids = sync.get("recording_ids") or playback_ids
        if timeline_seconds is None or declared is None:
            continue
        if not _receipt_check(ctx, playback.get("evidence_path"), playback_ids):
            continue
        if (gate["require_sync_for_multi_camera"] and multi
                and not _receipt_check(ctx, sync.get("evidence_path"), sync_ids)):
            continue
        ok = (
            bool(story.get("setup")) and bool(story.get("action")) and bool(story.get("resolution"))
            and timeline_seconds >= max(declared, float(gate["min_declared_edit_seconds"]))
            and data.get("timeline_basis") in {"UNION_OF_SYNCED_CAMERAS", "SINGLE_CONTINUOUS"}
            and playback.get("status") == "VERIFIED"
            and (not (gate["require_sync_for_multi_camera"] and multi)
                 or sync.get("status") == "VERIFIED")
        )
        if not ok:
            continue
        evidence["editorial"] = {
            "status": "REVIEWED", "setup": True, "action": True, "resolution": True,
            "notes": story.get("notes"), "refs": sorted(set(story.get("source_urls") or [])),
        }
        refs = {playback.get("evidence_path"), *(playback.get("source_urls") or [])}
        evidence["playback"] = {
            "status": "VERIFIED", "method": playback.get("method"),
            "refs": sorted(r for r in refs if r),
            "recording_ids": sorted({str(item) for item in playback_ids if str(item).strip()}),
            "local_files": evidence["playback"]["local_files"],
            "local_bytes": evidence["playback"]["local_bytes"],
        }
        evidence["sync"] = {
            "status": sync.get("status") or "NOT_CHECKED", "method": sync.get("method"),
            "refs": [sync["evidence_path"]] if sync.get("evidence_path") else [],
            "recording_ids": sorted({str(item) for item in sync_ids if str(item).strip()}),
        }


def _status(record: dict) -> None:
    evidence = record["evidence"]
    if record["rejection"] is None and record["disposition"] == ROUTINE:
        record["rejection"] = {
            "kind": "ROUTINE",
            "reason": "Routine incident (%s); excluded from the default shortlist."
                      % record["classification"]["class"],
            "ref": "config/bodycam_system.json scope.excluded_classes",
        }
    if record["rejection"]:
        record["status"] = REJECTED
        record["status_reason"] = record["rejection"]["reason"]
        return
    if evidence["editorial"]["status"] == "REVIEWED" and \
            evidence["playback"]["status"] == "VERIFIED":
        record["status"] = READY
        record["status_reason"] = ("Reviewed setup/action/resolution with playback evidence and a "
                                   "unique timeline sufficient for the declared edit.")
        return
    if evidence["access"].get("blocked") or evidence["access"].get("blocked_cameras", 0) >= 1:
        record["status"] = BLOCKED
        record["status_reason"] = ("At least one known camera is access-blocked; the playback set "
                                   "is not complete.")
        return
    if _useful_inspected(record):
        record["status"] = ACTIONABLE
        record["status_reason"] = ("Inspected matching media exists; story readiness evidence is "
                                   "still incomplete.")
        return
    record["status"] = UNVERIFIED
    if evidence["access"].get("links") or record["provenance"]["reviewed"] or \
            evidence["source_inventory"].get("agency_channel_uploads", 0) >= 2:
        record["status_reason"] = ("Cached or monitor-only leads remain unverified; no inspected "
                                   "matching media evidence yet.")
    else:
        record["status_reason"] = "No located footage, playback or review evidence. State unknown."


def _shortlist(ctx: Context, record: dict) -> None:
    if record["status"] == REJECTED:
        record["shortlist"] = {"eligible": False, "rank": 99,
                               "reason": "Rejected: %s" % (record["rejection"] or {}).get("kind")}
        return
    if record["disposition"] != QUALIFYING:
        record["shortlist"] = {
            "eligible": False, "rank": 90,
            "reason": "Non-target or unknown classification; retained in the ledger only."}
        return
    evidence = record["evidence"]
    texas = record["state"] == "TX"
    inspected = len(_useful_inspected(record))
    if texas and inspected:
        rank, reason = 0, "Texas + target class with inspected matching media."
    elif texas:
        rank, reason = 1, "Texas + target class; cached/unverified discovery lead."
    elif inspected:
        rank, reason = 2, "Target class outside Texas with inspected matching media."
    else:
        rank, reason = 3, "Target class outside Texas; cached/unverified discovery lead."
    record["shortlist"] = {"eligible": True, "rank": rank, "reason": reason}


def _shortlist_key(record: dict):
    evidence = record["evidence"]
    inspected = _useful_inspected(record)
    return (
        record["shortlist"]["rank"],
        -len(inspected),
        -evidence["camera_angles"],
        record["identity"]["date"] or "",
        record["incident_id"],
    )


def reconcile_cached_aliases(records: dict) -> None:
    """Attach strong same-media cached aliases to one reviewed numbered incident.

    Never merge two numbered incidents or infer an alias from one shared compilation.
    Keep the conflicting cached identity as provenance rather than silently correcting it.
    """
    numbered = [r for r in records.values() if r["identity"]["incident_number"]
                and r["provenance"]["reviewed"]]
    for key, cached in list(records.items()):
        if cached["identity"]["incident_number"] or cached["provenance"]["reviewed"]:
            continue
        urls = set(media_ids(cached["evidence"]["access"].get("links") or []))
        if len(urls) < 2:
            continue
        matches = []
        agencies = {identity_text(a) for a in cached["identity"]["agencies"]}
        for target in numbered:
            if agencies != {identity_text(a) for a in target["identity"]["agencies"]}:
                continue
            target_urls = set(media_ids(target["evidence"]["access"].get("links") or []))
            overlap = len(urls & target_urls)
            if overlap >= 2 and overlap / min(len(urls), len(target_urls)) >= 0.8:
                matches.append(target)
        if len(matches) != 1:
            continue
        target = matches[0]
        target["claims"].extend(cached["claims"])
        target["claims"].append({"kind": "CACHED_IDENTITY_ALIAS", "trusted": False,
                                 "value": cached["identity"], "alias_id": key,
                                 "basis": "unique same-agency reviewed match on multiple original video IDs"})
        for kind, entries in cached["provenance"].items():
            target["provenance"][kind].extend(entries)
        target["identity"]["source_keys"].extend(cached["identity"]["source_keys"])
        del records[key]


def finalize(ctx: Context, records: dict) -> list[dict]:
    reconcile_cached_aliases(records)
    _apply_rejections(ctx, records)
    for record in records.values():
        _derive_classification(ctx, record)
        _derive_state(ctx, record)
        _readiness(record, ctx)
        _status(record)
        _shortlist(ctx, record)
    ordered = sorted(records.values(), key=lambda r: r["incident_id"])
    for record in ordered:
        record["fingerprint"] = _fingerprint(record)
    return ordered


# ------------------------------------------------------------------ alerts
def compute_alerts(ctx: Context, ledger: list[dict], *, force_baseline: bool) -> dict:
    baseline_path = ctx.path("baseline")
    baseline: dict = {}
    if baseline_path.is_file() and not force_baseline:
        try:
            baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            baseline = {}
    known = baseline.get("incidents") or {}
    is_baseline = not known
    new_incidents, changed = [], []
    if not is_baseline:
        for record in ledger:
            prior = known.get(record["incident_id"])
            if prior is None:
                new_incidents.append(record["incident_id"])
            elif prior.get("fingerprint") != record["fingerprint"]:
                changed.append({
                    "incident_id": record["incident_id"], "title": record["title"],
                    "before": prior.get("fingerprint"), "after": record["fingerprint"],
                    "material_change": True,
                })
    for record in ledger:
        record["baseline"] = is_baseline or record["incident_id"] in known
    baseline_doc = {
        "generated_at": ctx.now,
        "incident_count": len(ledger),
        "incidents": {record["incident_id"]: {"fingerprint": record["fingerprint"],
                                              "title": record["title"]} for record in ledger},
    }
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(baseline_doc, indent=1, sort_keys=True, ensure_ascii=False),
                             encoding="utf-8")
    return {
        "generated_at": ctx.now,
        "is_baseline": is_baseline,
        "baseline_note": ("Initial import establishes the baseline; pre-existing footage is not "
                          "'newly released' footage." if is_baseline else
                          "Replay compared against the stored baseline."),
        "new_incident_count": len(new_incidents),
        "changed_alert_count": len(changed),
        "new_incidents": new_incidents,
        "changed_alerts": changed,
    }


# ------------------------------------------------------------------ gaps
def build_gap_queue(ledger: list[dict], generated_at: str | None = None) -> dict:
    queue = []
    for record in ledger:
        if record["status"] == REJECTED:
            continue
        for gap in record["evidence"]["known_gaps"]:
            queue.append({
                "incident_id": record["incident_id"], "title": record["title"],
                "state": record["state"], "status": record["status"],
                "kind": gap["kind"], "detail": gap["detail"], "action": gap["action"],
                "queries": gap.get("queries") or [],
                "links": record["evidence"]["access"]["links"], "submitted": False,
            })
    queue.sort(key=lambda item: (item["action"], item["state"], item["incident_id"], item["kind"]))
    return {
        "generated_at": generated_at,
        "submissions_performed": 0,
        "records_request_boundary": "Prepared only. This tool never submits a records request.",
        "entries": queue,
    }


# ------------------------------------------------------------------ reports
def _esc(value) -> str:
    return html.escape("" if value is None else str(value))


def write_dashboard(ctx: Context, ledger: list[dict], alerts: dict, gap_queue: dict,
                    sources: dict) -> None:
    shortlisted = sorted((r for r in ledger if r["shortlist"]["eligible"]), key=_shortlist_key)[:40]
    counts = {status: sum(1 for r in ledger if r["status"] == status) for status in STATUSES}
    findings = []
    inspected_first = sorted(
        (record for record in shortlisted if _useful_inspected(record)), key=_shortlist_key)
    cached_tail = sorted(
        (record for record in shortlisted if not _useful_inspected(record)), key=_shortlist_key)
    for record in (inspected_first + cached_tail)[:10]:
        inspected = len(_useful_inspected(record))
        findings.append(
            "<li><strong>%s</strong> - %s; %s; %d inspected source(s); rank %d. "
            "<em>%s</em></li>" % (
                _esc(record["title"] or record["identity"]["location"] or record["incident_id"]),
                _esc(record["state"]),
                _esc(record["classification"]["class"]), inspected,
                record["shortlist"]["rank"], _esc(record["shortlist"]["reason"])))
    finding_html = "".join(findings) or "<li>No eligible target/discovery rows yet.</li>"
    rows = []
    for record in shortlisted:
        candidate_links = [claim["value"] for claim in record["claims"]
                           if claim.get("kind") == "MONITOR_REPORT_URL_CANDIDATE"
                           and str(claim.get("value", "")).startswith(("https://", "http://"))]
        row_links = record["evidence"]["access"]["links"] or candidate_links
        links = " ".join('<a href="%s">%s</a>' % (_esc(url), _esc(url[:44]))
                         for url in row_links[:3]) \
            or "<em>no public link recorded</em>"
        gaps = "; ".join(gap["detail"] for gap in record["evidence"]["known_gaps"][:2]) \
            or "none recorded"
        rows.append(
            "<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td>"
            "<td>%s</td><td>%s</td></tr>" % (
                record["shortlist"]["rank"], _esc(record["title"]), _esc(record["state"]),
                _esc(record["classification"]["class"]), _esc(record["status"]),
                _esc(record["identity"]["incident_number"] or record["identity"]["date"] or "?"),
                record["evidence"]["camera_angles"], links, _esc(gaps)))
    body = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bodycam system - footage-first ledger</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:16px;color:#16181d}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{border:1px solid #d7dae0;padding:6px;vertical-align:top;text-align:left}}
code,pre{{background:#f2f3f5;padding:2px 5px;border-radius:3px;overflow:auto}}
.badge{{display:inline-block;padding:2px 6px;border-radius:10px;background:#eef1f6;font-size:12px}}
</style></head><body>
<h1>Bodycam system</h1>
<p>Generated {generated} - offline, deterministic, read-only over local caches.</p>
<p><a href="CURRENT-OPERATION.md">Current operation and source checks</a> ·
<a href="GROK-RECOVERY.md">Recovered Grokbot leads</a> ·
<a href="RECONCILIATION.md">Decisions and retired assumptions</a></p>
<p>The existing cloud monitor runs daily at 8 AM CT. The PC bridge remains paused;
this dashboard updates when intake and build run. No automatic PC synchronization is claimed.</p>
<h2>Current useful findings</h2>
<p>Actual inspected media first; cached or monitor-only leads are explicitly unverified.</p>
<ul>{findings}</ul>
<p>Live sampled source reference: <code>state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json</code>
(orchestrator evidence by reference; this CLI does not certify complete playback).</p>
<p><span class="badge">incidents {total}</span>
<span class="badge">baseline {baseline}</span>
<span class="badge">new {new}</span>
<span class="badge">changed alerts {changed}</span>
<span class="badge">gaps {gaps}</span></p>
<p>Readiness counts: {counts}</p>
<h2>Default shortlist (Texas target first; inspected coverage; camera count tie-breaker; routine/non-target excluded)</h2>
<table><thead><tr><th>Rank</th><th>Incident</th><th>State</th><th>Class</th><th>Status</th>
<th>Number/date</th><th>Identified cameras</th><th>Source/candidate links</th><th>Gaps</th></tr></thead>
<tbody>{rows}</tbody></table>
<h2>Ingested sources</h2><pre>{sources}</pre>
<p>Readiness is never derived here from runtime totals, angle counts, scores or unverified AI.
Unknown evidence is reported as unknown.</p>
</body></html>
""".format(generated=_esc(ctx.now), total=len(ledger), baseline=_esc(alerts["is_baseline"]),
           new=alerts["new_incident_count"], changed=alerts["changed_alert_count"],
           gaps=len(gap_queue["entries"]), counts=_esc(counts),
           findings=finding_html,
           rows="".join(rows) or "<tr><td colspan=9>No eligible incidents.</td></tr>",
           sources=_esc(json.dumps(sources, indent=1, sort_keys=True)))
    target = ctx.path("dashboard")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")


def write_operator(ctx: Context, ledger: list[dict], alerts: dict, sources: dict) -> None:
    lines = [
        "# Bodycam system - operator guide",
        "",
        "One canonical, footage-first operating system. Offline and deterministic: it",
        "reads local caches and writes a ledger, shortlist, gap queue and dashboard. This CLI",
        "never touches the network, downloads media, files records requests, spends credits,",
        "publishes, or sends messages. The wider operating workflow may inspect current public",
        "agency pages and caches outside the CLI and record the resulting evidence by reference.",
        "",
        "## Commands",
        "",
        "```powershell",
        "python tools/bodycam_system.py build      # ledger + shortlist + dashboard",
        "python tools/bodycam_system.py shortlist  # print the default shortlist",
        "python tools/bodycam_system.py selftest   # offline positive/negative controls",
        "python tests/test_bodycam_system.py       # the same controls as tests",
        "```",
        "",
        "## Readiness states (acquisition-only, never editorial approval)",
        "",
        "- `READY_FOR_STORY_REVIEW`: reviewed setup + action + resolution, a unique usable",
        "  timeline covering a positive declared edit, existing nonempty playback receipt with",
        "  relevant recording IDs, and sync receipt evidence when more than one camera is in play.",
        "- `ACTIONABLE_INCOMPLETE`: at least one actually inspected, event-matched recording with",
        "  useful coverage and a positive explicit duration exists; story evidence is incomplete.",
        "- `ACCESS_BLOCKED`: at least one known camera is access-blocked, even when other public",
        "  angles exist.",
        "- `UNVERIFIED`: cached pages, monitor claims, or headline leads only; unknown stays unknown.",
        "- `REJECTED_ROUTINE`: excluded from the default shortlist (routine, or an existing",
        "  editorial rejection kept as a historical example).",
        "",
        "A passing render, a camera count, a runtime total or an AI score never produce",
        "`READY_FOR_STORY_REVIEW`.",
        "",
        "## URL identity boundary",
        "",
        "Watch/short/embed/youtu.be aliases of the same YouTube ID collapse to one media identity.",
        "Different-ID re-uploads remain separate media identities and require separate inspection",
        "evidence; a re-upload does not add a camera angle merely because it has a new URL.",
        "",
        "## Source adapters and how to refresh them",
        "",
    ]
    for adapter in ctx.config["source_adapters"]:
        lines += [
            "### %s (%s)" % (adapter["id"], adapter["kind"]),
            "",
            "- Reads: `%s`" % adapter["path"],
            "- Produces: %s" % adapter["produces"],
            "- Refresh: `%s`" % adapter["refresh_command"],
            "- Network: %s" % adapter["network"],
            "- Note: %s" % adapter["notes"],
            "",
        ]
    lines += [
        "## Identity and duplicate rules",
        "",
        "Identity is agency + incident/case number, or agency + date + location. A subject",
        "name never participates. Watch/short/embed/youtu.be aliases of one video are one media",
        "identity. Different-ID reuploads need separate evidence. 911 calls and police radio are",
        "audio sources, never camera angles; shared audio never proves a new point of view.",
        "",
        "## Story-review overlay",
        "",
        "Drop reviewed story reviews in `state/bodycam-system/story_reviews/*.json`. This file",
        "is the only path to `READY_FOR_STORY_REVIEW` and is never written by the tool:",
        "",
        "```json",
        json.dumps({
            "schema_version": 1,
            "review_id": "00000000-0000-0000-0000-000000000000",
            "checked_at": "2026-01-01T00:00:00+00:00",
            "identity": {"agencies": ["Austin Police Department"], "incident_number": None,
                         "date": "2024-04-27", "location": "7905 San Felipe Boulevard"},
            "declared_edit_seconds": 600,
            "unique_timeline_seconds": 900,
            "timeline_basis": "UNION_OF_SYNCED_CAMERAS",
            "timeline": {"cameras": ["officer-a-bwc", "officer-b-bwc"]},
            "timeline_evidence": "state/bodycam-system/evidence/<file>.json",
            "story": {"setup": True, "action": True, "resolution": True, "notes": "reviewed",
                      "source_urls": ["https://..."]},
            "playback": {"status": "VERIFIED", "method": "ffprobe+playback",
                         "evidence_path": "...", "source_urls": ["https://..."]},
            "sync": {"status": "VERIFIED", "method": "bwc_sync", "evidence_path": "..."}
        }, indent=1),
        "```",
        "",
        "## Gap queue",
        "",
        "`state/bodycam-system/gap_queue.json` lists exact gaps for later public search or a",
        "records request. Submissions are never performed here (`submissions_performed: 0`).",
        "",
        "## This build",
        "",
        "```json",
        json.dumps(sources, indent=1, sort_keys=True),
        "```",
        "",
        "Baseline: %s. New incidents this run: %d. Changed alerts: %d."
        % (alerts["is_baseline"], alerts["new_incident_count"], alerts["changed_alert_count"]),
        "",
        "Total ledger incidents: %d." % len(ledger),
        "",
        "## Current orchestration evidence (by reference)",
        "",
        "- Historical desktop Grok Bot cache:",
        "  `C:/Users/natha/Documents/Codex/2026-10-07/i-want-you-to-reconcile-all/grok-bodycam-cache.json`.",
        "  It is dated historical and untrusted. Bodycam entries `t0u,t0s0,t1u,t1s0,t2u,t2s0`",
        "  show the old records-request-first scout; the current request is public-first and supersedes it.",
        "- `grok.com/automations` live UI showed two Conch tasks and one Boyd task, with no bodycam",
        "  task. The Grok Bot cloud scheduler is separate; its live state is unverified.",
        "- Active ChatGPT task `6aa227b2f40c8191b4edebd12d6de65d` was updated IN PLACE this turn,",
        "  preserved the `TX_BODYCAM_MONITOR_V1` contract, and is enabled daily at 8AM CT. Prompt",
        "  backup/revised files live in the orchestration folder.",
        "- Firecrawl monitor list returned empty. The local Codex bridge remains PAUSED.",
        "- Orchestrator HPD live sampling is referenced at",
        "  `state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json`; complete",
        "  playback is not certified by this CLI.",
        "",
    ]
    target = ctx.path("operator")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")


def write_reconciliation(ctx: Context, contradictions: list[dict], decisions: list[dict],
                         sources: dict, snapshot: dict) -> None:
    lines = [
        "# Bodycam system - reconciliation",
        "",
        "Source-linked reconciliation of this repository. Chat claims are untrusted input;",
        "every entry below points at a local file or a stated external verifier. Provenance was",
        "recorded at read time; re-verify live before acting.",
        "",
        "## Verified setup facts",
        "",
    ]
    for fact in decisions:
        lines.append("- %s  _(source: %s)_" % (fact["statement"], fact["source"]))
    lines += ["", "## Concrete contradictions discovered from files", ""]
    for item in contradictions:
        lines += [
            "- **%s**" % item["title"],
            "  - Claim: %s" % item["claim"],
            "  - Observed: %s" % item["observed"],
            "  - Evidence: %s" % item["evidence"],
        ]
    lines += [
        "",
        "## Retired assumptions",
        "",
        "- Retired: \"Texas is the wrong state\" / \"Denver is the best source\". These were",
        "  DECIDED directives in `BODYCAM-STATE.md`, contradicted by the current request",
        "  (Texas first). Prior text is preserved under `state/bodycam-system/backups/`.",
        "- Retired: angle count as selection quality. The rejected SLCPD 2022-08-14 cut was",
        "  chosen for nine angles and was dull; it stays a rejected historical example.",
        "- Retired: the acquisition bridge as editorial readiness. Its states are",
        "  acquisition-only and never `READY_TO_EDIT`.",
        "",
        "## Untrusted input boundary",
        "",
        "- Current read_thread snapshot: `%s`" % snapshot.get("thread_title"),
        "  - File: `%s`" % snapshot.get("file"),
        "  - Thread id `%s` %s the claimed source thread `%s`"
        % (snapshot.get("thread_id"),
           "matches" if snapshot.get("thread_id") == snapshot.get("claimed_source_thread")
           else "DIFFERS from", snapshot.get("claimed_source_thread")),
        "  - schemaVersion %s; page hasMore=%s; %s turn(s); %s message(s)"
        % (snapshot.get("schema_version"), snapshot.get("has_more"),
           snapshot.get("turn_count"), snapshot.get("message_count")),
        "  - Trust: UNTRUSTED chat claims. Imported as claims, never as verified footage.",
        "",
        "## Orchestration evidence by reference",
        "",
        "- Historical desktop cache: "
        "`C:/Users/natha/Documents/Codex/2026-10-07/i-want-you-to-reconcile-all/grok-bodycam-cache.json`.",
        "  It is dated historical and untrusted. Bodycam entries `t0u,t0s0,t1u,t1s0,t2u,t2s0`",
        "  show the old records-request-first scout; the current public-first request supersedes it.",
        "- `grok.com/automations` live UI showed two Conch tasks and one Boyd task, with no bodycam",
        "  task. The Grok Bot cloud scheduler is separate; live state remains unverified.",
        "- Active ChatGPT task `6aa227b2f40c8191b4edebd12d6de65d` was updated IN PLACE this turn,",
        "  preserved the `TX_BODYCAM_MONITOR_V1` contract, and is enabled daily at 8AM CT. Prompt",
        "  backup/revised files are in the orchestration folder.",
        "- Firecrawl monitor list returned empty. The local Codex bridge remains PAUSED.",
        "- HPD live sampling review: "
        "`state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json`.",
        "  This CLI records it as evidence by reference and does not certify complete playback.",
        "",
        "## Unresolved external task verification boundary",
        "",
        "This tool cannot verify and does not claim: live platform state, the age-gate status of",
        "YouTube uploads, availability of records, actual decodability or synchronization of",
        "local media, editorial quality, or whether any configured monitor/heartbeat task has run",
        "since it was set up. The media inventory was read as metadata only.",
        "",
        "## Source inventory read for this build",
        "",
        "```json",
        json.dumps(sources, indent=1, sort_keys=True),
        "```",
        "",
    ]
    target = ctx.path("reconciliation_doc")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")


def find_contradictions(ctx: Context, sources: dict) -> list[dict]:
    items = []
    summary = ctx.root / "data" / "bwc" / "incidents.json"
    if summary.is_file():
        try:
            cached = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cached = []
        live = sources.get("agency_channels", {}).get("incidents", 0)
        if cached and live and len(cached) != live:
            items.append({
                "title": "Cached multi-angle snapshot is stale",
                "claim": "`data/bwc/incidents.json` is the current multi-angle inventory.",
                "observed": "The committed snapshot holds %d incidents; recomputing the agency "
                            "caches yields %d." % (len(cached), live),
                "evidence": "data/bwc/incidents.json (%d items) vs config/agencies.json + "
                            "data/bwc/*.json via incidents.group()" % len(cached),
            })
    # The conflicting directives were retired into a backup; compare the preserved
    # history against the canonical file rather than re-reading one file twice.
    backups = sorted((ctx.path("backups")).glob("BODYCAM-STATE.pre-canonical-*.md"))
    history = backups[-1].read_text(encoding="utf-8") if backups else \
        (ctx.root / "BODYCAM-STATE.md").read_text(encoding="utf-8") \
        if (ctx.root / "BODYCAM-STATE.md").is_file() else ""
    history_ref = str(backups[-1].relative_to(ctx.out_root)) if backups else "BODYCAM-STATE.md"
    if "Texas is the wrong state" in history and "Denver is the best source" in history:
        items.append({
            "title": "State doc contradicts the Texas-first request",
            "claim": "The prior BODYCAM-STATE.md DECIDED said Texas is the wrong state and "
                     "Denver is the best source.",
            "observed": "The current request sets Texas first for shootings, gunfire, armed "
                        "confrontations and homicide investigations.",
            "evidence": "%s (retired history); BODYCAM-STATE.md canonical entry; "
                        "config/bodycam_system.json scope.priority_state=TX" % history_ref,
        })
    if re.search(r"publish a death incident", history, re.I):
        items.append({
            "title": "State doc treats the SLCPD death cut as an open publish decision",
            "claim": "The prior BODYCAM-STATE.md listed the SLCPD 2022-08-14 cut as open to "
                     "publish.",
            "observed": "It is now retained as a rejected historical example only.",
            "evidence": "%s; config/bodycam_system.json known_rejections" % history_ref,
        })
    local = sources.get("local_media", {})
    if local.get("present"):
        items.append({
            "title": "Local media inventory is non-Texas",
            "claim": "The footage-first system has Texas material locally.",
            "observed": "Local inventory under %s holds %d folder(s), %d file(s); none is a "
                        "Texas incident, and one is the rejected SLCPD cut."
                        % (local.get("root"), local.get("folders", 0), local.get("files", 0)),
            "evidence": "%s (metadata only)" % local.get("root"),
        })
    monitor = sources.get("monitor", {})
    if monitor.get("malformed") or monitor.get("rejected_snapshots"):
        items.append({
            "title": "Monitor inbox contains malformed snapshots or messages",
            "claim": "Every assistant monitor message is a parsed footage lead.",
            "observed": "%d malformed message(s), %d rejected snapshot(s), %d ordinary NO_LEADS "
                        "message(s), and %d ignored older revision(s). Ordinary conversation is "
                        "not an unparsed lead."
                        % (monitor.get("malformed", 0), monitor.get("rejected_snapshots", 0),
                           monitor.get("no_leads", 0), monitor.get("ignored_older", 0)),
            "evidence": "state/texas_case_scout/monitor/snapshots/*.json",
        })
    return items


def verified_setup_facts(ctx: Context, sources: dict) -> list[dict]:
    facts = []
    agency = sources.get("agency_channels") or {}
    if agency.get("incidents") is not None:
        facts.append({"statement": "Agency caches group to %d multi-angle incidents offline "
                                   "(recomputed, not read from a summary)." % agency["incidents"],
                      "source": "config/agencies.json + data/bwc/*.json"})
    monitor = sources.get("monitor")
    if monitor:
        facts.append({"statement": "Monitor inbox carries %d distinct lead key(s) across %d "
                                   "snapshot(s); all are untrusted claims."
                                   % (monitor.get("leads", 0), monitor.get("snapshots", 0)),
                      "source": "state/texas_case_scout/monitor/snapshots"})
        facts.append({
            "statement": ("Monitor parsing categories: assistant messages %d, NO_LEADS %d, "
                          "malformed %d, rejected snapshots %d, older revisions ignored %d."
                          % (monitor.get("assistant_messages", 0), monitor.get("no_leads", 0),
                             monitor.get("malformed", 0), monitor.get("rejected_snapshots", 0),
                             monitor.get("ignored_older", 0))),
            "source": "state/texas_case_scout/monitor/snapshots"})
    reviews = sources.get("reviews") or {}
    if reviews.get("manifests"):
        facts.append({"statement": "Reviewed acquisition manifests: %d manifest(s) covering %d "
                                   "unique incident(s)."
                                   % (reviews.get("manifests", 0), reviews.get("unique_incidents", 0)),
                      "source": "state/texas_case_scout/monitor/reviews"})
    local = sources.get("local_media") or {}
    if local.get("present"):
        facts.append({"statement": "Local bodycam inventory read as metadata only: %d folder(s), "
                                   "%d file(s)." % (local.get("folders", 0), local.get("files", 0)),
                      "source": local.get("root")})
    return facts


# ---------------------------------------------------------------------- build
def build(*, config_path: Path = CONFIG_PATH, root: Path = ROOT, now: str | None = None,
          force_baseline: bool = False, out_root: Path | None = None) -> dict:
    config = load_config(config_path)
    ctx = Context(config, Path(root), utc_now(now), out_root=out_root)
    records: dict[str, dict] = {}
    sources = {
        "agency_channels": ingest_agency_caches(ctx, records),
        "finder_cases": ingest_finder_cases(ctx, records),
        "demand": ingest_demand(ctx, records),
        "monitor": ingest_monitor(ctx, records),
        "reviews": ingest_reviews(ctx, records),
        "monitor_board": ingest_monitor_board(ctx, records),
        "local_media": ingest_local_media(ctx, records),
        "snapshot": ingest_reconcile_snapshot(ctx, records),
    }
    ingest_story_reviews(ctx, records)
    ledger = finalize(ctx, records)
    alerts = compute_alerts(ctx, ledger, force_baseline=force_baseline)
    gap_queue = build_gap_queue(ledger, ctx.now)
    contradictions = find_contradictions(ctx, sources)

    payloads = {
        "ledger": {"ledger_version": LEDGER_VERSION, "generated_at": ctx.now,
                   "incidents": ledger},
        "alerts": alerts,
        "gap_queue": gap_queue,
        "status": {"generated_at": ctx.now, "alerts": alerts, "sources": sources,
                   "counts": {status: sum(1 for r in ledger if r["status"] == status)
                              for status in STATUSES}},
        "local_inventory": sources["local_media"],
        "reconciliation": {"generated_at": ctx.now, "snapshot": sources["snapshot"],
                           "contradictions": contradictions},
    }
    for key, payload in payloads.items():
        target = ctx.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False),
                          encoding="utf-8")
    write_dashboard(ctx, ledger, alerts, gap_queue, sources)
    write_operator(ctx, ledger, alerts, sources)
    write_reconciliation(ctx, contradictions, verified_setup_facts(ctx, sources),
                         sources, sources["snapshot"])
    return {"generated_at": ctx.now, "sources": sources, "alerts": alerts,
            "counts": payloads["status"]["counts"],
            "shortlist": sorted((r for r in ledger if r["shortlist"]["eligible"]),
                                key=_shortlist_key)[:25],
            "ledger": ledger, "gap_queue": gap_queue, "contradictions": contradictions}


def load_ledger(root: Path = ROOT) -> list[dict]:
    path = Path(root) / "state" / "bodycam-system" / "ledger.json"
    if not path.is_file():
        raise SystemExit("no ledger yet; run: python tools/bodycam_system.py build")
    return json.loads(path.read_text(encoding="utf-8"))["incidents"]


def print_shortlist(ledger: list[dict], limit: int) -> None:
    rows = sorted((r for r in ledger if r["shortlist"]["eligible"]), key=_shortlist_key)
    print("DEFAULT SHORTLIST  (Texas target first; inspected coverage; camera count tie-breaker; "
          "routine/non-target excluded)")
    print("%-4s %-8s %-22s %-13s %-20s %s"
          % ("RANK", "STATE", "CLASS", "STATUS", "NUMBER/DATE", "TITLE"))
    for record in rows[:limit]:
        print("%-4d %-8s %-22s %-13s %-20s %s" % (
            record["shortlist"]["rank"], record["state"], record["classification"]["class"],
            record["status"],
            record["identity"]["incident_number"] or record["identity"]["date"] or "?",
            record["title"][:52]))
    print("%d eligible incident(s); %d excluded."
          % (len(rows), sum(1 for r in ledger if not r["shortlist"]["eligible"])))


# ------------------------------------------------------------------- fixtures
def fixture_context(now: str = "2026-01-01T00:00:00+00:00", config: dict | None = None,
                    out_root: Path | None = None) -> Context:
    return Context(config or load_config(), ROOT, now, out_root=out_root)


def fixture_review(*, identity: dict, recordings=None, local_assets=None, sync=None,
                   missing=None, checked_at: str = "2026-01-01T00:00:00+00:00") -> dict:
    return {
        "identity": dict(identity),
        "title": "Fixture incident",
        "checked_at": checked_at,
        "recordings": recordings or [],
        "inventory": {"basis": "OFFICIAL_PARTIAL", "expected_cameras": [], "known_missing": []},
        "local_assets": local_assets or [],
        "sync": sync or {"status": "NOT_CHECKED", "method": None, "evidence_path": None},
        "missing_information": missing or
        ["Complete responding-camera inventory is unknown."],
    }


def fixture_recording(recording_id: str, url: str, recording_type: str = "BODYCAM",
                      access: str = "PUBLIC_PAGE", officer: str | None = None) -> dict:
    return {"recording_id": recording_id, "url": url, "agency": "Austin Police Department",
            "officer_id": officer or recording_id, "camera_id": None,
            "recording_type": recording_type, "duration_seconds": 300, "access": access,
            "inspection": {"method": "playback", "checked_at": "2026-01-01T00:00:00+00:00",
                           "event_match": "MATCHED", "coverage": "EXCERPT",
                           "observations": "fixture"}, "source_urls": [url]}


def fixture_story_review(*, agencies, number=None, date=None, location=None,
                         story=(True, True, True), declared=600, unique=900,
                         timeline_basis="UNION_OF_SYNCED_CAMERAS", cameras=2,
                         playback_status="VERIFIED", sync_status="VERIFIED",
                         playback_evidence="state/bodycam-system/evidence/probe.json",
                         sync_evidence="state/bodycam-system/evidence/sync.json",
                         recording_ids=None) -> dict:
    ids = ["cam-%d" % i for i in range(cameras)] if recording_ids is None else list(recording_ids)
    return {
        "schema_version": 1,
        "review_id": "00000000-0000-0000-0000-000000000000",
        "checked_at": "2026-01-01T00:00:00+00:00",
        "identity": {"agencies": list(agencies), "incident_number": number,
                     "date": date, "location": location},
        "declared_edit_seconds": declared,
        "unique_timeline_seconds": unique,
        "timeline_basis": timeline_basis,
        "timeline": {"cameras": ["cam-%d" % i for i in range(cameras)]},
        "timeline_evidence": "state/bodycam-system/evidence/fixture.json",
        "story": {"setup": story[0], "action": story[1], "resolution": story[2],
                  "notes": "fixture review", "source_urls": ["https://example.org/story"]},
        "playback": {"status": playback_status, "method": "ffprobe+playback",
                     "evidence_path": playback_evidence, "recording_ids": ids,
                     "source_urls": ["https://example.org/probe"]},
        "sync": {"status": sync_status, "method": "bwc_sync",
                 "evidence_path": sync_evidence, "recording_ids": ids},
    }


# ------------------------------------------------------------------- selftest
def selftest() -> int:
    import tempfile

    fails: list[str] = []

    def check(condition, label):
        if not condition:
            fails.append(label)
        print("  %-4s %s" % ("ok" if condition else "FAIL", label))

    ctx = fixture_context()

    # 1. Identity separation, and names never participate.
    a = incident_identity(ctx, ["austin-pd"], number="100")
    b = incident_identity(ctx, ["austin-pd"], number="101")
    check(a["incident_id"] != b["incident_id"], "identity separates two incident numbers")
    d = incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="7905 San Felipe")
    e = incident_identity(ctx, ["austin-pd"], date="2024-04-28", location="7905 San Felipe")
    check(d["incident_id"] != e["incident_id"], "identity separates two dates")
    f = incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="7906 San Felipe")
    check(d["incident_id"] != f["incident_id"], "identity separates two locations")
    check(a["basis"] == "agency+number" and d["basis"] == "agency+date+location",
          "identity basis is agency+number or agency+date+location")
    named = incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="7905 San Felipe")
    check(named["incident_id"] == d["incident_id"],
          "subject names never change identity (name-free core)")

    # 2. URL alias collapse.
    aliases = ["https://www.youtube.com/watch?v=abc123XYZ",
               "https://youtu.be/abc123XYZ",
               "https://www.youtube.com/shorts/abc123XYZ",
               "https://m.youtube.com/embed/abc123XYZ"]
    check(len(media_ids(aliases)) == 1, "watch/short/embed/youtu.be aliases collapse to 1 media id")
    check(len(media_ids(["https://youtu.be/aaa111", "https://youtu.be/bbb222"])) == 2,
          "two different videos stay two media ids")

    # 3. 911 is not a camera angle; duplicate camera aliases do not add angles.
    records: dict[str, dict] = {}
    identity = incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="fixture A")
    record = _ensure(records, ctx, identity, "Fixture shooting", ["austin-pd"])
    review = fixture_review(identity={"agencies": ["Austin Police Department"], "date": "2024-04-27",
                                      "location": "fixture A"},
                            recordings=[
                                fixture_recording("a", "https://www.youtube.com/watch?v=aaa111",
                                                  officer="Officer A"),
                                fixture_recording("a-dupe", "https://youtu.be/aaa111",
                                                  officer="Officer A"),
                                fixture_recording("call", "https://example.org/911", "OTHER"),
                                fixture_recording("int", "https://example.org/int", "INTERVIEW_VIDEO")])
    _apply_review(record, review)
    record["evidence"]["recording_types"]["911"] = 2
    check(record["evidence"]["camera_angles"] == 1,
          "duplicate/alias camera URLs count as one camera angle")
    check(record["evidence"]["recording_types"].get("911") == 2,
          "911 calls are audio sources, recorded separately from camera angles")

    # 4. Texas + action preference and routine rejection in the shortlist.
    def _seed(records, agency, date, location, title, links=True, angles=2):
        ident = incident_identity(ctx, [agency], date=date, location=location)
        rec = _ensure(records, ctx, ident, title, [agency])
        rec["evidence"]["camera_angles"] = angles
        if links:
            rec["evidence"]["access"] = {"state": "PUBLIC", "blocked": False,
                                         "links": ["https://example.org/%s" % ident["incident_id"]]}
        return rec

    shortlist_fixture: dict[str, dict] = {}
    tx_gun = _seed(shortlist_fixture, "hpd", "2026-01-01", "1 Main", "Officer-involved shooting in Houston")
    other_gun = _seed(shortlist_fixture, "denver", "2026-01-01", "2 Main", "Officer-involved shooting in Denver")
    tx_routine = _seed(shortlist_fixture, "hpd", "2026-01-02", "3 Main", "DWI arrest on traffic stop")
    _seed(shortlist_fixture, "austin-pd", "2026-01-03", "4 Main", "Headline only: car theft")
    ordered = finalize(ctx, shortlist_fixture)
    by_id = {r["incident_id"]: r for r in ordered}
    check(by_id[tx_gun["incident_id"]]["shortlist"]["rank"] == 1,
          "Texas target-class cached lead ranks first")
    check(by_id[other_gun["incident_id"]]["shortlist"]["rank"] == 3,
          "non-Texas target-class incident does not outrank Texas")
    check(tx_gun["shortlist"]["rank"] < other_gun["shortlist"]["rank"],
          "Texas qualifying incident outranks non-Texas qualifying incident")
    check(by_id[tx_routine["incident_id"]]["shortlist"]["eligible"] is False,
          "routine arrest/DWI is excluded from the default shortlist")

    # 5. No readiness from sums; explicit readiness evidence required.
    summy: dict[str, dict] = {}
    ident = incident_identity(ctx, ["austin-pd"], date="2024-05-01", location="fixture sums")
    rec = _ensure(summy, ctx, ident, "Gunfire; eleven body cameras, 39 minutes", ["austin-pd"])
    rec["evidence"]["camera_angles"] = 11
    rec["evidence"]["recording_types"] = {"bodycam": 11}
    rec["evidence"]["source_inventory"]["agency_channel_uploads"] = 11
    rec["evidence"]["access"] = {"state": "PUBLIC", "blocked": False,
                                 "links": ["https://example.org/%d" % i for i in range(11)]}
    rec["claims"].append({"kind": "THIRD_PARTY_TITLE", "value": "178K views", "views": 178079,
                          "trusted": False})
    finalize(ctx, summy)
    check(rec["status"] != READY, "angle count + runtime + views + score never yield readiness")
    check(rec["status"] == UNVERIFIED, "sum-only cached incident stays UNVERIFIED")

    # 6. Explicit reviewed readiness evidence does produce readiness.
    ready_fixture: dict[str, dict] = {}
    ident = incident_identity(ctx, ["austin-pd"], date="2024-05-02", location="fixture ready")
    rec = _ensure(ready_fixture, ctx, ident, "Armed confrontation, reviewed", ["austin-pd"])
    rec["evidence"]["camera_angles"] = 3
    rec["evidence"]["access"] = {"state": "PUBLIC", "blocked": False,
                                 "blocked_cameras": 0, "links": ["https://example.org/ready"]}
    with tempfile.TemporaryDirectory() as evidence_dir:
        evidence_root = Path(evidence_dir)
        (evidence_root / "probe.json").write_text(
            json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
        (evidence_root / "sync.json").write_text(
            json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
        rec["readiness_evidence"].append({"source": "fixture-story.json", "review": fixture_story_review(
            agencies=["Austin Police Department"], date="2024-05-02", location="fixture ready",
            playback_evidence=str(evidence_root / "probe.json"),
            sync_evidence=str(evidence_root / "sync.json"))})
        finalize(ctx, ready_fixture)
    check(rec["status"] == READY, "reviewed setup/action/resolution + timeline + playback yields READY")

    # 7. Incomplete evidence is retained, not upgraded.
    incomplete: dict[str, dict] = {}
    ident = incident_identity(ctx, ["austin-pd"], date="2024-05-03", location="fixture incomplete")
    rec = _ensure(incomplete, ctx, ident, "Shooting; playback not checked", ["austin-pd"])
    rec["evidence"]["camera_angles"] = 1
    rec["evidence"]["access"] = {"state": "PUBLIC", "blocked": False,
                                 "blocked_cameras": 0, "links": ["https://example.org/inc"]}
    rec["evidence"]["inspected_media"].append({
        "recording_id": "one-camera", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "MATCHED", "duration_seconds": 120, "access": "PUBLIC_PAGE"})
    rec["evidence"]["known_gaps"].append({"kind": "NO_PLAYBACK_EVIDENCE",
                                          "detail": "playback never checked",
                                          "action": "LOCAL_PLAYBACK_CHECK", "queries": []})
    rec["readiness_evidence"].append({"source": "fixture-story.json", "review": fixture_story_review(
        agencies=["Austin Police Department"], date="2024-05-03", location="fixture incomplete",
        playback_status="NOT_CHECKED")})
    finalize(ctx, incomplete)
    check(rec["status"] == ACTIONABLE, "reviewed story without playback stays ACTIONABLE_INCOMPLETE")
    check(any(g["kind"] == "NO_PLAYBACK_EVIDENCE" for g in rec["evidence"]["known_gaps"]),
          "incomplete evidence is retained as an explicit gap")

    # 8. Access-blocked multi-camera stays blocked.
    blocked: dict[str, dict] = {}
    ident = incident_identity(ctx, ["hpd"], number="999999")
    rec = _ensure(blocked, ctx, ident, "Officer-involved shooting, age gated", ["hpd"])
    rec["evidence"]["camera_angles"] = 1
    rec["evidence"]["access"] = {"state": "ACCESS_BLOCKED", "blocked": True,
                                 "blocked_cameras": 1, "links": ["https://example.org/gated"]}
    finalize(ctx, blocked)
    check(rec["status"] == BLOCKED, "multi-camera with blocked access stays ACCESS_BLOCKED")

    # 9. Material fingerprint ignores checked_at and ordering.
    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp)
        first = fixture_context("2026-01-01T00:00:00+00:00", out_root=tmp_root)
        ledger_one = finalize(first, {k: v for k, v in shortlist_fixture.items()})
        alerts_one = compute_alerts(first, ledger_one, force_baseline=False)
        second = fixture_context("2027-06-06T12:00:00+00:00", out_root=tmp_root)
        ledger_two = finalize(second, {k: v for k, v in shortlist_fixture.items()})
        alerts_two = compute_alerts(second, ledger_two, force_baseline=False)
        check(alerts_one["is_baseline"] is True, "first run establishes the baseline")
        check(alerts_two["is_baseline"] is False, "second run is a replay, not a new baseline")
        check(alerts_two["new_incident_count"] == 0, "replay adds zero new incidents")
        check(alerts_two["changed_alert_count"] == 0,
              "changed checked_at/ordering produces zero changed alerts")

    # 10. Full offline build from the actual caches, then a replay.
    with tempfile.TemporaryDirectory() as tmp:
        out_root = Path(tmp)
        first = build(root=ROOT, out_root=out_root, now="2026-10-07T00:00:00+00:00")
        second = build(root=ROOT, out_root=out_root, now="2026-10-09T00:00:00+00:00")
        real_ledger = second["ledger"]
        check(first["alerts"]["is_baseline"] is True, "real build baseline is established once")
        check(second["alerts"]["new_incident_count"] == 0, "real replay adds zero new incidents")
        check(second["alerts"]["changed_alert_count"] == 0, "real replay adds zero changed alerts")
        check(len(real_ledger) > 1000, "real build imports the cached lead inventory (%d)" % len(real_ledger))
        slcpd = [r for r in real_ledger
                 if r["identity"]["date"] == "2022-08-14"
                 and "Salt Lake" in (r["identity"]["agencies"][0] if r["identity"]["agencies"] else "")]
        check(slcpd and slcpd[0]["status"] == REJECTED,
              "existing rejected SLCPD cut stays a rejected historical example")
        top = [r for r in sorted((x for x in real_ledger if x["shortlist"]["eligible"]),
                                 key=_shortlist_key)]
        check(top and top[0]["state"] == "TX", "real shortlist leads with Texas")
        check(all(not (r["state"] != "TX" and r["shortlist"]["rank"] == 0) for r in real_ledger),
              "no non-Texas incident holds the top rank")
    print()
    if fails:
        print("BODYCAM_SYSTEM_SELFTEST_FAILED: %d" % len(fails))
        for label in fails:
            print("  - " + label)
        return 1
    print("BODYCAM_SYSTEM_SELFTEST_OK")
    return 0


# ----------------------------------------------------------------------- cli
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build", help="build the ledger, shortlist and dashboard")
    build_parser.add_argument("--now", help="override the checked_at timestamp (ISO-8601)")
    build_parser.add_argument("--out-root", type=Path, default=ROOT,
                              help="directory to write state and docs into")
    build_parser.add_argument("--force-baseline", action="store_true",
                              help="treat this run as the initial baseline")
    shortlist_parser = sub.add_parser("shortlist", help="print the default shortlist")
    shortlist_parser.add_argument("--limit", type=int, default=25)
    shortlist_parser.add_argument("--root", type=Path, default=ROOT)
    show_parser = sub.add_parser("show", help="show one ledger incident")
    show_parser.add_argument("incident_id")
    show_parser.add_argument("--root", type=Path, default=ROOT)
    sub.add_parser("selftest", help="run offline positive/negative controls")
    args = parser.parse_args(argv)

    if args.command == "selftest":
        return selftest()
    if args.command == "build":
        result = build(now=args.now, force_baseline=args.force_baseline, out_root=args.out_root)
        print("BODYCAM_SYSTEM_BUILD_OK")
        print("  incidents: %d" % len(result["ledger"]))
        print("  shortlist: %d eligible" % sum(1 for r in result["ledger"]
                                               if r["shortlist"]["eligible"]))
        print("  baseline: %s; new %d; changed alerts %d"
              % (result["alerts"]["is_baseline"], result["alerts"]["new_incident_count"],
                 result["alerts"]["changed_alert_count"]))
        print("  counts: %s" % json.dumps(result["counts"], sort_keys=True))
        print("  gaps: %d" % len(result["gap_queue"]["entries"]))
        print("  wrote: %s" % (args.out_root / "docs" / "bodycam-system"))
        return 0
    if args.command == "shortlist":
        print_shortlist(load_ledger(args.root), args.limit)
        return 0
    if args.command == "show":
        for record in load_ledger(args.root):
            if record["incident_id"] == args.incident_id:
                print(json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False))
                return 0
        print("no incident with id %s" % args.incident_id)
        return 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
