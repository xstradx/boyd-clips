"""Picture: find the Zoom tiles, who is where, and frame each shot.

Room framing (HOW_WE_EDIT.md): show the room, not one blown-up face. The judge panel is framed on Judge Boyd;
the room panel is framed on EVERYONE standing there (defendant, lawyer, deputy), never past MAX_SCALE.
If the room needs more width than the panel's shape allows, we keep the width (all the people) and fill the
leftover height with a blurred, darkened copy of the same picture instead of zooming in further.
Every shot (segment) is measured on its own, because Zoom layouts change mid-stream.
"""
from __future__ import annotations
import json, subprocess, tempfile
from pathlib import Path
import lib

MAX_SCALE = 2.5

# output geometry. Panels TOUCH edge to edge (no divider, no blurred filler inside a panel); the only soft band is the
# bottom strip of the Short, under the Shorts buttons.
# Round 8 (SHORTS_PLAYBOOK.md, craft.py): faces big, frame filled. Short: judge panel 0-900, room panel 900-1920, NO dead
# band (the old 280 px blurred strip under the room panel is gone). Long: both panels fill everything above the caption
# band (0-780), captions in the black band 780-1080 (old look, old bottom spot).
SHORT = {"W": 1080, "H": 1920, "top": (0, 0, 1080, 900), "bot": (0, 900, 1080, 1020)}
LONG = {"W": 1920, "H": 1080, "left": (0, 0, 960, 780), "right": (960, 0, 960, 780), "band": (0, 780, 1920, 300)}
ROOM_ZOOM = 2.6        # the person speaking in the room panel (Short and long-form)
JUDGE_ZOOM = {"short": 2.5, "long": 2.0}
PAN_DUR = 0.55         # seconds a pan takes (smoothstep, no snapping)
HEAD_AT = 0.10         # head top sits this far down a panel when there is room to choose


def _samples(src: Path, a: float, b: float, fps: float):
    import cv2
    n = max(2, int((b - a) * fps))
    step = (b - a) / n
    out = []
    for i in range(n):
        t = a + (i + 0.5) * step
        img = lib.frame_at(src, t)
        if img is not None:
            out.append((t, img))
    return out


