"""Worked examples for the Short editor (spec/REVERSE_EDIT.md, stage 4).

The rival Shorts of this judge that won, each aligned to the source stream by
tools/reverse_edit.py (research/rival_shorts/examples/<short_id>.json). For a
banger we pick the few most similar winning edits and render each one as a
compact worked example - the source words around it, marked [KEPT] / [CUT],
and the finished length - so the brain cuts ours the way they cut theirs.

Similarity is deliberately simple: TF-IDF cosine between the banger (its
exchange and why) and each example's source words and title, a small bonus
when the example ends the way this flavour usually ends (a sentence for
consequence_on_camera, a burn otherwise), and a small bonus for how far the
Short beat its own channel's median (views_rel_channel).
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from .censor import censor
from .config import ROOT

EXAMPLES_DIR = ROOT / "research" / "rival_shorts" / "examples"
# Longer or reordered rival edits are the sloppy ones (both under 5k views):
# they teach the slog we are trying to leave, so they are not examples. Nor
# are word-surgery edits (t0tbq547B0c: 16 pieces, 7 cuts in 10 s) - chopped
# mid-phrase, and our cut guardrail allows at most 2 cuts in any 10 s.
MAX_EXAMPLE_S = 90.0
MAX_CUTS_IN_10S = 2
_STOP = set("""a an and are as at be but by for from had has have he her him his i i'm if in is it it's
its me my no not of on or our she so that that's the their them then there they this to uh um
was we were what when which who why will with would you you're your okay ok all right yes ma'am
just like know going gonna get got do did don't can said say""".split())
_TAG = re.compile(r"#\S+")
_SPK = {"boyd": "Boyd", "defendant": "Def", "other": "Other"}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9']+", str(text).lower().replace("’", "'"))
            if t not in _STOP and len(t) > 1]


def load(directory: Path | str | None = None) -> list[dict]:
    """Every usable example: aligned, chronological, at most MAX_EXAMPLE_S,
    at most MAX_CUTS_IN_10S."""
    d = Path(directory) if directory else EXAMPLES_DIR
    out = []
    for path in sorted(d.glob("*.json")):
        try:
            ex = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        s = ex.get("summary") or {}
        if (not ex.get("kept_intervals_src") or not ex.get("source_transcript")
                or s.get("chronological") is False or float(s.get("duration_s") or 0) > MAX_EXAMPLE_S
                or int(s.get("max_cuts_in_10s") or 0) > MAX_CUTS_IN_10S):
            continue
        out.append(ex)
    return out


def _ending(ex: dict) -> str:
    return "sentence" if str((ex.get("summary") or {}).get("end_kind", "")).startswith("sentence") else "burn"


def _doc(ex: dict) -> list[str]:
    return _tokens(" ".join(w["w"] for w in ex["source_transcript"]) + " " + _TAG.sub("", ex.get("title", "")))


