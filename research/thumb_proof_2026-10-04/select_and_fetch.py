"""Pick top-4 outliers and bottom-2 (below median) per channel among typical-length videos; download thumbnails."""
import csv, os, urllib.request, collections
HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, 'raw_scores.csv'), encoding='utf-8')))
by = collections.defaultdict(list)
for r in rows:
    if r['typical_dur'] == 'True':
        r['outlier'] = float(r['outlier']); r['local'] = float(r['local']); by[r['channel']].append(r)
os.makedirs(os.path.join(HERE, 'thumbs'), exist_ok=True)
sel = []
for ch, rs in by.items():
    rs.sort(key=lambda r: r['outlier'], reverse=True)
    for r in rs[:4]: r['group'] = 'winner'; sel.append(r)
    for r in rs[-2:]:
        assert r['outlier'] < 1; r['group'] = 'loser'; sel.append(r)
    # two more negatives chosen by the LOCAL score (views vs neighbouring uploads), so they are
    # not explained by the video's age or the channel's growth curve; must be >= 45 days old
    taken = {r['id'] for r in sel}
    extra = sorted([r for r in rs if r['id'] not in taken and int(r['age_days']) >= 45 and r['outlier'] < 1],
                   key=lambda r: r['local'])[:2]
    for r in extra: r['group'] = 'loser'; r['pick'] = 'local'; sel.append(r)
for r in sel:
    p = os.path.join(HERE, 'thumbs', r['id'] + '.jpg')
    r['thumb'] = 'thumbs/' + r['id'] + '.jpg'
    if os.path.exists(p): continue
    for q in ('maxresdefault', 'sddefault', 'hqdefault'):
        try:
            data = urllib.request.urlopen(f'https://i.ytimg.com/vi/{r["id"]}/{q}.jpg', timeout=20).read()
            if len(data) > 2000: open(p, 'wb').write(data); r['q'] = q; break
        except Exception: pass
with open(os.path.join(HERE, 'selected.csv'), 'w', newline='', encoding='utf-8') as fh:
    keys = ['group', 'channel', 'id', 'title', 'views', 'age_days', 'duration_s', 'outlier', 'local', 'ch_median', 'thumb', 'pick']
    w = csv.DictWriter(fh, fieldnames=keys, extrasaction='ignore'); w.writeheader(); w.writerows(sel)
for r in sel: print(r['group'][0], r['channel'][:18].ljust(18), str(r['outlier']).rjust(6), str(r['local']).rjust(6), r['views'].rjust(9), r['title'][:70])
