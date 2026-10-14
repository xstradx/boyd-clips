"""boydclips.audio_clean: detect the bad mic per speaker, clean only that, keep it only if better.

Synthetic speech (a harmonic voice with syllable envelopes and fricative bursts) keeps these fast and
independent of media files; one test runs on the real poll-worker Short when it is on disk."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from boydclips import audio_clean as ac

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

SR = ac.SR
NO_ASR = {"asr_check": False}


def _voice(dur: float, f0: float, seed: int, bright: bool = True) -> np.ndarray:
    """A crude talker: harmonics of a wandering f0 under 4 Hz syllables, plus short fricative bursts."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * SR)) / SR
    f = f0 * (1 + 0.08 * np.sin(2 * np.pi * 0.7 * t + seed))
    ph = 2 * np.pi * np.cumsum(f) / SR
    v = np.zeros_like(t)
    for k in range(1, 40):
        fk = k * f0
        if fk > 7000:
            break
        # a speech-like spectral tilt; the "bright" talker keeps more 2-4 kHz
        tilt = (1 / k) * (1.0 if (bright or fk < 1200) else 0.12)
        v += tilt * np.sin(k * ph)
    syll = np.clip(np.sin(2 * np.pi * 4.0 * t + seed), 0, None) ** 2
    v *= syll
    fr = rng.standard_normal(len(t)) * (np.sin(2 * np.pi * 1.3 * t + seed) > 0.93)
    from scipy.signal import butter, lfilter
    b, a = butter(4, 4000 / (SR / 2), "high")
    v += (0.6 if bright else 0.1) * lfilter(b, a, fr)
    return (v / np.abs(v).max()).astype(np.float32)


def _scene(def_gain_db: float = 0.0, def_bright: bool = True, def_noise_db: float | None = None,
           hum_db: float | None = None):
    """Boyd 0-6 s, defendant 6.4-12.4 s, Boyd 12.8-18.8 s, 0.4 s pauses; spans as word spans."""
    n = int(19.5 * SR)
    x = np.zeros(n, np.float32)
    spans = []
    for a, b, who in ((0.2, 6.0, "boyd"), (6.4, 12.4, "defendant"), (12.8, 18.8, "boyd")):
        i0, i1 = int(a * SR), int(b * SR)
        if who == "boyd":
            seg = 0.3 * _voice(b - a, 190, 1 + int(a))
        else:
            seg = 0.3 * 10 ** (def_gain_db / 20) * _voice(b - a, 120, 7, bright=def_bright)
        x[i0:i1] += seg[: i1 - i0]
        # word spans: syllable groups with small gaps, like a transcript
        t = a
        while t < b - 0.3:
            spans.append((t, min(b, t + 0.6), who))
            t += 0.75
    if def_noise_db is not None or hum_db is not None:
        rng = np.random.default_rng(3)
        lo, hi = int(6.2 * SR), int(12.6 * SR)
        tt = np.arange(hi - lo) / SR
        if def_noise_db is not None:
            x[lo:hi] += (rng.standard_normal(hi - lo) * 10 ** (def_noise_db / 20)).astype(np.float32)
        if hum_db is not None:
            x[lo:hi] += (10 ** (hum_db / 20) * (np.sin(2 * np.pi * 60 * tt) + 0.5 * np.sin(2 * np.pi * 120 * tt))).astype(np.float32)
    # a quiet room under everyone so pauses have a floor
    x += (np.random.default_rng(9).standard_normal(n) * 10 ** (-75 / 20)).astype(np.float32)
    return x, spans


# ---------------------------------------------------------------- spans and regions
def test_spans_merge_same_speaker_and_split_on_change():
    words = [{"t": 0.0, "e": 0.3, "speaker": "boyd"}, {"t": 0.5, "e": 0.8, "speaker": "boyd"},
             {"t": 1.0, "e": 1.4, "speaker": "defendant"}, {"t": 3.0, "e": 3.2, "speaker": "defendant"},
             {"t": 3.3, "e": 3.6, "label": "boyd"}]
    sp = ac.spans_from_words(words)
    assert sp == [(0.0, 0.8, "boyd"), (1.0, 1.4, "defendant"), (3.0, 3.2, "defendant"), (3.3, 3.6, "boyd")]


