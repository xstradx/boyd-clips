"""Round 8 craft engine (SHORTS_PLAYBOOK.md, Dec 8 night) - the nightly default for BOTH formats.

What it does that the old per-segment render did not:
  * FACES BIG: each panel is a fixed, bottom-anchored window at a zoom that fills it (Short: the frame is filled edge to
    edge, no dead band; long: panels fill everything above the caption band). People sit low in their Zoom tiles, so the
    window keeps the bottom of the tile and gives headroom only when someone stands higher (the lawyer).
  * SOMETHING CHANGES EVERY FEW SECONDS, SMOOTHLY: every picture cut is a clean cut on a pause, and every cut changes the
    framing of at least one panel (a 13-15 % punch-in or punch-out, or the room panel moving to whoever talks). No animated
    zooms, no pans, no wobble. A piece longer than MAX_STATIC is split at the pause nearest its middle.
  * REACTION: plan "react" ranges (source seconds) punch the room panel in on the person the line lands on.
  * SOUND: one continuous track built here - every join is an overlap-add crossfade (XF each side, Hann), the picture cut
    lags the sound cut by J (a J-cut: the next line is heard 4 frames before it is seen), a constant room-tone bed sits
    under the whole video (no digital silence at a cut), and the very end fades over 0.2 s.
"""
from __future__ import annotations
import copy, re, subprocess
from pathlib import Path
import numpy as np
import lib, compose

J = 4 / 30
XF = 0.06
SR = 48000
LEVELS = {"short": {"judge": (3.0, 3.45), "room": (4.2, 4.8)},
          "long": {"judge": (2.6, 2.98), "room": (3.3, 3.8)}}   # round 8b: long room punched in harder (defendant face ~20% -> ~28% of frame)
MAX_STATIC = {"short": 6.0, "long": 7.5}


def _fr(x: float) -> float:
    return round(x * 30) / 30


# ---------------------------------------------------------------- framing
def frame_panel(tile, S, ow, oh, cx, face=None):
    """(x, y) of an ow x oh window in the tile scaled by S. Bottom-anchored; headroom for a face that sits high."""
    tx, ty, tw, th = tile
    x = (cx - tx) * S - ow / 2
    y = th * S - oh
    if face is not None:
        fh = face[3] - face[1]
        top_need = (face[1] - 0.55 * fh - ty) * S
        y = min(y, max(0.0, top_need))
    return (min(max(0.0, x), max(0.0, tw * S - ow)), min(max(0.0, y), max(0.0, th * S - oh)))


def piece_speaker(s, words):
    cnt = {}
    for w in words:
        if w["end"] > s["start"] + 0.04 and w["start"] < s["end"] - 0.04:
            l = w.get("spk") or "judge"
            cnt[l] = cnt.get(l, 0) + (w["end"] - w["start"])
    return max(cnt, key=cnt.get) if cnt else "judge"


_MONO = {}


def _mono(src):
    k = str(src)
    if k not in _MONO:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True).stdout
        _MONO[k] = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    return _MONO[k]


def quiet_at(src, t, half=0.12, thr=-36.0):
    """(level dBFS of the quietest stretch, its centre, its length) near t: the longest run of 20 ms windows (10 ms hop)
    under thr within t +- half. A real pause between words lasts >= 70 ms; a stop consonant inside a phrase does not."""
    x = _mono(src)
    u, run, best, lv = t - half, [], None, []
    while u + 0.02 <= t + half:
        q = x[int(u * 16000):int((u + 0.02) * 16000)]
        db = 20 * np.log10(np.sqrt(np.mean(q * q)) + 1e-9) if len(q) else 0.0
        if db < thr:
            run.append((u + 0.01, db))
        else:
            if run and (best is None or len(run) > len(best)):
                best = run
            run = []
        u += 0.01
    if run and (best is None or len(run) > len(best)):
        best = run
    if not best:
        return (0.0, t, 0.0)
    return (float(min(d for _, d in best)), (best[0][0] + best[-1][0]) / 2, 0.01 * len(best) + 0.01)


