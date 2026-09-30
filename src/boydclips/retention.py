"""Retention for render output: `boyd cleanup --review [--dry-run | --apply]`.

`boyd cleanup` (Pipeline.cleanup) only ages media under work/. out/review kept
every render attempt forever: a re-render moved the previous folder aside as
`<case>_b12`, `_prev`, `_v18_19s` ... and each copy carries its own 200-700 MB
of video. On 2026-09-29 drive C: reached 165 MB free during a render.

What this module removes, and only when nothing marks the folder as kept:

  attempt       A superseded attempt folder (`<date>_<vid>_<start>[_short_only]`
                plus any tag other than `_package` / `_lf_thumbs`), and the
                pipeline's own `superseded_*` / `_failed_attempts` sub-folders,
                older than `attempt_days` (default 7).
  stale         A case's main folder (no tag) older than `attempt_days` that is
                not posted, not delivered and not named in STATE.md.
                For both: the video/audio files go; thumbnails, covers,
                manifests, plans and notes stay (they are small, and the
                thumbnails cost image credits).
  intermediate  short_raw.mp4, short_1x.mp4 and vertical_source.mp4 in any
                review folder older than `intermediate_days` (default 14). They
                are rebuilt from the source by a re-render. short.mp4,
                longform.mp4, thumbnails and manifests are never touched.
  work          work/<vid>/asr caches older than `asr_days` (30); section
                downloads of a case that has a rendered short/long-form, the
                full docket download once every case cut from it is rendered,
                and partial downloads - all older than `section_days` (1), or
                `retention.posted_days` for a docket with a posted video.

A folder is kept whole (only its intermediates can age out) when it is:
  - posted or scheduled: config/posted_videos.json `folder`, the outcomes
    ledger's folder links, or the main folder of a case key that posted_videos
    or a PUBLISHED / SCHEDULED / POSTED line in STATE.md names;
  - the main folder of any case key STATE.md mentions (work in flight);
  - delivered: it holds a byte-identical copy of a video in one of the
    delivery folders (the Desktop `BOYD ...` folders by default;
    `retention.delivery_dirs` overrides). 2026-09-29: the Desktop "1 Nurse
    high" Short is out/review/..._6925_short_only_v18_19s - an attempt-looking
    name that is the ready file;
  - named anywhere in STATE.md, or by config/*.json, tools/*.py or the
    package source (tools/bench.py specimens, cases.json Short paths);
  - touched in the last MIN_AGE_H hours (a render may be writing it).

Nothing is deleted without `--apply`; the dry run prints the same plan.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

DAY = 86400.0
MIN_AGE_H = 6.0

MEDIA_SUFFIXES = frozenset({
    ".mp4", ".m4a", ".webm", ".mkv", ".mov", ".ts", ".flv", ".avi",
    ".wav", ".mp3", ".aac", ".opus", ".ogg", ".flac",
    ".part", ".ytdl", ".frag",
})
INTERMEDIATE_NAMES = frozenset({"short_raw.mp4", "short_1x.mp4", "vertical_source.mp4"})
FINAL_NAMES = frozenset({"short.mp4", "longform.mp4"})
PACKAGING_TAGS = frozenset({"_package", "_lf_thumbs"})
NESTED_ATTEMPT = re.compile(r"^(superseded_|_failed_attempts$)")

# <date>_<11-char video id>_<start seconds><tag>; the tag may begin with _short_only
FOLDER_RE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2}|undated)_(?P<vid>[A-Za-z0-9_-]{11})_(?P<start>\d+)(?P<rest>.*)$")
CASE_KEY_RE = re.compile(r"\b([A-Za-z0-9_-]{11}):(\d+(?:\.\d+)?)\b")
POSTED_LINE = re.compile(r"\b(PUBLISHED|SCHEDULED|POSTED|SHIPPED)\b|\bshipped\b")   # "(not posted)" is not one
POSTED_START_TOLERANCE_S = 120     # posted_videos keys carry the hearing start, folders the case start
VIDEO_ID_DIR = re.compile(r"^[A-Za-z0-9_-]{11}$")
SECTION_RE = re.compile(r"^(?P<vid>[A-Za-z0-9_-]{11})_(?P<start>\d+)_[\d.]+-[\d.]+")

DEFAULTS = {"attempt_days": 7.0, "intermediate_days": 14.0, "asr_days": 30.0,
            "section_days": 1.0, "posted_days": 90.0}


@dataclass
class Item:
    path: Path
    size: int
    category: str       # attempt | stale | intermediate | work
    reason: str


@dataclass
class Plan:
    items: list[Item] = field(default_factory=list)
    kept: dict[str, str] = field(default_factory=dict)       # review folder -> why it is kept
    settings: dict[str, float] = field(default_factory=dict)

    def total(self, category: str | None = None) -> int:
        return sum(i.size for i in self.items if category in (None, i.category))


@dataclass
class _Folder:
    path: Path
    files: list[tuple[Path, int, float]]        # (path, size, mtime)
    newest: float
    vid: str | None = None
    start: int | None = None
    tag: str | None = None                      # None = not a case folder

    @property
    def is_case(self) -> bool:
        return self.tag is not None

    @property
    def rendered(self) -> bool:
        return any(p.name in FINAL_NAMES and p.parent == self.path for p, _, _ in self.files)


# --------------------------------------------------------------------- inputs

def parse_folder(name: str) -> tuple[str, int, str] | None:
    """(video id, start, tag) for a case folder; tag '' is the case's main folder."""
    m = FOLDER_RE.match(name)
    if not m:
        return None
    rest = m.group("rest")
    if rest.startswith("_short_only"):
        rest = rest[len("_short_only"):]
    return m.group("vid"), int(m.group("start")), rest


