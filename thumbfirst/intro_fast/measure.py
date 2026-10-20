"""Measure an opening: per-part integrated loudness, silences, and momentary loudness around the joins.

usage: python measure.py FILE '{"cold":[0,8.02],...}' [joins comma list]
"""
import json
import re
import subprocess
import sys

f = sys.argv[1]
parts = json.loads(sys.argv[2])
joins = [float(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else []


def lufs(a, b):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", str(a), "-to", str(b), "-i", f, "-vn", "-af",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    tail = r.stderr[r.stderr.rfind("Summary"):]
    i = re.search(r"I:\s*(-?[\d.]+|-inf)", tail)
    p = re.search(r"Peak:\s*(-?[\d.]+|-inf)", tail)
    return float(i.group(1)), float(p.group(1))


out = {"file": f, "parts": {}}
for k, (a, b) in parts.items():
    i, p = lufs(a, b)
    out["parts"][k] = {"span": [a, b], "I": i, "peak": p}

# momentary loudness (400 ms window) every 100 ms over the whole file
r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", f, "-vn", "-af", "ebur128", "-f", "null", "-"],
                   capture_output=True, text=True, errors="replace")
mom = [(float(t), float(m)) for t, m in re.findall(r"t:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+)", r.stderr)]
out["joins"] = {}
for j in joins:
    out["joins"][str(j)] = [(round(t, 1), m) for t, m in mom if j - 1.0 <= t <= j + 1.5 and abs((t * 10) % 5) < 1e-6
                            or j - 1.0 <= t <= j + 1.5 and round(t * 10) % 5 == 0]
# silences under -40 dB for 0.25 s or more
r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", f, "-vn", "-af", "silencedetect=n=-40dB:d=0.25", "-f",
                    "null", "-"], capture_output=True, text=True, errors="replace")
st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
out["silences"] = [(round(a, 2), round(b, 2), round(b - a, 2)) for a, b in zip(st, en)]
i, p = lufs(0, 9999)
out["whole"] = {"I": i, "peak": p}
print(json.dumps(out, indent=1))
