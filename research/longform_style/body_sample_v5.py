"""Long-form body sample v5 - v4 with calmer camera work, quieter sounds and a cleaner picture.

Nathan on v4 (2026-09-29): "sounds and transitstions are kinda retarded"; sounds -> "Much quieter";
camera cuts -> "could be better quality so it looks official i that serious vibe especially if its like the
other videos you i told you i liked". So: shots hold at least 3 s and change only in a gap between words;
reaction cutaways only on three big moments; no constant push-in (a slow push only while the handcuffs go
on); the Zoom tile is de-blocked before upscaling; the voices are levelled first and the sounds are laid
on top afterwards, low (in v4 the leveller ran after the sounds and lifted them in quiet stretches).

--- v4 notes follow ---
Long-form body sample v4 - v3's placement and TTT colours on the v2 edit.

Nathan on v3 (2026-09-29): "no i liked how you had it before i just meant you could edit it like that and
leave footage in there still ... i liked the pop ups and sounds where did tyhat go"; picked "v2 cut, a bit
longer" and "v2 sounds, TTT colors"; "lets not over complicate this pls it was going so good".
So v4: every line stays (the v2 edit dropped some), only long silent pauses are trimmed; v2's sounds
(typing clicks, whoosh, paper, boom, shutter); no freeze, the handcuffs moment stays live footage.
Reuses v3's face track and words (run body_sample_v3.py track first).

--- v3 notes follow ---
Long-form body sample v3 (house style, style 2) on h0UH9b8ymco:6582.

Nathan's notes on v2 (2026-09-29): "the arrow was kinda retarded", colours -> "use the ttt colors",
"you too out too much actually irs supposed to be real court still", report page -> split on key lines
only, new sounds (set D, courtroom), and "make sure you master the placements of everything because the
wrong placement is what makes it retarded".

So v3:
- the hearing plays straight through (6630.0-6816.0), pauses and all; nothing is cut or frozen;
- TTT brand colours (ground #15181D, ink #F2EEE3, accent #D42B2B, muted #A8A49C) and the TTT Headline face;
- no arrows;
- a placement solver: faces are tracked on every shot, every overlay is placed once for its whole life in
  the best free slot, and hard rules forbid touching a head, the subtitle band, the frame edge margin or
  another overlay. A QC pass re-checks every drawn frame and the run fails if anything overlaps.

Stages (run from the repo root):
  python research/longform_style/body_sample_v3.py track
  python research/longform_style/body_sample_v3.py video --range 0 50 --out part0.mp4   (parallel chunks)
  python research/longform_style/body_sample_v3.py finish --parts part0.mp4 part1.mp4 ... --sfx D
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

ap = argparse.ArgumentParser()
ap.add_argument("stage", choices=["track", "video", "finish", "plan"])
ap.add_argument("--range", nargs=2, type=float, default=None)
ap.add_argument("--out", default="body_v3.mp4")
ap.add_argument("--parts", nargs="*", default=[])
ap.add_argument("--sfx", default="D")
ARGS = ap.parse_args()

SRC = ROOT / "work/h0UH9b8ymco/h0UH9b8ymco_6582_6558.00-7017.00.mp4"
OFFSET = 6558.0
WORDS = json.load(open(ROOT / "out/review/2023-08-14_h0UH9b8ymco_6582_short_only_b17/speakers_words.json"))
SCR = Path(r"C:\Users\natha\AppData\Local\Temp\claude\C--\1218bcdb-8eaf-4b51-abd8-fce537fbfcc4\scratchpad\casefile")
W, H, FPS, SR = 1920, 1080, 30, 48000
SW, SH = 1280, 720
TILE = {"boyd": (33, 187, 560, 315), "defendant": (673, 188, 567, 319)}   # x, y, w, h in the 1280 frame
S0, S1 = 6630.0, 6818.3                                  # the tracked / transcribed span (v3)
TNF = int((S1 - S0) * FPS)
E0, E1 = 6630.3, 6800.4                                  # the edit: "this is what the probation officer..." to "you understand now"
GAP, KEEP = 1.0, 0.3                                     # silences over GAP s are trimmed to KEEP s each side

# TTT brand
GROUND, INK, ACCENT, MUTED = (0x15, 0x18, 0x1D), (0xF2, 0xEE, 0xE3), (0xD4, 0x2B, 0x2B), (0xA8, 0xA4, 0x9C)
MARKER = (255, 222, 60)                                  # the highlighter on the paper page is a real object
HEAD = str(ROOT / "assets/fonts/TTTHeadline-Regular.ttf")
ARCH = str(ROOT / "assets/fonts/Archivo-Var.ttf")
COUR = "C:/Windows/Fonts/courbd.ttf"
_F = {}


def F(p, s, var=None):
    k = (p, s, var)
    if k not in _F:
        f = ImageFont.truetype(p, s)
        if var:
            f.set_variation_by_name(var)
        _F[k] = f
    return _F[k]


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


def inout(s, a, dur, fin=0.3, fout=0.3):
    return eo((s - a) / fin) * (1 - c((s - (a + dur - fout)) / fout))


# ---------------- the edit ----------------
REACT = [(6647.4, 6651.9, "defendant"),                  # "he has shown zero to very minimal effort"
         (6713.6, 6716.6, "defendant"),                  # "you are doing nothing, zero, nada"
         (6761.3, 6772.9, "defendant")]                  # handcuffs go on while she repeats the 10 years
MIN_SHOT = 3.0
PUSH = (6761.3, 6772.9)                                  # the only push-in
# key report lines only: (page on, page off, [spans of words that are the report itself - not Boyd's asides])
REPORT = [(6641.2, 6652.4, [(6641.2, 6643.9), (6647.0, 6652.4)]),
          (6653.0, 6662.2, [(6653.0, 6662.2)]),
          (6691.3, 6696.9, [(6691.3, 6696.9)])]
V3WORDS = SCR / "v3_words.json"                          # whisper-medium re-transcription of S0-S1
OVL = [  # kind, start, dur, payload
    ("tag", 6630.4, 3.4, ("boyd", "JUDGE STEPHANIE BOYD", "187TH DISTRICT COURT")),
    ("tag", None, 3.0, ("defendant", "THE DEFENDANT", "20 YEARS OLD")),        # first defendant shot off-report
    ("brackets", 6730.3, 5.0, ("defendant", "HIS EXCUSE")),
    ("popup", 6751.3, 5.0, ("MOTION TO REVOKE", "The State asks the judge to end his", "probation and impose the sentence.")),
    ("banner", 6759.3, 4.2, ("FACING UP TO 10 YEARS IN PRISON",)),
    ("brackets", 6765.0, 7.6, ("defendant", "TAKEN INTO CUSTODY")),
    ("popup", 6790.9, 5.0, ("ISF", "Intermediate Sanction Facility: a short", "lockup program for probation violators.")),
]

words = [x for x in WORDS if S0 - 0.5 <= x["t"] <= S1]          # speaker labels (pipeline, voice+lips)
try:
    twords = json.load(open(V3WORDS))                    # what was said, for subtitles and the page
except FileNotFoundError:
    twords = []

# segments: the whole hearing E0-E1, cut only inside long silences
SEGS, a_ = [], E0
ew = [x for x in twords if E0 <= x["t"] < E1]
for x, y in zip(ew, ew[1:]):
    if y["t"] - x["e"] > GAP:
        SEGS.append((a_, x["e"] + KEEP))
        a_ = y["t"] - KEEP
SEGS.append((a_, E1))
SRC_T = []
for a_, b_ in SEGS:
    SRC_T += [a_ + i / FPS for i in range(int(round((b_ - a_) * FPS)))]
SRC_T = np.array(SRC_T)
NF = len(SRC_T)
DUR = NF / FPS
OUT_A = np.cumsum([0] + [int(round((b_ - a_) * FPS)) for a_, b_ in SEGS])[:-1] / FPS


def out_of(s):
    """Output seconds for source time s; a time inside a trimmed silence maps to the next kept frame."""
    for (a_, b_), oa in zip(SEGS, OUT_A):
        if s < a_:
            return oa
        if s < b_:
            return oa + s - a_
    return DUR


def speaker_at(s, last):
    near = [x for x in words if x["t"] - 0.15 <= s <= x["e"] + 0.35 and x["label"] in TILE]
    return near[0]["label"] if near else last


def in_report(s, pad=0.0):
    return any(a - pad <= s < b + pad for a, b, _ in REPORT)


# shots
shot = []
last = "boyd"
for n in range(NF):
    s = SRC_T[n]
    who = speaker_at(s, last)
    for a, b, r in REACT:
        if a <= s < b:
            who = r
    shot.append(who)
    last = who
for _ in range(3):
    runs, cur = [], None
    for n, w_ in enumerate(shot):
        if cur and w_ == cur[0]:
            cur[2] = n
        else:
            cur = [w_, n, n]
            runs.append(cur)
    for i, r in enumerate(runs):
        if (r[2] - r[1] + 1) < MIN_SHOT * FPS and i > 0:
            for n in range(r[1], r[2] + 1):
                shot[n] = runs[i - 1][0]
# every change of shot moves to the middle of the nearest gap between words (within 0.8 s)
gaps = [((x["e"] + y["t"]) / 2) for x, y in zip(twords, twords[1:]) if y["t"] - x["e"] >= 0.12]
changes = [n for n in range(1, NF) if shot[n] != shot[n - 1]]
new_shot = list(shot)
for n in changes:
    s_ = SRC_T[n]
    g = min(gaps, key=lambda v: abs(v - s_)) if gaps else s_
    if abs(g - s_) <= 0.8:
        m = int(np.argmin(np.abs(SRC_T - g)))
        lo, hi = sorted((m, n))
        for k in range(lo, hi):
            new_shot[k] = shot[n - 1] if m > n else shot[n]
shot = new_shot
shot_start, st = [], 0
for n in range(NF):
    if n == 0 or shot[n] != shot[n - 1]:
        st = n
    shot_start.append(st)


def zoom_at(n):
    s_ = SRC_T[n]
    return 1.0 + 0.08 * eo((s_ - PUSH[0]) / (PUSH[1] - PUSH[0])) if PUSH[0] <= s_ < PUSH[1] else 1.0


# subtitles: from the re-transcription; runs of low-confidence words become one "[inaudible]"
def label_of(t):
    near = min(words, key=lambda x: abs(x["t"] - t)) if words else None
    return near["label"] if near else "unk"


sw = []
for x in twords:
    if x["p"] < 0.01:                                   # only near-zero words; Boyd's clear speech often scores 0.1-0.4
        if sw and sw[-1]["w"] == "[inaudible]":
            sw[-1]["e"] = x["e"]
            continue
        x = dict(x, w="[inaudible]")
    sw.append(dict(x, label=label_of(x["t"])))
subs, chunk = [], []
for x in sw:
    if chunk and (len(chunk) >= 7 or x["t"] - chunk[-1]["e"] > 0.45 or x["label"] != chunk[-1]["label"]
                  or "[inaudible]" in (x["w"], chunk[-1]["w"])):
        subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))
        chunk = []
    chunk.append(x)
if chunk:
    subs.append((chunk[0]["t"], chunk[-1]["e"] + 0.15, " ".join(y["w"] for y in chunk)))
SUB_Y = 978
SUB_BAND = (W * 0.08, 925, W * 0.92, 1035)

# ---------------- face tracking ----------------
TRACK = SCR / "v3_track.npz"
PRIOR = {"boyd": (1230, 470, 380), "defendant": (930, 390, 150)}   # cx, cy, face width at z=1 (measured)


def run_track():
    from identity import faces_in
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{S0 - OFFSET:.3f}", "-i", str(SRC), "-t", f"{(S1 - S0):.3f}",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    step = 2
    out = {k: np.full((TNF, 4), np.nan, np.float32) for k in TILE}
    prev = {k: PRIOR[k] for k in TILE}
    for n in range(TNF):
        raw = dec.stdout.read(SW * SH * 3)
        if len(raw) < SW * SH * 3:
            break
        if n % step:
            continue
        fr = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        for k, (x, y, w, h) in TILE.items():
            t = cv2.resize(fr[y:y + h, x:x + w], (W, H))
            cands = [r for r in faces_in(t, 0.6) if r[2] > 0.55 * PRIOR[k][2]]
            px, py, pw = prev[k]
            best, bd = None, 1e9
            for r in cands:
                cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2
                d = np.hypot(cx - px, cy - py)
                if d < bd:
                    best, bd = r, d
            if best is not None and bd < 380:
                out[k][n] = best[:4]
                prev[k] = (best[0] + best[2] / 2, best[1] + best[3] / 2, best[2])
    dec.kill()
    from faster_whisper import WhisperModel             # the words, re-transcribed with the medium model
    wav = SCR / "v3_span.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{S0 - OFFSET:.3f}", "-t", f"{(S1 - S0):.3f}", "-i", str(SRC),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    segs, _ = WhisperModel("medium", device="cpu", compute_type="int8").transcribe(str(wav), word_timestamps=True)
    tw = [{"t": round(w_.start + S0, 3), "e": round(w_.end + S0, 3), "w": w_.word.strip(), "p": round(w_.probability, 3)}
          for sg in segs for w_ in sg.words]
    json.dump(tw, open(V3WORDS, "w"))
    print("words", len(tw))
    for k in TILE:                                        # fill gaps, then a 1 s running median
        a = out[k]
        idx = np.where(~np.isnan(a[:, 0]))[0]
        for j in range(4):
            a[:, j] = np.interp(np.arange(TNF), idx, a[idx, j])
        sm = a.copy()
        for n in range(TNF):
            sm[n] = np.median(a[max(0, n - 15):n + 16], 0)
        out[k] = sm
        print(k, "detected on", len(idx), "of", TNF // step, "samples")
    np.savez(TRACK, **out)


def load_track():
    z = np.load(TRACK)
    return {k: z[k] for k in TILE}


# ---------------- geometry ----------------
def xform(box, z):
    ax, ay = W / 2, H * 0.4                               # the push-in's fixed point (see tile())
    x0, y0, x1, y1 = box
    return (ax + (x0 - ax) * z, ay + (y0 - ay) * z, ax + (x1 - ax) * z, ay + (y1 - ay) * z)


def face_box(tr, who, n):
    ti = min(TNF - 1, int(round((SRC_T[n] - S0) * FPS)))
    x, y, w, h = tr[who][ti]
    return xform((x, y, x + w, y + h), zoom_at(n))


def head_box(fb):
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    return (x0 - 0.35 * w, y0 - 0.45 * h, x1 + 0.35 * w, y1 + 0.25 * h)   # hair + chin


def torso_box(fb):
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    return (cx - 1.9 * w, y1 + 0.1 * h, cx + 1.9 * w, H)


def inter(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def area(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


SAFE = 64                                                  # nothing closer than this to the frame edge


def bracket_box(tr, who, n):
    """Head + shoulders, kept off the subtitle band and the frame edge."""
    x0, y0, x1, y1 = face_box(tr, who, n)
    fw, fh = x1 - x0, y1 - y0
    return (max(SAFE, x0 - 0.9 * fw), max(SAFE, y0 - 0.6 * fh), min(W - SAFE, x1 + 0.9 * fw),
            min(SUB_BAND[1] - 30, y1 + 1.4 * fh))


# ---------------- overlay sizes ----------------
def tag_size(main, sub):
    return int(max(F(HEAD, 60).getlength(main), F(ARCH, 28, "SemiBold").getlength(sub)) + 70), 128


def label_size(s, size=50):
    return int(F(HEAD, size).getlength(s) + 56), size + 34


def popup_size(p):
    return 700, 250


def banner_size(p):
    return label_size(p[0], 60)


# ---------------- report page ----------------
PW = 900
PFONT = F(COUR, 38)
LINE_DY = 60


def report_words(spans):
    """The report's own words; where Boyd's aside was skipped, the two parts join with a comma."""
    out = []
    for i, (a, b) in enumerate(spans):
        part = [dict(x) for x in twords if a <= x["t"] < b]
        if out and part:
            out[-1]["w"] = out[-1]["w"].rstrip(".,") + ","
            part[0]["w"] = part[0]["w"][0].lower() + part[0]["w"][1:]
        out += part
    return out


def layout_page(ws):
    """Word boxes on the page, wrapped at PW - 100."""
    boxes, x, y = [], 50, 200
    txt = [w_["w"] for w_ in ws]
    if not txt:
        return [], 300
    txt[0] = "..." + txt[0][0].upper() + txt[0][1:]
    txt[-1] = txt[-1].rstrip(".,") + "..."
    for w_, t_ in zip(ws, txt):
        wl = PFONT.getlength(t_)
        if x + wl > PW - 50:
            x, y = 50, y + LINE_DY
        boxes.append((x, y, wl, t_, w_["t"], w_["e"]))
        x += wl + PFONT.getlength(" ")
    return boxes, y + LINE_DY + 70


PAGES = []
RNG = np.random.default_rng(7)
for a, b, spans in REPORT:
    bx, ph = layout_page(report_words(spans))
    pg = Image.new("RGBA", (PW, ph), (246, 243, 234, 255))
    pn = RNG.normal(0, 5, (ph, PW, 1)).astype(np.float32)
    pg = Image.fromarray(np.clip(np.asarray(pg).astype(np.float32) + np.concatenate([pn, pn, pn, 0 * pn], -1), 0, 255)
                         .astype(np.uint8))
    d = ImageDraw.Draw(pg)
    d.text((50, 40), "187TH DISTRICT COURT", font=F(ARCH, 22, "Bold"), fill=(70, 70, 70))
    d.text((50, 70), "PROBATION REPORT", font=F(HEAD, 54), fill=GROUND)
    d.line((50, 140, PW - 50, 140), fill=(40, 40, 40), width=3)
    d.text((50, 152), "As read into the record by the Court", font=F(ARCH, 22, "Regular"), fill=(95, 95, 95))
    PAGES.append((a, b, pg, bx))


def page_at(i, s):
    a, b, pg, bx = PAGES[i]
    pg = pg.copy()
    hl = Image.new("RGBA", pg.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    for (x, y, wl, t_, t0, t1) in bx:                    # highlighter follows her voice word by word
        k = c((s - t0) / max(0.12, t1 - t0))
        if k > 0:
            hd.rectangle((x - 4, y - 4, x + (wl + PFONT.getlength(" ")) * k, y + 46), fill=MARKER + (170,))
    pg.alpha_composite(hl)
    d = ImageDraw.Draw(pg)
    for (x, y, wl, t_, t0, t1) in bx:
        d.text((x, y), t_, font=PFONT, fill=(25, 25, 25))
    return pg


def report_geom(s):
    """(k, window rect, page rect, window scale, window origin) for the report split at source time s."""
    for i, (a, b, _) in enumerate(REPORT):
        a0, a1 = a - 0.35, b + 0.6
        if a0 <= s < a1:
            k = eo((s - a0) / 0.55) * (1 - eo((s - (a1 - 0.5)) / 0.5))
            sc = 1 - 0.5 * k
            fw, fh = W * sc, H * sc
            wx = (W - fw) / 2 + ((W - 80 - fw) - (W - fw) / 2) * k
            wy = (H - fh) / 2 - 70 * k
            pg = PAGES[i][2]
            ps = 1.0
            pw_, ph_ = pg.width * ps, pg.height * ps
            px = -pw_ - 40 + (80 + pw_ + 40) * eo((s - a0 - 0.1) / 0.55) - (80 + pw_ + 40) * eo((s - (a1 - 0.45)) / 0.45)
            py = max(SAFE, (H - 150 - ph_) / 2)
            return i, k, (wx, wy, wx + fw, wy + fh), (px, py, px + pw_, py + ph_), sc
    return None


# ---------------- placement solver ----------------
def resolve_overlays(tr):
    """Fix each overlay's start and slot once, for its whole life. Returns list of dicts."""
    placed = []
    # the defendant's tag goes on his first shot that is not inside a report page and lasts >= 2 s
    for i, o in enumerate(OVL):
        if o[0] == "tag" and o[1] is None:
            for n in range(NF):
                s = SRC_T[n]
                if shot[n] == "defendant" and shot_start[n] == n and not in_report(s, 1.0) and \
                        n + 2 * FPS < NF and all(shot[m] == "defendant" for m in range(n, n + 2 * FPS)):
                    OVL[i] = (o[0], s + 0.2, o[2], o[3])
                    break
    for kind, s0, dur, p in OVL:
        n0 = int(out_of(s0) * FPS)
        n1 = min(NF, n0 + int(dur * FPS))
        who = p[0] if kind in ("tag", "brackets") else None
        frames = [n for n in range(n0, n1) if who is None or shot[n] == who]
        if kind == "tag":
            size = tag_size(p[1], p[2])
        elif kind == "brackets":
            size = label_size(p[1])
        elif kind == "popup":
            size = popup_size(p)
        else:
            size = banner_size(p)
        w_, h_ = size
        # hard keep-outs per frame: heads of whoever is on screen, report page/window, subtitle band
        heads, torsos = {}, {}
        for n in frames:
            fb = face_box(tr, shot[n], n)
            heads[n], torsos[n] = head_box(fb), torso_box(fb)
        cands, bxs = [], {}
        if kind in ("tag", "brackets"):
            ref = np.median([heads[n] for n in frames], 0) if frames else (800, 200, 1100, 600)
            if kind == "brackets":
                bxs = {n: bracket_box(tr, who, n) for n in frames}
                ref = (min(b[0] for b in bxs.values()), np.median([b[1] for b in bxs.values()]),
                       max(b[2] for b in bxs.values()), np.median([b[3] for b in bxs.values()]))
            if kind == "tag":                               # lower third, right beside the person
                yl = SUB_BAND[1] - 36 - h_
                cands += [("beside-L-low", ref[0] - 44 - w_, yl), ("beside-R-low", ref[2] + 44, yl)]
            else:                                           # label level with the top of the brackets
                cands += [("beside-R", ref[2] + 44, max(SAFE, ref[1])), ("beside-L", ref[0] - 44 - w_, max(SAFE, ref[1]))]
        order = {"tag": ["LL", "LR", "UL", "UR"], "brackets": ["UR", "UL"], "popup": ["LL", "LR", "UL", "UR"],
                 "banner": ["UL", "UR", "UC", "LL", "LR"]}[kind]
        grid = {"UL": (96, 96), "UR": (W - 96 - w_, 96), "UC": ((W - w_) / 2, 96),
                "LL": (96, SUB_BAND[1] - 36 - h_), "LR": (W - 96 - w_, SUB_BAND[1] - 36 - h_)}
        cands += [(g, *grid[g]) for g in order]
        best = None
        for rank, (name, x, y) in enumerate(cands):
            r = (x, y, x + w_, y + h_)
            ok = SAFE <= r[0] and SAFE <= r[1] and r[2] <= W - SAFE and r[3] <= SUB_BAND[1] - 20
            ok = ok and not any(inter(r, heads[n], 28) for n in frames)
            if kind == "brackets":                      # its label never touches its own moving brackets
                ok = ok and not any(inter(r, bxs[n], 24) for n in frames)
            for q in placed:                            # nor anyone else's brackets
                if q.get("bxs") and q["n0"] < n1 and n0 < q["n1"]:
                    ok = ok and not any(inter(r, b, 24) for b in q["bxs"].values())
            ok = ok and not any(inter(r, q["rect"], 24) for q in placed if q["n0"] < n1 and n0 < q["n1"])

            ok = ok and not any(in_report(SRC_T[n], 0.6) for n in range(n0, n1))
            if not ok:
                continue
            torso = np.mean([area(r, torsos[n]) for n in frames]) / (w_ * h_) if frames else 0
            score = torso * 10 + rank * 4               # lower thirds may sit over a robe or shirt; never a head
            if best is None or score < best[0]:
                best = (score, name, r)
        if best is None:
            print("PLACEMENT FAIL (dropped):", kind, p[:2])
            continue
        placed.append({"kind": kind, "s0": s0, "dur": dur, "p": p, "rect": best[2], "slot": best[1],
                       "n0": n0, "n1": n1, "who": who, "bxs": bxs if kind == "brackets" else None})
        print(f"placed {kind:8s} {str(p[1] if kind in ('tag', 'brackets') else p[0]):24s} {best[1]:12s} "
              f"{tuple(int(v) for v in best[2])} score={best[0]:.1f}")
    return placed


