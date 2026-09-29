"""Crime-style case-file opening v2 (sample data): natural-pace voice (~16 s), realer evidence desk
with more items and hearing stills, slow drifting camera, bold typewriter tags that type on,
harder red card, and a full sound design (music bed, whooshes, boom, paper, marker, keys)."""
import json
import math
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H, FPS, DUR, SR = 1920, 1080, 30, 16.0, 48000
VO = 1.6
ROOT = "C:/Users/natha/Projects/boyd-clips/"
ANTON = ROOT + "assets/fonts/Anton-Regular.ttf"
OSW = ROOT + "research/remotion-sting/public/Oswald-Medium.ttf"
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIALB, ARIAL = "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"
HAND = "C:/Windows/Fonts/segoeprb.ttf"
RED, YEL = (220, 30, 30), (255, 226, 60)
FACE = (993, 390)
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


WD = json.load(open("words.json"))["WillNat"]
w = {}
for x in WD:
    w.setdefault(x[0].lower().strip(".,"), VO + x[1])
T = {"strike": w["this"], "twenty": w["20"], "charged": w["charged"], "felony": w["that's"],
     "priors": w["two"], "facing": w["up"], "tested": w["and"], "again": w["again"]}


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


def eio(x):
    x = c(x)
    return 3 * x * x - 2 * x * x * x


def eob(x):
    x = c(x)
    return 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2


