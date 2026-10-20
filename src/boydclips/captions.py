# -*- coding: utf-8 -*-
"""Kinetic captions for SHORTS_EDITOR_V2.

Nathan, 2026-09-06 (fifth and sixth pass): premium short-form kinetic
captions, not subtitles — and captions for MEANING, not for every
disfluency. The rules, which this module makes structural:

    ONE LINE ONLY      every phrase fits one line at the configured font; a
                       phrase that does not fit is SPLIT, never wrapped and
                       never shrunk (widths MEASURED with the font file);
    SPEAKER PURITY     a phrase never holds words from two speakers — the
                       verified speaker label is an INPUT constraint: phrases
                       are planned inside one speaker run at a time, so a
                       cross-speaker card cannot be produced;
    DISPLAY CLEANUP    the audio is untouched; the caption text may omit
                       purely non-semantic disfluencies — fillers (um, uh),
                       immediate accidental repetitions ("I I"), restarts
                       ("I just I don't" → "I just don't"), a trailing
                       abandoned fragment that ends in a verbal stumble —
                       and never negation, numbers, names, admissions,
                       denials or intentional emphasis. Every displayed word
                       maps back to its source word (the AUDIT); nothing is
                       invented;
    CHUNK BUILD        a phrase is revealed in 1–3 natural micro-phrases,
                       not word by word; the newly revealed chunk is warm
                       yellow with one short pop-in (88 → 105 → 100 %,
                       ~110 ms), earlier text is white and never moves;
                       about 1–2 visual changes per second on average;
    CLEAR              a completed phrase holds briefly and clears before
                       the next thought; at a speaker change the old text is
                       gone and the new speaker starts from empty;
    READABLE PHRASES   2–5 words typically, semantic units first, no
                       dangling glue ends (to / that / because / and / the /
                       a subject pronoun) unless the delivery pauses there.

THE AUTHORITATIVE WORD STREAM: kept words + final output timestamps +
verified speaker (`shorts_editor.word_stream_for`) → display cleanup with
audit → speaker runs → phrase breaks → reveal chunks → ASS.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Sequence

from .censor import censor
from .render import strip_caption_artifact

RULESET = "CAPTIONS_V3_KINETIC"

# ---------------------------------------------------------------- lexicons

NEVER_SPLIT: set[tuple[str, str]] = {
    ("judge", "boyd"), ("your", "honor"), ("your", "honour"), ("yes", "ma'am"), ("no", "ma'am"),
    ("yes", "sir"), ("no", "sir"), ("yes", "judge"), ("no", "judge"), ("ms", "jimenez"),
}
# verb + particle: "BROUGHT | BACK" is not a phrase boundary
_PARTICLE_VERBS = {
    ("bring", "brought", "come", "came", "go", "went", "get", "got", "sent", "send", "take", "took"): ("back", "in", "out", "away"),
    ("show", "showed", "pick", "picked", "set", "give", "gave", "lock", "locked", "mess", "messed", "screw", "screwed",
     "end", "ended", "wake", "woke", "sign", "signed", "stand", "stood", "shut", "hold", "held", "make", "made", "grow", "grew"): ("up",),
    ("figure", "figured", "find", "found", "get", "got", "turn", "turned", "throw", "threw", "walk", "walked", "run", "ran"): ("out", "in", "away", "off", "over"),
    ("sit", "sat", "calm", "settle", "settled", "turn", "turned"): ("down",),
}
for _verbs, _parts in _PARTICLE_VERBS.items():
    for _v in _verbs:
        for _p in _parts:
            NEVER_SPLIT.add((_v, _p))
AUXILIARIES = {
    "am", "is", "are", "was", "were", "be", "been", "being", "do", "does", "did", "don't", "doesn't",
    "didn't", "have", "has", "had", "haven't", "hasn't", "hadn't", "can", "can't", "cannot", "could",
    "couldn't", "will", "won't", "would", "wouldn't", "should", "shouldn't", "shall", "may", "might",
    "must", "gonna", "gotta", "wanna", "ain't", "wasn't", "weren't", "isn't", "aren't", "i'm", "you're",
    "he's", "she's", "we're", "they're", "i've", "you've", "we've", "they've", "i'd", "you'd", "i'll",
    "you'll", "we'll", "they'll", "that's", "there's", "it's", "let",
}
ARTICLES = {"a", "an", "the", "this", "that", "these", "those", "my", "your", "his", "her", "our",
            "their", "its", "some", "any", "every", "each", "no"}
PREPOSITIONS = {"on", "in", "at", "to", "for", "of", "with", "from", "by", "into", "about", "under",
                "over", "without", "before", "after", "through", "against", "between", "toward", "towards",
                "during", "until", "upon", "onto"}
SUBJECT_PRONOUNS = {"i", "you", "we", "they", "he", "she", "it"}
ALWAYS_SUBJECT = {"i", "we", "they", "he", "she"}
CLAUSE_OPENERS = {"and", "but", "so", "if", "when", "because", "that", "or", "then", "while", "unless", "until", "why", "how", "what", "where"}
GLUE_END = {"the", "and", "to", "of", "for", "because", "that", "a", "an", "or", "but", "with", "in",
            "on", "at", "my", "your", "his", "her", "their", "our", "so", "if", "when", "as", "than", "very",
            "who", "which", "while", "unless", "until"} | SUBJECT_PRONOUNS
PHRASE_OPENERS = {"that", "because", "but", "and", "so", "when", "which", "who", "if", "then", "well",
                  "now", "okay", "all", "guess", "why", "how", "what", "where", "unless", "until", "while"}
FUNCTION_WORDS = (AUXILIARIES | ARTICLES | PREPOSITIONS | GLUE_END | SUBJECT_PRONOUNS
                  | {"me", "him", "them", "us", "there", "here", "just", "well", "okay", "yeah", "no", "yes",
                     "not", "then", "really", "even", "like", "oh", "all", "any", "it's", "that's"})
FILLER_TOKEN = re.compile(r"^(um+|uh+|uh-huh|mm+|hmm+|er+|ah+|huh)[,.!?]*$", re.I)
RESTART_PRONOUNS = {"i", "you", "we", "they", "he", "she", "it", "my", "the", "i'm", "we're", "you're", "and"}
MIN_VISIBLE_S = 0.25       # a card shorter than this cannot be read (mother run 3: "I MEAN" for 0.12 s)
REPORTING_VERBS = {"say", "says", "said", "tell", "tells", "told",
                   # verbs that take a whole clause: "I mean I said no contest", "I think I did" - the second
                   # pronoun is that clause's subject, not a restart (mother repair, 2026-10-07)
                   "mean", "think", "guess", "know", "believe", "feel", "suppose", "hope", "swear", "thought"}
EMPHASIS_KEEP = {"no", "yes", "never", "not", "right", "wrong", "yeah"}      # repeated as an ANSWER = emphasis
# NEGATION SAFETY (Nathan, 2026-09-06): semantic negation is protected. No
# rule removes an isolated negation as a stutter or duplicate; a negation
# leaves the display only inside a WHOLE abandoned fragment (see
# clean_disfluencies) or as the earlier copy of an exact repeated n-gram whose
# kept copy carries the same negation ("I don't I don't have" -> "I don't have").
NEGATIONS = {"no", "not", "don't", "didn't", "doesn't", "wasn't", "weren't", "can't", "cannot", "couldn't", "won't",
             "wouldn't", "shouldn't", "isn't", "aren't", "ain't", "hasn't", "haven't", "hadn't", "never", "nothing",
             "nobody", "none", "nowhere", "neither", "nor", "mustn't", "needn't", "daren't"}
# a trailing fragment may only be omitted whole when it HANGS OFF the completed
# statement: it opens with a connector, not with a subject or a negation
FRAGMENT_OPENERS = {"to", "that", "and", "but", "or", "because", "so", "if", "when", "the", "a", "an", "which", "who",
                    "then", "of", "for", "with", "in", "on", "at", "from", "by", "about", "into", "like", "as"}
STUMBLE_ENDINGS = {"no", "yeah", "okay", "well", "um", "uh", "like", "so"}
TERMINAL = (".", "!", "?")
ANY_PUNCT = (".", ",", "!", "?", ";", ":", "…")
ABBREVIATIONS = {"mr.", "mrs.", "ms.", "dr.", "jr.", "sr.", "st.", "vs.", "no.", "hon.", "esq.", "inc.", "co."}
_NUMBER = re.compile(r"^\$?\d[\d,.]*%?$")
NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
                "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million",
                "first", "second", "third", "fourth", "fifth", "once", "twice", "half", "dozen"}

DEFAULTS: dict[str, Any] = {
    "preset": "kinetic_chunk",
    "mode": "kinetic",           # kinetic | static | karaoke (colour only)
    "primary_color": "&H00FFFFFF",
    "active_color": "&H003FD2FF",
    "font": "Anton",
    "font_size": 96,             # visual polish 2026-09-06: 84 -> 96 (+14 % cap height); wider phrases split, never shrink
    "canvas_w": 1080,
    "safe_width": 980,           # 1080 - 2 x 50 side margins; measured advance width must fit
    "outline": 6,
    "shadow": 2,
    "rail_x": 540,
    "rail_y": 960,
    "target_words": 4.0,
    "min_words": 2,
    "max_words": 6,
    "hard_max_words": 7,
    "min_phrase_s": 0.5,
    "max_phrase_s": 3.5,
    "pause_break_s": 0.35,
    "hold_s": 1.0,
    "gap_ms": 60,
    "pop_ms": 110,               # the whole entrance
    "pop_from": 92,              # eased overshoot: 92 % -> 106 % at pop_rise_ms -> 100 % at pop_ms
    "pop_peak": 106,
    "pop_rise_ms": 55,
    "pop_fade_ms": 60,           # opacity 0 -> 100 % over the first 60 ms of the new chunk
    "ease_rise": 0.6,            # \t accel < 1 = ease-out (fast start, soft landing on the overshoot)
    "ease_settle": 1.3,          # \t accel > 1 = ease-in into the rest size (no bounce)
    "ease_fade": 0.7,
    "max_chunks": 3,             # reveal steps per phrase
    "min_chunk_words": 2,
    "density_target": 1.5,       # visual changes per second the chunking aims at
    "density_max": 2.5,          # QC ceiling on the clip average
    "clean_disfluencies": True,
    "uppercase": True,
    "speaker_colors": {},
    # 2026-09-28 (spec/SPEC.md §4): 2-4 word cards and NO one-word fallback
    # cards, except a genuinely lone word (see _single_ok). Off by default so
    # the historical kinetic presets keep their behaviour; the live preset and
    # config turn it on.
    "forbid_single_word_cards": False,
    "lone_pause_s": 1.0,
    # Where each speaker's card sits. The live config (spec §4) maps the
    # defendant ABOVE the split (bottom-anchored) and Boyd BELOW it
    # (top-anchored); empty = every card straddles the seam (the historical
    # kinetic rail). An unattributed card always straddles it.
    "side_by_speaker": {},
    "side_gap_px": 16,
    # Fill colour of a seam card in a sided layout (a speaker who is not in
    # either tile); empty = the primary colour.
    "seam_color": "",
    # Seconds added to every karaoke word start (a highlight a hair late is
    # invisible; one a hair early shows a word before it is said).
    "reveal_lag_s": 0.0,
    # CAPTIONS 2.0 (2026-10-05, Nathan picked mockup C "ours, upgraded"):
    # "smart" adds punch words, loudness pops and speaker tags on top of the
    # karaoke rail (see smart_pass); "classic" is the 2026-09-28 rail exactly.
    # Nested knobs are merged over SMART_DEFAULTS by smart_cfg().
    "style": "classic",
    # "glide" (Nathan 2026-10-05): the line glides in as one piece, the red slides word to word, no pops
    # (render.smart_card_events); "" keeps the earlier motion.
    "motion": "",
    "punch": {},
    "loudness": {},
    "speaker_tag": {},
    # Display-index spans [a, b) of chosen punch phrases; set by smart_pass
    # only, so the phrase planner never splits a punch phrase across cards.
    "punch_spans": [],
}
FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"

# Named choices keep timing, the divider rail and face-safe layout unchanged.
# Only typography, phrase density and reveal treatment vary.
CAPTION_STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "kinetic_chunk": {},
    "clean_phrase": {
        # spec/SPEC.md §4 (2026-09-28): 2-4 word cards, no one-word fallback.
        "mode": "static", "font": "Anton", "font_size": 82,
        "target_words": 3.0, "min_words": 2, "max_words": 4,
        "hard_max_words": 4, "max_chunks": 1, "density_target": 0.55,
        "forbid_single_word_cards": True,
        "speaker_colors": {"boyd": "&H00FFFFFF", "defendant": "&H003FD2FF"},
    },
    "bold_phrase": {
        "mode": "static", "font": "Anton", "font_size": 100,
        "target_words": 4.0, "min_words": 2, "max_words": 6,
        "hard_max_words": 7, "max_chunks": 1, "density_target": 0.7,
        "speaker_colors": {"boyd": "&H00FFFFFF", "defendant": "&H003FD2FF"},
    },
}


def _cfg(style: dict[str, Any] | None) -> dict[str, Any]:
    requested = str((style or {}).get("preset", DEFAULTS["preset"]))
    if requested not in CAPTION_STYLE_PRESETS:
        raise ValueError(f"unknown caption preset: {requested}")
    out = copy.deepcopy(DEFAULTS)
    out.update(copy.deepcopy(CAPTION_STYLE_PRESETS[requested]))
    for k, v in (style or {}).items():
        if k in out and v is not None:
            out[k] = copy.deepcopy(v)
    out["preset"] = requested
    return out


def resolve_style(style: dict[str, Any] | None = None) -> dict[str, Any]:
    """Public resolved style used by planning and ASS rendering."""
    return _cfg(style)


def _norm(w: str) -> str:
    return w.strip().strip('.,!?";:“”\'()').lower()


def _ends_terminal(w: str) -> bool:
    core = w.rstrip('"”\')')
    if core.lower() in ABBREVIATIONS:
        return False
    return core.endswith(TERMINAL)


def _ends_punct(w: str) -> bool:
    return w.rstrip('"”\')').endswith(ANY_PUNCT)


# ---------------------------------------------------------------- the word stream


# A token that is only the tail of a contraction the aligner split off its word.
_CONTRACTION_TAIL = re.compile(r"^['’](?:all|am|s|t|re|ve|ll|d|m)[.,!?;:\"]*$", re.IGNORECASE)


def normalize_stream(words: Sequence[Any]) -> list[dict[str, Any]]:
    """Accept [(t, w)] tuples or stream dicts; return stream dicts with
    `i` (source index), `t` (output seconds), `w` (raw token), `speaker`."""
    out: list[dict[str, Any]] = []
    for k, x in enumerate(words):
        if isinstance(x, dict):
            out.append({**x, "i": x.get("i", k), "t": float(x["t"]), "w": str(x["w"]),
                        "speaker": x.get("speaker"), "src_t": x.get("src_t"), "src": list(x.get("src", [x.get("i", k)])),
                        "speaker_original": x.get("speaker_original",x.get("speaker")),
                        "speaker_status": x.get("speaker_status","attributed_unverified"),
                        "pos": [k]})
            if x.get("e") is not None:
                out[-1]["e"] = float(x["e"])          # the word's measured end (clean_disfluencies 1b)
            if x.get("tx_t") is not None:
                out[-1]["tx_t"] = float(x["tx_t"])    # the transcript's own time, before any snap
            out[-1]["source_word_provenance"] = list(x.get("source_word_provenance") or [{
                k:x.get(k) for k in ("i","src_t","tx_t","t","e","w","probability","aligned",
                                      "speaker","speaker_status","source_proof","caption_corrections")}])
        else:
            t, w = x[0], x[1]
            out.append({"i": k, "t": float(t), "w": str(w), "speaker": None, "src_t": None, "src": [k], "pos": [k]})
        # The aligner can return a hyphenated word as two tokens ("self" "-defense."): a caption then split it
        # across two cards and left "-DEFENSE." alone under the end card (poll-worker Short, 2026-10-04).
        # The same split for a contraction ("y" "'all", "ma" "'am."): joined with a space it read
        # "Y 'ALL" / "MA 'AM" (target and games Shorts, 2026-10-07).
        if (len(out) > 1 and (out[-1]["w"].startswith("-") and len(out[-1]["w"]) > 1
                              or _CONTRACTION_TAIL.match(out[-1]["w"]))
                and out[-1]["speaker"] == out[-2]["speaker"] and not _ends_punct(out[-2]["w"])):
            tail = out.pop()
            out[-1]["w"] += tail["w"]
            out[-1]["src"] = out[-1]["src"] + tail["src"]
            out[-1]["pos"] = out[-1]["pos"] + tail["pos"]
            out[-1]["source_word_provenance"] = out[-1].get("source_word_provenance",[]) + tail.get("source_word_provenance",[])
            probabilities=[v for v in (out[-1].get("probability"),tail.get("probability")) if isinstance(v,(int,float))]
            if probabilities:out[-1]["probability"]=min(probabilities)
            if tail.get("e") is not None:
                out[-1]["e"] = tail["e"]
    # A lone word labelled with the previous speaker but separated from that speaker's last word by a
    # pause, and starting with the next speaker's turn, belongs to the next speaker: the defendant's "I"
    # of "I mean" (2 s after Boyd's "...your mother", same instant as "mean") read "YOUR MOTHER I"
    # on Boyd's card (mother repair, 2026-10-07).
    for k in range(1, len(out) - 1):
        x, prev, nxt = out[k], out[k - 1], out[k + 1]
        spk, other = x.get("speaker"), nxt.get("speaker")
        if (spk and other and spk != other and prev.get("speaker") == spk and "unknown" not in (spk, other)
                and float(x["t"]) - float(prev.get("e", prev["t"])) >= 0.8
                and float(nxt["t"]) - float(x["t"]) <= 0.15):
            x["speaker"] = other
            x["speaker_status"] = "inferred_context"
    # A run of "unknown" words (no evidence either way) inside someone's sentence takes that speaker: the
    # stutter "it / was it was it was / uh / rejected" flickered unknown/other and left lone "IT" and
    # "REJECTED" cards (burrito repair run 4, 2026-10-07). Backward first - it continues the turn - unless
    # that word ended a sentence; else forward. Only across a gap of 0.6 s or less.
    def _end(w: dict[str, Any]) -> float:
        return float(w.get("e", w["t"]))
    k = 0
    while k < len(out):
        if out[k].get("speaker") != "unknown":
            k += 1
            continue
        j = k
        while j + 1 < len(out) and out[j + 1].get("speaker") == "unknown":
            j += 1
        prev = out[k - 1] if k > 0 else None
        nxt = out[j + 1] if j + 1 < len(out) else None
        take = None
        if (prev is not None and prev.get("speaker") and not _ends_punct(prev["w"])
                and float(out[k]["t"]) - _end(prev) <= 0.6):
            take = prev["speaker"]
        elif nxt is not None and nxt.get("speaker") and float(nxt["t"]) - _end(out[j]) <= 0.6:
            take = nxt["speaker"]
        if take and take != "unknown":
            for m in range(k, j + 1):
                out[m]["speaker"] = take
                out[m]["speaker_status"] = "inferred_context"
        k = j + 1
    return out


def stream_positions(hard_breaks: Sequence[int] | None, stream: Sequence[dict[str, Any]]) -> list[int]:
    """Cut positions in the caller's word list -> positions in normalize_stream's output. A merged word
    ("y" + "'all", "self" + "-defense.") shortens the stream, and every cut after it used to land one word
    late: "TEXT. REGARDS" ran across the cut at 47 s (burrito repair run 3, 2026-10-07)."""
    where = {p: idx for idx, x in enumerate(stream) for p in x.get("pos", [])}
    if not where:
        return [int(h) for h in hard_breaks or []]
    return sorted({where[int(h)] for h in hard_breaks or [] if int(h) in where})


def apply_word_fixes(stream: Sequence[dict[str, Any]], fixes: Any) -> tuple[list[dict[str, Any]], list[dict]]:
    """Reviewed caption corrections (case_overrides.json "word_fixes": [[source_s, heard, corrected, reason]]):
    the caption word heard at source_s (within 0.15 s, same word) is shown as `corrected`; the audio is
    untouched. Applied after the caption proof, so the proofreader cannot veto a reviewed entry (robbery,
    2026-10-08: "I have no excuse" - four large-v3 decodes and the spectrogram say singular). Every entry
    is reported, matched or not; a fix that finds no word is `applied: False`."""
    out = [dict(x) for x in stream]
    report: list[dict] = []
    for row in fixes or []:
        t, heard, corrected, reason = float(row[0]), str(row[1]), str(row[2]), str(row[3] if len(row) > 3 else "")
        hit = None
        for x in out:
            at = x.get("tx_t", x.get("src_t"))
            if at is not None and abs(float(at) - t) <= 0.15 and _norm(x["w"]) == _norm(heard):
                hit = x
                break
        if hit is not None:
            hit.setdefault("caption_corrections",[]).append({"source_s":t,"heard":heard,"corrected":corrected,"reason":reason})
            tail = re.search(r"[.,?!;:]*$", hit["w"]).group(0)
            hit["w"] = corrected if re.search(r"[.,?!;:]$", corrected) else corrected + tail
        report.append({"source_s": t, "heard": heard, "corrected": corrected, "reason": reason,
                       "applied": hit is not None})
    return out, report


def display_tokens(stream: Sequence[dict[str, Any]], upper: bool = True) -> list[str]:
    """What each word looks like on screen: artifacts stripped, censored
    (CONTENT_SPEC §9), cased. Never paraphrased."""
    out = []
    for x in stream:
        tok = censor(strip_caption_artifact(x["w"]).strip())
        out.append(tok.upper() if upper else tok)
    return out


def speaker_runs(stream: Sequence[dict[str, Any]]) -> list[tuple[int, int, Any]]:
    """[(start, end, speaker)] - maximal runs of one assigned speaker label.
    Hard boundaries: no phrase is ever planned across them."""
    runs: list[tuple[int, int, Any]] = []
    for k, x in enumerate(stream):
        spk = x.get("speaker")
        if runs and runs[-1][2] == spk:
            runs[-1] = (runs[-1][0], k + 1, spk)
        else:
            runs.append((k, k + 1, spk))
    return runs


# ---------------------------------------------------------------- display cleanup (audited)


def _is_content(tok: str) -> bool:
    n = _norm(tok)
    if not n:
        return False
    if _NUMBER.match(n) or n in NUMBER_WORDS:
        return True
    if n in FUNCTION_WORDS or FILLER_TOKEN.match(n):
        return False
    return True


def _is_name(stream: Sequence[dict[str, Any]], k: int) -> bool:
    """A capitalised token that is not sentence-initial reads as a name."""
    w = strip_caption_artifact(stream[k]["w"]).strip()
    if not w or not w[0].isupper() or _norm(w) in ("i", "i'm", "i've", "i'd", "i'll"):
        return False
    if _norm(w) in FUNCTION_WORDS or _norm(w) in EMPHASIS_KEEP or FILLER_TOKEN.match(w):
        return False                      # "didn't No, no." — the ASR capitalises a stumble, that is not a name
    if k == 0 or _ends_terminal(stream[k - 1]["w"]) or stream[k - 1].get("speaker") != stream[k].get("speaker"):
        return False
    return True


def clean_disfluencies(stream: Sequence[dict[str, Any]], style: dict[str, Any] | None = None
                       ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Conservative DISPLAY-ONLY cleanup of the word stream. Returns
    (display_stream, audit). The audio is untouched; every displayed word
    keeps its source index in `src`; every omitted word is listed with a
    reason. Rules, per speaker run, never across one:

      filler              um / uh / er / mm …
      repeat              an immediate exact repetition of 1–3 words keeps the
                          completed (later) occurrence — never numbers or
                          names, and never "no"/"yes"/"never"/"not" when they
                          open an answer (that is emphasis: "No, no, I didn't")
      restart             "I just I don't" → "I just don't": a subject pronoun
                          restarting within two words, except after a reporting
                          verb ("he said he was leaving" keeps both subjects)
      abandoned_fragment  a trailing fragment at the END of a speaker run —
                          mid-sentence, 2–6 function words, no content word,
                          opening with a connector (to / that / and / because
                          …), ending in a verbal stumble ("… to that I didn't
                          no, no.") — is not a proposition; omitted WHOLE, the
                          original words and any negation inside recorded in
                          the audit. A tail that opens with a subject or a
                          negation ("no, I didn't") is an answer and stays.

    Negation safety: a negation token is never removed by the filler,
    restart or single-word repeat rules; "I didn't do it" cannot become
    "I did it", "No, I didn't" cannot lose its negation. Enforced by the
    rules and re-checked at the end (a violation restores the word).
    """
    cfg = _cfg(style)
    src = normalize_stream(stream)
    n = len(src)
    keep = [True] * n
    reason: list[str | None] = [None] * n
    note: list[str] = [""] * n
    if not cfg.get("clean_disfluencies", True):
        display = [dict(x, src=[x["i"]]) for x in src]
        audit = [{"i": x["i"], "w": x["w"], "kept": True, "reason": None, "note": ""} for x in src]
        return display, audit
    for lo, hi, _spk in speaker_runs(src):
        # 1. fillers
        for k in range(lo, hi):
            if FILLER_TOKEN.match(strip_caption_artifact(src[k]["w"]).strip() or "x"):
                keep[k], reason[k] = False, "filler"

        # 1b. caption words stacked on one instant: three or more words stamped within 0.02 s of each other were
        # guessed by the auto-captions, not timed speech (QfKjHJ1A4KM:8605 "I I'm didn't like" flashed for a quarter
        # second in the poll-worker opening, 2026-10-05). Omitted whole, like an abandoned fragment.
        k = lo
        while k < hi:
            j = k
            while j + 1 < hi and abs(src[j + 1]["t"] - src[k]["t"]) <= 0.02:
                j += 1
            ends = [src[m].get("e") for m in range(k, j + 1)]
            nxt = src[j + 1]["t"] if j + 1 < hi else None
            # ... unless the group is timed speech the aligner gave one start: every word has its own
            # measured end, rising, and the last runs into the next word ("i have no" + "excuses", robbery
            # repair 2026-10-07: "EXCUSES" alone lost the reply). Those words stay, each starting where the
            # previous one ends.
            spoken = (j - k + 1 >= 3 and all(e is not None for e in ends)
                      and all(float(b) > float(a) + 0.02 for a, b in zip(ends, ends[1:]))
                      and float(ends[0]) > src[k]["t"] + 0.02
                      and nxt is not None and float(ends[-1]) >= float(nxt) - 0.1)
            # ...or the aligner heard them at different SOURCE times and only the output clock squashed
            # them onto one instant (games 2026-10-07: "I JUST WENT", source 3818.50-3818.93)
            srcs = [src[m].get("tx_t", src[m].get("src_t")) for m in range(k, j + 1)]
            if (not spoken and j - k + 1 >= 3 and all(x is not None for x in srcs)
                    and max(map(float, srcs)) - min(map(float, srcs)) >= 0.1 and nxt is not None):
                spoken = True
                ends = [src[k]["t"] + (float(nxt) - src[k]["t"]) * (m - k + 1) / (j - k + 2)
                        for m in range(k, j + 1)]
            if spoken:
                for m in range(k + 1, j + 1):
                    src[m]["t"] = round(min(float(ends[m - k - 1]), float(nxt) - 0.001 * (j + 1 - m)), 3)
            elif j - k + 1 >= 3:
                original = " ".join(src[m]["w"] for m in range(k, j + 1))
                negs = [src[m]["w"] for m in range(k, j + 1) if _norm(src[m]["w"]) in NEGATIONS]
                for m in range(k, j + 1):
                    if keep[m]:
                        keep[m], reason[m] = False, "stacked"
                        note[m] = (f"{j - k + 1} words on one instant, original: {original!r}"
                                   + (f"; negation inside: {negs}" if negs else ""))
            k = j + 1
        # 1c. a lone letter before a word that starts with it is a stutter: "c campaign" -> "campaign" (same Short)
        for k in range(lo, hi - 1):
            a, b = _norm(src[k]["w"]), _norm(src[k + 1]["w"])
            if keep[k] and len(a) == 1 and a.isalpha() and a not in ("a", "i") and len(b) > 1 and b.startswith(a):
                keep[k], reason[k], note[k] = False, "stutter", f"before {src[k + 1]['w']!r}"

        def alive() -> list[int]:
            return [k for k in range(lo, hi) if keep[k]]

        # 2. immediate repeats of 1-3 words (keep the completed, later one)
        changed = True
        passes = 0
        while changed and passes < 4:
            changed = False
            passes += 1
            ids = alive()
            toks = [_norm(src[k]["w"]) for k in ids]
            for size in (3, 2, 1):
                p = 0
                while p + 2 * size <= len(ids):
                    if toks[p:p + size] == toks[p + size:p + 2 * size] and all(toks[p:p + size]):
                        first = ids[p:p + size]
                        protected = False
                        for k in first:
                            nn = _norm(src[k]["w"])
                            if _NUMBER.match(nn) or nn in NUMBER_WORDS or _is_name(src, k):
                                protected = True      # numbers and names are never collapsed
                            if size == 1 and (nn in EMPHASIS_KEEP or nn in NEGATIONS):
                                protected = True      # "no, no" / "never never": an isolated negation is never a duplicate
                        if not protected:
                            for k in first:
                                keep[k], reason[k] = False, "repeat"
                                note[k] = f"kept the later {' '.join(src[j]['w'] for j in ids[p + size:p + 2 * size])!r}"
                            changed = True
                            break
                    p += 1
                if changed:
                    break
        # 3. pronoun restart: "I just I don't" -> "I just don't"
        ids = alive()
        for q in range(2, len(ids)):
            a, b, c = ids[q - 2], ids[q - 1], ids[q]
            mid = _norm(src[b]["w"])
            if keep[c] and _norm(src[c]["w"]) == _norm(src[a]["w"]) and _norm(src[c]["w"]) in RESTART_PRONOUNS \
                    and not _ends_punct(src[b]["w"]) and mid not in RESTART_PRONOUNS \
                    and mid not in AUXILIARIES and mid not in NEGATIONS \
                    and mid not in REPORTING_VERBS:      # a quoted/reported clause needs its own subject
                keep[c], reason[c] = False, "restart"
                note[c] = f"restart of {src[a]['w']!r} after {src[b]['w']!r}"
        # 4. abandoned trailing fragment at the end of the run
        ids = alive()
        if len(ids) >= 4:
            tail: list[int] = []
            for k in reversed(ids):
                if _is_content(src[k]["w"]) or _is_name(src, k):
                    break
                tail.insert(0, k)
            if 2 <= len(tail) <= 6 and len(tail) < len(ids):
                before = ids[len(ids) - len(tail) - 1]
                first_norm = _norm(src[tail[0]]["w"])
                last_norm = _norm(src[tail[-1]]["w"])
                mid_sentence = not _ends_terminal(src[before]["w"])          # 1. incomplete: hangs off the statement
                stumble = last_norm in STUMBLE_ENDINGS                          # 1. garbled: ends in a verbal stumble
                hangs_off = first_norm in FRAGMENT_OPENERS                      # 3. the completed statement before it is intact
                complete_before = _is_content(src[before]["w"]) or _is_name(src, before)
                # 2. no proposition: no content word (checked by the tail scan) and no answer-like opening
                if mid_sentence and stumble and hangs_off and complete_before:
                    original = " ".join(src[j]["w"] for j in tail)
                    negs = [src[k]["w"] for k in tail if _norm(src[k]["w"]) in NEGATIONS]
                    for k in tail:
                        keep[k], reason[k] = False, "abandoned_fragment"
                        note[k] = f"whole fragment omitted, original: {original!r}" + (f"; negation inside: {negs}" if negs else "")
        # negation safety re-check: a negation may leave only inside a whole
        # fragment or as the earlier copy of an exact repeat (its twin kept)
        for k in range(lo, hi):
            if keep[k] or _norm(src[k]["w"]) not in NEGATIONS:
                continue
            if reason[k] in ("abandoned_fragment", "stacked"):
                continue
            if reason[k] == "repeat":
                nn = _norm(src[k]["w"])
                later = [j for j in range(k + 1, hi) if keep[j] and _norm(src[j]["w"]) == nn]
                if later:
                    continue
            keep[k], reason[k], note[k] = True, None, ""                        # restored: never drop a negation
    display: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    for k, x in enumerate(src):
        audit.append({"i": x["i"], "w": x["w"], "t": x["t"], "e": x.get("e"),
                      "src_t": x.get("tx_t", x.get("src_t")),
                      "speaker": x.get("speaker"),
                      "kept": keep[k],
                      "reason": reason[k], "note": note[k], "display_index": len(display) if keep[k] else None})
        if keep[k]:
            display.append(dict(x, src=[x["i"]]))
    return display, audit


