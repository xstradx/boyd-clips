# -*- coding: utf-8 -*-
"""The hearing's words as a speech recogniser hears them, not as YouTube
captioned them.

Measured 2026-09-29 on the nurse Short (Of3WRJrWw0U:6925): the pipeline's
transcript is YouTube's auto-captions, and inside the case window that cost
three things at once.

  * Wrong words. The captions read "math and veteran." where she says "meth
    and vitamins." (fixed only by a hand entry in transcribe.CASE_WORD_FIXES)
    and "Marilyn." where she says "Marijuana.".
  * No sentence edges and no speakers. Speaker attribution (diarize) holds one
    speaker per sentence, and the captions' sentence edges and '>>' turn
    markers are guesses: Boyd's "And who" and "And when" and the defendant's
    "Marilyn." kept landing on the wrong half of the Short.
  * Late onsets. Caption word starts run late of the heard ones: median
    0.18 s, p95 0.48 s over 7227-7850, 0.57 s on "meth" (7648.56 vs 7647.99).

short_align already ran faster-whisper, but only to re-time the CAPTION
tokens inside the Short's region; the words stayed the captions'. Here the
recogniser's own words become the words of the case window:

  transcribe_window()  faster-whisper large-v3 (word timestamps, VAD, English,
                       beam 5, temperature 0) over [t0, t1] of the downloaded
                       section, cached per (video, t0, t1, model) in
                       work/<vid>/asr/. Every word is an AWord in source seconds
                       with its measured start and end, its punctuation, and
                       sent_end from that punctuation.
  repair_window()      listens again, twice, where the captions have words and
                       the recogniser heard nothing; takes a listen only when
                       it hears the dropped words (see its docstring).
  merge_window()       those words replace the caption words inside [t0, t1];
                       the captions keep everything outside. A caption '>>'
                       turn marker survives only as AWord.turn_hint on the
                       heard word it maps to, never as text. transcribe's
                       PHRASE_FIXES / CASE_*_FIXES apply on top.
  hearing_transcript() all three, on a Transcript, for the pipeline.

The decoder is faster-whisper's batched pipeline: each VAD speech chunk
(<= 30 s) is decoded on its own. Measured on the nurse window 7227-7850
(623 s, RTX 5080): the one sequential pass took 62 s and decoded whole 30 s
windows in Whisper's lowercase no-punctuation mode (160 sentence ends,
"...use more meth no and who knows what will end up happening you may..."),
while the batched pass took 8-11 s with 219 sentence ends and the same words
(97% token agreement, word starts within 0.06 s at p90). Conditioning on the
previous text made it worse (a "you'll be able to use it" loop, "math and
vitamins") and a generic punctuated prompt did not restore punctuation.

Whisper is not stable on the defendant's soft Zoom answers. Which words it
hears depends on where its chunks fall: the pass over 7227-7850 heard "The
kind that I'm for meth and vitamins."; the pass over 6925-7850 stamped "All
right." across the same 5 s, and a second listen heard "math and vitamins".
No pass heard her "Drugs." at 7640 (every one stamped a "Well," on it), and
the batched pass over 7227 dropped the "No. And" before "who knows". The
captions heard all of them. So a caption word the recogniser heard NOTHING
for - between two words the captions and the recogniser agree on, not a
substitution like "math"/"meth" - is kept, placed between its heard
neighbours, and marked `aligned=False` (listened for, not heard: its time is
the caption's corrected by the window's median drift); a heard word stamped
over it is moved to its own caption's time (merge_window). Fillers and runs
of bare function words ("the", "is he") are not kept. The hand entries in
transcribe.CASE_WORD_FIXES still matter: they also correct a heard "math".

A window whose recogniser output is implausibly thin next to the captions
(wrong offset, muted audio) is not used: the captions stand and the record
says why.
"""
from __future__ import annotations

import json
import logging
import re
import statistics
import subprocess
import tempfile
import time
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import short_align, transcribe
from .short_align import AWord, ends_sentence

log = logging.getLogger("boydclips.hearing_asr")

