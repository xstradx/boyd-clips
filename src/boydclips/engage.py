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
VERSION = "v2"

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "fps": 30,
    "duration_s": 3.2,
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

# v2 (Nathan 2026-09-29: "could be way cleaner and smoother and pls add a better
# effect when clicked paired with a tasteful matching sound"): 3x supersampled,
# spring scale-in, title-case YouTube-style button, the like pops with a small
# burst, the subscribe press sends a ripple across the button while it morphs
# to grey and the check draws on; sound() puts a soft pop and a crisp click
# under the dialogue at those two moments.

T_LIKE, T_SUB = 0.70, 1.30


def _clamp(t: float) -> float:
    return min(1.0, max(0.0, t))


def _ease_out(t: float) -> float:
    return 1 - (1 - _clamp(t)) ** 3


def _ease_in(t: float) -> float:
    return _clamp(t) ** 3


def _back(t: float, k: float = 1.6) -> float:
    """ease-out-back: overshoots slightly, settles at 1."""
    t = _clamp(t) - 1
    return 1 + (k + 1) * t ** 3 + k * t ** 2


def _spring_pop(t: float, amp: float) -> float:
    """1 -> 1+amp -> settles back to 1 over t in [0,1] (a damped spring)."""
    t = _clamp(t)
    return 1 + amp * math.exp(-4 * t) * math.sin(math.pi * 2 * t) if t < 1 else 1.0


def _mix(c0, c1, k):
    k = _clamp(k)
    return tuple(int(round(a + (b - a) * k)) for a, b in zip(c0, c1))


def _thumb(d, cx: float, cy: float, s: float, fill_k: float, color) -> None:
    """Thumbs-up centred on (cx, cy), `s` = height; fill_k 0 = outline, 1 = solid."""
    u = s / 24.0
    def P(x, y):
        return (cx + (x - 12) * u, cy + (y - 12) * u)
    cuff = [P(1.8, 10.2), P(6.2, 10.2), P(6.2, 21.6), P(1.8, 21.6)]
    hand = [P(8.2, 10.2), P(12.4, 2.8), P(13.6, 2.2), P(15.0, 2.6), P(15.8, 4.0), P(15.4, 8.4),
            P(20.6, 8.4), P(22.2, 9.4), P(22.6, 11.0), P(20.6, 20.2), P(19.2, 21.6), P(8.2, 21.6)]
    lw = max(2, int(round(1.8 * u)))
    if fill_k > 0:
        fc = color[:3] + (int(color[3] * fill_k),)
        d.polygon(cuff, fill=fc)
        d.polygon(hand, fill=fc)
    d.line(cuff + [cuff[0]], fill=color, width=lw, joint="curve")
    d.line(hand + [hand[0]], fill=color, width=lw, joint="curve")


