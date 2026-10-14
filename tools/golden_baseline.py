"""Golden baseline for the house long-form tools (longform_upgrade PLAN.md step 0(c), taken 2026-10-12 before any
step-0 code change).

For every house plan (<houses>/*_house/EDIT_PLAN.json) it records what today's tools make of it, so that a later code
change can show that plans without the new fields still come out exactly the same:

  check.txt           tools/house_plan.py <house> --check (= boyd house DIR --stage check): exit code, stdout, stderr
  PLAN_REVIEW.txt     the review that --check writes
  plan_stage.txt      tools/house_longform.py plan --plan P: every `placed` / `PLACEMENT FAIL` line of the overlay
                      solver, then the shot runs and the body length
  captions_stage.txt  tools/house_longform.py captions --plan P, and the body.ass it writes (captions_body.ass); this
  captions_body.ass   is the file --check's caption mirror is compared with
  render_stage.txt    the body.ass the finish stage's subtitle step writes (render_body.ass), with the placed /
  render_body.ass     PLACEMENT FAIL lines of the timeline the layers and finish stages use. No stage writes it without a
                      full render, so `--render-ass` runs house_longform.py's own top-level code up to its first
                      `if ARGS.stage == ...` as the finish stage, then its own write_ass() into the scratch folder. With
                      cold_open_omit the plan/captions stages time the final body and the render the body with the
                      cold span still in, so the two .ass files differ; without it they are identical.
  inputs.txt          sha256 of every input, so a diff from an edited plan or transcript is told from a code change

Read-only for the house folders: each plan's render inputs (house.WORK_INPUTS, the files a render's work folder copies)
are copied into <baseline>/_scratch/ and every tool runs there. The scratch folder keeps the house folder's date
prefix (the planner reads the stream date from it) but not its <vid>_<start> case key, so --check never takes or waits
on the real case's lock in state/locks. A plan whose renderer cannot run because its source media is gone
(trim_edge_db reads the source audio) is recorded as UNCOVERED, never as a pass.

  python tools/golden_baseline.py               capture into D:/Boyd Clips/golden_baseline (refuses an existing one;
                                                --force moves it to _replaced-<stamp>/ first)
  python tools/golden_baseline.py --compare     capture again into <baseline>/_compare and print a unified diff
                                                against the baseline on stdout: nothing printed = nothing changed.
                                                Exit 0 no difference, 1 differences, 2 no baseline / bad arguments
  options: --houses DIR (default out/review)  --baseline DIR  --only FOLDER ...  --jobs N
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
RENDERER = TOOLS / "house_longform.py"
PLANNER = TOOLS / "house_plan.py"
DEFAULT_HOUSES = ROOT / "out" / "review"
DEFAULT_BASELINE = Path("D:/Boyd Clips/golden_baseline")
WORK_INPUTS = ("EDIT_PLAN.json", "PREP.json", "words_large.json", "track.npz")   # = boydclips.house.WORK_INPUTS
# the code the captured outputs come from (recorded in MANIFEST.json; --compare names the ones changed since)
CODE = ("tools/house_longform.py", "tools/house_plan.py", "tools/house_trim.py", "research/longform_style/tilecache.py",
        "src/boydclips/house.py", "tools/golden_baseline.py")
FILES = ("inputs.txt", "check.txt", "PLAN_REVIEW.txt", "plan_stage.txt", "captions_stage.txt", "captions_body.ass",
         "render_stage.txt", "render_body.ass")
_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2}|undated)_(.+)$")


# ------------------------------------------------------------------ the finish stage's body.ass, without a render
def _tests_stage(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Attribute) and n.attr == "stage" and isinstance(n.value, ast.Name)
               and n.value.id == "ARGS" for n in ast.walk(node))


def render_ass(plan: Path, out: Path) -> int:
    """house_longform.py's top-level code up to its first stage branch, run as the finish stage (the overlay solver
    prints its placed / PLACEMENT FAIL lines), then its own ass_time() + write_ass() writing `out`. Nothing else of
    the finish runs: no ffmpeg, no file in the plan's folder."""
    src = RENDERER.read_text(encoding="utf-8")
    tree = ast.parse(src, str(RENDERER))
    stop = next((i for i, n in enumerate(tree.body) if isinstance(n, ast.If) and _tests_stage(n.test)), None)
    if stop is None:
        sys.exit(f"{RENDERER}: no top-level `if ARGS.stage == ...` found - golden_baseline.render_ass needs updating")
    defs = [n for n in tree.body[stop:] if isinstance(n, ast.FunctionDef) and n.name in ("ass_time", "write_ass")]
    if sorted(d.name for d in defs) != ["ass_time", "write_ass"]:
        sys.exit(f"{RENDERER}: ass_time/write_ass not found after the stage branches - golden_baseline needs updating")
    ns = {"__name__": "house_longform", "__file__": str(RENDERER), "__builtins__": __builtins__}
    sys.argv = [str(RENDERER), "finish", "--plan", str(plan)]
    exec(compile(ast.Module(body=tree.body[:stop], type_ignores=[]), str(RENDERER), "exec"), ns)  # noqa: S102
    exec(compile(ast.Module(body=defs, type_ignores=[]), str(RENDERER), "exec"), ns)  # noqa: S102
    print("caption lines:", ns["write_ass"](out))
    return 0


