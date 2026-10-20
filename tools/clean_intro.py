"""The clean long-form intro ("dossier"), designed with Nathan in the 2026-10-14 grill.

    live   - the hearing plays inside thin REC corners; a dark tag slides in: green dot, 187TH DISTRICT COURT,
             SAN ANTONIO, TEXAS ("the little motion green thing")
    freeze - shutter; the courtroom camera freezes, zooms toward the defendant's face and drains to grey; red
             corner brackets snap onto her face; a tag types under it (THE DEFENDANT until records confirm a name)
    slide  - the face slides into a slot on the right and, when a records-verified booking photo exists,
             dissolves into it
    paper  - on the left, over a darker blurred backing, a real-looking court record slides in; a yellow marker
             swipes each line as the narrator says it ("the highlighting stuff")

Only the narration and sound effects play here; the courtroom audio is silent (Nathan: "turn Judge Boyd down").
Every fact on the paper must come from the hearing or a public record. Used by tools/clean_cut.py.
"""
from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIAL, ARIALB = "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"
RED = (220, 30, 30)
GREEN = (80, 220, 80)
MARKER = (255, 222, 60)
PAPER = (243, 240, 232)

LIVE_END, FREEZE_ZOOM, BRACKETS_AT, TYPE_AT = 2.2, 0.8, 2.9, 3.1
SLIDE_AT, SLIDE_DUR, PAPER_AT, MUG_AT = 4.1, 0.7, 4.5, 5.0
VO_START = 4.4
SLOT = (1150, 170, 600, 760)                      # x, y, w, h of the face / booking-photo slot on the right
BOX = (80, 130, 1080, 950)                        # darker backing behind the paper (x0, y0, x1, y1)
PAPER_RECT = (120, 170, 920, 750)                 # x, y, w, h


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _f(path, size):
    return ImageFont.truetype(path, size)


def _find(vw, cue, after=0.0):
    cue = re.sub(r"[^a-z0-9]", "", cue.lower())
    return next((a for a, _, w in vw if a >= after and re.sub(r"[^a-z0-9]", "", w.lower()).startswith(cue)), None)


