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

The flow intro (config house.joins "flow", the default; Nathan approved it 2026-10-12: "okay and yeah it looks
better", prototype thumbfirst/intro_fast/): the pauses at the narration's sentence ends are tightened to TIGHT_GAP at
normal speed, every word kept (vo_tight.wav + vo_words_tight.json, cached by the take's sha); the narration starts PRE
s before the picture (up to house_joins.PICTURE_LEAD; the finish plays it under the sting's tail) - later when the
second scene's word comes so early that the live scene would be shorter than LIVE_MIN (at most 1.6 s after the
picture, where the old intro started it) - and the intro ends TAIL s after its last word with
no fade to black (the finish dissolves it into the body); the court tag eases out before the freeze, and the freeze
dissolves into the desk over 0.25 s. casefile_intro.json records the audio pre-roll and the narration's times for the
finish (tools/house_joins.py). house.joins "concat" renders the intro exactly as before.

A "broll" scene (Nathan 2026-10-12, from the approved stolen-car revision: "use relevant, licensed B-roll timed to what
the narrator is describing when the existing picture would linger too long ... Label illustrative footage
appropriately") fills the picture with one asset of config/broll_library.json: a photo with a slow eased push, or a
video from its src at 1x (holding its last frame at most intro_scenes.BROLL_HOLD_S), the library's grade applied and
the ILLUSTRATIVE IMAGERY label always drawn. It dissolves in over 0.25 s; the next scene's own transition takes it out.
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
REPO = _P(__file__).resolve().parents[1]
os.chdir(_PLAN_PATH.parent)                               # every asset below is read / written in the case's house/
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "src"))
from boydclips.house import brand_assets  # noqa: E402
from house_trim import soft  # noqa: E402
import house_joins  # noqa: E402
from house_intro_layout import (checked_box, box_center, prior_box, near_reference, reviewed_box,
                                freeze_frame_time, zoom_limit, transformed_brackets, age_label,
                                mugshot_caption, side_layout, fit_sides)

try:                                                      # how the finish joins the parts (config house.joins)
    JOINS = house_joins.mode()
except ValueError as _exc:
    sys.exit(f"house_intro: {_exc}")
FLOW = JOINS == "flow"
PRE = 0.0                       # narration before the picture (1x s); flow: set by _prep (_flow_pre), concat: 0
APRE = 0.0                      # the audio's pre-roll: max(0, PRE)
LIVE_MIN = 2.4                  # flow: the live scene's least length (its date ends 1.55 s in, the court tag reads ~1.5 s)
TAIL = 0.95                     # flow: the picture ends this long after the last narrated word
_LEAD = {"freeze": -0.2, "paper": -0.3, "replay": -0.15, "broll": -0.15}   # how far before its word a scene lands
TIGHT_GAP = 0.28                # flow: a sentence-end pause in the narration, at most (1x s)
VO_FILE, WORDS_FILE = ("vo_tight.wav", "vo_words_tight.json") if FLOW else ("vo_intro.mp3", "vo_words.json")

try:                                                      # every sound effect and the music bed must be there
    SFX = brand_assets()["sfx"]
except Exception as _exc:  # noqa: BLE001 - named and fatal: the intro never renders without its sound
    sys.exit(f"house_intro: {type(_exc).__name__}: {_exc}")
# ElevenLabs "True - Crime & Horror Narrator" at 1.2x (Nathan 2026-10-12, after four samples: "i like the 1st true
# crime one but at 1.2x speed"; it replaced "Eric", cjVigY5qzO86Huf0OWal, his 2026-10-01 pick). The finish already
# plays the intro at INTRO_SPEED 1.12 (tools/house_longform.py), so the take is made at 1.07: 1.07 x 1.12 = 1.2.
VOICE_ID = IN.get("voice_id", "tZssYepgGaQmegsMEXjK")
VO_MODEL = "eleven_v4"                                    # one take, as the nurse intro was made (2026-09-29)
VO_SETTINGS = {"stability": 0.5, "similarity_boost": 0.8, "style": 0.2, "speed": 1.07}
ASSETS = _P("intro_assets.json")

# ---- the scenes (Nathan 2026-10-03: "is that still a template?? id want it to make it"): the editor composes the
# intro from pieces, each landing on a word of the narration (rules shared with the planner: tools/intro_scenes.py)
from intro_scenes import problems as scene_problems, scenes_of  # noqa: E402
from intro_scenes import BROLL_HOLD_S, BROLL_LABEL, broll_clip, broll_library  # noqa: E402

_bad = scene_problems(scenes_of(IN), PLAN.get("span"),
                      {"defendant": PLAN.get("defendant_off") or [], "boyd": PLAN.get("boyd_off") or []})
if _bad:
    sys.exit("house_intro: the intro scenes cannot be played: " + "; ".join(_bad))
# the licensed B-roll catalog, read only when a broll scene needs it (scene_problems checked every asset it names)
BROLL_LIB = broll_library() if any(x.get("kind") == "broll" for x in scenes_of(IN)) else {}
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
        # the narration brief's checks before any spend (src/boydclips/narration_brief.py; Nathan 2026-10-12 on the
        # pilot narration: "its not intelligent at all"): a script that fails them is never voiced
        from boydclips.narration_brief import lint as _narration_lint
        _bad, _ = _narration_lint(IN["vo_script"], card=IN.get("card") or [], sheet=IN.get("record_sheet"))
        if _bad:
            print("narration: NOT voiced - the script fails the narration brief:\n  " + "\n  ".join(_bad))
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


def _flow_pre(words) -> float:
    """The narration's lead over the picture: house_joins.PICTURE_LEAD (as approved 2026-10-12), less when the second
    scene's word is spoken so early that the live scene (date, court tag) would be shorter than LIVE_MIN - down to
    -1.6 s, the narration starting 1.6 s after the picture as the old intro did."""
    sc = scenes_of(IN)
    if len(sc) < 2 or not sc[1].get("at"):
        return house_joins.PICTURE_LEAD
    k = str(sc[1]["at"]).lower().strip(".,")
    nums = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "            "seventeen eighteen nineteen twenty".split()
    for x in words:
        h = str(x[0]).lower().strip(".,")
        if h == k or (h.isdigit() and int(h) < len(nums) and nums[int(h)] == k):
            return round(min(house_joins.PICTURE_LEAD, max(-1.6, float(x[1]) + _LEAD.get(sc[1]["kind"], 0.0) - LIVE_MIN)), 3)
    return house_joins.PICTURE_LEAD                      # the scene's word is missing: the scene check below says so


def _defendant_face(faces, src_t):
    """A plausible detection close to the measured defendant reference; otherwise hold."""
    import numpy as _n
    if not faces:
        return None
    prior = PLAN.get("face_priors", {}).get("defendant")
    ref = prior_box(prior) if prior else None
    try:
        tr = _n.load(_P("track.npz"))["defendant"]
        k = int(round((src_t - PLAN["span"][0]) * 30))
        tracked = checked_box([float(v) for v in tr[min(max(k, 0), len(tr) - 1)]])
        if ref is None or near_reference(tracked, ref):
            ref = tracked
    except (OSError, KeyError, IndexError, ValueError):
        pass
    if ref is None:
        return None
    candidates = [f for f in faces if near_reference([float(v) for v in f[:4]], ref)]
    rx, ry = box_center(ref)
    return min(candidates, key=lambda f: (f[0] + f[2] / 2 - rx) ** 2 + (f[1] + f[3] / 2 - ry) ** 2,
               default=None)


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
    if FLOW:
        # ---- the flow take: sentence-end pauses tightened to TIGHT_GAP, every word kept (house_joins.tighten_pauses),
        # remade whenever the take, its word times or the gap change
        fp_t = _fp({"take": _file_sha(vo), "words": _file_sha("vo_words.json"), "gap": TIGHT_GAP, "sr": 44100})
        # the made files are fingerprinted too: a synced intro_assets.json must never vouch for another take's copy
        made_ = (lambda: _fp([_file_sha(VO_FILE), _file_sha(WORDS_FILE)])
                 if _P(VO_FILE).exists() and _P(WORDS_FILE).exists() else None)
        if made_() is None or rec.get(VO_FILE, {}).get("fp") != fp_t or rec.get(VO_FILE, {}).get("made") != made_():
            x_ = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "vo_intro.mp3", "-ac", "1", "-ar",
                                               "44100", "-f", "f32le", "-"], capture_output=True, check=True).stdout,
                               np.float32)
            y_, nw_, rep_ = house_joins.tighten_pauses(x_, 44100, json.load(open("vo_words.json")), TIGHT_GAP)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", "-",
                            "-c:a", "pcm_s16le", VO_FILE], input=np.clip(y_, -1, 1).astype(np.float32).tobytes(),
                           check=True)
            json.dump(nw_, open(WORDS_FILE, "w"))
            rec[VO_FILE] = {"fp": fp_t, "made": made_(), "len_s": [round(len(x_) / 44100, 3), round(len(y_) / 44100, 3)],
                            **rep_}
            save()
            print(f"narration: pauses tightened to {TIGHT_GAP} s, {len(x_) / 44100:.2f} s -> {len(y_) / 44100:.2f} s")
        global PRE, APRE
        wt_ = json.load(open(WORDS_FILE))
        PRE = _flow_pre(wt_)
        APRE = max(0.0, PRE)
        dur = round(-PRE + max(w_[2] for w_ in wt_) + TAIL, 2)
    else:
        vo_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                       "vo_intro.mp3"], capture_output=True, text=True, check=True).stdout)
        dur = round(1.6 + vo_len + 1.4, 2)
    # ---- the footage (cheap): remade whenever what it is cut from changes
    a, b = IN["bg_span"]
    t_bg = max(b - a, dur + 1)
    fp_bg = _fp({"src": PLAN["source"], "offset": off, "tile": [x, y, w_, h_], "a": a, "t": t_bg, "fps": 30})
    if not _P("bgclip.mp4").exists() or rec.get("bgclip.mp4", {}).get("fp") != fp_bg:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{a - off}", "-t", f"{t_bg}", "-i", src,
                        "-vf", f"crop={w_}:{h_}:{x}:{y},scale=1920:1080:flags=lanczos,unsharp=5:5:0.6,fps=30", "-an",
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
    fx = _defendant_face(faces, a + 1.6) if faces else None
    if fx is None:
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
    if MUG_SRC is not None:                              # the real booking photo, framed on his face like the still
        _face_crop(Image.open(MUG_SRC).convert("RGB"), 520, int(520 * 1.15)).save(MUG_FILE, quality=95)
    return dur, tuple(float(v) for v in fx[:4])


