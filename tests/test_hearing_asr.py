"""The case window's words come from a speech recogniser, not YouTube's
captions (Of3WRJrWw0U:6925, 2026-09-29: "math and veteran." for "meth and
vitamins.", no speaker edges, onsets 0.6-1.4 s late). A stub stands in for
faster-whisper here; tests/test_hearing_asr_real.py runs the real model."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from boydclips import diarize, hearing_asr, short_align, transcribe
from boydclips.short_align import AWord
from boydclips.transcribe import Transcript, Word


def _seg(words, no_speech=0.0, logprob=-0.2):
    return SimpleNamespace(no_speech_prob=no_speech, avg_logprob=logprob,
                           words=[SimpleNamespace(word=f" {w}", start=s, end=e, probability=0.9)
                                  for w, s, e in words])


class FakeWhisper:
    """faster-whisper's transcribe(): (segments generator, info). `then`:
    what later calls (the slices heard again) return, in order."""

    def __init__(self, segments, then=()):
        self.segments = segments
        self.then = list(then)
        self.calls = []

    def transcribe(self, path, **opts):
        self.calls.append((path, opts))
        segs = self.segments if len(self.calls) == 1 or not self.then else self.then.pop(0)
        return iter(segs), SimpleNamespace(language_probability=0.99)


class NoModel:
    def transcribe(self, *a, **k):  # pragma: no cover - must not run
        raise AssertionError("the model ran")


@pytest.fixture
def section(tmp_path, monkeypatch):
    """A section file (never decoded: audio extraction is stubbed)."""
    path = tmp_path / "Of3WRJrWw0U_6925_6901.00-7873.00.mp4"
    path.write_bytes(b"")
    Path(str(path) + ".section.json").write_text(json.dumps({"video_id": "Of3WRJrWw0U"}), encoding="utf-8")
    cuts = []

    def fake_extract(source, start_s, dur_s, out):
        cuts.append((round(start_s, 3), round(dur_s, 3)))
        Path(out).write_bytes(b"RIFF")
        return Path(out)

    monkeypatch.setattr(short_align, "extract_audio", fake_extract)
    return SimpleNamespace(path=path, parent=tmp_path, cuts=cuts)


NURSE = [  # her answer, as the recogniser hears it (window-relative seconds)
    ("So,", 0.00, 0.20), ("what", 0.22, 0.40), ("type", 0.42, 0.60), ("of", 0.62, 0.70), ("drugs?", 0.72, 1.10),
    ("Meth", 5.00, 5.30), ("and", 5.32, 5.45), ("vitamins.", 5.47, 6.10),
    ("Ms.", 7.00, 7.20), ("Garcia,", 7.22, 7.60), ("what", 7.62, 7.80), ("else?", 7.82, 8.20),
]


def test_transcribe_window_returns_heard_words_in_source_seconds(section):
    fake = FakeWhisper([_seg(NURSE)])
    words = hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=fake,
                                          cache_dir=section.parent / "asr")
    assert section.cuts == [(742.0, 17.0)]                     # the window, in the section's own clock
    opts = fake.calls[0][1]
    assert opts["batch_size"] == hearing_asr.BATCH_SIZE          # VAD chunks decoded on their own
    assert opts["language"] == "en" and opts["word_timestamps"] and opts["vad_filter"]
    assert opts["beam_size"] == 5 and opts["initial_prompt"] is None
    assert [w.w for w in words][5:8] == ["Meth", "and", "vitamins."]
    assert words[5].t == pytest.approx(7648.0) and words[7].e == pytest.approx(7649.1)
    assert all(isinstance(w, AWord) and w.aligned and w.measured for w in words)
    ends = [w.w for w in words if w.sent_end]
    assert ends == ["drugs?", "vitamins.", "else?"]             # "Ms." is a title, not a sentence end


def test_window_is_cached_per_video_window_and_model(section):
    cache = section.parent / "asr"
    first = hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=FakeWhisper([_seg(NURSE)]),
                                          cache_dir=cache)
    again = hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=NoModel(), cache_dir=cache)
    assert [(w.t, w.w, w.e) for w in again] == [(w.t, w.w, w.e) for w in first]
    assert (cache / "Of3WRJrWw0U_7643.00-7660.00_large-v3.json").is_file()
    other = hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, "medium.en",
                                          whisper=FakeWhisper([_seg(NURSE[:3])]), cache_dir=cache)
    assert len(other) == 3                                     # another model is another file
    assert (cache / "Of3WRJrWw0U_7643.00-7660.00_medium.en.json").is_file()


def test_default_cache_is_the_asr_folder_beside_the_section(section):
    hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=FakeWhisper([_seg(NURSE)]))
    assert (section.parent / "asr" / "Of3WRJrWw0U_7643.00-7660.00_large-v3.json").is_file()


def test_no_speech_segments_are_dropped(section):
    fake = FakeWhisper([_seg([("you", 0.0, 0.3)], no_speech=0.9, logprob=-1.5), _seg(NURSE[:5])])
    words = hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=fake,
                                          cache_dir=section.parent / "asr")
    assert [w.w for w in words][0] == "So,"


# ------------------------------------------------------------------ the merge

def _captions(pairs):
    return [Word(t, w) for t, w in pairs]


CAPTIONS = _captions([
    (7600.0, "guardian."),                                      # before the window: kept
    (7643.52, "drugs?"), (7648.56, "math"), (7648.88, "and"), (7649.04, "veteran."),
    (7651.2, ">> Ms."), (7651.4, "Garcia,"), (7651.6, "what"), (7651.8, "else?"),
    (7700.0, "outside."),                                       # after the window: kept
])


def _heard(rows):
    """What hearing_asr.to_awords makes of the recogniser's words."""
    return [AWord(t, w, t + 0.25, aligned=True, sent_end=short_align.ends_sentence(w), measured=True, asr=True)
            for t, w in rows]


