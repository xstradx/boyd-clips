# -*- coding: utf-8 -*-
"""Pre-delivery review of a long-form final's opening and intro-to-court transition.

Nathan, 2026-10-12: "Before delivering each video, review the rendered opening
and intro-to-court transition with audio. Check narration/visual alignment,
excessive frozen shots, repeated words, and picture skips."

    python tools/house_opening_review.py FINAL.mp4 [--timeline FINAL.mp4.timeline.json]
        [--out DIR] [--freeze-limit 6.0] [--allow-freeze A-B ...] [--transition SECONDS]

The reviewed window runs from 0 to the end of the "intro" part (its out_out in
the final's timeline JSON, written by tools/house_arc.py) plus 15 seconds. With
no intro part and no --transition, the first 75 seconds are reviewed.

Checks, all reported in final seconds:

1. replayed_audio (failure): the mix replays an earlier stretch of the same
   recording. A short window (0.4 s) is matched by normalized cross-correlation
   against the preceding 10 s; a replay correlates at about 0.99 or above even
   through AAC, while the same speaker saying the same word again stays far below.
   This is the defect where the intro and body were cut from overlapping parts
   of one render (2023-05-01_46Rh2_yk2kg_11004: "All right" twice at 31.9 s).
2. picture_replay (failure): a run of at least 4 clearly moving frames that
   matches an earlier run at least 2 frames back, i.e. the picture jumped
   backward and repeated itself. Static stretches cannot trigger it because
   only frames that differ from their predecessor take part.
3. frozen_hold (failure unless --allow-freeze covers it): the picture is a still
   - a true freeze, or one photograph under a gentle push/pan - for longer than
   --freeze-limit while speech plays. Each frame is compared with the frame
   0.5 s earlier after a global affine alignment (phase correlation + ECC), so a
   push on a single still has almost no residual while real footage does.
4. repeated_words (warning): immediate repeats of 1-3 word sequences within 3 s
   in a faster-whisper transcript of the window. Natural speech repeats, so these
   are for a human, unless one coincides with a replayed_audio hit.
5. Alignment aid: opening_contact.jpg (one frame per second, labelled with the
   final time, the part and the words spoken in that second) and
   transition_strip.jpg (6 frames per second from transition-2 s to +3 s). The
   tool cannot judge narration/picture alignment; the sheets are for the reviewer.

Outputs go to --out (default FINAL's folder / "opening_review"):
OPENING_REVIEW.json, opening_contact.jpg, transition_strip.jpg.
Exit 0 when there are no failures, 3 when there are failures, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

FFMPEG_THREADS = 2
DEFAULT_WINDOW_NO_INTRO = 75.0
AFTER_TRANSITION = 15.0

# Audio replay
AUDIO_SR = 8000             # 4 kHz bandwidth is plenty to recognise the same recording
REPLAY_WIN = 0.4            # seconds per query window
REPLAY_HOP = 0.05
REPLAY_LOOKBACK = 10.0
REPLAY_MIN_LAG = 0.25       # below this, sustained vowels/tones can self-correlate
REPLAY_THR = 0.98           # applied at the native sample rate
REPLAY_COARSE_THR = 0.85    # candidate gate for the 8 kHz search (sub-sample lag loses a little)
REPLAY_SILENCE_DB = -42.0   # query windows quieter than this (dBFS RMS) are skipped
REPLAY_SHARP_GAP = 0.04     # peak must beat the best correlation 1.5-25 ms off its lag by this
#                             (a held vowel in a real replay measured gaps down to 0.066; a
#                             periodic tone ~0)

# Picture replay (96x54 gray)
PIC_W, PIC_H = 96, 54
PIC_MIN_RUN = 4
PIC_MIN_OFFSET = 2
PIC_LOOKBACK = 10.0
PIC_MOVE_THR = 2.0          # RMS level change vs previous frame for a frame to count as moving
PIC_MATCH_THR = 2.0         # RMS level difference for two frames to count as the same picture
PIC_MATCH_RATIO = 0.4       # match distance must also be well below the frame's own motion

# Frozen holds (192x108 gray)
FRZ_W, FRZ_H = 192, 108
# Calibrated 2026-10-12 on the baby-car final (2023-05-01_46Rh2_yk2kg_11004) and its fixed
# revision: a push on one photo measured mean 1.17-1.25 / frac <= 0.0042, a true freeze ~0.3 /
# ~0.000; live court footage 5th percentile mean 2.4 / frac 0.046 (median 4.9 / 0.136).
FRZ_GAP_S = 0.5             # compare frame i with i - 0.5 s
FRZ_MEAN_THR = 2.0          # mean abs residual after alignment (levels)
FRZ_FRAC_THR = 0.01         # fraction of pixels whose residual exceeds FRZ_PIX_THR
FRZ_PIX_THR = 10.0
FRZ_FILL_FRAMES = 3         # close single-frame dropouts in the static flags
FRZ_MERGE_GAP_S = 1.2       # rejoin a hold broken by a short overlay animation ...
FRZ_MERGE_MIN_S = 1.0       # ... between two stills each at least this long ...
FRZ_SAME_MEDIAN = 3.0       # ... whose pictures share their background (median level change)
FRZ_SPEECH_FRAC = 0.3       # a hold is "while speech plays" when words cover this share
FRZ_REPORT_MIN_S = 2.0      # stills at least this long are listed (not judged) in "stills"

SHEET_TILE_W, SHEET_TILE_H = 320, 180


# --------------------------------------------------------------------------------------------
# Decoding
# --------------------------------------------------------------------------------------------

def probe(path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,r_frame_rate,avg_frame_rate,width,height,sample_rate:format=duration",
         "-of", "json", path], capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps = 30.0
    if v:
        for key in ("r_frame_rate", "avg_frame_rate"):
            num, _, den = str(v.get(key, "0/1")).partition("/")
            try:
                f = float(num) / float(den or 1)
            except (ValueError, ZeroDivisionError):
                f = 0.0
            if 1.0 < f < 240.0:
                fps = f
                break
    return {"fps": fps, "duration": float(info.get("format", {}).get("duration") or 0.0),
            "has_video": v is not None, "has_audio": a is not None,
            "sample_rate": int(a.get("sample_rate") or 0) if a else 0,
            "width": int(v["width"]) if v else 0, "height": int(v["height"]) if v else 0}


def decode_audio(path: str, seconds: float, sr: int = 16000) -> np.ndarray:
    """Mono float32 PCM of [0, seconds) at `sr`."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(FFMPEG_THREADS),
           "-t", f"{seconds:.3f}", "-i", path, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(sr),
           "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def decode_frames(path: str, seconds: float, fps: float, keep: set[int]):
    """Stream [0, seconds) at 320x180 RGB once. Returns (pic 96x54 gray uint8 (N,H,W),
    frz 192x108 gray uint8 (N,H,W), {index: 320x180 RGB} for the indices in `keep`)."""
    import cv2
    w, h = SHEET_TILE_W, SHEET_TILE_H
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(FFMPEG_THREADS),
           "-filter_threads", "1", "-t", f"{seconds:.3f}", "-i", path, "-map", "0:v:0", "-an",
           "-vf", f"scale={w}:{h}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=w * h * 3 * 4)
    size = w * h * 3
    pics, frzs, kept = [], [], {}
    i = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            rgb = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            pics.append(cv2.resize(gray, (PIC_W, PIC_H), interpolation=cv2.INTER_AREA))
            frzs.append(cv2.resize(gray, (FRZ_W, FRZ_H), interpolation=cv2.INTER_AREA))
            if i in keep:
                kept[i] = rgb.copy()
            i += 1
    finally:
        proc.stdout.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        proc.wait()
    if proc.returncode not in (0, None) and not pics:
        raise RuntimeError(f"ffmpeg video decode failed: {err[-400:]}")
    if not pics:
        return np.zeros((0, PIC_H, PIC_W), np.uint8), np.zeros((0, FRZ_H, FRZ_W), np.uint8), kept
    return np.stack(pics), np.stack(frzs), kept


