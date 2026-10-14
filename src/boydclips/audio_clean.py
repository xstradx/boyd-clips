# -*- coding: utf-8 -*-
"""Automatic per-speaker audio cleanup: fix only the bad microphone, keep it only if it is better.

Nathan 2026-10-05: "the audio good when it sucks"; approved: "Auto audio cleanup: detect bad mic,
clean only that, even out loud/quiet, keep only if better".

The court audio is ONE mixed (Zoom) track, but every word carries a speaker label (boyd /
defendant / other). So "the bad mic" is a set of time spans: Boyd's mic is heard while Boyd
talks, the courtroom/defendant mic while the defendant talks. This module

  1. analyze()  measures each speaker's spans: presence (2-4 kHz vs 100-500 Hz), noise floor and
                SNR, mains hum (50/60 Hz and harmonics), rumble, a reverb proxy (energy in the
                tail after a word ends), clipping and a gated K-weighted loudness;
  2. plan_fixes() turns the measurements into a small ffmpeg chain per speaker, built only from
                the problems that speaker actually has (good audio gets nothing), plus a per-speaker
                gain so the quiet speaker sits within ~2 LU of the loud one;
  3. clean()    runs each speaker's chain over the whole track (so no filter starts cold inside
                a span), then takes each speaker's spans from its own processed copy with short
                raised-cosine crossfades at every speaker change (no clicks);
  4. verify()   measures the result on the same metrics and keeps it only if every fix moved its
                own metric the right way and no guard got worse (clipping, pumping, lost presence,
                speech retention, fricative retention, and faster-whisper word confidence on the
                speaker's own words).

The denoiser is a decision-directed Wiener filter written here (numpy STFT) with the noise profile
taken from THAT speaker's own pauses. ffmpeg's afftdn was measured first (2026-10-05, X4fifbLpvYs:4400
and a synthetic pink-noise copy) and was unusable unattended: with nf at the measured floor it removed
0.1-0.5 dB of noise, with nf=-20 it removed 30 dB of speech presence; its effect hinged on nf/ad
settings that do not map to anything we can measure.

Everything is local: numpy/scipy for measurement, ffmpeg for the filters, faster-whisper (cached
"small" model) for the optional intelligibility check. Nothing here can make a file fail: any error
returns the original audio with the reason recorded.
"""
from __future__ import annotations

import logging
import math
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

log = logging.getLogger(__name__)

SR = 48000          # processing rate (the Short and the long-form both master at 48 kHz)
ASR_SR = 16000      # analysis rate: everything measured lives under 8 kHz
FRAME, HOP = 512, 256   # analysis frames at ASR_SR (32 ms / 16 ms)

# Defaults; every one can be overridden by output.<short|longform>.audio_clean in pipeline.yaml.
# Calibrated 2026-10-05 on the poll-worker Short (QfKjHJ1A4KM:8182) and other review Shorts; the
# numbers measured are in tests/test_audio_clean.py and the builder's report.
DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "min_speech_s": 3.0,            # a speaker with less voiced time than this gets no filter ...
    # ... but a short reply is still LEVELLED (gain only): the defendant's 0.45 s "I have no excuses"
    # sat 25 LU under Boyd and was left alone (robbery repair, 2026-10-07)
    "min_level_speech_s": 0.4,
    "crossfade_s": 0.04,            # raised-cosine crossfade at each speaker change
    # muffled: presence = 10*log10(P(2-4 kHz) / P(100-500 Hz)) on voiced frames
    # (55 review Shorts: Boyd's mic p10/p50 -17.9/-15.3 dB, defendants p50 -18.5, worst -29.7)
    "presence_min_db": -18.5,       # under this the speaker is muffled and gets the presence EQ
    "presence_target_db": -13.0,    # what the EQ aims for (Boyd's mic sits around -15..-12)
    "presence_max_boost_db": 8.0,
    # noisy: SNR = voiced level minus pause floor
    "snr_min_db": 20.0,             # survey: defendant p10 25.7 dB, worst three 16-20 dB
    "noise_floor_min_dbfs": -62.0,  # a floor quieter than this is not worth denoising
    # Wiener gain floor in dB. Measured on X4fifbLpvYs:4400 (SNR 20.4): nr 6 -> SNR 25.0, speech
    # retention -2.2/-5.2 dB; nr 12 -> 29.3 but -3.3/-10.7; nr 20/40 -> p10 -17/-21 (eaten speech)
    "denoise_max_nr": 10.0,
    # hum: 50/60 Hz family prominence over its neighbourhood, in pauses
    "hum_min_db": 12.0,
    "hum_floor_min_dbfs": -65.0,    # hum under a floor quieter than this is inaudible: leave it
    # rumble: P(<80 Hz) relative to P(100-500 Hz)
    "rumble_min_db": -6.0,
    # level: gated K-weighted loudness per speaker
    "level_tolerance_lu": 2.0,
    "max_lift_db": 10.0,
    "max_cut_db": 6.0,
    # verify guards
    "min_presence_gain_db": 1.5,
    "min_snr_gain_db": 1.5,
    "min_hum_drop_db": 3.0,
    "max_presence_loss_db": 1.0,
    "max_presence_loss_denoised_db": 5.0,   # removing hiss lowers 2-4 kHz energy by itself (pink copy: -4.7 dB)
    "max_pumping_rise_db": 3.0,
    "max_snr_loss_db": 3.0,         # a presence lift raises hiss a little; more than this is a trade we refuse
    # speech retention: the change of mid-level speech frames relative to the loudest frames. A static
    # EQ or gain moves both alike (measured +0.3/+0.6 dB); a denoiser that eats speech does not
    # (afftdn nr=40 nf=-20: -0.9/-11.8 median, -2.5/-37.7 p10)
    "min_speech_retention_db": -2.5,
    "min_speech_retention_p10_db": -8.0,
    # fricatives (frames dominated by 4-8 kHz): the 4-8 kHz change relative to the loudest frames
    # (anlmdn: -18 dB; afftdn nf=-25: -9.8 dB; an EQ: -0.2..+0.7 dB)
    "min_fricative_retention_db": -6.0,
    "asr_check": True,              # faster-whisper small on each cleaned speaker's own words
    "asr_model": "small",
    "asr_excerpt_s": 30.0,          # seconds of the cleaned speaker's own words
    # faster-whisper confidence is noisy: +-0.03 on a null change, and 0.48-0.89 across denoisers of one
    # excerpt with word counts jumping 36-168 (hallucination). It gates only on a large drop with a
    # comparable word count; otherwise it is recorded as inconclusive.
    "max_asr_drop": 0.10,
    "asr_max_word_change": 0.3,
}