HEARD = _heard([(7642.8, "drugs?"), (7648.0, "Meth"), (7648.3, "and"), (7648.5, "vitamins."),
                (7650.0, "Ms."), (7650.2, "Garcia,"), (7650.4, "what"), (7650.6, "else?")])


def test_heard_words_replace_the_captions_inside_the_window_only():
    words, rec = hearing_asr.merge_window(CAPTIONS, HEARD, 7640.0, 7660.0, "Of3WRJrWw0U")
    assert rec["used"]
    assert [w.w for w in words] == ["guardian.", "drugs?", "Meth", "and", "vitamins.", "Ms.", "Garcia,",
                                    "what", "else?", "outside."]
    assert not words[0].measured and not words[-1].measured    # captions outside: never heard
    assert all(w.measured and w.aligned for w in words[1:-1])
    assert rec["caption_onset_late_median_s"] > 0.5             # the captions ran late


def test_turn_marker_is_a_hint_on_the_matching_heard_word_never_text():
    words, rec = hearing_asr.merge_window(CAPTIONS, HEARD, 7640.0, 7660.0, "Of3WRJrWw0U")
    assert not any(">>" in w.w for w in words)
    hinted = [w.w for w in words if w.turn_hint]
    # the caption ">> Ms." sits at 7651.2; by time alone the nearest heard
    # word is "else?" (7650.6) - by text it is the heard "Ms." (7650.0)
    assert hinted == ["Ms."] and rec["turn_hints"] == 1


def test_bare_marker_token_hints_the_next_spoken_word():
    caps = _captions([(7651.0, ">>"), (7651.4, "Garcia,"), (7651.6, "what"), (7651.8, "else?")])
    words, _rec = hearing_asr.merge_window(caps, HEARD[4:], 7640.0, 7660.0)
    assert [w.w for w in words if w.turn_hint] == ["Garcia,"]


def test_a_dropped_answer_is_kept_from_the_captions_marked_unheard():
    """Whisper did not hear her "Drugs." (7640) and dropped "No. And" (7813);
    the captions did. A pure deletion is kept between its heard neighbours,
    aligned False; a substitution ("math" for "meth") and a filler are not."""
    caps = _captions([(7636.24, "for?"), (7640.08, "Drugs."), (7641.44, "Well,"), (7641.68, "I"),
                      (7641.84, "don't."), (7648.56, "math"), (7648.8, "uh"), (7648.88, "and"),
                      (7649.04, "veteran."), (7812.72, "meth."), (7813.28, ">> No."), (7813.84, "And"),
                      (7814.4, "who"), (7814.72, "knows.")])
    heard = _heard([(7636.02, "for?"), (7641.2, "Well,"), (7641.6, "I"), (7641.72, "don't."),
                    (7648.0, "meth"), (7648.65, "and"), (7648.81, "vitamins."), (7812.57, "meth."),
                    (7814.34, "Who"), (7814.5, "knows.")])
    words, rec = hearing_asr.merge_window(caps, heard, 7630.0, 7820.0)
    assert [w.w for w in words] == ["for?", "Drugs.", "Well,", "I", "don't.", "meth", "and", "vitamins.",
                                    "meth.", "No.", "And", "Who", "knows."]
    kept = {w.w: w for w in words if not w.aligned}
    assert set(kept) == {"Drugs.", "No.", "And"} and all(w.measured for w in kept.values())
    assert 7636.02 < kept["Drugs."].t < 7641.2 and 7812.57 < kept["No."].t < kept["And"].t < 7814.34
    assert kept["Drugs."].sent_end and kept["No."].turn_hint              # the '>>' lands on the kept word
    assert [w for _t, w in rec["caption_only_words"]] == ["Drugs.", "No.", "And"]


