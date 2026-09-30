"""Three editing-style samples on the same stretch of one case, for Nathan to compare (2026-09-30).

Nathan: "i dont want you to lock in anything yet i want to actually see you make them in multiple styles and then i
could compare them". Research only - nothing here is wired into the pipeline.

  A  sharper story    beat labels, a frozen Boyd quote card, a tension pause before the sentence, an animated
                      "what deferred adjudication means" explainer
  B  entertaining     red-keyword captions, a live case tally, punch-in zooms, a rewind + side-by-side replay of his
                      two answers, a slammed "8 YEARS"
  C  documentary      chapter cards, 2.35:1 letterbox with a hearing clock, a HE SAID / MOMENTS LATER receipts panel,
                      a low drone that cuts to silence before the sentence, a clean sentence lower third

Footage: the house renderer's own video stage (natural look, no overlays) for two body ranges, rendered first:
  python tools/house_longform.py video --range 76.4 133.8 --out style_base_r1.mp4 --plan PLAN
  python tools/house_longform.py video --range 349.4 367.0 --out style_base_r2.mp4 --plan PLAN
Then:  python research/longform_style/style_samples.py --plan PLAN [--only A B C]
"""
import argparse
import contextlib
import io
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--plan", required=True)
ap.add_argument("--only", nargs="*", default=["A", "B", "C"])
ap.add_argument("--out", default="D:/Boyd Clips/style_samples")
A_ = ap.parse_args()

# the renderer's own timing, captions, fonts and colours (its plan stage, output swallowed)
sys.argv = ["house_longform.py", "plan", "--plan", A_.plan]
G = {"__name__": "__main__", "__file__": str(ROOT / "tools/house_longform.py")}
with contextlib.redirect_stdout(io.StringIO()):
    try:
        exec(compile((ROOT / "tools/house_longform.py").read_text(encoding="utf-8"), "house_longform.py", "exec"), G)
    except SystemExit:
        pass
W, H, FPS, SR = 1920, 1080, 30, 48000
F, HEAD, ARCH = G["F"], G["HEAD"], G["ARCH"]
GROUND, INK, ACCENT, MUTED = G["GROUND"], G["INK"], G["ACCENT"], G["MUTED"]
SEGS, OFFSET, SRC, out_of = G["SEGS"], G["OFFSET"], G["SRC"], G["out_of"]
SCR = Path(A_.plan).resolve().parent
OUT = Path(A_.out)
OUT.mkdir(parents=True, exist_ok=True)
BRAND = Path("D:/Boyd Clips/boyd-brand")
SUBS = [(out_of(a), out_of(b), t) for a, b, t in G["subs"]]
CASE_START = 5127.0                                   # the case is called at source 5127 (hearing clock for style C)
R1, R2 = (76.4, 133.8), (349.4, 367.0)


def eo(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def load(path, ss=None, to=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


def body_audio(b0, b1):
    """Hearing audio for body seconds [b0, b1), rebuilt from the renderer's kept segments (silences trimmed)."""
    out, cum = [], 0.0
    for a, b in SEGS:
        n = int(round((b - a) * FPS)) / FPS
        lo, hi = max(b0, cum), min(b1, cum + n)
        if hi > lo:
            x = load(SRC, a + (lo - cum) - OFFSET, a + (hi - cum) - OFFSET)[: int((hi - lo) * SR)]
            f = min(len(x) // 2, int(SR * 0.02))
            if f:
                x[:f] *= np.linspace(0, 1, f)
                x[-f:] *= np.linspace(1, 0, f)
            out.append(x)
        cum += n
    x = np.concatenate(out) if out else np.zeros(0, np.float32)
    need = int(round((b1 - b0) * FPS)) * SR // FPS
    return np.pad(x, (0, max(0, need - len(x))))[:need]


SFX = {k: load(BRAND / "sfx" / f"{k}.mp3") for k in ("sfx_whoosh", "sfx_boom", "sfx_paper", "sfx_key", "shutter_1",
                                                     "music_bed", "sfx_marker")}
LOGO = Image.open(BRAND / "logo_transparent.png").convert("RGBA")
_lw = int(W * 0.06)
LOGO = LOGO.resize((_lw, int(LOGO.height * _lw / LOGO.width)), Image.LANCZOS)
LOGO.putalpha(LOGO.getchannel("A").point(lambda v: int(v * 0.55)))


class Src:
    """Frames of one base clip by body time (sequential reads, seeks when asked to jump)."""

    def __init__(self, path, b0):
        self.cap, self.b0, self.i, self.last = cv2.VideoCapture(str(path)), b0, -1, None
        self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))

    def get(self, bt):
        k = max(0, min(self.n - 1, int(round((bt - self.b0) * FPS))))
        if k != self.i:
            if k != self.i + 1:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, k)
            ok, f = self.cap.read()
            if ok:
                self.last, self.i = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), k
        return self.last.copy()


