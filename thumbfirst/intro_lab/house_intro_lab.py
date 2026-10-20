"""LAB COPY of tools/house_intro.py (2026-10-12): the same case-file intro, rendered so the opening flows.

Nathan 2026-10-12: *"i want the tts and motions and intro to just always flow better"*. Diagnosis:
D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow/DIAGNOSIS.md. This copy changes only what that diagnosis measured;
the drawing of each piece (date stamp, freeze tag, evidence desk, card) is the production code. Production files are
not touched. Everything is driven by the plan's intro "flow" block; a plan without it is refused here (this is a lab).

What is different from tools/house_intro.py:
1. The narration is the EXISTING take (vo_intro.mp3), never regenerated (no ElevenLabs call exists in this file).
   It is time-stretched to flow.tempo FIRST (atempo, as the finish used to do afterwards), cut into its sentences at
   the take's own silences, and laid back down with flow.pauses between them (varied by meaning instead of the take's
   near-uniform 0.5 s). Word times come from vo_words.json mapped through the same stretch and placement.
2. The intro is rendered at its playback speed: 30 fps over the real length, played 1:1 by the finish. No
   setpts/fps decimation, so no dropped-frame judder, and the live footage runs in real time.
3. The narrator starts flow.vo_lead after the first frame (was 1.6 s); the intro ends flow.tail after the last word
   (was 1.4 s + a fade to black).
4. Held pictures keep moving: the freeze and the card get a slow continuous push (flow.push) after they land.
5. A "handoff" scene may follow the card: the card lifts off (text fades, blur and darkness ease away) into live
   footage of the defendant tile that runs in real time and ends one frame before the body's first frame, through the
   body's own tile pipeline (tile cache + highlight roll-off + grade), so the cut into the hearing is continuous.
6. Sound: the audio is written with a pre-roll (the bed fades in under the sting) and a post-roll (the bed's tail
   decays under the hearing's first second). The 20 s bed is extended by one crossfaded replay of its middle so its
   own ending lands just after the last word instead of running out under the narration. The card boom is quieter.

Outputs in the plan's folder: intro_video.mp4 (picture), intro_ext.f32 (mono 48 kHz, from -pre_roll to
DUR + post_roll), intro_ext.json (timing record), casefile_intro.mp4 (picture + the intro-span audio, for review).

  python thumbfirst/intro_lab/house_intro_lab.py --plan "D:/.../lab/mother/EDIT_PLAN.json"
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path as _P

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

_ap = argparse.ArgumentParser()
_ap.add_argument("--plan", required=True)
_A = _ap.parse_args()
_PLAN_PATH = _P(_A.plan).resolve()
PLAN = json.load(open(_PLAN_PATH, encoding="utf-8"))
IN = PLAN["intro"]
FLOW = IN.get("flow")
if not FLOW:
    sys.exit("house_intro_lab: the plan's intro has no 'flow' block (use tools/house_intro.py for old plans)")
REPO = _P(__file__).resolve().parents[2]
os.chdir(_PLAN_PATH.parent)
sys.path.insert(0, str(_P(__file__).resolve().parent))
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "research" / "longform_style"))
from boydclips.house import brand_assets  # noqa: E402
from boydclips import highlights as _hl, zoom_label as _zl  # noqa: E402
from house_trim import soft  # noqa: E402
import tilecache  # noqa: E402
from intro_scenes_lab import problems as scene_problems, scenes_of  # noqa: E402

SFX = brand_assets()["sfx"]
W, H, FPS, SR = 1920, 1080, 30, 48000
TEMPO = float(FLOW["tempo"])
VO0 = float(FLOW["vo_lead"])
TAIL = float(FLOW["tail"])
PRE, POST = float(FLOW["pre_roll"]), float(FLOW["post_roll"])
PUSH = float(FLOW.get("push", 0.0))
SRC = str(REPO / PLAN["source"])
OFF = float(PLAN["offset"])
TILE = tuple(PLAN["tiles"]["defendant"])

_bad = scene_problems(scenes_of(IN), PLAN.get("span"),
                      {"defendant": PLAN.get("defendant_off") or [], "boyd": PLAN.get("boyd_off") or []})
if _bad:
    sys.exit("house_intro_lab: the intro scenes cannot be played: " + "; ".join(_bad))
CARD = list(IN["card"])


def pcm(path, *af):
    """Mono float32 at SR (optionally through an ffmpeg audio filter); a decode failure stops the render."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(path)] + (["-af", ",".join(af)] if af else []) + \
          ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode or not r.stdout:
        sys.exit(f"house_intro_lab: no audio from {path} (rc {r.returncode})")
    return np.frombuffer(r.stdout, np.float32).copy()


# ============================ the narration, re-timed ============================
if not _P("vo_intro.mp3").is_file():
    sys.exit("house_intro_lab: vo_intro.mp3 is missing - this lab never generates narration")
