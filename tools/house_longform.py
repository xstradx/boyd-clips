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
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "research/longform_style"))
import house_joins  # noqa: E402
import house_trim  # noqa: E402
import tilecache  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("stage", choices=["video", "layers", "finish", "plan", "captions", "timeline"])
ap.add_argument("--range", nargs=2, type=float, default=None)
ap.add_argument("--out", default="full.mp4")
ap.add_argument("--parts", nargs="*", default=[])
ap.add_argument("--plan", required=True)
ARGS = ap.parse_args()

PLAN = json.load(open(ARGS.plan, encoding="utf-8"))
from boydclips.source_selection import require_house_plan
from boydclips.creative_direction import current as creative_direction
from boydclips.source_frame import available_tile_fit, fit_available_tile, tile_box_to_source
SOURCE_SELECTION_CHECK = require_house_plan(PLAN,creative_direction())
SRC = ROOT / PLAN["source"]
OFFSET = float(PLAN["offset"])
WORDS = json.load(open(ROOT / PLAN["speakers_words"]))
SCR = Path(ARGS.plan).resolve().parent                   # the case's house/ folder: every intermediate lives here
# Intermediate encodes on the GPU (Nathan 2026-10-12: "switch whatever can go to the gpu"). h264_nvenc constqp 12 vs
# libx264 veryfast crf 10 on 20 s of the knife case at 1080p: same size (9 MB), SSIM 0.9942 vs 0.9940. The delivered
# file is still re-encoded by x264 in tools/house_arc.py. BOYD_NVENC=0 restores x264 here.
VENC = (["-c:v", "libx264", "-preset", "veryfast", "-crf", "10"] if os.environ.get("BOYD_NVENC", "1") == "0"
        else ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "constqp", "-qp", "12"])
W, H, FPS, SR = 1920, 1080, 30, 48000
SW, SH = 1280, 720
TILE = {k: tuple(v) for k, v in PLAN["tiles"].items()}   # x, y, w, h in the 1280 frame, crop on each person
S0, S1 = PLAN["span"]                                    # tracked / transcribed span (house_prep.py)
TNF = int((S1 - S0) * FPS)
E0, E1 = PLAN["edit"]                                    # the story's first and last second
GAP, KEEP = 1.0, 0.3
COLD = tuple(PLAN["cold_open"])
# A cold open can be spliced from several moments, in order, hard-cut together (Nathan 2026-10-05 on the poll-worker
# video: his "I'm explaining my situation" cut off straight into Boyd's "it appears to me you do have anger issues").
# "cold_open" stays the first piece so older readers keep working.
COLD_PARTS = [tuple(x) for x in (PLAN.get("cold_open_parts") or [PLAN["cold_open"]])]
# plan "cold_open_clip": a finished cold-open video (path relative to the plan's folder) that replaces the cut-from-body
# cold open, e.g. the narrated open built for the poll-worker case (narrated_open/build_open.py, 2026-10-05)
COLD_CLIP = (Path(ARGS.plan).resolve().parent / PLAN["cold_open_clip"]) if PLAN.get("cold_open_clip") else None
WORDS_FILE = (ROOT / PLAN["source_words"] if PLAN.get("source_contract_required") else SCR / "words_large.json")
TRACK_FILE = SCR / "track.npz"
INTRO = SCR / "casefile_intro.mp4"
INTRO_ENABLED = not bool(PLAN.get("opening"))
if (PLAN.get("opening") or {}).get("mode") == "narrated":
    COLD_CLIP = SCR / "narrated_open" / "opening_landscape.mp4"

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
# Both faces stay on screen (Nathan 2026-10-12: "i dont like how you switch it back and fourth you could do it once if
# it makes sense but then they should always be in view at the same time"): outside a planned react / boyd_shots span
# or a measured black tile the shot is the two-shot, not whoever is talking. "shot_default": "speaker" restores the
# old speaker-following cut for a plan that wants it.
SHOT_DEFAULT = PLAN.get("shot_default", "both")
# Which side each person sits on in the two-shot (Nathan 2026-10-12: "when judge boyds camera is facing the other way
# then put her on the other side"): "sides" {"left": who, "right": who}, measured per hearing by tools/house_facing.py
# so Boyd looks toward the defendant. No "sides": defendant LEFT, Boyd RIGHT (the house default).
SIDES = PLAN.get("sides") or {"left": "defendant", "right": "boyd"}
LEFT_WHO, RIGHT_WHO = SIDES["left"], SIDES["right"]
MIN_SHOT = 3.0
# push-ins: "pushes" [[a, b, why], ...] since 2026-10-03; a plan from before carries one "push" [a, b]
PUSHES = [tuple(r[:2]) for r in PLAN.get("pushes", [])] or ([tuple(PLAN["push"][:2])] if PLAN.get("push") else [])
# punch-ins (2026-10-03, the liked B sample): a fast 12 % zoom onto a full-screen face that snaps in on the moment
PUNCHES = [tuple(r[:2]) for r in PLAN.get("punches", [])]
# replays (2026-10-03): a moment shown again right after it plays - a quick rewind, then the moment with a REPLAY tag;
# spliced into the finished body (captions and graphics come with it) at finish
REPLAYS = sorted(tuple(r[:2]) for r in PLAN.get("replays", []))
REWIND_SRC, REWIND_SPEED = 2.0, 3.0                       # the rewind runs back over the last 2 s of the moment at 3x
REPLAY_LABEL = (96, 84, 446, 160)                        # where the REWIND / REPLAY label is drawn (x0, y0, x1, y1)
SLIDE = 0.45
TAG_MIN_S = 2.4                                           # the shortest a name tag may show (a short first shot)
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