def pick(banger: dict, library: list[dict], n: int = 3, exclude: Iterable[str] = ()) -> list[dict]:
    """The n examples most like this banger; at most one per source stream.
    `exclude`: example ids or source video ids that must not be used (a
    held-out example never teaches its own edit)."""
    banned = set(exclude)
    pool = [ex for ex in library if ex["id"] not in banned and ex["source"]["video_id"] not in banned]
    if not pool:
        return []
    docs = [_doc(ex) for ex in pool]
    df = Counter(t for d in docs for t in set(d))
    idf = {t: math.log((1 + len(docs)) / (1 + c)) + 1.0 for t, c in df.items()}

    def vec(toks: list[str]) -> dict[str, float]:
        tf = Counter(toks)
        v = {t: c * idf.get(t, math.log(1 + len(docs)) + 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    q = vec(_tokens(" ".join(str(x) for x in banger.get("exchange") or []) + " " + str(banger.get("why") or "")))
    want = "sentence" if banger.get("flavour") == "consequence_on_camera" else "burn"
    scored = []
    for ex, d in zip(pool, docs):
        v = vec(d)
        cos = sum(q[t] * v.get(t, 0.0) for t in q)
        rel = float(ex.get("views_rel_channel") or 1.0)
        score = cos + (0.1 if _ending(ex) == want else 0.0) + 0.1 * min(1.0, max(0.0, math.log10(rel)) / 2.0)
        scored.append((score, ex))
    scored.sort(key=lambda x: -x[0])
    out, streams = [], set()
    for _score, ex in scored:
        if ex["source"]["video_id"] in streams:
            continue
        streams.add(ex["source"]["video_id"])
        out.append(ex)
        if len(out) == n:
            break
    return out


def _runs(ex: dict) -> list[dict]:
    """The source words as runs of kept / cut, each with its speaker turns.
    One- and two-word speaker flips inside a turn are caption noise and
    fold into the turn around them."""
    words = [dict(w) for w in ex["source_transcript"]]
    spk = [w.get("spk") if w.get("spk") in _SPK else None for w in words]
    k = 0
    while k < len(words):                       # smooth short flips
        j = k
        while j < len(words) and spk[j] == spk[k]:
            j += 1
        if j - k <= 2 and k > 0:
            for m in range(k, j):
                spk[m] = spk[k - 1]
        k = j
    runs: list[dict] = []
    for w, s in zip(words, spk):
        kept = bool(w.get("kept"))
        if not runs or runs[-1]["kept"] != kept:
            runs.append({"kept": kept, "t0": float(w["t"]), "t1": float(w.get("e") or w["t"]), "turns": []})
        r = runs[-1]
        r["t1"] = float(w.get("e") or w["t"])
        if not r["turns"] or r["turns"][-1][0] != s:
            r["turns"].append([s, []])
        r["turns"][-1][1].append(str(w["w"]))
    return runs


def _text(turns: list, keep_head: int | None = None, keep_tail: int | None = None) -> str:
    flat = [(s, w) for s, ws in turns for w in ws]
    if keep_head is not None and keep_tail is not None and len(flat) > keep_head + keep_tail + 4:
        flat = flat[:keep_head] + [(flat[keep_head][0], "...")] + flat[-keep_tail:]
    elif keep_tail is not None and keep_head is None and len(flat) > keep_tail:
        flat = [(flat[-keep_tail][0], "...")] + flat[-keep_tail:]
    elif keep_head is not None and keep_tail is None and len(flat) > keep_head:
        flat = flat[:keep_head] + [(flat[keep_head - 1][0], "...")]
    out, cur = [], object()
    for s, w in flat:
        if s != cur:
            out.append(f"{_SPK.get(s, '?')}:")
            cur = s
        out.append(w)
    return censor(" ".join(out))


def render(ex: dict, number: int = 1) -> str:
    """One worked example, compact: header, then the source around the edit
    with every run marked [KEPT n s] or [CUT n s]."""
    s = ex.get("summary") or {}
    title = re.sub(r"\s+", " ", _TAG.sub("", ex.get("title", ""))).strip()
    kept_s = sum(b - a for a, b in ex["kept_intervals_src"])
    head = (f"EXAMPLE {number}: \"{censor(title)}\" - {int(ex.get('views') or 0):,} views "
            f"({float(ex.get('views_rel_channel') or 1):.1f}x its channel's usual Short). "
            f"Finished length {float(s.get('duration_s') or kept_s):.0f} s, "
            f"{int(s.get('n_pieces') or len(ex['kept_intervals_src']))} piece(s).")
    runs = _runs(ex)
    lines = [head]
    first_kept = next((i for i, r in enumerate(runs) if r["kept"]), 0)
    last_kept = max((i for i, r in enumerate(runs) if r["kept"]), default=len(runs) - 1)
    for i, r in enumerate(runs):
        dur = max(0.0, r["t1"] - r["t0"])
        if r["kept"]:
            lines.append(f"[KEPT {dur:.0f} s] " + _text(r["turns"]))
        elif i < first_kept:
            lines.append(f"[CUT, before] " + _text(r["turns"], keep_tail=25))
        elif i > last_kept:
            lines.append(f"[CUT, after] " + _text(r["turns"], keep_head=20))
        else:
            lines.append(f"[CUT {dur:.0f} s] " + _text(r["turns"], keep_head=12, keep_tail=8))
    return "\n".join(lines)


def for_banger(banger: dict, n: int = 3, exclude: Iterable[str] = (),
               directory: Path | str | None = None) -> list[str]:
    """The rendered worked examples for this banger (empty when the library
    is missing - the caller records that)."""
    return [render(ex, k + 1) for k, ex in enumerate(pick(banger, load(directory), n, exclude))]
