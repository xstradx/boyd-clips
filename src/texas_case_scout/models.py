"""JSON-compatible candidate records. Unknown facts stay unknown.

Case IDs are opaque UUIDs; source-backed identity resolution lives in normalize.
Research and dated availability reviews retain evidence without downstream scores.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from . import SCHEMA_VERSION, SYSTEM_VERSION


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, name: str, *, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")


def _timestamp(value: str) -> datetime:
    _text(value, "timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return parsed


@dataclass(frozen=True)
class SourceReference:
    url: str
    title: str
    kind: str = "discovery"
    retrieved_at: str = field(default_factory=utc_now)
    note: str | None = None
    published_at: str | None = None
    source_type: str = "unknown"

    def __post_init__(self) -> None:
        _text(self.url, "source.url")
        parsed = urlsplit(self.url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("source.url must be an absolute HTTP(S) URL")
        _text(self.title, "source.title")
        _text(self.note, "source.note", optional=True)
        if self.kind not in {"discovery", "disposition", "arrest", "footage", "youtube"}:
            raise ValueError("unknown source kind")
        _timestamp(self.retrieved_at)
        if self.published_at is not None:
            date.fromisoformat(self.published_at)
        if self.source_type not in {"unknown", "news", "government", "court"}:
            raise ValueError("invalid source_type")


@dataclass(frozen=True)
class CandidateCase:
    title: str
    case_id: str = field(default_factory=lambda: str(uuid4()))
    system_version: str = SYSTEM_VERSION
    schema_version: int = SCHEMA_VERSION
    jurisdiction: str = "TX"
    county: str | None = None
    court: str | None = None
    case_number: str | None = None
    defendant_name: str | None = None
    charges: list[str] = field(default_factory=list)
    case_status: str = "unknown"
    conclusion_date: str | None = None
    disposition: str | None = None
    interest_summary: str | None = None
    arrest_date: str | None = None
    arrest_location: str | None = None
    arrest_agencies: list[str] = field(default_factory=list)
    arrest_research_status: str = "not_researched"
    footage_likelihood: str = "unknown"
    online_footage_status: str = "not_checked"
    youtube_saturation_status: str = "not_checked"
    youtube_video_count: int | None = None
    opportunity_score: float | None = None
    scoring_version: str | None = None
    sources: list[SourceReference] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    city: str | None = None
    crime: str | None = None
    original_incident_date: str | None = None
    conviction_date: str | None = None
    sentence_date: str | None = None
    sentence: str | None = None
    agency: str | None = None
    development_kind: str | None = None
    development_date_basis: str | None = None
    first_seen: str | None = None
    last_checked: str | None = None
    needs_review: bool = False
    discovery_notes: list[str] = field(default_factory=list)
    research: dict[str, Any] | None = None
    availability: dict[str, Any] | None = None
    evaluation: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        _text(self.case_id, "case_id")
        if str(UUID(self.case_id)) != self.case_id:
            raise ValueError("case_id must be a canonical UUID")
        if self.system_version != SYSTEM_VERSION or type(self.schema_version) is not int or self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported candidate version")
        if self.jurisdiction != "TX":
            raise ValueError("V1 candidates must have jurisdiction TX")
        _text(self.title, "title")
        for name in ("county", "court", "case_number", "defendant_name", "disposition",
                     "interest_summary", "arrest_location", "scoring_version", "city",
                     "crime", "sentence", "agency"):
            _text(getattr(self, name), name, optional=True)
        for name in ("charges", "arrest_agencies", "discovery_notes"):
            items = getattr(self, name)
            if not isinstance(items, list):
                raise ValueError(f"{name} must be a list")
            for item in items:
                _text(item, name)
        if not isinstance(self.sources, list) or any(not isinstance(s, SourceReference) for s in self.sources):
            raise ValueError("sources must be a list of SourceReference records")
        if self.case_status not in {"unknown", "pending", "concluded"}:
            raise ValueError("invalid case_status")
        for name in ("arrest_date", "conclusion_date", "original_incident_date", "conviction_date", "sentence_date"):
            value = getattr(self, name)
            if value is not None:
                _text(value, name)
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError(f"{name} must use YYYY-MM-DD")
        if self.conclusion_date is not None and self.case_status != "concluded":
            raise ValueError("conclusion_date requires case_status concluded")
        if self.research is not None:
            from .research import validate_report
            validate_report(self.research)
            if self.research["case_id"] != self.case_id or self.research["subject_name"] != self.defendant_name:
                raise ValueError("research identity must match the saved candidate")
        if self.arrest_research_status not in {"not_researched", "reviewed"} or (self.arrest_research_status == "reviewed" and self.research is None):
            raise ValueError("reviewed arrest status requires a research report")
        if self.availability is not None:
            from .availability import validate_availability
            validate_availability(self.availability)
            if (self.research is None or self.availability["case_id"] != self.case_id or
                    self.availability["subject_name"] != self.defendant_name):
                raise ValueError("availability identity must match the researched candidate")
        online_status = "reviewed" if self.availability and self.availability["review_status"] == "CHECKED" else "not_checked"
        # Detailed, dated findings live in availability; this is only a review marker.
        for name, expected in (("footage_likelihood", "unknown"),
                               ("online_footage_status", online_status)):
            if getattr(self, name) != expected:
                raise ValueError(f"{name} must remain {expected} during discovery")
        if self.evaluation is None:
            if self.youtube_saturation_status != "not_checked" or any(value is not None for value in (
                    self.youtube_video_count, self.opportunity_score, self.scoring_version)):
                raise ValueError("YouTube counts and scores must remain null during discovery")
        else:
            from .evaluation import is_current, score_opportunity, validate_evaluation
            validate_evaluation(self.evaluation)
            if self.research is None or self.availability is None or self.evaluation["case_id"] != self.case_id or self.evaluation["subject_name"] != self.defendant_name:
                raise ValueError("evaluation identity must match the researched candidate")
            current = is_current(self)
            result = score_opportunity(self, self.evaluation)
            # These are computed caches, never caller-supplied scores. Stale evidence
            # remains in the historical review but cannot retain a current score.
            object.__setattr__(self, "youtube_saturation_status", ("reviewed" if result["saturation"]["search_complete"] else "partial") if current else "stale")
            object.__setattr__(self, "youtube_video_count", result["saturation"]["video_count"] if current else None)
            object.__setattr__(self, "opportunity_score", result["score"] if current else None)
            object.__setattr__(self, "scoring_version", result["version"] if current else None)
        if _timestamp(self.updated_at) < _timestamp(self.created_at):
            raise ValueError("updated_at cannot precede created_at")
        if self.development_kind not in {None, "sentenced", "convicted", "guilty_plea"}:
            raise ValueError("invalid development_kind")
        if self.development_date_basis not in {None, "explicit", "publication_proxy"}:
            raise ValueError("invalid development_date_basis")
        if type(self.needs_review) is not bool:
            raise ValueError("needs_review must be boolean")
        object.__setattr__(self, "first_seen", self.first_seen or self.created_at)
        object.__setattr__(self, "last_checked", self.last_checked or self.updated_at)
        if _timestamp(self.last_checked) < _timestamp(self.first_seen):
            raise ValueError("last_checked cannot precede first_seen")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CandidateCase:
        if not isinstance(data, dict):
            raise ValueError("candidate must be a JSON object")
        values = dict(data)
        sources = values.get("sources", [])
        if not isinstance(sources, list) or any(not isinstance(s, dict) for s in sources):
            raise ValueError("sources must be an array of objects")
        try:
            values["sources"] = [SourceReference(**source) for source in sources]
            return cls(**values)
        except TypeError as exc:
            raise ValueError(f"invalid candidate fields: {exc}") from exc
