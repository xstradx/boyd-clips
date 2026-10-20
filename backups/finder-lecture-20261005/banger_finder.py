"""Find bangers by reading the captions (spec/SPEC.md §2-§3).

Replaces case ranking for picking. The brain reads overlapping caption windows
against Nathan's test; every quote it returns must literally be in the window,
and its times come from where the quotes sit, not from the model.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict
from typing import Any

from .transcribe import Transcript

# v4 2026-10-05: what the person did and the turn count (Nathan: "a whole other angle of entertainment",
# Judge Fleischer's "Mom Left 7-Week-Old Baby In Car To Shoplift" / "She thought she was going home")
VERSION = "banger-finder-2026-10-05-v4"
WINDOW_S = 300.0
STEP_S = 210.0          # 90 s overlap so an exchange on a boundary is seen whole

PROMPT = """You pick clips for a YouTube channel that posts Judge Stephanie Boyd's
court livestream. You read raw auto-captions (no speaker labels; infer speakers
from context). [mm:ss] is minutes:seconds into the stream.

A BANGER is anything entertaining in court that a regular person enjoys without
knowing any law - the kind of moment people argue about in the comments:
- argues_back: they argue with Boyd and will not accept it.
- caught_lie: an excuse that sounds fine to them and ridiculous to everyone
  else; Boyd puts a hole in it; they have to answer and are stuck.
- visible_foolery: something you can picture instantly (on Zoom from bed
  claiming to be at work, smoking on camera, no pants) and Boyd reacting to it.
- consequence_on_camera: Boyd warns or scolds and the consequence lands right
  there - handcuffs, "take him into custody", bond revoked.
- what_they_did: what the person did is the shock - one sentence a stranger can
  picture and says "oh damn" to (stole a running car with a baby in the back
  and left the baby; drove drunk with an infant asleep in a car seat) - and
  Boyd confronts it on camera: she questions it, disbelieves it or lectures
  them about it. The facts may come from Boyd, a lawyer or the report she
  reads; the payoff is her confronting the person about them.
- reversal: an expectation set on camera is overturned on camera - they or
  their lawyer expect to go home, be reinstated or get probation, and Boyd
  orders custody, revokes or sends them away (or the reverse).
Crying, begging, or family in the room who speak make any of these stronger.

THE TEST - all must hold:
1. Two people answer each other at least twice (she asks or catches, they
   answer, she hits the answer). "Yes ma'am" is not an answer.
2. If Boyd's lines alone tell the whole story it is NOT a banger - scolding a
   quiet defendant included.
3. A stranger can take a side from the words alone.
4. The payoff is the catch, their answer, or Boyd confronting what they did; a
   sentence number alone is never a banger unless it overturns what they
   expected on camera.
visible_foolery, consequence_on_camera, what_they_did and reversal pass 1-2
even when the person barely speaks or cannot be heard: the sight gag, the
consequence, the facts or the turn is the other half of the exchange.

NEVER a banger: resets, scheduling, paperwork mix-ups, late lawyers, Boyd
reading a report or conditions with no reaction or consequence, lawyers doing
all the talking, plea formalities, a serious charge or sad fact that is only
read out with no reaction from Boyd (the charge alone is not the story).

Most windows contain NO banger. Return an empty list unless one clearly passes.
For each banger return:
- start_quote: the first 4-8 words of the exchange, copied EXACTLY (for
  what_they_did, where the shocking fact is first said; for reversal, the
  expectation)
- end_quote: the last 4-8 words of the payoff, copied EXACTLY
- exchange: 3-6 short verbatim lines of the back-and-forth, in order
- flavour: argues_back | caught_lie | visible_foolery | consequence_on_camera |
  what_they_did | reversal | other
- why: one plain sentence on why a regular person would care
- score: 1-10. argues_back, caught_lie, what_they_did and reversal are the top
  tier. 8+ = post it
  today; below 5 don't return it.
