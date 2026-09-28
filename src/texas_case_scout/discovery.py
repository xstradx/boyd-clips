"""Bounded discovery from multiple public sources, without arrest research.

Extraction is conservative and deterministic. Missing or ambiguous facts stay
unknown; publication-date proxies and extraction limitations are recorded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from .models import CandidateCase, SourceReference, utc_now
from .normalize import canonical_url, clean_text, normalize_candidate

NEWS_DOMAINS = ("ksat.com", "khou.com", "abc13.com", "kxan.com", "wfaa.com", "texastribune.org",
                "cbsnews.com", "fox4news.com", "kristv.com", "kltv.com", "kfdm.com", "expressnews.com")
OFFICIAL_DOMAINS = ("justice.gov", "harriscountyda.com", "dallascounty.org", "tarrantcountytx.gov",
                    "bexar.org", "traviscountytx.gov", "collincountytx.gov", "fortbendcountytx.gov",
                    "texasattorneygeneral.gov", "hctx.net", "dallaspolice.net")
MONTHS = {name.lower(): i for i, name in enumerate(
    ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"), 1)}
DATE_TOKEN = r"(?:\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)"
DATE_RE = re.compile(DATE_TOKEN, re.I)
DEVELOPMENTS = {"sentenced": r"\b(?:sentenced|given\s+(?:a\s+)?life\s+sentence)\b",
                "convicted": r"\b(?:convicted|conviction|found\s+guilty)\b",
                "guilty_plea": r"\b(?:pleaded\s+guilty|pled\s+guilty|guilty\s+plea)\b"}
CRIMES = (("capital murder", r"\bcapital murder\b"), ("attempted murder", r"\battempted murder\b"),
          ("murder", r"\bmurder\b"), ("kidnapping", r"\b(?:aggravated )?kidnapping\b"),
          ("sexual assault", r"\b(?:sexual assault|rape|sex trafficking|child sex abuse|sexual abuse)\b"),
          ("manslaughter", r"\bmanslaughter\b"), ("aggravated assault", r"\baggravated assault\b"),
          ("aggravated robbery", r"\b(?:aggravated|armed) robbery\b"),
          ("human trafficking", r"\bhuman trafficking\b"))
NAME = r"[A-Z][a-zA-Z'’\-]+(?:\s+(?:[A-Z][a-zA-Z'’\-]+|[A-Z]\.)){1,3}(?:\s+(?:Jr\.?|Sr\.?|III|II|IV))?"


@dataclass(frozen=True)
class SearchQuery:
    query: str
    domains: tuple[str, ...]
    source_type: str


def generate_queries(as_of: date, lookback_days: int = 90) -> list[SearchQuery]:
    if type(lookback_days) is not int or not 1 <= lookback_days <= 365:
        raise ValueError("lookback_days must be between 1 and 365")
    window = f"after:{as_of - timedelta(days=lookback_days)} before:{as_of + timedelta(days=1)}"
    groups = [
        ('Texas (murder OR "capital murder") (sentenced OR convicted OR "guilty plea")', NEWS_DOMAINS, "news"),
        ('Texas (kidnapping OR "attempted murder" OR "life sentence") (sentenced OR convicted)', NEWS_DOMAINS, "news"),
        ('Texas (murder OR kidnapping OR "sexual assault") (sentenced OR convicted OR "pleaded guilty")', OFFICIAL_DOMAINS, "government"),
        ('Texas (officer OR teacher) (convicted OR sentenced) (murder OR assault OR abuse)', NEWS_DOMAINS, "news"),
    ]
    return [SearchQuery(f"{query} {window}", domains, source_type) for query, domains, source_type in groups]


def parse_date(value: str | None, reference: date | None = None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        pass
    match = re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", value.strip())
    if not match:
        return None
    month = next((number for name, number in MONTHS.items() if name.startswith(match[1].lower())), None)
    year = int(match[3]) if match[3] else reference.year if reference else None
    if not month or not year:
        return None
    try:
        result = date(year, month, int(match[2]))
    except ValueError:
        return None
    if not match[3] and reference and result > reference + timedelta(days=7):
        result = result.replace(year=year - 1)
    return result.isoformat()


class ArticleHTML(HTMLParser):
    """Extract readable paragraphs and publication metadata, never scripts/nav."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignore = 0
        self.capture = 0
        self.published_at = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "nav", "header", "footer"}:
            self.ignore += 1
        if not self.ignore and tag in {"p", "h1", "h2"}:
            self.capture += 1
        if tag == "meta" and (attrs.get("property") or attrs.get("name")) in {"article:published_time", "date", "datePublished", "pubdate"}:
            self.published_at = parse_date(attrs.get("content"))

    def handle_endtag(self, tag):
        if tag in {"script", "style", "nav", "header", "footer"}:
            self.ignore = max(0, self.ignore - 1)
        if not self.ignore and tag in {"p", "h1", "h2"}:
            self.capture = max(0, self.capture - 1)
            self.parts.append("\n")

    def handle_data(self, data):
        if self.capture and not self.ignore:
            self.parts.append(data)