take = pcm("vo_intro.mp3", f"atempo={TEMPO}")             # the take at the speed it will play
hop = SR // 100
lvl = np.array([20 * np.log10(np.sqrt(np.mean(take[i:i + hop] ** 2)) + 1e-9) for i in range(0, len(take) - hop, hop)])
loud = lvl > -45.0
# sentence chunks: speech runs split only at silences of 0.3 s or more (a comma pause is ~0.17 s at 1.12x)
runs, s0, last = [], None, None
for i, on in enumerate(loud):
    if on:
        if s0 is None:
            s0 = i
        elif last is not None and i - last > 30:
            runs.append((s0, last + 1))
            s0 = i
        last = i
if s0 is not None:
    runs.append((s0, last + 1))
CHUNKS = [(a / 100, b / 100) for a, b in runs]           # (speech onset, speech offset) in the stretched take
pauses = list(FLOW["pauses"])
if len(CHUNKS) != len(pauses) + 1:
    sys.exit(f"house_intro_lab: the take has {len(CHUNKS)} sentences at this tempo, flow.pauses has {len(pauses)} gaps")
PLACE = []                                                 # intro time of each chunk's onset
t_ = VO0
for k, (a, b) in enumerate(CHUNKS):
    PLACE.append(t_)
    t_ += (b - a) + (pauses[k] if k < len(pauses) else 0.0)
LAST_WORD_END = PLACE[-1] + (CHUNKS[-1][1] - CHUNKS[-1][0])
DUR = round(LAST_WORD_END + TAIL, 3)
NF = int(round(DUR * FPS))
DUR = NF / FPS
PAD_A, PAD_B = 0.03, 0.08                                  # keep the breath into and the decay out of each sentence
if VO0 - PAD_A < -PRE:
    sys.exit(f"house_intro_lab: flow.vo_lead {VO0} starts the narration before the audio pre-roll ({-PRE})")
# the narration on the intro's extended audio timeline (index 0 = intro t -PRE): with a negative vo_lead the narrator
# starts under the sting, before the intro's first frame (a J-cut)
narr = np.zeros(int(SR * (PRE + DUR + POST)), np.float32)
for (a, b), p in zip(CHUNKS, PLACE):
    ia, ib = int((a - PAD_A) * SR), int((b + PAD_B) * SR)
    seg = take[max(0, ia):ib].copy()
    f = int(0.01 * SR)
    seg[:f] *= np.linspace(0, 1, f)
    seg[-f:] *= np.linspace(1, 0, f)
    j = int(round((p - PAD_A + PRE) * SR))
    narr[j:j + len(seg)] += seg[: len(narr) - j]


def map_word(s_raw, e_raw):
    """A word's (start, end) in the raw take -> intro time, through the tempo and the sentence placement. The word
    belongs to the sentence it overlaps most (whisper often starts a sentence's first word inside the pause before
    it, so a start before the sentence's measured onset is clamped to the onset)."""
    s, e = s_raw / TEMPO, e_raw / TEMPO

    def score(ch):
        a, b = ch
        ov = min(e, b) - max(s, a)
        return ov if ov > 0 else -min(abs(s - b), abs(e - a))
    k = max(range(len(CHUNKS)), key=lambda i: score(CHUNKS[i]))
    a, b = CHUNKS[k]
    return PLACE[k] + max(0.0, s - a), PLACE[k] + min(b - a, max(0.0, e - a))


WD = [(x[0], *(round(v, 3) for v in map_word(x[1], x[2]))) for x in json.load(open("vo_words.json"))]

# ============================ the scenes ============================
w = {}
_NUMW = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen twenty".split()
for x in WD:
    _k = x[0].lower().strip(".,")
    w.setdefault(_k, x[1])
    if _k.isdigit() and int(_k) < len(_NUMW):
        w.setdefault(_NUMW[int(_k)], x[1])
SCENES = scenes_of(IN)
_LEAD = {"freeze": -0.2, "paper": -0.3, "replay": -0.15, "handoff": -0.35}


def _start(sc_):
    if not sc_["at"]:
        return 0.0
    k_ = sc_["at"].lower().strip(".,")
    if k_ not in w:
        sys.exit(f"house_intro_lab: the {sc_['kind']} scene's word {sc_['at']!r} is not in the narration")
    return w[k_] + _LEAD.get(sc_["kind"], 0.0)


STARTS = [_start(x) for x in SCENES]
for _i in range(1, len(STARTS)):
    STARTS[_i] = max(STARTS[_i], STARTS[_i - 1] + (0.35 if SCENES[_i]["kind"] == "desk" else 0.05))
EFF = [st - 0.3 if x["kind"] == "desk" else st for x, st in zip(SCENES, STARTS)]
T = {x["kind"]: st for x, st in zip(SCENES, STARTS) if x["kind"] in ("freeze", "desk", "paper", "card", "handoff")}


def _end_of(i):
    """Where scene i hands over the picture (the next non-paper scene's takeover, or the intro's end)."""
    nxt = [e for x, e in zip(SCENES[i + 1:], EFF[i + 1:]) if x["kind"] != "paper"]
    return nxt[0] if nxt else DUR


