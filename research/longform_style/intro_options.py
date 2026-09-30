"""Case-file intro options for Nathan to compare (2026-09-30). Research only - not wired into the pipeline.

Nathan, after the body-style samples: "i like the second one but i was talking about the intro lol". Same case
(8BpyYIAS6b8:5127), same Eric narration (vo_intro.mp3 + vo_words.json from the house folder), different visuals:

  1 player card   footage of him, a freeze with stat callouts, Boyd's tag, a STATE vs HIS LAWYER screen, prison bars
  2 kinetic type  the narration's key words slam on screen over flashes of the footage
  3 case board    a detective board - polaroids, index cards, red string - with a camera flying across it

Every option is preceded by the TTT sting so the handoff can be judged too. The current evidence-desk intro is
rendered beside them (sting + casefile_intro.mp4) for reference.

  python research/longform_style/intro_options.py --house "D:/Boyd Clips/house_work/<case>_house" [--only 1 2 3 0]
"""
import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--house", required=True)
ap.add_argument("--only", nargs="*", default=["0", "1", "2", "3"])
ap.add_argument("--out", default="D:/Boyd Clips/intro_options")
A_ = ap.parse_args()
HD = Path(A_.house)
OUT = Path(A_.out)
OUT.mkdir(parents=True, exist_ok=True)
BRAND = Path("D:/Boyd Clips/boyd-brand")
W, H, FPS, SR = 1920, 1080, 30, 48000
GROUND, INK, ACCENT, MUTED = (21, 24, 29), (242, 238, 227), (212, 43, 43), (168, 164, 156)
HEADF = str(ROOT / "assets/fonts/TTTHeadline-Regular.ttf")
ARCHF = str(ROOT / "assets/fonts/Archivo-Var.ttf")
_FC = {}


def F(p, s, var=None):
    k = (p, s, var)
    if k not in _FC:
        f = ImageFont.truetype(p, s)
        if var:
            try:
                f.set_variation_by_name(var)
            except Exception:  # noqa: BLE001 - a static font has no named instances
                pass
        _FC[k] = f
    return _FC[k]


def eo(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def eio(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


PLAN = json.load(open(HD / "EDIT_PLAN.json", encoding="utf-8"))
WORDS = json.load(open(HD / "vo_words.json"))
V0 = 0.8                                                   # narration starts this far into the intro
VO_LEN = WORDS[-1][2]
DUR = round(V0 + VO_LEN + 1.6, 2)


def w(word, nth=1):
    """Intro time of the nth narration word that starts with `word` (case-insensitive)."""
    k = 0
    for t, a, _ in WORDS:
        if t.lower().strip(".,").startswith(word.lower()):
            k += 1
            if k == nth:
                return V0 + a
    raise KeyError(word)


# the natural look (same curve as tools/house_longform.py LOOK "natural")
_nl = np.clip((np.arange(256, dtype=np.float32) / 255 - 0.03) / 0.95, 0, 1)
NAT = np.clip(np.round((_nl * 0.8 + _nl * _nl * (3 - 2 * _nl) * 0.2) * 255), 0, 255).astype(np.uint8)


class Clip:
    def __init__(self, path, grade=True):
        self.cap = cv2.VideoCapture(str(path))
        self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.i, self.last, self.grade = -1, None, grade

    def at(self, s):
        k = max(0, min(self.n - 1, int(round(s * FPS))))
        if k != self.i:
            if k != self.i + 1:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, k)
            ok, f = self.cap.read()
            if ok:
                f = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
                if self.grade:
                    f = cv2.LUT(f, NAT)
                self.last, self.i = Image.fromarray(f).resize((W, H), Image.LANCZOS), k
        return self.last.copy()


BG = Clip(HD / "bgclip.mp4")                              # him at the podium (source 5623 on)
BOYD = Clip(HD / "style_base_r1.mp4", grade=False)        # already graded; body 97.4-112 is Boyd full frame
BOYD_T0 = 97.4 - 76.4
FACE = (790, 560)                                         # his face in bgclip (measured on the frame)
LOGO = Image.open(BRAND / "logo_transparent.png").convert("RGBA")


def load(path, ss=None, to=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss}", "-to", f"{to}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


SFX = {k: load(BRAND / "sfx" / f"{k}.mp3") for k in ("sfx_whoosh", "sfx_boom", "sfx_paper", "sfx_key", "shutter_1",
                                                     "music_bed", "sfx_marker", "sfx_type")}


def zoom(im, cx, cy, z):
    if z <= 1.0001:
        return im
    ww, hh = W / z, H / z
    x0 = min(max(cx - ww / 2, 0), W - ww)
    y0 = min(max(cy - hh / 2, 0), H - hh)
    return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + ww, y0 + hh))


