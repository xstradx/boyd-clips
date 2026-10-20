import sqlite3
from unittest.mock import Mock

from pathlib import Path

from boydclips import longform, pipeline, render
from boydclips.config import load_config
from boydclips.discover import Docket
from boydclips.transcribe import Transcript


def test_produce_gives_package_and_short_one_recalled_story(tmp_path, monkeypatch):
    (tmp_path / 'source.mp4').write_bytes(b'source fixture; rendering is mocked')
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.cfg._data["output"]["short"]["autocrop"] = False
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    pipe.store = Mock()
    pipe.store.conn = sqlite3.connect(':memory:')   # the story ledger reads this
    pipe.store.case_key.return_value = "story:10"
    pipe.store.case_windows.return_value = [(10.0, 250.0), (300.0, 600.0)]
    pipe.store.next_case_start.return_value = 610.0
    pipe.store.save_clip.return_value = "story:10:longform"
    pipe._analyzer = Mock()
    seen = {}

    def package(_analyzer, _transcript, story_case, _key, _review, _short_story=None):
        seen["package_case"] = dict(story_case)
        return {
            "hook_verified": True,
            "hook_line": "hook",
            "summary": "summary",
            "longform_title": "title",
            "short_title": "short title",
            "thumbnail_quote": "REAL WORDS",
            "thumbnail_quote_yellow": "WORDS",
        }

    from boydclips import locked_packaging
    monkeypatch.setattr(locked_packaging, "produce", package)
    monkeypatch.setattr(pipeline, "get_transcript", lambda *args, **kwargs: Transcript("story"))
    monkeypatch.setattr(render, "download_section", lambda *args, **kwargs: (tmp_path / "source.mp4", 0.0))
    # The long-form is ONE entry point now; its own tests render for real.
    monkeypatch.setattr(longform, "resolve_sting", lambda cfg: Path("sting_v2.mp4"))

    def build_longform(**kw):
        seen["longform_windows"] = [tuple(w) for w in kw["windows"]]
        return {"file_path": str(kw["out_path"]), "duration_s": 600.0, "court_call": {"found": False},
                "source_timeline": {"source_path": str(kw["source"]), "offset_s": kw["offset"]}}

    monkeypatch.setattr(longform, "build_longform", build_longform)
    pipe._case_package = Mock()             # headless Claude, stubbed
    pipe._default_short_cover = Mock()

    def short(_source, _offset, story_case, *_args):
        seen["short_case"] = dict(story_case)

    pipe._short_banger = short  # the ONE live Short route (spec 4, 2026-09-28)
    pipe._write_manifest = Mock()
    docket = Docket("story", "Story docket", 3600, "2026-09-12", "morning")
    selected = {
        "eligible": True,
        "start_s": 10.0,
        "end_s": 80.0,
        "hook_start_s": 20.0,
        "proceeding_type": "plea",
        "shortable": True,
        "safety": {"safety_pass": True, "safety_reasoning": "fixture"},
        "scores": {},
        "total_score": 90.0,
    }

    result = pipe.produce(docket, selected)

    # SPEC §4 evidence rides into the manifest record: where the body entered
    # (or that 'court is calling' was not found).
    assert result["longform"]["court_call"] == {"found": False}
    assert result["longform"]["duration_s"] == 600.0
    assert seen["package_case"]["start_s"] == 10.0
    assert seen["package_case"]["end_s"] == 609.0
    assert seen["short_case"]["start_s"] == 10.0
    assert seen["short_case"]["end_s"] == 609.0
    assert seen["short_case"]["story_windows"] == [[10.0, 250.0], [300.0, 609.0]]
    # Every sitting reaches the long-form, padded, the last one capped short
    # of the next case.
    assert seen["longform_windows"] == [(6.0, 253.0), (296.0, 609.0)]
    pipe._write_manifest.assert_called_once()


def test_a_too_short_hearing_is_an_editorial_hold():
    """build_longform raises LongformHold; run_daily files it with the other
    holds (TooShortError keeps its name as a subclass)."""
    assert issubclass(pipeline.TooShortError, longform.LongformHold)
    src = Path(pipeline.__file__).read_text(encoding="utf-8")
    assert "except (longform.LongformHold, EditorialHoldError, capfit.CapFitError)" in src

import pytest  # noqa: E402

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate
