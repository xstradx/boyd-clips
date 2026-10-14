"""Find and hide the Zoom name label ("187TH DC", "Judge Boyd") on each tile
(Nathan 2026-10-05, option "A: tame the hot spots").

The court source is a 1280x720 Zoom gallery. Zoom draws each participant's
name at the bottom-left of their tile: a dark semi-transparent box with white
text, the same for the whole stream, its width set by the name. Detection is
temporal: over frames sampled across the span, the text is ALWAYS bright
(10th percentile luma >= 160) and the box around it is ALWAYS dark (90th
percentile <= 90), while the picture under the box moves. A tile whose
bottom-left has no such persistent bright-on-dark block gets no label (and
the reason is recorded) - nothing is hidden on a guess.

Hiding: the label box is clipped to the tile (so the fill never reads the
Zoom border or the black margin), aligned to even pixels (yuv420 chroma),
and covered with a vertically mirrored, lightly blurred copy of the picture
directly above it - continuous at the seam, moving with the scene. It is
applied on the SOURCE frame, before the window crop, so every window, punch
and pan sees the same clean picture. A label whose box or mirror strip
touches a detected face is not hidden (recorded): never touch a face.

Config: output.short.hide_zoom_labels: true; the long-form uses
output.longform.picture.hide_zoom_labels.
"""
from __future__ import annotations

from typing import Any, Sequence

import numpy as np

from . import highlights

TEXT_P10 = 150        # text pixels: min(R,G,B) bright in (almost) every sampled frame
DARK_P90 = 115        # box pixels: dark in (almost) every sampled frame (the box over a white wall reads ~86-114)
MIN_TEXT_PX = 20
EDGE_RATIO = 0.65      # inside/outside luma across the box's top edge (measured 0.35-0.5)
BOX_P90 = 150         # the box over a bright object (letters framed, box continued)
PAD = 2
MAX_PAD_V = 8       # the box reaches at most this far below the text
MAX_PAD_UP = 5      # ... and this far above it (measured 4-5 px on 187TH DC / Judge Boyd)
MAX_PAD_H = 8       # ... and left/right of it
WORD_GAP = 14       # the widest gap inside one name (a word space)
BLUR_R = 2           # boxblur radius (gblur corrupts chroma on small yuv420p strips in ffmpeg 8.0.1, measured)


def _grow(mask: np.ndarray, r: int) -> np.ndarray:
    """Binary dilation by a (2r+1)^2 square, numpy only."""
    h, w = mask.shape
    p = np.pad(mask, r)
    out = np.zeros_like(mask)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def _scan_right(core_cols: np.ndarray, pad_dark: np.ndarray, tx0: int,
                pad_text: np.ndarray | None = None) -> int:
    """The box's right edge, scanning from the first letter: it ends where its
    padding rows stop being dark for 2 columns (bright scenery beside it),
    where something white crosses the padding rows (letters never do: a
    keychain cord hanging over the box does), or a word gap past the last
    letter (dark scenery beside it)."""
    n = len(core_cols)
    bx1, last_text, misses = tx0, tx0, 0
    while bx1 < n - 1 and bx1 + 1 - last_text <= WORD_GAP:
        c = bx1 + 1
        if pad_text is not None and pad_text[c]:          # something white crosses the box edge
            bx1 = max(tx0, c - 2)
            break
        misses = 0 if (core_cols[c] or pad_dark[c] >= 0.6) else misses + 1
        if misses >= 2:
            bx1 -= 1
            break
        bx1 = c
        if core_cols[c]:
            last_text = c
    return min(bx1, last_text + MAX_PAD_H)


