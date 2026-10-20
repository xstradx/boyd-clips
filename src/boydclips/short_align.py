# -*- coding: utf-8 -*-
"""Word timings measured on the AUDIO, for the Short's captions and cuts.

The transcript is YouTube's auto-captions: word STARTS only, and late -
measured 2026-09-28 on the Mesa Short, +0.2 s median, worst +2.9 s. The red
karaoke highlight used those starts directly, so words lit up before or well
after they were said, and a cut placed at a caption start could clip the head
of the real word.

`align_region` runs faster-whisper word timestamps (tools/align_words.py - the
same aligner the manual chain and tools/check_reveal.py are calibrated on)
over the stretch of source audio the Short is cut from, matches its words to
the caption words by text, and gives every caption word its measured start
and end. Caption words the aligner did not hear keep their own time shifted
by the local offset of their matched neighbours. When too few words match the
whole region falls back to ONE per-stream offset (the median), and says so.

The caption TEXT is untouched: only the times move.

Words that arrive from hearing_asr (AWord.asr: the recogniser's own words for
the case window, and the few caption words it listened for and did not hear)
are not aligned again: they keep their times, punctuation and turn hints, and
a region made only of them needs no audio pass at all.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Sequence

from .render import strip_caption_artifact

log = logging.getLogger("boydclips.short_align")
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "large-v3"
_MODELS: dict[str, Any] = {}


@dataclass
class AWord:
    """A transcript word with a measured start `t` and end `e` (source
    seconds). `sent_end`: the aligner heard a sentence end after it (its
    punctuation) - auto-captions of many streams carry none, and a sentence
    end is where a line may break and a turn may change.
    `measured`: the word lies inside the region the aligner listened to, so
    `aligned` False means it was not heard. Outside the region nothing was
    measured and `aligned` False says nothing about the audio (2026-09-29
    audit: payoff_editor._mumbled read every word outside the ~95 s region
    as unheard and hid 126 of 196 lines of the nurse hearing's earlier
    catch - "So, what type of drugs?" - from the brain).
    `turn_hint`: a caption '>>' turn marker mapped onto this heard word
    (hearing_asr.merge_window) - a weak hint that a new speaker may start
    here; the marker itself is never text.
    `asr`: the word comes from hearing_asr - the recogniser's own word
    (aligned) or a caption word it listened for and did not hear (not
    aligned). align_region leaves such words as they are."""
    t: float
    w: str
    e: float | None = None
    aligned: bool = False
    sent_end: bool = False
    measured: bool = True
    turn_hint: bool = False
    asr: bool = False
    probability: float | None = None  # ASR estimate; never an audio verification claim


def _ntok(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", str(text).lower().replace("’", "'"))


# Titles a recogniser punctuates like a sentence end ("Ms. Garcia, ..."). A
# one-word "sentence" is settled as a whole answer by diarize, so "Ms." must
# not be one.
_ABBREV = frozenset({"mr.", "mrs.", "ms.", "dr.", "jr.", "sr.", "st.", "vs.", "v.", "mt.", "ft.", "lt.",
                     "sgt.", "det.", "ofc.", "gov.", "rep.", "sen.", "hon.", "prof."})
_END_RE = re.compile(r"[.?!][\"')\]]*$")


def ends_sentence(text: str) -> bool:
    """The token closes a sentence: it ends in . ? or ! (a closing quote or
    bracket may follow) and is not a title abbreviation like "Ms."."""
    tok = str(text).strip()
    if not _END_RE.search(tok):
        return False
    return tok.lower().strip("\"')]") not in _ABBREV


def pre_aligned(w: Any) -> bool:
    """A word hearing_asr already listened for (AWord.asr): timed on the
    audio, or kept from the captions because the recogniser heard nothing
    there. Aligning it again would only re-guess what was measured."""
    return bool(getattr(w, "asr", False))


def _aligner():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import align_words  # noqa: WPS433
    return align_words


def model(size: str = DEFAULT_MODEL):
    """faster-whisper model, loaded once per process (cuda when available)."""
    if size not in _MODELS:
        _MODELS[size] = _aligner()._model(size)
    return _MODELS[size]


def align_media(media: Path, size: str = DEFAULT_MODEL) -> list[dict[str, Any]]:
    """[{s, e, w, p}] for a media file, in its own clock.

    tools/align_words.py's settings (no prompt, VAD, beam 5) with two
    differences, both for REPEATABILITY: temperature 0 only (faster-whisper's
    default falls back to SAMPLING at 0.2-1.0 when a window looks unsure, so
    two runs on the same audio could time and punctuate words differently -
    seen 2026-09-28 on 06RuZWBg1EM), and no conditioning on the previous
    window's text."""
    m, _dev = model(size)
    segs, _info = m.transcribe(str(media), language="en", word_timestamps=True, vad_filter=True,
                               beam_size=5, initial_prompt=None, temperature=0.0,
                               condition_on_previous_text=False)
    words = []
    for s in segs:
        for w in (s.words or []):
            tok = w.word.strip()
            if tok:
                words.append({"s": round(float(w.start), 3), "e": round(float(w.end), 3),
                              "w": tok, "p": round(float(w.probability), 3)})
    return words


