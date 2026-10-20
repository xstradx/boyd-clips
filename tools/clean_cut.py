"""Clean long-form renderer: real courtroom footage, captions, restrained motion, the channel logo.

Nathan's direction, 2026-10-14 (docs/verdicts/team_A_verdicts.md, grill rounds and the motion grill): real
court-cam footage; a cold open, the sting, a case card built on a REAL frame whose facts animate in on the
narrator's words, then the hearing with the courtroom on the left and Boyd on the right; slow push-ins only on
the biggest lines; light moving text (key-word pops, number callouts, one quote highlight, labels when someone
new speaks) in the TTT headline font with red bars; quick flow dissolves between parts; a question end card.
Length comes from the story (no eight-minute floor). Captions are read line by line and never show names.

The cut plan (JSON) is the only input, so a planner can write it:

    {
      "sources":  {"A": {"path": ".../src.mp4", "t0": 9310.0}},
      "layout":   {"kind": "2up", "boyd_tile": [x,y,w,h], "court_tile": [x,y,w,h], "label_px": 42,
                   "boyd_crop": [x,y,w,h], "court_crop": [x,y,w,h], "boyd_side": "right"},
      "words": ".../words_large.json", "caption_fixes": {...}, "names": [...],
      "vo": {"path": ".../vo.mp3", "speed": 1.12},
      "timeline": [
        {"id": "cold", "kind": "court", "src": "B", "a": 10874.3, "b": 10889.3},
        {"kind": "sting", "path": "D:/Boyd Clips/boyd-brand/sting_topple.mp4"},
        {"kind": "card", "src": "A", "at": 9400.0, "in": "flow",
         "lines": [{"label": "CAUGHT WITH:", "value": "28 GRAMS OF METH", "cue": "grams"}]},
        {"id": "body", "kind": "court", "src": "A", "a": 9473.3, "b": 9479.9, "in": "flow"},
        {"kind": "end", "text": "TOO HARSH, OR WHAT SHE NEEDED?", "dur": 7.0, "in": "flow"}
      ],
      "overlays": [
        {"type": "push",   "a": 10970.4, "b": 10972.2, "panel": "boyd", "zoom": 0.07},
        {"type": "word",   "t": 10971.5, "text": "CONSEQUENCES", "panel": "boyd"},
        {"type": "number", "t": 11031.0, "text": "5 YEARS IN PRISON"},
        {"type": "quote",  "a": 10881.4, "b": 10889.0, "clips": ["body"]},
        {"type": "label",  "t": 10781.2, "text": "HER LAWYER", "panel": "court"}
      ],
      "out": ".../video.mp4"
    }

Overlay times are hearing (source) seconds; an overlay applies to every court clip containing it unless it names
`clips` by id. Local tools only (OpenCV, PIL, FFmpeg); no model sees a frame.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from boydclips.source_frame import fit_available_tile
W, H, FPS = 1920, 1080, 30
FONTS = ROOT / "assets" / "fonts"
CAP_FONT = FONTS / "Archivo-Var.ttf"
HEAD_FONT = FONTS / "TTTHeadline-Regular.ttf"
LABEL_FONT = FONTS / "Oswald-Var.ttf"
BRAND = Path(r"D:/Boyd Clips/boyd-brand")
LOGO = BRAND / "logo_transparent.png"
WHOOSH = BRAND / "sfx" / "sfx_whoosh.mp3"
BED = BRAND / "sfx" / "music_bed.mp3"
RED = (214, 32, 40)
BG = (14, 14, 16)
PANEL_W, PANEL_H, PANEL_Y = 952, 714, 70
FLOW_FRAMES = 9                                   # 0.3 s dissolve into a clip marked "in": "flow"
VO_DELAY = 0.25                                   # narration starts this long after the case card
# Gentle highlight roll-off for blown courtroom lights ("controlled highlights"), no colour shift.
GRADE = "hqdn3d=1.2:1.2:4:4,curves=all='0/0.02 0.25/0.24 0.5/0.5 0.8/0.78 1/0.93',unsharp=5:5:0.3:5:5:0"

ASS_HEAD = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
            "MarginL, MarginR, MarginV, Encoding\n"
            "Style: Cap,Archivo,48,&H00E3EEF2,&H00E3EEF2,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,3.2,2.5,2,120,120,60,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def _font(path, size, var=None):
    ft = ImageFont.truetype(str(path), size)
    if var:
        try:
            ft.set_variation_by_name(var)
        except (OSError, ValueError):
            pass
    return ft


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- picture

def _crop(f, box):
    x, y, w, h = [int(round(v)) for v in box]
    return f[y:y + h, x:x + w]


def _fit(img, w, h):
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_LANCZOS4)


def _zoomed(box, z):
    x, y, w, h = box
    nw, nh = w * (1 - z), h * (1 - z)
    return [x + (w - nw) / 2, y + (h - nh) / 2, nw, nh]


def panel_rects(lay):
    if lay.get("kind") == "full":
        return {"boyd": (0, 0, W, H), "court": (0, 0, W, H), "full": (0, 0, W, H)}
    left, right = (0, PANEL_Y, PANEL_W, PANEL_H), (W - PANEL_W, PANEL_Y, PANEL_W, PANEL_H)
    return {"boyd": right, "court": left} if lay.get("boyd_side", "right") == "right" else {"boyd": left, "court": right}


def warp(f, box, w, h):
    """Sub-pixel crop + scale: (x, y, bw, bh) of `f` -> w x h. Whole-pixel crops made slow push-ins step
    0 or 2 px at a time (Nathan 2026-10-14: "the zoom in and out in the beggining it was all choppy")."""
    x, y, bw, bh = [float(v) for v in box]
    sx, sy = w / bw, h / bh
    m = np.float32([[sx, 0, -x * sx], [0, sy, -y * sy]])
    return cv2.warpAffine(f, m, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)


_ZOOM_MAPS = {}


def zoom_tiles(path):
    """Zoom gallery map from a local OCR pass over the participant name labels: rows of (source second, layout
    id) and, per layout, {participant: tile rect}. A name missing from a layout (dark tile, label unread) keeps
    its last measured rect when that rect still fits the same grid."""
    if path not in _ZOOM_MAPS:
        m = json.loads(Path(path).read_text(encoding="utf-8"))
        times, tiles, last = [], [], {}
        for r in m["rows"]:
            lay = m["layouts"][str(r["L"])]
            cur = {}
            for name, (x, y, w, h) in lay["tiles"].items():
                if h >= 150:
                    cur[name] = [x, y, max(w, h * 16 / 9), h]          # dark video under-measures the width
            if lay.get("share"):
                last = {}
            else:
                for name, rect in last.items():
                    if name not in cur and not any(abs(rect[0] - c[0]) < 40 and abs(rect[1] - c[1]) < 40 for c in cur.values()):
                        cur[name] = rect
                last = dict(cur)
            times.append(float(r["t"]))
            tiles.append(cur)
        _ZOOM_MAPS[path] = (times, tiles)
    return _ZOOM_MAPS[path]


def zoom_rect(lay, side, t):
    import bisect
    times, tiles = zoom_tiles(lay["map"])
    cur = tiles[max(0, bisect.bisect_right(times, t) - 1)]
    rect = cur.get(lay[side])
    if rect is None:
        raise SystemExit(f"clean_cut: no Zoom tile for {lay[side]!r} at {t:.1f}s")
    x, y, w, h = rect
    cw = h * 4 / 3                                                    # 4:3 panel from the 16:9 webcam tile
    return [x + (w - cw) / 2, y, cw, h]


def redact(f, boxes):
    """Blur printed contact details and minors' names on a shared exhibit (SAFETY_RULES R2/R3)."""
    if not boxes:
        return f
    f = f.copy()
    for x, y, w, h in boxes:
        roi = f[y:y + h, x:x + w]
        f[y:y + h, x:x + w] = cv2.GaussianBlur(roi, (0, 0), 9)
    return f