def detect_tile(frames: Sequence[np.ndarray], rect: Sequence[int]) -> dict[str, Any]:
    """The label box of one tile, in SOURCE pixels, from sampled RGB frames.

    Returns {"found": bool, "box": [x, y, w, h] (clipped to the tile, even),
    "raw_box": [...], "reason": str, ...}."""
    x, y, w, h = highlights.parse_rect(rect)
    rec: dict[str, Any] = {"rect": [x, y, w, h], "found": False}
    if len(frames) < 4:
        rec["reason"] = f"only {len(frames)} frames sampled (need 4)"
        return rec
    fh, fw = frames[0].shape[:2]
    # search: the tile's bottom 20% (+8 px below it) and left 65% (+10 px left of it)
    sx0, sx1 = max(0, x - 10), min(fw, x + int(0.65 * w))
    sy0, sy1 = max(0, y + h - max(40, int(0.20 * h))), min(fh, y + h + 8)
    region = np.stack([f[sy0:sy1, sx0:sx1] for f in frames])
    stack = region.astype(np.float32) @ highlights.LUMA_W
    p90 = np.percentile(stack, 90, axis=0)
    # white text: even the weakest channel bright in (almost) every frame - the
    # green active-speaker border is bright but not white
    p10_min = np.percentile(region.min(axis=3), 10, axis=0)
    dark = p90 <= DARK_P90
    # the box over a bright object reads up to ~150: good enough to frame a
    # letter and continue the box, not to grow it
    boxish = p90 <= BOX_P90
    text = p10_min >= TEXT_P10
    # a label character has the dark box both above and below it in its own
    # column (the box pads the text); a bright static object next to a dark
    # background (a keychain on a purse) does not
    H_ = dark.shape[0]
    above = np.zeros_like(dark)
    below = np.zeros_like(dark)
    for d in range(1, 13):
        above[d:] |= boxish[:-d]
        below[:H_ - d] |= boxish[d:]
    core = text & above & below
    n_text = int(core.sum())
    rec["text_px"] = n_text
    if n_text < MIN_TEXT_PX:
        rec["reason"] = f"no persistent bright-on-dark text at the bottom-left ({n_text} px < {MIN_TEXT_PX})"
        return rec
    # the characters of one name sit within a word space of each other: group
    # them (wide horizontal reach) and keep the group nearest the tile's
    # bottom-left corner among the big ones
    import cv2
    joined = cv2.dilate(core.astype(np.uint8), np.ones((3, 9), np.uint8))
    n_lab, lab, st, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    groups = [k for k in range(1, n_lab) if int((core & (lab == k)).sum()) >= MIN_TEXT_PX]
    if not groups:
        rec["reason"] = "text groups too small"
        return rec
    # Zoom's label hugs the tile's bottom edge: groups ending within 24 px
    # of it first (a bright sign higher in the scene is not the label), then
    # the leftmost
    tile_bottom = (y + h) - sy0
    near = [k for k in groups if tile_bottom - (st[k, cv2.CC_STAT_TOP] + st[k, cv2.CC_STAT_HEIGHT]) <= 24]
    best = min(near or groups, key=lambda k: st[k, cv2.CC_STAT_LEFT])
    ys, xs = np.nonzero(core & (lab == best))
    tx0, tx1 = xs.min(), xs.max()
    # the letters' row band from the name's first ~30 columns (its first
    # capital/digit sets the cap height): scenery that joined the group (a
    # keychain ring above the box) must not stretch the band
    head = (xs <= tx0 + 30)
    ty0, ty1 = ys[head].min(), ys[head].max()
    ty0 = max(int(ys.min()), int(ty0) - 2)          # a later ascender ('d' after 'J') may reach a bit higher
    # the box: dark, or the text with its anti-aliased halo
    fill = dark | _grow(core, 2)

    def frac_row(r: int, a: int, b: int) -> float:
        return float(fill[r, a:b + 1].mean())

    def frac_col(cx: int, a: int, b: int) -> float:
        return float(fill[a:b + 1, cx].mean())

    # Zoom pads the text by a few px; growth is capped so dark scenery next to
    # the box (a dark suit, a shadow) never widens it. Rows from the name's
    # first ~30 columns.
    by0, by1, bx0, bx1 = ty0, ty1, tx0, min(tx1, tx0 + 30)
    while by0 > max(0, ty0 - MAX_PAD_UP) and frac_row(by0 - 1, bx0, bx1) >= 0.7:
        by0 -= 1
    while by1 < min(fill.shape[0] - 1, ty1 + MAX_PAD_V) and frac_row(by1 + 1, bx0, bx1) >= 0.7:
        by1 += 1
    while bx0 > max(0, tx0 - MAX_PAD_H) and frac_col(bx0 - 1, by0, by1) >= 0.7:
        bx0 -= 1
    # The right end, scanning from the first letter: the box goes on while
    # its padding rows (2-4 px off the letters) are box-dark, and stops 2
    # columns after they are not (bright scenery beside it), where something
    # white runs through its top edge (a keychain cord hanging over the
    # label: letters stay inside the box), or a word gap past the last letter
    # (dark scenery beside it).
    pad_rows = ([r for r in range(ty0 - 4, ty0 - 1) if by0 <= r] + [r for r in range(ty1 + 2, ty1 + 5) if r <= by1]
                or [r for r in range(by0, by1 + 1) if r < ty0 or r > ty1] or list(range(by0, by1 + 1)))
    pad_dark = boxish[pad_rows].mean(axis=0)
    # Zoom darkens what is under the box by a constant factor, so across the
    # box's top edge every frame reads inside/outside ~0.35-0.5 wherever the
    # box is (also under a white object touching it) and ~1 where it is not:
    # a column that measurably darkens across the edge is under the box, and
    # a white object there is not "crossing" it.
    L = stack

    def ratio(row: int) -> np.ndarray:
        if row < 2 or row + 2 > L.shape[1]:
            return np.ones(L.shape[2])
        ins = L[:, row:row + 2].mean(axis=1)
        out = L[:, row - 2:row].mean(axis=1)
        return np.median((ins + 4) / (out + 4), axis=0)

    hx1 = min(tx1, tx0 + 30)
    edges = [(float(np.median(ratio(r)[tx0:hx1 + 1])), r) for r in range(max(2, ty0 - 9), ty0)]
    edge_score, edge_row = min(edges) if edges else (1.0, by0)
    rec["top_edge_ratio"] = round(edge_score, 3)
    under = (ratio(edge_row) <= EDGE_RATIO + 0.1) if edge_score <= EDGE_RATIO else np.zeros(L.shape[2], bool)

    def crossing(t: np.ndarray) -> np.ndarray:
        out_ = t[max(0, by0 - 2):by0].any(axis=0) if by0 > 0 else np.zeros(t.shape[1], bool)
        in_ = _grow(t[by0 + 1:by0 + 4], 1).any(axis=0)   # by0 may sit a row high: look below it
        return out_ & in_ & ~under

    pad_text = crossing(text)
    bx1 = _scan_right(core[by0:by1 + 1].any(axis=0), np.maximum(pad_dark, under), tx0, pad_text)
    # A label that changes inside the span ("187th DC" -> "187th Court") is
    # only partly persistent and the tail of the longer name would survive:
    # each frame's own white letters on the persistent box extend it when at
    # least two frames show them.
    ends = []
    for k in range(len(frames)):
        tk = region[k].min(axis=2) >= TEXT_P10
        ends.append(_scan_right((tk & above & below)[by0:by1 + 1].any(axis=0), np.maximum(pad_dark, under), tx0,
                                pad_text | crossing(tk)))
    widest = max(bx1, sorted(ends)[-2] if len(ends) >= 2 else bx1)
    rec["widened_px"] = int(widest - bx1)
    bx1 = widest
    box = (sx0 + bx0, sy0 + by0, bx1 - bx0 + 1, by1 - by0 + 1)
    rec["raw_box"] = [int(v) for v in box]
    rec["box_fill"] = round(float(fill[by0:by1 + 1, bx0:bx1 + 1].mean()), 3)
    bx, byy, bw, bh = box
    problems = []
    if not 10 <= bh <= 48:
        problems.append(f"height {bh} not 10..48")
    if not 16 <= bw <= int(0.75 * w):
        problems.append(f"width {bw} not 16..{int(0.75 * w)}")
    if bx > x + max(16, int(0.08 * w)):
        problems.append(f"starts {bx - x} px right of the tile edge")
    if byy + bh < y + h - 16:
        problems.append(f"ends {y + h - (byy + bh)} px above the tile bottom")
    if rec["box_fill"] < 0.85:
        problems.append(f"box only {rec['box_fill']:.0%} dark-or-text")
    if problems:
        rec["reason"] = "not a Zoom label: " + "; ".join(problems)
        return rec
    # pad, clip to the tile, even-align (yuv420 chroma). Zoom anchors the
    # label to the slot's left edge: a box starting near the tile's edge is
    # taken to it, so no first letter survives at the very edge.
    x0, y0 = max(x, bx - PAD), max(y, byy - PAD)
    if x0 - x <= 16:
        x0 = x
    x1, y1 = min(x + w, bx + bw + PAD), min(y + h, byy + bh + PAD)
    x0, y0 = x0 - (x0 % 2), y0 - (y0 % 2)
    x1, y1 = x1 + (x1 % 2), y1 + (y1 % 2)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(fw, x1), min(fh, y1)
    if y0 - (y1 - y0) < 0:
        rec["reason"] = "no room above the label for the fill"
        return rec
    rec.update({"found": True, "box": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                "reason": "persistent bright text on a dark box at the tile's bottom-left"})
    return rec


