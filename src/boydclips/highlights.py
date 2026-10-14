"""Measured highlight roll-off, per video and per camera (Nathan 2026-10-05,
option "A: tame the hot spots": "the super bright white light in the back
always taken care of").

The court feed is a Zoom gallery; each camera exposes on its own, and the hot
spots differ per camera (the defendant room's ceiling lights, the wall behind
Boyd). For each tile this module samples real frames of the tile's source
crop, measures how much of it is clipped, and returns an ffmpeg `curves`
filter that rolls the top of the range off with a soft knee (slope 1 at the
knee, so nothing below it changes and there is no visible kink) to a ceiling
under clipping, with a tiny warm bias on the recovered highlights. A tile with
no hot spots gets "" - no filter at all.

Faces are midtones and must not darken: when YuNet finds faces in the sampled
tile, the knee is raised until the faces' mean luma changes by less than
`max_face_change` (default 1.5%). The same curve is available as numpy LUTs
(`luts`) for the long-form renderer, which grades frames in Python.

Config (output.short.color.highlights / output.longform.picture.highlights):
  enabled: true
  knee: 0.68              # where the roll-off starts (fraction of full scale)
  ceiling: 0.94           # where full white lands
  warm: 0.008             # red ceiling +warm, blue ceiling -warm (recovered highlights only)
  min_clipped_frac: 0.003 # luma >= 245 on at least this share of the tile, else ""
  max_face_change: 0.015  # the knee rises until faces change less than this
  knee_max: 0.86
  samples: 12             # frames sampled across the span
  post_contrast: 1.0      # filled in by the caller from the grade that follows
  tile_ceiling: null      # or the caller sets the tile ceiling itself (pre-inverted later grade)
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any, Sequence

import numpy as np

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "knee": 0.68,
    "ceiling": 0.94,
    "warm": 0.008,
    "min_clipped_frac": 0.003,
    "max_face_change": 0.015,
    "knee_max": 0.86,
    "samples": 12,
    # contrast of the common grade that runs AFTER this per-tile stage (the
    # Short's floor eq, contrast=1.08): measured 2026-10-05, a 0.94 tile
    # ceiling came back to luma 249 through it (5.7% / 15.6% clipped again),
    # so the tile ceiling is pre-compensated: 0.5 + (ceiling - 0.5) / contrast
    "post_contrast": 1.0,
}
CLIP_LUMA = 245
LUMA_W = np.array([0.299, 0.587, 0.114], np.float32)
_ROOT = Path(__file__).resolve().parents[2]
YUNET = _ROOT / "models" / "yunet2023.onnx"


def contrast_of(grade: str | None) -> float:
    """The `contrast=` of an eq grade string ("eq=contrast=1.08:..."), else 1."""
    import re
    m = re.search(r"contrast=([0-9.]+)", grade or "")
    return float(m.group(1)) if m else 1.0


def tile_ceiling(ceiling: float, post_contrast: float) -> float:
    """The ceiling to roll the tile to so that, after the common grade's
    contrast (about mid-grey), full white lands on `ceiling`."""
    pc = max(1.0, float(post_contrast or 1.0))
    return 0.5 + (float(ceiling) - 0.5) / pc


def cfg_of(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """The highlights block with defaults filled in; None/{} -> disabled."""
    if not cfg:
        return {**DEFAULTS, "enabled": False}
    return {**DEFAULTS, **cfg}


# ---------------------------------------------------------------- frames
def sample_times(spans: Sequence[tuple[float, float]], n: int) -> list[float]:
    """n times spread evenly over the total length of `spans` (file seconds),
    each one inside a span, never on its first or last frame."""
    spans = [(float(a), float(b)) for a, b in spans if float(b) > float(a)]
    total = sum(b - a for a, b in spans)
    if not spans or total <= 0 or n <= 0:
        return []
    out = []
    for i in range(n):
        target = total * (i + 0.5) / n
        for a, b in spans:
            if target <= b - a:
                out.append(round(a + target, 3))
                break
            target -= b - a
    return out


def sample_frames(source: Path | str, times: Sequence[float], size: tuple[int, int] | None = None) -> list[np.ndarray]:
    """RGB frames of `source` at file times `times` (one accurate seek each)."""
    if size is None:
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "csv=p=0", str(source)],
                               capture_output=True, text=True, check=True).stdout.strip().split("\n")[0]
        size = tuple(int(v) for v in probe.split(",")[:2])  # type: ignore[assignment]
    w, h = size
    frames = []
    for t in times:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{max(0.0, float(t)):.3f}", "-i", str(source),
                              "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        if len(raw) >= w * h * 3:
            frames.append(np.frombuffer(raw[: w * h * 3], np.uint8).reshape(h, w, 3))
    return frames


def parse_rect(crop: str | Sequence[int]) -> tuple[int, int, int, int]:
    """(x, y, w, h) from `crop=W:H:X:Y` or an (x, y, w, h) sequence."""
    if isinstance(crop, str):
        body = crop.split("=", 1)[1] if "=" in crop.split(":")[0] else crop
        w, h, x, y = (int(float(v)) for v in body.split(":")[:4])
        return x, y, w, h
    x, y, w, h = (int(v) for v in crop)
    return x, y, w, h


# ---------------------------------------------------------------- curve
def _alpha(knee: float, ceiling: float) -> float:
    """The exponential rate that makes the roll-off's slope 1 at the knee."""
    r = (ceiling - knee) / (1.0 - knee)
    lo, hi = 1e-6, 60.0
    for _ in range(80):
        a = (lo + hi) / 2
        if r * a / (1 - math.exp(-a)) > 1:
            hi = a
        else:
            lo = a
    return (lo + hi) / 2


