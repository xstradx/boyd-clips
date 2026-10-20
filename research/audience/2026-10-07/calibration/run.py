"""Can a model predict our real Shorts swipe rate from the opening words alone?
Blind test against YouTube Studio 'stayed to watch' (2026-10-07)."""
import json, random, subprocess, sys, itertools
from scipy.stats import spearmanr
bank = [b for b in json.load(open('../hook_bank.json', encoding='utf-8')) if b['format'] == 'boyd']
SYS = """You judge YouTube Shorts openings from Judge Boyd's courtroom (Texas). A viewer in the Shorts feed
hears the first ~3.5 seconds and decides to stay or swipe. For each opening you get the words spoken in
the first 3.5 s and in the next ~5 s (auto-transcribed; may be imperfect). Predict the share of feed
viewers who STAYED (did not swipe away). This channel's Shorts range roughly 40-82%, median ~71%.
Return ONLY JSON: {"predictions":[{"key":"A","stayed_pct":71.0,"why":"<12 words"}...]}"""
def ask(items, examples=None, model='opus'):
    lines = []
    if examples:
        lines.append('REAL RESULTS from this channel (opening -> stayed %), for calibration:')
        for e in examples:
            lines.append(f'- "{e["opening_3s"]}" / next: "{e["next_beat_3_9s"][:120]}" -> {e["stayed_pct"]}%')
        lines.append('')
    lines.append('PREDICT these:')
    for k, b in items:
        lines.append(f'{k}: first 3.5 s: "{b["opening_3s"]}" | next: "{b["next_beat_3_9s"][:160]}"')
    out = subprocess.run(['claude', '-p', '--model', model, '--system-prompt', SYS, '--output-format', 'text'],
                         input='\n'.join(lines), capture_output=True, text=True, encoding='utf-8', timeout=600).stdout
    s = out[out.find('{'): out.rfind('}') + 1]
    return {p['key']: p['stayed_pct'] for p in json.loads(s)['predictions']}
def score(pred, items):
    xs = [pred[k] for k, b in items]; ys = [b['stayed_pct'] for k, b in items]
    rho = spearmanr(xs, ys).correlation
    pairs = [(i, j) for i, j in itertools.combinations(range(len(items)), 2) if abs(ys[i] - ys[j]) >= 5]
    acc = sum((xs[i] - xs[j]) * (ys[i] - ys[j]) > 0 for i, j in pairs) / len(pairs)
    return round(rho, 3), round(acc, 3), len(pairs)
mode = sys.argv[1]; model = sys.argv[2] if len(sys.argv) > 2 else 'opus'
res = {}
if mode == 'zero':
    for seed in (1, 2):
        b = bank[:]; random.Random(seed).shuffle(b)
        items = [(f'K{i}', x) for i, x in enumerate(b)]
        p = ask(items, model=model); res[f'zero_seed{seed}'] = score(p, items)
else:
    b = bank[:]; random.Random(7).shuffle(b)
    folds = [b[0::2], b[1::2]]; allp = {}; allitems = []
    for f in (0, 1):
        train, test = folds[1 - f], folds[f]
        items = [(f'F{f}_{i}', x) for i, x in enumerate(test)]
        allp.update(ask(items, examples=train, model=model)); allitems += items
    res['fewshot_2fold'] = score(allp, allitems)
print(mode, model, json.dumps(res))
