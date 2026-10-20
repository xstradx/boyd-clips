import json, os, sys
from concurrent.futures import ThreadPoolExecutor
ROOT = r'C:\Users\natha\Projects\boyd-clips'
sys.path.insert(0, ROOT + r'\src')
from boydclips.llm import ClaudeCliBackend, CodexCliBackend
which = sys.argv[1] if len(sys.argv) > 1 else 'claude'
pool = json.load(open(sys.argv[2] if len(sys.argv) > 2 else 'pool.json', encoding='utf-8'))
out_dir = f'share_{which}'
os.makedirs(out_dir, exist_ok=True)
SYSTEM = """You are a regular person who watches courtroom videos on YouTube for fun (Court Cam, Law&Crime, Judge Boyd clips).
You will read the raw auto-caption transcript of ONE stretch of a livestreamed Texas criminal court docket (Judge Stephanie Boyd, 187th District Court, San Antonio). Captions have no speaker names; ">>" marks a speaker change. The stretch may contain more than one case.

Decide honestly: after watching this, would you text a friend about it? Most hearings are routine paperwork - pleas, resets, probation conditions read aloud, a defendant saying "yes ma'am". Those are NOT shareable even if the sentence is harsh. Shareable means something a person would retell: an absurd excuse, a defendant talking back or lying and getting caught, a judge line that lands, a chaotic Zoom appearance, a family outburst, a genuinely funny exchange, a jaw-dropping turn, a strong emotional moment.

Return:
- share_text: the actual text message you would send a friend, in your own casual voice, about the single best case in this stretch. Empty string if you would not send one.
- score: 1-10, how hard you would push the friend to watch (1-4 = would not share, 5-6 = maybe, 7-8 = would definitely send, 9-10 = would send to everyone).
- case_opening: the first ~12 words of the transcript where the best case begins (verbatim from the transcript), so it can be located.
- best_quote: the single best line, verbatim from the transcript.
- archetype: short label (e.g. talks back, caught lying, absurd excuse, zoom chaos, family outburst, judge roast, emotional, shocking turn, routine).
- story: one sentence of what happens in that case, start to finish.
- weakness: the main reason it might bore a stranger (one sentence).
Be stingy: if it is routine, say so and score low."""
SCHEMA = {"type": "object", "properties": {
    "share_text": {"type": "string"}, "score": {"type": "integer"}, "case_opening": {"type": "string"},
    "best_quote": {"type": "string"}, "archetype": {"type": "string"}, "story": {"type": "string"},
    "weakness": {"type": "string"}},
    "additionalProperties": False, "required": ["share_text", "score", "case_opening", "best_quote", "archetype", "story", "weakness"]}
def text_of(p):
    d = json.load(open(rf"{ROOT}\work\{p['vid']}\{p['vid']}.transcript.json", encoding='utf-8'))
    w = [x['w'] for x in d['words'] if p['t'] - 5 <= x['t'] <= p['t'] + p['span']]
    return ' '.join(w[:5200])
def one(p):
    k = f"{p['vid']}_{p['t']}"
    path = f'{out_dir}/{k}.json'
    if os.path.exists(path): return
    try:
        be = (ClaudeCliBackend(model='claude-sonnet-5-5', timeout_s=600, attempts=2) if which == 'claude'
              else CodexCliBackend(model='gpt-6.1-sol', effort='medium', timeout_s=900, attempts=1, provider=None))
        res = be.complete(SYSTEM, "TRANSCRIPT:\n" + text_of(p), SCHEMA, label=k)
    except Exception as e:
        res = {'error': str(e)[:300]}
    json.dump(res, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
with ThreadPoolExecutor(6 if which == 'claude' else 4) as ex: list(ex.map(one, pool))
print('done')
