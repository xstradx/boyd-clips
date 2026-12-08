"""Word-level forced alignment against the FINAL cut's audio (never source timestamps).

Uses torchaudio's MMS forced aligner (CTC, 20 ms frames). We know the words we put on screen (from the hearing ASR or the
TTS narration); this finds where each of them is actually spoken in the finished audio, piece by piece, so a caption can
appear on the first word's onset and clear on the last word's end no matter how the cuts, fades or frame rounding moved
things. Falls back to the faster-whisper word times if the aligner can't run (and says so)."""
from __future__ import annotations
import re, subprocess
from pathlib import Path
import lib

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_BUNDLE = {}


def num_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + num_words(n % 100))
    if n < 10000:
        return num_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + num_words(n % 1000))
    return " ".join(_ONES[int(d)] for d in str(n))


def norm_word(w: str) -> str:
    """Letters and apostrophes only, numbers spelled out ("10" -> "ten"); "" if nothing speakable is left."""
    w = w.lower().replace("’", "'")
    def rep(m):
        s = m.group(0).replace(",", "")
        try:
            return " " + num_words(int(s)) + " "
        except ValueError:
            return " "
    w = re.sub(r"\d[\d,]*", rep, w)
    w = re.sub(r"[^a-z' ]", "", w)
    return re.sub(r"\s+", " ", w).strip()


def _load():
    if "m" not in _BUNDLE:
        import torch, torchaudio
        b = torchaudio.pipelines.MMS_FA
        _BUNDLE.update(m=b.get_model(with_star=False).eval(), tok=b.get_tokenizer(), al=b.get_aligner(), sr=b.sample_rate,
                       bundle=b)
    return _BUNDLE


# the audio processing build.py applies when it writes the final mp4 (compression + loudness). The build aligns the
# clean cut, the gate aligns the final: the compressor lifts quiet sounds (e.g. the /w/ of "with" at 74.8 s), so the
# speech islands differed and the two disagreed by 230 ms. Both now analyse the FINAL-sounding audio.
FINAL_AF = "acompressor=threshold=-22dB:ratio=2.5:attack=8:release=200,loudnorm=I=-14:TP=-1.5:LRA=11"


def wav16(src: Path, out: Path, af: str | None = None) -> Path:
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn"]
    if af:
        args += ["-af", af]
    lib.run(args + ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)])
    return out


def align_piece(wav, t0: float, t1: float, words: list[str]) -> list[tuple[float, float] | None]:
    """Align `words` inside wav[t0:t1] (seconds, absolute). Returns [(start, end) | None] per word, absolute seconds."""
    import numpy as np, torch
    B = _load()
    sr = B["sr"]
    a, b = int(max(0, t0) * sr), int(min(len(wav) / sr, t1) * sr)
    seg = wav[a:b]
    if len(seg) < sr * 0.2 or not words:
        return [None] * len(words)
    norms = [norm_word(w) for w in words]
    keep = [i for i, n in enumerate(norms) if n]
    # a multi-word normalisation ("10" -> "ten") stays one token group per original word
    toks_in = [norms[i].split(" ") for i in keep]
    flat = [x for g in toks_in for x in g]
    if not flat:
        return [None] * len(words)
    x = torch.from_numpy(seg.astype("float32"))[None]
    with torch.inference_mode():
        em, _ = B["m"](x)
    toks = B["tok"](flat)
    spans = B["al"](em[0], toks)
    ratio = x.size(1) / em.size(1) / sr
    res: list = [None] * len(words)
    k = 0
    for gi, i in enumerate(keep):
        n = len(toks_in[gi])
        grp = spans[k:k + n]
        k += n
        s = grp[0][0].start * ratio + a / sr
        e = grp[-1][-1].end * ratio + a / sr
        res[i] = (s, e)
    return res


