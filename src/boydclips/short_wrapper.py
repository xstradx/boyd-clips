"""Continuous narration/SFX presentation over the locked Short timeline."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import subprocess
from pathlib import Path

from . import render
from .short_validator import MAX_S


def wrapper_timing(plan: dict, body_duration: float, cfg: dict, fps: int = 30,
                   voice_duration: float | None = None, lead_duration: float = 0) -> dict:
    """Play the hook once; mute its continuing pictures only during narration."""
    if not 0 < float(plan["duration_s"]) <= MAX_S:
        raise ValueError(f"wrapper body must be a Short of at most {MAX_S:.0f} s")
    hook = plan["beats"][0]
    if hook["role"] != "press":
        raise ValueError("wrapper live hook must be the locked opening press")
    first = plan["segments"][0]
    words = [w for w in plan["word_stream"] if float(w["src_t"]) < float(hook["end_s"])]
    start_word = next((w for w in words if w["w"].lower().strip('.,?!') == "why"), words[0])
    start_frame = round(float(start_word["t"]) * fps)
    start_trim = start_frame / fps
    hook_end = round((float(hook["end_s"]) - float(first[0])) * fps) / fps
    if hook_end <= start_trim or float(hook["start_s"]) != float(first[0]):
        raise ValueError("wrapper hook must start at the body's opening")
    narration = cfg.get("narration") or {}
    if narration.get("case_key") != plan["case_key"]:
        raise ValueError("wrapper needs a narration track for this exact case")
    if voice_duration is None or voice_duration <= 0:
        raise ValueError("wrapper requires a measured narration duration")
    hook_s = hook_end - start_trim
    lead_s = round(lead_duration * fps) / fps
    duration = body_duration - start_trim + lead_s
    # Resume at the next timed word, without moving or replaying any pictures.
    voice_end = hook_s + voice_duration
    next_words = [float(w["t"]) - start_trim for w in plan["word_stream"]
                  if float(w["t"]) - start_trim >= voice_end]
    resume = min(next_words) if next_words and min(next_words) - voice_end <= .3 else voice_end
    if lead_s:
        lead = cfg["lead_in"]
        if lead_s < voice_duration or duration > MAX_S:
            raise ValueError(f"lead-in must contain the VO and keep the Short within {MAX_S:.0f} seconds")
        if (abs(float(lead["source_end_s"]) - float(plan["segments"][1][0])) > .002
                or float(lead["source_start_s"]) < float(first[1])
                or abs(float(lead["source_end_s"]) - float(lead["source_start_s"]) - lead_s) > 1 / fps):
            raise ValueError("lead-in must immediately precede the explanation in source order")
        resume = hook_s + lead_s
    if resume >= duration - float(cfg.get("cta_s", 5.0)):
        raise ValueError("narration would cover the ending; supply a shorter VO")
    ding, click = float(narration["defendant_s"]), float(narration["boyd_s"])
    if not 0 <= ding < click < voice_duration:
        raise ValueError("defendant/Boyd mentions must be timed inside the VO")
    hit = cfg["sfx"]["hit"]
    hit_duration = float(hit["trim_end_s"]) - float(hit.get("trim_start_s", 0))
    if not 0 < hit_duration <= hook_s:
        raise ValueError("hit must fit inside the live hook and end on its last words")
    return {"start_frame": start_frame, "start_trim_s": start_trim, "hook_s": hook_s,
            "hook_text": " ".join(w["w"] for w in words if float(w["t"]) >= float(start_word["t"])),
            "last_word": words[-1]["w"], "hit_s": hook_s - hit_duration, "hit_end_s": hook_s,
            "vo_start_s": hook_s, "voice_duration_s": voice_duration, "voice_end_s": voice_end,
            "resume_s": resume, "resume_body_s": resume + start_trim - lead_s,
            "lead_in_s": lead_s, "hook_end_frame": round(hook_end * fps),
            "ding_s": hook_s + ding, "click_s": hook_s + click,
            "circle_end_s": resume,
            "arrow_end_s": resume,
            "body_duration_s": body_duration, "duration_s": duration,
            "body_segments": plan["segments"], "whoosh_s": duration - float(cfg.get("cta_s", 5.0))}


def prepare_captions(source: Path, output: Path, timing: dict) -> None:
    """Keep original karaoke outside VO; remove its events during muted B-roll."""
    def seconds(stamp):
        h, m, s = stamp.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    lines = []
    lead_s = timing.get("lead_in_s", 0)
    visible = [(0, timing["vo_start_s"], 0),
               (timing["resume_s"] - lead_s, timing["duration_s"] - lead_s, lead_s)]
    for line in source.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("Dialogue:"):
            lines.append(line)
            continue
        fields = line.split(",", 9)
        a, b = (seconds(fields[i]) - timing["start_trim_s"] for i in (1, 2))
        for lo, hi, shift in visible:
            left, right = max(a, lo), min(b, hi)
            if right - left >= .01:
                row = fields.copy()
                row[1:3] = [render._ass_time(left + shift), render._ass_time(right + shift)]
                lines.append(",".join(row))
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _overlays(path: Path, timing: dict, comp: dict, cfg: dict) -> dict:
    """Use the existing ASS renderer for a red ring, red arrow and CTA."""
    def center(role, at):
        elapsed, index = 0.0, 0
        for index, (a, b) in enumerate(timing["body_segments"]):
            elapsed += b - a
            if at + timing["start_trim_s"] < elapsed:
                break
        slot = comp["tile_map"][role]
        window = comp["segments"][index][slot]
        return float(window["subject_x"]), float(window["subject_y"]) + (960 if slot == "bottom" else 0)

    dx, dy = center("defendant", timing["ding_s"])
    bx, by = center("boyd", timing["click_s"])
    rx, ry = 260, 290
    x, y = max(15, min(1080 - 2 * rx - 15, dx - rx)), max(15, dy - ry)
    k = .55228475
    ellipse = (f"m {rx} 0 b {rx + k * rx:.1f} 0 {2 * rx} {ry - k * ry:.1f} {2 * rx} {ry} "
               f"b {2 * rx} {ry + k * ry:.1f} {rx + k * rx:.1f} {2 * ry} {rx} {2 * ry} "
               f"b {rx - k * rx:.1f} {2 * ry} 0 {ry + k * ry:.1f} 0 {ry} "
               f"b 0 {ry - k * ry:.1f} {rx - k * rx:.1f} 0 {rx} 0")
    ring = f"{{\\an7\\pos({x:.1f},{y:.1f})\\p1\\1a&HFF&\\3c&H0000FF&\\bord14\\shad0}}{ellipse}"
    # Keep the arrow beside Boyd's head; the tip touches its upper-right edge.
    tip = (min(1000, bx + 155), max(70, by - 155))
    start = (min(1020, bx + 340), max(40, by - 360))
    vx, vy = tip[0] - start[0], tip[1] - start[1]
    length = math.hypot(vx, vy)
    ux, uy = vx / length, vy / length
    nx, ny = -uy, ux
    neck = (tip[0] - 58 * ux, tip[1] - 58 * uy)
    points = [(start[0] + 10 * nx, start[1] + 10 * ny), (neck[0] + 10 * nx, neck[1] + 10 * ny),
              (neck[0] + 35 * nx, neck[1] + 35 * ny), tip,
              (neck[0] - 35 * nx, neck[1] - 35 * ny), (neck[0] - 10 * nx, neck[1] - 10 * ny),
              (start[0] - 10 * nx, start[1] - 10 * ny)]
    ax, ay = min(p[0] for p in points), min(p[1] for p in points)
    polygon = "m " + " l ".join(f"{px-ax:.1f} {py-ay:.1f}" for px, py in points + points[:1])
    arrow = f"{{\\an7\\pos({ax:.1f},{ay:.1f})\\p1\\1c&H2020FF&\\bord3\\shad0}}{polygon}"
    # This line sits on the defendant's lower torso, above the karaoke rail.
    cta = "{\\an5\\pos(540,795)}FULL VIDEO OUT NOW"
    events = [(timing["ding_s"], timing["circle_end_s"], ring),
              (timing["click_s"], timing["arrow_end_s"], arrow),
              (timing["whoosh_s"], timing["duration_s"], cta)]
    fontsize = round(60 * render.ass_font_scale("Anton"), 1)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Wrapper,Anton,{fontsize},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,1,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    path.write_text(header + "\n".join(
        f"Dialogue: 1,{render._ass_time(a)},{render._ass_time(b)},Wrapper,,0,0,0,,{text}"
        for a, b, text in events) + "\n", encoding="utf-8")
    return {"defendant_circle_box": [x, y, x + 2 * rx, y + 2 * ry],
            "boyd_arrow_tip": list(tip), "cta_center": [540, 795]}


def render_wrapper(body: Path, output: Path, plan: dict, comp: dict, short_cfg: dict,
                   *, captions_path: Path | None = None) -> dict:
    cfg = short_cfg.get("wrapper") or {}
    if not cfg.get("enabled", False):
        return {"enabled": False, "file_path": str(body)}
    body, output = body.resolve(), output.resolve()
    if body == output:
        raise ValueError("wrapper output must not overwrite the locked body")
    sound_names = ("hit", "ding", "click", "whoosh")
    sounds = [dict(cfg["sfx"][name], path=str(Path(cfg["sfx"][name]["path"]).resolve())) for name in sound_names]
    for sound in sounds:
        if not Path(sound["path"]).is_file():
            raise FileNotFoundError(sound["path"])
    narration = cfg.get("narration") or {}
    voice = Path(narration.get("path") or "missing-narration.wav").resolve()
    if not voice.is_file():
        raise FileNotFoundError(f"local narration missing: {voice}")
    if captions_path is None or not captions_path.is_file():
        raise FileNotFoundError("wrapper needs the original ASS and a body rendered without burned captions")
    fps = int(short_cfg.get("fps", 30))
    lead = cfg.get("lead_in") or {}
    lead_path = Path(lead["path"]).resolve() if lead else None
    if lead_path is not None and not lead_path.is_file():
        raise FileNotFoundError(f"explanation lead-in missing: {lead_path}")
    timing = wrapper_timing(plan, render.probe_duration(body), cfg, fps, render.probe_duration(voice),
                            render.probe_duration(lead_path) if lead_path else 0)
    output.parent.mkdir(parents=True, exist_ok=True)
    ass = output.with_suffix(".wrapper.ass")
    caption_ass = output.with_suffix(".karaoke.ass")
    prepare_captions(captions_path, caption_ass, timing)
    geometry = _overlays(ass, timing, comp, cfg)
    fonts = Path(__file__).resolve().parents[2] / "assets/fonts"
    esc = lambda p: p.as_posix().replace(":", r"\:").replace("'", r"\'")
    vs, ve = timing["vo_start_s"], timing["resume_s"]
    filters = [f"[0:v]trim=start_frame={timing['start_frame']},setpts=PTS-STARTPTS,"
               f"ass='{esc(caption_ass)}':fontsdir='{esc(fonts)}',ass='{esc(ass)}':fontsdir='{esc(fonts)}'[v]",
               f"[0:a]atrim=start={timing['start_trim_s']},asetpts=PTS-STARTPTS,"
               "aresample=48000,aformat=channel_layouts=stereo,"
               f"aeval='if(gte(t,{vs})*lt(t,{ve}),0,val(0))|if(gte(t,{vs})*lt(t,{ve}),0,val(1))'[court]",
               f"[5:a]aresample=48000,aformat=channel_layouts=stereo,volume={narration.get('gain_db', 4)}dB,"
               f"adelay={round(vs * 1000)}:all=1[voice]"]
    if lead_path:
        boundary = timing["hook_end_frame"]
        body_start = boundary / fps
        lead_s = timing["lead_in_s"]
        # Insert only the source seconds immediately before the explanation.
        # The locked hook and full argument each play once, in source order.
        filters[:2] = [
            f"[0:v]split=2[hv][bv];[hv]trim=start_frame={timing['start_frame']}:end_frame={boundary},"
            "setpts=PTS-STARTPTS[hookv];"
            f"[bv]trim=start_frame={boundary},setpts=PTS-STARTPTS[bodyv];"
            f"[6:v]trim=end_frame={round(lead_s * fps)},setpts=PTS-STARTPTS[leadv];"
            "[hookv][leadv][bodyv]concat=n=3:v=1:a=0[picture];"
            f"[picture]ass='{esc(caption_ass)}':fontsdir='{esc(fonts)}',"
            f"ass='{esc(ass)}':fontsdir='{esc(fonts)}'[v]",
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[ha][ba];"
            f"[ha]atrim=start={timing['start_trim_s']}:end={body_start},asetpts=PTS-STARTPTS[hooka];"
            f"[ba]atrim=start={body_start},asetpts=PTS-STARTPTS[bodya];"
            f"anullsrc=r=48000:cl=stereo,atrim=duration={lead_s}[silence];"
            "[hooka][silence][bodya]concat=n=3:v=0:a=1[court]"]
    for index, (name, sound) in enumerate(zip(sound_names, sounds), 1):
        trim_end = f":end={sound['trim_end_s']}" if sound.get("trim_end_s") is not None else ""
        filters.append(f"[{index}:a]atrim=start={sound.get('trim_start_s', 0)}{trim_end},asetpts=PTS-STARTPTS,"
                       f"aresample=48000,aformat=channel_layouts=stereo,volume={sound.get('gain_db', -14)}dB,"
                       f"adelay={round(timing[name + '_s'] * 1000)}:all=1[{name}]")
    filters.append("[court][voice][hit][ding][click][whoosh]amix=inputs=6:duration=first:normalize=0,"
                   "alimiter=limit=0.80:level=false:latency=true[a]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(body)]
    for sound in sounds:
        cmd += ["-i", sound["path"]]
    cmd += ["-i", str(voice)]
    if lead_path:
        cmd += ["-i", str(lead_path)]
    mixed = output.with_name(output.stem + "_mix.mp4")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[v]", "-map", "[a]",
            *render.encode_args(short_cfg), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(mixed)]
    subprocess.run(cmd, check=True)
    # Reuse the production masterer after adding effects. It measures the
    # encoded true peak; a sample limiter alone misses AAC overshoots.
    spec = importlib.util.spec_from_file_location("wrapper_audio", fonts.parents[1] / "tools/master_audio.py")
    masterer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(masterer)
    before_audio, after_audio, _ = masterer.master(str(mixed), str(output))
    duration = render.probe_duration(output)
    if abs(duration - timing["duration_s"]) > .08:
        raise ValueError("continuous wrapper changed the remaining Short duration")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"],
                   check=True, stdout=subprocess.DEVNULL)
    record = {"enabled": True, "file_path": str(output), "body_path": str(body),
              "body_sha256": hashlib.sha256(body.read_bytes()).hexdigest(), "duration_s": duration,
              "timing": timing, "geometry": geometry, "source_segments": plan["segments"],
              "narration": dict(narration, duration_s=timing["voice_duration_s"]),
              "lead_in": lead, "full_explanation_preserved": bool(lead_path),
              "continuous_video": True, "no_freeze_or_replay": True,
              "loudness": {"before_lufs": before_audio[0], "after_lufs": after_audio[0],
                           "true_peak_dbtp": after_audio[2]},
              "sfx": dict(zip(sound_names, sounds)), "off_switch": "output.short.wrapper.enabled: false"}
    output.with_suffix(".wrapper.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record
