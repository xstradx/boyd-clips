# -*- coding: utf-8 -*-
"""THE Short validator - one gate, used by the render QC and by readiness.

spec/SPEC.md §4 (2026-09-28). A Short is refused when:

  * it runs past YouTube's 3-minute Shorts limit, or is too short (MIN_S) to
    hold a hook and a payoff;
  * Boyd is not on the BOTTOM tile (and the defendant on top);
  * Boyd's identity on her tile was not verified by face recognition;
  * the "FULL VIDEO OUT NOW" end card, or its whoosh, is missing.

`evidence` is the record the Short route writes into the manifest
(short_editor.validator.evidence); readiness re-reads it and re-checks the
duration against the file's own.
"""
from __future__ import annotations

from typing import Any

# No target length (Nathan 2026-09-28: "there shouldnt be a set limit thats
# literally limiting you if it fits it fits"). MAX_S is YouTube's Shorts
# maximum; MIN_S only catches a broken cut with no room for a hook and a payoff.
MIN_S, MAX_S = 10.0, 180.0
END_CARD_TEXT = "FULL VIDEO OUT NOW"
END_CARD_CHOICES = {END_CARD_TEXT, "TEXAS TRIAL TRACKER"}


def problems(evidence: dict[str, Any] | None, duration_s: float | None = None) -> list[str]:
    """Every reason this Short may not ship; [] when it passes."""
    ev = dict(evidence or {})
    if not ev:
        return ["no Short validator evidence recorded (rendered before the 2026-09-28 validator)"]
    out: list[str] = []
    dur = duration_s if duration_s is not None else ev.get("duration_s")
    try:
        dur = float(dur)
    except (TypeError, ValueError):
        dur = None
    if dur is None:
        out.append("duration unknown")
    elif not MIN_S <= dur <= MAX_S:
        out.append(f"duration {dur:.2f}s is outside {MIN_S:.0f}-{MAX_S:.0f}s (hook+payoff floor, YouTube Shorts maximum)")
    lay = ev.get("layout") or {}
    if lay.get("top") != "defendant" or lay.get("bottom") != "boyd":
        out.append(f"layout top={lay.get('top')!r} bottom={lay.get('bottom')!r}: the defendant must be on top "
                   f"and Boyd on the bottom")
    if lay.get("mode", "duo_fill") != "duo_fill":
        out.append(f"render mode {lay.get('mode')!r}: the Short is the fixed 50/50 stack (duo_fill)")
    ident = ev.get("boyd_identity") or {}
    try:
        score, thr = float(ident.get("median_cosine")), float(ident.get("threshold"))
    except (TypeError, ValueError):
        score, thr = None, None
    if not ident.get("verified") or score is None or thr is None or score < thr:
        out.append(f"Boyd's identity is unverified (median cosine {ident.get('median_cosine')}, "
                   f"threshold {ident.get('threshold')})")
    card = ev.get("end_card") or {}
    expected = card.get('expected_text', END_CARD_TEXT)
    if expected not in END_CARD_CHOICES or card.get("text") != expected or not card.get("text_present"):
        out.append(f"the {expected!r} end card is missing from the frames")
    if not card.get("whoosh_audible"):
        out.append("the end card's whoosh is not audible in the file")
    return out


def validate(evidence: dict[str, Any] | None, duration_s: float | None = None) -> dict[str, Any]:
    probs = problems(evidence, duration_s)
    return {"ok": not probs, "problems": probs, "evidence": evidence or {}}
