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
spoken start and the highlight is reported.

THE SHORT ROUTE'S GATE (2026-09-28) is `voiced_gate`: no aligner at all. Each
card's first appearance and each red highlight must sit on voiced audio in the
RENDERED file, so the check cannot share the timing source it is checking.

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


VOICED_DB = -45.0      # a 10 ms frame louder than this is voice (the mastered Short)
VOICED_WINDOW_S = 0.15


def envelope_db(samples, sr, hop_s=0.01):
    """10 ms RMS level of mono samples, dBFS."""
    import numpy as np
    n = max(1, int(round(sr * hop_s)))
    k = len(samples) // n
    frames = np.asarray(samples[:k * n], dtype=np.float64).reshape(k, n)
    return 10.0 * np.log10((frames ** 2).mean(axis=1) + 1e-12)


def voiced_onset(env_db, t, hop_s=0.01, floor_db=VOICED_DB, max_s=0.6):
    """The first 10 ms frame at or after t louder than floor_db, within
    max_s; None if the voice does not start there."""
    a = max(0, int(t / hop_s))
    for i in range(a, min(len(env_db), a + int(max_s / hop_s) + 1)):
        if env_db[i] > floor_db:
            return round(i * hop_s, 3)
    return None


def speech_floor(env_db, cap_db=VOICED_DB):
    """The level that counts as voice in THIS recording: room tone + 20 dB,
    capped at cap_db so a noisy room never lowers the bar."""
    import numpy as np
    if not len(env_db):
        return cap_db
    return min(cap_db, float(np.percentile(np.asarray(env_db, dtype=float), 10)) + 20.0)


def voiced_gate(ass_path, env_db, hop_s=0.01, active="&H000000FF", floor_db=VOICED_DB,
                window_s=VOICED_WINDOW_S):
    """(ok, record) for the Short route, measured on the SOUND, not on any
    aligner (2026-09-28: the whisper gate re-timed the cards to whisper on the
    render and then checked them against the same words, so it could not
    fail - and cards ran up to 1.06 s ahead of the voice). Every card's first
    appearance and every red highlight must land on voiced audio: some 10 ms
    frame in [t, t + window_s] louder than floor_db. ok is False when nothing
    was checked. The floor follows the recording: 20 dB over its room tone
    (10th percentile), never looser than floor_db (bHAuH5U4NYI:8338: a quiet
    "THIS" at -47 dBFS over -77 dB room tone was speech, not silence)."""
    floor_db = speech_floor(env_db, floor_db)
    marks, starts = [], set()
    for w, t in first_visible(ass_path):
        if t not in starts:
            starts.add(t)
            marks.append(("card", w, t))
    marks += [("highlight", w, t) for w, t in highlighted(ass_path, active)]
    early = []
    for kind, w, t in marks:
        a, b = max(0, int(t / hop_s)), int((t + window_s) / hop_s) + 1
        level = float(max(env_db[a:b])) if len(env_db[a:b]) else -120.0
        if level <= floor_db:
            early.append({"kind": kind, "w": w, "t": round(t, 3), "max_db": round(level, 1)})
    rec = {"method": f"voiced audio: max 10 ms level > {floor_db:.0f} dBFS within {window_s:.2f} s",
           "cards": sum(1 for m in marks if m[0] == "card"),
           "highlights": sum(1 for m in marks if m[0] == "highlight"),
           "early": len(early), "early_marks": early[:20]}
    rec["ok"] = bool(marks) and not early
    return rec["ok"], rec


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
        # CONTROL 6 (voiced gate, 2026-09-28): the same card against SOUND.
        # Voice exactly under each word PASSES; the voice starting 0.3 s later
        # than the words (the drawn card and highlights ahead of it) FAILS.
        import numpy as np
        sr = 16000

        def tone_under(words_):
            x = np.zeros(int(sr * 5.0))
            for w in words_:
                a, b = int(w["s"] * sr), int(w["e"] * sr)
                x[a:b] = 0.2 * np.sin(np.arange(b - a) * 2 * np.pi * 200 / sr)
            return envelope_db(x, sr)
        chk("voiced gate: voice under every card/highlight PASSES", voiced_gate(full, tone_under(kw))[0], True)
        g, rec = voiced_gate(full, tone_under([dict(w, s=w["s"] + 0.3, e=w["e"] + 0.3) for w in kw]))
        chk("voiced gate: card + highlights 0.3 s ahead of the voice FAIL", (g, rec["early"] > 0), (False, True))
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
