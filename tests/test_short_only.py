"""Short-only routing must leave the full-pair and publication paths alone."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from boydclips import cli, discover, locked_packaging, payoff_editor, pipeline  # noqa: E402


@pytest.fixture(autouse=True)
def _brain_copy(monkeypatch):
    monkeypatch.setattr(pipeline.Pipeline, "analyzer", property(lambda self: None), raising=False)
    monkeypatch.setattr(locked_packaging, "produce", lambda *a, **k: {
        "short_title": "Judge Boyd Gives Man 8 Months in Jail", "short_cover_text": "8 MONTHS IN JAIL",
        "brain_titles": {}, "click_check": {"weak": []}})


def _args(**changes):
    values = {"case": None, "moment": None, "daily": False, "dry_run": False,
              "short_only": False, "verbose": False, "limit": None, "revisit_reason": None}
    values.update(changes)
    return argparse.Namespace(**values)


def test_short_only_requires_one_named_case_before_opening_pipeline(monkeypatch, capsys):
    monkeypatch.setattr(cli, "Pipeline", lambda: pytest.fail("pipeline opened"))
    assert cli.cmd_run(_args(short_only=True)) == 2
    assert cli.cmd_run(_args(short_only=True, case="x:100", daily=True)) == 2
    assert "requires --case" in capsys.readouterr().out


def test_short_only_cli_dispatches_explicit_workflow(monkeypatch, capsys):
    calls = []

    class FakePipeline:
        cfg = SimpleNamespace(get=lambda key: "manual")

        def run_case(self, key, **kwargs):
            calls.append((key, kwargs))
            return {"review_dir": Path("review-short-only"), "longform": None,
                    "short": {"title": "Judge Boyd asks why"}}

        def cleanup(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(cli, "Pipeline", FakePipeline)
    monkeypatch.setattr(cli, "setup_logging", lambda *args: None)
    assert cli.cmd_run(_args(short_only=True, case="x:100")) == 0
    assert calls == [("x:100", {"dry_run": False, "revisit_reason": None,
                                "workflow": "short_only"})]
    assert "long-form:" not in capsys.readouterr().out


def test_produce_short_only_branches_before_pair_packaging(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"cached source")
    pipe = object.__new__(pipeline.Pipeline)
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    pipe.store = SimpleNamespace(case_key=lambda video, start: f"{video}:{int(start)}",
                                 case_windows=lambda video, start: [],
                                 next_case_start=lambda video, start: None)
    values = {"output.longform": {"pad_before_s": 4, "pad_after_s": 3},
              "output.short": {"editor": "payoff_first"}}
    pipe.cfg = SimpleNamespace(require=lambda key: values[key],
                               get=lambda key, default=None: default)
    monkeypatch.setattr(pipe, "_story_memory", lambda *args: None)
    monkeypatch.setattr(pipeline, "get_transcript", lambda *args, **kwargs: SimpleNamespace(words=[]))
    monkeypatch.setattr(pipeline.readiness, "probe_video", lambda path: {"duration_s": 80})
    monkeypatch.setattr(pipeline.render, "render_longform", lambda *args, **kwargs:
                        pytest.fail("long-form render called"))
    monkeypatch.setattr(pipeline.locked_packaging if hasattr(pipeline, "locked_packaging") else
                        __import__("boydclips.locked_packaging", fromlist=["produce"]),
                        "produce", lambda *args: pytest.fail("A/B/C packaging called"))
    seen = []
    monkeypatch.setattr(pipe, "_produce_short_only", lambda *args: seen.append(args) or
                        {"workflow": "short_only"})
    docket = discover.Docket("x", "hearing", 180, "2026-09-23", "unknown")
    case = {"start_s": 100, "end_s": 160}
    assert pipe.produce(docket, case, source_media=(source, 90), workflow="short_only") == {
        "workflow": "short_only"}
    assert seen[0][3] == "x:100"
    assert seen[0][7].name.endswith("_short_only")
    # A partial folder (no manifest: an attempt that failed) does not block a
    # retry; its files are kept under _failed_attempts/.
    seen[0][7].joinpath("existing.txt").write_text("preserve", encoding="utf-8")
    pipe.produce(docket, case, source_media=(source, 90), workflow="short_only")
    kept = list(seen[0][7].glob("_failed_attempts/*/existing.txt"))
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "preserve"
    # A finished bundle (manifest.json) is never overwritten.
    seen[0][7].joinpath("manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError, match="already contains work"):
        pipe.produce(docket, case, source_media=(source, 90), workflow="short_only")
    assert not seen[0][7].joinpath("FAILED.json").exists(), "a finished folder gets no failure record"


@pytest.mark.parametrize("angle_ok", [True, False])
def test_short_only_bundle_has_one_cover_and_review_receipt(tmp_path, monkeypatch, angle_ok):
    stories = []
    monkeypatch.setattr(locked_packaging, "produce", lambda *a: stories.append(a[5]) or {
        "short_title": "Judge Boyd Gives Man 8 Months in Jail", "short_cover_text": "8 MONTHS IN JAIL",
        "brain_titles": {}, "click_check": {"weak": []},
        "angle_match": {"ok": angle_ok, "detail": "cover_text '8 MONTHS IN JAIL' is off the Short"}})
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    review = tmp_path / "review"
    review.mkdir()
    pipe = object.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: default)
    monkeypatch.setattr(payoff_editor, "packaging_evidence", lambda case, words: {
        "hook_verified": True, "hook_line": "Why didn't you report?",
        "transcript_evidence": [{"quote": "Why didn't you report?"},
                                {"quote": "I sentence you to eight months in jail."}],
        "summary": "Eight months in jail.", "packaging_pairs": [],
        "longform_title": "review copy", "thumbnail_quote": "review copy",
    })
    monkeypatch.setattr(pipeline.render, "detect_content_crop", lambda *args, **kwargs: None)
    short_path = review / "short.mp4"
    cover_path = review / "short_cover.png"
    vertical_path = review / "vertical_source.mp4"

    def fake_short(source, offset, case, key, pkg, review_dir, cfg, crop, bg_crop, transcript, result):
        # reaching _short_banger IS the check: one editor, no sentencing-regex pick (2026-09-28)
        assert cfg["wrapper"] == {"enabled": False}
        assert cfg.get("cta") != {"enabled": False}   # no force-disable; the end card is render_short's own stage
        assert cfg["captions"]["rail"]["mode"] == "karaoke"
        assert cfg["captions"]["rail"]["active_color"] == "&H000000FF"
        assert cfg["punch_ins"]["enabled"] is True
        assert "approved_narrated_intro" not in case
        assert "approved_vertical_thumbnail" not in case
        short_path.write_bytes(b"short")
        result["short"] = {"file_path": str(short_path), "title": pkg.get("short_title"),
                           "duration_s": 36.0,
                           "edit_plan": {"segments": [[110, 146]],
                                         "beats": [{"start_s": 110, "end_s": 113,
                                                     "text": "What did you do?"},
                                                   {"start_s": 140, "end_s": 146,
                                                    "text": "Eight months in jail."}]}}
        result["short_editor"] = {"ok": True, "visual_qc": {"contact_sheet": "sheet.jpg"}}

    monkeypatch.setattr(pipe, "_short_banger", fake_short)

    def fake_cover(*args):
        cover_path.write_bytes(b"cover")
        return {"file_path": str(cover_path)}

    monkeypatch.setattr(pipe, "_short_only_cover", fake_cover)
    def fake_vertical(*args):
        vertical_path.write_bytes(b"vertical")
        return {"file_path": str(vertical_path), "duration_s": 100.0}

    monkeypatch.setattr(pipe, "_vertical_source", fake_vertical)
    monkeypatch.setattr(pipe, "_copy_review_package", lambda *args: None)
    docket = discover.Docket("x", "hearing", 180, "2026-09-23", "unknown")
    case = {"start_s": 100, "end_s": 160, "hook_start_s": 110,
            "approved_narrated_intro": {"voice_path": "unused"},
            "approved_vertical_thumbnail": {"hook_text": "unused"}}
    transcript = SimpleNamespace(words=[SimpleNamespace(t=110, w="Why"),
                                        SimpleNamespace(t=111, w="didn't"),
                                        SimpleNamespace(t=112, w="you"),
                                        SimpleNamespace(t=113, w="report?"),
                                        SimpleNamespace(t=150, w="eight"),
                                        SimpleNamespace(t=151, w="months")])
    result = pipe._produce_short_only(docket, case, case, "x:100", transcript,
                                      source, 90, review, {"editor": "payoff_first"})
    manifest = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    assert result["longform"] is None
    assert result["package"]["short_cover_text"] == "8 MONTHS IN JAIL"      # from the brain copy
    assert result["short"]["title"] == "Judge Boyd Gives Man 8 Months in Jail"   # brain copy, not the first line
    # packaging is written after the edit, from the lines the Short shows
    assert stories[0]["shown"] == "What did you do? Eight months in jail."
    assert manifest["workflow"] == "short_only"
    assert set(manifest["outputs"]) == {"short", "vertical_source", "short_cover"}
    if not angle_ok:        # cover off the Short's story: packaging held, no cover built, Short stands
        assert manifest["packaging_held"]["reason"].startswith("angle_match")
        assert manifest["outputs"]["short_cover"] == {"held": manifest["packaging_held"]["reason"]}
        assert not cover_path.exists() and short_path.exists()
        assert "Cover: HELD - angle_match" in (review / "REVIEW.txt").read_text(encoding="utf-8")
        return
    assert manifest["packaging_held"] is None and cover_path.exists()
    # spec §4 (2026-09-28): the only added sound is the end card's whoosh
    assert manifest["presentation"]["added_sfx"] == "end card whoosh"
    assert manifest["presentation"]["end_card"] == "FULL VIDEO OUT NOW"
    assert manifest["presentation"]["wrapper"] is False and manifest["presentation"]["narration"] is False
    interaction = manifest["interaction_review"]
    assert interaction["status"] == "HOLD"
    assert interaction["release_ready"] is False
    assert interaction["source_ranges_valid"] is True
    assert interaction["candidate_source_ranges"] == [{"start_s": 110.0, "end_s": 146.0}]
    assert interaction["reviewer"] is None
    assert interaction["claim_or_question"] is None
    assert interaction["response_or_decision"] is None
    assert "cites each source start_s/end_s" in interaction["pass_requires"]
    review_text = (review / "REVIEW.txt").read_text(encoding="utf-8")
    assert "Interaction editorial status: HOLD; no reviewer PASS recorded" in review_text
    assert "Technical QC does not establish" in review_text
    assert "source-timestamped claim or question and response or decision" in review_text
    assert "110.000-146.000s" in review_text
    assert not (review / "longform.mp4").exists()
    assert not list(review.glob("[ABC].png"))


def test_short_only_missing_source_timestamps_remains_editorial_hold(tmp_path):
    pipe = object.__new__(pipeline.Pipeline)
    review = tmp_path / "review"
    review.mkdir()
    source = tmp_path / "source.mp4"
    short = review / "short.mp4"
    vertical = review / "vertical_source.mp4"
    cover = review / "short_cover.png"
    for path in (source, short, vertical, cover):
        path.write_bytes(b"local test bytes")
    result = {
        "case_key": "x:100",
        "short": {"file_path": str(short), "title": "Source-backed candidate",
                  "duration_s": 36.0, "edit_plan": {"segments": []},
                  "vertical_thumbnail": {"file_path": str(cover)}},
        "vertical_source": {"file_path": str(vertical)},
        "short_editor": {"ok": True, "visual_qc": {"contact_sheet": "sheet.jpg"}},
    }
    docket = discover.Docket("x", "hearing", 180, "2026-09-23", "unknown")
    pipe._write_short_only_manifest(
        review, docket, {"start_s": 100, "end_s": 160}, source, 90,
        {"short_cover_text": "REAL WORDS"}, result,
    )
    manifest = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    interaction = manifest["interaction_review"]
    assert interaction["status"] == "HOLD"
    assert interaction["release_ready"] is False
    assert interaction["source_ranges_valid"] is False
    assert interaction["candidate_source_ranges"] == []
    assert "Missing or invalid edit-plan source timestamps" in interaction["reason"]
    assert "Source timestamp evidence missing or invalid" in (
        review / "REVIEW.txt").read_text(encoding="utf-8")


def test_short_only_refuses_a_mid_thought_ending(tmp_path, monkeypatch):
    pipe = object.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: default)
    monkeypatch.setattr(payoff_editor, "packaging_evidence", lambda case, words: {
        "hook_verified": True, "hook_line": "What happened next?",
        "transcript_evidence": [{"quote": "What happened next?"}],
    })
    monkeypatch.setattr(pipeline.render, "detect_content_crop", lambda *args, **kwargs: None)

    def fake_short(source, offset, case, key, pkg, review_dir, cfg, crop, bg_crop, transcript, result):
        assert cfg.get("editor", "banger") == "banger"
        result["short"] = {"file_path": str(tmp_path / "short.mp4"),
                           "edit_plan": {"beats": [{"text": "And then,"}]}}
        result["short_editor"] = {"ok": True}

    monkeypatch.setattr(pipe, "_short_banger", fake_short)
    monkeypatch.setattr(pipe, "_short_only_cover", lambda *args:
                        pytest.fail("cover should not be built for a rejected Short"))
    transcript = SimpleNamespace(words=[SimpleNamespace(t=110, w="What"),
                                        SimpleNamespace(t=111, w="happened"),
                                        SimpleNamespace(t=112, w="next?")])
    case = {"start_s": 100, "end_s": 160}
    docket = discover.Docket("x", "hearing", 180, "2026-09-23", "unknown")
    with pytest.raises(pipeline.EditorialHoldError, match="ends mid-thought"):
        pipe._produce_short_only(docket, case, case, "x:100", transcript,
                                 tmp_path / "source.mp4", 90, tmp_path, {})
