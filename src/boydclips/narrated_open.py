"""Case-specific openings using the final approved glide renderer.

Rendering is independent of the planning model. An opening manifest supplies
timed words, semantic cards, measured camera tracks and optional sourced art.
It can render both orientations from one voice take. No generation is performed
by render(); missing assets fail before encoding.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageFont

from .censor import censor

ROOT = Path(__file__).resolve().parents[2]
STYLE = "boyd-final-glide-2026-10-05"

# Shared by both planners; empty script/cards and -1 cues for dialogue mode.
OPENING_SCHEMA = {"type": "object", "additionalProperties": False,
    "properties": {
        "mode": {"type": "string", "enum": ["dialogue", "narrated"]},
        "reason": {"type": "string"}, "script": {"type": "string"},
        "cards": {"type": "array", "items": {"type": "object", "additionalProperties": False,
            "properties": {"words": {"type": "array", "items": {"type": "integer"}},
                           "punch": {"type": "boolean"}}, "required": ["words", "punch"]}},
        "emphasis": {"type": "array", "items": {"type": "integer"}},
        "impact_word": {"type": "integer"}, "age_word": {"type": "integer"},
        "sound_mode": {"type": "string", "enum": ["restrained", "quiet"]},
        "age_value": {"type": "string"}, "age_evidence": {"type": "string"},
        "support_lines": {"type": "array", "items": {"type": "integer"}},
    }, "required": ["mode", "reason", "script", "cards", "emphasis", "impact_word",
                    "age_word", "age_value", "age_evidence", "support_lines", "sound_mode"]}

OPENING_BRIEF = """
Choose opening.mode independently for THIS hearing. Prefer dialogue when an
immediate complete courtroom exchange already grabs a stranger. Choose narrated
only when concise verified context makes the story appreciably easier to enter;
do not put a narrator in front of every strong exchange. Explain the choice.
For dialogue return empty script/cards/emphasis/support_lines, empty age fields
and -1 cues. For narrated write a short source-backed setup without invented
verdicts or unproven allegations asserted as convictions. Cite support_lines from
the numbered transcript. Split script on whitespace to number words from zero.
Choose cards by complete meaning: whole phrases appear together, dramatic words
may stand alone. Each word index appears exactly once in order. Select emphasis
and impact_word by meaning; -1 means no impact. Age is OPTIONAL: use age_value,
age_word and age_evidence only when a verified age materially helps this story;
otherwise empty strings and -1. Never mechanically repeat the poll-worker's age,
hat, graphics, script, card grouping, or cut sequence on a different hearing.
The fixed rendering style is glide, whole caption line visible, red word
highlights, restrained fluid framing, no repeated chopped effects, effects
ducked under narration, opening speed 1.25 and courtroom body speed 1.10.
Choose sound_mode=quiet when effects would distract from this story; restrained
when a small source-backed emphasis helps. Do not add an impact just to fill a cue.
"""


def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, creationflags=(0x08000000 if os.name == "nt" else 0), **kwargs)


OPENING_SPEED = 1.25          # the approved narrated opener speed; the courtroom body keeps output.short.speed
WATERMARK_ALPHA_DEFAULT = 0.24


def watermark_alpha(default: float = WATERMARK_ALPHA_DEFAULT) -> float:
    """The Short watermark's opacity from the one shared config key.

    The canonical renderer reads output.short.watermark_opacity; the opener had
    its own copy of the same number, so the two could drift. They now read the
    same key (2026-10-07, style parity).
    """
    try:
        from .config import load_config
        return float(load_config().get("output.short.watermark_opacity", default))
    except Exception:  # noqa: BLE001 - a missing config must not break a render
        return float(default)


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout)


def resolve(base, value):
    return (Path(base) / value).resolve()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


class VoiceApprovalRequired(RuntimeError):
    pass


def prepare(opening, directory, source, offset, start_s, tiles, faces,
            watermark, approve_voice=False):
    """Prepare one sourced opener, share its take between both formats.

    Tiles and initial faces come from existing case identity checks. Frames
    are tracked locally; voice generation is the sole paid operation and is
    never reached without explicit approval.
    """
    if opening.get("mode", "dialogue") == "dialogue":
        return None
    if opening.get("mode") != "narrated" or not opening.get("source_evidence"):
        raise ValueError("opening: narrated plan needs this hearing's source evidence")
    script = str(opening.get("script", "")).strip()
    count = len(script.split())
    if not count or [i for c in opening["cards"] for i in c["words"]] != list(range(count)):
        raise ValueError("opening: cards must cover this script in order")
    if opening.get("age_value") and not opening.get("age_evidence"):
        raise ValueError("opening: optional age has no source evidence")
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    script_fp = hashlib.sha256(script.encode()).hexdigest()
    vo, wp, vr = directory / "voice.mp3", directory / "words.json", directory / "voice.json"
    cached = load(vr) if vr.exists() else {}
    valid_voice = (vo.exists() and wp.exists() and cached.get("script_sha256") == script_fp
                   and cached.get("voice_sha256") == hashlib.sha256(vo.read_bytes()).hexdigest()
                   and cached.get("words_sha256") == hashlib.sha256(wp.read_bytes()).hexdigest())
    if not valid_voice:
        save(directory / "VOICE_REQUEST.json", {"script": censor(script), "characters": len(script),
             "style": STYLE, "approval_required": True, "source_evidence": opening["source_evidence"]})
        if not approve_voice:
            raise VoiceApprovalRequired(f"narrated opening needs a {len(script)}-character voice take; "
                                        f"review {directory / 'VOICE_REQUEST.json'} and authorize voice credits")
        from .config import load_env
        import base64
        import urllib.request
        load_env()
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            raise RuntimeError("opening: approved voice route has no ElevenLabs credential")
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/text-to-speech/cjVigY5qzO86Huf0OWal/with-timestamps?output_format=mp3_44100_128",
            data=json.dumps({"text": script, "model_id": "eleven_v4",
                 "voice_settings": {"stability": .5, "similarity_boost": .8, "style": .2}}).encode(),
            headers={"xi-api-key": key, "Content-Type": "application/json"})
        result = json.loads(urllib.request.urlopen(req, timeout=120).read())
        alignment = result.get("alignment") or {}
        chars, starts, ends = (alignment.get(k) or [] for k in
                             ("characters", "character_start_times_seconds", "character_end_times_seconds"))
        if not chars or not len(chars) == len(starts) == len(ends):
            raise RuntimeError("opening: voice service returned no character alignment")
        text = "".join(chars)
        words = [{"w": m.group(), "t": starts[m.start()], "e": ends[m.end() - 1]}
                 for m in re.finditer(r"\S+", text)]
        if re.findall(r"[a-z0-9']+", text.lower()) != re.findall(r"[a-z0-9']+", script.lower()):
            raise RuntimeError("opening: returned voice alignment differs from approved script")
        audio = base64.b64decode(result["audio_base64"])
        if len(audio) < 1000:
            raise RuntimeError("opening: returned audio is empty")
        # Preserve a previous take before replacing its bytes.
        for p in (vo, wp, vr):
            if p.exists():
                import shutil
                shutil.copy2(p, p.with_name(p.name + "." + script_fp[:12] + ".bak"))
        vo.write_bytes(audio)
        save(wp, words)
        save(vr, {"script_sha256": script_fp, "voice_sha256": hashlib.sha256(audio).hexdigest(),
                  "words_sha256": hashlib.sha256(wp.read_bytes()).hexdigest(),
                  "voice_id": "cjVigY5qzO86Huf0OWal", "model": "eleven_v4"})
    # Allow complete effects tails; context validates exact coverage later.
    seconds = max(duration(vo) / 1.25 + 4., 8.)
    source = Path(source).resolve()
    start = float(start_s) - float(offset)
    if start < 0:
        raise ValueError("opening: background starts before available source")
    fp = hashlib.sha256(json.dumps({"source": str(source), "size": source.stat().st_size,
        "mtime_ns": source.stat().st_mtime_ns, "start": start, "seconds": seconds,
        "tiles": tiles, "faces": faces}, sort_keys=True).encode()).hexdigest()
    bg_receipt = directory / "backgrounds.json"
    backgrounds = {}
    old = load(bg_receipt) if bg_receipt.exists() else {}
    for slot in ("defendant", "boyd"):
        crop, face = tiles[slot], faces.get(slot)
        if not face or len(face) != 4:
            raise ValueError(f"opening: {slot} needs an identified source face")
        x, y, w, h = map(int, crop)
        frames_dir, track = directory / slot, directory / (slot + ".track.json")
        frames_dir.mkdir(exist_ok=True)
        if old.get("fingerprint") != fp or not track.exists():
            # Frame directories contain only our generated assets.
            for f in frames_dir.glob("f_*.png"):
                f.unlink()
            run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(seconds),
                 "-i", str(source), "-vf", f"crop={w}:{h}:{x}:{y},fps=30", "-an", str(frames_dir / "f_%05d.png")])
            import sys
            import numpy as np
            from scipy.ndimage import gaussian_filter1d
            if str(ROOT / "tools") not in sys.path:
                sys.path.insert(0, str(ROOT / "tools"))
            from identity import faces_in
            fs = sorted(frames_dir.glob("f_*.png"))
            if not fs:
                raise ValueError(f"opening: no {slot} background frames")
            fx, fy, fw, fh = map(float, face)
            last = [fx - x + fw / 2, fy - y + fh / 2, fh]
            points = []
            for i, f in enumerate(fs):
                if i % 6 == 0:
                    detections = faces_in(np.asarray(Image.open(f).convert("RGB"))[:, :, ::-1].copy(), .5)
                    close = [b for b in detections if math.hypot(b[0] + b[2]/2 - last[0],
                              b[1] + b[3]/2 - last[1]) < max(last[2] * 1.8, 30.)]
                    if close:
                        box = min(close, key=lambda b: math.hypot(b[0] + b[2]/2 - last[0], b[1] + b[3]/2 - last[1]))
                        last = [float(box[0] + box[2]/2), float(box[1] + box[3]/2), float(box[3])]
                points.append(list(last))
            smooth = gaussian_filter1d(np.asarray(points), sigma=6., axis=0).round(3).tolist()
            save(track, smooth)
        backgrounds[slot] = {"frames": str(frames_dir), "track": str(track)}
    save(bg_receipt, {"fingerprint": fp})
    manifest = {"style": STYLE, "script": script, "voice": str(vo), "words": str(wp),
                "cards": opening["cards"], "emphasis": opening["emphasis"],
                "impact_word": opening["impact_word"] if opening["impact_word"] >= 0 else None,
                "watermark": str(Path(watermark).resolve()), "backgrounds": backgrounds,
                "source_evidence": opening["source_evidence"], "reason": opening["reason"],
                "sound_mode": opening.get("sound_mode", "restrained")}
    if opening.get("age_value"):
        manifest["age"] = {"word": opening["age_word"], "value": opening["age_value"],
                           "evidence": opening["age_evidence"]}
    path = directory / "OPENING.json"
    save(path, manifest)
    return path


def context(manifest, orientation):
    """Validate every case-dependent input before invoking preserved math."""
    path = Path(manifest).resolve()
    p, base = load(path), path.parent
    if p.get("style") != STYLE:
        raise ValueError("opening: unsupported style profile")
    if orientation not in ("vertical", "landscape"):
        raise ValueError("opening: invalid orientation")
    vo, wp = resolve(base, p["voice"]), resolve(base, p["words"])
    if not vo.is_file() or not wp.is_file():
        raise FileNotFoundError("opening: voice and measured word times are required")
    raw = load(wp)
    if not raw or any(not str(x.get("w", "")).strip() or
                      not math.isfinite(float(x["t"])) or not math.isfinite(float(x["e"])) or
                      not 0 <= float(x["t"]) < float(x["e"]) for x in raw):
        raise ValueError("opening: invalid measured word times")
    if any(float(b["t"]) < float(a["t"]) for a, b in zip(raw, raw[1:])):
        raise ValueError("opening: word times are out of order")
    norm = lambda s: re.findall(r"[a-z0-9']+", str(s).lower())
    if norm(p["script"]) != norm(" ".join(x["w"] for x in raw)):
        raise ValueError("opening: narration does not match this case's script")
    speed = OPENING_SPEED
    words = [{"w": censor(x["w"]), "t": float(x["t"]) / speed + .04,
              "e": float(x["e"]) / speed + .04} for x in raw]
    cards = [(x["words"], bool(x["punch"])) for x in p["cards"]]
    if not cards or [i for ids, _ in cards for i in ids] != list(range(len(words))):
        raise ValueError("opening: semantic cards must cover every word once, in order")
    big = set(p.get("emphasis", []))
    if any(type(i) is not int or not 0 <= i < len(words) for i in big):
        raise ValueError("opening: emphasis indexes outside narration")
    def timed(index):
        if index is None:
            return math.inf
        if type(index) is not int or not 0 <= index < len(words):
            raise ValueError("opening: cue outside narration")
        return words[index]["t"]
    impact = timed(p.get("impact_word"))
    age = p.get("age") or {}
    if age and (not age.get("evidence") or not re.fullmatch(r"\d{1,3}", str(age.get("value", "")))):
        raise ValueError("opening: age needs a verified source and value")
    age_t = timed(age.get("word"))
    art = p.get("graphic") or {}
    if art and not art.get("evidence"):
        raise ValueError("opening: graphic needs source attribution")
    art_t = timed(art.get("word"))
    graphic = Image.open(resolve(base, art["file"])).convert("RGBA") if art else None
    top, bot, tracks = [], [], []
    for slot in ("defendant", "boyd"):
        spec = p["backgrounds"][slot]
        frames = sorted(resolve(base, spec["frames"]).glob("f_*.png"))
        tr = load(resolve(base, spec["track"]))
        if not frames or len(tr) < len(frames):
            raise ValueError(f"opening: {slot} needs a measured track point for every frame")
        for xyz in tr:
            if len(xyz) != 3 or not all(math.isfinite(float(v)) for v in xyz) or xyz[2] <= 0:
                raise ValueError(f"opening: invalid {slot} face track")
        tracks.append(tr)
        if slot == "defendant":
            top = frames
        else:
            bot = frames
    sfx, user = ROOT / "assets/sfx", ROOT / "assets/sfx/user_2P6QerHOCGE"
    sounds = [(user / "ding.wav", max(0., words[0]["t"] - .04), -14., 0.)]
    if math.isfinite(impact):
        rise = impact - (words[0]["e"] + .02)
        if rise > .02:
            sounds.append((user / "riser.wav", words[0]["e"] + .02, -15.,
                           max(0., duration(user / "riser.wav") - rise)))
        sounds.append((sfx / "clean/gavel_1blow.wav", max(0., impact - .06), -4., 0.))
    if art:
        sounds.extend([(sfx / "clean/whoosh_c.wav", max(0., art_t - .25), -12., 0.),
                       (user / "click.wav", art_t + .18, -8., .48)])
    if p.get("sound_mode") == "quiet":
        sounds = []
    end = max(words[-1]["e"] + .55,
              max((s + duration(f) - trim for f, s, _, trim in sounds), default=0.) + .05,
              impact + 1.2 if math.isfinite(impact) else 0.)
    # No frozen tail silently substituted for missing moving footage.
    if any(len(fs) < math.ceil(end * 30) for fs in (top, bot)):
        raise ValueError("opening: source frames must cover the voice and complete sound tails")
    font = ROOT / "assets/fonts/Anton-Regular.ttf"
    wm = Image.open(resolve(base, p["watermark"])).convert("RGBA")
    wm = wm.resize((440, int(wm.height * 440 / wm.width)), Image.Resampling.LANCZOS)
    wm_alpha = watermark_alpha()
    wm.putalpha(wm.getchannel("A").point(lambda v: int(v * wm_alpha)))
    w, h, half = (1080, 1920, 960) if orientation == "vertical" else (1920, 1080, 960)
    ctx = dict(STYLE="glide", W=w, H=h, HALF=half, FPS=60, words=words,
               CARDS=cards, BIG=big, RED=(255, 38, 38), WHITE=(255, 255, 255),
               T_IMPACT=impact, T_GRAPHIC=art_t, T_AGE=age_t,
               AGE_VALUE=str(age.get("value", "")), graphic=graphic,
               bg_top=top, bg_bot=bot, TRK_TOP=tracks[0], TRK_BOT=tracks[1],
               _wm=wm, _cache={}, END=end, anton=lambda size: ImageFont.truetype(str(font), size))
    spec = importlib.util.spec_from_file_location("opening_" + orientation,
                ROOT / "src/boydclips/opening_templates" / (orientation + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.__dict__.update(ctx)
    return module, {"voice": vo, "sounds": sounds, "end": end, "width": w, "height": h,
                    "orientation": orientation, "speed": speed, "style": STYLE}


def render(manifest, output, orientation="vertical"):
    module, rec = context(manifest, orientation)
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Files are private intermediates; output is replaced only after success.
    video, voice, audio = (output.with_suffix(s) for s in (".video.mp4", ".voice.wav", ".audio.wav"))
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(rec["voice"]), "-af", "atempo=1.25",
         "-ar", "44100", str(voice)])
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
          "-s", f"{rec['width']}x{rec['height']}", "-r", "60", "-i", "-", "-c:v", "libx264",
          "-preset", "medium", "-crf", "12", "-pix_fmt", "yuv420p", str(video)], stdin=subprocess.PIPE,
          creationflags=(0x08000000 if os.name == "nt" else 0))
    try:
        for n in range(int(rec["end"] * 60)):
            enc.stdin.write(module.frame(n).tobytes())
        enc.stdin.close()
        if enc.wait() != 0:
            raise RuntimeError("opening: frame encoder failed")
    except BaseException:
        enc.kill()
        enc.wait()
        raise
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(voice)]
    parts = ["[0:a]aresample=48000,aformat=channel_layouts=stereo,adelay=40|40" +
             (",asplit=2[v0][vsc]" if rec["sounds"] else "[v0]")]
    for i, (f, s, g, trim) in enumerate(rec["sounds"], 1):
        cmd += ["-i", str(f)]
        parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=start={trim:.3f},"
                     f"asetpts=PTS-STARTPTS,volume={g}dB,adelay={int(max(0,s)*1000)}|{int(max(0,s)*1000)}[v{i}]")
    if rec["sounds"]:
        parts.append("".join(f"[v{i}]" for i in range(1, len(rec["sounds"]) + 1)) +
                     f"amix=inputs={len(rec['sounds'])}:normalize=0[fx]")
        parts.append("[fx][vsc]sidechaincompress=threshold=0.02:ratio=8:attack=4:release=160[fxd]")
    mix = "[v0][fxd]amix=inputs=2:normalize=0" if rec["sounds"] else "[v0]apad"
    parts.append(f"{mix},atrim=0:{rec['end']:.3f},"
                 "loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.84:attack=1:release=40:level=disabled[a]")
    run(cmd + ["-filter_complex", ";".join(parts), "-map", "[a]", "-ar", "48000", "-c:a", "pcm_s16le", str(audio)])
    tmp = output.with_name(output.stem + ".ready.mp4")
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(audio), "-c:v", "copy",
         "-c:a", "aac", "-b:a", "320k", "-shortest", str(tmp)])
    os.replace(tmp, output)
    receipt = {k: v for k, v in rec.items() if k not in ("voice", "sounds")}
    receipt.update(manifest=str(Path(manifest).resolve()), output=str(output),
                   duration_s=duration(output), fps=60,
                   source_sha256=hashlib.sha256(Path(manifest).read_bytes()).hexdigest(),
                   sounds=[{"file": f.name, "start": s, "gain_db": g, "trim": t}
                           for f, s, g, t in rec["sounds"]],
                   review="rendered; editorial playback still required")
    save(output.with_suffix(".receipt.json"), receipt)
    return receipt


def prepend(opening, body, output):
    """Preserve separate voice/body speeds; one compatible final encode."""
    probe = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                 "stream=width,height,r_frame_rate", "-of", "json", str(body)], capture_output=True, text=True)
    s = json.loads(probe.stdout)["streams"][0]
    w, h, fps = int(s["width"]), int(s["height"]), s["r_frame_rate"]
    output = Path(output)
    tmp = output.with_name(output.stem + ".ready.mp4")
    filt = (f"[0:v]scale={w}:{h}:flags=lanczos,fps={fps},setsar=1,setpts=PTS-STARTPTS[v0];"
            f"[1:v]fps={fps},setsar=1,setpts=PTS-STARTPTS[v1];"
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a0];"
            "[1:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a1];"
            "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(opening), "-i", str(body), "-filter_complex", filt,
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "11",
         "-c:a", "aac", "-b:a", "384k", "-movflags", "+faststart", str(tmp)])
    os.replace(tmp, output)
    actual = duration(output)
    expected = duration(opening) + duration(body)
    if abs(actual - expected) > .15:
        raise RuntimeError(f"opening: assembled duration {actual:.3f} differs from {expected:.3f}")
    run(["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"], capture_output=True)
    return {"opening": str(opening), "body": str(body), "duration_s": actual, "style": STYLE,
            "decode_ok": True, "opening_duration_s": duration(opening),
            "review": "assembly verified; body reviews do not cover the complete joined video"}


def joined_watch_plan(plan, manifest, body_speed, opening_duration):
    """Keep source provenance, but retime review captions to the joined export."""
    import copy
    result = copy.deepcopy(plan)
    result["output_speed"] = float(body_speed)
    result["opening_duration_s"] = float(opening_duration)
    for word in result.get("word_stream") or []:
        for key in ("t", "e"):
            word[key] = opening_duration + float(word[key]) / body_speed
    for card in result.get("captions") or []:
        for key in ("start_s", "end_s"):
            if key in card:
                card[key] = opening_duration + float(card[key]) / body_speed
    p = load(manifest)
    raw = load(resolve(Path(manifest).parent, p["words"]))
    narrated = [{"w": censor(w["w"]), "src_t": -1000. + float(w["t"]),
                 "t": .04 + float(w["t"]) / 1.25, "e": .04 + float(w["e"]) / 1.25,
                 "speaker": "narrator"} for w in raw]
    result["word_stream"] = narrated + (result.get("word_stream") or [])
    result["beats"] = [{"start_s": -1000., "end_s": -1000. + float(raw[-1]["e"]),
                        "text": censor(p["script"]), "speaker": "narrator"}] + (result.get("beats") or [])
    result["captions"] = [{"start_s": narrated[c["words"][0]]["t"], "side": "center"}
                          for c in p["cards"]] + (result.get("captions") or [])
    result.setdefault("story", {})["hook_line"] = censor(p["script"])
    return result
