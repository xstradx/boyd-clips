"""Run the gates (and optionally the stranger-test reviewer) on an already built work folder.
  python rebuild/recheck.py WORK_DIR short|long [--review] [--vid ID --start S --end S]"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import lib, gates, reviewer

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("mode"); ap.add_argument("--review", action="store_true")
    ap.add_argument("--vid", default="-a6B47V7sIk"); ap.add_argument("--start", type=float, default=1799); ap.add_argument("--end", type=float, default=2392)
    x = ap.parse_args()
    work = Path(x.work)
    info = lib.jload(work / x.mode / f"{x.mode}_build.json")
    P = lib.jload(work / "plan.json")
    g = gates.check(info, P, work / x.mode, x.vid, (x.start, x.end))
    print(json.dumps({"blockers": g["blockers"], "warnings": g["warnings"],
                      "caption_sync": g["checks"].get("caption_sync"), "motion": g["checks"].get("motion"),
                      "speaker": g["checks"].get("speaker_on_screen"), "lufs": g["checks"].get("lufs"), "tp": g["checks"].get("true_peak"),
                      "face_overlap": g["checks"].get("face_overlap")}, indent=1, default=str))
    if x.review:
        r = reviewer.review(Path(info["final"]), x.mode, (P.get(x.mode) or {}).get("title", ""), work / x.mode, facts=reviewer.facts_text(info, g))
        print(json.dumps({k: r.get(k) for k in ("verdict", "total", "scores", "friend_sentence", "fixes", "seen_and_heard")}, indent=1))
