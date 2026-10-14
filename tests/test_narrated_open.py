import copy
import math

from PIL import Image
import pytest

from boydclips import narrated_open as n


@pytest.fixture
def manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "duration", lambda _: .1)
    Image.new("RGBA", (20, 10), (255, 255, 255, 80)).save(tmp_path / "brand.png")
    (tmp_path / "voice.mp3").write_bytes(b"test-only placeholder; render never invokes this")
    n.save(tmp_path / "words.json", [{"w": "This", "t": 0., "e": .1},
                                     {"w": "changed.", "t": .1, "e": .3}])
    frames = tmp_path / "frames"
    frames.mkdir()
    for i in range(60):
        Image.new("RGB", (80, 45), (30, 35, 40)).save(frames / f"f_{i:05}.png")
    n.save(tmp_path / "track.json", [[40, 20, 15]] * 60)
    plan = {"style": n.STYLE, "script": "This changed.", "voice": "voice.mp3", "words": "words.json",
            "cards": [{"words": [0, 1], "punch": False}], "emphasis": [1], "impact_word": None,
            "watermark": "brand.png", "backgrounds": {slot: {"frames": "frames", "track": "track.json"}
                                                      for slot in ("defendant", "boyd")}}
    path = tmp_path / "OPENING.json"
    n.save(path, plan)
    return path, plan


def test_new_case_inherits_style_without_age_hat_or_impact(manifest):
    path, _ = manifest
    m, rec = n.context(path, "vertical")
    assert m.STYLE == "glide"
    assert math.isinf(m.T_AGE) and math.isinf(m.T_GRAPHIC) and math.isinf(m.T_IMPACT)
    assert m.graphic is None
    assert len(rec["sounds"]) == 1
    assert rec["speed"] == 1.25
    assert m.frame(0).size == (1080, 1920)
    assert not any(k[0] == "64" for k in m._cache)


@pytest.mark.parametrize("change,match", [
    ({"cards": [{"words": [1, 0], "punch": False}]}, "every word"),
    ({"cards": [{"words": [0], "punch": False}]}, "every word"),
    ({"script": "Another case entirely."}, "does not match"),
    ({"age": {"word": 0, "value": "64"}}, "verified source"),
    ({"graphic": {"word": 1, "file": "hat.png"}}, "source attribution"),
    ({"emphasis": [99]}, "outside narration"),
    ({"impact_word": -1}, "cue outside"),
])
def test_bad_case_assets_fail_before_encoding(manifest, change, match):
    path, plan = manifest
    plan = copy.deepcopy(plan)
    plan.update(change)
    n.save(path, plan)
    with pytest.raises(ValueError, match=match):
        n.context(path, "vertical")


def test_missing_voice_is_failure(manifest):
    path, _ = manifest
    (path.parent / "voice.mp3").unlink()
    with pytest.raises(FileNotFoundError):
        n.context(path, "vertical")


def test_dialogue_mode_performs_no_preparation(tmp_path):
    assert n.prepare({"mode": "dialogue"}, tmp_path / "unused", "missing", 0, 0,
                     {}, {}, "missing") is None
    assert not (tmp_path / "unused").exists()


def test_new_voice_needs_explicit_approval_before_network_or_render(tmp_path):
    choice = {"mode": "narrated", "script": "This changed.", "reason": "necessary context",
              "source_evidence": [{"text": "source proof"}],
              "cards": [{"words": [0, 1], "punch": False}], "age_value": ""}
    with pytest.raises(n.VoiceApprovalRequired):
        n.prepare(choice, tmp_path, "missing-source", 0, 0, {}, {}, "missing-brand")
    request = n.load(tmp_path / "VOICE_REQUEST.json")
    assert request["characters"] == 13
    assert request["approval_required"] is True


def test_optional_age_needs_reason_and_source_in_shared_brief():
    assert "Age is OPTIONAL" in n.OPENING_BRIEF
    assert "materially helps this story" in n.OPENING_BRIEF
    assert "Prefer dialogue" in n.OPENING_BRIEF


def test_quiet_opening_has_no_automatic_sound_effect(manifest):
    path, plan = manifest
    plan["sound_mode"] = "quiet"
    n.save(path, plan)
    _, rec = n.context(path, "vertical")
    assert rec["sounds"] == []


def test_joined_review_preserves_source_times_and_retimes_output(manifest):
    path, _ = manifest
    plan = {"segments": [[100., 110.]], "word_stream": [{"src_t": 101., "t": 1., "e": 2., "w": "reply"}],
            "beats": [{"start_s": 100., "end_s": 110., "text": "reply", "speaker": "boyd"}],
            "captions": [{"start_s": 1., "end_s": 2., "side": "center"}]}
    watched = n.joined_watch_plan(plan, path, 1.1, 5.)
    assert plan["word_stream"][0]["t"] == 1.
    assert watched["word_stream"][-1]["src_t"] == 101.
    assert watched["word_stream"][-1]["t"] == pytest.approx(5. + 1./1.1)
    assert watched["beats"][0]["speaker"] == "narrator"
    assert watched["word_stream"][0]["t"] == .04


def test_house_adds_opening_step_only_for_narrated_case(tmp_path):
    from boydclips import house
    plan = tmp_path / "EDIT_PLAN.json"
    for mode in ("dialogue", "narrated"):
        n.save(plan, {"opening": {"mode": mode}})
        steps = house.render_cmds(tmp_path, approve_voice=False)
        assert ("opening" in [name for name, _ in steps]) == (mode == "narrated")
        assert not any("--approve-voice" in args for _, args in steps)
