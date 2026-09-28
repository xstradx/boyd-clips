"""Independent, versioned SQLite persistence; no Boyd tables or migrations."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

from . import SCHEMA_VERSION, SYSTEM_VERSION
from .models import CandidateCase, SourceReference, _timestamp

APPLICATION_ID = 0x54534331  # TSC1, identifies our database before any schema writes.

CREATE_CANDIDATES = """
CREATE TABLE candidates (
    case_id TEXT PRIMARY KEY NOT NULL,
    system_version TEXT NOT NULL CHECK (system_version = 'TEXAS_CASE_SCOUT_V1'),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    jurisdiction TEXT NOT NULL CHECK (jurisdiction = 'TX'),
    case_status TEXT NOT NULL CHECK (case_status IN ('unknown', 'pending', 'concluded')),
    conclusion_date TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload TEXT NOT NULL CHECK (json_valid(payload))
)
"""


class StoreError(RuntimeError):
    pass


class CandidateStore:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.database_path)
        self._conn.row_factory = sqlite3.Row
        try:
            self._initialize()
        except Exception:
            self._conn.close()
            raise

    def _initialize(self) -> None:
        # Serialize first-open checks so two processes cannot initialize over
        # one another. Refuse foreign/newer databases before any schema write.
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            app_id = self._conn.execute("PRAGMA application_id").fetchone()[0]
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            objects = self._conn.execute(
                "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            tables = {row["name"] for row in objects if row["type"] == "table"}
            if app_id == 0 and version == 0 and not objects:
                self._conn.execute(CREATE_CANDIDATES)
                self._conn.execute("CREATE INDEX idx_candidates_status ON candidates(case_status, conclusion_date)")
                self._conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif app_id != APPLICATION_ID or version != SCHEMA_VERSION or tables != {"candidates"}:
                raise StoreError("not a supported TEXAS_CASE_SCOUT_V1 database; no migration performed")

    def __enter__(self) -> CandidateStore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def save(self, candidate: CandidateCase) -> None:
        # Revalidate at the persistence boundary, including mutable nested lists.
        candidate = CandidateCase.from_dict(candidate.to_dict())
        with self._conn:
            self._write(candidate)

    def _write(self, candidate: CandidateCase) -> None:
        payload = json.dumps(candidate.to_dict(), ensure_ascii=False, allow_nan=False)
        existing = self._conn.execute(
            "SELECT created_at FROM candidates WHERE case_id = ?", (candidate.case_id,)
        ).fetchone()
        if existing and existing["created_at"] != candidate.created_at:
            raise StoreError("created_at is immutable for an existing case")
        self._conn.execute(
            "INSERT INTO candidates (case_id, system_version, schema_version, jurisdiction, "
            "case_status, conclusion_date, created_at, updated_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(case_id) DO UPDATE SET case_status=excluded.case_status, "
            "conclusion_date=excluded.conclusion_date, updated_at=excluded.updated_at, payload=excluded.payload",
            (candidate.case_id, SYSTEM_VERSION, SCHEMA_VERSION, candidate.jurisdiction,
             candidate.case_status, candidate.conclusion_date, candidate.created_at, candidate.updated_at, payload),
        )

    def ingest(self, candidate: CandidateCase) -> tuple[CandidateCase, bool]:
        """Match and save under one writer transaction; names alone never merge."""
        from .normalize import match_strength, merge_candidates, normalize_candidate
        candidate = normalize_candidate(CandidateCase.from_dict(candidate.to_dict()))
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            matches = []
            for row in self._conn.execute("SELECT payload FROM candidates"):
                existing = CandidateCase.from_dict(json.loads(row["payload"]))
                strength = match_strength(existing, candidate)
                if strength:
                    matches.append((strength, existing))
            strongest = max((strength for strength, _ in matches), default=0)
            choices = [existing for strength, existing in matches if strength == strongest]
            merged = len(choices) == 1
            if merged:
                candidate = merge_candidates(choices[0], candidate)
            elif len(choices) > 1:
                candidate = replace(candidate, needs_review=True, discovery_notes=candidate.discovery_notes +
                                    ["Ambiguous identity matches; retained separately for review."])
            if not merged and self.get(candidate.case_id) is not None:
                raise StoreError("candidate ID already exists without matching identity")
            self._write(candidate)
        return candidate, merged

    def get(self, case_id: str) -> CandidateCase | None:
        row = self._conn.execute("SELECT payload FROM candidates WHERE case_id = ?", (case_id,)).fetchone()
        return CandidateCase.from_dict(json.loads(row["payload"])) if row else None

    def save_research_batch(self, reports: list[dict]) -> list[CandidateCase]:
        """Atomic, bounded update of existing candidates; never creates cases."""
        from .research import validate_report
        from .normalize import merge_sources
        if not isinstance(reports, list) or not 1 <= len(reports) <= 10:
            raise ValueError("research batch must contain 1 to 10 reports")
        ids = set()
        for report in reports:
            validate_report(report)
            if report["case_id"] in ids:
                raise ValueError("duplicate research case_id in batch")
            ids.add(report["case_id"])
        saved = []
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            for report in reports:
                case = self.get(report["case_id"])
                if case is None:
                    raise StoreError("research requires an existing candidate")
                if _timestamp(report["checked_at"]) < _timestamp(case.last_checked):
                    raise ValueError("research cannot replace a newer check")
                changes = {}
                if report["status"] == "ACTIVE_PROSECUTION":
                    changes.update(case_status="pending", conclusion_date=None)
                elif report["conclusion"]["stage"] in {"SENTENCED", "CONVICTED"}:
                    changes.update(case_status="concluded")
                updated = replace(case, **changes, research=report, arrest_research_status="reviewed",
                    updated_at=report["checked_at"], last_checked=report["checked_at"],
                    sources=merge_sources(case.sources + [SourceReference(**s) for s in report["sources"]]))
                updated = CandidateCase.from_dict(updated.to_dict())
                self._write(updated)
                saved.append(updated)
        return saved

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]

    def save_availability_batch(self, reports: list[dict]) -> list[CandidateCase]:
        """Import dated media evidence atomically against the exact research reviewed."""
        from .availability import research_digest, validate_availability
        from .normalize import merge_sources
        if not isinstance(reports, list) or not 1 <= len(reports) <= 10:
            raise ValueError("availability batch must contain 1 to 10 reports")
        ids = set()
        for report in reports:
            validate_availability(report)
            if report["case_id"] in ids:
                raise ValueError("duplicate availability case_id in batch")
            ids.add(report["case_id"])
        saved = []
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            for report in reports:
                case = self.get(report["case_id"])
                if case is None or case.research is None:
                    raise StoreError("availability requires an existing researched candidate")
                if research_digest(case.research) != report["research_sha256"]:
                    raise ValueError("availability must reference current research")
                if _timestamp(report["checked_at"]) < max(_timestamp(case.last_checked), _timestamp(case.research["checked_at"])):
                    raise ValueError("availability cannot replace a newer check")
                held = report["review_status"] == "HELD_PENDING_SENTENCE"
                if held != (case.research["status"] == "ACTIVE_PROSECUTION"):
                    raise ValueError("pending prosecution must remain held for sentencing")
                updated = replace(case, availability=report, online_footage_status="not_checked" if held else "reviewed",
                    updated_at=report["checked_at"], last_checked=report["checked_at"],
                    sources=merge_sources(case.sources + [SourceReference(**s) for s in report["sources"]]))
                updated = CandidateCase.from_dict(updated.to_dict())
                self._write(updated)
                saved.append(updated)
        return saved

    def list_candidates(self, *, limit: int = 100) -> list[CandidateCase]:
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        rows = self._conn.execute(
            "SELECT payload FROM candidates ORDER BY created_at, case_id LIMIT ?", (limit,)
        )
        return [CandidateCase.from_dict(json.loads(row["payload"])) for row in rows]

    def save_evaluation_batch(self, reports: list[dict]) -> list[CandidateCase]:
        """Validate every review and commit the bounded batch atomically."""
        from .evaluation import evidence_digest, validate_evaluation
        from .availability import is_current
        from .normalize import merge_sources
        if not isinstance(reports, list) or not 1 <= len(reports) <= 10:
            raise ValueError("evaluation batch must contain 1 to 10 reports")
        ids = set()
        for report in reports:
            validate_evaluation(report)
            if report["case_id"] in ids:
                raise ValueError("duplicate evaluation case_id in batch")
            ids.add(report["case_id"])
        saved = []
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            for report in reports:
                case = self.get(report["case_id"])
                if case is None or not is_current(case):
                    raise StoreError("evaluation requires current research and availability")
                if report["evidence_sha256"] != evidence_digest(case):
                    raise ValueError("evaluation must reference current evidence")
                if _timestamp(report["checked_at"]) < _timestamp(case.last_checked):
                    raise ValueError("evaluation cannot replace a newer check")
                updated = replace(case, evaluation=report, updated_at=report["checked_at"], last_checked=report["checked_at"],
                    sources=merge_sources(case.sources + [SourceReference(**s) for s in report["sources"]]))
                updated = CandidateCase.from_dict(updated.to_dict())
                self._write(updated)
                saved.append(updated)
        return saved