def map_hard_breaks(hard_breaks: Sequence[int] | None, audit: Sequence[dict[str, Any]]) -> set[int]:
    """Cut POSITIONS in the word stream -> display-stream indices (the first
    displayed word at or after the cut).

    `hard_breaks` are positions in the stream handed to plan_captions (the
    audit has one row per stream position, in stream order), NOT source word
    indices. Mapping by source index broke as soon as a teaser came first:
    the teaser's source indices are larger than the body's, so the body's cuts
    mapped onto the wrong words and a card could run across a cut (2026-09-28
    audit)."""
    out: set[int] = set()
    for h in (hard_breaks or []):
        h = int(h)
        if h <= 0 or h >= len(audit):
            continue
        for a in audit[h:]:
            if a["kept"] and a["display_index"] is not None:
                if a["display_index"] > 0:
                    out.add(int(a["display_index"]))
                break
    return out


# ---------------------------------------------------------------- measured widths


@lru_cache(maxsize=8)
def _font(name: str, size: int):
    try:
        from PIL import ImageFont
    except Exception:  # pragma: no cover
        return None
    for cand in (FONT_DIR / f"{name}-Regular.ttf", FONT_DIR / f"{name}.ttf", FONT_DIR / f"{name}-Var.ttf"):
        if cand.exists():
            try:
                return ImageFont.truetype(str(cand), size)
            except Exception:  # pragma: no cover
                return None
    return None


