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


def test_majority_fill_keeps_a_real_speaker_run():
    # 2284: the defendant's 5-word answer inside a Boyd-majority "turn" stays his
    labels = {0: "boyd", 1: "boyd", 2: "defendant", 3: "defendant", 4: "defendant", 5: "defendant",
              6: "defendant", 7: "boyd", 8: "boyd", 9: "boyd", 10: "boyd", 11: "boyd", 12: "boyd"}
    diarize._majority_fill(labels, list(labels), "boyd")
    assert [labels[i] for i in range(2, 7)] == ["defendant"] * 5


def test_majority_fill_fixes_a_one_word_smear_and_unknowns():
    # crowbar: ">> In" smeared to Boyd at the start of the defendant's answer
    labels = {0: "boyd", 1: "defendant", 2: "defendant", 3: "unknown", 4: "defendant"}
    assert diarize._majority_fill(labels, list(labels), "defendant") == 2
    assert set(labels.values()) == {"defendant"}
