"""House-style case-file intro (the evidence-desk look Nathan approved 2026-09-29), driven by the case's
EDIT_PLAN.json "intro" block. It prepares its own assets in the case's house/ folder: the narration, its word times,
the background clip, the stills and the face position.

The narration is either intro "vo_file" (preferred): a finished take - Nathan records the line and converts it with
ElevenLabs speech-to-speech - as a path absolute or relative to the house folder, copied to vo_intro.mp3; or, without
it, ElevenLabs text-to-speech of vo_script, made only with --approve-voice.

Every line on screen must come from the hearing or a record (house_plan checks sources); the tag shows the
defendant's real name only when "name_verified" is true (Nathan: "put their actual name"), otherwise THE DEFENDANT.

  python tools/house_intro.py --plan out/review/<case>_house/EDIT_PLAN.json [--approve-voice]

Asset cache (intro_assets.json): each prepared asset records the fingerprint of the plan fields it was made from, and
is remade when they change - a corrected vo_script must never play the old narration (2026-09-30 review). A vo_file
take is fingerprinted by its bytes. The TTS narration is the only paid asset: it is (re)generated only with
--approve-voice (without it the tool prints the character count and exits 4). Either way the old take is kept as
vo_intro.<stamp>.mp3 and the word times are always remade with a new take. A TTS narration made before fingerprints is
adopted only when its own transcription (vo_words.json) matches the script. The footage assets (background clip,
stills) are cheap and are simply remade from the source.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import time
from pathlib import Path as _P

_ap = argparse.ArgumentParser()
_ap.add_argument("--plan", required=True)
_ap.add_argument("--approve-voice", action="store_true",
                 help="allow the ElevenLabs call when the narration must be (re)generated (spends credits)")
_A = _ap.parse_args()
_PLAN_PATH = _P(_A.plan).resolve()
import json
import math
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

PLAN = json.load(open(_PLAN_PATH, encoding="utf-8"))
if PLAN.get("opening"):
    print("case-file intro omitted: this plan chose its opening for the story")
    sys.exit(0)
IN = PLAN["intro"]
REPO = _P("C:/Users/natha/Projects/boyd-clips")
# FLOW PROTOTYPE (thumbfirst/intro_fast): the narration may start PRE s before the picture (a J-cut over the sting
# tail) and the intro ends TAIL s after the last narrated word with no fade to black (the assembly dissolves it into
# the body). Audio is written with that pre-roll to intro_audio.wav.
PRE = float(os.environ.get("INTRO_PRE", "1.04"))
TAIL = float(os.environ.get("INTRO_TAIL", "0.95"))
os.chdir(_PLAN_PATH.parent)                               # every asset below is read / written in the case's house/
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "src"))
from boydclips.house import brand_assets  # noqa: E402
from house_trim import soft  # noqa: E402

try:                                                      # every sound effect and the music bed must be there
    SFX = brand_assets()["sfx"]
except Exception as _exc:  # noqa: BLE001 - named and fatal: the intro never renders without its sound
    sys.exit(f"house_intro: {type(_exc).__name__}: {_exc}")
VOICE_ID = IN.get("voice_id", "cjVigY5qzO86Huf0OWal")   # ElevenLabs "Eric" (Nathan 2026-10-01: "the regular v4 voice ... better")
VO_MODEL = "eleven_v4"                                    # one take, as the nurse intro was made (2026-09-29)
VO_SETTINGS = {"stability": 0.5, "similarity_boost": 0.8, "style": 0.2}
ASSETS = _P("intro_assets.json")

# ---- the scenes (Nathan 2026-10-03: "is that still a template?? id want it to make it"): the editor composes the
# intro from pieces, each landing on a word of the narration (rules shared with the planner: tools/intro_scenes.py)
from intro_scenes import problems as scene_problems, scenes_of  # noqa: E402

_bad = scene_problems(scenes_of(IN), PLAN.get("span"),
                      {"defendant": PLAN.get("defendant_off") or [], "boyd": PLAN.get("boyd_off") or []})
if _bad:
    sys.exit("house_intro: the intro scenes cannot be played: " + "; ".join(_bad))
CARD = list(IN["card"])                                   # [lead-in line, big line, line under it]


def _fp(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()


def _file_sha(p) -> str:
    return hashlib.sha256(_P(p).read_bytes()).hexdigest()


def _norm_words(text) -> list:
    return re.findall(r"[a-z0-9']+", str(text).lower().replace("-", " "))


def _keep_old(name):
    p = _P(name)
    if p.exists():
        p.replace(p.with_name(f"{p.stem}.{time.strftime('%Y%m%d-%H%M%S')}{p.suffix}"))


def _tts(rec, save, vo):
    """The narration from ElevenLabs text-to-speech (paid): made only with --approve-voice."""
    fp_vo = _fp({"text": IN["vo_script"], "voice_id": VOICE_ID, "model_id": VO_MODEL, "voice_settings": VO_SETTINGS})
    if vo.exists() and "vo_intro.mp3" not in rec and _P("vo_words.json").exists():
        # made before fingerprints: adopt it only if what it says is the script
        heard = _norm_words(" ".join(w[0] for w in json.load(open("vo_words.json"))))
        want = _norm_words(IN["vo_script"])
        import difflib
        ratio = difflib.SequenceMatcher(None, heard, want).ratio()
        if ratio >= 0.9 and vo.stat().st_mtime <= _P("vo_words.json").stat().st_mtime + 5:
            rec["vo_intro.mp3"] = {"fp": fp_vo, "adopted": f"its transcription matches vo_script ({ratio:.2f})"}
            rec["vo_words.json"] = {"fp": _file_sha(vo)}
            save()
            print(f"narration: adopted the existing vo_intro.mp3 (made before fingerprints; transcription matches the "
                  f"script {ratio:.2f})")
    if not vo.exists() or rec.get("vo_intro.mp3", {}).get("fp") != fp_vo:
        why = "missing" if not vo.exists() else "made from another vo_script / voice"
        if not _A.approve_voice:
            print(f"narration: vo_intro.mp3 is {why}. Generating it calls ElevenLabs ({VO_MODEL}, voice {VOICE_ID}) "
                  f"for {len(IN['vo_script'])} characters of vo_script - that spends credits. Rerun with "
                  "--approve-voice once the spend is approved.")
            sys.exit(4)
        import urllib.request
        print(f"narration: {why} -> ElevenLabs, {len(IN['vo_script'])} characters (approved with --approve-voice)")
        key = open(os.path.expanduser("~/.claude/secrets/elevenlabs_api_key")).read().strip()
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}?output_format=mp3_44100_128",
            data=json.dumps({"text": IN["vo_script"], "model_id": VO_MODEL, "voice_settings": VO_SETTINGS}).encode(),
            headers={"xi-api-key": key, "Content-Type": "application/json"})
        audio = urllib.request.urlopen(req, timeout=120).read()
        if len(audio) < 10000:
            sys.exit(f"narration: ElevenLabs returned {len(audio)} bytes - not a narration")
        _keep_old("vo_intro.mp3")
        vo.write_bytes(audio)
        rec["vo_intro.mp3"] = {"fp": fp_vo, "made": time.strftime("%Y-%m-%d %H:%M"), "chars": len(IN["vo_script"])}
        save()


def _prep():
    """Narration, word times, background clip, stills and face position, each remade when its inputs change."""
    src = str(REPO / PLAN["source"])
    off = float(PLAN["offset"])
    x, y, w_, h_ = PLAN["tiles"]["defendant"]
    bx, by, bw, bh = PLAN["tiles"]["boyd"]
    try:
        rec = json.load(open(ASSETS, encoding="utf-8"))
    except (OSError, ValueError):
        rec = {}

    def save():
        ASSETS.write_text(json.dumps(rec, indent=1), encoding="utf-8")

    vo = _P("vo_intro.mp3")
    if IN.get("vo_file"):
        # ---- the narration: Nathan's finished take (fingerprinted by its bytes)
        take = _P(IN["vo_file"])
        take = take if take.is_absolute() else _PLAN_PATH.parent / take
        if not take.is_file():
            sys.exit(f"house_intro: intro.vo_file {take} is missing")
        fp_take = _file_sha(take)
        if not vo.exists() or rec.get("vo_intro.mp3", {}).get("fp") != fp_take:
            _keep_old("vo_intro.mp3")
            shutil.copyfile(take, vo)
            rec["vo_intro.mp3"] = {"fp": fp_take, "from": str(take), "made": time.strftime("%Y-%m-%d %H:%M")}
            save()
            print(f"narration: vo_intro.mp3 <- {take}")
    else:
        _tts(rec, save, vo)
    # ---- its word times (the visual beats key on them): always from THIS narration
    if not _P("vo_words.json").exists() or rec.get("vo_words.json", {}).get("fp") != _file_sha(vo):
        from faster_whisper import WhisperModel
        segs, _ = WhisperModel("small", device="cpu", compute_type="int8").transcribe("vo_intro.mp3", word_timestamps=True)
        words = [(x_.word.strip(), round(float(x_.start), 2), round(float(x_.end), 2)) for sg in segs for x_ in sg.words
                 if x_.word.strip() not in ("", "...")]
        _keep_old("vo_words.json")
        json.dump(words, open("vo_words.json", "w"))
        rec["vo_words.json"] = {"fp": _file_sha(vo)}
        save()
    vo_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   "vo_intro.mp3"], capture_output=True, text=True, check=True).stdout)
    _last = max(x_[2] for x_ in json.load(open("vo_words.json")))
    dur = round(-PRE + _last + TAIL, 2)
    # ---- the footage (cheap): remade whenever what it is cut from changes
    a, b = IN["bg_span"]
    t_bg = max(b - a, dur + 1)
    fp_bg = _fp({"src": PLAN["source"], "offset": off, "tile": [x, y, w_, h_], "a": a, "t": t_bg})
    if not _P("bgclip.mp4").exists() or rec.get("bgclip.mp4", {}).get("fp") != fp_bg:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{a - off}", "-t", f"{t_bg}", "-i", src,
                        "-vf", f"crop={w_}:{h_}:{x}:{y},scale=1920:1080:flags=lanczos,unsharp=5:5:0.6", "-an",
                        "-c:v", "libx264", "-crf", "16", "bgclip.mp4"], check=True)
        rec["bgclip.mp4"] = {"fp": fp_bg}
        save()
    for i_, sc_ in enumerate(scenes_of(IN)):          # each replay: its moment, cut from the tile it shows
        if sc_["kind"] != "replay":
            continue
        tx, ty, tw, th = PLAN["tiles"][sc_["tile"]]
        ra, rb = float(sc_["a"]), float(sc_["b"])
        name = f"replay_{i_}.mp4"
        fp_r = _fp({"src": PLAN["source"], "offset": off, "tile": [tx, ty, tw, th], "a": ra, "b": rb})
        if not _P(name).exists() or rec.get(name, {}).get("fp") != fp_r:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{ra - off}", "-t", f"{rb - ra}", "-i", src,
                            "-vf", f"crop={tw}:{th}:{tx}:{ty},scale=1920:1080:flags=lanczos,unsharp=5:5:0.6,fps=30",
                            "-an", "-c:v", "libx264", "-crf", "16", name], check=True)
            rec[name] = {"fp": fp_r}
            save()
    for name, t, crop in (("still_def.jpg", IN["still_def"], f"crop={w_}:{h_}:{x}:{y}"),
                          ("still_boyd.jpg", IN["still_boyd"], f"crop={bw}:{bh}:{bx}:{by}")):
        fp_s = _fp({"src": PLAN["source"], "offset": off, "t": t, "crop": crop})
        if not _P(name).exists() or rec.get(name, {}).get("fp") != fp_s:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t - off}", "-i", src, "-frames:v", "1", "-vf",
                            crop, name], check=True)
            rec[name] = {"fp": fp_s}
            save()
    import numpy as np_
    from identity import faces_in
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", "1.6", "-i", "bgclip.mp4", "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    faces = faces_in(np_.frombuffer(raw, np_.uint8).reshape(1080, 1920, 3), 0.5)
    lim = PLAN.get("face_x_limits", {}).get("defendant", [0, 1920])
    faces = [f_ for f_ in faces if lim[0] <= f_[0] + f_[2] / 2 <= lim[1]]
    if faces:
        fx = max(faces, key=lambda f_: f_[2] * f_[3])
    else:
        # no face at the freeze frame: the measured track (house_prep, same 1920x1080 crop frame), never a constant
        # box that can land on an empty podium or the lawyer
        try:
            tr = np_.load(_P("track.npz"))["defendant"]
            k = int(round((a + 1.6 - PLAN["span"][0]) * 30))
            fx = tuple(float(v) for v in tr[min(max(k, 0), len(tr) - 1)])
        except (OSError, KeyError, IndexError, ValueError) as exc:
            sys.exit(f"house_intro: no defendant face in bgclip.mp4 at 1.6 s and no track.npz box ({exc}) - "
                     "move intro.bg_span to where he stands at the podium")
        if not all(np_.isfinite(fx)) or fx[2] < 20:
            sys.exit(f"house_intro: no defendant face at bg_span {a}+1.6 s (track box {fx}) - move intro.bg_span")
        print(f"face: none detected at the freeze frame; using the measured track box {tuple(int(v) for v in fx)}")
    face = (int(fx[0] + fx[2] / 2), int(fx[1] + fx[3] / 2))
    fw_ = int(fx[2] * 2.6)                               # the mugshot slot: a hearing close-up until a real mugshot
    # a face close to the camera made the crop taller than the frame (pizza sequel, 2026-10-04: 1117 px of 1080):
    # the crop stays inside the 1920x1080 frame, same shape
    fw_ = min(fw_, 1920, int(1080 / 1.15))
    ch_ = int(fw_ * 1.15)
    cx_ = min(max(0, face[0] - fw_ // 2), 1920 - fw_)
    cy_ = min(max(0, face[1] - int(fw_ * 0.45)), 1080 - ch_)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "1.6", "-i", "bgclip.mp4", "-frames:v", "1", "-vf",
                    f"crop={fw_}:{ch_}:{cx_}:{cy_},scale=520:-1", "still_face.jpg"], check=True)
    return dur, face


DUR, FACE = _prep()
W, H, FPS, SR = 1920, 1080, 30, 48000
VO = -PRE
ROOT = str(REPO).replace("\\", "/") + "/"
ANTON = ROOT + "assets/fonts/Anton-Regular.ttf"
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIALB, ARIAL = "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"
HAND = "C:/Windows/Fonts/segoeprb.ttf"
RED, YEL = (220, 30, 30), (255, 226, 60)
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


WD = json.load(open("vo_words.json"))
w = {}
_NUMW = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "         "seventeen eighteen nineteen twenty".split()
for x in WD:
    _k = x[0].lower().strip(".,")
    w.setdefault(_k, VO + x[1])
    # the narration comes back transcribed: "ten" is "10" (pizza sequel 2026-10-04, card on "ten"), so a digit also
    # answers to its word
    if _k.isdigit() and int(_k) < len(_NUMW):
        w.setdefault(_NUMW[int(_k)], VO + x[1])
SCENES = scenes_of(IN)
_LEAD = {"freeze": -0.2, "paper": -0.3, "replay": -0.15}   # how far before its word a scene lands


def _start(sc_):
    if not sc_["at"]:
        return 0.0
    k_ = sc_["at"].lower().strip(".,")
    if k_ not in w:
        sys.exit(f"house_intro: the {sc_['kind']} scene's word {sc_['at']!r} is not in the narration as spoken")
    return w[k_] + _LEAD.get(sc_["kind"], 0.0)


STARTS = [_start(x) for x in SCENES]
# the words must come in order; the leads (a scene lands a little before its word) are clamped so a scene never
# starts before the one ahead of it (audit 2026-10-03: a paper word spoken < 0.3 s after the desk word stopped the
# render although the planner had passed it)
_words_t = [0.0] + [w[x["at"].lower().strip(".,")] for x in SCENES[1:]]
if _words_t != sorted(_words_t):
    sys.exit(f"house_intro: the scenes' words come in the narration out of order: "
             f"{[(x['kind'], x['at']) for x in SCENES]}")
for _i in range(1, len(STARTS)):
    _floor = STARTS[_i - 1] + (0.35 if SCENES[_i]["kind"] == "desk" else 0.05)
    STARTS[_i] = max(STARTS[_i], _floor)
# where each scene takes over the picture: the desk's camera move starts 0.3 s before its word; the paper is a camera
# move inside the desk scene, so it never takes over on its own
EFF = [st - 0.3 if x["kind"] == "desk" else st for x, st in zip(SCENES, STARTS)]

T = {x["kind"]: st for x, st in zip(SCENES, STARTS) if x["kind"] in ("freeze", "desk", "paper", "card")}
# the freeze lands on a narration word, seconds after the 1.6 s frame _prep measured; a man who moved in between got
# the zoom and the red box on his chest, his face cut off (pizza sequel 2026-10-04, Nathan: "the part where its
# supposed to box his face is messed up"): his face is always found in the frame that actually freezes
if "freeze" in T and abs(T["freeze"] - 1.6) > 0.3:
    import numpy as _np
    from identity import faces_in as _faces_in
    _raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{T['freeze']:.3f}", "-i", "bgclip.mp4", "-frames:v",
                           "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    if len(_raw) == 1920 * 1080 * 3:
        _lim = PLAN.get("face_x_limits", {}).get("defendant", [0, 1920])
        _fs = [f_ for f_ in _faces_in(_np.frombuffer(_raw, _np.uint8).reshape(1080, 1920, 3), 0.5)
               if _lim[0] <= f_[0] + f_[2] / 2 <= _lim[1]]
        if _fs:
            _fx = max(_fs, key=lambda f_: f_[2] * f_[3])
            FACE = (int(_fx[0] + _fx[2] / 2), int(_fx[1] + _fx[3] / 2))
        else:                                             # no face there: the measured track, as _prep does
            try:
                _tr = _np.load(_P("track.npz"))["defendant"]
                _k = int(round((IN["bg_span"][0] + T["freeze"] - PLAN["span"][0]) * 30))
                _fx = tuple(float(v) for v in _tr[min(max(_k, 0), len(_tr) - 1)])
            except (OSError, KeyError, IndexError, ValueError) as _exc:
                sys.exit(f"house_intro: no defendant face at the freeze ({T['freeze']:.2f} s) and no track box ({_exc})")
            if not all(_np.isfinite(_fx)) or _fx[2] < 20:
                sys.exit(f"house_intro: no defendant face at the freeze ({T['freeze']:.2f} s) - move the freeze word")
            FACE = (int(_fx[0] + _fx[2] / 2), int(_fx[1] + _fx[3] / 2))
_after_desk = [st for x, st in zip(SCENES, EFF) if x["kind"] not in ("desk", "paper") and "desk" in T and st > T["desk"]]
DESK_END = min(_after_desk) if _after_desk else DUR       # the papers can be marked until the desk scene ends
# The papers are marked as the voice says what is on them (Nathan 2026-09-30: "I really liked how you had it on
# paper and outlined as the voice talked"): the circle and each highlight land on the first narration word that is
# one of their line's words, after the paper is on screen; a line the narration never says is marked on a fixed
# beat once the camera settles.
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
        t = VO + a
        if after <= t < before and _content(word) & want:
            return t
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


# ======================= evidence desk (built once) =======================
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
        # a flat ellipse inside the circled line's own 54 px pitch (+ the stroke): ry 46 struck through the tops of
        # the next line ("MAY BE BUMPED UP TO...", jumpsuit intro 2026-09-30); the width carries the emphasis
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 48, 54 / 2 + 8
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), -90, -90 + 360 * circle[1], fill=RED, width=10)
    return p


d0 = ImageDraw.Draw(DESK, "RGBA")
d0.ellipse((2650, 180, 2950, 460), outline=(70, 40, 20, 110), width=18)              # coffee ring
folder = Image.new("RGBA", (1150, 1350), (205, 170, 110, 255))
ImageDraw.Draw(folder).rectangle((60, -1, 360, 60), fill=(215, 180, 120, 255))
shadowed(DESK, folder, (1000, 200), -3)                                              # manila folder
shadowed(DESK, print_photo("still_def.jpg", 620, "at the podium"), (2250, 80), 6)     # hearing stills
shadowed(DESK, print_photo("still_boyd.jpg", 560, "Judge Boyd"), (2380, 1150), -5)
shadowed(DESK, print_photo("still_face.jpg", 520, "the defendant"), (330, 380), 4)   # mugshot slot (hearing still for now)
if IN.get("note"):                                       # the sticky note is optional
    note = Image.new("RGBA", (330, 300), (255, 236, 110, 255))
    ImageDraw.Draw(note).text((24, 40), IN["note"], font=F(HAND, 40), fill=(40, 40, 120))
    shadowed(DESK, note, (2040, 1320), 7, depth=10)
d0 = ImageDraw.Draw(DESK, "RGBA")
d0.rounded_rectangle((1500, 1640, 2150, 1672), 14, fill=(20, 20, 30))                # pen
d0.rounded_rectangle((2110, 1638, 2190, 1674), 8, fill=(185, 185, 195))
BASE = DESK

FILE_LINES = [tuple(x) for x in IN["file_lines"]]         # (key or None, text); the key IN["circle"] gets the red circle
REPORT_LINES = [tuple(x) for x in IN.get("paper_lines", [])]   # keys z1,z2 highlight at T["hl1"]; c1,c2 at T["hl2"]
CH_XY, CH_ROT, BK_XY, BK_ROT = (1060, 260), -2, (1650, 1000), 4
KEYS = [((1700, 950), 0.78), ((1560, 640), 1.55), ((2080, 1320), 1.6)]    # (center, zoom) waypoints


def desk_view(t):
    """Slow drift: wide over mugshot + stills -> ease onto the charge -> ease onto the priors, with a
    touch of handheld shake and a depth blur at the edges."""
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
    cx = min(max(cx, vw / 2), DW - vw / 2)            # never show past the desk edge
    cy = min(max(cy, vh / 2), DH - vh / 2)
    view = img.crop((int(cx - vw / 2), int(cy - vh / 2), int(cx + vw / 2), int(cy + vh / 2))).resize((W, H), Image.BILINEAR)
    blur = view.filter(ImageFilter.GaussianBlur(9))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W * 0.12, H * 0.08, W * 0.88, H * 0.92), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    return Image.composite(view, blur, mask)


def zoom(img, s, center):
    wd, ht = W / s, H / s
    x0 = min(max(0, center[0] - wd / 2), W - wd)
    y0 = min(max(0, center[1] - ht / 2), H - ht)
    return img.crop((int(x0), int(y0), int(x0 + wd), int(y0 + ht))).resize((W, H), Image.BILINEAR), x0, y0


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


KEYCLICKS = []


# the freeze tag beside the boxed face: the record-checked name and the age, else THE DEFENDANT
TAG = ((IN["name"].upper(), f"AGE {IN['age']}" if IN.get("age") and IN.get("show_age", False) else "") if IN.get("name_verified")
       else ("THE DEFENDANT", ""))


def typed_tag(frame, s, t0, t, xy, bg=(12, 12, 12), fg=(255, 255, 255), size=62, rate=22, record=True):
    """A bold typewriter tag that types on; returns its width."""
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


RP = {}                                                   # replay scene index -> its decoder and last frame


def draw_replay(t, i):
    """A moment from the hearing, silent under the narration: REPLAY marker, a slow push, its own clip."""
    st = RP.get(i)
    if st is None:
        st = RP[i] = {"dec": subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", f"replay_{i}.mp4", "-f", "rawvideo",
                                               "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE), "last": None, "n": 0}
    lt = t - STARTS[i]
    slot = (EFF[i + 1] if i + 1 < len(SCENES) else DUR) - STARTS[i]
    clip = float(SCENES[i]["b"]) - float(SCENES[i]["a"])
    rate = max(1 / 1.5, min(1.0, clip / max(slot, 0.1)))   # a slot longer than the clip plays it slower, never < 2/3
    while st["n"] <= int(lt * rate * FPS):                # one source frame per output frame at rate 1; then it holds
        raw = st["dec"].stdout.read(W * H * 3)
        st["n"] += 1
        if len(raw) < W * H * 3:
            st["n"] = 10 ** 9
            break
        st["last"] = Image.frombytes("RGB", (W, H), raw)
    if st["last"] is None:
        sys.exit(f"house_intro: replay_{i}.mp4 has no frames")
    z = 1 + 0.06 * eio(lt / max(slot, 0.1))
    img, _, _ = zoom(st["last"], z, (W // 2, H // 2))
    f = img.convert("RGBA")
    d = ImageDraw.Draw(f, "RGBA")
    a = c(lt / 0.2)
    if int(lt * 2) % 2 == 0:
        d.ellipse((110, 100, 138, 128), fill=(230, 30, 30, int(255 * a)))
    text(f, "REPLAY", F(MONOB, 40), (150, 96), (255, 255, 255), a)
    lt3 = eo((lt - 0.2) / 0.35)
    if lt3 > 0:
        x = 110 - 60 * (1 - lt3)
        d.rounded_rectangle((x, 900, x + 560, 980), 10, fill=(20, 20, 24, int(220 * lt3)))
        text(f, "FROM THE HEARING", F(ARIALB, 40), (x + 28, 915), (255, 255, 255), lt3)
    return f


def draw(t, live):
    i = scene_index(t)
    kind = SCENES[i]["kind"]
    if kind == "replay":
        return draw_replay(t, i)
    return draw_piece(kind, t, live, t - STARTS[i])


def draw_piece(kind, t, live, lt):
    global freeze
    if kind == "live":
        t = lt                                           # the viewfinder, date and court tag run on the scene's clock
        f = live.convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        vf = 1 - c((t - 1.4) / 0.3)
        if vf > 0:
            brackets(d, (70, 60, W - 70, H - 60), (255, 255, 255), vf * 0.9, 90, 6)
            if int(t * 2) % 2 == 0:
                d.ellipse((110, 100, 138, 128), fill=(230, 30, 30, int(255 * vf)))
            text(f, "REC", F(MONOB, 40), (150, 96), (255, 255, 255), vf)
            text(f, f"00:00:0{int(t)}:{int((t % 1) * 30):02d}", F(MONOB, 40), (W - 440, 96), (255, 255, 255), vf)
        _tag_end = min(3.4, T.get("freeze", 99.0) - 0.55)   # eased out before the freeze takes the picture
        lt = eo((t - 0.3) / 0.35) * (1 - eio((t - _tag_end) / 0.3))
        if lt > 0:
            x = 110 - 60 * (1 - lt)
            d.rounded_rectangle((x, 880, x + 820, 995), 10, fill=(20, 20, 24, int(220 * lt)))
            text(f, "187TH DISTRICT COURT", F(ARIALB, 46), (x + 30, 893), (255, 255, 255), lt)
            d.ellipse((x + 32, 958, x + 46, 972), fill=(80, 220, 80, int(255 * lt)))
            text(f, "SAN ANTONIO, TEXAS", F(ARIAL, 30), (x + 56, 948), (220, 220, 220), lt)
        dc = c((t - 0.25) / 0.15) * (1 - c((t - 1.35) / 0.2))
        if dc > 0:
            text(f, IN["date"], F(ARIALB, 100), (W / 2, 150), (230, 25, 25), dc, "mm", glow=8)   # above his head, never across his face
        return f
    if kind == "freeze":
        if freeze is None:
            freeze = live
        k = eo((t - T["freeze"]) / 0.4)
        z = 1 + 0.55 * k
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
            if x < 60:                                   # a long name: beside the face on the right instead
                x = min(fx + bw + 80, W - 60 - full)
            x = max(60, x)
            typed_tag(f, s_, ta, t, (x, fy - 40))
            if age:                                      # Nathan 2026-10-01: "always put their name and age"
                typed_tag(f, age, ta + len(s_) / 22 + 0.15, t, (x, fy + 64), size=48)
        return f
    if kind in ("desk", "paper"):
        f = desk_view(t).convert("RGBA")
        return f
    f = ImageEnhance.Brightness(live.filter(ImageFilter.GaussianBlur(4))).enhance(0.3).convert("RGBA")
    dt = t - T["card"]
    a = c(dt / 0.08)
    s = 1.35 - 0.35 * eob(c(dt / 0.22))
    big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    text(big, CARD[0], F(ARIALB, 54), (W / 2, H / 2 - 160), (235, 235, 235), a, "mm")   # the plan's lead-in line
    text(big, CARD[1], F(ANTON, 230), (W / 2, H / 2 + 20), (235, 25, 25), a, "mm", glow=12)
    text(big, CARD[2], F(ARIALB, 48), (W / 2, H / 2 + 195), (205, 205, 205), a, "mm")
    if abs(s - 1) > 0.01:
        big = big.resize((int(W * s), int(H * s)), Image.BILINEAR).crop(
            (int((W * s - W) / 2), int((H * s - H) / 2), int((W * s + W) / 2), int((H * s + H) / 2)))
    big = big.resize((W, H)) if big.size != (W, H) else big
    shake = max(0.0, 1 - dt / 0.45)
    ox, oy = int(math.sin(dt * 90) * 22 * shake), int(math.cos(dt * 70) * 14 * shake)
    big = ImageChops.offset(big, ox, oy)
    if dt < 0.3:                                        # RGB split glitch as it lands
        r, g, b, al = big.split()
        z = Image.new("L", (W, H), 0)
        f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (r, z, z, al)), 14, 0))
        f.alpha_composite(ImageChops.offset(Image.merge("RGBA", (z, g, b, al)), -14, 0))
    f.alpha_composite(big)
    return f


dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", "bgclip.mp4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "intro_video.mp4"], stdin=subprocess.PIPE)
written = 0
for n in range(int(DUR * FPS)):
    t = n / FPS
    raw = dec.stdout.read(W * H * 3)
    if len(raw) < W * H * 3:
        break
    _live = Image.frombytes("RGB", (W, H), raw)
    fr = draw(t, _live).convert("RGB")
    # eased 0.25 s dissolve into the desk scene (was a hard cut from the frozen face)
    for _i, (_x, _e) in enumerate(zip(SCENES, EFF)):
        if _x["kind"] == "desk" and _i > 0 and _e <= t < _e + 0.25 and SCENES[_i - 1]["kind"] not in ("replay", "paper"):
            _prev = draw_piece(SCENES[_i - 1]["kind"], t, _live, t - STARTS[_i - 1]).convert("RGB")
            fr = Image.blend(_prev, fr, eio((t - _e) / 0.25))
    ft = t - T.get("freeze", -9.0)
    if 0 <= ft < 0.25:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - ft / 0.25) * 0.85)
    for x_, st_ in zip(SCENES, STARTS):
        rt = t - st_
        if x_["kind"] == "replay" and 0 <= rt < 0.2:
            fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - rt / 0.2) * 0.5)
    if False and t > DUR - 0.6:                 # no fade to black: the assembly dissolves into the body
        fr = Image.blend(fr, Image.new("RGB", (W, H), (0, 0, 0)), (t - (DUR - 0.6)) / 0.6)
    enc.stdin.write(fr.tobytes())
    written += 1
enc.stdin.close()
rc = enc.wait()
dec.kill()
for st_ in RP.values():
    st_["dec"].kill()
if rc:
    sys.exit(f"house_intro: the video encoder exited {rc}")
if written < int(DUR * FPS):                              # the intro would stop early, cutting the narration off
    sys.exit(f"house_intro: bgclip.mp4 ran out after {written} of {int(DUR * FPS)} frames - intro.bg_span is too short "
             "for the narration")


# ============================ sound design ============================
def load(path, trim=True):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    raw = r.stdout
    if r.returncode or not raw:                           # a missing or broken sound is an error, never silence
        sys.exit(f"house_intro: no audio from {path} (rc {r.returncode})")
    x = np.frombuffer(raw, np.float32).copy()
    if trim:
        nz = np.nonzero(np.abs(x) > 0.02)[0]
        x = x[nz[0]:] if len(nz) else x
    return x


mix = np.zeros(int(SR * (DUR + PRE + 2)), np.float32)


def put(x, t, g):
    i = int(max(0, t + PRE) * SR)
    k = min(len(x), len(mix) - i)
    if k > 0:
        mix[i:i + k] += x[:k] * g


# Sound (Nathan 2026-09-30: "the sounds are also a little loud i feel like they could be more refined"): every effect
# about 6 dB under the old levels and softened (house_trim.soft), and the music bed ducks ~7 dB while the narration
# speaks.
def sfx(name, n=None):
    x = load(str(SFX / f"{name}.mp3"))
    return soft(x if n is None else x[:n], SR)


vo = load("vo_intro.mp3")
music = load(str(SFX / "music_bed.mp3"), trim=False)[: int(SR * (DUR + PRE))]
env = np.ones(len(music), np.float32)
fi, fo = int(SR * 0.8), int(SR * 1.2)
env[:fi] = np.linspace(0, 1, fi)
env[-fo:] = np.linspace(1, 0, fo)
duck = np.ones(len(music), np.float32)                   # the bed sits lower while the narration speaks
v_env = np.abs(np.pad(vo, (int((VO + PRE) * SR), 0)))[: len(music)]
if len(v_env):
    k = int(SR * 0.25)
    v_env = np.convolve(v_env, np.ones(k, np.float32) / k, "same")
    duck[: len(v_env)] = 1 - 0.55 * np.clip(v_env / (v_env.max() * 0.25 + 1e-6), 0, 1)
put(music * env * duck, -PRE, 0.16)
put(vo, VO, 1.0)
wh = sfx("sfx_whoosh")
if "freeze" in T:
    put(sfx("shutter_1"), T["freeze"], 0.4)
for k_, lead in (("desk", 0.4), ("paper", 0.3)):
    if k_ in T:
        put(wh, T[k_] - lead, 0.18)
for x_, st_ in zip(SCENES, STARTS):                      # into each replay: a softer whoosh
    if x_["kind"] == "replay":
        put(wh, st_ - 0.25, 0.14)
if "card" in T:
    put(sfx("sfx_boom"), T["card"], 0.45)
if "desk" in T:
    put(sfx("sfx_paper"), T["desk"] - 0.2, 0.25)
mk = sfx("sfx_marker")
if "circle" in T:
    put(mk, T["circle"], 0.18)
for k_ in ("hl1", "hl2"):
    if k_ in T and T[k_] < DESK_END:                      # a highlight the next scene has not already covered
        put(mk, T[k_], 0.18)
key = soft(load(str(SFX / "sfx_type.mp3"))[: int(SR * 0.09)] * np.linspace(1, 0, int(SR * 0.09)) ** 0.6, SR)
rng2 = np.random.default_rng(4)
for t0, s_ in (((T["freeze"] + 0.25, TAG[0]), (T["freeze"] + 0.25 + len(TAG[0]) / 22 + 0.15, TAG[1]))
               if "freeze" in T else ()):
    for i, ch in enumerate(s_):
        if ch != " ":
            put(key, t0 + i / 22, 0.08 * rng2.uniform(0.7, 1.1))
out = np.clip(mix[: int(SR * (DUR + PRE))], -1, 1).astype(np.float32)
out.tofile("intro.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "intro_video.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                "-i", "intro.f32", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "casefile_intro.mp4"], check=True)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "intro.f32",
                "-c:a", "pcm_s16le", "intro_audio.wav"], check=True)
print("PRE", PRE, "DUR", DUR)
print("done", {k: round(v, 2) for k, v in T.items()})
