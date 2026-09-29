"""Percentiles of the Boyd-tile features over a scan, and where given times sit."""
import json, sys
import numpy as np

rows = [r for r in json.load(open(sys.argv[1])) if r["boyd"]]
marks = [float(x) for x in sys.argv[2:]]
g = lambda s, k: float(s.get(k, 0.0))
feats = {
    "jaw": lambda s: g(s, "jawOpen"),
    "lowerDown": lambda s: (g(s, "mouthLowerDownLeft") + g(s, "mouthLowerDownRight")) / 2,
    "upperUp": lambda s: (g(s, "mouthUpperUpLeft") + g(s, "mouthUpperUpRight")) / 2,
    "press": lambda s: (g(s, "mouthPressLeft") + g(s, "mouthPressRight")) / 2,
    "close": lambda s: g(s, "mouthClose"),
    "roll": lambda s: (g(s, "mouthRollLower") + g(s, "mouthRollUpper")) / 2,
    "frown": lambda s: (g(s, "mouthFrownLeft") + g(s, "mouthFrownRight")) / 2,
    "funnel": lambda s: g(s, "mouthFunnel"),
    "shrugL": lambda s: g(s, "mouthShrugLower"),
    "browDown": lambda s: (g(s, "browDownLeft") + g(s, "browDownRight")) / 2,
    "innerUp": lambda s: g(s, "browInnerUp"),
    "squint": lambda s: (g(s, "eyeSquintLeft") + g(s, "eyeSquintRight")) / 2,
    "blinkMin": lambda s: min(g(s, "eyeBlinkLeft"), g(s, "eyeBlinkRight")),
    "blinkMax": lambda s: max(g(s, "eyeBlinkLeft"), g(s, "eyeBlinkRight")),
    "lookSide": lambda s: max(g(s, "eyeLookOutLeft"), g(s, "eyeLookOutRight")),
    "lookDown": lambda s: (g(s, "eyeLookDownLeft") + g(s, "eyeLookDownRight")) / 2,
    "lookUp": lambda s: (g(s, "eyeLookUpLeft") + g(s, "eyeLookUpRight")) / 2,
    "headDown": lambda s: g(s, "_headDown"),
    "lipGap": lambda s: g(s, "_lipGap"),
    "turned": lambda s: g(s, "_turned"),
}
print(f"{len(rows)} faces")
print("feat       p10    p50    p75    p90    p95    max  | " + "  ".join(f"t{m:g}" for m in marks))
for name, f in feats.items():
    v = np.array([f(r["boyd"]) for r in rows])
    ms = []
    for m in marks:
        r = min(rows, key=lambda r: abs(r["t"] - m))
        x = f(r["boyd"])
        ms.append(f"{x:.3f}(p{int(round((v < x).mean() * 100))})")
    print(f"{name:9s} " + " ".join(f"{np.percentile(v, q):6.3f}" for q in (10, 50, 75, 90, 95)) + f" {v.max():6.3f}  | " + "  ".join(ms))
