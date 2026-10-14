"""Render a long-form in parallel chunks and finish it, in one command.

Replaces the hand-written "for i in 0..N: video --range ... &" loops. It sizes the chunk count from the free
RAM and cores (budgeted at 2.5 GB of RAM per chunk), re-runs any chunk that crashed (out of memory, a killed process) with
fewer at once, and only then runs the renderer's finish stage.

  python research/longform_style/run_chunks.py research/longform_style/longform_nurse_fast.py --out nurse.mp4
  python research/longform_style/run_chunks.py <renderer.py> --out x.mp4 --chunks 10 --video-only
  python research/longform_style/run_chunks.py tools/house_longform.py --plan <house>/EDIT_PLAN.json --out x.mp4

The renderer must have the stages `plan` (a line "<DUR> s, N segments, ..."), `video --range A B --out PART` and
`finish --parts ... --out OUT`, like longform_full.py. Any argument run_chunks does not know (e.g. `--plan PATH`)
is passed through to every stage. With `--plan`, the renderer writes its parts, their .qc.json and the finished
file into the plan's folder, so run_chunks checks the parts there and keeps the chunk logs in <plan folder>/chunk_logs.

The house renderer also supplies CHUNK_CACHE_V1 input identity. Successful chunks are decoded once with ffprobe,
then receive atomic receipts in <output stem>.run_manifest.json. A retry reuses only matching bytes, frame ranges,
timing, dimensions and QC files. Auto mode retains that run's partition while adapting worker concurrency.
Unreceipted older parts render once; legacy renderers without the protocol retain their existing behavior.

Resume (2026-10-12): a renderer whose plan stage prints a `CHUNK_CACHE_V1` line followed by a JSON object
`{"identity": <sha256>, "fps": 30, "frames": <body frames>, "width": W, "height": H}` opens the reuse path.
run_chunks then writes a <stem>.run_manifest.json in the plan folder recording the run's identity, its chunk
partition and, per finished chunk, the exact range it was rendered with, its expected frame count, the file's
size/SHA256 and a passing ffprobe. On a retry (a crashed finish, a killed run) every chunk that still matches its
receipt - same identity, same range, same SHA - is kept, and only the missing, corrupt or unreceipted parts are
re-rendered. A saved partition is reused as-is while `--chunks` is auto, so a change in free RAM never reshuffles
the ranges under a half-finished render (the number of parts and the worker concurrency are separate). A renderer
with no `CHUNK_CACHE_V1` line (or no `--plan`) is unchanged: no manifest, no reuse, no ffprobe.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import namedtuple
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
# the renderer's plan stage prints this line (with a JSON object) when it can vouch for a stable chunk identity
PROTOCOL_TAG = "CHUNK_CACHE_V1"
Job = namedtuple("Job", "i a b name")


def _copies(script):
    """Part copies on disk: house_longform.py finishes through a concat demuxer (one), the older ones copy first."""
    return 1 if Path(script).name == "house_longform.py" else 2


def disk_need_window_gb(dur, window, script):
    """Scratch space a render needs when only `window` s of the body still has to be written (a resume keeps its
    parts): `dur` is the body length (finish encodes all of it), `window` the part seconds not already on disk."""
    return window * _copies(script) * PART_MB_PER_S / 1000 + dur * 3 * FINISH_MB_PER_S / 1000 + 1.0


def disk_need_gb(dur: float, script: str) -> float:
    """Scratch space a full render of a `dur` s body needs in the renderer's folder (parts + finish), in GB."""
    return disk_need_window_gb(dur, dur, script)

# Measured 2026-09-29 on the nurse render, one chunk with the caps below: python 0.99 GB committed / 0.55 GB in
# RAM, ffmpeg 0.25 GB in RAM, 4 threads, ~110 ms a frame. Without the caps numpy's OpenBLAS reserves ~0.8 GB per
# process for 24 threads the renderers never use, and OpenCV starts 24 threads in every chunk; the chunks are
# the parallelism, so each gets 1 BLAS thread and 2 OpenCV threads.
# 2026-10-12: at 0.9 / 1.3 GB per chunk the auto size picked 8 chunks with 22 GB free and the machine ran out of
# memory twice (Claude Code reaped the render); 3 chunks rendered cleanly. Budget what was measured, cap at 4.
RAM_PER_CHUNK, COMMIT_PER_CHUNK = 2.5, 3.5
MAX_AUTO_CHUNKS = 4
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


