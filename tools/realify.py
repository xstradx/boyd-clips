"""Make a generated thumbnail look like a real Zoom-stream still: soften the AI crispness, mute the polish,
add webcam grain and a little compression. Deterministic, applied after generation.
python realify.py <in.jpg> <out.jpg> <level 1|2|3>"""
import io, sys
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

LEVELS = {  # softness (downscale factor), grain sigma, chroma noise, jpeg quality, saturation
    1: (0.80, 4.0, 1.5, 70, 0.95),
    2: (0.62, 7.0, 2.5, 55, 0.92),
    3: (0.48, 11.0, 4.0, 40, 0.88),
}


def realify(im: Image.Image, level: int, seed: int = 1) -> Image.Image:
    soft, grain, chroma, q, sat = LEVELS[level]
    w, h = im.size
    im = im.convert("RGB")
    im = im.resize((int(w * soft), int(h * soft)), Image.BILINEAR).resize((w, h), Image.BICUBIC)  # webcam softness
    im = ImageEnhance.Color(im).enhance(sat)
    im = ImageEnhance.Contrast(im).enhance(0.96)
    a = np.asarray(im).astype(np.float32)
    rng = np.random.default_rng(seed)
    lum = rng.normal(0, grain, (h, w))[..., None]
    col = rng.normal(0, chroma, (h, w, 3))
    a = np.clip(a + lum + col, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "JPEG", quality=q)  # stream-like compression
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


if __name__ == "__main__":
    realify(Image.open(sys.argv[1]), int(sys.argv[3])).save(sys.argv[2], quality=95)
