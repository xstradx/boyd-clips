import json,glob,statistics,os,re
rows=[]
for f in sorted(glob.glob('ch/*.json')):
    n=os.path.basename(f)[:-5]
    try: d=json.load(open(f,encoding='utf-8'))
    except Exception as e: print('bad',n,e); continue
    es=[e for e in d.get('entries',[]) if e and e.get('view_count') is not None]
    for e in es:
        rows.append(dict(ch=n,chname=d.get('channel') or d.get('title'),id=e['id'],title=e.get('title'),views=e['view_count'],dur=e.get('duration'),))
json.dump(rows,open('rows.json','w',encoding='utf-8'))
