"""Command line entry point.

    boyd doctor                 check the environment before trusting a cron job
    boyd discover               list new dockets, touch nothing else
    boyd run --daily            opt in to the daily pipeline
    boyd run --dry-run          inspect stored bank candidates only
    boyd run --case <case_key>  render one specific defendant's case
    boyd run --at <vid>:<sec>   render the hearing holding that second (viral-seed picks)
    boyd run --moment <key>     render one judged MOMENT (the real product)
    boyd docket [--days N]      Boyd's upcoming hearings, before they air
    boyd who <name>             jail record + custody status for a defendant
    boyd archive                snapshot the county's expiring 7-day jail data
    boyd approve <case_key> --concept A|B|C
                                approve one case-file title-thumbnail pair (default A)
    boyd package <review_dir>   long-form title + thumbnails, three angles (no spend)
    boyd package <review_dir> --approve   generate the long-form A/B/C (spends credits)
    boyd house <dir> --stage prep|plan|check|render|watch|all [--out NAME] [--workdir DIR] [--approve-voice]
                                [--no-watch] [--no-revise]
                                house-style long-form (spec/HOUSE_EDIT.md); all = prep + plan, then
                                STOP for the PLAN_REVIEW.txt read; render only after that review
    boyd thumbs --case <key>    Short cover + package status (no spend)
    boyd thumbs --case <key> --approve    generate the Short cover (spends credits)
    boyd thumbs --case <key> --reviewed   record the full-size + phone-size review
    boyd release-check <packet> verify selected files for manual Studio release
    boyd reject <case_key>      record rejection with a reason
    boyd stats                  reliability ledger and promotion readiness
    boyd bank [--restamp]       the render queue: unrendered hearings with a banger, best first
    boyd repeats                defendants who came back — the BACK AGAIN lane
    boyd oncamera <case_key>    is anyone in the other Zoom window?
    boyd moments [--top N]      where Judge Boyd chews somebody out
    boyd outcomes [--no-fetch]  what every posted video did, joined to how it was made
    boyd bwc [--top N]          closed cases with a wild arrest: top body-cam requests + drafts (sends nothing)
    boyd queue                  Ready-locally folders not yet posted, in posting order
    boyd auth youtube           show local connection requirements; consent needs --confirm-youtube-access
    boyd cleanup                remove stale scratch files
    boyd cleanup --review [--apply]       out/review retention (dry run unless --apply)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import case_lock
from .config import load_config
try:
    from .pipeline import Pipeline, setup_logging
    from .publish import YouTubePublisher, publish_pair
    from . import readiness
except ModuleNotFoundError as exc:
    # 2026-09-28: .venv has no PIL, so every command died here with a bare
    # traceback, doctor included. Say which interpreter and which one works.
    raise SystemExit(f"{exc} in {sys.executable}; launch with: python -m boydclips.cli "
                     "(pythoncore-3.14, see README Setup)") from exc
from . import moments as _moments
from .oncamera import analyse, detect_layout, sample_frames
from .transcribe import Transcript
from .repeats import find_episodes, qualifying
from .state import Store


def _ant_profile_active() -> bool:
    """An unset ANTHROPIC_API_KEY does not mean there are no credentials — the
    SDK also reads an `ant auth login` profile. Absent CLI is not an error."""
    if shutil.which("ant") is None:
        return False
    try:
        return subprocess.run(
            ["ant", "auth", "status"], capture_output=True, text=True, timeout=15
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _claude_logged_in() -> bool:
    """`claude auth status` reports JSON with loggedIn; anything else is a MISS."""
    try:
        proc = subprocess.run(["claude", "auth", "status"], capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        return bool(json.loads(proc.stdout or "{}").get("loggedIn"))
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def _codex_login_active() -> bool:
    """The Codex CLI retains account auth even with --ignore-user-config."""
    if shutil.which("codex") is None:
        return False
    try:
        return subprocess.run(
            ["codex", "login", "status"], capture_output=True, text=True, timeout=15
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def cmd_doctor(args: argparse.Namespace) -> int:
    print("boyd doctor\n" + "=" * 60)
    ok = True

    for tool, why in [
        ("yt-dlp", "downloads captions and video sections"),
        ("ffmpeg", "cuts and renders clips"),
        ("ffprobe", "measures rendered durations"),
    ]:
        path = shutil.which(tool)
        if tool == "yt-dlp":
            # The pipeline pins source.yt_dlp (three installs exist); report
            # the one it will actually run, not whichever PATH finds first.
            try:
                pinned = str(load_config().get("source.yt_dlp") or "")
            except Exception:
                pinned = ""
            if pinned:
                path = pinned if Path(pinned).is_file() else None
                why = f"source.yt_dlp points at a missing file: {pinned}"
        print(f"  [{'ok ' if path else 'MISS'}] {tool:10s} {path or '-- ' + why}")
        ok &= bool(path)

    # 2026-09-28: `boyd` on PATH (Python312) has no nvidia cuBLAS; only
    # `python -m boydclips.cli` (pythoncore-3.14) has it. Alignment then runs
    # on CPU (tools/align_words.py), which works but is slow.
    try:
        __import__("nvidia.cublas")
        print("  [ok ] nvidia cuBLAS")
    except ImportError:
        print(f"  [warn] nvidia cuBLAS  -- missing in {sys.executable}; word alignment "
              "falls back to slow CPU (use python -m boydclips.cli)")

    try:
        cfg = load_config()
        print(f"  [ok ] config          autonomy.mode={cfg.get('autonomy.mode')}")
    except Exception as exc:
        print(f"  [MISS] config         -- {exc}")
        return 1

    # Only check the credential the configured backend actually needs.
    backend = cfg.get("analysis.backend", "codex_cli")
    if backend == "codex_cli":
        codex = shutil.which("codex")
        print(f"  [{'ok ' if codex else 'MISS'}] codex CLI      "
              f"{codex or '-- required by analysis.backend=codex_cli'}")
        ok &= bool(codex)
        if codex:
            # A provider named under analysis.provider replaces the account
            # login: the isolated CLI session is handed that provider and reads
            # its key from the environment. Checking `codex login` here would
            # report a healthy run as broken.
            provider = cfg.get("analysis.provider") or {}
            env_key = (provider or {}).get("env_key")
            if env_key:
                key_set = bool(os.environ.get(str(env_key)))
                print(f"  [{'ok ' if key_set else 'MISS'}] model auth     "
                      f"{provider.get('name') or 'provider'} via {env_key}"
                      f"{'' if key_set else ' -- set it in config/.env'}")
                ok &= key_set
            else:
                auth = _codex_login_active()
                print(f"  [{'ok ' if auth else 'MISS'}] Codex login    "
                      f"{'authenticated' if auth else '-- run: codex login'}")
                ok &= auth
    elif backend == "claude_cli":
        claude = shutil.which("claude")
        print(f"  [{'ok ' if claude else 'MISS'}] claude CLI     "
              f"{claude or '-- required by analysis.backend=claude_cli'}")
        ok &= bool(claude)
        if claude:
            # Checked, not assumed (2026-09-28: the login had expired and this
            # line still printed ok).
            logged_in = _claude_logged_in()
            print(f"  [{'ok ' if logged_in else 'MISS'}] auth           "
                  f"{'Claude Code login active' if logged_in else '-- run: claude auth login'}")
            ok &= logged_in
    elif backend == "sdk":
        try:
            import anthropic  # noqa: F401
            print("  [ok ] anthropic SDK")
        except ImportError:
            print("  [MISS] anthropic SDK  -- pip install anthropic")
            ok = False
        if os.environ.get("ANTHROPIC_API_KEY"):
            print("  [ok ] ANTHROPIC_API_KEY")
        elif _ant_profile_active():
            print("  [ok ] credentials via `ant auth` profile")
        else:
            print("  [MISS] ANTHROPIC_API_KEY -- set it in config/.env, run `ant auth login`,")
            print("                             or set analysis.backend: claude_cli")
            ok = False
    else:
        print(f"  [MISS] analysis backend -- unknown value {backend!r}")
        ok = False

    if cfg.get("publish.youtube.enabled"):
        token = cfg.root / "config" / "youtube_token.json"
        secret = cfg.root / "config" / "youtube_client_secret.json"
        if token.exists():
            print("  [ok ] YouTube OAuth token")
        elif secret.exists():
            print("  [warn] YouTube client secret present, not yet authorized "
                  "-- run: boyd auth youtube")
        else:
            print("  [warn] YouTube not configured -- fine while autonomy.mode=manual")

    print("=" * 60)
    print("ready" if ok else "not ready — resolve the MISS lines above")
    return 0 if ok else 1


def _analyze_line(key: str, case: dict, why: str | None) -> str:
    """One hearing of `boyd analyze`: banger, Short viability, prior-work block, window."""
    b = case.get("banger")
    banger = f"{b['score']}/{b.get('flavour') or '?'}" if b else "none"
    v = case.get("short_viability")
    viable = ("unjudged" if v is None else "yes" if v.get("ok")
              else f"no ({v.get('reason')})")
    if v is None and not case.get("eligible"):
        viable = f"no ({case.get('ineligible_reason') or 'ineligible'})"
    blocked = f"yes ({why})" if why else "no"
    window = float(case["end_s"]) - float(case["start_s"])
    return f"{key}  banger={banger}  viable={viable}  blocked={blocked}  window={window:.0f}s"


def cmd_analyze(args: argparse.Namespace) -> int:
    """Score streams into the bank the way run --daily does; no download, no render."""
    from . import discover
    from .pipeline import _stored_docket
    pipe = Pipeline()
    setup_logging(pipe.cfg, args.verbose)
    pipe._approve_opening_voice = bool(getattr(args, "approve_voice", False))
    prior = pipe._prior_work()
    for video_id in args.video_ids:
        row = pipe.store.get_docket_row(video_id)
        if row is not None:
            docket = _stored_docket(row)
        else:
            meta = discover.probe(video_id)
            title = meta.get("title") or video_id
            docket = discover.Docket(video_id=video_id, title=title,
                                     duration_s=float(meta.get("duration") or 0.0),
                                     docket_date=discover.parse_docket_date(title),
                                     session=discover.parse_session(title))
            pipe.store.add_docket(video_id, docket.title, docket.docket_date, docket.duration_s)
        print(f"{video_id}  {docket.title[:70]}")
        for case in pipe.analyze_docket(docket):
            why = prior.block(video_id, case["start_s"], case["end_s"], case.get("cause_number"))
            print("  " + _analyze_line(Store.case_key(video_id, case["start_s"]), case, why))
    pipe.close()
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    pipe = Pipeline()
    setup_logging(pipe.cfg, args.verbose)
    for d in pipe.discover():
        print(f"  {d.video_id}  {d.docket_date or '??????????':10s}  "
              f"{d.duration_s / 60:6.0f}min  {d.session:9s}  {d.title[:60]}")
    pipe.close()
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    short_only = getattr(args, "short_only", False)
    at = getattr(args, "at", None)
    if short_only and (not (args.case or at) or getattr(args, "daily", False) or getattr(args, "moment", None)):
        print("--short-only requires --case CASE_KEY or --at VIDEO_ID:SECONDS and cannot be combined with --daily or --moment")
        return 2
    if at and (":" not in at or not at.rsplit(":", 1)[1].replace(".", "", 1).isdigit()):
        print("--at takes VIDEO_ID:SECONDS, e.g. X6UHdjrHx0c:6792")
        return 2
    if not (args.case or at or getattr(args, "moment", None) or getattr(args, "daily", False) or args.dry_run):
        print("Choose one case: boyd run --case CASE_KEY (see boyd bank). "
              "Full-docket scoring is opt-in: boyd run --daily.")
        return 2
    pipe = Pipeline()
    setup_logging(pipe.cfg, args.verbose)
    pipe._defendant_x = getattr(args, "defendant_x", None)
    # --hook applies to every route (it was set only for --case, so
    # `run --at ... --hook` silently ignored it; nurse Short 2026-09-29)
    pipe._hook_request = getattr(args, "hook", None)
    pipe._pick_quote = getattr(args, "pick_quote", None)
    if getattr(args, "moment", None):
        one = pipe.run_moment(args.moment, dry_run=args.dry_run)
        results = [one] if one else []
    elif at:
        video_id, seconds = at.rsplit(":", 1)
        one = pipe.run_at(video_id, float(seconds), dry_run=args.dry_run,
                          revisit_reason=getattr(args, "revisit_reason", None),
                          workflow="short_only" if short_only else "full_pair")
        results = [one] if one else []
    elif args.case:
        one = pipe.run_case(args.case, dry_run=args.dry_run,
                            revisit_reason=getattr(args, "revisit_reason", None),
                            workflow="short_only" if short_only else "full_pair")
        results = [one] if one else []
    else:
        results = pipe.run_daily(limit=args.limit, dry_run=args.dry_run)
    if not args.dry_run:
        pipe.cleanup()
    pipe.close()

    if not results:
        print("\nno clips produced this run")
        return 0 if args.dry_run or not (args.case or at or getattr(args, "moment", None)) else 1

    if getattr(args, "receipt", None):
        receipt = Path(args.receipt).resolve()
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps({"requested": args.case or at, "results": [
            {"case_key": r.get("case_key"), "review_dir": str(Path(r["review_dir"]).resolve())}
            for r in results]}, indent=2), encoding="utf-8")
    print(f"\n{len(results)} review bundle(s) produced:")
    for r in results:
        print(f"  {r['review_dir']}")
        if r.get("longform"):
            print(f"    long-form: {r['longform']['title']}")
        if r["short"]:
            print(f"    short:     {r['short']['title']}")
    if pipe.cfg.get("autonomy.mode") == "manual":
        print("\nautonomy.mode=manual — review the folders above before any release")
        if not short_only:
            print("  boyd approve <case_key> --concept A|B|C   (case_key is in manifest.json)")
    return 0


def cmd_repair_short(args: argparse.Namespace) -> int:
    from .short_repair import repair
    pipe = Pipeline()
    setup_logging(pipe.cfg, args.verbose)
    try:
        result = repair(pipe, Path(args.dir), args.reason, args.break_at, args.offer)
        print(f"Short repair candidate: {result['review_dir']}\nPrevious cut and packaging preserved; review before release.")
        return 0
    except (OSError, ValueError, KeyError, case_lock.CaseBusyError) as exc:
        print(f"Short repair stopped: {exc}")
        return 1
    finally:
        pipe.close()


def cmd_docket(args: argparse.Namespace) -> int:
    """Who is scheduled in front of Boyd, before it airs."""
    from datetime import date, timedelta
    from . import records

    start = date.today()
    try:
        rows = records.hearings(start, start + timedelta(days=args.days))
    except records.CaptchaWall as exc:
        # Since 2026-09-29 a person has to pass the county's check in a browser;
        # the docket pulled that way is saved under data/docket/. Use the newest.
        saved = sorted((Path(__file__).resolve().parents[2] / "data" / "docket").glob("*.json"))
        if not saved:
            print(f"docket unavailable: {exc}\n"
                  "Open https://portal-txbexar.tylertech.cloud/Portal/ in a browser -> Search Hearings -> "
                  "Judicial Officer: Boyd, Stephanie to see it by hand.")
            return 2
        snap = json.loads(saved[-1].read_text(encoding="utf-8"))
        print(f"live portal is behind a CAPTCHA - showing the copy pulled {snap.get('pulled')} "
              f"({snap.get('from')} to {snap.get('to')}, {saved[-1].name})")
        rows = snap["hearings"]
    if not rows:
        print("no hearings found — re-scrape the judicial officer id "
              "(see records.JUDGE_BOYD_ID)")
        return 1

    by_day: dict[str, list[dict]] = {}
    for r in rows:
        by_day.setdefault(r["hearing_date"] or "?", []).append(r)

    for day in sorted(by_day, key=lambda d: (len(d), d)):
        print(f"\n{day}  ({len(by_day[day])} hearings)")
        for r in by_day[day][: args.limit]:
            print(f"  {str(r['hearing_time']):>8}  {str(r['hearing_type'])[:26]:26s} "
                  f"{str(r['defendant'])[:28]:28s} {r['case_number']}")
    print(f"\n{len(rows)} hearings total")
    return 0


def cmd_who(args: argparse.Namespace) -> int:
    """Jail record for a name. Candidates, not an identification."""
    from . import records

    res = records.custody_status(args.name)
    print(f"{res['total_hits']} raw hits, {len(res['people'])} distinct SO numbers\n")
    for p in res["people"][: args.limit]:
        status = "IN CUSTODY" if p["in_custody"] else "released"
        print(f"  SO {p['so_number']:>8}  {p['booking_count']:>3} bookings  "
              f"{status:10s}  {str(p['name'])[:32]:32s} "
              f"{p['first_booking']}..{p['latest_booking']}")
        for c in p["latest_charges"][:3]:
            print(f"        {c[:70]}")
    print("\nNames are not identities — confirm SONumber before asserting "
          "anything on camera.")
    return 0


def cmd_archive(args: argparse.Namespace) -> int:
    """Snapshot the county's 7-day jail activity window before it expires."""
    from . import records

    out = Path(args.out or "data/jail-activity")
    res = records.archive_jail_activity(out, days_back=args.days_back)
    print(f"archived {res['saved']} new file(s), {res['skipped']} already held, "
          f"{res['missing']} unavailable -> {out}")
    if res["missing"]:
        print("  (missing days are normal at the edges of the 7-day window)")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    case = store.get_case(args.case_key)
    if case is None:
        print(f"unknown case: {args.case_key}")
        return 1

    conn = store._conn  # noqa: SLF001 -- narrow read, no public accessor needed
    clips = {
        row["kind"]: dict(row)
        for row in conn.execute("SELECT * FROM clips WHERE case_key = ?", (args.case_key,))
    }
    if not clips:
        print("approval refused: no rendered clips found for this case")
        store.close()
        return 1

    longform = clips.get("longform")
    short = clips.get("short")
    if not longform or not short:
        print("approval refused: bundle requires both long-form and Short")
        store.close()
        return 1

    manifest_path = Path(longform["file_path"]).resolve().parent / "manifest.json"
    try:
        # The case-file package's A (the moment) is its headline pair
        # (tools/package_case.py); B and C are the other two angles.
        concept = args.concept or "A"
        evidence = readiness.approve_manifest(manifest_path, concept)
    except (readiness.ReadinessError, OSError, ValueError) as exc:
        print(f"approval refused: {exc}")
        store.close()
        return 1
    store.record_decision(
        args.case_key,
        "approved",
        args.reason or "",
        artifact_hash=evidence["bundle_hash"],
    )
    store.set_clip_title(longform["clip_id"], evidence["title"])
    longform["title"] = evidence["title"]

    if cfg.get("autonomy.mode") == "manual":
        print(
            f"approval recorded for exact bundle {evidence['bundle_hash'][:12]} "
            f"with packaging concept {concept}. autonomy.mode=manual, so nothing was published."
        )
        print("Publishing remains separately gated by mode, credentials, and YouTube API audit status.")
        store.close()
        return 0

    report = publish_pair(
        cfg, store,
        longform=longform,
        short=short,
        context={"hook_line": case.get("hook_quote", "")},
    )
    print(json.dumps(report, indent=2, default=str))
    store.close()
    return 0 if report.get("complete") else 1


