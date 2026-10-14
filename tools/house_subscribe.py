"""Four-second silent subscribe animation for the existing long-form composition.

Candidate only. at_s is edited-body time, before cold-open/intro insertion.
The editor chooses a natural beat and position; this module never guesses one.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DURATION = 4.0
SIZE = (620, 128)
FPS = 30


def placement(config, body_seconds, frame_size=(1920, 1080)):
    """Validate one selected placement, or return None when absent/disabled."""
    if not config or not config.get("enabled", False):
        return None
    if not math.isfinite(body_seconds) or body_seconds < DURATION:
        raise ValueError("CTA requires a finite body duration of at least four seconds")
    at = float(config["at_s"])
    x, y = int(config["x"]), int(config["y"])
    if not math.isfinite(at) or at < 0 or at + DURATION > body_seconds:
        raise ValueError("CTA must fit entirely inside the body")
    if not str(config.get("reason", "")).strip():
        raise ValueError("Record why this is a natural beat clear of the payoff")
    if x < 0 or y < 0 or x + SIZE[0] > frame_size[0] or y + SIZE[1] > frame_size[1]:
        raise ValueError("CTA must remain inside the frame")
    # Existing captions sit in the bottom rail. A manually chosen top position
    # must still be watched for faces, titles and editorial overlays.
    if y + SIZE[1] > .80 * frame_size[1]:
        raise ValueError("CTA overlaps the caption rail")
    for start, end in config.get("protected_spans", []):
        if at < end and at + DURATION > start:
            raise ValueError("CTA overlaps an editor-protected story beat")
    return {"at_s": at, "x": x, "y": y, "duration_s": DURATION}


def add_to_composition(cmd, graph, input_label, input_index, asset, selected):
    """Append ONE input/overlay to the existing encode, and return its label."""
    if selected is None:
        return input_label
    path = Path(asset)
    if not path.is_file():
        raise FileNotFoundError(path)
    at = selected["at_s"]
    cmd.extend(["-itsoffset", f"{at:.6f}", "-i", str(path.resolve())])
    graph.append(
        f"[{input_label}][{input_index}:v]overlay=x={selected['x']}:y={selected['y']}:"
        f"eof_action=pass:repeatlast=0:enable='gte(t,{at:.6f})*lt(t,{at + DURATION:.6f})'[vsubscribe]"
    )
    return "vsubscribe"


def _ease(t):
    return 1 - (1 - min(1, max(0, t))) ** 3


def frame(t, font_path):
    """RGBA compact vector artwork; no video or audio subprocess per frame."""
    scale = 2
    img = Image.new("RGBA", (SIZE[0] * scale, SIZE[1] * scale))
    d = ImageDraw.Draw(img)
    alpha = _ease(t / .28) * _ease((DURATION - t) / .32)
    if t <= 0 or t >= DURATION:
        return img.resize(SIZE, Image.Resampling.LANCZOS)
    shift = round(12 * (1 - _ease(t / .28)))
    def box(coords):
        return tuple(round(v * scale) for v in coords)
    def color(rgb, opacity=255):
        return (*rgb, round(opacity * alpha))
    dark = (21, 24, 29)
    cream = (249, 246, 239)
    red = (221, 36, 40)
    d.rounded_rectangle(box((8, 13+shift, 612, 123+shift)), radius=26, fill=color((0,0,0),55))
    d.rounded_rectangle(box((8, 7+shift, 612, 113+shift)), radius=25, fill=color(dark,245), outline=color((85,85,86),200), width=2)
    # YouTube-like play mark, drawn locally; no fetched brand asset.
    d.rounded_rectangle(box((28, 27+shift, 101, 91+shift)), radius=17, fill=color(red))
    d.polygon([box((57,43+shift)),box((57,76+shift)),box((80,59.5+shift))],fill=color(cream))
    small = ImageFont.truetype(str(font_path), 16*scale)
    big = ImageFont.truetype(str(font_path), 32*scale)
    try:
        small.set_variation_by_axes([600,100]); big.set_variation_by_axes([800,100])
    except (OSError, ValueError):
        pass
    d.text(box((123, 24+shift)), "TEXAS TRIAL TRACKER",font=small,fill=color(cream,190))
    pressed = 1.28 <= t < 1.48
    subscribed = t >= 1.48
    word = "SUBSCRIBED" if subscribed else "SUBSCRIBE"
    d.text(box((123,45+shift+(2 if pressed else 0))),word,font=big,fill=color(cream))
    if subscribed:
        d.line([box((406,64+shift)),box((415,73+shift)),box((432,54+shift))],fill=color(red),width=6*scale,joint="curve")
    # One brief bell swing and two rings, silent to preserve every spoken word.
    bell = Image.new("RGBA", (112*scale,112*scale)); b=ImageDraw.Draw(bell)
    def bp(p): return tuple(round(v*scale) for v in p)
    b.ellipse(bp((4,4,108,108)),fill=color((42,46,53)))
    b.rounded_rectangle(bp((40,29,72,69)),radius=16*scale,outline=color(cream),width=3*scale)
    b.rectangle(bp((38,50,74,68)),fill=color((42,46,53)))
    b.line([bp((40,49)),bp((38,66)),bp((33,75)),bp((79,75)),bp((74,66))], fill=color(cream),width=3*scale,joint="curve")
    b.arc(bp((49,71,63,88)),0,180,fill=color(cream),width=3*scale)
    b.ellipse(bp((52,22,60,30)),fill=color(cream))
    active = 2.0 <= t <= 2.65
    if active:
        ring = _ease((t-2)/.12)*_ease((2.65-t)/.18)
        b.arc(bp((21,28,47,64)),110,245,fill=color(red,round(255*ring)),width=3*scale)
        b.arc(bp((65,28,91,64)),-65,70,fill=color(red,round(255*ring)),width=3*scale)
        angle = 9*math.sin((t-2)*26)*math.exp(-4*(t-2))
        bell = bell.rotate(angle,resample=Image.Resampling.BICUBIC)
    img.alpha_composite(bell,box((488,4+shift)))
    # A subtle tap ring communicates the subscription without a pointer
    # covering the words or repeating a click indefinitely.
    if 1.24 <= t < 1.6:
        q=(t-1.24)/.36; r=8+18*q
        d.ellipse(box((365-r,72+shift-r,365+r,72+shift+r)),outline=color(red,round(190*(1-q))),width=2*scale)
    return img.resize(SIZE,Image.Resampling.LANCZOS)


def build_asset(path, font_path):
    """Encode only this four-second transparent asset, once per design."""
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    cmd=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgba","-s",f"{SIZE[0]}x{SIZE[1]}","-r",str(FPS),"-i","-","-an","-c:v","qtrle",str(path)]
    enc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for n in range(round(DURATION*FPS)):
            enc.stdin.write(frame(n/FPS,font_path).tobytes())
        enc.stdin.close()
        if enc.wait(timeout=45):
            raise RuntimeError("subscribe asset encoder failed")
    finally:
        if enc.poll() is None:
            enc.kill(); enc.wait()
    return path
