"""Outlier scores per channel from yt-dlp flat playlists in raw/.
outlier = views / median views of that channel's eligible long-form videos
(age >= 21 days, within the fetched window of up to 120 most recent uploads).
local = views / median of up to 10 neighbours on each side (controls for channel growth/decay)."""
import json, glob, os, statistics, time, csv
HERE = os.path.dirname(os.path.abspath(__file__))
NOW = time.time()
rows = []
summary = []
for f in sorted(glob.glob(os.path.join(HERE, 'raw', '*.json'))):
    d = json.load(open(f, encoding='utf-8'))
    ch = (d.get('channel') or '').strip()
    es = [e for e in d['entries'] if e.get('view_count') is not None and e.get('duration')]
    if ch == 'A&E':  # Court Cam is posted on the A&E channel among other shows; keep only Court Cam
        ch = 'Court Cam (A&E)'
        es = [e for e in es if 'court cam' in e['title'].lower()]
    es = [e for e in es if 180 <= e['duration'] <= 3 * 3600]  # long-form, skip multi-hour streams
    es = [e for e in es if e.get('timestamp') and (NOW - e['timestamp']) / 86400 >= 21]
    es = es[:120]
    if len(es) < 15:
        summary.append((ch, len(es), None)); continue
    if statistics.median(e['view_count'] for e in es) < 250:  # too few views: packaging signal drowned by noise
        summary.append((ch, len(es), 'excluded-low-views')); continue
    med = statistics.median(e['view_count'] for e in es)
    mdur = statistics.median(e['duration'] for e in es)
    for i, e in enumerate(es):
        nb = [x['view_count'] for j, x in enumerate(es) if j != i and abs(j - i) <= 10]
        rows.append(dict(channel=ch, channel_id=f.split(os.sep)[-1][:-5], id=e['id'], title=e['title'],
                         views=e['view_count'], age_days=round((NOW - e['timestamp']) / 86400),
                         duration_s=e['duration'], typical_dur=0.4 * mdur <= e['duration'] <= 2.5 * mdur,
                         outlier=round(e['view_count'] / med, 2),
                         local=round(e['view_count'] / statistics.median(nb), 2), ch_median=med, n=len(es)))
    summary.append((ch, len(es), med))
with open(os.path.join(HERE, 'raw_scores.csv'), 'w', newline='', encoding='utf-8') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
for s in summary: print(s)