# ---- the mugshot (Nathan 2026-10-12 on the Henson pilot: "yeah mug shot in the intro also ... i was expecting the
# motion graphic paper you made with his mug shot"): intro "mugshot" = a booking photo (path absolute or relative to
# the plan's folder). It fills the desk's photo slot and pops beside the frozen face as the voice says the name. A plan
# without it keeps the hearing close-up in the slot and no pop, exactly as before.
MUG_FILE = "mugshot_face.jpg"
MUG_SRC = None
if IN.get("mugshot"):
    MUG_SRC = _P(IN["mugshot"]) if _P(IN["mugshot"]).is_absolute() else _PLAN_PATH.parent / IN["mugshot"]
    if not MUG_SRC.is_file():
        sys.exit(f"house_intro: intro.mugshot {MUG_SRC} is missing")


def _face_crop(m, w, h, face_frac=0.42, eye_line=0.42):
    """A w x h crop of a booking photo with the face centred left-right, its centre at eye_line of the height and the
    face about face_frac of the height (as tools/house_cards.face_crop frames the outcome card's photo); a plain
    centre crop when no face is found."""
    from identity import faces_in
    a = np.asarray(m)[:, :, ::-1].copy()
    faces = faces_in(a, 0.6)
    if not faces:
        print(f"mugshot: no face found in {MUG_SRC.name}; centre crop")
        s = max(w / m.width, h / m.height)
        r = m.resize((int(m.width * s) + 1, int(m.height * s) + 1), Image.LANCZOS)
        return r.crop(((r.width - w) // 2, (r.height - h) // 2, (r.width - w) // 2 + w, (r.height - h) // 2 + h))
    fx, fy, fw, fh = (float(v) for v in max(faces, key=lambda f: f[2] * f[3])[:4])
    ch = min(m.height, fh / face_frac)
    cw = ch * w / h
    if cw > m.width:
        cw = m.width
        ch = cw * h / w
    cx, cy = fx + fw / 2, fy + fh / 2
    x0 = min(max(0.0, cx - cw / 2), m.width - cw)
    y0 = min(max(0.0, cy - eye_line * ch), m.height - ch)
    return m.crop((round(x0), round(y0), round(x0 + cw), round(y0 + ch))).resize((w, h), Image.LANCZOS)


DUR, FACE_BOX = _prep()
FACE = box_center(FACE_BOX)
W, H, FPS, SR = 1920, 1080, 30, 48000
VO = -PRE if FLOW else 1.6                                # picture time the narration's take starts at
ROOT = str(REPO).replace("\\", "/") + "/"
ANTON = ROOT + "assets/fonts/Anton-Regular.ttf"
MONO, MONOB = "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"
ARIALB, ARIAL = "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"
HAND = "C:/Windows/Fonts/segoeprb.ttf"
RED, YEL = (220, 30, 30), (255, 226, 60)
_F = {}


def F(p, s):
    return _F.setdefault((p, s), ImageFont.truetype(p, s))


WD = json.load(open(WORDS_FILE))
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
# Resolve the exact output frame that first enters the freeze scene. A reviewed
# override is tied to that source frame and does not silently carry to another shot.
if "freeze" in T:
    import numpy as _np
    from identity import faces_in as _faces_in
    _freeze_t = freeze_frame_time(T["freeze"], FPS)
    _source_t = float(IN["bg_span"][0]) + _freeze_t
    try:
        _result = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{_freeze_t:.9f}", "-i", "bgclip.mp4",
                                  "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
        if _result.returncode or len(_result.stdout) != 1920 * 1080 * 3:
            raise ValueError("could not decode the actual freeze frame")
        import hashlib as _hashlib
        _frame_sha = _hashlib.sha256(_result.stdout).hexdigest()
        _fx = reviewed_box(IN.get("freeze_face"), _source_t, FPS, frame_sha256=_frame_sha)
        if _fx is None:
            _lim = PLAN.get("face_x_limits", {}).get("defendant", [0, 1920])
            _fs = [f for f in _faces_in(_np.frombuffer(_result.stdout, _np.uint8).reshape(1080, 1920, 3), 0.5)
                   if _lim[0] <= f[0] + f[2] / 2 <= _lim[1]]
            _fx = _defendant_face(_fs, _source_t)
            if _fx is None:
                _tr = _np.load(_P("track.npz"))["defendant"]
                _k = int(round((_source_t - PLAN["span"][0]) * FPS))
                _fx = checked_box([float(v) for v in _tr[min(max(_k, 0), len(_tr) - 1)]])
                _prior = PLAN.get("face_priors", {}).get("defendant")
                if not _prior or not near_reference(_fx, prior_box(_prior)):
                    raise ValueError("no credible detected face and the measured track disagrees with the defendant prior")
        FACE_BOX = checked_box([float(v) for v in _fx[:4]])
        FACE = box_center(FACE_BOX)
    except (OSError, KeyError, IndexError, ValueError) as _exc:
        sys.exit(f"house_intro: {_exc}. Review source frame {_source_t:.9f} in the 1920x1080 defendant tile; "
                 "set intro.freeze_face {source_s, frame_sha256, box:[x,y,width,height], source:visual-review note}, "
                 "or choose a clear freeze moment.")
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
MUG_CAPTION = mugshot_caption(IN)
shadowed(DESK, print_photo(MUG_FILE, 520, MUG_CAPTION) if MUG_SRC else print_photo("still_face.jpg", 520, "the defendant"),
         (330, 380), 4)                                  # the mugshot slot: the plan's booking photo, else a hearing still
if IN.get("note"):                                       # the sticky note is optional
    note = Image.new("RGBA", (330, 300), (255, 236, 110, 255))
    ImageDraw.Draw(note).text((24, 40), IN["note"], font=F(HAND, 40), fill=(40, 40, 120))
    shadowed(DESK, note, (2040, 1320), 7, depth=10)
d0 = ImageDraw.Draw(DESK, "RGBA")
d0.rounded_rectangle((1500, 1640, 2150, 1672), 14, fill=(20, 20, 30))                # pen
d0.rounded_rectangle((2110, 1638, 2190, 1674), 8, fill=(185, 185, 195))
BASE = DESK
# the freeze's mugshot pop lands as the voice says the name (the freeze itself lands _LEAD["freeze"] before its word)
MUG_CARD = print_photo(MUG_FILE, 360, MUG_CAPTION) if MUG_SRC and "freeze" in T else None
if MUG_CARD is not None:
    T["mug"] = T["freeze"] - _LEAD["freeze"]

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
TAG = ((IN["name"].upper(), age_label(IN)) if IN.get("name_verified") else ("THE DEFENDANT", ""))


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


# ---- B-roll: each broll scene's asset, its slot under the narration and, for a video, the asset seconds it plays.
# A video plays at 1x and may hold its last frame BROLL_HOLD_S at most; a clip shorter than that stops the render here,
# before any frame is drawn (house_plan.check_scenes estimates the same from the script).
BROLL = {}
for _i, _x in enumerate(SCENES):
    if _x["kind"] != "broll":
        continue
    _a = BROLL_LIB[_x["asset"]]
    _slot = (EFF[_i + 1] if _i + 1 < len(SCENES) else DUR) - STARTS[_i]
    _clip = broll_clip(_x, _a, _slot + 0.3) if _a["kind"] == "video" else None
    if _clip is not None and _clip[1] - _clip[0] < _slot - BROLL_HOLD_S:
        sys.exit(f"house_intro: broll {_x['asset']!r} has {_clip[1] - _clip[0]:.1f} s of footage ({_clip[0]:g}-"
                 f"{_clip[1]:g}) for a {_slot:.1f} s slot under the narration (it may hold its last frame "
                 f"{BROLL_HOLD_S:g} s at most) - give it a longer src or start the next scene sooner")
    BROLL[_i] = {"asset": _a, "slot": _slot, "clip": _clip}
BR = {}                                                   # broll scene index -> its decoder / prepared photo
_BROLL_TAG = []                                           # the ILLUSTRATIVE IMAGERY label, built once


def _broll_tag():
    """The label every broll frame carries (the approved stolen-car revision: Arial 32, white on black at 55 %,
    12 px padding, top-left at 40, 36)."""
    if not _BROLL_TAG:
        fnt = F(ARIAL, 32)
        asc, desc = fnt.getmetrics()
        tag = Image.new("RGBA", (int(math.ceil(fnt.getlength(BROLL_LABEL))) + 24, asc + desc + 24), (0, 0, 0, 140))
        ImageDraw.Draw(tag).text((12, 12), BROLL_LABEL, font=fnt, fill=(255, 255, 255, 255))
        _BROLL_TAG.append(tag)
    return _BROLL_TAG[0]


def _graded(img, grade):
    """img with the library's ffmpeg grade (an eq=... filter) applied."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                        f"{img.width}x{img.height}", "-i", "-", "-vf", grade, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       input=img.tobytes(), capture_output=True)
    if r.returncode or len(r.stdout) != img.width * img.height * 3:
        sys.exit(f"house_intro: the broll grade {grade!r} failed (rc {r.returncode}): {r.stderr[-300:]!r}")
    return Image.frombytes("RGB", img.size, r.stdout)


def draw_broll(t, i):
    """Licensed stock filling the frame (cover crop on the asset's focus), labelled ILLUSTRATIVE IMAGERY: a photo
    pushes in 1.00 -> 1.06, eased over its slot; a video plays its clip at 1x, then holds its last frame."""
    b = BROLL[i]
    a, slot, lt = b["asset"], b["slot"], t - STARTS[i]
    fx, fy = (float(v) for v in (a.get("focus") or (0.5, 0.5)))
    st = BR.get(i)
    if a["kind"] == "photo":
        if st is None:
            from PIL import ImageOps
            im = ImageOps.exif_transpose(Image.open(a["file"])).convert("RGB")
            s = max(2 * W / im.width, 2 * H / im.height)     # 2x the frame, so the push never upscales
            im = im.resize((max(2 * W, round(im.width * s)), max(2 * H, round(im.height * s))), Image.LANCZOS)
            st = BR[i] = {"img": _graded(im, a["grade"]) if a.get("grade") else im}
        im = st["img"]
        bw, bh = 2 * W, 2 * H
        bx, by = fx * (im.width - bw), fy * (im.height - bh)
        z = 1 + 0.06 * eio(lt / max(slot, 0.1))
        vw, vh = bw / z, bh / z
        x0, y0 = bx + fx * (bw - vw), by + fy * (bh - vh)  # the focus point stays put as it pushes in
        f = im.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + vw, y0 + vh)).convert("RGBA")
    else:
        if st is None:
            c0, c1 = b["clip"]
            vf = (f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                  f"crop={W}:{H}:(iw-{W})*{fx}:(ih-{H})*{fy},setsar=1" + (f",{a['grade']}" if a.get("grade") else ""))
            st = BR[i] = {"dec": subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{c0}", "-t", f"{c1 - c0}",
                                                   "-i", a["file"], "-vf", vf, "-an", "-f", "rawvideo", "-pix_fmt",
                                                   "rgb24", "-"], stdout=subprocess.PIPE), "last": None, "n": 0}
        while st["n"] <= int(lt * FPS):                    # one asset frame per output frame; then it holds
            raw = st["dec"].stdout.read(W * H * 3)
            st["n"] += 1
            if len(raw) < W * H * 3:
                st["n"] = 10 ** 9
                break
            st["last"] = Image.frombytes("RGB", (W, H), raw)
        if st["last"] is None:
            sys.exit(f"house_intro: broll {a['id']!r} ({a['file']}) gave no frames for {b['clip']}")
        f = st["last"].convert("RGBA")
    f.alpha_composite(_broll_tag(), (28, 24))              # the label's text sits at 40, 36
    return f


def draw_scene(i, t, live):
    """Scene i's picture at intro time t (any scene: the dissolves draw the previous one by its index)."""
    kind = SCENES[i]["kind"]
    if kind == "replay":
        return draw_replay(t, i)
    if kind == "broll":
        return draw_broll(t, i)
    return draw_piece(kind, t, live, t - STARTS[i])


def draw(t, live):
    return draw_scene(scene_index(t), t, live)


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
        if FLOW:                                         # eased out before the freeze takes the picture
            lt = eo((t - 0.3) / 0.35) * (1 - eio((t - min(3.4, T.get("freeze", 99.0) - 0.55)) / 0.3))
        else:
            lt = eo((t - 0.3) / 0.35) * (1 - c((t - 3.4) / 0.3))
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
        z = 1 + (zoom_limit(FACE_BOX) - 1) * k
        img, x0, y0 = zoom(freeze, z, FACE)
        f = ImageEnhance.Color(img).enhance(1 - 0.75 * k).convert("RGBA")
        d = ImageDraw.Draw(f, "RGBA")
        expansion = 1 + .08 * (1 - eob(c((t - T["freeze"] - .08) / .25)))
        bb = transformed_brackets(FACE_BOX, z, (x0, y0), expansion)
        brackets(d, bb, RED, c((t - T["freeze"] - .08) / .1), 70, 9)
        ta = T["freeze"] + .25
        s_, age = TAG
        full_width = max(F(MONOB, 62).getlength(s_), F(MONOB, 48).getlength(age) if age else 0) + 44
        mug = MUG_CARD
        photo_size = mug.rotate(-4, expand=True).size if mug is not None else None
        try:
            side, name_scale, photo_scale = fit_sides(bb, full_width, photo_size)
            name_font, age_font = int(62 * name_scale), int(48 * name_scale)
            name_width = max(F(MONOB, name_font).getlength(s_), F(MONOB, age_font).getlength(age) if age else 0) + 44
            # Padding does not scale with the letters; reduce a point if rounding needs it.
            name_space = bb[0] - 80 if side.startswith("left") else W - bb[2] - 80
            while name_width > name_space and name_font > 44:
                name_font -= 1
                age_font = int(name_font * 48 / 62)
                name_width = max(F(MONOB, name_font).getlength(s_), F(MONOB, age_font).getlength(age) if age else 0) + 44
            age_y = name_font + 42
            name_height = age_y + age_font + 28 if age else name_font + 28
            if mug is not None and photo_scale < 1:
                mug = mug.resize((int(mug.width * photo_scale), int(mug.height * photo_scale)), Image.LANCZOS)
                photo_size = mug.rotate(-4, expand=True).size
            nr, pr = side_layout(bb, name_width, name_height, photo_size, name_side=side)
        except ValueError as exc:
            sys.exit(f"house_intro: {exc}")
        if t >= ta:
            typed_tag(f, s_, ta, t, (nr[0] + 22, nr[1] + 14), size=name_font)
            if age:
                typed_tag(f, age, ta + len(s_) / 22 + .15, t, (nr[0] + 22, nr[1] + 14 + age_y), size=age_font)
        if mug is not None and t >= T["mug"]:
            k2 = min(1.0, eob(c((t - T["mug"]) / .3)))
            card = mug.resize((max(1, int(mug.width * k2)), max(1, int(mug.height * k2))), Image.BILINEAR)
            cw, ch = card.rotate(-4, expand=True).size
            mx = pr[0] + (pr[2] - pr[0] - cw) / 2
            my = pr[1] + (pr[3] - pr[1] - ch) / 2
            shadowed(f, card, (int(mx), int(my)), -4, depth=18)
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
    live_ = Image.frombytes("RGB", (W, H), raw)
    fr = draw(t, live_).convert("RGB")
    if FLOW:                                             # an eased 0.25 s dissolve into the desk scene (was a hard cut)
        for i_, (x_, e_) in enumerate(zip(SCENES, EFF)):
            if x_["kind"] == "desk" and i_ > 0 and e_ <= t < e_ + 0.25 and SCENES[i_ - 1]["kind"] not in ("replay", "paper"):
                prev_ = draw_scene(i_ - 1, t, live_).convert("RGB")
                fr = Image.blend(prev_, fr, eio((t - e_) / 0.25))
    for i_, e_ in enumerate(EFF):                         # an eased 0.25 s dissolve into each broll scene
        if SCENES[i_]["kind"] == "broll" and e_ <= t < e_ + 0.25 and scene_index(t) == i_:
            fr = Image.blend(draw_scene(i_ - 1, t, live_).convert("RGB"), fr, eio((t - e_) / 0.25))
    ft = t - T.get("freeze", -9.0)
    if 0 <= ft < 0.25:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - ft / 0.25) * 0.85)
    for x_, st_ in zip(SCENES, STARTS):
        rt = t - st_
        if x_["kind"] == "replay" and 0 <= rt < 0.2:
            fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 255, 255)), (1 - rt / 0.2) * 0.5)
    if not FLOW and t > DUR - 0.6:                       # flow: no fade to black, the finish dissolves it into the body
        fr = Image.blend(fr, Image.new("RGB", (W, H), (0, 0, 0)), (t - (DUR - 0.6)) / 0.6)
    enc.stdin.write(fr.tobytes())
    written += 1
