"""Find court-niche Shorts with ~1M+ views (public 'Most replayed' curve)."""
import json,re,subprocess,collections,sys
def run(args): return subprocess.run(['yt-dlp','-q','--no-warnings']+args,capture_output=True,text=True,encoding='utf-8',errors='replace',env={**__import__('os').environ,'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1'}).stdout or ''
ids=re.findall(r'"id": "([A-Za-z0-9_-]{11})"',open('../../research/rival_shorts/results.json',encoding='utf-8').read())
import os
chan=json.load(open('channels.json')) if os.path.exists('channels.json') else {}
for v in ([] if chan else None) or list(dict.fromkeys(ids))[:60]:
    out=run(['--skip-download','--print','%(channel)s|%(channel_url)s',f'https://www.youtube.com/shorts/{v}'])
    if '|' in out:
        n,u=out.strip().split('|',1); chan.setdefault(u,n)
# search discovery
for q in ([] if os.path.exists('channels.json') else None) or ['judge boyd','courtroom judge shorts','judge sentences defendant','judge fleischer','court cam judge','judge snaps at defendant','defendant laughs at judge','judge boyd shorts']:
    out=run(['--flat-playlist','--print','%(channel)s|%(channel_url)s',f'ytsearch40:{q} #shorts'])
    for line in out.splitlines():
        if '|' in line:
            n,u=line.split('|',1)
            if u and u!='NA': chan.setdefault(u,n)
json.dump(chan,open('channels.json','w'),indent=1); print(len(chan),'channels')
rows=[]
for u,n in chan.items():
    out=run(['--flat-playlist','--playlist-end','400','--print','%(id)s|%(view_count)s|%(duration)s|%(title)s',u.rstrip('/')+'/shorts'])
    for line in out.splitlines():
        p=line.split('|',3)
        if len(p)==4 and p[1].isdigit(): rows.append(dict(id=p[0],views=int(p[1]),dur=p[2],title=p[3],channel=n))
    print(n,len(rows),flush=True)
big=[r for r in rows if r['views']>=700000]
json.dump(rows,open('all_shorts.json','w',encoding='utf-8'),ensure_ascii=False)
json.dump(big,open('big_shorts.json','w',encoding='utf-8'),ensure_ascii=False,indent=0)
print(len(rows),'shorts;',len(big),'>=700k')
