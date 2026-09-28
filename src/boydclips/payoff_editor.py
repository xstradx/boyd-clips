"""LOCKED PERMANENT SHORT SPEC — Nathan, 2026-09-21. Do not retune.

The reference is Moore Y3UGSc7Cx3Q:7723, rendered at 53.174 seconds.
Keep 45-59 seconds: start on Boyd pressing/grilling the violation, preserve
the fight and callout (such as "so easy"), then end on the complete jail,
sentence or revocation line with its short tail. Keep source order and the
argument, including a relevant excuse. Drop paperwork/scheduling; do not let
the full excuse saga crowd out the grilling. Never turn the landmarks into
six-second soundbites or open on a sentence-only teaser.

Freeze the existing implementation, saved cuts and render settings. Only a new
explicit instruction from Nathan changes this spec. Older planner/two-block
branches remain for historical compatibility, not as alternate creative defaults.
No model, montage scoring or synthetic intro; reuse the existing Short renderer.
Regression reference: tests/fixtures/payoff_moore_locked.json.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
import math
import re
from typing import Any, Sequence

from .censor import censor
from .render import Segment, strip_caption_artifact
from .transcribe import Word

RULESET = "PAYOFF_FIRST_V1"
_END = re.compile(r'[.!?]["\u201d\u2019\']*$')
_OUTCOME = re.compile(
    r"\b(?:sentenc(?:e|ed|ing)|revok(?:e|ed|ing)|sending you|"
    r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"eighteen|twenty|thirty|forty|sixty|ninety)(?:[- ]\w+)? (?:months?|years?|days?)|"
    r"(?:to|in|into) (?:the )?(?:county |state )?(?:jail|prison))\b", re.I)
_HYPOTHETICAL = re.compile(
    r"\b(?:if|could|would|might|maximum|minimum|up to|facing|asking for|ask for|"
    r"recommend|recommended|previously|last time|was sentenced|were sentenced|"
    r"right to appeal|appeal (?:your|the|this) sentence)\b", re.I)
_SNAP = re.compile(
    r"\b(?:why (?:did|didn't|did not|haven't|have not|are|aren't|would|weren't)|"
    r"you (?:didn't|did not|never|failed|lied|ignored|refused|violated|keep|kept|were supposed)|"
    r"you (?:haven't|have not) done anything|"
    r"reporting is (?:so )?easy|(?:that's|that is) not|listen to me|"
    r"not (?:a game|an excuse)|had your chance|stop making excuses|"
    r"how many times (?:have I|did I)|I (?:don't|do not) believe)\b", re.I)
_ACK = re.compile(r"^(?:(?:okay|ok|all right|alright|yes|no|thank you|thanks|"
                  r"yes ma'am|no ma'am|yes sir|no sir|your honor)[\s,.!?]*)+$", re.I)
_PROCEDURE = re.compile(
    r"^(?:(?:okay|all right)[,.]? )?(?:"
    r"(?:your|the) next (?:court|hearing|appointment|report(?:ing)? date)|"
    r"(?:we(?:'ll| will)|let(?:'s| us)) (?:set|schedule|reset)|"
    r"(?:you (?:can|need to|must|will|should)|please) (?:call|report|check in|"
    r"sign|contact|go online|use the (?:app|website))|"
    r"(?:the|your) (?:phone number|reporting instructions|office address)|"
    r"(?:have a seat|you may (?:sit|step out)|good (?:morning|afternoon)))\b", re.I)
_SENTENCE_DETAIL = re.compile(
    r"^(?:give you credit|you (?:will|shall) receive credit|"
    r"there(?:'s| is) a .*fine|(?:the|your) fine|time and money)\b", re.I)
_BRIEF_RESPONSE_S = 6.0
_THREE_BEATS = ["press", "callout", "outcome"]
_SCENE_BEATS = ["press", "argument", "callout", "outcome"]
_CALLOUT = re.compile(r"\b(?:(?:reporting is|it's|it is) (?:so )?easy|"
                      r"I (?:just )?find (?:all of )?this strange)\b", re.I)


class ShortPlanError(ValueError):
    pass


@dataclass
class _Token:
    i: int
    t: float
    e: float
    w: str


@dataclass
class _Line:
    words: list[_Token]
    window: int
    complete: bool = True

    @property
    def text(self) -> str:
        return " ".join(w.w for w in self.words)

    @property
    def start(self) -> float:
        return self.words[0].t

    @property
    def end(self) -> float:
        return self.words[-1].e


@dataclass
class ShortPlan:
    case_key: str
    source_case_key: str
    video_id: str
    ok: bool = False
    refusal: str | None = None
    ruleset: str = RULESET
    anchor: dict = field(default_factory=dict)
    beats: list[dict] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    duration_s: float = 0.0
    qc: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    tile_map: dict = field(default_factory=dict)
    word_stream: list[dict] = field(default_factory=list)
    interior_cuts: list[dict] = field(default_factory=list)
    captions: list[dict] = field(default_factory=list)
    caption_hard_breaks: list[int] = field(default_factory=list)
    caption_planner: str = "deterministic"
    caption_audit: list[dict] = field(default_factory=list)
    caption_density: dict = field(default_factory=dict)
    body_text: str = ""
    # Compatibility fields for the existing rendering and reporting path.
    scores: dict = field(default_factory=dict)
    total: int = 0
    mismatch_with_scorer: str | None = None
    teaser: dict | None = None
    nonlinear: bool = False

    @property
    def focus_plan(self) -> list[str]:
        return ["duo"] * len(self.segments)

    @property
    def punch_plan(self) -> list[bool]:
        return [False] * len(self.segments)

    def as_dict(self) -> dict:
        data = asdict(self)
        data.update(segments=[[s.start_s, s.end_s] for s in self.segments],
                    segment_focus=self.focus_plan, segment_punch=self.punch_plan,
                    chronological_except_teaser=True)
        return data


def _lines(case: dict, words: Sequence[Word]) -> list[_Line]:
    lo, hi = float(case["start_s"]), float(case["end_s"])
    windows = case.get("story_windows") or [[lo, hi]]
    lines: list[_Line] = []
    if any(not math.isfinite(w.t) for w in words) or any(a.t > b.t for a, b in zip(words, words[1:])):
        raise ShortPlanError("transcript timestamps must be finite and chronological")
    for window, (start, end) in enumerate(windows):
        start, end = max(lo, float(start)), min(hi, float(end))
        selected = [(i, w) for i, w in enumerate(words)
                    if start <= w.t < end and strip_caption_artifact(w.w)]
        current: list[_Token] = []
        for k, (i, word) in enumerate(selected):
            if current and (">>" in word.w or word.t - current[-1].e >= 0.8):
                lines.append(_Line(current, window))
                current = []
            next_t = selected[k + 1][1].t if k + 1 < len(selected) else end
            source_next_t = words[i + 1].t if i + 1 < len(words) else word.t + 0.6
            full_end = min(source_next_t, word.t + 0.6)
            token_end = min(end, next_t, word.t + 0.6)
            if token_end <= word.t:
                raise ShortPlanError("transcript word has no usable duration")
            current.append(_Token(i, word.t, token_end, strip_caption_artifact(word.w)))
            if _END.search(current[-1].w):
                lines.append(_Line(current, window, token_end >= full_end - 1e-6))
                current = []
        if current:
            # Do not pretend a source boundary completes a chopped sentence.
            last = current[-1]
            following = next((w for w in words[last.i + 1:] if strip_caption_artifact(w.w)), None)
            complete = last.e < end and (following is None or ">>" in following.w or following.t - last.e >= 0.8)
            lines.append(_Line(current, window, complete))
    return lines


def has_outcome(text: str) -> bool:
    text = text.replace("\u2019", "'")
    return bool(_OUTCOME.search(text) and not _HYPOTHETICAL.search(text) and not text.rstrip().endswith("?"))


def _snap(line: _Line) -> bool:
    return bool(_SNAP.search(line.text.replace("\u2019", "'"))) and not _PROCEDURE.search(line.text)


def _drop(line: _Line, previous: _Line | None) -> str | None:
    if has_outcome(line.text) or _snap(line):
        return None
    if _ACK.fullmatch(line.text):
        # A yes/no answer is evidence, even when it is just one word.
        return None if previous and previous.text.rstrip().endswith("?") else "acknowledgment"
    if _PROCEDURE.search(line.text):
        return "scheduling or reporting instructions"
    return None


def _ranges(kept: list[_Line], cfg: dict) -> list[Segment]:
    ranges: list[Segment] = []
    audio = cfg.get("verified_audio_silences")
    for line in kept:
        for token in line.words:
            if ranges:
                gap = token.t - ranges[-1].end_s
                adjacent = token.i == previous.i + 1
                dead_air = gap > 0.8 and (audio is None or any(
                    float(a) <= ranges[-1].end_s + 0.05 and float(b) >= token.t - 0.05
                    for a, b in audio))
                if gap <= 0.001 or (adjacent and not dead_air):
                    ranges[-1].end_s = token.e
                else:
                    ranges.append(Segment(token.t, token.e))
            else:
                ranges.append(Segment(token.t, token.e))
            previous = token
    return ranges


def _tighten_middle(lines: list[_Line]) -> tuple[list[_Line], dict[int, str]]:
    """Keep the opening, at most one brief response, and the court's outcome.

    Join pause-split sentence fragments before deciding: a short fragment of a
    long excuse is not a short response. Nothing is moved or cut within a line.
    Once sentencing starts, omit the intervening discussion before the final
    outcome. Preserve the initial sentence's immediately attached credit/fine.
    """
    kept, omitted = [lines[0]], {}
    response_used, sentencing = False, False
    group: list[_Line] = []
    groups = []
    for line in lines[1:-1]:
        group.append(line)
        if _END.search(line.words[-1].w):
            groups.append(group)
            group = []
    if group:
        groups.append(group)
    attached_detail, source_previous = False, lines[0]
    for group in groups:
        text = " ".join(line.text for line in group)
        complete = all(line.complete for line in group) and bool(_END.search(group[-1].words[-1].w))
        duration = group[-1].end - group[0].start
        drop_reason = _drop(group[0], source_previous)
        outcome = complete and has_outcome(text)
        detail = complete and attached_detail and bool(_SENTENCE_DETAIL.search(text))
        brief = (complete and not sentencing and not response_used and
                 duration <= _BRIEF_RESPONSE_S and not _snap(group[0]) and
                 not drop_reason)
        if outcome or detail or brief:
            kept.extend(group)
            if outcome:
                sentencing = True
            elif not detail:
                response_used = True
            attached_detail = outcome or detail
        else:
            attached_detail = False
            reason = drop_reason or (
                "intervening discussion after sentencing" if sentencing else
                "additional or long response/filler")
            omitted.update({line.words[0].i: reason for line in group})
            if not drop_reason and not _snap(group[0]):
                response_used = True  # Do not extract a later fragment of a long excuse.
        source_previous = group[-1]
    kept.append(lines[-1])
    return kept, omitted


def plan_short(case: dict, case_key: str, words: Sequence[Word], cfg: dict | None = None,
               cap_style: dict | None = None, diar: Any = None, tile_map: dict | None = None) -> ShortPlan:
    """Honor locked source beats, or tighten a chronological confrontation."""
    cfg = cfg or {}
    plan = ShortPlan(case_key, case_key, case_key.split(":")[0], tile_map=tile_map or {})
    try:
        selected = case.get("short_segments") or []
        if any(row.get("beat") in ["outcome_teaser", *_THREE_BEATS] for row in selected):
            return _selected_plan(plan, case, words, selected, cfg)
        lines = _lines(case, words)
        outcome = next((i for i in range(len(lines) - 1, -1, -1) if has_outcome(lines[i].text)), None)
        if outcome is None:
            raise ShortPlanError("no explicit outcome in the case window")
        ending = lines[outcome]
        if not ending.complete:
            raise ShortPlanError("outcome line is incomplete at the case boundary")
        plan.anchor = {"kind": "outcome", "t": ending.start, "end_s": ending.end,
                       "note": censor(ending.text)}
        options = []
        maximum = min(59.0, float(cfg.get("max_duration_s", 59.0)))
        for start in range(outcome - 1, -1, -1):
            if lines[start].window != ending.window:
                break
            if not _snap(lines[start]):
                continue
            kept = [lines[start]]
            for line in lines[start + 1:outcome + 1]:
                if line is ending or not _drop(line, kept[-1]):
                    kept.append(line)
            # Preserve the existing opening selection; shorten only its middle.
            opening_duration = sum(s.duration for s in _ranges(kept, cfg))
            kept, _ = _tighten_middle(lines[start:outcome + 1])
            segments = _ranges(kept, cfg)
            duration = sum(s.duration for s in segments)
            if duration <= maximum:
                distance = max(25.0 - opening_duration, 0.0, opening_duration - 40.0)
                options.append((distance, -opening_duration, kept, segments))
        if not options:
            raise ShortPlanError("no complete confrontation-to-outcome exchange fits the 59-second cap")
        _, _, kept, plan.segments = min(options, key=lambda row: row[:2])
        plan.duration_s = sum(s.duration for s in plan.segments)
        plan.body_text = censor(" ".join(line.text for line in kept))
        for index, line in enumerate(kept):
            role = "hook" if index == 0 else "payoff" if line is ending else "context"
            plan.beats.append({"role": role, "start_s": line.start, "end_s": line.end,
                               "text": censor(line.text), "speaker": "unknown", "focus": "duo",
                               "punch_in": False, "audio_accent": None})
        elapsed = 0.0
        for segment in plan.segments:
            for line in kept:
                for token in line.words:
                    if segment.start_s <= token.t < segment.end_s:
                        plan.word_stream.append({"i": token.i, "src_t": token.t,
                                                 "t": elapsed + token.t - segment.start_s,
                                                 "w": censor(token.w), "speaker": "unknown"})
            elapsed += segment.duration
        verify_same_case(plan, case_key, case)
        plan.interior_cuts = verify_continuity(plan, words, case, cfg)
        plan.qc = [{"gate": name, "ok": True} for name in
                   ("outcome_complete", "ends_on_outcome", "confrontation_opening", "chronological",
                    "one_brief_response_max", "duration_cap")]
        plan.notes = ["Outcome selected first; playback stays chronological. No model or montage score.",
                      "At most one complete response of six seconds before sentencing; later discussion omitted."]
        if not 25 <= plan.duration_s <= 40:
            plan.notes.append("Outside the 25-40 second target after middle cuts; opening and complete outcome preserved without padding.")
        plan.ok = True
    except ShortPlanError as exc:
        plan.refusal = str(exc)
    return plan


def _selected_plan(plan: ShortPlan, case: dict, words: Sequence[Word], selected: list[dict],
                   cfg: dict) -> ShortPlan:
    """Render the locked beats verbatim, with no filler or additional cuts."""
    roles = [row.get("beat") for row in selected]
    three_beats = roles in (_THREE_BEATS, _SCENE_BEATS)
    if not three_beats and roles != ["outcome_teaser", "confrontation"]:
        raise ShortPlanError("locked cut requires press, callout, outcome in that order; missing beats are not filled")
    plan.segments = [Segment(float(row["start_s"]), float(row["end_s"])) for row in selected]
    first = plan.segments[0]
    plan.teaser = None if three_beats else {"start_s": first.start_s, "end_s": first.end_s}
    plan.nonlinear = not three_beats
    elapsed = 0.0
    for row, segment in zip(selected, plan.segments):
        kept = [(i, word) for i, word in enumerate(words)
                if segment.start_s <= word.t < segment.end_s and strip_caption_artifact(word.w)]
        text = censor(" ".join(strip_caption_artifact(word.w) for _, word in kept))
        plan.beats.append({"role": row["beat"], "start_s": segment.start_s, "end_s": segment.end_s,
                           "text": text, "speaker": "unknown", "focus": "duo", "punch_in": False,
                           "audio_accent": None})
        plan.word_stream.extend({"i": i, "src_t": word.t, "t": elapsed + word.t - segment.start_s,
                                 "w": censor(strip_caption_artifact(word.w)), "speaker": "unknown"}
                                for i, word in kept)
        elapsed += segment.duration
    plan.duration_s = elapsed
    plan.body_text = " ".join(beat["text"] for beat in plan.beats)
    outcome = plan.beats[-1] if three_beats else plan.beats[0]
    plan.anchor = {"kind": "outcome", "t": outcome["start_s"], "end_s": outcome["end_s"],
                   "note": outcome["text"]}
    plan.interior_cuts = verify_continuity(plan, words, case, cfg)
    plan.qc = [{"gate": gate, "ok": True} for gate in
               (("press_callout_outcome", "argument_preserved", "complete_lines", "same_case", "duration_45_59")
                if three_beats else ("outcome_first", "two_intact_blocks", "complete_lines", "same_case", "duration_cap"))]
    plan.notes = (["Locked scene: grilling and argument, callout, then jail. Target 45-59 seconds.",
                   "Complete dialogue blocks in source order; no sentence-only shortcut or paperwork padding."] if three_beats else
                  ["Operator-selected cut: outcome first, then the earlier callout in source order.",
                   "Exactly two intact blocks; one backward jump, no internal cuts or outcome repeat."])
    if not three_beats and not 25 <= elapsed <= 40:
        plan.notes.append("Outside the 25-40 second target; no padding or chopped lines.")
    plan.ok = True
    return plan


def verify_same_case(plan: ShortPlan, case_key: str, case: dict) -> None:
    if plan.case_key != case_key or plan.source_case_key != case_key:
        raise ShortPlanError("Short belongs to a different case")
    windows = case.get("story_windows") or [[case["start_s"], case["end_s"]]]
    for segment in plan.segments:
        if not any(max(float(a), float(case["start_s"])) <= segment.start_s < segment.end_s <=
                   min(float(b), float(case["end_s"])) for a, b in windows):
            raise ShortPlanError("Short leaves the case window")


def verify_chronology(plan: ShortPlan | dict) -> None:
    data = plan.as_dict() if isinstance(plan, ShortPlan) else plan
    segments = data.get("segments") or []
    if not segments or any(not (math.isfinite(a) and math.isfinite(b) and a < b) for a, b in segments):
        raise ShortPlanError("missing or invalid source segments")
    roles = [beat.get("role") for beat in data.get("beats", [])]
    if any(role in _THREE_BEATS for role in roles):
        if roles not in (_THREE_BEATS, _SCENE_BEATS) or len(segments) != len(roles) or data.get("teaser") or data.get("nonlinear"):
            raise ShortPlanError("locked cut must contain only press, callout, outcome; no teaser")
    if data.get("teaser") or data.get("nonlinear"):
        teaser = data.get("teaser") or {}
        if (len(segments) != 2 or not data.get("nonlinear") or
                [beat.get("role") for beat in data.get("beats", [])] != ["outcome_teaser", "confrontation"] or
                [teaser.get("start_s"), teaser.get("end_s")] != list(segments[0]) or
                segments[1][1] > segments[0][0]):
            raise ShortPlanError("teasers require exactly two distinct blocks: outcome then earlier confrontation")
        return
    if any(b > c + 1e-6 for (_, b), (c, _) in zip(segments, segments[1:])):
        raise ShortPlanError("source segments overlap or reorder dialogue")


def verify_continuity(plan: ShortPlan, words: Sequence[Word], case: dict, cfg: dict | None = None) -> list[dict]:
    """Recompute outcome coverage and every omission from the source, not plan claims."""
    verify_chronology(plan)
    verify_same_case(plan, plan.case_key, case)
    if sum(s.duration for s in plan.segments) > min(59.0, float((cfg or {}).get("max_duration_s", 59.0))):
        raise ShortPlanError("Short exceeds the duration cap")
    lines = _lines(case, words)
    selected = case.get("short_segments") or []
    roles = [row.get("beat") for row in selected]
    three_beats = roles in (_THREE_BEATS, _SCENE_BEATS)
    if plan.nonlinear or three_beats:
        if ((not three_beats and roles != ["outcome_teaser", "confrontation"]) or
                [beat["role"] for beat in plan.beats] != roles or
                [[row["start_s"], row["end_s"]] for row in selected] !=
                [[s.start_s, s.end_s] for s in plan.segments]):
            raise ShortPlanError("locked cut does not match the operator selection")
        windows = []
        for index, segment in enumerate(plan.segments):
            block = [line for line in lines if line.end > segment.start_s and line.start < segment.end_s]
            tail = segment.end_s - block[-1].end if block else float("inf")
            complete_end = (0 <= tail <= 0.25 if three_beats and roles[index] == "outcome"
                            else abs(tail) <= 1e-6)
            if (not block or abs(block[0].start - segment.start_s) > 1e-6 or
                    not complete_end or
                    not all(line.complete for line in block) or not _END.search(block[-1].words[-1].w)):
                raise ShortPlanError("locked cut chops or omits a complete source line")
            text = " ".join(line.text for line in block)
            windows.extend(line.window for line in block)
            if three_beats:
                if any(_PROCEDURE.search(line.text) for line in block):
                    raise ShortPlanError("locked scene contains paperwork or reporting instructions")
                role = roles[index]
                valid = (any(_snap(line) and line.text.rstrip().endswith("?") for line in block) if role == "press" else
                         bool(_CALLOUT.search(text.replace("\u2019", "'"))) if role == "callout" else
                         has_outcome(text) if role == "outcome" else True)
                if not valid:
                    raise ShortPlanError(f"source does not contain the locked {roles[index]} beat")
            elif index == 0 and (not has_outcome(text) or not 2 <= segment.duration <= 5):
                raise ShortPlanError("opening must be a complete 2-5 second outcome")
            elif index == 1 and not any(_snap(line) for line in block):
                raise ShortPlanError("second block must contain the earlier confrontation")
        if len(set(windows)) != 1:
            raise ShortPlanError("Short crosses separate case appearances")
        if three_beats and sum(s.duration for s in plan.segments) < 45.0:
            raise ShortPlanError("locked scene is too short; expand the grilling and argument to 45-59 seconds")
        return [{"ok": True, "reason": "locked source beats; intervening material omitted",
                 "from_s": a.end_s, "to_s": b.start_s} for a, b in zip(plan.segments, plan.segments[1:])]
    ending = next((line for line in reversed(lines) if has_outcome(line.text)), None)
    covered = lambda token: any(s.start_s <= token.t + 1e-6 and s.end_s >= token.e - 1e-6 for s in plan.segments)
    if ending is None or not ending.complete or not all(covered(token) for token in ending.words):
        raise ShortPlanError("in-window outcome omitted or incomplete")
    if abs(plan.segments[-1].end_s - ending.end) > 1e-6:
        raise ShortPlanError("Short must end on the complete outcome")
    opening = next((line for line in lines if abs(line.start - plan.segments[0].start_s) < 1e-6), None)
    if opening is None or not _snap(opening):
        raise ShortPlanError("Short must start on a complete confrontation line")
    if opening.window != ending.window:
        raise ShortPlanError("Short crosses separate case appearances")
    exchange = [line for line in lines if line.window == ending.window and
                opening.start <= line.start <= ending.start]
    required, omitted = _tighten_middle(exchange)
    required_ids = {line.words[0].i for line in required}
    cuts = []
    for line in exchange:
        kept = [covered(token) for token in line.words]
        intersects = any(s.start_s < token.e and s.end_s > token.t
                         for s in plan.segments for token in line.words)
        if intersects and not all(kept):
            raise ShortPlanError("cut chops a line")
        if line.words[0].i in required_ids:
            if not all(kept):
                raise ShortPlanError("required opening, brief response or outcome detail omitted")
        elif intersects:
            raise ShortPlanError("middle contains extra or long response/filler")
        else:
            cuts.append({"start_s": line.start, "end_s": line.end, "ok": True,
                         "reason": omitted[line.words[0].i], "text": censor(line.text)})
    return cuts


def caption_hard_breaks(plan: ShortPlan, stream: Sequence[dict]) -> set[int]:
    hard, elapsed = set(), 0.0
    for segment in plan.segments[:-1]:
        elapsed += segment.duration
        index = next((i for i, word in enumerate(stream) if word["t"] >= elapsed - 1e-6), None)
        if index is not None:
            hard.add(index)
    return hard


def describe(plan: ShortPlan) -> str:
    lines = [f"{RULESET} {plan.case_key}: {'OK' if plan.ok else 'REFUSED'}",
             plan.refusal or (f"{plan.duration_s:.2f}s; outcome first, then earlier callout (two blocks)"
                              if plan.nonlinear else f"{plan.duration_s:.2f}s; chronological confrontation through outcome")]
    lines.extend(f"{b['start_s']:.3f}-{b['end_s']:.3f} {b['role']}: {b['text']}" for b in plan.beats)
    return "\n".join(lines + plan.notes) + "\n"


def packaging_evidence(case: dict, words: Sequence[Word]) -> dict:
    """Small transcript-only review context; never call a production model."""
    lines = _lines(case, words)
    confrontation = [line for line in lines if _snap(line)]
    at = float(case.get("hook_start_s", case["start_s"]))
    hook = min(confrontation or lines, key=lambda line: abs(line.start - at), default=None)
    requested = str(case.get("hook_quote") or case.get("hook_line") or "").strip()
    quote_status = "source_selected"
    if requested:
        def normalized(text: str) -> str:
            return " ".join(re.findall(r"[a-z0-9]+", censor(text).lower().replace("\u2019", "'")))
        wanted = normalized(requested)
        exact = [line for line in lines if wanted and normalized(line.text) == wanted]
        if exact:
            hook = min(exact, key=lambda line: abs(line.start - at))
            quote_status = "exact"
        else:
            matches = [(SequenceMatcher(None, wanted, normalized(line.text)).ratio(), line)
                       for line in lines] if wanted else []
            match = max(matches, key=lambda row: (row[0], -abs(row[1].start - at)), default=None)
            hook = match[1] if match and match[0] >= 0.65 else None
            quote_status = "snapped_to_transcript" if hook else "unknown"
    outcome = next((line for line in reversed(lines) if has_outcome(line.text) and line.complete), None)
    quote = censor(hook.text) if hook else "UNKNOWN"
    summary = (f'The court states: "{censor(outcome.text)}"' if outcome else
               "The supplied case transcript does not establish a sentencing outcome.")
    return {
        "packaging_mode": "transcript_only",
        "hook_line": quote, "hook_verified": hook is not None,
        "quote_status": quote_status,
        "summary": summary,
        "longform_title": "Court hearing — review copy", "short_title": "Court hearing — review copy",
        "thumbnail_quote": quote, "thumbnail_quote_yellow": "",
        "packaging_pairs": [],
        "transcript_evidence": [
            {"start_s": line.start, "end_s": line.end, "quote": censor(line.text)}
            for line in (hook, outcome) if line is not None
        ],
    }
