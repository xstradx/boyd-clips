"""Approved 2026-10-05 glide renderer. Runtime supplies case-specific assets.

Motion, caption layout, crop and ducking source: final poll-worker build.
"""
import math
from PIL import Image, ImageDraw, ImageFilter

def clamp(x):
    return min(max(x, 0.0), 1.0)

def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)

def ease_out(x):                                  # cubic
    x = clamp(x)
    return 1 - (1 - x) ** 3

def back_out(x, s=1.7):
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)

def spring(k, f=7.5, z=0.32):                     # damped spring 0 -> 1 with a soft overshoot
    if k <= 0:
        return 0.0
    return 1 - math.exp(-z * f * 2 * math.pi * k / 2.2) * math.cos(f * k * math.pi * 0.9)

def tokens(idx):
    out = []
    for j in idx:
        w_ = words[j]["w"].upper().strip(".,")
        if w_.startswith("-") and out:
            out[-1] = (out[-1][0] + w_, out[-1][1])
        else:
            out.append((w_, j))
    return out

def word_img(text, size, color):
    key = (text, size, color)
    if key not in _cache:
        f = anton(size)
        bb = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=f, stroke_width=max(6, size // 14))
        pad = 40
        im = Image.new("RGBA", (bb[2] + pad * 2, bb[3] + pad * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad + 4, pad + 8), text, font=f, fill=(0, 0, 0, 150))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
        if color == RED:
            gl = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(gl).text((pad, pad), text, font=f, fill=(255, 30, 30, 160))
            im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(16)))
        d.text((pad, pad), text, font=f, fill=color, stroke_width=max(6, size // 14), stroke_fill=(0, 0, 0))
        _cache[key] = im
    return _cache[key]

def mix(a, b, x):
    return tuple(int(a[i] + (b[i] - a[i]) * x) for i in range(3))

def card_span(i):
    s = words[CARDS[i][0][0]]["t"]
    e = words[CARDS[i + 1][0][0]]["t"] if i + 1 < len(CARDS) else END
    return s, e

def _layout(toks, sizes, gap, upto_t):
    """x of each token's centre for the words already spoken by upto_t, the visible run centred on the screen."""
    vis = [n for n, (_, j) in enumerate(toks) if words[j]["t"] <= upto_t] or [0]
    widths = [word_img(w_, sz, WHITE).width - 80 for (w_, _), sz in zip(toks, sizes)]
    run = sum(widths[n] for n in vis) + gap * (len(vis) - 1)
    full = sum(widths) + gap * (len(toks) - 1)
    fit = min(1.0, (W - 70) / full)
    x = (W - run * fit) / 2
    xs = []
    for n, wd in enumerate(widths):
        xs.append(x + wd * fit / 2)
        x += (wd + gap) * fit
    return xs, fit

def draw_card(img, i, t):
    """The whole line is on screen from its first word; it enters as ONE smooth motion (the style) and the red
    highlight slides from word to word as each is said. Big words: the dramatic ones (BIG)."""
    s, e = card_span(i)
    idx, punch = CARDS[i]
    toks = tokens(idx)
    single = all(j in BIG for _, j in toks)
    sizes = [(190 if single else 150) if j in BIG else 96 for _, j in toks]
    gap = 26
    xs, fit = _layout(toks, sizes, gap, 1e9)              # the full line, centred, fixed for the card's life
    k = t - s + (0.4 if i == 0 else 0.0)                 # the first line is already in place on frame one
    if STYLE == "glide":
        p = ease_out(k / 0.26)
        appear, sc, dy, blur = clamp(k / 0.12), 0.92 + 0.08 * p, 36 * (1 - p), 0
    elif STYLE == "slam":
        p = clamp(k / 0.16)
        appear, sc, dy, blur = clamp(k / 0.05), 1.35 - 0.35 * back_out(p, 2.4), 0.0, int(8 * (1 - p))
    else:
        sp = spring(k)
        appear, sc, dy, blur = clamp(k / 0.07), 0.6 + 0.4 * sp, 24 * (1 - min(1.0, sp)), 0
    exit_k = clamp((t - (e - 0.10)) / 0.10) if i + 1 < len(CARDS) else 0.0
    sc *= 1 - 0.10 * ease_io(exit_k)
    alpha = appear * (1 - ease_io(exit_k))
    if alpha <= 0.01:
        return
    line = Image.new("RGBA", (W, 420), (0, 0, 0, 0))     # the line drawn at rest, then moved/scaled as one piece
    for n, ((w_, j), size) in enumerate(zip(toks, sizes)):
        kw = t - words[j]["t"]
        nxt = words[j + 1]["t"] if j + 1 < len(words) else END
        big = j in BIG
        if kw < 0:
            col_x = 0.0
        elif big or words[j]["t"] <= t < nxt:
            col_x = clamp(kw / 0.09)
        else:
            col_x = 1.0 - clamp((t - nxt) / 0.15)
        base = word_img(w_, size, WHITE if col_x < 0.5 else RED)
        if 0.05 < col_x < 0.95:
            other = word_img(w_, size, RED if col_x < 0.5 else WHITE)
            base = Image.blend(base, other, col_x if col_x < 0.5 else 1 - col_x)
        if fit < 1:
            base = base.resize((int(base.width * fit), int(base.height * fit)), Image.BICUBIC)
        line.alpha_composite(base, (int(xs[n] - base.width / 2), int(210 - base.height / 2)))
    im = line.resize((max(2, int(W * sc)), max(2, int(420 * sc))), Image.BICUBIC) if abs(sc - 1) > 1e-3 else line
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if alpha < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    img.alpha_composite(im, (int(W / 2 - im.width / 2), int(975 - im.height / 2 + dy)))

def zoom_at(t):
    z = 1.0 + 0.10 * ease_io(t / END)
    k = t - T_IMPACT
    if k >= 0:
        z += 0.08 * (back_out(k / 0.2) if k < 0.2 else math.exp(-(k - 0.2) * 2.4))
    return z

def shake(t):
    k = t - T_IMPACT
    if k < 0 or k > 0.5:
        return 0.0, 0.0
    a = 12 * math.exp(-k * 8)
    return a * math.sin(k * 80), a * math.cos(k * 63)

def half(src, t, trk, face_frac=0.30, eye_line=0.40):
    """The tile cropped to the slot around the SMOOTHED face track: the face sized to about face_frac of the slot
    (never past the tile), its centre at eye_line from the top, the push-in and shake on top."""
    cx, cy, fh = trk
    tw, th = src.size
    win_h = min(th, fh / face_frac) / zoom_at(t)
    win_w = win_h * W / HALF
    if win_w > tw:
        win_w, win_h = tw, tw * HALF / W
    dx, dy = shake(t)
    x0 = min(max(cx - win_w / 2 + dx * win_w / W, 0), tw - win_w)
    y0 = min(max(cy - eye_line * win_h + dy * win_h / HALF, 0), th - win_h)
    return src.resize((W, HALF), Image.LANCZOS, box=(x0, y0, x0 + win_w, y0 + win_h))

def draw_age(img, t):
    """AGE 64 pops up once beside his head in the caption style (Anton, white with the 64 red), then shrinks away."""
    k = t - T_AGE
    if k < 0 or k > 1.35:
        return
    if k < 1.1:
        sc = 0.55 + 0.45 * spring(k)
        alpha = clamp(k / 0.06)
    else:
        q = ease_io((k - 1.1) / 0.25)
        sc, alpha = 1.0 - 0.35 * q, 1.0 - q
    parts = [word_img("AGE", 104, WHITE), word_img(AGE_VALUE, 104, RED)]
    tw = sum(p.width - 80 for p in parts) + 18
    th = parts[0].height
    card = Image.new("RGBA", (tw + 80, th), (0, 0, 0, 0))
    x = 0
    for p in parts:
        card.alpha_composite(p, (x, 0))
        x += p.width - 80 + 18
    card = card.rotate(-4, expand=True, resample=Image.BICUBIC)
    im = card.resize((max(2, int(card.width * sc)), max(2, int(card.height * sc))), Image.BICUBIC)
    if alpha < 1:
        im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    cx, cy = 820, 250                                   # beside his head, clear of his face
    img.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))

