"""Render a local-only graphics audition; no production imports or pipeline edits.

Run: python tools/style_sheet.py
The fixed source/crop/face regions were visually inspected for this one frame.
All editorial text is Nathan's sample copy, not a claim about this hearing.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out/review/style_sheet"
SOURCE = Path(r"D:\Boyd Clips\docket_cache\8BpyYIAS6b8.full.mp4")
AT = 5200.0
W, H = 1920, 1080
GROUND, INK, RED, MUTED = "#15181D", "#F2EEE3", "#D42B2B", "#A8A49C"
PAPER, YELLOW = "#F6F3EB", "#FFE23C"
FONT = {
    "news": ROOT / "research/remotion-sting/public/Oswald-Medium.ttf",
    "bold": ROOT / "assets/fonts/Anton-Regular.ttf",
    "body": Path("C:/Windows/Fonts/arial.ttf"),
    "body_bold": Path("C:/Windows/Fonts/arialbd.ttf"),
    "mono": Path("C:/Windows/Fonts/consola.ttf"),
}
# Coordinates in the decoded 1280x720 frame. Includes background people and
# the portrait on the wall, with deliberately generous face margins.
FACES = [(231, 234, 463, 490), (815, 292, 933, 429), (1031, 247, 1123, 355),
         (708, 393, 745, 442), (761, 397, 801, 445), (810, 389, 844, 425),
         (1149, 409, 1186, 451), (24, 325, 64, 380)]
CROP = (12, 184, 1266, 534)
PICTURE_Y = 170
PICTURE_H = round((CROP[3] - CROP[1]) * W / (CROP[2] - CROP[0]))
TITLES = ["Charge", "Stakes", "Fact pop-up", "Section title", "Ruling", "What happened next", "Persistent corner bug"]


@lru_cache(maxsize=128)
def font(kind: str, size: int):
    return ImageFont.truetype(str(FONT[kind]), size)


def text(im, value, xy, size, kind="news", color=INK, max_width=None):
    f = font(kind, size)
    d = ImageDraw.Draw(im)
    box = d.textbbox(xy, value, font=f, anchor="lt")
    if max_width is not None and box[2] - box[0] > max_width:
        raise ValueError(f"Text exceeds its slot: {value}")
    if min(box[:2]) < 0 or box[2] > im.width or box[3] > im.height:
        raise ValueError(f"Text outside canvas: {value}")
    d.text(xy, value, font=f, fill=color, anchor="lt")


def rect(im, box, fill):
    ImageDraw.Draw(im).rectangle(box, fill=fill)


def bug(im, variant):
    # The live-record label describes the source, not a current live broadcast.
    if variant == "A":
        text(im, "TTT", (1430, 66), 58, "news")
        rect(im, (1531, 69, 1534, 115), RED)
        text(im, "LIVE COURT", (1554, 63), 38, "news")
        text(im, "RECORD", (1554, 108), 32, "body", MUTED)
    else:
        rect(im, (1422, 58, 1534, 129), RED)
        text(im, "TTT", (1442, 67), 48, "bold")
        text(im, "LIVE COURT", (1554, 63), 38, "news")
        text(im, "RECORD", (1554, 108), 32, "body", MUTED)


def base(frame, variant):
    im = Image.new("RGB", (W, H), GROUND)
    # Uniform scaling only. No face retouching, grading, relighting or generation.
    im.paste(frame.crop(CROP).resize((W, PICTURE_H), Image.Resampling.LANCZOS), (0, PICTURE_Y))
    text(im, "TEXAS TRIAL TRACKER", (72, 63), 46, "news")
    text(im, "STYLE PREVIEW / SAMPLE COPY", (74, 120), 24, "mono", MUTED)
    rect(im, (72, 153, 1848, 155), "#363A40")
    bug(im, variant)
    return im


def render(frame, n, variant):
    im = base(frame, variant)
    b = variant == "B"
    head = "bold" if b else "news"
    if n == 1:
        if b:
            rect(im, (72, 756, 294, 827), RED)
            text(im, "CHARGE:", (96, 767), 46, head)
            text(im, "UNAUTHORIZED USE OF A VEHICLE", (72, 847), 88, head, max_width=1770)
            text(im, "187TH DISTRICT COURT - BEXAR COUNTY, TX", (76, 967), 48, "body", INK)
        else:
            rect(im, (72, 766, 1848, 1006), PAPER)
            rect(im, (72, 766, 82, 1006), RED)
            text(im, "CHARGE: UNAUTHORIZED USE OF A VEHICLE", (113, 803), 67, head, GROUND, 1690)
            rect(im, (114, 906, 1805, 908), "#CBC8C0")
            text(im, "187TH DISTRICT COURT - BEXAR COUNTY, TX", (114, 942), 48, "body", GROUND)
    elif n == 2:
        if b:
            rect(im, (72, 758, 584, 830), RED)
            text(im, "STATE IS ASKING:", (97, 769), 46, head)
            text(im, "10 YEARS IN PRISON", (72, 848), 128, head, max_width=1768)
            rect(im, (73, 1003, 556, 1012), YELLOW)
        else:
            rect(im, (72, 770, 1848, 1006), "#22262D")
            rect(im, (72, 770, 1848, 775), RED)
            text(im, "STATE IS ASKING:", (112, 801), 50, "body", INK)
            text(im, "10 YEARS IN PRISON", (109, 874), 101, head)
    elif n == 3:
        if b:
            rect(im, (72, 788, 1270, 976), PAPER)
            rect(im, (99, 833, 1239, 932), YELLOW)
            text(im, "ON PROBATION SINCE 2022", (115, 847), 76, head, GROUND, 1100)
            rect(im, (72, 788, 1270, 795), RED)
        else:
            rect(im, (72, 802, 1430, 954), PAPER)
            rect(im, (72, 802, 80, 954), RED)
            text(im, "ON PROBATION SINCE 2022", (115, 839), 73, head, GROUND, 1260)
    elif n == 4:
        if b:
            rect(im, (72, 764, 88, 1011), RED)
            text(im, "THE RULING", (126, 815), 156, head)
            rect(im, (1190, 850, 1848, 854), RED)
        else:
            text(im, "THE EXCUSE", (72, 814), 145, head)
            rect(im, (72, 774, 292, 779), RED)
            rect(im, (1040, 888, 1848, 890), "#66676A")
    elif n == 5:
        if b:
            rect(im, (72, 757, 502, 828), RED)
            text(im, "SENTENCED:", (96, 768), 46, head)
            text(im, "5 YEARS IN PRISON", (72, 848), 132, head, max_width=1770)
            rect(im, (75, 1003, 518, 1012), RED)
        else:
            rect(im, (72, 764, 1848, 1010), PAPER)
            rect(im, (72, 764, 88, 1010), RED)
            text(im, "SENTENCED:", (119, 793), 50, "body_bold", RED)
            text(im, "5 YEARS IN PRISON", (113, 863), 111, head, GROUND)
    elif n == 6:
        if b:
            rect(im, (72, 759, 87, 1014), RED)
            text(im, "WHAT HAPPENED NEXT", (122, 775), 74, head)
            text(im, "4 years later he was back in front", (125, 884), 59, "body")
            text(im, "of the same judge.", (125, 961), 59, "body")
            rect(im, (125, 953, 441, 957), YELLOW)
        else:
            rect(im, (72, 764, 1848, 1014), PAPER)
            rect(im, (72, 764, 1848, 769), RED)
            text(im, "WHAT HAPPENED NEXT", (113, 790), 60, head, RED)
            text(im, "4 years later he was back in front", (115, 877), 59, "body", GROUND)
            text(im, "of the same judge.", (115, 952), 59, "body", GROUND)
    # 7 deliberately shows only the persistent bug in its actual size/position.
    return im


def face_boxes():
    s = W / (CROP[2] - CROP[0])
    return [tuple(round(v) for v in ((x0 - CROP[0])*s, (y0 - CROP[1])*s + PICTURE_Y,
                                    (x1 - CROP[0])*s, (y1 - CROP[1])*s + PICTURE_Y))
            for x0, y0, x1, y1 in FACES]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    raw = OUT / "SOURCE.png"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", str(AT), "-i", str(SOURCE),
                    "-frames:v", "1", "-y", str(raw)], check=True, timeout=60)
    frame = Image.open(raw).convert("RGB")
    if frame.size != (1280, 720):
        raise ValueError("The manually reviewed crop and face boxes require the original 1280x720 source.")
    untouched = base(frame, "A")
    results = []
    sheet = Image.new("RGB", (2040, 4580), GROUND)
    text(sheet, "TTT / LONG-FORM GRAPHICS", (48, 30), 57, "news")
    text(sheet, "A  CLEAN NETWORK", (48, 107), 36, "news")
    text(sheet, "B  BOLD TRUE CRIME", (1044, 107), 36, "bold")
    text(sheet, "Design audition only. Requested sample copy is not verified for the hearing pictured.",
         (48, 164), 29, "body", MUTED)
    for n, title in enumerate(TITLES, 1):
        for col, variant in enumerate("AB"):
            label = f"{n}{variant}"
            im = render(frame, n, variant)
            # Exact pixels in every reviewed face region must survive every graphic.
            for box in face_boxes():
                if ImageChops.difference(im.crop(box), untouched.crop(box)).getbbox():
                    raise ValueError(f"{label}: graphic overlaps a reviewed face region {box}")
            path = OUT / f"{label}.png"
            im.save(path)
            x, y = 48 + col * 996, 226 + (n - 1) * 615
            text(sheet, f"{label}  /  {title.upper()}", (x, y), 29, "body_bold")
            sheet.paste(im.resize((948, 533), Image.Resampling.LANCZOS), (x, y + 49))
            results.append({"label": label, "graphic": title, "path": path.name,
                            "size": list(im.size), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "reviewed_face_regions_pixel_unchanged": True})
    sheet.save(OUT / "SHEET.jpg", quality=95, subsampling=0)
    # Separate phone-size review, with pixels at 384x216 per image.
    phone = Image.new("RGB", (792, 1732), GROUND)
    for i, rec in enumerate(results):
        x, y = (i % 2) * 400, (i // 2) * 246
        text(phone, rec["label"], (x + 5, y), 20, "body_bold")
        with Image.open(OUT / rec["path"]) as im:
            phone.paste(im.resize((384, 216), Image.Resampling.LANCZOS), (x, y + 25))
    phone.save(OUT / "PHONE_CHECK.jpg", quality=95, subsampling=0)
    receipt = {"source": str(SOURCE), "source_seconds": AT, "source_timecode": "01:26:40.000",
               "source_frame_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
               "crop_xyxy": CROP, "picture_y": PICTURE_Y, "picture_height": PICTURE_H,
               "face_regions_source_xyxy": FACES, "face_regions_canvas_xyxy": face_boxes(),
               "face_review": "Manual regions including background people; exact pixel comparisons after uniform scaling.",
               "colors": {"ground": GROUND, "ink": INK, "red": RED, "muted": MUTED, "paper": PAPER, "highlight": YELLOW},
               "fonts": {k: str(v) for k, v in FONT.items()},
               "sample_copy_only": True, "pipeline_changed": False, "stills": results}
    (OUT / "MANIFEST.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    (OUT / "README.md").write_text(
        "# TTT long-form graphics audition\n\n"
        "A is clean network; B is bold true crime. Rows 1-7 follow the requested graphics list. "
        "Nathan selects the look before any production integration.\n\n"
        "All 14 PNGs are 1920x1080. SHEET.jpg compares them; PHONE_CHECK.jpg shows 384px-wide reductions. "
        "SOURCE.png is the untouched decoded frame. MANIFEST.json records source, crop, fonts, colors and hashes.\n\n"
        "The source is local 8BpyYIAS6b8.full.mp4 at 01:26:40.000. The central Zoom picture is cropped "
        "and scaled uniformly; the bottom Zoom logo is outside the crop. No faces are retouched. "
        "Graphics sit outside the picture; source face regions are compared pixel for pixel after scaling.\n\n"
        "Copy is supplied design-example text, not verified claims about these people. The preview label remains "
        "visible in each still. LIVE COURT RECORD is a proposed source label, not a claim of current live broadcasting.\n\n"
        "Oswald Medium and charcoal/ivory/red match research/remotion-sting/src/common.tsx. "
        "Anton, Arial, Consolas, warm paper and yellow echo tools/house_intro.py. "
        "No image generation, downloads, paid calls, production changes or publication occurred.\n",
        encoding="utf-8")
    print(f"Rendered and verified {len(results)} stills; {OUT / 'SHEET.jpg'}")


if __name__ == "__main__":
    main()
