"""House-style long-form glue (spec/HOUSE_EDIT.md): where a case's house folder is, and how its tools run.

Nathan 2026-09-29: "okay so every video from now on will be made like that?" -> "okay then can you do that
surgecily?". The house tools sit beside the old long-form path and never replace it:

  prep    tools/house_prep.py <review|package|house dir>     PREP.json, words_large.json, track.npz
  plan    tools/house_plan.py <house dir>                    EDIT_PLAN.json, PLAN_REVIEW.txt
  (stop)  a person reads PLAN_REVIEW.txt and edits EDIT_PLAN.json if needed
  check   tools/house_plan.py <house dir> --check            re-checks the (edited) plan, rewrites PLAN_REVIEW.txt,
                                                             exit 3 while blockers remain; no brain call
  render  check, then research/longform_style/run_chunks.py --preflight (disk), tools/house_intro.py --plan P,
          tools/house_longform.py layers --plan P, research/longform_style/run_chunks.py ... --plan P --out NAME

`boyd house` (cli.py) and the pipeline hook (pipeline._house_plan) both run the tools through here, each as its own
process with this interpreter, from the repo root.

A plan a person has reviewed or edited is never replaced by a fresh planner run without --replan (plan_reviewed).
With a work folder (`boyd house DIR --stage render --workdir D:/...`) the render's ~20 GB of intermediates go to
<workdir>/<house folder name>/, synced from the house folder first (sync_workdir); the house folder keeps the plan.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .process import run_process

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
RUN_CHUNKS = ROOT / "research" / "longform_style" / "run_chunks.py"
DEFAULT_OUT = "house_longform.mp4"
PLAN_NAME, REVIEW_NAME = "EDIT_PLAN.json", "PLAN_REVIEW.txt"
PLAN_BLOCKERS_RC = 3      # tools/house_plan.py: plan written, BLOCKERS listed at the top of PLAN_REVIEW.txt
PLAN_KEPT_RC = 4          # tools/house_plan.py: a reviewed / hand-edited plan exists; not re-planned (no --replan)
VOICE_RC = 4              # tools/house_intro.py: the narration must be generated and --approve-voice was not given
STEP_TIMEOUT_RC = -9      # run_step: the tool ran past its timeout and was killed
WATCH_REVISE_RC = 5       # tools/house_watch.py: the watch-back says the finished video needs another edit
WATCH_NOT_REVIEWED_RC = 6 # an intentional unresolved review, not a render or decoder failure
WATCH_NAME = "_watch"     # tools/house_watch.py writes its sheets, WATCH.json and WATCH.txt here
# Nathan's 2026-10-13 hold applies to this complete story, including both source hearings.
# Check identifiers before reading or writing the held case's assets.
OWNER_HOLD_IDS = ("5uEuEMxDCrY", "-2mn6E0yv4I", "KWyT3gIkj_o")
# keys a person adds or the planner stamps: not part of what the planner decided
_FINGERPRINT_SKIP = ("plan_check", "review", "reviewed", "opening_check")
# the files a render reads from the house folder (synced into a work folder), and the intro's paid / slow cache
WORK_INPUTS = (PLAN_NAME, "PREP.json", "words_large.json", "track.npz")
INTRO_CACHE = ("vo_intro.mp3", "vo_words.json", "intro_assets.json", "bgclip.mp4", "still_def.jpg", "still_boyd.jpg",
               "still_face.jpg")
SFX_NAMES = ("shutter_1", "sfx_whoosh", "sfx_boom", "sfx_key", "sfx_paper", "sfx_marker", "sfx_type", "music_bed")

# <date>_<vid>_<start>[_anything]: review folders (…_short_only, …_b16), the package folder and the house folder
# all start this way (pipeline._review_dir, package_case._package_dir). A YouTube id is 11 characters and may hold
# "_", so the fixed-width form is tried first; the loose form covers test ids.
_DATE = r"(\d{4}-\d{2}-\d{2}|undated)"
_CASE_DIR = (re.compile(_DATE + r"_([A-Za-z0-9_-]{11})_(\d+)(?:_|$)"),
             re.compile(_DATE + r"_(.+?)_(\d+)(?:_|$)"))


class HouseStepError(RuntimeError):
    """One house tool exited non-zero (or ran past its timeout: returncode STEP_TIMEOUT_RC)."""

    def __init__(self, step: str, returncode: int, cmd: list[str], timeout: float | None = None):
        what = f"timed out after {timeout:.0f} s" if returncode == STEP_TIMEOUT_RC and timeout else f"exit {returncode}"
        super().__init__(f"house step '{step}' failed ({what}): {' '.join(cmd)}")
        self.step, self.returncode, self.cmd = step, returncode, cmd


def house_dir(path: str | Path) -> Path:
    """review / package / house folder -> the case's house folder, <date>_<vid>_<start>_house beside it."""
    p = Path(path).resolve()
    for rx in _CASE_DIR:
        m = rx.match(p.name)
        if m:
            return p.parent / f"{m.group(1)}_{m.group(2)}_{m.group(3)}_house"
    if p.name.endswith("_house"):
        return p
    raise ValueError(f"{p.name}: not a case folder (<date>_<vid>_<start>[...]); pass the review, package or "
                     "house folder")