def extract_audio(source: Path, start_s: float, dur_s: float, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, start_s):.3f}", "-t", f"{dur_s:.3f}",
                    "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(out)], check=True, timeout=600)
    return out


def match(words: Sequence[Any], idx: Sequence[int], heard: Sequence[dict[str, Any]]) -> dict[int, tuple[float, float]]:
    """Caption word index -> (start, end) from the aligner's words, matched by
    text in order (difflib over the flattened tokens)."""
    a_tok, a_own = [], []
    for i in idx:
        for n in _ntok(strip_caption_artifact(words[i].w)):
            a_tok.append(n)
            a_own.append(i)
    b_tok, b_own = [], []
    for j, h in enumerate(heard):
        for n in _ntok(h["w"]):
            b_tok.append(n)
            b_own.append(j)
    spans: dict[int, list[tuple[float, float]]] = {}
    ends: dict[int, bool] = {}
    for tag, i0, i1, j0, j1 in SequenceMatcher(None, a_tok, b_tok, autojunk=False).get_opcodes():
        if tag != "equal":
            continue
        for p, q in zip(range(i0, i1), range(j0, j1)):
            h = heard[b_own[q]]
            spans.setdefault(a_own[p], []).append((float(h["s"]), float(h["e"])))
            ends[a_own[p]] = ends_sentence(str(h["w"]))
    out: dict[int, tuple[float, float]] = {}
    for i in idx:
        toks = _ntok(strip_caption_artifact(words[i].w))
        got = spans.get(i) or []
        # the word's FIRST token must be matched for its start to be measured
        if toks and got and len(got) >= max(1, len(toks) // 2):
            out[i] = (min(s for s, _e in got), max(e for _s, e in got), ends.get(i, False))
    return out


def apply(words: Sequence[Any], idx: Sequence[int], matched: dict[int, tuple[float, float]],
          min_match: float = 0.5) -> tuple[list[AWord], dict[str, Any]]:
    """The full word list with measured times inside `idx` (see module doc)."""
    import statistics
    idx = list(idx)
    spoken = [i for i in idx if _ntok(strip_caption_artifact(words[i].w))]
    deltas = {i: matched[i][0] - float(words[i].t) for i in matched}
    rate = len(matched) / max(1, len(spoken))
    summary: dict[str, Any] = {"words": len(spoken), "matched": len(matched), "match_rate": round(rate, 3)}
    if deltas:
        ds = sorted(deltas.values())
        summary.update(median_delta_s=round(statistics.median(ds), 3),
                       p95_abs_delta_s=round(sorted(abs(d) for d in ds)[min(len(ds) - 1, int(0.95 * len(ds)))], 3),
                       max_abs_delta_s=round(max(abs(d) for d in ds), 3))
    # words outside the region were never listened to: not "unheard" - except
    # words heard before they got here (hearing_asr), which keep what they are
    out = [_kept(w) if pre_aligned(w) else AWord(float(w.t), w.w, getattr(w, "e", None), measured=False)
           for w in words]
    if rate < min_match:
        off = statistics.median(deltas.values()) if len(deltas) >= 10 else 0.0
        for i in idx:
            out[i] = AWord(float(words[i].t) + off, words[i].w, None, False)
        summary.update(method=f"per-stream offset {off:+.3f} s (only {rate:.0%} of words matched the aligner)",
                       fallback=True)
    else:
        mids = sorted(deltas)
        for i in idx:
            if i in matched:
                s, e = matched[i][0], matched[i][1]
                sent_end = bool(matched[i][2]) if len(matched[i]) > 2 else False
                out[i] = AWord(s, words[i].w, max(e, s + 0.04), True, sent_end)
                continue
            # local offset: the median of the nearest matched neighbours
            near = sorted(mids, key=lambda j: abs(j - i))[:6]
            off = statistics.median(deltas[j] for j in near) if near else 0.0
            out[i] = AWord(float(words[i].t) + off, words[i].w, None, False)
        summary.update(method="faster-whisper word timestamps on the source audio, matched to the caption words",
                       fallback=False)
    # keep the stream chronological (a matched neighbour can overtake by a hair)
    for k in range(1, len(out)):
        if out[k].t < out[k - 1].t:
            out[k].t = out[k - 1].t + 0.001
            if out[k].e is not None and out[k].e <= out[k].t:
                out[k].e = out[k].t + 0.04
    return out, summary


def _kept(w: Any) -> AWord:
    """A copy of a word hearing_asr listened for, every field kept."""
    e = getattr(w, "e", None)
    return AWord(float(w.t), str(w.w), None if e is None else float(e), bool(getattr(w, "aligned", False)),
                 bool(getattr(w, "sent_end", False)), bool(getattr(w, "measured", True)),
                 bool(getattr(w, "turn_hint", False)), True)


def align_region(source: Path, offset: float, words: Sequence[Any], region: tuple[float, float],
                 work_dir: Path, size: str = DEFAULT_MODEL) -> tuple[list[AWord], dict[str, Any]]:
    """Measured word times for every caption word inside `region` (source
    seconds). Returns (all words, summary).

    Words hearing_asr already listened for (pre_aligned) are kept as they
    are; when the region holds nothing else, no audio is extracted and no
    model runs."""
    a, b = float(region[0]), float(region[1])
    inside = [i for i, w in enumerate(words) if a <= float(w.t) <= b]
    idx = [i for i in inside if not pre_aligned(words[i])]
    if not idx:
        n = sum(1 for i in inside if _ntok(strip_caption_artifact(words[i].w)))
        return [_kept(w) if pre_aligned(w) else AWord(float(w.t), w.w, getattr(w, "e", None), measured=False)
                for w in words], {
            "words": n, "matched": n, "match_rate": 1.0 if n else 0.0, "median_delta_s": 0.0,
            "p95_abs_delta_s": 0.0, "max_abs_delta_s": 0.0, "fallback": False, "pre_aligned": len(inside),
            "method": "words heard on the source audio by the hearing ASR (hearing_asr); not re-aligned",
            "region": [round(a, 3), round(b, 3)], "aligner": "none (words already measured)", "aligner_words": 0}
    wav = extract_audio(source, a - offset, b - a, Path(work_dir) / "align_region.wav")
    heard = [dict(h, s=float(h["s"]) + a, e=float(h["e"]) + a) for h in align_media(wav, size)]
    # matched over EVERY word of the region, so the words already heard
    # anchor the few that are not (2026-09-29: a lone caption "all" matched
    # freely took an aligner "all" a minute later, and keeping the stream
    # chronological then pushed every word in between past it)
    wanted = set(idx)
    matched = {i: v for i, v in match(words, inside, heard).items() if i in wanted}
    out, summary = apply(words, idx, matched)
    summary.update(region=[round(a, 3), round(b, 3)], aligner=f"faster-whisper {size}",
                   aligner_words=len(heard), pre_aligned=len(inside) - len(idx))
    try:
        wav.unlink()
    except OSError:
        pass
    return out, summary