# ---------------- look ----------------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIGNETTE = (1 - 0.38 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2)[..., None]
GRAIN = [np.random.default_rng(i).normal(0, 7.0, (H, W, 1)).astype(np.float32) for i in range(6)]
_lut = np.arange(256, dtype=np.float32) / 255
_lut = _lut * 0.55 + (_lut * _lut * (3 - 2 * _lut)) * 0.45
LUT = np.stack([np.clip(_lut * 1.03, 0, 1), _lut, np.clip(_lut * 0.96, 0, 1)], 1) * 255


def grade(img, n):
    a = np.asarray(img.convert("RGB"))
    a = np.stack([LUT[a[..., i], i] for i in range(3)], -1)
    lum = a.mean(-1, keepdims=True)
    a = lum + (a - lum) * 1.1
    a = a * VIGNETTE + GRAIN[n % len(GRAIN)]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


def tile(frame, who, z=1.0):
    x, y, w, h = TILE[who]
    cw, ch = w / z, h / z
    cx, cy = x + (w - cw) / 2, y + (h - ch) * 0.4
    small = np.ascontiguousarray(np.asarray(frame)[int(cy):int(cy + ch) + 1, int(cx):int(cx + cw) + 1])
    small = cv2.fastNlMeansDenoisingColored(small, None, 3, 3, 5, 13)       # takes the compression blocks off
    img = Image.fromarray(small).resize((W, H), Image.LANCZOS,
                                        box=(cx - int(cx), cy - int(cy), cx - int(cx) + cw, cy - int(cy) + ch))
    return img.filter(ImageFilter.UnsharpMask(1.6, 80, 3)).convert("RGBA")