def _thumbs_manifest(args: argparse.Namespace) -> Path:
    """--manifest PATH, or the review folder of --case KEY (via its rendered clips)."""
    if getattr(args, "manifest", None):
        return Path(args.manifest).resolve()
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    try:
        rows = store._conn.execute(  # noqa: SLF001 -- narrow read, as cmd_approve does
            "SELECT file_path FROM clips WHERE case_key = ?", (args.case,)).fetchall()
    finally:
        store.close()
    for row in rows:
        manifest = Path(row["file_path"]).resolve().parent / "manifest.json"
        if manifest.is_file():
            return manifest
    raise FileNotFoundError(f"no review manifest found for case {args.case}; pass --manifest PATH")


@case_lock.command("review_dir")
def cmd_package(args: argparse.Namespace) -> int:
    """boyd package DIR: case file + concepts + frames (free); --approve generates A/B/C."""
    import importlib.util
    from .config import ROOT
    spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    review = Path(args.review_dir).resolve()
    if not review.is_dir():
        print(f"no review folder {review}")
        return 2
    if args.redo or not (mod._package_dir(review) / "concepts.json").is_file():
        mod.casefile(review)
    mod.prepare(review)
    if args.approve:
        mod.generate(review, [x.strip().upper() for x in args.only.split(",") if x.strip()])
        manifest = review / "manifest.json"
        if manifest.is_file():
            # PACKAGING/UPLOAD.txt and the Desktop copies now point at the new
            # images (the case-file route is the posting gate, Nathan 2026-09-29).
            pipe = Pipeline()
            try:
                pipe.refresh_review_package(manifest)
            finally:
                pipe.close()
            print(f'Look at A/B/C full size and at phone size, then: boyd thumbs --manifest "{manifest}" --reviewed')
    else:
        print("no images generated; add --approve to spend image credits on A/B/C")
    return 0