# ======================= evidence desk (built once) =======================
DW, DH = 3400, 1900
rng = np.random.default_rng(11)
yy, xx = np.mgrid[0:DH, 0:DW].astype(np.float32)
noise = np.array(Image.fromarray(rng.integers(0, 255, (DH // 8, DW // 8), dtype=np.uint8)).resize((DW, DH), Image.BICUBIC)).astype(np.float32) / 255
plank = (yy // 300).astype(np.int32)
wob = np.sin(xx / 900 + plank * 1.7) * 18 + noise * 30
grain = 0.5 + 0.5 * np.sin((yy + wob) / 3.2 + plank * 2.1)
grain = grain ** 3
tone = 0.75 + 0.25 * np.sin(plank * 2.3)[..., None]
wood = np.stack([0.36 + 0.12 * grain, 0.21 + 0.07 * grain, 0.12 + 0.04 * grain], -1) * tone
seam = (np.abs((yy % 300) - 0) < 3)[..., None]
wood = np.where(seam, wood * 0.35, wood)
lamp = np.exp(-(((xx - DW * 0.30) / (DW * 0.55)) ** 2 + ((yy - DH * 0.25) / (DH * 0.75)) ** 2))[..., None]
wood = wood * (0.35 + 0.95 * lamp) * np.array([1.0, 0.93, 0.8])
DESK = Image.fromarray((np.clip(wood, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


def shadowed(canvas, img, xy, rot, depth=26):
    sh = Image.new("RGBA", (img.width + 80, img.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((40, 40, img.width + 40, img.height + 40), fill=(0, 0, 0, 170))
    sh = sh.filter(ImageFilter.GaussianBlur(22)).rotate(rot, expand=True, resample=Image.BICUBIC)
    canvas.alpha_composite(sh, (xy[0] + depth - 40, xy[1] + depth - 30))
    canvas.alpha_composite(img.rotate(rot, expand=True, resample=Image.BICUBIC), xy)


def print_photo(src, wd, caption):
    ph = Image.open(src).convert("RGB")
    ph = ph.resize((wd, int(wd * ph.height / ph.width)))
    ph = ImageEnhance.Color(ph).enhance(0.8)
    fr = Image.new("RGBA", (wd + 40, ph.height + 110), (248, 247, 243, 255))
    fr.paste(ph, (20, 20))
    ImageDraw.Draw(fr).text((24, ph.height + 36), caption, font=F(HAND, 34), fill=(40, 40, 60))
    return fr


def paper(wd, ht, lines, title, tint=(246, 243, 235), hl=None, circle=None):
    hl = hl or {}
    p = Image.new("RGBA", (wd, ht), tint + (255,))
    d = ImageDraw.Draw(p)
    for i in range(0, ht, 6):
        d.line((0, i, wd, i), fill=(tint[0] - 4, tint[1] - 4, tint[2] - 6, 255))
    y = 50
    d.text((50, y), title, font=F(MONOB, 36), fill=(20, 20, 20))
    y += 72
    d.line((50, y - 18, wd - 50, y - 18), fill=(40, 40, 40), width=3)
    boxes = {}
    for key, txt in lines:
        if key:
            boxes[key] = (46, y - 6, 50 + F(MONO, 32).getlength(txt) + 6, y + 42)
            k = hl.get(key, 0)
            if k > 0:
                x0, y0, x1, y1 = boxes[key]
                d.rectangle((x0, y0, x0 + (x1 - x0) * k, y1), fill=YEL)
        d.text((50, y), txt, font=F(MONO, 32), fill=(30, 30, 30))
        y += 54
    if circle and circle[1] > 0:
        x0, y0, x1, y1 = boxes[circle[0]]
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 36, 46
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), -90, -90 + 360 * circle[1], fill=RED, width=10)
    return p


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
    fr = Image.new("RGBA", (wd + 40, ht + 110), (250, 250, 248, 255))
    fr.paste(m, (20, 20))
    ImageDraw.Draw(fr).text((30, ht + 40), "MUGSHOT (placeholder)", font=F(MONO, 26), fill=(60, 60, 60))
    return fr


d0 = ImageDraw.Draw(DESK, "RGBA")
d0.ellipse((2650, 180, 2950, 460), outline=(70, 40, 20, 110), width=18)              # coffee ring
folder = Image.new("RGBA", (1150, 1350), (205, 170, 110, 255))
ImageDraw.Draw(folder).rectangle((60, -1, 360, 60), fill=(215, 180, 120, 255))
shadowed(DESK, folder, (1000, 200), -3)                                              # manila folder
shadowed(DESK, print_photo("still_def.jpg", 620, "at the podium"), (2250, 80), 6)     # hearing stills
shadowed(DESK, print_photo("still_boyd.jpg", 560, "Judge Boyd"), (2380, 1150), -5)
shadowed(DESK, mug(520, 660), (330, 380), 4)
bag = Image.new("RGBA", (560, 440), (225, 230, 235, 70))                            # evidence bag
bd = ImageDraw.Draw(bag)
bd.rectangle((0, 0, 559, 70), fill=(200, 30, 30, 230))
bd.text((20, 12), "EVIDENCE", font=F(ARIALB, 44), fill=(255, 255, 255))
bd.rectangle((0, 0, 559, 439), outline=(255, 255, 255, 120), width=4)
bd.rounded_rectangle((170, 170, 390, 360), 40, fill=(90, 160, 90, 150))
shadowed(DESK, bag, (230, 1180), -8, depth=14)
note = Image.new("RGBA", (330, 300), (255, 236, 110, 255))
ImageDraw.Draw(note).text((24, 40), "3rd MTR!!\ntested + again", font=F(HAND, 40), fill=(40, 40, 120))
shadowed(DESK, note, (2040, 1320), 7, depth=10)
d0 = ImageDraw.Draw(DESK, "RGBA")
d0.rounded_rectangle((1500, 1640, 2150, 1672), 14, fill=(20, 20, 30))                # pen
d0.rounded_rectangle((2110, 1638, 2190, 1674), 8, fill=(185, 185, 195))
BASE = DESK

CHARGE_LINES = [(None, "CAUSE NO. 20XX-CR-XXXX (SAMPLE)"), (None, ""), (None, "THE STATE OF TEXAS"),
                (None, "   v. SAMPLE DEFENDANT"), (None, ""), ("off", "OFFENSE: POSSESSION OF A"),
                ("off2", "         CONTROLLED SUBSTANCE"), ("lvl", "LEVEL:   STATE JAIL FELONY"), (None, ""),
                (None, "COURT:   187TH DISTRICT COURT"), (None, "         BEXAR COUNTY, TEXAS"), (None, ""),
                (None, "STATUS:  ON COMMUNITY SUPERVISION")]
BOOK_LINES = [(None, "SO#: XXXXXXX (SAMPLE)"), (None, "AGE: 20"), (None, ""), ("pri", "PRIOR ARRESTS: 2"),
              (None, "  - 2021  (sample)"), (None, "  - 2022  (sample)"), (None, ""), (None, "HOLDS: NONE")]
CH_XY, CH_ROT, BK_XY, BK_ROT = (1060, 260), -2, (1650, 1000), 4
KEYS = [((1700, 950), 0.78), ((1560, 640), 1.55), ((2080, 1320), 1.6)]    # (center, zoom) waypoints


def desk_view(t):
    """Slow drift: wide over mugshot + stills -> ease onto the charge -> ease onto the priors, with a
    touch of handheld shake and a depth blur at the edges."""
    a0, a1 = T["charged"], T["priors"]
    if t < a1:
        k = eio((t - a0) / 2.2)
        (p0, z0), (p1, z1) = KEYS[0], KEYS[1]
    else:
        k = eio((t - a1) / 1.4)
        (p0, z0), (p1, z1) = KEYS[1], KEYS[2]
    cx, cy, z = p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k, z0 + (z1 - z0) * k
    cx += 6 * math.sin(t * 2.1) + 3 * math.sin(t * 5.3)
    cy += 5 * math.sin(t * 1.7 + 1) + 3 * math.sin(t * 4.1)
    img = BASE.copy()
    hl = c((t - T["charged"] - 0.5) / 1.3)
    hk = {key: c(hl * 3 - i) for i, key in enumerate(("off", "off2", "lvl"))}
    shadowed(img, paper(1000, 1150, CHARGE_LINES, "CRIMINAL COMPLAINT", hl=hk), CH_XY, CH_ROT)
    rc = c((t - T["priors"] - 0.5) / 0.6)
    shadowed(img, paper(840, 620, BOOK_LINES, "BOOKING RECORD", (238, 236, 226), circle=("pri", rc)), BK_XY, BK_ROT)
    vw, vh = min(DW, W / z * 1.25), min(DH, H / z * 1.25)
    cx = min(max(cx, vw / 2), DW - vw / 2)            # never show past the desk edge
    cy = min(max(cy, vh / 2), DH - vh / 2)
    view = img.crop((int(cx - vw / 2), int(cy - vh / 2), int(cx + vw / 2), int(cy + vh / 2))).resize((W, H), Image.BILINEAR)
    blur = view.filter(ImageFilter.GaussianBlur(9))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W * 0.12, H * 0.08, W * 0.88, H * 0.92), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    return Image.composite(view, blur, mask)


def zoom(img, s, center):
    wd, ht = W / s, H / s
    x0 = min(max(0, center[0] - wd / 2), W - wd)
    y0 = min(max(0, center[1] - ht / 2), H - ht)
    return img.crop((int(x0), int(y0), int(x0 + wd), int(y0 + ht))).resize((W, H), Image.BILINEAR), x0, y0


def text(frame, s, font, xy, color, alpha=1.0, anchor="la", glow=None):
    if alpha <= 0 or not s:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, s, font=font, fill=color + (int(255 * alpha),), anchor=anchor)
    if glow:
        g = layer.filter(ImageFilter.GaussianBlur(glow))
        frame.alpha_composite(g)
        frame.alpha_composite(g)
    frame.alpha_composite(layer)


KEYCLICKS = []


def typed_tag(frame, s, t0, t, xy, bg=(12, 12, 12), fg=(255, 255, 255), size=62, rate=22, record=True):
    """A bold typewriter tag that types on; returns its width."""
    n = int(max(0, t - t0) * rate)
    if n <= 0:
        return 0
    shown = s[:n]
    fnt = F(MONOB, size)
    full = fnt.getlength(s)
    d = ImageDraw.Draw(frame, "RGBA")
    d.rectangle((xy[0] - 22, xy[1] - 14, xy[0] + full + 22, xy[1] + size + 14), fill=bg + (235,))
    text(frame, shown, fnt, xy, fg)
    if n < len(s) and int(t * 6) % 2 == 0:
        cx = xy[0] + fnt.getlength(shown)
        d.rectangle((cx + 4, xy[1] + 6, cx + 16, xy[1] + size), fill=fg + (220,))
    return full


def brackets(d, box, color, a, L=60, wd=8):
    x0, y0, x1, y1 = box
    col = color + (int(255 * a),)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((x, y, x + sx * L, y), fill=col, width=wd)
        d.line((x, y, x, y + sy * L), fill=col, width=wd)


freeze = None


def draw(t, live):
    global freeze
    if t < T["twenty"]:
        f = live.convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        vf = 1 - c((t - 1.4) / 0.3)
        if vf > 0:
            brackets(d, (70, 60, W - 70, H - 60), (255, 255, 255), vf * 0.9, 90, 6)
            if int(t * 2) % 2 == 0:
                d.ellipse((110, 100, 138, 128), fill=(230, 30, 30, int(255 * vf)))
            text(f, "REC", F(MONOB, 40), (150, 96), (255, 255, 255), vf)
            text(f, f"00:00:0{int(t)}:{int((t % 1) * 30):02d}", F(MONOB, 40), (W - 440, 96), (255, 255, 255), vf)
        lt = eo((t - 0.3) / 0.35) * (1 - c((t - 3.4) / 0.3))
        if lt > 0:
            x = 110 - 60 * (1 - lt)
            d.rounded_rectangle((x, 880, x + 820, 995), 10, fill=(20, 20, 24, int(220 * lt)))
            text(f, "187TH DISTRICT COURT", F(ARIALB, 46), (x + 30, 893), (255, 255, 255), lt)
            d.ellipse((x + 32, 958, x + 46, 972), fill=(80, 220, 80, int(255 * lt)))
            text(f, "SAN ANTONIO, TEXAS", F(ARIAL, 30), (x + 56, 948), (220, 220, 220), lt)
        dc = c((t - 0.25) / 0.15) * (1 - c((t - 1.35) / 0.2))
        if dc > 0:
            text(f, "AUGUST 14, 2023", F(ARIALB, 100), (W / 2, H / 2 - 80), (230, 25, 25), dc, "mm", glow=8)
        rp = eo((t - T["strike"] + 0.15) / 0.35)
        if rp > 0:
            y0 = -340 + 370 * rp
            d.rectangle((150, y0, W - 150, y0 + 300), fill=(252, 252, 250, 245), outline=(200, 40, 40, 255), width=4)
            lines = ["MOTION TO REVOKE COMMUNITY SUPERVISION (SAMPLE TEXT)",
                     "The State moves to revoke the Defendant's probation. This is the State's",
                     "THIRD motion to revoke in this cause. The Defendant has failed to comply",
                     "with the conditions of supervision, including drug testing."]
            fnt = F(MONO, 34)
            for i, ln in enumerate(lines):
                yy_ = y0 + 30 + i * 62
                if i == 2:
                    k = c((t - T["strike"] - 0.45) / 0.6)
                    d.rectangle((188, yy_ - 4, 192 + fnt.getlength("THIRD motion to revoke") * k, yy_ + 44), fill=YEL + (180,))
                text(f, ln, fnt, (190, yy_), (25, 25, 25))
        return f
    if t < T["charged"]:
        if freeze is None:
            freeze = live
        k = eo((t - T["twenty"]) / 0.4)
        z = 1 + 0.55 * k
        img, x0, y0 = zoom(freeze, z, FACE)
        f = ImageEnhance.Color(img).enhance(1 - 0.75 * k).convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        fx, fy = (FACE[0] - x0) * z, (FACE[1] - y0) * z
        bw = 125 * z * (1.3 - 0.3 * eob(c((t - T["twenty"] - 0.08) / 0.25)))
        brackets(d, (fx - bw, fy - bw * 1.25, fx + bw, fy + bw * 1.1), RED, c((t - T["twenty"] - 0.08) / 0.1), 70, 9)
        ta = T["twenty"] + 0.25
        if t >= ta:
            ax = fx - bw - 30
            d.polygon([(ax, fy - 20), (ax - 70, fy - 60), (ax - 70, fy + 20)], fill=RED + (255,))
            d.rectangle((ax - 200, fy - 36, ax - 66, fy - 4), fill=RED + (255,))
            s_ = "SAMPLE D., 20"
            full = F(MONOB, 62).getlength(s_)
            typed_tag(f, s_, ta, t, (ax - 250 - full, fy - 52))
        return f
    if t < T["facing"]:
        f = desk_view(t).convert("RGBA")
        return f
    if t < T["tested"]:
        f = ImageEnhance.Brightness(live.filter(ImageFilter.GaussianBlur(4))).enhance(0.3).convert("RGBA")
        dt = t - T["facing"]
        a = c(dt / 0.08)
        s = 1.35 - 0.35 * eob(c(dt / 0.22))
        big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        text(big, "FACING", F(ARIALB, 54), (W / 2, H / 2 - 160), (235, 235, 235), a, "mm")
        text(big, "UP TO 2 YEARS", F(ANTON, 230), (W / 2, H / 2 + 20), (235, 25, 25), a, "mm", glow=12)
        text(big, "IN STATE JAIL", F(ARIALB, 48), (W / 2, H / 2 + 195), (205, 205, 205), a, "mm")
        if abs(s - 1) > 0.01:
            big = big.resize((int(W * s), int(H * s)), Image.BILINEAR).crop(
                (int((W * s - W) / 2), int((H * s - H) / 2), int((W * s + W) / 2), int((H * s + H) / 2)))
        big = big.resize((W, H)) if big.size != (W, H) else big
        shake = max(0.0, 1 - dt / 0.45)
        ox, oy = int(math.sin(dt * 90) * 22 * shake), int(math.cos(dt * 70) * 14 * shake)
        big = ImageChops.offset(big, ox, oy)
        if dt < 0.3:                                    # RGB split glitch as it lands
            r, g, b, al = big.split()
            z = Image.new("L", (W, H), 0)
            f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (r, z, z, al)), 14, 0))
            f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (z, g, b, al)), -14, 0))
        f.alpha_composite(big)
        return f
    f = live.convert("RGBA")
    d = ImageDraw.Draw(f, "RGBA")
    a = c((t - T["tested"]) / 0.15)
    s = 1.2 - 0.2 * eob(c((t - T["tested"]) / 0.3))
    bx0, by0, bx1, by1 = 740, 150, 1250, 1080
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    d.rectangle((cx - (cx - bx0) * s, cy - (cy - by0) * s, cx + (bx1 - cx) * s, cy + (by1 - cy) * s), outline=RED + (int(255 * a),), width=8)
    typed_tag(f, "TESTED POSITIVE", w["tested"], t, (1320, 360), bg=RED)
    typed_tag(f, "AGAIN.", T["again"], t, (1320, 470))
    return f


dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", "bgclip3.mp4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "crime2_video.mp4"], stdin=subprocess.PIPE)
for n in range(int(DUR * FPS)):
    t = n / FPS
    raw = dec.stdout.read(W * H * 3)
    if len(raw) < W * H * 3:
        break
    fr = draw(t, Image.frombytes("RGB", (W, H), raw)).convert("RGB")
    ft = t - T["twenty"]
    if 0 <= ft < 0.25:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - ft / 0.25) * 0.85)
    if t > DUR - 0.6:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (0, 0, 0)), (t - (DUR - 0.6)) / 0.6)
    ImageDraw.Draw(fr).text((1580, 24), "SAMPLE DATA", font=F(OSW, 26), fill=(255, 255, 0))
    enc.stdin.write(fr.tobytes())
enc.stdin.close()
enc.wait()
dec.kill()


# ============================ sound design ============================
def load(path, trim=True):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    if trim:
        nz = np.nonzero(np.abs(x) > 0.02)[0]
        x = x[nz[0]:] if len(nz) else x
    return x


mix = np.zeros(int(SR * (DUR + 2)), np.float32)


def put(x, t, g):
    i = int(max(0, t) * SR)
    k = min(len(x), len(mix) - i)
    if k > 0:
        mix[i:i + k] += x[:k] * g


