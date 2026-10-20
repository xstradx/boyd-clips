"""Would a scroller pick OUR video over everyone else's? A mock YouTube feed test.

Nathan, 2026-10-04: "you need to be able to look at the thumbnail and already feel the
video and get an idea of what that video's going to be about as if someone's scrolling
through their youtube feed we need to think how are we going to make them choose OUR
video over everyone else's EVERYTIME". And: "would this make it to the algorithm".

Each finished thumbnail (A/B/C of a long-form package, or a Short cover) is placed with
its title in a phone-sized feed among the biggest recent hits of the big crime channels
(JCS, Code Blue Cam, Law&Crime, Court TV, PoliceActivity), fetched from YouTube's image CDN.
A different model from the one that wrote the packaging (Codex, as the watch-back)
picks the ONE it would tap and says what it thinks our video is about from a glance.
Our position in the grid changes per slot so the judge cannot learn a spot.

This is evidence, not proof (a model is not an audience): a loss is a reason to remake
the thumbnail before Nathan sees it; a win does not make a thumbnail good by itself.

    python tools/feed_check.py PACKAGE_DIR            # A/B/C in PACKAGE_DIR (TITLES.json)
    python tools/feed_check.py --image X.jpg --title "..." [--vertical]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CACHE = ROOT / "data" / "feed_rivals"
N_RIVALS = 5
TILE_W, TILE_H = 360, 202          # a phone feed's thumbnail width at 1x

SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {"pick": {"type": "integer"}, "why_pick": {"type": "string"},
                         "ours_about": {"type": "string"}, "ours_feel": {"type": "string"},
                         "ours_rank": {"type": "integer"}, "fix": {"type": "string"}},
          "required": ["pick", "why_pick", "ours_about", "ours_feel", "ours_rank", "fix"]}
SYSTEM = """You are an ordinary person scrolling YouTube on your phone. You like true crime and
court videos but have never heard of any of these channels. The image is your feed: numbered
videos, each a thumbnail with its title under it.
- pick: the number of the ONE video you would tap first. Be honest; do not favour any tile.
- why_pick: what made you tap it, in one sentence.
- ours_about / ours_feel: for video #{ours} only, what you think it is about and what it feels
  like (funny, tense, shocking, sad...) from a glance, in one sentence each.
- ours_rank: where #{ours} ranks among all of them for you (1 = would tap first).
- fix: one concrete change that would make #{ours} the one you tap (empty if it already is)."""


# Nathan 2026-10-04: "what if theirs suck too" - the Boyd copy channels are a low bar. The
# competition is what a true-crime viewer's feed actually holds: the biggest recent hits of the
# biggest crime channels (view counts read 2026-10-04 with yt-dlp --flat-playlist).
GIANTS = [
    ("Mwt35SEeR9w", "What pretending to be crazy looks like"),                      # JCS 67M
    ("DRfkvO8dU-0", "Mom Gets So Drunk Her Own 8-Year-Old Turns Her In"),            # Code Blue Cam 9.8M
    ("jDllx_oo_3E", "Teen’s Brilliant Escape Plan Ends With 71 Years in Prison"),  # Code Blue Cam 3.8M
    ("RTt6JZBcNnI", "Officer Shoots Man After He Pulls Out a Large Knife"),         # PoliceActivity 1.3M
    ("0cO50hNA2cs", "Prime Crime: Young Server Vanishes in Bonefish Grill Parking Lot"),  # Law&Crime 1.1M
    ("nMX32Ip3BR0", "TikTok Couple TORCHED Abandoned Home: Cops"),                   # Law&Crime 1.0M
    ("5WLw8meXt3Q", "Caleb Flynn FREAKS OUT as Jury Seals His Fate!"),               # Court TV 347K
]


