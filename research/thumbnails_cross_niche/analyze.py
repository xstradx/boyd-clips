"""Find view outliers/flops from flat yt-dlp metadata files meta_<niche>__<channel>.tsv
(id, view_count, title; newest first). Each video is compared with the median of its 30 nearest
uploads (rolling window), so old videos are not favoured just for being old. Skips the 5 newest.
Outlier = ratio >= 3 (if a niche has < 5, ratio >= 2 is used and marked). Flop = lowest ratios <= 0.4."""
import glob, statistics, json, collections, sys
sys.stdout.reconfigure(encoding="utf-8")
picks = collections.defaultdict(lambda: {"out": [], "flop": []})
for f in sorted(glob.glob("meta_*.tsv")):
    niche, ch = f[5:-4].split("__")
    rows = []
    for line in open(f, encoding="utf-8", errors="replace"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 3 and p[1].isdigit(): rows.append((p[0], int(p[1]), p[2]))
    rows = rows[5:]
    if len(rows) < 40: continue
    n3 = 0
    for i, (vid, v, t) in enumerate(rows):
        lo = max(0, min(i - 15, len(rows) - 31))
        win = [r[1] for j, r in enumerate(rows[lo:lo + 31]) if lo + j != i]
        r = v / statistics.median(win)
        rec = {"id": vid, "ch": ch, "views": v, "ratio": round(r, 2), "title": t}
        picks[niche]["out"].append(rec); n3 += r >= 3
        if r <= 0.4: picks[niche]["flop"].append(rec)
    print(f"{niche:13} {ch:16} n={len(rows)} median={statistics.median(r[1] for r in rows):>12,.0f} >=3x: {n3}")
sel = {}
for n, d in picks.items():
    out = sorted(d["out"], key=lambda x: -x["ratio"])
    thr = 3 if sum(o["ratio"] >= 3 for o in out) >= 5 else 2
    by = collections.defaultdict(list)
    for o in out:
        if o["ratio"] >= thr: by[o["ch"]].append(o)
    rr = []
    while len(rr) < 5 and any(by.values()):
        for c in list(by):
            if by[c] and len(rr) < 5: rr.append(by[c].pop(0))
    fl = sorted(d["flop"], key=lambda x: x["ratio"])[:3]
    sel[n] = {"threshold": thr, "outliers": rr, "flops": fl}
json.dump(sel, open("selection.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for n, d in sel.items():
    print(f"\n## {n} (outlier threshold {d['threshold']}x)")
    for k in ("outliers", "flops"):
        for o in d[k]: print(f"  {k[:4]} {o['ratio']:>6}x {o['views']:>11,} {o['ch'][:12]:12} {o['title'][:85]}  [{o['id']}]")
