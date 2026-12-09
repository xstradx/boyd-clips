"""The edit plan: Claude decides the story (which words, in what order, cards, narration); code checks it.

Segments are given as exact words (first_words/last_words) and the code finds their real times in the ASR,
so no model ever types a timestamp we trust. Every card fact and narration claim must carry a quote that is
really in the transcript. One retry with the list of problems; then it stops.
"""
from __future__ import annotations
import difflib, json, re
from pathlib import Path
import lib

FUNC_END = {"the", "a", "an", "to", "of", "and", "or", "but", "so", "for", "with", "in", "on", "at", "your", "my", "her",
            "his", "their", "is", "are", "was", "i", "you", "that", "this", "if", "because"}
CAUSE_NO = re.compile(r"\b(19|20)\d{2}\s*-?\s*cr\s*-?\s*\d{3,}\b|\bcause\s+(number|no\.?)\s*\d+", re.I)


def lines_of(words: list[dict], max_words=14, gap=0.6) -> list[dict]:
    out, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > gap or len(cur) >= max_words):
            out.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.?!]$", w["word"]) and len(cur) >= 4:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [{"start": c[0]["start"], "end": c[-1]["end"], "text": " ".join(x["word"] for x in c)} for c in out]


def transcript_text(words):
    return "\n".join(f"[{l['start']:7.1f}] {l['text']}" for l in lines_of(words))


def _find(phrase: str, words: list[dict], near: float, window=45.0, last=False):
    """Index of the first (or last) word of `phrase` in words near `near`. Returns (idx, ratio)."""
    q = lib.norm(phrase)
    if not q:
        return None, 0.0
    cand = [i for i, w in enumerate(words) if abs(w["start"] - near) <= window] or list(range(len(words)))
    toks = [(i, t) for i in cand for t in (lib.norm(words[i]["word"]) or [""])]
    best, bi = 0.0, None
    n = len(q)
    for k in range(0, max(1, len(toks) - n + 1)):
        seg = [t for _, t in toks[k:k + n]]
        r = difflib.SequenceMatcher(None, q, seg).ratio()
        if r > best + 1e-9 or (abs(r - best) < 1e-9 and bi is not None and abs(words[toks[k][0]]["start"] - near) < abs(words[bi]["start"] - near)):
            best = r
            bi = toks[min(k + n - 1, len(toks) - 1)][0] if last else toks[k][0]
    return bi, round(best, 2)


def resolve(seg: dict, words: list[dict], lead=0.12, tail=0.30) -> dict:
    """first_words/last_words -> exact (start, end) on word boundaries, with a small lead-in and a decay tail that
    never reaches into the neighbouring word."""
    i0, r0 = _find(seg["first_words"], words, float(seg.get("near", 0)))
    if i0 is None:
        raise ValueError(f"not found: {seg['first_words']!r}")
    i1, r1 = _find(seg["last_words"], words, words[i0]["start"] + 20, window=400, last=True)
    if i1 is None or i1 < i0:
        # search forward from i0 only
        sub = words[i0:]
        j, r1 = _find(seg["last_words"], sub, sub[0]["start"] + 30, window=600, last=True)
        i1 = None if j is None else i0 + j
    if i1 is None or i1 < i0:
        raise ValueError(f"end not found after start: {seg['last_words']!r}")
    prev_end = words[i0 - 1]["end"] if i0 > 0 else 0.0
    next_start = words[i1 + 1]["start"] if i1 + 1 < len(words) else words[i1]["end"] + 2
    a = max(prev_end + 0.02, words[i0]["start"] - lead) if i0 > 0 else max(0.0, words[i0]["start"] - lead)
    a = min(a, words[i0]["start"])                     # never clip the first chosen word
    b = min(next_start - 0.03, words[i1]["end"] + tail)
    b = max(b, min(words[i1]["end"], next_start))      # never clip the last chosen word, never take the next one
    return {"start": round(a, 3), "end": round(b, 3), "i0": i0, "i1": i1, "match": [r0, r1],
            "text": " ".join(w["word"] for w in words[i0:i1 + 1])}


DRAG_S = 22.0