def compose(f, lay, zooms=None, t=None):
    zooms = zooms or {}
    if lay.get("kind") == "full":                                     # one shared screen, e.g. an exhibit
        return warp(redact(f, lay.get("redact", [])), _zoomed(lay["crop"], zooms.get("full", 0.0)), W, H)
    out = np.full((H, W, 3), BG, np.uint8)
    if lay.get("kind") == "zoom":
        for key, (x, y, w, h) in panel_rects(lay).items():
            side = "right" if (key == "boyd") == (lay.get("boyd_side", "right") == "right") else "left"
            out[y:y + h, x:x + w] = warp(f, _zoomed(zoom_rect(lay, side, t), zooms.get(key, 0.0)), w, h)
        return out
    for key, (x, y, w, h) in panel_rects(lay).items():
        if key == "court":
            # Multiple people share this camera and move within it. A fixed
            # center face crop removed counsel in the lawyer rebuttal and
            # clipped the Coke defendant. Preserve the complete available
            # court tile, fit proportionally, and never zoom its edges away.
            box = lay.get("court_tile") or lay["court_crop"]
            out[y:y+h, x:x+w] = contain_panel(f, box, w, h)
            continue
        box = _zoomed(lay[f"{key}_crop"], zooms.get(key, 0.0))
        out[y:y + h, x:x + w] = warp(f, box, w, h)
    return out


