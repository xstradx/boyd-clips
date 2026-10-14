"""Generic "what happened next" end card for a house long-form (any case), built on tools/house_cards.py drawing.

The Henson pilot's card_outcome is hard-wired to that case's footage. This takes a small JSON spec instead:

    {"out": "D:/.../outcome.mp4",
     "bg_video": "D:/.../house_longform.mp4", "bg_t": 120.0,     # blurred, dimmed, slowly drifting footage
     "mugshot": "D:/.../SO905483.jpg",                            # optional; face-centred like the pilot
     "big": ["IN PRISON NOW", "12 YEARS"],                       # the answer first and biggest
     "rows": [["AUG. 2024", "SENTENCED TO 12 YEARS"], ...],       # one dated line about every 2 s
     "source": "Source: Bexar County jail and TDCJ records, Oct. 2026"}

Sound: a whoosh as the card opens, a boom on the answer, a marker tick per row, and the background footage's own
room tone far underneath (no silent card, Nathan 2026-10-12). Every fact on it must come from a checked record;
this tool only draws what the spec says.

Usage: python tools/house_outcome.py SPEC.json
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_cards as hc  # noqa: E402  (its CLI is under __main__)
from PIL import Image, ImageDraw  # noqa: E402

SFX = Path("D:/Boyd Clips/boyd-brand/sfx")


def build(spec):
    out = Path(spec["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = spec.get("rows", [])
    D = float(spec.get("dur", 4.5 + 2.0 * len(rows)))
    bg = hc.Clip(Path(spec["bg_video"]), float(spec["bg_t"]), D, None, blur=7, dim=0.36)
    photo = bool(spec.get("mugshot"))
    x = 640 if photo else 200
    big1 = hc.text_sprite(spec["big"][0], hc.fit(hc.HEAD, 112, spec["big"][0], hc.W - x - 80), hc.INK)
    big2 = hc.text_sprite(spec["big"][1], hc.fit(hc.HEAD, 112, spec["big"][1], hc.W - x - 80), hc.HOT) \
        if len(spec["big"]) > 1 else None
    f = hc.F(hc.HEAD, 64)
    row_sp = []
    for when, what in rows:
        im = Image.new("RGBA", (int(f.getlength(when) + 30 + f.getlength(what) + 8), 90), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.text((0, 45), when, font=f, fill=hc.GOLD + (255,), anchor="lm")
        d.text((f.getlength(when) + 30, 45), what, font=f, fill=hc.INK + (255,), anchor="lm")
        row_sp.append(hc.Sprite(im, blur=10, strength=180, off=(0, 4)))
    src = spec.get("source", "Source: Bexar County jail records")
    foot = hc.text_sprite(src, hc.fit(hc.ARCH, 50, src, hc.W - x - 60, "SemiBold"), (215, 212, 205))
    px, py, pw_, ph_ = 110, 170, 470, 590
    slot = None
    if photo:
        im = Image.new("RGBA", (pw_ + 24, ph_ + 24), (240, 238, 232, 255))
        im.paste(hc.face_crop(Image.open(spec["mugshot"]).convert("RGB"), pw_, ph_), (12, 12))
        slot = hc.Sprite(im)
    ROW_Y = [470 + 120 * i for i in range(len(rows))]
    T = [0.25] + [2.25 + 2.0 * i for i in range(len(rows))]
    t_src = T[-1] + 1.75
    silent = out.with_name(out.stem + "_v.mp4")
    o = hc.Out(silent)
    for t in hc.frames(D):
        fr = hc.zoom(bg.next(), 1.0 + 0.12 * hc.drift(t / D), hc.W / 2, hc.H / 2).convert("RGBA")
        if slot:
            k = hc.ramp(t, 0.15, 0.5)
            slot.draw(fr, px - 12, py - 12 + 30 * (1 - k), a=k)
        k = hc.ramp(t, T[0], 0.34, hc.eob)
        big1.draw(fr, x, 150, a=hc.ramp(t, T[0], 0.15), scale=0.88 + 0.12 * k)
        if big2:
            k2 = hc.ramp(t, T[0] + 0.25, 0.34, hc.eob)
            big2.draw(fr, x, 275, a=hc.ramp(t, T[0] + 0.25, 0.15), scale=0.88 + 0.12 * k2)
        d = ImageDraw.Draw(fr)
        for i, (sp, y) in enumerate(zip(row_sp, ROW_Y)):
            at = T[1 + i]
            k = hc.ramp(t, at, 0.4)
            if k <= 0:
                continue
            r = 20 * hc.ramp(t, at, 0.3, hc.eob)
            d.ellipse((x + 20 - r, y + 45 - r, x + 20 + r, y + 45 + r), fill=hc.ACCENT + (255,))
            if i > 0:
                gy = ROW_Y[i - 1] + 45 + 22 + (y - ROW_Y[i - 1] - 44) * hc.ramp(t, at - 0.1, 0.35, hc.eio)
                d.rectangle((x + 17, ROW_Y[i - 1] + 67, x + 23, gy), fill=hc.ACCENT + (255,))
            sp.draw(fr, x + 70 - 30 * (1 - k), y, a=k)
        kf = hc.ramp(t, t_src, 0.45)
        foot.draw(fr, x, min(ROW_Y[-1] + 170, 960) if rows else 760, a=kf)
        o.write(fr)
    bg.close()
    o.close()
    # sound: whoosh at open, boom on the answer, a marker per row, the footage's room tone at -24 dB
    ins = ["-i", str(silent), "-ss", str(spec["bg_t"]), "-t", f"{D}", "-i", str(spec["bg_video"]),
           "-i", str(SFX / "sfx_whoosh.mp3"), "-i", str(SFX / "sfx_boom.mp3")]
    parts = ["[1:a]volume=-24dB[room]", "[2:a]adelay=50|50,volume=-6dB[wh]", f"[3:a]adelay={int(T[0]*1000+120)}|"
             f"{int(T[0]*1000+120)},volume=-4dB[bm]"]
    mix = ["[room]", "[wh]", "[bm]"]
    for i, at in enumerate(T[1:]):
        ins += ["-i", str(SFX / "sfx_marker.mp3")]
        ms = int(at * 1000)
        parts.append(f"[{4 + i}:a]adelay={ms}|{ms},volume=-8dB[m{i}]")
        mix.append(f"[m{i}]")
    fc = ";".join(parts) + ";" + "".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,apad," \
        f"atrim=0:{D}[a]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", str(out)], check=True)
    silent.unlink(missing_ok=True)
    return out


if __name__ == "__main__":
    print(build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
