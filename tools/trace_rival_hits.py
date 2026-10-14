"""Where did each rival-proven Boyd moment fall out of our picker?

Nathan 2026-10-07: "look which ones perform good and then see why you didnt catch the good performing ones when
you pick the transcripts ... fix where it catches all those winning cases". For every Facebook rival reel aligned
to one of our streams (tools/fb_rivals.py -> state/fb_rival_alignment.json), this follows the moment through each
stage that could have surfaced it and names the first stage that lost it:

    no_transcript -> not_analyzed -> finder_missed (banger finder read it, returned nothing there)
    -> below_min_score -> case_ineligible -> caught

`caught` means a banger at or above the configured min score overlaps the moment and the hearing is eligible.
Run after the backlog analysis or a finder change; the catch rate is the regression number.

    python tools/trace_rival_hits.py [--min-views 5000] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PAD = 45.0          # a banger this close to the rival's moment counts as the same exchange


def _min_score() -> int:
    try:
        from boydclips.config import load_config
        return int(load_config().get("analysis.banger_finder.min_score", 5))
    except Exception:
        return 5


def trace(min_views: int = 0) -> list[dict]:
    reels = json.loads((ROOT / "data" / "fb_rivals" / "reels.json").read_text(encoding="utf-8"))
    db = sqlite3.connect(ROOT / "state" / "pipeline.db")
    min_score = _min_score()
    out = []
    for r in reels.values():
        if r.get("status") != "aligned" or r.get("views", 0) < min_views:
            continue
        a = r["align"]
        vid, s, e = a["video_id"], float(a["start_s"]), float(a["end_s"])
        row = {"reel": r["id"], "views": r.get("views", 0), "page": r.get("page", ""), "title": r.get("title", "")[:90],
               "video_id": vid, "start_s": s, "end_s": e}
        d = db.execute("select docket_date, status, analyzed_at from dockets where video_id=?", (vid,)).fetchone()
        row["docket_date"], row["docket_status"] = (d[0], d[1]) if d else (None, None)
        if not (ROOT / "work" / vid / f"{vid}.transcript.json").exists():
            row["stage"] = "no_transcript"
            out.append(row)
            continue
        bj = ROOT / "work" / vid / "bangers.json"
        if not bj.exists():
            row["stage"] = "not_analyzed"
            out.append(row)
            continue
        b = json.loads(bj.read_text(encoding="utf-8"))
        row["finder_version"] = b.get("version")
        near = [x for x in b.get("bangers", []) if x["start_s"] < e + PAD and x["end_s"] > s - PAD]
        ungrounded = [x for x in b.get("ungrounded", [])
                      if x["window"][0] < e and x["window"][1] > s]
        row["bangers_near"] = [{k: x[k] for k in ("start_s", "end_s", "score", "flavour", "why")} for x in near]
        row["ungrounded_near"] = len(ungrounded)
        if not near:
            row["stage"] = "finder_missed"
            # the rival-proven route (analysis.banger_finder.rival_min_views) can still make the hearing eligible
            for ck, cs, ce, payload in db.execute(
                    "select case_key, start_s, end_s, payload from cases where video_id=? and start_s<? and end_s>?",
                    (vid, e, s)).fetchall():
                p = json.loads(payload or "{}")
                if p.get("eligible") and (p.get("banger") or {}).get("flavour") == "rival_proven":
                    row["stage"] = "caught_rival_proof"
            out.append(row)
            continue
        best = max(x["score"] for x in near)
        if best < min_score:
            row["stage"] = "below_min_score"
            out.append(row)
            continue
        cases = db.execute("select case_key, start_s, end_s, payload from cases where video_id=? and start_s<? and end_s>?",
                           (vid, e, s)).fetchall()
        elig = []
        for ck, cs, ce, payload in cases:
            p = json.loads(payload or "{}")
            elig.append({"case_key": ck, "eligible": p.get("eligible"), "why_not": p.get("ineligible_reason")})
        row["cases"] = elig
        row["stage"] = "caught" if any(c["eligible"] for c in elig) or not elig else "case_ineligible"
        out.append(row)
    return sorted(out, key=lambda x: -x["views"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-views", type=int, default=0)
    ap.add_argument("--json")
    args = ap.parse_args()
    rows = trace(args.min_views)
    for x in rows:
        nb = ", ".join(f"{b['score']}/{b['flavour']}" for b in x.get("bangers_near", [])) or "-"
        print(f"{x['views']:>7,} {x['stage']:<16} {x['video_id']} {x['start_s']:>7.0f}s {x.get('docket_date') or '?':<10} "
              f"near:[{nb}] {x['title'][:50]}".encode("ascii", "replace").decode())
    caught = sum(1 for x in rows if x["stage"].startswith("caught"))
    print(f"caught {caught}/{len(rows)}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
