# -*- coding: utf-8 -*-
"""The short's fixed courtroom layout and the ONE overlay-layout calculation.

spec/SPEC.md §4 (2026-09-28) governs where it disagrees with the 2026-09-06
notes below: DEFENDANT ON TOP, BOYD ON THE BOTTOM, always - the pipeline hands
compose() the tiles already ordered (defendant, boyd) from short_tiles'
face recognition, never "the left source tile on top"; the defendant's
captions sit just ABOVE the split and Boyd's just BELOW it (not on the seam);
punch-ins land on the banger's key lines, on the SPEAKER's tile
(banger_punch_plan); and the Short ends on the "FULL VIDEO OUT NOW" card,
whose box is part of the overlay collision check.

Nathan, 2026-09-06 (third pass on the Flores render):

    * a stable 50/50 split — defendant top, Judge Boyd bottom (or whatever
      the case's tile map says, fixed for the whole Short); divider at
      y = 960 and it never moves, not for focus, not for punch-ins;
    * each person deliberately CENTRED in their 1080×960 slot from a
      subject anchor (a face, measured), not from the geometric centre of
      the source tile; natural headroom; no cropped head, chin or shoulders;
    * a punch-in is a zoom of about 1.06–1.12 INSIDE the fixed tile around
      that anchor — the divider stays put, the other tile stays put;
    * captions live ON the divider: centre (540, 960), straddling it a
      little, never moving with focus or punch-ins;
    * one authoritative overlay layout — caption block, watermark, anything
      later — with known bounding boxes and a collision check before the
      render; NO end card.

Everything here is geometry from measured inputs. It runs no detector; the
pipeline passes the anchors in.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Sequence

CANVAS_W = 1080
CANVAS_H = 1920
DIVIDER_Y = CANVAS_H // 2          # 960
SLOT_H = CANVAS_H // 2             # 960
SLOT_ASPECT = CANVAS_W / SLOT_H    # 1.125

DEFAULTS: dict[str, Any] = {
    "target_x_frac": 0.5,          # subject centre lands at 540
    "target_y_frac": 0.42,         # subject (face) centre sits a little above the slot's middle: natural headroom
    "center_max_zoom": 1.15,       # conservative: a slightly off-centre sharp face beats a centred 4x upscale
    "center_tolerance_px": 40,     # largest subject offset from 540 the centring check accepts
    # Nathan 2026-09-28: "why is the defendant not in the middle they should
    # always be in the middle". A subject at a tile's edge (crowbar: face at
    # fx 0.149, nothing further left) cannot be centred by cropping in without
    # zooming into mush, so past the zoom cap the window runs off the tile and
    # the missing side is filled with a blurred copy of the same tile.
    "center_blur_fill": True,
    "blur_fill_sigma": 20,         # gblur sigma in source pixels (the fill is then upscaled ~3x)
    "headroom_frac": 0.35,         # of the face height, kept above the face box
    "chinroom_frac": 0.9,          # of the face height, kept below the face box (chin + shoulders)
    "punch_zoom": 1.08,            # inside the 1.06–1.12 band he named
    "caption_rail_y": DIVIDER_Y,
    "caption_side_margin": 60,
    "caption_line_height_frac": 1.12,   # line height as a fraction of the font size (Anton at 120 measured ~1.1)
    "caption_pad": 12,
    "watermark_margin_frac": 0.035,
    # Per-segment framing (2026-09-28, X4fifbLpvYs:4400 32.7-37.4 s: Boyd
    # leaned down-left to read for 5 s and the one-per-Short anchor left her
    # face 295 px off-centre). The crop follows the face measured inside each
    # segment, but only re-centres when the face has moved more than this
    # fraction of the tile (width for x, height for y), so detector noise and
    # small shifts never make a visible jump.
    "recenter_frac": 0.06,
    "pan_min_s": 0.8,              # shortest eased pan inside a continuous run
}


def _cfg(cfg: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(DEFAULTS)
    for k, v in (cfg or {}).items():
        if k in out and v is not None:
            out[k] = v
    return out


# ---------------------------------------------------------------- boxes


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float
    name: str = ""
    critical: bool = True

    @property
    def x2(self) -> float:
        return self.x + self.w

    @property
    def y2(self) -> float:
        return self.y + self.h

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)

    def intersects(self, o: "Box") -> bool:
        return not (self.x2 <= o.x or o.x2 <= self.x or self.y2 <= o.y or o.y2 <= self.y)

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "x": round(self.x, 1), "y": round(self.y, 1), "w": round(self.w, 1),
                "h": round(self.h, 1), "critical": self.critical}


def parse_crop(crop: str) -> tuple[int, int, int, int]:
    m = re.fullmatch(r"crop=(\d+):(\d+):(\d+):(\d+)", crop.strip())
    if not m:
        raise ValueError(f"not a crop expression: {crop!r}")
    w, h, x, y = (int(v) for v in m.groups())
    return w, h, x, y


# ---------------------------------------------------------------- subject-centred windows


@dataclass
class Anchor:
    """Where the subject sits inside its source tile, as fractions of the
    tile, plus the face box (fractions) when a detector measured it."""
    fx: float
    fy: float
    face_w: float | None = None
    face_h: float | None = None
    source: str = "geometric fallback"
    samples: int = 0
    eye_fy: float | None = None    # the eye line (YuNet landmarks), a fraction of the tile height

    def as_dict(self) -> dict[str, Any]:
        return {"fx": round(self.fx, 4), "fy": round(self.fy, 4),
                "face_w": None if self.face_w is None else round(self.face_w, 4),
                "face_h": None if self.face_h is None else round(self.face_h, 4),
                "source": self.source, "samples": self.samples}


@dataclass
class Window:
    """A crop window inside a source tile that fills one 1080×960 slot."""
    crop: str                    # ffmpeg crop=w:h:x:y in SOURCE coordinates
    zoom: float                  # relative to the largest slot-shaped window the tile allows
    subject_x: float             # the anchor's X in the slot (0..1080) after the transform
    subject_y: float             # the anchor's Y in the slot (0..960)
    residual_x: float            # subject_x - 540
    notes: list[str] = field(default_factory=list)
    # Blur fill: source pixels of the window that lie past the tile's left /
    # right edge. `crop` is then only the valid part; the full window is
    # crop width + pad_left + pad_right, with the pads showing a blurred copy
    # of `tile`.
    pad_left: int = 0
    pad_right: int = 0
    tile: str = ""
    blur_sigma: float = 20.0
    # Eased pans inside the segment (plain crops only): each move slides the
    # crop from where it is to (x, y) - source coordinates - between t0 and
    # t1 seconds after the segment starts, smoothstep eased.
    pan: list[dict[str, Any]] = field(default_factory=list)

    @property
    def window_w(self) -> int:
        return parse_crop(self.crop)[0] + self.pad_left + self.pad_right

    @property
    def upscale(self) -> float:
        """Source-to-slot magnification: slot width / window width."""
        return CANVAS_W / float(max(1, self.window_w))

    @property
    def spec(self) -> str:
        """What the renderer draws for this window: the plain crop, an eased
        crop pan (`crop=w=..:h=..:x='expr':y='expr'`), or, when the window
        runs off the tile, `blurfill=W:H:PAD_LEFT:SIGMA|<valid crop>|<tile
        crop>` (render._window_chain expands it)."""
        if not (self.pad_left or self.pad_right):
            if not self.pan:
                return self.crop
            w, h, x, y = parse_crop(self.crop)
            ex, ey = str(x), str(y)
            px, py = x, y
            for m in self.pan:
                d = max(0.01, float(m["t1"]) - float(m["t0"]))
                p = f"clip((t-{float(m['t0']):.3f})/{d:.3f},0,1)"
                ease = f"{p}*{p}*(3-2*{p})"
                if int(m["x"]) != px:
                    ex += f"+({int(m['x']) - px})*{ease}"
                if int(m["y"]) != py:
                    ey += f"+({int(m['y']) - py})*{ease}"
                px, py = int(m["x"]), int(m["y"])
            return f"crop=w={w}:h={h}:x='{ex}':y='{ey}'"
        h = parse_crop(self.crop)[1]
        return f"blurfill={self.window_w}:{h}:{self.pad_left}:{self.blur_sigma:g}|{self.crop}|{self.tile}"

    def as_dict(self) -> dict[str, Any]:
        out = {"crop": self.crop, "zoom": round(self.zoom, 4), "subject_x": round(self.subject_x, 1),
               "subject_y": round(self.subject_y, 1), "residual_x": round(self.residual_x, 1),
               "upscale": round(self.upscale, 2), "notes": self.notes}
        if self.pan:
            out["pan"] = self.pan
        if self.pad_left or self.pad_right:
            out.update(pad_left=self.pad_left, pad_right=self.pad_right, window_w=self.window_w,
                       blur_fill_frac=round((self.pad_left + self.pad_right) / self.window_w, 3))
        return out


def _window_at(tile: str, anchor: Anchor, zoom: float, cfg: dict[str, Any], blur_fill: bool = False) -> Window:
    tw, th, tx, ty = parse_crop(tile)
    # the largest slot-shaped window the tile allows, then zoomed in
    if tw / th > SLOT_ASPECT:
        base_h, base_w = th, SLOT_ASPECT * th
    else:
        base_w, base_h = tw, tw / SLOT_ASPECT
    win_w = int(base_w / zoom)
    win_h = int(base_h / zoom)
    win_w -= win_w % 2
    win_h -= win_h % 2
    ax, ay = anchor.fx * tw, anchor.fy * th
    x = ax - float(cfg["target_x_frac"]) * win_w
    y = ay - float(cfg["target_y_frac"]) * win_h
    notes: list[str] = []
    # keep the head and the chin inside when the face box is known
    if anchor.face_h:
        fh = anchor.face_h * th
        top_needed = ay - fh / 2.0 - float(cfg["headroom_frac"]) * fh
        bottom_needed = ay + fh / 2.0 + float(cfg["chinroom_frac"]) * fh
        if y > top_needed:
            y = top_needed
            notes.append("headroom")
        if y + win_h < bottom_needed:
            y = bottom_needed - win_h
            notes.append("chin/shoulders")
    y = max(0.0, min(y, th - win_h))
    y_i = int(round(y))
    if blur_fill and (x < 0 or x + win_w > tw):
        # the window may run off the tile; even offsets keep yuv420 crops exact
        x_i = int(round(x / 2.0)) * 2
        pad_left = max(0, -x_i)
        pad_right = max(0, x_i + win_w - tw)
        valid_x = max(0, x_i)
        valid_w = win_w - pad_left - pad_right
        if valid_w > 0 and (pad_left or pad_right):
            subject_x = (ax - x_i) / win_w * CANVAS_W
            subject_y = (ay - y_i) / win_h * SLOT_H
            notes.append(f"blur fill {pad_left + pad_right}px of {win_w} ({'left' if pad_left else 'right'})")
            return Window(f"crop={valid_w}:{win_h}:{tx + valid_x}:{ty + y_i}", zoom, subject_x, subject_y,
                          subject_x - CANVAS_W / 2.0, notes, pad_left, pad_right, tile,
                          float(cfg.get("blur_fill_sigma", 20)))
    x = max(0.0, min(x, tw - win_w))
    x_i = int(round(x))
    subject_x = (ax - x_i) / win_w * CANVAS_W
    subject_y = (ay - y_i) / win_h * SLOT_H
    return Window(f"crop={win_w}:{win_h}:{tx + x_i}:{ty + y_i}", zoom, subject_x, subject_y,
                  subject_x - CANVAS_W / 2.0, notes)


def center_window(tile: str, anchor: Anchor, cfg: dict[str, Any] | None = None, extra_zoom: float = 1.0) -> Window:
    """The base (or punched, with extra_zoom) window that centres the
    subject in the slot. The window may only crop IN — never pad — so a
    subject near a tile edge needs a narrower window to sit at 540: the
    smallest zoom that centres it is chosen, capped at center_max_zoom (past
    that the residual is accepted and recorded). Deterministic."""
    c = _cfg(cfg)
    tw, th, _tx, _ty = parse_crop(tile)
    if tw / th > SLOT_ASPECT:
        base_w = SLOT_ASPECT * th
    else:
        base_w = float(tw)
    ax = anchor.fx * tw
    room = max(1.0, min(ax, tw - ax))                    # how far the subject is from the nearer edge
    need = base_w / (2.0 * room)                          # zoom that lets the window centre on it
    zoom = max(1.0, min(float(c["center_max_zoom"]), need))
    # try the exact zoom, then widen a little if the head/chin rule pushed the window off-centre vertically
    win = _window_at(tile, anchor, zoom * extra_zoom, c)
    if abs(win.residual_x) > float(c["center_tolerance_px"]) and zoom < float(c["center_max_zoom"]):
        win = _window_at(tile, anchor, float(c["center_max_zoom"]) * extra_zoom, c)
    if abs(win.residual_x) > float(c["center_tolerance_px"]) and c["center_blur_fill"]:
        # still off-centre at the quality cap: run the window off the tile
        # edge and blur-fill the missing side instead of zooming further
        win = _window_at(tile, anchor, float(c["center_max_zoom"]) * extra_zoom, c, blur_fill=True)
    if abs(win.residual_x) > float(c["center_tolerance_px"]):
        win.notes.append(f"residual {win.residual_x:+.0f}px at zoom cap {c['center_max_zoom']}")
    return win


def punch_window(tile: str, anchor: Anchor, base: Window, punch: float, cfg: dict[str, Any] | None = None) -> Window:
    """The punched window: the base window zoomed by `punch` ABOUT THE
    SUBJECT WHERE IT ALREADY SITS. The subject keeps its slot position
    (whatever residual the base window has), so a punch-in reads as a zoom
    on the person and never as a sideways jump — measured: re-centring at
    the punch moved a capped subject 36 px."""
    c = dict(_cfg(cfg))
    c["target_x_frac"] = base.subject_x / CANVAS_W
    c["target_y_frac"] = base.subject_y / SLOT_H
    win = _window_at(tile, anchor, base.zoom * punch, c, blur_fill=bool(base.pad_left or base.pad_right))
    win.notes = [n for n in win.notes if n not in ("headroom", "chin/shoulders")] + [f"punch {punch:.2f} about the subject"]
    return win


# ---------------------------------------------------------------- overlays


def caption_box(style: dict[str, Any], cfg: dict[str, Any] | None = None) -> Box:
    """The caption rail block: centred at (540, rail_y), two lines tall at
    the configured font size, straddling the divider."""
    c = _cfg(cfg)
    font = int(style.get("font_size", 120))
    lines = int(style.get("max_lines", 2))
    line_h = font * float(c["caption_line_height_frac"])
    h = lines * line_h + 2 * int(c["caption_pad"])
    w = CANVAS_W - 2 * int(c["caption_side_margin"])
    rail = float(style.get("rail_y", c["caption_rail_y"]))
    return Box(CANVAS_W / 2.0 - w / 2.0, rail - h / 2.0, w, h, "caption", True)


def caption_side_boxes(style: dict[str, Any], cfg: dict[str, Any] | None = None) -> tuple[Box, Box]:
    """(above, below): the one-line caption block of a defendant card, sitting
    on the split from above (bottom-anchored), and of a Boyd card, hanging
    from it below (top-anchored) - spec §4."""
    c = _cfg(cfg)
    font = int(style.get("font_size", 120))
    line_h = font * float(c["caption_line_height_frac"])
    h = line_h + 2 * int(c["caption_pad"])
    w = CANVAS_W - 2 * int(c["caption_side_margin"])
    rail = float(style.get("rail_y", c["caption_rail_y"]))
    gap = float(style.get("side_gap_px", 16))
    x = CANVAS_W / 2.0 - w / 2.0
    above = Box(x, rail - gap - h + int(c["caption_pad"]), w, h - int(c["caption_pad"]), "caption_above", True)
    below = Box(x, rail + gap, w, h - int(c["caption_pad"]), "caption_below", True)
    return above, below


def _window_y_at(win: Window, dt: float) -> float:
    """The crop's source y `dt` seconds into its segment, eased pans included."""
    y = float(parse_crop(win.crop)[3])
    for m in win.pan:
        t0, t1 = float(m["t0"]), float(m["t1"])
        p = min(1.0, max(0.0, (dt - t0) / max(0.01, t1 - t0)))
        y += (float(m["y"]) - y) * p * p * (3 - 2 * p)
    return y


