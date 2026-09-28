"""Contact sheet at the sizes a viewer actually sees: 320x180 (phone feed) and 168x94 (sidebar).
Usage: python thumbgen/sheet.py OUT.jpg label=path [label=path ...]
"""
import sys
from PIL import Image, ImageDraw, ImageFont

out = sys.argv[1]
items = [a.split("=", 1) for a in sys.argv[2:]]
BIG, SMALL, PAD = (320, 180), (168, 94), 12
try:
    font = ImageFont.truetype("arial.ttf", 14)
except Exception:
    font = ImageFont.load_default()
cols = min(3, len(items))
rows = (len(items) + cols - 1) // cols
cw = BIG[0] + PAD + SMALL[0] + PAD
ch = BIG[1] + 22 + PAD
sheet = Image.new("RGB", (cols * cw + PAD, rows * ch + PAD), (24, 24, 24))
d = ImageDraw.Draw(sheet)
for i, (label, p) in enumerate(items):
    im = Image.open(p).convert("RGB")
    r, c = divmod(i, cols)
    x, y = PAD + c * cw, PAD + r * ch
    sheet.paste(im.resize(BIG, Image.LANCZOS), (x, y + 22))
    sheet.paste(im.resize(SMALL, Image.LANCZOS), (x + BIG[0] + PAD, y + 22 + BIG[1] - SMALL[1]))
    d.text((x, y + 4), label, fill=(255, 255, 255), font=font)
sheet.save(out, quality=92)
print(out)
