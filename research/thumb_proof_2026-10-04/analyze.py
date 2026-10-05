"""Merge selection + hand coding + pixel metrics into data.csv and print winner/loser comparisons."""
import csv, os, collections, math
from PIL import Image, ImageStat
from coding import C, FIELDS
HERE = os.path.dirname(os.path.abspath(__file__))
sel = list(csv.DictReader(open(os.path.join(HERE, 'selected.csv'), encoding='utf-8')))
rows = []
for r in sel:
    im = Image.open(os.path.join(HERE, r['thumb'])).convert('RGB')
    w, h = im.size
    if abs(w / h - 4 / 3) < 0.05:
        nh = int(w * 9 / 16); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    im = im.resize((320, 180))
    lum = ImageStat.Stat(im.convert('L')).mean[0]
    sat = ImageStat.Stat(im.convert('HSV')).mean[1]
    d = dict(zip(FIELDS, C[r['id']]))
    rows.append(dict(group=r['group'], pick=r['pick'] or 'outlier', channel=r['channel'], id=r['id'], title=r['title'],
                     views=r['views'], age_days=r['age_days'], outlier=r['outlier'], local=r['local'],
                     **d, luminance=round(lum, 1), saturation=round(sat, 1), thumb='thumbs/' + r['id'] + '.jpg'))
with open(os.path.join(HERE, 'data.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

FEATS = {
    'text: own quote': lambda r: r['text'] == 'quote',
    'text: narrator label': lambda r: r['text'] == 'label',
    'text: none': lambda r: r['text'] == 'none',
    'text repeats title': lambda r: r['split'] == 'repeats',
    'text adds to title': lambda r: r['split'] == 'adds',
    'conflict moment': lambda r: r['moment'] == 'conflict',
    'look: AI': lambda r: r['look'] == 'ai',
    'look: edited/collage': lambda r: r['look'] == 'edited',
    'look: single real frame': lambda r: r['look'] == 'real',
    'arrow/circle': lambda r: r['arrow'] == 1,
    'no readable face': lambda r: r['faces'] == 0,
    'exactly 1 face': lambda r: r['faces'] == 1,
    '2 faces': lambda r: r['faces'] == 2,
    '3+ faces': lambda r: r['faces'] >= 3,
    'close-up framing': lambda r: r['frame'] == 'close',
    'wide framing': lambda r: r['frame'] == 'wide',
    'night/dark scene': lambda r: r['night'] == 1,
    'judge face dominant': lambda r: r['who'] == 'judge',
    'suspect face dominant': lambda r: r['who'] == 'suspect',
    'emotion: shock/distress': lambda r: r['emo'] in ('shock', 'distress'),
    'emotion: anger': lambda r: r['emo'] == 'anger',
    'emotion: smug/smile': lambda r: r['emo'] in ('smug', 'smile'),
    'emotion: neutral/none': lambda r: r['emo'] in ('neutral', 'none'),
}
W = [r for r in rows if r['group'] == 'winner']; L = [r for r in rows if r['group'] == 'loser']
chs = list(dict.fromkeys(r['channel'] for r in rows))
def sign_p(k, n):  # two-sided exact sign test
    if n == 0: return 1.0
    m = min(k, n - k); return min(1.0, 2 * sum(math.comb(n, i) for i in range(m + 1)) / 2 ** n)
print(f'winners {len(W)}  losers {len(L)}  channels {len(chs)}')
print(f"{'feature':28s} {'W':>9s} {'L':>9s}  ch W>L  W<L  tie(varies)  sign-p")
for name, f in FEATS.items():
    wk = sum(map(f, W)); lk = sum(map(f, L))
    up = dn = tie = 0
    for ch in chs:
        cw = [r for r in W if r['channel'] == ch]; cl = [r for r in L if r['channel'] == ch]
        a = sum(map(f, cw)) / len(cw); b = sum(map(f, cl)) / len(cl)
        if a > b: up += 1
        elif a < b: dn += 1
        elif 0 < a < 1 or 0 < b < 1: tie += 1
    print(f"{name:28s} {wk:3d}/{len(W)} {100*wk/len(W):3.0f}% {lk:3d}/{len(L)} {100*lk/len(L):3.0f}%  {up:5d} {dn:4d} {tie:5d}   {sign_p(up, up+dn):.3f}")
for k in ('luminance', 'saturation'):
    up = dn = 0
    for ch in chs:
        a = sum(r[k] for r in W if r['channel'] == ch) / 4
        cl = [r for r in L if r['channel'] == ch]; b = sum(r[k] for r in cl) / len(cl)
        up += a > b; dn += a < b
    print(f"{k}: W mean {sum(r[k] for r in W)/len(W):.1f}  L mean {sum(r[k] for r in L)/len(L):.1f}  channels W>L {up} W<L {dn} p={sign_p(up, up+dn):.3f}")
tw = [r['words'] for r in W if r['words']]; tl = [r['words'] for r in L if r['words']]
print('words when text present: W', sum(tw)/len(tw), len(tw), ' L', sum(tl)/len(tl), len(tl))
print('mean outlier W', sum(float(r['outlier']) for r in W)/len(W), ' L', sum(float(r['outlier']) for r in L)/len(L))
