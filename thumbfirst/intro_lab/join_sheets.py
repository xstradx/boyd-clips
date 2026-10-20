"""LAB: every frame around each join of an opening, tiled with its time, for frame-by-frame review.

  python thumbfirst/intro_lab/join_sheets.py VIDEO OUTDIR name:t0:t1 [name:t0:t1 ...]
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

video, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
FONT = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 22)
W, H = 480, 270
for spec in sys.argv[3:]:
    name, t0, t1 = spec.split(":")
    t0, t1 = float(t0), float(t1)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", video, "-t", f"{t1 - t0:.3f}",
                          "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    cols = 6
    rows = (len(fr) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * W, rows * H), (0, 0, 0))
    for i, f in enumerate(fr):
        im = Image.fromarray(f)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 120, 28), fill=(0, 0, 0))
        d.text((4, 2), f"{t0 + i / 30:.3f}", font=FONT, fill=(255, 255, 0))
        sheet.paste(im, ((i % cols) * W, (i // cols) * H))
    sheet.save(out / f"{name}.jpg", quality=85)
    print(name, len(fr), "frames ->", out / f"{name}.jpg")