def top_face_boxes(windows: Sequence[Window], tile: str, track: Sequence[tuple[float, Anchor]],
                   segments: Sequence[Sequence[float]]) -> list[tuple[float, Box]]:
    """(output second, the top subject's face box on the canvas) for every tracked
    face sample that plays - so an overlay in the top slot can stay off the face.
    Samples without a measured face box are skipped. Vh8fUoWofxs:5076 (2026-09-30):
    the like/subscribe nudge sat across the defendant's eyes twice because it
    assumed the ceiling band was empty."""
    tw, th, tx, ty = parse_crop(tile)
    starts, t = [], 0.0
    for a, b in segments:
        starts.append(t)
        t += float(b) - float(a)
    out = []
    for src_t, a in track:
        if not a.face_h or not a.face_w:
            continue
        i = next((i for i, (s0, e0) in enumerate(segments) if float(s0) <= src_t <= float(e0)), None)
        if i is None or i >= len(windows):
            continue
        ww, wh, wx, _wy = parse_crop(windows[i].crop)
        y0 = _window_y_at(windows[i], src_t - float(segments[i][0]))
        cx = (tx + a.fx * tw - wx) / ww * CANVAS_W
        cy = (ty + a.fy * th - y0) / wh * SLOT_H
        fw, fh = a.face_w * tw / ww * CANVAS_W, a.face_h * th / wh * SLOT_H
        out.append((starts[i] + src_t - float(segments[i][0]),
                    Box(cx - fw / 2, cy - fh / 2, fw, fh, "top_face", True)))
    return out