def chunk_cache_identity():
    """Identity of the inputs actually consumed by the video stage, including live tile fallbacks."""
    import PIL
    from boydclips.config import load_config
    from house_chunk_inputs import content_identity

    picture_fix()  # Materialize/reuse the exact picture measurements before taking the identity.
    required = [Path(ARGS.plan), SRC, ROOT / PLAN["speakers_words"], WORDS_FILE, TRACK_FILE,
                SCR / "PICTURE.json", Path(HEAD), Path(ARCH), Path(COUR), Path(__file__)]
    # Include loaded local dependencies (picture/trim/layout helpers and their dependencies),
    # not an unrelated repository-wide Git revision. Code edits invalidate old pixels.
    for module in list(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if name:
            path = Path(name).resolve()
            if path.is_relative_to(ROOT) and path.suffix == ".py":
                required.append(path)
    for exe in ("ffmpeg",):
        resolved = shutil.which(exe)
        if not resolved:
            raise FileNotFoundError(exe)
        required.append(Path(resolved))
    # the RENDERED body (cold_open_omit span still in, SEGS_R): the chunks render that and the finish cuts the span
    # (knife dxpgWApXbzs 2026-10-12: frames = NF of the final body made the chunks stop 6.5 s short of the end)
    src_r = _frames(SEGS_R)[0]
    frames = sorted({int(round((float(t) - OFFSET) * tilecache.FPS)) for t in src_r})
    optional = [SCR / "PREP.json"]
    for who, rect in TILE.items():
        directory = tilecache.cache_dir(SRC, who, rect)
        optional.extend(directory / f"{frame:06d}.jpg" for frame in frames)
    cfg = load_config()
    settings = {"encoder": VENC, "size": [W, H], "fps": FPS, "source_size": [SW, SH],
                "picture": cfg.get("output.longform.picture"), "short": cfg.get("output.short"),
                "tilecache_root": str(tilecache.ROOT.resolve()), "tilecache_quality": tilecache.QUALITY,
                "mutes": MUTES, "python": sys.version, "numpy": np.__version__,
                "opencv": cv2.__version__, "pillow": PIL.__version__}
    stamp = content_identity(required, optional, settings, SCR / ".chunk-input-hashes.json")
    return {"identity": stamp, "fps": FPS, "frames": len(src_r), "width": W, "height": H, "qc_required": True}


# the transcript is the edit: silence trims, shots, captions and report pages are all built from it. A missing
# words_large.json used to be read as "no words" and rendered a 230 s cut of a 562 s case with 17 caption lines
# (2026-09-30); `house_prep.py --force words` moves the old file aside before a 7.5-minute run, so an interrupted
# run - or a copied house folder - leaves none.
if not WORDS_FILE.is_file():
    sys.exit(f"{WORDS_FILE} is missing - run tools/house_prep.py for this case (nothing renders without it)")
try:
    _prep_words = json.load(open(SCR / "PREP.json", encoding="utf-8")).get("steps", {}).get("words")
except (OSError, ValueError):
    _prep_words = None                                   # a plan copied out of its house folder: no PREP.json
if _prep_words is not None and _prep_words.get("ok") is not True:
    sys.exit(f"{SCR / 'PREP.json'}: the words step is not ok ({_prep_words}) - rerun tools/house_prep.py")
twords = json.load(open(WORDS_FILE))
if not twords:
    sys.exit(f"{WORDS_FILE} holds no words - rerun tools/house_prep.py --force words")
# SAFETY_RULES R3 (2026-10-12): the scorer's mute spans (<paths.work>/<vid>/scored.json, every case of the stream),
# each widened to the whole of a word it cuts into, are silenced in the body audio at the finish, and no caption or
# report-page word is shown from inside them. Before this the house route applied none, and the games long-form
# (ycXsNBnijBg:2330, rendered 2026-10-10) said a juvenile co-defendant's name aloud. The cold open and the replays
# are cut from the finished body, so they carry the mute too. A plan without spans renders exactly as before.
sys.path.insert(0, str(ROOT / "src"))
from boydclips.house import in_mute, mute_spans_for_edit, scored_mute_spans  # noqa: E402
try:
    MUTES = mute_spans_for_edit(scored_mute_spans(PLAN.get("case")), twords, PLAN["edit"], PLAN.get("cuts", []),
                                PLAN.get("cold_open_omit"))
except (OSError, ValueError) as exc:
    sys.exit(f"mutes: {exc} - nothing renders without the scorer's mute spans")
lab = [x for x in WORDS if x["label"] in TILE]


def label_at(t):
    near = min(lab, key=lambda x: abs(x["t"] - t))
    return near["label"] if abs(near["t"] - t) < 1.5 else "boyd"


# caption corrections (house_plan + the caption read-through): each replaces the words heard in [a, b) with what was
# said. Nathan 2026-09-29: "you literally know the context you can put 2 and 2 together".
LINE_FIX = [tuple(x) for x in PLAN.get("caption_fixes", [])]
twords = house_trim.drop_bracket_words(twords)            # placeholders out; a title before "[name]" too
# join tokens whisper splits: "ma 'am", "15 -year -old", "anti -theft"
_j = []
for x in twords:
    if _j and x["w"][:1] in "-'" and x["t"] - _j[-1]["e"] < 0.3:
        _j[-1] = dict(_j[-1], w=_j[-1]["w"] + x["w"], e=x["e"])
    else:
        _j.append(dict(x))
twords = _j
for a, b, text in LINE_FIX:
    heard = [x for x in twords if a <= x["t"] < b]
    twords = [x for x in twords if not a <= x["t"] < b]
    ws = house_trim.strip_name_placeholders(text).split()    # a fix's "[name]" is left out like a heard name
    if len(ws) == len(heard):
        # one corrected word per heard word: keep the real timing. Spread evenly, the poll-worker fix put "it doesn't"
        # on screen while he was still saying "situation" (2026-10-05)
        twords += [{"t": x["t"], "e": x["e"], "w": w_, "p": 1.0} for x, w_ in zip(heard, ws)]
        continue
    for i, w_ in enumerate(ws):
        t0 = a + (b - a) * i / len(ws)
        twords.append({"t": round(t0, 3), "e": round(t0 + (b - a) / len(ws) * 0.9, 3), "w": w_, "p": 1.0})
twords.sort(key=lambda x: x["t"])
# names of the defendant and of third parties never appear in caption text (audio is untouched)
NAMES = dict(PLAN.get("names_masked", {}))                # names never shown in caption text; audio untouched
twords = house_trim.drop_masked(twords, NAMES)              # masked names are left out (Nathan 2026-10-12)
WORD_FIX = {**house_trim.WORD_FIXES, **PLAN.get("word_fixes", {})}
for x in twords:
    x["w"] = WORD_FIX.get(x["w"], x["w"])
for x in twords:
    x["label"] = label_at(x["t"])

# segments: the whole case, cut only inside long silences and the plan's optional "cuts" (tools/house_trim.py;
# tools/house_plan.py mirrors it). With the plan's "trim_edge_db" each cut edge also moves out of speech the
# transcript missed or timed early.
CUTS_ALL = PLAN.get("cuts", [])
# plan "cold_open_omit" [a, b] (Nathan 2026-10-10: the cold-open line is not replayed in the body): the span is in
# CUTS_ALL, but the cold open itself is cut out of the finished body, so the video/layers/finish stages render with the
# span still in (CUTS) and the finish cuts it out of the body after the cold open is taken (cut_omit_from_body). The
# plan/captions/timeline stages work on the final body (the cut included). Plans without it behave as before.
OMIT = [float(v_) for v_ in PLAN["cold_open_omit"][:2]] if PLAN.get("cold_open_omit") else None


def _with_omit(cuts, om):
    """cuts that cover the span om. The renderer's contract is that the omitted span is one of the plan's cuts; a
    plan whose cuts were edited by hand after the cold_open_omit was stamped (games revise, 2026-10-10) can lack it,
    and the finish then found nothing to cut ('removes nothing from the body') after the whole body was rendered.
    Cuts overlapping the span merge with it, as tools/house_plan.py does."""
    if any(c_[0] <= om[0] and c_[1] >= om[1] for c_ in cuts):
        return cuts
    hit = [c_ for c_ in cuts if c_[0] < om[1] and c_[1] > om[0]]
    keep = [c_ for c_ in cuts if c_ not in hit]
    a_, b_ = min([om[0]] + [c_[0] for c_ in hit]), max([om[1]] + [c_[1] for c_ in hit])
    return sorted(keep + [[a_, b_, "cold open not replayed (cold_open_omit)"]], key=lambda c_: c_[0])


if OMIT:
    CUTS_ALL = _with_omit(CUTS_ALL, OMIT)
TWORDS_ALL = twords


def _carve(cuts, om):
    """cuts with the span om taken out of them (a cut around it keeps its two ends)."""
    out = []
    for c_ in cuts:
        if c_[1] <= om[0] or c_[0] >= om[1]:
            out.append(c_)
            continue
        if c_[0] < om[0]:
            out.append([c_[0], om[0]] + list(c_[2:]))
        if c_[1] > om[1]:
            out.append([om[1], c_[1]] + list(c_[2:]))
    return out


def _timeline(cuts):
    """(words, kept segments) with these cuts: silence trims, then the plan's cuts (tools/house_trim.py)."""
    tw = house_trim.cut_words(TWORDS_ALL, cuts)
    if not [x for x in tw if E0 <= x["t"] < E1]:
        sys.exit(f"no transcript words inside the edit {PLAN['edit']} ({WORDS_FILE}) - check the plan's edit and the "
                 "words file")
    sg = house_trim.segments(tw, E0, E1, GAP, KEEP,
                             protected=SOURCE_SELECTION_CHECK.get("protected_story_spans", []))
    if PLAN.get("trim_edge_db") is not None:
        sg = house_trim.widen(sg, house_trim.loudness(SRC, OFFSET, S0, S1), S0, float(PLAN["trim_edge_db"]))
    return tw, house_trim.clip_cuts(sg, cuts)


def _frames(segs):
    st = []
    for a_, b_ in segs:
        st += [a_ + i / FPS for i in range(int(round((b_ - a_) * FPS)))]
    st = np.array(st)
    return st, len(st), len(st) / FPS, np.cumsum([0] + [int(round((b_ - a_) * FPS)) for a_, b_ in segs])[:-1] / FPS


FINAL_TL = bool(OMIT) and ARGS.stage in ("plan", "captions", "timeline")
CUTS = _carve(CUTS_ALL, OMIT) if OMIT and not FINAL_TL else CUTS_ALL
twords, SEGS = _timeline(CUTS)
SRC_T, NF, DUR, OUT_A = _frames(SEGS)
SOURCE_SELECTION_CHECK = require_house_plan(PLAN,creative_direction(),
                                           actual_body_windows=[[a,b] for a,b in SEGS])
# the body as rendered (cold span still in), for taking the cold open from it
SEGS_R, OUT_A_R, DUR_R = (SEGS, OUT_A, DUR) if not FINAL_TL else (lambda sg: (sg, _frames(sg)[3], _frames(sg)[2]))(
    _timeline(_carve(CUTS_ALL, OMIT))[1] if OMIT else SEGS)


def out_of_r(s):
    for (a_, b_), oa in zip(SEGS_R, OUT_A_R):
        if s < a_:
            return oa
        if s < b_:
            return oa + s - a_
    return DUR_R


def out_of(s):
    for (a_, b_), oa in zip(SEGS, OUT_A):
        if s < a_:
            return oa
        if s < b_:
            return oa + s - a_
    return DUR


def body_spans(spans, segs, out_a):
    """Source-second spans -> seconds of the body made of `segs` (each segment as many frames long as the video
    stage renders it, out_a its start). A span outside every segment maps to nothing; one across a cut is split."""
    out = []
    for (a_, b_), oa in zip(segs, out_a):
        end = a_ + int(round((b_ - a_) * FPS)) / FPS
        for ma, mb in spans:
            lo, hi = max(ma, a_), min(mb, end)
            if hi > lo:
                out.append((round(float(oa + lo - a_), 3), round(float(oa + hi - a_), 3)))
    return sorted(out)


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
    # (one that would reach into a react range is skipped: merged with a planned two-shot it got the planned one
    # dropped too - the 5127 cold open lost its two-shot this way, 2026-10-01)
    if b - a < 2.5 and not any(r0 < b + 1.0 and a - 1.2 < r1 for r0, r1 in REACT) and \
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
    if SHOT_DEFAULT == "both" and s < LEAVES:               # both in view, whoever talks (Nathan 2026-10-12)
        return "both"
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

# split position = left edge of the right-hand panel: 0 = all RIGHT_WHO, W = all LEFT_WHO, W/2 = two-shot (sides
# from the plan; by default him left, Boyd right). Slides only into / out of the two-shot.
TARGET = {RIGHT_WHO: 0.0, LEFT_WHO: float(W), "both": W / 2}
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
    if XS[n] not in (0.0, float(W)):
        return 1.0
    for a, b in PUNCHES:                                  # a punch snaps in fast, holds, eases back out
        if a <= s_ < b:
            return 1.0 + 0.12 * eo((s_ - a) / 0.2) * (1 - c((s_ - (b - 0.25)) / 0.25))
    for a, b in PUSHES:
        if a <= s_ < b:
            return 1.0 + 0.08 * eo((s_ - a) / (b - a))
    return 1.0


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
# a caption never runs across either edge of a cold-open piece: the piece is cut from the finished body, and a line
# that crossed an edge showed words the viewer never hears there (poll-worker 2026-10-05: "somebody to be hitting on
# them so it" over "So it appears to me you do have anger issues"). The word under the cut starts the new line.
COLD_CUTS = sorted({v_ for part in COLD_PARTS for v_ in part})    # where each piece starts and where it ends
sents, cur = [], []
# SAFETY_RULES R3: no word from inside a mute span, and no line runs across one or stays up into it (the caption is
# blank while the audio is silent)
for x in [x for x in twords if E0 <= x["t"] < E1 and not in_mute(x, MUTES)]:
    gap = x["t"] - cur[-1]["e"] if cur else 0
    title = bool(cur) and cur[-1]["w"].lower() in TITLES
    at_cut = bool(cur) and any(cur[-1]["e"] <= c_ < x["e"] for c_ in COLD_CUTS)
    at_mute = bool(cur) and any(cur[-1]["e"] <= ma and mb <= x["t"] for ma, mb in MUTES)
    if cur and (gap > 1.5 or at_cut or at_mute or (cur[-1]["w"][-1:] in ".?!" and not title)
                or (x["label"] != cur[-1]["label"] and gap > 0.3 and not title)):
        sents.append(cur)
        cur = []
    cur.append(x)
if cur:
    sents.append(cur)
# ... and a line whose first word is under the END of a cold-open piece starts at that end (2026-10-12): the piece is
# cut there, so a line shown before the cut put words the cold open never plays on its last frames (the mother long-form
# scheduled 2026-10-08 showed the next line for the cold open's last 0.2 s). In the body it shows at most one word late.
# A cold_open_clip is not cut from the body: nothing to clip.
COLD_ENDS = [] if COLD_CLIP else sorted({b_ for _, b_ in COLD_PARTS})
subs = []
SUB_WORD_END = []                                           # each line's last word's end (house_joins.cold_hold)
for sent in sents:
    sent[0] = dict(sent[0], w=sent[0]["w"][:1].upper() + sent[0]["w"][1:])     # a caption sentence starts capitalised
    for ln in _lines(sent):
        # a line stays up while it is spoken, never much longer (a trimmed pause must not leave it hanging)
        a0_ = max([ln[0]["t"]] + [c_ for c_ in COLD_ENDS if ln[0]["t"] < c_ < ln[-1]["e"]])
        SUB_WORD_END.append(ln[-1]["e"])
        subs.append((a0_, min([ln[-1]["e"] + 0.15, ln[0]["t"] + 1.2 + 0.45 * len(ln)]
                                     + [ma for ma, _ in MUTES if ma >= ln[-1]["e"]]), " ".join(y["w"] for y in ln)))
subs = [(a_, min(b_, subs[i + 1][0]) if i + 1 < len(subs) else b_, t_) for i, (a_, b_, t_) in enumerate(subs)]
SUB_Y = 978
SUB_BAND = (W * 0.08, 925, W * 0.92, 1035)
SAFE = 64
WM_W = int(round(W * 0.06))
WM_M = int(round(W * 0.035))
WM_RECT = (W - WM_M - WM_W, WM_M, W - WM_M, WM_M + 50)       # the channel mark, top right

# ---------------- geometry ----------------
def tface(tr, who, n):
    """Face box in the tile's own 1920x1080 frame (no push, no split)."""
    ti = min(TNF - 1, max(0, int(round((SRC_T[n] - S0) * FPS))))
    x, y, w, h = tr[who][ti]
    return (x, y, x + w, y + h)


def available_camera(who):
    """Preserve the measured defendant camera, including anyone sharing its edge.

    Boyd retains her established tracked framing. Fullcam is a separate legacy
    court-camera path, with overlays disabled; this policy does not validate it.
    """
    return (PLAN.get("source_tiles") or {}).get(who) if who == "defendant" else None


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
        return [(RIGHT_WHO, 0, W, 0, zoom_at(n))]
    if xs >= W - 0.5:
        return [(LEFT_WHO, 0, W, 0, zoom_at(n))]
    out = []
    for who, d0, d1 in ((LEFT_WHO, 0, xs), (RIGHT_WHO, xs, W)):   # sides measured per hearing (house_facing.py)
        pw = d1 - d0
        # A fitted available camera has no face-centred horizontal crop.
        fx = panel_x0(tr, who, n) if not available_camera(who) else pw / 2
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
        available = available_camera(who)
        if available:
            # Tracking is still measured in the old tight 1920x1080 tile.
            # Undo that transform, then use the exact fit used by compose().
            pw, px = int(round(d1 - d0)), int(round(d0))
            if pw <= 0:
                return None
            source_face = tile_box_to_source(tface(tr, who, n), TILE[who], W, H)
            fb = available_tile_fit(available, pw, H).project_box(source_face, clip=True)
            if fb is None:
                return None
            return (fb[0] + px, fb[1], fb[2] + px, fb[3]), (px, px + pw)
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
    return who is None or (XS[n] > 0.5 if who == LEFT_WHO else XS[n] < W - 0.5)


# ---------------- sizes ----------------
def tag_size(main, sub, k=1.0):
    return (int(max(F(HEAD, round(48 * k)).getlength(main), F(ARCH, round(24 * k), "SemiBold").getlength(sub)) + 64 * k),
            round(106 * k))


def label_size(s, size=50):
    return int(F(HEAD, size).getlength(s) + 56), size + 34


# ---------------- report pages ----------------
PW = 900
PFONT = F(COUR, 38)
LINE_DY = 60


def report_words(spans):
    out = []
    for a, b in spans:
        part = [dict(x) for x in twords if a <= x["t"] < b and not in_mute(x, MUTES)]   # R3: no muted word on a page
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
                if shot[n] not in (who, "both") or shot_start[n] != n or in_report(SRC_T[n], 1.0):
                    continue
                lead = SLIDE + 0.3 if shot[n] == "both" else 0.2
                run = 0                                       # how long this shot holds (up to the full tag)
                while n + run < NF and run < int((o[2] + 0.5) * FPS) and shot[n + run] == shot[n]:
                    run += 1
                # a name tag introduces someone on their FIRST clean shot: a short shot gets a shorter tag (>= 2.4 s)
                # instead of the tag waiting minutes for a long one (Boyd's tag at 5:24 in the sneaker case, her
                # first shot at 0:34 was 3.5 s; watch-back 2026-10-03)
                d_ = min(o[2], run / FPS - lead - 0.3)
                if d_ >= TAG_MIN_S and n + run < NF:
                    # a name tag may introduce someone in the two-shot too, once the slide has settled
                    starts.append((SRC_T[n] + lead, round(d_, 2)))
            OVL[i] = (o[0], starts, o[2], o[3])
    for kind, s0s, dur0, p in OVL:
      for s0 in (s0s if isinstance(s0s, list) else [s0s]):
          s0, dur = s0 if isinstance(s0, tuple) else (s0, dur0)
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
          # a tag that fits nowhere at full size tries 15% smaller (a close-up with the face low in frame leaves a
          # ~490 px strip beside it - Boyd, 8BpyYIAS6b8:5127, 2026-09-30); faces are never covered either way
          for k in ((1.0, 0.85) if kind == "tag" else (1.0,)):
              size = {"tag": lambda: tag_size(p[1], p[2], k), "brackets": lambda: label_size(p[1]),
                      "popup": lambda: (700, 250),
                      "banner": lambda: label_size(p[0], SLAM_SIZE if is_slam(p) else 60)}[kind]()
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
                  # a person's tag or label stays on their own side of a two-shot (the plan's sides)
                  ok = ok and not (who and any(0.5 < XS[n] < W - 0.5 and ((r[0] + r[2]) / 2 < XS[n]) != (who == LEFT_WHO)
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
                  # the REWIND / REPLAY label is burned top-left over a replayed moment: nothing placed in that
                  # moment may sit under it (audit 2026-10-03: banners and brackets take that corner first)
                  ok = ok and not any(inter(r, REPLAY_LABEL, 24) and n0 / FPS < out_of(b_) and out_of(a_) < n1 / FPS
                                      for a_, b_ in REPLAYS)
                  if not ok:
                      continue
                  torso = np.mean([area(r, tb) for n in frames for _, _, tb in hs[n]]) / (w_ * h_) if frames else 0
                  score = torso * 10 + rank * 4
                  if best is None or score < best[0]:
                      best = (score, name, r)
              if best is not None:
                  break
          if best is None:
              last = s0s[-1] if isinstance(s0s, list) and s0s else s0s
              if s0 == (last[0] if isinstance(last, tuple) else last):
                  print("PLACEMENT FAIL (dropped):", kind, p[:2])
              continue
          placed.append({"kind": kind, "s0": s0, "dur": dur, "p": p, "rect": best[2], "slot": best[1],
                         "n0": n0, "n1": n1, "who": who, "bxs": bxs or None, "k": k})
          print(f"placed {kind:8s} {str(p[1] if kind in ('tag', 'brackets') else p[0]):32s} {best[1]:12s} "
                f"{tuple(int(v) for v in best[2])} at {n0 / FPS:6.1f}s")
          break
    return placed


# ---------------- look ----------------
# Nathan 2026-09-30 on the stolen-car render: "i dont like the filter you put i want it to look higher quality
# natural colors": a neutral clean-up only - a 3% black point and a light contrast curve, +5% saturation, no warm
# tint, vignette or grain.
_nl = np.clip((np.arange(256, dtype=np.float32) / 255 - 0.03) / 0.95, 0, 1)   # black point 3%, then a light,
NAT_LUT = np.clip(np.round((_nl * 0.8 + _nl * _nl * (3 - 2 * _nl) * 0.2) * 255), 0, 255).astype(np.uint8)  # neutral curve
NAT_SAT = (1.05 * np.eye(3) - 0.05 / 3).astype(np.float32)     # +5% saturation, the same on every channel (no tint)


def grade(img, n):
    # Nathan 2026-10-12: "make the lighting better in the long forms like you do with the short videos" - by default
    # the Short's common grade (src/boydclips/house_grade.py) after the per-camera roll-off; picture.grade: natural
    # keeps the NAT look above.
    m = picture_fix()["grade"]
    if m is not None:
        return Image.fromarray(picture_fix()["apply"](np.asarray(img.convert("RGB")), m)).convert("RGBA")
    a = cv2.transform(cv2.LUT(np.asarray(img.convert("RGB")), NAT_LUT).astype(np.float32), NAT_SAT)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")


# Per-camera picture fixes (Nathan 2026-10-05, "A: tame the hot spots"; the Short does the same in ffmpeg):
# each camera's measured highlight roll-off (src/boydclips/highlights.py) and Zoom's name label hidden
# (src/boydclips/zoom_label.py), applied to every tile image, cached or live, before grade(). Measured once per
# case on frames of the edit span and kept in <house>/PICTURE.json (the parallel chunk renderers share it).
# Config: output.longform.picture {highlights: {...}, hide_zoom_labels}. The full-court-camera shot is untouched.
_PIC = None


def _nat_tile_ceiling(final):
    """The tile ceiling that grade()'s NAT_LUT lifts to `final` (it brightens the top: 0.94 -> 0.965)."""
    xs = np.linspace(0.5, 1.0, 501)
    n = np.clip((xs - 0.03) / 0.95, 0, 1)
    f = n * 0.8 + n * n * (3 - 2 * n) * 0.2
    ok = xs[f <= final]
    return float(ok.max()) if ok.size else final


def picture_fix():
    global _PIC
    if _PIC is not None:
        return _PIC
    import os
    sys.path.insert(0, str(ROOT / "src"))
    from boydclips import highlights as hl, zoom_label as zl, house_grade as hg
    from boydclips.config import load_config
    pcfg = (load_config().get("output.longform") or {}).get("picture") or {}
    hcfg = hl.cfg_of(pcfg.get("highlights"))
    hide = bool(pcfg.get("hide_zoom_labels", False))
    # picture.grade: short (default) = the Short's common eq on the assembled frame, so each tile's roll-off is
    # pre-inverted through its contrast like the Short's; natural = the 2026-09-30 NAT look (NAT_LUT ceiling)
    gmode = str(pcfg.get("grade", "short")).lower()
    geq = hg.short_common_grade(load_config().get("output.short")) if gmode == "short" else ""
    if gmode == "short":
        hcfg = {**hcfg, "post_contrast": hg.eq_of(geq)["contrast"]}
    try:
        zoom = json.load(open(SCR / "PREP.json", encoding="utf-8"))["steps"]["tiles"]["zoom_tiles"]
    except (OSError, ValueError, KeyError, TypeError):
        zoom = None
    key = {"source": str(PLAN["source"]), "offset": OFFSET, "edit": [E0, E1], "tiles": PLAN["tiles"],
           "zoom_tiles": zoom, "highlights": hcfg, "hide_zoom_labels": hide, "v": 1}
    if gmode == "short":                                    # a record measured for the NAT look is re-measured
        key["grade"] = geq
    path = SCR / "PICTURE.json"
    rec = None
    try:
        old = json.load(open(path, encoding="utf-8"))
        rec = old if old.get("key") == json.loads(json.dumps(key)) else None
    except (OSError, ValueError):
        pass
    if rec is None:
        rec = {"key": key, "highlights": {}, "zoom_labels": []}
        if hcfg["enabled"] or hide:
            times = hl.sample_times([(E0 - OFFSET, E1 - OFFSET)], int(hcfg["samples"]))
            frames = hl.sample_frames(SRC, times, (SW, SH))
            rec["sample_times_s"] = times
            if hcfg["enabled"]:
                if gmode != "short":                        # short: plan_tile pre-inverts through post_contrast
                    hcfg = {**hcfg, "tile_ceiling": _nat_tile_ceiling(float(hcfg["ceiling"]))}
                for who, r in TILE.items():
                    rec["highlights"][who] = hl.public(hl.plan_tile(frames, r, hcfg))
            if zoom:                                        # labels live at the Zoom tile's corner, not the crop's
                rec["zoom_labels"] = zl.detect(frames, [zoom[k] for k in sorted(zoom)], enabled=hide)
            else:
                rec["zoom_labels"] = [{"found": False, "hide": False, "reason": "no Zoom tiles in PREP.json"}]
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    luts = {}
    for who, h_ in rec["highlights"].items():
        if h_.get("filter"):
            luts[who] = hl.luts(h_["knee"], h_["ceiling"], h_["warm"]).T.reshape(256, 1, 3).copy()
    _PIC = {"luts": luts, "boxes": zl.boxes_of(rec["zoom_labels"]), "hide_mapped": zl.hide_mapped,
            "grade": hg.affine(**hg.eq_of(geq)) if gmode == "short" else None, "apply": hg.apply}
    return _PIC


def fix_tile(img, who, crop):
    """picture_fix() on one tile image showing source rect `crop` = (cx, cy, cw, ch)."""
    pic = picture_fix()
    if who not in pic["luts"] and not pic["boxes"]:
        return img
    a = np.asarray(img.convert("RGB"))
    if who in pic["luts"]:
        a = cv2.LUT(a, pic["luts"][who])
    a = pic["hide_mapped"](a, pic["boxes"], crop)
    return Image.fromarray(np.ascontiguousarray(a)).convert("RGBA")


def tile(frame, who, z=1.0, s=None):
    if s is not None and z == 1.0:
        hit = tilecache.get(SRC, OFFSET, who, TILE[who], s)   # cleaned + upscaled once, see tilecache.py
        if hit is not None:
            return fix_tile(hit, who, TILE[who])
    x, y, w, h = TILE[who]
    cw, ch = w / z, h / z
    cx, cy = x + (w - cw) / 2, y + (h - ch) * 0.4
    small = np.ascontiguousarray(np.asarray(frame)[int(cy):int(cy + ch) + 1, int(cx):int(cx + cw) + 1])
    small = cv2.fastNlMeansDenoisingColored(small, None, 3, 3, 5, 13)
    img = Image.fromarray(small).resize((W, H), Image.LANCZOS,
                                        box=(cx - int(cx), cy - int(cy), cx - int(cx) + cw, cy - int(cy) + ch))
    return fix_tile(img.filter(ImageFilter.UnsharpMask(1.6, 80, 3)).convert("RGBA"), who, (cx, cy, cw, ch))


def compose(frame, tr, n):
    if in_fullcam(n):                                        # the court camera fills the Zoom frame: show it whole
        # Existing fullcam exception, unchanged here: no overlay projection or
        # claim that its edge coverage was reviewed by the available-tile fix.
        # 85% crop from the top: cuts Zoom's own "zoom" logo and "187th DC" label off the bottom edge
        small = cv2.fastNlMeansDenoisingColored(np.ascontiguousarray(np.asarray(frame)[0:612, 96:1184]), None, 3, 3, 5, 13)
        return Image.fromarray(small).resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.6, 80, 3)).convert("RGBA")
    parts = layout(tr, n)
    if len(parts) == 1 and not available_camera(parts[0][0]):
        return tile(frame, parts[0][0], parts[0][4], SRC_T[n])
    fr = Image.new("RGBA", (W, H), GROUND + (255,))
    for who, d0, d1, sx, z in parts:
        pw = int(round(d1 - d0))
        if pw > 0:
            available = available_camera(who)
            if available:
                # Counsel can share this camera: preserve its full measured
                # field of view instead of cropping around one tracked face.
                fitted=fit_available_tile(np.asarray(frame),available,pw,H,GROUND)
                fr.paste(Image.fromarray(fitted).convert("RGBA"),(int(round(d0)),0))
                continue
            img = tile(frame, who, 1.0, SRC_T[n])
            fr.paste(img.crop((int(sx), 0, int(sx) + pw, H)), (int(round(d0)), 0))
    if len(parts) > 1:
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
    k = o.get("k", 1.0)
    d.rectangle((0, 0, round(9 * k), h_), fill=ACCENT + (255,))
    d.text((30 * k, 12 * k), main[:int(max(0, s - o["s0"] - 0.15) * 26)], font=F(HEAD, round(48 * k)), fill=INK + (255,))
    d.text((32 * k, 68 * k), sub, font=F(ARCH, round(24 * k), "SemiBold"),
           fill=MUTED + (int(255 * c((s - o["s0"] - 0.6) / 0.3)),))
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


SLAM_SIZE = 110


def is_slam(p):
    """A banner whose payload says "slam": the stakes line slammed in (style B), not typed."""
    return len(p) > 1 and p[1] == "slam"


def draw_slam(fr, o, s):
    """Big red stakes line with a white edge that pops in with a decaying shake - inside its own placed box, so it
    never covers a face (the solver placed it at full size; it only grows into that size)."""
    lt = s - o["s0"]
    e = inout(s, o["s0"], o["dur"], 0.06, 0.3)
    if e <= 0:
        return
    x0, y0, x1, y1 = o["rect"]
    w_, h_ = int(x1 - x0), int(y1 - y0)
    card = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d_ = ImageDraw.Draw(card)
    # a dark plate under the red: red on an orange jumpsuit was unreadable (pizza sequel 2026-10-04)
    d_.rounded_rectangle((0, 0, w_ - 1, h_ - 1), 14, fill=GROUND + (225,))
    d_.text((w_ / 2, h_ / 2), o["p"][0], font=F(HEAD, SLAM_SIZE), fill=ACCENT + (255,), anchor="mm",
            stroke_width=4, stroke_fill=(255, 255, 255, 255))
    z = 0.7 + 0.3 * min(1.0, eob(c(lt / 0.2)))           # grows into its box with a small overshoot, never past it
    if z < 0.999:
        sc = card.resize((max(1, int(w_ * z)), max(1, int(h_ * z))), Image.BILINEAR)
        card = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
        card.alpha_composite(sc, ((w_ - sc.width) // 2, (h_ - sc.height) // 2))
    k = max(0.0, 1 - lt / 0.35)
    dx, dy = int(10 * math.sin(lt * 90) * k), int(7 * math.cos(lt * 70) * k)
    with_shadow(fr, card, (int(x0) + dx, int(y0) + dy), e)


def eob(x):
    x = c(x)
    return 1 + 2.70158 * (x - 1) ** 3 + 1.70158 * (x - 1) ** 2


def draw_banner(fr, o, s):
    if is_slam(o["p"]):
        return draw_slam(fr, o, s)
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
TR = dict(np.load(TRACK_FILE))
PLACED = resolve_overlays(TR)
if ARGS.stage == "plan":
    runs = []
    for n, w_ in enumerate(shot):
        if not runs or runs[-1][0] != w_:
            runs.append([w_, n, n])
        else:
            runs[-1][2] = n
    # the duration on this line is what run_chunks splits into chunks, so it is the RENDERED body (cold span still in,
    # DUR_R), not the final one: with cold_open_omit the final body is shorter and the chunks would stop short of the
    # end of the video, and the finish then cut the omit span from a body that already lacked its last seconds
    print(f"{DUR_R:.1f} s, {len(SEGS)} segments, {len(runs)} shots, two-shots: {sum(r[0] == 'both' for r in runs)}")
    for r in runs:
        print(f"  {r[0]:9s} {r[1] / FPS:6.1f}s  {(r[2] - r[1] + 1) / FPS:5.1f}s  src {SRC_T[r[1]]:.1f}")
    if MUTES:
        print(f"mutes (SAFETY_RULES R3): source {[list(m) for m in MUTES]} -> rendered body (s) "
              f"{[list(m) for m in body_spans(MUTES, SEGS_R, OUT_A_R)]}")
    print("cold open pieces in the rendered body (s):", [(round(out_of_r(a_), 2), round(out_of_r(b_), 2)) for a_, b_ in COLD_PARTS],
          f"| rendered body {DUR_R:.2f} s, final body {DUR:.2f} s")
    _scta = PLAN.get("subscribe_cta") or {}
    if _scta.get("enabled", False):
        # the same test the finish applies, here so `house --stage check` refuses a bad beat BEFORE the whole body
        # renders (knife dxpgWApXbzs 2026-10-12: 5283.0 sat in a trimmed silence; found only after a 25-min render)
        from house_subscribe import placement as _sub_check
        _sa = float(_scta["source_at"])
        if not any(a <= _sa < b for a, b in SEGS):
            sys.exit(f"subscribe_cta source_at {_sa} is not in the kept body (a cut or a trimmed silence) - "
                     "pick a time inside kept speech")
        _g = [(out_of(a), out_of(b)) for a, b in COLD_PARTS + REPLAYS]
        _g += [(o["n0"] / FPS, o["n1"] / FPS) for o in PLACED]
        _g += [(out_of(a), out_of(b)) for a, b, *_ in REPORT]
        _sub_check({**_scta, "at_s": out_of(_sa), "protected_spans": list(_scta.get("protected_spans", [])) + _g},
                   DUR, (W, H))
        print(f"subscribe_cta at body {out_of(_sa):.1f} s of {DUR:.1f} s")
    if os.environ.get("BOYD_CHUNK_IDENTITY") == "1":
        # Only the chunk orchestrator needs the potentially large cache inventory.
        # Ordinary planning/checks keep their existing lightweight plan stage.
        try:
            print("CHUNK_CACHE_V1 " + json.dumps(chunk_cache_identity(), sort_keys=True))
        except (OSError, ValueError, TypeError) as exc:
            # A missing cache prerequisite cannot grant reuse. Legacy rendering remains available.
            print(f"chunk reuse unavailable: {exc}", file=sys.stderr)
    sys.exit()

if ARGS.stage == "video":
    r0, r1 = (0, NF) if ARGS.range is None else (int(ARGS.range[0] * FPS), min(NF, int(ARGS.range[1] * FPS)))
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{SRC_T[r0] - OFFSET:.3f}", "-i", str(SRC),
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    dec_t = SRC_T[r0] - 1 / FPS
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", *VENC, "-pix_fmt", "yuv420p", "-threads", "4",
                            str(SCR / ARGS.out)], stdin=subprocess.PIPE)
    qc, frame = [], None
    video_started = time.monotonic()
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
        if (n - r0 + 1) % (FPS * 10) == 0:
            count = n - r0 + 1
            elapsed = time.monotonic() - video_started
            print(f"progress video {ARGS.out}: {count}/{r1-r0} frames, "
                  f"{count / max(elapsed, .001):.1f} fps, source {s:.2f}", flush=True)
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
    if MUTES:
        print(f"mutes (SAFETY_RULES R3): no caption inside body (s) {[list(m) for m in body_spans(MUTES, SEGS, OUT_A)]}")
    print("caption lines:", write_ass(SCR / "body.ass"))
    sys.exit()


def _media_dur(path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        sys.exit(f"timeline: could not read the duration of {path}")


# the case-file intro plays this much faster than it was made (Nathan: "speed up the motion video a tad" -> 1.07;
# 2026-10-04: "the voice is a little slow" -> 1.12; atempo keeps the pitch)
INTRO_SPEED = 1.12
OUTRO_S = 6.6                              # the outro's length (the finish renders it; the timeline checks it)


def replay_inserts():
    """Each replay as it lands in the finished body: (insert point in the replay-less body, clip start, clip end,
    rewind length, inserted length). The insert goes right after the moment ends."""
    out = []
    for a, b in REPLAYS:
        ya, yb = out_of(a), out_of(b)
        rw = min(REWIND_SRC, yb - ya) / REWIND_SPEED
        out.append((yb, ya, yb, rw, rw + (yb - ya)))
    return out


def body_with_replays(src: Path, dst: Path) -> float:
    """dst = src with every replay spliced in after its moment: a VHS-style rewind over the moment's last seconds
    (reversed, 3x, desaturated, '<< REWIND'), then the moment again, slightly closer, tagged 'REPLAY'. Captions,
    graphics and the mix come from the finished body itself. Returns dst's length."""
    ins = replay_inserts()
    fdir = SCR / "fonts"
    fdir.mkdir(exist_ok=True)
    if not (fdir / "consolab.ttf").is_file():
        shutil.copy("C:/Windows/Fonts/consolab.ttf", fdir / "consolab.ttf")
    tag = ("drawbox=x=96:y=84:w={w}:h=76:color={c}:t=fill,"
           "drawtext=fontfile=fonts/consolab.ttf:text='{t}':x=120:y=98:fontsize=50:fontcolor=white")
    pieces, k, prev = [], 0, 0.0
    n_in = 1 + 2 * len(ins) + len(ins)
    graph = [f"[0:v]split={n_in}" + "".join(f"[v{i}]" for i in range(n_in)),
             f"[0:a]asplit={n_in}" + "".join(f"[a{i}]" for i in range(n_in))]
    for x, ya, yb, rw, _ in ins:
        graph.append(f"[v{k}]trim=start={prev:.3f}:end={x:.3f},setpts=PTS-STARTPTS[pv{k}];"
                     f"[a{k}]atrim=start={prev:.3f}:end={x:.3f},asetpts=PTS-STARTPTS[pa{k}]")
        pieces.append(k)
        k += 1
        r0 = yb - rw * REWIND_SPEED
        graph.append(f"[v{k}]trim=start={r0:.3f}:end={yb:.3f},setpts=PTS-STARTPTS,reverse,"
                     f"setpts=PTS/{REWIND_SPEED},fps={FPS},eq=saturation=0.45:contrast=1.08,noise=alls=14:allf=t,"
                     + tag.format(w=350, t="<< REWIND", c="0x15181D@0.85") + f"[pv{k}];"
                     f"[a{k}]atrim=start={r0:.3f}:end={yb:.3f},asetpts=PTS-STARTPTS,areverse,atempo=2.0,atempo=1.5,"
                     f"volume=0.3[pa{k}]")
        pieces.append(k)
        k += 1
        graph.append(f"[v{k}]trim=start={ya:.3f}:end={yb:.3f},setpts=PTS-STARTPTS,crop=iw/1.06:ih/1.06,"
                     f"scale={W}:{H},setsar=1," + tag.format(w=250, t="REPLAY", c="0xD42B2B@0.92") + f"[pv{k}];"
                     f"[a{k}]atrim=start={ya:.3f}:end={yb:.3f},asetpts=PTS-STARTPTS[pa{k}]")
        pieces.append(k)
        k += 1
        prev = x
    graph.append(f"[v{k}]trim=start={prev:.3f},setpts=PTS-STARTPTS[pv{k}];"
                 f"[a{k}]atrim=start={prev:.3f},asetpts=PTS-STARTPTS[pa{k}]")
    pieces.append(k)
    graph.append("".join(f"[pv{i}][pa{i}]" for i in pieces) + f"concat=n={len(pieces)}:v=1:a=1[v][a]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-filter_complex", ";".join(graph),
                    "-map", "[v]", "-map", "[a]", *VENC,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "384k", str(dst)], check=True, cwd=str(SCR))
    want = DUR + sum(x[4] for x in ins)
    got = _media_dur(dst)
    if abs(got - want) > 0.5:
        sys.exit(f"finish: the body with replays is {got:.2f} s, expected {want:.2f} s")
    return got


def write_timeline(final: Path, sting: Path) -> Path:
    """<final>.timeline.json: where each part sits in the finished video and, for the body, which source second
    each body second shows - so the watch-back (tools/house_watch.py) can say what a frame is and send notes back to
    the plan in source seconds. Measured from the files that went into the final concat."""
    if COLD_CLIP:
        cold = _media_dur(COLD_CLIP)
    elif len(COLD_PARTS) > 1 and (SCR / "cold_open.mkv").is_file():
        # the spliced cold open as the finish concatenated it: its pieces are cut on frames, and the games file is
        # 10.333 s where the plan's pieces add up to 10.25 s, which put every body time 0.08 s early (2026-10-12)
        cold = _media_dur(SCR / "cold_open.mkv")
    else:
        cold = sum(out_of_r(b_) - out_of_r(a_) for a_, b_ in COLD_PARTS)
    sting_s = _media_dur(sting)
    intro_s = (_media_dur(SCR / "casefile_intro.mp4") / INTRO_SPEED if INTRO_ENABLED else 0.)   # the finish plays the intro at INTRO_SPEED
    total = _media_dur(final)
    b0 = cold + sting_s + intro_s
    # the flow joins (tools/house_joins.py) overlap the parts: the spans and the body's start (its t = 0, under the
    # card) come from the marks the finish recorded next to the file; without them the parts were concatenated
    try:
        _jr = json.load(open(final.with_name(final.name + ".joins.json")))
    except (OSError, ValueError):
        _jr = {}
    J = _jr.get("marks") if isinstance(_jr, dict) and _jr.get("mode") == "flow" else None
    if J:
        b0 = J["body_start"]
    # the parts must add up to the file: a video rendered from another version of the plan (another cold open,
    # body length or intro) does not, and its timeline would point every note at the wrong second (audit 2026-10-03)
    ins = replay_inserts()
    body_s = DUR + sum(x[4] for x in ins)
    if abs(total - (b0 + body_s) - OUTRO_S) > 0.35:
        sys.exit(f"timeline: {final.name} is {total:.2f} s but this plan's parts make {b0 + body_s + OUTRO_S:.2f} s - "
                 "it was rendered from another version of the plan; re-render it")

    def shifted(bt):                         # body time in the replay-less body -> body time in the finished body
        return bt + sum(x[4] for x in ins if x[0] <= bt)
    runs = []
    for n, w_ in enumerate(shot):
        if not runs or runs[-1][0] != w_:
            runs.append([w_, n, n])
        else:
            runs[-1][2] = n
    parts_ = {"cold_open": [0.0, round(cold, 3)], "sting": [round(cold, 3), round(cold + sting_s, 3)],
              "intro": [round(cold + sting_s, 3), round(b0, 3)], "body": [round(b0, 3), round(b0 + body_s, 3)],
              "outro": [round(b0 + body_s, 3), round(total, 3)]}
    if J:
        parts_.update({k: v for k, v in house_joins.parts(J).items() if k in ("cold_open", "sting", "intro")})
    rec = {"final": str(final), "plan_sha256": plan_stamp(), "total_s": round(total, 3), "parts": parts_,
           "joins": {"mode": "flow", "marks": {k: round(v, 3) for k, v in J.items() if isinstance(v, float)}}
           if J else {"mode": "concat"},
           "cold_open_src": list(COLD) if len(COLD_PARTS) == 1 else [list(x) for x in COLD_PARTS],
           # body second -> source second, every half second of the body (replays are listed in "inserts")
           "body_src": [[round(shifted(i / FPS), 2), round(float(SRC_T[i]), 2)] for i in range(0, NF, FPS // 2)],
           "shots": [[round(b0 + shifted(r[1] / FPS), 2), round(b0 + shifted(r[2] / FPS) + 1 / FPS, 2), r[0]]
                     for r in runs],
           # [video start, video end, source a, source b, "replay"]: the rewind + the moment again
           "inserts": []}
    # SAFETY_RULES R3: where each silenced span sits in the finished video - in the body, in the cold open (cut from
    # the rendered body) and in each replay's rewind and repeat - so a check can measure it there
    mb_ = body_spans(MUTES, SEGS, OUT_A)
    hits = []
    for oa, ob in mb_:
        edges = [oa] + sorted(x[0] for x in ins if oa < x[0] < ob) + [ob]
        hits += [(b0 + shifted(p), b0 + shifted(p) + (q - p)) for p, q in zip(edges, edges[1:])]
    if not COLD_CLIP:                                # a cold_open_clip is not cut from the body
        acc_c = 0.0
        for pa, pb in [(out_of_r(a_), out_of_r(b_)) for a_, b_ in COLD_PARTS]:
            for ma, mb in body_spans(MUTES, SEGS_R, OUT_A_R):
                lo, hi = max(ma, pa), min(mb, pb)
                if hi > lo:
                    hits.append((acc_c + lo - pa, acc_c + hi - pa))
            acc_c += pb - pa
    acc = 0.0
    for x, (ra, rb) in zip(ins, REPLAYS):            # each insert starts after the earlier ones it follows
        st = b0 + x[0] + acc
        rec["inserts"].append([round(st, 3), round(st + x[4], 3), ra, rb, "replay"])
        r0 = x[2] - x[3] * REWIND_SPEED
        for ma, mb in mb_:
            lo, hi = max(ma, r0), min(mb, x[2])          # the rewind plays [r0, yb] backwards at REWIND_SPEED
            if hi > lo:
                hits.append((st + (x[2] - hi) / REWIND_SPEED, st + (x[2] - lo) / REWIND_SPEED))
            lo, hi = max(ma, x[1]), min(mb, x[2])        # then the moment [ya, yb] again
            if hi > lo:
                hits.append((st + x[3] + lo - x[1], st + x[3] + hi - x[1]))
        acc += x[4]
    rec["mutes"] = {"rule": "SAFETY_RULES R3: the scorer's mute_spans, widened to whole words, silenced; no caption "
                            "or page word from inside them",
                    "source_s": [list(m) for m in MUTES],
                    "video_s": [[round(a_, 3), round(b_, 3)] for a_, b_ in sorted(hits)]}
    out = final.with_name(final.name + ".timeline.json")
    out.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return out


if ARGS.stage == "timeline":                 # for a video rendered before the finish wrote it
    try:                                     # the layers it was finished with must be this plan's
        _lay = json.load(open(SCR / "layers.json"))
    except (OSError, ValueError):
        sys.exit(f"timeline: no {SCR / 'layers.json'} - cannot tell which plan {ARGS.out} was rendered from")
    if not isinstance(_lay, dict) or _lay.get("plan_sha256") != plan_stamp():
        sys.exit(f"timeline: {ARGS.out} was rendered from another version of the plan; re-render it")
    sys.path.insert(0, str(ROOT / "src"))
    from boydclips.house import brand_assets  # noqa: E402
    print("timeline:", write_timeline(SCR / ARGS.out, brand_assets()["sting"]))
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


# the silence starts MUTE_GUARD_S before a span and ends that much after it, then a MUTE_RAMP_S ramp: the AAC passes
# (the body, the cold-open cut, the delivery encode) delay and smear each edge by a few ms, and without the guard the
# games render still peaked at -30 dBFS in the first 10 ms of a span (2026-10-12 measurement)
MUTE_GUARD_S, MUTE_RAMP_S = 0.025, 0.03


def silence(x, spans):
    """x (mono float at SR) with each (a, b) of its own seconds at zero (SAFETY_RULES R3), widened by MUTE_GUARD_S
    each side, with a MUTE_RAMP_S ramp just outside so the mute does not click. The spans stay exactly zero."""
    r = int(SR * MUTE_RAMP_S)
    for a_, b_ in spans:
        a_, b_ = a_ - MUTE_GUARD_S, b_ + MUTE_GUARD_S
        i0, i1 = max(0, int(math.floor(a_ * SR))), min(len(x), int(math.ceil(b_ * SR)))
        if i1 <= i0:
            continue
        lo, hi = max(0, i0 - r), min(len(x), i1 + r)
        x[lo:i0] *= np.linspace(1, 0, i0 - lo, endpoint=False, dtype=np.float32)
        x[i1:hi] *= np.linspace(0, 1, hi - i1, endpoint=False, dtype=np.float32)
        x[i0:i1] = 0
    return x


sys.path.insert(0, str(ROOT / "src"))
from boydclips.house import brand_assets  # noqa: E402

try:                                         # the sting, the TTT logo and the sound effects must all be there
    BRAND = brand_assets()
except Exception as exc:  # noqa: BLE001 - any reason the brand is missing stops the render, named
    sys.exit(f"finish: {type(exc).__name__}: {exc}")
STING = BRAND["sting"]
if not ARGS.parts:
    sys.exit("finish: no --parts given (run_chunks passes the rendered parts)")
if INTRO_ENABLED and not (SCR / "casefile_intro.mp4").is_file():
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
# Optional single subscribe animation, composited in this existing encode.
# The editor selects source_at and a face-free position in the plan.
_sub_cfg = PLAN.get("subscribe_cta")
if _sub_cfg and _sub_cfg.get("enabled", False):
    from house_subscribe import placement as _sub_placement, add_to_composition as _sub_comp
    _source_at = float(_sub_cfg["source_at"])
    if not any(a <= _source_at < b for a, b in SEGS):
        sys.exit("subscribe_cta source_at is not in the kept body")
    _guard = [(out_of(a), out_of(b)) for a, b in COLD_PARTS + REPLAYS]
    if OMIT:
        _guard.append((out_of(OMIT[0]), out_of(OMIT[1])))
    _guard += [(o["n0"] / FPS, o["n1"] / FPS) for o in PLACED]
    _guard += [(out_of(a), out_of(b)) for a, b, *_ in REPORT]
    _cfg = {**_sub_cfg, "at_s": out_of(_source_at),
            "protected_spans": list(_sub_cfg.get("protected_spans", [])) + _guard}
    _selected = _sub_placement(_cfg, DUR, (W, H))
    cur = _sub_comp(cmd, chain, cur, len(LAY) + 1,
                    ROOT / "assets" / "subscribe-bell.mov", _selected)
chain.append(f"[{cur}]subtitles=body.ass:fontsdir=fonts[vout]")
cmd += ["-filter_complex", ";".join(chain), "-map", "[vout]", *VENC,
        "-pix_fmt", "yuv420p", "full_video.mp4"]
subprocess.run(cmd, check=True, cwd=str(SCR))

parts_ = []
for a_, b_ in SEGS:
    x = load(SRC, a_ - OFFSET, b_ - OFFSET)[: int(round((b_ - a_) * FPS)) * SR // FPS]
    f = int(SR * 0.025)
    x[:f] *= np.linspace(0, 1, f)
    x[-f:] *= np.linspace(1, 0, f)
    parts_.append(x)
speech_ = np.concatenate(parts_)
# SAFETY_RULES R3: the mute spans are silenced before any cleanup or levelling sees them (the body as rendered, cold
# span still in, so the cold open cut from it is muted too), and once more in the final mix below so no effect or
# filter tail sounds inside them
MUTE_BODY = body_spans(MUTES, SEGS, OUT_A)
if MUTE_BODY:
    speech_ = silence(speech_, MUTE_BODY)
    print(f"mutes (SAFETY_RULES R3): {len(MUTE_BODY)} span(s) silenced, body s {[list(m) for m in MUTE_BODY]} "
          f"(source {[list(m) for m in MUTES]})")
# per-speaker cleanup of the body speech before it is levelled (src/boydclips/audio_clean.py; Nathan 2026-10-05
# "the audio good when it sucks"): the bad mic's spans are repaired and the speakers evened, kept only when measured
# better. Speaker spans are the caption words' labels mapped to body time. output.longform.audio_clean in the config.
try:
    from boydclips import audio_clean as _ac  # noqa: E402
    from boydclips.config import load_config as _load_cfg  # noqa: E402
    _ac_cfg = dict(_load_cfg().get("output.longform.audio_clean") or {})
except Exception as exc:  # noqa: BLE001 - a missing config means no cleanup, said out loud
    _ac_cfg = {}
    print(f"audio clean: config unavailable ({exc}) - skipped")
if _ac_cfg.get("enabled", False):
    _spans = _ac.spans_from_words([{"t": out_of(x_["t"]), "e": out_of(x_["e"]), "speaker": x_["label"]}
                                   for x_ in twords if E0 <= x_["t"] < E1])
    speech_, _ac_rec = _ac.process(speech_, SR, _spans, {k: v for k, v in _ac_cfg.items() if k != "enabled"})
    speech_ = np.ascontiguousarray(speech_[:, 0] if speech_.ndim == 2 else speech_, np.float32)
    json.dump(_ac.summary(_ac_rec), open(SCR / "audio_clean.json", "w"), indent=1, default=str)
    print(f"audio clean: {'KEPT' if _ac_rec.get('kept') else 'not used'} - {_ac_rec.get('reason')}")
np.concatenate([speech_, np.zeros(SR * 3, np.float32)]).tofile(SCR / "full_speech.f32")
mix = np.frombuffer(subprocess.run(
    ["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(SCR / "full_speech.f32"),
     "-af", "dynaudnorm=f=200:g=5:p=0.9:m=8,loudnorm=I=-14:TP=-2", "-ar", str(SR), "-f", "f32le", "-"],
    capture_output=True, check=True).stdout, np.float32).copy()
if mix.size < int(SR * DUR):
    sys.exit(f"finish: the speech mix is {mix.size / SR:.1f} s, the body {DUR:.1f} s")


def add(x, at, vol):
    x = x / (np.abs(x).max() + 1e-6)
    i = int(at * SR)
    if 0 <= i < len(mix):
        mix[i:i + len(x)] += x[: len(mix) - i] * vol


# effects softened (house_trim.soft); every level below is ~3.7 dB under the 2026-09-29 ones (Nathan 2026-09-30)
V2 = {k: house_trim.soft(load(BRAND["sfx"] / f"{k}.mp3"), SR) for k in ("sfx_whoosh", "sfx_boom", "sfx_key", "sfx_paper")}


def ticks(at, text, rate=26, vol=0.023):
    for i in range(0, len(text), 2):
        if text[i] != " ":
            add(V2["sfx_key"], at + i / rate, vol)


for g in GROUPS:
    for j_, i in enumerate(g):
        add(V2["sfx_paper"], out_of(REPORT[i][0] - 0.35), 0.065)
    add(V2["sfx_whoosh"], out_of(REPORT[g[-1]][1] + 0.1), 0.039)
for n in range(1, NF):                                      # a breath of air as the two-shot slides
    if shot[n] != shot[n - 1] and "both" in (shot[n], shot[n - 1]):
        add(V2["sfx_whoosh"], n / FPS, 0.02)
for o in PLACED:
    at = o["n0"] / FPS
    if o["kind"] == "tag":
        ticks(at + 0.15, o["p"][1])
    elif o["kind"] == "brackets":
        ticks(at + 0.3, o["p"][1])
    elif o["kind"] == "popup":
        add(V2["sfx_whoosh"], at, 0.039)
        ticks(at + 0.2, o["p"][0], rate=24)
    elif o["kind"] == "banner" and is_slam(o["p"]):       # slammed: a heavier boom, no typewriter
        add(V2["sfx_boom"], at, 0.22)
    elif o["kind"] == "banner":
        add(V2["sfx_boom"], at, 0.13)
        ticks(at, o["p"][0])
# the whole body mix (speech + effects) to -14 LUFS by one measured gain: single-pass loudnorm on the speech alone
# left the jumpsuit mix at -14.7, and the limiter's auto-level then lifted the body to -12.5/-13.2 LUFS (2026-09-30;
# the approved nurse render measured -14.2)
body_lufs = lufs(mix[: int(SR * DUR)])
mix *= np.float32(10 ** ((-14.0 - body_lufs) / 20))
print(f"body mix {body_lufs:.1f} LUFS -> -14.0 (gain {-14.0 - body_lufs:+.1f} dB)")
if MUTE_BODY:
    mix = silence(mix, MUTE_BODY)
mix[: int(SR * DUR)].astype(np.float32).tofile(SCR / "full.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCR / "full_video.mp4"), "-f", "f32le", "-ar", str(SR),
                # level=disabled: alimiter's default auto-level added +1.5 dB of makeup gain after the -14 LUFS mix
                # (the jumpsuit body measured -12.5 LUFS out of a -14.0 mix, 2026-09-30)
                "-ac", "1", "-i", str(SCR / "full.f32"), "-af", "alimiter=limit=0.84:level=disabled",
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "384k", "-ac", "2", "-shortest", str(SCR / "full_body.mp4")], check=True)

# cold open pieces in the body as rendered (cold span still in); then, for a plan with cold_open_omit, the span is cut out
# of the body and the timeline becomes the final body's (Nathan 2026-10-10: the cold-open line is not replayed)
COLD_BODY = SCR / "full_body.mp4"
COLD_PIECES = [(out_of_r(a_), out_of_r(b_)) for a_, b_ in COLD_PARTS]


def cut_omit_from_body():
    """full_body.mp4 without the OMIT span (frame-exact video, 25 ms audio fades at the join); SEGS, SRC_T, NF, DUR,
    OUT_A and the per-frame shot list become the final body's. The untouched body stays as full_body_uncut.mp4."""
    global COLD_BODY, twords, SEGS, SRC_T, NF, DUR, OUT_A, shot
    tw_f, segs_f = _timeline(CUTS_ALL)
    require_house_plan(PLAN, creative_direction(), actual_body_windows=[[a, b] for a, b in segs_f])
    unc = SCR / "full_body_uncut.mp4"
    shutil.copy2(SCR / "full_body.mp4", unc)
    COLD_BODY = unc
    st_f, nf_f, dur_f, oa_f = _frames(segs_f)
    n_cut = NF - nf_f
    if n_cut <= 0:
        sys.exit(f"finish: cold_open_omit {OMIT} removes nothing from the body")
    fa = int(round(out_of(OMIT[0]) * FPS))
    fb = fa + n_cut
    t0, t1 = fa / FPS, fb / FPS
    fd = 0.025
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(unc), "-filter_complex",
                    f"[0:v]split[v0][v1];[v0]trim=end_frame={fa},setpts=PTS-STARTPTS[va];"
                    f"[v1]trim=start_frame={fb},setpts=PTS-STARTPTS[vb];[va][vb]concat=n=2:v=1:a=0[v];"
                    f"[0:a]asplit[a0][a1];[a0]atrim=end={t0:.4f},asetpts=PTS-STARTPTS,afade=t=out:st={max(0, t0 - fd):.4f}:d={fd}[aa];"
                    f"[a1]atrim=start={t1:.4f},asetpts=PTS-STARTPTS,afade=t=in:d={fd}[ab];[aa][ab]concat=n=2:v=0:a=1[a]",
                    "-map", "[v]", "-map", "[a]", *VENC,
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "384k", str(SCR / "full_body.mp4")], check=True)
    got = _media_dur(SCR / "full_body.mp4")
    if abs(got - dur_f) > 0.25:
        sys.exit(f"finish: the body without the omitted cold open is {got:.2f} s, expected {dur_f:.2f} s")
    shot = shot[:fa] + shot[fb:]
    twords, SEGS, SRC_T, NF, DUR, OUT_A = tw_f, segs_f, st_f, nf_f, dur_f, oa_f
    print(f"cold open {OMIT} cut out of the body: -{n_cut / FPS:.1f} s -> {DUR:.1f} s")


if OMIT:
    cut_omit_from_body()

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

# outro: first the question (Nathan: "an outro asking if you would agree wit da judge"), then the logo fades up
Q_S, OUT_S = 3.4, OUTRO_S
big = Image.open(LOGO).convert("RGBA")
big = big.resize((760, int(big.height * 760 / big.width)), Image.LANCZOS)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30",
                        "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(OUT_S),
                        *VENC, "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-b:a", "384k", str(SCR / "outro.mp4")],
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
BODY_FILE = SCR / "full_body.mp4"
if REPLAYS:
    BODY_FILE = SCR / "full_body_rp.mp4"
    print(f"replays: {len(REPLAYS)} spliced in -> {BODY_FILE.name} ({body_with_replays(SCR / 'full_body.mp4', BODY_FILE):.1f} s)")