def draw_graphic(img, t):
    k = t - (T_GRAPHIC - 0.06)
    if k < 0:
        return
    s = spring(k * 1.1)
    fly = 1 - ease_out(k / 0.22)                          # flies in from above with the swoosh
    wob = math.sin(k * 10) * math.exp(-k * 5) * 5
    w = max(4, int(780 * max(0.05, s)))
    h_ = max(4, int(graphic.height * w / graphic.width))
    im = graphic.resize((w, h_), Image.LANCZOS).rotate(-6 + wob, expand=True, resample=Image.BICUBIC)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.putalpha(im.getchannel("A").point(lambda a: int(a * 0.55)))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    cx, cy = W // 2, int(560 - 260 * fly)
    img.alpha_composite(sh, (cx - im.width // 2 + 14, cy - im.height // 2 + 26))
    img.alpha_composite(im, (cx - im.width // 2, cy - im.height // 2))

def frame(n):
    t = n / FPS
    fi = min(int(t * 30), len(bg_top) - 1)
    img = Image.new("RGBA", (W, H))
    img.paste(half(Image.open(bg_top[fi]).convert("RGB"), t, TRK_TOP[fi]), (0, 0))
    fb = min(fi, len(bg_bot) - 1)
    img.paste(half(Image.open(bg_bot[fb]).convert("RGB"), t, TRK_BOT[fb]), (0, HALF))
    kh = t - (T_GRAPHIC - 0.10)
    if kh > 0:                                            # the room blurs and darkens: the graphic is a graphic, on nobody
        a = ease_io(kh / 0.22)
        img = img.filter(ImageFilter.GaussianBlur(14 * a)).convert("RGBA")
        img.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(140 * a))))
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))       # a soft dark band behind the middle captions
    bd = ImageDraw.Draw(band)
    for i in range(300):
        bd.line([(0, 825 + i), (W, 825 + i)], fill=(0, 0, 0, int(95 * math.sin(math.pi * i / 300))))
    img.alpha_composite(band)
    k = t - T_IMPACT
    if 0 <= k < 0.10:
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(100 * (1 - k / 0.10)))))
    img.alpha_composite(_wm, (W // 2 - _wm.width // 2, H // 2 - _wm.height // 2))   # dead centre, behind the captions
    draw_age(img, t)
    draw_graphic(img, t)
    for i in range(len(CARDS)):
        s, e = card_span(i)
        if s - 0.01 <= t < e:
            draw_card(img, i, t)
    if t < words[0]["t"]:                                 # frame one already shows THIS, landed (no empty start)
        draw_card(img, 0, words[0]["t"] + 0.12)
    return img.convert("RGB")