def rival_thumbs(offset: int = 0) -> list[tuple[Path, str]]:
    """N_RIVALS giant-channel hits (cached jpg + title), rotated by `offset` so slots meet different feeds."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(len(GIANTS)):
        vid, title = GIANTS[(i + offset) % len(GIANTS)]
        jpg = CACHE / f"{vid}.jpg"
        if not jpg.exists():
            try:
                jpg.write_bytes(urllib.request.urlopen(
                    f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", timeout=20).read())
            except OSError:
                continue
        out.append((jpg, title))
        if len(out) == N_RIVALS:
            break
    return out


def feed_image(ours: Path, title: str, slot_index: int, dst: Path, vertical: bool = False) -> int:
    """Grid of rivals + ours (2 columns); returns our 1-based number."""
    from PIL import Image, ImageDraw, ImageFont
    rivals = rival_thumbs(slot_index)
    pos = slot_index % (len(rivals) + 1)
    tiles = rivals[:pos] + [(ours, title)] + rivals[pos:]
    font = ImageFont.truetype("arial.ttf", 17)
    num = ImageFont.truetype("arialbd.ttf", 20)
    cell_h = TILE_H + 62
    sheet = Image.new("RGB", (2 * TILE_W + 30, cell_h * ((len(tiles) + 1) // 2) + 10), (15, 15, 15))
    d = ImageDraw.Draw(sheet)
    for i, (img, t) in enumerate(tiles):
        x, y = 10 + (i % 2) * (TILE_W + 10), 10 + (i // 2) * cell_h
        im = Image.open(img).convert("RGB")
        if vertical and Path(img) == ours:
            # a Short cover meets the feed as a tall card: fit it into the tile height, centred
            h = TILE_H; w = int(im.width * h / im.height)
            card = Image.new("RGB", (TILE_W, TILE_H), (0, 0, 0)); card.paste(im.resize((w, h)), ((TILE_W - w) // 2, 0))
            im = card
        else:
            # hqdefault has letterbox bars; crop to 16:9 like the feed does
            if abs(im.width / im.height - 16 / 9) > 0.05:
                h = int(im.width * 9 / 16); top = (im.height - h) // 2
                im = im.crop((0, top, im.width, top + h))
            im = im.resize((TILE_W, TILE_H))
        sheet.paste(im, (x, y))
        d.text((x + 4, y + 4), f"#{i + 1}", fill=(255, 255, 0), font=num, stroke_width=2, stroke_fill=(0, 0, 0))
        words, line, lines = t.split(), "", []
        for w in words:
            if d.textlength(line + " " + w, font=font) > TILE_W - 4 and line:
                lines.append(line); line = w
            else:
                line = (line + " " + w).strip()
        lines.append(line)
        for j, ln in enumerate(lines[:2]):
            d.text((x, y + TILE_H + 6 + j * 22), ln, fill=(235, 235, 235), font=font)
    sheet.save(dst, quality=90)
    return pos + 1


def judge(feed: Path, ours: int, label: str) -> dict:
    from boydclips.llm import CodexCliBackend
    be = CodexCliBackend(model="gpt-6.1-sol", effort="medium", timeout_s=600, attempts=1, provider=None)
    res = be.complete(SYSTEM.replace("{ours}", str(ours)), "Your feed is attached.", SCHEMA,
                      label=label, images=[feed])
    res["ours"] = ours
    res["won"] = res.get("pick") == ours
    return res


def check_package(pkg: Path, slots: str = "ABC") -> dict:
    """Judge `slots`; results merge into FEED_CHECK.json beside the slots not re-judged."""
    titles = json.loads((pkg / "TITLES.json").read_text(encoding="utf-8"))
    saved = pkg / "FEED_CHECK.json"
    results = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    for i, slot in enumerate("ABC"):
        img = pkg / f"{slot}.jpg"
        if slot not in slots or not img.exists():
            continue
        t = titles.get(slot, {}).get("title") if isinstance(titles.get(slot), dict) else titles.get(slot)
        feed = pkg / f"FEED_{slot}.jpg"
        ours = feed_image(img, str(t or ""), i * 2 + 1, feed)
        results[slot] = judge(feed, ours, f"feed_{pkg.name}_{slot}")
    (pkg / "FEED_CHECK.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return results


def report(results: dict) -> str:
    lines = []
    for slot, r in results.items():
        verdict = "WON the feed" if r.get("won") else f"LOST (tapped #{r.get('pick')} first; ours ranked {r.get('ours_rank')})"
        lines.append(f"{slot}: {verdict} - reads as: {r.get('ours_about')} [{r.get('ours_feel')}]"
                     + ("" if r.get("won") else f"\n   fix: {r.get('fix')}"))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("package", nargs="?", type=Path)
    ap.add_argument("--image", type=Path)
    ap.add_argument("--title", default="")
    ap.add_argument("--vertical", action="store_true")
    a = ap.parse_args()
    if a.image:
        feed = a.image.with_name(a.image.stem + "_FEED.jpg")
        ours = feed_image(a.image, a.title, 2, feed, vertical=a.vertical)
        res = {"cover": judge(feed, ours, "feed_" + a.image.stem)}
    else:
        res = check_package(a.package.resolve())
    print(report(res))
    return 0 if all(r.get("won") for r in res.values()) else 3


if __name__ == "__main__":
    raise SystemExit(main())
