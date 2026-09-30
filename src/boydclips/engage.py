# -*- coding: utf-8 -*-
"""Like + subscribe nudge on the Short, shown right after a good moment lands.

Nathan, 2026-09-29: "put a subscribe and like motion thing to come up during
the good parts make it clean and subtle nothing tacky".

What it is: one small dark translucent pill, top-centre of the canvas over the
courtroom ceiling (above the defendant's head, clear of the caption rail on
the divider and of the watermark top-right). A thumbs-up and a red SUBSCRIBE
button fade and rise in; the thumb fills with a small pop, the button presses
and settles as grey SUBSCRIBED; the pill fades out. About 3 s, no sound, no
cursor, no bounce loops.

When: after a line the editor marked as a key beat or a punch-in ends (the
"good parts"), never inside the first seconds (the hook), never over the end
card, never while the top tile is punched in (a zoomed face rises into the
pill's space), at most `max_count` times, `min_gap_s` apart.

The frames are drawn once with PIL at 2x and cached under
assets/engage/<version>/; render.render_short overlays the PNG sequence in
its one pass.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

from . import layout

ROOT = Path(__file__).resolve().parents[2]
VERSION = "v1"

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "fps": 30,
    "duration_s": 3.0,
    "center_y": 196,          # canvas px; the ceiling band above the top tile's subject
    "earliest_s": 5.0,        # never over the hook
    "min_gap_s": 12.0,
    "max_count": 2,
    "delay_s": 0.25,          # after the good line's last word
    "end_clear_s": 0.5,       # gap before the end card
}

W, H = 470, 104               # drawing size before SCALE
S = 2                         # supersampling
SCALE = 0.82                  # on-canvas size: 385x85 px, ~36% of the width
OW, OH = int(round(W * SCALE)), int(round(H * SCALE))


def cfg_of(sh_cfg: dict[str, Any] | None) -> dict[str, Any]:
    c = dict(DEFAULTS)
    c.update({k: v for k, v in ((sh_cfg or {}).get("engage") or {}).items() if v is not None})
    return c


def box(c: dict[str, Any]) -> layout.Box:
    return layout.Box((layout.CANVAS_W - OW) / 2, float(c["center_y"]) - OH / 2, OW, OH, "engage", True)


# ------------------------------------------------------------------ drawing

def _ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def _pop(t: float) -> float:
    """0 -> 1 -> 0 bump over t in [0,1] (a single soft pulse)."""
    t = min(1.0, max(0.0, t))
    return math.sin(math.pi * t)


def _thumb(d, cx: float, cy: float, s: float, filled: bool, color) -> None:
    """A clean thumbs-up glyph centred on (cx, cy), `s` = height in px."""
    u = s / 24.0
    def P(x, y):
        return (cx + (x - 12) * u, cy + (y - 12) * u)
    # cuff
    cuff = [P(2, 10), P(6, 10), P(6, 22), P(2, 22)]
    # hand: palm + thumb in one outline
    hand = [P(8, 10), P(12.5, 2.2), P(14.2, 2.0), P(15.6, 3.4), P(15.2, 8.2), P(21, 8.2),
            P(22.6, 10.2), P(20.4, 20.6), P(18.6, 22), P(8, 22)]
    lw = max(2, int(round(1.9 * u)))
    if filled:
        d.polygon(cuff, fill=color)
        d.polygon(hand, fill=color)
    else:
        d.line(cuff + [cuff[0]], fill=color, width=lw, joint="curve")
        d.line(hand + [hand[0]], fill=color, width=lw, joint="curve")


def frame(t: float, total: float) -> "Image.Image":
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    w, h = W * S, H * S
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # timeline (seconds)
    t_in, t_like, t_sub, t_out = 0.32, 0.75, 1.35, total - 0.34
    a_in = _ease_out(t / t_in)
    a_out = 1 - _ease_in_out((t - t_out) / 0.34) if t > t_out else 1.0
    alpha = a_in * a_out
    if alpha <= 0.001:
        return img.resize((OW, OH), Image.LANCZOS)
    rise = (1 - a_in) * 12 * S
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # the pill: dark, translucent, soft edge
    pad = 6 * S
    d.rounded_rectangle([pad, pad, w - pad, h - pad], radius=(h - 2 * pad) // 2, fill=(12, 12, 14, 170))
    d.rounded_rectangle([pad, pad, w - pad, h - pad], radius=(h - 2 * pad) // 2,
                        outline=(255, 255, 255, 38), width=S * 2)
    font_path = ROOT / "assets" / "fonts" / "Montserrat-Var.ttf"
    # thumbs-up: outline, then filled with a small pop
    liked = t >= t_like
    pop = _pop((t - t_like) / 0.30) if t_like <= t <= t_like + 0.30 else 0.0
    ts = (40 + 9 * pop) * S
    _thumb(d, 62 * S, h / 2, ts, liked, (255, 255, 255, 255))
    # the button: red SUBSCRIBE -> press -> grey SUBSCRIBED
    subbed = t >= t_sub + 0.09
    press = _pop((t - t_sub) / 0.18) if t_sub <= t <= t_sub + 0.18 else 0.0
    bx0, by0, bx1, by1 = 112 * S, 22 * S, w - 22 * S, h - 22 * S
    shrink = press * 4 * S
    bx0, by0, bx1, by1 = bx0 + shrink, by0 + shrink / 2, bx1 - shrink, by1 - shrink / 2
    fill = (62, 62, 66, 255) if subbed else (229, 32, 32, 255)
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=int((by1 - by0) / 2), fill=fill)
    font = ImageFont.truetype(str(font_path), 30 * S)
    try:
        font.set_variation_by_axes([800])
    except Exception:  # noqa: BLE001
        pass
    text = "SUBSCRIBED" if subbed else "SUBSCRIBE"
    col = (225, 225, 228, 255) if subbed else (255, 255, 255, 255)
    l, tt, r, b = d.textbbox((0, 0), text, font=font)
    tw, th = r - l, b - tt
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    if subbed:
        # a small check before the word
        ck = 20 * S
        gx = cx - (tw + ck + 10 * S) / 2
        d.line([(gx, cy), (gx + ck * 0.38, cy + ck * 0.36), (gx + ck, cy - ck * 0.42)],
               fill=col, width=4 * S, joint="curve")
        d.text((gx + ck + 10 * S - l, cy - th / 2 - tt), text, font=font, fill=col)
    else:
        d.text((cx - tw / 2 - l, cy - th / 2 - tt), text, font=font, fill=col)
    # soft shadow under the whole unit
    sh = layer.split()[3].point(lambda v: int(v * 0.45)).filter(ImageFilter.GaussianBlur(8 * S))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow.putalpha(sh)
    img.alpha_composite(shadow, (0, int(3 * S)))
    img.alpha_composite(layer)
    if rise:
        moved = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        moved.alpha_composite(img, (0, int(rise)))
        img = moved
    a = img.split()[3].point(lambda v: int(v * alpha))
    img.putalpha(a)
    return img.resize((OW, OH), Image.LANCZOS)


def build_frames(c: dict[str, Any], out_dir: Path | None = None) -> dict[str, Any]:
    """Render (or reuse) the PNG sequence. Returns {pattern, n, fps, dir}."""
    fps = int(c["fps"])
    total = float(c["duration_s"])
    n = int(round(total * fps))
    out = Path(out_dir or ROOT / "assets" / "engage" / f"{VERSION}_{fps}fps_{total:.2f}s")
    stamp = out / "frames.json"
    if not (stamp.is_file() and json.loads(stamp.read_text()).get("n") == n):
        out.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            frame(i / fps, total).save(out / f"e_{i:04d}.png")
        stamp.write_text(json.dumps({"n": n, "fps": fps, "version": VERSION}))
    return {"pattern": str(out / "e_%04d.png"), "n": n, "fps": fps, "dir": str(out)}


# ------------------------------------------------------------------ timing

def plan(beats: Sequence[dict[str, Any]], segments: Sequence[Any], duration_s: float,
         end_card_start_s: float | None, top_punched: Sequence[tuple[float, float]] = (),
         sh_cfg: dict[str, Any] | None = None) -> list[float]:
    """Output-second start times. `beats` carry source start_s/end_s and the
    editor's `key` / `punch_in` flags; `top_punched` are output spans where
    the top tile is zoomed."""
    c = cfg_of(sh_cfg)
    if not c.get("enabled", True):
        return []
    from .render import map_spans_to_timeline
    dur = float(c["duration_s"])
    stop = (float(end_card_start_s) if end_card_start_s is not None else float(duration_s)) - float(c["end_clear_s"])
    good = [b for b in beats if b.get("key") or b.get("punch_in")]
    ends = []
    for b in good:
        spans = map_spans_to_timeline([(float(b["start_s"]), float(b["end_s"]))], segments)
        if spans:
            ends.append(max(e for _s, e in spans))
    starts: list[float] = []
    for e in sorted(set(round(x, 3) for x in ends)):
        t0 = e + float(c["delay_s"])
        if t0 < float(c["earliest_s"]) or t0 + dur > stop:
            continue
        if starts and t0 - starts[-1] < float(c["min_gap_s"]):
            continue
        if any(a < t0 + dur and t0 < b for a, b in top_punched):
            continue
        starts.append(round(t0, 3))
        if len(starts) >= int(c["max_count"]):
            break
    if not starts:
        # no marked beat fits: the middle of the story, still clear of hook and card
        t0 = max(float(c["earliest_s"]), 0.45 * float(duration_s))
        if t0 + dur <= stop and not any(a < t0 + dur and t0 < b for a, b in top_punched):
            starts.append(round(t0, 3))
    return starts


# ------------------------------------------------------------------ ffmpeg

def ffmpeg_parts(starts: Sequence[float], frames: dict[str, Any], c: dict[str, Any], first_input: int,
                 base: str, out: str) -> tuple[list[str], str]:
    """Inputs and the overlay chain from `[base]` to `[out]`."""
    if not starts:
        return [], f"[{base}]null[{out}]"
    b = box(c)
    inputs: list[str] = []
    chain, cur = [], base
    for k, t0 in enumerate(starts):
        idx = first_input + k
        inputs += ["-framerate", str(frames["fps"]), "-i", frames["pattern"]]
        nxt = out if k == len(starts) - 1 else f"eg{k}"
        chain.append(f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{t0:.3f}/TB[egs{k}]")
        chain.append(f"[{cur}][egs{k}]overlay=x={int(b.x)}:y={int(b.y)}:eof_action=pass:format=auto[{nxt}]")
        cur = nxt
    return inputs, ";".join(chain)
