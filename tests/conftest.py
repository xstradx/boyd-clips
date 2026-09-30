"""Suite-wide guard: tests never launch a real headless `claude -p`.

Since 2026-09-29 every render ends with tools/package_case.py writing a case
file through `claude -p`, so any test that drives the pipeline end to end would
spend real model calls and minutes per test (about 20 did). The guard answers
those calls with a failure, which package_case already treats as non-fatal.
A test that wants to exercise the call patches subprocess.run itself.
"""
import subprocess

_real_run = subprocess.run


def _guarded_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and cmd and "claude" in str(cmd[0]).lower() and "-p" in cmd:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="headless claude blocked in tests")
    return _real_run(cmd, *args, **kwargs)


subprocess.run = _guarded_run