def test_a_heard_word_stamped_over_a_dropped_word_moves_to_its_own_time():
    """Every pass put "Well," at 7639.64 - on her "Drugs." (captions 7640.08);
    the captions' own "Well," is at 7641.44, just before the heard "I"."""
    caps = _captions([(7636.24, "for?"), (7640.08, "Drugs."), (7641.44, "Well,"), (7641.68, "I"),
                      (7641.84, "don't.")] + [(7700.0 + k, "word") for k in range(4)])
    heard = _heard([(7636.02, "for?"), (7639.64, "Well,"), (7641.61, "I"), (7641.72, "don't.")]
                   + [(7699.8 + k, "word") for k in range(4)])
    words, rec = hearing_asr.merge_window(caps, heard, 7630.0, 7710.0)
    got = [(w.w, w.aligned) for w in words][:5]
    assert got == [("for?", True), ("Drugs.", False), ("Well,", False), ("I", True), ("don't.", True)]
    well = words[2]
    assert 7641.0 < well.t < 7641.61 and words[1].t < 7640.2 and rec["moved_heard_words"][0][0] == "Well,"


def test_a_heard_word_near_its_caption_is_not_moved():
    caps = _captions([(7636.24, "for?"), (7640.08, "Drugs."), (7640.5, "Well,"), (7641.68, "I")])
    heard = _heard([(7636.02, "for?"), (7639.8, "Well,"), (7641.61, "I")])
    words, rec = hearing_asr.merge_window(caps, heard, 7630.0, 7650.0)
    assert rec["moved_heard_words"] == [] and [w.w for w in words if w.aligned] == ["for?", "Well,", "I"]


def test_a_caption_stammer_of_function_words_is_not_kept():
    caps = _captions([(10.0, "So,"), (10.3, "you"), (10.6, "here's"), (10.9, "the"), (11.1, "thing.")])
    heard = _heard([(9.8, "So"), (10.4, "here's"), (10.7, "the"), (10.9, "thing.")])
    words, rec = hearing_asr.merge_window(caps, heard, 9.0, 12.0)
    assert [w.w for w in words] == ["So", "here's", "the", "thing."] and rec["caption_only_words"] == []


def test_sequential_decoder_is_told_not_to_condition_on_previous_text(section):
    fake = FakeWhisper([_seg(NURSE[:5])])
    fake.kind = "sequential"
    hearing_asr.transcribe_window(section.path, 6901.0, 7643.0, 7660.0, whisper=fake,
                                  cache_dir=section.parent / "asr")
    assert fake.calls[0][1]["condition_on_previous_text"] is False and "batch_size" not in fake.calls[0][1]


def test_phrase_fixes_apply_on_top_and_keep_the_heard_fields():
    heard = _heard([(10.0, "Bear"), (10.3, "County."), (11.0, "Yes.")])
    words, rec = hearing_asr.merge_window(_captions([(10.5, "bear"), (10.9, "county")]), heard, 9.0, 12.0)
    assert [w.w for w in words] == ["Bexar", "County.", "Yes."] and rec["fixes_applied"] == 1
    assert isinstance(words[0], AWord) and words[0].e == pytest.approx(10.25) and words[1].sent_end


def test_case_word_fix_reaches_a_heard_word_that_starts_earlier():
    # if the recogniser also said "math", the pinned caption fix (7648.56) must
    # still reach it though the heard word starts 0.5 s earlier
    heard = _heard([(7648.06, "math"), (7648.3, "and"), (7648.5, "vitamins.")])
    words, _rec = hearing_asr.merge_window(_captions([(7648.56, "math")]), heard, 7640.0, 7660.0, "Of3WRJrWw0U")
    assert [w.w for w in words] == ["meth", "and", "vitamins."]
    assert words[0].aligned and words[0].e == pytest.approx(7648.31)


