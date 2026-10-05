"""Suite-wide guard: tests never launch a real headless `claude -p`.

Since 2026-09-29 every render ends with tools/package_case.py writing a case
file through `claude -p`, so any test that drives the pipeline end to end would
spend real model calls and minutes per test (about 20 did). The guard answers
those calls with a failure, which package_case already treats as non-fatal.
A test that wants to exercise the call patches subprocess.run itself.
"""
import subprocess

_real_run = subprocess.run


_HOUSE_TOOLS = ("house_prep.py", "house_plan.py", "house_intro.py", "house_longform.py", "run_chunks.py")


def _guarded_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and cmd and "claude" in str(cmd[0]).lower() and "-p" in cmd:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="headless claude blocked in tests")
    # The house long-form tools (pipeline._house_plan with output.longform.house_edit on) transcribe, track and
    # render for minutes; pipeline tests driven by the real config would start them. Refused like claude -p.
    if isinstance(cmd, (list, tuple)) and any(str(x).replace("\\", "/").endswith(_HOUSE_TOOLS) for x in cmd[1:3]):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="house long-form tools blocked in tests")
    return _real_run(cmd, *args, **kwargs)


subprocess.run = _guarded_run


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _face_gate_passes_unless_a_test_says_otherwise(monkeypatch):
    """boydclips.face_gate asks a vision model (a headless claude call); tests get a pass unless they patch
    face_gate.check themselves."""
    try:
        from boydclips import face_gate
    except Exception:  # noqa: BLE001 - a broken import is the import tests' business
        return
    monkeypatch.setattr(face_gate, "check", lambda generated, sources, backend=None:
                        {"ok": True, "faces": [], "why": "", "version": "test"})


# The owned-process runner also launches house tools. Keep the same production
# guards when testing that path; no real model or long-form process in a test.
from boydclips import house as _guard_house, process as _guard_process
_real_owned_run = _guard_process.run_process


def _guarded_owned_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and any(str(x).replace("\\", "/").endswith(_HOUSE_TOOLS) for x in cmd[1:3]):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="house tools blocked in tests")
    if isinstance(cmd, (list, tuple)) and cmd and "claude" in str(cmd[0]).lower() and "-p" in cmd:
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="headless claude blocked in tests")
    return _real_owned_run(cmd, *args, **kwargs)


_guard_process.run_process = _guarded_owned_run
_guard_house.run_process = _guarded_owned_run
