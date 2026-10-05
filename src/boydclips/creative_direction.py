"""The current editor brief, shared by creation and critique prompts."""
from pathlib import Path

BRIEF = Path(__file__).resolve().parents[2] / "prompts" / "editorial_direction.md"


def current() -> str:
    # Missing current direction is an error; never silently fall back to an old example.
    return BRIEF.read_text(encoding="utf-8").strip()