def test_case_word_fix_still_needs_the_exact_time_on_captions():
    fixed, n = transcribe.apply_case_phrase_fixes("Of3WRJrWw0U", [Word(7648.06, "math")])
    assert n == 0 and fixed == [Word(7648.06, "math")]


def test_a_thin_window_keeps_the_captions():
    caps = _captions([(7600.0 + k, f"word{k}") for k in range(40)])
    words, rec = hearing_asr.merge_window(caps, _heard([(7601.0, "word1")]), 7590.0, 7650.0)
    assert not rec["used"] and "captions kept" in rec["reason"]
    assert [w.w for w in words] == [w.w for w in caps] and not any(w.measured for w in words)


def test_hearing_transcript_is_a_copy_with_the_source_recorded(section):
    base = Transcript("Of3WRJrWw0U", list(CAPTIONS), cache_path="x.json")
    fake = FakeWhisper([_seg([(w.w, w.t - 7640.0, w.e - 7640.0) for w in HEARD])])
    out, rec = hearing_asr.hearing_transcript(base, section.path, 6901.0, 7640.0, 7660.0, whisper=fake,
                                              cache_dir=section.parent / "asr")
    assert rec["used"] and out.source == "auto_captions+whisper:large-v3[7640.00-7660.00]"
    assert [w.w for w in base.words] == [w.w for w in CAPTIONS]  # the original is untouched
    assert "vitamins." in [w.w for w in out.words] and "veteran." not in [w.w for w in out.words]


# ------------------------------------------------------- listening again

# 6925-7850 as one pass heard it (2026-09-29): "All right." smeared over her
# answer, "Drugs." missing. Window-relative to 7630.
FIRST_PASS = [("for?", 6.01, 6.31), ("Well,", 9.64, 10.04), ("I", 11.61, 11.71), ("don't.", 11.71, 11.91),
              ("drugs?", 13.35, 13.71), ("All", 15.02, 15.42), ("right.", 16.35, 20.35),
              ("So", 20.68, 20.84), ("when's", 20.84, 21.14)]
NURSE_CAPTIONS = _captions([(7636.24, "for?"), (7640.08, "Drugs."), (7641.44, "Well,"), (7641.68, "I"),
                            (7641.84, "don't."), (7643.52, "drugs?"), (7645.28, "the"), (7645.52, "kind"),
                            (7645.76, "that"), (7647.56, "I'm"), (7648.56, "meth"), (7648.88, "and"),
                            (7649.04, "vitamins."), (7650.48, "All right."), (7650.8, "So,"),
                            (7650.96, "when's")])


class SpanWhisper:
    """The first call is the window pass (FIRST_PASS); every later call hears
    `truth` (source seconds) inside the span the last extraction cut."""

    def __init__(self, cuts, truth, offset=6901.0):
        self.cuts, self.truth, self.offset, self.calls = cuts, truth, offset, []

    def transcribe(self, path, **opts):
        self.calls.append((path, opts))
        if len(self.calls) == 1:
            return iter([_seg(FIRST_PASS)]), SimpleNamespace(language_probability=0.99)
        start, dur = self.cuts[-1]
        a = self.offset + start
        rows = [(w, s - a, e - a) for w, s, e in self.truth if a <= s <= a + dur]
        return iter([_seg(rows)] if rows else []), SimpleNamespace(language_probability=0.99)


SECOND_LISTEN = [("for?", 7636.02, 7636.31), ("Drugs.", 7639.7, 7640.3), ("Well,", 7641.3, 7641.5),
                 ("I", 7641.61, 7641.71), ("don't.", 7641.71, 7641.91), ("drugs?", 7643.35, 7643.71),
                 ("The", 7644.9, 7645.3), ("kind", 7645.3, 7645.5), ("that", 7645.5, 7645.8),
                 ("I'm", 7645.8, 7646.0), ("for", 7646.0, 7647.0), ("meth", 7648.0, 7648.6),
                 ("and", 7648.6, 7648.8), ("vitamins.", 7648.8, 7649.1), ("All", 7649.9, 7650.2),
                 ("right.", 7650.2, 7650.5), ("So", 7650.68, 7650.84)]