DEFAULT_MODEL = "large-v3"
# Bumped whenever the decoding below changes, so a cached window heard with
# other settings is heard again instead of silently reused.
ASR_VERSION = 2
# No initial prompt (tools/align_words.py: a courtroom prompt made large-v3
# return the prompt as the transcript). Temperature 0 only: repeatable output
# (short_align.align_media). The batched decoder never conditions on the
# previous chunk's text; the sequential fallback is told not to.
ASR_OPTIONS: dict[str, Any] = {
    "language": "en",
    "word_timestamps": True,
    "vad_filter": True,
    "beam_size": 5,
    "temperature": 0.0,
    "initial_prompt": None,
}
BATCH_SIZE = 8
# The heard window is refused (captions kept) when it holds fewer than this
# share of the caption's spoken tokens - a wrong offset or a silent track, not
# a better transcript.
MIN_WORD_RATIO = 0.5
MIN_CAPTION_TOKENS = 20
# Caption-only words that are not kept: disfluencies Whisper leaves out on
# purpose, and runs made only of function words (a caption stammer).
FILLERS = frozenset({"uh", "um", "er", "ah", "hmm", "mm", "mhm", "huh"})
FUNCTION_WORDS = frozenset({"the", "a", "an", "be", "is", "are", "was", "you", "to", "of", "and", "i", "it",
                            "he", "she", "in", "on", "that", "so", "or", "but", "for", "with", "at", "as"})
_PIPELINES: dict[str, Any] = {}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text)) or "default"


def _video_id(section_path: Path, video_id: str | None) -> str:
    """The section's video: given, else its download sidecar, else the
    file name up to the case start ("<vid>_<case>_<a>-<b>.mp4"; ids may hold
    underscores, so the name is the last resort)."""
    if video_id:
        return str(video_id)
    side = Path(str(section_path) + ".section.json")
    try:
        vid = json.loads(side.read_text(encoding="utf-8")).get("video_id")
        if vid:
            return str(vid)
    except (OSError, ValueError):
        pass
    m = re.match(r"(.+?)_\d+_\d+(?:\.\d+)?-\d+(?:\.\d+)?$", Path(section_path).stem)
    return m.group(1) if m else Path(section_path).stem


def cache_path(cache_dir: Path, video_id: str, t0: float, t1: float, model: str = DEFAULT_MODEL) -> Path:
    """work/<vid>/asr/<vid>_<t0>-<t1>_<model>.json"""
    return Path(cache_dir) / f"{_slug(video_id)}_{t0:.2f}-{t1:.2f}_{_slug(model)}.json"


def words_from_segments(segments: Iterable[Any], t0: float, t1: float) -> tuple[list[dict[str, Any]], int]:
    """[{t, e, w, p}] in source seconds from faster-whisper segments of audio
    that starts at source second `t0`; segments Whisper itself scores as
    no-speech and low-confidence are dropped (transcribe's guard). Returns
    (words, dropped_segments)."""
    out: list[dict[str, Any]] = []
    dropped = 0
    for seg in segments:
        if transcribe._is_hallucinated_segment(seg):
            dropped += 1
            continue
        for w in (getattr(seg, "words", None) or []):
            tok = str(w.word).strip()
            if not tok:
                continue
            s = t0 + float(w.start)
            if s > t1:
                continue
            e = max(t0 + float(w.end), s + 0.04)
            if out and s < out[-1]["t"]:
                s = out[-1]["t"] + 0.001
                e = max(e, s + 0.04)
            out.append({"t": round(s, 3), "e": round(e, 3), "w": tok,
                        "p": round(float(getattr(w, "probability", 0.0) or 0.0), 3)})
    return out, dropped


_LOWER_I = re.compile(r"^i(?=$|')")


def to_awords(rows: Sequence[dict[str, Any]]) -> list[AWord]:
    """Heard words: measured, aligned, a sentence end where the recogniser
    punctuated one. A chunk decoded in Whisper's lowercase mode writes "i'm";
    the caption shows "I'm"."""
    return [AWord(float(r["t"]), _LOWER_I.sub("I", str(r["w"])), float(r["e"]), aligned=True,
                  sent_end=ends_sentence(str(r["w"])), measured=True, asr=True,
                  probability=float(r["p"]) if r.get("p") is not None else None) for r in rows]


