"""Render a long-form in parallel chunks and finish it, in one command.

Replaces the hand-written "for i in 0..N: video --range ... &" loops. It sizes the chunk count from the free
RAM and cores (a chunk needs ~0.9 GB of RAM), re-runs any chunk that crashed (out of memory, a killed process) with
fewer at once, and only then runs the renderer's finish stage.

  python research/longform_style/run_chunks.py research/longform_style/longform_nurse_fast.py --out nurse.mp4
  python research/longform_style/run_chunks.py <renderer.py> --out x.mp4 --chunks 10 --video-only
  python research/longform_style/run_chunks.py tools/house_longform.py --plan <house>/EDIT_PLAN.json --out x.mp4

The renderer must have the stages `plan` (a line "<DUR> s, N segments, ..."), `video --range A B --out PART` and
`finish --parts ... --out OUT`, like longform_full.py. Any argument run_chunks does not know (e.g. `--plan PATH`)
is passed through to every stage. With `--plan`, the renderer writes its parts, their .qc.json and the finished
file into the plan's folder, so run_chunks checks the parts there and keeps the chunk logs in <plan folder>/chunk_logs.
"""
import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Measured 2026-09-30 on the jumpsuit house render (3S7qk31dXdU:1, 562.4 s body): the video stage's parts
# (libx264 crf 14 on grained 1080p) total 9.1 GB = 16.2 MB per body second; finish then wrote base_video.mp4 (a
# stream copy of the parts, 9.1 GB) and three crf 18 encodes (full_video, full_body, the final: 3.5-3.6 GB each,
# ~6.4 MB/s). 29 GB in all. On C: (8.3 GB free) eleven chunks filled the drive to 0 bytes and every chunk died.
# tools/house_longform.py finish now reads the parts through the concat demuxer (no base_video.mp4 copy), so a
# house render needs the parts once + the three encodes; the older renderers still write their own copy.
PART_MB_PER_S, FINISH_MB_PER_S = 16.2, 6.4
# a chunk whose tile cache handed it a truncated JPEG decodes a grey frame and still exits 0 (libjpeg only warns);
# 2026-09-30: jumpsuit final 6:08, chunk p07's log held this line while it reported "qc issues: 0"
BAD_LOG = re.compile(r"Premature end of JPEG file|Corrupt JPEG data", re.I)


def disk_need_gb(dur: float, script: str) -> float:
    """Scratch space a render of a `dur` s body needs in the renderer's folder (parts + finish), in GB."""
    copies = 1 if Path(script).name == "house_longform.py" else 2      # the parts, plus base_video.mp4 elsewhere
    return dur * (copies * PART_MB_PER_S + 3 * FINISH_MB_PER_S) / 1000 + 1.0

# Measured 2026-09-29 on the nurse render, one chunk with the caps below: python 0.99 GB committed / 0.55 GB in
# RAM, ffmpeg 0.25 GB in RAM, 4 threads, ~110 ms a frame. Without the caps numpy's OpenBLAS reserves ~0.8 GB per
# process for 24 threads the renderers never use, and OpenCV starts 24 threads in every chunk; the chunks are
# the parallelism, so each gets 1 BLAS thread and 2 OpenCV threads.
RAM_PER_CHUNK, COMMIT_PER_CHUNK = 0.9, 1.3
CHILD_ENV = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")


def memory_gb():
    """(available RAM incl. standby cache, commit headroom) in GB. RAM bounds speed (paging), commit headroom
    bounds crashes (a chunk that can't commit dies with a MemoryError)."""
    ps = ("$o=Get-CimInstance Win32_OperatingSystem; "
          r"$a=(Get-Counter '\Memory\Available MBytes').CounterSamples[0].CookedValue/1024; "
          "'{0} {1}' -f $a, ($o.FreeVirtualMemory/1MB)")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    ram, commit = (float(v) for v in out.strip().splitlines()[-1].split())
    return ram, commit


