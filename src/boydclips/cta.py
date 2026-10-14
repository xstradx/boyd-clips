# -*- coding: utf-8 -*-
"""The Short's end card: "FULL VIDEO OUT NOW" + the real whoosh (spec/SPEC.md §4).

render.render_short burns the card and mixes the whoosh in its one pass
(end_card_plan / write_end_card_ass / end_card_audio); verify_end_card proves
both landed in the rendered file. measure_file_lufs was shared with spotlight.py (archived 2026-09-29).

The 2026-09-07 animated lower-third CTA that used to live here (plan_cta,
build_assets, ffmpeg_chain...) rendered only on the removed V2 editor; it is in
archive/2026-09-29/src/boydclips/cta_lower_third.py.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from . import layout
from .short_validator import MAX_S


ROOT = Path(__file__).resolve().parents[2]


_LUFS_RE = re.compile(r"I:\s*(-?[\d.]+)\s*LUFS")


def measure_lufs_filter(inputs: list[str], filter_complex: str, out_label: str) -> float | None:
    p = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", *inputs, "-filter_complex",
                        f"{filter_complex};[{out_label}]ebur128=peak=none[eb]", "-map", "[eb]", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace")
    m = _LUFS_RE.findall(p.stderr or "")
    return float(m[-1]) if m else None


def measure_file_lufs(path: Path) -> float | None:
    return measure_lufs_filter(["-i", str(path)], "[0:a]anull[a]", "a")


# ====================================================================== the END CARD
#
# spec/SPEC.md §4 (2026-09-28): End: "FULL VIDEO OUT NOW" + whoosh.
#
# Until today this rendered on NO route: only inside short_wrapper (OFF, and
# Moore-only), while the lower-third above used a synthesised swish and was
# force-disabled by the pipeline in three places. The end card is now its own
# ALWAYS-ON stage of render.render_short: the approved Moore wrapper's card
# (Anton, white, black outline, centred over the defendant's lower tile for
# the last `duration_s`) and the REAL whoosh the wrapper used
# (assets/sfx/user_2P6QerHOCGE/whoosh.wav, its measured trims and gain). A
# missing whoosh is an error, never a silent card without sound; after the
# render `verify_end_card` proves the text is in the frames and the whoosh
# is in the audio (cross-correlation against the file itself).

END_CARD_DEFAULTS: dict[str, Any] = {
    "text": "FULL VIDEO OUT NOW",
    # A Short with no related long-form must not promise one: it ends on the
    # channel's brand card instead (2026-10-07; short_validator.END_CARD_CHOICES).
    "no_longform_text": "TEXAS TRIAL TRACKER",
    "duration_s": 5.0,            # the approved Moore wrapper: cta_s 5.0
    # 2026-09-28 crowbar audit: pinned to the last 5 s it covered the punchline
    # and the whoosh fired over "Not when it's closed." The card now never
    # starts before the last word's sound ends; the last frame is held so it
    # stays up at least min_s (never past the Short's ceiling, max_duration_s).
    "min_s": 2.0,
    "font": "Anton",
    # 2026-09-28: 60 px plain white read as another caption on the crowbar
    # Short; the CTA is now bigger, on a red plate, and pops in.
    "font_size": 88,              # em px (through ass_font_scale)
    "box": True,                  # opaque red plate behind the words (BorderStyle 3)
    "x": 540,
    "y": 780,                     # over the defendant's tile, clear of the defendant's captions
    "outline": 16,                # with the plate: its padding around the words
    "shadow": 0,
    "whoosh": {"path": "assets/sfx/user_2P6QerHOCGE/whoosh.wav",
               "trim_start_s": 0.076, "trim_end_s": 0.284, "gain_db": -2.0},
}


def end_card_cfg(sh_cfg: dict[str, Any] | None) -> dict[str, Any]:
    c = json.loads(json.dumps(END_CARD_DEFAULTS))
    for k, v in ((sh_cfg or {}).get("end_card") or {}).items():
        if isinstance(v, dict) and isinstance(c.get(k), dict):
            c[k].update(v)
        elif v is not None:
            c[k] = v
    return c


def result_has_longform(result: dict[str, Any]) -> bool:
    """Does this Short's case have a long-form (made, being made, or made by the run a repair
    starts from)? A full run renders the Short first and its long-form next; a Short-only run
    has none unless a repair's original manifest recorded one (related_longform)."""
    return bool(result.get("workflow") != "short_only" or result.get("longform") or result.get("related_longform"))


def with_end_card_text(sh_cfg: dict[str, Any] | None, has_longform: bool) -> dict[str, Any]:
    """A copy of output.short whose end card says "FULL VIDEO OUT NOW" (end_card.text)
    only when a long-form exists or is being made for this case, and the brand card
    (end_card.no_longform_text) otherwise. The caller's config is never mutated."""
    out = dict(sh_cfg or {})
    card = dict(out.get("end_card") or {})
    c = end_card_cfg(sh_cfg)
    card["text"] = str(c["text"] if has_longform else (c.get("no_longform_text") or c["text"]))
    out["end_card"] = card
    return out