def boyd_captions_off_face(cards: list[dict[str, Any]], windows: Sequence[Window], tile: str,
                           track: Sequence[tuple[float, Anchor]], segments: Sequence[Sequence[float]],
                           below: Box, ui_bottom_y: float = 0.885 * CANVAS_H, gap: float = 16.0,
                           eye_clear_frac: float = 0.15) -> list[dict[str, Any]]:
    """Move a Boyd card ("below") under her face when, at its time, her
    measured eye line comes within eye_clear_frac of a face height of the
    caption block (sB8Y8G05m2k:2943 61.5 s: she leaned into the camera and
    "I'M SORRY WHAT" sat on her glasses). `windows` are the bottom slot's
    per-segment crops, `track` her faces as (source time, Anchor with eye_fy)
    and `segments` the kept source ranges. The card is top-anchored under the
    lowest face box bottom of its span + gap, and only when it still clears
    YouTube's bottom UI band. Sets card["y_top"]; returns one row per moved
    card."""
    _tw, th, _tx, ty = parse_crop(tile)
    starts, t = [], 0.0
    for a, b in segments:
        starts.append(t)
        t += float(b) - float(a)
    moved = []
    for k, c in enumerate(cards):
        if str(c.get("side")) != "below" or not c.get("words"):
            continue
        c0, c1 = float(c["words"][0][0]), float(c["clear_s"])
        covered, chin = False, 0.0
        for src_t, a in track:
            if not a.face_h or a.eye_fy is None:
                continue
            i = next((i for i, (s, e) in enumerate(segments) if float(s) <= src_t <= float(e)), None)
            if i is None or not c0 - 0.4 <= starts[i] + src_t - float(segments[i][0]) <= c1 + 0.4:
                continue
            wh = parse_crop(windows[i].crop)[1]
            y0 = _window_y_at(windows[i], src_t - float(segments[i][0]))
            to_canvas = lambda fy: DIVIDER_Y + (ty + fy * th - y0) / wh * SLOT_H  # noqa: E731
            fh = a.face_h * th / wh * SLOT_H
            covered = covered or below.y2 > to_canvas(a.eye_fy) - eye_clear_frac * fh
            chin = max(chin, to_canvas(a.fy) + fh / 2.0)
        y = chin + gap
        if not covered or y + below.h > ui_bottom_y:
            continue
        c["y_top"] = int(round(y))
        moved.append({"card": k, "y_top": c["y_top"]})
    return moved