def text_width(text: str, style: dict[str, Any] | None) -> float:
    cfg = _cfg(style)
    font = _font(str(cfg["font"]), int(cfg["font_size"]))
    if font is not None:
        return float(font.getlength(text))
    return 0.45 * int(cfg["font_size"]) * len(text)


def text_ink_box(text: str, style: dict[str, Any] | None) -> tuple[float, float, float, float]:
    """The INK bounding box of `text` relative to the pen origin, in pixels:
    (left, top, right, bottom). Unlike text_width (advance width) this is
    what the eye sees — the first glyph's left side bearing and the last
    glyph's right edge — so a phrase can be centred on its visual box."""
    cfg = _cfg(style)
    font = _font(str(cfg["font"]), int(cfg["font_size"]))
    if font is not None:
        l, t, r, b = font.getbbox(text)
        return float(l), float(t), float(r), float(b)
    w = text_width(text, cfg)
    return 0.0, 0.0, w, float(cfg["font_size"])


def caption_origin(card: dict[str, Any], style: dict[str, Any] | None) -> dict[str, Any]:
    """Where the COMPLETED phrase's left edge goes so that its visual box —
    ink plus the symmetric outline plus the shadow that hangs off the right
    — is centred on rail_x. Every reveal state of the phrase uses this same
    origin; earlier words never move. Returns
    {x_left, ink_left, ink_right, visual_width, predicted_center}."""
    cfg = _cfg(style)
    rail_x = float(cfg.get("rail_x", 540))
    outline = float(cfg.get("outline", 6))
    shadow = float(cfg.get("shadow", 2))
    l, _t, r, _b = text_ink_box(card["text"], cfg)
    visual_left = l - outline                     # relative to the pen origin
    visual_right = r + outline + shadow
    x_left = rail_x - (visual_left + visual_right) / 2.0
    return {"x_left": int(round(x_left)), "ink_left": round(l, 1), "ink_right": round(r, 1),
            "visual_width": round(visual_right - visual_left, 1),
            "predicted_center": round(int(round(x_left)) + (visual_left + visual_right) / 2.0, 1)}


def width_source(style: dict[str, Any] | None) -> str:
    cfg = _cfg(style)
    return "measured (PIL, %s-Regular.ttf)" % cfg["font"] if _font(str(cfg["font"]), int(cfg["font_size"])) else "estimated (0.45 em/char)"


# ---------------------------------------------------------------- boundaries and costs


def _gap_after(stream: Sequence[dict[str, Any]], i: int, hold_s: float = 0.6) -> float:
    if i + 1 >= len(stream):
        return 10.0
    span = stream[i + 1]["t"] - stream[i]["t"]
    return max(0.0, span - min(hold_s, span * 0.5))


def boundary_forbidden(stream: Sequence[dict[str, Any]], i: int, pause_break_s: float) -> str | None:
    """Why a phrase may NOT end after word i (None = it may). A speaker
    change after i is always allowed (it is required)."""
    if i + 1 >= len(stream):
        return None
    if stream[i].get("speaker") != stream[i + 1].get("speaker"):
        return None
    a, b = _norm(stream[i]["w"]), _norm(stream[i + 1]["w"])
    if (a, b) in NEVER_SPLIT:
        return f"never split {a!r} {b!r}"
    if _ends_punct(stream[i]["w"]):
        return None
    if _gap_after(stream, i) >= pause_break_s:
        return None
    if a in AUXILIARIES and b not in ARTICLES and b not in PREPOSITIONS and not b.endswith("?"):
        return f"auxiliary {a!r} attaches to {b!r}"
    if a in ARTICLES and b not in ARTICLES and b not in PREPOSITIONS and b not in AUXILIARIES:
        return f"article {a!r} attaches to {b!r}"
    if a in PREPOSITIONS and b not in PREPOSITIONS and b not in AUXILIARIES:
        return f"preposition {a!r} attaches to {b!r}"
    if a in ALWAYS_SUBJECT:
        return f"subject {a!r} dangles before {b!r}"                 # "... TO THAT I" | "DIDN'T"
    if a in ("you", "it"):
        # subject or object? "DID YOU | STOP" and "IF YOU | DON'T" dangle;
        # "CAN YOU DO IT | BEFOREHAND?" and "TOLD YOU | THAT" do not
        prev = _norm(stream[i - 1]["w"]) if i > 0 and stream[i - 1].get("speaker") == stream[i].get("speaker") else ""
        prev2 = _norm(stream[i - 2]["w"]) if i > 1 and stream[i - 2].get("speaker") == stream[i].get("speaker") else ""
        inverted = prev in AUXILIARIES and prev2 not in SUBJECT_PRONOUNS
        if b in AUXILIARIES or inverted or prev in CLAUSE_OPENERS or not prev:
            return f"subject {a!r} dangles before {b!r}"
    return None


def boundary_cost(stream: Sequence[dict[str, Any]], i: int, cfg: dict[str, Any]) -> float:
    if i + 1 >= len(stream):
        return 0.0
    tok = stream[i]["w"].rstrip('"”\')')
    a, b = _norm(stream[i]["w"]), _norm(stream[i + 1]["w"])
    c = 4.0
    if tok.endswith(TERMINAL):
        c -= 9.0
    elif tok.endswith((",", ";", ":", "…")):
        c -= 5.0
    gap = _gap_after(stream, i)
    c -= min(gap, 0.8) * 8.0
    if b in PHRASE_OPENERS:
        c -= 2.5
    if a in GLUE_END and gap < float(cfg["pause_break_s"]):
        c += 9.0
    return c