def split_wide(tiles):
    """Zoom often draws two 16:9 tiles touching with no gutter; one 'tile' 3.6:1 wide is really two (or more)."""
    out = []
    for x, y, w, h in tiles:
        k = int(round((w / max(1, h)) / (16 / 9)))
        if k >= 2:
            tw = w / k
            out += [(int(x + i * tw) + (4 if i else 0), y, int(tw) - 4, h) for i in range(k)]
        else:
            out.append((x, y, w, h))
    return sorted(out, key=lambda r: (r[1] // 50, r[0]))


def scan_shot(src: Path, a: float, b: float, fps: float = 0.5, max_n: int = 12) -> dict:
    """Tiles, the judge tile, the room tile and the face boxes (source px) for one shot."""
    import numpy as np
    dur = max(0.5, b - a)
    fps = min(fps, max_n / dur) if dur * fps > max_n else max(fps, min(3, 4 / dur))
    smp = _samples(src, a, b, fps)
    if not smp:
        raise RuntimeError(f"no frames at {a}-{b} in {src}")
    # drop Zoom's green talker border (top/sides) and the name label strip at the bottom ("Judge Boyd", "187th DC")
    lab = int(round(22 * smp[0][1].shape[0] / 720))
    tiles = [(x + 3, y + 5, w - 6, h - 5 - lab) for x, y, w, h in split_wide(lib.L.tiles_of(smp[len(smp) // 2][1]))]
    faces = {i: [] for i in range(len(tiles))}
    js = {i: [] for i in range(len(tiles))}
    for t, img in smp:
        for i, r in enumerate(tiles):
            fs = lib.L.faces_in(img, r)
            for f in fs:
                faces[i].append((t, [float(v) for v in f[:4]], float(f[14])))
            if fs:
                big = max(fs, key=lambda f: f[3])
                s = lib.L.judge_score(img, big)
                if s is not None:
                    js[i].append(s)
    med = {i: (float(np.median(v)) if v else -1.0) for i, v in js.items()}
    jt = max(med, key=lambda i: med[i]) if tiles else 0
    # the room: the non-judge tile with the most face area (skips the lawyer's laptop tile and black tiles)
    def area(i):
        return sum(f[1][2] * f[1][3] for f in faces[i]) / max(1, len(smp))
    others = [i for i in range(len(tiles)) if i != jt]
    rt = max(others, key=area) if others else jt
    warn = []
    if med.get(jt, -1) < 0.3:
        warn.append(f"judge identity weak (SFace {med.get(jt, -1):.2f})")
    if rt == jt:
        warn.append("only one Zoom tile: judge and room share it")
    return {"a": a, "b": b, "tiles": tiles, "judge_tile": jt, "room_tile": rt, "judge_sface": med.get(jt),
            "faces": {str(k): v for k, v in faces.items()}, "n": len(smp), "warn": warn}


def _people(faces, n_samples, min_seen=0.25):
    """Cluster face boxes by x; keep people seen in >= min_seen of samples. Returns [(x0,y0,x1,y1)] median boxes."""
    if not faces:
        return []
    xs = sorted(faces, key=lambda f: f[1][0] + f[1][2] / 2)
    groups, cur = [], [xs[0]]
    for f in xs[1:]:
        p = cur[-1][1]
        if (f[1][0] + f[1][2] / 2) - (p[0] + p[2] / 2) > 0.6 * max(p[2], f[1][2]):
            groups.append(cur)
            cur = []
        cur.append(f)
    groups.append(cur)
    out = []
    hmax = max(sorted(g[1][3] for g in grp)[len(grp) // 2] for grp in groups)
    for g in groups:
        seen = len({round(f[0], 2) for f in g}) / max(1, n_samples)
        med = lambda k: sorted(f[1][k] for f in g)[len(g) // 2]
        if seen >= min_seen and med(3) >= 0.4 * hmax:
            # the span the person actually moves through (10th-90th percentile), not one median pose
            x0s = sorted(f[1][0] for f in g); x1s = sorted(f[1][0] + f[1][2] for f in g)
            y0s = sorted(f[1][1] for f in g); y1s = sorted(f[1][1] + f[1][3] for f in g)
            q = lambda v, p: v[min(len(v) - 1, int(p * len(v)))]
            out.append((q(x0s, 0.1), q(y0s, 0.1), q(x1s, 0.9), q(y1s, 0.9)))
    return out


def _merge_overlaps(people: list) -> list:
    """Two detections of the SAME person (boxes that overlap horizontally (in v16 the two defendant boxes overlapped by 27% of the smaller one; separate people never overlap), e.g.
    the defendant leaning, detected at two positions) become one person. Otherwise the speaker labels (room0 =
    defendant, room1 = lawyer, left to right) point at the wrong box: Dec 8 v16 16-19 s, 3 'people' = defendant,
    defendant again, lawyer, so the lawyer's line showed the defendant."""
    ppl = sorted([tuple(p) for p in people], key=lambda q: q[0])
    out = []
    for p in ppl:
        if out:
            q = out[-1]
            ov = min(q[2], p[2]) - max(q[0], p[0])
            if ov > 0.2 * min(q[2] - q[0], p[2] - p[0]):
                out[-1] = (min(q[0], p[0]), min(q[1], p[1]), max(q[2], p[2]), max(q[3], p[3]))
                continue
        out.append(p)
    return out


def _window(tile, S, ow, oh, face, head_at=HEAD_AT):
    """Top-left (x, y) of an ow x oh window inside the tile scaled by S, centred on `face` (source px box), clamped so the
    window never leaves the tile (so a panel is ALWAYS fully covered by picture)."""
    tx, ty, tw, th = tile
    cx = (face[0] + face[2]) / 2
    x = (cx - tx) * S - ow / 2
    y = (face[1] - ty) * S - head_at * oh
    return (min(max(0.0, x), max(0.0, tw * S - ow)), min(max(0.0, y), max(0.0, th * S - oh)))


def _panel(tile, S, ow, oh, x, y):
    tx, ty, tw, th = tile
    return {"tile": [int(tx), int(ty), int(tw), int(th)], "S": round(S, 4), "ow": ow, "oh": oh, "fill": False,
            "keys": [(0.0, round(x, 1), round(y, 1))], "scale": round(S, 3),
            "crop": [round(tx + x / S), round(ty + y / S), round(ow / S), round(oh / S)]}


def plan_layout(shot: dict, mode: str, focus_role_idx=None) -> dict:
    """Both panels are full-height covers of their Zoom tile: the judge panel on the judge, the room panel on one person
    at a time (keys are added later by `set_room_keys`, following whoever is speaking)."""
    tiles = shot["tiles"]
    jt, rt = shot["judge_tile"], shot["room_tile"]
    fj = [tuple(f) for f in shot["faces"][str(jt)]]
    fr = [tuple(f) for f in shot["faces"][str(rt)]]
    judge = _people(fj, shot["n"], 0.25)
    judge = [max(judge, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))] if judge else []
    room = _merge_overlaps(_people(fr, shot["n"], 0.25))
    g = SHORT if mode == "short" else LONG
    (jn, rn) = ("top", "bot") if mode == "short" else ("left", "right")
    jw, jh = g[jn][2], g[jn][3]
    rw, rh = g[rn][2], g[rn][3]
    jtile, rtile = tiles[jt], tiles[rt]
    sj = max(jh / jtile[3], jw / jtile[2], JUDGE_ZOOM[mode])
    jface = judge[0] if judge else (jtile[0] + jtile[2] / 2 - 40, jtile[1], jtile[0] + jtile[2] / 2 + 40, jtile[1] + 100)
    jx, jy = _window(jtile, sj, jw, jh, jface, 0.10)
    sr = max(rh / rtile[3], rw / rtile[2], ROOM_ZOOM)
    srt = sorted(room, key=lambda p: p[0])
    foc = srt[focus_role_idx] if focus_role_idx is not None and 0 <= focus_role_idx < len(srt) else None
    if foc is None and srt:
        foc = max(srt, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))
    rface = foc or (rtile[0] + rtile[2] / 2 - 40, rtile[1] + rtile[3] * 0.3, rtile[0] + rtile[2] / 2 + 40, rtile[1] + rtile[3] * 0.5)
    rx, ry = _window(rtile, sr, rw, rh, rface)
    return {"mode": mode, jn: _panel(jtile, sj, jw, jh, jx, jy), rn: _panel(rtile, sr, rw, rh, rx, ry),
            "judge_tile": jtile, "room_tile": rtile, "room_people": room, "judge_box": judge, "room_key": rn,
            "default_idx": (srt.index(foc) if foc in srt else 0)}


def set_room_keys(lay: dict, runs: list[tuple[float, int]]):
    """runs: [(t_rel_seconds, person_index_sorted_left_to_right)] - the room panel pans to that person starting at t_rel."""
    p = lay[lay["room_key"]]
    srt = sorted(lay["room_people"], key=lambda q: q[0])
    if not srt:
        return
    keys = []
    for t, i in runs:
        face = srt[min(max(i, 0), len(srt) - 1)]
        x, y = _window(p["tile"], p["S"], p["ow"], p["oh"], face)
        if keys and abs(keys[-1][1] - x) < 2 and abs(keys[-1][2] - y) < 2:
            continue
        keys.append((round(t, 3), round(x, 1), round(y, 1)))
    if keys:
        keys[0] = (0.0, keys[0][1], keys[0][2])
        p["keys"] = keys
        tx, ty = p["tile"][0], p["tile"][1]
        p["crop"] = [round(tx + keys[0][1] / p["S"]), round(ty + keys[0][2] / p["S"]), round(p["ow"] / p["S"]), round(p["oh"] / p["S"])]


def window_at(p: dict, t: float):
    """(x0, y0, x1, y1) in SOURCE px that the panel shows at time t (s from the start of the shot)."""
    def val(k):
        v = p["keys"][0][k]
        for i in range(1, len(p["keys"])):
            u = min(1.0, max(0.0, (t - p["keys"][i][0]) / PAN_DUR))
            v += (p["keys"][i][k] - p["keys"][i - 1][k]) * u * u * (3 - 2 * u)
        return v
    S = p["S"]
    x, y = val(1), val(2)
    tx, ty = p["tile"][0], p["tile"][1]
    return (tx + x / S, ty + y / S, tx + (x + p["ow"]) / S, ty + (y + p["oh"]) / S)


def _expr(p: dict, k: int) -> str:
    e = f"{p['keys'][0][k]:.2f}"
    for i in range(1, len(p["keys"])):
        d = p["keys"][i][k] - p["keys"][i - 1][k]
        if abs(d) < 0.5:
            continue
        u = f"clip((t-{p['keys'][i][0]:.3f})/{PAN_DUR},0,1)"
        e += f"+({d:.2f})*({u}*{u}*(3-2*{u}))"
    return e


HL = "lutyuv=y='if(gt(val,200),200+(val-200)*0.4,val)'"   # roll off blown ceiling lights only; faces untouched


def _panel_chain(inp: str, p: dict, tag: str) -> str:
    """Tile -> scaled up by S (whole pixels move smoothly) -> a window that glides between keys (never snaps)."""
    tx, ty, tw, th = p["tile"]
    S = p["S"]
    sw, sh = int(round(tw * S / 2)) * 2, int(round(th * S / 2)) * 2
    return (f"[{inp}]crop={tw}:{th}:{tx}:{ty},scale={sw}:{sh}:flags=lanczos,unsharp=5:5:{0.5 if S >= 2.4 else 0.0}:5:5:0,{HL},eq=contrast=1.03:saturation=1.05,"
            f"crop={p['ow']}:{p['oh']}:x='{_expr(p, 1)}':y='{_expr(p, 2)}':exact=1,setsar=1[{tag}]")


def seg_gain(src: Path, a: float, b: float, target=-18.0, cap=8.0) -> float:
    """Gain (dB) that brings this stretch's speech to `target` LUFS (court mics differ a lot between people)."""
    import re
    p = lib.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{b - a:.3f}", "-vn",
                 "-af", "ebur128", "-f", "null", "-"], check=False)
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", p.stderr)
    if not m:
        return 0.0
    i = float(m[-1])
    return max(-cap, min(cap, target - i)) if i > -70 else 0.0


def lock_panel(lay: dict, key: str, S: float, x: float, y: float):
    """Round 7 (long): replace a panel with a FIXED window (same zoom and spot in every shot, no pans)."""
    p = lay[key]
    tx, ty, tw, th = p["tile"]
    x = min(max(0.0, x), max(0.0, tw * S - p["ow"]))
    y = min(max(0.0, y), max(0.0, th * S - p["oh"]))
    lay[key] = _panel(p["tile"], S, p["ow"], p["oh"], x, y)


def render_shot(src: Path, a: float, b: float, lay: dict, out: Path, afade=0.04, gain_db=0.0, tail_out=None):
    """One shot, clean (no text): layout + audio with tiny fades at both joins (no clicks).
    tail_out (round 7, the long's last shot): (audio fade-out seconds, picture fade-to-black seconds) - the real footage
    keeps running after the last line while the sound dips away and the picture fades out (no frozen still)."""
    d = round((b - a) * 30) / 30
    if lay["mode"] == "short":
        g = SHORT
        if "band" in g:
            fc = ("[0:v]split[v1][v2];" + _panel_chain("v1", lay["top"], "top") + ";" + _panel_chain("v2", lay["bot"], "bot0") + ";"
                  "[bot0]split[bot][bb];"
                  f"[bb]crop={g['W']}:{g['band'][3]}:0:{g['bot'][3] - g['band'][3]},boxblur=24:3,eq=brightness=-0.28:saturation=0.55[band];"
                  "[top][bot][band]vstack=3,fps=30,format=yuv420p[vo]")
        else:
            fc = ("[0:v]split[v1][v2];" + _panel_chain("v1", lay["top"], "top") + ";" + _panel_chain("v2", lay["bot"], "bot") + ";"
                  "[top][bot]vstack=2,fps=30,format=yuv420p[vo]")
    else:
        g = LONG
        fc = ("[0:v]split[v1][v2];" + _panel_chain("v1", lay["left"], "lt") + ";" + _panel_chain("v2", lay["right"], "rt") + ";"
              "[lt][rt]hstack=2[tiles];"
              f"color=c=0x0b0b0d:s={g['W']}x{g['band'][3]}:r={lib.FPS}[band];"
              + (f"color=c=0x0b0b0d:s={g['W']}x{g['topband'][3]}:r={lib.FPS}[tb];[tb][tiles][band]vstack=3,fps=30,format=yuv420p[vo]"
                 if "topband" in g else "[tiles][band]vstack=2,fps=30,format=yuv420p[vo]"))
    if tail_out:
        ad, vd = tail_out
        fc = fc.replace("format=yuv420p[vo]", f"format=yuv420p,fade=t=out:st={max(0, d - vd):.3f}:d={vd}[vo]")
        fc += f";[0:a]aresample=48000,volume={gain_db:.2f}dB,afade=t=in:d={afade},afade=t=out:st=0.05:d={ad}:curve=qsin[ao]"
    else:
        fc += f";[0:a]aresample=48000,volume={gain_db:.2f}dB,afade=t=in:d={afade},afade=t=out:st={max(0, d - afade):.3f}:d={afade}[ao]"
    # round 8: exact frame count. "-t d" alone sometimes gave one extra frame (start off the 30 fps grid), and those
    # frames added up to a 2-5 frame drift between the planned picture cuts / sound slots and the real picture.
    nf = int(round(d * 30))
    fc = fc.replace("[0:a]aresample=48000,", f"[0:a]atrim=0:{d:.4f},asetpts=PTS-STARTPTS,aresample=48000,")
    lib.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{d + 0.2:.3f}", "-filter_complex", fc,
             "-map", "[vo]", "-map", "[ao]", "-frames:v", str(nf), "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-r", "30",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)])
    return out


def concat(parts: list[Path], out: Path):
    lst = out.with_suffix(".txt")
    lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in parts), encoding="utf-8")
    lib.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return out