def contain_panel(frame, box, width, height):
    """Fit all source pixels without stretching or losing edge participants."""
    return fit_available_tile(frame,box,width,height,BG)


def push_amount(t, overlays):
    """Slow push: ease in over 2 s before the line's end, hold, ease back over 0.8 s."""
    z = {}
    for o in overlays:
        if o["type"] != "push":
            continue
        a, b, zmax = o["a"], o["b"], float(o.get("zoom", 0.07))
        ramp = min(2.0, max(0.6, b - a))
        if a <= t <= b:
            v = zmax * ease((t - a) / ramp)
        elif b < t <= b + 0.8:
            v = zmax * (1 - ease((t - b) / 0.8))
        else:
            continue
        z[o.get("panel", "boyd")] = max(z.get(o.get("panel", "boyd"), 0.0), v)
    return z


# ---------------------------------------------------------------- overlays (drawn in RGB with PIL)

class Ink:
    def __init__(self):
        self.word = _font(HEAD_FONT, 104)
        self.number = _font(HEAD_FONT, 62)
        self.label = _font(LABEL_FONT, 34, "Medium")
        self.quote = _font(LABEL_FONT, 50, "SemiBold")
        self.card_label = _font(LABEL_FONT, 40, "Medium")
        self.card_value = _font(HEAD_FONT, 72)
        self.end = _font(HEAD_FONT, 92)


def _alpha_layer(img, draw_fn, alpha):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    if alpha < 1.0:
        layer.putalpha(layer.split()[-1].point(lambda v: int(v * alpha)))
    img.alpha_composite(layer)


def draw_label(img, ink, rect, text, k):
    x, y = rect[0] + 26, rect[1] + 24
    w = ImageDraw.Draw(img).textlength(text, font=ink.label)
    def fn(d):
        d.rectangle((x, y, x + w + 40, y + 52), fill=(0, 0, 0, 165))
        d.rectangle((x, y, x + 8, y + 52), fill=RED + (255,))
        d.text((x + 24, y + 4), text, font=ink.label, fill=(245, 245, 245, 255))
    _alpha_layer(img, fn, k)