@case_lock.command("dir")
def cmd_house(args: argparse.Namespace) -> int:
    """boyd house DIR --stage prep|plan|check|render|all: the house-style long-form (spec/HOUSE_EDIT.md).

    DIR is the review, package or house folder; the house folder is <date>_<vid>_<start>_house beside it.
    "all" is prep + plan and then stops on purpose: a person reads PLAN_REVIEW.txt (the cut, the overlays and
    every caption line) before anything renders. A reviewed or edited plan is never re-planned without --replan.
    "render" re-checks the plan first (blockers stop it) and checks the disk before the paid intro step. Each tool
    runs as its own process; the first non-zero exit stops the command with that step named."""
    from . import house
    given = Path(args.dir).resolve()
    if house.owner_hold(given):
        print("boyd house: Nathan HOLD; case excluded until he asks to resume")
        return 2
    try:
        hdir = house.house_dir(given)
    except ValueError as exc:
        print(f"boyd house: {exc}")
        return 2
    out = args.out or house.DEFAULT_OUT
    if Path(out).name != out or not out.lower().endswith(".mp4"):
        print(f"boyd house: --out is a file name ending in .mp4, written into {hdir} (got {out!r})")
        return 2
    plan = hdir / house.PLAN_NAME
    replan = getattr(args, "replan", False)
    if getattr(args, "resume", False) and not replan and args.stage in ("plan", "all") and house.plan_current(hdir):
        print(f"Reused completed house prep and plan: {plan} (input fingerprints match). NOT rendered.")
        return 0
    if args.stage in ("plan", "all") and not replan:
        kept = house.reviewed_plan(hdir)
        if kept:                                      # the review stop is the point: never plan over it silently
            print(f"boyd house: {plan} exists and was reviewed ({kept}); NOT re-planned. Re-check it with\n"
                  f"  boyd house \"{hdir}\" --stage check\nor replace it (a backup is kept) with --replan.")
            return house.PLAN_KEPT_RC
    try:
        if args.stage in ("prep", "all"):
            if not given.is_dir():
                print(f"boyd house: no folder {given}")
                return 2
            house.run_step("prep", house.prep_cmd(given))
        if args.stage in ("plan", "all"):
            if not hdir.is_dir():
                print(f"boyd house: no house folder {hdir}; run --stage prep first")
                return 2
            house.run_step("plan", house.plan_cmd(hdir, replan))
            house.save_plan_receipt(hdir)
        if args.stage == "all":
            print(f"\nPlanned, NOT rendered. Read {hdir / house.REVIEW_NAME} (story beats, overlays, every caption "
                  f"line) and fix {plan.name} if needed, then:\n  boyd house \"{hdir}\" --stage render")
            return 0
        if args.stage == "check":
            if not plan.is_file():
                print(f"boyd house: no {plan}; run --stage plan first")
                return 2
            house.run_step("check", house.check_cmd(hdir))
            print(f"\nNo blockers. {hdir / house.REVIEW_NAME} rewritten for the plan as it is now.")
            return 0
        if args.stage == "watch":                     # the watch-back alone, on the last render
            rec = hdir / "RENDER.json"
            try:
                last = Path(json.loads(rec.read_text(encoding="utf-8"))["final"]) if rec.is_file() else None
            except (OSError, ValueError, KeyError):
                last = None
            video = last if last is not None and last.name == out else hdir / out
            try:
                house.run_step("watch", house.watch_cmd(hdir, video))
            except house.HouseStepError as wexc:
                if wexc.returncode == house.WATCH_NOT_REVIEWED_RC:
                    print(f"\nCandidate exists; editorial review remains pending - {hdir / house.WATCH_NAME / 'WATCH.txt'}")
                    return house.WATCH_NOT_REVIEWED_RC
                if wexc.returncode != house.WATCH_REVISE_RC:
                    raise
                print(f"\nWatch-back: REVISE - {hdir / house.WATCH_NAME / 'WATCH.txt'}")
                return house.WATCH_REVISE_RC
            print(f"\nWatch-back: SHIP - {hdir / house.WATCH_NAME / 'WATCH.txt'}")
            return 0
        if args.stage == "render":
            if not plan.is_file():
                print(f"boyd house: no {plan}; run --stage plan (and read {house.REVIEW_NAME}) first")
                return 2
            workdir = getattr(args, "workdir", None)
            try:
                wdir = house.sync_workdir(hdir, workdir) if workdir else hdir
            except (OSError, RuntimeError) as exc:
                print(f"boyd house render: {exc}")
                return 2
            def render_once(approve_voice: bool) -> Path | None:
                for step, cmd in house.render_cmds(hdir, out, wdir, approve_voice):
                    house.run_step(step, cmd)
                fin = wdir / out
                if not fin.is_file():
                    print(f"boyd house render: the chain exited 0 but {fin} is missing")
                    return None
                if wdir != hdir:
                    house.sync_back(wdir, hdir, fin)
                else:                                 # a render in place: an older work-folder pointer is stale
                    (hdir / "RENDER.json").unlink(missing_ok=True)
                return fin

            def watch(fin: Path) -> int:
                """The watch-back (tools/house_watch.py): 0 ship, WATCH_REVISE_RC revise; a failure to watch is
                reported and treated as 'not watched', never as a pass."""
                try:
                    house.run_step("watch", house.watch_cmd(hdir, fin))
                    return 0
                except house.HouseStepError as wexc:
                    if wexc.returncode == house.WATCH_NOT_REVIEWED_RC:
                        return house.WATCH_NOT_REVIEWED_RC
                    if wexc.returncode == house.WATCH_REVISE_RC:
                        return house.WATCH_REVISE_RC
                    print(f"boyd house render: the watch-back could not run ({wexc}); the video is NOT watched")
                    return 1

            final = render_once(getattr(args, "approve_voice", False))
            if final is None:
                return 1
            watched = None
            if not getattr(args, "no_watch", False):
                # Nathan 2026-10-03: "be the pro editer" - the finished video is watched as a viewer, and when it
                # needs another edit the plan is revised once from those notes and rendered again.
                watched = watch(final)
                kept = house.reviewed_plan(hdir) if watched == house.WATCH_REVISE_RC else None
                try:
                    revised = json.loads(plan.read_text(encoding="utf-8")).get("watch_revision")
                except (OSError, ValueError):
                    revised = None
                if watched == house.WATCH_REVISE_RC and revised:
                    print(f"\nWatch-back: REVISE - {hdir / house.WATCH_NAME / 'WATCH.txt'}. This plan is already "
                          "its one watch-back revision; the notes are for you, not applied again.")
                elif kept:                              # a person's edits are never re-planned over automatically
                    print(f"\nWatch-back: REVISE - {hdir / house.WATCH_NAME / 'WATCH.txt'}. The plan was reviewed "
                          f"by a person ({kept}), so its notes are NOT applied automatically: read them, edit "
                          f"{plan.name}, render again.")
                elif watched == house.WATCH_REVISE_RC and not getattr(args, "no_revise", False):
                    try:
                        v1 = house.keep_first_cut(final, hdir)
                    except OSError as exc:
                        print(f"boyd house render: could not keep the first cut ({exc}); not revised. "
                              f"Notes: {hdir / house.WATCH_NAME / 'WATCH.txt'}")
                        return 1
                    print(f"\nWatch-back: REVISE ({hdir / (house.WATCH_NAME + '_v1') / 'WATCH.txt'}). First cut kept "
                          f"as {v1}. Revising the plan once and rendering again.")
                    house.run_step("revise", house.revise_cmd(hdir))
                    if workdir:
                        try:
                            wdir = house.sync_workdir(hdir, workdir)
                        except (OSError, RuntimeError) as exc:
                            print(f"boyd house render: {exc} (the revised plan is written; first cut: {v1})")
                            return 2
                    # a revised intro is a NEW narration: never paid for under the first render's approval
                    final = render_once(False)
                    if final is None:
                        return 1
                    watched = watch(final)
                    print(f"\nRevised cut watched: {'SHIP' if watched == 0 else 'still has notes' if watched == house.WATCH_REVISE_RC else 'NOT watched'}"
                          f" - {hdir / house.WATCH_NAME / 'WATCH.txt'} (first cut: {v1})")
                elif watched == house.WATCH_REVISE_RC:
                    print(f"\nWatch-back: REVISE - {hdir / house.WATCH_NAME / 'WATCH.txt'} (--no-revise: not re-made)")
                elif watched == 0:
                    print(f"\nWatch-back: SHIP - {hdir / house.WATCH_NAME / 'WATCH.txt'}")
                elif watched == house.WATCH_NOT_REVIEWED_RC:
                    print(f"\nCandidate rendered; editorial review remains pending - {hdir / house.WATCH_NAME / 'WATCH.txt'}")
            st = house.media_stats(final)

            def num(v, fmt):
                return "?" if v is None else format(v, fmt)
            print(f"\n{final}\n  duration {num(st['duration_s'], '.1f')} s | loudness "
                  f"{num(st['integrated_lufs'], '.1f')} LUFS integrated, LRA {num(st['lra_lu'], '.1f')} LU, "
                  f"true peak {num(st['true_peak_dbtp'], '.1f')} dBTP")
            lcfg = load_config()
            note = house.length_note(st["duration_s"], float(lcfg.get("output.longform.min_duration_s", 480)),
                                     float(lcfg.get("output.longform.max_duration_s", 1200)))
            if note:
                print(note)
            if watched == 1:                          # a render nobody watched is not a finished video
                print("Rendered, but the watch-back did NOT run - watch it: boyd house DIR --stage watch")
                return 1
            if watched == house.WATCH_NOT_REVIEWED_RC:
                return house.WATCH_NOT_REVIEWED_RC
    except house.HouseStepError as exc:
        print(f"boyd house {args.stage}: {exc}")
        if house.is_plan_blockers(exc) or (exc.step == "check" and exc.returncode == house.PLAN_BLOCKERS_RC):
            print(f"BLOCKERS remain in the plan - they are listed at the top of {hdir / house.REVIEW_NAME}. "
                  f"Fix them in {plan.name}, then:\n  boyd house \"{hdir}\" --stage render")
            return house.PLAN_BLOCKERS_RC
        if house.is_plan_kept(exc):
            print(f"{plan} was reviewed or edited by a person; not re-planned (pass --replan to replace it)")
            return house.PLAN_KEPT_RC
        if exc.step in ("intro", "opening") and exc.returncode == house.VOICE_RC:
            print("The intro narration has to be generated (ElevenLabs credits; the character count is printed "
                  f"above). Once that spend is approved:\n  boyd house \"{hdir}\" --stage render --approve-voice"
                  + (f" --workdir \"{args.workdir}\"" if getattr(args, "workdir", None) else ""))
            return house.VOICE_RC
        if exc.step == "preflight":
            print("Not enough disk for the render there (see the disk line above). Render in a work folder on a "
                  f"bigger drive:\n  boyd house \"{hdir}\" --stage render --workdir \"D:/Boyd Clips/house_work\"")
            return 1
        refusal = house.prep_refusal(hdir) if exc.step == "prep" and exc.returncode == 2 else None
        if refusal:
            print(f"house_prep refused this case (nothing is guessed): {refusal}")
        return 1
    return 0


