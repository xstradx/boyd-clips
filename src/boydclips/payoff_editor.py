"""THE Short editor (spec/SPEC.md §4, rewritten 2026-09-28): built AROUND the banger.

    "Boyd grilling him, keep the argument, end on the jail sentence"
    No set length: "if it fits it fits but you dont have to force it to a
    certain length" (Nathan 2026-09-28). The only ceiling is YouTube's
    3-minute Shorts limit (short_validator.MAX_S).

A picked case carries case["banger"] = {start_s, end_s, score, flavour, why,
exchange[], start_quote, end_quote} from src/boydclips/banger_finder.py.
`plan_short` builds the cut from it:

  * the OPENER is where Boyd starts the exchange - the banger's start quote,
    or (grilling flavours) the nearest earlier Boyd press line ("so why
    didn't you report?") within `opener_lookback_s`; it must be Boyd's line
    when speakers are known;
  * the ENDING is the catch (visible foolery), the consequence line
    (consequence on camera: "place the handcuffs on him") or, for the other
    flavours, the first jail/sentence line after the exchange ("eight months
    in the Bexar County Jail") - falling back to the banger's end quote;
  * the Short is ONE continuous stretch from the opener through the ending
    (research/rival_shorts/REPORT.md: 18/25 winning Shorts have no cut).
    Only what a viewer would skip is cut: paperwork, a dead stretch over
    dead_air_s, and - when the whole stretch runs past the Shorts limit - the
    second exchange between the banger and a later ending, in one cut;
  * lines are cut whole; natural pauses stay. One reordering only: the brain
    edit's hook line or verified continuous exchange may play first as a cold open,
    then the story in order (Nathan 2026-09-29: "all of the shorts need a
    really strong hook or people instantly swipe away").

The previous editor (PAYOFF_FIRST_V1: opener + one <=6 s reply + sentence,
aimed at 25-40 s; median 16.2 s over 89 accepted cases) is kept below as
`plan_payoff_first` for historical manifests and is unreachable by default.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
import math
from pathlib import Path
import re
from typing import Any, Sequence

from .censor import censor
from .render import Segment, strip_caption_artifact
from .short_validator import MAX_S, MIN_S
from .transcribe import Word

RULESET = "BANGER_SHORT_V1"
PAYOFF_RULESET = "PAYOFF_FIRST_V1"
_END = re.compile(r'[.!?]["\u201d\u2019\']*$')
# A spoken time ("eight months", "18 years", "twenty-four days").
_TIME = (r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|"
         r"eighteen|twenty|thirty|forty|fifty|sixty|ninety)(?:[- ]\w+)? (?:months?|years?|days?)")
_OUTCOME = re.compile(
    r"\b(?:sentenc(?:e|ed|ing)|revok(?:e|ed|ing)|sending you|" + _TIME + "|"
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
    probability: float | None = None
    aligned: bool | None = None


@dataclass
class _Line:
    words: list[_Token]
    window: int
    complete: bool = True
    forced_end: bool = False      # ends at a requested cut point (case["cut_breaks"]), so it ends a thought
    reviewed_start: bool = False  # starts at a reviewed word (case["line_starts"]): exempt from the mid-sentence guard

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
    banger: dict | None = None
    speakers_method: str = "none"
    omissions: list[dict] = field(default_factory=list)
    # The story the Short tells: the question its hook plants, its hook line and
    # its payoff line, plus any selected verified visual observations. Packaging
    # sells this story; final visual review also receives its evidenced actions.
    story: dict = field(default_factory=dict)
    # The hook played first, out of source order (the one reordering allowed):
    # {start_s, end_s, n_segments, repeated, text}; {} when the Short plays in order.
    cold_open: dict = field(default_factory=dict)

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


def _cut_breaks(case: dict, words: Sequence[Word]) -> set[int]:
    """Surgical cut points from a repair (`boyd repair-short --break-at T`, Nathan 2026-10-05: "cuts should be
    surgical"): for each requested source second, the word being said there (the last word that starts at least
    0.15 s before it, within 2 s) ends its line, so the edit can stop exactly there."""
    out: set[int] = set()
    for t in case.get("cut_breaks") or []:
        before = [i for i, w in enumerate(words) if float(t) - 2.0 <= w.t <= float(t) - 0.15]
        if before:
            k = max(before)
            # A break one or two words short of the sentence's end would leave a fragment line ("charge.")
            # that the ending checks then trim, taking the sentence with it (burrito repair run 3,
            # 2026-10-07: --break-at 12385.96 landed on "the" in "...proceed with the charge."). Within
            # 1 s the break moves to the sentence end instead.
            if not (_END.search(words[k].w) or getattr(words[k], "sent_end", False)):
                for j in range(k + 1, min(k + 3, len(words))):
                    if words[j].t - float(t) > 1.0:
                        break
                    if _END.search(words[j].w) or getattr(words[j], "sent_end", False):
                        k = j
                        break
            out.add(k)
    return out


def _lines(case: dict, words: Sequence[Word]) -> list[_Line]:
    lo, hi = float(case["start_s"]), float(case["end_s"])
    windows = case.get("story_windows") or [[lo, hi]]
    lines: list[_Line] = []
    break_after = _cut_breaks(case, words)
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
                # two caption words stamped at the same instant (h0UH9b8ymco:6582
                # crashed here): give the first a sliver instead of refusing the case
                token_end = min(end, word.t + 0.02)
            current.append(_Token(i, word.t, token_end, strip_caption_artifact(word.w),
                                  getattr(word,"probability",None),getattr(word,"aligned",None)))
            if i in break_after and not _END.search(current[-1].w):
                lines.append(_Line(current, window, True, True))
                current = []
                continue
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


def plan_payoff_first(case: dict, case_key: str, words: Sequence[Word], cfg: dict | None = None,
                      cap_style: dict | None = None, diar: Any = None, tile_map: dict | None = None) -> ShortPlan:
    """HISTORICAL (PAYOFF_FIRST_V1, unreachable by default): honor locked
    source beats, or tighten a chronological confrontation to 25-40 s."""
    cfg = cfg or {}
    plan = ShortPlan(case_key, case_key, case_key.split(":")[0], tile_map=tile_map or {},
                     ruleset=PAYOFF_RULESET)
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
        maximum = min(MAX_S, float(cfg.get("max_duration_s", MAX_S)))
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
            raise ShortPlanError("no complete confrontation-to-outcome exchange fits the Shorts cap")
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
               (("press_callout_outcome", "argument_preserved", "complete_lines", "same_case", "duration_cap")
                if three_beats else ("outcome_first", "two_intact_blocks", "complete_lines", "same_case", "duration_cap"))]
    plan.notes = (["Locked scene: grilling and argument, callout, then jail.",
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
    """Recompute the cut from the source, not from the plan's claims."""
    if plan.ruleset == RULESET:
        return verify_banger(plan, words, case, cfg)
    return _verify_payoff_first(plan, words, case, cfg)


def _verify_payoff_first(plan: ShortPlan, words: Sequence[Word], case: dict, cfg: dict | None = None) -> list[dict]:
    """Recompute outcome coverage and every omission from the source, not plan claims."""
    verify_chronology(plan)
    verify_same_case(plan, plan.case_key, case)
    if sum(s.duration for s in plan.segments) > min(MAX_S, float((cfg or {}).get("max_duration_s", MAX_S))):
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


def caption_hard_breaks(plan: ShortPlan, stream: Sequence[dict], cfg: dict | None = None,
                        words: Sequence[Word] | None = None) -> set[int]:
    """STREAM POSITIONS a card may never run across: where the picture really
    cuts, and - with the audio measured (cfg verified_audio_silences) - after
    every pause of pause_break_s or longer as it plays. A zero-gap split -
    made so a punch-in covers exactly one line - is not a cut."""
    def index_of(at: float) -> int | None:
        index = next((i for i, word in enumerate(stream) if word["t"] >= at - 1e-3), None)
        return index if index is not None and index > 0 else None

    hard, elapsed = set(), 0.0
    for prev, segment in zip(plan.segments, plan.segments[1:]):
        elapsed += prev.duration
        if abs(segment.start_s - prev.end_s) > 1e-3 and (k := index_of(elapsed)) is not None:
            hard.add(k)
    # a caption turn marker is a new speaker even when the attribution missed
    # it (bHAuH5U4NYI:8338: "HERE TODAY ALL" put the defendant's first word on
    # Boyd's card)
    if words is not None:
        hard |= {k for k, w in enumerate(stream) if k > 0 and ">>" in str(words[w["i"]].w)}
    c = {**BANGER_DEFAULTS, **(cfg or {})}
    sil = _silences(c)
    if sil is not None:
        pauses = sorted({k for a, b in _output_pauses(plan.segments, sil)
                         if b - a >= float(c["pause_break_s"]) - 1e-9 and (k := index_of(b)) is not None} - hard)
        # A pause ends a card, but never so that one word is left alone between it and the
        # next real boundary (a cut, a speaker change, another pause): with one-word cards
        # forbidden that word still shipped as "TIMING." / "COURT" / "THREE" (burrito and
        # games Shorts, 2026-10-07). Such a pause is read through by the card instead.
        turns = {k for k in range(1, len(stream)) if stream[k].get("speaker") != stream[k - 1].get("speaker")}
        kept: set[int] = set()
        for k in pauses:
            fixed = hard | turns | kept | {0, len(stream)} | {p for p in pauses if p > k}
            left = max(x for x in fixed if x < k)
            right = min(x for x in fixed if x > k)
            if k - left > 1 and right - k > 1:
                kept.add(k)
        hard |= kept
    return hard


def speech_end_s(plan: ShortPlan, cfg: dict | None = None) -> float:
    """Output second where the last word's SOUND stops (the measured silence
    the Short ends in starts there); the plan's end without measured audio."""
    total = sum(s.duration for s in plan.segments)
    sil = _silences({**BANGER_DEFAULTS, **(cfg or {})})
    pauses = _output_pauses(plan.segments, sil) if sil is not None else []
    return pauses[-1][0] if pauses and pauses[-1][1] >= total - 1e-3 else total


def describe(plan: ShortPlan) -> str:
    if plan.ruleset == RULESET:
        anchor = ((f"case file's {plan.banger.get('case_file_item')}"
                   if (plan.banger or {}).get("source") == "case_file" else "banger"))
        head = plan.refusal or (f"{plan.duration_s:.2f}s around the {anchor} "
                                f"({(plan.banger or {}).get('flavour', '?')}); "
                                + ("cold open on the hook, then " if plan.cold_open else "")
                                + "chronological, "
                                f"{len(plan.interior_cuts)} interior cut(s)")
    else:
        head = plan.refusal or (f"{plan.duration_s:.2f}s; outcome first, then earlier callout (two blocks)"
                                if plan.nonlinear else f"{plan.duration_s:.2f}s; chronological confrontation through outcome")
    lines = [f"{plan.ruleset} {plan.case_key}: {'OK' if plan.ok else 'REFUSED'}", head]
    lines.extend(f"{b['start_s']:.3f}-{b['end_s']:.3f} {b['role']}"
                 f"{' [' + str(b.get('speaker')) + ']' if b.get('speaker') else ''}"
                 f"{' *KEY*' if b.get('key') else ''}: {b['text']}" for b in plan.beats)
    lines.extend(f"  omitted {o['start_s']:.2f}-{o['end_s']:.2f} ({o['reason']}): {o['text']}"
                 for o in plan.omissions)
    return "\n".join(lines + plan.notes) + "\n"


