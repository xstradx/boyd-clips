"""Prove the stranger-click critic agrees with Nathan on packaging he judged.

Held-out set: the crowbar thumbnails (2ke8yWbgfnk:5258, 2026-09-28). Nathan:
"the only one i think would even work is the 90 days in custdy one". None of
these words appear in CLICK_PROMPT's calibration examples, so this is a test,
not a recital. Pass = B >= CLICK_MIN and A, C, cover < CLICK_MIN.

Runs 3 times because the critic is a model call; every run must pass.
    python tools/prove_click_check.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips.analyze import Analyzer  # noqa: E402
from boydclips.config import load_config  # noqa: E402
from boydclips.locked_packaging import CLICK_MIN  # noqa: E402

CROWBAR = {
    "A": {"title": "Judge Boyd Calls Out Man Who Can't Find Probation but Finds Churches",
          "thumbnail_words": "WHY ARE YOU NOT REPORTING?"},
    "B": {"title": "Judge Boyd Sends Church Crowbar Man to 90 Days in Custody",
          "thumbnail_words": "90 DAYS IN CUSTODY"},
    "C": {"title": "Judge Boyd Asks Why Church Snacks Required a CROWBAR",
          "thumbnail_words": "CROWBAR FOR SNACKS"},
    "cover": {"short_title": "Judge Boyd Sends Church Crowbar Man to 90 Days in Custody",
              "thumbnail_words": "REQUIRE A CROWBAR?"},
}
WANT = {"A": False, "B": True, "C": False, "cover": False}


def main() -> int:
    analyzer = Analyzer(load_config())
    ok_all = True
    for run in range(3):
        res = analyzer.packaging_click_check(CROWBAR)
        row = []
        for k, want in WANT.items():
            score = int((res.get(k) or {}).get("score", 0))
            ok = (score >= CLICK_MIN) == want
            ok_all &= ok
            row.append(f"{k}={score}{'' if ok else '!'}")
        print(f"run {run + 1}: " + "  ".join(row))
    print("CLICK_CHECK_OK" if ok_all else "CLICK_CHECK_FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
