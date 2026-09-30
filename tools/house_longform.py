"""House-style long-form renderer (Texas Trial Tracker). Every case-specific choice comes from the case's
EDIT_PLAN.json (tools/house_plan.py writes it from CASE_FILE.md + the transcript; a person reviews it before render).

Built from the prototypes Nathan approved on 2026-09-29 (research/longform_style/): two-shots with the defendant left
and Boyd right, name tags, brackets, legal-term pop-ups, report pages, cold open -> sting -> case-file intro -> body ->
"Do you agree with Judge Boyd?" outro. Layers: the footage renders once in chunks; each overlay is its own alpha clip;
captions are an ASS layer - so a caption or overlay change is a few-minute re-composite.

Render a case with ONE command (it re-checks the plan, renders the intro, the overlay layers, the chunks and the
finish, in that order):  boyd house "<house dir>" --stage render [--workdir "D:/Boyd Clips/house_work"]
Single stages (repo root; PLAN = out/review/<date>_<vid>_<start>_house/EDIT_PLAN.json):
  python tools/house_longform.py plan  --plan PLAN            # print shots, placements, QC
  python tools/house_longform.py captions --plan PLAN         # write + print every caption line (read them!)
  python tools/house_longform.py layers --plan PLAN           # one alpha clip per overlay + layers.json (stamped)
  python research/longform_style/run_chunks.py tools/house_longform.py --plan PLAN --out house_longform.mp4
The finish stage refuses layers made from another version of the plan: re-run `layers` after any plan edit.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "research/longform_style"))
import house_trim  # noqa: E402
import tilecache  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("stage", choices=["track", "video", "layers", "finish", "plan", "captions"])
ap.add_argument("--range", nargs=2, type=float, default=None)
ap.add_argument("--out", default="full.mp4")
ap.add_argument("--parts", nargs="*", default=[])
ap.add_argument("--plan", required=True)
ARGS = ap.parse_args()

PLAN = json.load(open(ARGS.plan, encoding="utf-8"))
SRC = ROOT / PLAN["source"]
OFFSET = float(PLAN["offset"])
WORDS = json.load(open(ROOT / PLAN["speakers_words"]))
SCR = Path(ARGS.plan).resolve().parent                   # the case's house/ folder: every intermediate lives here
W, H, FPS, SR = 1920, 1080, 30, 48000
SW, SH = 1280, 720
TILE = {k: tuple(v) for k, v in PLAN["tiles"].items()}   # x, y, w, h in the 1280 frame, crop on each person
S0, S1 = PLAN["span"]                                    # tracked / transcribed span (house_prep.py)
TNF = int((S1 - S0) * FPS)
E0, E1 = PLAN["edit"]                                    # the story's first and last second
GAP, KEEP = 1.0, 0.3
COLD = tuple(PLAN["cold_open"])
WORDS_FILE, TRACK_FILE = SCR / "words_large.json", SCR / "track.npz"
INTRO = SCR / "casefile_intro.mp4"

GROUND, INK, ACCENT, MUTED = (0x15, 0x18, 0x1D), (0xF2, 0xEE, 0xE3), (0xD4, 0x2B, 0x2B), (0xA8, 0xA4, 0x9C)
MARKER = (255, 222, 60)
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


def eio(x):
    x = c(x)
    return 3 * x * x - 2 * x * x * x


def inout(s, a, dur, fin=0.3, fout=0.3):
    return eo((s - a) / fin) * (1 - c((s - (a + dur - fout)) / fout))


# ---------------- the edit ----------------
REACT = [tuple(x[:2]) for x in PLAN.get("react", [])]              # full screen on the defendant
BOTH_MANUAL = [tuple(x[:2]) for x in PLAN.get("two_shots", [])]   # both of them, sliding split
# full screen on Boyd whoever speaks (e.g. a lawyer talking off camera while the defendant's crop shows an empty podium)
BOYD_HOLD = [tuple(x[:2]) for x in PLAN.get("boyd_shots", [])]
DEF_OFF = [tuple(x[:2]) for x in PLAN.get("defendant_off", [])]  # measured by prep: the defendant's tile is black
DEF_EARLY = []
MIN_SHOT = 3.0
PUSH = tuple(PLAN.get("push", [0.0, 0.0]))
SLIDE = 0.45
# (page on, page off, [spans read], title, subtitle)
REPORT = [(p["on"], p["off"], [tuple(x) for x in p["spans"]], p["title"], p.get("subtitle", "As read by the Court"))
          for p in PLAN.get("pages", [])]
OVL = [(o["kind"], o.get("at"), float(o["dur"]), tuple(o["payload"])) for o in PLAN.get("overlays", [])]
LEAVES = float(PLAN.get("defendant_leaves") or 1e9)      # after this the defendant has been walked out


def plan_stamp():
    """What the overlay layers are made from: the plan file and the words (layers.json carries it; finish checks)."""
    h = hashlib.sha256(Path(ARGS.plan).read_bytes())
    h.update(WORDS_FILE.read_bytes() if WORDS_FILE.is_file() else b"")
    return h.hexdigest()


# the transcript is the edit: silence trims, shots, captions and report pages are all built from it. A missing
# words_large.json used to be read as "no words" and rendered a 230 s cut of a 562 s case with 17 caption lines
# (2026-09-30); `house_prep.py --force words` moves the old file aside before a 7.5-minute run, so an interrupted
# run - or a copied house folder - leaves none. Only the legacy `track` stage may make it.
if ARGS.stage != "track":
    if not WORDS_FILE.is_file():
        sys.exit(f"{WORDS_FILE} is missing - run tools/house_prep.py for this case (nothing renders without it)")
    try:
        _prep_words = json.load(open(SCR / "PREP.json", encoding="utf-8")).get("steps", {}).get("words")
    except (OSError, ValueError):
        _prep_words = None                               # a plan copied out of its house folder: no PREP.json
    if _prep_words is not None and _prep_words.get("ok") is not True:
        sys.exit(f"{SCR / 'PREP.json'}: the words step is not ok ({_prep_words}) - rerun tools/house_prep.py")
    twords = json.load(open(WORDS_FILE))
    if not twords:
        sys.exit(f"{WORDS_FILE} holds no words - rerun tools/house_prep.py --force words")
else:
    twords = json.load(open(WORDS_FILE)) if WORDS_FILE.is_file() else []
lab = [x for x in WORDS if x["label"] in TILE]


def label_at(t):
    near = min(lab, key=lambda x: abs(x["t"] - t))
    return near["label"] if abs(near["t"] - t) < 1.5 else "boyd"


# caption corrections (house_plan + the caption read-through): each replaces the words heard in [a, b) with what was
# said. Nathan 2026-09-29: "you literally know the context you can put 2 and 2 together".
LINE_FIX = [tuple(x) for x in PLAN.get("caption_fixes", [])]
twords = [x for x in twords if "[" not in x["w"]]
# join tokens whisper splits: "ma 'am", "15 -year -old", "anti -theft"
_j = []
for x in twords:
    if _j and x["w"][:1] in "-'" and x["t"] - _j[-1]["e"] < 0.3:
        _j[-1] = dict(_j[-1], w=_j[-1]["w"] + x["w"], e=x["e"])
    else:
        _j.append(dict(x))
twords = _j
for a, b, text in LINE_FIX:
    twords = [x for x in twords if not a <= x["t"] < b]
    ws = text.split()
    for i, w_ in enumerate(ws):
        t0 = a + (b - a) * i / len(ws)
        twords.append({"t": round(t0, 3), "e": round(t0 + (b - a) / len(ws) * 0.9, 3), "w": w_, "p": 1.0})
twords.sort(key=lambda x: x["t"])
# names of the defendant and of third parties never appear in caption text (audio is untouched)
NAMES = dict(PLAN.get("names_masked", {}))                # names never shown in caption text; audio untouched
for x in twords:
    core = x["w"].strip(".,?!")
    if core in NAMES:
        x["w"] = (NAMES[core] + x["w"][len(core):]) if NAMES[core] else ""
twords = [x for x in twords if x["w"]]
WORD_FIX = {"zoom": "Zoom", "defendants": "defendant's", **PLAN.get("word_fixes", {})}
for x in twords:
    x["w"] = WORD_FIX.get(x["w"], x["w"])
HIDE = (0.0, 0.0)
for x in twords:
    x["label"] = label_at(x["t"])

# segments: the whole case, cut only inside long silences (tools/house_trim.py; tools/house_plan.py mirrors it). With
# the plan's "trim_edge_db" each cut edge also moves out of speech the transcript missed or timed early.
ew = [x for x in twords if E0 <= x["t"] < E1]
if not ew and ARGS.stage != "track":
    sys.exit(f"no transcript words inside the edit {PLAN['edit']} ({WORDS_FILE}) - check the plan's edit and the "
             "words file")
SEGS = house_trim.segments(twords, E0, E1, GAP, KEEP)
if PLAN.get("trim_edge_db") is not None and ARGS.stage != "track":
    SEGS = house_trim.widen(SEGS, house_trim.loudness(SRC, OFFSET, S0, S1), S0, float(PLAN["trim_edge_db"]))
SRC_T = []
for a_, b_ in SEGS:
    SRC_T += [a_ + i / FPS for i in range(int(round((b_ - a_) * FPS)))]
SRC_T = np.array(SRC_T)
NF = len(SRC_T)
DUR = NF / FPS
OUT_A = np.cumsum([0] + [int(round((b_ - a_) * FPS)) for a_, b_ in SEGS])[:-1] / FPS


def out_of(s):
    for (a_, b_), oa in zip(SEGS, OUT_A):
        if s < a_:
            return oa
        if s < b_:
            return oa + s - a_
    return DUR


def in_report(s, pad=0.0):
    return any(a - pad <= s < b + pad for a, b, *_ in REPORT)


# ---------------- shots ----------------
# his turns: runs of his words with gaps under 0.8 s
turns = []
for x in twords:
    if x["label"] != "defendant" or not (E0 <= x["t"] < E1):
        continue
    if turns and x["t"] - turns[-1][1] < 0.8:
        turns[-1][1] = x["e"]
    else:
        turns.append([x["t"], x["e"]])
both = [list(b) for b in BOTH_MANUAL]
for a, b in turns:
    # a quick answer: show them both - never inside a Boyd hold or while the defendant's tile is black
    if b - a < 2.5 and not any(r0 <= a < r1 for r0, r1 in REACT) and \
            not any(r0 < b + 1.0 and a - 1.2 < r1 for r0, r1 in BOYD_HOLD + DEF_OFF):
        both.append([a - 1.2, b + 1.0])
both.sort()
merged = []
for a, b in both:                                            # answers close together become one two-shot
    if merged and a - merged[-1][1] < 4.0:
        merged[-1][1] = max(merged[-1][1], b)
    else:
        merged.append([a, max(b, a + 4.0)])
BOTH = [(a, b) for a, b in merged if not in_report(a, 0.5) and not in_report(b, 0.5)
        and not any(r0 < b and a < r1 for r0, r1 in REACT) and a < LEAVES]   # no two-shot once the defendant has left


BOYD_OFF = [tuple(x) for x in PLAN.get("boyd_off", [])]           # measured: her tile black
FULLCAM = tuple(PLAN.get("fullcam", [0.0, 0.0]))                 # measured: Zoom shows the court camera full frame


def base_state(s, last):
    if any(a <= s < b for a, b in BOYD_OFF) or FULLCAM[0] <= s < FULLCAM[1]:
        return "defendant"
    if any(a <= s < b for a, b in DEF_OFF):                  # his tile is black: Boyd, never him or a two-shot
        return "boyd"
    if any(a <= s < b for a, b in REACT):
        return "defendant"
    if any(a <= s < b for a, b in BOTH):
        return "both"
    if any(a <= s < b for a, b in BOYD_HOLD):
        return "boyd"
    near = [x for x in twords if x["t"] - 0.15 <= s <= x["e"] + 0.35 and x["label"] in TILE]
    return near[0]["label"] if near else last


shot, last = [], "boyd"
for n in range(NF):
    last = base_state(SRC_T[n], last)
    shot.append(last)
# long Boyd stretches: slide to the two-shot for ~5 s so we see him listening (once per 25 s of her)
runs = []
for n, w_ in enumerate(shot):
    if runs and runs[-1][0] == w_:
        runs[-1][2] = n
    else:
        runs.append([w_, n, n])
for w_, a_n, b_n in runs:
    L = (b_n - a_n + 1) / FPS
    if w_ != "boyd" or L < 25:
        continue
    k_ = int(L // 25)
    for j in range(1, k_ + 1):
        mid = SRC_T[a_n + int((b_n - a_n) * j / (k_ + 1))]
        if in_report(mid, 3.0) or any(o[1] and o[1] - 6 < mid < o[1] + o[2] + 6 for o in OVL) or mid > LEAVES:
            continue                                        # never under a page or an overlay
        if any(r0 - 1.0 < mid + 5.2 and mid - 3.2 < r1 for r0, r1 in BOYD_HOLD + DEF_OFF):
            continue                                        # nor inside a Boyd hold or over his black tile
        g_ = min((x["e"] for x in twords if abs(x["e"] - mid) < 3), key=lambda v: abs(v - mid), default=mid)
        BOTH.append((g_ + 0.1, g_ + 5.1))
        for n in range(NF):
            if g_ + 0.1 <= SRC_T[n] < g_ + 5.1:
                shot[n] = "both"
protected = np.array([any(a <= SRC_T[n] < b for a, b in REACT + BOTH + BOYD_OFF + [FULLCAM] + BOYD_HOLD + DEF_OFF)
                      for n in range(NF)])
for _ in range(3):                                           # no unprotected shot under MIN_SHOT
    runs, cur = [], None
    for n, w_ in enumerate(shot):
        if cur and w_ == cur[0]:
            cur[2] = n
        else:
            cur = [w_, n, n]
            runs.append(cur)
    for i, r in enumerate(runs):
        if (r[2] - r[1] + 1) < MIN_SHOT * FPS and i > 0 and not protected[r[1]:r[2] + 1].any():
            for n in range(r[1], r[2] + 1):
                shot[n] = runs[i - 1][0]
gaps = [((x["e"] + y["t"]) / 2) for x, y in zip(twords, twords[1:]) if y["t"] - x["e"] >= 0.12]
new_shot = list(shot)
for n in [n for n in range(1, NF) if shot[n] != shot[n - 1]]:     # changes land in a gap between words
    g = min(gaps, key=lambda v: abs(v - SRC_T[n])) if gaps else SRC_T[n]
    if abs(g - SRC_T[n]) <= 0.8:
        m = int(np.argmin(np.abs(SRC_T - g)))
        lo, hi = sorted((m, n))
        for k in range(lo, hi):
            new_shot[k] = shot[n - 1] if m > n else shot[n]
shot = new_shot

# split position: W = all Boyd, 0 = all him, W/2 = the two-shot. Slides only into / out of the two-shot.
# split position = left edge of Boyd's panel: 0 = all Boyd, W = all him, W/2 = two-shot (him left, Boyd right)
TARGET = {"boyd": 0.0, "defendant": float(W), "both": W / 2}
XS = np.array([TARGET[w_] for w_ in shot])
for n in [n for n in range(1, NF) if shot[n] != shot[n - 1]]:
    if "both" in (shot[n], shot[n - 1]):
        a, b = TARGET[shot[n - 1]], TARGET[shot[n]]
        L = int(SLIDE * FPS)
        for k in range(L):
            if n + k < NF and shot[n + k] == shot[n]:
                XS[n + k] = a + (b - a) * eio((k + 1) / L)
shot_start, st = [], 0
for n in range(NF):
    if n == 0 or shot[n] != shot[n - 1]:
        st = n
    shot_start.append(st)


def zoom_at(n):
    s_ = SRC_T[n]
    if XS[n] not in (0.0, float(W)) or not (PUSH[0] <= s_ < PUSH[1]):
        return 1.0
    return 1.0 + 0.08 * eo((s_ - PUSH[0]) / (PUSH[1] - PUSH[0]))


# ---------------- subtitles ----------------
# captions: whole sentences first (break at . ? !, a speaker change or a real pause), then a long sentence is
# split into even lines of at most 8 words, preferring a comma near each split, so no word is left alone
def _lines(sent):
    n = len(sent)
    k = -(-n // 8)
    cuts, start = [], 0
    for j in range(1, k):
        ideal = round(n * j / k)
        near = [i for i in range(max(start + 2, ideal - 2), min(n - 2, ideal + 2) + 1) if sent[i - 1]["w"][-1:] == ","]
        cut = min(near, key=lambda i: abs(i - ideal)) if near else ideal
        cuts.append(cut)
        start = cut
    bounds = [0] + cuts + [n]
    return [sent[bounds[i]:bounds[i + 1]] for i in range(len(bounds) - 1)]


TITLES = ("mr.", "mrs.", "ms.", "dr.")                     # "Mr." never ends a caption sentence: it stays with the name
sents, cur = [], []
for x in [x for x in twords if E0 <= x["t"] < E1 and not HIDE[0] <= x["t"] < HIDE[1]]:
    gap = x["t"] - cur[-1]["e"] if cur else 0
    title = bool(cur) and cur[-1]["w"].lower() in TITLES
    if cur and (gap > 1.5 or (cur[-1]["w"][-1:] in ".?!" and not title)
                or (x["label"] != cur[-1]["label"] and gap > 0.3 and not title)):
        sents.append(cur)
        cur = []
    cur.append(x)
if cur:
    sents.append(cur)
subs = []
for sent in sents:
    sent[0] = dict(sent[0], w=sent[0]["w"][:1].upper() + sent[0]["w"][1:])     # a caption sentence starts capitalised
    for ln in _lines(sent):
        # a line stays up while it is spoken, never much longer (a trimmed pause must not leave it hanging)
        subs.append((ln[0]["t"], min(ln[-1]["e"] + 0.15, ln[0]["t"] + 1.2 + 0.45 * len(ln)), " ".join(y["w"] for y in ln)))
subs = [(a_, min(b_, subs[i + 1][0]) if i + 1 < len(subs) else b_, t_) for i, (a_, b_, t_) in enumerate(subs)]
SUB_Y = 978
SUB_BAND = (W * 0.08, 925, W * 0.92, 1035)
SAFE = 64
WM_W = int(round(W * 0.06))
WM_M = int(round(W * 0.035))
WM_RECT = (W - WM_M - WM_W, WM_M, W - WM_M, WM_M + 50)       # the channel mark, top right

# ---------------- face tracking + words ----------------
PRIOR = {k: tuple(v) for k, v in PLAN.get("face_priors", {"boyd": [1230, 470, 380], "defendant": [930, 390, 150]}).items()}


def run_track():
    from identity import faces_in
    from faster_whisper import WhisperModel
    wav = SCR / "full_span.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{S0 - OFFSET:.3f}", "-t", f"{S1 - S0:.3f}", "-i", str(SRC),
                    "-ac", "1", "-ar", "16000", str(wav)], check=True)
    if not WORDS_FILE.exists():
        # large-v3 with the case's context, every time (memory boyd-captions-quality); read every line after
        segs, _ = WhisperModel("large-v3", device="cpu", compute_type="int8").transcribe(
            str(wav), word_timestamps=True, beam_size=5, initial_prompt=PLAN.get("context_prompt", ""))
        tw = [{"t": round(w_.start + S0, 3), "e": round(w_.end + S0, 3), "w": w_.word.strip(), "p": round(w_.probability, 3)}
              for sg in segs for w_ in sg.words]
        json.dump(tw, open(WORDS_FILE, "w"))
        print("words", len(tw))
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{S0 - OFFSET:.3f}", "-i", str(SRC), "-t", f"{S1 - S0:.3f}",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    out = {k: np.full((TNF, 4), np.nan, np.float32) for k in TILE}
    prev = dict(PRIOR)
    lost = {k: 0 for k in TILE}
    for n in range(TNF):
        raw = dec.stdout.read(SW * SH * 3)
        if len(raw) < SW * SH * 3:
            break
        if n % 2:
            continue
        fr = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        for k, (x, y, w, h) in TILE.items():
            cands = [r for r in faces_in(cv2.resize(fr[y:y + h, x:x + w], (W, H)), 0.6)
                     if 0.55 * PRIOR[k][2] < r[2] < 1.6 * PRIOR[k][2]]         # a face his size, not a passer-by's
            lim = PLAN.get("face_x_limits", {}).get(k)                         # e.g. keep off the lawyer beside her
            if lim:
                cands = [r for r in cands if lim[0] <= r[0] + r[2] / 2 <= lim[1]]
            # after 1.5 s without him, look again from where he stands (the podium), not where he was last
            px, py, _ = prev[k] if lost[k] < 45 else PRIOR[k]
            best = min(cands, key=lambda r: np.hypot(r[0] + r[2] / 2 - px, r[1] + r[3] / 2 - py), default=None)
            if best is not None and np.hypot(best[0] + best[2] / 2 - px, best[1] + best[3] / 2 - py) < 380:
                out[k][n] = best[:4]
                prev[k] = (best[0] + best[2] / 2, best[1] + best[3] / 2, best[2])
                lost[k] = 0
            else:
                lost[k] += 2
    dec.kill()
    for k in TILE:
        a = out[k]
        idx = np.where(~np.isnan(a[:, 0]))[0]
        for j in range(4):
            a[:, j] = np.interp(np.arange(TNF), idx, a[idx, j])
        out[k] = np.array([np.median(a[max(0, n - 15):n + 16], 0) for n in range(TNF)])
        print(k, "detected on", len(idx), "of", TNF // 2, "samples")
    np.savez(TRACK_FILE, **out)


# ---------------- geometry ----------------
def tface(tr, who, n):
    """Face box in the tile's own 1920x1080 frame (no push, no split)."""
    ti = min(TNF - 1, max(0, int(round((SRC_T[n] - S0) * FPS))))
    x, y, w, h = tr[who][ti]
    return (x, y, x + w, y + h)