def duration(p: Path) -> float:
    return lib.probe(p)["duration"]


def find_glitches(src: Path, a: float, b: float, tiles, fps=30.0):
    """Round 7: Zoom-feed stutters inside a shot (a tile freezes, then jumps). Returns [(t0, t1, tile_index)] source
    seconds of frames to smooth: a frame-to-frame change > 3.5x the local median and > 4 (0-255 gray, 320 px wide)."""
    import numpy as np
    W, H = 320, 180
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{b - a:.3f}", "-vf",
                          f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8)
    n = len(f) // (W * H)
    if n < 8:
        return []
    f = f[:n * W * H].reshape(n, H, W).astype(np.float32)
    pr = lib.probe(src)
    sx, sy = W / pr["width"], H / pr["height"]
    out = []
    for ti, (tx, ty, tw, th) in enumerate(tiles):
        x0, x1, y0, y1 = int(tx * sx), int((tx + tw) * sx), int(ty * sy), int((ty + th) * sy)
        d = np.abs(np.diff(f[:, y0:y1, x0:x1], axis=0)).mean(axis=(1, 2))
        for i in range(len(d)):
            loc = np.median(d[max(0, i - 15):i + 16])
            if d[i] > 4.0 and d[i] > 3.5 * max(loc, 0.3):
                t = a + (i + 1) / fps
                if out and out[-1][2] == ti and t - out[-1][1] <= 0.25:
                    out[-1] = (out[-1][0], t, ti)
                else:
                    out.append((t - 1 / fps, t, ti))
    return out


