import copy
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from boydclips import payoff_editor, short_wrapper
from boydclips.config import load_config
from boydclips.transcribe import Word


def locked_plan():
    fixture = json.loads((Path(__file__).parent / "fixtures/payoff_moore_locked.json").read_text())
    return payoff_editor.plan_payoff_first(fixture["case"], fixture["case_key"],  # historical wrapper route
                                   [Word(**w) for w in fixture["words"]]).as_dict()


def test_wrapper_runs_once_and_resumes_from_current_point():
    plan = locked_plan()
    before = copy.deepcopy(plan)
    cfg = copy.deepcopy(load_config().require("output.short.wrapper"))
    # Fixed timing specimen; replacing the live voice must not change this case.
    cfg["narration"].update(defendant_s=.34, boyd_s=4.335)
    timing = short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=6.28)
    assert timing["start_trim_s"] == .4
    assert timing["hook_s"] == 2.6
    assert timing["hit_end_s"] == timing["vo_start_s"] == 2.6
    assert timing["hit_s"] == pytest.approx(.826)
    assert timing["last_word"] == "do."
    assert timing["ding_s"] == pytest.approx(2.94)
    assert timing["click_s"] == pytest.approx(6.935)
    assert timing["voice_end_s"] == pytest.approx(8.88)
    assert timing["resume_body_s"] == pytest.approx(9.401)
    assert timing["circle_end_s"] == timing["arrow_end_s"] == timing["resume_s"]
    assert timing["circle_end_s"] > timing["voice_end_s"]
    assert timing["body_duration_s"] == 53.174
    assert timing["duration_s"] == pytest.approx(52.774)
    assert timing["duration_s"] - timing["whoosh_s"] == 5
    assert plan == before


def test_captions_are_hidden_only_during_vo_and_keep_red_karaoke(tmp_path):
    source = tmp_path / "source.ass"
    output = tmp_path / "output.ass"
    source.write_text("[Events]\n" + "\n".join(
        f"Dialogue: 0,0:00:0{a}.00,0:00:0{b}.00,Rail,,0,0,0,,{{\\c&H000000FF}}WORD"
        for a, b in [(0, 2), (2, 4), (4, 6), (6, 9)]))
    short_wrapper.prepare_captions(source, output, {"start_trim_s": .4, "vo_start_s": 2.6,
                                                  "resume_s": 6.0, "duration_s": 8.6})
    lines = output.read_text().splitlines()[1:]
    assert len(lines) == 3
    assert ",0:00:00.00,0:00:01.60," in lines[0]
    assert ",0:00:01.60,0:00:02.60," in lines[1]
    assert ",0:00:06.00,0:00:08.60," in lines[2]
    assert all("\\c&H000000FF" in line for line in lines)


def test_lead_in_preserves_the_entire_explanation_and_shifts_captions(tmp_path):
    plan = locked_plan()
    cfg = copy.deepcopy(load_config().require("output.short.wrapper"))
    timing = short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=5.435329,
                                          lead_duration=164 / 30)
    assert timing["resume_s"] == pytest.approx(2.6 + 164 / 30)
    assert timing["resume_body_s"] == pytest.approx(3.0)
    assert timing["circle_end_s"] == timing["arrow_end_s"] == timing["resume_s"]
    assert 58 < timing["duration_s"] < 59
    source, output = tmp_path / "source.ass", tmp_path / "out.ass"
    source.write_text("[Events]\nDialogue: 0,0:00:03.00,0:00:03.24,Rail,,0,0,0,,I GOT THE WARRANT\n")
    short_wrapper.prepare_captions(source, output, timing)
    assert "0:00:08.07,0:00:08.31" in output.read_text()
    assert "I GOT THE WARRANT" in output.read_text()
    with pytest.raises(ValueError, match="contain the VO"):
        short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=5.6, lead_duration=164 / 30)
    cfg["lead_in"]["source_end_s"] += 1
    with pytest.raises(ValueError, match="source order"):
        short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=5.435329, lead_duration=164 / 30)


def test_narration_and_mention_times_must_match_case_and_fit():
    plan = locked_plan()
    cfg = copy.deepcopy(load_config().require("output.short.wrapper"))
    cfg["narration"]["case_key"] = "different-case"
    with pytest.raises(ValueError, match="exact case"):
        short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=6.28)
    cfg["narration"]["case_key"] = plan["case_key"]
    with pytest.raises(ValueError, match="shorter VO"):
        short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=50)
    cfg["narration"]["boyd_s"] = 7
    with pytest.raises(ValueError, match="inside the VO"):
        short_wrapper.wrapper_timing(plan, 53.174, cfg, voice_duration=6.28)


@pytest.mark.parametrize("duration", [6, 34, 60])
def test_wrapper_never_rescues_or_trims_wrong_body_length(duration):
    plan = locked_plan()
    plan["duration_s"] = duration
    with pytest.raises(ValueError, match="locked 45-59"):
        short_wrapper.wrapper_timing(plan, duration, {})


def test_wrapper_off_does_no_io_and_leaves_other_presentation_settings(monkeypatch, tmp_path):
    cfg = copy.deepcopy(load_config().require("output.short"))
    cfg["wrapper"]["enabled"] = False
    original = copy.deepcopy(cfg)
    boom = Mock(side_effect=AssertionError("off switch must not invoke media tools"))
    monkeypatch.setattr(short_wrapper.subprocess, "run", boom)
    monkeypatch.setattr(short_wrapper.render, "probe_duration", boom)
    body = tmp_path / "body.mp4"
    assert short_wrapper.render_wrapper(body, tmp_path / "output.mp4", {}, {}, cfg) == {
        "enabled": False, "file_path": str(body)}
    assert cfg == original
    assert cfg["captions"]["rail"]["mode"] == "karaoke" and cfg["punch_ins"]["enabled"]
    boom.assert_not_called()


def test_wrapper_refuses_missing_sfx_and_body_overwrite(tmp_path):
    cfg = copy.deepcopy(load_config().require("output.short"))
    cfg["wrapper"]["enabled"] = True
    body = tmp_path / "body.mp4"
    with pytest.raises(ValueError, match="must not overwrite"):
        short_wrapper.render_wrapper(body, body, {}, {}, cfg)
    cfg["wrapper"]["sfx"]["click"]["path"] = str(tmp_path / "missing.wav")
    with pytest.raises(FileNotFoundError):
        short_wrapper.render_wrapper(body, tmp_path / "out.mp4", {}, {}, cfg)