def watermark_box(sh_cfg: dict[str, Any], wm_w: float | None = None, wm_h: float | None = None) -> Box:
    """The watermark's reserved location: top-right, the same margin and
    11 % width render_short uses; height from the image aspect when known."""
    frac = float(sh_cfg.get("watermark_margin_frac", DEFAULTS["watermark_margin_frac"]))
    margin = int(round(CANVAS_W * frac))
    w = float(wm_w) if wm_w else round(CANVAS_W * 0.11)
    h = float(wm_h) if wm_h else w * 0.6
    if str(sh_cfg.get("watermark_position") or "") == "center":
        # a barely-there mark UNDER the captions (Nathan 2026-10-05): not something a caption can collide with
        return Box((CANVAS_W - w) / 2, (1920 - h) / 2, w, h, "watermark", False)
    return Box(CANVAS_W - margin - w, margin, w, h, "watermark", True)


def overlay_layout(style: dict[str, Any], sh_cfg: dict[str, Any], wm_size: tuple[float, float] | None = None,
                   extra: Sequence[Box] | None = None, cfg: dict[str, Any] | None = None,
                   sides: bool = False, end_card: dict[str, Any] | None = None) -> dict[str, Any]:
    """Every overlay's bounding box and whether any two critical ones
    intersect. Nothing is drawn that is not in here; nothing here may
    collide. `overlay_collision` is the QC verdict.

    sides=True (the live Short): two caption blocks, the defendant's above the
    split and Boyd's below it, instead of one block on the seam. `end_card`
    ({"text", "box": Box}) adds the FULL VIDEO OUT NOW card's box."""
    if sides:
        above, below = caption_side_boxes(style, cfg)
        cap_boxes = [above, below]
    else:
        cap_boxes = [caption_box(style, cfg)]
    boxes = cap_boxes + [watermark_box(sh_cfg, *(wm_size or (None, None)))]
    if end_card and end_card.get("box") is not None:
        boxes.append(end_card["box"])
    boxes += list(extra or [])
    collisions = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a.critical and b.critical and a.intersects(b):
                collisions.append((a.name, b.name))
    safe_top, safe_bottom = 288, 1248
    inside_safe = all(cap.y >= safe_top and cap.y2 <= safe_bottom for cap in cap_boxes)
    cx = sum(b.center[0] for b in cap_boxes) / len(cap_boxes)
    cy = sum(b.center[1] for b in cap_boxes) / len(cap_boxes)
    out = {
        "boxes": [b.as_dict() for b in boxes],
        "collisions": collisions,
        "caption_center": [round(cx, 1), round(cy, 1)],
        "caption_in_safe_band": inside_safe,
        "ok": not collisions and inside_safe,
        "overlay_collision": "PASS" if not collisions else "FAIL",
        "end_card": ({"text": end_card.get("text"), "box": end_card["box"].as_dict() if end_card.get("box") else None}
                     if end_card else "none"),
    }
    if sides:
        rail = float(style.get("rail_y", DIVIDER_Y))
        out["caption_sides"] = {"above": cap_boxes[0].as_dict(), "below": cap_boxes[1].as_dict(),
                                "ok": cap_boxes[0].y2 <= rail + 0.5 and cap_boxes[1].y >= rail - 0.5}
    return out