def schedule(clip, vw, vo_dur):
    """When everything happens (s from the clip start). With "beats" the picture follows the narration:
    the voice starts right after the sting, the freeze/shutter/brackets land on the name ("freeze" cue), the
    slide and the record arrive on the "slide" cue, each marker swipe on its line's cue, and the intro ends
    0.7 s after the last word - no dead air (Nathan 2026-10-14: "a big chunk of it kind of like silent").
    Without beats: the fixed timings of the first version."""
    beats = clip.get("beats") or {}
    if beats:
        vo_start = float(beats.get("vo_start", 0.35))
        fz = _find(vw, beats["freeze"])
        sl = _find(vw, beats["slide"], (fz or 0) + 0.5)
        live_end = vo_start + (fz if fz is not None else 2.2) - 0.08     # shutter a hair before the name
        live_end = max(live_end, 1.9)                                    # the tag needs time to be read
        slide = vo_start + (sl if sl is not None else (fz or 2.2) + 2.0)
        slide = max(slide, live_end + 1.6)                               # brackets + typed name get their beat
    else:
        vo_start, live_end, slide = VO_START, LIVE_END, SLIDE_AT
    T = {"vo_start": vo_start, "live_end": live_end, "freeze_zoom": FREEZE_ZOOM,
         "brackets": live_end + 0.7, "type": live_end + 0.9, "slide": slide, "slide_dur": SLIDE_DUR,
         "paper": slide + 0.4, "mug": slide + 0.9}
    hl, floor, after = [], T["paper"] + 0.35, (slide - vo_start - 0.3) if beats else 0.0
    for ln in clip["paper"]["lines"]:
        hit = _find(vw, ln["cue"], after)
        t = max((vo_start + hit) if hit is not None else floor, floor)
        hl.append(t)
        floor = t + 0.45
        if hit is not None:
            after = hit + 0.05
    T["highlights"] = hl
    T["dur"] = round(max(vo_start + vo_dur + 0.7, hl[-1] + 1.2) * FPS) / FPS
    tag = clip.get("tag", "THE DEFENDANT")
    T["sfx"] = ([("whoosh", 0.2), ("shutter", live_end), ("key", T["brackets"])] +
                [("type", T["type"] + 0.09 * i) for i in range(max(1, len(tag) // 2))] +
                [("whoosh", slide), ("paper", T["paper"])] + [("marker", t) for t in hl])
    return T


def _corners(d, box, color, width, arm, alpha=255):
    x0, y0, x1, y1 = box
    c = color + (alpha,)
    for (ax, ay, bx, by) in ((x0, y0, x0 + arm, y0), (x0, y0, x0, y0 + arm), (x1 - arm, y0, x1, y0), (x1, y0, x1, y0 + arm),
                             (x0, y1 - arm, x0, y1), (x0, y1, x0 + arm, y1), (x1, y1 - arm, x1, y1), (x1 - arm, y1, x1, y1)):
        d.line((ax, ay, bx, by), fill=c, width=width)


def _cover(img):
    s = max(W / img.shape[1], H / img.shape[0])
    big = cv2.resize(img, (int(img.shape[1] * s) + 2, int(img.shape[0] * s) + 2), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (big.shape[0] - H) // 2, (big.shape[1] - W) // 2
    return big[y0:y0 + H, x0:x0 + W], s, x0, y0


def _warp(img, box, w, h, border=cv2.BORDER_REPLICATE):
    """Sub-pixel crop + scale (whole-pixel crops made the zooms choppy)."""
    x, y, bw, bh = [float(v) for v in box]
    sx, sy = w / bw, h / bh
    m = np.float32([[sx, 0, -x * sx], [0, sy, -y * sy]])
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=border)


def _zoom(img, z, cx, cy):
    """Zoom `img` (W x H) by z keeping (cx, cy) in place, clamped to the frame; sub-pixel smooth."""
    cw, ch = W / z, H / z
    x0 = min(max(cx - cw * (cx / W), 0), W - cw)
    y0 = min(max(cy - ch * (cy / H), 0), H - ch)
    return _warp(img, (x0, y0, cw, ch), W, H), (x0, y0)


def frames(clip, plan, lay, compose_fn, sched):
    src = plan["sources"][clip["src"]]
    at = float(clip["at"])
    cap = cv2.VideoCapture(str(src["path"]))
    T = sched
    LIVE = T["live_end"]
    cap.set(cv2.CAP_PROP_POS_MSEC, (at - LIVE - float(src["t0"])) * 1000)
    live = []
    for _ in range(int(round(LIVE * FPS)) + 1):
        ok, f = cap.read()
        if not ok:
            break
        live.append(f)
    cap.release()
    still = live[-1]
    tx, ty, tw, th = lay["court_tile"]
    th -= int(lay.get("label_px", 42))
    court = still[ty:ty + th, tx:tx + tw]
    cov, s, ox, oy = _cover(court)
    fx, fy, fw, fh = clip["face"]                                    # source pixels, measured (lip motion)
    face = ((fx - tx) * s - ox, (fy - ty) * s - oy, fw * s, fh * s)
    fcx, fcy = face[0] + face[2] / 2, face[1] + face[3] / 2
    zmax = min(1.45, 330 / face[3])                                  # stay soft-but-readable on a 58 px face
    blur_bg = cv2.GaussianBlur(cov, (0, 0), 14)
    dark_bg = (blur_bg.astype(np.float32) * 0.42).astype(np.uint8)
    mug = None
    if clip.get("mugshot"):
        m = cv2.imread(str(clip["mugshot"]))
        if m is not None:
            mug = _fit_slot(m, clip.get("mugshot_face"))
    tag = clip.get("tag", "THE DEFENDANT")
    paper = _paper_image(clip["paper"])
    mono_tag, live_font, live_small = _f(MONOB, 46), _f(ARIALB, 46), _f(ARIAL, 30)
    rec_font = _f(MONOB, 40)
    n = int(round(sched["dur"] * FPS))
    zoomed_last, face_card = None, None
    for i in range(n):
        t = i / FPS
        if t < LIVE:                                                 # live: panels with REC corners and the tag
            fr = compose_fn(live[min(i, len(live) - 1)], lay)
            img = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).convert("RGBA")
            ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            vf = 1 - ease((t - (LIVE - 0.4)) / 0.4)
            _corners(d, (70, 60, W - 70, H - 60), (255, 255, 255), 5, 80, int(230 * vf))
            if int(t * 2) % 2 == 0:
                d.ellipse((112, 98, 136, 122), fill=RED + (int(255 * vf),))
            d.text((150, 92), "REC", font=rec_font, fill=(255, 255, 255, int(255 * vf)))
            d.text((W - 420, 92), f"00:00:0{int(t)}:{int((t % 1) * 30):02d}", font=rec_font, fill=(255, 255, 255, int(255 * vf)))
            lt = ease((t - 0.25) / 0.35) * (1 - ease((t - (LIVE - 0.35)) / 0.3))
            if lt > 0:
                x = 110 - 60 * (1 - lt)
                d.rounded_rectangle((x, 870, x + 760, 985), 10, fill=(20, 20, 24, int(225 * lt)))
                d.text((x + 30, 882), "187TH DISTRICT COURT", font=live_font, fill=(255, 255, 255, int(255 * lt)))
                d.ellipse((x + 32, 947, x + 47, 962), fill=GREEN + (int(255 * lt),))
                d.text((x + 58, 937), "SAN ANTONIO, TEXAS", font=live_small, fill=(222, 222, 222, int(255 * lt)))
            img.alpha_composite(ov)
            yield cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
            continue
        tf = t - LIVE
        if t < T["slide"]:                                             # freeze: zoom, grey, brackets, typed tag
            k = ease(tf / T["freeze_zoom"])
            z = 1 + (zmax - 1) * k
            zi, (x0, y0) = _zoom(cov, z, fcx, fcy)
            grey = cv2.cvtColor(cv2.cvtColor(zi, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            g = ease(tf / 0.6) * 0.8
            fr = cv2.addWeighted(zi, 1 - g, grey, g, 0)
            if tf < 0.08:                                            # shutter flash
                fr = cv2.addWeighted(fr, 0.5, np.full_like(fr, 255), 0.5, 0)
            bx0, by0 = (face[0] - x0) * z, (face[1] - y0) * z
            bw, bh = face[2] * z, face[3] * z
            pad = 0.55 * bh
            box = (bx0 - pad, by0 - pad, bx0 + bw + pad, by0 + bh + pad)
            img = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).convert("RGBA")
            ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            if t >= T["brackets"]:
                e = 1 + 0.10 * (1 - ease((t - T["brackets"]) / 0.18))
                cx, cy, hw, hh = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, (box[2] - box[0]) / 2 * e, (box[3] - box[1]) / 2 * e
                _corners(d, (cx - hw, cy - hh, cx + hw, cy + hh), RED, 9, int(min(hw, hh) * 0.55))
            if t >= T["type"]:
                shown = tag[:int((t - T["type"]) * 22) + 1]
                tw_ = d.textlength(tag, font=mono_tag)
                tx_ = (box[0] + box[2]) / 2 - tw_ / 2 - 18
                ty_ = min(box[3] + 24, H - 110)
                d.rectangle((tx_, ty_, tx_ + tw_ + 36, ty_ + 70), fill=(12, 12, 12, 235))
                d.text((tx_ + 18, ty_ + 9), shown + ("_" if int(t * 3) % 2 == 0 else ""), font=mono_tag, fill=(255, 255, 255, 255))
            img.alpha_composite(ov)
            zoomed_last = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
            face_card = (fr, box)
            yield zoomed_last
            continue
        # slide + paper + booking photo
        fr_src, box = face_card
        cw = (box[2] - box[0]) * 1.35
        chh = cw * SLOT[3] / SLOT[2]
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + (box[3] - box[1]) * 0.12
        x0c = int(min(max(cx - cw / 2, 0), W - cw))
        y0c = int(min(max(cy - chh / 2, 0), H - chh))
        card = _warp(fr_src, (x0c, y0c, cw, chh), SLOT[2], SLOT[3])
        if mug is not None and t >= T["mug"]:
            mk = ease((t - T["mug"]) / 0.6)
            card = cv2.addWeighted(card, 1 - mk, mug, mk, 0)
        k = ease((t - T["slide"]) / T["slide_dur"])
        bgk = ease((t - T["slide"]) / 0.5)
        base = cv2.addWeighted(zoomed_last, 1 - bgk, dark_bg, bgk, 0)
        sx = x0c + (SLOT[0] - x0c) * k
        sy = y0c + (SLOT[1] - y0c) * k
        sw = cw + (SLOT[2] - cw) * k
        sh_ = chh + (SLOT[3] - chh) * k
        # 1) the darker backing and the record go down first, so the sliding card always rides on top of them
        img = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB)).convert("RGBA")
        pk = ease((t - T["paper"]) / 0.4)
        if pk > 0:
            pl = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(pl).rectangle(BOX, fill=(0, 0, 0, int(190 * pk)))
            px = PAPER_RECT[0] - int((1 - pk) * 160)
            pimg = _marked(paper, clip["paper"], [ease((t - h) / 0.35) for h in sched["highlights"]])
            pimg.putalpha(int(255 * pk))
            pl.alpha_composite(pimg, (px, PAPER_RECT[1]))
            img.alpha_composite(pl)
        base = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
        # 2) the card moves on a sub-pixel affine path (no 1 px stepping), composited through its own mask
        m = np.float32([[sw / SLOT[2], 0, sx], [0, sh_ / SLOT[3], sy]])
        moved = cv2.warpAffine(card, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        mask = cv2.warpAffine(np.full((SLOT[3], SLOT[2]), 255, np.uint8), m, (W, H), flags=cv2.INTER_LINEAR)
        a_ = (mask.astype(np.float32) / 255.0)[..., None]
        base = (base.astype(np.float32) * (1 - a_) + moved.astype(np.float32) * a_).astype(np.uint8)
        # 3) its red frame and label on top of everything
        img = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB)).convert("RGBA")
        ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.rectangle((sx - 4, sy - 4, sx + sw + 4, sy + sh_ + 4), outline=RED + (255,), width=6)
        if k >= 1:
            label = (clip.get("mugshot_caption") or "BOOKING PHOTO") if mug is not None and t >= T["mug"] + 0.3 else tag
            tw_ = d.textlength(label, font=mono_tag)
            lx = SLOT[0] + SLOT[2] / 2 - tw_ / 2 - 18
            d.rectangle((lx, SLOT[1] + SLOT[3] + 18, lx + tw_ + 36, SLOT[1] + SLOT[3] + 88), fill=(12, 12, 12, 235))
            d.text((lx + 18, SLOT[1] + SLOT[3] + 27), label, font=mono_tag, fill=(255, 255, 255, 255))
        img.alpha_composite(ov)
        yield cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def _fit_slot(img, face=None):
    """Crop a booking photo to the slot's aspect, centred on the face when known."""
    h, w = img.shape[:2]
    asp = SLOT[2] / SLOT[3]
    cw, ch = (w, w / asp) if w / h < asp else (h * asp, h)
    cx = (face[0] + face[2] / 2) if face else w / 2
    cy = (face[1] + face[3] / 2) if face else h * 0.45
    x0 = int(min(max(cx - cw / 2, 0), w - cw))
    y0 = int(min(max(cy - ch / 2, 0), h - ch))
    return cv2.resize(img[y0:y0 + int(ch), x0:x0 + int(cw)], (SLOT[2], SLOT[3]), interpolation=cv2.INTER_LANCZOS4)


