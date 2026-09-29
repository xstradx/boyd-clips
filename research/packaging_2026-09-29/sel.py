import json,collections
s=json.load(open('scored.json',encoding='utf-8'))
by=collections.defaultdict(list)
for x in s: by[x['ch']].append(x)
top=[];bot=[]
for k,v in by.items():
    v=sorted(v,key=lambda x:-x['lscore'])
    top+= v[:3]
    bot+= [x for x in v[-2:]]
# fill top with overall best not already
ids={x['id'] for x in top}
for x in sorted(s,key=lambda x:-x['lscore']):
    if len(top)>=60: break
    if x['id'] not in ids: top.append(x); ids.add(x['id'])
for x in top: x['grp']='top'
for x in bot: x['grp']='bot'
sel=top+bot
json.dump(sel,open('sel.json','w',encoding='utf-8'),indent=0)
print(len(top),len(bot))