"""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"bangers": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "properties": {
            "start_quote": {"type": "string"}, "end_quote": {"type": "string"},
            "exchange": {"type": "array", "items": {"type": "string"}},
            "flavour": {"type": "string"}, "why": {"type": "string"},
            "score": {"type": "integer"},
        },
        "required": ["start_quote", "end_quote", "exchange", "flavour", "why", "score"],
    }}},
    "required": ["bangers"],
}


@dataclass
class Banger:
    video_id: str
    start_s: float
    end_s: float
    score: int
    flavour: str
    why: str
    exchange: list[str]
    start_quote: str
    end_quote: str


def _norm(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))


def _tokens(words: list) -> tuple[list[str], list[int]]:
    """Captions put several words in one entry; match on the flat token stream."""
    flat, owner = [], []
    for i, w in enumerate(words):
        for t in _norm(w.w):
            flat.append(t)
            owner.append(i)
    return flat, owner


def _find_span(quote: str, words: list, after_token: int = 0) -> tuple[int, int] | None:
    """(first, last) token index of `quote` in the window, or None."""
    q = _norm(quote)
    if len(q) < 3:
        return None
    flat, _ = _tokens(words)
    for i in range(after_token, len(flat) - len(q) + 1):
        if flat[i:i + len(q)] == q:
            return i, i + len(q) - 1
    return None


def render_window(words: list) -> str:
    lines, cur, t0 = [], [], None
    for w in words:
        if t0 is None:
            t0 = w.t
        cur.append(w.w)
        if w.t - t0 >= 10:
            lines.append(f"[{int(t0)//60:02d}:{int(t0)%60:02d}] " + " ".join(cur))
            cur, t0 = [], None
    if cur:
        lines.append(f"[{int(t0)//60:02d}:{int(t0)%60:02d}] " + " ".join(cur))
    return "\n".join(lines)


def windows(transcript: Transcript, start_s: float = 0.0, end_s: float | None = None):
    end_s = transcript.duration_s if end_s is None else min(end_s, transcript.duration_s)
    t = start_s
    while t < end_s:
        yield t, min(t + WINDOW_S, end_s)
        if t + WINDOW_S >= end_s:
            break
        t += STEP_S


def ground(raw: dict, transcript: Transcript, a: float, b: float) -> Banger | None:
    """Keep a model pick only if both quotes are really in the window, in order."""
    words = transcript.slice(a, b)
    _, owner = _tokens(words)
    first = _find_span(raw.get("start_quote", ""), words)
    if first is None:
        return None
    last = _find_span(raw.get("end_quote", ""), words, first[0])
    if last is None:
        return None
    i, end_word = owner[first[0]], owner[last[1]]
    return Banger(transcript.video_id, words[i].t, words[end_word].t + 0.8,
                  int(raw.get("score", 0)), str(raw.get("flavour", "")),
                  str(raw.get("why", "")), [str(x) for x in raw.get("exchange", [])][:6],
                  raw["start_quote"], raw["end_quote"])


def _dedupe(found: list[Banger]) -> list[Banger]:
    """Overlapping windows report the same exchange twice; keep the higher score."""
    out: list[Banger] = []
    for b in sorted(found, key=lambda x: -x.score):
        if all(min(b.end_s, o.end_s) - max(b.start_s, o.start_s) < 5 for o in out):
            out.append(b)
    return sorted(out, key=lambda x: x.start_s)


def _merge(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def find(analyzer, transcript: Transcript, start_s: float = 0.0, end_s: float | None = None,
         workers: int = 4, min_score: int = 5,
         only: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Scan [start_s, end_s] of one stream - or only the `only` spans (e.g. the
    non-jury hearings of a mixed docket+jury stream). Returns bangers plus what
    was dropped."""
    if only is not None:
        spans = [w for a, b in _merge(only) for w in windows(transcript, a, b)]
    else:
        spans = list(windows(transcript, start_s, end_s))

    def one(span):
        a, b = span
        text = render_window(transcript.slice(a, b))
        if len(text.split()) < 40:
            return span, {"bangers": []}, None
        try:
            return span, analyzer.find_bangers(text), None
        except Exception as exc:                      # recorded, never silent
            return span, None, f"{type(exc).__name__}: {exc}"

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(one, spans))
    found, ungrounded, errors = [], [], []
    for (a, b), res, err in results:
        if err:
            errors.append({"window": [a, b], "error": err})
            continue
        for raw in res.get("bangers", []):
            g = ground(raw, transcript, a, b)
            if g is None:
                ungrounded.append({"window": [a, b], **raw})
            elif g.score >= min_score:
                found.append(g)
    return {"version": VERSION, "video_id": transcript.video_id,
            "scanned": [start_s, end_s if end_s is not None else transcript.duration_s],
            "windows": len(spans), "bangers": [asdict(b) for b in _dedupe(found)],
            "ungrounded": ungrounded, "errors": errors}
