"""Methods 4+5 on finalists: real audio (loudness spikes) and faces/layout (contact sheet -> Codex vision)."""
import json, os, re, subprocess, sys
ROOT = r'C:\Users\natha\Projects\boyd-clips'
sys.path.insert(0, ROOT + r'\src')
from boydclips.llm import CodexCliBackend
fin = json.load(open('finalists.json', encoding='utf-8'))
LOCAL_ONLY = 'local' in sys.argv
import time
if 'wait' in sys.argv:
    for _ in range(10):
        r = subprocess.run(['yt-dlp', '--skip-download', '--print', 'id', '--', 'QfKjHJ1A4KM'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if 'confirm you' not in r.stderr: break
        time.sleep(1800)
    else:
        raise SystemExit('still blocked')
os.makedirs('av', exist_ok=True)
def dl(vid, t, span):
    out = f'av/{vid}_{t}.mp4'
    local = {'H_hXwF2dl7E': r'D:\Boyd Clips\Manual Video Library\_library\sources\H_hXwF2dl7E.mkv',
             'mvGmUbuS0sU': r'D:\Boyd Clips\Manual Video Library\_library\sources\mvGmUbuS0sU.mkv'}
    if not os.path.exists(out) and vid in local:
        subprocess.run(['ffmpeg', '-nostdin', '-y', '-ss', str(t), '-t', str(span), '-i', local[vid], '-vf', 'scale=-2:480',
                        '-c:v', 'libx264', '-preset', 'veryfast', '-c:a', 'aac', out], capture_output=True)
    if not os.path.exists(out):
        if LOCAL_ONLY: return None
        r = subprocess.run(['yt-dlp', '-f', 'bv*[height<=480]+ba/b[height<=480]', '--download-sections',
                            f'*{t}-{t+span}', '-o', out, '--', vid], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=1200)
        if 'confirm you' in r.stderr: raise SystemExit('BOT CHECK - stopped')
        time.sleep(20)
    return out if os.path.exists(out) else None
def loud(path):
    r = subprocess.run(['ffmpeg', '-nostdin', '-i', path, '-vn', '-af',
                        'aresample=8000,asetnsamples=4000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-',
                        '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    vals = [float(x) for x in re.findall(r'RMS_level=(-?[\d.]+)', r.stdout) if x not in ('-inf',)]
    M = [(i * 0.5, v) for i, v in enumerate(vals) if v > -70]
    if not M: return {}
    ms = sorted(m for _, m in M); med = ms[len(ms) // 2]
    spikes, last = [], -99
    for t, m in M:
        if m > med + 12 and t - last > 4: spikes.append(round(t)); last = t
    return {'median_db': round(med, 1), 'spikes': len(spikes), 'spike_times': spikes[:12]}
def sheet(path, key, span):
    out = f'av/{key}_sheet.jpg'
    if not os.path.exists(out):
        n = 16; step = max(1, span / n)
        subprocess.run(['ffmpeg', '-nostdin', '-y', '-i', path, '-vf', f'fps=1/{step:.2f},scale=480:-1,tile=4x4',
                        '-frames:v', '1', out], capture_output=True)
    return out
SCHEMA = {"type": "object", "properties": {
    "layout": {"type": "string"}, "people_visible": {"type": "integer"}, "defendant_face_clear": {"type": "boolean"},
    "visible_reactions": {"type": "string"}, "visual_score": {"type": "integer"}},
    "additionalProperties": False, "required": ["layout", "people_visible", "defendant_face_clear", "visible_reactions", "visual_score"]}
SYS = ("You see a 4x4 contact sheet sampled evenly across one court hearing (Zoom/livestream of a Texas courtroom). "
       "Describe the layout (e.g. 'judge tile + single defendant tile', 'gallery of many tiles', 'wide courtroom shot', 'shared screen'), "
       "count people visible in a typical frame, say whether the defendant's face is clearly visible, list any visible reactions "
       "(smirk, crying, eye-roll, walking off, outburst, odd setting like a car or bed, clothing, props), and score 1-10 how visually "
       "entertaining the footage itself is. Be literal; do not invent.")
res = json.load(open('av.json', encoding='utf-8')) if os.path.exists('av.json') else {}
for f in fin:
    key = f"{f['vid']}_{f['t']}"
    if key in res and 'error' not in res[key] and 'spikes' in res[key]: continue
    try:
        p = dl(f['vid'], f['t'], f['span'])
        if not p:
            if not LOCAL_ONLY: res[key] = {'error': 'download failed'}
            continue
        a = loud(p); s = sheet(p, key, f['span'])
        be = CodexCliBackend(model='gpt-6.1-sol', effort='medium', timeout_s=600, attempts=1, provider=None)
        v = be.complete(SYS, 'Contact sheet attached.', SCHEMA, label=key, images=[s])
        res[key] = {**a, **v, 'sheet': s}
    except SystemExit: raise
    except Exception as e:
        res[key] = {'error': str(e)[:300]}
    json.dump(res, open('av.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done')