def dim(im, k, col=(0, 0, 0)):
    return Image.blend(im, Image.new("RGB", im.size, col), k)


def desat(im, k):
    g = im.convert("L").convert("RGB")
    return Image.blend(im, g, k)


def txt(d, xy, s, fnt, fill, anchor="mm", **kw):
    d.text(xy, s, font=fnt, fill=fill, anchor=anchor, **kw)


def open_from_ground(im, t, t0=0.0, d=0.45):
    """The handoff from the sting (which ends on the TTT ground): the frame opens from the centre line."""
    k = eio((t - t0) / d)
    if k >= 1:
        return im
    base = Image.new("RGB", (W, H), GROUND)
    h = int(H * k / 2)
    if h > 0:
        base.paste(im.crop((0, H // 2 - h, W, H // 2 + h)), (0, H // 2 - h))
    dd = ImageDraw.Draw(base)
    dd.rectangle((0, H // 2 - h - 3, W, H // 2 - h), fill=ACCENT)
    dd.rectangle((0, H // 2 + h, W, H // 2 + h + 3), fill=ACCENT)
    return base


def close_out(im, t, d=0.35):
    """Last beat: a hard white flash into the hearing."""
    k = eo((t - (DUR - d)) / d)
    return Image.blend(im, Image.new("RGB", (W, H), (255, 255, 255)), k * 0.85) if k > 0 else im


# ------------------------------------------------------------------ 1 player card
def callout(d, anchor_xy, box_xy, head, sub, k, red=False):
    if k <= 0:
        return
    ax, ay = anchor_xy
    bx, by = box_xy
    a = int(255 * k)
    mx = bx if bx > ax else bx
    d.line((ax, ay, ax + (mx - ax) * eo(k * 1.5), ay + (by - ay) * eo(k * 1.5)), fill=INK + (a,), width=3)
    d.ellipse((ax - 7, ay - 7, ax + 7, ay + 7), fill=ACCENT + (a,))
    if k > 0.4:
        kk = eo((k - 0.4) / 0.6)
        fh, fs = F(HEADF, 58), F(ARCHF, 26, "Bold")
        tw = max(d.textlength(head, font=fh), d.textlength(sub, font=fs)) + 48
        x0 = bx if bx > ax else max(64, bx - tw)
        d.rectangle((x0, by - 50, x0 + tw * kk, by + 50), fill=(ACCENT if red else GROUND) + (int(235 * kk),))
        if kk > 0.7:
            d.text((x0 + 24, by - 14), head, font=fh, fill=INK, anchor="lm")
            d.text((x0 + 24, by + 30), sub, font=fs, fill=(255, 255, 255) if red else MUTED, anchor="lm")


def tag(d, t, t0, head, sub, x=96, y=780):
    k = eo((t - t0) / 0.35)
    if k <= 0:
        return
    fh, fs = F(HEADF, 64), F(ARCHF, 28, "Bold")
    tw = max(d.textlength(head, font=fh), d.textlength(sub, font=fs)) + 60
    d.rectangle((x, y, x + 12, y + 120), fill=ACCENT)
    d.rectangle((x + 12, y, x + 12 + tw * k, y + 120), fill=GROUND + (235,))
    if k > 0.8:
        d.text((x + 36, y + 42), head, font=fh, fill=INK, anchor="lm")
        d.text((x + 36, y + 90), sub, font=fs, fill=MUTED, anchor="lm")


def opt1(t):
    tb, tc, tv, tr = w("judge"), w("he"), w("the"), w("if")
    freeze_t = w("man")
    if t < tb:                                           # him, then a freeze on "man"
        s = min(t, freeze_t) + 1.0
        im = BG.at(s)
        if t >= freeze_t:
            k = eo((t - freeze_t) / 0.25)
            im = zoom(desat(im, 0.35 * k), FACE[0], FACE[1], 1 + 0.12 * k)
        d = ImageDraw.Draw(im, "RGBA")
        callout(d, (FACE[0] - 110, FACE[1] - 60), (600, 300), "AGE 18", "THE DEFENDANT",
                (t - w("18")) / 0.5)
    elif t < tc:                                         # Boyd
        im = BOYD.at(BOYD_T0 + 1.0 + (t - tb))
        tag(ImageDraw.Draw(im, "RGBA"), t, tb + 0.1, "JUDGE STEPHANIE BOYD", "187TH DISTRICT COURT")
    elif t < tv:                                         # frozen him + the two charges
        im = zoom(desat(BG.at(freeze_t + 1.0), 0.35), FACE[0], FACE[1], 1.12)
        im = Image.blend(im, Image.new("RGB", (W, H), GROUND), 0.25)
        d = ImageDraw.Draw(im, "RGBA")
        callout(d, (FACE[0] - 230, FACE[1] + 260), (520, 250), "EVADING ARREST", "WITH A VEHICLE  \u00b7  3RD DEGREE FELONY",
                (t - w("evading")) / 0.5)
        callout(d, (FACE[0] - 200, FACE[1] + 380), (540, 480), "UNAUTHORIZED USE", "OF A VEHICLE  \u00b7  STATE JAIL FELONY",
                (t - w("unauthorized")) / 0.5)
        tag(d, t, tc - 0.2, "THE DEFENDANT", "PLEADS GUILTY IN BOTH CASES")
    elif t < tr:                                         # versus screen
        bg = BG.at(tv + 1.0).filter(ImageFilter.GaussianBlur(14))
        im = dim(bg, 0.55)
        d = ImageDraw.Draw(im, "RGBA")
        k = eo((t - tv) / 0.35)
        sl = int(W / 2 * k)
        d.polygon([(0, 0), (W / 2 - 80 + (sl - W / 2), 0), (W / 2 + 80 + (sl - W / 2), H), (0, H)], fill=ACCENT + (225,))
        d.polygon([(W, 0), (W / 2 - 80 + (W / 2 - sl), 0), (W / 2 + 80 + (W / 2 - sl), H), (W, H)], fill=GROUND + (235,))
        if k > 0.8:
            n10 = int(min(10, max(0, (t - w("10")) / 0.5 * 10))) if t >= w("10") else 0
            txt(d, (W / 4, 330), "THE STATE", F(HEADF, 80), (255, 255, 255))
            txt(d, (W / 4, 560), f"{n10}" if t < w("10") + 0.5 else "10", F(HEADF, 330), (255, 255, 255))
            txt(d, (W / 4, 770), "YEARS PROBATION", F(ARCHF, 36, "Bold"), (255, 255, 255))
            txt(d, (W * 3 / 4, 330), "HIS LAWYER", F(HEADF, 80), INK)
            if t >= w("seven"):
                kk = eo((t - w("seven")) / 0.3)
                txt(d, (W * 3 / 4, 560), "7", F(HEADF, int(330 * (1.6 - 0.6 * kk))), INK + (int(255 * kk),))
                txt(d, (W * 3 / 4, 770), "YEARS PROBATION", F(ARCHF, 36, "Bold"), INK + (int(255 * kk),))
            txt(d, (W / 2, H / 2), "VS", F(HEADF, 120), (255, 255, 255), stroke_width=6, stroke_fill=GROUND)
    else:                                                # the risk: bars come down
        im = zoom(desat(BG.at(tr + 1.0), 0.5), FACE[0], FACE[1], 1.12 + 0.04 * (t - tr) / (DUR - tr))
        d = ImageDraw.Draw(im, "RGBA")
        kb = eio((t - w("revoked")) / 0.6)
        for i in range(9):
            x = 110 + i * 215
            d.rectangle((x, -H + H * kb, x + 34, H * kb), fill=(12, 14, 17, 245))
        if kb > 0:
            d.rectangle((0, H * kb - 40, W, H * kb - 6), fill=(12, 14, 17, 245))
        if t >= w("10", 2):
            k = eo((t - w("10", 2)) / 0.2)
            z = 1.5 - 0.5 * k
            d.rectangle((0, 380, W, 700), fill=GROUND + (int(215 * k),))
            txt(d, (W / 2, 505), "UP TO 10 YEARS", F(HEADF, int(210 * z)), ACCENT + (int(255 * k),),
                stroke_width=4, stroke_fill=(255, 255, 255, int(255 * k)))
            txt(d, (W / 2, 640), "IN PRISON IF IT'S REVOKED", F(ARCHF, 40, "Bold"), INK + (int(255 * k),))
        elif t >= w("if"):
            txt(d, (W / 2, 160), "IF PROBATION IS REVOKED...", F(HEADF, 80), INK, stroke_width=4, stroke_fill=GROUND)
    return close_out(open_from_ground(im, t), t)


SFX1 = [("shutter_1", "man", 0.5), ("sfx_marker", "18", 0.3), ("sfx_whoosh", "judge", 0.3), ("sfx_key", "evading", 0.3),
        ("sfx_key", "unauthorized", 0.3), ("sfx_whoosh", "the", 0.4), ("sfx_boom", "seven", 0.35),
        ("sfx_paper", "revoked", 0.3), ("sfx_boom", "10#2", 0.7)]


# ------------------------------------------------------------------ 2 kinetic type
def opt2(t):
    beats = [("an", None), ("judge", "boyd"), ("he", None), ("the", None), ("his", None), ("if", None)]
    # background plate: footage under a heavy ground tint, a clean 0.35 s flash on each beat
    bt = [w(b) for b, _ in beats]
    idx = max(i for i, b in enumerate(bt) if t >= b - 0.001) if t >= bt[0] else 0
    since = t - bt[idx]
    plate = BOYD.at(BOYD_T0 + 1 + since) if idx == 1 else BG.at(min(t, 25.0) + 1.0)
    flash = since < 0.35
    im = plate if flash else Image.blend(desat(plate, 0.6), Image.new("RGB", (W, H), GROUND), 0.82)
    if flash:
        im = zoom(im, W / 2, H / 2, 1.08 - 0.08 * since / 0.35)
    d = ImageDraw.Draw(im, "RGBA")

    def pop(s, xy, size, col, t0, font=HEADF, stroke=0):
        if t < t0:
            return
        k = eo((t - t0) / 0.18)
        txt(d, xy, s, F(font, max(8, int(size * (1.3 - 0.3 * k)))), col + (int(255 * k),),
            stroke_width=stroke, stroke_fill=GROUND)

    if idx == 0:
        pop("18", (W / 2, 470), 520, INK, w("18"), stroke=6)
        pop("YEARS OLD", (W / 2, 800), 110, ACCENT, w("man"))
    elif idx == 1:
        pop("JUDGE", (W / 2, 420), 170, INK, w("judge"), stroke=6)
        pop("STEPHANIE BOYD", (W / 2, 600), 150, ACCENT, w("boyd"), stroke=6)
    elif idx == 2:
        pop("PLEADS GUILTY", (W / 2, 230), 90, MUTED, w("pleads"))
        pop("EVADING ARREST", (W / 2, 470), 170, INK, w("evading"), stroke=6)
        pop("+ UNAUTHORIZED USE OF A VEHICLE", (W / 2, 690), 96, ACCENT, w("unauthorized"), stroke=4)
    elif idx == 3:
        pop("THE STATE WANTS", (W / 2, 280), 100, MUTED, w("state"))
        pop("10 YEARS", (W / 2, 560), 300, INK, w("10"), stroke=8)
        pop("DEFERRED ADJUDICATION", (W / 2, 820), 70, ACCENT, w("deferred"))
    elif idx == 4:
        pop("HIS LAWYER", (W / 2, 300), 100, MUTED, w("lawyer"))
        pop("7", (W / 2, 590), 460, INK, w("seven"), stroke=8)
    else:
        pop("IF IT'S REVOKED", (W / 2, 260), 100, MUTED, w("revoked"))
        pop("PRISON", (W / 2, 520), 280, ACCENT, w("prison"), stroke=8)
        pop("UP TO 10 YEARS", (W / 2, 790), 150, INK, w("10", 2), stroke=6)
    im.paste(LOGO.resize((110, int(LOGO.height * 110 / LOGO.width))), (W - 170, 60),
             LOGO.resize((110, int(LOGO.height * 110 / LOGO.width))))
    return close_out(open_from_ground(im, t), t)


SFX2 = [("sfx_boom", "18", 0.35), ("sfx_whoosh", "judge", 0.35), ("sfx_whoosh", "he", 0.3), ("sfx_marker", "evading", 0.3),
        ("sfx_marker", "unauthorized", 0.3), ("sfx_whoosh", "the", 0.3), ("sfx_boom", "10", 0.4), ("sfx_whoosh", "his", 0.3),
        ("sfx_boom", "seven", 0.45), ("sfx_whoosh", "if", 0.3), ("sfx_boom", "prison", 0.5), ("sfx_boom", "10#2", 0.6)]


# ------------------------------------------------------------------ 3 case board
BW, BH = 3840, 2160


def board_bg():
    rng = np.random.default_rng(3)
    base = np.full((BH, BW, 3), (38, 34, 31), np.float32)
    n = rng.normal(0, 1, (BH // 4, BW // 4)).astype(np.float32)
    n = cv2.resize(cv2.GaussianBlur(n, (0, 0), 1.2), (BW, BH))
    base += n[..., None] * 9
    fine = rng.normal(0, 5, (BH, BW, 1)).astype(np.float32)
    base += fine
    yy, xx = np.mgrid[0:BH, 0:BW].astype(np.float32)
    vig = 1 - 0.35 * (((xx - BW / 2) / (BW / 2)) ** 2 + ((yy - BH / 2) / (BH / 2)) ** 2) / 2
    return Image.fromarray(np.clip(base * vig[..., None], 0, 255).astype(np.uint8))


def polaroid(img, cap, rot):
    ph = img.resize((560, int(560 * img.height / img.width)), Image.LANCZOS)
    ph = Image.fromarray(cv2.LUT(np.asarray(ph), NAT))
    card = Image.new("RGBA", (620, ph.height + 150), (240, 237, 228, 255))
    card.paste(ph, (30, 30))
    d = ImageDraw.Draw(card)
    d.text((310, ph.height + 90), cap, font=F(ARCHF, 34, "Bold"), fill=(40, 40, 44), anchor="mm")
    return card.rotate(rot, expand=True, resample=Image.BICUBIC)


def index_card(lines, rot, w_=760, red_line=None):
    card = Image.new("RGBA", (w_, 420), (246, 243, 232, 255))
    d = ImageDraw.Draw(card)
    for i in range(6):
        d.line((0, 110 + i * 52, w_, 110 + i * 52), fill=(160, 190, 220, 255), width=2)
    d.line((0, 80, w_, 80), fill=(220, 120, 120, 255), width=3)
    y = 40
    for i, (s, sz) in enumerate(lines):
        d.text((36, y), s, font=F(ARCHF, sz, "Bold"), fill=(35, 35, 40), anchor="lm")
        y += sz + 34
    if red_line is not None:
        d.ellipse((20, red_line - 40, w_ - 20, red_line + 40), outline=ACCENT + (255,), width=6)
    return card.rotate(rot, expand=True, resample=Image.BICUBIC)


def sticky(lines, rot, col=(250, 214, 80)):
    c = Image.new("RGBA", (420, 380), col + (255,))
    d = ImageDraw.Draw(c)
    y = 110
    for s, sz in lines:
        d.text((210, y), s, font=F(ARCHF if sz < 80 else HEADF, sz, "Bold" if sz < 80 else None), fill=(30, 30, 34),
               anchor="mm")
        y += sz + 30
    return c.rotate(rot, expand=True, resample=Image.BICUBIC)


def shadowed(item):
    sh = Image.new("RGBA", (item.width + 60, item.height + 60), (0, 0, 0, 0))
    a = item.getchannel("A").point(lambda v: int(v * 0.55))
    sh.paste((0, 0, 0, 255), (30 + 14, 30 + 18), a)
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    sh.alpha_composite(item, (30, 30))
    return sh


def pin(d, x, y):
    d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=ACCENT + (255,))
    d.ellipse((x - 6, y - 10, x + 2, y - 2), fill=(255, 190, 190, 255))


def build_board():
    face = Image.open(HD / "still_face.jpg").convert("RGB")
    boyd = Image.open(HD / "still_boyd.jpg").convert("RGB")
    items = [  # (appear time, image, centre on the board, pin offset from the item's top-centre)
        (w("18") - 0.3, shadowed(polaroid(face, "THE DEFENDANT, 18", -4)), (900, 820)),
        (w("judge"), shadowed(polaroid(boyd, "JUDGE STEPHANIE BOYD", 3)), (2850, 700)),
        (w("evading"), shadowed(index_card([("CAUSE 3789", 30), ("EVADING ARREST", 54), ("WITH A VEHICLE", 54),
                                            ("3RD DEGREE FELONY \u00b7 2 TO 10 YRS", 30)], 2)), (1250, 1640)),
        (w("unauthorized"), shadowed(index_card([("CAUSE 3800", 30), ("UNAUTHORIZED USE", 54), ("OF A VEHICLE", 54),
                                                 ("STATE JAIL FELONY \u00b7 180 DAYS TO 2 YRS", 30)], -3)), (2150, 1760)),
        (w("state"), shadowed(sticky([("THE STATE", 40), ("10 YRS", 120)], 4)), (2950, 1500)),
        (w("lawyer"), shadowed(sticky([("HIS LAWYER", 40), ("7 YRS", 120)], -5, (140, 205, 235))), (3420, 1720)),
    ]
    strings = [(w("judge") + 0.3, 0, 1), (w("evading") + 0.3, 0, 2), (w("unauthorized") + 0.3, 2, 3),
               (w("state") + 0.3, 1, 4), (w("lawyer") + 0.3, 4, 5)]
    return items, strings


BOARD = None
CAM = []                                                  # (time, cx, cy, zoom) on the 3840 board


def opt3(t):
    global BOARD, CAM
    if BOARD is None:
        BOARD = (board_bg(), *build_board())
        CAM = [(0.0, 900, 820, 2.2), (w("judge") - 0.2, 900, 820, 2.0), (w("judge") + 0.5, 2850, 700, 2.1),
               (w("he"), 2850, 700, 2.0), (w("evading") + 0.3, 1400, 1600, 1.7), (w("unauthorized") + 0.5, 1800, 1650, 1.6),
               (w("the") - 0.1, 2000, 1500, 1.5), (w("state") + 0.5, 3000, 1550, 1.7), (w("lawyer") + 0.6, 3200, 1620, 1.7),
               (w("if"), 1920, 1080, 1.05), (DUR, 1920, 1080, 1.0)]
    bg, items, strings = BOARD
    can = bg.convert("RGBA").copy()
    d = ImageDraw.Draw(can, "RGBA")
    pins = []
    for t0, im, (cx, cy) in items:
        pins.append((cx, cy - im.height // 2 + 70))
        if t < t0:
            continue
        k = eo((t - t0) / 0.3)
        s = 1.15 - 0.15 * k
        it = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS) if s != 1 else im
        if k < 1:
            it.putalpha(it.getchannel("A").point(lambda v, k=k: int(v * k)))
        can.alpha_composite(it, (int(cx - it.width / 2), int(cy - it.height / 2)))
    for t0, a, b in strings:
        if t < t0:
            continue
        k = eo((t - t0) / 0.5)
        (x0, y0), (x1, y1) = pins[a], pins[b]
        pts = [(x0 + (x1 - x0) * u * k, y0 + (y1 - y0) * u * k + 60 * math.sin(math.pi * u) * k) for u in np.linspace(0, 1, 24)]
        d.line(pts, fill=(200, 30, 30, 255), width=7)
    for i, (t0, im, (cx, cy)) in enumerate(items):
        if t >= t0:
            pin(d, *pins[i])
    if t >= w("revoked"):                                  # the stamp across the board
        k = eo((t - w("revoked")) / 0.25)
        can.alpha_composite(Image.new("RGBA", (BW, BH), (10, 10, 12, int(150 * k))))
        st = Image.new("RGBA", (2000, 520), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sd.rectangle((10, 10, 1990, 510), outline=ACCENT + (255,), width=18)
        sd.rectangle((28, 28, 1972, 492), fill=(20, 20, 24, 200))
        sd.text((1000, 190), "IF REVOKED", font=F(HEADF, 150), fill=ACCENT + (255,), anchor="mm")
        if t >= w("10", 2):
            sd.text((1000, 380), "UP TO 10 YEARS IN PRISON", font=F(HEADF, 130), fill=ACCENT + (255,), anchor="mm")
        st = st.rotate(-6, expand=True, resample=Image.BICUBIC)
        s = 1.4 - 0.4 * k
        st = st.resize((int(st.width * s), int(st.height * s)), Image.LANCZOS)
        st.putalpha(st.getchannel("A").point(lambda v: int(v * 0.92 * k)))
        can.alpha_composite(st, (int(1920 - st.width / 2), int(1150 - st.height / 2)))
    # the camera
    for (ta, xa, ya, za), (tb, xb, yb, zb) in zip(CAM, CAM[1:]):
        if ta <= t <= tb:
            u = eio((t - ta) / max(1e-6, tb - ta))
            cx, cy, z = xa + (xb - xa) * u, ya + (yb - ya) * u, za + (zb - za) * u
            break
    else:
        cx, cy, z = CAM[-1][1:]
    vw, vh = BW / (2 * z) * 2 / 2 * 1.0, BH / (2 * z) * 2 / 2 * 1.0
    vw, vh = BW / z, BH / z
    x0 = min(max(cx - vw / 2, 0), BW - vw)
    y0 = min(max(cy - vh / 2, 0), BH - vh)
    im = can.convert("RGB").resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + vw, y0 + vh))
    return close_out(open_from_ground(im, t), t)


SFX3 = [("sfx_paper", "18", 0.35), ("sfx_whoosh", "judge", 0.25), ("sfx_paper", "judge", 0.3),
        ("sfx_paper", "evading", 0.3), ("sfx_paper", "unauthorized", 0.3), ("sfx_paper", "state", 0.3),
        ("sfx_paper", "lawyer", 0.3), ("sfx_whoosh", "if", 0.3), ("sfx_boom", "revoked", 0.5), ("sfx_boom", "10#2", 0.45)]


# ------------------------------------------------------------------ render
def sfx_time(key):
    k, _, n = key.partition("#")
    return w(k, int(n) if n else 1)


def render(name, fn, sfx):
    vtmp = OUT / f"_v_{name}.mp4"
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(vtmp)], stdin=subprocess.PIPE)
    for n in range(int(DUR * FPS)):
        enc.stdin.write(fn(n / FPS).convert("RGB").tobytes())
    enc.stdin.close()
    enc.wait()
    n = int(DUR * SR)
    mix = np.zeros(n, np.float32)
    vo = load(HD / "vo_intro.mp3")
    i = int(V0 * SR)
    mix[i:i + len(vo)] += vo[: n - i] / (np.abs(vo).max() + 1e-6) * 0.8
    bed = SFX["music_bed"]
    bed = np.resize(bed / (np.abs(bed).max() + 1e-6), n) * 0.08
    bed[: int(SR * 0.6)] *= np.linspace(0, 1, int(SR * 0.6))
    bed[-int(SR * 0.4):] *= np.linspace(1, 0, int(SR * 0.4))
    mix += bed
    for snd, key, vol in sfx:
        x = SFX[snd] / (np.abs(SFX[snd]).max() + 1e-6)
        j = int(sfx_time(key) * SR)
        mix[j:j + len(x)] += x[: n - j] * vol * 0.45
    x = SFX["sfx_whoosh"] / (np.abs(SFX["sfx_whoosh"]).max() + 1e-6)
    j = int((DUR - 0.45) * SR)
    mix[j:j + len(x)] += x[: n - j] * 0.3
    mix.astype(np.float32).tofile(OUT / f"_a_{name}.f32")
    body = OUT / f"_intro_{name}.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(vtmp), "-f", "f32le", "-ar", str(SR), "-ac", "1",
                    "-i", str(OUT / f"_a_{name}.f32"), "-af", "loudnorm=I=-14:TP=-2", "-c:v", "copy", "-c:a", "aac",
                    "-ar", "48000", "-ac", "2", "-shortest", str(body)], check=True)
    with_sting(body, OUT / f"intro_{name}.mp4")
    for p in (vtmp, OUT / f"_a_{name}.f32", body):
        p.unlink()
    print("done", OUT / f"intro_{name}.mp4")


def with_sting(intro, out):
    sting = BRAND / "sting_topple.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(sting), "-i", str(intro), "-filter_complex",
                    "[0:v]scale=1920:1080,fps=30,format=yuv420p,setsar=1[v0];[1:v]fps=30,format=yuv420p,setsar=1[v1];"
                    "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
                    "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
                    "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                    "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    str(out)], check=True)


if __name__ == "__main__":
    for o in A_.only:
        if o == "0":
            with_sting(HD / "casefile_intro.mp4", OUT / "intro_0_current.mp4")
            print("done", OUT / "intro_0_current.mp4")
        else:
            render({"1": "1_playercard", "2": "2_kinetic", "3": "3_caseboard"}[o],
                   {"1": opt1, "2": opt2, "3": opt3}[o], {"1": SFX1, "2": SFX2, "3": SFX3}[o])
