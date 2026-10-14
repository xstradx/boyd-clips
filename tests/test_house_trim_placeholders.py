"""Caption-fix text never shows a name placeholder (backpack 2026-10-13: "Good luck to you, Ms. [name].")."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_trim  # noqa: E402


@pytest.mark.parametrize("text, want", [
    ("Good luck to you, Ms. [name].", "Good luck to you."),
    ("And who is [name]?", "And who is?"),
    ("and [name] is suspect two.", "and is suspect two."),
    ("[her name], do you understand?", "do you understand?"),
    ("Thank you, Mr. [his name], for coming.", "Thank you for coming."),
])
def test_name_placeholders_are_left_out(text, want):
    assert house_trim.strip_name_placeholders(text) == want


def test_other_placeholders_and_plain_text_are_kept():
    assert house_trim.strip_name_placeholders("He said [inaudible] and left.") == "He said [inaudible] and left."
    assert house_trim.strip_name_placeholders("Good luck to you.") == "Good luck to you."


def _w(*ws):
    return [{"t": float(i), "e": i + 0.5, "w": w} for i, w in enumerate(ws)]


def test_heard_name_placeholder_takes_its_title_and_keeps_punctuation():
    got = [x["w"] for x in house_trim.drop_bracket_words(_w("Your", "Honor,", "Ms.", "[name]", "stated", "it."))]
    assert got == ["Your", "Honor,", "stated", "it."]
    got = [x["w"] for x in house_trim.drop_bracket_words(_w("Good", "luck,", "Mr.", "[name]."))]
    assert got == ["Good", "luck."]


def test_other_bracket_words_drop_without_touching_titles():
    got = [x["w"] for x in house_trim.drop_bracket_words(_w("Officer", "[inaudible]", "said", "no."))]
    assert got == ["Officer", "said", "no."]
