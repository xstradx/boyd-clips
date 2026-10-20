"""For each selected Short: heatmap + first 8 s (video) -> words + frames at 0.3/1.5/3 s."""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1'}
sel=json.load(open(sys.argv[1],encoding='utf-8'))
os.makedirs('clips',exist_ok=True); os.makedirs('meta',exist_ok=True); os.makedirs('frames',exist_ok=True)
def one(r):
    v=r['id']
    if not os.path.exists(f'meta/{v}.json'):
        out=subprocess.run(['yt-dlp','-q','--no-warnings','--skip-download','--dump-json',f'https://www.youtube.com/shorts/{v}'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout
        try:
            d=json.loads(out); json.dump({k:d.get(k) for k in ('id','title','channel','view_count','like_count','comment_count','duration','upload_date','heatmap','description')},open(f'meta/{v}.json','w',encoding='utf-8'),ensure_ascii=False)
        except Exception: return v,'meta-fail'
    if not os.path.exists(f'clips/{v}.mp4'):
        subprocess.run(['yt-dlp','-q','--no-warnings','-f','bv*[height<=1280]+ba/b','--merge-output-format','mp4','--download-sections','*0-9','-o',f'clips/{v}.%(ext)s',f'https://www.youtube.com/shorts/{v}'],env=env)
    for t in (0.3,1.5,3.0):
        f=f'frames/{v}_{t:.1f}.jpg'
        if not os.path.exists(f) and os.path.exists(f'clips/{v}.mp4'):
            subprocess.run(['ffmpeg','-v','error','-ss',str(t),'-i',f'clips/{v}.mp4','-frames:v','1','-vf','scale=360:-2','-q:v','4',f])
    return v,'ok'
with ThreadPoolExecutor(6) as ex:
    for v,s in ex.map(one,sel): print(v,s,flush=True)
