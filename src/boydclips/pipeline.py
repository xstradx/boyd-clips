"""The daily run.

    discover -> transcribe -> segment -> gate+score -> select
             -> render (long-form, then short) -> package -> publish -> ledger

Every stage is idempotent and checkpointed in the state DB, so a crashed run
can simply be re-invoked. Nothing here decides policy — thresholds, formats,
and safety rules live in config/ and spec/.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import math
import os
import re
import shutil
import time
import traceback
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from . import analyze, capfit, competitor, cta, diarize, discover, judges, llm, longform, metadata, momentrun, readiness, render, render_watch
from .analyze import Analyzer, RefusalError
from .censor import censor
from . import case_lock
from .case_lock import CaseBusyError as HearingBusyError
from .config import SPEC_VERSION, Config, load_config
from .publish import publish_pair
from .short_validator import MAX_S as SHORTS_MAX_S
from .prior_work import PriorWork
from .state import Store
from .stories import StoryLedger
from . import transcribe
from . import source_selection
from . import source_exclusions
from .creative_direction import current as creative_direction
from .transcribe import get_transcript, hhmmss

log = logging.getLogger("boydclips")

from .upload_packaging import desktop

REVIEW_INBOX = desktop() / "Boyd Clips" / "01 - Ready to Review"
BOYD_TODAY_INBOX = desktop() / "BOYD TODAY"


SHORT_MAX_SPEED = 1.25   # Nathan 2026-09-29: "speed it up to 1.25 max"


def _opening_check_line(check: Any) -> str:
    """REVIEW.txt: the Short's opening line and its stranger-test verdict (payoff_editor.COLD_CHECK_PROMPT)."""
    if not isinstance(check, dict) or not check.get("line"):
        return "Opening line stranger test: not run (no brain edit)"
    verdict = "PASS" if check.get("pass") else "FAIL"
    return f"Opening line stranger test: {verdict} - {check['line']!r} ({check.get('reason') or check.get('missing') or ''})"


class TooShortError(longform.LongformHold):
    """The case is under the long-form floor once SPEC §4's cuts are made.

    longform.build_longform raises its base class, LongformHold; this name is
    kept so existing handlers and imports still read the same.

    Raised before the encode. run_daily() already treats a production failure
    as "skip this case, keep the docket pending", which is the right handling:
    a case that is mostly silence is not a failure of the run, it is a case
    that should not be published.
    """


class EditorialHoldError(RuntimeError):
    """The evidence says this case should stay unproduced for now."""


class StoryReuseError(RuntimeError):
    """The story already has work on record, and no revisit reason was given.

    2026-09-16: `dAKO7myCd-g:8929` was rendered although the same hearing already
    had a long-form and a Short (case 8340). Case keys could not see it — a
    re-scored hearing produces a new `<video>:<start>` row. The story ledger can,
    and this error is what stops the render before a single byte is downloaded.
    """


class DailyRunError(RuntimeError):
    """Viable work existed, but no complete review bundle was produced."""


class PausedError(RuntimeError):
    """The tray switch is RED. See tools/boyd-toggle.ps1."""


class JudgeSourceNotVerified(judges.RegistryError):
    """A judge profile has no court-owned direct source to discover from.

    Raised by ``Pipeline.discover_judge`` for a search-only profile (Simpson,
    Fleischer). A query is a lead, and the hits it returns for these judges are
    edited competitor clips, so scanning one would produce dockets that look
    like courtroom sources and are not. Subclasses judges.RegistryError — and
    therefore ValueError — so an existing caller that catches either still
    sees the refusal.
    """


# The step of produce() a failure happened in, named from the function
# produce() called (FAILED.json "stage"); anything unlisted keeps its
# module.function name.
_FAILURE_STAGES = {
    "transcribe.get_transcript": "transcript",
    "render.download_section": "download",
    "render.disk_preflight": "disk",
    "readiness.probe_video": "source_check",
    "locked_packaging.produce": "package",
    "pipeline._write_packaging_txt": "package",
    "render.detect_content_crop": "framing",
    "render.align_body_to_court_call": "opening",
    "longform.build_longform": "render_longform",
    "longform.post_render_gate": "longform_gate",
    "longform.resolve_sting": "intro",
    "capfit.plan_cap_fit": "cap_fit",
    "render.resolve_intro": "intro",
    "render.coldopen_span": "cold_open",
    "render.render_longform": "render_longform",
    "pipeline._vertical_source": "vertical_source",
    "pipeline._short_banger": "short",
    "pipeline._default_short_cover": "short_cover",
    "pipeline._produce_short_only": "short_only",
    "pipeline._write_manifest": "manifest",
    "pipeline._copy_review_package": "review_copy",
}


def _transcript_provenance(transcript: Any) -> dict[str, Any]:
    """Transcript.provenance(), or what a duck-typed stand-in carries."""
    provenance = getattr(transcript, "provenance", None)
    if callable(provenance):
        return provenance()
    return {"source": getattr(transcript, "source", None), "sha256": None,
            "words": len(getattr(transcript, "words", []) or []), "cache_file": None}


def _short_story(result: dict[str, Any]) -> dict[str, Any] | None:
    """The story the rendered Short tells (payoff_editor ShortPlan.story) plus
    the lines it shows, for locked_packaging.produce; None without a Short."""
    plan = (result.get("short") or {}).get("edit_plan") or {}
    shown = plan.get("body_text") or " ".join(str(b.get("text") or "") for b in plan.get("beats") or [])
    return {**(plan.get("story") or {}), "shown": shown} if shown else None


# The long-form title + thumbnails come only from the case-file package
# (tools/package_case.py). Until it succeeds the long-form carries this title,
# and readiness refuses approval.
UNTITLED_LONGFORM = "UNTITLED - case-file package missing (boyd package DIR)"

# Keys locked_packaging.produce() still writes for its internal A/B/C title set.
# The Short uses only short_title / short_cover_text / hook_line / summary; the
# A/B/C pairs and long-form fields are dropped so nothing can present them
# (the old long-form A/B/C route was retired 2026-09-29).
LONGFORM_ONLY_KEYS = ("longform_title", "thumbnail_quote", "thumbnail_quote_yellow", "packaging_pairs",
                      "recommended_pair", "recommendation_reason", "upload_policy")


def _short_copy_only(pkg: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in pkg.items() if k not in LONGFORM_ONLY_KEYS}


def _docket_meta(docket: discover.Docket) -> dict[str, Any]:
    """Source metadata for the analyzer calls, built from one docket.

    The three original keys are always present and unchanged, so historical
    fixtures and prompt templates keep working. judge_id/judge_name ride along
    only when the docket actually carries them (``Docket`` always does now;
    getattr keeps a duck-typed stand-in from breaking the call).
    """
    meta: dict[str, Any] = {
        "title": docket.title,
        "docket_date": docket.docket_date,
        "url": docket.url,
    }
    judge_id = getattr(docket, "judge_id", "")
    judge_name = getattr(docket, "judge_name", "")
    if judge_id:
        meta["judge_id"] = judge_id
    if judge_name:
        meta["judge_name"] = judge_name
    return meta


def _banger_plan_cfg(sh_cfg: dict[str, Any]) -> dict[str, Any]:
    """The Short editor's config: the one the render plans with and the one the
    pre-download viability check plans with, so the two cannot disagree."""
    pcfg = dict(sh_cfg.get("banger") or {})
    pcfg["max_duration_s"] = min(SHORTS_MAX_S, float(sh_cfg.get("max_duration_s", SHORTS_MAX_S)))
    return pcfg


def widen_to_banger(windows: list, banger: dict | None, max_lead_s: float = 150.0) -> tuple[list, float]:
    """(windows, seconds widened). A banger that starts up to `max_lead_s` BEFORE the
    first sitting belongs to this hearing (the segmenter started it late): pull the
    first sitting back to 5 s before it. oL6lV6gCyOc:5182 was refused for this."""
    if not windows or not banger or banger.get("start_s") is None:
        return windows, 0.0
    b0 = float(banger["start_s"])
    lead = float(windows[0][0]) - b0
    if not 0.0 < lead <= max_lead_s:
        return windows, 0.0
    new0 = max(0.0, b0 - 5.0)
    widened = float(windows[0][0]) - new0
    return [(new0, windows[0][1])] + [tuple(w) for w in windows[1:]], widened


_SENTENCE_END = (".", "?", "!")


def finish_last_sentence(windows: list, words: list, hard_end: float, max_s: float = 4.0) -> tuple[list, float]:
    """(windows, seconds added). The segmenter reads ten-second transcript lines and can end a case
    inside a sentence: bnKpqixoYmg:6944 ended at 7653.0 on "Yeah, I think you are" with "dirty."
    (the punchline) at 7653.1, and the Short that kept it was refused for leaving the window. The
    last sitting runs on to the end of the sentence in progress - only when that sentence ends within
    `max_s` and before `hard_end` (the next case's recorded start) - and stops just before the
    next word."""
    if not windows:
        return windows, 0.0
    end = float(windows[-1][1])
    inside = [w for w in words if w.t <= end]
    if not inside or inside[-1].w.rstrip().endswith(_SENTENCE_END):
        return windows, 0.0
    after = [w for w in words if end < w.t]
    for i, w in enumerate(after):
        if w.t > min(end + max_s, hard_end):
            return windows, 0.0
        if w.w.rstrip().endswith(_SENTENCE_END):
            nxt = after[i + 1].t - 0.02 if i + 1 < len(after) else w.t + 0.6
            new_end = min(nxt, w.t + 1.0, hard_end)
            if new_end <= end:
                return windows, 0.0
            return [tuple(x) for x in windows[:-1]] + [(windows[-1][0], new_end)], new_end - end
    return windows, 0.0


def short_measured_region(case: dict[str, Any], offset: float, src_len: float, pre_start: float,
                          pre_end: float, pcfg: dict[str, Any], brain_edit: bool = True) -> tuple[float, float]:
    """The source span whose words are timed on the audio, attributed to a
    speaker and offered to the Short's brain edit (tiles, short_align,
    diarize). It must cover everything payoff_editor._brain_cut may pick.

    Audit 2026-09-29: this was a hard-coded 95 s before the transcript plan
    while the brain's reach became BANGER_DEFAULTS["story_lookback_s"] (900 s)
    for Of3WRJrWw0U:6925, whose Short shipped at 19 s missing the "Drugs." /
    meth-yesterday exchange ~3 min earlier. Its region was [7709, 7850] with
    the kept lines at 7804: every word before 7709 stayed on raw caption
    times with no speaker, and _mumbled() drops a short line whose words the
    aligner never heard - so the widened brain still could not see them.
    Now the region follows the brain's own lookback and lookahead."""
    from . import payoff_editor as editor
    base_lo = pre_start - float(pcfg.get("opener_lookback_s", 60.0)) - 5.0
    if brain_edit:
        back = float(editor.BANGER_DEFAULTS.get("story_lookback_s", 90.0))
        # _brain_cut offers lines starting up to opener + 480 s or the rule
        # ending + 20 s; a few seconds more covers the last line's own words.
        lo = min(base_lo, pre_start - back - 5.0)
        ahead = float(editor.BANGER_DEFAULTS.get("story_lookahead_s", 480.0))
        hi = max(pre_end + 25.0, pre_start + ahead + 15.0)
    else:
        lo = min(base_lo, pre_start - 95.0)
        hi = pre_end + 15.0
    lo = max(float(case["start_s"]), offset, lo)
    hi = min(float(case["end_s"]), offset + src_len, hi)
    return lo, hi


def pick_quote_banger(words: list[dict], quote: str, case: dict[str, Any],
                      why: str) -> dict[str, Any] | None:
    """An operator's queue pick anchors the Short on a verbatim line.

    2026-10-04: the two-AI "text a friend" test (docs/VIDEO_QUEUE.md) picked
    cases the banger finder scored as having no banger; Nathan wants those
    made. The line must be in this case's transcript window - a quote that
    is not found anchors nothing and the case stays refused.
    """
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower()).split()
    target = norm(quote)[:12]
    if len(target) < 3:
        return None
    inside = [w for w in words if case["start_s"] <= float(w["t"]) <= case["end_s"]]
    toks = [(norm(str(w["w"])) or [""])[0] for w in inside]
    n = len(target)
    for i in range(len(toks) - n + 1):
        if toks[i:i + n] == target:
            t0 = float(inside[i]["t"])
            t1 = float(inside[min(len(inside) - 1, i + n + 20)]["t"])
            return {"start_s": max(case["start_s"], t0 - 45.0), "end_s": min(case["end_s"], t1 + 4.0),
                    "score": 7.0, "flavour": "other", "why": why,
                    "start_quote": quote, "end_quote": quote, "source": "operator_pick"}
    return None


def _stored_docket(row: Any) -> discover.Docket:
    """A docket rebuilt from its stored row. The session and stream kind come
    from the stored title, as they did at discovery ("unknown" here once reached
    every run --case manifest)."""
    row = dict(row)
    title = str(row.get("title") or row["video_id"])
    return discover.Docket(
        video_id=row["video_id"],
        title=title,
        duration_s=float(row.get("duration_s") or 0.0),
        docket_date=str(row.get("docket_date") or ""),
        session=discover.parse_session(title),
    )


def setup_logging(cfg: Config, verbose: bool = False) -> None:
    log_dir = cfg.path("paths.logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / f"{date.today().isoformat()}.log", encoding="utf-8"),
        ],
    )


