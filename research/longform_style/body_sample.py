"""Long-form body sample in the house style (style 2: back-and-forth on the speaker, with reaction
cutaways) on h0UH9b8ymco:6582 - the report, the exchange, the handcuffs, the ruling.
Prototype: the edit decisions are hand-authored here from the word-level speaker labels; the
pipeline version derives them. Run from the repo root."""
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "work/h0UH9b8ymco/h0UH9b8ymco_6582_6558.00-7017.00.mp4"
OFFSET = 6558.0
WORDS = json.load(open(ROOT / "out/review/2023-08-14_h0UH9b8ymco_6582_short_only_b17/speakers_words.json"))
SCR = Path(r"C:\Users\natha\AppData\Local\Temp\claude\C--\1218bcdb-8eaf-4b51-abd8-fce537fbfcc4\scratchpad\casefile")
OUT = SCR / "body_sample.mp4"
W, H, FPS, SR = 1920, 1080, 30, 48000
SW, SH = 1280, 720
TILE = {"boyd": (33, 187, 560, 315), "defendant": (673, 188, 567, 319)}   # Boyd crop clears Zoom's name label   # x, y, w, h in the 1280 frame
RED, YEL = (220, 30, 30), (255, 226, 60)
MONOB, ARIALB, ARIAL = "C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


# ---------------- the edit (source seconds) ----------------
EDL = [("card", "THE REPORT", 1.6),
       ("seg", 6691.6, 6703.6), ("seg", 6709.2, 6716.8),
       ("seg", 6721.67, 6726.43), ("seg", 6730.29, 6746.85), ("seg", 6750.67, 6765.40),
       ("freeze", "defendant", 1.7),
       ("card", "THE RULING", 1.4),
       ("seg", 6774.4, 6799.7)]
REACT = [(6697.0, 6698.5, "defendant"), (6716.1, 6716.9, "defendant"), (6735.4, 6736.45, "boyd"),
         (6752.3, 6753.7, "defendant"), (6761.5, 6763.1, "defendant"), (6764.2, 6765.4, "defendant"),
         (6786.0, 6787.6, "defendant"), (6799.0, 6799.7, "defendant")]
TAGS = [(6691.8, 3.0, "JUDGE STEPHANIE BOYD", "boyd"), (6697.0, 1.5, "THE DEFENDANT", "defendant")]
BRACKETS = [(6730.3, 6735.3, "HIS EXCUSE")]
POPUPS = [(6751.3, 5.0, "MOTION TO REVOKE", "The State asks the judge to end his", "probation and impose the sentence."),
          (6794.0, 5.0, "ISF", "Intermediate Sanction Facility: a locked", "program for probation violators.")]
BANNER = (6760.0, 4.0, "FACING UP TO 10 YEARS IN PRISON")
RECORD = (6691.6, 6703.6, ["PROBATION REPORT (as read in court)",
                           "...the probation appears to continue to",
                           "struggle to grasp the severity of his",
                           "circumstances and what he can do to grow and",
                           "move forward with his life..."], 6693.3, 6696.9)

words = [x for x in WORDS if 6680 <= x["t"] <= 6810]


def speaker_at(s, last):
    near = [x for x in words if x["t"] - 0.15 <= s <= x["e"] + 0.35 and x["label"] in TILE]
    return near[0]["label"] if near else last


# output timeline: (kind, out_start, out_end, data)
timeline, t = [], 0.0
for item in EDL:
    if item[0] == "seg":
        timeline.append(("seg", t, t + item[2] - item[1], item))
        t += item[2] - item[1]
    else:
        timeline.append((item[0], t, t + item[2], item))
        t += item[2]
DUR = t


def src_of(out_t):
    for kind, a, b, it in timeline:
        if a <= out_t < b:
            return kind, (it[1] + out_t - a) if kind == "seg" else None, it, out_t - a
    return None, None, None, None


# shots over the segments: speaker, reactions override, then no shot shorter than 0.9 s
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
frames = sorted(shot_at)
runs, cur = [], None
for n in frames:
    if cur and shot_at[n] == cur[0] and n == cur[2] + 1:
        cur[2] = n
    else:
        cur = [shot_at[n], n, n]
        runs.append(cur)
for i, r in enumerate(runs):
    if (r[2] - r[1] + 1) < 0.9 * FPS and 0 < i:
        for n in range(r[1], r[2] + 1):
            shot_at[n] = runs[i - 1][0]
        r[0] = runs[i - 1][0]