# ============================ live footage: the body's own tile look ============================
_pic = json.load(open("PICTURE.json", encoding="utf-8"))
_h = _pic["highlights"].get("defendant") or {}
_HL_LUT = (_hl.luts(_h["knee"], _h["ceiling"], _h["warm"]).T.reshape(256, 1, 3).copy() if _h.get("filter") else None)
_ZL_BOXES = _zl.boxes_of(_pic["zoom_labels"])
_nl = np.clip((np.arange(256, dtype=np.float32) / 255 - 0.03) / 0.95, 0, 1)
NAT_LUT = np.clip(np.round((_nl * 0.8 + _nl * _nl * (3 - 2 * _nl) * 0.2) * 255), 0, 255).astype(np.uint8)
NAT_SAT = (1.05 * np.eye(3) - 0.05 / 3).astype(np.float32)
_TC = {}


def tile_frame(k):
    """Source frame k's defendant tile exactly as the body shows it (house_longform tile() + fix_tile() + grade())."""
    if k in _TC:
        return _TC[k]
    img = tilecache.get(SRC, OFF, "defendant", TILE, OFF + k / FPS)
    if img is None:
        sys.exit(f"house_intro_lab: source frame {k} ({OFF + k / FPS:.2f} s) is not in the tile cache")
    a = np.asarray(img.convert("RGB"))
    if _HL_LUT is not None:
        a = cv2.LUT(a, _HL_LUT)
    a = _zl.hide_mapped(a, _ZL_BOXES, TILE)
    a = cv2.transform(cv2.LUT(np.ascontiguousarray(a), NAT_LUT).astype(np.float32), NAT_SAT)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if len(_TC) > 8:
        _TC.clear()
    _TC[k] = out
    return out


K_BG0 = int(round((float(IN["bg_span"][0]) - OFF) * FPS))          # the opening scenes' clock (the planner's bg_span)
K_BODY0 = int(round((float(FLOW["body_src0"]) - OFF) * FPS))        # the hearing's first frame
_bf = _PLAN_PATH.parent / "body_f0.png"
if _bf.is_file():                                                   # pin it to the rendered body's first frame
    _ref = np.asarray(Image.open(_bf).convert("RGB")).astype(np.float32)[:900]
    _err = {k: float(np.mean(np.abs(np.asarray(tile_frame(k)).astype(np.float32)[:900] - _ref)))
            for k in range(K_BODY0 - 3, K_BODY0 + 4)}
    K_BODY0 = min(_err, key=_err.get)
    print(f"hand-off: body frame 0 = source frame {K_BODY0} ({OFF + K_BODY0 / FPS:.3f} s), "
          f"mean abs {_err[K_BODY0]:.2f} (next best {sorted(_err.values())[1]:.2f})")
K_HO0 = K_BODY0 - NF                                                # intro frame n on the hand-off clock: K_HO0 + n


def bg_live(n):
    return tile_frame(K_BG0 + n)


def ho_live(n):
    return tile_frame(K_HO0 + n)


# the freeze frame and its face (production finds it in the frame that actually freezes)
FACE = (960, 400)
if "freeze" in T:
    from identity import faces_in
    n_fz = int(round(T["freeze"] * FPS))
    _bgr = cv2.cvtColor(np.asarray(bg_live(n_fz)), cv2.COLOR_RGB2BGR)
    _lim = PLAN.get("face_x_limits", {}).get("defendant", [0, 1920])
    _fs = [f_ for f_ in faces_in(_bgr, 0.5) if _lim[0] <= f_[0] + f_[2] / 2 <= _lim[1]]
    if _fs:
        _fx = max(_fs, key=lambda f_: f_[2] * f_[3])
    else:
        _tr = np.load(_P("track.npz"))["defendant"]
        _k = int(round((IN["bg_span"][0] + T["freeze"] - PLAN["span"][0]) * 30))
        _fx = tuple(float(v) for v in _tr[min(max(_k, 0), len(_tr) - 1)])
    FACE = (int(_fx[0] + _fx[2] / 2), int(_fx[1] + _fx[3] / 2))

_after_desk = [st for x, st in zip(SCENES, EFF) if x["kind"] not in ("desk", "paper") and "desk" in T and st > T["desk"]]
DESK_END = min(_after_desk) if _after_desk else DUR
_STOP = set("the a an and or of to in on for with was is are be he she his her they it that this at as by from not "
            "but so if what when where who how did does do you your their there has have had just up".split())
_NUM = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), map(str, range(13))))


def _content(s):
    out = set()
    for t in re.sub(r"[^a-z0-9 ]", " ", str(s).lower()).split():
        t = _NUM.get(t, t)
        if t not in _STOP and (len(t) >= 3 or t.isdigit()):
            out.add(t.rstrip("s") if len(t) > 4 else t)
    return out