# ---------------- drawing kit ----------------
def paste_clip(fr, img, xy):
    x, y = int(round(xy[0])), int(round(xy[1]))
    l, t_ = max(0, -x), max(0, -y)
    r, b = min(img.width, W - x), min(img.height, H - y)
    if r > l and b > t_:
        fr.alpha_composite(img.crop((l, t_, r, b)), (x + l, y + t_))


def with_shadow(fr, card, xy, alpha=1.0, blur=16, off=(0, 10), strength=150):
    if alpha <= 0:
        return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, strength))
    sh.putalpha(card.split()[-1].point(lambda v: int(v * strength / 255)))
    paste_clip(lay, sh.filter(ImageFilter.GaussianBlur(blur)), (xy[0] + off[0], xy[1] + off[1]))
    paste_clip(lay, card, xy)
    if alpha < 1:
        lay.putalpha(lay.split()[-1].point(lambda v: int(v * alpha)))
    fr.alpha_composite(lay)


def typed_card(s, now, start, size, bg, fg, full_w, rate=26, accent=True):
    """Card at its final size; the text types on and the ground wipes in ahead of it."""
    n = int(max(0.0, now - start) * rate)
    fnt = F(HEAD, size)
    ch = size + 34
    card = Image.new("RGBA", (full_w, ch), (0, 0, 0, 0))
    grow = eo((now - start + 0.12) / 0.35)
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, int(full_w * grow), ch), fill=bg + (242,))
    tx = 28 + (10 if accent else 0)
    if accent:
        d.rectangle((0, 0, 9, ch), fill=ACCENT + (255,))
    d.text((tx, 14), s[:n], font=fnt, fill=fg + (255,))
    return card


