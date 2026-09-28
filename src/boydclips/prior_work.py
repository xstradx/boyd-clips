"""Has this hearing already been made? The one answer for bank, daily, run and produce.

2026-09-28: eWsve0icYUk:2284 was rendered again although a finished Short of
it sat in out/review (2026-05-21_..._2284_short_only, 2026-09-06_..._2284_v2short)
and Nathan had to say "bruh youve already made that short". The checks that
missed it each read ONE record: `Store.story_rendered` only the clips table,
the story ledger only what `tools/story_ledger.py build` had last indexed. This
reads every record, live, each time:

  POSTED          publications table; story-ledger stories marked PUBLISHED
  REJECTED        `boyd reject` rows (ledger table); story-ledger stories that
                  are REJECTED / NEEDS_USER_REEDIT
  ON RECORD       any other story-ledger story no longer selection-eligible
  RENDERED        the clips table (what the pipeline itself rendered)
  SHORT ON DISK   an out/review folder holding a finished short.mp4

A candidate hearing is blocked when its window overlaps a prior's window on
the same stream by more than OVERLAP_S, or when both carry the same real cause
number (a recessed hearing, or the same case on another docket).
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .stories import _norm_cause

OVERLAP_S = 2.0
_REAL_CAUSE = re.compile(r"20\d{2}cr\d")
_FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}_([A-Za-z0-9_-]{11})_(\d+)")
_ORDER = ("POSTED", "REJECTED", "ON RECORD", "RENDERED", "SHORT ON DISK")


def _cause(text: str | None) -> str:
    """A real cause number, normalised ("2023-CR-10327" -> "2023cr10327"); ""
    for "unknown" or prose, which must never make two hearings one story."""
    cause = _norm_cause(text)
    return cause if _REAL_CAUSE.match(cause) else ""


@dataclass(frozen=True)
class Prior:
    kind: str
    video_id: str
    start_s: float
    end_s: float
    cause: str
    evidence: str


def _case_row(conn: sqlite3.Connection, case_key: str) -> tuple[str, float, float, str]:
    video_id, _, start = case_key.rpartition(":")
    try:
        row = conn.execute("SELECT video_id, start_s, end_s, cause_number FROM cases WHERE case_key = ?",
                           (case_key,)).fetchone()
    except sqlite3.OperationalError:          # a store with no cases table yet
        row = None
    if row is not None:
        return row[0], float(row[1]), float(row[2]), _cause(row[3])
    t = float(start or 0)
    return video_id, t, t, ""


def _from_db(conn: sqlite3.Connection) -> list[Prior]:
    out: list[Prior] = []
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "publications" in tables and "clips" in tables:
        for key, url in conn.execute("SELECT c.case_key, p.url FROM publications p "
                                     "JOIN clips c ON c.clip_id = p.clip_id"):
            out.append(Prior("POSTED", *_case_row(conn, key), f"{key} posted {url or ''}".strip()))
    if "ledger" in tables:
        for key, reason in conn.execute("SELECT case_key, reason FROM ledger WHERE decision = 'rejected'"):
            out.append(Prior("REJECTED", *_case_row(conn, key), f"{key} rejected: {reason or ''}".strip()))
    if "clips" in tables:
        for key, kind, path in conn.execute("SELECT case_key, kind, file_path FROM clips"):
            out.append(Prior("RENDERED", *_case_row(conn, key), f"{key} {kind} rendered ({path})"))
    if "stories" in tables and "story_sources" in tables:
        for row in conn.execute(
                "SELECT s.story_id, s.review_state, s.publication_status, s.ineligible_reason,"
                " src.video_id, src.start_s, src.end_s, COALESCE(src.cause_number, s.cause_number)"
                " FROM stories s JOIN story_sources src ON src.story_id = s.story_id"
                " WHERE s.selection_eligible = 0"):
            story, review, published, why, video_id, start, end, cause = row
            kind = ("POSTED" if published == "PUBLISHED" else
                    "REJECTED" if review in ("REJECTED", "NEEDS_USER_REEDIT") else "ON RECORD")
            start = float(start)
            out.append(Prior(kind, video_id, start, float(end) if end is not None else start,
                             _cause(cause), f"story {story} ({review}, {published}): {why or ''}".strip()))
    return out


def _short_window(folder: Path) -> tuple[float, float] | None:
    """The source seconds the finished Short was cut from, or the hearing it came from."""
    try:
        plan = json.loads((folder / "short_plan.json").read_text(encoding="utf-8"))
        segs = [(float(a), float(b)) for a, b in plan.get("segments") or []]
        if segs:
            return min(a for a, _ in segs), max(b for _, b in segs)
    except (OSError, ValueError, TypeError):
        pass
    for path in sorted(folder.glob("manifest*.json")):
        try:
            case = json.loads(path.read_text(encoding="utf-8")).get("case") or {}
            return float(case["start_s"]), float(case["end_s"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return None


def _from_review(conn: sqlite3.Connection, review_root: Path | None) -> list[Prior]:
    out: list[Prior] = []
    if review_root is None or not Path(review_root).is_dir():
        return out
    for folder in sorted(Path(review_root).iterdir()):
        m = _FOLDER.match(folder.name)
        if not m or not (folder / "short.mp4").is_file():
            continue
        video_id, start = m.group(1), m.group(2)
        _vid, a, b, cause = _case_row(conn, f"{video_id}:{start}")
        window = _short_window(folder)
        if window is None or (b > a and min(window[1], b) - max(window[0], a) <= 0):
            window = (a, b)           # a clip-relative or foreign plan: trust the hearing row
        out.append(Prior("SHORT ON DISK", video_id, window[0], window[1], cause,
                         f"finished Short in out/review/{folder.name}"))
    return out


class PriorWork:
    """Everything already made, read once; `block` answers per candidate."""

    def __init__(self, conn: sqlite3.Connection, review_root: Path | None):
        priors = _from_db(conn) + _from_review(conn, review_root)
        self.priors = sorted(priors, key=lambda p: _ORDER.index(p.kind))

    def block(self, video_id: str, start_s: float, end_s: float,
              cause_number: str | None = None) -> str | None:
        """The reason this hearing may not be made again, or None."""
        cause = _cause(cause_number)
        for p in self.priors:
            overlap = min(float(end_s), p.end_s) - max(float(start_s), p.start_s)
            same_window = p.video_id == video_id and (
                overlap > OVERLAP_S or (p.start_s == p.end_s and start_s <= p.start_s <= end_s))
            if same_window or (cause and cause == p.cause):
                return f"{p.kind} - {p.evidence}"
        return None
