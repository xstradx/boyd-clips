"""Daily caption-only watcher for the other judges' channels (no video, no AI).

Nathan, 2026-10-04: set up the daily grabber for Simpson, McNally and Middleton,
and keep usage low. Simpson's channel keeps only the last couple of streams, so
captions are pulled the day a stream appears and kept here even after the
stream is taken down.

For every new stream: list the channel (flat playlist), download the English
auto-captions as json3, scan them with plain regexes, and write a report of the
windows that look like drama. Video is downloaded later, only for a hit Nathan
or Claude picks. Requests are sequential with pauses: parallel scraping tripped
YouTube's bot check on 2026-10-04, and a bot check stops the run (never bypassed).

    python tools/judge_watch.py            # all judges
    python tools/judge_watch.py --judge simpson
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "judge_watch"
SEEN = OUT / "seen.json"

JUDGES = {
    "simpson": "https://www.youtube.com/@honjcedricsimpsonlivefeed4076/streams",
    "mcnally": "https://www.youtube.com/channel/UCVeZvVe8Q46fONEnzvQEjxw/streams",
    "middleton": "https://www.youtube.com/@judgejeffreymiddleton7573/streams",
}

# Weight 3: the moments these judges go viral for. Weight 1: supporting signs.
STRONG = re.compile(
    r"(are you driving|you(?:'re| are) driving|pull over|pulled over|in (?:the|your) car|"
    r"suspended license|license is suspended|you(?:'re| are) lying|that'?s a lie|you lied|"
    r"contempt|take (?:her|him) into custody|remanded|turn (?:on|off) your camera|"
    r"are you (?:in bed|smoking|drinking|at work)|put (?:on )?(?:a |your )?shirt|"
    r"do not interrupt|don'?t interrupt|watch your (?:tone|mouth)|sovereign|"
    r"i do not consent|warrant for your arrest|bench warrant)", re.I)
WEAK = re.compile(
    r"(\[laughter\]|are you serious|excuse me|i don'?t care|that'?s not true|"
    r"stop talking|let me finish|be quiet|you need to (?:stop|leave)|unbelievable|"
    r"what are you doing|where are you)", re.I)
WINDOW_S = 180
MIN_SCORE = 4


# yt-dlp needs a JavaScript runtime for some channels (McNally's streams read
# "not available" without one). Deno came from winget on 2026-10-04; a
# scheduled task may start before the user PATH picks it up.
for _deno in (Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages").glob("DenoLand.Deno_*"):
    os.environ["PATH"] = str(_deno) + os.pathsep + os.environ.get("PATH", "")


def run(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    # pythonw has no console, so console children need this flag to stay hidden.
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout,
                          creationflags=creationflags)


def bot_checked(proc: subprocess.CompletedProcess) -> bool:
    return "confirm you" in (proc.stderr or "")


def list_streams(url: str) -> list[dict]:
    p = run(["yt-dlp", "--flat-playlist", "--playlist-end", "15",
             "--print", "%(id)s\t%(title)s\t%(duration)s", url])
    if bot_checked(p):
        raise SystemExit("YouTube bot check - stopped, not bypassed")
    rows = []
    for line in p.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and len(parts[0]) == 11:
            rows.append({"id": parts[0], "title": parts[1], "duration": parts[2]})
    return rows


def fetch_captions(vid: str, folder: Path) -> Path | None:
    out = folder / f"{vid}.en.json3"
    if out.exists():
        return out
    p = run(["yt-dlp", "--skip-download", "--write-auto-subs", "--sub-langs", "en",
             "--sub-format", "json3", "-o", str(folder / vid), "--", vid])
    if bot_checked(p):
        raise SystemExit("YouTube bot check - stopped, not bypassed")
    return out if out.exists() else None


def segments(path: Path) -> list[tuple[float, str]]:
    d = json.loads(path.read_text(encoding="utf-8"))
    segs = []
    for e in d.get("events", []):
        s = "".join(x.get("utf8", "") for x in e.get("segs") or []).strip()
        if s:
            segs.append((e.get("tStartMs", 0) / 1000, s.replace("\n", " ")))
    return segs


def scan(segs: list[tuple[float, str]]) -> list[dict]:
    """Score sliding 3-minute windows; keep the best non-overlapping ones."""
    marks = []
    for t, s in segs:
        w = 3 * len(STRONG.findall(s)) + len(WEAK.findall(s))
        if w:
            marks.append((t, w, s))
    windows = []
    for i, (t0, _, _) in enumerate(marks):
        inside = [m for m in marks[i:] if m[0] < t0 + WINDOW_S]
        score = sum(m[1] for m in inside)
        if score >= MIN_SCORE:
            windows.append({"t": int(t0), "score": score,
                            "lines": [m[2][:120] for m in inside][:6]})
    windows.sort(key=lambda w: -w["score"])
    kept = []
    for w in windows:
        if all(abs(w["t"] - k["t"]) >= WINDOW_S for k in kept):
            kept.append(w)
    return kept[:8]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", choices=sorted(JUDGES))
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    seen = json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else {}
    today = dt.date.today().isoformat()
    report = [f"# Judge watch {today}", ""]
    for name, url in JUDGES.items():
        if args.judge and name != args.judge:
            continue
        folder = OUT / name
        folder.mkdir(exist_ok=True)
        new = [s for s in list_streams(url) if s["id"] not in seen]
        time.sleep(10)
        report.append(f"## {name} - {len(new)} new stream(s)")
        for s in new:
            cap = fetch_captions(s["id"], folder)
            time.sleep(15)
            hits = scan(segments(cap)) if cap else []
            seen[s["id"]] = {"judge": name, "title": s["title"], "date": today,
                             "captions": bool(cap), "hits": len(hits)}
            report.append(f"- {s['title']} ({s['id']}): "
                          + ("no captions yet" if not cap else f"{len(hits)} hit(s)"))
            for h in hits:
                report.append(f"  - [{h['t'] // 60}:{h['t'] % 60:02d}]"
                              f"(https://www.youtube.com/watch?v={s['id']}&t={h['t']}s) "
                              f"score {h['score']}: " + " / ".join(h["lines"][:3]))
            if not cap:
                del seen[s["id"]]      # retry tomorrow; captions can lag a live stream
        report.append("")
    SEEN.write_text(json.dumps(seen, indent=1), encoding="utf-8")
    (OUT / f"{today}.md").write_text("\n".join(report), encoding="utf-8")
    if sys.stdout:                     # None under pythonw (the scheduled task)
        print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
