"""Every hearing in the archive with the out-of-the-box entertainment signals."""
import glob, json, os, re, sqlite3, sys, collections
ROOT = r'C:\Users\natha\Projects\boyd-clips'
sys.path.insert(0, ROOT + r'\tools')
import hearing_measure as hm
cfg = hm.load_cfg()
db = sqlite3.connect(ROOT + r'\state\pipeline.db')
dates = dict(db.execute("select video_id, docket_date from dockets"))

# ---- method 3: rival proof (views of rival uploads aligned to a hearing)
rv = {}
for p in glob.glob(ROOT + r'\state\scan\*.txt'):
    ch = os.path.basename(p)[:-4]
    for line in open(p, encoding='utf-8', errors='replace'):
        parts = line.rstrip('\n').split('|')
        if len(parts) >= 4 and parts[1].isdigit():
            rv[parts[2]] = (int(parts[1]), ch, parts[3])
align = json.load(open(ROOT + r'\state\clip_alignment.json'))
rival_hits = collections.defaultdict(list)    # vid -> [(start,end,views,channel,title)]
# Facebook rival pages (tools/fb_rivals.py, 2026-10-05)
_fb = ROOT + r'\state\fb_rival_alignment.json'
if os.path.exists(_fb):
    for _rid, _a in json.load(open(_fb, encoding='utf-8')).items():
        rival_hits[_a['video_id']].append((_a['start_s'], _a['end_s'], int(_a.get('views') or 0),
                                           'fb:' + _a.get('page', ''), _a.get('title', '')))
for cid, a in align.items():
    if cid in rv:
        rival_hits[a['video_id']].append((a['start_s'], a['end_s']) + rv[cid])

# ---- used hearings (anything we already built)
used = collections.defaultdict(list)
for name in os.listdir(ROOT + r'\out\review'):
    m = re.match(r'\d{4}-\d\d-\d\d_([\w-]{11})_(\d+)', name)
    if m:
        used[m.group(1)].append(int(m.group(2)))
for vid, s in db.execute("select video_id, start_s from story_sources"):
    used[vid].append(int(s or 0))

ARCH = {
 'talks_back': r"\b(i don'?t care|that'?s not fair|you can'?t do that|whatever|i'?m not (?:going|gonna)|this is (?:bull|bs|ridiculous)|are you serious)\b",
 'caught_lying': r"\b(that'?s a lie|you(?:'re| are) lying|you lied|then why|that'?s not what you (?:said|told)|which is it|i don'?t believe you)\b",
 'zoom_chaos': r"\b(are you driving|pull over|are you in (?:bed|the car)|turn (?:on|off) your (?:camera|video)|where are you right now|you(?:'re| are) on mute|unmute|are you smoking|put (?:on )?(?:a |your )?shirt|lying in bed)\b",
 'gallery': r"\b(in the gallery|in the audience|sit down|have a seat|remove (?:her|him|them)|bailiff|you need to leave|step outside|outburst)\b",
 'contempt': r"\bcontempt\b",
 'absurd': r"\b(my dog|aliens?|my cat|the devil|god told|vampire|demon|spider monkey|snake|pizza|tiktok|instagram|onlyfans|rapper|rap song|lottery)\b",
 'self_rep': r"\b(represent myself|fire(?:d)? my (?:lawyer|attorney)|sovereign|i do not consent|i don'?t consent)\b",
 'judge_roast': r"\b(be quiet|stop talking|don'?t interrupt|let me finish|i'?m talking|watch your (?:tone|mouth)|lower your voice|did you just|excuse me\?)\b",
 # 2026-10-05: Boyd going off on the person (Nathan's saved rival reels, docs/FB_SAVED_FINDS_2026-10-05.md)
 'lecture': r"\b(why (?:are|were|would|did) you|you only get one|what were you thinking|at your age|you'?re (?:a grown|an adult)|grown (?:man|men|woman|women)|how would you feel|grow up|that'?s on you|nobody (?:made|forced) you|you chose|shame on you|ashamed|get a job|could have (?:killed|died|been killed)|you put (?:your|people|them)|time out|can'?t see things clearly|because of you)\b",
}
ARX = {k: re.compile(v, re.I) for k, v in ARCH.items()}
NAME = re.compile(r"(?:versus|vs\.?|v\.)\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z]\.?)?(?:\s+[A-Z][a-zA-Z'\-]+){1,2})")

def split_long(cut, times, limit=3600, piece=1800):
    """Blocks the cutter could not split (no "court is calling" it recognised) were dropped whole; two of the
    Facebook rival moments sat in such blocks (2026-10-05). Read them in ~30 min pieces instead."""
    for r in cut:
        if r['span_s'] <= limit:
            yield r
            continue
        a = r['a']
        while a < r['b']:
            b = a
            while b < r['b'] and times[b] - times[a] < piece:
                b += 1
            yield {'a': a, 'b': b, 't': times[a], 'span_s': times[min(b, r['b']) - 1] - times[a]}
            a = b


rows = []
for tp in sorted(glob.glob(ROOT + r'\work\*\*.transcript.json')):
    vid = os.path.basename(os.path.dirname(tp))
    try:
        words, times = hm.load_words(tp)
        cut = hm.cut(words, times, cfg)
    except Exception:
        continue
    for r in split_long(cut, times):
        a, b = r['a'], r['b']
        txt = ' '.join(words[a:b])
        t0, span = r['t'], r['span_s']
        if span < 90 or span > 3600:
            continue
        sig = {k: len(x.findall(txt)) for k, x in ARX.items()}
        laugh = len(re.findall(r'\[laughter\]', txt, re.I))
        appl = len(re.findall(r'\[applause\]', txt, re.I))
        cross = txt.count('>>') / max(1, span / 60)          # speaker turns per minute
        rivals = [h for h in rival_hits.get(vid, []) if h[0] < t0 + span and h[1] > t0]
        nm = NAME.search(' '.join(words[a:a + 60]))
        rows.append({'vid': vid, 'date': dates.get(vid, ''), 't': round(t0), 'span': round(span),
                     'name': nm.group(1) if nm else '', 'laugh': laugh, 'applause': appl,
                     'turns_pm': round(cross, 1), **sig,
                     'rival_n': len(rivals), 'rival_views': sum(h[2] for h in rivals),
                     'fb_views': sum(h[2] for h in rivals if str(h[3]).startswith('fb:')),
                     'rival_titles': [h[4][:90] for h in sorted(rivals, key=lambda h: -h[2])[:2]],
                     'used': any(abs(u - t0) < max(300, span) for u in used.get(vid, [])),
                     'open': ' '.join(words[a:a + 40])})
json.dump(rows, open('hearings.json', 'w', encoding='utf-8'), ensure_ascii=False)
print(len(rows), 'hearings', len({r['vid'] for r in rows}), 'streams')
