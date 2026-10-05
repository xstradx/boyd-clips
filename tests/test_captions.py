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


def test_words_stacked_on_one_instant_and_letter_stutters_leave_the_display():
    """Poll-worker Short 2026-10-05: 'I I'M DIDN'T LIKE' flashed for 0.23 s in the opening (four caption words on one
    instant, the aligner never placed them) and 'C CAMPAIGN GEAR' kept a stutter. The audio is untouched."""
    from boydclips import captions as cap
    words = [{"i": 0, "t": 4.73, "w": "I", "speaker": "d"}, {"i": 1, "t": 4.731, "w": "I'm", "speaker": "d"},
             {"i": 2, "t": 4.731, "w": "didn't", "speaker": "d"}, {"i": 3, "t": 4.732, "w": "like", "speaker": "d"},
             {"i": 4, "t": 5.17, "w": "explaining", "speaker": "d"}, {"i": 5, "t": 6.2, "w": "my", "speaker": "d"},
             {"i": 6, "t": 6.55, "w": "situation.", "speaker": "d"},
             {"i": 7, "t": 30.0, "w": "wear", "speaker": "b"}, {"i": 8, "t": 30.3, "w": "c", "speaker": "b"},
             {"i": 9, "t": 30.4, "w": "campaign", "speaker": "b"}, {"i": 10, "t": 30.9, "w": "gear.", "speaker": "b"}]
    display, audit = cap.clean_disfluencies(words)
    assert [x["w"] for x in display] == ["explaining", "my", "situation.", "wear", "campaign", "gear."]
    assert {a["i"]: a["reason"] for a in audit if not a["kept"]} == {0: "stacked", 1: "stacked", 2: "stacked",
                                                                    3: "stacked", 8: "stutter"}
    # negative controls: two words close together, a real "a", and a normal "No, I didn't" all stay
    ok = [{"i": 0, "t": 1.0, "w": "No,", "speaker": "d"}, {"i": 1, "t": 1.01, "w": "I", "speaker": "d"},
          {"i": 2, "t": 1.4, "w": "didn't.", "speaker": "d"}, {"i": 3, "t": 2.0, "w": "a", "speaker": "d"},
          {"i": 4, "t": 2.2, "w": "car.", "speaker": "d"}]
    display, _ = cap.clean_disfluencies(ok)
    assert [x["w"] for x in display] == ["No,", "I", "didn't.", "a", "car."]