# ------------------------------------------------------------------ capture
def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_name(folder: str) -> str:
    """the scratch folder: same date prefix, no <vid>_<start> case key at the front (see the module doc)"""
    m = _DATE.match(folder)
    return f"{m.group(1)}_golden_{m.group(2)}" if m else f"golden_{folder}"


def normalise(text: str, run_dir: Path) -> str:
    """Run-specific text out: the scratch paths, the review's clock line, run times and traceback frames."""
    for p, tag in ((run_dir, "<HOUSE>"), (run_dir.parent, "<SCRATCH>"), (ROOT, "<REPO>")):
        for form in (str(p), p.as_posix(), str(p).replace("\\", "\\\\")):
            text = text.replace(form, tag)
    text = re.sub(r"(?m)^written \d{4}-\d{2}-\d{2} \d{2}:\d{2} by", "written <TIME> by", text)
    text = re.sub(r"(?m)^RUNTIMES: .*$", "RUNTIMES: <not compared>", text)
    text = re.sub(r"(?m)^\d{2}:\d{2}:\d{2} ", "<T> ", text)                    # logging's asctime
    out, in_tb = [], False
    for line in text.split("\n"):                       # a crash keeps its exception line, not its frames
        if line.startswith("Traceback (most recent call last):"):
            in_tb = True
        elif in_tb and line.startswith(" "):
            continue
        else:
            in_tb = False
        out.append(re.sub(r"\bline \d+\b", "line N", line))
    return "\n".join(out)


def run_tool(label: str, cmd: list[str], run_dir: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    r = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, encoding="utf-8", errors="replace",
                       timeout=1800)
    body = f"$ {label}\nexit {r.returncode}\n--- stdout\n{r.stdout}--- stderr\n{r.stderr}"
    return r.returncode, normalise(body, run_dir)


def inputs_text(house: Path, plan: dict | None) -> tuple[str, str | None]:
    """(inputs.txt, why the renderer cannot run or None)"""
    lines, why = [], None
    for name in WORK_INPUTS:
        p = house / name
        lines.append(f"{name}: {sha(p) if p.is_file() else 'absent'}")
    if plan is None:
        return "\n".join(lines + ["STATUS: EDIT_PLAN.json is not readable JSON"]) + "\n", "plan unreadable"
    sw = ROOT / plan.get("speakers_words", "")
    lines.append(f"speakers_words {plan.get('speakers_words')}: {sha(sw) if sw.is_file() else 'absent'}")
    src = ROOT / plan.get("source", "")
    lines.append(f"source {plan.get('source')}: " + (f"present, {src.stat().st_size} bytes" if src.is_file()
                                                       else "MISSING"))
    if plan.get("trim_edge_db") is not None and not src.is_file():
        # house_longform.py reads the source audio at module level for trim_edge_db: every stage stops there
        why = f"source media missing ({plan.get('source')}); the renderer reads it for trim_edge_db"
    lines.append("STATUS: " + (f"UNCOVERED - {why}" if why else "covered"))
    return "\n".join(lines) + "\n", why


