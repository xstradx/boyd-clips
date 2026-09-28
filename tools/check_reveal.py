# -*- coding: utf-8 -*-
"""R34 on the RENDERED captions: no word is on screen before it is spoken.

NATHAN_RULES R34 - *"it shows the word exactly like I already knew she was
gonna say that ... that's where it really matters right there in those type of
moments"*. Its check until 2026-09-01 was `caption_short.REVEAL != "off"` - a
check on a SETTING, not on the file. The OFFERUP short that shipped as
LqAneu_GSOM (OFFERUP_SHORT_V7, 2026-08-31) passed that check and its .ass
draws every card whole at card start: 93 of 93 non-leading words legible
before they were spoken, mean 0.45s early, worst 1.90s. That file is kept as
tools/fixtures/OFFERUP_V7_shipped.ass and is this checker's known-bad control.

WHAT IS MEASURED
For every word in the words json, the earliest .ass event in which that word is
VISIBLE (drawn, and not wrapped in the reserve mode's {\\alpha&HFF&} span).
`early = word.s - first_visible`. A word is early when early > tolerance.

THE TOLERANCE is not a guess. It is the aligner's own timing noise, measured
by tools/align_words.py --jitter (the same audio offset by a known amount;
whatever the word starts move by beyond that offset is noise):
    SANCHEZ_SHORT_FINAL.mp4 (the reference)  195/195 words  p95 0.03s
    OFFERUP_SHORT_V7.mp4 (mastered, shipped)  129/136       p95 0.05s
    OFFERUP v4_full.mp4 (raw cut, unmastered) 128/136       p95 0.51s
The floor carries the reference's p95 as captions.reveal_tolerance_s; a word
drawn earlier than that is early by more than the aligner could be wrong.

KARAOKE (2026-09-28). The daily Short draws red-karaoke cards: every event is
the card so far, the word being spoken in the active colour. `check` measures
visibility the same way for them (a karaoke card that draws its whole phrase
on every event is caught exactly like reveal "off": 160/198 Valdez words).
`check_karaoke` adds the highlight: the word drawn in the active colour in an
event must not be highlighted before it is spoken, and the lag between the
spoken start and the highlight is reported. The Short route runs
`gate(...)` on the RENDERED file's aligned words (tools/align_words.py) and
refuses on any early word.

    python tools/check_reveal.py SHORT.ass words.json     -> REVEAL_OK / REVEAL_FAIL
    python tools/check_reveal.py --karaoke SHORT.ass words.json [&H000000FF]
    python tools/check_reveal.py --selftest
"""
import difflib
import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _floor_tol():
    """captions.reveal_tolerance_s from config/short_floor.json, read directly
    so the pipeline can import this checker without the manual chain."""
    with open(os.path.join(ROOT, "config", "short_floor.json"), encoding="utf-8") as f:
        return float(json.load(f)["captions"]["reveal_tolerance_s"])


TOL = _floor_tol()               # floor captions.reveal_tolerance_s
FIXTURE_ASS = os.path.join(ROOT, "tools", "fixtures", "OFFERUP_V7_shipped.ass")
FIXTURE_WORDS = os.path.join(ROOT, "tools", "fixtures", "OFFERUP_V7_words.json")

_TAG = re.compile(r"\{[^}]*\}")