def touches_face(box: Sequence[int], faces: Sequence[Sequence[float]]) -> bool:
    """True when the label box or the mirror strip above it overlaps a face
    box (x, y, w, h in source pixels)."""
    x, y, w, h = box
    zx0, zy0, zx1, zy1 = x, y - h, x + w, y + h       # the label + the strip it is filled from
    for f in faces:
        fx, fy, fw, fh = f[:4]
        if fx < zx1 and fx + fw > zx0 and fy < zy1 and fy + fh > zy0:
            return True
    return False


def source_faces(frames: Sequence[np.ndarray], rect: Sequence[int]) -> list[tuple[int, int, int, int]]:
    """YuNet face boxes (source pixels) in one tile over the sampled frames."""
    try:
        import cv2
    except ImportError:
        return []
    if not highlights.YUNET.exists():
        return []
    x, y, w, h = highlights.parse_rect(rect)
    det = cv2.FaceDetectorYN.create(str(highlights.YUNET), "", (w, h), 0.6, 0.3, 5000)
    out = []
    for f in frames:
        _, found = det.detect(np.ascontiguousarray(f[y:y + h, x:x + w, ::-1]))
        for r in ([] if found is None else found):
            fx, fy, fw, fh = (int(v) for v in r[:4])
            out.append((x + fx, y + fy, fw, fh))
    return out


