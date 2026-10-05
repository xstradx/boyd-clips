"""Source identity, bounded repair, resume evidence and process cleanup."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from boydclips import batch, case_lock, house, pipeline, process, readiness, short_repair
from boydclips.transcribe import Transcript, Word


@pytest.fixture
def existing_short(tmp_path, monkeypatch):
    monkeypatch.setattr(case_lock, "LOCK_DIR", tmp_path / "locks")
    monkeypatch.delenv(case_lock.ENV, raising=False)
    review = tmp_path / "2026-10-04_QfKjHJ1A4KM_100_short_only"
    review.mkdir()
    source = tmp_path / "source.mp4"
    source.write_bytes(b"original source")
    transcript = Transcript("QfKjHJ1A4KM", [Word(100, "Why?"), Word(110, "Because.")])
    cache = tmp_path / "transcript.json"
    cache.write_text(transcript.to_json(), encoding="utf-8")
    transcript.cache_path = str(cache)
    short = review / "short.mp4"
    short.write_bytes(b"original cut")
    cover = review / "cover.jpg"
    cover.write_bytes(b"original cover")
    rec = {"source": {"video_id": transcript.video_id, "file_path": str(source),
                      "sha256": readiness.sha256_file(source), "offset_s": 99, "docket_date": "2026-10-04"},
           "case": {"case_key": "QfKjHJ1A4KM:100", "start_s": 100, "end_s": 120},
           "transcript": transcript.provenance(),
           "packaging": {"short_title": "The selected title", "short_cover_text": "THE SELECTED WORDS"},
           "outputs": {"short": {"file_path": str(short), "edit_plan": {"beats": ["old"]}},
                       "short_cover": {"file_path": str(cover)}},
           "sha256": {"short.mp4": readiness.sha256_file(short)}}
    (review / "manifest.json").write_text(json.dumps(rec), encoding="utf-8")
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(root=tmp_path, require=lambda key: {"autocrop": False})
    pipe.store = SimpleNamespace(get_case=lambda key: {"banger": {"why": "picked"}})
    pipe._copy_review_package = lambda *a: None
    return pipe, review, rec


def test_repair_preserves_original_and_uses_exact_source_and_request(existing_short):
    pipe, review, rec = existing_short
    before = {p.name: p.read_bytes() for p in review.iterdir()}
    seen = {}
    def cut(source, offset, case, key, pkg, target, cfg, crop, bg_crop, transcript, result):
        seen.update(case=case, source=source, transcript=transcript, key=key)
        output = target / "short.mp4"
        output.write_bytes(b"repaired candidate")
        result["short"] = {"file_path": str(output), "duration_s": 10, "title": pkg["short_title"]}
    pipe._short_banger = cut
    result = short_repair.repair(pipe, review, "Keep the hook; correct the self-defense caption.")
    assert {p.name: p.read_bytes() for p in review.iterdir()} == before
    assert seen["case"]["edit_request"] == "Keep the hook; correct the self-defense caption."
    assert seen["case"]["previous_edit"] == {"beats": ["old"]}
    assert seen["key"] == rec["case"]["case_key"]
    assert str(seen["source"]) == rec["source"]["file_path"]
    candidate = json.loads((result["review_dir"] / "manifest.json").read_text())
    assert candidate["packaging"] == rec["packaging"]
    assert candidate["outputs"]["short_cover"] == rec["outputs"]["short_cover"]
    assert candidate["outputs"]["vertical_source"] == {}
    assert candidate["packaging_held"] and result["longform"] is None
    assert json.loads((result["review_dir"] / "REPAIR.json").read_text())["status"] == "candidate"


@pytest.mark.parametrize("damage", ["source", "transcript", "identity", "missing_transcript"])
def test_repair_refuses_changed_or_missing_inputs_before_render(existing_short, damage):
    pipe, review, rec = existing_short
    pipe._short_banger = lambda *a: pytest.fail("render started on bad provenance")
    if damage == "source":
        Path(rec["source"]["file_path"]).write_bytes(b"different source")
    elif damage == "transcript":
        p = Path(rec["transcript"]["cache_file"])
        p.write_text(p.read_text().replace("Why?", "Different"))
    elif damage == "missing_transcript":
        Path(rec["transcript"]["cache_file"]).unlink()
    else:
        rec["case"]["case_key"] = "different:100"
        (review / "manifest.json").write_text(json.dumps(rec))
    with pytest.raises(ValueError):
        short_repair.repair(pipe, review, "correct the caption")
    assert not list(review.parent.glob("*_repair_*"))


def test_failed_repair_leaves_old_cut_and_records_failure(existing_short):
    pipe, review, _ = existing_short
    pipe._short_banger = lambda *a: None
    with pytest.raises(ValueError, match="no cut"):
        short_repair.repair(pipe, review, "fix")
    assert (review / "short.mp4").read_bytes() == b"original cut"
    rec = next(review.parent.glob("*_repair_*/REPAIR.json"))
    assert json.loads(rec.read_text())["status"] == "failed"


def prep_fixture(tmp_path):
    for name in ("source.mp4", "CASE_FILE.md", "words_large.json", "track.npz"):
        (tmp_path / name).write_bytes(b"input")
    (tmp_path / "PREP.json").write_text(json.dumps({"ok": True, "source": str(tmp_path / "source.mp4"),
                                                  "case_file": str(tmp_path / "CASE_FILE.md")}))
    (tmp_path / house.PLAN_NAME).write_text('{"edit": {"a": 1, "b": 20}}')
    (tmp_path / house.REVIEW_NAME).write_text("review")


@pytest.mark.parametrize("name", ["PREP.json", "words_large.json", "track.npz", "CASE_FILE.md", house.PLAN_NAME, house.REVIEW_NAME])
def test_resume_requires_every_input_and_plan_to_match(tmp_path, name):
    prep_fixture(tmp_path)
    assert not house.plan_current(tmp_path)
    assert house.save_plan_receipt(tmp_path) and house.plan_current(tmp_path)
    (tmp_path / name).unlink()
    assert not house.plan_current(tmp_path)


def test_resume_refuses_changed_inputs(tmp_path):
    prep_fixture(tmp_path)
    assert house.save_plan_receipt(tmp_path)
    (tmp_path / "track.npz").write_bytes(b"changed")
    assert not house.plan_current(tmp_path)


def test_batch_receipt_matches_case_and_unchanged_short(existing_short):
    _, review, rec = existing_short
    path = review.parent / "receipt.json"
    path.write_text(json.dumps({"requested": "QfKjHJ1A4KM:105", "results": [
        {"case_key": "QfKjHJ1A4KM:100", "review_dir": str(review)}]}))
    assert batch.validate_receipt(path, "QfKjHJ1A4KM:105") == review
    with pytest.raises(ValueError):
        batch.validate_receipt(path, "QfKjHJ1A4KM:125")
    Path(rec["outputs"]["short"]["file_path"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="bytes changed"):
        batch.validate_receipt(path, "QfKjHJ1A4KM:105")


def test_waiter_observes_complete_failure_dead_parent_and_deadline(tmp_path):
    path = tmp_path / "status.json"
    batch.write_status(path, "complete")
    batch.wait_for_parent(path, timeout=1)
    batch.write_status(path, "failed", error="no Short")
    with pytest.raises(RuntimeError, match="no Short"):
        batch.wait_for_parent(path, timeout=1)
    batch.write_status(path, "running")
    with pytest.raises(RuntimeError, match="stopped"):
        batch.wait_for_parent(path, timeout=1, alive=lambda pid: False)
    with pytest.raises(TimeoutError):
        batch.wait_for_parent(path, timeout=0)


def test_owned_process_success_and_timeout_clean_up_descendant(tmp_path):
    assert batch.process_alive(os.getpid())
    result = process.run_process([sys.executable, "-c", "print('ok')"], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0 and result.stdout.strip() == "ok"
    marker = tmp_path / "child.pid"
    code = ("import subprocess,sys,time,pathlib; "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],"
            "creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); "
            f"pathlib.Path({str(marker)!r}).write_text(str(p.pid)); time.sleep(120)")
    with pytest.raises(subprocess.TimeoutExpired):
        process.run_process([sys.executable, "-c", code], timeout=2)
    assert marker.is_file(), "child must actually start for this control to prove cleanup"
    assert not batch.process_alive(int(marker.read_text()))


def test_fresh_thumbnail_composition_has_no_old_winner_input():
    from test_case_package import _mod, CONCEPTS, FRAMES
    m = _mod()
    concepts = copy.deepcopy(CONCEPTS)
    for slot in "ABC":
        concepts[slot]["composition"] = "A large reaction with clear negative space above."
    for inputs, brief, _ in m._briefs(concepts, FRAMES).values():
        assert str(m.WINNER) not in inputs
        assert "negative space" in brief and "never invent props" in brief
        assert "copy its framing" not in brief


def test_short_cover_needs_source_inputs_but_not_historical_images(tmp_path):
    from boydclips import cover_gen
    assert cover_gen._style_inputs({"style_refs": {"short": []}}, "short", tmp_path) == []
    with pytest.raises(cover_gen.CoverGenError, match="missing"):
        cover_gen._style_inputs({"style_refs": {"short": [str(tmp_path / "missing.png")]}}, "short", tmp_path)


def test_batch_stops_failed_case_before_package_and_records_terminal_state(tmp_path, monkeypatch):
    calls = []
    def fail(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1)
    monkeypatch.setattr(batch, "run_process", fail)
    log = tmp_path / "batch.log"
    assert batch.run_batch([("video:100", [])], log) == 1
    assert len(calls) == 1 and "--receipt" in calls[0]
    assert json.loads(log.with_suffix(".status.json").read_text())["state"] == "failed"
    assert "BATCH FAILED" in log.read_text()


def test_batch_resumes_exact_short_without_rebuilding_or_spending(existing_short, monkeypatch):
    _, review, _ = existing_short
    log = review.parent / "batch.log"
    receipt = log.with_name("batch.QfKjHJ1A4KM_105.receipt.json")
    receipt.write_text(json.dumps({"requested": "QfKjHJ1A4KM:105", "results": [
        {"case_key": "QfKjHJ1A4KM:100", "review_dir": str(review)}]}))
    calls = []
    def success(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(batch, "run_process", success)
    assert batch.run_batch([("QfKjHJ1A4KM:105", [])], log) == 0
    assert len(calls) == 2 and "package" in calls[0] and "--resume" in calls[1]
    assert all("--approve-voice" not in call and "run" not in call for call in calls)
    assert json.loads(log.with_suffix(".status.json").read_text())["state"] == "complete"


def test_snapshot_round_trip_preserves_measured_word_metadata(tmp_path):
    from boydclips.short_align import AWord
    transcript = Transcript("video", [AWord(1.2345, "Answer.", 1.8, aligned=True, sent_end=True,
                                               measured=True, turn_hint=True, asr=True)], source="merged")
    provenance = short_repair.save_transcript_snapshot(transcript, tmp_path)
    loaded = short_repair.saved_transcript(provenance, tmp_path, tmp_path / "source.mp4", 0, "video")
    assert loaded.sha256() == transcript.sha256()
    assert loaded.words == transcript.words
    assert loaded.words[0].asr and loaded.words[0].turn_hint


def test_cache_only_transcript_recovery_never_starts_recognition(tmp_path, monkeypatch):
    from boydclips import hearing_asr
    monkeypatch.setattr(hearing_asr, "_decoder", lambda *a: pytest.fail("model started"))
    with pytest.raises(ValueError, match="cache is missing"):
        hearing_asr.hear_window(tmp_path / "source.mp4", 0, 0, 10,
                                cache_dir=tmp_path, video_id="video", cached_only=True)
    assert not list(tmp_path.iterdir())
