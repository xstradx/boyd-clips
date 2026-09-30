"""Tile cache for the long-form renderers: each source frame's camera tile is cleaned up and upscaled ONCE.

tile() in longform_full.py / longform_nurse_fast.py spends ~150 ms per tile per frame (non-local-means
denoise + Lanczos upscale to 1920x1080 + unsharp), and pays it again on every re-render after any change to
captions, overlays or the shot plan. This computes exactly the same image for every source frame of a span,
in parallel on all cores, and stores it as JPEG q95 on D:. The folder name carries the source file and the
tile rect, so a changed crop never reads stale frames.

Build (repo root):
  python research/longform_style/tilecache.py --src work/Of3WRJrWw0U/Of3WRJrWw0U_6925_6901.00-7873.00.mp4 \
      --offset 6901 --span 7540 7850 --tile boyd 650 183 587 330 --tile defendant 8 230 480 270

Renderer side (z == 1 only; a push-in frame falls back to the live path):
  import tilecache
  img = tilecache.get(SRC, OFFSET, who, TILE[who], s)      # PIL RGBA, or None when not cached

A tile is written to a temp file and renamed into place, so a killed worker never leaves a half-written JPEG under
the real name; a file without the JPEG end marker (FF D9) - one written before that rule - counts as not cached
(get() returns None and the renderer computes the frame live; the builder remakes it). Measured 2026-09-30:
boyd_66_192_544_306/012008.jpg of 3S7qk31dXdU_1 was 110,592 bytes with no end marker, cv2.imread decoded it with a
flat grey lower 60%, and the jumpsuit long-form showed that grey frame at 6:08.
"""
import argparse
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(r"D:\Boyd Clips\tilecache")
W, H, FPS = 1920, 1080, 30
SW, SH = 1280, 720


def cache_dir(src, who, rect):
    x, y, w, h = (int(v) for v in rect)
    return ROOT / Path(src).stem / f"{who}_{x}_{y}_{w}_{h}"


def make_tile(frame_rgb, rect):
    """Same pixels as tile(frame, who, 1.0) in the renderers (RGB array in, PIL RGB out)."""
    x, y, w, h = rect
    small = np.ascontiguousarray(frame_rgb[int(y):int(y + h) + 1, int(x):int(x + w) + 1])
    small = cv2.fastNlMeansDenoisingColored(small, None, 3, 3, 5, 13)
    img = Image.fromarray(small).resize((W, H), Image.LANCZOS, box=(0, 0, w, h))
    return img.filter(ImageFilter.UnsharpMask(1.6, 80, 3))


def complete(p) -> bool:
    """The file exists and ends with the JPEG end-of-image marker (a truncated write does not)."""
    try:
        with open(p, "rb") as fh:
            fh.seek(-2, os.SEEK_END)
            return fh.read(2) == b"\xff\xd9"
    except OSError:                                      # missing, or shorter than 2 bytes
        return False


def _write(p, img_rgb):
    """JPEG q95 through a temp file + rename: the real name only ever holds a whole file."""
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(np.asarray(img_rgb), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise RuntimeError(f"JPEG encode failed for {p}")
    tmp = Path(str(p) + f".{os.getpid()}.tmp")
    tmp.write_bytes(buf.tobytes())
    os.replace(tmp, p)


def _work(job):
    src, k0, k1, tiles = job
    cv2.setNumThreads(1)
    dirs = {who: cache_dir(src, who, rect) for who, rect in tiles.items()}
    todo = [k for k in range(k0, k1) if not all(complete(d / f"{k:06d}.jpg") for d in dirs.values())]
    if not todo:
        return k1 - k0, 0
    a = todo[0]
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{a / FPS:.4f}", "-i", str(src),
                            "-frames:v", str(k1 - a), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    made = 0
    for k in range(a, k1):
        raw = dec.stdout.read(SW * SH * 3)
        if len(raw) < SW * SH * 3:
            break
        fr = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        for who, rect in tiles.items():
            p = dirs[who] / f"{k:06d}.jpg"
            if not complete(p):
                _write(p, make_tile(fr, rect))
                made += 1
    dec.kill()
    return k1 - k0, made


def get(src, offset, who, rect, s):
    """The cached tile for source time s (nearest source frame), as PIL RGBA; None if it isn't cached."""
    k = int(round((s - offset) * FPS))
    p = cache_dir(src, who, rect) / f"{k:06d}.jpg"
    try:
        buf = np.fromfile(str(p), np.uint8)
    except OSError:
        return None
    if buf.size < 4 or buf[-2] != 0xFF or buf[-1] != 0xD9:     # missing or truncated: the live path makes it
        return None
    a = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if a is None:
        return None
    return Image.fromarray(cv2.cvtColor(a, cv2.COLOR_BGR2RGB)).convert("RGBA")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--offset", type=float, required=True)
    ap.add_argument("--span", nargs=2, type=float, required=True)
    ap.add_argument("--tile", nargs=5, action="append", required=True, metavar=("WHO", "X", "Y", "W", "H"))
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--block", type=int, default=150, help="frames per job")
    a = ap.parse_args()
    tiles = {t[0]: tuple(float(v) for v in t[1:]) for t in a.tile}
    for who, rect in tiles.items():
        cache_dir(a.src, who, rect).mkdir(parents=True, exist_ok=True)
    k0, k1 = int(round((a.span[0] - a.offset) * FPS)), int(round((a.span[1] - a.offset) * FPS))
    jobs = [(a.src, k, min(k1, k + a.block), tiles) for k in range(k0, k1, a.block)]
    done = made = 0
    with ProcessPoolExecutor(a.workers) as ex:
        for n, m in ex.map(_work, jobs):
            done += n
            made += m
            print(f"\r{done}/{k1 - k0} frames ({made} tiles written)", end="", flush=True)
    print("\ncache:", ", ".join(str(cache_dir(a.src, w, r)) for w, r in tiles.items()))