def said_at(text, after, before):
    want = _content(text)
    for word, a, _ in WD:
        if after <= a < before and _content(word) & want:
            return a
    return None


def _line(keys, lines):
    return " ".join(t for k, t in lines if k in keys)


if "desk" in T:
    T["circle"] = said_at(_line({IN["circle"]}, IN["file_lines"]), T["desk"] - 0.2, DESK_END) or T["desk"] + 0.35
_pl = IN.get("paper_lines", [])
if "paper" in T:
    _h1 = said_at(_line({"z1", "z2"}, _pl), T["paper"] + 0.6, DESK_END)
    T["hl1"] = _h1 if _h1 is not None else T["paper"] + 1.0
    if any(k == "c1" for k, _ in _pl):
        _h2 = said_at(_line({"c1", "c2"}, _pl), T["hl1"] + 0.5, DESK_END)
        T["hl2"] = _h2 if _h2 is not None else T["hl1"] + 1.2

# ============================ drawing (production code unless marked LAB) ============================
ROOT = str(REPO).replace("\\", "/") + "/"
ANTON = ROOT + "assets/fonts/Anton-Regular.ttf"
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIALB, ARIAL = "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"
HAND = "C:/Windows/Fonts/segoeprb.ttf"
RED, YEL = (220, 30, 30), (255, 226, 60)
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


def c(x):
    return max(0.0, min(1.0, x))


def eo(x):
    return 1 - (1 - c(x)) ** 3


def eio(x):
    x = c(x)
    return 3 * x * x - 2 * x * x * x


def eob(x):
    x = c(x)
    return 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2