def phrase_cost(stream: Sequence[dict[str, Any]], tokens: Sequence[str], start: int, end: int,
                cfg: dict[str, Any]) -> float | None:
    """Cost of the phrase [start, end); None when it cannot be shown on one
    line (FIT) or exceeds hard_max_words."""
    n = end - start
    if n <= 0 or n > int(cfg["hard_max_words"]):
        return None
    if text_width(" ".join(tokens[start:end]), cfg) > float(cfg["safe_width"]):
        return None
    c = 0.0
    lo, hi = int(cfg["min_words"]), int(cfg["max_words"])
    if n < lo:
        c += (lo - n) * 5.0
    elif n > hi:
        c += (n - hi) * 4.0
    c += abs(n - float(cfg["target_words"])) * 0.8
    # the phrase's LIFE on the rail: until the next phrase of the same
    # speaker replaces it, or the hold after its last word
    if end < len(stream) and stream[end].get("speaker") == stream[end - 1].get("speaker"):
        dur = min(stream[end]["t"] - stream[start]["t"], (stream[end - 1]["t"] - stream[start]["t"]) + float(cfg["hold_s"]))
    else:
        dur = (stream[end - 1]["t"] - stream[start]["t"]) + float(cfg["hold_s"])
    if dur < 0.35:
        # a flicker: "WHY" for 0.2 s is not a caption. Graded, so that when fast speech leaves only
        # flickers the longest-lived one wins (mother run 3, 2026-10-07: "I MEAN" lived 0.12 s where
        # "I MEAN I COULD" lives 0.32 s - the flat penalty could not tell them apart)
        c += 15.0 + (0.35 - dur) * 60.0
    elif dur < float(cfg["min_phrase_s"]):
        c += (float(cfg["min_phrase_s"]) - dur) * 12.0
    if dur > float(cfg["max_phrase_s"]):
        c += (dur - float(cfg["max_phrase_s"])) * 3.0
    if n == 1 and end < len(stream) and stream[end - 1].get("speaker") == stream[end].get("speaker") \
            and _gap_after(stream, end - 1) < float(cfg["pause_break_s"]):
        c += 6.0
    if n > 1 and start > 0 and _ends_terminal(stream[start]["w"]):
        c += 8.0                                      # must not open on the previous sentence's tail
    for i in range(start, end - 1):
        if _ends_terminal(stream[i]["w"]):
            if cfg.get("forbid_single_word_cards"):
                # With one-word cards banned, "OKAY." cannot stand alone in the
                # middle of a run, so a sentence end inside a card is a cost.
                c += 12.0
                continue
            return None                               # a sentence never ends inside a phrase: no "THAT. WHY"
    if not any(_is_content(stream[i]["w"]) for i in range(start, end)) and n > 1:
        c += 6.0                                      # readability: a phrase of pure function words
    for a, b in cfg.get("punch_spans") or ():
        # smart captions: a punch phrase is never split across cards, and it
        # reads best at a card's edge (its own line under or over the rest)
        a, b = int(a), int(b)
        inside = start <= a and b <= end
        if start < b and a < end and not inside:
            return None
        if inside and a > start and b < end:
            c += 3.0                                  # mid-card punch -> three lines
    return c


# ---------------------------------------------------------------- the card


@dataclass
class Card:
    start: int
    end: int

    def as_dict(self, stream: Sequence[dict[str, Any]], tokens: Sequence[str], style: dict[str, Any]) -> dict[str, Any]:
        toks = [tokens[i] for i in range(self.start, self.end)]
        text = " ".join(toks)
        return {
            "start": self.start, "end": self.end,
            "speaker": stream[self.start].get("speaker"),
            "side": caption_side(stream[self.start].get("speaker"), style),
            "words": [(round(stream[i]["t"], 3), stream[i]["w"]) for i in range(self.start, self.end)],
            "src": [list(stream[i].get("src", [stream[i]["i"]])) for i in range(self.start, self.end)],
            "tokens": toks,
            "lines": [text],
            "text": text,
            "width_px": round(text_width(text, style), 1),
            "start_s": round(stream[self.start]["t"], 3),
            "end_s": round(stream[self.end - 1]["t"], 3),
        }


# ---------------------------------------------------------------- the planner


def caption_side(speaker: Any, style: dict[str, Any] | None) -> str:
    """"above" | "below" | "center" for a card spoken by `speaker`.

    Only the two people in the tiles get a half. Anyone else - counsel, the
    clerk, a probation officer (diarize's "other") or an unknown voice - sits
    on the seam, never on a person's half: on the defendant's half a viewer
    reads the lawyer's line as the defendant's (crowbar 7.1-13.6 s)."""
    if str(speaker or "") not in PRINCIPALS:
        return "center"
    table = dict((style or {}).get("side_by_speaker") or {})
    return str(table.get(str(speaker or ""), "center"))


PRINCIPALS = ("boyd", "defendant")


def _single_ok(stream: Sequence[dict[str, Any]], k: int, lo: int, hi: int, hard: set[int],
               cfg: dict[str, Any]) -> bool:
    """A one-word card is allowed only for a GENUINELY LONE word: the only word
    between two hard boundaries (a speaker change or a render cut), or a word
    set apart from both neighbours by a long pause."""
    left = k == lo or k in hard
    right = k + 1 >= hi or (k + 1) in hard
    if left and right:
        return True
    pause = float(cfg.get("lone_pause_s", 1.0))
    before = left or float(stream[k]["t"]) - float(stream[k - 1]["t"]) >= pause
    after = right or float(stream[k + 1]["t"]) - float(stream[k]["t"]) >= pause
    return before and after


def lone_words(stream: Sequence[dict[str, Any]], hard: set[int] | Sequence[int],
               style: dict[str, Any] | None = None) -> set[int]:
    """Display positions whose word may legitimately stand as a one-word card."""
    cfg = _cfg(style)
    hard = {int(h) for h in hard}
    out: set[int] = set()
    for lo, hi, _spk in speaker_runs(stream):
        for k in range(lo, hi):
            if _single_ok(stream, k, lo, hi, hard, cfg):
                out.add(k)
    return out