SPAN_FX = {}


def panel_x0(tr, who, n):
    """Left edge, in tile pixels, of the part of a tile shown in its half of the split (steady per two-shot)."""
    key = (who, shot_start[n])
    if key not in SPAN_FX:
        m = shot_start[n]
        e = m
        while e < NF and shot[e] == shot[m]:
            e += 1
        SPAN_FX[key] = float(np.median([(tface(tr, who, k)[0] + tface(tr, who, k)[2]) / 2 for k in range(m, e, 3)]))
    return SPAN_FX[key]


def layout(tr, n):
    """[(who, dst_x0, dst_x1, src_x0, zoom)] for frame n."""
    xs = XS[n]
    if xs <= 0.5:
        return [("boyd", 0, W, 0, zoom_at(n))]
    if xs >= W - 0.5:
        return [("defendant", 0, W, 0, zoom_at(n))]
    out = []
    for who, d0, d1 in (("defendant", 0, xs), ("boyd", xs, W)):   # Nathan: Boyd on the right
        pw = d1 - d0
        fx = panel_x0(tr, who, n)
        sx = min(max(0.0, fx - pw / 2), W - pw)
        out.append((who, d0, d1, sx, 1.0))
    return out


def xform(box, z):
    ax, ay = W / 2, H * 0.4
    x0, y0, x1, y1 = box
    return (ax + (x0 - ax) * z, ay + (y0 - ay) * z, ax + (x1 - ax) * z, ay + (y1 - ay) * z)