def check(plan: dict, words: list[dict]) -> tuple[dict, list[str]]:
    errs, warns = [], []
    if not plan.get("worth_it", True):
        return {"worth_it": False}, []
    res = {"worth_it": True}
    for key in ("hook",):
        try:
            res["hook"] = resolve(plan["hook"], words, lead=0.08, tail=0.25)
            d = res["hook"]["end"] - res["hook"]["start"]
            if not 1.8 <= d <= 7.0:
                errs.append(f"hook is {d:.1f} s; it must be 2-6 s")
        except Exception as e:
            errs.append(f"hook: {e}")
    for fmt in ("short", "long"):
        segs = []
        for k, s in enumerate(plan.get(fmt, {}).get("segments", [])):
            try:
                r = resolve(s, words)
                if min(r["match"]) < 0.75:
                    errs.append(f"{fmt} segment {k}: words match only {r['match']} (copy them exactly)")
                segs.append(r)
            except Exception as e:
                errs.append(f"{fmt} segment {k}: {e}")
        # overlaps
        for x, y in zip(segs, segs[1:]):
            if fmt == "long" and y["start"] < x["end"] - 0.05:
                errs.append(f"long segments overlap or go backwards at {y['start']:.1f}")
        if not segs and not any(e.startswith(f"{fmt} segment") for e in errs):
            errs.append(f"{fmt} has no segments")
        tot = sum(s["end"] - s["start"] for s in segs)
        if fmt == "short" and segs and not 35 <= tot <= 62:
            errs.append(f"short totals {tot:.0f} s; aim 45-50 s (40-55 ok)")
        if fmt == "long":      # a single voice talking for a long stretch is a read-out: Nathan, Dec 8 ("police-report drag")
            for k, s in enumerate(segs):
                ws_ = [w for w in words if s["start"] - 0.02 <= w["start"] and w["end"] <= s["end"] + 0.1 and w.get("spk")]
                run = best = 0.0
                prev = None
                for w in ws_:
                    if prev and w["spk"] == prev["spk"] and w["start"] - prev["end"] < 1.2:
                        run += w["end"] - prev["end"]
                    else:
                        run = w["end"] - w["start"]
                    best = max(best, run)
                    prev = w
                if best > DRAG_S:
                    errs.append(f"DRAG: long segment {k} ({s['start']:.0f}-{s['end']:.0f} s) has a {best:.0f} s read-out by one voice; "
                                f"cut it to the sentences that matter (at most {DRAG_S:.0f} s in a row, split the segment and skip the repeats), but keep the sentence itself")
        if fmt == "long" and segs and tot < 90:
            errs.append(f"long-form hearing is only {tot:.0f} s")
        res[fmt] = {**{k: v for k, v in plan.get(fmt, {}).items() if k != "segments"}, "segments": segs, "total": round(tot, 1)}
    # short: the clash (hook) must start within 3 s
    if res.get("short", {}).get("segments") and res.get("hook"):
        h0, t = res["hook"]["start"], 0.0
        at = None
        for s in res["short"]["segments"]:
            if s["start"] - 0.2 <= h0 <= s["end"]:
                at = t + (h0 - s["start"]); break
            t += s["end"] - s["start"]
        if at is None:
            warns.append("hook line is not inside the Short")
        elif at > 3.2:
            errs.append(f"in the Short the clash (hook) starts at {at:.1f} s; it must start within 3 s (trim the setup)")
        res["short"]["hook_at"] = None if at is None else round(at, 2)
    # narration and facts
    nar = plan.get("long", {}).get("narration", "")
    if len(nar.split()) > 14:
        errs.append(f"narration has {len(nar.split())} words; max 14")
    facts = [("narration", c.get("claim"), c.get("quote"), c.get("near")) for c in plan.get("long", {}).get("narration_support", [])]
    facts += [("card", f"{r.get('label')}: {r.get('value')}", r.get("quote"), r.get("near"))
              for r in plan.get("long", {}).get("case_card", {}).get("rows", [])]
    oc = plan.get("outcome_card", {})
    facts.append(("outcome", oc.get("main"), oc.get("quote"), oc.get("near")))
    tq = plan.get("long", {}).get("thumb_quote") or {}
    if tq:
        facts.append(("thumbnail", tq.get("text"), tq.get("quote"), tq.get("near")))
    fact_log = []
    for kind, claim, quote, near in facts:
        ok, ratio, t = lib.quote_found(quote or "", words, near=float(near or 0), window=60)
        if not ok:
            ok, ratio, t = lib.quote_found(quote or "", words, near=None)
        fact_log.append({"kind": kind, "claim": claim, "quote": quote, "found": ok, "ratio": ratio, "at": t})
        if not ok:
            errs.append(f"{kind} fact {claim!r}: quote not found in transcript ({ratio})")
    if nar and not any(f["kind"] == "narration" for f in fact_log):
        errs.append("narration has no supporting quotes")
    # never-show rules in text we write
    texts = " ".join(str(x) for x in [plan.get("short", {}).get("title"), plan.get("long", {}).get("title"), nar,
                                      plan.get("short", {}).get("setup_line"), plan.get("short", {}).get("hook_text"), json.dumps(plan.get("long", {}).get("case_card", {})),
                                      json.dumps(plan.get("long", {}).get("context", {})), json.dumps(oc), json.dumps(tq)])
    if CAUSE_NO.search(texts):
        errs.append("a cause number appears in our text")
    ht = (plan.get("short", {}).get("hook_text") or "")
    if re.search(r"\bguilty\b", ht, re.I):
        errs.append("short.hook_text must not say 'guilty' (round 8 rule)")
    if len(ht) > 44:
        warns.append(f"short.hook_text is {len(ht)} chars; keep it to one short line")
    for nm in plan.get("never_show", []):
        if nm and len(nm) > 2 and nm.lower() in texts.lower():
            errs.append(f"never_show item {nm!r} appears in our text")
    res.update({k: plan.get(k) for k in ("story", "roles", "outcome_card", "keywords", "never_show", "unverified")})
    res["long"]["narration"] = nar
    res["facts"] = fact_log
    res["warnings"] = warns
    return res, errs


