"""Assemble a plain, ungraded compositing base: two RGBA cut-outs on a plate, no text.
For the hybrid probe only - the finishing (edges, colour, type) is left to the image model.
"""
import sys
from PIL import Image

plate_p, def_p, judge_p, out_p = sys.argv[1:5]
W, H = 1280, 720
plate = Image.open(plate_p).convert("RGB")
plate = plate.resize((W, int(plate.height * W / plate.width)))
canvas = Image.new("RGB", (W, H))
canvas.paste(plate, (0, (H - plate.height) // 2))

def place(cut_p, target_h, x_frac):
    cut = Image.open(cut_p).convert("RGBA")
    s = target_h / cut.height
    cut = cut.resize((int(cut.width * s), int(cut.height * s)), Image.LANCZOS)
    x = int(W * x_frac - cut.width / 2)
    y = H - cut.height + int(0.08 * cut.height)  # bleed off the bottom edge
    canvas.paste(cut, (x, y), cut)

place(def_p, 760, 0.24)
place(judge_p, 820, 0.76)
canvas.save(out_p, quality=95)
print(out_p)
