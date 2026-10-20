"""LAB: the opening-flow diagnosis measurements (intro_flow/DIAGNOSIS.md), run the same way on BEFORE and AFTER.

Method (as in the diagnosis): RMS per 50 ms in dBFS, digital silence = a 50 ms window below -60 dBFS; loudness =
ffmpeg ebur128 momentary (400 ms, read every 100 ms); motion on 192x108 grey frames at 30 fps (still = mean abs
frame difference < 0.3; judder = a difference > 1.5x both neighbours while both neighbours are > 0.3, away from scene
cuts); words from faster-whisper large-v3 on the finished audio. Part boundaries are given per file (sting by audio
cross-correlation, checked against the build's own record).

  python thumbfirst/intro_lab/measure_opening.py
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np

OUT = Path(r"D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow")
STING = r"D:/Boyd Clips/boyd-brand/sting_topple.mp4"
SR = 48000
T_END = 42.0


def pcm(path, t=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-t", str(t)] if t else []) + ["-i", str(path), "-ac", "1", "-ar",
                                                                              str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).copy()


def find_sting(x, s):
    d = 6
    xs = x[: len(x) // d * d].reshape(-1, d).mean(1)
    ss = s[: len(s) // d * d].reshape(-1, d).mean(1)
    n = 1 << int(np.ceil(np.log2(len(xs) + len(ss))))
    cc = np.fft.irfft(np.fft.rfft(xs, n) * np.conj(np.fft.rfft(ss, n)), n)[: len(xs) - len(ss)]
    e = np.sqrt(np.convolve(xs ** 2, np.ones(len(ss)), "valid")[: len(cc)]) * np.sqrt((ss ** 2).sum()) + 1e-9
    r = cc / e
    k = int(np.argmax(r))
    return k * d / SR, float(r[k])


def db50(x):
    hop = int(SR * 0.05)
    return np.array([20 * np.log10(np.sqrt(np.mean(x[i:i + hop] ** 2)) + 1e-9) for i in range(0, len(x) - hop, hop)])


def ebur(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-t", str(T_END), "-i", str(path), "-vn", "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    rows = re.findall(r"t:\s*([\d.]+)\s+TARGET:[^M]*M:\s*(-?inf|-?[\d.]+)", r.stderr)
    return np.array([(float(a), max(-120.0, float(m))) for a, m in rows])


def motion(path):
    w, h = 192, 108
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-t", str(T_END), "-i", str(path), "-vf",
                          f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    return np.r_[0, np.abs(np.diff(fr, axis=0)).mean((1, 2))]


_M = None


def words(x):
    global _M
    from faster_whisper import WhisperModel
    if _M is None:
        _M = WhisperModel("large-v3", device="cuda", compute_type="float16")
    x16 = x[: len(x) // 3 * 3].reshape(-1, 3).mean(1).astype(np.float32)
    segs, _ = _M.transcribe(x16, word_timestamps=True, language="en", vad_filter=False, beam_size=5,
                            condition_on_previous_text=False)
    return [[w.word.strip(), round(float(w.start), 2), round(float(w.end), 2)] for s in segs for w in s.words if w.word.strip()]


def runs_below(d, thr):
    best, cur = 0, 0
    for v in d:
        cur = cur + 1 if v < thr else 0
        best = max(best, cur)
    return best


def judder(d, a, b, cuts):
    out = []
    for i in range(int(a * 30) + 1, int(b * 30) - 1):
        if any(abs(i - c) <= 2 for c in cuts):
            continue
        if min(d[i - 1], d[i + 1]) > 0.3 and d[i] > 1.5 * d[i - 1] and d[i] > 1.5 * d[i + 1]:
            out.append(round(i / 30, 2))
    return out


def measure(name, path, parts, narr_first, narr_last_end, cold_last_end, body_first, card, n_narr_words, moves):
    x = pcm(path, T_END)
    lv = db50(x)
    sting_at, corr = find_sting(x[: SR * 25], pcm(STING))
    eb = ebur(path)
    d = motion(path)
    i0, i1 = parts["intro"]
    cuts = [i for i in range(int(i0 * 30), int(i1 * 30)) if d[i] > 12]

    def sil(a, b):
        return round(0.05 * int(np.sum(lv[int(a / 0.05):int(b / 0.05)] < -60)), 2)

    def m(a, b):
        sel = eb[(eb[:, 0] > a + 0.4) & (eb[:, 0] <= b)]
        return sel[:, 1]
    cold_m = m(*parts["cold_open"])
    sting_m = m(*parts["sting"])
    narr_m = m(narr_first, narr_last_end)
    body_m = m(parts["body"][0], parts["body"][0] + 10)
    intro_m = m(i0, i1)
    gap_a, gap_b = narr_last_end + 0.05, body_first - 0.05
    seg = x[int(gap_a * SR):int(gap_b * SR)]
    still = d[int(i0 * 30):int(i1 * 30)] < 0.3
    rec = {
        "name": name, "file": str(path), "sting_at_xcorr": round(sting_at, 3), "sting_corr": round(corr, 3),
        "parts": parts,
        "first_10ms_dbfs": round(float(20 * np.log10(np.sqrt(np.mean(x[:480] ** 2)) + 1e-9)), 1),
        "hook_to_voice_s": round(narr_first - cold_last_end, 2),
        "hook_gap_digital_silence_s": sil(cold_last_end, narr_first),
        "voice_to_body_s": round(body_first - narr_last_end, 2),
        "tail_digital_silence_s": sil(narr_last_end, body_first),
        "music_rms_after_last_word_dbfs": round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)), 1) if len(seg) else None,
        "M_cold_median": round(float(np.median(cold_m)), 1), "M_sting_max": round(float(np.max(sting_m)), 1),
        "sting_peak_under_cold_LU": round(float(np.median(cold_m) - np.max(sting_m)), 1),
        "M_narration_median": round(float(np.median(narr_m)), 1), "M_narration_p90": round(float(np.percentile(narr_m, 90)), 1),
        "M_intro_max": round(float(np.max(intro_m)), 1),
        "boom_over_narration_p90_LU": round(float(np.max(intro_m) - np.percentile(narr_m, 90)), 1),
        "M_body_median_first10s": round(float(np.median(body_m)), 1),
        "intro_len_s": round(i1 - i0, 2),
        "longest_still_s": round(runs_below(d[int(i0 * 30):int(i1 * 30)], 0.3) / 30, 2),
        # calibrated 2026-10-12: a frozen frame measures 0.004, live footage of a man standing still 0.14 (median),
        # a 5-7 % push 0.26-0.4: 0.3 calls live footage still, 0.05 separates a dead hold from slow motion
        "longest_dead_still_s_lt0.05": round(runs_below(d[int(i0 * 30):int(i1 * 30)], 0.05) / 30, 2),
        "music_median_dbfs_after_last_word": round(float(np.median(lv[int((narr_last_end + 0.1) / 0.05):int(i1 / 0.05)])), 1),
        "still_share": round(float(still.mean()), 2),
        "card_on_screen_s": round(card[1] - card[0], 2),
        "judder_spikes": judder(d, i0, i1, cuts),
        "judder_in_camera_moves": judder(d, moves[0], moves[1], cuts),
        "narration_words": n_narr_words,
        "delivered_words_per_s": round(n_narr_words / (narr_last_end - narr_first), 2),
        "body_starts_at": parts["body"][0],
    }
    rec["judder_count"] = len(rec["judder_spikes"])
    return rec, x, d


if __name__ == "__main__":
    after_parts = json.load(open(OUT / "mother_after.parts.json"))
    files = {
        # BEFORE: parts from the scheduled video's timeline (matches the sting cross-correlation within 0.01 s);
        # narration's first word from the code's known offset (intro start + 1.6 s / 1.12) as in the diagnosis
        "before": dict(path=OUT / "mother_before.mp4",
                       parts={"cold_open": [0.0, 8.023], "sting": [8.023, 11.266], "intro": [11.266, 29.873],
                              "body": [29.873, T_END]},
                       narr_first=11.266 + 1.6 / 1.12, card_kind_start=23.53, moves=(20.33, 23.53)),
        "after": dict(path=OUT / "mother_after.mp4",
                      parts={k: after_parts[k] for k in ("cold_open", "sting", "intro", "body")},
                      narr_first=after_parts["intro"][0] + 0.15,
                      card_kind_start=[s for k, a, s in after_parts["intro_scenes"] if k == "card"][0],
                      moves=([s for k, a, s in after_parts["intro_scenes"] if k == "desk"][0],
                             [s for k, a, s in after_parts["intro_scenes"] if k == "card"][0])),
    }
    results = {}
    for name, f in files.items():
        x = pcm(f["path"], T_END)
        wd = words(x)
        p = f["parts"]
        cold_w = [w for w in wd if w[1] < p["cold_open"][1]]
        narr_w = [w for w in wd if p["intro"][0] - 0.5 <= w[1] < p["intro"][1]]
        body_w = [w for w in wd if w[1] >= p["intro"][1] - 0.2]
        card_end = p["intro"][1] if name == "before" else \
            [s for k, a, s in after_parts["intro_scenes"] if k == "handoff"][0] + 0.35
        rec, _, d = measure(name, f["path"], p, f["narr_first"], narr_w[-1][2], cold_w[-1][2], body_w[0][1],
                            (f["card_kind_start"], card_end), len(narr_w), f["moves"])
        sent_gaps = [round(narr_w[i + 1][1] - narr_w[i][2], 2) for i in range(len(narr_w) - 1)
                     if narr_w[i][0].endswith((".", "?", "!"))]
        rec["sentence_gaps_whisper_s"] = sent_gaps
        rec["cold_last_word"] = cold_w[-1]
        rec["narration_first_last"] = [narr_w[0], narr_w[-1]]
        rec["body_first_word"] = body_w[0]
        rec["words"] = wd
        results[name] = rec
        print(name, {k: v for k, v in rec.items() if k not in ("words", "parts", "file")})
    json.dump(results, open(OUT / "lab" / "measure_before_after.json", "w"), indent=1)
