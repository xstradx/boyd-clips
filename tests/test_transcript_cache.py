"""Transcript cache: keyed by source, atomic, silence-guarded, splices kept apart."""
from __future__ import annotations

import json
import logging
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from boydclips import transcribe  # noqa: E402
from boydclips.transcribe import Transcript, Word, get_transcript  # noqa: E402

VID = "vidAAAAAAAA"


def _write(path: Path, source: str, text: str, start: float = 0.0, step: float = 1.0) -> Path:
    words = [Word(round(start + i * step, 3), w) for i, w in enumerate(text.split())]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(Transcript(VID, words, source).to_json(), encoding="utf-8")
    return path


def _fake_whisper(calls: list, text: str = "whisper heard this"):
    def run(video_id, work_dir, model="medium"):
        calls.append(model)
        return Transcript(video_id, [Word(float(i), w) for i, w in enumerate(text.split())],
                          f"whisper:{model}")
    return run


# ------------------------------------------------------------- keyed by source


def test_whisper_request_is_not_answered_with_cached_auto_captions(tmp_path, monkeypatch):
    main = _write(tmp_path / f"{VID}.transcript.json", "auto_captions", "auto captions said this")
    before = main.read_bytes()
    calls: list = []
    monkeypatch.setattr(transcribe, "transcribe_whisper", _fake_whisper(calls))
    monkeypatch.setattr(transcribe, "fetch_captions",
                        lambda *a, **k: pytest.fail("captions fetched for a whisper request"))

    got = get_transcript(VID, tmp_path, source="whisper", whisper_model="medium")
    assert got.source == "whisper:medium" and calls == ["medium"]
    assert (tmp_path / f"{VID}.transcript.whisper-medium.json").is_file()
    assert main.read_bytes() == before, "the default transcript is untouched"

    # Cached per model: the same request is free, another model is not.
    assert get_transcript(VID, tmp_path, source="whisper", whisper_model="medium").source == "whisper:medium"
    assert calls == ["medium"]
    get_transcript(VID, tmp_path, source="whisper", whisper_model="large-v3")
    assert calls == ["medium", "large-v3"]

    # Negative control: the default request still gets the auto-captions.
    assert get_transcript(VID, tmp_path).source == "auto_captions"


def test_whisper_fallback_in_the_default_file_answers_a_matching_whisper_request(tmp_path, monkeypatch):
    _write(tmp_path / f"{VID}.transcript.json", "whisper:medium", "fallback transcript words")
    monkeypatch.setattr(transcribe, "transcribe_whisper",
                        lambda *a, **k: pytest.fail("re-transcribed a cached fallback"))
    assert get_transcript(VID, tmp_path, source="whisper", whisper_model="medium").source == "whisper:medium"


def test_default_request_keeps_whatever_the_default_file_holds(tmp_path, monkeypatch):
    """A legacy spliced or hand-aligned default transcript is not refetched."""
    _write(tmp_path / f"{VID}.transcript.json", "auto_captions+whisper:large-v3-turbo@10-50", "a b c")
    monkeypatch.setattr(transcribe, "fetch_captions", lambda *a, **k: pytest.fail("refetched"))
    got = get_transcript(VID, tmp_path)
    assert got.source.startswith("auto_captions+whisper") and got.cache_path.endswith(".transcript.json")


# ------------------------------------------------------------- atomic fixes


def test_place_name_fix_on_read_is_written_atomically(tmp_path):
    main = _write(tmp_path / f"{VID}.transcript.json", "auto_captions", "in bear county court today")
    got = get_transcript(VID, tmp_path)
    assert " ".join(w.w for w in got.words) == "in Bexar County court today"
    on_disk = Transcript.from_json(main.read_text(encoding="utf-8"))
    assert [w.w for w in on_disk.words] == ["in", "Bexar", "County", "court", "today"]
    assert [p.name for p in tmp_path.iterdir()] == [main.name], "no temp file left behind"