# --------------------------------------------------------------------------------------------
# 1. Replayed audio
# --------------------------------------------------------------------------------------------

def _fine_corr(xf: np.ndarray, fsr: int, t0: float, win: float, lag_s: float, search_s: float):
    """Best normalized correlation of xf[t0, t0+win) against xf shifted back by lag_s +- search_s,
    at the fine (native) rate. Returns (corr, lag in fine samples)."""
    q0, L = int(round(t0 * fsr)), int(round(win * fsr))
    lag0, s = int(round(lag_s * fsr)), int(math.ceil(search_s * fsr))
    if q0 + L > len(xf):
        return 0.0, lag0
    q = xf[q0:q0 + L]
    eq = float(q @ q)
    lo, hi = max(1, lag0 - s), min(q0, lag0 + s)
    if eq <= 0 or hi < lo:
        return 0.0, lag0
    seg = xf[q0 - hi:q0 - lo + L]                 # covers every candidate lag in [lo, hi]
    c = np.correlate(seg, q, mode="valid")[::-1]  # index m -> lag lo + m
    c2 = np.concatenate([[0.0], np.cumsum(seg * seg)])
    e = (c2[L:] - c2[:-L])[::-1]
    ncc = c / np.sqrt(eq * np.maximum(e, 1e-20))
    m = int(np.argmax(ncc))
    return float(ncc[m]), lo + m


def _neighbour_corr(x: np.ndarray, q0: int, L: int, lag: int, side: int, inner: int) -> float:
    """Best normalized correlation of x[q0, q0+L) at lags within +-side of `lag` but more than
    `inner` away from it. A periodic tone matches one period over (~1.0); a replayed
    recording matches only at its own lag."""
    a = q0 - lag - side
    b = q0 - lag + side + L
    if a < 0:
        a = 0
    if b > q0 + L:
        b = q0 + L
    seg = x[a:b]
    if len(seg) < L + 1:
        return 0.0
    q = x[q0:q0 + L]
    c = np.correlate(seg, q, mode="valid")            # offset m -> segment start a + m
    c2 = np.concatenate([[0.0], np.cumsum(seg * seg)])
    e = c2[L:] - c2[:-L]
    ncc = c / np.sqrt(float(q @ q) * np.maximum(e, 1e-20))
    starts = a + np.arange(len(ncc))
    far = np.abs(starts - (q0 - lag)) > inner
    return float(ncc[far].max()) if far.any() else 0.0