DW, DH = 3400, 1900
rng = np.random.default_rng(11)
yy, xx = np.mgrid[0:DH, 0:DW].astype(np.float32)
noise = np.array(Image.fromarray(rng.integers(0, 255, (DH // 8, DW // 8), dtype=np.uint8)).resize((DW, DH), Image.BICUBIC)).astype(np.float32) / 255
plank = (yy // 300).astype(np.int32)
wob = np.sin(xx / 900 + plank * 1.7) * 18 + noise * 30
grain = 0.5 + 0.5 * np.sin((yy + wob) / 3.2 + plank * 2.1)
grain = grain ** 3
tone = 0.75 + 0.25 * np.sin(plank * 2.3)[..., None]
wood = np.stack([0.36 + 0.12 * grain, 0.21 + 0.07 * grain, 0.12 + 0.04 * grain], -1) * tone
seam = (np.abs((yy % 300) - 0) < 3)[..., None]
wood = np.where(seam, wood * 0.35, wood)
lamp = np.exp(-(((xx - DW * 0.30) / (DW * 0.55)) ** 2 + ((yy - DH * 0.25) / (DH * 0.75)) ** 2))[..., None]
wood = wood * (0.35 + 0.95 * lamp) * np.array([1.0, 0.93, 0.8])
DESK = Image.fromarray((np.clip(wood, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
del yy, xx, noise, plank, wob, grain, tone, wood, seam, lamp


def shadowed(canvas, img, xy, rot, depth=26):
    sh = Image.new("RGBA", (img.width + 80, img.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((40, 40, img.width + 40, img.height + 40), fill=(0, 0, 0, 170))
    sh = sh.filter(ImageFilter.GaussianBlur(22)).rotate(rot, expand=True, resample=Image.BICUBIC)
    canvas.alpha_composite(sh, (xy[0] + depth - 40, xy[1] + depth - 30))
    canvas.alpha_composite(img.rotate(rot, expand=True, resample=Image.BICUBIC), xy)


def print_photo(src, wd, caption):
    ph = Image.open(src).convert("RGB")
    ph = ph.resize((wd, int(wd * ph.height / ph.width)))
    ph = ImageEnhance.Color(ph).enhance(0.8)
    fr = Image.new("RGBA", (wd + 40, ph.height + 110), (248, 247, 243, 255))
    fr.paste(ph, (20, 20))
    ImageDraw.Draw(fr).text((24, ph.height + 36), caption, font=F(HAND, 34), fill=(40, 40, 60))
    return fr


def paper(wd, ht, lines, title, tint=(246, 243, 235), hl=None, circle=None):
    hl = hl or {}
    p = Image.new("RGBA", (wd, ht), tint + (255,))
    d = ImageDraw.Draw(p)
    for i in range(0, ht, 6):
        d.line((0, i, wd, i), fill=(tint[0] - 4, tint[1] - 4, tint[2] - 6, 255))
    y = 50
    d.text((50, y), title, font=F(MONOB, 36), fill=(20, 20, 20))
    y += 72
    d.line((50, y - 18, wd - 50, y - 18), fill=(40, 40, 40), width=3)
    boxes = {}
    for key, txt in lines:
        if key:
            boxes[key] = (46, y - 6, 50 + F(MONO, 32).getlength(txt) + 6, y + 42)
            k = hl.get(key, 0)
            if k > 0:
                x0, y0, x1, y1 = boxes[key]
                d.rectangle((x0, y0, x0 + (x1 - x0) * k, y1), fill=YEL)
        d.text((50, y), txt, font=F(MONO, 32), fill=(30, 30, 30))
        y += 54
    if circle and circle[1] > 0:
        x0, y0, x1, y1 = boxes[circle[0]]
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 48, 54 / 2 + 8
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), -90, -90 + 360 * circle[1], fill=RED, width=10)
    return p


d0 = ImageDraw.Draw(DESK, "RGBA")
d0.ellipse((2650, 180, 2950, 460), outline=(70, 40, 20, 110), width=18)
folder = Image.new("RGBA", (1150, 1350), (205, 170, 110, 255))
ImageDraw.Draw(folder).rectangle((60, -1, 360, 60), fill=(215, 180, 120, 255))
shadowed(DESK, folder, (1000, 200), -3)
shadowed(DESK, print_photo("still_def.jpg", 620, "at the podium"), (2250, 80), 6)
shadowed(DESK, print_photo("still_boyd.jpg", 560, "Judge Boyd"), (2380, 1150), -5)
shadowed(DESK, print_photo("still_face.jpg", 520, "the defendant"), (330, 380), 4)
if IN.get("note"):
    note = Image.new("RGBA", (330, 300), (255, 236, 110, 255))
    ImageDraw.Draw(note).text((24, 40), IN["note"], font=F(HAND, 40), fill=(40, 40, 120))
    shadowed(DESK, note, (2040, 1320), 7, depth=10)
d0 = ImageDraw.Draw(DESK, "RGBA")
d0.rounded_rectangle((1500, 1640, 2150, 1672), 14, fill=(20, 20, 30))
d0.rounded_rectangle((2110, 1638, 2190, 1674), 8, fill=(185, 185, 195))
BASE = DESK
FILE_LINES = [tuple(x) for x in IN["file_lines"]]
REPORT_LINES = [tuple(x) for x in IN.get("paper_lines", [])]
CH_XY, CH_ROT, BK_XY, BK_ROT = (1060, 260), -2, (1650, 1000), 4
KEYS = [((1700, 950), 0.78), ((1560, 640), 1.55), ((2080, 1320), 1.6)]


def desk_view(t):
    a0, a1 = T["desk"] - 0.3, (T["paper"] - 0.2 if "paper" in T else 1e9)
    if t < a1:
        k = eio((t - a0) / 2.2)
        (p0, z0), (p1, z1) = KEYS[0], KEYS[1]
    else:
        k = eio((t - a1) / 1.4)
        (p0, z0), (p1, z1) = KEYS[1], KEYS[2]
    cx, cy, z = p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k, z0 + (z1 - z0) * k
    cx += 6 * math.sin(t * 2.1) + 3 * math.sin(t * 5.3)
    cy += 5 * math.sin(t * 1.7 + 1) + 3 * math.sin(t * 4.1)
    img = BASE.copy()
    rc = c((t - T.get("circle", 1e9)) / 0.6)
    shadowed(img, paper(1000, 1150, FILE_LINES, "CASE FILE", circle=(IN["circle"], rc)), CH_XY, CH_ROT)
    hz = c((t - T.get("hl1", 1e9)) / 0.9)
    hc = c((t - T["hl2"]) / 0.9) if "hl2" in T else 0.0
    hk = {"z1": c(hz * 2), "z2": c(hz * 2 - 1), "c1": c(hc * 2), "c2": c(hc * 2 - 1)}
    shadowed(img, paper(840, 620, REPORT_LINES, IN["paper_title"], (238, 236, 226), hl=hk), BK_XY, BK_ROT)
    vw, vh = min(DW, W / z * 1.25), min(DH, H / z * 1.25)
    cx = min(max(cx, vw / 2), DW - vw / 2)
    cy = min(max(cy, vh / 2), DH - vh / 2)
    # LAB: float crop through an affine resize (int() crops stepped the slow drift by whole desk pixels)
    view = img.transform((W, H), Image.Transform.EXTENT, (cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2),
                         Image.BILINEAR)
    blur = view.filter(ImageFilter.GaussianBlur(9))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W * 0.12, H * 0.08, W * 0.88, H * 0.92), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    return Image.composite(view, blur, mask)


def zoom(img, s, center):
    """LAB: sub-pixel crop (float extent), so a slow push is smooth instead of stepping a pixel at a time."""
    wd, ht = W / s, H / s
    x0 = min(max(0, center[0] - wd / 2), W - wd)
    y0 = min(max(0, center[1] - ht / 2), H - ht)
    return img.transform((W, H), Image.Transform.EXTENT, (x0, y0, x0 + wd, y0 + ht), Image.BILINEAR), x0, y0


def text(frame, s, font, xy, color, alpha=1.0, anchor="la", glow=None):
    if alpha <= 0 or not s:
        return
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(xy, s, font=font, fill=color + (int(255 * alpha),), anchor=anchor)
    if glow:
        g = layer.filter(ImageFilter.GaussianBlur(glow))
        frame.alpha_composite(g)
        frame.alpha_composite(g)
    frame.alpha_composite(layer)


TAG = ((IN["name"].upper(), f"AGE {IN['age']}" if IN.get("age") and IN.get("show_age", False) else "")
       if IN.get("name_verified") else ("THE DEFENDANT", ""))


def typed_tag(frame, s, t0, t, xy, bg=(12, 12, 12), fg=(255, 255, 255), size=62, rate=22):
    n = int(max(0, t - t0) * rate)
    if n <= 0:
        return 0
    shown = s[:n]
    fnt = F(MONOB, size)
    full = fnt.getlength(s)
    d = ImageDraw.Draw(frame, "RGBA")
    d.rectangle((xy[0] - 22, xy[1] - 14, xy[0] + full + 22, xy[1] + size + 14), fill=bg + (235,))
    text(frame, shown, fnt, xy, fg)
    if n < len(s) and int(t * 6) % 2 == 0:
        cx = xy[0] + fnt.getlength(shown)
        d.rectangle((cx + 4, xy[1] + 6, cx + 16, xy[1] + size), fill=fg + (220,))
    return full


def brackets(d, box, color, a, L=60, wd=8):
    x0, y0, x1, y1 = box
    col = color + (int(255 * a),)
    for (x, y, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((x, y, x + sx * L, y), fill=col, width=wd)
        d.line((x, y, x, y + sy * L), fill=col, width=wd)


freeze = None


def scene_index(t):
    i = 0
    for k_, (x, e) in enumerate(zip(SCENES, EFF)):
        if x["kind"] != "paper" and t >= e:
            i = k_
    return i


def draw_live(t, live, lt):
    f = live.convert("RGBA")
    d = ImageDraw.Draw(f, "RGBA")
    vf = 1 - c((lt - 1.4) / 0.3)
    if vf > 0:
        brackets(d, (70, 60, W - 70, H - 60), (255, 255, 255), vf * 0.9, 90, 6)
        if int(lt * 2) % 2 == 0:
            d.ellipse((110, 100, 138, 128), fill=(230, 30, 30, int(255 * vf)))
        text(f, "REC", F(MONOB, 40), (150, 96), (255, 255, 255), vf)
        text(f, f"00:00:0{int(lt)}:{int((lt % 1) * 30):02d}", F(MONOB, 40), (W - 440, 96), (255, 255, 255), vf)
    a = eo((lt - 0.3) / 0.35) * (1 - c((lt - 3.4) / 0.3))
    if a > 0:
        x = 110 - 60 * (1 - a)
        d.rounded_rectangle((x, 880, x + 820, 995), 10, fill=(20, 20, 24, int(220 * a)))
        text(f, "187TH DISTRICT COURT", F(ARIALB, 46), (x + 30, 893), (255, 255, 255), a)
        d.ellipse((x + 32, 958, x + 46, 972), fill=(80, 220, 80, int(255 * a)))
        text(f, "SAN ANTONIO, TEXAS", F(ARIAL, 30), (x + 56, 948), (220, 220, 220), a)
    dc = c((lt - 0.25) / 0.15) * (1 - c((lt - 1.35) / 0.2))
    if dc > 0:
        text(f, IN["date"], F(ARIALB, 100), (W / 2, 150), (230, 25, 25), dc, "mm", glow=8)
    return f


def draw_freeze(t, live, i):
    global freeze
    if freeze is None:
        freeze = live
    hold = max(0.5, _end_of(i) - T["freeze"])
    k = eo((t - T["freeze"]) / 0.4)
    # LAB: after the snap, a slow continuous push (flow.push over the hold) so the held frame never goes dead
    z = (1 + 0.55 * k) * (1 + PUSH * c((t - T["freeze"]) / hold))
    img, x0, y0 = zoom(freeze, z, FACE)
    f = ImageEnhance.Color(img).enhance(1 - 0.75 * k).convert("RGBA")
    d = ImageDraw.Draw(f, "RGBA")
    fx, fy = (FACE[0] - x0) * z, (FACE[1] - y0) * z
    bw = 125 * z * (1.3 - 0.3 * eob(c((t - T["freeze"] - 0.08) / 0.25)))
    brackets(d, (fx - bw, fy - bw * 1.25, fx + bw, fy + bw * 1.1), RED, c((t - T["freeze"] - 0.08) / 0.1), 70, 9)
    ta = T["freeze"] + 0.25
    if t >= ta:
        s_, age = TAG
        full = F(MONOB, 62).getlength(s_)
        x = fx - bw - 80 - full
        if x < 60:
            x = min(fx + bw + 80, W - 60 - full)
        x = max(60, x)
        typed_tag(f, s_, ta, t, (x, fy - 40))
        if age:
            typed_tag(f, age, ta + len(s_) / 22 + 0.15, t, (x, fy + 64), size=48)
    return f


def draw_card(t, live, i, text_a=1.0):
    f = ImageEnhance.Brightness(live.filter(ImageFilter.GaussianBlur(4))).enhance(0.3).convert("RGBA")
    dt = t - T["card"]
    hold = max(0.5, _end_of(i) - T["card"])
    a = c(dt / 0.08) * text_a
    # LAB: the slam (production), then a slow continuous push over the hold
    s = (1.35 - 0.35 * eob(c(dt / 0.22))) * (1 + PUSH * 0.8 * c(dt / hold))
    big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    text(big, CARD[0], F(ARIALB, 54), (W / 2, H / 2 - 160), (235, 235, 235), a, "mm")
    text(big, CARD[1], F(ANTON, 230), (W / 2, H / 2 + 20), (235, 25, 25), a, "mm", glow=12)
    text(big, CARD[2], F(ARIALB, 48), (W / 2, H / 2 + 195), (205, 205, 205), a, "mm")
    if abs(s - 1) > 0.001:
        big = big.transform((W, H), Image.Transform.EXTENT,
                            (W / 2 - W / (2 * s), H / 2 - H / (2 * s), W / 2 + W / (2 * s), H / 2 + H / (2 * s)),
                            Image.BILINEAR)
    shake = max(0.0, 1 - dt / 0.45)
    ox, oy = int(math.sin(dt * 90) * 22 * shake), int(math.cos(dt * 70) * 14 * shake)
    big = ImageChops.offset(big, ox, oy)
    if dt < 0.3:
        r, g, b, al = big.split()
        z = Image.new("L", (W, H), 0)
        f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (r, z, z, al)), 14, 0))
        f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (z, g, b, al)), -14, 0))
    f.alpha_composite(big)
    return f


XF = 0.35                                                  # LAB: the card lifts off into the live picture over this


def draw(t, n):
    i = scene_index(t)
    kind = SCENES[i]["kind"]
    lt = t - STARTS[i]
    if kind == "live":
        return draw_live(t, bg_live(n), lt)
    if kind == "freeze":
        return draw_freeze(t, bg_live(int(round(T["freeze"] * FPS))) if freeze is None else freeze, i)
    if kind in ("desk", "paper"):
        return desk_view(t).convert("RGBA")
    if kind == "card":
        return draw_card(t, ho_live(n), i)
    if kind == "handoff":                                  # LAB
        live = ho_live(n).convert("RGBA")
        if lt < XF and "card" in T:
            ci = [k for k, x in enumerate(SCENES) if x["kind"] == "card"][0]
            p = eio(lt / XF)
            card = draw_card(t, ho_live(n), ci, text_a=1 - p)
            return Image.blend(card, live, p)
        return live
    sys.exit(f"house_intro_lab: scene kind {kind} is not drawn in the lab")


# ============================ render the picture ============================
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "intro_video.mp4"], stdin=subprocess.PIPE)
for n in range(NF):
    t = n / FPS
    fr = draw(t, n).convert("RGB")
    ft = t - T.get("freeze", -9.0)
    if 0 <= ft < 0.25:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - ft / 0.25) * 0.85)
    enc.stdin.write(fr.tobytes())
    if n % 60 == 0:
        print(f"\rframe {n}/{NF}", end="", flush=True)
