"""Validated, source-backed research imports. No network or media lookup.

An analyst supplies reviewed public evidence. Validation enforces provenance
and uncertainty, but cannot prove that a cited page supports a written claim.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

STATUSES = frozenset({"FINISHED_STRONG_CANDIDATE", "SENTENCED_APPEAL_CHECK_NEEDED",
    "ACTIVE_APPEAL_FOUND", "ACTIVE_PROSECUTION", "CONVICTION_OR_SENTENCE_UNVERIFIED", "UNKNOWN"})
MEDIA_TYPES = ("BODYCAM", "DASHCAM", "911_AUDIO", "DISPATCH_AUDIO", "INTERROGATION_VIDEO",
    "BOOKING_VIDEO", "TRANSPORT_BODYCAM", "SEARCH_WARRANT_BODYCAM", "SWAT_BODYCAM",
    "SURVEILLANCE_VIDEO", "OTHER")
ARREST_FIELDS = ("subject_name", "original_incident_date", "approximate_time", "arrest_date_time",
    "location", "arresting_agency", "assisting_agencies", "warrant", "traffic_stop", "pursuit",
    "swat", "search_warrant", "arrest_setting", "surrender", "911_interaction",
    "interview_interrogation", "transport", "booking", "searches")


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text")


def _keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise ValueError(f"invalid {label} fields")


def _stamp(value):
    _text(value, "checked_at")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("checked_at needs a timezone")
    return stamp


def validate_report(report: dict) -> None:
    # Local import avoids a models/research module import cycle.
    from .models import SourceReference
    _keys(report, "schema_version case_id subject_name checked_at status conclusion appeal sources facts arrest_fields arrest_story media missing_information", "research report")
    if type(report["schema_version"]) is not int or report["schema_version"] != 1:
        raise ValueError("unsupported research schema")
    if not isinstance(report["case_id"], str) or str(UUID(report["case_id"])) != report["case_id"]:
        raise ValueError("invalid research case_id")
    _text(report["subject_name"], "subject_name")
    checked = _stamp(report["checked_at"])
    if report["status"] not in STATUSES:
        raise ValueError("invalid research status")
    for key in ("sources", "facts", "arrest_story", "missing_information"):
        if not isinstance(report[key], list):
            raise ValueError(f"{key} must be a list")
    sources = [SourceReference(**item) for item in report["sources"]]
    urls = {s.url for s in sources}
    if len(urls) != len(sources):
        raise ValueError("research source URLs must be unique")
    facts = {}
    for fact in report["facts"]:
        _keys(fact, "id field value source_urls", "fact")
        for key in ("id", "field", "value"):
            _text(fact[key], f"fact.{key}")
        if fact["id"] in facts:
            raise ValueError("duplicate fact ID")
        if (not isinstance(fact["source_urls"], list) or not fact["source_urls"]
                or any(not isinstance(url, str) or url not in urls for url in fact["source_urls"])):
            raise ValueError("every fact requires catalogued source URLs")
        facts[fact["id"]] = fact

    def refs(values, *, required=False):
        if (not isinstance(values, list) or (required and not values)
                or any(not isinstance(key, str) or key not in facts for key in values)):
            raise ValueError("invalid or missing evidence fact IDs")

    conclusion = report["conclusion"]
    _keys(conclusion, "stage reason fact_ids", "conclusion")
    if conclusion["stage"] not in {"SENTENCED", "CONVICTED", "PENDING", "UNVERIFIED", "UNKNOWN"}:
        raise ValueError("invalid conclusion stage")
    _text(conclusion["reason"], "conclusion.reason")
    refs(conclusion["fact_ids"], required=report["status"] != "UNKNOWN")
    appeal = report["appeal"]
    _keys(appeal, "status checks fact_ids limitations", "appeal")
    if appeal["status"] not in {"NO_ACTIVE_APPEAL_FOUND", "ACTIVE_APPEAL_FOUND", "NOT_CHECKED", "UNKNOWN"}:
        raise ValueError("invalid appeal status; absence of a result is not NO APPEAL")
    _text(appeal["limitations"], "appeal.limitations")
    refs(appeal["fact_ids"], required=appeal["status"] == "ACTIVE_APPEAL_FOUND")
    if not isinstance(appeal["checks"], list):
        raise ValueError("appeal checks must be a list")
    for check in appeal["checks"]:
        _keys(check, "query method checked_at source_urls outcome limitations", "appeal check")
        for key in ("query", "method", "outcome", "limitations"):
            _text(check[key], f"check.{key}")
        if _stamp(check["checked_at"]) > checked:
            raise ValueError("appeal check cannot follow report timestamp")
        if not isinstance(check["source_urls"], list) or any(url not in urls for url in check["source_urls"]):
            raise ValueError("appeal check URLs must be catalogued")
    if appeal["status"] == "NO_ACTIVE_APPEAL_FOUND" and not appeal["checks"]:
        raise ValueError("no-result appeal finding requires documented searches")
    status = report["status"]
    if (status == "ACTIVE_APPEAL_FOUND") != (appeal["status"] == "ACTIVE_APPEAL_FOUND"):
        raise ValueError("active appeal must remain visible in case status")
    if status in {"SENTENCED_APPEAL_CHECK_NEEDED", "FINISHED_STRONG_CANDIDATE"} and conclusion["stage"] != "SENTENCED":
        raise ValueError("sentenced status requires verified sentence evidence")
    if status == "ACTIVE_PROSECUTION" and conclusion["stage"] not in {"PENDING", "CONVICTED"}:
        raise ValueError("active prosecution requires pending proceedings")
    if status == "FINISHED_STRONG_CANDIDATE" and (appeal["status"] != "NO_ACTIVE_APPEAL_FOUND" or not any(
            c["method"] == "official_docket" and c["source_urls"] for c in appeal["checks"])):
        raise ValueError("strong finished status requires an official docket appeal check")
    fields = report["arrest_fields"]
    if not isinstance(fields, dict) or set(fields) != set(ARREST_FIELDS):
        raise ValueError("all arrest fields must be addressed; empty list means unknown")
    for values in fields.values():
        refs(values)
    for index, event in enumerate(report["arrest_story"], 1):
        _keys(event, "order when text fact_ids source_urls", "arrest story event")
        if type(event["order"]) is not int or event["order"] != index:
            raise ValueError("story order must be consecutive and chronological")
        _text(event["when"], "event.when")
        _text(event["text"], "event.text")
        refs(event["fact_ids"], required=True)
        expected = {url for key in event["fact_ids"] for url in facts[key]["source_urls"]}
        if not isinstance(event["source_urls"], list) or set(event["source_urls"]) != expected:
            raise ValueError("story sources must match supporting facts")
    if not isinstance(report["media"], dict) or set(report["media"]) != set(MEDIA_TYPES):
        raise ValueError("all eleven media predictions are required")
    for prediction in report["media"].values():
        _keys(prediction, "rating reason fact_ids", "media prediction")
        if prediction["rating"] not in {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}:
            raise ValueError("invalid media rating")
        _text(prediction["reason"], "media.reason")
        refs(prediction["fact_ids"], required=prediction["rating"] != "UNKNOWN")
    for missing in report["missing_information"]:
        _text(missing, "missing_information")


def render_report(cases) -> str:
    """Portable report; media citations resolve to the facts behind each inference."""
    lines = ["# Texas Case Scout: Phase 3", "",
        "Media ratings are predictions of likely recording, not availability or release eligibility. Empty arrest fields mean unknown. Every retained fact has a source. Research is a dated public-source review, not a legal-finality certification.", ""]
    for case in cases:
        r = case.research
        if r is None:
            continue
        validate_report(r)
        facts = {f["id"]: f for f in r["facts"]}
        def links(urls):
            return " ".join(f"[source {i}]({url})" for i, url in enumerate(sorted(set(urls)), 1))
        lines.extend([f"## {case.defendant_name}", "", f"Case ID: `{case.case_id}`. Checked: {r['checked_at']}.", "",
            f"Status: **{r['status']}**. {r['conclusion']['reason']}", "",
            f"Appeal: **{r['appeal']['status']}**. {r['appeal']['limitations']}", "", "### Arrest story", ""])
        for event in r["arrest_story"]:
            lines.append(f"{event['order']}. {event['when']}: {event['text']} {links(event['source_urls'])}")
        if not r["arrest_story"]:
            lines.append("No arrest chronology established for this candidate in this phase.")
        lines.extend(["", "### Likely media", "", "| Type | Rating | Reason |", "|---|---|---|"])
        for kind, p in r["media"].items():
            urls = [url for key in p["fact_ids"] for url in facts[key]["source_urls"]]
            lines.append(f"| {kind} | {p['rating']} | {p['reason']} {links(urls)} |")
        lines.extend(["", "### Facts and provenance", ""])
        for fact in facts.values():
            lines.append(f"- **{fact['field']}**: {fact['value']} {links(fact['source_urls'])}")
        lines.extend(["", "### Missing information", ""])
        lines.extend(f"- {value}" for value in r["missing_information"])
        unknown = [key for key, values in r["arrest_fields"].items() if not values]
        lines.extend([f"- Unknown arrest fields: {', '.join(unknown) or 'none'}.", "", "### Appeal search log", ""])
        for check in r["appeal"]["checks"]:
            lines.append(f"- {check['checked_at']} — {check['method']}: `{check['query']}`. {check['outcome']} {check['limitations']} {links(check['source_urls'])}")
        lines.append("")
    return "\n".join(lines)
