import sys, subprocess, numpy as np
src = sys.argv[1]; W, H = 96, 54
d = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
f = np.frombuffer(d, np.uint8).reshape(-1, H, W).astype(np.float32)
m = f.mean((1, 2)); diff = np.abs(np.diff(f, axis=0)).mean((1, 2))
dark = [i for i, v in enumerate(m) if v < 12]
runs = []
for i in dark:
    if runs and i == runs[-1][1] + 1: runs[-1][1] = i
    else: runs.append([i, i])
print("frames", len(m), "near-black (<12/255) runs (s):", [(round(a / 30, 2), round((b + 1) / 30, 2), b - a + 1) for a, b in runs])
big = np.argsort(diff)[::-1][:8]
print("largest frame-to-frame jumps (t, mean abs diff):", sorted((round((i + 1) / 30, 2), round(float(diff[i]), 1)) for i in big))
