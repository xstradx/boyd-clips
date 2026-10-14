"""Turn the Studio retention readings into evidence an editor can act on.

For every Short with a reading in state/studio/<id>.json (written by
studio_retention_reader.js, see README.md):
  1. download the posted file from YouTube (work/audience/yt/<id>.mp4);
  2. transcribe it with word timings (large-v3, work/audience/words/<id>.json);
  3. find the hook numbers and the cliffs - seconds where an unusual share of
     the remaining audience left - and grab frames at 0.3 s, 1.5 s, 3 s and
     after each cliff;
  4. write one analyst packet per Short (work/audience/packets/<id>.txt) for
     the ANALYST_BRIEF.md pass, and research/audience/<date>/metrics.json.

The analysts' notes, the hook bank and research/AUDIENCE_LESSONS.md are then
written from these packets (README.md, steps 3-4). Nothing here changes a
video or YouTube.

    python tools/audience/learn.py [--only ID ...] [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "work" / "audience"


def curve(reading: dict) -> dict[int, float]:
    return {int(p["t_s"]): float(p["pct"]) for p in reading.get("retention") or []}


def at(c: dict[int, float], t: float) -> float:
    return c[min(c, key=lambda k: abs(k - t))]


def metrics(vid: str, reading: dict) -> dict:
    c = curve(reading)
    dur = int(reading.get("duration_s") or max(c))
    losses = []
    for t in range(4, dur - 2):
        a, b = at(c, t), at(c, t + 2)
        losses.append(((a - b) / a * 100 if a else 0.0, t))
    typical = sorted(x for x, _ in losses)[len(losses) // 2] if losses else 0.0
    cliffs = [[t, round(x, 1)] for x, t in sorted(losses, reverse=True)[:3] if x > max(2.5 * typical, 4.0)]
    s0 = at(c, 0)
    return {"id": vid, "stayed": reading.get("stayed_to_watch_pct"), "dur": dur,
            "avd_s": reading.get("average_view_duration_s"),
            "keep3": round(at(c, 3) / s0 * 100), "keep10": round(at(c, 10) / s0 * 100),
            "med2s": round(typical, 1), "cliffs": cliffs}


def download(vid: str) -> Path:
    out = WORK / "yt" / f"{vid}.mp4"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "bv*[height<=1280]+ba/b", "--merge-output-format",
                        "mp4", "-o", str(out), f"https://www.youtube.com/shorts/{vid}"], check=True)
    return out


def transcribe(videos: list[Path]) -> None:
    todo = [v for v in videos if not (WORK / "words" / f"{v.stem}.json").exists()]
    if not todo:
        return
    from faster_whisper import WhisperModel  # noqa: PLC0415 - heavy, only when needed
    model = WhisperModel("large-v3", device="auto", compute_type="auto")
    (WORK / "words").mkdir(parents=True, exist_ok=True)
    for v in todo:
        segs, _ = model.transcribe(str(v), language="en", word_timestamps=True, vad_filter=False,
                                   condition_on_previous_text=False)
        words = [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in segs for w in (s.words or [])]
        (WORK / "words" / f"{v.stem}.json").write_text(json.dumps(words), encoding="utf-8")


def frames(video: Path, m: dict) -> list[Path]:
    out = []
    for t in sorted({0.3, 1.5, 3.0, *[c[0] + 1.0 for c in m["cliffs"]]}):
        f = WORK / "frames" / f"{video.stem}_{t:05.1f}.jpg"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=360:-2", "-q:v", "4", str(f)], check=True)
        out.append(f)
    return out


def packet(vid: str, reading: dict, m: dict, shots: list[Path], title: str) -> str:
    words = json.loads((WORK / "words" / f"{vid}.json").read_text(encoding="utf-8"))
    c = curve(reading)
    rows = [f"{t:3d}s  {str(c.get(t, '')):>5}  | " + " ".join(w[2] for w in words if t <= w[0] < t + 1)
            for t in range(m["dur"] + 1)]
    return (f"VIDEO {vid}\ntitle: {title}\n"
            f"stayed_to_watch (did not swipe away): {m['stayed']}%  avg view: {m['avd_s']} s of {m['dur']} s\n"
            f"detected cliffs (second, % of remaining audience lost over next 2 s): {m['cliffs']}  "
            f"typical 2-s loss: {m['med2s']}%\nframes (absolute paths): {[str(p) for p in shots]}\n"
            f"video file: {WORK / 'yt' / (vid + '.mp4')}\n\n"
            "second | audience % (>100 = rewatches) | words spoken in that second\n" + "\n".join(rows) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--out", default=None, help="metrics folder (default research/audience/<date>)")
    args = ap.parse_args()
    titles = {}
    ledger = ROOT / "state" / "outcomes.jsonl"
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("video_id") and row.get("title"):
                titles[row["video_id"]] = row["title"]
    readings = {}
    for p in sorted((ROOT / "state" / "studio").glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("video_id") == p.stem and r.get("retention") and (args.only is None or p.stem in args.only):
            readings[p.stem] = r
    videos = {vid: download(vid) for vid in readings}
    for vid in readings:
        if vid not in titles:                 # the ledger lags new uploads; ask YouTube once and cache it
            cache = WORK / "yt" / f"{vid}.title.txt"
            if not cache.exists():
                got = subprocess.run(["yt-dlp", "-q", "--no-warnings", "--print", "title",
                                      f"https://www.youtube.com/shorts/{vid}"], capture_output=True, text=True,
                                     encoding="utf-8")
                cache.write_text(got.stdout.strip(), encoding="utf-8")
            titles[vid] = cache.read_text(encoding="utf-8").strip()
    transcribe(list(videos.values()))
    all_m = []
    (WORK / "packets").mkdir(parents=True, exist_ok=True)
    for vid, r in readings.items():
        m = metrics(vid, r)
        all_m.append(m)
        (WORK / "packets" / f"{vid}.txt").write_text(packet(vid, r, m, frames(videos[vid], m), titles.get(vid, "")),
                                                    encoding="utf-8")
    out = Path(args.out) if args.out else ROOT / "research" / "audience" / args.date
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(sorted(all_m, key=lambda m: -(m["stayed"] or 0)), indent=1),
                                      encoding="utf-8")
    for m in sorted(all_m, key=lambda m: -(m["stayed"] or 0)):
        print(f"{m['stayed']:>5} keep10={m['keep10']:3} cliffs={m['cliffs']}  {m['id']}")
    print(f"{len(all_m)} Shorts -> {WORK / 'packets'}  metrics -> {out / 'metrics.json'}")


if __name__ == "__main__":
    main()
