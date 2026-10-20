import json,glob,re,collections
def norm(t): return re.sub(r"[^a-z0-9' ]"," ",t.lower()).split()
reels=json.load(open("reel_text.json"))
grams={};nG={}
for rid,t in reels.items():
    w=norm(t); s=set(" ".join(w[i:i+5]) for i in range(len(w)-4)); nG[rid]=len(s)
    for g in s: grams.setdefault(g,set()).add(rid)
hits=collections.defaultdict(lambda:collections.defaultdict(list))
meta={}
for f in glob.glob("../../work/*/*.transcript.json"):
    d=json.load(open(f,encoding="utf-8")); toks=[];times=[]
    for x in d["words"]:
        for tk in norm(x["w"]): toks.append(tk);times.append(x["t"])
    meta[d["video_id"]]=d["source"]
    for i in range(len(toks)-4):
        g=" ".join(toks[i:i+5])
        if g in grams:
            for rid in grams[g]: hits[rid][d["video_id"]].append((times[i],g))
res={}
for rid in reels:
    cands=[]
    for v,lst in hits[rid].items():
        lst.sort(); 
        # best 400 s window by distinct grams
        best=(0,0,0);j=0
        for i in range(len(lst)):
            while lst[i][0]-lst[j][0]>400: j+=1
            n=len(set(g for _,g in lst[j:i+1]))
            if n>best[0]: best=(n,lst[j][0],lst[i][0])
        cands.append((best[0],v,round(best[1]),round(best[2])))
    cands.sort(reverse=True)
    res[rid]={"grams":nG[rid],"top":cands[:3]}
    print(rid,nG[rid],cands[:3])
json.dump(res,open("matches.json","w"),indent=1)
