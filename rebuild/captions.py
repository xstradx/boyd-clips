"""Whole-phrase captions (Nathan, Dec 7; restyled round 4 Dec 8, see STYLE): one thought per card, sentence-aware,
no key-word highlight (round 4: the yellow word was an AI-caption tell). Placement is decided PER CARD from the faces actually on screen in the clean render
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

# Caption look (round 4, Dec 8 evening). Nathan: "the words placing and font looks like ai slop". Rebuilt from real frames
# of the top Boyd channels (rebuild/caption_refs_2026-12-08): the 5.3M-view Short (Judging Judges) and the 2.1M long-form
# (Court Tapes) both use plain white sentence-case text in a condensed humanist sans with normal punctuation, ONE line on
# the seam between the tiles (Short) / 1-2 lines in the black band under the picture (long), no per-word highlight, no
# outline blob, no pop-in, a fixed spot that never jumps around. Font: Fira Sans Extra Condensed SemiBold (closest match on
# the box to the 5.3M Short; exact rival font UNVERIFIED). The Barlow ExtraBold + yellow key-word + floating 2-line block
# look was the 'AI caption' tell. Size is fixed per format (never shrinks: Nathan P5/D9 - split earlier instead).
FONT_NAME = "Fira Sans Extra Condensed SemiBold"
FONT_FILE = "FiraSansExtraCondensed-SemiBold.ttf"
STYLE = {
    # Short: one line, 2-5 words, centred ON the seam between the judge tile (0-820) and the room tile (820-1640), on a
    # dark box (the Judging Judges black seam band). Faces are still avoided: the box moves off the seam only if a face is there.
    "short": {"size": 82, "outline": 14, "shadow": 0, "box": True, "one_line": True, "max_line": 24, "max_chars": 24,
              "max_words": 5, "safe": (30, 230, 1050, 1600), "pref_y": 820, "W": 1080, "H": 1920, "highlight": False},
    # Long: 1-2 lines in the black band under the two panels (panels end at y 750), top edge fixed at y 778 so the text
    # never jumps; up to 9 words (Court Tapes: 5-9).
    # size 74 (was 62 in v19-v22: reviewer 'small for a phone, the band has room'; Nathan D9 wants bigger words)
    "long": {"size": 74, "outline": 2, "shadow": 1, "box": False, "one_line": False, "max_line": 34, "max_chars": 56,
             "max_words": 9, "safe": (90, 20, 1830, 1066), "pref_y": 915, "top": 778, "W": 1920, "H": 1080,
             "highlight": False},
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


def _disp_tokens(c: list[dict]) -> list[str]:
    """Words as shown: normal punctuation from medium.en (punct.py sets w['punct']), 'I' capitalised, a capital only where
    a sentence starts (w['sent_start']: after a sentence end or at a cut), so a card that continues a sentence reads like a
    real subtitle instead of Title-Casing every card."""
    toks = []
    for x in c:
        t = lib.L.censor(x["word"]) if hasattr(lib.L, "censor") else x["word"]
        t = re.sub(r"^i(?=$|'|[,.?!])", "I", t)
        if x.get("sent_start"):
            t = t[:1].upper() + t[1:]
        pu = x.get("punct") or ""
        if pu and not re.search(r"[,.?!]$", t):
            t += pu
        toks.append(t)
    return toks


def _split_line(words: list[dict], cap: int, max_words: int) -> list[list[dict]]:
    """One phrase -> the fewest one-line cards (<= cap chars, <= max_words), never ending a card on a function word or
    leaving a single word alone when avoidable, lengths balanced (round 4: greedy cuts gave 'because that's not the' /
    'agreement.'). Dynamic programming over cut points."""
    n = len(words)
    if n == 0:
        return []
    INF = float("inf")
    cost, back = [0.0] + [INF] * n, [0] * (n + 1)
    for i in range(1, n + 1):
        for j in range(max(0, i - max_words), i):
            part = words[j:i]
            ln = _clen(part)
            if ln > cap and i - j > 1:
                continue
            c = cost[j] + 100 + (cap - ln) ** 2 / 40.0
            if i < n and part[-1]["word"].lower().strip(",.?!") in FUNC:
                c += 60
            if i - j == 1 and n > 1:
                c += 45
            if c < cost[i]:
                cost[i], back[i] = c, j
    parts, i = [], n
    while i > 0:
        parts.append(words[back[i]:i]); i = back[i]
    return parts[::-1]


def _mk_card(c: list[dict], mode: str, keywords=()) -> dict:
    st = STYLE[mode]
    kw = [k.lower() for k in keywords if k] if st.get("highlight", True) else []
    toks = _disp_tokens(c)
    text = " ".join(toks)
    lines = [text]
    if len(text) > st["max_line"] and len(toks) > 1 and not st.get("one_line"):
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
    for i, w in enumerate(ws):   # sentence starts, for the capital letter (see _disp_tokens)
        prev = ws[i - 1] if i else None
        ws[i] = {**w, "sent_start": prev is None or prev.get("seg") != w.get("seg") or bool(prev.get("sent_end"))
                 or bool(re.search(r"[.?!]$", (prev.get("punct") or prev["word"])))}
    cards, cur = [], []

    def flush():
        nonlocal cur
        if cur:
            cards.append(cur)
        cur = []

    one = st.get("one_line")
    for w in ws:
        if cur and (w["start"] - cur[-1]["end"] > 0.7 or w.get("seg") != cur[-1].get("seg")):
            flush()
        if True:     # round 4: collect the whole phrase (to a sentence end / comma / pause / cut), split it below
            cur.append(w)
            pw = w["word"] + (w.get("punct") or "")
            if re.search(r"[.?!,]$", pw) or w.get("sent_end"):
                flush()
            continue
        cand = " ".join(x["word"] for x in cur + [w])
        if cur and (len(cur) >= st["max_words"] or len(cand) > st["max_chars"]) and \
                cur[-1]["word"].lower().strip(",.?!") not in FUNC and \
                not (cur[-1]["word"].lower().strip(",.?!") in NUMS or re.fullmatch(r"\d[\d,.]*", cur[-1]["word"].strip(",.?!"))):
            flush()
        elif cur and len(cand) > st["max_chars"] + (3 if st.get("one_line") else 8):
            flush()
        cur.append(w)
        pw = w["word"] + (w.get("punct") or "")
        if re.search(r"[.?!]$", pw) or w.get("sent_end") or (re.search(r",$", pw) and len(cur) >= (3 if st.get("one_line") else 4)):
            flush()   # a card never runs across a sentence end (punct.py marks sent_end)
    flush()
    # Short: one-line cards; long: 2-line cards (<= 2 x max_line). Never ending on a function word when avoidable
    # (reviewer, Dec 8 v22: long cards '...or do you want', '...not just going to').
    cards = [part for c in cards for part in _split_line(c, st["max_line"] + 3 if one else 2 * st["max_line"], st["max_words"])]
    out = [_mk_card(c, mode, keywords) for c in cards]
    # sentence-aware tidy-up (round 3): a tiny fragment (1-2 words) that a sentence end or the length limit left on its
    # own joins a SAME-SENTENCE neighbour when the result still fits in 2 lines (2 x max_line + 4 chars). It never joins
    # across a sentence end, a cut (seg) or a pause > 0.7 s. Cards that are fine are left exactly as they were.
    cap2 = max(2 * st["max_line"] + 4, int(st["max_chars"] * 1.4))
    if st.get("one_line"):      # Short: a card is one line, so a join must still fit one line (+3 chars of slack)
        cap2 = st["max_line"] + 3
    elif mode == "long":        # 2 lines of max_line in the band under the picture
        cap2 = 2 * st["max_line"] + 2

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
        one = STYLE[mode].get("one_line")
        if merged and not merged[-1].get("sent_end") and merged[-1].get("seg") == c.get("seg") and c["first_start"] - merged[-1]["last_end"] <= 0.35 \
                and merged[-1]["end"] - merged[-1]["start"] < 0.45 and len(merged[-1]["lines"]) == 1 and len(c["lines"]) == 1 \
                and len(merged[-1]["lines"][0]) + len(c["lines"][0]) <= (STYLE[mode]["max_line"] + 3 if one else STYLE[mode]["max_chars"]):
            m = merged[-1]
            m["lines"] = [m["lines"][0] + " " + c["lines"][0]] if one else [m["lines"][0], c["lines"][0]]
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
        f = ImageFont.truetype(str(lib.FONTS / FONT_FILE), 100)
        asc, desc = f.getmetrics()
        _FONT_CACHE[key] = ImageFont.truetype(str(lib.FONTS / FONT_FILE), max(8, int(round(size * 100 / (asc + desc)))))
    f = _FONT_CACHE[key]
    w = max(f.getlength(l) for l in lines)
    h = size * len(lines)
    return w + 2 * outline + 8, h + 2 * outline + 6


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
        # round 4: one fixed size (a card that shrinks to fit looks generated); only if NO face-free spot exists at full
        # size does it fall back to smaller. Long: the TOP edge is fixed (st['top']) so 1- and 2-line cards share a line.
        for k in (1.0, 0.88, 0.76, 0.66):
            size = int(st["size"] * k)
            w, h = text_box(c["lines"], size, st["outline"], mode)
            py = st["top"] + h / 2 if st.get("top") else st["pref_y"]
            pos = place_box(w, h, faces, st["safe"], py, avoid=extra_avoid(c["start"], c["end"]), step=2)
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
    if st.get("one_line") and cards:
        _lane(cards, track, st, extra_avoid)
    return flags


def _lane(cards, track, st, extra_avoid):
    """Short (round 4): one steady caption line. Per-card placement left each card a few px higher/lower (864-930 in
    v19), which reads as jittery. Pick the single y (from the seam down) that is face-free for the most cards and put every
    card there that is clear at that y; a card that would touch a face there keeps its own spot."""
    def free(c, y):
        box = (c["cx"] - c["w"] / 2, y - c["h"] / 2, c["cx"] + c["w"] / 2, y + c["h"] / 2)
        pads = [lib.grow(f) for f in track.during(c["start"], c["end"])] + list(extra_avoid(c["start"], c["end"]))
        return not any(lib.inter(box, p) for p in pads)
    full = [c for c in cards if c["size"] == st["size"]]
    best = None
    for y in range(int(st["pref_y"]), int(st["safe"][3] - 60), 4):
        n = sum(1 for c in full if free(c, y))
        if best is None or n > best[0]:
            best = (n, y)
    if not best or best[0] == 0:
        return
    for c in full:
        if free(c, best[1]):
            c["cy"] = best[1]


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
        # Cap: white, no highlight. Short = dark box behind the line (BorderStyle 3, Outline = box padding); long = plain
        # text with a hairline dark edge + soft shadow in the black band.
        (f"Style: Cap,{FONT_NAME},{st['size']},&H00FFFFFF,&H00FFFFFF,&H2A000000,&H00000000,0,0,0,0,100,100,0.5,0,3,"
         f"{st['outline']},0,5,0,0,0,1") if st.get("box") else
        (f"Style: Cap,{FONT_NAME},{st['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0.5,0,1,"
         f"{st['outline']},{st['shadow']},5,0,0,0,1"),
        f"Style: Tag,{FONT_NAME},{TAG_SIZE[mode]},&H00FFFFFF,&H00FFFFFF,&H00000000,&HC0000000,0,0,0,0,100,100,1.5,0,3,10,0,5,0,0,0,1",
        "Style: Card,Fira Sans Extra Condensed,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&HD8000000,-1,0,0,0,100,100,0.5,0,3,26,0,5,0,0,0,1",
        "Style: Box,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        f"Style: Top,{FONT_NAME},62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,6,3,5,0,0,0,1",
        # context lower-third (long, round 4): small, left-aligned, no box; a thin accent bar is drawn as a separate event
        f"Style: Lower,{FONT_NAME},{66 if mode == 'long' else 56},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,1,0,1,1.5,1,4,0,0,0,1",
        f"Style: LowerSub,Fira Sans Extra Condensed Medium,{46 if mode == 'long' else 42},&H00D8D8D8,&H00D8D8D8,&H00000000,&H90000000,0,0,0,0,100,100,0.5,0,1,1.5,1,4,0,0,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"])


def card_text(c):
    out = []
    done = False
    for ln in c["lines"]:
        if c.get("key") and not done and STYLE.get(c.get("_mode", ""), {}).get("highlight", False):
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
        an = e.get("an", 5)   # libass uses the FIRST \\an in a line, so the alignment must come from here, not from tags
        ev.append(f"Dialogue: {e.get('layer', 2)},{ts(e['start'])},{ts(e['end'])},{e['style']},,0,0,0,,"
                  f"{{\\an{an}\\pos({e['cx']:.0f},{e['cy']:.0f}){e.get('tags', '')}}}{e['text']}")
    return ev
