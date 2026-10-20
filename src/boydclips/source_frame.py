"""Fit the complete available courtroom camera without removing edge people.

This preserves source pixels; it cannot identify a speaker, recover a face
absent from the source, or supply human visual approval.
"""
from dataclasses import dataclass
import math

import cv2
import numpy as np


@dataclass(frozen=True)
class AvailableTileFit:
    """One contain transform, shared by the picture and source-space overlays.

    The rounded fitted size and integer padding are part of the transform:
    using only the ideal scale can put an overlay a pixel away from the picture.
    """

    source_box: tuple[float, float, float, float]
    width: int
    height: int
    fitted_width: int
    fitted_height: int
    dx: int
    dy: int

    @property
    def matrix(self):
        x, y, bw, bh = self.source_box
        sx, sy = self.fitted_width / bw, self.fitted_height / bh
        return np.float32([[sx, 0, -x * sx], [0, sy, -y * sy]])

    def project_box(self, box, *, clip=False):
        """Project source x0/y0/x1/y1; optionally clip to visible source pixels."""
        x0, y0, x1, y1 = map(float, box)
        if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
            raise ValueError('non-finite source box')
        x, y, bw, bh = self.source_box
        if clip:
            x0, y0, x1, y1 = max(x, x0), max(y, y0), min(x + bw, x1), min(y + bh, y1)
        if x1 <= x0 or y1 <= y0:
            return None
        sx, sy = self.fitted_width / bw, self.fitted_height / bh
        return ((x0 - x) * sx + self.dx, (y0 - y) * sy + self.dy,
                (x1 - x) * sx + self.dx, (y1 - y) * sy + self.dy)


def available_tile_fit(box, width, height, source_size=None):
    """Describe the exact full-camera fit without decoding or changing pixels.

    ``box`` is source x/y/width/height; ``source_size`` is optional (width,height).
    """
    x, y, bw, bh = map(float, box)
    if not all(math.isfinite(v) for v in (x, y, bw, bh)) or bw <= 0 or bh <= 0 or x < 0 or y < 0:
        raise ValueError('invalid court tile')
    if (not math.isfinite(width) or not math.isfinite(height) or width < 1 or height < 1
            or int(width) != width or int(height) != height):
        raise ValueError('invalid court panel size')
    width, height = int(width), int(height)
    if source_size is not None:
        sw, sh = source_size
        if x + bw > sw + .01 or y + bh > sh + .01:
            raise ValueError('court tile leaves source frame')
    scale = min(width / bw, height / bh)
    fw, fh = max(1, round(bw * scale)), max(1, round(bh * scale))
    return AvailableTileFit((x, y, bw, bh), width, height, fw, fh, (width - fw) // 2, (height - fh) // 2)


def tile_box_to_source(box, crop, width, height):
    """Undo the tight-tile tracking frame before fitting the available camera."""
    x, y, bw, bh = map(float, crop)
    x0, y0, x1, y1 = map(float, box)
    if bw <= 0 or bh <= 0 or width <= 0 or height <= 0:
        raise ValueError('invalid tracked tile size')
    return (x + x0 * bw / width, y + y0 * bh / height,
            x + x1 * bw / width, y + y1 * bh / height)

def fit_available_tile(frame, box, width, height, background=(14,14,16)):
    fit = available_tile_fit(box, width, height, (frame.shape[1], frame.shape[0]))
    panel=np.full((fit.height,fit.width,3),background,np.uint8)
    picture=cv2.warpAffine(frame,fit.matrix,(fit.fitted_width,fit.fitted_height),
                           flags=cv2.INTER_LANCZOS4,borderMode=cv2.BORDER_REPLICATE)
    panel[fit.dy:fit.dy+fit.fitted_height,fit.dx:fit.dx+fit.fitted_width]=picture
    return panel
