"""Held repair stays on the selected source and never invents an approved package."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from boydclips import case_lock, pipeline, readiness, short_repair
from boydclips.short_align import AWord
from boydclips.transcribe import Transcript


def write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setattr(case_lock, "LOCK_DIR", tmp_path / "locks")
    monkeypatch.delenv(case_lock.ENV, raising=False)
    monkeypatch.setattr(readiness, "probe_video", lambda source: {"duration_s": 32})
    review = tmp_path / "out" / "review" / "_superseded" / "2026-10-04_QfKjHJ1A4KM_100_short_only_v1-held"
    review.mkdir(parents=True)
    source = tmp_path / "selected-source.mp4"
    source.write_bytes(b"same selected source")
    write(Path(str(source) + ".section.json"), {"video_id": "QfKjHJ1A4KM", "t0_source_s": 99})
    write(review / "FAILED.json", {"status": "held", "workflow": "short_only", "case_key": "QfKjHJ1A4KM:100",
                                  "video_id": "QfKjHJ1A4KM", "case": {"start_s": 100, "end_s": 120}})
    write(review / "package_input.json", {"case_key": "QfKjHJ1A4KM:100", "video": "QfKjHJ1A4KM",
                                         "section": str(source), "offset": 99,
                                         "transcript": str(tmp_path / "never-use-this-cache.json")})
    write(review / "short_plan.json", {"case_key": "QfKjHJ1A4KM:100", "source_case_key": "QfKjHJ1A4KM:100",
                                      "video_id": "QfKjHJ1A4KM", "segments": [[100, 115]],
                                      "banger": {"why": "original selection"}, "beats": ["previous beat"]})
    transcript = Transcript("QfKjHJ1A4KM", [AWord(100, "Why?", e=101, measured=True), AWord(110, "Because.", e=111)])
    short_repair.save_transcript_snapshot(transcript, review)
    (review / "short.mp4").write_bytes(b"held original")
    package = review.parent.parent / "2026-10-04_QfKjHJ1A4KM_100_package"
    package.mkdir()
    (package / "CASE_FILE.md").write_text("The exact selected case.", encoding="utf-8")
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(root=tmp_path, require=lambda key: {"autocrop": False})
    pipe.store = SimpleNamespace(get_case=lambda key: {"banger": {"why": "newer store value"}})
    pipe._copy_review_package = lambda *args: None
    seen = {}

    def cut(source, offset, case, key, pkg, target, cfg, crop, bg_crop, transcript, result):
        seen.update(source=source, offset=offset, case=case, key=key, transcript=transcript, pkg=pkg)
        output = target / "short.mp4"
        output.write_bytes(b"new candidate")
        result["short"] = {"file_path": str(output), "duration_s": 15, "edit_plan": {"segments": [[100, 115]]}}

    pipe._short_banger = cut
    return pipe, review, source, seen


def test_held_repair_uses_saved_inputs_preserves_original_and_labels_pending(held):
    pipe, review, source, seen = held
    before = {p.name: p.read_bytes() for p in review.iterdir()}
    result = short_repair.repair(pipe, review, "Correct the caption speaker and include the rings.")
    assert {p.name: p.read_bytes() for p in review.iterdir()} == before
    assert seen["source"] == source and seen["offset"] == 99
    assert seen["key"] == "QfKjHJ1A4KM:100"
    assert seen["case"]["start_s"] == 100 and seen["case"]["end_s"] == 120
    assert seen["case"]["banger"] == {"why": "original selection"}
    assert seen["case"]["previous_edit"]["beats"] == ["previous beat"]
    assert seen["case"]["case_file"] == "The exact selected case."
    assert seen["case"]["edit_request"] == "Correct the caption speaker and include the rings."
    assert seen["transcript"].words[0].e == 101 and seen["transcript"].words[0].measured
    assert result["review_dir"].parent == review.parent.parent
    candidate = json.loads((result["review_dir"] / "manifest.json").read_text())
    assert candidate["status"] == "candidate" and candidate["review_required"] is True
    assert candidate["packaging"]["short_title"] == ""
    assert candidate["outputs"]["short"]["title"] == ""
    assert candidate["outputs"]["short_cover"]["held"]
    assert "pending" in candidate["packaging_held"]["reason"]
    assert result["longform"] is None
    receipt = json.loads((result["review_dir"] / "REPAIR.json").read_text())
    assert receipt["status"] == "candidate" and receipt["source_manifest"] is None
    assert receipt["source_failed_record"] == str(review / "FAILED.json")
    assert receipt["legacy_recovery"]["historical_hashes_verified"] is False
    assert receipt["legacy_recovery"]["source_sha256_at_recovery"] == readiness.sha256_file(source)


@pytest.mark.parametrize("record,field,value", [
    ("FAILED.json", "case_key", "OTHER_VIDEO:100"),
    ("package_input.json", "case_key", "QfKjHJ1A4KM:200"),
    ("short_plan.json", "source_case_key", "QfKjHJ1A4KM:200"),
    ("short_plan.json", "video_id", "OTHER_VIDEO"),
    ("source_transcript.json", "video_id", "OTHER_VIDEO"),
    ("short_plan.json", "segments", [[119, 140]]),
    ("FAILED.json", "case", {"start_s": 101, "end_s": 120}),
    ("package_input.json", "offset", 98),
])
def test_held_repair_rejects_conflicting_inputs_before_render(held, record, field, value):
    pipe, review, _, seen = held
    path = review / record
    data = json.loads(path.read_text())
    data[field] = value
    write(path, data)
    with pytest.raises(ValueError):
        short_repair.repair(pipe, review, "fix caption")
    assert not seen
    assert not list(review.parent.parent.glob("*_repair_*"))


@pytest.mark.parametrize("missing", ["source", "sidecar", "source_transcript.json", "FAILED.json", "package_input.json", "short_plan.json"])
def test_held_repair_rejects_missing_inputs_without_other_cache_fallback(held, missing):
    pipe, review, source, seen = held
    path = source if missing == "source" else Path(str(source) + ".section.json") if missing == "sidecar" else review / missing
    path.unlink()
    with pytest.raises(ValueError):
        short_repair.repair(pipe, review, "fix caption")
    assert not seen


def test_held_repair_preserves_saved_title_if_copy_stage_ran(held):
    pipe, review, _, _ = held
    write(review / "packaging_fields.json", {"short_title": "The saved title", "short_cover_text": "SAVED COPY"})
    result = short_repair.repair(pipe, review, "fix caption")
    assert result["short"]["title"] == "The saved title"
    assert result["package"]["short_cover_text"] == "SAVED COPY"
    assert result["packaging_held"]


def test_invalid_existing_manifest_does_not_fall_back_to_held_inputs(held):
    pipe, review, _, seen = held
    (review / "manifest.json").write_text("{invalid", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        short_repair.repair(pipe, review, "fix caption")
    assert not seen


def test_wrong_source_sidecar_and_too_short_source_are_rejected(held, monkeypatch):
    pipe, review, source, seen = held
    side = Path(str(source) + ".section.json")
    write(side, {"video_id": "OTHER_VIDEO", "t0_source_s": 99})
    with pytest.raises(ValueError, match="different video"):
        short_repair.repair(pipe, review, "fix caption")
    write(side, {"video_id": "QfKjHJ1A4KM", "t0_source_s": 99})
    monkeypatch.setattr(readiness, "probe_video", lambda source: {"duration_s": 2})
    with pytest.raises(ValueError, match="does not cover"):
        short_repair.repair(pipe, review, "fix caption")
    assert not seen
