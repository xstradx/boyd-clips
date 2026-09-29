"""Cut craft from the rival Shorts (spec/REVERSE_EDIT.md "Cut craft
decisions"): where an interior cut's edges sit in the measured silence, the
join fade the Short renders, and the config that carries both. Each test has
a positive and a negative control."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from boydclips import payoff_editor as editor, render
from boydclips.config import load_config
from boydclips.render import Segment

ROOT = Path(__file__).resolve().parents[1]
C = dict(editor.BANGER_DEFAULTS)


def test_config_carries_the_cut_craft_and_every_key_reaches_the_editor():
    short = load_config().get("output.short")
    banger = short["banger"]
    for k in ("head_pad_s", "join_out_s", "join_in_s", "final_tail_s"):
        assert k in banger, k                                   # tunable without code changes
    # plan_short drops a key it does not know - a typo would silently not apply
    assert set(banger) <= set(editor.BANGER_DEFAULTS), set(banger) - set(editor.BANGER_DEFAULTS)
    # NEGATIVE: the retired knobs are gone, not left half-wired
    assert "keep_gap_s" not in editor.BANGER_DEFAULTS and "tail_pad_s" not in editor.BANGER_DEFAULTS
    assert isinstance(short["join_fade_ms"], (int, float)) and 0 <= short["join_fade_ms"] <= 15
    assert {"out_ms", "in_ms", "join_pause_ms"} <= set(short["cut_craft"])


def test_an_interior_cut_sits_join_out_after_the_sound_and_join_in_before_the_next():
    sil = [(11.0, 11.8), (20.0, 20.7)]                         # real pauses after / before the kept lines
    out = editor._fit_to_audio([Segment(5.0, 11.2), Segment(20.5, 25.0)], sil, dict(C, final_tail_s=0.25))
    assert out[0].end_s == pytest.approx(11.0 + C["join_out_s"])
    assert out[1].start_s == pytest.approx(20.7 - C["join_in_s"])
    heard = (out[0].end_s - 11.0) + (20.7 - out[1].start_s)
    assert heard == pytest.approx(C["join_out_s"] + C["join_in_s"])
    # a dead stretch inside one kept run is cut to the same join, not to the
    # old 300 ms a side (600 ms heard)
    carved = editor._fit_to_audio([Segment(5.0, 30.0)], [(10.0, 14.0)], C)
    assert carved[0].end_s == pytest.approx(10.0 + C["join_out_s"])
    assert carved[1].start_s == pytest.approx(14.0 - C["join_in_s"])
    assert (carved[0].end_s - 10.0) + (14.0 - carved[1].start_s) == pytest.approx(heard)
    assert heard < 2 * 0.3                                       # NEGATIVE: not the old keep_gap join


def test_a_short_gap_in_running_speech_is_shared_never_cut_on_the_omitted_word():
    """A 120 ms dip between the kept line's last word and the omitted next
    word: the cut lands in its first half, not on the omitted word's attack
    (2ke8yWbgfnk:5258 cut 1 landed on the silence's far edge)."""
    sil = [(10.0, 10.12), (14.88, 15.0)]
    out = editor._fit_to_audio([Segment(5.0, 10.05), Segment(14.9, 18.0)], sil, dict(C, join_out_s=0.18, join_in_s=0.18))
    assert out[0].end_s == pytest.approx(10.06)                 # capped at the middle
    assert out[1].start_s == pytest.approx(14.94)
    # NEGATIVE control: a long pause is not capped - the pad applies in full
    long = editor._fit_to_audio([Segment(5.0, 10.05)], [(10.0, 11.0)], dict(C, final_tail_s=0.25))
    assert long[0].end_s == pytest.approx(10.25)


def test_the_short_head_uses_head_pad_and_an_interior_start_uses_join_in():
    sil = [(0.0, 1.0), (4.0, 5.0)]
    out = editor._fit_to_audio([Segment(0.5, 3.0), Segment(4.5, 8.0)], sil, dict(C, head_pad_s=0.05, join_in_s=0.2))
    assert out[0].start_s == pytest.approx(0.95)
    assert out[1].start_s == pytest.approx(4.8)
    assert out[0].start_s != pytest.approx(1.0 - 0.2)           # NEGATIVE: the head is not a join


def _afades(chain: str) -> list[str]:
    return re.findall(r"afade=t=(?:in|out):st=[\d.]+:d=([\d.]+)", chain)


def test_the_measured_audio_join_is_the_rendered_one():
    segs = [Segment(10.0, 12.0), Segment(12.0, 13.0), Segment(20.0, 22.0)]   # a zero-gap split, then a cut
    windows = [("crop=10:10:0:0", "crop=10:10:0:0")] * 3
    for fade in (0.0, 0.005, 0.015):
        measured = render._audio_concat_filter(segs, 0.0, join_fade_s=fade)
        rendered = render.duo_punch_filter(segs, 0.0, windows, 1080, 1920, join_fade_s=fade)
        a_meas = [p for p in measured.split(";") if p.startswith("[0:a]")]
        a_rend = [p for p in rendered.split(";") if p.startswith("[0:a]")]
        assert a_meas == a_rend
    # a zero-gap split is not a cut: no fade inside the continuous audio
    five = render._audio_concat_filter(segs, 0.0, join_fade_s=0.005)
    assert _afades(five) == ["0.005"] * 4                       # head in, cut out, cut in, tail out
    # NEGATIVE: 0 ms renders hard, with no afade at all
    assert "afade" not in render._audio_concat_filter(segs, 0.0, join_fade_s=0.0)


def test_render_short_takes_the_join_fade_from_config(monkeypatch, tmp_path):
    seen = {}

    def fake_concat(segments, offset_s, join_fade_s=0.015):
        seen["fade"] = join_fade_s
        raise RuntimeError("stop")
    monkeypatch.setattr(render, "_concat_filter", fake_concat)
    for ms, want in ((5, 0.005), (None, 0.015)):
        cfg = {"end_card": {"duration_s": 0}} if ms is None else {"join_fade_ms": ms, "end_card": {"duration_s": 0}}
        with pytest.raises(RuntimeError, match="stop"):
            render.render_short(tmp_path / "x.mp4", 0.0, [Segment(0.0, 5.0)], cfg, None, tmp_path / "o.mp4",
                                end_card={"enabled": False})
        assert seen["fade"] == pytest.approx(want)


def test_the_check_scores_targets_on_pause_cuts_and_flags_a_clip():
    sys.path.insert(0, str(ROOT / "tools"))
    import cut_craft_check as ccc
    targets = {"out_ms": 50, "in_ms": 100, "join_pause_ms": 150, "tolerance_ms": 30}

    def cut(src_out, o, i):
        return {"src_out": src_out, "out_after_word_end_ms": o, "in_before_onset_ms": i,
                "join_pause_ms": max(o, 0) + max(i, 0), "fade_out_ms": 5, "fade_in_ms": 5}
    good = {"cuts": [cut(10.0, 45, 95), cut(20.0, 55, 110), cut(30.0, -900, 40)], "head_tail": {}}
    flags = [(10.0, True, True), (20.0, True, True), (30.0, False, True)]   # the third is running speech
    s = ccc.score(good, flags, targets)
    assert s["n_pause_cuts"] == 2 and all(v["ok"] for v in s["checks"].values()), s["checks"]
    # NEGATIVE: a pause cut clipped into the word fails, and so do the old 180/50 ms pads
    bad = {"cuts": [cut(10.0, -12, 95), cut(20.0, 130, 43)], "head_tail": {}}
    s = ccc.score(bad, flags[:2], targets)
    assert not s["checks"]["no_clip"]["ok"]
    assert not s["checks"]["in_ms"]["ok"]
    # ...but an edge the tool calls inside the word while it sits 40 dB under
    # the speech (a decay on gated audio) is not an audible clip
    quiet = {"cuts": [cut(10.0, -40, 95), cut(20.0, 55, 110)], "head_tail": {}}
    levels = [(10.0, True, True, -42.0, -50.0), (20.0, True, True, -45.0, -48.0)]
    assert ccc.score(quiet, levels, targets)["checks"]["no_clip"]["ok"]
    loud = [(10.0, True, True, -12.0, -50.0), (20.0, True, True, -45.0, -48.0)]
    assert not ccc.score(quiet, loud, targets)["checks"]["no_clip"]["ok"]