enc.stdin.close()
if enc.wait():
    sys.exit("house_intro_lab: the video encoder failed")
print()

# ============================ sound ============================
N0 = int(SR * PRE)
mix = np.zeros(int(SR * (PRE + DUR + POST)), np.float32)


def put(x, t, g):
    i = int(round((t + PRE) * SR))
    if i < 0:
        x, i = x[-i:], 0
    k = min(len(x), len(mix) - i)
    if k > 0:
        mix[i:i + k] += x[:k] * g


def raw_sfx(name):
    x = pcm(str(SFX / f"{name}.mp3"))
    nz = np.nonzero(np.abs(x) > 0.02)[0]
    return x[nz[0]:] if len(nz) else x


def sfx(name):
    return soft(raw_sfx(name), SR)


# the bed: its own ending (measured: where it falls 8 dB under its sustain) lands BED_AFTER s after the last word
BED_AFTER = float(FLOW.get("bed_after", 0.35))
bed = pcm(str(SFX / "music_bed.mp3"))
_q = SR // 4
_bl = np.array([20 * np.log10(np.sqrt(np.mean(bed[i:i + _q] ** 2)) + 1e-9) for i in range(0, len(bed) - _q, _q)])
_sus = float(np.median(_bl[4:int(len(_bl) * 0.7)]))
DECAY = (max(i for i, v in enumerate(_bl) if v > _sus - 8) + 1) / 4
t_bed0 = -PRE + float(FLOW["bed_in_at"])
need = (LAST_WORD_END + BED_AFTER) - t_bed0               # the sustain must last this long from the bed's start
X = 1.0
if need > DECAY:
    a = DECAY - 0.5
    b = a - X + DECAY - need
    if b < 2.0:
        sys.exit(f"house_intro_lab: the narration needs {need:.1f} s of bed; one replay reaches {2 * DECAY - X - 2.5:.1f}")
    ia, ib, nx = int(a * SR), int(b * SR), int(X * SR)
    wv = np.linspace(0, np.pi / 2, nx, dtype=np.float32)
    bed = np.concatenate([bed[:ia - nx], bed[ia - nx:ia] * np.cos(wv) + bed[ib:ib + nx] * np.sin(wv), bed[ib + nx:]])
    print(f"bed: replays {b:.2f}-{a:.2f} s (1 s crossfade) so its ending lands at {LAST_WORD_END + BED_AFTER:.2f} s")