def draw_tag(fr, o, s):
    main, sub = o["p"][1], o["p"][2]
    e = inout(s, o["s0"], o["dur"], 0.3, 0.3)
    x0, y0, x1, y1 = o["rect"]
    w_, h_ = int(x1 - x0), int(y1 - y0)
    card = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    grow = eo((s - o["s0"]) / 0.35)
    d.rectangle((0, 0, int(w_ * grow), h_), fill=GROUND + (242,))
    d.rectangle((0, 0, 9, h_), fill=ACCENT + (255,))
    n = int(max(0, s - o["s0"] - 0.15) * 26)
    d.text((34, 14), main[:n], font=F(HEAD, 60), fill=INK + (255,))
    sa = int(255 * c((s - o["s0"] - 0.6) / 0.3))
    d.text((36, 84), sub, font=F(ARCH, 28, "SemiBold"), fill=MUTED + (sa,))
    with_shadow(fr, card, (x0 - 30 * (1 - e), y0), e)


def draw_brackets(fr, o, s, tr, n):
    box = bracket_box(tr, o["who"], n)
    e = eo((s - o["s0"]) / 0.22) * (1 - c((s - (o["s0"] + o["dur"] - 0.25)) / 0.25))
    grow = 36 * (1 - e)
    bx = (box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow)
    d = ImageDraw.Draw(fr, "RGBA")
    col = ACCENT + (int(255 * e),)
    arm = 64
    for (x, y, sx, sy) in ((bx[0], bx[1], 1, 1), (bx[2], bx[1], -1, 1), (bx[0], bx[3], 1, -1), (bx[2], bx[3], -1, -1)):
        d.line((x, y, x + sx * arm, y), fill=col, width=8)
        d.line((x, y, x, y + sy * arm), fill=col, width=8)
    rx, ry = o["rect"][:2]
    card = typed_card(o["p"][1], s, o["s0"] + 0.3, 50, ACCENT, INK, int(o["rect"][2] - o["rect"][0]), accent=False)
    with_shadow(fr, card, (rx, ry), e)
    return bx


