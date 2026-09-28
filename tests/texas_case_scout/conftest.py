from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(autouse=True)
def no_external_calls(monkeypatch):
    """Scout tests use synthetic cases and may never reach external systems."""
    import socket
    import subprocess
    import urllib.request

    def denied(*args, **kwargs):
        raise AssertionError("external operation attempted in an offline Scout test")

    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(urllib.request, "urlopen", denied)
    # Boundary tests launch an audited Python interpreter via a saved Popen.
    monkeypatch.setattr(subprocess, "Popen", denied)
