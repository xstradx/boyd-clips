"""A failed produce() leaves FAILED.json; a retry is not blocked; manifests carry
transcript provenance and the parsed session."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

from unittest.mock import Mock
import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import discover, pipeline  # noqa: E402
from boydclips.config import load_config  # noqa: E402
from boydclips.state import Store  # noqa: E402
from boydclips.transcribe import Transcript, Word  # noqa: E402

TITLE = "MON, SEPT 21, 2026/JUDGE STEPHANIE BOYD/187TH DIST COURT/AFT DOC & JURY TRIAL:  STATE CORTEZ PART 1"


def _pipe(tmp_path, monkeypatch) -> pipeline.Pipeline:
    pipe = object.__new__(pipeline.Pipeline)
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    pipe.store = SimpleNamespace(case_key=lambda video, start: f"{video}:{int(start)}",
                                 case_windows=lambda video, start: [],
                                 next_case_start=lambda video, start: None)
    values = {"output.longform": {"pad_before_s": 4, "pad_after_s": 3},
              "output.short": {"editor": "v2"}}
    pipe.cfg = SimpleNamespace(require=lambda key: values[key],
                               get=lambda key, default=None: default)
    pipe._analyzer = SimpleNamespace()
    monkeypatch.setattr(pipe, "_story_memory", lambda *args: None)
    transcript = Transcript("vid", [Word(100.0, "court"), Word(101.0, "is"), Word(102.0, "calling")])
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: transcript)
    return pipe


def _docket():
    return discover.Docket("vid", TITLE, 10121, "2026-09-21", discover.parse_session(TITLE))


# Long enough for the 480 s long-form floor, so produce() stays on the full-pair route.
CASE = {"start_s": 100.0, "end_s": 700.0}


def test_download_failure_leaves_a_failed_record_and_reraises(tmp_path, monkeypatch):
    pipe = _pipe(tmp_path, monkeypatch)

    def no_network(*args, **kwargs):
        raise RuntimeError("yt-dlp failed (1): HTTP Error 403")

    monkeypatch.setattr(pipeline.render, "download_section", no_network)
    with pytest.raises(RuntimeError, match="403"):
        pipe.produce(_docket(), CASE)
    review = tmp_path / "out" / "review" / "2026-09-21_vid_100"
    record = json.loads((review / "FAILED.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed"
    assert record["stage"] == "download" and record["stage_function"] == "render.download_section"
    assert record["error_type"] == "RuntimeError" and "403" in record["error"]
    assert record["case_key"] == "vid:100" and record["failed_at"]
    assert record["files_present"] == []
    assert any("403" in line for line in record["traceback_tail"])


def test_failure_before_the_folder_exists_creates_nothing(tmp_path, monkeypatch):
    """Negative control: story memory refuses before any folder is made."""
    pipe = _pipe(tmp_path, monkeypatch)

    def reused(*args):
        raise pipeline.StoryReuseError("already packaged")

    monkeypatch.setattr(pipe, "_story_memory", reused)
    with pytest.raises(pipeline.StoryReuseError):
        pipe.produce(_docket(), CASE)
    assert not (tmp_path / "out" / "review").exists()


def test_an_editorial_hold_is_recorded_as_held_with_its_stage(tmp_path, monkeypatch):
    pipe = _pipe(tmp_path, monkeypatch)
    source = tmp_path / "section.mp4"
    source.write_bytes(b"x")
    monkeypatch.setattr(pipeline.render, "download_section", lambda *a, **k: (source, 90.0))

    def hold(*args, **kwargs):
        raise pipeline.EditorialHoldError("no source-backed hook")

    import boydclips.locked_packaging as locked
    monkeypatch.setattr(locked, "produce", hold)
    with pytest.raises(pipeline.EditorialHoldError):
        pipe.produce(_docket(), CASE)
    record = json.loads((tmp_path / "out" / "review" / "2026-09-21_vid_100" / "FAILED.json")
                        .read_text(encoding="utf-8"))
    assert record["status"] == "held" and record["stage"] == "package"


def test_a_retry_archives_the_old_record_and_writes_its_own(tmp_path, monkeypatch):
    pipe = _pipe(tmp_path, monkeypatch)
    review = tmp_path / "out" / "review" / "2026-09-21_vid_100"
    monkeypatch.setattr(pipeline.render, "download_section",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("first")))
    with pytest.raises(RuntimeError):
        pipe.produce(_docket(), CASE)
    (review / "partial.log").write_text("left by the first attempt", encoding="utf-8")
    monkeypatch.setattr(pipeline.render, "download_section",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("second")))
    with pytest.raises(RuntimeError):
        pipe.produce(_docket(), CASE)
    current = json.loads((review / "FAILED.json").read_text(encoding="utf-8"))
    archived = list(review.glob("_failed_attempts/*/FAILED.json"))
    assert current["error"] == "second"
    assert len(archived) == 1 and json.loads(archived[0].read_text(encoding="utf-8"))["error"] == "first"
    # A full-pair retry leaves the other files where the new render overwrites them.
    assert (review / "partial.log").exists()


def test_run_case_rebuilds_the_docket_session_from_the_stored_title(tmp_path, monkeypatch):
    pipe = object.__new__(pipeline.Pipeline)
    pipe.store = Store(tmp_path / "state.db")
    pipe.out = tmp_path / "out"
    pipe.store.add_docket("vid", TITLE, "2026-09-21", 10121)
    pipe.store.save_case("vid", {"start_s": 100.0, "end_s": 400.0,
                                 "safety": {"safety_pass": True}, "eligible": True,
                                 "rubric_version": "x"}, 1)
    pipe.cfg = SimpleNamespace(get=lambda key, default=None:
                               False if key == "analysis.banger_finder.enabled" else default)
    monkeypatch.setattr(pipeline.analyze, "current_rubric_version", lambda: "x")
    monkeypatch.setattr(pipeline.analyze, "RUBRIC_VERSION_KEY", "rubric_version")
    seen = {}
    monkeypatch.setattr(pipe, "produce", lambda docket, case, **k: seen.setdefault("d", docket)
                        and {"review_dir": "r"})
    pipe.run_case("vid:100")
    assert seen["d"].session == "afternoon"
    assert seen["d"].stream_kind == discover.STREAM_DOCKET_AND_JURY
    pipe.store.close()


def test_manifest_records_transcript_provenance_session_and_stream_kind(tmp_path):
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.store = Mock(case_key=lambda video, start: f"{video}:{int(start)}")  # the manifest records case_key
    pipe.cfg = load_config()
    pipe._analyzer = SimpleNamespace(prompt_versions={}, usage_events=[], calls_used=0)
    transcript = Transcript("vid", [Word(100.0, "court")], "auto_captions+whisper:large-v3-turbo@90-420")
    pipe._manifest_transcript = pipeline._transcript_provenance(transcript)
    case = {"start_s": 100.0, "end_s": 400.0, "safety": {"safety_reasoning": "fixture"},
            "scores": {}, "total_score": 12.0, "grounding_warnings": ["money_moment_s cleared"]}
    result = {"case_key": "vid:100", "short_editor": None, "short": None,
              "longform": {"file_path": "longform.mp4", "duration_s": 60.0,
                           "title": "T", "description": "D"}}
    review = tmp_path / "review"
    review.mkdir()
    pipe._write_manifest(review, _docket(), case, {"hook_verified": True}, result)
    manifest = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["transcript"]["source"] == "auto_captions+whisper:large-v3-turbo@90-420"
    assert manifest["transcript"]["sha256"] == transcript.sha256()
    assert manifest["source"]["session"] == "afternoon"
    assert manifest["source"]["stream_kind"] == discover.STREAM_DOCKET_AND_JURY
    assert manifest["case"]["grounding_warnings"] == ["money_moment_s cleared"]
