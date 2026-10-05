"""House-paper graphics audition. Local stills only; no production renderer changes.

Imports selected drawing functions through AST because the house scripts execute
their CLI, media preparation and narration work on ordinary module import.
"""
from pathlib import Path
from functools import lru_cache
import ast
import hashlib
import json
import math
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'out/review/style_sheet_v3'
SOURCE = Path('D:/Boyd Clips/docket_cache/8BpyYIAS6b8.full.mp4')
HOUSE = Path('D:/Boyd Clips/phone/sneaker_longform_opening_40s.mp4')
W, H = 1920, 1080
COUR = 'C:/Windows/Fonts/courbd.ttf'  # house_longform.COUR / house_plan.FONT[courbd]
INK, RED, PAPER = (25, 25, 25), (220, 30, 30), (246, 243, 235)
# Preserve the entire two-up's width, remove only Zoom labels and outer chrome.
CROP = (12, 184, 1266, 508)
FOOTAGE_Y = 240
FACES_RAW = [(240, 270, 433, 480), (815, 292, 933, 429),
             (1031, 247, 1123, 355), (708, 393, 745, 442),
             (761, 397, 801, 445), (810, 389, 844, 425),
             (1149, 409, 1186, 451)]


@lru_cache(None)
def font(size):
    return ImageFont.truetype(COUR, size)


def load_drawing_functions(filename, names, namespace):
    tree = ast.parse((ROOT / 'tools' / filename).read_text(encoding='utf-8'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), namespace)
    return {name: namespace[name] for name in names}


NS = dict(Image=Image, ImageDraw=ImageDraw, ImageFilter=ImageFilter,
          ImageFont=ImageFont, W=W, H=H, _F={}, RED=RED,
          YEL=(255, 226, 60), MONO=COUR, MONOB=COUR)
load_drawing_functions('house_intro.py', ['F', 'paper'], NS)
load_drawing_functions('house_longform.py', ['paste_clip', 'with_shadow', 'c', 'eo'], NS)
paper, shadow, ease = NS['paper'], NS['with_shadow'], NS['eo']


def blank(w, h, seed=4):
    # The exact house horizontal paper fibres; crop away its empty header rule.
    p = paper(w, h + 180, [], '').crop((0, 180, w, h + 180))
    # Fine deterministic paper grain from house_longform's report-page formula.
    rng = np.random.default_rng(seed)
    pn = rng.normal(0, 2, (h, w, 1)).astype(np.float32)
    p = Image.fromarray(np.clip(np.asarray(p).astype(np.float32) +
        np.concatenate([pn, pn, pn, 0 * pn], -1), 0, 255).astype(np.uint8))
    # Subtle cut edge, never a decorative zigzag or distressed parchment.
    mask = Image.new('L', (w, h), 255)
    d = ImageDraw.Draw(mask)
    for x in range(0, w, 7):
        d.line((x, h-1, x+6, h-1-int(rng.integers(0, 3))), fill=0, width=2)
    p.putalpha(mask)
    return p


def txt(p, value, xy, size, color=INK):
    d = ImageDraw.Draw(p)
    box = d.textbbox(xy, value, font=font(size), anchor='lt')
    assert box[2] < p.width-15 and box[3] < p.height-10, (value, box, p.size)
    d.text(xy, value, font=font(size), fill=color, anchor='lt')
    return box


def ellipse(p, box):
    # Exact marker geometry from house_intro.paper, adapted to a measured phrase.
    x0, y0, x1, y1 = box
    cx, cy = (x0+x1)/2, (y0+y1)/2
    rx, ry = (x1-x0)/2+25, (y1-y0)/2+15
    d = ImageDraw.Draw(p)
    d.arc((cx-rx, cy-ry, cx+rx, cy+ry), -90, 267, fill=RED, width=7)
    d.arc((cx-rx+3, cy-ry-2, cx+rx+5, cy+ry-1), 8, 117, fill=RED+(155,), width=3)


