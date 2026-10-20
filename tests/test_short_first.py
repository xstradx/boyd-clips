"""produce(): the Short is made first and survives everything after it; a
hearing already under the long-form floor goes Short-only before the download;
one process per hearing (state/locks); cleanup never sweeps fresh files."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate

from boydclips import longform, pipeline, render
from boydclips.config import load_config
from boydclips.discover import Docket
from boydclips.transcribe import Transcript, Word


def _pipe(tmp_path, monkeypatch, windows):
    (tmp_path / "source.mp4").write_bytes(b"source fixture; rendering is mocked")
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.cfg._data["output"]["short"]["autocrop"] = False
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    pipe.store = Mock()
    pipe.store.conn = sqlite3.connect(":memory:")   # the story ledger reads this
    pipe.store.case_key.side_effect = lambda video, start: f"{video}:{int(start)}"
    pipe.store.case_windows.return_value = windows
    pipe.store.next_case_start.return_value = None
    pipe.store.save_clip.return_value = 1
    pipe._analyzer = Mock()
    monkeypatch.setattr(pipeline, "get_transcript",
                        lambda *a, **k: Transcript("vid", [Word(20.0, "hello")]))
    monkeypatch.setattr(render, "download_section", lambda *a, **k: (tmp_path / "source.mp4", 0.0))
    monkeypatch.setattr(longform, "resolve_sting", lambda cfg: Path("sting.mp4"))
    monkeypatch.setattr(render, "probe_duration", lambda path: 3.2)
    from boydclips import locked_packaging
    monkeypatch.setattr(locked_packaging, "produce", lambda *a: {
        "hook_verified": True, "hook_line": "hook", "summary": "summary",
        "longform_title": "title", "short_title": "short title"})
    monkeypatch.setattr(pipe, "_write_packaging_txt", lambda *a: None)
    monkeypatch.setattr(pipe, "_vertical_source", lambda *a: {"file_path": "v.mp4"})
    monkeypatch.setattr(pipe, "_copy_review_package", lambda *a: None)
    pipe._write_manifest = Mock()
    order = []

    def short(_source, _offset, _case, _key, _pkg, review_dir, *rest):
        order.append("short")
        rest[-1]["short"] = {"file_path": str(review_dir / "short.mp4"), "title": "t", "duration_s": 40.0}

    pipe._short_banger = short
    # The long-form's title + thumbnails come from the case-file package (a headless
    # Claude run, stubbed); "thumbnail" in `order` is the Short cover being prepared.
    pipe._case_package = Mock()
    pipe._default_short_cover = Mock(side_effect=lambda *a: order.append("thumbnail"))
    pipe._short_only_cover = Mock(return_value={"generation_status": "PENDING"})
    return pipe, order


DOCKET = Docket("vid", "docket", 3600, "2026-09-28", "morning")
LONG = [(100.0, 700.0)]          # 607 s padded: clears the 480 s floor
CASE = {"start_s": 100.0, "end_s": 700.0, "proceeding_type": "plea"}


def _longform_ok(order):
    def build(**kw):
        order.append("longform")
        return {"file_path": str(kw["out_path"]), "duration_s": 600.0, "source_timeline": {}}
    return build


def test_short_is_rendered_before_the_longform_and_the_thumbnail(tmp_path, monkeypatch):
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))
    result = pipe.produce(DOCKET, CASE)
    assert order == ["short", "longform", "thumbnail"]
    assert result["longform"]["duration_s"] == 600.0 and "longform_held" not in result
    pipe._default_short_cover.assert_called_once()
    pipe._short_only_cover.assert_not_called()


def _story_short(order):
    def short(_source, _offset, _case, _key, _pkg, review_dir, *rest):
        order.append("short")
        rest[-1]["short"] = {"file_path": str(review_dir / "short.mp4"), "title": "", "duration_s": 50.0,
                             "clip_id": 7, "edit_plan": {
                                 "body_text": "Why did you never report? You never once called.",
                                 "story": {"viewer_question": "why?", "hook_line": "Why did you never report?",
                                           "payoff_line": "You never once called."}}}
    return short


@pytest.mark.parametrize("angle_ok", [True, False])
def test_packaging_is_written_after_the_short_from_its_story(tmp_path, monkeypatch, angle_ok):
    """One plan: the titles see the Short's story; a cover off that story holds
    the packaging (no covers built), never the renders."""
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    from boydclips import locked_packaging
    seen = {}

    def package(*args):
        order.append("package")
        seen["story"] = args[5]
        return {"hook_verified": True, "hook_line": "hook", "summary": "summary", "longform_title": "title",
                "short_title": "Judge Boyd Asks Why He Never Reported",
                "angle_match": {"ok": angle_ok, "detail": "cover_text '8 MONTHS' states 8 month but the Short "
                                                          "never shows it"}}

    monkeypatch.setattr(locked_packaging, "produce", package)
    pipe._short_banger = _story_short(order)
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))
    result = pipe.produce(DOCKET, CASE)
    assert order[:2] == ["short", "package"]
    assert seen["story"]["hook_line"] == "Why did you never report?"
    assert seen["story"]["shown"].endswith("never once called.")
    assert result["short"]["title"] == "Judge Boyd Asks Why He Never Reported"
    pipe.store.set_clip_title.assert_called_with(7, "Judge Boyd Asks Why He Never Reported")
    assert result["longform"]["duration_s"] == 600.0                      # renders stand either way
    if angle_ok:
        assert order[-1] == "thumbnail" and "packaging_held" not in result
        pipe._default_short_cover.assert_called_once()
    else:
        assert "thumbnail" not in order and "angle_match" in result["packaging_held"]["reason"]
        assert result["thumbnail"]["error"].startswith("no case-file package")
        pipe._default_short_cover.assert_not_called()


def test_a_held_longform_keeps_the_short_and_records_why(tmp_path, monkeypatch):
    """bHAuH5U4NYI:8338: the hold used to take the Short down with it."""
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)

    def held(**kw):
        order.append("longform")
        raise longform.LongformHold("hearing is 228s after the SPEC §4 cuts, under the 480s floor")

    monkeypatch.setattr(longform, "build_longform", held)
    result = pipe.produce(DOCKET, CASE)
    assert order == ["short", "longform"]           # no long-form thumbnail
    assert result["short"]["file_path"].endswith("short.mp4")
    assert result["longform"] is None and result["workflow"] == "short_only"
    assert result["longform_held"]["status"] == "held"
    assert "228s" in result["longform_held"]["reason"]
    assert "FULL VIDEO OUT NOW" in result["longform_held"]["short_end_card_warning"]
    # The Short's cover is prepared on its own (no A/B/C set to bind it to).
    assert result["short"]["vertical_thumbnail"] == {"generation_status": "PENDING"}
    pipe._write_manifest.assert_called_once()
    assert not (tmp_path / "out" / "review" / "2026-09-28_vid_100" / "FAILED.json").exists()


def test_a_held_longform_without_a_short_still_raises(tmp_path, monkeypatch):
    """Negative control: nothing to keep, so the hold is the result."""
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    pipe._short_banger = lambda *a: order.append("short")          # refuses: no result["short"]
    monkeypatch.setattr(longform, "build_longform",
                        Mock(side_effect=longform.LongformHold("too short")))
    with pytest.raises(longform.LongformHold):
        pipe.produce(DOCKET, CASE)
    pipe._write_manifest.assert_not_called()


def test_held_longform_is_written_into_manifest_and_review(tmp_path, monkeypatch):
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.store = Mock(case_key=lambda video, start: f"{video}:{int(start)}")  # the manifest records case_key
    pipe.cfg = load_config()
    pipe._analyzer = Mock(prompt_versions={}, usage_events=[], calls_used=0)
    monkeypatch.setattr(pipe, "_write_packaging_txt", lambda *a: None)
    case = {"start_s": 100.0, "end_s": 300.0, "total_score": 80.0, "scores": {},
            "safety": {"safety_pass": True, "safety_reasoning": "fixture"}}
    held = {"status": "held", "error_type": "LongformHold", "reason": "under the 480s floor",
            "short_end_card_warning": "short.mp4 ends on the 'FULL VIDEO OUT NOW' end card"}
    result = {"case_key": "vid:100", "longform": None, "longform_held": held,
              "short": {"file_path": "short.mp4", "title": "t", "duration_s": 40.0},
              "thumbnail": {"error": "CoverGenError: no frame"}}
    pipe._write_manifest(tmp_path, DOCKET, case, {"hook_line": "h", "hook_verified": True}, result)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["longform_held"] == held
    assert "longform" not in manifest["outputs"]
    assert manifest["outputs"]["thumbnail"] == {"error": "CoverGenError: no frame"}
    review = (tmp_path / "REVIEW.txt").read_text(encoding="utf-8")
    assert review.splitlines()[3].startswith("!!! LONG-FORM HELD")
    assert "FULL VIDEO OUT NOW" in review
    assert "TITLE + THUMBNAILS (case-file package)\n  MISSING — CoverGenError" in review


def test_under_the_floor_before_download_goes_short_only(tmp_path, monkeypatch):
    """228 s of hearing + a 3.2 s sting is under 480 s: Short-only from the start."""
    pipe, _ = _pipe(tmp_path, monkeypatch, [(100.0, 328.0)])
    # 2026-10-14 SPEC: the live config has no floor (min_duration_s: 0, "story decides length").
    # A configured floor must still route to Short-only before the download, so set one here.
    pipe.cfg._data["output"]["longform"]["min_duration_s"] = 480
    monkeypatch.setattr(longform, "build_longform", Mock(side_effect=AssertionError("no long-form")))
    only = Mock(return_value={"workflow": "short_only"})
    monkeypatch.setattr(pipe, "_produce_short_only", only)
    pipe.produce(DOCKET, {"start_s": 100.0, "end_s": 328.0})
    only.assert_called_once()
    assert only.call_args.args[7].name == "2026-09-28_vid_100_short_only"   # review_dir


def test_over_the_floor_stays_full_pair(tmp_path, monkeypatch):
    """Negative control, and the sting counts: 477 s + 3.2 s clears 480 s."""
    pipe, order = _pipe(tmp_path, monkeypatch, [(104.0, 574.0)])      # 477 s padded
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))
    only = Mock()
    monkeypatch.setattr(pipe, "_produce_short_only", only)
    result = pipe.produce(DOCKET, {"start_s": 104.0, "end_s": 574.0, "proceeding_type": "plea"})
    only.assert_not_called()
    assert result["longform"] is not None


def test_a_second_run_on_the_same_hearing_is_refused(tmp_path, monkeypatch):
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))
    lock = tmp_path / "state" / "locks" / "vid_100.lock"
    with pipe._hearing_lock("vid", 100.0):
        assert lock.is_file() and json.loads(lock.read_text(encoding="utf-8"))["pid"] == os.getpid()
        with pytest.raises(pipeline.HearingBusyError, match="vid_100.lock"):
            pipe.produce(DOCKET, CASE)
        assert order == [] and not (tmp_path / "out").exists()
        # Negative control: another hearing is not blocked.
        pipe.produce(DOCKET, {**CASE, "start_s": 200.0})
    assert not lock.exists()
    order.clear()
    pipe.produce(DOCKET, CASE)                     # released: the hearing runs
    assert order == ["short", "longform", "thumbnail"] and not lock.exists()


def test_the_lock_is_released_when_produce_fails(tmp_path, monkeypatch):
    pipe, _ = _pipe(tmp_path, monkeypatch, LONG)
    monkeypatch.setattr(render, "download_section", Mock(side_effect=RuntimeError("403")))
    with pytest.raises(RuntimeError, match="403"):
        pipe.produce(DOCKET, CASE)
    assert not (tmp_path / "state" / "locks" / "vid_100.lock").exists()


def test_cleanup_never_removes_a_file_touched_in_the_last_hours(tmp_path):
    from types import SimpleNamespace
    from boydclips.state import Store
    pipe = object.__new__(pipeline.Pipeline)
    pipe.work = tmp_path / "work"
    pipe.store = Store(tmp_path / "state.db")
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: {"retention.work_days": 0}.get(key, default))
    folder = pipe.work / "vid"
    folder.mkdir(parents=True)
    fresh, old = folder / "vid_100.mp4", folder / "vid_900.mp4"
    for path, hours in ((fresh, 1), (old, 24)):
        path.write_bytes(b"x")
        when = time.time() - hours * 3600
        os.utime(path, (when, when))
    pipe.cleanup()
    assert fresh.exists(), "a section another run in the batch is using"
    assert not old.exists(), "negative control: work_days 0 still removes a day-old section"
    pipe.store.close()
