import json,statistics,collections
r=json.load(open('rows.json',encoding='utf-8'))
by=collections.defaultdict(list)
for x in r: by[x['ch']].append(x)
keep={'courtroomtime','courtofjustice','courttrialstv','americanjusticefiles','boydsbench','juridocs','trialtales','timeservedcourtwatch','auditthecourt','courtroomconsequences','lawcrime','courttv','fleischerfiles','judgefleischertv','courtroomusa','courtroomreality','boydscourt','sovereignfiles'}
out=[]
for k,v in by.items():
    if k not in keep: continue
    v=[x for x in v if (x['dur'] or 0)>=180]  # long-form only
    med=statistics.median(x['views'] for x in v)
    for i,x in enumerate(v):
        if i<4: continue  # too young
        lo,hi=max(0,i-12),min(len(v),i+13)
        loc=statistics.median(y['views'] for y in v[lo:hi])
        x['i']=i; x['chmed']=med; x['score']=x['views']/max(med,1); x['lscore']=x['views']/max(loc,1)
        x['boyd']='boyd' in (x['title'] or '').lower()
        out.append(x)
json.dump(out,open('scored.json','w',encoding='utf-8'))
s=sorted(out,key=lambda x:-x['lscore'])
print('TOP')
for x in s[:70]: print(f"{x['ch'][:14]:14s} {x['views']:>9,} s={x['score']:5.1f} l={x['lscore']:5.1f} {x['dur']//60:3d}m {x['id']} {x['title'][:120]}")
print('BOTTOM')
for x in s[-40:]: print(f"{x['ch'][:14]:14s} {x['views']:>9,} s={x['score']:5.2f} l={x['lscore']:5.2f} {x['dur']//60:3d}m {x['id']} {x['title'][:120]}")