enc.stdin.close()
rc = enc.wait()
dec.kill()
for st_ in RP.values():
    st_["dec"].kill()
for st_ in BR.values():
    if "dec" in st_:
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


mix = np.zeros(int(SR * (DUR + APRE + 2)), np.float32)   # flow: the audio starts APRE s before the picture


def put(x, t, g):
    i = int(max(0, t + APRE) * SR)
    k = min(len(x), len(mix) - i)
    if k > 0:
        mix[i:i + k] += x[:k] * g


# Sound (Nathan 2026-09-30: "the sounds are also a little loud i feel like they could be more refined"): every effect
# about 6 dB under the old levels and softened (house_trim.soft), and the music bed ducks ~7 dB while the narration
# speaks.
def sfx(name, n=None):
    x = load(str(SFX / f"{name}.mp3"))
    return soft(x if n is None else x[:n], SR)


vo = load(VO_FILE)
VO_TRIM = (len(load(VO_FILE, trim=False)) - len(vo)) / SR    # the take's leading silence load() dropped
music = load(str(SFX / "music_bed.mp3"), trim=False)[: int(SR * (DUR + APRE))]
env = np.ones(len(music), np.float32)
fi, fo = int(SR * 0.8), int(SR * 1.2)
env[:fi] = np.linspace(0, 1, fi)
env[-fo:] = np.linspace(1, 0, fo)
duck = np.ones(len(music), np.float32)                   # the bed sits lower while the narration speaks
v_env = np.abs(np.pad(vo, (int((VO + APRE) * SR), 0)))[: len(music)]
if len(v_env):
    k = int(SR * 0.25)
    v_env = np.convolve(v_env, np.ones(k, np.float32) / k, "same")
    duck[: len(v_env)] = 1 - 0.55 * np.clip(v_env / (v_env.max() * 0.25 + 1e-6), 0, 1)
