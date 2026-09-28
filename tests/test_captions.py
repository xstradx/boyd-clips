"""Focused controls for caption-only disfluency cleanup."""

import pytest

from boydclips import captions


def _words(text: str) -> list[dict]:
    return [
        {"i": index, "t": index * 0.2, "w": word, "speaker": "defendant"}
        for index, word in enumerate(text.split())
    ]


@pytest.mark.parametrize("speech", [
    "He said he was leaving.",
    "She says she will return.",
    "They say they were leaving.",
])
def test_reporting_verb_keeps_repeated_subject(speech: str):
    display, audit = captions.clean_disfluencies(_words(speech))

    assert " ".join(captions.display_tokens(display)) == speech.upper()
    assert all(row["kept"] for row in audit)


def test_pronoun_restart_still_removes_disfluency():
    display, audit = captions.clean_disfluencies(_words("I just I don't know."))

    assert captions.display_tokens(display) == ["I", "JUST", "DON'T", "KNOW."]
    assert [(row["w"], row["reason"]) for row in audit if not row["kept"]] == [
        ("I", "restart"),
    ]
