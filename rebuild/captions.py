"""Whole-phrase captions (Nathan, Dec 7): one thought per card, 1-2 lines, Barlow ExtraBold, white with a black outline,
at most one yellow key word. Placement is decided PER CARD from the faces actually on screen in the clean render
(every 0.25 s of the card), inside the platform safe zone, never on a face. If nothing is clear, the card shrinks;
if it still can't fit, it is flagged (and the face-overlap gate fails the video)."""
from __future__ import annotations
import re
from pathlib import Path
import lib

FUNC = {"the", "a", "an", "to", "of", "and", "or", "but", "so", "for", "with", "in", "on", "at", "your", "my", "her", "his",
        "their", "is", "are", "was", "were", "i", "you", "he", "she", "we", "they", "that", "this", "if", "because", "not",
        "don't", "i'm", "it's", "going", "be", "have", "has", "just", "like", "as", "from", "by", "into", "than", "then"}
NUMS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "fifteen",
        "twenty", "thirty", "forty", "fifty", "hundred", "thousand", "no", "not", "never", "i", "you", "she", "he", "we"}
FILLER = {"um", "uh", "uh,", "um,", "mm", "hmm"}

STYLE = {
    "short": {"size": 92, "outline": 6, "shadow": 3, "max_line": 20, "max_chars": 36, "max_words": 8,
              "safe": (60, 230, 940, 1480), "pref_y": 884, "W": 1080, "H": 1920},
    "long": {"size": 72, "outline": 5, "shadow": 2, "max_line": 28, "max_chars": 50, "max_words": 11,
             "safe": (90, 20, 1830, 1060), "pref_y": 915, "W": 1920, "H": 1080},
}


def _clen(words) -> int:
    return len(" ".join(w["word"] for w in words))


def _split_balanced(words: list[dict], n: int, cap2: int) -> list[list[dict]]:
    """Split one sentence's words into as few cards as possible (at least... no more than n) so each fits in 2 lines
    (cap2 chars); among the splits, prefer balanced lengths and avoid breaking after a function word."""
    import itertools
    m = len(words)
    k = n
    while k > 1:
        best = None
        for cuts in itertools.combinations(range(1, m), k - 1):
            idx = (0,) + cuts + (m,)
            parts = [words[idx[i]:idx[i + 1]] for i in range(k)]
            if any(_clen(p) > cap2 for p in parts):
                continue
            lens = [_clen(p) for p in parts]
            score = max(lens) - min(lens)
            score += 8 * sum(1 for p in parts[:-1] if p[-1]["word"].lower().strip(",.?!") in FUNC)
            score += 20 * sum(1 for p in parts if len(p) == 1)
            if best is None or score < best[0]:
                best = (score, parts)
        if best:
            return best[1]
        k -= 1
    if k == 1 and _clen(words) <= cap2:
        return [words]
    # cannot fit even with n parts: fall back to greedy by cap2
    parts, cur = [], []
    for w in words:
        if cur and _clen(cur + [w]) > cap2:
            parts.append(cur); cur = []
        cur.append(w)
    if cur:
        parts.append(cur)
    return parts