def _first_pass(section, fake):
    base = Transcript("Of3WRJrWw0U", list(NURSE_CAPTIONS))
    heard, hrec = hearing_asr.hear_window(section.path, 6901.0, 7630.0, 7652.0, whisper=fake,
                                          cache_dir=section.parent / "asr", video_id="Of3WRJrWw0U")
    return base, heard, hrec


def test_a_span_the_first_pass_dropped_is_heard_again(section):
    fake = SpanWhisper(section.cuts, SECOND_LISTEN)
    base, heard, hrec = _first_pass(section, fake)
    spans = hearing_asr._repair_slices(base.words, range(len(base.words)), heard, 0.18, 7630.0, 7652.0)
    # "Drugs." at 7640 (after "for?"), and her answer under the smeared "right."
    assert len(spans) == 2 and spans[0][0] < 7639.7 and spans[0][1] > 7641.3 and len(spans[0][2]) == 1
    assert spans[1][0] <= 7645.02 and spans[1][1] >= 7650.35
    words, rrec = hearing_asr.repair_window(section.path, 6901.0, base.words, heard, hrec, whisper=fake)
    assert rrec["accepted"] == 2
    text = " ".join(w.w for w in words)
    assert "for? Drugs. Well, I don't." in text
    assert "drugs? The kind that I'm for meth and vitamins. All right. So when's" in text
    assert all(w.aligned and w.asr for w in words)                   # heard, not kept from the captions
    again = SpanWhisper(section.cuts, [])                            # cached: nothing is decoded twice
    hearing_asr.repair_window(section.path, 6901.0, base.words, heard, hrec, whisper=again)
    assert again.calls == []


def test_a_second_listen_that_hears_too_little_is_not_taken(section):
    # the second listen hears "Drugs." but only "the kind ... all right" of
    # her answer: under REPAIR_MIN_AGREE of the span's caption tokens
    weak = [w for w in SECOND_LISTEN if w[0] not in ("I'm", "meth", "and", "vitamins.", "that")]
    weak = [("Mm.", 7639.7, 7640.3) if w[0] == "Drugs." else w for w in weak]
    fake = SpanWhisper(section.cuts, weak)
    base, heard, hrec = _first_pass(section, fake)
    words, rrec = hearing_asr.repair_window(section.path, 6901.0, base.words, heard, hrec, whisper=fake)
    assert rrec["accepted"] == 0 and [w.w for w in words] == [w.w for w in heard]
    merged, _rec = hearing_asr.merge_window(base.words, words, 7630.0, 7652.0)
    unheard = [w.w for w in merged if not w.aligned]
    assert "Drugs." in unheard and "vitamins." in unheard           # kept from the captions, marked unheard


def test_amplified_repair_needs_agreement_and_replays_without_decoding(section, monkeypatch):
    fake = SpanWhisper(section.cuts, [])
    base, heard, hrec = _first_pass(section, fake)
    calls = []
    def listen(decoder, kind, path, offset, a, b, keep, gain_db=0):
        calls.append(gain_db)
        if not gain_db:
            return []
        return [dict(w=w, t=s, e=e, sent_end=w.endswith(('.', '?')), probability=.9)
                for w,s,e in SECOND_LISTEN if a <= s <= b]
    monkeypatch.setattr(hearing_asr, '_listen', listen)
    result, receipt = hearing_asr.repair_window(section.path, 6901., base.words, heard, hrec, whisper=fake)
    assert receipt['accepted'] == 2
    assert all(c['listen'] == 'quiet' for c in receipt['changes'] if c['accepted'])
    assert 25. in calls
    assert 'vitamins.' in [w.w for w in result]
    calls.clear()
    again, saved = hearing_asr.repair_window(section.path, 6901., base.words, heard, hrec,
                                            whisper=fake, cached_only=True)
    assert not calls and saved['accepted'] == receipt['accepted']
    assert [(w.t,w.w,w.e) for w in again] == [(w.t,w.w,w.e) for w in result]


def test_amplified_noise_cannot_replace_a_missing_answer(section, monkeypatch):
    fake = SpanWhisper(section.cuts, [])
    base, heard, hrec = _first_pass(section, fake)
    monkeypatch.setattr(hearing_asr, '_listen', lambda *a, **kw: [
        dict(w='Unrelated.', t=7645.5, e=7646., sent_end=True, probability=.99)])
    result, receipt = hearing_asr.repair_window(section.path, 6901., base.words, heard, hrec, whisper=fake)
    assert receipt['accepted'] == 0
    assert [(w.t,w.w) for w in result] == [(w.t,w.w) for w in heard]