def cmd_thumbs(args: argparse.Namespace) -> int:
    """The Short cover: status (free), --approve (spends), --reviewed (records Nathan's look,
    also of the case-file A/B/C). Long-form A/B/C are generated by `boyd package DIR --approve`."""
    from . import cover_gen
    if not (args.case or args.manifest):
        print("choose one: boyd thumbs --case CASE_KEY  or  --manifest PATH")
        return 2
    try:
        manifest = _thumbs_manifest(args)
        if args.approve:
            s = cover_gen.configured_settings()
            runner = cover_gen.make_runner(s)
            max_images = int(args.max_images or s["max_images_per_approval"])
            only = [part.strip() for part in (args.only or "").split(",") if part.strip()] or None
            print(f"generating with {runner.model}, at most {max_images} image(s) -> {manifest.parent}")
            summary = cover_gen.approve_and_generate(manifest, runner, max_images=max_images, only=only, s=s)
            print(json.dumps({k: summary[k] for k in ("steps", "images_generated_total", "model_calls_used",
                                                      "qc_failures", "review_sheet")}, indent=2))
            # The Desktop copies still hold the PENDING note and no images until redelivered.
            pipe = Pipeline()
            try:
                copy = pipe.refresh_review_package(manifest)
            finally:
                pipe.close()
            print(f"review package refreshed -> {copy['today_destination']}"
                  + (f" (copy errors: {copy['errors'] + copy['today_errors']})"
                     if copy["errors"] or copy["today_errors"] else ""))
            print("Look at them full size and at phone size, then: "
                  f'boyd thumbs --manifest "{manifest}" --reviewed')
            return 0
        if args.reviewed:
            # The case-file package's A/B/C (what approval and publish use for the
            # long-form) and the Short cover (cover_gen) are both recorded here.
            done: list[str] = []
            if readiness.case_package_block(json.loads(manifest.read_text(encoding="utf-8"))):
                package = readiness.record_case_package_review(manifest, reviewer=args.reviewer)
                done.append(f"case-file {', '.join(package['items'])} ({package['reviewed_at']})")
            try:
                review = cover_gen.record_review(manifest, reviewer=args.reviewer,
                                                 accept_qc_failures=args.accept_qc_failures)
                done.append(f"{', '.join(review['items'])} ({review['reviewed_at']})")
            except cover_gen.CoverGenError as exc:
                if not done:
                    raise
                print(f"cover not reviewed: {exc}")
            print("visual review recorded for " + "; ".join(done))
            return 0
        print(json.dumps(cover_gen.status(manifest), indent=2, ensure_ascii=False))
        return 0
    except (cover_gen.CoverGenError, FileNotFoundError, readiness.ReadinessError) as exc:
        print(f"thumbs refused: {exc}", file=sys.stderr)
        return 1


