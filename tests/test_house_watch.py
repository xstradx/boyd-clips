"""Watch-back input must describe dissolves without inventing source seconds."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("house_watch", Path(__file__).resolve().parents[1] / "tools/house_watch.py")
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)


def valid_provenance(folder, video):
    import hashlib
    import json
    (folder / "EDIT_PLAN.json").write_text('{"edit":[1,10]}', encoding="utf-8")
    (folder / "words_large.json").write_text('[{"w":"hello"}]', encoding="utf-8")
    stamp = hashlib.sha256((folder / "EDIT_PLAN.json").read_bytes()
                           + (folder / "words_large.json").read_bytes()).hexdigest()
    video.with_name(video.name + ".timeline.json").write_text(
        json.dumps({"final": str(video), "total_s": 10, "plan_sha256": stamp,
                    "parts": {"body": [0, 10]}, "body_src": [[0, 1]], "shots": []}), encoding="utf-8")


def test_overlapping_sting_and_body_do_not_crash_watch_input():
    tl = watch.Timeline({
        "total_s": 65, "parts": {"cold_open": [0, 16.383], "sting": [16.067, 19.309],
        "intro": [19, 19], "body": [19, 60], "outro": [60, 65]},
        "body_src": [[0, 11000], [20, 11020], [40, 11040]], "shots": [[19, 60, "both"]],
    })
    plan = {"cold_open": [11000, 11010], "story": [], "intro": {}}
    assert tl.src_of(19.1) is None  # The dissolve is still in the sting.
    text = watch.watch_input(plan, tl, [], [], [Path("sheet_01.jpg")], [1, 25, 55])
    assert "src transition" in text
    assert "11040" in text
    assert tl.src_of(40) == 11020  # Ordinary body mapping still applies.


@pytest.mark.parametrize("mode", ["narrated", "dialogue", None])
def test_review_describes_only_the_opening_that_was_rendered(mode):
    tl = watch.Timeline({"total_s": 65, "parts": {"cold_open": [0, 10], "sting": [10, 13],
        "intro": [13, 19], "body": [19, 60], "outro": [60, 65]},
        "body_src": [[0, 100], [40, 140]], "shots": []})
    plan = {"cold_open": [100, 110], "intro": {"vo_script": "CASEFILE SCRIPT", "scenes": []}}
    if mode:
        plan["opening"] = {"mode": mode, "script": "NARRATED SETUP", "source_evidence": []}
    text = watch.watch_input(plan, tl, [], [], [Path("sheet.jpg")], [1])
    assert ("CASEFILE SCRIPT" in text) is (mode is None)
    assert ("NARRATED SETUP" in text) is (mode == "narrated")
    assert ("COLD OPEN: source" in text) is (mode != "narrated")


def test_disabled_vision_does_not_sample_or_reuse_saved_ship(tmp_path, monkeypatch):
    import json
    from boydclips import llm

    video = tmp_path / "house_longform.mp4"
    video.write_bytes(b"existing render")
    valid_provenance(tmp_path, video)
    out = tmp_path / "_watch"
    out.mkdir()
    old = '{"verdict":"ship","judge":"codex_cli"}'
    (out / "WATCH.json").write_text(old, encoding="utf-8")
    (out / "WATCH.txt").write_text("WATCH-BACK SHIP", encoding="utf-8")
    (out / "brain_watch.json").write_text('{"answer":{"verdict":"ship"}}', encoding="utf-8")
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(watch, "media_duration", lambda p: 10)

    def unexpected(*args, **kwargs):
        pytest.fail("disabled vision sampled frames or called a judge")

    monkeypatch.setattr(watch, "ensure_timeline", unexpected)
    monkeypatch.setattr(watch, "build_sheets", unexpected)
    monkeypatch.setattr(watch, "judge_call", unexpected)
    assert watch.main([str(tmp_path), "--reuse"]) == watch.RC_NOT_WATCHED
    current = json.loads((out / "WATCH.json").read_text(encoding="utf-8"))
    assert current["verdict"] == "not_reviewed"
    assert current["ok"] is None
    assert current["editorial_review_required"] is True
    assert current["skipped"] == "model_vision_disabled"
    historical = list(out.glob("WATCH.model-vision-history.*.json"))
    assert len(historical) == 1
    assert historical[0].read_text(encoding="utf-8") == old
    assert json.loads((out / "brain_watch.json").read_text())["answer"]["verdict"] == "ship"
    assert video.read_bytes() == b"existing render"


def test_disabled_direct_judge_call_does_not_construct_backends(monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)

    def unexpected(*args, **kwargs):
        pytest.fail("disabled judge constructed a model backend")

    monkeypatch.setattr(llm, "CodexCliBackend", unexpected)
    monkeypatch.setattr(llm, "build_backend", unexpected)
    assert watch.judge_call("look", [Path("unused.jpg")]) == (None, "model_vision_disabled")


def test_disabled_review_still_fails_for_missing_video(tmp_path, monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    with pytest.raises(SystemExit, match="no rendered video"):
        watch.main([str(tmp_path)])
    assert not (tmp_path / "_watch" / "WATCH.json").exists()


@pytest.mark.parametrize("defect", ["missing_words", "missing_timeline", "changed_plan", "wrong_duration"])
def test_disabled_review_keeps_provenance_failures_hard(tmp_path, monkeypatch, defect):
    from boydclips import llm
    video = tmp_path / "house_longform.mp4"
    video.write_bytes(b"existing render")
    valid_provenance(tmp_path, video)
    if defect == "missing_words":
        (tmp_path / "words_large.json").unlink()
    elif defect == "missing_timeline":
        video.with_name(video.name + ".timeline.json").unlink()
    elif defect == "changed_plan":
        (tmp_path / "EDIT_PLAN.json").write_text('{"edit":[1,11]}')
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(watch, "media_duration", lambda p: 20 if defect == "wrong_duration" else 10)
    monkeypatch.setattr(watch, "build_sheets", lambda *a: pytest.fail("sampled stale render"))
    monkeypatch.setattr(watch, "judge_call", lambda *a: pytest.fail("called model for stale render"))
    assert watch.main([str(tmp_path)]) == watch.RC_FAIL
    assert not (tmp_path / "_watch" / "WATCH.json").exists()


def test_disabled_review_binds_current_bytes(tmp_path, monkeypatch):
    import hashlib
    import json
    from boydclips import llm
    video = tmp_path / "house_longform.mp4"
    video.write_bytes(b"this candidate")
    valid_provenance(tmp_path, video)
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(watch, "media_duration", lambda p: 10)
    assert watch.main([str(tmp_path)]) == watch.RC_NOT_WATCHED
    receipt = json.loads((tmp_path / "_watch" / "WATCH.json").read_text())
    assert receipt["video_sha256"] == hashlib.sha256(video.read_bytes()).hexdigest()
    assert receipt["ok"] is None and receipt["editorial_review_required"]


def test_owner_hold_stops_standalone_watch_before_resolve(tmp_path, monkeypatch):
    held = tmp_path / "2025-07-29_-2mn6E0yv4I_8142_house"
    monkeypatch.setattr(watch, "resolve", lambda *a: pytest.fail("held case media were accessed"))
    assert watch.main([str(held)]) == watch.RC_FAIL
    assert not held.exists()
