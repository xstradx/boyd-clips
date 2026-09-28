# -*- coding: utf-8 -*-
"""Score the Short editor against the rival winners it learns from
(spec/REVERSE_EDIT.md stage 4, "Scoring").

    held-out:  for each rival winner (research/rival_shorts/examples), run OUR
               editor - banger finder on the stretch of stream it was cut from,
               then the brain edit and the viewer pass, no render - on the same
               source, and compare our kept seconds with theirs:
                 overlap = shared kept s / union kept s
                 length ratio = our length / theirs
                 ending match = our last kept second within 3 s of theirs
               The example is never shown to its own edit (nor any example cut
               from the same stream). The rival's own cut also gets the viewer
               pass, so the viewer score is calibrated against a known winner.
    ours:      re-plan our own review cases (out/review/<dir>) with the words,
               speakers and measured silences they were rendered from.

Both run the NEW editor (payoff_editor + edit_examples) and the OLD one
(payoff_editor.py as it was at --old-ref, loaded from git, v11 prompt, no
examples, forced rule opener/ending) on identical inputs.

    PYTHONPATH=src python tools/eval_editor.py heldout --n 10
    PYTHONPATH=src python tools/eval_editor.py ours out/review/2026-09-22_2ke8yWbgfnk_5258 ...

Model calls: finder 1 per example (cached), up to 3 edit + 3 viewer calls per
editor per case, 1 viewer call for the rival cut. Output:
out/eval_editor/<stamp>/results.json and a table on stdout.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import banger_finder, edit_examples, render                  # noqa: E402
from boydclips import payoff_editor as editor                              # noqa: E402
from boydclips.analyze import Analyzer                                     # noqa: E402
from boydclips.config import load_config                                   # noqa: E402
from boydclips.pipeline import _banger_plan_cfg                            # noqa: E402
from boydclips.short_align import AWord                                    # noqa: E402
from boydclips.transcribe import Transcript                                # noqa: E402

OUT = ROOT / "out" / "eval_editor"
CAPTION_LEAD_S = 0.2        # example source words = captions shifted 0.2 s earlier (reverse_edit.py)
END_TOL_S = 3.0
OLD_REF = "9d0d201"         # main before the example-driven editor (v11-tight)


def main_repo() -> Path:
    """Data (work/, out/review) lives in the main checkout, not a worktree."""
    try:
        common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.strip()
        return (ROOT / common).resolve().parent
    except (OSError, subprocess.CalledProcessError):
        return ROOT


def load_old_editor(ref: str) -> types.ModuleType:
    src = subprocess.run(["git", "show", f"{ref}:src/boydclips/payoff_editor.py"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    name = "boydclips._payoff_editor_old"
    mod = types.ModuleType(name)
    mod.__package__ = "boydclips"
    mod.__file__ = f"<{ref}:payoff_editor.py>"
    sys.modules[name] = mod
    exec(compile(src, mod.__file__, "exec"), mod.__dict__)                  # noqa: S102 - our own history
    return mod


def analyzer() -> Analyzer:
    cfg = load_config()
    cfg._data["analysis"]["max_model_calls_per_run"] = 100_000
    return Analyzer(cfg)


def plan_cfg() -> dict:
    return _banger_plan_cfg(load_config().require("output.short"))


# ------------------------------------------------------------------ editors

def run_editor(which: str, mod: Any, an: Analyzer, case: dict, key: str, words, cfg: dict,
               speakers: dict | None, examples: list[str] | None) -> dict:
    """One plan with the brain edit and the viewer pass; the record of it."""
    banger = case["banger"]
    moment = {k: banger.get(k) for k in ("flavour", "why", "exchange")}
    watched: list[dict] = []

    if which == "old":
        def choose(rows, err):
            payload = {"moment": moment, "lines": rows}
            if err:
                payload["previous_cut_rejected_because"] = err
            return an._complete("short_edit", mod.EDIT_VERSION, mod.EDIT_PROMPT,
                                json.dumps(payload, ensure_ascii=False), mod.EDIT_SCHEMA)
    else:
        def choose(rows, err):
            return an.short_edit(case, rows, err, examples=examples)

    def watch(rows):
        got = an.short_watch(rows)
        watched.append({"score": got.get("score"), "why": got.get("why"), "swipe_at": got.get("swipe_at"),
                        "lines": [r["n"] for r in rows]})
        return got

    t0 = time.time()
    plan = mod.plan_short(case, key, words, dict(cfg), speakers=speakers, choose=choose, watch=watch)
    note = next((n for n in plan.notes if n.startswith("Edit:")), "")
    scores = [int(x) for x in re.findall(r"viewer (\d+)/10", note)]
    return {"ok": plan.ok, "refusal": plan.refusal, "duration_s": round(plan.duration_s, 1),
            "lines": len(plan.beats), "segments": [[round(s.start_s, 3), round(s.end_s, 3)] for s in plan.segments],
            "brain": "brain (" in note, "viewer": scores[-1] if scores else None, "note": note,
            "watched": watched, "first_line": plan.beats[0]["text"] if plan.beats else "",
            "last_line": plan.beats[-1]["text"] if plan.beats else "", "seconds": round(time.time() - t0)}


# ------------------------------------------------------------------ metrics

def _union(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _inter(x, y):
    return sum(max(0.0, min(b, d) - max(a, c)) for a, b in x for c, d in y)


def compare(ours: list[list[float]], theirs: list[list[float]]) -> dict:
    o = _union([[a - CAPTION_LEAD_S, b - CAPTION_LEAD_S] for a, b in ours])
    t = _union(theirs)
    so, st, shared = sum(b - a for a, b in o), sum(b - a for a, b in t), _inter(o, t)
    union = so + st - shared
    return {"overlap": round(shared / union, 3) if union else 0.0, "length_ratio": round(so / st, 2) if st else None,
            "ours_s": round(so, 1), "theirs_s": round(st, 1),
            "recall": round(shared / st, 3) if st else 0.0, "precision": round(shared / so, 3) if so else 0.0,
            "ending_match": bool(o and abs(o[-1][1] - t[-1][1]) <= END_TOL_S),
            "opening_match": bool(o and abs(o[0][0] - t[0][0]) <= END_TOL_S)}


# ------------------------------------------------------------------ held-out

def find_banger(an: Analyzer, tr: Transcript, ex: dict, cache: Path) -> dict | None:
    """Our finder on the stretch of stream the rival cut from; the banger that
    overlaps their kept seconds most. Cached so both editors get the same one."""
    path = cache / f"{ex['id']}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("banger")
    kept = ex["kept_intervals_src"]
    c = (kept[0][0] + kept[-1][1]) / 2.0
    tried = []
    best = None
    for a in (c - 150.0, c - 255.0, c - 45.0):
        res = banger_finder.find(an, tr, max(0.0, a), a + banger_finder.WINDOW_S, workers=1, min_score=1)
        tried.append(res)
        for b in res.get("bangers", []):
            ov = _inter([[b["start_s"], b["end_s"]]], kept)
            if ov > 0 and (best is None or ov > best[0]):
                best = (ov, b)
        if best:
            break
    source = "finder"
    if best is None:
        # The finder's test turned this winner down (seen on the 6.3 M-view
        # "Prison or Probation?" choice). The editor still needs a moment to
        # cut around: the finder prompt, forced to name the single best one.
        a = max(0.0, c - 150.0)
        raw = an._complete("find_bangers_forced", banger_finder.VERSION + "-forced", banger_finder.PROMPT + FORCED,
                           banger_finder.render_window(tr.slice(a, a + banger_finder.WINDOW_S)),
                           banger_finder.SCHEMA, reserve=False)
        for r in raw.get("bangers", []):
            g = banger_finder.ground(r, tr, a, a + banger_finder.WINDOW_S)
            if g is not None:
                b = g.__dict__
                ov = _inter([[b["start_s"], b["end_s"]]], kept)
                if ov > 0 and (best is None or ov > best[0]):
                    best = (ov, b)
        tried.append({"forced": raw})
        source = "forced"
    banger = dict(best[1], found_by=source) if best else None
    path.write_text(json.dumps({"banger": banger, "finder": tried}, ensure_ascii=False, indent=1), encoding="utf-8")
    return banger


FORCED = """
EVALUATION OVERRIDE: return exactly ONE banger - the moment in this window a
stranger would most enjoy - even if it fails the test above. Score it honestly.
"""


def rival_rows(ex: dict, lines) -> list[dict]:
    """The rival's own cut as the viewer pass sees ours: our transcript lines
    whose middle falls inside their kept seconds."""
    kept = [[a + CAPTION_LEAD_S, b + CAPTION_LEAD_S] for a, b in ex["kept_intervals_src"]]
    rows = []
    for n, ln in enumerate(lines):
        mid = (ln.start + ln.end) / 2.0
        if any(a <= mid <= b for a, b in kept):
            rows.append({"n": n, "speaker": "unknown", "text": ln.text, "seconds": round(ln.end - ln.start, 1)})
    return rows


def heldout_one(ex: dict, an: Analyzer, old: Any, cfg: dict, data: Path, cache: Path) -> dict:
    vid = ex["source"]["video_id"]
    rec: dict[str, Any] = {"id": ex["id"], "video_id": vid, "views": ex.get("views"),
                           "views_rel": ex.get("views_rel_channel"), "title": ex.get("title", "")[:60],
                           "rival_s": round(sum(b - a for a, b in ex["kept_intervals_src"]), 1)}
    tpath = data / "work" / vid / f"{vid}.transcript.json"
    if not tpath.exists():
        return dict(rec, skipped=f"no transcript at {tpath}")
    tr = Transcript.from_json(tpath.read_text(encoding="utf-8"))
    banger = find_banger(an, tr, ex, cache)
    if not banger:
        return dict(rec, skipped="our finder found no banger overlapping the rival's cut")
    rec["banger"] = {k: banger.get(k) for k in ("start_s", "end_s", "flavour", "score", "found_by",
                                                 "start_quote", "end_quote")}
    span = ex["source"]["span"]
    case = {"start_s": max(0.0, span[0] - 300.0), "end_s": min(tr.duration_s, span[1] + 500.0), "banger": banger}
    key = f"{vid}:{int(banger['start_s'])}"
    picked = edit_examples.pick(banger, edit_examples.load(), 3, exclude=[ex["id"], vid])
    rec["examples"] = [p["id"] for p in picked]
    examples = [edit_examples.render(p, k + 1) for k, p in enumerate(picked)]
    # no speakers: labels exist only on the rival's own span and would point at it
    for which, mod in (("old", old), ("new", editor)):
        try:
            r = run_editor(which, mod, an, case, key, tr.words, cfg, None, examples)
        except Exception as exc:                                            # noqa: BLE001 - recorded
            r = {"ok": False, "refusal": f"{type(exc).__name__}: {exc}"}
        if r.get("ok"):
            r.update(compare(r["segments"], ex["kept_intervals_src"]))
        rec[which] = r
    lines = editor._banger_lines(case, tr.words, None)
    rows = rival_rows(ex, lines)
    try:
        seen = an.short_watch(rows)
        rec["rival_viewer"] = {"score": seen.get("score"), "why": seen.get("why")}
    except Exception as exc:                                                # noqa: BLE001
        rec["rival_viewer"] = {"error": str(exc)}
    return rec


def cmd_heldout(args) -> list[dict]:
    data = main_repo()
    lib = edit_examples.load()
    if args.ids:
        targets = [ex for ex in lib if ex["id"] in args.ids]
    else:
        targets = sorted(lib, key=lambda ex: -float(ex.get("views") or 0))[:args.n]
    an, old, cfg = analyzer(), load_old_editor(args.old_ref), plan_cfg()
    cache = OUT / "bangers"
    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        return list(pool.map(lambda ex: heldout_one(ex, an, old, cfg, data, cache), targets))


# ------------------------------------------------------------------ our cases

def ours_one(review: Path, an: Analyzer, old: Any, cfg: dict, data: Path) -> dict:
    man = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    se = man["short_editor"]
    case = dict(man["case"], banger=se["banger"])
    key = se["case_key"]
    vid = key.split(":")[0]
    tr = Transcript.from_json((data / "work" / vid / f"{vid}.transcript.json").read_text(encoding="utf-8"))
    words = [AWord(float(w.t), w.w, None) for w in tr.words]
    speakers = {}
    for w in json.loads((review / "speakers_words.json").read_text(encoding="utf-8")):
        i = int(w["i"])
        words[i] = AWord(float(w["t"]), words[i].w, float(w["e"]), True)
        speakers[i] = w["label"]
    for k in range(1, len(words)):                                          # short_align.apply's rule
        if words[k].t < words[k - 1].t:
            words[k].t = words[k - 1].t + 0.001
            if words[k].e is not None and words[k].e <= words[k].t:
                words[k].e = words[k].t + 0.04
    cfg = dict(cfg)
    src = next(iter(sorted((data / "work" / vid).glob(f"{key.replace(':', '_')}_*.mp4"))), None)
    if src is not None:
        offset = float(re.search(r"_(\d+(?:\.\d+)?)-\d", src.name).group(1))
        sil_db = float(cfg.get("silence_db", editor.BANGER_DEFAULTS["silence_db"]))
        min_s = float(cfg.get("min_silence_s", editor.BANGER_DEFAULTS["min_silence_s"]))
        cfg["verified_audio_silences"] = [[a + offset, b + offset] for a, b in
                                          render.detect_silences(src, noise_db=sil_db, min_silence_s=min_s)]
    plan = json.loads((review / "short_plan.json").read_text(encoding="utf-8"))
    today = next((n for n in plan.get("notes", []) if n.startswith("Edit:")), "")
    rec = {"review": review.name, "case_key": key, "silences_measured": src is not None,
           "today": {"duration_s": round(float(plan.get("duration_s") or 0), 1), "lines": len(plan.get("beats") or []),
                     "viewer": (lambda s: int(s[-1]) if s else None)(re.findall(r"viewer (\d+)/10", today))}}
    picked = edit_examples.pick(case["banger"], edit_examples.load(), 3)
    rec["examples"] = [p["id"] for p in picked]
    examples = [edit_examples.render(p, k + 1) for k, p in enumerate(picked)]
    for which, mod in (("old", old), ("new", editor)):
        try:
            rec[which] = run_editor(which, mod, an, case, key, words, cfg, speakers, examples)
        except Exception as exc:                                            # noqa: BLE001
            rec[which] = {"ok": False, "refusal": f"{type(exc).__name__}: {exc}"}
    return rec


def cmd_ours(args) -> list[dict]:
    data = main_repo()
    an, old, cfg = analyzer(), load_old_editor(args.old_ref), plan_cfg()
    dirs = [Path(d) if Path(d).is_absolute() else data / d for d in args.reviews]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        return list(pool.map(lambda d: ours_one(d, an, old, cfg, data), dirs))


# ------------------------------------------------------------------ report

def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


def report_heldout(rows: list[dict]) -> str:
    out = ["| short | rival s | old s | new s | old overlap | new overlap | old end | new end | "
           "old viewer | new viewer | rival viewer |", "|" + "---|" * 11]
    done = [r for r in rows if "skipped" not in r]
    for r in done:
        o, n = r.get("old", {}), r.get("new", {})
        out.append(f"| {r['id']} | {r['rival_s']} | {o.get('duration_s', '-')} | {n.get('duration_s', '-')} | "
                   f"{o.get('overlap', '-')} | {n.get('overlap', '-')} | {o.get('ending_match', '-')} | "
                   f"{n.get('ending_match', '-')} | {o.get('viewer', '-')} | {n.get('viewer', '-')} | "
                   f"{(r.get('rival_viewer') or {}).get('score', '-')} |")
    for r in rows:
        if "skipped" in r:
            out.append(f"skipped {r['id']}: {r['skipped']}")
    for w in ("old", "new"):
        ok = [r[w] for r in done if r.get(w, {}).get("ok")]
        out.append(f"{w}: n={len(ok)} overlap median {_med([x['overlap'] for x in ok])} "
                   f"mean {round(statistics.mean([x['overlap'] for x in ok]), 3) if ok else None}; "
                   f"length ratio median {_med([x['length_ratio'] for x in ok])}; "
                   f"length median {_med([x['duration_s'] for x in ok])} s; "
                   f"ending match {sum(x['ending_match'] for x in ok)}/{len(ok)}; "
                   f"opening match {sum(x['opening_match'] for x in ok)}/{len(ok)}; "
                   f"brain cut {sum(x['brain'] for x in ok)}/{len(ok)}; viewer median {_med([x['viewer'] for x in ok])}")
    out.append(f"rival length median {_med([r['rival_s'] for r in done])} s; rival viewer median "
               f"{_med([(r.get('rival_viewer') or {}).get('score') for r in done])}")
    return "\n".join(out)


def report_ours(rows: list[dict]) -> str:
    out = ["| case | today s / lines / viewer | old s / lines / viewer | new s / lines / viewer |", "|---|---|---|---|"]
    for r in rows:
        t, o, n = r["today"], r.get("old", {}), r.get("new", {})
        out.append(f"| {r['case_key']} | {t['duration_s']} / {t['lines']} / {t['viewer']} | "
                   f"{o.get('duration_s')} / {o.get('lines')} / {o.get('viewer')} | "
                   f"{n.get('duration_s')} / {n.get('lines')} / {n.get('viewer')} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("heldout")
    h.add_argument("--n", type=int, default=10)
    h.add_argument("--ids", nargs="*")
    o = sub.add_parser("ours")
    o.add_argument("reviews", nargs="+")
    for p in (h, o):
        p.add_argument("--old-ref", default=OLD_REF)
        p.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    rows = cmd_heldout(args) if args.cmd == "heldout" else cmd_ours(args)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = OUT / f"{stamp}-{args.cmd}"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    text = report_heldout(rows) if args.cmd == "heldout" else report_ours(rows)
    (dest / "report.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nwritten: {dest}")


if __name__ == "__main__":
    main()