def in_fullcam(n):
    return FULLCAM[0] <= SRC_T[n] < FULLCAM[1]


def screen_face(tr, who, n):
    if in_fullcam(n):
        return None                                          # no overlays are placed there; nothing to track
    for w_, d0, d1, sx, z in layout(tr, n):
        if w_ != who:
            continue
        fb = xform(tface(tr, who, n), z) if d1 - d0 >= W - 0.5 else tface(tr, who, n)
        fb = (fb[0] - sx + d0, fb[1], fb[2] - sx + d0, fb[3])
        if fb[2] < d0 or fb[0] > d1:
            return None
        return fb, (d0, d1)
    return None


def head_box(fb):
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    return (x0 - 0.35 * w, y0 - 0.45 * h, x1 + 0.35 * w, y1 + 0.25 * h)


def torso_box(fb):
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    return (cx - 1.9 * w, y1 + 0.1 * h, cx + 1.9 * w, H)


def heads_on(tr, n):
    out = []
    for who in TILE:
        f = screen_face(tr, who, n)
        if f:
            out.append((who, head_box(f[0]), torso_box(f[0])))
    return out


def inter(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def area(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def bracket_box(tr, who, n):
    f = screen_face(tr, who, n)
    if not f:
        return None
    (x0, y0, x1, y1), (d0, d1) = f
    fw, fh = x1 - x0, y1 - y0
    return (max(d0 + SAFE / 2, SAFE, x0 - 0.9 * fw), max(SAFE, y0 - 0.6 * fh),
            min(d1 - SAFE / 2, W - SAFE, x1 + 0.9 * fw), min(SUB_BAND[1] - 30, y1 + 1.4 * fh))


def visible(who, n):
    return who is None or (XS[n] > 0.5 if who == "defendant" else XS[n] < W - 0.5)


# ---------------- sizes ----------------
def tag_size(main, sub):
    return int(max(F(HEAD, 48).getlength(main), F(ARCH, 24, "SemiBold").getlength(sub)) + 64), 106


def label_size(s, size=50):
    return int(F(HEAD, size).getlength(s) + 56), size + 34


# ---------------- report pages ----------------
PW = 900
PFONT = F(COUR, 38)
LINE_DY = 60


def report_words(spans):
    out = []
    for a, b in spans:
        part = [dict(x) for x in twords if a <= x["t"] < b]
        if out and part:
            out[-1]["w"] = out[-1]["w"].rstrip(".,") + ","
            part[0]["w"] = part[0]["w"][0].lower() + part[0]["w"][1:]
        out += part
    return out


def layout_page(ws):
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
for a, b, spans, title, subtitle in REPORT:
    bx, ph = layout_page(report_words(spans))
    pg = Image.new("RGBA", (PW, ph), (246, 243, 234, 255))
    pn = RNG.normal(0, 5, (ph, PW, 1)).astype(np.float32)
    pg = Image.fromarray(np.clip(np.asarray(pg).astype(np.float32) + np.concatenate([pn, pn, pn, 0 * pn], -1), 0, 255)
                         .astype(np.uint8))
    d = ImageDraw.Draw(pg)
    d.text((50, 40), "187TH DISTRICT COURT", font=F(ARCH, 22, "Bold"), fill=(70, 70, 70))
    d.text((50, 70), title, font=F(HEAD, 54), fill=GROUND)
    d.line((50, 140, PW - 50, 140), fill=(40, 40, 40), width=3)
    d.text((50, 152), subtitle, font=F(ARCH, 22, "Regular"), fill=(95, 95, 95))
    PAGES.append((a, b, pg, bx))
GROUPS = []                                                  # pages close together share one split
for i, (a, b, *_) in enumerate(REPORT):
    if GROUPS and a - REPORT[GROUPS[-1][-1]][1] < 3.0:
        GROUPS[-1].append(i)
    else:
        GROUPS.append([i])


def page_at(i, s):
    a, b, pg, bx = PAGES[i]
    pg = pg.copy()
    hl = Image.new("RGBA", pg.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    for (x, y, wl, t_, t0, t1) in bx:
        k = c((s - t0) / max(0.12, t1 - t0))
        if k > 0:
            hd.rectangle((x - 4, y - 4, x + (wl + PFONT.getlength(" ")) * k, y + 46), fill=MARKER + (170,))
    pg.alpha_composite(hl)
    d = ImageDraw.Draw(pg)
    for (x, y, wl, t_, t0, t1) in bx:
        d.text((x, y), t_, font=PFONT, fill=(25, 25, 25))
    return pg


def report_geom(s):
    """(k, window rect, scale, [(page index, rect)]) or None."""
    for g in GROUPS:
        ga, gb = REPORT[g[0]][0], REPORT[g[-1]][1]
        if not (ga - 0.35 <= s < gb + 0.7):
            continue
        k = eo((s - (ga - 0.35)) / 0.55) * (1 - eo((s - (gb + 0.15)) / 0.5))
        sc = 1 - 0.5 * k
        fw, fh = W * sc, H * sc
        wx = (W - fw) / 2 + ((W - 80 - fw) - (W - fw) / 2) * k
        wy = (H - fh) / 2 - 70 * k
        pages = []
        for j_, i in enumerate(g):
            a, b = REPORT[i][0], REPORT[i][1]
            t_in = a - 0.35 if j_ == 0 else max(a - 0.35, REPORT[g[j_ - 1]][1] + 0.3)
            t_out = b + 0.1
            pw_, ph_ = PAGES[i][2].width, PAGES[i][2].height
            off = -pw_ - 60
            px = off + (80 - off) * eo((s - t_in) / 0.5) - (80 - off) * eo((s - t_out) / 0.4)
            if s < t_in or px <= off + 1:
                continue
            py = max(SAFE, (H - 150 - ph_) / 2)
            pages.append((i, (px, py, px + pw_, py + ph_)))
        return k, (wx, wy, wx + fw, wy + fh), sc, pages
    return None


# ---------------- placement solver ----------------
def resolve_overlays(tr):
    placed = []
    for i, o in enumerate(OVL):                              # tags: every clean solo shot long enough, in order
        if o[0] == "tag" and o[1] is None:
            who = o[3][0]
            starts = []
            for n in range(NF):
                need = int((o[2] + 0.5) * FPS)
                if shot[n] in (who, "both") and shot_start[n] == n and not in_report(SRC_T[n], 1.0) and \
                        n + need < NF and all(shot[m] == shot[n] for m in range(n, n + need)):
                    # a name tag may introduce someone in the two-shot too, once the slide has settled
                    starts.append(SRC_T[n] + (SLIDE + 0.3 if shot[n] == "both" else 0.2))
            OVL[i] = (o[0], starts, o[2], o[3])
    for kind, s0s, dur, p in OVL:
      for s0 in (s0s if isinstance(s0s, list) else [s0s]):
          n0 = int(out_of(s0) * FPS)
          n1 = min(NF, n0 + int(dur * FPS))
          if kind in ("popup", "banner") and n0 < NF:
              # a card ends with the shot it opens on: it is drawn (and fades) on source time, so one that ran past
              # a silence cut into the next shot sat there a frame, then snapped out (jumpsuit banner, 2026-09-30)
              m = n0
              while m < n1 and shot[m] == shot[n0]:
                  m += 1
              if m < n1:
                  if SRC_T[m - 1] - s0 < 2.0:
                      print("PLACEMENT FAIL (dropped):", kind, p[:2])
                      print(f"  ({kind} at {s0}: its shot ends {SRC_T[m - 1] - s0:.1f} s after it opens; it needs 2 s)")
                      continue
                  dur = round(SRC_T[m - 1] + 1 / FPS - s0, 3)
                  n1 = m
          who = p[0] if kind in ("tag", "brackets") else None
          frames = [n for n in range(n0, n1) if visible(who, n)]
          size = {"tag": lambda: tag_size(p[1], p[2]), "brackets": lambda: label_size(p[1]),
                  "popup": lambda: (700, 250), "banner": lambda: label_size(p[0], 60)}[kind]()
          w_, h_ = size
          hs = {n: heads_on(tr, n) for n in range(n0, n1)}
          cands, bxs = [], {}
          if kind in ("tag", "brackets"):
              own = [hb for n in frames for w2, hb, _ in hs[n] if w2 == who]
              ref = np.median(own, 0) if own else (800, 200, 1100, 600)
              if kind == "brackets":
                  bxs = {n: bracket_box(tr, who, n) for n in frames}
                  bxs = {n: b for n, b in bxs.items() if b}
                  if not bxs:                                # the person is never on screen there: nothing to frame
                      print("PLACEMENT FAIL (dropped):", kind, p[:2])
                      print(f"  (brackets at {s0}: {who} is not on screen at any frame of it)")
                      continue
                  ref = (min(b[0] for b in bxs.values()), np.median([b[1] for b in bxs.values()]),
                         max(b[2] for b in bxs.values()), np.median([b[3] for b in bxs.values()]))
                  cands += [("beside-R", ref[2] + 44, max(SAFE + 60, ref[1])), ("beside-L", ref[0] - 44 - w_, max(SAFE + 60, ref[1]))]
              else:
                  yl = SUB_BAND[1] - 36 - h_
                  cands += [("beside-L-low", ref[0] - 44 - w_, yl), ("beside-R-low", ref[2] + 44, yl)]
          order = {"tag": ["LL", "LR", "UL"], "brackets": ["UL", "UR", "LL", "LR"], "popup": ["LL", "LR", "UL", "UR"],
                   "banner": ["UL", "UC", "LL", "LR"]}[kind]
          grid = {"UL": (96, 96), "UR": (W - 96 - w_, 180), "UC": ((W - w_) / 2, 96),
                  "LL": (96, SUB_BAND[1] - 36 - h_), "LR": (W - 96 - w_, SUB_BAND[1] - 36 - h_)}
          cands += [(g, *grid[g]) for g in order]
          best = None
          for rank, (name, x, y) in enumerate(cands):
              r = (x, y, x + w_, y + h_)
              ok = SAFE <= r[0] and SAFE <= r[1] and r[2] <= W - SAFE and r[3] <= SUB_BAND[1] - 20
              ok = ok and not inter(r, WM_RECT, 24)
              # nothing may straddle the two-shot divider (or sit on it while it slides)
              ok = ok and not any(0.5 < XS[n] < W - 0.5 and r[0] - 24 < XS[n] < r[2] + 24 for n in range(n0, n1))
              # a person's tag or label stays on their own side of a two-shot (defendant left, Boyd right)
              ok = ok and not (who and any(0.5 < XS[n] < W - 0.5 and ((r[0] + r[2]) / 2 < XS[n]) != (who == "defendant")
                                           for n in range(n0, n1)))
              ok = ok and not any(inter(r, hb, 28) for n in frames for _, hb, _ in hs[n])
              if kind == "brackets":
                  ok = ok and not any(inter(r, b, 24) for b in bxs.values())
              for q in placed:
                  if q["n0"] < n1 and n0 < q["n1"]:
                      ok = ok and not inter(r, q["rect"], 24)
                      if q.get("bxs"):
                          ok = ok and not any(inter(r, b, 24) for b in q["bxs"].values())
              ok = ok and not any(in_report(SRC_T[n], 0.6) for n in range(n0, n1))
              if not ok:
                  continue
              torso = np.mean([area(r, tb) for n in frames for _, _, tb in hs[n]]) / (w_ * h_) if frames else 0
              score = torso * 10 + rank * 4
              if best is None or score < best[0]:
                  best = (score, name, r)
          if best is None:
              if s0 is (s0s[-1] if isinstance(s0s, list) else s0s):
                  print("PLACEMENT FAIL (dropped):", kind, p[:2])
              continue
          placed.append({"kind": kind, "s0": s0, "dur": dur, "p": p, "rect": best[2], "slot": best[1],
                         "n0": n0, "n1": n1, "who": who, "bxs": bxs or None})
          print(f"placed {kind:8s} {str(p[1] if kind in ('tag', 'brackets') else p[0]):32s} {best[1]:12s} "
                f"{tuple(int(v) for v in best[2])} at {n0 / FPS:6.1f}s")
          break
    return placed


# ---------------- look ----------------
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIGNETTE = (1 - 0.38 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2)[..., None]
GRAIN = [np.random.default_rng(i).normal(0, 7.0, (H, W, 1)).astype(np.float32) for i in range(6)]
_lut = np.arange(256, dtype=np.float32) / 255
_lut = _lut * 0.55 + (_lut * _lut * (3 - 2 * _lut)) * 0.45
LUT = np.stack([np.clip(_lut * 1.03, 0, 1), _lut, np.clip(_lut * 0.96, 0, 1)], 1) * 255


LUT32 = LUT.astype(np.float32).reshape(1, 256, 3)            # the per-channel curve, for cv2.LUT
SAT = (1.1 * np.eye(3) - 0.1 / 3).astype(np.float32)         # lum + (a - lum) * 1.1 as one 3x3 transform
VIG3 = np.repeat(VIGNETTE, 3, 2)
GRAIN3 = [np.repeat(g, 3, 2) for g in GRAIN]


LOOK = PLAN.get("look", "natural")
# Nathan 2026-09-30 on the stolen-car render: "i dont like the filter you put i want it to look higher quality
# natural colors". "natural" (default): a neutral clean-up only - a 3% black point and a light contrast curve, +5%
# saturation, no warm tint, vignette or grain. "film" is the old graded look (plan key "look": "film").


_nl = np.clip((np.arange(256, dtype=np.float32) / 255 - 0.03) / 0.95, 0, 1)   # black point 3%, then a light,
NAT_LUT = np.clip(np.round((_nl * 0.8 + _nl * _nl * (3 - 2 * _nl) * 0.2) * 255), 0, 255).astype(np.uint8)  # neutral curve
NAT_SAT = (1.05 * np.eye(3) - 0.05 / 3).astype(np.float32)     # +5% saturation, the same on every channel (no tint)


def grade(img, n):
    if LOOK == "natural":
        a = cv2.transform(cv2.LUT(np.asarray(img.convert("RGB")), NAT_LUT).astype(np.float32), NAT_SAT)
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    a = cv2.transform(cv2.LUT(np.asarray(img.convert("RGB")), LUT32), SAT)
    cv2.multiply(a, VIG3, dst=a)
    cv2.add(a, GRAIN3[n % len(GRAIN3)], dst=a)
    np.clip(a, 0, 255, out=a)
    return Image.fromarray(a.astype(np.uint8)).convert("RGBA")


def tile(frame, who, z=1.0, s=None):
    if s is not None and z == 1.0:
        hit = tilecache.get(SRC, OFFSET, who, TILE[who], s)   # cleaned + upscaled once, see tilecache.py
        if hit is not None:
            return hit
    x, y, w, h = TILE[who]
    cw, ch = w / z, h / z
    cx, cy = x + (w - cw) / 2, y + (h - ch) * 0.4
    small = np.ascontiguousarray(np.asarray(frame)[int(cy):int(cy + ch) + 1, int(cx):int(cx + cw) + 1])
    small = cv2.fastNlMeansDenoisingColored(small, None, 3, 3, 5, 13)
    img = Image.fromarray(small).resize((W, H), Image.LANCZOS,
                                        box=(cx - int(cx), cy - int(cy), cx - int(cx) + cw, cy - int(cy) + ch))
    return img.filter(ImageFilter.UnsharpMask(1.6, 80, 3)).convert("RGBA")


def compose(frame, tr, n):
    if in_fullcam(n):                                        # the court camera fills the Zoom frame: show it whole
        # 85% crop from the top: cuts Zoom's own "zoom" logo and "187th DC" label off the bottom edge
        small = cv2.fastNlMeansDenoisingColored(np.ascontiguousarray(np.asarray(frame)[0:612, 96:1184]), None, 3, 3, 5, 13)
        return Image.fromarray(small).resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.6, 80, 3)).convert("RGBA")
    parts = layout(tr, n)
    if len(parts) == 1:
        return tile(frame, parts[0][0], parts[0][4], SRC_T[n])
    fr = Image.new("RGBA", (W, H), GROUND + (255,))
    for who, d0, d1, sx, z in parts:
        img = tile(frame, who, 1.0, SRC_T[n])
        pw = int(round(d1 - d0))
        if pw > 0:
            fr.paste(img.crop((int(sx), 0, int(sx) + pw, H)), (int(round(d0)), 0))
    xs = int(round(XS[n]))
    d = ImageDraw.Draw(fr)
    d.rectangle((xs - 4, 0, xs + 4, H), fill=GROUND + (255,))    # the divider
    return fr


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


def typed_card(s, now, start, size, bg, fg, full_w, rate=26):
    n = int(max(0.0, now - start) * rate)
    ch = size + 34
    card = Image.new("RGBA", (full_w, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, int(full_w * eo((now - start + 0.12) / 0.35)), ch), fill=bg + (242,))
    d.text((28, 14), s[:n], font=F(HEAD, size), fill=fg + (255,))
    return card


def draw_tag(fr, o, s):
    main, sub = o["p"][1], o["p"][2]
    e = inout(s, o["s0"], o["dur"], 0.3, 0.3)
    x0, y0, x1, y1 = o["rect"]
    w_, h_ = int(x1 - x0), int(y1 - y0)
    card = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, int(w_ * eo((s - o["s0"]) / 0.35)), h_), fill=GROUND + (242,))
    d.rectangle((0, 0, 9, h_), fill=ACCENT + (255,))
    d.text((30, 12), main[:int(max(0, s - o["s0"] - 0.15) * 26)], font=F(HEAD, 48), fill=INK + (255,))
    d.text((32, 68), sub, font=F(ARCH, 24, "SemiBold"), fill=MUTED + (int(255 * c((s - o["s0"] - 0.6) / 0.3)),))
    with_shadow(fr, card, (x0 - 30 * (1 - e), y0), e)