@dataclass(frozen=True)
class ArticleResult:
    url: str
    title: str
    text: str
    published_at: str | None = None
    retrieved_at: str = field(default_factory=utc_now)
    source_type: str = "unknown"
    query: str | None = None
    content_kind: str = "article"

    def __post_init__(self):
        SourceReference(url=self.url, title=self.title, retrieved_at=self.retrieved_at,
                        published_at=self.published_at, source_type=self.source_type)
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("article text must be nonempty")
        if self.content_kind not in {"article", "search_result", "reviewed_summary"}:
            raise ValueError("invalid content_kind")

    @classmethod
    def from_dict(cls, data):
        values = dict(data)
        if "html" in values:
            parser = ArticleHTML()
            parser.feed(values.pop("html"))
            values["text"] = " ".join(parser.parts)
            values["published_at"] = values.get("published_at") or parser.published_at
        return cls(**values)


def _name(text: str) -> str | None:
    patterns = [
        rf"(?P<name>{NAME}),\s*\d{{1,2}},?\s+(?:was |has been |is |of [^.;]{{1,60}}? )?(?:sentenced|convicted|pleaded|pled)",
        rf"(?P<name>{NAME})(?:,\s*\d{{1,2}},)?\s+(?:was |has been |is )?(?:sentenced|convicted|pleaded guilty|pled guilty)",
        rf"(?:sentenced|convicted)\s+(?P<name>{NAME})(?:,|\s+to\b|\s+of\b|\s+for\b)",
        rf"found\s+(?P<name>{NAME})\s+guilty",
    ]
    forbidden = {"district", "attorney", "judge", "jury", "county", "texas", "man", "woman", "court", "department"}
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            name = match["name"]
            if not (set(name.lower().split()) & forbidden):
                return name
    return None


def _event_date(text: str, kind: str, reference: date | None) -> str | None:
    # A nearby explicit event date outranks publication time. Do not take an
    # old incident date merely because it appears somewhere in the article.
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        for event in re.finditer(DEVELOPMENTS[kind], sentence, re.I):
            hits = [m for m in DATE_RE.finditer(sentence) if min(abs(m.end() - event.start()), abs(m.start() - event.end())) <= 65]
            if hits:
                hit = min(hits, key=lambda m: min(abs(m.end() - event.start()), abs(m.start() - event.end())))
                between = sentence[min(hit.end(), event.end()):max(hit.start(), event.start())]
                if not re.search(r"\b(?:killed|shooting|death|incident|murdered|arrested|crime occurred)\b", between, re.I):
                    result = parse_date(hit.group(), reference)
                    if result:
                        return result
    return None