def split_long(segs, words, mode, src=None, quiet_db=-36.0):
    """Split pieces longer than MAX_STATIC (and, long-form, at a change of speaker) at a REAL pause between two words:
    the quietest 20 ms near a word boundary must be below quiet_db. Split pieces are contiguous in the source
    (`cont` = True): their sound runs straight through, only the picture changes."""
    out = []
    lim = MAX_STATIC[mode]

    def cands(s):
        ws = [w for w in words if w["end"] > s["start"] + 0.04 and w["start"] < s["end"] - 0.04]
        c = []
        for p, q in zip(ws, ws[1:]):
            b = (p["end"] + q["start"]) / 2
            if b - s["start"] < 1.2 or s["end"] - b < 1.2:
                continue
            db, tq, ln = quiet_at(src, b, thr=quiet_db) if src is not None else (-60.0, b, 0.2)
            sent = bool(p.get("sent_end") or re.search(r"[.?!,]$", (p.get("punct") or p["word"])))
            if ln >= 0.07:
                c.append((tq, db, (p.get("spk") or "judge") != (q.get("spk") or "judge"), sent))
        return c

    def rec(s, depth=0):
        d = s["end"] - s["start"]
        if depth >= 4:
            return [s]
        c = cands(s)
        if not c:
            return [s]
        pick = None
        if mode == "long":
            sc = [x for x in c if x[2]]
            if sc:
                pick = min(sc, key=lambda x: abs(x[0] - (s["start"] + s["end"]) / 2))
        if pick is None and d > lim:
            mid = (s["start"] + s["end"]) / 2
            pick = min(c, key=lambda x: abs(x[0] - mid) / d - (0.12 if x[3] else 0))
        if pick is None:
            return [s]
        t = round(pick[0], 3)
        a, b = {**s, "end": t, "end_exact": True}, {**s, "start": t, "start_exact": True, "cont": True}
        return rec(a, depth + 1) + rec(b, depth + 1)
    for s in segs:
        out += rec(s)
    return out


def plan_frames(src, segs, mode, words, roles, react=()):
    """Layouts for every piece: zoom levels, who the room panel is on. Returns lays (compose layouts with fixed panels)."""
    from build import focus_idx, speaker_visible
    import statistics as stt
    jn, rn = ("top", "bot") if mode == "short" else ("left", "right")
    g = compose.SHORT if mode == "short" else compose.LONG
    raw = []
    for s in segs:
        shot = compose.scan_shot(src, s["start"], s["end"])
        lay = compose.plan_layout(shot, mode, focus_idx(roles))
        raw.append((s, shot, lay))
    # one judge spot for the whole video (median face centre per Zoom layout) - same person, same place every time
    jcx = {}
    for s, shot, lay in raw:
        if lay["judge_box"]:
            b = lay["judge_box"][0]
            jcx.setdefault(tuple(lay["judge_tile"]), []).append((b[0] + b[2]) / 2)
    jcx = {k: stt.median(v) for k, v in jcx.items()}
    lays, prev = [], None
    lv_j = 0
    for k, (s, shot, lay) in enumerate(raw):
        spk = piece_speaker(s, words)
        srt = sorted(lay["room_people"], key=lambda q: q[0])
        default = lay.get("default_idx", 0)
        who = default
        if spk.startswith("room") and srt:
            who = min(int(spk[4:]), len(srt) - 1)
        rx_react = any(min(s["end"], b) - max(s["start"], a) >= 0.5 for a, b in react)
        lv_r = 1 if (spk.startswith("room") or rx_react) else 0
        if spk == "judge":
            lv_j = 0 if prev is None else 1 - prev["lv_j"]
        else:
            lv_j = 0
        if prev is not None and prev["lv_j"] == lv_j and prev["lv_r"] == lv_r and prev["who"] == who:
            if spk.startswith("room"):
                lv_r = 1 - lv_r
            else:
                lv_j = 1 - lv_j
        Sj = LEVELS[mode]["judge"][lv_j]
        Sr = LEVELS[mode]["room"][lv_r]
        jt, rt = lay["judge_tile"], lay["room_tile"]
        jw, jh = g[jn][2], g[jn][3]
        rw, rh = g[rn][2], g[rn][3]
        Sj = max(Sj, jh / jt[3], jw / jt[2])
        Sr = max(Sr, rh / rt[3], rw / rt[2])
        jc = jcx.get(tuple(jt), jt[0] + jt[2] / 2)
        jface = lay["judge_box"][0] if lay["judge_box"] else None
        jx, jy = frame_panel(jt, Sj, jw, jh, jc, jface)
        if srt:
            f = srt[min(who, len(srt) - 1)]
            rcx = (f[0] + f[2]) / 2
            rx, ry = frame_panel(rt, Sr, rw, rh, rcx, f)
        else:
            rx, ry = frame_panel(rt, Sr, rw, rh, rt[0] + rt[2] / 2)
        lay[jn] = compose._panel(jt, Sj, jw, jh, jx, jy)
        lay[rn] = compose._panel(rt, Sr, rw, rh, rx, ry)
        lay["speaker_keys"] = [(0.0, who)]
        lay["craft"] = {"spk": spk, "lv_j": lv_j, "lv_r": lv_r, "who": who, "Sj": round(Sj, 3), "Sr": round(Sr, 3), "react": rx_react}
        if words:
            lay["speaker_check"] = speaker_visible(s, words, lay, mode)
        prev = {"lv_j": lv_j, "lv_r": lv_r, "who": who}
        lays.append(lay)
        lib.log(f"  craft {mode} {k}: {s['start']:.2f}-{s['end']:.2f} spk {spk} judge x{Sj:.2f} room x{Sr:.2f} on #{who}"
                f"{' REACT' if rx_react else ''}{' (cont)' if s.get('cont') else ''}")
    return lays, [r[1] for r in raw]