def draw_brackets(fr, o, s, tr, n):
    box = bracket_box(tr, o["who"], n)
    e = eo((s - o["s0"]) / 0.22) * (1 - c((s - (o["s0"] + o["dur"] - 0.25)) / 0.25))
    if box:
        grow = 36 * (1 - e)
        bx = (box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow)
        d = ImageDraw.Draw(fr, "RGBA")
        col = ACCENT + (int(255 * e),)
        for (x, y, sx, sy) in ((bx[0], bx[1], 1, 1), (bx[2], bx[1], -1, 1), (bx[0], bx[3], 1, -1), (bx[2], bx[3], -1, -1)):
            d.line((x, y, x + sx * 64, y), fill=col, width=8)
            d.line((x, y, x, y + sy * 64), fill=col, width=8)
    card = typed_card(o["p"][1], s, o["s0"] + 0.3, 50, ACCENT, INK, int(o["rect"][2] - o["rect"][0]))
    with_shadow(fr, card, o["rect"][:2], e)


def draw_popup(fr, o, s):
    head, l1, l2 = o["p"]
    e = inout(s, o["s0"], o["dur"], 0.35, 0.3)
    x0, y0, x1, y1 = o["rect"]
    card = Image.new("RGBA", (int(x1 - x0), int(y1 - y0)), GROUND + (240,))
    d = ImageDraw.Draw(card)
    d.rectangle((0, 0, 9, card.height), fill=ACCENT + (255,))
    d.text((36, 24), "LEGAL TERM", font=F(ARCH, 24, "Bold"), fill=ACCENT + (255,))
    hs = 64
    while F(HEAD, hs).getlength(head) > card.width - 72 and hs > 36:   # long terms shrink to fit the card
        hs -= 2
    d.text((36, 56 + (64 - hs) // 2), head[:int(max(0, s - o["s0"] - 0.2) * 24)], font=F(HEAD, hs), fill=INK + (255,))
    ta = int(255 * c((s - o["s0"] - 0.6) / 0.3))
    d.text((36, 146), l1, font=F(ARCH, 30, "Regular"), fill=INK + (ta,))
    d.text((36, 188), l2, font=F(ARCH, 30, "Regular"), fill=INK + (ta,))
    with_shadow(fr, card, (x0 - 60 * (1 - e), y0), e)


def draw_banner(fr, o, s):
    e = inout(s, o["s0"], o["dur"], 0.2, 0.3)
    x0, y0, x1, y1 = o["rect"]
    with_shadow(fr, typed_card(o["p"][0], s, o["s0"], 60, ACCENT, INK, int(x1 - x0)), (x0, y0), e)


_SUBS = {}                                                   # caption text -> (layer cropped to its box, xy)


def draw_subs(fr, s):
    for a, b, txt in subs:
        if a <= s < b:
            fnt = F(ARCH, 48, "Bold")
            if txt not in _SUBS:
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(lay).text((W / 2, SUB_Y), txt, font=fnt, fill=(0, 0, 0, 255), anchor="mm",
                                         stroke_width=6, stroke_fill=(0, 0, 0, 255))
                lay = lay.filter(ImageFilter.GaussianBlur(3))
                ImageDraw.Draw(lay).text((W / 2, SUB_Y), txt, font=fnt, fill=INK + (255,), anchor="mm",
                                         stroke_width=3, stroke_fill=(0, 0, 0, 255))
                bb = lay.getbbox()
                _SUBS[txt] = (lay.crop(bb), bb[:2])
            lay, xy = _SUBS[txt]
            fr.alpha_composite(lay, xy)
            return fnt.getbbox(txt, anchor="mm")
    return None


def render_report(fr, s, g):
    k, win, sc, pages = g
    bg = fr.convert("RGB").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.35)).convert("RGBA")
    out = Image.blend(fr, bg, k)
    fw, fh = int(win[2] - win[0]), int(win[3] - win[1])
    border = Image.new("RGBA", (fw + 12, fh + 12), INK + (255,))
    border.alpha_composite(fr.resize((fw, fh), Image.BICUBIC), (6, 6))
    with_shadow(out, border, (win[0] - 6, win[1] - 6), 1.0, strength=int(170 * k))
    for i, r in pages:
        with_shadow(out, page_at(i, s).rotate(-1.5, expand=True, resample=Image.BICUBIC), (r[0], r[1]), 1.0, strength=170)
    return out