# ---------------------------------------------------------------------------------------------
# audio I/O
# ---------------------------------------------------------------------------------------------
def load_audio(path: str | os.PathLike, sr: int = SR, channels: int | None = None) -> np.ndarray:
    """Decode any media file's first audio stream to float32 (n, ch) at `sr`."""
    if channels is None:
        channels = _probe_channels(path) or 1
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vn",
                        "-ac", str(channels), "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"decode failed: {r.stderr.decode(errors='replace')[-400:]}")
    x = np.frombuffer(r.stdout, np.float32).copy()
    return x.reshape(-1, channels)


def _probe_channels(path: str | os.PathLike) -> int | None:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=channels", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return int(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def write_wav(path: str | os.PathLike, x: np.ndarray, sr: int = SR) -> None:
    """32-bit float WAV (no clipping in the intermediate; the masterer sets the final level)."""
    x = _as2d(x)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le",
                        "-ar", str(sr), "-ac", str(x.shape[1]), "-i", "-", "-c:a", "pcm_f32le", str(path)],
                       input=np.ascontiguousarray(x, np.float32).tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-400:])


def _as2d(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, np.float32)
    return x[:, None] if x.ndim == 1 else x


def _mono(x: np.ndarray) -> np.ndarray:
    x = _as2d(x)
    return x.mean(axis=1) if x.shape[1] > 1 else x[:, 0]


def run_chain(x: np.ndarray, chain: str, sr: int = SR) -> np.ndarray:
    """Run an ffmpeg -af chain over float audio, same length and channel count back."""
    x = _as2d(x)
    ch = x.shape[1]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(sr),
                        "-ac", str(ch), "-i", "-", "-af", chain, "-ar", str(sr), "-ac", str(ch),
                        "-f", "f32le", "-"],
                       input=np.ascontiguousarray(x, np.float32).tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg chain failed ({chain}): {r.stderr.decode(errors='replace')[-400:]}")
    y = np.frombuffer(r.stdout, np.float32).copy().reshape(-1, ch)
    n = x.shape[0]
    if y.shape[0] < n:
        y = np.vstack([y, np.zeros((n - y.shape[0], ch), np.float32)])
    y = y[:n]
    lag = _lag(_mono(x), _mono(y), sr)
    if lag:      # a filter with lookahead: line it back up with the dry track before crossfading
        y = np.roll(y, -lag, axis=0)
        if lag > 0:
            y[-lag:] = 0
        else:
            y[:-lag] = 0
    return y


def _lag(a: np.ndarray, b: np.ndarray, sr: int, max_ms: float = 50.0) -> int:
    """Samples by which b trails a (cross-correlation over the loudest few seconds)."""
    m = int(sr * max_ms / 1000)
    n = len(a)
    if n < 4 * m:
        return 0
    win = min(n, sr * 4)
    # the loudest window
    step = max(1, win // 2)
    best, s0 = -1.0, 0
    for s in range(0, n - win + 1, step):
        e = float(np.dot(a[s:s + win], a[s:s + win]))
        if e > best:
            best, s0 = e, s
    if best <= 1e-9:
        return 0
    aa = a[s0:s0 + win]
    bb = b[s0:s0 + win]
    from scipy.signal import correlate
    c = correlate(bb, aa, mode="full", method="fft")
    mid = len(aa) - 1
    seg = c[mid - m: mid + m + 1]
    return int(np.argmax(seg) - m)


# ---------------------------------------------------------------------------------------------
# speaker spans
# ---------------------------------------------------------------------------------------------
def spans_from_words(words: Iterable[dict[str, Any]], start_key: str = "t", end_key: str = "e",
                     speaker_key: str = "speaker", join_gap_s: float = 0.6) -> list[tuple[float, float, str]]:
    """Voiced spans per speaker from word dicts (a plan's word_stream: t/e/speaker in output time;
    speakers_words.json uses 'label'). Same-speaker words closer than join_gap_s merge."""
    ws = []
    for w in words:
        sp = w.get(speaker_key) or w.get("label") or w.get("speaker") or "unknown"
        try:
            a, b = float(w[start_key]), float(w[end_key])
        except (KeyError, TypeError, ValueError):
            continue
        if b > a:
            ws.append((a, b, str(sp)))
    ws.sort()
    out: list[list[Any]] = []
    for a, b, sp in ws:
        if out and out[-1][2] == sp and a - out[-1][1] <= join_gap_s:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b, sp])
    return [(float(a), float(b), sp) for a, b, sp in out]


def regions(spans: Sequence[tuple[float, float, str]], duration: float,
            edge_s: float = 1.0) -> list[tuple[float, float, str]]:
    """Cover the speech with speaker regions: each change of speaker sits halfway through the gap
    between the two speakers' spans. The first region starts edge_s before the first word and the
    last ends edge_s after the last word; anything outside (the Short's end card and its whoosh)
    belongs to nobody and stays dry."""
    sp = sorted((max(0.0, a), min(duration, b), s) for a, b, s in spans if b > 0 and a < duration)
    if not sp:
        return []
    merged: list[list[Any]] = []
    for a, b, s in sp:
        if merged and merged[-1][2] == s:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b, s])
    out = []
    for i, (a, b, s) in enumerate(merged):
        lo = max(0.0, a - edge_s) if i == 0 else (merged[i - 1][1] + a) / 2.0
        hi = min(duration, b + edge_s) if i == len(merged) - 1 else (b + merged[i + 1][0]) / 2.0
        if out and lo < out[-1][1]:
            lo = out[-1][1]
        if hi > lo:
            out.append((float(lo), float(hi), s))
    return out


# ---------------------------------------------------------------------------------------------
# measurement
# ---------------------------------------------------------------------------------------------
def _resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return np.asarray(x, np.float32)
    from scipy.signal import resample_poly
    g = math.gcd(sr_from, sr_to)
    return resample_poly(x, sr_to // g, sr_from // g).astype(np.float32)


def _kweight(x: np.ndarray, sr: int) -> np.ndarray:
    """BS.1770 K-weighting (pre-filter shelf + RLB high-pass) designed for `sr`."""
    from scipy.signal import lfilter
    # high shelf, +4 dB above ~1.5 kHz
    G, Q, fc = 4.0, 1 / math.sqrt(2), 1500.0
    A = 10 ** (G / 40)
    w0 = 2 * math.pi * fc / sr
    al = math.sin(w0) / (2 * Q)
    c = math.cos(w0)
    b = [A * ((A + 1) + (A - 1) * c + 2 * math.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c),
         A * ((A + 1) + (A - 1) * c - 2 * math.sqrt(A) * al)]
    a = [(A + 1) - (A - 1) * c + 2 * math.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c),
         (A + 1) - (A - 1) * c - 2 * math.sqrt(A) * al]
    y = lfilter(b, a, x)
    Q, fc = 0.5, 38.0
    w0 = 2 * math.pi * fc / sr
    al = math.sin(w0) / (2 * Q)
    c = math.cos(w0)
    b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    a = [1 + al, -2 * c, 1 - al]
    return lfilter(b, a, y)


def _mask(times: np.ndarray, spans: Sequence[tuple[float, float]]) -> np.ndarray:
    m = np.zeros(len(times), bool)
    for a, b in spans:
        i0, i1 = np.searchsorted(times, [a, b])
        m[i0:i1] = True
    return m


