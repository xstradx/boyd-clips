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
        _BUNDLE.update(m=b.get_model(with_star=False).eval(), tok=b.get_tokenizer(), al=b.get_aligner(), sr=b.sample_rate)
    return _BUNDLE


def wav16(src: Path, out: Path) -> Path:
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)])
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
    wavp = wav16(audio, work / "align16k.wav")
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
        # interpolate the unplaced ones between placed neighbours
        for i, w in enumerate(words):
            if "a_start" in w:
                continue
            l = next((words[j] for j in range(i - 1, -1, -1) if "a_end" in words[j]), None)
            r_ = next((words[j] for j in range(i + 1, len(words)) if "a_start" in words[j]), None)
            lo = l["a_end"] if l else p["t0"]
            hi = r_["a_start"] if r_ else p["t1"]
            w["a_start"], w["a_end"] = lo, max(lo + 0.05, min(hi, lo + 0.3))
    return n_ok, n_all