def test_regions_meet_halfway_and_leave_the_end_card_dry():
    regs = ac.regions([(1.0, 2.0, "boyd"), (3.0, 4.0, "defendant")], duration=10.0)
    assert regs == [(0.0, 2.5, "boyd"), (2.5, 5.0, "defendant")]   # 1 s edges; 5-10 s (end card) is nobody's


# ---------------------------------------------------------------- analyze / plan
def test_analyze_tells_a_muffled_quiet_mic_from_a_good_one():
    x, spans = _scene(def_gain_db=-9, def_bright=False)
    m = ac.analyze(x, SR, spans)
    assert m["boyd"]["presence_db"] - m["defendant"]["presence_db"] > 8
    assert m["boyd"]["lufs"] - m["defendant"]["lufs"] > 6
    plan = ac.plan_fixes(m)
    assert plan["boyd"]["chain"] == "" and plan["boyd"]["fixes"] == []
    assert "muffled" in plan["defendant"]["fixes"] and "level" in plan["defendant"]["fixes"]
    assert plan["defendant"]["gain_db"] > 6


def test_analyze_finds_noise_and_hum_on_the_bad_mic_only():
    x, spans = _scene(def_noise_db=-38, hum_db=-36)
    m = ac.analyze(x, SR, spans)
    assert m["defendant"]["snr_db"] < 20 <= m["boyd"]["snr_db"]
    assert m["defendant"]["hum_db"] >= 12 and m["defendant"]["hum_hz"] == 60.0
    plan = ac.plan_fixes(m)
    assert {"noise", "hum"} <= set(plan["defendant"]["fixes"])
    assert "wiener=" in plan["defendant"]["chain"] and "equalizer=f=60:" in plan["defendant"]["chain"]
    assert plan["boyd"]["chain"] == ""


def test_clean_audio_gets_nothing():
    x, spans = _scene()
    y, rec = ac.process(x, SR, spans, NO_ASR)
    assert rec["kept"] is False and rec["reason"].startswith("nothing to fix")
    assert y is x


# ---------------------------------------------------------------- clean
def test_clean_touches_only_the_planned_speaker_and_joins_without_clicks():
    x, spans = _scene(def_gain_db=-9, def_bright=False)
    plan = {"boyd": {"fixes": [], "chain": "", "gain_db": 0.0, "why": []},
            "defendant": {"fixes": ["level"], "chain": "", "gain_db": 6.0, "why": []}}
    y = ac.clean(x, SR, spans, plan, NO_ASR)[:, 0]
    # Boyd, away from the 40 ms crossfade: bit-identical
    assert np.array_equal(y[: int(6.0 * SR)], x[: int(6.0 * SR)])
    assert np.array_equal(y[int(12.8 * SR):int(18.8 * SR)], x[int(12.8 * SR):int(18.8 * SR)])
    # defendant up 6 dB
    i0, i1 = int(7 * SR), int(12 * SR)
    assert abs(20 * np.log10(np.std(y[i0:i1]) / np.std(x[i0:i1])) - 6.0) < 0.05
    # no click at either boundary: the biggest sample step stays that of the material
    for b in (6.2, 12.6):
        j = int(b * SR)
        w = slice(j - 2400, j + 2400)
        assert np.abs(np.diff(y[w])).max() <= np.abs(np.diff(x[w])).max() * 2 + 1e-4


def test_filters_are_lined_up_with_the_dry_track():
    x, spans = _scene()
    y = ac.run_chain(x, "afftdn=nr=12", SR)        # afftdn delays 1200 samples; run_chain undoes it
    assert ac._lag(x, y[:, 0], SR) == 0


