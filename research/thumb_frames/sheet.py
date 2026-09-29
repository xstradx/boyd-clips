"""Contact sheet of Boyd-tile crops at given times: sheet.py SCAN OUT.png t1 t2 ..."""
import json, sys
from PIL import Image, ImageDraw

rows = json.load(open(sys.argv[1]))
out, ts = sys.argv[2], [float(x) for x in sys.argv[3:]]
W, H = 420, 316
sheet = Image.new("RGB", (W * min(4, len(ts)), H * ((len(ts) + 3) // 4)), "black")
for k, t in enumerate(ts):
    r = min(rows, key=lambda r: abs(r["t"] - t))
    im = Image.open(r["path"]).convert("RGB").crop((820, 200, 1270, 536)).resize((W, H - 16))
    tile = Image.new("RGB", (W, H), "black")
    tile.paste(im, (0, 16))
    ImageDraw.Draw(tile).text((4, 2), f"t{r['t']:.1f}", fill="white")
    sheet.paste(tile, ((k % 4) * W, (k // 4) * H))
sheet.save(out)