def capture_one(house: Path, dest: Path, scratch: Path) -> dict:
    """Every output for one house folder into `dest` (cleared first). Returns its status."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    try:
        plan = json.loads((house / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plan = None
    inputs, why = inputs_text(house, plan)
    (dest / "inputs.txt").write_text(inputs, encoding="utf-8")
    if why:
        return {"status": "uncovered", "why": why}
    run_dir = scratch / run_name(house.name)
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    for name in WORK_INPUTS:
        if (house / name).is_file():
            shutil.copy2(house / name, run_dir / name)
    plan_p = run_dir / "EDIT_PLAN.json"
    py = sys.executable
    rcs = {}
    rcs["check"], txt = run_tool("python tools/house_plan.py <HOUSE> --check",
                                 [py, str(PLANNER), str(run_dir), "--check"], run_dir)
    (dest / "check.txt").write_text(txt, encoding="utf-8")
    review = run_dir / "PLAN_REVIEW.txt"
    if review.is_file():
        (dest / "PLAN_REVIEW.txt").write_text(normalise(review.read_text(encoding="utf-8"), run_dir), encoding="utf-8")
    rcs["plan"], txt = run_tool("python tools/house_longform.py plan --plan <HOUSE>/EDIT_PLAN.json",
                                [py, str(RENDERER), "plan", "--plan", str(plan_p)], run_dir)
    (dest / "plan_stage.txt").write_text(txt, encoding="utf-8")
    ass = run_dir / "body.ass"
    ass.unlink(missing_ok=True)
    rcs["captions"], txt = run_tool("python tools/house_longform.py captions --plan <HOUSE>/EDIT_PLAN.json",
                                    [py, str(RENDERER), "captions", "--plan", str(plan_p)], run_dir)
    (dest / "captions_stage.txt").write_text(txt, encoding="utf-8")
    if ass.is_file():
        shutil.copy2(ass, dest / "captions_body.ass")
    out = run_dir / "render_body.ass"
    rcs["render"], txt = run_tool("golden_baseline --render-ass (house_longform.py as the finish stage, up to its "
                                  "subtitle step)", [py, str(Path(__file__).resolve()), "--render-ass", str(plan_p),
                                                     str(out)], run_dir)
    (dest / "render_stage.txt").write_text(txt, encoding="utf-8")
    if out.is_file():
        shutil.copy2(out, dest / "render_body.ass")
    crashed = sorted(k for k, rc in rcs.items() if rc not in ((0, 3) if k == "check" else (0,)))   # 3 = blockers
    return {"status": "crashed" if crashed else "covered", "exit": rcs, **({"crashed": crashed} if crashed else {})}


def plan_folders(houses: Path, only: list[str] | None) -> list[Path]:
    found = sorted(p.parent for p in houses.glob("*_house/EDIT_PLAN.json"))
    if only:
        missing = sorted(set(only) - {p.name for p in found})
        if missing:
            sys.exit(f"--only: no EDIT_PLAN.json in {', '.join(missing)} under {houses}")
        found = [p for p in found if p.name in only]
    return found


def code_hashes() -> dict:
    return {c: (sha(ROOT / c) if (ROOT / c).is_file() else "absent") for c in CODE}


def capture_all(folders: list[Path], out_root: Path, scratch: Path, jobs: int) -> dict:
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        res = dict(zip([f.name for f in folders],
                       ex.map(lambda h: capture_one(h, out_root / h.name, scratch), folders)))
    return res


def manifest(houses: Path, plans: dict) -> dict:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *CODE], cwd=str(ROOT), capture_output=True,
                           text=True).stdout.splitlines()
    return {"captured": dt.datetime.now().isoformat(timespec="seconds"), "houses": str(houses), "git_head": head,
            "code_uncommitted": dirty, "code_sha256": code_hashes(), "plans": plans}


def summary(plans: dict) -> str:
    cov = [k for k, v in plans.items() if v["status"] == "covered"]
    unc = [k for k, v in plans.items() if v["status"] == "uncovered"]
    bad = [k for k, v in plans.items() if v["status"] not in ("covered", "uncovered")]
    lines = [f"{len(plans)} plans: {len(cov)} covered, {len(unc)} UNCOVERED, {len(bad)} crashed"]
    lines += [f"  UNCOVERED {k}: {plans[k]['why']}" for k in unc]
    lines += [f"  CRASHED {k}: {plans[k].get('crashed') or plans[k]}" for k in bad]
    return "\n".join(lines)


# ------------------------------------------------------------------ compare
def diff_trees(base: Path, cur: Path, names: list[str]) -> list[str]:
    out = []
    for name in names:
        b, c = base / name, cur / name
        if not b.is_dir():
            out.append(f"+++ {name}: a plan that is not in the baseline")
        if not c.is_dir():
            out.append(f"--- {name}: in the baseline, no longer a house plan")
            continue
        for f in FILES:
            bt = (b / f).read_text(encoding="utf-8").splitlines() if (b / f).is_file() else []
            ct = (c / f).read_text(encoding="utf-8").splitlines() if (c / f).is_file() else []
            if (b / f).is_file() != (c / f).is_file() and not bt and not ct:
                out.append(f"--- baseline/{name}/{f} {'present' if (b / f).is_file() else 'absent'}, now "
                           f"{'present' if (c / f).is_file() else 'absent'}")
            out += difflib.unified_diff(bt, ct, f"baseline/{name}/{f}", f"current/{name}/{f}", lineterm="")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compare", action="store_true", help="re-capture and diff against the baseline")
    ap.add_argument("--houses", type=Path, default=DEFAULT_HOUSES, help="folder holding the *_house folders")
    ap.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    ap.add_argument("--only", nargs="+", default=None, help="house folder names")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--force", action="store_true", help="capture over an existing baseline (moved aside first)")
    ap.add_argument("--render-ass", nargs=2, type=Path, metavar=("PLAN", "OUT"), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.render_ass:
        return render_ass(*a.render_ass)
    houses, base = a.houses.resolve(), a.baseline.resolve()
    folders = plan_folders(houses, a.only)
    if not folders:
        print(f"no *_house/EDIT_PLAN.json under {houses}", file=sys.stderr)
        return 2
    scratch = base / "_scratch"
    man = base / "MANIFEST.json"
    if not a.compare:
        # --only adds plans to an existing baseline (or, with --force, re-takes them); the rest stay as they are
        old = [base / f.name for f in folders if (base / f.name).exists()] + ([man] if man.exists() and not a.only else [])
        if old and not a.force:
            print(f"{base} already holds a baseline - run --compare, or --force to replace it", file=sys.stderr)
            return 2
        kept_plans = json.loads(man.read_text(encoding="utf-8")).get("plans", {}) if man.exists() and a.only else {}
        if old:
            keep = base / f"_replaced-{dt.datetime.now():%Y%m%d-%H%M%S}"
            keep.mkdir(parents=True)
            for p in old:
                shutil.move(str(p), str(keep / p.name))
            if man.exists():
                shutil.copy2(man, keep / man.name)
        base.mkdir(parents=True, exist_ok=True)
        plans = {**kept_plans, **capture_all(folders, base, scratch, a.jobs)}
        man.write_text(json.dumps(manifest(houses, plans), indent=1), encoding="utf-8")
        print(f"golden baseline written to {base}\n" + summary(plans))
        return 0
    if not man.is_file():
        print(f"no baseline at {base} (run without --compare first)", file=sys.stderr)
        return 2
    rec = json.loads(man.read_text(encoding="utf-8"))
    cur = base / "_compare"
    if cur.exists():
        shutil.rmtree(cur)
    plans = capture_all(folders, cur, scratch, a.jobs)
    (cur / "MANIFEST.json").write_text(json.dumps(manifest(houses, plans), indent=1), encoding="utf-8")
    names = sorted({f.name for f in folders} | (set() if a.only else
                                                {p.name for p in base.glob("*_house") if p.is_dir()}))
    lines = diff_trees(base, cur, names)
    for line in lines:
        print(line)
    changed = [c for c, h in code_hashes().items() if rec.get("code_sha256", {}).get(c) != h]
    print(("code changed since the baseline: " + ", ".join(changed)) if changed else
          "code unchanged since the baseline", file=sys.stderr)
    print(summary(plans), file=sys.stderr)
    differs = sorted({ln.split("/")[1] for ln in lines if ln.startswith(("--- baseline/", "+++ current/"))} |
                     {ln.split()[1].rstrip(":") for ln in lines if ln.startswith(("+++ 2", "--- 2"))})
    print(f"diff: {'EMPTY' if not lines else 'differences in ' + ', '.join(differs)}", file=sys.stderr)
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
