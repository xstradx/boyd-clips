"""Facebook rival pages -> which Boyd stream moment each reel used, with its views.

Nathan 2026-10-05: track the Facebook pages that clip Boyd (Justice Record, Law Justice,
courtroom uncut, Courtroom Reports) so their hits count as rival proof in the finder
(docs/FB_SAVED_FINDS_2026-10-05.md: none of the nine reels he saved had ever been seen).

yt-dlp cannot list a Facebook page, and Facebook only renders a page's newest ~9 videos
to this browser session, so the reel ids come from a daily look at each page's Videos
tab in Chrome (scheduled task ttt-fb-rival-scout). Running daily builds the history.

    python tools/fb_rivals.py add ID [ID ...]      queue reel ids
    python tools/fb_rivals.py saved ID [ID ...]    queue reels Nathan saved (always finder candidates)
    python tools/fb_rivals.py process              metadata, audio, Whisper, align
    python tools/fb_rivals.py report               print the aligned Boyd hits

State: data/fb_rivals/reels.json (one record per reel id) and the finder input
state/fb_rival_alignment.json ({reel_id: {video_id, start_s, end_s, views, page, title}}).
"""
from __future__ import annotations

import glob
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "fb_rivals"
AUDIO = DATA / "audio"
REELS = DATA / "reels.json"
ALIGN = ROOT / "state" / "fb_rival_alignment.json"

# Facebook page id -> name. Add a page here to track it.
PAGES = {
    "61591916578802": "Justice Record",
    "61574732610985": "Law Justice",
    "61593200670864": "courtroom uncut",
    "61580242810135": "Courtroom Reports",
    # Added 2026-10-07 from Nathan's saved reels (long full-hearing uploads of Boyd cases).
    "61584951802329": "Real Trial Files",
    "61580010296089": "Akizea Geior",
}
GRAM = 5


def _load() -> dict:
    return json.loads(REELS.read_text(encoding="utf-8")) if REELS.exists() else {}


