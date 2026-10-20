"""Stage 2 — bounded Sol segmentation, scoring, and production planning.

Every reasoning call is driven by a versioned prompt and constrained by a JSON
schema. Calls share one per-run ceiling and record input hashes. Subscription
usage is not converted into an invented dollar estimate.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any, Sequence

from .config import Config, prompt_text
from .llm import BackendError, RefusalError, build_backend  # noqa: F401  (re-exported)
from .transcribe import Transcript, hhmmss

# Guards Analyzer._reserve_call's read-then-write of calls_used across threads.
_RESERVE_LOCK = threading.RLock()

# ---------------------------------------------------------------------------
# Schemas. Note the constraints the API does NOT support: no `minimum`,
# `maximum`, `minLength`, or `maxLength`. Ranges are enforced in the prompt
# text and validated in Python after the response comes back.
# ---------------------------------------------------------------------------

PROCEEDING_TYPES = [
    "arraignment", "plea", "sentencing", "bond_hearing", "probation_revocation",
    "motion_hearing", "status_conference", "trial_segment", "administrative", "other",
]

SEGMENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_s": {"type": "number"},
                    "end_s": {"type": "number"},
                    "defendant_name": {"type": "string"},
                    "cause_number": {"type": "string"},
                    "charge": {"type": "string"},
                    "proceeding_type": {"type": "string", "enum": PROCEEDING_TYPES},
                    "outcome": {"type": "string"},
                    "one_line": {"type": "string"},
                    "continued": {"type": "boolean"},
                    "extraction_confidence": {
                        "type": "string",
                        "enum": ["high", "medium", "low"],
                    },
                },
                "required": [
                    "start_s", "end_s", "defendant_name", "cause_number", "charge",
                    "proceeding_type", "outcome", "one_line", "continued",
                    "extraction_confidence",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["cases"],
    "additionalProperties": False,
}

SAFETY_RULE_IDS = ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]   # every rule in spec/SAFETY_RULES.md
# The rules the scorer may cite: the only ones that reject a case
# (prompts/score_cases.md). R1 is a wording rule; R3 mutes (safety.mute_spans)
# instead of rejecting; R5-R7 govern cuts, titles and takedowns, not the hearing.
SCORER_RULE_IDS = ["R2", "R4"]

# The score pass is safety only (2026-09-28): the banger finder picks, so the
# model returns only what the pipeline reads - safety, guilt posture,
# proceeding type (jury trials are dropped), audio quality (the audio gate)
# and a one-line summary.
SCORE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_s": {"type": "number"},
                    "end_s": {"type": "number"},
                    "defendant_name": {"type": "string"},
                    "cause_number": {"type": "string"},
                    "proceeding_type": {"type": "string", "enum": PROCEEDING_TYPES},
                    "guilt_posture": {
                        "type": "string",
                        "enum": ["accused", "pled_guilty", "convicted", "unclear"],
                    },
                    "safety": {
                        "type": "object",
                        "properties": {
                            "safety_pass": {"type": "boolean"},
                            "safety_rule_violations": {
                                "type": "array",
                                "items": {"type": "string", "enum": SCORER_RULE_IDS},
                            },
                            "safety_reasoning": {"type": "string"},
                            # R3: [start_s, end_s] stream-second spans muted in
                            # every render (pipeline.mute_spans drops bad pairs)
                            "mute_spans": {
                                "type": "array",
                                "items": {"type": "array", "items": {"type": "number"}},
                            },
                        },
                        "required": [
                            "safety_pass", "safety_rule_violations", "safety_reasoning",
                            "mute_spans",
                        ],
                        "additionalProperties": False,
                    },
                    "audio_quality": {"type": "integer"},
                    "summary": {"type": "string"},
                },
                "required": [
                    "start_s", "end_s", "defendant_name", "cause_number",
                    "proceeding_type", "guilt_posture", "safety", "audio_quality", "summary",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["cases"],
    "additionalProperties": False,
}

class ModelCallLimitError(RuntimeError):
    """The configured per-run Sol call budget is exhausted."""


class Analyzer:
    def __init__(self, cfg: Config, log=None):
        self.cfg = cfg
        self.log = log
        self.backend = build_backend(cfg, log=log)
        self.prompt_versions: dict[str, str] = {}
        self.calls_used = 0
        self.usage_events: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ core

    def _stage_backend(self, label: str):
        """analysis.stage_models (SDK backend only): a cheaper model for checks,
        scoring, proofreading. Edit and packaging-concept stages are not listed,
        so they stay on the main brain. Unlisted label = main backend."""
        model = str((self.cfg.get("analysis.stage_models") or {}).get(label) or "")
        if (not model or getattr(self.backend, "name", "") != "sdk"
                or model == getattr(self.backend, "model", "")):
            return self.backend
        cache = self.__dict__.setdefault("_stage_be", {})
        if model not in cache:
            from .llm import sdk_from_config
            cache[model] = sdk_from_config(
                self.cfg, model, self.cfg.get("analysis.stage_effort", "medium"), log=self.log)
        return cache[model]

    def _reserve_call(self, label: str) -> None:
        # Locked: score() batches can reserve from several threads at once, and an
        # unlocked read-then-write could let two calls through on one slot.
        with _RESERVE_LOCK:
            limit = int(self.cfg.get("analysis.max_model_calls_per_run", 20))
            used = int(getattr(self, "calls_used", 0))
            reserved = max(0, int(getattr(self, "reserved_calls", 0)))
            stage_limit = max(0, limit - reserved)
            if used >= stage_limit:
                raise ModelCallLimitError(
                    f"analysis model-call limit reached ({used}/{limit}; "
                    f"{reserved} reserved for bundle completion); "
                    "remaining dockets stay available for the next run"
                )
            self.calls_used = used + 1

    def _call(
        self,
        prompt_name: str,
        user_text: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        version, system, _ = prompt_text(prompt_name)
        self.prompt_versions[prompt_name] = version
        return self._complete(prompt_name, version, system, user_text, schema)

    def _complete(
        self,
        label: str,
        version: str,
        system: str,
        user_text: str,
        schema: dict[str, Any],
        reserve: bool = True,
        backend: Any = None,
        images: list[Path] | None = None,
    ) -> dict[str, Any]:
        if reserve:
            self._reserve_call(label)
        else:
            # Finder windows: many small reads, budgeted by
            # analysis.banger_finder instead of the per-run call ceiling.
            self.finder_calls = int(getattr(self, "finder_calls", 0)) + 1
        event = {
            "kind": "model_call",
            "stage": label,
            "backend": self.cfg.get("analysis.backend", "codex_cli"),
            # 2026-09-16: this defaulted to the literal "gpt-5.6-sol", so a
            # config missing analysis.model recorded Sol as the author of work
            # DeepSeek had done — and readiness then refused the bundle. Record
            # nothing rather than a model that never ran; readiness compares the
            # manifest against the configured model and refuses an empty name.
            "model": str(self.cfg.get("analysis.model") or ""),
            "prompt_version": version,
            "input_sha256": hashlib.sha256(user_text.encode("utf-8")).hexdigest(),
            "call_number": self.calls_used,
            "call_limit": int(self.cfg.get("analysis.max_model_calls_per_run", 20)),
            "attempts_allowed": int(self.cfg.get("analysis.cli_attempts", 1)),
            "token_usage": None,
            "status": "started",
        }
        events = getattr(self, "usage_events", None)
        if events is None:
            self.usage_events = events = []
        events.append(event)
        backend = backend or self._stage_backend(label)
        if backend is not self.backend:
            event["model"] = str(getattr(backend, "model", "") or event["model"])
        runs_before = int(getattr(backend, "cli_runs", 0))
        if hasattr(backend, "on_fallback"):
            backend.on_fallback = (lambda: self._reserve_call(label + ":fallback")) if reserve else None
        if images:
            event["images"] = [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in images]
        try:
            if images:
                if not getattr(backend, "supports_images", False):
                    raise BackendError(f"{label}: the {getattr(backend, 'name', '?')} backend cannot take images")
                result = backend.complete(system, user_text, schema, label, images=list(images))
            else:
                result = backend.complete(system, user_text, schema, label)
        except Exception as exc:
            if hasattr(backend, "on_fallback"):
                backend.on_fallback = None
            event["status"] = "failed"
            event["error"] = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
            event["cli_runs"] = int(getattr(backend, "cli_runs", 0)) - runs_before
            raise
        event["status"] = "complete"
        if hasattr(backend, "on_fallback"):
            backend.on_fallback = None
        event["backend"] = str(getattr(backend, "name", event["backend"]))
        event["model"] = str(getattr(backend, "model", event["model"]))
        if getattr(backend, "last_route", None):
            event["route"] = dict(backend.last_route)
        event["token_usage"] = getattr(backend, "last_usage", None) or None
        # Actual model runs behind this request (JSON-repair retries included).
        event["cli_runs"] = int(getattr(backend, "cli_runs", 0)) - runs_before
        return result

    # ---------------------------------------------------------------- stage 1

    def segment(self, transcript: Transcript, meta: dict[str, Any]) -> list[dict[str, Any]]:
        _, _, template = prompt_text("segment_cases")
        user = template.format(
            video_id=transcript.video_id,
            video_title=meta["title"],
            docket_date=meta.get("docket_date", "unknown"),
            duration_s=int(transcript.duration_s),
            transcript=transcript.render_for_llm(),
        )
        result = self._call("segment_cases", user, SEGMENT_SCHEMA)
        cases = list(result["cases"])
        # One pass over a 3-hour docket can skip a whole hearing: 3yrs1a4NKhs (2026-10-01) came back with no case
        # between 8405 and 11978 s, where the 55-minute Galvan sentencing ("Court is calling ... state versus
        # Camila Galvan", 8611) sat in dense captions. Each long stretch of speech no case covers is segmented
        # again on its own.
        for a, b in uncovered_spans(cases, transcript.words):
            sub = Transcript(transcript.video_id, transcript.slice(a, b))
            again = template.format(
                video_id=transcript.video_id,
                video_title=meta["title"],
                docket_date=meta.get("docket_date", "unknown"),
                duration_s=int(transcript.duration_s),
                transcript=sub.render_for_llm(),
            )
            try:
                more = self._call("segment_cases", again, SEGMENT_SCHEMA)["cases"]
            except ModelCallLimitError:
                break
            found = [c for c in more if a - 60 <= float(c.get("start_s", -1)) < b]
            cases.extend(found)
            if self.log:
                self.log.info("  segment: %s-%s had no case; segmented again: %d found",
                              hhmmss(a), hhmmss(b), len(found))

        real = [c for c in cases if c["proceeding_type"] != "administrative"]
        return [c for c in real if _valid_span(c, transcript.duration_s)]

    # ---------------------------------------------------------------- stage 2

    def confirm_selection(
        self, transcript: Transcript, case: dict[str, Any], meta: dict[str, Any]
    ) -> tuple[bool, str]:
        """Re-run the gate on one selected case against the full transcript.

        Batch scoring shows each batch only its own cases' transcript span,
        which bounds cost but measurably shifts safety judgements between runs
        — R4 in particular ("would the cut invert the outcome?") is a question
        about context, so narrowing the context changes the answer. Observed:
        three of six cases that passed the gate on one run were rejected on
        another.

        Re-checking only the day's pick, with everything the model can see, is
        cheap (one case, one call) and lands exactly where the cost of a wrong
        answer is highest — immediately before anything is downloaded,
        rendered, or published.
        """
        rechecked = self.score(transcript, [case], meta, full_context=True)
        if not rechecked:
            return False, "re-check returned no result for the selected case"

        confirmed = rechecked[0]
        if not confirmed["safety"]["safety_pass"]:
            rules = ", ".join(confirmed["safety"]["safety_rule_violations"]) or "unspecified"
            return False, f"failed safety re-check ({rules})"
        if not confirmed["eligible"]:
            return False, f"failed re-check: {confirmed['ineligible_reason']}"

        # Carry the fuller judgement forward — it saw more than the batch did.
        # The banger score stays: the re-check is safety and audio only.
        for key in ("safety", "guilt_posture", "audio_quality"):
            case[key] = confirmed[key]
        return True, ""

    def score(
        self,
        transcript: Transcript,
        cases: list[dict[str, Any]],
        meta: dict[str, Any],
        full_context: bool = False,
    ) -> list[dict[str, Any]]:
        """Safety, guilt posture, proceeding type and audio quality per case,
        in batches: passing only each batch's own transcript span bounds the
        input."""
        _, _, template = prompt_text("score_cases")
        batch_size = max(1, self.cfg.get("analysis.score_batch_size", 6))
        gates = self.cfg.require("analysis.gates")

        raw_cases: list[dict[str, Any]] = []
        batches = [cases[i:i + batch_size] for i in range(0, len(cases), batch_size)]

        def prompt_for(batch: list[dict[str, Any]]) -> str:
            return template.format(
                video_title=meta["title"],
                docket_date=meta.get("docket_date", "unknown"),
                source_url=meta["url"],
                cases_json=json.dumps(batch, ensure_ascii=False, indent=2),
                transcript=(
                    transcript.render_for_llm() if full_context
                    else _excerpt_for(transcript, batch)
                ),
            )

        # The batches are independent (each builds its own excerpt), so with
        # analysis.score_workers > 1 they run concurrently: about the slowest
        # batch instead of the sum (4 batches took 45 s in sequence on
        # 2026-10-12). pool.map keeps batch order, so raw_cases and the log
        # lines below come out in the same order as before. score_workers: 1
        # is the sequential loop exactly as it was.
        workers = max(1, int(self.cfg.get("analysis.score_workers", 4) or 1))
        results: list[dict[str, Any]] | None = None
        if workers > 1 and len(batches) > 1:
            from concurrent.futures import ThreadPoolExecutor
            prompts = [prompt_for(batch) for batch in batches]
            with ThreadPoolExecutor(max_workers=min(workers, len(batches))) as pool:
                results = list(pool.map(
                    lambda user: self._call("score_cases", user, SCORE_SCHEMA), prompts))

        for n, batch in enumerate(batches, start=1):
            label = f"batch {n}/{len(batches)}"
            if results is not None:
                result = results[n - 1]
            else:
                result = self._call("score_cases", prompt_for(batch), SCORE_SCHEMA)
            raw_cases.extend(result["cases"])
            if self.log:
                self.log.info(
                    "    scored %s (%d case(s))", label, len(result["cases"])
                )

        scored: list[dict[str, Any]] = []
        for case in raw_cases:
            if not _valid_span(case, transcript.duration_s):
                continue

            # The score pass is safety only; the banger finder sets the score,
            # the hook and eligibility (pipeline._apply_bangers). Neutral
            # values keep the readers of the old rubric fields working.
            case.update(total_score=0.0, scores={}, editorial={}, decision="",
                        hook_quote="", hook_start_s=float(case["start_s"]), short_segments=[])
            case["eligible"], case["ineligible_reason"] = _check_gates(case, gates)
            # Cache/version stamp (BOYD_EDITORIAL_V2 stabilisation): the score
            # prompt's own version string. Anything scored under a different
            # string is stale to analyze_docket() and run_case().
            case[RUBRIC_VERSION_KEY] = self.prompt_versions.get("score_cases", "unknown")
            scored.append(case)
            if self.log:
                self.log.info("    %s: safety %s, audio %s", case.get("defendant_name", "?"),
                              "pass" if case["safety"]["safety_pass"] else "FAIL", case.get("audio_quality"))

        scored.sort(key=lambda c: (c["eligible"], c["total_score"]), reverse=True)
        for i, case in enumerate(scored, start=1):
            case["rank"] = i if case["eligible"] else None
        return scored

    # ---------------------------------------------------------------- stage 3

    def packaging_fields(self, transcript_text: str, hook_hint: str = "",
                         previous_error: str = "") -> dict[str, str]:
        """One bounded extraction call; layouts are never model output (titles: packaging_titles)."""
        from . import locked_packaging
        self.prompt_versions["packaging_fields"] = locked_packaging.VERSION
        payload = {"transcript": transcript_text, "hook_hint": hook_hint}
        if previous_error:
            payload["previous_attempt_rejected_because"] = (
                previous_error + " — use only words that literally appear in the transcript")
        return self._complete(
            "packaging_fields", locked_packaging.VERSION, locked_packaging.FIELD_PROMPT,
            json.dumps(payload, ensure_ascii=False), locked_packaging.FIELD_SCHEMA,
        )

    def short_edit(self, case: dict[str, Any], rows: list[dict[str, Any]], previous_error: str = "",
                   examples: list[str] | None = None) -> dict[str, Any]:
        """The brain's retention edit of the Short: which numbered lines to keep,
        grounded in this hearing. `examples` supplies optional references for
        an explicitly requested comparison; production injects none by default."""
        from . import payoff_editor
        self.prompt_versions["short_edit"] = payoff_editor.EDIT_VERSION
        # References are opt-in for a specific comparison, never mandatory old templates.
        examples = [] if examples is None else examples
        # the case file first, the rival examples last (payoff_editor.edit_payload)
        payload = payoff_editor.edit_payload(case, rows, examples, previous_error)
        return self._complete("short_edit", payoff_editor.EDIT_VERSION, payoff_editor.EDIT_PROMPT,
                              json.dumps(payload, ensure_ascii=False), payoff_editor.EDIT_SCHEMA)

    def short_cold_check(self, opening: str) -> dict[str, Any]:
        """The stranger test of a Short's opening line, alone (payoff_editor.COLD_CHECK_PROMPT)."""
        from . import payoff_editor
        self.prompt_versions["short_cold_check"] = payoff_editor.COLD_CHECK_VERSION
        return self._complete("short_cold_check", payoff_editor.COLD_CHECK_VERSION, payoff_editor.COLD_CHECK_PROMPT,
                              payoff_editor.cold_check_text(opening), payoff_editor.COLD_CHECK_SCHEMA)

    def short_watch(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        """A stranger's watch-to-the-end score for a planned cut (no context)."""
        from . import payoff_editor
        self.prompt_versions["short_watch"] = payoff_editor.EDIT_VERSION
        return self._complete("short_watch", payoff_editor.EDIT_VERSION, payoff_editor.WATCH_PROMPT,
                              json.dumps({"short": rows}, ensure_ascii=False), payoff_editor.WATCH_SCHEMA)

    def render_watch(self, user_text: str, sheets: list[Path]) -> dict[str, Any]:
        """A picky editor looks at the rendered Short's contact sheets with the plan."""
        from . import render_watch
        self.prompt_versions["render_watch"] = render_watch.VERSION
        return self._complete("render_watch", render_watch.VERSION, render_watch.PROMPT,
                              user_text, render_watch.SCHEMA, images=sheets)

    def find_bangers(self, window_text: str) -> dict[str, Any]:
        """One caption window -> banger picks (banger_finder grounds them)."""
        from . import banger_finder
        self.prompt_versions["find_bangers"] = banger_finder.VERSION
        from .creative_direction import current as creative_direction
        return self._complete("find_bangers", banger_finder.VERSION,
                              creative_direction()+"\n\n"+banger_finder.PROMPT,
                              window_text, banger_finder.SCHEMA, reserve=False,
                              backend=self._finder_backend())

    def _finder_backend(self):
        """analysis.banger_finder.model: the finder's many window reads can run
        on a cheaper model. Sonnet 5 passed the 16-clip proof set 16/16
        (2026-09-28, out/banger_proof/20260928-093703.json). Unset = main brain."""
        model = str(self.cfg.get("analysis.banger_finder.model") or "")
        kind = self.cfg.get("analysis.backend")
        if not model or model == str(self.cfg.get("analysis.model") or "")                 or kind not in ("claude_cli", "sdk"):
            return None
        if getattr(self, "_finder_be", None) is None:
            if kind == "sdk":
                # API profile (2026-10-10): the finder's window reads bill to API credit, not Max.
                from .llm import sdk_from_config
                self._finder_be = sdk_from_config(
                    self.cfg, model, self.cfg.get("analysis.banger_finder.effort", "high"), log=self.log)
                self._finder_be.force_unscoped = True
            else:
                from .llm import ClaudeCliBackend
                self._finder_be = ClaudeCliBackend(
                    model=model, timeout_s=self.cfg.get("analysis.cli_timeout_s", 1800), log=self.log)
        return self._finder_be

    def packaging_click_check(self, options: dict[str, Any]) -> dict[str, Any]:
        """A stranger's click score for each title + thumbnail pair (no transcript)."""
        from . import locked_packaging
        self.prompt_versions["packaging_click_check"] = locked_packaging.TITLE_VERSION
        return self._complete("packaging_click_check", locked_packaging.TITLE_VERSION,
                              locked_packaging.CLICK_PROMPT, json.dumps(options, ensure_ascii=False),
                              locked_packaging.CLICK_SCHEMA)

    def packaging_titles(self, context: dict[str, Any], previous_error: str = "") -> dict[str, str]:
        """The brain writes the A/B/C titles; locked_packaging.check_titles gates them."""
        from . import locked_packaging
        self.prompt_versions["packaging_titles"] = locked_packaging.TITLE_VERSION
        payload = dict(context)
        if previous_error:
            payload["previous_attempt_rejected_because"] = previous_error
        return self._complete(
            "packaging_titles", locked_packaging.TITLE_VERSION, locked_packaging.TITLE_PROMPT,
            json.dumps(payload, ensure_ascii=False), locked_packaging.TITLE_SCHEMA,
        )

# --------------------------------------------------------------------- utils


# --------------------------------------------------------------- cache version

RUBRIC_VERSION_KEY = "rubric_version"


def current_rubric_version() -> str:
    """The score prompt's version string — the one cache/version mechanism."""
    version, _, _ = prompt_text("score_cases")
    return version


def score_cache_load(payload: Any, version: str) -> tuple[list[dict[str, Any]] | None, str]:
    """Return (cases, reason). cases is None when the cache is stale.

    Accepted shape: {"rubric_version": <version>, "cases": [...]} where every
    case carries the same stamp. A bare list is the pre-V2 cache format and is
    stale by construction (it was scored under the retired rubric).
    """
    if isinstance(payload, list):
        return None, "unversioned cache (retired rubric)"
    if not isinstance(payload, dict) or "cases" not in payload:
        return None, "unrecognised cache shape"
    v = payload.get(RUBRIC_VERSION_KEY)
    if v != version:
        return None, f"scored under {v!r}, current is {version!r}"
    cases = payload["cases"]
    bad = [c for c in cases if c.get(RUBRIC_VERSION_KEY) != version]
    if bad:
        return None, f"{len(bad)} case(s) carry a different rubric_version"
    return cases, "current"


def score_cache_dump(cases: list[dict[str, Any]], version: str) -> dict[str, Any]:
    return {RUBRIC_VERSION_KEY: version, "cases": cases}


def stage1_view(case: dict[str, Any]) -> dict[str, Any]:
    """The stage-1 (segment) fields of a stored case — what score() takes as input."""
    return {
        "start_s": float(case["start_s"]), "end_s": float(case["end_s"]),
        "defendant_name": case.get("defendant_name") or "unknown",
        "cause_number": case.get("cause_number") or "unknown",
        "charge": case.get("charge") or "unknown",
        "proceeding_type": case.get("proceeding_type") or "other",
        "outcome": case.get("outcome") or "unknown",
        "one_line": case.get("one_line") or (case.get("summary") or "")[:140] or "case",
        "continued": bool(case.get("continued", False)),
        "extraction_confidence": case.get("extraction_confidence") or "medium",
    }


def _excerpt_for(transcript: Transcript, batch: list[dict[str, Any]], pad_s: float = 45.0) -> str:
    """Transcript covering only this batch's cases, with a little lead-in.

    Sending the whole docket to every batch would multiply input tokens by the
    batch count for no benefit — a case is scored on its own content, and the
    surrounding two hours are not evidence about it.
    """
    spans = sorted(
        (max(0.0, c["start_s"] - pad_s), c["end_s"] + pad_s) for c in batch
    )

    merged: list[list[float]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    chunks = []
    for start, end in merged:
        words = transcript.slice(start, end)
        if not words:
            continue
        body = Transcript(transcript.video_id, words).render_for_llm()
        chunks.append(f"--- {hhmmss(start)} to {hhmmss(end)} ---\n{body}")
    return "\n\n".join(chunks)


def uncovered_spans(cases: Sequence[dict[str, Any]], words: Sequence[Any], min_s: float = 600.0,
                    min_words_per_min: float = 60.0) -> list[tuple[float, float]]:
    """Stretches of at least `min_s` seconds that no segmented case (administrative ones included) covers and
    that are full of speech (a hearing runs at ~150-190 caption words a minute; a recess is near silent)."""
    if not words:
        return []
    spans = sorted((float(c["start_s"]), float(c["end_s"])) for c in cases
                   if c.get("start_s") is not None and c.get("end_s") is not None)
    gaps, cursor = [], float(words[0].t)
    for a, b in spans:
        if a > cursor:
            gaps.append((cursor, a))
        cursor = max(cursor, b)
    gaps.append((cursor, float(words[-1].t)))
    out = []
    for a, b in gaps:
        if b - a < min_s:
            continue
        n = sum(1 for w in words if a < w.t < b)
        if n / ((b - a) / 60.0) >= min_words_per_min:
            out.append((a, b))
    return out


def _valid_span(case: dict[str, Any], duration_s: float) -> bool:
    start, end = case.get("start_s"), case.get("end_s")
    if start is None or end is None:
        return False
    return 0 <= start < end <= duration_s + 5


def _check_gates(case: dict[str, Any], gates: dict[str, Any]) -> tuple[bool, str]:
    """Safety, then audio. Whether the hearing holds a banger is decided after
    this by pipeline._apply_bangers (spec/SPEC.md §3)."""
    if gates.get("safety_must_pass", True) and not case["safety"]["safety_pass"]:
        rules = ", ".join(case["safety"]["safety_rule_violations"]) or "unspecified"
        return False, f"safety gate failed ({rules})"
    if case["audio_quality"] < gates.get("min_audio_quality", 0):
        return False, f"audio quality {case['audio_quality']} below minimum"
    return True, ""


_APOSTROPHES = "'’ʼ`´"


def _norm_tokens(s: str) -> list[str]:
    stripped = "".join(ch for ch in s if ch not in _APOSTROPHES)
    flattened = "".join(ch.lower() if (ch.isalnum() or ch.isspace()) else " " for ch in stripped)
    return flattened.split()


def find_quote_time(words: Sequence[Any], quote: str, lo: float, hi: float,
                    max_tokens: int = 8, min_tokens: int = 4) -> float | None:
    """Start time of the first place inside [lo, hi] where the quote's opening
    tokens appear consecutively in the transcript (normalised like
    _quote_appears). Tries the first `max_tokens`, then shorter prefixes down
    to `min_tokens`. None when the quote is not there."""
    q = _norm_tokens(quote or "")
    if len(q) < 3:
        return None
    seq: list[tuple[float, str]] = []
    for w in words:
        t = float(w["t"] if isinstance(w, dict) else w.t)
        if lo <= t <= hi:
            for tok in _norm_tokens(w["w"] if isinstance(w, dict) else w.w):
                seq.append((t, tok))
    toks = [tok for _, tok in seq]
    for n in range(min(max_tokens, len(q)), min(min_tokens, len(q)) - 1, -1):
        head = q[:n]
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == head:
                return seq[i][0]
    return None


# Straight double quotes or curly quotes delimit a quoted span; the straight
# apostrophe does not, since it lives inside the quotes ("Don't put Jesus on me").
_QUOTED = re.compile(r"[\"“]([^\"”]{12,}?)[\"”]|‘([^’]{12,}?)’")


def ground_case_times(case: dict[str, Any], words: Sequence[Any], pad_s: float = 90.0,
                      tolerance_s: float = 5.0) -> list[str]:
    """Re-anchor hook_start_s, editorial.money_moment_s and the short_segments
    to where their quotes are found in the transcript, searching the case
    span plus `pad_s`. A timestamp is only moved when the quote is found and
    the model's value is more than `tolerance_s` away. Returns notes.

    A time whose quote is NOT found word for word is the model's guess, and
    the model's times run late (Rodriguez: ~590 s). It is kept only when it
    lies inside the case and is recorded in case["grounding_warnings"]; one
    outside the case [start_s, end_s] - found or not - is corrected:
    hook_start_s is clamped to the case edge (it is required downstream),
    money_moment_s is cleared (every consumer treats None as "no payoff
    anchor"), and a short segment is dropped. Each warning is also logged.
    """
    import logging  # noqa: PLC0415 - kept local to this function

    notes: list[str] = []
    try:
        start, end = float(case["start_s"]), float(case["end_s"])
    except (KeyError, TypeError, ValueError):
        return notes
    lo, hi = start - pad_s, end + pad_s
    warnings: list[str] = []
    logger = logging.getLogger("boydclips")

    def warn(message: str) -> None:
        warnings.append(message)
        logger.warning("    grounding: %s", message)

    def moved(label: str, old: Any, new: float) -> bool:
        try:
            if old is not None and abs(float(old) - new) <= tolerance_s:
                return False
        except (TypeError, ValueError):
            pass
        notes.append(f"{label}: {old} -> {new:.1f}")
        return True

    def as_time(value: Any) -> float | None:
        try:
            return None if value is None else float(value)
        except (TypeError, ValueError):
            return None

    def outside(t: float | None) -> bool:
        return t is not None and not (start <= t <= end)

    # hook_start_s
    hq = case.get("hook_quote")
    if hq:
        t = find_quote_time(words, hq, lo, hi)
        if t is not None:
            if moved("hook_start_s", case.get("hook_start_s"), t):
                case["hook_start_s"] = t
        elif case.get("hook_start_s") is not None:
            warn(f"hook_quote not found verbatim; hook_start_s {case.get('hook_start_s')} is the "
                 "model's unverified time")
    hook_t = as_time(case.get("hook_start_s"))
    if outside(hook_t):
        clamped = min(max(hook_t, start), end)
        warn(f"hook_start_s {hook_t:.1f} is outside the case {start:.0f}-{end:.0f}; "
             f"clamped to {clamped:.1f}")
        notes.append(f"hook_start_s: {hook_t} -> {clamped:.1f} (clamped)")
        case["hook_start_s"] = clamped

    # editorial.money_moment_s
    ed = case.get("editorial") or {}
    mm = ed.get("money_moment")
    if isinstance(mm, str) and mm:
        spans = sorted((a or b for a, b in _QUOTED.findall(mm)), key=len, reverse=True) or [mm]
        for span in spans:
            t = find_quote_time(words, span, lo, hi)
            if t is not None:
                if moved("editorial.money_moment_s", ed.get("money_moment_s"), t):
                    ed["money_moment_s"] = t
                break
        else:
            if ed.get("money_moment_s") is not None:
                warn(f"money_moment quote not found verbatim; money_moment_s "
                     f"{ed.get('money_moment_s')} is the model's unverified time")
    mm_t = as_time(ed.get("money_moment_s"))
    if outside(mm_t):
        warn(f"money_moment_s {mm_t:.1f} is outside the case {start:.0f}-{end:.0f}; cleared")
        notes.append(f"editorial.money_moment_s: {mm_t} -> None (outside the case)")
        ed["money_moment_s"] = None

    # short_segments
    segments = case.get("short_segments")
    if isinstance(segments, list):
        kept_segments = []
        for seg in segments:
            if not isinstance(seg, dict):
                kept_segments.append(seg)
                continue
            label = f"short_segments.{seg.get('beat')}"
            q = seg.get("quote")
            t = find_quote_time(words, q, lo, hi) if q else None
            if t is not None:
                try:
                    dur = max(2.0, float(seg.get("end_s", 0)) - float(seg.get("start_s", 0)))
                except (TypeError, ValueError):
                    dur = 8.0
                if moved(label, seg.get("start_s"), t):
                    seg["start_s"], seg["end_s"] = t, round(t + dur, 3)
            elif q and seg.get("start_s") is not None:
                warn(f"{label} quote not found verbatim; start_s {seg.get('start_s')} is the "
                     "model's unverified time")
            seg_t = as_time(seg.get("start_s"))
            if outside(seg_t):
                warn(f"{label} start_s {seg_t:.1f} is outside the case {start:.0f}-{end:.0f}; "
                     "segment dropped")
                notes.append(f"{label}: dropped (outside the case)")
                continue
            kept_segments.append(seg)
        case["short_segments"] = kept_segments

    case["grounding_warnings"] = warnings
    return notes