# (the channel mark is the TTT logo bug the finish stage lays over the body at WM_RECT; the old watermark PNG and its
# never-called drawing function are gone - its D: path was hard-coded)


# ---------------- stages ----------------
if ARGS.stage == "track":
    run_track()
    sys.exit()

TR = dict(np.load(TRACK_FILE))
PLACED = resolve_overlays(TR)
if ARGS.stage == "plan":
    runs = []
    for n, w_ in enumerate(shot):
        if not runs or runs[-1][0] != w_:
            runs.append([w_, n, n])
        else:
            runs[-1][2] = n
    print(f"{DUR:.1f} s, {len(SEGS)} segments, {len(runs)} shots, two-shots: {sum(r[0] == 'both' for r in runs)}")
    for r in runs:
        print(f"  {r[0]:9s} {r[1] / FPS:6.1f}s  {(r[2] - r[1] + 1) / FPS:5.1f}s  src {SRC_T[r[1]]:.1f}")
    sys.exit()

if ARGS.stage == "video":
    r0, r1 = (0, NF) if ARGS.range is None else (int(ARGS.range[0] * FPS), min(NF, int(ARGS.range[1] * FPS)))
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{SRC_T[r0] - OFFSET:.3f}", "-i", str(SRC),
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    dec_t = SRC_T[r0] - 1 / FPS
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-threads", "4",
                            str(SCR / ARGS.out)], stdin=subprocess.PIPE)
    qc, frame = [], None
    for n in range(r0, r1):
        s = SRC_T[n]
        while dec_t < s - 0.5 / FPS or frame is None:
            raw = dec.stdout.read(SW * SH * 3)
            if len(raw) < SW * SH * 3:
                break
            frame = Image.frombytes("RGB", (SW, SH), raw)
            dec_t += 1 / FPS
        fr = grade(compose(frame, TR, n), n)
        g = report_geom(s)
        drawn = []
        heads = [hb for _, hb, _ in heads_on(TR, n)]
        if g:
            fr = render_report(fr, s, g)
            k, win, sc, pages = g
            heads = [(win[0] + h_[0] * sc, win[1] + h_[1] * sc, win[0] + h_[2] * sc, win[1] + h_[3] * sc) for h_ in heads]
            if k > 0.95:
                drawn += [("page", r) for _, r in pages]
        for o in PLACED:
            if not (o["n0"] <= n < o["n1"]) or not visible(o["who"], n):
                continue
            if o["kind"] == "brackets":                  # overlays are drawn in the layers stage; QC them here
                b = bracket_box(TR, o["who"], n)
                if b:
                    drawn.append(("brk", b))
            drawn.append((o["kind"] + ":" + str(o["p"][1] if o["kind"] in ("tag", "brackets") else o["p"][0]), o["rect"]))
        if any(a_ <= s < b_ for a_, b_, _ in subs):
            drawn.append(("subs", SUB_BAND))
        drawn.append(("wm", WM_RECT))
        if 0.5 < XS[n] < W - 0.5:
            drawn.append(("divider", (XS[n] - 4, 0, XS[n] + 4, H)))
        for i_, (nm, r) in enumerate(drawn):
            if nm not in ("page", "brk", "subs", "wm", "divider") and any(inter(r, hb) for hb in heads):
                qc.append((n, nm, "covers a head"))
            for nm2, r2 in drawn[i_ + 1:]:
                if nm == nm2 == "page" or "divider" in (nm, nm2) and ({"subs", "brk", "wm"} & {nm, nm2}) \
                        or "subs" in (nm, nm2) and ({"page", "brk"} & {nm, nm2}):
                    # subtitles span the frame; brackets live inside a panel; the divider sweeps past the mark for a frame
                    continue
                if inter(r, r2):
                    qc.append((n, nm + " x " + nm2, "overlap"))
            if nm not in ("page", "subs", "brk", "wm", "divider") and (r[0] < SAFE - 1 or r[1] < SAFE - 1 or r[2] > W - SAFE + 1):
                qc.append((n, nm, "outside safe area"))
        enc.stdin.write(fr.convert("RGB").tobytes())
    enc.stdin.close()
    rc = enc.wait()
    dec.kill()
    if rc:                                                   # a part that failed to encode must not pass as rendered
        sys.exit(f"video: the encoder for {ARGS.out} exited {rc}")
    json.dump(qc, open(SCR / (ARGS.out + ".qc.json"), "w"))
    print("video", ARGS.out, r0, r1, "qc issues:", len(qc))
    sys.exit()


