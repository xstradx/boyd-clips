"""What real viewers did: the channel's own YouTube Studio retention evidence.

research/AUDIENCE_LESSONS.md is written from Studio's "stayed to watch" and
retention curves for every posted Short, matched to the words and frames at
each cliff (tools/audience/, research/audience/<date>/). Its editor brief - the
block between the editor-brief markers - reaches the Short edit brain as
`audience_evidence`: evidence about what lost or kept viewers on this channel,
never a template (prompts/editorial_direction.md: "comparable audience results
next"). A missing or empty brief sends nothing; the edit never invents one.
"""
from __future__ import annotations

import re
from pathlib import Path

LESSONS = Path(__file__).resolve().parents[2] / "research" / "AUDIENCE_LESSONS.md"
_BRIEF = re.compile(r"<!--\s*editor-brief:start\s*-->(.*?)<!--\s*editor-brief:end\s*-->", re.S)


def editor_brief(path: Path | None = None) -> str:
    """The current audience brief for the edit brain, or "" when there is none."""
    try:
        text = (path or LESSONS).read_text(encoding="utf-8")
    except OSError:
        return ""
    found = _BRIEF.search(text)
    return found.group(1).strip() if found else ""
