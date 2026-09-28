"""Focused proof for the full-case 9:16 vertical source.

Four checks, all of them about wiring rather than taste:

* tools/make_vertical_source.py detects the Zoom tiles, narrows each one to its
  1080x960 slot and renders ONCE with ass_path=None and cta=None — and falls
  back to the auto layout (planning nothing) when the tiles cannot be measured.
* Pipeline.produce writes review_dir/vertical_source.mp4 from the DOWNLOADED
  full case section, after the long-form render and before the short.
* That step makes no model call.
* manifest outputs and REVIEW.txt carry the file; a failure is reported instead
  of losing the rest of the package.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
for _extra in (ROOT / "src", ROOT / "tools"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

import make_vertical_source as mvs  # noqa: E402  (needs tools/ on sys.path)
from boydclips import pipeline, render  # noqa: E402
from boydclips import longform as lf_module  # noqa: E402
from boydclips.config import load_config  # noqa: E402
from boydclips.discover import Docket  # noqa: E402
from boydclips.transcribe import Transcript  # noqa: E402


def test_make_vertical_source_measures_the_tiles_then_renders_once_without_text(tmp_path, monkeypatch):
    src = tmp_path / "case.mp4"
    src.write_bytes(b"source fixture")
    out = tmp_path / "review" / "vertical_source.mp4"
    tiles = ("crop=628:348:6:186", "crop=628:488:646:186")
    planned = ("crop=522:348:59:186", "crop=384:488:768:186")
    calls: list[str] = []
    aspects: list[float] = []
    seen: dict[str, object] = {}
    cfg = {"fps": 30}

    def content_crop(_source, *_args, **_kwargs):
        calls.append("detect_content_crop")
        return "crop=1274:470:3:183"

    def tile_crops(_source, *_args, **_kwargs):
        calls.append("detect_tile_crops")
        return tiles

    def fill(tile, target_aspect, *_args, **_kwargs):
        calls.append(f"plan_fill_window:{tile}")
        aspects.append(target_aspect)
        return planned[len(aspects) - 1]

    def short(*args, **kwargs):
        calls.append("render_short")
        seen["args"] = args
        seen["kwargs"] = kwargs
        return 1234.5

    monkeypatch.setattr(render, "probe_duration", lambda _path: 1234.5)
    monkeypatch.setattr(render, "detect_content_crop", content_crop)
    monkeypatch.setattr(render, "detect_tile_crops", tile_crops)
    monkeypatch.setattr(render, "plan_fill_window", fill)
    monkeypatch.setattr(render, "render_short", short)

    got = mvs.make_vertical_source(src, out, cfg)

    assert got == out
    assert out.parent.is_dir()
    assert calls == [
        "detect_content_crop",
        "detect_tile_crops",
        f"plan_fill_window:{tiles[0]}",
        f"plan_fill_window:{tiles[1]}",
        "render_short",
    ]
    assert aspects == [mvs.SLOT_ASPECT, mvs.SLOT_ASPECT]

    source_arg, offset_arg, segments_arg, cfg_arg = seen["args"]
    kwargs = seen["kwargs"]
    assert source_arg == src and offset_arg == 0.0
    assert segments_arg == [render.Segment(0.0, 1234.5)]      # the whole file
    assert cfg_arg["vertical_mode"] == "duo_fill"
    assert cfg_arg["resolution"] == [1080, 1920]
    assert cfg_arg["fps"] == 30                               # caller config rides along
    assert cfg == {"fps": 30}                                 # and is not mutated
    assert kwargs["ass_path"] is None                         # no captions
    assert kwargs["cta"] is None                              # no call to action
    assert kwargs["crop"] == "crop=1274:470:3:183"
    assert kwargs["tile_crops"] == planned
    assert kwargs["out_path"] == out
    for key in ("duo_punch", "duo_punch_filters", "duo_punch_post"):
        assert key not in kwargs                              # no punch-ins


def test_make_vertical_source_falls_back_to_auto_when_the_tiles_are_not_measurable(
        tmp_path, monkeypatch):
    """Negative control: unmeasurable halves must not be forced into a duo."""
    src = tmp_path / "case.mp4"
    src.write_bytes(b"source fixture")
    out = tmp_path / "vertical_source.mp4"
    calls: list[str] = []
    seen: dict[str, object] = {}

    def nothing(_source, *_args, **_kwargs):
        calls.append("detect_content_crop")
        return None

    monkeypatch.setattr(render, "probe_duration", lambda _path: 42.0)
    monkeypatch.setattr(render, "detect_content_crop", nothing)
    monkeypatch.setattr(render, "detect_tile_crops", lambda *a, **k: calls.append("detect_tile_crops"))
    monkeypatch.setattr(render, "plan_fill_window",
                        lambda *a, **k: calls.append("plan_fill_window") or "crop=2:2:0:0")

    def short(*args, **kwargs):
        calls.append("render_short")
        seen["args"] = args
        seen["kwargs"] = kwargs
        return 42.0

    monkeypatch.setattr(render, "render_short", short)

    mvs.make_vertical_source(src, out, cfg={"fps": 30})

    assert calls == ["detect_content_crop", "detect_tile_crops", "render_short"]
    assert seen["args"][3]["vertical_mode"] == "auto"
    assert seen["args"][3]["resolution"] == [1080, 1920]
    assert seen["kwargs"]["tile_crops"] is None
    assert seen["kwargs"]["ass_path"] is None and seen["kwargs"]["cta"] is None


def _harness(tmp_path, monkeypatch, order: list[str], seen: dict[str, object],
             *, vertical: str):
    """A Pipeline.produce fixture: real produce/_write_manifest, stubbed media."""
    (tmp_path / "source.mp4").write_bytes(b"source fixture; rendering is mocked")
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.cfg._data["analysis"]["producer_brain"]["enabled"] = False
    pipe.cfg._data["analysis"]["producer_brain"]["skip_for_payoff_first"] = False
    pipe.cfg._data["output"]["short"]["autocrop"] = False
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", tmp_path / "review_inbox")
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", tmp_path / "boyd_today")
    pipe.store = Mock()
    pipe.store.conn = sqlite3.connect(":memory:")   # the story ledger reads this
    pipe.store.case_key.return_value = "story:10"
    pipe.store.case_windows.return_value = [(10.0, 250.0), (300.0, 500.0)]
    pipe.store.next_case_start.return_value = 510.0
    pipe.store.save_clip.return_value = "story:10:longform"
    pipe._analyzer = Mock(prompt_versions={}, usage_events=[], calls_used=0)
    pipe._analyzer.packaging_fields.return_value = {
        "violation": "you never report", "outcome": "eight months",
        "hook_line": "Why did you never report?",
    }
    pipe._analyzer.packaging_titles.return_value = {
        "A": "Judge Boyd Grills Man Who Never Reported to Probation",
        "B": "Judge Boyd Sends Him to State Jail for EIGHT MONTHS",
        "C": "Judge Boyd SNAPS at Probationer Who Skipped Every Check-In",
    }
    from boydclips.transcribe import Word
    text = "Why did you never report? I sentence you to eight months in state jail."
    transcript = Transcript("story", [Word(20+i*.3, w) for i,w in enumerate(text.split())])
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: transcript)
    monkeypatch.setattr(render, "download_section",
                        lambda *a, **k: (tmp_path / "source.mp4", 0.0))
    monkeypatch.setattr(render, "probe_duration", lambda _path: 600.0)

    def build_longform(**kw):
        order.append("longform")
        return {"file_path": str(kw["out_path"]), "duration_s": 600.0,
                "source_timeline": {"source_path": str(kw["source"]), "offset_s": kw["offset"]}}

    # The long-form is one entry point (boydclips.longform); it has its own
    # rendering tests, so the produce harness stubs it whole.
    monkeypatch.setattr(lf_module, "resolve_sting", lambda cfg: Path("sting_v2.mp4"))
    monkeypatch.setattr(lf_module, "build_longform", build_longform)

    def vertical_fn(source, out_path, cfg=None):
        order.append("vertical_source")
        seen["vertical_source"] = Path(source)
        seen["vertical_out"] = Path(out_path)
        seen["vertical_cfg"] = dict(cfg or {})
        seen["analyzer_calls_at_vertical"] = len(pipe._analyzer.mock_calls)
        if vertical == "ok":
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            Path(out_path).write_bytes(b"vertical source fixture")
            return Path(out_path)
        raise RuntimeError("ffmpeg missing")

    monkeypatch.setattr(mvs, "make_vertical_source", vertical_fn)
    pipe._produce_thumbnail = Mock(
        return_value={"file_path": str(tmp_path / "A.jpg"), "status": "candidate"})

    def short(*args):
        order.append("short")
        review = Path(args[5])
        (review / "short_window_cut.mp4").write_bytes(b"short window fixture")
        args[-1]["short"] = {
            "clip_id": "story:10:short",
            "file_path": str(review / "short.mp4"),
            "title": "short title",
            "duration_s": 52.0,
            "hook_verified": True,
        }

    pipe._short_banger = short  # the ONE live Short route (spec 4, 2026-09-28)
    # This harness stubs every media renderer. Exercise the real cover renderer
    # separately with measured faces, while checking produce invokes it here.
    def cover(review, text, short_path):
        output=review/'short_cover.png'
        from PIL import Image
        Image.new('RGB',(1080,1920),'navy').save(output)
        seen['cover_text']=text
        return {'file_path':str(output),'layout':'moore_large_faces_white_red_v1'}
    monkeypatch.setattr(pipeline.short_thumbnail,'build_default',cover)
    return pipe


def _docket():
    return Docket("story", "Story docket", 3600, "2026-09-12", "morning")


def test_payoff_produce_skips_both_large_producer_and_legacy_packager(tmp_path, monkeypatch):
    from boydclips.transcribe import Word
    pipe = _harness(tmp_path, monkeypatch, [], {}, vertical="ok")
    pipe.cfg._data["analysis"]["producer_brain"].update(enabled=True, skip_for_payoff_first=True)
    text = "Why did you never report? I sentence you to eight months in state jail."
    transcript = Transcript("story", [Word(20 + i * .3, w) for i, w in enumerate(text.split())])
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: transcript)
    pipe._analyzer.producer_plan.side_effect = AssertionError("large plan called")
    pipe._analyzer.package.side_effect = AssertionError("legacy packager called")
    result = pipe.produce(_docket(), _case())
    pipe._analyzer.producer_plan.assert_not_called()
    pipe._analyzer.package.assert_not_called()
    assert result["short"]
    packaging = next(pipe.out.rglob("PACKAGING.txt")).read_text(encoding="utf-8")
    assert 'BEST LINE: "Why did you never report?"' in packaging
    # The checked title + ruling words, not the raw court quote (2026-09-28 audit).
    assert "WHAT HAPPENS: Judge Boyd" in packaging and "Outcome: Eight months in jail." in packaging
    assert "The court states" not in packaging


def test_vertical_source_inherits_smaller_encode_without_changing_framing(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "probe_duration", lambda *a: 600.0)
    monkeypatch.setattr(render, "detect_content_crop", lambda *a: None)
    tiles = ("crop=628:348:6:186", "crop=628:488:646:186")
    monkeypatch.setattr(render, "detect_tile_crops", lambda *a: tiles)
    encode = Mock(return_value=600.0)
    monkeypatch.setattr(render, "render_short", encode)
    mvs.make_vertical_source(tmp_path / "source.mp4", tmp_path / "vertical_source.mp4")
    args, kwargs = encode.call_args
    assert args[3]["encode"] == {"mode": "crf", "preset": "veryfast", "crf": 22,
                                 "maxrate": "8M", "bufsize": "16M"}
    assert args[2][0].duration == 600
    assert kwargs["tile_crops"] == tuple(render.plan_fill_window(t, 1080 / 960) for t in tiles)


def test_quote_mismatch_continues_produce_and_desktop_copy(tmp_path, monkeypatch):
    from boydclips.transcribe import Word
    order = []
    pipe = _harness(tmp_path, monkeypatch, order, {}, vertical="ok")
    pipe.cfg._data["analysis"]["producer_brain"].update(enabled=True, skip_for_payoff_first=True)
    text = "Why did you never report? I sentence you to eight months in state jail."
    transcript = Transcript("story", [Word(20 + i * .3, w) for i, w in enumerate(text.split())])
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: transcript)
    original_short = pipe._short_banger

    def short(*args):
        original_short(*args)
        (Path(args[5]) / "short.mp4").write_bytes(b"offline render fixture")

    pipe._short_banger = short  # the ONE live Short route (spec 4, 2026-09-28)
    result = pipe.produce(_docket(), {**_case(), "hook_quote": "The moon is made of cheese."})
    assert order == ["short", "longform", "vertical_source"]
    copied = list((tmp_path / "boyd_today").glob("*/PACKAGING.txt"))
    assert len(copied) == 1
    assert 'BEST LINE: "Why did you never report?"' in copied[0].read_text(encoding="utf-8")
    assert copied[0].with_name("short.mp4").read_bytes() == b"offline render fixture"
    pipe._analyzer.producer_plan.assert_not_called()
    assert result["short"]


def _case():
    return {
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


def test_produce_writes_a_full_case_vertical_source_from_the_downloaded_source(tmp_path, monkeypatch):
    order: list[str] = []
    seen: dict[str, object] = {}
    pipe = _harness(tmp_path, monkeypatch, order, seen, vertical="ok")

    result = pipe.produce(_docket(), _case())

    # correct source: the DOWNLOADED full case section (the long-form's source),
    # never a short window cut.
    assert seen["vertical_source"] == tmp_path / "source.mp4"
    assert seen["vertical_source"] == Path(result["longform"]["source_timeline"]["source_path"])
    assert seen["vertical_source"] != result["review_dir"] / "short_window_cut.mp4"

    # call order/location: once, after the long-form render, before the short.
    assert order == ["short", "longform", "vertical_source"]
    # produce hands over the configured short block unchanged; forcing duo_fill
    # and 1080x1920 is the tool's own job (proven above).
    assert seen["vertical_cfg"] == dict(pipe.cfg.require("output.short"))

    # output path.
    out = Path(result["vertical_source"]["file_path"])
    assert out == result["review_dir"] / "vertical_source.mp4"
    assert out.is_file()

    # no extra model calls: packaging fields + brain titles (2026-09-28), nothing else.
    # + the stranger click check on the titles (2026-09-28)
    assert [c[0] for c in pipe._analyzer.mock_calls] == ["packaging_fields", "packaging_titles",
                                                        "packaging_click_check"]
    assert seen["analyzer_calls_at_vertical"] == 3

    # manifest outputs and REVIEW.txt carry the file.
    manifest = json.loads((result["review_dir"] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["outputs"]["vertical_source"]["file_path"] == str(out)
    assert manifest["outputs"]["vertical_source"]["duration_s"] == 600.0
    review = (result["review_dir"] / "REVIEW.txt").read_text(encoding="utf-8")
    assert "vertical_source.mp4" in review
    assert "for manual recutting" in review
    assert "PACKAGING.txt" in review
    packaging = (result["review_dir"] / "PACKAGING.txt").read_text(encoding="utf-8")
    recommended = result["package"]["recommended_pair"]
    pair = next(row for row in result["package"]["packaging_pairs"]
                if row["label"] == recommended)
    assert f"RECOMMENDED_PAIR: {recommended}" in packaging
    assert f"TITLE_{recommended}: {pair['title']}" in packaging
    assert f"THUMB_{recommended}: {pair['thumbnail_text']}" in packaging
    assert "Rewrite" not in packaging
    assert "UPLOAD: ONE video" in packaging



def test_review_package_copy_is_best_effort_and_case_scoped(tmp_path, monkeypatch):
    review_dir = tmp_path / "2026-09-20_story_10"
    review_dir.mkdir()
    (review_dir / "longform.mp4").write_bytes(b"longform")
    (review_dir / "short.mp4").write_bytes(b"short")
    (review_dir / "vertical_source.mp4").write_bytes(b"vertical")
    (review_dir / "PACKAGING.txt").write_text("paste me", encoding="utf-8")
    (review_dir / "thumbnail_quote.jpg").write_bytes(b"thumbnail")
    (review_dir / "REVIEW.txt").write_text("do not copy", encoding="utf-8")
    result = {"thumbnail": {"file_path": str(review_dir / "thumbnail_quote.jpg")}}
    inbox = tmp_path / "inbox"
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", inbox)
    today = tmp_path / "today"
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", today)

    report = pipeline.Pipeline._copy_review_package(
        pipeline.Pipeline.__new__(pipeline.Pipeline), review_dir, result,
    )

    destination = inbox / review_dir.name
    today_destination = today / review_dir.name
    assert report["errors"] == []
    assert report["today_errors"] == []
    assert set(report["copied"]) == {
        "longform.mp4", "short.mp4", "vertical_source.mp4", "thumbnail_quote.jpg",
        "PACKAGING.txt",
    }
    assert sorted(path.name for path in destination.iterdir()) == [
        "PACKAGING.txt", "longform.mp4", "short.mp4", "thumbnail_quote.jpg",
        "vertical_source.mp4",
    ]
    assert sorted(path.name for path in today_destination.iterdir()) == [
        "PACKAGING.txt", "longform.mp4", "short.mp4", "thumbnail_quote.jpg",
        "vertical_source.mp4",
    ]
    assert not (destination / "REVIEW.txt").exists()


def test_review_package_copy_failure_is_reported_without_touching_the_bundle(
        tmp_path, monkeypatch):
    review_dir = tmp_path / "2026-09-20_story_10"
    review_dir.mkdir()
    files = {
        "longform.mp4": b"longform",
        "short.mp4": b"short",
        "vertical_source.mp4": b"vertical",
        "thumbnail_quote.jpg": b"thumbnail",
    }
    for name, body in files.items():
        (review_dir / name).write_bytes(body)
    result = {"thumbnail": {"file_path": str(review_dir / "thumbnail_quote.jpg")}}
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", tmp_path / "inbox")
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", tmp_path / "today")

    real_copy = pipeline.shutil.copy2

    def failing_copy(source, destination):
        if Path(source).name == "short.mp4":
            raise OSError("inbox full")
        return real_copy(source, destination)

    monkeypatch.setattr(pipeline.shutil, "copy2", failing_copy)

    report = pipeline.Pipeline._copy_review_package(
        pipeline.Pipeline.__new__(pipeline.Pipeline), review_dir, result,
    )

    assert report["errors"] == ["short.mp4: inbox full"]
    assert set(report["copied"]) == {
        "longform.mp4", "vertical_source.mp4", "thumbnail_quote.jpg",
    }
    for name, body in files.items():
        assert (review_dir / name).read_bytes() == body


def test_review_package_rerun_overwrites_current_files_and_removes_stale_media(
        tmp_path, monkeypatch):
    review_dir = tmp_path / "2026-09-20_story_10"
    review_dir.mkdir()
    inbox = tmp_path / "inbox"
    today = tmp_path / "today"
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", inbox)
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", today)
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)

    for name, body in {
        "longform.mp4": b"old long",
        "short.mp4": b"old short",
        "vertical_source.mp4": b"old vertical",
        "PACKAGING.txt": b"old packaging",
        "old_thumbnail.jpg": b"old thumbnail",
    }.items():
        (review_dir / name).write_bytes(body)
    pipe._copy_review_package(
        review_dir, {"thumbnail": {"file_path": str(review_dir / "old_thumbnail.jpg")}},
    )

    (review_dir / "longform.mp4").unlink()
    (review_dir / "old_thumbnail.jpg").unlink()
    (review_dir / "short.mp4").write_bytes(b"new short")
    (review_dir / "vertical_source.mp4").write_bytes(b"new vertical")
    (review_dir / "PACKAGING.txt").write_bytes(b"new packaging")
    (review_dir / "latest_thumbnail.png").write_bytes(b"new thumbnail")
    pipe._copy_review_package(
        review_dir, {"thumbnail": {"file_path": str(review_dir / "latest_thumbnail.png")}},
    )

    for root in (inbox, today):
        destination = root / review_dir.name
        assert sorted(path.name for path in destination.iterdir()) == [
            "PACKAGING.txt", "latest_thumbnail.png", "short.mp4", "vertical_source.mp4",
        ]
        assert (destination / "short.mp4").read_bytes() == b"new short"
        assert (destination / "latest_thumbnail.png").read_bytes() == b"new thumbnail"
        assert not (destination / "longform.mp4").exists()
        assert not (destination / "old_thumbnail.jpg").exists()


def test_a_failed_vertical_source_is_reported_without_losing_the_package(tmp_path, monkeypatch):
    """Negative control: the review aid is optional, and says why it is missing."""
    order: list[str] = []
    seen: dict[str, object] = {}
    pipe = _harness(tmp_path, monkeypatch, order, seen, vertical="boom")

    result = pipe.produce(_docket(), _case())

    assert "ffmpeg missing" in result["vertical_source"]["error"]
    assert not (result["review_dir"] / "vertical_source.mp4").exists()
    assert order == ["short", "longform", "vertical_source"]   # the short ran first
    review = (result["review_dir"] / "REVIEW.txt").read_text(encoding="utf-8")
    assert "VERTICAL SOURCE" in review and "ffmpeg missing" in review
    manifest = json.loads((result["review_dir"] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["outputs"]["vertical_source"] == {"error": "ffmpeg missing"}
