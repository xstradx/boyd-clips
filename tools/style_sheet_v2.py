"""Local graphics audition using the approved house fonts. No production changes."""
from pathlib import Path
from functools import lru_cache
import hashlib
import json
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'out/review/style_sheet_v2'
SOURCE = Path(r'D:\Boyd Clips\docket_cache\8BpyYIAS6b8.full.mp4')
HOUSE = Path(r'D:\Boyd Clips\phone\sneaker_longform_opening_40s.mp4')
W, H = 1920, 1080
INK = (242, 238, 227, 255)
GROUND = (21, 24, 29)
ACCENT = (212, 43, 43, 255)
# Exact 16:9 crop of the live court tile: no Zoom chrome or source labels.
CROP = (672, 184, 1248, 508)
FACES = [(815, 292, 933, 429), (1031, 247, 1123, 355),
         (708, 393, 745, 442), (761, 397, 801, 445),
         (810, 389, 844, 425), (1149, 409, 1186, 451)]
TITLES = ['Charge lower-third', 'State is asking', 'Fact pop-up', 'Section title',
          'Ruling', 'What happened next', 'Corner bug']


@lru_cache(None)
def font(size, headline=False, weight='Regular'):
    path = ROOT / 'assets/fonts' / ('TTTHeadline-Regular.ttf' if headline else 'Archivo-Var.ttf')
    f = ImageFont.truetype(str(path), size)
    if not headline:
        f.set_variation_by_name(weight)
    return f


def text(im, value, xy, size=48, headline=False, weight='Regular', color=INK):
    d = ImageDraw.Draw(im)
    f = font(size, headline, weight)
    box = d.textbbox(xy, value, font=f, anchor='lt')
    assert box[2] <= W - 96 and box[3] <= H - 54, (value, box)
    d.text(xy, value, font=f, fill=color, anchor='lt')
    return box


def backdrop(layer, variant, box):
    if variant == 'A':
        ImageDraw.Draw(layer).rectangle(box, fill=GROUND + (224,))
    else:
        # Continuous local falloff, no rectangle edge; ends before every face.
        x0, y0, x1, y1 = box
        mask = Image.new('L', (W, H))
        # Low-resolution analytical ramp is expanded smoothly; the top remains
        # exactly transparent until y0-20, preserving the reviewed faces.
        patch = Image.new('L', (W, H - (y0 - 20)))
        p = patch.load()
        for y in range(patch.height):
            vertical = min(1., y / 65)
            for x in range(W):
                horizontal = max(0., min(1., (x1 + 240 - x) / 300))
                p[x, y] = round(205 * vertical * horizontal)
        mask.paste(patch, (0, y0 - 20))
        shade = Image.new('RGBA', (W, H), GROUND + (0,))
        shade.putalpha(mask)
        layer.alpha_composite(shade)