_FILLERS = frozenset({"um", "uh", "uhm", "umm", "er", "erm", "ah", "hmm", "mm", "mhm"})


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
            # Fillers are dropped on both sides: the finder's quote can keep an "um" that the
            # re-listened transcript leaves out (TI8CT3gNQhk:6771 "um so you just went to the",
            # 2026-10-12), which failed the exact match and scored under 0.65 fuzzy.
            toks = re.findall(r"[a-z0-9]+", censor(text).lower().replace("\u2019", "'"))
            return " ".join(t for t in toks if t not in _FILLERS)
        wanted = normalized(requested).split()
        # The quote is matched on the token stream, not against whole lines:
        # the finder's start quote is 4-8 words that may sit inside a line or
        # run across two.
        flat = [(line, tok) for line in lines for tok in normalized(line.text).split()]
        toks = [tok for _, tok in flat]
        exact = [flat[i][0] for i in range(len(toks) - len(wanted) + 1)
                 if wanted and toks[i:i + len(wanted)] == wanted]
        if exact:
            hook = min(exact, key=lambda line: abs(line.start - at))
            quote_status = "exact"
        else:
            matches = [(SequenceMatcher(None, " ".join(wanted), normalized(line.text)).ratio(), line)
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


# ======================================================================
# THE BANGER EDITOR (BANGER_SHORT_V1) - the one live Short editor.

_JAIL = re.compile(
    r"\b(?:" + _TIME + r"|(?:county |state )?(?:jail|prison)|isf|sending you (?:to|back))\b", re.I)
_CONSEQUENCE = re.compile(
    r"\b(?:handcuffs?|cuff (?:him|her)|(?:in|into) custody|take (?:him|her) (?:into custody|back|in)|"
    r"remand(?:ed)?|under arrest|revok(?:e|ed|ing) (?:his|her|your) bond|bond (?:is )?revoked)\b", re.I)
# A sentencing line is the court imposing it ("I'm going to send you to eight
# months", "I sentence you to ..."), not a number said in passing ("27 days."
# of time served was picked as Moore's ending before this existed).
_SENTENCING = re.compile(
    r"\b(?:sentenc\w*|send(?:ing)? you|give you|revok\w*|commit(?:ting)? you|assess\w*|"
    r"going to (?:give|send|put)|put you (?:in|on)|you(?:'re| are) going to)\b", re.I)
_LEAD_FILLER = re.compile(r"^(?:all|right|okay|ok|alright|um+|uh+|well|now)[,.!?]*$", re.I)
# "because" is not a filler: trimming it left "And so because of you and your mother" as "of you and
# your mother", a mid-sentence entry (target repair, 2026-10-07); the trim now stops at it.
_CUT_LEAD = re.compile(r"^(?:all|right|okay|ok|alright|um+|uh+|well|now|and|so|but|or|then|like)[,.!?]*$", re.I)
# Nathan 2026-10-14: "Allow any speaker's strongest clear opening".
# The brain picks the source-backed line; hook_problem still refuses missing
# speaker evidence, filler and paperwork instead of imposing Boyd first.
_PAPERWORK = re.compile(
    r"\b(?:state your name|for the record|raise your right hand|solemnly swear|cause number|"
    r"(?:we(?:'re| are)|here) on (?:a|the) motion|good (?:morning|afternoon))\b", re.I)
HOOK_S = 3.0
MAX_BRIEF_LINES = 320
_LABEL = re.compile(r"^\s*(?:boyd|judge(?: boyd)?|defendant|attorney|def|court)\s*:\s*", re.I)
_BOYD = "boyd"
_CATCH_FLAVOURS = {"visible_foolery"}
_CONSEQUENCE_FLAVOURS = {"consequence_on_camera"}

BANGER_DEFAULTS: dict[str, Any] = {
    "max_duration_s": MAX_S,       # YouTube's Shorts ceiling; there is no target length
    "opener_lookback_s": 60.0,     # how far before the banger Boyd's press line may open the Short
    "story_lookback_s": 900.0,     # how far back the brain sees: the catch that earns the payoff
    "story_lookahead_s": 1800.0,   # how far forward: the ruling can come many minutes later
    "outcome_lookahead_s": 240.0,  # how far after the exchange the jail line may be fetched from
    "consequence_tail_s": 10.0,    # consequence on camera: keep it landing (the cuffs go on)
    "opener_turn_s": 6.0,          # the opener keeps the rest of Boyd's turn up to this long
    # Natural pauses stay (the winning Shorts keep them); only a genuinely
    # dead stretch longer than this is cut - and that cut is a join like any
    # other (join_out_s / join_in_s below).
    "dead_air_s": 2.5,
    # Sound with no transcript words longer than this is cut like dead air:
    # speech the English captions cannot follow - a defendant answering the
    # interpreter in Spanish, crosstalk (Nathan 2026-09-29 on h0UH9b8ymco:2000:
    # "cut where the defendant is talking in spanish to the translator").
    "wordless_s": 1.5,
    # CUT CRAFT (spec/REVERSE_EDIT.md "Cut craft decisions"; live values in
    # config/pipeline.yaml output.short.banger). Pads from the edges of the
    # measured silence: an end sits join_out_s after the silence starts, a
    # start join_in_s before it ends, never past the middle of the silence
    # (the other half belongs to the neighbouring, omitted sound).
    "head_pad_s": 0.05,            # the Short's first frame, before the first sound
    "join_out_s": 0.14,            # interior cut: after the kept line's sound stops
    "join_in_s": 0.11,             # interior cut: before the next kept line's sound
    "final_tail_s": 0.25,          # the last word rings out before the end card
    # Measured audio (2026-09-28): faster-whisper word times ran up to 2 s
    # early on the crowbar Short, so every cut edge is put in a MEASURED
    # silence (render.detect_silences at silence_db, >= min_silence_s long).
    "silence_db": -45.0,
    "min_silence_s": 0.06,
    "snap_s": 0.6,                 # how far past a voiced edge the silence it belongs in may be
    "pause_break_s": 0.35,         # a measured pause this long ends a caption card
    "max_punch_ins": 3,
    "punch_min_spacing_s": 3.0,
}


def _ntok(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", str(text).lower().replace("’", "'"))


def _word_end(words: Sequence[Word], i: int) -> float:
    """A word's end: the aligned end when the word carries one, else the next
    word's start capped at 0.6 s."""
    w = words[i]
    e = getattr(w, "e", None)
    if e is not None and float(e) > float(w.t):
        return float(e)
    nxt = words[i + 1].t if i + 1 < len(words) else w.t + 0.6
    return float(min(nxt, w.t + 0.6)) if nxt > w.t else float(w.t + 0.05)


def _line_starts(case: dict, words: Sequence[Word]) -> dict[int, dict]:
    """Reviewed line starts (case_overrides.json "line_starts": [[source_s, reason], ...]): the first word at
    or after each time (within 1 s) starts a line, and the words of that line before it are dropped. Nathan
    2026-10-08, burrito: open exactly on "You pick up", not "he says that you pick up" (a --break-at could
    only stop the PREVIOUS line, at "and")."""
    out: dict[int, dict] = {}
    for row in case.get("line_starts") or []:
        t, reason = float(row[0]), str(row[1] if len(row) > 1 else "")
        k = next((i for i, w in enumerate(words) if float(w.t) >= t - 0.05), None)
        if k is not None and float(words[k].t) - t <= 1.0:
            out[k] = {"t": t, "reason": reason}
    return out


def _banger_lines(case: dict, words: Sequence[Word], speakers: dict | None = None) -> list[_Line]:
    """Lines of the case window: broken at '>>', at pauses >= 0.8 s, at a
    sentence end, and - when speakers are known - wherever the speaker
    changes (auto-captions often run two people into one line)."""
    lo, hi = float(case["start_s"]), float(case["end_s"])
    windows = case.get("story_windows") or [[lo, hi]]
    if any(not math.isfinite(w.t) for w in words) or any(a.t > b.t + 1e-9 for a, b in zip(words, words[1:])):
        raise ShortPlanError("transcript timestamps must be finite and chronological")
    lines: list[_Line] = []
    applied: list[dict] = []
    for window, (start, end) in enumerate(windows):
        start, end = max(lo, float(start)), min(hi, float(end))
        selected = [(i, w) for i, w in enumerate(words) if start <= w.t < end and strip_caption_artifact(w.w)]
        current: list[_Token] = []
        prev_spk = None
        breaks = _cut_breaks(case, words)
        starts = _line_starts(case, words)
        for i, word in selected:
            spk = (speakers or {}).get(i)
            if i in starts:
                # a reviewed start: the words of this line before it are dropped and the line starts here
                applied.append({"source_s": starts[i]["t"], "word": strip_caption_artifact(word.w),
                                "dropped": " ".join(t.w for t in current), "reason": starts[i]["reason"]})
                current = []
            if current:
                gap = word.t - current[-1].e
                changed = bool(spk and prev_spk and spk != prev_spk and "unknown" not in (spk, prev_spk))
                # a run-on caption line (no punctuation) also breaks at a real
                # pause once it is long, so the cut can take a phrase, not 15 s
                folded = current[-1].e - current[-1].t >= 0.8          # a pause the aligner folded into the word
                long_pause = (gap >= 0.4 or folded) and current[-1].e - current[0].t >= 5.0
                if ">>" in word.w or gap >= 0.8 or changed or long_pause:
                    lines.append(_Line(current, window, True))
                    current = []
            e = min(_word_end(words, i), end)
            if e <= word.t:
                e = word.t + 0.05
            current.append(_Token(i, float(word.t), float(e), strip_caption_artifact(word.w),
                                  getattr(word,"probability",None),getattr(word,"aligned",None)))
            if spk and spk != "unknown":
                prev_spk = spk
            # a sentence end in the caption text, or one the aligner heard
            # (short_align.AWord.sent_end) - many auto-captions carry no punctuation
            if _END.search(current[-1].w) or getattr(word, "sent_end", False):
                lines.append(_Line(current, window, True))
                current = []
            elif i in breaks:                      # a requested cut point ends the thought here
                lines.append(_Line(current, window, True, True))
                current = []
        if current:
            lines.append(_Line(current, window, current[-1].e < end))
        for line in lines:
            if line.words and line.words[0].i in starts:
                line.reviewed_start = True
    if case.get("line_starts"):
        case["_line_starts_applied"] = applied
    return lines


def _line_speaker(line: _Line, speakers: dict | None) -> str:
    if not speakers:
        return "unknown"
    labels = [speakers.get(t.i, "unknown") for t in line.words]
    known = [x for x in labels if x != "unknown"]
    if not known:
        return "unknown"
    top = max(set(known), key=known.count)
    return top if known.count(top) >= 0.5 * len(labels) else "unknown"


def _find_quote(quote: str, lines: list[_Line], near_t: float, radius: float,
                last: bool = False) -> tuple[int, int] | None:
    """(line, token) where `quote` starts (or ends, with last=True) in the
    lines, searched within `radius` seconds of `near_t`; None below a 0.6
    token-sequence match."""
    q = _ntok(_LABEL.sub("", quote))
    if len(q) < 2:
        return None
    flat = [(li, ti, n) for li, line in enumerate(lines) for ti, tok in enumerate(line.words) for n in _ntok(tok.w)]
    best = None
    for k in range(0, max(0, len(flat) - len(q)) + 1):
        li, ti, _n = flat[k]
        t = lines[li].words[ti].t
        if abs(t - near_t) > radius:
            continue
        score = SequenceMatcher(None, q, [x[2] for x in flat[k:k + len(q)]]).ratio()
        if best is None or score > best[0] + 1e-9 or (abs(score - best[0]) <= 1e-9 and abs(t - near_t) < best[2]):
            best = (score, k, abs(t - near_t))
    if best is None or best[0] < 0.6:
        return None
    k = min(best[1] + (len(q) - 1 if last else 0), len(flat) - 1)
    return flat[k][0], flat[k][1]


def _split_before(lines: list[_Line], line: _Line, ti: int) -> _Line:
    """Split `line` before its token ti (in place); return the line that now
    starts at that token."""
    if ti <= 0:
        return line
    k = next(n for n, x in enumerate(lines) if x is line)
    head, tail = _Line(line.words[:ti], line.window, True), _Line(line.words[ti:], line.window, line.complete)
    lines[k:k + 1] = [head, tail]
    return tail


def _split_after(lines: list[_Line], line: _Line, ti: int) -> _Line:
    """Split `line` after its token ti; return the line that ends there."""
    if ti >= len(line.words) - 1:
        return line
    k = next(n for n, x in enumerate(lines) if x is line)
    head, tail = _Line(line.words[:ti + 1], line.window, True), _Line(line.words[ti + 1:], line.window, line.complete)
    lines[k:k + 1] = [head, tail]
    return head


def _silences(cfg: dict) -> list[tuple[float, float]] | None:
    """The measured silences (source seconds) long enough to cut in, sorted,
    two spans split by a click (< 20 ms of sound) read as one; None when the
    audio was not measured (transcript-only planning)."""
    audio = cfg.get("verified_audio_silences")
    if audio is None:
        return None
    spans: list[tuple[float, float]] = []
    for a, b in sorted((float(a), float(b)) for a, b in audio):
        if spans and a - spans[-1][1] < 0.02:
            spans[-1] = (spans[-1][0], max(b, spans[-1][1]))
        else:
            spans.append((a, b))
    floor = float(cfg.get("min_silence_s", BANGER_DEFAULTS["min_silence_s"]))
    return [s for s in spans if s[1] - s[0] >= floor - 1e-9]


def _silence_at(sil: list[tuple[float, float]], t: float) -> tuple[float, float] | None:
    k = bisect_right(sil, (t, math.inf)) - 1
    return sil[k] if k >= 0 and sil[k][1] >= t else None


def _silences_after(sil: list[tuple[float, float]], t: float, reach: float) -> list[tuple[float, float]]:
    k = bisect_right(sil, (t, math.inf))
    out = []
    while k < len(sil) and sil[k][0] <= t + reach:
        out.append(sil[k])
        k += 1
    return out


def _start_span(sil: list[tuple[float, float]], t: float, reach: float) -> tuple[float, float] | None:
    """The silence a line starting at transcript time t really starts after:
    the one t is in, else the next within `reach` (stepping over a consonant
    release shorter than 0.12 s) - the previous word still ringing; None in
    continuous speech."""
    span = _silence_at(sil, t)
    if span:
        return span
    ahead = _silences_after(sil, t, reach)
    k = 0
    while k + 1 < len(ahead) and ahead[k + 1][0] - ahead[k][1] < 0.12:
        k += 1
    return ahead[k] if ahead else None


FINAL_PAUSE_S = 0.35   # a pause this long ends the Short's last word
FINAL_REACH_S = 1.5    # how far past the transcript's word end the real end may be


def _fit_to_audio(segs: list[Segment], sil: list[tuple[float, float]], cfg: dict) -> list[Segment]:
    """Every real cut edge moved into a measured silence, and every measured
    pause longer than dead_air_s cut out, leaving a join like any other.

    An edge already in silence is pulled to the sound (start: join_in_s
    before it, head_pad_s for the Short's first frame; end: join_out_s after
    it, final_tail_s for the last), never past the middle of the silence: a
    short gap in running speech is shared with the omitted sound on its other
    side. An edge in sound is where the transcript put a word boundary the
    audio does not have - the omitted line's last word, or the kept line's,
    still ringing - so it moves FORWARD to the next silence within snap_s
    (_start_span). With no silence in reach the speech is continuous and the
    transcript boundary stands. A zero-gap split is not a cut and is not moved."""
    j_in, j_out = float(cfg["join_in_s"]), float(cfg["join_out_s"])
    dead, reach = float(cfg["dead_air_s"]), float(cfg["snap_s"])
    out: list[Segment] = []
    for n, seg in enumerate(segs):
        s, e = seg.start_s, seg.end_s
        if not (n and abs(segs[n - 1].end_s - s) <= 1e-3):
            span = _start_span(sil, s, reach)
            if span:
                pad = float(cfg["head_pad_s"]) if n == 0 else j_in
                s = max(span[1] - pad, (span[0] + span[1]) / 2.0 if n else span[0])
        last = n + 1 == len(segs)
        if last or abs(segs[n + 1].start_s - e) > 1e-3:
            span = _silence_at(sil, e) or next(iter(_silences_after(sil, e, reach)), None)
            if last and span and span[1] - span[0] < FINAL_PAUSE_S:
                # The Short's last word ends in a real pause, not a breath inside a drawn-out word:
                # QfKjHJ1A4KM:8182 (2026-10-05) ended in a 0.25 s dip and cut "Texas" off, because the
                # transcript put the word's end a second early.
                span = next((x for x in [span] + _silences_after(sil, span[1], FINAL_REACH_S)
                             if x[1] - x[0] >= FINAL_PAUSE_S), span)
            if span:
                e = (min(span[0] + float(cfg["final_tail_s"]), span[1]) if last
                     else min(span[0] + j_out, (span[0] + span[1]) / 2.0))
        if e - s > 0.05:
            out.append(Segment(s, e))
    merged: list[Segment] = []
    for seg in out:                       # a moved end that reaches the next start: the audio is continuous
        if merged and seg.start_s <= merged[-1].end_s + 1e-3:
            merged[-1].end_s = max(merged[-1].end_s, seg.end_s)
        else:
            merged.append(seg)
    carved: list[Segment] = []
    for seg in merged:
        cur = seg.start_s
        for a, b in sil[bisect_right(sil, (seg.start_s, math.inf)):bisect_right(sil, (seg.end_s, math.inf))]:
            if b - a > dead and cur < a and b < seg.end_s:
                carved.append(Segment(cur, a + j_out))
                cur = b - j_in
        carved.append(Segment(cur, seg.end_s))
    return carved


def _output_pauses(segs: Sequence[Segment], sil: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The measured silences as they PLAY (output seconds): each clipped to the
    segments, joined across a cut where one piece ends and the next begins."""
    out: list[tuple[float, float]] = []
    elapsed = 0.0
    for seg in segs:
        for a, b in sil:
            a, b = max(a, seg.start_s), min(b, seg.end_s)
            if b > a:
                oa, ob = elapsed + a - seg.start_s, elapsed + b - seg.start_s
                if out and oa <= out[-1][1] + 1e-3:
                    out[-1] = (out[-1][0], ob)
                else:
                    out.append((oa, ob))
        elapsed += seg.duration
    return out


def _segments_for(kept: list[_Line], words: Sequence[Word], cfg: dict) -> list[Segment]:
    """Source ranges for the kept lines: one range per run of consecutive
    source words, a lead before each run's first word (never into the
    previous, omitted word) and a tail after its last (never into the next,
    omitted word). With the audio measured, the edges and the dead air come
    from it (_fit_to_audio); without it, a word gap over dead_air_s is cut
    like any other join."""
    toks = sorted((t for line in kept for t in line.words), key=lambda t: t.i)
    if not toks:
        return []
    dead = float(cfg["dead_air_s"])
    j_in, j_out = float(cfg["join_in_s"]), float(cfg["join_out_s"])
    sil = _silences(cfg)

    def spoken(j: int) -> bool:
        return bool(strip_caption_artifact(words[j].w))

    def prev_end(i: int) -> float:
        j = i - 1
        while j >= 0 and not spoken(j):
            j -= 1
        return _word_end(words, j) if j >= 0 else -1e9

    def next_start(i: int) -> float:
        j = i + 1
        while j < len(words) and not spoken(j):
            j += 1
        return float(words[j].t) if j < len(words) else 1e9

    segs: list[Segment] = []
    prev = None
    for tok in toks:
        if prev is not None:
            adjacent = all(not spoken(j) for j in range(prev.i + 1, tok.i))
            if adjacent and tok.t - prev.e < (float(cfg["wordless_s"]) if sil is not None else dead):
                segs[-1].end_s = max(segs[-1].end_s, tok.e)
                prev = tok
                continue
            if adjacent:
                segs[-1].end_s = prev.e + j_out
                segs.append(Segment(max(tok.t - j_in, segs[-1].end_s), tok.e))
                prev = tok
                continue
            segs[-1].end_s = min(prev.e + j_out, max(prev.e, next_start(prev.i) - 0.02))
        lead = j_in if segs else float(cfg["head_pad_s"])
        start = max(tok.t - lead, min(tok.t, prev_end(tok.i) + 0.02))
        segs.append(Segment(max(0.0, start), tok.e))
        prev = tok
    segs[-1].end_s = min(prev.e + float(cfg["final_tail_s"]), max(prev.e, next_start(prev.i) - 0.02))
    return segs if sil is None else _fit_to_audio(segs, sil, cfg)


def _duration(kept: list[_Line], words: Sequence[Word], cfg: dict) -> float:
    return sum(s.duration for s in _segments_for(kept, words, cfg))


# v20: lines outside the aligned region are offered (not "mumbled"); the prompt
# says the story may start before the hook and a question the cold-open hook
# answers may end the Short (Of3WRJrWw0U:6925 re-run: the brain dropped the
# catch believing it would become the opening).
# v21: the brain cuts from the CASE FILE (tools/package_case.py CASE_FILE.md:
# the story, the shocking facts with proof, Boyd's strongest lines ranked, what
# is on camera); the lines it cites are tagged on the rows; hook_end names a
# two-sentence hook and code completes a hook the same speaker runs straight on
# from (Of3WRJrWw0U:6925 opened on "This is why you're going in custody."
# without "You are extremely high today." until Nathan forced it with --hook);
# rival examples are evidence only, listed last.
EDIT_VERSION = "brain-edit-2026-10-14-v28-any-speaker"
EDIT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "strategy": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "viewer_question": {"type": "string"},
                "beats": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"job": {"type": "string"},
                                   "lines": {"type": "array", "items": {"type": "integer"}}},
                    "required": ["job", "lines"]}},
                "why_they_stay": {"type": "string"},
                "hook_alternatives": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"line": {"type": "integer"}, "why_not": {"type": "string"}},
                    "required": ["line", "why_not"]}},
            },
            "required": ["viewer_question", "beats", "why_they_stay", "hook_alternatives"],
        },
        "hook_line": {"type": "integer"},
        "hook_end": {"type": "integer"},
        "keep": {"type": "array", "items": {"type": "integer"}},
        "reason": {"type": "string"},
    },
    "required": ["strategy", "hook_line", "hook_end", "keep", "reason"],
}
from .narrated_open import OPENING_SCHEMA, OPENING_BRIEF

# THE COLD OPENING CHECK (Nathan 2026-10-08, standing order: "make sure from now on a mistake like that never
# happens", on a burrito Short that opened "What was in that burrito?"; prompts/editorial_direction.md). A
# separate call that sees ONLY the opening line - no case file, no transcript - judges whether a stranger can
# tell who is involved and what situation they are in. The brain is sent back to its own hook_alternatives on a
# fail; a Short whose every opening fails is held, never shipped silently.
COLD_CHECK_VERSION = "cold-opening-2026-10-08-v1"
COLD_CHECK_PROMPT = """You are a stranger scrolling short videos. You know nothing about this court case.
You hear ONLY the opening line below, spoken in a courtroom. Judge it alone; do not imagine context.

pass is true only when, from this line alone, you can tell who is involved (a person, by role or by "you",
is enough) AND what situation or act they are in. It fails when it refers to an object, person or event the
viewer has not met ("that burrito", "he", "it", "the thing") so the line only makes sense once you know the
story, or when it is too vague to picture anything.

Return pass, missing (what a stranger cannot tell, empty when pass) and reason (one sentence)."""
COLD_CHECK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"pass": {"type": "boolean"}, "missing": {"type": "string"}, "reason": {"type": "string"}},
    "required": ["pass", "missing", "reason"],
}


def cold_check_text(text: str) -> str:
    """The user message of the cold check: the opening line and nothing else."""
    return "OPENING LINE: " + censor(str(text)).strip()
EDIT_SCHEMA["properties"]["strategy"]["properties"]["opening"] = OPENING_SCHEMA
EDIT_SCHEMA["properties"]["strategy"]["required"].append("opening")
# The brain's edit. It cuts from what is known about the WHOLE hearing: the
# numbered lines and, when the case has one, the case file (CASE_FILE.md,
# tools/package_case.py) - the story, the shocking facts with proof, Boyd's
# strongest lines ranked and what is on camera. Rival Shorts (`examples`,
# edit_examples.py, spec/REVERSE_EDIT.md) are evidence of what rivals did and
# where they were sloppy, never the model to copy (Nathan: "i dont want you
# anchoring anything especially if its retarded youre sopposed to mog still").
# The viewer pass (WATCH_PROMPT) is advisory.
from .creative_direction import current as creative_direction

EDIT_PROMPT = creative_direction() + "\n\n" + OPENING_BRIEF + "\n\n" + """You cut a YouTube Short from Judge Boyd's courtroom livestream.

`case_file`, when present, is the case file for this hearing, written by
someone who read the whole transcript and looked at the frames: the story,
the most shocking facts with times and verbatim proof, possible opening lines,
and verified visual moments with source evidence. Cut from that
knowledge. Its times are source seconds; the lines it cites carry a
`case_file` tag ("Boyd's strongest line 1", "shocking fact 3", "verified visual moment 1").
The transcript establishes spoken words and speakers; source images/video establish visible actions.
Do not invent dialogue from a visual description or infer arrest from mere contact.
Where the case file and a transcript line disagree, the line is what was said.

`audience_evidence`, when present, is what this channel's real viewers did on
earlier Shorts (YouTube Studio swipe rates and retention curves, matched to the
words at each drop). Use the supplied dates and source matches to judge comparability.
These are observations about those videos, not a permanent timing rule. Without
comparable audience evidence, label your prediction a hypothesis; this hearing decides the cut.

`moment` is the exchange that picked this hearing. `lines` are the numbered
lines of the whole hearing, with speaker and seconds. Speaker "other" is
counsel, the clerk, probation or family - never the defendant. Kept lines play
in order. No set length: keep one continuous stretch where you can and cut
only what a stranger would skip (an aside, paperwork, crosstalk, a dead
stretch).

Read the WHOLE hearing before you cut, not just the moment. The Short:
- OPENS on the strongest source-backed reason to keep watching THIS hearing.
  Compare what is said with verified visible reactions and actions. A complete
  exchange whose tension is visible can beat a line summarizing the offense;
  a case-file rank is a suggestion, not the opening decision. Keep the whole
  thought and enough surrounding dialogue to understand the moment.
- KEEPS THE CATCH that earned the payoff: the lie, the dodge, the ridiculous
  answer, the admission - often minutes earlier. When the catch is minutes
  before the payoff, keep both and jump-cut over the paperwork between them.
  A Short that is only the payoff, with the catch that earned it left out, is
  half a story. Choose the catch and payoff from this hearing, not an old example.
- KEEPS THE CONSEQUENCE when it happens on camera (Boyd orders custody, the
  deputy steps in, they are led out).
- ENDS on a line that pays off, or on one that loops into the hook.

hook_line: the Short OPENS on this line wherever it was said. hook_end: the
last line of the hook - the same number when the hook is one line, the next
line when the same speaker runs straight on with the same point. Nathan permits
any speaker's strongest clear opening; preserve the source speaker and do not
assign their words to Boyd. The line need not name the offense. For a tagged verified visual moment, hook_end
may include the immediate reply and visible action within that same continuous
moment. Keep the action and the dialogue that explains it together, within the
existing cold-open length limit. Show the important action in the crop; a face
close-up that hides it loses the hook. Never infer words or speaker identity
from an image. Never a greeting, "all right", a name or paperwork.

The hook plays FIRST wherever it sits. Every other kept line then plays in
hearing order from the EARLIEST one - which may be minutes before the hook and
need not be Boyd (a question to the defendant, the defendant's answer). So
keeping an earlier catch never makes it the opening: hook first, then the catch,
then the payoff. Ending on the defendant's question that the hook answers
is allowed when the hook is a cold open and the replay completes that thought.

`examples` (last in the input) are rival Shorts of this judge, each showing
the source around the edit, every stretch marked [KEPT n s] or [CUT n s], and
the finished length. They are evidence of what rivals did, NOT a template and
not the model to copy: never open, run or end a certain way because they did.
Beat them, especially where they are sloppy (an opening that needs context
they cut, a flat last line, a dead stretch left in). The hearing and the case
file decide the cut.

1. strategy: viewer_question - the concrete situation a stranger understands,
   why it matters to them, and what the hook makes them need to know next;
   beats in order, each {job, lines} (hook, excuse, catch, escalate, payoff -
   only the jobs this story needs); why_they_stay - one sentence;
   hook_alternatives - the two strongest OTHER source-backed opening lines you considered,
   each {line, why_not}: why your hook_line beats it for a stranger who hears
   only the first three seconds. These are recorded and later checked against
   the real swipe rate. In why_they_stay, connect the next response or change to
   the payoff in your beats. Plan the transition after the hook as carefully as
   the hook: do not repeat the setup while the viewer waits. A drop at a particular
   second is evidence only when supplied for a comparable dated video; otherwise
   it is a hypothesis, not a claim about where this channel's viewers leave.
2. keep: exactly the lines of your beats, in order.
3. reason: what you cut and why a stranger stays to the end.

Code rejects an opening with unknown speaker evidence when labels are supplied, a stretch that
starts mid-sentence, an ending mid-choice ("... or"), or more than 2 cuts in
any 10 s. Code completes a hook its speaker runs straight on from (the same point,
within half a second).
"""
WATCH_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"score": {"type": "integer"}, "swipe_at": {"type": "string"},
                   "why": {"type": "string"}},
    "required": ["score", "swipe_at", "why"],
}
WATCH_PROMPT = """You are a stranger scrolling YouTube Shorts. Below is exactly what a Short
plays: the lines in order, who says each, and when. Would you watch it to the
end? Score 1-10 (most court clips are 4-6). swipe_at: the line where you
would swipe away, or "none". why: one sentence - what lost you (a slow or
confusing opening, a repeated beat, lawyers or procedure dragging, a line that
needs context you never got, an ending that doesn't pay off the opening) or
what kept you.
"""


_DANGLING = re.compile(r"\b(?:or|and|but|if|unless|either|because)[,.]?\s*$", re.I)
_FRAGMENT_END = re.compile(r"\b(?:can't|can|could|would|will|to|the|a|an|of|that|so|is|are|was|with|for"
                           r"|not|any|maybe|being|been|my|your|their|gonna|just|have|had|might),?\s*$", re.I)
# A set-up is not a payoff: W62cPKxSFt8:4616 ended on "...you know what ends up
# happening" (2026-09-29), the explanation cut off.
_SETUP_END = re.compile(r"\b(?:you know what(?: ends up happening| happens| I'm going to do)?|what ends up happening"
                        r"|here's the thing|let me tell you|guess what)[.,]?\s*$", re.I)
_QUESTION_START = re.compile(r"^(?:\S+ +){0,6}?(?:is there|are there|do you|did you|does he|does she|can you|will you|would you|have you|what|why|how come)\b", re.I)
_OR_NEXT = re.compile(r"^or\b", re.I)


# ----------------------------------------------------------------------
# THE CASE FILE (tools/package_case.py casefile(): CASE_FILE.md). Written from
# the whole hearing plus frames: the story, the 5 most shocking facts with
# times and verbatim proof, Boyd's strongest lines ranked, what is on camera.
# The Short is cut from that knowledge (2026-09-29): the brain reads it
# (edit_payload), the lines it cites are tagged on the brain's rows, and a
# hearing with no banger (the `boyd run --moment` route) is anchored on its
# strongest line (case_file_banger). The transcript stays the ground truth: a
# case-file line that is not found where it says is not used.

CASE_FILE_MAX_CHARS = 24000
_CF_HEAD = re.compile(r"^\s{0,3}(?:#{1,6}\s+(.+?)\s*#*|\*\*([^*]+)\*\*:?)\s*$")
_CF_ITEM = re.compile(r"^\s{0,3}(?:\d{1,2}[.)]\s+|[-*+]\s+|\|)")
_CF_TIME = re.compile(r"(?<![\w.$/-])(\d{2,6}(?:\.\d+)?)(?:\s*[-–—]\s*(\d{2,6}(?:\.\d+)?))?(?![\w%$])")
_CF_QUOTE = re.compile(r'["“]([^"“”]+)["”]')
_CF_SECTIONS = (("strongest", "Boyd's strongest line"), ("shocking", "shocking fact"),
                ("verified visual moments", "verified visual moment"))
_CF_LINK = re.compile(r"\[[^\]]*\]\((?:<([^>]+)>|([^\)]+))\)")


def case_file_text(case: dict) -> str:
    """The case file carried on the case (case["case_file"], the text of
    CASE_FILE.md), profanity censored like every other brain input, capped."""
    text = str(case.get("case_file") or "").strip()
    return censor(text[:CASE_FILE_MAX_CHARS]) if text else ""


def case_file_items(text: str) -> list[dict]:
    """The case file's ranked dialogue, facts and verified visual moments.
    Existing dialogue fallback order is unchanged: [{kind, rank, text}]. Numbered, bulleted
    and table-row items; an item runs on over its continuation lines."""
    found: dict[str, list[str]] = {label: [] for _key, label in _CF_SECTIONS}
    label: str | None = None
    current: list[str] | None = None
    for raw in str(text or "").splitlines():
        head = _CF_HEAD.match(raw)
        if head:
            h = (head.group(1) or head.group(2) or "").lower()
            label = next((lab for key, lab in _CF_SECTIONS if key in h), None)
            current = None
            continue
        if label is None:
            continue
        if not raw.strip():
            current = None
            continue
        if label == "verified visual moment" and current is not None and raw[:1].isspace():
            current[-1] += " " + raw.strip()  # nested evidence belongs to its numbered observation
            continue
        if _CF_ITEM.match(raw):
            if raw.lstrip().startswith("|") and (re.fullmatch(r"[\s|:-]+", raw)
                                                 or not (_CF_QUOTE.search(raw) or _CF_TIME.search(raw))):
                current = None                     # a table's header or separator row
                continue
            found[label].append(raw.strip())
            current = found[label]
        elif current is not None:
            current[-1] += " " + raw.strip()
    return [{"kind": lab, "rank": n + 1, "text": t} for _key, lab in _CF_SECTIONS for n, t in enumerate(found[lab])]


def _cf_times(text: str, lo: float, hi: float) -> list[float]:
    """The source seconds an item cites that fall inside the hearing."""
    out = []
    for m in _CF_TIME.finditer(text):
        for g in m.groups():
            if g is not None and lo - 2.0 <= float(g) <= hi + 2.0:
                out.append(float(g))
    return out


def _cf_quotes(text: str) -> list[str]:
    """The verbatim lines an item quotes, split where it elides ("..."),
    three words or more."""
    parts = []
    for q in _CF_QUOTE.findall(text):
        for part in re.split(r"\.\.\.|…", q):
            if len(_ntok(part)) >= 3:
                parts.append(part.strip())
    return parts


def _cf_ground(quote: str, lines: list[_Line], times: list[float], lo: float,
               hi: float) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """((line, token), (line, token)) where the quote was said - near the
    times the item cites, else anywhere in the hearing for a longer quote -
    or None."""
    if len(_ntok(quote)) < (3 if times else 4):
        return None
    if times:
        a, b = min(times), max(times)
        near, radius = (a + b) / 2.0, (b - a) / 2.0 + 15.0
    else:
        near, radius = (lo + hi) / 2.0, (hi - lo) / 2.0 + 1.0
    start = _find_quote(quote, lines, near, radius)
    end = _find_quote(quote, lines, near, radius, last=True)
    if start is None or end is None or end[0] < start[0]:
        return None
    if lines[end[0]].words[end[1]].t - lines[start[0]].words[start[1]].t > 40.0:
        return None
    return start, end


def _visual_quote_hit(quote: str, lines: list[_Line], a: float, b: float):
    """Exact normalized words inside the cited span; no fuzzy addition of a missing word."""
    want = _ntok(quote)
    tokens = [(token, k, i) for k, line in enumerate(lines) for i, word in enumerate(line.words)
              if a <= word.t < b for token in _ntok(word.w)]
    for offset in range(len(tokens) - len(want) + 1):
        run = tokens[offset:offset + len(want)]
        if len(want) >= 3 and [row[0] for row in run] == want:
            return (run[0][1], run[0][2]), (run[-1][1], run[-1][2])
    return None


def _verified_visual_events(text: str, lines: list[_Line], case_key: str | None) -> list[dict]:
    """Bounded visual observations with local evidence and dialogue in this hearing.

    The section records an upstream visual review; file existence does not prove
    its interpretation. These candidates never create transcript words or speakers.
    A source mismatch, missing evidence or unsupported quote cannot widen a hook.
    """
    if not lines or not case_key:
        return []
    source = re.search(r"(?im)^\s*Source:\s*`?([\w-]+)", text)
    if not source or source.group(1) != str(case_key).split(":")[0]:
        return []
    out = []
    lo, hi = lines[0].start, lines[-1].end
    for item in case_file_items(text):
        if item["kind"] != "verified visual moment":
            continue
        match = _CF_TIME.search(item["text"])
        if not match or match.group(2) is None:
            continue
        a, b = map(float, match.groups())
        if not (lo - 0.5 <= a < b <= hi + 0.5 and b - a <= 40.0):
            continue
        evidence = []
        for link in _CF_LINK.finditer(item["text"]):
            path = Path(link.group(1) or link.group(2))
            if not path.is_absolute():
                path = Path(__file__).resolve().parents[2] / path
            if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mkv", ".webm") and path.is_file():
                evidence.append(str(path))
        if not evidence:
            continue
        quotes = []
        quoted_lines: set[int] = set()
        for quote in _cf_quotes(item["text"]):
            hit = _visual_quote_hit(quote, lines, a, b)
            if hit is None:
                continue
            (first, fi), (last, li) = hit
            if not (a <= lines[first].words[fi].t <= lines[last].words[li].t < b):
                continue
            quotes.append(quote)
            quoted_lines.update(range(first, last + 1))
        if not quotes:
            continue
        ids = [k for k, line in enumerate(lines) if a <= line.start and line.end <= b + 0.25]
        if not quoted_lines <= set(ids):
            continue
        out.append({**item, "start_s": a, "end_s": b, "lines": ids,
                    "quoted_lines": sorted(quoted_lines), "quotes": quotes, "evidence": evidence})
    return out


def _case_file_citations(text: str, lines: list[_Line], case_key: str | None = None) -> dict[int, list[str]]:
    """line index -> the case-file items that quote it ("Boyd's strongest line 1")."""
    if not text or not lines:
        return {}
    lo, hi = lines[0].start, lines[-1].end
    out: dict[int, list[str]] = {}
    for item in case_file_items(text):
        if item["kind"] == "verified visual moment":
            continue  # visual timing and evidence need the stricter checks below
        times = _cf_times(item["text"], lo, hi)
        tag = f"{item['kind']} {item['rank']}"
        for quote in _cf_quotes(item["text"]):
            hit = _cf_ground(quote, lines, times, lo, hi)
            if hit is None:
                continue
            for k in range(hit[0][0], hit[1][0] + 1):
                if tag not in out.setdefault(k, []):
                    out[k].append(tag)
    for item in _verified_visual_events(text, lines, case_key):
        tag = f"{item['kind']} {item['rank']}"
        for k in item["lines"]:
            if tag not in out.setdefault(k, []):
                out[k].append(tag)
    return out


def case_file_banger(case: dict, words: Sequence[Word], speakers: dict | None = None,
                     case_key: str | None = None) -> dict | None:
    """A banger-shaped anchor from the case file, for a hearing with no
    banger (a judged moment, `boyd run --moment`, never had one and could
    never make a Short). The anchor is the first item - Boyd's strongest line
    1, then the next, then the shocking facts - whose verbatim line is really
    in this hearing's transcript near where the case file says; None when
    none is. score 0: it is not a finder score."""
    text = str(case.get("case_file") or "")[:CASE_FILE_MAX_CHARS]   # matched uncensored, like the finder
    if not text.strip():
        return None
    lines = _banger_lines(case, words, speakers)
    case.pop("_line_starts_applied", None)
    if not lines:
        return None
    lo, hi = float(case["start_s"]), float(case["end_s"])
    items = [item for item in case_file_items(text) if item["kind"] != "verified visual moment"]
    items += _verified_visual_events(text, lines, case_key or case.get("case_key") or case.get("video_id"))
    for item in items:
        times = _cf_times(item["text"], lo, hi)
        for quote in item.get("quotes", _cf_quotes(item["text"])):
            hit = (_visual_quote_hit(quote, lines, item["start_s"], item["end_s"])
                   if item["kind"] == "verified visual moment" else _cf_ground(quote, lines, times, lo, hi))
            if hit is None:
                continue
            (a, ai), (z, zi) = hit
            said = " ".join(_ntok(quote))
            why = re.sub(r"\s+", " ", re.sub(r"[*|_`#]+", " ", item["text"])).strip()
            return {"start_s": lines[a].words[ai].t, "end_s": lines[z].words[zi].t + 0.8, "score": 0,
                    "flavour": "consequence_on_camera" if _CONSEQUENCE.search(said) else "other",
                    "why": censor(why)[:300], "exchange": [censor(quote)],
                    "start_quote": " ".join(quote.split()[:8]), "end_quote": " ".join(quote.split()[-8:]),
                    "source": "case_file", "case_file_item": f"{item['kind']} {item['rank']}"}
    return None


def edit_payload(case: dict, rows: list[dict], examples: list[str], previous_error: str = "") -> dict:
    """The brain edit's input (EDIT_PROMPT describes every key): the case file
    first, the moment and the numbered lines, the rival examples last - they
    are evidence, never the template."""
    banger = case.get("banger") or {}
    payload: dict[str, Any] = {}
    text = case_file_text(case)
    if text:
        payload["case_file"] = text
    if case.get("edit_request"):
        payload["requested_correction"] = str(case["edit_request"])
        payload["previous_edit"] = case.get("previous_edit")
        payload["repair_scope"] = ("Correct the requested issue in this existing Short. Preserve the selected hearing "
                                   "and unaffected dialogue. Do not replace the story with another moment. "
                                   "If the correction cannot be made from these source lines, report why.")
    payload["moment"] = {k: banger.get(k) for k in ("flavour", "why", "exchange")}
    from .audience import editor_brief
    brief = editor_brief()
    if brief:
        payload["audience_evidence"] = brief
    payload["lines"] = rows
    if examples:
        payload["examples"] = examples
    if previous_error:
        payload["previous_cut_rejected_because"] = previous_error
    return payload


def plan_short(case: dict, case_key: str, words: Sequence[Word], cfg: dict | None = None,
               cap_style: dict | None = None, diar: Any = None, tile_map: dict | None = None,
               speakers: dict | None = None, choose: Any = None, watch: Any = None,
               brain_trims: bool = False, cold_check: Any = None) -> ShortPlan:
    """THE Short plan, built around case["banger"] (see the module docstring).

    `words` may carry aligned timings (`.e` ends); `speakers` maps source
    word index -> "boyd" | "defendant" | "other" | "unknown" once attribution has run.
    Refuses (plan.ok False, plan.refusal the reason) instead of padding.

    `choose` (2026-09-28, Nathan: "as professionally edited for retention and
    with the smartest brain"): a callable given the candidate lines around the
    banger that returns the line numbers to keep - the brain's edit, cut from
    the whole hearing and the case file (rival Shorts are evidence only). It
    replaces the rule cut (step 5) only when its cut passes every guardrail in
    _brain_cut (source-backed hook first, whole sentences, no dangling choice, pacing, fits a
    Short); otherwise the rule cut stands and the reason is recorded in
    plan.notes.

    case["case_file"] (the text of CASE_FILE.md, tools/package_case.py): its
    cited lines are tagged on the brain's rows (edit_payload puts the text in
    the brain's input), and with no banger its strongest line anchors the
    Short (case_file_banger) instead of a refusal."""
    raw_cfg = dict(cfg or {})
    if raw_cfg.get("honor_locked_beats") and case.get("short_segments"):
        return plan_payoff_first(case, case_key, words, raw_cfg, cap_style, diar, tile_map)
    c = dict(BANGER_DEFAULTS)
    c.update({k: v for k, v in raw_cfg.items() if k in c and v is not None})
    if raw_cfg.get("verified_audio_silences") is not None:
        c["verified_audio_silences"] = raw_cfg["verified_audio_silences"]
    hi_s = min(MAX_S, float(c["max_duration_s"]))
    plan = ShortPlan(case_key, case_key, case_key.split(":")[0], tile_map=tile_map or {},
                     ruleset=RULESET, speakers_method="attributed" if speakers else "none")
    try:
        banger = case.get("banger")
        anchor_name = "the banger"
        if not banger and str(case.get("case_file") or "").strip():
            # a judged moment (`boyd run --moment`) or a hearing the finder
            # missed: the case file's strongest line anchors the Short
            banger = case_file_banger(case, words, speakers, case_key)
            if not banger:
                raise ShortPlanError("no banger on this case, and none of the case file's strongest lines or "
                                     "facts is in this hearing's transcript - nothing to build the Short around")
            anchor_name = f"the case file's {banger['case_file_item']}"
        if not banger:
            raise ShortPlanError("no banger on this case (banger_finder) - nothing to build the Short around")
        plan.banger = {k: banger.get(k) for k in ("start_s", "end_s", "score", "flavour", "why",
                                                   "exchange", "start_quote", "end_quote")}
        if banger.get("source"):
            plan.banger.update(source=banger["source"], case_file_item=banger.get("case_file_item"))
        flavour = str(banger.get("flavour") or "other")
        b0, b1 = float(banger["start_s"]), float(banger["end_s"])
        lines = _banger_lines(case, words, speakers)
        if not lines:
            raise ShortPlanError("the case window has no transcript lines")
        for row in case.pop("_line_starts_applied", None) or []:
            # recorded with the plan: which reviewed start was applied and what it dropped
            plan.notes.append(f"Reviewed line start at {row['source_s']:.2f}s on {row['word']!r}: dropped "
                              f"{row['dropped']!r} ({row['reason']})")

        def idx(line: _Line) -> int:
            return next(n for n, x in enumerate(lines) if x is line)

        # 1. every split first (object references survive the index shifts)
        hit = _find_quote(str(banger.get("start_quote") or ""), lines, b0, 12.0)
        if hit is None and b0 < float(case["start_s"]):
            # oL6lV6gCyOc:5182: only the banger's last 20 s were in the hearing
            raise ShortPlanError("the banger starts before this hearing's window - its opening line "
                                 "(the hook) is not in the hearing")
        if hit is None:
            li = min(range(len(lines)), key=lambda k: abs(lines[k].start - b0))
            hit = (li, 0)
        first_obj = _split_before(lines, lines[hit[0]], hit[1])
        hit = _find_quote(str(banger.get("end_quote") or ""), lines, b1 - 1.0, 15.0, last=True)
        if hit is None or lines[hit[0]].start < first_obj.start:
            li = max((k for k in range(len(lines)) if lines[k].start <= b1), default=idx(first_obj))
            hit = (li, len(lines[li].words) - 1)
        end_obj = _split_after(lines, lines[hit[0]], hit[1])
        window = first_obj.window
        if end_obj.window != window:
            raise ShortPlanError("the banger crosses separate case appearances")
        opener_obj = first_obj
        if flavour not in _CATCH_FLAVOURS | _CONSEQUENCE_FLAVOURS:
            look = first_obj.start - float(c["opener_lookback_s"])
            press = [x for x in reversed(lines[:idx(first_obj)])
                     if x.window == window and x.start >= look and _snap(x)
                     and (not speakers or _line_speaker(x, speakers) != "unknown")]
            # The rule fallback prefers a source question ("So why didn't you report?"):
            # the earliest one in reach; otherwise the nearest press line
            questions = [x for x in press if x.text.rstrip().endswith("?")]
            if questions:
                opener_obj = questions[-1]
            elif press:
                opener_obj = press[0]
        split = _split_before(lines, opener_obj, _lead_len(opener_obj))
        # the split replaces the line in the list: a reference to it must follow
        # (a banger that starts on "All right. Why ...?" raised StopIteration)
        first_obj = split if first_obj is opener_obj else first_obj
        end_obj = split if end_obj is opener_obj else end_obj
        opener_obj = split
        first, end_li, opener = idx(first_obj), idx(end_obj), idx(opener_obj)

        # 2. the exchange quotes: REQUIRED lines
        span = max(10.0, (b1 - b0) / 2.0 + 12.0)
        anchors: set[int] = {first, end_li}
        for quote in banger.get("exchange") or []:
            for part in re.split(r"\.\.\.|…", str(quote)):
                a = _find_quote(part, lines, (b0 + b1) / 2.0, span)
                z = _find_quote(part, lines, (b0 + b1) / 2.0, span, last=True)
                if a and z and first <= a[0] <= end_li:
                    anchors.update(range(a[0], min(max(z[0], a[0]), end_li) + 1))

        # 3. the ENDING
        ending_kind, ending = "catch", end_li
        if flavour in _CONSEQUENCE_FLAVOURS:
            conseq = next((k for k in range(first, end_li + 1) if _CONSEQUENCE.search(lines[k].text)), None)
            if conseq is not None:
                ending, ending_kind = conseq, "consequence"
        elif flavour not in _CATCH_FLAVOURS:
            horizon = lines[end_li].end + float(c["outcome_lookahead_s"])
            later = [k for k in range(end_li, len(lines))
                     if lines[k].window == window and lines[k].start <= horizon and has_outcome(lines[k].text)
                     and _line_speaker(lines[k], speakers) in ("unknown", _BOYD)]
            ranked = ([k for k in later if _JAIL.search(lines[k].text) and _SENTENCING.search(lines[k].text)]
                      or [k for k in later if _SENTENCING.search(lines[k].text)])
            if ranked:
                ending, ending_kind = ranked[0], "sentence"
        ending_last = ending
        # complete the jail / consequence sentence the captions broke on a
        # pause; a catch ends exactly on the finder's end quote
        while (ending_kind != "catch" and not _ends_sentence(lines[ending_last], words)
               and ending_last + 1 < len(lines)
               and lines[ending_last + 1].window == window
               and lines[ending_last + 1].start - lines[ending_last].end <= 1.5
               and lines[ending_last + 1].end - lines[ending_last + 1].start <= 4.0
               and _line_speaker(lines[ending_last + 1], speakers) in
               ("unknown", _line_speaker(lines[ending], speakers))):
            ending_last += 1
        # Never end on a dangling half ("...three years in prison or"): that
        # is one side of a CHOICE, and cutting there states a sentence he did
        # not get (crowbar 2026-09-28: "I will sentence him to three years in
        # prison or I'll continue him ... ISF cognitive" - he got the program).
        # Complete the thought, whatever the line length, up to 20 s.
        # The caption may break before the "or" instead ("... three years in
        # prison" / "or I'll continue him ..."): the choice still dangles.
        limit_t = lines[ending].start + 20.0

        def dangles(k: int) -> bool:
            return bool(_DANGLING.search(lines[k].text)) or (
                k + 1 < len(lines) and lines[k + 1].window == window
                and lines[k + 1].start - lines[k].end <= 2.0 and bool(_OR_NEXT.match(lines[k + 1].text)))

        def complete(last: int, limit: float) -> int:
            while (dangles(last) and last + 1 < len(lines)
                   and lines[last + 1].window == window
                   and lines[last + 1].start - lines[last].end <= 2.0
                   and lines[last + 1].end <= limit):
                last += 1
            return last

        ending_last = complete(ending_last, limit_t)
        if dangles(ending_last) and ending_kind == "sentence":
            # The jail line is optional (SPEC §2 test 4: "It ends on the catch
            # or their answer. A jail number can land after that."). A sentence
            # line that dangles falls back to the banger's own catch instead of
            # refusing the case: WQMMqJp9s0g:2456 (caught_lie, "you should have
            # already found yourself") was made ineligible at pick time on the
            # rule cut's dangling sentence, before the brain ever saw it.
            ending, ending_kind = end_li, "catch"
            ending_last = complete(end_li, lines[end_li].start + 20.0)
        if dangles(ending_last):
            raise ShortPlanError("the ending trails off mid-choice (\"... or\") and cannot be completed "
                                 "within 20 s - it would state an outcome that did not happen")
        if ending_kind == "consequence":
            # the consequence has to LAND on camera: keep what is said while it happens
            tail_end = lines[ending_last].end + float(c["consequence_tail_s"])
            while (ending_last + 1 < len(lines) and lines[ending_last + 1].window == window
                   and lines[ending_last + 1].end <= tail_end
                   and lines[ending_last + 1].start - lines[ending_last].end <= 1.5):
                ending_last += 1

        # 4. Preserve the selected source speaker; any speaker can carry the opening.
        if speakers and _line_speaker(lines[opener], speakers) == "unknown":
            known_lines = [k for k in range(opener, ending_last + 1)
                           if _line_speaker(lines[k], speakers) != "unknown"]
            if not known_lines:
                raise ShortPlanError("No source speaker is known between the opener and the ending")
            opener = known_lines[0]
        first = max(first, opener)
        # the rest of Boyd's opening turn ("So why didn't you report? That's
        # the easiest thing to do.") travels with the opener
        opener_last = opener
        while (opener_last + 1 < min(first, len(lines)) and ">>" not in words[lines[opener_last + 1].words[0].i].w
               and lines[opener_last + 1].start - lines[opener_last].end < 0.8
               and lines[opener_last + 1].end - lines[opener].start <= float(c["opener_turn_s"])
               and _line_speaker(lines[opener_last + 1], speakers) in ("unknown", _line_speaker(lines[opener], speakers))):
            opener_last += 1
        anchors = ({k for k in anchors if opener <= k <= ending_last} | set(range(opener, opener_last + 1))
                   | set(range(ending, ending_last + 1)))
        # 5. ONE continuous stretch, the opener through the ending. Cut only
        #    what a viewer would skip: paperwork (a dead stretch is cut when the
        #    segments are built) and, when the whole stretch runs past the
        #    Shorts limit, the second exchange between the banger and a later
        #    ending - one cut (research/rival_shorts/REPORT.md). Still too long:
        #    open on the banger's own first line instead of the earlier press.
        def dur(ids: set[int]) -> float:
            return _duration([lines[k] for k in sorted(ids)], words, c)

        def stretch(a: int, b: int) -> set[int]:
            return {k for k in range(a, b + 1) if k in anchors or not _PROCEDURE.search(lines[k].text)}

        starts = [opener] + ([first] if first > opener else [])
        options = [stretch(a, ending_last) for a in starts]
        if end_li + 1 < ending:
            options += [stretch(a, end_li) | stretch(ending, ending_last) for a in starts]
        kept = _drop_dangling_stubs(next((o for o in options if dur(o) <= hi_s), options[-1]), lines, words)
        second_exchange = end_li + 1 < ending and not set(range(end_li + 1, ending)) <= kept
        if min(kept) > opener:
            anchors = {k for k in anchors if k >= min(kept)}
        omitted = {k: ("scheduling or reporting instructions" if _PROCEDURE.search(lines[k].text) else
                       "a second exchange before the ending (the whole stretch runs past the Shorts limit)")
                   for k in range(min(kept), ending_last + 1) if k not in kept}
        strategy: dict = {}
        cold: list[int] = []
        if choose is not None:
            kept, brain_note, strategy, cold = _brain_cut(
                choose, lines, kept, opener, ending_last, window, speakers, dur, MIN_S, hi_s,
                words=words, watch=watch, hook_request=case.get("hook_request"),
                case_file=str(case.get("case_file") or "")[:CASE_FILE_MAX_CHARS], case_key=case_key,
                cut_offer=case.get("cut_offer"), cut_omit=case.get("cut_omit"),
                repair_request=case.get("edit_request"), cold_check=cold_check)
            plan.notes.append(brain_note)
            if ending not in kept or max(kept) > ending_last:
                # the brain chose its own ending (an override): its last line is the ending
                ending = ending_last = max(kept)
                ending_kind = "brain_ending"
        total = dur(kept) + (dur(set(cold)) if cold else 0.0)
        # brain_trims: a transcript-only plan made before the brain edit. The brain
        # picks its own cut from the whole hearing (-story_lookback_s .. +480 s), and its plan
        # still fails here when too short or too long, so the rule cut's length is
        # no reason to refuse the case (W62cPKxSFt8:4616 ran 184 s,
        # Of3WRJrWw0U:6925 9.8 s - both refused before the brain ever saw them).
        if total < MIN_S and not brain_trims:
            raise ShortPlanError(f"the cut plays {total:.1f} s - too short to hold a hook and a payoff")
        if total > hi_s + 1e-6 and not brain_trims:
            raise ShortPlanError(f"the exchange runs {total:.1f} s - past the {hi_s:.0f} s Shorts limit")

        order = sorted(kept)
        # a line that is only a connector ("and") says nothing; a stretch that
        # starts after a cut starts on its first real word, not "well"/"and"
        # (bHAuH5U4NYI:8338 check_short: stretches opened on "well" and "and")
        def cut_between(a: int, b: int) -> bool:
            return b != a + 1 or lines[b].start - lines[a].end >= float(c["wordless_s"])

        order = [k for i, k in enumerate(order)
                 if i in (0, len(order) - 1) or _lead_len(lines[k], _CUT_LEAD) < len(lines[k].words)
                 or not (cut_between(order[i - 1], k) or cut_between(k, order[i + 1]))]
        kept_lines = [lines[k] for k in order]
        for i in range(1, len(order)):
            if cut_between(order[i - 1], order[i]):
                kept_lines[i] = _trim_lead(kept_lines[i], _CUT_LEAD)
        cold_lines = [lines[k] for k in cold]
        # the brain's hook opens on its first real word, not "all right"
        if cold:
            cold_lines[0] = _trim_lead(cold_lines[0])
        elif strategy.get("hook_lines"):
            kept_lines[0] = _trim_lead(kept_lines[0])
        shown = dict(zip(order, kept_lines))
        shown_cold = dict(zip(cold, cold_lines))
        # the cold open is cut hard in and out on measured silence, like any cut
        # (a tail pad, not the final ring-out), then the story plays in order
        cold_segs = _segments_for(cold_lines, words, {**c, "final_tail_s": c["join_out_s"]}) if cold else []
        plan.segments = cold_segs + _segments_for(kept_lines, words, c)
        spk = {k: _line_speaker(lines[k], speakers) for k in set(order) | set(cold)}

        # 7. KEY LINES for punch-ins: the ending, Boyd's catch, the excuse
        keys: list[int] = [ending]
        catches = [k for k in order if not ending <= k <= ending_last and _snap(lines[k])
                   and spk[k] in ("unknown", _BOYD)]
        # the excuse is the defendant's: counsel's "other" line is not his
        answers = [k for k in order if k in anchors and spk[k] == "defendant"
                   and len(lines[k].words) >= 3 and not ending <= k <= ending_last]
        if catches:
            keys.append(max(catches, key=lambda k: (lines[k].text.rstrip().endswith("?"), len(lines[k].words))))
        if answers:
            keys.append(max(answers, key=lambda k: len(lines[k].words)))
        chosen: list[int] = []
        for k in keys:
            if len(chosen) >= int(c["max_punch_ins"]) or lines[k].end - lines[k].start < 0.8:
                continue
            if all(abs(lines[k].start - lines[j].start) >= float(c["punch_min_spacing_s"]) for j in chosen):
                chosen.append(k)
        for k in chosen:                         # zero-gap splits: each key line is whole segments
            for cut in (lines[k].start - float(c["head_pad_s"]) / 2.0, lines[k].end + 0.01):
                for s_i, seg in enumerate(plan.segments):
                    if s_i >= len(cold_segs) and seg.start_s + 0.3 < cut < seg.end_s - 0.3:
                        plan.segments[s_i:s_i + 1] = [Segment(seg.start_s, cut), Segment(cut, seg.end_s)]
                        break
        # the last second is framed on its own: its final frame is held under
        # the end card, and one lean there froze Boyd's face half out of the
        # tile (Of3WRJrWw0U:3461, render watch 2026-09-29)
        tail = plan.segments[-1]
        if tail.duration > 2.5:
            plan.segments[-1:] = [Segment(tail.start_s, tail.end_s - 1.0), Segment(tail.end_s - 1.0, tail.end_s)]
        plan.duration_s = sum(s.duration for s in plan.segments)
        if cold:
            plan.cold_open = {"start_s": cold_lines[0].start, "end_s": cold_lines[-1].end,
                              "n_segments": len(cold_segs),
                              "repeated": bool(set(cold) & set(order)),
                              "text": censor(" ".join(line.text for line in cold_lines))}

        def role(k: int) -> str:
            if k == order[0]:
                return "opener"
            if ending <= k <= ending_last:
                return "ending"
            if _snap(lines[k]) and spk[k] in ("unknown", _BOYD):
                return "callout"
            return "exchange" if k in anchors else "context"

        for k, is_cold in [(k, True) for k in cold] + [(k, False) for k in order]:
            line, who = (shown_cold if is_cold else shown)[k], spk[k]
            key = k in chosen and not is_cold
            punch_who = who if who != "unknown" else (_BOYD if _snap(line) or role(k) == "ending" else "defendant")
            plan.beats.append({"role": "hook" if is_cold else role(k), "start_s": line.start, "end_s": line.end,
                               "text": censor(line.text), "speaker": who, "focus": "duo",
                               "key": key, "punch_in": key, "punch_speaker": punch_who,
                               "audio_accent": None})
        plan.anchor = {"kind": ending_kind, "t": lines[ending].start, "end_s": lines[ending_last].end,
                       "note": censor(" ".join(lines[k].text for k in range(ending, ending_last + 1)))}
        # Each kept word where it is HEARD: a transcript time inside a measured
        # silence moves to the sound after it (a line's first word also past
        # the previous word's ring-out, as a cut start is), a time in a
        # cut-away gap to the next segment's start - so no card or highlight
        # lands before the voice.
        sil = _silences(c)
        starts = [0.0]
        for seg in plan.segments:
            starts.append(starts[-1] + seg.duration)
        last_t = 0.0
        # the cold open's words play from its own segments, then the story's
        # from theirs: each group is placed on its own run of segments
        for group, lo_k, hi_k in ((cold_lines, 0, len(cold_segs)),
                                  (kept_lines, len(cold_segs), len(plan.segments))):
            first_ids = {line.words[0].i for line in group}
            ordered = sorted((t for line in group for t in line.words), key=lambda t: t.i)
            # Each word where it is heard: a time inside a measured silence moves to the sound after it...
            heard_t: dict[int, float] = {}
            spk_of = speakers or {}
            for q, tok in enumerate(ordered):
                src = tok.t
                span = None if sil is None else (_start_span(sil, src, float(c["snap_s"])) if tok.i in first_ids
                                                 else _silence_at(sil, src))
                heard_t[tok.i] = span[1] if span else src
                # A snap never carries a word past the next speaker's first word: the measured "silence" then
                # holds that speaker's speech too, so it is a quiet word, not a pause. Target run 3
                # (2026-10-07): the defendant's "ma'am" (11004.76) went to 11005.99, onto Boyd's "all right".
                nxt = next((o for o in ordered[q + 1:] if spk_of.get(o.i) != spk_of.get(tok.i)), None)
                if span and nxt is not None and spk_of.get(tok.i) and heard_t[tok.i] > nxt.t:
                    heard_t[tok.i] = src
            # ...but never past the words that follow it. Games (2026-10-07): "I" (3818.40, inside a measured
            # silence) moved to the silence's end 3818.925, after "just" 3818.50 and "went" 3818.62; the three
            # were clamped onto one instant and the caption cleaner dropped "I JUST WENT" as stacked junk. A
            # word moved past the next word goes back to its own time, or just before that word.
            for j in range(len(ordered) - 2, -1, -1):
                a, b = ordered[j], ordered[j + 1]
                if heard_t[a.i] > heard_t[b.i]:
                    heard_t[a.i] = min(max(a.t, heard_t[b.i] - 0.12), heard_t[b.i] - 0.02)
            # Words the transcript times apart never share one instant: target (2026-10-07) snapped "ma'am"
            # (in a measured silence) and the next line's "all right" onto 11005.99, and the cleaner dropped
            # all three as stacked junk. Each keeps a 40 ms step after the word before it.
            for a, b in zip(ordered, ordered[1:]):
                if b.t > a.t + 0.05 and heard_t[b.i] < heard_t[a.i] + 0.04:
                    heard_t[b.i] = heard_t[a.i] + 0.04
            for tok in ordered:
                src = heard_t[tok.i]
                k = next((k for k in range(lo_k, hi_k) if src < plan.segments[k].end_s - 1e-6), None)
                if k is None or (sil is None and src < plan.segments[k].start_s - 1e-6):
                    continue                  # outside the cut (transcript-only: the old rule)
                seg = plan.segments[k]
                src = max(src, seg.start_s)
                t = max(last_t, starts[k] + src - seg.start_s)
                tok_e = tok.e if heard_t[tok.i] >= tok.t else heard_t[tok.i] + 0.02   # a word moved back ends there
                e = starts[k] + min(max(tok_e, src + 0.04), seg.end_s) - seg.start_s
                plan.word_stream.append({"i": tok.i, "src_t": round(src, 3), "tx_t": round(tok.t, 3), "t": round(t, 3),
                                         "e": round(max(e, t + 0.04), 3), "w": censor(tok.w),
                                         "probability": tok.probability, "aligned": tok.aligned,
                                         "speaker_status": "attributed_unverified" if (speakers or {}).get(tok.i,"unknown") != "unknown" else "unknown",
                                         "speaker": (speakers or {}).get(tok.i, "unknown")})
                last_t = t
        plan.body_text = censor(" ".join(line.text for line in cold_lines + kept_lines))

        def job_text(job: str, fallback: list[int]) -> str:
            ks = sorted({int(k) for b in strategy.get("beats") or [] if str(b.get("job")).lower() == job
                         for k in b.get("lines") or [] if int(k) in kept}) or fallback
            return censor(" ".join(lines[k].text for k in ks))

        hook_ids = strategy.get("hook_lines") or []
        plan.story = {"viewer_question": str(strategy.get("viewer_question") or ""),
                      "hook_line": (censor(" ".join({**shown, **shown_cold}.get(k, lines[k]).text
                                                    for k in hook_ids)) if hook_ids
                                    else job_text("hook", [order[0]])),
                      "payoff_line": job_text("payoff", list(range(ending, ending_last + 1)))}
        # The openings the brain passed over, kept with the Short so a later
        # Studio read can check the choice against the real swipe rate
        # (research/AUDIENCE_LESSONS.md).
        alternatives = []
        for alt in strategy.get("hook_alternatives") or []:
            k = alt.get("line") if isinstance(alt, dict) else None
            if type(k) is int and 0 <= k < len(lines):
                alternatives.append({"line": k, "start_s": round(lines[k].start, 3), "text": censor(lines[k].text),
                                     "speaker": _line_speaker(lines[k], speakers),
                                     "why_not": censor(str(alt.get("why_not") or ""))[:300]})
        if alternatives:
            plan.story["hook_alternatives"] = alternatives
        if strategy.get("opening_check"):
            plan.story["opening_check"] = strategy["opening_check"]
        if strategy.get("opening"):
            opening = dict(strategy["opening"])
            if opening.get("mode") == "narrated":
                support = opening.get("support_lines") or []
                if not support or any(type(k) is not int or not 0 <= k < len(lines) for k in support):
                    raise ValueError("narrated opening needs valid source lines from this hearing")
                opening["source_evidence"] = [{"line": k, "start_s": lines[k].start,
                    "end_s": lines[k].end, "text": censor(lines[k].text)} for k in support]
            plan.story["opening"] = opening
        visual_moments = [
            {"start_s": event["start_s"], "end_s": event["end_s"],
             "detail": censor(_CF_LINK.sub("[source evidence]", event["text"])), "evidence": event["evidence"]}
            for event in _verified_visual_events(str(case.get("case_file") or "")[:CASE_FILE_MAX_CHARS], lines, case_key)
            if any(segment.start_s < event["end_s"] and segment.end_s > event["start_s"]
                   for segment in plan.segments)
        ]
        if visual_moments:
            plan.story["visual_moments"] = visual_moments
        lo_t, hi_t = kept_lines[0].start, kept_lines[-1].end
        plan.omissions = [{"start_s": lines[k].start, "end_s": lines[k].end, "text": censor(lines[k].text),
                           "reason": omitted.get(k, "left out by the edit")}
                          for k in range(len(lines))
                          if k not in kept and k not in cold and lo_t <= lines[k].start <= hi_t]
        verify_same_case(plan, case_key, case)
        # The transcript preview only locates the region for measured alignment
        # and the creative edit. Overlapping ASR/fill words are not final cuts.
        # The selected edit still checks every boundary after alignment.
        plan.interior_cuts = verify_banger(plan, words, case, c, length_checked=not brain_trims,
                                          edges_checked=not brain_trims)
        plan.qc = [{"gate": g, "ok": True} for g in
                   ("banger_inside", "opens_on_source_exchange" if speakers else "opens_on_banger_start",
                    "ends_on_" + ending_kind, "cold_open_then_chronological" if cold else "chronological",
                    "fits_a_short", "whole_lines") if not brain_trims or g not in ("fits_a_short", "whole_lines")]
        plan.notes = plan.notes + [f"Built around {anchor_name} {b0:.1f}-{b1:.1f} ({flavour}, score {banger.get('score')}): "
                      + (f"cold open on the hook ({plan.cold_open['text'][:60]!r}), then " if cold else "")
                      + f"{len(order)} line(s) kept, {len(plan.omissions)} omitted, ending on the {ending_kind}"
                      + ("; one cut skips the second exchange before it." if second_exchange else "."),
                      f"Speakers: {plan.speakers_method}. Punch-in lines: {len(chosen)}."]
        plan.ok = True
    except ShortPlanError as exc:
        plan.ok = False
        plan.refusal = str(exc)
    return plan


def viability(case: dict, case_key: str, words: Sequence[Word], cfg: dict | None = None) -> dict:
    """Can this hearing become a Short with a hook and a payoff? Judged BEFORE any download.

    The same transcript-only plan `plan_short` builds as step 1 of a render
    (no audio, no speakers, no brain), so a hearing the render would HOLD is
    known at pick time - oL6lV6gCyOc:5182 was downloaded and its long-form
    rendered, then the Short held on "16.4 s of exchange available".
    On top of the plan: a real line (not an acknowledgment or scheduling) must
    start inside the first HOOK_S of the Short, and the ending must say
    something. Speakers are unknown here; the renderer's stranger check accepts
    any source speaker whose complete opening makes the situation clear.
    """
    plan = plan_short(case, case_key, words, cfg, brain_trims=bool((cfg or {}).get("brain_edit", True)))
    out = {"ruleset": RULESET, "ok": False, "reason": plan.refusal,
           "duration_s": round(plan.duration_s, 1), "hook": None, "payoff": None}
    if not plan.ok:
        return out

    def real(text: str) -> bool:
        return len(_ntok(text)) >= 3 and not _ACK.fullmatch(text) and not _PROCEDURE.search(text)

    def heard_at(beat: dict) -> float:
        return next((w["t"] for w in plan.word_stream if w["src_t"] >= beat["start_s"] - 0.05), math.inf)

    hook = next((b for b in plan.beats if real(b["text"]) and heard_at(b) <= HOOK_S), None)
    payoff = (plan.anchor or {}).get("note") or ""
    if (plan.anchor or {}).get("kind") == "catch" and len(_ntok(payoff)) < 3:
        payoff = str((case.get("banger") or {}).get("end_quote") or payoff)   # the caption split the catch line
    out.update(hook=hook["text"] if hook else plan.beats[0]["text"], payoff=payoff,
               payoff_kind=(plan.anchor or {}).get("kind"))
    if hook is None:
        out["reason"] = f"no hook in the first {HOOK_S:.0f} s: the Short would open on {out['hook']!r}"
    elif not real(payoff):
        out["reason"] = f"no payoff: the Short would end on {payoff!r}"
    else:
        out["ok"], out["reason"] = True, ""
    return out


def _brain_cut(choose, lines, rule_kept, opener, ending_last, window, speakers,
               dur, lo_s, hi_s, words=None, watch=None, hook_request=None, case_file=None, case_key=None,
               cut_offer=None, cut_omit=None, repair_request=None, cold_check=None):
    """Ask the brain for the cut; keep it only if every guardrail holds.
    In a repair (`repair_request`) a rejected or unavailable brain cut is refused with the
    guardrail's reason: the rule cut around the stored banger ignores the request and the
    offered lines and would be a different Short (games repair, 2026-10-07).
    Each run of adjacent lines counts as one stretch. Returns (keep, note,
    strategy, cold open lines); strategy is {} when the rule cut stands.
    `case_file`: the CASE_FILE.md text; each row it quotes carries a
    `case_file` tag naming the item ("Boyd's strongest line 1")."""
    # The whole hearing, not just the banger: the best ending is often minutes
    # after the rule editor's, and the catch that earns the payoff is often
    # minutes before it. Of3WRJrWw0U:6925 (2026-09-29) saw only 90 s back, so
    # the "Drugs." / meth-yesterday exchange 3 minutes earlier never reached
    # the brain and the Short shipped at 19 s. Nathan: "why was it so short
    # there wasnt anything else u could have added". Capped by distance from
    # the opener so the brief stays readable.
    # ...and forward to the END of the hearing: P12xYrfnaeU:2236 (2026-09-29) held
    # because Boyd's strongest line, the ruling 17 minutes after the moment ("I don't
    # know what people don't understand when I say no contact"), sat past the old
    # opener + 480 s reach, so the brain only had the lawyer's cross to open on.
    lo_t = lines[opener].start - float(BANGER_DEFAULTS["story_lookback_s"])
    hi_t = max(lines[ending_last].end + 20.0,
               lines[opener].start + float(BANGER_DEFAULTS["story_lookahead_s"]))
    # the audio matcher ran when any word carries aligned=True; without it a
    # word's "not heard" means nothing
    heard_known = any(getattr(w, "aligned", False) for w in words or [])
    cands = [k for k in range(len(lines)) if lines[k].window == window and lo_t <= lines[k].start <= hi_t
             and not _mumbled(lines[k], words, heard_known)
             and not any(float(a) <= lines[k].start < float(b) for a,b in cut_omit or [])]
    in_window = [k for k in range(len(lines)) if lines[k].window == window]
    cited = {}
    visual_events = []
    if case_file:
        window_lines = [lines[k] for k in in_window]
        cited = _case_file_citations(case_file, window_lines, case_key)
        cited = {in_window[j]: tags for j, tags in cited.items()}
        visual_events = _verified_visual_events(case_file, window_lines, case_key)
        for event in visual_events:
            event["lines"] = [in_window[j] for j in event["lines"]]
            event["quoted_lines"] = [in_window[j] for j in event["quoted_lines"]]
        # A verified event must reach the editor even outside the finder moment's
        # lookback. Only this hearing's actual, audible transcript rows are added.
        cands = sorted(set(cands) | {k for event in visual_events for k in event["lines"]
                                     if not _mumbled(lines[k], words, heard_known)})
    # lines a repair names (`--offer T`) always reach the editor, however far from the moment
    offered = {k for k in in_window for t in (cut_offer or [])
               if lines[k].start - 0.3 <= float(t) <= lines[k].end + 0.3}
    cands = sorted(set(cands) | offered)
    # A reviewed omission (cut_omit) is never offered, however the line got in: the burrito case file's
    # verified visual moment 12330.72-12353.92 re-added the omitted "cigar time..." and "reac" rows
    # (2026-10-07), and the brain, counting rows, kept them in place of counsel's ending.
    cands = [k for k in cands if not any(float(a) <= lines[k].start < float(b) for a, b in cut_omit or [])]
    if len(cands) > MAX_BRIEF_LINES:
        # nearest to the moment, but every line the case file quotes (and its
        # neighbours) always reaches the brain, however far away it is
        # an offered line brings its neighbours like a cited one: --offer names where a stretch starts, and
        # games (2026-10-07) lost counsel's "...either deferred or regular ... appropriate" (the line after
        # the offered "I'd ask the court to") and "And that's my issue" (between two offered lines) to the cap
        must = {j for k in set(cited) | offered for j in range(k - 2, k + 3) if j in set(cands)} | offered
        near = sorted((k for k in cands if k not in must),
                      key=lambda k: abs(lines[k].start - lines[opener].start))
        cands = sorted(must | set(near[:max(0, MAX_BRIEF_LINES - len(must))]))
    # No rule-editor hints on the rows: the hearing and the case file decide
    # where to open and stop, and the rule cut is only the fallback when the
    # brain's fails. The case file's own citations are knowledge, not rules:
    # a row it quotes says which item ("Boyd's strongest line 1"), so its
    # source-second times need no arithmetic against line numbers.
    cites = cited
    rows = [{"n": k, "speaker": _line_speaker(lines[k], speakers),
             "start_s": round(lines[k].start, 3), "end_s": round(lines[k].end, 3),
             "seconds": round(lines[k].end - lines[k].start, 1), "text": censor(lines[k].text),
             **({"case_file": "; ".join(cites[k])} if k in cites else {})}
            for k in cands]

    def stretches(keep: set[int]) -> list[float]:
        """Output seconds between story cuts (a skipped line). A trimmed pause
        inside a run of adjacent lines is not counted: counting them rejected
        every brain cut on bHAuH5U4NYI:8338 once dead air was trimmed on the
        measured audio, and the rule cut shipped a paperwork opener. How
        tight pros trim pauses is being measured (spec/REVERSE_EDIT.md)."""
        runs: list[list[int]] = []
        for k in sorted(keep):
            if runs and k == runs[-1][-1] + 1:
                runs[-1].append(k)
            else:
                runs.append([k])
        return [dur(set(r)) for r in runs]

    error = ""
    cold_checks: list[dict] = []
    for _ in range(3):
        try:
            picked = choose(rows, error)
        except Exception as exc:  # noqa: BLE001 - the brain is optional; the rule cut stands
            if repair_request:
                raise ShortPlanError(f"repair refused: the edit brain is unavailable ({type(exc).__name__}: "
                                     f"{exc}); a repair never substitutes the rule cut") from exc
            return rule_kept, f"Edit: rule cut (brain edit unavailable: {type(exc).__name__}: {exc})", {}, []
        picked = picked or {}
        named = []
        for k in picked.get("keep") or []:
            try:
                named.append(int(k))
            except (TypeError, ValueError):
                continue
        unoffered = sorted(set(named) - set(cands))
        if unoffered:
            # The rows skip numbers (omitted or unheard lines are not offered). Silently dropping the
            # unknown numbers shifted a counted range onto the wrong lines (burrito repair, 2026-10-07).
            near = ", ".join(f"{k}@{lines[k].start:.2f}" for k in cands
                             if any(abs(k - u) <= 2 for u in unoffered))
            error = (f"keep names line(s) {unoffered} that were not offered - the numbered rows skip numbers, "
                     f"so take each line's own n (and start_s) instead of counting a range; "
                     f"offered rows near them: {near}")
            continue
        keep = set(named)
        requested = False
        if hook_request and keep:
            # Nathan named the hook (boyd run --hook): it opens the Short
            span = _requested_lines(hook_request, lines, cands)
            if not span:
                return rule_kept, f"Edit: requested hook {hook_request!r} is not a line near the banger", {}, []
            picked["hook_line"], picked["hook_end"] = span[0], span[-1]
            requested = True
            if span[-1] > max(keep):
                keep |= {j for j in cands if max(keep) < j <= span[-1]}
        planned = {int(k) for beat in (picked.get("strategy") or {}).get("beats") or []
                   for k in beat.get("lines") or [] if int(k) in cands}
        if not keep:
            error = "no lines kept"
            continue
        problems = []
        cold, story, how = _arrange_hook(picked.get("hook_line"), keep, cands, lines, speakers, words, dur,
                                         picked.get("hook_end"), trusted_end=requested, visual_events=visual_events)
        if not story:
            error = "keep holds nothing but the hook" if cold else how
            continue
        order = sorted(story)
        # Never end mid-sentence: a last line that runs straight on (<= 1 s)
        # into the next takes it too, up to 3 lines (h0UH9b8ymco:2000 ended
        # on "...so far I haven't seen any studies that says").
        for _ in range(3):
            last, nxt = order[-1], order[-1] + 1
            if (_ends_sentence(lines[last], words) or nxt not in cands or lines[nxt].window != lines[last].window
                    or lines[nxt].start - lines[last].end > 1.0):
                break
            story.add(nxt)
            order.append(nxt)
        # In a repair the edges grow only by short lines: a 14 s rant the brain had left out came back
        # because "walk" had no sentence end (mother repair run 1, 2026-10-07). A longer line is not added;
        # the mid-sentence check below sends the brain the reason instead.
        _repair_stretch_edges(story, set(cands), lines, words, opener, dur,
                              max_line_s=REPAIR_EDGE_MAX_S if repair_request else None)
        order = sorted(story)
        # Repair, don't reject: a trailing question or fragment is trimmed off
        # the brain's otherwise good cut (h0UH9b8ymco:2000: the brain ended on
        # a probation question three times and the unchecked rule cut shipped).
        # A question the cold-open hook answers is the loop, not a bad ending
        # (Of3WRJrWw0U:6925 re-run 2026-09-29: the brain ended on "How long do
        # I have to be gone?" to loop into "This is why you're going in
        # custody"; the trim cut it and the Short ended on "this is going to
        # help you"). Only with a cold open, and only someone else's question -
        # Boyd's own question at the end is still unanswered (h0UH9b8ymco:2000).
        def loop_question(k: int) -> bool:
            text = lines[k].text.strip()
            return (bool(cold) and _line_speaker(lines[k], speakers) != _line_speaker(lines[cold[0]], speakers)
                    and (text.endswith("?") or bool(_QUESTION_START.match(text)))
                    and not (_DANGLING.search(text) or _SETUP_END.search(text)) and len(text.split()) >= 3)

        # A short answer to the question right before it is the payoff, not a
        # fragment: h0UH9b8ymco:11381 (2026-10-01) - Boyd: "What are the results
        # going to be?" / him: "Dirty, man." The under-3-words rule trimmed the
        # answer, then the question, and the Short ended on the set-up.
        def short_answer(k: int) -> bool:
            text = lines[k].text.strip()
            p = k - 1
            return (p in story and p >= 0 and lines[p].window == lines[k].window
                    and lines[p].text.strip().endswith("?") and lines[k].start - lines[p].end <= 4.0
                    and _line_speaker(lines[k], speakers) not in ("unknown", _line_speaker(lines[p], speakers))
                    and not text.endswith("?") and not _QUESTION_START.match(text)
                    and not (_DANGLING.search(text) or _FRAGMENT_END.search(text) or _SETUP_END.search(text)))

        def last_sentence(order: list[int]) -> str:
            """The kept tail read as one sentence: the transcript split counsel's "...proceed with the" /
            "charge." into two lines, the 1-word tail failed the 3-word rule, then the dangling "the" did,
            and the Short ended two lines early (burrito repair, 2026-10-07)."""
            i = len(order) - 1

            def text_ends(line: _Line) -> bool:
                # A requested cut point (--break-at, forced_end) ends the thought - unless the line stops on a
                # word that cannot end one: burrito run 3's "...proceed with the" still joins "charge.", while
                # target's "...do you understand" / "yes ma'am" / "all right I'm going to find you guilty..."
                # stay three thoughts (2026-10-07: joined, the span started "when really what..." and read as
                # a question, and the sentence was trimmed off the Short).
                last = line.words[-1]
                if _END.search(last.w) or (words is not None and getattr(words[last.i], "sent_end", False)):
                    return True
                text = line.text.strip()
                return bool(getattr(line, "forced_end", False)) and not (_DANGLING.search(text)
                                                                         or _FRAGMENT_END.search(text))
            while (i > 0 and order[i - 1] == order[i] - 1 and lines[order[i]].window == lines[order[i - 1]].window
                   and lines[order[i]].start - lines[order[i - 1]].end <= 1.0
                   and not text_ends(lines[order[i - 1]])):
                i -= 1
            return " ".join(lines[k].text.strip() for k in order[i:])

        def ending_bad(order: list[int]) -> bool:
            """_bad_ending on the last sentence; a question is read off that sentence's own end ("?"),
            not off a "what" somewhere in the first words of a long joined span."""
            text = last_sentence(order)
            if text == lines[order[-1]].text.strip() or text.endswith("?"):
                return _bad_ending(text)
            return bool(_DANGLING.search(text) or _FRAGMENT_END.search(text) or _SETUP_END.search(text)
                        or len(text.split()) < 3)

        while (len(order) > 1 and ending_bad(order) and not loop_question(order[-1])
               and not short_answer(order[-1])):
            story.discard(order.pop())
        d = dur(story) + (dur(set(cold)) if cold else 0.0)
        spans = ([dur(set(cold))] if cold else []) + stretches(story)
        cuts_at = [sum(spans[:i + 1]) for i in range(len(spans) - 1)]
        dense = max((sum(1 for c in cuts_at if x <= c < x + 10.0) for x in cuts_at), default=0)
        short = [round(x, 1) for x in spans[:-1] if x < 1.8]
        if dense > 2:
            problems.append(f"{dense} cuts inside 10 s of the Short - max 2; "
                            "keep longer stretches")
        if len(short) > 1:
            problems.append(f"stretches of {short} s between cuts are too short to follow")
        opening = cold[0] if cold else order[0]
        for k in ([cold[0]] if cold else []) + order:
            p = k - 1
            if k == opening and _lead_len(lines[k]):
                continue              # "all right ..." starts a new thought; the filler is trimmed off
            if (k != opener and p >= 0 and (p not in story or (cold and k == cold[0]))
                    and not lines[k].reviewed_start
                    and lines[p].window == lines[k].window
                    and lines[k].start - lines[p].end <= 1.0 and not _ends_sentence(lines[p], words)):
                if cold and k == cold[0]:
                    # a cold open always needs its own sentence start: "keep line p too" can never satisfy this
                    # (the cold open plays first, whatever the story keeps), so the old message sent the brain round
                    # the same failure three times (XiWwYFPhPn0:10206, 2026-10-04: the transcript split Boyd's
                    # sentence across lines 156/157)
                    problems.append(f"the cold open starts mid-sentence at line {k} ('{censor(lines[k].text)[:40]}'): "
                                    f"set hook_line to {p}, where that sentence starts, or open on a line that "
                                    "starts a sentence")
                else:
                    problems.append(f"line {k} starts mid-sentence ('{censor(lines[k].text)[:40]}'): "
                                    f"keep line {p} too or start elsewhere")
        # ...and never STOP mid-sentence at an interior cut: D1KUxuqopi0:13006
        # (2026-09-29) cut "I will not give you any" straight into the
        # defendant's next line.
        for k in order[:-1]:
            n = k + 1
            if (n not in story and n < len(lines) and lines[n].window == lines[k].window
                    and lines[n].start - lines[k].end <= 1.0 and not _ends_sentence(lines[k], words)):
                problems.append(f"line {k} ends mid-sentence at a cut ('{censor(lines[k].text)[-40:]}'): "
                                f"keep line {n} too or end the stretch elsewhere")
        first = cold or [k for k in _complete_hook(lines, _hook_span(lines, order[0], speakers, words),
                                                   speakers, words, cands) if k in story]
        if not cold and isinstance(picked.get("hook_end"), int):
            wider = list(range(order[0], picked["hook_end"] + 1))
            if (wider and set(wider) <= story and _visual_hook_context(wider, visual_events)
                    and not _hook_end_ok(lines, wider, speakers, cands, visual_events)):
                first = wider
        hook_bad = hook_problem([lines[k] for k in first], speakers)
        if hook_bad:
            # the retry must not read this as "earlier lines cannot be kept"
            # (Of3WRJrWw0U:6925: the brain dropped the catch for that reason)
            problems.append(hook_bad + " - set hook_line to a clear source-backed line; it plays first as a cold open "
                            "and earlier lines you keep still play after it")
        last_text = last_sentence(order)
        if _DANGLING.search(last_text):
            problems.append(f"the cut ends mid-choice on '{last_text[-40:]}' - finish the thought")
        elif (_FRAGMENT_END.search(last_text) or len(last_text.split()) < 3) and not short_answer(order[-1]):
            # captions without punctuation hide sentence ends (bHAuH5U4NYI:8338
            # ended on "and you can't")
            problems.append(f"the cut ends on a fragment '{last_text[-40:]}' - end on a complete statement")
        joined = last_text != lines[order[-1]].text.strip()
        if ((last_text.endswith("?") or (_QUESTION_START.match(last_text) and not joined)
             or _SETUP_END.search(last_text)) and not loop_question(order[-1])):
            # h0UH9b8ymco:2000 ended on "is there anything that you have not
            # been given by probation..." - a question is not a payoff
            problems.append(f"the cut ends on a question '{last_text[:40]}' - end on the consequence or Boyd's burn")
        if d < lo_s:
            problems.append(f"the kept lines play {d:.1f} s - too short to hold a hook and a payoff")
        if d > hi_s:
            problems.append(f"the kept lines play {d:.1f} s - past the {hi_s:.0f} s Shorts limit")
        if planned and not planned <= keep:
            problems.append(f"keep leaves out lines of your own beats: {sorted(planned - keep)}")
        if problems:
            error = "; ".join(problems)
            continue
        if cold_check is not None:
            opening = " ".join(lines[k].text.strip() for k in first)
            try:
                verdict = cold_check(opening) or {}
            except Exception as exc:  # noqa: BLE001 - an unrun check never passes an opening
                verdict = {"pass": False, "missing": "", "reason": f"the cold check could not run ({type(exc).__name__})",
                           "error": True}
            check = {"line": censor(opening), "pass": bool(verdict.get("pass")),
                     "missing": str(verdict.get("missing") or ""), "reason": str(verdict.get("reason") or ""),
                     "version": COLD_CHECK_VERSION}
            cold_checks.append(check)
            if not check["pass"]:
                alts = [a.get("line") for a in (picked.get("strategy") or {}).get("hook_alternatives") or []
                        if isinstance(a, dict) and type(a.get("line")) is int]
                error = (f"the opening line fails the stranger test: {check['line'][:80]!r} - "
                         f"{check['missing'] or check['reason']}. Open instead on a line that says who is involved "
                         f"and what is happening, for example one of your hook_alternatives {alts}")
                continue
        strategy = dict(picked.get("strategy") or {}, hook_lines=first)
        if cold_checks:
            strategy["opening_check"] = {**cold_checks[-1], "tries": cold_checks}
        note = (f"Edit: brain ({EDIT_VERSION}) kept {len(story) + len(set(cold) - story)} line(s), {d:.1f} s; "
                f"hook: {how}; question: {strategy.get('viewer_question', '')}; beats: "
                + " > ".join(str(b.get("job")) for b in strategy.get("beats") or [])
                + f"; {picked.get('reason', '')}")
        if watch is None:
            return story, note, strategy, cold
        try:
            seen = watch([{"n": k, "speaker": _line_speaker(lines[k], speakers), "text": censor(lines[k].text),
                           "seconds": round(lines[k].end - lines[k].start, 1)}
                          for k in cold + order])
            score = int(seen.get("score", 0))
        except Exception as exc:  # noqa: BLE001 - the viewer pass is advisory when it cannot run
            return story, note + f"; viewer pass unavailable ({type(exc).__name__})", strategy, cold
        # Advisory only (2026-09-28): the viewer pass scored the rivals' own
        # winners a median 5/10 and the 6.3M-view Short 3/10, and re-planning
        # to satisfy it made our cuts longer. It is recorded, never obeyed,
        # until it can tell winners from flops.
        return story, note + f"; viewer {score}/10 ({seen.get('why', '')})", strategy, cold
    if cold_checks and not cold_checks[-1]["pass"]:
        raise ShortPlanError(f"HOLD: no opening passed the stranger test after 3 tries - last "
                             f"{cold_checks[-1]['line'][:80]!r}: {cold_checks[-1]['missing'] or cold_checks[-1]['reason']}")
    if repair_request:
        raise ShortPlanError(f"repair refused: the edit brain's cut failed its guardrails after 3 tries "
                             f"({error}); a repair never substitutes the rule cut")
    # The rule cut carries no hook or ending judgement; it never ships a Short
    # that opens on filler or ends on a question/fragment - hold instead.
    order = sorted(rule_kept)
    bad = hook_problem([lines[order[0]]], speakers) or (
        f"ends on '{lines[order[-1]].text[-40:]}'" if _bad_ending(lines[order[-1]].text) else None) or next(
        (f"stops mid-sentence at a cut ('{censor(lines[k].text)[-40:]}')" for k in _dangling_at_cut(rule_kept, lines, words)),
        None)
    if bad:
        raise ShortPlanError(f"no usable edit: the brain cut was rejected ({error}) and the rule cut {bad}")
    return rule_kept, f"Edit: rule cut (brain cut rejected: {error})", {}, []


def _repair_stretch_edges(story: set[int], cands: set[int], lines, words, opener: int, dur,
                          max_gap_s: float = 2.5, max_line_s: float | None = None) -> None:
    """Grow the brain's kept lines in place instead of rejecting them for joins it can be told to fix.

    A stretch that starts mid-sentence takes the line before it, one that stops mid-sentence at a cut takes
    the line after it, and two stretches separated only by a short skipped span (<= max_gap_s, e.g. "Yes,
    ma'am.") are joined. pKdJDrkhCsg:7375 (2026-10-04): all three brain tries were rejected for "keep line 69
    too" and cut density, and the 18 s rule cut shipped without the rings, the tattoos and the "meal in court"
    line the brain had chosen. A deliberately choppy pick (longer skipped lines) is still rejected below."""
    for _ in range(8):
        order = sorted(story)
        grown: set[int] = set()
        for i, k in enumerate(order):
            p, n = k - 1, k + 1
            if (k != opener and p >= 0 and p not in story and p in cands and lines[p].window == lines[k].window
                    and not lines[k].reviewed_start
                    and (max_line_s is None or dur({p}) <= max_line_s)
                    and lines[k].start - lines[p].end <= 1.0 and not _ends_sentence(lines[p], words)
                    and not (i == 0 and _lead_len(lines[k]))):
                grown.add(p)
            if (i < len(order) - 1 and n not in story and n in cands and lines[n].window == lines[k].window
                    and (max_line_s is None or dur({n}) <= max_line_s)
                    and lines[n].start - lines[k].end <= 1.0 and not _ends_sentence(lines[k], words)):
                grown.add(n)
            if i < len(order) - 1:
                gap = set(range(k + 1, order[i + 1]))
                # A skipped run of whole sentences (3+ words, a sentence end on both sides) is a deliberate
                # omission, not a stray acknowledgement: QfKjHJ1A4KM:8182 (2026-10-05) re-added "He was quite
                # wasted." here after Nathan and the brain had both cut it.
                whole = (gap and _ends_sentence(lines[k], words) and _ends_sentence(lines[max(gap)], words)
                         and sum(len(lines[j].words) for j in gap) >= 3)
                if gap and not whole and gap <= cands and dur(gap) <= max_gap_s and all(
                        lines[j].window == lines[k].window for j in gap):
                    grown |= gap
        if not grown:
            return
        story |= grown


_FILLER = {"um", "uh", "er", "ah", "hmm", "mm", "mhm", "like"}


def _mumbled(line: _Line, words: Sequence[Word] | None, heard_known: bool = True) -> bool:
    """A short line that is mostly mumble: fillers, stammered repeats, and
    words the audio matcher never heard (AWord.aligned False - the caption
    guessed them). Nathan 2026-09-29 on bHAuH5U4NYI:8338: after Boyd's "why
    are you using drugs on this probation" it should cut straight to "I was
    just a little stressed out"; the Short kept "this this curent um positive
    testing". Such lines are never offered to the edit."""
    toks = line.words
    if not toks or len(toks) > 10:
        return False
    bad, prev, run, best = 0, None, 0, 0
    for t in toks:
        w = t.w.lower().strip(".,?!'\"")
        # only a word the aligner listened to can be "not heard": outside the
        # aligned region (AWord.measured False) the brain still needs the line
        heard = (not heard_known or words is None or t.i >= len(words)
                 or bool(getattr(words[t.i], "aligned", True))
                 or not getattr(words[t.i], "measured", True))
        if w in _FILLER or w == prev or not heard:
            bad += 1
            run = 0
        else:
            run += 1
            best = max(best, run)
        prev = w
    # Three heard real words in a row are speech, whatever junk the captions stacked in front of them: QfKjHJ1A4KM:8605
    # "I I'm didn't like explaining my situation" (four caption words on one instant, unheard) hid the line Nathan chose
    # for the poll-worker opening from the editor, twice (2026-10-05).
    return bad >= 2 and bad / len(toks) >= 0.33 and best < 3


def _bad_ending(text: str) -> bool:
    """A last line that is not a statement: a question, a dangling
    connector/modal ("and you can't"), or under 3 words."""
    text = text.strip()
    return bool(text.endswith("?") or _QUESTION_START.match(text) or _DANGLING.search(text)
                or _FRAGMENT_END.search(text) or _SETUP_END.search(text) or len(text.split()) < 3)


def _lead_len(line: _Line, pattern: re.Pattern = None) -> int:
    """Leading filler tokens ("all right", "okay", "well") before the first
    real word. With a pattern, every token may match (a connector-only line)."""
    n, stop = 0, len(line.words) - (pattern is None)
    while n < stop and (pattern or _LEAD_FILLER).match(line.words[n].w):
        n += 1
    return n


def _trim_lead(line: _Line, pattern: re.Pattern = None) -> _Line:
    n = min(_lead_len(line, pattern), len(line.words) - 1)
    return _Line(line.words[n:], line.window, line.complete) if n else line


def _dangling_at_cut(kept: set[int], lines: list[_Line], words: Sequence[Word] | None = None) -> list[int]:
    """Kept lines (not the last) that stop mid-sentence where the cut drops the next line of the same stretch."""
    order = sorted(kept)
    return [k for k in order[:-1]
            if k + 1 not in kept and k + 1 < len(lines) and lines[k + 1].window == lines[k].window
            and lines[k + 1].start - lines[k].end <= 1.0 and not _ends_sentence(lines[k], words)]


def _drop_dangling_stubs(kept: set[int], lines: list[_Line], words: Sequence[Word] | None = None,
                         max_words: int = 3) -> set[int]:
    """The rule cut joins two stretches at the Shorts length limit and can keep the first word of a sentence
    whose rest it drops: 3R_YVVGgCn4:8052 (2026-10-01) played "...that was my personal. I" and cut straight to
    Boyd's "Either you're going to be going to prison". A stub of a few words is dropped; a longer line that
    stops mid-sentence is left for the hold (the brain path's check, and the rule cut's fallback below)."""
    out = set(kept)
    for k in _dangling_at_cut(out, lines, words):
        if len(lines[k].words) <= max_words:
            out.discard(k)
    return out


def _ends_sentence(line: _Line, words: Sequence[Word] | None = None) -> bool:
    last = line.words[-1]
    if getattr(line, "forced_end", False):
        return True
    # A discarded standalone "all right" is a discourse acknowledgement,
    # even when quiet auto-captions carry no punctuation. It does not make
    # the following complete ruling a continuation of an unheard sentence.
    if re.fullmatch(r"all right|alright", line.text.strip().lower()):
        return True
    return bool(_END.search(last.w)) or bool(words is not None and getattr(words[last.i], "sent_end", False))


def _hook_span(lines: list[_Line], k: int, speakers: dict | None, words: Sequence[Word] | None = None,
               max_s: float = 12.0) -> list[int]:
    """Line k through the end of its sentence: the captions break Boyd's
    question on a pause ("... to go in to obtain" / "food?")."""
    span = [k]
    who = _line_speaker(lines[k], speakers)
    while not _ends_sentence(lines[span[-1]], words) and span[-1] + 1 < len(lines):
        n = span[-1] + 1
        if (lines[n].window != lines[k].window or lines[n].start - lines[span[-1]].end >= 0.8
                or lines[n].end - lines[k].start > max_s or _line_speaker(lines[n], speakers) != who):
            break
        span.append(n)
    return span


def _requested_lines(text: str, lines: list[_Line], cands: list[int]) -> list[int]:
    """The consecutive candidate lines that say the requested words, in
    order (a request can span a line break: "Deputy Laura ... handcuffs")."""
    want = re.findall(r"[a-z']+", text.lower())
    words_of = {k: re.findall(r"[a-z']+", lines[k].text.lower()) for k in cands}
    for k in cands:
        if not want or words_of[k][:1] != want[:1]:
            continue
        span, got = [k], list(words_of[k])
        while len(got) < len(want) and span[-1] + 1 in words_of:
            span.append(span[-1] + 1)
            got += words_of[span[-1]]
        if got[:len(want)] == want:
            return span
    return []


def hook_problem(first: Sequence[_Line], speakers: dict | None) -> str | None:
    """Why the Short's opening is not a hook, or None. The brain picked the
    line; this rejects only what is plainly not one: unknown supplied speaker evidence,
    under a second of speech, a greeting, paperwork or an acknowledgment."""
    if not first:
        return "the Short has no opening line"
    first = [_trim_lead(first[0])] + list(first[1:])
    text = " ".join(line.text for line in first)
    who = _line_speaker(first[0], speakers)
    if speakers and who == "unknown":
        return f"the opening line ('{censor(text)[:50]}') has unknown source speaker evidence"
    if first[-1].end - first[0].start < 1.0:
        return f"the opening line ('{censor(text)[:50]}') is too short to hook"
    if _ACK.fullmatch(text.strip()) or _PROCEDURE.search(text) or _PAPERWORK.search(text):
        return f"the Short opens on filler or paperwork ('{censor(text)[:50]}')"
    return None


HOOK_CONTINUE_S = 0.5      # the same speaker running on within this is the same thought
HOOK_THOUGHT_MAX_S = 8.0   # ...and the completed hook stays one breath


def _complete_hook(lines: list[_Line], span: list[int], speakers: dict | None,
                   words: Sequence[Word] | None = None, cands: Sequence[int] | None = None) -> list[int]:
    """The hook as a complete thought: when the same speaker runs straight on
    (within HOOK_CONTINUE_S) with the next sentence of the same point, the
    hook takes that sentence too - one more, never past HOOK_THOUGHT_MAX_S.
    Of3WRJrWw0U:6925 (2026-09-29) opened on "This is why you're going in
    custody." and cut "You are extremely high today." until Nathan forced it
    with --hook. Not a new thought: a '>>' turn, "all right"/"okay"/"now",
    an acknowledgment, paperwork or reporting instructions."""
    if not span:
        return span
    last, n = span[-1], span[-1] + 1
    if n >= len(lines) or (cands is not None and n not in cands):
        return span
    nxt = lines[n]
    if (nxt.window != lines[last].window or nxt.start - lines[last].end > HOOK_CONTINUE_S
            or _line_speaker(nxt, speakers) != _line_speaker(lines[span[0]], speakers)
            or (words is not None and ">>" in str(words[nxt.words[0].i].w))
            or _lead_len(nxt) or _ACK.fullmatch(nxt.text.strip())
            or _PROCEDURE.search(nxt.text) or _PAPERWORK.search(nxt.text)):
        return span
    more = [j for j in _hook_span(lines, n, speakers, words) if cands is None or j in cands]
    if not more or more != list(range(n, more[-1] + 1)):
        return span
    if lines[more[-1]].end - lines[span[0]].start > HOOK_THOUGHT_MAX_S:
        return span
    return span + more


def _visual_hook_context(span: Sequence[int], visual_events: Sequence[dict]) -> bool:
    """The proposed continuous hook belongs to one evidenced moment and quotes it."""
    return bool(span) and any(set(span) <= set(event["lines"]) and span[0] in event["quoted_lines"]
                              for event in visual_events)


def _hook_end_ok(lines: list[_Line], span: list[int], speakers: dict | None, cands: Sequence[int],
                 visual_events: Sequence[dict] = ()) -> str | None:
    """Every line offered, one hearing and one cold open's length. A speaker
    change needs the continuous context of a verified visual observation."""
    if any(j not in cands for j in span):
        return "a line in it was not offered"
    if len({lines[j].window for j in span}) > 1:
        return "it changes hearing"
    if (len({_line_speaker(lines[j], speakers) for j in span}) > 1
            and not _visual_hook_context(span, visual_events)):
        return "it changes speaker"
    if lines[span[-1]].end - lines[span[0]].start > COLD_OPEN_MAX_S - 1.0:
        return f"it runs past {COLD_OPEN_MAX_S - 1.0:.0f} s"
    return None


def _arrange_hook(hook_line: Any, keep: set[int], cands: list[int], lines: list[_Line], speakers: dict | None,
                  words: Sequence[Word] | None, dur, hook_end: int | None = None,
                  trusted_end: bool = False, visual_events: Sequence[dict] = ()) -> tuple[list[int], set[int], str]:
    """(cold open lines, story lines, how). The hook plays first:
      * already where the story starts, or within its first HOOK_S s: the
        story starts exactly on it (the setup before it is dropped);
      * otherwise it is a COLD OPEN - just the hook, a complete thought
        (_complete_hook; the brain's hook_end may close it later) - and the
        story follows in order. It stays at its own place too only when the
        next kept line comes within 2 s of it (that line answers or finishes
        it). A payoff hook is not played twice: the story ends on the line
        before it and the replay loops into it (Nathan 2026-09-29 on
        h0UH9b8ymco:6582: "since you put [the handcuffs] in the beginning you
        dont need to add it to the end").
    `trusted_end`: hook_end is Nathan's own (boyd run --hook) and is not
    checked. A hook that is not a line returns ([], set(), reason)."""
    try:
        k = int(hook_line)
    except (TypeError, ValueError):
        k = None
    if k is None or k not in cands:
        return [], set(), f"hook_line {hook_line!r} is not one of the numbered lines"
    span = _complete_hook(lines, _hook_span(lines, k, speakers, words), speakers, words, cands)
    note = ""
    try:
        end = int(hook_end) if hook_end is not None else None
    except (TypeError, ValueError):
        end = None
    if end is not None and end > span[-1]:
        wider = list(range(k, end + 1))
        bad = None if trusted_end else _hook_end_ok(lines, wider, speakers, cands, visual_events)
        if bad:
            note = f"; hook_end {end} ignored ({bad})"
        else:
            span = wider
    if len(span) > 1:
        note = f" through line {span[-1]}" + note
    before = {j for j in keep if j < span[0]}
    if not before:
        return [], keep | set(span), f"line {k}{note}, the story starts on it"
    if dur(before) <= HOOK_S:
        return [], {j for j in keep if j >= span[0]} | set(span), f"line {k}{note}, setup before it dropped"
    # The cold open is never played again where it was said: the story skips
    # it and runs on to the next kept line. YouTube Studio retention, read
    # 2026-10-07 (research/AUDIENCE_LESSONS.md): every posted Short that
    # replayed its cold open lost the most viewers of the whole video in the
    # 5 s after the replay began - meth (mgGRdGq9j2M) 26% against a 6% norm,
    # stolen car (uXE5ws9JrTU) 16% against 3%, Google (7bzmB2KX0uk) 13%
    # against 7%. Nathan 2026-09-29: "since you put [it] in the beginning you
    # dont need to add it to the end".
    return span, keep - set(span), f"line {k}{note}, cold open"


COLD_OPEN_MAX_S = 15.0
REPAIR_EDGE_MAX_S = 4.0


def verify_cold_open(plan: ShortPlan, words: Sequence[Word]) -> None:
    """The one reordering a Short may make: its declared cold open (the hook,
    one sentence) as the FIRST segments, from later in the hearing than the
    story's start; everything after it plays in source order. No other
    backward jump, no undeclared one, no hook words played twice unless the
    plan says the hook is repeated where it was said."""
    segs, co = plan.segments, plan.cold_open or {}
    jumps = [j for j in range(1, len(segs)) if segs[j].start_s < segs[j - 1].end_s - 1e-6]
    if not jumps:
        if co:
            raise ShortPlanError("a cold open is declared but does not play first")
        return
    if not co:
        raise ShortPlanError("source segments overlap or reorder dialogue")
    if len(jumps) > 1:
        raise ShortPlanError(f"source segments reorder dialogue {len(jumps)} times - only the cold open "
                             "may play out of order")
    j = jumps[0]
    if j != int(co.get("n_segments") or 0):
        raise ShortPlanError("the only reordering allowed is the cold open as the first segment(s)")
    block = segs[:j]
    if any(s.start_s < float(co["start_s"]) - 1.0 or s.end_s > float(co["end_s"]) + 1.0 for s in block):
        raise ShortPlanError("the cold open plays more than its declared hook line")
    if block[-1].end_s - block[0].start_s > COLD_OPEN_MAX_S:
        raise ShortPlanError(f"the cold open runs past {COLD_OPEN_MAX_S:.0f} s - it is one hook line")
    if segs[j].start_s >= block[0].start_s:
        raise ShortPlanError("the cold open must come from later in the hearing than where the story starts")
    if not co.get("repeated"):
        twice = [w.w for w in words if strip_caption_artifact(w.w)
                 and any(s.start_s <= w.t < s.end_s for s in block)
                 and any(s.start_s <= w.t < s.end_s for s in segs[j:])]
        if twice:
            raise ShortPlanError(f"the cold open's words play again in the story ({' '.join(twice)[:60]!r}) "
                                 "but the hook is not declared repeated")


def verify_banger(plan: ShortPlan, words: Sequence[Word], case: dict, cfg: dict | None = None,
                  length_checked: bool = True, edges_checked: bool = True) -> list[dict]:
    """Recompute the banger cut from the source words: chronological, inside
    the case, within the Shorts limit, no word chopped at any boundary, the head on the first
    word (no dead air), nothing reordered - except one declared cold open (the
    hook) as the FIRST segments. Returns the interior cuts."""
    c = dict(BANGER_DEFAULTS)
    c.update({k: v for k, v in (cfg or {}).items() if k in c and v is not None})
    segs = plan.segments
    if not segs or any(not (math.isfinite(s.start_s) and math.isfinite(s.end_s) and s.start_s < s.end_s) for s in segs):
        raise ShortPlanError("missing or invalid source segments")
    verify_cold_open(plan, words)
    verify_same_case(plan, plan.case_key, case)
    total = sum(s.duration for s in segs)
    lo, hi = ((MIN_S, min(MAX_S, float(c["max_duration_s"]))) if length_checked
              else (0.0, math.inf))                          # pre-brain plan: see plan_short
    if not lo - 1e-6 <= total <= hi + 1e-6:
        raise ShortPlanError(f"Short is {total:.2f} s; a Short is {MIN_S:.0f}-{MAX_S:.0f} s")
    joins = {round(a.end_s, 6) for a, b in zip(segs, segs[1:]) if abs(b.start_s - a.end_s) <= 1e-3}
    sil = _silences({**c, "verified_audio_silences": (cfg or {}).get("verified_audio_silences")})
    for s in (segs if edges_checked else []):
        for edge in (s.start_s, s.end_s):
            if round(edge, 6) in joins:
                continue                                  # a zero-gap split: the audio is continuous
            if sil is not None:
                if _silence_at(sil, edge) is not None:
                    continue                              # cut in measured silence
                if _silences_after(sil, edge, float(c["snap_s"])):
                    raise ShortPlanError(f"a segment boundary at {edge:.2f} s is in sound with a measured "
                                         f"silence within {float(c['snap_s']):.1f} s - it cuts a word")
                # continuous speech: no silence to cut in; the transcript boundary must hold
            for i, w in enumerate(words):
                if w.t < edge - 2 or not strip_caption_artifact(w.w):
                    continue
                if w.t > edge + 1:
                    break
                if w.t + 0.02 < edge < _word_end(words, i) - 0.02:
                    raise ShortPlanError(f"a segment boundary at {edge:.2f} s chops the word {w.w!r}")
    kept = [w for w in words if strip_caption_artifact(w.w) and any(s.start_s - 1e-6 <= w.t < s.end_s for s in segs)]
    if not kept:
        raise ShortPlanError("the cut holds no words")
    if sil is not None:
        span = _silence_at(sil, segs[0].start_s)
        head = span[1] - segs[0].start_s if span else 0.0
        pauses = _output_pauses(segs, sil)
        worst = max(pauses, key=lambda p: p[1] - p[0], default=None)
        if worst and worst[1] - worst[0] > float(c["dead_air_s"]) + 1e-3:
            raise ShortPlanError(f"dead air: {worst[1] - worst[0]:.2f} s of measured silence at "
                                 f"{worst[0]:.2f} s of the Short (max {float(c['dead_air_s']):.1f} s)")
    else:
        head = kept[0].t - segs[0].start_s
    if head > float(c["head_pad_s"]) + 0.12:
        raise ShortPlanError(f"dead air at the head: {head:.2f} s before the first word")
    cuts = []
    for a, b in zip(segs, segs[1:]):
        if abs(b.start_s - a.end_s) <= 1e-3:
            continue
        if b.start_s < a.end_s:
            cuts.append({"from_s": round(a.end_s, 3), "to_s": round(b.start_s, 3), "ok": True,
                         "reason": "cold open: back to the story", "skipped_words": 0, "text": ""})
            continue
        skipped = [w.w for w in words if a.end_s <= w.t < b.start_s and strip_caption_artifact(w.w)]
        cuts.append({"from_s": round(a.end_s, 3), "to_s": round(b.start_s, 3), "ok": True,
                     "reason": "omitted lines" if skipped else "dead air",
                     "skipped_words": len(skipped), "text": censor(" ".join(skipped))[:200]})
    return cuts
