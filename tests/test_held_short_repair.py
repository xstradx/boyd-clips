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


def _section_starts_at(review, source, offset, segments):
    """Re-point the held folder at a bounded section download that starts at `offset`."""
    write(Path(str(source) + ".section.json"), {"video_id": "QfKjHJ1A4KM", "t0_source_s": offset})
    given = json.loads((review / "package_input.json").read_text())
    write(review / "package_input.json", {**given, "offset": offset})
    plan = json.loads((review / "short_plan.json").read_text())
    write(review / "short_plan.json", {**plan, "segments": segments})


def test_bounded_section_that_starts_inside_the_hearing_is_repaired_on_its_coverage(held, monkeypatch):
    """2026-10-07 target/robbery: the saved source is a section (10810-11050) of a hearing
    (10271-11126). It holds the plan, so the repair runs, clamped to what the source holds."""
    pipe, review, source, seen = held
    monkeypatch.setattr(readiness, "probe_video", lambda source: {"duration_s": 12})   # source 105-117
    _section_starts_at(review, source, 105, [[106, 115]])
    short_repair.repair(pipe, review, "fix caption")
    assert seen["offset"] == 105 and seen["key"] == "QfKjHJ1A4KM:100"
    assert seen["case"]["start_s"] == 105 and seen["case"]["end_s"] == 117
    assert seen["case"]["hearing_window_s"] == [100, 120]


def test_bounded_section_that_misses_the_plan_is_still_refused(held, monkeypatch):
    pipe, review, source, seen = held
    monkeypatch.setattr(readiness, "probe_video", lambda source: {"duration_s": 12})   # source 105-117
    _section_starts_at(review, source, 105, [[100, 115]])                             # plan starts before it
    with pytest.raises(ValueError, match="does not cover"):
        short_repair.repair(pipe, review, "fix caption")
    _section_starts_at(review, source, 105, [[110, 119]])                             # plan ends after it
    with pytest.raises(ValueError, match="does not cover"):
        short_repair.repair(pipe, review, "fix caption")
    _section_starts_at(review, source, 121, [[106, 115]])                             # section after the hearing
    with pytest.raises(ValueError):
        short_repair.repair(pipe, review, "fix caption")
    assert not seen


def test_a_repair_keeps_the_end_card_its_case_is_entitled_to(held, monkeypatch):
    """2026-10-07 mother repair: a Short-only case was re-rendered with "FULL VIDEO OUT NOW". The repair
    tells the Short editor whether the original run made a long-form (cta.result_has_longform)."""
    from boydclips import cta
    pipe, review, _source, _seen = held
    cut, results = pipe._short_banger, []

    def spy(*args):
        results.append(dict(args[-1]))
        return cut(*args)

    pipe._short_banger = spy
    short_repair.repair(pipe, review, "fix caption")                    # held Short-only attempt: no long-form
    assert results[-1]["related_longform"] is False and not cta.result_has_longform(results[-1])
    original = short_repair._held_inputs(review, pipe.cfg.root)
    original["outputs"]["longform"] = {"file_path": "longform.mp4"}       # a case whose run made one
    monkeypatch.setattr(short_repair, "_held_inputs", lambda *a: original)
    short_repair.repair(pipe, review, "fix caption")
    assert results[-1]["related_longform"] is True and cta.result_has_longform(results[-1])


def test_a_render_only_folder_is_repaired_from_its_render_result_and_the_store(held):
    """render_finish.py (2026-10-06) left mother/burrito with no manifest and no FAILED.json; the folder's
    own short_render_result.json and the store's hearing window are enough. Without either: refused."""
    pipe, review, source, seen = held
    (review / "FAILED.json").unlink()
    write(review / "short_render_result.json", {"workflow": "short_only", "case_key": "QfKjHJ1A4KM:100",
                                                "longform": None})
    with pytest.raises((ValueError, KeyError)):                       # store has no hearing window
        short_repair.repair(pipe, review, "fix caption")
    assert not seen
    pipe.store = SimpleNamespace(get_case=lambda key: {"start_s": 100, "end_s": 120, "banger": {"why": "x"}})
    result = short_repair.repair(pipe, review, "fix caption")
    assert seen["offset"] == 99 and seen["case"]["start_s"] == 100 and seen["case"]["end_s"] == 120
    receipt = json.loads((result["review_dir"] / "REPAIR.json").read_text())
    assert receipt["source_failed_record"].endswith("short_render_result.json")
    write(review / "short_render_result.json", {"workflow": "short_only", "case_key": "OTHER:100"})
    with pytest.raises(ValueError):                                   # a render result of another hearing
        short_repair.repair(pipe, review, "fix caption")


