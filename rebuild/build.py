"""Build ONE scene into a long-form (16:9) and a Short (9:16), the new way, into a work folder. Never uploads.

  python rebuild/build.py --vid=<video_id> --start S --end S [--out DIR] [--notes "picker notes"] [--only short|long]
  (use --vid=ID with "=": many Boyd stream ids start with "-")
"""
from __future__ import annotations
import argparse, json, shutil, time
from pathlib import Path
import lib, compose, captions, graphics, thumbplan, craft, plan as planmod

W_OF = {"short": (1080, 1920), "long": (1920, 1080)}


def seg_words(words, a, b, o, k):
    out = []
    for w in words:
        if w["end"] - w["start"] > 0.7:
            # round 8: an ASR word stretched over a gated (digital) silence - "just" 16.38-17.50, really ~17.45 - starts
            # near its END; leaving the smeared start made a caption show up 0.4 s before the word was heard
            w = dict(w, start=w["end"] - 0.3)
        if w["start"] < a - 0.05 and w["end"] > a + 0.05 and w["end"] <= b + 0.12:
            # an ASR word whose START is smeared back over a gated silence (Zoom noise gate: "you" 8.94-10.54, really
            # ~10.5) still belongs to the piece that starts inside it; forced alignment sets its real time afterwards
            out.append({"start": o, "end": min(w["end"], b) - a + o, "word": w["word"], "seg": k, "spk": w.get("spk"),
                        "sent_end": w.get("sent_end", False), "punct": w.get("punct")})
        elif w["start"] >= a - 0.05 and w["end"] <= b + 0.12 and w["start"] < b - 0.06:
            out.append({"start": w["start"] - a + o, "end": min(w["end"], b) - a + o, "word": w["word"], "seg": k, "spk": w.get("spk"), "sent_end": w.get("sent_end", False),
                        "punct": w.get("punct")})
    return out


def silences(src, a, b, min_d, noise_db=-48):
    """Real silent stretches (source-file seconds) inside [a, b], measured on the audio itself."""
    import re, subprocess
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src), "-vn",
                        "-af", f"silencedetect=n={noise_db}dB:d={min_d}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    st = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", p.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", p.stderr)]
    out = []
    for i, s0 in enumerate(st):
        s1 = en[i] if i < len(en) else b - a
        out.append((a + max(0.0, s0), a + s1))
    return out


def snap_segments(segs, words, max_move=3.0):
    """Start and end every segment on a phrase boundary (a real pause or sentence end in the speech), never mid-phrase."""
    ws = [w for w in words]

    def starts_phrase(i):
        if i <= 0:
            return True
        p, q = ws[i - 1], ws[i]
        return q["start"] - p["end"] >= 0.3 or p["word"].rstrip().endswith((".", "?", "!"))

    out = []
    for s in segs:
        a, b = s["start"], s["end"]
        i = next((k for k, w in enumerate(ws) if w["end"] > a + 0.02), None)
        j = next((k for k in range(len(ws) - 1, -1, -1) if ws[k]["start"] < b - 0.02), None)
        if i is None or j is None or j < i:
            out.append(s); continue
        if s.get("start_exact"):     # the plan measured this start on the audio itself (round 4 hearing start): keep it
            pass
        elif ws[i]["start"] < a + 0.02 and not starts_phrase(i):      # starts inside a word / phrase: back up to the phrase start
            k = i
            while k > 0 and not starts_phrase(k):
                k -= 1
            if a - ws[k]["start"] <= max_move:
                a = ws[k]["start"] - 0.12
        elif not starts_phrase(i):
            k = i
            while k > 0 and not starts_phrase(k):
                k -= 1
            if ws[i]["start"] - ws[k]["start"] <= max_move:
                a = min(a, ws[k]["start"] - 0.12)
        e_ok = lambda k: k + 1 >= len(ws) or starts_phrase(k + 1)
        if s.get("end_exact"):       # round 8: the plan measured this end (the next word must NOT be heard)
            pass
        elif not e_ok(j):
            k = j
            while k + 1 < len(ws) and not e_ok(k):
                k += 1
            if ws[k]["end"] - b <= max_move:
                b = ws[k]["end"] + 0.25
        out.append({**s, "start": round(max(0.0, a), 3), "end": round(b, 3)})
    return out


def tighten(segs, words, max_gap, src=None, min_piece=1.0):
    """Real viewers hear a long silence as 'nothing is happening'. Cut out in-segment gaps longer than max_gap (s):
    word gaps from the ASR, plus true silences measured on the audio (ASR word times can stretch over silence).
    Each kept piece keeps a small lead-in and decay tail."""
    out = []
    base_gap = max_gap
    for oi, s in enumerate(segs):
        max_gap = s.get("max_gap", base_gap)   # round 7: a plan segment can ask for a tighter gap (one dead hole) without re-cutting every line
        ws = [w for w in words if w["start"] >= s["start"] - 0.05 and w["end"] <= s["end"] + 0.12]
        cuts = []   # (from, to) source seconds to remove
        for p, q in zip(ws, ws[1:]):
            if q["start"] - p["end"] > max_gap:
                cuts.append((p["end"] + 0.30, q["start"] - 0.12))
        if src is not None:
            for a, b in silences(src, s["start"], s["end"], max_gap):
                if a > s["start"] + 0.2 and b < s["end"] - 0.2:
                    cuts.append((a + 0.25, b - 0.25))
                elif a <= s["start"] + 0.2 and b < s["end"] - 0.2:      # the segment opens on silence (a stretched ASR word)
                    cuts.append((s["start"], b - 0.25))
                elif b >= s["end"] - 0.2 and a > s["start"] + 0.2:      # ... or ends on it
                    cuts.append((a + 0.25, s["end"]))
        cuts = sorted(c for c in cuts if c[1] - c[0] > 0.2)
        merged = []
        for c in cuts:
            if merged and c[0] <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], c[1]))
            else:
                merged.append(c)
        a = s["start"]
        pieces = []
        for c0, c1 in merged:
            pieces.append((a, c0)); a = c1
        pieces.append((a, s["end"]))
        kept = [(x, y) for x, y in pieces if y - x >= 0.35]
        # hard cuts are what makes a Short feel choppy: a piece shorter than min_piece is folded back into its neighbour
        # (the pause between them stays) instead of becoming a flash of its own
        while len(kept) > 1:
            k = min(range(len(kept)), key=lambda i: kept[i][1] - kept[i][0])
            if kept[k][1] - kept[k][0] >= min_piece - 1e-3:
                break
            j = k - 1 if k > 0 and (k == len(kept) - 1 or kept[k][0] - kept[k - 1][1] <= kept[k + 1][0] - kept[k][1]) else k + 1
            # first try to grow the short piece into the removed pause (a short answer like "Yes, ma'am" keeps a little
            # breath instead of bringing the whole dead pause back, which the dead-air gate fails)
            need = min_piece - (kept[k][1] - kept[k][0])
            gap = (kept[k][0] - kept[j][1]) if j < k else (kept[j][0] - kept[k][1])
            if gap - need >= 0.3 and need > 1e-3:
                kept[k] = (kept[k][0] - need, kept[k][1]) if j < k else (kept[k][0], kept[k][1] + need)
                continue
            lo, hi = min(k, j), max(k, j)
            kept[lo:hi + 1] = [(kept[lo][0], kept[hi][1])]
        if len(kept) <= 1 and not merged:
            out.append({**s, "orig": oi}); continue
        for i_, (x, y) in enumerate(kept):
            q = {**s, "start": round(x, 3), "end": round(y, 3), "orig": oi}
            if i_ > 0:                      # round 8: a tighten cut is a real join (sound crossfade + J), not a split
                q.pop("cont", None); q["start_exact"] = False
            if i_ < len(kept) - 1:
                q["end_exact"] = False
            out.append(q)
    return out


