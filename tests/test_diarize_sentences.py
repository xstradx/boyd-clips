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


def _qa(texts):
    words, n = [], 0.0
    for t in " ".join(texts).split():
        words.append(AWord(n, t, n + 0.3)); n += 0.4
    return words


def test_a_short_answer_after_boyds_question_is_the_defendants():
    """Vh8fUoWofxs:5076: "what breakfast was this? eggs." - 'eggs.' was on Boyd's half."""
    words = _qa(["So what breakfast was this?", "eggs.", "It says the complainant stated today they argued."])
    labels = {i: "boyd" for i in range(len(words))}
    settled = set()
    n = diarize._answers_to_questions(words, range(len(words)), labels, frozenset(), settled)
    assert n == 1 and labels[5] == "defendant"
    assert labels[6] == "boyd"                                   # Boyd's next sentence stays hers


def test_controls_an_acknowledgment_a_locked_word_or_a_late_reply_stay():
    for texts in (["What breakfast was this?", "Okay."],                      # acknowledgment
                  ["What breakfast was this?", "Is it eggs?"]):               # a question back
        words = _qa(texts); labels = {i: "boyd" for i in range(len(words))}
        assert diarize._answers_to_questions(words, range(len(words)), labels, frozenset(), set()) == 0
    words = _qa(["What breakfast was this?", "eggs."]); labels = {i: "boyd" for i in range(len(words))}
    assert diarize._answers_to_questions(words, range(len(words)), labels, frozenset({4}), set()) == 0   # locked
    words = [AWord(0.0, "What", 0.3), AWord(0.4, "was", 0.7), AWord(0.8, "this?", 1.1), AWord(5.0, "eggs.", 5.3)]
    labels = {i: "boyd" for i in range(4)}
    assert diarize._answers_to_questions(words, range(4), labels, frozenset(), set()) == 0              # 3.9 s later