def draw_popup(fr, o, s):
    head, l1, l2 = o["p"]
    e = inout(s, o["s0"], o["dur"], 0.35, 0.3)
    x0, y0, x1, y1 = o["rect"]
    card = Image.new("RGBA", (int(x1 - x0), int(y1 - y0)), GROUND + (240,))
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, 9, card.height), fill=ACCENT + (255,))
    d.text((36, 24), "LEGAL TERM", font=F(ARCH, 24, "Bold"), fill=ACCENT + (255,))
    n = int(max(0, s - o["s0"] - 0.2) * 24)
    d.text((36, 56), head[:n], font=F(HEAD, 64), fill=INK + (255,))
    ta = int(255 * c((s - o["s0"] - 0.6) / 0.3))
    d.text((36, 146), l1, font=F(ARCH, 30, "Regular"), fill=INK + (ta,))
    d.text((36, 188), l2, font=F(ARCH, 30, "Regular"), fill=INK + (ta,))
    with_shadow(fr, card, (x0 - 60 * (1 - e), y0), e)


def draw_banner(fr, o, s):
    e = inout(s, o["s0"], o["dur"], 0.2, 0.3)
    x0, y0, x1, y1 = o["rect"]
    card = typed_card(o["p"][0], s, o["s0"], 60, ACCENT, INK, int(x1 - x0), accent=False)
    with_shadow(fr, card, (x0, y0 - 24 * (1 - e)), e)


