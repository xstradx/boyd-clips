"""pipeline.finish_last_sentence: a case the segmenter ended mid-sentence runs on to the sentence's end.

bnKpqixoYmg:6944 (2026-10-01) ended at 7653.0 on "Yeah, I think you are"; "dirty." at 7653.1 was the punchline and
the next defendant was called at 7654.0. Word times below are that transcript's.
"""
from boydclips.pipeline import finish_last_sentence
from boydclips.transcribe import Word

NAVARRO = [Word(7651.2, "Texas."), Word(7651.8, "Yeah,"), Word(7652.1, "I"), Word(7652.2, "think"),
           Word(7652.9, "you"), Word(7653.0, "are"), Word(7653.1, "dirty."), Word(7654.0, "All"),
           Word(7654.1, "right,"), Word(7654.4, "Enrique")]


def test_mid_sentence_end_runs_to_the_punchline_and_stops_before_the_next_call():
    windows, added = finish_last_sentence([(6940.0, 7653.0)], NAVARRO, hard_end=7656.0)
    assert windows == [(6940.0, 7653.98)]
    assert round(added, 2) == 0.98


def test_earlier_sittings_are_kept():
    windows, _ = finish_last_sentence([(6659.0, 6741.0), (6940.0, 7653.0)], NAVARRO, hard_end=7656.0)
    assert windows[0] == (6659.0, 6741.0) and windows[1][1] == 7653.98


def test_a_case_that_ends_on_a_full_stop_is_unchanged():
    windows, added = finish_last_sentence([(6940.0, 7651.5)], NAVARRO, hard_end=7656.0)
    assert (windows, added) == ([(6940.0, 7651.5)], 0.0)


def test_never_past_the_next_case_or_the_media():
    # the sentence ends at 7653.1 but the next case is recorded as starting at 7653.05
    windows, added = finish_last_sentence([(6940.0, 7653.0)], NAVARRO, hard_end=7653.05)
    assert (windows, added) == ([(6940.0, 7653.0)], 0.0)


def test_a_sentence_that_runs_on_too_long_is_left_alone():
    words = [Word(100.0, "and"), Word(101.0, "then")] + [Word(102.0 + i, "word") for i in range(6)] + \
            [Word(108.5, "end.")]
    windows, added = finish_last_sentence([(50.0, 100.5)], words, hard_end=200.0, max_s=4.0)
    assert (windows, added) == ([(50.0, 100.5)], 0.0)
