"""Extra composite and title features (same sign-test method as analyze.py)."""
import csv, os, re, math
HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, 'data.csv'), encoding='utf-8')))
for r in rows:
    r['faces'] = int(r['faces']); r['luminance'] = float(r['luminance'])
IRONY = re.compile(r"\b(realiz|has no idea|thinks|doesn.t know|didn.t know|discover|secret|finally|caught|backfire|instantly|regret|exposed|walk free|lying|accident)", re.I)
F = {
    'subject (suspect/civilian) face readable': lambda r: r['faces'] >= 1 and r['who'] in ('suspect', 'other'),
    'dark thumbnail (luminance<95)': lambda r: r['luminance'] < 95,
    'title: irony/reveal word': lambda r: bool(IRONY.search(r['title'])),
    'title: has a number': lambda r: bool(re.search(r'\d', r['title'])),
    'title: ALL-CAPS word': lambda r: bool(re.search(r'\b[A-Z]{4,}\b', r['title'].replace('Court Cam', ''))),
    'title: names a specific person-type first (Woman/Man/Mom/Teen/Killer..)': lambda r: bool(re.match(r"(\d+[- ]Year[- ]Old|Woman|Man|Mom|Mother|Wife|Husband|Teen|Cocky|Killer|Dad|Grandma|Grandpa|Teacher|Evil|Rich|Arrogant|She|He|Officer|Cop|Judge|Son|Girlfriend|Dumbest|Florida|Drunk|Murderer|They|Her|This)", r['title'])),
    'title > 60 chars': lambda r: len(r['title']) > 60,
}
W = [r for r in rows if r['group'] == 'winner']; L = [r for r in rows if r['group'] == 'loser']
chs = list(dict.fromkeys(r['channel'] for r in rows))
def sign_p(k, n):
    if n == 0: return 1.0
    m = min(k, n - k); return min(1.0, 2 * sum(math.comb(n, i) for i in range(m + 1)) / 2 ** n)
for name, f in F.items():
    wk = sum(map(f, W)); lk = sum(map(f, L)); up = dn = 0; det = []
    for ch in chs:
        cw = [r for r in W if r['channel'] == ch]; cl = [r for r in L if r['channel'] == ch]
        a = sum(map(f, cw)) / len(cw); b = sum(map(f, cl)) / len(cl)
        up += a > b; dn += a < b
        if a != b: det.append(f"{ch[:12]} {sum(map(f,cw))}/{len(cw)} v {sum(map(f,cl))}/{len(cl)}")
    print(f"{name}: W {wk}/{len(W)} L {lk}/{len(L)} ch W>L {up} W<L {dn} p={sign_p(up, up+dn):.3f}\n   " + '; '.join(det))
print('per-channel luminance W vs L:')
for ch in chs:
    a = [r['luminance'] for r in W if r['channel'] == ch]; b = [r['luminance'] for r in L if r['channel'] == ch]
    print(f"  {ch[:20]:20s} {sum(a)/len(a):6.1f} {sum(b)/len(b):6.1f}")