else:
    bed = bed[int((DECAY - need) * SR):]
    print(f"bed: starts {DECAY - need:.2f} s in so its ending lands at {LAST_WORD_END + BED_AFTER:.2f} s")
tt = t_bed0 + np.arange(len(bed)) / SR
g_st = 10 ** (float(FLOW["bed_sting_db"]) / 20)
_up1 = min(0.0, VO0 - 0.2)                               # the bed is at its full level just before the narrator
_up0 = min(-0.5, _up1 - 0.6)
env = np.interp(tt, [t_bed0, t_bed0 + 0.8, _up0, _up1, DUR, DUR + POST],
                [0.35 * g_st, g_st, g_st, 1.0, 1.0, 0.0]).astype(np.float32)
# the bed sits lower while the narration speaks (production), and stays down after the last word (no swell into the
# hearing)
v_env = np.abs(narr)                                      # on the extended timeline, like narr
k = int(SR * 0.25)
v_env = np.convolve(v_env, np.ones(k, np.float32) / k, "same")
duck_x = 1 - 0.55 * np.clip(v_env / (v_env.max() * 0.25 + 1e-6), 0, 1)
_le = int((LAST_WORD_END + PRE) * SR)
duck_x[_le:] = np.minimum(duck_x[_le:], 0.6)
j0 = int(round((t_bed0 + PRE) * SR))                      # the bed's first sample on the extended timeline
duck = np.ones(len(bed), np.float32)
m = min(len(bed), len(duck_x) - j0)
duck[:m] = duck_x[j0:j0 + m]
duck[m:] = duck_x[-1]
put(bed * env * duck, t_bed0, 0.16)
put(narr, -PRE, 1.0)
wh = sfx("sfx_whoosh")
if "freeze" in T:
    put(sfx("shutter_1"), T["freeze"], 0.4)
