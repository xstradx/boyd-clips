"""Case-file opening in the crime-channel house style (sample data), timed to Will's voice.
Beats: REC viewfinder + location + red date card -> court record with the line highlighted ->
freeze + shutter + brackets + name tag with arrow -> evidence desk push (charge highlighted) ->
pan to priors + red circle -> big red 'facing' card -> live footage, red box + tag."""
import json
import math
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H, FPS, DUR, SR = 1920, 1080, 30, 12.0, 48000
VO = 1.2
ROOT = "C:/Users/natha/Projects/boyd-clips/"
ANTON = ROOT + "assets/fonts/Anton-Regular.ttf"
OSW = ROOT + "research/remotion-sting/public/Oswald-Medium.ttf"
MONO = "C:/Windows/Fonts/consola.ttf"
MONOB = "C:/Windows/Fonts/consolab.ttf"
ARIALB = "C:/Windows/Fonts/arialbd.ttf"
ARIAL = "C:/Windows/Fonts/arial.ttf"
RED, CREAM, YEL = (220, 30, 30), (242, 238, 227), (255, 230, 60)
FACE = (993, 390)                               # measured (YuNet) in bgclip2
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


w = {x[0].lower().strip(".,"): VO + x[1] for x in reversed(json.load(open("words.json"))["Will"])}
T = {"strike": w["this"], "twenty": w["20"], "charged": w["charged"], "felony": w["that's"],
     "priors": w["two"] if w["two"] < w["up"] else VO + 5.26, "facing": w["up"], "tested": w["and"]}
T["priors"] = VO + 5.26                      # "Two prior arrests" (the later "two" is "two years")


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


def eob(x):
    x = c(x)
    return 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2


