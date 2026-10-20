"""Download only the public hqdefault thumbnail JPG for each selected video, then build one labelled
contact sheet per niche (top row outliers, bottom row flops)."""
import json, os, urllib.request, textwrap
from PIL import Image, ImageDraw, ImageFont
sel = json.load(open("selection.json", encoding="utf-8"))
font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
for niche, d in sel.items():
    os.makedirs(niche, exist_ok=True)
    rows = []
    for kind in ("outliers", "flops"):
        row = []
        for o in d[kind]:
            fn = f"{niche}/{kind[:4]}_{o['ratio']}x_{o['id']}.jpg"
            if not os.path.exists(fn):
                urllib.request.urlretrieve(f"https://i.ytimg.com/vi/{o['id']}/hqdefault.jpg", fn)
            row.append((fn, o))
        rows.append(row)
    W, H, LH = 480, 270, 54  # hqdefault is 480x360 letterboxed 16:9 -> crop to 480x270
    sheet = Image.new("RGB", (W * 5, (H + LH) * 2), "white")
    dr = ImageDraw.Draw(sheet)
    for r, row in enumerate(rows):
        for c, (fn, o) in enumerate(row):
            im = Image.open(fn).convert("RGB").crop((0, 45, 480, 315))
            y = r * (H + LH)
            sheet.paste(im, (c * W, y))
            lab = f"{'OUT' if r == 0 else 'FLOP'} {o['ratio']}x | " + o["title"]
            dr.multiline_text((c * W + 4, y + H + 2), "\n".join(textwrap.wrap(lab, 60)[:3]), fill="black", font=font)
    sheet.save(f"sheet_{niche}.jpg", quality=85)
    print(niche, "ok")
