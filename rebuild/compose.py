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

# output geometry
SHORT = {"W": 1080, "H": 1920, "top": (0, 0, 1080, 880), "div": (0, 880, 1080, 8), "bot": (0, 888, 1080, 1032),
         "bot_align": "top"}
LONG = {"W": 1920, "H": 1080, "topband": (0, 0, 1920, 90), "left": (0, 90, 956, 660), "div": (956, 90, 8, 660),
        "right": (964, 90, 956, 660), "band": (0, 750, 1920, 330)}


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


def frame_panel(tile, people, out_w, out_h, max_scale=MAX_SCALE, torso=2.2, side=0.7, focus=None):
    """Crop (x,y,w,h) in source px + how the content sits in the panel.
    Includes every person with headroom and some torso; uniform scale; never above max_scale."""
    tx, ty, tw, th = tile
    A = out_w / out_h
    if people:
        x0 = min(p[0] for p in people); x1 = max(p[2] for p in people)
        y0 = min(p[1] for p in people); y1 = max(p[3] for p in people)
        fw = max(p[2] - p[0] for p in people); fh = max(p[3] - p[1] for p in people)
        want = (x0 - side * fw, y0 - 0.8 * fh, x1 + side * fw, y1 + torso * fh)
    else:
        want = (tx, ty, tx + tw, ty + th)
    ww, wh = want[2] - want[0], min(want[3] - want[1], th)   # can't show more torso than the tile has
    w = max(ww, wh * A, out_w / max_scale)
    w = min(w, tw)
    h = w / A
    cx = (want[0] + want[2]) / 2
    x = min(max(tx, cx - w / 2), tx + tw - w)
    if h <= th:
        cy = (want[1] + want[3]) / 2
        y = min(max(ty, cy - h / 2), ty + th - h)
        return {"crop": [round(x), round(y), round(w), round(h)], "scale": round(out_w / w, 3), "fill": False}
    if focus is not None:
        # a phone viewer needs the person in trouble big, not a wide two-shot: zoom to max on the focus person
        # and slide the crop toward them while staying inside the group
        w2 = max(min(th, tw / A) * A, out_w / max_scale)
        if w2 < w:
            fc = (focus[0] + focus[2]) / 2
            lo, hi = max(tx, want[0]), min(tx + tw, want[2]) - w2
            x2 = min(max(fc - w2 / 2, lo), max(lo, hi))
            pad = 0.35 * (focus[2] - focus[0])
            x2 = min(max(x2, focus[2] + pad - w2), focus[0] - pad)   # never cut the focus face
            x2 = min(max(tx, x2), tx + tw - w2)
            sc = out_w / w2
            # drop the ceiling: start just above the heads, so the faces sit high in the panel (inside the safe zone)
            ffh = focus[3] - focus[1]
            # ~300 output px above the focus head: room for a 2-line caption over the back wall, not over a face
            y2 = min(max(ty, focus[1] - max(0.6 * ffh, 300 / sc)), ty + th - 1)
            h2 = min(w2 / A, ty + th - y2)
            if h2 >= w2 / A - 1:
                return {"crop": [round(x2), round(y2), round(w2), round(w2 / A)], "scale": round(sc, 3), "fill": False}
            return {"crop": [round(x2), round(y2), round(w2), round(h2)], "scale": round(sc, 3), "fill": True,
                    "content_h": round(h2 * sc)}
    # too tall for the tile: keep the width (everyone in), use the full tile height, blur-fill the rest
    scale = out_w / w
    return {"crop": [round(x), ty, round(w), th], "scale": round(scale, 3), "fill": True, "content_h": round(th * scale)}