def cmd_release_check(args: argparse.Namespace) -> int:
    try:
        result = readiness.check_manual_release(Path(args.packet))
    except readiness.ReadinessError as exc:
        print(f"Release check failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_reject(args: argparse.Namespace) -> int:
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    store.record_decision(
        args.case_key, "rejected", args.reason or "", safety_related=args.safety
    )
    # Story-level memory (2026-09-17): a rejection belongs to the STORY, and its
    # editorial status is a different field from "the file decodes". `--short`
    # marks the Short cut itself, which is what blocks it from moving toward
    # publishing; the reason is kept verbatim against the story.
    from .stories import StoryLedger
    ledger = StoryLedger(store.conn)
    case = store.get_case(args.case_key)
    story_id = None
    if case is not None:
        video_id, _, start = args.case_key.rpartition(":")
        story_id = ledger.resolve(video_id, float(start or 0), case.get("end_s"),
                                  case.get("cause_number"), case.get("defendant_name"))
        ledger.add_feedback(
            story_id, "short_editorial" if args.short else "package_verdict",
            (args.reason or "rejected"), source="operator (boyd reject)",
            quote=(args.reason or ""), status="REJECTED")
        ledger.add_decision(
            story_id, "SHORT_REJECTED_BY_USER" if args.short else "PACKAGE_REJECTED",
            reason=(args.reason or ""), source="operator (boyd reject)",
            quote=(args.reason or ""))
        ledger.upsert_story(story_id, selection_eligible=False,
                            review_state=("NEEDS_USER_REEDIT" if args.short else "REJECTED"),
                            ineligible_reason=(args.reason or "rejected"))
    # Current revisions end in _short_only / _short_only_repair_<id>. The old
    # suffix-only glob recorded rejection in the ledger but missed their files.
    suffix = args.case_key.replace(':', '_')
    for directory in sorted((cfg.path("paths.out") / "review").glob(f"*_{suffix}*")):
        manifest_path = directory / "manifest.json"
        if not manifest_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        saved_case = (manifest.get("case") or {}).get("case_key") or manifest.get("case_key")
        if saved_case and saved_case != args.case_key:
            continue
        if not saved_case and not re.search(rf"_{re.escape(suffix)}(?:_|$)", directory.name):
            continue
        record = (manifest.get("outputs") or {}).get("short") if args.short else None
        if record is not None:
            record["editorial_status"] = "NEEDS_USER_REEDIT"
            record["editorial_note"] = args.reason or "rejected by the user"
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
            print(f"  marked the Short in {manifest_path.parent.name} NEEDS_USER_REEDIT")
        elif not args.short:
            manifest["status"] = "rejected"
            manifest["review_required"] = True
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
    print(f"rejected {args.case_key}" + (" (safety-related)" if args.safety else "")
          + (" (Short cut)" if args.short else "")
          + (f" — story {story_id}" if story_id else ""))
    store.close()
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    r = store.reliability()

    print("reliability ledger\n" + "=" * 50)
    print(f"  decisions recorded    {r['total_decisions']}")
    print(f"  approved              {r['approved']}")
    print(f"  approval rate         {r['approval_rate'] if r['approval_rate'] is not None else '--'}")
    print(f"  consecutive approvals {r['consecutive_approvals']}")
    print(f"  safety rejects        {r['safety_rejects']}")

    gate = cfg.require("autonomy.promotion_gate")
    ready, why = store.promotion_ready(
        gate["min_consecutive_approvals"], gate["max_safety_rejects"]
    )
    print("\nautonomy\n" + "=" * 50)
    print(f"  current mode          {cfg.get('autonomy.mode')}")
    print(f"  promotion to 'auto'   {'READY' if ready else 'not yet'} — {why}")
    if ready and cfg.get("autonomy.mode") != "auto":
        print("\n  To promote: set autonomy.mode: auto in config/pipeline.yaml")
    store.close()
    return 0


def cmd_bank(args: argparse.Namespace) -> int:
    if args.restamp:
        pipe = Pipeline()
        print(f"re-stamped {pipe.restamp_bangers()} hearing row(s) from bangers.json")
        pipe.close()
    from .prior_work import PriorWork
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    prior = PriorWork(store.conn, cfg.path("paths.out") / "review")
    rows = store.banked_cases(args.limit, prior)
    if not rows:
        print("bank is empty")
    for row in rows:
        short = (f"short {row['short_s']:4.0f}s" if row["short_viable"] else "short   ? ")
        print(f"  {row['case_key']:28s} banger {row['banger_score']:2d}  {short}  "
              f"{row['end_s'] - row['start_s']:5.0f}s  "
              f"{(row['defendant'] or '?')[:24]:24s} {row['proceeding_type']}")
    held = []
    for r in store.conn.execute("SELECT * FROM cases WHERE safety_pass = 1 AND payload LIKE '%\"no Short: %'"):
        case = json.loads(r["payload"])
        if not case.get("superseded_by") and not prior.block(r["video_id"], r["start_s"], r["end_s"],
                                                             r["cause_number"]):
            held.append((r["case_key"], case.get("ineligible_reason", "")))
    if held:
        print(f"\n  {len(held)} hearing(s) with a banger left out - no Short can be cut:")
        for key, why in held[:args.limit]:
            print(f"    {key:28s} {why}")
    store.close()
    return 0


def cmd_buzz(args: argparse.Namespace) -> int:
    """Is anyone already talking about a banked hearing? Grok searches news
    and X for each case in the bank (advisory: it re-orders nothing).
    Writes out/grok_buzz/<date>.json."""
    from datetime import date
    from . import grok
    from .prior_work import PriorWork
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    prior = PriorWork(store.conn, cfg.path("paths.out") / "review")
    rows = store.banked_cases(args.limit, prior)
    if not rows:
        print("bank is empty")
        store.close()
        return 0
    hearings = []
    for row in rows:
        case = json.loads(row["payload"])
        docket = store.get_docket_row(row["video_id"])
        hearings.append({"case_key": row["case_key"], "defendant": row["defendant"] or case.get("defendant_name"),
                         "cause_number": row["cause_number"], "proceeding_type": row["proceeding_type"],
                         "docket_date": docket["docket_date"] if docket else None,
                         "summary": case.get("summary", "")})
    store.close()
    today = date.today().isoformat()
    print(f"asking Grok about {len(hearings)} banked hearing(s) - takes a few minutes")
    try:
        result = grok.case_buzz(hearings, today)
    except grok.GrokError as exc:
        print(f"grok failed: {exc}")
        return 1
    out = cfg.path("paths.out") / "grok_buzz" / f"{today}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"version": grok.BUZZ_VERSION, "date": today, "hearings": hearings,
                               **result}, ensure_ascii=False, indent=2), encoding="utf-8")
    rank = {"national": 0, "local": 1, "none": 2}
    heat = {"high": 0, "low": 1, "none": 2}
    known = {h["case_key"] for h in hearings}
    for c in sorted(result.get("cases", []), key=lambda c: (rank.get(c["coverage"], 3), heat.get(c["x_buzz"], 3))):
        flag = "" if c["case_key"] in known else "  (unknown key - ignored)"
        print(f"\n  {c['case_key']:28s} news {c['coverage']:8s} X {c['x_buzz']:4s}{flag}")
        # dead links are dropped from the report (kept in the JSON): Grok invents them
        shown = [h for h in c.get("headlines", []) if h.get("link") != "dead"]
        for h in shown[:3]:
            tag = "" if h.get("link") == "ok" else "  [could not open - check by hand]"
            print(f"      {h['outlet']} {h['date']}: {h['headline']}{tag}\n        {h['url']}")
        if c.get("dead_links"):
            print(f"      {c['dead_links']} link(s) Grok gave are dead - dropped")
        if c.get("headlines") and not c.get("verified"):
            print("      UNVERIFIED: no link opened - treat this coverage as unconfirmed")
        if c.get("note"):
            print(f"      note: {c['note']}")
    mentions = result.get("judge_mentions", [])
    live = [m for m in mentions if m.get("link") != "dead"]
    if mentions:
        print("\n  Judge Boyd / 187th in the last 14 days:")
        for m in live[:8]:
            tag = "" if m.get("link") == "ok" else "  [could not open - check by hand]"
            print(f"    {m['summary']}{tag}\n      {m['url']}")
        if len(live) < len(mentions):
            print(f"    {len(mentions) - len(live)} mention(s) dropped: link dead")
    print(f"\nsaved {out}  (Grok invents links and stories - only [ok] links were opened)")
    return 0


