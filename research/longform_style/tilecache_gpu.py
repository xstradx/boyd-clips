"""GPU builder for the long-form tile cache: same files, same names, same look as tilecache.py, built on the GPU.

tilecache.py spends ~150 ms per tile on the CPU in cv2.fastNlMeansDenoisingColored and, capped by RAM, ran 14,604
frames of the knife case (dxpgWApXbzs, 2026-10-12) at about 220 frames a minute with the CPU 25 % busy. Nathan
2026-10-12: switch whatever can go to the GPU. This keeps everything after the denoise exactly as tilecache.make_tile
(PIL Lanczos to 1920x1080, UnsharpMask(1.6, 80, 3), JPEG through tilecache._write) and replaces only the denoise with
the same algorithm on the GPU: OpenCV's fast non-local means on the 8-bit CIELAB image, template 5, search 13,
h = hColor = 3, patch distance = mean over the template of the channel-summed squared difference, weight
exp(-d / (h^2 * channels)), weights under 0.001 dropped, reflect-101 borders. OpenCV's fixed-point weight tables are
not reproduced bit for bit; tilecache_gpu.py --compare measures the result against the CPU tiles (SSIM).

Needs a Python with CUDA torch (miniconda's 3.13 on this PC; the pipeline's 3.14 has a CPU-only torch).

    python tilecache_gpu.py --src ... --offset ... --span A B [--span ...] --tile WHO X Y W H [--tile ...]
    python tilecache_gpu.py --compare --src ... --offset ... --tile WHO X Y W H --frames 100 2000 9000
"""
import argparse
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tilecache as tc  # noqa: E402  (cache_dir, complete, _write, sizes: one definition of the cache)

H_L = H_AB = 3.0
TEMPLATE, SEARCH = 5, 13
TH, SH_ = TEMPLATE // 2, SEARCH // 2
WEIGHT_THRESHOLD = 0.001


def nlm_lab(lab):
    """lab: (B, 3, H, W) float32 CUDA tensor of 8-bit CIELAB values -> denoised, same shape."""
    B, C, H, W = lab.shape
    p = SH_ + TH
    xp = F.pad(lab, (p, p, p, p), mode="reflect")                 # reflect-101, as cv2 BORDER_DEFAULT
    A = xp[:, :, SH_:SH_ + H + 2 * TH, SH_:SH_ + W + 2 * TH]
    acc = torch.zeros_like(lab)
    wsum = torch.zeros((B, 1, H, W), device=lab.device)
    inv = 1.0 / (H_L * H_L * C)                                    # h == hColor, so one weight serves every channel
    for dy in range(-SH_, SH_ + 1):
        for dx in range(-SH_, SH_ + 1):
            Bn = xp[:, :, SH_ + dy:SH_ + dy + H + 2 * TH, SH_ + dx:SH_ + dx + W + 2 * TH]
            d = ((A - Bn) ** 2).sum(1, keepdim=True)
            d = F.avg_pool2d(d, TEMPLATE, stride=1)                # mean over the template
            w = torch.exp(-d * inv)
            w = torch.where(w < WEIGHT_THRESHOLD, torch.zeros_like(w), w)
            acc += w * Bn[:, :, TH:TH + H, TH:TH + W]
            wsum += w
    return acc / wsum


def denoise_batch(smalls):
    """List of HxWx3 uint8 RGB crops (same size) -> list of denoised uint8 RGB crops."""
    lab = np.stack([cv2.cvtColor(s, cv2.COLOR_RGB2Lab) for s in smalls])
    t = torch.from_numpy(lab).cuda().permute(0, 3, 1, 2).float()
    out = nlm_lab(t).round().clamp(0, 255).byte().permute(0, 2, 3, 1).cpu().numpy()
    return [cv2.cvtColor(o, cv2.COLOR_Lab2RGB) for o in out]


def finish(small_dn, rect):
    """Everything after the denoise, exactly as tilecache.make_tile."""
    x, y, w, h = rect
    img = Image.fromarray(small_dn).resize((tc.W, tc.H), Image.LANCZOS, box=(0, 0, w, h))
    return img.filter(ImageFilter.UnsharpMask(1.6, 80, 3))


def crop(fr, rect):
    x, y, w, h = rect
    return np.ascontiguousarray(fr[int(y):int(y + h) + 1, int(x):int(x + w) + 1])


def frames(src, k0, n, hw_decode=True):
    """Yield (k, RGB frame) for source frames k0 .. k0+n-1 (one decoder for the whole span)."""
    hw = ["-hwaccel", "cuda"] if hw_decode else []
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", *hw, "-ss", f"{k0 / tc.FPS:.4f}", "-i", str(src),
                            "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    sz = tc.SW * tc.SH * 3
    try:
        for i in range(n):
            raw = dec.stdout.read(sz)
            if len(raw) < sz:
                return
            yield k0 + i, np.frombuffer(raw, np.uint8).reshape(tc.SH, tc.SW, 3)
    finally:
        dec.kill()


