from types import SimpleNamespace as W

from boydclips import diarize


def _crowbar_words(marker: str):
    # measured aligner output, crowbar 2ke8yWbgfnk:5258: zero gap across the turn
    return [W(t=5679.859, e=5679.979, w="eat."), W(t=5679.979, e=5680.959, w=f"{marker}No,"),
            W(t=5680.959, e=5681.099, w="you"), W(t=5681.099, e=5681.399, w="used")]


def test_breath_group_never_spans_a_turn_marker():
    groups = diarize._breath_groups(_crowbar_words(">> "), [0, 1, 2, 3])
    assert groups == [[0], [1, 2, 3]]


def test_breath_group_still_joins_without_a_marker():
    # control: the same timing with no turn marker is one breath group
    assert diarize._breath_groups(_crowbar_words(""), [0, 1, 2, 3]) == [[0, 1, 2, 3]]