for k_, lead in (("desk", 0.4), ("paper", 0.3)):
    if k_ in T:
        put(wh, T[k_] - lead, 0.18)
if "card" in T:
    put(sfx("sfx_boom"), T["card"], float(FLOW["boom_gain"]))
if "handoff" in T:
    put(wh, T["handoff"] - 0.2, 0.08)
if "desk" in T:
    put(sfx("sfx_paper"), T["desk"] - 0.2, 0.25)
mk = sfx("sfx_marker")
if "circle" in T:
    put(mk, T["circle"], 0.18)
for k_ in ("hl1", "hl2"):
    if k_ in T and T[k_] < DESK_END:
        put(mk, T[k_], 0.18)
key = soft(raw_sfx("sfx_type")[: int(SR * 0.09)] * np.linspace(1, 0, int(SR * 0.09)) ** 0.6, SR)
rng2 = np.random.default_rng(4)
for t0, s_ in (((T["freeze"] + 0.25, TAG[0]), (T["freeze"] + 0.25 + len(TAG[0]) / 22 + 0.15, TAG[1]))
               if "freeze" in T else ()):
    for i, ch in enumerate(s_):
        if ch != " ":
            put(key, t0 + i / 22, 0.08 * rng2.uniform(0.7, 1.1))
mix = np.clip(mix, -1, 1).astype(np.float32)
mix.tofile("intro_ext.f32")
mix[N0:N0 + int(SR * DUR)].tofile("intro.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "intro_video.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                "-i", "intro.f32", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "casefile_intro.mp4"], check=True)
rec = {"dur": DUR, "nf": NF, "pre": PRE, "post": POST, "tempo": TEMPO, "vo_lead": VO0, "tail": TAIL,
       "chunks_stretched": CHUNKS, "placed": PLACE, "pauses": pauses, "last_word_end": LAST_WORD_END,
       "words": WD, "scenes": [[x["kind"], x["at"], round(st, 3), round(e, 3)] for x, st, e in zip(SCENES, STARTS, EFF)],
       "T": {k: round(v, 3) for k, v in T.items()}, "face": FACE, "k_bg0": K_BG0, "k_body0": K_BODY0, "k_ho0": K_HO0,
       "bed_decay_s": DECAY}
json.dump(rec, open("intro_ext.json", "w"), indent=1)
print("done", f"DUR {DUR:.2f} s ({NF} frames)", {k: round(v, 2) for k, v in T.items()})