def prep_cmd(target: str | Path) -> list[str]:
    return [sys.executable, str(TOOLS / "house_prep.py"), str(Path(target).resolve())]


def plan_cmd(hdir: str | Path, replan: bool = False) -> list[str]:
    return [sys.executable, str(TOOLS / "house_plan.py"), str(Path(hdir).resolve())] + (["--replan"] if replan else [])


def check_cmd(hdir: str | Path) -> list[str]:
    return [sys.executable, str(TOOLS / "house_plan.py"), str(Path(hdir).resolve()), "--check"]


def watch_cmd(hdir: str | Path, video: str | Path | None = None) -> list[str]:
    """tools/house_watch.py: the finished video reviewed as a viewer (exit 0 ship, WATCH_REVISE_RC revise)."""
    return [sys.executable, str(TOOLS / "house_watch.py"), str(Path(hdir).resolve())] + \
        (["--video", str(Path(video).resolve())] if video else [])


def revise_cmd(hdir: str | Path) -> list[str]:
    """tools/house_plan.py --revise: one revision of the rendered plan from the watch-back's notes."""
    hdir = Path(hdir).resolve()
    return [sys.executable, str(TOOLS / "house_plan.py"), str(hdir), "--revise", str(hdir / WATCH_NAME / "WATCH.json")]


