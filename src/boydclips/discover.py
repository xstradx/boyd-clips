"""Stage 0 — find new docket streams on the court's channel.

Deliberately cheap: this touches metadata only. No video, no captions. The
expensive stages downstream only ever see dockets that survive this filter.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

log = logging.getLogger("boydclips")

MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

# Titles look like:
#   "TUES., AUG 4, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/MORNING DOCKET"
_DATE_RE = re.compile(
    r"\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEPT|SEP|OCT|NOV|DEC)[A-Z.]*\s+(\d{1,2})\s*,?\s*(\d{4})",
    re.IGNORECASE,
)
# The session is the time-of-day word in the title's last "/" part. The clerk
# abbreviates freely - "MORNING DOCKET", "MORN DOC & JURY", "AFT DOC & JURY
# TRIAL", "AFTER DOC", a bare "AFTERNOON" - so the word is matched on its own,
# not only when "DOCKET" follows it. That stricter rule returned "unknown" for
# every jury-trial title on the channel (2026-09-21..25).
_TIME_OF_DAY = (
    ("morning", re.compile(r"\bMORN\w*", re.IGNORECASE)),
    ("afternoon", re.compile(r"\bAFT(?:ER)?\w*", re.IGNORECASE)),
    ("evening", re.compile(r"\bEVEN\w*", re.IGNORECASE)),
)
_DOCKET_RE = re.compile(r"\bDOC(?:K|KET)?\b", re.IGNORECASE)
_JURY_RE = re.compile(r"\bJURY\b", re.IGNORECASE)
# "STATE VS CORTEZ PART 2", "STATE V. CORTEZ", "STATE CORTEZ PART 1" (the clerk
# drops the VS): the named defendant of a trial, captured so the parts of one
# trial can be tied together across a listing.
_TRIAL_RE = re.compile(
    r"\bSTATE\s+(?:VS?\.?\s+|V\.\s*)?"
    r"([A-Z][A-Z'\-]+(?:\s+[A-Z][A-Z'\-]+)*?)(?=\s+(?:PART|PT)\b|\s*$)",
    re.IGNORECASE,
)

# Chronological, for sorting same-day sessions. "jury" and "trial" are
# streams with no time-of-day word at all (a jury-trial day on its own).
SESSION_ORDER = {"morning": 0, "afternoon": 1, "evening": 2,
                 "jury": 3, "trial": 3, "unknown": 4}

# What a stream holds, from its title. SPEC §2 "Always drop": jury trials
# (closed-room Zoom audio). A stream that is ONLY a jury trial is dropped at
# discovery; a docket that also carries a jury trial is kept (its docket half
# is ordinary clip material) and flagged so every later stage can see it.
STREAM_DOCKET = "docket"
STREAM_DOCKET_AND_JURY = "docket_and_jury"
STREAM_JURY_TRIAL = "jury_trial"
STREAM_TRIAL = "trial"            # a trial part whose title does not say jury
STREAM_UNKNOWN = "unknown"

# Docket statuses (state.Store) that mean analysis reached a verdict on the
# stream. "complete" and "no_eligible_cases" are terminal; "analyzed" leaves
# its cases in the bank, where run_daily() already offers them. None of these
# is listed again, and the newest of them is the backlog floor.
WORKED_STATUSES = frozenset({"analyzed", "complete", "no_eligible_cases"})
TERMINAL_STATUSES = frozenset({"complete", "no_eligible_cases"})

# YouTube live_status values for a stream that has not finished publishing:
# captions are incomplete until the VOD is processed.
_NOT_FINISHED_LIVE = frozenset({"is_live", "is_upcoming", "post_live"})

# The judge a docket belongs to, carried on the docket itself so a stream from
# another court can never be silently worked as a Boyd hearing downstream.
# These mirror config/judges.yaml (primary profile stephanie_boyd); the registry
# stays the authority, this is only the default for the existing Boyd path.
DEFAULT_JUDGE_ID = "stephanie_boyd"
DEFAULT_JUDGE_NAME = "Judge Stephanie Boyd"


@dataclass
class Docket:
    video_id: str
    title: str
    duration_s: float
    docket_date: str  # ISO yyyy-mm-dd, or "" when unparseable
    session: str      # morning | afternoon | evening | jury | trial | unknown
    # Added after the fact, so every existing positional construction still
    # works and still means Judge Boyd.
    judge_id: str = DEFAULT_JUDGE_ID
    judge_name: str = DEFAULT_JUDGE_NAME
    # What the stream holds (see STREAM_*), and YouTube's live_status when the
    # listing carried it ("" when it did not).
    stream_kind: str = ""
    live_status: str = ""

    def __post_init__(self) -> None:
        if not self.stream_kind:
            self.stream_kind = classify_stream(self.title)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"

    @property
    def has_jury_trial(self) -> bool:
        return self.stream_kind in (STREAM_DOCKET_AND_JURY, STREAM_JURY_TRIAL)


def parse_docket_date(title: str) -> str:
    m = _DATE_RE.search(title)
    if not m:
        return ""
    month = MONTHS.get(m.group(1).upper().rstrip("."), 0)
    if not month:
        return ""
    try:
        return date(int(m.group(3)), month, int(m.group(2))).isoformat()
    except ValueError:
        return ""


def fetch_upload_date(video_id: str) -> str:
    """The video's own upload date, as a fallback when the title has no usable one.

    847 of the channel's 1,750 streams - nearly half - have a title this module
    cannot parse, and they are not junk. 344 are titled only "Judge Boyd's Zoom
    Meeting" yet run two to six hours, spanning 2022 to 2026. The other 503 are
    ordinary dockets whose titles carry a typo: "FEB 225, 2026", "TUE, FEB 17.
    2026", or "THURS. AUG. 13" with no year at all.

    Those 503 are current, so a strict title parser silently drops real dockets
    from the daily run whenever the clerk mistypes. Chasing each typo variant
    with more regex would be a losing game; asking YouTube what day the thing
    was published is one code path and is always right.

    Costs one metadata request per undated video, so callers resolve lazily
    rather than for every docket. Returns "" if it cannot be determined.
    """
    try:
        out = _run_ytdlp(
            ["--skip-download", "--print", "%(upload_date)s",
             f"https://www.youtube.com/watch?v={video_id}"],
            timeout=90,
        ).strip()
    except Exception:
        return ""
    if len(out) != 8 or not out.isdigit():
        return ""
    try:
        return date(int(out[:4]), int(out[4:6]), int(out[6:])).isoformat()
    except ValueError:
        return ""

def _session_part(title: str) -> str:
    """The part of the title that names the session: after the last "/".

    "FRI., SEPT 25, 2026/JUDGE STEPHANIE BOYD/187TH DIST COURT/MORN DOC & JURY:
    STATE VS CORTEZ PART 4" -> "MORN DOC & JURY: STATE VS CORTEZ PART 4". A title
    with no "/" is read whole.
    """
    return title.rsplit("/", 1)[-1] if "/" in title else title


def trial_name(title: str) -> str:
    """The defendant a trial stream names ("CORTEZ"), or "" for none."""
    m = _TRIAL_RE.search(_session_part(title))
    return " ".join(m.group(1).upper().split()) if m else ""


def classify_stream(title: str) -> str:
    """What the stream holds, from its title alone (see STREAM_*)."""
    part = _session_part(title)
    docket = bool(_DOCKET_RE.search(part))
    jury = bool(_JURY_RE.search(part))
    trial = bool(trial_name(title))
    if jury:
        return STREAM_DOCKET_AND_JURY if docket else STREAM_JURY_TRIAL
    if trial:
        # "AFTERNOON DOCKET & STATE VS CORTEZ PART 4": a docket and a trial
        # part. Whether that trial has a jury is decided across the listing
        # (link_trial_parts); on its own the title does not say.
        return STREAM_DOCKET if docket else STREAM_TRIAL
    if docket or any(rx.search(part) for _, rx in _TIME_OF_DAY):
        return STREAM_DOCKET
    return STREAM_UNKNOWN


def parse_session(title: str) -> str:
    """Time of day of the stream, or "jury" / "trial" for a trial-only stream
    that names no time of day. "unknown" only when the title says neither."""
    part = _session_part(title)
    for session, rx in _TIME_OF_DAY:
        if rx.search(part):
            return session
    kind = classify_stream(title)
    if kind == STREAM_JURY_TRIAL:
        return "jury"
    if kind == STREAM_TRIAL:
        return "trial"
    return "unknown"


def link_trial_parts(dockets: list[Docket]) -> list[Docket]:
    """Mark every part of a jury trial as one, using the whole listing.

    The clerk labels most parts of a trial "JURY" and some not at all:
    2026-09-23 "STATE VS CORTEZ PART 3" and 2026-09-24 "AFTERNOON DOCKET & STATE
    VS CORTEZ PART 4" sit between parts titled "JURY: STATE VS CORTEZ". A trial
    part whose defendant appears in a JURY-labelled title of the same listing is
    that jury trial. A trial nobody labelled "JURY" is left as it is: SPEC drops
    jury trials, not every trial.
    """
    jury_names = {trial_name(d.title) for d in dockets
                  if _JURY_RE.search(_session_part(d.title)) and trial_name(d.title)}
    for d in dockets:
        name = trial_name(d.title)
        if not name or name not in jury_names:
            continue
        if d.stream_kind == STREAM_TRIAL:
            d.stream_kind = STREAM_JURY_TRIAL
            if d.session == "trial":
                d.session = "jury"
        elif d.stream_kind == STREAM_DOCKET:
            d.stream_kind = STREAM_DOCKET_AND_JURY
    return dockets


# ------------------------------------------------------------------ yt-dlp
#
# Two yt-dlp installs sat on this machine's PATH (miniconda 2026.08.19,
# Python312 2026.08.04) and a third beside the pipeline's own interpreter, so
# which one a bare "yt-dlp" ran depended on the PATH of whoever started the
# process - Task Scheduler or an interactive shell. The binary is resolved once,
# explicitly, and logged with its version.

_ytdlp_configured: str | None = None
_ytdlp_resolved: str | None = None
_ytdlp_logged = False


def _interpreter_ytdlp() -> Path | None:
    """The yt-dlp installed beside the running Python interpreter, if any."""
    scripts = sysconfig.get_path("scripts")
    if not scripts:
        return None
    for name in ("yt-dlp.exe", "yt-dlp"):
        candidate = Path(scripts) / name
        if candidate.is_file():
            return candidate
    return None


def resolve_ytdlp(configured: str | None = None) -> str:
    """Absolute path of the yt-dlp binary this process uses.

    Order: an explicit configured path (source.yt_dlp; must exist - a named
    binary that is missing is an error, not a reason to pick another one) ->
    the yt-dlp beside the running interpreter -> the first on PATH.
    """
    if configured:
        path = Path(configured).expanduser()
        if not path.is_file():
            raise RuntimeError(
                f"source.yt_dlp names {configured!r}, which does not exist; fix the "
                "path in config/pipeline.yaml or set it to \"\" to use the interpreter's own")
        return str(path.resolve())
    own = _interpreter_ytdlp()
    if own is not None:
        return str(own.resolve())
    found = shutil.which("yt-dlp")
    if found:
        return str(Path(found).resolve())
    raise RuntimeError("yt-dlp is not installed beside this interpreter or on PATH")


def configure_ytdlp(configured: str | None, *, pin_path: bool = True) -> str:
    """Fix the yt-dlp binary for this process and log which one it is.

    With `pin_path`, its directory also goes to the front of PATH, so modules
    that still call a bare "yt-dlp" (render.download_section, oncamera) run the
    same binary as discovery and captions do.
    """
    global _ytdlp_configured, _ytdlp_resolved, _ytdlp_logged
    _ytdlp_configured = configured or None
    _ytdlp_resolved = None          # a failed resolve must not leave an older binary in place
    _ytdlp_resolved = resolve_ytdlp(_ytdlp_configured)
    _ytdlp_logged = False
    if pin_path:
        folder = str(Path(_ytdlp_resolved).parent)
        bare = shutil.which("yt-dlp")
        if not bare or Path(bare).resolve() != Path(_ytdlp_resolved):
            os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
            log.info("yt-dlp: PATH pinned to %s (a bare 'yt-dlp' was %s)", folder, bare or "not found")
    log.info("yt-dlp: using %s (%s)", _ytdlp_resolved,
             "source.yt_dlp" if _ytdlp_configured else "interpreter/PATH lookup")
    return _ytdlp_resolved


def ytdlp_binary() -> str:
    """The resolved binary; resolves (without pinning PATH) on first use."""
    global _ytdlp_resolved, _ytdlp_logged
    if _ytdlp_resolved is None:
        _ytdlp_resolved = resolve_ytdlp(_ytdlp_configured)
    if not _ytdlp_logged:
        _ytdlp_logged = True
        try:
            version = subprocess.run([_ytdlp_resolved, "--version"], capture_output=True,
                                     text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError) as exc:
            version = f"version unreadable: {exc}"
        log.info("yt-dlp: %s version %s", _ytdlp_resolved, version or "?")
    return _ytdlp_resolved


def _run_ytdlp(args: list[str], timeout: int = 300) -> str:
    proc = subprocess.run(
        [ytdlp_binary(), "--no-warnings", "--ignore-config", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp failed ({proc.returncode}): {proc.stderr.strip()[:500]}")
    return proc.stdout


def list_recent(
    channel_url: str,
    depth: int,
    judge_id: str = DEFAULT_JUDGE_ID,
    judge_name: str = DEFAULT_JUDGE_NAME,
) -> list[Docket]:
    """List the most recent streams. Uses --flat-playlist: one request, no
    per-video extraction, so this stays fast even at depth 50.

    Every returned docket is stamped with the judge whose channel was listed.
    The defaults keep this call byte-identical for the Boyd path: an existing
    caller passes a channel and a depth and still gets Boyd dockets.
    """
    out = _run_ytdlp(
        [
            "--flat-playlist",
            "--playlist-end", str(depth),
            "--print", "%(id)s\t%(title)s\t%(duration)s\t%(live_status)s",
            channel_url,
        ]
    )
    return parse_listing(out, judge_id=judge_id, judge_name=judge_name)


def parse_listing(
    out: str,
    judge_id: str = DEFAULT_JUDGE_ID,
    judge_name: str = DEFAULT_JUDGE_NAME,
) -> list[Docket]:
    """Parse the tab-separated listing: id, title, duration[, live_status].

    Kept apart from the network call so a recorded listing can be replayed in
    tests. Rows keep the listing's order (newest first).
    """
    dockets: list[Docket] = []
    seen: set[str] = set()
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) not in (3, 4):
            continue
        vid, title, dur = parts[:3]
        live = parts[3].strip() if len(parts) == 4 else ""
        if not vid or vid in seen:
            continue
        seen.add(vid)
        try:
            duration = float(dur)
        except ValueError:
            duration = 0.0
        dockets.append(
            Docket(
                video_id=vid,
                title=title,
                duration_s=duration,
                docket_date=parse_docket_date(title),
                session=parse_session(title),
                judge_id=judge_id,
                judge_name=judge_name,
                live_status="" if live in ("", "NA", "None") else live,
            )
        )
    return link_trial_parts(dockets)


# ------------------------------------------------------------------ backlog


@dataclass
class DiscoveryPlan:
    """Which listed streams go on to analysis, and why every other one does not.

    `floor_date` is the newest docket the store has already analysed; every
    unanalysed stream from that day on is backlog. Nothing is dropped without a
    reason in `skipped`.
    """
    listed: int
    floor_date: str
    kept: list[Docket] = field(default_factory=list)
    skipped: list[tuple[Docket, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def report(self) -> list[str]:
        lines = [f"discover: {self.listed} listed, {len(self.kept)} kept, "
                 f"{len(self.skipped)} skipped; backlog floor "
                 f"{self.floor_date or 'none (no analysed docket in the store)'}"]
        for d in self.kept:
            flag = ""
            if d.stream_kind == STREAM_DOCKET_AND_JURY:
                flag = " [FLAG: docket + jury trial; the jury part is not clip material]"
            elif d.stream_kind == STREAM_TRIAL:
                flag = " [FLAG: trial part, not labelled jury]"
            lines.append(f"  keep  {d.video_id} {d.docket_date or 'undated'} "
                         f"{d.session:9s} {d.title[:70]}{flag}")
        for d, why in self.skipped:
            lines.append(f"  skip  {d.video_id} {d.docket_date or 'undated'} "
                         f"{d.session:9s} {why} | {d.title[:60]}")
        lines.extend(f"  note  {n}" for n in self.notes)
        return lines


def plan_backlog(
    dockets: list[Docket],
    *,
    statuses: dict[str, str],
    floor_date: str,
    min_duration_s: float,
    max_streams: int,
    max_days: int,
    today: date | None = None,
    resolve_date: Callable[[str], str] | None = None,
) -> DiscoveryPlan:
    """Decide the backlog from one listing (newest first) and the store.

    Kept: every listed stream dated on or after `floor_date` (the newest docket
    already analysed) that analysis has not yet reached - long enough, finished
    publishing, not a jury trial - oldest first, at most `max_streams` of them.
    `max_days` is the outer bound: nothing older is worked by the daily run
    however far back the floor is. Undated streams are dated by `resolve_date`
    (one metadata request) unless the listing order already places them below
    the floor.

    The floor is the newest ANALYSED docket rather than the newest stored one on
    purpose: discovery stores a stream the moment it is kept, so "newest stored"
    would move past streams a run kept but never reached (model-call limit, a
    crash) and the next run would drop them.
    """
    today = today or date.today()
    window_start = (today - timedelta(days=max_days)).isoformat() if max_days else ""
    plan = DiscoveryPlan(listed=len(dockets), floor_date=floor_date)
    candidates: list[Docket] = []
    newer_dated = ""   # date of the nearest dated stream above this one in the listing

    for d in dockets:
        status = statuses.get(d.video_id, "")
        upper_bound = newer_dated
        if d.docket_date:
            newer_dated = d.docket_date
        if status in TERMINAL_STATUSES:
            plan.skipped.append((d, f"finished (status {status})"))
            continue
        if status in WORKED_STATUSES:
            plan.skipped.append((d, f"already analysed (status {status}); its cases are in the bank"))
            continue
        if d.live_status in _NOT_FINISHED_LIVE:
            plan.skipped.append((d, f"not finished publishing (live_status {d.live_status}); "
                                    "captions are incomplete"))
            continue
        if d.duration_s < min_duration_s:
            plan.skipped.append((d, f"too short ({d.duration_s:.0f}s < {min_duration_s:.0f}s)"))
            continue
        if d.stream_kind == STREAM_JURY_TRIAL:
            plan.skipped.append((d, "jury trial only - closed-room Zoom audio "
                                    "(SPEC section 2: always drop)"))
            continue
        if not d.docket_date:
            below = floor_date and upper_bound and upper_bound < floor_date
            if not below and resolve_date is not None:
                d.docket_date = resolve_date(d.video_id) or ""
            if not d.docket_date:
                if below:
                    plan.skipped.append((d, f"undated, listed below {upper_bound} which is "
                                            f"before the backlog floor {floor_date}"))
                    continue
                plan.notes.append(f"{d.video_id} is undated and its upload date could not be "
                                  "read; kept so it is not lost silently")
        if d.docket_date:
            if window_start and d.docket_date < window_start:
                plan.skipped.append((d, f"older than the {max_days}-day backlog window "
                                        f"({window_start})"))
                continue
            if floor_date and d.docket_date < floor_date:
                plan.skipped.append((d, f"before the backlog floor {floor_date} "
                                        f"(status {status or 'not in store'})"))
                continue
        candidates.append(d)

    # Oldest first, so a backlog is worked through in chronological order and
    # the floor only ever moves past streams that were actually analysed.
    # Session must sort by time of day, not alphabetically — "afternoon" sorts
    # before "morning", which would hand the day's single clip slot to the
    # later session.
    candidates.sort(key=lambda x: (x.docket_date or "9999", SESSION_ORDER.get(x.session, 9)))
    if max_streams and len(candidates) > max_streams:
        for d in candidates[max_streams:]:
            plan.skipped.append((d, f"deferred to a later run: backlog bound of {max_streams} "
                                    "streams per run"))
        candidates = candidates[:max_streams]
    plan.kept = candidates

    dated = [d.docket_date for d in dockets if d.docket_date]
    if floor_date and dated and min(dated) > floor_date:
        plan.notes.append(
            f"the listing's oldest stream is {min(dated)}, newer than the backlog floor "
            f"{floor_date}: streams between them may be missing - raise source.scan_depth")
    return plan


def filter_new(
    dockets: list[Docket],
    *,
    seen: set[str],
    min_duration_s: float,
    floor_date: str = "",
    max_streams: int = 0,
    max_days: int = 0,
    today: date | None = None,
) -> list[Docket]:
    """The kept streams of `plan_backlog`, for callers that only need the list.

    `seen` holds finished video ids. There is no age cut-off any more: the old
    `max_age_days` silently dropped every stream older than four days, so a
    week the daily run did not reach was lost (2026-09-17..25, twelve streams).
    """
    plan = plan_backlog(
        dockets, statuses={vid: "complete" for vid in seen}, floor_date=floor_date,
        min_duration_s=min_duration_s, max_streams=max_streams, max_days=max_days,
        today=today,
    )
    return plan.kept


def probe(video_id: str) -> dict:
    """Full metadata for one video. Only called once a docket has passed the
    cheap filters — this is a real extraction and costs a round trip."""
    out = _run_ytdlp(
        ["--dump-single-json", "--skip-download", f"https://www.youtube.com/watch?v={video_id}"],
        timeout=180,
    )
    return json.loads(out)


def has_english_captions(meta: dict) -> bool:
    auto = meta.get("automatic_captions") or {}
    manual = meta.get("subtitles") or {}
    return any(
        k == "en" or k.startswith("en-") for k in list(auto.keys()) + list(manual.keys())
    )
