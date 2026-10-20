"""Drop finder for the 2026-10-08 fast pull. Prints per-video hook numbers and big drops."""
import json, glob, statistics as st
def interp(c, t):
    for a, b in zip(c, c[1:]):
        if a['t_s'] <= t <= b['t_s']:
            if b['t_s'] == a['t_s']: return a['pct']
            return a['pct'] + (b['pct']-a['pct'])*(t-a['t_s'])/(b['t_s']-a['t_s'])
    return c[-1]['pct']
out = []
for f in glob.glob('state/studio/*.json'):
    s = json.load(open(f, encoding='utf-8'))
    c = s['retention']; L = s['duration_s']; r0 = c[0]['pct']
    rec = dict(id=s['video_id'], kind=s['kind'], views=s['views'], L=L, avp=s['average_view_percentage'],
               stayed=s.get('stayed_to_watch_pct'), ctr=s.get('impressions_ctr_pct'), title=s['title'][:70])
    if s['kind'] == 'short':
        rec['keep3'] = round(100*interp(c,3)/r0); rec['keep10'] = round(100*interp(c,10)/r0)
        rec['keep_end'] = round(100*interp(c,L-2)/r0)
        win = 3; body_end = L - 3
    else:
        rec['r30'] = round(interp(c,30)); rec['r60'] = round(interp(c,60)); rec['r0'] = round(r0)
        rec['r10'] = round(interp(c,10))
        win = max(10, L/40); body_end = L*0.95
    # drops: loss of share of starting audience over a window, beyond 'normal' slope
    drops = []
    t = 2 if s['kind']=='short' else 15
    step = 1 if s['kind']=='short' else max(5, L/99)
    while t + win <= body_end:
        loss = (interp(c,t) - interp(c,t+win)) / r0 * 100
        drops.append((loss, t))
        t += step
    if drops:
        med = st.median(d[0] for d in drops)
        big = []
        for loss, t in sorted(drops, reverse=True):
            if loss < med*2 or len(big) >= 3: break
            if all(abs(t-b[1]) > win*1.5 for b in big): big.append((round(loss,1), round(t)))
        rec['median_loss_per_win'] = round(med,1); rec['win_s'] = round(win); rec['big_drops'] = big
    out.append(rec)
json.dump(out, open('research/audience/2026-10-08_fastpull/metrics.json','w',encoding='utf-8'), indent=1, ensure_ascii=False)
for k in ('short','long'):
    print('==', k)
    rows = sorted([o for o in out if o['kind']==k], key=lambda o: -o['views'])
    for o in rows:
        if k=='short': print(o['id'], o['views'], 'stayed', o['stayed'], 'k3', o['keep3'], 'k10', o['keep10'], 'L', o['L'], 'med', o.get('median_loss_per_win'), 'drops', o.get('big_drops'), '|', o['title'])
        else: print(o['id'], o['views'], 'ctr', o['ctr'], 'avp', o['avp'], 'r0', o['r0'], 'r10', o['r10'], 'r30', o['r30'], 'r60', o['r60'], 'L', o['L'], 'win', o.get('win_s'), 'drops', o.get('big_drops'), '|', o['title'])
