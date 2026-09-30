"""Find one UI element in a window capture by multi-scale template matching.

Used by tools/studio_upload.ps1 to locate YouTube Studio's "Select files"
button in a capture taken at click time. Prints one JSON line:

    {"found": true, "x": 812, "y": 604, "w": 190, "h": 62, "score": 0.97,
     "scale": 1.0, "second": 0.41, "reason": ""}

x/y are the centre of the match in the capture's own pixels. found is false
when the best score is under --min-score, or when a second, separate match
also clears it (ambiguous - the caller must not click a guess).

    python tools/studio_locate.py CAPTURE.png TEMPLATE.png [--min-score 0.9]
        [--mark OUT.png]
"""
from __future__ import annotations

import argparse
import json
import sys

import cv2
import numpy as np


def _gray(path: str) -> np.ndarray:
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise SystemExit(json.dumps({"found": False, "reason": f"cannot read {path}"}))
    return img


def _best(img: np.ndarray, tpl: np.ndarray, scales) -> tuple[float, float, tuple[int, int], tuple[int, int]]:
    """Best (score, scale, top-left, template size) over the given scales."""
    best = (-1.0, 1.0, (0, 0), tpl.shape[::-1])
    for s in scales:
        w = int(round(tpl.shape[1] * s))
        h = int(round(tpl.shape[0] * s))
        if w < 12 or h < 8 or w > img.shape[1] or h > img.shape[0]:
            continue
        t = cv2.resize(tpl, (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        res = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mx > best[0]:
            best = (float(mx), float(s), loc, (w, h))
    return best


def locate(capture: str, template: str, min_score: float = 0.90) -> dict:
    img = _gray(capture)
    tpl = _gray(template)

    # Coarse pass at half resolution over a wide scale range (browser zoom and
    # display scaling both change the button's pixel size), then refine.
    half = cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2), interpolation=cv2.INTER_AREA)
    half_tpl = cv2.resize(tpl, (max(1, tpl.shape[1] // 2), max(1, tpl.shape[0] // 2)), interpolation=cv2.INTER_AREA)
    coarse = _best(half, half_tpl, np.arange(0.50, 2.01, 0.05))
    fine = _best(img, tpl, np.arange(coarse[1] - 0.06, coarse[1] + 0.061, 0.01))
    score, scale, (lx, ly), (w, h) = fine

    # Uniqueness: blank the winner and look again at the same scale.
    t = cv2.resize(tpl, (w, h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    res = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
    x0, y0 = max(0, lx - w), max(0, ly - h)
    res[y0:ly + h, x0:lx + w] = -1.0
    second = float(res.max())

    out = {
        "found": False,
        "x": int(lx + w // 2),
        "y": int(ly + h // 2),
        "left": int(lx),
        "top": int(ly),
        "w": int(w),
        "h": int(h),
        "score": round(score, 4),
        "scale": round(scale, 3),
        "second": round(second, 4),
        "capture_w": int(img.shape[1]),
        "capture_h": int(img.shape[0]),
        "reason": "",
    }
    if score < min_score:
        out["reason"] = f"best score {score:.3f} < {min_score}"
    elif second >= min_score:
        out["reason"] = f"ambiguous: a second match scores {second:.3f}"
    else:
        out["found"] = True
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("capture")
    ap.add_argument("template")
    # 0.90: true matches measured 0.978-1.0 (browser scale 0.8-1.75x); the closest
    # false match measured 0.756 (a white pill-shaped toast), 2026-09-29.
    ap.add_argument("--min-score", type=float, default=0.90)
    ap.add_argument("--mark", help="write a copy of the capture with the match boxed")
    a = ap.parse_args()
    out = locate(a.capture, a.template, a.min_score)
    if a.mark:
        img = cv2.imread(a.capture)
        colour = (0, 200, 0) if out["found"] else (0, 0, 255)
        cv2.rectangle(img, (out["left"], out["top"]), (out["left"] + out["w"], out["top"] + out["h"]), colour, 3)
        cv2.drawMarker(img, (out["x"], out["y"]), colour, cv2.MARKER_CROSS, 24, 2)
        cv2.imwrite(a.mark, img)
    print(json.dumps(out))
    return 0 if out["found"] else 2


if __name__ == "__main__":
    sys.exit(main())