# ---------------- layers: one transparent clip per overlay ----------------
if ARGS.stage == "layers":
    for i, o in enumerate(PLACED):
        if ARGS.parts and str(i) not in ARGS.parts:
            continue
        enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-c:v", "qtrle", str(SCR / f"layer_{i}.mov")], stdin=subprocess.PIPE)
        for n in range(o["n0"], o["n1"]):
            fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            if visible(o["who"], n):
                s = SRC_T[n]
                {"tag": lambda: draw_tag(fr, o, s), "brackets": lambda: draw_brackets(fr, o, s, TR, n),
                 "popup": lambda: draw_popup(fr, o, s), "banner": lambda: draw_banner(fr, o, s)}[o["kind"]]()
            enc.stdin.write(fr.tobytes())
        enc.stdin.close()
        if enc.wait():
            sys.exit(f"layers: the encoder for layer_{i}.mov exited {enc.returncode}")
        print("layer", i, o["kind"], f"{o['n0'] / FPS:.2f}-{o['n1'] / FPS:.2f}s")
    if ARGS.parts:                                           # a partial re-make keeps the full list (and its stamp)
        print("layers: only", ARGS.parts, "re-made; layers.json not rewritten")
        sys.exit()
    # stamped with the plan + words it was made from: finish refuses layers from another version of the plan
    json.dump({"plan_sha256": plan_stamp(), "plan": str(Path(ARGS.plan).resolve()),
               "layers": [{"i": i, "t0": o["n0"] / FPS} for i, o in enumerate(PLACED)]},
              open(SCR / "layers.json", "w"), indent=1)
    sys.exit()