def _save(reels: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    REELS.write_text(json.dumps(reels, ensure_ascii=False, indent=1), encoding="utf-8")


def _norm(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split()


def _grams(words: list[str]) -> set[str]:
    return {" ".join(words[i:i + GRAM]) for i in range(len(words) - GRAM + 1)}


def add(ids: list[str]) -> None:
    reels = _load()
    new = [i for i in ids if i.isdigit() and i not in reels]
    for i in new:
        reels[i] = {"id": i, "added": time.strftime("%Y-%m-%d"), "status": "queued"}
    _save(reels)
    print(f"queued {len(new)} new of {len(ids)}")


def _meta(rid: str) -> dict | None:
    p = subprocess.run(["yt-dlp", "-J", "--no-warnings", f"https://www.facebook.com/reel/{rid}"],
                       capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0 or not p.stdout.strip():
        return None
    d = json.loads(p.stdout)
    title = d.get("title") or ""
    # yt-dlp's title is "64K views · 1.2K reactions | <caption> | <page>"; the leading count is total plays
    m = re.match(r"\s*([\d.,]+)([KM]?) views", title)
    views = d.get("view_count") or 0
    if m:
        views = max(views, int(float(m.group(1).replace(",", "")) * {"": 1, "K": 1e3, "M": 1e6}[m.group(2)]))
    caption = title.split(" | ")[1] if title.count(" | ") >= 2 else title
    return {"page_id": str(d.get("uploader_id") or ""), "page": d.get("uploader") or "",
            "title": caption.strip(), "views": int(views), "posted": d.get("timestamp"),
            "duration": d.get("duration")}


def _audio(rid: str) -> Path | None:
    AUDIO.mkdir(parents=True, exist_ok=True)
    out = AUDIO / f"{rid}.wav"
    if not out.exists():
        subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "ba/b", "-x", "--audio-format", "wav",
                        "-o", str(AUDIO / f"{rid}.%(ext)s"), f"https://www.facebook.com/reel/{rid}"],
                       capture_output=True)
    return out if out.exists() else None


def _align(texts: dict[str, str], durations: dict[str, float] | None = None) -> dict[str, dict]:
    """Best window of one stream per reel, by distinct 5-word phrases shared. The window is 400 s, or longer
    for a long reel: Courtroom Reports / Real Trial Files post 18-28 minute full hearings, and a 400 s window
    could only ever hold a fraction of their phrases, so every one was rejected (2026-10-07)."""
    durations = durations or {}
    want, n = {}, {}
    for rid, t in texts.items():
        g = _grams(_norm(t))
        n[rid] = len(g)
        for x in g:
            want.setdefault(x, set()).add(rid)
    hits: dict[str, dict[str, list]] = {rid: {} for rid in texts}
    for f in glob.glob(str(ROOT / "work" / "*" / "*.transcript.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        toks, times = [], []
        for w in d["words"]:
            for tk in _norm(w["w"]):
                toks.append(tk)
                times.append(w["t"])
        for i in range(len(toks) - GRAM + 1):
            g = " ".join(toks[i:i + GRAM])
            for rid in want.get(g, ()):
                hits[rid].setdefault(d["video_id"], []).append((times[i], g))
    out = {}
    for rid, per in hits.items():
        span = max(400.0, 1.3 * float(durations.get(rid) or 0) + 120)
        cands = []
        for vid, lst in per.items():
            lst.sort()
            best, j = (0, 0.0, 0.0), 0
            for i in range(len(lst)):
                while lst[i][0] - lst[j][0] > span:
                    j += 1
                k = len({g for _, g in lst[j:i + 1]})
                if k > best[0]:
                    best = (k, lst[j][0], lst[i][0])
            cands.append((best[0], vid, best[1], best[2]))
        cands.sort(reverse=True)
        top = cands[0] if cands else (0, "", 0, 0)
        second = cands[1][0] if len(cands) > 1 else 0
        ok = top[0] >= 15 and top[0] >= 0.25 * max(1, n[rid]) and top[0] >= 1.3 * max(1, second)
        # The same hearing is sometimes in two of our streams (a re-upload or a morning/afternoon overlap):
        # "Family Violence Changes Everything" shared 95 of 153 phrases with one stream and 92 with another and
        # was rejected as ambiguous. Accept a strong match when exactly one other stream is that close;
        # plea boilerplate shared by three or more streams stays unmatched.
        close = [c for c in cands[1:] if c[0] >= 0.8 * top[0]]
        dup = (not ok and top[0] >= 15 and top[0] >= 0.5 * max(1, n[rid]) and len(close) == 1)
        # A long reel can stitch one case heard over two days ("Judge Rejects Sweet Plea", 28K: April 14 + 15, 2025
        # shared 1,484 and 1,185 phrases; the next stream only ~400 of plea boilerplate).
        third = cands[2][0] if len(cands) > 2 else 0
        if (not ok and not dup and span > 400 and top[0] >= 0.3 * n[rid] and second >= 0.25 * n[rid]
                and third <= 0.5 * second):
            dup, close = True, [cands[1]]
        out[rid] = {"matched": ok or dup, "video_id": top[1], "start_s": round(top[2], 1), "end_s": round(top[3], 1),
                    "shared": top[0], "reel_phrases": n[rid], "runner_up": second,
                    "also_in": [close[0][1], round(close[0][2], 1)] if dup else None}
    return out


def process() -> None:
    reels = _load()
    todo = [r for r in reels.values() if r["status"] in ("queued", "transcribed")]
    for r in todo:
        if r["status"] == "queued":
            m = _meta(r["id"])
            if m is None:
                r["status"] = "meta_failed"
                continue
            r.update(m)
            r["page"] = PAGES.get(r["page_id"], r["page"])   # yt-dlp sometimes returns "25K views ..." as uploader
            if r["page_id"] not in PAGES and not r.get("saved_by_nathan"):
                r["status"] = "not_tracked_page"     # e.g. our own reels that show in notifications
                continue
            if _audio(r["id"]) is None:
                r["status"] = "audio_failed"
                continue
            r["status"] = "audio"
    _save(reels)
    need = [r for r in reels.values() if r["status"] == "audio"]
    if need:
        from faster_whisper import WhisperModel
        model = WhisperModel("large-v3", device="cuda", compute_type="float16")
        for r in need:
            segs, _ = model.transcribe(str(AUDIO / f"{r['id']}.wav"), language="en", vad_filter=True)
            r["text"] = " ".join(s.text.strip() for s in segs)
            r["status"] = "transcribed"
            _save(reels)
    # Re-align every transcribed reel, not only new ones: a reel whose stream had no transcript yet stays
    # "no_boyd_match" forever otherwise (the 10K-view aunt reel did after its stream was transcribed on 2026-10-05).
    pend = {r["id"]: r["text"] for r in reels.values()
            if r.get("text") and r["status"] in ("transcribed", "aligned", "no_boyd_match")}
    if pend:
        for rid, a in _align(pend, {r["id"]: r.get("duration") or 0 for r in reels.values()}).items():
            reels[rid]["align"] = a
            reels[rid]["status"] = "aligned" if a["matched"] else "no_boyd_match"
        _save(reels)
    write_alignment(reels)


def write_alignment(reels: dict | None = None) -> None:
    reels = reels if reels is not None else _load()
    # Each page's median views, so the finder can tell a reel that beat its page from one that rode the page's
    # usual reach (Justice Record posts nearly every recent hearing at ~8K; 2026-10-07 miss analysis).
    per_page: dict[str, list[int]] = {}
    for r in reels.values():
        if r.get("views") and r.get("page_id") in PAGES:
            per_page.setdefault(r["page_id"], []).append(int(r["views"]))
    median = {k: sorted(v)[len(v) // 2] for k, v in per_page.items()}
    out = {r["id"]: {"video_id": r["align"]["video_id"], "start_s": r["align"]["start_s"],
                     "end_s": r["align"]["end_s"], "views": r.get("views", 0), "page": r.get("page", ""),
                     "page_median_views": median.get(r.get("page_id"), 0),
                     "saved_by_nathan": bool(r.get("saved_by_nathan")),
                     "title": r.get("title", "")}
           for r in reels.values() if r.get("status") == "aligned"}
    ALIGN.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    counts: dict[str, int] = {}
    for r in reels.values():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps(counts), f"-> {ALIGN.relative_to(ROOT)} ({len(out)} Boyd hits)")


def report() -> None:
    for r in sorted(_load().values(), key=lambda r: -r.get("views", 0)):
        if r.get("status") == "aligned":
            a = r["align"]
            print(f"{r.get('views', 0):>8,}  {r.get('page', ''):<18} {a['video_id']} {a['start_s']:>7.0f}s  {r.get('title', '')[:70]}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "process"
    if cmd == "add":
        add(sys.argv[2:])
    elif cmd == "saved":          # reels Nathan saved on Facebook: always candidates (2026-10-07)
        add(sys.argv[2:])
        reels = _load()
        for i in sys.argv[2:]:
            if i in reels:
                reels[i]["saved_by_nathan"] = True
        _save(reels)
    elif cmd == "report":
        report()
    else:
        process()
