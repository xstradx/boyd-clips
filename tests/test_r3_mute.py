"""SAFETY_RULES R3: contact details are muted, not rejected.

The scorer returns safety.mute_spans (stream seconds); the long-form and the
Short silence them wherever their segments play them, and the Short drops
their captions. Each property with a positive and a negative control. The
long-form's real-audio check lives in test_longform_spec.py (it needs that
file's synthetic recording).
"""
import re

import pytest

from boydclips import analyze, llm, pipeline, render
from boydclips.config import load_config, prompt_text
from boydclips.render import Segment

CFG = load_config()


# ------------------------------------------------------------ span mapping


def test_a_span_inside_a_window_maps_to_its_output_time():
    segs = [Segment(100.0, 110.0), Segment(200.0, 230.0)]
    # 205-207 s of the stream is 10 s (first piece) + 5 s into the second
    assert render.map_spans_to_timeline([(205.0, 207.0)], segs) == [(15.0, 17.0)]


def test_a_span_outside_every_window_maps_to_nothing():
    segs = [Segment(100.0, 110.0), Segment(200.0, 230.0)]
    assert render.map_spans_to_timeline([(150.0, 160.0), (300.0, 305.0)], segs) == []
    assert render.mute_filter([]) == ""


def test_a_span_across_a_cut_is_muted_on_both_sides():
    segs = [Segment(100.0, 110.0), Segment(200.0, 230.0)]
    assert render.map_spans_to_timeline([(108.0, 202.0)], segs) == [(8.0, 10.0), (10.0, 12.0)]


# ------------------------------------------------------------ the Short


def _short_graph(tmp_path, monkeypatch, mutes):
    captured = []
    monkeypatch.setattr(render, "_run", lambda cmd, cwd=None, timeout=3600: captured.append(cmd))
    monkeypatch.setattr(render, "probe_duration", lambda p: 1.0)
    cfg = dict(CFG.require("output.short"), vertical_mode="duo_fill", watermark=False)
    segs = [Segment(1.0, 30.0), Segment(31.0, 54.0)]
    win = render.plan_fill_window("crop=640:360:0:0", 1080 / 960)
    render.render_short(tmp_path / "src.mp4", 0.0, segs, cfg, None, tmp_path / "short.mp4",
                        tile_crops=(win, win), duo_punch=[(win, win), (win, win)], mute_spans=mutes)
    cmd = captured[-1]
    return cmd[cmd.index("-filter_complex") + 1]


def test_short_mutes_a_span_it_plays_at_the_output_time(tmp_path, monkeypatch):
    graph = _short_graph(tmp_path, monkeypatch, [(40.0, 42.5)])        # 29 s + 9 s into piece two
    assert "[ac]volume=0:enable='between(t,38.000,40.500)'[acm]" in graph
    # the muted dialogue is what the end-card mix takes, not the raw [ac]
    assert "[acm]aresample" in graph and "[ac]aresample" not in graph


def test_short_ignores_a_span_it_does_not_play(tmp_path, monkeypatch):
    graph = _short_graph(tmp_path, monkeypatch, [(30.2, 30.8), (60.0, 62.0)])
    assert "volume=0" not in graph and "[acm]" not in graph


def test_short_captions_skip_muted_words():
    stream = [{"src_t": t, "w": w} for t, w in [(10.0, "at"), (10.5, "2839"), (11.0, "Woodbury"),
                                                (12.0, "Street"), (13.0, "okay")]]
    kept = pipeline.unmuted_words(stream, [(10.3, 12.3)])
    assert [x["w"] for x in kept] == ["at", "okay"]
    assert pipeline.unmuted_words(stream, []) == stream               # control: nothing muted


def test_mute_spans_are_read_from_the_safety_record():
    case = {"safety": {"mute_spans": [[5460.0, 5444.0], [5444.2, 5460.1], [1.0]]}}
    assert pipeline.mute_spans(case) == [(5444.2, 5460.1)]            # reversed / short pairs dropped
    assert pipeline.mute_spans({"safety": {"safety_pass": True}}) == []   # an old cached score


# ------------------------------------------------------------ the scorer


def test_score_schema_requires_mute_spans():
    safety = analyze.SCORE_SCHEMA["properties"]["cases"]["items"]["properties"]["safety"]
    assert "mute_spans" in safety["required"]
    ok = {"safety_pass": True, "safety_rule_violations": [], "safety_reasoning": "r", "mute_spans": []}
    assert llm.validate(ok, safety) == []
    missing = {k: v for k, v in ok.items() if k != "mute_spans"}
    assert any("mute_spans" in e for e in llm.validate(missing, safety))


def test_r3_alone_never_rejects_a_case():
    # the scorer cannot cite R3: the schema's enum no longer carries it
    safety = analyze.SCORE_SCHEMA["properties"]["cases"]["items"]["properties"]["safety"]
    assert "R3" not in safety["properties"]["safety_rule_violations"]["items"]["enum"]
    assert "R3" in analyze.SAFETY_RULE_IDS
    # the prompt lists R3 as a mute, not among the rejecting rules
    prompt = prompt_text("score_cases")[1]
    assert "R3" not in re.findall(r"\*\*(R\d+) —", prompt) and "mute_spans" in prompt
    # a case whose only finding is a spoken address passes the gate with its span
    gates = CFG.require("analysis.gates")
    case = {"audio_quality": 5, "safety": {"safety_pass": True, "safety_rule_violations": [],
                                           "safety_reasoning": "church address read out, muted",
                                           "mute_spans": [[5444.2, 5460.1]]}}
    assert analyze._check_gates(case, gates) == (True, "")
    # control: R2 still rejects
    case["safety"].update(safety_pass=False, safety_rule_violations=["R2"])
    ok, reason = analyze._check_gates(case, gates)
    assert not ok and "R2" in reason
