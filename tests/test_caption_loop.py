from boydclips.render import strip_caption_artifact


def test_caption_loop_collapses_to_one_pass():
    assert strip_caption_artifact("10 two 10 two 10 two 10 two 10 two 10") == "10 two"
    assert strip_caption_artifact("no no no no") == "no"


def test_real_phrases_are_untouched():
    for text in ("All right.", "no, no, no", "I did."):
        assert strip_caption_artifact(text) == text
    assert strip_caption_artifact("two two year olds") == "two two year olds"
    assert strip_caption_artifact("no no") == "no no"
