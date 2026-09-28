"""Evidence reviews, transparent V1 scores and human-only request drafts.

Validation protects provenance and arithmetic, not the truth of analyst claims.
All grades are editorial judgments explained with sources; no graphic-content input.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date

from .research import MEDIA_TYPES, _keys, _stamp, _text
from .youtube import video_id

SCORING_VERSION = "TEXAS_CASE_SCOUT_V1.1"
FOOTAGE_CLASSES = ("OFFICIAL_SOURCE_FOUND", "NEWS_SITE_SHOWS_FOOTAGE", "COURT_EXHIBIT_FOUND", "YOUTUBE_ONLY")
REQUEST_FIELDS = ("subject_name", "recording_date", "approximate_time", "specific_location",
                  "agency", "case_number", "incident_number", "records_contact")
CORE_FIELDS = ("subject_name", "recording_date", "approximate_time", "specific_location", "agency", "records_contact")
WEIGHTS = {"story_recognition": 25, "police_interaction": 20, "low_saturation": 20,
           "acquisition": 15, "story_completeness": 10, "packaging": 10}
RUBRIC = ("story_recognition", "police_interaction", "acquisition", "packaging")
ELIGIBLE = {"FINISHED_STRONG_CANDIDATE", "SENTENCED_APPEAL_CHECK_NEEDED"}


def evidence_digest(case) -> str:
    values = {key: getattr(case, key) for key in ("case_id", "defendant_name", "county", "case_number",
        "original_incident_date", "conclusion_date", "research", "availability")}
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def is_current(case) -> bool:
    if not case.evaluation or case.evaluation["evidence_sha256"] != evidence_digest(case):
        return False
    from .availability import is_current as availability_current
    return availability_current(case)


def validate_evaluation(report: dict) -> None:
    from .models import SourceReference
    from uuid import UUID
    _keys(report, "schema_version case_id subject_name checked_at evidence_sha256 sources web_checks youtube_checks videos public_footage request rubric summary why_youtube titles missing_information", "evaluation")
    if type(report["schema_version"]) is not int or report["schema_version"] != 1:
        raise ValueError("unsupported evaluation schema")
    if str(UUID(report["case_id"])) != report["case_id"]:
        raise ValueError("invalid evaluation case_id")
    _text(report["subject_name"], "subject_name")
    checked = _stamp(report["checked_at"])
    if not isinstance(report["evidence_sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", report["evidence_sha256"]):
        raise ValueError("invalid evidence digest")
    for key in ("sources", "web_checks", "youtube_checks", "videos", "public_footage", "titles", "missing_information"):
        if not isinstance(report[key], list):
            raise ValueError(f"{key} must be a list")
    sources = [SourceReference(**row) for row in report["sources"]]
    urls = {s.url for s in sources}
    if len(urls) != len(sources) or any(_stamp(s.retrieved_at) > checked for s in sources):
        raise ValueError("sources must be unique and no newer than review")

    def refs(values, required=True):
        if not isinstance(values, list) or (required and not values) or any(u not in urls for u in values):
            raise ValueError("every factual statement needs catalogued source URLs")

    def statement(value):
        _keys(value, "text source_urls", "sourced statement")
        _text(value["text"], "statement.text")
        refs(value["source_urls"])

    for key in ("summary", "why_youtube"):
        statement(report[key])
    for key in ("web_checks", "youtube_checks"):
        for row in report[key]:
            _keys(row, "query checked_at success limitations", "search check")
            _text(row["query"], "query")
            _text(row["limitations"], "limitations")
            if type(row["success"]) is not bool or _stamp(row["checked_at"]) > checked:
                raise ValueError("invalid search check")
    seen = set()
    for row in report["videos"]:
        _keys(row, "title channel url upload_date views observed_at channel_kind case_match same_police_footage evidence_basis reason source_urls", "video")
        vid = video_id(row["url"])
        if vid in seen:
            raise ValueError("duplicate YouTube video; merge by video ID")
        seen.add(vid)
        for key in ("title", "channel", "reason"):
            _text(row[key], key)
        refs(row["source_urls"])
        if row["url"] not in urls or row["url"] not in row["source_urls"]:
            raise ValueError("video URL must be its own catalogued source")
        if row["upload_date"] is not None:
            if date.fromisoformat(row["upload_date"]).isoformat() != row["upload_date"]:
                raise ValueError("upload date must be exact YYYY-MM-DD or null")
            if date.fromisoformat(row["upload_date"]) > _stamp(row["observed_at"]).date():
                raise ValueError("upload date cannot follow observation")
        if row["views"] is not None and (type(row["views"]) is not int or row["views"] < 0):
            raise ValueError("views must be a nonnegative integer or null")
        if _stamp(row["observed_at"]) > checked:
            raise ValueError("video cannot follow review")
        if row["channel_kind"] not in {"NEWS", "OFFICIAL", "CREATOR", "UNKNOWN"}:
            raise ValueError("invalid channel kind")
        if row["case_match"] not in {"EXACT_CASE", "RELATED_CASE"}:
            raise ValueError("exclude unrelated and unverified identities before import")
        if row["same_police_footage"] not in {"YES", "LIKELY", "NO", "UNKNOWN"}:
            raise ValueError("invalid footage match")
        if row["evidence_basis"] not in {"METADATA", "PUBLISHER_DESCRIPTION", "VISUAL_REVIEW"}:
            raise ValueError("invalid video evidence basis")
        if row["same_police_footage"] == "YES" and row["evidence_basis"] != "VISUAL_REVIEW":
            raise ValueError("exact footage identity requires visual review")
    for row in report["public_footage"]:
        _keys(row, "classification media_type event scope description url source_urls government_source basis", "public footage")
        if row["classification"] not in FOOTAGE_CLASSES or row["media_type"] not in MEDIA_TYPES:
            raise ValueError("invalid public footage classification")
        if row["scope"] not in {"INCIDENT", "ARREST", "INVESTIGATION", "BOOKING", "COURT"}:
            raise ValueError("invalid footage event scope")
        if row["basis"] not in {"PUBLISHER_DESCRIPTION", "VISUAL_REVIEW", "OFFICIAL_EXHIBIT"}:
            raise ValueError("a generic news article is not evidence of police footage")
        for key in ("event", "description", "url"):
            _text(row[key], key)
        refs(row["source_urls"])
        if row["url"] not in row["source_urls"]:
            raise ValueError("footage URL must be cited")
        if row["classification"] == "YOUTUBE_ONLY":
            video_id(row["url"])
        source = next(s for s in sources if s.url == row["url"])
        if row["classification"] == "OFFICIAL_SOURCE_FOUND" and source.source_type not in {"government", "court"}:
            raise ValueError("official footage needs an official source")
        if row["classification"] == "COURT_EXHIBIT_FOUND" and row["basis"] != "OFFICIAL_EXHIBIT":
            raise ValueError("court exhibit requires an identified exhibit")
        statement(row["government_source"])
    request = report["request"]
    _keys(request, "event fields", "request")
    statement(request["event"])
    _keys(request["fields"], " ".join(REQUEST_FIELDS), "request fields")
    for key, row in request["fields"].items():
        _keys(row, "value confidence source_urls", "request field")
        if row["confidence"] not in {"KNOWN", "APPROXIMATE", "UNCERTAIN", "UNKNOWN"}:
            raise ValueError("invalid request confidence")
        if row["value"] is None:
            if row["confidence"] != "UNKNOWN" or row["source_urls"]:
                raise ValueError("unknown fields need null, UNKNOWN and no invented citation")
        else:
            _text(row["value"], "request value")
            refs(row["source_urls"])
            if row["confidence"] == "UNKNOWN":
                raise ValueError("unknown request fields must be null")
            if key == "recording_date":
                date.fromisoformat(row["value"])
    _keys(report["rubric"], " ".join(RUBRIC), "rubric")
    for row in report["rubric"].values():
        _keys(row, "grade reason source_urls", "rubric grade")
        if type(row["grade"]) is not int or not 0 <= row["grade"] <= 5:
            raise ValueError("rubric grades must be integers from 0 to 5")
        _text(row["reason"], "grade reason")
        refs(row["source_urls"])
    if len(report["titles"]) != 3:
        raise ValueError("exactly three sourced factual titles required")
    name_tokens = set(re.findall(r"[a-z]+", report["subject_name"].lower()))
    for title in report["titles"]:
        statement(title)
        if name_tokens & set(re.findall(r"[a-z]+", title["text"].lower())):
            raise ValueError("titles must not use the defendant's name")
    for value in report["missing_information"]:
        _text(value, "missing information")


def saturation(report: dict) -> dict:
    """Coarse evidence bands, not a statistical estimate of all YouTube."""
    checks = report["youtube_checks"]
    successful = {c["query"].strip().casefold() for c in checks if c["success"]}
    # Canonical IDs make the public scoring function duplicate-safe too.
    videos = list({video_id(v["url"]): v for v in report["videos"]}.values())
    exact = [v for v in videos if v["case_match"] == "EXACT_CASE"]
    known = [v for v in exact if v["views"] is not None]
    proven = [v for v in exact if v["same_police_footage"] == "YES" and v["views"] is not None]
    creator = [v for v in exact if v["channel_kind"] == "CREATOR"]
    score = None
    if len(successful) >= 3:
        score = 0 if not exact else 25
    if exact:
        score = max(score or 0, 25)
    if any((v["views"] or 0) >= 5000 for v in creator):
        score = 50
    if any((v["views"] or 0) >= 100000 for v in creator) or (
            sum((v["views"] or 0) >= 25000 and v["same_police_footage"] in {"YES", "LIKELY"} for v in exact) >= 2):
        score = 75
    if len({v["channel"] for v in proven if v["views"] >= 100000}) >= 3:
        score = 100
    complete = len(successful) >= 3 and all(c["success"] for c in checks)
    return {"score": score, "confidence": "MEDIUM" if complete else "LOW",
            "search_complete": complete, "video_count": len(videos), "exact_case_count": len(exact),
            "known_view_counts": len(known),
            "limitation": "Bounded search snapshot, not an exhaustive inventory. Null views/dates are unavailable. Metadata matches are not frame matches."}


def classify_footage(report: dict) -> list[str]:
    found = {row["classification"] for row in report["public_footage"]}
    if found:
        # YOUTUBE_ONLY describes availability across the case, not each individual URL.
        if found - {"YOUTUBE_ONLY"}:
            found.discard("YOUTUBE_ONLY")
        return [value for value in FOOTAGE_CLASSES if value in found]
    checks = report["web_checks"]
    complete = len({c["query"].casefold() for c in checks if c["success"]}) >= 2 and all(c["success"] for c in checks)
    return ["NO_PUBLIC_FOOTAGE_FOUND" if complete else "UNKNOWN"]


def request_readiness(report: dict) -> dict:
    fields = report["request"]["fields"]
    missing = [key for key in CORE_FIELDS if not fields[key]["value"] or fields[key]["confidence"] not in (
        {"KNOWN", "APPROXIMATE"} if key == "approximate_time" else {"KNOWN"})]
    status = "YES" if not missing else "PARTIAL"
    if not fields["subject_name"]["value"] or not fields["agency"]["value"]:
        status = "NO"
    return {"request_ready": status, "missing_core_fields": missing,
            "missing_optional_identifiers": [key for key in ("case_number", "incident_number") if not fields[key]["value"]],
            "meaning": "Operational drafting completeness only. No finding that a recording exists, must be released, or is free."}


def score_opportunity(case, report: dict) -> dict:
    sat = saturation(report)
    components = {key: round(report["rubric"][key]["grade"] * WEIGHTS[key] / 5, 1) for key in RUBRIC}
    # Incomplete searches cannot earn a low-competition bonus.
    components["low_saturation"] = round(20 * (100 - sat["score"]) / 100, 1) if sat["search_complete"] else 0
    research = case.research or {}
    fields = research.get("arrest_fields", {})
    anchors = [bool(fields.get(k)) for k in ("original_incident_date", "arrest_date_time", "location", "arresting_agency")]
    anchors.append(research.get("conclusion", {}).get("stage") == "SENTENCED")
    components["story_completeness"] = sum(anchors) * 2
    status = research.get("status", "UNKNOWN")
    eligible = status in ELIGIBLE
    if not eligible:
        recommendation = "HOLD_STATUS"
    elif sat["score"] is not None and sat["score"] >= 75:
        recommendation = "SKIP_SATURATION"
    elif report["rubric"]["acquisition"]["grade"] <= 1:
        recommendation = "SKIP_WEAK_FOOTAGE"
    else:
        recommendation = "REQUEST_RESEARCH_PRIORITY"
    return {"version": SCORING_VERSION, "score": round(sum(components.values()), 1),
            "components": components, "eligible": eligible, "recommendation": recommendation,
            "status": status, "saturation": sat, "footage_availability": classify_footage(report),
            "request_readiness": request_readiness(report)}


def draft_request(report: dict) -> str:
    fields = report["request"]["fields"]
    rows = [f"{key.replace('_', ' ').title()}: {row['value'] or '[HUMAN MUST SUPPLY]'}"
            + (f" ({row['confidence'].lower()})" if row["value"] else "") for key, row in fields.items()]
    return ("DRAFT ONLY — HUMAN REVIEW REQUIRED — NOT SENT\n\n"
        "To the records custodian identified below:\n\n"
        "Please review this proposed request for existing body-worn camera recordings and related police recordings of the following event. "
        "Include responsive bodycam, dashcam, dispatch/911, interview, transport or booking recordings only if held by your agency and tied to this event. "
        "This draft does not assert that any recording exists.\n\n" + report["request"]["event"]["text"] + "\n\n" + "\n".join(rows) +
        "\n\nFor a Texas agency, the bodycam identification checklist follows Code of Criminal Procedure Art. 2B.0112(a): "
        "recording date and approximate time, specific location, and name of a known subject. "
        "A human must resolve placeholders and uncertain facts before submitting. Federal custodians require separate federal FOIA review. "
        "For an agency outside Texas, a human must review that state's records law; the Texas provision does not govern its recordings.\n\n"
        "Please identify the appropriate custodian if another agency holds these records. Do not incur any fee. "
        "Provide an itemized estimate and await separate written approval before any chargeable work. "
        "No fees, delivery method, exemption determination, or reuse rights are authorized by this draft.\n")
