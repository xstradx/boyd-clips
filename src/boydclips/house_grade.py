"""The Short's colour grade for the house long-form (tools/house_longform.py grade()).

Nathan, 2026-10-12, after the Henson pilot: "i need you to make the lighting better in the long forms like you do
with the short videos". The Short grades each camera tile on its own (the measured highlight roll-off,
src/boydclips/highlights.py) and then runs ONE common grade on the assembled picture: render.short_grade_filter(),
today `eq=contrast=1.08:saturation=1.50` (the short floor without its brightness term). The house renderer works on
RGB frames in numpy, so this module reproduces that ffmpeg `eq` exactly as an affine RGB transform:

  RGB -> Y'CbCr (BT.709, limited range, as the source is coded)
  Y'     -> floor(Y' * ci / 4096) + bi     vf_eq's 8-bit path (gamma 1): ci = int(contrast * 4096),
                                           bi = int(int(100 * brightness + 100) * 511 / 200) - 128 - ci // 32
  Cb, Cr -> si / 4096 * (C - 128) + 128    si = int(saturation * 4096), pivoted on neutral grey
  Y'CbCr -> RGB, clipped

One deliberate difference: vf_eq runs the chroma planes through the luma formula with contrast=saturation, which
also shifts Cb and Cr down by about 1.25 codes (a 2-3 level green cast on white walls). Nathan's target is
"balanced whites", so the chroma gain here pivots on neutral and greys stay grey. Measured against ffmpeg's eq on a
real Henson frame in D:/Boyd Clips/thumbfirst/longform_upgrade/v1/lighting/grade_check.json.

The previous long-form look (NAT_LUT + 5% saturation, Nathan 2026-09-30 "higher quality natural colors") stays one
config switch away: output.longform.picture.grade: natural.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

KR, KB = 0.2126, 0.0722          # BT.709
KG = 1.0 - KR - KB


def _rgb_to_ycc() -> tuple[np.ndarray, np.ndarray]:
    """(3x3, 3) so that ycc = M @ rgb + o, rgb in 0..255 full range, ycc in limited-range code values."""
    m = np.array([[KR, KG, KB],
                  [-KR / (2 * (1 - KB)), -KG / (2 * (1 - KB)), 0.5],
                  [0.5, -KG / (2 * (1 - KR)), -KB / (2 * (1 - KR))]], dtype=np.float64)
    scale = np.array([219.0, 224.0, 224.0])[:, None] / 255.0
    return m * scale, np.array([16.0, 128.0, 128.0])


def eq_of(grade: str | None) -> dict[str, float]:
    """contrast / saturation / brightness of an `eq=` string (missing terms are neutral)."""
    out = {"contrast": 1.0, "saturation": 1.0, "brightness": 0.0}
    for k in out:
        m = re.search(rf"{k}=(-?[0-9.]+)", grade or "")
        if m:
            out[k] = float(m.group(1))
    return out


def affine(contrast: float = 1.0, saturation: float = 1.0, brightness: float = 0.0) -> np.ndarray:
    """3x4 float32 matrix for cv2.transform: rgb' = A @ [r, g, b, 1] (0..255 RGB in and out, before clipping)."""
    m, o = _rgb_to_ycc()
    ci, si = int(contrast * 4096), int(saturation * 4096)
    bi = (int(100.0 * brightness + 100.0) * 511) // 200 - 128 - ci // 32
    ly, ladd = ci / 4096.0, bi - 0.5                  # luma: Y * ci/4096 + bi - 0.5 (the mean of floor())
    if contrast == 1.0 and brightness == 0.0:         # vf_eq skips the luma plane entirely then
        ly, ladd = 1.0, 0.0
    d = np.diag([ly, si / 4096.0, si / 4096.0])
    add = np.array([ladd, 128.0 - si / 4096.0 * 128.0, 128.0 - si / 4096.0 * 128.0])   # chroma: gain about 128
    mi = np.linalg.inv(m)
    lin = mi @ d @ m                                  # rgb' = mi @ (d @ (m @ rgb + o) + add - o)
    off = mi @ (d @ o + add - o)
    return np.hstack([lin, off[:, None]]).astype(np.float32)


def short_common_grade(short_cfg: dict[str, Any] | None) -> str:
    """The Short's live common grade string (render.short_grade_filter), so the long-form follows the Short."""
    from . import render
    return render.short_grade_filter(short_cfg or {})


def apply(rgb: np.ndarray, mat: np.ndarray) -> np.ndarray:
    """Apply the grade with OpenCV's saturated uint8 transform.

    The float32 path allocated three full-frame arrays for every frame. The
    uint8 kernel avoids those copies. Subtract half a code to match the old
    truncation rather than rounding upward; fixed-point rounding differs by
    at most one code value from the float32 reference.
    """
    import cv2
    adjusted = mat.copy()
    adjusted[:, 3] -= 0.5
    return cv2.transform(rgb, adjusted)