def test_an_unpunctuated_second_listen_takes_its_sentence_ends_from_the_captions(section):
    """6925 pass, 2026-09-29: the listen that recovered her answer came back
    in Whisper's lowercase mode, and "...vitamins all right So when's the
    last time you used meth?" would have been one sentence - one speaker."""
    lower = [(w.lower().rstrip(".?,"), s, e) for w, s, e in SECOND_LISTEN]
    fake = SpanWhisper(section.cuts, lower)
    base, heard, hrec = _first_pass(section, fake)
    words, rrec = hearing_asr.repair_window(section.path, 6901.0, base.words, heard, hrec, whisper=fake)
    ends = [w.w for w in words if w.sent_end]
    assert "vitamins" in ends and "right" in ends and "I'm" in [w.w for w in words]
    assert rrec["sentence_ends_from_captions"] >= 2


def test_a_span_never_starts_inside_a_heard_word():
    """7227 pass, 2026-09-29: the span for the dropped "No." started inside
    "meth." and the second listen came back "Or meth. No." - a duplicate."""
    heard = _heard([(7812.27, "more"), (7812.57, "meth."), (7814.34, "Who"), (7814.5, "knows")])
    heard[0].e, heard[1].e = 7812.57, 7812.85                        # as heard, word to word
    caps = _captions([(7812.48, "more"), (7812.72, "meth."), (7813.28, "No."), (7813.84, "And"),
                      (7814.4, "who"), (7814.72, "knows")])
    (a, b, _core), = hearing_asr._repair_slices(caps, range(len(caps)), heard, 0.18, 7800.0, 7830.0)
    assert a >= 7812.85 and b < 7814.5                                # "knows" is not cut either


def test_a_recess_is_not_listened_to_as_one_dropped_answer():
    """6925 pass, 2026-09-29: the stream paused 6945-7227; "Close" before it
    and "Hello. Good morning." after it made one 284 s span."""
    heard = _heard([(6944.7, "minutes."), (6946.9, "All"), (7227.0, "right."), (7229.3, "Court")])
    heard[2].e = 7229.2                                              # smeared over the greeting
    caps = _captions([(6944.9, "minutes."), (6945.5, "Close"), (7227.2, "Hello."), (7228.0, "Good"),
                      (7228.3, "morning."), (7229.0, "All"), (7229.2, "right."), (7229.5, "Court")])
    spans = hearing_asr._repair_slices(caps, range(len(caps)), heard, 0.18, 6925.0, 7850.0)
    assert len(spans) == 2 and all(b - a <= 6.0 for a, b, _core in spans)
    assert spans[0][1] < 6950 and spans[1][0] > 7220


# ----------------------------------------------- short_align accepts heard words