def build(src, offset, spans, tiles, batch=24, threads=10):
    dirs = {who: tc.cache_dir(src, who, rect) for who, rect in tiles.items()}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    ranges = [(int(round((s0 - offset) * tc.FPS)), int(round((s1 - offset) * tc.FPS))) for s0, s1 in spans]
    total = sum(b - a for a, b in ranges)
    done = made = 0
    t0 = time.time()
    pool = ThreadPoolExecutor(threads)
    pending = []

    def flush(buf):
        nonlocal made
        for who, rect in tiles.items():
            todo = [(k, fr) for k, fr in buf if not tc.complete(dirs[who] / f"{k:06d}.jpg")]
            if not todo:
                continue
            dn = denoise_batch([crop(fr, rect) for _, fr in todo])
            for (k, _), s in zip(todo, dn):
                pending.append(pool.submit(lambda s=s, k=k, who=who, rect=rect:
                                           tc._write(dirs[who] / f"{k:06d}.jpg", finish(s, rect))))
                made += 1
        while len(pending) > threads * 4:                      # bound the queue: RAM stays flat
            pending.pop(0).result()

    for a, b in ranges:
        todo_ks = [k for k in range(a, b) if not all(tc.complete(d / f"{k:06d}.jpg") for d in dirs.values())]
        if not todo_ks:
            done += b - a
            continue
        start = todo_ks[0]
        done += start - a
        buf = []
        for k, fr in frames(src, start, b - start):
            buf.append((k, fr.copy()))
            if len(buf) == batch:
                flush(buf)
                done += len(buf)
                buf = []
                print(f"\r{done}/{total} frames ({made} tiles written, {done / max(1e-6, time.time() - t0):.0f} f/s)",
                      end="", flush=True)
        if buf:
            flush(buf)
            done += len(buf)
    for f in pending:
        f.result()
    pool.shutdown()
    print(f"\n{done}/{total} frames ({made} tiles written) in {time.time() - t0:.0f} s")
    print("cache:", ", ".join(str(d) for d in dirs.values()))


def compare(src, tiles, ks):
    """SSIM (luma, 11x11 Gaussian) of the GPU tile vs the CPU make_tile, per frame and tile."""
    def ssim(a, b):
        a = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float64)
        b = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY).astype(np.float64)
        g = lambda z: cv2.GaussianBlur(z, (11, 11), 1.5)  # noqa: E731
        ma, mb = g(a), g(b)
        va, vb, cv = g(a * a) - ma * ma, g(b * b) - mb * mb, g(a * b) - ma * mb
        c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
        return float((((2 * ma * mb + c1) * (2 * cv + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))).mean())
    res = []
    for k in ks:
        fr = next(frames(src, k, 1, hw_decode=False))[1]
        for who, rect in tiles.items():
            cpu = np.asarray(tc.make_tile(fr, rect))
            gpu = np.asarray(finish(denoise_batch([crop(fr, rect)])[0], rect))
            res.append((k, who, ssim(cpu, gpu), float(np.abs(cpu.astype(int) - gpu.astype(int)).mean())))
            print(f"frame {k} {who}: SSIM {res[-1][2]:.4f}, mean abs diff {res[-1][3]:.2f}")
            Image.fromarray(np.hstack([cpu, gpu])).resize((1920, 540)).save(
                Path(__file__).resolve().parent / f"_gpu_compare_{who}_{k}.jpg", quality=90)
    print(f"min SSIM {min(r[2] for r in res):.4f}")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--offset", type=float, required=True)
    ap.add_argument("--span", nargs=2, type=float, action="append")
    ap.add_argument("--tile", nargs=5, action="append", required=True, metavar=("WHO", "X", "Y", "W", "H"))
    ap.add_argument("--workers", type=int, default=10, help="threads for resize/sharpen/JPEG (CPU side)")
    ap.add_argument("--block", type=int, default=24, help="frames per GPU batch")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--frames", nargs="*", type=int, default=[100, 2000, 6000])
    a = ap.parse_args()
    if not torch.cuda.is_available():
        sys.exit("tilecache_gpu: no CUDA torch in this Python")
    tiles = {t[0]: tuple(float(v) for v in t[1:]) for t in a.tile}
    if a.compare:
        compare(a.src, tiles, a.frames)
    else:
        build(a.src, a.offset, a.span, tiles, batch=a.block, threads=min(a.workers, 12))