put(music * env * duck, -APRE, 0.16)
put(vo, VO, 1.0)
wh = sfx("sfx_whoosh")
if "freeze" in T:
    put(sfx("shutter_1"), T["freeze"], 0.4)
for k_, lead in (("desk", 0.4), ("paper", 0.3)):
    if k_ in T:
        put(wh, T[k_] - lead, 0.18)
for x_, st_ in zip(SCENES, STARTS):                      # into each replay and each broll: a softer whoosh
    if x_["kind"] in ("replay", "broll"):
        put(wh, st_ - 0.25, 0.14)
if "card" in T:
    put(sfx("sfx_boom"), T["card"], 0.45)
if "desk" in T:
    put(sfx("sfx_paper"), T["desk"] - 0.2, 0.25)
if "mug" in T:                                           # the photo landing beside the frozen face
    put(sfx("sfx_paper"), T["mug"], 0.15)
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
out = np.clip(mix[: int(SR * (DUR + APRE))], -1, 1).astype(np.float32)
out.tofile("intro.f32")
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "intro_video.mp4", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                "-i", "intro.f32", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "casefile_intro.mp4"], check=True)
# what the finish needs to join the intro (tools/house_joins.py): where its picture starts in its audio, and where the
# narration is heard (1x seconds of the audio track); the sha ties the record to this casefile_intro.mp4
_nar = [round(max(0.0, VO + APRE + min(x_[1] for x_ in WD) - VO_TRIM), 3),
        round(VO + APRE + max(x_[2] for x_ in WD) - VO_TRIM, 3)]
json.dump({"joins": JOINS, "picture_s": DUR, "audio_preroll_s": APRE, "audio_s": round(DUR + APRE, 3), "narration_s": _nar,
           "vo_trim_s": round(VO_TRIM, 3), "intro_sha256": _file_sha("casefile_intro.mp4")},
          open("casefile_intro.json", "w"), indent=1)
print("done", {k: round(v, 2) for k, v in T.items()}, f"[{JOINS}: picture {DUR:.2f} s, narration lead {PRE:.2f} s, "
      f"narration {_nar[0]:.2f}-{_nar[1]:.2f} s of the audio]")