def end_card_box(c: dict[str, Any]) -> layout.Box:
    """The card's text box on the 1080x1920 canvas (measured with the font)."""
    size = int(c["font_size"])
    try:
        from PIL import ImageFont
        font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / f"{c['font']}-Regular.ttf"), size)
        l, t, r, b = font.getbbox(str(c["text"]))
        w, h = float(r - l), float(b - t)
    except Exception:  # noqa: BLE001
        w, h = 0.5 * size * len(str(c["text"])), float(size)
    pad = float(c["outline"]) + float(c["shadow"]) + 4
    return layout.Box(float(c["x"]) - w / 2 - pad, float(c["y"]) - h / 2 - pad, w + 2 * pad, h + 2 * pad,
                      "end_card", True)


def end_card_plan(sh_cfg: dict[str, Any] | None, duration_s: float,
                  speech_end_s: float | None = None) -> dict[str, Any]:
    """WHERE and WHEN the end card goes on a Short of `duration_s` seconds:
    the last `duration_s` of the config, but never before `speech_end_s` (the
    output second the last word's sound stops). `hold_s` is how long the last
    frame is held after the cut so the card is up for min_s, within the
    Short's max_duration_s. Raises FileNotFoundError when the whoosh is missing."""
    c = end_card_cfg(sh_cfg)
    wh = dict(c["whoosh"])
    path = Path(wh["path"])
    if not path.is_absolute():
        path = ROOT / path
    if not path.is_file():
        raise FileNotFoundError(f"end card whoosh missing: {path} (the wrapper's whoosh.wav; restore it)")
    start = max(0.0, float(duration_s) - float(c["duration_s"]))
    hold = 0.0
    if speech_end_s is not None:
        start = max(start, float(speech_end_s))
        room = min(MAX_S, float((sh_cfg or {}).get("max_duration_s", MAX_S))) - float(duration_s)
        hold = min(max(0.0, float(c["min_s"]) - (float(duration_s) - start)), max(0.0, room))
    end = float(duration_s) + hold
    return {"text": str(c["text"]), "start_s": round(start, 3), "end_s": round(end, 3), "hold_s": round(hold, 3),
            "x": int(c["x"]), "y": int(c["y"]), "font": str(c["font"]), "font_size": int(c["font_size"]),
            "outline": c["outline"], "shadow": c["shadow"], "box_plate": bool(c.get("box", True)),
            "whoosh": {**wh, "path": str(path.resolve()), "at_s": round(start, 3)},
            "box": end_card_box(c)}


def write_end_card_ass(plan: dict[str, Any], out_path: Path) -> Path:
    from .render import _ass_time, ass_font_scale
    size = round(float(plan["font_size"]) * ass_font_scale(str(plan["font"])), 1)
    out_path.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        f"Style: EndCard,{plan['font']},{size},&H00FFFFFF,&H00FFFFFF,"
        f"{'&H001C1CDB' if plan.get('box_plate', True) else '&H00000000'},&H80000000,-1,0,0,0,100,100,0,0,"
        f"{3 if plan.get('box_plate', True) else 1},"
        f"{plan['outline']},{plan['shadow']},5,0,0,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 2,{_ass_time(plan['start_s'])},{_ass_time(plan['end_s'] + 0.5)},EndCard,,0,0,0,,"
        f"{{\\an5\\pos({plan['x']},{plan['y']})\\fscx70\\fscy70\\t(0,160,\\fscx100\\fscy100)}}{plan['text']}\n",
        encoding="utf-8")
    return out_path


def end_card_audio(plan: dict[str, Any], input_index: int, a_in: str, a_out: str) -> tuple[list[str], str]:
    """(extra inputs, audio filter): the whoosh, trimmed and gained exactly as
    the approved wrapper had it, mixed in at the card's start; the dialogue
    padded with silence under the held last frame (plan hold_s)."""
    wh = plan["whoosh"]
    trim_end = f":end={float(wh['trim_end_s']):.3f}" if wh.get("trim_end_s") is not None else ""
    ms = int(round(float(wh["at_s"]) * 1000))
    pad = f",apad=pad_dur={float(plan['hold_s']):.3f}" if float(plan.get("hold_s") or 0.0) > 0 else ""
    af = (f"[{input_index}:a]atrim=start={float(wh.get('trim_start_s', 0.0)):.3f}{trim_end},asetpts=PTS-STARTPTS,"
          f"aresample=48000,aformat=channel_layouts=stereo,volume={float(wh.get('gain_db', -2.0)):.2f}dB,"
          f"adelay={ms}:all=1[whoosh];"
          f"[{a_in}]aresample=48000,aformat=channel_layouts=stereo{pad}[dlg];"
          f"[dlg][whoosh]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[{a_out}]")
    return ["-i", str(wh["path"])], af