# ---------------- evidence desk (built once, 3200 x 1800) ----------------
DW, DH = 3200, 1800
rng = np.random.default_rng(5)
grain = rng.normal(0, 1, (DH // 4, DW // 4)).astype(np.float32)
grain = np.array(Image.fromarray(((grain - grain.min()) / np.ptp(grain) * 255).astype(np.uint8)).resize((DW, DH), Image.BICUBIC)).astype(np.float32) / 255
stripes = (np.sin(np.linspace(0, 90, DH))[:, None] * 0.04)
desk = np.stack([0.23 + 0.10 * grain + stripes, 0.14 + 0.07 * grain + stripes, 0.09 + 0.04 * grain + stripes], -1)
DESK = Image.fromarray((np.clip(desk, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


def paper(wd, ht, lines, title=None, tint=(246, 243, 235), hl=None, circle=None):
    hl = hl or {}
    p = Image.new("RGBA", (wd, ht), tint + (255,))
    d = ImageDraw.Draw(p)
    y = 50
    if title:
        d.text((50, y), title, font=F(MONOB, 34), fill=(20, 20, 20))
        y += 70
        d.line((50, y - 18, wd - 50, y - 18), fill=(40, 40, 40), width=3)
    boxes = {}
    for key, txt in lines:
        if key:
            boxes[key] = (46, y - 6, 50 + F(MONO, 30).getlength(txt) + 6, y + 40)
            k = hl.get(key, 0)
            if k > 0:
                x0, y0, x1, y1 = boxes[key]
                d.rectangle((x0, y0, x0 + (x1 - x0) * k, y1), fill=(255, 226, 60))
        d.text((50, y), txt, font=F(MONO, 30), fill=(30, 30, 30))
        y += 52
    if circle and circle[1] > 0:
        x0, y0, x1, y1 = boxes[circle[0]]
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 36, 44
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), -90, -90 + 360 * circle[1], fill=RED, width=9)
    return p, boxes


def place(canvas, img, xy, rot):
    sh = Image.new("RGBA", (img.width + 60, img.height + 60), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((30, 30, img.width + 30, img.height + 30), fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(18)).rotate(rot, expand=True, resample=Image.BICUBIC)
    canvas.alpha_composite(sh, (xy[0] + 14, xy[1] + 22))
    r = img.rotate(rot, expand=True, resample=Image.BICUBIC)
    canvas.alpha_composite(r, xy)
    return r.size


def mug(wd, ht):
    m = Image.new("RGBA", (wd, ht), (70, 72, 76, 255))
    d = ImageDraw.Draw(m)
    for y in range(0, ht, 40):
        d.line((0, y, wd, y), fill=(95, 97, 101), width=2)
    d.ellipse((wd * .33, ht * .18, wd * .67, ht * .44), fill=(140, 140, 140))
    d.ellipse((wd * .12, ht * .47, wd * .88, ht * 1.3), fill=(140, 140, 140))
    d.rectangle((wd * .15, ht * .78, wd * .85, ht * .95), fill=(15, 15, 15))
    d.text((wd / 2, ht * .83), "BEXAR COUNTY", font=F(MONOB, 28), fill=(235, 235, 235), anchor="mm")
    d.text((wd / 2, ht * .9), "SAMPLE DEFENDANT", font=F(MONOB, 26), fill=(235, 235, 235), anchor="mm")
    frame = Image.new("RGBA", (wd + 40, ht + 110), (250, 250, 248, 255))
    frame.paste(m, (20, 20))
    ImageDraw.Draw(frame).text((30, ht + 40), "MUGSHOT (placeholder)", font=F(MONO, 26), fill=(60, 60, 60))
    return frame


place(DESK, mug(520, 660), (330, 380), 4)
CHARGE_LINES = [(None, "CAUSE NO. 20XX-CR-XXXX (SAMPLE)"), (None, ""),
                               (None, "THE STATE OF TEXAS"), (None, "   v. SAMPLE DEFENDANT"), (None, ""),
                               ("off", "OFFENSE: POSSESSION OF A"), ("off2", "         CONTROLLED SUBSTANCE"),
                               ("lvl", "LEVEL:   STATE JAIL FELONY"), (None, ""),
                               (None, "COURT:   187TH DISTRICT COURT"), (None, "         BEXAR COUNTY, TEXAS"),
                               (None, ""), (None, "STATUS:  ON COMMUNITY SUPERVISION"),
                               (None, "         (PROBATION)")]
BOOK_LINES = [(None, "SO#: XXXXXXX (SAMPLE)"), (None, "AGE: 20"), (None, ""),
              ("pri", "PRIOR ARRESTS: 2"), (None, "  - 2021  (sample)"), (None, "  - 2022  (sample)"),
              (None, ""), (None, "HOLDS: NONE")]
CH_XY, CH_ROT = (1020, 250), -2
BK_XY, BK_ROT = (2170, 620), 3
charge, cb = paper(980, 1200, CHARGE_LINES, "CRIMINAL COMPLAINT")
book, bb = paper(820, 1000, BOOK_LINES, "BOOKING RECORD", (238, 236, 226))
# a pen and a paper clip for texture
d = ImageDraw.Draw(DESK)
d.rounded_rectangle((1880, 1500, 2480, 1530), 14, fill=(20, 20, 30))
d.rounded_rectangle((2440, 1498, 2520, 1532), 8, fill=(180, 180, 190))
d.rounded_rectangle((520, 330, 560, 450), 18, outline=(170, 170, 175), width=6)


def desk_point(xy, rot, pt, size):
    """Where point pt on a sheet (size) rotated by rot (PIL, counter-clockwise) and pasted at xy lands."""
    a = math.radians(rot)
    wd, ht = size
    rw = abs(wd * math.cos(a)) + abs(ht * math.sin(a))
    rh = abs(wd * math.sin(a)) + abs(ht * math.cos(a))
    x, y = pt[0] - wd / 2, pt[1] - ht / 2
    return xy[0] + rw / 2 + x * math.cos(a) + y * math.sin(a), xy[1] + rh / 2 - x * math.sin(a) + y * math.cos(a)


def desk_view(t):
    """Camera over the desk: wide -> push to the charge lines -> pan to the priors."""
    a0, a1 = T["charged"], T["priors"]
    ch_c = desk_point(CH_XY, CH_ROT, ((cb["off"][0] + cb["lvl"][2]) / 2, (cb["off"][1] + cb["lvl"][3]) / 2), charge.size)
    bk_c = desk_point(BK_XY, BK_ROT, ((bb["pri"][0] + bb["pri"][2]) / 2, bb["pri"][1] + 20), book.size)
    wide = (1600, 900, 1.0)
    push = (ch_c[0] - 150, ch_c[1], 1.9)
    pri = (bk_c[0] - 100, bk_c[1], 2.0)
    if t < a1:
        k = eo((t - a0) / 1.2)
        cx, cy, z = [wide[i] + (push[i] - wide[i]) * k for i in range(3)]
    else:
        k = eo((t - a1) / 0.5)
        cx, cy, z = [push[i] + (pri[i] - push[i]) * k for i in range(3)]
    vw, vh = DW / z * 0.6, DH / z * 0.6
    img = DESK.copy()
    hl = c((t - T["charged"] - 0.35) / 0.9)             # highlighter sweeps the offense lines, then the level
    hk = {key: c(hl * 3 - i) for i, key in enumerate(("off", "off2", "lvl"))}
    place(img, paper(980, 1200, CHARGE_LINES, "CRIMINAL COMPLAINT", hl=hk)[0], CH_XY, CH_ROT)
    rc = c((t - T["priors"] - 0.3) / 0.45)              # red circle drawn round the priors line
    place(img, paper(820, 1000, BOOK_LINES, "BOOKING RECORD", (238, 236, 226), circle=("pri", rc))[0], BK_XY, BK_ROT)
    crop = img.crop((int(cx - vw / 2), int(cy - vh / 2), int(cx + vw / 2), int(cy + vh / 2)))
    return crop.resize((W, H), Image.BILINEAR).convert("RGB")


def zoom(img, s, center):
    wd, ht = W / s, H / s
    x0 = min(max(0, center[0] - wd / 2), W - wd)
    y0 = min(max(0, center[1] - ht / 2), H - ht)
    return img.crop((int(x0), int(y0), int(x0 + wd), int(y0 + ht))).resize((W, H), Image.BILINEAR)


def text(frame, s, font, xy, color, alpha=1.0, anchor="la", glow=None):
    if alpha <= 0:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, s, font=font, fill=color + (int(255 * alpha),), anchor=anchor)
    if glow:
        g = layer.filter(ImageFilter.GaussianBlur(glow))
        frame.alpha_composite(g)
        frame.alpha_composite(g)
    frame.alpha_composite(layer)


def brackets(d, box, color, a, k=1.0):
    x0, y0, x1, y1 = box
    L = 60 * k
    col = color + (int(255 * a),)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((x, y, x + sx * L, y), fill=col, width=7)
        d.line((x, y, x, y + sy * L), fill=col, width=7)


freeze = None
events = []


def draw(t, live):
    global freeze
    if t < T["twenty"]:                                   # live, viewfinder + location + date + record
        f = live.convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        vf = 1 - c((t - 1.1) / 0.3)
        if vf > 0:
            brackets(d, (70, 60, W - 70, H - 60), (255, 255, 255), vf * 0.9, 1.4)
            if int(t * 2) % 2 == 0:
                d.ellipse((110, 100, 138, 128), fill=(230, 30, 30, int(255 * vf)))
            text(f, "REC", F(MONOB, 40), (150, 96), (255, 255, 255), vf)
            text(f, f"00:0{int(t)}:{int((t % 1) * 30):02d}", F(MONOB, 40), (W - 380, 96), (255, 255, 255), vf)
        lt = eo((t - 0.25) / 0.3) * (1 - c((t - 2.6) / 0.3))
        if lt > 0:
            x = 110 - 60 * (1 - lt)
            d.rounded_rectangle((x, 880, x + 800, 990), 10, fill=(20, 20, 24, int(220 * lt)))
            text(f, "187TH DISTRICT COURT", F(ARIALB, 44), (x + 30, 895), (255, 255, 255), lt)
            d.ellipse((x + 32, 956, x + 46, 970), fill=(80, 220, 80, int(255 * lt)))
            text(f, "SAN ANTONIO, TEXAS", F(ARIAL, 28), (x + 56, 948), (220, 220, 220), lt)
        dc = c((t - 0.2) / 0.15) * (1 - c((t - 1.05) / 0.2))
        if dc > 0:
            text(f, "AUGUST 14, 2023", F(ARIALB, 96), (W / 2, H / 2 - 80), (230, 25, 25), dc, "mm", glow=8)
        rp = eo((t - T["strike"] + 0.1) / 0.3)
        if rp > 0:                                        # court record excerpt, line highlighted
            y0 = -330 + 360 * rp
            d.rectangle((150, y0, W - 150, y0 + 300), fill=(252, 252, 250, 245), outline=(200, 40, 40, 255), width=4)
            lines = ["MOTION TO REVOKE COMMUNITY SUPERVISION (SAMPLE TEXT)",
                     "The State moves to revoke the Defendant's probation. This is the State's",
                     "THIRD motion to revoke in this cause. The Defendant has failed to comply",
                     "with the conditions of supervision, including drug testing."]
            fnt = F(MONO, 34)
            for i, ln in enumerate(lines):
                yy = y0 + 30 + i * 62
                if i == 2:
                    k = c((t - T["strike"] - 0.3) / 0.5)
                    wd = fnt.getlength("THIRD motion to revoke") * k
                    d.rectangle((188, yy - 4, 192 + wd, yy + 44), fill=YEL + (170,))
                text(f, ln, fnt, (190, yy), (25, 25, 25))
        return f
    if t < T["charged"]:                                  # freeze + brackets + name tag + arrow
        if freeze is None:
            freeze = live
            events.append((t, "shutter"))
        k = eo((t - T["twenty"]) / 0.35)
        f = zoom(freeze, 1 + 0.5 * k, FACE)
        f = ImageEnhance.Color(f).enhance(1 - 0.7 * k).convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        z = 1 + 0.5 * k
        x0 = min(max(0, FACE[0] - W / z / 2), W - W / z)
        y0 = min(max(0, FACE[1] - H / z / 2), H - H / z)
        fx, fy = (FACE[0] - x0) * z, (FACE[1] - y0) * z
        bw = 125 * z * (1.3 - 0.3 * eob(c((t - T["twenty"] - 0.08) / 0.25)))
        brackets(d, (fx - bw, fy - bw * 1.25, fx + bw, fy + bw * 1.1), RED, c((t - T["twenty"] - 0.08) / 0.1))
        tg = eo((t - T["twenty"] - 0.2) / 0.25)
        if tg > 0:
            ax = fx - bw - 40
            d.polygon([(ax, fy - 70), (ax - 60, fy - 105), (ax - 60, fy - 35)], fill=RED + (int(255 * tg),))
            d.rectangle((ax - 220, fy - 85, ax - 60, fy - 55), fill=RED + (int(255 * tg),))
            txt = "SAMPLE D., 20"
            fnt = F(MONOB, 50)
            tw = fnt.getlength(txt)
            d.rounded_rectangle((ax - 250 - tw - 30, fy - 110, ax - 230, fy - 30), 6, fill=(15, 15, 15, int(220 * tg)))
            text(f, txt, fnt, (ax - 245 - tw, fy - 98), (255, 255, 255), tg)
        return f
    if t < T["facing"]:                                   # evidence desk
        f = desk_view(t).convert("RGBA")
        vin = Image.new("L", (W, H), 0)
        ImageDraw.Draw(vin).ellipse((-300, -200, W + 300, H + 200), fill=255)
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 170))
        f.paste(dark, (0, 0), Image.eval(vin.filter(ImageFilter.GaussianBlur(120)), lambda v: 255 - v))
        return f
    if t < T["tested"]:                                   # big red card
        f = ImageEnhance.Brightness(live.filter(ImageFilter.GaussianBlur(3))).enhance(0.35).convert("RGBA")
        a = c((t - T["facing"]) / 0.12)
        s = 1.25 - 0.25 * eob(c((t - T["facing"]) / 0.25))
        text(f, "FACING", F(ARIALB, 50), (W / 2, H / 2 - 150), (235, 235, 235), a, "mm")
        big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        text(big, "UP TO 2 YEARS", F(ANTON, 200), (W / 2, H / 2 + 20), (230, 25, 25), a, "mm", glow=10)
        if abs(s - 1) > 0.01:
            big = big.resize((int(W * s), int(H * s)), Image.BILINEAR).crop(
                (int((W * s - W) / 2), int((H * s - H) / 2), int((W * s + W) / 2), int((H * s + H) / 2)))
        f.alpha_composite(big)
        text(f, "IN STATE JAIL", F(ARIALB, 44), (W / 2, H / 2 + 175), (200, 200, 200), a, "mm")
        return f
    f = live.convert("RGBA")                              # live, red box + tag
    d = ImageDraw.Draw(f, "RGBA")
    a = c((t - T["tested"]) / 0.15)
    s = 1.2 - 0.2 * eob(c((t - T["tested"]) / 0.3))
    bx0, by0, bx1, by1 = 700, 130, 1290, 1080
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    d.rectangle((cx - (cx - bx0) * s, cy - (cy - by0) * s, cx + (bx1 - cx) * s, cy + (by1 - cy) * s), outline=RED + (int(255 * a),), width=7)
    tg = eo((t - w["tested"]) / 0.25)
    if tg > 0:
        d.rectangle((1330, 330, 1330 + 520, 420), fill=RED + (int(235 * tg),))
        text(f, "TESTED POSITIVE", F(ANTON, 60), (1350, 336), (255, 255, 255), tg)
    ag = eo((t - w["again"]) / 0.2)
    if ag > 0:
        d.rectangle((1330, 430, 1330 + 250, 510), fill=(15, 15, 15, int(230 * ag)))
        text(f, "AGAIN.", F(ANTON, 56), (1350, 434), (255, 255, 255), ag)
    return f


dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", "bgclip2.mp4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "crime_video.mp4"], stdin=subprocess.PIPE)
for n in range(int(DUR * FPS)):
    t = n / FPS
    raw = dec.stdout.read(W * H * 3)
    if len(raw) < W * H * 3:
        break
    fr = draw(t, Image.frombytes("RGB", (W, H), raw)).convert("RGB")
    ft = t - T["twenty"]
    if 0 <= ft < 0.25:                                   # shutter flash on the freeze
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - ft / 0.25) * 0.85)
    ImageDraw.Draw(fr).text((1560, 24), "SAMPLE DATA", font=F(OSW, 26), fill=(255, 255, 0))
    enc.stdin.write(fr.tobytes())
enc.stdin.close()
enc.wait()
dec.kill()


def load(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    nz = np.nonzero(np.abs(x) > 0.02)[0]
    return x[nz[0]:] if len(nz) else x


mix = np.zeros(int(SR * (DUR + 1)), np.float32)


def put(x, t, g):
    i = int(t * SR)
    k = min(len(x), len(mix) - i)
    if k > 0:
        mix[i:i + k] += x[:k] * g


put(load("pace_Will_10s.mp3"), VO, 1.0)
put(load("shutter_1.mp3"), T["twenty"], 0.9)
tick = load("sfx_tick.mp3")[: int(SR * 0.12)] * np.linspace(1, 0, int(SR * 0.12)) ** 0.5
for tt in (0.2, 0.3, T["strike"], T["charged"], T["priors"] + 0.3, T["facing"], T["tested"], w["again"]):
    put(tick, tt, 0.2)
np.clip(mix[: int(SR * DUR)], -1, 1).astype(np.float32).tofile("crime.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "crime_video.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                "-i", "crime.f32", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "casefile_crimestyle.mp4"], check=True)
print("done", T)