# ---------------------------------------------------------------- the composition


@dataclass
class SegmentLayout:
    index: int
    top: Window
    bottom: Window
    punch: str                     # "top" | "bottom" | ""
    punch_scale: float

    def as_dict(self) -> dict[str, Any]:
        return {"index": self.index, "divider_y": DIVIDER_Y, "top": self.top.as_dict(),
                "bottom": self.bottom.as_dict(), "punch": self.punch, "punch_scale": round(self.punch_scale, 3)}


def presentation_punch_plan(plan: dict[str, Any], sh_cfg: dict[str, Any]) -> tuple[list[str], list[bool]]:
    """Select existing beat windows for zooms without altering the locked edit."""
    focus = list(plan["segment_focus"])
    punch = list(plan["segment_punch"])
    settings = sh_cfg.get("punch_ins")
    if settings is None:
        return focus, punch
    punch = [False] * len(focus)
    if not settings.get("enabled", False):
        return focus, punch
    remaining = max(0, min(3, int(settings.get("max_count", 3))))
    for beat in plan.get("beats", []):
        if not remaining or beat.get("role") not in {"press", "callout", "outcome"}:
            continue
        speaker = beat.get("speaker")
        if speaker not in {"boyd", "defendant"}:
            # These locked landmarks are Boyd's question, callout and ruling.
            speaker = "boyd"
        selected = [i for i, (a, b) in enumerate(plan["segments"])
                    if float(beat["start_s"]) <= a + 0.001 and b <= float(beat["end_s"]) + 0.001]
        for i in selected:
            focus[i], punch[i] = speaker, True
        if selected:
            remaining -= 1
    return focus, punch


