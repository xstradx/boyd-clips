"""Nightly: pick -> build one long-form + one Short -> checks -> stranger-test review (one fix round) -> tray + TODAY.md.
NEVER uploads, schedules, posts or messages. Nathan says yes from his phone; publishing stays a separate, manual step.

  python rebuild/nightly.py                 # the scheduled run (Windows task "ttt-rebuild-nightly", 1:00 AM)
  python rebuild/nightly.py --dry           # feed + choose only; prints what it would build
  python rebuild/nightly.py --vid=ID --start S --end S   # build a given scene the same way (tests)
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, time, traceback
from pathlib import Path
import lib, feed, build, gates, reviewer, plan as planmod

LOCK = lib.TRAY_ROOT / "nightly.lock"


def choose(d):
    posted = []
    try:
        posted = lib.media.posted_index()
    except Exception:
        pass
    def is_posted(p):
        return any(src == p["vid"] and p["start"] - 60 <= sec <= p["end"] + 60 for src, sec, _, _ in posted)
    cands = [p for p in d["picks"] if p["status"] == "new" and not is_posted(p) and p["end"] - p["start"] >= 150]
    rank = {"picker_v2": 0, "rivals_draft": 0}
    cands.sort(key=lambda p: (0 if p["source"] in rank else 1, -((p.get("short_score") or 0) + (p.get("long_score") or 0))))
    return cands[0] if cands else None


def notes_for(p):
    n = [f"Picker source: {p['source']}.", f"Why: {p.get('why')}", f"Hook ({p.get('hook_time')}): \"{p.get('hook')}\""]
    if p.get("short_span"):
        a = p["short_span"][0] - p["start"] + 8
        n.append(f"The rivals-trained Short picker (best on Shorts) suggests the Short around file seconds {a:.0f}-"
                 f"{p['short_span'][1] - p['start'] + 8:.0f} (stream {lib.hms(p['short_span'][0])}).")
    if p.get("risks"):
        n.append(f"Watch for: {p['risks']}")
    return " ".join(n)


def _pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:  # noqa: BLE001
        return True


def take_lock() -> bool:
    """Atomic: only one nightly at a time. A lock left by a dead process (or older than 12 h) is cleared."""
    for _ in range(2):
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode()); os.close(fd)
            return True
        except FileExistsError:
            try:
                pid = int(LOCK.read_text().strip() or 0)
            except Exception:  # noqa: BLE001
                pid = 0
            stale = time.time() - LOCK.stat().st_mtime > 12 * 3600 or (pid and not _pid_alive(pid))
            if not stale:
                return False
            LOCK.unlink(missing_ok=True)
    return False


def release_lock():
    try:
        if LOCK.read_text().strip() == str(os.getpid()):
            LOCK.unlink()
    except Exception:  # noqa: BLE001
        pass


def finish_format(mode, info, P, work, vid, scene):
    g = gates.check(info, P, work / mode, vid, scene)
    title = (P.get(mode) or {}).get("title", "")
    try:
        r = reviewer.review(Path(info["final"]), mode, title, work / mode, facts=reviewer.facts_text(info, g))
    except (Exception, SystemExit) as e:  # noqa: BLE001  (advisory: never blocks delivery)
        r = {"verdict": None, "error": str(e), "advisory": True}
    return g, r


def run_scene(vid, a, b, work: Path, notes: str, P=None, fix_round=True):
    res = build.build(vid, a, b, work, notes, P=P)
    if not res.get("worth_it", True) and "long" not in res:
        return res
    P = res["plan"]
    out = {"vid": vid, "scene": [a, b], "work": str(work), "plan": P}
    for mode in ("long", "short"):
        g, r = finish_format(mode, res[mode], P, work, vid, (a, b))
        out[mode] = {"info": res[mode], "gates": g, "review": r, "round": 1}
    # ONE fix round, only if the reviewer said NOT YET with concrete fixes (advisory; the first cut is kept too)
    if fix_round:
        need = [m for m in ("long", "short") if out[m]["review"].get("verdict") == "NOT YET" and out[m]["review"].get("fixes")]
        if need:
            notes2 = "\n".join(f"[{m}] " + json.dumps(out[m]["review"]["fixes"]) for m in need)
            src, off = lib.get_scene(vid, a, b)
            words = lib.asr(src, src.parent / "asr")["words"]
            try:
                P2 = planmod.make_plan(work / "_plan_fix", words, notes, work / "layout_still.jpg",
                                       revise=(lib.jload(work / "_plan" / "plan_raw.json", P), notes2))
                if not P2.get("problems"):
                    w2 = work / "fix1"
                    for m in need:
                        w2.mkdir(parents=True, exist_ok=True)
                        info2 = build.build_format(m, src, words, P2, w2 / m, "")
                        g2, r2 = finish_format(m, info2, P2, w2, vid, (a, b))
                        out[m]["fix"] = {"info": info2, "gates": g2, "review": r2, "plan": str(w2)}
                        # keep the fixed cut only if it has no blockers and the reviewer scores it at least as high
                        if not g2["blockers"] and (r2.get("total") or 0) >= (out[m]["review"].get("total") or 0):
                            out[m]["chosen"] = "fix1"
            except Exception as e:  # noqa: BLE001
                lib.log(f"fix round failed: {e}")
    lib.jsave(work / "nightly_result.json", {k: v for k, v in out.items() if k != "plan"})
    return out


def phone_path(p: Path) -> str:
    return str(p)


def tray(out: dict, pick: dict | None, day: str) -> Path:
    tdir = lib.TRAY_ROOT / day
    pdir = lib.PHONE_ROOT / day
    tdir.mkdir(parents=True, exist_ok=True)
    pdir.mkdir(parents=True, exist_ok=True)
    P = out["plan"]
    lines = [f"# Boyd videos to check - {day}", "",
             "Nothing here is posted. Watch each one with sound. Reply \"yes long\" / \"yes short\" (or what's off) and only "
             "then does anything go to YouTube. A person still has to listen once before it goes out.", ""]
    for mode, label in (("long", "LONG-FORM (YouTube)"), ("short", "SHORT (YouTube Shorts + Facebook Reel)")):
        o = out.get(mode)
        if not o:
            continue
        use = o.get("fix") if o.get("chosen") == "fix1" else o
        info, g, r = use["info"], use["gates"], use["review"]
        name = f"{mode.upper()}_{out['vid']}_{int(out['scene'][0])}.mp4"
        for d in (tdir, pdir):
            shutil.copy2(info["final"], d / name)
        thumb = ""
        tp = info.get("thumb_plan")
        if mode == "long" and tp:
            # thumbnails are made by hand in ChatGPT: the tray gets the plan, the prompts and the sharp reference frames
            for d in (tdir, pdir):
                shutil.copy2(tp["plan"], d / f"THUMB_PLAN_{out['vid']}_{int(out['scene'][0])}.md")
                rd = d / f"thumb_refs_{out['vid']}_{int(out['scene'][0])}"
                rd.mkdir(exist_ok=True)
                for rp in tp.get("refs", []):
                    shutil.copy2(rp, rd / Path(rp).name)
                (d / f"thumb_options_{out['vid']}_{int(out['scene'][0])}").mkdir(exist_ok=True)
            thumb = f"THUMB_PLAN_{out['vid']}_{int(out['scene'][0])}.md (type: {tp['type']})"
        status = "READY FOR YOUR LOOK" if not g["blockers"] else "HELD - " + "; ".join(g["blockers"])[:200]
        lines += [f"## {label}: {status}", f"- File: `{pdir / name}`", f"- Length: {info['duration']:.0f} s",
                  f"- Title: {(P.get(mode) or {}).get('title', '')}",
                  f"- First words you hear: \"{P['hook']['text']}\"",
                  f"- Reviewer (stranger test, advisory): {r.get('verdict')} {r.get('total')}/10 - {r.get('friend_sentence')}"]
        for fx in (r.get("fixes") or [])[:3]:
            lines.append(f"  - at {fx.get('at_s')} s: {fx.get('problem')} -> {fx.get('fix')}")
        if o.get("fix"):
            lines.append(f"- One fix round was tried ({'kept' if o.get('chosen') == 'fix1' else 'first cut kept'}).")
        if thumb:
            lines.append(f"- Thumbnail: make it in ChatGPT with `{pdir / thumb}` (prompts + reference frames inside; save the options in the thumb_options folder)")
        if info.get("chapters"):
            lines.append("- Chapters: " + " | ".join(f"{a} {b}" for a, b in info["chapters"]))
        if g["warnings"]:
            lines.append("- Notes: " + "; ".join(g["warnings"])[:400])
        lines.append("")
    lines += ["## The story", P.get("story", ""), "", "## Not sure yet (check before posting)"] + \
             [f"- {u}" for u in (P.get("unverified") or [])] + ["", f"Source: https://www.youtube.com/watch?v={out['vid']}&t={int(out['scene'][0])}s",
                                                                 f"Picked by: {pick.get('source') if pick else 'manual'}"]
    txt = "\n".join(lines) + "\n"
    for d in (tdir, pdir):
        (d / "TODAY.md").write_text(txt, encoding="utf-8")
        (d / "TODAY.txt").write_text(txt, encoding="utf-8")   # .txt opens on any phone
    lib.log(f"tray: {tdir} and {pdir}")
    return pdir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true"); ap.add_argument("--vid"); ap.add_argument("--start", type=float)
    ap.add_argument("--end", type=float); ap.add_argument("--no-feed", action="store_true")
    ap.add_argument("--no-fix", action="store_true")
    ap.add_argument("--plan", default=None, help="reuse a saved plan.json for --vid runs (no new plan call)")
    ap.add_argument("--work", default=None)
    x = ap.parse_args()
    lib.TRAY_ROOT.mkdir(parents=True, exist_ok=True)
    if not take_lock():
        lib.log("nightly: another run holds the lock; exiting")
        return
    try:
        day = time.strftime("%Y-%m-%d")
        if x.vid:
            pick = {"vid": x.vid, "start": x.start, "end": x.end, "source": "manual", "status": "new"}
        else:
            if not x.no_feed:
                try:
                    sys.argv = ["feed.py"]
                    feed.main()
                except Exception as e:  # noqa: BLE001
                    lib.log(f"nightly: feed failed ({e}); using the existing pick list")
            d = feed.load()
            pick = choose(d)
            if not pick:
                lib.log("nightly: no unused candidate in picks.json; nothing built")
                (lib.TRAY_ROOT / day).mkdir(parents=True, exist_ok=True)
                (lib.TRAY_ROOT / day / "TODAY.md").write_text("# Nothing tonight\nNo unused scene worth building.\n", encoding="utf-8")
                return
        lib.log(f"nightly: chose {pick['vid']} {lib.hms(pick['start'])}-{lib.hms(pick['end'])} ({pick['source']})")
        if x.dry:
            print(json.dumps(pick, indent=1))
            return
        work = Path(x.work) if x.work else lib.TRAY_ROOT / "_work" / f"{day}_{pick['vid']}_{int(pick['start'])}"
        out = run_scene(pick["vid"], pick["start"], pick["end"], work, notes_for(pick),
                        P=lib.jload(x.plan) if x.plan else None, fix_round=not x.no_fix)
        if "long" not in out:
            lib.log("nightly: the editor passed on this scene")
            if not x.vid:
                d = feed.load()
                for p in d["picks"]:
                    if p["vid"] == pick["vid"] and abs(p["start"] - pick["start"]) < 1:
                        p["status"] = "passed"
                feed.save(d)
            return
        tray(out, pick, day)
        if not x.vid:
            d = feed.load()
            for p in d["picks"]:
                if p["vid"] == pick["vid"] and abs(p["start"] - pick["start"]) < 1:
                    p["status"] = f"built {day}"
            feed.save(d)
    except Exception:
        lib.log("nightly FAILED:\n" + traceback.format_exc())
        raise
    finally:
        release_lock()


if __name__ == "__main__":
    main()
