"""`boyd package` loads tools/package_case.py by file; its sibling tools must import without PYTHONPATH=tools
(2026-10-08: "No module named feed_check")."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CODE = r"""
import importlib.util, sys
tools = sys.argv[1]
sys.path[:] = [p for p in sys.path if p.rstrip('\\/').lower() != tools.rstrip('\\/').lower()]
spec = importlib.util.spec_from_file_location('package_case', sys.argv[2])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
import feed_check
print('OK', feed_check.__file__)
"""


def test_package_case_finds_its_sibling_tools_with_only_src_on_the_path(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    out = subprocess.run([sys.executable, "-c", CODE, str(ROOT / "tools"), str(ROOT / "tools" / "package_case.py")],
                         capture_output=True, text=True, cwd=tmp_path, env=env)
    assert out.returncode == 0, out.stderr[-2000:]
    assert "OK" in out.stdout and "feed_check.py" in out.stdout