def cmd_repeats(args: argparse.Namespace) -> int:
    """Defendants who appear across two or more dockets.

    The measured 1.36x format on the niche's #1 channel, buildable entirely
    from material already scored and on disk. See src/boydclips/repeats.py for
    the measurement and config analysis.repeat_defendant for the gate.
    """
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    rc = dict(cfg.get("analysis.repeat_defendant", {}) or {})
    if args.all:
        rc = {**rc, "enabled": True, "min_best_score": 0.0,
              "require_all_safety_pass": False}
    eps = qualifying(store.conn, rc) if not args.all else [
        e for e in find_episodes(store.conn) if e.dockets >= 2]
    if not eps:
        print("no repeat defendants found"
              + ("" if rc.get("enabled", False)
                 else "  (analysis.repeat_defendant.enabled is false)"))
        store.close()
        return 0
    total = sum(e.total_s for e in eps) / 60
    print(f"{len(eps)} repeat defendants — {total:.0f} min of scored material\n")
    for e in eps[: args.limit]:
        flag = "" if e.all_safe else "  [!] a hearing failed safety"
        print(f"  {e.defendant[:26]:28s} {len(e.hearings)}x across "
              f"{e.dockets} dockets   best {e.best_score:5.1f}   "
              f"{e.total_s/60:5.1f} min{flag}")
        if args.verbose:
            for h in e.hearings:
                print(f"        {h['case_key']:26s} score {h['total_score'] or 0:5.1f}  "
                      f"{(h['proceeding_type'] or '?')[:34]}")
    store.close()
    return 0


def cmd_oncamera(args: argparse.Namespace) -> int:
    """Sample a few frames and report whether anyone is actually on camera.

    The rubric reads a transcript and cannot see an empty tile, so a contested
    sentencing full of lawyers and witnesses can score 90 while the feed is a
    black Zoom name card. This costs about 6 x 0.5s of video and answers that
    before anything is downloaded. See src/boydclips/oncamera.py.
    """
    cfg = load_config()
    store = Store(cfg.path("paths.state_db"))
    case = store.get_case(args.case_key)
    store.close()
    if not case:
        print(f"no such case: {args.case_key}")
        return 1
    out = cfg.path("paths.out") / "oncam" / args.case_key.replace(":", "_")
    frames = sorted(out.glob("f*.png")) if not args.refresh else []
    if len(frames) < 2:
        frames = sample_frames(case["video_id"], case["start_s"],
                               case["end_s"], n=args.frames, out_dir=out)
    if len(frames) < 2:
        print("could not sample frames — is the stream still public?")
        return 1
    v = analyse(frames, detect_layout(frames))
    for t in v.tiles:
        print(f"  {t.name:6} detail {t.detail:8.1f}  black {t.dark:5.2f}  "
              f"faces {t.faces}   {'LIVE' if t.live else 'DEAD'}")
    print(f"\n{args.case_key}  {case.get('defendant') or '?'}")
    print(f"  {'USABLE' if v.usable else 'NOT USABLE'} — {v.reason}")
    print(f"  frames in {out}")
    return 0 if v.usable else 2