def roll_off(x: np.ndarray | float, knee: float, ceiling: float) -> np.ndarray:
    """Soft knee: identity up to `knee`, then an exponential shoulder that
    leaves the knee with slope 1 and lands full scale on `ceiling`."""
    x = np.asarray(x, np.float64)
    if ceiling >= 1.0 or knee >= ceiling:
        return x.copy()
    a = _alpha(knee, ceiling)
    t = np.clip((x - knee) / (1.0 - knee), 0.0, 1.0)
    return np.where(x <= knee, x, knee + (ceiling - knee) * (1 - np.exp(-a * t)) / (1 - math.exp(-a)))


def channel_ceilings(ceiling: float, warm: float) -> tuple[float, float, float]:
    return (min(0.999, ceiling + warm), ceiling, ceiling - warm)


def luts(knee: float, ceiling: float, warm: float = 0.0) -> np.ndarray:
    """(3, 256) uint8 per-channel LUTs (R, G, B) of the roll-off."""
    x = np.arange(256) / 255.0
    return np.stack([np.clip(np.round(roll_off(x, knee, c) * 255), 0, 255).astype(np.uint8)
                     for c in channel_ceilings(ceiling, warm)])


def apply_luts(rgb: np.ndarray, lut: np.ndarray) -> np.ndarray:
    """Apply (3, 256) LUTs to an HxWx3 RGB uint8 array."""
    out = np.empty_like(rgb)
    for c in range(3):
        out[..., c] = lut[c][rgb[..., c]]
    return out


def curve_points(knee: float, ceiling: float, n: int = 9) -> str:
    """ffmpeg `curves` point list: identity anchors below the knee, then n
    points along the shoulder (dense enough that the spline follows it)."""
    pts = [(0.0, 0.0), (knee * 0.5, knee * 0.5), (knee, knee)]
    for i in range(1, n + 1):
        x = knee + (1 - knee) * i / n
        pts.append((x, float(roll_off(x, knee, ceiling))))
    return " ".join(f"{x:.4f}/{y:.4f}" for x, y in pts)


def curves_filter(knee: float, ceiling: float, warm: float = 0.0) -> str:
    rc, gc, bc = channel_ceilings(ceiling, warm)
    if abs(warm) < 1e-9:
        return f"curves=all='{curve_points(knee, ceiling)}'"
    return (f"curves=r='{curve_points(knee, rc)}'"
            f":g='{curve_points(knee, gc)}'"
            f":b='{curve_points(knee, bc)}'")


# ---------------------------------------------------------------- measure
def tile_stats(frames: Sequence[np.ndarray], rect: Sequence[int]) -> dict[str, Any]:
    x, y, w, h = rect
    if not frames:
        return {"frames": 0, "clipped_frac": 0.0}
    stack = np.stack([f[y:y + h, x:x + w] for f in frames])
    lum = stack.astype(np.float32) @ LUMA_W
    mx = stack.max(axis=3)
    clipped = float((lum >= CLIP_LUMA).mean())
    per_frame = [round(float((lum[i] >= CLIP_LUMA).mean()), 5) for i in range(len(frames))]
    return {"frames": len(frames), "clipped_frac": round(clipped, 5),
            "clipped_frac_max_frame": max(per_frame),
            "luma_p50": round(float(np.percentile(lum, 50)), 1),
            "luma_p99": round(float(np.percentile(lum, 99)), 1),
            "maxch_p99": round(float(np.percentile(mx, 99)), 1)}