def ram_per_chunk():
    """RAM_PER_CHUNK, or the measured figure in config/render_limits.json ("ram_per_chunk_gb"). Measured 2026-10-13 on
    the shotgun speaker-view render: one chunk's worker + decoder + encoder peaked near 1.5 GB, so the 2.5 GB default
    held a 6 GB-free machine to one chunk at 3 fps."""
    try:
        cfg = json.loads((Path(__file__).resolve().parents[2] / "config" / "render_limits.json").read_text("utf-8"))
        return float(cfg.get("ram_per_chunk_gb") or RAM_PER_CHUNK)
    except (OSError, ValueError):
        return RAM_PER_CHUNK


def auto_chunks():
    ram, commit = memory_gb()
    n = max(1, min(MAX_AUTO_CHUNKS, os.cpu_count() - 4, int((ram - 2.0) // ram_per_chunk()),
                   int((commit - 4.0) // COMMIT_PER_CHUNK)))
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


def protocol_of(stdout):
    """Accept the renderer's single-line versioned promise, or disable reuse."""
    for line in stdout.splitlines():
        if not line.startswith(PROTOCOL_TAG + " "):
            continue
        try:
            obj = json.loads(line[len(PROTOCOL_TAG):])
            identity, fps, frames = obj["identity"], float(obj["fps"]), obj["frames"]
            if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity):
                return None
            if not math.isfinite(fps) or fps <= 0 or type(frames) is not int or frames <= 0:
                return None
            for key in ("width", "height"):
                if obj.get(key) is not None and (type(obj[key]) is not int or obj[key] <= 0):
                    return None
            return {"identity": identity, "fps": fps, "frames": frames,
                    "width": obj.get("width"), "height": obj.get("height"),
                    "qc_required": obj.get("qc_required") is True}
        except (ValueError, TypeError, KeyError):
            return None
    return None


def expected_frames(a, b, fps, frames):
    """Frames a chunk [a, b) should hold: the renderer's own formula, clamped to the body's frame count."""
    return int(min(b * fps, frames)) - int(a * fps)


def sha256_file(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(block), b""):
            h.update(chunk)
    return h.hexdigest()


def _fps_of(rate):
    if not isinstance(rate, str) or "/" not in rate:
        return None
    num, den = rate.split("/", 1)
    try:
        num, den = float(num), float(den)
    except ValueError:
        return None
    return num / den if den else None


FFPROBE_ARGS = ["-v", "error", "-select_streams", "v:0", "-count_frames",
                "-show_entries", "stream=codec_type,width,height,avg_frame_rate,nb_read_frames", "-of", "json"]


def valid_probe(s, want_frames, want_w, want_h, want_fps):
    if not isinstance(s, dict) or s.get("codec_type") != "video":
        return False
    try:
        width, height, count = int(s["width"]), int(s["height"]), int(s["nb_read_frames"])
        fps = _fps_of(s.get("avg_frame_rate"))
        return (width > 0 and height > 0 and count == want_frames and fps is not None and
                math.isfinite(fps) and abs(fps - want_fps) < 0.0001 and
                (want_w is None or width == want_w) and (want_h is None or height == want_h))
    except (KeyError, TypeError, ValueError):
        return False


def probe_part(path, want_frames, want_w, want_h, want_fps):
    """ffprobe -count_frames the finished part and hand back its video stream, or None: a chunk can exit 0 with a
    truncated part. Reject a nonzero exit, any stderr, no video stream, or a width/height/frame count that does
    not match the promise."""
    try:
        p = subprocess.run(["ffprobe", *FFPROBE_ARGS, str(path)], capture_output=True, text=True,
                           timeout=max(60, want_frames / want_fps * 2))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0 or (p.stderr or "").strip():
        return None
    try:
        data = json.loads(p.stdout or "")
    except (ValueError, TypeError):
        return None
    streams = data.get("streams") if isinstance(data, dict) else None
    if not isinstance(streams, list) or not streams:
        return None
    s = streams[0]
    if not valid_probe(s, want_frames, want_w, want_h, want_fps):
        return None
    return s


def manifest_file(part_dir, stem):
    return part_dir / f"{stem}.run_manifest.json"


def load_manifest(path):
    if path is None or not Path(path).is_file():
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_manifest(path, data):
    """Write the run manifest atomically: a kill leaves the previous manifest (and its receipts) intact."""
    if path is None:
        return
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def make_jobs(dur, n, stem):
    """Split [0, dur] into n equal parts. a/b are rounded to the 3 decimals actually passed to the renderer."""
    step = math.ceil(dur / n * 10) / 10
    return [Job(i, round(i * step, 3), round(min(dur, (i + 1) * step), 3), f"{stem}_p{i:02d}.mp4")
            for i in range(n) if i * step < dur]


def jobs_from_partition(partition, stem):
    return [Job(i, float(a), float(b), str(name)) for i, (a, b, name) in enumerate(partition)]


def partition_of(manifest):
    """The (a, b, name) triples a compatible manifest saved, or None."""
    part = manifest.get("partition")
    if not isinstance(part, list) or not part:
        return None
    try:
        result = [(float(a), float(b), str(name)) for a, b, name in part]
        end = 0.0
        for i, (a, b, name) in enumerate(result):
            if (not math.isfinite(a) or not math.isfinite(b) or a != end or b <= a or
                    name != f"{manifest.get('stem')}_p{i:02d}.mp4"):
                return None
            end = b
        if abs(end - math.ceil(manifest["frames"] / manifest["fps"] * 1000) / 1000) > 0.00001:
            return None
        return result
    except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
        return None


def reusable(manifest, job, proto, part_dir):
    """True only for a chunk whose receipt proves the same renderer identity and range, and whose file still has
    the receipt's size and SHA256 (so a validated, un-touched part is kept without a second full decode)."""
    chunks = manifest.get("chunks")
    entry = chunks.get(job.name) if isinstance(chunks, dict) else None
    if not isinstance(entry, dict) or entry.get("identity") != proto["identity"]:
        return False
    if entry.get("a") != job.a or entry.get("b") != job.b:
        return False
    if entry.get("frames") != expected_frames(job.a, job.b, proto["fps"], proto["frames"]):
        return False
    probe = entry.get("probe")
    if not valid_probe(probe, entry["frames"], proto.get("width"), proto.get("height"), proto["fps"]):
        return False
    path = part_dir / job.name
    if not path.is_file() or entry.get("bytes") != path.stat().st_size:
        return False
    try:
        if proto.get("qc_required"):
            qc = path.with_name(path.name + ".qc.json")
            if not qc.is_file() or entry.get("qc_sha256") != sha256_file(qc):
                return False
        return entry.get("sha256") == sha256_file(path)
    except OSError:
        return False


def cached_window(manifest, proto, part_dir):
    """Seconds of the body whose parts a saved, compatible run already finished and validated, or None when the
    manifest is absent or was written for another renderer identity (then a full render is needed)."""
    if proto is None or not part_dir:
        return None
    part = partition_of(manifest)
    if not part or manifest.get("identity") != proto["identity"] \
            or manifest.get("fps") != proto["fps"] or manifest.get("frames") != proto["frames"]:
        return None
    jobs = jobs_from_partition(part, "")
    return sum(j.b - j.a for j in jobs if reusable(manifest, j, proto, part_dir))


def run_parts(script, jobs, parallel, logdir, extra=(), part_dir=None, on_success=None):
    """jobs: [(i, a, b, name)] -> names that failed. `extra` goes to every chunk; with `part_dir` a chunk only
    counts when its part file is there."""
    failed, running, queue = [], [], list(jobs)
    try:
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
                if ok and on_success is not None:
                    ok = on_success(Job(*job))
                print(f"  part {job[0]:2d} {'ok' if ok else 'FAILED (rc %s)' % pr.returncode}", flush=True)
                if not ok:
                    failed.append(job)
    finally:
        # Interrupted orchestration must not leave chunk encoders writing behind
        # the next retry. Completed chunks have already received atomic receipts.
        for pr, log, _ in running:
            try:
                pr.kill()
                pr.wait()
            except OSError:
                pass
            finally:
                log.close()
    return failed


def corrupt_tile_failures(jobs, logdir):
    """These failures need a repaired input; lowering concurrency cannot fix a bad JPEG."""
    return [job for job in jobs
            if BAD_LOG.search((logdir / f"{job[3]}.log").read_text(errors="replace"))]


def receipt_pass(jobs_run, failed, *, cache, manifest, mpath, part_dir, proto):
    """ffprobe the chunks whose child just succeeded and, only when it passes, write their receipt (the manifest
    is saved after every chunk, so a later crash or a failed finish keeps the parts already done)."""
    if not cache:
        return list(failed)
    still = list(failed)
    for job in jobs_run:
        if job in failed:
            continue
        path = part_dir / job.name
        want = expected_frames(job.a, job.b, proto["fps"], proto["frames"])
        probe = probe_part(path, want, proto.get("width"), proto.get("height"), proto["fps"])
        qc_sha = None
        if proto.get("qc_required"):
            qc = path.with_name(path.name + ".qc.json")
            try:
                if not isinstance(json.loads(qc.read_text(encoding="utf-8")), list):
                    raise ValueError("QC must be a list")
                qc_sha = sha256_file(qc)
            except (OSError, ValueError):
                probe = None
        if probe is None:
            print(f"  part {job.i:2d}: {job.name} failed media validation (ffprobe) - not cached", flush=True)
            still.append(job)
            continue
        manifest.setdefault("chunks", {})[job.name] = {
            "identity": proto["identity"], "a": job.a, "b": job.b, "frames": want,
            "bytes": path.stat().st_size, "sha256": sha256_file(path), "probe": probe, "qc_sha256": qc_sha}
        save_manifest(mpath, manifest)
    return still


def _disk_gate(part_dir, dur, script, window):
    free = shutil.disk_usage(part_dir).free / 1e9
    need = disk_need_window_gb(dur, window, script)
    print(f"disk: {free:.1f} GB free in {part_dir}, ~{need:.1f} GB needed for a {dur:.0f} s body", flush=True)
    if free < need:
        sys.exit(f"not enough disk: {free:.1f} GB free in {part_dir}, a {dur:.0f} s body needs ~{need:.0f} GB "
                 "(parts + finish). Free space there or render in a work folder on a bigger drive "
                 "(boyd house DIR --stage render --workdir \"D:/Boyd Clips/house_work\").")


def main(argv=None):
    ap = argparse.ArgumentParser(allow_abbrev=False)     # no prefix matching: unknown args belong to the renderer
    ap.add_argument("script")
    ap.add_argument("--out", required=True)
    ap.add_argument("--chunks", type=int, default=0, help="0 = size from free RAM and cores")
    ap.add_argument("--video-only", action="store_true", help="stop after the chunks (no finish stage)")
    ap.add_argument("--preflight", action="store_true",
                    help="only run the plan stage and the disk check (exit 0 = there is room), render nothing")
    a, extra = ap.parse_known_args(argv)                  # extra (e.g. --plan PATH) goes to every renderer stage
    if a.chunks < 0:
        ap.error("--chunks must be zero (auto) or positive")
    script = str(Path(a.script).resolve())
    part_dir = plan_folder(extra)
    plan = subprocess.run(child(script, "plan", *extra), capture_output=True, text=True,
                          env=dict(CHILD_ENV, BOYD_CHUNK_IDENTITY="1"))
    dur = plan_duration(plan.stdout) if plan.returncode == 0 else None
    if dur is None:
        sys.exit(f"plan stage gave no duration (rc {plan.returncode}):\n" + plan.stdout[-2000:] + plan.stderr[-2000:])
    proto = protocol_of(plan.stdout) if plan.returncode == 0 else None
    # reuse needs the renderer's promise and the plan folder it writes its parts into; otherwise: old behaviour
    cache = proto is not None and part_dir is not None and part_dir.is_dir()
    if cache:
        # The human duration line is rounded to tenths. End at or beyond the last
        # real frame, in the exact millisecond precision sent to the renderer.
        dur = math.ceil(proto["frames"] / proto["fps"] * 1000) / 1000

    stem = Path(a.out).stem
    mpath = manifest_file(part_dir, stem) if cache else None
    manifest = load_manifest(mpath) if cache else {}

    if a.preflight:
        if part_dir is not None:                          # only the parts still to write + the finish
            if cache and a.chunks:
                requested = make_jobs(dur, a.chunks, stem)
                kept = sum(j.b - j.a for j in requested if reusable(manifest, j, proto, part_dir))
            else:
                kept = cached_window(manifest, proto, part_dir) if cache else None
            _disk_gate(part_dir, dur, script, dur if kept is None else dur - kept)
        print(f"preflight ok: {dur:.1f} s body", flush=True)
        return

    mpart = partition_of(manifest) if cache else None
    compatible = bool(mpart) and manifest.get("identity") == proto["identity"] \
        and manifest.get("fps") == proto["fps"] and manifest.get("frames") == proto["frames"]

    if a.chunks:
        jobs = make_jobs(dur, a.chunks, stem)             # an explicit count may choose a new partition
    elif compatible:
        jobs = jobs_from_partition(mpart, stem)           # auto keeps the partition a half-finished run saved
    else:
        jobs = make_jobs(dur, auto_chunks(), stem)
    names = {j.name for j in jobs}

    kept = {j.name: j for j in jobs if cache and reusable(manifest, j, proto, part_dir)}
    todo = [j for j in jobs if j.name not in kept]

    if cache:                                            # persist the partition up front so a crash still resumes it
        carry = manifest.get("chunks") if compatible and isinstance(manifest.get("chunks"), dict) else {}
        manifest = {"stem": stem, "identity": proto["identity"], "fps": proto["fps"], "frames": proto["frames"],
                    "partition": [[j.a, j.b, j.name] for j in jobs],
                    "chunks": {k: v for k, v in carry.items() if k in kept}}
        save_manifest(mpath, manifest)
    if part_dir is not None:                             # count only the parts still to write, not the kept ones
        _disk_gate(part_dir, dur, script, sum(j.b - j.a for j in todo) if cache else dur)

    target = (a.chunks or auto_chunks()) if cache else len(jobs)
    parallel = max(1, min(len(jobs), target))            # parts != workers: a saved partition does not resize
    logdir = (part_dir / "chunk_logs") if part_dir else Path(os.environ.get("TEMP", ".")) / "run_chunks_logs"
    logdir.mkdir(exist_ok=True)
    t0 = time.time()
    print(f"{dur:.1f} s of body in {len(jobs)} chunks, {len(todo)} to render at {parallel} at once (logs: {logdir})",
          flush=True)
    if kept:
        print(f"resuming: {len(kept)} of {len(jobs)} chunks kept (receipt + SHA256 match)", flush=True)
    def record_success(job):
        return not receipt_pass([job], [], cache=True, manifest=manifest, mpath=mpath,
                                part_dir=part_dir, proto=proto)

    callbacks = {"on_success": record_success} if cache else {}
    failed = run_parts(script, todo, parallel, logdir, extra, part_dir, **callbacks)
    corrupt = corrupt_tile_failures(failed, logdir)
    for par in (max(1, len(todo) // 2), 1):              # retry crashed chunks with fewer at once
        failed = [job for job in failed if job not in corrupt]
        if not failed:
            break
        print(f"retrying {len(failed)} chunk(s), {par} at once", flush=True)
        failed = run_parts(script, failed, par, logdir, extra, part_dir, **callbacks)
        corrupt.extend(job for job in corrupt_tile_failures(failed, logdir) if job not in corrupt)
    failed = corrupt + [job for job in failed if job not in corrupt]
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