_LAYOUT = {}


def _paper_image(spec):
    """The record as an RGBA image; line boxes are kept for the marker."""
    pw, ph = PAPER_RECT[2], PAPER_RECT[3]
    im = Image.new("RGBA", (pw, ph), PAPER + (255,))
    rng = np.random.default_rng(7)
    grain = (rng.normal(0, 3.2, (ph, pw)).clip(-8, 8)).astype(np.int16)
    arr = np.array(im).astype(np.int16)
    for c in range(3):
        arr[:, :, c] = (arr[:, :, c] + grain).clip(0, 255)
    im = Image.fromarray(arr.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    head, sub, kf, vf = _f(MONOB, 34), _f(MONO, 21), _f(MONOB, 25), _f(MONO, 25)
    d.text((40, 34), spec["header"], font=head, fill=(20, 20, 20, 255))
    d.text((40, 84), spec["sub"], font=sub, fill=(70, 70, 70, 255))
    d.line((40, 122, pw - 40, 122), fill=(40, 40, 40, 255), width=3)
    y, boxes = 146, []
    for ln in spec["lines"]:
        d.text((40, y), ln["k"] + ":", font=kf, fill=(20, 20, 20, 255))
        rows = [ln["v"]] + ([ln["v2"]] if ln.get("v2") else [])
        top = y + 34
        for r in rows:
            d.text((40, top), r, font=vf, fill=(25, 25, 25, 255))
            top += 32
        boxes.append((34, y + 30, 34 + max(d.textlength(r, font=vf) for r in rows) + 14, top + 4))
        y = top + 22
    d.text((40, ph - 46), spec.get("footer", "SOURCE: OPEN-COURT RECORD, 187TH DISTRICT COURT"), font=_f(MONO, 17),
           fill=(110, 110, 110, 255))
    _LAYOUT[id(spec)] = boxes
    return im


def _marked(paper, spec, ks):
    out = paper.copy()
    ov = Image.new("RGBA", out.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for (x0, y0, x1, y1), k in zip(_LAYOUT[id(spec)], ks):
        if k > 0:
            d.rectangle((x0, y0, x0 + (x1 - x0) * k, y1), fill=MARKER + (120,))
    return Image.alpha_composite(out, ov)
