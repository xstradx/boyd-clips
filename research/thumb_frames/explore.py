"""Try a Boyd scorer over a scan: where do reference times rank, what is the top."""
import json, sys
import numpy as np

sys.path.insert(0, "tools")
import expression as E

rows = [r for r in json.load(open(sys.argv[1])) if r["boyd"]]
marks = [float(x) for x in sys.argv[2:]]
fn = getattr(E, "boyd_look")
scores = []
for i, r in enumerate(rows):
    scores.append(fn(r["boyd"]))
s = np.array(scores)
print(f"{len(rows)} faces, >0: {(s > 0).sum()}, p50 {np.percentile(s,50):.4f} p90 {np.percentile(s,90):.4f} max {s.max():.4f}")
for m in marks:
    i = min(range(len(rows)), key=lambda i: abs(rows[i]["t"] - m))
    rank = int((s > s[i]).sum()) + 1
    print(f"t{rows[i]['t']}: {s[i]:.4f} rank {rank}/{len(rows)} (top {100*rank/len(rows):.1f}%)")
order = np.argsort(-s)[:12]
for i in order:
    sh = rows[i]["boyd"]
    print(f"  t{rows[i]['t']:.1f} {s[i]:.4f} gap {sh.get('_lipGap',0):.3f} press {(sh.get('mouthPressLeft',0)+sh.get('mouthPressRight',0))/2:.3f} "
          f"browDn {(sh.get('browDownLeft',0)+sh.get('browDownRight',0))/2:.3f} innerUp {sh.get('browInnerUp',0):.3f} "
          f"blinkMax {max(sh.get('eyeBlinkLeft',0),sh.get('eyeBlinkRight',0)):.3f} outL {sh.get('eyeLookOutLeft',0):.3f} outR {sh.get('eyeLookOutRight',0):.3f}")