def find_audio_replays(x: np.ndarray, sr: int, *, win: float = REPLAY_WIN, hop: float = REPLAY_HOP,
                       lookback: float = REPLAY_LOOKBACK, min_lag: float = REPLAY_MIN_LAG,
                       thr: float = REPLAY_THR, silence_db: float = REPLAY_SILENCE_DB,
                       sharp_gap: float = REPLAY_SHARP_GAP, fine: np.ndarray | None = None,
                       fine_sr: int | None = None, coarse_thr: float = REPLAY_COARSE_THR,
                       debug: list | None = None) -> list[dict]:
    """Stretches of `x` that replay an earlier stretch of the same samples.

    Each non-silent query window is cross-correlated (normalized, FFT) against every
    position from `lookback` s to `min_lag` s before it. A hit needs correlation >= thr
    and a sharp peak (periodic tones correlate at many lags; a replay at one). Hits at
    the same lag on consecutive windows merge into one event, whose extent is then
    refined with 0.1 s windows at that lag.

    With `fine` (the same audio at its native rate `fine_sr`), the search runs on `x`
    with the looser `coarse_thr` and every candidate is re-measured on `fine` around
    the coarse lag; `thr` then applies to that fine correlation. This matters: a replay
    offset of 19 frames is 30400 samples at 48 kHz but 5066.67 at 8 kHz, and the
    third-of-a-sample misalignment alone pulls a true replay from 0.9997 to ~0.97.
    """
    x = np.asarray(x, dtype=np.float64)
    use_fine = fine is not None and fine_sr
    if use_fine:
        fine = np.asarray(fine, dtype=np.float64)
    gate = coarse_thr if use_fine else thr
    n = len(x)
    L, H = int(round(win * sr)), max(1, int(round(hop * sr)))
    B, m0 = int(round(lookback * sr)), int(round(min_lag * sr))
    side = int(round(0.025 * sr))
    if n < L + m0 + 1:
        return []
    c2 = np.concatenate([[0.0], np.cumsum(x * x)])
    hits = []
    for q0 in range(m0, n - L + 1, H):
        eq = c2[q0 + L] - c2[q0]
        if eq <= 0 or 10 * math.log10(eq / L + 1e-20) < silence_db:
            continue
        r0 = max(0, q0 - B)
        r1 = q0 - m0 + L                       # candidate starts k in [r0, q0 - m0]
        if r1 - r0 < L:
            continue
        ref = x[r0:r1]
        q = x[q0:q0 + L]
        nfft = 1 << int(math.ceil(math.log2(len(ref) + L)))
        corr = np.fft.irfft(np.fft.rfft(ref, nfft) * np.conj(np.fft.rfft(q, nfft)), nfft)[:len(ref) - L + 1]
        er = c2[r0 + L:r1 + 1] - c2[r0:r1 - L + 1]
        ncc = corr / (np.sqrt(eq * np.maximum(er, 1e-20)) + 1e-12)
        # ignore reference windows far quieter than the query (no real match there)
        ncc[er < eq * 0.05] = 0.0
        k = int(np.argmax(ncc))
        best = float(ncc[k])
        lag_s = (q0 - (r0 + k)) / sr
        fine_c = None
        if use_fine and best >= gate:
            fine_c, _fl = _fine_corr(fine, fine_sr, q0 / sr, win, lag_s, 2.0 / sr)
        if debug is not None:
            debug.append((q0 / sr, best, lag_s, -1.0 if fine_c is None else fine_c))
        if best < gate:
            continue
        if best - _neighbour_corr(x, q0, L, q0 - (r0 + k), side, max(1, int(0.0015 * sr))) < sharp_gap:
            continue
        if use_fine:
            if fine_c < thr:
                continue
            best = fine_c
        hits.append({"q0": q0, "lag": q0 - (r0 + k), "corr": best})

    # merge consecutive hits at a consistent lag
    events: list[dict] = []
    tol = max(2, int(0.003 * sr))
    for h in hits:
        if events and abs(h["lag"] - events[-1]["lag"]) <= tol and h["q0"] - events[-1]["q_last"] <= 2 * H:
            e = events[-1]
            e["q_last"] = h["q0"]
            e["n"] += 1
            e["corr"] = max(e["corr"], h["corr"])
        else:
            events.append({"q_first": h["q0"], "q_last": h["q0"], "lag": h["lag"], "n": 1, "corr": h["corr"]})

    out = []
    for e in events:
        if use_fine:
            # exact lag and extent at the native rate
            _c, flag = _fine_corr(fine, fine_sr, e["q_first"] / sr, win, e["lag"] / sr, 2.0 / sr)
            fc2 = np.concatenate([[0.0], np.cumsum(fine * fine)])
            a = int(round(e["q_first"] / sr * fine_sr))
            b = int(round((e["q_last"] + L) / sr * fine_sr))
            a, b = _refine_replay(fine, fc2, fine_sr, flag, a, b)
            rs, lag = fine_sr, flag
        else:
            lag, rs = e["lag"], sr
            a, b = _refine_replay(x, c2, sr, lag, e["q_first"], e["q_last"] + L)
        out.append({"start": a / rs, "end": b / rs, "source_start": (a - lag) / rs, "source_end": (b - lag) / rs,
                    "lag_s": lag / rs, "corr": round(e["corr"], 4), "windows": e["n"]})
    return out


def _refine_replay(x, c2, sr, lag, a, b, step_s=0.01, win_s=0.1, thr=0.95):
    """Grow [a, b) outward while 0.1 s windows still match x shifted by `lag`."""
    step, w = int(step_s * sr), int(win_s * sr)

    def match(t0):
        if t0 - lag < 0 or t0 + w > len(x):
            return False
        p, q = x[t0:t0 + w], x[t0 - lag:t0 - lag + w]
        ep, eq = float(p @ p), float(q @ q)
        if ep < 1e-9 or eq < 1e-9:
            return False
        return float(p @ q) / math.sqrt(ep * eq) >= thr

    while a - step >= lag and match(a - step):
        a -= step
    while b + step <= len(x) and match(b + step - w):
        b += step
    return a, b


# --------------------------------------------------------------------------------------------
# 2. Picture replays / backward jumps
# --------------------------------------------------------------------------------------------

def frame_motion(frames: np.ndarray) -> np.ndarray:
    """RMS level change of each frame against the previous one (frame 0 -> 0)."""
    f = frames.reshape(len(frames), -1).astype(np.float32)
    m = np.zeros(len(frames), np.float32)
    if len(frames) > 1:
        m[1:] = np.sqrt(np.mean((f[1:] - f[:-1]) ** 2, axis=1))
    return m


def find_picture_replays(frames: np.ndarray, fps: float, *, min_run: int = PIC_MIN_RUN,
                         min_offset: int = PIC_MIN_OFFSET, lookback: float = PIC_LOOKBACK,
                         move_thr: float = PIC_MOVE_THR, match_thr: float = PIC_MATCH_THR,
                         match_ratio: float = PIC_MATCH_RATIO) -> list[dict]:
    """Runs of >= min_run consecutive moving frames that equal an earlier run at a fixed offset."""
    n = len(frames)
    if n < min_run + min_offset:
        return []
    F = frames.reshape(n, -1).astype(np.float64) - 128.0
    P = F.shape[1]
    sq = np.einsum("ij,ij->i", F, F)
    mot = frame_motion(frames).astype(np.float64)
    maxd = max(min_offset, int(round(lookback * fps)))
    good = np.zeros((n, maxd + 1), bool)          # good[i, d]: frame i is moving and equals frame i-d
    dist_at = np.full((n, maxd + 1), np.inf, np.float32)
    block = 256
    for r0 in range(0, n, block):
        r1 = min(n, r0 + block)
        c0 = max(0, r0 - maxd)
        G = F[r0:r1] @ F[c0:r1].T
        D = np.sqrt(np.maximum(sq[r0:r1, None] + sq[None, c0:r1] - 2 * G, 0) / P)
        for i in range(r0, r1):
            if mot[i] < move_thr:
                continue
            for d in range(min_offset, min(maxd, i) + 1):
                v = D[i - r0, i - d - c0]
                dist_at[i, d] = v
                if v <= match_thr and v <= match_ratio * mot[i]:
                    good[i, d] = True
    runs = []
    for d in range(min_offset, maxd + 1):
        col = good[:, d]
        if not col.any():
            continue
        i = 0
        while i < n:
            if not col[i]:
                i += 1
                continue
            j = i
            while j + 1 < n and col[j + 1]:
                j += 1
            if j - i + 1 >= min_run:
                runs.append((i, j, d))
            i = j + 1
    # keep the longest run among overlapping ones
    runs.sort(key=lambda r: (-(r[1] - r[0]), r[0]))
    chosen: list[tuple[int, int, int]] = []
    for r in runs:
        if all(r[1] < c[0] or r[0] > c[1] for c in chosen):
            chosen.append(r)
    chosen.sort()

    def same(a, b):
        return math.sqrt(max(0.0, (sq[a] + sq[b] - 2 * float(F[a] @ F[b])) / P)) <= match_thr

    out = []
    for i, j, d in chosen:
        seg = dist_at[i:j + 1, d]
        # The moving frames prove the replay; still frames next to them that also match at
        # this offset belong to it (a held card before its dissolve). A replay of offset d
        # repeats at most d frames per jump, which bounds the growth over a static hold.
        a, b = i, j
        while a - 1 - d >= 0 and (b - a + 1) < d and same(a - 1, a - 1 - d):
            a -= 1
        while b + 1 < n and (b - a + 1) < d and same(b + 1, b + 1 - d):
            b += 1
        out.append({"start": a / fps, "end": (b + 1) / fps, "source_start": (a - d) / fps,
                    "source_end": (b + 1 - d) / fps, "offset_frames": int(d), "jump_back_s": round(d / fps, 3),
                    "frames": int(b - a + 1), "moving_frames": int(j - i + 1),
                    "mean_match_rms": round(float(np.mean(seg)), 3),
                    "mean_motion_rms": round(float(np.mean(mot[i:j + 1])), 3)})
    return out