def test_failed_rewrite_keeps_the_old_file_and_still_returns_the_fix(tmp_path, monkeypatch, caplog):
    main = _write(tmp_path / f"{VID}.transcript.json", "auto_captions", "in bear county court today")
    before = main.read_bytes()

    def locked(src, dst):
        raise PermissionError("file in use")

    monkeypatch.setattr(transcribe.os, "replace", locked)
    with caplog.at_level(logging.WARNING, logger="boydclips"):
        got = get_transcript(VID, tmp_path)
    assert " ".join(w.w for w in got.words) == "in Bexar County court today"
    assert main.read_bytes() == before, "a failed rewrite must not truncate the cache"
    assert [p.name for p in tmp_path.iterdir()] == [main.name]
    assert any("in memory only" in r.message for r in caplog.records)


def test_clean_cache_is_not_rewritten(tmp_path, monkeypatch):
    _write(tmp_path / f"{VID}.transcript.json", "auto_captions", "nothing to fix here")
    monkeypatch.setattr(transcribe, "atomic_write_text", lambda *a: pytest.fail("rewrote a clean cache"))
    get_transcript(VID, tmp_path)


def test_provenance_hashes_the_words_used():
    a = Transcript(VID, [Word(1.0, "yes")], "auto_captions")
    b = Transcript(VID, [Word(1.0, "no")], "auto_captions")
    assert a.provenance()["sha256"] != b.provenance()["sha256"]
    assert a.provenance()["source"] == "auto_captions" and a.provenance()["words"] == 1


# ------------------------------------------------------------- silence guard


def _seg(text, start, no_speech=0.05, logprob=-0.3):
    words = [SimpleNamespace(word=f" {w}", start=start + i * 0.4) for i, w in enumerate(text.split())]
    return SimpleNamespace(words=words, no_speech_prob=no_speech, avg_logprob=logprob)


def test_no_speech_segments_are_dropped_and_speech_is_kept():
    segs = [_seg("you", 13.0, no_speech=0.92, logprob=-1.4),          # the R14bev_wRBc pattern
            _seg("guess what", 20.0),
            _seg("you", 43.0, no_speech=0.88, logprob=-1.2),
            # Negative control: probably-not-speech but confident -> kept.
            _seg("yes ma'am", 50.0, no_speech=0.7, logprob=-0.2)]
    words, dropped = transcribe.words_from_segments(segs, offset_s=100.0)
    assert dropped == 2
    assert [(w.t, w.w) for w in words] == [(120.0, "guess"), (120.4, "what"),
                                           (150.0, "yes"), (150.4, "ma'am")]


def test_fallback_whisper_runs_with_the_vad_filter(tmp_path, monkeypatch):
    seen: dict = {}

    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, audio, **kwargs):
            seen.update(kwargs)
            return [_seg("court is calling", 1.0)], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    (tmp_path / f"{VID}.m4a").write_bytes(b"audio")             # no download
    got = transcribe.transcribe_whisper(VID, tmp_path, "medium")
    assert seen["vad_filter"] is True and seen["condition_on_previous_text"] is False
    assert [w.w for w in got.words] == ["court", "is", "calling"]


# ------------------------------------------------------------- whisper_splice


def _splice_setup(tmp_path):
    work = tmp_path / "work" / VID
    # auto-captions: a word every second from t=0; the span will be 10..20
    text = " ".join(f"a{i}" for i in range(30))
    main = _write(work / f"{VID}.transcript.json", "auto_captions", text)
    (work / f"{VID}.full.mp4").write_bytes(b"x")
    return work, main