def ass_time(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_ass(path):
    """Captions as a subtitle layer (Archivo Bold, ink on a dark outline, the same place as before)."""
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
            "MarginL, MarginR, MarginV, Encoding\n"
            "Style: Cap,Archivo,50,&H00E3EEF2,&H00E3EEF2,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,3.2,2.5,2,120,120,76,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    lines = []
    for a_, b_, txt in subs:
        if b_ <= E0 or a_ >= E1:
            continue
        oa, ob = out_of(max(a_, E0)), out_of(min(b_, E1))
        if ob - oa < 0.05:
            continue
        lines.append(f"Dialogue: 0,{ass_time(oa)},{ass_time(ob)},Cap,,0,0,0,,{txt}")
    open(path, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")
    return len(lines)


if ARGS.stage == "captions":
    print("caption lines:", write_ass(SCR / "body.ass"))
    sys.exit()


# ---------------- finish ----------------
def load(path, ss=None, to=None):
    """Mono float audio at SR; a decode failure or an empty result stops the finish (never a silent gap)."""
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"] if ss is not None else []) + \
          ["-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    x = np.frombuffer(r.stdout, np.float32).copy()
    if r.returncode or not x.size:
        sys.exit(f"finish: no audio from {path} ({ss}-{to}): rc {r.returncode} {r.stderr.decode(errors='replace')[-300:]}")
    return x


def lufs(x):
    """Integrated loudness (EBU R128, ffmpeg ebur128) of mono float audio at SR."""
    tmp = SCR / "_lufs.f32"
    x.astype(np.float32).tofile(tmp)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(tmp),
                        "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    tmp.unlink()
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr or "")
    if r.returncode or not m:
        sys.exit(f"finish: could not measure loudness (rc {r.returncode})")
    return float(m[-1])


sys.path.insert(0, str(ROOT / "src"))
from boydclips.house import brand_assets  # noqa: E402

try:                                         # the sting, the TTT logo and the sound effects must all be there
    BRAND = brand_assets()
except Exception as exc:  # noqa: BLE001 - any reason the brand is missing stops the render, named
    sys.exit(f"finish: {type(exc).__name__}: {exc}")
STING = BRAND["sting"]
if not ARGS.parts:
    sys.exit("finish: no --parts given (run_chunks passes the rendered parts)")
if not (SCR / "casefile_intro.mp4").is_file():
    sys.exit(f"finish: {SCR / 'casefile_intro.mp4'} is missing - run tools/house_intro.py first")
try:
    LAY_REC = json.load(open(SCR / "layers.json"))
except (OSError, ValueError):
    sys.exit(f"finish: {SCR / 'layers.json'} is missing - run `house_longform.py layers --plan ...` first")
if not isinstance(LAY_REC, dict) or LAY_REC.get("plan_sha256") != plan_stamp():
    sys.exit(f"finish: {SCR / 'layers.json'} was made from another version of the plan (or before layers were "
             "stamped) - re-run `house_longform.py layers --plan ...` (boyd house DIR --stage render does)")
LAY = LAY_REC["layers"]
qc = []
for p in ARGS.parts:
    qc += [q for q in json.load(open(SCR / (p + ".qc.json"))) if q[1] not in ("wm x divider", "divider x wm")]
print("QC issues across all parts:", len(qc))
for q in qc[:30]:
    print("  frame", q[0], f"({q[0] / FPS:.1f}s)", q[1], "-", q[2])
# the parts go straight into the overlay encode through the concat demuxer (a stream-copied base_video.mp4 of them
# cost 9.1 GB on the jumpsuit case and bought nothing)
open(SCR / "full_parts.txt", "w").write("".join(f"file '{SCR / p}'\n" for p in ARGS.parts))
write_ass(SCR / "body.ass")
(SCR / "fonts").mkdir(exist_ok=True)
shutil.copy(ARCH, SCR / "fonts" / "Archivo-Var.ttf")
cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", "full_parts.txt"]
for L_ in LAY:
    cmd += ["-itsoffset", f"{L_['t0']:.3f}", "-i", f"layer_{L_['i']}.mov"]
chain, cur = [], "0:v"
for k, L_ in enumerate(LAY):
    chain.append(f"[{cur}][{k + 1}:v]overlay=eof_action=pass[o{k}]")
    cur = f"o{k}"
chain.append(f"[{cur}]subtitles=body.ass:fontsdir=fonts[vout]")
cmd += ["-filter_complex", ";".join(chain), "-map", "[vout]", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
        "-pix_fmt", "yuv420p", "full_video.mp4"]
subprocess.run(cmd, check=True, cwd=str(SCR))

parts_ = []
for a_, b_ in SEGS:
    x = load(SRC, a_ - OFFSET, b_ - OFFSET)[: int(round((b_ - a_) * FPS)) * SR // FPS]
    f = int(SR * 0.025)
    x[:f] *= np.linspace(0, 1, f)
    x[-f:] *= np.linspace(1, 0, f)
    parts_.append(x)
np.concatenate(parts_ + [np.zeros(SR * 3, np.float32)]).tofile(SCR / "full_speech.f32")
mix = np.frombuffer(subprocess.run(
    ["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(SCR / "full_speech.f32"),
     "-af", "dynaudnorm=f=200:g=5:p=0.9:m=8,loudnorm=I=-14:TP=-2", "-ar", str(SR), "-f", "f32le", "-"],
    capture_output=True, check=True).stdout, np.float32).copy()
if mix.size < int(SR * DUR):
    sys.exit(f"finish: the speech mix is {mix.size / SR:.1f} s, the body {DUR:.1f} s")


def add(x, at, vol):
    vol *= SFX_GAIN
    x = x / (np.abs(x).max() + 1e-6)
    i = int(at * SR)
    if 0 <= i < len(mix):
        mix[i:i + len(x)] += x[: len(mix) - i] * vol


def soft(x, cut_hz=7000.0):
    """Round off an effect's top end (one-pole low-pass) and give it a 4 ms fade-in. Nathan 2026-09-30: "the sounds
    are also a little loud i feel like they could be more refined"."""
    a = float(np.exp(-2 * np.pi * cut_hz / SR))
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    f = min(len(y), int(SR * 0.004))
    y[:f] *= np.linspace(0, 1, f)
    return y


V2 = {k: soft(load(BRAND["sfx"] / f"{k}.mp3")) for k in ("shutter_1", "sfx_whoosh", "sfx_boom", "sfx_key", "sfx_paper")}
SFX_GAIN = 0.65                                             # every body effect ~3.7 dB under the 2026-09-29 levels


def ticks(at, text, rate=26, vol=0.035):
    for i in range(0, len(text), 2):
        if text[i] != " ":
            add(V2["sfx_key"], at + i / rate, vol)


for g in GROUPS:
    for j_, i in enumerate(g):
        add(V2["sfx_paper"], out_of(REPORT[i][0] - 0.35), 0.10)
    add(V2["sfx_whoosh"], out_of(REPORT[g[-1]][1] + 0.1), 0.06)
for n in range(1, NF):                                      # a breath of air as the two-shot slides
    if shot[n] != shot[n - 1] and "both" in (shot[n], shot[n - 1]):
        add(V2["sfx_whoosh"], n / FPS, 0.03)
for o in PLACED:
    at = o["n0"] / FPS
    if o["kind"] == "tag":
        ticks(at + 0.15, o["p"][1])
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
# the whole body mix (speech + effects) to -14 LUFS by one measured gain: single-pass loudnorm on the speech alone
# left the jumpsuit mix at -14.7, and the limiter's auto-level then lifted the body to -12.5/-13.2 LUFS (2026-09-30;
# the approved nurse render measured -14.2)
body_lufs = lufs(mix[: int(SR * DUR)])
mix *= np.float32(10 ** ((-14.0 - body_lufs) / 20))
print(f"body mix {body_lufs:.1f} LUFS -> -14.0 (gain {-14.0 - body_lufs:+.1f} dB)")
mix[: int(SR * DUR)].astype(np.float32).tofile(SCR / "full.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCR / "full_video.mp4"), "-f", "f32le", "-ar", str(SR),
                # level=disabled: alimiter's default auto-level added +1.5 dB of makeup gain after the -14 LUFS mix
                # (the jumpsuit body measured -12.5 LUFS out of a -14.0 mix, 2026-09-30)
                "-ac", "1", "-i", str(SCR / "full.f32"), "-af", "alimiter=limit=0.84:level=disabled",
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "384k", "-ac", "2", "-shortest", str(SCR / "full_body.mp4")], check=True)

# channel mark (Nathan: "a tasteful translucent logo ... in the corner ... look offical"): the TTT logo, top right
# (YouTube's controls own the bottom right), 55% with a soft shadow so it reads on the bright courtroom walls
LOGO = BRAND["logo"]
lg = Image.open(LOGO).convert("RGBA")
LW = 150
lg = lg.resize((LW, int(lg.height * LW / lg.width)), Image.LANCZOS)
pad = 16
bug = Image.new("RGBA", (lg.width + 2 * pad, lg.height + 2 * pad), (0, 0, 0, 0))
sh = Image.new("RGBA", lg.size, (0, 0, 0, 0))
sh.putalpha(lg.split()[-1].point(lambda v: int(v * 0.6)))
bug.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), (pad + 2, pad + 3))
bug.alpha_composite(lg, (pad, pad))
bug.putalpha(bug.split()[-1].point(lambda v: int(v * 0.55)))
bug.save(SCR / "ttt_bug.png")
BX, BY = WM_RECT[2] - lg.width - pad, WM_RECT[1] - pad