def _fallback_cards(stream: Sequence[dict[str, Any]], tokens: Sequence[str], lo: int, hi: int,
                    hard: set[int], cfg: dict[str, Any]) -> list[Card]:
    """When the phrase DP finds no legal partition: balanced chunks of
    min_words..max_words inside each cut-free stretch. Never a string of
    one-word cards (the old fallback); a single word only when the stretch
    itself is one word long."""
    cuts = [lo] + sorted(h for h in hard if lo < h < hi) + [hi]
    lo_w, hi_w = max(1, int(cfg["min_words"])), max(1, int(cfg["max_words"]))
    cards: list[Card] = []
    for a, b in zip(cuts, cuts[1:]):
        n = b - a
        if n <= 0:
            continue
        pieces = max(1, -(-n // hi_w))                 # ceil(n / max)
        while pieces > 1 and n // pieces < lo_w:
            pieces -= 1
        base, extra = divmod(n, pieces)
        pos = a
        for p in range(pieces):
            size = base + (1 if p < extra else 0)
            chunk = (pos, pos + size)
            # a chunk that does not fit one line is halved (still >= 2 words
            # whenever it had 4)
            if size > 1 and text_width(" ".join(tokens[chunk[0]:chunk[1]]), cfg) > float(cfg["safe_width"]):
                mid = chunk[0] + size // 2
                cards += [Card(chunk[0], mid), Card(mid, chunk[1])]
            else:
                cards.append(Card(*chunk))
            pos += size
    return cards


def _plan_run(stream: Sequence[dict[str, Any]], tokens: Sequence[str], lo: int, hi: int,
              hard: set[int], cfg: dict[str, Any]) -> list[Card]:
    n = hi - lo
    if n <= 0:
        return []
    INF = float("inf")
    best = [INF] * (n + 1)
    prev = [-1] * (n + 1)
    best[0] = 0.0
    hard_max = int(cfg["hard_max_words"])
    no_single = bool(cfg.get("forbid_single_word_cards"))
    # smart captions: a card may end right before or after a punch phrase even
    # where a glue rule forbids it ("YOU DO HAVE | ANGER ISSUES." - the punch
    # is drawn as its own line anyway); empty for the classic rail
    punch_edges = {int(e) for span in (cfg.get("punch_spans") or ()) for e in span}
    for j in range(1, n + 1):
        for i in range(max(0, j - hard_max), j):
            if best[i] == INF:
                continue
            if any((lo + k) in hard for k in range(i + 1, j)):
                continue
            if no_single and j - i == 1 and not _single_ok(stream, lo + i, lo, hi, hard, cfg):
                continue
            end_abs = lo + j
            if (end_abs < hi and end_abs not in hard and end_abs not in punch_edges
                    and boundary_forbidden(stream, end_abs - 1, float(cfg["pause_break_s"]))):
                continue
            pc = phrase_cost(stream, tokens, lo + i, end_abs, cfg)
            if pc is None:
                continue
            c = pc + (boundary_cost(stream, end_abs - 1, cfg) if end_abs < hi else 0.0)
            if best[i] + c < best[j]:
                best[j] = best[i] + c
                prev[j] = i
    if best[n] == INF and no_single:
        # Relax only the soft boundary rules (glue words), never the card size.
        for j in range(1, n + 1):
            best[j], prev[j] = INF, -1
            for i in range(max(0, j - hard_max), j):
                if best[i] == INF or any((lo + k) in hard for k in range(i + 1, j)):
                    continue
                if j - i == 1 and not _single_ok(stream, lo + i, lo, hi, hard, cfg):
                    continue
                pc = phrase_cost(stream, tokens, lo + i, lo + j, cfg)
                if pc is not None and best[i] + pc < best[j]:
                    best[j], prev[j] = best[i] + pc, i
    if best[n] == INF:
        if no_single:
            return _fallback_cards(stream, tokens, lo, hi, hard, cfg)
        return [Card(lo + k, lo + k + 1) for k in range(n)]
    cards: list[Card] = []
    j = n
    while j > 0:
        i = prev[j]
        cards.append(Card(lo + i, lo + j))
        j = i
    cards.reverse()
    return cards


def plan_phrases_deterministic(stream: Sequence[dict[str, Any]], tokens: Sequence[str],
                               hard_breaks: set[int], cfg: dict[str, Any]) -> list[Card]:
    cards: list[Card] = []
    for lo, hi, _spk in speaker_runs(stream):
        cards.extend(_plan_run(stream, tokens, lo, hi, hard_breaks, cfg))
    return cards


Provider = Callable[[list[dict[str, Any]], list[int], dict[str, Any]], dict[str, Any]]
PROVIDERS: dict[str, Provider] = {}


def validate_cards(raw: Any, stream: Sequence[dict[str, Any]], tokens: Sequence[str],
                   hard_breaks: set[int], cfg: dict[str, Any]) -> tuple[list[Card] | None, str]:
    n = len(stream)
    try:
        items = raw["cards"] if isinstance(raw, dict) else raw
        cards = [Card(int(x[0]), int(x[1])) for x in items]
    except Exception as exc:  # noqa: BLE001
        return None, f"malformed proposal: {exc}"
    if not cards:
        return None, "empty proposal"
    run_end = {}
    for lo, hi, _s in speaker_runs(stream):
        for k in range(lo, hi):
            run_end[k] = hi
    # structural checks first (partition, speaker purity, joins, size) ...
    pos = 0
    for c in cards:
        if c.start != pos or c.end <= c.start or c.end > n:
            return None, f"cards do not partition the words in order (at {pos})"
        if c.end > run_end[c.start]:
            return None, f"card {c.start}-{c.end} crosses a speaker boundary"
        if c.end - c.start > int(cfg["hard_max_words"]):
            return None, f"card {c.start}-{c.end} exceeds hard_max_words"
        if any(k in hard_breaks for k in range(c.start + 1, c.end)):
            return None, f"card {c.start}-{c.end} crosses a segment join"
        if cfg.get("forbid_single_word_cards") and c.end - c.start == 1:
            lo = max((a for a, b, _s in speaker_runs(stream) if a <= c.start < b), default=0)
            if not _single_ok(stream, c.start, lo, run_end[c.start], hard_breaks, cfg):
                return None, f"card {c.start}-{c.end} is a one-word card that is not a lone word"
        pos = c.end
    if pos != n:
        return None, "cards do not cover every word"
    # ... then readability and fit
    for c in cards:
        if c.end < n and c.end not in hard_breaks:
            why = boundary_forbidden(stream, c.end - 1, float(cfg["pause_break_s"]))
            if why:
                return None, f"card ends on a forbidden boundary: {why}"
        if text_width(" ".join(tokens[c.start:c.end]), cfg) > float(cfg["safe_width"]):
            return None, f"card {c.start}-{c.end} does not fit one line"
    return cards, "ok"


# ---------------------------------------------------------------- reveal chunks + events


def reveal_chunks(card: dict[str, Any], stream: Sequence[dict[str, Any]], cfg: dict[str, Any]) -> list[tuple[int, int]]:
    """Split a phrase into 1–3 reveal chunks on its most natural interior
    boundaries (pause, punctuation, phrase opener), never a forbidden one,
    each chunk at least min_chunk_words unless the phrase is that short.
    How many: about density_target changes per second of the phrase's life,
    capped at max_chunks — a 1.1 s four-word phrase reveals in two steps, a
    0.6 s one in one."""
    start, end = int(card["start"]), int(card["end"])
    n = end - start
    life = float(card["clear_s"]) - float(card["start_s"])
    want = int(round(max(0.0, life) * float(cfg["density_target"])))
    want = max(1, min(int(cfg["max_chunks"]), want))
    mcw = int(cfg["min_chunk_words"])
    if n < 2 * mcw:
        want = 1
    if want == 1:
        return [(start, end)]
    cands = []
    for b in range(start + mcw, end - mcw + 1):
        if boundary_forbidden(stream, b - 1, float(cfg["pause_break_s"])):
            continue
        cands.append((boundary_cost(stream, b - 1, cfg), b))
    cands.sort()
    chosen: list[int] = []
    for _cost, b in cands:
        if len(chosen) >= want - 1:
            break
        if all(abs(b - c) >= mcw for c in chosen):
            chosen.append(b)
    bounds = [start] + sorted(chosen) + [end]
    return [(a, b) for a, b in zip(bounds, bounds[1:]) if b > a]


def _clear_time(card: dict[str, Any], next_start: float | None, cfg: dict[str, Any]) -> float:
    last_t = float(card["words"][-1][0])
    hold_end = last_t + float(cfg["hold_s"])
    if next_start is None:
        return round(hold_end, 3)
    gap = float(cfg["gap_ms"]) / 1000.0
    if next_start - last_t > 0.35:
        return round(min(hold_end, next_start - gap), 3)
    return round(min(hold_end, next_start), 3)


def _card_events(card: dict[str, Any], stream: Sequence[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The reveal states of one card: state k shows the words up to chunk
    k, the new chunk yellow with its pop, from the chunk's first word start
    to the next chunk's first word (the last to the clear time)."""
    toks = card["tokens"]
    times = [float(t) for t, _w in card["words"]]
    pop = float(cfg["pop_ms"]) / 1000.0
    chunks = reveal_chunks(card, stream, cfg)
    out = []
    for k, (a, b) in enumerate(chunks):
        la, lb = a - card["start"], b - card["start"]
        t0 = times[la]
        t1 = times[chunks[k + 1][0] - card["start"]] if k + 1 < len(chunks) else float(card["clear_s"])
        out.append({"t": round(t0, 3), "end": round(max(t1, t0 + 0.05), 3),
                    "visible": " ".join(toks[:lb]), "new": " ".join(toks[la:lb]), "new_range": [la, lb],
                    "pop": [round(t0, 3), round(t0 + pop, 3)]})
    return out


def plan_captions(words: Sequence[Any], style: dict[str, Any] | None = None,
                  hard_breaks: Sequence[int] | None = None, provider: Provider | None = None) -> dict[str, Any]:
    """The whole caption plan for a word stream:
    {cards, planner_used, display (the cleaned stream), audit, density}.
    Hard breaks are POSITIONS in `words` (where the picture cuts) and are
    mapped through the audit onto the displayed words."""
    cfg = _cfg(style)
    source = normalize_stream(words)
    display, audit = clean_disfluencies(source, cfg)
    # The Short's last caption ends its sentence: "...ANY TIME SERVED" with no period read as cut off
    # (target run 2, 2026-10-07). Only the final word, only when it carries no end mark; set on the display
    # word itself so every gate reads the same text.
    if display and not re.search(r"[.?!][\"')\]]*$", str(display[-1]["w"])):
        display[-1] = dict(display[-1], w=str(display[-1]["w"]).rstrip(",;:-") + ".")
    tokens = display_tokens(display, bool(cfg.get("uppercase", True)))
    hb = map_hard_breaks(stream_positions(hard_breaks, source), audit)
    used = "deterministic"
    cards: list[Card] | None = None
    if provider is not None and display:
        try:
            proposal = provider([{"i": i, "t": x["t"], "w": tokens[i], "speaker": x.get("speaker")} for i, x in enumerate(display)],
                                sorted(hb), dict(cfg))
            cards, why = validate_cards(proposal, display, tokens, hb, cfg)
            used = "provider" if cards else f"deterministic (provider rejected: {why})"
        except Exception as exc:  # noqa: BLE001
            cards, used = None, f"deterministic (provider failed: {exc})"
    if cards is None:
        cards = plan_phrases_deterministic(display, tokens, hb, cfg)
    cards = _unflicker(cards, display, tokens, hb, cfg)
    out = [c.as_dict(display, tokens, cfg) for c in cards]
    for k, d in enumerate(out):
        d["clear_s"] = _clear_time(d, out[k + 1]["start_s"] if k + 1 < len(out) else None, cfg)
        d["events"] = _card_events(d, display, cfg)
        d["chunks"] = [ev["new"] for ev in d["events"]]
        d.update(caption_origin(d, cfg))                 # the fixed origin of every reveal state
    return {"cards": out, "planner_used": used, "display": display, "audit": audit,
            "hard_breaks": sorted(hb), "density": density(out), "omitted": [a for a in audit if not a["kept"]]}


def clear_before(cards: list[dict[str, Any]], stop_s: float | None, style: dict[str, Any] | None = None) -> int:
    """Clear every caption by `stop_s` (the end card's start): the last card lingered 0.26 s over the
    card's pop-in (robbery repair, 2026-10-07). A card whose last word is still being revealed at
    stop_s keeps its own clear time. Returns how many cards were shortened."""
    if stop_s is None:
        return 0
    lag = float((style or {}).get("reveal_lag_s", 0.0) or 0.0)
    stop = float(stop_s) - lag
    n = 0
    for c in cards:
        last = float(c["words"][-1][0]) if c.get("words") else float(c.get("start_s", 0.0))
        if float(c["clear_s"]) > stop > last + 0.05:
            c["clear_s"] = round(stop, 3)
            n += 1
    return n


def _unflicker(cards: list[Card], stream: Sequence[dict[str, Any]], tokens: Sequence[str], hard: set[int],
               cfg: dict[str, Any]) -> list[Card]:
    """Fast speech can leave a card that is replaced before it can be read: mother run 3 (2026-10-07) showed
    "I MEAN" for 0.12 s because "I MEAN I" and "I MEAN I COULD" end on glue boundaries the planner refuses.
    Such a card and the next two cards of the same speaker (no cut between them) are re-split into 2-4 word
    cards that keep every card up longest; readability wins over the glue rules here. Unchanged when no
    split is readable."""
    lo_w, hi_w = max(2, int(cfg["min_words"])), int(cfg["max_words"])

    def life(a: int, b: int, after: int | None) -> float:
        end = float(stream[after]["t"]) if after is not None else float(stream[b - 1]["t"]) + float(cfg["hold_s"])
        return end - float(stream[a]["t"])

    k = 0
    cards = list(cards)
    while k < len(cards):
        c = cards[k]
        nxt = cards[k + 1].start if k + 1 < len(cards) else None
        if life(c.start, c.end, nxt) >= MIN_VISIBLE_S:
            k += 1
            continue
        group = [k]
        while (len(group) < 3 and group[-1] + 1 < len(cards)
               and stream[cards[group[-1] + 1].start].get("speaker") == stream[c.start].get("speaker")
               and cards[group[-1] + 1].start not in hard):
            group.append(group[-1] + 1)
        a, b = cards[group[0]].start, cards[group[-1]].end
        after = cards[group[-1] + 1].start if group[-1] + 1 < len(cards) else None
        best, best_min = None, -1.0

        def splits(pos: int) -> list[list[int]]:
            if pos == b:
                return [[]]
            out = []
            for size in range(lo_w, hi_w + 1):
                q = pos + size
                if q > b or (b - q and b - q < lo_w):
                    continue
                if text_width(" ".join(tokens[pos:q]), cfg) > float(cfg["safe_width"]):
                    continue
                out += [[q] + rest for rest in splits(q)]
            return out
        for cut in splits(a):
            bounds = [a] + cut
            lives = [life(bounds[i], bounds[i + 1], bounds[i + 1] if i + 2 < len(bounds) else after)
                     for i in range(len(bounds) - 1)]
            if min(lives) > best_min:
                best, best_min = bounds, min(lives)
        before_min = min(life(cards[i].start, cards[i].end, cards[i + 1].start if i + 1 < len(cards) else None)
                         for i in group)
        if best is None or best_min <= before_min:
            k += 1
            continue
        cards[group[0]:group[-1] + 1] = [Card(best[i], best[i + 1]) for i in range(len(best) - 1)]
        k += 1
    return cards


def plan_phrases(words: Sequence[Any], style: dict[str, Any] | None = None,
                 hard_breaks: Sequence[int] | None = None, provider: Provider | None = None,
                 key_words: set[str] | None = None) -> tuple[list[dict[str, Any]], str]:
    """(cards, planner_used) — the cards of plan_captions()."""
    res = plan_captions(words, style, hard_breaks, provider)
    return res["cards"], res["planner_used"]


def density(cards: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Visual changes per second: every reveal state plus every clear that
    leaves the rail empty (a clear that is immediately replaced is one
    change, the reveal)."""
    if not cards:
        return {"changes": 0, "span_s": 0.0, "per_second": 0.0}
    changes = sum(len(c["events"]) for c in cards)
    for k, c in enumerate(cards):
        nxt = cards[k + 1]["start_s"] if k + 1 < len(cards) else None
        if nxt is None or float(c["clear_s"]) < float(nxt) - 0.05:
            changes += 1
    span = float(cards[-1]["clear_s"]) - float(cards[0]["start_s"])
    return {"changes": changes, "span_s": round(span, 2), "per_second": round(changes / span, 2) if span > 0 else 0.0}


def kinetic_states(cards: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    for k, c in enumerate(cards):
        for ev in c["events"]:
            states.append({"t": ev["t"], "kind": "REVEAL", "card": k, "speaker": c["speaker"],
                           "text": ev["visible"], "new": ev["new"], "pop": ev["pop"], "width_px": c["width_px"]})
        nxt = cards[k + 1] if k + 1 < len(cards) else None
        kind = "CLEAR"
        if nxt is not None and nxt["speaker"] != c["speaker"]:
            kind = "CLEAR (speaker reset)"
        elif nxt is not None and float(c["clear_s"]) >= float(nxt["start_s"]) - 1e-6:
            kind = "CLEAR (replaced)"
        states.append({"t": c["clear_s"], "kind": kind, "card": k, "speaker": c["speaker"],
                       "text": "", "new": None, "pop": None, "width_px": c["width_px"]})
    states.sort(key=lambda s: (s["t"], 0 if s["kind"].startswith("CLEAR") else 1))
    return states


# ---------------------------------------------------------------- QC

ALLOWED_OMISSIONS = {"filler", "repeat", "restart", "abandoned_fragment", "stacked", "stutter"}


def kinetic_qc(cards: Sequence[dict[str, Any]], display: Sequence[Any], style: dict[str, Any] | None,
               hard_breaks: Sequence[int] | None = None, audit: Sequence[dict[str, Any]] | None = None,
               timing_tol_s: float = 0.02) -> list[dict[str, Any]]:
    """Deterministic caption QC, every gate critical."""
    cfg = _cfg(style)
    stream = normalize_stream(display)
    tokens = display_tokens(stream, bool(cfg.get("uppercase", True)))
    gates: list[dict[str, Any]] = []

    def gate(name: str, ok: bool, detail: str) -> None:
        gates.append({"gate": name, "ok": bool(ok), "detail": detail, "critical": True})

    multi = [c for c in cards if len(c.get("lines", [c["text"]])) != 1]
    gate("ONE_LINE_ONLY", not multi, "every phrase is one line" if not multi else f"{len(multi)} multi-line phrase(s)")
    impure = [c for c in cards if len({stream[i].get("speaker") for i in range(c["start"], c["end"])}) > 1]
    gate("SPEAKER_PURITY", not impure, "every phrase holds one speaker" if not impure
         else f"{len(impure)} phrase(s) mix speakers, e.g. {impure[0]['text']!r}")
    gate("NO_CROSS_SPEAKER_CARD", not impure, "no card holds word indices of two speakers" if not impure
         else f"{impure[0]['start']}-{impure[0]['end']} spans a speaker change")
    resets_ok, detail = True, "each new speaker starts from an empty rail"
    for a, b in zip(cards, cards[1:]):
        if a["speaker"] != b["speaker"]:
            if not (a["clear_s"] <= b["start_s"] + 1e-6 and b["events"][0]["visible"] == b["events"][0]["new"]):
                resets_ok, detail = False, f"{a['text']!r} still up when {b['speaker']} starts {b['text']!r}"
                break
    gate("SPEAKER_RESET", resets_ok, detail)
    # every card readable: on screen from its first word until it clears or the next card replaces it
    short_lived = []
    for k, c in enumerate(cards):
        end = float(c["clear_s"])
        if k + 1 < len(cards):
            end = min(end, float(cards[k + 1]["start_s"]))
        if end - float(c["start_s"]) < MIN_VISIBLE_S:
            short_lived.append(f"{c['text']!r} {end - float(c['start_s']):.2f}s")
    gate("CARD_VISIBLE", not short_lived, f"every card is up for at least {MIN_VISIBLE_S:.2f} s" if not short_lived
         else f"{len(short_lived)} card(s) flash by, e.g. {short_lived[0]}")
    # Words the aligner timed one by one (rising measured ends) were spoken: they may leave the
    # captions as a filler, repeat or stutter, never as "stacked" auto-caption junk (robbery repair,
    # 2026-10-07: "i have no" vanished and "EXCUSES" stood alone).
    groups: dict[str, list[dict[str, Any]]] = {}
    for a in audit or []:
        if not a.get("kept") and a.get("reason") == "stacked":
            groups.setdefault(str(a.get("note")), []).append(a)
    lost = [a for g in groups.values()
            if (all(a.get("e") is not None for a in g)
                and all(float(y["e"]) > float(x["e"]) + 0.02 for x, y in zip(g, g[1:])))
            or (all(a.get("src_t") is not None for a in g)
                and max(float(a["src_t"]) for a in g) - min(float(a["src_t"]) for a in g) >= 0.1)
            for a in g]
    # ...and a restart/stutter drop of a word the aligner heard for 0.3 s or more: a stutter is quick;
    # a held word is spoken content (mother repair 2026-10-07: "I" of "I said no contest", 0.76 s)
    lost += [a for a in audit or [] if not a.get("kept") and a.get("reason") in ("restart", "stutter")
             and a.get("e") is not None and float(a["e"]) - float(a["t"]) >= 0.3]
    gate("SPOKEN_WORDS_CAPTIONED", not lost, "no timed spoken word was dropped as stacked" if not lost
         else f"{len(lost)} timed word(s) dropped as stacked, e.g. {' '.join(str(a['w']) for a in lost[:4])!r}")
    order = [i for c in cards for i in range(c["start"], c["end"])]
    rendered = [tok for c in cards for tok in c["tokens"]]
    gate("WORD_ORDER", order == list(range(len(stream))) and rendered == tokens,
         f"{len(rendered)} displayed words in transcript order" if order == list(range(len(stream))) and rendered == tokens
         else "rendered words differ from the display stream")
    if audit is not None:
        bad_reason = [a for a in audit if not a["kept"] and a["reason"] not in ALLOWED_OMISSIONS]
        src_order = [a["i"] for a in audit if a["kept"]]
        disp_src = [x["i"] for x in stream]
        gate("DISPLAY_AUDIT", not bad_reason and src_order == disp_src,
             f"{sum(1 for a in audit if not a['kept'])} word(s) omitted for display "
             f"({', '.join(sorted({a['reason'] for a in audit if not a['kept']})) or 'none'}), every displayed word maps to its source word"
             if not bad_reason and src_order == disp_src else "display words do not map back to the source in order")
    wide = [c for c in cards if float(c["width_px"]) > float(cfg["safe_width"]) + 0.5]
    gate("FIT", not wide, f"widest phrase {max((c['width_px'] for c in cards), default=0):.0f} px <= {cfg['safe_width']} ({width_source(cfg)})"
         if not wide else f"{len(wide)} phrase(s) wider than {cfg['safe_width']} px, e.g. {wide[0]['text']!r} {wide[0]['width_px']} px")
    late = []
    for c in cards:
        for ev in c["events"]:
            la = ev["new_range"][0]
            want = float(c["words"][la][0])
            if abs(float(ev["t"]) - want) > timing_tol_s:
                late.append((ev["new"], ev["t"], want))
    gate("TIMING", not late, f"every reveal lands on its first word's mapped start (tol {timing_tol_s:.2f}s)" if not late
         else f"{len(late)} reveal(s) off, e.g. {late[0]}")
    hb = {int(k) for k in (hard_breaks or [])}
    crossing = [c for c in cards if any(k in hb for k in range(c["start"] + 1, c["end"]))]
    gate("SEGMENT_JOINS", not crossing, "no phrase spans a render join" if not crossing
         else f"{crossing[0]['text']!r} spans a join")
    too_many = [c for c in cards if len(c["events"]) > int(cfg["max_chunks"])]
    dens = density(cards)
    gate("DENSITY", not too_many and dens["per_second"] <= float(cfg["density_max"]),
         f"{dens['changes']} visual changes over {dens['span_s']}s = {dens['per_second']}/s (ceiling {cfg['density_max']}), "
         f"<= {cfg['max_chunks']} reveals per phrase")
    if cfg.get("forbid_single_word_cards"):
        lo_w, hi_w = int(cfg["min_words"]), int(cfg["max_words"])
        lone = lone_words(stream, hb, cfg)
        bad = [c for c in cards
               if not (lo_w <= c["end"] - c["start"] <= hi_w
                       or (c["end"] - c["start"] == 1 and c["start"] in lone))]
        sizes = [c["end"] - c["start"] for c in cards]
        gate("CARD_WORDS", not bad,
             f"every card {lo_w}-{hi_w} words ({sizes.count(1)} lone one-word card(s)); "
             f"sizes {min(sizes, default=0)}-{max(sizes, default=0)}" if not bad
             else f"{len(bad)} card(s) outside {lo_w}-{hi_w} words, e.g. {bad[0]['text']!r}")
    return gates


# ---------------------------------------------------------------- CAPTIONS 2.0 ("smart")
#
# Nathan, 2026-10-05, picked mockup C: "a new font caption system, similar to
# ours just the new and improved version". The karaoke rail stays exactly as
# it is (Anton, uppercase, white words, the spoken word red, 2-4 word cards on
# the speaker's side); style "smart" adds three things on top of it:
#
#   PUNCH WORDS   one model call per Short picks the few words that carry the
#                 moment ("ANGER ISSUES", "$500", "TWO YEARS"); each must be
#                 copied exactly from the word stream (validated, else dropped),
#                 about one per 10-15 s. The planner never splits a punch phrase
#                 across cards; the renderer gives it its own line, ~1.4x, and
#                 it lights up red with a soft red glow as it is spoken.
#   LOUDNESS      each word's RMS in the source audio against its speaker's
#                 median: a shouted word pops harder when it turns red, a quiet
#                 word does not pop, the rest get the rail's normal pop.
#   SPEAKER TAG   a small yellow "JUDGE" / "DEFENDANT" pill over the first card
#                 of a speaker's turn, gone after ~1.2 s. Never a name.
#
# Everything here only annotates the planned cards (card["smart"]); the card
# partition, timings, sides and every kinetic_qc gate are the same objects the
# classic rail is checked on.

import hashlib
import json
import math
import struct
import subprocess

SMART_VERSION = "caption-punch-2026-10-05"
SMART_DEFAULTS: dict[str, dict[str, Any]] = {
    "punch": {
        "enabled": True,
        "scale": 1.4,                  # punch line em = font_size x scale (shrunk only if it would not fit)
        "seconds_per_punch": 12.0,     # budget: about one punch phrase per 10-15 s
        "min_gap_s": 4.0,              # two punches never start closer than this
        "max_words": 3,
        "color": "&H002A2AFF",         # spoken punch words stay this red (#FF2A2A); the current word is active_color
        "glow_color": "&H000000FF",
        "glow_alpha": "&H60&",
        "glow_bord": 10,
        "glow_blur": 9,
        "line_gap_px": 6,              # clear gap between the outlines of the plain line and the punch line
    },
    "loudness": {
        "enabled": True,
        "loud_db": 6.0,                # >= this over the speaker's median word level: a shouted word
        "quiet_db": -6.0,              # <= this under it: a quiet word, no pop
        "loud_pop_peak": 118,
        "loud_pop_ms": 180,
    },
    "speaker_tag": {
        "enabled": True,
        "font": "Oswald",
        "font_size": 30,
        "color": "&H0000D7FF",         # yellow #FFD700
        "box_color": "&H101010&",
        "box_alpha": "&H38&",
        "hold_s": 1.2,
        "fade_ms": 250,
        "repeat_after_s": 8.0,         # a back-and-forth does not re-tag a speaker tagged this recently
        "pad_x": 14,
        "pad_y": 8,
        "gap_px": 10,
        "labels": {"boyd": "JUDGE", "defendant": "DEFENDANT", "attorney": "LAWYER",
                   "lawyer": "LAWYER", "counsel": "LAWYER"},
    },
}


def smart_cfg(style: dict[str, Any] | None) -> dict[str, Any]:
    """The resolved style with punch / loudness / speaker_tag merged over SMART_DEFAULTS."""
    cfg = _cfg(style)
    for key, base in SMART_DEFAULTS.items():
        merged = copy.deepcopy(base)
        merged.update(copy.deepcopy(dict(cfg.get(key) or {})))
        cfg[key] = merged
    for key in ("rail_y_offset",):                 # set by the calibration, not a DEFAULTS key
        if style and key in style:
            cfg[key] = style[key]
    return cfg


def smart_on(style: dict[str, Any] | None) -> bool:
    """Captions 2.0 applies to the karaoke rail with style: smart."""
    s = style or {}
    return str(s.get("style", "classic")).lower() == "smart" and str(s.get("mode", "")).lower() == "karaoke"


@lru_cache(maxsize=8)
def font_vmetrics(name: str) -> dict[str, float]:
    """Vertical metrics in em units from the font file: cell (libass Fontsize /
    em, see render.ass_font_scale), ascent / descent (OS/2 win metrics, what
    libass lays a line out with) and cap height. Checked against libass
    2026-10-05: Anton em 82 at \\an5 puts the cap ink centre 8 px under the
    anchor (this formula: 0.108 em = 8.8 px)."""
    for cand in (FONT_DIR / f"{name}-Regular.ttf", FONT_DIR / f"{name}.ttf", FONT_DIR / f"{name}-Var.ttf"):
        if not cand.exists():
            continue
        data = cand.read_bytes()
        num = struct.unpack(">H", data[4:6])[0]
        tables = {}
        for i in range(num):
            off = 12 + 16 * i
            tables[data[off:off + 4].decode("latin-1")] = struct.unpack(">I", data[off + 8:off + 12])[0]
        upem = float(struct.unpack(">H", data[tables["head"] + 18:tables["head"] + 20])[0])
        os2 = tables["OS/2"]
        wa, wd = struct.unpack(">HH", data[os2 + 74:os2 + 78])
        ver = struct.unpack(">H", data[os2:os2 + 2])[0]
        cap = struct.unpack(">h", data[os2 + 88:os2 + 90])[0] if ver >= 2 else int(0.7 * upem)
        return {"cell": (wa + wd) / upem, "asc": wa / upem, "desc": wd / upem, "cap": cap / upem}
    return {"cell": 1.2, "asc": 0.95, "desc": 0.25, "cap": 0.7}


def _sized(cfg: dict[str, Any], em: float, font: str | None = None) -> dict[str, Any]:
    return dict(cfg, font_size=int(round(em)), font=font or cfg["font"])


# ---- punch words: one model call per Short, cached by the word stream

PUNCH_PROMPT = """You choose PUNCH WORDS for the burned-in captions of a vertical courtroom Short
(Judge Stephanie Boyd's court livestream). The captions already show every word; a
punch word is drawn bigger and red so a viewer scrolling with the sound off still gets
the moment.

Pick the few words or short phrases (1-3 consecutive words) that CARRY the story:
the sentence or punishment ("TWO YEARS", "PROBATION"), money ("$500"), what the
person did or is accused of, the judge's verdict on them ("ANGER ISSUES"), a decision
or turning point ("JURY TRIAL", "GUILTY"), a striking admission or denial.

Never: filler, pronouns or function words on their own, a person's name, a word that
only repeats an earlier punch, greetings, "your honor", "yes ma'am". Weak picks hurt:
fewer is better than filler. At most {budget} picks for this {seconds:.0f}-second Short,
spread through it, strongest first.

Each pick must be copied EXACTLY from consecutive words of ONE speaker line below, as
they are written (keep "$500", not "five hundred dollars"), with `index` = the number
in front of its first word. `why` says in a few words what it carries."""

PUNCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "punches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"index": {"type": "integer"}, "words": {"type": "string"},
                               "why": {"type": "string"}},
                "required": ["index", "words", "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["punches"],
    "additionalProperties": False,
}

_TAG_NAMES = {"boyd": "JUDGE", "defendant": "DEFENDANT"}


def punch_budget(display: Sequence[dict[str, Any]], cfg: dict[str, Any]) -> int:
    if not display:
        return 0
    span = float(display[-1]["t"]) - float(display[0]["t"])
    return max(1, int(round(span / max(1.0, float(cfg["punch"]["seconds_per_punch"])))))


def punch_input(display: Sequence[dict[str, Any]], tokens: Sequence[str]) -> str:
    """The displayed words, one speaker run per line, each word numbered."""
    rows = []
    for lo, hi, spk in speaker_runs(display):
        who = _TAG_NAMES.get(str(spk or ""), "OTHER")
        words = " ".join(f"{k}:{tokens[k]}" for k in range(lo, hi))
        rows.append(f"[{float(display[lo]['t']):.1f}s] {who}: {words}")
    return "\n".join(rows)


def stream_hash(display: Sequence[dict[str, Any]], tokens: Sequence[str], cfg: dict[str, Any]) -> str:
    """Words + speakers + budget, not times: a reveal repair that moves a word
    start re-plans the cards without a second model call."""
    blob = json.dumps({"v": SMART_VERSION, "tokens": list(tokens),
                       "speakers": [str(x.get("speaker")) for x in display],
                       "budget": punch_budget(display, cfg), "max_words": int(cfg["punch"]["max_words"])},
                      ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _pnorm(tok: str) -> str:
    return re.sub(r"[^a-z0-9$%'*]", "", str(tok).lower()).strip("'")


def validate_punches(raw: Any, display: Sequence[dict[str, Any]], tokens: Sequence[str],
                     hard: set[int] | Sequence[int], cfg: dict[str, Any]
                     ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(kept, dropped). A pick is kept only when its words are EXACTLY
    consecutive displayed words of one speaker (at the given index, else the
    nearest exact occurrence), it holds a content word and no name, it does not
    cross a render join, and it fits the budget and spacing (model order =
    strength)."""
    pc = cfg["punch"]
    hard = {int(h) for h in hard}
    norm = [_pnorm(t) for t in tokens]
    budget = punch_budget(display, cfg)
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    items = (raw or {}).get("punches") if isinstance(raw, dict) else raw
    for it in items or []:
        try:
            words = str(it.get("words", "")).split()
            idx = int(it.get("index", -1))
            why = str(it.get("why", ""))[:200]
        except Exception:  # noqa: BLE001
            dropped.append({"pick": str(it)[:200], "reason": "malformed"})
            continue
        want = [_pnorm(w) for w in words]
        rec = {"words": " ".join(words), "index": idx, "why": why}
        if not want or not all(want) or len(want) > int(pc["max_words"]):
            dropped.append(dict(rec, reason=f"needs 1-{pc['max_words']} words"))
            continue
        n = len(want)
        hits = [k for k in range(0, len(norm) - n + 1) if norm[k:k + n] == want]
        if not hits:
            dropped.append(dict(rec, reason="not in the word stream"))
            continue
        a = min(hits, key=lambda k: (abs(k - idx), k))
        b = a + n
        if len({str(display[k].get("speaker")) for k in range(a, b)}) > 1:
            dropped.append(dict(rec, reason="spans two speakers"))
            continue
        if any(k in hard for k in range(a + 1, b)):
            dropped.append(dict(rec, reason="crosses a render join"))
            continue
        if not any(_is_content(tokens[k]) for k in range(a, b)):
            dropped.append(dict(rec, reason="no content word"))
            continue
        if any(_is_name(display, k) for k in range(a, b)):
            dropped.append(dict(rec, reason="a name"))
            continue
        t0 = float(display[a]["t"])
        if any(not (b <= p["a"] or p["b"] <= a) for p in kept):
            dropped.append(dict(rec, reason="overlaps a stronger pick"))
            continue
        if any(abs(t0 - p["t"]) < float(pc["min_gap_s"]) for p in kept):
            dropped.append(dict(rec, reason=f"within {pc['min_gap_s']} s of a stronger pick"))
            continue
        if len(kept) >= budget:
            dropped.append(dict(rec, reason=f"over the budget of {budget}"))
            continue
        kept.append({"a": a, "b": b, "t": round(t0, 3), "text": " ".join(tokens[a:b]),
                     "speaker": display[a].get("speaker"), "why": why})
    kept.sort(key=lambda p: p["a"])
    return kept, dropped


def pick_punches(display: Sequence[dict[str, Any]], tokens: Sequence[str], hard: set[int] | Sequence[int],
                 cfg: dict[str, Any], analyzer: Any = None, cache_dir: Path | None = None) -> dict[str, Any]:
    """The punch picks for this word stream: from the cache file
    (cache_dir/caption_punch.json, keyed by stream_hash) or ONE model call
    through the analyzer backend. A failed or missing call means no punch
    words - never a held Short."""
    key = stream_hash(display, tokens, cfg)
    cache = Path(cache_dir) / "caption_punch.json" if cache_dir else None
    raw, source = None, "off"
    if cache is not None and cache.exists():
        try:
            got = json.loads(cache.read_text(encoding="utf-8"))
            if got.get("hash") == key:
                raw, source = got.get("raw"), "cache"
        except Exception:  # noqa: BLE001
            raw = None
    if raw is None and analyzer is not None and callable(getattr(analyzer, "_complete", None)):
        seconds = float(display[-1]["t"]) - float(display[0]["t"]) if display else 0.0
        system = PUNCH_PROMPT.format(budget=punch_budget(display, cfg), seconds=seconds)
        try:
            raw = analyzer._complete("caption_punch", SMART_VERSION, system, punch_input(display, tokens),
                                     PUNCH_SCHEMA)
            source = "model"
        except Exception as exc:  # noqa: BLE001
            first = str(exc).splitlines()[0] if str(exc) else ""
            raw, source = None, f"model failed: {type(exc).__name__}: {first}"
    kept, dropped = validate_punches(raw, display, tokens, hard, cfg) if raw is not None else ([], [])
    out = {"hash": key, "version": SMART_VERSION, "source": source, "budget": punch_budget(display, cfg),
           "raw": raw, "kept": kept, "dropped": dropped}
    if cache is not None and source == "model":
        try:
            cache.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    return out


# ---- loudness: shouted words pop harder, quiet words do not pop

_PCM_CACHE: dict[tuple[str, float, float], Any] = {}


def _pcm_span(path: Path, t0: float, t1: float, sr: int = 16000):
    import numpy as np
    k = (str(path), round(t0, 2), round(t1, 2))
    if k not in _PCM_CACHE:
        proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", str(path),
                               "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError("audio decode failed: " + proc.stderr.decode("utf-8", "replace")[-200:])
        _PCM_CACHE.clear()
        _PCM_CACHE[k] = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return _PCM_CACHE[k]


def word_levels(display: Sequence[dict[str, Any]], words: Sequence[Any], source: Path,
                offset_s: float, sr: int = 16000) -> list[float | None]:
    """dBFS RMS of each displayed word in the SOURCE audio: from its first
    source word's start to its last source word's end (`e`, else the next
    word's start, at most 0.8 s), read at src_t - offset_s in `source`."""
    import numpy as np
    by_i = {}
    for k, x in enumerate(words):
        if isinstance(x, dict):
            by_i[x.get("i", k)] = x
    spans: list[tuple[float, float] | None] = []
    for k, d in enumerate(display):
        first, last = by_i.get(d["src"][0]), by_i.get(d["src"][-1])
        if not first or first.get("src_t") is None:
            spans.append(None)
            continue
        s0 = float(first["src_t"]) - float(offset_s)
        if last is not None and last.get("e") is not None and last.get("t") is not None:
            dur = float(last["e"]) - float(first["t"])
        elif k + 1 < len(display):
            dur = float(display[k + 1]["t"]) - float(d["t"])
        else:
            dur = 0.4
        dur = min(max(dur, 0.06), 0.8)
        spans.append((s0, s0 + dur))
    real = [s for s in spans if s]
    if not real:
        return [None] * len(display)
    lo, hi = max(0.0, min(s[0] for s in real) - 0.1), max(s[1] for s in real) + 0.1
    pcm = _pcm_span(Path(source), lo, hi, sr)
    out: list[float | None] = []
    for s in spans:
        if not s:
            out.append(None)
            continue
        a, b = int((s[0] - lo) * sr), int((s[1] - lo) * sr)
        seg = pcm[max(0, a):max(0, b)]
        if seg.size < sr * 0.03:
            out.append(None)
            continue
        out.append(round(20 * math.log10(float(np.sqrt(np.mean(seg ** 2))) + 1e-9), 1))
    return out


def loud_classes(display: Sequence[dict[str, Any]], levels: Sequence[float | None],
                 cfg: dict[str, Any]) -> tuple[list[int], list[float | None]]:
    """(+1 loud / 0 normal / -1 quiet per word, dB relative to the speaker's median).
    Only a content word can be "loud": single-word RMS is noisy and a shout
    spills onto its neighbours (poll-worker Short: "SCREAMED IN MY EAR" put
    +9.3 dB on "IN"), and a hard pop on "IN" or "A" reads as a glitch."""
    lc = cfg["loudness"]
    by_spk: dict[str, list[float]] = {}
    for d, lv in zip(display, levels):
        if lv is not None:
            by_spk.setdefault(str(d.get("speaker")), []).append(float(lv))
    med = {s: sorted(v)[len(v) // 2] for s, v in by_spk.items() if v}
    cls: list[int] = []
    rel: list[float | None] = []
    for d, lv in zip(display, levels):
        m = med.get(str(d.get("speaker")))
        if lv is None or m is None:
            cls.append(0)
            rel.append(None)
            continue
        r = round(float(lv) - m, 1)
        rel.append(r)
        loud = r >= float(lc["loud_db"]) and _is_content(str(d.get("w", "")))
        cls.append(1 if loud else -1 if r <= float(lc["quiet_db"]) else 0)
    return cls, rel


# ---- layout: the plain line(s) and the punch line, stacked on the card's side

POP_MARGIN_PX = 3.0      # ink-to-ink clearance kept between a word at its pop peak and its neighbours


def pop_plan(card: dict[str, Any], cfg: dict[str, Any]) -> list[tuple[float, float]]:
    """(peak %, ms) of each card token's pop when it is spoken: the rail's
    pop_peak / pop_ms, loudness.loud_pop_* for a shouted word, (100, 0) - no
    pop - for a quiet word that is not a punch word and for a token that holds
    two words ("ALL RIGHT."), whose parts share one centre."""
    sm = card.get("smart") or {}
    levels = list(sm.get("level") or [])
    pr = sm.get("punch")
    lc = cfg["loudness"]
    out = []
    for j, tok in enumerate(card["tokens"]):
        lvl = int(levels[j]) if j < len(levels) else 0
        punch = bool(pr) and int(pr[0]) <= j < int(pr[1])
        if len(str(tok).split()) > 1 or (lvl < 0 and not punch):
            out.append((100.0, 0.0))
        elif lvl > 0:
            out.append((float(lc["loud_pop_peak"]), float(lc["loud_pop_ms"])))
        else:
            out.append((float(cfg.get("pop_peak", 106)), float(cfg.get("pop_ms", 110))))
    return out


def line_layout(tokens: Sequence[str], ems: Sequence[float], cfg: dict[str, Any],
                peaks: Sequence[float] | None = None) -> dict[str, Any]:
    """Advance width, ink extent, word centres (relative to the pen), word
    widths and the space after each token of one line whose tokens may differ
    in size (a punch phrase and the plain words after it). The space after a
    token has that token's size - the renderer switches \\fs right before the
    next token.

    RESERVED POP ROOM (integrator 2026-10-05: the shouted WALKED at 118 %
    collided with its neighbours and read IWALKEDAWAY). A word that pops to
    peaks[j] % grows by (peak - 100) / 200 of its width on each side of its
    own centre, so every space is widened by the larger growth of its two
    neighbours (only one word pops at a time) plus POP_MARGIN_PX.
    `space_scale` is each space's \\fscx for the renderer; the layout is fixed
    for the card's whole life, so nothing shifts when a word pops."""
    if not tokens:
        return {"adv": 0.0, "ink_l": 0.0, "ink_r": 0.0, "centres": [], "widths": [], "space_scale": []}
    peaks = list(peaks) if peaks is not None else [100.0] * len(tokens)
    widths = [text_width(tok, _sized(cfg, ems[j])) for j, tok in enumerate(tokens)]
    grow = [max(0.0, (float(peaks[j]) - 100.0) / 200.0 * widths[j]) for j in range(len(tokens))]
    pos, centres, scales = 0.0, [], []
    ink_l = last_r = 0.0
    for j, tok in enumerate(tokens):
        if j:
            sp = text_width(" ", _sized(cfg, ems[j - 1]))
            extra = max(grow[j - 1], grow[j])
            extra = extra + POP_MARGIN_PX if extra > 0 else 0.0
            scales.append(round(100.0 * (sp + extra) / sp, 1) if sp > 0 else 100.0)
            pos += sp * scales[-1] / 100.0
        centres.append(pos + widths[j] / 2.0)
        if j == 0:
            ink_l = text_ink_box(tok, _sized(cfg, ems[j]))[0]
        last_r = pos + text_ink_box(tok, _sized(cfg, ems[j]))[2]
        pos += widths[j]
    return {"adv": pos, "ink_l": ink_l, "ink_r": last_r, "centres": centres, "widths": widths,
            "space_scale": scales}


def _fit_peaks(toks: Sequence[str], ems: Sequence[float], peaks: list[float], cfg: dict[str, Any]) -> list[float]:
    """The pop peaks a line can afford inside safe_width with their room
    reserved: all of them, else no normal pops (shouted words keep theirs),
    else shouted words at the normal peak, else none."""
    normal = float(cfg.get("pop_peak", 106))
    options = [list(peaks),
               [p if p > normal else 100.0 for p in peaks],
               [min(p, normal) if p > normal else 100.0 for p in peaks],
               [100.0] * len(peaks)]
    for opt in options:
        if line_layout(toks, ems, cfg, opt)["adv"] <= float(cfg["safe_width"]):
            return opt
    return options[-1]


def smart_lines(card: dict[str, Any], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The card's lines. No (kept) punch: one plain line. With a punch: the
    words before it on their own plain line above, then the punch phrase at
    ~1.4x with the words after it continuing on the same line at plain size
    (one baseline) - "$500 FINE, two", never an orphan word on a third line.
    A single word before the punch shares the punch line AND its size
    ("I WALKED AWAY" - a small "I" glued to a big word looked broken). The
    punch size shrinks (that line only) until the line fits safe_width with
    its pop room reserved (line_layout); a line that still cannot afford a
    pop gives it up (_fit_peaks). Each line: {k0, k1 (card token range), ems
    (per token), em (largest), punch, peaks, pop_ms, space_scale, width}."""
    toks = list(card["tokens"])
    n = len(toks)
    pr = (card.get("smart") or {}).get("punch")
    E = float(cfg["font_size"])
    plan = pop_plan(card, cfg)
    if not pr:
        specs = [(0, n, [E] * n, E, False)]
    else:
        pa, pb = int(pr[0]), int(pr[1])
        P = float(round(E * float(cfg["punch"]["scale"])))
        k0 = pa if pa >= 2 else 0

        def ems_for(p: float) -> list[float]:
            return [p if k0 + k < pb else E for k in range(n - k0)]

        def width(p: float) -> float:
            return line_layout(toks[k0:], ems_for(p), cfg, [plan[j][0] for j in range(k0, n)])["adv"]

        while P > E and width(P) > float(cfg["safe_width"]):
            P -= 1.0                                    # shrink-to-fit the punch line only
        specs = ([(0, k0, [E] * k0, E, False)] if k0 > 0 else []) + [(k0, n, ems_for(P), P, True)]
    lines = []
    for a, b, ems, em, punch in specs:
        peaks = _fit_peaks(toks[a:b], ems, [plan[j][0] for j in range(a, b)], cfg)
        lay = line_layout(toks[a:b], ems, cfg, peaks)
        lines.append({"k0": a, "k1": b, "ems": ems, "em": em, "punch": punch, "peaks": peaks,
                      "pop_ms": [plan[j][1] if peaks[j - a] > 100 else 0.0 for j in range(a, b)],
                      "space_scale": lay["space_scale"], "width": round(lay["adv"], 1)})
    return lines


def smart_geometry(card: dict[str, Any], style: dict[str, Any], tag: bool = True) -> dict[str, Any]:
    """Where everything of a smart card goes on the 1080x1920 canvas.
    Lines are \\an5-anchored: `x` = the anchor x that centres the line's
    visual box (ink + outline + shadow) on rail_x (+ the card's calibration
    shift), `y` = the anchor y that puts the cap ink of its largest size at
    `ink_cy`; `word_cx` / `word_y` = the anchor of each word drawn alone (the
    pop overlay), on the line's baseline. The block keeps the classic rail's
    edges: a defendant card's ink bottom and a Boyd card's ink top sit where
    the one-line card's did; a seam card's block is centred where it was.
    With `tag`, the pill over the block (when the card carries one)."""
    cfg = smart_cfg(style)
    vm = font_vmetrics(str(cfg["font"]))
    off = vm["asc"] - vm["cell"] / 2.0 - vm["cap"] / 2.0         # cap ink centre below the \an5 anchor, in em
    base_off = vm["asc"] - vm["cell"] / 2.0                      # baseline below the \an5 anchor, in em
    E = float(cfg["font_size"])
    outline, shadow = float(cfg.get("outline", 6)), float(cfg.get("shadow", 2))
    rail_x = float(cfg.get("rail_x", 540))
    base_y = float(int(cfg.get("rail_y", 960)))
    gap = float(cfg.get("side_gap_px", 16))
    line_gap = float(cfg["punch"]["line_gap_px"])
    sm = card.get("smart") or {}
    lines = [dict(ln) for ln in (sm.get("lines") or smart_lines(card, cfg))]
    heights = [vm["cap"] * float(ln["em"]) for ln in lines]
    # vertical pop room: a word at its peak also grows up and down around its centre
    vgrow = [max([0.0] + [(float(p) - 100.0) / 200.0 * vm["cap"] * float(e)
                          for p, e in zip(ln.get("peaks") or [], ln["ems"])]) for ln in lines]
    # line_gap_px is the clear gap between the two lines' OUTLINES (ink gap = it + 2 outlines)
    gaps = [line_gap + 2 * outline + max(vgrow[k], vgrow[k + 1]) for k in range(len(lines) - 1)]
    block_h = sum(heights) + sum(gaps)
    side = str(card.get("side") or "center")
    if side == "above":
        top = base_y - gap - vm["desc"] * E - block_h
    elif side == "below":
        top = float(card.get("y_top", base_y + gap)) + (vm["asc"] - vm["cap"]) * E
    else:
        rail_eff = base_y + float(cfg.get("rail_y_offset", 0.0) or 0.0)
        top = rail_eff + off * E - block_h / 2.0
    x0 = sm.get("x_left0", card.get("x_left"))
    shift = float(card.get("x_left") or 0) - float(x0 or 0) if x0 is not None else 0.0
    toks = list(card["tokens"])
    y = top
    for li, (ln, h) in enumerate(zip(lines, heights)):
        lay = line_layout(toks[ln["k0"]:ln["k1"]], ln["ems"], cfg, ln.get("peaks"))
        M = float(ln["em"])
        ln["x"] = round(rail_x + shift + lay["adv"] / 2.0 - (lay["ink_l"] + lay["ink_r"] + shadow) / 2.0, 1)
        ln["ink_cy"] = round(y + h / 2.0, 1)
        ln["y"] = round(ln["ink_cy"] - off * M, 1)
        ln["ink_top"], ln["ink_bottom"] = round(y, 1), round(y + h, 1)
        pen = ln["x"] - lay["adv"] / 2.0
        ln["word_cx"] = [round(pen + c, 1) for c in lay["centres"]]
        ln["word_y"] = [round(ln["y"] + base_off * (M - float(e)), 1) for e in ln["ems"]]
        ln["word_w"] = [round(w, 1) for w in lay["widths"]]
        y += h + (gaps[li] if li < len(gaps) else 0.0)
    width = max(float(ln["width"]) for ln in lines) + 2 * outline + shadow
    out: dict[str, Any] = {
        "lines": lines, "off_em": off,
        "block": [round(rail_x + shift - width / 2.0, 1), round(top - outline, 1),
                  round(rail_x + shift + width / 2.0, 1), round(top + block_h + outline + shadow, 1)]}
    tg = sm.get("tag")
    if tag and tg:
        tc = cfg["speaker_tag"]
        tvm = font_vmetrics(str(tc["font"]))
        fs = float(tc["font_size"])
        tw = text_width(str(tg["text"]), _sized(cfg, fs, str(tc["font"]))) * 1.06   # libass emboldens it (\b1)
        ph = tvm["cap"] * fs + 2 * float(tc["pad_y"])
        pw = tw + 2 * float(tc["pad_x"])
        pb = top - outline - float(tc["gap_px"])
        pt = pb - ph
        if side == "below" and pt < base_y + 2:      # never across the seam onto the other person's half
            pt = base_y + 2
            pb = pt + ph
        toff = tvm["asc"] - tvm["cell"] / 2.0 - tvm["cap"] / 2.0
        cx = rail_x + shift
        out["tag"] = {"text": tg["text"], "box": [round(cx - pw / 2.0, 1), round(pt, 1),
                                                  round(cx + pw / 2.0, 1), round(pb, 1)],
                      "x": round(cx, 1), "y": round((pt + pb) / 2.0 - toff * fs, 1)}
        out["block"][1] = min(out["block"][1], round(pt, 1))
    return out


def face_rows(top: Sequence[Any] | None, bottom: Sequence[Any] | None = None,
              bottom_offset_y: float = 0.0) -> list[dict[str, Any]]:
    """Face boxes on the canvas as {t, slot, x, y, w, h} from layout's
    (output second, Box) samples; `bottom` boxes come in slot coordinates
    and are moved down by bottom_offset_y (the divider)."""
    rows = []
    for slot, items, dy in (("top", top or [], 0.0), ("bottom", bottom or [], float(bottom_offset_y))):
        for t, b in items:
            rows.append({"t": float(t), "slot": slot, "x": float(b.x), "y": float(b.y) + dy,
                         "w": float(b.w), "h": float(b.h)})
    return rows


def _covers_face(card: dict[str, Any], geo: dict[str, Any], faces: Sequence[dict[str, Any]],
                 eye_clear_frac: float = 0.15) -> bool:
    """Would this smart block cover a face during the card's life? A block
    must not touch the top subject's face box; on Boyd's half it must stay
    above her eye line minus 15 % of a face height (the rule
    layout.boyd_captions_off_face uses; the eye line is taken at 42 % of the
    face box)."""
    if not faces:
        return False
    t0, t1 = float(card["start_s"]) - 0.4, float(card.get("clear_s", card["end_s"])) + 0.4
    x0, y0, x1, y1 = geo["block"]
    for f in faces:
        if not t0 <= f["t"] <= t1:
            continue
        if f["x"] + f["w"] <= x0 or x1 <= f["x"]:
            continue
        if f["slot"] == "bottom":
            if y1 > f["y"] + 0.42 * f["h"] - eye_clear_frac * f["h"] and y0 < f["y"] + f["h"]:
                return True
        elif y0 < f["y"] + f["h"] and f["y"] < y1:
            return True
    return False


def smart_pass(cres: dict[str, Any], words: Sequence[Any], style: dict[str, Any] | None,
               hard_breaks: Sequence[int] | None = None, analyzer: Any = None, cache_dir: Path | None = None,
               audio: tuple[Path, float] | None = None, faces: Sequence[dict[str, Any]] | None = None
               ) -> dict[str, Any]:
    """Captions 2.0 on a plan_captions() result. Returns the (re-planned when
    there are punches) result with every card annotated in card["smart"]:
    {punch: [a, b) card token range or None, lines, level / level_db: per-token
    loudness, tag: {text} or None, x_left0}. cres["smart"] summarises the pass
    and is also written to cache_dir/caption_smart.json. Style classic (or a
    non-karaoke mode) returns cres untouched; any failure returns the classic
    plan (recorded), never a held Short."""
    if not smart_on(style):
        return cres
    cfg = smart_cfg(style)
    summary: dict[str, Any] = {"version": SMART_VERSION}
    try:
        display = cres["display"]
        tokens = display_tokens(display, bool(cfg.get("uppercase", True)))
        hb = set(cres.get("hard_breaks") or [])
        picks: dict[str, Any] = {"kept": [], "dropped": [], "source": "off"}
        if cfg["punch"].get("enabled", True) and display:
            picks = pick_punches(display, tokens, hb, cfg, analyzer, cache_dir)
        summary["punch"] = {k: picks.get(k) for k in ("source", "budget", "kept", "dropped", "hash")}
        out = cres
        if picks["kept"]:
            again = plan_captions(words, dict(style or {}, punch_spans=[[p["a"], p["b"]] for p in picks["kept"]]),
                                  hard_breaks, None)
            if display_tokens(again["display"], bool(cfg.get("uppercase", True))) == tokens:
                out = again
            else:                                    # a deterministic cleanup cannot differ; never guess
                summary["punch"]["replan"] = "display changed; punches dropped"
                picks["kept"] = []
        cls: list[int] = [0] * len(display)
        rel: list[float | None] = [None] * len(display)
        if cfg["loudness"].get("enabled", True) and audio is not None and display:
            try:
                levels = word_levels(display, words, Path(audio[0]), float(audio[1]))
                cls, rel = loud_classes(display, levels, cfg)
                summary["loudness"] = {"loud": sum(1 for c in cls if c > 0), "quiet": sum(1 for c in cls if c < 0),
                                       "words": len(cls),
                                       "loud_words": [tokens[k] for k, c in enumerate(cls) if c > 0][:60]}
            except Exception as exc:  # noqa: BLE001
                summary["loudness"] = {"error": f"{type(exc).__name__}: {exc}"}
        tc = cfg["speaker_tag"]
        labels = dict(tc.get("labels") or {})
        last_tag: dict[str, float] = {}
        demoted: list[str] = []
        tags = 0
        for k, c in enumerate(out["cards"]):
            punch = None
            for p in picks["kept"]:
                if c["start"] <= p["a"] and p["b"] <= c["end"]:
                    punch = [p["a"] - c["start"], p["b"] - c["start"]]
            tag = None
            spk = str(c.get("speaker") or "")
            new_turn = k == 0 or str(out["cards"][k - 1].get("speaker") or "") != spk
            if tc.get("enabled", True) and new_turn and labels.get(spk):
                t0 = float(c["start_s"])
                if t0 - last_tag.get(spk, -1e9) >= float(tc["repeat_after_s"]):
                    tag = {"text": str(labels[spk]).upper()}
                    last_tag[spk] = t0
            c["smart"] = {"punch": punch, "tag": tag, "x_left0": c.get("x_left"),
                          "level": [cls[i] for i in range(c["start"], c["end"])],
                          "level_db": [rel[i] for i in range(c["start"], c["end"])]}
            c["smart"]["lines"] = smart_lines(c, cfg)
            if faces:
                if tag and _covers_face(c, smart_geometry(c, cfg), faces):
                    c["smart"]["tag"] = tag = None
                if punch and _covers_face(c, smart_geometry(c, cfg, tag=False), faces):
                    c["smart"]["punch"] = None            # drawn as the classic one-line card instead
                    c["smart"]["lines"] = smart_lines(c, cfg)
                    demoted.append(c["text"])
            tags += 1 if tag else 0
        summary["cards_with_punch"] = [c["text"] for c in out["cards"] if c["smart"]["punch"]]
        summary["punch_demoted_for_face"] = demoted
        summary["tags"] = tags
        out = dict(out, smart=summary)
    except Exception as exc:  # noqa: BLE001
        summary["error"] = f"{type(exc).__name__}: {exc}"
        for c in cres.get("cards") or []:
            c.pop("smart", None)
        out = dict(cres, smart=summary)
    if cache_dir:
        try:
            (Path(cache_dir) / "caption_smart.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    return out
