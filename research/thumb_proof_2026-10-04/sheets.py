"""Contact sheets: per-channel review strips, plus winners.jpg and losers.jpg."""
import csv, os, sys, collections, textwrap
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
sel = list(csv.DictReader(open(os.path.join(HERE, 'selected.csv'), encoding='utf-8')))
def font(sz):
    for f in ('C:/Windows/Fonts/arialbd.ttf', 'C:/Windows/Fonts/arial.ttf'):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()
F, FS = font(18), font(15)
def thumb(r, W):
    im = Image.open(os.path.join(HERE, r['thumb'])).convert('RGB')
    w, h = im.size
    if abs(w / h - 4 / 3) < 0.05:  # hqdefault/sddefault letterbox: crop to 16:9
        nh = int(w * 9 / 16); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return im.resize((W, int(W * 9 / 16)), Image.LANCZOS)
def tile(r, W):
    t = thumb(r, W); H = t.height + 70
    c = Image.new('RGB', (W, H), (20, 20, 20)); c.paste(t, (0, 70)); d = ImageDraw.Draw(c)
    col = (120, 230, 120) if r['group'] == 'winner' else (240, 120, 120)
    d.text((6, 4), f"{r['channel'][:26]} | {int(r['views']):,} views | x{float(r['outlier']):.2f} median", font=F, fill=col)
    for i, line in enumerate(textwrap.wrap(r['title'], int(W / 8.2))[:2]):
        d.text((6, 28 + i * 19), line, font=FS, fill=(235, 235, 235))
    return c
def sheet(rs, cols, W, path):
    tiles = [tile(r, W) for r in rs]; th = tiles[0].height
    rows = (len(tiles) + cols - 1) // cols
    S = Image.new('RGB', (cols * (W + 6), rows * (th + 6)), (0, 0, 0))
    for i, t in enumerate(tiles): S.paste(t, ((i % cols) * (W + 6), (i // cols) * (th + 6)))
    S.save(path, quality=88)
if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'review'), exist_ok=True)
    by = collections.defaultdict(list)
    for r in sel: by[r['channel']].append(r)
    for i, (ch, rs) in enumerate(by.items()):
        sheet(rs, 3, 560, os.path.join(HERE, 'review', f'{i:02d}.jpg'))
    ex = [r for r in sel if r.get('pick') == 'local']
    for k in range(0, len(ex), 9): sheet(ex[k:k + 9], 3, 560, os.path.join(HERE, 'review', f'extra_{k // 9}.jpg'))
    sheet([r for r in sel if r['group'] == 'winner'], 6, 400, os.path.join(HERE, 'winners.jpg'))
    sheet([r for r in sel if r['group'] == 'loser'], 6, 400, os.path.join(HERE, 'losers.jpg'))
    print(list(enumerate(by)))