def extract_candidate(article: ArticleResult, *, as_of: date, lookback_days: int = 90) -> tuple[CandidateCase | None, str | None]:
    body = article.text[:25000]
    lead = article.title + ". " + body[:2500]
    if not re.search(r"\b(?:Texas|TX)\b", lead, re.I):
        return None, "Texas jurisdiction not supported in article/result text"
    if re.search(r"\b(?:overturned|exonerated|vacated|anniversary|will be sentenced|awaiting sentencing)\b", article.title, re.I):
        return None, "headline is not a completed target development"
    crime = next((label for label, pattern in CRIMES if re.search(pattern, lead, re.I)), None)
    if not crime:
        return None, "no supported serious-crime signal"
    kind = next((kind for kind, pattern in DEVELOPMENTS.items() if re.search(pattern, lead, re.I)), None)
    if not kind:
        return None, "no conviction, sentence or guilty-plea development"
    published = date.fromisoformat(article.published_at) if article.published_at else None
    event_date = _event_date(lead, kind, published)
    basis = "explicit" if event_date else "publication_proxy"
    event_date = event_date or article.published_at
    if not event_date:
        return None, "development and publication dates both missing"
    if not as_of - timedelta(days=lookback_days) <= date.fromisoformat(event_date) <= as_of:
        return None, f"development outside {lookback_days}-day window: {event_date}"
    name = _name(body[:5000]) or _name(article.title)
    county = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?) County\b", lead)
    city = re.search(r"\b([A-Z][A-Z ]{2,30}),?\s+(?:Texas|TX)\b", body[:400])
    case_number = re.search(r"\b(?:case|cause)(?:\s+(?:number|no\.?))?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-]{3,})", body, re.I)
    sentence = re.search(r"\b(?:life (?:in prison|imprisonment)(?: without (?:the possibility of )?parole)?|life without (?:the possibility of )?parole|(?:\d+|[Tt]wenty|[Ff]orty|[Ff]ifty|[Ss]ixty)\s+years?(?:\s+in (?:prison|federal prison))?|death penalty|death sentence)\b", lead)
    incident = re.search(rf"\b(?:incident|shooting|killing|murder|attack|crime)\s+(?:occurred\s+|happened\s+)?(?:on\s+|in\s+)({DATE_TOKEN})", body, re.I)
    agency = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}\s+(?:Police Department|Sheriff['’]s Office))\b", body)
    notes = []
    if basis == "publication_proxy":
        notes.append("Development date uses publication date as a recency proxy; exact event date needs confirmation.")
    if not name:
        notes.append("Defendant name not extracted; do not merge by headline or name guess.")
    if not county:
        notes.append("County not extracted; city is not treated as proof of county.")
    if article.content_kind == "search_result":
        notes.append("Only a search-result excerpt was accessible; article confirmation remains open.")
    if article.content_kind == "reviewed_summary":
        notes.append("Ingested a human/agent-reviewed source summary; this is not raw article extraction.")
    case = CandidateCase(
        title=article.title, defendant_name=name, county=county[1] if county else None,
        city=city[1].title() if city else None, crime=crime, charges=[crime],
        case_number=case_number[1] if case_number else None,
        case_status="concluded", conclusion_date=event_date, development_kind=kind,
        development_date_basis=basis, conviction_date=event_date if kind in {"convicted", "guilty_plea"} and basis == "explicit" else None,
        sentence_date=event_date if kind == "sentenced" and basis == "explicit" else None,
        sentence=sentence[0] if sentence else None, agency=agency[1] if agency else None,
        original_incident_date=parse_date(incident[1], published) if incident else None,
        sources=[SourceReference(url=canonical_url(article.url), title=article.title, kind="discovery",
                                 published_at=article.published_at, retrieved_at=article.retrieved_at,
                                 source_type=article.source_type, note=f"Date basis: {basis}; content: {article.content_kind}")],
        created_at=article.retrieved_at, updated_at=article.retrieved_at,
        first_seen=article.retrieved_at, last_checked=article.retrieved_at,
        needs_review=bool(notes), discovery_notes=notes,
    )
    return normalize_candidate(case), None


def ingest_results(rows: list[dict], store, *, as_of: date, lookback_days: int = 90, limit: int = 10) -> dict:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if not isinstance(rows, list):
        raise ValueError("input must be a JSON array of article/results")
    report = {"status": "discovery_complete", "as_of": str(as_of), "lookback_days": lookback_days,
              "input_results": len(rows), "processed_results": 0, "discovered": 0, "created": 0,
              "merged": 0, "remaining_after_deduplication": 0, "case_ids": [], "problems": []}
    for row in rows:
        if report["discovered"] >= limit:
            break
        report["processed_results"] += 1
        try:
            article = ArticleResult.from_dict(row)
            candidate, reason = extract_candidate(article, as_of=as_of, lookback_days=lookback_days)
        except (ValueError, TypeError) as exc:
            report["problems"].append({"url": row.get("url") if isinstance(row, dict) else None, "reason": str(exc)})
            continue
        if candidate is None:
            report["problems"].append({"url": article.url, "reason": reason})
            continue
        canonical, merged = store.ingest(candidate)
        report["discovered"] += 1
        report["merged" if merged else "created"] += 1
        if canonical.case_id not in report["case_ids"]:
            report["case_ids"].append(canonical.case_id)
    report["remaining_after_deduplication"] = len(report["case_ids"])
    report["unprocessed_results"] = len(rows) - report["processed_results"]
    report["stored_total"] = store.count()
    return report
