"""What the posted videos did, joined to how each one was made.

`boyd outcomes` reads the public counters of every video on Texas Trial Tracker
(views, likes, the comment total YouTube shows, upload date, length), one at a
time with a pause (parallel reads tripped YouTube's bot wall on 2026-09-28),
and appends one row per video to state/outcomes.jsonl. Each row that can be
traced to its review folder carries the production features of that folder:
case key, banger score/flavour, Short cuts, opening/ending beat, edit strategy,
which A/B/C title is live, thumbnail and cover text, click-check scores.

Retention curves and Test & Compare winners exist only in YouTube Studio. A
Studio read (the youtube-channel skill, in Nathan's browser) writes
state/studio/<video_id>.json in the format documented in docs/STUDIO-READ.md;
this module merges those files when present and turns every recorded
Test & Compare winner into research/packaging_results.json.

Links from video to folder, strongest first:
  1. config/posted_videos.json (hand-verified; wins over everything)
  2. the video id written in the folder's own files (UPLOAD-RESULT.json,
     package.json, DELIVERY.md, manifest publication, ...)
  3. the live title equal to a title the folder packaged
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable

CHANNEL_ID = "UCT5Fde6OzBSFRmxw5mPn2CA"          # Texas Trial Tracker
CHANNEL = f"https://www.youtube.com/channel/{CHANNEL_ID}"
MIN_FOR_FEATURES = 8      # linked videos of one kind before feature comparisons are printed
TEXT_SUFFIXES = {".json", ".md", ".txt"}
RECEIPT_FILES = ("UPLOAD-RESULT.json", "package.json", "DELIVERY.json", "DELIVERY.md",
                 "UPLOAD.txt", "receipt.json", "manifest.json")
STUDIO_KEYS = ("average_view_duration_s", "average_view_percentage", "stayed_to_watch_pct",
               "impressions_ctr_pct", "impressions", "retention")

Runner = Callable[[list[str]], str]


# --------------------------------------------------------------- fetching

def _ytdlp_runner(ytdlp: str) -> Runner:
    # PYTHONUTF8: piped yt-dlp on Windows prints titles in cp1252, which turned
    # every curly quote in the 2026-09-28 ledger into U+FFFD.
    env = {**os.environ, "PYTHONUTF8": "1"}

    def run(args: list[str]) -> str:
        return subprocess.run([ytdlp, *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=600, env=env).stdout
    return run


def listing(runner: Runner, limit: int = 200) -> list[dict]:
    rows = []
    for tab, kind in (("shorts", "short"), ("videos", "longform")):
        out = runner(["--flat-playlist", "--no-warnings", "--playlist-end", str(limit),
                      "--print", "%(id)s\t%(title)s", f"{CHANNEL}/{tab}"])
        for line in out.splitlines():
            if "\t" in line:
                vid, title = line.split("\t", 1)
                rows.append({"video_id": vid.strip(), "title": title.strip(), "kind": kind})
    return rows


def _page(vid: str) -> str | None:
    req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}",
                                 headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US"})
    try:
        return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    except OSError:
        return None


def counters(vid: str, runner: Runner, page: Callable[[str], str | None] = _page) -> dict:
    out = runner(["--skip-download", "--no-warnings", "--js-runtimes", "node", "--print",
                  "%(view_count)s|%(comment_count)s|%(like_count)s|%(upload_date)s|%(duration)s",
                  f"https://www.youtube.com/watch?v={vid}"]).strip()
    parts = (out.splitlines() or [""])[-1].split("|")
    if len(parts) != 5:
        return {"error": out[-200:] or "no output"}

    def num(x: str) -> int | None:
        return int(x) if x.isdigit() else None
    return {"views": num(parts[0]), "comments": comment_total(vid, runner, page), "likes": num(parts[2]),
            "upload_date": parts[3], "duration_s": num(parts[4])}


COUNT_CAP = 1000


def comment_total(vid: str, runner: Runner, page: Callable[[str], str | None] = _page) -> int | None:
    """The comment count YouTube shows under the video. yt-dlp's comment_count
    is only how many comments it downloaded (checked 2026-09-28: 1 or 5, never
    the 214 the page shows), so read the page's own counter; Shorts load it
    later, so for them count by downloading up to COUNT_CAP (at the cap means
    "at least")."""
    text = page(vid)
    m = re.search(r'"contextualInfo":\{"runs":\[\{"text":"([0-9.,]+)([KM]?)"', text or "")
    if m:
        n = float(m.group(1).replace(",", ""))
        return int(n * {"": 1, "K": 1_000, "M": 1_000_000}[m.group(2)])
    out = runner(["--skip-download", "--no-warnings", "--js-runtimes", "node", "--get-comments",
                  "--extractor-args", f"youtube:max_comments={COUNT_CAP},all,all,{COUNT_CAP}",
                  "--print", "%(comment_count)s", f"https://www.youtube.com/watch?v={vid}"]).strip()
    last = (out.splitlines() or [""])[-1]
    return int(last) if last.isdigit() else None


# ---------------------------------------------------------------- linking

def _norm(t: str) -> str:
    """Compare titles without punctuation, case or hashtags (#Shorts is added at upload)."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"#\w+", "", (t or "").lower())).strip()


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _folder_text(folder: Path) -> dict[str, str]:
    texts = {}
    for p in folder.iterdir():
        if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and p.stat().st_size < 3_000_000:
            try:
                texts[p.name] = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                pass
    return texts


def _strings(obj: Any, keys: set[str]) -> Iterable[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys and isinstance(v, str):
                yield v
            yield from _strings(v, keys)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v, keys)


TITLE_KEYS = {"title", "longform_title", "short_title", "title_candidate"}


def link_folders(review: Path, videos: list[dict], registry: dict[str, dict]) -> dict[str, dict]:
    """video id -> {"folder", "how"}. A folder's own receipt beats a passing
    mention: an id in UPLOAD-RESULT.json outranks the same id in a note."""
    ids = {v["video_id"] for v in videos}
    by_title = {_norm(v["title"]): v["video_id"] for v in videos}
    found: dict[str, tuple[int, str, str]] = {}      # vid -> (rank, folder, how)
    if review.is_dir():
        for folder in sorted(p for p in review.iterdir() if p.is_dir()):
            texts = _folder_text(folder)
            for name, text in texts.items():
                rank = RECEIPT_FILES.index(name) if name in RECEIPT_FILES else len(RECEIPT_FILES)
                for vid in set(re.findall(r"[A-Za-z0-9_-]{11}", text)) & ids:
                    if vid not in found or rank < found[vid][0]:
                        found[vid] = (rank, folder.name, f"id in {name}")
            for name, text in texts.items():
                if not name.endswith(".json"):
                    continue
                data = _read_json(folder / name)
                for title in _strings(data, TITLE_KEYS):
                    vid = by_title.get(_norm(title))
                    if vid and vid not in found:
                        found[vid] = (99, folder.name, f"title in {name}")
    links = {vid: {"folder": f, "how": how} for vid, (_, f, how) in found.items()}
    for vid, entry in registry.items():
        if entry.get("folder"):
            links[vid] = {"folder": entry["folder"], "how": "config/posted_videos.json"}
    return links


def load_registry(root: Path) -> dict[str, dict]:
    data = _read_json(root / "config" / "posted_videos.json") or {}
    return {k: v for k, v in (data.get("videos") or {}).items() if isinstance(v, dict)}


# --------------------------------------------------------------- features

def _first(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        if obj.get(key) not in (None, "", [], {}):
            return obj[key]
        for v in obj.values():
            hit = _first(v, key)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = _first(v, key)
            if hit is not None:
                return hit
    return None


def _case_window(docs: dict[str, Any], folder: Path) -> tuple[str | None, float | None, float | None]:
    key = None
    for name in ("manifest.json", "package.json", "short_plan.json", "short-plan.json"):
        key = key or _first(docs.get(name), "case_key") or _first(docs.get(name), "source_case_key")
    m = re.search(r"_([A-Za-z0-9_-]{11})_(\d+)", folder.name)
    if not key and m:
        key = f"{m.group(1)}:{m.group(2)}"
    case = (docs.get("manifest.json") or {}).get("case") if isinstance(docs.get("manifest.json"), dict) else None
    start = end = None
    if isinstance(case, dict):
        start, end = case.get("start_s"), case.get("end_s")
    if key and start is None:
        try:
            start = float(key.rpartition(":")[2])
        except ValueError:
            pass
    return key, start, end


def banger_for(root: Path, case_key: str | None, start: float | None, end: float | None,
               manifest: Any = None) -> dict | None:
    """The banger the finder gave this hearing: the manifest's, else the case
    row's in state/pipeline.db, else the best banger inside the window in the
    docket's cached work/<video>/bangers.json."""
    b = _first(manifest, "banger")
    if isinstance(b, dict) and b.get("score") is not None:
        return {"score": b.get("score"), "flavour": b.get("flavour")}
    if not case_key:
        return None
    vid = case_key.rpartition(":")[0]
    db = root / "state" / "pipeline.db"
    if db.is_file():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            rows = con.execute("SELECT case_key, start_s, end_s, payload FROM cases WHERE video_id = ?",
                               (vid,)).fetchall()
            con.close()
        except sqlite3.Error:
            rows = []
        exact = [r for r in rows if r[0] == case_key]
        for r in exact + [r for r in rows if start is not None and r[1] - 60 <= start < r[2]]:
            b = (json.loads(r[3]) or {}).get("banger")
            if isinstance(b, dict) and b.get("score") is not None:
                return {"score": b.get("score"), "flavour": b.get("flavour")}
            if end is None and r in exact:
                end = r[2]
    cache = _read_json(root / "work" / vid / "bangers.json") or {}
    if start is not None:
        hi = end if end is not None else start + 1800
        inside = [b for b in cache.get("bangers") or []
                  if start - 30 <= float(b.get("start_s", -1)) <= hi]
        if inside:
            best = max(inside, key=lambda b: b.get("score") or 0)
            return {"score": best.get("score"), "flavour": best.get("flavour")}
    return None


def _edit_plan(docs: dict[str, Any]) -> dict:
    for name in ("short_plan.json", "short-plan.json"):
        if isinstance(docs.get(name), dict):
            return docs[name]
    plan = _first(docs.get("manifest.json"), "edit_plan")
    return plan if isinstance(plan, dict) else {}


def _beat(beat: Any) -> str | None:
    if not isinstance(beat, dict):
        return None
    parts = [str(beat[k]) for k in ("role", "speaker") if beat.get(k)]
    return "/".join(parts) or None


def features(root: Path, folder: Path, live_title: str | None = None) -> dict:
    """Production features of one review folder. Anything the folder never
    recorded is None - an unknown, not a zero."""
    docs = {name: _read_json(folder / name) for name in
            ("manifest.json", "package.json", "packaging.json", "short_plan.json", "short-plan.json",
             "short_cover.json")}
    manifest = docs.get("manifest.json")
    case_key, start, end = _case_window(docs, folder)
    banger = banger_for(root, case_key, start, end, manifest) or {}
    plan = _edit_plan(docs)
    beats = plan.get("beats") if isinstance(plan.get("beats"), list) else []
    segments = plan.get("segments") or _first(manifest, "segments")
    everything = {k: v for k, v in docs.items() if v is not None}
    pairs = _first(everything, "packaging_pairs") or []
    pairs = [p for p in pairs if isinstance(p, dict)]
    label = None
    if live_title:
        label = next((p.get("label") for p in pairs if _norm(p.get("title", "")) == _norm(live_title)), None)
    selection = _first(everything, "selection")
    if not label and isinstance(selection, dict):
        label = selection.get("label")
    chosen = next((p for p in pairs if p.get("label") == label), None) if label else None
    strategy = next((s for s in _strings(everything, {"note", "edit_note", "editor_note"})
                     if s.startswith("Edit:")), None)
    clicks = _first(everything, "click_check")
    return {
        "review_folder": folder.name,
        "case_key": case_key,
        "banger_score": banger.get("score"),
        "banger_flavour": banger.get("flavour"),
        "total_score": _first(manifest, "total_score"),
        "short_cuts": len(segments) if isinstance(segments, list) else None,
        "opening_beat": _beat(beats[0]) if beats else None,
        "ending_beat": _beat(beats[-1]) if beats else None,
        "edit_strategy": strategy,
        "title_label": label,
        "thumbnail_text": (chosen or {}).get("thumbnail_text") or _first(everything, "thumbnail_quote"),
        "cover_text": _first(everything, "cover_text") or _first(everything, "short_cover_text"),
        "click_scores": {k: (v.get("score") if isinstance(v, dict) else v)
                         for k, v in ((clicks or {}).get("scores") or {}).items()} or None,
    }


def _case_features(root: Path, slug: str, case_key: str | None) -> dict:
    """Early builds (before review folders) live in config/cases.json."""
    case = (_read_json(root / "config" / "cases.json") or {}).get(slug) or {}
    start = float(case_key.rpartition(":")[2]) if case_key else None
    banger = banger_for(root, case_key, start, case.get("case_to")) or {}
    thumb = " ".join(x for x in (case.get("white"), case.get("yellow")) if x) or None
    return {"review_folder": f"cases.json:{slug}", "case_key": case_key,
            "banger_score": banger.get("score"), "banger_flavour": banger.get("flavour"),
            "thumbnail_text": thumb}


# ----------------------------------------------------------------- studio

def load_studio(root: Path, vid: str) -> dict | None:
    """state/studio/<video_id>.json, written by a Studio read. Malformed or
    mislabelled files are ignored rather than trusted."""
    data = _read_json(root / "state" / "studio" / f"{vid}.json")
    if not isinstance(data, dict) or data.get("video_id") != vid:
        return None
    return data


def _studio_fields(studio: dict | None) -> dict:
    if not studio:
        return {}
    out = {f"studio_{k}": studio[k] for k in STUDIO_KEYS if k in studio and k != "retention"}
    curve = studio.get("retention") or []
    if curve:
        out["studio_retention_points"] = len(curve)
        at30 = [p for p in curve if isinstance(p, dict) and p.get("t_s") is not None and p["t_s"] <= 30]
        if at30:
            out["studio_retention_at_30s_pct"] = at30[-1].get("pct")
    test = studio.get("test_compare") or {}
    if test.get("winner"):
        out["test_winner"] = test["winner"]
    out["studio_captured_at"] = studio.get("captured_at")
    return out


def packaging_results(studio_files: list[dict], links: dict[str, dict]) -> dict:
    """Every finished Test & Compare as approved (winner) and rejected (losers)
    examples, rebuilt from the Studio files each run."""
    approved, rejected = [], []
    for s in studio_files:
        test = s.get("test_compare") or {}
        winner = test.get("winner")
        if not winner or test.get("status") not in ("winner", "finished", None):
            continue
        for v in test.get("variants") or []:
            item = {"video_id": s["video_id"], "review_folder": (links.get(s["video_id"]) or {}).get("folder"),
                    "label": v.get("label"), "title": v.get("title"),
                    "thumbnail_text": v.get("thumbnail_text"),
                    "watch_time_share_pct": v.get("watch_time_share_pct"),
                    "test_kind": test.get("kind"), "ended_at": test.get("ended_at"),
                    "source": "YouTube Test & Compare (Studio read)"}
            (approved if v.get("label") == winner else rejected).append(item)
    return {"note": "Generated by `boyd outcomes` from state/studio/*.json. Winners are "
                    "approved examples, losers rejected; do not hand-edit.",
            "approved": approved, "rejected": rejected}


# ----------------------------------------------------------------- report

def _age(upload_date: str | None, today: dt.date) -> int | None:
    try:
        return max(1, (today - dt.datetime.strptime(upload_date or "", "%Y%m%d").date()).days)
    except ValueError:
        return None


def build_rows(root: Path, videos: list[dict], stats: dict[str, dict], today: dt.date,
               stamp: str) -> tuple[list[dict], dict[str, dict]]:
    registry = load_registry(root)
    links = link_folders(root / "out" / "review", videos, registry)
    rows = []
    for v in videos:
        s = stats.get(v["video_id"]) or {}
        row = {**v, **s, "fetched_at": stamp}
        reg = registry.get(v["video_id"]) or {}
        link = links.get(v["video_id"])
        if link:
            folder = root / "out" / "review" / link["folder"]
            row["link"] = link["how"]
            if folder.is_dir():
                row.update(features(root, folder, v.get("title")))
            else:
                row["review_folder"] = link["folder"]
        for k in ("case_key", "pair"):
            if reg.get(k):
                row[k] = reg[k]
        if reg.get("case") and not link:
            row.update(_case_features(root, reg["case"], reg.get("case_key")))
        age = _age(s.get("upload_date"), today)
        if age and s.get("views") is not None:
            row["days_up"] = age
            row["views_per_day"] = round(s["views"] / age, 1)
            if s.get("comments") is not None and s["views"]:
                row["comments_per_1k"] = round(1000 * s["comments"] / s["views"], 2)
        row.update(_studio_fields(load_studio(root, v["video_id"])))
        rows.append(row)
    # Pair each Short with the long-form from the same folder.
    by_folder: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("review_folder"):
            by_folder.setdefault(r["review_folder"], []).append(r)
    for group in by_folder.values():
        for r in group:
            other = [o for o in group if o["kind"] != r["kind"]]
            if other and not r.get("pair"):
                r["pair"] = other[0]["video_id"]
    return rows, links


def _cell(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, dict):
        return ",".join(f"{k}{v}" for k, v in x.items())
    return str(x).replace("|", "/").replace("\n", " ")


def feature_findings(rows: list[dict], kind: str, min_n: int = MIN_FOR_FEATURES) -> list[str]:
    """Which recorded features go with more views/day. Medians, not means: one
    viral Short would otherwise decide every comparison."""
    linked = [r for r in rows if r["kind"] == kind and r.get("review_folder") and r.get("views_per_day") is not None]
    if len(linked) < min_n:
        return [f"- {kind}: {len(linked)} linked video(s) with views; comparisons start at {min_n}."]
    out = []
    # Cuts and opening/ending describe the Short's edit, so they are compared on Shorts only.
    numeric = ("banger_score", "short_cuts", "duration_s", "total_score") if kind == "short" else \
        ("banger_score", "duration_s", "total_score")
    for feat in numeric:
        have = [r for r in linked if isinstance(r.get(feat), (int, float))]
        if len(have) < min_n:
            continue
        cut = statistics.median(r[feat] for r in have)
        hi = [r["views_per_day"] for r in have if r[feat] > cut]
        lo = [r["views_per_day"] for r in have if r[feat] <= cut]
        if hi and lo:
            out.append(f"- {kind} `{feat}` above {cut:g}: median {statistics.median(hi):g} views/day (n={len(hi)}); "
                       f"at or below: {statistics.median(lo):g} (n={len(lo)})")
    for feat in ("banger_flavour", "opening_beat", "ending_beat", "title_label") if kind == "short" else \
            ("banger_flavour", "title_label"):
        groups: dict[str, list[float]] = {}
        for r in linked:
            if r.get(feat):
                groups.setdefault(str(r[feat]), []).append(r["views_per_day"])
        groups = {k: v for k, v in groups.items() if len(v) >= 3}
        if len(groups) >= 2:
            parts = sorted(groups.items(), key=lambda kv: -statistics.median(kv[1]))
            out.append(f"- {kind} `{feat}`: " + "; ".join(
                f"{k} {statistics.median(v):g}/day (n={len(v)})" for k, v in parts))
    return out or [f"- {kind}: {len(linked)} linked, but no feature is recorded on enough of them to compare."]


def report(rows: list[dict], stamp: str, since: str | None, results: dict) -> str:
    shown = [r for r in rows if not since or (r.get("upload_date") or "") >= since.replace("-", "")]
    shown.sort(key=lambda r: (r.get("upload_date") or "", r["kind"]), reverse=True)
    linked = [r for r in shown if r.get("review_folder")]
    errs = [r for r in shown if r.get("error")]
    lines = [f"# What we posted and how it did - {stamp}", "",
             f"{len(shown)} videos{' since ' + since if since else ''}; {len(linked)} traced to a review "
             f"folder; {len(errs)} read errors. views/day = views / days since upload (older videos "
             "have had longer to decay, so compare like ages).", "",
             "| posted | kind | views | /day | likes | comments | per 1k | case | banger | cuts | open > end "
             "| live | thumb / cover text | clicks | studio | title |",
             "|---|---|---:|---:|---:|---:|---:|---|---|---:|---|---|---|---|---|---|"]
    for r in shown:
        banger = f"{r['banger_score']} {r.get('banger_flavour') or ''}".strip() if r.get("banger_score") is not None else ""
        oe = f"{r.get('opening_beat') or '?'} > {r.get('ending_beat') or '?'}" if r.get("opening_beat") else ""
        text = " / ".join(x for x in (r.get("thumbnail_text"), r.get("cover_text")) if x)
        studio = ""
        if r.get("studio_captured_at"):
            studio = "; ".join(x for x in (
                f"AVP {r['studio_average_view_percentage']}%" if r.get("studio_average_view_percentage") is not None else "",
                f"30s {r['studio_retention_at_30s_pct']}%" if r.get("studio_retention_at_30s_pct") is not None else "",
                f"stayed {r['studio_stayed_to_watch_pct']}%" if r.get("studio_stayed_to_watch_pct") is not None else "",
                f"test won by {r['test_winner']}" if r.get("test_winner") else "") if x)
        up = r.get("upload_date") or ""
        lines.append("| " + " | ".join(_cell(x) for x in (
            f"{up[:4]}-{up[4:6]}-{up[6:]}" if len(up) == 8 else "", r["kind"], r.get("views"),
            r.get("views_per_day"), r.get("likes"), r.get("comments"), r.get("comments_per_1k"),
            r.get("case_key"), banger, r.get("short_cuts"), oe, r.get("title_label"), text,
            r.get("click_scores"), studio, r.get("title") or r.get("error"))) + " |")
    lines += ["", "## Which features go with more views", "",
              "Medians of views/day. Under ~20 videos a split is a lead to test, not a finding.", ""]
    lines += feature_findings(shown, "short") + feature_findings(shown, "longform")
    lines += ["", "## Test & Compare results", ""]
    if results["approved"]:
        for a in results["approved"]:
            losers = [x for x in results["rejected"] if x["video_id"] == a["video_id"]]
            lines.append(f"- `{a['video_id']}` won by {a['label']} \"{a.get('title') or ''}\" "
                         f"({a.get('watch_time_share_pct')}% watch time) over "
                         + ", ".join(f"{x['label']} \"{x.get('title') or ''}\"" for x in losers))
    else:
        lines.append("- none recorded. A Studio read writes state/studio/<video_id>.json "
                     "(docs/STUDIO-READ.md); nothing here until one exists.")
    missing = [r["video_id"] for r in shown if r.get("review_folder") and not r.get("studio_captured_at")]
    lines += ["", f"Studio reads missing for {len(missing)} traced video(s): "
              + ", ".join(f"`{v}`" for v in missing[:40])]
    unlinked = [r for r in shown if not r.get("review_folder")]
    if unlinked:
        lines += ["", f"Not traced to a folder ({len(unlinked)}): add them to config/posted_videos.json "
                  "when the folder is known: " + ", ".join(f"`{r['video_id']}`" for r in unlinked[:60])]
    return "\n".join(lines) + "\n"


def latest_snapshot(ledger: Path) -> tuple[list[dict], dict[str, dict]]:
    """The most recent reading of each video already in the ledger."""
    last: dict[str, dict] = {}
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("video_id") and not row.get("error"):
                last[row["video_id"]] = row
    videos = [{"video_id": r["video_id"], "title": r.get("title", ""), "kind": r.get("kind", "")}
              for r in last.values()]
    stats = {vid: {k: r.get(k) for k in ("views", "comments", "likes", "upload_date", "duration_s")}
             for vid, r in last.items()}
    return videos, stats


def run(root: Path, *, fetch: bool = True, since: str | None = None, runner: Runner | None = None,
        page: Callable[[str], str | None] = _page, pause: float = 2.0, limit: int = 200,
        today: dt.date | None = None, log: Callable[[str], None] = print) -> dict:
    today = today or dt.date.today()
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    ledger = root / "state" / "outcomes.jsonl"
    if fetch:
        if runner is None:
            raise ValueError("fetch needs a yt-dlp runner")
        videos = listing(runner, limit)
        stats: dict[str, dict] = {}
        old: set[str] = set()                       # tabs already read past --since
        for i, v in enumerate(videos):
            if v["kind"] in old:
                continue
            s = stats[v["video_id"]] = counters(v["video_id"], runner, page)
            log(f"  [{i + 1}/{len(videos)}] {v['video_id']} {s.get('views')} views")
            if since and (s.get("upload_date") or "9") < since.replace("-", ""):
                old.add(v["kind"])                  # each tab lists newest first
            if pause:
                time.sleep(pause)
        videos = [v for v in videos if v["video_id"] in stats]
    else:
        videos, stats = latest_snapshot(ledger)
        stamp = max((r.get("fetched_at") or "" for r in _ledger_rows(ledger)), default=stamp)
    rows, links = build_rows(root, videos, stats, today, stamp)
    if fetch:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with ledger.open("a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    studio = [s for s in (load_studio(root, r["video_id"]) for r in rows) if s]
    results = packaging_results(studio, links)
    res_path = root / "research" / "packaging_results.json"
    res_path.parent.mkdir(parents=True, exist_ok=True)
    res_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    out = root / "out" / "outcomes" / "REPORT.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report(rows, stamp, since, results), encoding="utf-8")
    return {"rows": rows, "report": out, "ledger": ledger, "packaging_results": res_path,
            "errors": sum(1 for r in rows if r.get("error"))}


def _ledger_rows(ledger: Path) -> Iterable[dict]:
    if ledger.is_file():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                yield json.loads(line)
            except ValueError:
                continue