def align_words(audio: Path, pieces: list[dict], work: Path, bias=(0.0, 0.0)):
    """pieces: [{'t0','t1','words':[{'word',...}]}] in the audio's timeline. Mutates each word with a_start/a_end and
    returns the number aligned. Words the aligner can't place get times interpolated between neighbours."""
    import soundfile as sf
    work.mkdir(parents=True, exist_ok=True)
    wavp = wav16(audio, work / "align16k_final.wav", af=FINAL_AF)
    wav, sr = sf.read(str(wavp), dtype="float32")
    n_ok = n_all = 0
    for p in pieces:
        words = p["words"]
        if not words:
            continue
        res = align_piece(wav, p["t0"], p["t1"], [w["word"] for w in words])
        prev_end = p["t0"]
        for i, (w, r) in enumerate(zip(words, res)):
            n_all += 1
            if r:
                w["a_start"], w["a_end"] = r[0] + bias[0], r[1] + bias[1]
                n_ok += 1
        try:
            sres = align_piece_star(wav, p["t0"], p["t1"], [w["word"] for w in words])
        except Exception:  # noqa: BLE001
            sres = [None] * len(words)
        for w, r in zip(words, sres):
            if r:
                w["star_start"], w["star_end"] = r
        for w in words:
            w["_piece"] = id(p)
        # interpolate the unplaced ones between placed neighbours
        for i, w in enumerate(words):
            if "a_start" in w:
                continue
            l = next((words[j] for j in range(i - 1, -1, -1) if "a_end" in words[j]), None)
            r_ = next((words[j] for j in range(i + 1, len(words)) if "a_start" in words[j]), None)
            lo = l["a_end"] if l else p["t0"]
            hi = r_["a_start"] if r_ else p["t1"]
            w["a_start"], w["a_end"] = lo, max(lo + 0.05, min(hi, lo + 0.3))
    # onset correction on the raw aligner times (see correct_onsets), then the display bias
    flat = sorted([w for p in pieces for w in p["words"] if "a_start" in w], key=lambda w: w["a_start"])
    raw = [{"start": w["a_start"] - bias[0], "end": w["a_end"] - bias[1], "star_start": w.get("star_start"),
            "piece": w.get("_piece"), "word": w.get("word")} for w in flat]
    changes = correct_onsets(wav, sr, raw, log=lib.log)
    for w, r in zip(flat, raw):
        if abs(r["c_start"] - r["start"]) > 0.02:
            w["a_start"] = r["c_start"] + bias[0]
            if w["a_end"] < w["a_start"] + 0.04:
                w["a_end"] = w["a_start"] + 0.04
        w.pop("_piece", None)
    return n_ok, n_all


# ---------------------------------------------------------------------------------------------------------------
# Onset correction (Dec 8 round 3). The plain CTC aligner has no "nothing is spoken here" symbol, so it makes three
# kinds of onset errors that showed up as caption cards >150 ms off (tear_v14 long):
#   * it puts a word inside the silence BEFORE it is spoken (132.3 s "Yes,": speech starts 132.98);
#   * when the speaker repeats a phrase that the caption text has once ("we're going to, we're going to, we're going to
#     cancel") it lands on a later repeat (90.77 s, ~0.6 s late). The star-token model can absorb the other repeats;
#   * after a pause it can start the first word late (12.38 s "So", speech onset 12.13).
# Correction, in order, per word (raw aligner times, before the -30 ms display bias):
#   C) star-token onset earlier by > 150 ms, inside speech, not before the previous word ended -> use the star onset;
#   A) onset inside silence -> the next speech-island start;
#   B) first word after a silence (>= 0.25 s) inside the same piece, onset > 150 ms into its speech island -> island start.
# Speech islands: 10 ms RMS, -40 dB, silences shorter than 0.25 s closed. The gate runs the same function.
BIAS = -0.03


def _star_model():
    B = _load()
    if "ms" not in _BUNDLE:
        _BUNDLE["ms"] = B["bundle"].get_model(with_star=True).eval()
    return _BUNDLE["ms"]