def test_a_killed_repair_is_marked_interrupted_and_a_stale_lock_says_so(held, tmp_path):
    """games repair 2026-10-07: a crash left REPAIR.json "running" and the lock in place."""
    pipe, review, _source, _seen = held
    dead = review.parent.parent / (review.name + "_repair_dead000000")
    live = review.parent.parent / (review.name + "_repair_live000000")
    for folder, pid in ((dead, 99999999), (live, __import__("os").getpid())):
        folder.mkdir()
        write(folder / "REPAIR.json", {"status": "running", "pid": pid})
    short_repair.repair(pipe, review, "fix caption")
    assert json.loads((dead / "REPAIR.json").read_text())["status"] == "interrupted"
    assert json.loads((live / "REPAIR.json").read_text())["status"] == "running"      # control: still alive
    # a lock whose owner died is reported as stale (never deleted automatically)
    lock = case_lock.LOCK_DIR / "QfKjHJ1A4KM_100.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    write(lock, {"pid": 99999999, "case_key": "QfKjHJ1A4KM:100", "token": "x"})
    with pytest.raises(case_lock.CaseBusyError, match="ENDED"):
        short_repair.repair(pipe, review, "fix caption")
    assert lock.exists()


def test_a_repair_applies_the_cases_reviewed_overrides(held):
    """burrito 2026-10-07: cut_omit and defendant_x lived only in a one-off render script."""
    pipe, review, _source, seen = held
    pipe._defendant_x = None
    result = short_repair.repair(pipe, review, "fix caption")                     # control: no file
    assert "cut_omit" not in seen["case"] and pipe._defendant_x is None
    write(review / "case_overrides.json", {"cut_omit": [[101.0, 103.5]], "defendant_x": 900, "note": "reviewed"})
    result = short_repair.repair(pipe, review, "fix caption")
    assert seen["case"]["cut_omit"] == [[101.0, 103.5]] and pipe._defendant_x == 900.0
    assert json.loads((result["review_dir"] / "case_overrides.json").read_text())["defendant_x"] == 900.0
    assert json.loads((result["review_dir"] / "REPAIR.json").read_text())["case_overrides"]["cut_omit"]
    write(review / "case_overrides.json", {"cut_omit": [[103.5, 101.0]]})        # a reversed span stops it
    with pytest.raises(ValueError, match="cut_omit"):
        short_repair.repair(pipe, review, "fix caption")


def test_a_killed_render_folder_is_repaired_from_its_plan(held):
    """games 2026-10-07: the original folder had short.mp4 and short_plan.json but no FAILED.json and no
    short_render_result.json (the run was killed after the render)."""
    pipe, review, _source, seen = held
    review = review.rename(review.parent / "2026-10-04_QfKjHJ1A4KM_100_short_only")
    (review / "FAILED.json").unlink()
    pipe.store = SimpleNamespace(get_case=lambda key: {"start_s": 100, "end_s": 120, "banger": {"why": "x"}})
    result = short_repair.repair(pipe, review, "fix caption")
    assert seen["case"]["start_s"] == 100
    assert json.loads((result["review_dir"] / "REPAIR.json").read_text())["source_failed_record"].endswith(
        "short_plan.json")
    (review / "short.mp4").unlink()                                   # control: no rendered file, no recovery
    with pytest.raises(ValueError):
        short_repair.repair(pipe, review, "fix caption")
