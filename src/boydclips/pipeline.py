"""The daily run.

    discover -> transcribe -> segment -> gate+score -> select
             -> render (long-form, then short) -> package -> publish -> ledger

Every stage is idempotent and checkpointed in the state DB, so a crashed run
can simply be re-invoked. Nothing here decides policy — thresholds, formats,
and safety rules live in config/ and spec/.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import os
import re
import subprocess
import shutil
import time
import traceback
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from . import analyze, capfit, competitor, cta, diarize, discover, judges, longform, metadata, momentrun, producer_brain, readiness, render, render_watch, stage_context, thumbnail, short_thumbnail, narrated_short_intro
from .analyze import Analyzer, RefusalError
from .artifacts import require_thumbnail
from .censor import censor
from .config import SPEC_VERSION, Config, load_config
from .publish import publish_pair
from .short_validator import MAX_S as SHORTS_MAX_S
from .prior_work import PriorWork
from .state import Store
from .stories import StoryLedger
from . import transcribe
from .transcribe import Word, get_transcript, hhmmss

log = logging.getLogger("boydclips")

VERTICAL_DIRECTIVE_FIELDS = {
    "hook_text", "top_output_s", "bottom_output_s", "top_crop", "bottom_crop", "direction_model",
}

from .upload_packaging import desktop

REVIEW_INBOX = desktop() / "Boyd Clips" / "01 - Ready to Review"
BOYD_TODAY_INBOX = desktop() / "BOYD TODAY"


def producer_cache_is_current(
    cached_material: Any,
    cached_plan: Any,
    cached_signature: Any,
    material: dict[str, Any],
    context: stage_context.StageContext,
    transcript: Transcript,
) -> bool:
    """Whether a saved Producer plan may be reused for this run.

    The plan is keyed by the source material *and* by the current rule context.
    A plan written before the rule handoff existed has no signature, so it is a
    miss rather than being restamped with today's rules; the cache records what
    this run actually planned against, and nothing older.
    """
    if cached_material != material:
        return False
    if cached_signature != context.cache_signature():
        return False
    return not producer_brain.validate_plan(cached_plan, material, transcript)


def validate_vertical_directive(directive: Any, configured_model: str) -> dict[str, Any]:
    """Accept a Short-thumbnail recipe only from the configured production brain.

    2026-09-16: this compared against the literal "gpt-5.6-sol". That named an
    unreachable brain, so a recipe the configured model actually produced was
    refused before it could be built. The rule is "the configured model directed
    it, and no stage substituted another one" — a record naming anything else
    still refuses, Sol included.
    """
    data = dict(directive)
    missing = sorted(VERTICAL_DIRECTIVE_FIELDS - set(data))
    if missing:
        raise ValueError(f"approved vertical thumbnail directive invalid; missing={missing}")
    got = str(data.get("direction_model") or "")
    if got != configured_model:
        raise ValueError(
            "approved vertical thumbnail directive was directed by "
            f"{got or 'an unrecorded model'}, not the configured {configured_model}"
        )
    return data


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


class HearingBusyError(RuntimeError):
    """Another process holds this hearing's lock (Pipeline._hearing_lock)."""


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
    "pipeline._produce_thumbnail": "thumbnail",
    "pipeline._short_v2": "short",
    "pipeline._short_legacy": "short",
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
        self._thumbnail_images_remaining = int(
            self.cfg.require("output.max_thumbnail_images_per_run")
        )
        self._thumbnail_model_calls_used = 0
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
        if cache.is_file():
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if saved.get("version") == banger_finder.VERSION:
                found = saved
        # Jury trials are closed-room Zoom audio (SPEC §2: always drop). On a
        # mixed docket+jury stream only the non-trial hearings are read.
        jury = {id(c) for c in scored if c.get("proceeding_type") == "trial_segment"}
        hearings = [(max(0.0, float(c["start_s"]) - 30.0), float(c["end_s"]) + 30.0)
                    for c in scored if id(c) not in jury]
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
                if viable is not None and viable["ok"] is False:
                    case["eligible"] = False
                    case["ineligible_reason"] = f"no Short: {viable['reason']}"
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
            for case in self._apply_bangers(_stored_docket(row), transcript, cases):
                self.store.save_case(row["video_id"], case, case.get("rank"))
            stamped += len(cases)
        return stamped

    def produce(self, docket: discover.Docket, case: dict[str, Any], *,
                prepared_plan: dict[str, Any] | None = None,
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
                return self._produce_attempt(docket, case, attempt, prepared_plan=prepared_plan,
                                             source_media=source_media, workflow=workflow)
            except Exception as exc:
                review_dir = attempt.get("review_dir")
                if review_dir is not None:
                    try:
                        path = self._record_failure(Path(review_dir), docket, case,
                                                    attempt.get("workflow", workflow), exc)
                        log.error("  failure recorded -> %s", path)
                    except Exception as record_exc:  # the record must never mask the error
                        log.error("  could not write FAILED.json in %s: %s", review_dir, record_exc)
                raise

    @contextlib.contextmanager
    def _hearing_lock(self, video_id: str, start_s: float):
        """state/locks/<video>_<start>.lock, created exclusively, removed on exit.

        The lock folder sits beside work/ (the project's state/ in production).
        A lock left by a killed process is not cleared automatically; the error
        names the file so it can be deleted once no run is active.
        """
        lock_dir = self.work.parent / "state" / "locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        path = lock_dir / f"{video_id}_{int(round(float(start_s)))}.lock"
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise HearingBusyError(
                f"{video_id}:{int(round(float(start_s)))} is being produced by another run "
                f"({path}); delete the lock only if no run is active") from None
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "started_at": _now()}))
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)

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
        inside = [i for i, n in enumerate(names) if n.endswith("._produce_attempt")]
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
                         prepared_plan: dict[str, Any] | None = None,
                         source_media: tuple[Path, float] | None = None,
                         workflow: str = "full_pair") -> dict[str, Any]:
        if workflow not in {"full_pair", "short_only"}:
            raise ValueError(f"unknown production workflow: {workflow}")
        work = self.work / docket.video_id
        case_key = self.store.case_key(docket.video_id, case["start_s"])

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
        # Segmentation sees ten-second transcript lines, so a final boundary can
        # land several seconds before the closing acknowledgment. When the next
        # case is known and close, extend only into that bounded gap. This keeps
        # the full ending without crossing into the next defendant.
        next_start = self.store.next_case_start(docket.video_id, windows[-1][0])
        final_start, final_end = windows[-1]
        boundary_cap = None
        if next_start is not None and 1.0 <= next_start - final_end <= 12.0:
            boundary_cap = next_start - 1.0
            windows[-1] = (final_start, boundary_cap)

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
            lo, hi = max(lf_windows[0][0], b0 - 300.0), min(lf_windows[-1][1], b1 + 600.0)
            log.info("  case: window %.0f s is merged hearings - keeping %s-%s around the banger",
                     sum(e - s for s, e in lf_windows), hhmmss(lo), hhmmss(hi))
            lf_windows = [(lo, hi)]
            story_case["start_s"], story_case["end_s"] = lo, hi
            story_case["story_windows"] = [[lo, hi]]
        lf_start = lf_windows[0][0]
        lf_end = lf_windows[-1][1]
        used_s = sum(e - s for s, e in lf_windows)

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
        # Provenance for whichever manifest this attempt writes (SAFETY R7).
        self._manifest_transcript = _transcript_provenance(transcript)
        meta = _docket_meta(docket)

        log.info(
            "  download: section %s–%s (%.1f min span, %.1f min used, "
            "not the full %.1f hr stream)",
            hhmmss(lf_start), hhmmss(lf_end),
            (lf_end - lf_start) / 60, used_s / 60, docket.duration_s / 3600,
        )
        if source_media is None:
            dl = dict(lf_cfg.get("download") or {})
            source, offset = render.download_section(
                docket.video_id, lf_start, lf_end, work / f"{case_key.replace(':', '_')}.mp4",
                min_height=int(dl.get("min_height", render.SECTION_MIN_HEIGHT)),
                clients=dl.get("player_clients"),
                margin_s=float(dl.get("margin_s", render.SECTION_MARGIN_S)),
            )
        else:
            source, offset = Path(source_media[0]).resolve(), float(source_media[1])
            info = readiness.probe_video(source)
            if offset > lf_start or offset + info["duration_s"] < lf_end:
                raise ValueError("resumed source does not cover the full hearing render window")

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
        # ONE live editor (spec §4, 2026-09-28): the banger route. The older
        # editors stay in the tree for historical manifests and are reached
        # only by naming them explicitly in output.short.editor.
        # The Short is edited BEFORE the titles: one plan. The packaging sells
        # the story the Short's edit tells (its question, hook and payoff); the
        # Short needs nothing from the package but its title, set after.
        self._route_short(source, offset, story_case, case_key, {"short_title": ""}, review_dir,
                          sh_cfg, crop, bg_crop, transcript, result)

        from . import locked_packaging
        log.info("  package: three source-backed A/B/C concepts selling the Short's story")
        pkg = locked_packaging.produce(self.analyzer, transcript, story_case, case_key, review_dir,
                                       _short_story(result))
        result["package"] = pkg
        # The Short cover stamp is 1-4 words (the compositor used to refuse a
        # long stamp only after both renders).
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
            self.cfg.get("packaging.longform.tags", []), story_case, pkg,
        )
        self._title_short(pkg, result)
        # Keep the locked copy reviewable even if a later media render fails.
        self._write_packaging_txt(review_dir, docket, story_case, pkg, {"case_key": case_key})

        # THE LONG-FORM: one entry point (src/boydclips/longform.py). It plans
        # the court-call start, the Zoom-logo crop, SPEC §4's only two cuts
        # (black screen, explicit call-back), the 8-20 min bounds, the -14 LUFS
        # master and the watermark spot, renders once, and gates the finished
        # file; a hearing too short for the floor raises LongformHold.
        #
        # With a Short in hand, a long-form that is held or fails makes the case
        # Short-only: the reason is recorded (manifest longform_held, REVIEW.txt)
        # and the error goes no further. Without a Short it raises as before.
        #
        # A MOMENT is a short, not a long-form (claude/MOMENTS.md), so the
        # long-form floor does not apply to it; the ceiling and every other
        # check still do.
        is_moment = case.get("source") == "moments"
        producer = pkg.get("producer_brain") or {}
        try:
            lf_record = longform.build_longform(
                source=source, offset=offset, windows=lf_windows, words=transcript.words,
                lf_cfg=lf_cfg, out_path=review_dir / "longform.mp4", case=story_case,
                producer_cold_open=(producer.get("cold_open") if producer else None),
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
                pkg["longform_title"], "", SPEC_VERSION,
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
                "title": pkg["longform_title"],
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

        # Thumbnails last: the long-form's A/B/C and the Short cover step are
        # prepared together from one frame (cover_gen), so the cover is bound
        # after them; a Short-only case prepares the cover step alone. A failure
        # here is recorded in outputs.thumbnail and the renders stand.
        try:
            if result.get("packaging_held"):
                result["thumbnail"] = {"error": f"packaging held: {result['packaging_held']['reason']}"}
            elif result["longform"]:
                result["thumbnail"] = self._produce_thumbnail(source, offset, story_case, pkg, review_dir)
                if result.get("short"):
                    # Packaging only: source portraits, no rerender or changes to the edit.
                    self._default_short_cover(review_dir, pkg, result)
            else:
                result["short"]["vertical_thumbnail"] = self._short_only_cover(
                    source, offset, story_case, review_dir, pkg, Path(result["short"]["file_path"]))
        except Exception as exc:
            log.error("  thumbnail failed (recorded; the renders stand): %s: %s", type(exc).__name__, exc)
            result["thumbnail"] = {"error": f"{type(exc).__name__}: {exc}"[:4000]}
        self._write_manifest(review_dir, docket, story_case, pkg, result)
        self._copy_review_package(review_dir, result)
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
        for unused in ("longform_title", "thumbnail_quote", "thumbnail_quote_yellow", "packaging_pairs"):
            pkg.pop(unused, None)

        # ONE editor (spec §4): the banger route, whatever the transcript
        # says. (This used to pick payoff_first vs V2 by a sentencing regex.)
        # The wrapper stays off by spec; the end card is render_short's own
        # always-on stage, so nothing here switches it off.
        short_cfg = dict(sh_cfg)
        short_cfg["wrapper"] = {"enabled": False}
        short_cfg["punch_ins"] = {**dict(short_cfg.get("punch_ins") or {}), "enabled": True}
        captions_cfg = dict(short_cfg.get("captions") or {})
        captions_cfg["rail"] = {**dict(captions_cfg.get("rail") or {}),
                                "mode": "karaoke", "active_color": "&H000000FF"}
        short_cfg["captions"] = captions_cfg
        short_case = dict(story_case)
        short_case.pop("approved_narrated_intro", None)
        short_case.pop("approved_vertical_thumbnail", None)
        result: dict[str, Any] = {"workflow": "short_only", "case_key": case_key,
                                  "review_dir": review_dir, "package": pkg,
                                  "longform": None, "short": None}
        crop = render.detect_content_crop(source) if short_cfg.get("autocrop", True) else None
        bg_crop = crop or (render.detect_content_crop(source, min_agreement=0.25)
                           if short_cfg.get("autocrop", True) else None)
        self._route_short(source, offset, short_case, case_key, pkg, review_dir,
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
            self._short_only_cover(source, offset, story_case, review_dir, pkg, Path(result["short"]["file_path"])))
        result["vertical_source"] = self._vertical_source(source, review_dir, short_cfg)
        if not (result["vertical_source"] or {}).get("file_path"):
            raise RuntimeError("Short-only vertical source failed; review bundle is incomplete")
        self._write_short_only_manifest(review_dir, docket, story_case, source, offset, pkg, result)
        self._copy_review_package(review_dir, result)
        return result

    def _short_only_cover(self, source: Path, offset: float, case: dict[str, Any],
                          review_dir: Path, pkg: dict[str, Any], short_path: Path) -> dict[str, Any]:
        """One vertical cover, prepared for generation (nothing generated here).

        Default: the Moore-recipe cover step from the real frame, PENDING until
        `boyd thumbs ... --approve`. The local compositor below it runs only
        with packaging.thumbnail.local_compositor on (rejected 2026-09-24)."""
        from PIL import Image
        from . import packaging_art

        cfg = dict(self.cfg.get("packaging.thumbnail", {}) or {})
        if not cfg.get("local_compositor"):
            from . import cover_gen
            try:
                cover_gen.prepare(source, offset, case, pkg, review_dir, cfg,
                                  landscape=False, cover=True)
            except ValueError as exc:
                raise EditorialHoldError(f"Short cover cannot be prepared: {exc}") from exc
            return cover_gen.bind_cover(review_dir, pkg, short_path)
        tiles = render.detect_tile_crops(source)
        if tiles is None:
            raise EditorialHoldError("Short cover needs identifiable Boyd and defendant tiles")
        anchor = float(case.get("packaging_frame_s", case.get("hook_start_s", case["start_s"])))
        with tempfile.TemporaryDirectory(prefix="short-cover-", dir=review_dir) as temp:
            work = Path(temp)
            frame = thumbnail._sharpest_frame(source, max(0, anchor - offset),
                                               float(cfg.get("search_window_s", 6)),
                                               int(cfg.get("frame_samples", 9)), work)
            side, side_source = thumbnail._judge_tile_side(frame, tiles, cfg)
            candidates = list(work.glob("cand_*.png")) or [frame]
            try:
                frame = packaging_art.choose_frame(candidates, tiles[0 if side == "left" else 1])
            except ModuleNotFoundError as exc:
                if exc.name != "mediapipe":
                    raise
                log.warning("  cover: expression ranking unavailable; using measured sharpest source frame")
            crops = [tuple(map(int, crop.removeprefix("crop=").split(":"))) for crop in tiles]
            with Image.open(frame) as raw:
                subjects = [raw.crop((x, y, x + w, y + h)).convert("RGB") for w, h, x, y in crops]
            boyd, defendant = subjects if side == "left" else subjects[::-1]
            boyd = boyd.crop((0, 0, boyd.width, round(boyd.height * .93)))
            defendant = defendant.crop((0, 0, defendant.width, round(defendant.height * .93)))
            faces = {role: packaging_art.subject_face(image, role)
                     for role, image in (("boyd", boyd), ("defendant", defendant))}
            paths = {}
            for role, image in (("boyd", boyd), ("defendant", defendant)):
                path = review_dir / f"packaging-{role}.png"
                image.save(path)
                paths[role] = str(path.resolve())
            source_frame = review_dir / "packaging-source.png"
            shutil.copy2(frame, source_frame)
        subjects_record = {"faces": faces, "source_frame": str(source_frame.resolve()),
                           "source_search_anchor_s": anchor, "boyd": paths["boyd"],
                           "defendant": paths["defendant"], "subject_side": side,
                           "side_source": side_source}
        (review_dir / "packaging-subjects.json").write_text(
            json.dumps(subjects_record, ensure_ascii=False, indent=2), encoding="utf-8")
        return short_thumbnail.build_default(review_dir, pkg["short_cover_text"], short_path)

    def _write_short_only_manifest(self, review_dir: Path, docket: discover.Docket,
                                   case: dict[str, Any], source: Path, offset: float,
                                   pkg: dict[str, Any], result: dict[str, Any]) -> None:
        short = result["short"]
        vertical = result["vertical_source"]
        cover = short["vertical_thumbnail"]
        # Edit ranges are review pointers, not proof of a meaningful exchange.
        # Only a person who reviews the finished cut can record an interaction PASS.
        raw_ranges = (short.get("edit_plan") or {}).get("segments") or []
        source_ranges: list[dict[str, float]] = []
        for row in raw_ranges:
            if not isinstance(row, (list, tuple)) or len(row) != 2:
                continue
            try:
                start_s, end_s = float(row[0]), float(row[1])
            except (TypeError, ValueError):
                continue
            if (math.isfinite(start_s) and math.isfinite(end_s)
                    and float(case["start_s"]) <= start_s < end_s <= float(case["end_s"])):
                source_ranges.append({"start_s": start_s, "end_s": end_s})
        source_ranges_valid = bool(source_ranges) and len(source_ranges) == len(raw_ranges)
        interaction_review = {
            "status": "HOLD", "release_ready": False,
            "reason": ("Awaiting reviewer PASS on the actual interaction, context, and payoff"
                       if source_ranges_valid else
                       "Missing or invalid edit-plan source timestamps; reviewer evidence cannot be verified"),
            "pass_requires": ("Reviewer identifies a claim or question and response or decision "
                              "in the finished Short, cites each source start_s/end_s, and confirms "
                              "enough context and a complete payoff"),
            "candidate_source_ranges": source_ranges,
            "source_ranges_valid": source_ranges_valid,
            "reviewer": None, "reviewed_at": None,
            "claim_or_question": None, "response_or_decision": None,
        }
        manifest = {"spec_version": SPEC_VERSION, "workflow": "short_only",
                    "status": "candidate", "review_required": True, "generated_at": _now(),
                    "source": {"video_id": docket.video_id, "url": docket.url,
                               "title": docket.title, "docket_date": docket.docket_date,
                               "session": docket.session,
                               "stream_kind": getattr(docket, "stream_kind", None),
                               "file_path": str(source.resolve()),
                               "sha256": readiness.sha256_file(source), "offset_s": offset},
                    "transcript": self._transcript_record(result),
                    "case": {"case_key": result["case_key"], "start_s": case["start_s"],
                             "end_s": case["end_s"], "story_windows": case.get("story_windows")},
                    "packaging": pkg, "short_editor": result.get("short_editor"),
                    "packaging_held": result.get("packaging_held"),
                    "interaction_review": interaction_review,
                    "presentation": {"wrapper": False, "narration": False,
                                     "added_sfx": "end card whoosh", "end_card": "FULL VIDEO OUT NOW",
                                     "karaoke": "red", "punch_ins": True},
                    "outputs": {"short": short, "vertical_source": vertical,
                                "short_cover": cover},
                    "sha256": {"short.mp4": readiness.sha256_file(Path(short["file_path"])),
                               "vertical_source.mp4": readiness.sha256_file(Path(vertical["file_path"])),
                               # None while the generated cover waits for approval
                               "short_cover.png": (readiness.sha256_file(Path(cover["file_path"]))
                                                   if cover.get("file_path") else None)}}
        (review_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [f"SHORT-ONLY REVIEW — {docket.video_id}",
                  f"Case: {result['case_key']}", "Status: local candidate; editorial review required",
                  "Interaction editorial status: HOLD; no reviewer PASS recorded.",
                  "Technical QC does not establish a discussion-worthy courtroom interaction.",
                  "Reviewer PASS requires a source-timestamped claim or question and response or decision, "
                  "enough context and a complete payoff. HOLD a one-sided lecture or warning.",
                  ("Candidate source ranges (review pointers, not editorial proof): "
                   + ", ".join(f"{row['start_s']:.3f}-{row['end_s']:.3f}s" for row in source_ranges)
                   if source_ranges_valid else
                   "Source timestamp evidence missing or invalid; interaction stays HOLD."),
                  f"Source: {docket.url}", f"Source section: {source.resolve()} (offset {offset:.3f}s)",
                 f"Short: short.mp4 ({short['duration_s']:.3f}s)",
                 f"Title candidate: {short['title']}",
                 (f"Cover: HELD - {cover['held']}" if cover.get("held")
                  else f"Cover: {Path(cover['file_path']).name} ({pkg['short_cover_text']})" if cover.get("file_path")
                  else f"Cover: generation PENDING ({pkg['short_cover_text']}) - nothing generated; "
                       f"approve with: {cover.get('approve_command') or 'boyd thumbs --manifest <manifest> --approve'}"),
                 "Vertical source: vertical_source.mp4 (full downloaded case section)",
                 "Edit plan: short_plan.json and short_plan.txt",
                 f"Visual QC: {(result.get('short_editor') or {}).get('visual_qc', {}).get('contact_sheet')}",
                 *render_watch.review_lines((result.get("short_editor") or {}).get("render_watch")),
                 "Presentation: red karaoke, punch-ins, FULL VIDEO OUT NOW end card + whoosh; no wrapper narration",
                 "Review complete Short and cover at phone size with audio before release.",
                 "No upload or publication was performed."]
        (review_dir / "REVIEW.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _payoff_packaging_copy(self, pkg: dict[str, Any], case: dict[str, Any], case_key: str,
                              review_dir: Path, prepared_plan: dict[str, Any] | None) -> None:
        """Carry existing A/B/C copy as atomic pairs without invoking the image planner."""
        vid, start = case_key.split(":", 1)
        pairs: dict[str, dict[str, Any]] = {}
        provenance: dict[str, str] = {}

        def apply(rows: Any, source: str) -> None:
            if not isinstance(rows, list):
                return
            labels = [row.get("label") for row in rows if isinstance(row, dict)]
            for row in rows:
                if not isinstance(row, dict) or row.get("label") not in ("A", "B", "C"):
                    continue
                label = row["label"]
                # Never repair a half-pair by borrowing text from another arm.
                if labels.count(label) != 1 or not row.get("title") or not row.get("thumbnail_text"):
                    pairs[label] = {"label": label, "title": "UNKNOWN", "thumbnail_text": "UNKNOWN"}
                    provenance[label] = f"{source}: incomplete or duplicate pair"
                    continue
                pairs[label] = {**row, "title": censor(str(row["title"])),
                                "thumbnail_text": censor(str(row["thumbnail_text"]))}
                provenance[label] = source

        def from_plan(plan: Any, source: str) -> None:
            if not isinstance(plan, dict):
                return
            binding = plan.get("case_source") or {}
            if (not isinstance(binding, dict) or binding.get("internal_case_id") != case_key
                    or binding.get("video_id") != vid):
                return
            titles, thumbs = plan.get("title_angles"), plan.get("thumbnail_plan")
            if not isinstance(titles, list) or len(titles) != 3 or not isinstance(thumbs, list):
                return
            # Producer's schema orders titles A/B/C and labels thumbnails by concept.
            rows = []
            for label, title in zip("ABC", titles):
                matches = [row for row in thumbs if isinstance(row, dict) and row.get("concept") == label]
                if not isinstance(title, dict) or len(matches) != 1:
                    continue
                rows.append({"label": label, "title": title.get("title"),
                             "thumbnail_text": matches[0].get("text")})
            apply(rows, source)

        # Reuse only the same case's copy. Missing/broken sidecars do not block editing.
        for name in ("producer_plan.json", "manifest.json"):
            path = review_dir / name
            if not path.is_file():
                continue
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                if name == "producer_plan.json":
                    from_plan(saved, name)
                elif (isinstance(saved, dict) and (saved.get("source") or {}).get("video_id") == vid
                      and float((saved.get("case") or {}).get("start_s", -1)) == float(start)):
                    apply((saved.get("packaging") or {}).get("packaging_pairs"), name)
            except (ValueError, TypeError, AttributeError, OSError):
                log.warning("  package: could not reuse %s copy; continuing with available evidence", name)
        from_plan(prepared_plan, "prepared_plan")
        apply(case.get("packaging_pairs"), "case_override")
        pkg["packaging_pairs"] = [pairs.get(label, {"label": label, "title": "UNKNOWN",
                                                   "thumbnail_text": "UNKNOWN"}) for label in "ABC"]
        pkg["packaging_copy_source"] = provenance
        primary = pairs.get("A") or {}
        if primary.get("title") and primary["title"] != "UNKNOWN":
            pkg["longform_title"] = primary["title"]
            pkg["thumbnail_quote"] = primary["thumbnail_text"]
            pkg["thumbnail_quote_yellow"] = censor(str(primary.get("thumbnail_yellow") or ""))
        short_pair = pairs.get("C") or primary
        if short_pair.get("title") and short_pair["title"] != "UNKNOWN":
            pkg["short_title"] = short_pair["title"]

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
        ]
        thumbnail = result.get("thumbnail") or {}
        thumb_path = thumbnail.get("file_path") if isinstance(thumbnail, dict) else None
        if thumb_path:
            sources.append((Path(str(thumb_path)).name, Path(str(thumb_path))))
        for label, path in (thumbnail.get("candidates") or {}).items():
            if label in "ABC" and len(label) == 1:
                sources.append((f"{label}{Path(path).suffix.lower() or '.png'}", Path(path)))
        # Generation waiting for approval: put the PENDING note in front of Nathan.
        # Once generated, the note is stale and the rerun below removes it.
        from . import cover_gen
        cover_block = (result.get("short") or {}).get("vertical_thumbnail") or {}
        pending = cover_gen.PENDING in (thumbnail.get("generation_status"), cover_block.get("generation_status"))
        if pending and (review_dir / "thumbs" / "PENDING.md").is_file():
            sources.append(("THUMBNAILS-PENDING.md", review_dir / "thumbs" / "PENDING.md"))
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
                    "THUMBNAILS-PENDING.md", "SHORT_DESCRIPTION.txt",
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
        from .locked_packaging import VERSION as packaging_version
        from .upload_packaging import deliver_images, retire_current
        if thumbnail.get("mode") == packaging_version or (
                thumbnail.get("mode") == cover_gen.MODE and thumbnail.get("complete") is True):
            # Also expose the four current images directly in BOYD TODAY.
            report["packaging_delivery"] = deliver_images(
                review_dir, Path(today_report["destination"]), BOYD_TODAY_INBOX,
                thumbnail.get("recommended_pair"))
        elif thumbnail.get("mode") == cover_gen.MODE:
            # Nothing generated yet: the root must not keep another case's images.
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
                    pkg.get("longform_title"),
                    pkg.get("short_title"),
                    _proceeding_label(str(case["proceeding_type"]))
                    if case.get("proceeding_type") else None,
                )
                if value and str(value).strip()
            ),
            "UNKNOWN",
        )
        thumbnail = result.get("thumbnail") or {}
        thumbnail_path = thumbnail.get("file_path") if isinstance(thumbnail, dict) else None
        # Real names on disk: generated images are .jpg, the old compositor's .png.
        images = {stem: next((f"{stem}{ext}" for ext in (".jpg", ".png") if (review_dir / f"{stem}{ext}").is_file()),
                             None) for stem in ("A", "B", "C", "short_cover")}
        files = [name for name in ("longform.mp4", "short.mp4", "vertical_source.mp4") if (review_dir/name).is_file()]
        files += [name for name in images.values() if name]
        if thumbnail_path and Path(str(thumbnail_path)).is_file() and Path(str(thumbnail_path)).name not in files:
            files.append(Path(str(thumbnail_path)).name)
        pairs = {
            str(row.get("label")): row
            for row in (pkg.get("packaging_pairs") or [])
            if isinstance(row, dict) and row.get("label") in ("A", "B", "C")
        }

        def pair_text(label: str, field: str) -> str:
            return censor(str((pairs.get(label) or {}).get(field) or "UNKNOWN").strip())

        recommended = str(pkg.get("recommended_pair") or "").upper()
        if pairs and recommended not in pairs:
            raise ValueError("A/B/C recommendation must match a source-backed pair")
        if recommended not in pairs:
            recommended = "PENDING"
        # No CASE: line - it carried the defendant's name into a text surface.
        lines = [
            f"VIDEO: {docket.video_id}:{start_text}",
            f"WHAT HAPPENS: {censor(what_happens)}",
            f'BEST LINE: "{censor(str(pkg.get("hook_line") or "UNKNOWN").strip())}"',
            f"LONG TITLE: {censor(str(pkg.get('longform_title') or 'UNKNOWN').strip())}",
            f"SHORT TITLE: {censor(str(pkg.get('short_title') or 'UNKNOWN').strip())}",
            f"TITLE_A: {pair_text('A', 'title')}",
            f"THUMB_A: {pair_text('A', 'thumbnail_text')}",
            f"TITLE_B: {pair_text('B', 'title')}",
            f"THUMB_B: {pair_text('B', 'thumbnail_text')}",
            f"TITLE_C: {pair_text('C', 'title')}",
            f"THUMB_C: {pair_text('C', 'thumbnail_text')}",
            "FILES:",
            *(f"- {name}" for name in files),
            f"RECOMMENDED_PAIR: {recommended} (review before approval)",
            "LAYOUT_A: large closeups and red arrow on defendant",
            f"YELLOW_A: {censor(', '.join((pairs.get('A') or {}).get('thumbnail_yellow_words') or []))}",
            "LAYOUT_B: Boyd speaks; arrow identifies defendant",
            "LAYOUT_C: red top banner; defendant dominant with Boyd inset",
            "SHORT_COVER: Moore reference; Boyd top, defendant bottom, large faces, huge white/red 2-4 word stamp",
            "MATCHED COPY: Keep each reviewed title with its source-backed image. "
            "Reject unsupported claims, invented quotes, and missing legal context.",
            "UPLOAD: ONE video. Test & Compare with matched A/B/C on that video. "
            "If unavailable, use the approved selected pair and save the other images. "
            "Never upload three videos to fake a test.",
        ]
        path = review_dir / "PACKAGING.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        suggestion = (f"Recommendation: title {recommended} + {images[recommended] or recommended + ' image'} "
                      "from PACKAGING.txt; " if recommended in pairs else "No A/B/C recommendation yet; ")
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
                f"Cover: {images['short_cover'] or 'short_cover (not generated yet)'}\n"
                "Description: SHORT_DESCRIPTION.txt - replace PASTE-LONG-FORM-URL-HERE "
                "with the long-form's URL first.\n")
        (review_dir / "UPLOAD.txt").write_text(
            "Upload longform.mp4 ONCE. Reuse its video ID on every retry.\n"
            + suggestion
            + "approve the selected pair before upload. Not Made for Kids.\n"
            "In YouTube Studio, check Test & Compare / A/B testing on that same video.\n"
            "Use matched title + thumbnail variants A, B, C. Verify the saved/running test.\n"
            "If unavailable (including thumbnail-only tests that cannot keep titles matched), "
            "use the approved selected pair. Keep the other images in this Desktop case folder.\n"
            "Never make three uploads, rotate thumbnails pretending it is a test, or rewrite titles.\n"
            "A separately requested Short is a different asset, not an A/B/C test upload.\n"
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
                  "workflow": data.get("workflow")}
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

    def _route_short(self, source: Path, offset: float, case: dict[str, Any], case_key: str,
                     pkg: dict[str, Any], review_dir: Path, sh_cfg: dict[str, Any],
                     crop: str | None, bg_crop: str | None, transcript: Any,
                     result: dict[str, Any]) -> None:
        """The banger editor unless an old one is NAMED in output.short.editor
        ("historical_legacy" / "historical_v2" / "historical_payoff_first");
        the old values "legacy" / "v2" / "payoff_first" no longer select them."""
        editor = str(sh_cfg.get("editor", "banger")).lower()
        if editor == "historical_legacy":
            return self._short_legacy(source, offset, case, case_key, pkg, review_dir,
                                      sh_cfg, crop, bg_crop, transcript, result)
        if editor in ("historical_v2", "historical_payoff_first"):
            old = dict(sh_cfg, editor="v2" if editor == "historical_v2" else "payoff_first")
            return self._short_v2(source, offset, case, case_key, pkg, review_dir,
                                  old, crop, bg_crop, transcript, result)
        return self._short_banger(source, offset, case, case_key, pkg, review_dir,
                                  sh_cfg, crop, bg_crop, transcript, result)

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
        sh_cfg = dict(sh_cfg)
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
        pre = editor.plan_short(case, case_key, words, pcfg)
        rec["transcript_plan"] = {"ok": pre.ok, "refusal": pre.refusal, "duration_s": round(pre.duration_s, 3)}
        if not pre.ok:
            return hold(pre.refusal, pre)
        src_len = render.probe_duration(source)
        lo = max(float(case["start_s"]), offset,
                 pre.segments[0].start_s - float(pcfg.get("opener_lookback_s", 60.0)) - 5.0)
        # The brain edit may reach anywhere in the hearing around the banger
        # (payoff_editor._brain_cut: -90 s .. +480 s), so the measured region -
        # tiles, word timing, speakers - covers the same span.
        reach = 480.0 if sh_cfg.get("brain_edit", True) else 15.0
        lo = max(float(case["start_s"]), offset, min(lo, pre.segments[0].start_s - 95.0))
        hi = min(float(case["end_s"]), offset + src_len, max(pre.segments[-1].end_s + 15.0,
                                                             pre.segments[0].start_s + reach))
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
            # the same region as the attribution below, so the ECAPA pass is shared
            return diarize.speaking_scores(source, offset, region, boyd_face, faces)

        tiles = short_tiles.identify(source, offset, probe, speech_activity=speaking)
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
        att = diarize.attribute_words(source, offset, aligned, idx, region, tiles.boyd_face, tiles.defendant_face)
        rec["speakers"] = att.as_dict()
        (review_dir / "speakers_words.json").write_text(json.dumps(att.evidence, indent=0), encoding="utf-8")
        if not (att.record.get("diarization") or {}).get("ok"):
            log.warning("  speakers: diarisation FAILED (%s) - recorded; lips carry the attribution",
                        (att.record.get("diarization") or {}).get("error"))

        # 5. the final plan: measured times, known speakers
        # The brain's retention edit (output.short.brain_edit; the rule cut is
        # the guardrailed fallback and is what the pre-plan above used).
        choose = None
        if sh_cfg.get("brain_edit", True) and callable(getattr(self.analyzer, "short_edit", None)):
            choose = lambda rows, err: self.analyzer.short_edit(case, rows, err)  # noqa: E731
        watch = (self.analyzer.short_watch
                 if choose is not None and callable(getattr(self.analyzer, "short_watch", None)) else None)
        plan = editor.plan_short(case, case_key, aligned, pcfg, speakers=att.labels, choose=choose, watch=watch)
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
        if plan.beats and plan.beats[0].get("speaker") not in ("boyd",):
            return hold(f"the Short does not open on Boyd (first line is {plan.beats[0].get('speaker')})", plan)
        record_plan(plan)
        log.info("  plan: %.1fs around the banger, %d line(s), %d cut(s), ending on the %s",
                 plan.duration_s, len(plan.beats), len(plan.interior_cuts), plan.anchor.get("kind"))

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
        checks = layout.composition_checks(comp, overlay, require_end_card=True)
        flags = [bool(s["punch"]) for s in comp["segments"]]
        punch_runs = sum(1 for k, p in enumerate(flags) if p and (k == 0 or not flags[k - 1]))
        rec["composition"] = {k: v for k, v in comp.items() if not k.startswith("_")}
        rec["presentation"] = {"segment_focus": focus, "segment_punch": punch}
        rec["punch_ins"] = {"count": punch_runs,
                            "lines": [{"text": b["text"], "speaker": b.get("punch_speaker"), "start_s": b["start_s"]}
                                      for b in plan.beats if b.get("key")]}
        rec["overlay"] = overlay
        rec["composition_checks"] = checks
        bad = [c["check"] for c in checks if not c["ok"]]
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
        tile_filters = (render.camera_grade_filter(color_cfg, "defendant"), render.camera_grade_filter(color_cfg, "boyd"))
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
            hard = sorted(editor.caption_hard_breaks(plan, stream, pcfg, words=aligned))
            for attempt in (1, 2):
                cres = captions.plan_captions(stream, cap_cfg, hard, None)
                cards = cres["cards"]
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
                    mute_spans=mutes,
                )
                loud = self._master_short_audio(sh_path, sh_cfg)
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
                "end_card": {"text": card["text"], "text_present": card["text_present"],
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
        if sh_cfg.get("render_watch", True):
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
        rec["ok"] = True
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
        result["short"]["vertical_thumbnail"] = self._produce_short_vertical_thumbnail(
            sh_path, case.get("approved_vertical_thumbnail"), review_dir)

    # ------------------------------------------------------------ short: V2

    def _short_v2(self, source: Path, offset: float, case: dict[str, Any], case_key: str,
                  pkg: dict[str, Any], review_dir: Path, sh_cfg: dict[str, Any],
                  crop: str | None, bg_crop: str | None, transcript: Any,
                  result: dict[str, Any]) -> None:
        """Run the selected transcript editor and reuse the existing renderer:
        render on the FIXED 50/50 courtroom layout with subject-centred tiles
        and punch-ins inside the tile, captions on the divider rail, no end
        card, then QC the file and its composition.

        SAME-CASE GUARANTEE. The plan is built from this case's own span of
        the transcript and bound to `case_key`; verify_same_case(),
        verify_chronology() and verify_continuity() re-check the binding,
        the ranges, the order and every interior join right before the
        render, and the manifest carries outputs.short.source_case_key plus
        the whole edit plan.
        """
        from . import captions, layout
        payoff_first = str(sh_cfg.get("editor", "v2")).lower() == "payoff_first"
        if payoff_first:
            from . import payoff_editor as shorts_editor
        else:
            from . import shorts_editor
        sh_cfg = dict(sh_cfg)
        pcfg = {} if payoff_first else dict(sh_cfg.get("planner") or {})
        pcfg.setdefault("max_duration_s", sh_cfg.get("max_duration_s", SHORTS_MAX_S))
        w_px, h_px = sh_cfg.get("resolution", [1080, 1920])
        pcfg["canvas_h"] = int(h_px)
        # the V2 caption style: the shared caption keys, overridden by `rail`
        cap_cfg = dict(sh_cfg.get("captions", {}))
        cap_cfg.update(dict(cap_cfg.pop("rail", {}) or {}))
        cap_cfg = captions.resolve_style(cap_cfg)
        short_case = dict(case)
        # The new editor must see the entire case, including an outcome the
        # Producer's earlier Short selection may have omitted.
        brain_plan = {} if payoff_first else (case.get("producer_short_plan") or {})
        brain_sequence = list(brain_plan.get("sequence") or [])
        if brain_sequence:
            pcfg["producer_preserve_ranges"] = [
                [float(row["start_s"]), float(row["end_s"])] for row in brain_sequence
            ]
            short_case["start_s"] = min(float(row["start_s"]) for row in brain_sequence)
            short_case["end_s"] = max(float(row["end_s"]) for row in brain_sequence)
            short_case["short_segments"] = [
                {
                    "beat": str(row.get("role") or "moment"),
                    "start_s": float(row["start_s"]),
                    "end_s": float(row["end_s"]),
                    "quote": str(row.get("quote") or ""),
                }
                for row in brain_sequence
            ]
            short_case["hook_quote"] = str(brain_plan.get("hook") or "")
            short_case["hook_start_s"] = float(brain_plan.get("hook_start_s") or short_case["start_s"])
            short_case["editorial"] = dict(short_case.get("editorial") or {})
            payoff_row = next(
                (row for row in reversed(brain_sequence)
                 if str(row.get("role") or "").lower() in {"payoff", "decision", "outcome", "consequence"}),
                brain_sequence[-1],
            )
            short_case["editorial"]["money_moment"] = str(
                payoff_row.get("quote") or brain_plan.get("payoff") or short_case["hook_quote"]
            )
            short_case["editorial"]["money_moment_s"] = float(payoff_row["start_s"])
            result.setdefault("short_editor", {})["producer_brain_source"] = {
                "decision": brain_plan.get("decision"),
                "chronology_strategy": brain_plan.get("chronology_strategy"),
                "hook": brain_plan.get("hook"),
                "hook_start_s": brain_plan.get("hook_start_s"),
                "hook_end_s": brain_plan.get("hook_end_s"),
                "payoff": brain_plan.get("payoff"),
                "sequence": brain_sequence,
            }

        def _record(plan: Any, tile_map: dict[str, Any]) -> None:
            plan_data = plan.as_dict()
            (review_dir / "short_plan.txt").write_text(shorts_editor.describe(plan), encoding="utf-8")
            (review_dir / "short_plan.json").write_text(
                json.dumps(plan_data, ensure_ascii=False, indent=2), encoding="utf-8")
            result.setdefault("short_editor", {})
            result["short_editor"].update({
                "ruleset": shorts_editor.RULESET, "ok": plan.ok, "refusal": plan.refusal,
                "total": plan.total, "scores": plan.scores, "case_key": case_key,
                "anchor": plan.anchor, "tile_map": tile_map,
                "source_segments": plan_data.get("segments") or [],
            })
            if brain_plan:
                result["short_editor"]["producer_alignment"] = shorts_editor.producer_alignment(plan, brain_plan, transcript.words)
            if case.get("shortable") and not plan.ok:
                log.warning("  short: MISMATCH — the scorer marked the case shortable; %s found no valid mini-story",
                            shorts_editor.RULESET)
                result["short_editor"]["mismatch_with_scorer"] = "scorer said shortable; planner refused"
            elif plan.mismatch_with_scorer:
                log.info("  short: %s", plan.mismatch_with_scorer)
                result["short_editor"]["mismatch_with_scorer"] = plan.mismatch_with_scorer

        # 1. Plan on the transcript alone first. This touches no media, so a
        #    case with no mini-story costs nothing.
        pre = shorts_editor.plan_short(short_case, case_key, transcript.words, pcfg, cap_cfg)
        if not pre.ok:
            # Auto-captions with no '>>' markers and no punctuation (the 2024
            # dockets) give the text splitter one turn; the diarised pass below
            # can still read the hearing, so the refusal is deferred to it.
            case_words = [
                w for w in transcript.words
                if short_case["start_s"] <= w.t <= short_case["end_s"]
            ]
            if payoff_first or shorts_editor.has_speaker_structure(case_words):
                _record(pre, {})
                log.info("  render: no short — %s", pre.refusal)
                return
            log.info("  short: transcript has no speaker structure (no '>>' markers, no punctuation) — "
                     "deferring the plan to diarisation (%s)", pre.refusal)

        # 2. The two tiles and which one is hers. The fixed layout NEEDS both
        #    tiles; a source they cannot be measured on is refused with the
        #    reason (the long-form still ships).
        tiles = None
        tile_map: dict[str, Any] = {}
        try:
            tiles = render.detect_tile_crops(source)
        except Exception as exc:
            log.warning("  framing: tile detection failed (%s)", exc)
        if tiles:
            tile_map = self._judge_tile_map(source, offset, case, tiles, sh_cfg, review_dir)
            if not tile_map.get("boyd"):
                pre.ok = False
                pre.refusal = f"Boyd's tile is not verified ({tile_map.get('source')}) - no guessed side"
                _record(pre, tile_map)
                log.info("  render: no short — %s", pre.refusal)
                return
            sh_cfg["vertical_mode"] = "duo_fill"
            log.info("  framing: fixed 50/50 — top %s | bottom %s; Boyd tile=%s (%s)",
                     tiles[0], tiles[1], tile_map.get("boyd"), tile_map.get("source"))
        else:
            pre.ok = False
            pre.refusal = "the two Zoom tiles could not be measured on this source; the fixed 50/50 layout needs both"
            _record(pre, {})
            log.info("  render: no short — %s", pre.refusal)
            return

        # 3. Speaker turns. Diarisation is advisory: the planner labels turns
        #    from the transcript and lets the ECAPA turns override Boyd /
        #    not-Boyd when they exist.
        diar = None
        result.setdefault("short_editor", {})["diarization"] = {
            "ok": None, "skipped": "payoff_first editor has no speaker step" if payoff_first else None}
        try:
            raw = [] if payoff_first else diarize.diarize(source)
            if not payoff_first:
                result["short_editor"]["diarization"] = {"ok": True, "turns": len(raw)}
            if raw:
                absolute_turns = [(t + offset, who) for t, who in raw]
                relevant_speakers = {
                    who for index, (start, who) in enumerate(absolute_turns)
                    if start < short_case["end_s"] and
                    (absolute_turns[index + 1][0] if index + 1 < len(absolute_turns) else float("inf")) > short_case["start_s"]
                }
                if len(relevant_speakers) <= 1 and shorts_editor.has_speaker_structure(
                    transcript.slice(short_case["start_s"], short_case["end_s"])
                ):
                    log.warning("  speakers: audio labels collapse this exchange to one speaker; using transcript turns")
                else:
                    diar = absolute_turns
                    log.info("  speakers: %d diarised turns", len(diar))
        except Exception as exc:
            # recorded in the manifest, never silently skipped (2026-09-28)
            result["short_editor"]["diarization"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            log.warning("  speakers: diarisation unavailable (%s) — transcript labels only", exc)

        # 4. The plan, now with the tile map, diarised turns and measured silence.
        silences = []
        if brain_plan or payoff_first:
            silences = render.detect_silences(source, noise_db=-30.0, min_silence_s=0.30)
            pcfg["verified_audio_silences"] = [[a + offset, b + offset] for a, b in silences]
        plan = shorts_editor.plan_short(
            short_case, case_key, transcript.words, pcfg, cap_cfg, diar=diar,
            tile_map=tile_map if tile_map.get("boyd") else None,
        )
        _record(plan, tile_map)
        if not plan.ok:
            log.info("  render: no short — %s (%s)", plan.refusal,
                     "the transcript-only plan had passed; diarisation changed the read" if pre.ok
                     else "transcript-only plan refused too; diarisation did not rescue it")
            return
        # 2026-09-16: this is how a Short nobody wanted got rendered. When the
        # scorer calls a case shortable but the planner finds no mini-story in
        # it, a Producer plan can still hand over ranges that pass QC — the
        # ranges are exact, the captions are clean, and the result is lame,
        # because the case never had a Short in it. That now needs an explicit
        # override recorded on the plan itself; without one the run stops before
        # anything is rendered.
        forced = (not pre.ok and bool(case.get("shortable"))) or \
            result.get("short_editor", {}).get("mismatch_with_scorer") == "scorer said shortable; planner refused"
        if forced and not str(brain_plan.get("override") or "").strip():
            plan.ok = False
            plan.refusal = ("forced Producer plan: the planner found no mini-story for this case — "
                            "set short_plan.override to the reason this cut is still right, or pick another case")
            _record(plan, tile_map)
            log.error("  short: %s", plan.refusal)
            return
        shorts_editor.verify_same_case(plan, case_key, case)   # raises on any drift
        shorts_editor.verify_chronology(plan.as_dict())        # raises on any reorder
        cuts = shorts_editor.verify_continuity(plan, transcript.words, short_case, pcfg)  # raises on a false join
        if brain_plan:
            audio_checks = shorts_editor.producer_silence_checks(plan.segments, brain_plan, silences, offset)
            result["short_editor"]["silence_evidence"] = {
                "source_path": str(source.resolve()), "source_sha256": readiness.sha256_file(source),
                "offset_s": offset, "noise_db": -30.0, "min_silence_s": 0.30,
                "checks": audio_checks,
            }
            if any(not check["ok"] for check in audio_checks):
                plan.ok = False
                plan.refusal = "transcript gap is not verified audio silence; preserve or repair the source passage"
                _record(plan, tile_map)
                log.error("  short: %s", plan.refusal)
                return
        log.info("  continuity: %d interior join(s) audited, none skips substantive dialogue", len(cuts))
        log.info("  render: short (%s @%.0fs, %d beats, %.1fs, %s, %s)",
                 plan.anchor.get("kind"), plan.anchor.get("t", 0.0), len(plan.beats),
                 plan.duration_s, "payoff-first selection" if payoff_first else f"score {plan.total}/100",
                 "declared teaser" if plan.nonlinear else "chronological")

        # 5. Subject anchors (measured faces) -> the composition, then the ONE
        #    overlay layout; a collision refuses the render before ffmpeg runs.
        anchors = self._subject_anchors(source, offset, plan, tiles, review_dir, tile_map)
        focus, punch = (layout.presentation_punch_plan(plan.as_dict(), sh_cfg) if payoff_first
                        else (plan.focus_plan, plan.punch_plan))
        comp = layout.compose(focus, punch, tiles, tile_map, anchors, sh_cfg, tracks=anchors.get("tracks"),
                              segments=[(s.start_s, s.end_s) for s in plan.segments])
        result["short_editor"]["presentation"] = {"segment_focus": focus, "segment_punch": punch}
        # The "FULL VIDEO" call to action (src/boydclips/cta.py) is planned
        # here so its box is part of the ONE overlay layout: a collision with
        # the caption rail or the watermark refuses the render like any other.
        cta_place = self._plan_cta(source, offset, plan, comp, cap_cfg, sh_cfg, w_px, review_dir)
        overlay = layout.overlay_layout(cap_cfg, sh_cfg, self._watermark_size(sh_cfg, w_px),
                                        extra=[cta_place.box] if cta_place else None)
        checks = layout.composition_checks(comp, overlay)
        result["short_editor"]["composition"] = {k: v for k, v in comp.items() if not k.startswith("_")}
        result["short_editor"]["overlay"] = overlay
        result["short_editor"]["cta"] = cta_place.as_dict() if cta_place else {"enabled": False}
        result["short_editor"]["composition_checks"] = checks
        log.info("  layout: divider y=%d; top subject x=%.0f (%s); bottom subject x=%.0f (%s); punch %.2f on %s",
                 comp["divider_y"], comp["base"]["top"]["subject_x"], comp["anchors"]["top"]["source"],
                 comp["base"]["bottom"]["subject_x"], comp["anchors"]["bottom"]["source"], comp["punch_zoom"],
                 [s["punch"] for s in comp["segments"] if s["punch"]])
        log.info("  overlays: caption centre %s, boxes %s -> overlay_collision %s",
                 overlay["caption_center"], [(b["name"], b["x"], b["y"], b["w"], b["h"]) for b in overlay["boxes"]],
                 overlay["overlay_collision"])
        bad_layout = [c for c in checks if not c["ok"]]
        if not overlay["ok"] or bad_layout:
            result["short_editor"]["ok"] = False
            result["short_editor"]["refusal"] = "layout QC failed: " + "; ".join(
                [f"overlay {overlay['collisions']}"] if not overlay["ok"] else [] + [c["check"] for c in bad_layout])
            log.error("  short: %s", result["short_editor"]["refusal"])
            return

        # 6. Captions on the rail, from the EXACT words that survive the edit:
        #    transcript words mapped through the same segment list the
        #    renderer cuts (one timeline map), phrased as indices by
        #    captions.plan_phrases (deterministic, or a registered provider
        #    whose proposal is validated and otherwise ignored).
        ass_path = None
        stream = plan.word_stream                     # kept words + output times + verified speakers
        mapped = render.map_words_to_timeline(transcript.words, plan.segments, absorb_gap_s=0.0)
        if len([w for w in mapped if render.strip_caption_artifact(w.w)]) != len(stream):
            log.warning("  captions: word stream (%d) differs from the transcript mapped through the segments (%d)",
                        len(stream), len(mapped))
        # caption_hard_breaks locates cuts as POSITIONS in the edited stream,
        # which is what the caption planner maps (by position, so a teaser
        # that comes first cannot misplace the body's cuts - 2026-09-28).
        hard = set(shorts_editor.caption_hard_breaks(plan, stream))
        cres = captions.plan_captions(stream, cap_cfg, sorted(hard),
                                     None if payoff_first else self._caption_provider(cap_cfg))
        cards, planner_used = cres["cards"], cres["planner_used"]
        cap_qc = captions.kinetic_qc(cards, cres["display"], cap_cfg, cres["hard_breaks"], cres["audit"])
        plan.captions = cards
        plan.caption_planner = planner_used
        plan.caption_hard_breaks = list(cres["hard_breaks"])
        plan.caption_audit = cres["audit"]
        plan.caption_density = cres["density"]
        result["short_editor"]["captions"] = {"planner": planner_used, "phrases": len(cards),
                                              "mode": cap_cfg["mode"], "active_color": cap_cfg["active_color"],
                                              "primary_color": cap_cfg["primary_color"],
                                              "words": len(stream), "displayed": len(cres["display"]),
                                              "omitted": [{"i": a["i"], "w": a["w"], "reason": a["reason"]} for a in cres["omitted"]],
                                              "reveals": sum(len(c["events"]) for c in cards),
                                              "density": cres["density"],
                                              "qc": cap_qc, "width_source": captions.width_source(cap_cfg)}
        bad_caps = [g["gate"] for g in cap_qc if not g["ok"]]
        log.info("  captions: %d kept words, %d displayed (%d disfluencies omitted), %d one-line phrases (%s), "
                 "%d reveals, %.2f changes/s, rail %s, QC %s",
                 len(stream), len(cres["display"]), len(cres["omitted"]), len(cards), planner_used,
                 sum(len(c["events"]) for c in cards), cres["density"]["per_second"],
                 overlay["caption_center"], "PASS" if not bad_caps else "FAIL " + ",".join(bad_caps))
        if bad_caps:
            result["short_editor"]["ok"] = False
            result["short_editor"]["refusal"] = "caption QC failed: " + ", ".join(bad_caps)
            _record(plan, tile_map)
            log.error("  short: %s", result["short_editor"]["refusal"])
            return
        if cap_cfg.get("enabled", True):
            ass_path = review_dir / "captions.ass"
            # TRUE VISUAL CENTRING: predicted origins, then measured on a
            # black canvas with the real libass + fonts and corrected
            centering = render.calibrate_caption_positions(cards, cap_cfg, plan.duration_s, ass_path)
            result["short_editor"]["captions"]["visual_center"] = {
                k: centering[k] for k in ("predicted_max_error_px", "measured_before", "measured_after",
                                           "max_error_px", "mean_error_px", "rounds", "measured_phrases")}
            result["short_editor"]["captions"]["caption_visual_center_error_px"] = centering["max_error_px"]
            result["short_editor"]["captions"]["visual_center"]["vertical"] = centering["vertical_error_px"]
            result["short_editor"]["captions"]["visual_center"]["rail_y_offset"] = centering["rail_y_offset"]
            result["short_editor"]["captions"]["per_phrase_center"] = [
                {"text": m["text"], "center": m["center"], "error_px": m["error_px"]} for m in centering["per_card"]]
            log.info("  captions: visual centre error max %.1f px, mean %.2f px over %d phrases "
                     "(predicted max %.1f, before calibration max %.1f, %d correction round(s))",
                     centering["max_error_px"], centering["mean_error_px"], centering["measured_phrases"],
                     centering["predicted_max_error_px"], centering["measured_before"]["max_error_px"], centering["rounds"])
        _record(plan, tile_map)

        # 7. Render on the fixed stack — each camera graded on its own before
        #    assembly (output.short.color.<role>), the floor grade after.
        windows = [(seg.top.spec, seg.bottom.spec) for seg in comp["_segments"]]
        color_cfg = dict(sh_cfg.get("color") or {})
        role_top = "defendant" if tile_map.get("defendant") == "top" else "boyd"
        role_bottom = "boyd" if role_top == "defendant" else "defendant"
        tile_filters = (render.camera_grade_filter(color_cfg, role_top),
                        render.camera_grade_filter(color_cfg, role_bottom))
        result["short_editor"]["camera_grades"] = {
            "top": {"role": role_top, "filter": tile_filters[0] or "(none)"},
            "bottom": {"role": role_bottom, "filter": tile_filters[1] or "(none)"},
            "final": render.short_grade_filter(sh_cfg) or "(none)",
        }
        log.info("  grade: top=%s %s | bottom=%s %s | after assembly %s", role_top, tile_filters[0] or "(none)",
                 role_bottom, tile_filters[1] or "(none)", render.short_grade_filter(sh_cfg) or "(none)")
        # Visual polish (2026-09-06): a better tile scaler and a restrained
        # post-scale clarity pass per camera (output.short.clarity), applied
        # after each tile's scale and before the stack; captions burn in
        # after the stack so the text never passes through it.
        clarity_cfg = dict(sh_cfg.get("clarity") or {})
        tile_post = (render.camera_clarity_filter(clarity_cfg, role_top),
                     render.camera_clarity_filter(clarity_cfg, role_bottom))
        result["short_editor"]["clarity"] = {
            "scale_flags": clarity_cfg.get("scale_flags") or "(swscale default: bicubic)",
            "top": {"role": role_top, "filter": tile_post[0] or "(none)"},
            "bottom": {"role": role_bottom, "filter": tile_post[1] or "(none)"},
            "captions_after_clarity": True,
        }
        encode_policy = dict(sh_cfg.get("encode") or {"mode": "crf", "crf": sh_cfg.get("crf", 20)})
        result["short_editor"]["encode"] = {"codec": "libx264", "preset": str(encode_policy.get("preset", sh_cfg.get("preset", "medium"))),
                                            "policy": encode_policy, "pix_fmt": "yuv420p",
                                            "fps": sh_cfg.get("fps", 30), "resolution": sh_cfg.get("resolution", [1080, 1920])}
        log.info("  clarity: scale flags %s | top=%s %s | bottom=%s %s | encode libx264 %s crf %s",
                 clarity_cfg.get("scale_flags") or "bicubic", role_top, tile_post[0] or "(none)",
                 role_bottom, tile_post[1] or "(none)", sh_cfg.get("preset", "medium"), sh_cfg.get("crf", 20))
        # The CTA's frames and sound, built for THIS plan (cta/ beside the
        # render), then composited in the same ffmpeg pass.
        cta_rec = None
        if cta_place:
            cta_rec = cta.build_assets(cta_place, sh_cfg.get("cta"), review_dir / "cta", int(sh_cfg.get("fps", 30)),
                                       source=source, offset_s=offset, segments=plan.segments)
            result["short_editor"]["cta"]["assets"] = {k: v for k, v in cta_rec.items() if k in ("frames", "sound")}
            log.info("  cta: %s side, %.2f-%.2fs (%s), sfx gain %s dB",
                     cta_place.side, cta_place.start_s, cta_place.end_s,
                     "fades out" if cta_place.fade else "holds to the last frame",
                     (cta_rec.get("sound") or {}).get("gain_db", "off"))
        narration_directive = None if payoff_first else case.get("approved_narrated_intro")
        wrapper_enabled = payoff_first and bool((sh_cfg.get("wrapper") or {}).get("enabled"))
        sh_path = review_dir / "short.mp4"
        body_path = review_dir / "short_body.mp4" if narration_directive or wrapper_enabled else sh_path
        sh_duration = render.render_short(
            source, offset, plan.segments, sh_cfg, None if wrapper_enabled else ass_path, body_path,
            crop=crop, bg_crop=bg_crop, tile_crops=windows[0] if windows else None, duo_punch=windows,
            duo_punch_filters=tile_filters, duo_punch_post=tile_post, cta=cta_rec,
        )
        concat_body_path = body_path
        if narration_directive:
            concat_body_path = review_dir / "short_body_48k.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(body_path), "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                            str(concat_body_path)], check=True)
            sh_duration = render.probe_duration(concat_body_path)

        # 8. Loudness (tools/master_audio.py: -14 LUFS / -1.5 dBTP, video copied).
        loud = None if narration_directive else self._master_short_audio(body_path, sh_cfg)
        if loud and loud.get("duration_s"):
            sh_duration = float(loud["duration_s"])

        # 9. Render QC + visual QC — the file must match the plan, and the
        #    composition must be what the layout said (divider measured on
        #    the frames, normal and punched).
        qc = self._short_render_qc(concat_body_path, sh_duration, plan, sh_cfg,
                                   loudness=not narration_directive)      # the narrated body is not the final mix
        visual_plan = dict(plan.as_dict(), segment_focus=focus, segment_punch=punch)
        vqc = render.visual_qc(concat_body_path, visual_plan, comp, overlay, checks, review_dir,
                               extra_frames=cta.review_frame_times(cta_place) if cta_place else None)
        result["short_editor"]["render_qc"] = qc
        result["short_editor"]["loudness"] = loud
        result["short_editor"]["visual_qc"] = {"contact_sheet": vqc.get("contact_sheet"), "ok": vqc.get("ok"),
                                               "checks": vqc.get("checks"), "frames": vqc.get("frames")}
        failed = [g["gate"] for g in qc if not g["ok"]] + [c["check"] for c in vqc.get("checks", []) if not c["ok"]]
        if failed:
            log.error("  short: QC failed — %s", "; ".join(failed))
            result["short_editor"]["ok"] = False
            result["short_editor"]["refusal"] = "render/visual QC failed: " + "; ".join(failed)
            return

        if narration_directive:
            intro_path, intro_record = self._render_approved_narrated_intro(
                source, offset, narration_directive, review_dir, sh_cfg
            )
            concat_file = review_dir / "narrated_short_concat.txt"
            hook_paths = [Path(row["normalized_path"]) for row in intro_record.get("source_hooks", [])]
            concat_parts = [*hook_paths, intro_path, concat_body_path]
            concat_file.write_text("\n".join(f"file '{part.as_posix()}'" for part in concat_parts) + "\n",
                                   encoding="utf-8")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                            "-c", "copy", "-movflags", "+faststart", str(sh_path)], check=True)
            transition_record = None
            hook_duration = sum(float(row["duration_s"]) for row in intro_record.get("source_hooks", []))
            body_output_start = hook_duration + float(intro_record["duration_s"])
            if intro_record.get("transition_sfx"):
                transition = intro_record["transition_sfx"]
                mixed_path = review_dir / "narrated_short_with_handoff_sfx.mp4"
                transition_record = narrated_short_intro.mix_transition_sfx(
                    sh_path,
                    mixed_path,
                    Path(transition["path"]),
                    body_output_start,
                    float(transition["gain_db"]),
                )
                mixed_path.replace(sh_path)
            sh_duration = render.probe_duration(sh_path)
            if sh_duration > float(sh_cfg.get("max_duration_s", SHORTS_MAX_S)):
                raise ValueError(f"narrated Short is {sh_duration:.3f}s, exceeds configured maximum")
            loud = self._master_short_audio(sh_path, sh_cfg)
            if loud and loud.get("duration_s"):
                sh_duration = float(loud["duration_s"])
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(sh_path), "-f", "null", "NUL"], check=True)
            result["short_editor"]["approved_narrated_intro"] = {
                **intro_record, "body_path": str(concat_body_path), "final_duration_s": sh_duration,
                "transition_sfx_mix": transition_record,
                "final_sha256": readiness.sha256_file(sh_path),
                "output_timeline": {"source_hooks_start_s": 0.0, "narration_start_s": hook_duration,
                                    "body_output_start_s": body_output_start,
                                    "final_end_s": sh_duration},
                "source_timeline": {"source_path": str(source.resolve()), "offset_s": offset,
                                    "body_segments": [[s.start_s, s.end_s] for s in plan.segments]},
            }

        if wrapper_enabled:
            from . import short_wrapper
            wrapper_record = short_wrapper.render_wrapper(body_path, sh_path, plan.as_dict(), comp, sh_cfg,
                                                           captions_path=ass_path)
            sh_duration = wrapper_record["duration_s"]
            result["short_editor"]["wrapper"] = wrapper_record

        sh_clip_id = self.store.save_clip(
            case_key, "short", sh_path, sh_duration, pkg["short_title"], "", SPEC_VERSION
        )
        result["short"] = {
            "clip_id": sh_clip_id,
            "file_path": str(sh_path),
            "title": pkg["short_title"],
            "description": "",  # filled after the long-form URL exists
            "duration_s": sh_duration,
            "source_case_key": case_key,
            "edit_plan": plan.as_dict(),
            "vertical_thumbnail_required": True,
            "vertical_thumbnail": None,
        }
        result["short"]["vertical_thumbnail"] = self._produce_short_vertical_thumbnail(
            sh_path, case.get("approved_vertical_thumbnail"), review_dir
        )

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

    def _plan_cta(self, source: Path, offset: float, plan: Any, comp: dict[str, Any], cap_cfg: dict[str, Any],
                  sh_cfg: dict[str, Any], w_px: int, review_dir: Path) -> Any:
        """Where and when the "FULL VIDEO" call to action goes (cta.plan_cta):
        lower-left or lower-right of the bottom slot, whichever the measured
        face, the caption rail, the watermark, YouTube's UI and the sampled
        picture leave clearest; end-anchored by default. None when disabled."""
        from . import layout
        cta_cfg = sh_cfg.get("cta")
        if not cta.enabled(cta_cfg):
            return None
        wm = self._watermark_size(sh_cfg, w_px)
        wm_box = layout.watermark_box(sh_cfg, *wm) if wm else None
        cap_box = layout.caption_box(cap_cfg, sh_cfg)
        fps = int(sh_cfg.get("fps", 30))
        # a dry plan for the timing, then the picture under that window
        dry = cta.plan_cta(cta_cfg, plan.duration_s, comp, cap_box, wm_box, None, fps)
        times = [dry.start_s, (dry.start_s + dry.end_s) / 2.0, max(dry.start_s, dry.end_s - 0.1)]
        frames = []
        try:
            frames = cta.sample_canvas_frames(source, offset, plan.segments, comp, times, review_dir)
        except Exception as exc:
            log.info("  cta: frame sampling unavailable (%s) — geometry only", exc)
        place = cta.plan_cta(cta_cfg, plan.duration_s, comp, cap_box, wm_box, frames, fps)
        log.info("  cta: %s (scores left %.1f / right %.1f%s); text box %s; %.2f-%.2fs",
                 place.side, place.scores["left"]["score"], place.scores["right"]["score"],
                 "; " + "; ".join(place.notes) if place.notes else "",
                 (round(place.text_box.x), round(place.text_box.y), round(place.text_box.w), round(place.text_box.h)),
                 place.start_s, place.end_s)
        return place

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

    def _caption_provider(self, cap_cfg: dict[str, Any]):
        """The phrase planner provider named in captions.rail.planner, if one
        is registered; deterministic otherwise. Providers propose indices,
        never text (captions.plan_phrases validates them)."""
        from . import captions
        name = str(cap_cfg.get("planner", "deterministic")).lower()
        if name in ("", "deterministic", "none"):
            return None
        provider = captions.PROVIDERS.get(name)
        if provider is None:
            log.warning("  captions: planner provider %r is not registered — deterministic", name)
        return provider

    def _judge_tile_map(self, source: Path, offset: float, case: dict[str, Any],
                        tiles: tuple[str, str], sh_cfg: dict[str, Any],
                        review_dir: Path) -> dict[str, Any]:
        """Which stacked tile is Judge Boyd's. The left source tile is stacked
        on TOP (see render_short duo_fill). `output.short.judge_tile`:
        auto -> recognise her with tools/identity.py on a frame from the
        case's own span; left/right -> forced. Falls back to
        judge_tile_default, and says so — a guessed map is recorded as
        unverified rather than presented as a measurement."""
        pref = str(sh_cfg.get("judge_tile", "auto")).lower()

        def mapping(boyd_tile: str, source_note: str) -> dict[str, Any]:
            return {"boyd": boyd_tile, "defendant": "bottom" if boyd_tile == "top" else "top",
                    "source": source_note}

        if pref in ("left", "right"):
            return mapping("top" if pref == "left" else "bottom", f"config judge_tile={pref}")
        try:
            import sys as _sys
            tools = Path(__file__).resolve().parents[2] / "tools"
            if str(tools) not in _sys.path:
                _sys.path.insert(0, str(tools))
            import cv2  # noqa: WPS433
            import identity  # noqa: WPS433
            at = (case.get("editorial") or {}).get("money_moment_s")
            if not isinstance(at, (int, float)):
                at = (float(case["start_s"]) + float(case["end_s"])) / 2.0
            frame = render.extract_thumbnail(source, max(0.0, float(at) - offset), review_dir / "tile_probe.jpg")
            bgr = cv2.imread(str(frame))
            row, score = identity.find_judge(bgr)
            if row is not None and score >= identity.COSINE_SAME:
                cx = float(row[0]) + float(row[2]) / 2.0
                lw, _lh, lx, _ly = (int(v) for v in tiles[0].split("=")[1].split(":"))
                return mapping("top" if cx < lx + lw else "bottom", f"identity (cosine {score:.2f})")
            log.info("  framing: Boyd not recognised in the probe frame (best cosine %.2f)", score)
        except Exception as exc:
            log.info("  framing: identity check unavailable (%s)", exc)
        # No silent "right" default (2026-09-28): an unrecognised judge is an
        # unverified map, and the caller refuses the Short.
        return {"boyd": None, "defendant": None, "source": "unverified: Boyd not recognised"}

    def _master_short_audio(self, sh_path: Path, sh_cfg: dict[str, Any]) -> dict[str, Any] | None:
        """Loudness-normalise the rendered short in place with the manual
        chain's masterer (tools/master_audio.py, -14 LUFS / -1.5 dBTP,
        video stream copied). The un-mastered render is kept beside it as
        short_raw.mp4. A failure is recorded here and the file is then
        refused by the loudness gate in _short_render_qc."""
        if not sh_cfg.get("master_audio", True):
            return None
        try:
            import sys as _sys
            tools = Path(__file__).resolve().parents[2] / "tools"
            if str(tools) not in _sys.path:
                _sys.path.insert(0, str(tools))
            import master_audio  # noqa: WPS433
            dst = sh_path.with_name("short_mastered.mp4")
            before, after, _meas = master_audio.master(str(sh_path), str(dst))
            raw = sh_path.with_name("short_raw.mp4")
            if raw.exists():
                raw.unlink()
            sh_path.replace(raw)
            dst.replace(sh_path)
            log.info("  audio: mastered %.1f -> %.1f LUFS, true peak %.1f dBTP",
                     before[0], after[0], after[2])
            return {"before_lufs": before[0], "after_lufs": after[0], "true_peak_dbtp": after[2],
                    "duration_s": render.probe_duration(sh_path)}
        except Exception as exc:
            log.warning("  audio: loudness mastering failed (%s) - the loudness gate will refuse the file", exc)
            return {"error": str(exc)}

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

    # -------------------------------------------------------- short: legacy

    def _short_legacy(self, source: Path, offset: float, case: dict[str, Any], case_key: str,
                      pkg: dict[str, Any], review_dir: Path, sh_cfg: dict[str, Any],
                      crop: str | None, bg_crop: str | None, transcript: Any,
                      result: dict[str, Any]) -> None:
        """The pre-SHORTS_EDITOR_V2 short: the model's beats through
        plan_short_segments, static duo_fill, grouped captions. Kept verbatim
        for rollback via `output.short.editor: legacy`."""
        segments = render.plan_short_segments(case, sh_cfg)
        if not case.get("shortable") or segments is None:
            # Don't print shortable_reasoning when the model said the case IS
            # shortable — that text argues the opposite of what happened and
            # hides which check actually failed.
            why = (
                case.get("shortable_reasoning") or "model marked it unshortable"
                if not case.get("shortable")
                else "beat plan rejected by plan_short_segments (order, "
                     "case bounds, or duration budget)"
            )
            log.info("  render: no short — %s", why)
            return

        log.info("  render: short (%d beats, %.1fs)", len(segments),
                 sum(s.duration for s in segments))

        # THE THOMPSON LOOK (short_v3): full-bleed duo, no black anywhere.
        #
        # Each tile is cropped to the exact aspect of the half-canvas it fills
        # (1080x960 = 1.125:1) and centred on its subject, rather than being
        # letterboxed into the slot. render_short has had a `duo_fill` mode and
        # a `tile_crops` argument since that build; the daily path never
        # selected it, so every automated short came out as split_stack — the
        # tiles floating on a blurred backdrop with black above and below,
        # which is the thing Nathan asked to get rid of.
        #
        # Falls back to the old behaviour when the two tiles cannot be measured
        # (a Zoom grid, a screen-share): a duo_fill built from a bad rectangle
        # is worse than a letterbox.
        sh_cfg = dict(sh_cfg)
        tile_windows = None
        tiles = render.detect_tile_crops(source)
        if tiles:
            w_px, h_px = sh_cfg.get("resolution", [1080, 1920])
            slot_aspect = w_px / (h_px / 2)
            focus = sh_cfg.get("tile_focus", [0.5, 0.5])
            zoom = float(sh_cfg.get("tile_zoom", 1.0))
            tile_windows = (
                render.plan_fill_window(tiles[0], slot_aspect, tuple(focus), zoom),
                render.plan_fill_window(tiles[1], slot_aspect, tuple(focus), zoom),
            )
            sh_cfg["vertical_mode"] = "duo_fill"
            log.info("  framing: duo_fill — %s | %s (slot aspect %.3f)",
                     tile_windows[0], tile_windows[1], slot_aspect)
        else:
            log.info("  framing: tiles not measurable — falling back from duo_fill")

        # choose_vertical_layout honours an explicit vertical_mode, so the
        # margin always matches the layout render_short will actually build.
        mode, caption_margin = render.choose_vertical_layout(source, crop, sh_cfg)
        log.info("  framing: vertical mode=%s, caption margin=%dpx", mode, caption_margin)

        ass_path = None
        cap_cfg = dict(sh_cfg.get("captions", {}))
        cap_cfg["margin_v"] = caption_margin
        if cap_cfg.get("enabled", True):
            words: list[Any] = []
            elapsed = 0.0
            for seg in segments:
                for w in transcript.slice(seg.start_s, seg.end_s):
                    shifted = type(w)(t=elapsed + (w.t - seg.start_s), w=w.w)
                    words.append(shifted)
                elapsed += seg.duration
            # Speaker-anchored captions: the text sits beside whoever is
            # talking, which is the last piece of the approved Thompson short.
            # v3 hand-wrote the turns for four beats; diarize.py derives them.
            turns = None
            if cap_cfg.get("slot_margins"):
                try:
                    raw = diarize.diarize(source)
                    if raw:
                        # diarize works in the downloaded file's timeline;
                        # segments and map_words_to_timeline are in SOURCE
                        # time, so shift before mapping or every turn lands
                        # `offset` seconds early.
                        mapped = render.map_words_to_timeline(
                            [Word(t=t + offset, w=who) for t, who in raw], segments
                        )
                        if mapped:
                            turns = [(0.0, mapped[0].w)] + [
                                (m.t, m.w) for m in mapped[1:]
                            ]
                            log.info("  captions: %d speaker turns anchored", len(turns))
                except Exception as exc:
                    # A caption in the wrong slot is cosmetic; losing the short
                    # is not. Fall back to a single margin - but RECORD it
                    # (2026-09-28: failures were skipped with a log line).
                    result.setdefault("short_editor", {})["diarization"] = {
                        "ok": False, "error": f"{type(exc).__name__}: {exc}"}
                    log.warning("  captions: diarisation unavailable (%s)", exc)

            ass_path = render.build_ass(
                words, 0.0, elapsed, cap_cfg,
                self.cfg.get("packaging.short.end_card"),
                review_dir / "captions.ass",
                turns=turns,
            )

        sh_path = review_dir / "short.mp4"
        sh_duration = render.render_short(
            source, offset, segments, sh_cfg, ass_path, sh_path,
            crop=crop, bg_crop=bg_crop, tile_crops=tile_windows,
        )
        sh_clip_id = self.store.save_clip(
            case_key, "short", sh_path, sh_duration, pkg["short_title"], "", SPEC_VERSION
        )
        result["short"] = {
            "clip_id": sh_clip_id,
            "file_path": str(sh_path),
            "title": pkg["short_title"],
            "description": "",  # filled after the long-form URL exists
            "duration_s": sh_duration,
            "vertical_thumbnail_required": True,
            "vertical_thumbnail": None,
        }
        result["short"]["vertical_thumbnail"] = self._produce_short_vertical_thumbnail(
            sh_path, case.get("approved_vertical_thumbnail"), review_dir
        )

    def _render_approved_narrated_intro(self, source: Path, offset: float, directive: Any,
                                        review_dir: Path, sh_cfg: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
        """Render an already approved local intro spec; never acquire media."""
        directive = dict(directive or {})
        required = {"voice_path", "text", "shots", "caption_cues"}
        missing = sorted(required - set(directive))
        if missing:
            raise ValueError(f"approved narrated intro missing {missing}")
        source_hooks: list[narrated_short_intro.SourceHookSpec] = []
        for row in directive.get("source_hooks") or []:
            row = dict(row)
            hook_path = Path(row.pop("path"))
            if not hook_path.is_absolute():
                hook_path = self.cfg.root / hook_path
            source_hooks.append(narrated_short_intro.SourceHookSpec(path=hook_path, **row))
        narrated_short_intro.validate_source_hooks(tuple(source_hooks))
        voice = Path(directive["voice_path"])
        if not voice.is_absolute():
            voice = self.cfg.root / voice
        freeze_circle = None
        if directive.get("freeze_circle"):
            freeze_row = dict(directive["freeze_circle"])
            ding_path = Path(freeze_row.pop("ding_path"))
            if not ding_path.is_absolute():
                ding_path = self.cfg.root / ding_path
            freeze_circle = narrated_short_intro.FreezeCircleCue(
                ding_path=ding_path,
                circle_box=tuple(freeze_row.pop("circle_box")),
                **freeze_row,
            )
        transition_sfx = None
        if directive.get("transition_sfx_path"):
            transition_sfx = Path(directive["transition_sfx_path"])
            if not transition_sfx.is_absolute():
                transition_sfx = self.cfg.root / transition_sfx
        spec = narrated_short_intro.NarratedIntroSpec(
            voice_path=voice, text=str(directive["text"]),
            shots=tuple(narrated_short_intro.Shot(**row) for row in directive["shots"]),
            caption_cues=tuple(tuple(row) for row in directive["caption_cues"]),
            narrator_label=str(directive.get("narrator_label") or ""),
            freeze_circle=freeze_circle,
            transition_sfx_path=transition_sfx,
            transition_sfx_gain_db=float(directive.get("transition_sfx_gain_db", -24.0)),
        )
        target = review_dir / "approved_narrated_intro.mp4"
        evidence = review_dir / "approved_narrated_intro.json"
        record = narrated_short_intro.render_moving_broll(source, offset, spec, target, sh_cfg, evidence)
        record["voice_sha256"] = readiness.sha256_file(voice)
        record["source_hooks"] = []
        for index, hook in enumerate(source_hooks):
            normalized = review_dir / f"approved_source_hook_{index + 1}_48k.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(hook.path), "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                            str(normalized)], check=True)
            record["source_hooks"].append({
                "path": str(hook.path.resolve()), "normalized_path": str(normalized.resolve()),
                "sha256": hook.sha256, "source_start_s": hook.source_start_s,
                "source_end_s": hook.source_end_s, "text": hook.text, "speaker": hook.speaker,
                "duration_s": render.probe_duration(normalized),
            })
        evidence.write_text(json.dumps(record, indent=2), encoding="utf-8")
        return target, record

    def _produce_short_vertical_thumbnail(self, short_path: Path, directive: Any,
                                          review_dir: Path) -> dict[str, Any] | None:
        """Consume an explicit configured-brain-approved local recipe; never spend credits.

        This stacks two frames locally (short_thumbnail.build) - a compositor,
        so it only runs with packaging.thumbnail.local_compositor on. By default
        the cover is the generated one bound in _default_short_cover."""
        if not (self.cfg.get("packaging.thumbnail", {}) or {}).get("local_compositor"):
            return None
        if (review_dir/'packaging-subjects.json').is_file():
            return None  # The locked source-portrait cover is made after the Short.
        if not directive:
            return None
        directive = validate_vertical_directive(
            directive, str(self.cfg.require("packaging.thumbnail.direct.model"))
        )
        frames = review_dir / "short_thumbnail_frames"
        frames.mkdir(parents=True, exist_ok=True)
        top_t, bottom_t = float(directive["top_output_s"]), float(directive["bottom_output_s"])
        top = render.extract_thumbnail(short_path, top_t, frames / "top.jpg")
        bottom = render.extract_thumbnail(short_path, bottom_t, frames / "bottom.jpg")
        record = short_thumbnail.build(top, bottom, str(directive["hook_text"]),
                                       review_dir / "short_thumbnail_vertical.jpg", short_path=short_path,
                                       top_crop=tuple(directive["top_crop"]), bottom_crop=tuple(directive["bottom_crop"]),
                                       direction_model=str(directive["direction_model"]))
        record["source_timecodes"] = {"top_output_s": top_t, "bottom_output_s": bottom_t}
        Path(record["file_path"]).with_suffix(".json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        return record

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

    def _default_short_cover(self, review_dir: Path, pkg: dict, result: dict) -> None:
        """Bind the Short cover to the generation package; generate nothing.

        The cover step (defendant top, Boyd bottom, no arrow) was planned with
        the A/B/C steps from the same real frame; here it is bound to the
        rendered Short's hash and waits for `boyd thumbs ... --approve`."""
        from .locked_packaging import validate
        validate(pkg)
        short = result['short']
        short['vertical_thumbnail_required'] = True
        if (self.cfg.get("packaging.thumbnail", {}) or {}).get("local_compositor"):
            # Rejected 2026-09-24 ("you ruined those short thumbnails"); comparison only.
            from .packaging_art import COVER_LAYOUT
            short['vertical_thumbnail_layout'] = COVER_LAYOUT
            short['vertical_thumbnail'] = short_thumbnail.build_default(
                review_dir, pkg['short_cover_text'], Path(short['file_path']))
            return
        from . import cover_gen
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

    def _produce_thumbnail(self, source: Path, offset: float, case: dict[str, Any],
                           pkg: dict[str, Any], review_dir: Path) -> dict[str, str]:
        """Build a fresh image; never accept an old file after a failed rebuild."""
        from . import locked_packaging
        if pkg.get("packaging_mode") == locked_packaging.VERSION:
            tcfg = dict(self.cfg.get("packaging.thumbnail", {}) or {})
            if tcfg.get("local_compositor"):
                # Rejected 2026-09-24; only for side-by-side comparison. Publish
                # refuses its output.
                log.warning("  thumbnail: packaging.thumbnail.local_compositor is ON - "
                            "compositor output is not publishable")
                return thumbnail.build_locked_pairs(source, offset, case, pkg, review_dir, tcfg)
            # Default: generation from real frames (the Moore recipe), behind
            # the spend gate. This writes prompts, frames and hashes and STOPS
            # at "generation pending"; `boyd thumbs ... --approve` generates.
            from . import cover_gen
            prepared = cover_gen.prepare(source, offset, case, pkg, review_dir, tcfg)
            return cover_gen.pending_block(prepared, pkg)
        hook_at = max(0.0, case["hook_start_s"] - offset)
        white, yellow = split_thumbnail_quote(pkg)
        target = review_dir / "thumbnail_quote.jpg"
        tcfg = dict(self.cfg.get("packaging.thumbnail", {}) or {})
        # 2026-09-19: this ran only under `direct_gen`, so the configured
        # `legacy` compositor — which renders pkg["thumbnail_quote"] onto the
        # finished image — spent the render with no review of its words at all.
        # The review is now a precondition of BOTH builders: it is one cached
        # call, it happens before any image exists, and a refusal here stops
        # the case instead of shipping a bland factual label.
        if pkg.get("producer_brain"):
            from . import thumbnail_copy
            worker = self.analyzer
            reserved = int(getattr(worker, "reserved_calls", 0))
            worker.reserved_calls = reserved + int(getattr(self, "_thumbnail_model_calls_used", 0))
            # The copy review judges titles and thumbnail wording against the
            # packaging rules; it runs through the same analyzer, so the loader
            # supplies the current context to that one call and nothing else.
            previous_loader = getattr(worker, "stage_context_loader", None)
            worker.stage_context_loader = stage_context.load_context
            try:
                thumbnail_copy.ensure_review(worker, pkg, review_dir / "thumbnail_copy_review.json")
            finally:
                worker.reserved_calls = reserved
                worker.stage_context_loader = previous_loader
        experiment = pkg.get("thumbnail_experiment") or {}
        if experiment.get("type") == "thumbnail_text_only":
            # An operator-supplied, source-reviewed common base is required.
            # This branch cannot silently create a base or switch image providers.
            from .thumbnail_text_test import build_text_only_experiment, validate_experiment, Typography
            if not pkg.get("producer_brain"):
                raise RuntimeError("text-only experiment requires source-grounded packaging")
            base = Path(str(experiment.get("base_path") or ""))
            if not base.is_file() or readiness.sha256_file(base) != experiment.get("base_sha256"):
                raise RuntimeError("text-only common base is missing or changed")
            pairs = pkg.get("packaging_pairs") or []
            title = str(experiment.get("fixed_title") or "")
            if not title or any(pair.get("title") != title for pair in pairs):
                raise RuntimeError("text-only experiment must keep every video title fixed")
            receipt = build_text_only_experiment(
                base=base, title=title,
                variants=[{"label": p["label"], "text": p["thumbnail_text"],
                           "emphasis": p["thumbnail_yellow"]} for p in pairs],
                evidence=json.dumps(thumbnail_copy.review_input(pkg), ensure_ascii=False),
                outdir=review_dir / "text_test",
                rectangle=experiment.get("text_rectangle"),
                typography=Typography(**(experiment.get("typography") or {})),
            )
            manifest = review_dir / "text_test" / "thumbnail-text-only.json"
            validation = validate_experiment(manifest)
            if not validation["ok"]:
                raise RuntimeError(f"text-only thumbnail validation failed: {validation['failures']}")
            paths = {v["label"]: v["png_path"] for v in receipt["variants"]}
            for path in paths.values():
                require_thumbnail(Path(path))
            return {"mode": "thumbnail_text_only", "complete": True,
                    "model": self.cfg.get("packaging.thumbnail.direct.model"),
                    "file_path": paths["A"], "candidates": paths,
                    "manifest": str(manifest), "status": "candidate", "review": "required",
                    "images_generated_total": 0, "model_calls_used": 0}
        cache_path = review_dir / "thumbnail_cache.json"
        cache_key = {
            "source_sha256": readiness.sha256_file(source), "offset_s": offset,
            "case_start_s": case["start_s"], "hook_start_s": case["hook_start_s"],
            "packaging_pairs": pkg.get("packaging_pairs"),
        } if tcfg.get("mode") == "direct_gen" else None
        if tcfg.get("mode") == "direct_gen" and cache_path.is_file():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("key") == cache_key:
                candidate = cached.get("output") or {}
                paths = candidate.get("candidates") or {}
                hashes = cached.get("hashes") or {}
                if (candidate.get("complete") is True and set(paths) == set(hashes) == {"A", "B", "C"}
                        and all(readiness.sha256_file(Path(paths[k])) == hashes[k] for k in paths)):
                    for path in paths.values():
                        require_thumbnail(Path(path))
                    if pkg.get("producer_brain"):
                        thumbnail_copy.require_rendered_copy(pkg, candidate)
                    log.info("  thumbnail: reusing three unchanged hash-verified candidates")
                    return candidate
        dcfg = dict(tcfg.get("direct") or {})
        dcfg["budget"] = min(
            int(dcfg.get("budget", 9)),
            int(getattr(
                self,
                "_thumbnail_images_remaining",
                self.cfg.get("output.max_thumbnail_images_per_run", 9),
            )),
        )
        model_limit = int(self.cfg.get("analysis.max_model_calls_per_run", 20))
        analysis_worker = getattr(self, "_analyzer", None)
        analysis_calls = int(getattr(analysis_worker, "calls_used", 0)) if analysis_worker else 0
        dcfg["model_call_budget"] = max(
            0,
            model_limit
            - analysis_calls
            - int(getattr(self, "_thumbnail_model_calls_used", 0)),
        )
        tcfg["direct"] = dcfg

        def legacy() -> dict[str, str]:
            # Same filesystem permits atomic replacement and preserves the last
            # usable image when a builder crashes or writes an invalid result.
            with tempfile.TemporaryDirectory(prefix="thumbnail-", dir=review_dir) as stage:
                staged = Path(stage) / target.name
                thumbnail.build(source, hook_at, white, yellow, staged, tcfg)
                require_thumbnail(staged)
                # Which construction shipped, and why: the builder records it
                # beside the image (Q3 cut-out vs the single-plate fallback) so
                # the manifest carries the answer instead of a log line.
                construction = staged.with_name(staged.name + ".construction.json")
                record = {}
                if construction.is_file():
                    try:
                        record = json.loads(construction.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        record = {}
                staged.replace(target)
                if record:
                    # The staging dir dies with the block; keep the same record
                    # beside the shipped image for the reviewer.
                    target.with_name(target.name + ".construction.json").write_text(
                        json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8",
                    )
            log.info("  thumbnail: validated candidate -> %s", target.name)
            return {"file_path": str(target), "status": "candidate", "review": "required",
                    **record}

        def direct() -> dict[str, Any] | None:
            # thumbnail.mode: direct_gen (2026-09-06) - three generated concepts,
            # the A control is the file_path; all three are candidates for the test
            res = thumbnail.build_direct(source, offset, case, pkg, review_dir, tcfg)
            if res:
                used = int(res.get("images_generated_total") or 0)
                self._thumbnail_model_calls_used = int(
                    getattr(self, "_thumbnail_model_calls_used", 0)
                ) + int(res.get("model_calls_used") or 0)
                self._thumbnail_images_remaining = max(
                    0,
                    int(getattr(self, "_thumbnail_images_remaining", dcfg["budget"])) - used,
                )
                if res.get("file_path"):
                    require_thumbnail(Path(res["file_path"]))
                log.info(
                    "  thumbnail: direct_gen %s candidates -> %s (%d image(s), %d Sol call(s) remain this run)",
                    "complete" if res.get("complete") else "incomplete",
                    ", ".join(Path(p).name for p in res.get("candidates", {}).values()) or "none",
                    self._thumbnail_images_remaining,
                    max(0, model_limit - analysis_calls - self._thumbnail_model_calls_used),
                )
            return res

        output = thumbnail.build_for_mode(tcfg, direct, legacy)
        if output.get("mode") == "direct_gen" and output.get("complete") is True and pkg.get("producer_brain"):
            thumbnail_copy.require_rendered_copy(pkg, output)
        if output.get("mode") == "direct_gen" and output.get("complete") is True:
            candidates = output.get("candidates") or {}
            if set(candidates) == {"A", "B", "C"}:
                cache_path.write_text(json.dumps({
                    "key": cache_key, "output": output,
                    "hashes": {k: readiness.sha256_file(Path(v)) for k, v in candidates.items()},
                }, ensure_ascii=False, indent=2), encoding="utf-8")
        if tcfg.get("mode") == "direct_gen" and output.get("mode") != "direct_gen":
            # A direct session failed before it could report usage. Consume the
            # remaining allowance conservatively so another case cannot start
            # an unbounded second image session in the same run.
            self._thumbnail_images_remaining = 0
            # The failed subprocess may have called Sol before losing its
            # structured result. Consume the remaining call allowance rather
            # than guess low and permit another case to exceed the ceiling.
            self._thumbnail_model_calls_used = max(
                int(getattr(self, "_thumbnail_model_calls_used", 0)),
                model_limit - analysis_calls,
            )
        return output

    def _bank_candidates(
        self,
        per_day: int,
        excluded: set[str],
    ) -> list[tuple[discover.Docket, dict[str, Any], str, int]]:
        rows: list[tuple[discover.Docket, dict[str, Any], str, int]] = []
        for raw_row in self.store.banked_cases(max(20, per_day * 5), self._prior_work()):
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
            if key in excluded or not Store.bankable(case):
                continue
            excluded.add(key)
            docket = _stored_docket(docket_row)
            case.setdefault("total_score", float(raw.get("total_score") or 0.0))
            case.setdefault("summary", "stored eligible case")
            rows.append((docket, case, "bank", len(rows)))
        return rows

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
                "thumbnail_model_calls": int(getattr(self, "_thumbnail_model_calls_used", 0)),
                "sol_calls_total": (
                    int(getattr(self._analyzer, "calls_used", 0)) if self._analyzer else 0
                ) + int(getattr(self, "_thumbnail_model_calls_used", 0)),
                "thumbnail_images_reported": (
                    int(self.cfg.get("output.max_thumbnail_images_per_run", 9))
                    - int(getattr(self, "_thumbnail_images_remaining", self.cfg.get("output.max_thumbnail_images_per_run", 9)))
                ),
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
        if not case.get("eligible", True):
            log.error("case %s is not eligible: %s — refusing to render",
                      case_key, case.get("ineligible_reason"))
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
        except (StoryReuseError, HearingBusyError) as exc:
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

        bundle_call_reserve = (
            int(bool(self.cfg.get("analysis.gates.recheck_selection", True)))
            + int(bool(self.cfg.get("analysis.producer_brain.enabled", True)))
            + int(self.cfg.get("packaging.thumbnail.mode") == "direct_gen")
        )
        if new:
            # Selection may use the rest of the Sol allowance, but it cannot
            # consume the minimum needed to turn a winner into a full bundle.
            self.analyzer.reserved_calls = bundle_call_reserve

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
        candidates.sort(key=lambda item: competitor.candidate_priority(item[1], item[3]))
        if self.cfg.get("output.bank_extras") and len(candidates) > per_day:
            log.info("banking %d globally ranked runner-up case(s)", len(candidates) - per_day)

        produced: list[dict[str, Any]] = []
        planned = 0
        attempted = 0
        failures: list[str] = []
        holds: list[str] = []
        budget_blocked: str | None = None
        for docket, case, source, _order in candidates:
            if len(produced) >= per_day:
                break
            if not dry_run and self._analyzer is not None:
                model_limit = int(self.cfg.get("analysis.max_model_calls_per_run", 20))
                used_total = int(getattr(self._analyzer, "calls_used", 0)) + int(
                    getattr(self, "_thumbnail_model_calls_used", 0)
                )
                minimum_needed = (
                    int(bool(self.cfg.get("analysis.gates.recheck_selection", True)))
                    + int(bool(self.cfg.get("analysis.producer_brain.enabled", True)))
                    + int(self.cfg.get("packaging.thumbnail.mode") == "direct_gen")
                    # 2026-09-19: the thumbnail copy review is no longer a
                    # direct_gen-only call — the legacy compositor runs it too
                    # before its render — so a legacy producer bundle needs
                    # this third call reserved or it would start work it
                    # cannot finish inside the run limit.
                    + int(bool(self.cfg.get("analysis.producer_brain.enabled", True))
                          and self.cfg.get("packaging.thumbnail.mode") != "direct_gen")
                )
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
            if (
                not dry_run
                and self.cfg.get("packaging.thumbnail.mode") == "direct_gen"
                and int(getattr(self, "_thumbnail_images_remaining", 9)) < 3
            ):
                log.error("daily thumbnail-image limit cannot fund another complete A/B/C set")
                budget_blocked = "thumbnail-image limit cannot fund another A/B/C set"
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
            if attempted or budget_blocked:
                if budget_blocked:
                    failures.append(budget_blocked)
                self._write_daily_record(candidates, [], failures, "failed")
                raise DailyRunError(
                    f"{attempted} viable candidate(s) failed; no complete review bundle. "
                    + " | ".join(failures[:3])
                )
            log.info("no candidate produced; %d candidate(s) were intentionally held", len(holds))
            self._write_daily_record(candidates, [], holds, "skipped_editorial_hold")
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
    ) -> None:
        """SAFETY_RULES R7: every clip must be reconstructible from its record."""
        manifest = {
            "spec_version": SPEC_VERSION,
            "status": "candidate",
            "review_required": True,
            "generated_at": _now(),
            "source": {
                "video_id": docket.video_id,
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
            "case": {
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
            "models": {
                "analysis_model": self.cfg.require("analysis.model"),
                "effort": self.cfg.get("analysis.effort"),
                "prompt_versions": dict(self.analyzer.prompt_versions),
            },
            "usage": {
                "model_calls": list(getattr(self.analyzer, "usage_events", [])),
                "thumbnail_model_calls": int(getattr(self, "_thumbnail_model_calls_used", 0)),
                "sol_calls_total": int(getattr(self.analyzer, "calls_used", 0)) + int(
                    getattr(self, "_thumbnail_model_calls_used", 0)
                ),
                "thumbnail_images_reported": (
                    int(self.cfg.get("output.max_thumbnail_images_per_run", 9))
                    - int(getattr(self, "_thumbnail_images_remaining", self.cfg.get("output.max_thumbnail_images_per_run", 9)))
                ),
                "token_usage": None,
                "estimated_cost": None,
            },
            # SHORTS_EDITOR_V2 verdict: scores, refusal reason, tile map,
            # render QC — present whether or not a short was made.
            "short_editor": result.get("short_editor"),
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
            lines += ["THUMBNAIL", f"  FAILED — {thumb_error}", ""]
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


def split_thumbnail_quote(pkg: dict[str, Any]) -> tuple[str, str]:
    """Split the thumbnail quote into its white and yellow halves.

    spec/PACKAGING.md §Thumbnails rule 4: "The emotionally loaded half of the
    sentence goes yellow, the setup stays white — `This` / `cop was lying!`.
    Split mid-sentence, not by line."

    Which half is the loaded one is a judgement about meaning, so it comes from
    the packaging model as `thumbnail_quote_yellow` and is accepted only when it
    is a real suffix of the quote — otherwise the two fields disagree and the
    rendered thumbnail would not be the quote the manifest records.

    The fallback is a word-count midpoint. It is mechanical and will sometimes
    colour the wrong clause, so it warns rather than passing itself off as the
    house style.
    """
    quote = (pkg.get("thumbnail_quote") or "").strip()
    if not quote:
        raise ValueError("packaging produced no thumbnail_quote")

    yellow = (pkg.get("thumbnail_quote_yellow") or "").strip()
    if yellow and quote.endswith(yellow) and len(yellow) < len(quote):
        return quote[: -len(yellow)].strip(), yellow

    if yellow:
        log.warning(
            "  thumbnail: thumbnail_quote_yellow (%r) is not a suffix of "
            "thumbnail_quote (%r) — falling back to a midpoint split", yellow, quote,
        )
    else:
        log.warning(
            "  thumbnail: packaging returned no thumbnail_quote_yellow — "
            "splitting at the midpoint, which may colour the wrong clause "
            "(spec/PACKAGING.md rule 4)"
        )

    words = quote.split()
    cut = max(1, len(words) // 2)
    return " ".join(words[:cut]), " ".join(words[cut:])


# Schema enum values are machine tokens; naive title-casing put literal
# "Other before Judge Stephanie Boyd" into a published description.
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
