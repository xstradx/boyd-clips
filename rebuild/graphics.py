"""Narration voice, case card, sting, end hold and thumbnail. Real frames only; nothing staged or AI-made."""
from __future__ import annotations
import asyncio, json, math, subprocess
from pathlib import Path
import lib

VOICE = "en-US-ChristopherNeural"   # free Microsoft voice via edge-tts; ElevenLabs "Derek" needs Nathan's OK for credits


def tts(text: str, out_mp3: Path, rate: str = "+4%") -> list[dict]:
    """Speak `text`; returns word timings [{'start','end','word'}] (seconds from the start of the mp3)."""
    import edge_tts

    async def go():
        com = edge_tts.Communicate(text, VOICE, rate=rate, boundary="WordBoundary")
        words = []
        with open(out_mp3, "wb") as f:
            async for ch in com.stream():
                if ch["type"] == "audio":
                    f.write(ch["data"])
                elif ch["type"] == "WordBoundary":
                    s = ch["offset"] / 1e7
                    words.append({"start": s, "end": s + ch["duration"] / 1e7, "word": ch["text"]})
        return words
    words = asyncio.run(go())
    # edge-tts word boundaries drop punctuation: put it back from the script so captions break on sentences
    toks = text.split()
    j = 0
    for w in words:
        while j < len(toks) and lib.norm(toks[j]) != lib.norm(w["word"]) and j + 1 < len(toks):
            if lib.norm(toks[j + 1]) == lib.norm(w["word"]):
                j += 1
                break
            j += 1
        if j < len(toks) and lib.norm(toks[j]) == lib.norm(w["word"]):
            w["word"] = toks[j]
            j += 1
    return words


def tighten_voice(mp3: Path, out: Path, keep=0.12, thresh="-42dB") -> Path:
    """Speech synthesis leaves 0.7-0.8 s of silence at every full stop; a viewer hears that as dead air. Squeeze every pause
    longer than 0.25 s down to `keep` s and strip the lead/tail silence (caption times are re-found by forced alignment)."""
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-af",
             f"silenceremove=start_periods=1:start_threshold={thresh}:start_silence=0.03:stop_periods=-1:stop_duration=0.25:stop_threshold={thresh}:stop_silence={keep}",
             "-c:a", "libmp3lame", "-q:a", "2", str(out)])
    return out


def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(str(lib.FONTS / name), size)


def case_card_png(rows: list[dict], out: Path, W=1920, H=1080):
    """A clean case-file panel (transparent PNG) for the long-form narration: label / value rows."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pw, x0 = 1180, (W - 1180) // 2
    fl, fv, fh = _font("Barlow-SemiBold.ttf", 36), _font("Barlow-ExtraBold.ttf", 58), _font("ArchivoBlack-Regular.ttf", 44)
    rows = rows[:4]
    ph = 150 + 128 * len(rows)
    y0 = (H - 280 - ph) // 2 + 40
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], 22, fill=(16, 16, 20, 232), outline=(255, 214, 0, 255), width=4)
    d.text((x0 + 48, y0 + 34), "THE CASE", font=fh, fill=(255, 214, 0, 255))
    y = y0 + 118
    for r in rows:
        d.text((x0 + 48, y), str(r.get("label", "")).upper(), font=fl, fill=(190, 190, 200, 255))
        v = str(r.get("value", ""))
        size = 58
        f = fv
        while f.getlength(v) > pw - 96 and size > 34:   # shrink, never cut a fact short
            size -= 2
            f = _font("Barlow-ExtraBold.ttf", size)
        d.text((x0 + 48, y + 40 + (58 - size) // 2), v, font=f, fill=(255, 255, 255, 255))
        y += 128
    img.save(out)
    return out


def still(video: Path, t: float, out: Path):
    lib.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(out)])
    return out


def narration_clip(bg_still: Path, card_png: Path, voice_mp3: Path, out: Path, W=1920, H=1080, voice_end=None):
    """Blurred real courtroom frame + case card, slow push-in, the narration voice. Returns duration.
    voice_end: last spoken word's end (s) - TTS files carry trailing silence that a viewer hears as dead air."""
    vd = lib.probe(voice_mp3)["duration"]
    if voice_end:
        vd = min(vd, voice_end + 0.15)
    d = round((vd + 0.35) * 30) / 30      # case card on screen ~ voice + 0.25 s lead + 0.35 s tail (3-4 s total)
    fc = (f"[0:v]scale={W}:{H},boxblur=18:2,eq=brightness=-0.22:saturation=0.6,"
          f"zoompan=z='1+0.0004*on':d={int(d * 30)}:s={W}x{H}:fps=30[bg];"
          f"[bg][1:v]overlay=0:0,format=yuv420p,setsar=1[vo];"
          f"[2:a]aresample=48000,adelay=250|250,apad,atrim=0:{d:.3f},loudnorm=I=-16:TP=-2:LRA=7[ao]")
    lib.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(bg_still), "-loop", "1", "-i", str(card_png),
             "-i", str(voice_mp3), "-filter_complex", fc, "-map", "[vo]", "-map", "[ao]", "-t", f"{d:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-r", "30", "-c:a", "pcm_s16le", "-ar", "48000",
             "-ac", "2", str(out)])
    return d, 0.25