def test_wiener_lowers_steady_noise_and_keeps_length():
    rng = np.random.default_rng(0)
    noise = (rng.standard_normal(SR * 4) * 0.01).astype(np.float32)
    y = ac.wiener(noise, SR, [(0.0, 2.0)], nr_db=10)
    assert y.shape == (len(noise), 1)
    drop = 20 * np.log10(np.std(y[SR:3 * SR]) / np.std(noise[SR:3 * SR]))
    assert -11 < drop < -6


# ---------------------------------------------------------------- verify / process
def test_positive_control_bad_mic_is_fixed_and_kept():
    x, spans = _scene(def_gain_db=-9, def_bright=False, def_noise_db=-50)
    y, rec = ac.process(x, SR, spans, NO_ASR)
    assert rec["kept"] is True, rec.get("reason")
    b, a = rec["before"]["defendant"], rec["after"]["defendant"]
    assert a["presence_db"] - b["presence_db"] >= 1.5
    assert rec["level_spread_lu"][1] <= 2.0 < rec["level_spread_lu"][0]
    assert rec["plan"]["boyd"]["chain"] == ""


def test_negative_control_harmful_chain_is_refused():
    x, spans = _scene(def_noise_db=-45)
    bad = {"defendant": {"fixes": ["noise"], "chain": "afftdn=nr=40:nf=-20", "gain_db": 0.0, "why": ["harm"]}}
    y, rec = ac.process(x, SR, spans, NO_ASR, plan=bad)
    assert rec["kept"] is False and rec["reason"].startswith("rejected")
    assert y is x
    failed = {c["check"] for c in rec["failed"]}
    assert failed & {"no_lost_presence", "speech_retained", "fricatives_retained", "no_pumping"}


def test_a_fix_that_misses_its_target_is_dropped_not_forced():
    x, spans = _scene(def_gain_db=-9, def_bright=False)
    plan = {"boyd": {"fixes": [], "chain": "", "gain_db": 0.0, "why": []},
            # claims to fix "muffled" with a filter that cannot: verify must drop it and keep the level fix
            "defendant": {"fixes": ["muffled", "level"], "chain": "equalizer=f=300:t=q:w=1:g=1", "gain_db": 8.0,
                          "why": []}}
    y, rec = ac.process(x, SR, spans, NO_ASR, plan=plan)
    assert rec.get("plan_retry", {}).get("defendant", {}).get("chain") == ""
    assert rec["kept"] is True and rec["attempt"] == 2


def test_errors_keep_the_original():
    x, spans = _scene()
    bad = {"defendant": {"fixes": ["muffled"], "chain": "nosuchfilter=1", "gain_db": 0.0, "why": []}}
    y, rec = ac.process(x, SR, spans, NO_ASR, plan=bad)
    assert y is x and rec["kept"] is False and rec.get("error")


def test_summary_is_json_ready():
    x, spans = _scene(def_gain_db=-9, def_bright=False)
    _y, rec = ac.process(x, SR, spans, NO_ASR)
    json.dumps(ac.summary(rec))


# ---------------------------------------------------------------- real media (skipped when absent)
POLL = Path(__file__).resolve().parents[1] / "out/review/2025-10-06_QfKjHJ1A4KM_8182_short_only_repair_f1e71e5286_repair_9e65e41f2b_repair_d114361797"


@pytest.mark.skipif(not (POLL / "short_1x.mp4").exists(), reason="poll-worker Short not on disk")
def test_poll_worker_courtroom_mic_is_brightened_and_boyd_left_alone():
    plan = json.load(open(POLL / "short_plan.json", encoding="utf-8"))
    spans = ac.spans_from_words(plan["word_stream"])
    x = ac.load_audio(POLL / "short_1x.mp4")
    y, rec = ac.process(x, SR, spans, NO_ASR)
    assert rec["kept"] is True, rec.get("reason")
    assert rec["plan"]["boyd"]["chain"] == "" and rec["plan"]["boyd"]["gain_db"] == 0.0
    assert "muffled" in rec["plan"]["defendant"]["fixes"]
    assert rec["after"]["defendant"]["presence_db"] - rec["before"]["defendant"]["presence_db"] >= 3
    assert rec["level_spread_lu"][1] <= 2.0