def draw_subs(fr, s):
    for a, b, txt in subs:
        if a <= s < b:
            fnt = F(ARCH, 48, "Bold")
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(lay).text((W / 2, SUB_Y), txt, font=fnt, fill=(0, 0, 0, 255), anchor="mm",
                                     stroke_width=6, stroke_fill=(0, 0, 0, 255))
            lay = lay.filter(ImageFilter.GaussianBlur(3))
            ImageDraw.Draw(lay).text((W / 2, SUB_Y), txt, font=fnt, fill=INK + (255,), anchor="mm",
                                     stroke_width=3, stroke_fill=(0, 0, 0, 255))
            fr.alpha_composite(lay)
            return fnt.getbbox(txt, anchor="mm")
    return None


def render_report(fr, s, g):
    i, k, win, page, sc = g
    bg = fr.convert("RGB").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.35)).convert("RGBA")
    out = Image.blend(fr, bg, k)
    fw, fh = int(win[2] - win[0]), int(win[3] - win[1])
    border = Image.new("RGBA", (fw + 12, fh + 12), INK + (255,))
    border.alpha_composite(fr.resize((fw, fh), Image.BICUBIC), (6, 6))
    with_shadow(out, border, (win[0] - 6, win[1] - 6), 1.0, strength=int(170 * k))
    pg = page_at(i, s)
    pg = pg.resize((int(page[2] - page[0]), int(page[3] - page[1])), Image.LANCZOS)
    with_shadow(out, pg.rotate(-1.5, expand=True, resample=Image.BICUBIC), (page[0], page[1]), k, strength=170)
    return out