BODY_END = _media_dur(BODY_FILE) - 0.5
# the case-file intro to the body's level by one measured gain (a single-pass loudnorm left it 1.5-2.5 LU quieter
# than the body on both builds, so the level jumped when the hearing started)
def intro_out_lufs(gain):
    """Loudness of the intro's audio exactly as the final chain plays it (tempo, gain, limiter)."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(INTRO if INTRO_ENABLED else BODY_FILE), "-vn", "-af",
                        f"atempo={INTRO_SPEED},volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled,ebur128", "-f", "null",
                        "-"], capture_output=True, text=True, errors="replace")
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr or "")
    if r.returncode or not m:
        sys.exit(f"finish: could not measure the intro's loudness (rc {r.returncode})")
    return float(m[-1])


intro_gain = 0.
if INTRO_ENABLED:
    intro_gain0 = intro_gain = -14.0 - lufs(load(SCR / "casefile_intro.mp4"))
    for _ in range(2):                         # the limiter eats part of a big gain (music + booms): measure the output
        intro_gain += -14.0 - intro_out_lufs(intro_gain)
    # ... but never more than 2 dB past the plain gain: past that the limiter only flattens the booms (jumpsuit: +5.7 dB
    # measured -16.1, +7.7 about -14.8, +9.0 reached -14.0 by limiting the effects ~9 dB)
    intro_gain = min(intro_gain, intro_gain0 + 2.0)
    print(f"intro gain {intro_gain:+.1f} dB -> {intro_out_lufs(intro_gain):.1f} LUFS (body -14.0)")

# cold open (from the finished body) -> sting -> case-file intro -> body -> outro
if COLD_CLIP:
    # a finished cold open made for this case (a narrated open, Nathan 2026-10-05), played as it is
    if not COLD_CLIP.is_file():
        sys.exit(f"cold open: cold_open_clip {COLD_CLIP} is missing")
    c0, c1 = 0.0, _media_dur(COLD_CLIP)
    cold_in = ["-i", str(COLD_CLIP)]
elif len(COLD_PARTS) == 1:
    c0, c1 = COLD_PIECES[0]
    cold_in = ["-ss", f"{c0:.3f}", "-to", f"{c1:.3f}", "-i", str(COLD_BODY)]
else:
    # each piece cut from the finished body, a 30 ms audio fade at every join so the hard cuts don't click
    pieces = COLD_PIECES
    args, chains, cat = [], [], ""
    for i, (pa, pb) in enumerate(pieces):
        args += ["-ss", f"{pa:.3f}", "-to", f"{pb:.3f}", "-i", str(COLD_BODY)]
        chains.append(f"[{i}:v]fps=30,format=yuv420p,setsar=1[cv{i}];[{i}:a]aformat=sample_rates=48000:channel_layouts="
                      f"stereo,afade=t=in:d=0.03,afade=t=out:st={pb - pa - 0.03:.3f}:d=0.03[ca{i}]")
        cat += f"[cv{i}][ca{i}]"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args, "-filter_complex",
                    ";".join(chains) + f";{cat}concat=n={len(pieces)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
                    *VENC, "-c:a", "pcm_s16le",
                    str(SCR / "cold_open.mkv")], check=True)
    c0, c1 = 0.0, sum(pb - pa for pa, pb in pieces)
    cold_in = ["-i", str(SCR / "cold_open.mkv")]
# How the parts join (config house.joins, tools/house_joins.py). "flow" (Nathan approved it 2026-10-12: "okay and yeah
# it looks better"): the sting starts under the cold open's fade, the narration under the sting's tail, Boyd's first
# word 0.38 s after the narration's last, and the card dissolves into the hearing as she speaks. "concat": the plain
# concat below, exactly as before (house_intro.py then makes the intro as before too).
try:
    JOINS = house_joins.mode()
except ValueError as exc:
    sys.exit(f"finish: {exc}")
try:
    INTRO_REC = json.load(open(SCR / "casefile_intro.json")) if INTRO_ENABLED else None
except (OSError, ValueError):
    INTRO_REC = {}
if INTRO_ENABLED:
    _made_for = (INTRO_REC.get("joins") if INTRO_REC.get("intro_sha256") == hashlib.sha256(INTRO.read_bytes()).hexdigest()
                 else None) or "concat"                # an intro without its record was made before the flow
    if _made_for != JOINS:
        sys.exit(f"finish: {INTRO.name} was made for house.joins {_made_for!r}, the config says {JOINS!r} - run "
                 "tools/house_intro.py again")
JOIN = None
if JOINS == "flow":
    # the cold open as the finish plays it (the spliced one is cut on frames: measured, as write_timeline does)
    COLD_S = _media_dur(SCR / "cold_open.mkv") if not COLD_CLIP and len(COLD_PARTS) > 1 else c1 - c0
    # its picture stops before a caption line whose words it never plays (the captions start such a line at the cut,
    # so this is a guard); in the body as rendered, as COLD_PIECES are (an omit has moved out_of to the final body)
    _hold = None if COLD_CLIP else house_joins.cold_hold(
        [(out_of_r(max(a_, E0)), out_of_r(min(we_, E1))) for (a_, b_, _), we_ in zip(subs, SUB_WORD_END)
         if b_ > E0 and a_ < E1], COLD_PIECES)
    try:
        JOIN = house_joins.plan(COLD_S, _media_dur(STING), _media_dur(BODY_FILE),
                                house_joins.first_sound(load(BODY_FILE, 0.0, 3.0), SR), INTRO_REC, INTRO_SPEED, _hold)
    except ValueError as exc:
        sys.exit(f"finish: {exc}")
    print("joins (flow):", {k: round(v, 3) for k, v in JOIN.items() if isinstance(v, float)})
# The upload encode (Nathan 2026-10-05: "i would like highest bit rate ofc"): every pass above is a near-lossless
# CRF 10 veryfast intermediate and this is the one high-quality encode, from output.longform.delivery
# (render.delivery_encode_args: slow, High, CRF, closed 2 s GOP, BT.709). A delivery size other than W x H adds a
# lanczos scale after the concat (2560x1440 is off by default).
from boydclips import render as _render  # noqa: E402
from boydclips.config import load_config as _load_config  # noqa: E402
LF_DELIVERY = {**_render.DELIVERY_DEFAULTS, **(_load_config().get("output.longform.delivery") or {})}
LF_W, LF_H = int(LF_DELIVERY.get("width") or W), int(LF_DELIVERY.get("height") or H)
LF_SCALE = "" if (LF_W, LF_H) == (W, H) else f";[v]scale={LF_W}:{LF_H}:flags={LF_DELIVERY['scale_flags']},setsar=1[vd]"
FINAL_GRAPH = (house_joins.graph(JOIN, bug_xy=(BX, BY), body_fade_at=BODY_END, intro_gain_db=intro_gain)
               if JOIN is not None else
                "[0:v]fps=30,format=yuv420p,setsar=1,fade=t=out:st=%.3f:d=0.25[v0];"
                "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,afade=t=out:st=%.3f:d=0.25[a0];"
                "[1:v]scale=1920:1080,fps=30,format=yuv420p,setsar=1[v1];"
                "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
                "[2:v][5:v]overlay=%d:%d,fade=t=out:st=%.3f:d=0.5:color=0x15181D,fps=30,format=yuv420p,setsar=1[v2];"
                "[2:a]afade=t=out:st=%.3f:d=0.5,aformat=sample_rates=48000:channel_layouts=stereo[a2];"
                "[4:v]fps=30,format=yuv420p,setsar=1[v4];[4:a]aformat=sample_rates=48000:channel_layouts=stereo[a4];"
                % (c1 - c0 - 0.25, c1 - c0 - 0.25, BX, BY, BODY_END, BODY_END)
                + (("[3:v]setpts=PTS/%s,fps=30,format=yuv420p,setsar=1[v3];"
                    "[3:a]atempo=%s,volume=%.2fdB,alimiter=limit=0.84:level=disabled,aresample=48000,"
                    "aformat=sample_rates=48000:channel_layouts=stereo[a3];"
                    "[v0][a0][v1][a1][v3][a3][v2][a2][v4][a4]concat=n=5:v=1:a=1[v][a]"
                    % (INTRO_SPEED, INTRO_SPEED, intro_gain)) if INTRO_ENABLED else
                    "[v0][a0][v1][a1][v2][a2][v4][a4]concat=n=4:v=1:a=1[v][a]"))


def _final_cmd(enc):
    return ["ffmpeg", "-loglevel", "error", "-y", *cold_in,
                "-i", str(STING), "-i", str(BODY_FILE), "-i", str(INTRO if INTRO_ENABLED else BODY_FILE),
                "-i", str(SCR / "outro.mp4"), "-i", str(SCR / "ttt_bug.png"),
                "-filter_complex", FINAL_GRAPH + LF_SCALE,
                "-map", "[vd]" if LF_SCALE else "[v]", "-map", "[a]", *_render.delivery_encode_args(LF_DELIVERY, FPS, enc),
                "-c:a", "aac", "-b:a", str(LF_DELIVERY["audio_bitrate"]), "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(SCR / ARGS.out)]


LF_ENCODER = _render.run_delivery(_final_cmd, LF_DELIVERY)
(SCR / (ARGS.out + ".joins.json")).write_text(json.dumps({"mode": JOINS, "marks": JOIN}, indent=1, default=str),
                                              encoding="utf-8")

print("done", SCR / ARGS.out, f"[{LF_ENCODER}]", f"cold open {c1 - c0:.1f}s + sting + intro + body {DUR:.1f}s")
print("timeline:", write_timeline(SCR / ARGS.out, STING))