def auto_chunks():
    ram, commit = memory_gb()
    n = max(1, min(os.cpu_count() - 4, int((ram - 2.0) // RAM_PER_CHUNK), int((commit - 4.0) // COMMIT_PER_CHUNK)))
    print(f"memory: {ram:.1f} GB RAM available, {commit:.1f} GB commit headroom -> {n} chunks", flush=True)
    return n


def child(script, *args):
    """python running the renderer with OpenCV capped at 2 threads (its env var is ignored on Windows)."""
    boot = ("import sys, runpy, cv2; cv2.setNumThreads(2); sys.argv = sys.argv[1:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')")
    return [sys.executable, "-c", boot, script, *args]


def plan_duration(stdout):
    """The body length from the plan stage's "<DUR> s, N segments, ..." line, wherever it is in the output
    (tools/house_longform.py prints its "placed ..." lines first). None when there is no such line."""
    m = re.findall(r"^\s*(\d+(?:\.\d+)?) s, \d+ segments\b", stdout, re.M) or \
        re.findall(r"^([\d.]+) s,", stdout, re.M)
    return float(m[-1]) if m else None


def plan_folder(extra):
    """The renderer's output folder when a --plan is passed through (the renderer writes into the plan's
    folder), else None (the older renderers keep their own hard-coded folder)."""
    pp = argparse.ArgumentParser(add_help=False)
    pp.add_argument("--plan")
    known, _ = pp.parse_known_args(list(extra))
    return Path(known.plan).resolve().parent if known.plan else None


def run_parts(script, jobs, parallel, logdir, extra=(), part_dir=None):
    """jobs: [(i, a, b, name)] -> names that failed. `extra` goes to every chunk; with `part_dir` a chunk only
    counts when its part file is there."""
    failed, running, queue = [], [], list(jobs)
    while queue or running:
        while queue and len(running) < parallel:
            i, a, b, name = queue.pop(0)
            log = open(logdir / f"{name}.log", "w")
            pr = subprocess.Popen(child(script, "video", "--range", f"{a:.3f}", f"{b:.3f}", "--out", name, *extra),
                                  stdout=log, stderr=subprocess.STDOUT, env=CHILD_ENV)
            running.append((pr, log, (i, a, b, name)))
        time.sleep(1.0)
        for item in list(running):
            pr, log, job = item
            if pr.poll() is None:
                continue
            log.close()
            running.remove(item)
            text = open(logdir / f"{job[3]}.log", errors="replace").read()
            ok = pr.returncode == 0 and re.search(r"^video ", text, re.M)
            if ok and part_dir is not None and not (part_dir / job[3]).is_file():
                ok = False
                print(f"  part {job[0]:2d}: {job[3]} missing from {part_dir}", flush=True)
            if ok and BAD_LOG.search(text):
                ok = False
                print(f"  part {job[0]:2d}: its log reports a corrupt JPEG tile ({BAD_LOG.search(text).group(0)!r}) "
                      "- a grey frame was rendered; fix the tile cache and re-render", flush=True)
            print(f"  part {job[0]:2d} {'ok' if ok else 'FAILED (rc %s)' % pr.returncode}", flush=True)
            if not ok:
                failed.append(job)
    return failed


def main(argv=None):
    ap = argparse.ArgumentParser(allow_abbrev=False)     # no prefix matching: unknown args belong to the renderer
    ap.add_argument("script")
    ap.add_argument("--out", required=True)
    ap.add_argument("--chunks", type=int, default=0, help="0 = size from free RAM and cores")
    ap.add_argument("--video-only", action="store_true", help="stop after the chunks (no finish stage)")
    ap.add_argument("--preflight", action="store_true",
                    help="only run the plan stage and the disk check (exit 0 = there is room), render nothing")
    a, extra = ap.parse_known_args(argv)                  # extra (e.g. --plan PATH) goes to every renderer stage
    script = str(Path(a.script).resolve())
    part_dir = plan_folder(extra)
    plan = subprocess.run(child(script, "plan", *extra), capture_output=True, text=True, env=CHILD_ENV)
    dur = plan_duration(plan.stdout) if plan.returncode == 0 else None
    if dur is None:
        sys.exit(f"plan stage gave no duration (rc {plan.returncode}):\n" + plan.stdout[-2000:] + plan.stderr[-2000:])
    if part_dir is not None:                              # parts (+ an older renderer's copy of them) + finish
        free = shutil.disk_usage(part_dir).free / 1e9
        need = disk_need_gb(dur, script)
        print(f"disk: {free:.1f} GB free in {part_dir}, ~{need:.1f} GB needed for a {dur:.0f} s body", flush=True)
        if free < need:
            sys.exit(f"not enough disk: {free:.1f} GB free in {part_dir}, a {dur:.0f} s body needs ~{need:.0f} GB "
                     "(parts + finish). Free space there or render in a work folder on a bigger drive "
                     "(boyd house DIR --stage render --workdir \"D:/Boyd Clips/house_work\").")
    if a.preflight:
        print(f"preflight ok: {dur:.1f} s body", flush=True)
        return
    n = a.chunks or auto_chunks()
    stem = Path(a.out).stem
    step = math.ceil(dur / n * 10) / 10
    jobs = [(i, i * step, min(dur, (i + 1) * step), f"{stem}_p{i:02d}.mp4") for i in range(n) if i * step < dur]
    logdir = (part_dir / "chunk_logs") if part_dir else Path(os.environ.get("TEMP", ".")) / "run_chunks_logs"
    logdir.mkdir(exist_ok=True)
    t0 = time.time()
    print(f"{dur:.1f} s of body in {len(jobs)} chunks of {step:.1f} s, {len(jobs)} at once (logs: {logdir})", flush=True)
    failed = run_parts(script, jobs, len(jobs), logdir, extra, part_dir)
    for par in (max(1, len(jobs) // 2), 1):              # retry crashed chunks with fewer at once
        if not failed:
            break
        print(f"retrying {len(failed)} chunk(s), {par} at once", flush=True)
        failed = run_parts(script, failed, par, logdir, extra, part_dir)
    if failed:
        sys.exit(f"chunks still failing: {[j[3] for j in failed]} - see their logs in {logdir}")
    print(f"chunks done in {time.time() - t0:.0f} s", flush=True)
    if a.video_only:
        return
    fin = subprocess.run(child(script, "finish", "--parts", *[j[3] for j in jobs], "--out", a.out, *extra),
                         env=CHILD_ENV)
    if fin.returncode:
        sys.exit("finish failed")
    if part_dir is not None and not (part_dir / a.out).is_file():
        sys.exit(f"finish exited 0 but {part_dir / a.out} is missing")
    print(f"done in {time.time() - t0:.0f} s total" + (f": {part_dir / a.out}" if part_dir else ""), flush=True)


if __name__ == "__main__":
    main()
