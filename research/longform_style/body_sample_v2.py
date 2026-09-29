"""Long-form body sample v2 (house style, style 2) on h0UH9b8ymco:6582.

Changes from v1 after Nathan's notes on 2026-09-29 ("i dont like how its the report and then the other one
at the end", "the placment of the thing over her face just doesnt look like good editing", cuts choppy,
overlays basic, footage raw):
- no chapter cards;
- the probation report never covers a face: the footage steps aside (split) or shrinks to a
  picture-in-picture (takeover) while the page is on screen;
- fewer cuts: reactions shorter than 1.2 s are dropped, no shot under 1.5 s, slow push-in on every shot;
- graded footage: S-curve, a little warmth and saturation, vignette, grain;
- one overlay kit: dark cards with a red accent, drop shadows, eased motion, key ticks under typed text;
- overlays sit in the face-free side of each shot (faces measured with YuNet).

Usage (from the repo root):
  python research/longform_style/body_sample_v2.py --report split --trans cut
  python research/longform_style/body_sample_v2.py --trans stamp --range 64 76 --out trans_B.mp4
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--report", choices=["split", "takeover"], default="split")
ap.add_argument("--trans", choices=["cut", "stamp", "zoom"], default="cut")
ap.add_argument("--range", nargs=2, type=float, default=None, help="output seconds to render")
ap.add_argument("--out", default="body_v2.mp4")
ARGS = ap.parse_args()

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "work/h0UH9b8ymco/h0UH9b8ymco_6582_6558.00-7017.00.mp4"
OFFSET = 6558.0
WORDS = json.load(open(ROOT / "out/review/2023-08-14_h0UH9b8ymco_6582_short_only_b17/speakers_words.json"))
SCR = Path(r"C:\Users\natha\AppData\Local\Temp\claude\C--\1218bcdb-8eaf-4b51-abd8-fce537fbfcc4\scratchpad\casefile")
OUT = SCR / ARGS.out
W, H, FPS, SR = 1920, 1080, 30, 48000
SW, SH = 1280, 720
TILE = {"boyd": (33, 187, 560, 315), "defendant": (673, 188, 567, 319)}   # x, y, w, h in the 1280 frame
RED, YEL, INK = (214, 32, 32), (255, 222, 60), (14, 14, 16)
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIAL, ARIALB = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"
COUR = "C:/Windows/Fonts/courbd.ttf"
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


def inout(s, a, dur, fin=0.3, fout=0.3):
    """0..1 envelope: eased in over fin, out over fout."""
    return eo((s - a) / fin) * (1 - c((s - (a + dur - fout)) / fout))


# ---------------- the edit (source seconds) ----------------
EDL = [("seg", 6691.6, 6703.6), ("seg", 6709.2, 6716.8),
       ("seg", 6721.67, 6726.43), ("seg", 6730.29, 6746.85), ("seg", 6750.67, 6765.40),
       ("freeze", "defendant", 1.7),
       ("seg", 6774.4, 6799.7)]
RULING_START = 6774.4
REACT = [(6697.0, 6698.5, "defendant"), (6716.1, 6716.9, "defendant"), (6735.4, 6736.45, "boyd"),
         (6752.3, 6753.7, "defendant"), (6761.5, 6763.1, "defendant"), (6764.2, 6765.4, "defendant"),
         (6786.0, 6787.6, "defendant"), (6799.0, 6799.7, "defendant")]
REACT = [r for r in REACT if r[1] - r[0] >= 1.2]
MIN_SHOT = 1.5
# faces measured with YuNet on these tiles at 1920x1080: Boyd x~1000-1450 y~220-720, defendant x~700-1110 y~270-500
TAGS = [(6691.8, 3.2, "JUDGE STEPHANIE BOYD", "boyd", (110, 800), (930, 560)),
        (6697.0, 1.5, "THE DEFENDANT", "defendant", (1330, 560), (1150, 430))]
BRACKETS = [(6730.3, 6735.3, "HIS EXCUSE")]
DEF_BOX = (830, 220, 1200, 640)
POPUPS = [(6751.3, 5.0, "MOTION TO REVOKE", "The State asks the judge to end his", "probation and impose the sentence."),
          (6794.0, 5.0, "ISF", "Intermediate Sanction Facility: a", "locked program for probation violators.")]
BANNER = (6760.0, 4.0, "FACING UP TO 10 YEARS IN PRISON")
RECORD = (6691.6, 6703.6, ["...the probation appears to continue to",
                           "struggle to grasp the severity of his",
                           "circumstances and what he can do to grow",
                           "and move forward with his life..."], 6693.3, 6696.9)
HL = {0: ("continue to", None), 1: ("", None), 2: ("", "circumstances")}   # highlighted span per line
STAMP = ("AUG 14, 2023", "SENTENCING")

words = [x for x in WORDS if 6680 <= x["t"] <= 6810]


def speaker_at(s, last):
    near = [x for x in words if x["t"] - 0.15 <= s <= x["e"] + 0.35 and x["label"] in TILE]
    return near[0]["label"] if near else last


timeline, t = [], 0.0
for item in EDL:
    d = (item[2] - item[1]) if item[0] == "seg" else item[2]
    timeline.append((item[0], t, t + d, item))
    t += d
DUR = t


def src_of(out_t):
    for kind, a, b, it in timeline:
        if a <= out_t < b:
            return kind, (it[1] + out_t - a) if kind == "seg" else None, it, out_t - a
    return None, None, None, None


def out_of(s):
    for kind, a, b, it in timeline:
        if kind == "seg" and it[1] <= s < it[2]:
            return a + s - it[1]
    return None


# ---------------- shots ----------------
shot_at = {}
last = "boyd"
for n in range(int(DUR * FPS)):
    kind, s, it, _ = src_of(n / FPS)
    if kind != "seg":
        continue
    who = speaker_at(s, last)
    for a, b, r in REACT:
        if a <= s < b:
            who = r
    shot_at[n] = who
    last = who


def runs_of():
    rs, cur = [], None
    for n in sorted(shot_at):
        if cur and shot_at[n] == cur[0] and n == cur[2] + 1:
            cur[2] = n
        else:
            cur = [shot_at[n], n, n]
            rs.append(cur)
    return rs


for _ in range(3):                                       # merge short shots into the one before
    rs = runs_of()
    for i, r in enumerate(rs):
        if (r[2] - r[1] + 1) < MIN_SHOT * FPS and i > 0 and rs[i - 1][2] + 1 == r[1]:
            for n in range(r[1], r[2] + 1):
                shot_at[n] = rs[i - 1][0]
shot_start = {}
for r in runs_of():
    for n in range(r[1], r[2] + 1):
        shot_start[n] = r[1]

# ---------------- subtitles ----------------
subs, chunk = [], []
for x in words:
    if chunk and (len(chunk) >= 7 or x["t"] - chunk[-1]["e"] > 0.45 or x["label"] != chunk[-1]["label"]):
        subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))
        chunk = []
    chunk.append(x)
if chunk:
    subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))

# ---------------- look ----------------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIGNETTE = (1 - 0.38 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2)[..., None]
RNG = np.random.default_rng(7)
GRAIN = [RNG.normal(0, 7.0, (H, W, 1)).astype(np.float32) for _ in range(6)]
_lut = np.arange(256, dtype=np.float32) / 255
_lut = _lut * 0.55 + (_lut * _lut * (3 - 2 * _lut)) * 0.45        # gentle S-curve
LUT = np.stack([np.clip(_lut * 1.03, 0, 1), _lut, np.clip(_lut * 0.96, 0, 1)], 1) * 255


def grade(img, n):
    a = np.asarray(img.convert("RGB"))
    a = np.stack([LUT[a[..., i], i] for i in range(3)], -1)
    lum = a.mean(-1, keepdims=True)
    a = lum + (a - lum) * 1.1
    a = a * VIGNETTE + GRAIN[n % len(GRAIN)]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


def tile(frame, who, z=1.0):
    """Tile crop, pushed in by z around a point a little above centre (where the faces are)."""
    x, y, w, h = TILE[who]
    cw, ch = w / z, h / z
    cx, cy = x + (w - cw) / 2, y + (h - ch) * 0.4
    img = frame.resize((W, H), Image.LANCZOS, box=(cx, cy, cx + cw, cy + ch))
    return img.filter(ImageFilter.UnsharpMask(2, 70, 2)).convert("RGBA")


# ---------------- overlay kit ----------------
def shadow_paste(fr, card, xy, blur=18, off=(0, 10), strength=150):
    a = card.split()[-1]
    sh = Image.new("RGBA", (card.width + 80, card.height + 80), (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", card.size, (0, 0, 0, strength)), (40, 40), a)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    fr.alpha_composite(sh, (int(xy[0] - 40 + off[0]), int(xy[1] - 40 + off[1])))
    fr.alpha_composite(card, (int(xy[0]), int(xy[1])))


def paste_clip(fr, img, xy):
    """alpha_composite that tolerates negative / off-canvas positions."""
    x, y = int(xy[0]), int(xy[1])
    l, t_ = max(0, -x), max(0, -y)
    r, b = min(img.width, W - x), min(img.height, H - y)
    if r > l and b > t_:
        fr.alpha_composite(img.crop((l, t_, r, b)), (x + l, y + t_))


def label_card(s, now, start, size=54, bg=INK, fg=(255, 255, 255), rate=24, accent=True):
    n = int(max(0.0, now - start) * rate)
    fnt = F(MONOB, size)
    shown = fnt.getlength(s[:n]) + (size * 0.6 if n < len(s) else 0)   # the card grows as it types
    cw, ch = int(shown + 56 + (10 if accent else 0)), size + 30
    card = Image.new("RGBA", (cw, ch), bg + (240,))
    d = ImageDraw.Draw(card)
    if accent:
        d.rectangle((0, 0, 9, ch), fill=RED + (255,))
    d.text((28 + (10 if accent else 0), 13), s[:n], font=fnt, fill=fg + (255,))
    if n < len(s) and int(now * 3) % 2 == 0:
        cx = 28 + (10 if accent else 0) + fnt.getlength(s[:n]) + 2
        d.rectangle((cx, 16, cx + size * 0.5, 16 + size * 0.95), fill=fg + (200,))
    return card


def arrow(d, a, b, k, width=8):
    if k <= 0:
        return
    bx, by = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
    d.line((a[0], a[1], bx, by), fill=RED + (255,), width=width)
    v = np.array([bx - a[0], by - a[1]], np.float32)
    v /= (np.linalg.norm(v) + 1e-6)
    p = np.array([-v[1], v[0]])
    tip = np.array([bx, by])
    d.polygon([tuple(tip + v * 10), tuple(tip - v * 30 + p * 20), tuple(tip - v * 30 - p * 20)], fill=RED + (255,))


def brackets(d, box, a, arm=70, width=9):
    x0, y0, x1, y1 = box
    col = RED + (int(255 * a),)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((x, y, x + sx * arm, y), fill=col, width=width)
        d.line((x, y, x, y + sy * arm), fill=col, width=width)


# the probation report page, drawn once; the highlight is drawn per frame
PW, PH = 900, 560
_paper = Image.new("RGBA", (PW, PH), (246, 243, 234, 255))
_pd = ImageDraw.Draw(_paper)
pn = RNG.normal(0, 5, (PH, PW, 1)).astype(np.float32)
_paper = Image.fromarray(np.clip(np.asarray(_paper).astype(np.float32) + np.concatenate([pn, pn, pn, 0 * pn], -1), 0, 255)
                         .astype(np.uint8))
_pd = ImageDraw.Draw(_paper)
_pd.text((50, 40), "187TH DISTRICT COURT", font=F(ARIALB, 22), fill=(60, 60, 60))
_pd.text((50, 72), "PROBATION REPORT", font=F(ARIALB, 40), fill=(20, 20, 20))
_pd.line((50, 130, PW - 50, 130), fill=(40, 40, 40), width=3)
_pd.text((50, 150), "As read into the record by the Court", font=F(ARIAL, 22), fill=(90, 90, 90))
LINE_Y0, LINE_DY = 210, 62
PFONT = F(COUR, 32)
_stamp = Image.new("RGBA", (300, 90), (0, 0, 0, 0))
_sd = ImageDraw.Draw(_stamp)
_sd.rectangle((4, 4, 296, 86), outline=RED + (210,), width=6)
_sd.text((150, 45), "COURT RECORD", font=F(ARIALB, 34), fill=RED + (210,), anchor="mm")
_paper.alpha_composite(_stamp.rotate(8, expand=True, resample=Image.BICUBIC), (PW - 340, 440))


def paper_page(hk):
    pg = _paper.copy()
    hl = Image.new("RGBA", pg.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    d = ImageDraw.Draw(pg)
    lines = RECORD[2]
    for i, ln in enumerate(lines):
        y = LINE_Y0 + i * LINE_DY
        if i in HL:
            pre, stop = HL[i]
            s0 = ln.find(pre) if pre else 0
            s1 = ln.find(stop) + len(stop) if stop else len(ln)
            part = c(hk * 3 - i)
            if part > 0:
                x0 = 50 + PFONT.getlength(ln[:s0])
                x1 = x0 + PFONT.getlength(ln[s0:s1]) * part
                hd.rectangle((x0 - 3, y - 4, x1 + 3, y + 40), fill=YEL + (175,))
    pg.alpha_composite(hl)
    for i, ln in enumerate(lines):
        d.text((50, LINE_Y0 + i * LINE_DY), ln, font=PFONT, fill=(25, 25, 25))
    return pg


def report_layer(fr, s, n):
    """Returns the frame with the report treatment; fr is the graded full-screen shot."""
    a0, a1, _, h0, h1 = RECORD
    global XFORM
    XFORM = None
    if not (a0 - 0.01 <= s < a1):
        return fr
    k = eo((s - a0) / 0.55) * (1 - eo((s - (a1 - 0.5)) / 0.5))
    hk = c((s - h0) / (h1 - h0))
    push = 1 + 0.04 * c((s - a0) / (a1 - a0))
    bg = fr.convert("RGB").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.35)).convert("RGBA")
    out = Image.blend(fr, bg, k)
    page = paper_page(hk)
    if ARGS.report == "split":
        # footage steps right into a framed window; the page comes in from the left
        sc = 1 - 0.46 * k
        fw, fh = int(W * sc), int(H * sc)
        win = fr.resize((fw, fh), Image.BICUBIC)
        border = Image.new("RGBA", (fw + 12, fh + 12), (255, 255, 255, 255))
        border.alpha_composite(win, (6, 6))
        wx = (W - fw) / 2 + (W - 70 - fw - (W - fw) / 2) * k - 6
        wy = (H - fh) / 2 - 60 * k - 6
        shadow_paste(out, border, (wx, wy), strength=int(170 * k))
        XFORM = ("win", sc, wx + 6, wy + 6)
        ps = 0.94 * push
        pg = page.resize((int(PW * ps), int(PH * ps)), Image.LANCZOS).rotate(-2.0, expand=True, resample=Image.BICUBIC)
        px = -pg.width + (70 + pg.width) * eo((s - a0 - 0.1) / 0.55) - (70 + pg.width) * eo((s - (a1 - 0.45)) / 0.45)
        shadow_paste_clip(out, pg, (px, 150), k)
    else:
        # the page takes the screen; Boyd stays in a picture-in-picture bottom right
        ps = 1.35 * push
        pg = page.resize((int(PW * ps), int(PH * ps)), Image.LANCZOS).rotate(-1.5, expand=True, resample=Image.BICUBIC)
        py = H + 40 - (H + 40 - (H - pg.height) / 2 + 40) * eo((s - a0 - 0.05) / 0.55)
        py += (H + 40) * eo((s - (a1 - 0.45)) / 0.45)
        shadow_paste_clip(out, pg, (60, py), k)
        pw_, ph_ = int(W * 0.24), int(H * 0.24)
        win = fr.resize((pw_, ph_), Image.BICUBIC)
        border = Image.new("RGBA", (pw_ + 10, ph_ + 10), (255, 255, 255, 255))
        border.alpha_composite(win, (5, 5))
        bx = W - pw_ - 70 + (pw_ + 120) * (1 - eo((s - a0 - 0.3) / 0.5))
        shadow_paste_clip(out, border, (bx, H - ph_ - 150), k)
        XFORM = ("pip", pw_ / W, bx + 5, H - ph_ - 150 + 5)
    return out


def shadow_paste_clip(fr, card, xy, k):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    a = card.split()[-1]
    sh = Image.new("RGBA", card.size, (0, 0, 0, 170))
    sh.putalpha(a.point(lambda v: int(v * 0.65)))
    sh = sh.filter(ImageFilter.GaussianBlur(16))
    paste_clip(lay, sh, (xy[0] + 6, xy[1] + 16))
    paste_clip(lay, card, xy)
    if k < 1:
        lay.putalpha(lay.split()[-1].point(lambda v: int(v * k)))
    fr.alpha_composite(lay)


XFORM = None


def overlays(fr, s, out_t, who):
    d = ImageDraw.Draw(fr, "RGBA")
    for ts, dur, label, tw, pos, tip in TAGS:
        if ts <= s < ts + dur and who == tw:
            if XFORM and XFORM[0] == "win":             # footage is in the side window: follow it
                sc, ox, oy = XFORM[1:]
                pos = (ox, oy + H * sc + 28)            # under the window, arrow up into it
                tip = (ox + tip[0] * sc, oy + tip[1] * sc)
            elif XFORM:                                 # picture-in-picture: tag sits above it, no arrow
                pos, tip = (XFORM[2], XFORM[3] - 90), None
            e = inout(s, ts, dur, 0.25, 0.25)
            card = label_card(label, s, ts + 0.1, size=46)
            card.putalpha(card.split()[-1].point(lambda v: int(v * e)))
            x = pos[0] - 40 * (1 - e)
            shadow_paste(fr, card, (x, pos[1]))
            if tip is None:
                continue
            start = (x + card.width, pos[1]) if tip[0] > pos[0] + card.width / 2 else (x, pos[1])
            arrow(d, (start[0] + (20 if tip[0] > pos[0] else -20), pos[1] + 10), tip, eo((s - ts - 0.35) / 0.3))
    for b0, b1, label in BRACKETS:
        if b0 <= s < b1 and who == "defendant":
            e = eo((s - b0) / 0.2)
            grow = 40 * (1 - e)
            brackets(d, (DEF_BOX[0] - grow, DEF_BOX[1] - grow, DEF_BOX[2] + grow, DEF_BOX[3] + grow), e)
            card = label_card(label, s, b0 + 0.25, size=48, bg=RED, accent=False)
            shadow_paste(fr, card, (DEF_BOX[2] + 50, 250))
    for ps, dur, head, l1, l2 in POPUPS:
        if ps <= s < ps + dur:
            e = inout(s, ps, dur, 0.35, 0.3)
            card = Image.new("RGBA", (660, 250), INK + (238,))
            cd = ImageDraw.Draw(card)
            cd.rectangle((0, 0, 9, 250), fill=RED + (255,))
            cd.text((36, 22), "LEGAL TERM", font=F(ARIALB, 24), fill=RED + (255,))
            fnt = F(MONOB, 50)
            n_ = int(max(0, s - ps - 0.2) * 24)
            cd.text((36, 56), head[:n_], font=fnt, fill=YEL + (255,))
            ta = int(255 * c((s - ps - 0.6) / 0.3))
            cd.text((36, 138), l1, font=F(ARIAL, 31), fill=(235, 235, 235, ta))
            cd.text((36, 182), l2, font=F(ARIAL, 31), fill=(235, 235, 235, ta))
            card.putalpha(card.split()[-1].point(lambda v: int(v * e)))
            shadow_paste(fr, card, (70 - 90 * (1 - e), 590))
    bs, bd, bt = BANNER
    if bs <= s < bs + bd:
        e = inout(s, bs, bd, 0.2, 0.3)
        card = label_card(bt, s, bs, size=56, bg=RED, accent=False)
        card.putalpha(card.split()[-1].point(lambda v: int(v * e)))
        shadow_paste(fr, card, (90, 110 - 30 * (1 - e)))
    if ARGS.trans == "stamp" and RULING_START <= s < RULING_START + 3.5:
        e = inout(s, RULING_START, 3.5, 0.25, 0.35)
        top = label_card(STAMP[0], s, RULING_START, size=34, bg=RED, accent=False, rate=40)
        bot = label_card(STAMP[1], s, RULING_START + 0.35, size=52, rate=24)
        for cimg in (top, bot):
            cimg.putalpha(cimg.split()[-1].point(lambda v: int(v * e)))
        shadow_paste(fr, top, (90 - 40 * (1 - e), 90))
        shadow_paste(fr, bot, (90 - 40 * (1 - e), 90 + top.height + 8))
    for a, b, txt in subs:
        if a <= s < b:
            fnt = F(ARIALB, 46)
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(lay).text((W / 2, 975), txt, font=fnt, fill=(0, 0, 0, 255), anchor="mm",
                                     stroke_width=6, stroke_fill=(0, 0, 0, 255))
            lay = lay.filter(ImageFilter.GaussianBlur(3))
            ImageDraw.Draw(lay).text((W / 2, 975), txt, font=fnt, fill=(255, 255, 255, 255), anchor="mm",
                                     stroke_width=3, stroke_fill=(0, 0, 0, 255))
            fr.alpha_composite(lay)
            break


# ---------------- render ----------------
r0, r1 = (0, int(DUR * FPS)) if ARGS.range is None else (int(ARGS.range[0] * FPS), int(ARGS.range[1] * FPS))
dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{6691.6 - OFFSET:.3f}", "-i", str(SRC),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        str(SCR / (ARGS.out + ".v.mp4"))], stdin=subprocess.PIPE)
dec_t, frame = 6691.6 - 1 / FPS, None


def frame_at(s):
    global dec_t, frame
    while dec_t < s - 0.5 / FPS or frame is None:
        raw = dec.stdout.read(SW * SH * 3)
        if len(raw) < SW * SH * 3:
            break
        frame = Image.frombytes("RGB", (SW, SH), raw)
        dec_t += 1 / FPS
    return frame


freeze_img = None
for n in range(r1):
    out_t = n / FPS
    kind, s, it, local = src_of(out_t)
    if kind == "seg":
        src_frame = frame_at(s)
        if n < r0:
            continue
        who = shot_at.get(n, "boyd")
        z = 1.0 + 0.06 * c((n - shot_start.get(n, n)) / (6 * FPS))
        if ARGS.trans == "zoom" and RULING_START <= s < RULING_START + 0.4:
            z += 0.3 * (1 - eo((s - RULING_START) / 0.4))
        fr = grade(tile(src_frame, who, z), n)
        if ARGS.trans == "zoom" and RULING_START <= s < RULING_START + 0.2:
            fr = fr.filter(ImageFilter.GaussianBlur(6 * (1 - (s - RULING_START) / 0.2)))
        fr = report_layer(fr, s, n)
        overlays(fr, s, out_t, who)
    else:
        if n < r0:
            continue
        if freeze_img is None:
            freeze_img = grade(tile(frame, "defendant", 1.0), n)
        k = eo(local / 0.4)
        z = 1 + 0.25 * k
        fr = freeze_img.resize((int(W * z), int(H * z))).crop((int((W * z - W) / 2), int(H * z * 0.05),
                                                               int((W * z + W) / 2), int(H * z * 0.05) + H))
        fr = Image.blend(fr.convert("RGB"), fr.convert("L").convert("RGB"), 0.85 * k).convert("RGBA")
        brackets(ImageDraw.Draw(fr, "RGBA"), (800, 220, 1260, 700), c((local - 0.05) / 0.1))
        shadow_paste(fr, label_card("TAKEN INTO CUSTODY", out_t, (out_t - local) + 0.25, size=50, bg=RED, accent=False),
                     (1290, 300))
        if local < 0.25:
            fr = Image.blend(fr.convert("RGB"), Image.new("RGB", (W, H), (255, 255, 255)),
                             (1 - local / 0.25) * 0.85).convert("RGBA")
    enc.stdin.write(fr.convert("RGB").tobytes())
enc.stdin.close()
enc.wait()
dec.kill()


# ---------------- audio ----------------
def load(path, ss=None, to=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).copy()


mix = np.zeros(int(SR * (DUR + 3)), np.float32)


def add(x, at, vol):
    if at is None or at < 0:
        return
    i = int(at * SR)
    mix[i:i + len(x)] += x[: len(mix) - i] * vol


for kind, a, b, it in timeline:
    if kind == "seg":
        x = load(SRC, it[1] - OFFSET, it[2] - OFFSET)
        f = int(SR * 0.025)
        if len(x) > 2 * f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        add(x, a, 1.0)
SFX = {k: load(SCR / f"{k}.mp3") for k in ("shutter_1", "sfx_whoosh", "sfx_boom", "sfx_key", "sfx_paper")}


def ticks(src_start, s_text, rate=24, vol=0.12):
    o = out_of(src_start)
    for i in range(0, len(s_text), 2):
        if s_text[i] != " ":
            add(SFX["sfx_key"], None if o is None else o + i / rate, vol)


freeze = [(a, b) for kind, a, b, it in timeline if kind == "freeze"][0]
add(SFX["shutter_1"], freeze[0], 0.8)
add(SFX["sfx_paper"], out_of(RECORD[0]), 0.6)
add(SFX["sfx_whoosh"], out_of(RECORD[1] - 0.45), 0.2)
add(SFX["sfx_boom"], out_of(BANNER[0]), 0.5)
ticks(BANNER[0], BANNER[2])
for ts, dur, label, *_ in TAGS:
    ticks(ts + 0.1, label)
for b0, b1, label in BRACKETS:
    ticks(b0 + 0.25, label)
for ps, dur, head, *_ in POPUPS:
    add(SFX["sfx_whoosh"], out_of(ps), 0.18)
    ticks(ps + 0.2, head)
fo = freeze[0] + 0.25
for i in range(0, len("TAKEN INTO CUSTODY"), 2):
    add(SFX["sfx_key"], fo + i / 24, 0.12)
if ARGS.trans == "stamp":
    ticks(RULING_START + 0.35, STAMP[1])
    add(SFX["sfx_key"], out_of(RULING_START), 0.15)
if ARGS.trans == "zoom":
    add(SFX["sfx_whoosh"], out_of(RULING_START) - 0.3, 0.45)

mix[int(SR * r0 / FPS): int(SR * r1 / FPS)].astype(np.float32).tofile(SCR / (ARGS.out + ".f32"))
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCR / (ARGS.out + ".v.mp4")), "-f", "f32le", "-ar", str(SR),
                "-ac", "1", "-i", str(SCR / (ARGS.out + ".f32")), "-af", "dynaudnorm=f=200:g=5:p=0.9:m=8,loudnorm=I=-14:TP=-1.5",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(OUT)],
               check=True)
print("done", round((r1 - r0) / FPS, 1), "s ->", OUT)