def detect(frames: Sequence[np.ndarray], rects: Sequence[Any], enabled: bool = True) -> list[dict[str, Any]]:
    """detect_tile per tile, then the face guard. Each record says whether it
    will be hidden (`hide`) and why not when it is not."""
    out = []
    for r in rects:
        if not enabled:
            out.append({"rect": list(highlights.parse_rect(r)), "found": False, "hide": False,
                        "reason": "hide_zoom_labels off"})
            continue
        rec = detect_tile(frames, r)
        rec["hide"] = bool(rec["found"])
        if rec["found"]:
            if touches_face(rec["box"], source_faces(frames, r)):
                rec["hide"] = False
                rec["reason"] = "label found but its fill region touches a face: left as is"
        out.append(rec)
    return out


# ---------------------------------------------------------------- ffmpeg
def boxes_of(records: Sequence[dict[str, Any]]) -> list[list[int]]:
    """The boxes to hide, deduplicated (two tiles can find the same label)."""
    seen, out = set(), []
    for r in records:
        if r.get("hide") and r.get("box"):
            key = tuple(r["box"])
            if key not in seen:
                seen.add(key)
                out.append(list(key))
    return out


def hide_graph(boxes: Sequence[Sequence[int]], uid: str) -> str:
    """A filtergraph fragment, input implied at its head and output left open
    at its tail, that covers each box with the mirrored, blurred strip above
    it: `split=N+1[us0][us1]...;[us1]crop..,vflip,boxblur[up0];[us0][up0]overlay=X:Y`.
    Prefixed to a crop it reads `[in]<this>,crop=...`. "" when nothing to hide."""
    if not boxes:
        return ""
    n = len(boxes)
    heads = "".join(f"[{uid}s{k}]" for k in range(n + 1))
    parts = [f"split={n + 1}{heads}"]
    for k, (x, y, w, h) in enumerate(boxes):
        parts.append(f"[{uid}s{k + 1}]crop={w}:{h}:{x}:{y - h},vflip,boxblur={BLUR_R}:1[{uid}p{k}]")
    chain = f"[{uid}s0]"
    for k, (x, y, w, h) in enumerate(boxes):
        nxt = f"[{uid}o{k}];[{uid}o{k}]" if k < n - 1 else ""
        chain += f"[{uid}p{k}]overlay={x}:{y}{nxt}"
    return ";".join(parts) + ";" + chain