def _scan(folder: Path) -> list[tuple[Path, int, float]]:
    out = []
    for dirpath, _dirs, names in os.walk(folder):
        for n in names:
            p = Path(dirpath) / n
            try:
                st = p.stat()
            except OSError:
                continue
            out.append((p, st.st_size, st.st_mtime))
    return out


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _state_text(root: Path) -> str:
    try:
        return (root / "STATE.md").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _case_start(key_start: str) -> int:
    return int(round(float(key_start)))


def posted_references(root: Path, state_text: str) -> tuple[dict[str, str], set[tuple[str, int]]]:
    """(folder -> video id, {(vid, start)} of posted/scheduled case keys)."""
    folders: dict[str, str] = {}
    keys: set[tuple[str, int]] = set()
    reg = _read_json(root / "config" / "posted_videos.json") or {}
    for vid, row in (reg.get("videos") or {}).items():
        if not isinstance(row, dict):
            continue
        if row.get("folder"):
            folders[str(row["folder"])] = vid
        m = CASE_KEY_RE.search(str(row.get("case_key") or ""))
        if m:
            keys.add((m.group(1), _case_start(m.group(2))))
    for line in state_text.splitlines():
        if POSTED_LINE.search(line):
            for m in CASE_KEY_RE.finditer(line):
                keys.add((m.group(1), _case_start(m.group(2))))
    try:        # the outcomes ledger's receipts (UPLOAD-RESULT.json etc.); optional
        from . import post_queue
        for folder, vid in post_queue._posted_folders(root).items():
            folders.setdefault(folder, vid)
    except Exception:       # noqa: BLE001 - a missing snapshot must not stop a dry run
        pass
    # A posted package folder names the case it was cut from (Moore-final-package
    # -> Y3UGSc7Cx3Q:7723); that case's main folder is the posted video's source.
    for folder in folders:
        for doc in ("manifest.json", "package.json"):
            try:
                text = (root / "out" / "review" / folder / doc).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            m = re.search(r'"case_key"\s*:\s*"([A-Za-z0-9_-]{11}):(\d+(?:\.\d+)?)"', text)
            if m:
                keys.add((m.group(1), _case_start(m.group(2))))
                break
    return folders, keys


def _named(name: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])")


REFERENCE_GLOBS = ("config/*.json", "tools/*.py", "src/boydclips/*.py")


def code_references(root: Path, names: Iterable[str]) -> dict[str, str]:
    """review folder -> the config/tool file that names it. cases.json points a
    case's Short at out/review/..._v2short; tools/bench.py reads six folders as
    specimens; tools/story_ledger.py cites 8929 as evidence."""
    texts = []
    for pattern in REFERENCE_GLOBS:
        for p in sorted(root.glob(pattern)):
            if p.name == "retention.py":
                continue
            try:
                texts.append((p, p.read_text(encoding="utf-8", errors="ignore")))
            except OSError:
                pass
    out: dict[str, str] = {}
    for name in names:
        pat = _named(name)
        for p, text in texts:
            if pat.search(text):
                out[name] = f"referenced by {p.relative_to(root).as_posix()}"
                break
    return out