def src_for(bt):
    return S1 if bt < 300 else S2


# ---------------- pieces: each gives (frame, body time or None) per local time, and its audio ----------------
def seg(b0, b1):
    return {"dur": b1 - b0, "frame": lambda t: (src_for(b0).get(b0 + t), b0 + t), "audio": lambda: body_audio(b0, b1)}


def freeze(bt, dur, audio=None):
    return {"dur": dur, "frame": lambda t: (src_for(bt).get(bt), None),
            "audio": lambda: audio if audio is not None else np.zeros(int(round(dur * FPS)) * SR // FPS, np.float32)}


def card(dur, draw):
    def fr(t):
        im = Image.new("RGB", (W, H), GROUND)
        draw(im, t)
        return im, None
    return {"dur": dur, "frame": fr, "card": True,
            "audio": lambda: np.zeros(int(round(dur * FPS)) * SR // FPS, np.float32)}


def text_c(d, xy, s, fnt, fill, anchor="mm", **kw):
    d.text(xy, s, font=fnt, fill=fill, anchor=anchor, **kw)


def watermark(im):
    im.paste(LOGO, (W - 64 - LOGO.width, 64), LOGO)


def zoom(im, cx, cy, z):
    """Scale about (cx, cy) by z, keep the frame filled."""
    if z <= 1.0001:
        return im
    w, h = W / z, H / z
    x0 = min(max(cx - w / 2, 0), W - w)
    y0 = min(max(cy - h / 2, 0), H - h)
    return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + w, y0 + h))


def wrap(d, s, fnt, width):
    out, cur = [], ""
    for w_ in s.split():
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=fnt) > width and cur:
            out.append(cur)
            cur = w_
        else:
            cur = t
    return out + ([cur] if cur else [])


def sub_at(bt):
    for a, b, t in SUBS:
        if a <= bt < b:
            return t
    return None


def caps_plain(im, bt, size=50, keywords=()):
    """The house caption: Archivo Bold, white with a dark outline; keywords in red (style B)."""
    t = sub_at(bt) if bt is not None else None
    if not t:
        return
    d = ImageDraw.Draw(im)
    fnt = F(ARCH, size, "Bold")
    words = t.split()
    widths = [d.textlength(w_ + " ", font=fnt) for w_ in words]
    x = W / 2 - (sum(widths) - d.textlength(" ", font=fnt)) / 2
    for w_, ww in zip(words, widths):
        red = w_.strip(".,?!").lower() in keywords
        d.text((x, G["SUB_Y"]), w_, font=fnt, fill=ACCENT if red else (255, 255, 255), anchor="lm",
               stroke_width=4 if red else 3, stroke_fill=(255, 255, 255) if red else (0, 0, 0))
        x += ww


# ---------------- style A: sharper story ----------------
def kicker(im, label, t, t0, t1):
    if not (t0 <= t < t1):
        return
    k = eo((t - t0) / 0.35) * eo((t1 - t) / 0.3)
    d = ImageDraw.Draw(im, "RGBA")
    fnt = F(HEAD, 46)
    tw = d.textlength(label, font=fnt)
    x = 96 - (1 - k) * (tw + 80)
    d.rectangle((x, 96, x + 14, 158), fill=ACCENT)
    d.rectangle((x + 14, 96, x + 44 + tw, 158), fill=GROUND + (235,))
    d.text((x + 30, 127), label, font=fnt, fill=INK, anchor="lm")


def quote_card(im, t, q, who):
    k = eo(t / 0.4)
    im.paste(Image.blend(im, Image.new("RGB", (W, H), (0, 0, 0)), 0.55 * k))
    d = ImageDraw.Draw(im, "RGBA")
    fnt = F(HEAD, 92)
    lines = wrap(d, q, fnt, 1300)
    y = H / 2 - len(lines) * 55 + (1 - k) * 30
    d.text((W / 2 - 700, y - 60), "\u201c", font=F(HEAD, 200), fill=ACCENT + (int(255 * k),), anchor="lm")
    for ln in lines:
        d.text((W / 2, y), ln, font=fnt, fill=INK + (int(255 * k),), anchor="mm")
        y += 110
    d.text((W / 2, y + 20), who, font=F(ARCH, 34, "Bold"), fill=MUTED + (int(255 * k),), anchor="mm")


def banner(im, t, t0, t1, s, y=96):
    if not (t0 <= t < t1):
        return
    k = eo((t - t0) / 0.3) * eo((t1 - t) / 0.3)
    d = ImageDraw.Draw(im, "RGBA")
    fnt = F(HEAD, 60)
    tw = d.textlength(s, font=fnt)
    w = (tw + 60) * k
    d.rectangle((96, y, 96 + w, y + 88), fill=ACCENT + (240,))
    if k > 0.6:
        d.text((126, y + 45), s, font=fnt, fill=(255, 255, 255), anchor="lm")


def explainer(im, t, t0, t1):
    """What 8 years deferred adjudication means, drawn as a road that forks."""
    if not (t0 <= t < t1):
        return
    lt = t - t0
    k = eo(lt / 0.4) * eo((t1 - t) / 0.3)
    x0, y0, x1, y1 = 1100, 520, 1856, 900
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((x0, y0, x1, y1), fill=GROUND + (int(235 * k),))
    d.rectangle((x0, y0, x0 + 10, y1), fill=ACCENT + (int(255 * k),))
    a = int(255 * k)
    d.text((x0 + 40, y0 + 42), "WHAT 8 YEARS DEFERRED MEANS", font=F(ARCH, 30, "Bold"), fill=MUTED + (a,), anchor="lm")
    # the road: 8 years of probation, filling left to right
    p = eo((lt - 0.3) / 1.4)
    bx0, bx1, by = x0 + 40, x0 + 300, y0 + 205
    d.rounded_rectangle((bx0, by - 18, bx1, by + 18), 18, fill=(60, 64, 72, a))
    d.rounded_rectangle((bx0, by - 18, bx0 + (bx1 - bx0) * p, by + 18), 18, fill=INK + (a,))
    d.text((bx0, by + 50), "8 YEARS PROBATION", font=F(ARCH, 28, "Bold"), fill=INK + (a,), anchor="lm")
    # the fork
    q = eo((lt - 1.6) / 0.6)
    if q > 0:
        fx = bx1 + 20
        for (dy, col, head, sub) in ((-70, INK, "FINISHES CLEAN", "no conviction"),
                                     (70, ACCENT, "VIOLATES IT", "up to 10 years in prison")):
            ex, ey = fx + 70 * q, by + dy * q
            d.line((fx, by, ex, ey), fill=col + (int(a * q),), width=8)
            d.text((ex + 18, ey - 16), head, font=F(HEAD, 36), fill=col + (int(a * q),), anchor="lm")
            d.text((ex + 18, ey + 20), sub, font=F(ARCH, 24), fill=MUTED + (int(a * q),), anchor="lm")


def style_A():
    q = "I don't know what the world is coming to."
    pieces = [seg(*R1),
              dict(freeze(131.1, 3.2), draw=lambda im, t: quote_card(im, t, q.upper(), "JUDGE STEPHANIE BOYD")),
              card(1.2, lambda im, t: text_c(ImageDraw.Draw(im), (W / 2, H / 2), "LATER IN THE HEARING",
                                               F(ARCH, 40, "Bold"), MUTED)),
              seg(349.4, 354.3),
              dict(freeze(354.3, 1.4), draw=lambda im, t: im.paste(zoom(im, 800, 500, 1 + 0.05 * t / 1.4))),
              seg(354.3, R2[1])]

    def ovl(im, bt):
        if bt is None:
            return
        kicker(im, "HIS STORY", bt, 77.5, 85.6)
        kicker(im, "THE TRUTH", bt, 91.3, 97.6)
        banner(im, bt, 355.8, 360.0, "8 YEARS DEFERRED ADJUDICATION")
        explainer(im, bt, 360.2, 367.0)
        caps_plain(im, bt)
    sfx = [("shutter_1", "quote", 0.0, 0.5), ("sfx_whoosh", "later", 0.0, 0.3), ("sfx_boom", "pause_end", 0.0, 0.55),
           ("sfx_key", "k1", 0.0, 0.2), ("sfx_key", "k2", 0.0, 0.2), ("sfx_paper", "expl", 0.0, 0.35)]
    marks = {"k1": ("body", 77.5), "k2": ("body", 91.3), "expl": ("body", 360.2)}
    return pieces, ovl, sfx, marks, None


# ---------------- style B: entertaining ----------------
KEYS_B = {"stolen", "joyriding", "idea", "bought", "minors", "instagram", "18", "8", "years", "younger", "world"}
TALLY = [(84.0, "HIS STORY", "JOYRIDING"), (94.6, "THE TRUTH", "KNEW IT WAS STOLEN"), (115.5, "SELLERS", "MINORS"),
         (117.6, "BOUGHT ON", "INSTAGRAM"), (123.6, "HIS AGE", "18"), (358.2, "SENTENCE", "8 YRS DEFERRED")]


def tally(im, bt, strike_at=94.6):
    rows = [r for r in TALLY if bt >= r[0]]
    if not rows:
        return
    d = ImageDraw.Draw(im, "RGBA")
    x0, y0, rh = 96, 96, 40
    d.rectangle((x0, y0, x0 + 470, y0 + 44), fill=ACCENT + (240,))
    d.text((x0 + 18, y0 + 23), "CASE TALLY", font=F(HEAD, 34), fill=(255, 255, 255), anchor="lm")
    for i, (t0, k, v) in enumerate(rows):
        y = y0 + 44 + i * rh
        a = eo((bt - t0) / 0.25)
        d.rectangle((x0, y, x0 + 470, y + rh), fill=GROUND + (int(230 * a),))
        d.text((x0 + 20, y + rh / 2), k, font=F(ARCH, 20, "Bold"), fill=MUTED + (int(255 * a),), anchor="lm")
        d.text((x0 + 170, y + rh / 2), v, font=F(ARCH, 26, "Bold"), fill=INK + (int(255 * a),), anchor="lm")
        cur = bt
        if v == "JOYRIDING" and cur >= strike_at:
            s = eo((cur - strike_at) / 0.3)
            tw = d.textlength(v, font=F(ARCH, 26, "Bold"))
            d.line((x0 + 166, y + rh / 2, x0 + 166 + (tw + 8) * s, y + rh / 2), fill=ACCENT + (255,), width=6)


def vhs(im, t, label):
    a = np.asarray(im).astype(np.int16)
    a[::4] = (a[::4] * 0.6).astype(np.int16)
    sh = int(18 * math.sin(t * 40))
    a[:, :, 0] = np.roll(a[:, :, 0], sh, 1)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.text((110, 110), label, font=F(HEAD, 80), fill=(255, 255, 255), anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
    return im


def rewind(b_from, b_to, dur):
    def fr(t):
        bt = b_from - (b_from - b_to) * (t / dur)
        return vhs(src_for(bt).get(bt), t, "\u25c0\u25c0 REWIND"), None
    return {"dur": dur, "frame": fr, "audio": lambda: np.zeros(int(round(dur * FPS)) * SR // FPS, np.float32)}


def split_replay():
    """His two answers side by side: the left one plays, then the right one."""
    La, Lb, Ra, Rb = 83.3, 85.6, 94.0, 96.0
    l_d, r_d, hold = Lb - La, Rb - Ra, 1.6
    dur = l_d + r_d + hold
    pw, ph = 900, 506
    ya = 250

    def fr(t):
        im = Image.new("RGB", (W, H), GROUND)
        d = ImageDraw.Draw(im, "RGBA")
        lt = min(t, l_d)
        rt = 0 if t < l_d else min(t - l_d, r_d)
        left = S1.get(La + lt).resize((pw, ph), Image.LANCZOS)
        right = S1.get(Ra + rt).resize((pw, ph), Image.LANCZOS)
        if t >= l_d and t < l_d + r_d:
            left = Image.blend(left, Image.new("RGB", left.size, (0, 0, 0)), 0.5)
        if t < l_d:
            right = Image.blend(right, Image.new("RGB", right.size, (0, 0, 0)), 0.5)
        im.paste(left, (40, ya))
        im.paste(right, (W - 40 - pw, ya))
        for x, lab, line, on in ((40, "HIS FIRST ANSWER", "\u201cIt was just joyriding.\u201d", True),
                                 (W - 40 - pw, "10 SECONDS LATER", "\u201cI knew that it was stolen.\u201d", t >= l_d)):
            d.rectangle((x, ya - 70, x + pw, ya - 8), fill=(ACCENT if x > 100 else (60, 64, 72)) + (255,))
            d.text((x + 24, ya - 39), lab, font=F(HEAD, 44), fill=(255, 255, 255), anchor="lm")
            if on:
                d.text((x + pw / 2, ya + ph + 60), line, font=F(ARCH, 44, "Bold"), fill=INK, anchor="mm")
        if t >= l_d + r_d:
            k = eo((t - l_d - r_d) / 0.3)
            text_c(d, (W / 2, 120), "SAME HEARING.", F(HEAD, 70), INK + (int(255 * k),))
        return im, None

    def au():
        x = np.concatenate([body_audio(La, Lb), body_audio(Ra, Rb)])
        return np.pad(x, (0, int(round(dur * FPS)) * SR // FPS - len(x)))
    return {"dur": dur, "frame": fr, "audio": au}


def slam(im, bt, t0, t1, s):
    if not (t0 <= bt < t1):
        return im
    lt = bt - t0
    z = 1.8 - 0.8 * eo(lt / 0.18)
    k = eo((t1 - bt) / 0.25)
    shake = (int(14 * math.sin(lt * 90) * max(0, 1 - lt / 0.35)), int(10 * math.cos(lt * 70) * max(0, 1 - lt / 0.35)))
    im = im.transform(im.size, Image.AFFINE, (1, 0, -shake[0], 0, 1, -shake[1]))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    fnt = F(HEAD, int(210 * z))
    d.text((520, 250), s, font=fnt, fill=ACCENT + (int(255 * k),), anchor="mm", stroke_width=int(8 * z),
           stroke_fill=(255, 255, 255, int(255 * k)))
    im.paste(lay, (0, 0), lay)
    return im


def style_B():
    pieces = [seg(R1[0], 96.2), rewind(96.2, 83.3, 0.9), split_replay(), seg(96.2, R1[1]),
              card(1.0, lambda im, t: text_c(ImageDraw.Draw(im), (W / 2 + 30 * math.sin(t * 20), H / 2),
                                               "\u25b6\u25b6 SKIP TO THE SENTENCE", F(HEAD, 90), INK)),
              seg(*R2)]

    def ovl(im, bt):
        if bt is None:
            return im
        if 94.2 <= bt < 96.2:                                   # punch in on his admission
            im = zoom(im, 820, 470, 1 + 0.22 * eo((bt - 94.2) / 0.2))
        if 129.4 <= bt < 131.6:                                 # punch in on Boyd's panel in the two-shot
            im = zoom(im, 1450, 470, 1 + 0.45 * eo((bt - 129.4) / 0.2))
        im = slam(im, bt, 355.9, 358.2, "8 YEARS")
        if not 355.9 <= bt < 358.2:                             # the slam owns the corner; the tally returns after
            tally(im, bt)
        caps_plain(im, bt, 54, KEYS_B)
        return im
    sfx = [("sfx_whoosh", "rw", 0.0, 0.45), ("sfx_marker", "split2", 0.0, 0.4), ("sfx_whoosh", "z2", 0.0, 0.35),
           ("sfx_whoosh", "skip", 0.0, 0.45), ("sfx_boom", "slam", 0.0, 0.8), ("sfx_key", "strike", 0.0, 0.3),
           ("sfx_marker", "t3", 0.0, 0.25), ("sfx_marker", "t4", 0.0, 0.25), ("sfx_marker", "t5", 0.0, 0.25)]
    marks = {"z2": ("body", 129.4), "slam": ("body", 355.9), "strike": ("body", 94.6),
             "t3": ("body", 115.5), "t4": ("body", 117.6), "t5": ("body", 123.6)}
    return pieces, ovl, sfx, marks, None


# ---------------- style C: documentary ----------------
BAR = int((H - W / 2.35) / 2)


def chapter(num, title):
    def dr(im, t):
        d = ImageDraw.Draw(im, "RGBA")
        k = eo(t / 0.6) * eo((2.2 - t) / 0.4)
        text_c(d, (W / 2, H / 2 - 70), f"CHAPTER {num}", F(ARCH, 30, "Bold"), MUTED + (int(255 * k),))
        text_c(d, (W / 2, H / 2 + 10), title, F(HEAD, 120), INK + (int(255 * k),))
        d.rectangle((W / 2 - 60 * k, H / 2 + 90, W / 2 + 60 * k, H / 2 + 94), fill=ACCENT + (int(255 * k),))
    return card(2.2, dr)


def letterbox(im, bt):
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((0, 0, W, BAR), fill=(0, 0, 0))
    d.rectangle((0, H - BAR, W, H), fill=(0, 0, 0))
    d.text((80, BAR / 2), "187TH DISTRICT COURT  \u00b7  BEXAR COUNTY, TEXAS", font=F(ARCH, 24, "Bold"),
           fill=MUTED, anchor="lm")
    if bt is not None:
        src = G["SRC_T"][min(len(G["SRC_T"]) - 1, int(bt * FPS))]
        s = max(0, src - CASE_START)
        d.text((W - 80, BAR / 2), f"HEARING  {int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d}",
               font=F(COUR_F, 26), fill=(230, 226, 216), anchor="rm")
        d.ellipse((W - 400, BAR / 2 - 7, W - 386, BAR / 2 + 7), fill=ACCENT if int(bt * 2) % 2 else (90, 20, 20))
    t = sub_at(bt) if bt is not None else None
    if t:
        d.text((W / 2, H - BAR / 2), t, font=F(ARCH, 40, "Medium"), fill=(240, 237, 228), anchor="mm")


COUR_F = G["COUR"]


def receipts(im, bt, t0, t1):
    """The footage steps left; the two answers sit on the right like evidence."""
    if not (t0 <= bt < t1):
        return im
    k = eo((bt - t0) / 0.5) * eo((t1 - bt) / 0.5)
    s = 1 - 0.42 * k
    small = im.resize((int(W * s), int(H * s)), Image.LANCZOS)
    base = Image.new("RGB", (W, H), GROUND)
    base.paste(small, (int(80 * k), int((H - H * s) / 2)))
    d = ImageDraw.Draw(base, "RGBA")
    x = 80 + W * 0.58 + 60
    a = int(255 * k)
    lt = bt - t0
    d.text((x, 330), "HE SAID", font=F(ARCH, 26, "Bold"), fill=MUTED + (a,), anchor="lm")
    d.text((x, 385), "\u201cIt was just joyriding.\u201d", font=F(HEAD, 54), fill=(170, 166, 158, a), anchor="lm")
    k2 = eo((lt - 1.2) / 0.5)
    if k2 > 0:
        d.line((x, 450, x + 640 * k2, 450), fill=(80, 84, 92, a), width=2)
        d.text((x, 500), "12 SECONDS LATER", font=F(ARCH, 26, "Bold"), fill=ACCENT + (int(a * k2),), anchor="lm")
        d.text((x, 560), "\u201cI knew that it", font=F(HEAD, 60), fill=INK + (int(a * k2),), anchor="lm")
        d.text((x, 630), "was stolen.\u201d", font=F(HEAD, 60), fill=INK + (int(a * k2),), anchor="lm")
    return base


def lower_third(im, bt, t0, t1):
    if not (t0 <= bt < t1):
        return
    d = ImageDraw.Draw(im, "RGBA")
    k = eo((bt - t0) / 0.5) * eo((t1 - bt) / 0.4)
    x, y = 110, BAR + 70
    d.rectangle((x - 20, y - 16, x + 760, y + 206), fill=GROUND + (int(200 * k),))   # readable over a bright ceiling
    d.rectangle((x, y, x + 5, y + 190), fill=ACCENT + (int(255 * k),))
    d.text((x + 30, y + 18), "THE SENTENCE", font=F(ARCH, 24, "Bold"), fill=MUTED + (int(255 * k),), anchor="lm")
    rows = [(0.0, "8 years deferred adjudication", 50, INK), (2.6, "200 hours of community service", 34, INK),
            (4.4, "If revoked: up to 10 years in prison", 30, (190, 186, 178))]
    yy = y + 70
    for t_, s_, sz, col in rows:
        a = eo((bt - t0 - t_) / 0.4) * k
        if a > 0:
            d.text((x + 30, yy), s_, font=F(ARCH, sz, "Bold"), fill=col + (int(255 * a),), anchor="lm",
                   stroke_width=2, stroke_fill=(0, 0, 0, int(160 * a)))
        yy += sz + 22


def style_C():
    pieces = [chapter("TWO", "THE STOLEN CAR"), seg(*R1), chapter("FOUR", "THE SENTENCE"), seg(349.4, 354.2),
              freeze(354.2, 0.9), seg(354.2, R2[1])]

    def ovl(im, bt):
        if bt is None:
            return im
        im = receipts(im, bt, 96.3, 105.0)
        lower_third(im, bt, 355.8, 367.0)
        letterbox(im, bt)
        return im
    sfx = [("sfx_paper", "rc", 0.0, 0.3), ("sfx_boom", "ch2", 0.0, 0.25), ("sfx_boom", "sent", 0.0, 0.35)]
    marks = {"rc": ("body", 96.3), "sent": ("body", 354.2)}
    return pieces, ovl, sfx, marks, "drone"


# ---------------- render ----------------
def build(name, spec):
    pieces, ovl, sfx, marks, bed = spec
    path = OUT / f"style_{name}.mp4"
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(OUT / f"_v_{name}.mp4")], stdin=subprocess.PIPE)
    T, starts, body_to_global, audio = 0.0, [], [], []
    for pc in pieces:
        starts.append(T)
        n = int(round(pc["dur"] * FPS))
        for j in range(n):
            im, bt = pc["frame"](j / FPS)
            if bt is not None:
                body_to_global.append((bt, T + j / FPS))
            if "draw" in pc:
                pc["draw"](im, j / FPS)
            r = ovl(im, bt)
            im = r if r is not None else im
            if name != "C" and not pc.get("card"):
                watermark(im)
            elif name == "C" and bt is None and not pc.get("card"):                 # style C's pause keeps its letterbox
                letterbox(im, None)
            enc.stdin.write(im.convert("RGB").tobytes())
        audio.append(pc["audio"]())
        T += n / FPS
    enc.stdin.close()
    enc.wait()
    mix = np.concatenate(audio)
    mix = mix / (np.abs(mix).max() + 1e-6) * 0.7

    def g_of(bt):
        return min(body_to_global, key=lambda p: abs(p[0] - bt))[1]
    named = {"quote": starts[1] if name == "A" else 0, "later": starts[2] if name == "A" else 0,
             "pause_end": starts[5] if name == "A" else 0, "rw": starts[1] if name == "B" else 0,
             "split2": starts[2] + 2.3 if name == "B" else 0, "skip": starts[4] if name == "B" else 0,
             "ch2": starts[2] if name == "C" else 0}
    for key, (kind, v) in marks.items():
        named[key] = g_of(v)

    def add(x, at, vol):
        x = x / (np.abs(x).max() + 1e-6)
        i = int(at * SR)
        if 0 <= i < len(mix):
            mix[i:i + len(x)] += x[: len(mix) - i] * vol
    for snd, key, off, vol in sfx:
        add(SFX[snd], named[key] + off, vol * 0.5)
    if bed == "drone":                                            # low bed under the build, cut before the sentence
        b = SFX["music_bed"]
        a0, a1 = int(starts[1] * SR), int(g_of(354.2) * SR)
        bed_x = np.resize(b / (np.abs(b).max() + 1e-6), a1 - a0) * 0.06
        f = int(SR * 1.5)
        bed_x[:f] *= np.linspace(0, 1, f)
        bed_x[-int(SR * 0.08):] *= np.linspace(1, 0, int(SR * 0.08))
        mix[a0:a1] += bed_x
    mix.astype(np.float32).tofile(OUT / f"_a_{name}.f32")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(OUT / f"_v_{name}.mp4"), "-f", "f32le", "-ar", str(SR),
                    "-ac", "1", "-i", str(OUT / f"_a_{name}.f32"), "-af", "loudnorm=I=-14:TP=-2", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart",
                    str(path)], check=True)
    (OUT / f"_v_{name}.mp4").unlink()
    (OUT / f"_a_{name}.f32").unlink()
    print("done", path, f"{T:.1f} s")


S1 = Src(SCR / "style_base_r1.mp4", R1[0])
S2 = Src(SCR / "style_base_r2.mp4", R2[0])
for nm in A_.only:
    S1 = Src(SCR / "style_base_r1.mp4", R1[0])
    S2 = Src(SCR / "style_base_r2.mp4", R2[0])
    build(nm, {"A": style_A, "B": style_B, "C": style_C}[nm]())