def wrap_window(spec: str, boxes: Sequence[Sequence[int]], uid: str) -> str:
    """Prefix the label hide to one render window spec (render._window_chain
    format): a plain/pan crop becomes `<hide>,crop=...`; a blur-fill window
    `blurfill=..|valid|tile` gets the hide in front of both of its crops (two
    separate branches of the source, each with its own labels)."""
    if not boxes:
        return spec
    if spec.startswith("blurfill="):
        head, valid, tile = spec.split("|")
        return f"{head}|{hide_graph(boxes, uid + 'v')},{valid}|{hide_graph(boxes, uid + 't')},{tile}"
    return f"{hide_graph(boxes, uid)},{spec}"


def wrap_windows(windows: Sequence[tuple[str, str]], boxes: Sequence[Sequence[int]]) -> list[tuple[str, str]]:
    """wrap_window over the per-segment (top, bottom) windows, unique labels each."""
    if not boxes:
        return list(windows)
    return [(wrap_window(t, boxes, f"zl{i}t"), wrap_window(b, boxes, f"zl{i}b")) for i, (t, b) in enumerate(windows)]


# ---------------------------------------------------------------- numpy (long-form)
def hide_rgb(frame: np.ndarray, boxes: Sequence[Sequence[int]]) -> np.ndarray:
    """The same fill on an RGB source frame in numpy (long-form renderer)."""
    if not boxes:
        return frame
    import cv2
    out = np.array(frame, copy=True)
    for x, y, w, h in boxes:
        strip = out[y - h:y, x:x + w][::-1]
        out[y:y + h, x:x + w] = cv2.blur(np.ascontiguousarray(strip), (2 * BLUR_R + 1, 2 * BLUR_R + 1))
    return out


def hide_mapped(img: np.ndarray, boxes: Sequence[Sequence[int]], crop: Sequence[float]) -> np.ndarray:
    """The fill on an already cropped-and-scaled tile image (the long-form's
    cached 1920x1080 tiles): `crop` = (cx, cy, cw, ch) is the source rectangle
    the image shows. Boxes outside it are skipped; the mirror strip is taken
    from the scaled image itself."""
    if not boxes:
        return img
    import cv2
    ih, iw = img.shape[:2]
    cx, cy, cw, ch = (float(v) for v in crop)
    sx, sy = iw / cw, ih / ch
    out = None
    for x, y, w, h in boxes:
        x0, x1 = int(round((x - cx) * sx)), int(round((x + w - cx) * sx))
        y0, y1 = int(round((y - cy) * sy)), int(round((y + h - cy) * sy))
        x0, x1, y0, y1 = max(0, x0), min(iw, x1), max(0, y0), min(ih, y1)
        if x1 <= x0 or y1 <= y0 or y0 - (y1 - y0) < 0:
            continue
        if out is None:
            out = np.array(img, copy=True)
        k = 2 * max(1, int(round(BLUR_R * sx))) + 1
        strip = np.ascontiguousarray(out[y0 - (y1 - y0):y0, x0:x1][::-1])
        out[y0:y1, x0:x1] = cv2.blur(strip, (k, k))
    return img if out is None else out