def _inherit_sentence_ends(listen: list[AWord], caption_words: Sequence[Any], a: float, b: float,
                           drift: float) -> int:
    """A listen that came back unpunctuated (Whisper's lowercase mode: "the
    kind that i'm for math and vitamins all right So when's...") takes its
    sentence ends from the caption words it matches by text, so the
    one-speaker-per-sentence step does not run her answer into Boyd's next
    question. Returns how many it set."""
    if any(h.sent_end for h in listen):
        return 0
    caps = [w for w in caption_words if a - 0.3 <= float(w.t) - drift <= b + 0.3 and _spoken(w)]
    a_tok, a_end = [], []
    for w in caps:
        toks = _spoken(w)
        for k, n in enumerate(toks):
            a_tok.append(n)
            a_end.append(k == len(toks) - 1 and ends_sentence(str(w.w)))
    b_tok, b_own = [], []
    for k, h in enumerate(listen):
        for n in short_align._ntok(h.w):
            b_tok.append(n)
            b_own.append(k)
    n_set = 0
    for tag, i0, i1, j0, _j1 in SequenceMatcher(None, a_tok, b_tok, autojunk=False).get_opcodes():
        if tag == "equal":
            for p, q in zip(range(i0, i1), range(j0, j0 + (i1 - i0))):
                if a_end[p] and not listen[b_own[q]].sent_end:
                    listen[b_own[q]].sent_end = True
                    n_set += 1
    return n_set


def _decoder(model: str) -> tuple[Any, str, str]:
    """(decoder, device, kind): the batched pipeline over short_align's shared
    model (CUDA when usable, else CPU), or the plain model when this
    faster-whisper has no batched pipeline."""
    m, device = short_align.model(model)
    try:
        from faster_whisper import BatchedInferencePipeline
    except ImportError:                                   # pragma: no cover - older faster-whisper
        return m, device, "sequential"
    if model not in _PIPELINES:
        _PIPELINES[model] = BatchedInferencePipeline(model=m)
    return _PIPELINES[model], device, "batched"


def _decode(decoder: Any, kind: str, wav: Path) -> tuple[Any, Any]:
    if kind == "batched":
        return decoder.transcribe(str(wav), batch_size=BATCH_SIZE, **ASR_OPTIONS)
    return decoder.transcribe(str(wav), condition_on_previous_text=False, **ASR_OPTIONS)