def _mk_card(c: list[dict], mode: str, keywords=()) -> dict:
    st = STYLE[mode]
    kw = [k.lower() for k in keywords if k]
    toks = [lib.L.censor(x["word"]) if hasattr(lib.L, "censor") else x["word"] for x in c]
    toks = [re.sub(r"^i(?=$|'|[,.?!])", "I", t) for t in toks]
    toks[0] = toks[0][:1].upper() + toks[0][1:]
    text = " ".join(toks)
    lines = [text]
    if len(text) > st["max_line"] and len(toks) > 1:
        best = min(range(1, len(toks)), key=lambda i: (abs(len(" ".join(toks[:i])) - len(" ".join(toks[i:]))) +
                                                      (6 if toks[i - 1].lower().strip(",.?!") in FUNC | NUMS else 0)))
        lines = [" ".join(toks[:best]), " ".join(toks[best:])]
    key = None
    low = text.lower()
    for k in kw:
        if re.search(r"\b" + re.escape(k) + r"\b", low):
            key = k
            break
    wt = [(re.sub(r"[^a-z0-9']", "", x["word"].lower()), x["start"], x["end"]) for x in c]
    key_t = None
    if key:
        kt = [re.sub(r"[^a-z0-9']", "", z) for z in key.split()]
        for ii in range(len(wt) - len(kt) + 1):
            if [q[0] for q in wt[ii:ii + len(kt)]] == kt:
                key_t = (wt[ii][1], wt[ii + len(kt) - 1][2])
                break
    return {"start": c[0]["start"], "end": c[-1]["end"], "lines": lines, "key": key, "key_t": key_t,
            "last_end": c[-1]["end"], "first_start": c[0]["start"], "words": wt, "seg": c[0].get("seg"),
            "sent_end": bool(c[-1].get("sent_end") or re.search(r"[.?!]$", c[-1]["word"])), "_ws": list(c)}



