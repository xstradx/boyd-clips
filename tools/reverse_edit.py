# -*- coding: utf-8 -*-
"""Reverse-engineer rival Judge Boyd Shorts against the source livestream.

Spec: spec/REVERSE_EDIT.md. For every rival Short this recovers, to the
millisecond where the audio allows it, the edit that produced it:

  collect   list the rival channels' Shorts (yt-dlp flat, metadata only)
  fetch     download the Short (<=720p video + audio + auto captions)
  words     faster-whisper word times on the Short
  locate    shingle-match the Short's words into our stream transcripts
            (scripts/align_clips.py approach) -> stream id + rough span
  source    download the source audio for span +-60 s (yt-dlp section)
  align     coarse: log-mel window matching -> per-window source offset
            fine:   GCC-PHAT at 48 kHz per piece, sub-sample peak
            edges:  two-source least squares around every boundary ->
                    the cut sample, and the crossfade gain curves
  craft     per cut: out-point vs the last word's acoustic end, in-point vs
            the next onset, what the cut lands on (silence / breath / voice),
            fade length; picture: frame-exact picture cuts (J/L offsets),
            punch-ins (scale), caption-region changes, holds, end card
  label     removed pieces (pause / filler / repeat / lawyer / clerk ...),
            opening and ending type, speaker by Boyd's voice reference
  report    research/rival_shorts/REPORT.md + results.json + examples/

Everything downloaded is cached under work/rival_shorts/. Nothing is
uploaded. Rival files are only measured; nothing of theirs is reused.

Worked-example records (research/rival_shorts/examples/<short_id>.json), one
per Short aligned to the sample:
  id, url, channel, title, views, views_rel_channel
  source        {video_id, span [stream s], url}
  lines         source lines around the edit: {t0, t1, speaker boyd|other|None,
                text, status kept|cut|partial, kept_words, words}
  opening_line / ending_line   the first / last line the Short kept
  kept_intervals_src  [[src_start, src_end], ...] in Short order
  cut_intervals_src   [[src_out, src_in, label], ...]  what was removed
  summary       story numbers (duration_s, n_pieces, cuts_per_10s, open_kind,
                end_kind, removal_labels, chronological, ...)
  pieces        [{short_start, short_end, src_start, src_end, offset_s,
                offset_spread_ms, explained, gcc_sharpness, ...}]
  cuts          per interior cut: junction, fades, pause kept, lands on,
                removed words + label, picture offset
  ending, picture (zooms, holds), captions, sound (LUFS / true peak)
  source_transcript   every source word {t, e, w, spk, kept}
Source words are the stream's auto-captions shifted 0.2 s earlier; times of
edits come from the waveform, never from these words.

    python tools/reverse_edit.py collect
    python tools/reverse_edit.py run --top 20          # pilot
    python tools/reverse_edit.py run --top 0           # every listed Short
    python tools/reverse_edit.py control               # own / negative / synthetic
    python tools/reverse_edit.py report
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work" / "rival_shorts"
RES = ROOT / "research" / "rival_shorts"
LIST = WORK / "listings"
SR = 48000            # fine alignment rate
CSR = 16000           # coarse / whisper / VAD rate
HOP = 0.01            # coarse feature hop (s)

# Rival channels. From config/cases.json "competitors" + state/scan/channels.txt
# (2026-09-28). Channels without a Shorts tab are skipped by yt-dlp.
CHANNELS = {
    "UCDXzqbmQZ5daphFQHNyQzKA": "Court Of Justice",
    "UCeebTJ2BdacvP1DjD4aV5vg": "Courtroom Justice TV",
    "UCy1tuOmPvzJXoNckfnmUCvg": "SUSBITCHIOUS (@BexarCountyJudge)",
    "UCZhgM-EQ1aqAhpd2kpUpVKw": "Just Scrapping",
    "UCOuYyBcSvjCL0qSlWL8gffA": "Boyd's Court",
    "UChCNihgcE_TS2bZEVbdyghA": "Final verdict files (Justice Served)",
    "UC0uRHwA4HR-zqE-HE-dUY6w": "Trial & Truth",
    "UCIUI7j-FHA1Y3I139LdWEgw": "Court Clash",
    "UCmc4biDadYIwhBctWd1ESuA": "Audit the Court",
    "UCupr8osK5xx6WbpFaQMEf3Q": "Trial Tales",
    "UCt_FDKEqEc7TVYa4EpV5-0A": "Judge Boyd's Bench",
    "UCPTKs2IWDUdDl_pgbb6YBYQ": "AmericanJusticeFiles",
    "UCAwJ5TfKqjDMYxEQxPR0whw": "Boyd's Bench",
    "UC15ykz7GAItaAcRXRybP60Q": "Justice Unsealed",
    "UCx8yjscVPhsTGR_cIqlY4Hw": "VerdictFiles2.0",
    "UCnhyiFShOzL0bG5Yus4iYRQ": "Juridocs",
    "UCUjtHfeQNqAngnQtYUFbIhQ": "Court Trials TV Network",
}


def log(*a):
    print(*a, flush=True)


def run(cmd, timeout=900, check=True):
    p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {p.stderr.decode('utf-8', 'replace')[-600:]}")
    return p


def jload(p, default=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def jdump(obj, p):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    tmp = str(p) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False, default=_js)
    os.replace(tmp, p)


def _js(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


# ---------------------------------------------------------------- collect

def collect(refresh=False):
    LIST.mkdir(parents=True, exist_ok=True)
    for cid in CHANNELS:
        out = LIST / f"{cid}.jsonl"
        if out.exists() and not refresh:
            continue
        p = run(["yt-dlp", "--flat-playlist", "--dump-json",
                 f"https://www.youtube.com/channel/{cid}/shorts"], check=False, timeout=600)
        out.write_bytes(p.stdout)
    rows = {}
    for cid, name in CHANNELS.items():
        f = LIST / f"{cid}.jsonl"
        if not f.exists():
            continue
        for line in open(f, encoding="utf-8"):
            try:
                d = json.loads(line)
            except Exception:
                continue
            rows[d["id"]] = {"id": d["id"], "channel_id": cid, "channel": name,
                             "title": d.get("title") or "", "views": int(d.get("view_count") or 0)}
    # channel baseline = median views of that channel's Shorts
    by_ch = defaultdict(list)
    for r in rows.values():
        by_ch[r["channel_id"]].append(r["views"])
    for r in rows.values():
        med = float(np.median(by_ch[r["channel_id"]])) or 1.0
        r["channel_median_views"] = med
        r["views_rel"] = round(r["views"] / max(med, 1.0), 2)
        t = r["title"].lower()
        r["boyd_title"] = "boyd" in t or "boys sentenced" in t
    jdump(sorted(rows.values(), key=lambda r: -r["views"]), WORK / "candidates.json")
    log(f"candidates: {len(rows)} Shorts on {len(by_ch)} channels "
        f"({sum(r['boyd_title'] for r in rows.values())} with Boyd in the title)")
    return rows


def pick(top: int, extra_rel: int = 0):
    """Top Shorts by views that may be Boyd: Boyd in the title, or a channel
    that posts her under hashtags only. The source match is the real test."""
    rows = jload(WORK / "candidates.json") or []
    boydish_channels = {"UCDXzqbmQZ5daphFQHNyQzKA", "UCIUI7j-FHA1Y3I139LdWEgw"}
    pool = [r for r in rows if r["boyd_title"] or r["channel_id"] in boydish_channels
            or (r["channel_id"] == "UCeebTJ2BdacvP1DjD4aV5vg" and r["views"] >= 500000)]
    pool.sort(key=lambda r: -r["views"])
    out = pool if top <= 0 else pool[:top]
    if extra_rel:
        seen = {r["id"] for r in out}
        rel = sorted([r for r in pool if r["id"] not in seen], key=lambda r: -r["views_rel"])
        out += rel[:extra_rel]
    return out


# ---------------------------------------------------------------- fetch

def short_dir(sid):
    return WORK / "shorts" / sid


def fetch_short(sid):
    d = short_dir(sid)
    d.mkdir(parents=True, exist_ok=True)
    mp4 = d / "short.mp4"
    if not mp4.exists():
        run(["yt-dlp", "-q", "--no-warnings", "-f",
             "bv*[height<=1280][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1280]+ba/b",
             "--merge-output-format", "mp4",
             "--write-info-json",
             "-o", str(d / "short.%(ext)s"), f"https://www.youtube.com/shorts/{sid}"], timeout=600)
        for f in d.glob("short.*.mp4"):
            f.rename(mp4)
    return mp4


def decode(path, sr, t0=None, dur=None):
    cmd = ["ffmpeg", "-v", "error"]
    if t0 is not None:
        cmd += ["-ss", f"{t0:.6f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.6f}"]
    cmd += ["-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    p = run(cmd, timeout=900)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def probe(path):
    p = run(["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,r_frame_rate,avg_frame_rate,width,height,sample_rate,nb_frames",
             "-of", "json", str(path)])
    return json.loads(p.stdout)



def loudness(path):
    """Integrated LUFS, loudness range and true peak (ffmpeg ebur128)."""
    p = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
             "-af", "ebur128=peak=true", "-f", "null", "-"], check=False, timeout=600)
    txt = p.stderr.decode("utf-8", "replace")
    tail = txt[txt.rfind("Summary:"):]
    def g(pat):
        m = re.search(pat, tail)
        return float(m.group(1)) if m else None
    return {"lufs_i": g(r"I:\s+(-?[\d.]+) LUFS"), "lra": g(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak_dbfs": g(r"Peak:\s+(-?[\d.]+) dBFS")}


# ---------------------------------------------------------------- words

_WHISPER = {}


def whisper_words(media, cache):
    """[{s, e, w, p}] with faster-whisper large-v3 (tools/align_words settings,
    temperature 0, no previous-text conditioning, as short_align does)."""
    cache = Path(cache)
    if cache.exists():
        return jload(cache)
    if "m" not in _WHISPER:
        sys.path.insert(0, str(ROOT / "tools"))
        import align_words  # noqa
        _WHISPER["m"] = align_words._model("large-v3")
    m, _dev = _WHISPER["m"]
    segs, _ = m.transcribe(str(media), language="en", word_timestamps=True, vad_filter=True,
                           beam_size=5, temperature=0.0, condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in (s.words or []):
            tok = w.word.strip()
            if tok:
                words.append({"s": round(float(w.start), 3), "e": round(float(w.end), 3),
                              "w": tok, "p": round(float(w.probability), 3)})
    jdump(words, cache)
    return words


def norm_tokens(text):
    text = re.sub(r"<[^>]*>", " ", str(text)).replace("\u2019", "'")
    return [w for w in re.sub(r"[^A-Za-z0-9' ]", " ", text).lower().split() if w]


# ---------------------------------------------------------------- locate

SH = 6   # shingle length for whisper-vs-caption text (they disagree more than caption-vs-caption)


def _shingles(toks):
    for i in range(0, len(toks) - SH + 1):
        yield i, " ".join(toks[i:i + SH])


def locate_many(items):
    """items: {sid: [tokens]} -> {sid: {video_id, start_s, end_s, anchors}}.
    One streaming pass over every work/*/*.transcript.json (align_clips.py)."""
    want = defaultdict(list)
    for sid, toks in items.items():
        for i, h in _shingles(toks):
            want[h].append((sid, i))
    hits = defaultdict(list)
    trans = sorted(glob.glob(str(ROOT / "work" / "*" / "*.transcript.json")))
    for tp in trans:
        d = jload(tp) or {}
        vid = d.get("video_id") or os.path.basename(tp).split(".")[0]
        toks, times = [], []
        for it in d.get("words") or []:
            for x in norm_tokens(it.get("w", "")):
                toks.append(x)
                times.append(float(it.get("t", 0.0)))
        for i, h in _shingles(toks):
            if h in want:
                for sid, j in want[h]:
                    hits[sid].append((vid, times[i], j))
    out = {}
    for sid in items:
        by = defaultdict(list)
        for vid, t, j in hits.get(sid, []):
            by[vid].append((t, j))
        best = None
        for vid, ts in by.items():
            ts.sort()
            run_ = [ts[0]]
            for x in ts[1:]:
                if x[0] - run_[-1][0] <= 300.0:
                    run_.append(x)
                else:
                    if best is None or len(run_) > len(best[1]):
                        best = (vid, run_)
                    run_ = [x]
            if best is None or len(run_) > len(best[1]):
                best = (vid, run_)
        if not best:
            out[sid] = {"ok": False, "why": "no 6-word shingle of the Short in any local stream transcript "
                                            f"({len(trans)} streams)", "shingles": len(list(_shingles(items[sid])))}
            continue
        vid, r = best
        distinct = len({j for _, j in r})
        total = max(1, len(items[sid]) - SH + 1)
        ok = distinct >= 4 and distinct / total >= 0.08
        out[sid] = {"ok": ok, "video_id": vid, "start_s": round(r[0][0], 2), "end_s": round(r[-1][0], 2),
                    "anchors": distinct, "shingles": total, "coverage": round(distinct / total, 3),
                    "why": None if ok else f"only {distinct}/{total} shingles matched in {vid}"}
    return out


# ---------------------------------------------------------------- source

def source_audio(vid, a, b):
    """(path, t0) of source audio covering [a, b] stream seconds. Reuses a
    cached pipeline section (work/<vid>/*.mp4 + .section.json, exact t0) when
    one covers the span; otherwise downloads the m4a section with yt-dlp."""
    for sj in glob.glob(str(ROOT / "work" / vid / "*.section.json")):
        d = jload(sj) or {}
        w = d.get("section_window_s") or [None, None]
        mp4 = sj[: -len(".section.json")]
        if w[0] is not None and w[0] <= a and w[1] >= b and os.path.exists(mp4):
            return Path(mp4), float(d.get("t0_source_s", w[0])), "pipeline section (exact t0)"
    a, b = max(0.0, math.floor(a)), math.ceil(b)
    out = WORK / "sources" / f"{vid}_{int(a)}-{int(b)}.m4a"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        run(["yt-dlp", "-q", "--no-warnings", "-f", "140/bestaudio[ext=m4a]/bestaudio",
             "--download-sections", f"*{a}-{b}", "-o", str(out),
             f"https://www.youtube.com/watch?v={vid}"], timeout=1200)
    return out, float(a), "yt-dlp section (t0 nominal; checked against transcript below)"


# ---------------------------------------------------------------- coarse align

def logmel(y, sr=CSR):
    import librosa
    S = librosa.feature.melspectrogram(y=y, sr=sr, n_fft=512, hop_length=int(sr * HOP), win_length=400,
                                       n_mels=40, fmin=80, fmax=7600, power=2.0)
    L = np.log10(S + 1e-7).astype(np.float64)
    e = L.mean(axis=0)
    L = L - L.mean(axis=1, keepdims=True)          # per-band CMN: robust to EQ / gain
    return L, e


def coarse(ysh, ysrc, win_s=0.6, hop_s=0.05, topk=4, stretch=1.0):
    """Per short window: top-k (ncc, offset) in the source, offset = src_t - short_t."""
    Q, qe = logmel(ysh)
    S, se = logmel(ysrc)
    if stretch != 1.0:
        n = int(Q.shape[1] * stretch)
        xi = np.linspace(0, Q.shape[1] - 1, n)
        Q = np.stack([np.interp(xi, np.arange(Q.shape[1]), q) for q in Q])
        qe = np.interp(xi, np.arange(len(qe)), qe)
    B, T = S.shape
    L = int(round(win_s / HOP))
    hop = max(1, int(round(hop_s / HOP)))
    nfft = 1 << int(math.ceil(math.log2(T + L)))
    FS = np.fft.rfft(S, n=nfft, axis=1)
    cs = np.concatenate([[0.0], np.cumsum(S.sum(axis=0))])
    cq = np.concatenate([[0.0], np.cumsum((S * S).sum(axis=0))])
    N = B * L
    ssum = cs[L:] - cs[:-L]
    ssq = cq[L:] - cq[:-L]
    sden = np.sqrt(np.maximum(ssq - ssum * ssum / N, 1e-9))
    floor = np.percentile(qe, 10)
    res = []
    for i in range(0, Q.shape[1] - L + 1, hop):
        q = Q[:, i:i + L]
        t = (i + L / 2) * HOP / stretch            # window centre, short clock
        loud = float(qe[i:i + L].mean() - floor)
        sd = q.std()
        if sd < 0.15 or loud < 0.5:                # silence: says nothing about the offset
            res.append({"t": t, "silent": True, "c": []})
            continue
        qz = (q - q.mean()) / sd
        F = np.fft.rfft(qz[:, ::-1], n=nfft, axis=1)
        r = np.fft.irfft((FS * F).sum(axis=0), n=nfft)[L - 1:L - 1 + T - L + 1]
        ncc = r / (math.sqrt(N) * sden)
        cand = []
        work = ncc.copy()
        for _ in range(topk):
            k = int(np.argmax(work))
            if work[k] <= -1:
                break
            cand.append((float(ncc[k]), (k + L / 2) * HOP - t))
            work[max(0, k - 30):k + 30] = -2
        res.append({"t": t, "silent": False, "c": cand})
    return res


def runs_from_coarse(res, thr, tol=0.06, min_len=2):
    """Group confident windows into runs of one source offset. A run is broken
    only by a CONFIDENT window at another offset (>= min_len in a row);
    silent / unsure windows are carried."""
    conf = [(r["t"], r["c"][0][1], r["c"][0][0]) for r in res if not r["silent"] and r["c"] and r["c"][0][0] >= thr]
    runs = []
    cur = None
    pending = []
    for t, o, s in conf:
        if cur is not None and abs(o - cur["o_med"]) <= tol:
            cur["pts"].append((t, o, s))
            cur["o_med"] = float(np.median([p[1] for p in cur["pts"]]))
            pending = []
            continue
        if pending and abs(o - float(np.median([p[1] for p in pending]))) <= tol:
            pending.append((t, o, s))
        else:
            pending = [(t, o, s)]
        if len(pending) >= min_len:
            cur = {"pts": list(pending), "o_med": float(np.median([p[1] for p in pending]))}
            runs.append(cur)
            pending = []
    out = []
    for r in runs:
        ts = [p[0] for p in r["pts"]]
        out.append({"t0": min(ts), "t1": max(ts), "o": r["o_med"], "n": len(ts),
                    "ncc": float(np.median([p[2] for p in r["pts"]]))})
    # merge neighbours at the same offset (a run split by an outlier)
    merged = []
    for r in out:
        if merged and abs(r["o"] - merged[-1]["o"]) <= tol and r["t0"] - merged[-1]["t1"] < 1.0:
            m = merged[-1]
            m["t1"], m["n"] = r["t1"], m["n"] + r["n"]
        else:
            merged.append(dict(r))
    return merged


# ---------------------------------------------------------------- fine align

def frac_shift(x, d):
    """x delayed by d samples (d may be fractional), same length (FFT delay)."""
    n = len(x)
    N = 1 << int(math.ceil(math.log2(n + 64)))
    X = np.fft.rfft(x, N)
    f = np.fft.rfftfreq(N)
    return np.fft.irfft(X * np.exp(-2j * np.pi * f * d), N)[:n]


def gcc(x, s, beta=0.85):
    """Cross-correlation of chunk x against a longer excerpt s (PHAT-weighted).
    r[k] ~ sum x[i] s[i+k], k = 0..len(s)-len(x). Returns (k_frac, peak, sharpness)."""
    n, m = len(x), len(s)
    N = 1 << int(math.ceil(math.log2(n + m)))
    X = np.fft.rfft(x, N)
    S = np.fft.rfft(s, N)
    G = np.conj(X) * S
    G /= np.abs(G) ** beta + 1e-12
    r = np.fft.irfft(G, N)[: m - n + 1]
    k = int(np.argmax(r))
    pk = r[k]
    if 0 < k < len(r) - 1:
        a, b, c = r[k - 1], r[k], r[k + 1]
        den = a - 2 * b + c
        dk = 0.5 * (a - c) / den if den != 0 else 0.0
    else:
        dk = 0.0
    mask = np.ones(len(r), bool)
    mask[max(0, k - 48):k + 49] = False       # outside +-1 ms of the peak
    side = float(np.max(np.abs(r[mask]))) if mask.any() else 1e-9
    return k + float(np.clip(dk, -1, 1)), float(pk), float(pk / max(side, 1e-12))


def fine_piece(ysh, ysrc, t0, t1, o, search=0.08, chunk=1.0):
    """Sample-accurate offset of one piece. Chunks of `chunk` s across the
    piece interior, each GCC-PHAT'd against the source around offset o.
    Returns offset (s), its spread, drift (speed), sharpness, gain, residual dB."""
    offs, ts, sharp = [], [], []
    a = t0
    step = chunk
    if t1 - t0 < chunk:
        a, step = t0, t1 - t0
    while a + step <= t1 + 1e-6 and step >= 0.2:
        i0, i1 = int(a * SR), int((a + step) * SR)
        x = ysh[i0:i1]
        if len(x) < 0.2 * SR or float(np.sqrt(np.mean(x * x))) < 1e-4:
            a += step
            continue
        j0 = int(round((a + o - search) * SR))
        j1 = j0 + len(x) + int(2 * search * SR)
        if j0 < 0 or j1 > len(ysrc):
            a += step
            continue
        k, pk, sh = gcc(x, ysrc[j0:j1])
        offs.append((j0 + k) / SR - a)
        ts.append(a + step / 2)
        sharp.append(sh)
        a += step
    if not offs:
        return None
    offs, ts, sharp = np.array(offs), np.array(ts), np.array(sharp)
    good = sharp >= 3.0
    if good.sum() >= 1:
        offs_g, ts_g = offs[good], ts[good]
    else:
        offs_g, ts_g = offs, ts
    o_f = float(np.median(offs_g))
    spread = float(np.median(np.abs(offs_g - o_f))) if len(offs_g) > 1 else None
    drift = None
    if len(offs_g) >= 3 and ts_g.max() - ts_g.min() > 2:
        drift = float(np.polyfit(ts_g, offs_g, 1)[0])        # d(offset)/dt ; speed = 1 + drift
    # gain + residual over the interior at this offset
    i0, i1 = int(t0 * SR), int(t1 * SR)
    x = src_at(ysrc, t0, t1, o_f)
    y = ysh[i0:i0 + len(x)]
    g = float(np.dot(y, x) / max(np.dot(x, x), 1e-12))
    resid = y - g * x
    rdb = 10 * math.log10(max(np.mean(resid ** 2), 1e-14) / max(np.mean((g * x) ** 2), 1e-14))
    evar = 1.0 - float(np.mean(resid ** 2)) / max(float(np.mean(y ** 2)), 1e-14)
    return {"evar": evar, "o": o_f, "spread_ms": None if spread is None else spread * 1000, "drift": drift,
            "sharp": float(np.median(sharp)), "n_chunks": int(len(offs)), "n_good": int(good.sum()),
            "gain": g, "resid_db": rdb}


def src_at(ysrc, t0, t1, o):
    """Source samples for short times [t0, t1) at offset o (fractional-sample exact)."""
    pos = (t0 + o) * SR
    j = int(math.floor(pos))
    frac = pos - j
    n = int(round((t1 - t0) * SR))
    j0 = max(0, j - 32)
    seg = ysrc[j0:j + n + 32]
    if len(seg) < (j - j0) + n:
        seg = np.pad(seg, (0, (j - j0) + n - len(seg)))
    sh = frac_shift(seg, -frac)            # advance by frac
    return sh[(j - j0):(j - j0) + n]


# ---------------------------------------------------------------- edges

def edge_fit(ysh, ysrc, pa, pb, lo, hi, win=0.002, step=0.0005):
    """Where, between short times lo..hi, the audio switches from piece A to
    piece B (either may be None = 'not source': silence, music, end card).

    The switch sample is the one minimising (A's residual energy before it +
    B's residual energy after it); A's residual is |y - gA*xA|^2 with xA the
    source at A's sample-exact offset. Because the residual of the RIGHT
    source is ~20 dB under the wrong one even in room tone, the switch is
    found in quiet as well as in speech. The ambiguity is the stretch around
    the switch where neither residual is 3 dB better than the other (5 ms
    smoothing). Fades: A's gain curve (y.xA / xA.xA per 2 ms window, where A
    dominates the sources) falling from 0.9 to 0.1 of its plateau, /0.8 =
    linear-equivalent fade length; B likewise rising."""
    lo = max(lo, 0.0)
    hi = min(hi, len(ysh) / SR)
    n = int(round((hi - lo) * SR))
    if n < int(0.01 * SR):
        return None
    i0 = int(round(lo * SR))
    y = ysh[i0:i0 + n].astype(np.float64)
    m = len(y)
    xa = pa["gain"] * src_at(ysrc, lo, hi, pa["o"])[:m] if pa is not None else np.zeros(m)
    xb = pb["gain"] * src_at(ysrc, lo, hi, pb["o"])[:m] if pb is not None else np.zeros(m)
    m = min(m, len(xa), len(xb))
    y, xa, xb = y[:m], xa[:m], xb[:m]
    ea, eb = (y - xa) ** 2, (y - xb) ** 2
    cost = np.concatenate([[0.0], np.cumsum(ea)]) + np.concatenate([np.cumsum(eb[::-1])[::-1], [0.0]])
    c = int(np.argmin(cost))
    # against 'not source' (head / tail) a piece is only as long as its
    # evidence: the first (head) / last (tail) 20 ms run where the source
    # explains the Short 6 dB better than nothing
    if pa is None or pb is None:
        K5 = int(0.005 * SR)
        k5 = np.ones(K5) / K5
        sa5, sb5 = np.convolve(ea, k5, "same"), np.convolve(eb, k5, "same")
        D5 = 10 * np.log10((sa5 + 1e-14) / (sb5 + 1e-14))
        D5[(sa5 < 1e-9) & (sb5 < 1e-9)] = 0.0
        run_n = int(0.02 * SR)
        good = (D5 > 6.0) if pa is None else (D5 < -6.0)
        cs_ = np.concatenate([[0], np.cumsum(good)])
        full = np.where(cs_[run_n:] - cs_[:-run_n] == run_n)[0]     # run starts
        if len(full):
            c = int(full[0]) if pa is None else int(full[-1] + run_n)
    cut_t = lo + c / SR
    # ambiguity from the smoothed residual ratio
    K = int(0.005 * SR)
    ker = np.ones(K) / K
    sa_, sb_ = np.convolve(ea, ker, "same"), np.convolve(eb, ker, "same")
    D = 10 * np.log10((sa_ + 1e-14) / (sb_ + 1e-14))
    D[(sa_ < 1e-8) & (sb_ < 1e-8)] = 0.0
    j0 = j1 = min(c, m - 1)
    while j0 > 0 and abs(D[j0 - 1]) < 3.0:
        j0 -= 1
    while j1 < m - 1 and abs(D[j1 + 1]) < 3.0:
        j1 += 1
    amb_ms = (j1 - j0) / SR * 1000 if abs(D[min(c, m - 1)]) < 3.0 or j1 > j0 else 0.0
    r = {"cut_t": cut_t, "cost_t": cut_t, "amb_ms": round(amb_ms, 2), "a_end": None, "b_start": None,
         "fade_out_ms": None, "fade_in_ms": None, "overlap_ms": None, "curve": None}
    ft = fit_transition(y, xa, xb, c, has_a=pa is not None, has_b=pb is not None)
    if ft is not None:
        J = lo + ft["J"] / SR
        r.update(cut_t=J, fade_out_ms=ft["Lo_ms"], fade_in_ms=ft["Li_ms"], curve=ft["kind"],
                 amb_ms=ft["J_amb_ms"], fit_gain_db=ft["gain_db"], hard_cut_excess_db=ft["hard_excess_db"])
        if ft["kind"] == "crossfade":
            r["a_end"] = J + ft["L_ms"] / 2000
            r["b_start"] = J - ft["L_ms"] / 2000
            r["overlap_ms"] = ft["L_ms"]
        else:
            r["a_end"] = J if pa is not None else None
            r["b_start"] = J if pb is not None else None
            r["overlap_ms"] = 0.0 if (pa is not None and pb is not None) else None
    return r


FADES_MS = (0, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 120)


def fit_transition(y, xa, xb, c, has_a=True, has_b=True, reach=0.03, win=0.12, step=0.00025):
    """Parametric transition fit around sample c: A fades out over Lo ms
    ending at J, B fades in over Li ms starting at J (ffmpeg afade/concat
    style), or an overlapping crossfade of L ms centred on J (linear or
    equal-power). Grid search J (0.25 ms) x lengths; the model with the least
    residual energy wins (a longer fade must cut the residual by >= 3 %).
    J_amb_ms: the J values whose best residual is within 2 % of the minimum
    (how sharply the junction is pinned). Returns None if the region is silent."""
    m = len(y)
    h = int(win * SR)
    s0, s1 = max(0, c - h), min(m, c + h)
    Y, A, B = y[s0:s1], xa[s0:s1], xb[s0:s1]
    if float(Y @ Y) < 1e-10 * len(Y):
        return None
    n = len(Y)
    idx = np.arange(n, dtype=np.float64)
    Js = np.arange(max(0, c - s0 - int(reach * SR)), min(n, c - s0 + int(reach * SR)), max(1, int(step * SR)))
    best = None
    per_J = {}
    lens = [L * SR / 1000.0 for L in FADES_MS]

    def resid(fa, fb):
        e = Y - fa * A - fb * B
        return float(e @ e)

    for J in Js:
        bJ = None
        for io, Lo in enumerate(lens if has_a else [0.0]):
            fa = np.clip((J - idx) / Lo, 0, 1) if Lo > 0 else (idx < J).astype(float)
            if not has_a:
                fa = np.zeros(n)
            for ii, Li in enumerate(lens if has_b else [0.0]):
                fb = np.clip((idx - J) / Li, 0, 1) if Li > 0 else (idx >= J).astype(float)
                if not has_b:
                    fb = np.zeros(n)
                e = resid(fa, fb)
                cand = (e, "sequential", FADES_MS[io] if has_a else None, FADES_MS[ii] if has_b else None, None)
                if bJ is None or e < bJ[0] * (0.97 if (cand[2] or 0) + (cand[3] or 0) <= (bJ[2] or 0) + (bJ[3] or 0) else 1.0)                         and not (e > bJ[0] * 0.97 and (cand[2] or 0) + (cand[3] or 0) > (bJ[2] or 0) + (bJ[3] or 0)):
                    bJ = cand
        if has_a and has_b:
            for L in FADES_MS[1:]:
                Ls = L * SR / 1000.0
                w = np.clip((idx - (J - Ls / 2)) / Ls, 0, 1)
                for kind, fa, fb in (("crossfade", 1 - w, w), ("crossfade", np.cos(w * np.pi / 2), np.sin(w * np.pi / 2))):
                    e = resid(fa, fb)
                    if e < bJ[0] * 0.97:
                        bJ = (e, kind, None, None, L)
        per_J[int(J)] = bJ
        if best is None or bJ[0] < best[1][0]:
            best = (int(J), bJ)
    J, (e, kind, Lo, Li, L) = best
    emin = e
    # no evidence either way (a quiet source under loud non-source audio):
    # a piece is only as long as its evidence
    tie = [j for j, v in per_J.items() if v[0] <= emin * 1.0005 + 1e-12]
    if not has_a and tie:
        J = max(tie)
    elif not has_b and tie:
        J = min(tie)
    e, kind, Lo, Li, L = per_J[J]
    ok = [j for j, v in per_J.items() if v[0] <= emin * 1.02 + 1e-12]
    lo_j, hi_j = J, J
    sj = sorted(per_J)
    k = sj.index(J)
    while k - 1 >= 0 and sj[k - 1] in ok:
        k -= 1
    lo_j = sj[k]
    k = sj.index(J)
    while k + 1 < len(sj) and sj[k + 1] in ok:
        k += 1
    hi_j = sj[k]
    # how much worse a hard cut at the same J would be
    fa = (idx < J).astype(float) if has_a else np.zeros(n)
    fb = (idx >= J).astype(float) if has_b else np.zeros(n)
    eh = resid(fa, fb)
    return {"J": s0 + J, "kind": kind, "Lo_ms": Lo, "Li_ms": Li, "L_ms": L,
            "J_amb_ms": (hi_j - lo_j) / SR * 1000, "gain_db": 10 * math.log10(float(Y @ Y) / max(emin, 1e-14)),
            "hard_excess_db": 10 * math.log10(max(eh, 1e-14) / max(emin, 1e-14))}


def explained(ysh, ysrc, pa, pb, t0, t1):
    """None when short times t0..t1 are explained by piece A or B (the best
    residual >= 10 dB under the signal, or the signal is below -70 dBFS and
    matches); otherwise what is there: 'inserted silence' or 'non-source audio'."""
    if t1 - t0 < 0.03:
        return None
    y = ysh[int(t0 * SR):int(t1 * SR)].astype(np.float64)
    m = len(y)
    xa = pa["gain"] * src_at(ysrc, t0, t1, pa["o"])[:m]
    xb = pb["gain"] * src_at(ysrc, t0, t1, pb["o"])[:m]
    m = min(m, len(xa), len(xb))
    y, xa, xb = y[:m], xa[:m], xb[:m]
    K = int(0.01 * SR)
    ker = np.ones(K) / K
    ey = np.convolve(y * y, ker, "same") + 1e-14
    best = np.minimum(np.convolve((y - xa) ** 2, ker, "same"), np.convolve((y - xb) ** 2, ker, "same")) + 1e-14
    bad = (best > ey / 10.0) & (ey > 10 ** (-70 / 10))
    # a stretch of >= 60 ms that neither source explains
    run_, mx = 0, 0
    for v in bad[::48]:
        run_ = run_ + 1 if v else 0
        mx = max(mx, run_)
    if mx * 48 / SR >= 0.06:
        return "non-source audio"
    if float(np.mean(ey)) < 10 ** (-80 / 10) and float(np.mean(xa * xa + xb * xb)) > 10 ** (-70 / 10):
        return "inserted silence"
    return None


def edge_one(ysh, ysrc, p, head, dur, reach=0.9, lo=None, hi=None):
    """A piece's first (head) or last sample against 'not this source'."""
    if head:
        e = edge_fit(ysh, ysrc, None, p, max(0.0, p["t0c"] - reach) if lo is None else lo,
                     min(dur, p["t0c"] + 0.35) if hi is None else hi)
        if e is None:
            return None
        return {"t": e["b_start"] if e["b_start"] is not None else e["cut_t"], "amb_ms": e["amb_ms"],
                "fade_ms": e["fade_in_ms"]}
    e = edge_fit(ysh, ysrc, p, None, max(0.0, p["t1c"] - 0.35) if lo is None else lo,
                 min(dur, p["t1c"] + reach) if hi is None else hi)
    if e is None:
        return None
    return {"t": e["a_end"] if e["a_end"] is not None else e["cut_t"], "amb_ms": e["amb_ms"],
            "fade_ms": e["fade_out_ms"]}


# ---------------------------------------------------------------- acoustic classes

def acoustic(y, sr=SR, frame=0.005, hop=0.001):
    """Per-ms class of the source audio: 0 silence/room tone, 1 breath/noise,
    2 voice. Energy against a local floor + low-band ratio (voicing)."""
    from scipy.signal import butter, sosfiltfilt
    W, H = int(frame * sr), int(hop * sr)
    sos = butter(4, [80, 1000], btype="band", fs=sr, output="sos")
    yl = sosfiltfilt(sos, y)
    n = max(0, (len(y) - W) // H)
    idx = np.arange(n)[:, None] * H + np.arange(W)[None, :]
    e = 10 * np.log10(np.mean(y[idx] ** 2, axis=1) + 1e-12)
    el = 10 * np.log10(np.mean(yl[idx] ** 2, axis=1) + 1e-12)
    # local floor: 10th percentile over +-4 s (computed on a 50 ms grid)
    g = 50
    coarse_e = e[::g]
    k = int(4000 / g)
    fl = np.array([np.percentile(coarse_e[max(0, i - k):i + k + 1], 10) for i in range(len(coarse_e))])
    floor = np.repeat(fl, g)[:n]
    rel = e - floor
    lowratio = el - e                                          # dB, 0 = all energy in 80-1000 Hz
    cls = np.zeros(n, np.int8)
    cls[rel >= 6] = 1
    cls[(rel >= 14) & (lowratio >= -6)] = 2
    cls[rel >= 24] = 2
    # 20 ms smoothing of voice decisions (a syllable is never 3 ms long)
    from scipy.ndimage import binary_closing, binary_opening
    v = binary_opening(binary_closing(cls == 2, np.ones(15)), np.ones(15))
    cls[(cls == 2) & ~v] = 1
    cls[v] = 2
    return {"cls": cls, "db": e, "rel": rel, "hop": hop, "t0": frame / 2}


def cls_at(ac, t):
    i = int(round((t - ac["t0"]) / ac["hop"]))
    return int(ac["cls"][min(max(i, 0), len(ac["cls"]) - 1)])


def voice_end_before(ac, t, reach=3.0):
    """Acoustic end of the last voiced stretch at or before source time t.
    If t is inside voice, returns (t_next_nonvoice, inside=True)."""
    c = ac["cls"]
    i = int(round((t - ac["t0"]) / ac["hop"]))
    i = min(max(i, 0), len(c) - 1)
    if c[i] == 2:
        j = i
        while j < len(c) - 1 and c[j] == 2:
            j += 1
        return ac["t0"] + j * ac["hop"], True
    j = i
    lim = max(0, i - int(reach / ac["hop"]))
    while j > lim and c[j] != 2:
        j -= 1
    if c[j] != 2:
        return None, False
    return ac["t0"] + (j + 1) * ac["hop"], False


def voice_onset_after(ac, t, reach=3.0):
    c = ac["cls"]
    i = int(round((t - ac["t0"]) / ac["hop"]))
    i = min(max(i, 0), len(c) - 1)
    if c[i] == 2:
        j = i
        while j > 0 and c[j - 1] == 2:
            j -= 1
        return ac["t0"] + j * ac["hop"], True
    j = i
    lim = min(len(c) - 1, i + int(reach / ac["hop"]))
    while j < lim and c[j] != 2:
        j += 1
    if c[j] != 2:
        return None, False
    return ac["t0"] + j * ac["hop"], False


def class_name(v):
    return {0: "room tone/silence", 1: "breath/noise", 2: "voiced sound"}[v]


# ---------------------------------------------------------------- picture

def picture(mp4, fps, W=270, H=480):
    """Frame-by-frame measures of the Short's picture: difference (full / top /
    bottom half), ORB scale between consecutive frames per half, caption-text
    masks (bright white + saturated colour text) per 16-row band, layout
    dividers. Streams frames; nothing large is kept."""
    import cv2
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf", f"scale={W}:{H}",
                             "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    fb = W * H * 3
    orb = cv2.ORB_create(400, fastThreshold=10)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    prev = None
    prev_kp = {}
    prev_mask = None
    prev_col = None
    rows = []
    nb = H // 16
    k = 0
    while True:
        buf = proc.stdout.read(fb)
        if len(buf) < fb:
            break
        img = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        edges = cv2.Canny(g, 80, 200) > 0
        dil = cv2.dilate(edges.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        white = (hsv[..., 2] > 200) & (hsv[..., 1] < 50) & dil
        colour = (hsv[..., 2] > 170) & (hsv[..., 1] > 140) & dil
        mask = white | colour
        rec = {"k": k}
        if prev is not None:
            # picture change with burned-in text masked out (captions changing are not cuts)
            keep = ~(cv2.dilate((mask | prev_mask).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)
            d = np.abs(g.astype(np.int16) - prev.astype(np.int16)) * keep
            kt, kb = max(1, keep[: H // 2].sum()), max(1, keep[H // 2:].sum())
            # shot change: correlation of the blurred, text-masked picture with
            # the previous frame, per half (motion keeps it ~0.9+, a new shot
            # drops it; caption text is masked out)
            for nm, sl in (("c", slice(0, H)), ("ct", slice(0, H // 2)), ("cb", slice(H // 2, H))):
                a_ = cv2.resize(g[sl], (48, 48 if nm == "c" else 24), interpolation=cv2.INTER_AREA).astype(np.float32)
                b_ = cv2.resize(prev[sl], (48, 48 if nm == "c" else 24), interpolation=cv2.INTER_AREA).astype(np.float32)
                mk = cv2.resize(keep[sl].astype(np.uint8), (48, 48 if nm == "c" else 24), interpolation=cv2.INTER_AREA) > 0.5
                if mk.sum() > 50:
                    x1, x2 = a_[mk] - a_[mk].mean(), b_[mk] - b_[mk].mean()
                    den = float(np.sqrt((x1 * x1).sum() * (x2 * x2).sum()))
                    rec[nm] = 1.0 - (float((x1 * x2).sum()) / den if den > 1e-6 else 1.0)
            du = np.abs(g.astype(np.int16) - prev.astype(np.int16))
            rec["du"] = float(du.mean())
            rec["dut"] = float(du[: H // 2].mean())
            rec["dub"] = float(du[H // 2:].mean())
            rec["d"] = float(d.sum() / max(1, keep.sum()))
            rec["dt"] = float(d[: H // 2].sum() / kt)
            rec["db"] = float(d[H // 2:].sum() / kb)
            x = mask ^ prev_mask
            rec["tx"] = x.reshape(nb, 16, W).sum(axis=(1, 2)).astype(int).tolist()
            xc = colour ^ prev_col
            rec["cx"] = xc.reshape(nb, 16, W).sum(axis=(1, 2)).astype(int).tolist()
        rec["tm"] = mask.reshape(nb, 16, W).sum(axis=(1, 2)).astype(int).tolist()
        # scale per half, only when something changed
        for name, sl in (("top", slice(0, H // 2)), ("bot", slice(H // 2, H))):
            kp, des = orb.detectAndCompute(g[sl], None)
            if prev is not None and rec.get("d" + name[0], 0) > 0.4 and des is not None and prev_kp.get(name) and prev_kp[name][1] is not None:
                pk, pd = prev_kp[name]
                ms = bf.match(pd, des)
                if len(ms) >= 12:
                    src = np.float32([pk[m.queryIdx].pt for m in ms])
                    dst = np.float32([kp[m.trainIdx].pt for m in ms])
                    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2.0)
                    if M is not None and inl is not None and inl.sum() >= 10:
                        s = float(math.hypot(M[0, 0], M[1, 0]))
                        rec["s_" + name] = s
                        rec["n_" + name] = int(inl.sum())
            prev_kp[name] = (kp, des)
        if k % 5 == 0:
            gy = np.abs(np.diff(g.astype(np.int16), axis=0))
            strong = (gy > 40).mean(axis=1)
            rec["div"] = [int(r) for r in np.where(strong > 0.85)[0] if 8 < r < H - 8]
        rows.append(rec)
        prev, prev_mask, prev_col = g, mask, colour
        k += 1
    proc.wait()
    return {"fps": fps, "n": k, "W": W, "H": H, "rows": rows}


def picture_events(pic):
    rows = pic["rows"]
    fps = pic["fps"]
    n = len(rows)
    d = np.array([r.get("d", 0.0) for r in rows])
    dt = np.array([r.get("dt", 0.0) for r in rows])
    dbt = np.array([r.get("db", 0.0) for r in rows])
    ev = {"cuts": [], "cuts_top": [], "cuts_bot": [], "zooms": [], "holds": [], "layouts": []}
    def peaks(x):
        out = []
        for k in range(1, len(x)):
            loc = np.median(x[max(1, k - 15):k + 16])
            if x[k] > max(5.0, 3.5 * loc) and x[k] >= x[max(1, k - 1)] and x[k] >= x[min(len(x) - 1, k + 1)]:
                out.append(k)
        return out
    def shot_peaks(key):
        x = np.array([r.get(key, 0.0) for r in rows])
        out = []
        # a cut is a one-frame event: the frame before and after it are each
        # continuous with their neighbours. Motion (hands, heads) raises
        # several frames in a row; a jump cut in a static Zoom tile raises
        # exactly one, even when it is small (0.4 % decorrelation).
        for k in range(2, len(x) - 2):
            nb = max(x[k - 2], x[k - 1], x[k + 1], x[k + 2])
            if x[k] >= 0.003 and (x[k] >= 5 * nb + 1e-4 or (x[k] >= 0.2 and x[k] >= 2 * nb)):
                # a caption card appearing/changing on this frame decorrelates
                # the frame around the text too (outline, shadow, box): only a
                # large drop counts as a cut there
                if txc[k] > txthr and x[k] < 0.1:
                    continue
                out.append(k)
        return out
    txc = np.array([sum(r.get("tx", [0])) for r in rows], float)
    txthr = max(40.0, 3 * float(np.median(txc)))
    ev["cuts"] = [k / fps for k in shot_peaks("c")]
    ev["cuts_top"] = [k / fps for k in shot_peaks("ct")]
    ev["cuts_bot"] = [k / fps for k in shot_peaks("cb")]
    ev["motion_peaks_legacy"] = len(peaks(d))
    # unmasked picture change (includes text changes): used only to place a
    # picture cut next to an audio cut (J/L), never counted on its own
    ev["cuts_unmasked"] = sorted(set(k / fps for x in ("du", "dut", "dub")
                                     for k in peaks(np.array([r.get(x, 0.0) for r in rows]))))

    # zooms: per half, the cumulative log-scale C of the frame-to-frame ORB
    # similarity fits. A punch step: C moves >= 4 % within 3 frames and HOLDS
    # there for the next 12 (ORB jitter on compressed footage reverts). A
    # ramp: C moves >= 5 % monotonically over >= 6 frames.
    for name in ("top", "bot"):
        s_ = np.array([math.log(r["s_" + name]) if ("s_" + name) in r and r.get("n_" + name, 0) >= 15 else 0.0 for r in rows])
        s_[np.abs(s_) < 0.004] = 0.0
        C = np.concatenate([[0.0], np.cumsum(s_)])
        k = 4
        last = -99
        while k < n - 4:
            jump = C[min(n, k + 2)] - C[k - 1]
            if abs(jump) >= math.log(1.04) and k - last > 10:
                hold = C[min(n, k + 14)] - C[min(n, k + 2)]
                if abs(hold) < 0.35 * abs(jump) and np.sign(hold) != -np.sign(jump) or abs(hold) < 0.01:
                    kk = k - 1 + int(np.argmax(np.abs(s_[k - 1:k + 2])))
                    ev["zooms"].append({"half": name, "t": kk / fps, "kind": "step", "ramp_ms": round(1000 / fps),
                                        "scale": round(math.exp(jump), 3)})
                    last = k
                    k += 3
                    continue
            k += 1
        k = 1
        while k < n:
            if s_[k] != 0.0:
                j = k
                while j < n and s_[j] != 0.0 and np.sign(s_[j]) == np.sign(s_[k]) and abs(s_[j]) < math.log(1.04):
                    j += 1
                tot = float(C[j] - C[k])
                if j - k >= 6 and abs(tot) >= math.log(1.05):
                    ev["zooms"].append({"half": name, "t": k / fps, "t_land": j / fps, "kind": "ramp",
                                        "ramp_ms": round((j - k) * 1000 / fps), "scale": round(math.exp(tot), 3)})
                k = max(j, k + 1)
                continue
            k += 1
    ev["zooms"].sort(key=lambda z: z["t"])
    # holds: stretches of >= 0.4 s with no picture change at all
    k = 1
    while k < n:
        if d[k] < 0.15:
            j = k
            while j < n and d[j] < 0.15:
                j += 1
            if (j - k) / fps >= 0.4:
                ev["holds"].append({"t0": k / fps, "t1": j / fps})
            k = j
        k += 1
    # layout: divider rows sampled every 5 frames; a layout counts once it
    # holds for >= 1 s (a divider flickers in and out with the picture content)
    samp = [(r["k"] / fps, tuple(sorted({int(round(x / (pic["H"] / 20.0))) * 5 for x in r["div"]})))
            for r in rows if "div" in r]
    segs = []
    for t, sig in samp:
        if segs and segs[-1][2] == sig:
            segs[-1][1] = t
        else:
            segs.append([t, t, sig])
    stable = [s_ for s_ in segs if s_[1] - s_[0] >= 1.0]
    for s_ in stable:
        if not ev["layouts"] or ev["layouts"][-1]["dividers_pct"] != list(s_[2]):
            ev["layouts"].append({"t": round(s_[0], 2), "dividers_pct": list(s_[2])})
    share = Counter()
    for t, sig in samp:
        share[sig] += 1
    ev["layout_share"] = {str(list(k)): round(v / max(1, len(samp)), 2) for k, v in share.most_common(4)}
    return ev


def caption_events(pic):
    """Caption-region changes (no OCR). The caption band = the 16-row bands
    whose text mask changes most while the picture itself is steady."""
    rows = pic["rows"]
    fps = pic["fps"]
    nb = len(rows[0]["tm"])
    tx = np.array([r.get("tx", [0] * nb) for r in rows], float)
    cx = np.array([r.get("cx", [0] * nb) for r in rows], float)
    tm = np.array([r["tm"] for r in rows], float)
    d = np.array([r.get("d", 0.0) for r in rows])
    steady = d < np.percentile(d, 60)
    act = tx[steady].mean(axis=0) if steady.any() else tx.mean(axis=0)
    if act.max() <= 0:
        return {"band": None, "events": []}
    top = np.argsort(act)[::-1]
    band = sorted(int(b) for b in top[:6] if act[b] >= 0.25 * act[top[0]])
    # grow to contiguous
    lo, hi = min(band), max(band)
    B = slice(lo, hi + 1)
    x = tx[:, B].sum(axis=1)
    c = cx[:, B].sum(axis=1)
    m = tm[:, B].sum(axis=1)
    base = np.median(m[m > 0]) if (m > 0).any() else 1.0
    events = []
    for k in range(1, len(x)):
        if x[k] < max(40.0, 0.15 * base):
            continue
        if not (x[k] >= x[k - 1] and (k + 1 >= len(x) or x[k] >= x[k + 1])):
            continue
        cut_like = d[k] > max(5.0, 3.5 * np.median(d[max(1, k - 15):k + 16]))
        kind = "card" if x[k] >= 0.45 * max(m[k], m[k - 1], 1) else ("highlight" if c[k] >= 0.5 * x[k] else "partial")
        events.append({"t": k / fps, "kind": kind, "with_picture_cut": bool(cut_like),
                       "on": bool(m[k] > 0.2 * base), "px": int(x[k])})
    presence = (m > 0.2 * base).astype(int)
    return {"band_rows_pct": [round(lo * 16 / pic["H"] * 100), round((hi + 1) * 16 / pic["H"] * 100)],
            "events": events, "on_fraction": float(presence.mean())}


# ---------------------------------------------------------------- the pair analysis

EVAR_MIN = 0.25         # a piece's source must explain >= 25 % of the Short's energy there (negatives: <= 0.01, own: >= 0.9)
NCC_THR = 0.55          # coarse window confidence; set from the negative control (see control())
FILLER = {"um", "uh", "uhm", "hmm", "mm", "like", "okay", "ok", "so", "well", "yeah", "you", "know", "i", "mean", "and"}
CLERK = re.compile(r"\b(cause number|case number|docket|calling the case|raise your right hand|swear|sworn|"
                   r"state your name|for the record|is that correct)\b")
LAWYER = re.compile(r"\b(your honor|my client|the state|defense|counsel|we would ask|we'd ask|objection|"
                    r"motion|plea|recommend|recommendation|probation officer|the officer|bond|attorney)\b")
SENTENCE = re.compile(r"\b((\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|"
                      r"thirty|forty|fifty|sixty|ninety|life)\s+(year|years|month|months|day|days)|prison|"
                      r"penitentiary|tdc|tdcj|state jail|county jail|jail|revok\w*|sentenc\w*|deferred|"
                      r"adjudicat\w*|custody|remand\w*|in custody|take him|take her|no bond|denied)\b")


def wpercentile(vals, weights, qs):
    v = np.asarray(vals, float)
    w = np.asarray(weights, float)
    ok = ~np.isnan(v)
    v, w = v[ok], w[ok]
    if len(v) == 0:
        return [None] * len(qs)
    o = np.argsort(v)
    v, w = v[o], w[o]
    cw = np.cumsum(w) - 0.5 * w
    cw /= w.sum()
    return [float(np.interp(q, cw, v)) for q in qs]


def excerpt_wav(src, file_t0, dur, out):
    out = Path(out)
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{file_t0:.6f}", "-t", f"{dur:.6f}", "-i", str(src),
             "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(out)])
    return out


def speakers_for(wav, words):
    """'boyd' / 'other' / None per source word, from Boyd's voice reference
    (src/boydclips/diarize.py: ECAPA windows, voice_windows)."""
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from boydclips import diarize
        ref = diarize.load_voice_reference()
        if ref is None:
            return [None] * len(words), "no config/boyd_voice_reference.npy"
        dur = len(decode(wav, 16000)) / 16000.0
        cen, X = diarize._ecapa_windows(Path(wav), 0.0, (0.0, dur))
        if len(cen) == 0:
            return [None] * len(words), "no speech windows"
        labels, rec = diarize.voice_windows(X, ref)
        out = []
        for w in words:
            m = (w["s"] + w["e"]) / 2
            i = int(np.argmin(np.abs(cen - m)))
            lab = str(labels[i]) if abs(cen[i] - m) < 0.6 else None
            out.append({"boyd": "boyd", "other": "other"}.get(lab.lower() if lab else "", lab))
        return out, rec.get("method")
    except Exception as e:  # noqa: BLE001
        return [None] * len(words), f"speaker labels unavailable: {str(e)[:120]}"


def analyze_pair(short_mp4, src_media, file_t0, span, cache_dir, meta=None, want_picture=True,
                 thr=None, known_src_words=None):
    """Full reverse edit of one Short against one source.
    file_t0: stream time of src_media's t=0. span: (a, b) stream seconds to search.
    Every source time below is STREAM time (base + excerpt clock)."""
    thr = NCC_THR if thr is None else thr
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    a, b = span
    base = a
    wav = excerpt_wav(src_media, a - file_t0, b - a, cache_dir / f"src_{int(a)}_{int(b)}.wav")
    ysh = decode(short_mp4, SR)
    ysrc = decode(wav, SR)
    ysh16 = decode(short_mp4, CSR)
    ysrc16 = decode(wav, CSR)
    dur = len(ysh) / SR
    res = coarse(ysh16, ysrc16)
    nonsilent = [r for r in res if not r["silent"]]
    conf = [r for r in nonsilent if r["c"] and r["c"][0][0] >= thr]
    frac = len(conf) / max(1, len(nonsilent))
    stretch = 1.0
    if frac < 0.5:
        best = (frac, 1.0, res)
        for s in (1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 0.95):
            r2 = coarse(ysh16, ysrc16, stretch=s)
            ns = [r for r in r2 if not r["silent"]]
            f2 = len([r for r in ns if r["c"] and r["c"][0][0] >= thr]) / max(1, len(ns))
            if f2 > best[0] + 0.1:
                best = (f2, s, r2)
        frac, stretch, res = best
    runs = runs_from_coarse(res, thr)
    out = {"meta": meta or {}, "duration_s": dur, "span": [a, b], "coarse": {
        "windows": len(res), "nonsilent": len(nonsilent), "confident_frac": round(frac, 3),
        "stretch": stretch, "max_ncc": max([r["c"][0][0] for r in nonsilent if r["c"]] or [0.0])}}
    if not runs or frac < 0.2:
        out["ok"] = False
        out["why"] = f"no confident audio match (confident windows {frac:.0%}, max ncc {out['coarse']['max_ncc']:.2f})"
        return out
    if stretch != 1.0:
        out["ok"] = False
        out["why"] = f"speed change ~x{stretch}: coarse match only, no sample alignment"
        out["runs"] = runs
        return out
    # fine per run
    pieces = []
    for r in runs:
        t0 = max(0.0, r["t0"] - 0.25)
        t1 = min(dur, r["t1"] + 0.25)
        f = fine_piece(ysh, ysrc, t0, t1, r["o"])
        if f is None:
            continue
        pieces.append({"t0c": r["t0"], "t1c": r["t1"], "coarse_o": r["o"], "ncc": r["ncc"], **f})
    # a run the waveform does not confirm is a coarse false match (a generic
    # stretch of speech-shaped spectrum): drop it
    best_evar = max([p["evar"] for p in pieces] or [0.0])
    best_sharp = max([p["sharp"] for p in pieces] or [0.0])
    if pieces:
        trusted = [p["gain"] for p in pieces if p["sharp"] >= 2.5 and p["evar"] >= EVAR_MIN and p["gain"] > 0]
        gmed = float(np.median(trusted)) if trusted else 0.0
        pieces = [p for p in pieces if gmed > 0 and p["sharp"] >= 2.5 and p["gain"] > 0 and p["evar"] >= EVAR_MIN
                  and abs(20 * math.log10(p["gain"] / gmed)) < 12]
    if not pieces:
        out["ok"] = False
        out["why"] = (f"coarse matches ({len(runs)} runs) not confirmed by the 48 kHz waveform "
                      f"(best piece explains {best_evar:.0%} of the Short's energy, GCC sharpness {best_sharp:.1f}; "
                      f"needs >= {EVAR_MIN:.0%} and 2.5) - music bed, pitch/speed processing, or a different recording")
        return out
    # a run whose fine offset agrees with its neighbour is the same piece
    merged = []
    for p in pieces:
        if merged and abs(p["o"] - merged[-1]["o"]) < 0.002:
            merged[-1]["t1c"] = p["t1c"]
        else:
            merged.append(p)
    pieces = merged
    # edges
    edges = []
    for i, p in enumerate(pieces):
        if i == 0:
            e = edge_one(ysh, ysrc, p, head=True, dur=dur)
            p["start"] = e["t"] if e else max(0.0, p["t0c"] - 0.3)
            p["start_amb_ms"] = e["amb_ms"] if e else None
            p["fade_in_ms"] = e["fade_ms"] if e else None
        if i + 1 < len(pieces):
            q = pieces[i + 1]
            lo, hi = max(0.0, p["t1c"] - 0.35), min(dur, q["t0c"] + 0.35)
            ea = edge_one(ysh, ysrc, p, head=False, dur=dur, lo=lo, hi=hi)
            eb = edge_one(ysh, ysrc, q, head=True, dur=dur, lo=lo, hi=hi)
            ta = ea["t"] if ea else p["t1c"] + 0.3
            tb = eb["t"] if eb else q["t0c"] - 0.3
            ins = explained(ysh, ysrc, p, q, min(ta, tb), max(ta, tb))
            if ins is not None and tb < ta:
                ins = "overlap: both pieces audible together (mixed / long crossfade)"
            if ins is None:
                ef = edge_fit(ysh, ysrc, p, q, max(0.0, min(ta, tb) - 0.3), min(dur, max(ta, tb) + 0.3))
                if ef is None:
                    continue
                p["end"] = ef["a_end"] if ef.get("a_end") is not None else ef["cut_t"]
                q["start"] = ef["b_start"] if ef.get("b_start") is not None else ef["cut_t"]
                p["end_amb_ms"] = q["start_amb_ms"] = ef["amb_ms"]
                edges.append({"i": i, **ef, "inserted_s": 0.0, "inserted": None})
            else:
                p["end"], q["start"] = ta, tb
                p["end_amb_ms"] = ea["amb_ms"] if ea else None
                q["start_amb_ms"] = eb["amb_ms"] if eb else None
                edges.append({"i": i, "cut_t": ta, "amb_ms": _amb_max(ea, eb), "a_end": ta, "b_start": tb,
                              "fade_out_ms": ea["fade_ms"] if ea else None, "fade_in_ms": eb["fade_ms"] if eb else None,
                              "overlap_ms": None, "inserted_s": tb - ta, "inserted": ins})
        if i == len(pieces) - 1:
            e = edge_one(ysh, ysrc, p, head=False, dur=dur)
            p["end"] = e["t"] if e else min(dur, p["t1c"] + 0.3)
            p["end_amb_ms"] = e["amb_ms"] if e else None
            p["fade_out_ms"] = e["fade_ms"] if e else None
    for p in pieces:
        p["src_start"] = base + p["start"] + p["o"]
        p["src_end"] = base + p["end"] + p["o"]
    out["pieces"] = [{"short_start": round(p["start"], 4), "short_end": round(p["end"], 4),
                      "src_start": round(p["src_start"], 4), "src_end": round(p["src_end"], 4),
                      "len_s": round(p["end"] - p["start"], 3), "offset_s": round(p["o"] + base, 5),
                      "offset_spread_ms": None if p["spread_ms"] is None else round(p["spread_ms"], 3),
                      "gcc_sharpness": round(p["sharp"], 2), "ncc": round(p["ncc"], 3),
                      "explained": round(p["evar"], 3),
                      "speed_drift_ppm": None if p["drift"] is None else round(p["drift"] * 1e6, 1),
                      "gain_db": round(20 * math.log10(max(abs(p["gain"]), 1e-9)), 2),
                      "residual_db": round(p["resid_db"], 1),
                      "start_amb_ms": p.get("start_amb_ms"), "end_amb_ms": p.get("end_amb_ms")}
                     for p in pieces]
    out["edges"] = edges
    out["ok"] = True
    # acoustic classes on the source excerpt (for word ends / onsets)
    ac = acoustic(ysrc)
    ac_sh = acoustic(ysh)
    # words
    sw = known_src_words if known_src_words is not None else whisper_words(wav, cache_dir / f"src_words_{int(a)}_{int(b)}.json")
    spk, spk_method = speakers_for(wav, sw) if sw else ([], "no words")
    for w, s_ in zip(sw, spk):
        w["spk"] = s_
    out["speaker_method"] = spk_method
    out["src_words"] = [{"t": round(base + w["s"], 3), "e": round(base + w["e"], 3), "w": w["w"], "spk": w.get("spk")}
                        for w in sw]
    out["cuts"] = cut_craft(out, pieces, ac, base, sw)
    first = min(pieces, key=lambda p: p["start"])
    last = max(pieces, key=lambda p: p["end"])
    on_v, inside = voice_onset_after(ac, first["src_start"] - base)
    ht = {"first_in_lands_on": class_name(cls_at(ac, first["src_start"] - base + 0.004)),
          "last_out_lands_on": class_name(cls_at(ac, last["src_end"] - base - 0.004))}
    if on_v is not None:
        ht["head_before_first_onset_ms"] = round(((on_v - (first["src_start"] - base)) if not inside else -((first["src_start"] - base) - on_v)) * 1000, 1)
    end_v, inside = voice_end_before(ac, last["src_end"] - base)
    if end_v is not None:
        ht["tail_after_last_voice_ms"] = round((((last["src_end"] - base) - end_v) if not inside else -(end_v - (last["src_end"] - base))) * 1000, 1)
    ht["fade_in_first_ms"] = first.get("fade_in_ms")
    ht["fade_out_last_ms"] = last.get("fade_out_ms")
    out["head_tail"] = ht
    out["nonsource"] = nonsource_regions(res, pieces, ysh, thr, dur)
    if want_picture:
        try:
            pr = probe(short_mp4)
            vs = [s for s in pr["streams"] if s["codec_type"] == "video"]
            fr = vs[0].get("avg_frame_rate") or vs[0]["r_frame_rate"]
            nu, de = fr.split("/")
            fps = float(nu) / float(de)
            pic = picture(short_mp4, fps)
            out["picture"] = picture_events(pic)
            out["captions"] = caption_events(pic)
            out["picture"]["fps"] = fps
            out["picture"]["size"] = [vs[0].get("width"), vs[0].get("height")]
        except Exception as e:  # noqa: BLE001
            out["picture_error"] = str(e)[:300]
    out["sound"] = loudness(short_mp4)
    return out


def _amb_max(*es):
    v = [e["amb_ms"] for e in es if e and e.get("amb_ms") is not None]
    return max(v) if len(v) == len(es) else None


def _word_at(sw, base, t, before=True):
    """Source word (stream clock) ending at/before t (before) or starting at/after t."""
    best = None
    for w in sw:
        ws, we = base + w["s"], base + w["e"]
        if before and ws <= t + 0.05:
            best = w
        if not before and we >= t - 0.05:
            return w
    return best


def cut_craft(out, pieces, ac, base, sw):
    cuts = []
    kept_toks = []
    for p in pieces:
        for w in sw:
            if p["src_start"] - 0.05 <= base + (w["s"] + w["e"]) / 2 <= p["src_end"] + 0.05:
                kept_toks += norm_tokens(w["w"])
    kept_bi = set(zip(kept_toks, kept_toks[1:]))
    pic = None
    for i in range(len(pieces) - 1):
        p, q = pieces[i], pieces[i + 1]
        e = next((x for x in out["edges"] if x["i"] == i), {})
        o_u = p["src_end"] - base          # excerpt clock
        i_u = q["src_start"] - base
        end_v, inside_o = voice_end_before(ac, o_u)
        on_v, inside_i = voice_onset_after(ac, i_u)
        c = {"short_t": round(e.get("cut_t", p["end"]), 4), "src_out": round(p["src_end"], 4), "src_in": round(q["src_start"], 4),
             "ambiguity_ms": None if e.get("amb_ms") is None else round(e["amb_ms"], 1),
             "inserted_s": round(e.get("inserted_s", 0.0), 3)}
        if end_v is not None:
            c["out_after_word_end_ms"] = round((-(end_v - o_u) if inside_o else (o_u - end_v)) * 1000, 1)
        if on_v is not None:
            c["in_before_onset_ms"] = round((-(i_u - on_v) if inside_i else (on_v - i_u)) * 1000, 1)
        # whisper word boundaries around each edit point (+-50 ms class accuracy)
        pw = [w for w in sw if w["e"] <= o_u + 0.03]
        nw_ = [w for w in sw if w["s"] >= o_u - 0.03]
        if pw:
            c["out_after_whisper_word_end_ms"] = round((o_u - pw[-1]["e"]) * 1000, 1)
        if nw_:
            c["out_before_next_whisper_word_ms"] = round((nw_[0]["s"] - o_u) * 1000, 1)
        nwi = [w for w in sw if w["s"] >= i_u - 0.03]
        pwi = [w for w in sw if w["e"] <= i_u + 0.03]
        if nwi:
            c["in_before_whisper_word_ms"] = round((nwi[0]["s"] - i_u) * 1000, 1)
        if pwi:
            c["in_after_prev_whisper_word_end_ms"] = round((i_u - pwi[-1]["e"]) * 1000, 1)
        c["out_lands_on"] = class_name(cls_at(ac, o_u - 0.004))
        c["in_lands_on"] = class_name(cls_at(ac, i_u + 0.004))
        # the pause as the source had it on each side
        nxt, _ = voice_onset_after(ac, o_u)
        prv, _ = voice_end_before(ac, i_u)
        if end_v is not None and nxt is not None and not inside_o:
            c["src_pause_after_out_ms"] = round((nxt - end_v) * 1000, 1)
        if prv is not None and on_v is not None and not inside_i:
            c["src_pause_before_in_ms"] = round((on_v - prv) * 1000, 1)
        if "out_after_word_end_ms" in c and "in_before_onset_ms" in c:
            c["join_pause_ms"] = round(max(0.0, c["out_after_word_end_ms"]) + max(0.0, c["in_before_onset_ms"])
                                       + 1000 * c["inserted_s"], 1)
        c["curve"] = e.get("curve") or ("inserted: " + e["inserted"] if e.get("inserted") else None)
        c["fade_out_ms"] = None if e.get("fade_out_ms") is None else round(e["fade_out_ms"], 1)
        c["fade_in_ms"] = None if e.get("fade_in_ms") is None else round(e["fade_in_ms"], 1)
        c["overlap_ms"] = None if e.get("overlap_ms") is None else round(e["overlap_ms"], 1)
        removed = q["src_start"] - p["src_end"]
        c["removed_s"] = round(removed, 3)
        c["reorder"] = removed < -0.3
        rw = [w for w in sw if p["src_end"] - 0.02 <= base + (w["s"] + w["e"]) / 2 <= q["src_start"] + 0.02] if removed > 0 else []
        c["removed_words"] = " ".join(w["w"] for w in rw)
        spk = Counter(w.get("spk") for w in rw if w.get("spk"))
        c["removed_speakers"] = dict(spk)
        lw = _word_at(sw, base, p["src_end"], before=True)
        nw = _word_at(sw, base, q["src_start"], before=False)
        c["last_word"] = lw["w"] if lw else None
        c["next_word"] = nw["w"] if nw else None
        c["label"] = removal_label(c, rw, kept_bi)
        cuts.append(c)
    return cuts


def removal_label(c, rw, kept_bi):
    if c["reorder"]:
        return "reorder"
    toks = [t for w in rw for t in norm_tokens(w["w"])]
    if not toks:
        return "pause" if c["removed_s"] < 3.0 else "dead air"
    txt = " ".join(toks)
    if all(t in FILLER for t in toks):
        return "filler"
    bi = list(zip(toks, toks[1:]))
    if bi and sum(1 for x in bi if x in kept_bi) / len(bi) >= 0.5:
        return "repeat"
    if c["removed_s"] > 45:
        return "second exchange skipped"
    if CLERK.search(txt):
        return "clerk/procedure"
    spk = c["removed_speakers"]
    boyd = spk.get("boyd", 0)
    other = spk.get("other", 0)
    if LAWYER.search(txt) and other >= boyd:
        return "lawyer"
    if boyd > other * 2:
        return "boyd aside"
    if other > boyd * 2:
        return "other speaker (defendant/lawyer)"
    return "crosstalk/mixed"


def nonsource_regions(res, pieces, ysh, thr, dur):
    """Non-silent stretches of the Short that no piece explains: music, sfx,
    voice-over, end card."""
    cover = [(p["start"], p["end"]) for p in pieces]
    bad = []
    for r in res:
        if r["silent"]:
            continue
        if any(s - 0.05 <= r["t"] <= e + 0.05 for s, e in cover):
            continue
        bad.append(r["t"])
    regs = []
    for t in bad:
        if regs and t - regs[-1][1] <= 0.15:
            regs[-1][1] = t
        else:
            regs.append([t, t])
    out = []
    for s, e in regs:
        s, e = max(0.0, s - 0.3), min(dur, e + 0.3)
        for ps, pe in cover:                       # never inside a piece
            if ps <= s < pe:
                s = pe
            if ps < e <= pe:
                e = ps
        if e - s < 0.05:
            continue
        seg = ysh[int(s * SR):int(e * SR)]
        rms = 20 * math.log10(float(np.sqrt(np.mean(seg ** 2))) + 1e-9) if len(seg) else None
        if rms is None or rms < -60:
            continue
        out.append({"t0": round(s, 2), "t1": round(e, 2), "rms_dbfs": round(rms, 1)})
    return out


# ---------------------------------------------------------------- per-Short summary

def summarize(r):
    """Story + craft summary of one analyzed Short (fills r['summary'])."""
    P = r.get("pieces") or []
    dur = r["duration_s"]
    cuts = r.get("cuts") or []
    sw = r.get("src_words") or []
    s = {"n_pieces": len(P), "duration_s": round(dur, 2)}
    lens = [p["len_s"] for p in P]
    real_cuts = [c for c in cuts if abs(c["removed_s"]) > 0.02 or c["inserted_s"] > 0.02]
    s["n_cuts"] = len(real_cuts)
    s["cuts_per_10s"] = round(10 * len(real_cuts) / max(dur, 1e-6), 2)
    ts = sorted(c["short_t"] for c in real_cuts)
    s["max_cuts_in_10s"] = max((sum(1 for y in ts if x <= y < x + 10) for x in ts), default=0)
    if lens:
        s.update(median_piece_s=round(float(np.median(lens)), 2), min_piece_s=round(min(lens), 2),
                 max_piece_s=round(max(lens), 2), pieces_under_1_8s=sum(1 for x in lens[:-1] if x < 1.8))
    s["kept_source_s"] = round(sum(lens), 2)
    s["removed_s"] = round(sum(c["removed_s"] for c in real_cuts if c["removed_s"] > 0), 2)
    s["source_span_s"] = round(max(p["src_end"] for p in P) - min(p["src_start"] for p in P), 2) if P else None
    s["reordered"] = any(c["reorder"] for c in cuts)
    s["chronological"] = not s["reordered"]
    s["removal_labels"] = dict(Counter(c["label"] for c in real_cuts))
    s["removed_by_label_s"] = {k: round(sum(c["removed_s"] for c in real_cuts if c["label"] == k and c["removed_s"] > 0), 2)
                               for k in s["removal_labels"]}
    # opening
    if P:
        first = min(P, key=lambda p: p["short_start"])
        fw = [w for w in sw if w["t"] >= first["src_start"] - 0.05 and w["t"] < first["src_end"]]
        prev = [w for w in sw if w["t"] < first["src_start"] - 0.05]
        s["open_words"] = " ".join(w["w"] for w in fw[:14])
        s["open_speaker"] = fw[0]["spk"] if fw else None
        s["open_mid_sentence"] = bool(prev and first["src_start"] - prev[-1]["e"] < 0.35
                                      and not re.search(r"[.?!]$", prev[-1]["w"]))
        s["open_is_question"] = bool(fw and any(w["w"].endswith("?") for w in fw[:25]))
        # position of the in-point inside Boyd's turn
        if fw and fw[0].get("spk") == "boyd":
            k = sw.index(fw[0])
            j = k
            while j > 0 and sw[j - 1].get("spk") == "boyd" and sw[j]["t"] - sw[j - 1]["e"] < 1.5:
                j -= 1
            s["open_s_into_boyd_turn"] = round(fw[0]["t"] - sw[j]["t"], 2)
        s["open_kind"] = ("teaser" if s["reordered"] and first is not P[0] else
                          ("boyd question" if s["open_speaker"] == "boyd" and s["open_is_question"] else
                           "boyd statement" if s["open_speaker"] == "boyd" else
                           "defendant/other" if s["open_speaker"] == "other" else "unknown speaker"))
        last = max(P, key=lambda p: p["short_end"])
        lw = [w for w in sw if last["src_start"] - 0.05 <= (w["t"] + w["e"]) / 2 < last["src_end"]]
        tail = [w for w in lw if w["t"] >= last["src_end"] - 8.0]
        txt = " ".join(w["w"] for w in tail)
        s["last_words"] = " ".join(w["w"] for w in lw[-16:])
        lastspk = lw[-1]["spk"] if lw else None
        s["end_speaker"] = lastspk
        norm = " ".join(norm_tokens(txt))
        s["end_kind"] = ("sentence/consequence" if SENTENCE.search(norm) else
                         "question" if lw and lw[-1]["w"].endswith("?") else
                         "reaction (not Boyd)" if lastspk == "other" else
                         "burn/statement (Boyd)" if lastspk == "boyd" else "statement (speaker unknown)")
        ht = r.get("head_tail") or {}
        s["tail_after_last_word_ms"] = ht.get("tail_after_last_voice_ms")
        s["head_before_first_word_ms"] = ht.get("head_before_first_onset_ms")
        s["after_last_piece_s"] = round(dur - last["short_end"], 2)
    return s


# ---------------------------------------------------------------- rival run

def analyze_short(row, loc, force=False):
    sid = row["id"]
    d = short_dir(sid)
    res_p = d / "result.json"
    if res_p.exists() and not force:
        return jload(res_p)
    mp4 = fetch_short(sid)
    if not loc.get("ok"):
        r = {"id": sid, "ok": False, "why": loc.get("why"), "meta": row, "locate": loc}
        jdump(r, res_p)
        return r
    a = max(0.0, loc["start_s"] - 60.0)
    b = loc["end_s"] + 60.0
    if b - a > 1500:
        r = {"id": sid, "ok": False, "why": f"source span too wide ({b - a:.0f} s) - a compilation?", "meta": row, "locate": loc}
        jdump(r, res_p)
        return r
    src, t0, how = source_audio(loc["video_id"], a, b)
    if how.startswith("yt-dlp"):
        a, b = t0, t0 + len(decode(src, 8000)) / 8000.0 - 0.05
        t0_file = t0
    else:
        t0_file = t0
    # source words: the stream's own auto-caption words (local, instant),
    # moved 0.2 s earlier (they run late; short_align measured +0.2 s median)
    # and given an end at the next word. The millisecond craft never uses
    # these times - it uses the waveform; words only name and label.
    sw = None
    if not os.environ.get("REVERSE_EDIT_WHISPER_SOURCE"):
        tj = jload(ROOT / "work" / loc["video_id"] / f"{loc['video_id']}.transcript.json") or {}
        cw = [w for w in tj.get("words") or [] if a - 1 <= float(w["t"]) <= b + 1]
        if len(cw) > 20:
            sw = []
            for k, w in enumerate(cw):
                t = float(w["t"]) - 0.2 - a
                nxt = float(cw[k + 1]["t"]) - 0.2 - a if k + 1 < len(cw) else t + 0.4
                sw.append({"s": round(t, 3), "e": round(min(nxt, t + 1.2), 3), "w": w["w"]})
    r = analyze_pair(mp4, src, t0_file, (a, b), d, meta=row, known_src_words=sw)
    if not r.get("ok") and sw:
        r["word_level"] = word_level(jload(short_dir(sid) / "short_words.json") or [], sw, a)
        if r["word_level"].get("speed") and abs(r["word_level"]["speed"] - 1.0) >= 0.03:
            r["why"] = (f"sped up x{r['word_level']['speed']:.2f} (word-level fit) - the waveform cannot be sample-aligned; "
                        f"word-level pieces only (+-0.2 s)")
    r["src_words_from"] = "stream auto-captions (-0.2 s)" if sw is not None else "faster-whisper large-v3 on the source excerpt"
    r["id"] = sid
    r["locate"] = loc
    r["source"] = {"video_id": loc["video_id"], "media": str(src.relative_to(ROOT)) if str(src).startswith(str(ROOT)) else str(src),
                   "t0_method": how}
    if r.get("ok"):
        r["t0_check"] = t0_check(r, loc["video_id"])
        r["summary"] = summarize(r)
        picture_craft(r, jload(short_dir(sid) / "short_words.json") or [])
    jdump(r, res_p)
    return r


def word_level(short_words, src_words, base):
    """Fallback when the waveform will not align (speed change, heavy
    processing): pair the Short's words with the source's by 4-word
    shingles, fit src = k * short + c over a grid of speeds k, and split
    the pairs into pieces of one c. Precision ~0.2 s (caption timing)."""
    st = [(norm_tokens(w["w"]), w["s"]) for w in short_words]
    st = [(t[0], x) for t, x in st if t]
    ss = [(norm_tokens(w["w"]), w["s"] + base) for w in src_words]
    ss = [(t[0], x) for t, x in ss if t]
    idx = defaultdict(list)
    for i in range(len(ss) - 3):
        idx[tuple(x[0] for x in ss[i:i + 4])].append(ss[i][1])
    pairs = []
    for i in range(len(st) - 3):
        for tsrc in idx.get(tuple(x[0] for x in st[i:i + 4]), []):
            pairs.append((st[i][1], tsrc))
    if len(pairs) < 6:
        return {"pairs": len(pairs)}
    best = None
    for k in np.arange(0.8, 1.61, 0.01):
        c = np.array([ts - k * t for t, ts in pairs])
        # the largest cluster of c within 0.3 s
        cs = np.sort(c)
        j, n_best = 0, 0
        for i in range(len(cs)):
            while cs[i] - cs[j] > 0.3:
                j += 1
            n_best = max(n_best, i - j + 1)
        if best is None or n_best > best[1]:
            best = (float(k), n_best)
    k = best[0]
    pts = sorted((t, ts - k * t) for t, ts in pairs)
    pieces = []
    for t, c in pts:
        if pieces and abs(c - pieces[-1]["c"]) <= 0.3:
            pieces[-1]["t1"] = t
            pieces[-1]["n"] += 1
        else:
            pieces.append({"t0": t, "t1": t, "c": c, "n": 1})
    pieces = [p for p in pieces if p["n"] >= 3]
    return {"pairs": len(pairs), "speed": round(k, 2), "inliers": best[1],
            "pieces": [{"short": [round(p["t0"], 2), round(p["t1"], 2)],
                        "src": [round(k * p["t0"] + p["c"], 2), round(k * p["t1"] + p["c"], 2)], "words": p["n"]} for p in pieces]}


def t0_check(r, vid):
    """Median (caption time - whisper time) for the same words: how far the
    excerpt clock is from the stream clock. Auto-captions run ~0.2 s late."""
    tp = ROOT / "work" / vid / f"{vid}.transcript.json"
    d = jload(tp) or {}
    cw = [(norm_tokens(w["w"]), float(w["t"])) for w in d.get("words") or []]
    cw = [(t[0], x) for t, x in cw if t]
    sw = r.get("src_words") or []
    a, b = r["span"]
    cw = [(w, t) for w, t in cw if a - 5 <= t <= b + 5]
    diffs = []
    j = 0
    for w in sw:
        tok = norm_tokens(w["w"])
        if not tok:
            continue
        for k in range(max(0, j - 20), min(len(cw), j + 40)):
            if cw[k][0] == tok[0] and abs(cw[k][1] - w["t"]) < 3.0:
                diffs.append(cw[k][1] - w["t"])
                j = k + 1
                break
    if len(diffs) < 10:
        return {"n": len(diffs)}
    return {"n": len(diffs), "caption_minus_whisper_median_s": round(float(np.median(diffs)), 3)}


def cmd_run(top, extra_rel=0, force=False, only=None):
    collect()
    rows = pick(top, extra_rel)
    if only:
        rows = [r for r in (jload(WORK / "candidates.json") or []) if r["id"] in only]
    log(f"analyzing {len(rows)} Shorts")
    toks = {}
    for r in rows:
        try:
            mp4 = fetch_short(r["id"])
        except Exception as e:  # noqa: BLE001
            log("  download failed", r["id"], str(e)[:160])
            continue
        w = whisper_words(mp4, short_dir(r["id"]) / "short_words.json")
        toks[r["id"]] = [t for x in w for t in norm_tokens(x["w"])]
    locp = WORK / "locate.json"
    loc = jload(locp, {}) or {}
    need = {k: v for k, v in toks.items() if k not in loc or force}
    if need:
        log(f"locating {len(need)} Shorts in the local transcripts")
        loc.update(locate_many(need))
        jdump(loc, locp)
    # source audio downloads are the slow part: fetch them 4 at a time first
    from concurrent.futures import ThreadPoolExecutor

    def _fetch(r):
        lc = loc.get(r["id"]) or {}
        if not lc.get("ok"):
            return
        a, b = max(0.0, lc["start_s"] - 60.0), lc["end_s"] + 60.0
        if b - a > 1500:
            return
        try:
            source_audio(lc["video_id"], a, b)
        except Exception as e:  # noqa: BLE001
            log("  source download failed", r["id"], str(e)[:160])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(_fetch, [r for r in rows if r["id"] in toks]))
    results = []
    for r in rows:
        if r["id"] not in toks:
            continue
        t = time.time()
        try:
            res = analyze_short(r, loc.get(r["id"], {"ok": False, "why": "not located"}), force=force)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            res = {"id": r["id"], "ok": False, "why": f"error: {str(e)[:200]}", "meta": r}
            jdump(res, short_dir(r["id"]) / "result.json")
        results.append(res)
        s = res.get("summary") or {}
        log(f"  {r['id']} {r['views']:>9} ok={res.get('ok')} pieces={s.get('n_pieces')} cuts/10s={s.get('cuts_per_10s')} "
            f"{'' if res.get('ok') else res.get('why')} ({time.time() - t:.0f}s)")
    return results


# ---------------------------------------------------------------- controls

OWN_DIR = ROOT / "out" / "review" / "2026-09-22_2ke8yWbgfnk_5258_v5-caption-side"
OWN_SRC = ROOT / "work" / "2ke8yWbgfnk" / "2ke8yWbgfnk_5258_5234.00-6163.00.mp4"
OWN_T0 = 5234.0
OWN_SPAN = (5594.0, 6100.0)


def _expected_from_plan(plan):
    exp, cum = [], 0.0
    for a, b in plan["segments"]:
        exp.append([cum, cum + b - a, a, b])
        cum += b - a
    merged = []
    for e in exp:
        if merged and abs(e[2] - merged[-1][3]) < 1e-3:
            merged[-1][1], merged[-1][3] = e[1], e[3]
        else:
            merged.append(list(e))
    return merged


def _ass_events(path):
    ev = []
    for line in open(path, encoding="utf-8", errors="replace"):
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        h, m_, s_ = parts[1].split(":")
        t = int(h) * 3600 + int(m_) * 60 + float(s_)
        txt = re.sub(r"\{[^}]*\}", "", parts[9]).strip()
        ev.append((t, txt))
    return ev


def _own_punch_truth(plan):
    """Short times where our render punched in: the start of each segment
    holding a beat with punch_in true (short_plan.json 'segment_punch' is
    stale in this render; the beats carry the flag)."""
    cum, starts = 0.0, []
    for a, b in plan["segments"]:
        starts.append((a, b, cum))
        cum += b - a
    out = []
    for bt in plan.get("beats") or []:
        if not bt.get("punch_in"):
            continue
        for a, b, c0 in starts:
            if a - 1e-3 <= bt["start_s"] < b:
                out.append({"t": round(c0, 3), "speaker": bt.get("punch_speaker"), "beat": bt.get("text", "")[:40]})
                break
    return out


def control_own():
    """Positive control: our own render, every cut known from short_plan.json."""
    plan = jload(OWN_DIR / "short_plan.json")
    r = analyze_pair(OWN_DIR / "short.mp4", OWN_SRC, OWN_T0, OWN_SPAN, WORK / "controls" / "own",
                     meta={"id": "OWN-2ke8yWbgfnk_5258_v5", "title": "our own Short (control)", "views": 0})
    exp = _expected_from_plan(plan)
    P = r.get("pieces") or []
    rows = []
    for e, p in zip(exp, P):
        rows.append({"expected_src": [round(e[2], 3), round(e[3], 3)], "found_src": [p["src_start"], p["src_end"]],
                     "err_src_start_ms": round((p["src_start"] - e[2]) * 1000, 2),
                     "err_src_end_ms": round((p["src_end"] - e[3]) * 1000, 2),
                     "expected_short": [round(e[0], 4), round(e[1], 4)], "found_short": [p["short_start"], p["short_end"]],
                     "offset_err_ms": round((p["offset_s"] - (e[2] - e[0])) * 1000, 3),
                     "offset_spread_ms": p["offset_spread_ms"]})
    const = float(np.median([x["offset_err_ms"] for x in rows])) if rows else None
    for x in rows:   # short-time error after removing the constant audio delay
        x["err_short_start_ms"] = round((x["found_short"][0] - x["expected_short"][0]) * 1000 + const, 2)
        x["err_short_end_ms"] = round((x["found_short"][1] - x["expected_short"][1]) * 1000 + const, 2)
    interior = [x["err_src_end_ms"] for x in rows[:-1]] + [x["err_src_start_ms"] for x in rows[1:]]
    fades = [(c.get("fade_out_ms"), c.get("fade_in_ms"), c.get("overlap_ms")) for c in r.get("cuts") or []]
    # captions: our ASS events -> card changes (text differs) vs highlight moves
    ass = _ass_events(OWN_DIR / "captions.ass")
    truth_cards, prev = [], None
    for t, txt in ass:
        plain = txt.upper()
        if plain != prev:
            truth_cards.append(t)
        prev = plain
    det = [e for e in (r.get("captions") or {}).get("events", []) if e["kind"] == "card"]
    det_all = (r.get("captions") or {}).get("events", [])
    cap_err = []
    for t in truth_cards:
        near = min(det_all, key=lambda e: abs(e["t"] - t)) if det_all else None
        if near is not None and abs(near["t"] - t) <= 0.1:
            cap_err.append((near["t"] - t) * 1000)
    pic = r.get("picture") or {}
    det_pc = sorted(set(round(t, 3) for t in pic.get("cuts", []) + pic.get("cuts_top", []) + pic.get("cuts_bot", [])))
    truth_pc = sorted(set([round(e[1], 3) for e in exp[:-1]] + [z["t"] for z in _own_punch_truth(plan)]))
    hit = [t for t in truth_pc if any(abs(t - d) <= 1.5 / 30 for d in det_pc)]
    fp = [d for d in det_pc if not any(abs(t - d) <= 1.5 / 30 for t in truth_pc + [z["t"] for z in pic.get("zooms") or []])]
    out = {"what": "own render 2ke8yWbgfnk_5258_v5 vs its source section; truth = short_plan.json segments",
           "picture_cut_detector": {"truth_changes_s": truth_pc, "detected_s": det_pc, "found": len(hit),
                                    "of": len(truth_pc), "false_positives_s": fp},
           "pieces_expected": len(exp), "pieces_found": len(P),
           "constant_audio_delay_ms": None if const is None else round(-const, 2),
           "interior_cut_src_err_ms": interior,
           "max_abs_interior_cut_err_ms": round(max(abs(x) for x in interior), 2) if interior else None,
           "rows": rows, "fades_found_ms": fades, "fades_rendered_ms": "15 ms afade out + 15 ms afade in at every non-contiguous join (render.py join_fade_s)",
           "captions": {"truth_events": len(ass), "truth_card_changes": len(truth_cards),
                        "detected_events": len(det_all), "detected_cards": len(det),
                        "truth_cards_with_detected_event_within_100ms": len(cap_err),
                        "event_minus_truth_ms_median": round(float(np.median(cap_err)), 1) if cap_err else None,
                        "event_minus_truth_ms_abs_p90": round(float(np.percentile(np.abs(cap_err), 90)), 1) if cap_err else None},
           "zooms_found": (r.get("picture") or {}).get("zooms"), "zooms_truth": _own_punch_truth(plan),
           "end_card_truth_s": 47.23}
    r["summary"] = summarize(r)
    jdump(r, WORK / "controls" / "own_result.json")
    return out, r


def control_negative():
    """Unrelated audio must not match: (1) another Boyd hearing (same judge,
    same Zoom room sound), (2) our own Short against a part of its stream it
    was NOT cut from, (3) a whoosh/gavel sfx + narration voice."""
    res = []
    other = sorted(glob.glob(str(ROOT / "work" / "*" / "*.section.json")))
    other = [o for o in other if "2ke8yWbgfnk" not in o]
    tests = []
    if other:
        sj = jload(other[0])
        mp4 = other[0][: -len(".section.json")]
        tmp = WORK / "controls" / "neg_other_hearing.wav"
        if not tmp.exists():
            run(["ffmpeg", "-v", "error", "-y", "-ss", "120", "-t", "60", "-i", mp4, "-vn", "-ac", "1", "-ar", str(SR), str(tmp)])
        tests.append(("another Boyd hearing (%s), 60 s" % Path(mp4).name, tmp, OWN_SRC, OWN_T0, OWN_SPAN))
    tests.append(("our own Short vs a stretch of the same stream it was not cut from", OWN_DIR / "short.mp4",
                  OWN_SRC, OWN_T0, (5250.0, 5640.0)))
    narr = sorted(glob.glob(str(ROOT / "assets" / "narration" / "**" / "*.wav"), recursive=True)
                  + glob.glob(str(ROOT / "assets" / "narration" / "**" / "*.mp3"), recursive=True))
    sfx = sorted(glob.glob(str(ROOT / "assets" / "sfx" / "clean" / "*.wav")))
    if narr or sfx:
        tmp = WORK / "controls" / "neg_sfx_narration.wav"
        if not tmp.exists():
            ins = (narr[:1] + sfx[:3])
            cmd = ["ffmpeg", "-v", "error", "-y"]
            for f in ins:
                cmd += ["-i", f]
            cmd += ["-filter_complex", "".join(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono[a{i}];" for i in range(len(ins)))
                    + "".join(f"[a{i}]" for i in range(len(ins))) + f"concat=n={len(ins)}:v=0:a=1[o]", "-map", "[o]", str(tmp)]
            run(cmd)
        tests.append(("narration voice + whoosh/gavel sfx", tmp, OWN_SRC, OWN_T0, OWN_SPAN))
    allmax = []
    for name, media, src, t0, span in tests:
        r = analyze_pair(media, src, t0, span, WORK / "controls" / "neg", want_picture=False, known_src_words=[])
        ysh16 = decode(media, CSR)
        wav = WORK / "controls" / "neg" / f"src_{int(span[0])}_{int(span[1])}.wav"
        co = coarse(ysh16, decode(wav, CSR))
        tops = [x["c"][0][0] for x in co if not x["silent"] and x["c"]]
        allmax += tops
        res.append({"test": name, "matched": bool(r.get("ok")), "why": r.get("why"),
                    "pieces": len(r.get("pieces") or []),
                    "window_ncc_p50": round(float(np.median(tops)), 3) if tops else None,
                    "window_ncc_p99": round(float(np.percentile(tops, 99)), 3) if tops else None,
                    "window_ncc_max": round(float(max(tops)), 3) if tops else None,
                    "confident_frac": r["coarse"]["confident_frac"]})
    return {"tests": res, "ncc_threshold": NCC_THR,
            "unrelated_window_ncc_p99_all": round(float(np.percentile(allmax, 99)), 3) if allmax else None}


SYN = {
    # audio pieces: (src_file_start, src_file_end) of OWN_SRC, in order, with the transition INTO the next
    "fps": 30,
    "pieces": [
        {"src": 421.0, "short": 0.0, "end": 250 / 30, "next": ("hard", 0)},
        {"src": 431.2, "short": 250 / 30, "end": None, "next": ("xfade", 40)},
        {"src": 440.0, "short": None, "end": 605 / 30, "next": ("seq", 30)},
        {"src": 402.0, "short": 605 / 30, "end": 710 / 30, "next": ("insert", 0.4)},
        {"src": 790.0, "short": 722 / 30, "end": 932 / 30, "next": None},
    ],
    "xfade_J": 425 / 30,
    "picture_cuts": [253 / 30, 422 / 30, 605 / 30, 710 / 30],   # J +100 ms, L -100 ms, sync, sync
    "zoom": {"t": 810 / 30, "scale": 1.15, "half": "bot"},
    "hold": 1.5,
}


def build_synthetic(out_dir):
    """A Short with known edits cut from OWN_SRC: a hard cut (picture 100 ms
    late: J-cut), a 40 ms linear crossfade (picture 100 ms early: L-cut), a
    30 ms + 30 ms sequential fade into a reordered (earlier) piece, 0.4 s of
    inserted non-source sweep, a 1.15x punch-in on the bottom tile, and a
    1.5 s freeze with digital silence at the end."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4 = out_dir / "synthetic.mp4"
    truth_p = out_dir / "synthetic_truth.json"
    if mp4.exists() and truth_p.exists():
        return mp4, jload(truth_p)
    y = decode(OWN_SRC, SR, t0=380.0, dur=440.0)          # file 380..820
    base = 380.0
    P = [dict(p) for p in SYN["pieces"]]
    J = SYN["xfade_J"]
    L = 0.040
    P[1]["end"] = J + L / 2
    P[2]["short"] = J - L / 2
    total = P[-1]["end"] + SYN["hold"]
    n = int(round(total * SR))
    outa = np.zeros(n)

    def put(p, fin=0.0, fout=0.0):
        s0, s1 = int(round(p["short"] * SR)), int(round(p["end"] * SR))
        j0 = int(round((p["src"] - base) * SR))
        seg = y[j0:j0 + (s1 - s0)].astype(np.float64).copy()
        if fin > 0:
            k = int(round(fin * SR))
            seg[:k] *= np.linspace(0, 1, k, endpoint=False)
        if fout > 0:
            k = int(round(fout * SR))
            seg[-k:] *= np.linspace(1, 0, k, endpoint=False)[::1]
        outa[s0:s0 + len(seg)] += seg

    put(P[0])
    put(P[1], fout=L)
    put(P[2], fin=L, fout=0.030)
    put(P[3], fin=0.030)
    put(P[4])
    t0i, t1i = int(round(P[3]["end"] * SR)), int(round(P[4]["short"] * SR))
    tt = np.arange(t1i - t0i) / SR
    f = 300 * (10 ** (tt / tt[-1]))          # 300 Hz -> 3 kHz sweep
    outa[t0i:t1i] = 0.12 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.hanning(len(tt))
    wav = out_dir / "synthetic_audio.wav"
    import wave
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(outa, -1, 1) * 32767).astype(np.int16).tobytes())
    # video: picture pieces in sync with their audio piece, cut at SYN picture_cuts
    pc = SYN["picture_cuts"]
    vb = [0.0] + pc + [P[-1]["end"]]
    offs = [p["src"] - p["short"] for p in P]
    fc = []
    for k in range(5):
        a_ = vb[k] + offs[k]
        b_ = vb[k + 1] + offs[k]
        fc.append(f"[0:v]trim=start={a_:.4f}:end={b_:.4f},setpts=PTS-STARTPTS,fps=30,split[l{k}][r{k}];"
                  f"[l{k}]crop=iw/2:ih:0:0,scale=720:640,setsar=1[t{k}];[r{k}]crop=iw/2:ih:iw/2:0,scale=720:640,setsar=1[b{k}];")
    z = SYN["zoom"]
    zt = z["t"] - vb[4]
    fc.append(f"[b4]split[b4a][b4b];[b4b]crop=iw/{z['scale']}:ih/{z['scale']},scale=720:640,setsar=1[b4z];"
              f"[b4a][b4z]overlay=0:0:enable='gte(t,{zt:.4f})'[b4o];")
    for k in range(5):
        fc.append(f"[t{k}][{'b4o' if k == 4 else f'b{k}'}]vstack=inputs=2[v{k}];")
    fc.append("".join(f"[v{k}]" for k in range(5)) + f"concat=n=5:v=1:a=0,tpad=stop_mode=clone:stop_duration={SYN['hold']}[vo]")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(OWN_SRC), "-i", str(wav), "-filter_complex", "".join(fc),
         "-map", "[vo]", "-map", "1:a", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-r", "30",
         "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.4f}", str(mp4)], timeout=1200)
    truth = {"pieces": [{"short": [p["short"], p["end"]], "src_stream": [OWN_T0 + p["src"], OWN_T0 + p["src"] + p["end"] - p["short"]]}
                        for p in P],
             "cuts": [{"at": P[0]["end"], "kind": "hard", "picture_offset_ms": (pc[0] - P[0]["end"]) * 1000},
                      {"at": J, "kind": "crossfade 40 ms linear", "picture_offset_ms": (pc[1] - J) * 1000},
                      {"at": P[2]["end"], "kind": "sequential fades 30 + 30 ms, reorder", "picture_offset_ms": (pc[2] - P[2]["end"]) * 1000},
                      {"at": P[3]["end"], "kind": "0.4 s inserted non-source sweep", "picture_offset_ms": (pc[3] - P[3]["end"]) * 1000}],
             "zoom": z, "hold_from": P[-1]["end"], "duration": total}
    jdump(truth, truth_p)
    return mp4, truth


def control_synthetic():
    mp4, truth = build_synthetic(WORK / "controls" / "synthetic")
    r = analyze_pair(mp4, OWN_SRC, OWN_T0, (5620.0, 6060.0), WORK / "controls" / "synthetic",
                     meta={"id": "SYNTHETIC", "title": "synthetic control", "views": 0})
    P = r.get("pieces") or []
    rows = []
    for tp in truth["pieces"]:
        best = min(P, key=lambda p: abs(p["src_start"] - tp["src_stream"][0])) if P else None
        if best is None:
            rows.append({"truth": tp, "found": None})
            continue
        rows.append({"truth_src": [round(x, 4) for x in tp["src_stream"]], "found_src": [best["src_start"], best["src_end"]],
                     "err_src_start_ms": round((best["src_start"] - tp["src_stream"][0]) * 1000, 2),
                     "err_src_end_ms": round((best["src_end"] - tp["src_stream"][1]) * 1000, 2),
                     "truth_short": [round(x, 4) for x in tp["short"]], "found_short": [best["short_start"], best["short_end"]]})
    cuts = r.get("cuts") or []
    pc = [c.get("picture_offset_ms") for c in cuts]
    pic = r.get("picture") or {}
    det_pc = sorted(set(round(t, 3) for t in pic.get("cuts", []) + pic.get("cuts_top", []) + pic.get("cuts_bot", [])))
    truth_pc = [round(t, 3) for t in SYN["picture_cuts"]] + [round(SYN["zoom"]["t"], 3)]
    hit = [t for t in truth_pc if any(abs(t - d) <= 1.5 / 30 for d in det_pc)]
    return {"what": "synthetic Short cut from the 2ke8yWbgfnk section with known edits (see SYN in tools/reverse_edit.py)",
            "picture_cut_detector": {"truth_changes_s": truth_pc, "detected_s": det_pc, "found": len(hit), "of": len(truth_pc),
                                     "false_positives_s": [d for d in det_pc if not any(abs(t - d) <= 1.5 / 30 for t in truth_pc)]},
            "truth": truth, "pieces_found": len(P), "rows": rows,
            "cuts_found": [{k: c.get(k) for k in ("short_t", "fade_out_ms", "fade_in_ms", "overlap_ms", "curve", "inserted_s",
                                                  "reorder", "picture_offset_ms", "picture_kind")} for c in cuts],
            "zooms_found": (r.get("picture") or {}).get("zooms"), "holds_found": (r.get("picture") or {}).get("holds"),
            "nonsource_found": r.get("nonsource")}, r


# ---------------------------------------------------------------- picture vs sound

def picture_craft(r, short_words):
    """Adds picture-vs-audio offsets to every cut, and word timing to zooms,
    caption events and the ending."""
    pic = r.get("picture")
    if not pic:
        return
    fps = pic.get("fps") or 30.0
    half = 500.0 / fps + 2.0
    allcuts = sorted(set([round(t, 4) for t in pic["cuts"] + pic["cuts_top"] + pic["cuts_bot"]]))
    anycut = sorted(set(allcuts + [round(t, 4) for t in pic.get("cuts_unmasked") or []]))
    used = set()
    for c in r.get("cuts") or []:
        t = c["short_t"]
        near = [x for x in allcuts if abs(x - t) <= 0.7] or [x for x in anycut if abs(x - t) <= 0.4]
        if not near:
            c["picture_offset_ms"], c["picture_kind"] = None, "no picture cut found"
            continue
        x = min(near, key=lambda v: abs(v - t))
        used.add(x)
        off = (x - t) * 1000
        c["picture_offset_ms"] = round(off, 1)
        c["picture_kind"] = "sync" if abs(off) <= half else ("J (audio leads)" if off > 0 else "L (picture leads)")
    r["picture"]["picture_only_cuts"] = [x for x in allcuts if x not in used
                                         and not any(abs(x - c["short_t"]) <= 0.7 for c in r.get("cuts") or [])]
    onsets = [(w["s"], w["w"]) for w in short_words]
    for z in pic.get("zooms") or []:
        t = z.get("t_land", z["t"])
        near = [o for o in onsets if abs(o[0] - t) <= 1.5]
        if near:
            o = min(near, key=lambda v: abs(v[0] - t))
            z["nearest_word"], z["vs_word_onset_ms"] = o[1], round((t - o[0]) * 1000, 1)
    cap = r.get("captions") or {}
    cards = [e for e in cap.get("events", []) if e["kind"] == "card" and not e["with_picture_cut"]]
    for e in cap.get("events", []):
        near = [o for o in onsets if abs(o[0] - e["t"]) <= 0.6]
        if near:
            o = min(near, key=lambda v: abs(v[0] - e["t"]))
            e["vs_word_onset_ms"] = round((e["t"] - o[0]) * 1000, 1)
            e["word"] = o[1]
    wpc = []
    for a_, b_ in zip(cards, cards[1:]):
        wpc.append(sum(1 for o in onsets if a_["t"] - 0.05 <= o[0] < b_["t"] - 0.05))
    cap["words_per_card_median"] = float(np.median(wpc)) if wpc else None
    ev = cap.get("events", [])
    cap["highlight_events_per_word"] = round(sum(1 for e in ev if e["kind"] == "highlight") / max(1, len(onsets)), 2)
    # ending
    P = r.get("pieces") or []
    if P:
        last = max(P, key=lambda p: p["short_end"])
        dur = r["duration_s"]
        end = {"last_source_audio_s": last["short_end"], "video_end_s": round(dur, 3)}
        lw = [w for w in short_words if w["s"] <= last["short_end"] + 0.05]
        if lw:
            end["last_word"] = lw[-1]["w"]
            end["last_word_end_s"] = lw[-1]["e"]
            end["video_end_after_last_word_ms"] = round((dur - lw[-1]["e"]) * 1000)
        holds = [h for h in pic.get("holds") or [] if h["t1"] >= dur - 0.2]
        if holds:
            end["freeze_from_s"] = round(holds[-1]["t0"], 3)
            end["freeze_s"] = round(dur - holds[-1]["t0"], 3)
        late_cuts = [x for x in allcuts if x > (lw[-1]["e"] if lw else last["short_end"]) - 0.3]
        if late_cuts:
            end["picture_change_after_last_word_s"] = round(late_cuts[0], 3)
        ns = [n_ for n_ in r.get("nonsource") or [] if n_["t1"] >= dur - 0.5]
        if ns:
            end["nonsource_audio_at_end_from_s"] = ns[-1]["t0"]
        r["ending"] = end


def speech_over_music(r):
    """Residual under each piece: a clean re-encode sits ~-20..-40 dB under
    the speech; a music bed or heavy processing lifts it."""
    P = r.get("pieces") or []
    if not P:
        return None
    w = [p["len_s"] for p in P]
    return round(float(np.average([p["residual_db"] for p in P], weights=w)), 1)


# ---------------------------------------------------------------- report

OUR_RULES = {
    "duration_s": (None, 180, "SPEC §4: no set length (Nathan 2026-09-28); output.short.max_duration_s 180 = YouTube's cap"),
    "max_cuts_in_10s": (None, 2, "payoff_editor pacing guard: max 2 cuts per 10 s"),
    "min_stretch_s": (1.8, None, "payoff_editor: no stretch between cuts under 1.8 s (one allowed)"),
    "chronological": (True, None, "SPEC §4 / payoff_editor: chronological, no reordered ideas"),
    "head_pad_ms": (50, None, "payoff_editor head_pad_s 0.05 before the first word"),
    "tail_pad_ms": (180, None, "payoff_editor tail_pad_s 0.18 after a line's last word"),
    "keep_gap_ms": (300, None, "payoff_editor: pauses > 1.2 s cut down to 0.3 s each side"),
    "final_tail_ms": (500, None, "payoff_editor final_tail_s 0.5 before the end card"),
    "join_fade_ms": (15, None, "render.py join_fade_s 0.015 afade out + in at every join"),
    "picture_audio": ("sync", None, "render.py cuts picture and audio at the same time (no J/L)"),
}


def build_examples(results):
    exd = RES / "examples"
    exd.mkdir(parents=True, exist_ok=True)
    keep = {r["id"] for r in results if r.get("ok")}
    for f in exd.glob("*.json"):            # a Short that no longer aligns loses its example
        if f.stem not in keep:
            f.unlink()
    for r in results:
        if not r.get("ok"):
            continue
        P = r["pieces"]
        a = min(p["src_start"] for p in P) - 20
        b = max(p["src_end"] for p in P) + 20
        words = [w for w in r.get("src_words") or [] if a <= w["t"] <= b]
        for w in words:
            w["kept"] = any(p["src_start"] - 0.02 <= (w["t"] + w["e"]) / 2 <= p["src_end"] + 0.02 for p in P)
        ex = {"id": r["id"], "url": f"https://www.youtube.com/shorts/{r['id']}",
              "channel": r["meta"].get("channel"), "title": r["meta"].get("title"),
              "views": r["meta"].get("views"), "views_rel_channel": r["meta"].get("views_rel"),
              "source": {"video_id": r["source"]["video_id"], "span": [round(a, 2), round(b, 2)],
                         "url": f"https://www.youtube.com/watch?v={r['source']['video_id']}&t={int(a)}"},
              "summary": r.get("summary"), "pieces": P, "cuts": r.get("cuts"),
              "ending": r.get("ending"), "picture": {k: (r.get("picture") or {}).get(k) for k in ("zooms", "layouts", "holds", "picture_only_cuts", "fps", "size")},
              "captions": {k: v for k, v in (r.get("captions") or {}).items() if k != "events"},
              "sound": r.get("sound"), "residual_under_speech_db": speech_over_music(r),
              "nonsource": r.get("nonsource"),
              "lines": _lines(words),
              "source_transcript": [{"t": w["t"], "e": w["e"], "w": w["w"], "spk": w.get("spk"), "kept": w["kept"]} for w in words]}
        kept_lines = [l_ for l_ in ex["lines"] if l_["status"] != "cut"]
        ex["opening_line"] = kept_lines[0] if kept_lines else None
        ex["ending_line"] = kept_lines[-1] if kept_lines else None
        ex["kept_intervals_src"] = [[p["src_start"], p["src_end"]] for p in P]
        ex["cut_intervals_src"] = [[c["src_out"], c["src_in"], c["label"]] for c in (r.get("cuts") or []) if c["removed_s"] > 0.02]
        jdump(ex, exd / f"{r['id']}.json")


def _lines(words, gap=0.6):
    """Source words -> lines: a new line at a sentence end, a speaker change
    or a pause >= gap. Each line says whether the Short kept it."""
    out, cur = [], []
    for w in words:
        if cur and (w["t"] - cur[-1]["e"] >= gap or (w.get("spk") and cur[-1].get("spk") and w.get("spk") != cur[-1].get("spk"))
                    or re.search(r"[.?!]$", cur[-1]["w"])):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    lines = []
    for ws in out:
        k = sum(1 for w in ws if w["kept"])
        spk = Counter(w.get("spk") for w in ws if w.get("spk")).most_common(1)
        lines.append({"t0": ws[0]["t"], "t1": ws[-1]["e"], "speaker": spk[0][0] if spk else None,
                      "text": " ".join(w["w"] for w in ws),
                      "status": "kept" if k == len(ws) else ("cut" if k == 0 else "partial"),
                      "kept_words": k, "words": len(ws)})
    return lines


def _dist(vals, weights=None, fmt="{:.0f}"):
    v = [x for x in vals if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not v:
        return "n/a", {}
    w = [1.0] * len(v) if weights is None else [wt for x, wt in zip(vals, weights) if x is not None and not (isinstance(x, float) and math.isnan(x))]
    q = wpercentile(v, w, [0.25, 0.5, 0.75])
    uq = [float(np.percentile(v, p)) for p in (25, 50, 75)]
    d = {"n": len(v), "views_weighted": {"p25": q[0], "median": q[1], "p75": q[2]}, "unweighted": {"p25": uq[0], "median": uq[1], "p75": uq[2]}}
    return (f"{fmt.format(q[1])} (IQR {fmt.format(q[0])}..{fmt.format(q[2])}; unweighted {fmt.format(uq[1])}; n={len(v)})"), d


def report(controls=None):
    rows = jload(WORK / "candidates.json") or []
    byid = {r["id"]: r for r in rows}
    results = []
    for f in sorted(glob.glob(str(WORK / "shorts" / "*" / "result.json"))):
        r = jload(f)
        if r and r.get("id") in byid:
            r["meta"] = {**byid[r["id"]], **{k: v for k, v in (r.get("meta") or {}).items() if k not in byid[r["id"]]}}
            results.append(r)
    for r in results:           # a Short is aligned only when the source explains most of it
        if r.get("ok"):
            cov = sum(p["len_s"] for p in r.get("pieces") or []) / max(r.get("duration_s") or 1, 1e-6)
            if cov < 0.5:
                r["ok"] = False
                r["why"] = (f"only {cov:.0%} of the Short matched the source at sample level "
                            f"(pieces {[p['len_s'] for p in r['pieces']]} s) - the rest is non-source or processed audio")
    ok = [r for r in results if r.get("ok")]
    for r in ok:
        r["summary"] = summarize(r)
        sw = jload(short_dir(r["id"]) / "short_words.json") or []
        picture_craft(r, sw)
    build_examples(ok)
    controls = controls or jload(RES / "controls.json") or {}
    # ---------- aggregate
    agg = {}
    V = lambda r: float(r["meta"].get("views") or 0)
    VR = lambda r: float(r["meta"].get("views_rel") or 0)
    def per_short(key):
        vals = [r["summary"].get(key) for r in ok]
        return vals, [V(r) for r in ok], [VR(r) for r in ok]
    lines = []
    L = lines.append
    L("# Rival Shorts, reverse-edited against the source stream")
    L("")
    L(f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `python tools/reverse_edit.py report` (spec/REVERSE_EDIT.md, pilot stage 1).")
    L("")
    cand = len(rows)
    L(f"- Candidates listed: {cand} Shorts on {len(set(r['channel_id'] for r in rows))} rival channels "
      f"({sum(1 for r in rows if r['boyd_title'])} with Boyd in the title). Analyzed: {len(results)}. "
      f"Aligned to the source: **{len(ok)}**.")
    L("- Views weight every statistic below (a Short with 6.3 M views counts 6.3 M times); the unweighted value is shown beside it "
      "so one giant does not hide the rest. `views_rel` = views / that channel's median Short.")
    L("")
    tv = sum(V(r) for r in ok) or 1
    one = [r for r in ok if r["summary"]["n_cuts"] == 0]
    durs = [r["summary"]["duration_s"] for r in ok]
    hts = [r.get("head_tail") or {} for r in ok]
    L("## Headline (computed)")
    L("")
    if ok:
        L(f"- **{len(one)}/{len(ok)} aligned Shorts ({100 * sum(V(r) for r in one) / tv:.0f}% of their views) are ONE continuous piece of the stream** - no interior cut at all.")
        L(f"- Length: views-weighted median {wpercentile(durs, [V(r) for r in ok], [0.5])[0]:.1f} s; {sum(1 for d in durs if 45 <= d <= 59)}/{len(ok)} fall inside the old 45-59 s window (retired 2026-09-28: no set length).")
        hb = [h.get("head_before_first_onset_ms") for h in hts]
        tb = [h.get("tail_after_last_voice_ms") for h in hts]
        L(f"- First frame vs the first voiced sound: median {np.median([x for x in hb if x is not None]):.0f} ms "
          f"({sum(1 for x in hb if x is not None and x < 0)}/{len([x for x in hb if x is not None])} start INSIDE sound); "
          f"last sample vs the last voiced sound: median {np.median([x for x in tb if x is not None]):.0f} ms "
          f"({sum(1 for x in tb if x is not None and x < 0)}/{len([x for x in tb if x is not None])} end inside sound). No head/tail fades: "
          f"{sum(1 for h in hts if not h.get('fade_in_first_ms'))}/{len(hts)} hard in, {sum(1 for h in hts if not h.get('fade_out_last_ms'))}/{len(hts)} hard out.")
        lu = [((r.get("sound") or {}).get("lufs_i"), (r.get("sound") or {}).get("true_peak_dbfs")) for r in ok]
        lu = [x for x in lu if x[0] is not None]
        if lu:
            L(f"- Loudness: median {np.median([x[0] for x in lu]):.1f} LUFS integrated, true peak median {np.median([x[1] for x in lu]):.1f} dBFS "
              f"({sum(1 for x in lu if x[1] > 0)}/{len(lu)} clip above 0 dBFS). Ours (control render): "
              f"{(co_ := (controls.get('own') or {}).get('sound') or {}).get('lufs_i')} LUFS, TP {co_.get('true_peak_dbfs')} dBFS.")
    L("")
    # controls
    L("## Method checks (controls)")
    L("")
    co = controls.get("own") or {}
    if co:
        L(f"- **Own-Short control** (our render 2ke8yWbgfnk_5258_v5, truth = short_plan.json): pieces {co.get('pieces_found')}/{co.get('pieces_expected')} found; "
          f"interior cut points in SOURCE time within **{co.get('max_abs_interior_cut_err_ms')} ms** (all: {co.get('interior_cut_src_err_ms')}); "
          f"fades found {co.get('fades_found_ms')} vs rendered 15 ms; our render's audio sits a constant {co.get('constant_audio_delay_ms')} ms late against its own timeline. "
          f"Captions: {co.get('captions', {}).get('truth_cards_with_detected_event_within_100ms')}/{co.get('captions', {}).get('truth_card_changes')} caption-card changes detected within 100 ms "
          f"(median {co.get('captions', {}).get('event_minus_truth_ms_median')} ms, p90 |err| {co.get('captions', {}).get('event_minus_truth_ms_abs_p90')} ms). Punch-ins found: {[(round(z['t'], 3), z['scale'], z['half']) for z in co.get('zooms_found') or []]} vs rendered {[(z['t'], z['speaker']) for z in co.get('zooms_truth') or []]} (config punch_zoom 1.08; the <1 steps are the zoom returning).")
    cn = controls.get("negative") or {}
    if cn:
        for t in cn.get("tests", []):
            L(f"- **Negative control** - {t['test']}: matched={t['matched']} (confident windows {t['confident_frac']:.0%}, window NCC median {t['window_ncc_p50']}, p99 {t['window_ncc_p99']}).")
        L(f"- Coarse window threshold NCC >= {cn.get('ncc_threshold')}; unrelated audio p99 = {cn.get('unrelated_window_ncc_p99_all')}. Every piece must also pass the 48 kHz waveform check (GCC-PHAT peak sharpness >= 2.5, gain within 12 dB of the Short's median).")
    cs = controls.get("synthetic") or {}
    if cs:
        errs = [x.get("err_src_start_ms") for x in cs.get("rows", []) if x.get("err_src_start_ms") is not None] + \
               [x.get("err_src_end_ms") for x in cs.get("rows", []) if x.get("err_src_end_ms") is not None]
        L(f"- **Synthetic control** (known hard cut, 40 ms crossfade, 30+30 ms fades, reorder, 0.4 s inserted sweep, J +100 ms / L -100 ms picture, 1.15x punch-in, 1.5 s freeze): "
          f"pieces {cs.get('pieces_found')}/{len(cs.get('truth', {}).get('pieces', []))}; piece-edge errors (ms) {errs}.")
        for c in cs.get("cuts_found", []):
            L(f"  - cut at {c.get('short_t')}: curve {c.get('curve')}, fade out/in {c.get('fade_out_ms')}/{c.get('fade_in_ms')} ms, overlap {c.get('overlap_ms')}, "
              f"inserted {c.get('inserted_s')} s, reorder {c.get('reorder')}, picture {c.get('picture_offset_ms')} ms ({c.get('picture_kind')})")
        L(f"  - zooms found: {cs.get('zooms_found')}; holds: {cs.get('holds_found')}; non-source: {cs.get('nonsource_found')}")
    L("")
    # per short table
    L("## Per Short")
    L("")
    L("| # | Short | channel | views | x chan | dur s | pieces | cuts/10s | max cuts/10s | median piece s | shortest s | removed s | chrono | opens on | ends on | removed (what) |")
    L("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|")
    for i, r in enumerate(sorted(ok, key=lambda r: -V(r)), 1):
        s = r["summary"]
        L(f"| {i} | [{r['id']}](https://www.youtube.com/shorts/{r['id']}) {r['meta'].get('title', '')[:40].replace('|', '/')} | {r['meta'].get('channel', '')[:18]} | "
          f"{int(V(r)):,} | {VR(r):.1f} | {s['duration_s']} | {s['n_pieces']} | {s['cuts_per_10s']} | {s['max_cuts_in_10s']} | "
          f"{s.get('median_piece_s')} | {s.get('min_piece_s')} | {s['removed_s']} | {'yes' if s['chronological'] else 'NO'} | "
          f"{s.get('open_kind')} | {s.get('end_kind')} | {', '.join(f'{k} {v}' for k, v in s['removal_labels'].items())} |")
    L("")
    fails = [r for r in results if not r.get("ok")]
    if fails:
        L("### Not aligned")
        L("")
        for r in sorted(fails, key=lambda r: -V(r)):
            wl = r.get("word_level") or {}
            extra = f" Word-level: speed x{wl.get('speed')}, {len(wl.get('pieces') or [])} pieces." if wl.get("speed") else ""
            L(f"- [{r['id']}](https://www.youtube.com/shorts/{r['id']}) ({int(V(r)):,} views, {r['meta'].get('channel', '')}): {r.get('why')}{extra}")
        L("")
    # distributions
    L("## Story edit, across Shorts (views-weighted median, IQR)")
    L("")
    for key, label, fmt in (("duration_s", "Length (s)", "{:.1f}"), ("n_pieces", "Pieces kept", "{:.0f}"),
                            ("cuts_per_10s", "Cuts per 10 s", "{:.2f}"), ("max_cuts_in_10s", "Most cuts in any 10 s", "{:.0f}"),
                            ("median_piece_s", "Median piece (s)", "{:.1f}"), ("min_piece_s", "Shortest piece (s)", "{:.2f}"),
                            ("removed_s", "Source removed inside the span (s)", "{:.1f}"), ("source_span_s", "Source span covered (s)", "{:.0f}"),
                            ("after_last_piece_s", "Short continues after the last source piece (s)", "{:.2f}"),
                            ("head_before_first_word_ms", "Head: first word starts after the in-point (ms)", "{:.0f}"),
                            ("open_s_into_boyd_turn", "Opening in-point, s into Boyd's turn", "{:.1f}"),
                            ("tail_after_last_word_ms", "Tail after the last word (ms, source audio)", "{:.0f}")):
        vals, w, wr = per_short(key)
        txt, d = _dist(vals, w, fmt)
        agg[key] = d
        L(f"- {label}: **{txt}**")
    for key, label in (("open_kind", "Opens on"), ("end_kind", "Ends on"), ("chronological", "Chronological")):
        c = Counter()
        cw = Counter()
        for r in ok:
            c[str(r["summary"].get(key))] += 1
            cw[str(r["summary"].get(key))] += V(r)
        tot = sum(cw.values()) or 1
        agg[key] = {k: {"n": c[k], "view_share": cw[k] / tot} for k in c}
        L(f"- {label}: " + ", ".join(f"{k} {c[k]} ({100 * cw[k] / tot:.0f}% of views)" for k in sorted(c, key=lambda k: -cw[k])))
    lab = Counter()
    labs = Counter()
    for r in ok:
        for c in r.get("cuts") or []:
            if abs(c["removed_s"]) > 0.02 or c.get("inserted_s", 0) > 0.02:
                lab[c["label"]] += 1
                labs[c["label"]] += max(0.0, c["removed_s"])
    L("- What the removed pieces were (count, seconds): " + ", ".join(f"{k} {lab[k]} ({labs[k]:.0f} s)" for k in sorted(lab, key=lambda k: -lab[k])))
    agg["removal_labels"] = {k: {"n": lab[k], "s": labs[k]} for k in lab}
    L("")
    # craft
    L("## Cut craft, per cut (views-weighted)")
    L("")
    allc = [(c, r) for r in ok for c in (r.get("cuts") or []) if abs(c["removed_s"]) > 0.02 or c.get("inserted_s", 0) > 0.02]
    cw = [V(r) for c, r in allc]
    pinned = [(c, r) for c, r in allc if c.get("ambiguity_ms") is not None and c["ambiguity_ms"] <= 5]
    L(f"- Cuts measured: {len(allc)}; junction pinned to <= 5 ms: {len(pinned)} (the rest sit in silence where the "
      f"switch cannot be pinned; their pause lengths are still exact).")
    for key, label in (("out_after_word_end_ms", "Out-point after the last word's acoustic end (ms; negative = clipped into the word)"),
                       ("in_before_onset_ms", "In-point before the next word's onset (ms; negative = starts inside the word)"),
                       ("join_pause_ms", "Pause heard at the join (ms)"),
                       ("src_pause_after_out_ms", "...the source's own pause at the out-point (ms)"),
                       ("src_pause_before_in_ms", "...the source's own pause at the in-point (ms)"),
                       ("fade_out_ms", "Audio fade-out (ms, 0 = hard)"), ("fade_in_ms", "Audio fade-in (ms)"),
                       ("picture_offset_ms", "Picture cut minus audio cut (ms; + = J-cut, audio first; picture detector UNVERIFIED on rival Shorts, see Picture editing)")):
        vals = [c.get(key) for c, r in allc]
        txt, d = _dist(vals, cw, "{:.0f}")
        agg["cut_" + key] = d
        L(f"- {label}: **{txt}**")
    for key, label in (("out_lands_on", "Out-point lands on"), ("in_lands_on", "In-point lands on"), ("picture_kind", "Picture vs sound (unverified)"),
                       ("curve", "Transition")):
        c = Counter()
        cv = Counter()
        for x, r in allc:
            c[str(x.get(key))] += 1
            cv[str(x.get(key))] += V(r)
        tot = sum(cv.values()) or 1
        agg["cut_" + key] = {k: {"n": c[k], "view_share": cv[k] / tot} for k in c}
        L(f"- {label}: " + ", ".join(f"{k} {c[k]} ({100 * cv[k] / tot:.0f}% of views)" for k in sorted(c, key=lambda k: -cv[k])))
    L("")
    L("### First in-point and last out-point of each Short (the edit every Short has)")
    L("")
    for key, label in (("head_before_first_onset_ms", "First frame before the first voiced sound (ms; negative = starts inside a word)"),
                       ("tail_after_last_voice_ms", "Last sample after the last voiced sound (ms; negative = stops inside a word)"),
                       ("fade_in_first_ms", "Fade-in at the head (ms)"), ("fade_out_last_ms", "Fade-out at the tail (ms)")):
        vals = [(r.get("head_tail") or {}).get(key) for r in ok]
        txt, d = _dist(vals, [V(r) for r in ok])
        agg["edge_" + key] = d
        L(f"- {label}: **{txt}**")
    for key, label in (("first_in_lands_on", "Head lands on"), ("last_out_lands_on", "Tail lands on")):
        c = Counter(str((r.get("head_tail") or {}).get(key)) for r in ok)
        L(f"- {label}: " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
    L("")
    L("### Every interior cut")
    L("")
    L("| Short | views | at s | removed s | label | out after word end ms | in before onset ms | join pause ms | fade out/in ms | curve | out lands on | in lands on | picture ms | pinned ms | removed words |")
    L("|---|---:|---:|---:|---|---:|---:|---:|---|---|---|---|---:|---:|---|")
    for c, r in sorted(allc, key=lambda x: (-V(x[1]), x[0]["short_t"])):
        L(f"| {r['id']} | {int(V(r)):,} | {c['short_t']:.3f} | {c['removed_s']} | {c['label']} | {c.get('out_after_word_end_ms')} | "
          f"{c.get('in_before_onset_ms')} | {c.get('join_pause_ms')} | {c.get('fade_out_ms')}/{c.get('fade_in_ms')} | {c.get('curve')} | "
          f"{c.get('out_lands_on')} | {c.get('in_lands_on')} | {c.get('picture_offset_ms')} | {c.get('ambiguity_ms')} | "
          f"{(c.get('removed_words') or '')[:80].replace('|', '/')} |")
    L("")
    # picture / captions / sound
    L("## Picture, captions, sound (per Short)")
    L("")
    L("| Short | views | size/fps | zooms (t s, scale, vs word ms) | picture-only cuts | caption band % | caption events: card/highlight | card vs word onset ms (median) | words/card | end: after last word ms, freeze s | LUFS | TP dBFS | residual under speech dB | non-source regions |")
    L("|---|---:|---|---|---:|---|---|---:|---:|---|---:|---:|---:|---|")
    zoom_d, capd, lufs = [], [], []
    for r in sorted(ok, key=lambda r: -V(r)):
        pic = r.get("picture") or {}
        cap = r.get("captions") or {}
        ev = cap.get("events", [])
        cards = [e for e in ev if e["kind"] == "card"]
        hl = [e for e in ev if e["kind"] == "highlight"]
        cdel = [e.get("vs_word_onset_ms") for e in cards if e.get("vs_word_onset_ms") is not None]
        capd += [(x, V(r)) for x in cdel]
        zs = pic.get("zooms") or []
        zoom_d += [(z.get("vs_word_onset_ms"), V(r)) for z in zs if z.get("vs_word_onset_ms") is not None]
        e = r.get("ending") or {}
        snd = r.get("sound") or {}
        if snd.get("lufs_i") is not None:
            lufs.append((snd["lufs_i"], V(r)))
        L(f"| {r['id']} | {int(V(r)):,} | {pic.get('size')}/{(pic.get('fps') or 0):.0f} | "
          + "; ".join(f"{z['t']:.2f} {z['kind']} x{z['scale']} {z['half']} {z.get('vs_word_onset_ms', '')}" for z in zs[:6])
          + f" | {len(pic.get('picture_only_cuts') or [])} | {cap.get('band_rows_pct')} | {len(cards)}/{len(hl)} | "
          f"{(np.median(cdel) if cdel else float('nan')):.0f} | {cap.get('words_per_card_median')} | "
          f"{e.get('video_end_after_last_word_ms')}, {e.get('freeze_s')} | {snd.get('lufs_i')} | {snd.get('true_peak_dbfs')} | "
          f"{speech_over_music(r)} | {len(r.get('nonsource') or [])} |")
    L("")
    txt, agg["zoom_vs_word_onset_ms"] = _dist([x for x, _ in zoom_d], [w for _, w in zoom_d])
    L(f"- Zoom lands vs nearest word onset (ms, negative = before the word): **{txt}**")
    txt, agg["caption_card_vs_word_onset_ms"] = _dist([x for x, _ in capd], [w for _, w in capd])
    L(f"- Caption card appears vs its word's onset (ms, negative = early): **{txt}**")
    txt, agg["lufs_i"] = _dist([x for x, _ in lufs], [w for _, w in lufs], "{:.1f}")
    L(f"- Integrated loudness (LUFS): **{txt}**")
    L("")
    # rules
    L("## Against our editor's rules")
    L("")
    L("| Our rule | What the aligned winners do (views-weighted) | Verdict |")
    L("|---|---|---|")
    def share(pred):
        tot = sum(V(r) for r in ok) or 1
        return 100 * sum(V(r) for r in ok if pred(r)) / tot, sum(1 for r in ok if pred(r))
    rules = []
    p, n = share(lambda r: 45 <= r["summary"]["duration_s"] <= 59)
    rules.append(("old 45-59 s window (retired 2026-09-28: no set length)", f"{n}/{len(ok)} Shorts inside ({p:.0f}% of views); median {agg['duration_s'].get('views_weighted', {}).get('median', float('nan')):.1f} s", "retired"))
    p, n = share(lambda r: r["summary"]["max_cuts_in_10s"] <= 2)
    rules.append(("max 2 cuts / 10 s (pacing guard)", f"{n}/{len(ok)} comply ({p:.0f}% of views)", "keep" if p >= 50 else "BROKEN by winners"))
    p, n = share(lambda r: r["summary"].get("pieces_under_1_8s", 0) <= 1)
    rules.append(("no stretch < 1.8 s (one allowed)", f"{n}/{len(ok)} comply ({p:.0f}% of views)", "keep" if p >= 50 else "BROKEN by winners"))
    p, n = share(lambda r: r["summary"]["chronological"])
    rules.append(("chronological only", f"{n}/{len(ok)} chronological ({p:.0f}% of views)", "keep" if p >= 50 else "BROKEN by winners"))
    p, n = share(lambda r: r["summary"].get("end_kind") == "sentence/consequence")
    rules.append(("end on the sentence / consequence", f"{n}/{len(ok)} ({p:.0f}% of views)", "keep" if p >= 50 else "BROKEN by winners"))
    med = lambda k: (agg.get(k) or {}).get("views_weighted", {}).get("median")
    fmt_ms = lambda v: "n/a" if v is None else f"{v:.0f} ms"
    rules.append(("tail pad 180 ms after a line's last word", f"out-point {fmt_ms(med('cut_out_after_word_end_ms'))} after the word end", "compare"))
    rules.append(("head pad 50 ms before a line's first word", f"in-point {fmt_ms(med('cut_in_before_onset_ms'))} before the onset", "compare"))
    rules.append(("pauses > 1.2 s cut to 0.3 s a side (<= 0.6 s heard)", f"pause heard at a join {fmt_ms(med('cut_join_pause_ms'))}", "compare"))
    rules.append(("15 ms fade out + in at every join", f"fade-out {fmt_ms(med('cut_fade_out_ms'))}, fade-in {fmt_ms(med('cut_fade_in_ms'))}", "compare"))
    rules.append(("picture and sound cut together", f"picture minus audio {fmt_ms(med('cut_picture_offset_ms'))}; kinds {agg.get('cut_picture_kind')}", "compare"))
    rules.append(("final tail 0.5 s then end card", f"video ends {fmt_ms(med('tail_after_last_word_ms'))} after the last word (source audio); Short runs {med('after_last_piece_s')} s past the last piece", "compare"))
    rules.append(("head pad 50 ms / final tail 0.5 s at the Short's ends", f"head {fmt_ms(med('edge_head_before_first_onset_ms'))}, tail {fmt_ms(med('edge_tail_after_last_voice_ms'))} (negative = inside the word)", "compare"))
    for a_, b_, c_ in rules:
        L(f"| {a_} | {b_} | {c_} |")
    L("")
    lines += picture_section(jload(RES / "picture" / "picture_study.json") or [])
    lines += verdicts_section(ok, agg, controls, jload(RES / "picture" / "picture_study.json") or [])
    L("## Precision and limits")
    L("")
    L("- Offsets are sample-accurate (GCC-PHAT at 48 kHz, parabolic sub-sample peak; per-piece spread reported as `offset_spread_ms`). "
      "Cut junctions come from a parametric fit (fade-out ending at J, fade-in starting at J, or an overlapping crossfade) on the residual "
      "against both source pieces; `ambiguity_ms` is the range of J within 2 % of the best fit. A cut inside digital silence has no "
      "evidence of where it is; its pause length is still exact.")
    L("- Picture cuts are frame-quantised (1 frame = 33 ms at 30 fps); a J/L offset under half a frame is reported as sync.")
    L("- Caption events come from a bright/saturated text mask in the caption band, no OCR; 'card' = most of the text changed, 'highlight' = mostly coloured pixels moved.")
    L("- Speakers come from Boyd's voice reference (ECAPA, src/boydclips/diarize.py); 'other' lumps defendant, lawyers and clerk. Removal labels use words + speaker + keywords, not a human read.")
    L("- A Short cut from a stream that is not in our 1,700+ local transcripts cannot be aligned; it is listed under 'Not aligned' with the reason.")
    (RES).mkdir(parents=True, exist_ok=True)
    (RES / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    jdump({"generated": time.strftime("%Y-%m-%d %H:%M"), "aggregate": agg, "controls": controls,
           "shorts": [{"id": r["id"], "meta": r["meta"], "summary": r.get("summary"), "pieces": r.get("pieces"),
                       "cuts": r.get("cuts"), "ending": r.get("ending"), "sound": r.get("sound"),
                       "picture": {k: (r.get("picture") or {}).get(k) for k in ("zooms", "layouts", "holds", "picture_only_cuts", "fps", "size")},
                       "captions": {k: v for k, v in (r.get("captions") or {}).items()}} for r in ok],
           "not_aligned": [{"id": r["id"], "meta": r.get("meta"), "why": r.get("why")} for r in fails]},
          RES / "results.json")
    log(f"report -> {RES / 'REPORT.md'}  ({len(ok)} aligned, {len(fails)} not)")
    return agg


# ---------------------------------------------------------------- picture study

def _faces(frame, ident):
    """[(x, y, w, h, who)] with who = 'boyd' / 'other' by face recognition
    (tools/identity.py: YuNet + SFace against config/boyd_reference.npy)."""
    rows = ident.faces_in(frame, score=0.7)
    ref = _PIC_REF.get("ref")
    out = []
    for r in rows:
        x, y, w, h = [float(v) for v in r[:4]]
        if w < 18 or h < 18:
            continue
        try:
            sc = ident.score_against(ident.embed(frame, r), ref)
        except Exception:  # noqa: BLE001
            sc = -1.0
        out.append((x, y, w, h, "boyd" if sc >= ident.COSINE_SAME else "other", round(sc, 3)))
    return out


_PIC_REF = {}


def _layout(frame, faces):
    H, W = frame.shape[:2]
    g = cv2_gray(frame)
    gy = np.abs(np.diff(g.astype(np.int16), axis=0))
    strong = (gy > 40).mean(axis=1)
    div = [r for r in np.where(strong > 0.85)[0] if 0.4 * H < r < 0.6 * H]
    tops = [f for f in faces if f[1] + f[3] / 2 < H / 2]
    bots = [f for f in faces if f[1] + f[3] / 2 >= H / 2]
    if len(faces) >= 3 and max(f[3] for f in faces) < 0.12 * H:
        return "wide / Zoom grid"
    if div or (tops and bots):
        return "2-up stack"
    if len(faces) == 1:
        return "single close-up" if faces[0][3] >= 0.16 * H else "single speaker"
    if len(faces) >= 2:
        return "multi-face frame"
    return "no face (document / text / b-roll)"


def cv2_gray(frame):
    import cv2
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def _grab(mp4, idxs):
    import cv2
    cap = cv2.VideoCapture(str(mp4))
    want = sorted(set(i for i in idxs if i >= 0))
    out = {}
    k = 0
    wi = 0
    while wi < len(want):
        ok = cap.grab()
        if not ok:
            break
        if k == want[wi]:
            ok, fr = cap.retrieve()
            if ok:
                out[k] = fr
            wi += 1
        k += 1
    cap.release()
    return out


def _speaking(r, t_short):
    """Speaker label of the source word under short time t (via the pieces)."""
    for p in r.get("pieces") or []:
        if p["short_start"] - 0.02 <= t_short <= p["short_end"] + 0.02:
            ts = t_short + (p["src_start"] - p["short_start"])
            ws = r.get("src_words") or []
            on = [w for w in ws if w["t"] - 0.05 <= ts <= w["e"] + 0.05]
            if on:
                return on[0].get("spk") or "unknown", True
            near = [w for w in ws if abs(w["t"] - ts) < 0.8 or abs(w["e"] - ts) < 0.8]
            if near:
                w = min(near, key=lambda w: min(abs(w["t"] - ts), abs(w["e"] - ts)))
                return (w.get("spk") or "unknown"), False
            return None, False
    return None, False


def _timing(r, t, short_words):
    """Where in the speech a picture event falls."""
    before = [w for w in short_words if w["s"] <= t]
    after = [w for w in short_words if w["s"] > t]
    on = min(short_words, key=lambda w: abs(w["s"] - t)) if short_words else None
    s_b, _ = _speaking(r, t - 0.35)
    s_a, _ = _speaking(r, t + 0.35)
    if s_b and s_a and s_b != s_a and "unknown" not in (s_b, s_a):
        return "turn change", on
    if on is not None and abs(on["s"] - t) <= 0.08:
        return "on a word onset", on
    if before and after and after[0]["s"] - before[-1]["e"] >= 0.2 and before[-1]["e"] <= t <= after[0]["s"]:
        return "in a pause", on
    if before and before[-1]["e"] > t:
        return "mid-word", on
    return "between words (no pause)", on


def picture_study(top=10):
    """For the top Shorts by views: every picture cut and zoom classified by
    layout before/after, who is shown vs who is speaking, and timing against
    the speech; before|after thumbnails under research/rival_shorts/picture/."""
    import cv2
    sys.path.insert(0, str(ROOT / "tools"))
    import identity as ident  # noqa
    _PIC_REF["ref"] = ident.load_reference()
    rows = {r["id"]: r for r in (jload(WORK / "candidates.json") or [])}
    res = []
    for f in glob.glob(str(WORK / "shorts" / "*" / "result.json")):
        r = jload(f)
        if r and r.get("ok") and r.get("picture") and r["id"] in rows:
            r["meta"] = rows[r["id"]]
            res.append(r)
    res.sort(key=lambda r: -r["meta"]["views"])
    res = res[:top]
    outdir = RES / "picture"
    study = []
    for r in res:
        sid = r["id"]
        mp4 = short_dir(sid) / "short.mp4"
        sw = jload(short_dir(sid) / "short_words.json") or []
        pic = r["picture"]
        fps = pic.get("fps") or 30.0
        audio_cuts = [c["short_t"] for c in r.get("cuts") or []]
        ev = sorted(set(round(t, 4) for t in pic.get("cuts", []) + pic.get("cuts_top", []) + pic.get("cuts_bot", [])))
        merged = []
        for t in ev:                                     # one event per frame cluster
            if merged and t - merged[-1] < 1.5 / fps:
                continue
            merged.append(t)
        zooms = pic.get("zooms") or []
        idx = []
        for t in merged:
            k = int(round(t * fps))
            idx += [k - 2, k + 1]
        for z in zooms:
            k = int(round(z["t"] * fps))
            idx += [k - 2, k + int(round((z.get("ramp_ms") or 33) / 1000 * fps)) + 1]
        frames = _grab(mp4, idx)
        d = outdir / sid
        d.mkdir(parents=True, exist_ok=True)
        cuts = []
        for t in merged:
            k = int(round(t * fps))
            a, b = frames.get(k - 2), frames.get(k + 1)
            if a is None or b is None:
                continue
            fa, fb = _faces(a, ident), _faces(b, ident)
            la, lb = _layout(a, fa), _layout(b, fb)
            spk, _ = _speaking(r, t)
            timing, word = _timing(r, t, sw)
            shown_b = sorted({x[4] for x in fb})
            half = ("top" if t in pic.get("cuts_top", []) else "") + ("bot" if t in pic.get("cuts_bot", []) else "")
            with_audio = any(abs(t - c) <= 0.7 for c in audio_cuts)
            rel = ("speaker shown" if spk in shown_b and len(shown_b) == 1 else
                   "both shown" if len(shown_b) >= 2 else
                   "listener shown" if spk in ("boyd", "other") and shown_b and spk not in shown_b else
                   "nobody recognisable" if not shown_b else "speaker unknown")
            name = f"cut_{int(t * 1000):06d}.jpg"
            th = 320
            ta = cv2.resize(a, (int(a.shape[1] * th / a.shape[0]), th))
            tb = cv2.resize(b, (int(b.shape[1] * th / b.shape[0]), th))
            strip = np.concatenate([ta, np.full((th, 6, 3), 255, np.uint8), tb], axis=1)
            cv2.imwrite(str(d / name), strip, [cv2.IMWRITE_JPEG_QUALITY, 70])
            cuts.append({"t": t, "frame": k, "half_changed": half or "full", "with_audio_cut": with_audio,
                         "layout_before": la, "layout_after": lb, "faces_after": [x[4] for x in fb],
                         "speaking": spk, "shown_vs_speaking": rel, "timing": timing,
                         "word": word["w"] if word else None,
                         "vs_word_onset_ms": round((t - word["s"]) * 1000) if word else None, "thumb": f"picture/{sid}/{name}"})
        # shot lengths between successive picture events
        bounds = [0.0] + merged + [r["duration_s"]]
        shots = [round(b_ - a_, 3) for a_, b_ in zip(bounds, bounds[1:]) if b_ - a_ > 0.02]
        zz = []
        for z in zooms:
            k = int(round(z["t"] * fps))
            fr = frames.get(k - 2)
            who = None
            if fr is not None:
                H = fr.shape[0]
                fs = [x for x in _faces(fr, ident) if (x[1] + x[3] / 2 < H / 2) == (z["half"] == "top")]
                who = fs[0][4] if fs else None
            tl = z.get("t_land", z["t"])
            timing, word = _timing(r, tl, sw)
            n_ = len(sw)
            wi = sw.index(word) if word in sw else -1
            key = bool(word and (SENTENCE.search(" ".join(norm_tokens(word["w"]))) or re.search(r"\d", word["w"])
                                 or re.search(r"[.?!]$", word["w"]) or (wi >= 0 and wi >= 0.8 * n_)))
            spk, _ = _speaking(r, tl)
            zz.append({"t": z["t"], "t_land": tl, "kind": z["kind"], "direction": "in" if z["scale"] > 1 else "out",
                       "scale": z["scale"], "ramp_ms": z.get("ramp_ms"), "half": z["half"], "who_in_tile": who,
                       "speaking": spk, "timing": timing, "word": word["w"] if word else None,
                       "vs_word_onset_ms": round((tl - word["s"]) * 1000) if word else None,
                       "key_word_guess": key})
        study.append({"id": sid, "views": r["meta"]["views"], "title": r["meta"]["title"], "channel": r["meta"]["channel"],
                      "duration_s": r["duration_s"], "picture_events": len(merged), "cuts": cuts, "zooms": zz,
                      "shots_s": shots, "layout_share": pic.get("layout_share")})
        log(f"  picture {sid}: {len(cuts)} cuts, {len(zz)} zooms")
    jdump(study, RES / "picture" / "picture_study.json")
    return study


def verdicts_section(ok, agg, controls, study):
    """Every measured pattern as ADOPT / REJECT / BEAT, with its evidence.
    Nathan 2026-09-28: 'i dont want you anchoring anything especially if its
    retarded youre sopposed to mog still' - averages are not rules."""
    if not ok:
        return []
    V = lambda r: float(r["meta"].get("views") or 0)
    tv = sum(V(r) for r in ok) or 1
    n = len(ok)
    one = [r for r in ok if r["summary"]["n_cuts"] == 0]
    durs = [r["summary"]["duration_s"] for r in ok]
    dmed = wpercentile(durs, [V(r) for r in ok], [0.25, 0.5, 0.75])
    ends = [r for r in ok if r["summary"].get("end_kind") == "sentence/consequence"]
    hts = [r.get("head_tail") or {} for r in ok]
    hb = [h.get("head_before_first_onset_ms") for h in hts if h.get("head_before_first_onset_ms") is not None]
    tb = [h.get("tail_after_last_voice_ms") for h in hts if h.get("tail_after_last_voice_ms") is not None]
    snd = [(r.get("sound") or {}) for r in ok]
    lufs = [x.get("lufs_i") for x in snd if x.get("lufs_i") is not None]
    tp = [x.get("true_peak_dbfs") for x in snd if x.get("true_peak_dbfs") is not None]
    own = (controls.get("own") or {}).get("sound") or {}
    titles = [r["meta"].get("title") or "" for r in ok]
    spam = sum(1 for t in titles if t.count("#") >= 3)
    rows = [
        ("Story", "One continuous stretch of the stream, no interior cut",
         f"{len(one)}/{n} Shorts, {100 * sum(V(r) for r in one) / tv:.0f}% of views",
         "ADOPT", "The exchange plays uninterrupted, so it reads as real. Default to one continuous stretch; cut inside it only to drop dead air or paperwork, never to chop the argument."),
        ("Story", "Length",
         f"views-weighted median {dmed[1]:.1f} s (IQR {dmed[0]:.1f}..{dmed[2]:.1f}); {sum(1 for d in durs if 45 <= d <= 59)}/{n} inside 45-59 s",
         "ADOPT (as a range, not a target)", "Let the exchange set the length: start on the press, stop on the consequence. The forced 45-59 s window is gone (spec)."),
        ("Story", "Ends on the sentence / consequence",
         f"{len(ends)}/{n} Shorts, {100 * sum(V(r) for r in ends) / tv:.0f}% of views",
         "ADOPT", f"The biggest hit ends on: {max(ok, key=V)['summary'].get('end_kind')}. The consequence is the payoff; ending there is not a rival quirk."),
        ("Story", "Chronological", f"{sum(1 for r in ok if r['summary']['chronological'])}/{n}", "ADOPT", "No teasers or reordering among the winners measured."),
        ("Cut craft", "First frame starts inside a word",
         f"{sum(1 for x in hb if x < 0)}/{len(hb)} start inside voiced sound (median {np.median(hb):.0f} ms)" if hb else "n/a",
         "REJECT", "A clipped first syllable is sloppiness. BEAT: first frame 30-80 ms before the first onset, no fade (they use none either)."),
        ("Cut craft", "Last sample inside a word",
         f"{sum(1 for x in tb if x < 0)}/{len(tb)} end inside voiced sound (median {np.median(tb):.0f} ms)" if tb else "n/a",
         "REJECT", "BEAT: let the last word ring out 150-300 ms, then the end card - never cut the consequence line's last syllable."),
        ("Sound", "Loudness / clipping",
         f"median {np.median(lufs):.1f} LUFS, true peak median {np.median(tp):.1f} dBFS, {sum(1 for x in tp if x > 0)}/{len(tp)} over 0 dBFS; ours {own.get('lufs_i')} LUFS / {own.get('true_peak_dbfs')} dBTP" if lufs else "n/a",
         "BEAT", "Being louder than our -14.6 LUFS is plausibly part of the scroll-stop, clipping is not: master near -10 LUFS with a true-peak limiter at -1 dBTP."),
        ("Packaging", "Hashtag-stuffed titles", f"{spam}/{n} titles carry 3+ hashtags", "REJECT", "Spam titles; packaging stays under SPEC §5."),
    ]
    if study:
        po = [c for s in study for c in s["cuts"] if not c["with_audio_cut"]]
        shots = [x for s in study for x in s["shots_s"]]
        tc = sum(1 for c in po if c["timing"] == "turn change")
        sp = sum(1 for c in po if c["shown_vs_speaking"] == "speaker shown")
        ls = sum(1 for c in po if c["shown_vs_speaking"] == "listener shown")
        zi = [z for s in study for z in s["zooms"] if z["direction"] == "in"]
        rows += [
            ("Picture", "Picture-only cuts over continuous audio",
             "NOT MEASURED reliably on rival Shorts (caption cards and motion trigger the detector; see the detector check). The frames checked by eye on the two biggest Shorts show a static 2-up with changing captions",
             "UNDECIDED", "Measure by source-frame matching before deciding anything."),
            ("Picture", "Punch-ins (step zoom, then back out)",
             (f"{len(zi)} zoom-ins in {sum(1 for s in study if any(z['direction'] == 'in' for z in s['zooms']))}/{len(study)} Shorts; "
              f"scale median {np.median([z['scale'] for z in zi]):.3f}; {sum(1 for z in zi if z['kind'] == 'step')} instant steps; "
              f"on Boyd's tile {sum(1 for z in zi if z['who_in_tile'] == 'boyd')}/{len(zi)}; lands vs nearest word onset median "
              f"{np.median([z['vs_word_onset_ms'] for z in zi if z['vs_word_onset_ms'] is not None]):.0f} ms, "
              f"|<=70 ms| {sum(1 for z in zi if z['vs_word_onset_ms'] is not None and abs(z['vs_word_onset_ms']) <= 70)}/{len(zi)}") if zi else "none",
             "ADOPT the timing, BEAT the choice", "Instant punch on a word onset (+-1 frame), on the speaking tile. Rivals punch on any word; we punch on the line's key word (the number, the sentence, the burn) and only there."),
        ]
    L = ["## Patterns: ADOPT / REJECT / BEAT", "",
         "Nathan, 2026-09-28: *\"i dont want you anchoring anything especially if its retarded youre sopposed to mog still\"*. "
         "These are hypotheses from the rivals' hits, not rules; each says what we do instead.", "",
         "| Area | Pattern | Evidence (aligned Shorts) | Verdict | What we do |", "|---|---|---|---|---|"]
    for a_, b_, c_, d_, e_ in rows:
        L.append(f"| {a_} | {b_} | {c_} | **{d_}** | {e_} |")
    L.append("")
    return L


def picture_section(study):
    """Markdown for REPORT.md: measured picture editing, each pattern marked
    ADOPT / REJECT / BEAT (spec/REVERSE_EDIT.md 'Evidence, not a template')."""
    L = []
    if not study:
        return L
    allc = [(c, s) for s in study for c in s["cuts"]]
    po = [(c, s) for c, s in allc if not c["with_audio_cut"]]
    W = lambda s: float(s["views"])
    L.append("## Picture editing (top %d Shorts by views)" % len(study))
    L.append("")
    L.append("Frames before|after every picture change: `research/rival_shorts/picture/<id>/cut_<ms>.jpg`; "
             "all rows in `research/rival_shorts/picture/picture_study.json`. Faces: YuNet + SFace against Boyd's "
             "reference (tools/identity.py); speaker: Boyd's voice reference on the source words. No human has "
             "checked these labels yet - look at the thumbnails before trusting a count.")
    L.append("")
    ctl = jload(RES / "controls.json") or {}
    po_ = (ctl.get("own") or {}).get("picture_cut_detector") or {}
    ps_ = (ctl.get("synthetic") or {}).get("picture_cut_detector") or {}
    L.append(f"**Detector check first.** Picture-change detection (one-frame decorrelation of the text-masked frame, per half) "
             f"found {po_.get('found')}/{po_.get('of')} known picture changes on our own render (false positives at {po_.get('false_positives_s')}) "
             f"and {ps_.get('found')}/{ps_.get('of')} on the synthetic Short (false positives {ps_.get('false_positives_s')}). "
             "Jump cuts inside one static camera change the frame by < 1 %, the same order as a caption card appearing, so "
             "**picture-only cut counts below are NOT reliable measurements**; the thumbnails are there to be looked at. The "
             "interim report's '4-132 picture-only cuts per Short' came from an older diff detector and were caption "
             "highlights and hand motion (checked by eye on WnBftaB_GGw and mMiPmSnZfPk: static 2-up, captions changing). "
             "Punch-in zooms ARE reliable: 3/3 on our render at the right frame and scale (1.078-1.098 vs 1.08 configured), "
             "1/1 on the synthetic (1.152 vs 1.15). The fix for cuts is to compare every Short frame with the source frame the "
             "audio alignment says it should show (needs the source video sections) - next step.")
    L.append("")
    L.append("| Short | views | dur s | picture changes (unverified) | with audio cut | shots: median s (IQR) | layouts after a change | shown vs speaking | timing | zooms in/out |")
    L.append("|---|---:|---:|---:|---:|---|---|---|---|---|")
    for s in study:
        sh = s["shots_s"]
        q = np.percentile(sh, [25, 50, 75]) if sh else [float("nan")] * 3
        lay = Counter(c["layout_after"] for c in s["cuts"])
        rel = Counter(c["shown_vs_speaking"] for c in s["cuts"])
        tim = Counter(c["timing"] for c in s["cuts"])
        zi = sum(1 for z in s["zooms"] if z["direction"] == "in")
        zo = len(s["zooms"]) - zi
        L.append(f"| [{s['id']}](https://www.youtube.com/shorts/{s['id']}) | {s['views']:,} | {s['duration_s']:.1f} | {len(s['cuts'])} | "
                 f"{sum(1 for c in s['cuts'] if c['with_audio_cut'])} | {q[1]:.1f} ({q[0]:.1f}..{q[2]:.1f}) | "
                 + ", ".join(f"{k} {v}" for k, v in lay.most_common(3)) + " | "
                 + ", ".join(f"{k} {v}" for k, v in rel.most_common(3)) + " | "
                 + ", ".join(f"{k} {v}" for k, v in tim.most_common(3)) + f" | {zi}/{zo} |")
    L.append("")
    shots = [(x, W(s)) for s in study for x in s["shots_s"]]
    txt, _ = _dist([x for x, _ in shots], [w for _, w in shots], "{:.1f}")
    L.append(f"- Shot length between picture changes (s): **{txt}**")
    tim = Counter()
    timv = Counter()
    for c, s in po:
        tim[c["timing"]] += 1
        timv[c["timing"]] += W(s)
    tv = sum(timv.values()) or 1
    L.append("- Picture-only changes happen: " + ", ".join(f"{k} {tim[k]} ({100 * timv[k] / tv:.0f}% of views)" for k in sorted(tim, key=lambda k: -timv[k])))
    rel = Counter(c["shown_vs_speaking"] for c, s in po)
    L.append("- After the change the frame shows: " + ", ".join(f"{k} {v}" for k, v in rel.most_common()))
    lay = Counter((c["layout_before"], c["layout_after"]) for c, s in po)
    L.append("- Layout before -> after: " + ", ".join(f"{a} -> {b} {v}" for (a, b), v in lay.most_common(6)))
    on = [c["vs_word_onset_ms"] for c, s in po if c["vs_word_onset_ms"] is not None and c["timing"] != "in a pause"]
    if on:
        L.append(f"- Picture change vs the nearest word onset (ms): median {np.median(on):.0f}, IQR {np.percentile(on, 25):.0f}..{np.percentile(on, 75):.0f} (n={len(on)})")
    zz = [(z, s) for s in study for z in s["zooms"]]
    if zz:
        zi = [z for z, s in zz if z["direction"] == "in"]
        L.append(f"- Zooms: {len(zz)} in {sum(1 for s in study if s['zooms'])}/{len(study)} Shorts; in {len(zi)}, out {len(zz) - len(zi)}; "
                 f"scale median {np.median([z['scale'] for z, s in zz]):.3f}; steps {sum(1 for z, s in zz if z['kind'] == 'step')}, ramps {sum(1 for z, s in zz if z['kind'] == 'ramp')}; "
                 f"zoom-in lands vs word onset median {np.median([z['vs_word_onset_ms'] for z in zi if z['vs_word_onset_ms'] is not None] or [float('nan')]):.0f} ms; "
                 f"on a key-word guess {sum(1 for z in zi if z['key_word_guess'])}/{len(zi)}; tile shows the speaker {sum(1 for z in zi if z['who_in_tile'] and z['who_in_tile'] == z['speaking'])}/{len(zi)}.")
    L.append("")
    return L


# ---------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--refresh", action="store_true")
    rn = sub.add_parser("run")
    rn.add_argument("--top", type=int, default=20, help="top N candidates by views (0 = all)")
    rn.add_argument("--extra-rel", type=int, default=0, help="also the N best by views relative to their channel")
    rn.add_argument("--only", nargs="*")
    rn.add_argument("--force", action="store_true")
    rn.add_argument("--no-report", action="store_true")
    sub.add_parser("control")
    ps = sub.add_parser("picture")
    ps.add_argument("--top", type=int, default=10)
    sub.add_parser("report")
    a = ap.parse_args()
    if a.cmd == "collect":
        collect(a.refresh)
    elif a.cmd == "run":
        cmd_run(a.top, a.extra_rel, a.force, a.only)
        if not a.no_report:
            report()
    elif a.cmd == "control":
        own, own_r = control_own()
        picture_craft(own_r, whisper_words(OWN_DIR / "short.mp4", WORK / "controls" / "own" / "short_words.json"))
        jdump(own_r, WORK / "controls" / "own_result.json")
        neg = control_negative()
        syn, syn_r = control_synthetic()
        picture_craft(syn_r, [])
        syn["cuts_found"] = [{k: c.get(k) for k in ("short_t", "fade_out_ms", "fade_in_ms", "overlap_ms", "curve", "inserted_s",
                                                    "reorder", "picture_offset_ms", "picture_kind", "ambiguity_ms")} for c in syn_r.get("cuts") or []]
        syn["zooms_found"] = (syn_r.get("picture") or {}).get("zooms")
        syn["holds_found"] = (syn_r.get("picture") or {}).get("holds")
        jdump(syn_r, WORK / "controls" / "synthetic_result.json")
        own["cuts"] = [{k: c.get(k) for k in ("short_t", "fade_out_ms", "fade_in_ms", "curve", "ambiguity_ms", "picture_offset_ms",
                                              "picture_kind", "out_after_word_end_ms", "in_before_onset_ms", "join_pause_ms",
                                              "out_lands_on", "in_lands_on", "label", "removed_words")} for c in own_r.get("cuts") or []]
        own["ending"] = own_r.get("ending")
        own["summary"] = own_r.get("summary")
        own["sound"] = own_r.get("sound")
        own["picture"] = {k: (own_r.get("picture") or {}).get(k) for k in ("zooms", "layouts", "holds", "picture_only_cuts")}
        own["caption_band"] = (own_r.get("captions") or {}).get("band_rows_pct")
        out = {"own": own, "negative": neg, "synthetic": syn}
        jdump(out, RES / "controls.json")
        log(json.dumps({"own_max_err_ms": own["max_abs_interior_cut_err_ms"], "own_const_delay_ms": own["constant_audio_delay_ms"],
                        "neg": [(t["test"][:40], t["matched"]) for t in neg["tests"]],
                        "syn_rows": syn["rows"]}, indent=1, default=_js))
    elif a.cmd == "picture":
        picture_study(a.top)
        report()
    elif a.cmd == "report":
        report()


if __name__ == "__main__":
    main()