def case_card_lower_png(rows: list[dict], out: Path, W=1920, band_top=750, band_h=330, H=1080):
    """Compact lower-third case card for the long-form's caption band (under the live two-panel picture, so both faces
    stay visible). One line: THE CASE | CHARGE value | DEAL value."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fh, fl, fv = _font("ArchivoBlack-Regular.ttf", 40), _font("Barlow-SemiBold.ttf", 30), _font("Barlow-ExtraBold.ttf", 50)
    rows = rows[:3]
    gap = 70
    parts = [("THE CASE", fh, (255, 214, 0, 255))]
    widths = [fh.getlength("THE CASE")]
    for r in rows:
        lab, val = str(r.get("label", "")).upper(), str(r.get("value", ""))
        widths.append(fl.getlength(lab) + 18 + fv.getlength(val))
    pw = int(sum(widths) + gap * len(rows) + 96)
    ph = 120
    x0 = (W - pw) // 2
    y0 = band_top + (band_h - ph) // 2 - 10
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], 20, fill=(16, 16, 20, 236), outline=(255, 214, 0, 255), width=4)
    x = x0 + 48
    d.text((x, y0 + (ph - 40) // 2 - 6), "THE CASE", font=fh, fill=(255, 214, 0, 255))
    x += widths[0] + gap
    for k, r in enumerate(rows, 1):
        lab, val = str(r.get("label", "")).upper(), str(r.get("value", ""))
        d.text((x, y0 + (ph - 30) // 2), lab, font=fl, fill=(190, 190, 200, 255))
        d.text((x + fl.getlength(lab) + 18, y0 + (ph - 50) // 2 - 6), val, font=fv, fill=(255, 255, 255, 255))
        x += widths[k] + gap
    img.save(out)
    return out


def narration_clip_live(live: Path, card_png: Path, voice_mp3: Path, out: Path, voice_end=None):
    """Live two-panel picture (`live`, a rendered long-form shot, its own audio dropped) + the case card as a lower third
    in the caption band + the narration voice. Returns (duration, voice lead-in)."""
    vd = lib.probe(voice_mp3)["duration"]
    if voice_end:
        vd = min(vd, voice_end + 0.15)
    d = round((vd + 0.35) * 30) / 30
    fc = ("[0:v]fps=30,scale=1920:1080,setsar=1[bg];"
          "[bg][1:v]overlay=0:0:shortest=1,format=yuv420p[vo];"
          f"[2:a]aresample=48000,adelay=250|250,apad,atrim=0:{d:.3f},loudnorm=I=-16:TP=-2:LRA=7[ao]")
    lib.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(live), "-loop", "1", "-i", str(card_png),
             "-i", str(voice_mp3), "-filter_complex", fc, "-map", "[vo]", "-map", "[ao]", "-t", f"{d:.3f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-r", "30", "-c:a", "pcm_s16le", "-ar", "48000",
             "-ac", "2", str(out)])
    return d, 0.25


def sting_clip(last_frame: Path, out: Path, W=1920, H=1080, d=0.7):
    """<= 1 s: the last cold-open frame darkens, the channel name punches in, one low hit (no music)."""
    fc = (f"[0:v]scale={W}:{H},eq=brightness=-0.35:saturation=0.4,"
          f"drawtext=fontfile='{lib.ffesc(lib.FONTS / 'ArchivoBlack-Regular.ttf')}':text='TEXAS TRIAL TRACKER':"
          f"fontcolor=white:fontsize={int(H * 0.085)}:x=(w-tw)/2:y=(h-th)/2:borderw=6:bordercolor=black:"
          f"alpha='min(1,t/0.12)',format=yuv420p,setsar=1[vo];"
          f"sine=f=58:d={d},volume=0.9,afade=t=out:st=0.05:d={d - 0.05},aresample=48000,"
          f"aformat=channel_layouts=stereo,volume=-14dB[ao]")
    lib.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(last_frame), "-filter_complex", fc, "-map", "[vo]",
             "-map", "[ao]", "-t", f"{d:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-r", "30",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)])
    return d


def hold_clip(last_frame: Path, out: Path, d=1.6, W=1080, H=1920):
    """A short freeze on the last real frame so the outcome card can be read (quiet room tone level silence)."""
    lib.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(last_frame), "-f", "lavfi", "-i",
             f"anoisesrc=d={d}:c=pink:a=0.0015,aresample=48000", "-filter_complex",
             f"[0:v]scale={W}:{H},format=yuv420p,setsar=1[vo];[1:a]aformat=channel_layouts=stereo,afade=t=out:st={d - 0.5}:d=0.5[ao]",
             "-map", "[vo]", "-map", "[ao]", "-t", f"{d:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15",
             "-r", "30", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out)])
    return d


def thumbnail(frame_png: Path, quote: str, out: Path, lay: dict, roles: dict | None = None):
    """1280x720 from ONE real long-form frame: judge tile left, room tile right (as they were), the person's own words big.
    Text is placed where no face is (YuNet on the thumbnail itself)."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw
    img = cv2.imread(str(frame_png))
    import compose
    g = compose.LONG
    tiles = img[g["left"][1]:g["left"][1] + g["left"][3], :, :]   # round 8: panels 0-780 (was 90-750)
    W, H = 1280, 720
    left, right = tiles[:, 0:956], tiles[:, 964:1920]

    def fit(t, cx_frac=0.5):
        h, w = t.shape[:2]
        tw = int(h * (640 / 720))
        x = int(min(max(0, w * cx_frac - tw / 2), w - tw))
        return cv2.resize(t[:, x:x + tw], (640, 720), interpolation=cv2.INTER_AREA)

    fl = lib.faces_out(left, up=1.5)
    fr = lib.faces_out(right, up=1.5)
    cxl = ((fl[0][0] + fl[0][2]) / 2 / 956) if fl else 0.5
    # the right half is centred on the person in trouble (the defendant tag), not between everyone
    fr = sorted(fr, key=lambda f: f[0])
    di = next((int(k[1:]) - 1 for k, v in (roles or {}).items() if "DEFENDANT" in str(v).upper() and k[1:].isdigit()), None)
    tgt = fr[di] if (di is not None and di < len(fr)) else (max(fr, key=lambda f: f[3] - f[1]) if fr else None)
    cxr = ((tgt[0] + tgt[2]) / 2 / 956) if tgt else 0.5
    comp = np.concatenate([fit(left, cxl), fit(right, cxr)], axis=1)
    comp = cv2.convertScaleAbs(comp, alpha=1.08, beta=4)
    faces = lib.faces_out(comp, up=1.5)
    pil = Image.fromarray(cv2.cvtColor(comp, cv2.COLOR_BGR2RGB)).convert("RGBA")
    d = ImageDraw.Draw(pil)
    words = quote.upper().replace("\u2019", "'").strip(' ."')
    q = f"\u201c{words}\u201d"
    toks = q.split()
    best = None
    for size in (128, 116, 104, 92, 82):
        f = _font("ArchivoBlack-Regular.ttf", size)
        splits = [[" ".join(toks)]] + [[" ".join(toks[:i]), " ".join(toks[i:])] for i in range(1, len(toks))]
        for lines in sorted(splits, key=lambda ls: max(f.getlength(l) for l in ls)):
            w = max(f.getlength(l) for l in lines) + 40
            h = len(lines) * size * 1.08 + 30
            if w > W - 40:
                continue
            for cy in sorted(range(int(h / 2) + 16, int(H - h / 2) - 10, 8), key=lambda y: -y):  # prefer low
                for cx in (W / 2, w / 2 + 20, W - w / 2 - 20):
                    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    if not any(lib.inter(box, lib.grow(fb, 0.2, 0.5)) for fb in faces):
                        best = (size, lines, cx, cy, w, h)
                        break
                if best:
                    break
            if best:
                break
        if best:
            break
    flagged = best is None
    if best is None:
        size, lines = 82, [q]
        f = _font("ArchivoBlack-Regular.ttf", size)
        w, h = f.getlength(q) + 40, size * 1.1 + 30
        best = (size, lines, W / 2, H - h / 2 - 10, w, h)
    size, lines, cx, cy, w, h = best
    f = _font("ArchivoBlack-Regular.ttf", size)
    y = cy - h / 2 + 15
    for i, ln in enumerate(lines):
        lw = f.getlength(ln)
        d.text((cx - lw / 2, y), ln, font=f, fill=(255, 222, 0, 255) if i == len(lines) - 1 else (255, 255, 255, 255),
               stroke_width=max(6, size // 12), stroke_fill=(0, 0, 0, 255))
        y += size * 1.08
    pil.convert("RGB").save(out, quality=92)
    return {"path": str(out), "faces": len(faces), "text_on_face": flagged}