def test_splice_writes_a_separate_file_and_leaves_the_main_transcript(tmp_path, monkeypatch):
    import whisper_splice
    monkeypatch.setattr("boydclips.render.full_docket_path", lambda vid, work: work / f"{vid}.full.mp4")
    work, main = _splice_setup(tmp_path)
    before = main.read_bytes()

    def fake_span(audio, lo, hi, model):
        return [Word(10.2, "you"), Word(11.0, "solemnly"), Word(12.0, "swear")], 3

    rep = whisper_splice.splice(VID, 12.0, 18.0, pad=2.0, work_root=tmp_path / "work",
                                transcribe=fake_span)
    assert main.read_bytes() == before
    assert not (work / f"{VID}.transcript.autocaps.json").exists()
    spliced = work / f"{VID}.transcript.spliced.json"
    assert rep["written"] == str(spliced) and rep["no_speech_segments_dropped"] == 3

    got = get_transcript(VID, work)
    assert got.cache_path == str(spliced)
    inside = [w.w for w in got.words if 10 <= w.t <= 20]
    assert inside == ["you", "solemnly", "swear"]
    # Outside the span the auto-captions are untouched.
    assert [w.w for w in got.words if w.t < 10] == [f"a{i}" for i in range(10)]

    # A second span builds on the first.
    whisper_splice.splice(VID, 24.0, 26.0, pad=1.0, work_root=tmp_path / "work",
                          transcribe=lambda audio, lo, hi, model: ([Word(24.5, "guilty")], 0))
    again = get_transcript(VID, work)
    assert "solemnly" in [w.w for w in again.words] and "guilty" in [w.w for w in again.words]
    assert len(json.loads(spliced.read_text(encoding="utf-8"))["splice"]["spans"]) == 2


def test_stale_splice_is_ignored_when_the_main_transcript_changes(tmp_path, monkeypatch, caplog):
    import whisper_splice
    monkeypatch.setattr("boydclips.render.full_docket_path", lambda vid, work: work / f"{vid}.full.mp4")
    work, main = _splice_setup(tmp_path)
    whisper_splice.splice(VID, 12.0, 18.0, pad=2.0, work_root=tmp_path / "work",
                          transcribe=lambda audio, lo, hi, model: ([Word(11.0, "new")], 0))
    _write(main, "auto_captions", "a refetched transcript")
    with caplog.at_level(logging.WARNING, logger="boydclips"):
        got = get_transcript(VID, work)
    assert got.cache_path == str(main)
    assert any("different base" in r.message for r in caplog.records)


def test_splice_edges_drop_duplicated_words_but_not_real_repeats():
    import whisper_splice
    before = [Word(7.0, "you"), Word(7.6, "have"), Word(7.9, "the")]
    after = [Word(20.2, "to"), Word(20.5, "remain")]
    new = [Word(8.05, "have"), Word(8.3, "the"), Word(8.6, "right"), Word(14.0, "the"),
           Word(14.3, "the"), Word(19.6, "right"), Word(19.9, "to")]
    kept, dropped = whisper_splice.dedupe_edges(before, new, after, 8.0, 20.0)
    assert [w.w for w in kept] == ["right", "the", "the", "right"]
    assert dropped == 3
    # Negative control: nothing repeated at the edges -> nothing dropped.
    clean = [Word(8.2, "right"), Word(19.5, "silent")]
    assert whisper_splice.dedupe_edges(before, clean, after, 8.0, 20.0) == (clean, 0)
    # A repeat far from the edge is speech, not a splice artefact.
    far = [Word(12.0, "the"), Word(12.3, "right")]
    assert whisper_splice.dedupe_edges(before, far, after, 8.0, 20.0) == (far, 0)


def test_splice_edge_partial_word_is_dropped():
    import whisper_splice
    before = [Word(7.5, "defendant")]
    new = [Word(8.02, "fendant"), Word(8.5, "stands")]
    kept, dropped = whisper_splice.dedupe_edges(before, new, [], 8.0, 20.0)
    assert [w.w for w in kept] == ["stands"] and dropped == 1


def test_splice_transcription_uses_the_vad_filter(tmp_path, monkeypatch):
    import whisper_splice
    seen: dict = {}

    class FakeModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, audio, **kwargs):
            seen.update(kwargs)
            return [_seg("you", 0.5, no_speech=0.95, logprob=-1.5), _seg("so help me", 2.0)], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(whisper_splice.subprocess, "run", lambda *a, **k: None)
    words, dropped = whisper_splice.transcribe_span(tmp_path / "full.mp4", 100.0, 110.0, "tiny")
    assert seen["vad_filter"] is True and dropped == 1
    assert [(w.t, w.w) for w in words] == [(102.0, "so"), (102.4, "help"), (102.8, "me")]
