"""The defendant-name words every title and thumbnail must avoid.

Standing rule (CLAUDE.md, 2026-09-28): no defendant names in titles. Used by
tools/package_case.py (through locked_packaging, which re-exports it), the
pipeline's case-file step and readiness. Moved out of locked_packaging.py
2026-09-29 when its long-form A/B/C route was retired.
"""
from __future__ import annotations

import re


def _name_terms(case: dict) -> tuple[str, ...]:
    name = str(case.get("defendant_name") or "")
    skip = {"state", "of", "texas", "v", "vs", "the", "jr", "sr", "ii", "iii"}
    return tuple(sorted({w for w in re.findall(r"[A-Za-z']+", name)
                         if len(w) > 2 and w.lower() not in skip}))


name_terms = _name_terms
