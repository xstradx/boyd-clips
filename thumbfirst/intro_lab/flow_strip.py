"""LAB: one picture of BEFORE vs AFTER on a shared 0-42 s timeline: the parts, the sound level (red where it is digital
silence), when a voice is speaking, and where the picture is dead still.

  python thumbfirst/intro_lab/flow_strip.py
"""
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT = Path(r"D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow")
spec = importlib.util.spec_from_file_location("mo", Path(__file__).with_name("measure_opening.py"))
mo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mo)
R = json.load(open(OUT / "lab" / "measure_before_after.json"))
AP = json.load(open(OUT / "mother_after.parts.json"))
F = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 22)
FS = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
W, X0, T = 1900, 150, 42.0
SC = (W - X0 - 20) / T
COL = {"cold_open": (90, 130, 200), "sting": (60, 60, 70), "live": (70, 160, 110), "freeze": (200, 120, 60),
       "desk": (150, 110, 70), "card": (200, 40, 40), "handoff": (70, 160, 110), "body": (120, 120, 160)}
SCENES = {"before": [("live", 11.266), ("freeze", 16.40), ("desk", 20.33), ("card", 23.53)],
          "after": [(k, s) for k, a, s in AP["intro_scenes"]]}


def x(t):
    return X0 + t * SC


img = Image.new("RGB", (W, 790), (250, 250, 248))
d = ImageDraw.Draw(img)
for k in range(0, 43, 2):
    d.line((x(k), 40, x(k), 730), fill=(225, 225, 225))
    d.text((x(k) - 6, 734), str(k), font=FS, fill=(90, 90, 90))
d.text((10, 8), "Mother long-form, first 42 s. Top: BEFORE (scheduled). Bottom: AFTER (lab, same narration take).",
       font=F, fill=(20, 20, 20))
for row, name in enumerate(("before", "after")):
    y0 = 50 + row * 340
    r = R[name]
    p = r["parts"]
    d.text((10, y0 + 6), name.upper(), font=F, fill=(20, 20, 20))
    # parts
    d.text((10, y0 + 40), "parts", font=FS, fill=(60, 60, 60))
    d.rectangle((x(0), y0 + 36, x(p["cold_open"][1]), y0 + 64), fill=COL["cold_open"])
    d.rectangle((x(p["sting"][0]), y0 + 36, x(p["sting"][1]), y0 + 64), fill=COL["sting"])
    sc = SCENES[name] + [("body", p["intro"][1])]
    for (k, s), (_, e) in zip(sc, sc[1:] + [("end", T)]):
        d.rectangle((x(s), y0 + 36, x(min(e, T)), y0 + 64), fill=COL.get(k, (150, 150, 150)))
        d.text((x(s) + 3, y0 + 40), k, font=FS, fill=(255, 255, 255))
    d.text((x(0) + 3, y0 + 40), "cold open", font=FS, fill=(255, 255, 255))
    d.text((x(p["sting"][0]) + 3, y0 + 40), "sting", font=FS, fill=(255, 255, 255))
    # level
    xa = mo.pcm(OUT / f"mother_{name}.mp4", T)
    lv = mo.db50(xa)
    d.text((10, y0 + 110), "sound", font=FS, fill=(60, 60, 60))
    base = y0 + 190
    for i, v in enumerate(lv):
        hgt = max(0.0, (v + 60) / 60) * 100
        col = (220, 30, 30) if v < -60 else (40, 40, 40)
        if v < -60:
            d.rectangle((x(i * 0.05), base - 8, x((i + 1) * 0.05), base), fill=col)
        else:
            d.rectangle((x(i * 0.05), base - hgt, x((i + 1) * 0.05), base), fill=col)
    # voices
    d.text((10, y0 + 205), "voice", font=FS, fill=(60, 60, 60))
    for w_, a, b in r["words"]:
        narr = p["intro"][0] - 0.5 <= a < p["intro"][1]
        col = (40, 110, 200) if narr else (230, 150, 30)
        d.rectangle((x(a), y0 + 205, x(b), y0 + 225), fill=col)
    # dead still
    dd = mo.motion(OUT / f"mother_{name}.mp4")
    d.text((10, y0 + 240), "frozen", font=FS, fill=(60, 60, 60))
    for i, v in enumerate(dd):
        if v < 0.05 and p["intro"][0] <= i / 30 < p["intro"][1]:
            d.rectangle((x(i / 30), y0 + 240, x((i + 1) / 30), y0 + 260), fill=(220, 30, 30))
    d.text((x(0), y0 + 272),
           f"hook -> narrator {r['hook_to_voice_s']} s ({r['hook_gap_digital_silence_s']} s dead air)   |   "
           f"narrator -> hearing {r['voice_to_body_s']} s ({r['tail_digital_silence_s']} s dead air)   |   "
           f"card {r['card_on_screen_s']} s   |   frozen picture {r['longest_dead_still_s_lt0.05']} s   |   "
           f"hearing starts {p['body'][0]:.1f} s", font=FS, fill=(20, 20, 20))
d.text((x(0), 762), "red = digital silence / frozen frames   blue = narrator   orange = courtroom", font=FS, fill=(90, 90, 90))
img.save(OUT / "mother_flow_strip.jpg", quality=90)
print(OUT / "mother_flow_strip.jpg")