def chunk(words: list[dict], mode: str, keywords=()) -> list[dict]:
    """words: [{'start','end','word'}] on the OUTPUT timeline -> cards [{'start','end','lines':[..],'key':word or None}]."""
    st = STYLE[mode]
    ws = []
    for w in words:
        if w["word"].strip().lower().strip(",.") in FILLER:
            continue
        if w["word"].startswith("-") and ws and w.get("seg") == ws[-1].get("seg"):   # ASR splits "four -year -old"
            ws[-1] = {**ws[-1], "word": ws[-1]["word"] + w["word"], "end": w["end"]}
            continue
        ws.append(w)
    cards, cur = [], []

    def flush():
        nonlocal cur
        if cur:
            cards.append(cur)
        cur = []

    for w in ws:
        if cur and (w["start"] - cur[-1]["end"] > 0.7 or w.get("seg") != cur[-1].get("seg")):
            flush()
        cand = " ".join(x["word"] for x in cur + [w])
        if cur and (len(cur) >= st["max_words"] or len(cand) > st["max_chars"]) and \
                cur[-1]["word"].lower().strip(",.?!") not in FUNC and \
                not (cur[-1]["word"].lower().strip(",.?!") in NUMS or re.fullmatch(r"\d[\d,.]*", cur[-1]["word"].strip(",.?!"))):
            flush()
        elif cur and len(cand) > st["max_chars"] + 8:
            flush()
        cur.append(w)
        if re.search(r"[.?!]$", w["word"]) or w.get("sent_end") or (re.search(r",$", w["word"]) and len(cur) >= 4):
            flush()   # a card never runs across a sentence end (punct.py marks sent_end)
    flush()
    out = []
    kw = [k.lower() for k in keywords if k]
    for c in cards:
        toks = [lib.L.censor(x["word"]) if hasattr(lib.L, "censor") else x["word"] for x in c]
        toks = [re.sub(r"^i(?=$|'|[,.?!])", "I", t) for t in toks]   # ASR writes "i don't know"
        toks[0] = toks[0][:1].upper() + toks[0][1:]
        text = " ".join(toks)
        lines = [text]
        if len(text) > st["max_line"] and len(toks) > 1:
            best = min(range(1, len(toks)), key=lambda i: (abs(len(" ".join(toks[:i])) - len(" ".join(toks[i:]))) +
                                                          (6 if toks[i - 1].lower().strip(",.?!") in FUNC | NUMS else 0)))
            lines = [" ".join(toks[:best]), " ".join(toks[best:])]
        key = None
        low = text.lower()
        for k in kw:
            if re.search(r"\b" + re.escape(k) + r"\b", low):
                key = k
                break
        wt = [(re.sub(r"[^a-z0-9']", "", x["word"].lower()), x["start"], x["end"]) for x in c]
        key_t = None
        if key:
            kt = [re.sub(r"[^a-z0-9']", "", z) for z in key.split()]
            for ii in range(len(wt) - len(kt) + 1):
                if [q[0] for q in wt[ii:ii + len(kt)]] == kt:
                    key_t = (wt[ii][1], wt[ii + len(kt) - 1][2])
                    break
        out.append({"start": c[0]["start"], "end": c[-1]["end"], "lines": lines, "key": key, "key_t": key_t,
                    "last_end": c[-1]["end"], "first_start": c[0]["start"], "words": wt, "seg": c[0].get("seg"),
                    "sent_end": bool(c[-1].get("sent_end") or re.search(r"[.?!]$", c[-1]["word"])), "_ws": list(c)})
    # sentence-aware tidy-up (round 3): a tiny fragment (1-2 words) that a sentence end or the length limit left on its
    # own joins a SAME-SENTENCE neighbour when the result still fits in 2 lines (2 x max_line + 4 chars). It never joins
    # across a sentence end, a cut (seg) or a pause > 0.7 s. Cards that are fine are left exactly as they were.
    cap2 = max(2 * st["max_line"] + 4, int(st["max_chars"] * 1.4))
    # Long-form frames are 1920 px wide: the caption band fits ~2 lines of 40 chars at full size, so allow a little more.
    if mode == "long":
        cap2 = max(cap2, 80)

    def _joins(prev, c):
        return (not prev.get("sent_end")) and prev.get("seg") == c.get("seg") \
            and c["_ws"][0]["start"] - prev["_ws"][-1]["end"] <= 0.7 \
            and _clen(prev["_ws"] + c["_ws"]) <= cap2

    changed = True
    while changed and len(out) > 1:
        changed = False
        for i, c in enumerate(out):
            if len(c["_ws"]) > 2:
                continue
            back = i > 0 and _joins(out[i - 1], c)
            fwd = i + 1 < len(out) and not c.get("sent_end") and _joins(c, out[i + 1])
            if back and fwd:   # prefer the neighbour that keeps cards balanced
                back = len(out[i - 1]["_ws"]) <= len(out[i + 1]["_ws"])
                fwd = not back
            if back:
                out[i - 1] = _mk_card(out[i - 1]["_ws"] + c["_ws"], mode, keywords); del out[i]
            elif fwd:
                out[i] = _mk_card(c["_ws"] + out[i + 1]["_ws"], mode, keywords); del out[i + 1]
            else:
                continue
            changed = True
            break
    for c in out:
        c.pop("_ws", None)

    # (+ a 60 ms tail), never shorter than MIN_SHOW (a one-word card must still be readable) and never over the next card
    for i, c in enumerate(out):
        nxt = out[i + 1]["start"] - 0.02 if i + 1 < len(out) else c["end"] + 0.6
        c["end"] = min(max(c["end"] + 0.06, c["start"] + MIN_SHOW), nxt)
        c["end"] = max(c["end"], c["start"] + 0.2)
    # a card too short to read (rapid "Yes. / No.") joins the next one instead of flashing or overlapping
    merged = []
    for c in out:
        # never across a cut (a "Yes, sir." from one moment glued to a line from minutes later shows 0.8 s early)
        if merged and not merged[-1].get("sent_end") and merged[-1].get("seg") == c.get("seg") and c["first_start"] - merged[-1]["last_end"] <= 0.35 \
                and merged[-1]["end"] - merged[-1]["start"] < 0.45 and len(merged[-1]["lines"]) == 1 and len(c["lines"]) == 1 \
                and len(merged[-1]["lines"][0]) + len(c["lines"][0]) <= STYLE[mode]["max_chars"]:
            m = merged[-1]
            m["lines"] = [m["lines"][0], c["lines"][0]]
            m["end"] = c["end"]; m["last_end"] = c["last_end"]; m["words"] = m["words"] + c["words"]
            if not m["key"] and c["key"]:
                m["key"], m["key_t"] = c["key"], c["key_t"]
        else:
            merged.append(c)
    return merged


