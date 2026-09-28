"""Reviewed public-media evidence. No fetching, requests, YouTube or scoring.

Validation checks evidence structure, not whether a page proves an analyst's
claim. Recording predictions remain in research; these dated reviews describe
what was found publicly and which agencies may hold the underlying records.
"""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit
from uuid import UUID

from .research import MEDIA_TYPES, _keys, _stamp, _text

LEVELS = frozenset({"REFERENCED_RECORDING", "PUBLISHER_REPORT", "PUBLIC_CLIP_INSPECTED", "NEWS_COVERAGE_ONLY"})
SCOPES = frozenset({"INCIDENT", "ARREST", "INVESTIGATION", "BOOKING", "COURT"})


def research_digest(research: dict) -> str:
    return hashlib.sha256(json.dumps(research, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def is_current(case) -> bool:
    return bool(case.availability and case.research and
                case.availability["research_sha256"] == research_digest(case.research))


def _public_url(url):
    from .normalize import canonical_url
    _text(url, "URL")
    canonical_url(url)  # Reject non-HTTP(S) URLs and credentials.
    host = urlsplit(url).hostname.lower()
    if any(host == domain or host.endswith("." + domain)
           for domain in ("youtube.com", "youtu.be", "youtube-nocookie.com")):
        raise ValueError("YouTube is outside this phase")


def validate_availability(report: dict) -> None:
    from .models import SourceReference
    _keys(report, "schema_version case_id subject_name checked_at research_sha256 review_status sources checks leads custodians missing_information", "availability report")
    if type(report["schema_version"]) is not int or report["schema_version"] != 1:
        raise ValueError("unsupported availability schema")
    if not isinstance(report["case_id"], str) or str(UUID(report["case_id"])) != report["case_id"]:
        raise ValueError("invalid availability case_id")
    _text(report["subject_name"], "subject_name")
    checked = _stamp(report["checked_at"])
    if not isinstance(report["research_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", report["research_sha256"]):
        raise ValueError("invalid research digest")
    if report["review_status"] not in {"CHECKED", "HELD_PENDING_SENTENCE"}:
        raise ValueError("invalid availability review status")
    for key in ("sources", "checks", "leads", "custodians", "missing_information"):
        if not isinstance(report[key], list):
            raise ValueError(f"{key} must be a list")
    urls = set()
    for item in report["sources"]:
        if not isinstance(item, dict):
            raise ValueError("invalid availability source")
        source = SourceReference(**item)
        _public_url(source.url)
        if source.url in urls:
            raise ValueError("availability source URLs must be unique")
        if _stamp(source.retrieved_at) > checked:
            raise ValueError("source retrieval cannot follow review")
        urls.add(source.url)

    def refs(values, required=True):
        if (not isinstance(values, list) or (required and not values) or
                any(not isinstance(url, str) or url not in urls for url in values)):
            raise ValueError("evidence requires catalogued source URLs")

    if report["review_status"] == "CHECKED" and not report["checks"]:
        raise ValueError("checked availability requires a search or review log")
    if report["review_status"] == "HELD_PENDING_SENTENCE" and (report["leads"] or report["custodians"]):
        raise ValueError("held cases cannot contain footage findings")
    for check in report["checks"]:
        _keys(check, "query method checked_at source_urls outcome limitations", "availability check")
        for key in ("query", "outcome", "limitations"):
            _text(check[key], f"check.{key}")
        if check["method"] not in {"public_web_index", "page_review", "access_attempt"}:
            raise ValueError("invalid availability check method")
        if _stamp(check["checked_at"]) > checked:
            raise ValueError("check cannot follow review")
        refs(check["source_urls"], required=check["method"] != "public_web_index")
    ids = set()
    for lead in report["leads"]:
        _keys(lead, "id media_type scope event level summary source_urls media_url inspection limitations", "media lead")
        for key in ("id", "event", "summary", "limitations"):
            _text(lead[key], f"lead.{key}")
        if lead["id"] in ids:
            raise ValueError("duplicate media lead ID")
        ids.add(lead["id"])
        if lead["media_type"] not in MEDIA_TYPES or lead["scope"] not in SCOPES or lead["level"] not in LEVELS:
            raise ValueError("invalid media lead classification")
        refs(lead["source_urls"])
        if lead["media_url"] is not None:
            _public_url(lead["media_url"])
        if lead["level"] == "NEWS_COVERAGE_ONLY" and lead["media_type"] != "OTHER":
            raise ValueError("news coverage alone does not establish a police recording")
        inspection = lead["inspection"]
        if lead["level"] == "PUBLIC_CLIP_INSPECTED":
            if lead["media_url"] is None:
                raise ValueError("inspected media requires a public media URL")
            _keys(inspection, "method checked_at observations coverage", "media inspection")
            if inspection["method"] not in {"sampled_frames", "playback"} or inspection["coverage"] not in {"EXCERPT", "FULL"}:
                raise ValueError("invalid inspection method or coverage")
            if inspection["method"] == "sampled_frames" and inspection["coverage"] != "EXCERPT":
                raise ValueError("sampled frames cannot prove full coverage")
            if inspection["method"] == "sampled_frames" and lead["media_type"].endswith("_AUDIO"):
                raise ValueError("sampled frames cannot verify audio")
            if _stamp(inspection["checked_at"]) > checked:
                raise ValueError("inspection cannot follow review")
            _text(inspection["observations"], "inspection.observations")
        elif inspection is not None:
            raise ValueError("only inspected media may carry an inspection")
    for custodian in report["custodians"]:
        _keys(custodian, "name role media_types basis reason source_urls retention access", "custodian lead")
        for key in ("name", "role", "reason"):
            _text(custodian[key], f"custodian.{key}")
        if (not isinstance(custodian["media_types"], list) or not custodian["media_types"] or
                any(kind not in MEDIA_TYPES for kind in custodian["media_types"])):
            raise ValueError("invalid custodian media types")
        if custodian["basis"] not in {"AGENCY_ROLE_INFERENCE", "CONFIRMED_HOLDER"}:
            raise ValueError("invalid custodian evidence basis")
        refs(custodian["source_urls"])
        if custodian["retention"] != "UNKNOWN" or custodian["access"] != "UNKNOWN":
            raise ValueError("retention and release eligibility remain unknown in this phase")
    if not report["missing_information"]:
        raise ValueError("record limits and unresolved information explicitly")
    for missing in report["missing_information"]:
        _text(missing, "missing_information")


def generate_queries(case) -> list[str]:
    """Print a small plan only; never execute searches or expand the case set."""
    if not case.research or case.research["status"] == "ACTIVE_PROSECUTION":
        raise ValueError("footage review requires research beyond pending prosecution")
    name = case.defendant_name.replace('"', " ")
    suffix = "-site:youtube.com -site:youtu.be -site:youtube-nocookie.com"
    return [f'"{name}" (bodycam OR "body camera" OR "arrest video" OR interrogation) {suffix}',
            f'"{name}" (surveillance OR "911 audio" OR "video released") {suffix}']


def render_report(cases) -> str:
    lines = ["# Texas Case Scout: Phase 4", "",
        "Dated public-source review. Predictions, referenced recordings, publisher reports, inspected clips and ordinary news coverage are separate. Search misses do not establish absence. Custodian leads do not prove current possession; retention and release eligibility remain unknown.", ""]
    def links(urls):
        return " ".join(f"[source {i}]({url})" for i, url in enumerate(dict.fromkeys(urls), 1))
    for case in cases:
        r = case.availability
        if not r:
            continue
        validate_availability(r)
        lines.extend([f"## {case.defendant_name}", "", f"Case ID: `{case.case_id}`. Checked: {r['checked_at']}.", "",
            f"Legal status: **{case.research['status']}**. Availability review: **{r['review_status']}**. Matches current research: **{is_current(case)}**.", "",
            "### Public media leads", ""])
        for lead in r["leads"]:
            lines.append(f"- **{lead['media_type']} / {lead['level']}** ({lead['scope']}; {lead['event']}): {lead['summary']} {links(lead['source_urls'])} {lead['limitations']}")
            if lead["media_url"]:
                lines.append(f"  [Media link]({lead['media_url']}).")
            if lead["inspection"]:
                v = lead["inspection"]
                lines.append(f"  Inspection: {v['method']}, {v['coverage']}, {v['checked_at']}. {v['observations']}")
        if not r["leads"]:
            lines.append("Held for sentencing; no footage search." if r["review_status"] == "HELD_PENDING_SENTENCE" else "No attributable public media lead established in this bounded review.")
        lines.extend(["", "### Custodian leads", ""])
        for c in r["custodians"]:
            lines.append(f"- **{c['name']}** ({c['basis']}; {c['role']}): {', '.join(c['media_types'])}. {c['reason']} {links(c['source_urls'])}")
        lines.extend(["", "### Missing information", ""])
        lines.extend(f"- {m}" for m in r["missing_information"])
        lines.extend(["", "### Review log", ""])
        for c in r["checks"]:
            lines.append(f"- {c['checked_at']} — {c['method']}: `{c['query']}`. {c['outcome']} {c['limitations']} {links(c['source_urls'])}")
        lines.append("")
    return "\n".join(lines)
