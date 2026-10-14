"""One writer per hearing across run, house and packaging commands.

The parent passes its ownership to its own sequential child tools. Independent
commands must acquire the same file before changing a case. Stale locks are
never deleted automatically: a killed parent's children may still be running.
"""
from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_DIR = ROOT / "state" / "locks"
ENV = "BOYD_CASE_LOCKS"
_PATTERNS = [re.compile(r"^(?:\d{4}-\d{2}-\d{2}|undated)_([A-Za-z0-9_-]{11})_(\d+)(?:_|$)"),
             re.compile(r"^(?:\d{4}-\d{2}-\d{2}|undated)_(.+?)_(\d+)(?:_|$)")]


class CaseBusyError(RuntimeError):
    """Another process owns the requested hearing."""


def pid_alive(pid) -> bool | None:
    """True/False when the process can be checked, None when it cannot (no pid, no psutil).
    Never os.kill(pid, 0): on Windows that terminates the process."""
    try:
        import psutil
        return bool(psutil.pid_exists(int(pid)))
    except Exception:  # noqa: BLE001
        return None


def folder_key(folder: Path) -> str:
    folder = Path(folder).resolve()
    for pattern in _PATTERNS:
        match = pattern.match(folder.name)
        if match:
            return f"{match[1]}:{int(match[2])}"
    # Custom hand-made house folders are supported, but never share a lock
    # just because their leaf names happen to match.
    return "folder:" + hashlib.sha256(str(folder).casefold().encode()).hexdigest()[:24]


def _inherited() -> dict:
    try:
        value = json.loads(os.environ.get(ENV, "{}"))
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


@contextlib.contextmanager
def hold(key: str, directory: Path | None = None, *, inherit: bool = True):
    video, start = key.rsplit(":", 1)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video) or not re.fullmatch(r"[A-Za-z0-9_-]+", start):
        raise ValueError(f"invalid case key: {key!r}")
    directory = Path(directory or LOCK_DIR).resolve()
    path = directory / f"{video}_{start}.lock"
    slot = str(path).casefold()
    inherited = _inherited()
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        existing = {}
    if inherit and inherited.get(slot) and inherited[slot] == existing.get("token"):
        yield path
        return
    directory.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        owner = existing.get("pid")
        alive = pid_alive(owner)
        state = ("its process is running" if alive else
                 "its process has ENDED (crashed or killed): the lock is stale; check no ffmpeg child is still "
                 "writing, then delete the lock" if alive is False else "its owner is unknown")
        raise CaseBusyError(f"{key} is being produced by another run ({path}, pid {owner}: {state}); "
                            "wait for it to finish. Remove a stale lock only after checking its processes.") from None
    old_env = os.environ.get(ENV)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "case_key": key, "token": token}, handle)
        os.environ[ENV] = json.dumps({**inherited, slot: token})
        yield path
    finally:
        if old_env is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old_env
        # Never unlink a lock replaced by an operator or another process.
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("token") == token:
                path.unlink()
        except (OSError, ValueError):
            pass


def folder(folder: Path):
    return hold(folder_key(folder))


def command(argument: str):
    """Wrap an argparse command before its first write, retaining its CLI identity."""
    def decorate(func):
        @functools.wraps(func)
        def wrapped(args):
            try:
                with folder(Path(getattr(args, argument))):
                    return func(args)
            except CaseBusyError as exc:
                print(f"BUSY: {exc}")
                return 75
        return wrapped
    return decorate


def tool_main(main, target: Path):
    """Guard direct tools as well as their normal `boyd` command entry points."""
    try:
        with folder(target):
            return main()
    except CaseBusyError as exc:
        print(f"BUSY: {exc}")
        return 75