def frame(t: float, total: float) -> "Image.Image":
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    S3 = 3
    w, h = W * S3, H * S3
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    t_out = total - 0.40
    a_in = _ease_out(t / 0.35)
    ex = _ease_in((t - t_out) / 0.40) if t > t_out else 0.0
    alpha = a_in * (1 - ex)
    if alpha <= 0.002:
        return out.resize((OW, OH), Image.LANCZOS)
    scale = (0.88 + 0.12 * _back(t / 0.45)) * (1 - 0.04 * ex)
    rise = (1 - _ease_out(t / 0.45)) * 10 * S3

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pad = 6 * S3
    rad = (h - 2 * pad) // 2
    d.rounded_rectangle([pad, pad, w - pad, h - pad], radius=rad, fill=(16, 16, 18, 188))
    d.rounded_rectangle([pad, pad, w - pad, h - pad], radius=rad, outline=(255, 255, 255, 30), width=S3 * 2)

    # like: outline -> solid with a spring pop and a small burst
    lk = t - T_LIKE
    fill_k = _ease_out(lk / 0.10) if lk >= 0 else 0.0
    pop = _spring_pop(lk / 0.45, 0.22) if 0 <= lk <= 0.45 else 1.0
    tcx, tcy = 60 * S3, h / 2
    _thumb(d, tcx, tcy, 38 * S3 * pop, fill_k, (255, 255, 255, 255))
    if 0 <= lk <= 0.40:
        k = lk / 0.40
        for i in range(6):
            ang = -math.pi / 2 + i * math.pi / 3 + 0.3
            r0, r1 = (22 + 10 * _ease_out(k)) * S3, (26 + 16 * _ease_out(k)) * S3
            d.line([(tcx + r0 * math.cos(ang), tcy + r0 * math.sin(ang)),
                    (tcx + r1 * math.cos(ang), tcy + r1 * math.sin(ang))],
                   fill=(255, 255, 255, int(230 * (1 - _ease_in(k)))), width=int(2.4 * S3))

    # subscribe: press, ripple, red -> grey, check draws on
    sk = t - T_SUB
    press = 1 - 0.05 * math.sin(math.pi * _clamp(sk / 0.16)) if 0 <= sk <= 0.16 else 1.0
    col_k = _ease_out((sk - 0.04) / 0.20) if sk >= 0 else 0.0
    bx0, by0, bx1, by1 = 108 * S3, 20 * S3, w - 20 * S3, h - 20 * S3
    bcx, bcy = (bx0 + bx1) / 2, (by0 + by1) / 2
    bw, bh = (bx1 - bx0) * press, (by1 - by0) * press
    bx0, bx1, by0, by1 = bcx - bw / 2, bcx + bw / 2, bcy - bh / 2, bcy + bh / 2
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=int(bh / 2), fill=_mix((255, 0, 51), (44, 44, 48), col_k) + (255,))
    if 0 <= sk <= 0.50:
        k = sk / 0.50
        rr = 20 + bw * 0.75 * _ease_out(k)
        rip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(rip).ellipse([bcx - rr, bcy - rr, bcx + rr, bcy + rr],
                                    fill=(255, 255, 255, int(90 * (1 - _ease_out(k)))))
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([bx0, by0, bx1, by1], radius=int(bh / 2), fill=255)
        rip.putalpha(Image.composite(rip.split()[3], Image.new("L", (w, h), 0), mask))
        layer.alpha_composite(rip)
        d = ImageDraw.Draw(layer)
    font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Montserrat-Var.ttf"), int(29 * S3 * press))
    try:
        font.set_variation_by_axes([700])
    except Exception:  # noqa: BLE001
        pass

    def text_at(txt: str, x: float, a: int) -> None:
        l, tt, _r, b = d.textbbox((0, 0), txt, font=font)
        d.text((x - l, bcy - (b - tt) / 2 - tt), txt, font=font, fill=(255, 255, 255, a))

    # a clean swap, never two words on top of each other: out, then in
    old_a = 1 - _ease_out(sk / 0.08) if sk >= 0 else 1.0
    new_a = _ease_out((sk - 0.08) / 0.14) if sk >= 0 else 0.0
    if old_a > 0:
        l, _t, r, _b = d.textbbox((0, 0), "Subscribe", font=font)
        text_at("Subscribe", bcx - (r - l) / 2, int(255 * old_a))
    if new_a > 0:
        l, _t, r, _b = d.textbbox((0, 0), "Subscribed", font=font)
        ck = 18 * S3
        gx = bcx - (r - l + ck + 9 * S3) / 2
        text_at("Subscribed", gx + ck + 9 * S3, int(235 * new_a))
        draw_k = _ease_out((sk - 0.10) / 0.25)
        p0, p1, p2 = (gx, bcy + 0.5 * S3), (gx + ck * 0.38, bcy + ck * 0.36), (gx + ck, bcy - ck * 0.40)
        if draw_k > 0:
            a1 = min(1.0, draw_k / 0.4)
            line = [p0, (p0[0] + (p1[0] - p0[0]) * a1, p0[1] + (p1[1] - p0[1]) * a1)]
            if draw_k > 0.4:
                a2 = (draw_k - 0.4) / 0.6
                line.append((p1[0] + (p2[0] - p1[0]) * a2, p1[1] + (p2[1] - p1[1]) * a2))
            d.line(line, fill=(255, 255, 255, int(235 * new_a)), width=int(3.6 * S3), joint="curve")

    # soft shadow, then scale / rise / fade the whole unit
    sh = layer.split()[3].point(lambda v: int(v * 0.40)).filter(ImageFilter.GaussianBlur(9 * S3))
    unit = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow.putalpha(sh)
    unit.alpha_composite(shadow, (0, int(3 * S3)))
    unit.alpha_composite(layer)
    if abs(scale - 1) > 1e-3:
        unit = unit.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    out.alpha_composite(unit, (int((w - unit.width) / 2), int((h - unit.height) / 2 + rise)))
    out.putalpha(out.split()[3].point(lambda v: int(v * alpha)))
    return out.resize((OW, OH), Image.LANCZOS)