def banger_punch_plan(plan: dict[str, Any], sh_cfg: dict[str, Any]) -> tuple[list[str], list[bool]]:
    """Punch-ins for the banger editor (payoff_editor BANGER_SHORT_V1): the
    beats it marked `key` - the ending, Boyd's catch, the excuse - each zoom
    the tile of the person SPEAKING that line (beat["punch_speaker"]). The
    editor split the segments so a key line is whole segments. Honours
    output.short.punch_ins.enabled / max_count; the edit is never changed."""
    segments = plan["segments"]
    focus = ["duo"] * len(segments)
    punch = [False] * len(segments)
    settings = sh_cfg.get("punch_ins") or {}
    if not settings.get("enabled", True):
        return focus, punch
    remaining = max(0, int(settings.get("max_count", 3)))
    for beat in plan.get("beats", []):
        if not remaining or not beat.get("key"):
            continue
        who = beat.get("punch_speaker") or beat.get("speaker")
        if who not in ("boyd", "defendant"):
            continue
        # a line's segment may begin up to keep_gap + head pad before its
        # first word and end a tail pad after its last
        lo, hi = float(beat["start_s"]) - 0.5, float(beat["end_s"]) + 0.5
        hit = [i for i, (a, b) in enumerate(segments) if lo <= float(a) and float(b) <= hi]
        for i in hit:
            focus[i], punch[i] = who, True
        if hit:
            remaining -= 1
    return focus, punch


