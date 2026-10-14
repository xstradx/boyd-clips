"""Existing render review sees story/action evidence without inventing playback."""
import json
from pathlib import Path

from PIL import Image
import pytest

from boydclips import render_watch


def image(path):
    Image.new("RGB", (20, 20), "blue").save(path)
    return path


def plan(moment=None):
    story = {"viewer_question": "What happens when the deputy approaches?", "hook_line": "Watch his hand.",
             "payoff_line": "The hand touches his shoulder."}
    if moment is not None:
        story["visual_moments"] = [moment]
    return {"segments": [[100, 104], [200, 205], [102, 103]], "story": story,
            "beats": [{"start_s": 100, "end_s": 104, "speaker": "boyd", "text": "What happened?"}],
            "word_stream": [{"src_t": 100, "t": 0, "e": 1}],
            "captions": [{"start_s": 0, "side": "below"}]}


@pytest.fixture
def watch_stub(tmp_path, monkeypatch):
    from boydclips import llm
    # Fake transport control; production model vision remains disabled.
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)
    sheet = image(tmp_path / "watch_sheet_01.jpg")
    monkeypatch.setattr(render_watch, "extract_frames", lambda *args: [])
    monkeypatch.setattr(render_watch, "contact_sheets", lambda *args: [sheet])
    class Analyzer:
        calls = 0
        def render_watch(self, text, images):
            self.calls += 1
            self.payload, self.images = json.loads(text), images
            return {"issues": [], "first_second": {"stops_scroll": True, "why": "readable"}, "summary": "Sampled frames checked."}
    return Analyzer(), sheet


def test_same_review_call_gets_selected_story_mapped_ranges_and_separate_source_image(tmp_path, watch_stub):
    analyzer, sheet = watch_stub
    source = image(tmp_path / "actual_source.png")
    moment = {"start_s": 101, "end_s": 103.5, "detail": "Deputy reaches his shoulder; contact does not establish arrest.",
              "evidence": [str(source)]}
    before = plan(moment)
    result = render_watch.watch(analyzer, tmp_path / "short.mp4", before, 10, tmp_path)
    assert analyzer.calls == 1
    assert analyzer.images == [sheet, source]
    assert analyzer.payload["story"]["viewer_question"] == before["story"]["viewer_question"]
    selected = analyzer.payload["story"]["visual_moments"][0]
    assert selected["output_ranges_s"] == [[1, 3.5], [9, 10]]
    assert "does not establish arrest" in selected["detail"]
    assert selected["evidence"][0]["status"] == "attached_source_image"
    assert analyzer.payload["source_evidence_images"] == [{"file": str(source), "image_index": 2,
                                                           "kind": "source_evidence_not_rendered_short"}]
    assert analyzer.payload["sheets"][0]["image_index"] == 1
    assert analyzer.payload["layout"] == {"top": "defendant", "bottom": "boyd"}
    assert analyzer.payload["kept_lines"][0]["caption"] == "below"
    assert before == plan(moment), "review must not change the selected edit"
    saved = json.loads((tmp_path / "render_watch.json").read_text())
    assert saved["story"] == analyzer.payload["story"]
    assert saved["source_evidence_images"] == analyzer.payload["source_evidence_images"]
    assert "no audio review" in result["review_scope"]


def test_legacy_plan_without_events_does_not_fabricate_visual_claims_or_images(tmp_path, watch_stub):
    analyzer, sheet = watch_stub
    legacy = plan()
    render_watch.watch(analyzer, tmp_path / "short.mp4", legacy, 10, tmp_path)
    assert analyzer.calls == 1 and analyzer.images == [sheet]
    assert analyzer.payload["story"] == legacy["story"]
    assert "visual_moments" not in analyzer.payload["story"]
    assert "source_evidence_images" not in analyzer.payload
    del legacy["story"]
    assert render_watch.story_context(legacy) == ({}, [])


def test_evidence_and_context_are_bounded_and_duplicate_images_are_reused(tmp_path):
    sources = [image(tmp_path / f"source_{k}.jpg") for k in range(4)]
    event = {"start_s": 101, "end_s": 102, "detail": "x" * 1000,
             "evidence": [str(p) for p in sources]}
    edit = plan(event)
    edit["story"]["viewer_question"] = "y" * 1000
    edit["story"]["visual_moments"] *= 20
    compact, attached = render_watch.story_context(edit)
    assert attached == sources[:2]
    assert len(compact["visual_moments"]) == 6
    assert len(compact["viewer_question"]) == 500
    assert len(compact["visual_moments"][0]["detail"]) == 700
    assert [e["status"] for e in compact["visual_moments"][0]["evidence"]] == [
        "attached_source_image", "attached_source_image", "not_attached_image_limit", "not_attached_image_limit"]
    assert compact["visual_moments"][1]["evidence"][0]["status"] == "attached_source_image"


def test_missing_invalid_and_video_evidence_is_reported_without_attachment(tmp_path, watch_stub):
    analyzer, sheet = watch_stub
    bad = tmp_path / "bad.jpg"
    bad.write_text("not an image")
    video = tmp_path / "source.mp4"
    video.write_bytes(b"video reference only")
    missing = tmp_path / "missing.png"
    edit = plan({"start_s": 101, "end_s": 103, "detail": "An observed reach; not proof of arrest.",
                 "evidence": [str(missing), str(bad), str(video), "https://example.com/source.jpg"]})
    render_watch.watch(analyzer, tmp_path / "short.mp4", edit, 10, tmp_path)
    statuses = [e["status"] for e in analyzer.payload["story"]["visual_moments"][0]["evidence"]]
    assert statuses == ["missing_or_nonlocal", "invalid_or_oversized_image", "reference_not_attached", "missing_or_nonlocal"]
    assert analyzer.images == [sheet] and analyzer.calls == 1
    assert "source_evidence_images" not in analyzer.payload


@pytest.mark.parametrize("moment", [
    {"start_s": 400, "end_s": 401, "detail": "Outside the selected cut", "evidence": []},
    {"start_s": float("nan"), "end_s": 102, "detail": "Bad time"},
    {"start_s": 103, "end_s": 102, "detail": "Reversed"},
    {"start_s": 101, "end_s": 102},
])
def test_unselected_or_invalid_events_are_not_promised(moment):
    compact, images = render_watch.story_context(plan(moment))
    assert "visual_moments" not in compact and images == []


def test_prompt_distinguishes_wider_framing_sample_limits_and_keeps_caption_checks():
    prompt = render_watch.PROMPT
    assert "off-centre alone is not a critical defect" in prompt
    assert "absent between sampled frames\nis not proof" in prompt
    assert "not a requirement to show every overlapping event" in prompt
    assert "decide whether an action is actually promised" in prompt
    assert "source evidence images" in prompt.lower()
    assert "caption_fixes" in prompt and "person NOT saying it" in prompt
    assert "fixed 50/50 vertical stack" in prompt
    assert "no issues" in prompt