def sound(path: Path, total: float, sr: int = 48000) -> Path:
    """The two UI sounds at T_LIKE and T_SUB on a `total`-long stereo WAV: a
    soft rounded pop for the like, a crisp click with a little body for
    subscribe. Quiet (peak -18 dBFS); render mixes it under the dialogue."""
    import wave

    import numpy as np
    n = int(total * sr)
    x = np.zeros(n)

    def put(at: float, sig) -> None:
        i = int(at * sr)
        m = min(len(sig), n - i)
        x[i:i + m] += sig[:m]
    t = np.arange(int(0.09 * sr)) / sr
    f = 520 + 380 * (1 - np.exp(-t / 0.012))
    pop = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.022)
    ramp = int(0.002 * sr)
    pop[:ramp] *= np.linspace(0, 1, ramp)
    put(T_LIKE, 0.55 * pop)
    rng = np.random.default_rng(7)
    tk = np.arange(int(0.012 * sr)) / sr
    tick = np.convolve(rng.standard_normal(len(tk)), np.ones(4) / 4, mode="same") * np.exp(-tk / 0.0025)
    body = np.sin(2 * np.pi * 210 * t) * np.exp(-t / 0.018)
    put(T_SUB, 0.35 * tick)
    put(T_SUB, 0.45 * body)
    put(T_SUB + 0.085, 0.18 * tick)
    x = x / max(1e-9, float(np.abs(x).max())) * 10 ** (-18 / 20)
    pcm = (np.stack([x, x], axis=1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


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
    wav = out / "engage.wav"
    if not wav.is_file():
        sound(wav, total)
    return {"pattern": str(out / "e_%04d.png"), "n": n, "fps": fps, "dir": str(out), "wav": str(wav)}


def audio_parts(starts: Sequence[float], frames: dict[str, Any], first_input: int, a_in: str,
                a_out: str, gain_db: float = 0.0) -> tuple[list[str], str]:
    """The UI sounds, one input per appearance, delayed to its start and mixed
    under the dialogue `[a_in]` -> `[a_out]`."""
    if not starts:
        return [], f"[{a_in}]anull[{a_out}]"
    ins, parts, labels = [], [], []
    for k, t0 in enumerate(starts):
        ins += ["-i", frames["wav"]]
        ms = int(round(float(t0) * 1000))
        parts.append(f"[{first_input + k}:a]aresample=48000,aformat=channel_layouts=stereo,"
                     f"volume={gain_db:.1f}dB,adelay={ms}:all=1[egsnd{k}]")
        labels.append(f"[egsnd{k}]")
    parts.append(f"[{a_in}]{''.join(labels)}amix=inputs={1 + len(starts)}:duration=first:"
                 f"dropout_transition=0:normalize=0[{a_out}]")
    return ins, ";".join(parts)


# ------------------------------------------------------------------ timing

def _face_clash(t0: float, dur: float, faces: Sequence[tuple[float, Any]], b: Any, margin: float = 24.0) -> bool:
    """Would the unit, on screen [t0, t0+dur], touch a measured face (with a margin)?"""
    for t, f in faces:
        if t0 - 0.3 <= t <= t0 + dur + 0.3:
            if (f.x - margin < b.x + b.w and b.x < f.x + f.w + margin
                    and f.y - margin < b.y + b.h and b.y < f.y + f.h + margin):
                return True
    return False


def plan(beats: Sequence[dict[str, Any]], segments: Sequence[Any], duration_s: float,
         end_card_start_s: float | None, top_punched: Sequence[tuple[float, float]] = (),
         sh_cfg: dict[str, Any] | None = None, top_faces: Sequence[tuple[float, Any]] = ()) -> list[float]:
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
    # Never over the other side's answer: the nudge covered the defendant's reply in the target
    # Short at 19-21.5 s (2026-10-07). Every beat spoken by someone other than the judge is kept clear.
    replies: list[tuple[float, float]] = []
    for b in beats:
        if str(b.get("speaker") or "boyd").lower() not in ("boyd", "judge"):
            replies += map_spans_to_timeline([(float(b["start_s"]), float(b["end_s"]))], segments)
    busy = list(top_punched) + replies
    starts: list[float] = []
    for e in sorted(set(round(x, 3) for x in ends)):
        t0 = e + float(c["delay_s"])
        if t0 < float(c["earliest_s"]) or t0 + dur > stop:
            continue
        if starts and t0 - starts[-1] < float(c["min_gap_s"]):
            continue
        if any(a < t0 + dur and t0 < b for a, b in busy):
            continue
        if _face_clash(t0, dur, top_faces, box(c)):
            continue
        starts.append(round(t0, 3))
        if len(starts) >= int(c["max_count"]):
            break
    if not starts:
        # no marked beat fits: the middle of the story, still clear of hook and card
        t0 = max(float(c["earliest_s"]), 0.45 * float(duration_s))
        if (t0 + dur <= stop and not any(a < t0 + dur and t0 < b for a, b in busy)
                and not _face_clash(t0, dur, top_faces, box(c))):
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
