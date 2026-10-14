"""House cards for the long-form: animated jump cards, overlays and end cards (Henson pilot first).

Renders, in the house look (colours from tools/house_longform.py, fonts from assets/fonts), 1920x1080 at 30 fps:
full-frame cards as H.264 .mp4 on real footage, and overlays as ProRes 4444 .mov with alpha. Every moving thing
is eased (no linear moves) and every full-frame card keeps the footage or the camera moving (no dead frames).
No text is smaller than the house caption (Archivo Bold 50 at 1080p): F() refuses anything smaller.

Facts on screen follow D:/Boyd Clips/thumbfirst/longform_upgrade/verify/NOTES.md (2026-10-11) and PLAN.md.
The state warning page is the real scanned PDF page with the defendant's and the other defendant's names
blacked out from the OCR word boxes (checked again with Tesseract after redaction, see --check-redaction).

Usage:
    python tools/house_cards.py                 # render every card in parallel, then the contact sheet
    python tools/house_cards.py --only then_now outro
    python tools/house_cards.py --sheet-only
    python tools/house_cards.py --mugshot PATH  # the verified booking photo for the outcome card
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")    # 24 workers x 24 BLAS threads ran the machine out of memory
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
UP = Path("D:/Boyd Clips/thumbfirst/longform_upgrade")
OUT = UP / "pilot" / "cards"
FF = "ffmpeg"
W, H, FPS = 1920, 1080, 30

# house colours, copied from tools/house_longform.py (importing it runs its CLI)
GROUND, INK, ACCENT, MUTED = (0x15, 0x18, 0x1D), (0xF2, 0xEE, 0xE3), (0xD4, 0x2B, 0x2B), (0xA8, 0xA4, 0x9C)
MARKER = (255, 222, 60)
HOT = (255, 90, 80)          # red text on a dark plate (the accepted mockups)
GOLD = (255, 205, 90)
HEAD = str(ROOT / "assets/fonts/TTTHeadline-Regular.ttf")
ARCH = str(ROOT / "assets/fonts/Archivo-Var.ttf")
MIN_PX = 50                  # the house caption size: no card text may be smaller

# measured Zoom tiles in the 1280x720 source (Sept 2022 and Oct 28: court RIGHT; Dec 10: court LEFT)
OCT_COURT, OCT_BOYD = (646, 188, 616, 343), (10, 184, 624, 350)
DEC_COURT = (10, 189, 622, 343)

WORK = ROOT / "work"
S1 = WORK / "8QtrkTf2HIY" / "8QtrkTf2HIY_henson_10720.00-11560.00.mp4"
S2 = WORK / "hPpc-iYYqV0" / "hPpc-iYYqV0_henson_9130.00-11130.00.mp4"
S2_CLIP = UP / "_lead/v2/clips/hPpc_10984_10983.00-10989.00.mp4"      # 6 s of Oct 28 already on disk
S3 = WORK / "kXbik6uN0Uk" / "kXbik6uN0Uk_henson_6660.00-7340.00.mp4"
SCJC = UP / "verify" / "scjc_dl"
OCR = UP / "_lead" / "final"


# ------------------------------------------------------------------------------------------------ basics
_F = {}


def F(path, size, var=None):
    if size < MIN_PX:
        raise ValueError(f"text below caption size: {size}px")
    k = (path, size, var)
    if k not in _F:
        f = ImageFont.truetype(path, size)
        if var:
            f.set_variation_by_name(var)
        _F[k] = f
    return _F[k]


def fit(path, size, text, width, var=None):
    while size > MIN_PX and F(path, size, var).getlength(text) > width:
        size -= 2
    return F(path, size, var)


def c01(x):
    return max(0.0, min(1.0, x))


def eo(x):                      # ease out (cubic)
    return 1 - (1 - c01(x)) ** 3


def ein(x):                     # ease in (cubic)
    return c01(x) ** 3


def eio(x):                     # ease in-out (cubic)
    x = c01(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def drift(x):                   # eased drift for holds: accelerates in, never comes to a stop (no dead frames)
    x = c01(x)
    return 0.6 * x + 0.4 * eio(x)


def eob(x):                     # ease out with a small overshoot
    x = c01(x)
    return 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2


def lerp(a, b, k):
    return a + (b - a) * k


def ramp(t, a, dur, fn=eo):
    return fn((t - a) / dur) if dur > 0 else float(t >= a)


def fade(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    return im


def paste(fr, im, x, y):
    """alpha_composite with clipping (PIL refuses negative or out-of-frame destinations)."""
    x, y = int(round(x)), int(round(y))
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(im.width, fr.width - x), min(im.height, fr.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    fr.alpha_composite(im, (x + sx0, y + sy0), (sx0, sy0, sx1, sy1))


class Sprite:
    """A card with its soft drop shadow baked in; (x, y) always means the card's own top-left corner."""

    def __init__(self, card, blur=16, strength=150, off=(0, 10), shadow=True):
        self.card = card
        self.w, self.h = card.size
        self.pad = blur * 3 if shadow else 0
        p = self.pad
        im = Image.new("RGBA", (self.w + 2 * p, self.h + 2 * p), (0, 0, 0, 0))
        if shadow:
            a = Image.new("L", im.size, 0)
            a.paste(card.getchannel("A").point(lambda v: int(v * strength / 255)), (p + off[0], p + off[1]))
            sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
            sh.putalpha(a.filter(ImageFilter.GaussianBlur(blur)))
            im.alpha_composite(sh)
        im.alpha_composite(card, (p, p))
        self.im = im

    def draw(self, fr, x, y, a=1.0, wipe=1.0, scale=1.0):
        if a <= 0.003 or wipe <= 0.003:
            return
        im = self.im
        if wipe < 0.999:
            im = im.crop((0, 0, self.pad + max(1, int(self.w * wipe)), im.height))
        if abs(scale - 1) > 0.002:
            nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
            cx, cy = x + self.w / 2, y + self.h / 2
            im = im.resize((nw, nh), Image.BICUBIC)
            paste(fr, fade(im, a), cx - nw / 2, cy - nh / 2)
            return
        paste(fr, fade(im, a), x - self.pad, y - self.pad)


def text_sprite(text, font, colour, stroke=0, shadow=True, blur=10, strength=200):
    l, t, r, b = font.getbbox(text, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2 - l, 2 - t), text, font=font, fill=colour + (255,), stroke_width=stroke,
                            stroke_fill=(0, 0, 0, 255))
    return Sprite(im, blur=blur, strength=strength, off=(0, 4), shadow=shadow)


def ff_glyph(h, colour=ACCENT):
    """Two fast-forward chevrons, h px tall."""
    w = int(h * 1.25)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tw = w // 2
    for i in range(2):
        x = i * (tw - 2)
        d.polygon([(x, 0), (x + tw, h / 2), (x, h)], fill=colour + (255,))
    return im