def hear_window(section_path: Path, offset_s: float, t0: float, t1: float, model: str = DEFAULT_MODEL,
                cache_dir: Path | None = None, *, video_id: str | None = None,
                whisper: Any = None, cached_only: bool = False) -> tuple[list[AWord], dict[str, Any]]:
    """(words, record) for source seconds [t0, t1] of `section_path` (whose
    time 0 is source second `offset_s`). Cached; `whisper` injects a decoder
    with faster-whisper's transcribe() (tests)."""
    section_path = Path(section_path)
    vid = _video_id(section_path, video_id)
    t0, t1 = round(max(float(t0), float(offset_s)), 2), round(float(t1), 2)
    if t1 <= t0:
        raise ValueError(f"empty ASR window [{t0}, {t1}] (section starts at {offset_s})")
    cache_dir = Path(cache_dir) if cache_dir is not None else section_path.parent / "asr"
    path = cache_path(cache_dir, vid, t0, t1, model)
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("version") == ASR_VERSION and raw.get("model") == model:
                rec = {k: v for k, v in raw.items() if k != "words"}
                rec.update(cache_file=str(path), cached=True)
                return to_awords(raw["words"]), rec
        except (OSError, ValueError, KeyError) as exc:
            log.warning("  hearing_asr: cache %s unreadable (%s); hearing again", path.name, exc)

    if cached_only:
        raise ValueError(f"saved hearing ASR cache is missing or incompatible: {path}")
    started = time.perf_counter()
    if whisper is None:
        decoder, device, kind = _decoder(model)
    else:
        decoder, device, kind = whisper, getattr(whisper, "device", "injected"), getattr(whisper, "kind", "batched")
    loaded = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="boyd-asr-") as td:
        wav = short_align.extract_audio(section_path, t0 - float(offset_s), t1 - t0, Path(td) / "window.wav")
        segments, info = _decode(decoder, kind, wav)
        rows, dropped = words_from_segments(segments, t0, t1)      # the generator runs here
    done = time.perf_counter()
    rec: dict[str, Any] = {
        "version": ASR_VERSION, "video_id": vid, "t0": t0, "t1": t1, "offset_s": round(float(offset_s), 3),
        "model": model, "device": device, "decoder": kind, "options": dict(ASR_OPTIONS),
        "audio_s": round(t1 - t0, 3), "load_s": round(loaded - started, 2),
        "transcribe_s": round(done - loaded, 2),
        "realtime_x": round((t1 - t0) / max(1e-6, done - loaded), 1),
        "dropped_segments": dropped, "word_count": len(rows),
        "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 3),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    transcribe.atomic_write_text(path, json.dumps({**rec, "words": rows}, ensure_ascii=False, indent=0))
    rec.update(cache_file=str(path), cached=False)
    log.info("  hearing_asr: %s %s [%.1f, %.1f] %d words, %.0fs audio in %.1fs on %s (%.0fx realtime)",
             model, kind, t0, t1, len(rows), t1 - t0, done - loaded, device, rec["realtime_x"])
    return to_awords(rows), rec


def transcribe_window(section_path: Path, offset_s: float, t0: float, t1: float, model: str = DEFAULT_MODEL,
                      cache_dir: Path | None = None, *, video_id: str | None = None,
                      whisper: Any = None) -> list[AWord]:
    """The words heard in source seconds [t0, t1] (see hear_window)."""
    return hear_window(section_path, offset_s, t0, t1, model, cache_dir, video_id=video_id, whisper=whisper)[0]


def _spoken(w: Any) -> list[str]:
    from .render import strip_caption_artifact
    return short_align._ntok(strip_caption_artifact(str(w.w)))


def _as_caption(w: Any) -> AWord:
    """A caption word kept outside the heard window: never measured."""
    return AWord(float(w.t), str(w.w), getattr(w, "e", None), aligned=False,
                 sent_end=bool(getattr(w, "sent_end", False)), measured=False)


def _unheard_runs(caption_words: Sequence[Any], inside: Sequence[int],
                  heard: Sequence[AWord]) -> list[tuple[list[int], int | None, int | None]]:
    """Caption words the recogniser heard nothing for: [(caption indices,
    heard word before, heard word after)]. Only a pure deletion between the
    two token streams counts - a substitution ("math" for "meth") is the
    recogniser's call. Fillers and runs of bare function words are left out."""
    a_tok, a_own, b_own = [], [], []
    for i in inside:
        for n in _spoken(caption_words[i]):
            a_tok.append(n)
            a_own.append(i)
    b_tok = []
    for k, h in enumerate(heard):
        for n in short_align._ntok(h.w):
            b_tok.append(n)
            b_own.append(k)
    deleted: dict[int, int] = {}
    anchor: dict[int, int] = {}
    for tag, i0, i1, j0, _j1 in SequenceMatcher(None, a_tok, b_tok, autojunk=False).get_opcodes():
        if tag != "delete":
            continue
        for p in range(i0, i1):
            deleted[a_own[p]] = deleted.get(a_own[p], 0) + 1
            anchor[a_own[p]] = j0
    runs: list[tuple[list[int], int | None, int | None]] = []
    last_pos = -2
    for pos, i in enumerate(inside):
        n = len(_spoken(caption_words[i]))
        if not n or deleted.get(i, 0) < n:
            continue
        j0 = anchor[i]
        before = b_own[j0 - 1] if j0 > 0 else None
        after = b_own[j0] if j0 < len(b_own) else None
        # one run is one stretch of speech: a caption gap over 2 s (a recess,
        # a paused stream) starts a new one
        if (runs and last_pos == pos - 1 and runs[-1][1] == before
                and float(caption_words[i].t) - float(caption_words[runs[-1][0][-1]].t) <= 2.0):
            runs[-1][0].append(i)
        else:
            runs.append(([i], before, after))
        last_pos = pos
    kept = []
    for idx, before, after in runs:
        toks = [t for i in idx for t in _spoken(caption_words[i]) if t not in FILLERS]
        if toks and not all(t in FUNCTION_WORDS for t in toks):
            kept.append(([i for i in idx if not all(t in FILLERS for t in _spoken(caption_words[i]))],
                         before, after))
    return kept


def _caption_match(caption_words: Sequence[Any], inside: Sequence[int],
                   heard: Sequence[AWord]) -> tuple[dict[int, tuple], list[float]]:
    """(caption index -> matched heard span, sorted caption-minus-heard
    onset deltas) by text, as short_align matches captions to its aligner."""
    heard_dicts = [{"s": h.t, "e": h.e, "w": h.w} for h in heard]
    matched = short_align.match(caption_words, inside, heard_dicts) if heard and inside else {}
    return matched, sorted(float(caption_words[i].t) - m[0] for i, m in matched.items())


# ----------------------------------------------------------- listening again

REPAIR_PAD_S = 0.5        # before a dropped caption run's (drift-corrected) start
REPAIR_TAIL_S = 0.8       # after its last word's start: that word's own length
REPAIR_REACH_S = 1.5      # how far a slice may widen to reach a heard word's edge
REPAIR_MAX_SPAN_S = 20.0  # a longer "gap" is a recess or a paused stream, not a dropped answer
REPAIR_CONTEXT_S = 4.0    # the second listen also hears the slice with this much audio either side
REPAIR_MIN_AGREE = 0.7    # share of the span's caption tokens a second listen must hear to be taken
SMEARED_S = 1.0           # a heard word longer than this is smeared over speech it did not transcribe
MISPLACED_S = 1.0         # a heard word this far before its caption, on a dropped word's time, is misplaced
REPAIR_MAX = 60


def _token_hits(ref: Sequence[str], got: Sequence[str]) -> int:
    return sum(b.size for b in SequenceMatcher(None, list(ref), list(got), autojunk=False).get_matching_blocks())


def _repair_slices(caption_words: Sequence[Any], inside: Sequence[int], heard: Sequence[AWord],
                   drift: float, t0: float, t1: float) -> list[tuple[float, float, list[int]]]:
    """Source spans to hear again: one around each run of caption words the
    recogniser heard nothing for, widened toward the heard words either side
    (at most REPAIR_REACH_S). A heard word the edge would cut is left out
    whole (the span starts at its end) unless it is smeared over the gap
    (longer than SMEARED_S: "right." across 7646-7650), which is taken in
    whole. Overlaps merged; spans over REPAIR_MAX_SPAN_S are not listened to.
    Returns [(start, end, the dropped caption words' indices)]."""
    spans = []
    for idx, _before, _after in _unheard_runs(caption_words, inside, heard):
        a = float(caption_words[idx[0]].t) - drift - REPAIR_PAD_S
        b = float(caption_words[idx[-1]].t) - drift + REPAIR_TAIL_S
        prev_end = max((h.e for h in heard if h.e <= a), default=None)
        next_start = min((h.t for h in heard if h.t >= b), default=None)
        a = max(prev_end + 0.02, a - REPAIR_REACH_S) if prev_end is not None else a - REPAIR_REACH_S
        b = min(next_start - 0.02, b + REPAIR_REACH_S) if next_start is not None else b + REPAIR_REACH_S
        for h in heard:
            if h.t < a < h.e:                  # the start would cut this word
                a = h.t if h.e - h.t > SMEARED_S else h.e + 0.02
            if h.t < b < h.e and h.e - h.t > SMEARED_S:
                b = h.e
        a, b = max(t0, round(a, 2)), min(t1, round(b, 2))
        if 0 < b - a <= REPAIR_MAX_SPAN_S:
            spans.append((a, b, list(idx)))
    merged: list[tuple[float, float, list[int]]] = []
    for a, b, idx in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b), merged[-1][2] + idx)
        else:
            merged.append((a, b, idx))
    return merged[:REPAIR_MAX]


