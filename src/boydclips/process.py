"""Bound owned child processes; stop their descendants on timeout or interruption."""
from __future__ import annotations

import os
import signal
import subprocess


def run_process(cmd, *, timeout=None, capture_output=False, **kwargs):
    if capture_output:
        if "stdout" in kwargs or "stderr" in kwargs:
            raise ValueError("capture_output cannot be combined with stdout/stderr")
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if os.name == "nt":
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    else:
        kwargs.setdefault("start_new_session", True)
    with subprocess.Popen(cmd, **kwargs) as child:
        try:
            stdout, stderr = child.communicate(timeout=timeout)
        except BaseException:
            # Only the PID just created here is eligible for termination.
            if os.name == "nt":
                try:
                    subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    pass  # still reap the owned parent and preserve the original error
            else:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if child.poll() is None:
                child.kill()
            try:
                child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                # A surviving descendant may still hold a pipe. Never wait forever.
                for stream in (child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()
            raise
        return subprocess.CompletedProcess(cmd, child.returncode, stdout, stderr)