def face_boxes(frames: Sequence[np.ndarray], rect: Sequence[int]) -> list[tuple[int, np.ndarray]]:
    """(frame index, inner face pixels RGB) from YuNet on each sampled tile:
    the central half of each box, so the background inside the box corners
    (ceiling, wall) does not count as skin. [] when the model is missing."""
    try:
        import cv2
    except ImportError:
        return []
    if not YUNET.exists():
        return []
    x, y, w, h = rect
    det = cv2.FaceDetectorYN.create(str(YUNET), "", (w, h), 0.6, 0.3, 5000)
    out = []
    for i, f in enumerate(frames):
        tile = np.ascontiguousarray(f[y:y + h, x:x + w, ::-1])
        _, found = det.detect(tile)
        for r in ([] if found is None else found):
            fx, fy, fw, fh = (int(v) for v in r[:4])
            if fw < 12 or fh < 12:
                continue
            x0, y0 = max(0, fx + fw // 4), max(0, fy + fh // 4)
            x1, y1 = min(w, fx + 3 * fw // 4), min(h, fy + 3 * fh // 4)
            if x1 > x0 and y1 > y0:
                out.append((i, f[y + y0:y + y1, x + x0:x + x1]))
    return out


def face_change(faces: Sequence[tuple[int, np.ndarray]], lut: np.ndarray) -> float:
    """Relative change of the faces' mean luma under `lut` (negative = darker)."""
    if not faces:
        return 0.0
    before = float(np.mean([(f.astype(np.float32) @ LUMA_W).mean() for _, f in faces]))
    after = float(np.mean([(apply_luts(f, lut).astype(np.float32) @ LUMA_W).mean() for _, f in faces]))
    return (after / before - 1.0) if before > 0 else 0.0


def plan_tile(frames: Sequence[np.ndarray], rect: Sequence[int], cfg: dict[str, Any] | None,
              faces: Sequence[tuple[int, np.ndarray]] | None = None) -> dict[str, Any]:
    """Measure one tile and decide its roll-off. Returns a record with
    `filter` ("" when the tile has no hot spots or the switch is off),
    `knee`/`ceiling`/`warm` and the numbers it was decided on."""
    c = cfg_of(cfg)
    rect = parse_rect(rect)
    rec: dict[str, Any] = {"rect": list(rect), "filter": "", "lut": None}
    if not c["enabled"]:
        rec["reason"] = "highlights disabled"
        return rec
    stats = tile_stats(frames, rect)
    rec["stats"] = stats
    if stats["frames"] == 0:
        rec["reason"] = "no frames sampled"
        return rec
    if stats["clipped_frac"] < float(c["min_clipped_frac"]):
        rec["reason"] = (f"no hot spots: {stats['clipped_frac']:.4f} of the tile at luma >= {CLIP_LUMA}"
                         f" < {float(c['min_clipped_frac'])}")
        return rec
    if faces is None:
        faces = face_boxes(frames, rect)
    knee, warm = float(c["knee"]), float(c["warm"])
    if c.get("tile_ceiling"):            # a caller whose later grade is not a plain contrast (the long-form LUT)
        ceiling = round(float(c["tile_ceiling"]), 4)
    else:
        ceiling = round(tile_ceiling(float(c["ceiling"]), float(c["post_contrast"])), 4)
    lut = luts(knee, ceiling, warm)
    change = face_change(faces, lut)
    while abs(change) >= float(c["max_face_change"]) and knee + 0.02 <= float(c["knee_max"]):
        knee = round(knee + 0.02, 3)
        lut = luts(knee, ceiling, warm)
        change = face_change(faces, lut)
    rec.update({"knee": knee, "ceiling": ceiling, "final_ceiling": float(c["ceiling"]),
                "post_contrast": float(c["post_contrast"]), "warm": warm, "faces_measured": len(faces),
                "face_luma_change": round(change, 4), "filter": curves_filter(knee, ceiling, warm),
                "lut": lut, "reason": f"{stats['clipped_frac']:.4f} of the tile clipped: roll-off from {knee}"})
    if abs(change) >= float(c["max_face_change"]):
        rec["warning"] = f"face luma still changes {change:.3%} at knee_max {knee}"
    return rec


def public(rec: dict[str, Any]) -> dict[str, Any]:
    """The record without the numpy LUT (for manifests)."""
    return {k: v for k, v in rec.items() if k != "lut"}


def plan_tiles(source: Path | str, times: Sequence[float], rects: Sequence[Any], cfg: dict[str, Any] | None,
               frames: Sequence[np.ndarray] | None = None) -> list[dict[str, Any]]:
    """plan_tile for each rect on one shared set of sampled frames."""
    c = cfg_of(cfg)
    if not c["enabled"]:
        return [plan_tile([], r, c) for r in rects]
    if frames is None:
        frames = sample_frames(source, times)
    return [plan_tile(frames, r, c) for r in rects]
