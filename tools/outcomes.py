"""Moved 2026-09-28: this is `boyd outcomes` now (src/boydclips/outcomes.py).

    python tools/outcomes.py [--no-fetch] [--since YYYY-MM-DD]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from boydclips.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(["outcomes", *sys.argv[1:]]))