def align_piece_star(wav, t0: float, t1: float, words: list[str]) -> list[tuple[float, float] | None]:
    import torch
    B = _load()
    sr = B["sr"]
    a, b = int(max(0, t0) * sr), int(min(len(wav) / sr, t1) * sr)
    seg = wav[a:b]
    if len(seg) < sr * 0.2 or not words:
        return [None] * len(words)
    seq, owner = ["*"], []
    for i, w in enumerate(words):
        for part in norm_word(w).split(" "):
            if part:
                seq.append(part)
                owner.append(i)
                seq.append("*")
    if not owner:
        return [None] * len(words)
    x = torch.from_numpy(seg.astype("float32"))[None]
    with torch.inference_mode():
        em, _ = _star_model()(x)
    spans = B["al"](em[0], B["tok"](seq))
    ratio = x.size(1) / em.size(1) / sr
    res: list = [None] * len(words)
    k = 0
    for wd, sp in zip(seq, spans):
        if wd == "*":
            continue
        i = owner[k]
        k += 1
        s, e = sp[0].start * ratio + a / sr, sp[-1].end * ratio + a / sr
        res[i] = (s, e) if res[i] is None else (res[i][0], e)
    return res


def speech_runs(wav, sr: int, thr_db: float = -40.0, min_sil: float = 0.25):
    """[(is_speech, start, end)] over the whole audio."""
    import numpy as np
    hop = int(0.01 * sr)
    n = len(wav) // hop
    if n == 0:
        return []
    db = 20 * np.log10(np.sqrt(np.mean(wav[:n * hop].reshape(n, hop) ** 2, axis=1)) + 1e-9)
    sp = db > thr_db
    runs = []
    i = 0
    while i < n:
        j = i
        while j < n and sp[j] == sp[i]:
            j += 1
        runs.append([bool(sp[i]), i * 0.01, j * 0.01])
        i = j
    for r in runs:
        if not r[0] and (r[2] - r[1]) < min_sil:
            r[0] = True
    m = []
    for r in runs:
        if m and m[-1][0] == r[0]:
            m[-1][2] = r[2]
        else:
            m.append(r)
    return m


def correct_onsets(wav, sr: int, words: list[dict], log=None) -> list[dict]:
    """words: time-ordered [{'start','end','star_start','piece'}] raw aligner times (no bias). Returns a list of changes
    [{'i','old','new','why'}] and writes 'c_start' (corrected raw onset) on every word."""
    runs = speech_runs(wav, sr)
    isl = [(a, b) for s, a, b in runs if s]
    sil = [(a, b) for s, a, b in runs if not s]

    def isl_of(t):
        for a, b in isl:
            if a <= t < b:
                return (a, b)
        return None

    changes = []
    for k, w in enumerate(words):
        on = w["start"]
        why = []
        prev = words[k - 1] if k else None
        st = w.get("star_start")
        if st is not None and st < on - 0.15 and isl_of(st) is not None and (prev is None or st >= prev["end"] - 0.05):
            on = st
            why.append("C star")
        il = isl_of(on)
        if il is None:
            nx = next((a for a, b in isl if a > on), None)
            if nx is not None and nx - on < 1.5:
                on = nx
                why.append("A silence->island")
        elif prev is not None and prev.get("piece") == w.get("piece"):
            sil_before = [s for s in sil if s[0] >= prev["end"] - 0.05 and abs(s[1] - il[0]) < 0.011]
            prev_il = isl_of(prev["start"])
            if sil_before and prev_il is not None and prev_il != il and on - il[0] > 0.15:
                on = il[0]
                why.append("B island-start")
        w["c_start"] = on
        if abs(on - w["start"]) > 0.02:
            changes.append({"i": k, "word": w.get("word"), "old": round(w["start"], 3), "new": round(on, 3), "why": " ".join(why)})
    if log and changes:
        log(f"onset correction: {len(changes)} words moved: " + "; ".join(f"{c['word']} {c['old']:.2f}->{c['new']:.2f} ({c['why']})" for c in changes[:12]))
    return changes