def render(base, n, variant):
    layer = Image.new('RGBA', (W, H))
    x, y = 96, 912
    if n == 1:
        backdrop(layer, variant, (x, y, 1130, y + 96))
        text(layer, 'Charge: Unauthorized use of a vehicle', (120, 941), weight='Medium')
    elif n == 2:
        backdrop(layer, variant, (x, y, 1110, y + 96))
        text(layer, 'State is asking: 10 years in prison', (120, 941), weight='Medium')
    elif n == 3:
        backdrop(layer, variant, (x, y, 865, y + 96))
        text(layer, 'On probation since 2022', (120, 941), weight='Medium')
    elif n == 4:
        backdrop(layer, variant, (x, y, 514, y + 96))
        text(layer, 'The ruling', (120, 936), size=54, headline=True)
    elif n == 5:
        backdrop(layer, variant, (x, 896, 550, 1024))
        text(layer, 'Sentenced:', (120, 913), size=34, weight='Medium')
        text(layer, '5 years in prison', (120, 957), size=54, headline=True)
    elif n == 6:
        backdrop(layer, variant, (x, 896, 1320, 1024))
        text(layer, 'What happened next', (120, 913), size=34, weight='Medium')
        text(layer, 'Four years later, back before the same judge.', (120, 969), size=48)
    else:
        text(layer, 'TTT', (1745, 969), size=38, headline=True, color=(242, 238, 227, 135))
    out = Image.alpha_composite(base.convert('RGBA'), layer).convert('RGB')
    for box in FACES:
        mapped = tuple(round((v - CROP[i % 2]) * W / 576) for i, v in enumerate(box))
        assert not ImageChops.difference(out.crop(mapped), base.crop(mapped)).getbbox(), (n, variant, mapped)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / 'SOURCE_RAW.png'
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-ss', '5200', '-i', str(SOURCE),
                    '-frames:v', '1', '-y', str(raw)], check=True, timeout=60)
    base = Image.open(raw).convert('RGB').crop(CROP).resize((W, H), Image.Resampling.LANCZOS)
    base.save(OUT / 'SOURCE.png')
    phone = Image.new('RGB', (840, 1860), GROUND)
    sheet = Image.new('RGB', (1980, 4280), GROUND)
    for target, scale in [(phone, 1), (sheet, 2)]:
        d = ImageDraw.Draw(target)
        d.text((20, 12), 'TTT graphics / v2', font=font(22 * scale), fill=INK[:3])
        d.text((20, 44 * scale), 'A / Broadcast', font=font(16 * scale), fill=INK[:3])
        d.text((440 if scale == 1 else 1000, 44 * scale), 'B / Documentary', font=font(16 * scale), fill=INK[:3])
    results = []
    for n, title in enumerate(TITLES, 1):
        for col, variant in enumerate('AB'):
            label = f'{n}{variant}'
            im = render(base, n, variant)
            path = OUT / f'{label}.png'
            im.save(path)
            small = im.resize((400, 225), Image.Resampling.LANCZOS)
            small.save(OUT / f'{label}_phone.png')
            for target, tw, th, x, y, label_size in [
                (phone, 400, 225, 20 + col * 420, 90 + (n-1)*252, 15),
                (sheet, 960, 540, 20 + col * 980, 160 + (n-1)*584, 24)]:
                ImageDraw.Draw(target).text((x, y), f'{label} / {title}', font=font(label_size), fill=INK[:3])
                target.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (x, y + label_size + 8))
            results.append({'file': path.name, 'element': title, 'variant': variant,
                            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                            'size': [W, H], 'phone_size': [400, 225], 'faces_unchanged': True})
    sheet.save(OUT / 'SHEET.jpg', quality=95, subsampling=0)
    phone.save(OUT / 'PHONE_CHECK.jpg', quality=95, subsampling=0)
    (OUT / 'MANIFEST.json').write_text(json.dumps({'source': str(SOURCE), 'source_seconds': 5200,
        'crop': CROP, 'house_reference': str(HOUSE), 'sample_copy_not_verified_for_pictured_case': True,
        'lower_third_height_px': 96, 'ruling_height_px': 128,
        'fonts': ['TTTHeadline-Regular.ttf', 'Archivo-Var.ttf'], 'files': results}, indent=2))
    (OUT / 'README.md').write_text('''# TTT long-form graphics v2

Local design audition. The wording is sample copy, not verified claims about the pictured hearing.
The labels belong to the comparison sheets only. No names or profanity were added.

- A: broadcast, translucent charcoal plates. B: documentary, soft local gradients with no plate.
- Both: full-bleed court footage, Archivo sentence-case text, TTTHeadline section and ruling type.
- 96px lower-thirds (8.9% of 1080); 48px Archivo has approximately 35px capital height.
- Ruling plate: 128px (11.9%). Safe left margin: 96px. Bottom margin: 72px for lower-thirds; 56px for two-line cards.
- House palette: charcoal #15181D and warm white #F2EEE3; no decorative accent marks.
- Corner bug: translucent TTT only. A and B deliberately share the same network mark.
- Six face regions, including background people, must remain pixel-identical to SOURCE.png.
- SOURCE.png is a uniform upscale of a 16:9 crop from the real courtroom tile. No added letterbox/header.
- HOUSE_12s.png and HOUSE_22s.png preserve the approved name-tag/paper references inspected before rendering.
- Each 1A–7B PNG is 1920x1080. Each corresponding _phone.png is exactly 400x225.

Rebuild: `python tools/style_sheet_v2.py`. v1 and production renderers are unchanged.
''', encoding='utf-8')
    print(f'Rendered {len(results)} stills and phone copies to {OUT}')


if __name__ == '__main__':
    main()