def _listen(decoder: Any, kind: str, section_path: Path, offset_s: float, a: float, b: float,
            keep: tuple[float, float], gain_db: float = 0.0) -> list[dict[str, Any]]:
    """Words heard in source seconds [a, b], kept only inside `keep`."""
    with tempfile.TemporaryDirectory(prefix="boyd-asr-") as td:
        wav = short_align.extract_audio(Path(section_path), a - float(offset_s), b - a, Path(td) / "slice.wav")
        if gain_db:
            enhanced = Path(td) / 'quiet.wav'
            try:
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(wav), '-af',
                                f'volume={gain_db}dB,highpass=f=100,lowpass=f=5000,alimiter=limit=0.95',
                                str(enhanced)], check=True, capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as exc:
                log.warning('hearing_asr: amplified repair unavailable: %s', type(exc).__name__)
                return []
            wav = enhanced
        segments, _info = _decode(decoder, kind, wav)
        rows, _dropped = words_from_segments(segments, a, b)
    return [r for r in rows if keep[0] <= r["t"] <= keep[1]]


def repair_window(section_path: Path, offset_s: float, caption_words: Sequence[Any], heard: Sequence[AWord],
                  hrec: dict[str, Any], model: str = DEFAULT_MODEL, whisper: Any = None, cached_only: bool = False
                  ) -> tuple[list[AWord], dict[str, Any]]:
    """Listen again where the captions have words and the recogniser heard
    nothing. Whisper's output depends on where its chunks fall: on the nurse
    hearing a pass over 6925-7850 heard "All right." smeared across 7645-7650
    where she says "The kind that I'm for meth and vitamins." (a pass starting
    at 7227 heard it), and every pass missed her "Drugs." at 7640.

    Each such span (_repair_slices) is heard twice more - on its own, and
    with REPAIR_CONTEXT_S of audio either side - and the better of the two
    replaces the first pass's words there only when it hears at least
    REPAIR_MIN_AGREE of the dropped caption words' tokens AND agrees with
    more of the caption's tokens around the span than the first pass did. The captions only say where to listen and
    which listen to believe; the words are the recogniser's. A span no
    listen hears well enough is left to merge_window, which keeps the
    caption words there marked unheard. Listens are cached beside the
    window. Returns (words, record)."""
    t0, t1 = float(hrec["t0"]), float(hrec["t1"])
    inside = [i for i, w in enumerate(caption_words) if t0 <= float(w.t) <= t1]
    _m, deltas = _caption_match(caption_words, inside, heard)
    drift = statistics.median(deltas) if deltas else 0.0
    slices = _repair_slices(caption_words, inside, heard, drift, t0, t1)
    rec: dict[str, Any] = {"slices": len(slices), "accepted": 0, "changes": []}
    if not slices:
        return list(heard), rec
    store = Path(str(hrec["cache_file"])[: -len(".json")] + ".repairs.json")
    try:
        cached = json.loads(store.read_text(encoding="utf-8")) if store.is_file() else {}
    except (OSError, ValueError):
        cached = {}
    if cached.get("version") != ASR_VERSION or cached.get("model") != model:
        cached = {"version": ASR_VERSION, "model": model, "slices": {}}
    started = time.perf_counter()
    decoder = kind = None
    words = list(heard)
    for a, b, core_idx in slices:
        key = f"{a:.2f}-{b:.2f}"
        listens = cached["slices"].get(key)
        if not isinstance(listens, dict):
            if cached_only:
                raise ValueError(f"saved hearing repair cache is missing: {store} [{key}]")
            if decoder is None:
                decoder, _dev, kind = _decoder(model) if whisper is None else (
                    whisper, None, getattr(whisper, "kind", "batched"))
            listens = {"alone": _listen(decoder, kind, section_path, offset_s, a, b, (a, b)),
                       "context": _listen(decoder, kind, section_path, offset_s, max(t0, a - REPAIR_CONTEXT_S),
                                          min(t1, b + REPAIR_CONTEXT_S), (a, b))}
            cached["slices"][key] = listens
        ref = [n for w in caption_words if a - 0.2 <= float(w.t) - drift <= b + 0.2 for n in _spoken(w)]
        core = [n for i in core_idx for n in _spoken(caption_words[i]) if n not in FILLERS]
        old = [h for h in words if a <= h.t <= b]
        before = [h for h in words if h.t < a]
        best_name, best, best_hits, best_core = None, [], -1, 0
        for name in ("alone", "context", "quiet"):
            new = to_awords(listens.get(name) or [])
            # the tail of the word before the span, heard again ("more meth." -> "meth.")
            if new and before and short_align._ntok(new[0].w) == short_align._ntok(before[-1].w) \
                    and new[0].t - before[-1].t < 1.0:
                new = new[1:]
            toks = [n for h in new for n in short_align._ntok(h.w)]
            hits, core_hits = _token_hits(ref, toks), _token_hits(core, toks)
            if (core_hits, hits) > (best_core, best_hits):
                best_name, best, best_hits, best_core = name, new, hits, core_hits
        old_hits = _token_hits(ref, [n for h in old for n in short_align._ntok(h.w)])
        took = bool(core) and best_hits > old_hits and best_core >= REPAIR_MIN_AGREE * len(core)
        # Very quiet court microphones can fall below VAD while the captions
        # still contain their speech. A bounded local amplified listen must
        # clear the same transcript agreement gates; gain alone proves nothing.
        if not took and core and not cached_only:
            if 'quiet' not in listens:
                if decoder is None:
                    decoder, _dev, kind = _decoder(model) if whisper is None else (
                        whisper, None, getattr(whisper, 'kind', 'batched'))
                listens['quiet'] = _listen(decoder, kind, section_path, offset_s, a, b, (a, b), gain_db=25.0)
            quiet = to_awords(listens['quiet'])
            toks = [n for h in quiet for n in short_align._ntok(h.w)]
            hits, core_hits = _token_hits(ref, toks), _token_hits(core, toks)
            if hits > old_hits and core_hits >= REPAIR_MIN_AGREE * len(core):
                best_name, best, best_hits, best_core, took = 'quiet', quiet, hits, core_hits, True
        if took:
            rec["sentence_ends_from_captions"] = (rec.get("sentence_ends_from_captions", 0)
                                                  + _inherit_sentence_ends(best, caption_words, a, b, drift))
            words = sorted([h for h in words if not a <= h.t <= b] + best, key=lambda h: h.t)
            rec["accepted"] += 1
        rec["changes"].append({"slice": [a, b], "accepted": took, "listen": best_name,
                               "dropped_heard": f"{best_core}/{len(core)}",
                               "agree": f"{best_hits}/{len(ref)} (was {old_hits})",
                               "was": " ".join(h.w for h in old), "heard": " ".join(h.w for h in best)})
    rec["seconds"] = round(time.perf_counter() - started, 2)
    try:
        if not cached_only:
            store.parent.mkdir(parents=True, exist_ok=True)
            transcribe.atomic_write_text(store, json.dumps(cached, ensure_ascii=False, indent=0))
    except OSError as exc:
        log.warning("  hearing_asr: repairs not cached (%s)", exc)
    log.info("  hearing_asr: listened again at %d span(s), took %d (%.1fs)",
             len(slices), rec["accepted"], rec["seconds"])
    return words, rec