MIN_SHOW = 0.45
TAG_SIZE = {"short": 56, "long": 40}   # Short tags were too small to read on a phone (reviewer, Dec 8)


def tag_wh(text, mode):
    """Box of a Tag (opaque box style) for placement."""
    k = TAG_SIZE[mode] / 40
    return len(text) * 24 * k + 40 * k, 62 * k
BG_FACE = 0.4   # a face shorter than this fraction of the biggest face in the frame is background
_FONT_CACHE = {}


def text_box(lines, size, outline, mode) -> tuple[float, float]:
    """Rendered width/height (px) of a caption block. Measured with PIL on the same font; libass sizes the font so its
    line height equals `size`, which we match by scaling the em until ascent+descent == size."""
    from PIL import ImageFont
    key = size
    if key not in _FONT_CACHE:
        f = ImageFont.truetype(str(lib.FONTS / "Barlow-ExtraBold.ttf"), 100)
        asc, desc = f.getmetrics()
        _FONT_CACHE[key] = ImageFont.truetype(str(lib.FONTS / "Barlow-ExtraBold.ttf"), max(8, int(round(size * 100 / (asc + desc)))))
    f = _FONT_CACHE[key]
    w = max(f.getlength(l) for l in lines)
    h = size * len(lines)
    return 0.92 * w + 2 * outline + 8, h + 2 * outline + 6


class FaceTrack:
    """Face boxes on the clean render, sampled every `step` s (decoded once, streaming)."""

    def __init__(self, video: Path, step=0.25, scale=0.5):
        import subprocess, numpy as np, cv2
        pr = lib.probe(video)
        W, H = pr["width"], pr["height"]
        w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={1 / step},scale={w}:{h}",
                              "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
        self.t, self.boxes = [], []
        k = 0
        while True:
            buf = p.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                break
            img = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            fs = lib.faces_out(img, up=3.0, min_score=0.7)
            self.t.append((k + 0.5) * step)
            bx = [(x0 / scale, y0 / scale, x1 / scale, y1 / scale) for x0, y0, x1, y1 in fs]
            if bx:   # tiny faces far behind the main people (spectators) don't block a caption; the main faces always do
                hm = max(b[3] - b[1] for b in bx)
                bx = [b for b in bx if (b[3] - b[1]) >= BG_FACE * hm]
            self.boxes.append(bx)
            k += 1
        p.wait()
        self.step = step

    def during(self, a, b):
        out = []
        for t, bs in zip(self.t, self.boxes):
            if a - self.step <= t <= b + self.step:
                out.extend(bs)
        return out


def place_box(w, h, faces, safe, pref_y, cx=None, avoid=(), step=8):
    """Best (cx, cy) for a w x h box: inside `safe`, not touching any padded face or `avoid` box, nearest pref_y."""
    x0s, y0s, x1s, y1s = safe
    cx = (x0s + x1s) / 2 if cx is None else cx
    if w > x1s - x0s:
        return None
    pads = [lib.grow(f) for f in faces] + list(avoid)
    best = None
    y = y0s + h / 2
    while y <= y1s - h / 2:
        box = (cx - w / 2, y - h / 2, cx + w / 2, y + h / 2)
        if not any(lib.inter(box, p) for p in pads):
            d = abs(y - pref_y)
            if best is None or d < best[0]:
                best = (d, cx, y)
        y += step
    return None if best is None else (best[1], best[2])


