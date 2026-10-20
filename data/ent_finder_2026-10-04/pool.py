import json, collections, re
R = json.load(open('hearings.json', encoding='utf-8'))
ts = json.load(open('ts_agg.json', encoding='utf-8'))
# cap 2100 -> 3600 s (2026-10-05): the rival-proven Haley Moy hearing (2,439 s) was dropped by it
ok = lambda r: not r['used'] and 150 <= r['span'] <= 3600
pool = {}
def add(r, why):
    k = f"{r['vid']}:{r['t']}"
    pool.setdefault(k, {**r, 'why': []})['why'].append(why)
for r in sorted(filter(ok, R), key=lambda r: -r['rival_views'])[:22]:
    if r['rival_views']: add(r, f"rival proof {r['rival_views']:,} views")
for r in sorted(filter(ok, R), key=lambda r: -(r['laugh'] + r['applause']) / (r['span'] / 600))[:16]:
    if r['laugh'] + r['applause']: add(r, f"courtroom laughter x{r['laugh']+r['applause']}")
# Boyd lectures (2026-10-05): the hearings densest in lecture phrases
for r in filter(ok, R):
    if r.get('lecture', 0) >= 4 and r['lecture'] / (r['span'] / 600) >= 2.5: add(r, f"lecture x{r['lecture']}")
# Facebook rival proof (tools/fb_rivals.py): every hearing a tracked page clipped; their view counts are far
# below the YouTube rivals', so the top-22 cut above never reaches them
for r in filter(ok, R):
    if r.get('fb_views', 0) >= 5000: add(r, f"facebook rival {r['fb_views']:,} views")
for k in ['talks_back', 'caught_lying', 'zoom_chaos', 'gallery', 'contempt', 'absurd', 'self_rep', 'judge_roast']:
    for r in sorted(filter(ok, R), key=lambda r: -r[k] / (r['span'] / 600))[:4]:
        if r[k]: add(r, f"archetype {k} x{r[k]}")
for r in R:
    if f"{r['vid']}:{r['t']}" in ts and ok(r): add(r, f"timestamp comments x{ts[r['vid']+':'+str(r['t'])]['n']}")
# recurring characters: every hearing of the strongest arcs
ARCS = [('thomas', 'henson'), ('daniel', 'balderas'), ('carl', 'robinson'), ('isaiah', 'gibson'), ('eric', 'cantu'), ('ronald', 'allen')]
for r in R:
    n = re.sub(r"[^a-z ]", "", r['name'].lower()).split()
    if len(n) >= 2 and (n[0], n[-1]) in ARCS and 120 <= r['span'] <= 2400:
        add(r, f"recurring {n[0]} {n[-1]}")
# test market: hearings behind our Shorts that popped
for vid, t in [('H_hXwF2dl7E', 3540), ('mvGmUbuS0sU', 6650)]:
    for r in R:
        if r['vid'] == vid and r['t'] - 120 <= t <= r['t'] + r['span']:
            add(r, 'our Short popped')
# Newer first (Nathan 2026-10-05: "It should be newer videos"): every hearing from the last 60 days of dockets with
# any entertainment signal is nominated, and the pool is written newest docket first.
import datetime
_cut = (max(r['date'] for r in R if r['date']) and
        (datetime.date.fromisoformat(max(r['date'] for r in R if r['date'])) - datetime.timedelta(days=60)).isoformat())
SIG = ['laugh', 'applause', 'talks_back', 'caught_lying', 'zoom_chaos', 'gallery', 'contempt', 'absurd', 'self_rep',
       'judge_roast', 'lecture']
for r in filter(ok, R):
    if r['date'] and r['date'] >= _cut and (sum(r.get(k, 0) for k in SIG) >= 2 or r['rival_views']):
        add(r, f"recent {r['date']}")
json.dump(sorted(pool.values(), key=lambda r: r['date'] or '0000', reverse=True),
          open('pool.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(len(pool)); print(collections.Counter(w.split()[0] for p in pool.values() for w in p['why']))