def draw_word(img, ink, rect, text, k, grow):
    ft = ink.word
    w = ImageDraw.Draw(img).textlength(text, font=ft)
    cx = rect[0] + rect[2] / 2
    cx = min(max(cx, w / 2 + 50), W - w / 2 - 50)
    cy = rect[1] + rect[3] * 0.80
    s = 0.86 + 0.14 * grow
    tile = Image.new("RGBA", (int(w + 60), 136), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rectangle((0, 0, tile.width - 1, 135), fill=RED + (255,))
    td.text((30, 10), text, font=ft, fill=(255, 255, 255, 255))
    tile = tile.resize((max(1, int(tile.width * s)), max(1, int(136 * s))), Image.LANCZOS)
    if k < 1.0:
        tile.putalpha(tile.split()[-1].point(lambda v: int(v * k)))
    img.alpha_composite(tile, (int(cx - tile.width / 2), int(cy - tile.height / 2)))


def draw_number(img, ink, text, k):
    w = ImageDraw.Draw(img).textlength(text, font=ink.number)
    x = int(40 - (1 - k) * 80)
    def fn(d):
        d.rectangle((x, 800, x + w + 36, 884), fill=RED + (255,))
        d.text((x + 18, 806), text, font=ink.number, fill=(255, 255, 255, 255))
    _alpha_layer(img, fn, k)


def draw_quote(img, ink, words, now, k):
    """The quote fills the caption band; each word turns white as it is said."""
    d = ImageDraw.Draw(img)
    lines, cur = [], []
    for wd in words:
        trial = " ".join(x[2] for x in cur + [wd])
        if cur and d.textlength(trial, font=ink.quote) > 1700:
            lines.append(cur)
            cur = []
        cur.append(wd)
    if cur:
        lines.append(cur)
    y = 820 if len(lines) <= 2 else 800
    def fn(dd):
        dd.rectangle((60, y - 18, 72, y + 64 * len(lines) - 6), fill=RED + (255,))
        yy = y
        for ln in lines:
            x = 100
            for a, b, w_, *_ in ln:
                said = now >= a
                dd.text((x, yy), w_, font=ink.quote, fill=(255, 255, 255, 255) if said else (150, 150, 150, 255))
                x += dd.textlength(w_ + " ", font=ink.quote)
            yy += 64
    _alpha_layer(img, fn, k)


def window(now, start, dur, fade_in=0.2, fade_out=0.25):
    if now < start or now > start + dur:
        return 0.0
    return min(ease((now - start) / fade_in), ease((start + dur - now) / fade_out))


# ---------------------------------------------------------------- captions

def load_words(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    return [(float(w["t"]), float(w["e"]), str(w["w"]), str(w.get("sent_end")) == "True") for w in rows]


def clean_words(words, names, fixes):
    """No names in captions: drop the name and a title right before it; its end punctuation moves back."""
    names = {n.lower() for n in names}
    out = []
    for a, b, w, end in words:
        core = re.sub(r"[^A-Za-z']", "", w).lower()
        if core in names:
            if out and out[-1][2].rstrip(".,") in ("Mr", "Ms", "Mrs", "Miss"):
                out.pop()
            p = w[-1] if w[-1] in ".,?!" else ""
            if out and p and not out[-1][2].endswith((".", "?", ",", "!")):
                pa, pb, pw, pe = out[-1]
                out[-1] = (pa, pb, pw + p, pe or p in ".?!")
            continue
        out.append((a, b, fixes.get(w, w), end))
    return out


# Words the recogniser capitalises at a segment start; safe to lower-case mid-sentence (never names).
_COMMON = {"And", "But", "So", "The", "She", "He", "They", "It", "That", "This", "To", "For", "With", "Of",
           "In", "On", "At", "A", "An", "Credit", "Possession", "Possessions", "Because", "Or", "If", "When",
           "We", "You", "Your", "Her", "His", "Their", "There", "Then", "Not", "No", "Yes", "Well"}


def chunks(words, max_words=7, max_chars=40, prev=".", boundaries=()):
    out, cur = [], []
    groups=[];group=0
    boundaries=sorted(set(map(float,boundaries)))
    previous=None
    for a, b, w, end in words:
        # Source-aligned sentence/turn starts may break caption display even
        # without trusting machine speaker labels. Never merge back across it.
        if previous is not None and any(previous < t <= a for t in boundaries):
            if cur:out.append(cur);groups.append(group);cur=[]
            group+=1
        cur.append((a, b, w))
        text = " ".join(x[2] for x in cur)
        if end or len(cur) >= max_words or len(text) >= max_chars or (w.endswith(",") and len(cur) >= 4):
            out.append(cur)
            groups.append(group)
            cur = []
        previous=a
    if cur:
        out.append(cur)
        groups.append(group)
    merged,merged_groups = [],[]
    for c,cgroup in zip(out,groups):
        if merged and cgroup==merged_groups[-1] and len(c) == 1 and not merged[-1][-1][2].endswith((".", "?", "!")) and \
                len(" ".join(x[2] for x in merged[-1] + c)) <= 48:
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
            merged_groups.append(cgroup)
    lines = []
    for c in merged:
        text = re.sub(r" -(\w)", r"-\1", " ".join(x[2] for x in c))      # ASR "ninety -nine", "three -way"
        ended = prev.endswith((".", "?", "!")) and not prev.endswith("...")
        if ended and text[:1].islower():
            text = text[:1].upper() + text[1:]
        elif not ended and text.split(" ")[0].rstrip(",") in _COMMON:
            text = text[:1].lower() + text[1:]                      # mid-sentence line after a trimmed pause
        lines.append((c[0][0], c[-1][1], text))
        prev = text
    return lines


def uncertain_words(words,spans):
    """Display honest uncertainty while leaving original source audio intact.

    No replacement wording is accepted. Span selection is a review decision;
    the caller records its source/remaining listening gap in the render receipt.
    """
    result=list(words)
    for span in sorted(spans,key=lambda s:float(s['a'])):
        a,b=float(span['a']),float(span['b'])
        if not math.isfinite(a) or not math.isfinite(b) or not 0<=a<b:
            raise ValueError('Invalid caption uncertainty span')
        selected=[i for i,(x,y,*_) in enumerate(result) if x<b and y>a]
        if not selected:raise ValueError('Caption uncertainty span contains no source words')
        first,last=selected[0],selected[-1]
        result[first:last+1]=[(result[first][0],result[last][1],'[unclear]',True)]
    return result


def phrase_fixes(text, fixes):
    for a, b in fixes.items():
        if " " in a:
            text = text.replace(a, b)
    return text


def ts(s):
    s = max(0.0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def vo_words(vo_path, speed):
    cache = Path(str(vo_path) + ".words.json")
    if not cache.is_file():
        from faster_whisper import WhisperModel
        m = WhisperModel("small.en", device="cpu", compute_type="int8")
        segs, _ = m.transcribe(str(vo_path), word_timestamps=True, language="en")
        cache.write_text(json.dumps([(w.start, w.end, w.word.strip()) for s in segs for w in s.words]))
    return [(a / speed, b / speed, w) for a, b, w in json.loads(cache.read_text())]


def vo_duration(vo_path, speed):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(vo_path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip()) / speed


# ---------------------------------------------------------------- clip frame generators

def court_frames(clip, src, lay, overlays, ink, pos, word_rows):
    a, b = float(clip["a"]), float(clip["b"])
    n = int(round((b - a) * FPS))
    rects = panel_rects(lay)
    mine = [o for o in overlays if not o.get("clips") or clip.get("id") in o["clips"]]
    cap = cv2.VideoCapture(str(src["path"]))
    cap.set(cv2.CAP_PROP_POS_MSEC, (a - float(src["t0"])) * 1000)
    for i in range(n):
        ok, f = cap.read()
        if not ok:
            raise SystemExit(f"clean_cut: decode failed at {a + i / FPS:.2f} in {src['path']}")
        t = a + i / FPS
        z = push_amount(t, mine)
        if "drift" in lay:                                            # slow move across a whole clip
            z0, z1 = lay["drift"]
            z["full"] = z0 + (z1 - z0) * (i / max(1, n - 1))
        frame = compose(f, lay, z, t)
        active = [o for o in mine if o["type"] != "push" and
                  (o.get("t", o.get("a", 0)) - 0.1 <= t <= o.get("t", o.get("b", 0)) + float(o.get("dur", 3.0)))]
        if active:
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).convert("RGBA")
            for o in active:
                if o["type"] == "label":
                    draw_label(img, ink, rects[o.get("panel", "court")], o["text"], window(t, o["t"], o.get("dur", 3.0)))
                elif o["type"] == "word":
                    k = window(t, o["t"], o.get("dur", 1.6), 0.15, 0.3)
                    if k:
                        draw_word(img, ink, rects[o.get("panel", "boyd")], o["text"], k, ease((t - o["t"]) / 0.18))
                elif o["type"] == "number":
                    k = window(t, o["t"], o.get("dur", 2.8), 0.3, 0.3)
                    if k:
                        draw_number(img, ink, o["text"], k)
                elif o["type"] == "quote" and o["a"] <= t <= o["b"] + 0.8:
                    qw = [w for w in word_rows if o["a"] <= w[0] <= o["b"]]
                    draw_quote(img, ink, qw, t, window(t, o["a"], o["b"] - o["a"] + 0.8, 0.25, 0.4))
            frame = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
        yield frame
    cap.release()


def sting_frames(clip):
    cap = cv2.VideoCapture(str(clip["path"]))
    while True:
        ok, f = cap.read()
        if not ok:
            break
        yield f if f.shape[:2] == (H, W) else _fit(f, W, H)
    cap.release()


def still(src, t, tile, label_px):
    cap = cv2.VideoCapture(str(src["path"]))
    cap.set(cv2.CAP_PROP_POS_MSEC, (t - float(src["t0"])) * 1000)
    ok, f = cap.read()
    cap.release()
    x, y, w, h = tile
    return f[y:y + h - label_px, x:x + w]


def card_frames(clip, src, lay, ink, vw, dur):
    """A real freeze frame (blurred, darkened, slow push) with the case facts sliding in on their cue words."""
    tile = still(src, float(clip["at"]), lay[clip.get("tile", "court_tile")], int(lay.get("label_px", 42)))
    scale = max(W / tile.shape[1], H / tile.shape[0])
    big = cv2.resize(tile, (int(tile.shape[1] * scale) + 2, int(tile.shape[0] * scale) + 2), interpolation=cv2.INTER_LANCZOS4)
    big = cv2.GaussianBlur(big, (0, 0), 4)
    big = (big.astype(np.float32) * 0.5).astype(np.uint8)
    cues = []
    for ln in clip["lines"]:
        hit = next((a for a, _, w in vw if re.sub(r"[^a-z0-9]", "", w.lower()).startswith(ln["cue"].lower())), None)
        gap = 1.5 if vw else 2.6
        cues.append(hit + VO_DELAY if hit is not None else (cues[-1] + gap if cues else 0.5))
    n = int(round(dur * FPS))
    for i in range(n):
        t = i / FPS
        s = 1.0 + 0.05 * ease(t / dur)
        hh, ww = big.shape[:2]
        cw, ch = W / s, H / s
        x0, y0 = (ww - cw) / 2, (hh - ch) / 2
        frame = cv2.resize(big[int(y0):int(y0 + ch), int(x0):int(x0 + cw)], (W, H), interpolation=cv2.INTER_LINEAR)
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).convert("RGBA")
        y = 230
        for ln, at in zip(clip["lines"], cues):
            k = ease((t - at + 0.05) / 0.35)
            if k > 0:
                dx = int((1 - k) * -70)
                def fn(d, y=y, dx=dx, ln=ln):
                    d.rectangle((150 + dx, y + 6, 162 + dx, y + 124), fill=RED + (255,))
                    d.text((184 + dx, y), ln["label"], font=ink.card_label, fill=(225, 225, 225, 255))
                    d.text((184 + dx, y + 48), ln["value"], font=ink.card_value, fill=(255, 255, 255, 255))
                _alpha_layer(img, fn, k)
            y += 150
        yield cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def end_frames(clip, last, ink, dur):
    base = cv2.GaussianBlur(last, (0, 0), 8)
    base = (base.astype(np.float32) * 0.35).astype(np.uint8)
    text = clip["text"]
    lg = Image.open(LOGO).convert("RGBA")
    lg = lg.resize((260, int(lg.height * 260 / lg.width)), Image.LANCZOS)
    n = int(round(dur * FPS))
    for i in range(n):
        t = i / FPS
        img = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB)).convert("RGBA")
        k = ease(t / 0.4)
        w = ImageDraw.Draw(img).textlength(text, font=ink.end)
        def fn(d):
            x = (W - w) / 2
            d.rectangle((x - 34, 130, x + w + 34, 262), fill=RED + (255,))
            d.text((x, 142), text, font=ink.end, fill=(255, 255, 255, 255))
        _alpha_layer(img, fn, k)
        lk = ease((t - 0.3) / 0.5)
        if lk > 0:
            l2 = lg.copy()
            l2.putalpha(l2.split()[-1].point(lambda v: int(v * lk)))
            img.alpha_composite(l2, ((W - l2.width) // 2, H - l2.height - 70))
        yield cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------- assembly

def _pcm(path, sr=48000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2)


SFX_FILES = {"whoosh": ("sfx_whoosh.mp3", 0.45), "shutter": ("shutter_1.mp3", 0.6), "key": ("sfx_key.mp3", 0.5),
             "type": ("sfx_type.mp3", 0.28), "paper": ("sfx_paper.mp3", 0.5), "marker": ("sfx_marker.mp3", 0.45)}


def dossier_audio(sched, vo, dur, path, sr=48000):
    """Narration + sound effects only: no courtroom audio under the intro (Nathan: "turn Judge Boyd down")."""
    import clean_intro
    import wave
    mix = np.zeros((int(round(dur * sr)), 2), np.float32)
    def put(x, at, gain):
        i = int(at * sr)
        if i >= len(mix):
            return
        x = x[: len(mix) - i] * gain
        mix[i:i + len(x)] += x
    speed = float(vo.get("speed", 1.0))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(vo["path"]), "-af", f"atempo={speed}", "-ac", "2", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True)
    v = np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
    put(v, sched.get("vo_start", clean_intro.VO_START), 1.0)
    cache = {}
    for name, at in sched["sfx"]:
        fn, gain = SFX_FILES[name]
        if fn not in cache:
            cache[fn] = _pcm(BRAND / "sfx" / fn, sr)
        put(cache[fn], at, gain)
    pcm = (np.clip(mix, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def channel_bug(path):
    lg = Image.open(LOGO).convert("RGBA")
    lg = lg.resize((150, int(lg.height * 150 / lg.width)), Image.LANCZOS)
    pad = 16
    im = Image.new("RGBA", (lg.width + 2 * pad, lg.height + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", lg.size, (0, 0, 0, 0))
    sh.putalpha(lg.split()[-1].point(lambda v: int(v * 0.6)))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), (pad + 2, pad + 3))
    im.alpha_composite(lg, (pad, pad))
    im.putalpha(im.split()[-1].point(lambda v: int(v * 0.55)))
    im.save(path)


def clip_layout(plan, clip):
    """A Zoom gallery reshuffles as people speak: a clip may name its own layout ("layout": {...} or a key of
    plan["layouts"]) so the court panel follows whoever Boyd is talking to."""
    own = clip.get("layout")
    if isinstance(own, str):
        own = plan["layouts"][own]
    return {**plan["layout"], **own} if own else plan["layout"]


def mute_filter(spans, a, dur):
    """SAFETY_RULES R3: silence spoken addresses and minors' names. `spans` are source seconds; the court clip's
    audio starts at source second `a`. Returns ",volume=..." filters (empty when nothing overlaps)."""
    out = ""
    for s, e in spans:
        x0, x1 = max(0.0, float(s) - a), min(dur, float(e) - a)
        if x1 > x0:
            out += f",volume=0:enable='between(t,{x0:.3f},{x1:.3f})'"
    return out


def probe_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def build(plan_path):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    out = Path(plan["out"])
    work = out.parent / (out.stem + "_work")
    work.mkdir(parents=True, exist_ok=True)
    (work / "fonts").mkdir(exist_ok=True)
    shutil.copy2(CAP_FONT, work / "fonts" / CAP_FONT.name)
    lay = plan["layout"]
    fixes = plan.get("caption_fixes", {})
    words = clean_words(load_words(plan["words"]), plan.get("names", []), fixes)
    words = uncertain_words(words,plan.get('caption_uncertainties',[]))
    words = [w for w in words if not any(a <= w[0] < b or a < w[1] <= b for a, b in plan.get("mute_spans", []))]
    vo = plan.get("vo")
    vw = vo_words(vo["path"], vo.get("speed", 1.0)) if vo else []
    overlays = plan.get("overlays", [])
    ink = Ink()

    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "14",
                            "-pix_fmt", "yuv420p", str(work / "picture.mp4")], stdin=subprocess.PIPE)
    events, audio, pos, last, last_line = [], [], 0.0, None, "."
    for i, clip in enumerate(plan["timeline"]):
        kind = clip["kind"]
        if kind == "court":
            src = plan["sources"][clip["src"]]
            gen = court_frames(clip, src, clip_layout(plan, clip), overlays, ink, pos, words)
            dur = round((float(clip["b"]) - float(clip["a"])) * FPS) / FPS
        elif kind == "sting":
            gen = sting_frames(clip)
            dur = probe_duration(clip["path"])
        elif kind == "card":
            src = plan["sources"][clip["src"]]
            if vo:
                dur = round((vo_duration(vo["path"], vo.get("speed", 1.0)) + VO_DELAY + 0.6) * FPS) / FPS
            else:                                    # no narration bought yet: lines arrive on a reading pace
                dur = round(float(clip.get("dur", 2.0 + 2.6 * len(clip["lines"]))) * FPS) / FPS
            gen = card_frames(clip, src, clip_layout(plan, clip), ink, vw, dur)
        elif kind == "dossier":
            import clean_intro
            sched = clean_intro.schedule(clip, vw, vo_duration(vo["path"], vo.get("speed", 1.0)))
            dur = sched["dur"]
            clip["_sched"] = sched
            gen = clean_intro.frames(clip, plan, lay, compose, sched)
        elif kind == "end":
            dur = float(clip.get("dur", 7.0))
            gen = end_frames(clip, last if last is not None else np.full((H, W, 3), BG, np.uint8), ink, dur)
        else:
            raise SystemExit(f"clean_cut: unknown clip kind {kind}")
        nframes = 0
        for j, fr in enumerate(gen):
            if clip.get("in") == "flow" and last is not None and j < FLOW_FRAMES:
                k = ease((j + 1) / (FLOW_FRAMES + 1))
                fr = cv2.addWeighted(last, 1 - k, fr, k, 0)
            enc.stdin.write(fr.tobytes())
            last = fr
            nframes += 1
        dur = nframes / FPS
        if kind == "court":
            a, b = float(clip["a"]), float(clip["b"])
            quotes = [o for o in overlays if o["type"] == "quote" and (not o.get("clips") or clip.get("id") in o["clips"])]
            inside = [w for w in words if a <= w[0] < b and not any(q["a"] - 0.05 <= w[0] <= q["b"] + 0.05 for q in quotes)]
            prev = last_line if i and plan["timeline"][i - 1]["kind"] == "court" else "."
            for x0, x1, text in chunks(inside, prev=prev,boundaries=plan.get('caption_boundaries_s',[])):
                events.append((pos + x0 - a, pos + min(x1, b) - a + 0.12, phrase_fixes(text, fixes)))
                last_line = text
        audio.append((kind, clip, dur))
        pos += dur
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("clean_cut: picture encode failed")

    events.sort()
    for k in range(len(events) - 1):              # one caption line at a time
        if events[k][1] > events[k + 1][0] - 0.03:
            events[k] = (events[k][0], events[k + 1][0] - 0.03, events[k][2])
    (work / "captions.ass").write_text(ASS_HEAD + "".join(
        f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{t}\n" for s, e, t in events), encoding="utf-8")
    channel_bug(work / "ttt_bug.png")

    inputs = ["-i", str(work / "picture.mp4"), "-i", str(work / "ttt_bug.png")]
    afil, labels, idx = [], [], 2
    for kind, clip, dur in audio:
        fade = f"afade=t=in:d=0.06,afade=t=out:st={max(0.0, dur - 0.08):.3f}:d=0.08"
        if kind == "court":
            src = plan["sources"][clip["src"]]
            inputs += ["-ss", f"{float(clip['a']) - float(src['t0']):.3f}", "-t", f"{dur:.3f}", "-i", str(src["path"])]
            mute = mute_filter(plan.get("mute_spans", []), float(clip["a"]), dur)
            afil.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}{mute},{fade}[m{idx}]")
            labels.append(f"[m{idx}]")
            idx += 1
        elif kind == "sting":
            inputs += ["-i", str(clip["path"])]
            afil.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}[m{idx}]")
            labels.append(f"[m{idx}]")
            idx += 1
        elif kind == "card" and not vo:
            src = plan["sources"][clip["src"]]
            inputs += ["-ss", f"{float(clip['at']) - float(src['t0']):.3f}", "-t", f"{dur:.3f}", "-i", str(src["path"]),
                       "-i", str(WHOOSH)]
            r, s = idx, idx + 1
            afil.append(f"[{r}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.05,apad,atrim=0:{dur:.3f}[r{r}]")
            afil.append(f"[{s}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.35,apad,atrim=0:{dur:.3f}[s{s}]")
            afil.append(f"[r{r}][s{s}]amix=inputs=2:duration=first:normalize=0,{fade}[m{r}]")
            labels.append(f"[m{r}]")
            idx += 2
        elif kind == "card":
            src = plan["sources"][clip["src"]]
            inputs += ["-ss", f"{float(clip['at']) - float(src['t0']):.3f}", "-t", f"{dur:.3f}", "-i", str(src["path"]),
                       "-i", str(vo["path"]), "-i", str(WHOOSH)]
            r, v, s = idx, idx + 1, idx + 2
            afil.append(f"[{r}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.05,apad,atrim=0:{dur:.3f}[r{r}]")
            afil.append(f"[{v}:a]aresample=48000,aformat=channel_layouts=stereo,atempo={vo.get('speed', 1.0)},adelay={int(VO_DELAY * 1000)}|{int(VO_DELAY * 1000)},apad,atrim=0:{dur:.3f}[v{v}]")
            afil.append(f"[{s}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.35,apad,atrim=0:{dur:.3f}[s{s}]")
            afil.append(f"[r{r}][v{v}][s{s}]amix=inputs=3:duration=first:normalize=0,{fade}[m{r}]")
            labels.append(f"[m{r}]")
            idx += 3
        elif kind == "dossier":
            wav = work / f"dossier_{idx}.wav"
            dossier_audio(clip["_sched"], vo, dur, wav)
            inputs += ["-i", str(wav)]
            afil.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}[m{idx}]")
            labels.append(f"[m{idx}]")
            idx += 1
        elif kind == "end":
            inputs += ["-i", str(BED)]
            afil.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.22,apad,atrim=0:{dur:.3f},"
                        f"afade=t=in:d=0.8,afade=t=out:st={max(0.0, dur - 1.5):.3f}:d=1.5[m{idx}]")
            labels.append(f"[m{idx}]")
            idx += 1
    vf = f"[0:v]{GRADE}[g];[g][1:v]overlay=W-w-36:20[l];[l]subtitles=captions.ass:fontsdir=fonts[vout]"
    af = ";".join(afil) + ";" + "".join(labels) + f"concat=n={len(labels)}:v=0:a=1,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", vf + ";" + af, "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out)]
    if subprocess.run(cmd, cwd=work).returncode:
        raise SystemExit("clean_cut: final assembly failed")
    (work / "picture.mp4").unlink()
    normalize(out)
    print(f"clean_cut: {out} {pos:.1f}s")
    return out


def integrated_lufs(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    lines = [ln for ln in r.stderr.splitlines() if ln.strip().startswith("I:")]
    return float(lines[-1].split()[1])


def normalize(path, target=-14.0, ceiling=0.84):
    """Second, measured loudness pass: one-pass loudnorm lands about 2 LU low on courtroom speech.
    Gain to the target, a limiter at about -1.5 dBFS, picture copied untouched."""
    lufs = integrated_lufs(path)
    gain = round(target - lufs, 2)
    if abs(gain) < 0.3:
        return lufs
    tmp = Path(path).with_suffix(".norm.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-map", "0:v", "-map", "0:a", "-c:v", "copy",
           "-af", f"volume={gain}dB,alimiter=limit={ceiling}:level=false", "-c:a", "aac", "-b:a", "192k",
           "-ar", "48000", "-movflags", "+faststart", str(tmp)]
    if subprocess.run(cmd).returncode:
        raise SystemExit("clean_cut: loudness pass failed")
    tmp.replace(path)
    return integrated_lufs(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan")
    build(ap.parse_args().plan)
