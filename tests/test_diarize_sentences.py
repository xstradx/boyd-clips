"""One speaker per sentence needs real sentence edges (Of3WRJrWw0U:6925,
2026-09-29: Boyd's "And who" was captioned on the defendant's half)."""
from boydclips import diarize
from boydclips.short_align import AWord

TEXT = "you're going to use more meth. No. And who knows what will end up happening."


def _words(sent_end):
    return [AWord(float(n), tok, float(n) + 0.3, sent_end=sent_end and tok.endswith((".", "?")))
            for n, tok in enumerate(TEXT.split())]


def test_punctuation_ends_a_sentence_when_the_aligner_marked_none():
    words = _words(False)
    got = [" ".join(words[i].w for i in s) for s in diarize._sentences(words, range(len(words)))]
    assert got == ["you're going to use more meth.", "No.", "And who knows what will end up happening."]


def test_the_sentence_majority_puts_and_who_on_boyd():
    words = _words(False)
    labels = {i: "boyd" for i in range(len(words))}
    labels[6] = labels[7] = labels[8] = "defendant"          # "No." "And" "who"
    for s in diarize._sentences(words, range(len(words))):
        known = [labels[j] for j in s]
        if 3 <= len(s) <= 20:
            top = max(set(known), key=known.count)
            if known.count(top) >= 0.6 * len(known):
                diarize._majority_fill(labels, s, top)
    assert labels[7] == labels[8] == "boyd"                  # "And who" is Boyd's
    assert labels[6] == "defendant"                          # control: her "No." stays hers
