"""8BpyYIAS6b8:2532 (2026-10-01): the house planner's word fix turned a stolen 'smartwatch' into 'smart***ch'."""
from boydclips.censor import censor


def test_ordinary_words_that_contain_a_stem_stay_whole():
    for word in ("smartwatch", "smartwatches", "swanky", "Swanky"):
        assert censor(word) == word


def test_the_words_themselves_are_still_censored():
    assert censor("twat") == "t***" and censor("wanker") == "w***er" and censor("bullshit") == "bulls***"
