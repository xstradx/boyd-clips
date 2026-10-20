"""Find bangers by reading the captions (spec/SPEC.md §2-§3).

Replaces case ranking for picking. The brain reads overlapping caption windows
against Nathan's test; every quote it returns must literally be in the window,
and its times come from where the quotes sit, not from the model.
"""
from __future__ import annotations

import json
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict
from typing import Any

from .transcribe import Transcript
from .creative_direction import current as creative_direction

# v4 2026-10-05: what the person did and the turn count (Nathan: "a whole other angle of entertainment",
# Judge Fleischer's "Mom Left 7-Week-Old Baby In Car To Shoplift" / "She thought she was going home")
# v5 2026-10-05: Boyd lectures. Nathan saved 9 rival Facebook reels of Boyd going off on someone ("You only get one
# mom", grown men living in the house, the aunt reality check) that v4's rule 2 dropped as a monologue; he asked for
# the finder to catch them (docs/FB_SAVED_FINDS_2026-10-05.md).
# v6 2026-10-07: Nathan's saved rival reels again (data/fb_rivals/miss_analysis_2026-10-07.md): Boyd overruling a
# specific ask with a personal reason (the "six years wasn't the answer" DWI hearing, 4 rival reels, 64K views) and
# quotable punchlines inside conditions ("not even a goldfish", "do you like your hair") were read past or under-scored.
VERSION = "banger-finder-2026-10-16-v7"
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
  orders custody, revokes or sends them away (or the reverse). It also counts
  when the prosecutor or the defense asks for something specific (N years in
  prison, probation, release) and Boyd openly goes another way and says why in
  plain words aimed at this person ("6 years prison, you'll be out in two or
  three years and back to drinking - I don't like pushing the can down the
  road"). The ask and her answer must both be on camera. Her reason must be
  about this person, not about the system, funding, politics or the docket. A
  sentence that simply follows the plea deal is not a reversal.
- boyd_lecture: Boyd goes off on someone - she calls them out or scolds them
  hard, aimed at the person (or the family member) in front of her, in lines
  a stranger would quote and take a side on: "Why are you hitting your mom?
  You only get one mom"; why women let grown men with no job live in their
  house; telling an aunt she cannot see her nephew clearly because she loves
  him; "why are you pointing guns in people's faces, why didn't you get a
  job?". Pointed, personal, harsh or "oh damn". Generic advice ("stay out of
  trouble", "comply with probation"), reading conditions, or a polite
  routine warning is NOT a lecture. But a condition or warning turned into a
  quotable personal punchline IS one ("not a single pet, not even a
  goldfish"; "do you like your hair? in prison they cut it off").
Crying, begging, or family in the room who speak make any of these stronger.

THE TEST - all must hold:
1. Two people answer each other at least twice (she asks or catches, they
   answer, she hits the answer). "Yes ma'am" is not an answer.
2. If Boyd's lines alone tell the whole story it is NOT a banger - unless it
   is a boyd_lecture (below).
3. A stranger can take a side from the words alone.
4. The payoff is the catch, their answer, or Boyd confronting what they did; a
   sentence number alone is never a banger unless it overturns what they
   expected on camera.
visible_foolery, consequence_on_camera, what_they_did, reversal and
boyd_lecture pass 1-2 even when the person barely speaks or cannot be heard:
the sight gag, the consequence, the facts, the turn or the person taking the
lecture is the other half of the exchange.

NEVER a banger: resets, scheduling, paperwork mix-ups, late lawyers, Boyd
reading a report or conditions with no reaction or consequence, lawyers doing
all the talking, plea formalities, a serious charge or sad fact that is only
read out with no reaction from Boyd (the charge alone is not the story),
Boyd's comments on the system (funding, politics, the jail, backlogs) rather
than at the person, Boyd kindly granting the deal she was asked for.

Most windows contain NO banger. Return an empty list unless one clearly passes.
For each banger return:
- start_quote: the first 4-8 words of the exchange, copied EXACTLY (for
  what_they_did, where the shocking fact is first said; for reversal, the
  expectation; for boyd_lecture, where she starts in on them)
- end_quote: the last 4-8 words of the payoff, copied EXACTLY
- exchange: 3-6 short verbatim lines of the back-and-forth, in order
- flavour: argues_back | caught_lie | visible_foolery | consequence_on_camera |
  what_they_did | reversal | boyd_lecture | other
- why: one plain sentence naming the concrete situation a stranger understands,
  why they want the next response, and the source-backed turn that pays it off.
  A serious charge or a high score alone does not explain why someone stays.
- score: 1-10. argues_back, caught_lie, what_they_did, reversal and a sharp
  boyd_lecture are the top tier. A sharp, personal, quotable boyd_lecture
  line is 7+. A reversal where the only reaction is Boyd's own reasoning (the
  person barely speaks) is 6; 7+ needs the person or family reacting or a line
  strangers would quote. 8+ = a strong candidate to compare with the alternatives;
  below 5 don't return it. Scores are fallible ranking advice, not audience evidence,
  a virality forecast or permission to publish. Comparable audience results, when
  supplied, describe those dated videos; otherwise performance is a hypothesis.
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


RIVAL_ALIGNMENT = "state/fb_rival_alignment.json"


def rival_score(views: int) -> int:
    """Banger score for a moment a rival page already proved: 5K views clears the default min score."""
    return 8 if views >= 50_000 else 7 if views >= 20_000 else 6


def rival_bangers(root, transcript: Transcript | None, video_id: str, min_views: int = 5000,
                  page_ratio: float = 1.5) -> list[dict[str, Any]]:
    """Moments a tracked Facebook rival page clipped from this stream, as bangers.

    Nathan 2026-10-07: of 32 rival reels aligned to our streams (up to 94K views), the model finder caught 9.
    Audience proof outranks the model's reading of auto-captions, so a rival-proven moment is a candidate even
    when the finder read past it. Safety, audio and Short-viability gates still apply downstream.
    A reel counts when Nathan saved it, or when it has `min_views` and beat its page's median by `page_ratio`
    (a page that posts every hearing at ~8K proves nothing about one more 8.9K plea; 2026-10-07 miss analysis).
    """
    from pathlib import Path
    p = Path(root) / RIVAL_ALIGNMENT
    if not p.is_file():
        return []
    try:
        align = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for rid, a in align.items():
        views = int(a.get("views") or 0)
        if a.get("video_id") != video_id:
            continue
        bar = max(min_views, page_ratio * float(a.get("page_median_views") or 0))
        if not a.get("saved_by_nathan") and views < bar:
            continue
        s, e = float(a["start_s"]), float(a["end_s"])
        words = transcript.slice(s, e) if transcript is not None else []
        text = [w.w for w in words]
        out.append(asdict(Banger(video_id, s, max(e, s + 5.0), rival_score(views), "rival_proven",
                                 f"{a.get('page', 'rival page')} reel, {views:,} views: {a.get('title', '')[:120]}",
                                 [" ".join(text[:40])] if text else [],
                                 " ".join(text[:8]), " ".join(text[-8:]))) | {"rival_reel": rid,
                                                                             "rival_views": views})
    return out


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
            "evidence_basis": cache_basis(transcript, start_s=start_s, end_s=end_s, only=only),
            "scanned": [start_s, end_s if end_s is not None else transcript.duration_s],
            "windows": len(spans), "bangers": [asdict(b) for b in _dedupe(found)],
            "ungrounded": ungrounded, "errors": errors}


def cache_basis(transcript: Transcript, *, start_s: float = 0.0, end_s: float | None = None,
                only: list[tuple[float, float]] | None = None) -> dict:
    spans = ([w for a,b in _merge(only) for w in windows(transcript,a,b)] if only is not None
             else list(windows(transcript,start_s,end_s)))
    return {"video_id": transcript.video_id, "transcript_sha256": transcript.sha256(),
            "prompt_sha256": hashlib.sha256((creative_direction()+"\n\n"+PROMPT).encode()).hexdigest(),
            "scan_windows": [[float(a),float(b)] for a,b in spans]}


def cache_current(saved: dict, transcript: Transcript | None, *, only=None) -> bool:
    if transcript is None or not isinstance(saved,dict):
        return False
    basis = cache_basis(transcript,only=only)
    return (saved.get("version") == VERSION and saved.get("video_id") == transcript.video_id
            and saved.get("evidence_basis") == basis and saved.get("errors") == []
            and saved.get("windows") == len(basis["scan_windows"])
            and isinstance(saved.get("bangers"),list))