def merge_window(caption_words: Sequence[Any], heard: Sequence[AWord], t0: float, t1: float,
                 video_id: str | None = None, *, min_ratio: float = MIN_WORD_RATIO
                 ) -> tuple[list[AWord], dict[str, Any]]:
    """The word stream with the heard words inside [t0, t1] and the caption
    words outside. Returns (words, record).

    A caption word the recogniser heard nothing for (_unheard_runs) is kept
    between its heard neighbours with aligned=False. '>>' markers of the
    captions inside the window become turn_hint on the word they map to: the
    heard word the marker's caption word matches by text (the captions'
    onsets drift up to ~1.4 s, so time alone lands a word late), a kept
    caption word itself, else the heard word starting nearest the marker's
    time corrected by the median drift. The record keeps the drift."""
    t0, t1 = float(t0), float(t1)
    inside = [i for i, w in enumerate(caption_words) if t0 <= float(w.t) <= t1]
    heard = [replace(h, turn_hint=False) for h in heard if t0 <= float(h.t) <= t1]
    cap_tokens = sum(len(_spoken(caption_words[i])) for i in inside)
    heard_tokens = sum(len(short_align._ntok(h.w)) for h in heard)
    rec: dict[str, Any] = {"window": [round(t0, 3), round(t1, 3)], "caption_words": len(inside),
                           "heard_words": len(heard), "caption_tokens": cap_tokens, "heard_tokens": heard_tokens}
    ratio = heard_tokens / max(1, cap_tokens)
    rec["token_ratio"] = round(ratio, 3)
    if cap_tokens >= MIN_CAPTION_TOKENS and ratio < min_ratio:
        rec.update(used=False, reason=f"heard only {heard_tokens} tokens against {cap_tokens} caption "
                                       f"tokens ({ratio:.0%} < {min_ratio:.0%}) - offset or audio suspect; "
                                       "captions kept")
        words = [_as_caption(w) for w in caption_words]
        return _fixes(words, video_id, rec)

    matched, deltas = _caption_match(caption_words, inside, heard)
    if deltas:
        rec.update(caption_onset_late_median_s=round(statistics.median(deltas), 3),
                   caption_onset_abs_p95_s=round(sorted(abs(d) for d in deltas)[
                       min(len(deltas) - 1, int(0.95 * len(deltas)))], 3),
                   caption_words_matched=len(deltas))
    drift = statistics.median(deltas) if deltas else 0.0

    runs = _unheard_runs(caption_words, inside, heard) if heard else []
    # A heard word timed ON a dropped caption word, whose own caption word is
    # said more than MISPLACED_S later, was stamped over the dropped word:
    # every pass on the nurse hearing put "Well," at 7639.6 where she says
    # "Drugs." (captions: "Drugs." 7640.08, "Well," 7641.44; the next heard
    # word starts 7641.61). It moves to its caption's time, aligned False -
    # no longer measured - and the dropped word takes the place it was said.
    cap_of = {round(m[0], 3): j for j, m in matched.items()}
    moved = []
    for idx, _before, after in runs:
        if after is None:
            continue
        h = heard[after]
        j = cap_of.get(round(h.t, 3))
        if j is None or float(caption_words[idx[0]].t) - drift <= h.t:
            continue
        want = float(caption_words[j].t) - drift
        nxt = heard[after + 1].t if after + 1 < len(heard) else t1
        new_t = min(max(want, float(caption_words[idx[-1]].t) - drift + 0.3), nxt - 0.01)
        if want - h.t <= MISPLACED_S or new_t <= h.t:
            continue
        heard[after] = replace(h, t=round(new_t, 3), e=round(max(new_t + 0.04, min(new_t + (h.e - h.t), nxt)), 3),
                               aligned=False)
        moved.append([h.w, h.t, heard[after].t])
    rec["moved_heard_words"] = moved

    # caption words the recogniser dropped, between their heard neighbours
    kept: dict[int, AWord] = {}
    for idx, before, after in runs:
        lo = heard[before].t + 0.001 if before is not None else t0
        hi = heard[after].t - 0.001 if after is not None else t1
        prev = lo - 0.001
        for i in idx:
            text = re.sub(r">>+", "", str(caption_words[i].w)).strip()
            t = min(max(float(caption_words[i].t) - drift, prev + 0.001, lo), max(hi, prev + 0.001))
            end = max(t + 0.04, min(t + 0.3, hi))
            kept[i] = AWord(round(t, 3), text, round(end, 3), aligned=False,
                            sent_end=ends_sentence(text), measured=True, asr=True)
            prev = t
    rec["caption_only_words"] = [[w.t, w.w] for w in kept.values()]

    start_of = {round(h.t, 3): k for k, h in enumerate(heard)}
    hints = 0
    for n, i in enumerate(inside):
        if ">>" not in str(caption_words[i].w):
            continue
        # a bare ">>" token: the turn starts on the next spoken caption word
        j = next((inside[m] for m in range(n, len(inside)) if _spoken(caption_words[inside[m]])), None)
        if j is None:
            continue
        if j in kept:
            kept[j].turn_hint = True
            hints += 1
            continue
        if not heard:
            continue
        k = start_of.get(round(matched[j][0], 3)) if j in matched else None
        if k is None:
            want = float(caption_words[j].t) - drift
            k = min(range(len(heard)), key=lambda q: abs(heard[q].t - want))
        heard[k].turn_hint = True
        hints += 1
    rec.update(turn_hints=hints, used=True)
    body = sorted(heard + list(kept.values()), key=lambda w: w.t)
    words = ([_as_caption(w) for w in caption_words if float(w.t) < t0] + body
             + [_as_caption(w) for w in caption_words if float(w.t) > t1])
    return _fixes(words, video_id, rec)