def cmd_moments(args: argparse.Namespace) -> int:
    """Rank every cached transcript for the moments Judge Boyd goes off.

    The product is a MOMENT, not a case — see src/boydclips/moments.py for the
    two dead ends that preceded this and why frequency mining cannot find a
    riff. Pure text: no model, no network, no video.
    """
    import textwrap
    cfg = load_config()
    work = cfg.path("paths.work")
    files = sorted(work.glob("*/*.transcript.json"))
    if args.video:
        files = [f for f in files if args.video in f.name]
    if not files:
        print(f"no cached transcripts under {work}")
        return 1

    loaded, texts = [], []
    for f in files:
        try:
            t = Transcript.from_json(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        turns = _moments.judicial_turns(t)
        if turns:
            loaded.append(t)
            texts.extend(txt for _a, _b, txt in turns)
    if not texts:
        print(f"{len(files)} transcripts read, no judge riffs found")
        return 0

    idf = _moments.build_idf(texts)
    found: list = []
    for t in loaded:
        found.extend(_moments.scan(t, idf))
    found.sort(key=lambda m: -m.score)
    print(f"{len(files)} transcripts, {len(texts)} riff-length turns, "
          f"{len(found)} moments\n")
    for i, m in enumerate(found[: args.top], 1):
        print(f"{i:>3}. {m.score:6.1f}  {m.words:>4}w  {m.video_id} @{m.clock}"
              + (f"   {', '.join(m.labels[:4])}" if m.labels else ""))
        print(f"     {m.url}")
        print(textwrap.fill(m.text[:400], 92, initial_indent="     > ",
                            subsequent_indent="       "))
        print()

    if args.json:
        out = Path(args.json)
        out.write_text(json.dumps([{
            "video_id": m.video_id, "start_s": m.start_s, "end_s": m.end_s,
            "score": m.score, "novelty": m.novelty, "you_rate": m.you_rate,
            "i_rate": m.i_rate, "labels": m.labels, "words": m.words,
            "url": m.url, "text": m.text} for m in found], indent=2),
            encoding="utf-8")
        print(f"wrote {len(found)} moments to {out}")
    return 0


def _root(args: argparse.Namespace) -> Path:
    from .config import ROOT
    return Path(args.root).resolve() if args.root else ROOT


def cmd_bwc(args: argparse.Namespace) -> int:
    import datetime as dt
    from . import bwc_requests
    root = _root(args)
    if args.sent:
        bwc_requests.mark_sent(root, args.sent)
        print(f"marked sent: {args.sent.upper()} (it will not be suggested again)")
        return 0
    out = root / "out" / "bwc_requests" / dt.date.today().isoformat()
    report = bwc_requests.run(root, top=args.top, lookup_limit=args.lookups, out_dir=out)
    print(f"{report['closed_cases_scored']} closed cases scored, {report['eligible']} pass every rule")
    for i, t in enumerate(report["top"], 1):
        a = t["arrest"] or {}
        print(f"  {i}. {t['defendant']} ({t['cause']}) score {t['score']:g}: {', '.join(t['why'])}; "
              f"arrested {a.get('arrest_date')} by {a.get('agency')}")
    print(f"  drafts   {out / 'TOP.md'}")
    return 0 if report["top"] else 1


def cmd_outcomes(args: argparse.Namespace) -> int:
    from . import outcomes
    runner = None
    if not args.no_fetch:
        runner = outcomes._ytdlp_runner(str(load_config().get("source.yt_dlp") or "yt-dlp"))
    result = outcomes.run(_root(args), fetch=not args.no_fetch, since=args.since, runner=runner,
                          limit=args.limit)
    rows = result["rows"]
    traced = sum(1 for r in rows if r.get("review_folder"))
    print(f"{len(rows)} videos, {traced} traced to how they were made, {result['errors']} read errors")
    print(f"  report   {result['report']}")
    print(f"  ledger   {result['ledger']}" + (" (not appended: --no-fetch)" if args.no_fetch else ""))
    print(f"  A/B      {result['packaging_results']}")
    return 0 if not result["errors"] else 1


def cmd_queue(args: argparse.Namespace) -> int:
    from . import post_queue
    q, out = post_queue.run(_root(args))
    print(f"ready {len(q['ready'])}, blocked {len(q['blocked'])}, posted {len(q['posted'])}, "
          f"rejected {len(q['rejected'])} -> {out}")
    for i, r in enumerate(q["ready"][:10], 1):
        print(f"  {i}. {r['folder']}  banger {r.get('banger') or '?'}  rivals {r.get('rivals')}")
    return 0


def cmd_auth(args: argparse.Namespace) -> int:
    cfg = load_config()
    if args.platform == "youtube":
        from .publish import TTT_CHANNEL_ID, YOUTUBE_SCOPES
        if not getattr(args, "confirm_youtube_access", False):
            print(json.dumps({
                "status": "confirmation_required", "requested_scopes": YOUTUBE_SCOPES,
                "expected_channel_id": TTT_CHANNEL_ID,
                "note": "No sign-in started. Before using --confirm-youtube-access, obtain action-time approval for this local app/client and Google's displayed YouTube permissions. Client JSON and tokens stay local.",
            }, indent=2))
            return 2
        try:
            result = YouTubePublisher(cfg).authorize(allow_new_grant=True)
        except Exception as exc:
            # OAuth/library errors can embed request data. Never echo credentials
            # or authorization responses into terminal/chat logs.
            print(json.dumps({"status": "authorization_failed", "error_type": type(exc).__name__,
                "note": "The local connection did not verify the required scope and TTT channel. No credential values are printed."}, indent=2))
            return 1
        print(json.dumps({"status": "authorized_channel_verified",
                          "channel_id": result["channel_id"], "scopes": result["scopes"]}, indent=2))
        return 0
    print(f"no interactive auth flow for {args.platform}")
    return 1


def cmd_cleanup(args: argparse.Namespace) -> int:
    if not args.review:
        if args.dry_run or args.apply:
            print("--dry-run / --apply go with --review (plain `boyd cleanup` ages work/ media only)")
            return 2
        pipe = Pipeline()
        setup_logging(pipe.cfg, args.verbose)
        pipe.cleanup()
        pipe.close()
        return 0
    from . import retention
    from .config import ROOT
    cfg = load_config()
    root = Path(args.root).resolve() if args.root else ROOT
    delivery = cfg.get("retention.delivery_dirs")
    plan = retention.build_plan(
        root,
        delivery_dirs=[Path(p) for p in delivery] if delivery else None,
        attempt_days=args.attempt_days if args.attempt_days is not None else cfg.get("retention.review_attempt_days"),
        intermediate_days=(args.intermediate_days if args.intermediate_days is not None
                           else cfg.get("retention.review_intermediate_days")),
        section_days=cfg.get("retention.section_days"),
        asr_days=cfg.get("retention.asr_days"),
        posted_days=cfg.get("retention.posted_days"),
    )
    print(("APPLY" if args.apply else "DRY RUN (nothing deleted; --apply deletes)") + " - "
          + retention.summary(plan, root, top=args.top, every=args.list))
    if not args.apply:
        return 0
    removed, freed, errors = retention.apply(plan, root)
    print(f"removed {removed} file(s), {freed / 1e9:.2f} GB")
    for e in errors[:20]:
        print(f"  {e}")
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="boyd", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)
    from .release_dispatch import add_release_parser
    add_release_parser(sub)

    sub.add_parser("doctor").set_defaults(func=cmd_doctor)
    sub.add_parser("discover").set_defaults(func=cmd_discover)

    analyze_p = sub.add_parser("analyze", help="score streams into the bank; no download or render")
    analyze_p.add_argument("video_ids", nargs="+", metavar="VIDEO_ID")
    analyze_p.set_defaults(func=cmd_analyze)

    run = sub.add_parser("run")
    run.add_argument("--daily", action="store_true",
                     help="opt in to daily discovery and full-docket scoring; default is one named case")
    run.add_argument("--moment", help="render a judged moment, e.g. zHchVGBX9iA:10721")
    run.add_argument("--dry-run", action="store_true",
                     help="rank stored bank cases only; no discovery, model, download, or render")
    run.add_argument("--limit", type=int, default=None,
                     help="lower the configured daily maximum for this run")
    run.add_argument("--case", default=None, metavar="CASE_KEY",
                     help="render one specific scored case instead of the "
                          "day's top pick (see `boyd bank` for keys)")
    run.add_argument("--at", default=None, metavar="VIDEO_ID:SECONDS",
                     help="analyse that stream if needed, then render the hearing holding that second")
    run.add_argument("--receipt", default=None, metavar="PATH",
                     help="write the exact successful case and review folder for a batch driver")
    run.add_argument("--short-only", action="store_true",
                     help="with --case, render one Short, one cover and a vertical source; skip long-form and A/B/C")
    run.add_argument("--approve-voice", action="store_true",
                     help="authorize voice credits only if this case's chosen opening needs a new narration take")
    run.add_argument("--hook", default=None, metavar="TEXT",
                     help="words of the line the Short must open on (a cold open; loops when it is the ending)")
    run.add_argument("--pick-quote", default=None, metavar="TEXT",
                     help="a queue pick (docs/VIDEO_QUEUE.md) the banger finder scored as having no banger: "
                          "this verbatim line anchors the Short; safety, audio and jury gates still apply")
    run.add_argument("--defendant-x", type=float, default=None, metavar="PX",
                     help="source-pixel x of the defendant's face in the courtroom tile, when counsel "
                          "stands beside them and the speaking measure picks the wrong face")
    run.add_argument("--revisit-reason", default=None, metavar="WHY",
                     help="state why a story the ledger already holds is being "
                          "reopened; without it a finished story is refused")
    run.set_defaults(func=cmd_run)

    docket = sub.add_parser("docket")
    docket.add_argument("--days", type=int, default=14,
                        help="days ahead to look (default 14)")
    docket.add_argument("--limit", type=int, default=100,
                        help="max hearings printed per day")
    docket.set_defaults(func=cmd_docket)

    who = sub.add_parser("who")
    who.add_argument("name", help='defendant name, e.g. "De Hoyos"')
    who.add_argument("--limit", type=int, default=10)
    who.set_defaults(func=cmd_who)

    archive = sub.add_parser("archive")
    archive.add_argument("--out", default=None,
                         help="output dir (default data/jail-activity)")
    archive.add_argument("--days-back", type=int, default=7)
    archive.set_defaults(func=cmd_archive)

    approve = sub.add_parser("approve")
    approve.add_argument("case_key")
    approve.add_argument("--concept", "--thumbnail", dest="concept",
                         choices=("A", "B", "C"), default=None,
                         help="select a reviewed case-file pair (default: A, the moment)")
    approve.add_argument("--reason", default="")
    approve.set_defaults(func=cmd_approve)

    thumbs = sub.add_parser(
        "thumbs", help="Short cover: status, --approve (spends image credits), --reviewed (also the case-file A/B/C)")
    thumbs.add_argument("--case", default=None, metavar="CASE_KEY")
    thumbs.add_argument("--manifest", default=None, metavar="PATH",
                        help="the review folder's manifest.json (instead of --case)")
    thumbs.add_argument("--approve", action="store_true",
                        help="Nathan's go-ahead: generate the PENDING Short cover (spends image credits)")
    thumbs.add_argument("--max-images", dest="max_images", type=int, default=None,
                        help="cap for this approval (default packaging.thumbnail.generate.max_images_per_approval)")
    thumbs.add_argument("--only", default=None,
                        help="cover (the only step; long-form A/B/C: boyd package DIR --approve)")
    thumbs.add_argument("--reviewed", action="store_true",
                        help="record Nathan's full-size and phone-size review of the generated images")
    thumbs.add_argument("--reviewer", default="Nathan")
    thumbs.add_argument("--accept-qc-failures", dest="accept_qc_failures", action="store_true",
                        help="with --reviewed: record the review even though automated QC flagged something")
    thumbs.set_defaults(func=cmd_thumbs)

    package = sub.add_parser(
        "package", help="title + thumbnails by the case-file method (spec section 5); --approve spends image credits")
    package.add_argument("review_dir", help="the case's review folder (out/review/<date>_<vid>_<start>[_short_only])")
    package.add_argument("--approve", action="store_true",
                         help="Nathan's go-ahead: generate A (the moment), B (before/after), C (the fact)")
    package.add_argument("--only", default="", help="with --approve: comma list of A,B,C")
    package.add_argument("--redo", action="store_true", help="rebuild the case file and concepts first")
    package.set_defaults(func=cmd_package)

    repair = sub.add_parser("repair-short", help="correct one saved Short; preserve the selected case and packaging")
    repair.add_argument("dir", help="existing Short review folder")
    repair.add_argument("--reason", required=True, help="the exact correction requested")
    repair.add_argument("--break-at", type=float, action="append", default=[], metavar="SOURCE_S",
                        help="a surgical cut point: the word ending nearest this source second ends its line")
    repair.add_argument("--offer", type=float, action="append", default=[], metavar="SOURCE_S",
                        help="the line at this source second always reaches the editor")
    repair.set_defaults(func=cmd_repair_short)

    house_p = sub.add_parser(
        "house", help="house-style long-form (spec/HOUSE_EDIT.md): prep, plan, then render after the plan review")
    house_p.add_argument("dir", help="the case's review, package or house folder "
                                     "(house folder: out/review/<date>_<vid>_<start>_house)")
    house_p.add_argument("--stage", choices=("prep", "plan", "check", "render", "watch", "all"), default="all",
                         help="all = prep + plan, then stop for the PLAN_REVIEW.txt read (default); check = re-check "
                              "an edited plan and rewrite PLAN_REVIEW.txt (no brain call); render = check, disk "
                              "preflight, intro, overlay layers, chunked body + finish")
    house_p.add_argument("--out", default=None, metavar="NAME",
                         help="finished file name in the house folder (default house_longform.mp4)")
    house_p.add_argument("--resume", action="store_true",
                         help="reuse completed prep and plan only when their saved inputs still match")
    house_p.add_argument("--replan", action="store_true",
                         help="plan/all: replace a reviewed or hand-edited EDIT_PLAN.json (it is backed up)")
    house_p.add_argument("--no-watch", action="store_true",
                         help="render only: skip the watch-back of the finished video (tools/house_watch.py)")
    house_p.add_argument("--no-revise", action="store_true",
                         help="render only: watch the finished video but do not revise + re-render on its notes")
    house_p.add_argument("--approve-voice", action="store_true",
                         help="render: allow the ElevenLabs call when the intro narration must be (re)generated "
                              "(spends credits; without it the render stops and prints the character count)")
    house_p.add_argument("--workdir", default=None, metavar="DIR",
                         help="render: render in DIR/<house folder name> (the ~20 GB of intermediates go there; "
                              "e.g. \"D:/Boyd Clips/house_work\"); the plan stays in the house folder")
    house_p.set_defaults(func=cmd_house)

    release_check = sub.add_parser("release-check", help="check existing selected files; no production or upload")
    release_check.add_argument("packet", help="path to the existing manual release JSON packet")
    release_check.set_defaults(func=cmd_release_check)

    reject = sub.add_parser("reject")
    reject.add_argument("case_key")
    reject.add_argument("--reason", default="")
    reject.add_argument("--safety", action="store_true",
                        help="mark as a safety-related rejection (blocks autonomy promotion)")
    reject.add_argument("--short", action="store_true",
                        help="the Short CUT is rejected: mark it NEEDS_USER_REEDIT, which "
                             "blocks publishing and records the reason against the story")
    reject.set_defaults(func=cmd_reject)

    sub.add_parser("stats").set_defaults(func=cmd_stats)

    bank = sub.add_parser("bank")
    bank.add_argument("--limit", type=int, default=20)
    bank.add_argument("--restamp", action="store_true",
                      help="first re-apply each docket's cached bangers.json to all its hearings (no model call)")
    bank.set_defaults(func=cmd_bank)

    buzz = sub.add_parser("buzz", help="Grok: is anyone already talking about a banked hearing (news, X)?")
    buzz.add_argument("--limit", type=int, default=15)
    buzz.set_defaults(func=cmd_buzz)

    auth = sub.add_parser("auth")
    auth.add_argument("platform", choices=["youtube", "tiktok", "instagram"])
    auth.add_argument("--confirm-youtube-access", action="store_true",
                      help="start the local YouTube consent flow only after action-time approval of its exact client/channel/scope")
    auth.set_defaults(func=cmd_auth)

    repeats = sub.add_parser("repeats")
    repeats.add_argument("--limit", type=int, default=40)
    repeats.add_argument("--verbose", "-v", action="store_true",
                         help="list each hearing in the episode")
    repeats.add_argument("--all", action="store_true",
                         help="ignore the score and safety gate")
    repeats.set_defaults(func=cmd_repeats)

    oncam = sub.add_parser("oncamera")
    oncam.add_argument("case_key")
    oncam.add_argument("--frames", type=int, default=6)
    oncam.add_argument("--refresh", action="store_true",
                       help="re-sample instead of reusing kept frames")
    oncam.set_defaults(func=cmd_oncamera)

    mom = sub.add_parser("moments")
    mom.add_argument("--top", type=int, default=20)
    mom.add_argument("--video", help="restrict to one docket id")
    mom.add_argument("--json", help="also write every moment to this path")
    mom.set_defaults(func=cmd_moments)

    outc = sub.add_parser("outcomes", help="views/likes/comments of every posted video, joined to its features")
    outc.add_argument("--no-fetch", action="store_true",
                      help="rebuild the report from the last ledger snapshot and state/studio/ (no YouTube reads)")
    outc.add_argument("--since", default=None, metavar="YYYY-MM-DD",
                      help="only videos uploaded on or after this date")
    outc.add_argument("--limit", type=int, default=200, help="videos per channel tab")
    outc.add_argument("--root", default=None, help=argparse.SUPPRESS)
    outc.set_defaults(func=cmd_outcomes)

    bwc = sub.add_parser("bwc", help="closed cases with a wild arrest: top body-cam requests with drafts")
    bwc.add_argument("--top", type=int, default=3)
    bwc.add_argument("--lookups", type=int, default=25, help="jail-record lookups to try, best first")
    bwc.add_argument("--sent", default=None, metavar="CAUSE", help="record that a request went out for CAUSE")
    bwc.add_argument("--root", default=None, help=argparse.SUPPRESS)
    bwc.set_defaults(func=cmd_bwc)

    que = sub.add_parser("queue", help="Ready-locally review folders not yet posted, in posting order")
    que.add_argument("--root", default=None, help=argparse.SUPPRESS)
    que.set_defaults(func=cmd_queue)

    clean = sub.add_parser("cleanup", help="age work/ media; --review: retention for out/review (retention.py)")
    clean.add_argument("--review", action="store_true",
                       help="superseded attempts, stale folders, regenerable intermediates, rendered sections")
    mode = clean.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="dry_run", action="store_true", help="list only (the default for --review)")
    mode.add_argument("--apply", action="store_true", help="delete what the dry run lists")
    clean.add_argument("--attempt-days", dest="attempt_days", type=float, default=None,
                       help="age for superseded attempts / stale folders (default 7)")
    clean.add_argument("--intermediate-days", dest="intermediate_days", type=float, default=None,
                       help="age for short_raw / short_1x / vertical_source (default 14)")
    clean.add_argument("--top", type=int, default=10, help="biggest items to print")
    clean.add_argument("--list", action="store_true", help="print every item")
    clean.add_argument("--root", default=None, help=argparse.SUPPRESS)
    clean.set_defaults(func=cmd_cleanup)
    return p


def main(argv: list[str] | None = None) -> int:
    # Output redirected to a log file is written in the Windows codepage, where one "→" in a printed case-file
    # summary raised UnicodeEncodeError and the Short was cut without its case file (3R_YVVGgCn4, 2026-10-01).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except case_lock.CaseBusyError as exc:
        print(f"BUSY: {exc}")
        return 75
    except KeyboardInterrupt:
        print("\ninterrupted")
        return 130


if __name__ == "__main__":
    sys.exit(main())