# subtitles: chunks of <= 7 words, broken at pauses and speaker changes
subs, chunk = [], []
for x in words:
    if chunk and (len(chunk) >= 7 or x["t"] - chunk[-1]["e"] > 0.45 or x["label"] != chunk[-1]["label"]):
        subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))
        chunk = []
    chunk.append(x)
if chunk:
    subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))


def text(fr, s, font, xy, color, alpha=1.0, anchor="la"):
    if alpha <= 0 or not s:
        return
    lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text(xy, s, font=font, fill=color + (int(255 * alpha),), anchor=anchor)
    fr.alpha_composite(lay)


def typed(fr, s, start, now, xy, bg=(12, 12, 12), fg=(255, 255, 255), size=54, rate=24):
    n = int(max(0.0, now - start) * rate)
    if n <= 0:
        return
    fnt = F(MONOB, size)
    d = ImageDraw.Draw(fr, "RGBA")
    d.rectangle((xy[0] - 20, xy[1] - 12, xy[0] + fnt.getlength(s) + 20, xy[1] + size + 12), fill=bg + (235,))
    text(fr, s[:n], fnt, xy, fg)


def brackets(d, box, a):
    x0, y0, x1, y1 = box
    col = RED + (int(255 * a),)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((x, y, x + sx * 70, y), fill=col, width=9)
        d.line((x, y, x, y + sy * 70), fill=col, width=9)


def tile(frame, who):
    x, y, w, h = TILE[who]
    img = frame.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS)
    return img.filter(ImageFilter.UnsharpMask(2, 60, 2)).convert("RGBA")


KEY_EVENTS = []                                          # (out_t, sound) for the mix
DEF_BOX = (830, 220, 1200, 640)                         # head + shoulders; face measured at 943-1087 x 298-493


def overlays(fr, s, out_t, who):
    d = ImageDraw.Draw(fr, "RGBA")
    a0, a1, lines, h0, h1 = RECORD
    if a0 <= s < a1:
        k = eo((s - a0) / 0.4) * (1 - c((s - (a1 - 0.4)) / 0.4))
        y0 = -360 + 400 * k
        d.rectangle((160, y0, W - 160, y0 + 330), fill=(252, 252, 250, int(245 * k)), outline=RED + (int(255 * k),), width=4)
        fnt = F("C:/Windows/Fonts/consola.ttf", 38)
        hk = c((s - h0) / (h1 - h0))
        for i, ln in enumerate(lines):
            yy = y0 + 28 + i * 58
            if i in (1, 2, 3) and hk > 0:
                span = {1: (ln.find("continue"), len(ln)), 2: (0, len(ln)), 3: (0, len("circumstances"))}[i]
                part = c(hk * 3 - (i - 1))
                if part > 0:
                    x0 = 196 + fnt.getlength(ln[:span[0]])
                    x1 = x0 + fnt.getlength(ln[span[0]:span[1]]) * part
                    d.rectangle((x0 - 2, yy - 4, x1 + 2, yy + 46), fill=YEL + (int(190 * k),))
            text(fr, ln, F(MONOB, 38) if i == 0 else fnt, (196, yy), (25, 25, 25), k)
    for ts, dur, label, tw in TAGS:
        if ts <= s < ts + dur and who == tw:
            typed(fr, label, ts, s, (110, 820))
    for b0, b1, label in BRACKETS:
        if b0 <= s < b1 and who == "defendant":
            brackets(d, DEF_BOX, c((s - b0) / 0.15))
            typed(fr, label, b0 + 0.2, s, (DEF_BOX[2] + 60, 250), bg=RED)
    for ps, dur, head, l1, l2 in POPUPS:
        if ps <= s < ps + dur:
            k = eo((s - ps) / 0.3) * (1 - c((s - (ps + dur - 0.3)) / 0.3))
            x = 90 - 80 * (1 - k)
            d.rectangle((x, 90, x + 860, 330), fill=(12, 12, 12, int(225 * k)))
            d.rectangle((x, 90, x + 10, 330), fill=RED + (int(255 * k),))
            typed(fr, head, ps + 0.1, s, (x + 40, 115), bg=(12, 12, 12), fg=YEL, size=52)
            text(fr, l1, F(ARIAL, 36), (x + 40, 200), (235, 235, 235), c((s - ps - 0.5) / 0.3))
            text(fr, l2, F(ARIAL, 36), (x + 40, 248), (235, 235, 235), c((s - ps - 0.5) / 0.3))
    bs, bd, bt = BANNER
    if bs <= s < bs + bd:
        typed(fr, bt, bs, s, (110, 150), bg=RED, size=56)
    for a, b, txt in subs:
        if a <= s < b:
            fnt = F(ARIALB, 46)
            tw = fnt.getlength(txt)
            d.rectangle((W / 2 - tw / 2 - 18, 940, W / 2 + tw / 2 + 18, 1010), fill=(0, 0, 0, 160))
            text(fr, txt, fnt, (W / 2, 975), (255, 255, 255), 1.0, "mm")
            break


