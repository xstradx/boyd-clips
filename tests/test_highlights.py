"""Measured per-camera highlight roll-off (src/boydclips/highlights.py) and its
wiring into render.camera_grade_filter (Nathan 2026-10-05, "A: tame the hot spots")."""
from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest

from boydclips import highlights as hl
from boydclips import render

CFG = {"enabled": True, "knee": 0.68, "ceiling": 0.94, "warm": 0.008, "min_clipped_frac": 0.003,
       "max_face_change": 0.015, "knee_max": 0.86, "samples": 12}


def _frames(hot: bool, n: int = 6, seed: int = 0) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        f = rng.integers(40, 170, (120, 200, 3), dtype=np.uint8)       # midtones only
        if hot:
            f[:30, :80] = 255                                             # a blown ceiling light
        out.append(f)
    return out


def test_roll_off_shape():
    x = np.linspace(0, 1, 1001)
    y = hl.roll_off(x, 0.68, 0.94)
    assert np.allclose(y[x <= 0.68], x[x <= 0.68])                      # nothing below the knee moves
    assert abs(float(y[-1]) - 0.94) < 1e-6                                # full white lands on the ceiling
    assert np.all(np.diff(y) > 0)                                         # monotonic: no tone reversal
    i = np.searchsorted(x, 0.68)
    slope_after = (y[i + 2] - y[i + 1]) / (x[i + 2] - x[i + 1])
    assert abs(slope_after - 1.0) < 0.02                                  # soft knee: slope 1 at the knee


def test_luts_warm_bias_only_above_knee():
    lut = hl.luts(0.68, 0.94, 0.008)
    assert (lut[:, :170] == np.arange(170)).all()                        # 170/255 = 0.667 < knee
    assert lut[0, 255] > lut[1, 255] > lut[2, 255]                        # recovered whites a touch warm
    assert lut[1, 255] == round(0.94 * 255)


def test_no_hot_spots_gives_no_filter():
    rec = hl.plan_tile(_frames(hot=False), (0, 0, 200, 120), CFG, faces=[])
    assert rec["filter"] == "" and "no hot spots" in rec["reason"]


def test_hot_tile_gets_curves_and_disabled_gives_none():
    rec = hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), CFG, faces=[])
    assert rec["filter"].startswith("curves=r='") and rec["stats"]["clipped_frac"] > 0.05
    off = hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), {**CFG, "enabled": False}, faces=[])
    assert off["filter"] == ""
    assert hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), None)["filter"] == ""


def test_face_guard_raises_the_knee():
    face = np.full((20, 20, 3), 235, np.uint8)                            # a very bright face (0.92)
    rec = hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), CFG, faces=[(0, face)])
    assert rec["knee"] > 0.68
    # either the faces now change < 1.5%, or the knee hit knee_max and says so
    assert abs(rec["face_luma_change"]) < 0.015 or "warning" in rec
    mid = np.full((20, 20, 3), 215, np.uint8)                             # 0.84: reachable below knee_max
    rec2 = hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), CFG, faces=[(0, mid)])
    assert rec2["knee"] > 0.68 and abs(rec2["face_luma_change"]) < 0.015 and "warning" not in rec2


def test_post_contrast_precompensates_ceiling():
    assert abs(hl.contrast_of("eq=contrast=1.08:saturation=1.50") - 1.08) < 1e-9
    assert hl.contrast_of("") == 1.0
    c = hl.tile_ceiling(0.94, 1.08)
    assert abs(0.5 + (c - 0.5) * 1.08 - 0.94) < 1e-9
    rec = hl.plan_tile(_frames(hot=True), (0, 0, 200, 120), {**CFG, "post_contrast": 1.08}, faces=[])
    assert rec["ceiling"] < 0.94 and rec["final_ceiling"] == 0.94


def test_sample_times_inside_spans():
    ts = hl.sample_times([(10, 20), (100, 110)], 6)
    assert len(ts) == 6 and all(10 < t < 20 or 100 < t < 110 for t in ts)
    assert hl.sample_times([], 4) == []


def test_parse_rect():
    assert hl.parse_rect("crop=628:348:6:186") == (6, 186, 628, 348)
    assert hl.parse_rect([1, 2, 3, 4]) == (1, 2, 3, 4)


def test_camera_grade_filter_measured_replaces_fixed_curve():
    color = {"defendant": {"curve": "0/0 1/0.82", "eq": "eq=gamma=1.0"}, "boyd": {"curve": None},
             "highlights": {"enabled": True}}
    fixed = render.camera_grade_filter({**color, "highlights": {"enabled": False}}, "defendant")
    assert "1/0.82" in fixed                                              # still reachable with highlights off
    assert "1/0.82" in render.camera_grade_filter(color, "defendant")     # no measurement: old behaviour
    m = "curves=all='0/0 1/0.9'"
    got = render.camera_grade_filter(color, "defendant", m)
    assert got == "curves=all='0/0 1/0.9',eq=gamma=1.0"                 # replaced, never stacked
    assert render.camera_grade_filter(color, "defendant", "") == "eq=gamma=1.0"   # no hot spots: no curve
    assert render.camera_grade_filter(color, "boyd", m) == m              # role with no fixed stage
    assert render.camera_grade_filter(color, "boyd", "") == ""


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_ffmpeg_curves_follow_the_lut():
    """The real ffmpeg `curves` built from the points matches the numpy LUT
    (the long-form uses the LUT, the Short the filter)."""
    ramp = np.tile(np.arange(256, dtype=np.uint8), (8, 1))
    img = np.repeat(ramp[:, :, None], 3, axis=2)
    filt = hl.curves_filter(0.68, 0.9074, 0.008)
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "256x8",
                          "-i", "-", "-vf", filt, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         input=img.tobytes(), capture_output=True, check=True).stdout
    got = np.frombuffer(out, np.uint8).reshape(8, 256, 3)[4]
    want = hl.luts(0.68, 0.9074, 0.008).T
    assert int(np.abs(got.astype(int) - want.astype(int)).max()) <= 2
    assert int(got.max()) < 245