def keep_first_cut(final: Path, hdir: str | Path) -> Path:
    """Before a watch-back revision re-renders: the first cut (and its timeline) is copied to *_v1 beside it, and the
    house folder's _watch to _watch_v1, so the revision never overwrites what it is compared with. Copies, not moves:
    if the revision stops (blockers), the first cut is still the finished file RENDER.json points at."""
    v1 = final.with_name(final.stem + "_v1" + final.suffix)
    old = Path(hdir) / (WATCH_NAME + "_v1")
    if v1.exists() or old.exists():           # never overwrite a first cut (the loop runs once per video)
        raise FileExistsError(f"{v1.name} / {old.name} already exist: this video was revised once already")
    try:
        # a full copy, never a hard link: the re-render rewrites the final file in place (ffmpeg -y truncates the
        # same inode), which would silently turn a linked first cut into the revision (caught by the CLI test)
        shutil.copy2(final, v1)
        tl = final.with_name(final.name + ".timeline.json")
        if tl.is_file():
            rec = json.loads(tl.read_text(encoding="utf-8"))
            rec["final"] = str(v1)
            v1.with_name(v1.name + ".timeline.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
        wd = Path(hdir) / WATCH_NAME
        if wd.is_dir():
            shutil.copytree(wd, old)
    except OSError:
        v1.unlink(missing_ok=True)              # never leave a partial first cut behind
        if old.is_dir():
            shutil.rmtree(old, ignore_errors=True)
        raise
    return v1


def render_cmds(hdir: str | Path, out: str = DEFAULT_OUT, wdir: str | Path | None = None,
                approve_voice: bool = False) -> list[tuple[str, list[str]]]:
    """The render chain in order: re-check the plan in the house folder (blockers stop here), the disk preflight, the
    case-file intro, the overlay layers, then the chunked body + finish - all but the check in `wdir` (the work
    folder, default the house folder itself)."""
    plan = str(Path(wdir or hdir).resolve() / PLAN_NAME)
    renderer = str(TOOLS / "house_longform.py")
    opening_steps = []
    if Path(plan).is_file():
        try:
            chosen = json.loads(Path(plan).read_text(encoding="utf-8")).get("opening") or {}
        except (ValueError, OSError):
            chosen = {}  # the check step reports the malformed plan first
        if chosen.get("mode") == "narrated":
            opening_steps = [("opening", [sys.executable, str(TOOLS / "build_opening.py"), "--house-plan", plan]
                              + (["--approve-voice"] if approve_voice else []))]
    return [("check", check_cmd(hdir)),
            # the tile cache for the spans the checked plan plays (tools/house_prep.py --tilecache-only, 2026-10-08):
            # after the plan, so only what is shown is cached; an uncached frame is rendered live
            ("tilecache", prep_cmd(hdir) + ["--tilecache-only", "--plan", plan]),
            ("preflight", [sys.executable, str(RUN_CHUNKS), renderer, "--plan", plan, "--out", out, "--preflight"])] + opening_steps + [
            ("intro", [sys.executable, str(TOOLS / "house_intro.py"), "--plan", plan]
             + (["--approve-voice"] if approve_voice else [])),
            ("layers", [sys.executable, renderer, "layers", "--plan", plan]),
            ("chunks", [sys.executable, str(RUN_CHUNKS), renderer, "--plan", plan, "--out", out])]


def run_step(step: str, cmd: list[str], log_path: Path | None = None, timeout: float | None = None) -> None:
    """Run one tool from the repo root. Its output streams to this console, or to `log_path` when given (the
    pipeline keeps its own log readable). Raises HouseStepError on a non-zero exit, or when it runs past `timeout`
    seconds (the tool is killed; returncode STEP_TIMEOUT_RC)."""
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    try:
        if log_path is None:
            print(f"--- house {step}: {' '.join(cmd)}", flush=True)
            rc = run_process(cmd, cwd=str(ROOT), env=env, timeout=timeout).returncode
        else:
            Path(log_path).parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
                rc = run_process(cmd, cwd=str(ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
                                    timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        raise HouseStepError(step, STEP_TIMEOUT_RC, cmd, timeout) from None
    if rc:
        raise HouseStepError(step, rc, cmd)


def prep_and_plan(target: str | Path, log_dir: Path | None = None, timeout: float | None = None) -> Path:
    """prep then plan (never render) -> the house folder. With `log_dir`, each tool's output goes to
    <log_dir>/house_prep.log and house_plan.log instead of the console; `timeout` bounds each tool (seconds).
    Callers check reviewed_plan() first: house_plan itself refuses to replace a reviewed plan (exit 4)."""
    hdir = house_dir(target)
    for tool in ("house_prep.py", "house_plan.py"):
        if not (TOOLS / tool).is_file():
            raise FileNotFoundError(f"tools/{tool} is not installed")
    run_step("prep", prep_cmd(target), log_dir and Path(log_dir) / "house_prep.log", timeout)
    run_step("plan", plan_cmd(hdir), log_dir and Path(log_dir) / "house_plan.log", timeout)
    save_plan_receipt(hdir)
    return hdir


def _plan_inputs(hdir: Path) -> dict:
    """Bind reuse to the actual prep, transcript, tracking and source inputs."""
    prep = json.loads((hdir / "PREP.json").read_text(encoding="utf-8"))
    if prep.get("ok") is not True:
        raise ValueError("prep is incomplete")
    files = [hdir / "PREP.json", hdir / "words_large.json", hdir / "track.npz"]
    for field in ("case_file",):
        p = Path(prep[field])
        files.append(p if p.is_absolute() else ROOT / p)
    source = Path(prep["source"])
    if not source.is_absolute():
        source = ROOT / source
    st = source.stat()
    return {"files": {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
            "source": {"path": str(source.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns}}


def save_plan_receipt(hdir: str | Path) -> bool:
    hdir = Path(hdir)
    try:
        plan = json.loads((hdir / PLAN_NAME).read_text(encoding="utf-8"))
        if not plan or not (hdir / REVIEW_NAME).is_file():
            return False
        rec = {"inputs": _plan_inputs(hdir), "plan_sha256": plan_fingerprint(plan)}
    except (OSError, ValueError, KeyError, TypeError):
        return False
    (hdir / "PLAN_INPUTS.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return True


def plan_current(hdir: str | Path) -> bool:
    hdir = Path(hdir)
    try:
        rec = json.loads((hdir / "PLAN_INPUTS.json").read_text(encoding="utf-8"))
        plan = json.loads((hdir / PLAN_NAME).read_text(encoding="utf-8"))
        return bool((hdir / REVIEW_NAME).is_file() and rec["inputs"] == _plan_inputs(hdir)
                    and rec["plan_sha256"] == plan_fingerprint(plan))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def is_plan_blockers(exc: BaseException) -> bool:
    """house_plan wrote EDIT_PLAN.json + PLAN_REVIEW.txt but checks it could not repair remain (exit 3) - after a
    plan, or after a watch-back revision (the first cut stays the finished file until the plan renders)."""
    return isinstance(exc, HouseStepError) and exc.step in ("plan", "revise") and exc.returncode == PLAN_BLOCKERS_RC


def is_plan_kept(exc: BaseException) -> bool:
    """house_plan found a reviewed / hand-edited EDIT_PLAN.json and left it alone (exit 4, no --replan)."""
    return isinstance(exc, HouseStepError) and exc.step in ("plan", "revise") and exc.returncode == PLAN_KEPT_RC


# ------------------------------------------------------------------ reviewed plans
def plan_fingerprint(plan: dict[str, Any]) -> str:
    """sha256 of what the planner decided (the plan without its plan_check stamp and a reviewer's marks)."""
    body = {k: v for k, v in plan.items() if k not in _FINGERPRINT_SKIP}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def owner_hold(value: str | Path) -> bool:
    text = str(value)
    parts = text.replace("\\", "/").lower().split("/")
    return any(identifier in text for identifier in OWNER_HOLD_IDS) \
        or any(name in parts for name in ("deadbodies_arc", "deadbodies_final.mp4"))


def file_sha256(path: str | Path) -> str:
    """Bind a receipt to actual bytes, without decoding or sending media to a model."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def render_provenance(video: str | Path, house_dir: str | Path | None = None) -> dict[str, Any]:
    """Validate the renderer's existing plan/words/timeline stamp independently of visual review.

    A legacy filename or watch verdict never establishes which bytes were rendered.
    Missing provenance is a failure; this function never reconstructs a stamp for old media.
    """
    if owner_hold(video) or (house_dir is not None and owner_hold(house_dir)):
        raise ValueError("Nathan HOLD: this case is excluded until he asks to resume")
    video = Path(video)
    if not video.is_file() or not video.stat().st_size:
        raise ValueError(f"no nonempty rendered video at {video}")
    work = video.parent
    plan_path, words_path = work / PLAN_NAME, work / "words_large.json"
    timeline_path = video.with_name(video.name + ".timeline.json")
    try:
        plan_bytes, words_bytes = plan_path.read_bytes(), words_path.read_bytes()
        plan = json.loads(plan_bytes)
        timeline = json.loads(timeline_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"missing or unreadable render provenance for {video}: {exc}") from exc
    if not isinstance(plan, dict) or not isinstance(timeline, dict):
        raise ValueError(f"invalid render provenance objects for {video}")
    if timeline.get("final") and os.path.normcase(os.path.abspath(timeline["final"])) \
            != os.path.normcase(os.path.abspath(video)):
        raise ValueError(f"render timeline belongs to a different video: {timeline['final']}")
    stamp = hashlib.sha256(plan_bytes + words_bytes).hexdigest()
    if timeline.get("plan_sha256") != stamp:
        raise ValueError(f"stale render timeline for {video}: plan/words stamp differs")
    if float(timeline.get("total_s", 0)) <= 0:
        raise ValueError(f"invalid render timeline duration for {video}")
    identity = {"plan": plan_fingerprint(plan), "words_sha256": hashlib.sha256(words_bytes).hexdigest()}
    if house_dir is not None:
        current = Path(house_dir)
        try:
            current_plan = json.loads((current / PLAN_NAME).read_text(encoding="utf-8-sig"))
            current_words = file_sha256(current / "words_large.json")
        except (OSError, ValueError) as exc:
            raise ValueError(f"missing or unreadable current house inputs: {exc}") from exc
        if identity["plan"] != plan_fingerprint(current_plan) or identity["words_sha256"] != current_words:
            raise ValueError(f"stale rendered inputs for {video}: current house plan/words differ")
    return {**identity, "final_sha256": file_sha256(video), "timeline": timeline}


def plan_reviewed(plan: Any) -> str | None:
    """Why this plan must not be replaced by a fresh planner run, or None when it is the planner's own untouched
    output (plan_check.planner_sha256 matches) or empty. Nathan's review stop is the point of the plan: a re-run of
    the pipeline or `--stage all` used to overwrite the reviewed jumpsuit plan with a new brain answer."""
    if not isinstance(plan, dict):
        return "not a JSON object"
    if not plan:
        return None
    if plan.get("reviewed") is True or plan.get("review"):
        return "marked reviewed"
    sha = (plan.get("plan_check") or {}).get("planner_sha256")
    if not sha:
        return "not stamped by tools/house_plan.py (hand-made, or an older planner): treated as reviewed"
    if sha != plan_fingerprint(plan):
        return "edited since tools/house_plan.py wrote it"
    return None


def reviewed_plan(hdir: str | Path) -> str | None:
    """plan_reviewed() for <hdir>/EDIT_PLAN.json; None when there is no plan. An unreadable plan (a person may be
    half-way through an edit) counts as reviewed."""
    p = Path(hdir) / PLAN_NAME
    if not p.is_file():
        return None
    try:
        return plan_reviewed(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        return f"unreadable ({type(exc).__name__}): left alone"


# ------------------------------------------------------------------ work folder + brand
def sync_workdir(hdir: str | Path, root: str | Path) -> Path:
    """<root>/<house folder name>, holding current copies of the render's inputs (WORK_INPUTS) and, when the work
    folder lacks them, the intro's cached assets (the narration is paid; house_intro's fingerprints decide whether
    a cached asset still fits the plan). The plan is edited in the house folder: a work copy that differs AND is
    newer is someone's edit and stops the sync instead of being overwritten."""
    hdir = Path(hdir).resolve()
    wdir = Path(root).resolve() / hdir.name
    if wdir == hdir:
        return hdir
    wdir.mkdir(parents=True, exist_ok=True)
    src_plan, dst_plan = hdir / PLAN_NAME, wdir / PLAN_NAME
    if dst_plan.is_file() and dst_plan.read_bytes() != src_plan.read_bytes() \
            and dst_plan.stat().st_mtime > src_plan.stat().st_mtime:
        raise RuntimeError(f"{dst_plan} differs from {src_plan} and is newer - edit the plan in the house folder "
                           "(copy those changes there), then render again")
    for name in WORK_INPUTS:
        src = hdir / name
        if not src.is_file():
            if name == "PREP.json":
                continue                                  # hand-made plans may have none
            raise FileNotFoundError(f"{src} is missing (tools/house_prep.py makes it)")
        dst = wdir / name
        if not dst.is_file() or dst.read_bytes() != src.read_bytes():
            shutil.copy2(src, dst)
    for name in INTRO_CACHE:                              # the newer copy wins (a re-made intro in the house folder
        src, dst = hdir / name, wdir / name               # must replace the work folder's stale one)
        if src.is_file() and (not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime):
            shutil.copy2(src, dst)
    return wdir


def sync_back(wdir: str | Path, hdir: str | Path, final: Path) -> None:
    """After a work-folder render: the paid narration (+ its word times and fingerprints) back into the house folder,
    and RENDER.json there saying where the finished file is."""
    wdir, hdir = Path(wdir), Path(hdir)
    if wdir.resolve() == hdir.resolve():
        return
    for name in ("vo_intro.mp3", "vo_words.json", "intro_assets.json"):
        src, dst = wdir / name, hdir / name
        if src.is_file() and (not dst.is_file() or dst.read_bytes() != src.read_bytes()):
            if dst.is_file():
                shutil.copy2(dst, dst.with_name(f"{dst.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak"))
            shutil.copy2(src, dst)
    (hdir / "RENDER.json").write_text(json.dumps({"final": str(final), "work_dir": str(wdir),
                                                  "rendered": time.strftime("%Y-%m-%d %H:%M")}, indent=1),
                                      encoding="utf-8")


def brand_assets() -> dict[str, Path]:
    """The sting (output.longform.intro_path, gated exactly like the old long-form: SPEC §4 wants it on every
    long-form, intro_enabled false refuses) and the brand folder it sits in - the TTT logo and the sound effects.
    Every file must exist: a missing brand asset fails the render instead of rendering without it (CLAUDE.md)."""
    from .config import load_config
    from .longform import resolve_sting
    sting = resolve_sting(load_config().get("output.longform") or {})
    brand = sting.parent
    out = {"sting": sting, "logo": brand / "logo_transparent.png", "sfx": brand / "sfx"}
    missing = [str(p) for p in [out["logo"]] + [out["sfx"] / f"{k}.mp3" for k in SFX_NAMES] if not p.is_file()]
    if missing:
        raise FileNotFoundError("brand assets missing from the sting's folder (output.longform.intro_path): "
                                + ", ".join(missing))
    return out


# SAFETY_RULES R3 in the house route (2026-10-12). Until then only longform.py and pipeline.py applied the scorer's
# mute_spans, so the games long-form (ycXsNBnijBg:2330, rendered 2026-10-10) said a juvenile co-defendant's name
# aloud. tools/house_longform.py silences these spans in the body audio and leaves their words out of the captions
# and report pages; tools/house_plan.py mirrors the captions and lists the spans in PLAN_REVIEW.txt.
MUTE_WIDEN_MAX_S = 1.0    # how far a span may grow to take in the whole of a word it cuts into


def scored_mute_spans(case: str, work: str | Path | None = None) -> list[tuple[float, float]]:
    """Every `safety.mute_spans` pair (stream seconds) of every scored case of this plan's stream, read from
    <paths.work>/<vid>/scored.json. Every case is used, not only the plan's own: a span is a minor's name or a
    contact detail said at that second, whichever case the scorer filed it under (the games plan ycXsNBnijBg:2330
    sits in the case scored from 2314). A zero-length pair [t, t] is kept; mute_spans_for_edit mutes the word said
    at t. A missing scored.json raises FileNotFoundError and a malformed pair raises ValueError: without the
    scorer's record nobody can say what must be muted, so the render stops instead of guessing."""
    vid = str(case or "").split(":")[0]
    if not vid:
        raise ValueError("the plan has no case (<vid>:<start>), so its scored mute spans cannot be found")
    if work is None:
        from .config import load_config
        work = load_config().path("paths.work")
    path = Path(work) / vid / "scored.json"
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing, so the scorer's mute spans (SAFETY_RULES R3) for {case} are "
                                "unknown")
    data = json.loads(path.read_text(encoding="utf-8"))
    out = set()
    for c in (data.get("cases") if isinstance(data, dict) else data) or []:
        for s in ((c.get("safety") or {}).get("mute_spans") or []) if isinstance(c, dict) else []:
            try:
                a, b = (float(v) for v in s)
            except (TypeError, ValueError):
                raise ValueError(f"{path}: mute span {s!r} is not a [start, end] pair") from None
            if b < a:
                raise ValueError(f"{path}: mute span {s!r} ends before it starts")
            out.add((a, b))
    return sorted(out)


def in_mute(word: dict, spans) -> bool:
    """True when the word's [t, e] overlaps one of the spans."""
    return any(word["t"] < b and word["e"] > a for a, b in spans)


def mute_spans_for_edit(spans, words: list[dict], edit, cuts=(), omit=None) -> list[tuple[float, float]]:
    """The source seconds a house render silences: each scored span widened to the whole of every transcript word it
    cuts into (at most MUTE_WIDEN_MAX_S past either end), merged, keeping only the spans that play. A span plays when
    it overlaps the edit and is not wholly inside one of the plan's cuts, except the cold_open_omit span, which plays
    in the cold open. The widening matters because the scorer timed its spans on another transcript: the
    3yrs1a4NKhs:8583 span ends at 10370.5 s, while large-v3 has the 16-year-old cousin's name running to 10370.78 s.
    `words`: the source's word list [{"t", "e", "w"}] (words_large.json); bracketed tags such as [music] are ignored."""
    ws = [x for x in words if "[" not in str(x.get("w", ""))]
    grown = []
    for a, b in spans:
        hit = [x for x in ws if x["t"] < b and x["e"] > a] if b > a else [x for x in ws if x["t"] <= a < x["e"]]
        a2 = max(min([a] + [x["t"] for x in hit]), a - MUTE_WIDEN_MAX_S)
        b2 = min(max([b] + [x["e"] for x in hit]), b + MUTE_WIDEN_MAX_S)
        if b2 > a2:
            grown.append((a2, b2))
    merged = []
    for a, b in sorted(grown):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    e0, e1 = float(edit[0]), float(edit[1])
    om = (float(omit[0]), float(omit[1])) if omit else None
    out = []
    for a, b in merged:
        if b <= e0 or a >= e1:
            continue
        in_cold = om is not None and a < om[1] and b > om[0]
        if not in_cold and any(float(c[0]) <= a and b <= float(c[1]) for c in cuts):
            continue
        out.append((round(a, 3), round(b, 3)))
    return out


def prep_refusal(hdir: Path) -> str | None:
    """PREP.json's refusal (house_prep exits 2 when the case cannot be measured - nothing is guessed)."""
    try:
        return json.loads((Path(hdir) / "PREP.json").read_text(encoding="utf-8")).get("refusal") or None
    except (OSError, ValueError, AttributeError):
        return None


def length_note(duration_s: float | None, min_s: float = 480.0, max_s: float = 1200.0) -> str | None:
    """SPEC section 4: a long-form is 8-20 minutes (output.longform.min_duration_s / max_duration_s). The house
    route had no length check at all - the 2026-10-04 pizza sequel rendered 5:24 and nothing said so. A note for the
    reviewer, not a refusal: an entertaining short hearing can still be the right pick."""
    if duration_s is None:
        return None
    if duration_s < min_s:
        return (f"LENGTH: {duration_s / 60:.1f} min is under the {min_s / 60:.0f}-minute long-form floor (SPEC section 4,"
                " monetisation) - say so in the review, or extend the edit if the hearing has more story")
    if duration_s > max_s:
        return f"LENGTH: {duration_s / 60:.1f} min is over the {max_s / 60:.0f}-minute long-form cap (SPEC section 4)"
    return None


def media_stats(path: str | Path) -> dict[str, Any]:
    """Duration (ffprobe) and loudness (ebur128: integrated LUFS, range LU, true peak dBTP) of a finished file."""
    path = str(path)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True)
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        duration = None
    eb = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn",
                         "-af", "ebur128=framelog=quiet:peak=true", "-f", "null", "-"],
                        capture_output=True, text=True, errors="replace").stderr or ""

    def last(rx: str) -> float | None:
        m = re.findall(rx, eb)
        return float(m[-1]) if m else None
    return {"duration_s": duration, "integrated_lufs": last(r"I:\s*(-?[\d.]+) LUFS"),
            "lra_lu": last(r"LRA:\s*(-?[\d.]+) LU"), "true_peak_dbtp": last(r"Peak:\s*(-?[\d.]+) dBFS")}
