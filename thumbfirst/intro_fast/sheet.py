import sys, subprocess
from PIL import Image, ImageDraw, ImageFont
src, ss, t, out = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
fps = float(sys.argv[5]) if len(sys.argv) > 5 else 8
W, H = 320, 180
data = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(ss), "-t", t, "-i", src, "-vf", f"fps={fps},scale={W}:{H}",
                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
n = len(data) // (W * H * 3)
f = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 18)
cols = 8; rows = (n + cols - 1) // cols
sh = Image.new("RGB", (W * cols, H * rows))
for k in range(n):
    im = Image.frombytes("RGB", (W, H), data[k * W * H * 3:(k + 1) * W * H * 3])
    d = ImageDraw.Draw(im); d.rectangle((0, 0, 70, 22), fill=(0, 0, 0)); d.text((4, 2), f"{ss + k / fps:.3f}", font=f, fill=(255, 230, 0))
    sh.paste(im, ((k % cols) * W, (k // cols) * H))
sh.save(out, quality=85); print(out, n)