def test_align_region_does_not_realign_heard_words(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("audio was aligned again")

    monkeypatch.setattr(short_align, "extract_audio", boom)
    monkeypatch.setattr(short_align, "align_media", boom)
    words, _rec = hearing_asr.merge_window(CAPTIONS, HEARD, 7640.0, 7660.0, "Of3WRJrWw0U")
    out, summary = short_align.align_region(Path("src.mp4"), 6901.0, words, (7641.0, 7659.0), tmp_path)
    assert [(w.t, w.w, w.e, w.sent_end, w.turn_hint) for w in out] == \
        [(w.t, w.w, w.e, w.sent_end, w.turn_hint) for w in words]
    assert all(w.measured and w.aligned for w in out[1:-1])
    assert summary["match_rate"] == 1.0 and not summary["fallback"] and summary["pre_aligned"] == 8


def test_align_region_times_only_caption_words_anchored_by_the_heard_ones(monkeypatch, tmp_path):
    """A region wider than the heard window: the caption words past its end
    are aligned, matched with the heard words as anchors - a lone "all" must
    not take the aligner's earlier "all"."""
    heard = _heard([(10.0, "So"), (10.3, "all"), (10.6, "right."), (11.0, "Go"), (11.3, "ahead.")])
    kept = AWord(11.8, "Yes.", 12.0, aligned=False, sent_end=True, measured=True, asr=True)
    caps = [Word(13.4, "all"), Word(13.7, "finished")]
    aligner = [{"s": 0.0, "e": 0.2, "w": "So"}, {"s": 0.3, "e": 0.5, "w": "all"}, {"s": 0.6, "e": 0.9, "w": "right."},
               {"s": 1.0, "e": 1.2, "w": "Go"}, {"s": 1.3, "e": 1.6, "w": "ahead."},
               {"s": 3.0, "e": 3.3, "w": "all"}, {"s": 3.3, "e": 3.6, "w": "done."}]
    monkeypatch.setattr(short_align, "extract_audio", lambda *a, **k: tmp_path / "x.wav")
    monkeypatch.setattr(short_align, "align_media", lambda *a, **k: aligner)
    out, summary = short_align.align_region(Path("s.mp4"), 0.0, heard + [kept] + caps, (10.0, 14.0), tmp_path)
    assert out[6].w == "all" and out[6].t == pytest.approx(13.0) and out[6].aligned
    assert out[5].w == "Yes." and not out[5].aligned and out[5].t == 11.8   # listened for, left alone
    assert [w.t for w in out[:5]] == [w.t for w in heard] and summary["pre_aligned"] == 6


def test_apply_keeps_heard_words_outside_the_region_measured():
    words = [Word(1.0, "hello"), *_heard([(5.0, "Meth"), (5.3, "vitamins.")])]
    out, _s = short_align.apply(words, [0], {0: (0.9, 1.2, False)})
    assert out[1].measured and out[1].aligned and out[2].sent_end   # was: measured False, sent_end lost


# ------------------------------------------------- diarize on real sentence edges

def test_breath_groups_split_at_a_turn_hint():
    words = _heard([(1.0, "to"), (1.25, "eat."), (1.5, "No,"), (1.75, "you"), (2.0, "used")])
    words[2].turn_hint = True
    assert diarize._breath_groups(words, range(5)) == [[0, 1], [2, 3, 4]]


def test_a_title_is_not_a_one_word_sentence():
    words = _heard([(1.0, "Ms."), (1.25, "Garcia,"), (1.5, "you"), (1.75, "used"), (2.0, "meth.")])
    assert diarize._sentences(words, range(5)) == [[0, 1, 2, 3, 4]]


def test_attribution_on_heard_words(monkeypatch):
    """Nurse, 7812-7816: "...use more meth. No. And who knows what will end up
    happening." heard; the voice windows smear her "No." onto "Ms." and
    "And who". Boyd's sentences take them back (a title is not a one-word
    sentence that would lock "Ms." on her); her one-word "No." stays hers."""
    text = ("Ms. Smith, you're going to use more meth. No. And who knows what will end up happening.")
    toks = text.split()
    # a real pause either side of her "No." (0.5 s), none inside Boyd's lines
    t, rows = 10.0, []
    for tok in toks:
        t += 0.8 if tok in ("No.", "And", "Smith,") else 0.3
        rows.append((t, tok))
    words = _heard(rows)
    words[toks.index("No.") + 1].turn_hint = True               # a caption '>>' mapped onto "And"
    # one voice window per word; "Ms." (Boyd, after a pause) gets three that
    # heard the defendant, enough to survive the window smoothing
    centres, labels = [], []
    for w in words:
        smear = w.w in ("Ms.", "No.", "And", "who")
        for dt in ((0.02, 0.1, 0.18) if w.w == "Ms." else (0.1,)):
            centres.append(w.t + dt)
            labels.append("defendant" if smear else "boyd")
    centres = np.array(centres)
    monkeypatch.setattr(diarize, "face_motion", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no video")))
    monkeypatch.setattr(diarize, "_ecapa_windows", lambda *a, **k: (centres, np.zeros((len(centres), 4))))
    monkeypatch.setattr(diarize, "load_voice_reference", lambda *a, **k: np.ones(4))
    monkeypatch.setattr(diarize, "voice_windows", lambda X, ref: (np.array(labels, dtype=object), {}))
    att = diarize.attribute_words(Path("s.mp4"), 0.0, words, range(len(words)), (9.0, 30.0), (0, 0, 10, 10), None)
    got = {toks[k]: att.labels[k] for k in range(len(toks)) if toks[k] in ("Ms.", "No.", "And", "who")}
    assert got == {"Ms.": "boyd", "No.": "defendant", "And": "boyd", "who": "boyd"}