# ---------------------------------------------------------------- picture
def render_pieces(src, segs, lays, work: Path, tag: str):
    """Video for every piece, frame-exact, with the J offset: piece k's picture starts J after its sound and the previous
    piece's picture runs J longer. Returns (clips, durations of the SOUND slots, picture cut times)."""
    n = len(segs)
    ds = [_fr(s["end"] - s["start"]) for s in segs]
    clips, cuts, t = [], [], 0.0
    for k, (s, lay) in enumerate(zip(segs, lays)):
        o_in = J if k > 0 else 0.0
        o_out = J if k < n - 1 else 0.0
        va = s["start"] + o_in
        vb = s["start"] + ds[k] + o_out
        p = work / f"{tag}_{k:02d}.mkv"
        srcp, a_, b_ = src, va, vb
        if vb - va <= 14:
            tiles = [lay["judge_tile"], lay["room_tile"]]
            gl = compose.find_glitches(src, va, vb, tiles)
            if gl:
                sm = work / f"{tag}_{k:02d}_smooth.mkv"
                compose.smooth_glitches(src, va, vb, gl, tiles, sm)
                lay["smoothed"] = [(round(x, 3), round(y, 3), ti) for x, y, ti in gl]
                lib.log(f"  {tag} {k}: smoothed Zoom stutter(s) {lay['smoothed']}")
                srcp, a_, b_ = sm, 0.0, vb - va
        compose.render_shot(srcp, a_, b_, lay, p)
        clips.append(p)
        if k > 0:
            cuts.append(round(t + J, 3))
        t += ds[k]
    return clips, ds, cuts


