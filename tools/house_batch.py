"""Run the existing reviewed long-form batch without model-driven polling.

Only <case>.ready entries are eligible. A failure is held until that ready file
is touched again after repair. Completion requires the command to succeed and
the finished video to contain readable video and audio streams.

Stages (2026-10-12): render (--no-watch), then a checkpoint bound to the plan
and the words_large.json the renderer read, then the watch-back, then the case
finisher. A watch-back that cannot run holds the case with the render kept, so
a requeue only watches again; a REVISE verdict holds the case for editorial
review (no re-render, never approved); a finisher retry reuses the watch-back.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips.house import (WATCH_REVISE_RC, WATCH_NOT_REVIEWED_RC, file_sha256,
                            owner_hold, plan_fingerprint, render_provenance, watch_cmd)
from boydclips.llm import model_vision_enabled
from boydclips.process import run_process


class QueueBusy(OSError):
    """Another worker holds the queue lock."""


class EditorialHold(RuntimeError):
    """The watch-back asked for another edit: a person decides, the render is kept."""


def write_record(path, record):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def queue_lock(batch):
    """The OS releases this lock even if the worker is killed."""
    import msvcrt
    with (batch / "render_queue.lock").open("a+b") as fh:
        if fh.seek(0, 2) == 0:
            fh.write(b"0")
            fh.flush()
        fh.seek(0)
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise QueueBusy(f"another batch worker holds {batch / 'render_queue.lock'}") from exc
        try:
            yield
        finally:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


def read_record(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def readable_media(path):
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        p = run_process(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration:stream=codec_type", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=30)
        data = json.loads(p.stdout)
        kinds = {s.get("codec_type") for s in data.get("streams", [])}
        return p.returncode == 0 and {"video", "audio"} <= kinds and float(data["format"]["duration"]) > 0
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return False


def active_render():
    cmd = ("$p=Get-CimInstance Win32_Process -Filter \"name='python.exe'\"; "
           "if ($p | Where-Object {$_.CommandLine -match "
           "'--stage render|run_chunks[.]py|house_longform[.]py (video|finish)|house_arc[.]py'}) "
           "{exit 0} else {exit 1}")
    p = run_process(["powershell", "-NoProfile", "-Command", cmd],
                       capture_output=True, timeout=20)
    if p.returncode not in (0, 1):
        raise RuntimeError("Could not check active renders; no second render was started")
    return p.returncode == 0


def render_identity(hdir):
    """What a render was made from: the plan's decisions and the exact words_large.json the renderer reads.
    A missing words file has no identity, so nothing is reused against it."""
    words = hdir / "words_large.json"
    try:
        words_sha = hashlib.sha256(words.read_bytes()).hexdigest()
    except OSError:
        words_sha = None
    return {"plan": plan_fingerprint(read_record(hdir / "EDIT_PLAN.json")), "words_sha256": words_sha}


def checkpoint_valid(cache, identity):
    if not identity["words_sha256"] or cache.get("plan") != identity["plan"] \
            or cache.get("words_sha256") != identity["words_sha256"]:
        return False
    final = Path(cache.get("final", ""))
    if not readable_media(final):
        return False
    try:
        proof = render_provenance(final)
        return proof["plan"] == identity["plan"] and proof["words_sha256"] == identity["words_sha256"] \
            and (not cache.get("final_sha256") or cache["final_sha256"] == proof["final_sha256"])
    except (OSError, ValueError):
        return False


def stitch_provenance(final):
    """Validate the existing assembly receipt's recipe and distinct actual input bytes.

    Legacy size/mtime records are useful history, but cannot establish original source byte hashes.
    No source hash is inferred or minted here for an older assembled final.
    """
    if owner_hold(final):
        raise ValueError("Nathan HOLD: assembled story excluded")
    final = Path(final)
    record = read_record(final.with_name(final.name + ".timeline.json"))
    if not record.get("final_sha256") or record["final_sha256"] != file_sha256(final):
        raise ValueError("assembled final has no matching byte-bound timeline")
    if not record.get("arc") or not record.get("arc_sha256"):
        raise ValueError("assembled final has no arc recipe binding")
    arc_path = Path(record["arc"])
    if owner_hold(arc_path):
        raise ValueError("Nathan HOLD: arc recipe excluded")
    if file_sha256(arc_path) != record["arc_sha256"]:
        raise ValueError("arc recipe changed since assembly")
    recipe = read_record(arc_path)
    sources = record.get("source_sha256")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("assembly source byte binding is unavailable; legacy metadata remains historical")

    def path_key(path):
        return os.path.normcase(str(Path(path).resolve()))

    def recipe_path(value):
        value = Path(value)
        return value if value.is_absolute() else arc_path.parent / value

    required = set()
    for part in record.get("parts") or []:
        if not part.get("file"):
            raise ValueError("assembly part has no source file")
        required.add(path_key(part["file"]))
        stamp = part.get("stamp") or {}
        required.update(path_key(stamp[k]) for k in ("timeline", "plan", "words", "sidecar") if stamp.get(k))
        if stamp.get("sidecar"):
            base = Path(stamp["sidecar"]).parent
            for value in stamp.get("inputs") or {}:
                value = Path(value)
                required.add(path_key(value if value.is_absolute() else base / value))
        if stamp.get("plan"):
            side_records = Path(stamp["plan"]).with_name("RECORDS.json")
            if owner_hold(side_records):
                raise ValueError("Nathan HOLD: case record source excluded before reading")
            if side_records.is_file():
                required.add(path_key(side_records))
        provenance = (part.get("identity") or {}).get("from", "").split("#", 1)[0]
        if provenance.lower().endswith(".json") and path_key(provenance) != path_key(arc_path):
            required.add(path_key(provenance))
    if not required:
        raise ValueError("assembly receipt has no parts to bind")
    for part in recipe.get("parts") or []:
        for name in ("file", "render", "timeline", "plan", "words", "records"):
            if isinstance(part.get(name), str):
                required.add(path_key(recipe_path(part[name])))
        audio = part.get("audio") or {}
        if isinstance(audio, dict) and audio.get("file"):
            required.add(path_key(recipe_path(audio["file"])))
    for overlay in list(recipe.get("overlays") or []) + list(record.get("overlays") or []):
        if overlay.get("file"):
            required.add(path_key(recipe_path(overlay["file"])))
    bound = {path_key(path) for path in sources}
    if required - bound:
        raise ValueError("unbound stitch inputs: " + ", ".join(sorted(required - bound)))
    for path, digest in sources.items():
        if owner_hold(path):
            raise ValueError("Nathan HOLD: stitch source excluded before reading")
        if not isinstance(digest, str) or file_sha256(path) != digest:
            raise ValueError(f"stitch source changed or is missing: {path}")
    return {"arc": str(arc_path), "arc_sha256": record["arc_sha256"], "source_sha256": sources}


def candidate_valid(done, identity):
    """An existing candidate can wait for review without starting another render.

    This is byte/provenance reuse, not editorial approval or a decode/quality assertion.
    An incomplete candidate explicitly records unfinished checks and a missing phone copy.
    """
    if done.get("status") not in ("candidate", "rendered") or done.get("plan") != identity["plan"] \
            or not identity["words_sha256"] or done.get("words_sha256") != identity["words_sha256"]:
        return False
    if done.get("assembly_binding") == "unknown":
        return False
    if done.get("technical_status") == "FAIL":
        return False
    try:
        final = Path(done.get("final", ""))
        if not done.get("final_sha256") or not readable_media(final) \
                or file_sha256(final) != done["final_sha256"]:
            return False
        source = Path(done.get("source_final", ""))
        proof = render_provenance(source)
        if proof["plan"] != identity["plan"] or proof["words_sha256"] != identity["words_sha256"] \
                or proof["final_sha256"] != done.get("source_final_sha256"):
            return False
        stitch = stitch_provenance(final)
        if done.get("arc") != stitch["arc"] or done.get("arc_sha256") != stitch["arc_sha256"] \
                or done.get("source_sha256") != stitch["source_sha256"]:
            return False
        if done.get("assembly") == "incomplete" and done.get("technical_status") == "CHECKS_INCOMPLETE":
            return True
        phone = Path(done.get("phone") or "")
        return bool(done.get("phone_sha256")) and readable_media(phone) \
            and file_sha256(phone) == done["phone_sha256"]
    except (OSError, ValueError):
        return False


def archive_record(path):
    if path.is_file():
        historical = path.with_name(path.name + ".previous." + file_sha256(path)[:16])
        if historical.exists():
            path.unlink()
        else:
            os.replace(path, historical)


def measurement_signature(final):
    timeline = final.with_name(final.name + ".timeline.json")
    if not timeline.is_file():
        return None
    stat = timeline.stat()
    return (stat.st_mtime_ns, stat.st_ctime_ns, file_sha256(timeline))


def current_measurement(final, previous_signature=None):
    timeline = final.with_name(final.name + ".timeline.json")
    if not timeline.is_file() or measurement_signature(final) == previous_signature:
        return {}
    record = read_record(timeline)
    if not record.get("final_sha256") or record["final_sha256"] != file_sha256(final):
        return {}
    return record.get("measured") or {}


def pending(batch):
    for ready in sorted(batch.glob("*.ready"), key=lambda p: p.stat().st_mtime):
        key = ready.stem
        if owner_hold(key):
            continue
        if (batch / f"{key}.skip").exists():
            continue
        done = read_record(batch / f"{key}.rendered")
        if done.get("assembly_binding") == "unknown":
            # Missing original input hashes require verification, not an automatic rebuild of preserved media.
            continue
        ident = render_identity(ROOT / "out" / "review" / f"{key}_house")
        if candidate_valid(done, ident):
            continue
        failed = batch / f"{key}.failed"
        if failed.exists() and failed.stat().st_mtime >= ready.stat().st_mtime:
            continue
        yield key


def render_case(batch, key, work_root):
    if owner_hold(key):
        print(f"Nathan HOLD: {key} excluded; no case files read or changed")
        return False
    hdir = ROOT / "out" / "review" / f"{key}_house"
    old_work = work_root / hdir.name / hdir.name
    render_root = work_root / hdir.name if (old_work / "EDIT_PLAN.json").is_file() else work_root
    ident = render_identity(hdir)
    fingerprint = ident["plan"]
    done_path = batch / f"{key}.rendered"
    if read_record(done_path).get("assembly_binding") == "unknown":
        print(f"Candidate {key}: original assembly binding unknown; preserved, not automatically remade")
        return False
    log_path = batch / f"{key}.render.log"
    cache_path = batch / f"{key}.house-rendered.json"
    cache = read_record(cache_path)
    stage = "render"
    try:
        with log_path.open("a", encoding="utf-8") as log:
            def run(cmd, allowed=(0,)):
                p = run_process(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                   env=dict(os.environ, PYTHONUNBUFFERED="1"))
                if p.returncode not in allowed:
                    raise RuntimeError(f"exit {p.returncode}; see {log_path}")
                return p.returncode

            if not ident["words_sha256"]:
                raise RuntimeError(f"{hdir / 'words_large.json'} is missing; nothing to render from")
            if not checkpoint_valid(cache, ident):
                # Reuse existing narration. A missing paid asset holds this case;
                # this repair worker never authorizes new voice or image spend.
                run([sys.executable, "-m", "boydclips.cli", "house", str(hdir), "--stage", "render",
                     "--workdir", str(render_root), "--no-watch", "--no-revise"])
                rec = read_record(hdir / "RENDER.json")
                final = Path(rec.get("final", str(hdir / "house_longform.mp4")))
                if not readable_media(final):
                    raise RuntimeError("Render command exited 0 without readable finished video and audio")
                cache = {**ident, "final": str(final), "work_root": str(render_root),
                         "rendered": time.strftime("%Y-%m-%d %H:%M:%S")}
            final = Path(cache["final"])
            stage = "provenance"
            proof = render_provenance(final, hdir)
            # A legacy verdict is history until it is bound to the actual rendered bytes.
            if not cache.get("final_sha256") and cache.get("watch"):
                cache.setdefault("watch_history", []).append(cache.pop("watch"))
            cache["final_sha256"] = proof["final_sha256"]
            write_record(cache_path, cache)
            # The watch-back of exactly this checkpointed body; a ship verdict is
            # kept so a finisher retry never watches (or pays for) it again.
            seen = cache.get("watch") or {}
            sheet = hdir / "_watch" / "WATCH.txt"
            vision = model_vision_enabled()
            stage = "review"
            if vision and seen.get("final") == str(final) and seen.get("verdict") == "revise":
                raise EditorialHold(f"watch-back says REVISE for this render; editorial review required ({sheet}). "
                                    "The render is kept; edit the plan to render again")
            reusable_review = seen.get("final") == str(final) \
                and seen.get("final_sha256") == proof["final_sha256"] \
                and seen.get("verdict") == ("ship" if vision else "not_reviewed")
            if not reusable_review:
                if seen:
                    cache.setdefault("watch_history", []).append(seen)
                try:
                    rc = run(watch_cmd(hdir, final), allowed=(0, WATCH_REVISE_RC, WATCH_NOT_REVIEWED_RC))
                except RuntimeError as exc:
                    raise RuntimeError(f"watch-back could not run ({exc}); render kept at {final}, "
                                       "requeue to watch again") from exc
                # The current disabled policy never promotes an older model opinion to approval.
                verdict = "not_reviewed" if not vision or rc == WATCH_NOT_REVIEWED_RC \
                    else "ship" if rc == 0 else "revise"
                cache["watch"] = {"verdict": verdict, "final": str(final),
                                  "final_sha256": proof["final_sha256"],
                                  "sheet": str(sheet), "watched": time.strftime("%Y-%m-%d %H:%M:%S")}
                write_record(cache_path, cache)
                if vision and rc == WATCH_REVISE_RC:
                    raise EditorialHold(f"watch-back says REVISE; editorial review required ({sheet}). "
                                        "The render is kept; edit the plan to render again")
            # The existing case finisher adds its sourced outcome and phone copy.
            # The two-day dead-bodies arc needs its separate stitch, never a
            # standalone July 29 export labelled as the complete story.
            if "-2mn6E0yv4I" in key or "KWyT3gIkj_o" in key:
                raise RuntimeError("Hearing rendered; the July 28 + July 29 arc stitch is still required")
            # bathroom stall (2026-10-12): Aug 28 2025 + Feb 25 2026 segment + Mar 2 2026 ruling are one arc
            # (batch/arc_build.py bathroom); a standalone 2-minute finish of either hearing is not the video
            if "Z6phbUCpiZY" in key or "fD4If16-cpA" in key:
                raise RuntimeError("Hearing rendered; the bathroom-stall arc stitch (arc_build.py bathroom) is still required")
            stage = "finish"
            expected_final = batch / key / f"{key}_final.mp4"
            previous_measurement = measurement_signature(expected_final)
            finish_rc = run([sys.executable, str(batch / "finish_case.py"), key], allowed=(0, 1))
            final = batch / key / f"{key}_final.mp4"
            phone = batch / key / f"{key}_small.mp4"
            measurement = current_measurement(final, previous_measurement)
            incomplete = finish_rc != 0 and measurement.get("technical_status") == "CHECKS_INCOMPLETE" \
                and readable_media(final)
            if measurement.get("technical_status") == "FAIL":
                raise RuntimeError("Final measurement reports a definite technical failure")
            if finish_rc and not incomplete:
                raise RuntimeError(f"Finisher exit {finish_rc}; see {log_path}")
            if not readable_media(final) or (not incomplete and not readable_media(phone)):
                raise RuntimeError("Finisher exited 0 without readable final and phone copy")
            stage = "stitch_provenance"
            stitch = stitch_provenance(final)
            watch = (cache.get("watch") or {}).get("verdict", "not_reviewed")
            write_record(done_path, {"status": "candidate", "plan": fingerprint,
                                    "words_sha256": ident["words_sha256"], "final": str(final),
                                    "final_sha256": file_sha256(final),
                                    "source_final": cache["final"],
                                    "source_final_sha256": proof["final_sha256"],
                                    **stitch,
                                    "phone": str(phone) if not incomplete else None,
                                    "phone_sha256": file_sha256(phone) if not incomplete else None,
                                    "assembly": "incomplete" if incomplete else "complete",
                                    "assembly_binding": "bound",
                                    "technical_status": measurement.get("technical_status", "CHECKS_INCOMPLETE"),
                                    "technical_scope": measurement.get("verification_scope",
                                        "No current measured receipt; readable stream metadata only, decode and quality unverified"),
                                    "unknown_joins": measurement.get("unknown_joins", []),
                                    "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "watch": watch, "watch_history": cache.get("watch_history", []),
                                    "editorial_review": "required", "approval": "not_granted"})
        archive_record(batch / f"{key}.failed")
        return True
    except (OSError, RuntimeError) as exc:
        # An old success marker cannot survive a failed new attempt.
        if done_path.exists():
            archive_record(done_path)
        held = {"status": "held", "stage": stage, "reason": str(exc), "plan": fingerprint}
        if isinstance(exc, EditorialHold):
            held.update(watch="revise", editorial_review="required")
        write_record(batch / f"{key}.failed", held)
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", type=Path, required=True)
    ap.add_argument("--work-root", type=Path, default=Path("D:/Boyd Clips/house_work"))
    ap.add_argument("--once", action="store_true", help="process at most one eligible case")
    args = ap.parse_args(argv)
    try:
        return run_queue(args)
    except QueueBusy as exc:
        print(f"house_batch: {exc}; not started")
        return 75


def run_queue(args):
    with queue_lock(args.batch):
        while True:
            if active_render():
                if args.once:
                    return 75
                time.sleep(30)
                continue
            key = next(pending(args.batch), None)
            if key is None:
                counts = {"candidate_receipts": 0, "review_pending": 0, "held": 0, "binding_unknown": 0,
                          "technical_incomplete": 0, "owner_excluded": 0}
                for ready in args.batch.glob("*.ready"):
                    if owner_hold(ready.stem):
                        counts["owner_excluded"] += 1
                        continue
                    done = read_record(args.batch / f"{ready.stem}.rendered")
                    counts["binding_unknown"] += done.get("assembly_binding") == "unknown"
                    if done.get("status") == "candidate":
                        counts["candidate_receipts"] += 1
                        counts["review_pending"] += done.get("editorial_review") == "required"
                        counts["technical_incomplete"] += done.get("technical_status") in ("CHECKS_INCOMPLETE", "NOT_REVERIFIED")
                    if (args.batch / f"{ready.stem}.failed").exists():
                        counts["held"] += 1
                summary = "QUEUE IDLE (not acceptance): " + json.dumps(counts, sort_keys=True)
                print(summary)
                with (args.batch / "STATUS.txt").open("a", encoding="utf-8") as fh:
                    fh.write(summary + "\n")
                return 0
            ok = render_case(args.batch, key, args.work_root)
            with (args.batch / "STATUS.txt").open("a", encoding="utf-8") as fh:
                fh.write(f"{key} {'CANDIDATE_REVIEW_PENDING' if ok else 'HELD'} {time.strftime('%H:%M:%S')}\n")
            if args.once:
                return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
