"""Tone pass: a shortlist of moments to read and watch, with who said them (no model vision, local only).

Nathan 2026-10-21: "captions miss TONE". Per second of a hearing section this measures
  loudness (RMS dBFS), pitch (f0, YIN), speech rate (transcript words/s) against Boyd's own
  baseline in the section, dramatic pauses (silence >= 1.0 s before a word), gallery
  reactions (loud non-speech bursts with no transcribed word: laughs/gasps/murmurs, a heuristic),
  and attributes each second to Boyd with the repo's ECAPA voice check (diarize.voice_windows).

Ranking since 2026-10-25 (research/TONE_PASS_CALIBRATION_2026-10-25.md): on 18 known hits the
old score (punch words x loudness/pitch spike) found the money line in its top 5 only 3 times,
about chance. Boyd's money lines are ordinary in volume and pitch; what marks them is her words
aimed at the person ("why are you...", "let me tell you...", "you only...") and the stakes (mom,
kids, job, prison). The score is now words only, with docket, plea and oath reading muted: top 5
for 10 of 18, first for 2. It is a shortlist to read and watch, not a picker. The audio columns
stay for who said it (each peak's "who") and for edit timing (tools/tone_edit.py reads "delivery").

    python tools/tone_pass.py SRC.mp4 --t0 1620 --words work/ID/ID.transcript.json \
        --region 1630 2180 --out tone.json [--top 12]
"""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# Words aimed at the person, and the stakes.
YOU = re.compile(r"\b(you|your|you're|yourself)\b", re.I)
POINT = re.compile(r"\b(why (are|would|did|do) you|let me (just )?tell you|you know what|"
                   r"do you (like|want|think|understand why)|you only|you're going to|you are going to|"
                   r"i'm not|i don't (think|believe|care)|that's not|look at|are you serious|nobody|never|"
                   r"prison|custody|jail|years|handcuffs|mom|mother|baby|child|kids|job)\b", re.I)
# Docket, plea and oath reading: loud and full of "you", never the moment.
PROC = re.compile(r"(court is calling|state (of texas )?v(ersus|s)|\bcr\s?0?\d|cause numbers?|cost numbers|"
                  r"20\d\d\s*c[rc]|c[rc]\s*0*\d{3,}|is calling|plea bargain|range of punishment|"
                  r"right to (a )?jury|cross.examine|how do you plead|enter(ed)? a plea|plea of guilty|"
                  r"no contest|admonish|waive|any applications|credit for (any )?time|court costs?|"
                  r"under (section|article)|deferred adjudication|community supervision for|"
                  r"is there any legal reason|pass the witness|no objection|may proceed|"
                  r"do you understand (the|what you're) charge|do you (solemnly )?swear|"
                  r"raise your right hand|so help you god|the whole truth|lower your (right )?hand|"
                  r"state your (full )?name|"
                  # standard plea admonishments (range, voluntariness, representation, citizenship)
                  r"sentence you (up to|anywhere)|anywhere from \d+ to \d+ years|\$?10,000 fine|threatened you|coerced|"
                  r"promised? you anything|satisfied with the way|not a (us|u\.s\.) citizen|true bill|"
                  r"rational as well as a factual|does not (have to )?follow (your|the) plea|enter (the|this|a) plea|"
                  r"provide you with any defenses)", re.I)


def shortlist_score(text):
    """Per-second score from the words alone. text[i] = transcript text of second i.
    Each second looks at +/-2 s of words; a window with docket/plea/oath reading keeps 15%."""
    n = len(text); s = np.zeros(n)
    for i in range(n):
        w = " ".join(text[max(0, i - 2):i + 3])
        s[i] = 0.4 * min(len(YOU.findall(w)), 6) + min(len(POINT.findall(w)), 4)
        if PROC.search(w): s[i] *= 0.15
    return np.convolve(s, np.ones(3) / 3, "same")


def pick_peaks(secs, score, top, gap=6):
    """Indices of the best-scoring seconds, at least `gap` s apart; zero-score seconds never count."""
    out = []
    for i in np.argsort(-score, kind="stable"):
        if score[i] <= 0 or len(out) >= top: break
        if all(abs(secs[i] - secs[j]) >= gap for j in out): out.append(i)
    return out


def who_said(boyd_vals):
    """ECAPA label over a peak's seconds: 1 = Boyd's voice, 0 = the other voice, 0.5 = unclear."""
    v = np.asarray(boyd_vals, float); v = v[~np.isnan(v)]
    if not len(v): return None
    m = float(v.mean())
    return "Boyd" if m >= 0.75 else ("not Boyd" if m <= 0.25 else "mixed/unclear")


