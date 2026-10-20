import json,random,subprocess,sys,collections
sel=json.load(open('selection.json',encoding='utf-8'))
def words(v,t):
    try: return ' '.join(x[2] for x in json.load(open(f'words/{v}.json',encoding='utf-8')) if x[0]<t)
    except Exception: return ''
by=collections.defaultdict(lambda:{'hit':[],'flop':[]})
for r in sel:
    if words(r['id'],3): by[r['channel']][r['group']].append(r)
pairs=[]
for ch,g in by.items():
    for h,f in zip(g['hit'],g['flop']): pairs.append((h,f))
random.Random(3).shuffle(pairs)
T=float(sys.argv[1]); withtitle=sys.argv[2]=='title'
lines=[];truth={}
for i,(h,f) in enumerate(pairs):
    a,b=(h,f) if random.Random(i).random()<.5 else (f,h)
    truth[f'P{i}']='A' if a is h else 'B'
    fmt=lambda r:(f'title "{r["title"]}" | ' if withtitle else '')+f'first {T:g}s: "{words(r["id"],T)}"'
    lines.append(f'P{i}: A) {fmt(a)}\n     B) {fmt(b)}')
SYS="Each pair is two courtroom YouTube Shorts from the SAME channel. One got 10x+ the channel's median views, the other under half the median. From the opening words (auto-transcribed) pick which went viral. Return ONLY JSON {\"picks\":{\"P0\":\"A\",...}}"
r=subprocess.run(['claude','-p','--model','opus','--system-prompt',SYS,'--output-format','text'],input='\n'.join(lines),capture_output=True,text=True,encoding='utf-8',timeout=900).stdout
p=json.loads(r[r.find('{'):r.rfind('}')+1])['picks']
ok=sum(p.get(k)==v for k,v in truth.items()); print(f'T={T} title={withtitle}: {ok}/{len(truth)} = {ok/len(truth):.0%}')
