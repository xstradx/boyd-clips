# -*- coding: utf-8 -*-
"""One checker for a finished review folder, against every defect Nathan has flagged.

    python tools/check_short.py out/review/<case>      -> PASS/FAIL per item, exit 1 on any FAIL
    python tools/check_short.py --selftest             -> known-bad folders must FAIL their item

Items (each prints PASS, FAIL, N/A or UNMEASURED with its evidence):
  1 opener is paperwork / greeting / a bare "all right"
  2 a kept stretch starts mid-sentence or on a connector (an opening connector before a question is fine)
  3 the ending is a choice ("X or Y"), a hypothetical or a question, not the order
  4 a caption sits on the wrong half for its words' speaker, or captions "other"
  5 garbage / looped caption text (a phrase repeated 3+ times)
  6 a caption card or red highlight drawn before its word is voiced (check_reveal.voiced_gate)
  7 the end card covers the last spoken word
  8 subject off-centre in visual_qc (|x - 540| > 40 px)
  9 a word chopped at a cut, or dead air over 2.5 s, measured on the rendered audio
 10 profanity left uncensored in the captions
 11 weak copy: question thumbnail/cover text, or packaging click_check.weak non-empty
 12 render_watch.json critical issues
UNMEASURED means the file the item needs is not in the folder: that is not a pass.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, os.path.join(ROOT, "src")]

import check_reveal  # noqa: E402

HALF = {"defendant": "top", "boyd": "bottom", "other": "seam", "unknown": "seam"}  # speaker half; others on the divider
PAPERWORK = re.compile(r"state your (full )?name|lower your hand|raise your (right )?hand|for the record|"
                       r"good (morning|afternoon)|\bcalling\b|cause number|announce|\bhello\b")
BARE = {"all right", "alright", "okay", "ok", "all right all right"}
CONNECTORS = {"and", "so", "but", "because", "or", "well", "then", "that's", "like", "um", "uh", "which"}
QUESTION_OPENERS = {"why", "what", "how", "who", "where", "when", "which", "did", "do", "does", "are", "is",
                    "was", "were", "have", "has", "can", "could", "will", "would", "should"}
HYPOTHETICAL = re.compile(r"\b(if|might|unless|whether)\b|\bor\b")
CUT_DB = -30.0     # speech this loud straddling a cut point is a chopped word
DEAD_AIR_S = 2.5
OFF_CENTRE_PX = 40


def _load(folder, name):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _speakers(folder, plan):
    """speakers_words.json by word index: this folder's, else the base case folder's."""
    sw = _load(folder, "speakers_words.json")
    if sw is None and plan:
        vid, num = plan["case_key"].split(":")
        name = os.path.basename(os.path.normpath(folder))
        base = name[:name.find(f"{vid}_{num}") + len(f"{vid}_{num}")]
        sw = _load(os.path.join(os.path.dirname(os.path.normpath(folder)), base), "speakers_words.json")
    return {w["i"]: w.get("label") for w in sw or [] if "i" in w}


def _ass_events(path):
    """[(start, half, visible_text)] for positioned caption events."""
    out = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for ln in f:
            parts = ln.rstrip("\n").split(",", 9)
            m = re.search(r"\\an(\d)\\pos\((\d+),(\d+)\)", parts[-1]) if ln.startswith("Dialogue:") else None
            if not m:
                continue
            an, y = int(m.group(1)), int(m.group(3))
            centre = y - 50 if an <= 3 else (y + 50 if an >= 7 else y)
            out.append((check_reveal.ass_seconds(parts[1]), "seam" if abs(centre - 960) <= 20 else "top" if centre < 960 else "bottom",
                        " ".join(check_reveal.visible_tokens(parts[9]))))
    return out


def _env(short):
    return check_reveal.envelope_db(__import__("boydclips.cta", fromlist=["_pcm"])._pcm(short, sr=16000), 16000)


def check(folder):
    """[(item, status, evidence)]."""
    plan = _load(folder, "short_plan.json")
    short = os.path.join(folder, "short.mp4")
    # a sped-up Short is checked on its 1x master (captions and plan are 1x)
    if os.path.exists(os.path.join(folder, "short_1x.mp4")):
        short = os.path.join(folder, "short_1x.mp4")
    ass = os.path.join(folder, "captions.ass")
    has_short, has_ass = os.path.exists(short), os.path.exists(ass)
    beats = (plan or {}).get("beats") or []
    stream = (plan or {}).get("word_stream") or []
    res = []

    def put(n, bad, evidence, ok_msg="ok"):
        res.append((n, "FAIL" if bad else "PASS", evidence if bad else ok_msg))

    # 1 opener
    if beats:
        t = " ".join(_words(beats[0]["text"]))
        put(1, bool(PAPERWORK.search(t)) or t in BARE, f"opener: {beats[0]['text']!r}", f"opener: {beats[0]['text']!r}")
    else:
        res.append((1, "UNMEASURED", "no short_plan beats"))

    # 2 stretch starts
    if plan and stream:
        # capitals mean a sentence start only in a punctuated stream (YouTube
        # auto-captions are lowercase with the odd capital: bHAu "Rehabilitation")
        cased = sum(1 for w in stream if w["w"].rstrip()[-1:] in ".?!") >= max(3, len(stream) // 20)
        bad = []
        segs = plan["segments"]
        # a zero-gap join is continuous audio, not a cut (bHAu 8338 false alarm)
        starts = [s for k, (s, _e) in enumerate(segs) if k == 0 or abs(s - segs[k - 1][1]) > 1e-3]
        for k, s in enumerate(starts):
            i = next((i for i, w in enumerate(stream) if w["src_t"] >= s - 0.1), None)
            w = stream[i] if i is not None else None
            first = (_words(w["w"]) or [""])[0] if w else ""
            nxt = (_words(stream[i + 1]["w"]) or [""])[0] if i is not None and i + 1 < len(stream) else ""
            # "So why are you..." opening a Short is natural; a connector is a
            # fragment at an interior cut, or at the opening when no question follows
            spoken_question = k == 0 and nxt in QUESTION_OPENERS
            # the previous kept word is the source word right before: only a
            # pause was cut (h0UH 6582 "...you've | had three motions")
            pause_only = (i is not None and i > 0 and "i" in w and "i" in stream[i - 1]
                          and w["i"] == stream[i - 1]["i"] + 1)
            if pause_only:
                continue
            connector = first in CONNECTORS and not spoken_question
            lower = cased and w and w["w"][:1].islower() and not spoken_question
            if w and f"{w['t']:.2f}s starts on {w['w']!r}" not in bad and (connector or lower):
                bad.append(f"{w['t']:.2f}s starts on {w['w']!r}")
        put(2, bad, "; ".join(bad), f"{len(plan['segments'])} stretches start clean")
    else:
        res.append((2, "UNMEASURED", "no short_plan word_stream"))

    # 3 ending
    if beats:
        end = beats[-1]["text"]
        put(3, bool(HYPOTHETICAL.search(end.lower())) or end.rstrip().endswith("?"), f"ending: {end!r}", f"ending: {end!r}")
    else:
        res.append((3, "UNMEASURED", "no short_plan beats"))

    # 4 caption side
    sw = _speakers(folder, plan)
    man = _load(folder, "manifest.json") or {}
    for r in ((man.get("short_editor") or {}).get("render_watch_repair") or {}).get("relabelled") or []:
        for w in stream or []:
            if abs(w["t"] - r["t"]) < 1e-3 and "i" in w:
                sw[w["i"]] = r["to"]
    if has_ass and stream:
        bad = []
        for t, half, text in _ass_events(ass):
            w = min(stream, key=lambda w: abs(w["t"] - t))
            if abs(w["t"] - t) > 0.25:
                continue
            who = sw.get(w["i"], w.get("speaker"))
            if who in HALF and HALF[who] != half:
                bad.append(f"{t:.2f}s {text!r} on {half}, spoken by {who}")
        seen, uniq = set(), []
        for b in bad:  # one line per card
            k = b.split(" ", 1)[1]
            if k not in seen:
                seen.add(k)
                uniq.append(b)
        put(4, uniq, f"{len(uniq)} card(s): " + "; ".join(uniq[:6]),
            f"every card on its speaker's half ({'speakers_words' if sw else 'plan labels'})")
    else:
        res.append((4, "UNMEASURED", "needs captions.ass and short_plan word_stream"))

    # 5 looped text
    texts = [e[2] for e in _ass_events(ass)] if has_ass else []
    texts = [b["text"] for b in beats] + [c.get("text", "") for c in (plan or {}).get("captions") or []] + texts
    loops = set()
    for text in texts:
        w = _words(text)
        for n in (1, 2, 3, 4):
            reps = 4 if n == 1 else 3
            for i in range(len(w) - n * reps + 1):
                if all(w[i + k * n:i + k * n + n] == w[i:i + n] for k in range(reps)):
                    loops.add(" ".join(w[i:i + n]))
    if texts:
        put(5, loops, "repeated 3+ times: " + ", ".join(sorted(loops)), "no looped phrase")
    else:
        res.append((5, "UNMEASURED", "no caption text"))

    env = _env(short) if has_short else None
    # 6 reveal on voiced audio
    if has_short and has_ass:
        ok, rec = check_reveal.voiced_gate(ass, env)
        put(6, not ok, f"{rec['early']} mark(s) before voice: {rec['early_marks'][:5]}",
            f"{rec['cards']} cards, {rec['highlights']} highlights all on voice")
    else:
        res.append((6, "UNMEASURED", "needs short.mp4 and captions.ass"))

    # 7 end card over speech
    ec = os.path.join(folder, "short_end_card.ass")
    if os.path.exists(ec) and stream:
        starts = [check_reveal.ass_seconds(l.split(",")[1]) for l in open(ec, encoding="utf-8", errors="ignore")
                  if l.startswith("Dialogue:")]
        last = max(w["e"] for w in stream)
        if starts:
            put(7, min(starts) < last, f"end card at {min(starts):.2f}s, last word ends {last:.2f}s",
                f"end card at {min(starts):.2f}s after last word {last:.2f}s")
        else:
            res.append((7, "PASS", "no end card event"))
    else:
        res.append((7, "UNMEASURED", "needs short_end_card.ass and word_stream"))

    # 8 subject centring
    qc = _load(folder, "visual_qc.json")
    if qc:
        bad = [f"{f['label']} {k} x={f[k][0]:.0f}" for f in qc["frames"] for k in ("top_subject", "bottom_subject")
               if f.get(k) and abs(f[k][0] - 540) > OFF_CENTRE_PX]
        put(8, bad, "; ".join(bad), "all subjects within 40 px of centre")
    else:
        res.append((8, "UNMEASURED", "no visual_qc.json"))

    # 9 chopped cuts and dead air
    if has_short and plan:
        from boydclips.render import detect_silences
        dead = [f"{a:.2f}-{b:.2f}s" for a, b in detect_silences(short, min_silence_s=DEAD_AIR_S)]
        cuts, acc = [], 0.0
        segs = plan["segments"]
        for k, (s, e) in enumerate(segs[:-1]):
            acc += e - s
            if abs(segs[k + 1][0] - e) <= 1e-3:
                continue          # zero-gap join: the audio runs straight through
            i = int(round(acc / 0.01))  # loud on BOTH sides of the cut: the cut went through a word
            lvl = min(float(max(env[max(0, i - 3):i], default=-120)), float(max(env[i:i + 3], default=-120)))
            if lvl > CUT_DB:
                cuts.append(f"cut {acc:.2f}s at {lvl:.0f} dB")
        put(9, dead or cuts, "; ".join([f"dead air {d}" for d in dead] + cuts),
            f"{len(plan['segments']) - 1} cuts under {CUT_DB:.0f} dB, no silence over {DEAD_AIR_S}s")
    else:
        res.append((9, "UNMEASURED", "needs short.mp4 and short_plan"))

    # 10 profanity
    if texts:
        from boydclips.censor import has_profanity
        bad = sorted({t for t in texts if has_profanity(t)})
        put(10, bad, "uncensored: " + "; ".join(bad[:5]), "no uncensored profanity")
    else:
        res.append((10, "UNMEASURED", "no caption text"))

    # 11 weak copy
    pkg = _load(folder, "packaging_fields.json") or ((_load(folder, "manifest.json") or {}).get("packaging"))
    if pkg:
        titles = pkg.get("titles") or pkg.get("brain_titles") or {}
        qs = [f"{k}={v!r}" for k, v in titles.items() if k.endswith(("thumb", "banner", "cover_text"))
              and isinstance(v, str) and (v.strip().endswith("?") or _words(v)[:1] in (["why"], ["what"], ["how"]))]
        weak = list((pkg.get("click_check") or {}).get("weak") or [])
        put(11, qs or weak, "; ".join(qs + [f"click_check.weak={weak}"] * bool(weak)), "no question text, no weak copy")
    else:
        res.append((11, "UNMEASURED", "no packaging_fields.json / manifest packaging"))

    # 12 render watch
    rw = _load(folder, "render_watch.json")
    if rw is None:
        res.append((12, "N/A", "no render_watch.json"))
    else:
        crit = rw.get("critical") or []
        put(12, crit, " | ".join(f"{c.get('t')}s {c.get('what', '')[:90]}" for c in crit), "no critical issues")
    return res


def report(folder):
    res = check(folder)
    print(f"== {folder}")
    for n, st, ev in res:
        print(f"  {n:>2} {st:<10} {ev}")
    verdict = "FAIL" if any(r[1] == "FAIL" for r in res) else (
        "INCOMPLETE" if any(r[1] == "UNMEASURED" for r in res) else "PASS")
    print(f"  SHORT_{verdict}")
    return res, verdict


CONTROLS = [("2026-09-22_2ke8yWbgfnk_5258_v4-offcentre", {8}),
            ("2026-09-22_2ke8yWbgfnk_5258_v5-caption-side", {4}),
            ("2026-06-09_X4fifbLpvYs_4400_short-held", {5, 6}),
            ("2024-03-25_bHAuH5U4NYI_8338_short_only_b3", {1})]


def selftest():
    bad = 0
    for name, want in CONTROLS:
        res, _ = report(os.path.join(ROOT, "out", "review", name))
        hit = {n for n, st, _ in res if st == "FAIL"} & want
        print(f"  control {name}: must FAIL one of {sorted(want)} -> {'OK' if hit else 'MISSED'}")
        bad += not hit
    print("SELFTEST_OK" if not bad else f"SELFTEST_FAIL ({bad} control(s) missed)")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(1 if report(sys.argv[1])[1] == "FAIL" else 0)
