"""The existing sequential case batch, with exact receipts and terminal status."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .config import ROOT
from .readiness import sha256_file
from .process import run_process


def write_status(path: Path, state: str, **fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"state": state, "pid": os.getpid(), **fields}, indent=2), encoding="utf-8")
    tmp.replace(path)


def process_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ctypes.get_last_error() == 5  # access denied is not proof of exit
        try:
            code = wintypes.DWORD()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def wait_for_parent(status: Path, *, timeout=5 * 3600, interval=10, alive=process_alive):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if status.is_file():
            rec = json.loads(status.read_text(encoding="utf-8"))
            if rec.get("state") == "complete":
                return
            if rec.get("state") in ("failed", "cancelled"):
                raise RuntimeError(f"parent batch {rec['state']}: {rec.get('error', status)}")
            if alive is not None and rec.get("pid") and not alive(rec["pid"]):
                raise RuntimeError("parent batch process stopped without a terminal status")
        time.sleep(interval)
    raise TimeoutError(f"parent batch did not finish before the deadline: {status}")


def validate_receipt(path: Path, requested: str) -> Path:
    rec = json.loads(path.read_text(encoding="utf-8"))
    results = rec.get("results") or []
    if rec.get("requested") != requested or len(results) != 1:
        raise ValueError("batch receipt does not identify exactly the requested case")
    result = results[0]
    review = Path(result["review_dir"])
    manifest = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    case = manifest["case"]
    video, second = requested.rsplit(":", 1)
    if (case["case_key"] != result["case_key"] or case["case_key"].rsplit(":", 1)[0] != video
            or not float(case["start_s"]) <= float(second) <= float(case["end_s"])):
        raise ValueError("batch output belongs to a different hearing")
    short = manifest.get("outputs", {}).get("short") or {}
    if not Path(short.get("file_path") or "").is_file():
        raise ValueError("batch produced no Short file")
    if manifest.get("sha256", {}).get("short.mp4") != sha256_file(Path(short["file_path"])):
        raise ValueError("Short bytes changed since the receipt; refusing to resume")
    return review


def run_batch(cases, log_path, *, after=None, approve_voice=False) -> int:
    """Each item is (VIDEO:SECOND, extra run flags). No glob or implicit retry."""
    log_path = Path(log_path).resolve()
    status = log_path.with_suffix(".status.json")
    write_status(status, "running", cases=[c[0] for c in cases])
    failures = []
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if after:
            wait_for_parent(Path(after).with_suffix(".status.json"))
        with log_path.open("a", encoding="utf-8", buffering=1) as log:
            def call(args, timeout=3 * 3600):
                log.write(time.strftime("%H:%M:%S ") + "RUN boyd " + " ".join(map(str, args)) + "\n")
                result = run_process([sys.executable, "-m", "boydclips.cli", *map(str, args)],
                                     cwd=str(ROOT), env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"),
                                     stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
                if result.returncode:
                    raise RuntimeError(f"{args[0]} exited {result.returncode}; see {log_path}")
            for requested, extra in cases:
                if not re.fullmatch(r"[A-Za-z0-9_-]+:[0-9]+(?:\.[0-9]+)?", requested):
                    raise ValueError(f"invalid requested case: {requested!r}")
                receipt = log_path.with_name(f"{log_path.stem}.{requested.replace(':', '_')}.receipt.json")
                try:
                    if not receipt.is_file():
                        call(["run", "--at", requested, "--short-only", "--receipt", receipt, *extra])
                    else:
                        log.write(f"RESUME saved Short receipt: {receipt}\n")
                    review = validate_receipt(receipt, requested)
                    call(["package", review])
                    call(["house", review, "--stage", "all", "--resume"])
                    if approve_voice:
                        call(["house", review, "--stage", "render", "--approve-voice",
                              "--workdir", "D:/Boyd Clips/house_work"], timeout=5 * 3600)
                    else:
                        log.write("PLAN READY: render requires the video's narration authorization.\n")
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                    failures.append({"case": requested, "error": str(exc)})
                    log.write(f"FAILED {requested}: {exc}\n")
            log.write("BATCH FAILED\n" if failures else "BATCH DONE\n")
        write_status(status, "failed" if failures else "complete", failures=failures)
        return 1 if failures else 0
    except BaseException as exc:
        write_status(status, "cancelled" if isinstance(exc, KeyboardInterrupt) else "failed",
                     error=f"{type(exc).__name__}: {exc}", failures=failures)
        raise
