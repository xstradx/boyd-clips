"""Thumbnail-first experiment: package a case before anything is rendered.

Nathan, 2026-10-11: "everybody gets to post the same exact footage, but really what only matters is the title and
thumbnail ... make something separate real quick to test our theory out, that just focuses on making the thumbnails
of the videos before it even renders the short and the long form video."

Separate from the production pipeline. It only reads the pipeline (transcripts, rival alignment, the section
downloader) and writes to D:/Boyd Clips/thumbfirst/<case>/. Thumbnails are composed locally from real frames:
no image credits.

    python thumbfirst/tf.py cases                         # queue -> thumbfirst/cases.json (with same-case rivals)
    python thumbfirst/tf.py transcript CASE [--from S --to S]   # timed transcript lines for the hearing window
    python thumbfirst/tf.py rivals CASE                   # rival uploads of this case: thumbnail, title, views
    python thumbfirst/tf.py clip CASE START END           # download the source window (real footage)
    python thumbfirst/tf.py frames CASE T [T ...]         # burst of real frames around each source second + sheet
    python thumbfirst/tf.py compose SPEC.json             # build one thumbnail (+ phone-size preview)
    python thumbfirst/tf.py feed CASE                     # blind feed: our thumbnails mixed with the rivals'
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
HERE = Path(__file__).resolve().parent
OUT = Path(r"D:/Boyd Clips/thumbfirst")
FONTS = {"anton": ROOT / "assets/fonts/Anton-Regular.ttf", "bebas": ROOT / "assets/fonts/BebasNeue-Regular.ttf",
         "impact": Path(r"C:/Windows/Fonts/impact.ttf"), "arial": Path(r"C:/Windows/Fonts/arialbd.ttf")}
YTDLP = r"C:/Users/natha/AppData/Local/Python/pythoncore-3.14-64/Scripts/yt-dlp.exe"
W, H = 1280, 720


def case_dir(case: str) -> Path:
    d = OUT / case
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_cases() -> dict:
    return json.loads((HERE / "cases.json").read_text(encoding="utf-8"))


def get_case(case: str) -> dict:
    cases = load_cases()
    if case not in cases:
        raise SystemExit(f"unknown case {case}; see thumbfirst/cases.json")
    return cases[case]


# ------------------------------------------------------------------ cases
QUEUE = ROOT / "docs" / "VIDEO_QUEUE.md"
PAIR = re.compile(r"(?<![\w-])([\w-]{11}) (\d{1,5})(?!\d)")


def cmd_cases(_a) -> None:
    align = json.loads((ROOT / "state" / "clip_alignment.json").read_text(encoding="utf-8"))
    cases, section = {}, ""
    for line in QUEUE.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if section.startswith("Waiting on the visual pass") and PAIR.search(line):
            # one line, several rival hits that read routine on paper: each pair is its own case
            for m in re.finditer(r"([\w-]{11}) (\d{1,5}) \(([^)]*)\)", line):
                vid, start = m.group(1), int(m.group(2))
                rivals = sorted(k for k, a in align.items()
                                if a["video_id"] == vid and a["start_s"] - 900 < start < a["end_s"] + 300)
                cases[f"{vid}_{start}"] = {"video_id": vid, "start_s": start, "label": f"rival hit ({m.group(3)})",
                                           "section": section, "other_parts": [], "rivals": rivals,
                                           "transcript": str(ROOT / "work" / vid / f"{vid}.transcript.json")}
            continue
        if not line.lstrip().startswith(("-", "1", "2", "3", "4", "5", "6", "7", "8", "9")):
            continue
        low = line.lower()
        if "done" in low.split(" - ")[0] or "(skip" in low or "held for nathan" in low:
            continue
        pairs = PAIR.findall(line)
        if not pairs:
            continue
        vid, start = pairs[0][0], int(pairs[0][1])
        label = re.sub(r"^\s*(?:\d+\.|-)\s*", "", line)
        label = PAIR.sub("", label).strip(" -,()")[:120]
        key = f"{vid}_{start}"
        rivals = sorted(k for k, a in align.items()
                        if a["video_id"] == vid and a["start_s"] - 900 < start < a["end_s"] + 300)
        cases[key] = {"video_id": vid, "start_s": start, "label": label, "section": section,
                      "other_parts": [f"{v} {s}" for v, s in pairs[1:]], "rivals": rivals,
                      "transcript": str(ROOT / "work" / vid / f"{vid}.transcript.json")}
    (HERE / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(cases)} cases -> {HERE / 'cases.json'}")
    for k, c in cases.items():
        print(f"  {k:24s} rivals={len(c['rivals'])}  {c['label'][:70]}")


# ------------------------------------------------------------------ transcript
def cmd_transcript(a) -> None:
    c = get_case(a.case)
    words = json.loads(Path(c["transcript"]).read_text(encoding="utf-8"))["words"]
    t0 = a.frm if a.frm is not None else c["start_s"] - 60
    t1 = a.to if a.to is not None else c["start_s"] + 1500
    line, start = [], None
    for w in words:
        if not (t0 <= w["t"] <= t1):
            continue
        if start is None:
            start = w["t"]
        line.append(w["w"])
        if len(line) >= 14 or w["w"].endswith((".", "?", "!")):
            print(f"[{start:8.1f}] {' '.join(line)}")
            line, start = [], None
    if line:
        print(f"[{start:8.1f}] {' '.join(line)}")


# ------------------------------------------------------------------ rivals
def cmd_rivals(a) -> None:
    c = get_case(a.case)
    d = case_dir(a.case) / "rivals"
    d.mkdir(exist_ok=True)
    out = []
    for rid in c["rivals"]:
        meta_p = d / f"{rid}.json"
        if not meta_p.is_file():
            r = subprocess.run([YTDLP, "-j", "--skip-download", "--no-warnings", "--js-runtimes", "node",
                                f"https://www.youtube.com/watch?v={rid}"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            if r.returncode != 0 or not r.stdout.strip():
                print(f"{rid}: metadata failed ({r.stderr.strip()[-200:]})")
                continue
            j = json.loads(r.stdout.splitlines()[0])
            meta = {k: j.get(k) for k in ("id", "title", "channel", "view_count", "upload_date", "duration")}
            meta_p.write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        img = d / f"{rid}.jpg"
        if not img.is_file():
            for name in ("maxresdefault", "hq720", "sddefault", "hqdefault"):
                try:
                    data = urllib.request.urlopen(f"https://i.ytimg.com/vi/{rid}/{name}.jpg", timeout=30).read()
                except Exception:  # noqa: BLE001 - try the next size
                    continue
                if len(data) > 5000:
                    img.write_bytes(data)
                    break
        meta["thumb"] = str(img) if img.is_file() else None
        out.append(meta)
        print(f"{rid}  {meta.get('view_count') or 0:>9,} views  {meta.get('duration') or 0:>5}s  "
              f"{meta.get('channel')}: {meta.get('title')}")
    (case_dir(a.case) / "rivals.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ clip + frames
def cmd_clip(a) -> None:
    from boydclips.render import download_section
    c = get_case(a.case)
    p, t0 = download_section(c["video_id"], a.start, a.end, case_dir(a.case) / "src.mp4")
    rec = {"file": str(p), "t0": t0}
    clips_p = case_dir(a.case) / "clips.json"
    clips = json.loads(clips_p.read_text(encoding="utf-8")) if clips_p.is_file() else []
    clips = [x for x in clips if x["file"] != str(p)] + [rec]
    clips_p.write_text(json.dumps(clips, indent=1), encoding="utf-8")
    print(f"{p}  (file starts at source second {t0:.2f})")


def _clip_for(case: str, t: float) -> tuple[Path, float]:
    clips_p = case_dir(case) / "clips.json"
    for x in json.loads(clips_p.read_text(encoding="utf-8")) if clips_p.is_file() else []:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    x["file"]], capture_output=True, text=True).stdout.strip() or 0)
        if x["t0"] <= t <= x["t0"] + dur:
            return Path(x["file"]), x["t0"]
    raise SystemExit(f"no downloaded clip covers source second {t}; run: tf.py clip {case} START END")


def cmd_frames(a) -> None:
    d = case_dir(a.case) / "frames"
    d.mkdir(exist_ok=True)
    made = []
    for t in a.times:
        f, t0 = _clip_for(a.case, t)
        for off in (-1.0, -0.5, 0.0, 0.5, 1.0):
            st = t + off
            out = d / f"f_{st:09.2f}.jpg"
            if not out.is_file():
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{st - t0:.3f}", "-i", str(f),
                                "-frames:v", "1", "-q:v", "2", str(out)], check=True)
            made.append(out)
    # contact sheet: 5 columns, labelled with source seconds, for choosing a frame by eye
    tiles = [Image.open(p).convert("RGB").resize((384, 216)) for p in made]
    cols = 5
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 384, rows * 240), "black")
    dr = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(FONTS["arial"]), 18)
    for i, (tile, p) in enumerate(zip(tiles, made)):
        x, y = (i % cols) * 384, (i // cols) * 240
        sheet.paste(tile, (x, y))
        dr.text((x + 6, y + 218), p.stem[2:], fill="yellow", font=font)
    name = d / f"sheet_{'_'.join(str(int(t)) for t in a.times)}.jpg"
    sheet.save(name, quality=88)
    print(f"{len(made)} frames in {d}\nsheet: {name}")


# ------------------------------------------------------------------ compose
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS.get(name, FONTS["anton"])), size)


def _cover(img: Image.Image, w: int, h: int, focus=(0.5, 0.5)) -> Image.Image:
    s = max(w / img.width, h / img.height)
    big = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.LANCZOS)
    x = min(max(0, round(big.width * focus[0] - w / 2)), big.width - w)
    y = min(max(0, round(big.height * focus[1] - h / 2)), big.height - h)
    return big.crop((x, y, x + w, y + h))


def _tokens(text: str) -> list[tuple[str, bool]]:
    # [word] = accent colour; everything else the base colour
    out = []
    for part in re.split(r"(\[[^\]]+\])", text):
        if not part:
            continue
        acc = part.startswith("[")
        for w in part.strip("[]").split():
            # a closing quote or mark split off by a bracket joins the word before it
            if out and not re.search(r"\w", w) and not part.startswith(" "):
                out[-1] = (out[-1][0] + w, out[-1][1])
            else:
                out.append((w, acc))
    return out


def _layout(tokens, font, max_w):
    lines, cur = [], []
    space = font.getlength(" ")
    for tok in tokens:
        trial = cur + [tok]
        width = sum(font.getlength(w) for w, _ in trial) + space * (len(trial) - 1)
        if cur and width > max_w:
            lines.append(cur)
            cur = [tok]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def _draw_text(canvas: Image.Image, L: dict) -> None:
    x, y, bw, bh = L["box"]
    tokens = _tokens(L["text"].upper() if L.get("upper", True) else L["text"])
    forced = L["text"].count("\n")
    lh_ratio = L.get("line_height", 1.02)
    size = L.get("max_size", 260)
    while size > 20:
        font = _font(L.get("font", "anton"), size)
        if forced:
            lines = [_layout(_tokens(seg.upper() if L.get("upper", True) else seg), font, 10 ** 6)
                     for seg in L["text"].split("\n")]
            lines = [ln[0] if ln else [] for ln in lines]
        else:
            lines = _layout(tokens, font, bw)
        widths = [sum(font.getlength(w) for w, _ in ln) + font.getlength(" ") * (len(ln) - 1) for ln in lines]
        asc, desc = font.getmetrics()
        lh = round((asc + desc) * lh_ratio)
        if max(widths) <= bw and lh * len(lines) <= bh and len(lines) <= L.get("max_lines", 4):
            break
        size -= 4
    stroke = L.get("stroke", max(4, size // 14))
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    dr, ds = ImageDraw.Draw(layer), ImageDraw.Draw(shadow)
    total = lh * len(lines)
    va = L.get("valign", "center")
    cy = y + (0 if va == "top" else bh - total if va == "bottom" else (bh - total) // 2)
    for ln, wdt in zip(lines, widths):
        al = L.get("align", "center")
        cx = x + (0 if al == "left" else bw - wdt if al == "right" else (bw - wdt) / 2)
        if L.get("bar"):  # solid colour bar behind the line
            pad = size * 0.12
            dr.rectangle([cx - pad, cy + size * 0.02, cx + wdt + pad, cy + lh - size * 0.02], fill=L["bar"])
        for w, acc in ln:
            fill = L.get("accent", "#FFD400") if acc else L.get("color", "#FFFFFF")
            ds.text((cx + size * 0.04, cy + size * 0.05), w, font=font, fill=(0, 0, 0, 200),
                    stroke_width=stroke, stroke_fill=(0, 0, 0, 200))
            dr.text((cx, cy), w, font=font, fill=fill, stroke_width=stroke if not L.get("bar") else 0,
                    stroke_fill=L.get("stroke_color", "#000000"))
            cx += font.getlength(w + " ")
        cy += lh
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(2, size // 25)))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(layer)


def compose(spec: dict, out: Path) -> Path:
    canvas = Image.new("RGBA", (W, H), spec.get("bg", "#111111"))
    for L in spec["layers"]:
        t = L["type"]
        if t == "frame":
            img = Image.open(L["src"]).convert("RGB")
            if L.get("crop"):
                cx, cy, cw, ch = L["crop"]
                img = img.crop((cx, cy, cx + cw, cy + ch))
            bx, by, bw, bh = L.get("box", [0, 0, W, H])
            tile = _cover(img, bw, bh, tuple(L.get("focus", (0.5, 0.5))))
            tile = tile.filter(ImageFilter.UnsharpMask(radius=2, percent=L.get("sharpen", 60), threshold=2))
            if L.get("saturation") or L.get("contrast") or L.get("brightness"):
                from PIL import ImageEnhance
                tile = ImageEnhance.Color(tile).enhance(L.get("saturation", 1.0))
                tile = ImageEnhance.Contrast(tile).enhance(L.get("contrast", 1.0))
                tile = ImageEnhance.Brightness(tile).enhance(L.get("brightness", 1.0))
            canvas.paste(tile, (bx, by))
            if L.get("border"):
                ImageDraw.Draw(canvas).rectangle([bx, by, bx + bw - 1, by + bh - 1], outline=L["border"],
                                                 width=L.get("border_width", 8))
        elif t == "shade":
            bx, by, bw, bh = L["box"]
            grad = L.get("gradient")  # "up" = dark at bottom fading upward, "down" = dark at top
            sh = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            px = ImageDraw.Draw(sh)
            op = round(255 * L.get("opacity", 0.55))
            for i in range(bh):
                a = op if not grad else round(op * ((i / bh) if grad == "up" else (1 - i / bh)))
                px.line([(0, i), (bw, i)], fill=(0, 0, 0, a))
            canvas.alpha_composite(sh, (bx, by))
        elif t == "text":
            _draw_text(canvas, L)
        elif t == "rect":
            ImageDraw.Draw(canvas).rounded_rectangle(L["box_xyxy"] if "box_xyxy" in L else
                                                     [L["box"][0], L["box"][1], L["box"][0] + L["box"][2],
                                                      L["box"][1] + L["box"][3]],
                                                     radius=L.get("radius", 6), outline=L.get("color", "#FF1E1E"),
                                                     width=L.get("width", 10))
        elif t == "circle":
            x, y, r = L["center"][0], L["center"][1], L["r"]
            ImageDraw.Draw(canvas).ellipse([x - r, y - r, x + r, y + r], outline=L.get("color", "#FF1E1E"),
                                           width=L.get("width", 12))
        elif t == "arrow":
            import math
            (x0, y0), (x1, y1) = L["from"], L["to"]
            wd = L.get("width", 22)
            col = L.get("color", "#FF1E1E")
            ang = math.atan2(y1 - y0, x1 - x0)
            head = wd * 2.6
            bx_, by_ = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
            dr = ImageDraw.Draw(canvas)
            dr.line([(x0, y0), (bx_, by_)], fill="black", width=wd + 10)
            dr.line([(x0, y0), (bx_, by_)], fill=col, width=wd)
            pts = [(x1, y1), (bx_ + head * 0.7 * math.sin(ang), by_ - head * 0.7 * math.cos(ang)),
                   (bx_ - head * 0.7 * math.sin(ang), by_ + head * 0.7 * math.cos(ang))]
            dr.polygon(pts, fill=col, outline="black", width=4)
        else:
            raise ValueError(f"unknown layer type {t}")
    final = canvas.convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    final.save(out, quality=94)
    # phone size: how it reads in the mobile feed (~360 px wide on a phone, 168 px in search / up-next)
    final.resize((360, 202), Image.LANCZOS).save(out.with_name(out.stem + "_phone.jpg"), quality=92)
    final.resize((168, 94), Image.LANCZOS).save(out.with_name(out.stem + "_tiny.jpg"), quality=92)
    return out


def cmd_compose(a) -> None:
    spec_p = Path(a.spec)
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    out = Path(spec.get("out") or spec_p.with_suffix(".jpg"))
    print(compose(spec, out))


# ------------------------------------------------------------------ blind feed
def _card(thumb: Path, title: str, n: int, width: int = 400) -> Image.Image:
    th = _cover(Image.open(thumb).convert("RGB"), width, round(width * 9 / 16))
    font = _font("arial", 19)
    lines = _layout([(w, False) for w in title.split()], font, width - 16)[:2]
    card = Image.new("RGB", (width, th.height + 86), "#0f0f0f")
    card.paste(th, (0, 0))
    dr = ImageDraw.Draw(card)
    for i, ln in enumerate(lines):
        dr.text((8, th.height + 8 + i * 25), " ".join(w for w, _ in ln), fill="#f1f1f1", font=font)
    dr.rounded_rectangle([6, 6, 52, 40], radius=6, fill="#000000c0")
    dr.text((14, 9), f"{n}", fill="#ffd400", font=_font("arial", 24))
    return card


def cmd_feed(a) -> None:
    d = case_dir(a.case)
    entries = []
    pk = d / "package.json"
    if pk.is_file():
        for s in json.loads(pk.read_text(encoding="utf-8")).get("slots", []):
            if s.get("file") and Path(s["file"]).is_file():
                entries.append({"who": f"ours_{s['slot']}", "thumb": s["file"], "title": s["title"]})
    rv = d / "rivals.json"
    if rv.is_file():
        for r in json.loads(rv.read_text(encoding="utf-8")):
            if r.get("thumb"):
                entries.append({"who": f"rival_{r['id']}", "thumb": r["thumb"], "title": r.get("title") or "",
                                "views": r.get("view_count")})
    if not entries:
        raise SystemExit("nothing to show: no package.json slots and no rivals")
    # deterministic shuffle so the key is reproducible but ours are not always first
    entries.sort(key=lambda e: hashlib.md5((a.case + e["who"]).encode()).hexdigest())
    cards = [_card(Path(e["thumb"]), e["title"], i + 1) for i, e in enumerate(entries)]
    cols = 2 if len(cards) <= 4 else 3
    cw, ch = cards[0].width, cards[0].height
    sheet = Image.new("RGB", (cols * (cw + 16) + 16, ((len(cards) + cols - 1) // cols) * (ch + 16) + 16), "#0f0f0f")
    for i, c in enumerate(cards):
        sheet.paste(c, (16 + (i % cols) * (cw + 16), 16 + (i // cols) * (ch + 16)))
    sheet.save(d / "feed_blind.jpg", quality=90)
    (d / "feed_key.json").write_text(json.dumps([{"n": i + 1, **e} for i, e in enumerate(entries)], indent=1,
                                                ensure_ascii=False), encoding="utf-8")
    print(f"{d / 'feed_blind.jpg'}  ({len(entries)} cards; key in feed_key.json - do not show it to judges)")


def cmd_peek(a) -> None:
    """Enlarge one region of a frame, with a 100 px grid, to read crop coordinates by eye."""
    img = Image.open(a.frame).convert("RGB")
    x, y, w, h = a.box
    reg = img.crop((x, y, x + w, y + h))
    s = 900 / max(w, h)
    reg = reg.resize((round(w * s), round(h * s)), Image.LANCZOS)
    dr = ImageDraw.Draw(reg)
    f = _font("arial", 16)
    for gx in range((x // 50 + 1) * 50, x + w, 50):
        X = round((gx - x) * s)
        dr.line([(X, 0), (X, reg.height)], fill="#00ff00" if gx % 100 == 0 else "#006600", width=1)
        if gx % 100 == 0:
            dr.text((X + 2, 2), str(gx), fill="yellow", font=f)
    for gy in range((y // 50 + 1) * 50, y + h, 50):
        Y = round((gy - y) * s)
        dr.line([(0, Y), (reg.width, Y)], fill="#00ff00" if gy % 100 == 0 else "#006600", width=1)
        if gy % 100 == 0:
            dr.text((2, Y + 2), str(gy), fill="yellow", font=f)
    out = Path(a.frame).with_name(Path(a.frame).stem + f"_peek_{x}_{y}.jpg")
    reg.save(out, quality=90)
    print(out)


def cmd_board(a) -> None:
    """One row per case: our A/B/C and the most-viewed rival, labelled, for comparing cases side by side."""
    rows = []
    keys = a.cases or sorted(p.parent.name for p in OUT.glob("*/package.json"))
    for k in keys:
        d = OUT / k
        pk = d / "package.json"
        if not pk.is_file():
            continue
        p = json.loads(pk.read_text(encoding="utf-8"))
        cells = []
        for s in p.get("slots", []):
            f = s.get("file")
            cells.append((f if f and Path(f).is_file() else None, f"{s.get('slot')}: {s.get('title', '')}"))
        rv = d / "rivals.json"
        rivals = json.loads(rv.read_text(encoding="utf-8")) if rv.is_file() else []
        rivals = [r for r in rivals if r.get("thumb")]
        if rivals:
            r = max(rivals, key=lambda r: r.get("view_count") or 0)
            cells.append((r["thumb"], f"RIVAL {r.get('view_count') or 0:,} views: {r.get('title', '')}"))
        rows.append((k, p.get("headline", ""), cells))
    if not rows:
        raise SystemExit("no packages yet")
    tw, th, pad, lab = 400, 225, 12, 54
    cols = max(len(c) for _, _, c in rows)
    sheet = Image.new("RGB", (pad + cols * (tw + pad), len(rows) * (th + lab + 34 + pad) + pad), "#0f0f0f")
    dr = ImageDraw.Draw(sheet)
    fh, fs = _font("arial", 20), _font("arial", 15)
    y = pad
    for k, head, cells in rows:
        dr.text((pad, y), f"{k}   {head}"[:150], fill="#ffd400", font=fh)
        y += 30
        for i, (f, cap) in enumerate(cells):
            x = pad + i * (tw + pad)
            if f:
                sheet.paste(_cover(Image.open(f).convert("RGB"), tw, th), (x, y))
            else:
                dr.rectangle([x, y, x + tw, y + th], outline="#444")
                dr.text((x + 10, y + 10), "HELD / not made", fill="#999", font=fh)
            lines = _layout([(w, False) for w in cap.split()], fs, tw)[:3]
            for j, ln in enumerate(lines):
                dr.text((x, y + th + 4 + j * 17), " ".join(w for w, _ in ln), fill="#e0e0e0", font=fs)
        y += th + lab + pad + 4
    out = OUT / (a.name or "board.jpg")
    sheet.save(out, quality=88)
    print(out)


def cmd_bestgrid(a) -> None:
    """Pages of feed cards (thumbnail + title), 12 per page, from [{"label","file","title"}], for cross-case ranking."""
    items = json.loads(Path(a.items).read_text(encoding="utf-8"))
    pages = [items[i:i + 12] for i in range(0, len(items), 12)]
    for n, page in enumerate(pages, 1):
        cards = []
        for it in page:
            c = _card(Path(it["file"]), it.get("title", ""), 0)
            dr = ImageDraw.Draw(c)
            dr.rounded_rectangle([6, 6, 70, 40], radius=6, fill="#000000")
            dr.text((12, 9), str(it["label"]), fill="#ffd400", font=_font("arial", 24))
            cards.append(c)
        cols = 3
        cw, ch = cards[0].width, cards[0].height
        sheet = Image.new("RGB", (cols * (cw + 16) + 16, ((len(cards) + cols - 1) // cols) * (ch + 16) + 16),
                          "#0f0f0f")
        for i, c in enumerate(cards):
            sheet.paste(c, (16 + (i % cols) * (cw + 16), 16 + (i // cols) * (ch + 16)))
        out = OUT / f"{a.prefix}_p{n}.jpg"
        sheet.save(out, quality=88)
        print(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cases").set_defaults(fn=cmd_cases)
    p = sub.add_parser("transcript"); p.add_argument("case"); p.add_argument("--from", dest="frm", type=float)
    p.add_argument("--to", type=float); p.set_defaults(fn=cmd_transcript)
    p = sub.add_parser("rivals"); p.add_argument("case"); p.set_defaults(fn=cmd_rivals)
    p = sub.add_parser("clip"); p.add_argument("case"); p.add_argument("start", type=float)
    p.add_argument("end", type=float); p.set_defaults(fn=cmd_clip)
    p = sub.add_parser("frames"); p.add_argument("case"); p.add_argument("times", type=float, nargs="+")
    p.set_defaults(fn=cmd_frames)
    p = sub.add_parser("compose"); p.add_argument("spec"); p.set_defaults(fn=cmd_compose)
    p = sub.add_parser("feed"); p.add_argument("case"); p.set_defaults(fn=cmd_feed)
    p = sub.add_parser("peek"); p.add_argument("frame"); p.add_argument("box", type=int, nargs=4)
    p.set_defaults(fn=cmd_peek)
    p = sub.add_parser("board"); p.add_argument("cases", nargs="*"); p.add_argument("--name")
    p.set_defaults(fn=cmd_board)
    p = sub.add_parser("bestgrid"); p.add_argument("items"); p.add_argument("--prefix", default="bestgrid")
    p.set_defaults(fn=cmd_bestgrid)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