def card(n):
    if n == 1:
        p = blank(570, 215)
        txt(p, 'CHARGE:', (30, 24), 40)
        txt(p, 'UNAUTHORIZED USE', (30, 82), 48)
        txt(p, 'OF A VEHICLE', (30, 141), 48)
    elif n == 2:
        p = blank(570, 192)
        txt(p, 'THE STATE IS ASKING:', (30, 27), 42)
        b = txt(p, '10 YEARS', (66, 100), 60)
        ellipse(p, b)
    elif n == 3:
        p = blank(510, 194)
        txt(p, 'ON PROBATION', (30, 29), 48)
        b = txt(p, 'SINCE 2022', (30, 100), 48)
        d = ImageDraw.Draw(p)
        d.line([(b[0]-3,b[3]+13), (b[0]+130,b[3]+10), (b[2]+8,b[3]+14)], fill=RED, width=7)
    elif n == 4:
        p = blank(384, 99)
        txt(p, 'THE RULING', (30, 27), 50)
    elif n == 5:
        p = blank(550, 238)
        stamp = Image.new('RGBA', p.size)
        d = ImageDraw.Draw(stamp)
        d.rectangle((23, 27, 524, 202), outline=RED, width=6)
        d.rectangle((31, 35, 516, 194), outline=RED, width=2)
        txt(stamp, 'SENTENCED', (72, 57), 62, RED)
        txt(stamp, '5 YEARS PRISON', (56, 137), 50, RED)
        a = np.array(stamp.getchannel('A'))
        rng = np.random.default_rng(54)
        # Broken ink only; paper and footage never receive distress/face filters.
        pressure = rng.uniform(.66, 1, a.shape)
        pressure[rng.random(a.shape) < .09] = 0
        stamp.putalpha(Image.fromarray((a*pressure).astype('uint8')))
        p.alpha_composite(stamp.rotate(-1.2, Image.Resampling.BICUBIC))
    elif n == 6:
        # Actual FROM THE HEARING card function, same title/rule/body structure.
        p = paper(690, 245, [(None, '4 years later, he was back'),
            (None, 'before the same judge.')], 'WHAT HAPPENED NEXT')
        p = p.resize((900, 320), Image.Resampling.LANCZOS)
    else:
        p = blank(123, 62)
        txt(p, 'TTT', (16, 13), 46)
        p.putalpha(p.getchannel('A').point(lambda v: round(v*.48)))
    return p


def position(n, variant):
    if n == 4:
        return (65, 230)
    if n == 6:
        return (65, 730)
    if n == 7:
        return (1730, 263)
    return (65, 720) if variant != 'B' else (1075, 716)


def render(base, n, variant='', progress=1):
    p = card(n)
    angle = -1.5 if variant == 'B' else 1.5
    if n in (4, 7):
        angle = 0
    if n == 6:
        angle = .6
    p = p.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    x, y = position(n, variant)
    if n in (2, 6):
        x = round(x - (1-ease(progress)) * (x+p.width+30))
    layer = Image.new('RGBA', (W, H))
    if n == 6:
        back = blank(880, 300).rotate(-.7, Image.Resampling.BICUBIC, expand=True)
        shadow(layer, back, (x+11, y-5), blur=9, off=(4, 7), strength=100)
    # Padding permits the house shadow blur to extend past the paper edge.
    padded = Image.new('RGBA', (p.width+48, p.height+48))
    padded.alpha_composite(p, (24,24))
    shadow(layer, padded, (x-24, y-24), blur=10, off=(3,7), strength=115)
    if variant == 'B':
        # Small physical pin, attached to the courtroom tile's lower edge.
        d = ImageDraw.Draw(layer)
        px, py = x+p.width//2, y+12
        d.line((px,py+1,px+5,py+19), fill=(80,64,45), width=3)
        d.ellipse((px-8,py-7,px+8,py+9), fill=(146,43,34), outline=(90,27,20), width=2)
        d.ellipse((px-4,py-4,px+1,py), fill=(220,123,103))
    out = Image.alpha_composite(base.convert('RGBA'), layer).convert('RGB')
    for b in faces():
        assert not ImageChops.difference(out.crop(b), base.crop(b)).getbbox(), (n, variant, b)
    if n == 5:
        assert p.width <= W*.30, p.width
    return out


def faces():
    s = W/(CROP[2]-CROP[0])
    return [tuple(round((v-CROP[i%2])*s+(FOOTAGE_Y if i%2 else 0))
                  for i,v in enumerate(b)) for b in FACES_RAW]


def extract(src, sec, dest):
    subprocess.run(['ffmpeg','-v','error','-nostdin','-ss',str(sec),'-i',str(src),
                    '-frames:v','1','-y',str(dest)], check=True, timeout=60)


