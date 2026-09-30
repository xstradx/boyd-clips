"""Which way of making the TTT narration sounds most human, reliably? (research, 2026-09-30)

Two scripts x {whole paragraph, 2-3 sentence chunks} x three setting levels x 3 takes, every take measured with
voice_metrics.measure. The target is the reference narration Nathan pointed at (https://youtu.be/KhQTKG3Xtbs,
74-218 s, 8 windows): phrase-to-phrase pitch movement ~2 st (0.9-4.3), rate variation 0.09-0.41, ~3.1 words/s.

  python research/voice/voice_matrix.py
"""
import json
import os
import sys
from pathlib import Path

import librosa
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import house_voice as hv  # noqa: E402
from voice_metrics import measure  # noqa: E402  (tools/voice_metrics.py)

OUT = Path("D:/Boyd Clips/voice_design/matrix")
OUT.mkdir(parents=True, exist_ok=True)
VOICE = "I2Bmtfv6Pn2HPGzJkVTz"
KEY = open(os.path.expanduser("~/.claude/secrets/elevenlabs_api_key")).read().strip()
SCRIPTS = {
    "car": "This kid is eighteen, and he just pleaded guilty to two felonies... both over cars. The State wants ten years "
           "of probation. His lawyer wants seven. And if he blows it? He's looking at up to TEN years in prison. So what "
           "does Judge Boyd do with him? Wait till you hear why he left school.",
    "nurse": "She came in to take a plea deal. Probation, and an eight hundred dollar fine, for less than a gram. Sounds "
             "simple, right? Except it's a state jail felony, with up to two years on the table... and Judge Boyd "
             "doesn't HAVE to accept the deal.",
}
SETTINGS = {
    "video": {"stability": 0.35, "similarity_boost": 0.7, "style": 0.5, "use_speaker_boost": True, "speed": 1.08},
    "middle": {"stability": 0.45, "similarity_boost": 0.75, "style": 0.3, "use_speaker_boost": True, "speed": 1.1},
    "loose": {"stability": 0.28, "similarity_boost": 0.7, "style": 0.65, "use_speaker_boost": True, "speed": 1.1},
}


def tts(text, prev, nxt, st):
    import urllib.request
    body = {"text": text, "model_id": hv.MODEL, "voice_settings": st, "previous_text": prev or None, "next_text": nxt or None}
    req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_192",
                                 data=json.dumps(body).encode(), headers={"xi-api-key": KEY, "Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=180).read()


def chunks(script):
    s = hv.sentences(script)
    size = 3 if len(s) > 4 else 2
    return [" ".join(s[i:i + size]) for i in range(0, len(s), size)]


rows = []
done = {json.loads(l)["name"] for l in open(OUT / "results.jsonl")} if (OUT / "results.jsonl").exists() else set()
for sname, script in SCRIPTS.items():
    for stname, st in SETTINGS.items():
        for method in ("whole", "chunks"):
            for k in range(3):
                name = f"{sname}_{stname}_{method}_{k}"
                if name in done:
                    continue
                if method == "whole":
                    p = OUT / f"{name}.mp3"
                    p.write_bytes(tts(script, "", "", st))
                    y = hv._trim(hv._decode(p))
                else:
                    cs, parts = chunks(script), []
                    for i, c in enumerate(cs):
                        p = OUT / f"{name}_c{i}.mp3"
                        p.write_bytes(tts(c, " ".join(cs[:i])[-300:], " ".join(cs[i + 1:])[:300], st))
                        parts.append(hv._tighten(hv._trim(hv._decode(p))))
                        if i < len(cs) - 1:
                            parts.append(np.zeros(int(hv.SR * 0.22), np.float32))
                    y = np.concatenate(parts)
                y16 = librosa.resample(y, orig_sr=hv.SR, target_sr=16000)
                m = measure(y16, str(OUT / "_m.wav"))
                row = {"name": name, "script": sname, "settings": stname, "method": method, **m}
                print(json.dumps(row), flush=True)
                with open(OUT / "results.jsonl", "a") as fh:
                    fh.write(json.dumps(row) + "\n")
