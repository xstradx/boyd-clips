"""Render a long-form in parallel chunks and finish it, in one command.

Replaces the hand-written "for i in 0..N: video --range ... &" loops. It sizes the chunk count from the free
RAM and cores (a chunk needs ~0.9 GB of RAM), re-runs any chunk that crashed (out of memory, a killed process) with
fewer at once, and only then runs the renderer's finish stage.

  python research/longform_style/run_chunks.py research/longform_style/longform_nurse_fast.py --out nurse.mp4
  python research/longform_style/run_chunks.py <renderer.py> --out x.mp4 --chunks 10 --video-only

The renderer must have the stages `plan` (first line "<DUR> s, ...") , `video --range A B --out PART` and
`finish --parts ... --out OUT`, like longform_full.py.
"""
import argparse
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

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


def run_parts(script, jobs, parallel, logdir):
    """jobs: [(i, a, b, name)] -> names that failed."""
    failed, running, queue = [], [], list(jobs)
    while queue or running:
        while queue and len(running) < parallel:
            i, a, b, name = queue.pop(0)
            log = open(logdir / f"{name}.log", "w")
            pr = subprocess.Popen(child(script, "video", "--range", f"{a:.3f}", f"{b:.3f}", "--out", name),
                                  stdout=log, stderr=subprocess.STDOUT, env=CHILD_ENV)
            running.append((pr, log, (i, a, b, name)))
        time.sleep(1.0)
        for item in list(running):
            pr, log, job = item
            if pr.poll() is None:
                continue
            log.close()
            running.remove(item)
            ok = pr.returncode == 0 and re.search(r"^video ", open(logdir / f"{job[3]}.log").read(), re.M)
            print(f"  part {job[0]:2d} {'ok' if ok else 'FAILED (rc %s)' % pr.returncode}", flush=True)
            if not ok:
                failed.append(job)
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--out", required=True)
    ap.add_argument("--chunks", type=int, default=0, help="0 = size from free RAM and cores")
    ap.add_argument("--video-only", action="store_true", help="stop after the chunks (no finish stage)")
    a = ap.parse_args()
    script = str(Path(a.script).resolve())
    plan = subprocess.run(child(script, "plan"), capture_output=True, text=True, env=CHILD_ENV)
    m = re.search(r"^([\d.]+) s,", plan.stdout, re.M)
    if not m:
        sys.exit("plan stage gave no duration:\n" + plan.stdout[-2000:] + plan.stderr[-2000:])
    dur = float(m.group(1))
    n = a.chunks or auto_chunks()
    stem = Path(a.out).stem
    step = math.ceil(dur / n * 10) / 10
    jobs = [(i, i * step, min(dur, (i + 1) * step), f"{stem}_p{i:02d}.mp4") for i in range(n) if i * step < dur]
    logdir = Path(os.environ.get("TEMP", ".")) / "run_chunks_logs"
    logdir.mkdir(exist_ok=True)
    t0 = time.time()
    print(f"{dur:.1f} s of body in {len(jobs)} chunks of {step:.1f} s, {len(jobs)} at once (logs: {logdir})", flush=True)
    failed = run_parts(script, jobs, len(jobs), logdir)
    for par in (max(1, len(jobs) // 2), 1):              # retry crashed chunks with fewer at once
        if not failed:
            break
        print(f"retrying {len(failed)} chunk(s), {par} at once", flush=True)
        failed = run_parts(script, failed, par, logdir)
    if failed:
        sys.exit(f"chunks still failing: {[j[3] for j in failed]} - see their logs in {logdir}")
    print(f"chunks done in {time.time() - t0:.0f} s", flush=True)
    if a.video_only:
        return
    fin = subprocess.run(child(script, "finish", "--parts", *[j[3] for j in jobs], "--out", a.out), env=CHILD_ENV)
    if fin.returncode:
        sys.exit("finish failed")
    print(f"done in {time.time() - t0:.0f} s total", flush=True)


if __name__ == "__main__":
    main()
