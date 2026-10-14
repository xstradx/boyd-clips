"""Zoom name-label detection and hiding (src/boydclips/zoom_label.py;
Nathan 2026-10-05, "A: tame the hot spots")."""
from __future__ import annotations

import shutil
import subprocess

import cv2
import numpy as np
import pytest

from boydclips import render, zoom_label as zl
from boydclips.render import Segment

FW, FH = 1280, 720
TILE = (6, 186, 628, 348)                      # x, y, w, h as short_tiles reports it
LABEL = (6, 510, 98, 24)                       # Zoom's box at the tile's bottom-left


def _scene(k: int, rng) -> np.ndarray:
    """A moving textured picture inside the tile (so only the label is persistent)."""
    f = np.zeros((FH, FW, 3), np.uint8)
    x, y, w, h = TILE
    base = rng.integers(60, 200, (h // 8 + 1, w // 8 + 1, 3)).astype(np.uint8)
    f[y:y + h, x:x + w] = cv2.resize(base, (w, h), interpolation=cv2.INTER_LINEAR)
    cv2.circle(f, (x + 100 + 20 * k, y + 120), 40, (230, 200, 180), -1)   # something moving
    return f


def _with_label(f: np.ndarray, text: str = "187TH DC") -> np.ndarray:
    x, y, w, h = LABEL
    f = f.copy()
    f[y:y + h, x:x + w] = (f[y:y + h, x:x + w].astype(np.float32) * 0.35).astype(np.uint8)
    cv2.putText(f, text, (x + 4, y + h - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return f


def _frames(label: bool, n: int = 12) -> list[np.ndarray]:
    rng = np.random.default_rng(1)
    return [_with_label(_scene(k, rng)) if label else _scene(k, rng) for k in range(n)]


def test_detects_label_box_inside_tile():
    rec = zl.detect_tile(_frames(True), "crop=628:348:6:186")
    assert rec["found"], rec
    bx, by, bw, bh = rec["box"]
    lx, ly, lw, lh = LABEL
    tx, ty, tw, th = TILE
    assert bx <= lx + 2 and by <= ly + 6 and by + bh >= ty + th - 2   # covers the box down to the tile edge
    assert bx + bw >= lx + 70                                          # the whole name, not its first letters
    assert bx + bw <= lx + lw + 24                                     # not far past the box
    assert bx >= tx and by + bh <= ty + th                             # clipped to the tile
    assert bx % 2 == 0 and by % 2 == 0 and bw % 2 == 0 and bh % 2 == 0   # yuv420-safe


def test_no_label_no_hide():
    recs = zl.detect(_frames(False), ["crop=628:348:6:186"])
    assert not recs[0]["found"] and not recs[0]["hide"] and recs[0]["reason"]
    assert zl.boxes_of(recs) == []
    wins = [("crop=390:348:14:186", "crop=390:348:841:186")]
    assert zl.wrap_windows(wins, []) == wins                           # no filter at all


def test_switch_off_hides_nothing():
    recs = zl.detect(_frames(True), ["crop=628:348:6:186"], enabled=False)
    assert recs[0]["hide"] is False and zl.boxes_of(recs) == []


def test_too_few_frames_is_not_a_guess():
    assert not zl.detect_tile(_frames(True)[:2], TILE)["found"]


def test_face_guard():
    assert zl.touches_face((6, 508, 100, 26), [(20, 470, 60, 60)])     # face just above the label
    assert not zl.touches_face((6, 508, 100, 26), [(300, 200, 80, 80)])


def test_wrap_window_forms():
    boxes = [[6, 508, 100, 26]]
    plain = zl.wrap_window("crop=390:348:14:186", boxes, "u")
    assert plain.startswith("split=2[us0][us1];[us1]crop=100:26:6:482,vflip,boxblur=2:1[up0];")
    assert plain.endswith("[us0][up0]overlay=6:508,crop=390:348:14:186")
    blur = zl.wrap_window("blurfill=480:348:60:20|crop=420:348:646:186|crop=628:348:646:186", boxes, "u")
    head, valid, tile = blur.split("|")
    assert head == "blurfill=480:348:60:20" and valid.endswith(",crop=420:348:646:186")
    assert tile.endswith(",crop=628:348:646:186") and "[uvs0]" in valid and "[uts0]" in tile


def test_hide_rgb_and_mapped_remove_white():
    f = _frames(True)[0]
    x, y, w, h = zl.detect_tile(_frames(True), TILE)["box"]
    out = zl.hide_rgb(f, [[x, y, w, h]])
    assert int(out[y:y + h, x:x + w].min(axis=2).max()) < 230          # no white letter left
    # the same on a 3x-scaled crop of the tile (long-form tiles)
    crop = (6, 300, 300, 234)
    small = f[300:534, 6:306]
    big = cv2.resize(small, (900, 702), interpolation=cv2.INTER_LINEAR)
    got = zl.hide_mapped(big, [[x, y, w, h]], crop)
    yy0 = int((y - 300) * 3)
    assert int(got[yy0 + 6:702, 0:200].min(axis=2).max()) < 230
    assert zl.hide_mapped(big, [[900, 100, 20, 20]], crop) is big       # box outside the crop: untouched


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_ffmpeg_graph_through_duo_punch_filter(tmp_path):
    """The wrapped windows run through the real render.duo_punch_filter and
    ffmpeg, for a plain crop, an eased pan and a blur-fill window, and the
    label pixels come out without white text."""
    frames = _frames(True, 12)
    src = tmp_path / "src.mp4"
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{FW}x{FH}", "-r", "6", "-i", "-", "-f", "lavfi", "-i",
                            "anullsrc=r=48000:cl=stereo", "-shortest", "-c:v", "libx264", "-crf", "12",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)], stdin=subprocess.PIPE)
    enc.communicate(b"".join(f.tobytes() for f in frames))
    labels = zl.detect(frames, ["crop=628:348:6:186"])
    boxes = zl.boxes_of(labels)
    assert boxes
    windows = [("crop=628:348:6:186", "crop=628:348:6:186"),
               ("crop=w=390:h=348:x='14+(30)*clip((t-0.300)/0.800,0,1)':y='186'",
                "blurfill=480:348:60:20|crop=420:348:6:186|crop=628:348:6:186")]
    segs = [Segment(0.0, 0.9), Segment(0.9, 1.8)]
    chain = render.duo_punch_filter(segs, 0.0, zl.wrap_windows(windows, boxes), 540, 960)
    out = tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-filter_complex", chain,
                    "-map", "[vv]", "-map", "[ac]", "-c:v", "libx264", "-crf", "12", str(out)], check=True)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", "0.3", "-i", str(out), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    img = np.frombuffer(raw, np.uint8).reshape(960, 540, 3)
    # top tile = the whole tile scaled 628x348 -> 540x480: the label sits at its bottom-left
    sx, sy = 540 / 628, 480 / 348
    lx0, ly0 = int((LABEL[0] - 6) * sx), int((LABEL[1] - 186) * sy)
    region = img[ly0 + 4:480 - 2, lx0 + 4:lx0 + int(80 * sx)]
    assert int(region.min(axis=2).max()) < 225, "white label text survived the hide"