def _near(key: tuple[str | None, int | None], keys: set[tuple[str, int]]) -> bool:
    vid, start = key
    return start is not None and any(v == vid and abs(s - start) <= POSTED_START_TOLERANCE_S
                                     for v, s in keys)


def desktop_dir() -> Path | None:
    """The Desktop as Windows resolves it (OneDrive moves it); ~/Desktop elsewhere."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]
            # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
            fid = GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                       (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
            buf = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None,
                                                          ctypes.byref(buf)) == 0:
                path = Path(buf.value)
                ctypes.windll.ole32.CoTaskMemFree(buf)
                return path
        except Exception:       # noqa: BLE001
            pass
    home = Path.home() / "Desktop"
    return home if home.is_dir() else None


def default_delivery_dirs() -> list[Path]:
    desk = desktop_dir()
    if not desk or not desk.is_dir():
        return []
    return sorted(p for p in desk.iterdir() if p.is_dir() and p.name.lower().startswith("boyd"))


def _fingerprint(path: Path, size: int) -> str | None:
    """Size plus the first and last 64 KB: enough to tell renders apart."""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
            f.seek(max(0, size - 65536))
            tail = f.read(65536)
    except OSError:
        return None
    return f"{size}:{hashlib.sha1(head + tail).hexdigest()}"


def delivered_folders(folders: list[_Folder], delivery_dirs: Iterable[Path]) -> dict[str, str]:
    """review folder -> the delivered copy it holds."""
    wanted: dict[int, list[Path]] = {}
    for d in delivery_dirs:
        if not Path(d).is_dir():
            continue
        for dirpath, _dirs, names in os.walk(d):
            for n in names:
                if Path(n).suffix.lower() not in MEDIA_SUFFIXES:
                    continue
                p = Path(dirpath) / n
                try:
                    wanted.setdefault(p.stat().st_size, []).append(p)
                except OSError:
                    pass
    if not wanted:
        return {}
    delivered: dict[str, list[Path]] = {}       # fingerprint -> delivery copies
    for size, paths in wanted.items():
        for p in paths:
            fp = _fingerprint(p, size)
            if fp:
                delivered.setdefault(fp, []).append(p)
    matches: dict[Path, list[_Folder]] = {}
    for f in folders:
        for p, size, _ in f.files:
            if size in wanted and p.suffix.lower() in MEDIA_SUFFIXES:
                for copy in delivered.get(_fingerprint(p, size) or "", []):
                    matches.setdefault(copy, [])
                    if f not in matches[copy]:
                        matches[copy].append(f)
    out: dict[str, str] = {}
    for copy, owners in matches.items():
        # The same long-form sits byte-identical in every _bN copy; the one the
        # delivery folder is named after is the delivered one.
        named = [f for f in owners if f.path.name == copy.parent.name]
        for f in named or owners:
            out.setdefault(f.path.name, f"delivered: {copy.parent.name}/{copy.name}")
    return out


# ----------------------------------------------------------------------- plan

def build_plan(root: Path, *, now: float | None = None, delivery_dirs: Iterable[Path] | None = None,
               state_text: str | None = None, **settings: float | None) -> Plan:
    now = time.time() if now is None else now
    cfg = {k: float(v if settings.get(k) is None else settings[k]) for k, v in DEFAULTS.items()}
    plan = Plan(settings=cfg)
    review, work = root / "out" / "review", root / "work"
    state_text = _state_text(root) if state_text is None else state_text
    min_age = MIN_AGE_H * 3600

    folders: list[_Folder] = []
    if review.is_dir():
        for d in sorted(p for p in review.iterdir() if p.is_dir()):
            files = _scan(d)
            f = _Folder(d, files, max((m for _, _, m in files), default=0.0))
            parsed = parse_folder(d.name)
            if parsed:
                f.vid, f.start, f.tag = parsed
            folders.append(f)

    posted_folders, posted_keys = posted_references(root, state_text)
    state_keys = {(m.group(1), _case_start(m.group(2))) for m in CASE_KEY_RE.finditer(state_text)}
    delivered = delivered_folders(folders, default_delivery_dirs() if delivery_dirs is None else delivery_dirs)
    referenced = code_references(root, [f.path.name for f in folders])
    for f in folders:
        name = f.path.name
        main = f.is_case and f.tag in ("", *PACKAGING_TAGS)
        why = None
        if name in posted_folders:
            why = f"posted {posted_folders[name]}"
        elif main and _near((f.vid, f.start), posted_keys):
            why = f"posted/scheduled case {f.vid}:{f.start}"
        elif name in delivered:
            why = delivered[name]
        elif _named(name).search(state_text):
            why = "named in STATE.md"
        elif name in referenced:
            why = referenced[name]
        elif main and (f.vid, f.start) in state_keys:
            why = f"case {f.vid}:{f.start} is in STATE.md"
        elif f.newest and now - f.newest < min_age:
            why = f"touched in the last {MIN_AGE_H:g} h"
        if why:
            plan.kept[name] = why

    taken: set[Path] = set()

    def add(path: Path, size: int, category: str, reason: str) -> None:
        if path not in taken:
            taken.add(path)
            plan.items.append(Item(path, size, category, reason))

    def media(files: list[tuple[Path, int, float]]) -> list[tuple[Path, int, float]]:
        return [(p, s, m) for p, s, m in files
                if p.suffix.lower() in MEDIA_SUFFIXES and now - m >= min_age]

    attempt_s, inter_s = cfg["attempt_days"] * DAY, cfg["intermediate_days"] * DAY
    for f in folders:
        kept = f.path.name in plan.kept
        age = now - f.newest if f.newest else 0.0
        # whole attempt / stale folder
        if not kept and f.is_case and f.tag not in PACKAGING_TAGS and age > attempt_s:
            category = "stale" if f.tag == "" else "attempt"
            reason = (f"main folder {age / DAY:.0f} d old, not posted/delivered/named" if category == "stale"
                      else f"superseded attempt '{f.tag}', {age / DAY:.0f} d old")
            for p, s, _ in media(f.files):
                add(p, s, category, reason)
        # the pipeline's own superseded_* / _failed_attempts sub-folders, in any folder
        for sub in (p for p in f.path.iterdir() if p.is_dir() and NESTED_ATTEMPT.match(p.name)):
            sub_files = [t for t in f.files if sub in t[0].parents]
            sub_newest = max((m for _, _, m in sub_files), default=0.0)
            if sub_files and now - sub_newest > attempt_s:
                for p, s, _ in media(sub_files):
                    add(p, s, "attempt", f"{sub.name} inside {f.path.name}")
        # regenerable intermediates, any folder, kept or not
        if age > inter_s:
            for p, s, _ in media(f.files):
                if p.name in INTERMEDIATE_NAMES:
                    add(p, s, "intermediate", f"{p.name} in a folder {age / DAY:.0f} d old")

    _plan_work(plan, work, folders, posted_keys, now, cfg, add)
    plan.items.sort(key=lambda i: -i.size)
    return plan


def _plan_work(plan: Plan, work: Path, folders: list[_Folder], posted_keys: set[tuple[str, int]],
               now: float, cfg: dict[str, float], add) -> None:
    if not work.is_dir():
        return
    rendered = {(f.vid, f.start) for f in folders if f.is_case and f.rendered}
    posted_vids = {vid for vid, _ in posted_keys}
    min_age = MIN_AGE_H * 3600
    for d in sorted(p for p in work.iterdir() if p.is_dir() and VIDEO_ID_DIR.match(p.name)):
        vid = d.name
        limit = (cfg["posted_days"] if vid in posted_vids else cfg["section_days"]) * DAY
        sections, full, other = [], [], []
        for p, s, m in _scan(d):
            age = now - m
            if age < min_age:
                continue
            if p.parent.name == "asr" and p.parent.parent == d:
                if age > cfg["asr_days"] * DAY:
                    add(p, s, "work", f"asr cache {age / DAY:.0f} d old")
                continue
            if p.parent != d or p.suffix.lower() not in MEDIA_SUFFIXES:
                continue
            if p.suffix.lower() in (".part", ".ytdl", ".frag"):
                if age > limit:
                    add(p, s, "work", "partial download")
                continue
            m_sec = SECTION_RE.match(p.name)
            if m_sec and m_sec.group("vid") == vid:
                sections.append((p, s, age, (vid, int(m_sec.group("start")))))
            elif p.name.startswith(vid + ".full"):
                full.append((p, s, age))
            else:
                other.append(p)
        for p, s, age, key in sections:
            if key in rendered and age > limit:
                add(p, s, "work", f"section of rendered case {key[0]}:{key[1]}")
        cut_from = {key for *_x, key in sections}
        docket_rendered = any(v == vid for v, _ in rendered)
        if full and docket_rendered and cut_from <= rendered:
            for p, s, age in full:
                if age > limit:
                    add(p, s, "work", "full docket download; every case cut from it is rendered")


# ---------------------------------------------------------------------- apply

def apply(plan: Plan, root: Path, now: float | None = None) -> tuple[int, int, list[str]]:
    """Delete the plan's files. Returns (files removed, bytes, errors).

    Each file is re-checked first: still there, same size, and not touched
    since the plan was made (a render that picked it up since keeps it).
    """
    now = time.time() if now is None else now
    removed, freed, errors = 0, 0, []
    touched_dirs: set[Path] = set()
    receipt = []
    for item in plan.items:
        try:
            st = item.path.stat()
        except OSError:
            continue
        if st.st_size != item.size or now - st.st_mtime < MIN_AGE_H * 3600:
            errors.append(f"skipped (changed since the plan): {item.path}")
            continue
        try:
            item.path.unlink()
        except OSError as exc:
            errors.append(f"could not remove {item.path}: {exc}")
            continue
        removed += 1
        freed += item.size
        touched_dirs.add(item.path.parent)
        receipt.append(f"{item.size}\t{item.category}\t{item.path}\t{item.reason}")
    # Directories the sweep emptied go too; the review folder itself stays if anything is left.
    for d in sorted(touched_dirs, key=lambda p: len(p.parts), reverse=True):
        for p in [d, *d.parents]:
            if p in (root, root / "out" / "review", root / "work") or root not in p.parents:
                break
            try:
                p.rmdir()
            except OSError:
                break
    if receipt:
        logs = root / "logs"
        logs.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
        (logs / f"cleanup_review_{stamp}.tsv").write_text(
            "bytes\tcategory\tpath\treason\n" + "\n".join(receipt) + "\n", encoding="utf-8")
    return removed, freed, errors


# --------------------------------------------------------------------- report

CATEGORIES = ("attempt", "stale", "intermediate", "work")


def summary(plan: Plan, root: Path, top: int = 10, every: bool = False) -> str:
    gb = lambda n: f"{n / 1e9:6.2f} GB"      # noqa: E731
    s = plan.settings
    lines = [f"review retention: attempts/stale > {s['attempt_days']:g} d, intermediates > "
             f"{s['intermediate_days']:g} d, work sections > {s['section_days']:g} d "
             f"(posted dockets {s['posted_days']:g} d), asr > {s['asr_days']:g} d"]
    for c in CATEGORIES:
        items = [i for i in plan.items if i.category == c]
        folders = {_owner(i.path, root) for i in items}
        lines.append(f"  {c:<13}{gb(plan.total(c))}  {len(items):4d} files in {len(folders)} folders")
    lines.append(f"  {'TOTAL':<13}{gb(plan.total())}  {len(plan.items):4d} files")
    kinds: dict[str, int] = {}
    for why in plan.kept.values():
        k = why.split(":")[0].split(" ")[0]
        kinds[k] = kinds.get(k, 0) + 1
    lines.append(f"kept whole: {len(plan.kept)} folders ("
                 + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())) + ")")
    shown = plan.items if every else plan.items[:top]
    if shown:
        lines.append(f"{'every' if every else f'biggest {len(shown)}'} item(s):")
        for i in shown:
            lines.append(f"  {i.size / 1e6:8.0f} MB  {i.category:<12} {_rel(i.path, root)}  ({i.reason})")
    return "\n".join(lines)


def _rel(p: Path, root: Path) -> str:
    try:
        return str(p.relative_to(root))
    except ValueError:
        return str(p)


def _owner(p: Path, root: Path) -> str:
    rel = Path(_rel(p, root)).parts
    return "/".join(rel[:3]) if len(rel) > 3 else "/".join(rel[:-1])