def contact(items, path, thumb=400, columns=2, title='TTT / HOUSE PAPER / V3'):
    gap, header, labelh = 24, 115, 38
    th = round(thumb*9/16)
    rows = math.ceil(len(items)/columns)
    sheet = Image.new('RGB', (gap+(thumb+gap)*columns, header+rows*(th+labelh+gap)), (46,32,24))
    d = ImageDraw.Draw(sheet)
    d.text((gap,21), title, font=font(26 if thumb==400 else 42), fill=PAPER)
    d.text((gap,64), 'Design audition / requested sample copy', font=font(16 if thumb==400 else 25), fill=(208,187,158))
    for i,(label,im) in enumerate(items):
        x, y = gap+(i%columns)*(thumb+gap), header+(i//columns)*(th+labelh+gap)
        d.text((x,y),label,font=font(18 if thumb==400 else 26),fill=PAPER)
        sheet.paste(im.resize((thumb,th),Image.Resampling.LANCZOS),(x,y+labelh))
    sheet.save(path, quality=96, subsampling=0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    extract(SOURCE, 5200, OUT/'SOURCE_RAW.png')
    raw = Image.open(OUT/'SOURCE_RAW.png').convert('RGB')
    crop = raw.crop(CROP)
    base = Image.new('RGB',(W,H))
    base.paste(crop.resize((W,round(crop.height*W/crop.width)),Image.Resampling.LANCZOS),(0,FOOTAGE_Y))
    base.save(OUT/'SOURCE.png')
    refs = []
    for sec in [12,19,22,25,37]:
        dest = OUT/f'HOUSE_{sec}s.png'
        extract(HOUSE,sec,dest)
        refs.append((f'Approved house / {sec}s',Image.open(dest).convert('RGB')))
    items, records = [], []
    names = {1:'Charge',2:'Stakes',3:'Fact',4:'Section tab',5:'Ruling stamp',6:'Next paper',7:'Corner bug'}
    for n in range(1,8):
        for v in ('A','B') if n<=3 else ('',):
            im = render(base,n,v)
            label = f'{n}{v}'
            dest = OUT/f'{label}.png'
            im.save(dest)
            im.resize((400,225),Image.Resampling.LANCZOS).save(OUT/f'{label}_phone.png')
            items.append((f'{label} / {names[n]}'+(' / pinned' if v=='B' else ''), im))
            records.append(dict(file=dest.name,sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
                                faces_unchanged=True,size=[W,H]))
    # Three samples of the same cubic slide, not three layout variants.
    motion=[]
    for ms in (80,200,450):
        im=render(base,2,'A',ms/450)
        im.save(OUT/f'2A_motion_{ms:03d}ms.png')
        motion.append((f'{ms} ms',im))
    contact(motion,OUT/'ANIMATION_STRIP.jpg',640,3,'STAKES / 450 ms PAPER SLIDE')
    contact(items,OUT/'SHEET.jpg',960)
    contact(items,OUT/'PHONE_CHECK.jpg',400)
    contact(refs,OUT/'HOUSE_REFERENCES.jpg',640,2,'APPROVED HOUSE / SOURCE FRAMES')
    # A second paper has its own slide-in preview as requested.
    contact([(f'{ms} ms',render(base,6,'',ms/450)) for ms in (80,200,450)],
            OUT/'NEXT_PAPER_STRIP.jpg',640,3,'WHAT HAPPENED NEXT / PAPER SLIDE')
    manifest=dict(source=str(SOURCE),source_seconds=5200,house_reference=str(HOUSE),
        crop=CROP,footage_y=FOOTAGE_Y,face_boxes=faces(),
        requested_copy_is_design_sample_not_verified_case_claims=True,
        reuse=['house_intro.paper (exact function; Courier font binding)',
               'house_longform.with_shadow / paste_clip / eo (exact functions)',
               'house_longform.COUR / house_plan.FONT[courbd]',
               'house_intro marker ellipse geometry and RED',
               'house_longform report-page noise formula'],files=records)
    (OUT/'MANIFEST.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (OUT/'README.md').write_text('''# TTT graphics v3: house paper

Local style audition using the requested sample wording. The charge, dates and
sentence are not fact-checked claims about this pictured hearing.

Ten full-resolution stills: 1A/1B, 2A/2B, 3A/3B, then 4, 5, 6 and 7.
A rests at the bottom left; B is pinned to the courtroom tile's lower edge.
Both use the same paper, type and marks. There are no redundant variants of 4–7.

The two-up comes from the original source at 01:26:40, with Boyd left and
courtroom right. The entire two-up width is retained; source labels, outer
Zoom chrome and the Zoom logo are excluded. The band is uniformly enlarged,
centered on the black 1920x1080 canvas, and never face-retouched.

Drawing functions are loaded directly from the live house files via AST to avoid
their top-level CLI/media/voice side effects. Courier Bold is the report font in
house_longform and house_plan. The intro paper fibres, cream and red, report-page
grain, house shadows and cubic slide are reused. The stamp's uneven ink affects
only its graphic. Ruling paper is under 30% of frame width after rotation.

Every still and motion sample checks seven face regions against SOURCE.png.
PHONE_CHECK.jpg presents each full frame at exactly 400x225; individual phone
PNGs are also supplied. ANIMATION_STRIP.jpg shows the stakes entering at 80,
200 and 450 ms. NEXT_PAPER_STRIP.jpg shows the follow-up paper's same motion.
The comparison-sheet headings never appear in the individual video stills.

Rebuild: `python tools/style_sheet_v3.py`. V1, v2 and pipeline code are unchanged.
''',encoding='utf-8')
    print(f'Wrote {len(records)} full-frame stills, phone copies and preview sheets: {OUT}')


if __name__ == '__main__':
    main()
