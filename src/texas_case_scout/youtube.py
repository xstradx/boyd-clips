"""Bounded, metadata-only YouTube collection. Results require identity review."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

from .models import utc_now


def video_id(url: str) -> str:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("invalid YouTube URL")
    if host == "youtu.be":
        value = parsed.path.strip("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        value = parse_qs(parsed.query).get("v", [""])[0] if parsed.path == "/watch" else ""
        if parsed.path.startswith(("/shorts/", "/embed/")):
            value = parsed.path.split("/")[2]
    else:
        value = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        raise ValueError("expected a YouTube video URL, not a channel/search URL")
    return value


def generate_queries(case) -> list[str]:
    if not case.research or case.research["status"] == "ACTIVE_PROSECUTION":
        raise ValueError("YouTube review requires a researched, non-pending candidate")
    name = case.defendant_name
    place = case.city or case.county or "Texas"
    agency = case.agency or "police"
    return [name, f"{name} arrest bodycam interrogation",
            f"{place} {agency} {case.original_incident_date or ''} {case.crime or 'murder'} police video".strip()]


def collect(query: str, *, limit: int = 7, detail: bool = False) -> dict:
    """No media, cookies, browser, paid API, credentials or Boyd imports.

    Search dates stay null: relative dates from flat search are not exact dates.
    Detail mode reads public watch-page metadata for one previously reviewed URL.
    """
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        raise ValueError("invalid query")
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("YouTube limit must be 1 to 10")
    target = f"https://www.youtube.com/watch?v={video_id(query)}" if detail else f"ytsearch{limit}:{query}"
    args = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--skip-download",
            "--dump-single-json", "--no-warnings", "--socket-timeout", "12", "--retries", "0"]
    if not detail:
        args.append("--flat-playlist")
    stamp = utc_now()
    try:
        run = subprocess.run(args + [target], capture_output=True, text=True, encoding="utf-8", timeout=45)
        if run.returncode:
            return dict(query=query, checked_at=stamp, success=False, entries=[], error=run.stderr[-1200:])
        raw = json.loads(run.stdout)
        rows = [raw] if detail else raw.get("entries", [])
        entries = []
        for row in rows:
            if not row:
                continue
            item = {key: row.get(key) for key in ("id", "title", "channel", "channel_id", "view_count", "duration", "description")}
            item["url"] = f"https://www.youtube.com/watch?v={row['id']}"
            item["upload_date"] = row.get("upload_date") if detail else None
            entries.append(item)
        return dict(query=query, checked_at=stamp, success=True, entries=entries, error=None)
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError) as exc:
        return dict(query=query, checked_at=stamp, success=False, entries=[], error=str(exc))