# ---------------- stages ----------------
if ARGS.stage == "track":
    run_track()
    sys.exit()

TR = load_track()
PLACED = resolve_overlays(TR)
if ARGS.stage == "plan":
    sys.exit()

if ARGS.stage == "video":
    r0, r1 = (0, NF) if ARGS.range is None else (int(ARGS.range[0] * FPS), min(NF, int(ARGS.range[1] * FPS)))
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{SRC_T[r0] - OFFSET:.3f}", "-i", str(SRC),
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    dec_t = SRC_T[r0] - 1 / FPS
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                            str(SCR / ARGS.out)], stdin=subprocess.PIPE)
    qc = []
    frame = None
    for n in range(r0, r1):
        s = SRC_T[n]
        while dec_t < s - 0.5 / FPS or frame is None:     # skips source frames inside trimmed silences
            raw = dec.stdout.read(SW * SH * 3)
            if len(raw) < SW * SH * 3:
                break
            frame = Image.frombytes("RGB", (SW, SH), raw)
            dec_t += 1 / FPS
        who = shot[n]
        fr = grade(tile(frame, who, zoom_at(n)), n)
        g = report_geom(s)
        drawn = []                                         # (name, rect) actually on screen this frame
        heads = [head_box(face_box(TR, who, n))]
        if g:
            fr = render_report(fr, s, g)
            _, k, win, page, sc = g
            hb = heads[0]
            heads = [(win[0] + hb[0] * sc, win[1] + hb[1] * sc, win[0] + hb[2] * sc, win[1] + hb[3] * sc)]
            if k > 0.95:
                drawn.append(("page", page))
        for o in PLACED:
            if not (o["n0"] <= n < o["n1"]):
                continue
            if o["who"] and who != o["who"]:
                continue
            if o["kind"] == "tag":
                draw_tag(fr, o, s)
            elif o["kind"] == "brackets":
                drawn.append(("brk", bracket_box(TR, o["who"], n)))
                draw_brackets(fr, o, s, TR, n)
            elif o["kind"] == "popup":
                draw_popup(fr, o, s)
            else:
                draw_banner(fr, o, s)
            drawn.append((o["kind"] + ":" + str(o["p"][1] if o["kind"] in ("tag", "brackets") else o["p"][0]), o["rect"]))
        sb = draw_subs(fr, s)
        if sb:
            drawn.append(("subs", (W / 2 + sb[0], SUB_Y + sb[1], W / 2 + sb[2], SUB_Y + sb[3])))
        # QC: nothing on a head, nothing on anything else, nothing off the safe area
        for i_, (nm, r) in enumerate(drawn):
            if nm not in ("page", "brk") and any(inter(r, hb) for hb in heads) and not nm.startswith("subs"):
                qc.append((n, nm, "covers a head"))
            for nm2, r2 in drawn[i_ + 1:]:
                if inter(r, r2):
                    qc.append((n, nm + " x " + nm2, "overlap"))
            if nm not in ("page", "subs") and (r[0] < SAFE - 1 or r[1] < SAFE - 1 or r[2] > W - SAFE + 1):
                qc.append((n, nm, "outside safe area"))
        enc.stdin.write(fr.convert("RGB").tobytes())
    enc.stdin.close()
    enc.wait()
    dec.kill()
    json.dump(qc, open(SCR / (ARGS.out + ".qc.json"), "w"))
    print("video", ARGS.out, r0, r1, "qc issues:", len(qc))
    sys.exit()


