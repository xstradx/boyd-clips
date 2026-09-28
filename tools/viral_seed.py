"""Viral-seeded sourcing (spec/SPEC.md §3.1).

Nathan: "for now until further notice get viral clips or clips from already
viral judge boyd videos and then we clip them ourselves".

A rival's most-viewed Boyd videos are already aligned to spans of our own
docket transcripts (state/clip_alignment.json, scripts/align_clips.py). This
reads each aligned span with the banger finder and lists the exact exchanges
worth re-clipping from the original stream, ranked, as quoted lines for Nathan
to pick from (§3.4). Nothing is cut or rendered here.

    python tools/viral_seed.py [--top 20] [--min-score 6]

Output: out/viral_seed/<stamp>.json and .md
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import banger_finder                 # noqa: E402
from boydclips.analyze import Analyzer              # noqa: E402
from boydclips.censor import censor                 # noqa: E402
from boydclips.config import load_config            # noqa: E402
from boydclips.transcribe import get_transcript     # noqa: E402

CATALOGS = {"courtroomtime": ROOT / "research/reference/courtroomtime/catalog.json"}
ALIGNMENT = ROOT / "state/clip_alignment.json"
PAD_S = 60.0


def seeds(top: int) -> list[dict]:
    """Rival videos with view counts that are aligned to one of our dockets."""
    aligned = json.loads(ALIGNMENT.read_text(encoding="utf-8"))
    rows = []
    for channel, path in CATALOGS.items():
        for r in json.loads(path.read_text(encoding="utf-8")):
            a = aligned.get(r.get("id"))
            if not a or not r.get("views"):
                continue
            rows.append({"channel": channel, "rival_id": r["id"], "rival_title": r.get("title", ""),
                         "views": int(r["views"]), "video_id": a["video_id"],
                         "span": [max(0.0, a["start_s"] - PAD_S), a["end_s"] + PAD_S]})
    rows.sort(key=lambda x: -x["views"])
    return rows[:top]


def already_made(video_id: str, a: float, b: float) -> str | None:
    """A local review folder whose manifest covers this moment, if any."""
    for m in (ROOT / "out/review").glob("*/manifest.json"):
        try:
            man = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(man, dict):
            continue
        src, case = man.get("source"), man.get("case")
        src = src if isinstance(src, dict) else {}
        case = case if isinstance(case, dict) else {}
        vid = src.get("video_id") or man.get("video_id")
        if vid == video_id and case.get("start_s") is not None \
                and min(b, float(case.get("end_s") or 0)) - max(a, float(case["start_s"])) > 0:
            return m.parent.name
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--min-score", type=int, default=6)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    cfg = load_config()
    cfg._data["analysis"]["max_model_calls_per_run"] = 10_000

    def run(seed):
        tr = get_transcript(seed["video_id"], ROOT / "work" / seed["video_id"], whisper_fallback=False)
        res = banger_finder.find(Analyzer(cfg), tr, *seed["span"], workers=3, min_score=args.min_score)
        return seed, res

    started = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run, seeds(args.top)))

    picks, errors = [], []
    for seed, res in results:
        errors += [{**e, "video_id": seed["video_id"]} for e in res["errors"]]
        for b in res["bangers"]:
            picks.append({**b, "rival": {k: seed[k] for k in ("channel", "rival_id", "rival_title", "views")},
                          "source_url": f"https://www.youtube.com/watch?v={b['video_id']}&t={int(b['start_s'])}s",
                          "already_made": already_made(b["video_id"], b["start_s"], b["end_s"])})
    picks.sort(key=lambda p: (-p["score"], -p["rival"]["views"]))

    out = ROOT / "out" / "viral_seed"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    payload = {"finder": banger_finder.VERSION, "seeds": len(results), "picks": picks, "errors": errors,
               "seconds": round(time.time() - started)}
    (out / f"{stamp}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [f"# Viral-seeded picks — {stamp}", "",
             f"{len(picks)} bangers from the {len(results)} most-viewed rival videos we can trace to the "
             f"original stream. Ranked by banger score, then rival views. Text is censored; audio is not.", ""]
    for n, p in enumerate(picks, 1):
        m, s = divmod(int(p["start_s"]), 60)
        h, m = divmod(m, 60)
        lines += [f"## {n}. {p['flavour']} — score {p['score']} — {int(p['end_s'] - p['start_s'])}s",
                  f"Rival: \"{censor(p['rival']['rival_title'])}\" ({p['rival']['views']:,} views)",
                  f"Source: {p['source_url']}  ({h}:{m:02d}:{s:02d})",
                  f"Why: {censor(p['why'])}", ""]
        lines += [f"> {censor(x)}" for x in p["exchange"]]
        if p["already_made"]:
            lines += ["", f"_Already made locally: {p['already_made']}_"]
        lines.append("")
    if errors:
        lines += ["## Windows that failed to read", ""] + [f"- {e['video_id']} {e['window']}: {e['error']}" for e in errors]
    (out / f"{stamp}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(picks)} picks from {len(results)} seeds, {len(errors)} errors, "
          f"{payload['seconds']}s -> {out / stamp}.md")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
