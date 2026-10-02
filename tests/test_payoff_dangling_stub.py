"""payoff_editor: the rule cut never keeps a sentence's first word and drops the rest at a cut.

3R_YVVGgCn4:8052 (2026-10-01): the Short played "...that was my personal. I" and cut straight to Boyd's
"Either you're going to be going to prison". Lines below are that plan's (short_plan.txt 25-27).
"""
from types import SimpleNamespace as NS

from boydclips.payoff_editor import _dangling_at_cut, _drop_dangling_stubs


def _line(text: str, start: float, end: float, first_i: int, window: int = 0):
    toks = [NS(w=w, i=first_i + n) for n, w in enumerate(text.split())]
    return NS(text=text, start=start, end=end, words=toks, window=window, complete=True)


LINES = [
    _line("So yes, I know it was 20, but it's because I was, that was my personal.", 8485.17, 8489.63, 0),
    _line("I", 8489.77, 8490.01, 20),
    _line("didn't have any other.", 8490.01, 8491.83, 21),
    _line("Either you're going to be going to prison or either you're going to inpatient treatment.",
          8627.14, 8631.52, 30),
]


def test_the_stub_is_dropped():
    assert _drop_dangling_stubs({0, 1, 3}, LINES) == {0, 3}


def test_a_whole_sentence_is_kept():
    assert _drop_dangling_stubs({0, 1, 2, 3}, LINES) == {0, 1, 2, 3}
    assert _dangling_at_cut({0, 1, 2, 3}, LINES) == []


def test_a_long_line_cut_mid_sentence_is_reported_not_dropped():
    lines = [_line("You told the police it was yours and then you", 10.0, 13.0, 0),
             _line("changed your story in court.", 13.2, 15.0, 10),
             _line("Six years in prison.", 40.0, 42.0, 20)]
    assert _drop_dangling_stubs({0, 2}, lines) == {0, 2}
    assert _dangling_at_cut({0, 2}, lines) == [0]
