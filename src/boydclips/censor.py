"""Censor profanity in TEXT only. Audio is never touched.

Channel rule (Nathan, 2026-08-13): "leave the sound in but always cencor it in
the text pls." Testimony audio ships uncensored -- the courtroom record is the
product. Every rendered text surface is censored, because text is what gets
indexed, thumbnailed and read stripped of the footage around it.

Style: first letter kept, middle asterisked, trailing letters kept -> f***ing.
The reader must still know exactly which word was said. Never delete, never
paraphrase.

YouTube's own bleep. Auto-captions replace a profane word with the token
"[ __ ]" (the spaces are NO-BREAK SPACES). The caption cleaner used to strip it
as a bracketed sound cue, so the caption silently lost a word the viewer can
hear. `BLEEP_TEXT` is what it renders as instead: a censored word.

Surnames. The stems below are matched with prefix/suffix latitude so that
"bullshit" and "motherfucking" are caught, but two of them ("cock", "dick")
are also the heads or tails of ordinary surnames: measured 2026-09-28,
Hancock -> Hanc***, Dickson -> D***son, Cockrell, Babcock and Hitchcock were
all being masked. Those two stems are therefore AMBIGUOUS: they are censored
only as a whole word (with a plural or a known profane compound), never as a
fragment of a longer word. `_INNOCENT` stays as the explicit allow-list for the
unambiguous stems' false positives.

Mild words (2026-09-28 behaviour, NOT a policy decision - Nathan decides):
"ass", "damn", "hell", "piss" and "hoe" are NOT censored by this module;
"asshole", "goddamn" and "whore" are.

This lives in the package rather than in scripts/ so the renderer and the
packaging stage can import it. `scripts/censor.py` re-exports it and keeps the
documented CLI path (`python scripts/censor.py in.srt out.srt`) working.
"""

from __future__ import annotations

import re

# Stems, not inflections -- the pattern handles suffixes.
_STEMS = [
    "fuck", "shit", "bitch", "cunt", "cock", "dick", "pussy", "asshole",
    "bastard", "motherfuck", "goddamn", "nigger", "nigga", "faggot", "whore",
    "twat", "wank", "prick", "slut",
]

# Stems that are also common name/word fragments. Censored only as whole words
# (see module docstring): "cock", "cocks", "cocksucker", "dick", "dickhead".
_AMBIGUOUS = {
    "cock": ("", "s", "sucker", "suckers", "sucking"),
    "dick": ("", "s", "head", "heads", "hole", "holes"),
    "prick": ("", "s"),
    # 8BpyYIAS6b8:2532 (2026-10-01): a stolen "smartwatch" was captioned "smart***ch"
    "twat": ("", "s"),
    "wank": ("", "s", "er", "ers", "ing"),
}

# A stem can sit inside a longer word: "bullshit", "dipshit" all carry it. A
# leading \b alone missed those, so the prefix is captured and preserved ->
# "bulls***", which still tells the reader the word.
_PATTERN = re.compile(
    r"\b([a-z]*?)(" + "|".join(sorted(_STEMS, key=len, reverse=True)) + r")([a-z]*)\b",
    re.IGNORECASE,
)

# The cost of the prefix/suffix latitude above is false positives, and on a DWI
# docket "cocktail" is a word that actually gets said. Anything here is exempt
# regardless of what the pattern thinks it found.
_INNOCENT = frozenset(
    {
        "cocktail", "cocktails", "cockpit", "cockroach", "cockroaches", "cocky",
        "cockle", "cockles", "peacock", "peacocks", "shuttlecock",
        "dickens", "dickinson", "dickey", "dickerson",
        "prickly", "prickle", "prickles", "prickling",
        "titmouse", "scunthorpe",
        # surnames seen on the docket (2026-09-28 audit)
        "hancock", "dickson", "cockrell", "babcock", "hitchcock",
    }
)

# YouTube auto-caption bleep: "[ __ ]" with ordinary or no-break spaces.
BLEEP = re.compile(r"\[\s*_{2,}\s*\]")
BLEEP_TEXT = "****"


def _mask(m: re.Match) -> str:
    prefix, stem, suffix = m.group(1), m.group(2), m.group(3)
    whole = (prefix + stem + suffix).lower()
    if whole in _INNOCENT:
        return m.group(0)
    allowed = _AMBIGUOUS.get(stem.lower())
    if allowed is not None and (prefix or suffix.lower() not in allowed):
        # "Hancock", "Dickson": an ambiguous stem inside a longer word is a
        # name or an ordinary word, never masked.
        return m.group(0)
    # keep any leading cluster, keep the stem's first char, star the rest of the
    # stem, keep the suffix
    return prefix + stem[0] + "*" * (len(stem) - 1) + suffix


def unbleep(text: str) -> str:
    """YouTube's "[ __ ]" bleep as a censored word the caption can show."""
    return BLEEP.sub(BLEEP_TEXT, text)


def censor(text: str) -> str:
    """Censor profanity in a string of display text."""
    return _PATTERN.sub(_mask, unbleep(text))


def has_profanity(text: str) -> bool:
    """True only if censoring would actually change the text.

    Asking the pattern directly reports a hit on the _INNOCENT words too, which
    made "we had a cocktail" test positive. A bleep token is already censored
    by YouTube and does not count.
    """
    return _PATTERN.sub(_mask, text) != text
