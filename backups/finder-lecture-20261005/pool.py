import json, collections, re
R = json.load(open('hearings.json', encoding='utf-8'))
ts = json.load(open('ts_agg.json', encoding='utf-8'))
ok = lambda r: not r['used'] and 150 <= r['span'] <= 2100
pool = {}
def add(r, why):
    k = f"{r['vid']}:{r['t']}"
    pool.setdefault(k, {**r, 'why': []})['why'].append(why)
for r in sorted(filter(ok, R), key=lambda r: -r['rival_views'])[:22]:
    if r['rival_views']: add(r, f"rival proof {r['rival_views']:,} views")
for r in sorted(filter(ok, R), key=lambda r: -(r['laugh'] + r['applause']) / (r['span'] / 600))[:16]:
    if r['laugh'] + r['applause']: add(r, f"courtroom laughter x{r['laugh']+r['applause']}")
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
json.dump(list(pool.values()), open('pool.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(len(pool)); print(collections.Counter(w.split()[0] for p in pool.values() for w in p['why']))