def later_tag(t, gap_s, mode, track):
    """A small 'N MINUTES LATER' tag where the edit jumps far ahead in the hearing, so the jump isn't a mystery."""
    m = max(1, round(gap_s / 60))
    text = f" {m} MINUTE{'S' if m > 1 else ''} LATER "
    w, h = captions.tag_wh(text, mode)
    st = captions.STYLE[mode]
    if mode == "short":
        # round 8: at the top over the wall (where the hook line sat), never in the caption lane on the seam - in r8_s4 it
        # landed at y 956 on top of the captions and still read as small
        # face-aware inside the top panel only (y 40-880, prefers the wall above the head), so it never sits on the judge's face nor in the caption lane
        pos = captions.place_box(w, h, track.during(t, t + 1.6), (30, 40, 1050, 880), 110)
    else:
        pos = (960, 46)   # the empty band above the panels (y 0-90)
        w, h = w * 1.3, h * 1.3   # v28 reviewer: "unreadably small on a phone" -> 52 px (band is 90 px tall)
    if not pos:
        return None
    return {"start": t, "end": t + 1.6, "style": "Tag", "cx": pos[0], "cy": pos[1], "text": text,
            "box": (pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2), "tags": "" if mode == "short" else "\\fad(150,150)\\fs52"}


def map_box(box, panel, px0, py0, ow, oh):
    """Source-px face box -> output px for a panel at (px0,py0) of size ow x oh."""
    x, y, w, h = panel["crop"]
    s = panel["scale"]
    offy = 0
    if panel.get("fill"):
        ch = min(oh, panel["content_h"])
        offy = 0 if panel.get("align") == "top" else (oh - ch) // 2
    return (px0 + (box[0] - x) * s, py0 + offy + (box[1] - y) * s, px0 + (box[2] - x) * s, py0 + offy + (box[3] - y) * s)