# ---------------------------------------------------------------- sound
def _load(src, a, b):
    a = max(0.0, a)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.4f}", "-i", str(src), "-t", f"{max(0.01, b - a):.4f}", "-vn",
                          "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def room_tone(src, segs, need_s):
    """The quietest 1.2 s of real room sound near the used pieces (never digital silence), looped with crossfades."""
    lo = max(0.0, min(s["start"] for s in segs) - 30)
    hi = max(s["end"] for s in segs) + 30
    best = None
    for s in segs:
        a0, b0 = max(lo, s["start"] - 8), min(hi, s["end"] + 8)
        x = _load(src, a0, b0).mean(axis=1)
        hop = int(0.05 * SR)
        e = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2) + 1e-12) for i in range(0, len(x) - hop, hop)])
        win = 24
        for i in range(0, len(e) - win):
            seg = e[i:i + win]
            if seg.min() < 1e-4:
                continue
            m = float(seg.mean() + seg.std())
            if best is None or m < best[0]:
                best = (m, a0 + i * 0.05)
    if best is None:
        return None, None
    tone = _load(src, best[1], best[1] + 1.2)
    n = int(need_s * SR) + SR
    xf = int(0.15 * SR)
    out = np.zeros((n, 2), np.float32)
    pos = 0
    ramp = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
    while pos < n:
        t = tone.copy()
        t[:xf] *= ramp
        t[-xf:] *= ramp[::-1]
        m = min(len(t), n - pos)
        out[pos:pos + m] += t[:m]
        pos += len(t) - xf
    return out, {"from_s": round(best[1], 2), "rms_dbfs": round(20 * np.log10(best[0] + 1e-12), 1)}


def assemble(src, segs, ds, gains, total, out: Path, tail=None):
    """The whole sound track. segs/ds: the sound slots (source start, duration). gains: dB per slot.
    tail: None, or ("real", start_s, dur, fade_s) = the source keeps running after the last slot and dips away,
    or ("tone", dur) = only room tone (the next line must not be heard)."""
    n = int(round(total * SR))
    y = np.zeros((n + SR, 2), np.float32)
    t = 0.0
    info = []
    for k, (s, d, g) in enumerate(zip(segs, ds, gains)):
        hin = 0.0 if k == 0 else XF
        last = k == len(segs) - 1
        hout = XF if not (last and tail and tail[0] == "real") else 0.0
        x = _load(src, s["start"] - hin, s["start"] + d + hout) * (10 ** (g / 20))
        m = len(x)
        w = np.ones(m, np.float32)
        if hin > 0:
            q = min(m, int(round(2 * hin * SR)))
            w[:q] = 0.5 - 0.5 * np.cos(np.pi * np.arange(q) / q)
        else:
            q = int(0.008 * SR)
            w[:q] = np.linspace(0, 1, q)
        if hout > 0:
            q = min(m, int(round(2 * hout * SR)))
            w[m - q:] = np.minimum(w[m - q:], 0.5 + 0.5 * np.cos(np.pi * np.arange(q) / q))
        i0 = int(round((t - hin) * SR))
        a, b = max(0, i0), min(len(y), i0 + m)
        y[a:b] += x[a - i0:b - i0] * w[a - i0:b - i0, None]
        info.append({"t": round(t, 3), "src": round(s["start"], 3), "dur": round(d, 3), "gain_db": round(g, 1),
                     "xfade_in_ms": int(2000 * hin), "xfade_out_ms": int(2000 * hout), "cont": bool(s.get("cont"))})
        t += d
    if tail and tail[0] == "real":
        _, st, dur, fd = tail
        x = _load(src, st, st + dur) * (10 ** (gains[-1] / 20))
        m = len(x)
        w = np.ones(m, np.float32)
        q0 = int(0.05 * SR); q = min(m - q0, int(fd * SR))
        w[q0:q0 + q] = 0.5 + 0.5 * np.cos(np.pi * np.arange(q) / q)
        w[q0 + q:] = 0
        i0 = int(round(t * SR))
        b = min(len(y), i0 + m)
        y[i0:b] += x[:b - i0] * w[:b - i0, None]
    bed, binfo = room_tone(src, segs, total)
    if bed is not None:
        y[:n] += bed[:n] * 0.8
    q = int(0.2 * SR)
    y[n - q:n] *= np.linspace(1, 0, q)[:, None]
    y = y[:n]
    pk = float(np.abs(y).max())
    if pk > 0.98:
        y *= 0.98 / pk
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", str(out)],
                   input=pcm, check=True)
    return {"slots": info, "room_tone": binfo, "xfade_ms": int(2000 * XF), "j_cut_frames": int(round(J * 30))}


def mux(video: Path, audio: Path, out: Path):
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-c:a", "pcm_s16le", "-shortest", str(out)])
    return out