def ass_seconds(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _norm(w):
    return "".join(ch for ch in w.lower() if ch.isalnum())


def visible_tokens(text):
    """Words a viewer can read in this event, in order.

    Override blocks toggle visibility: {\\alpha&HFF&} hides what follows,
    {\\alpha&H00&} shows it again. Everything else inside braces is styling.
    """
    out, hidden, pos = [], False, 0
    for m in _TAG.finditer(text):
        seg = text[pos:m.start()]
        if not hidden:
            out += [w for w in seg.split() if _norm(w)]
        tag = m.group(0).replace(" ", "")
        if "\\alpha&HFF&" in tag:
            hidden = True
        elif "\\alpha&H00&" in tag:
            hidden = False
        pos = m.end()
    seg = text[pos:]
    if not hidden:
        out += [w for w in seg.split() if _norm(w)]
    return out


def first_visible(ass_path):
    """[(token, time)] - each token the moment it first becomes readable.

    Events are read in file order (caption_short writes cards in order and
    steps in order). Consecutive events whose visible words extend the
    previous event's are the same card growing; only the new words count.
    """
    events = []
    with open(ass_path, encoding="utf-8", errors="ignore") as f:
        for ln in f:
            if not ln.startswith("Dialogue:"):
                continue
            parts = ln.rstrip("\n").split(",", 9)
            if len(parts) < 10:
                continue
            events.append((ass_seconds(parts[1]), ass_seconds(parts[2]), parts[9]))
    seen, prev_vis, prev_end = [], [], None
    for st, en, text in events:
        vis = visible_tokens(text)
        # full-line karaoke (Nathan 2026-09-28): the same card re-drawn with
        # the red moved on - identical words, contiguous - adds nothing new
        if (prev_end is not None and abs(st - prev_end) < 0.011
                and [_norm(w) for w in vis] == [_norm(w) for w in prev_vis]):
            prev_end = en
            continue
        same_card = (prev_end is not None and abs(st - prev_end) < 0.011
                     and len(vis) > len(prev_vis)
                     and [_norm(w) for w in vis[:len(prev_vis)]] ==
                     [_norm(w) for w in prev_vis])
        new = vis[len(prev_vis):] if same_card else vis
        seen += [(w, st) for w in new]
        prev_vis, prev_end = vis, en
    return seen


def check(ass_path, words_path, tol=None, verbose=True):
    """(ok, detail). ok is None when too few words could be matched to say."""
    if not os.path.exists(ass_path):
        return False, "no .ass"
    words = json.load(open(words_path, encoding="utf-8"))
    return check_words(ass_path, words, tol)


def check_words(ass_path, words, tol=None, full_line=False):
    """`check` on an in-memory [{s, e, w}] list (the pipeline's aligned words).

    full_line: the whole card is shown at once by design (Nathan 2026-09-28:
    "the line should already have everything then red on just the word"), so
    only each card's FIRST word may not be readable before it is spoken."""
    tol = TOL if tol is None else tol
    if not os.path.exists(ass_path):
        return False, "no .ass"
    words = [w for w in words if _norm(w["w"])]
    seen = first_visible(ass_path)
    ta = [_norm(w["w"]) for w in words]
    tb = [_norm(w) for w, _ in seen]
    early, matched = [], 0
    for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag != "equal":
            continue
        for i, j in zip(range(i0, i1), range(j0, j1)):
            matched += 1
            if full_line and j > 0 and abs(seen[j][1] - seen[j - 1][1]) < 1e-6:
                continue                    # not the card's first word
            d = float(words[i]["s"]) - seen[j][1]
            if d > tol + 1e-9:
                early.append((round(d, 2), words[i]["w"], float(words[i]["s"])))
    if not words or matched < 0.8 * len(words):
        return None, (f"only {matched}/{len(words)} words matched between .ass and "
                      f"words json - reveal UNMEASURED")
    if early:
        ds = [e[0] for e in early]
        worst = max(early)
        return False, (f"{len(early)}/{matched} words readable before spoken "
                       f"(tol {tol:.2f}s): mean {sum(ds)/len(ds):.2f}s early, "
                       f"worst {worst[0]:.2f}s ('{worst[1]}' at {worst[2]:.2f}s)")
    return True, f"{matched}/{len(words)} words matched, none readable before spoken (tol {tol:.2f}s)"


def highlighted(ass_path, active="&H000000FF"):
    """[(token, event_start)] - the word drawn in the active colour, per event."""
    pat = re.compile(r"\{\\c" + re.escape(active) + r"\}([^{]+)\{")
    out = []
    with open(ass_path, encoding="utf-8", errors="ignore") as f:
        for ln in f:
            if not ln.startswith("Dialogue:"):
                continue
            parts = ln.rstrip("\n").split(",", 9)
            if len(parts) < 10:
                continue
            m = pat.search(parts[9])
            if m and _norm(m.group(1)):
                out.append((m.group(1).strip(), ass_seconds(parts[1])))
    return out


def check_karaoke(ass_path, words, active="&H000000FF", tol=None, full_line=False):
    """Karaoke-aware reveal check: visibility (as `check`) AND the red
    highlight. Returns a dict with ok (None = unmeasured), early_visible,
    early_highlight, matched, lag stats (highlight start - spoken start)."""
    tol = TOL if tol is None else tol
    words = [w for w in words if _norm(w["w"])]
    vis_ok, vis_detail = check_words(ass_path, words, tol, full_line=full_line)
    early_vis = 0
    m = re.match(r"(\d+)/(\d+) words readable", vis_detail or "")
    if m:
        early_vis = int(m.group(1))
    hl = highlighted(ass_path, active)
    ta = [_norm(w["w"]) for w in words]
    tb = [_norm(w) for w, _ in hl]
    early, lags, matched = [], [], 0
    for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag != "equal":
            continue
        for i, j in zip(range(i0, i1), range(j0, j1)):
            matched += 1
            lag = hl[j][1] - float(words[i]["s"])
            lags.append(lag)
            if -lag > tol + 1e-9:
                early.append((round(-lag, 2), words[i]["w"], float(words[i]["s"])))
    lags.sort()
    res = {"visible": {"ok": vis_ok, "detail": vis_detail, "early": early_vis},
           "highlight": {"matched": matched, "of": len(words), "early": len(early),
                         "worst_early": max(early) if early else None,
                         "lag_median_s": round(lags[len(lags) // 2], 3) if lags else None,
                         "lag_p95_s": round(lags[min(len(lags) - 1, int(0.95 * len(lags)))], 3) if lags else None},
           "tol_s": tol}
    if vis_ok is None or matched < 0.8 * max(1, len(words)):
        res["ok"] = None
    else:
        res["ok"] = bool(vis_ok) and not early
    return res


def gate(ass_path, words, active="&H000000FF", tol=None, full_line=True):
    """(ok, record) for the Short route: ok only when measured and zero early.
    Default full_line: a card may show whole from its first spoken word; the
    red highlight may never run ahead of the voice."""
    res = check_karaoke(ass_path, words, active, tol, full_line=full_line)
    return res["ok"] is True, res


def selftest():
    ok = True

    def chk(label, got, want):
        nonlocal ok
        hit = (got == want)
        ok &= hit
        print(f"  {'OK  ' if hit else 'MISS'}  {label:58} -> {got} (want {want})")

    # CONTROL 1: the shipped V7 .ass (whole card at card start) must FAIL
    g, det = check(FIXTURE_ASS, FIXTURE_WORDS)
    print(f"  shipped V7: {det}")
    chk("shipped OFFERUP_V7 .ass (reveal off) fails", g, False)
    m = re.search(r"(\d+)/(\d+) words readable.*mean ([\d.]+)s early, worst ([\d.]+)s", det or "")
    if m:
        chk("V7 control reproduces 93 early words", int(m.group(1)), 93)
        chk("V7 control mean early 0.45s", round(float(m.group(3)), 2), 0.45)
        chk("V7 control worst early 1.90s", float(m.group(4)), 1.9)
    # CONTROL 2: the same words rendered by caption_short in the floor's reveal
    # mode must PASS - and in 'off' mode must FAIL, from the same generator
    import tempfile
    import caption_short as C
    import short_engine as _SE
    words = json.load(open(FIXTURE_WORDS, encoding="utf-8"))
    keep = C.REVEAL
    with tempfile.TemporaryDirectory() as d:
        for mode, want in (("reserve", True), ("build", True), ("off", False)):
            C.REVEAL = mode
            cs = C.cards_phrase(words, max_chars=_SE.MAX_CHARS, max_words=_SE.MAX_WORDS,
                                target_chars=_SE.TARGET_CHARS)
            p = os.path.join(d, f"{mode}.ass")
            n = C.build_snap(cs, p, _SE.W, _SE.H, _SE.H // 2)
            g, det = check(p, FIXTURE_WORDS)
            print(f"  {mode:8}: {n} events, {det}")
            chk(f"caption_short reveal={mode!r} -> {'PASS' if want else 'FAIL'}", g, want)
        C.REVEAL = keep
        # CONTROL 3: a hand-made .ass with a reserve-hidden word is not 'seen'
        # until its own event - the alpha parser, both directions
        p = os.path.join(d, "alpha.ass")
        open(p, "w", encoding="utf-8").write(
            "[Events]\n"
            "Dialogue: 0,0:00:01.00,0:00:02.00,Mid,,0,0,0,,{\\pos(540,960)}one {\\alpha&HFF&}two{\\alpha&H00&}\n"
            "Dialogue: 0,0:00:02.00,0:00:03.00,Mid,,0,0,0,,{\\pos(540,960)}one two\n")
        wj = os.path.join(d, "w.json")
        json.dump([{"s": 1.0, "e": 1.5, "w": "one"}, {"s": 2.0, "e": 2.5, "w": "two"}], open(wj, "w"))
        chk("hidden (alpha FF) word counts as unseen", check(p, wj)[0], True)
        json.dump([{"s": 1.0, "e": 1.5, "w": "one"}, {"s": 2.5, "e": 3.0, "w": "two"}], open(wj, "w"))
        chk("a word revealed 0.5s before its start is early", check(p, wj)[0], False)
        json.dump([{"s": 1.0, "e": 1.5, "w": "one"}, {"s": 2.0 + TOL, "e": 3.0, "w": "two"}], open(wj, "w"))
        chk(f"a word revealed exactly tol={TOL}s early is within the aligner's noise",
            check(p, wj)[0], True)
        # CONTROL 4: unmatched words -> None (unmeasured), never a silent pass
        json.dump([{"s": 1.0, "e": 1.5, "w": "alpha"}, {"s": 2.0, "e": 2.5, "w": "beta"}], open(wj, "w"))
        chk("an .ass whose words do not match the json is UNMEASURED (None)",
            check(p, wj)[0], None)
        # CONTROL 5 (karaoke): the daily rail karaoke. Whole-card-per-event
        # (the pre-2026-09-28 render) must FAIL; the hold build must PASS,
        # both from the same cards and the same words.
        sys.path.insert(0, os.path.join(ROOT, "src"))
        from boydclips import render as R
        kw = [{"s": 0.50 + 0.30 * i, "e": 0.75 + 0.30 * i, "w": w}
              for i, w in enumerate("why did you stop reporting to probation".split())]
        card = {"tokens": [w["w"].upper() for w in kw], "words": [[w["s"], w["w"]] for w in kw],
                "start_s": kw[0]["s"], "clear_s": kw[-1]["e"] + 0.4, "x_left": 100, "side": "below"}
        style = {"mode": "karaoke", "active_color": "&H000000FF", "primary_color": "&H00FFFFFF",
                 "font": "Anton", "font_size": 82}
        # Full-line karaoke (Nathan 2026-09-28): the whole card from its first
        # spoken word, red on the current word. PASS in full_line mode...
        full = os.path.join(d, "karaoke_full.ass")
        R.build_rail_ass([card], style, 5.0, R.Path(full))
        res = check_karaoke(full, kw, full_line=True)
        chk("full-line karaoke: card on its first word, red never early", (res["ok"], res["visible"]["early"],
                                                                           res["highlight"]["early"]), (True, 0, 0))
        # ...a card that appears before its FIRST word is spoken FAILS...
        late = [dict(w, s=w["s"] + 0.5) for w in kw]
        res = check_karaoke(full, late, full_line=True)
        chk("a card shown 0.5s before its first word FAILS", (res["ok"], res["visible"]["early"] > 0), (False, True))
        # ...and the red running ahead of the voice FAILS.
        early_hl = [dict(w, s=w["s"] + 0.2) for w in kw]
        res = check_karaoke(full, early_hl, full_line=True)
        chk("a highlight 0.2s before the spoken word FAILS", (res["ok"], res["highlight"]["early"] > 0), (False, True))
    print("SELFTEST_PASS check_reveal" if ok else "SELFTEST_FAIL check_reveal")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--karaoke" in sys.argv:
        args = [a for a in sys.argv[1:] if a != "--karaoke"]
        res = check_karaoke(args[0], json.load(open(args[1], encoding="utf-8")),
                            args[2] if len(args) > 2 else "&H000000FF")
        print(json.dumps(res, indent=1))
        sys.exit(0 if res["ok"] else 1)
    if len(sys.argv) < 3:
        print("usage: check_reveal.py SHORT.ass words.json | --karaoke SHORT.ass words.json | --selftest")
        sys.exit(2)
    g, det = check(sys.argv[1], sys.argv[2])
    print(("REVEAL_OK " if g else ("REVEAL_UNMEASURED " if g is None else "REVEAL_FAIL ")) + det)
    sys.exit(0 if g else 1)
