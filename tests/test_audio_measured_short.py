"""The Short's timing measured on the AUDIO, not trusted from word timestamps
(2026-09-28 crowbar audit: cut edges played word fragments, 1.3-1.4 s pauses
survived the dead-air trim, cards ran up to 1.06 s ahead of the voice, cards
spanned pauses, the end card covered the punchline, and a failed master could
ship). Each test has a positive control and a negative control."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from boydclips import cta, payoff_editor as editor, pipeline, render
from boydclips.config import load_config
from boydclips.render import Segment

from test_banger_short import banger_case, live_caption_style, script_words  # noqa: F401

CFG = load_config()
C = dict(editor.BANGER_DEFAULTS)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


def word_silences(words, shift=0.0):
    """The silences a recording of `words` would measure, the speech `shift`
    seconds later than the transcript says (faster-whisper ran early)."""
    return [[a.e + shift, b.t + shift] for a, b in zip(words, words[1:]) if b.t - a.e >= 0.06]


# ------------------------------------------------------------ 1. cut edges in silence

def test_an_edge_in_sound_moves_forward_into_the_silence_it_belongs_to():
    sil = [(9.0, 9.95), (10.30, 10.40), (10.45, 10.90), (11.60, 11.95), (12.20, 13.0), (14.2, 15.0)]
    out = editor._fit_to_audio([Segment(10.0, 11.5), Segment(12.9, 14.0)], sil, dict(C, final_tail_s=0.5))
    # start 10.0 is in the omitted word's ring-out: past it, over the 50 ms
    # release at 10.40, to just before the kept word's sound at 10.90
    assert out[0].start_s == pytest.approx(10.85)
    # end in sound -> the next silence + join_out_s, capped at its middle (11.775)
    assert out[0].end_s == pytest.approx(min(11.60 + C["join_out_s"], 11.775))
    assert out[1].start_s == pytest.approx(13.0 - C["join_in_s"])  # start in silence: join_in_s before the sound
    assert out[1].end_s == pytest.approx(14.70)                   # the last word rings out (final_tail_s)
    # control: continuous speech (no silence within snap_s) keeps the transcript edge
    cont = editor._fit_to_audio([Segment(20.0, 21.0), Segment(30.0, 31.0)], [(25.0, 26.0)], C)
    assert cont[0].start_s == 20.0 and cont[0].end_s == 21.0


def test_the_plan_cuts_only_in_measured_silence_and_verify_refuses_a_cut_in_sound():
    case, words, speakers = banger_case()
    sil = word_silences(words, shift=0.3)
    plan = editor.plan_short(case, "fx:100", words, {"verified_audio_silences": sil}, speakers=speakers)
    assert plan.ok, plan.refusal
    S = editor._silences({"verified_audio_silences": sil})
    segs = plan.segments
    edges = [s.start_s for k, s in enumerate(segs) if not (k and abs(segs[k - 1].end_s - s.start_s) <= 1e-3)]
    edges += [s.end_s for k, s in enumerate(segs) if not (k + 1 < len(segs) and abs(segs[k + 1].start_s - s.end_s) <= 1e-3)]
    assert edges and all(editor._silence_at(S, e) for e in edges)
    # NEGATIVE: the transcript-only cut of the same case puts an edge in sound
    blind = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert any(editor._silence_at(S, s.end_s) is None for s in blind.segments)
    # ...and verify refuses a boundary moved back into sound
    bad = editor.ShortPlan(**{**plan.__dict__, "segments": [Segment(s.start_s, s.end_s) for s in segs]})
    last = max((w for w in words if w.t + 0.3 < segs[-1].end_s), key=lambda w: w.t)
    bad.segments[-1].end_s = last.t + 0.3 + 0.1                   # 0.1 s into the last word's sound
    with pytest.raises(editor.ShortPlanError, match="in sound"):
        editor.verify_banger(bad, words, case, {"verified_audio_silences": sil})


# ------------------------------------------------------------ 2. dead air from the audio

def test_natural_pauses_stay_and_only_a_dead_stretch_is_cut():
    """Winners keep their pauses (research/rival_shorts): a 1.9 s pause plays
    whole; only a stretch over dead_air_s (2.5 s) is cut, and that cut is a
    join like any other (join_out_s after the sound stops, join_in_s before it
    starts)."""
    assert C["dead_air_s"] == 2.5
    out = editor._fit_to_audio([Segment(0.0, 10.0)], [(3.0, 6.0), (7.0, 8.9)], C)
    assert [(s.start_s, s.end_s) for s in out] == [(0.0, pytest.approx(3.0 + C["join_out_s"])),
                                                   (pytest.approx(6.0 - C["join_in_s"]), 10.0)]
    pauses = editor._output_pauses(out, [(3.0, 6.0), (7.0, 8.9)])
    assert max(b - a for a, b in pauses) == pytest.approx(1.9)    # the natural 1.9 s pause is not trimmed
    # the whole cut: a 3 s gap between lines is measured silence over dead_air_s
    lines = [("boyd", "So why did you stop reporting to your probation officer for five months?")] * 2
    words, _sp, _st = script_words(lines, gap=3.0)
    sil = word_silences(words)
    S = editor._silences({"verified_audio_silences": sil})
    seg = [Segment(words[0].t - 0.05, words[-1].e + 0.18)]
    assert max(b - a for a, b in editor._output_pauses(seg, S)) > 2.5          # NEGATIVE: left in
    fitted = editor._fit_to_audio(seg, S, C)
    assert max(b - a for a, b in editor._output_pauses(fitted, S)) <= 2.5 + 1e-6


def test_verify_counts_dead_air_on_the_audio_not_on_word_gaps():
    case, words, speakers = banger_case()
    sil = word_silences(words)
    plan = editor.plan_short(case, "fx:100", words, {"verified_audio_silences": sil}, speakers=speakers)
    assert plan.ok, plan.refusal
    editor.verify_banger(plan, words, case, {"verified_audio_silences": sil})     # passes as planned
    # a 3 s silence the transcript cannot see (one word "held" across it)
    mid = plan.segments[0].start_s + 3.0
    loud = sil + [[mid, mid + 3.0]]
    with pytest.raises(editor.ShortPlanError, match="dead air"):
        editor.verify_banger(plan, words, case, {"verified_audio_silences": loud})


# ------------------------------------------------------------ 3. words placed on the sound

def test_line_starts_are_placed_where_the_voice_starts():
    case, words, speakers = banger_case()
    sil = word_silences(words, shift=0.3)
    heard = editor.plan_short(case, "fx:100", words, {"verified_audio_silences": sil}, speakers=speakers)
    blind = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert heard.ok and blind.ok
    onsets = {round(b, 3) for _a, b in sil}
    firsts = [w for w, prev in zip(heard.word_stream[1:], heard.word_stream) if w["i"] - prev["i"] > 1 or
              words[w["i"]].t - words[prev["i"]].t > 0.5]
    assert firsts and all(round(w["src_t"], 3) in onsets for w in firsts)       # on the measured onset
    # control: without audio the stream keeps the transcript times (0.3 s early here)
    assert all(abs(w["src_t"] - words[w["i"]].t) < 1e-6 for w in blind.word_stream)


def test_measured_pauses_of_0_35_s_are_hard_caption_breaks():
    plan = editor.ShortPlan("fx:1", "fx:1", "fx", segments=[Segment(0.0, 6.0)])
    stream = [{"i": k, "t": 0.4 * k, "w": w, "speaker": "boyd"} for k, w in enumerate("a b c d e f g h".split())]
    # a 0.4 s pause ending at 2.0 s (word 5 at 2.0): a break before word 5
    assert editor.caption_hard_breaks(plan, stream, {"verified_audio_silences": [[1.6, 2.0]]}) == {5}
    # control: a 0.2 s pause is breath, not a break; and no audio, no pause breaks
    assert editor.caption_hard_breaks(plan, stream, {"verified_audio_silences": [[1.8, 2.0]]}) == set()
    assert editor.caption_hard_breaks(plan, stream) == set()


# ------------------------------------------------------------ 4. the reveal gate reads the sound

def test_voiced_gate_fails_a_card_drawn_before_the_voice(tmp_path):
    import check_reveal
    kw = [{"s": 0.5 + 0.3 * i, "e": 0.75 + 0.3 * i, "w": w} for i, w in enumerate("why did you stop".split())]
    card = {"tokens": [w["w"].upper() for w in kw], "words": [[w["s"], w["w"]] for w in kw],
            "start_s": kw[0]["s"], "clear_s": kw[-1]["e"] + 0.4, "x_left": 100, "side": "below"}
    style = {"mode": "karaoke", "active_color": "&H000000FF", "primary_color": "&H00FFFFFF",
             "font": "Anton", "font_size": 82}
    ass = tmp_path / "k.ass"
    render.build_rail_ass([card], style, 3.0, ass)
    sr = 16000

    def voice(start):
        x = np.zeros(3 * sr)
        x[int(start * sr):int((start + 1.3) * sr)] = 0.2
        return check_reveal.envelope_db(x, sr)
    ok, rec = check_reveal.voiced_gate(str(ass), voice(0.5))
    assert ok and rec["cards"] == 1 and rec["highlights"] >= 4
    ok, rec = check_reveal.voiced_gate(str(ass), voice(0.8))                  # voice 0.3 s after the card
    assert not ok and rec["early"] >= 1 and rec["early_marks"][0]["t"] == pytest.approx(0.5)


# ------------------------------------------------------------ 5. loudness gate

def _tone(path: Path, volume_db: float) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=6:sample_rate=48000",
                    "-af", f"volume={volume_db}dB", "-c:a", "aac", "-b:a", "192k", str(path)], check=True)
    return path


def test_render_qc_refuses_a_short_that_was_not_mastered(tmp_path):
    import master_audio
    plan = editor.ShortPlan("fx:1", "fx:1", "fx", duration_s=6.0)
    quiet = _tone(tmp_path / "quiet.m4a", -30.0)
    gates = {g["gate"]: g for g in pipeline.Pipeline._short_render_qc(None, quiet, 6.0, plan, {})}
    assert not gates["loudness"]["ok"]                                           # NEGATIVE: unmastered
    loud = tmp_path / "mastered.m4a"
    master_audio.master(str(quiet), str(loud))
    gates = {g["gate"]: g for g in pipeline.Pipeline._short_render_qc(None, loud, 6.0, plan, {})}
    assert gates["loudness"]["ok"] and gates["true_peak"]["ok"], gates


# ------------------------------------------------------------ 6. the end card after the last word

def test_end_card_waits_for_the_last_word_and_holds_the_frame():
    cfg = dict(CFG.require("output.short"), max_duration_s=59)
    old = cta.end_card_plan(cfg, 50.0)
    assert old["start_s"] == 45.0 and old["hold_s"] == 0.0                    # the pinned card: over speech to 49.6
    card = cta.end_card_plan(cfg, 50.0, speech_end_s=49.6)
    assert card["start_s"] == pytest.approx(49.6) and card["whoosh"]["at_s"] == pytest.approx(49.6)
    assert card["hold_s"] == pytest.approx(1.6) and card["end_s"] == pytest.approx(51.6)   # up for min_s
    capped = cta.end_card_plan(cfg, 58.5, speech_end_s=58.3)
    assert capped["hold_s"] == pytest.approx(0.5) and capped["end_s"] <= 59.0            # never past 59 s


def test_speech_end_is_where_the_measured_trailing_silence_starts():
    plan = editor.ShortPlan("fx:1", "fx:1", "fx", segments=[Segment(10.0, 20.0), Segment(30.0, 35.5)])
    assert editor.speech_end_s(plan, {"verified_audio_silences": [[35.0, 36.0]]}) == pytest.approx(15.0)
    assert editor.speech_end_s(plan) == pytest.approx(15.5)                  # control: no audio, the plan's end


def test_render_holds_the_last_frame_and_pads_the_audio(tmp_path, monkeypatch):
    captured = []
    monkeypatch.setattr(render, "_run", lambda cmd, cwd=None, timeout=3600: captured.append(cmd))
    monkeypatch.setattr(render, "probe_duration", lambda p: 1.0)
    cfg = dict(CFG.require("output.short"), vertical_mode="duo_fill", watermark=False)
    win = render.plan_fill_window("crop=640:360:0:0", 1080 / 960)
    segs = [render.Segment(1.0, 30.0), render.Segment(31.0, 54.0)]
    for speech_end, want in ((51.6, True), (None, False)):
        card = cta.end_card_plan(cfg, 52.0, speech_end)
        render.render_short(tmp_path / "src.mp4", 0.0, segs, cfg, None, tmp_path / "short.mp4",
                            tile_crops=(win, win), duo_punch=[(win, win), (win, win)], end_card=card)
        graph = captured[-1][captured[-1].index("-filter_complex") + 1]
        assert ("tpad=stop_mode=clone:stop_duration=1.600" in graph and "apad=pad_dur=1.600" in graph) is want