music = load("music_bed.mp3", trim=False)[: int(SR * DUR)]
env = np.ones(len(music), np.float32)
fi, fo = int(SR * 0.8), int(SR * 1.2)
env[:fi] = np.linspace(0, 1, fi)
env[-fo:] = np.linspace(1, 0, fo)
put(music * env, 0.0, 0.22)
put(load("will_natural.mp3"), VO, 1.0)
put(load("shutter_1.mp3"), T["twenty"], 0.9)
wh = load("sfx_whoosh.mp3")
for tt in (T["strike"] - 0.25, T["charged"] - 0.2, T["tested"] - 0.15):
    put(wh, tt, 0.35)
put(load("sfx_boom.mp3"), T["facing"], 0.9)
put(load("sfx_paper.mp3"), T["charged"] + 0.05, 0.45)
mk = load("sfx_marker.mp3")
put(mk, T["strike"] + 0.45, 0.35)
put(mk, T["charged"] + 0.5, 0.35)
put(mk, T["priors"] + 0.5, 0.35)
key = load("sfx_type.mp3")[: int(SR * 0.09)] * np.linspace(1, 0, int(SR * 0.09)) ** 0.6
rng2 = np.random.default_rng(4)
for t0, s_ in ((T["twenty"] + 0.25, "SAMPLE D., 20"), (w["tested"], "TESTED POSITIVE"), (T["again"], "AGAIN.")):
    for i, ch in enumerate(s_):
        if ch != " ":
            put(key, t0 + i / 22, 0.16 * rng2.uniform(0.7, 1.1))
out = np.clip(mix[: int(SR * DUR)], -1, 1).astype(np.float32)
out.tofile("crime2.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "crime2_video.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                "-i", "crime2.f32", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "casefile_crimestyle_v2.mp4"], check=True)
print("done", {k: round(v, 2) for k, v in T.items()})