def _smooth(pts: Sequence[tuple[float, Anchor]]) -> list[tuple[float, Anchor]]:
    """Median of three neighbours in fx and fy: one misdetected frame or a
    one-frame turn never moves the crop."""
    out = []
    for k, (t, a) in enumerate(pts):
        win = [p[1] for p in pts[max(0, k - 1):k + 2]]
        fx = sorted(w.fx for w in win)[len(win) // 2] if len(win) != 2 else (win[0].fx + win[1].fx) / 2.0
        fy = sorted(w.fy for w in win)[len(win) // 2] if len(win) != 2 else (win[0].fy + win[1].fy) / 2.0
        out.append((t, Anchor(fx, fy, a.face_w, a.face_h, "yunet face, this segment", 1)))
    return out


def plan_follow(segments: Sequence[Sequence[float]], samples: Sequence[tuple[float, Anchor]], start: Anchor,
                cfg: dict[str, Any] | None = None) -> list[tuple[Anchor, list[tuple[float, float, Anchor]]]]:
    """Per segment: (the anchor at its first frame, the eased moves inside it
    as (t0, t1, anchor) in seconds from the segment's start).

    `samples` are (source time, measured face anchor). Contiguous segments
    (a zero-gap split) are one continuous shot: the face track runs across
    them, and a sustained move becomes an eased pan that may span the split.
    At a real cut the crop may jump - but only when the face moved more than
    recenter_frac of the tile, so small drift never shows as a jump."""
    c = _cfg(cfg)
    thr, min_s = float(c["recenter_frac"]), float(c["pan_min_s"])

    def moved(a: Anchor, b: Anchor) -> bool:
        return abs(a.fx - b.fx) > thr or abs(a.fy - b.fy) > thr

    runs: list[list[int]] = []
    for i, (a, _b) in enumerate(segments):
        if i and abs(float(a) - float(segments[i - 1][1])) <= 1e-3:
            runs[-1].append(i)
        else:
            runs.append([i])
    hold = start
    out: list[Any] = [None] * len(segments)
    for run in runs:
        a0, b0 = float(segments[run[0]][0]), float(segments[run[-1]][1])
        pts = _smooth(sorted((t, s) for t, s in samples if a0 <= t <= b0))
        run_start = hold
        moves: list[tuple[float, float, Anchor, Anchor]] = []
        prev_t, floor_t = a0, a0
        for k, (t, s) in enumerate(pts):
            if moved(hold, s):
                if k == 0:
                    # re-centre on the cut, on the median of the run's first
                    # three faces (the first frame alone can be mid-settle)
                    head = [p[1] for p in pts[:3]]
                    mid = len(head) // 2
                    hold = run_start = Anchor(sorted(h.fx for h in head)[mid], sorted(h.fy for h in head)[mid],
                                              s.face_w, s.face_h, s.source, len(head))
                else:
                    t0 = max(floor_t, min(prev_t, t - min_s))
                    moves.append((t0, t, hold, s))
                    hold, floor_t = s, t
            prev_t = t
        for i in run:
            a, b = float(segments[i][0]), float(segments[i][1])
            base = run_start
            for m in moves:
                if m[1] <= a:
                    base = m[3]
            live = [m for m in moves if m[1] > a and m[0] < b]
            if live:
                base = live[0][2]
            out[i] = (base, [(m[0] - a, m[1] - a, m[3]) for m in live])
    return out


def _with_pan(tile: str, win: Window, moves: Sequence[tuple[float, float, Anchor]], zoom: float,
              c: dict[str, Any]) -> Window:
    """Attach eased pan keyframes (same zoom, same target) to a plain window."""
    if not moves or win.pad_left or win.pad_right:
        return win
    _tw, _th, tx, ty = parse_crop(tile)
    pan = []
    for t0, t1, anchor in moves:
        k = _window_at(tile, anchor, zoom, c)
        _w, _h, kx, ky = parse_crop(k.crop)
        pan.append({"t0": round(t0, 3), "t1": round(t1, 3), "x": kx, "y": ky,
                    "subject_x": round(k.subject_x, 1), "subject_y": round(k.subject_y, 1)})
    win.pan = pan
    win.notes = win.notes + [f"follows the face: {len(pan)} eased pan(s)"]
    return win


def compose(segment_focus: Sequence[str], segment_punch: Sequence[bool], tiles: tuple[str, str],
            tile_map: dict[str, Any], anchors: dict[str, Anchor], sh_cfg: dict[str, Any],
            tracks: dict[str, Sequence[tuple[float, Anchor]]] | None = None,
            segments: Sequence[Sequence[float]] | None = None) -> dict[str, Any]:
    """Per-segment windows for a fixed 50/50 stack. Without `tracks` the base
    windows are the same for every segment (one anchor per tile). With
    `tracks` ({slot: [(source time, Anchor)]}, faces measured inside the
    segments) and the `segments` source ranges, each segment is framed on its
    own anchor (plan_follow) and a sustained move inside a continuous run is
    an eased crop pan. A punched segment zooms the SPEAKER's tile by
    punch_zoom around its anchor; the divider never moves."""
    c = _cfg(sh_cfg)
    top_tile, bottom_tile = tiles[0], tiles[1]
    top_anchor = anchors.get("top") or Anchor(0.5, float(c["target_y_frac"]))
    bottom_anchor = anchors.get("bottom") or Anchor(0.5, float(c["target_y_frac"]))
    base_top = center_window(top_tile, top_anchor, c)
    base_bottom = center_window(bottom_tile, bottom_anchor, c)
    pz = float(c["punch_zoom"])
    n = len(segment_focus)
    follow = bool(tracks) and segments is not None and len(segments) == n
    plans = {slot: (plan_follow(segments, (tracks or {}).get(slot) or [], anc, c) if follow
                    else [(anc, [])] * n)
             for slot, anc in (("top", top_anchor), ("bottom", bottom_anchor))}
    tile_of = {"top": top_tile, "bottom": bottom_tile}
    run_zoom: dict[str, Window] = {}

    def window(slot: str, i: int, punched: bool) -> Window:
        tile = tile_of[slot]
        anchor, moves = plans[slot][i]
        cont = follow and i > 0 and abs(float(segments[i][0]) - float(segments[i - 1][1])) <= 1e-3
        first = run_zoom.get(slot)
        if cont and first is not None:
            # one continuous shot keeps one zoom: no size jump at a zero-gap split
            base = first if (first.pad_left or first.pad_right) else _window_at(tile, anchor, first.zoom, c)
        else:
            base = center_window(tile, anchor, c)
            run_zoom[slot] = base
        if not punched:
            return _with_pan(tile, Window(**{**base.__dict__, "notes": list(base.notes)}), moves, base.zoom, c)
        win = punch_window(tile, anchor, base, pz, c)
        tc = dict(c, target_x_frac=win.subject_x / CANVAS_W, target_y_frac=win.subject_y / SLOT_H)
        return _with_pan(tile, win, moves, base.zoom * pz, tc)

    segs: list[SegmentLayout] = []
    for i, (focus, punch) in enumerate(zip(segment_focus, segment_punch)):
        tile = tile_map.get(focus) if focus in ("boyd", "defendant") else None
        which = tile if punch and tile in ("top", "bottom") else ""
        segs.append(SegmentLayout(i, window("top", i, which == "top"), window("bottom", i, which == "bottom"),
                                  which, pz if which else 1.0))
    return {
        "divider_y": DIVIDER_Y,
        "slot": [CANVAS_W, SLOT_H],
        "tile_map": dict(tile_map),
        "anchors": {"top": top_anchor.as_dict(), "bottom": bottom_anchor.as_dict()},
        "base": {"top": base_top.as_dict(), "bottom": base_bottom.as_dict()},
        "punch_zoom": pz,
        "follow": ({"recenter_frac": float(c["recenter_frac"]),
                    "segment_anchors": {slot: [p[0].as_dict() for p in plans[slot]] for slot in plans}}
                   if follow else None),
        "segments": [s.as_dict() for s in segs],
        "_segments": segs,
    }


def composition_checks(comp: dict[str, Any], overlay: dict[str, Any], tolerance_px: int = 40,
                       require_end_card: bool = False,
                       end_card_text: str = "FULL VIDEO OUT NOW") -> list[dict[str, Any]]:
    """Deterministic checks over the composition table: captions placed per
    speaker around the split (sided layouts) or on the rail (legacy),
    subjects near the horizontal centre of their slots, the divider identical
    on every segment, no overlay collision, and - for the live Short - the
    defendant on top, Boyd on the bottom, and the end card present."""
    out: list[dict[str, Any]] = []
    cx, cy = overlay["caption_center"]
    out.append({"check": "caption_center_x", "ok": abs(cx - CANVAS_W / 2.0) <= 2, "value": cx, "want": CANVAS_W / 2.0})
    if overlay.get("caption_sides"):
        sides = overlay["caption_sides"]
        out.append({"check": "caption_sides", "ok": bool(sides.get("ok")),
                    "value": {"above_bottom": sides["above"]["y"] + sides["above"]["h"], "below_top": sides["below"]["y"]},
                    "want": f"defendant block ends above y={comp['divider_y']}, Boyd block starts below it"})
    else:
        out.append({"check": "caption_center_y", "ok": abs(cy - comp["divider_y"]) <= 20, "value": cy,
                    "want": comp["divider_y"]})
    if require_end_card:
        tm = comp.get("tile_map") or {}
        out.append({"check": "defendant_top_boyd_bottom",
                    "ok": tm.get("defendant") == "top" and tm.get("boyd") == "bottom" and bool(tm.get("verified")),
                    "value": {k: tm.get(k) for k in ("defendant", "boyd", "verified", "source")}})
    for slot in ("top", "bottom"):
        # Centred within tolerance, full stop, in EVERY segment and at every
        # pan keyframe (the subject is measured per segment since 2026-09-28;
        # checking one Short-wide base let X4fi's 295 px lean pass). The old
        # "or at the zoom cap" clause let the crowbar defendant pass 242 px
        # off-centre; Nathan (2026-09-28): "they should always be in the
        # middle". A subject the cap cannot centre is centred by the blur fill.
        wins = [s[slot] for s in comp.get("segments") or [] if isinstance(s.get(slot), dict)] or [comp["base"][slot]]
        worst_i, worst_x = 0, CANVAS_W / 2.0
        for k, w in enumerate(wins):
            for sx in [w["subject_x"]] + [p["subject_x"] for p in w.get("pan") or []]:
                if abs(sx - CANVAS_W / 2.0) > abs(worst_x - CANVAS_W / 2.0):
                    worst_i, worst_x = k, sx
        ww = wins[worst_i]
        out.append({"check": f"{slot}_subject_centered", "ok": abs(worst_x - CANVAS_W / 2.0) <= tolerance_px,
                    "value": worst_x, "want": CANVAS_W / 2.0, "segment": worst_i,
                    "residual": round(worst_x - CANVAS_W / 2.0, 1),
                    "at_zoom_cap": any("zoom cap" in n for n in ww.get("notes", [])), "upscale": ww.get("upscale"),
                    "blur_fill_frac": ww.get("blur_fill_frac", 0.0)})
        sy = comp["base"][slot]["subject_y"]
        # Floor 0.12, not 0.2: a defendant standing at the lectern has his face
        # centre at ~13 % of the source tile (Garcia, 2026-09-06, fy 0.128 ->
        # 123 px of the 960 slot) and the slot is already the tile's full
        # height, so no zoom the taste cap allows can lower it. 12 % keeps the
        # whole face inside the slot and its top clear of the caption box
        # (66 px into the bottom slot).
        #
        # The ceiling used to be a flat 0.65 * SLOT_H on the face CENTRE, which
        # ignores how big the face is. Measured 2026-09-13 on IDGfe1rPUQo:6130:
        # the judge's webcam close-up (face_h 0.392 of the tile) centres at
        # 626.9 px (65.3 %) with the head top at 438.7 px and the chin at
        # 815.1 px — a correctly framed close-up refused by 3 px, and refused
        # for every legal window, because the slot is the tile's full height
        # (subject_y == fy * SLOT_H at any zoom). The bounds that matter are
        # where the head and the chin land, so they are what is checked when
        # the face box was measured. With no measurement the old centre band
        # still applies.
        fh = ((comp.get("anchors") or {}).get(slot) or {}).get("face_h")
        if fh:
            fh_px = float(fh) * SLOT_H
            out.append({"check": f"{slot}_subject_headroom",
                        "ok": (0.12 * SLOT_H <= sy
                               and sy - 0.5 * fh_px <= 0.62 * SLOT_H
                               and sy + 0.5 * fh_px <= 0.94 * SLOT_H),
                        "value": round(sy, 1), "face_h_px": round(fh_px, 1),
                        "head_top": round(sy - 0.5 * fh_px, 1), "chin": round(sy + 0.5 * fh_px, 1)})
        else:
            out.append({"check": f"{slot}_subject_headroom", "ok": 0.12 * SLOT_H <= sy <= 0.65 * SLOT_H,
                        "value": round(sy, 1), "face_h_px": None})
    divs = {s["divider_y"] for s in comp["segments"]}
    out.append({"check": "divider_fixed", "ok": divs == {DIVIDER_Y} or not divs, "value": sorted(divs)})
    scales = sorted({s["punch_scale"] for s in comp["segments"]})
    out.append({"check": "punch_scale_band", "ok": all(s == 1.0 or 1.04 <= s <= 1.15 for s in scales), "value": scales})
    # A punch-in is one zoom that stays on through a beat; the interior cuts
    # the planner makes inside that beat split it into several SEGMENTS but
    # not into several punch-ins. Counting segments refused Robinson's short
    # (2026-09-06: two punched beats, four punched segments). Count runs.
    flags = [bool(s["punch"]) for s in comp["segments"]]
    punches = sum(1 for k, p in enumerate(flags) if p and (k == 0 or not flags[k - 1]))
    # Count for evidence only. Editorial beat selection and spacing happen in
    # shorts_editor; layout validates geometry without reintroducing a hidden
    # global ceiling.
    out.append({"check": "punch_count", "ok": True, "value": punches, "segments_punched": sum(flags),
                "policy": "editorial_spacing"})
    out.append({"check": "overlay_collision", "ok": overlay["overlay_collision"] == "PASS", "value": overlay["collisions"]})
    if require_end_card:
        card = overlay.get("end_card")
        out.append({"check": "end_card", "ok": isinstance(card, dict) and card.get("text") == end_card_text,
                    "value": card})
    else:
        out.append({"check": "end_card", "ok": overlay.get("end_card") == "none", "value": overlay.get("end_card")})
    return out
