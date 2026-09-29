"""Find which scanned frame each reference still is (Boyd tile, mean abs pixel diff)."""
import json, sys
import numpy as np
from PIL import Image

scan, refs = sys.argv[1], sys.argv[2:]
rows = json.load(open(scan))
box = (646, 186, 646 + 628, 186 + 348)
def tile(p):
    return np.asarray(Image.open(p).convert("L").crop(box).resize((157, 87)), dtype=np.float32)
tiles = [tile(r["path"]) for r in rows]
for ref in refs:
    rt = tile(ref)
    d = [float(np.abs(t - rt).mean()) for t in tiles]
    order = np.argsort(d)[:3]
    print(ref.split("\\")[-1].split("/")[-1], [(rows[i]["t"], round(d[i], 2)) for i in order])