class Pipeline:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or load_config()
        self.store = Store(self.cfg.path("paths.state_db"))
        self.work = self.cfg.path("paths.work")
        self.out = self.cfg.path("paths.out")
        self._analyzer: Analyzer | None = None
        # One yt-dlp for every stage and every entry point (daily, --case,
        # --moment), logged; see discover.configure_ytdlp. A missing configured
        # binary is logged here and raised by the first stage that needs it.
        try:
            discover.configure_ytdlp(self.cfg.get("source.yt_dlp") or None)
        except RuntimeError as exc:
            log.error("yt-dlp: %s", exc)

    @property
    def analyzer(self) -> Analyzer:
        # Deferred so `discover`/`stats` work without any credential present.
        if self._analyzer is None:
            self._analyzer = Analyzer(self.cfg, log=log)
        return self._analyzer

    def close(self) -> None:
        self.store.close()

    # ------------------------------------------------------------------ stages

    def _backlog_floor(self) -> str:
        """The newest docket date analysis has already reached (see
        discover.plan_backlog). `source.backlog_from` overrides it, to reach
        back over a gap on purpose."""
        override = str(self.cfg.get("source.backlog_from") or "").strip()
        if override:
            return override
        marks = ",".join("?" * len(discover.WORKED_STATUSES))
        row = self.store.conn.execute(
            f"SELECT MAX(docket_date) FROM dockets WHERE status IN ({marks}) "
            "AND docket_date IS NOT NULL AND docket_date != ''",
            tuple(sorted(discover.WORKED_STATUSES)),
        ).fetchone()
        return str(row[0] or "") if row else ""

    def discover(self) -> list[discover.Docket]:
        """List the channel and keep the backlog: every unanalysed stream from
        the newest analysed docket on. Every skipped stream is logged with its
        reason (it used to be a silent four-day cut-off)."""
        found = discover.list_recent(
            self.cfg.require("source.channel_url"),
            int(self.cfg.get("source.scan_depth", 40)),
        )
        # Skip only dockets that actually finished or were analysed. Filtering
        # on "have I seen this row" would consume a docket the moment it was
        # discovered, so a dry run or any mid-run failure would retire it.
        statuses: dict[str, str] = {}
        for d in found:
            row = self.store.get_docket_row(d.video_id)
            if row is not None:
                statuses[d.video_id] = str(row["status"] or "")
        plan = discover.plan_backlog(
            found,
            statuses=statuses,
            floor_date=self._backlog_floor(),
            min_duration_s=float(self.cfg.get("source.min_duration_s", 900)),
            max_streams=int(self.cfg.get("source.backlog_max_streams", 20)),
            max_days=int(self.cfg.get("source.backlog_max_days", 30)),
            resolve_date=discover.fetch_upload_date,
        )
        for line in plan.report():
            log.info(line)
        for d in plan.kept:
            self.store.add_docket(d.video_id, d.title, d.docket_date, d.duration_s)
        return plan.kept

    def discover_judge(self, judge_id: str) -> list[discover.Docket]:
        """Explicit local discovery for one registered judge profile.

        Reads config/judges.yaml and lists that profile's own court-owned
        channel, stamping every docket with the judge it came from. Read-only
        by design: it does not touch the state DB, because nothing downstream
        (framing, identity, prompts, packaging) is profile-aware yet, and a
        stored row would be picked up later as if it were a Boyd docket.

        The daily ``discover()`` above is untouched — it stays pinned to
        config source.channel_url and the ordinary Boyd path, and
        ``production_enabled`` is not consulted here either: West is
        production-disabled and still discoverable, Simpson and Fleischer are
        refused because their only entries are unverified search queries.
        """
        profile = judges.get_profile(judge_id)          # JudgeNotFound if unknown
        urls = profile.court_source_urls
        if not urls:
            raise JudgeSourceNotVerified(
                f"judge profile {profile.id!r} has no court-owned direct source; "
                "only court-owned channels can be discovered (a search query is "
                "a lead, not a source)"
            )
        dockets = discover.list_recent(
            urls[0],
            self.cfg.get("source.scan_depth", 8),
            judge_id=profile.id,
            judge_name=profile.display_name,
        )
        log.info("discover_judge: %s — %d streams listed from %s",
                 profile.id, len(dockets), urls[0])
        return dockets

    def analyze_docket(self, docket: discover.Docket) -> list[dict[str, Any]]:
        work = self.work / docket.video_id
        work.mkdir(parents=True, exist_ok=True)

        cached = work / "scored.json"
        rubric_version = analyze.current_rubric_version()
        scored = None
        if cached.exists():
            payload = json.loads(cached.read_text(encoding="utf-8"))
            scored, why = analyze.score_cache_load(payload, rubric_version)
            if scored is None:
                # A cache from another editorial version is stale, not a
                # warning: it is re-scored below rather than ranked against
                # the current tiers (BOYD_EDITORIAL_V2 stabilisation).
                log.warning("  analysis: cache is stale (%s) — re-scoring under %s",
                            why, rubric_version)
        if scored is not None:
            # Re-assert the DB rows on every cache hit.
            #
            # This path used to return early, before save_case(). If the JSON
            # existed but the rows didn't — a crash between the two writes, or
            # a rebuilt DB — the cases were invisible to `boyd bank` and
            # `boyd run --case` forever, because analysis never ran again to
            # create them. save_case is INSERT OR REPLACE, so re-asserting is
            # free and idempotent.
            existing = {r["case_key"] for r in self.store.cases_for_docket(docket.video_id)}
            if len(existing) < len(scored):
                for case in scored:
                    self.store.save_case(docket.video_id, case, case.get("rank"))
                log.info("  analysis: reusing cached result (restored %d DB row(s))",
                         len(scored) - len(existing))
            else:
                log.info("  analysis: reusing cached result")
            if self.cfg.get("analysis.banger_finder.enabled", True):
                transcript = get_transcript(docket.video_id, work)
                scored = self._apply_bangers(docket, transcript, scored)
                for case in scored:
                    self.store.save_case(docket.video_id, case, case.get("rank"))
            return scored

        log.info("  transcript: fetching")
        transcript = get_transcript(
            docket.video_id,
            work,
            source=self.cfg.get("transcription.source", "auto_captions"),
            language=self.cfg.get("transcription.language", "en"),
            whisper_fallback=self.cfg.get("transcription.whisper_fallback", True),
            whisper_model=self.cfg.get("transcription.whisper_model", "medium"),
        )
        log.info(
            "  transcript: %d words, %s, via %s",
            len(transcript.words), hhmmss(transcript.duration_s), transcript.source,
        )
        self.store.mark_docket(docket.video_id, "transcribed", transcribed_at=_now())

        meta = _docket_meta(docket)

        log.info("  segment: splitting docket into cases")
        cases = self.analyzer.segment(transcript, meta)
        log.info("  segment: %d substantive cases found", len(cases))
        if not cases:
            return []

        log.info("  score: applying safety gate and rubric")
        scored = self.analyzer.score(transcript, cases, meta)
        if self.cfg.get("analysis.banger_finder.enabled", True):
            scored = self._apply_bangers(docket, transcript, scored)

        passed = [c for c in scored if c["eligible"]]
        rejected = [c for c in scored if not c["eligible"]]
        safety_blocked = [c for c in rejected if not c["safety"]["safety_pass"]]
        log.info(
            "  score: %d eligible, %d rejected (%d on safety)",
            len(passed), len(rejected), len(safety_blocked),
        )
        for c in safety_blocked:
            log.info(
                "    safety reject @%s: %s",
                hhmmss(c["start_s"]),
                ", ".join(c["safety"]["safety_rule_violations"]) or "unspecified",
            )

        cached.write_text(
            json.dumps(analyze.score_cache_dump(scored, rubric_version), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.store.mark_docket(docket.video_id, "analyzed", analyzed_at=_now())
        for case in scored:
            self.store.save_case(docket.video_id, case, case.get("rank"))
        return scored

    def _apply_bangers(self, docket: discover.Docket, transcript,
                       scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """spec/SPEC.md §3: a hearing is picked for its banger, not its "story".

        The finder reads the whole stream's captions (cached in bangers.json per
        finder version). Eligibility becomes: safety passes, audio is usable,
        and a banger sits inside the hearing. The old editorial gate and score
        tiers are kept on the case for the record (`rubric_total`) but no longer
        decide - they rewarded "story" and retired the pushback gate.
        """
        from . import banger_finder
        work = self.work / docket.video_id
        cache = work / "bangers.json"
        found = None
        # Jury trials are closed-room Zoom audio (SPEC §2: always drop). On a
        # mixed docket+jury stream only the non-trial hearings are read.
        jury = {id(c) for c in scored if c.get("proceeding_type") == "trial_segment"}
        hearings = [(max(0.0, float(c["start_s"]) - 30.0), float(c["end_s"]) + 30.0)
                    for c in scored if id(c) not in jury]
        if transcript is None or transcript.video_id != docket.video_id:
            raise RuntimeError("finder requires the matching source transcript")
        if cache.is_file():
            try:
                saved = json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                saved = None
            if banger_finder.cache_current(saved, transcript, only=hearings if jury else None):
                found = saved
        if found is None:
            log.info("  bangers: reading %s of captions (%d jury segment(s) skipped)",
                     hhmmss(transcript.duration_s), len(jury))
            found = banger_finder.find(
                self.analyzer, transcript,
                workers=int(self.cfg.get("analysis.banger_finder.workers", 4)),
                min_score=1, only=hearings if jury else None)
            if found["errors"]:
                # A window the brain never read is a hole in the pick, not a
                # "no banger". Fail loudly rather than rank a half-read stream.
                raise RuntimeError(f"banger finder: {len(found['errors'])} window(s) failed: "
                                   f"{found['errors'][0]['error']}")
            cache.write_text(json.dumps(found, ensure_ascii=False, indent=2), encoding="utf-8")
        min_score = int(self.cfg.get("analysis.banger_finder.min_score", 6))
        bangers = [b for b in found["bangers"] if b["score"] >= min_score]
        # Rival-proven moments (2026-10-07): a moment a tracked Facebook page already got views on is a candidate
        # even where the model read past it; a finder banger on the same exchange keeps its own reading.
        rival_min = int(self.cfg.get("analysis.banger_finder.rival_min_views", 5000))
        if rival_min > 0:
            for rb in banger_finder.rival_bangers(
                    self.work.parent, transcript, docket.video_id, rival_min,
                    float(self.cfg.get("analysis.banger_finder.rival_page_ratio", 1.5))):
                if not any(min(b["end_s"], rb["end_s"]) - max(b["start_s"], rb["start_s"]) > 0 for b in bangers):
                    bangers.append(rb)
        min_audio = self.cfg.get("analysis.gates.min_audio_quality", 0)
        for case in scored:
            inside = [b for b in bangers
                      if min(b["end_s"], case["end_s"]) - max(b["start_s"], case["start_s"]) > 0]
            best = max(inside, key=lambda b: b["score"], default=None)
            case.setdefault("rubric_total", case.get("total_score"))
            case["banger"] = best
            case["banger_version"] = banger_finder.VERSION
            if id(case) in jury:
                case["eligible"] = False
                case["ineligible_reason"] = "jury trial segment - closed-room Zoom audio (SPEC §2)"
                case["total_score"] = 0.0
                continue
            if not case["safety"]["safety_pass"]:
                case["eligible"] = False                  # never picked, whatever the banger
                if not case.get("ineligible_reason"):
                    rules = ", ".join(case["safety"].get("safety_rule_violations") or []) or "unspecified"
                    case["ineligible_reason"] = f"safety gate failed ({rules})"
                continue
            if case.get("audio_quality", 5) < min_audio:
                case["eligible"] = False
                case["ineligible_reason"] = f"audio quality {case['audio_quality']} below minimum"
            elif best is None:
                case["eligible"] = False
                case["ineligible_reason"] = "no banger in this hearing (finder)"
                case["total_score"] = 0.0
            else:
                case["eligible"] = True
                case["ineligible_reason"] = ""
                case["total_score"] = float(best["score"]) * 10.0
                case["hook_start_s"] = best["start_s"]
                case["hook_quote"] = best["start_quote"]
                # Before any download: can a Short with a hook and a payoff
                # be cut around this banger? None = no transcript to judge.
                viable = self._short_viability(docket.video_id, case, transcript)
                case["short_viability"] = viable
                if not isinstance(viable, dict) or viable.get("ok") is not True:
                    case["eligible"] = False
                    case["ineligible_reason"] = f"Short viability unverified: {(viable or {}).get('reason', 'not checked')}"
        scored.sort(key=lambda c: (c["eligible"], c["total_score"]), reverse=True)
        for i, case in enumerate(scored, start=1):
            case["rank"] = i if case["eligible"] else None
        log.info("  bangers: %d found, %d hearing(s) eligible",
                 len(bangers), sum(1 for c in scored if c["eligible"]))
        return scored

    def _short_viability(self, video_id: str, case: dict[str, Any], transcript) -> dict[str, Any] | None:
        """payoff_editor.viability on the transcript alone; no model call."""
        from . import payoff_editor
        if transcript is None:
            return None
        try:
            return payoff_editor.viability(case, Store.case_key(video_id, case["start_s"]), transcript.words,
                                           _banger_plan_cfg(self.cfg.get("output.short") or {}))
        except Exception as exc:                  # recorded on the row; unknown, not a pass
            log.warning("  short viability check failed on %s: %s", video_id, exc)
            return {"ok": None, "reason": f"check failed: {type(exc).__name__}: {exc}"}

    def restamp_bangers(self) -> int:
        """Re-apply every docket's cached bangers.json to ALL its stored hearings.

        No model call: only dockets whose bangers.json is the current finder
        version are touched. run --case used to stamp only the case it was
        handed, so X4fifbLpvYs:4400 sat banger-less while bangers.json held a
        score-8 banger inside it. Returns the number of rows re-stamped.
        """
        from . import banger_finder
        stamped = 0
        for cache in sorted(self.work.glob("*/bangers.json")):
            row = self.store.get_docket_row(cache.parent.name)
            if row is None:
                continue
            if json.loads(cache.read_text(encoding="utf-8")).get("version") != banger_finder.VERSION:
                continue
            cases = [self.store.get_case(r["case_key"])
                     for r in self.store.cases_for_docket(row["video_id"])]
            cases = [c for c in cases if c.get("source") != "moments" and "safety" in c]
            if not cases:
                continue
            # the cached transcript only: a restamp never downloads anything
            transcript = (get_transcript(row["video_id"], cache.parent)
                          if transcribe.cache_file(cache.parent, row["video_id"]).is_file() else None)
            jury = {id(c) for c in cases if c.get("proceeding_type") == "trial_segment"}
            hearings = [(max(0.0,float(c["start_s"])-30),float(c["end_s"])+30)
                        for c in cases if id(c) not in jury]
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if not banger_finder.cache_current(saved, transcript, only=hearings if jury else None):
                continue  # restamp is local only; stale evidence never triggers a paid rescan here
            for case in self._apply_bangers(_stored_docket(row), transcript, cases):
                self.store.save_case(row["video_id"], case, case.get("rank"))
            stamped += len(cases)
        return stamped

    def produce(self, docket: discover.Docket, case: dict[str, Any], *,
                source_media: tuple[Path, float] | None = None,
                workflow: str = "full_pair") -> dict[str, Any]:
        """Download, cut, caption, and package one selected case.

        If it raises once its review folder exists, the folder gets FAILED.json
        (error, stage, time, what was left) before the error propagates: 20
        review folders sat empty with no record of why. A retry moves an old
        FAILED.json (and a partial Short-only folder's files) into
        _failed_attempts/<time>/ and runs again.

        One process per hearing: a lock under state/locks/ is taken first, so
        a second `run --case` on the same hearing stops with HearingBusyError
        before it touches the other run's review folder or section download.
        """
        attempt: dict[str, Any] = {}
        self._manifest_transcript = None
        with self._hearing_lock(docket.video_id, case["start_s"]):
            try:
                # Shared boundary for daily, explicit --case/--at, batch and
                # Short-only entry points. An old eligibility/score is not a
                # current source-backed selection. This precedes media work.
                self._ensure_source_selection(docket, case)
                return self._produce_attempt(docket, case, attempt,
                                             source_media=source_media, workflow=workflow)
            except Exception as exc:
                if isinstance(exc,source_selection.SelectionHold):
                    raise EditorialHoldError(str(exc)) from exc
                review_dir = attempt.get("review_dir")
                if review_dir is not None:
                    try:
                        path = self._record_failure(Path(review_dir), docket, case,
                                                    attempt.get("workflow", workflow), exc)
                        log.error("  failure recorded -> %s", path)
                    except Exception as record_exc:  # the record must never mask the error
                        log.error("  could not write FAILED.json in %s: %s", review_dir, record_exc)
                raise

    def _selection_windows(self, video_id, case):
        """One source-window owner shared by selection and negative history."""
        raw = case.get("story_windows") or self.store.case_windows(video_id, case["start_s"]) or [
            [case["start_s"], case["end_s"]]]
        bounds = []
        pad_before = float(self.cfg.get("output.longform.pad_before_s", 4.0))
        pad_after = max(45.0, float(self.cfg.get("output.longform.pad_after_s", 3.0)))
        for index, (a, b) in enumerate(raw):
            a, b = float(a), float(b)
            if index == 0:
                anchor = (case.get("banger") or {}).get("start_s")
                if anchor is not None and 0 < a-float(anchor) <= 150:
                    a = max(0.0, float(anchor)-5.0)
            following = self.store.next_case_start(video_id, float(raw[index][0]))
            end = b + pad_after
            if following is not None and following > b:
                end = min(end, max(b, float(following)-1.0))
            bounds.append([max(0.0, a-pad_before), end])
        # Adjacent context windows may overlap; merge without reordering.
        merged = []
        for a, b in bounds:
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return merged

    def _selection_source(self, docket, case):
        transcript = get_transcript(docket.video_id, self.work / docket.video_id,
            source=self.cfg.get("transcription.source", "auto_captions"),
            language=self.cfg.get("transcription.language", "en"),whisper_fallback=False)
        merged=self._selection_windows(docket.video_id,case)
        item = source_selection.candidate(docket.video_id,
            self.store.case_key(docket.video_id, case["start_s"]), merged, transcript, creative_direction())
        item["case_bounds"] = [float(case["start_s"]),float(case["end_s"])]
        item["source_sha256"] = source_selection.digest({k:v for k,v in item.items() if k != "source_sha256"})
        return item, transcript

    def _selection_objective_hold(self, case):
        if (case.get("safety") or {}).get("safety_pass") is not True:
            return "source safety has not passed"
        if case.get("proceeding_type") == "trial_segment":
            return "jury trial segment is excluded"
        try:
            quality = float(case.get("audio_quality"))
            if not math.isfinite(quality):
                return "source audio quality is unknown"
            if quality < float(self.cfg.get("analysis.gates.min_audio_quality",0)):
                return "source audio is below the configured minimum"
        except (TypeError,ValueError):
            return "source audio quality is unknown"
        return None

    def _compare_source_candidates(self, candidates):
        """Normal daily selection; no numeric score can promote a case here."""
        offered, usable = [], []
        prior = self._prior_work()
        negative_history=self._source_reviewed_keys()
        exclusions, exclusion_receipt = source_exclusions.inventory(
            self.cfg.get("analysis.source_selection.exclusions_path"))
        # A bounded, date-diverse pool replaces score-only final ordering.
        cap = max(2, min(24, int(self.cfg.get("analysis.source_selection.max_hearings", 12))))
        seen_dates = set()
        grouped = {}
        explicit = []
        for row in candidates:
            if row[2] == "explicit":
                explicit.append(row)
            else:
                grouped.setdefault(str(row[0].docket_date or "undated")[:4], []).append(row)
        ordered = list(explicit)
        while grouped:
            for year in sorted(list(grouped), reverse=True):
                ordered.append(grouped[year].pop(0))
                if not grouped[year]:
                    del grouped[year]
        diverse, remainder = [], []
        for row in ordered:
            marker = row[0].docket_date or row[0].video_id
            (remainder if marker in seen_dates else diverse).append(row)
            seen_dates.add(marker)
        budget_words = max(2000, min(40000, int(self.cfg.get("analysis.source_selection.max_words", 24000))))
        held = []
        for row in diverse + remainder:
            if len(offered) >= cap:
                break
            docket, case, _origin, _order = row
            key = self.store.case_key(docket.video_id, case["start_s"])
            if key in negative_history:
                held.append({'case_key':key,'reason':'unchanged source already held/rejected by source comparison or independent verifier'})
                continue
            objective_hold = self._selection_objective_hold(case)
            if objective_hold:
                held.append({"case_key":key,"reason":objective_hold})
                continue
            why = prior.block(docket.video_id, case["start_s"], case["end_s"], case.get("cause_number"))
            why = why or source_exclusions.block(exclusions,docket.video_id,case["start_s"],case["end_s"],case.get("cause_number"))
            if why:
                held.append({"case_key": key, "reason": "prior work: " + why})
                continue
            try:
                item, _transcript = self._selection_source(docket, case)
            except (source_selection.SelectionHold, OSError, ValueError) as exc:
                held.append({"case_key": key, "reason": str(exc)})
                continue
            if sum(len(r["words"]) for r in offered) + len(item["words"]) > budget_words:
                held.append({"case_key": key, "reason": "not reviewed: bounded source-word allowance"})
                continue
            offered.append(item)
            usable.append(row)
        def call(label, system, user, schema):
            if isinstance(getattr(self.analyzer,"prompt_versions",None),dict):
                self.analyzer.prompt_versions[label] = source_selection.VERSION
            return self.analyzer._complete(label, source_selection.VERSION, system, user, schema)
        try:
            review = source_selection.compare(offered, creative_direction(), call)
        except analyze.ModelCallLimitError:
            raise
        except Exception as exc:
            raise source_selection.SelectionHold("source comparison unavailable: " + type(exc).__name__ + ": " + str(exc)) from exc
        review["not_reviewed_or_blocked"] = held
        review["inventory_count"] = len(candidates)
        review["canonical_exclusions"] = exclusion_receipt
        review["model_route"] = llm.routing(self.cfg,getattr(self.analyzer,"backend",None))
        review["dedup_scope"] = "live local PriorWork plus dated canonical exclusion inventory; unresolved remote identity is not novelty clearance"
        destination = self.out / "selection"
        destination.mkdir(parents=True, exist_ok=True)
        path = destination / (time.strftime("%Y%m%dT%H%M%S") + "-" + source_selection.digest(review)[:12] + ".json")
        if not path.exists():
            path.write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
        self._last_source_selection = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                       "review_digest": source_selection.digest(review),
                                       "accepted_keys": review["accepted_keys"], "coverage": review.get("coverage")}
        by_key = {self.store.case_key(d.video_id, c["start_s"]): row for row in usable for d,c,_,_ in [row]}
        accepted = []
        for key in review["accepted_keys"]:
            row = by_key[key]
            row[1]["_source_selection"] = review
            row[1]["source_selection_artifact"] = dict(self._last_source_selection)
            accepted.append(row)
        log.info("source selection: %d inventoried, %d hearings/%d words text-reviewed, %d accepted; %s",
                 len(candidates), len(offered), sum(len(r["words"]) for r in offered), len(accepted), path)
        return accepted

    def _ensure_source_selection(self, docket, case):
        objective_hold = self._selection_objective_hold(case)
        if objective_hold:
            raise EditorialHoldError(objective_hold)
        exclusions,_exclusion_receipt = source_exclusions.inventory(self.cfg.get("analysis.source_selection.exclusions_path"))
        why = source_exclusions.block(exclusions,docket.video_id,case["start_s"],case["end_s"],case.get("cause_number"))
        if why:
            raise EditorialHoldError("canonical existing/held/rejected story: " + why + "; use an explicitly source-bound revision workflow")
        if not case.get("_source_selection"):
            key = self.store.case_key(docket.video_id, case["start_s"])
            alternatives = self._bank_candidates(1, {key})
            choices = self._compare_source_candidates([(docket, case, "explicit", -1)] + alternatives)
            if not any(self.store.case_key(d.video_id, c["start_s"]) == key for d,c,_,_ in choices):
                raise EditorialHoldError("explicit pick was not supported by current source comparison")
        item, _transcript = self._selection_source(docket, case)
        try:
            artifact = case.get("source_selection_artifact") or {}
            artifact_path = Path(artifact.get("path", ""))
            if (not artifact_path.is_file() or hashlib.sha256(artifact_path.read_bytes()).hexdigest() != artifact.get("sha256")
                    or source_selection.digest(json.loads(artifact_path.read_text(encoding="utf-8"))) !=
                       source_selection.digest(case.get("_source_selection"))):
                raise source_selection.SelectionHold("saved source selection evidence is missing or changed")
            if (case.get("_source_selection",{}).get("canonical_exclusions") or {}).get("sha256") != _exclusion_receipt["sha256"]:
                raise source_selection.SelectionHold("canonical prior-story evidence changed after selection")
            case["source_selection_receipt"] = source_selection.require_current(
                case.get("_source_selection"), item, creative_direction())
        except source_selection.SelectionHold as exc:
            raise EditorialHoldError(str(exc)) from exc
        # A supported source-bank story need not carry an old finder score.
        # The editor still needs a grounded exchange anchor, not a synthetic
        # entertainment score or an invented quote.
        if not case.get("banger"):
            evidence = case["source_selection_receipt"]["decision"]["exchange"]
            case["banger"] = {"start_s": min(b["a"] for b in evidence),
                "end_s": max(b["b"] for b in evidence), "score": 0, "flavour": "other",
                "why": case["source_selection_receipt"]["decision"]["reason"],
                "start_quote": evidence[0]["quote"], "end_quote": evidence[-1]["quote"],
                "source": "verified_source_selection"}
        viable = self._short_viability(docket.video_id, case, _transcript)
        case["short_viability"] = viable
        if not isinstance(viable, dict) or viable.get("ok") is not True:
            raise EditorialHoldError("Short viability remains unverified before media work: " +
                                      str((viable or {}).get("reason", "not checked")))

    def _hearing_lock(self, video_id: str, start_s: float):
        return case_lock.hold(f"{video_id}:{int(round(float(start_s)))}",
                              self.work.parent / "state" / "locks", inherit=False)

    def _review_dir(self, docket: discover.Docket, case: dict[str, Any], workflow: str) -> Path:
        # The folder name must include the case, not just the docket.
        #
        # It was "{date}_{video_id}", which is one folder per DOCKET — but a
        # docket routinely yields seven eligible cases, and each one silently
        # overwrote the last. Observed 2026-08-10: rendering Almaguer destroyed
        # a completed De Hoyos long-form and short with no warning, and the
        # manifest simply reported the survivor. Across an unattended backfill
        # that is a lot of quiet data loss.
        #
        # start_s is what distinguishes cases within a docket, and it is the
        # same value the case_key is built from, so the folder and the DB row
        # stay in step.
        stamp = (f"{docket.docket_date or 'undated'}_{docket.video_id}"
                 f"_{int(round(case['start_s']))}")
        if workflow == "short_only":
            stamp += "_short_only"
        return self.out / "review" / stamp

    FAILED_RECORD = "FAILED.json"
    FAILED_ATTEMPTS_DIR = "_failed_attempts"

    def _prepare_review_dir(self, review_dir: Path, workflow: str) -> None:
        """Make room for this attempt without destroying anything.

        A finished Short-only bundle (manifest.json present) is never
        overwritten. A partial one - files from an attempt that failed - is
        moved into _failed_attempts/<time>/ so the retry starts clean. Any
        earlier FAILED.json is moved there too, so a folder only carries a
        failure record for its latest attempt.
        """
        if not review_dir.is_dir():
            return
        present = [p for p in review_dir.iterdir() if p.name != self.FAILED_ATTEMPTS_DIR]
        if workflow == "short_only":
            if (review_dir / "manifest.json").is_file():
                raise FileExistsError(f"Short-only review folder already contains work: {review_dir}")
            leftovers = present
        else:
            leftovers = [p for p in present if p.name == self.FAILED_RECORD]
        if not leftovers:
            return
        stamp = time.strftime("%Y%m%dT%H%M%S") + f"-{time.time_ns() % 1_000_000:06d}"
        archive = review_dir / self.FAILED_ATTEMPTS_DIR / stamp
        archive.mkdir(parents=True, exist_ok=True)
        for item in leftovers:
            shutil.move(str(item), str(archive / item.name))
        log.info("  retry: %d item(s) from the failed attempt moved to %s", len(leftovers), archive)

    def _record_failure(self, review_dir: Path, docket: discover.Docket, case: dict[str, Any],
                        workflow: str, exc: BaseException) -> Path:
        """Write FAILED.json: what raised, where in produce(), when, what was left."""
        frames = [f for f in traceback.extract_tb(exc.__traceback__)
                  if "boydclips" in f.filename.replace("\\", "/")]
        names = [f"{Path(f.filename).stem}.{f.name}" for f in frames]
        inside = [i for i, n in enumerate(names) if n.endswith("._produce_attempt_scoped")] or                  [i for i, n in enumerate(names) if n.endswith("._produce_attempt")]
        stage = "produce"
        called_from = None
        if inside:
            k = inside[-1]
            called_from = frames[k].lineno
            line = (frames[k].line or "").strip()
            call = re.search(r"((?:self\.)?[A-Za-z_][\w.]*)\(", line)
            if k + 1 < len(names):
                stage = names[k + 1]
            elif call and not line.startswith("raise"):
                # The callee is outside the package (a stub, a library): name
                # it from the statement produce() was executing.
                stage = call.group(1).replace("self.", "pipeline.", 1)
            else:
                stage = f"produce (line {frames[k].lineno})"
        held = isinstance(exc, (TooShortError, EditorialHoldError, StoryReuseError,
                                capfit.CapFitError))
        record = {
            "status": "held" if held else "failed",
            "failed_at": _now(),
            "workflow": workflow,
            "case_key": self.store.case_key(docket.video_id, case["start_s"]),
            "video_id": docket.video_id,
            "docket_title": docket.title,
            "case": {"start_s": case.get("start_s"), "end_s": case.get("end_s")},
            "stage": _FAILURE_STAGES.get(stage, stage),
            "stage_function": stage,
            "called_from_produce_line": called_from,
            "raised_in": (f"{names[-1]}:{frames[-1].lineno}" if frames else None),
            "error_type": type(exc).__name__,
            "error": str(exc)[:4000],
            "traceback_tail": "".join(traceback.format_exception(
                type(exc), exc, exc.__traceback__)).splitlines()[-40:],
            "files_present": sorted(p.name for p in review_dir.iterdir()
                                    if p.name != self.FAILED_ATTEMPTS_DIR),
        }
        path = review_dir / self.FAILED_RECORD
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def _produce_attempt(self, docket: discover.Docket, case: dict[str, Any],
                         attempt: dict[str, Any], *,
                         source_media: tuple[Path, float] | None = None,
                         workflow: str = "full_pair") -> dict[str, Any]:
        from . import llm as _llm
        with _llm.case_scope(""):   # restores the unscoped bucket when this case's work ends
            return self._produce_attempt_scoped(docket, case, attempt, source_media=source_media,
                                                workflow=workflow)

    def _produce_attempt_scoped(self, docket: discover.Docket, case: dict[str, Any],
                                attempt: dict[str, Any], *,
                                source_media: tuple[Path, float] | None = None,
                                workflow: str = "full_pair") -> dict[str, Any]:
        if workflow not in {"full_pair", "short_only"}:
            raise ValueError(f"unknown production workflow: {workflow}")
        work = self.work / docket.video_id
        case_key = self.store.case_key(docket.video_id, case["start_s"])
        from . import llm as _llm
        _llm.set_case(case_key)   # API spend + $ cap are tracked per case (state/api_spend.json)

        # STORY-LEVEL MEMORY, before anything expensive (no download, no model
        # call, no render). A candidate is not new just because its row is: the
        # same hearing re-scored gets a second case key, and a story can carry
        # several of them (dAKO7myCd-g: 8320, 8340, 8929).
        self._story_memory(docket, case)
        lf_cfg = self.cfg.require("output.longform")
        sh_cfg = self.cfg.require("output.short")
        pad_before = lf_cfg.get("pad_before_s", 4.0)
        pad_after = lf_cfg.get("pad_after_s", 3.0)

        # A recessed-and-recalled hearing is one case in several sittings; the
        # long-form has to carry all of them or it ends on the recess with the
        # ruling missing. See Store.case_windows.
        windows = case.get("story_windows") or self.store.case_windows(docket.video_id, case["start_s"]) or [
            (case["start_s"], case["end_s"])
        ]
        # Same options as the analysis stage. Normally the cache makes this a
        # no-op, but on a cache miss the defaults would quietly re-transcribe
        # with settings the config had disabled.
        transcript = get_transcript(
            docket.video_id,
            work,
            source=self.cfg.get("transcription.source", "auto_captions"),
            language=self.cfg.get("transcription.language", "en"),
            whisper_fallback=self.cfg.get("transcription.whisper_fallback", True),
            whisper_model=self.cfg.get("transcription.whisper_model", "medium"),
        )
        # Segmentation sees ten-second transcript lines, so a final boundary can
        # land several seconds before the closing acknowledgment. When the next
        # case is known and close, extend only into that bounded gap. This keeps
        # the full ending without crossing into the next defendant.
        next_start = self.store.next_case_start(docket.video_id, windows[-1][0])
        # ...or inside a sentence: finish it before anything is downloaded
        # (bnKpqixoYmg:6944, finish_last_sentence). The next case was called 1 s
        # later, so the bounded gap below would have cut the download at the
        # segmenter's end and lost the punchline from the media itself.
        windows, finished = finish_last_sentence(list(windows), transcript.words,
                                                 next_start if next_start is not None else float("inf"))
        final_start, final_end = windows[-1]
        boundary_cap = None
        if finished:
            log.info("  case window: the last sentence runs on %.1f s past the segmenter's end", finished)
            if next_start is not None:        # the usual pad, never into the next case's call
                boundary_cap = max(final_end, min(final_end + pad_after, next_start - 1.0))
        elif next_start is not None and 1.0 <= next_start - final_end <= 12.0:
            boundary_cap = next_start - 1.0
            windows[-1] = (final_start, boundary_cap)

        # A banger that starts shortly BEFORE the case's recorded start belongs to
        # this hearing - the segmenter started it late. oL6lV6gCyOc:5182 (2026-09-29
        # audit): a score-6 banger began 86 s before the window and the Short was
        # refused ("its opening line is not in the hearing"). Widen the first
        # sitting back to the banger (bounded) instead of refusing it; the case
        # key is unchanged.
        windows, widened = widen_to_banger(list(windows), case.get("banger"),
                                           float(self.cfg.get("analysis.banger_finder.max_lead_in_s", 150.0)))
        if widened:
            log.info("  case window widened %.0f s back to the banger's opening line", widened)

        # Packaging runs AFTER the sittings are merged, not before.
        #
        # It used to run first, so `package()` only ever saw the first sitting
        # and the title and description described a case that had not finished.
        # Thompson's shipped description stopped at "so the claim could be
        # checked" — never mentioning that nothing was found or that he got
        # five years, both of which are in sitting 2. 20 cases in the bank are
        # split this way, so this was not a one-off.
        #
        # The case handed to the packager spans the first sitting's start to
        # the last sitting's end; `transcript.text_between` then covers every
        # sitting, and the recess gap between them costs a little transcript
        # the model can see but does not act on.
        story_case = dict(case)
        story_case["start_s"] = windows[0][0]
        story_case["end_s"] = windows[-1][1]
        story_case["story_windows"] = [[float(start), float(end)] for start, end in windows]

        lf_windows = []
        for index, (start, end) in enumerate(windows):
            padded_end = end + pad_after
            if boundary_cap is not None and index == len(windows) - 1:
                padded_end = min(padded_end, boundary_cap)
            lf_windows.append((max(0.0, start - pad_before), padded_end))
        # A "hearing" far longer than any long-form is several hearings the
        # segmenter merged (5OZS4uy5J84:816: 3879 s; its 65-minute section
        # download crashed ffmpeg). Keep the story around the banger only.
        banger = case.get("banger") or {}
        lf_max = float(lf_cfg.get("max_duration_s", 1200))
        if sum(e - s for s, e in lf_windows) > 1.5 * lf_max and banger.get("start_s") is not None:
            b0, b1 = float(banger["start_s"]), float(banger.get("end_s") or banger["start_s"])
            # 900 s back: the Short editor sees 900 s before the moment (payoff_editor
            # story_lookback_s); 300 s cut the catch off a merged hearing
            # ...and 1500 s forward: +600 cut P12xYrfnaeU:2236's ruling (17 min after the
            # moment) out of the download. <= ~42 min total, well under the 65-min crash.
            lo, hi = max(lf_windows[0][0], b0 - 900.0), min(lf_windows[-1][1], b1 + 1500.0)
            log.info("  case: window %.0f s is merged hearings - keeping %s-%s around the banger",
                     sum(e - s for s, e in lf_windows), hhmmss(lo), hhmmss(hi))
            lf_windows = [(lo, hi)]
            story_case["start_s"], story_case["end_s"] = lo, hi
            story_case["story_windows"] = [[lo, hi]]
        lf_start = lf_windows[0][0]
        lf_end = lf_windows[-1][1]
        used_s = sum(e - s for s, e in lf_windows)

        # Window finishing/widening/cropping must not silently change the
        # evidence the selector and independent text check actually reviewed.
        item, _selection_transcript = self._selection_source(docket, case)
        try:
            case["source_selection_receipt"] = source_selection.require_current(
                case.get("_source_selection"), item, creative_direction(),
                actual_windows=[[a, b] for a, b in lf_windows])
            source_selection.require_story_spans(case["source_selection_receipt"],
                                                 [[a,b] for a,b in lf_windows])
        except source_selection.SelectionHold as exc:
            raise EditorialHoldError(str(exc)) from exc
        story_case["source_selection_receipt"] = case["source_selection_receipt"]

        if len(lf_windows) > 1:
            log.info(
                "  case: %d sittings — %s (recessed and recalled; all are rendered)",
                len(lf_windows),
                ", ".join(f"{hhmmss(s)}–{hhmmss(e)}" for s, e in lf_windows),
            )

        # FLOOR PRE-CHECK, before the review folder, the download and any model
        # call: when the padded sittings plus the sting are already under the
        # long-form floor, the long-form can only be held (longform.build_longform
        # applies the same floor after its cuts), so the case is a Short-only case
        # from the start. bHAuH5U4NYI:8338 (228 s) died on this after its
        # download. A MOMENT has no long-form floor.
        if workflow == "full_pair":
            # The sting before anything is downloaded: SPEC §4 has no
            # long-form without it, so a missing asset must stop the case
            # here, not after the download and the packaging model calls.
            sting = longform.resolve_sting(lf_cfg)
            floor_s = max(longform.SPEC_MIN_S, float(lf_cfg.get("min_duration_s", longform.SPEC_MIN_S)))
            if (case.get("source") != "moments" and used_s < floor_s
                    and used_s + render.probe_duration(sting) < floor_s):
                log.info("  floor: %.0fs of hearing is under the %.0fs long-form floor — "
                         "producing the Short only", used_s, floor_s)
                workflow = "short_only"

        review_dir = self._review_dir(docket, case, workflow)
        self._prepare_review_dir(review_dir, workflow)
        review_dir.mkdir(parents=True, exist_ok=True)
        attempt["review_dir"] = review_dir
        attempt["workflow"] = workflow

        # Provenance for whichever manifest this attempt writes (SAFETY R7).
        self._manifest_transcript = _transcript_provenance(transcript)
        meta = _docket_meta(docket)

        # DISK PRE-CHECK before the download (speed audit 2026-10-12): the same check and
        # threshold _short_banger runs before the render (output.short.min_free_gb on the review
        # and temp drives), moved ahead of the 5-15 min download, the hearing ASR and the model
        # calls. Three attempts on 2026-10-12 died on a full C: only after all of that work.
        # _short_banger still checks again before the render, in case the disk filled meanwhile.
        # Off switch: output.short.disk_preflight_early: false.
        if sh_cfg.get("disk_preflight_early", True):
            import tempfile as _tempfile
            render.disk_preflight([review_dir, _tempfile.gettempdir()],
                                  float(sh_cfg.get("min_free_gb", 3.0)))

        log.info(
            "  download: section %s–%s (%.1f min span, %.1f min used, "
            "not the full %.1f hr stream)",
            hhmmss(lf_start), hhmmss(lf_end),
            (lf_end - lf_start) / 60, used_s / 60, docket.duration_s / 3600,
        )
        if source_media is None:
            dl = dict(lf_cfg.get("download") or {})
            # A long span is faster as one fragment-parallel fetch of the whole docket, cut
            # locally, than as yt-dlp's throttled ranged section fetch (render.download_section).
            # Off switch: output.longform.download.full_docket: false.
            full_min_s = (float(dl.get("full_docket_min_span_s", render.FULL_DOCKET_MIN_SPAN_S))
                          if dl.get("full_docket", True) else None)
            source, offset = render.download_section(
                docket.video_id, lf_start, lf_end, work / f"{case_key.replace(':', '_')}.mp4",
                min_height=int(dl.get("min_height", render.SECTION_MIN_HEIGHT)),
                clients=dl.get("player_clients"),
                margin_s=float(dl.get("margin_s", render.SECTION_MARGIN_S)),
                full_docket_min_s=full_min_s,
                full_docket_min_free_gb=float(dl.get("full_docket_min_free_gb",
                                                     render.FULL_DOCKET_MIN_FREE_GB)),
            )
        else:
            source, offset = Path(source_media[0]).resolve(), float(source_media[1])
            info = readiness.probe_video(source)
            if offset > lf_start or offset + info["duration_s"] < lf_end:
                raise ValueError("resumed source does not cover the full hearing render window")

        # The hearing's own words from the audio (local faster-whisper large-v3) replace the
        # YouTube auto-captions inside the render window: the captions misheard "meth and
        # vitamins" as "math and veteran", carry no speakers and lag the sound (Of3WRJrWw0U:6925,
        # 2026-09-29). Captions still fill words whisper never heard. Recorded, never silent.
        if self.cfg.get("analysis.hearing_asr.enabled", True):
            from . import hearing_asr
            try:
                transcript, asr_rec = hearing_asr.hearing_transcript(
                    transcript, source, offset, max(lf_start, offset),
                    min(lf_end, offset + render.probe_duration(source)), cache_dir=work / "asr")
            except Exception as exc:  # noqa: BLE001 - the captions stand
                asr_rec = {"used": False, "error": f"{type(exc).__name__}: {exc}"}
                log.warning("  hearing_asr: FAILED (%s) - captions stand", exc)
            self._manifest_transcript = {**_transcript_provenance(transcript),
                                         "hearing_asr": {k: v for k, v in asr_rec.items() if k != "listened_again"}}

        from .short_repair import save_transcript_snapshot
        from .transcribe import Transcript
        if isinstance(transcript, Transcript):
            self._manifest_transcript = {**(self._manifest_transcript or {}),
                                         **save_transcript_snapshot(transcript, review_dir)}

        if workflow == "short_only":
            return self._produce_short_only(docket, case, story_case, case_key,
                                            transcript, source, offset, review_dir, sh_cfg)

        # The SHORT's framing. Unchanged: the Short editors own it, and it is
        # separate from the long-form's logo-excluding crop, which
        # longform.build_longform plans for itself regardless of this flag.
        crop = None
        bg_crop = None
        if sh_cfg.get("autocrop", True):
            crop = render.detect_content_crop(source)
            log.info("  framing: %s", f"letterbox stripped -> {crop}" if crop
                     else "no baked-in letterbox detected")
            # A backdrop can use a crop the foreground cannot — see render_short.
            bg_crop = crop or render.detect_content_crop(source, min_agreement=0.25)
            if bg_crop and not crop:
                log.info("  framing: backdrop de-letterboxed -> %s", bg_crop)

        result: dict[str, Any] = {
            "case_key": case_key,
            "review_dir": review_dir,
            "longform": None,
            "short": None,
        }

        # THE SHORT FIRST, from the source already on disk: it is the product
        # that posts fastest, and nothing after it (long-form floor, long-form
        # gate, thumbnail generation) may take it down with it.
        # bHAuH5U4NYI:8338 lost its Short to a LongformHold and GUOzwzGiPYU:4661
        # to a thumbnail CoverGenError when the Short came last.
        #
        # ONE editor (spec §4, 2026-09-28): the banger route.
        # The Short is edited BEFORE the titles: one plan. The packaging sells
        # the story the Short's edit tells (its question, hook and payoff); the
        # Short needs nothing from the package but its title, set after.
        story_case = self._with_case_file(review_dir, case_key, docket.video_id, source, offset, story_case)
        self._short_banger(source, offset, story_case, case_key, {"short_title": ""}, review_dir,
                           sh_cfg, crop, bg_crop, transcript, result)

        from . import locked_packaging
        log.info("  Short copy: title + cover words selling the Short's story")
        produced = locked_packaging.produce(self.analyzer, transcript, story_case, case_key,
                                            review_dir, _short_story(result))
        pkg = _short_copy_only(produced)
        result["package"] = pkg
        # The Short cover stamp is 1-5 words, checked before the long-form render.
        from . import cover_gen
        if pkg.get("packaging_mode") == locked_packaging.VERSION:
            try:
                cover_gen.require_cover_text(pkg.get("short_cover_text"))
            except cover_gen.CoverGenError as exc:
                result.setdefault("packaging_held", {"reason": str(exc)})
        if not pkg["hook_verified"]:
            log.warning(
                "  package: hook line not found verbatim in transcript — "
                "CONTENT_SPEC §6 requires titles the clip proves. Flagging for review."
            )
        pkg["tags"] = metadata.case_tags(
            self.cfg.get("packaging.longform.tags", []), story_case, produced,
        )
        self._title_short(pkg, result)
        # Keep the locked copy reviewable even if a later media render fails.
        self._write_packaging_txt(review_dir, docket, story_case, pkg, {"case_key": case_key})
        # The long-form title + thumbnails: the case-file package (tools/package_case.py,
        # spec/SPEC.md section 5), the only method (Nathan 2026-09-29: "kill the older
        # version your version is it"). It runs before the long-form is saved so its
        # title is the stored one; when it fails the long-form waits untitled.
        self._case_package(review_dir, case_key, docket.video_id, source, offset, result, story_case)
        case_pkg = readiness.case_package_block(result)
        lf_title = case_pkg["title"] if case_pkg else UNTITLED_LONGFORM

        # THE LONG-FORM: one entry point (src/boydclips/longform.py). It plans
        # the court-call start, the Zoom-logo crop, SPEC §4's only two cuts
        # (black screen, explicit call-back), the story-led duration, the -14 LUFS
        # master and the watermark spot, renders once, and gates the finished
        # file. Source-backed arguments and disposition cannot be cut for length.
        #
        # With a Short in hand, a long-form that is held or fails makes the case
        # Short-only: the reason is recorded (manifest longform_held, REVIEW.txt)
        # and the error goes no further. Without a Short it raises as before.
        #
        # A MOMENT is a short, not a long-form (claude/MOMENTS.md), so the
        # long-form floor does not apply to it; the ceiling and every other
        # check still do.
        is_moment = case.get("source") == "moments"
        try:
            lf_record = longform.build_longform(
                source=source, offset=offset, windows=lf_windows, words=transcript.words,
                lf_cfg=lf_cfg, out_path=review_dir / "longform.mp4", case=story_case,
                is_moment=is_moment, mute_spans=mute_spans(case),
            )
        except Exception as exc:
            if not result.get("short"):
                raise
            held = isinstance(exc, longform.LongformHold)
            log.warning("  long-form %s (%s: %s); the Short stands, case is Short-only",
                        "held" if held else "failed", type(exc).__name__, exc)
            result["workflow"] = "short_only"
            result["longform_held"] = {
                "status": "held" if held else "failed",
                "error_type": type(exc).__name__,
                "reason": str(exc)[:4000],
                "short_end_card_warning": (
                    "short.mp4 ends on the 'FULL VIDEO OUT NOW' end card but NO long-form "
                    "exists: do not post this Short as-is"),
            }
        else:
            lf_path = Path(lf_record["file_path"])
            lf_duration = float(lf_record["duration_s"])
            lf_clip_id = self.store.save_clip(
                case_key, "longform", lf_path, lf_duration,
                lf_title, "", SPEC_VERSION,
            )

            lf_description = self.cfg.require("packaging.longform.description_template").format(
                summary=pkg["summary"],
                proceeding_type=_proceeding_label(case["proceeding_type"]),
                court=self.cfg.require("source.court"),
                docket_date=docket.docket_date or "unknown",
                source_url=docket.url,
                start_timestamp=hhmmss(case["start_s"]),
            )
            self.store.set_clip_description(lf_clip_id, lf_description)

            timeline = dict(lf_record.get("source_timeline") or {})
            if timeline.get("source_path") and Path(timeline["source_path"]).is_file():
                timeline["source_sha256"] = readiness.sha256_file(Path(timeline["source_path"]))
            result["longform"] = {
                "clip_id": lf_clip_id,
                "file_path": str(lf_path),
                "title": lf_title,
                "description": lf_description,
                "duration_s": lf_duration,
                "tags": pkg["tags"],
                # Story-preserving cap plan (None when the case fit the cap).
                "cap_fit": lf_record.get("cap_fit"),
                # R49 cold open actually rendered (span None = skipped, with the reason).
                "coldopen": lf_record.get("coldopen"),
                # SPEC §4 evidence, per clip: where the body entered (or why
                # "court is calling" was not found), the crop and the logo it
                # excludes, every cut and why, the master, the gate.
                "court_call": lf_record.get("court_call"),
                "frame": lf_record.get("frame"),
                "watermark": lf_record.get("watermark"),
                "cuts": lf_record.get("cuts"),
                "loudness": lf_record.get("loudness"),
                "gate": lf_record.get("gate"),
                "source_timeline": timeline,
            }

        # CONTENT review aid: the full downloaded case section as a clean 9:16
        # file (tools/make_vertical_source.py) so the case can be recut by hand.
        # It is cut from the SAME downloaded source as the long-form — never the
        # short's window — and, like the audio masterer, a failure is reported
        # rather than fatal: the rest of the package still assembles.
        result["vertical_source"] = self._vertical_source(source, review_dir, sh_cfg)

        # Thumbnails last. outputs.thumbnail is the case-file package (its A/B/C
        # are generated later by `boyd package DIR --approve`); the Short cover
        # step is prepared from a real frame (cover_gen) and bound to the Short.
        # A failure here is recorded in outputs.thumbnail and the renders stand.
        result["thumbnail"] = (self._case_package_thumbnail(result) if case_pkg else
                               {"error": "no case-file package: "
                                         + str((result.get("case_package") or {}).get("error") or "not run")
                                         + "; run boyd package DIR"})
        try:
            if result.get("packaging_held"):
                pass
            elif result["longform"]:
                if result.get("short"):
                    # Packaging only: source portraits, no rerender or changes to the edit.
                    self._default_short_cover(source, offset, story_case, review_dir, pkg, result)
            else:
                result["short"]["vertical_thumbnail"] = self._short_only_cover(
                    source, offset, {**story_case, "defendant_face_px": result.get("defendant_face_px")},
                    review_dir, pkg, Path(result["short"]["file_path"]))
        except Exception as exc:
            log.error("  Short cover failed (recorded; the renders stand): %s: %s", type(exc).__name__, exc)
            if result.get("short"):
                result["short"]["vertical_thumbnail"] = {"error": f"{type(exc).__name__}: {exc}"[:4000]}
        self._write_manifest(review_dir, docket, story_case, pkg, result, source=source, offset=offset)
        self._copy_review_package(review_dir, result)
        self._house_plan(review_dir, result)     # after the Short is delivered; plans only, never renders
        return result

    def _produce_short_only(self, docket: discover.Docket, case: dict[str, Any],
                            story_case: dict[str, Any], case_key: str, transcript: Any,
                            source: Path, offset: float, review_dir: Path,
                            sh_cfg: dict[str, Any]) -> dict[str, Any]:
        """Render one review Short from the existing editor without pair packaging."""
        from . import payoff_editor

        pkg = payoff_editor.packaging_evidence(story_case, transcript.words)
        if not pkg["hook_verified"]:
            raise EditorialHoldError(f"{case_key}: no source-backed Short hook")
        pkg["workflow"] = "short_only"
        for unused in LONGFORM_ONLY_KEYS:
            pkg.pop(unused, None)

        # ONE editor (spec §4): the banger route. The end card is
        # render_short's own always-on stage.
        short_cfg = dict(sh_cfg)
        short_cfg["punch_ins"] = {**dict(short_cfg.get("punch_ins") or {}), "enabled": True}
        captions_cfg = dict(short_cfg.get("captions") or {})
        captions_cfg["rail"] = {**dict(captions_cfg.get("rail") or {}),
                                "mode": "karaoke", "active_color": "&H000000FF"}
        short_cfg["captions"] = captions_cfg
        short_case = dict(story_case)
        short_case.pop("approved_vertical_thumbnail", None)
        result: dict[str, Any] = {"workflow": "short_only", "case_key": case_key,
                                  "review_dir": review_dir, "package": pkg,
                                  "longform": None, "short": None}
        crop = render.detect_content_crop(source) if short_cfg.get("autocrop", True) else None
        bg_crop = crop or (render.detect_content_crop(source, min_agreement=0.25)
                           if short_cfg.get("autocrop", True) else None)
        short_case = self._with_case_file(review_dir, case_key, docket.video_id, source, offset, short_case, concepts=False)
        self._short_banger(source, offset, short_case, case_key, pkg, review_dir,
                          short_cfg, crop, bg_crop, transcript, result)
        if not result.get("short"):
            reason = (result.get("short_editor") or {}).get("refusal") or "no complete Short story"
            raise EditorialHoldError(f"{case_key}: {reason}")
        beats = (result["short"].get("edit_plan") or {}).get("beats") or []
        opening = beats[0] if beats else {}
        if opening.get("text"):
            rendered_hook = censor(str(opening["text"]).strip())
            pkg["hook_line"] = rendered_hook
            pkg["hook_verified"] = True
            evidence = list(pkg.get("transcript_evidence") or [])
            evidence.insert(0, {"start_s": opening.get("start_s"), "end_s": opening.get("end_s"),
                                "quote": rendered_hook, "role": "rendered_opening"})
            pkg["transcript_evidence"] = evidence
        ending = str(beats[-1].get("text") or "") if beats else ""
        if re.search(r"\b(?:and then|and|but|because|if|when|or)\s*[,;:]?\s*$", ending, re.I):
            raise EditorialHoldError(f"{case_key}: Short ends mid-thought: {ending[-80:]}")
        # Title and cover: the same brain copy + click check + ordered-time
        # grounding as a full run, written after the edit so they sell the
        # story the Short tells.
        from . import locked_packaging
        try:
            copy = locked_packaging.produce(self.analyzer, transcript, story_case, case_key, review_dir,
                                            _short_story(result))
        except ValueError as exc:
            raise EditorialHoldError(f"{case_key}: Short copy failed: {exc}") from exc
        for key in ("short_title", "short_cover_text", "brain_titles", "click_check", "defendant_look",
                    "short_story", "angle_match"):
            if copy.get(key) is not None:
                pkg[key] = copy[key]
        self._title_short(pkg, result)
        result["short"]["vertical_thumbnail"] = (
            {"held": result["packaging_held"]["reason"]} if result.get("packaging_held") else
            self._short_only_cover(source, offset, {**story_case, "defendant_face_px": result.get("defendant_face_px")},
                                   review_dir, pkg, Path(result["short"]["file_path"])))
        result["vertical_source"] = self._vertical_source(source, review_dir, short_cfg)
        if not (result["vertical_source"] or {}).get("file_path"):
            raise RuntimeError("Short-only vertical source failed; review bundle is incomplete")
        self._write_short_only_manifest(review_dir, docket, story_case, source, offset, pkg, result)
        self._copy_review_package(review_dir, result)
        return result

    def _short_only_cover(self, source: Path, offset: float, case: dict[str, Any],
                          review_dir: Path, pkg: dict[str, Any], short_path: Path) -> dict[str, Any]:
        """One vertical cover step from the real frame (the Moore recipe),
        PENDING until `boyd thumbs ... --approve`; nothing is generated here."""
        from . import cover_gen
        cfg = dict(self.cfg.get("packaging.thumbnail", {}) or {})
        try:
            cover_gen.prepare(source, offset, case, pkg, review_dir, cfg)
        except ValueError as exc:
            raise EditorialHoldError(f"Short cover cannot be prepared: {exc}") from exc
        return cover_gen.bind_cover(review_dir, pkg, short_path)

    def _write_short_only_manifest(self, review_dir: Path, docket: discover.Docket,
                                   case: dict[str, Any], source: Path, offset: float,
                                   pkg: dict[str, Any], result: dict[str, Any]) -> None:
        short = result["short"]
        vertical = result["vertical_source"]
        cover = short["vertical_thumbnail"]
        # The source ranges the Short keeps, for the reviewer to check against the stream.
        source_ranges = []
        for row in (short.get("edit_plan") or {}).get("segments") or []:
            try:
                start_s, end_s = float(row[0]), float(row[1])
            except (TypeError, ValueError, IndexError):
                continue
            if float(case["start_s"]) <= start_s < end_s <= float(case["end_s"]):
                source_ranges.append((start_s, end_s))
        manifest = {"spec_version": SPEC_VERSION, "workflow": "short_only",
                    "status": "candidate", "review_required": True, "generated_at": _now(),
                    "source": {"video_id": docket.video_id, "url": docket.url,
                               "title": docket.title, "docket_date": docket.docket_date,
                               "session": docket.session,
                               "stream_kind": getattr(docket, "stream_kind", None),
                               "file_path": str(source.resolve()),
                               "sha256": readiness.sha256_file(source), "offset_s": offset},
                    "transcript": self._transcript_record(result),
                    "source_selection": case.get("source_selection_receipt"),
                    "source_selection_artifact": case.get("source_selection_artifact"),
                    "case": {"case_key": result["case_key"], "start_s": case["start_s"],
                             "end_s": case["end_s"], "story_windows": case.get("story_windows")},
                    "packaging": pkg, "short_editor": result.get("short_editor"),
                    "packaging_held": result.get("packaging_held"),
                    "case_package": result.get("case_package"),
                    "presentation": {"wrapper": False, "narration": False,
                                     "added_sfx": "end card whoosh", "end_card": (result.get("short_editor") or {}).get("end_card", {}).get("text"),
                                     "karaoke": "red", "punch_ins": True},
                    "outputs": {"short": short, "vertical_source": vertical,
                                "short_cover": cover},
                    "sha256": {"short.mp4": readiness.sha256_file(Path(short["file_path"])),
                               "vertical_source.mp4": (readiness.sha256_file(Path(vertical["file_path"]))
                                                       if vertical.get("file_path") else None),
                               # None while the generated cover waits for approval
                               "short_cover.png": (readiness.sha256_file(Path(cover["file_path"]))
                                                   if cover.get("file_path") else None)}}
        (review_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [f"SHORT-ONLY REVIEW — {docket.video_id}",
                  f"Case: {result['case_key']}",
                  ("Source ranges kept: " + ", ".join(f"{a:.3f}-{b:.3f}s" for a, b in source_ranges)
                   if source_ranges else "Source ranges kept: none recorded in the edit plan"),
                  f"Source: {docket.url}", f"Source section: {source.resolve()} (offset {offset:.3f}s)",
                 f"Short: short.mp4 ({short['duration_s']:.3f}s)",
                 f"Title candidate: {short['title']}",
                 (f"Cover: HELD - {cover['held']}" if cover.get("held")
                  else f"Cover: {Path(cover['file_path']).name} ({pkg['short_cover_text']})" if cover.get("file_path")
                  else f"Cover: generation PENDING ({pkg['short_cover_text']}) - nothing generated; "
                       f"approve with: {cover.get('approve_command') or 'boyd thumbs --manifest <manifest> --approve'}"),
                 (f"Vertical source: {vertical['file_path']} (full downloaded case section)"
                  if vertical.get("file_path") else "Vertical source: not requested for this repair"),
                 "Edit plan: short_plan.json and short_plan.txt",
                 _opening_check_line((result.get("short_editor") or {}).get("opening_check")),
                 f"Visual QC: {(result.get('short_editor') or {}).get('visual_qc', {}).get('contact_sheet')}",
                 *render_watch.review_lines((result.get("short_editor") or {}).get("render_watch"))]
        (review_dir / "REVIEW.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _case_package(self, review_dir: Path, case_key: str, video_id: str, source: Path, offset: float,
                      result: dict[str, Any], case: dict[str, Any] | None = None) -> None:
        """Title + thumbnail plan by the approved case-file method (spec/SPEC.md section 5):
        tools/package_case.py reads the whole hearing and writes CASE_FILE.md, concepts.json,
        the chosen frames and PACKAGE.txt. Spends no image credits - generation waits for
        `boyd package DIR --approve`. Non-fatal: the renders stand if it fails.

        Runs BEFORE the long-form is saved, so its title becomes the long-form
        title. It is the only long-form title + thumbnail method (Nathan
        2026-09-29: "kill the older version your version is it"). The manifest
        may not exist yet, so the defendant-name rule package_case._guard reads
        from it is re-checked here against the case itself."""
        if not self.cfg.get("packaging.case_package.enabled", True):
            return
        import importlib.util
        spec = importlib.util.spec_from_file_location("package_case", Path(__file__).resolve().parents[2]
                                                      / "tools" / "package_case.py")
        try:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            plan = mod.run_after_render(Path(review_dir), case_key, video_id, Path(source), float(offset))
            title = censor(" ".join(str(plan["concepts"]["title"]).split()))
            thumb_text = censor(" ".join(str(plan["concepts"]["thumb_text"]).split()))
            from .case_names import _name_terms
            for term in _name_terms(case or {}):
                if any(re.search(rf"\b{re.escape(term)}\b", text, re.I) for text in (title, thumb_text)):
                    (Path(review_dir) / "PACKAGE.txt").write_text(
                        "TITLE + THUMBNAIL: refused - the case-file concept uses the defendant's name; "
                        "rerun: boyd package DIR --redo\n", encoding="utf-8")
                    raise ValueError("case-file concept uses the defendant's name; rewrite it")
            # three angles, each its own Test & Compare pair (2026-09-29)
            slot_pairs = {k: {"title": censor(" ".join(str(v["title"]).split())),
                              "thumb_text": censor(" ".join(str(v["thumb_text"]).split()))}
                          for k, v in (plan.get("slots") or {}).items()}
            result["case_package"] = {"title": title, "thumb_text": thumb_text, "slots": slot_pairs,
                                      "dir": str(mod._package_dir(Path(review_dir))),
                                      "review_dir": str(Path(review_dir)),
                                      "mode": readiness.CASE_PACKAGE_MODE}
            # UPLOAD.txt and PACKAGING.txt lead with this title (_write_packaging_txt).
            log.info("  package: %s | %s", plan["concepts"]["thumb_text"], plan["concepts"]["title"])
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - recorded, the renders stand
            log.error("  case package failed (recorded; renders stand): %s: %s", type(exc).__name__, exc)
            result["case_package"] = {"error": f"{type(exc).__name__}: {exc}"[:2000]}

    def _house_plan(self, review_dir: Path, result: dict[str, Any]) -> None:
        """The house-style long-form PLAN (spec/HOUSE_EDIT.md), with output.longform.house_edit on and the
        case-file package made: tools/house_prep.py + tools/house_plan.py into the <date>_<vid>_<start>_house
        folder beside the review folder. Never renders - a person reads PLAN_REVIEW.txt first, then runs
        `boyd house DIR --stage render`. Nathan 2026-09-29: "okay so every video from now on will be made like
        that?" -> "okay then can you do that surgecily?".

        Non-fatal by design: it runs after the Short is written and delivered, and whatever happens (planned,
        skipped, failed) is recorded in result["house_longform"], manifest.json and one REVIEW.txt line."""
        try:
            if self.cfg.get("output.longform.house_edit", False) is not True:
                return
            # each house tool is bounded: prep + plan took ~37 min on a 10-minute case (2026-09-30); a hung
            # faster-whisper, ffmpeg or brain call must not stall every later case of the run
            timeout = float(self.cfg.get("output.longform.house_step_timeout_s", 7200))
        except Exception:  # noqa: BLE001 - a config stub without a two-argument .get: treat as off
            return
        review_dir = Path(review_dir)
        house = None
        try:
            from . import house                  # inside the try: a broken or missing house.py is recorded, not raised
            kept = house.reviewed_plan(house.house_dir(review_dir)) if readiness.case_package_block(result) else None
            if kept:
                hdir = house.house_dir(review_dir)
                block = {"status": "kept_reviewed", "reason": kept, "house_dir": str(hdir),
                         "plan": str(hdir / house.PLAN_NAME), "plan_review": str(hdir / house.REVIEW_NAME)}
                line = (f"House long-form plan exists and was reviewed ({kept}); not re-planned: "
                        f"{hdir / house.PLAN_NAME} - boyd house {hdir} --stage render")
            elif not readiness.case_package_block(result):
                why = (result.get("case_package") or {}).get("error") or "not run"
                block = {"status": "skipped", "reason": f"no case-file package ({why})"[:2000]}
                line = (f"House long-form plan: not made - no case-file package ({why})"[:600]
                        + f"; after `boyd package {review_dir} --redo`: boyd house {review_dir} --stage all")
            else:
                hdir = house.house_dir(review_dir)
                log.info("  house long-form: prep + plan -> %s (logs there; no render)", hdir)
                blockers = kept_now = False
                try:
                    house.prep_and_plan(review_dir, log_dir=hdir, timeout=timeout)
                except house.HouseStepError as exc:
                    if house.is_plan_blockers(exc):
                        blockers = True              # plan written; checks it could not repair are listed
                    elif house.is_plan_kept(exc):
                        kept_now = True              # house_plan found a reviewed plan and left it alone
                    else:
                        raise
                block = {"status": "kept_reviewed" if kept_now else "planned_with_blockers" if blockers else "planned",
                         "house_dir": str(hdir), "plan": str(hdir / house.PLAN_NAME),
                         "plan_review": str(hdir / house.REVIEW_NAME)}
                line = (f"House long-form plan exists and was reviewed; not re-planned: {hdir / house.PLAN_NAME} - "
                        f"boyd house {hdir} --stage render" if kept_now else
                        f"House long-form plan ready WITH BLOCKERS: {hdir / house.REVIEW_NAME} - fix the blockers "
                        f"listed at its top, then: boyd house {hdir} --stage render" if blockers else
                        f"House long-form plan ready: {hdir / house.REVIEW_NAME} - review, then: "
                        f"boyd house {hdir} --stage render")
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - recorded; the Short and the package stand
            log.error("  house long-form plan failed (recorded; the Short stands): %s: %s", type(exc).__name__, exc)
            refusal = (house.prep_refusal(house.house_dir(review_dir))
                       if house is not None and isinstance(exc, house.HouseStepError) and exc.step == "prep"
                       and exc.returncode == 2 else None)
            block = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:2000],
                     **({"prep_refusal": refusal} if refusal else {})}
            line = (f"House long-form plan FAILED - {type(exc).__name__}: {exc}"[:600]
                    + (f" (prep refused: {refusal})"[:400] if refusal else "")
                    + f"; the Short stands. Rerun: boyd house {review_dir} --stage all")
        result["house_longform"] = block
        try:
            with open(review_dir / "REVIEW.txt", "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            manifest_path = review_dir / "manifest.json"
            if manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["house_longform"] = block
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001 - the record is best-effort, the renders stand
            log.warning("  house long-form: could not record %s in REVIEW.txt/manifest: %s", block.get("status"), exc)

    def _with_case_file(self, review_dir: Path, case_key: str, video_id: str, source: Path, offset: float,
                        case: dict[str, Any], *, concepts: bool = True) -> dict[str, Any]:
        """The whole-hearing CASE_FILE.md, written BEFORE the Short edit so the editor
        cuts from the story, not from one scored moment (2026-09-29: the nurse Short
        came out 19 s and missed the hook's second sentence until the story was known).
        The same file then feeds the thumbnails (run_after_render reuses it). Non-fatal:
        without it the editor works as before."""
        if not self.cfg.get("packaging.case_package.enabled", True):
            return case
        import importlib.util
        try:
            spec = importlib.util.spec_from_file_location("package_case", Path(__file__).resolve().parents[2]
                                                          / "tools" / "package_case.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            review_dir = Path(review_dir)
            review_dir.mkdir(parents=True, exist_ok=True)
            stored_hearing = self.store.get_case(case_key)
            hearing = stored_hearing if isinstance(stored_hearing, dict) else case
            (review_dir / "package_input.json").write_text(json.dumps({
                "case_key": case_key, "video": video_id, "section": str(source), "offset": float(offset),
                "hearing_context": {k: hearing.get(k) for k in
                    ("start_s", "end_s", "defendant_name", "cause_number", "guilt_posture", "summary", "safety")},
                "short_plan": str(review_dir / "short_plan.txt"),
                "transcript": str(review_dir / "source_transcript.json")
                    if (review_dir / "source_transcript.json").is_file() else
                    str(Path(__file__).resolve().parents[2] / "work" / video_id
                        / f"{video_id}.transcript.json")}, indent=1), encoding="utf-8")
            cf = mod._package_dir(review_dir) / "CASE_FILE.md"
            if not cf.is_file():
                mod.casefile(review_dir, concepts=concepts)
            text = cf.read_text(encoding="utf-8") if cf.is_file() else ""
            if text:
                log.info("  case file -> Short editor (%d chars)", len(text))
                return {**case, "case_file": text}
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - the Short still edits without it
            log.warning("  case file unavailable for the Short edit: %s: %s", type(exc).__name__, exc)
        return case

    def _copy_review_package(self, review_dir: Path, result: dict[str, Any]) -> dict[str, Any]:
        """Best-effort copy of the finished review files to the desktop inbox.

        This is deliberately the last step and deliberately non-fatal: a full
        inbox, missing drive or permission error is reported in the returned
        result and the log, while the rendered review bundle stays untouched.
        """
        review_dir = Path(review_dir)
        # A long-form that failed its gate stays in the review folder for
        # inspection; it does not go to the inbox.
        sources: list[tuple[str, Path]] = [
            *([] if result.get("longform_held") else [("longform.mp4", review_dir / "longform.mp4")]),
            ("short.mp4", review_dir / "short.mp4"),
            ("vertical_source.mp4", review_dir / "vertical_source.mp4"),
            ("PACKAGING.txt", review_dir / "PACKAGING.txt"),
            ("PACKAGE.txt", review_dir / "PACKAGE.txt"),
        ]
        # The case-file package (tools/package_case.py): its A/B/C.jpg, TITLE.txt
        # and CASE_FILE.md go to the inbox when present.
        pkg_dir = review_dir.parent / (review_dir.name.replace("_short_only", "") + "_package")
        case_block = readiness.case_package_block(result)
        if case_block:
            pkg_dir = Path(case_block["dir"])
        pkg_images = [pkg_dir / f"{label}.jpg" for label in "ABC" if (pkg_dir / f"{label}.jpg").is_file()]
        sources.extend((path.name, path) for path in pkg_images)
        sources.extend((name, pkg_dir / name) for name in ("TITLE.txt", "CASE_FILE.md")
                       if (pkg_dir / name).is_file())
        # The Short cover waiting for approval: put its PENDING note in front of
        # Nathan. Once generated, the note is stale and the rerun below removes it.
        from . import cover_gen
        cover_block = (result.get("short") or {}).get("vertical_thumbnail") or {}
        pending = cover_block.get("generation_status") == cover_gen.PENDING
        if pending and (review_dir / "thumbs" / "PENDING.md").is_file():
            sources.append(("SHORT-COVER-PENDING.md", review_dir / "thumbs" / "PENDING.md"))
        sources.append(("UPLOAD.txt", review_dir / "UPLOAD.txt"))
        sources.append(("SHORT_DESCRIPTION.txt", review_dir / "SHORT_DESCRIPTION.txt"))
        sources.append(("thumbnail_copy.json", review_dir / "thumbnail_copy.json"))
        if result.get("workflow") == "short_only":
            sources.extend((name, review_dir / name) for name in
                           ("manifest.json", "REVIEW.txt", "short_plan.json", "short_plan.txt"))
        cover=((result.get("short") or {}).get("vertical_thumbnail") or {}).get("file_path")
        if cover:
            sources.append((f"short_cover{Path(cover).suffix.lower() or '.png'}",Path(cover)))
        elif (review_dir/"short_cover.png").is_file():
            sources.append(("short_cover.png",review_dir/"short_cover.png"))
        sources = list(dict(sources).items())

        def copy_to(root: Path) -> dict[str, Any]:
            destination = Path(root) / review_dir.name
            copied: dict[str, str] = {}
            errors: list[str] = []
            current_names = {
                name for name, source in sources if source.is_file()
            }
            for name, source in sources:
                if not source.is_file():
                    if Path(name).stem in {"A","B","C","short_cover"}:
                        errors.append(f"{name}: required packaging file missing")
                    continue
                try:
                    destination.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination / name)
                    copied[name] = str((destination / name).resolve())
                except Exception as exc:
                    errors.append(f"{name}: {exc}")
                    log.warning(
                        "  review inbox copy failed for %s (%s); review bundle is intact",
                        name, exc,
                    )
            # A rerun replaces this managed package. Remove prior media only
            # after every current file copied successfully, so a partial copy
            # never destroys the last usable desktop package.
            if not errors and destination.is_dir():
                managed_names = {
                    "longform.mp4", "short.mp4", "vertical_source.mp4", "PACKAGING.txt",
                    "THUMBNAILS-PENDING.md", "SHORT-COVER-PENDING.md", "SHORT_DESCRIPTION.txt",
                }
                image_suffixes = {".jpg", ".jpeg", ".png", ".webp"}
                for old in destination.iterdir():
                    if not old.is_file() or old.name in current_names:
                        continue
                    if old.name in managed_names or old.suffix.lower() in image_suffixes:
                        old.unlink()
            if copied:
                log.info("  review inbox copy -> %s (%d file(s))", destination, len(copied))
            if errors:
                log.warning("  review inbox copy incomplete -> %s: %s", destination, "; ".join(errors))
            return {"destination": str(destination), "copied": copied, "errors": errors}

        report = copy_to(REVIEW_INBOX)
        today_report = copy_to(BOYD_TODAY_INBOX)
        report.update({
            "today_destination": today_report["destination"],
            "today_copied": today_report["copied"],
            "today_errors": today_report["errors"],
        })
        from .upload_packaging import deliver_images, retire_current
        cover_file = next((p for p in (review_dir / "short_cover.jpg", review_dir / "short_cover.png")
                           if p.is_file()), None)
        if case_block and len(pkg_images) == 3 and cover_file is not None:
            # Also expose the four current images directly in BOYD TODAY.
            report["packaging_delivery"] = deliver_images(
                review_dir, Path(today_report["destination"]), BOYD_TODAY_INBOX, "A", pkg_dir)
        else:
            # Nothing complete yet: the root must not keep another case's images.
            retire_current(BOYD_TODAY_INBOX)
        result["review_copy"] = report
        return report

    def _write_packaging_txt(
        self,
        review_dir: Path,
        docket: discover.Docket,
        case: dict[str, Any],
        pkg: dict[str, Any],
        result: dict[str, Any],
    ) -> Path:
        """Write model-free, paste-ready context for Nathan's Grok Bot, plus
        UPLOAD.txt and (once the Short exists) SHORT_DESCRIPTION.txt."""
        start_s = float(case["start_s"])
        start_text = str(int(start_s)) if start_s.is_integer() else str(start_s)

        what_happens = next(
            (
                str(value).strip().replace("\r", " ").replace("\n", " ")
                for value in (
                    pkg.get("summary"),
                    pkg.get("short_title"),
                    _proceeding_label(str(case["proceeding_type"]))
                    if case.get("proceeding_type") else None,
                )
                if value and str(value).strip()
            ),
            "UNKNOWN",
        )
        # Real names on disk: the generated Short cover is .jpg.
        cover_name = next((f"short_cover{ext}" for ext in (".jpg", ".png")
                           if (review_dir / f"short_cover{ext}").is_file()), None)
        files = [name for name in ("longform.mp4", "short.mp4", "vertical_source.mp4") if (review_dir/name).is_file()]
        files += [cover_name] if cover_name else []
        # The long-form title + thumbnails: the case-file package, the only method
        # (spec/SPEC.md section 5; the old A/B/C route was retired 2026-09-29).
        case_pkg = readiness.case_package_block(result)
        pkg_dir = Path(case_pkg["dir"]) if case_pkg else None
        pkg_images = ([name for name in ("A.jpg", "B.jpg", "C.jpg") if (pkg_dir / name).is_file()]
                      if pkg_dir else [])
        if case_pkg:
            files += [str(pkg_dir / name) for name in pkg_images]
            approve = f'boyd package "{case_pkg.get("review_dir") or review_dir}" --approve'
            slot_lines = [f"{k}: {censor(str(v['thumb_text']))}  |  {censor(str(v['title']))}"
                          for k, v in (case_pkg.get("slots") or {}).items()]
            head = [
                f"TITLE: {censor(str(case_pkg['title']).strip())}",
                f"THUMBNAIL WORDS: {censor(str(case_pkg['thumb_text']).strip())}",
                *slot_lines,
                f"THUMBNAILS: A.jpg, B.jpg, C.jpg in {pkg_dir}"
                + ("" if len(pkg_images) == 3 else f" - not generated yet ({approve}, spends image credits)"),
                f"CASE FILE: {pkg_dir / 'CASE_FILE.md'}",
            ]
            long_title = case_pkg["title"]
        else:
            approve = f'boyd package "{review_dir}"'
            why = (result.get("case_package") or {}).get("error") or "not run"
            head = [f"TITLE + THUMBNAILS: case-file package missing ({censor(str(why))[:300]}) - run: {approve}"]
            long_title = None
        # No CASE: line - it carried the defendant's name into a text surface.
        lines = [
            *head,
            f"VIDEO: {docket.video_id}:{start_text}",
            f"WHAT HAPPENS: {censor(what_happens)}",
            f'BEST LINE: "{censor(str(pkg.get("hook_line") or "UNKNOWN").strip())}"',
            f"LONG TITLE: {censor(str(long_title or 'PENDING - case-file package').strip())}",
            f"SHORT TITLE: {censor(str(pkg.get('short_title') or 'UNKNOWN').strip())}",
            "FILES:",
            *(f"- {name}" for name in files),
            f"SHORT_COVER: {censor(str(pkg.get('short_cover_text') or 'UNKNOWN').strip())}",
        ]
        path = review_dir / "PACKAGING.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        if case_pkg:
            suggestion = (f"Title: {censor(str(case_pkg['title']).strip())}\n"
                          f"Thumbnail: A.jpg from {pkg_dir}"
                          + ("" if len(pkg_images) == 3 else f" (not generated yet: {approve})") + "\n")
            compare = ("Test & Compare on that one video with the case-file thumbnails A.jpg, B.jpg, C.jpg "
                       f"from {pkg_dir} (the same title on all three). If it is unavailable, post A.jpg.\n")
        else:
            suggestion = f"No title or thumbnails yet: the case-file package is missing ({approve}).\n"
            compare = ""
        short_steps = ""
        if (review_dir / "short.mp4").is_file():
            short_title = censor(str(pkg.get("short_title") or "UNKNOWN").strip())
            (review_dir / "SHORT_DESCRIPTION.txt").write_text(
                self.cfg.require("packaging.short.description_template").format(
                    hook_line=censor(str(pkg.get("hook_line") or "").strip()),
                    longform_url="PASTE-LONG-FORM-URL-HERE",
                    court=self.cfg.require("source.court"),
                    hashtags=self.cfg.get("packaging.short.hashtags", "")),
                encoding="utf-8")
            short_steps = (
                "\nSHORT, after the long-form is up:\n"
                "Upload short.mp4 as its own video. Not Made for Kids.\n"
                f"Title: {short_title}\n"
                f"Cover: {cover_name or 'short_cover (not generated yet)'}\n"
                "Description: SHORT_DESCRIPTION.txt - replace PASTE-LONG-FORM-URL-HERE "
                "with the long-form's URL first.\n")
        (review_dir / "UPLOAD.txt").write_text(
            "Upload longform.mp4 once. Not Made for Kids.\n"
            + suggestion
            + compare
            + short_steps,
            encoding="utf-8")
        return path

    def refresh_review_package(self, manifest_path: Path) -> dict[str, Any]:
        """After `boyd thumbs --approve`: rewrite PACKAGING/UPLOAD/SHORT_DESCRIPTION
        from the manifest and redeliver the Desktop copies with the new images."""
        manifest_path = Path(manifest_path)
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        outputs = data.get("outputs") or {}
        result = {"thumbnail": outputs.get("thumbnail") or {}, "short": outputs.get("short"),
                  "workflow": data.get("workflow"), "case_package": data.get("case_package")}
        if data.get("workflow") != "short_only":         # short-only runs write no PACKAGING.txt
            docket = discover.Docket((data.get("source") or {}).get("video_id") or "UNKNOWN", "", 0, "", "unknown")
            self._write_packaging_txt(manifest_path.parent, docket, data.get("case") or {},
                                      data.get("packaging") or {}, result)
        return self._copy_review_package(manifest_path.parent, result)

    def _vertical_source(self, source: Path, review_dir: Path,
                         sh_cfg: dict[str, Any]) -> dict[str, Any] | None:
        """review_dir/vertical_source.mp4 — the full downloaded case section as
        a caption-free, CTA-free 9:16 file for manual recutting.

        Built by tools/make_vertical_source.py from the same DOWNLOADED source
        the long-form is cut from, not the short's window. It makes no model
        calls and adds no captions, CTA, punch-ins or intro — the measured Zoom
        tiles, stacked 50/50, and nothing else. A failure is reported (and
        printed in REVIEW.txt) instead of destroying the review package.
        """
        out_path = review_dir / "vertical_source.mp4"
        try:
            import sys as _sys
            tools = Path(__file__).resolve().parents[2] / "tools"
            if str(tools) not in _sys.path:
                _sys.path.insert(0, str(tools))
            import make_vertical_source  # noqa: WPS433
            make_vertical_source.make_vertical_source(source, out_path, cfg=dict(sh_cfg))
            log.info("  review: vertical source (full case, 9:16) -> %s", out_path.name)
            return {
                "file_path": str(out_path),
                "duration_s": render.probe_duration(out_path),
                "sha256": readiness.sha256_file(out_path),
                "source_path": str(Path(source).resolve()),
                "note": "whole downloaded case source; no captions, CTA, punch-ins or intro",
            }
        except Exception as exc:
            log.warning("  review: vertical source unavailable (%s) — continuing without it", exc)
            return {"error": str(exc)}

    # ------------------------------------------------------- short: THE route

    def _short_banger(self, source: Path, offset: float, case: dict[str, Any], case_key: str,
                      pkg: dict[str, Any], review_dir: Path, sh_cfg: dict[str, Any],
                      crop: str | None, bg_crop: str | None, transcript: Any,
                      result: dict[str, Any]) -> None:
        """THE Short (spec/SPEC.md §4, 2026-09-28), built around case["banger"].

        1. plan on the transcript alone (payoff_editor BANGER_SHORT_V1);
        2. Boyd's and the defendant's tiles by face recognition on frames
           INSIDE that plan (short_tiles) - refused when unverified;
        3. word times measured on the source audio (short_align);
        4. a speaker for every word (diarize.attribute_words: voices tied to
           the identified faces, '>>' turns) - refused when too many unknown;
        5. the final plan with the measured times and speakers;
        6. defendant on top, Boyd on the bottom; punch-ins on the key lines,
           on the speaker's tile; the end card in the overlay layout;
        7. 2-4 word red-karaoke cards, each on its speaker's side of the split,
           never shown before the word is spoken;
        8. one render (end card + whoosh always on), mastered;
        9. QC: render, visual, caption sides on the rendered frames, the
           reveal gate on the RENDERED audio (0 early words), the end card and
           whoosh, and the ONE validator (short_validator). Any failure is an
           editorial HOLD with the reason; nothing is shipped half-checked.
        10. watch the render (render_watch): a vision brain call reviews the
           frames with the plan; a critical issue is a HOLD.
        """
        from . import captions, layout, short_align, short_tiles, short_validator
        from . import payoff_editor as editor
        rec = result.setdefault("short_editor", {})
        rec.update({"ruleset": editor.RULESET, "editor": "banger", "ok": False, "refusal": None,
                    "case_key": case_key})
        # "FULL VIDEO OUT NOW" only when a long-form exists or this run is making one; a Short-only
        # case (and a repair of one) ends on the brand card (2026-10-07, mother repair regression)
        has_longform = cta.result_has_longform(result)
        sh_cfg = cta.with_end_card_text(sh_cfg, has_longform)
        rec["end_card_rule"] = {"has_longform": has_longform, "text": sh_cfg["end_card"]["text"]}
        # fail before any work when the review or temp drive cannot hold the render (output.short.min_free_gb)
        import tempfile as _tempfile
        rec["disk_free_gb"] = render.disk_preflight([review_dir, _tempfile.gettempdir()],
                                                    float(sh_cfg.get("min_free_gb", 3.0)))
        w_px, _h_px = sh_cfg.get("resolution", [1080, 1920])
        pcfg = _banger_plan_cfg(sh_cfg)
        cap_cfg = dict(sh_cfg.get("captions", {}))
        cap_cfg.update(dict(cap_cfg.pop("rail", {}) or {}))
        cap_cfg = captions.resolve_style(cap_cfg)

        def record_plan(plan: Any) -> None:
            (review_dir / "short_plan.txt").write_text(editor.describe(plan), encoding="utf-8")
            (review_dir / "short_plan.json").write_text(
                json.dumps(plan.as_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            rec.update({"plan_ok": plan.ok, "total": round(plan.duration_s, 3), "anchor": plan.anchor,
                        "source_segments": [[s.start_s, s.end_s] for s in plan.segments],
                        "interior_cuts": plan.interior_cuts, "banger": plan.banger})

        def hold(reason: str, plan: Any = None) -> None:
            if plan is not None:
                record_plan(plan)
            rec["ok"] = False
            rec["refusal"] = reason
            (review_dir / "short_render_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            log.error("  short: HOLD - %s", reason)

        words = transcript.words
        # 0. the silences, measured on the audio: every cut edge, dead-air trim,
        #    caption pause and reveal time is checked against these, never
        #    against word timestamps alone (2026-09-28 crowbar audit)
        silence_db = float(pcfg.get("silence_db", editor.BANGER_DEFAULTS["silence_db"]))
        min_sil = float(pcfg.get("min_silence_s", editor.BANGER_DEFAULTS["min_silence_s"]))
        pcfg["verified_audio_silences"] = [[a + offset, b + offset] for a, b in
                                           render.detect_silences(source, noise_db=silence_db, min_silence_s=min_sil)]
        rec["silences"] = {"count": len(pcfg["verified_audio_silences"]), "noise_db": silence_db, "min_s": min_sil}
        # 1. the transcript-only plan: which stretch of the hearing
        pre = editor.plan_short(case, case_key, words, pcfg, brain_trims=bool(sh_cfg.get("brain_edit", True)))
        rec["transcript_plan"] = {"ok": pre.ok, "refusal": pre.refusal, "duration_s": round(pre.duration_s, 3)}
        if not pre.ok:
            return hold(pre.refusal, pre)
        if not case.get("banger") and pre.banger:
            case = {**case, "banger": pre.banger}          # the case file's anchor (not stored)
        src_len = render.probe_duration(source)
        lo, hi = short_measured_region(case, offset, src_len, pre.segments[0].start_s,
                                       pre.segments[-1].end_s, pcfg, bool(sh_cfg.get("brain_edit", True)))
        region = (lo, hi)
        rec["region"] = [round(lo, 3), round(hi, 3)]

        # 2. the tiles, by who is in them
        span_a, span_b = pre.segments[0].start_s, pre.segments[-1].end_s
        probe = []
        for seg in pre.segments:
            probe += [seg.start_s + 0.4 * seg.duration]
        probe = sorted(probe)
        if len(probe) < 10:
            probe = sorted(set(probe + [span_a + (span_b - span_a) * (k + 0.5) / 10 for k in range(10)]))
        probe = [t for t in probe if offset <= t <= offset + src_len][:14]

        def speaking(boyd_face: Any, faces: dict[int, Any]) -> dict[int, float]:
            # Who talks during the banger exchange itself first: over the whole
            # region counsel arguing the plea out-talked the defendant
            # (Of3WRJrWw0U:6925, 2026-09-29: 1.35 for counsel vs 0.65 over 141 s,
            # and counsel was framed as the defendant). The region - the same one
            # as the attribution below, so its ECAPA pass is shared - decides
            # only when the exchange cannot (a margin under 0.15).
            # the rule cut can be a few seconds of Boyd alone (Of3WRJrWw0U:6925:
            # 9.8 s), so the banger's own exchange is always inside the window
            named = getattr(self, "_defendant_x", None)
            if named is not None:
                # boyd run --defendant-x: the operator named the face; the one
                # nearest that x speaks, the rest do not
                pick = min(faces, key=lambda k: abs(float(faces[k][0]) + float(faces[k][2]) / 2 - named))
                return {k: (1.0 if k == pick else 0.0) for k in faces}
            bg = case.get("banger") or {}
            a = min(span_a, float(bg.get("start_s", span_a)))
            b = max(span_b, float(bg.get("end_s", span_b)))
            span = (max(lo, a - 2.0), min(hi, b + 2.0))
            near = diarize.speaking_scores(source, offset, span, boyd_face, faces) or {}
            vals = sorted((v for v in near.values() if v is not None), reverse=True)
            if len(vals) >= 2 and vals[0] - vals[1] >= 0.15:
                return near
            return diarize.speaking_scores(source, offset, region, boyd_face, faces)

        # The hearing's defendant name lets a unique matching Zoom label decide the top tile
        # (short_tiles._name_matches). It was never passed, so TI8CT3gNQhk:6771 (2026-10-12) put
        # "Brenna-CourtReporter" on top by speaking score instead of "187th Hudgins".
        name = str(case.get("defendant_name") or "")
        tiles = short_tiles.identify(source, offset, probe, speech_activity=speaking,
                                     defendant_name=name if name.lower() not in ("", "unknown", "?") else None)
        rec["tiles"] = tiles.as_dict()
        if not tiles.ok:
            return hold(f"tiles: {tiles.refusal}", pre)
        log.info("  tiles: defendant %s (top, %s) | Boyd %s (bottom, cosine %.2f in %d/%d frames)",
                 tiles.defendant.crop, tiles.defendant_method, tiles.boyd.crop, tiles.boyd_score,
                 tiles.boyd_frames, tiles.frames)

        # 3. word times measured on the audio
        try:
            aligned, align_rec = short_align.align_region(source, offset, words, region, review_dir,
                                                          str(sh_cfg.get("align_model", short_align.DEFAULT_MODEL)))
        except Exception as exc:  # noqa: BLE001
            rec["alignment"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            return hold(f"word alignment unavailable ({exc}) - the highlight cannot be timed to the audio", pre)
        rec["alignment"] = {"ok": True, **align_rec}
        log.info("  timing: %s; %d/%d words matched, caption start median %+.3fs (p95 |%.3f|s)",
                 align_rec.get("method"), align_rec.get("matched", 0), align_rec.get("words", 0),
                 align_rec.get("median_delta_s", 0.0), align_rec.get("p95_abs_delta_s", 0.0))

        # 4. who says each word
        idx = [i for i, w in enumerate(aligned) if region[0] <= w.t <= region[1]]
        # the cover picks the same person (thumbnail.near_in_tile)
        result["defendant_face_px"] = list(tiles.defendant_face) if tiles.defendant_face else None
        att = diarize.attribute_words(source, offset, aligned, idx, region, tiles.boyd_face, tiles.defendant_face)
        if case.get("speaker_overrides"):
            # reviewed corrections only (case_overrides.json), recorded word by word
            rec["speaker_overrides"] = diarize.apply_speaker_overrides(att.labels, aligned, case["speaker_overrides"])
        rec["speakers"] = att.as_dict()
        (review_dir / "speakers_words.json").write_text(json.dumps(att.evidence, indent=0), encoding="utf-8")
        if not (att.record.get("diarization") or {}).get("ok"):
            log.warning("  speakers: diarisation FAILED (%s) - recorded; lips carry the attribution",
                        (att.record.get("diarization") or {}).get("error"))

        # 5. the final plan: measured times, known speakers
        # The brain's retention edit (output.short.brain_edit; the rule cut is
        # the guardrailed fallback and is what the pre-plan above used).
        choose = None
        edit_tries: list[dict[str, Any]] = []
        if sh_cfg.get("brain_edit", True) and callable(getattr(self.analyzer, "short_edit", None)):
            def choose(rows, err):
                # every reply and the guardrail feedback it was given, saved for review (burrito repair
                # 2026-10-07: a previous edit that today's guards reject left no trace of the brain's tries)
                entry: dict[str, Any] = {"try": len(edit_tries) + 1, "feedback_given": err or None,
                                         "rows_offered": len(rows),
                                         "rows": [{"n": r.get("n"), "start_s": r.get("start_s"),
                                                   "speaker": r.get("speaker"), "text": str(r.get("text"))[:90]}
                                                  for r in rows]}
                edit_tries.append(entry)
                try:
                    entry["reply"] = self.analyzer.short_edit(case, rows, err)
                except Exception as exc:  # noqa: BLE001 - recorded, then raised to the editor as before
                    entry["error"] = f"{type(exc).__name__}: {exc}"
                    raise
                finally:
                    (review_dir / "brain_edit_tries.json").write_text(
                        json.dumps(edit_tries, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                return entry["reply"]
        watch = (self.analyzer.short_watch
                 if choose is not None and callable(getattr(self.analyzer, "short_watch", None)) else None)
        if choose is None and case.get("edit_request"):
            # a repair edits the selected story with the brain; the rule cut around the stored banger
            # would be a different Short (the transcript-only pre-plan above is only the window)
            return hold("repair refused: no edit brain to apply the requested correction; "
                        "a repair never substitutes the rule cut", pre)
        # the stranger test of the opening line (payoff_editor.COLD_CHECK_PROMPT); only with the brain edit
        cold_check = (self.analyzer.short_cold_check
                      if choose is not None and callable(getattr(self.analyzer, "short_cold_check", None)) else None)
        plan = editor.plan_short(case, case_key, aligned, pcfg, speakers=att.labels, choose=choose, watch=watch,
                                 cold_check=cold_check)
        rec["opening_check"] = (plan.story or {}).get("opening_check")
        plan.speakers_method = att.method
        if not plan.ok:
            return hold(plan.refusal, plan)
        editor.verify_continuity(plan, aligned, case, pcfg)          # raises on any drift
        unknown = sum(1 for x in plan.word_stream if x["speaker"] == "unknown") / max(1, len(plan.word_stream))
        rec["speakers"]["unknown_in_short"] = round(unknown, 3)
        max_unknown = float(sh_cfg.get("max_unknown_speaker_frac", 0.2))
        if unknown > max_unknown:
            return hold(f"{unknown:.0%} of the Short's words have no speaker (ceiling {max_unknown:.0%}; "
                        f"method: {att.method})", plan)
        # Current direction permits the strongest clear opening from any
        # source speaker. The existing cold check tests stranger context;
        # requiring Boyd here discarded valid lawyer/defendant exchanges.
        record_plan(plan)
        log.info("  plan: %.1fs around the banger, %d line(s), %d cut(s), ending on the %s",
                 plan.duration_s, len(plan.beats), len(plan.interior_cuts), plan.anchor.get("kind"))

        # Optional opening, chosen for the story rather than attached to every
        # case. Prepare before body rendering so missing voice approval does
        # not waste an expensive render. Dialogue mode performs no asset work.
        from . import narrated_open
        opening_choice = plan.story.get("opening") or {"mode": "dialogue", "reason": "source exchange"}
        opening_path = None
        rec["opening"] = dict(opening_choice)
        if opening_choice.get("mode") == "narrated":
            try:
                manifest = narrated_open.prepare(opening_choice, review_dir / "narrated_open",
                    source, offset, plan.segments[0].start_s,
                    {"defendant": [tiles.defendant.x, tiles.defendant.y, tiles.defendant.w, tiles.defendant.h],
                     "boyd": [tiles.boyd.x, tiles.boyd.y, tiles.boyd.w, tiles.boyd.h]},
                    {"defendant": tiles.defendant_face, "boyd": tiles.boyd_face},
                    sh_cfg["watermark"], approve_voice=bool(getattr(self, "_approve_opening_voice", False)))
                opening_path = review_dir / "narrated_open" / "opening_vertical.mp4"
                rec["opening"]["render"] = narrated_open.render(manifest, opening_path, "vertical")
            except Exception as exc:
                return hold(f"chosen narrated opening unavailable ({exc})", plan)

        # 6. the composition: defendant top, Boyd bottom; punch-ins; the end card
        tile_map = tiles.tile_map
        anchors = self._subject_anchors(source, offset, plan, tiles.crops, review_dir, tile_map,
                                        subject_faces={"top": tiles.defendant_face})
        plan_d = plan.as_dict()
        focus, punch = layout.banger_punch_plan(plan_d, sh_cfg)
        comp = layout.compose(focus, punch, tiles.crops, tile_map, anchors, sh_cfg, tracks=anchors.get("tracks"),
                              segments=[(s.start_s, s.end_s) for s in plan.segments])
        try:
            end_card = cta.end_card_plan(sh_cfg, plan.duration_s, editor.speech_end_s(plan, pcfg))
        except FileNotFoundError as exc:
            return hold(str(exc), plan)
        overlay = layout.overlay_layout(cap_cfg, sh_cfg, self._watermark_size(sh_cfg, w_px), sides=True,
                                        end_card=end_card)
        checks = layout.composition_checks(comp, overlay, require_end_card=True,
                                           end_card_text=cta.end_card_cfg(sh_cfg)['text'])
        flags = [bool(s["punch"]) for s in comp["segments"]]
        punch_runs = sum(1 for k, p in enumerate(flags) if p and (k == 0 or not flags[k - 1]))
        rec["composition"] = {k: v for k, v in comp.items() if not k.startswith("_")}
        rec["presentation"] = {"segment_focus": focus, "segment_punch": punch}
        rec["punch_ins"] = {"count": punch_runs,
                            "lines": [{"text": b["text"], "speaker": b.get("punch_speaker"), "start_s": b["start_s"]}
                                      for b in plan.beats if b.get("key")]}
        rec["overlay"] = overlay
        rec["composition_checks"] = checks
        # the like + subscribe nudge after the good lines (engage.py, Nathan
        # 2026-09-29); never while the top tile is punched in
        from . import engage
        top_punched, t_out = [], 0.0
        for seg_layout, seg in zip(comp["segments"], plan.segments):
            d_seg = float(seg.end_s) - float(seg.start_s)
            if seg_layout.get("punch") == "top":
                top_punched.append((t_out, t_out + d_seg))
            t_out += d_seg
        top_faces = layout.top_face_boxes([seg.top for seg in comp["_segments"]], tiles.crops[0],
                                          (anchors.get("tracks") or {}).get("top") or [],
                                          [(s.start_s, s.end_s) for s in plan.segments])
        engage_starts = engage.plan(plan.beats, plan.segments, plan.duration_s, end_card.get("start_s"),
                                    top_punched, sh_cfg, top_faces=top_faces)
        rec["engage"] = {"starts_s": engage_starts, "box": engage.box(engage.cfg_of(sh_cfg)).as_dict()}
        # each failed check WITH what it measured: "top_subject_centered" alone left a held Short undiagnosable
        # (2026-10-04, pizza case: two holds, no numbers anywhere on disk)
        bad = [c["check"] + " (" + ", ".join(f"{k}={c[k]}" for k in ("value", "want", "residual", "segment",
                                                                      "at_zoom_cap", "upscale", "blur_fill_frac")
                                            if k in c) + ")" for c in checks if not c["ok"]]
        if not overlay["ok"] or bad:
            return hold("layout QC failed: " + "; ".join(([f"overlay {overlay['collisions']}"]
                                                          if not overlay["ok"] else []) + bad), plan)

        # 7-8. captions (2-4 word cards, on the speaker's side, never early:
        #      the word stream is placed on the measured sound and every
        #      measured pause >= pause_break_s ends a card) and the render
        #      (per-camera grade, the fixed stack, end card + whoosh after the
        #      last word), mastered. The reveal gate reads the RENDERED audio.
        windows = [(seg.top.spec, seg.bottom.spec) for seg in comp["_segments"]]
        color_cfg = dict(sh_cfg.get("color") or {})
        clarity_cfg = dict(sh_cfg.get("clarity") or {})
        # Per-video, per-camera picture fixes MEASURED on frames of this Short's
        # own span (Nathan 2026-10-05, "A: tame the hot spots"): the highlight
        # roll-off per tile (highlights.py, "" for a camera with no hot spots)
        # and the Zoom name label hidden on the source frame before every
        # window crop (zoom_label.py; not found -> nothing hidden, recorded).
        from . import highlights as _hl, zoom_label as _zl
        hl_cfg = _hl.cfg_of(color_cfg.get("highlights"))
        # the common floor grade runs after the tiles: its contrast would lift
        # the rolled-off whites back into clipping, so the ceiling allows for it
        hl_cfg["post_contrast"] = _hl.contrast_of(render.short_grade_filter(sh_cfg))
        hide_labels = bool(sh_cfg.get("hide_zoom_labels", False))
        measured: tuple[str | None, str | None] = (None, None)
        if hl_cfg["enabled"] or hide_labels:
            pic_times = _hl.sample_times([(float(s.start_s) - offset, float(s.end_s) - offset) for s in plan.segments],
                                         int(hl_cfg["samples"]))
            pic_frames = _hl.sample_frames(source, pic_times)
            pic_rec: dict[str, Any] = {"sample_times_s": pic_times, "frames": len(pic_frames)}
            if hl_cfg["enabled"]:
                hl_tiles = _hl.plan_tiles(source, pic_times, tiles.crops[:2], hl_cfg, frames=pic_frames)
                measured = (hl_tiles[0]["filter"], hl_tiles[1]["filter"])
                pic_rec["highlights"] = {"defendant": _hl.public(hl_tiles[0]), "boyd": _hl.public(hl_tiles[1])}
            labels = _zl.detect(pic_frames, tiles.crops[:2], enabled=hide_labels)
            pic_rec["zoom_labels"] = {"defendant": labels[0], "boyd": labels[1]}
            windows = _zl.wrap_windows(windows, _zl.boxes_of(labels))
            rec["picture"] = pic_rec
        tile_filters = (render.camera_grade_filter(color_cfg, "defendant", measured[0]),
                        render.camera_grade_filter(color_cfg, "boyd", measured[1]))
        tile_post = (render.camera_clarity_filter(clarity_cfg, "defendant"), render.camera_clarity_filter(clarity_cfg, "boyd"))
        sh_cfg["vertical_mode"] = "duo_fill"          # the fixed 50/50 stack, never a letterbox
        sh_path = review_dir / "short.mp4"
        ass_path = review_dir / "captions.ass"
        import sys as _sys
        tools = str(Path(__file__).resolve().parents[2] / "tools")
        if tools not in _sys.path:
            _sys.path.insert(0, tools)
        import check_reveal  # noqa: WPS433

        # SAFETY_RULES R3: contact details are muted in the audio, and the
        # words inside a muted span get no caption.
        mutes = mute_spans(case)
        stream = unmuted_words(plan.word_stream, mutes)
        rec["mutes"] = {"source_s": [list(m) for m in mutes],
                        "output_s": [list(m) for m in render.map_spans_to_timeline(mutes, plan.segments)],
                        "captions_dropped": len(plan.word_stream) - len(stream)}
        sh_duration = cards = card = None

        def render_and_qc() -> str | None:
            """7-9 on the current word stream: captions, render, QC. Returns a
            hold reason or None; run again after a render-watch caption fix."""
            nonlocal sh_duration, cards, card
            stream = unmuted_words(plan.word_stream, mutes)
            # Caption proof (caption_proof.py; Nathan 2026-10-05, "the subtitles correct"): names masked, the AI
            # proofread checked by a second listen of the audio, profanity censored. A name left in the text or
            # an unverified required fix holds the Short. Cached per stream in review_dir: a render-watch
            # re-render does not ask the AI again. Before the hard breaks: a fix can change the word count.
            proof_cfg = dict(sh_cfg.get("caption_proof") or {})
            if proof_cfg.get("enabled", False):
                from . import caption_proof
                stream, proof_rep = caption_proof.proof(
                    stream, analyzer=self.analyzer, case=case, review_dir=review_dir, source=source,
                    offset=offset, cfg=proof_cfg, segments=[(s.start_s, s.end_s) for s in plan.segments])
                rec["caption_proof"] = proof_rep
                (review_dir / "CAPTION_PROOF.txt").write_text(
                    "\n".join(caption_proof.review_lines(proof_rep)) + "\n", encoding="utf-8")
                if not proof_rep["ok"]:
                    return "caption proof: " + str(proof_rep["hold"])
            if case.get("word_fixes"):
                # reviewed corrections (case_overrides.json), after the proof so it cannot veto them
                stream, rec["word_fixes"] = captions.apply_word_fixes(stream, case["word_fixes"])
                missed = [f for f in rec["word_fixes"] if not f["applied"]]
                if missed:
                    return ("a reviewed caption fix found no word: "
                            + "; ".join(f"{f['heard']!r} @ {f['source_s']:.2f}s" for f in missed))
            hard = sorted(editor.caption_hard_breaks(plan, stream, pcfg, words=aligned))
            for attempt in (1, 2):
                cres = captions.plan_captions(stream, cap_cfg, hard, None)
                # Captions 2.0 (rail style: smart; a no-op for classic): punch words, loudness pops, speaker tags
                cres = captions.smart_pass(cres, stream, cap_cfg, hard, self.analyzer, review_dir, (source, offset), captions.face_rows(top_faces, layout.top_face_boxes([seg.bottom for seg in comp["_segments"]], tiles.crops[1], (anchors.get("tracks") or {}).get("bottom") or [], [(s.start_s, s.end_s) for s in plan.segments]), layout.DIVIDER_Y))
                rec["caption_smart"] = cres.get("smart")
                cards = cres["cards"]
                # no body caption over the end card (captions.clear_before)
                rec["captions_cleared_for_end_card"] = captions.clear_before(cards, end_card.get("start_s"), cap_cfg)
                cap_qc = captions.kinetic_qc(cards, cres["display"], cap_cfg, cres["hard_breaks"], cres["audit"])
                sizes = [c["end"] - c["start"] for c in cards]
                rec["captions"] = {"cards": len(cards), "mode": cap_cfg["mode"], "active_color": cap_cfg["active_color"],
                                   "words": len(stream), "displayed": len(cres["display"]),
                                   "card_words": {str(n): sizes.count(n) for n in sorted(set(sizes))},
                                   "sides": {s: sum(1 for c in cards if c.get("side") == s)
                                             for s in ("above", "below", "center")},
                                   "hard_breaks": cres["hard_breaks"], "qc": cap_qc,
                                   "reveal_lag_s": cap_cfg.get("reveal_lag_s")}
                rec["captions"]["moved_off_face"] = layout.boyd_captions_off_face(
                    cards, [seg.bottom for seg in comp["_segments"]], tiles.crops[1],
                    (anchors.get("tracks") or {}).get("bottom") or [],
                    [(s.start_s, s.end_s) for s in plan.segments], layout.caption_side_boxes(cap_cfg)[1])
                plan.captions = cards
                (review_dir / "caption_cards.json").write_text(json.dumps(cards, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                bad_caps = [g["gate"] for g in cap_qc if not g["ok"]]
                if bad_caps:
                    return "caption QC failed: " + ", ".join(bad_caps)
                centering = render.calibrate_caption_positions(cards, cap_cfg, plan.duration_s, ass_path)
                rec["captions"]["visual_center"] = {k: centering.get(k) for k in
                                                    ("max_error_px", "mean_error_px", "measured_phrases", "rounds")}
                rec["captions"]["side_check_layer"] = centering.get("side_check")
                if not (centering.get("side_check") or {}).get("ok"):
                    return ("caption side check failed on the caption layer: "
                            f"{(centering.get('side_check') or {}).get('failed')}")
                record_plan(plan)
                sh_duration = render.render_short(
                    source, offset, plan.segments, sh_cfg, ass_path, sh_path,
                    crop=crop, bg_crop=bg_crop, tile_crops=windows[0], duo_punch=windows,
                    duo_punch_filters=tile_filters, duo_punch_post=tile_post, end_card=end_card,
                    mute_spans=mutes, engage_starts=engage_starts,
                )
                loud = self._master_short_audio(sh_path, sh_cfg, speaker_words=plan.word_stream)
                if loud and loud.get("duration_s"):
                    sh_duration = float(loud["duration_s"])
                try:
                    env = check_reveal.envelope_db(cta._pcm(sh_path, sr=16000), 16000)
                    reveal_ok, reveal = check_reveal.voiced_gate(str(ass_path), env, active=cap_cfg["active_color"])
                except Exception as exc:  # noqa: BLE001
                    reveal_ok, reveal = False, {"ok": None, "error": f"{type(exc).__name__}: {exc}"}
                # A mark drawn before the voice (X4fifbLpvYs:4400: one red "IF"
                # of 158, 150 ms early) moves to the measured voice onset and the
                # captions are burned once more; only a mark that still lands on
                # silence holds the Short.
                early = reveal.get("early_marks") or []
                if reveal_ok or attempt == 2 or not early:
                    break
                lag = float(cap_cfg.get("reveal_lag_s") or 0.0)
                moved = 0
                for mark in early:
                    onset = check_reveal.voiced_onset(env, mark["t"], floor_db=check_reveal.speech_floor(env), max_s=1.2)   # whisper ran 0.7 s early on X4fi "if"
                    for w in stream:
                        if onset is not None and abs(w["t"] + lag - mark["t"]) <= 0.05 and onset - lag < w["e"]:
                            w["t"] = round(onset - lag, 3)
                            moved += 1
                rec["reveal_repair"] = {"early": len(early), "moved_words": moved}
                if not moved:
                    break
            rec["loudness"] = loud

            # 9. QC on the rendered file
            qc = self._short_render_qc(sh_path, sh_duration, plan, sh_cfg, hold_s=float(end_card.get("hold_s", 0.0)))
            vqc = render.visual_qc(sh_path, dict(plan_d, segment_focus=focus, segment_punch=punch), comp, overlay,
                                   checks, review_dir)
            side = render.caption_side_frames(sh_path, ass_path, cards, cap_cfg)
            card = cta.verify_end_card(sh_path, end_card, Path(end_card["ass_path"]))
            evidence = {
                "duration_s": round(float(sh_duration), 3),
                "layout": {"top": "defendant", "bottom": "boyd", "top_crop": tiles.defendant.crop,
                           "bottom_crop": tiles.boyd.crop, "defendant_method": tiles.defendant_method,
                           "mode": sh_cfg.get("vertical_mode")},
                "boyd_identity": rec["tiles"]["boyd_identity"],
                "end_card": {"text": card["text"], "expected_text": cta.end_card_cfg(sh_cfg)['text'],
                             "text_present": card["text_present"],
                             "whoosh_audible": card["whoosh_audible"], "whoosh": card["whoosh"],
                             "start_s": card["start_s"]},
            }
            verdict = short_validator.validate(evidence, float(sh_duration))
            rec.update({"render_qc": qc, "caption_sides": side, "end_card": card, "reveal": reveal,
                        "validator": verdict,
                        "visual_qc": {"contact_sheet": vqc.get("contact_sheet"), "ok": vqc.get("ok"),
                                      "checks": vqc.get("checks"), "frames": vqc.get("frames")}})
            failed = ([g["gate"] for g in qc if not g["ok"]] + [c["check"] for c in vqc.get("checks", []) if not c["ok"]]
                      + ([] if side["ok"] else [f"caption sides on the rendered frames ({side['detail']})"])
                      + ([] if reveal_ok else [f"reveal gate ({json.dumps(reveal, default=str)[:300]})"])
                      + verdict["problems"])
            if failed:
                return "Short QC failed: " + "; ".join(failed)
            return None

        why = render_and_qc()
        if why:
            return hold(why, plan)
        # 10. watch the render: a picky editor looks at the picture with the
        #     story (render_watch). A caption on the wrong half that the editor
        #     names word for word is relabelled and rendered once more; any
        #     other critical issue, or a second failure, holds.
        # A text-only brain cannot look at the rendered frames. That is a real
        # capability gap, not a reason to crash or to pass silently: the Short
        # below is still finished and delivered as a local review artifact, but
        # it is marked editorial-review-required and readiness refuses it until
        # a vision watch or a human watch exists (Nathan 2026-10-07).
        vision_reason = self._vision_watch_blocker() if sh_cfg.get("render_watch", True) else None
        if vision_reason:
            rec["render_watch"] = {"ok": None, "skipped": "vision_unavailable", "reason": vision_reason,
                                   **llm.routing(self.cfg, getattr(self.analyzer, "backend", None))}
            log.warning("  short: visual render watch skipped - %s", vision_reason)
        elif sh_cfg.get("render_watch", True):
            def watch_once() -> dict[str, Any]:
                try:
                    if not callable(getattr(self.analyzer, "render_watch", None)):
                        raise RuntimeError("the analyzer has no render_watch call")
                    return render_watch.watch(self.analyzer, sh_path, plan.as_dict(), float(sh_duration),
                                              review_dir, end_card_s=card.get("start_s"))
                except Exception as exc:  # noqa: BLE001
                    return {"ok": False, "critical": [], "error": f"{type(exc).__name__}: {exc}"}

            watched, repair, why = render_watch.watch_and_repair(watch_once, render_and_qc, plan.word_stream)
            if repair is not None:
                rec["render_watch_repair"] = repair
            rec["render_watch"] = {k: v for k, v in watched.items() if k != "raw"}
            if why:
                return hold(why, plan)
            if watched.get("error"):
                return hold(f"render watch could not run ({watched['error']})")
            if not watched["ok"]:
                return hold(render_watch.hold_reason(watched))
        # Speed-up is the LAST step, on the file every check above passed at
        # 1x: a uniform time-stretch (pitch kept) cannot move a caption off
        # its word. The 1x master stays beside it as short_1x.mp4. Nathan
        # 2026-09-29: "speed it up to 1.25 max" (rivals ran x1.08-1.35).
        # With output.short.delivery the same step is the Short's one upload
        # encode (render.deliver_short: speed-up + lanczos 1440x2560 + slow
        # high-bitrate x264) from the near-lossless 1x master, so the picture
        # goes through one lossy generation that counts instead of two.
        speed = min(float(sh_cfg.get("speed", 1.0)), SHORT_MAX_SPEED)
        delivery = render.short_delivery(sh_cfg)
        if speed > 1.0 or delivery:
            one = sh_path.with_name("short_1x.mp4")
            sh_path.replace(one)
            if delivery:
                rec["delivery"] = render.deliver_short(one, sh_path, speed, sh_cfg)
            else:
                render.speed_up(one, sh_path, speed)
            loud = self._master_short_audio(sh_path, sh_cfg)
            sh_duration = float((loud or {}).get("duration_s") or render.probe_duration(sh_path))
            rec["speed"] = {"factor": speed, "duration_1x_s": round(float(render.probe_duration(one)), 3),
                            "duration_s": round(sh_duration, 3), "loudness": loud}
            log.info("  short: x%.2f -> %.2fs%s (1x kept as short_1x.mp4)", speed, sh_duration,
                     ", delivered {width}x{height} {encoder} {preset} q{crf}".format(**rec["delivery"])
                     if delivery else "")
        if opening_path:
            body = sh_path.with_name("short_body.mp4")
            sh_path.replace(body)
            try:
                rec["opening"]["assembly"] = narrated_open.prepend(opening_path, body, sh_path)
                sh_duration = float(rec["opening"]["assembly"]["duration_s"])
                final_problems = short_validator.problems(rec["validator"]["evidence"], sh_duration)
                if final_problems:
                    return hold("joined Short validation: " + "; ".join(final_problems), plan)
                if vision_reason:
                    rec["opening"]["joined_review"] = {
                        "ok": None, "skipped": "vision_unavailable", "reason": vision_reason}
                elif sh_cfg.get("render_watch", True):
                    shift = float(rec["opening"]["assembly"]["opening_duration_s"])
                    final_plan = narrated_open.joined_watch_plan(plan.as_dict(), manifest, speed, shift)
                    final_review = review_dir / "narrated_open" / "joined_review"
                    final_review.mkdir(exist_ok=True)
                    watched = render_watch.watch(self.analyzer, sh_path, final_plan, sh_duration, final_review,
                        end_card_s=shift + float(card.get("start_s", 0.)) / speed)
                    rec["opening"]["joined_review"] = watched
                    if not watched["ok"]:
                        return hold("joined Short review: " + render_watch.hold_reason(watched), plan)
            except Exception as exc:
                # Preserve the checked body, but do not mislabel it as the
                # completed narrated version after an assembly failure.
                return hold(f"opening assembly failed ({exc}); body preserved at {body}", plan)
        rec["ok"] = True
        if vision_reason:
            # The export exists and passed every local check, but the vision
            # review that normally clears a Short did not run. Record it as an
            # unresolved editorial blocker so readiness/approval/publish refuse
            # and the daily record says review-required instead of Ready.
            rec["editorial_review"] = {
                "required": True,
                "reason": vision_reason,
                "blockers": [vision_reason],
                "review_artifacts": [
                    str(sh_path),
                    str(review_dir / "visual_qc_contact.jpg"),
                    str(review_dir / "short_plan.txt"),
                ],
            }
            (review_dir / "EDITORIAL_REVIEW_REQUIRED.txt").write_text(
                "EDITORIAL REVIEW REQUIRED\n\n"
                f"{vision_reason}\n\n"
                "This export passed the local/mechanical Short checks (render QC, visual QC,\n"
                "caption proof, validator). It has NOT had the visual render watch or a human\n"
                "listen. Review it on the phone with audio before approving or publishing.\n",
                encoding="utf-8")
        rec["floor"] = render.stamp_floor(sh_path)
        log.info("  short: %.2fs PASS - Boyd bottom (cos %.2f), %d cards %s, sides %s, %d punch-in(s), "
                 "0 early words, end card + whoosh (NCC %.2f)", sh_duration, tiles.boyd_score, len(cards),
                 rec["captions"]["card_words"], rec["captions"]["sides"], punch_runs,
                 card["whoosh"].get("ncc_peak", 0.0))
        sh_clip_id = self.store.save_clip(case_key, "short", sh_path, sh_duration, pkg["short_title"], "", SPEC_VERSION)
        result["short"] = {
            "clip_id": sh_clip_id, "file_path": str(sh_path), "title": pkg["short_title"],
            "description": "", "duration_s": sh_duration, "source_case_key": case_key,
            "edit_plan": plan.as_dict(), "vertical_thumbnail_required": True, "vertical_thumbnail": None,
        }
        (review_dir / "short_render_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # ------------------------------------------------------- short: helpers

    def _subject_anchors(self, source: Path, offset: float, plan: Any, tiles: tuple[str, str],
                         review_dir: Path, tile_map: dict[str, Any] | None = None,
                         subject_faces: dict[str, Any] | None = None) -> dict[str, Any]:
        """Where each person sits in their tile, MEASURED: YuNet faces
        (tools/identity.faces_in — the detector the thumbnail path already
        trusts) on frames sampled inside the kept ranges, the largest face
        inside each tile per frame. "top"/"bottom" are the median over all
        frames (the fallback and the CTA's reference); "tracks" keeps every
        frame's face with its source time so layout.compose frames each
        segment on its own subject (X4fifbLpvYs:4400: Boyd leaned down-left
        for 5 s and the Short-wide median left her 295 px off-centre). A frame
        every ~0.75 s inside every kept segment, at least one per segment.
        When no face is found in a tile the geometric fallback is used and
        recorded as such. `subject_faces` ({slot: source-pixel box}) names
        the person already identified in a tile (short_tiles: the lectern
        face that speaks); each frame then takes the face nearest that
        person, and a frame without them gives no sample rather than
        someone else's face."""
        from . import layout
        step = 0.75
        samples: list[float] = []
        for s in plan.segments:
            k = max(1, int(s.duration / step))
            samples += [s.start_s + (j + 0.5) * s.duration / k for j in range(k)]
        samples = sorted(set(round(t, 2) for t in samples))
        rects = [layout.parse_crop(t) for t in tiles]
        found: dict[str, list[tuple[float, float, float, float]]] = {"top": [], "bottom": []}
        tracks: dict[str, list[tuple[float, Any]]] = {"top": [], "bottom": []}
        try:
            import sys as _sys
            tools = Path(__file__).resolve().parents[2] / "tools"
            if str(tools) not in _sys.path:
                _sys.path.insert(0, str(tools))
            import cv2  # noqa: WPS433
            import identity  # noqa: WPS433
            probe = review_dir / "_anchor_probe.jpg"
            for t in samples:
                frame = render.extract_thumbnail(source, max(0.0, t - offset), probe)
                bgr = cv2.imread(str(frame))
                if bgr is None:
                    continue
                rows = identity.faces_in(bgr, score=0.6)
                for name, (tw, th, tx, ty) in zip(("top", "bottom"), rects):
                    inside = []
                    for r in rows:
                        x, y, w, h = (float(v) for v in r[:4])
                        cx, cy = x + w / 2.0, y + h / 2.0
                        if tx <= cx <= tx + tw and ty <= cy <= ty + th:
                            eye_y = (float(r[5]) + float(r[7])) / 2.0      # YuNet's two eye landmarks
                            inside.append((w, (cx - tx) / tw, (cy - ty) / th, w / tw, h / th, (eye_y - ty) / th))
                    role = "boyd" if (tile_map or {}).get("boyd") == name else "defendant"
                    ref = (subject_faces or {}).get(name)
                    pick = (nearest_face(inside, ref, (tw, th, tx, ty)) if ref
                            else choose_subject_face(inside, role))
                    if pick:
                        _w, fx, fy, fw, fh, efy = pick
                        found[name].append((fx, fy, fw, fh))
                        tracks[name].append((t, layout.Anchor(fx, fy, fw, fh, "yunet face", 1, efy)))
            try:
                probe.unlink()
            except OSError:
                pass
        except Exception as exc:
            log.info("  anchors: face detection unavailable (%s) — geometric fallback", exc)
        out: dict[str, Any] = {}
        for name in ("top", "bottom"):
            pts = found[name]
            if pts:
                med = lambda k: sorted(p[k] for p in pts)[len(pts) // 2]  # noqa: E731
                rule = ("the identified person's face" if (subject_faces or {}).get(name)
                        else "largest face" if (tile_map or {}).get("boyd") == name
                        else "lectern face (middle of 3+, left of 2), edges excluded")
                out[name] = layout.Anchor(med(0), med(1), med(2), med(3), f"yunet faces, {rule}, median of {len(pts)} frame(s)", len(pts))
            else:
                out[name] = layout.Anchor(0.5, 0.42, None, None, "geometric fallback (no face detected)", 0)
            log.info("  anchors: %s tile -> fx=%.3f fy=%.3f (%s)", name, out[name].fx, out[name].fy, out[name].source)
        out["tracks"] = tracks
        return out

    def _vision_watch_blocker(self) -> str | None:
        """Why the visual render watch cannot run on the active brain, else None.

        The watch attaches rendered frames to the model. A text-only backend
        (the `deepseek` profile pins the Codex CLI to api.deepseek.com) has no
        vision, so the honest outcome is a finished, review-required export -
        never a crash and never a silent pass (Nathan 2026-10-07).
        """
        backend = getattr(self.analyzer, "backend", None)
        if backend is None or getattr(backend, "supports_images", True):
            return None
        route = llm.routing(self.cfg, backend)
        return (f"the active brain cannot view images ({route['profile']}: "
                f"{route['backend']}/{route['model']}); the visual render watch "
                "needs a vision model")

    def _watermark_size(self, sh_cfg: dict[str, Any], w_px: int) -> tuple[float, float] | None:
        """The rendered watermark's size (width = watermark_width_frac of the
        canvas, height from the image), for the overlay layout. None when
        no watermark is configured."""
        raw = sh_cfg.get("watermark", render.DEFAULT_WATERMARK)
        if not raw:
            return None
        width = round(w_px * float(sh_cfg.get("watermark_width_frac", 0.11)))
        try:
            from PIL import Image
            with Image.open(str(raw)) as im:
                iw, ih = im.size
            return (float(width), float(width) * ih / max(1, iw))
        except Exception:
            return (float(width), float(width) * 0.6)

    def _master_short_audio(self, sh_path: Path, sh_cfg: dict[str, Any],
                            speaker_words: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        """Loudness-normalise the rendered short in place with the manual
        chain's masterer (tools/master_audio.py, -14 LUFS / -1.5 dBTP,
        video stream copied). The un-mastered render is kept beside it as
        short_raw.mp4. A failure is recorded here and the file is then
        refused by the loudness gate in _short_render_qc.

        With speaker_words (the plan's word_stream: output-time t/e and a
        speaker per word) and output.short.audio_clean.enabled, the bad mic
        is cleaned first (src/boydclips/audio_clean.py: per-speaker repair
        and level match, kept only when measured better; Nathan 2026-10-05
        "the audio good when it sucks"). Its record rides in the returned
        dict under "audio_clean". Without speaker_words (the speed-up pass,
        whose 1x input was already cleaned) nothing changes."""
        if not sh_cfg.get("master_audio", True):
            return None
        clean_rec: dict[str, Any] | None = None
        clean_path = sh_path.with_name("short_clean.mov")
        try:
            import sys as _sys
            tools = Path(__file__).resolve().parents[2] / "tools"
            if str(tools) not in _sys.path:
                _sys.path.insert(0, str(tools))
            import master_audio  # noqa: WPS433
            src = sh_path
            ac_cfg = dict(sh_cfg.get("audio_clean") or {})
            if speaker_words and ac_cfg.get("enabled", False):
                from . import audio_clean
                spans = audio_clean.spans_from_words(speaker_words)
                rec = audio_clean.process_file(sh_path, clean_path, spans,
                                               {k: v for k, v in ac_cfg.items() if k != "enabled"})
                clean_rec = audio_clean.summary(rec)
                if rec.get("kept") and clean_path.exists():
                    src = clean_path
                log.info("  audio: clean %s - %s", "KEPT" if src == clean_path else "not used",
                         clean_rec.get("reason"))
            dst = sh_path.with_name("short_mastered.mp4")
            before, after, _meas = master_audio.master(str(src), str(dst),
                                                       level_speech=bool(sh_cfg.get("level_speech", True)))
            raw = sh_path.with_name("short_raw.mp4")
            if raw.exists():
                raw.unlink()
            sh_path.replace(raw)
            dst.replace(sh_path)
            log.info("  audio: mastered %.1f -> %.1f LUFS, true peak %.1f dBTP",
                     before[0], after[0], after[2])
            out = {"before_lufs": before[0], "after_lufs": after[0], "true_peak_dbtp": after[2],
                   "duration_s": render.probe_duration(sh_path)}
            if clean_rec is not None:
                out["audio_clean"] = clean_rec
            return out
        except Exception as exc:
            log.warning("  audio: loudness mastering failed (%s) - the loudness gate will refuse the file", exc)
            return {"error": str(exc), **({"audio_clean": clean_rec} if clean_rec is not None else {})}
        finally:
            if clean_path.exists():
                try:
                    clean_path.unlink()
                except OSError:
                    pass

    def _short_render_qc(self, sh_path: Path, sh_duration: float, plan: Any,
                         sh_cfg: dict[str, Any], hold_s: float = 0.0,
                         loudness: bool = True) -> list[dict[str, Any]]:
        """The file must match the plan: duration (plus the end card's held
        last frame), ceiling, canvas, audio, and loudness MEASURED on the file
        (-15..-13 LUFS integrated, true peak <= -1.0 dBTP): a masterer that
        failed must not ship quietly."""
        gates: list[dict[str, Any]] = []

        def gate(name: str, ok: bool, detail: str) -> None:
            gates.append({"gate": name, "ok": bool(ok), "detail": detail})

        gate("file_exists", sh_path.exists() and sh_path.stat().st_size > 0, str(sh_path))
        planned = float(plan.duration_s) + float(hold_s)
        gate("duration_matches_plan", abs(float(sh_duration) - planned) <= 0.6,
             f"rendered {sh_duration:.2f}s vs planned {planned:.2f}s")
        ceiling = float(sh_cfg.get("max_duration_s", SHORTS_MAX_S))
        gate("under_ceiling", float(sh_duration) <= ceiling + 0.05, f"{sh_duration:.2f}s <= {ceiling:.0f}s")
        try:
            w, h = render.probe_dimensions(sh_path)
            want = list(sh_cfg.get("resolution", [1080, 1920]))
            gate("canvas", [w, h] == want, f"{w}x{h} (want {want[0]}x{want[1]})")
        except Exception as exc:
            gate("canvas", False, f"probe failed: {exc}")
        try:
            gate("audio_present", render._has_audio(sh_path), "audio stream present")
        except Exception as exc:
            gate("audio_present", False, f"probe failed: {exc}")
        if not loudness:
            return gates
        try:
            import sys as _sys
            tools = str(Path(__file__).resolve().parents[2] / "tools")
            if tools not in _sys.path:
                _sys.path.insert(0, tools)
            import master_audio  # noqa: WPS433
            lufs, _lra, peak = master_audio.measure(str(sh_path))
            gate("loudness", -15.0 <= lufs <= -13.0, f"{lufs:.1f} LUFS integrated (want -15..-13)")
            gate("true_peak", peak <= -1.0, f"{peak:.1f} dBTP (want <= -1.0)")
        except Exception as exc:  # noqa: BLE001
            gate("loudness", False, f"measure failed: {exc}")
        return gates

    def _title_short(self, pkg: dict[str, Any], result: dict[str, Any]) -> None:
        """The Short takes the package's title. A cover that sells something the
        Short never shows (angle_match) holds the packaging, not the render."""
        angle = pkg.get("angle_match") or {}
        if angle.get("ok") is False:
            result.setdefault("packaging_held", {"reason": f"angle_match: {angle.get('detail')}"})
            log.warning("  package: HELD - %s", angle.get("detail"))
        short = result.get("short")
        if short:
            short["title"] = pkg["short_title"]
            if short.get("clip_id") is not None:
                self.store.set_clip_title(short["clip_id"], pkg["short_title"])

    def _default_short_cover(self, source: Path, offset: float, case: dict[str, Any],
                             review_dir: Path, pkg: dict, result: dict) -> None:
        """Prepare the Short cover step from a real frame and bind it to the
        rendered Short's hash; generate nothing. The cover (defendant top, Boyd
        bottom, no arrow) waits for `boyd thumbs ... --approve`."""
        from . import cover_gen
        short = result['short']
        short['vertical_thumbnail_required'] = True
        tcfg = dict(self.cfg.get("packaging.thumbnail", {}) or {})
        cover_case = {**case, "defendant_face_px": result.get("defendant_face_px")}
        cover_gen.prepare(source, offset, cover_case, pkg, review_dir, tcfg)
        short['vertical_thumbnail'] = cover_gen.bind_cover(review_dir, pkg, Path(short['file_path']))

    def _repeat_tiebreak(self, video_id: str, eligible: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Re-order ELIGIBLE candidates so a repeat defendant wins only inside
        analysis.repeat_defendant.tie_break_window points (editorial.tiebreak_order).

        Repeat = the defendant already has scored hearings in >= min_dockets
        distinct dockets in the store (repeats.find_episodes), which includes
        the docket being scored because analyze_docket saved its rows first.
        Any failure here leaves the order untouched — ranking must never break
        a run.
        """
        rc = dict(self.cfg.get("analysis.repeat_defendant", {}) or {})
        if not rc.get("enabled", False) or len(eligible) < 2:
            return eligible
        try:
            from . import editorial, repeats
            min_dockets = int(rc.get("min_dockets", 2))
            window = float(rc.get("tie_break_window", editorial.REPEAT_TIE_WINDOW))
            repeat_keys = {
                h["case_key"]
                for ep in repeats.find_episodes(self.store.conn)
                if ep.dockets >= min_dockets
                for h in ep.hearings
            }
            def is_repeat(c: dict[str, Any]) -> bool:
                return self.store.case_key(video_id, c["start_s"]) in repeat_keys
            for c in eligible:
                if is_repeat(c):
                    c["repeat_defendant"] = True     # package_post may say "back in court"
            ordered = editorial.tiebreak_order(eligible, is_repeat, window)
            if [c["start_s"] for c in ordered] != [c["start_s"] for c in eligible]:
                log.info("  repeat-defendant tie-break (window %.0f) re-ordered the picks: %s",
                         window, ", ".join(f"{c.get('defendant_name','?')} {c['total_score']:g}"
                                            + (" (repeat)" if is_repeat(c) else "") for c in ordered))
            return ordered
        except Exception as exc:
            log.warning("  repeat tie-break skipped: %s", exc)
            return eligible

    def _prior_work(self) -> PriorWork:
        return PriorWork(self.store.conn, self.out / "review")

    def _story_memory(self, docket: discover.Docket, case: dict[str, Any]) -> None:
        """Refuse a hearing that is already made (prior_work: posted, rejected,
        rendered, or a finished Short on disk). Runs before any download, model
        call or render. With --revisit-reason the reopening is recorded against
        the story so the next reader knows it was deliberate."""
        why = self._prior_work().block(docket.video_id, float(case["start_s"]), float(case["end_s"]),
                                       case.get("cause_number"))
        if why is None:
            return
        key = Store.case_key(docket.video_id, case["start_s"])
        revisit = getattr(self, "_revisit_reason", None)
        if not revisit:
            raise StoryReuseError(f"{key} is already made: {why}. To make it again, re-run with "
                                  '--revisit-reason "<why>".')
        ledger = StoryLedger(self.store.conn)
        story_id = ledger.resolve(docket.video_id, float(case["start_s"]), float(case["end_s"]),
                                  case.get("cause_number"), case.get("defendant_name"))
        ledger.add_decision(story_id, "REVISIT_AUTHORISED", reason=revisit,
                            source="operator (boyd run --revisit-reason)", quote=revisit)
        log.warning("  already made (%s) - reopening: %s", why, revisit)

    @staticmethod
    def _case_package_thumbnail(result: dict[str, Any]) -> dict[str, Any]:
        """outputs.thumbnail for the case-file route: the package's A/B/C.jpg,
        read from disk by readiness (they are generated later, behind the spend gate)."""
        block = result["case_package"]
        folder = Path(block["dir"])
        made = all((folder / name).is_file() for name in readiness.CASE_PACKAGE_FILES)
        return {"mode": readiness.CASE_PACKAGE_MODE, "status": "candidate", "dir": str(folder),
                "title": block["title"], "thumb_text": block["thumb_text"],
                "generation_status": "generated" if made else "not_generated",
                "file_path": None, "candidates": {},
                "approve_command": f'boyd package "{block.get("review_dir") or ""}" --approve'}

    def _bank_candidates(
        self,
        per_day: int,
        excluded: set[str],
    ) -> list[tuple[discover.Docket, dict[str, Any], str, int]]:
        rows: list[tuple[discover.Docket, dict[str, Any], str, int]] = []
        reviewed = self._source_reviewed_keys()
        for raw_row in self.store.source_candidates(max(60, per_day * 12), self._prior_work(), excluded=reviewed):
            raw = dict(raw_row)
            try:
                case = json.loads(raw.get("payload") or "{}")
            except (TypeError, json.JSONDecodeError):
                continue
            video_id = str(raw.get("video_id") or case.get("video_id") or "")
            docket_row = self.store.get_docket_row(video_id)
            if not video_id or docket_row is None:
                continue
            key = self.store.case_key(video_id, float(case.get("start_s", raw.get("start_s", 0))))
            if key in excluded:
                continue
            excluded.add(key)
            docket = _stored_docket(docket_row)
            case.setdefault("total_score", float(raw.get("total_score") or 0.0))
            case.setdefault("summary", "stored eligible case")
            rows.append((docket, case, "source_bank", len(rows)))
        return rows

    def _source_reviewed_keys(self):
        """Do not pay to reread unchanged rejected/held hearings every day."""
        excluded = set()
        direction_sha = hashlib.sha256(creative_direction().encode()).hexdigest()
        transcript_hashes = {}
        for path in (self.out/"selection").glob("*.json"):
            try:
                review = json.loads(path.read_text(encoding="utf-8"))
                if review.get("version") != source_selection.VERSION:
                    continue
                negative = {d["case_key"] for d in review["selection"]["decisions"] if d["decision"] in {"hold","reject"}}
                # Consume the final outcome, not only the first editor's vote.
                # An unchanged verifier rejection otherwise buys another pair
                # of calls every time this candidate re-enters discovery.
                if review.get('verification_basis_sha256')==source_selection.digest({'sources':review['sources'],'selection':review['selection']}):
                    negative.update(c['case_key'] for c in (review.get('verification') or {}).get('checks',[])
                                    if c.get('supported') is False)
                for source in review["sources"]:
                    key,vid = source["case_key"],source["video_id"]
                    if key not in negative or source["direction_sha256"] != direction_sha:
                        continue
                    current = self.store.get_case(key)
                    if not current or source.get("case_bounds") != [float(current["start_s"]),float(current["end_s"])]:
                        continue
                    if source.get('windows')!=self._selection_windows(vid,current):
                        continue
                    if vid not in transcript_hashes:
                        cache = transcribe.cache_file(self.work/vid,vid)
                        transcript_hashes[vid] = (transcribe.Transcript.from_json(cache.read_text(encoding="utf-8")).sha256()
                                                  if cache.is_file() else None)
                    if transcript_hashes[vid] == source["transcript_sha256"]:
                        excluded.add(key)
            except (OSError,ValueError,KeyError,TypeError):
                continue # broken history is never acceptance; the next fresh review still fails closed
        return excluded

    def _attach_competitor_matches(
        self,
        candidates: list[tuple[discover.Docket, dict[str, Any], str, int]],
        lead_transcripts: list[tuple[competitor.Lead, Any]],
    ) -> None:
        if not lead_transcripts:
            return

        threshold = float(self.cfg.get("competitor.min_transcript_overlap", 0.08))
        transcript_cache: dict[str, Any] = {}
        for docket, case, _source, _order in candidates:
            try:
                transcript = transcript_cache.get(docket.video_id)
                if transcript is None:
                    transcript = get_transcript(
                        docket.video_id,
                        self.work / docket.video_id,
                        source="auto_captions",
                        whisper_fallback=False,
                    )
                    transcript_cache[docket.video_id] = transcript
                windows = case.get("story_windows") or self.store.case_windows(
                    docket.video_id, case["start_s"],
                ) or [[case["start_s"], case["end_s"]]]
                case_text = " ".join(
                    transcript.text_between(float(window[0]), float(window[1]))
                    for window in windows
                )
                match = competitor.best_match(case_text, lead_transcripts, min_overlap=threshold)
            except Exception as exc:
                log.warning("  competitor match skipped for %s: %s", docket.video_id, exc)
                continue
            if not match:
                continue
            case["competitor_lead"] = match
            self.store.save_case(docket.video_id, case, case.get("rank"))
            log.info(
                "  competitor lead resolved: %s <- %s (overlap %.1f%%, %.0f views/day)",
                self.store.case_key(docket.video_id, case["start_s"]),
                match["channel"],
                100 * match["transcript_overlap"],
                match["views_per_day"],
            )

    def _write_daily_record(
        self,
        candidates: list[tuple[discover.Docket, dict[str, Any], str, int]],
        produced: list[dict[str, Any]],
        failures: list[str],
        status: str,
    ) -> Path:
        log_dir = self.cfg.path("paths.logs") / "daily-runs"
        log_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "created_at": _now(),
            "status": status,
            "limits": {
                "pairs": int(self.cfg.get("output.clips_per_day", 1)),
                "sol_calls": int(self.cfg.get("analysis.max_model_calls_per_run", 20)),
                "thumbnail_images": int(self.cfg.get("output.max_thumbnail_images_per_run", 9)),
                "cli_attempts": int(self.cfg.get("analysis.cli_attempts", 1)),
            },
            "candidates": [
                {
                    "case_key": self.store.case_key(docket.video_id, case["start_s"]),
                    "source_pool": source,
                    "score": case.get("total_score"),
                    "summary": case.get("summary"),
                    "competitor_lead": case.get("competitor_lead"),
                }
                for docket, case, source, _order in candidates
            ],
            "produced": [
                {
                    "case_key": row.get("case_key"),
                    "review_dir": row.get("review_dir"),
                    "review_copy": row.get("review_copy"),
                }
                for row in produced
            ],
            "failures": list(failures),
            "usage": {
                "model_calls": list(getattr(self._analyzer, "usage_events", [])) if self._analyzer else [],
                "sol_calls_total": int(getattr(self._analyzer, "calls_used", 0)) if self._analyzer else 0,
                "token_usage": None,
                "estimated_cost": None,
            },
        }
        path = log_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1_000_000:06d}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    # ------------------------------------------------------------------ driver

    def run_case(self, case_key: str, dry_run: bool = False,
                 revisit_reason: str | None = None,
                 workflow: str = "full_pair") -> dict[str, Any] | None:
        """Render one specific already-scored case, chosen by the operator.

        run_daily() picks the top scorer; this renders whoever you name. The
        case must already exist in the store — this deliberately does not
        re-analyse, so an operator cannot use it to bypass the safety gate on
        a case that was never scored.

        `revisit_reason` is how an operator reopens a story that the ledger says
        already has a package. The reason is recorded against the story; a bare
        case key is not enough, because a new key is exactly what a re-scored
        hearing looks like.
        """
        self._revisit_reason = revisit_reason
        case = self.store.get_case(case_key)
        if case is None:
            log.error("unknown case %s — run `boyd bank` to list available cases", case_key)
            return None
        if getattr(self, "_hook_request", None):
            case = {**case, "hook_request": self._hook_request}

        # Before any transcript, model call or download. produce() asks again
        # on the final window, in case re-scoring below moves it.
        why = self._prior_work().block(case_key.rpartition(":")[0], float(case["start_s"]),
                                       float(case["end_s"]), case.get("cause_number"))
        if why and not revisit_reason:
            log.error("case %s is already made: %s — refusing; re-run with "
                      '--revisit-reason "<why>" to make it again', case_key, why)
            return None

        row = self.store.get_docket_row(case_key.split(":")[0])
        if row is None:
            log.error("no stored docket for %s", case_key)
            return None

        docket = _stored_docket(row)

        if dry_run:
            log.info(
                "  [dry-run] stored candidate %s score %.1f — would render: %s",
                case_key,
                case.get("total_score") or 0.0,
                (case.get("summary") or "")[:100],
            )
            return None

        # BOYD_EDITORIAL_V2 stabilisation: a row scored under another rubric
        # version is stale. It is re-scored under the current prompt — safety
        # gate and all, on the full docket transcript — and must clear the
        # current gates before it can be rendered. This is not a bypass: the
        # case still has to have been segmented and scored, and the safety
        # gate runs again.
        rubric_version = analyze.current_rubric_version()
        use_finder = self.cfg.get("analysis.banger_finder.enabled", True)
        transcript = None
        if case.get(analyze.RUBRIC_VERSION_KEY) != rubric_version or use_finder:
            work = self.work / docket.video_id
            work.mkdir(parents=True, exist_ok=True)
            transcript = get_transcript(
                docket.video_id, work,
                source=self.cfg.get("transcription.source", "auto_captions"),
                language=self.cfg.get("transcription.language", "en"),
                whisper_fallback=self.cfg.get("transcription.whisper_fallback", True),
                whisper_model=self.cfg.get("transcription.whisper_model", "medium"),
            )
        if case.get(analyze.RUBRIC_VERSION_KEY) != rubric_version:
            # Re-scored for SAFETY on the full transcript; the banger rule below
            # decides eligibility (spec/SPEC.md §3).
            log.warning("case %s was scored under %r; re-scoring under %r before render",
                        case_key, case.get(analyze.RUBRIC_VERSION_KEY), rubric_version)
            meta = _docket_meta(docket)
            rescored = self.analyzer.score(transcript, [analyze.stage1_view(case)], meta, full_context=True)
            if not rescored:
                log.error("case %s: re-score returned nothing — refusing to render", case_key)
                return None
            case = rescored[0]
        if use_finder:
            case = self._apply_bangers(docket, transcript, [case])[0]
        self.store.save_case(docket.video_id, case, case.get("rank"))
        new_key = self.store.case_key(docket.video_id, case["start_s"])
        if new_key != case_key:
            # Re-scoring moved the window (2026-09-28: 2825->2284, 5007->4661,
            # 6963->6608). Same hearing: the old row leaves the queue; produce()
            # refuses the new window if it is already made.
            self.store.supersede(case_key, new_key)
            log.warning("case %s re-scored as %s; old row superseded", case_key, new_key)

        # A row scored under the CURRENT rubric can still be HOLD/SKIP (an
        # operator-bounded re-score, 2026-09-06: Miosek 71 = HOLD). The
        # re-score branch above checks eligibility; this one applies the same
        # gate to rows that arrive already current.
        pick = getattr(self, "_pick_quote", None)
        if (pick and not case.get("eligible", True)
                and str(case.get("ineligible_reason", "")).startswith("no banger")):
            vid = case_key.split(":")[0]
            tpath = Path(self.work) / vid / f"{vid}.transcript.json"
            words = json.loads(tpath.read_text(encoding="utf-8")).get("words", []) if tpath.exists() else []
            anchor = pick_quote_banger(words, pick, case, "operator pick (docs/VIDEO_QUEUE.md)")
            if anchor is None:
                log.error("case %s: --pick-quote %r is not in this hearing's transcript", case_key, pick)
                return None
            log.warning("case %s: finder found no banger; operator pick anchors the Short at %.0fs",
                        case_key, anchor["start_s"])
            case = {**case, "banger": anchor, "eligible": True, "ineligible_reason": ""}
        # Old finder/rubric taste eligibility is inventory metadata. The
        # current source comparison below decides whether this explicit
        # hearing is worth producing; safety/audio/jury exclusions remain.
        if (case.get("proceeding_type") == "trial_segment" or
                case.get("audio_quality", 5) < self.cfg.get("analysis.gates.min_audio_quality", 0)):
            log.error("case %s fails proceeding/audio gate", case_key)
            return None

        safety = case.get("safety", {})
        if not safety.get("safety_pass"):
            rules = ", ".join(safety.get("safety_rule_violations") or []) or "unspecified"
            log.error("case %s failed the safety gate (%s) — refusing to render", case_key, rules)
            return None

        log.info("case %s — %s (score %.1f)", case_key,
                 case.get("defendant_name") or "?", case.get("total_score") or 0.0)

        try:
            result = self.produce(docket, case, workflow=workflow)
        except (StoryReuseError, HearingBusyError, EditorialHoldError) as exc:
            log.error("  %s", exc)
            return None
        log.info("  rendered -> %s", result["review_dir"])
        return result

    def run_at(self, video_id: str, seconds: float, dry_run: bool = False,
               revisit_reason: str | None = None,
               workflow: str = "full_pair") -> dict[str, Any] | None:
        """Render the hearing that holds VIDEO_ID at SECONDS.

        A viral-seed pick (out/viral_seed/*.json) names a moment in a stream,
        not a case key. The docket is analysed first (segment, safety, bangers;
        cached after the first time), then run_case renders the hearing whose
        window contains the moment, under every gate run_case applies.
        """
        row = self.store.get_docket_row(video_id)
        if row is None:
            log.error("no stored docket %s — run `boyd discover` first", video_id)
            return None
        if dry_run and not self.store.cases_for_docket(video_id):
            log.info("  [dry-run] %s has never been analysed; a real run analyses it first", video_id)
            return None
        scored = self.analyze_docket(_stored_docket(row))
        hits = [c for c in scored if c["start_s"] <= seconds <= c["end_s"]]
        if not hits:
            log.error("no hearing in %s contains %.0fs", video_id, seconds)
            return None
        best = max(hits, key=lambda c: (bool(c.get("eligible")), c.get("total_score") or 0.0))
        return self.run_case(self.store.case_key(video_id, best["start_s"]), dry_run=dry_run,
                             revisit_reason=revisit_reason, workflow=workflow)

    def run_moment(self, key: str, dry_run: bool = False) -> dict[str, Any] | None:
        """Render one judged MOMENT — the thing this channel actually sells.

        See claude/MOMENTS.md. The unit is the 30-60 seconds where Judge Boyd
        stops doing procedure and starts talking, not the hearing it sits in.

        No re-analysis happens here, exactly as in run_case(): the moment must
        already have been mined AND judged, so an operator cannot use this to
        bypass the judge's is_boyd / safe_to_publish verdicts.

        Unlike run_case() this does NOT require the docket to be in the store.
        Four of the five moments cut on 2026-08-18 came from dockets the case
        pipeline never scored — the archive holds 352 transcripts and the DB
        holds 44 dockets — so refusing unknown dockets would reject most of the
        catalogue. Metadata is probed on demand instead.
        """
        judged_path = self.cfg.root / "state" / "moments_judged.json"
        if not judged_path.exists():
            log.error("no state/moments_judged.json — run scripts/judge_moments.py first")
            return None
        judged = json.loads(judged_path.read_text(encoding="utf-8"))
        rec = judged.get(key)
        if rec is None:
            near = [k for k in judged if k.startswith(key.split(":")[0])]
            log.error("unknown moment %s%s", key,
                      f" — same docket has {near}" if near else "")
            return None

        try:
            case = momentrun.moment_to_case(rec)
        except momentrun.MomentError as exc:
            log.error("moment %s is not renderable: %s", key, exc)
            return None

        video_id = key.split(":")[0]
        if dry_run:
            log.info(
                "  [dry-run] stored judged moment %s — would render %.0f-%.0fs",
                key, case["start_s"], case["end_s"],
            )
            return None
        row = self.store.get_docket_row(video_id)
        if row is not None:
            docket = discover.Docket(
                video_id=row["video_id"], title=row["title"],
                duration_s=row["duration_s"] or 0.0,
                docket_date=row["docket_date"] or "",
                session=discover.parse_session(str(row["title"] or "")))
        else:
            log.info("  docket %s is not in the store — probing metadata", video_id)
            meta = discover.probe(video_id)
            title = meta.get("title") or video_id
            docket = discover.Docket(
                video_id=video_id, title=title,
                duration_s=float(meta.get("duration") or 0.0),
                docket_date=discover.parse_docket_date(title),
                session=discover.parse_session(title))
            # Register it so the render's DB writes have a foreign key to land
            # on. INSERT OR IGNORE, so this is safe to repeat.
            self.store.add_docket(docket.video_id, docket.title,
                                  docket.docket_date, docket.duration_s)

        # clips.case_key is a foreign key to cases.case_key, so the moment has
        # to exist as a case row before produce() saves a clip against it.
        # Without this the whole render completes and then dies on
        # "FOREIGN KEY constraint failed" with the encode already paid for.
        self.store.save_case(docket.video_id, case, None)

        log.info("moment %s — out-of-pocket %s, %.0fs", key,
                 case.get("out_of_pocket"), case["end_s"] - case["start_s"])
        log.info('  hook: "%s"', (case.get("hook_quote") or "")[:110])

        result = self.produce(docket, case)
        log.info("  rendered -> %s", result["review_dir"])
        return result

    def run_daily(self, limit: int | None = None, dry_run: bool = False) -> list[dict[str, Any]]:
        # The tray switch suspends boyd-clips processes with NtSuspendProcess
        # rather than killing them. Left RED on 2026-08-14, it froze the next
        # run mid-download: a process that looked alive, a .part file that
        # never grew, and no error anywhere in the log. Nothing in the output
        # distinguished "suspended" from "slow", and it cost a day. Refuse to
        # start instead of starting something that cannot finish.
        paused = self.cfg.path("paths.state_db").parent / "paused.flag"
        if paused.exists():
            raise PausedError(
                f"{paused} is present — the tray switch is RED and this run would be "
                "suspended mid-download rather than fail. "
                "Resume with: powershell -File tools/boyd-toggle.ps1"
            )

        lead_transcripts: list[tuple[competitor.Lead, Any]] = []
        if self.cfg.get("competitor.enabled", False) and not dry_run:
            try:
                leads = competitor.list_recent(
                    self.cfg.get("competitor.channels", []),
                    per_channel=int(self.cfg.get("competitor.per_channel", 4)),
                    max_leads=int(self.cfg.get("competitor.max_leads_per_run", 6)),
                )
                lead_transcripts = competitor.load_transcripts(
                    leads, self.work / "competitor_leads",
                )
                log.info(
                    "competitor: %d bounded lead(s), %d with captions",
                    len(leads), len(lead_transcripts),
                )
            except Exception as exc:
                log.warning("competitor lead scan unavailable: %s", exc)

        new = [] if dry_run else self.discover()
        configured_daily_limit = max(1, int(self.cfg.get("output.clips_per_day", 1)))
        per_day = configured_daily_limit
        if limit is not None:
            # CLI limit may make a diagnostic run smaller; it cannot bypass the
            # configured daily production ceiling.
            per_day = min(configured_daily_limit, max(1, int(limit)))
        candidates: list[tuple[discover.Docket, dict[str, Any], str, int]] = []

        # Calls a winner still needs after selection: the selection re-check
        # and two more for its packaging (the reserve the old Producer Brain
        # and copy-review calls held).
        bundle_call_reserve = int(bool(self.cfg.get("analysis.gates.recheck_selection", True))) + 2
        if new:
            # Selection may use the rest of the Sol allowance, but it cannot
            # consume the minimum needed to turn a winner into a full bundle.
            self.analyzer.reserved_calls = bundle_call_reserve + 2  # comparative selection + independent text challenge

        # Analyze every available docket before choosing anything. The previous
        # loop selected up to `clips_per_day` inside each docket, so limit=1
        # could render several cases and an older weak docket could win before
        # a stronger recent docket was even scored.
        self._revisit_reason = None
        prior = self._prior_work()
        for docket_index, docket in enumerate(new):
            log.info("docket %s — %s", docket.video_id, docket.title)
            try:
                scored = self.analyze_docket(docket)
            except analyze.ModelCallLimitError as exc:
                log.warning("  %s — selection scan stops; remaining dockets stay pending", exc)
                break
            except RefusalError as exc:
                log.error("  %s — skipping docket", exc)
                self.store.mark_docket(docket.video_id, "refused", str(exc))
                continue
            except Exception as exc:
                log.error("  analysis failed: %s", exc)
                log.debug(traceback.format_exc())
                self.store.mark_docket(docket.video_id, "error", str(exc))
                continue

            eligible = []
            for candidate in scored:
                key = self.store.case_key(docket.video_id, candidate["start_s"])
                if not candidate["eligible"]:
                    if (candidate.get("short_viability") or {}).get("ok") is False:
                        log.info("  skipped %s — %s", key, candidate["ineligible_reason"])
                    continue
                why = prior.block(docket.video_id, candidate["start_s"], candidate["end_s"],
                                  candidate.get("cause_number"))
                if why:
                    log.info("  already made: %s — %s", key, why)
                    continue
                eligible.append(candidate)

            if not eligible:
                log.info("  no case cleared the gates")
                self.store.mark_docket(docket.video_id, "no_eligible_cases")
                continue

            # BOYD_EDITORIAL_V2 PART 5: continuity breaks ties only inside the
            # configured window, after every gate, never as a multiplier.
            eligible = self._repeat_tiebreak(docket.video_id, eligible)
            for local_order, case in enumerate(eligible):
                candidates.append((docket, case, "new", docket_index * 10000 + local_order))

        if self._analyzer is not None:
            self._analyzer.reserved_calls = 0

        # The durable bank competes with today's dockets. This prevents a weak
        # fresh case from displacing a stronger unproduced story, while the
        # clip table removes a bank item as soon as production starts.
        excluded = {
            self.store.case_key(docket.video_id, case["start_s"])
            for docket, case, _source, _order in candidates
        }
        if not dry_run:
            self.restamp_bangers()
        bank = self._bank_candidates(per_day, excluded)
        base_order = len(candidates)
        candidates.extend(
            (docket, case, source, base_order + order)
            for docket, case, source, order in bank
        )
        if bank:
            log.info("added %d unproduced bank candidate(s) to global selection", len(bank))

        # Old scored rows may contain more than one segment from the same cause.
        # Each segment expands to the same recalled-hearing story at production
        # time, so allowing both to compete wastes a second model/image attempt
        # on identical footage after a failure. Collapse those rows now and keep
        # the strongest editorial entry as the story representative.
        unique_stories: dict[tuple[Any, ...], tuple[discover.Docket, dict[str, Any], str, int]] = {}
        for item in candidates:
            docket, case, _source, _order = item
            windows = case.get("story_windows")
            if not windows and hasattr(self.store, "case_windows"):
                windows = self.store.case_windows(docket.video_id, case["start_s"])
            windows = windows or [[case["start_s"], case["end_s"]]]
            normalized = tuple((round(float(a), 3), round(float(b), 3)) for a, b in windows)
            case["story_windows"] = [[a, b] for a, b in normalized]
            signature = (docket.video_id, normalized)
            current = unique_stories.get(signature)
            if current is None or float(case.get("total_score") or 0) > float(current[1].get("total_score") or 0):
                unique_stories[signature] = item
        if len(unique_stories) != len(candidates):
            log.info("collapsed %d duplicate same-cause candidate row(s)", len(candidates) - len(unique_stories))
        candidates = list(unique_stories.values())

        if not candidates:
            log.info("nothing viable to process; no eligible bank fallback")
            self._write_daily_record([], [], [], "skipped_no_candidate")
            return []

        self._attach_competitor_matches(candidates, lead_transcripts)

        # Best banger first; at an equal banger a case no rival has posted goes
        # ahead of one a rival already posted (competitor.candidate_priority).
        if not dry_run:
            try:
                candidates = self._compare_source_candidates(candidates)
            except (source_selection.SelectionHold, analyze.ModelCallLimitError) as exc:
                self._write_daily_record(candidates, [], [str(exc)], "held_source_selection")
                log.warning("source selection held before production: %s", exc)
                return []
            if not candidates:
                self._write_daily_record([], [], [], "held_source_selection_zero_pass")
                return []
        else:
            candidates.sort(key=lambda item: competitor.candidate_priority(item[1], item[3]))
        if self.cfg.get("output.bank_extras") and len(candidates) > per_day:
            log.info("banking %d globally ranked runner-up case(s)", len(candidates) - per_day)

        produced: list[dict[str, Any]] = []
        planned = 0
        attempted = 0
        failures: list[str] = []
        holds: list[str] = []
        review_holds: list[str] = []
        budget_blocked: str | None = None
        for docket, case, source, _order in candidates:
            if len(produced) >= per_day:
                break
            if not dry_run and self._analyzer is not None:
                model_limit = int(self.cfg.get("analysis.max_model_calls_per_run", 20))
                used_total = int(getattr(self._analyzer, "calls_used", 0))
                minimum_needed = bundle_call_reserve
                if used_total >= model_limit:
                    log.error("daily Sol limit is exhausted; remaining candidates stay banked")
                    budget_blocked = f"Sol call limit exhausted ({model_limit}/{model_limit})"
                    break
                if model_limit - used_total < minimum_needed:
                    budget_blocked = (
                        f"only {model_limit - used_total} Sol call(s) remain; "
                        f"a complete bundle needs at least {minimum_needed}"
                    )
                    log.error("%s; remaining candidates stay banked", budget_blocked)
                    break
            key = self.store.case_key(docket.video_id, case["start_s"])
            if dry_run:
                log.info(
                    "  [dry-run] global pick: %s (score %.1f, %s) — %s",
                    key, case["total_score"], source, case["summary"][:90],
                )
                planned += 1
                if planned >= per_day:
                    break
                continue

            if self.cfg.get("analysis.gates.recheck_selection", True):
                transcript = get_transcript(docket.video_id, self.work / docket.video_id)
                meta = _docket_meta(docket)
                confirmed, why = self.analyzer.confirm_selection(transcript, case, meta)
                if not confirmed:
                    log.warning("  selection dropped on re-check: %s", why)
                    self.store.save_case(docket.video_id, case, None)
                    continue
                log.info("  re-check passed (score %.1f)", case["total_score"])

            try:
                attempted += 1
                result = self.produce(docket, case)
            except (StoryReuseError, HearingBusyError) as exc:
                attempted -= 1
                log.info("  %s blocked: %s", key, exc)
                holds.append(f"{key}: {type(exc).__name__}: {exc}")
                continue
            except (longform.LongformHold, EditorialHoldError, capfit.CapFitError) as exc:
                attempted -= 1
                log.info("  editorial hold for %s: %s", key, exc)
                holds.append(f"{key}: {type(exc).__name__}: {exc}")
                continue
            except Exception as exc:
                log.error("  production failed for %s: %s", key, exc)
                log.debug(traceback.format_exc())
                failures.append(f"{key}: {type(exc).__name__}: {exc}")
                continue

            manifest_path = Path(result["review_dir"]) / "manifest.json"
            try:
                # A thumbnail set waiting for generation approval is NOT a
                # readiness failure; it comes back as a note. Approval and
                # publish still refuse until it is generated and reviewed.
                evidence = readiness.validate_candidate_bundle(manifest_path)
                result["readiness"] = evidence
                for note in evidence.get("notes") or []:
                    log.info("  readiness note: %s", note)
            except readiness.ReadinessError as exc:
                result["readiness"] = {"ready": False, "error": str(exc)}
                # A finished export whose only blocker is a review that could
                # not run (the text-only brain has no vision) is held for
                # Nathan, not failed: the files stay, the record says so.
                blocker = (result.get("short_editor") or {}).get("editorial_review") or {}
                if blocker.get("required"):
                    result["readiness"] = {"ready": False, "review_required": blocker.get("reason")}
                    log.warning("  candidate needs editorial review: %s", blocker.get("reason"))
                    self.store.reset_unpublished_clips(key)
                    review_holds.append(
                        f"{key}: editorial review required: {blocker.get('reason')}")
                    continue
                log.error("  candidate bundle is not ready: %s", exc)
                self.store.reset_unpublished_clips(key)
                failures.append(f"{key}: readiness: {exc}")
                continue

            try:
                report = publish_pair(
                    self.cfg, self.store,
                    longform=result["longform"],
                    short=result["short"],
                    context={"hook_line": result["package"]["hook_line"]},
                )
            except Exception as exc:
                log.error("  publish failed (clip is rendered and retained): %s", exc)
                log.debug(traceback.format_exc())
                report = {"error": str(exc), "skipped": ["publish raised; use boyd approve"]}
            result["publish"] = report
            for note in report.get("skipped", []):
                log.info("  publish: %s", note)
            produced.append(result)
            self.store.mark_docket(docket.video_id, "complete")
            log.info("  done -> %s", result["review_dir"])

        if dry_run:
            log.info("  [dry-run] all dockets left pending for a real run")
            self._write_daily_record(candidates, [], [], "dry_run")
        elif not produced:
            if budget_blocked:
                failures.append(budget_blocked)
            if failures:
                self._write_daily_record(candidates, [], failures, "failed")
                raise DailyRunError(
                    f"{attempted} viable candidate(s) failed; no complete review bundle. "
                    + " | ".join(failures[:3])
                )
            held = holds + review_holds
            status = "editorial_review_required" if review_holds else "skipped_editorial_hold"
            log.info("no candidate produced; %d candidate(s) were intentionally held", len(held))
            self._write_daily_record(candidates, [], held, status)
        else:
            self._write_daily_record(candidates, produced, failures, "review_ready")
        return produced

    # ------------------------------------------------------------------ output

    def _transcript_record(self, result: dict[str, Any]) -> dict[str, Any] | None:
        """The transcript provenance for this attempt's manifest."""
        return result.get("transcript") or getattr(self, "_manifest_transcript", None)

    def _write_manifest(
        self,
        review_dir: Path,
        docket: discover.Docket,
        case: dict[str, Any],
        pkg: dict[str, Any],
        result: dict[str, Any],
        *, source: Path | None = None, offset: float | None = None,
    ) -> None:
        """SAFETY_RULES R7: every clip must be reconstructible from its record."""
        manifest = {
            "spec_version": SPEC_VERSION,
            "status": "candidate",
            "review_required": True,
            "generated_at": _now(),
            "source": {
                "video_id": docket.video_id,
                "file_path": str(source.resolve()) if source is not None else None,
                "offset_s": float(offset) if offset is not None else None,
                "sha256": readiness.sha256_file(source) if source is not None else None,
                "url": docket.url,
                "title": docket.title,
                "docket_date": docket.docket_date,
                "session": docket.session,
                # What the stream holds (a docket, or a docket that also
                # carries a jury trial), from its title.
                "stream_kind": getattr(docket, "stream_kind", None),
                # Which judge this clip belongs to. Defaulted rather than
                # required, so a docket object built before this field existed
                # (or rebuilt from a stored row) still stamps the Boyd
                # manifest it always did.
                "judge_id": getattr(docket, "judge_id", discover.DEFAULT_JUDGE_ID),
                "judge_name": getattr(docket, "judge_name", discover.DEFAULT_JUDGE_NAME),
            },
            # The transcript the case was cut and captioned from: its source
            # (auto_captions, whisper:<model>, a splice) and the sha256 of the
            # exact words used, so the clip can be reconstructed (R7).
            "transcript": self._transcript_record(result),
            "source_selection": case.get("source_selection_receipt"),
            "source_selection_artifact": case.get("source_selection_artifact"),
            "editorial_contract": {"direction_sha256":hashlib.sha256(creative_direction().encode()).hexdigest(),
                                   "source_selection_version":source_selection.VERSION},
            "case": {
                "case_key": self.store.case_key(docket.video_id, case["start_s"]),
                "start_s": case["start_s"],
                "end_s": case["end_s"],
                "story_windows": case.get("story_windows") or [[case["start_s"], case["end_s"]]],
                "start_timestamp": hhmmss(case["start_s"]),
                "end_timestamp": hhmmss(case["end_s"]),
                "defendant_name": case.get("defendant_name"),
                "cause_number": case.get("cause_number"),
                "proceeding_type": case.get("proceeding_type"),
                "guilt_posture": case.get("guilt_posture"),
                # Model times whose quotes were not found verbatim, or were
                # outside the case (analyze.ground_case_times).
                "grounding_warnings": case.get("grounding_warnings") or [],
            },
            "safety": case["safety"],
            "scores": case["scores"],
            "total_score": case["total_score"],
            "shortable": case.get("shortable"),
            "shortable_reasoning": case.get("shortable_reasoning"),
            "packaging": pkg,
            # The case-file title + thumbnails (tools/package_case.py): what
            # approval and publish use for the long-form.
            "case_package": result.get("case_package"),
            "models": {
                "analysis_model": (llm.backend_str(getattr(self.analyzer, "backend", None), "model")
                                   or self.cfg.require("analysis.model")),
                "configured_analysis_model": self.cfg.require("analysis.model"),
                "effort": self.cfg.get("analysis.effort"),
                "prompt_versions": dict(self.analyzer.prompt_versions),
                # The effective route each stage used (profile, backend, model,
                # watch judge and whether the brain has vision): the fingerprint
                # that tells a DeepSeek run from an Opus run.
                "route": llm.routing(self.cfg, getattr(self.analyzer, "backend", None)),
            },
            "usage": {
                "model_calls": list(getattr(self.analyzer, "usage_events", [])),
                "sol_calls_total": int(getattr(self.analyzer, "calls_used", 0)),
                "token_usage": None,
                "estimated_cost": None,
            },
            # SHORTS_EDITOR_V2 verdict: scores, refusal reason, tile map,
            # render QC — present whether or not a short was made.
            "short_editor": result.get("short_editor"),
            # Unresolved review blocker (2026-10-07): a Short whose visual watch
            # did not run on a text-only brain. readiness._require_qc refuses a
            # bundle that carries this, so it can never be labelled Ready.
            "editorial_review": (result.get("short_editor") or {}).get("editorial_review"),
            # Present when the long-form was held or failed after the Short was
            # made: the case is Short-only and the Short's end card promises a
            # full video that does not exist.
            "longform_held": result.get("longform_held"),
            # The cover sells something the Short never shows (angle_match) or
            # breaks the stamp rules: the renders stand, the covers wait.
            "packaging_held": result.get("packaging_held"),
            "outputs": {
                k: dict(v)
                for k, v in result.items()
                if k in ("longform", "short", "thumbnail", "vertical_source") and v
            },
        }
        manifest_path = review_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        try:
            readiness.stamp_manifest(manifest_path)
        except readiness.ReadinessError as exc:
            log.warning("  readiness stamp incomplete: %s", exc)

        self._write_packaging_txt(review_dir, docket, case, pkg, result)

        lf = result["longform"]
        sh = result["short"]
        held = result.get("longform_held")
        lines = [
            f"REVIEW — {docket.docket_date or 'undated'}  ({docket.video_id})",
            "=" * 72,
            "",
        ]
        if held:
            lines += [
                f"!!! LONG-FORM {held['status'].upper()} — SHORT-ONLY CASE !!!",
                f"  {held['error_type']}: {held['reason']}",
                f"  {held['short_end_card_warning']}.",
                "",
            ]
        lines += [
            f"Case at {hhmmss(case['start_s'])} in the source stream",
            f"Score: {case['total_score']:.1f}   Posture: {case.get('guilt_posture')}",
            f"Safety: PASS  ({case['safety']['safety_reasoning'][:200]})",
            "",
            "LONG-FORM",
            *([f"  file:  longform.mp4  ({lf['duration_s']:.0f}s)", f"  title: {lf['title']}"]
              if lf else [f"  none — {held['status'] if held else 'not produced'}"]),
            "",
        ]
        thumb_error = (result.get("thumbnail") or {}).get("error")
        if thumb_error:
            lines += ["TITLE + THUMBNAILS (case-file package)", f"  MISSING — {thumb_error}", ""]
        vs = result.get("vertical_source") or {}
        if vs.get("file_path"):
            lines += [
                "VERTICAL SOURCE (full case, 9:16, for manual recutting)",
                f"  file:  vertical_source.mp4  ({float(vs.get('duration_s') or 0):.0f}s)",
                "  no captions, no CTA, no punch-ins",
                "",
            ]
        else:
            lines += [
                "VERTICAL SOURCE",
                f"  none — {vs.get('error') or 'not produced'}",
                "",
            ]
        if sh:
            lines += [
                "SHORT",
                f"  file:  short.mp4  ({sh['duration_s']:.0f}s)",
                f"  title: {sh['title']}",
                f"  hook:  {pkg['hook_line']}",
                f"  hook verified against transcript: {pkg['hook_verified']}",
                *render_watch.review_lines((result.get("short_editor") or {}).get("render_watch")),
                "",
            ]
        else:
            why = (result.get("short_editor") or {}).get("refusal") or "case was not shortable"
            lines += ["SHORT", f"  none — {why}",
                      *render_watch.review_lines((result.get("short_editor") or {}).get("render_watch")), ""]
        if lf:
            lines += ["DESCRIPTION (long-form)", "-" * 72, lf["description"], ""]
        lines += [
            "-" * 72,
            "PACKAGING: PACKAGING.txt (paste whole file into Grok Bot)",
            "",
            "Approve:  boyd approve " + result["case_key"] + " --concept A|B|C",
            "Reject:   boyd reject " + result["case_key"] + ' --reason "..."',
        ]
        (review_dir / "REVIEW.txt").write_text("\n".join(lines), encoding="utf-8")

    # ------------------------------------------------------------------ upkeep

    # Media is what fills the disk: downloaded sections, full dockets, audio,
    # and partial downloads. Everything else under work/ is an analysis cache
    # (transcripts and their whisper/splice variants and backups, scored.json,
    # bangers.json, plans, rationale) - small, and expensive to regenerate.
    CLEANUP_MEDIA_SUFFIXES = frozenset({
        ".mp4", ".m4a", ".webm", ".mkv", ".mov", ".ts", ".flv",
        ".wav", ".mp3", ".aac", ".opus", ".ogg", ".flac",
        ".part", ".ytdl", ".frag",
    })

    CLEANUP_MIN_AGE_H = 6.0

    def _posted_video_ids(self) -> set[str]:
        rows = self.store.conn.execute(
            "SELECT DISTINCT c.video_id FROM publications p "
            "JOIN clips cl ON cl.clip_id = p.clip_id JOIN cases c ON c.case_key = cl.case_key"
        ).fetchall()
        return {str(r[0]) for r in rows}

    @classmethod
    def _is_cleanup_media(cls, path: Path) -> bool:
        suffixes = [s.lower() for s in path.suffixes]
        return bool(suffixes) and (suffixes[-1] in cls.CLEANUP_MEDIA_SUFFIXES
                                   or any(s in (".part", ".ytdl") for s in suffixes))

    def cleanup(self) -> dict[str, int]:
        """Delete stale MEDIA from work/, keep analysis caches, honour retention.

        retention.work_days       media age limit for a docket with nothing posted
        retention.posted_days     media age limit for a docket with a published
                                  clip (a posted clip may need a recut or a new
                                  thumbnail from its source)
        retention.keep_transcripts_days  age limit for the analysis caches;
                                  0 or unset keeps them forever

        Ages are per file (mtime); a section reused from the cache is touched
        by render.download_section, so a file in use by another run in the
        batch is never old. It used to delete every file except
        *.transcript.json from any work folder older than work_days, which took
        scored.json, bangers.json, whisper_splice backups and plans with it.
        """
        now = time.time()
        work_days = float(self.cfg.get("retention.work_days", 3))
        posted_days = float(self.cfg.get("retention.posted_days", 90))
        cache_days = float(self.cfg.get("retention.keep_transcripts_days", 0) or 0)
        counts = {"media_removed": 0, "media_bytes": 0, "caches_removed": 0, "kept": 0}
        if not self.work.exists():
            log.info("cleanup: no work folder")
            return counts
        posted = self._posted_video_ids()
        for top in self.work.iterdir():
            if not top.is_dir():
                continue
            media_days = posted_days if top.name in posted else work_days
            for f in sorted(top.rglob("*")):
                if not f.is_file():
                    continue
                try:
                    stat = f.stat()
                except OSError:
                    continue
                age_days = (now - stat.st_mtime) / 86400
                if self._is_cleanup_media(f):
                    expired, key = age_days > media_days, "media_removed"
                else:
                    expired, key = cache_days > 0 and age_days > cache_days, "caches_removed"
                # Other runs in a batch read these files: nothing touched in the
                # last CLEANUP_MIN_AGE_H hours goes, whatever retention says.
                if not expired or age_days * 24 < self.CLEANUP_MIN_AGE_H:
                    counts["kept"] += 1
                    continue
                try:
                    f.unlink()
                except OSError as exc:
                    log.warning("cleanup: could not remove %s: %s", f, exc)
                    continue
                counts[key] += 1
                if key == "media_removed":
                    counts["media_bytes"] += stat.st_size
            # Folders emptied by the sweep go too; the docket folder stays.
            for d in sorted((p for p in top.rglob("*") if p.is_dir()),
                            key=lambda p: len(p.parts), reverse=True):
                try:
                    d.rmdir()
                except OSError:
                    pass
        log.info(
            "cleanup: removed %d media file(s) (%.1f GB; older than %g days, %g for posted "
            "dockets) and %d analysis cache(s) older than %s; kept %d file(s)",
            counts["media_removed"], counts["media_bytes"] / 1e9, work_days, posted_days,
            counts["caches_removed"], f"{cache_days:g} days" if cache_days else "never",
            counts["kept"],
        )
        return counts


SUBJECT_FACE_MIN_REL_WIDTH = 0.6   # a face this much narrower than the largest is the gallery
SUBJECT_FACE_EDGE_FRAC = 0.12      # a face centred this close to a tile edge is half out of frame


def choose_subject_face(inside: list[tuple[float, float, float, float, float]], role: str,
                        min_rel: float = SUBJECT_FACE_MIN_REL_WIDTH,
                        edge: float = SUBJECT_FACE_EDGE_FRAC) -> tuple[float, float, float, float, float] | None:
    """Which detected face is the subject of a tile. `inside` rows are
    (width_px, fx, fy, fw, fh) with fx/fy the face centre as a fraction of
    the tile.

    Boyd's tile holds one person: the largest face. The courtroom tile does
    not: the defendant stands at the lectern left of centre and defence
    counsel stands beside them nearer the camera, so "largest face" framed
    the attorney and cut the defendant off at the edge (Robinson fx 0.82,
    Garcia fx 0.77, measured 2026-09-06; Flores stands at 0.28). The subject
    is chosen among the faces that are still substantial (>= min_rel of the
    widest, which drops the gallery) and not centred within `edge` of a tile
    edge (which drops the prosecutor half out of frame at far left): the
    MIDDLE face when three or more stand at the lectern (Alonzo: counsel on
    both sides of her, measured 0.13 / 0.35 / 0.75), the LEFT face when two
    do (Robinson 0.25 / 0.70, Diaz 0.40 / 0.75, Garcia 0.42 / 0.77 once the
    edge prosecutor is dropped)."""
    if not inside:
        return None
    if role == "boyd":
        return max(inside)
    wmax = max(f[0] for f in inside)
    substantial = [f for f in inside if f[0] >= min_rel * wmax]
    framed = [f for f in substantial if edge <= f[1] <= 1.0 - edge]
    pool = sorted(framed or substantial or inside, key=lambda f: f[1])
    if len(pool) >= 3:
        return pool[len(pool) // 2]
    return pool[0]


def nearest_face(inside: list[tuple[float, float, float, float, float]], ref: Sequence[float],
                 rect: tuple[float, float, float, float]) -> tuple[float, float, float, float, float] | None:
    """The face in `inside` (rows as choose_subject_face) that is the person
    whose source-pixel box is `ref`, inside the tile `rect` (w, h, x, y): the
    nearest face centre among faces at least SUBJECT_FACE_MIN_REL_WIDTH of
    their width. None when they are not in the frame."""
    tw, th, tx, ty = rect
    rx, ry, rw, rh = (float(v) for v in ref[:4])
    fx, fy, fw = (rx + rw / 2.0 - tx) / tw, (ry + rh / 2.0 - ty) / th, rw / tw
    near = [f for f in inside if f[3] >= SUBJECT_FACE_MIN_REL_WIDTH * fw and abs(f[1] - fx) <= 2.0 * fw]
    return min(near, key=lambda f: abs(f[1] - fx) + abs(f[2] - fy), default=None)


PROCEEDING_LABELS = {
    "arraignment": "An arraignment",
    "plea": "A plea hearing",
    "sentencing": "A sentencing",
    "bond_hearing": "A bond hearing",
    "probation_revocation": "A probation revocation hearing",
    "motion_hearing": "A motion hearing",
    "status_conference": "A status conference",
    "trial_segment": "Trial proceedings",
    "administrative": "A court proceeding",
    "other": "A court proceeding",
}


def _proceeding_label(proceeding_type: str) -> str:
    return PROCEEDING_LABELS.get(
        proceeding_type, proceeding_type.replace("_", " ").capitalize()
    )


def mute_spans(case: dict[str, Any]) -> list[tuple[float, float]]:
    """SAFETY_RULES R3: the scorer's safety.mute_spans (stream seconds) as
    valid (start, end) pairs; muted in the long-form and the Short."""
    spans = (case.get("safety") or {}).get("mute_spans") or []
    return sorted((float(s[0]), float(s[1])) for s in spans
                  if len(s) == 2 and float(s[0]) < float(s[1]))


def unmuted_words(stream: list[dict], mutes: list[tuple[float, float]]) -> list[dict]:
    """The Short's word stream minus the words spoken inside a muted span:
    a muted address is not captioned either."""
    return [x for x in stream if not any(a <= x["src_t"] < b for a, b in mutes)]


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
