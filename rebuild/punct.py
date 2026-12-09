"""Sentence ends for caption cards.

The word-timestamp ASR (large-v3) writes almost no punctuation, so caption cards were split by length and ran across
sentence ends ("To prison for three / years so either"). A second pass with faster-whisper medium.en keeps punctuation;
its sentence-final words (. ? !) are matched onto the ASR words (sequence match on normalised words, close in time) and
mark `sent_end` on the ASR word. captions.chunk starts a new card after a sentence end. Cached per source file."""
from __future__ import annotations
import difflib, hashlib, json, re
from pathlib import Path
import lib

MODEL = "medium.en"


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9']", "", t.lower().replace("’", "'"))


def punct_words(src: Path, cache_dir: Path) -> list[dict]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    st = src.stat()
    key = hashlib.sha1(f"{src.name}|{st.st_size}|{MODEL}".encode()).hexdigest()[:16]
    cp = cache_dir / f"punct_{key}.json"
    if cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel
    m = WhisperModel(MODEL, device="cpu", compute_type="int8")
    segs, _ = m.transcribe(str(src), word_timestamps=True, language="en", vad_filter=False)
    out = [{"start": x.start, "end": x.end, "word": x.word.strip()} for s in segs for x in (s.words or [])]
    cp.write_text(json.dumps(out), encoding="utf-8")
    return out


def mark_sentence_ends(words: list[dict], src: Path, cache_dir: Path) -> int:
    """Sets w['sent_end'] = True on ASR words that end a sentence. Returns how many were marked. Never raises."""
    try:
        pw = punct_words(src, cache_dir)
    except Exception as e:  # noqa: BLE001
        lib.log(f"sentence punctuation unavailable ({e}); cards split by length only")
        return 0
    A = [_norm(w["word"]) for w in words]
    M = [_norm(x["word"]) for x in pw]
    sm = difflib.SequenceMatcher(None, A, M, autojunk=False)
    n = 0
    for a0, m0, size in sm.get_matching_blocks():
        for k in range(size):
            a, m = words[a0 + k], pw[m0 + k]
            pm = re.search(r"([,.?!])[\"')\]]*$", m["word"])
            if pm and abs(a["start"] - m["start"]) < 3.0:
                a["punct"] = pm.group(1)       # round 4: shown on the caption (normal subtitle punctuation)
            if re.search(r"[.?!][\"')\]]*$", m["word"]) and abs(a["start"] - m["start"]) < 3.0:
                if not a.get("sent_end"):
                    a["sent_end"] = True
                    n += 1
    # a stray sentence end in the middle of a phrase: medium.en sometimes drops a word the ASR kept ("I don't want it.
    # two.") so the end lands one word early and leaves the next word alone. If the marked word's end is within 60 ms of
    # the next word's start (no pause at all) and that next word is followed by a pause >= 0.3 s (or a cut), move the
    # sentence end to the next word.
    moved = 0
    for i in range(len(words) - 1):
        w, nx = words[i], words[i + 1]
        if not w.get("sent_end") or nx.get("sent_end"):
            continue
        after = words[i + 2]["start"] - nx["end"] if i + 2 < len(words) else 9.0
        if nx["start"] - w["end"] <= 0.06 and after >= 0.3:
            w["sent_end"] = False
            nx["sent_end"] = True
            if w.get("punct") in (".", "?", "!"):
                nx["punct"] = w.pop("punct")
            moved += 1
    lib.log(f"sentence ends: {n} marked on {len(words)} words ({moved} moved to the next word)")
    return n