def smooth_glitches(src: Path, a: float, b: float, glitches, tiles, out: Path, fps=30.0):
    """Write a copy of src[a:b] where each stutter's frames (inside its tile only) are replaced by a straight blend from
    the last good frame before it to the first good frame after it, so a freeze-then-jump plays as quick motion."""
    import numpy as np
    pr = lib.probe(src)
    W, H = pr["width"], pr["height"]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{b - a:.3f}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    n = len(raw) // (W * H * 3)
    fr = np.frombuffer(raw[:n * W * H * 3], np.uint8).reshape(n, H, W, 3).copy()
    for t0, t1, ti in glitches:
        i0 = max(1, int(round((t0 - a) * fps)))
        i1 = min(n - 2, int(round((t1 - a) * fps)) + 1)
        if i1 <= i0:
            continue
        tx, ty, tw, th = [int(v) for v in tiles[ti]]
        A = fr[i0 - 1, ty:ty + th, tx:tx + tw].astype(np.float32)
        B = fr[i1 + 1, ty:ty + th, tx:tx + tw].astype(np.float32)
        for k, i in enumerate(range(i0, i1 + 1), 1):
            u = k / (i1 - i0 + 2)
            fr[i, ty:ty + th, tx:tx + tw] = (A * (1 - u) + B * u).astype(np.uint8)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", f"{fps}",
                          "-i", "-", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src), "-map", "0:v", "-map", "1:a",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le",
                          str(out)], stdin=subprocess.PIPE)
    p.stdin.write(fr.tobytes()); p.stdin.close(); p.wait()
    return out