def make_plan(work: Path, words: list[dict], picker_notes: str, still: Path | None, revise: tuple | None = None) -> dict:
    """revise = (previous raw plan, reviewer notes): ONE fix round that changes only what the reviewer named."""
    import shutil
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy2(lib.PROMPTS / "HOW_WE_EDIT.md", work / "HOW_WE_EDIT.md")
    if still and still.exists():
        shutil.copy2(still, work / "layout_still.jpg")
    tmpl = (lib.PROMPTS / "plan.md").read_text(encoding="utf-8")
    prompt = tmpl.format(picker_notes=picker_notes or "(none)", transcript=transcript_text(words))
    if revise:
        prev, notes = revise
        prompt += ("\n\nThis is a FIX ROUND. Your earlier plan was built and a stranger-test reviewer watched and listened to "
                   "the render. Earlier plan:\n" + json.dumps(prev, indent=1) + "\n\nReviewer notes:\n" + notes +
                   "\n\nChange only what these notes need (they may be wrong; if a note asks for something the transcript "
                   "can't give, keep your choice). Answer with the full corrected JSON only.")
    raw = lib.claude(prompt, work, "plan1")
    plan = lib.first_json(raw)
    errs = ["no JSON in reply"] if plan is None else None
    if plan is not None:
        res, errs = check(plan, words)
    if errs:
        lib.log(f"plan: {len(errs)} problems, one retry: {errs[:4]}")
        fix = (prompt + "\n\nYour previous answer was:\n" + (json.dumps(plan, indent=1) if plan else raw[:6000]) +
               "\n\nThe code found these problems. Fix exactly these and answer with the full corrected JSON only:\n- " +
               "\n- ".join(errs))
        raw = lib.claude(fix, work, "plan2")
        plan = lib.first_json(raw)
        if plan is None:
            raise RuntimeError("plan: no JSON after retry")
        res, errs = check(plan, words)
        drag = [e for e in errs if e.startswith("DRAG:")]
        errs = [e for e in errs if not e.startswith("DRAG:")]
        res.setdefault("warnings", []).extend(drag)       # second time round a long read-out is only a warning
    lib.jsave(work / "plan_raw.json", plan)
    res["problems"] = errs
    lib.jsave(work / "plan.json", res)
    return res
