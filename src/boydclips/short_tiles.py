# -*- coding: utf-8 -*-
"""Which Zoom tile is Judge Boyd and which is the defendant - by WHO is in it.

spec/SPEC.md §4 (2026-09-28): "Defendant on top, Boyd on the bottom ...
Boyd's tile is found by face recognition, never by left/right."

What this replaces, measured on 15 cached sources (2026-09-28 audit):

  * render.detect_tile_crops kept the two highest-MOTION tiles with no role
    check: XhlKwGPztS8 kept the attorney and dropped the defendant;
  * a courtroom tile and Boyd's tile that touch without a gutter were one
    1280-wide "tile" (mvGmUbuS0sU);
  * a single-camera frame was cut in half and the halves called two people
    (X4fifbLpvYs);
  * the judge-tile check only LABELLED a tile, with a silent "right" default
    when she was not recognised (jK9OM6ZCkF0 labelled a witness as Boyd).

What this does:

  1. the tile grid is measured (render.detect_tile_grid); a tile much wider
     than a camera is split at a measured vertical SEAM (the column where two
     different pictures meet); a frame with no seam is ONE camera and is
     never halved;
  2. the Zoom logo box is cut out of any tile that reaches it;
  3. Boyd is recognised (tools/identity.py, SFace against the approved Boyd
     reference) on several frames INSIDE the Short's own segments; her tile
     is the one her face is in, with the median cosine recorded; below the
     documented same-person threshold the Short is REFUSED;
  4. the defendant's tile is the tile of the person Boyd is talking to:
     tiles whose name label reads as an attorney / witness / interpreter /
     probation / prosecutor are excluded (OCR, when rapidocr is installed);
     among the rest, a person's face must be present, and when several
     remain the one whose mouth moves while Boyd's does not (speaking
     activity during the other side's lines) wins - or the Short is refused.

The result is always ordered (defendant, boyd): defendant stacked on top,
Boyd on the bottom.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from . import render

log = logging.getLogger("boydclips.short_tiles")

ROOT = Path(__file__).resolve().parents[2]
# The Zoom watermark, bottom-right of the court's 16:9 frame, as fractions of
# the frame (measured on XhlKwGPztS8 / mvGmUbuS0sU / X4fifbLpvYs: x 1095-1230,
# y 648-683 of 1280x720), padded.
ZOOM_LOGO_FRAC = (0.79, 0.875, 0.975, 0.965)           # x0, y0, x1, y1 (x0 0.79: the "Z" glyph showed at 0.835, RC Curtis)
# Measured 2026-09-28 on 8 cached sources: where two Zoom cameras meet without
# a gutter the seam column is 15-18.5x its neighbourhood (grey diff 45-63) and
# sits at the middle of the band (x 637-640 of 1280); the strongest column
# inside the single-camera X4fifbLpvYs frame (a door frame) is 8.5x / 19.7.
SEAM_RATIO = 10.0           # a seam column differs from its neighbours this many times more
SEAM_MIN_DIFF = 30.0        # ... and by at least this much grey level
SEAM_WINDOW = (0.44, 0.56)  # ... inside the middle of the band (Zoom splits it evenly)
WIDE_ASPECT = 2.6           # a 16:9 camera is 1.78; two side by side are ~3.5
TILE_INSET = 6              # px trimmed off every tile edge (Zoom's green speaker border)
# OCR runs the labels together ("AttyMLissChristian"), so a role word only has
# to START the label or follow a non-letter.
NON_DEFENDANT_LABEL = re.compile(
    r"(?:^|[^a-z])(?:atty|attorney|esq|lawyer|counsel|witness|interpreter|interp|probation|csco|"
    r"officer|state of|d\.a\.|district attorney|prosecutor|asst|assistant|judge|clerk|bailiff|"
    r"court\s*-?\s*reporter|deputy|sheriff|ada(?![a-z]))", re.I)  # "ADA Kaytlyn Wilkes 701", "Brenna-CourtReporter" (TI8CT3gNQhk, 2026-10-12)
COURTROOM_LABEL = re.compile(r"(?:187|court(?!\s*-?\s*reporter)|^\s*dc\b|th\s*dc)", re.I)  # not "Court Reporter" (TI8CT3gNQhk, 2026-10-12)


@dataclass
class Tile:
    x: int
    y: int
    w: int
    h: int
    activity: float = 0.0
    note: str = ""

    @property
    def crop(self) -> str:
        w, h = self.w - self.w % 2, self.h - self.h % 2
        return f"crop={w}:{h}:{self.x}:{self.y}"

    def contains(self, cx: float, cy: float) -> bool:
        return self.x <= cx < self.x + self.w and self.y <= cy < self.y + self.h

    def as_dict(self) -> dict[str, Any]:
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h, "crop": self.crop,
                "activity": self.activity, "note": self.note}


@dataclass
class TileID:
    ok: bool = False
    refusal: str | None = None
    defendant: Tile | None = None
    boyd: Tile | None = None
    boyd_score: float = -1.0
    boyd_frames: int = 0
    frames: int = 0
    defendant_method: str = ""
    defendant_face: tuple[float, float, float, float] | None = None     # median box in SOURCE pixels
    boyd_face: tuple[float, float, float, float] | None = None
    tiles: list[dict] = field(default_factory=list)
    layout: str = ""
    logo_box: list[int] | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def crops(self) -> tuple[str, str]:
        """(top, bottom) = (defendant, boyd)."""
        return self.defendant.crop, self.boyd.crop

    @property
    def tile_map(self) -> dict[str, Any]:
        return {"defendant": "top", "boyd": "bottom", "verified": self.ok,
                "source": f"identity (median cosine {self.boyd_score:.2f} over {self.boyd_frames}/{self.frames} frames)",
                "defendant_method": self.defendant_method}

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "refusal": self.refusal, "layout": self.layout,
                "top": {"role": "defendant", **(self.defendant.as_dict() if self.defendant else {})},
                "bottom": {"role": "boyd", **(self.boyd.as_dict() if self.boyd else {})},
                "boyd_identity": {"median_cosine": round(self.boyd_score, 3), "frames": self.boyd_frames,
                                  "of": self.frames, "threshold": _identity().COSINE_SAME,
                                  "verified": bool(self.ok and self.boyd_score >= _identity().COSINE_SAME)},
                "defendant_method": self.defendant_method, "candidates": self.tiles,
                "logo_box": self.logo_box, "notes": self.notes}


def _identity():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import identity  # noqa: WPS433
    return identity


def grab_frames(source: Path, times: Sequence[float]):
    """BGR frames (numpy) at the given FILE times; unreadable times skipped."""
    import numpy as np
    w, h = render.probe_dimensions(source)
    out = []
    for t in times:
        proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(source),
                               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                              capture_output=True, timeout=120)
        if proc.returncode == 0 and len(proc.stdout) >= w * h * 3:
            out.append((float(t), np.frombuffer(proc.stdout[: w * h * 3], dtype=np.uint8).reshape(h, w, 3)))
    return out


def seam_columns(grays: Sequence[Any], x0: int, x1: int, y0: int, y1: int) -> list[tuple[int, float, float]]:
    """[(x, ratio, diff)] for columns in [x0, x1): how much column x differs
    from column x+1 (median over frames, mean over rows y0:y1), against its
    neighbourhood. Two cameras meeting make one column stand far above its
    neighbours in EVERY frame; one camera does not."""
    import numpy as np
    if not grays:
        return []
    diffs = np.median(np.stack([np.abs(np.diff(g[y0:y1].astype(np.float32), axis=1)).mean(axis=0)
                                for g in grays]), axis=0)
    out = []
    for x in range(max(6, x0), min(len(diffs) - 6, x1)):
        neigh = np.concatenate([diffs[max(0, x - 40):x - 4], diffs[x + 5:x + 41]])
        base = float(np.median(neigh)) if neigh.size else 0.0
        out.append((x, float(diffs[x]) / max(base, 0.5), float(diffs[x])))
    return out


def find_seam(grays: Sequence[Any], tile: Tile) -> int | None:
    """Source x of the seam inside a too-wide tile, or None (one camera)."""
    lo, hi = SEAM_WINDOW
    cols = seam_columns(grays, tile.x + int(tile.w * lo), tile.x + int(tile.w * hi),
                        tile.y + 2, tile.y + tile.h - 2)
    if not cols:
        return None
    x, ratio, diff = max(cols, key=lambda c: c[1])
    return x + 1 if ratio >= SEAM_RATIO and diff >= SEAM_MIN_DIFF else None


def logo_box(w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = ZOOM_LOGO_FRAC
    return int(w * x0), int(h * y0), int(w * x1), int(h * y1)


def exclude_logo(tile: Tile, box: tuple[int, int, int, int]) -> Tile:
    """Cut the Zoom logo out of a tile that reaches it (spec §4: always crop
    out the Zoom logo): the rows above it when that keeps >= 80 % of the
    tile, otherwise the columns left of it."""
    bx0, by0, bx1, by1 = box
    if tile.x + tile.w <= bx0 or tile.x >= bx1 or tile.y + tile.h <= by0 or tile.y >= by1:
        return tile
    if by0 - tile.y >= 0.8 * tile.h:
        return Tile(tile.x, tile.y, tile.w, by0 - tile.y - 2, tile.activity, (tile.note + " logo rows cut").strip())
    return Tile(tile.x, tile.y, max(32, bx0 - tile.x - 2), tile.h, tile.activity, (tile.note + " logo columns cut").strip())


def measure_tiles(source: Path, grays: Sequence[Any]) -> tuple[list[Tile], str, list[str]]:
    """The camera tiles of the source: the measured grid, too-wide tiles split
    at a real seam, and a gutterless frame checked for a seam - never halved
    blind. Returns (tiles, layout, notes)."""
    w, h = render.probe_dimensions(source)
    notes: list[str] = []
    grid = [Tile(t["x"], t["y"], t["w"], t["h"], float(t.get("activity", 0.0)))
            for t in render.detect_tile_grid(source)]
    layout = "grid" if len(grid) >= 2 else "single"
    if not grid:
        grid = [Tile(0, 0, w, h, 0.0, "whole frame (no gutters)")]
    tiles: list[Tile] = []
    for t in grid:
        if t.w / max(1, t.h) > WIDE_ASPECT or (layout == "single"):
            x = find_seam(grays, t)
            if x is not None:
                tiles += [Tile(t.x, t.y, x - t.x, t.h, t.activity, "split at seam"),
                          Tile(x, t.y, t.x + t.w - x, t.h, t.activity, "split at seam")]
                notes.append(f"tile {t.w}x{t.h}@{t.x},{t.y} split at a measured seam x={x}")
                layout = "grid+seam"
                continue
            if t.w / max(1, t.h) > WIDE_ASPECT:
                notes.append(f"tile {t.w}x{t.h}@{t.x},{t.y} is wide but has no seam: one camera")
        tiles.append(t)
    box = logo_box(w, h)
    # Inset every edge: Zoom draws its green active-speaker rectangle just
    # inside the tile border (render.detect_tile_crops' inset=6, measured).
    tiles = [Tile(t.x + TILE_INSET, t.y + TILE_INSET, t.w - 2 * TILE_INSET, t.h - 2 * TILE_INSET, t.activity, t.note)
             for t in tiles if t.w >= 64 and t.h >= 64]
    tiles = [exclude_logo(t, box) for t in tiles]
    return tiles, layout, notes


_OCR = None


def _label_text(frame, tile: Tile) -> str:
    """OCR of the tile's name label (bottom strip). An OCR failure raises: an
    empty label silently let an attorney's tile pass as the defendant's."""
    global _OCR
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR  # noqa: WPS433
        _OCR = RapidOCR()
    # Zoom draws the name at the bottom-left of the participant's SLOT, which
    # for a narrow (portrait) camera lies left of the picture itself.
    fh, fw = frame.shape[:2]
    y0, y1 = max(0, tile.y + tile.h - 34), min(fh, tile.y + tile.h + 4)
    x0 = max(0, tile.x - (tile.w if tile.w < 0.6 * tile.h else 0))
    strip = frame[y0:y1, x0: min(fw, tile.x + tile.w)]
    res, _ = _OCR(strip)
    text = " ".join(str(r[1]) for r in (res or []))
    return re.sub(r"[^\x20-\x7e]", "", text).strip()     # Zoom labels are Latin; drop OCR noise


def _name_matches(label: str, name: str) -> bool:
    """A Zoom name label names the records-verified defendant: a label word of 4+ letters inside a name word or the
    other way round (OCR drops edge letters). Only the label's owner part (before a comma) counts: on TI8CT3gNQhk
    (2026-10-12) the defendant's tile read '187th Hudgins' and her attorney's 'Kristine McDonald, Trisha H...'."""
    owner = (label or "").split(",")[0]   # "Kristine McDonald, Trisha H..." is the attorney's camera, named for her client
    lw = [w for w in re.findall(r"[a-z]+", owner.lower()) if len(w) >= 4]
    nw = [w for w in re.findall(r"[a-z]+", (name or "").lower()) if len(w) >= 4]
    return any(a in b or b in a for a in lw for b in nw)


def identify(source: Path, offset: float, times: Sequence[float], *,
             speech_activity: Any = None, min_frames: int = 5, defendant_name: str | None = None) -> TileID:
    """Identify Boyd's and the defendant's tiles on frames at SOURCE times
    `times` (inside the Short). `speech_activity(boyd_face, {tile_index:
    face_box}) -> {tile_index: score}` is an optional callback that scores
    how much each candidate's mouth moves while Boyd's does not."""
    import cv2  # noqa: WPS433
    import numpy as np
    res = TileID()
    ident = _identity()
    thr = float(ident.COSINE_SAME)
    frames = grab_frames(source, [max(0.0, t - offset) for t in times])
    res.frames = len(frames)
    if len(frames) < min(min_frames, len(times)):
        res.refusal = f"only {len(frames)} of {len(times)} probe frames could be read"
        return res
    grays = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for _t, f in frames]
    tiles, res.layout, res.notes = measure_tiles(source, grays)
    w, h = render.probe_dimensions(source)
    res.logo_box = list(logo_box(w, h))
    ref = ident.load_reference()
    if ref is None:
        res.refusal = "Boyd's face reference (config/boyd_reference.npy) is missing - identity cannot be verified"
        return res
    per_tile: list[dict[str, Any]] = [{"boyd": [], "faces": 0, "boxes": [], "boyd_boxes": []} for _ in tiles]
    for fi, (_t, frame) in enumerate(frames):
        rows = ident.faces_in(frame, score=0.6)
        best_tile, best_score, best_row = None, -1.0, None
        frame_best = [-1.0] * len(tiles)
        for r in rows:
            cx, cy = float(r[0]) + float(r[2]) / 2.0, float(r[1]) + float(r[3]) / 2.0
            k = next((n for n, t in enumerate(tiles) if t.contains(cx, cy)), None)
            if k is None:
                continue
            s = float(ident.score_against(ident.embed(frame, r), ref))
            per_tile[k]["faces"] += 1
            per_tile[k]["boxes"].append((float(r[0]), float(r[1]), float(r[2]), float(r[3]), s, fi))
            frame_best[k] = max(frame_best[k], s)
            if s > best_score:
                best_tile, best_score, best_row = k, s, r
        for k in range(len(tiles)):
            per_tile[k]["boyd"].append(frame_best[k])
            if frame_best[k] > -1.0:
                per_tile[k]["face_frames"] = per_tile[k].get("face_frames", 0) + 1
        if best_tile is not None and best_score >= thr:
            per_tile[best_tile]["boyd_boxes"].append(tuple(float(v) for v in best_row[:4]))
            per_tile[best_tile]["wins"] = per_tile[best_tile].get("wins", 0) + 1
    labels = [_label_text(frames[len(frames) // 2][1], t) for t in tiles]
    for k, t in enumerate(tiles):
        vals = [v for v in per_tile[k]["boyd"] if v > -1.0]
        res.tiles.append({**t.as_dict(), "face_frames": per_tile[k].get("face_frames", 0), "label": labels[k],
                          "boyd_median": round(float(np.median(vals)), 3) if vals else None,
                          "boyd_wins": per_tile[k].get("wins", 0)})
    wins = [per_tile[k].get("wins", 0) for k in range(len(tiles))]
    if not tiles or max(wins, default=0) == 0:
        best = max((r["boyd_median"] or -1 for r in res.tiles), default=-1)
        res.refusal = (f"Boyd was not recognised in any tile on {len(frames)} frames inside the Short "
                       f"(best median cosine {best:.2f} < {thr}) - unverified identity, no Short")
        return res
    kb = int(np.argmax(wins))
    scores = [v for v in per_tile[kb]["boyd"] if v > -1.0]
    res.boyd_score = float(np.median(scores)) if scores else -1.0
    res.boyd_frames = wins[kb]
    if res.boyd_score < thr or wins[kb] < max(3, int(0.6 * len(frames))):
        res.refusal = (f"Boyd's identity is not verified: median cosine {res.boyd_score:.2f} "
                       f"(threshold {thr}), recognised in {wins[kb]}/{len(frames)} frames")
        return res
    res.boyd = tiles[kb]
    bb = np.median(np.array(per_tile[kb]["boyd_boxes"]), axis=0)
    res.boyd_face = tuple(float(v) for v in bb)
    if tiles[kb].w / max(1, tiles[kb].h) > WIDE_ASPECT:
        res.refusal = "Boyd's tile is a merged wide tile with no measurable seam - her picture cannot be isolated"
        return res
    # the defendant: the person she is talking to
    cands = []
    for k, t in enumerate(tiles):
        if k == kb:
            continue
        label = labels[k]
        if label and NON_DEFENDANT_LABEL.search(label) and not COURTROOM_LABEL.search(label):
            res.tiles[k]["excluded"] = f"name label reads {label!r}"
            continue
        named_tile = bool(defendant_name and _name_matches(label, defendant_name))
        if not named_tile and per_tile[k].get("face_frames", 0) < max(1, int(0.4 * len(frames))):  # a mask can hide a named face
            res.tiles[k]["excluded"] = f"a face in only {per_tile[k].get('face_frames', 0)}/{len(frames)} frames"
            continue
        cands.append(k)
    if not cands:
        res.refusal = "no tile holds the person Boyd is talking to (attorney / witness / empty tiles only)"
        return res
    method = ""
    named = [k for k in cands if defendant_name and _name_matches(labels[k], defendant_name)]
    if len(cands) == 1:
        kd, method = cands[0], "the only non-Boyd tile with a person that is not labelled attorney/witness"
    elif len(named) == 1:
        kd, method = named[0], f"the only tile whose name label {labels[named[0]]!r} matches the records name"
    else:
        scores = {}
        if speech_activity is not None:
            faces = {}
            for k in cands:
                boxes = [b[:4] for b in per_tile[k]["boxes"]]
                if boxes:
                    big = max(boxes, key=lambda b: b[2] * b[3])
                    faces[k] = big
            try:
                scores = dict(speech_activity(res.boyd_face, faces) or {})
            except Exception as exc:  # noqa: BLE001
                res.notes.append(f"speaking activity unavailable: {exc}")
        for k in cands:
            res.tiles[k]["speaking_score"] = scores.get(k)
        ranked = sorted(((scores.get(k), k) for k in cands if scores.get(k) is not None), reverse=True)
        if len(ranked) >= 2 and ranked[0][0] - ranked[1][0] >= 0.15:
            kd, method = ranked[0][1], (f"speaking activity while Boyd is silent "
                                        f"({ranked[0][0]:.2f} vs {ranked[1][0]:.2f})")
        else:
            # No guess: a label alone does not say who is talking to Boyd.
            res.refusal = ("the defendant's tile is ambiguous: "
                           + ", ".join(f"{tiles[k].w}x{tiles[k].h}@{tiles[k].x},{tiles[k].y} "
                                       f"label {labels[k]!r} speaking {scores.get(k)}" for k in cands))
            return res
    res.defendant = tiles[kd]
    # ONE person's face. A courtroom tile holds the defendant, counsel and an
    # officer; the median over all their boxes was a point between them
    # (crowbar 2ke8yWbgfnk:5258, 2026-09-28: x=297, between the defendant at
    # ~95 and counsel at ~460), so "the defendant's lips" were background.
    # Who stands at the lectern is not a position: counsel stood LEFT of the
    # defendant on WQMMqJp9s0g:4321 (2026-09-28) and "left of 2" framed
    # counsel. When two or more people stand there, the one whose mouth
    # moves while Boyd is silent is the defendant (measured there: 1.81 for
    # the defendant vs -0.12 for counsel). The lectern rule is the fallback.
    from .pipeline import choose_subject_face
    td = tiles[kd]
    people = lectern_people(per_tile[kd]["boxes"], td, len(frames))
    if len(people) >= 2:
        orange = jail_orange_person([f for _t, f in frames], people, td)
        if orange is not None:
            res.defendant_face = people[orange[0]]
            res.notes.append("defendant face: the one lectern face in jail orange ("
                             + "/".join(f"{s:.2f}" for s in orange[1]) + f" at x "
                             + "/".join(str(round(p[0])) for p in people)
                             + f", chose x {round(res.defendant_face[0])})")
    if res.defendant_face is None and len(people) >= 2 and speech_activity is not None:
        try:
            said = dict(speech_activity(res.boyd_face, dict(enumerate(people))) or {})
        except Exception as exc:  # noqa: BLE001
            said = {}
            res.notes.append(f"speaking activity unavailable for the lectern faces: {exc}")
        ranked = sorted(((v, k) for k, v in said.items() if v is not None), reverse=True)
        if len(ranked) >= 2 and ranked[0][0] - ranked[1][0] >= 0.15:
            res.defendant_face = people[ranked[0][1]]
            res.notes.append(f"defendant face: the lectern face that speaks while Boyd is silent "
                             f"({ranked[0][0]:.2f} vs {ranked[1][0]:.2f}, {len(people)} faces at x "
                             + "/".join(str(round(p[0])) for p in people)
                             + f", chose x {round(res.defendant_face[0])})")
    if res.defendant_face is None:
        picks = []
        for fi in sorted({b[5] for b in per_tile[kd]["boxes"]}):
            rows = [b for b in per_tile[kd]["boxes"] if b[5] == fi]
            inside = [(b[2], (b[0] + b[2] / 2.0 - td.x) / td.w, (b[1] + b[3] / 2.0 - td.y) / td.h,
                       b[2] / td.w, b[3] / td.h) for b in rows]
            pick = choose_subject_face(inside, "defendant")
            if pick is not None:
                picks.append(rows[inside.index(pick)][:4])
        if picks:
            res.defendant_face = tuple(float(v) for v in np.median(np.array(picks), axis=0))
    res.defendant_method = method
    res.ok = True
    return res


# County-jail orange on the torso below a face (OpenCV HSV). A person at the lectern in jail orange is the defendant
# whoever talks more: counsel out-talked the defendant on VKbTbQ8mex8:10946 (2026-10-01) and the Short framed him
# (render watch: "the bald defence lawyer ... only a sliver of orange jumpsuit"). Measured there: 0.59 of the
# defendant's torso box, 0.00 for counsel and the officer beside him. Counsel standing shoulder to shoulder with
# him still caught 0.26 of orange in the Short's own frames (0.63 for the defendant), so the defendant is the one
# clearly MORE orange than anyone else, not the only one with any.
JAIL_ORANGE_HSV = ((5, 120, 90), (22, 255, 255))
JAIL_ORANGE_MIN = 0.40          # the defendant's share
JAIL_ORANGE_LEAD = 0.25         # ... at least this far ahead of the next person
JAIL_ORANGE_RATIO = 2.0         # ... and at least twice theirs (two co-defendants in orange: no answer)


def jail_orange_share(frame: Any, box: Sequence[float], tile: Tile) -> float | None:
    """Share of jail-orange pixels in the chest box straight below a face (x, y, w, h in source pixels), clipped
    to the tile; None when the box falls outside it."""
    import cv2  # noqa: WPS433
    x, y, w, h = (float(v) for v in box[:4])
    x0, x1 = int(max(tile.x, x)), int(min(tile.x + tile.w, x + w))
    y0, y1 = int(max(tile.y, y + 1.3 * h)), int(min(tile.y + tile.h, y + 2.8 * h))
    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return None
    lo, hi = JAIL_ORANGE_HSV
    return float((cv2.inRange(cv2.cvtColor(roi, cv2.COLOR_BGR2HSV), lo, hi) > 0).mean())


def jail_orange_person(frames: Sequence[Any], people: Sequence[Sequence[float]], tile: Tile) -> tuple[int, list[float]] | None:
    """(index, median shares) of the one person clearly in jail orange; None when nobody or several are."""
    import numpy as np
    shares = []
    for p in people:
        vals = [s for s in (jail_orange_share(f, p, tile) for f in frames) if s is not None]
        shares.append(float(np.median(vals)) if vals else 0.0)
    if not shares:
        return None
    best = max(range(len(shares)), key=lambda k: shares[k])
    second = max((s for k, s in enumerate(shares) if k != best), default=0.0)
    if (shares[best] >= JAIL_ORANGE_MIN and shares[best] - second >= JAIL_ORANGE_LEAD
            and shares[best] >= JAIL_ORANGE_RATIO * second):
        return best, shares
    return None


def lectern_people(boxes: Sequence[Sequence[float]], tile: Tile, frames: int) -> list[tuple[float, float, float, float]]:
    """The people standing in a courtroom tile, one median face box each
    (source pixels). `boxes` rows are (x, y, w, h, score, frame index).
    Per frame only substantial faces not centred at the tile edge count (the
    lectern rule's pool: no gallery, no prosecutor half out of frame); faces
    across frames are grouped by centre x, and a person must be seen in at
    least 40 % of the frames."""
    import numpy as np
    from .pipeline import SUBJECT_FACE_EDGE_FRAC, SUBJECT_FACE_MIN_REL_WIDTH
    pool = []
    for fi in sorted({b[5] for b in boxes}):
        rows = [b for b in boxes if b[5] == fi]
        wmax = max(b[2] for b in rows)
        for b in rows:
            fx = (b[0] + b[2] / 2.0 - tile.x) / tile.w
            if b[2] >= SUBJECT_FACE_MIN_REL_WIDTH * wmax and SUBJECT_FACE_EDGE_FRAC <= fx <= 1 - SUBJECT_FACE_EDGE_FRAC:
                pool.append(b)
    pool.sort(key=lambda b: b[0] + b[2] / 2.0)
    groups: list[list[Sequence[float]]] = []
    for b in pool:
        if groups and (b[0] + b[2] / 2.0) - (groups[-1][-1][0] + groups[-1][-1][2] / 2.0) <= b[2]:
            groups[-1].append(b)
        else:
            groups.append([b])
    need = max(2, int(0.4 * frames))
    return [tuple(float(v) for v in np.median(np.array([g[:4] for g in grp]), axis=0))
            for grp in groups if len({g[5] for g in grp}) >= need]