# --------------------------------------------------------------------------------------------
# 3. Frozen / lingering stills
# --------------------------------------------------------------------------------------------

def _interior(a: np.ndarray, frac: float = 0.1) -> np.ndarray:
    h, w = a.shape[:2]
    dy, dx = int(h * frac), int(w * frac)
    return a[dy:h - dy, dx:w - dx]


def still_residual(cur: np.ndarray, prev: np.ndarray) -> tuple[float, float, bool]:
    """(mean residual, fraction of pixels over FRZ_PIX_THR, aligned?) of `prev` against `cur`
    after the best global affine warp of `prev` onto `cur`. A frozen frame or one photo
    under a push/pan leaves ~0; footage with its own motion does not."""
    import cv2
    a = cv2.GaussianBlur(cur.astype(np.float32), (3, 3), 0)
    b = cv2.GaussianBlur(prev.astype(np.float32), (3, 3), 0)
    d = np.abs(_interior(a) - _interior(b))
    raw_mean, raw_frac = float(d.mean()), float((d > FRZ_PIX_THR).mean())
    if raw_mean < 0.6 and raw_frac < 0.001:
        return raw_mean, raw_frac, False
    if raw_mean > 40.0 or float(a.std()) < 2.0:      # a cut, or a flat picture ECC cannot lock on
        return raw_mean, raw_frac, False
    best = (raw_mean, raw_frac, False)
    try:
        (dx, dy), _resp = cv2.phaseCorrelate(a.astype(np.float64), b.astype(np.float64))
    except cv2.error:
        dx = dy = 0.0
    h, w = a.shape
    for init in ((dx, dy), (0.0, 0.0)):
        warp = np.array([[1, 0, init[0]], [0, 1, init[1]]], np.float32)
        try:
            _cc, warp = cv2.findTransformECC(a, b, warp, cv2.MOTION_AFFINE,
                                             (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5),
                                             None, 1)
        except cv2.error:
            continue
        al = cv2.warpAffine(b, warp, (w, h), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
                            borderMode=cv2.BORDER_REPLICATE)
        dd = np.abs(_interior(a, 0.12) - _interior(al, 0.12))
        m, fr = float(dd.mean()), float((dd > FRZ_PIX_THR).mean())
        if m < best[0]:
            best = (m, fr, True)
        if m < FRZ_MEAN_THR and fr < FRZ_FRAC_THR:
            break
    return best


def still_series(frames: np.ndarray, fps: float, gap_s: float = FRZ_GAP_S):
    """Per-frame (mean residual, frac, static flag) of frame i against frame i - gap."""
    n = len(frames)
    k = max(1, int(round(gap_s * fps)))
    mean = np.full(n, np.nan, np.float32)
    frac = np.full(n, np.nan, np.float32)
    static = np.zeros(n, bool)
    for i in range(k, n):
        m, fr, _ = still_residual(frames[i], frames[i - k])
        mean[i], frac[i] = m, fr
        static[i] = m < FRZ_MEAN_THR and fr < FRZ_FRAC_THR
    return mean, frac, static, k


def _same_background(a: np.ndarray, b: np.ndarray) -> bool:
    d = np.abs(_interior(a.astype(np.float32)) - _interior(b.astype(np.float32)))
    return float(np.median(d)) < FRZ_SAME_MEDIAN


def _runs(flags: np.ndarray) -> list[list[int]]:
    out, i, n = [], 0, len(flags)
    while i < n:
        if not flags[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flags[j + 1]:
            j += 1
        out.append([i, j])
        i = j + 1
    return out


def find_frozen_holds(frames: np.ndarray, fps: float, *, speech: list[tuple[float, float]] | None = None,
                      freeze_limit: float = 6.0, gap_s: float = FRZ_GAP_S, series=None,
                      min_report: float | None = None) -> list[dict]:
    """Stills longer than freeze_limit (or than `min_report` when given, for listing).
    `speech` is a list of (start, end) seconds; a hold counts as "while speech plays" when
    speech covers FRZ_SPEECH_FRAC of it (always true when speech is None)."""
    n = len(frames)
    if n == 0:
        return []
    mean, frac, static, k = series if series is not None else still_series(frames, fps, gap_s)
    flags = static.copy()
    for a, b in _runs(~flags):                 # close short dropouts inside a still
        if a > 0 and b < n - 1 and b - a + 1 <= FRZ_FILL_FRAMES:
            flags[a:b + 1] = True
    # a static flag at i says frames i-k..i are one picture: hold = [first - k, last]
    runs = [[max(0, a - k), b] for a, b in _runs(flags)]
    merged: list[list[int]] = []
    long_enough = FRZ_MERGE_MIN_S * fps
    for r in runs:
        if merged and r[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], r[1])
        elif merged and r[0] - merged[-1][1] <= FRZ_MERGE_GAP_S * fps + 1 and \
                merged[-1][1] - merged[-1][0] >= long_enough and r[1] - r[0] >= long_enough and \
                _same_background(frames[merged[-1][1]], frames[min(n - 1, r[0] + k)]):
            merged[-1][1] = max(merged[-1][1], r[1])
        else:
            merged.append(list(r))
    limit = freeze_limit if min_report is None else min(min_report, freeze_limit)
    out = []
    for a, b in merged:
        t0, t1 = a / fps, (b + 1) / fps
        dur = t1 - t0
        if dur <= limit:
            continue
        cover = 1.0 if speech is None else _covered(speech, t0, t1) / dur
        out.append({"start": round(t0, 3), "end": round(t1, 3), "duration": round(dur, 3),
                    "speech_share": round(cover, 2), "with_speech": cover >= FRZ_SPEECH_FRAC,
                    "style": "still with push/pan" if _push_like(frames, min(a + k, b), b) else "frozen frame",
                    "mean_residual": round(float(np.nanmean(mean[a + k:b + 1])), 3) if b + 1 > a + k else None})
    return out