# ---------------- finish: concat parts, mix audio with the chosen sound set ----------------
def load(path, ss=None, to=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.float32).copy()


qc = []
for p in ARGS.parts:
    qc += json.load(open(SCR / (p + ".qc.json")))
print("QC issues across all parts:", len(qc))
for q in qc[:30]:
    print("  frame", q[0], f"({q[0] / FPS:.1f}s)", q[1], "-", q[2])
open(SCR / "v5_parts.txt", "w").write("".join(f"file '{SCR / p}'\n" for p in ARGS.parts))
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(SCR / "v5_parts.txt"),
                "-c", "copy", str(SCR / "v5_video.mp4")], check=True)

parts_ = []
for a_, b_ in SEGS:
    x = load(SRC, a_ - OFFSET, b_ - OFFSET)[: int(round((b_ - a_) * FPS)) * SR // FPS]
    f = int(SR * 0.025)
    x[:f] *= np.linspace(0, 1, f)
    x[-f:] *= np.linspace(1, 0, f)
    parts_.append(x)
speech = np.concatenate(parts_ + [np.zeros(SR * 3, np.float32)])
speech.tofile(SCR / "v5_speech.f32")
lev = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(SCR / "v5_speech.f32"),
                      "-af", "dynaudnorm=f=200:g=5:p=0.9:m=8,loudnorm=I=-14:TP=-2", "-ar", str(SR), "-f", "f32le", "-"],
                     capture_output=True).stdout
mix = np.frombuffer(lev, np.float32).copy()


def add(x, at, vol):
    """vol is the sound's peak level (0-1 full scale), set after the voices are levelled."""
    x = x / (np.abs(x).max() + 1e-6)
    i = int(at * SR)
    if 0 <= i < len(mix):
        mix[i:i + len(x)] += x[: len(mix) - i] * vol


V2 = {k: load(SCR / f"{k}.mp3") for k in ("shutter_1", "sfx_whoosh", "sfx_boom", "sfx_key", "sfx_paper")}


def ticks(at, text, rate=26, vol=0.035):
    for i in range(0, len(text), 2):
        if text[i] != " ":
            add(V2["sfx_key"], at + i / rate, vol)


for a_, b_, _ in REPORT:                                 # page in: paper; page out: soft whoosh
    add(V2["sfx_paper"], out_of(a_ - 0.35), 0.10)
    add(V2["sfx_whoosh"], out_of(b_ + 0.1), 0.06)
for o in PLACED:
    at = o["n0"] / FPS
    if o["kind"] == "tag":
        first = min([n for n in range(o["n0"], o["n1"]) if shot[n] == o["who"]], default=o["n0"])
        ticks(first / FPS + 0.15, o["p"][1])
    elif o["kind"] == "brackets":
        if "CUSTODY" in o["p"][1]:
            add(V2["shutter_1"], at, 0.14)
        ticks(at + 0.3, o["p"][1])
    elif o["kind"] == "popup":
        add(V2["sfx_whoosh"], at, 0.06)
        ticks(at + 0.2, o["p"][0], rate=24)
    elif o["kind"] == "banner":
        add(V2["sfx_boom"], at, 0.2)
        ticks(at, o["p"][0])
mix[: int(SR * DUR)].astype(np.float32).tofile(SCR / "v5.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCR / "v5_video.mp4"), "-f", "f32le", "-ar", str(SR),
                "-ac", "1", "-i", str(SCR / "v5.f32"), "-af", "alimiter=limit=0.84",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                str(SCR / ARGS.out)], check=True)
print("done", round(DUR, 1), "s ->", SCR / ARGS.out)