# CASE_WORD_FIXES pin a caption token by its caption time; a heard word of the
# same utterance starts up to ~1.4 s earlier.
HEARD_FIX_TOLERANCE_S = 1.5


def _fixes(words: list[AWord], video_id: str | None, rec: dict[str, Any]) -> tuple[list[AWord], dict[str, Any]]:
    words, n = transcribe.apply_phrase_fixes(words)
    case_n = 0
    if video_id:
        words, case_n = transcribe.apply_case_phrase_fixes(video_id, words, time_tol=HEARD_FIX_TOLERANCE_S)
    rec["fixes_applied"] = n + case_n
    return words, rec


def hearing_transcript(transcript: Any, section_path: Path, offset_s: float, t0: float, t1: float,
                       model: str = DEFAULT_MODEL, cache_dir: Path | None = None,
                       whisper: Any = None, cached_only: bool = False) -> tuple[Any, dict[str, Any]]:
    """A copy of `transcript` whose words inside [t0, t1] are heard ones
    (hear_window, repair_window, merge_window). The original transcript is
    not changed.
    Returns (transcript, record); record["used"] False means the captions
    stand for the window and record["reason"] says why."""
    vid = transcript.video_id
    extra = {"cached_only": True} if cached_only else {}
    heard, hrec = hear_window(section_path, offset_s, t0, t1, model, cache_dir, video_id=vid, whisper=whisper, **extra)
    heard, rrec = repair_window(section_path, offset_s, transcript.words, heard, hrec, model, whisper, **extra)
    words, mrec = merge_window(transcript.words, heard, hrec["t0"], hrec["t1"], vid)
    rec = {**{k: v for k, v in hrec.items() if k != "options"}, **mrec, "listened_again": rrec}
    out = transcribe.Transcript(video_id=vid, words=words, cache_path=transcript.cache_path,
                                source=(f"{transcript.source}+whisper:{model}[{hrec['t0']:.2f}-{hrec['t1']:.2f}]"
                                        if mrec.get("used") else transcript.source))
    return out, rec