def _pcm(path: Path, start: float | None = None, dur: float | None = None, sr: int = 48000):
    import numpy as np
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{max(0.0, start):.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    proc = subprocess.run(cmd, capture_output=True, timeout=300)
    return np.frombuffer(proc.stdout, dtype=np.float32)


def verify_whoosh(short_path: Path, plan: dict[str, Any], sr: int = 48000) -> dict[str, Any]:
    """Is the whoosh audible in the rendered file, where it belongs?

    Normalised cross-correlation of the trimmed whoosh against the Short's
    audio around the card's start (peak value and lag), and the loudness rise
    of the first 0.2 s of the card over the 0.5 s before it."""
    import numpy as np
    wh = plan["whoosh"]
    ref = _pcm(Path(wh["path"]), float(wh.get("trim_start_s", 0.0)),
               (float(wh["trim_end_s"]) - float(wh.get("trim_start_s", 0.0))) if wh.get("trim_end_s") else None, sr)
    at = float(wh["at_s"])
    lead = 0.4
    y = _pcm(short_path, at - lead, lead + 1.0, sr)
    if not len(ref) or len(y) < len(ref):
        return {"audible": False, "detail": "audio could not be read"}
    ref = ref - ref.mean()
    rn = float(np.linalg.norm(ref)) + 1e-9
    n = len(y) - len(ref) + 1
    ncc = np.empty(n, dtype=np.float64)
    win = np.convolve(y.astype(np.float64) ** 2, np.ones(len(ref)), mode="valid")
    corr = np.correlate(y.astype(np.float64), ref.astype(np.float64), mode="valid")
    ncc[:] = corr / (rn * np.sqrt(win) + 1e-9)
    k = int(np.argmax(ncc))
    lag = k / sr - lead
    seg = y[int(lead * sr): int((lead + 0.2) * sr)]
    pre = y[max(0, int((lead - 0.5) * sr)): int(lead * sr)] if lead >= 0.5 else y[: int(lead * sr)]
    db = lambda a: 20 * np.log10(float(np.sqrt(np.mean(np.square(a)))) + 1e-9)  # noqa: E731
    rise = db(seg) - db(pre) if len(pre) else None
    audible = bool(float(ncc[k]) >= 0.5 and abs(lag) <= 0.05)
    return {"audible": audible, "ncc_peak": round(float(ncc[k]), 3), "lag_s": round(lag, 4),
            "level_db": round(db(seg), 1), "rise_db": round(rise, 1) if rise is not None else None,
            "detail": (f"whoosh found at {at + lag:.3f}s (NCC {float(ncc[k]):.2f}, lag {lag * 1000:+.0f} ms, "
                       f"{db(seg):.1f} dBFS)")}


def verify_end_card(short_path: Path, plan: dict[str, Any], ass_path: Path) -> dict[str, Any]:
    """The card's text in the rendered frames (the card layer's ink must be
    white there) and the whoosh in the audio."""
    import os

    import numpy as np
    w, h, fps = 1080, 1920, 25
    t = min(float(plan["start_s"]) + 1.0, float(plan["end_s"]) - 0.1)
    from .render import ffmpeg_fonts_dir
    rel_fonts = ffmpeg_fonts_dir(ROOT / "assets" / "fonts", ass_path.parent)
    n = int(round(t * fps))
    layer = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={fps}:d={t + 0.3:.2f}",
         "-vf", f"ass={ass_path.name}:fontsdir='{rel_fonts}',select='eq(n\\,{n})'", "-fps_mode", "passthrough",
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, cwd=ass_path.parent)
    frame = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{n / fps:.3f}", "-i", str(short_path), "-frames:v", "1",
                            "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    present = 0.0
    if len(layer.stdout) >= w * h * 3 and len(frame.stdout) >= w * h * 3:
        lay = np.frombuffer(layer.stdout[: w * h * 3], dtype=np.uint8).reshape(h, w, 3)
        img = np.frombuffer(frame.stdout[: w * h * 3], dtype=np.uint8).reshape(h, w, 3)
        core = lay.min(axis=2) > 200
        if core.any():
            present = float((img[core].min(axis=1) > 185).mean())
    whoosh = verify_whoosh(short_path, plan)
    return {"text": plan["text"], "start_s": plan["start_s"], "end_s": plan["end_s"],
            "text_present_frac": round(present, 3), "text_present": present >= 0.6,
            "whoosh": whoosh, "whoosh_audible": bool(whoosh.get("audible")),
            "present": bool(present >= 0.6 and whoosh.get("audible"))}