def _db(p: float | np.ndarray) -> Any:
    return 10 * np.log10(np.maximum(p, 1e-20))


class _Frames:
    """STFT power of the mono analysis signal, computed once and shared by every speaker."""

    def __init__(self, x16: np.ndarray):
        n = max(0, (len(x16) - FRAME) // HOP + 1)
        if n == 0:
            self.P = np.zeros((0, FRAME // 2 + 1), np.float32)
            self.t = np.zeros(0)
        else:
            idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
            win = np.hanning(FRAME).astype(np.float32)
            self.P = (np.abs(np.fft.rfft(x16[idx] * win, axis=1)) ** 2).astype(np.float32)
            self.t = (np.arange(n) * HOP + FRAME / 2) / ASR_SR
        self.f = np.fft.rfftfreq(FRAME, 1 / ASR_SR)
        # floored at -90 dBFS: Zoom gates pauses to digital silence, which would swamp every statistic
        self.total_db = np.maximum(_db(self.P.sum(axis=1) / (FRAME * FRAME) * 4 + 1e-20), -90.0) \
            if len(self.P) else np.zeros(0)

    def band(self, lo: float, hi: float) -> np.ndarray:
        m = (self.f >= lo) & (self.f < hi)
        return self.P[:, m].sum(axis=1)


def _hum_db(x16: np.ndarray) -> dict[str, Any]:
    """Prominence (dB) of the strongest mains family (50 or 60 Hz, first four harmonics) over the
    median of its +-8..25 Hz neighbourhood, from a ~1 Hz-resolution Welch PSD."""
    if len(x16) < ASR_SR * 2:
        return {"hum_db": 0.0, "hum_hz": None, "hum_harmonics": []}
    from scipy.signal import welch
    f, p = welch(x16[: ASR_SR * 90], fs=ASR_SR, nperseg=16384)
    best = {"hum_db": 0.0, "hum_hz": None, "hum_harmonics": []}
    for f0 in (50.0, 60.0):
        harm = []
        for k in range(1, 5):
            fk = f0 * k
            on = (f >= fk - 1.5) & (f <= fk + 1.5)
            near = ((f >= fk - 25) & (f <= fk - 8)) | ((f >= fk + 8) & (f <= fk + 25))
            if not on.any() or not near.any():
                continue
            prom = float(_db(p[on].max()) - _db(np.median(p[near])))
            harm.append((fk, round(prom, 1)))
        if not harm:
            continue
        top = max(h[1] for h in harm)
        if top > best["hum_db"]:
            best = {"hum_db": round(top, 1), "hum_hz": f0, "hum_harmonics": harm}
    return best


def analyze(x: np.ndarray, sr: int, spans: Sequence[tuple[float, float, str]],
            cfg: dict[str, Any] | None = None, _frames: _Frames | None = None,
            _x16: np.ndarray | None = None) -> dict[str, Any]:
    """Per-speaker measurements of `x` (float, (n,) or (n, ch)) over voiced `spans`
    [(start_s, end_s, speaker)]. Returns {speaker: metrics}."""
    cfg = {**DEFAULTS, **(cfg or {})}
    full = _mono(x)
    dur = len(full) / sr
    x16 = _x16 if _x16 is not None else _resample(full, sr, ASR_SR)
    fr = _frames or _Frames(x16)
    k16 = _kweight(x16, ASR_SR)
    regs = regions(spans, dur)
    lo_b, pr_b, ru_b, mid_b = fr.band(100, 500), fr.band(2000, 4000), fr.band(20, 80), fr.band(1000, 4000)
    out: dict[str, Any] = {}
    for sp in sorted({s for _a, _b, s in spans}):
        vs = [(a, b) for a, b, s in spans if s == sp]
        rs = [(a, b) for a, b, s in regs if s == sp]
        voiced = _mask(fr.t, vs)
        # pauses: inside this speaker's regions, at least 0.1 s from any word of anyone
        pad = [(a - 0.1, b + 0.1) for a, b, _s in spans]
        pause = _mask(fr.t, rs) & ~_mask(fr.t, pad)
        speech_s = float(sum(b - a for a, b in vs))
        m: dict[str, Any] = {"speech_s": round(speech_s, 2), "spans": len(vs),
                             "pause_s": round(float(pause.sum()) * HOP / ASR_SR, 2)}
        if voiced.sum() < 10:
            m["measured"] = False
            out[sp] = m
            continue
        m["measured"] = True
        vdb = fr.total_db[voiced]
        # voiced frames that are actually speech (the word span also covers its own gaps)
        loud = voiced & (fr.total_db >= np.percentile(vdb, 30))
        speech_db = float(_db(np.mean(10 ** (fr.total_db[loud] / 10))))
        if pause.sum() >= 30:
            floor = float(np.percentile(fr.total_db[pause], 50))
            pump = float(np.std(fr.total_db[pause]))
        else:
            reg = _mask(fr.t, rs)
            floor = float(np.percentile(fr.total_db[reg], 10))
            pump = float(np.std(fr.total_db[reg][fr.total_db[reg] <= np.percentile(fr.total_db[reg], 30)]))
        m["speech_dbfs"] = round(speech_db, 1)
        m["noise_floor_dbfs"] = round(floor, 1)
        m["snr_db"] = round(speech_db - floor, 1)
        m["pause_std_db"] = round(pump, 2)
        m["presence_db"] = round(float(_db(pr_b[loud].sum()) - _db(lo_b[loud].sum())), 1)
        m["rumble_db"] = round(float(_db(ru_b[loud | pause].sum()) - _db(lo_b[loud | pause].sum())), 1)
        # spectral flatness 300-4000 Hz on speech frames (a reverberant/washed voice is flatter)
        bm = (fr.f >= 300) & (fr.f < 4000)
        P = fr.P[loud][:, bm] + 1e-20
        m["flatness"] = round(float(np.mean(np.exp(np.mean(np.log(P), axis=1)) / np.mean(P, axis=1))), 3)
        # reverb proxy: energy 50-250 ms after a span ends (a real pause follows) vs its last 100 ms
        tails = []
        for i, (a, b) in enumerate(vs):
            nxt = min([a2 for a2, _b2, _s in spans if a2 > b] or [dur])
            if nxt - b < 0.3 or b - a < 0.2:
                continue
            w = fr.total_db[(fr.t >= b - 0.1) & (fr.t < b)]
            tl = fr.total_db[(fr.t >= b + 0.05) & (fr.t < b + 0.25)]
            if len(w) and len(tl):
                tails.append(float(_db(np.mean(10 ** (tl / 10))) - _db(np.mean(10 ** (w / 10)))))
        m["tail_db"] = round(float(np.median(tails)), 1) if tails else None
        # gated K-weighted loudness over this speaker's voiced spans (400 ms blocks, 75% overlap)
        seg = np.concatenate([k16[int(a * ASR_SR):int(b * ASR_SR)] for a, b in vs]) if vs else np.zeros(0)
        m["lufs"] = _gated_lufs(seg, ASR_SR)
        # clipping, at the processing rate
        idx = np.concatenate([np.arange(int(a * sr), min(len(full), int(b * sr))) for a, b in rs]) \
            if rs else np.zeros(0, int)
        xs = _as2d(x)[idx] if len(idx) else np.zeros((0, 1))
        m["clip_frac"] = float(np.mean(np.abs(xs) >= 0.999)) if xs.size else 0.0
        m["peak_dbfs"] = round(float(20 * np.log10(np.abs(xs).max() + 1e-12)), 2) if xs.size else None
        # hum, from pause audio when there is enough of it, else the whole region
        pa = [(t - HOP / ASR_SR, t) for t in fr.t[pause]]
        hum_src = _collect(x16, ASR_SR, pa) if len(pa) * HOP >= ASR_SR * 3 else _collect(x16, ASR_SR, rs)
        m.update(_hum_db(hum_src))
        out[sp] = m
    return out


def _collect(x: np.ndarray, sr: int, spans: Sequence[tuple[float, float]]) -> np.ndarray:
    parts = [x[max(0, int(a * sr)):int(b * sr)] for a, b in spans]
    parts = [p for p in parts if len(p)]
    return np.concatenate(parts) if parts else np.zeros(0, np.float32)


def _gated_lufs(k: np.ndarray, sr: int) -> float | None:
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    if len(k) < blk:
        return None
    n = (len(k) - blk) // hop + 1
    ms = np.array([np.mean(k[i * hop:i * hop + blk] ** 2) for i in range(n)])
    lk = -0.691 + _db(ms)
    g = ms[lk > -70]
    if not len(g):
        return None
    rel = -0.691 + _db(np.mean(g)) - 10
    g = ms[(lk > -70) & (lk > rel)]
    return round(float(-0.691 + _db(np.mean(g))), 2) if len(g) else None


# ---------------------------------------------------------------------------------------------
# decide
# ---------------------------------------------------------------------------------------------
def plan_fixes(metrics: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """{speaker: {"fixes": [...], "chain": "ffmpeg -af" or "", "gain_db": float, "why": [...]}}.
    Only problems that were measured get a filter; a clean speaker gets an empty chain."""
    cfg = {**DEFAULTS, **(cfg or {})}
    plan: dict[str, Any] = {}
    eligible = {s: m for s, m in metrics.items()
                if m.get("measured") and m.get("speech_s", 0) >= cfg["min_speech_s"]}
    for sp, m in eligible.items():
        filt: list[str] = []
        fixes: list[str] = []
        why: list[str] = []
        if m["rumble_db"] > cfg["rumble_min_db"]:
            filt.append("highpass=f=80:p=2")
            fixes.append("rumble")
            why.append(f"rumble {m['rumble_db']} dB > {cfg['rumble_min_db']}")
        if (m.get("hum_db", 0) >= cfg["hum_min_db"] and m.get("hum_hz")
                and m["noise_floor_dbfs"] > cfg["hum_floor_min_dbfs"]):
            for fk, prom in m.get("hum_harmonics", []):
                if prom >= cfg["hum_min_db"] * 0.6:
                    filt.append(f"equalizer=f={fk:g}:t=q:w=12:g={-min(30.0, prom + 3):.0f}")
            fixes.append("hum")
            why.append(f"hum {m['hum_db']} dB at {m['hum_hz']:g} Hz")
        boost = 0.0
        if m["presence_db"] < cfg["presence_min_db"]:
            need = cfg["presence_target_db"] - m["presence_db"]
            boost = float(np.clip(need * 0.6, 2.0, cfg["presence_max_boost_db"]))
        # the presence lift raises the hiss with the consonants (X4fifbLpvYs:4400: +7.3 dB took SNR
        # 20.4 -> 18.7), so a speaker about to be brightened needs half the boost more SNR
        snr_need = cfg["snr_min_db"] + boost * 0.5
        if m["snr_db"] < snr_need and m["noise_floor_dbfs"] > cfg["noise_floor_min_dbfs"]:
            nr = float(np.clip(4 + (snr_need - m["snr_db"]) * 0.5, 4, cfg["denoise_max_nr"]))
            filt.append(f"wiener=nr={nr:.0f}")
            fixes.append("noise")
            why.append(f"SNR {m['snr_db']} dB < {snr_need:.1f} (floor {m['noise_floor_dbfs']} dBFS)")
        if boost:
            filt += ["equalizer=f=250:t=q:w=1.0:g=-3",
                     f"equalizer=f=2600:t=q:w=1.2:g={boost:.1f}",
                     f"equalizer=f=4200:t=q:w=1.4:g={boost / 2:.1f}"]
            if boost >= 4:
                filt.append("deesser=i=0.3")
            fixes.append("muffled")
            why.append(f"presence {m['presence_db']} dB < {cfg['presence_min_db']} (boost {boost:.1f} dB)")
        plan[sp] = {"fixes": fixes, "chain": ",".join(filt), "gain_db": 0.0, "why": why}
    # level: bring every eligible speaker within tolerance of the speaker with the most speech; a
    # speaker too brief for filters is levelled too (gain only, no chain)
    eligible.update({s: m for s, m in metrics.items() if s not in eligible and m.get("measured")
                     and m.get("speech_s", 0) >= cfg["min_level_speech_s"]})
    for sp in eligible:
        plan.setdefault(sp, {"fixes": [], "chain": "", "gain_db": 0.0, "why": []})
    levels = {s: m["lufs"] for s, m in eligible.items() if m.get("lufs") is not None}
    if len(levels) >= 2:
        ref = max(levels, key=lambda s: eligible[s]["speech_s"])
        spread = max(levels.values()) - min(levels.values())
        if spread > cfg["level_tolerance_lu"]:
            # aim at the middle of the two extremes, weighted to the reference speaker
            target = levels[ref]
            for s, lv in levels.items():
                d = target - lv
                if abs(d) <= cfg["level_tolerance_lu"] / 2:
                    continue
                g = float(np.clip(d, -cfg["max_cut_db"], cfg["max_lift_db"]))
                plan[s]["gain_db"] = round(g, 2)
                plan[s]["fixes"].append("level")
                plan[s]["why"].append(f"level {lv:.1f} vs {ref} {target:.1f} LUFS -> {g:+.1f} dB")
    return plan


# ---------------------------------------------------------------------------------------------
# clean
# ---------------------------------------------------------------------------------------------
def _weights(regs: Sequence[tuple[float, float, str]], speakers: Sequence[str], n: int, sr: int,
             xf: float) -> dict[str, np.ndarray]:
    """Per-speaker weights over the timeline that sum to 1, with raised-cosine crossfades of xf
    seconds centred on every region boundary."""
    w = {s: np.zeros(n, np.float32) for s in speakers}
    lab = np.full(n, -1, np.int32)
    idx = {s: i for i, s in enumerate(speakers)}
    for a, b, s in regs:
        if s in idx:
            lab[int(a * sr):int(b * sr)] = idx[s]
    for s, i in idx.items():
        w[s] = (lab == i).astype(np.float32)
    h = int(xf * sr / 2)
    if h > 0:
        ker = np.hanning(2 * h + 1).astype(np.float32)
        ker /= ker.sum()
        from scipy.signal import fftconvolve
        for s in speakers:
            w[s] = np.clip(fftconvolve(w[s], ker, mode="same"), 0, 1).astype(np.float32)
        tot = sum(w.values())
        tot = np.where(tot > 1e-6, tot, 1.0)
        for s in speakers:
            ws = w[s] / tot
            ws[ws < 1e-6] = 0.0          # FFT round-off must not leak a speaker into the others
            ws[ws > 1 - 1e-6] = 1.0
            w[s] = ws
    return w


def wiener(x: np.ndarray, sr: int, noise_spans: Sequence[tuple[float, float]], nr_db: float = 12.0,
           alpha: float = 0.98, fallback_spans: Sequence[tuple[float, float]] | None = None) -> np.ndarray:
    """Decision-directed Wiener denoiser (Ephraim-Malah a-priori SNR, 2048/512 STFT). The noise
    power per bin is the mean over `noise_spans` (the speaker's own pauses); the gain never goes
    below -nr_db, so speech is attenuated at most that much in its quietest bins and the noise is
    lowered by up to nr_db. Same length, zero delay."""
    from scipy.signal import istft, stft
    x2 = _as2d(x)
    nper, hop = 2048, 512
    out = np.zeros_like(x2)
    floor = 10 ** (-abs(nr_db) / 20)
    for c in range(x2.shape[1]):
        _f, t, Z = stft(x2[:, c], fs=sr, nperseg=nper, noverlap=nper - hop, boundary="even", padded=True)
        P = np.abs(Z) ** 2
        nm = _mask(t, noise_spans)
        if nm.sum() < 8:          # not enough pause: the quietest 10% of the speaker's own frames
            dom = _mask(t, fallback_spans) if fallback_spans else np.ones(len(t), bool)
            if dom.sum() < 8:
                dom = np.ones(len(t), bool)
            e = P.sum(axis=0)
            nm = dom & (e <= np.percentile(e[dom], 10))
        N = P[:, nm].mean(axis=1) + 1e-20
        G = np.ones_like(P)
        prev = np.zeros(P.shape[0])
        for k in range(P.shape[1]):
            gam = P[:, k] / N
            xi = alpha * prev + (1 - alpha) * np.maximum(gam - 1, 0)
            g = np.maximum(xi / (1 + xi), floor)
            G[:, k] = g
            prev = (g ** 2) * gam
        _t, y = istft(Z * G, fs=sr, nperseg=nper, noverlap=nper - hop, boundary=True)
        n = x2.shape[0]
        y = y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))
        out[:, c] = y
    return out.astype(np.float32)


def _speaker_pauses(spans: Sequence[tuple[float, float, str]], sp: str, dur: float) -> list[tuple[float, float]]:
    """Gaps of at least 0.25 s inside this speaker's regions, 0.1 s clear of every word."""
    regs = [(a, b) for a, b, s in regions(spans, dur) if s == sp]
    allw = sorted((a, b) for a, b, _s in spans)
    if not allw:
        return []
    edges = [(0.0, allw[0][0])] + [(allw[i][1], allw[i + 1][0]) for i in range(len(allw) - 1)] + [(allw[-1][1], dur)]
    gaps = []
    for g0, g1 in edges:
        g0, g1 = g0 + 0.1, g1 - 0.1
        for a, b in regs:
            lo, hi = max(g0, a), min(g1, b)
            if hi - lo >= 0.25:
                gaps.append((lo, hi))
    return gaps


def apply_chain(x: np.ndarray, sr: int, chain: str, spans: Sequence[tuple[float, float, str]], sp: str) -> np.ndarray:
    """Run a speaker's chain: ffmpeg filters, with the in-house `wiener=nr=N` step run in numpy
    at its place in the order."""
    y = _as2d(x)
    run: list[str] = []
    for f in [f for f in chain.split(",") if f] + [""]:
        if not f or f.startswith("wiener"):
            if run:
                y = run_chain(y, ",".join(run), sr)
                run = []
            if f:
                nr = float(f.split("nr=")[1]) if "nr=" in f else 12.0
                dur = len(y) / sr
                y = wiener(y, sr, _speaker_pauses(spans, sp, dur), nr,
                           fallback_spans=[(a, b) for a, b, s in regions(spans, dur) if s == sp])
        else:
            run.append(f)
    return y


def clean(x: np.ndarray, sr: int, spans: Sequence[tuple[float, float, str]], plan: dict[str, Any],
          cfg: dict[str, Any] | None = None) -> np.ndarray:
    """Apply each speaker's chain and gain inside that speaker's regions only."""
    cfg = {**DEFAULTS, **(cfg or {})}
    x2 = _as2d(x)
    n = x2.shape[0]
    regs = regions(spans, n / sr)
    speakers = sorted({s for *_r, s in regs})
    w = _weights(regs, speakers, n, sr, float(cfg["crossfade_s"]))
    # y = x + sum_s w_s * (processed_s - x): a speaker with no chain and no gain adds exactly zero, so
    # its samples (and anything outside every region, like the end card) come out bit-identical
    y = x2.copy()
    # the cleaned track never peaks above the original: a lifted speaker's loud moments (a mislabelled
    # interjection, a bang) are limited back to this ceiling (tLU1eJWHqs8:6000 long-form: the quiet
    # defendant's regions held a -3.1 dBFS transient; +10 dB put it at +6.9 dBFS)
    ceiling = min(0.98, float(np.abs(x2).max()) if x2.size else 0.98)
    for s in speakers:
        p = plan.get(s) or {}
        src = x2
        makeup = 0.0
        if p.get("chain"):
            src = apply_chain(x2, sr, p["chain"], spans, s)
            # a repair EQ must not move the speaker's loudness (the -3 dB at 250 Hz cost the poll-worker
            # defendant 1.6 LU): measure the speaker before/after the chain and make it up; the
            # deliberate level change is gain_db alone
            lb, la = _speaker_lufs(x2, sr, spans, s), _speaker_lufs(src, sr, spans, s)
            if lb is not None and la is not None:
                makeup = float(np.clip(lb - la, -6.0, 6.0))
            p["makeup_db"] = round(makeup, 2)
        g = 10 ** ((float(p.get("gain_db") or 0.0) + makeup) / 20)
        if src is x2 and g == 1.0:
            continue
        lifted, lim = _limit(src * g, ceiling, w[s], sr)
        if lim:
            p["limited"] = lim
        y = y + (lifted - x2) * w[s][:, None]
    peak = float(np.abs(y).max()) if y.size else 0.0
    if peak > 0.98 and peak > float(np.abs(x2).max()):
        # keep headroom for the masterer: one fixed gain over the whole track, no limiter here (the
        # masterer measures and sets the final level anyway)
        y = y * (0.98 / peak)
    return y.astype(np.float32)


def _limit(y: np.ndarray, ceiling: float, weight: np.ndarray, sr: int,
           window_s: float = 0.05) -> tuple[np.ndarray, dict[str, float] | None]:
    """Smooth peak limiter over the samples this speaker owns (weight > 0): the gain dips to keep
    |y| <= ceiling, reaching its floor before the peak and recovering after it over window_s.
    Guaranteed: a moving average of a running minimum over the same window is <= the needed gain
    at every sample."""
    from scipy.ndimage import maximum_filter1d, minimum_filter1d, uniform_filter1d
    env = np.abs(y).max(axis=1) * (weight > 0)
    if not len(env) or env.max() <= ceiling:
        return y, None
    k = max(3, int(window_s * sr) | 1)
    need = np.minimum(1.0, ceiling / np.maximum(maximum_filter1d(env, size=k), 1e-12))
    r = uniform_filter1d(minimum_filter1d(need, size=k), size=k).astype(np.float32)
    r = np.minimum(r, need)          # float round-off of the average must never let a peak through
    red = 20 * np.log10(max(float(r.min()), 1e-6))
    return y * r[:, None], {"max_reduction_db": round(-red, 2),
                            "limited_s": round(float((r < 0.999).sum()) / sr, 2)}


def _speaker_lufs(x: np.ndarray, sr: int, spans: Sequence[tuple[float, float, str]], sp: str) -> float | None:
    k = _kweight(_resample(_mono(x), sr, ASR_SR), ASR_SR)
    parts = [k[int(a * ASR_SR):int(b * ASR_SR)] for a, b, s in spans if s == sp]
    parts = [q for q in parts if len(q)]
    return _gated_lufs(np.concatenate(parts), ASR_SR) if parts else None


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------
_ASR: dict[str, Any] = {}


def _asr_conf(x16: np.ndarray, model: str) -> dict[str, Any] | None:
    """Mean faster-whisper word probability (greedy, temperature 0) of a level-normalised excerpt.
    Measured null variance (the same excerpt with -100 dB of dither): +-0.03, so only a large drop
    means anything; it is a coarse guard against gross damage, not a fine score."""
    try:
        if model not in _ASR:
            from faster_whisper import WhisperModel
            try:        # the cached model; no network call on every render
                _ASR[model] = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
            except Exception:  # noqa: BLE001 - not cached yet: let faster-whisper fetch it once
                _ASR[model] = WhisperModel(model, device="cpu", compute_type="int8")
        a = x16.astype(np.float32)
        rms = float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0
        if rms > 1e-6:
            a = a * (0.1 / rms)
        segs, _info = _ASR[model].transcribe(a, language="en", beam_size=1, temperature=0.0,
                                             word_timestamps=True, vad_filter=False,
                                             condition_on_previous_text=False)
        probs = [w.probability for s in segs for w in (s.words or [])]
        return {"conf": round(float(np.mean(probs)), 4), "words": len(probs)} if probs else None
    except Exception as exc:  # noqa: BLE001 - the ASR check is advisory; say why it did not run
        log.info("audio_clean: ASR check unavailable (%s)", exc)
        return None


def _speaker_excerpt(x16: np.ndarray, spans: Sequence[tuple[float, float, str]], sp: str,
                     max_s: float) -> np.ndarray:
    """This speaker's own words (0.15 s padding, 0.2 s gaps) up to max_s of speech."""
    parts, tot = [], 0.0
    for a, b, s in spans:
        if s != sp:
            continue
        parts += [x16[int(max(0.0, a - 0.15) * ASR_SR):int((b + 0.15) * ASR_SR)],
                  np.zeros(int(0.2 * ASR_SR), np.float32)]
        tot += b - a
        if tot >= max_s:
            break
    return np.concatenate(parts) if parts else np.zeros(0, np.float32)


def _retention(fb: _Frames, fa: _Frames, spans: Sequence[tuple[float, float, str]], sp: str,
               floor_db: float) -> dict[str, float]:
    """How the speaker's quieter speech and fricatives fared relative to the loudest frames.
    speech: median (and p10) of the per-frame change of mid-level speech frames (>= floor+8 dB, under
    the 70th percentile) minus the median change of the top-30% frames; fricative: the same for the
    4-8 kHz band on frames dominated by it. A static EQ/gain scores ~0 on all three."""
    n = min(len(fb.t), len(fa.t))
    v = _mask(fb.t[:n], [(a, b) for a, b, s in spans if s == sp])
    tb, ta = fb.total_db[:n], fa.total_db[:n]
    if v.sum() < 20:
        return {}
    top = v & (tb >= np.percentile(tb[v], 70))
    mid = v & (tb >= floor_db + 8) & ~top
    d = ta - tb
    ref = float(np.median(d[top]))
    out: dict[str, float] = {}
    if mid.sum() >= 10:
        out["speech_retention_db"] = round(float(np.median(d[mid]) - ref), 2)
        out["speech_retention_p10_db"] = round(float(np.percentile(d[mid], 10) - ref), 2)
    hb_b, hb_a = fb.band(4000, 8000)[:n], fa.band(4000, 8000)[:n]
    ratio = hb_b / (fb.band(300, 4000)[:n] + 1e-12)
    fr = v & (tb >= floor_db + 8) & (ratio > np.percentile(ratio[v], 80))
    if fr.sum() >= 5:
        dh = _db(hb_a) - _db(hb_b)
        out["fricative_retention_db"] = round(float(np.median(dh[fr]) - np.median(dh[top])), 2)
    return out


def verify(x: np.ndarray, y: np.ndarray, sr: int, spans: Sequence[tuple[float, float, str]],
           plan: dict[str, Any], before: dict[str, Any] | None = None,
           cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Measure y against x on the same metrics. ok=True only if every planned fix improved its own
    metric and no guard got worse. Returns the full record (before/after/checks/failed)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    xb16 = _resample(_mono(x), sr, ASR_SR)
    ya16 = _resample(_mono(y), sr, ASR_SR)
    fb, fa = _Frames(xb16), _Frames(ya16)
    before = before or analyze(x, sr, spans, cfg, _frames=fb, _x16=xb16)
    after = analyze(y, sr, spans, cfg, _frames=fa, _x16=ya16)
    checks: list[dict[str, Any]] = []

    def chk(name: str, sp: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "speaker": sp, "ok": bool(ok), "detail": detail})

    for sp, p in plan.items():
        b, a = before.get(sp) or {}, after.get(sp) or {}
        if not (b.get("measured") and a.get("measured")):
            continue
        fx = p.get("fixes", [])
        if "muffled" in fx:
            d = a["presence_db"] - b["presence_db"]
            chk("presence_improved", sp, d >= cfg["min_presence_gain_db"], f"{b['presence_db']} -> {a['presence_db']} dB")
        if "noise" in fx:
            d = a["snr_db"] - b["snr_db"]
            chk("snr_improved", sp, d >= cfg["min_snr_gain_db"], f"{b['snr_db']} -> {a['snr_db']} dB")
        if "hum" in fx:
            d = b["hum_db"] - a["hum_db"]
            chk("hum_reduced", sp, d >= cfg["min_hum_drop_db"], f"{b['hum_db']} -> {a['hum_db']} dB")
        if "rumble" in fx:
            chk("rumble_reduced", sp, a["rumble_db"] < b["rumble_db"] - 1.0, f"{b['rumble_db']} -> {a['rumble_db']} dB")
    # level spread
    lv_b = [m["lufs"] for s, m in before.items() if s in plan and m.get("lufs") is not None]
    lv_a = [m["lufs"] for s, m in after.items() if s in plan and m.get("lufs") is not None]
    spread_b = (max(lv_b) - min(lv_b)) if len(lv_b) >= 2 else 0.0
    spread_a = (max(lv_a) - min(lv_a)) if len(lv_a) >= 2 else 0.0
    if any("level" in p.get("fixes", []) for p in plan.values()):
        chk("level_spread", "all", spread_a <= max(cfg["level_tolerance_lu"], spread_b - 1.0),
            f"{spread_b:.1f} -> {spread_a:.1f} LU")
    else:   # a guard: a repair that was not about level must not pull the speakers apart
        chk("no_level_spread", "all", spread_a <= max(cfg["level_tolerance_lu"], spread_b + 0.5),
            f"{spread_b:.1f} -> {spread_a:.1f} LU")
    # guards, every measured speaker
    for sp, b in before.items():
        a = after.get(sp) or {}
        if not (b.get("measured") and a.get("measured")):
            continue
        chk("no_new_clipping", sp, a["clip_frac"] <= b["clip_frac"] + 1e-5,
            f"{b['clip_frac']:.2e} -> {a['clip_frac']:.2e}")
        fx = (plan.get(sp) or {}).get("fixes", [])
        if "muffled" not in fx:     # a muffled speaker is judged by presence_improved instead
            lim = cfg["max_presence_loss_denoised_db"] if "noise" in fx else cfg["max_presence_loss_db"]
            chk("no_lost_presence", sp, a["presence_db"] >= b["presence_db"] - lim,
                f"{b['presence_db']} -> {a['presence_db']} dB (max loss {lim})")
        chk("no_snr_loss", sp, a["snr_db"] >= b["snr_db"] - cfg["max_snr_loss_db"],
            f"{b['snr_db']} -> {a['snr_db']} dB")
        chk("no_pumping", sp, a["pause_std_db"] <= b["pause_std_db"] + cfg["max_pumping_rise_db"],
            f"pause std {b['pause_std_db']} -> {a['pause_std_db']} dB")
        if (plan.get(sp) or {}).get("chain"):
            r = _retention(fb, fa, spans, sp, float(b["noise_floor_dbfs"]))
            a.update(r)
            if "speech_retention_db" in r:
                chk("speech_retained", sp, r["speech_retention_db"] >= cfg["min_speech_retention_db"]
                    and r["speech_retention_p10_db"] >= cfg["min_speech_retention_p10_db"],
                    f"median {r['speech_retention_db']} dB, p10 {r['speech_retention_p10_db']} dB")
            if "fricative_retention_db" in r:
                chk("fricatives_retained", sp, r["fricative_retention_db"] >= cfg["min_fricative_retention_db"],
                    f"{r['fricative_retention_db']} dB")
    asr: dict[str, Any] = {}
    if cfg.get("asr_check"):
        for sp, p in plan.items():
            if not p.get("chain"):
                continue
            eb = _speaker_excerpt(xb16, spans, sp, float(cfg["asr_excerpt_s"]))
            ea = _speaker_excerpt(ya16, spans, sp, float(cfg["asr_excerpt_s"]))
            cb, ca = _asr_conf(eb, cfg["asr_model"]), _asr_conf(ea, cfg["asr_model"])
            asr[sp] = {"excerpt_s": round(len(eb) / ASR_SR, 1), "before": cb, "after": ca}
            if not (cb and cb["words"] >= 15):
                asr[sp]["verdict"] = "inconclusive: too few words before"
                continue
            nb, na = cb["words"], (ca or {}).get("words", 0)
            if na < (1 - cfg["asr_max_word_change"]) * nb:
                # words the transcriber could no longer find: the cleaned speech is less intelligible
                asr[sp]["verdict"] = "words lost"
                chk("asr_confidence", sp, False, f"{nb} -> {na} words recognised")
            elif na > (1 + cfg["asr_max_word_change"]) * nb:
                asr[sp]["verdict"] = "inconclusive: word count jumped (hallucination)"
            else:
                asr[sp]["verdict"] = "compared"
                chk("asr_confidence", sp, ca["conf"] >= cb["conf"] - cfg["max_asr_drop"],
                    f"{cb['conf']:.3f} -> {ca['conf']:.3f} ({nb} -> {na} words)")
    failed = [c for c in checks if not c["ok"]]
    improved = [c for c in checks if c["ok"] and c["check"] in
                ("presence_improved", "snr_improved", "hum_reduced", "rumble_reduced", "level_spread")]
    return {"ok": bool(improved) and not failed, "before": before, "after": after, "checks": checks,
            "failed": failed, "asr": asr, "level_spread_lu": [round(spread_b, 2), round(spread_a, 2)]}


# ---------------------------------------------------------------------------------------------
# one call
# ---------------------------------------------------------------------------------------------
def process(x: np.ndarray, sr: int, spans: Sequence[tuple[float, float, str]],
            cfg: dict[str, Any] | None = None, plan: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    """analyze -> plan -> clean -> verify. Returns (audio to use, record). The audio is the cleaned
    track only when verify passed; otherwise the original, untouched. When some fixes fail, one
    retry runs without them (a failed fix is dropped, never forced). `plan` overrides the decision
    (the negative control: a deliberately harmful chain must be refused)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    rec: dict[str, Any] = {"kept": False, "config": {k: cfg[k] for k in DEFAULTS}}
    try:
        spans = [(float(a), float(b), str(s)) for a, b, s in spans]
        if not spans:
            rec["reason"] = "no speaker spans"
            return x, rec
        before = analyze(x, sr, spans, cfg)
        rec["before"] = before
        plan = plan if plan is not None else plan_fixes(before, cfg)
        rec["plan"] = plan
        if not any(p["chain"] or p["gain_db"] for p in plan.values()):
            rec["reason"] = "nothing to fix: every speaker within thresholds"
            return x, rec
        for attempt in (1, 2):
            y = clean(x, sr, spans, plan, cfg)
            v = verify(x, y, sr, spans, plan, before=before, cfg=cfg)
            rec.update({"after": v["after"], "checks": v["checks"], "failed": v["failed"], "asr": v["asr"],
                        "level_spread_lu": v["level_spread_lu"], "attempt": attempt})
            if v["ok"]:
                rec["kept"] = True
                rec["reason"] = "verified better on every planned fix, no guard worse"
                return y, rec
            if attempt == 2:
                break
            retry = _without(plan, _failed_fixes(v["failed"], plan))
            if _same(retry, plan) or not any(p["chain"] or p["gain_db"] for p in retry.values()):
                break
            rec["first_failed"] = v["failed"]
            plan = retry
            rec["plan_retry"] = plan
        rec["reason"] = "rejected: " + "; ".join(f"{c['check']}[{c['speaker']}] {c['detail']}" for c in rec["failed"])
        return x, rec
    except Exception as exc:  # noqa: BLE001 - cleanup is an improvement, never a reason to fail a render
        rec["error"] = f"{type(exc).__name__}: {exc}"
        rec["reason"] = "error - original kept"
        log.warning("audio_clean: %s - original audio kept", rec["error"])
        return x, rec


_FIX_OF = {"presence_improved": "muffled", "snr_improved": "noise", "hum_reduced": "hum",
           "rumble_reduced": "rumble", "level_spread": "level"}


def _failed_fixes(failed: list[dict[str, Any]], plan: dict[str, Any]) -> dict[str, set[str]]:
    """Which (speaker, fix) to drop for the retry: a fix that missed its own target; for a guard,
    the most likely culprit that speaker actually has (denoiser for speech/fricative/ASR/pumping
    damage, presence EQ for an SNR loss, everything for clipping or lost presence)."""
    out: dict[str, set[str]] = {}
    for c in failed:
        sp = c["speaker"]
        has = set((plan.get(sp) or {}).get("fixes", []))
        if c["check"] in _FIX_OF:
            if sp == "all":
                for s in plan:
                    out.setdefault(s, set()).add("level")
            else:
                out.setdefault(sp, set()).add(_FIX_OF[c["check"]])
        elif c["check"] in ("speech_retained", "fricatives_retained", "asr_confidence", "no_pumping"):
            out.setdefault(sp, set()).add("noise" if "noise" in has else "*")
        elif c["check"] == "no_snr_loss":
            # the presence lift raised the hiss: denoise first if it is not already, else drop the lift
            if "muffled" in has and "noise" not in has:
                out.setdefault(sp, set()).add("+noise")
            else:
                out.setdefault(sp, set()).add("muffled" if "muffled" in has else "*")
        elif c["check"] == "no_level_spread":
            for s in plan:
                out.setdefault(s, set()).add("*")
        else:
            out.setdefault(sp, set()).add("*")
    return out


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return all((a.get(s) or {}).get("chain") == (b.get(s) or {}).get("chain")
               and (a.get(s) or {}).get("gain_db") == (b.get(s) or {}).get("gain_db") for s in set(a) | set(b))


def _without(plan: dict[str, Any], drop: dict[str, set[str]]) -> dict[str, Any]:
    new: dict[str, Any] = {}
    for sp, p in plan.items():
        d = drop.get(sp, set())
        if "*" in d:
            new[sp] = {"fixes": [], "chain": "", "gain_db": 0.0, "why": list(p.get("why", [])) + ["dropped after verify"]}
            continue
        keep = [f for f in p.get("fixes", []) if f not in d]
        filt = [f for f in p.get("chain", "").split(",") if f and not (
            ("noise" in d and (f.startswith("wiener") or f.startswith("afftdn"))) or
            ("hum" in d and _is_hum_eq(f)) or
            ("rumble" in d and f.startswith("highpass")) or
            ("muffled" in d and (f.startswith("deesser") or (f.startswith("equalizer") and not _is_hum_eq(f)))))]
        why = list(p.get("why", []))
        if "+noise" in d:
            filt.insert(next((i for i, f in enumerate(filt) if not (f.startswith("highpass") or _is_hum_eq(f))),
                             len(filt)), f"wiener=nr={RETRY_NR:g}")
            keep.insert(0, "hiss")   # judged by no_snr_loss, not by snr_improved
            why.append(f"retry: the presence lift cost SNR, denoise first (nr {RETRY_NR:g})")
        new[sp] = {"fixes": keep, "chain": ",".join(filt),
                   "gain_db": 0.0 if "level" in d else p.get("gain_db", 0.0), "why": why}
    return new


RETRY_NR = 6.0


def _is_hum_eq(f: str) -> bool:
    return f.startswith("equalizer") and ":w=12:" in f


def process_file(src: str | os.PathLike, dst: str | os.PathLike, spans: Sequence[tuple[float, float, str]],
                 cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """File in, file out for the Short: decode src's audio, process(), and when the cleaned audio is
    kept write dst = src's video (copied) + the cleaned audio as 32-bit float PCM in a .mov (the
    masterer re-encodes the audio once, so nothing here costs a lossy generation). dst is written
    only when kept; the record says why either way."""
    ch = _probe_channels(src) or 1
    x = load_audio(src, SR, ch)
    y, rec = process(x, SR, spans, cfg)
    if not rec.get("kept"):
        return rec
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "clean.wav"
        write_wav(wav, y, SR)
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-i", str(wav),
                            "-map", "0:v?", "-map", "1:a", "-c:v", "copy", "-c:a", "pcm_f32le",
                            str(dst)], capture_output=True)
    if r.returncode:
        rec["kept"] = False
        rec["error"] = r.stderr.decode(errors="replace")[-400:]
        rec["reason"] = "mux failed - original kept"
    return rec


def summary(rec: dict[str, Any]) -> dict[str, Any]:
    """The compact manifest form: decision, plan, and the headline metrics before/after."""
    keys = ("speech_s", "peak_dbfs", "presence_db", "snr_db", "noise_floor_dbfs", "hum_db", "rumble_db", "tail_db", "lufs",
            "pause_std_db", "clip_frac", "speech_retention_db", "speech_retention_p10_db",
            "fricative_retention_db")
    out = {"kept": rec.get("kept"), "reason": rec.get("reason"), "error": rec.get("error"),
           "plan": {s: {k: p.get(k) for k in ("fixes", "chain", "gain_db", "makeup_db", "limited", "why")} for s, p in (rec.get("plan") or {}).items()},
           "level_spread_lu": rec.get("level_spread_lu"), "asr": rec.get("asr"),
           "failed": rec.get("failed"), "attempt": rec.get("attempt")}
    for side in ("before", "after"):
        out[side] = {s: {k: m.get(k) for k in keys if k in m} for s, m in (rec.get(side) or {}).items()}
    if rec.get("plan_retry"):
        out["plan_retry"] = {s: {k: p[k] for k in ("fixes", "chain", "gain_db")} for s, p in rec["plan_retry"].items()}
    return out