def rz(v):
    v = np.asarray(v, float); m = np.nanmedian(v); s = np.nanmedian(np.abs(v - m)) * 1.4826
    if s < 1e-3: s = float(np.nanstd(v))
    s += 1e-3
    return (v - m) / s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("--t0", type=float, required=True)
    ap.add_argument("--words", required=True); ap.add_argument("--region", type=float, nargs=2, required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--top", type=int, default=12)
    a = ap.parse_args()
    import librosa
    from boydclips import diarize as dz
    r0, r1 = a.region; sr = 16000
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{r0 - a.t0:.3f}", "-t", f"{r1 - r0:.3f}", "-i", a.src,
                          "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True).stdout
    y = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
    n = int(len(y) // sr)
    secs = np.arange(n) + r0
    rms = np.array([20 * np.log10(np.sqrt(np.mean(y[i*sr:(i+1)*sr] ** 2)) + 1e-6) for i in range(n)])
    f0 = librosa.yin(y, fmin=80, fmax=400, sr=sr, frame_length=1024, hop_length=320)
    fps = sr / 320
    words = [w for w in json.load(open(a.words, encoding="utf8"))["words"] if r0 <= w["t"] < r1]
    wt = np.array([w["t"] for w in words])
    rate = np.array([((wt >= s) & (wt < s + 1)).sum() for s in secs], float)
    pause = np.zeros(n)
    for i in range(1, len(wt)):
        g = wt[i] - wt[i - 1]
        if g >= 1.0:
            k = int(wt[i] - r0)
            if 0 <= k < n: pause[k] = g
    # ECAPA Boyd attribution
    X_t, X = dz._ecapa_windows(Path(a.src), a.t0, (r0, r1))
    ref = dz.load_voice_reference()
    boyd = np.full(n, np.nan)
    if ref is not None and len(X_t):
        labels, _ = dz.voice_windows(X, ref)
        for c, l in zip(X_t, labels):
            k = int(c - r0)
            if 0 <= k < n:
                v = 1.0 if l == dz.BOYD else (0.0 if l == dz.DEFENDANT else 0.5)
                boyd[k] = v if np.isnan(boyd[k]) else (boyd[k] + v) / 2
    f0s = np.full(n, np.nan)
    for i in range(n):
        seg = f0[int(i*fps):int((i+1)*fps)]
        seg = seg[(seg > 85) & (seg < 390)]
        if len(seg) > 5: f0s[i] = np.median(seg)
    bmask = np.nan_to_num(boyd) >= 0.75
    base = lambda v: (np.nanmedian(v[bmask]) if bmask.sum() > 10 else np.nanmedian(v))
    loud_z = rz(rms - base(rms)); pitch_z = rz(np.nan_to_num(f0s - base(f0s))); rate_z = rz(rate - base(rate))
    gallery = (rate == 0) & (loud_z > 2.0)
    delivery = np.clip(loud_z, 0, None) + 0.7 * np.clip(pitch_z, 0, None) + 0.5 * np.abs(rate_z) \
        + np.clip(pause, 0, 4) + 2.0 * gallery
    text = [""] * n
    for w in words:
        k = int(w["t"] - r0)
        if 0 <= k < n: text[k] += w["w"] + " "
    text = [x.strip() for x in text]
    d3 = np.convolve(delivery, np.ones(3) / 3, "same")
    score = shortlist_score([x.lower() for x in text])
    rows = [dict(t=float(secs[i]), rms_db=round(float(rms[i]), 1), f0=None if np.isnan(f0s[i]) else round(float(f0s[i])),
                 words_per_s=int(rate[i]), pause_before_s=round(float(pause[i]), 2), gallery=bool(gallery[i]),
                 boyd=None if np.isnan(boyd[i]) else round(float(boyd[i]), 2),
                 delivery=round(float(d3[i]), 2), score=round(float(score[i]), 2), text=text[i]) for i in range(n)]
    peaks = [dict(t=float(secs[i]), score=round(float(score[i]), 2), who=who_said(boyd[max(0, i-2):i+3]),
                  boyd=rows[i]["boyd"], loud_z=round(float(loud_z[i]), 1), pitch_z=round(float(pitch_z[i]), 1),
                  pause=rows[i]["pause_before_s"], gallery=rows[i]["gallery"],
                  context=" ".join(text[max(0, i-3):i+4]).strip()) for i in pick_peaks(secs, score, a.top)]
    out = dict(src=a.src, region=a.region, boyd_baseline=dict(rms_db=round(float(base(rms)), 1),
               f0=round(float(base(f0s))), words_per_s=round(float(base(rate)), 2), boyd_seconds=int(bmask.sum())),
               note="peaks = words-only shortlist to read and watch (about the top 5), not a picker; "
                    "who = ECAPA voice over +/-2 s; gallery = loud second with no transcribed word (heuristic, not verified by ear)",
               peaks=peaks, seconds=rows)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf8")
    for p in peaks: print(f"{p['t']:.0f}s score {p['score']} who={p['who']} loud_z={p['loud_z']} pitch_z={p['pitch_z']} pause={p['pause']} gallery={p['gallery']} | {p['context'][:150]}")


if __name__ == "__main__":
    main()