def plan_layout(shot: dict, mode: str, focus_role_idx=None) -> dict:
    """focus_role_idx: index (people sorted left->right) of the person the Short should favour, e.g. the defendant."""
    tiles = shot["tiles"]
    jt, rt = shot["judge_tile"], shot["room_tile"]
    fj = [tuple(f) for f in shot["faces"][str(jt)]]
    fr = [tuple(f) for f in shot["faces"][str(rt)]]
    judge = _people(fj, shot["n"], 0.25)
    judge = [max(judge, key=lambda p: (p[2] - p[0]) * (p[3] - p[1]))] if judge else []
    room = _people(fr, shot["n"], 0.25)
    if mode == "short":
        g = SHORT
        top = frame_panel(tiles[jt], judge, g["top"][2], g["top"][3], torso=1.6)
        srt = sorted(room, key=lambda p: p[0])
        foc = srt[focus_role_idx] if focus_role_idx is not None and 0 <= focus_role_idx < len(srt) else None
        bot = frame_panel(tiles[rt], room, g["bot"][2], g["bot"][3], torso=2.6, focus=foc)
        return {"mode": mode, "top": top, "bot": bot, "judge_tile": tiles[jt], "room_tile": tiles[rt],
                "room_people": room, "judge_box": judge}
    g = LONG
    left = frame_panel(tiles[jt], judge, g["left"][2], g["left"][3], torso=1.6)
    right = frame_panel(tiles[rt], room, g["right"][2], g["right"][3], torso=2.6)
    return {"mode": mode, "left": left, "right": right, "judge_tile": tiles[jt], "room_tile": tiles[rt],
            "room_people": room, "judge_box": judge}


HL = "lutyuv=y='if(gt(val,200),200+(val-200)*0.4,val)'"   # roll off blown ceiling lights only; faces untouched


def _panel_chain(inp: str, p: dict, ow: int, oh: int, tag: str) -> str:
    x, y, w, h = p["crop"]
    if not p["fill"]:
        return (f"[{inp}]crop={w}:{h}:{x}:{y},scale={ow}:{oh}:flags=lanczos,{HL},"
                f"eq=contrast=1.03:saturation=1.05,setsar=1[{tag}]")
    ch = min(oh, p["content_h"])
    return (f"[{inp}]crop={w}:{h}:{x}:{y},split[{tag}a][{tag}b];"
            f"[{tag}a]scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},boxblur=24:2,"
            f"eq=brightness=-0.18:saturation=0.7[{tag}bg];"
            f"[{tag}b]scale={ow}:{ch}:flags=lanczos,{HL},eq=contrast=1.03:saturation=1.05[{tag}fg];"
            f"[{tag}bg][{tag}fg]overlay=0:{0 if p.get('align') == 'top' else (oh - ch) // 2},setsar=1[{tag}]")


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


def render_shot(src: Path, a: float, b: float, lay: dict, out: Path, afade=0.04, gain_db=0.0):
    """One shot, clean (no text): layout + audio with tiny fades at both joins (no clicks)."""
    d = round((b - a) * 30) / 30
    if lay["mode"] == "short":
        g = SHORT
        lay["bot"]["align"] = g["bot_align"]
        fc = ("[0:v]split[v1][v2];" + _panel_chain("v1", lay["top"], g["top"][2], g["top"][3], "top") + ";"
              + _panel_chain("v2", lay["bot"], g["bot"][2], g["bot"][3], "bot") + ";"
              f"color=c=0x0d0d0d:s={g['W']}x{g['div'][3]}:r={lib.FPS}[div];"
              "[top][div][bot]vstack=3,fps=30,format=yuv420p[vo]")
    else:
        g = LONG
        fc = ("[0:v]split[v1][v2];" + _panel_chain("v1", lay["left"], g["left"][2], g["left"][3], "lt") + ";"
              + _panel_chain("v2", lay["right"], g["right"][2], g["right"][3], "rt") + ";"
              f"color=c=0x0d0d0d:s={g['div'][2]}x{g['div'][3]}:r={lib.FPS}[dv];"
              "[lt][dv][rt]hstack=3[tiles];"
              f"color=c=0x0b0b0d:s={g['W']}x{g['topband'][3]}:r={lib.FPS}[tb];"
              f"color=c=0x0b0b0d:s={g['W']}x{g['band'][3]}:r={lib.FPS}[band];"
              "[tb][tiles][band]vstack=3,fps=30,format=yuv420p[vo]")
    fc += f";[0:a]aresample=48000,volume={gain_db:.2f}dB,afade=t=in:d={afade},afade=t=out:st={max(0, d - afade):.3f}:d={afade}[ao]"
    lib.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{d:.3f}", "-filter_complex", fc,
             "-map", "[vo]", "-map", "[ao]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-r", "30",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)])
    return out


def concat(parts: list[Path], out: Path):
    lst = out.with_suffix(".txt")
    lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in parts), encoding="utf-8")
    lib.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return out


def duration(p: Path) -> float:
    return lib.probe(p)["duration"]