def place_all(cards, track: FaceTrack, mode: str, extra_avoid=lambda a, b: []):
    st = STYLE[mode]
    flags = []
    for c in cards:
        faces = track.during(c["start"], c["end"])
        placed = None
        for k in (1.0, 0.88, 0.76, 0.66):
            size = int(st["size"] * k)
            w, h = text_box(c["lines"], size, st["outline"], mode)
            pos = place_box(w, h, faces, st["safe"], st["pref_y"], avoid=extra_avoid(c["start"], c["end"]))
            if pos:
                placed = (pos[0], pos[1], size, w, h)
                break
        if placed is None:  # last resort: smallest size at the preferred spot, flagged (gate will fail)
            size = int(st["size"] * 0.66)
            w, h = text_box(c["lines"], size, st["outline"], mode)
            placed = ((st["safe"][0] + st["safe"][2]) / 2, st["pref_y"], size, w, h)
            bx = (placed[0] - w / 2, placed[1] - h / 2, placed[0] + w / 2, placed[1] + h / 2)
            # no spot clear of the PADDED faces; still fine if it touches no actual face (the exported-file gate is the judge)
            if any(lib.inter(bx, f) for f in faces) or any(lib.inter(bx, a) for a in extra_avoid(c["start"], c["end"])):
                flags.append({"t": c["start"], "text": " / ".join(c["lines"]), "why": "no face-free spot"})
        c["cx"], c["cy"], c["size"], c["w"], c["h"] = [round(v, 1) if isinstance(v, float) else v for v in placed]
    return flags


def ts(x):
    x = max(0.0, x)
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"


def ass_header(mode):
    st = STYLE[mode]
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {st['W']}", f"PlayResY: {st['H']}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,Barlow ExtraBold,{st['size']},&H00FFFFFF,&H00FFFFFF,&H00101010,&H99000000,0,0,0,0,100,100,0,0,1,"
        f"{st['outline']},{st['shadow']},5,0,0,0,1",
        f"Style: Tag,Barlow ExtraBold,{TAG_SIZE[mode]},&H00FFFFFF,&H00FFFFFF,&H00000000,&HC0000000,0,0,0,0,100,100,1,0,3,10,0,5,0,0,0,1",
        "Style: Card,Archivo Black,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&HD8000000,0,0,0,0,100,100,0,0,3,26,0,5,0,0,0,1",
        "Style: Top,Barlow ExtraBold,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,6,3,5,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"])


def card_text(c):
    out = []
    done = False
    for ln in c["lines"]:
        if c.get("key") and not done:
            m = re.search(r"\b" + re.escape(c["key"]) + r"\b", ln, re.I)
            if m:
                if c.get("key_t"):
                    on = max(0, int(round((c["key_t"][0] - c["start"]) * 1000)))
                    off = max(on + 80, int(round((c["key_t"][1] - c["start"]) * 1000)))
                    # white until the key word is SPOKEN, yellow while it is spoken, white again after
                    tag = (f"{{\\c&H00FFFFFF&\\t({on},{on + 50},\\c&H0000E6FF&)\\t({off},{off + 50},\\c&H00FFFFFF&)}}")
                else:
                    tag = "{\\c&H0000E6FF&}"
                ln = ln[:m.start()] + tag + ln[m.start():m.end()] + "{\\c&H00FFFFFF&}" * (0 if c.get("key_t") else 1) + ln[m.end():]
                done = True
        out.append(ln.replace("{", "{").replace("\\N", " "))
    return "\\N".join(out)


def ass_events(cards, extras):
    ev = []
    for c in cards:
        ev.append(f"Dialogue: 1,{ts(c['start'])},{ts(c['end'])},Cap,,0,0,0,,{{\\an5\\pos({c['cx']:.0f},{c['cy']:.0f})"
                  f"\\fs{c['size']}}}{card_text(c)}")
    for e in extras:
        ev.append(f"Dialogue: {e.get('layer', 2)},{ts(e['start'])},{ts(e['end'])},{e['style']},,0,0,0,,"
                  f"{{\\an5\\pos({e['cx']:.0f},{e['cy']:.0f}){e.get('tags', '')}}}{e['text']}")
    return ev