# outro (Nathan: "a fade in ttt outro but maybe not the gavel"): the logo fades up on the brand ground, silent
# outro: first the question (Nathan: "an outro asking if you would agree wit da judge"), then the logo fades up
Q_S, OUT_S = 3.4, 6.6
big = Image.open(LOGO).convert("RGBA")
big = big.resize((760, int(big.height * 760 / big.width)), Image.LANCZOS)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30",
                        "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(OUT_S),
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", str(SCR / "outro.mp4")],
                       stdin=subprocess.PIPE)
QF, SF = F(HEAD, 104), F(ARCH, 40, "SemiBold")
q1, q2 = "DO YOU AGREE WITH", "JUDGE BOYD?"
for k in range(int(OUT_S * 30)):
    t = k / 30
    fr = Image.new("RGBA", (W, H), GROUND + (255,))
    if t < Q_S:                                              # the question types on over a red rule, then clears
        qa = eo((t - 0.15) / 0.35) * (1 - c((t - (Q_S - 0.35)) / 0.35))
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        n1 = int(max(0, t - 0.2) * 34)
        n2 = int(max(0, t - 0.2 - len(q1) / 34) * 34)
        d.text((W / 2, H / 2 - 110), q1[:n1], font=QF, fill=INK + (255,), anchor="mm")
        d.text((W / 2, H / 2 + 5), q2[:n2], font=QF, fill=ACCENT + (255,), anchor="mm")
        rw = 520 * eo((t - 1.0) / 0.4)
        d.rectangle((W / 2 - rw / 2, H / 2 + 80, W / 2 + rw / 2, H / 2 + 86), fill=ACCENT + (255,))
        d.text((W / 2, H / 2 + 140), "Tell us in the comments.", font=SF,
               fill=MUTED + (int(255 * c((t - 1.3) / 0.4)),), anchor="mm")
        lay.putalpha(lay.split()[-1].point(lambda v: int(v * qa)))
        fr.alpha_composite(lay)
    else:
        tl = t - Q_S
        a = eio((tl - 0.15) / 0.9) * (1 - c((tl - (OUT_S - Q_S - 0.7)) / 0.7))
        lay = big.copy()
        lay.putalpha(lay.split()[-1].point(lambda v: int(v * a)))
        z = 0.96 + 0.04 * eo(tl / (OUT_S - Q_S))
        lay = lay.resize((int(lay.width * z), int(lay.height * z)), Image.LANCZOS)
        fr.alpha_composite(lay, ((W - lay.width) // 2, (H - lay.height) // 2))
    enc.stdin.write(fr.convert("RGB").tobytes())
enc.stdin.close()
if enc.wait():
    sys.exit(f"finish: the outro encoder exited {enc.returncode}")
BODY_END = DUR - 0.5
# the case-file intro to the body's level by one measured gain (a single-pass loudnorm left it 1.5-2.5 LU quieter
# than the body on both builds, so the level jumped when the hearing started)
def intro_out_lufs(gain):
    """Loudness of the intro's audio exactly as the final chain plays it (tempo, gain, limiter)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(SCR / "casefile_intro.mp4"), "-vn", "-af",
                        f"atempo=1.07,volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled,ebur128", "-f", "null",
                        "-"], capture_output=True, text=True, errors="replace")
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr or "")
    if r.returncode or not m:
        sys.exit(f"finish: could not measure the intro's loudness (rc {r.returncode})")
    return float(m[-1])


intro_gain0 = intro_gain = -14.0 - lufs(load(SCR / "casefile_intro.mp4"))
for _ in range(2):                         # the limiter eats part of a big gain (music + booms): measure the output
    intro_gain += -14.0 - intro_out_lufs(intro_gain)
# ... but never more than 2 dB past the plain gain: past that the limiter only flattens the booms (jumpsuit: +5.7 dB
# measured -16.1, +7.7 about -14.8, +9.0 reached -14.0 by limiting the effects ~9 dB)
intro_gain = min(intro_gain, intro_gain0 + 2.0)
print(f"intro gain {intro_gain:+.1f} dB -> {intro_out_lufs(intro_gain):.1f} LUFS (body -14.0)")

# cold open (from the finished body) -> sting -> case-file intro -> body -> outro
c0, c1 = out_of(COLD[0]), out_of(COLD[1])
subprocess.run(["ffmpeg", "-loglevel", "error", "-y",
                "-ss", f"{c0:.3f}", "-to", f"{c1:.3f}", "-i", str(SCR / "full_body.mp4"),
                "-i", str(STING), "-i", str(SCR / "full_body.mp4"), "-i", str(SCR / "casefile_intro.mp4"),
                "-i", str(SCR / "outro.mp4"), "-i", str(SCR / "ttt_bug.png"),
                "-filter_complex",
                "[0:v]fps=30,format=yuv420p,setsar=1,fade=t=out:st=%.3f:d=0.25[v0];"
                "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,afade=t=out:st=%.3f:d=0.25[a0];"
                "[1:v]scale=1920:1080,fps=30,format=yuv420p,setsar=1[v1];"
                "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
                "[2:v][5:v]overlay=%d:%d,fade=t=out:st=%.3f:d=0.5:color=0x15181D,fps=30,format=yuv420p,setsar=1[v2];"
                "[2:a]afade=t=out:st=%.3f:d=0.5,aformat=sample_rates=48000:channel_layouts=stereo[a2];"
                "[4:v]fps=30,format=yuv420p,setsar=1[v4];[4:a]aformat=sample_rates=48000:channel_layouts=stereo[a4];"
                "[3:v]setpts=PTS/1.07,fps=30,format=yuv420p,setsar=1[v3];"          # Nathan: "speed up the motion video a tad"
                "[3:a]atempo=1.07,volume=%.2fdB,alimiter=limit=0.84:level=disabled,aresample=48000,"
                "aformat=sample_rates=48000:channel_layouts=stereo[a3];"
                "[v0][a0][v1][a1][v3][a3][v2][a2][v4][a4]concat=n=5:v=1:a=1[v][a]"
                % (c1 - c0 - 0.25, c1 - c0 - 0.25, BX, BY, BODY_END, BODY_END, intro_gain),
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-c:a", "aac",
                "-b:a", "384k", str(SCR / ARGS.out)], check=True)
print("done", SCR / ARGS.out, f"cold open {c1 - c0:.1f}s + sting + intro + body {DUR:.1f}s")