class StackPlate:
    """A dark plate with a red left bar and stacked lines: the plate wipes in, then each line slides up and fades
    in with a stagger; lines marked "pop" grow in with a small overshoot instead. Exit: slide left and fade."""

    def __init__(self, lines, pad=(40, 28), gap=14, bar=ACCENT, alpha=238, min_w=0):
        # lines: [(text, font, colour)] or [(text, font, colour, "pop"|"ff")]
        self.lines = []
        hs, ws = [], []
        for ln in lines:
            t, f, col = ln[:3]
            kind = ln[3] if len(ln) > 3 else ""
            lt = f.getbbox("ÅgH")
            h_ = lt[3] - lt[1]
            g = ff_glyph(int(h_ * 0.78)) if kind == "ff" else None
            w_ = f.getlength(t) + ((g.width + 22) if g else 0)
            hs.append(h_)
            ws.append(w_)
            self.lines.append((t, f, col, kind, g, h_, lt[1]))
        self.w = int(max(ws + [min_w]) + 2 * pad[0] + 10)
        self.h = int(sum(hs) + gap * (len(lines) - 1) + 2 * pad[1])
        bg = Image.new("RGBA", (self.w, self.h), GROUND + (alpha,))
        ImageDraw.Draw(bg).rectangle((0, 0, 10, self.h), fill=bar + (255,))
        self.bg = Sprite(bg)
        self.rows = []
        y = pad[1]
        for (t, f, col, kind, g, h_, top) in self.lines:
            im = Image.new("RGBA", (int(f.getlength(t) + (g.width + 22 if g else 0) + 8), h_ + 8), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            x = 0
            if g:
                im.alpha_composite(g, (0, (h_ - g.height) // 2 + 4))
                x = g.width + 22
            d.text((x, 4 - top), t, font=f, fill=col + (255,))
            self.rows.append((Sprite(im, shadow=False), pad[0] + 10, y - 4, kind))
            y += h_ + gap

    def draw(self, fr, x, y, t, t_in=0.0, stagger=0.12, first=0.12, t_out=None, out_dur=0.3, row_at=None):
        e_out = 1 - ramp(t, t_out, out_dur, ein) if t_out is not None else 1.0
        dx = -40 * (1 - e_out)
        wipe = ramp(t, t_in, 0.32)
        self.bg.draw(fr, x + dx - 26 * (1 - wipe), y, a=e_out * min(1.0, wipe * 3), wipe=wipe)
        for i, (spr, rx, ry, kind) in enumerate(self.rows):
            a0 = row_at[i] if row_at else t_in + first + i * stagger
            if kind == "pop":
                k = ramp(t, a0, 0.28, eob)
                spr.draw(fr, x + dx + rx, y + ry, a=e_out * ramp(t, a0, 0.12), scale=0.82 + 0.18 * k)
            else:
                k = ramp(t, a0, 0.32)
                spr.draw(fr, x + dx + rx, y + ry + 22 * (1 - k), a=e_out * k)


# ------------------------------------------------------------------------------------------------ footage
def section_t(path, src_t):
    """File time of a source-stream second, from the download's section.json (preroll = extra seconds kept
    before the requested start)."""
    js = Path(str(path) + ".section.json")
    if js.is_file():
        j = json.loads(js.read_text(encoding="utf-8"))
        return src_t - float(j["t0_source_s"]) + float(j.get("preroll_s") or 0.0)
    return src_t


def crop_up_box(face, fw, tile, down=0.35, mult=9):
    """house_prep.fit_crop: 16:9 crop centred on the face, width clamp(fw*mult, 360, tile w)."""
    tx, ty, tw, th = tile
    cw = max(360, min(fw * mult, tw))
    ch = cw * 9 / 16
    x0 = min(max(tx, face[0] - cw / 2), tx + tw - cw)
    y0 = min(max(ty, face[1] - ch * down), ty + th - ch)
    fx = (face[0] - x0) / cw * W
    fy = (face[1] - y0) / ch * H
    return (int(x0), int(y0), int(cw), int(round(ch))), (fx, fy)


class Clip:
    """Streams frames of a source window through ffmpeg: crop, upscale to 1920x1080, light sharpen, optional
    blur and dim. A short source repeats its last frame (counted in .repeats)."""

    def __init__(self, path, t, dur, box=None, blur=0, dim=1.0, size=(W, H)):
        self.size = size
        vf = []
        if box:
            vf.append(f"crop={box[2]}:{box[3]}:{box[0]}:{box[1]}")
        vf.append(f"scale={size[0]}:{size[1]}:flags=lanczos")
        vf.append("unsharp=5:5:0.6" if not blur else f"gblur=sigma={blur}")
        if dim < 0.999:
            vf.append(f"colorchannelmixer=rr={dim}:gg={dim}:bb={dim}")
        vf.append(f"fps={FPS}")
        cmd = [FF, "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-t", f"{dur + 0.5:.3f}",
               "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.last, self.repeats = None, 0

    def next(self):
        n = self.size[0] * self.size[1] * 3
        b = self.p.stdout.read(n)
        if len(b) == n:
            self.last = Image.frombytes("RGB", self.size, b)
        else:
            self.repeats += 1
            if self.last is None:
                raise RuntimeError("no frames decoded")
        return self.last

    def close(self):
        try:
            self.p.stdout.close()
            self.p.kill()
        except Exception:
            pass


def zoom(im, z, cx=None, cy=None, size=None):
    """Crop 1/z of the frame around (cx, cy), kept inside the frame, and scale back up (an eased push-in)."""
    w, h = im.size
    size = size or (w, h)
    cw, ch = size[0] / z, size[1] / z
    cx = w / 2 if cx is None else cx
    cy = h / 2 if cy is None else cy
    x0 = min(max(0.0, cx - cw / 2), w - cw)
    y0 = min(max(0.0, cy - ch / 2), h - ch)
    return im.resize(size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def s2_source(src_t, face_full, face_clip):
    """The full Oct 28 download when it has landed, else the 6 s clip already on disk."""
    if S2.is_file():
        return S2, section_t(S2, src_t), face_full
    return S2_CLIP, 0.3, face_clip


# ------------------------------------------------------------------------------------------------ writer
class Out:
    def __init__(self, path, alpha=False):
        self.alpha = alpha
        path.parent.mkdir(parents=True, exist_ok=True)
        if alpha:
            codec = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0",
                     "-threads", "4"]
        else:
            # few threads and a short lookahead: other renders share this machine and x264 ran out of memory
            codec = ["-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p", "-threads", "4",
                     "-x264-params", "rc-lookahead=20", "-movflags", "+faststart"]
        cmd = [FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *codec, str(path)]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.path, self.n = path, 0

    def write(self, fr):
        self.p.stdin.write(fr.convert("RGBA" if self.alpha else "RGB").tobytes())
        self.n += 1

    def close(self):
        self.p.stdin.close()
        if self.p.wait() != 0:
            raise RuntimeError(f"ffmpeg failed on {self.path}")
        return f"{self.path.name}: {self.n} frames ({self.n / FPS:.2f} s)"


def frames(dur):
    return [i / FPS for i in range(int(round(dur * FPS)))]


# ================================================================================================ cards
def card_then_now(out_dir):
    """(1) THEN/NOW jump, 2.5 s, real footage both sides: the Sept 2022 shot splits left as Oct 2024 slides in."""
    D = 2.5
    boxL, (fxL, fyL) = crop_up_box((916, 300), 44, OCT_COURT)
    L = Clip(S1, section_t(S1, 10776.0), D, boxL)
    path2, t2, face2 = s2_source(11058.5, (798, 310), (846, 306))
    boxR, (fxR, fyR) = crop_up_box(face2, 64, OCT_COURT)
    R = Clip(path2, t2, D, boxR)
    left = StackPlate([("SEPT. 2022", F(ARCH, 52, "Bold"), INK),
                       ("GOT 4 YEARS", F(HEAD, 84), INK), ("PROBATION", F(HEAD, 84), INK)], gap=12)
    right = StackPlate([("OCT. 2024 · 2 YEARS LATER", F(ARCH, 52, "Bold"), INK),
                        ("BACK WITH A NEW CHARGE:", fit(HEAD, 84, "BACK WITH A NEW CHARGE:", 820), INK, "pop"),
                        ("EVADING ARREST", F(HEAD, 84), HOT, "pop")], gap=12)
    PW = 956
    out = Out(out_dir / "jump_then_now.mp4")
    for t in frames(D):
        p = ramp(t, 0.0, 0.42, eio)
        z = 1.0 + 0.07 * eio(t / D)
        fr = Image.new("RGBA", (W, H), GROUND + (255,))
        a = zoom(L.next(), z, fxL, fyL)
        fr.paste(a, (int(round(lerp(0, PW / 2 - fxL, p))), 0))
        b = zoom(R.next(), z, fxR, fyR)
        rx = int(round(lerp(W, W - PW, p)))
        fr.paste(b.crop((int(fxR - PW / 2), 0, int(fxR + PW / 2), H)), (rx, 0))
        ImageDraw.Draw(fr).rectangle((rx - 8, 0, rx, H), fill=GROUND + (255,))
        left.draw(fr, 60, 1010 - left.h, t, t_in=0.18, stagger=0.08)
        right.draw(fr, rx + 48, 1010 - right.h, t, t_in=0.36, row_at=[0.42, 0.55, 0.68])
        out.write(fr)
    L.close(), R.close()
    return out.close() + f" [repeats L{L.repeats} R{R.repeats}]"


def card_date_jump(out_dir):
    """(2) DATE jump on the Dec 10 footage, 2.5 s."""
    D = 2.5
    box, (fx, fy) = crop_up_box((220, 331), 64, DEC_COURT)
    clip = Clip(S3, section_t(S3, 6702.0), D, box)
    grad = Image.new("L", (1, H))
    for y in range(H):
        grad.putpixel((0, y), int(255 * 0.70 * eio((y - 380) / 520)))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    shade.putalpha(grad.resize((W, H)))
    date = text_sprite("DEC. 10, 2024 · 6 WEEKS LATER", F(ARCH, 60, "Bold"), INK)
    big = text_sprite("BACK FOR HER DECISION", fit(HEAD, 150, "BACK FOR HER DECISION", 1700), (255, 255, 255),
                      blur=12, strength=230)
    bar_w = 200
    out = Out(out_dir / "jump_date_dec10.mp4")
    for t in frames(D):
        fr = zoom(clip.next(), 1.0 + 0.08 * eio(t / D), fx, fy).convert("RGBA")
        fr.alpha_composite(fade(shade, ramp(t, 0.0, 0.3)))
        k1 = ramp(t, 0.05, 0.35)
        date.draw(fr, (W - date.w) / 2, 650 + 24 * (1 - k1), a=k1)
        k2 = ramp(t, 0.30, 0.34, eob)
        big.draw(fr, (W - big.w) / 2, 745, a=ramp(t, 0.30, 0.12), scale=0.86 + 0.14 * k2)
        kb = ramp(t, 0.55, 0.4)
        if kb > 0:
            ImageDraw.Draw(fr).rectangle((W / 2 - bar_w * kb, 912, W / 2 + bar_w * kb, 920), fill=ACCENT + (255,))
        out.write(fr)
    clip.close()
    return out.close() + f" [repeats {clip.repeats}]"


def card_your_call(out_dir, dur=4.0):
    """(3) YOUR CALL lower third, overlay with alpha."""
    CW = 1760
    kf, hq, ho = F(ARCH, 54, "Bold"), F(HEAD, 88), F(HEAD, 66)
    CH = 30 + 88 + 26 + 2 * (66 + 18) + 66 + 34
    bg = Image.new("RGBA", (CW, CH), GROUND + (240,))
    ImageDraw.Draw(bg).rectangle((0, 0, 12, CH), fill=ACCENT + (255,))
    bgs = Sprite(bg)

    def row(fn):
        im = Image.new("RGBA", (CW, 100), (0, 0, 0, 0))
        fn(ImageDraw.Draw(im))
        return Sprite(im.crop(im.getbbox()), shadow=False), im.getbbox()

    def head(d):
        d.text((48, 50), "YOUR CALL", font=kf, fill=ACCENT + (255,), anchor="lm")
        d.text((48 + kf.getlength("YOUR CALL") + 30, 50), "ONE MORE CHANCE OR PRISON?", font=hq,
               fill=INK + (255,), anchor="lm")

    def opt(letter, text, who):
        def fn(d):
            d.rectangle((48, 17, 48 + 66, 17 + 66), fill=ACCENT + (255,))
            d.text((48 + 33, 51), letter, font=ho, fill=INK + (255,), anchor="mm")
            d.text((140, 50), text, font=ho, fill=INK + (255,), anchor="lm")
            d.text((140 + ho.getlength(text) + 30, 50), "· " + who, font=ho, fill=GOLD + (255,), anchor="lm")
        return fn

    def ans(d):
        d.text((48, 50), "HER ANSWER: NEXT HEARING", font=ho, fill=GOLD + (255,), anchor="lm")

    rows = [(row(head), 30 + 44), (row(opt("A", "PROBATION + TREATMENT", "HIS ASK")), 144 + 33),
            (row(opt("B", "PRISON, UP TO 20 YEARS", "HER WARNING")), 144 + 84 + 33), (row(ans), 144 + 168 + 33)]
    x0, y0 = (W - CW) // 2, 925 - CH
    out = Out(out_dir / "your_call.mov", alpha=True)
    for t in frames(dur):
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        e_out = 1 - ramp(t, dur - 0.3, 0.3, ein)
        dy = 30 * (1 - e_out)
        wipe = ramp(t, 0.0, 0.32)
        bgs.draw(fr, x0, y0 + dy, a=e_out * min(1, wipe * 3), wipe=wipe)
        for i, ((spr, bb), cy) in enumerate(rows):
            k = ramp(t, 0.14 + i * 0.2, 0.32)
            spr.draw(fr, x0 + bb[0] - 30 * (1 - k), y0 + cy - 50 + bb[1] + dy, a=e_out * k)
        out.write(fr)
    return out.close()


def card_legal(out_dir, name, head, lines, dur):
    """(4) LEGAL TERM card, overlay with alpha, lower left above the captions."""
    sp = StackPlate([(head, F(HEAD, 70), HOT)] + [(ln, F(ARCH, 52, "Bold"), INK) for ln in lines], gap=14)
    out = Out(out_dir / f"{name}.mov", alpha=True)
    for t in frames(dur):
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sp.draw(fr, 60, 905 - sp.h, t, t_in=0.0, first=0.16, stagger=0.22, t_out=dur - 0.3)
        out.write(fr)
    return out.close()


def card_tag(out_dir, name, big, nxt=None, dur=3.0):
    """(5) corner time tag, overlay with alpha, top left (the channel mark is top right)."""
    lines = [(big, F(HEAD, 70), INK, "ff")]
    if nxt:
        lines.append((nxt, F(ARCH, 52, "Bold"), GOLD))
    sp = StackPlate(lines, gap=12)
    out = Out(out_dir / f"{name}.mov", alpha=True)
    for t in frames(dur):
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sp.draw(fr, 70, 36, t, t_in=0.0, first=0.1, stagger=0.25, t_out=dur - 0.3)
        out.write(fr)
    return out.close()


# ------------------------------------------------------------------------------------------------ twist
def ocr_words(page):
    import csv
    path = OCR / f"p{page}_ocr_words.tsv"
    rows = list(csv.DictReader(open(path, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
    return [r for r in rows if r["level"] == "5" and r["text"].strip()]


NAMES = ("henson", "thomas", "villamil", "willberth", "nathaniel")


def redacted_page(n):
    """The real scanned page with every defendant name blacked out (from the OCR word boxes)."""
    im = Image.open(SCJC / f"p{n}_200dpi.png").convert("RGB")
    d = ImageDraw.Draw(im)
    for r in ocr_words(n):
        if any(k in r["text"].lower() for k in NAMES):
            l, t, w_, h_ = (int(r[c]) for c in ("left", "top", "width", "height"))
            # wide on the left: an italic capital leans out of its OCR box ("v. T" showed); shallow at the
            # bottom so the bar never reaches the line below
            d.rectangle((l - 16, t - 4, l + w_ + 8, t + h_ + 1), fill=(18, 18, 18))
    return im


def line_band(page, near_y, start_word=None, end_word=None):
    """One highlighter band (x0, y0, x1, y1, page px) over an OCR line, the line found by its words' median top
    near near_y, from start_word to end_word inclusive (word-by-word boxes skipped short words like "go")."""
    lines = {}
    for r in ocr_words(page):
        lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append(r)
    best = min(lines.values(), key=lambda ws: abs(float(np.median([int(r["top"]) for r in ws])) - near_y))
    best.sort(key=lambda r: int(r["left"]))
    i0 = next(i for i, r in enumerate(best) if r["text"].startswith(start_word)) if start_word else 0
    i1 = next(i for i, r in enumerate(best) if r["text"].startswith(end_word)) if end_word else len(best) - 1
    ws = best[i0:i1 + 1]
    top = float(np.median([int(r["top"]) for r in best]))
    bot = float(np.median([int(r["top"]) + int(r["height"]) for r in best]))
    return (int(ws[0]["left"]) - 6, top - 5, int(ws[-1]["left"]) + int(ws[-1]["width"]) + 6, bot + 5)


class PageCam:
    """A scanned page on screen: page coords map to screen by (p - c) * k + (sx, sy)."""

    def __init__(self, page):
        self.pyr = [page]
        while self.pyr[-1].width > 500:
            p = self.pyr[-1]
            self.pyr.append(p.resize((p.width // 2, p.height // 2), Image.LANCZOS))

    def render(self, fr, cx, cy, k, sx, sy, a=1.0, shadow=True):
        pw, ph = self.pyr[0].size
        X0, Y0 = sx - cx * k, sy - cy * k
        X1, Y1 = X0 + pw * k, Y0 + ph * k
        vx0, vy0, vx1, vy1 = max(0, X0), max(0, Y0), min(W, X1), min(H, Y1)
        if vx1 <= vx0 or vy1 <= vy0:
            return
        if shadow and (X0 > 0 or Y0 > 0 or X1 < W or Y1 < H):
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            for i, al in enumerate((20, 26, 34, 44)):
                g = 22 - i * 6
                d.rectangle((X0 - g, Y0 - g + 12, X1 + g, Y1 + g + 12), fill=(0, 0, 0, int(al * a)))
            fr.alpha_composite(lay)
        lvl = 0
        while lvl + 1 < len(self.pyr) and k * (2 ** (lvl + 1)) <= 1.0:
            lvl += 1
        src = self.pyr[lvl]
        s = 2 ** lvl
        box = ((vx0 - X0) / k / s, (vy0 - Y0) / k / s, (vx1 - X0) / k / s, (vy1 - Y0) / k / s)
        crop = src.resize((int(vx1 - vx0), int(vy1 - vy0)), Image.BICUBIC, box=box).convert("RGBA")
        paste(fr, fade(crop, a), vx0, vy0)

    @staticmethod
    def to_screen(px, py, cx, cy, k, sx, sy):
        return sx + (px - cx) * k, sy + (py - cy) * k


def highlight(fr, rects, prog):
    """Highlighter pen: multiply the paper yellow over each band, left to right, as prog runs 0..1 (the pen
    moves at one speed across all the bands)."""
    if prog <= 0:
        return fr
    arr = np.asarray(fr).copy()
    tint = np.array(MARKER, np.float32) / 255.0
    lens = [max(1.0, r[2] - r[0]) for r in rects]
    done = prog * sum(lens)
    for (x0, y0, x1, y1), ln in zip(rects, lens):
        part = c01(done / ln)
        done -= ln
        if part <= 0:
            break
        xe = x0 + (x1 - x0) * part
        a, b = int(max(0, x0)), int(min(W, xe))
        c_, d_ = int(max(0, y0)), int(min(H, y1))
        if b > a and d_ > c_:
            reg = arr[c_:d_, a:b, :3].astype(np.float32)
            arr[c_:d_, a:b, :3] = (reg * tint).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def screen(bands, cx, cy, k, sx, sy):
    return [(*PageCam.to_screen(x0, y0, cx, cy, k, sx, sy), *PageCam.to_screen(x1, y1, cx, cy, k, sx, sy))
            for x0, y0, x1, y1 in bands]


def spotlight(fr, y0, y1, k):
    """Darken everything outside the band y0..y1 (screen px) by k."""
    if k <= 0:
        return fr
    arr = np.asarray(fr).copy()
    lut = (np.arange(256) * (1 - 0.62 * k)).astype(np.uint8)      # a lookup, not float maths: memory is tight
    a, b = int(max(0, y0)), int(min(H, y1))
    arr[:a, :, :3] = lut[arr[:a, :, :3]]
    arr[b:, :, :3] = lut[arr[b:, :, :3]]
    return Image.fromarray(arr, "RGBA")


TWIST_BEATS = [
    {"beat": "title", "t0": 0.0, "t1": 8.0, "what": "page 1 title block; PUBLIC WARNING is marked at 5.2 s"},
    {"beat": "finding_7", "t0": 8.0, "t1": 22.0, "highlight": [[11.3, 14.3], [15.4, 16.6]],
     "audio": "s2 10983.0-10985.6 'All right, we can go off the record' under the highlight"},
    {"beat": "billy_bad", "t0": 22.0, "t1": 34.0, "highlight": [24.4, 27.2],
     "audio": "s2 11058.8-11063.4 under the highlight"},
    {"beat": "findings", "t0": 34.0, "t1": 50.0, "lines_at": [34.6, 39.6, 44.6], "source_at": 46.4},
]


def card_twist(out_dir):
    """(6) The twist, 50 s: the real state warning, pushed in to the lines that quote her, then the findings."""
    D = 50.0
    if S2.is_file():
        boxb, (fxb, fyb) = crop_up_box((376, 325), 132, OCT_BOYD, down=0.40)
        bg = Clip(S2, section_t(S2, 11000.0), D, boxb, blur=7, dim=0.40)
    else:
        bg = None
        still = Image.open(UP / "_lead/src/oct_11066.png").convert("RGB")
        boxb, (fxb, fyb) = crop_up_box((376, 325), 132, OCT_BOYD, down=0.40)
        still = still.crop((boxb[0], boxb[1], boxb[0] + boxb[2], boxb[1] + boxb[3])).resize((W, H), Image.LANCZOS)
        still = still.filter(ImageFilter.GaussianBlur(7)).point(lambda v: int(v * 0.40))
    p1 = PageCam(redacted_page(1))
    p2 = PageCam(redacted_page(2))
    header = StackPlate([("JUDGE BOYD GETS A PUBLIC WARNING", F(HEAD, 84), INK),
                         ("STATE COMMISSION ON JUDICIAL CONDUCT · JUNE 3, 2026", F(ARCH, 50, "Bold"), INK)], gap=12)
    hx = (W - header.w) // 2
    # the words the highlighter runs over (OCR boxes, page 2 at 200 dpi)
    f7a = [line_band(2, 826, "Judge", "while")]                  # Judge Boyd directed ... "off the record" while
    f7b = [line_band(2, 866, "continuing", "stream")]            # continuing to live stream
    bb = [line_band(2, 1460, "trying", "everything")]           # trying to be Billy Bad with gang tattoos ...
    pw_title = [line_band(1, 818, "PUBLIC", "WARNING")]
    tag = StackPlate([("THE STATE'S PUBLIC WARNING · JUNE 3, 2026", F(ARCH, 50, "Bold"), INK)], pad=(30, 20))
    # findings card
    fx0 = 130
    fk = text_sprite("WHAT THE COMMISSION FOUND", F(ARCH, 54, "Bold"), HOT, shadow=False)
    l1 = [text_sprite("'BIAS/PREJUDICE' TOWARD HIM", F(HEAD, 96), INK), text_sprite("AT THIS HEARING", F(HEAD, 96), INK)]
    fb = F(ARCH, 54, "Bold")
    l2 = [text_sprite(s, fb, INK) for s in ("HER SWORN RESPONSE: HE 'WAS NOT TAKING",
                                            "THE CHARGES OR THE POTENTIAL PROBATION", "SERIOUSLY.'")]
    l3 = [text_sprite(s, fb, GOLD) for s in ("THE WARNING ALSO COVERED ANOTHER CASE", "AND HER YOUTUBE COMMENTS.")]
    src = text_sprite("Source: Public Warning, CJC Nos. 24-0058 & 26-0278", F(ARCH, 50, "SemiBold"), (215, 212, 205))
    groups = [([fk], [120], 34.3), (l1, [200, 310], 34.6), (l2, [490, 560, 630], 39.6), (l3, [780, 850], 44.6)]
    rules = [(450, 39.4), (740, 44.4)]

    def cam(t):
        """(page, cx, cy, k, sx, sy) for both pages; page 1 leaves left as page 2 arrives from the right."""
        sw = ramp(t, 8.0, 0.7, eio)
        c1 = (850, 690, 0.80 + 0.08 * drift(t / 8.0), W / 2 - sw * W * 1.1, 640)
        if t < 8.9:
            c2 = (850, 1100, 0.44, W / 2 + (1 - sw) * W * 1.1, 600)
        elif t < 22.0:
            # push in on finding 7 at reading size, then follow the sentence onto its second line
            m = ramp(t, 8.9, 2.2, eio)
            m2 = ramp(t, 14.4, 1.1, eio)
            m3 = ramp(t, 18.0, 1.2, eio)          # most of the beat at reading size, then the whole sentence
            hold = 0.06 * drift((t - 11.1) / 10.9) if t > 11.1 else 0   # keeps moving under the highlighter
            c2 = (lerp(lerp(lerp(850, 1113, m), 690, m2), 909, m3), lerp(lerp(1100, 841, m), lerp(880, 862, m3), m2),
                  lerp(lerp(0.44, 2.0, m), 1.36, m3) + hold, W / 2, lerp(600, 560, m))
        else:
            # scroll down through the quoted speech to its last line
            m = ramp(t, 22.0, 2.1, eio)
            hold = 0.14 * drift((t - 24.1) / 9.9) if t > 24.1 else 0
            c2 = (lerp(909, 678, m), lerp(862, 1476, m), lerp(1.42, 2.15, m) + hold, W / 2, 560)
        return c1, c2

    out = Out(out_dir / "twist_state_warning.mp4")
    for t in frames(D):
        if bg:
            fr = zoom(bg.next(), 1.0 + 0.20 * drift(t / D), fxb, fyb).convert("RGBA")
        else:
            fr = zoom(still, 1.0 + 0.20 * drift(t / D), fxb, fyb).convert("RGBA")
        c1, c2 = cam(t)
        page_a = 1 - ramp(t, 34.0, 0.6, ein)
        if t < 9.0:
            a1 = ramp(t, 0.15, 0.5)
            p1.render(fr, c1[0], c1[1] - 60 * (1 - eo(t / 0.8)), c1[2], c1[3], c1[4], a=a1)
            if 5.2 <= t:
                cy1 = c1[1] - 60 * (1 - eo(t / 0.8))
                fr = highlight(fr, screen(pw_title, c1[0], cy1, c1[2], c1[3], c1[4]), ramp(t, 5.2, 0.9, eio))
        if 8.0 <= t and page_a > 0:
            p2.render(fr, *c2, a=page_a)
            cx, cy, k, sx, sy = c2
            if t < 22.0:
                band = (815, 905)
                fr = spotlight(fr, *(sy + (b - cy) * k for b in band), ramp(t, 11.0, 0.6) * page_a)
                fr = highlight(fr, screen(f7a, cx, cy, k, sx, sy), ramp(t, 11.3, 3.0, eio))
                fr = highlight(fr, screen(f7b, cx, cy, k, sx, sy), ramp(t, 15.4, 1.2, eio))
            else:
                # the first spotlight fades as the camera scrolls; the pen marks stay on the paper
                k_old = 1 - ramp(t, 22.0, 0.5, eio)
                if k_old > 0:
                    fr = spotlight(fr, *(sy + (b - cy) * k for b in (815, 905)), k_old * page_a)
                fr = spotlight(fr, *(sy + (b - cy) * k for b in (1448, 1502)), ramp(t, 23.4, 0.6) * page_a)
                fr = highlight(fr, screen(f7a, cx, cy, k, sx, sy), 1.0)
                fr = highlight(fr, screen(f7b, cx, cy, k, sx, sy), 1.0)
                fr = highlight(fr, screen(bb, cx, cy, k, sx, sy), ramp(t, 24.4, 2.8, eio))
        if t < 8.6:     # the full header on the title beat; a compact tag while the camera is on the page
            header.draw(fr, hx, 36, t, t_in=0.0, first=0.1, stagger=0.2, t_out=8.0, out_dur=0.4)
        elif t < 34.0:
            tag.draw(fr, 70, 36, t, t_in=9.0, first=0.1, t_out=33.6, out_dur=0.4)
        for sprites, ys, at in groups:
            for j, (sp, y) in enumerate(zip(sprites, ys)):
                k = ramp(t, at + j * 0.12, 0.4)
                sp.draw(fr, fx0 + 0 * k, y + 24 * (1 - k), a=k)
        for y, at in rules:
            k = ramp(t, at, 0.5, eio)
            if k > 0:
                ImageDraw.Draw(fr).rectangle((fx0, y, fx0 + (W - 2 * fx0) * k, y + 3), fill=(110, 110, 110, 255))
        ks = ramp(t, 46.4, 0.5)
        src.draw(fr, fx0, 960 + 16 * (1 - ks), a=ks)
        out.write(fr)
    if bg:
        bg.close()
    (out_dir / "twist_state_warning.beats.json").write_text(json.dumps(TWIST_BEATS, indent=1), encoding="utf-8")
    return out.close() + (f" [bg repeats {bg.repeats}]" if bg else " [bg: still, s2 not downloaded yet]")


# ------------------------------------------------------------------------------------------------ twist v4
# Nathan 2026-10-12 on v3: "the stuff at the end is randow how you just start highlighting it and zooming in with no
# context and her just continuing with whatever she was saying". v4 says what the page is first (one narration line,
# the intro's voice), then each highlighted quote is drawn while her own voice says it (her audio is cut from the
# Oct 28 stream by large-v3 word times; the pen follows her words), and the card is only as long as that content.
SR = 48000
TW4 = OUT / "twist_v4"                              # the narration take and its alignment (made once, paid)
TW4_VO = TW4 / "vo_twist.mp3"
TW4_VO_WORDS = TW4 / "vo_twist.words.json"          # [word, start, end] from ElevenLabs' character alignment
TW4_SPEED = 1.12                                    # the finish's INTRO_SPEED: same pace as the intro (measured)
TW4_GAP = 0.28                                      # house_intro TIGHT_GAP: sentence-end pauses at most this
# her words: large-v3 (cuda, beam 5) over 10978-11068 of the Oct 28 download, run for this card and frozen here
# (2026-10-12), timed by section_t() exactly as her audio is cut. words_large.json in out/review is another
# session's working file: it changed mid-build and sits ~1.3 s later than section_t() on this download.
WORDS_S2 = TW4 / "her_words_large.json"
# her three lines that the warning quotes (finding 7, page 2): the window (stream s, section_t), each edge cut inside
# a measured silence (10 ms RMS under -60 dB between her words), the first and last word heard, and where the line
# sits on the page (OCR line top, first/last word)
TW4_QUOTES = [
    {"id": "cigarettes", "src": (10985.00, 10990.08), "say": ("so", "dessert"), "lines": [(921, None, None), (959, None, "dessert.")],
     "page_text": "So it appears that you want to go to prison to be passed around for cigarettes or dessert.",
     "cam_y": 952},
    {"id": "ramen", "src": (11010.42, 11013.56), "say": ("do", "noodle"), "lines": [(1115, "Do", "noodle?")],
     "page_text": "Do you want to be passed around for ramen noodle?", "cam_y": 1126},
    {"id": "billy_bad", "src": (11059.66, 11063.32), "say": ("trying", "everything"), "lines": [(1460, None, None)],
     "page_text": "trying to be Billy Bad with gang tattoos and everything.", "cam_y": 1470},
]


def _norm(w):
    w = "".join(c for c in str(w).lower() if c.isalnum() or c == "'")
    return {"roman": "ramen", "noodles": "noodle"}.get(w, w)


def ff_audio(path, start, dur, ch=2):
    """dur seconds of 48 kHz float audio from start (file seconds)."""
    cmd = [FF, "-v", "error", "-ss", f"{max(0.0, start):.3f}", "-i", str(path), "-t", f"{dur:.3f}", "-vn",
           "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]
    a = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)
    return a.reshape(-1, ch).copy()


def lufs(a):
    """EBU R128 integrated loudness of a float stereo array (ffmpeg ebur128), as house_arc.loudness measures it."""
    import re
    r = subprocess.run([FF, "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       input=np.ascontiguousarray(a, np.float32).tobytes(), capture_output=True)
    err = r.stderr.decode("utf-8", "replace")
    m = re.search(r"I:\s+(-?[\d.]+)\s+LUFS", err[err.rfind("Summary:"):])
    return float(m.group(1)) if m else -70.0


def quote_tokens(page, line_y, start_word=None, end_word=None):
    """The OCR words of one page line from start_word to end_word (a word glued to the one before it by an ellipsis,
    "prison...Do", is cut out of its box by its share of the letters), and that line's highlighter band."""
    lines = {}
    for r in ocr_words(page):
        lines.setdefault((r["block_num"], r["par_num"], r["line_num"]), []).append(r)
    best = min(lines.values(), key=lambda ws: abs(float(np.median([int(r["top"]) for r in ws])) - line_y))
    best.sort(key=lambda r: int(r["left"]))
    toks = [[r["text"], int(r["left"]), int(r["left"]) + int(r["width"])] for r in best]
    if start_word:
        i0 = next(i for i, t in enumerate(toks) if t[0] == start_word or t[0].endswith("..." + start_word))
        if toks[i0][0] != start_word:          # "prison...Do": keep the last letters' share (a capital runs wide)
            txt, x0, x1 = toks[i0]
            toks[i0] = [start_word, int(x1 - (x1 - x0) * len(start_word) / len(txt) * 1.15), x1]
        toks = toks[i0:]
    if end_word:
        toks = toks[:next(i for i, t in enumerate(toks) if t[0] == end_word) + 1]
    top = float(np.median([int(r["top"]) for r in best]))
    bot = float(np.median([int(r["top"]) + int(r["height"]) for r in best]))
    return (toks[0][1] - 6, top - 5, toks[-1][2] + 6, bot + 5), toks


def pen_curve(bands, toks_per_band, words):
    """(times, lengths) for np.interp: the pen reaches the end of each page word as the voice finishes saying it
    (words matched in order by difflib; unmatched words are interpolated between their neighbours)."""
    import difflib
    page, base = [], 0.0
    for (x0, _, x1, _), toks in zip(bands, toks_per_band):
        for txt, a, b in toks:
            page.append((_norm(txt), base + max(0.0, a - x0), base + (b - x0)))
        base += x1 - x0
    total = base
    sm = difflib.SequenceMatcher(None, [p[0] for p in page], [_norm(w[0]) for w in words], autojunk=False)
    T, L = [words[0][1] - 0.02], [0.0]
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            p, w = page[blk.a + k], words[blk.b + k]
            if w[1] > T[-1] and p[1] >= L[-1]:
                T.append(w[1])
                L.append(p[1])
            if w[2] > T[-1] and p[2] >= L[-1]:
                T.append(w[2])
                L.append(p[2])
    if L[-1] < total:
        T.append(max(T[-1] + 0.05, words[-1][2]))
        L.append(total)
    return np.array(T), np.array(L) / total, sm.ratio()


def tw4_audio(D_hint=None):
    """The card's sound, built before the picture because the picture follows it: the narration (pauses tightened
    and played at the intro's speed), her three lines, the house music bed ducked under both, paper sounds on the
    two page moves. Returns (stereo float array at SR, timeline dict in card seconds)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import house_joins
    # --- narration
    vo = ff_audio(TW4_VO, 0.0, 60.0, ch=1)[:, 0]
    words = json.loads(TW4_VO_WORDS.read_text(encoding="utf-8"))
    vo, words, _rep = house_joins.tighten_pauses(vo, SR, words, TW4_GAP)
    r = subprocess.run([FF, "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                        "-af", f"atempo={TW4_SPEED}", "-f", "f32le", "-"], input=vo.astype(np.float32).tobytes(),
                       capture_output=True, check=True)
    vo = np.frombuffer(r.stdout, np.float32)
    vo = np.stack([vo, vo], axis=1)
    N0 = 0.35
    nw = [(w[0], N0 + float(w[1]) / TW4_SPEED, N0 + float(w[2]) / TW4_SPEED) for w in words]
    norm = [_norm(w[0]) for w in nw]
    i_pub = norm.index("publicly")
    i_it = norm.index("it")
    i_off = len(norm) - 1 - norm[::-1].index("off")
    tl = {"N0": N0, "narration": nw, "n_end": nw[-1][2],
          "pw_hl": (nw[i_pub][1], nw[i_pub + 1][2]), "swap": nw[i_it][1] - 0.45,
          "otr_hl": (nw[i_off][1], nw[-1][2])}
    # --- her lines, placed one after another; each camera move happens in the gap before the next line
    wl = json.loads(WORDS_S2.read_text(encoding="utf-8"))["words"]
    PRE_MOVE, MOVE, AFTER_MOVE = 0.22, 0.85, 0.16
    cursor = tl["n_end"] - 0.15                        # the push from the page overview to the first line starts here
    tl["moves"], tl["quotes"] = [], []
    clips = []
    for q in TW4_QUOTES:
        a, b = q["src"]
        near = [w for w in wl if a - 0.6 <= w["t"] <= b + 0.6]
        i0 = next(i for i, w in enumerate(near) if _norm(w["w"]) == q["say"][0] and w["e"] > a)
        i1 = next(i for i, w in enumerate(near) if i >= i0 and _norm(w["w"]).startswith(q["say"][1]))
        ws = [[w["w"], w["t"], w["e"]] for w in near[i0:i1 + 1]]
        # ASR word edges drift ~0.2 s: the first word starts at the clip's first sound, the last ends at its last
        e = ff_audio(S2, section_t(S2, a), b - a, ch=1)[:, 0]
        k10 = SR // 100
        env = 20 * np.log10(np.sqrt((e[: len(e) // k10 * k10].reshape(-1, k10) ** 2).mean(1)) + 1e-9)
        loud = np.nonzero(env > -45)[0]
        on, off = a + loud[0] / 100, a + (loud[-1] + 1) / 100
        ws[0][1] = on
        ws[0][2] = max(ws[0][2], on + 0.12)
        ws[-1][2] = off
        for j in range(1, len(ws)):
            ws[j][1] = max(ws[j][1], ws[j - 1][1] + 0.02)
        ws = [(str(w[0]), float(w[1]), float(w[2])) for w in ws]
        move = (cursor, cursor + MOVE)
        c0 = move[1] + AFTER_MOVE - (ws[0][1] - a)     # her first word lands AFTER_MOVE after the camera arrives
        if not tl["quotes"]:
            c0 = max(c0, tl["n_end"] + 0.55)
        cw = [(w, c0 + (s - a), c0 + (e - a)) for w, s, e in ws]
        clip = ff_audio(S2, section_t(S2, a), b - a)
        f = int(0.03 * SR)
        clip[:f] *= np.linspace(0, 1, f)[:, None]
        clip[-f:] *= np.linspace(1, 0, f)[:, None]
        clips.append((c0, clip))
        tl["moves"].append(move)
        tl["quotes"].append({"id": q["id"], "src": [a, b], "card_clip": [round(float(c0), 3), round(float(c0 + b - a), 3)],
                             "words": [[w, round(s, 3), round(e, 3)] for w, s, e in cw],
                             "heard": " ".join(w for w, _, _ in cw), "page_text": q["page_text"]})
        cursor = cw[-1][2] + PRE_MOVE
    q_end = tl["quotes"][-1]["words"][-1][2]
    tl["end_move"] = (q_end + 0.35, q_end + 1.45)
    D = round((q_end + 2.2) * FPS) / FPS
    tl["D"] = D
    n = int(D * SR)
    # --- levels: narration and her lines (as one group, so her own rise and fall stays) both at -16 LUFS
    g_vo = 10 ** ((-16.0 - lufs(vo)) / 20)
    her = np.concatenate([c for _, c in clips])
    g_her = 10 ** ((-16.0 - lufs(her)) / 20)
    tl["levels"] = {"vo_lufs_in": round(lufs(vo), 2), "her_lufs_in": round(lufs(her), 2),
                    "her_each_lufs": [round(lufs(c), 2) for _, c in clips]}
    voice = np.zeros((n, 2), np.float32)

    def put(buf, x, at, g=1.0):
        i = int(round(at * SR))
        j = min(n, i + len(x))
        if j > i:
            buf[i:j] += x[: j - i] * g

    put(voice, vo, N0, g_vo)
    for c0, clip in clips:
        put(voice, clip, c0, g_her)
    # --- music bed, looped with a 1 s crossfade, ducked ~8 dB while a voice speaks
    bed = ff_audio(SFX_DIR / "music_bed.mp3", 0.0, 30.0)
    xf = int(1.0 * SR)
    while len(bed) < n + SR:
        a_ = bed[:-xf].copy()
        tail = bed[-xf:] * np.linspace(1, 0, xf)[:, None] + bed[:xf] * np.linspace(0, 1, xf)[:, None]
        bed = np.concatenate([a_, tail, bed[xf:]])
    bed = bed[:n]
    env = np.abs(voice).mean(axis=1)
    k = int(0.05 * SR)
    env = np.convolve(env, np.ones(k) / k, mode="same")
    act = np.clip(env / (np.percentile(env[env > 0], 90) * 0.25 + 1e-9), 0, 1)
    sm = int(0.25 * SR)
    act = np.convolve(act, np.ones(sm) / sm, mode="same")
    duck = 1 - 0.6 * np.clip(act, 0, 1)
    g_bed = 10 ** ((-27.0 - lufs(bed)) / 20)
    fi, fo = int(0.3 * SR), int(0.8 * SR)
    shape = np.ones(n, np.float32)
    shape[:fi] = np.linspace(0, 1, fi)
    shape[-fo:] = np.linspace(1, 0.15, fo)
    mix = voice + bed * (g_bed * duck * shape)[:, None]
    paper = ff_audio(SFX_DIR / "sfx_paper.mp3", 0.0, 2.0)
    g_p = 10 ** ((-26.0 - lufs(paper)) / 20)
    put(mix, paper, 0.05, g_p)
    put(mix, paper, tl["swap"], g_p)
    peak = float(np.abs(mix).max())
    if peak > 0.89:
        mix *= 0.89 / peak
    tl["levels"].update({"mix_lufs": round(lufs(mix), 2), "peak": round(peak, 3)})
    return mix.astype(np.float32), tl


SFX_DIR = Path("D:/Boyd Clips/boyd-brand/sfx")


def card_twist_v4(out_dir):
    """(6) The twist, v4: narration says what the page is, then her three quoted lines, each highlighted while she
    says it, then a pull back to all three marks and the source. As long as its content (about 27 s)."""
    mix, tl = tw4_audio()
    D = tl["D"]
    boxb, (fxb, fyb) = crop_up_box((376, 325), 132, OCT_BOYD, down=0.40)
    bg = Clip(S2, section_t(S2, 11000.0), D, boxb, blur=7, dim=0.40)
    p1 = PageCam(redacted_page(1))
    p2 = PageCam(redacted_page(2))
    header = StackPlate([("JUDGE BOYD GETS A PUBLIC WARNING", F(HEAD, 84), INK),
                         ("STATE COMMISSION ON JUDICIAL CONDUCT · JUNE 3, 2026", F(ARCH, 50, "Bold"), INK)], gap=12)
    hx = (W - header.w) // 2
    tag_a = StackPlate([("THE STATE'S PUBLIC WARNING · JUNE 3, 2026", F(ARCH, 50, "Bold"), INK)], pad=(30, 20))
    tag_b = StackPlate([("HER WORDS, OFF THE RECORD · OCT. 28, 2024", F(ARCH, 50, "Bold"), INK)], pad=(30, 20))
    src = StackPlate([("Source: Public Warning, CJC Nos. 24-0058 & 26-0278", F(ARCH, 50, "SemiBold"),
                       (215, 212, 205))], pad=(30, 18))
    pw_title = [line_band(1, 818, "PUBLIC", "WARNING")]
    otr_band, otr_toks = quote_tokens(2, 827, "“off", "record”")
    # each quote's bands and pen curve
    Q = []
    for q, qt in zip(TW4_QUOTES, tl["quotes"]):
        bands, toks = [], []
        for (ly, s_, e_) in q["lines"]:
            b_, t_ = quote_tokens(2, ly, s_, e_)
            bands.append(b_)
            toks.append(t_)
        T_, L_, ratio = pen_curve(bands, toks, qt["words"])
        qt["pen_match"] = round(ratio, 3)
        qt["highlight"] = [round(float(T_[0]), 3), round(float(T_[-1]), 3)]
        Q.append({"bands": bands, "T": T_, "L": L_, "spot": (min(b[1] for b in bands) - 10, max(b[3] for b in bands) + 10)})
    OVER = (908.0, 845.0, 1.40)
    QK = 1.50
    cams = [OVER] + [(883.0, float(q["cam_y"]), QK) for q in TW4_QUOTES] + [(900.0, 1150.0, 1.12)]   # end: all marks
    spots = [(738.0, 880.0)] + [q["spot"] for q in Q]      # finding 7 from "During"
    moves = tl["moves"] + [tl["end_move"]]
    TS = tl["swap"]
    SY = 575

    def seg(t):
        """(index of the current framing, eased progress into the next one)"""
        for i, (m0, m1) in enumerate(moves):
            if t < m0:
                return i, 0.0
            if t < m1:
                return i, eio((t - m0) / (m1 - m0))
        return len(moves), 0.0

    def cam2(t):
        i, m = seg(t)
        a = cams[i]
        b = cams[min(i + 1, len(cams) - 1)]
        z = 1 + 0.05 * drift(max(0.0, t - TS) / max(1.0, D - TS))     # a slow push that never stops
        cx, cy, k = (lerp(a[j], b[j], m) for j in range(3))
        sw = ramp(t, TS, 0.75, eio)
        return cx, cy, k * z, W / 2 + (1 - sw) * W * 1.1, SY

    def spot(t):
        i, m = seg(t)
        if i >= len(spots):
            return spots[-1], 0.0
        a = spots[i]
        b = spots[i + 1] if i + 1 < len(spots) else a
        k = ramp(t, tl["narration"][[_norm(w[0]) for w in tl["narration"]].index("it")][1], 0.6)
        if i == len(spots) - 1:              # the last move is the pull back: the spotlight lifts
            k *= 1 - m
        return (lerp(a[0], b[0], m), lerp(a[1], b[1], m)), k

    vid = Path(os.environ.get("TEMP", str(out_dir))) / "twist_v4_video.mp4"
    out = Out(vid)
    pw0, pw1 = tl["pw_hl"]
    o0, o1 = tl["otr_hl"]
    q_first = tl["quotes"][0]["card_clip"][0]
    for t in frames(D):
        fr = zoom(bg.next(), 1.0 + 0.20 * drift(t / D), fxb, fyb).convert("RGBA")
        sw = ramp(t, TS, 0.75, eio)
        if sw < 1.0:            # page 1: the title, PUBLIC WARNING marked while the narrator says "publicly warned"
            cy1 = 690 - 60 * (1 - eo(t / 0.8))
            c1 = (850, cy1, 0.80 + 0.08 * drift(t / max(TS, 1.0)), W / 2 - sw * W * 1.1, 640)
            p1.render(fr, *c1, a=ramp(t, 0.1, 0.5))
            if t >= pw0:
                fr = highlight(fr, screen(pw_title, *c1), c01((t - pw0) / max(0.3, pw1 - pw0)))
        if t >= TS:
            cx, cy, k, sx, sy = cam2(t)
            p2.render(fr, cx, cy, k, sx, sy)
            (y0, y1), ks = spot(t)
            fr = spotlight(fr, sy + (y0 - cy) * k, sy + (y1 - cy) * k, ks)
            if t >= o0:         # "off the record" marked as the narrator says it
                fr = highlight(fr, screen([otr_band], cx, cy, k, sx, sy), c01((t - o0) / max(0.3, o1 - o0)))
            for q in Q:         # each quote marked word by word as she says it; the marks stay on the paper
                if t >= q["T"][0]:
                    fr = highlight(fr, screen(q["bands"], cx, cy, k, sx, sy), float(np.interp(t, q["T"], q["L"])))
        if t < TS + 0.5:
            header.draw(fr, hx, 36, t, t_in=0.0, first=0.1, stagger=0.2, t_out=TS, out_dur=0.4)
        if TS + 0.5 <= t < q_first:
            tag_a.draw(fr, 70, 36, t, t_in=TS + 0.6, first=0.1, t_out=q_first - 0.45, out_dur=0.3)
        if t >= q_first - 0.2:
            tag_b.draw(fr, 70, 36, t, t_in=q_first - 0.15, first=0.1, t_out=tl["end_move"][0] + 0.6, out_dur=0.35)
        if t >= tl["end_move"][0] + 0.9:
            src.draw(fr, 70, 36, t, t_in=tl["end_move"][0] + 0.95, first=0.1)    # top: the marks stay clear
        kd = ramp(t, D - 0.45, 0.45, ein)        # a short dip so the cut into the dark outcome card is clean
        if kd > 0:
            fr = Image.blend(fr, Image.new("RGBA", fr.size, (8, 9, 11, 255)), 0.55 * kd)
        out.write(fr)
    bg.close()
    msg = out.close()
    wav = vid.with_suffix(".wav")
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    subprocess.run([FF, "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-", str(wav)],
                   input=pcm.tobytes(), check=True)
    dst = out_dir / "twist_v4.mp4"
    subprocess.run([FF, "-v", "error", "-y", "-i", str(vid), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(dst)],
                   check=True)
    tl["narration"] = [[w, round(s, 3), round(e, 3)] for w, s, e in tl["narration"]]
    (out_dir / "twist_v4.beats.json").write_text(json.dumps(tl, indent=1, default=float), encoding="utf-8")
    return f"{dst.name}: {msg} + audio {len(mix) / SR:.2f} s, levels {tl['levels']}"


# ------------------------------------------------------------------------------------------------ outcome
def face_crop(m, w, h, face_frac=0.42, eye_line=0.42):
    """A w x h crop of a booking photo framed on the face: the face centred left-right, its centre at `eye_line` of
    the height, the face about `face_frac` of the height (Nathan 2026-10-12 on the first outcome card: "center his
    face"). Falls back to a plain centre crop when no face is found."""
    import cv2
    import numpy as np
    a = cv2.cvtColor(np.asarray(m), cv2.COLOR_RGB2BGR)
    det = cv2.FaceDetectorYN.create(str(ROOT / "models" / "yunet.onnx"), "", (a.shape[1], a.shape[0]), 0.6)
    _, faces = det.detect(a)
    if faces is None or not len(faces):
        s = max(w / m.width, h / m.height)
        r = m.resize((int(m.width * s) + 1, int(m.height * s) + 1), Image.LANCZOS)
        return r.crop(((r.width - w) // 2, (r.height - h) // 2, (r.width - w) // 2 + w, (r.height - h) // 2 + h))
    fx, fy, fw, fh = max(faces, key=lambda f: f[2] * f[3])[:4]
    ch = min(m.height, fh / face_frac)
    cw = ch * w / h
    if cw > m.width:
        cw = m.width
        ch = cw * h / w
    cx, cy = fx + fw / 2, fy + fh / 2
    x0 = min(max(0.0, cx - cw / 2), m.width - cw)
    y0 = min(max(0.0, cy - eye_line * ch), m.height - ch)
    return m.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize((w, h), Image.LANCZOS)


def card_outcome(out_dir, mode="slot", mugshot=None, D=12.0):
    """(7) Where he is now, in plain words (Nathan 2026-10-12: "what do you even mean not booked again??" -> he picked
    "NO NEW ARRESTS / SINCE HE GOT OUT"): the answer first and biggest, then one line about every 2 s, then the source."""
    box, (fx, fy) = crop_up_box((220, 331), 64, DEC_COURT)
    bg = Clip(S3, section_t(S3, 6700.0), D, box, blur=7, dim=0.36)
    photo = mode in ("slot", "photo")
    x = 640 if photo else 200
    big1 = text_sprite("NO NEW ARRESTS", F(HEAD, 112), INK)
    big2 = text_sprite("SINCE HE GOT OUT", F(HEAD, 112), HOT)
    f = F(HEAD, 64)
    rows = [("DEC. 2024", "SHE GAVE HIM ONE MORE CHANCE"), ("JUNE 2025", "OUT AFTER 11 MONTHS IN JAIL")]
    row_sp = []
    for when, what in rows:
        im = Image.new("RGBA", (int(f.getlength(when) + 30 + f.getlength(what) + 8), 90), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.text((0, 45), when, font=f, fill=GOLD + (255,), anchor="lm")
        d.text((f.getlength(when) + 30, 45), what, font=f, fill=INK + (255,), anchor="lm")
        row_sp.append(Sprite(im, blur=10, strength=180, off=(0, 4)))
    foot = text_sprite("Source: Bexar County jail records, Oct. 2026", F(ARCH, 50, "SemiBold"),
                       (215, 212, 205))
    px, py, pw_, ph_ = 110, 170, 470, 590
    slot = None
    if photo:
        im = Image.new("RGBA", (pw_ + 24, ph_ + 24), (240, 238, 232, 255))
        if mode == "photo" and mugshot:
            im.paste(face_crop(Image.open(mugshot).convert("RGB"), pw_, ph_), (12, 12))
        else:   # the empty slot: the photo waits for the county's reply (a hearing frame never stands in)
            d = ImageDraw.Draw(im)
            d.rectangle((12, 12, 12 + pw_, 12 + ph_), fill=(46, 48, 52, 255))
            d.text((12 + pw_ / 2, 12 + ph_ / 2 - 40), "BOOKING", font=F(ARCH, 54, "Bold"), fill=(150, 150, 150, 255),
                   anchor="mm")
            d.text((12 + pw_ / 2, 12 + ph_ / 2 + 40), "PHOTO", font=F(ARCH, 54, "Bold"), fill=(150, 150, 150, 255),
                   anchor="mm")
        slot = Sprite(im)
    ROW_Y = [470, 590]
    T = [0.25, 2.25, 4.25, 6.0]          # the answer, then a line every 2 s, then the source
    name = {"slot": "outcome_slot.mp4", "photo": "outcome_photo.mp4", "none": "outcome_nophoto.mp4"}[mode]
    out = Out(out_dir / name)
    for t in frames(D):
        fr = zoom(bg.next(), 1.0 + 0.12 * drift(t / D), fx, fy).convert("RGBA")
        if slot:
            k = ramp(t, 0.15, 0.5)
            slot.draw(fr, px - 12, py - 12 + 30 * (1 - k), a=k)
        k = ramp(t, T[0], 0.34, eob)
        a = ramp(t, T[0], 0.15)
        big1.draw(fr, x, 150, a=a, scale=0.88 + 0.12 * k)
        k2 = ramp(t, T[0] + 0.25, 0.34, eob)
        big2.draw(fr, x, 275, a=ramp(t, T[0] + 0.25, 0.15), scale=0.88 + 0.12 * k2)
        d = ImageDraw.Draw(fr)
        for i, (sp, y) in enumerate(zip(row_sp, ROW_Y)):
            at = T[1 + i]
            k = ramp(t, at, 0.4)
            if k <= 0:
                continue
            r = 20 * ramp(t, at, 0.3, eob)
            d.ellipse((x + 20 - r, y + 45 - r, x + 20 + r, y + 45 + r), fill=ACCENT + (255,))
            if i > 0:       # the timeline line grows down from the dot above
                gy = ROW_Y[i - 1] + 45 + 22 + (y - ROW_Y[i - 1] - 44) * ramp(t, at - 0.1, 0.35, eio)
                d.rectangle((x + 17, ROW_Y[i - 1] + 67, x + 23, gy), fill=ACCENT + (255,))
            sp.draw(fr, x + 70 - 30 * (1 - k), y, a=k)
        kf = ramp(t, T[3], 0.45)
        foot.draw(fr, x, 760 + 16 * (1 - kf), a=kf)
        out.write(fr)
    bg.close()
    return out.close() + f" [repeats {bg.repeats}]"


# ------------------------------------------------------------------------------------------------ outro
def card_outro(out_dir, D=14.0):
    """(8) Outro, 14 s: the question, and the spaces Studio's end-screen elements sit on."""
    box, (fx, fy) = crop_up_box((210, 325), 61, DEC_COURT)
    bg = Clip(S3, section_t(S3, 7270.0), D, box, blur=8, dim=0.30)
    q1 = text_sprite("OUT OF LINE, OR WHAT", F(HEAD, 104), INK)
    q2 = text_sprite("HE NEEDED TO HEAR?", F(HEAD, 104), HOT)
    lab_v = text_sprite("WATCH NEXT", F(ARCH, 64, "Bold"), (230, 230, 230), shadow=False)
    lab_s = text_sprite("SUBSCRIBE", F(ARCH, 56, "Bold"), (230, 230, 230), shadow=False)
    VB = (190, 470, 990, 920)
    SC = (1480, 700, 180)
    out = Out(out_dir / "outro.mp4")
    for t in frames(D):
        fr = zoom(bg.next(), 1.0 + 0.14 * drift(t / D), fx, fy).convert("RGBA")
        k1 = ramp(t, 0.15, 0.45)
        q1.draw(fr, (W - q1.w) / 2, 120 - 30 * (1 - k1), a=k1)
        k2 = ramp(t, 0.45, 0.4, eob)
        q2.draw(fr, (W - q2.w) / 2, 240, a=ramp(t, 0.45, 0.15), scale=0.86 + 0.14 * k2)
        ke = ramp(t, 1.3, 0.6)
        if ke > 0:
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            g = 30 * (1 - ke)
            d.rectangle((VB[0] - g, VB[1] - g, VB[2] + g, VB[3] + g), fill=(0, 0, 0, 90), outline=(230, 230, 230, 255),
                        width=6)
            r = SC[2] + g
            d.ellipse((SC[0] - r, SC[1] - r, SC[0] + r, SC[1] + r), fill=(0, 0, 0, 90), outline=(230, 230, 230, 255),
                      width=6)
            fr.alpha_composite(fade(lay, ke))
            lab_v.draw(fr, (VB[0] + VB[2]) / 2 - lab_v.w / 2, (VB[1] + VB[3]) / 2 - lab_v.h / 2, a=ke)
            lab_s.draw(fr, SC[0] - lab_s.w / 2, SC[1] - lab_s.h / 2, a=ke)
        out.write(fr)
    bg.close()
    return out.close() + f" [repeats {bg.repeats}]"


# ================================================================================================ jobs
def jobs(mugshot=None):
    j = {
        "then_now": (card_then_now, ()),
        "date_jump": (card_date_jump, ()),
        "your_call": (card_your_call, ()),
        "legal_deferred": (card_legal, ("legal_deferred_adjudication", "DEFERRED ADJUDICATION",
                                        ["No guilty finding yet.", "Finish it and the case is dismissed."], 6.0)),
        "legal_off_record": (card_legal, ("legal_off_the_record", "OFF THE RECORD",
                                          ["The livestream kept running.", "A state warning quotes what's next."],
                                          5.0)),
        "tag_2min": (card_tag, ("tag_2_min_later", "2 MIN LATER")),
        "tag_5min": (card_tag, ("tag_5_min_later", "5 MIN LATER")),
        "tag_4min_next": (card_tag, ("tag_4_min_later_next_2022", "4 MIN LATER", "NEXT: THE 2022 CASE")),
        "twist": (card_twist, ()),
        "twist_v4": (card_twist_v4, ()),
        "outcome_slot": (card_outcome, ("slot",)),
        "outcome_nophoto": (card_outcome, ("none",)),
        "outro": (card_outro, ()),
    }
    if mugshot:
        j["outcome_photo"] = (card_outcome, ("photo", mugshot))
    return j


def run_job(name, fn, args):
    return name, fn(OUT, *args)


# ------------------------------------------------------------------------------------------------ sheet
def grab(path, t, rgba=False):
    cmd = [FF, "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
           "-pix_fmt", "rgba" if rgba else "rgb24", "-"]
    b = subprocess.run(cmd, capture_output=True).stdout
    return Image.frombytes("RGBA" if rgba else "RGB", (W, H), b)


def real_frame(path, src_t, face, fw, tile, down=0.35):
    box, _ = crop_up_box(face, fw, tile, down)
    clip = Clip(path, section_t(path, src_t), 0.1, box)
    im = clip.next()
    clip.close()
    return im


def contact_sheet():
    """A mid-frame of each card (overlays on a real frame) plus the same frames at 360 px, the phone width."""
    s2p, s2t, s2f = s2_source(10494.0, (822, 316), (846, 306))
    oct_bg = real_frame(s2p, s2t if s2p == S2 else 2.0, s2f, 64, OCT_COURT)
    dec_bg = real_frame(S3, 7236.0, (210, 325), 61, DEC_COURT)
    items = [("1 THEN / NOW", OUT / "jump_then_now.mp4", 1.6, None),
             ("2 DATE JUMP", OUT / "jump_date_dec10.mp4", 1.6, None),
             ("3 YOUR CALL", OUT / "your_call.mov", 2.0, oct_bg),
             ("4a LEGAL TERM", OUT / "legal_deferred_adjudication.mov", 3.0, oct_bg),
             ("4b OFF THE RECORD", OUT / "legal_off_the_record.mov", 2.5, oct_bg),
             ("5 TIME TAG", OUT / "tag_4_min_later_next_2022.mov", 1.5, dec_bg),
             ("6a TWIST: TITLE", OUT / "twist_state_warning.mp4", 6.5, None),
             ("6b TWIST: FINDING 7", OUT / "twist_state_warning.mp4", 14.0, None),
             ("6c TWIST: BILLY BAD", OUT / "twist_state_warning.mp4", 30.0, None),
             ("6d TWIST: FINDINGS", OUT / "twist_state_warning.mp4", 48.0, None),
             ("7 OUTCOME (slot)", OUT / "outcome_slot.mp4", 8.0, None),
             ("8 OUTRO", OUT / "outro.mp4", 7.0, None)]
    tiles = []
    for label, path, t, base in items:
        if not path.is_file():
            continue
        if path.suffix == ".mov":
            ov = grab(path, t, rgba=True)
            fr = base.convert("RGBA")
            fr.alpha_composite(ov)
            fr = fr.convert("RGB")
        else:
            fr = grab(path, t)
        tiles.append((label, fr))
    TW, TH, COLS = 640, 360, 3
    LBL = 44
    rows = (len(tiles) + COLS - 1) // COLS
    phone_w, phone_h = 360, 203
    PCOLS = 6
    prow = (len(tiles) + PCOLS - 1) // PCOLS
    sheet_w = COLS * TW + (COLS + 1) * 16
    sheet_h = rows * (TH + LBL + 16) + 16 + 60 + prow * (phone_h + 12) + 16
    sheet_w = max(sheet_w, PCOLS * (phone_w + 12) + 12)
    sh = Image.new("RGB", (sheet_w, sheet_h), (14, 14, 14))
    d = ImageDraw.Draw(sh)
    lf = ImageFont.truetype(ARCH, 30)
    lf.set_variation_by_name("Bold")
    for i, (label, fr) in enumerate(tiles):
        r, cidx = divmod(i, COLS)
        x, y = 16 + cidx * (TW + 16), 16 + r * (TH + LBL + 16)
        d.text((x, y + 4), label, font=lf, fill=(255, 210, 60))
        sh.paste(fr.resize((TW, TH), Image.LANCZOS), (x, y + LBL))
    y0 = 16 + rows * (TH + LBL + 16)
    d.text((16, y0 + 10), "PHONE SIZE: each frame at 360 px wide (not upscaled)", font=lf, fill=(255, 210, 60))
    y0 += 60
    phones = []
    for i, (label, fr) in enumerate(tiles):
        r, cidx = divmod(i, PCOLS)
        ph = fr.resize((phone_w, phone_h), Image.LANCZOS)
        phones.append(ph)
        sh.paste(ph, (12 + cidx * (phone_w + 12), y0 + r * (phone_h + 12)))
    dst = UP / "pilot" / "cards_sheet.jpg"
    sh.save(dst, quality=92)
    # the phone row alone, at 1:1, for an honest look at phone size
    pr = Image.new("RGB", (PCOLS * (phone_w + 12) + 12, prow * (phone_h + 12) + 12), (14, 14, 14))
    for i, ph in enumerate(phones):
        r, cidx = divmod(i, PCOLS)
        pr.paste(ph, (12 + cidx * (phone_w + 12), 12 + r * (phone_h + 12)))
    pr.save(UP / "pilot" / "cards_phone_row.png")
    return dst


def check_redaction():
    """Tesseract on the redacted pages must find no defendant name (positive control: the raw page finds them)."""
    tess = "C:/Program Files/Tesseract-OCR/tesseract.exe"
    res = {}
    tmp = OUT / "_redaction"
    tmp.mkdir(parents=True, exist_ok=True)
    for n in (1, 2):
        for label, im in (("raw", Image.open(SCJC / f"p{n}_200dpi.png").convert("RGB")), ("redacted", redacted_page(n))):
            p = tmp / f"p{n}_{label}.png"
            im.save(p)
            txt = subprocess.run([tess, str(p), "-"], capture_output=True).stdout.decode("utf-8", "replace").lower()
            res[f"p{n}_{label}"] = {k: txt.count(k) for k in NAMES}
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--sheet-only", action="store_true")
    ap.add_argument("--mugshot")
    ap.add_argument("--check-redaction", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.check_redaction:
        print(json.dumps(check_redaction(), indent=1))
        sys.exit(0)
    if not a.sheet_only:
        todo = {k: v for k, v in jobs(a.mugshot).items() if not a.only or k in a.only}
        with ProcessPoolExecutor(max_workers=min(a.workers, len(todo))) as ex:
            futs = [ex.submit(run_job, k, fn, args) for k, (fn, args) in todo.items()]
            for fu in as_completed(futs):
                try:
                    k, msg = fu.result()
                    print("ok", k, msg, flush=True)
                except Exception as e:      # one failed card must not hide the others' results
                    print("FAILED", repr(e), flush=True)
    print("sheet", contact_sheet())