def _push_like(frames, a, b) -> bool:
    """True when the hold's end differs from its start by more than compression noise
    (a slow push/pan), false for a true freeze."""
    d = np.abs(_interior(frames[a].astype(np.float32)) - _interior(frames[b].astype(np.float32)))
    return float(d.mean()) > 2.0


def _covered(intervals, t0, t1) -> float:
    tot = 0.0
    for s, e in intervals:
        tot += max(0.0, min(e, t1) - max(s, t0))
    return tot


# --------------------------------------------------------------------------------------------
# 4. Transcript + repeated words
# --------------------------------------------------------------------------------------------

def transcribe(pcm16k: np.ndarray, model_name: str = "small", threads: int = 4) -> tuple[list[dict], str]:
    from faster_whisper import WhisperModel
    device, ctype = "cpu", "int8"
    try:
        model = WhisperModel(model_name, device=device, compute_type=ctype, cpu_threads=threads,
                             local_files_only=True)
    except Exception:                                   # noqa: BLE001 - not cached: online load
        model = WhisperModel(model_name, device=device, compute_type=ctype, cpu_threads=threads)
    # Greedy-temperature only (no sampling fallback). Word times are still approximate and can
    # move between runs where the audio repeats itself: on 2023-09-21 5010 (2026-10-12) two runs
    # put "do" at 26.46 and 27.10 s right after the replayed "Defense". Read them as labels.
    segs, _info = model.transcribe(pcm16k, language="en", word_timestamps=True, beam_size=5, temperature=0.0,
                                   condition_on_previous_text=False, vad_filter=False)
    words = []
    for s in segs:
        for w in (s.words or []):
            words.append({"w": w.word.strip(), "s": round(float(w.start), 3), "e": round(float(w.end), 3),
                          "p": round(float(w.probability), 3)})
    return words, f"faster-whisper {model_name} {device}/{ctype}"


_SPLIT = {"alright": ["all", "right"], "allright": ["all", "right"], "gonna": ["gonna"]}


def _tokens(words: list[dict]) -> list[dict]:
    toks = []
    for w in words:
        t = re.sub(r"[^a-z0-9' ]+", " ", w["w"].lower()).strip()
        for i, part in enumerate(t.split()):
            subs = _SPLIT.get(part, [part])
            for sub in subs:
                toks.append({"t": sub.strip("'"), "s": w["s"], "e": w["e"]})
    return [t for t in toks if t["t"]]


def find_repeated_words(words: list[dict], *, within: float = 3.0, max_n: int = 3) -> list[dict]:
    """Immediate repeats of 1..max_n word sequences whose second copy starts within `within`
    seconds of the first."""
    toks = _tokens(words)
    out, covered_until = [], -1
    p = 0
    while p < len(toks):
        found = None
        for n in range(max_n, 0, -1):
            if p + 2 * n > len(toks):
                continue
            a = [t["t"] for t in toks[p:p + n]]
            b = [t["t"] for t in toks[p + n:p + 2 * n]]
            if a == b and toks[p + n]["s"] - toks[p]["s"] <= within:
                found = n
                break
        if found and p > covered_until:
            n = found
            out.append({"phrase": " ".join(t["t"] for t in toks[p:p + n]), "n": n,
                        "first": [toks[p]["s"], toks[p + n - 1]["e"]],
                        "second": [toks[p + n]["s"], toks[p + 2 * n - 1]["e"]]})
            covered_until = p + 2 * n - 1
            p += n
        else:
            p += 1
    return out


def speech_intervals(words: list[dict], join: float = 0.35) -> list[tuple[float, float]]:
    iv: list[list[float]] = []
    for w in sorted(words, key=lambda w: w["s"]):
        if iv and w["s"] - iv[-1][1] <= join:
            iv[-1][1] = max(iv[-1][1], w["e"])
        else:
            iv.append([w["s"], w["e"]])
    return [(a, b) for a, b in iv]


def loud_intervals(pcm: np.ndarray, sr: int, thr_db: float = -35.0, hop: float = 0.05) -> list[tuple[float, float]]:
    """Fallback 'speech' when there is no transcript: stretches louder than thr_db."""
    h = int(hop * sr)
    iv: list[list[float]] = []
    for i in range(0, max(0, len(pcm) - h), h):
        seg = pcm[i:i + h]
        db = 10 * math.log10(float(np.mean(seg.astype(np.float64) ** 2)) + 1e-20)
        if db >= thr_db:
            t = i / sr
            if iv and t - iv[-1][1] <= 0.3:
                iv[-1][1] = t + hop
            else:
                iv.append([t, t + hop])
    return [(a, b) for a, b in iv]


# --------------------------------------------------------------------------------------------
# 5. Contact sheet + transition strip
# --------------------------------------------------------------------------------------------

