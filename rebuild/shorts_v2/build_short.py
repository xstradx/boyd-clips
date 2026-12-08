"""Entry point for the short lane alone (same engine as rebuild/build.py, --only short).
  python rebuild/shorts_v2/build_short.py --vid=ID --start S --end S [--plan plan.json] [--out DIR]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build  # noqa: E402

if __name__ == "__main__":
    sys.argv += ["--only", "short"]
    exec(compile(open(build.__file__, encoding="utf-8").read(), build.__file__, "exec"), {"__name__": "__main__", "__file__": build.__file__})
