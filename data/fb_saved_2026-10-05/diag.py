import json,sqlite3,re,os
os.chdir(r"C:\Users\natha\Projects\boyd-clips")
M=json.load(open("data/fb_saved_2026-10-05/matches.json"))
M["1491270129427713"]={"top":[[0,"9TQcWf_XA_Q",1900,1960]]}
H=json.load(open("data/ent_finder_2026-10-04/hearings.json",encoding="utf-8"))
P={f"{r['vid']}:{r['t']}" for r in json.load(open("data/ent_finder_2026-10-04/pool.json",encoding="utf-8"))}
F={f"{r['vid']}:{r['t']}" for r in json.load(open("data/ent_finder_2026-10-04/finalists.json",encoding="utf-8"))}
c=sqlite3.connect("state/pipeline.db")
queue=open("docs/VIDEO_QUEUE.md",encoding="utf-8").read()
posted=open("config/posted_videos.json",encoding="utf-8").read()+open("state/outcomes.jsonl",encoding="utf-8").read()
out={}
for rid,m in M.items():
    _,v,a,b=m["top"][0]
    d=c.execute("select docket_date,status,transcribed_at,analyzed_at,title from dockets where video_id=?",(v,)).fetchone()
    cs=c.execute("select case_key,start_s,end_s,defendant,total_score,rank,safety_pass,proceeding_type,guilt_posture from cases where video_id=? and start_s<=? and end_s>=?",(v,b+30,a-30)).fetchall()
    led=[c.execute("select decision,reason from ledger where case_key=?",(k[0],)).fetchall() for k in cs]
    resc=[c.execute("select rubric_version,total_score,eligible,reason from rescores where case_key=? order by scored_at desc limit 2",(k[0],)).fetchall() for k in cs]
    hs=[r for r in H if r["vid"]==v and r["t"]<=b+30 and r["t"]+r["span"]>=a-30]
    o={"vid":v,"t":[a,b],"docket":d,"cases":cs,"ledger":led,"rescores":resc,
       "finder":[{k:r[k] for k in ("t","span","name","used","rival_views","laugh","talks_back","caught_lying","absurd","judge_roast","contempt")}|{"pool":f"{v}:{r['t']}" in P,"final":f"{v}:{r['t']}" in F} for r in hs],
       "in_queue":v in queue,"posted_vid":v in posted}
    out[rid]=o; print(rid,json.dumps(o,default=str)[:1400]);print()
json.dump(out,open("data/fb_saved_2026-10-05/diag.json","w"),indent=1,default=str)
