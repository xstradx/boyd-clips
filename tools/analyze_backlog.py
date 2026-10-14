"""Analyse every transcribed-but-unanalysed docket (Nathan 2026-10-05: "analyse the transcribed streams").

On 2026-10-05, 1,619 of 1,710 dockets had transcripts but had never been split into hearings or read by the
banger finder, so nothing in them could be picked (docs/FB_SAVED_FINDS_2026-10-05.md). Order: newest docket
date first (Nathan 2026-10-05), including streams analysed with an older finder version; the queue is re-read
whenever a slot frees, so newly transcribed streams slot in by date. Each stream runs `boydclips.cli analyze` in its own process. A failed stream stays
unanalysed and is retried on the next run, so the job can be stopped and restarted at any time.

    python tools/analyze_backlog.py [--workers 2] [--limit N] [--refresh-old]
Log: logs/analyze_backlog.log (one line per stream); per-stream output in logs/analyze_backlog/.
Stop: create logs/analyze_backlog.STOP (finishes the streams in flight, then exits).
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "analyze_backlog.log"
OUT = ROOT / "logs" / "analyze_backlog"
STOP = ROOT / "logs" / "analyze_backlog.STOP"


def _rival_streams() -> set[str]:
    vids: set[str] = set()
    for p in (ROOT / "state" / "clip_alignment.json", ROOT / "state" / "fb_rival_alignment.json"):
        if p.exists():
            for a in json.loads(p.read_text(encoding="utf-8")).values():
                if isinstance(a, dict) and a.get("video_id"):
                    vids.add(a["video_id"])
    return vids


def queue(refresh_old: bool) -> list[str]:
    db = sqlite3.connect(ROOT / "state" / "pipeline.db")
    rows = db.execute("select video_id, coalesce(docket_date,''), status from dockets").fetchall()
    has_tr = lambda v: (ROOT / "work" / v / f"{v}.transcript.json").exists()
    # Newest dockets first (Nathan 2026-10-05: "It should be newer videos"); rival proof no longer jumps the
    # date order. Undated streams (titled "Judge Boyd's Zoom Meeting") go last.
    todo = [(v, d) for v, d, s in rows if s == "transcribed" and has_tr(v)]
    if refresh_old:
        # streams whose saved finder read predates the current finder version (re-running after a restart
        # must not redo streams this job already read)
        sys.path.insert(0, str(ROOT / "src"))
        from boydclips.banger_finder import VERSION

        def stale(v: str) -> bool:
            p = ROOT / "work" / v / "bangers.json"
            try:
                return json.loads(p.read_text(encoding="utf-8")).get("version") != VERSION
            except Exception:
                return True
        todo += [(v, d) for v, d, s in rows if s == "analyzed" and stale(v)]
    # Rival-proven streams first, then newest (2026-10-07): Nathan's saved rival reels showed 19 of 32 winning
    # moments sat in streams this job had not reached yet (it works newest-first and stopped on 2026-10-06 at
    # March 2024). A stream a rival already clipped is a known winner; read it before untested ones.
    rivals = _rival_streams()
    todo.sort(key=lambda x: (x[0] in rivals, x[1] or "0000"), reverse=True)
    return [v for v, _ in todo]


def one(vid: str) -> tuple[str, int, float]:
    t = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{vid}.log", "w", encoding="utf-8") as fh:
        rc = subprocess.run([sys.executable, "-m", "boydclips.cli", "analyze", "--", vid], cwd=ROOT,  # "--": ids may start with "-"
                            stdout=fh, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode
    return vid, rc, time.time() - t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--refresh-old", action="store_true", help="also re-read streams analysed by an older finder")
    a = ap.parse_args()
    todo = queue(a.refresh_old)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    fails_in_row = 0
    with open(LOG, "a", encoding="utf-8") as log, ThreadPoolExecutor(a.workers) as pool:
        log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} start {len(todo)} streams, {a.workers} workers\n")
        log.flush()
        running: dict = {}
        tried: set[str] = set()
        failed: set[str] = set()
        pauses = 0
        while True:
            while len(running) < a.workers and not STOP.exists():
                # re-read the queue each time: streams transcribed meanwhile slot in by date
                fresh = [v for v in queue(a.refresh_old) if v not in tried]
                if a.limit and len(tried) >= a.limit or not fresh:
                    break
                vid = fresh[0]
                tried.add(vid)
                running[pool.submit(one, vid)] = vid
            if not running:
                break
            done = next((f for f in running if f.done()), None)
            if done is None:
                time.sleep(2)
                continue
            running.pop(done)
            vid, rc, secs = done.result()
            fails_in_row = 0 if rc == 0 else fails_in_row + 1
            if rc != 0:
                failed.add(vid)
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'OK  ' if rc == 0 else 'FAIL'} {vid} {secs:.0f}s\n")
            log.flush()
            if fails_in_row >= 6:      # e.g. the model's usage limit: don't burn through the queue
                # It used to stop for good here; on 2026-10-06 that left 975 streams unread for a day and a half
                # and most of Nathan's saved rival winners unpicked. Wait for the limit to reset, then retry the
                # streams that failed; stop only after 12 such pauses.
                pauses += 1
                if pauses > 12:
                    log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} stopping: 6 failures in a row, 12 pauses\n")
                    STOP.touch()
                else:
                    log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pausing 1 h: 6 failures in a row\n")
                    log.flush()
                    for _ in range(360):
                        if STOP.exists():
                            break
                        time.sleep(10)
                    tried -= failed
                    failed.clear()
                    fails_in_row = 0
        log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} end\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
