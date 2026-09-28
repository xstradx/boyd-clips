"""Conservative normalization and evidence-based case identity matching."""

from dataclasses import replace
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import CandidateCase, SourceReference, _timestamp


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip()
    return value or None


def identity_text(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", clean_text(value) or "").casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def normalize_name(value: str | None) -> str | None:
    value = clean_text(value)
    if not value:
        return None
    value = re.sub(r"^(?:Mr\.?|Mrs\.?|Ms\.?|Dr\.?)\s+", "", value, flags=re.I)
    parts = [part.strip() for part in value.split(",")]
    if len(parts) == 2 and parts[1].lower().strip(".") not in {"jr", "sr", "ii", "iii", "iv"}:
        value = f"{parts[1]} {parts[0]}"
    value = re.sub(r",\s*(Jr\.?|Sr\.?|II|III|IV)$", r" \1", value, flags=re.I)
    return clean_text(value)


def normalize_county(value: str | None) -> str | None:
    value = clean_text(value)
    if value:
        value = re.sub(r"\s*,?\s*(?:Texas|TX)$", "", value, flags=re.I)
        value = re.sub(r"\s+County$", "", value, flags=re.I)
    return clean_text(value)


def normalize_case_number(value: str | None) -> str | None:
    value = clean_text(value)
    return re.sub(r"[^A-Z0-9]", "", value.upper()) or None if value else None


def canonical_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise ValueError("source must have a public HTTP(S) URL without credentials")
    host = parsed.hostname.lower()
    port = parsed.port
    if port and (parsed.scheme, port) not in {("http", 80), ("https", 443)}:
        host += f":{port}"
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}]
    return urlunsplit((parsed.scheme, host, parsed.path.rstrip("/") or "/", urlencode(sorted(query)), ""))


def merge_sources(sources: list[SourceReference]) -> list[SourceReference]:
    merged: dict[str, SourceReference] = {}
    for source in sources:
        url = canonical_url(source.url)
        previous = merged.get(url)
        if previous is None or _timestamp(source.retrieved_at) >= _timestamp(previous.retrieved_at):
            merged[url] = replace(source, url=url, published_at=source.published_at or (previous.published_at if previous else None))
    return [merged[url] for url in sorted(merged)]


def normalize_candidate(case: CandidateCase) -> CandidateCase:
    return replace(case, defendant_name=normalize_name(case.defendant_name), county=normalize_county(case.county),
                   city=clean_text(case.city), crime=clean_text(case.crime), agency=clean_text(case.agency),
                   case_number=normalize_case_number(case.case_number), sentence=clean_text(case.sentence),
                   sources=merge_sources(case.sources))


def match_strength(left: CandidateCase, right: CandidateCase) -> int:
    """3: case number+jurisdiction; 2: same article; 1: corroborating event identity.

    Hard contradictions veto every route. Names alone never merge. Different
    co-defendants in the same article or docket remain distinct candidates.
    """
    left, right = normalize_candidate(left), normalize_candidate(right)
    for field in ("defendant_name", "county", "case_number", "original_incident_date"):
        a, b = getattr(left, field), getattr(right, field)
        if a and b and identity_text(a) != identity_text(b):
            return 0
    same_name = bool(left.defendant_name and right.defendant_name and
                     identity_text(left.defendant_name) == identity_text(right.defendant_name))
    same_county = bool(left.county and right.county and identity_text(left.county) == identity_text(right.county))
    same_court = bool(left.court and right.court and identity_text(left.court) == identity_text(right.court))
    if same_name and left.case_number and left.case_number == right.case_number and (same_county or same_court):
        return 3
    shared_url = {s.url for s in left.sources} & {s.url for s in right.sources}
    if shared_url and same_name:
        return 2
    if not same_name or not same_county:
        return 0
    if left.original_incident_date and left.original_incident_date == right.original_incident_date:
        return 1
    same_crime = bool(left.crime and right.crime and identity_text(left.crime) == identity_text(right.crime))
    if same_crime and left.development_date_basis == right.development_date_basis == "explicit":
        for field in ("conviction_date", "sentence_date"):
            if getattr(left, field) and getattr(left, field) == getattr(right, field):
                return 1
    return 0


def merge_candidates(existing: CandidateCase, incoming: CandidateCase) -> CandidateCase:
    if not match_strength(existing, incoming):
        raise ValueError("insufficient evidence to merge candidates")
    existing, incoming = normalize_candidate(existing), normalize_candidate(incoming)
    notes = list(dict.fromkeys(existing.discovery_notes + incoming.discovery_notes))
    updates = {}
    fields = ("defendant_name", "county", "city", "court", "case_number", "crime", "original_incident_date",
              "conviction_date", "sentence_date", "sentence", "agency", "interest_summary", "disposition")
    for field in fields:
        old, new = getattr(existing, field), getattr(incoming, field)
        if old is None and new is not None:
            updates[field] = new
        elif old and new and identity_text(old) != identity_text(new):
            notes.append(f"Conflicting {field}: retained {old!r}; other source reports {new!r}.")
    if existing.research is None and incoming.conclusion_date and (not existing.conclusion_date or incoming.conclusion_date > existing.conclusion_date):
        updates.update(conclusion_date=incoming.conclusion_date, development_kind=incoming.development_kind,
                       development_date_basis=incoming.development_date_basis, case_status="concluded")
    elif incoming.conclusion_date == existing.conclusion_date and incoming.development_date_basis == "explicit":
        updates["development_date_basis"] = "explicit"
    return replace(existing, **updates, sources=merge_sources(existing.sources + incoming.sources),
                   charges=list(dict.fromkeys(existing.charges + incoming.charges)),
                   first_seen=min((existing.first_seen, incoming.first_seen), key=_timestamp),
                   last_checked=max((existing.last_checked, incoming.last_checked), key=_timestamp),
                   updated_at=max((existing.updated_at, incoming.updated_at), key=_timestamp),
                   needs_review=existing.needs_review or incoming.needs_review or any(n.startswith("Conflicting") for n in notes),
                   discovery_notes=list(dict.fromkeys(notes)))