def layout_still(src, t, shot, lay, out: Path):
    import cv2
    img = lib.frame_at(src, t)
    tiles = shot["tiles"]
    for i, r in enumerate(tiles):
        col = (0, 215, 255) if i == shot["judge_tile"] else ((255, 255, 0) if i == shot["room_tile"] else (90, 90, 90))
        cv2.rectangle(img, (r[0], r[1]), (r[0] + r[2], r[1] + r[3]), col, 2)
        cv2.putText(img, "JUDGE" if i == shot["judge_tile"] else ("ROOM" if i == shot["room_tile"] else "other"),
                    (r[0] + 6, r[1] + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
    for k, p in enumerate(sorted(lay["room_people"], key=lambda p: p[0]), 1):
        cv2.rectangle(img, (int(p[0]), int(p[1])), (int(p[2]), int(p[3])), (0, 255, 0), 2)
        cv2.putText(img, f"P{k}", (int(p[0]), int(p[1]) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    cv2.imwrite(str(out), img)
    return out


def focus_idx(roles):
    for k in range(1, 6):
        if "DEFENDANT" in str((roles or {}).get(f"P{k}", "")).upper():
            return k - 1
    return None


def smooth_runs(ws, min_dwell=1.4):
    """Per-word speaker labels -> runs [label, t0, t1] where nobody holds the picture for less than min_dwell seconds."""
    runs = []
    for w in ws:
        l = w.get("spk") or "judge"
        if runs and runs[-1][0] == l:
            runs[-1][2] = w["end"]
        else:
            runs.append([l, w["start"], w["end"]])
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for i, r in enumerate(runs):
            if r[2] - r[1] < min_dwell:
                j = i - 1 if i > 0 else i + 1
                lo, hi = min(i, j), max(i, j)
                runs[lo] = [runs[j][0] if j == lo else runs[j][0], runs[lo][1], runs[hi][2]]
                del runs[hi]
                k = 1
                while k < len(runs):
                    if runs[k][0] == runs[k - 1][0]:
                        runs[k - 1][2] = runs[k][2]; del runs[k]
                    else:
                        k += 1
                changed = True
                break
    return runs


def room_plan(seg, words, lay):
    """Who the room panel shows, and when it glides: [(t_rel, person_idx)]. It follows whoever speaks in the room, holds
    while the judge talks, and starts on the person who speaks first (or the defendant)."""
    ws = [w for w in words if w["start"] >= seg["start"] - 0.05 and w["end"] <= seg["end"] + 0.12 and w.get("spk")]
    n = len(lay["room_people"])
    default = lay.get("default_idx", 0)
    runs = smooth_runs(ws)
    keys, cur = [], None
    for lab, t0, t1 in runs:
        if not lab.startswith("room") or n == 0:
            continue
        idx = min(int(lab[4:]), n - 1)
        if idx != cur:
            keys.append((max(0.0, t0 - seg["start"] - 0.25), idx)); cur = idx
    if not keys:
        return [(0.0, default)], runs
    if keys[0][0] > 0.8:
        keys.insert(0, (0.0, default if default != keys[0][1] else keys[0][1]))
    else:
        keys[0] = (0.0, keys[0][1])
    return keys, runs


def speaker_visible(seg, words, lay, mode):
    """Planned check: at every word, is the person talking inside the panel window (face centre and most of the face)?"""
    ws = [w for w in words if w["start"] >= seg["start"] - 0.05 and w["end"] <= seg["end"] + 0.12 and w.get("spk")]
    rk = lay["room_key"]
    jk = "top" if mode == "short" else "left"
    people = sorted(lay["room_people"], key=lambda p: p[0])
    ok = n = 0
    miss = []
    for w in ws:
        t = (w["start"] + w["end"]) / 2 - seg["start"]
        lab = w["spk"]
        if lab == "judge":
            box, panel = (lay["judge_box"][0] if lay["judge_box"] else None), lay[jk]
        elif people:
            box, panel = people[min(int(lab[4:]), len(people) - 1)], lay[rk]
        else:
            continue
        if box is None:
            continue
        n += 1
        x0, y0, x1, y1 = compose.window_at(panel, t)
        inside = (box[0] >= x0 - 2 and box[2] <= x1 + 2 and box[1] >= y0 - 2 and box[3] <= y1 + 2) or \
                 (x0 <= (box[0] + box[2]) / 2 <= x1 and y0 <= (box[1] + box[3]) / 2 <= y1 and
                  (min(box[2], x1) - max(box[0], x0)) >= 0.7 * (box[2] - box[0]))
        if inside:
            ok += 1
        else:
            miss.append({"t": round(w["start"], 2), "who": lab, "word": w["word"]})
    return {"words": n, "on_screen": ok, "misses": miss[:12]}


def long_lock(src, segs, roles):
    """Round 7 (long): one fixed window per Zoom layout for the whole video. Both panels at the SMALLEST zoom that fills
    them (sharper than the old 2.0x judge / 2.6x room push-ins); the judge panel on the judge's usual spot; the room panel
    on the main people (defendant + whoever stands with her) if they fit, else on the defendant."""
    import statistics as stt
    by = {}
    for s in segs:
        shot = compose.scan_shot(src, s["start"], s["end"])
        lay = compose.plan_layout(shot, "long", focus_idx(roles))
        key = (tuple(lay["judge_tile"]), tuple(lay["room_tile"]))
        d = by.setdefault(key, {"lay": lay, "j": [], "r": [], "foc": []})
        if lay["judge_box"]:
            d["j"].append(lay["judge_box"][0])
        d["r"] += [tuple(p) for p in lay["room_people"]]
        srt = sorted(lay["room_people"], key=lambda p: p[0])
        if srt:
            d["foc"].append(srt[min(lay.get("default_idx", 0), len(srt) - 1)])
    g = compose.LONG
    jw, jh, rw, rh = g["left"][2], g["left"][3], g["right"][2], g["right"][3]
    fixed = {}
    for key, d in by.items():
        jt, rt = key
        Sj = max(jh / jt[3], jw / jt[2])
        Sr = max(rh / rt[3], rw / rt[2])
        if d["j"]:
            cx = stt.median((b[0] + b[2]) / 2 for b in d["j"]); top = stt.median(b[1] for b in d["j"])
            jx, jy = compose._window(jt, Sj, jw, jh, (cx - 1, top, cx + 1, top + 1), 0.10)
        else:
            jx, jy = (jt[2] * Sj - jw) / 2, 0.0
        R = d["r"]
        if R:
            hm = max(b[3] - b[1] for b in R)
            R = [b for b in R if (b[3] - b[1]) >= 0.6 * hm]
            x0, x1 = min(b[0] for b in R), max(b[2] for b in R)
            top = stt.median(b[1] for b in R)
            if (x1 - x0) * Sr <= rw * 0.92 or not d["foc"]:
                cx = (x0 + x1) / 2
            else:
                cx = stt.median((b[0] + b[2]) / 2 for b in d["foc"])
            rx, ry = compose._window(rt, Sr, rw, rh, (cx - 1, top, cx + 1, top + 1))
        else:
            rx, ry = (rt[2] * Sr - rw) / 2, 0.0
        fixed[key] = {"Sj": round(Sj, 4), "jx": round(jx, 1), "jy": round(jy, 1), "Sr": round(Sr, 4), "rx": round(rx, 1), "ry": round(ry, 1)}
        lib.log(f"long framing locked for tiles {key}: {fixed[key]}")
    return fixed


_AUD = {}


def snap_quiet(segs, words, src, reach=0.2):
    """Round 7 (long): move every cut onto the quietest 20 ms between the kept word and its neighbour (a cut in the
    middle of a breath or a word onset is the click/clipped-word sound of an amateur edit)."""
    import numpy as np, subprocess
    key = str(src)
    if key not in _AUD:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True).stdout
        _AUD[key] = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    x, sr = _AUD[key], 16000

    def quietest(lo, hi):
        best, t = None, lo
        while t + 0.02 <= hi:
            q = x[int(t * sr):int((t + 0.02) * sr)]
            e = float(np.mean(q * q)) if len(q) else 0.0
            if best is None or e < best[0]:
                best = (e, t + 0.01)
            t += 0.005
        return None if best is None else best[1]
    idx = {id(w): i for i, w in enumerate(words)}
    out = []
    for s in segs:
        # every word the segment touches (a word that starts a hair before the segment start is still kept whole)
        ws = [w for w in words if w["end"] > s["start"] + 0.04 and w["start"] < s["end"] - 0.04]
        if not ws:
            out.append(s); continue
        i0, i1 = idx[id(ws[0])], idx[id(ws[-1])]
        prev_end = words[i0 - 1]["end"] if i0 > 0 else 0.0
        next_start = words[i1 + 1]["start"] if i1 + 1 < len(words) else ws[-1]["end"] + 1.0
        a = quietest(max(prev_end - 0.02, ws[0]["start"] - reach, s["start"] - reach), ws[0]["start"] + 0.03) or s["start"]
        b = quietest(ws[-1]["end"] - 0.03, min(next_start + 0.03, ws[-1]["end"] + reach, s["end"] + reach)) or s["end"]
        if s.get("start_exact"):     # round 8: the plan measured this cut on the audio envelope (ASR word edges smear)
            a = s["start"]
        if s.get("end_exact"):
            b = s["end"]
        out.append({**s, "start": round(a, 3), "end": round(b, 3)} if b - a >= 0.3 else s)
    return out


def short_judge_x(src, segs, roles):
    """Round 7 (Short): the judge panel keeps ONE spot for the whole Short (v30 jumped 130 px at the 0:18 cut)."""
    import statistics as stt
    xs = []
    for s in segs:
        lay = compose.plan_layout(compose.scan_shot(src, s["start"], s["end"]), "short", focus_idx(roles))
        xs.append(lay["top"]["keys"][0][1])
    return stt.median(xs) if xs else None


def render_segments(src, segs, mode, work: Path, tag: str, roles=None, words=None, fixed=None, judge_x=None):
    """Each segment is its own shot: measured, framed, rendered clean. Returns (clips, layouts, shots).
    fixed (round 7, long): {(judge tile, room tile): window} - every shot uses the SAME zoom and spot (no per-cut reframing,
    no pans), and Zoom-feed stutters inside a shot are smoothed (compose.find_glitches / smooth_glitches)."""
    clips, lays, shots = [], [], []
    for k, s in enumerate(segs):
        shot = compose.scan_shot(src, s["start"], s["end"])
        lay = compose.plan_layout(shot, mode, focus_idx(roles))
        runs = []
        if judge_x is not None and mode == "short":
            compose.lock_panel(lay, "top", lay["top"]["S"], judge_x, lay["top"]["keys"][0][2])
        fx = (fixed or {}).get((tuple(lay["judge_tile"]), tuple(lay["room_tile"]))) if fixed is not None else None
        if fx:
            compose.lock_panel(lay, "left", fx["Sj"], fx["jx"], fx["jy"])
            rx = fx["rx"]
            # same zoom always; the room window only moves AT A CUT, to the room person who talks in this shot (the
            # lawyer), the way a second camera angle would - never a pan inside a shot
            if words and lay["room_people"]:
                srt = sorted(lay["room_people"], key=lambda q: q[0])
                cnt = {}
                for w in words:
                    if w["start"] >= s["start"] - 0.05 and w["end"] <= s["end"] + 0.12 and str(w.get("spk", "")).startswith("room"):
                        i = min(int(w["spk"][4:]), len(srt) - 1)
                        cnt[i] = cnt.get(i, 0) + 1
                if cnt:
                    who = max(cnt, key=cnt.get)
                    if who != lay.get("default_idx", 0):
                        x0 = min(srt[who][0], srt[lay.get("default_idx", 0)][0]); x1 = max(srt[who][2], srt[lay.get("default_idx", 0)][2])
                        rt = lay["room_tile"]
                        box = (x0, srt[who][1], x1, srt[who][3]) if (x1 - x0) * fx["Sr"] <= compose.LONG["right"][2] * 0.95 else srt[who]
                        rx, _ = compose._window(rt, fx["Sr"], compose.LONG["right"][2], compose.LONG["right"][3], box)
                        lay["room_reframe"] = {"to": who, "x": round(rx, 1)}
            compose.lock_panel(lay, "right", fx["Sr"], rx, fx["ry"])
            lay["speaker_keys"] = [(0.0, lay.get("default_idx", 0))]
            if words:
                lay["speaker_check"] = speaker_visible(s, words, lay, mode)
        elif words:
            keys, runs = room_plan(s, words, lay)
            compose.set_room_keys(lay, keys)
            lay["speaker_keys"] = keys
            lay["speaker_check"] = speaker_visible(s, words, lay, mode)
        g = compose.seg_gain(src, s["start"], s["end"])
        p = work / f"{tag}_{k:02d}.mkv"
        srcp, a_, b_ = src, s["start"], s["end"]
        if fixed is not None and b_ - a_ <= 14:
            gl = compose.find_glitches(src, a_, b_, [lay["judge_tile"], lay["room_tile"]])
            if gl:
                sm = work / f"{tag}_{k:02d}_smooth.mkv"
                compose.smooth_glitches(src, a_, b_, gl, [lay["judge_tile"], lay["room_tile"]], sm)
                lib.log(f"  {tag} {k}: smoothed Zoom stutter(s) {[(round(x, 2), round(y, 2), t) for x, y, t in gl]}")
                lay["smoothed"] = [(round(x, 3), round(y, 3), t) for x, y, t in gl]
                srcp, a_, b_ = sm, 0.0, b_ - a_
        compose.render_shot(srcp, a_, b_, lay, p, gain_db=g)
        clips.append(p); lays.append(lay); shots.append(shot)
        lib.log(f"  {tag} {k}: {s['start']:.1f}-{s['end']:.1f} judge tile {shot['judge_tile']} (SFace {shot['judge_sface']:.2f}) "
                f"room {shot['room_tile']}, people {len(lay['room_people'])}, gain {g:+.1f} dB, room keys "
                f"{[(round(a, 1), b) for a, b in lay.get('speaker_keys', [])]} {shot['warn'] or ''}")
    return clips, lays, shots


def role_extras(lays, roles: dict, mode, t0, t1, track, judge_win=None, roles_shot_t0=None):
    """One tag per person, once: under (or above) their face, never on a face."""
    ex = []
    if not lays:
        return ex
    lay = lays[0]
    if mode == "short":
        g = compose.SHORT
        room_panel, rp = lay["bot"], g["bot"]
        jp, jpp = lay["top"], g["top"]
    else:
        g = compose.LONG
        room_panel, rp = lay["right"], g["right"]
        jp, jpp = lay["left"], g["left"]
    people = sorted(lay["room_people"], key=lambda p: p[0])
    items = [("JUDGE STEPHANIE BOYD", [map_box(b, jp, jpp[0], jpp[1], jpp[2], jpp[3]) for b in lay["judge_box"]][:1], jpp)]
    n_roles = sum(1 for k in range(1, 6) if (roles or {}).get(f"P{k}"))
    # P1..Pn are numbered left to right on the planner's still; if this shot sees a different number of people the numbering
    # no longer matches (Dec 8: a third person made "HER LAWYER" land on the defendant), so only the judge is tagged
    if len(people) == n_roles:
        for k, p in enumerate(people, 1):
            r = (roles or {}).get(f"P{k}")
            if not r:
                continue
            if room_panel.get("keys"):    # the panel follows the talker: map through the window actually on screen then
                x0, y0, x1, y1 = compose.window_at(room_panel, t0 - roles_shot_t0) if roles_shot_t0 is not None else compose.window_at(room_panel, 0.0)
                sx, sy = rp[2] / (x1 - x0), rp[3] / (y1 - y0)
                if not (p[0] >= x0 - 2 and p[2] <= x1 + 2 and p[1] >= y0 - 2 and p[3] <= y1 + 2):
                    continue              # not in the picture: no tag pointing at nobody
                mb = (rp[0] + (p[0] - x0) * sx, rp[1] + (p[1] - y0) * sy, rp[0] + (p[2] - x0) * sx, rp[1] + (p[3] - y0) * sy)
            else:
                mb = map_box(p, room_panel, rp[0], rp[1], rp[2], rp[3])
            if rp[0] <= (mb[0] + mb[2]) / 2 <= rp[0] + rp[2]:   # only tag people who are actually in the panel
                items.append((r.upper(), [mb], rp))
    st = captions.STYLE[mode]
    placed = []
    for text, fb, panel in items:
        a, b = (judge_win if (judge_win and "JUDGE" in text) else (t0, t1))
        faces = track.during(a, b)   # the faces on screen while THIS tag is up
        w, h = captions.tag_wh(text, mode)
        cx = (fb[0][0] + fb[0][2]) / 2 if fb else panel[0] + panel[2] / 2
        cx = min(max(cx, panel[0] + w / 2 + 10), panel[0] + panel[2] - w / 2 - 10)
        if mode == "short":
            cx = min(cx, st["safe"][2] - w / 2)
        pref = (fb[0][3] + 0.9 * (fb[0][3] - fb[0][1])) if fb else panel[1] + panel[3] - 60
        safe = (panel[0] + 10, max(panel[1] + 10, st["safe"][1] if mode == "short" else 0),
                panel[0] + panel[2] - 10, min(panel[1] + panel[3] - 10, st["safe"][3]))
        pos = captions.place_box(w, h, faces, safe, pref, cx=cx, avoid=placed)
        if pos:
            placed.append((pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2))
            ex.append({"start": a, "end": b, "style": "Tag", "cx": pos[0], "cy": pos[1], "text": f" {text} ",
                       "box": placed[-1], "tags": ("\\3c&H002A2AD6&" if "JUDGE" not in text else "") if mode == "short" else "\\fad(150,200)"})
    return ex


def align_caption_words(clean, ranges, cap_words, work):
    """Mutates cap_words: start/end become the forced-aligned times in `clean`'s audio (original kept as src_start/src_end)."""
    import align
    pieces = []
    for key, t0, t1 in ranges:
        pieces.append({"t0": t0, "t1": t1, "words": [w for w in cap_words if w.get("seg") == key]})
    try:
        n_ok, n_all = align.align_words(clean, pieces, work / "align", bias=(-0.03, 0.0))
    except Exception as e:                      # falls back to the ASR times, and says so
        lib.log(f"forced alignment failed ({e}); caption times fall back to ASR word times")
        return {"ok": False, "error": str(e)[:200]}
    shifts = []
    for w in cap_words:
        if "a_start" in w:
            w["src_start"], w["src_end"] = w["start"], w["end"]
            w["start"], w["end"] = round(w["a_start"], 3), round(max(w["a_end"], w["a_start"] + 0.04), 3)
            shifts.append(w["start"] - w["src_start"])
    import statistics
    return {"ok": True, "aligned": n_ok, "of": n_all,
            "median_shift_ms": round(1000 * statistics.median(shifts)) if shifts else 0,
            "p90_abs_shift_ms": round(1000 * sorted(abs(x) for x in shifts)[int(0.9 * len(shifts))]) if shifts else 0}


def speaker_timeline(cap_words, lays, pieces, roles):
    """Who talks when (output seconds) and which person the room panel is showing then; for the reviewer and the gates."""
    names = {"judge": "JUDGE BOYD"}
    for k in range(1, 6):
        r = roles.get(f"P{k}")
        names[f"room{k - 1}"] = (r or f"person {k}").upper()
    hp = [p for p in pieces if p["what"].startswith(("scene", "hearing"))]

    def shown(t):
        for p, lay in zip(hp, lays):
            if p["at"] <= t < p["at"] + p["dur"]:
                keys = lay.get("speaker_keys") or [(0.0, lay.get("default_idx", 0))]
                cur = keys[0][1]
                for kt, ki in keys:
                    if kt + compose.PAN_DUR * 0.5 <= t - p["at"]:
                        cur = ki
                return names.get(f"room{cur}", f"person {cur + 1}")
        return None
    runs = smooth_runs([w for w in cap_words if w.get("spk")], 1.0)
    return [{"t0": round(a, 1), "t1": round(b, 1), "talking": names.get(l, l), "room_panel_shows": shown((a + b) / 2)} for l, a, b in runs]


def context_strap(P) -> tuple[str, str]:
    """Two short lines of context for the long-form lower-third: plan long.context {main, sub} if given, else built from the
    fact-checked case card rows (DEAL / CHARGE)."""
    c = (P.get("long") or {}).get("context") or {}
    if c.get("main"):
        return c["main"], c.get("sub", "")
    rows = {r.get("label", "").upper(): r.get("value", "") for r in (P.get("long") or {}).get("case_card", {}).get("rows", [])}
    main = rows.get("CHARGE", "")
    sub = " \u00b7 ".join(x for x in [("Offer: " + rows["DEAL"]) if rows.get("DEAL") else "", "Judge Stephanie Boyd"] if x)
    return main, sub


def context_extras(P, t0, dur=4.5) -> list[dict]:
    """Silent lower-third over the live hearing (round 4): a thin red bar + two lines, bottom-left of the band under the
    panels (y 960-1050, below the caption line, never on a face), soft 0.2 s fade. Replaces the TTS narration + case card."""
    main, sub = context_strap(P)
    if not main:
        return []
    a, b = t0 + 0.3, t0 + 0.3 + dur
    x = 110
    fad = "\\fad(200,250)"
    # round 7: one clean line in the black bar ABOVE the pictures, same white outlined type as the captions and tags; no
    # red accent bar, no second line (the bottom band belongs to the captions again)
    # round 8: 52 -> 64 px (reviewer r8_l4: "make the top text twice as large"); it now sits over the top of the pictures
    return [{"start": a, "end": b, "style": "Tag", "cx": 960, "cy": 58, "text": main, "tags": f"{fad}\\fs64", "an": 5,
             "box": (60, 8, 1860, 108), "layer": 4}]
    bx = (90, 950, 1700, 1078)                    # round 4b: bigger (reviewer: "too small to read"), same spot
    ext = [{"start": a, "end": b, "style": "Lower", "cx": x, "cy": 985, "text": main, "tags": fad, "an": 4,
            "box": bx, "layer": 4},
           {"start": a, "end": b, "style": "Box", "cx": 90, "cy": 952, "layer": 4, "box": bx,
            "drawing": True, "an": 7,
            "text": "{\\p1}m 0 0 l 8 0 l 8 122 l 0 122{\\p0}", "tags": f"{fad}\\c&H3030E0&\\bord0\\shad0"}]
    if sub:
        ext.append({"start": a, "end": b, "style": "LowerSub", "cx": x, "cy": 1047, "text": sub, "tags": fad, "an": 4,
                    "box": bx, "layer": 4})
    return ext


def build_format(mode, src, words, P, work: Path, scene_label: str):
    work.mkdir(parents=True, exist_ok=True)
    W, H = W_OF[mode]
    if words and not words[0].get("spk"):          # a re-run (e.g. the fix round) re-reads the ASR: put the talker labels back
        sp = src.parent / "spk.json"
        if sp.exists():
            d = lib.jload(sp, {})
            if d.get("n") == len(words):
                for w, l in zip(words, d["labels"]):
                    w["spk"] = l
    parts, cap_words, t = [], [], 0.0
    ranges = []   # (seg key, output t0, t1): where each group of caption words sits in the final audio
    jumps = []   # (output time, seconds skipped in the source) where the edit leaps ahead
    info = {"mode": mode, "pieces": []}
    # ROUND 8 (craft.py, SHORTS_PLAYBOOK.md) - the nightly default for both formats: big faces, a framing change at every
    # clean cut, pieces never static for more than ~6-7.5 s, reaction punch-ins, J-cuts, crossfaded sound + room tone.
    if mode == "short":
        segs = tighten(snap_segments(P["short"]["segments"], words), words, 1.4, src, min_piece=1.5)
        segs = snap_quiet(segs, words, src)
        segs = craft.split_long(segs, words, "short", src)
        lays, shots = craft.plan_frames(src, segs, "short", words, P.get("roles"), P["short"].get("react") or [])
        clips, ds, pcuts = craft.render_pieces(src, segs, lays, work, "s")
        for k, (s, d) in enumerate(zip(segs, ds)):
            cap_words += seg_words(words, s["start"], s["start"] + d, t, k)
            ranges.append((k, t, t + d))
            if k and not s.get("cont") and s["start"] - segs[k - 1]["end"] > 60:
                jumps.append((t + craft.J, s["start"] - segs[k - 1]["end"]))
            info["pieces"].append({"what": f"scene {s['start']:.1f}-{s['end']:.1f}", "at": round(t, 2), "dur": round(d, 3),
                                   "craft": lays[k]["craft"]})
            t += d
        parts = list(clips)
        hearing_t0 = 0.0
        hlays, body_lays, n_co = lays[:1], lays, 0
    else:
        # cold open (round 8): the judge's line + what she did (the car), both straight from the hearing, before the hearing
        co = P["long"].get("cold_open") or [P["hook"]]
        co = tighten([dict(c) for c in co], words, 1.3, src, min_piece=1.0)
        co = snap_quiet(co, words, src)
        body = tighten(snap_segments(P["long"]["segments"], words), words, 1.3, src, min_piece=1.2)
        body = snap_quiet(body, words, src)
        co = craft.split_long(co, words, "long", src)
        body = craft.split_long(body, words, "long", src)
        n_co = len(co)
        segs = co + body
        if (P["long"].get("narration") or "").strip():
            info["narration_dropped"] = "round 4: no synthesized voice in the opening"
        lays, shots = craft.plan_frames(src, segs, "long", words, P.get("roles"), P["long"].get("react") or [])
        clips, ds, pcuts = craft.render_pieces(src, segs, lays, work, "l")
        for k, (s, d) in enumerate(zip(segs, ds)):
            cap_words += seg_words(words, s["start"], s["start"] + d, t, k)
            ranges.append((k, t, t + d))
            if k > n_co and not s.get("cont") and s["start"] - segs[k - 1]["end"] > 60:
                jumps.append((t + craft.J, s["start"] - segs[k - 1]["end"]))
            what = "cold open" if k < n_co else f"hearing {s['start']:.1f}-{s['end']:.1f}"
            info["pieces"].append({"what": what, "at": round(t, 2), "dur": round(d, 3), "craft": lays[k]["craft"]})
            t += d
        parts = list(clips)
        hearing_t0 = round(sum(ds[:n_co]), 3)
        hlays, body_lays = lays[:n_co], lays[n_co:]
    info["picture_cuts"] = pcuts
    # the tail: REAL footage straight on from the last word, same framing. Short: 0.6 s on the faces, only room tone
    # under it (the judge's next words must not be heard), no fade, no card (playbook R7: stop within ~1 s). Long: 2.2 s,
    # the sound dips away and the picture fades under the outcome card (round 7 end, kept).
    ls, ld = segs[-1], ds[-1]
    tail = work / "tail.mkv"
    import copy
    tl = copy.deepcopy(lays[-1])
    hd_want = 2.2 if mode == "long" else 0.6   # round 8: long 2.8 -> 2.2 (cleaner end, card still readable)
    compose.render_shot(src, ls["start"] + ld, ls["start"] + ld + hd_want, tl, tail, tail_out=(0.6, 0.5) if mode == "long" else None)
    hd = compose.duration(tail)
    parts.append(tail); info["pieces"].append({"what": "tail (real footage)", "at": round(t, 2), "dur": round(hd, 2)})
    gains, prev_g = [], 0.0
    for s in segs:
        g_ = prev_g if s.get("cont") else compose.seg_gain(src, s["start"], s["end"])
        gains.append(g_); prev_g = g_
    vclean = compose.concat(parts, work / "clean_v.mkv")
    total_v = compose.duration(vclean)
    wav = work / "sound.wav"
    # round 8b: the long tail too gets room tone only (reviewer r8_l3: the real audio ran into "The court will..." and cut off)
    tail_spec = ("tone", hd)
    info["sound"] = craft.assemble(src, segs, ds, gains, total_v, wav, tail=tail_spec)
    if True:
        clean = craft.mux(vclean, wav, work / "clean.mkv")
    lays = body_lays
    t += hd
    total = compose.duration(clean)
    # caption timing: find every caption word in the FINAL cut's audio (forced alignment), never trust source timestamps
    info["align"] = align_caption_words(clean, ranges, cap_words, work)
    # captions placed around the faces actually on screen
    track = captions.FaceTrack(clean)
    cards = captions.chunk(cap_words, mode, P.get("keywords") or [])
    extras = []
    # long (round 4): the name tags sit on the cold open (0.3-2.9 s, same shot as the hook, like the Short) and the
    # context lower-third owns the first ~4.5 s of the hearing, so there are never 3 labels at once. v19 put the tags at
    # 8-11 s and 'THE DEFENDANT' landed on the lawyer when the room panel followed him (reviewer, Dec 8 v19).
    roles_at = (0.0, 2.8) if mode == "short" else (0.3, 2.9)
    # Short: the room tags say who is in trouble right away; the judge's tag follows, so 0:00 isn't cluttered
    # round 8: the Short has no name tags (the one-line hook carries the who/what in 0-1 s; three labels at 0:00 was clutter)
    tags = [] if mode == "short" else role_extras(hlays, P.get("roles") or {}, mode, roles_at[0], roles_at[1], track,
                                                  judge_win=None, roles_shot_t0=0.0)
    extras += tags
    hook_text = ((P.get(mode) or {}).get("hook_text") or "").strip() if mode == "short" else ""
    if hook_text:
        # round 8 (playbook R1): one line on screen from the first frame, our own words, the question the clip answers.
        # Never a name, a cause number or "guilty". Above the judge's head, same type as the captions, no box, no fade-in.
        hsz = int((P[mode].get("hook_size") or 60))
        w, h = captions.text_box([hook_text], hsz, 6, mode)
        hy = float(P[mode].get("hook_y") or 300)
        h_end = min(float(P[mode].get("hook_until") or 4.0), total - 1)
        if info.get("picture_cuts"):
            h_end = min(h_end, info["picture_cuts"][0] - 0.04)   # the punch-in at the first cut lifts the judge's head
        extras.append({"start": 0.0, "end": h_end, "style": "Top", "cx": 540, "cy": hy, "text": hook_text,
                       "tags": f"\\fs{hsz}\\fad(0,200)", "layer": 4, "box": (540 - w / 2, hy - h / 2, 540 + w / 2, hy + h / 2)})
        info["hook_text"] = {"text": hook_text, "y": hy, "until": h_end, "w": round(w), "h": round(h)}
    if mode == "long":
        extras += context_extras(P, hearing_t0)
    for jt, gap in jumps:
        e = later_tag(jt, gap, mode, track)
        if e:
            extras.append(e)
    st = captions.STYLE[mode]
    # round 4: no templated text over the Short's cold open (the hook line speaks for itself); setup_line is ignored
    setup = ""
    if setup:
        lines_ = [setup] if len(setup) <= 22 else [setup[:setup.rfind(" ", 0, len(setup) // 2 + 6)], setup[setup.rfind(" ", 0, len(setup) // 2 + 6) + 1:]]
        w, h = captions.text_box(lines_, 62, 6, mode)
        av = [e["box"] for e in extras if e["start"] < 3.0]
        # the top band above the judge's head first; the seam belongs to the spoken hook caption
        pos = captions.place_box(w, h, track.during(0, 3.0), (60, 60, 1020, 880), 130, avoid=av)
        if pos:
            extras.append({"start": 0.0, "end": 3.0, "style": "Top", "cx": pos[0], "cy": pos[1], "text": "\\N".join(lines_),
                           "box": (pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2)})
        else:
            info.setdefault("flags", []).append("setup line dropped: no face-free spot")
    oc = P.get("outcome_card") or {}
    if oc.get("main") and mode == "long":      # round 8: no end card on the Short (playbook R7: land and stop)
        o0 = max(hearing_t0, total - hd - 4.5)
        main, sub = oc["main"].upper(), (oc.get("sub") or "").upper()
        cw = max(len(main) * 40, len(sub) * 26) + 80
        ch = 150 if sub else 100
        pos = None
        if mode == "long":
            # round 4: the outcome card sits at the BOTTOM of the black band (y 940-1060), under the caption line, so the
            # sentence caption keeps its fixed spot (v24: the card took the band and pushed the caption up onto the picture)
            # v27: even pinned low, 2-line sentence captions still got pushed onto the picture. Now the card only comes up
            # once the last caption is gone (the hold on the outcome), centred in the empty band, big enough to read.
            last = max((c["end"] for c in cards), default=0.0)
            if total - (last + 0.05) >= 1.2:
                o0 = max(o0, last + 0.05)
            # round 7: ~0.9 s of her real reaction with nothing on top, then the card (the picture fades out under it)
            o0 = max(o0, (total - hd) + 0.9)
            ch = 150
            cw = max(len(main) * 44, len(sub) * 21) + 80
            # round 5: captions sit on the seam in the middle of the picture, so the end card goes back to the bottom band
            pos = (960, 930)
        for _ in range(2 if pos is None else 0):
            pos = captions.place_box(cw, ch, track.during(o0, total), st["safe"], st["pref_y"] + (260 if mode == "short" else -380))
            if pos:
                break
        if pos:
            txt = (f"{{\\fad(250,0)\\fs84}}{main}" + (f"\\N{{\\fs40\\c&H00DDDDDD&}}{sub}" if sub else "")) if mode == "long" else \
                main + (f"\\N{{\\fs38}}{sub}" if sub else "")
            extras.append({"start": o0, "end": total, "style": "Card", "cx": pos[0], "cy": pos[1], "text": txt, "layer": 3,
                           "box": (pos[0] - cw / 2, pos[1] - ch / 2, pos[0] + cw / 2, pos[1] + ch / 2)})
        else:
            info.setdefault("flags", []).append("outcome card: no face-free spot")

    def avoid(a, b):
        return [e["box"] for e in extras if e["start"] < b and a < e["end"]]
    flags = captions.place_all(cards, track, mode, extra_avoid=avoid)
    ass = work / f"{mode}.ass"
    ass.write_text(captions.ass_header(mode) + "\n" + "\n".join(captions.ass_events(cards, extras)) + "\n", encoding="utf-8")
    final = work / f"{mode}_final.mp4"
    import align
    af = align.FINAL_AF
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(clean), "-vf",
             f"ass='{lib.ffesc(ass)}':fontsdir='{lib.ffesc(lib.FONTS)}'", "-af", af, "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", str(final)])
    info.update({"final": str(final), "clean": str(clean), "duration": round(total, 2), "cards": cards, "extras": extras,
                 "caption_flags": flags, "hearing_t0": hearing_t0, "layouts": lays})
    info["speaker_timeline"] = speaker_timeline(cap_words, lays, info["pieces"], P.get("roles") or {})
    sc = [l.get("speaker_check") for l in lays if l.get("speaker_check")]
    info["speaker_check"] = {"words": sum(c["words"] for c in sc), "on_screen": sum(c["on_screen"] for c in sc),
                             "misses": [m for c in sc for m in c["misses"]][:20]}
    # chapters / thumbnail (long-form)
    if mode == "long":
        ch = [("0:00", "Cold open and the case")]
        titles = P["long"].get("chapters") or []
        hp = [p for p in info["pieces"] if p["what"].startswith("hearing")]
        if titles and hp:
            idx = [0] + [round(i * len(hp) / len(titles)) for i in range(1, len(titles))]
            last_at = 0
            for ti, ix in zip(titles, idx):
                at = hp[min(ix, len(hp) - 1)]["at"]
                if at - last_at >= 10:
                    ch.append((lib.hms(at), ti)); last_at = at
        info["chapters"] = ch
        tq = P["long"].get("thumb_quote") or {}
        tt = hearing_t0 + 1.0
        for p, s in zip(hp, segs):
            n = float(tq.get("near") or -1)
            if s["start"] <= n <= s["end"]:
                tt = p["at"] + (n - s["start"]) + 0.6
        # the finished thumbnail is made by hand in ChatGPT from the real frames: the build writes the plan, the prompts and the
        # reference frames (thumbplan.py). The old frame-and-text composite stays only as a rough DRAFT in the work folder.
        try:
            info["thumb_plan"] = thumbplan.make(src, words, P, work / "thumb", scene_label)
        except Exception as e:  # noqa: BLE001
            lib.log(f"thumbplan failed: {e}")
        fr = graphics.still(clean, min(tt, total - 2), work / "thumb_frame.png")
        info["thumbnail_draft"] = graphics.thumbnail(fr, tq.get("text") or P["hook"]["text"][:30], work / "thumbnail_DRAFT.jpg", lays[0],
                                                     P.get("roles"))
    lib.jsave(work / f"{mode}_build.json", info)
    lib.log(f"{mode}: built {final.name} {total:.1f}s, {len(cards)} caption cards, {len(flags)} placement flags")
    return info


def label_speakers(src, words, a, b, off, work):
    """Who talks at every word (judge / room0 / room1 ...): voices clustered, matched to the faces whose mouths move."""
    import speakers
    try:
        mid = (a + b) / 2 - off
        shot = compose.scan_shot(src, max(0, mid - 20), mid + 20)
        lay = compose.plan_layout(shot, "short")
        people = {"judge": tuple(lay["judge_box"][0])} if lay["judge_box"] else {}
        for i, p in enumerate(sorted(lay["room_people"], key=lambda q: q[0])[:3]):
            people[f"room{i}"] = tuple(int(v) for v in p)
        dur = lib.probe(src)["duration"]
        mo = speakers.mouth_scores(src, 0.0, dur, people)
        labs = speakers.diarize(src, 0.0, dur, words, work, 5, mo)
        for w, l in zip(words, labs):
            w["spk"] = l
        lib.jsave(src.parent / "spk.json", {"n": len(words), "labels": labs})
        from collections import Counter
        lib.log(f"speakers: {dict(Counter(labs))}")
    except Exception as e:
        lib.log(f"speaker detection failed ({e}); framing stays on the default person")


def apply_word_fixes(words, fixes):
    """Plan 'word_fixes' (round 4): the word-timestamp ASR sometimes mishears a phrase that the other models agree on
    (Dec 8: large-v3 full pass 'i'm just like our 10th time', vs medium.en + large-v3 on the clip 'This is like our 10th
    time', small.en 'It's like'). Each fix {near, from, to, start, end} swaps the SAME number of words in place (speaker
    labels are per word index), with times spread over [start, end] measured from the clip pass. Captions must be the words
    heard."""
    for f in fixes:
        frm, to = f["from"].lower().split(), f["to"].split()
        if len(frm) != len(to):
            lib.log(f"word fix skipped (word count differs): {f}"); continue
        best = None
        for i in range(len(words) - len(frm) + 1):
            if [lib.norm(w["word"]) for w in words[i:i + len(frm)]] == [lib.norm(x) for x in frm]:
                d = abs(words[i]["start"] - float(f["near"]))
                if d < 5 and (best is None or d < best[0]):
                    best = (d, i)
        if best is None:
            lib.log(f"word fix not found: {f}"); continue
        i = best[1]; a, b = float(f["start"]), float(f["end"]); step = (b - a) / len(to)
        for k, t in enumerate(to):
            words[i + k] = {**words[i + k], "word": t, "start": round(a + k * step, 3), "end": round(a + (k + 1) * step - 0.02, 3)}
        lib.log(f"word fix at {a:.2f}: {f['from']!r} -> {f['to']!r}")


def build(vid, a, b, out: Path, notes="", only=None, P=None):
    out.mkdir(parents=True, exist_ok=True)
    src, off = lib.get_scene(vid, a, b)
    words = lib.asr(src, src.parent / "asr")["words"]
    import punct
    punct.mark_sentence_ends(words, src, src.parent / "asr")
    apply_word_fixes(words, (P or {}).get("word_fixes") or [])
    label_speakers(src, words, a, b, off, out / "_speakers")     # who talks when: framing, the read-out check, the thumbnail type
    for f in (P or {}).get("spk_fixes") or []:
        # plan override of the talker label where the voice clustering was wrong, checked on pitch (Dec 8: 'I think so.
        # I don't know.' 14.9-16.1 median F0 265 Hz = the defendant (251 Hz), not the lawyer (164 Hz))
        n = 0
        for w in words:
            if float(f["from"]) <= w["start"] < float(f["to"]):
                w["spk"] = f["spk"]; n += 1
        lib.log(f"speaker fix {f['from']}-{f['to']} -> {f['spk']} ({n} words)")
    if P is None:
        # what's on screen, for the editor
        mid = (a + b) / 2 - off
        shot = compose.scan_shot(src, max(0, mid - 20), mid + 20)
        lay = compose.plan_layout(shot, "short")
        still = layout_still(src, mid, shot, lay, out / "layout_still.jpg")
        P = planmod.make_plan(out / "_plan", words, notes, still)
        if not P.get("worth_it", True):
            lib.log("plan: the editor says a stranger would not keep watching; nothing built")
            return {"worth_it": False}
        if P.get("problems"):
            lib.log(f"plan problems after retry: {P['problems']}")
            raise RuntimeError(f"plan still has problems: {P['problems']}")
    lib.jsave(out / "plan.json", P)
    res = {"video_id": vid, "scene": [a, b], "source_file": str(src), "source_offset": off, "plan": P}
    for mode in ("long", "short"):
        if only and mode != only:
            continue
        res[mode] = build_format(mode, src, words, P, out / mode, f"{vid} {a}-{b}")
    lib.jsave(out / "build.json", {k: v for k, v in res.items() if k != "plan"})
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--vid", required=True); ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--end", type=float, required=True)
    ap.add_argument("--out", default=None); ap.add_argument("--notes", default=""); ap.add_argument("--only", default=None)
    ap.add_argument("--plan", default=None, help="reuse a saved plan.json (no model call)")
    x = ap.parse_args()
    out = Path(x.out or (lib.TRAY_ROOT / "_work" / f"{x.vid}_{int(x.start)}_{int(x.end)}_{time.strftime('%m%d_%H%M')}"))
    build(x.vid, x.start, x.end, out, x.notes, x.only, lib.jload(x.plan) if x.plan else None)