def _font(size: int):
    from PIL import ImageFont
    for name in ("arialbd.ttf", "arial.ttf", "segoeui.ttf"):
        for base in (os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), ""):
            try:
                return ImageFont.truetype(os.path.join(base, name) if base else name, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap(draw, text: str, font, width: int, max_lines: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and " ".join(lines) != " ".join(text.split()):
        lines[-1] = lines[-1].rstrip(".,") + " ..."
    return lines


def _part_at(parts: list[dict], t: float) -> str:
    for p in parts:
        if p["out_in"] <= t < p["out_out"]:
            return p["id"]
    return ""


def _words_between(words, a, b) -> str:
    return " ".join(w["w"] for w in words if a <= (w["s"] + w["e"]) / 2 < b)


def _tags_at(findings, a, b) -> list[tuple[str, tuple[int, int, int]]]:
    colors = {"replayed_audio": (230, 40, 40), "picture_replay": (230, 40, 200), "frozen_hold": (255, 150, 0),
              "repeated_words": (240, 220, 0)}
    tags = []
    for f in findings:
        if f["kind"] in colors and f["start"] < b and f["end"] > a:
            label = {"replayed_audio": "AUDIO REPLAY", "picture_replay": "PICTURE REPLAY",
                     "frozen_hold": "FROZEN" if f["severity"] == "fail" else "STILL (ok)",
                     "repeated_words": "REPEAT"}[f["kind"]]
            if (label, colors[f["kind"]]) not in tags:
                tags.append((label, colors[f["kind"]]))
    return tags


def _tile(rgb, top: str, body: str, tags, mark: str | None, body_lines: int, tw: int, th: int):
    from PIL import Image, ImageDraw
    f_top, f_body, f_tag = _font(16), _font(14), _font(12)
    band = 8 + body_lines * 17
    tile = Image.new("RGB", (tw, th + band), (18, 18, 18))
    if rgb is not None:
        im = Image.fromarray(rgb)
        if im.size != (tw, th):
            im = im.resize((tw, th))
        tile.paste(im, (0, 0))
    d = ImageDraw.Draw(tile)
    tw_top = d.textlength(top, font=f_top)
    d.rectangle([0, 0, tw_top + 10, 22], fill=(0, 0, 0))
    d.text((5, 2), top, fill=(255, 255, 255), font=f_top)
    y = 26
    for label, col in tags:
        wl = d.textlength(label, font=f_tag)
        d.rectangle([4, y, wl + 12, y + 16], fill=col)
        d.text((8, y + 1), label, fill=(0, 0, 0), font=f_tag)
        y += 19
    for li, line in enumerate(_wrap(d, body or "-", f_body, tw - 10, body_lines)):
        d.text((5, th + 4 + li * 17), line, fill=(235, 235, 235) if body else (120, 120, 120), font=f_body)
    if mark:
        d.rectangle([0, 0, tw - 1, th + band - 1], outline=(255, 30, 30), width=4)
        wm = d.textlength(mark, font=f_top)
        d.rectangle([tw - wm - 14, th - 26, tw - 4, th - 4], fill=(255, 30, 30))
        d.text((tw - wm - 9, th - 25), mark, fill=(255, 255, 255), font=f_top)
    return tile


def _grid(tiles, cols: int, title: str, path: Path):
    from PIL import Image, ImageDraw
    if not tiles:
        return
    tw, th = tiles[0].size
    rows = math.ceil(len(tiles) / cols)
    gap, head = 4, 34
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, head + rows * th + (rows + 1) * gap), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    d.text((8, 7), title, fill=(255, 255, 255), font=_font(18))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        sheet.paste(t, (gap + c * (tw + gap), head + gap + r * (th + gap)))
    sheet.save(path, quality=85)


def contact_indices(window: float, fps: float, n_frames: int) -> list[tuple[int, int]]:
    """(second, frame index) for one frame per second, taken mid-second."""
    out = []
    for s in range(int(math.ceil(window))):
        t = min(s + 0.5, window - 1.0 / fps)
        out.append((s, min(n_frames - 1 if n_frames else 0, max(0, int(round(t * fps))))))
    return out


def strip_indices(transition: float, fps: float, window: float) -> list[tuple[float, int]]:
    out = []
    for k in range(30):
        t = transition - 2.0 + k / 6.0
        if 0 <= t < window:
            out.append((t, int(round(t * fps))))
    return out


def write_contact_sheet(path: Path, kept, window, fps, words, parts, transition, findings, name: str):
    tiles = []
    for s, idx in contact_indices(window, fps, 10 ** 9):
        a, b = float(s), float(s + 1)
        part = _part_at(parts, s + 0.5)
        top = f"{s + 0.5:.1f}s" + (f"  {part}" if part else "")
        mark = None
        if transition is not None and a <= transition < b:
            mark = f"COURT @ {transition:.2f}"
        tiles.append(_tile(kept.get(idx), top, _words_between(words, a, b), _tags_at(findings, a, b), mark,
                           3, SHEET_TILE_W, SHEET_TILE_H))
    tr = f"intro->court at {transition:.2f}s (red frame)" if transition is not None else "no intro part found"
    _grid(tiles, 6, f"{name} - opening 0-{window:.1f}s, frame at mid-second, words spoken in that second; {tr}",
          path)


def write_transition_strip(path: Path, kept, window, fps, words, parts, transition, findings, name: str):
    tiles = []
    marked = False
    for t, idx in strip_indices(transition, fps, window):
        part = _part_at(parts, t)
        top = f"{t:.2f}s  f{idx}" + (f"  {part}" if part else "")
        cur = " ".join(w["w"] for w in words if w["s"] - 0.04 <= t < w["e"] + 0.04)
        mark = None
        if not marked and t >= transition - 1e-6:
            mark, marked = "COURT", True
        tiles.append(_tile(kept.get(idx), top, cur, _tags_at(findings, t, t + 1.0 / 6.0), mark, 1,
                           SHEET_TILE_W, SHEET_TILE_H))
    _grid(tiles, 6, f"{name} - transition strip {transition - 2:.2f}-{transition + 3:.2f}s at 6 fps "
                    f"(one row per second; red = first frame at/after intro->court {transition:.2f}s)", path)


# --------------------------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------------------------

def load_timeline(path: str | None) -> dict | None:
    if not path or not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def parse_allow(specs: list[str]) -> list[tuple[float, float]]:
    out = []
    for s in specs or []:
        m = re.fullmatch(r"\s*([0-9.]+)\s*-\s*([0-9.]+)\s*", s)
        if not m:
            raise ValueError(f"--allow-freeze wants A-B in seconds, got {s!r}")
        a, b = float(m.group(1)), float(m.group(2))
        out.append((min(a, b), max(a, b)))
    return out


def review(final: str, timeline_path: str | None = None, out_dir: str | None = None, freeze_limit: float = 6.0,
           allow_freeze: list[tuple[float, float]] | None = None, transition_override: float | None = None,
           whisper_model: str = "small", whisper_threads: int = 4, transcribe_on: bool = True,
           debug: bool = False) -> dict:
    t_start = time.time()
    final = str(Path(final))
    info = probe(final)
    fps = info["fps"]
    tl_default = final + ".timeline.json"
    tl_path = timeline_path or (tl_default if os.path.isfile(tl_default) else None)
    tl = load_timeline(tl_path)
    notes = []
    if timeline_path and tl is None:
        notes.append(f"timeline not found: {timeline_path}")
    if tl is not None and tl.get("final") and os.path.normcase(os.path.abspath(tl["final"])) != \
            os.path.normcase(os.path.abspath(final)):
        notes.append("timeline was written for a different file (" + str(tl.get("final")) +
                     "); part labels after the transition may be offset")
    parts = []
    for p in (tl or {}).get("parts", []):
        try:
            parts.append({"id": p.get("id"), "kind": p.get("kind"), "out_in": float(p["out_in"]),
                          "out_out": float(p["out_out"]), "file_in": p.get("file_in"), "file_out": p.get("file_out")})
        except (KeyError, TypeError, ValueError):
            continue
    intro = next((p for p in parts if p["id"] == "intro"), None)
    if transition_override is not None:
        transition = float(transition_override)
        tsrc = "--transition"
    elif intro is not None:
        transition = intro["out_out"]
        tsrc = "timeline intro out_out"
    else:
        transition = None
        tsrc = "none"
        notes.append("no intro part in the timeline (or no timeline): reviewed the first "
                     f"{DEFAULT_WINDOW_NO_INTRO:.0f} s and no transition strip")
    window = (transition + AFTER_TRANSITION) if transition is not None else DEFAULT_WINDOW_NO_INTRO
    if info["duration"] > 0:
        window = min(window, info["duration"])

    out = Path(out_dir) if out_dir else Path(final).parent / "opening_review"
    out.mkdir(parents=True, exist_ok=True)

    timings = {}
    # ---- audio
    t0 = time.time()
    native_sr = info["sample_rate"] or 48000
    if info["has_audio"]:
        pcm16 = decode_audio(final, window, 16000)
        x8 = decode_audio(final, window, AUDIO_SR)
        xn = decode_audio(final, window, native_sr)
    else:
        pcm16 = x8 = xn = np.zeros(0, np.float32)
    timings["audio_decode_s"] = round(time.time() - t0, 2)
    t0 = time.time()
    dbg_audio = [] if debug else None
    replays = find_audio_replays(x8, AUDIO_SR, fine=xn, fine_sr=native_sr, debug=dbg_audio) if len(x8) else []
    del xn
    timings["audio_replay_s"] = round(time.time() - t0, 2)

    # ---- transcript
    words, asr = [], None
    if transcribe_on and len(pcm16):
        t0 = time.time()
        try:
            words, asr = transcribe(pcm16, whisper_model, whisper_threads)
        except Exception as exc:                        # noqa: BLE001 - review continues without words
            notes.append(f"transcription failed: {str(exc)[:200]}")
        timings["transcribe_s"] = round(time.time() - t0, 2)
    del pcm16

    # ---- video
    t0 = time.time()
    keep = {idx for _s, idx in contact_indices(window, fps, 10 ** 9)}
    if transition is not None:
        keep |= {idx for _t, idx in strip_indices(transition, fps, window)}
    pic, frz, kept = decode_frames(final, window, fps, keep)
    timings["video_decode_s"] = round(time.time() - t0, 2)
    t0 = time.time()
    pic_replays = find_picture_replays(pic, fps)
    timings["picture_replay_s"] = round(time.time() - t0, 2)
    t0 = time.time()
    series = still_series(frz, fps)
    speech = speech_intervals(words) if words else (loud_intervals(x8, AUDIO_SR) if len(x8) else [])
    stills = find_frozen_holds(frz, fps, speech=speech, freeze_limit=freeze_limit, series=series,
                               min_report=FRZ_REPORT_MIN_S)
    holds = [h for h in stills if h["duration"] > freeze_limit]
    timings["freeze_s"] = round(time.time() - t0, 2)

    # ---- findings
    findings = []
    for r in replays:
        # Always a failure. Whisper tends to drop the second copy of replayed speech (2023-09-21
        # 5010: one "Defense," for two), so a missing word is no proof of a music/effect loop;
        # the note only tells the listener what to check.
        spoken = not words or any(w["s"] < r["end"] + 0.5 and w["e"] > r["start"] - 0.5 for w in words)
        findings.append({"kind": "replayed_audio", "severity": "fail",
                         "start": round(r["start"], 3), "end": round(r["end"], 3),
                         "detail": f"audio {r['start']:.2f}-{r['end']:.2f}s replays {r['source_start']:.2f}-"
                                   f"{r['source_end']:.2f}s (lag {r['lag_s']:.3f}s = {r['lag_s'] * fps:.1f} frames, "
                                   f"corr {r['corr']:.4f})" +
                                   ("" if spoken else " - no transcript words near it: listen for a looped music bed "
                                                      "or effect before calling it intended"),
                         **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()
                            if k not in ("start", "end")}})
    for r in pic_replays:
        findings.append({"kind": "picture_replay", "severity": "fail", "start": round(r["start"], 3),
                         "end": round(r["end"], 3),
                         "detail": f"picture {r['start']:.2f}-{r['end']:.2f}s repeats {r['source_start']:.2f}-"
                                   f"{r['source_end']:.2f}s (jumps back {r['offset_frames']} frames, "
                                   f"{r['frames']} frames repeat, {r['moving_frames']} of them moving)",
                         **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()
                            if k not in ("start", "end")}})
    for h in holds:
        allowed = any(a - 0.5 <= h["start"] and h["end"] <= b + 0.5 for a, b in (allow_freeze or []))
        if allowed:
            sev = "allowed"
        elif h["with_speech"]:
            sev = "fail"
        else:
            sev = "warn"
        why = {"fail": f"over the {freeze_limit:.1f}s limit while speech plays",
               "warn": f"over the {freeze_limit:.1f}s limit but little speech plays",
               "allowed": "covered by --allow-freeze"}[sev]
        findings.append({"kind": "frozen_hold", "severity": sev, "start": h["start"], "end": h["end"],
                         "detail": f"{h['style']} {h['start']:.2f}-{h['end']:.2f}s ({h['duration']:.1f}s, speech "
                                   f"{h['speech_share']:.0%}): {why}",
                         **{k: v for k, v in h.items() if k not in ("start", "end")}})
    for rep in find_repeated_words(words):
        a, b = rep["first"][0], rep["second"][1]
        hit = any(r["start"] - 0.3 <= rep["second"][1] and rep["second"][0] <= r["end"] + 0.3 for r in replays)
        straddle = transition is not None and rep["first"][0] < transition + 0.3 and rep["second"][1] > transition - 0.3
        detail = f"\"{rep['phrase']}\" x2 at {rep['first'][0]:.2f} and {rep['second'][0]:.2f}s"
        if straddle:
            detail += " - straddles the intro->court boundary"
        if hit:
            detail += " - coincides with replayed audio"
        findings.append({"kind": "repeated_words", "severity": "fail" if hit else "warn", "start": round(a, 3),
                         "end": round(b, 3), "detail": detail, "phrase": rep["phrase"], "first": rep["first"],
                         "second": rep["second"], "straddles_transition": bool(straddle),
                         "coincides_with_replay": bool(hit)})
    findings.sort(key=lambda f: (f["start"], f["kind"]))
    # repeated_words is "fail" only when it coincides with a replay, which already fails
    failures = [f for f in findings if f["severity"] == "fail"]

    # ---- sheets
    name = Path(final).stem
    contact = out / "opening_contact.jpg"
    strip = out / "transition_strip.jpg"
    t0 = time.time()
    write_contact_sheet(contact, kept, window, fps, words, parts, transition, findings, name)
    if transition is not None:
        write_transition_strip(strip, kept, window, fps, words, parts, transition, findings, name)
    elif strip.exists():
        strip.unlink()
    timings["sheets_s"] = round(time.time() - t0, 2)
    timings["total_s"] = round(time.time() - t_start, 2)

    report = {
        "final": final, "timeline": tl_path, "made": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fps": fps, "window": [0.0, round(window, 3)], "transition": transition, "transition_source": tsrc,
        "parts_in_window": [p for p in parts if p["out_in"] < window],
        "freeze_limit": freeze_limit, "allow_freeze": [list(a) for a in (allow_freeze or [])],
        "pass": not failures, "failures": len(failures),
        "warnings": sum(1 for f in findings if f["severity"] == "warn"),
        "findings": findings,
        "stills": [{k: v for k, v in s.items()} for s in stills],   # every still >= 2 s, for the reviewer
        "notes": notes, "asr": asr, "transcript": words,
        "outputs": {"json": str(out / "OPENING_REVIEW.json"), "contact_sheet": str(contact),
                    "transition_strip": str(strip) if transition is not None else None},
        "frames_decoded": int(len(pic)), "timings": timings,
        "params": {"replay": {"sr": AUDIO_SR, "win": REPLAY_WIN, "hop": REPLAY_HOP, "lookback": REPLAY_LOOKBACK,
                              "min_lag": REPLAY_MIN_LAG, "thr": REPLAY_THR},
                   "picture": {"size": [PIC_W, PIC_H], "min_run": PIC_MIN_RUN, "min_offset": PIC_MIN_OFFSET,
                               "move_thr": PIC_MOVE_THR, "match_thr": PIC_MATCH_THR},
                   "freeze": {"size": [FRZ_W, FRZ_H], "gap_s": FRZ_GAP_S, "mean_thr": FRZ_MEAN_THR,
                              "frac_thr": FRZ_FRAC_THR}},
    }
    with open(out / "OPENING_REVIEW.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if debug:
        mean, frac, static, _k = series
        np.savez_compressed(out / "debug_series.npz", motion=frame_motion(pic), still_mean=mean, still_frac=frac,
                            static=static, audio=np.array(dbg_audio or [], np.float32))
    return report


def summarize(rep: dict) -> str:
    lines = [f"Opening review: {Path(rep['final']).name}",
             f"  window 0-{rep['window'][1]:.1f}s, transition "
             + (f"{rep['transition']:.2f}s ({rep['transition_source']})" if rep["transition"] is not None else "none"),
             f"  {'PASS' if rep['pass'] else 'FAIL'}: {rep['failures']} failure(s), {rep['warnings']} warning(s)"]
    for f in rep["findings"]:
        lines.append(f"  [{f['severity']:>7}] {f['kind']:<15} {f['detail']}")
    if rep.get("stills"):
        lines.append("  stills >= 2 s: " + ", ".join(f"{s['start']:.1f}-{s['end']:.1f} ({s['duration']:.1f}s)"
                                                    for s in rep["stills"]))
    for n in rep["notes"]:
        lines.append(f"  note: {n}")
    lines.append(f"  sheets: {rep['outputs']['contact_sheet']}"
                 + (f" | {rep['outputs']['transition_strip']}" if rep["outputs"]["transition_strip"] else ""))
    lines.append(f"  json: {rep['outputs']['json']}  ({rep['timings'].get('total_s')} s)")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("final")
    ap.add_argument("--timeline", default=None, help="timeline JSON (default FINAL + '.timeline.json')")
    ap.add_argument("--out", default=None, help="output folder (default FINAL's folder / opening_review)")
    ap.add_argument("--freeze-limit", type=float, default=6.0)
    ap.add_argument("--allow-freeze", nargs="+", action="extend", default=[], metavar="A-B",
                    help="seconds ranges where a long still is intended")
    ap.add_argument("--transition", type=float, default=None,
                    help="intro->court boundary in final seconds (overrides the timeline)")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--whisper-threads", type=int, default=4)
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--debug", action="store_true", help="also write debug_series.npz")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.final):
        print(f"no such file: {a.final}", file=sys.stderr)
        return 2
    try:
        allow = parse_allow(a.allow_freeze)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    rep = review(a.final, a.timeline, a.out, a.freeze_limit, allow, a.transition, a.whisper_model,
                 a.whisper_threads, not a.no_transcribe, a.debug)
    print(summarize(rep))
    return 0 if rep["pass"] else 3


if __name__ == "__main__":
    sys.exit(main())