# ---------------- render ----------------
dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{6691.6 - OFFSET:.3f}", "-i", str(SRC),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        str(SCR / "body_video.mp4")], stdin=subprocess.PIPE)
dec_t, frame, last_live = 6691.6 - 1 / FPS, None, None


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
for n in range(int(DUR * FPS)):
    out_t = n / FPS
    kind, s, it, local = src_of(out_t)
    if kind == "seg":
        who = shot_at.get(n, "boyd")
        fr = tile(frame_at(s), who)
        overlays(fr, s, out_t, who)
        last_live = fr
    elif kind == "freeze":
        if freeze_img is None:
            freeze_img = tile(frame, "defendant")
            KEY_EVENTS.append((out_t, "shutter"))
        k = eo(local / 0.4)
        z = 1 + 0.25 * k
        fr = freeze_img.resize((int(W * z), int(H * z))).crop((int((W * z - W) / 2), int(H * z * 0.05),
                                                               int((W * z + W) / 2), int(H * z * 0.05) + H))
        fr = Image.blend(fr.convert("RGB"), fr.convert("L").convert("RGB"), 0.8 * k).convert("RGBA")
        brackets(ImageDraw.Draw(fr, "RGBA"), (800, 220, 1260, 700), c((local - 0.05) / 0.1))
        typed(fr, "TAKEN INTO CUSTODY", (out_t - local) + 0.25, out_t, (1290, 300), bg=RED, size=50)
        if local < 0.25:
            fr = Image.blend(fr.convert("RGB"), Image.new("RGB", (W, H), (255, 255, 255)), (1 - local / 0.25) * 0.85).convert("RGBA")
    else:                                              # chapter card over the blurred next/last picture
        base = last_live if last_live is not None else tile(frame_at(6691.6), "boyd")
        fr = base.convert("RGB").filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.3)).convert("RGBA")
        if local < 1 / FPS:
            KEY_EVENTS.append((out_t, "whoosh"))
        k = eo(local / 0.3)
        d = ImageDraw.Draw(fr, "RGBA")
        d.rectangle((W / 2 - 420 * k, H / 2 + 60, W / 2 + 420 * k, H / 2 + 66), fill=RED + (255,))
        n_ = int(local * 20)
        text(fr, it[1][:n_], F(MONOB, 110), (W / 2, H / 2 - 20), (240, 240, 240), 1.0, "mm")
    enc.stdin.write(fr.convert("RGB").tobytes())
enc.stdin.close()
enc.wait()
dec.kill()

# ---------------- audio ----------------
def load(path, ss=None, to=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).copy()


mix = np.zeros(int(SR * (DUR + 1)), np.float32)
for kind, a, b, it in timeline:
    if kind == "seg":
        x = load(SRC, it[1] - OFFSET, it[2] - OFFSET)
        f = int(SR * 0.025)
        if len(x) > 2 * f:
            x[:f] *= np.linspace(0, 1, f)
            x[-f:] *= np.linspace(1, 0, f)
        i = int(a * SR)
        mix[i:i + len(x)] += x[: len(mix) - i]
for et, snd in KEY_EVENTS:
    x = load(SCR / ("shutter_1.mp3" if snd == "shutter" else "sfx_whoosh.mp3"))
    mix[int(et * SR):int(et * SR) + len(x)] += x[: len(mix) - int(et * SR)] * (0.8 if snd == "shutter" else 0.35)
bs = [a for kind, a, b, it in timeline if kind == "seg" and it[1] <= BANNER[0] < it[2]][0] + BANNER[0] - \
     [it[1] for kind, a, b, it in timeline if kind == "seg" and it[1] <= BANNER[0] < it[2]][0]
x = load(SCR / "sfx_boom.mp3")
mix[int(bs * SR):int(bs * SR) + len(x)] += x[: len(mix) - int(bs * SR)] * 0.5
mix[: int(SR * DUR)].astype(np.float32).tofile(SCR / "body.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCR / "body_video.mp4"), "-f", "f32le", "-ar", str(SR),
                "-ac", "1", "-i", str(SCR / "body.f32"), "-af", "dynaudnorm=f=200:g=5:p=0.9:m=8,loudnorm=I=-14:TP=-1.5",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(OUT)], check=True)
print("done", round(DUR, 1), "s ->", OUT)
