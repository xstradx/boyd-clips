"""Fresh-process smoke tests, with controls proving import/network guards fail."""

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REAL_POPEN = subprocess.Popen

GUARDS = '''
import importlib.abc
import socket
import subprocess
import sys
class BlockImports(importlib.abc.MetaPathFinder):
    def __init__(self, prefix):
        self.prefix = prefix
    def find_spec(self, fullname, path=None, target=None):
        if fullname == self.prefix or fullname.startswith(self.prefix + "."):
            raise RuntimeError("blocked import: " + fullname)
def deny_external(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "subprocess.Popen", "os.system", "os.posix_spawn"}:
        raise RuntimeError("blocked external operation: " + event)
sys.addaudithook(deny_external)
'''


def run_isolated(code, cwd):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    with REAL_POPEN([sys.executable, "-c", GUARDS + code], cwd=cwd, env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8") as process:
        out, err = process.communicate(timeout=45)
        assert process.returncode == 0, out + err
    return out


def test_boundary_guards_reject_positive_controls(tmp_path):
    output = run_isolated('''
sys.meta_path.insert(0, BlockImports("boydclips"))
for operation in (
    lambda: __import__("boydclips"),
    lambda: socket.create_connection(("127.0.0.1", 1)),
    lambda: subprocess.run([sys.executable, "-c", "pass"]),
):
    try:
        operation()
    except RuntimeError as error:
        assert "blocked" in str(error)
    else:
        raise AssertionError("guard allowed a prohibited operation")
print("GUARDS_REJECTED_CONTROLS")
''', tmp_path)
    assert "GUARDS_REJECTED_CONTROLS" in output


def test_scout_imports_and_commands_need_no_boyd_or_external_calls(tmp_path):
    output = run_isolated('''
from pathlib import Path
sys.meta_path.insert(0, BlockImports("boydclips"))
import texas_case_scout
from texas_case_scout import cli, config, models, store, discovery, normalize, research, availability
assert not list(Path.cwd().iterdir()), "imports wrote files"
assert cli.main(["--db", "scout.db", "scout"]) == 0
candidate = models.CandidateCase(title="Synthetic boundary fixture")
with store.CandidateStore(Path("scout.db")) as database:
    database.save(candidate)
assert cli.main(["--db", "scout.db", "show", candidate.case_id]) == 0
assert cli.main(["--db", "scout.db", "refresh", candidate.case_id]) == 3
assert cli.main(["scout", "--queries"]) == 0
Path("research.json").write_text("[]")
assert cli.main(["--db", "scout.db", "research", "--input", "research.json"]) == 2
assert cli.main(["--db", "scout.db", "footage", "--input", "research.json"]) == 2
assert cli.main(["--db", "scout.db", "footage", "--queries", candidate.case_id]) == 2
assert not any(name.startswith("boydclips") for name in sys.modules)
print("SCOUT_OFFLINE_ISOLATED")
''', tmp_path)
    assert "SCOUT_OFFLINE_ISOLATED" in output


def test_boyd_imports_config_pipeline_startup_and_cli_help(tmp_path):
    output = run_isolated('''
import copy
from pathlib import Path
sys.meta_path.insert(0, BlockImports("texas_case_scout"))
from boydclips import analyze, cli, config, discover, llm, pipeline, publish, render, state
config.load_env = lambda: None
cfg = config.load_config()
data = copy.deepcopy(cfg._data)
data["paths"].update({"state_db": str(Path.cwd() / "boyd.db"),
                      "work": str(Path.cwd() / "work"),
                      "out": str(Path.cwd() / "out")})
instance = pipeline.Pipeline(config.Config(data))
assert instance._analyzer is None
assert instance.store.conn.execute("SELECT count(*) FROM dockets").fetchone()[0] == 0
instance.close()
try:
    cli.main(["--help"])
except SystemExit as result:
    assert result.code == 0
else:
    raise AssertionError("Boyd help did not exit normally")
assert not any(name.startswith("texas_case_scout") for name in sys.modules)
print("BOYD_STARTUP_OK")
''', tmp_path)
    assert "BOYD_STARTUP_OK" in output
