"""What the posted videos actually did - the ground truth the finder and the
click check are judged against.

Nathan's bar is "people talking in the comments". This reads the public
counters of every Short and long-form on Texas Trial Tracker (no Google login
needed: views, likes, comment count, upload date, length), appends a dated
snapshot to state/outcomes.jsonl, and writes a ranked table with views per day
and comments per 1,000 views. Where a video can be traced to its review folder
(by video id in UPLOAD-RESULT.json / DELIVERY.md, else by exact title), the
row carries the banger score and click scores we gave it, so the scoring can be
checked against reality.

    python tools/outcomes.py [--limit 60]

Watch time and retention need the Analytics API (one-time Google login, see
the youtube-channel skill); this does not.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips.config import load_config  # noqa: E402

CHANNEL = "https://www.youtube.com/channel/UCT5Fde6OzBSFRmxw5mPn2CA"   # Texas Trial Tracker
LEDGER = ROOT / "state" / "outcomes.jsonl"


def _ytdlp() -> str:
    return str(load_config().get("source.yt_dlp") or "yt-dlp")


def listing(limit: int) -> list[dict]:
    rows = []
    for tab, kind in (("shorts", "short"), ("videos", "longform")):
        out = subprocess.run([_ytdlp(), "--flat-playlist", "--no-warnings", "--playlist-end", str(limit),
                              "--print", "%(id)s\t%(title)s", f"{CHANNEL}/{tab}"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300).stdout
        for line in out.splitlines():
            if "\t" in line:
                vid, title = line.split("\t", 1)
                rows.append({"video_id": vid, "title": title, "kind": kind})
    return rows


def counters(vid: str) -> dict:
    out = subprocess.run([_ytdlp(), "--skip-download", "--no-warnings", "--js-runtimes", "node",
                          "--print", "%(view_count)s|%(comment_count)s|%(like_count)s|%(upload_date)s|%(duration)s",
                          f"https://www.youtube.com/watch?v={vid}"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300).stdout.strip()
    parts = (out.splitlines() or [""])[-1].split("|")

    def num(x):
        return int(x) if x.isdigit() else None
    if len(parts) != 5:
        return {"error": out[-200:]}
    return {"views": num(parts[0]), "comments": comment_total(vid), "likes": num(parts[2]),
            "upload_date": parts[3], "duration_s": num(parts[4])}


def comment_total(vid: str) -> int | None:
    """The comment count YouTube shows under the video. yt-dlp's comment_count
    is only how many comments it downloaded (checked 2026-09-28: 1 or 5, never
    the 214 the page shows), so read the page's own counter."""
    import urllib.request
    req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}",
                                 headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"})
    try:
        page = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    except OSError:
        return None
    m = re.search(r'"contextualInfo":\{"runs":\[\{"text":"([0-9.,]+)([KM]?)"', page)
    if not m:
        return _counted(vid)            # Shorts load the counter later; count instead
    n = float(m.group(1).replace(",", ""))
    return int(n * {"": 1, "K": 1_000, "M": 1_000_000}[m.group(2)])


COUNT_CAP = 1000


def _counted(vid: str) -> int | None:
    """Count comments by downloading them (Shorts), up to COUNT_CAP; a value at
    the cap means "at least"."""
    out = subprocess.run([_ytdlp(), "--skip-download", "--no-warnings", "--js-runtimes", "node",
                          "--get-comments", "--extractor-args",
                          f"youtube:max_comments={COUNT_CAP},all,all,{COUNT_CAP}",
                          "--print", "%(comment_count)s", f"https://www.youtube.com/watch?v={vid}"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=600).stdout.strip()
    last = (out.splitlines() or [""])[-1]
    return int(last) if last.isdigit() else None


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def case_links() -> tuple[dict, dict]:
    """video id -> review folder, and normalized title -> review folder."""
    by_id, by_title = {}, {}
    for d in (ROOT / "out" / "review").iterdir():
        if not d.is_dir():
            continue
        for f in ("UPLOAD-RESULT.json", "DELIVERY.md", "UPLOAD.txt"):
            p = d / f
            if p.is_file():
                for vid in re.findall(r"(?:watch\?v=|shorts/|\"video_id\": \")([A-Za-z0-9_-]{11})",
                                      p.read_text(encoding="utf-8", errors="ignore")):
                    by_id.setdefault(vid, d.name)
        m = d / "manifest.json"
        if m.is_file():
            try:
                man = json.loads(m.read_text(encoding="utf-8"))
            except ValueError:
                continue
            pkg = man.get("packaging") if isinstance(man, dict) else None
            if isinstance(pkg, dict):
                for p in pkg.get("packaging_pairs") or []:
                    by_title.setdefault(_norm(p.get("title", "")), d.name)
    return by_id, by_title


def scores_for(folder: str | None) -> dict:
    if not folder:
        return {}
    m = ROOT / "out" / "review" / folder / "manifest.json"
    try:
        man = json.loads(m.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    case = man.get("case") if isinstance(man.get("case"), dict) else {}
    pkg = man.get("packaging") if isinstance(man.get("packaging"), dict) else {}
    banger = case.get("banger") or {}
    return {"banger_score": banger.get("score"), "flavour": banger.get("flavour"),
            "click_scores": {k: v.get("score") for k, v in ((pkg.get("click_check") or {}).get("scores") or {}).items()}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=60)
    args = ap.parse_args()
    rows = listing(args.limit)
    # One at a time with a pause: 70 parallel lookups on 2026-09-28 tripped
    # YouTube's "confirm you're not a bot" wall for the whole pipeline.
    import time
    stats = []
    for r in rows:
        stats.append(counters(r["video_id"]))
        time.sleep(2.0)
    by_id, by_title = case_links()
    today = dt.date.today()
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    snap = []
    for r, s in zip(rows, stats):
        folder = by_id.get(r["video_id"]) or by_title.get(_norm(r["title"]))
        row = {**r, **s, "fetched_at": stamp, "review_folder": folder, **scores_for(folder)}
        if s.get("upload_date") and s.get("views") is not None:
            up = dt.datetime.strptime(s["upload_date"], "%Y%m%d").date()
            row["days_up"] = max(1, (today - up).days)
            row["views_per_day"] = round(s["views"] / row["days_up"], 1)
            if s.get("comments") is not None and s["views"]:
                row["comments_per_1k"] = round(1000 * s["comments"] / s["views"], 2)
        snap.append(row)
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as fh:
        for row in snap:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    snap.sort(key=lambda x: -(x.get("views") or 0))
    out = ROOT / "out" / "outcomes"
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# Texas Trial Tracker outcomes — {stamp}", "",
             "| kind | views | /day | comments | per 1k | likes | days | banger | clicks | title |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for x in snap:
        clicks = ",".join(f"{k}{v}" for k, v in (x.get("click_scores") or {}).items())
        lines.append(f"| {x['kind']} | {x.get('views', '')} | {x.get('views_per_day', '')} | "
                     f"{x.get('comments', '')} | {x.get('comments_per_1k', '')} | {x.get('likes', '')} | "
                     f"{x.get('days_up', '')} | {x.get('banger_score') or ''} | {clicks} | "
                     f"{x['title'].replace('|', '/')} |")
    (out / f"{today.isoformat()}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    errs = sum(1 for x in snap if x.get("error"))
    print(f"{len(snap)} videos, {errs} errors -> {out / (today.isoformat() + '.md')} + {LEDGER}")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
