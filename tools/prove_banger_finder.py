"""Acceptance check for src/boydclips/banger_finder.py (spec/SPEC.md §3.3).

Positives: bangers Nathan posted or agreed with in his Grok session 2026-09-24.
Negatives: moments he called weak. The finder passes only if it finds every
positive (score >= HIT_SCORE overlapping the known span) and flags no negative
(score >= FALSE_SCORE overlapping the dud span).

    python tools/prove_banger_finder.py [--only NAME,...] [--pad 720]

Live model calls: ~7 windows per case. Results -> out/banger_proof/<stamp>.json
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

from boydclips.analyze import Analyzer            # noqa: E402
from boydclips.config import load_config          # noqa: E402
from boydclips.transcribe import get_transcript   # noqa: E402
from boydclips import banger_finder               # noqa: E402

HIT_SCORE = 6
FALSE_SCORE = 7

# name, video, known moment (s), span after it that counts as the same exchange
POSITIVES = [
    ("Warren marketplace", "JgvW7oCQxuI", 4420, 240),
    ("Brown pandemic 2017", "EZheFUi_rDc", 9220, 240),
    ("Chavez intoxicated", "0KcDwp5MMtM", 5280, 240),
    ("Castillo took off", "BG92t928UWk", 6565, 240),
    ("Morales immigration", "F3vubz14erw", 10490, 240),
    ("Curtis in bed", "06RuZWBg1EM", 5806, 240),
    ("Williams smoking", "1d6cTBawbCM", 1032, 240),
    ("Jenkins no pants", "2l6uQR_Y5lQ", 3800, 240),
    ("Ortiz king-size bed", "6ckz4HyEi_M", 2250, 240),
    ("Moore why didn't you report", "Y3UGSc7Cx3Q", 7954, 300),
    ("Porus no-contact", "Y3UGSc7Cx3Q", 8669, 360),
    ("Valdez bedroom fight", "g8D85ATxkGk", 10914, 300),
    # rival's most-viewed Boyd clip (891k): scolding -> handcuffs on camera
    ("Handcuffs 20-year-old (891k)", "h0UH9b8ymco", 6722, 180),
    # what they did / the turn (2026-10-05): v3 missed the drunk-with-infant hearing entirely
    ("Baby left in stolen car", "46Rh2_yk2kg", 11630, 240),
    ("Drunk with infant asleep", "1n5On7C6-UU", 6515, 150),
    ("Thought she was leaving -> custody", "Of3WRJrWw0U", 7804, 120),
    # Boyd lectures (v5, 2026-10-05): rival Facebook reels Nathan saved (docs/FB_SAVED_FINDS_2026-10-05.md)
    # the reel stitches 10093 (why are you hitting your mom) with 10571 (only one mom); same exchange
    ("Lecture: only one mom", "lp5dYPkvM3U", 10093, 540),
    ("Lecture: grown men in the house", "K5qQyyhH_00", 3737, 90),
    ("Lecture: five-year-old's record", "F8XrPJKyRE0", 10977, 120),
    ("Lecture: pointing guns, get a job", "ZoWTH78M-RE", 7531, 390),
    ("Lecture: time out, I got life", "5Kj4wFtBthE", 5259, 90),
    # v6 2026-10-07: Facebook rival reels Nathan saved (data/fb_rivals/miss_analysis_2026-10-07.md)
    ("Overrules State: six years wasn't the answer (31k+21k)", "oA94a0pW5yI", 2030, 150),
    ("Lecture: do you like your hair (83k)", "ucEysyE4EuY", 6253, 60),
    ("Lecture: not even a goldfish (18k)", "V6Rl8aveN-c", 2960, 120),
]
# name, video, dud span start, end, scan start, scan end
NEGATIVES = [
    ("Late lawyer reset", "aI8GLUUI05Q", 123, 372, 0, 600),
    ("Escobar paperwork mix-up", "X4fifbLpvYs", 10480, 10600, 10300, 10900),
    # Boyd reading the probation report aloud just before the handcuffs
    ("Probation report read aloud", "h0UH9b8ymco", 6613, 6700, 6500, 6720),
    # Boyd's aside on mental-health funding (rival reel, 3.7K views): commentary on the system, not a lecture at
    # the person; kept out so general commentary does not flood the finder
    ("Mental-health funding aside", "5C7tH8UVWPk", 3732, 3775, 3600, 3900),
    # rival-clipped (8.9K) plea paperwork whose views came from the title (2026-10-07)
    ("Plea admonishments, injury to a child", "oA94a0pW5yI", 2737, 2902, 2640, 3180),
]


def _overlaps(b, a0, a1):
    return min(b["end_s"], a1) - max(b["start_s"], a0) > 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--pad", type=float, default=720.0)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--model", default="", help="override analysis.model for the finder (cost test)")
    args = ap.parse_args()
    only = {s.strip().lower() for s in args.only.split(",") if s.strip()}

    cfg = load_config()
    cfg._data["analysis"]["max_model_calls_per_run"] = 10_000
    if args.model:
        cfg._data["analysis"]["model"] = args.model

    jobs = []
    for name, vid, t, span in POSITIVES:
        jobs.append(("pos", name, vid, t - 60, t + span, max(0, t - args.pad), t + args.pad))
    for name, vid, d0, d1, s0, s1 in NEGATIVES:
        jobs.append(("neg", name, vid, d0, d1, s0, s1))
    if only:
        jobs = [j for j in jobs if any(o in j[1].lower() for o in only)]

    def run(job):
        kind, name, vid, a0, a1, s0, s1 = job
        analyzer = Analyzer(cfg)
        tr = get_transcript(vid, ROOT / "work" / vid, whisper_fallback=False)
        started = time.time()
        res = banger_finder.find(analyzer, tr, s0, s1, workers=3, min_score=1)
        near = [b for b in res["bangers"] if _overlaps(b, a0, a1)]
        if kind == "pos":
            ok = any(b["score"] >= HIT_SCORE for b in near)
        else:
            ok = not any(b["score"] >= FALSE_SCORE for b in near)
        return {"kind": kind, "name": name, "video_id": vid, "target": [a0, a1],
                "pass": ok, "near": near, "elsewhere": [b for b in res["bangers"] if b not in near],
                "ungrounded": res["ungrounded"], "errors": res["errors"],
                "windows": res["windows"], "seconds": round(time.time() - started)}

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run, jobs))

    out = ROOT / "out" / "banger_proof"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps({"version": banger_finder.VERSION, "model": cfg.get("analysis.model"),
                                "results": results},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    for r in results:
        best = max((b["score"] for b in r["near"]), default=0)
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['kind']}  {r['name']:<30} "
              f"best-near={best:<2} elsewhere={len(r['elsewhere'])} "
              f"ungrounded={len(r['ungrounded'])} errors={len(r['errors'])} {r['seconds']}s")
    passed = sum(r["pass"] for r in results)
    print(f"\n{passed}/{len(results)} passed -> {path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
