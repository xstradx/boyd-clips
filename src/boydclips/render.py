"""Stage 3 — download only what gets published, then cut it.

Video enters the pipeline here and nowhere else. By this point exactly one case
has been selected, so we fetch that case's minutes rather than the docket's
hours, using yt-dlp's --download-sections by STREAM COPY with a margin (no
re-encode); the file's sidecar records the source time of its first decoded
frame, and the render trims frame-accurately from there (download_section).
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .censor import censor, unbleep
from .transcribe import Word, loop_unit


def ffmpeg_fonts_dir(fonts_dir: Path | str, work_dir: Path | str) -> str:
    """The fontsdir value for an `ass=` filter run with cwd=work_dir, to put inside '...'.
    Relative when both are on one drive; otherwise the absolute path with the drive colon
    escaped for the filter parser ("C\\:/Users/..."), because os.path.relpath raises across
    drives (2026-10-07: a review folder or temp dir on D: broke every Short render)."""
    try:
        return os.path.relpath(fonts_dir, work_dir).replace("\\", "/")
    except ValueError:
        return str(Path(fonts_dir).resolve()).replace("\\", "/").replace(":", "\\:")


def disk_preflight(paths: Sequence[Path | str], min_free_gb: float) -> dict[str, float]:
    """Free GB on the drive of every path; raises RuntimeError naming the drive when one has less
    than `min_free_gb` (2026-10-07: C: fell to ~100 MB in the middle of a Short render). Run it
    before the render so a full disk fails early with a clear message instead of a broken file."""
    import shutil
    free: dict[str, float] = {}
    for raw in paths:
        p = Path(raw)
        while not p.exists() and p.parent != p:
            p = p.parent
        drive = (p.drive or p.anchor or str(p)).upper()
        if drive in free:
            continue
        free[drive] = round(shutil.disk_usage(p).free / 1e9, 2)
        if free[drive] < float(min_free_gb):
            raise RuntimeError(f"not enough disk on {drive} for the render: {free[drive]:.2f} GB free, "
                               f"{float(min_free_gb):.1f} GB needed (output and temp: {', '.join(map(str, paths))}); "
                               f"free space or point TEMP/TMP at another drive")
    return free


log = logging.getLogger("boydclips.render")

# Generous margin around the requested case so head/tail padding and any
# keyframe slop have material to work with.
SECTION_MARGIN_S = 20.0

# Where the stacked pair sits on the 1920px canvas, and how much clear space
# the captions need beneath it.
STACK_TOP_Y = 120
CAPTION_BAND_MIN = 180

# Clearance under a bottom-anchored tile stack. The captions no longer live in
# the band below the stack — the platform safe zone puts them over the picture —
# so this is breathing room, not a caption band.
STACK_BOTTOM_MARGIN = 100

# Minimum content aspect for tile stacking.
#
# Each half of a 2-up becomes 1080 wide, so a tile is 1080/(aspect/2) tall and
# the stacked pair is twice that. For the pair plus STACK_TOP_Y plus a caption
# band to fit inside 1920, the aspect has to clear ~2.6 — at 2.2 the stack is
# 2084px and the lower participant is pushed off-frame while the captions land
# on top of them. Derived rather than guessed, so the two stay in sync.
SPLIT_STACK_MIN_ASPECT = 2.0 * 1080 / ((1920 - STACK_TOP_Y - CAPTION_BAND_MIN) / 2.0)


def choose_vertical_layout(
    source: Path, crop: str | None, cfg: dict[str, Any]
) -> tuple[str, int]:
    """Pick a framing mode and the caption margin that suits it.

    Returns (mode, caption_margin_v). The margin differs per mode because the
    captions must land in empty space, and where that space is depends on how
    the frame was assembled.

    Honours an explicit `vertical_mode`. Deciding the margin from a layout the
    renderer was never going to use burns captions at the wrong height — and
    silently, since the frame still renders.
    """
    default_margin = cfg.get("captions", {}).get("margin_v", 420)
    configured = cfg.get("vertical_mode", "auto")
    if configured != "auto":
        if configured == "split_stack":
            return configured, _stack_margin(_aspect_of(source, crop) or 2.7)
        return configured, default_margin

    aspect = _aspect_of(source, crop)
    if aspect is None:
        return "blur_pad", default_margin

    if aspect >= SPLIT_STACK_MIN_ASPECT:
        return "split_stack", _stack_margin(aspect)

    return "blur_pad", default_margin


def _aspect_of(source: Path, crop: str | None) -> float | None:
    if crop:
        cw, ch = (int(v) for v in crop.split("=")[1].split(":")[:2])
    else:
        cw, ch = probe_dimensions(source)
    return (cw / float(ch)) if ch else None


def _stack_margin(aspect: float) -> int:
    tile_h = int(round(1080 / (aspect / 2)))
    stack_bottom = STACK_TOP_Y + 2 * tile_h
    return max(CAPTION_BAND_MIN // 2, 1920 - stack_bottom - 40)


@dataclass
class Segment:
    start_s: float   # absolute, in source-video time
    end_s: float

    @property
    def duration(self) -> float:
        return self.end_s - self.start_s


# "court is calling" as the auto-captions spell it. The possessive forms are
# the same words run together by the captioner.
COURT_CALL_PHRASES: tuple[tuple[str, ...], ...] = (
    ("court", "is", "calling"),
    ("court's", "calling"),
    ("courts", "calling"),
)


def court_call_search(
    words: Sequence[Word],
    segments: list[Segment],
    max_wait_s: float = 90.0,
    lead_s: float = 0.08,
    not_after_s: float | None = None,
) -> dict[str, Any]:
    """Find where Boyd calls the case, and say how the search was bounded.

    SPEC §4: the sting, then "start at 'court is calling'". The search runs
    from the first kept second to the EARLIEST of:

      - `max_wait_s` after it (config court_call_max_wait_s);
      - the end of the FIRST piece, because the call opens the first sitting
        (a "court is calling" in a later sitting is the recall, and entering
        there would throw the whole first sitting away);
      - `not_after_s`, the start of the defendant's exchange (money moment /
        hook / first Short beat), because the body must never open after the
        exchange it exists to show.

    The 90 s window this replaced found the call on 216 of 967 stored cases
    (22.3%); IDGfe1rPUQo:8024 calls its case at +402 s. Measured 2026-09-28
    over the same 967 cases: 90 s 22.3%, 180 s 23.8%, 300 s 24.9%, 600 s
    25.4%, whole case 26.0%. Most of the gap is not the window: roughly three
    cases in four never say the phrase inside their window at all (resets,
    quick matters), which is why a miss is RECORDED, not guessed around.
    """
    rec: dict[str, Any] = {"found": False, "call_s": None, "start_s": None,
                           "searched_from_s": None, "searched_to_s": None,
                           "bound": None, "reason": None}
    if not segments:
        rec["reason"] = "no pieces"
        return rec
    ordered = sorted(segments, key=lambda s: s.start_s)
    first = ordered[0].start_s
    bounds = {"max_wait": first + max(0.0, float(max_wait_s)),
              "first_sitting_end": ordered[0].end_s}
    if not_after_s is not None:
        bounds["exchange_start"] = float(not_after_s)
    bound, deadline = min(bounds.items(), key=lambda kv: kv[1])
    rec.update(searched_from_s=round(first, 3), searched_to_s=round(deadline, 3), bound=bound)
    if deadline <= first:
        rec["reason"] = f"no room to search ({bound} is at or before the first kept second)"
        return rec

    def token(word: str) -> str:
        return re.sub(r"[^a-z0-9']+", "", str(word).lower())

    opening = [w for w in words if first <= float(w.t) <= deadline]
    toks = [token(w.w) for w in opening]
    for i in range(len(opening)):
        for phrase in COURT_CALL_PHRASES:
            n = len(phrase)
            if tuple(toks[i:i + n]) != phrase:
                continue
            if float(opening[i + n - 1].t) - float(opening[i].t) > 2.5:
                continue
            t = float(opening[i].t)
            if not (ordered[0].start_s <= t < ordered[0].end_s):
                continue
            rec.update(found=True, call_s=round(t, 3),
                       start_s=round(max(first, t - max(0.0, float(lead_s))), 3),
                       reason=f"'{' '.join(phrase)}' {t - first:.1f}s into the body")
            return rec
    rec["reason"] = (f"no 'court is calling' between {first:.1f}s and {deadline:.1f}s "
                     f"(bounded by {bound}); original start kept")
    return rec


def align_body_to_court_call(
    words: Sequence[Word],
    segments: list[Segment],
    max_wait_s: float = 90.0,
    lead_s: float = 0.08,
    not_after_s: float | None = None,
) -> tuple[list[Segment], float | None]:
    """Start a Boyd long-form body at the first "court is calling" line.

    The sting already supplies the opening. Keeping the Zoom room before Boyd
    calls the case leaves a long, silent second opening after the branded
    intro. Only align when the phrase occurs inside the bounded search (see
    court_call_search) and inside the first kept piece; otherwise the
    editor's original start is preserved unchanged.
    """
    rec = court_call_search(words, segments, max_wait_s, lead_s, not_after_s)
    if not rec["found"]:
        return segments, None
    call_s = float(rec["start_s"])
    aligned: list[Segment] = []
    for seg in segments:
        if seg.end_s <= call_s:
            continue
        aligned.append(Segment(max(seg.start_s, call_s), seg.end_s))
    return aligned, call_s


def _run(cmd: Sequence[str], cwd: Path | None = None, timeout: int = 3600) -> None:
    # Detailed eased camera tracks can exceed Windows' command-line ceiling.
    # FFmpeg reads the identical graph from a file; no cut or motion is removed.
    with tempfile.TemporaryDirectory(prefix='boyd-filter-') as directory:
        command = _filter_script_command(cmd, Path(directory))
        proc = subprocess.run(
            command, cwd=str(cwd) if cwd else None,
            capture_output=True, text=True, timeout=timeout,
        )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-25:])
        raise RuntimeError(f"command failed: {cmd[0]}\n{tail}")


def _filter_script_command(cmd: Sequence[str], directory: Path) -> list[str]:
    command = list(cmd)
    if os.name == 'nt' and len(subprocess.list2cmdline(command)) >= 30000 and '-filter_complex' in command:
        index = command.index('-filter_complex')
        path = directory / 'graph.ffscript'
        path.write_text(command[index + 1], encoding='utf-8')
        command[index:index + 2] = ['-filter_complex_script', str(path)]
    return command


# The raw cropdetect samples and source size per (resolved path, byte size, mtime): a Short asks
# twice for the same file with only min_agreement changed (the foreground crop, then the
# backdrop's looser one), and each ask decoded the whole source again (9 s for a 22-min section,
# speed audit 2026-10-12). Same command, same parsing; only the vote is re-run. A changed file
# has a new key. Off switch: BOYD_CROP_SAMPLE_CACHE=0.
_CROP_SAMPLES: dict[tuple[str, int, int], tuple[tuple[tuple[str, str, str, str], ...],
                                                tuple[int, int]]] = {}


def _crop_sample_key(source: Path) -> tuple[str, int, int] | None:
    if os.environ.get("BOYD_CROP_SAMPLE_CACHE", "1").strip() == "0":
        return None
    try:
        path = Path(source).resolve()
        st = path.stat()
    except (OSError, TypeError, ValueError):
        return None
    return (str(path), int(st.st_size), int(st.st_mtime_ns))


def detect_content_crop(
    source: Path,
    sample_start: float = 5.0,
    sample_s: float = 25.0,
    min_agreement: float = 0.66,
) -> str | None:
    """Find the real content rectangle inside a letterboxed source.

    The court's Zoom recordings are letterboxed *inside* their own 16:9 frame —
    the participant tiles sit in a band with baked-in black bars above and
    below. Scaling that whole frame into a 9:16 canvas leaves the courtroom at
    a fraction of the screen and fills the rest with blurred black.

    Sampled one frame per second across the WHOLE clip and reduced by mode, not
    by cropdetect's own accumulator. `reset=0` unions every frame it sees, so a
    single full-bleed frame — a screen-share, a flash, a layout change — widens
    the accumulated rectangle to the entire frame and detection silently
    reports "no letterbox". Measured on JgvW7oCQxuI:6698: 259 of 265 sampled
    frames agree on crop=1920:712:0:270, but 5 full-frame outliers were enough
    to make the union return 1920:1080 and the short rendered with the
    courtroom occupying 17% of the canvas.

    The mode is also the honest statistic here: the letterbox is a fixed
    property of the recording, so the common value is the true one and the
    outliers are the noise — averaging them would land between two layouts and
    match neither.

    Returns an ffmpeg `crop=` argument, or None when the frame is already full.
    """
    key = _crop_sample_key(source)
    cached = _CROP_SAMPLES.get(key) if key is not None else None
    if cached is not None:
        crops, (src_w, src_h) = list(cached[0]), cached[1]
    else:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-nostats",
                "-i", str(source),
                "-vf", "fps=1,cropdetect=limit=24:round=2:reset=1",
                "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=900,
        )

        crops = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", proc.stderr)
        if not crops:
            return None

        src_w, src_h = probe_dimensions(source)
        if not src_w or not src_h:
            return None
        if key is not None:
            try:
                while len(_CROP_SAMPLES) >= 32:          # bounded: oldest source first
                    _CROP_SAMPLES.pop(next(iter(_CROP_SAMPLES)), None)
                _CROP_SAMPLES[key] = (tuple(crops), (src_w, src_h))
            except RuntimeError:                         # another thread resized it; skip the memo
                pass

    def _usable(c: tuple[str, str, str, str]) -> bool:
        """A crop worth applying: not the whole frame, not a dark-shot misread.

        One that keeps almost everything buys nothing, and one that throws most
        of the frame away is usually cropdetect reading a dark shot rather than
        a genuine letterbox.
        """
        cw, ch = int(c[0]), int(c[1])
        if cw <= 0 or ch <= 0:
            return False
        ratio = (cw * ch) / float(src_w * src_h)
        return 0.15 <= ratio <= 0.92

    # Full-frame samples are dropped before the vote rather than after it.
    # 4zkUTUavW4I:116 alternates between a full-bleed screen-share (51.3% of
    # frames) and the letterboxed 2-up (48.7%), so counting them together
    # elects "no crop" by three tenths of a percent and the backdrop is built
    # from black bars again. The question this function answers is "where is
    # the letterbox when there is one", and frames with no letterbox are not
    # evidence about that.
    candidates = [c for c in crops if _usable(c)]
    if not candidates:
        return None

    (w, h, x, y), agree = Counter(candidates).most_common(1)[0]
    w, h, x, y = int(w), int(h), int(x), int(y)

    # A rectangle that only a minority of frames agree on is a layout that
    # changes mid-clip, not a baked-in letterbox. Cropping to it would clip
    # participants out of frame for the rest of the clip, which is the exact
    # failure §4 of CONTENT_SPEC.md exists to prevent — so leave it uncropped.
    # Measured against every sampled frame, not just the usable ones: a clip
    # that is mostly full-bleed has no stable letterbox to strip.
    if agree / float(len(crops)) < min_agreement:
        log.info("framing: crop unstable (%d/%d frames agree) — leaving frame uncropped",
                 agree, len(crops))
        return None

    return f"crop={w}:{h}:{x}:{y}"


# ----------------------------------------------------------- the Zoom logo
#
# SPEC §1/§4: "always crop out the zoom logo in the bottom". The court's feed
# is a Zoom recording, and Zoom burns its grey "zoom" wordmark into the
# bottom-right of every frame. detect_content_crop only looks for letterbox
# bars, and cropdetect counts the wordmark as picture: on the 17 cached
# sections audited 2026-09-28, 10 cropped THROUGH the wordmark
# (crop=1280:476:0:180 keeps the top of "zoom"), 5 full-frame layouts kept the
# whole logo and only 2 removed it. The long-form now finds the wordmark by
# template match and plans a crop that excludes it on every layout.

ZOOM_WORDMARK = Path(__file__).resolve().parents[2] / "assets" / "zoom" / "zoom_wordmark.png"

# Normalised cross-correlation on the temporal median frame. Measured
# 2026-09-28 over all 27 cached sections (two logo sizes, 136 and 198 px wide
# at 1280): every true logo scored 0.847-0.957, every logo-free control
# region scored <= 0.31. 0.60 sits in the middle of that gap.
ZOOM_LOGO_MIN_SCORE = 0.60

# Template widths searched, as fractions of the frame width. 0.106 and 0.155
# are the two sizes seen at 1280; the upper end covers a logo that survived a
# crop and was scaled up into the 1920 canvas (the post-render gate).
ZOOM_LOGO_WIDTH_FRACS = tuple(round(0.060 + 0.004 * i, 3) for i in range(56))

# A pixel at or below this 8-bit luma (full range) is letterbox, not picture.
PICTURE_LEVEL = 20.0


def _zoom_template():
    import numpy as np
    from PIL import Image

    if not ZOOM_WORDMARK.is_file():
        raise FileNotFoundError(f"Zoom wordmark template missing: {ZOOM_WORDMARK}")
    return np.asarray(Image.open(ZOOM_WORDMARK).convert("L"), dtype=np.float32) / 255.0


def sample_gray_frames(source: Path, n: int = 12, t0: float = 0.0,
                       t1: float | None = None) -> "np.ndarray":
    """`n` full-resolution luma frames spread evenly over [t0, t1] (file time).

    One seeked decode per frame, so a 15-minute section costs n short decodes
    rather than a full pass.
    """
    import numpy as np

    w, h = probe_dimensions(source)
    end = probe_duration(source) if t1 is None else float(t1)
    span = max(0.0, end - float(t0))
    frames = []
    for i in range(max(1, n)):
        t = float(t0) + span * (i + 0.5) / max(1, n)
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", str(source),
             "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            capture_output=True, timeout=120,
        )
        if len(proc.stdout) == w * h:
            frames.append(np.frombuffer(proc.stdout, np.uint8).reshape(h, w))
    if not frames:
        raise RuntimeError(f"could not sample any frame of {source}")
    return np.stack(frames).astype(np.float32)


def match_zoom_logo(image: "np.ndarray") -> dict[str, Any]:
    """Best multi-scale match of the Zoom wordmark in one luma image.

    Returns {"score", "box": [x0, y0, x1, y1] | None, "width"}. The image is
    normally the temporal median of several frames: the wordmark is static,
    so it survives the median while moving picture blurs away.
    """
    import cv2
    import numpy as np

    tpl = _zoom_template()
    img = np.ascontiguousarray(image, dtype=np.float32)
    ih, iw = img.shape[:2]
    best: dict[str, Any] = {"score": -1.0, "box": None, "width": None, "inverted": False}
    for frac in ZOOM_LOGO_WIDTH_FRACS:
        tw = int(round(iw * frac))
        th = max(4, int(round(tpl.shape[0] * tw / tpl.shape[1])))
        if tw < 8 or tw >= iw or th >= ih:
            continue
        t = cv2.resize(tpl, (tw, th), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
        # A flat window (a letterbox band, pure black padding) has no
        # variance, and normalised correlation against it is undefined:
        # OpenCV returns 1.0 there. Nothing flat can be a wordmark.
        mean = cv2.boxFilter(img, -1, (tw, th), anchor=(0, 0), normalize=True,
                             borderType=cv2.BORDER_CONSTANT)
        sq = cv2.boxFilter(img * img, -1, (tw, th), anchor=(0, 0), normalize=True,
                           borderType=cv2.BORDER_CONSTANT)
        std = np.sqrt(np.maximum(sq - mean * mean, 0.0))[:res.shape[0], :res.shape[1]]
        res = np.where(std >= 6.0, res, 0.0).astype(np.float32)
        # The grey wordmark over a BRIGHT picture is darker than what is
        # around it: the same shape at inverted contrast is still the logo.
        mn, mx, lmin, lmax = cv2.minMaxLoc(res)
        for score, loc, inv in ((mx, lmax, False), (-mn, lmin, True)):
            if score > best["score"]:
                best = {"score": float(score), "box": [int(loc[0]), int(loc[1]),
                                                       int(loc[0] + tw), int(loc[1] + th)],
                        "width": tw, "inverted": inv}
    return best


def _logo_persists(stack: "np.ndarray", box: Sequence[int]) -> tuple[bool, float]:
    """Zoom burns the wordmark into EVERY frame at the same place. It is
    alpha-blended, so its pixel values follow the picture behind it (measured
    on X4fifbLpvYs: 117-184 as the background moves), but its SHAPE is there
    in each frame: the share of sampled frames whose own correlation at the
    matched box is >= 0.5. A pattern that only lines up in the median is not
    the logo."""
    import cv2
    import numpy as np

    x0, y0, x1, y1 = (int(v) for v in box)
    if stack.shape[0] < 3 or x1 <= x0 or y1 <= y0:
        return True, 1.0
    tpl = cv2.resize(_zoom_template(), (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    hits = 0
    for f in stack:
        region = np.ascontiguousarray(f[y0:y1, x0:x1], dtype=np.float32)
        if region.std() < 6.0:
            continue
        r = float(cv2.matchTemplate(region, tpl, cv2.TM_CCOEFF_NORMED)[0, 0])
        hits += abs(r) >= 0.5
    share = hits / float(stack.shape[0])
    return share >= 0.6, round(share, 3)


def detect_zoom_logo(source: Path | None = None, frames: "np.ndarray | None" = None,
                     samples: int = 12) -> dict[str, Any]:
    """Where the Zoom wordmark is in this recording, if it is there at all."""
    import numpy as np

    stack = frames if frames is not None else sample_gray_frames(Path(source), samples)
    median = np.median(stack, axis=0)
    m = match_zoom_logo(median)
    found = m["score"] >= ZOOM_LOGO_MIN_SCORE
    persists, share = _logo_persists(stack, m["box"]) if m["box"] else (False, 0.0)
    return {"found": bool(found and persists), "score": round(m["score"], 3),
            "box": m["box"] if (found and persists) else None, "best_box": m["box"],
            "inverted": m.get("inverted", False), "frames_with_shape": share,
            "template_width": m["width"], "frames": int(stack.shape[0]),
            "min_score": ZOOM_LOGO_MIN_SCORE}


def _even(v: float, lo: int = 0) -> int:
    return max(lo, int(v) // 2 * 2)


def plan_longform_crop(
    source: Path | None = None,
    frames: "np.ndarray | None" = None,
    samples: int = 16,
    logo_margin: int = 6,
    min_row_frac: float = 0.01,
) -> dict[str, Any]:
    """The long-form crop: all the picture, none of the Zoom wordmark.

    1. The PICTURE box is the union, over sampled frames, of rows and columns
       that carry picture (>= min_row_frac of their pixels above
       PICTURE_LEVEL), with the wordmark blanked first so it can never count
       as picture. A union, not a vote: a witness tile that appears for a
       minute of a fifteen-minute hearing is still a participant, and a
       static crop that cuts it off would lose them for that minute.
    2. If the wordmark (plus a margin) lies outside that box, the box is the
       crop: the letterbox goes and the logo goes with it.
    3. If it lies inside (a full-frame speaker, a 3-up whose bottom tile runs
       beside the logo), two crops exclude it: drop the rows from the logo's
       top down, or the columns from its left edge across. The one that keeps
       more picture wins, measured on the sampled frames.

    Returns the ffmpeg crop plus the evidence; `crop` is None only when there
    is neither a letterbox nor a logo to remove.
    """
    import numpy as np

    stack = frames if frames is not None else sample_gray_frames(Path(source), samples)
    n, H, W = stack.shape
    logo = detect_zoom_logo(frames=stack)
    pic = stack > PICTURE_LEVEL
    lb = None
    if logo["found"]:
        x0, y0, x1, y1 = logo["box"]
        lb = [max(0, x0 - logo_margin), max(0, y0 - logo_margin),
              min(W, x1 + logo_margin), min(H, y1 + logo_margin)]
        pic[:, lb[1]:lb[3], lb[0]:lb[2]] = False

    rows_any = np.zeros(H, bool)
    cols_any = np.zeros(W, bool)
    for f in pic:
        rows_any |= f.mean(axis=1) >= min_row_frac
        cols_any |= f.mean(axis=0) >= min_row_frac
    if not rows_any.any() or not cols_any.any():
        raise RuntimeError("no picture found in the sampled frames; refusing to plan a crop")
    ry = np.nonzero(rows_any)[0]
    cx = np.nonzero(cols_any)[0]
    box = [int(cx[0]), int(ry[0]), int(cx[-1]) + 1, int(ry[-1]) + 1]    # x0 y0 x1 y1

    def mass(r: Sequence[int]) -> float:
        return float(pic[:, r[1]:r[3], r[0]:r[2]].sum())

    total = mass(box) or 1.0
    strategy = "letterbox" if box != [0, 0, W, H] else "full frame"
    rect = list(box)
    if lb is not None and not (lb[2] <= box[0] or lb[0] >= box[2]
                               or lb[3] <= box[1] or lb[1] >= box[3]):
        cut_bottom = [box[0], box[1], box[2], min(box[3], lb[1])]
        cut_right = [box[0], box[1], min(box[2], lb[0]), box[3]]
        options = [(mass(r), name, r) for name, r in
                   (("cut_bottom", cut_bottom), ("cut_right", cut_right))
                   if r[2] - r[0] >= 64 and r[3] - r[1] >= 64]
        if not options:
            raise RuntimeError(f"no crop excludes the Zoom logo at {logo['box']} in {W}x{H}")
        _, strategy, rect = max(options, key=lambda o: (o[0], o[1] == "cut_bottom"))
    elif lb is not None:
        strategy += ", logo outside the picture"

    x0, y0 = _even(rect[0] + 1), _even(rect[1] + 1)
    x1 = x0 + _even(rect[2] - x0, 2)
    y1 = y0 + _even(rect[3] - y0, 2)
    if lb is not None and not (lb[2] <= x0 or lb[0] >= x1 or lb[3] <= y0 or lb[1] >= y1):
        raise RuntimeError(f"planned crop {x0},{y0}-{x1},{y1} still overlaps the logo {lb}")
    crop = None if [x0, y0, x1, y1] == [0, 0, W, H] else f"crop={x1 - x0}:{y1 - y0}:{x0}:{y0}"
    return {
        "crop": crop, "rect": [x0, y0, x1 - x0, y1 - y0], "source_size": [W, H],
        "picture_box": box, "logo": logo, "logo_exclusion_box": lb, "strategy": strategy,
        "kept_picture_frac": round(mass([x0, y0, x1, y1]) / total, 4),
        "frames": int(n),
        # For plan_watermark_anchor; not JSON, stripped from every record.
        "_picture_mask": pic,
    }


def canvas_placement(rect: Sequence[int], canvas: Sequence[int]) -> dict[str, Any]:
    """Where a crop of `rect` = [x, y, w, h] lands in the canvas after
    render_longform's scale (force_original_aspect_ratio=decrease) and pad."""
    cw, ch = int(canvas[0]), int(canvas[1])
    rw, rh = int(rect[2]), int(rect[3])
    s = min(cw / rw, ch / rh)
    pw, ph = min(cw, int(round(rw * s))), min(ch, int(round(rh * s)))
    return {"scale": s, "pic": [(cw - pw) // 2, (ch - ph) // 2, pw, ph]}


def _png_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as im:
        return im.size


def plan_watermark_anchor(plan: dict[str, Any], cfg: dict[str, Any],
                          width_frac: float = 0.06) -> dict[str, Any]:
    """Put the channel mark on PICTURE, as near its top-right as it can go.

    pipeline.produce never passed watermark_y / watermark_right_x, so the mark
    sat at the canvas corner, which on a letterboxed hearing is the black band
    above the tiles. The anchor is now searched: candidate spots walk left and
    down from the top-right of the placed picture, and the first one whose
    whole footprint is picture in >= 95% of the sampled frames is taken (the
    same frames the crop was planned from). No such spot is an error, never a
    mark on black.
    """
    import numpy as np

    raw = cfg.get("watermark", DEFAULT_WATERMARK)
    if raw in (None, False, ""):
        return {"watermark": None}
    wm_path = Path(raw)
    if not wm_path.is_file():
        raise FileNotFoundError(f"configured watermark not found: {wm_path}")
    cw, ch = cfg.get("resolution", [1920, 1080])
    frac = float(cfg.get("watermark_width_frac", width_frac))
    margin = int(round(cw * float(cfg.get("watermark_margin_frac", 0.035))))
    png_w, png_h = _png_size(wm_path)
    wm_w = int(round(cw * frac))
    wm_h = int(round(png_h * wm_w / png_w))
    rect = plan["rect"]
    place = canvas_placement(rect, (cw, ch))
    s = place["scale"]
    px, py, pw, ph = place["pic"]
    pic = plan.get("_picture_mask")

    def on_picture(x_left: int, y_top: int) -> float:
        if pic is None:
            return 1.0
        sx0 = rect[0] + int((x_left - px) / s)
        sy0 = rect[1] + int((y_top - py) / s)
        sx1 = rect[0] + int(np.ceil((x_left + wm_w - px) / s))
        sy1 = rect[1] + int(np.ceil((y_top + wm_h - py) / s))
        if sx0 < rect[0] or sy0 < rect[1] or sx1 > rect[0] + rect[2] or sy1 > rect[1] + rect[3]:
            return 0.0
        region = pic[:, sy0:sy1, sx0:sx1]
        if region.size == 0:
            return 0.0
        per_frame = region.reshape(region.shape[0], -1).mean(axis=1)
        return float((per_frame >= 0.90).mean())

    inset = margin // 2
    step = max(8, margin // 3)
    for dy in range(0, max(1, ph // 2), step):
        for dx in range(0, max(1, pw // 2), step):
            right_x = px + pw - dx
            x_left = right_x - wm_w - inset
            y_top = py + margin + dy
            if x_left < px or y_top + wm_h > py + ph:
                continue
            ok = on_picture(x_left, y_top)
            if ok >= 0.95:
                return {"watermark": str(wm_path), "watermark_y": int(y_top),
                        "watermark_right_x": int(right_x),
                        "box_canvas": [int(x_left), int(y_top),
                                       int(x_left + wm_w), int(y_top + wm_h)],
                        "picture_canvas": [px, py, pw, ph], "on_picture_frac": round(ok, 3),
                        "moved_from_corner_px": [int(dx), int(dy)]}
    raise RuntimeError("no spot near the picture's top-right is picture in 95% of the "
                       "sampled frames; refusing to put the mark on a black band")


def _content_boxes(
    source: Path,
    win_w: int,
    win_h: int,
    x_off: int,
    samples_per_s: float,
    row_floor: float = 12.0,
) -> list[tuple[int, int, int, int]]:
    """Per-frame content rectangles of a region, by row/column occupancy.

    Deliberately NOT ffmpeg's `bbox`, which is a max-based test: one bright
    pixel anywhere in a row keeps that row inside the box. Judge Boyd's Zoom
    tile carries a US flag down its right edge over an otherwise black lower
    band, so bbox reported the tile as 628x488 when rows 354-486 average below
    1.0 of luminance. Scaling that up put a 152px black band across the bottom
    of the rendered short, and the measurement said the tile was fine.

    A row counts as content when its MEAN luminance clears `row_floor`, which
    is the question actually being asked: is there a picture here, or is this
    padding with a highlight in it.
    """
    import numpy as np

    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source),
         "-vf", f"fps={samples_per_s},crop={win_w}:{win_h}:{x_off}:0",
         "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        capture_output=True, timeout=1800,
    )
    frame_bytes = win_w * win_h
    n = len(proc.stdout) // frame_bytes
    if n == 0:
        return []

    buf = np.frombuffer(proc.stdout[: n * frame_bytes], dtype=np.uint8)
    frames = buf.reshape(n, win_h, win_w).astype(np.float32)

    def longest_run(mask) -> tuple[int, int] | None:
        """Bounds of the longest unbroken stretch of content.

        First-to-last would be defeated by a single bright line inside the
        padding: seven scattered rows in Judge Boyd's black lower band kept the
        measured tile at 486 rows when the picture stops at 353.
        """
        best = cur = None
        for i, on in enumerate(mask):
            if on:
                cur = (i, i) if cur is None else (cur[0], i)
                if best is None or cur[1] - cur[0] > best[1] - best[0]:
                    best = cur
            else:
                cur = None
        return best

    boxes: list[tuple[int, int, int, int]] = []
    for f in frames:
        rows = longest_run(f.mean(axis=1) >= row_floor)
        cols = longest_run(f.mean(axis=0) >= row_floor)
        if rows is None or cols is None:
            continue
        boxes.append((cols[0], cols[1], rows[0], rows[1]))
    return boxes


# A pixel at or below this luminance is padding, not picture. Zoom's gutters
# are true black; anti-aliasing on a tile edge lifts a pixel or two above it.
TILE_BLACK_LEVEL = 16.0

# A column is a gutter when it is dark for this fraction of a band's rows.
# Measured on zHchVGBX9iA: the real gutter at x640-719 is dark for 0.933 of the
# band because the "Judge Boyd" name label is drawn ON the gutter, while no
# content column exceeds 0.5. An earlier 0.95 sat above the gutter and merged
# the two tiles into one 1200px rectangle, which is what put a black stripe
# through the rendered short.
TILE_GUTTER_Q = 0.85

# Smallest tile worth cutting to, in either axis.
TILE_MIN_SIDE = 64

# A second tile this much less active than the first is furniture, not a
# person. 4zkUTUavW4I is a clean 2-up whose right tile is an EMPTY witness
# stand; forcing duo_fill on it renders half a frame of static wall.
DEAD_TILE_ACTIVITY_RATIO = 0.25


def _gray_stack(source: Path, samples_per_s: float):
    """Sampled luminance frames of the whole frame, as (stack, w, h)."""
    import numpy as np
    src_w, src_h = probe_dimensions(source)
    if not src_w or not src_h:
        return None, 0, 0
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source),
         "-vf", f"fps={samples_per_s}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        capture_output=True, timeout=1800,
    )
    fb = src_w * src_h
    n = len(proc.stdout) // fb
    if n == 0:
        return None, src_w, src_h
    buf = np.frombuffer(proc.stdout[: n * fb], dtype=np.uint8)
    # uint8, not float32: the float copy of a 28-minute 720p section was a
    # 1.2 GiB allocation that failed under load (Diaz, 2026-09-06) and a 1080p
    # section would be 2.8 GiB. Consumers convert the slice they measure.
    return buf.reshape(n, src_h, src_w), src_w, src_h


def _spans(mask, min_len: int = 1) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    cur: tuple[int, int] | None = None
    for i, on in enumerate(mask):
        if on:
            cur = (i, i) if cur is None else (cur[0], i)
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    return [s for s in out if s[1] - s[0] + 1 >= min_len]


def detect_tile_grid(
    source: Path,
    samples_per_s: float = 0.2,
    black_level: float = TILE_BLACK_LEVEL,
    gutter_q: float = TILE_GUTTER_Q,
    min_side: int = TILE_MIN_SIDE,
    min_agreement: float = 0.66,
) -> list[dict[str, Any]]:
    """Every tile in the source's Zoom layout, with how much each one moves.

    Makes no assumption about how many tiles there are or where they sit.
    zHchVGBX9iA is a 2-over-1 grid: "187TH DC" at x0-639 and "Judge Boyd" at
    x720-1199 across the top, an empty witness stand at x320-959 underneath.

    Two properties of the real frames rule out the obvious approaches, and both
    were measured rather than assumed:

    * There is no black ROW between the upper and lower bands - the tiles touch
      at y359/360 - so connected-component labelling merges them into one
      region. Bands are therefore found where the dark-column SIGNATURE
      changes, not where a dark row appears.
    * Participant name labels are drawn on top of the gutters, so a gutter is
      not dark for every row of its band. Hence `gutter_q` rather than "all".

    `activity` is the per-pixel standard deviation across sampled frames: a
    talking participant moves, an empty witness stand does not. Measured on
    zHchVGBX9iA the two live tiles score 20.8 and 8.6 against the empty stand's
    1.7, a five-fold gap.

    Returns tiles as dicts of x/y/w/h/activity in SOURCE coordinates.
    """
    import numpy as np

    stack, src_w, src_h = _gray_stack(source, samples_per_s)
    if stack is None or len(stack) < 2:
        return []

    def layout(frame) -> tuple[tuple[int, int, int, int], ...]:
        dark = frame < black_level
        # Band boundaries: rows whose dark-column signature differs sharply
        # from the row above. A tile edge changes many columns at once.
        churn = np.abs(np.diff(dark.astype(np.int8), axis=0)).sum(axis=1)
        cuts = ([0] + [int(i) + 1 for i in np.where(churn > src_w * 0.10)[0]]
                + [src_h])
        found: list[tuple[int, int, int, int]] = []
        for top, bot in zip(cuts, cuts[1:]):
            if bot - top < min_side:
                continue
            gutter = dark[top:bot, :].mean(axis=0) >= gutter_q
            for x1, x2 in _spans(~gutter, min_side):
                # Tiles in one band are not always the same height, so trim
                # padding off each tile's own top and bottom.
                col = dark[top:bot, x1:x2 + 1]
                keep = _spans(~(col.mean(axis=1) >= gutter_q), min_side)
                if not keep:
                    continue
                y1, y2 = keep[0][0] + top, keep[-1][1] + top
                found.append((x1, y1, x2 - x1 + 1, y2 - y1 + 1))
        return tuple(sorted(found))

    # Segment every sampled frame separately and keep the layout only if most
    # of them agree. Averaging first looks tidier and is wrong: over a 34-minute
    # section participants join and leave, and the mean of two different Zoom
    # layouts is a grid that appears in no actual frame. Measured on
    # JgvW7oCQxuI:3211 the averaged mask invented a 1205x178 tile, and on
    # 4zkUTUavW4I:116 a 640x143 sliver, in both cases displacing a correct
    # fallback with confident nonsense.
    # Vote on how MANY tiles there are, not on their exact pixels. Measured
    # across the sampled frames: the count is stable where the layout is stable
    # (zHchVGBX9iA, a 2-over-1 grid, shows 3 tiles in 20 of 21 frames) while the
    # exact boxes agree only 8 times in 21, because an edge moves a pixel or two
    # between frames. Voting on exact tuples therefore rejected a layout that
    # never actually changed.
    #
    # Where the layout really does change mid-section the count says so and this
    # returns nothing, which is correct: 4zkUTUavW4I splits 217/198 between two
    # tiles and one, and JgvW7oCQxuI 37/26, as participants join and leave over
    # half an hour. Those fall back to halving the frame, which is what produced
    # the approved renders.
    per_frame = [layout(f) for f in stack]
    counts = Counter(len(b) for b in per_frame if b)
    if not counts:
        return []
    modal, agree = counts.most_common(1)[0]
    if not modal or agree / float(len(stack)) < min_agreement:
        log.info("framing: layout unstable (%d/%d frames show %d tiles)",
                 agree, len(stack), modal)
        return []

    # Median box per tile position, over the frames that saw the modal count.
    agreeing = [b for b in per_frame if len(b) == modal]
    tiles: list[dict[str, Any]] = []
    for idx in range(modal):
        xs = sorted(b[idx][0] for b in agreeing)
        ys = sorted(b[idx][1] for b in agreeing)
        ws = sorted(b[idx][2] for b in agreeing)
        hs = sorted(b[idx][3] for b in agreeing)
        mid = len(agreeing) // 2
        x, y, w, h = xs[mid], ys[mid], ws[mid], hs[mid]
        act = float(stack[:, y:y + h, x:x + w].astype(np.float32).std(axis=0).mean())
        tiles.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h),
                      "activity": round(act, 2)})
    return tiles


TILE_SEAM_RATIO = 10.0     # short_tiles.SEAM_RATIO: two cameras meet at 15-18x, a door frame 8.5x


def _seam_ratio(source: Path, x: int, samples_per_s: float = 0.2) -> float | None:
    """How sharply column x differs from x+1 against its neighbourhood, over
    sampled frames (median). Two cameras meeting there: well above
    TILE_SEAM_RATIO; one continuous picture: close to 1. None when the file
    cannot be sampled or a band gutter already separates the halves."""
    import numpy as np
    stack, w, h = _gray_stack(source, samples_per_s)
    if stack is None or len(stack) < 2 or not 45 <= x < w - 45:
        return None
    mid = stack[:, :, x - 44:x + 46].astype(np.float32)
    # a dark gutter at the middle is a measured separation, not a picture
    if float(mid[:, :, 40:50].mean()) < TILE_BLACK_LEVEL:
        return None
    d = np.median(np.abs(np.diff(mid, axis=2)).mean(axis=1), axis=0)      # per-column, median over frames
    centre = float(d[43:46].max())
    neigh = np.concatenate([d[:38], d[52:]])
    return centre / max(float(np.median(neigh)), 0.5)


def detect_tile_crops(
    source: Path,
    inset: int = 6,
    samples_per_s: float = 0.2,
    min_agreement: float = 0.5,
) -> tuple[str, str] | None:
    """Content rectangle of each half of a side-by-side 2-up, measured separately.

    `detect_content_crop` finds one rectangle for the whole frame, which is the
    union of both tiles. On this docket the two tiles are not the same shape —
    measured on JgvW7oCQxuI at four separate beats, all agreeing: the left tile
    holds 640x360 of picture and the right tile 640x500, both starting at y=180
    inside a 1280x720 frame. A single crop of 1280x476 therefore leaves 116px of
    black under the left tile and cuts 24px off the bottom of the right one, so
    the stacked pair renders with a black stripe through the middle.

    `inset` trims a few pixels off every edge to lose Zoom's active-speaker
    highlight, which is a bright green rectangle drawn just inside the tile
    border and reads as a rendering glitch once the tile is blown up to 1080
    wide.

    Returns (left_crop, right_crop) as ffmpeg `crop=` arguments in the SOURCE
    frame's coordinates, or None when the halves are not stably letterboxed.

    2026-09-28: THE SHORT NO LONGER USES THIS. It picks Boyd's tile and the
    defendant's by who is in them (src/boydclips/short_tiles.py): this
    function keeps the two most ACTIVE tiles with no role check (it kept an
    attorney and dropped the defendant on XhlKwGPztS8). What changed here
    for the remaining callers: the fallback no longer halves a frame that has
    no seam in the middle - a single camera (X4fifbLpvYs) is one picture, and
    halving it silently called its halves two people.
    """
    src_w, src_h = probe_dimensions(source)
    if not src_w or not src_h:
        return None

    # Prefer a measured grid. Only fall back to halving the frame when the
    # layout has no gutters to measure, which is the 2-up this function was
    # originally written for.
    grid = detect_tile_grid(source, samples_per_s=samples_per_s)
    if len(grid) >= 2:
        ranked = sorted(grid, key=lambda t: -t["activity"])
        best, second = ranked[0], ranked[1]
        if second["activity"] < best["activity"] * DEAD_TILE_ACTIVITY_RATIO:
            log.info("framing: one live tile of %d (activity %.1f vs %.1f) - "
                     "not forcing a duo onto furniture",
                     len(grid), best["activity"], second["activity"])
            return None
        pair = sorted((best, second), key=lambda t: t["x"])
        cuts: list[str] = []
        for t in pair:
            w = t["w"] - 2 * inset
            h = t["h"] - 2 * inset
            if w < 32 or h < 32:
                break
            w -= w % 2
            h -= h % 2
            cuts.append(f"crop={w}:{h}:{t['x'] + inset}:{t['y'] + inset}")
        if len(cuts) == 2:
            log.info("framing: %d tiles measured, using %s | %s",
                     len(grid), cuts[0], cuts[1])
            return cuts[0], cuts[1]

    half = src_w // 2
    ratio = _seam_ratio(source, half, samples_per_s)
    if ratio is not None and ratio < TILE_SEAM_RATIO:
        log.warning("framing: no seam at the middle of the frame (x=%d, ratio %.1f < %.0f) - one camera, "
                    "not halving it", half, ratio, TILE_SEAM_RATIO)
        return None

    out: list[str] = []
    for side, x_off in (("left", 0), ("right", half)):
        boxes = _content_boxes(source, half, src_h, x_off, samples_per_s)
        if not boxes:
            return None
        (x1, x2, y1, y2), agree = Counter(boxes).most_common(1)[0]
        if agree / float(len(boxes)) < min_agreement:
            log.info("framing: %s tile unstable (%d/%d frames agree)",
                     side, agree, len(boxes))
            return None
        w = x2 - x1 + 1 - 2 * inset
        h = y2 - y1 + 1 - 2 * inset
        if w < 32 or h < 32:
            return None
        # ffmpeg's crop rejects odd sizes on some pixel formats, and libx264
        # needs even dimensions after scaling anyway.
        w -= w % 2
        h -= h % 2
        out.append(f"crop={w}:{h}:{x_off + x1 + inset}:{y1 + inset}")

    return out[0], out[1]


def plan_fill_window(
    tile_crop: str,
    target_aspect: float,
    focus: tuple[float, float] = (0.5, 0.5),
    zoom: float = 1.0,
) -> str:
    """Narrow a tile's crop to `target_aspect`, centred on a point of interest.

    The tiles do not match the shape of the slot they have to fill, so
    something has to give: either the picture is letterboxed into the slot
    (black bands, which is what we are removing) or it is cropped to the slot's
    aspect. This crops.

    `focus` is where the subject sits inside the tile as a fraction of its own
    width and height, so it survives the tile being re-measured. The window is
    clamped to the tile, which means a subject near an edge ends up off-centre
    rather than the window running outside the picture and reintroducing black.

    `zoom` above 1.0 takes a smaller window and therefore magnifies further.
    """
    m = re.fullmatch(r"crop=(\d+):(\d+):(\d+):(\d+)", tile_crop.strip())
    if not m:
        raise ValueError(f"not a crop expression: {tile_crop!r}")
    tw, th, tx, ty = (int(v) for v in m.groups())

    if tw / th > target_aspect:          # too wide: take height, trim width
        win_h = th
        win_w = target_aspect * th
    else:                                 # too tall: take width, trim height
        win_w = tw
        win_h = tw / target_aspect
    win_w = int(win_w / max(1.0, zoom))
    win_h = int(win_h / max(1.0, zoom))
    win_w -= win_w % 2                     # libx264 wants even dimensions
    win_h -= win_h % 2

    x = int(round(focus[0] * tw - win_w / 2))
    y = int(round(focus[1] * th - win_h / 2))
    x = max(0, min(x, tw - win_w))
    y = max(0, min(y, th - win_h))
    return f"crop={win_w}:{win_h}:{tx + x}:{ty + y}"


def probe_dimensions(path: Path) -> tuple[int, int]:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=120,
    )
    streams = json.loads(proc.stdout).get("streams") or [{}]
    return int(streams[0].get("width", 0)), int(streams[0].get("height", 0))


def speed_up(src: Path, dst: Path, factor: float) -> None:
    """dst = src played `factor`x faster: picture retimed, audio tempo-shifted
    with its pitch kept (atempo), so Boyd sounds like Boyd, only quicker."""
    _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                "-filter_complex", f"[0:v]setpts=PTS/{factor:.4f}[v];[0:a]atempo={factor:.4f}[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "384k", "-movflags", "+faststart", str(dst)])


# Upload encode (Nathan 2026-10-05: "i would like highest bit rate ofc"; approved
# "slow setting ~12 Mbps, both videos, and upload Shorts at 1440x2560").
# Measured 2026-10-05 on a 20 s excerpt of the poll-worker short_1x.mp4: CRF 12
# slow gives 8.2 Mbps at 1080x1920 and 15.2 at 1440x2560, CRF 10 gives 10.7 at
# 1080; the old speed-up encode (CRF 18 medium) gave 3.6. A sharper near-lossless
# intermediate raises these numbers, so the CRF is the target and maxrate a cap.
DELIVERY_DEFAULTS: dict[str, Any] = {
    "preset": "slow", "profile": "high", "crf": 11, "maxrate": "28M", "bufsize": "56M",
    "gop_s": 2.0, "bframes": 2, "audio_bitrate": "384k",
    "scale_flags": "lanczos+accurate_rnd+full_chroma_int",
    # GPU delivery (2026-10-10, numbers in out/team-2026-10-07/gpu-render.md):
    # h264_nvenc is the default, with an automatic fallback to the libx264 settings
    # above when NVENC is missing or a run fails. `encoder: x264` forces the CPU path.
    "encoder": "nvenc",
    "nvenc": {"preset": "p4", "tune": "hq", "cq": 18, "lookahead": 20, "aq_strength": 8},
}

_NVENC_STATE: dict[str, bool] = {}


def nvenc_available(refresh: bool = False) -> bool:
    """True when this machine's ffmpeg can really encode with h264_nvenc: a
    3-frame test encode succeeds (a driver or session problem shows up here, not
    in the encoder list). Cached per process."""
    if refresh or "ok" not in _NVENC_STATE:
        ok = False
        try:
            proc = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                 "color=c=black:s=640x360:r=30", "-frames:v", "3", "-c:v", "h264_nvenc",
                 "-f", "null", "-"], capture_output=True, text=True, timeout=60)
            ok = proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            ok = False
        _NVENC_STATE["ok"] = ok
    return _NVENC_STATE["ok"]


def resolve_encoder(policy: dict[str, Any] | None) -> str:
    """"nvenc" or "x264" for a delivery policy. `BOYD_ENCODER` (nvenc|x264) in
    the environment overrides the config; nvenc degrades to x264, with a log
    line, when the GPU encoder is unavailable."""
    want = str(os.environ.get("BOYD_ENCODER") or (policy or {}).get("encoder")
               or DELIVERY_DEFAULTS["encoder"]).strip().lower()
    if want in ("x264", "libx264", "cpu"):
        return "x264"
    if want in ("nvenc", "h264_nvenc", "gpu", "auto"):
        if nvenc_available():
            return "nvenc"
        log.warning("h264_nvenc unavailable; delivery encode falls back to libx264")
        return "x264"
    raise ValueError(f"unknown encoder: {want}")


def nvenc_delivery_args(p: dict[str, Any], fps: float) -> list[str]:
    """h264_nvenc arguments for the same delivery file: High profile 4:2:0,
    constant-quality VBV-capped VBR (`-cq`, no target bitrate) under the same
    maxrate/bufsize as x264, p4 + hq tune with spatial and temporal AQ, 2
    B-frames, a closed IDR GOP of `gop_s` seconds, BT.709 tags in limited range."""
    nv = {**DELIVERY_DEFAULTS["nvenc"], **(p.get("nvenc") or {})}
    gop = max(1, int(round(float(p["gop_s"]) * float(fps))))
    args = ["-c:v", "h264_nvenc", "-preset", str(nv["preset"]), "-tune", str(nv["tune"]),
            "-profile:v", str(p["profile"]), "-rc", "vbr", "-cq", str(nv["cq"]), "-b:v", "0"]
    if p.get("maxrate"):
        args += ["-maxrate", str(p["maxrate"]), "-bufsize", str(p.get("bufsize") or p["maxrate"])]
    args += ["-spatial-aq", "1", "-temporal-aq", "1", "-aq-strength", str(nv["aq_strength"]),
             "-rc-lookahead", str(nv["lookahead"]), "-bf", str(int(p["bframes"])),
             "-b_ref_mode", "middle", "-g", str(gop), "-forced-idr", "1", "-pix_fmt", "yuv420p",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
    return args


def delivery_encode_args(policy: dict[str, Any] | None, fps: float = 30.0, encoder: str | None = None) -> list[str]:
    """Video arguments for a file that is uploaded, encoded once at high
    quality. `encoder` is "nvenc" or "x264"; None resolves it from the policy
    (config, BOYD_ENCODER, availability). The x264 form is High profile, 4:2:0,
    CRF with a VBV cap, a closed GOP of about `gop_s` seconds with 2 B-frames
    (YouTube's upload recommendation), BT.709 tags in limited range. Audio and
    container flags are the caller's."""
    p = {**DELIVERY_DEFAULTS, **(policy or {})}
    if (encoder or resolve_encoder(p)) == "nvenc":
        return nvenc_delivery_args(p, fps)
    gop = max(1, int(round(float(p["gop_s"]) * float(fps))))
    args = ["-c:v", "libx264", "-preset", str(p["preset"]), "-profile:v", str(p["profile"]),
            "-crf", str(p["crf"])]
    if p.get("maxrate"):
        args += ["-maxrate", str(p["maxrate"]), "-bufsize", str(p.get("bufsize") or p["maxrate"])]
    args += ["-g", str(gop), "-keyint_min", str(max(1, gop // 2)), "-bf", str(int(p["bframes"])),
             "-flags", "+cgop", "-pix_fmt", "yuv420p",
             # ffmpeg 8 takes the colour tags from the frames, which a filter
             # graph leaves unspecified; x264's VUI flags write them regardless
             "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
    return args


def run_delivery(build_cmd, policy: dict[str, Any] | None, **kw: Any) -> str:
    """Run a delivery encode, `build_cmd(encoder)` giving the ffmpeg command for
    "nvenc" or "x264". A failed NVENC run (busy GPU, driver reset) is retried once
    on libx264 so a render never dies on the GPU. Returns the encoder used."""
    enc = resolve_encoder(policy)
    try:
        _run(build_cmd(enc), **kw)
    except RuntimeError as exc:
        if enc != "nvenc":
            raise
        log.warning("nvenc delivery encode failed (%s); retrying on libx264", str(exc).splitlines()[-1][:160])
        enc = "x264"
        _run(build_cmd(enc), **kw)
    return enc


def short_delivery(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """The Short's `delivery` block merged over the defaults, or None when it
    is absent or `enabled: false` (then speed_up stays the final step)."""
    block = cfg.get("delivery")
    if not isinstance(block, dict) or block.get("enabled") is False:
        return None
    return {**DELIVERY_DEFAULTS, **block}


def deliver_short(src: Path, dst: Path, factor: float, cfg: dict[str, Any]) -> dict[str, Any]:
    """dst = the uploaded Short, made from the near-lossless 1x master `src` in
    ONE high-quality encode: the speed-up (picture retimed, audio atempo with
    pitch kept, as speed_up), a lanczos upscale to delivery width x height
    (1440x2560 makes YouTube serve the Short from its higher-bitrate ladder),
    and the delivery encode. Every check runs on `src` before this step; a
    uniform time-stretch and scale move nothing relative to the canvas."""
    d = short_delivery(cfg) or dict(DELIVERY_DEFAULTS)
    base_w, base_h = (list(cfg.get("resolution") or [1080, 1920]) + [1080, 1920])[:2]
    w, h = int(d.get("width") or base_w), int(d.get("height") or base_h)
    w, h = w - w % 2, h - h % 2
    fps = float(cfg.get("fps", 30))
    vf, af = [], "anull"
    if abs(factor - 1.0) > 1e-6:
        vf.append(f"setpts=PTS/{factor:.4f}")
        af = f"atempo={factor:.4f}"
    if (w, h) != (int(base_w), int(base_h)):
        vf.append(f"scale={w}:{h}:flags={d['scale_flags']}")
    vf += ["setsar=1", "format=yuv420p"]
    enc = run_delivery(lambda e: ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                                  "-filter_complex", f"[0:v]{','.join(vf)}[v];[0:a]{af}[a]",
                                  "-map", "[v]", "-map", "[a]", *delivery_encode_args(d, fps, e),
                                  "-c:a", "aac", "-b:a", str(d["audio_bitrate"]), "-ar", "48000", "-ac", "2",
                                  "-movflags", "+faststart", str(dst)], d)
    nv = {**DELIVERY_DEFAULTS["nvenc"], **(d.get("nvenc") or {})}
    return {"width": w, "height": h, "factor": round(float(factor), 4), "encoder": enc,
            "preset": nv["preset"] if enc == "nvenc" else d["preset"],
            "crf": nv["cq"] if enc == "nvenc" else d["crf"], "maxrate": d.get("maxrate"),
            "gop_frames": int(round(float(d["gop_s"]) * fps))}


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True, timeout=120,
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


# ------------------------------------------------------------------ dead air


def detect_silences(
    source: Path,
    noise_db: float = -30.0,
    min_silence_s: float = 0.30,
) -> list[tuple[float, float]]:
    """Silent spans in the file, in FILE time (t=0 is the file's first frame).

    One decode pass over the audio only — measured at 7.3s for the 2192s
    Thompson section, so there is no reason to sample or to run this per beat.

    The threshold is absolute, not relative: a courtroom mic carries constant
    room tone, and -30dBFS sits below that tone but above the level of anyone
    actually speaking. Verified against the shipped 34.55s Thompson short,
    where it found 10 spans totalling 4.75s — 13.7% of a short that had been
    called finished.
    """
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(source),
         "-af", f"silencedetect=n={noise_db}dB:d={min_silence_s}",
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=1800,
    )
    spans: list[tuple[float, float]] = []
    start: float | None = None
    for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", proc.stderr):
        kind, value = m.group(1), float(m.group(2))
        if kind == "start":
            start = value
        elif start is not None:
            spans.append((start, value))
            start = None
    return spans


def plan_silence_trim(
    segments: list[Segment],
    silences: list[tuple[float, float]],
    offset_s: float,
    min_silence_s: float = 0.40,
    keep_s: float = 0.12,
    min_piece_s: float = 0.35,
    edge_keep_s: float = 0.05,
) -> list[Segment]:
    """Split each beat around its own dead air, returning the pieces to keep.

    Beats are chosen by where the *meaning* starts and stops, so they carry the
    pauses that sat between those points — page turns, the judge reading, a
    defendant deciding what to say. On a 9:16 short those pauses are the whole
    difference between a clip that holds and one that gets swiped.

    What this deliberately does NOT do is close every gap. `keep_s` leaves
    120ms of the silence at each edge, because speech has attack and decay that
    silencedetect does not count as sound: cutting flush to the detected
    boundary clips the consonant off the front of the next word and the edit
    reads as broken rather than tight. A pause shorter than `min_silence_s`
    survives untouched — under half a second it is breath, not dead air, and
    removing it makes courtroom speech sound machine-gunned.

    `min_piece_s` refuses a cut that would leave a fragment too short to read as
    a shot. Two cuts 200ms apart is a stutter, not pacing.

    Silences are in file time; segments and the return value are in source time.
    Keeping the units apart is why offset_s is required rather than optional —
    getting it wrong desyncs every burned-in caption from the audio, and the
    render still succeeds.
    """
    kept: list[Segment] = []

    for seg in segments:
        a = seg.start_s - offset_s
        b = seg.end_s - offset_s
        pieces: list[tuple[float, float]] = []
        cursor = a

        for s0, s1 in sorted(silences):
            if s1 <= a or s0 >= b:
                continue
            s0, s1 = max(s0, a), min(s1, b)
            if s1 - s0 < min_silence_s:
                continue

            # At a beat's own edges there is no speech on the outside to
            # protect, so the pad shrinks. Leading dead air is the worst case
            # of all — a hook that opens on half a second of nothing has
            # already lost the swipe.
            head_pad = edge_keep_s if s0 <= a + 0.05 else keep_s
            tail_pad = edge_keep_s if s1 >= b - 0.05 else keep_s
            cut0, cut1 = s0 + head_pad, s1 - tail_pad
            if cut1 - cut0 < 0.10:
                continue
            if cut0 - cursor < min_piece_s and cut0 > a:
                continue
            pieces.append((cursor, cut0))
            cursor = cut1

        pieces.append((cursor, b))
        for p0, p1 in pieces:
            if p1 - p0 >= 0.08:
                kept.append(Segment(p0 + offset_s, p1 + offset_s))

    return kept


# ------------------------------------------------- long-form cuts (SPEC §4)
#
# SPEC §4, Nathan 2026-08-21: pauses stay - "only cut if the screen goes
# black or she says shes gonna call them back in a couple min". Those are the
# ONLY two interior cuts the long-form makes (plus the capfit planner when a
# hearing runs past the 20-minute ceiling). The 4 s and then 25 s silence
# cutters that stood in for this rule are gone from the live path;
# plan_silence_trim above remains for the Short tooling only.

# A black screen shorter than this is a Zoom layout switch, not the feed
# going dark.
BLACK_MIN_S = 2.0
# Kept either side of a removed black run so the cut is not flush to the
# first/last lit frame.
BLACK_PAD_S = 0.10


def detect_black_spans(
    source: Path,
    crop: str | None = None,
    min_s: float = BLACK_MIN_S,
    pix_th: float = 0.10,
    pic_th: float = 0.98,
) -> list[tuple[float, float]]:
    """Spans where the PICTURE is black, in FILE time, via ffmpeg blackdetect.

    Measured inside the long-form crop, not the whole frame: the Zoom
    recording's letterbox is black by design and would otherwise make every
    frame 40% black before anything went dark. Decoded at 5 fps and 320 px
    wide, which is plenty for runs of `min_s` and several times faster than a
    full-resolution pass.
    """
    pre = f"{crop}," if crop else ""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-i", str(source), "-an",
         "-vf", f"{pre}scale=320:-2,fps=5,"
                f"blackdetect=d={min_s:.2f}:pix_th={pix_th:.3f}:pic_th={pic_th:.3f}",
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=3600,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"blackdetect failed on {Path(source).name}: "
                           f"{proc.stderr.strip()[-300:]}")
    spans = []
    for m in re.finditer(r"black_start:(-?[\d.]+)\s+black_end:(-?[\d.]+)", proc.stderr):
        a, b = float(m.group(1)), float(m.group(2))
        if b - a >= min_s:
            spans.append((a, b))
    return spans


# "call them back in a couple min": an in-session pause, NOT a reset. "recall
# this for the end of June" and "we'll call you back in three weeks" are
# resets and are deliberately not matched. Measured 2026-09-28 over the 967
# stored case windows: the broad pattern (any "call ... back" / "recall")
# fired 251 times, almost all resets; this one fires only on a short wait.
CALLBACK_RX = re.compile(
    r"\bcall (?:them|you|him|her|it|y'all|you all|this|that|this one|you guys|everybody|"
    r"the case|your case|this case)(?: \w+){0,2}? back(?: up| in)?\b[^.?!]{0,40}?"
    r"\b(?:in a (?:couple|few)(?: of)? (?:minutes|mins|min|moments)|in a (?:minute|moment|bit|second)|"
    r"shortly|after (?:lunch|the break|the recess)|later (?:today|this morning|this afternoon))",
    re.I,
)


def find_callbacks(words: Sequence[Word], lo: float, hi: float) -> list[dict[str, Any]]:
    """Every in-session "I'll call them back in a couple minutes" in [lo, hi].

    Each hit is {"said_s", "end_s", "text"}: `end_s` is where the sentence
    that carries it stops (the last word before a sentence end, or before a
    gap of more than two seconds), so the cut never clips her line.
    """
    ws = sorted(((float(w.t), str(w.w)) for w in words if lo <= float(w.t) <= hi),
                key=lambda x: x[0])
    text, starts = "", []
    for t, w in ws:
        starts.append(len(text))
        text += w + " "
    hits = []
    for m in CALLBACK_RX.finditer(text):
        i0 = max(i for i, p in enumerate(starts) if p <= m.start())
        i1 = max(i for i, p in enumerate(starts) if p < m.end())
        j = i1
        while j + 1 < len(ws) and not ws[j][1].rstrip("\"')]").endswith((".", "?", "!")) \
                and ws[j + 1][0] - ws[j][0] <= 2.0:
            j += 1
        tail = min(0.9, (ws[j + 1][0] - ws[j][0]) if j + 1 < len(ws) else 0.9)
        hits.append({"said_s": round(ws[i0][0], 3), "end_s": round(ws[j][0] + tail, 3),
                     "text": m.group(0)})
    return hits


def plan_spec_cuts(
    pieces: list[Segment],
    black_spans: Sequence[tuple[float, float]],
    callbacks: Sequence[dict[str, Any]],
    resumes: Sequence[float],
    pad_s: float = BLACK_PAD_S,
) -> tuple[list[Segment], list[dict[str, Any]]]:
    """Apply SPEC §4's two cuts to the long-form pieces. Nothing else.

    `black_spans` are in SOURCE time. A call-back is cut from the end of her
    sentence to the next "court is calling" in the same piece (`resumes`);
    when the recall is not in the piece, nothing is cut and the note says so:
    guessing where the hearing resumes risks cutting the ruling, and a pause
    left in is the SPEC's default.

    Returns (pieces, cuts): every removed range with its reason, and every
    call-back that was left alone with why.
    """
    removals: list[tuple[float, float, str]] = []
    notes: list[dict[str, Any]] = []
    for a, b in black_spans:
        removals.append((a + pad_s, b - pad_s, "black screen"))
    for cb in callbacks:
        piece = next((p for p in pieces if p.start_s <= cb["said_s"] < p.end_s), None)
        if piece is None:
            continue
        nxt = min((r for r in resumes if cb["end_s"] < r < piece.end_s), default=None)
        if nxt is None:
            notes.append({"kind": "call-back", "at_s": cb["said_s"], "text": cb["text"],
                          "cut": False, "why": "no recall inside this piece; pause kept"})
            continue
        removals.append((cb["end_s"], nxt - 0.08, "call-back until the case is recalled"))

    out = list(pieces)
    cuts: list[dict[str, Any]] = []
    for r0, r1, why in sorted(removals):
        if r1 - r0 <= 0.05:
            continue
        nxt_out: list[Segment] = []
        hit = False
        for p in out:
            if r1 <= p.start_s or r0 >= p.end_s:
                nxt_out.append(p)
                continue
            hit = True
            if r0 > p.start_s:
                nxt_out.append(Segment(p.start_s, r0))
            if r1 < p.end_s:
                nxt_out.append(Segment(r1, p.end_s))
        if hit:
            cuts.append({"kind": why, "start_s": round(r0, 3), "end_s": round(r1, 3),
                         "cut": True})
        out = [p for p in nxt_out if p.duration >= 0.08]
    return out, cuts + notes


def map_words_to_timeline(
    words: list[Word], segments: list[Segment], absorb_gap_s: float = 1.5
) -> list[Word]:
    """Re-time transcript words from source time into output-clip time.

    A word landing inside a *trimmed silence* is snapped back to the end of the
    piece before it rather than dropped. Auto-caption timings drift by a
    fraction of a second against the audio, so a word can be timestamped inside
    a gap that genuinely held no speech, and dropping it would silently delete
    a caption the viewer can hear being spoken.

    `absorb_gap_s` is what keeps that from swallowing the clip. Only gaps short
    enough to be a removed pause get absorbed; the gap between two beats is
    minutes of unrelated docket. Without this bound the Thompson cut mapped
    15,568 words onto a 32.9s timeline — every word spoken between the second
    beat and the third, which are 22 minutes apart.
    """
    out: list[Word] = []
    elapsed = 0.0
    for i, seg in enumerate(segments):
        hi = seg.end_s
        if i + 1 < len(segments):
            gap = segments[i + 1].start_s - seg.end_s
            if 0.0 < gap <= absorb_gap_s:
                hi = segments[i + 1].start_s
        for w in words:
            if seg.start_s <= w.t < hi:
                t = elapsed + max(0.0, min(w.t, seg.end_s) - seg.start_s)
                out.append(type(w)(t=t, w=w.w))
        elapsed += seg.duration
    out.sort(key=lambda w: w.t)
    return out


def map_spans_to_timeline(
    spans: Sequence[Sequence[float]], segments: Sequence[Segment]
) -> list[tuple[float, float]]:
    """Source-second spans -> output seconds of the concatenated `segments`.
    A span outside every segment maps to nothing; one crossing a cut is split
    into the parts that play. SAFETY_RULES R3: the scorer's mute_spans."""
    out: list[tuple[float, float]] = []
    elapsed = 0.0
    for seg in segments:
        for a, b in spans:
            lo, hi = max(float(a), seg.start_s), min(float(b), seg.end_s)
            if hi > lo:
                out.append((round(elapsed + lo - seg.start_s, 3), round(elapsed + hi - seg.start_s, 3)))
        elapsed += seg.duration
    return sorted(out)


def mute_filter(spans: Sequence[tuple[float, float]]) -> str:
    """An audio filter prefix (ending in ',') that silences `spans` of the
    stream it is applied to, in that stream's own seconds; '' for none."""
    if not spans:
        return ""
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans)
    return f"volume=0:enable='{expr}',"


# --------------------------------------------------------------- acquisition


# WHY THE CLIENT HAS TO BE PINNED. With no PO-token provider configured,
# yt-dlp falls back to the ANDROID_VR player client, and googlevideo now serves
# those URLs only as a short prefix: measured 2026-08-18 on a freshly extracted
# URL, `Range: bytes=0-2097151` returned 206 but `bytes=0-4194303` and *every*
# mid-file offset returned 403. Sequential 1 MB chunks died at the fourth.
#
# That is what broke `--download-sections`. The flag hands the URL to ffmpeg,
# ffmpeg opens an HTTP input with a single open-ended `Range: bytes=0-`, and
# the server refuses it — so the section fails instantly with 403 while
# yt-dlp's own small-range probes still succeed. It is not DRM, not this video,
# and not rate limiting: RzjGikNbHMA, which had downloaded fine before,
# reproduces the identical pattern today.
#
# WEB_EMBEDDED_PLAYER still returns the full adaptive ladder (136 avc1 720p +
# 140 m4a) on URLs that accept both open-ended and mid-file ranges, which is
# exactly what ffmpeg needs to seek into hour two of a livestream and pull only
# the requested window.
#
# ORDER (2026-09-28 audit): the default client comes SECOND, ahead of mweb /
# tv_simply / android. Those three historically expose only itag 18 (muxed
# 360p) and used to sit ahead of the default client, so a web_embedded miss
# fell through to a 360p section that then rendered (observed on 4zkUTUavW4I).
# The format selector now refuses anything under SECTION_MIN_HEIGHT and the
# downloaded file is probed again, so a 360p-only client fails over to the next
# client instead of being accepted.
SECTION_PLAYER_CLIENTS = (
    "web_embedded", "default", "mweb", "tv_simply", "android",
)

# The source is a 720p Zoom recording. Anything under this is a degraded
# ladder rung, not the recording, and is refused.
SECTION_MIN_HEIGHT = 720

# Sidecar written beside every downloaded section (see download_section).
SECTION_SIDECAR_SUFFIX = ".section.json"

# Full-docket fetch for a long span (speed audit 2026-10-12). yt-dlp's ranged section fetch ran at
# about 0.55 s per source second on 2026-10-12 (a 25-min section took 809 s); the whole docket
# through the fragment downloader (-N 8, the tools/fetch_docket.py command) took 35-195 s for
# 455-1612 MB. Above FULL_DOCKET_MIN_SPAN_S the docket is fetched once, then cut locally with the
# same stream copy the hand-fetched full docket already uses. Any failure falls back to the
# section download. Only a caller that passes full_docket_min_s gets it (the Shorts pipeline).
FULL_DOCKET_MIN_SPAN_S = 300.0
FULL_DOCKET_MIN_FREE_GB = 10.0      # free space the docket's drive must have before the fetch
FULL_DOCKET_TIMEOUT_S = 900         # the slowest measured full fetch took 523 s
FULL_DOCKET_LOCK_STALE_S = 2 * 3600


def section_format(min_height: int = SECTION_MIN_HEIGHT) -> str:
    """The yt-dlp selector for a section: avc1+mp4a at >= min_height and <= 1080p."""
    return (f"bv*[vcodec^=avc1][height>={min_height}][height<=1080]+ba[acodec^=mp4a]/"
            f"bv*[height>={min_height}][height<=1080]+ba/b[height>={min_height}]")


class SectionDownloadError(RuntimeError):
    """No client produced a section that decodes, covers the window and meets
    the minimum height. Carries every attempt so the log says why."""


def section_sidecar_path(path: Path) -> Path:
    return Path(path).with_name(Path(path).name + SECTION_SIDECAR_SUFFIX)


def stamp_floor(path: Path) -> dict[str, Any]:
    """R40: write <video>.floor.json with tools/floor_stamp.py, so the
    youtube-channel skill's pre-post `floor_stamp.py check` can print FLOOR_OK.
    Called once a render has passed its gate."""
    import sys
    tools = str(Path(__file__).resolve().parents[2] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import floor_stamp  # noqa: WPS433 - tools/ is not a package
    return floor_stamp.stamp(str(path))


def read_section_sidecar(path: Path) -> dict[str, Any] | None:
    """The sidecar of a downloaded section, or None when it has none."""
    side = section_sidecar_path(Path(path))
    if not side.is_file():
        return None
    try:
        data = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def section_cache_name(out_path: Path, section_start: float, section_end: float) -> Path:
    """The cache file for EXACTLY this window.

    The name used to round the window to whole seconds, so requests at 2959.76
    and 2959.26 both resolved to case_2939-3042.mp4 and the second caller got a
    file whose t=0 was half a second away from the offset it was handed, which
    shifts every cut and burned-in caption by that much. Centisecond names
    cannot collide that way, and the offset a caller receives comes from the
    file's own sidecar, never from the name.
    """
    out_path = Path(out_path)
    return out_path.with_name(
        f"{out_path.stem}_{section_start:.2f}-{section_end:.2f}{out_path.suffix}"
    )


def _probe_section(path: Path) -> dict[str, Any]:
    """Container and stream facts of a section, straight from ffprobe."""
    proc = subprocess.run(
        ["ffprobe", "-v", "error",
         "-show_entries",
         "format=start_time,duration:stream=codec_type,codec_name,width,height",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {Path(path).name}: {proc.stderr.strip()[-300:]}")
    data = json.loads(proc.stdout or "{}")
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    first_pkt = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "packet=pts_time", "-read_intervals", "%+#1",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=120,
    ).stdout.strip().splitlines()
    try:
        first_pts = float(first_pkt[0].strip().rstrip(","))
    except (IndexError, ValueError):
        first_pts = 0.0
    return {
        "format_start_s": float(fmt.get("start_time") or 0.0),
        "duration_s": float(fmt.get("duration") or 0.0),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "vcodec": video.get("codec_name"),
        "acodec": audio.get("codec_name"),
        # Stream copy keeps the GOP in front of the requested start and the
        # mp4 edit list hides it. Recorded so a consumer that ignores edit
        # lists can be diagnosed from the sidecar alone.
        "preroll_s": round(max(0.0, -first_pts), 3),
    }


def _decodes(path: Path, at_s: float, span_s: float = 1.0) -> bool:
    """A short decode at `at_s` finishes without an error line."""
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, at_s):.3f}",
         "-i", str(path), "-t", f"{span_s:.3f}", "-f", "null", "-"],
        capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0 and not proc.stderr.strip()


def _section_problem(path: Path, t0: float, info: dict[str, Any], need_start: float,
                     need_end: float, min_height: int) -> str | None:
    """Why this section cannot be used for [need_start, need_end], or None."""
    if info["height"] < min_height:
        return f"{info['height']}p is under the {min_height}p floor"
    if not info["acodec"]:
        return "no audio stream"
    t1 = t0 + info["duration_s"]
    if t0 > need_start + 0.05 or t1 < need_end - 0.5:
        return f"covers {t0:.2f}-{t1:.2f}, request needs {need_start:.2f}-{need_end:.2f}"
    if not (_decodes(path, 0.0) and _decodes(path, max(0.0, info["duration_s"] - 1.5))):
        return "does not decode cleanly at both ends"
    return None


def validate_section(path: Path, need_start: float, need_end: float,
                     min_height: int = SECTION_MIN_HEIGHT) -> tuple[bool, str]:
    """Is this cached section safe to reuse for [need_start, need_end]?

    A cached file used to be reused on its name alone. That trusted a truncated
    download, a 360p fallback and a file whose window was not the one asked
    for. Now it needs its sidecar (so its origin is known), must decode at both
    ends, carry audio, meet the height floor, and cover the requested window in
    SOURCE time (sidecar t0 plus the probed duration).
    """
    side = read_section_sidecar(path)
    if side is None or "t0_source_s" not in side:
        return False, "no sidecar (origin unknown)"
    try:
        info = _probe_section(path)
    except (RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        return False, f"probe failed: {exc}"
    problem = _section_problem(path, float(side["t0_source_s"]), info,
                               need_start, need_end, min_height)
    return (problem is None), (problem or "ok")


def _finish_section(path: Path, *, video_id: str, section_start: float,
                    section_end: float, need_start: float, need_end: float,
                    method: str, client: str | None, format_note: str | None,
                    min_height: int) -> dict[str, Any]:
    """Measure a fresh section, refuse it if unusable, write its sidecar.

    t0, the source time of the file's decoded first frame, is the requested
    section start plus the container start time. Measured 2026-09-28 by
    replaying yt-dlp's own section command (`-ss S -t D -i url -c copy`)
    against a full YouTube download with 7 s GOPs (ozkHXK8Vr98): the copy keeps
    the 2.3 s of GOP in front of S, the mp4 edit list hides it, the container
    start is 0.000, and the decoded frame at t matched the source at S+t within
    one frame (audio exact) for S = 1303.37 and 8305.81, in ffmpeg and in
    OpenCV alike. If a muxer ever exposes the pre-roll instead, the container
    start goes negative and t0 moves with it; the formula holds either way,
    which is why t0 is measured rather than assumed.
    """
    import datetime as _dt

    info = _probe_section(path)
    t0 = section_start + info["format_start_s"]
    problem = _section_problem(path, t0, info, need_start, need_end, min_height)
    if problem:
        raise SectionDownloadError(problem)
    record = {
        "video_id": video_id,
        "requested_window_s": [round(need_start, 3), round(need_end, 3)],
        "section_window_s": [round(section_start, 3), round(section_end, 3)],
        "t0_source_s": round(t0, 3),
        "method": method,
        "client": client,
        "format": format_note,
        "width": info["width"], "height": info["height"],
        "vcodec": info["vcodec"], "acodec": info["acodec"],
        "duration_s": round(info["duration_s"], 3),
        "preroll_s": info["preroll_s"],
        "reencoded": False,
        "created_at": _dt.datetime.now().isoformat(timespec="seconds"),
    }
    section_sidecar_path(path).write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def _set_aside(path: Path, reason: str) -> None:
    """Move an unusable pre-existing cache file out of the way. Never delete
    it: it may be the only copy of a window that has since left YouTube."""
    import datetime as _dt

    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for p in (Path(path), section_sidecar_path(path)):
        if p.exists():
            p.replace(p.with_name(f"{p.name}.invalid-{stamp}"))
    log.warning("download: cached %s set aside (%s)", Path(path).name, reason)


def download_section(
    video_id: str, start_s: float, end_s: float, out_path: Path, *,
    min_height: int = SECTION_MIN_HEIGHT,
    clients: Sequence[str] | None = None,
    margin_s: float = SECTION_MARGIN_S,
    full_docket_min_s: float | None = None,
    full_docket_min_free_gb: float = FULL_DOCKET_MIN_FREE_GB,
) -> tuple[Path, float]:
    """Fetch just the requested window, by stream copy, with a margin.

    full_docket_min_s: when set and the section is longer than this, with no
    local full docket yet, the whole docket is fetched once (fetch_full_docket)
    and the section is cut from it locally; any failure there falls back to the
    section download below. None (the default) keeps the section download.

    Returns (path, t0): t0 is the SOURCE time of the file's decoded first
    frame, read from the file's sidecar. Everything downstream expresses cut
    points relative to it.

    NO RE-ENCODE HERE. `--force-keyframes-at-cuts` made yt-dlp drop `-c copy`
    and re-encode every section with ffmpeg's defaults (libx264 CRF 23) ahead
    of the render's own CRF 16 encode, so every long-form paid a lossy
    generation for nothing. The window is now copied as-is with `margin_s` on
    each side, and the render trims frame-accurately (it decodes, so it can
    cut anywhere). The price is up to one GOP of pre-roll that the mp4 edit
    list hides; _finish_section records the measurement.

    Every section gets a sidecar (client, format, height, t0, method), the
    cache key is the exact window, and a cached file is validated (decodes at
    both ends, covers the window, meets the height floor) before reuse.
    """
    need_start, need_end = float(start_s), float(end_s)
    section_start = max(0.0, need_start - float(margin_s))
    section_end = need_end + float(margin_s)
    out_path = section_cache_name(Path(out_path), section_start, section_end)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if out_path.exists():
        # Reuse counts as use: Pipeline.cleanup() ages media by mtime, and a
        # section another run in the batch is reading must not look stale.
        os.utime(out_path)
        ok, why = validate_section(out_path, need_start, need_end, min_height)
        if ok:
            return out_path, float(read_section_sidecar(out_path)["t0_source_s"])
        _set_aside(out_path, why)

    # Every write goes to a name only this call uses, and the finished file is
    # moved into place (sidecar first, so a reader never sees media without
    # it). Two runs used to write the same work/*.mp4, and one run's failure
    # deleted the file the other had just finished.
    tmp = out_path.with_name(f"{out_path.stem}.dl-{os.getpid()}-{uuid.uuid4().hex[:8]}{out_path.suffix}")

    def publish(record: dict[str, Any]) -> tuple[Path, float]:
        section_sidecar_path(tmp).replace(section_sidecar_path(out_path))
        tmp.replace(out_path)
        return out_path, float(record["t0_source_s"])

    def discard() -> None:
        for stale in out_path.parent.glob(f"{tmp.stem}*"):
            stale.unlink(missing_ok=True)

    # Local full docket (tools/fetch_docket.py, 2026-09-06): googlevideo served
    # ranged section fetches at ~110 KB/s that day, a full docket fetched with
    # the fragment downloader arrives at line speed. The section is cut from
    # it with the same stream copy and gets the same sidecar.
    full = full_docket_path(video_id, out_path.parent)
    if full.exists():
        os.utime(full)
        try:
            cut_section(full, section_start, section_end, tmp)
            record = _finish_section(
                tmp, video_id=video_id, section_start=section_start,
                section_end=section_end, need_start=need_start, need_end=need_end,
                method="local full docket, stream copy", client=None,
                format_note=full.name, min_height=min_height)
        except Exception:
            discard()
            raise
        return publish(record)

    if full_docket_min_s is not None and section_end - section_start > float(full_docket_min_s):
        client_list = SECTION_PLAYER_CLIENTS if clients is None else tuple(clients)
        if client_list and fetch_full_docket(video_id, full, min_height=min_height,
                                             client=client_list[0], need_start=need_start,
                                             need_end=need_end,
                                             min_free_gb=full_docket_min_free_gb):
            try:
                cut_section(full, section_start, section_end, tmp)
                record = _finish_section(
                    tmp, video_id=video_id, section_start=section_start,
                    section_end=section_end, need_start=need_start, need_end=need_end,
                    method="local full docket, stream copy", client=None,
                    format_note=full.name, min_height=min_height)
                log.info("  download: %s cut from the full docket, %sp, t0 %.3f", out_path.name,
                         record["height"], record["t0_source_s"])
                return publish(record)
            except Exception as exc:  # noqa: BLE001 - the section download below still stands
                discard()
                log.warning("  download: cut from the fetched full docket failed (%s) - "
                            "section download instead", str(exc)[:200])

    attempts: list[str] = []
    for client in (SECTION_PLAYER_CLIENTS if clients is None else tuple(clients)):
        cmd = [
            "yt-dlp", "--no-warnings", "--ignore-config",
            # A single transient 403 from googlevideo otherwise kills the
            # whole unattended run. Observed 2026-08-10: the section download
            # failed with "403 Forbidden" while the same command succeeded
            # moments later.
            "--retries", "10",
            "--fragment-retries", "10",
            "--extractor-retries", "5",
            "--retry-sleep", "exp=2:60",
            # Node is what makes the non-default clients usable at all:
            # without a JS runtime the n-signature challenge goes unsolved
            # and web_embedded reports "Requested format is not available".
            "--js-runtimes", "node",
            *(() if client == "default" else
              ("--extractor-args", f"youtube:player_client={client}")),
            "--download-sections", f"*{section_start:.3f}-{section_end:.3f}",
            # Deliberately NO --force-keyframes-at-cuts (see the docstring).
            # avc1+mp4a at >= min_height, explicitly: the generic selector
            # once picked AV1, and a client that only offers itag 18 (360p)
            # now fails here instead of being accepted.
            "-f", section_format(min_height),
            "--merge-output-format", "mp4",
            "--print", "after_move:SECTION_FORMAT %(format_id)s %(resolution)s",
            "-o", str(tmp),
            f"https://www.youtube.com/watch?v={video_id}",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        except (OSError, subprocess.SubprocessError) as exc:
            proc = None
            attempts.append(f"{client}: {exc}")
        if proc is not None:
            fmt_note = next((ln.split(" ", 1)[1] for ln in (proc.stdout or "").splitlines()
                             if ln.startswith("SECTION_FORMAT ")), None)
            if proc.returncode != 0 or not tmp.exists():
                tail = (proc.stderr or "").strip().splitlines()[-1:] or ["no file written"]
                attempts.append(f"{client}: {tail[0][:200]}")
            else:
                try:
                    record = _finish_section(
                        tmp, video_id=video_id, section_start=section_start,
                        section_end=section_end, need_start=need_start, need_end=need_end,
                        method="yt-dlp --download-sections, stream copy", client=client,
                        format_note=fmt_note, min_height=min_height)
                    log.info("  download: %s via %s, %sp, t0 %.3f", out_path.name, client,
                             record["height"], record["t0_source_s"])
                    return publish(record)
                except SectionDownloadError as exc:
                    attempts.append(f"{client}: rejected ({exc})")
        # A half-written or rejected section is worse than none: the next
        # client would otherwise resume onto a file whose t=0 came from a
        # different stream. Only this call's own temp files are cleared.
        discard()

    raise SectionDownloadError(
        f"no usable section for {video_id} {section_start:.2f}-{section_end:.2f} "
        f"(>= {min_height}p); tried " + "; ".join(attempts or ["no clients"])
    )


def full_docket_path(video_id: str, work_dir: Path) -> Path:
    """Where tools/fetch_docket.py puts the complete stream for a docket."""
    return work_dir / f"{video_id}.full.mp4"


def fetch_full_docket(video_id: str, full: Path, *, min_height: int = SECTION_MIN_HEIGHT,
                      client: str = "web_embedded", need_start: float = 0.0,
                      need_end: float = 0.0, min_free_gb: float = FULL_DOCKET_MIN_FREE_GB,
                      timeout_s: float = FULL_DOCKET_TIMEOUT_S) -> bool:
    """Fetch the whole docket to `full` once; True when `full` is there and usable.

    The tools/fetch_docket.py command (fragment downloader, -N 8, one player
    client) with download_section's own selector, so the file carries the same
    720p floor and the same avc1+mp4a format a section would. It is written to
    a per-call temp name, checked (height floor, audio, covers the requested
    window, decodes at both ends) and only then moved to `full`. False, never
    an exception, on any failure: the caller falls back to the section
    download. Skipped (False) when the drive has under `min_free_gb` free or
    another run is already fetching this docket (a lock file beside it).
    """
    import shutil
    import time as _time

    full = Path(full)
    try:
        full.parent.mkdir(parents=True, exist_ok=True)
        free_gb = shutil.disk_usage(full.parent).free / 1e9
    except OSError as exc:
        log.warning("  download: full docket skipped (%s)", exc)
        return False
    if free_gb < float(min_free_gb):
        log.info("  download: full docket skipped - %.1f GB free on %s, %.1f GB wanted",
                 free_gb, full.anchor or full.parent, float(min_free_gb))
        return False
    lock = full.with_name(full.name + ".fetching")
    try:
        if lock.exists() and _time.time() - lock.stat().st_mtime > FULL_DOCKET_LOCK_STALE_S:
            lock.unlink(missing_ok=True)                     # a crashed run's lock
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        log.info("  download: another run is fetching %s - section download instead", full.name)
        return False
    except OSError as exc:
        log.warning("  download: full docket skipped (lock: %s)", exc)
        return False
    os.write(fd, str(os.getpid()).encode("ascii"))
    os.close(fd)
    tmp = full.with_name(f"{full.stem}.dl-{os.getpid()}-{uuid.uuid4().hex[:8]}{full.suffix}")
    try:
        if full.exists():                                    # landed while we took the lock
            return True
        log.info("  download: fetching the full docket once via %s (-N 8) -> %s", client, full.name)
        t0 = _time.time()
        cmd = [
            "yt-dlp", "--no-warnings", "--ignore-config", "--retries", "10", "--fragment-retries", "10",
            "--extractor-retries", "5", "--retry-sleep", "exp=2:60", "--js-runtimes", "node",
            "-N", "8", "--match-filter", "!is_live", "-f", section_format(min_height),
            "--merge-output-format", "mp4",
            "--print", "after_move:FULL_FORMAT %(format_id)s %(resolution)s", "-o", str(tmp),
            *(() if client == "default" else ("--extractor-args", f"youtube:player_client={client}")),
            f"https://www.youtube.com/watch?v={video_id}",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=float(timeout_s))
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("  download: full docket fetch failed (%s) - section download instead",
                        str(exc)[:200])
            return False
        if proc.returncode != 0 or not tmp.exists():
            tail = (proc.stderr or "").strip().splitlines()[-1:] or ["no file written"]
            log.warning("  download: full docket fetch failed (%s) - section download instead",
                        tail[0][:200])
            return False
        info = _probe_section(tmp)
        problem = _section_problem(tmp, info["format_start_s"], info, need_start, need_end, min_height)
        if problem:
            log.warning("  download: fetched full docket refused (%s) - section download instead", problem)
            return False
        fmt = next((ln.split(" ", 1)[1] for ln in (proc.stdout or "").splitlines()
                    if ln.startswith("FULL_FORMAT ")), None)
        tmp.replace(full)
        log.info("  download: full docket %s in %.0f s (%.0f MB, %s, %sp)", full.name,
                 _time.time() - t0, full.stat().st_size / 1e6, fmt, info["height"])
        return True
    except Exception as exc:  # noqa: BLE001 - the section download still stands
        log.warning("  download: full docket fetch failed (%s: %s) - section download instead",
                    type(exc).__name__, str(exc)[:200])
        return full.exists()
    finally:
        for stale in full.parent.glob(f"{tmp.stem}*"):       # this call's temp and yt-dlp parts
            try:
                stale.unlink()
            except OSError:
                pass
        lock.unlink(missing_ok=True)


def cut_section(full: Path, section_start: float, section_end: float, out_path: Path) -> Path:
    """Stream-copy [section_start, section_end) out of a local file.

    The same command shape yt-dlp uses for a remote section (`-ss` before `-i`,
    `-c copy`), so both paths give a file whose decoded t=0 is section_start
    with the GOP pre-roll hidden by the edit list. It used to be a CRF 14
    re-encode; the render decodes and trims anyway, so that generation bought
    nothing.
    """
    tmp = out_path.with_name(out_path.stem + ".cut.part.mp4")
    _run([
        "ffmpeg", "-y", "-hide_banner", "-nostats", "-loglevel", "error",
        "-ss", f"{section_start:.3f}", "-i", str(full),
        "-t", f"{max(0.0, section_end - section_start):.3f}",
        "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy",
        "-movflags", "+faststart", str(tmp),
    ])
    tmp.replace(out_path)
    return out_path


# ------------------------------------------------------------------ captions


# YouTube's auto-captions carry two things that are not speech: ">>" as a
# speaker-change marker, and bracketed sound cues like "[clears throat]" or
# "[inaudible]". Both were rendering on screen — the shipped Thompson short
# burned in "[CLEARS THROAT]" mid-sentence, and ">> YOU'RE SAYING" appeared in
# the re-cut. CONTENT_SPEC §5 requires captions be verbatim, which is a rule
# about not paraphrasing what was *said*; a speaker-change glyph was never said
# by anyone, so removing it is not an edit to the testimony.
_CAPTION_ARTIFACT = re.compile(r">>+|\[(?!(?:unclear|inaudible|unintelligible)\])[^\]]*\]", re.I)


def strip_caption_artifact(token: str) -> str:
    """Drop non-speech auto-caption markers, returning "" if nothing remains.

    YouTube's bleep "[ __ ]" is NOT a sound cue: it stands for a word the
    viewer hears, so it survives as the censored word censor.BLEEP_TEXT
    (2026-09-28: stripping it made the caption drop a spoken word)."""
    return _collapse_loop(_CAPTION_ARTIFACT.sub("", unbleep(token)).strip())


def _collapse_loop(text: str) -> str:
    """One pass of a phrase auto-captions repeated inside a single token.
    X4fifbLpvYs:4400 (2026-09-28): one token read "10 two 10 two ... 10"
    (21 words, 2192 px) and held a banger-8 Short at caption FIT."""
    words = text.split()
    n = loop_unit(words)
    return " ".join(words[:n]) if n else text


def group_words(
    words: list[Word], max_chars: int, max_lines: int,
    max_words: int | None = None,
) -> list[list[Word]]:
    """Chunk the word stream into caption cards of at most max_lines lines.

    Grouped by the wrap the card will actually get, not by a character budget.
    A budget of max_chars * max_lines is not the same constraint: greedy
    wrapping fills line 1 to max_chars and drops the remainder on line 2, so a
    44-character budget at 22x2 routinely produced a 22/26 split. That is how
    "KILLED? YES, INCLUDING MY" — 25 characters against a documented 22-char
    limit — reached a published short. CONTENT_SPEC §5 sets the limit per line
    because the constraint is legibility at thumb distance, and only the line
    length is visible to a viewer.
    """
    groups: list[list[Word]] = []
    current: list[Word] = []

    for w in words:
        if not w.w.strip():
            continue
        trial = current + [w]
        # A word cap, when set, binds before the character cap. Measured across
        # nine current high-view shorts, cards hold 1-4 words (mode 3) and the
        # character budget never becomes the constraint.
        if max_words and current and len(trial) > max_words:
            groups.append(current)
            current = [w]
        elif current and len(_wrap([x.w.strip() for x in trial], max_chars)) > max_lines:
            groups.append(current)
            current = [w]
        else:
            current = trial

    if current:
        groups.append(current)
    return groups


def _wrap(tokens: list[str], max_chars: int) -> list[list[int]]:
    """Distribute token indices across lines, returning index lists per line.

    Wraps unconditionally. It used to stop opening new lines once it reached
    max_lines and let the final line run past max_chars instead — silently,
    since the card still rendered. group_words is what bounds the line count
    now, by only grouping words that fit.
    """
    lines: list[list[int]] = [[]]
    width = 0
    for i, tok in enumerate(tokens):
        add = len(tok) + (1 if lines[-1] else 0)
        if lines[-1] and width + add > max_chars:
            lines.append([])
            width = len(tok)
        else:
            width += add
        lines[-1].append(i)
    return lines


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_time_up(seconds: float) -> str:
    """ASS centiseconds rounded UP: a karaoke word may appear a few ms late,
    never a few ms before it is spoken (plain rounding can go 5 ms early)."""
    import math
    return _ass_time(math.ceil(round(max(0.0, seconds) * 100.0, 6)) / 100.0)


def caption_cards(
    words: list[Word],
    timeline_offset_s: float,
    style: dict[str, Any],
    turns: list[tuple[float, str]] | None = None,
) -> list[dict[str, Any]]:
    """The caption cards a short carries — ONE grouping for every path.

    This is the grouping the approved Thompson short shipped with and the
    daily path has always used: words grouped inside a speaker's run by
    `group_words` (max_words_per_card, max_chars_per_line, max_lines), each
    card on the slot its speaker's turn label maps to in `slot_margins`.
    SHORTS_EDITOR_V2's first render replaced it with a phrase-DP that cut
    1–4-word cards ("AND SHE TOLD" / "ME THAT SHE" / "WAS") and Nathan
    refused it; the planner now calls THIS for its audit record and
    build_ass draws exactly these cards.

    `words` are in source time; `timeline_offset_s` converts them to the
    output clip (pass words already mapped through map_words_to_timeline
    with offset 0.0 for an edited short). `turns` is [(output_time, label)]
    ascending; a label is looked up in style["slot_margins"], so a caller
    may key it by anything it likes ("boyd|bottom").

    Returns one dict per card: words [(output_t, token)], tokens (censored,
    cased as drawn), lines, text, margin_v, slot, start_s, end_s.
    """
    words = [
        type(w)(t=w.t, w=strip_caption_artifact(w.w))
        for w in words
        if strip_caption_artifact(w.w)
    ]
    max_chars = style.get("max_chars_per_line", 22)
    max_lines = style.get("max_lines", 2)
    upper = style.get("uppercase", True)
    slot_margins: dict[str, int] = style.get("slot_margins") or {}
    default_margin = int(style.get("margin_v", 420))

    def speaker_at(t: float) -> str | None:
        if not turns:
            return None
        who = None
        for turn_t, name in turns:
            if turn_t <= t + 1e-9:
                who = name
            else:
                break
        return who

    # Cards are grouped within a speaker's run, never across a change. A
    # card holding the end of one person's sentence and the start of the
    # other's would have to sit in one slot or the other and would be wrong
    # beside whichever it chose.
    runs: list[list[Word]] = []
    for word in words:
        who = speaker_at(word.t - timeline_offset_s)
        if runs and speaker_at(runs[-1][0].t - timeline_offset_s) == who:
            runs[-1].append(word)
        else:
            runs.append([word])

    max_words = style.get("max_words_per_card")
    out: list[dict[str, Any]] = []
    for run in runs:
        slot = speaker_at(run[0].t - timeline_offset_s)
        marginv = int(slot_margins.get(slot or "", default_margin))
        for g in group_words(run, max_chars, max_lines, max_words):
            # CONTENT_SPEC §9: the audio ships as recorded, every text
            # surface is censored.
            tokens = [censor(w.w.strip()) for w in g]
            if upper:
                tokens = [t.upper() for t in tokens]
            line_map = _wrap(tokens, max_chars)
            lines = [" ".join(tokens[j] for j in line) for line in line_map]
            out.append({
                "words": [(round(w.t - timeline_offset_s, 3), w.w) for w in g],
                "tokens": tokens,
                "lines": lines,
                "text": " ".join(tokens),
                "margin_v": marginv,
                "slot": slot,
                "start_s": round(g[0].t - timeline_offset_s, 3),
                "end_s": round(g[-1].t - timeline_offset_s + 0.45, 3),
            })
    return out


def build_ass(
    words: list[Word],
    timeline_offset_s: float,
    total_duration_s: float,
    style: dict[str, Any],
    end_card: dict[str, Any] | None,
    out_path: Path,
    turns: list[tuple[float, str]] | None = None,
) -> Path:
    """Burned-in caption cards, in one of four treatments.

    `style["animation"]` picks the treatment. The mechanism for the animated
    ones is not invented here — it is what every current generator ships:
    a static card with the active word carrying `\\fscx/\\fscy` inside a `\\t()`,
    anchored by the style rather than by `\\move`. Checked against
    nicolaigaina/ai-video-captions (`backend/subtitles.py`, pushed 2026-03-27),
    sebetancurch/auto-caption (`autocaption/ass_builder.py`, 2026-07-17) and
    kperreau/wordsubgen (`generator.go`). None of the three uses `\\move`.

      plain      one event per card, no per-word treatment, short fade in/out.
      pop        card re-rendered per word, active word scales 112 -> 100 over
                 70ms and stays white. Motion without colour.
      pop_color  as pop, plus the active word recoloured. The mainstream 2026
                 look.
      highlight  colour change only, no motion. The original behaviour, kept so
                 old renders stay reproducible.

    The cards themselves come from caption_cards() — the legacy grouping —
    so what this draws is exactly what the planner recorded.

    timeline_offset_s converts absolute source timestamps into output-clip time.
    """
    max_chars = style.get("max_chars_per_line", 22)
    primary = style.get("primary_color", "&H00FFFFFF")
    highlight = style.get("highlight_color", "&H0000D7FF")

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{style.get('font', 'Arial Black')},{style.get('font_size', 74)},{primary},{primary},{style.get('outline_color', '&H00000000')},&H80000000,-1,0,0,0,100,100,0,0,1,{style.get('outline', 5)},{style.get('shadow', 2)},2,60,60,{style.get('margin_v', 420)},1
Style: Card,{style.get('font', 'Arial Black')},64,{highlight},{highlight},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    anim = style.get("animation", "highlight")
    pop_scale = int(style.get("pop_scale", 112))
    pop_ms = int(style.get("pop_ms", 70))
    card_fade_ms = int(style.get("card_fade_ms", 80))

    def active(token: str) -> str:
        """The active word's markup for the chosen treatment."""
        if anim == "pop":
            return (f"{{\\fscx{pop_scale}\\fscy{pop_scale}"
                    f"\\t(0,{pop_ms},\\fscx100\\fscy100)}}{token}{{\\r}}")
        if anim == "pop_color":
            return (f"{{\\c{highlight}\\fscx{pop_scale}\\fscy{pop_scale}"
                    f"\\t(0,{pop_ms},\\fscx100\\fscy100)}}{token}{{\\r}}")
        return f"{{\\c{highlight}}}{token}{{\\c{primary}}}"

    def card_prefix(is_first_event: bool) -> str:
        """Scale applied to the entire card, once, as it appears."""
        if anim != "card_punch" or not is_first_event:
            return ""
        return (f"{{\\fscx{pop_scale}\\fscy{pop_scale}"
                f"\\t(0,{pop_ms},\\fscx100\\fscy100)}}")

    cards = caption_cards(words, timeline_offset_s, style, turns)

    timed: list[tuple[float, float, str, int]] = []
    for card in cards:
        tokens = card["tokens"]
        marginv = card["margin_v"]
        group = card["words"]                       # [(output_t, token)]
        line_map = _wrap(tokens, max_chars)
        plain_text = "\\N".join(
            " ".join(tokens[j] for j in line) for line in line_map
        )

        if anim == "plain":
            start = group[0][0]
            end = group[-1][0] + 0.45
            if end > 0 and start < total_duration_s:
                start = max(0.0, start)
                end = min(total_duration_s, max(end, start + 0.05))
                fade = f"{{\\fad({card_fade_ms},{card_fade_ms})}}" if card_fade_ms else ""
                timed.append((start, end, fade + plain_text, marginv))
            continue

        for i, (word_t, _tok) in enumerate(group):
            start = word_t
            end = group[i + 1][0] if i + 1 < len(group) else start + 0.45
            if end <= 0 or start >= total_duration_s:
                continue
            start = max(0.0, start)
            end = min(total_duration_s, max(end, start + 0.05))

            rendered_lines = []
            for line in line_map:
                parts = [
                    active(tokens[j]) if j == i else tokens[j] for j in line
                ]
                rendered_lines.append(" ".join(parts))
            timed.append((start, end,
                          card_prefix(i == 0) + "\\N".join(rendered_lines),
                          marginv))

    # A card's last word had no successor to end against, so it ran for a flat
    # 0.45s — straight over the start of the next card. libass does not discard
    # a collision, it stacks it. Clamping every event against its successor is
    # the general fix.
    timed.sort(key=lambda e: e[0])
    events: list[str] = []
    for i, (start, end, text, marginv) in enumerate(timed):
        if i + 1 < len(timed):
            end = min(end, timed[i + 1][0])
        if end - start < 0.02:
            continue
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Main,,0,0,"
            f"{marginv},,{text}"
        )

    if end_card and end_card.get("enabled"):
        card_len = float(end_card.get("duration_s", 2.0))
        card_start = max(0.0, total_duration_s - card_len)
        events.append(
            f"Dialogue: 1,{_ass_time(card_start)},{_ass_time(total_duration_s)},"
            f"Card,,0,0,0,,{end_card.get('text', 'FULL CASE IN DESCRIPTION')}"
        )

    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


_FONT_SCALE_CACHE: dict[str, float] = {}


def ass_font_scale(font: str) -> float:
    """libass (like VSFilter) treats the ASS Fontsize as the font's CELL
    height — OS/2 usWinAscent + usWinDescent — not the em size, so a face
    is rendered at em = Fontsize / ((winAscent + winDescent) / unitsPerEm).
    For Anton that factor is 1.7334: "Fontsize 84" rendered as a 48 px em
    (measured 2026-09-06: cap height 42 px, ink widths 0.577 x the PIL
    widths the planner measured — which is also why the captions sat left
    of centre). The planner measures widths in em pixels; this factor turns
    the intended em into the Fontsize libass needs. 1.0 when there is no
    font file; a file that cannot be parsed raises (it used to read as 1.0
    and mis-size every caption without a word)."""
    if font in _FONT_SCALE_CACHE:
        return _FONT_SCALE_CACHE[font]
    import struct
    fonts_dir = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    k = 1.0
    for cand in (fonts_dir / f"{font}-Regular.ttf", fonts_dir / f"{font}.ttf", fonts_dir / f"{font}-Var.ttf"):
        if not cand.exists():
            continue
        data = cand.read_bytes()
        num = struct.unpack(">H", data[4:6])[0]
        tables = {}
        for i in range(num):
            off = 12 + 16 * i
            tag = data[off:off + 4].decode("latin-1")
            toff, tlen = struct.unpack(">II", data[off + 8:off + 16])
            tables[tag] = toff
        upem = struct.unpack(">H", data[tables["head"] + 18:tables["head"] + 20])[0]
        os2 = tables["OS/2"]
        win_asc, win_desc = struct.unpack(">HH", data[os2 + 74:os2 + 78])
        if upem and (win_asc + win_desc):
            k = (win_asc + win_desc) / float(upem)
        else:
            h = tables["hhea"]
            asc, desc = struct.unpack(">hh", data[h + 4:h + 8])
            k = (asc - desc) / float(upem)
        break
    _FONT_SCALE_CACHE[font] = k
    return k


def _pill_path(w: float, h: float) -> str:
    """An ASS drawing of a w x h rounded pill (radius h/2), origin top-left."""
    r = h / 2.0
    k = 0.5523 * r
    f = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")  # noqa: E731
    return (f"m {f(r)} 0 l {f(w - r)} 0 b {f(w - r + k)} 0 {f(w)} {f(r - k)} {f(w)} {f(r)} "
            f"b {f(w)} {f(r + k)} {f(w - r + k)} {f(h)} {f(w - r)} {f(h)} l {f(r)} {f(h)} "
            f"b {f(r - k)} {f(h)} 0 {f(r + k)} 0 {f(r)} b 0 {f(r - k)} {f(r - k)} 0 {f(r)} 0")


SEAM_SPEAKERS = ("other", "unknown")


def _seam_or_primary(card: dict[str, Any], style: dict[str, Any], sided: bool, primary: str) -> str:
    """A card's fill colour. spec/SPEC.md section 4: anyone who is not Boyd or the defendant is "other" and is
    captioned in grey on the seam. In a sided layout that was decided by the card's side only, so with every
    card centred (glide) counsel rendered white like Boyd (burrito run 5, 2026-10-07); the speaker decides too."""
    seam = str(style.get("seam_color") or "")
    if not seam:
        return primary
    if str(card.get("speaker") or "") in SEAM_SPEAKERS:
        return seam
    return seam if sided and str(card.get("side") or "center") == "center" else primary


def _ass_seconds_of(t: str) -> float:
    """H:MM:SS.cc (an .ass time string) back to seconds."""
    h, m, sec = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def smart_card_events(c: dict[str, Any], style: dict[str, Any], total_duration_s: float, fill: str,
                      primary: str, active: str, lag: float, tag_until: float | None = None) -> list[str]:
    """CAPTIONS 2.0 (style "smart", captions.smart_pass) karaoke events of one
    card. The same timing contract as the classic karaoke card - the whole
    card from its first spoken word (+ reveal_lag_s), the current word red,
    one state per word, the card gone at clear_s - plus:

      lines      the punch phrase ~1.4x on its own line under the words before
                 it, the words after it continuing at plain size on the same
                 baseline (captions.smart_lines); every line \\an5-anchored at
                 captions.smart_geometry's position, unspoken words laid out
                 but never drawn earlier than the classic card draws them;
      punch      white until spoken, then red with a soft red glow (layer 0,
                 blurred border, fill transparent), and it stays red;
      pop        the word being spoken is drawn on its own (layer 2) at its own
                 centre and baseline, scaled 100 -> peak -> 100 %, while its
                 slot in the line stays laid out but invisible - a pop never
                 re-lays out the line: the rail's pop_peak / pop_ms for a normal
                 word, loudness.loud_pop_peak / loud_pop_ms for a shouted one,
                 none for a quiet one (a punch word always pops);
      tag        the speaker pill over the first card of a turn, from the
                 card's first word for speaker_tag.hold_s, fading out, never
                 past `tag_until` (the end of the turn). \\pos comes before \\an
                 in its events: a tag is not a caption word.
    """
    from . import captions as _cap
    cfg = _cap.smart_cfg(style)
    geo = _cap.smart_geometry(c, cfg)
    pc, tc = cfg["punch"], cfg["speaker_tag"]
    kf = ass_font_scale(str(style.get("font", "Anton")))
    E = float(style.get("font_size", 96))
    toks = list(c["tokens"])
    sm = c.get("smart") or {}
    pr = sm.get("punch")
    in_punch = (lambda j: bool(pr) and int(pr[0]) <= j < int(pr[1]))  # noqa: E731
    lines = geo["lines"]
    line_of = {}
    for li, ln in enumerate(lines):
        for j in range(int(ln["k0"]), int(ln["k1"])):
            line_of[j] = li

    def em_of(j: int) -> float:
        ln = lines[line_of[j]]
        return float(ln["ems"][j - int(ln["k0"])])

    def fs(em: float) -> str:
        return f"\\fs{round(em * kf, 1):g}"

    # (start, end, text, token index) - multi-word tokens split as the classic card does
    timed: list[tuple[float, float, str, int]] = []
    for j, token in enumerate(toks):
        start = float(c["words"][j][0]) + lag
        end = (float(c["words"][j + 1][0]) + lag) if j + 1 < len(toks) else float(c["clear_s"]) + lag
        parts = token.split()                # "ALL RIGHT.": no pop (captions.pop_plan)
        for q, part in enumerate(parts):
            timed.append((start + (end - start) * q / len(parts), start + (end - start) * (q + 1) / len(parts),
                          part, j))
    rise_frac = float(style.get("pop_rise_ms", 55)) / max(1.0, float(style.get("pop_ms", 110)))
    ease_rise = float(style.get("ease_rise", 0.6))
    ease_settle = float(style.get("ease_settle", 1.3))
    tint = f"{{\\c{fill}}}" if fill != primary else ""

    def words_of(li: int, render) -> str:
        """The line's words through `render(q, word, j)`, with an \\fs switch
        before every word whose size differs from the one before it, and each
        space between two words widened by its \\fscx (the reserved pop room,
        captions.line_layout)."""
        ln = lines[li]
        scales = list(ln.get("space_scale") or [])
        out, cur, prev = "", E, None
        for q, (_a, _b, word, j) in enumerate(timed):
            if line_of[j] != li:
                continue
            if prev is not None:
                k = prev - int(ln["k0"])
                sc = scales[k] if j != prev and k < len(scales) else 100.0
                out += " " if sc == 100.0 else f"{{\\fscx{sc:g}}} {{\\fscx100}}"
            size = "" if em_of(j) == cur else f"{{{fs(em_of(j))}}}"
            cur = em_of(j)
            out += size + render(q, word, j)
            prev = j
        return out

    def head(li: int) -> str:
        ln = lines[li]
        return f"{{\\an5\\pos({int(round(ln['x']))},{int(round(ln['y']))})}}"

    events: list[str] = []
    tg = geo.get("tag")
    if tg:
        t0 = max(0.0, float(c["words"][0][0]) + lag)
        t1 = t0 + float(tc["hold_s"]) + float(tc["fade_ms"]) / 1000.0
        if tag_until is not None:
            t1 = min(t1, float(tag_until))
        t1 = min(t1, float(total_duration_s))
        if _ass_time_up(t1) > _ass_time_up(t0):
            x0, y0, x1, y1 = tg["box"]
            fade = int(tc["fade_ms"])
            kt = ass_font_scale(str(tc["font"]))
            events.append(f"Dialogue: 1,{_ass_time_up(t0)},{_ass_time_up(t1)},Rail,,0,0,0,,"
                          f"{{\\pos({int(round(x0))},{int(round(y0))})\\an7\\bord0\\shad0\\1c{tc['box_color']}"
                          f"\\1a{tc['box_alpha']}\\fad(0,{fade})\\p1}}{_pill_path(x1 - x0, y1 - y0)}{{\\p0}}")
            events.append(f"Dialogue: 2,{_ass_time_up(t0)},{_ass_time_up(t1)},Rail,,0,0,0,,"
                          f"{{\\pos({int(round(tg['x']))},{int(round(tg['y']))})\\an5\\fn{tc['font']}\\b1"
                          f"\\fs{round(float(tc['font_size']) * kt, 1):g}\\bord0\\shad0\\1c{tc['color']}"
                          f"\\fad(0,{fade})}}{tg['text']}")
    glow_restore = f"\\1a&HFF&\\3a{pc['glow_alpha']}"
    # GLIDE (rail motion "glide", Nathan 2026-10-05, picked from three prototypes): the whole line arrives as ONE
    # piece - fades in over 120 ms, rises 36 px and grows 92 -> 100 % with an ease-out over 260 ms - the red slides
    # onto each word as it is said and off the word before, and the line leaves fading and shrinking 10 % over
    # 100 ms. No per-word pops ("I don't like how they keep popping up").
    glide = str(style.get("motion") or "") == "glide"
    n_timed = len(timed)
    # Fades are a small part of a card's life: on fast speech a 120 ms fade-in and a 100 ms fade-out
    # covered most of a 0.3-0.5 s card, which sampled as washed out (target run 2, 2026-10-07).
    card_ms = max(1, int(round((max(e for _s, e, _w, _j in timed) - min(s for s, _e, _w, _j in timed)) * 1000))) \
        if timed else 1
    f_in, f_out = min(120, card_ms // 8), min(100, card_ms // 8)

    def motion(ln: dict[str, Any], i: int, ta: str, tb: str) -> str:
        x, y = int(round(ln["x"])), int(round(ln["y"]))
        dur = max(1, int(round((_ass_seconds_of(tb) - _ass_seconds_of(ta)) * 1000)))
        if i == 0:
            out = (f"\\an5\\move({x},{y + 36},{x},{y},0,{min(260, dur)})\\fscx92\\fscy92"
                   f"\\t(0,{min(260, dur)},0.45,\\fscx100\\fscy100)")
        else:
            out = f"\\an5\\pos({x},{y})"
        fin = min(f_out, dur) if i == n_timed - 1 else 0
        if i == 0 or fin:
            out += f"\\fad({min(f_in, dur) if i == 0 else 0},{fin})"
        if fin:
            out += f"\\t({max(0, dur - fin)},{dur},\\fscx90\\fscy90)"
        return out
    for i, (start, end, word, j) in enumerate(timed):
        start, end = max(0.0, start), min(float(total_duration_s), end)
        if _ass_time_up(end) <= _ass_time_up(start) or end <= start:
            continue
        # the pop the line reserved room for (captions.smart_lines: a line that
        # could not afford a pop inside safe_width gave it up)
        lnj = lines[line_of[j]]
        peak = float(lnj["peaks"][j - int(lnj["k0"])])
        dur = float(lnj["pop_ms"][j - int(lnj["k0"])])
        # One state per word, as the classic card: splitting at the pop's end
        # would add a "new" state mid-word (the reveal gate reads every event
        # start as a mark - 132.35 s on the poll-worker Short).
        popping = peak > 100 and dur > 0 and not glide
        ta, tb = _ass_time_up(start), _ass_time_up(end)
        li = line_of[j]
        for lk in range(len(lines)):
            if pr and lines[lk]["punch"] and any(q <= i and in_punch(jq) for q, (*_r, jq) in enumerate(timed)):
                glow = words_of(lk, lambda q, w, jq: w if q <= i and in_punch(jq)
                                else f"{{\\alpha&HFF&}}{w}{{{glow_restore}}}")
                ln = lines[lk]
                events.append(f"Dialogue: 0,{ta},{tb},Rail,,0,0,0,,"
                              f"{{{motion(ln, i, ta, tb)}"
                              f"\\1a&HFF&\\3c{pc['glow_color']}\\3a{pc['glow_alpha']}\\bord{pc['glow_bord']}"
                              f"\\blur{pc['glow_blur']}\\shad0}}{glow}")

            def draw(q: int, w: str, jq: int) -> str:
                if q == i:
                    if glide:        # the red slides on over 90 ms
                        return f"{{\\c{fill}\\t(0,90,\\c{active})}}{w}{{\\c{fill}}}"
                    return (f"{{\\alpha&HFF&}}{w}{{\\alpha&H00&}}" if popping
                            else f"{{\\c{active}}}{w}{{\\c{fill}}}")
                if q < i and in_punch(jq):
                    return f"{{\\c{pc['color']}}}{w}{{\\c{fill}}}"
                if glide and q == i - 1:   # ... and off the word just said over 150 ms
                    return f"{{\\c{active}\\t(0,150,\\c{fill})}}{w}{{\\c{fill}}}"
                return w
            hd = f"{{{motion(lines[lk], i, ta, tb)}}}" if glide else head(lk)
            events.append(f"Dialogue: 1,{ta},{tb},Rail,,0,0,0,,{hd}{tint}{words_of(lk, draw)}")
        if popping:
            ms = max(1, int(round(min(end - start, dur / 1000.0) * 1000)))
            rise = max(1, int(round(ms * rise_frac)))
            ln = lines[li]
            k = j - int(ln["k0"])
            size = fs(em_of(j)) if em_of(j) != E else ""
            events.append(f"Dialogue: 2,{ta},{tb},Rail,,0,0,0,,"
                          f"{{\\an5\\pos({int(round(ln['word_cx'][k]))},{int(round(ln['word_y'][k]))}){size}"
                          f"\\t(0,{rise},{ease_rise:g},\\fscx{peak:g}\\fscy{peak:g})"
                          f"\\t({rise},{ms},{ease_settle:g},\\fscx100\\fscy100)}}{{\\c{active}}}{word}{{\\r}}")
    return events


def pop_overlap_check(cards: Sequence[dict[str, Any]], style: dict[str, Any], work_dir: Path,
                      only_loud: bool = True, w: int = 1080, h: int = 1920) -> dict[str, Any]:
    """MEASURED: a popped word never touches its neighbours (integrator
    2026-10-05, the shouted WALKED read IWALKEDAWAY at its peak). For every
    popping word of every smart card (only the shouted ones by default): the
    word alone, frozen at its peak scale, and the rest of its card in the same
    state (its own slot invisible) are rendered with libass on a mid-grey
    canvas, so the black outline counts as ink; the two ink masks must not
    intersect. `clearance_px` is the smallest distance from the popped word's
    ink to any other caption ink. Returns {ok, checked, rows, worst}."""
    import cv2
    import numpy as np
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    primary = style.get("primary_color", "&H00FFFFFF")
    active = style.get("active_color", "&H003FD2FF")
    sided = any(str(c.get("side") or "center") != "center" for c in cards)
    seam_fill = str(style.get("seam_color") or "") if sided else ""
    pop_re = re.compile(r"\\t\([^)]*\)")
    slots: list[tuple[dict[str, Any], list[str], list[str]]] = []
    for k, c in enumerate(cards):
        sm = c.get("smart")
        if not sm or not c.get("words"):
            continue
        fill = _seam_or_primary(c, style, sided, primary)
        events = smart_card_events(c, style, 1e6, fill, primary, active, 0.0)
        by_start: dict[str, list[str]] = {}
        for e in events:
            by_start.setdefault(e.split(",")[1], []).append(e)
        for ln in sm.get("lines") or []:
            for jj, peak in enumerate(ln.get("peaks") or []):
                j = int(ln["k0"]) + jj
                level = (sm.get("level") or [0] * len(c["tokens"]))[j]
                if peak <= 100 or (only_loud and int(level) <= 0):
                    continue
                state = by_start.get(_ass_time_up(float(c["words"][j][0])), [])
                pops = [e for e in state if e.startswith("Dialogue: 2,") and "\\t(" in e]
                rest = [e for e in state if e.startswith("Dialogue: 1,") and e.split(",", 9)[9].startswith("{\\an5")]
                if not pops:
                    continue
                frozen = pop_re.sub("", pops[0].split(",", 9)[9]).replace(
                    "}{\\c", f"\\fscx{peak:g}\\fscy{peak:g}}}{{\\c", 1)
                slots.append(({"card": k, "word": c["tokens"][j], "peak": peak, "level": int(level)},
                              [frozen], [e.split(",", 9)[9] for e in rest]))
    rows: list[dict[str, Any]] = []
    if not slots:
        return {"ok": True, "checked": 0, "rows": rows, "worst": None}
    font = style.get("font", "Anton")
    size_ass = round(int(style.get("font_size", 96)) * ass_font_scale(str(font)), 1)
    header = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n"
              "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
              "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
              "MarginL, MarginR, MarginV, Encoding\n"
              f"Style: Rail,{font},{size_ass},{primary},{primary},{style.get('outline_color', '&H00000000')},"
              f"&H80000000,-1,0,0,0,100,100,0,0,1,{style.get('outline', 6)},{style.get('shadow', 2)},4,0,0,0,1\n\n"
              "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    fonts_dir = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    rel = ffmpeg_fonts_dir(fonts_dir, work_dir)
    masks = {}
    for name, idx in (("pop", 1), ("rest", 2)):
        lines = [f"Dialogue: 0,{_ass_time(float(n))},{_ass_time(n + 1.0)},Rail,,0,0,0,,{t}"
                 for n, slot in enumerate(slots) for t in slot[idx]]
        ass = work_dir / f"pop_check_{name}.ass"
        ass.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x808080:s={w}x{h}:r=2:d={len(slots)}",
             "-vf", f"ass={ass.name}:fontsdir='{rel}'", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, cwd=work_dir)
        if proc.returncode != 0:
            raise RuntimeError("pop overlap render failed: " + proc.stderr.decode("utf-8", "replace")[-300:])
        buf = np.frombuffer(proc.stdout, dtype=np.uint8)
        frames = buf[: (len(buf) // (w * h * 3)) * w * h * 3].reshape(-1, h, w, 3)
        masks[name] = [np.abs(frames[2 * n + 1].astype(np.int16) - 128).max(axis=2) > 40
                       for n in range(len(slots))]       # the second frame of each 1 s slot (t = n + 0.5)
    for n, (info, _p, _r) in enumerate(slots):
        pop, rest = masks["pop"][n], masks["rest"][n]
        overlap = int((pop & rest).sum())
        dist = cv2.distanceTransform((~rest).astype(np.uint8), cv2.DIST_L2, 3)
        clear = float(dist[pop].min()) if pop.any() and rest.any() else None
        rows.append(dict(info, overlap_px=overlap, clearance_px=None if clear is None else round(clear, 1),
                         ok=overlap == 0))
    worst = min(rows, key=lambda r: (r["clearance_px"] if r["clearance_px"] is not None else 1e9))
    return {"ok": all(r["ok"] for r in rows), "checked": len(rows), "rows": rows, "worst": worst}


def build_rail_ass(
    cards: Sequence[dict[str, Any]],
    style: dict[str, Any],
    total_duration_s: float,
    out_path: Path,
) -> Path:
    """KINETIC captions on the DIVIDER RAIL (SHORTS_EDITOR_V2, 2026-09-06).

    One phrase at a time, one line, built in 1–3 natural CHUNKS as it is
    spoken (captions.plan_captions decides the phrases, the display cleanup
    and the reveal chunks). Each reveal is one Dialogue event whose text is
    the words revealed so far: the earlier chunks white and unmoving, the
    newest chunk in the active colour with one short pop-in (pop_from →
    pop_peak → 100 % over pop_ms).

    Why the phrase is LEFT-anchored: with a centred anchor every change of
    width — a new word, the pop — re-centres the whole line and the earlier
    words slide (measured 33 px on short_v3_slots.mp4). So each phrase is
    placed at `\\an4\\pos(x_left, rail_y)` with x_left = rail_x − width/2 of
    the COMPLETED phrase (width measured with the font file), and words
    only ever appear to the right of what is already there; the finished
    phrase sits centred on the rail. A phrase clears at its `clear_s`; a new
    speaker's phrase starts from empty by construction.

    mode "static" draws each phrase whole (the fallback). Mode "karaoke"
    (spec/SPEC.md §4, 2026-09-28) draws ONLY the words whose start has
    passed: the current word red, the earlier ones white, the words not yet
    spoken laid out but invisible ({\\alpha&HFF&}) so the line never shifts.
    It used to draw the whole card on every event - 160 of 198 Valdez words
    were readable before they were said.

    Speaker side (spec §4): a card whose `side` is "above" (the defendant)
    is bottom-anchored just above the split, "below" (Boyd) top-anchored just
    below it, "center" (unattributed) straddles the seam as before.
    No boxes, no fade; the end card is its own stage (cta.end_card_*).
    """
    font = style.get("font", "Anton")
    size = int(style.get("font_size", 96))
    size_ass = round(size * ass_font_scale(str(font)), 1)      # em px -> libass Fontsize (see ass_font_scale)
    primary = style.get("primary_color", "&H00FFFFFF")
    active = style.get("active_color", "&H003FD2FF")
    outline_color = style.get("outline_color", "&H00000000")
    outline = style.get("outline", 6)
    shadow = style.get("shadow", 2)
    rail_x = int(style.get("rail_x", 540))
    # the anchor line is the divider; rail_y_offset (set by the calibration
    # from a measurement) centres the ink block on it — one value for all
    rail_y = int(round(int(style.get("rail_y", 960)) + float(style.get("rail_y_offset", 0.0))))
    mode = str(style.get("mode", "kinetic")).lower()
    speaker_colors = dict(style.get("speaker_colors") or {})
    pop_ms = int(style.get("pop_ms", 110))
    pop_from = int(style.get("pop_from", 92))
    pop_peak = int(style.get("pop_peak", 106))
    rise = int(style.get("pop_rise_ms", max(20, int(pop_ms * 0.5))))
    fade_ms = int(style.get("pop_fade_ms", 60))
    ease_rise = float(style.get("ease_rise", 0.6))
    ease_settle = float(style.get("ease_settle", 1.3))
    ease_fade = float(style.get("ease_fade", 0.7))

    header = f"""[Script Info]
ScriptType: v4.00+
; Rail captions: em {size} px rendered as Fontsize {size_ass} (libass Fontsize = winAscent + winDescent)
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Rail,{font},{size_ass},{primary},{primary},{outline_color},&H80000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},4,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # The new chunk's entrance (visual polish 2026-09-06): scale 92 % ->
    # 106 % over pop_rise_ms with an ease-out (\t accel 0.6), then 106 % ->
    # 100 % with an ease-in (accel 1.3) — one smooth overshoot, no bounce —
    # while its opacity rises 0 -> 100 % over pop_fade_ms (accel 0.7). Only
    # the chunk inside this override block animates; the words before it are
    # plain text at the same origin and never move.
    pop_tag = (f"\\fscx{pop_from}\\fscy{pop_from}\\alpha&HFF&"
               + (f"\\t(0,{fade_ms},{ease_fade:g},\\alpha&H00&)" if fade_ms > 0 else "\\alpha&H00&")
               + f"\\t(0,{rise},{ease_rise:g},\\fscx{pop_peak}\\fscy{pop_peak})"
               f"\\t({rise},{pop_ms},{ease_settle:g},\\fscx100\\fscy100)")
    lag = float(style.get("reveal_lag_s", 0.0) or 0.0)
    gap = int(style.get("side_gap_px", 16))
    # In a sided layout a seam card is a speaker in neither tile (counsel,
    # clerk, probation): drawn in the neutral seam colour so it never reads
    # as Boyd's or the defendant's line. The active word stays red.
    sided = any(str(c.get("side") or "center") != "center" for c in cards)
    seam_fill = str(style.get("seam_color") or "") if sided else ""
    events: list[str] = []
    # CAPTIONS 2.0: style "smart" cards (captions.smart_pass) draw through
    # smart_card_events; a speaker tag lasts at most until the turn ends.
    smart = mode == "karaoke" and str(style.get("style", "classic")).lower() == "smart"
    turn_end: dict[int, float] = {}
    if smart:
        for k in range(len(cards) - 1, -1, -1):
            nxt = cards[k + 1] if k + 1 < len(cards) else None
            same = nxt is not None and str(nxt.get("speaker")) == str(cards[k].get("speaker"))
            turn_end[k] = turn_end[k + 1] if same else float(cards[k]["clear_s"]) + lag
    for k_card, c in enumerate(cards):
        fill = _seam_or_primary(c, style, sided, primary)
        toks = list(c["tokens"])
        # the origin of the COMPLETED phrase, centred on its visual box
        # (captions.caption_origin, calibrated by calibrate_caption_positions);
        # every reveal state of the phrase uses it
        if c.get("x_left") is not None:
            x_left = int(c["x_left"])
        else:
            x_left = int(round(rail_x - float(c.get("width_px", 0.0)) / 2.0))
        side = str(c.get("side") or "center")
        base_y = int(round(int(style.get("rail_y", 960))))
        if side == "above":
            pos = f"{{\\an1\\pos({x_left},{base_y - gap})}}"
        elif side == "below":
            # y_top: moved under her face (layout.boyd_captions_off_face)
            pos = f"{{\\an7\\pos({x_left},{int(c.get('y_top', base_y + gap))})}}"
        else:
            pos = f"{{\\an4\\pos({x_left},{rail_y})}}"
        if smart and c.get("smart"):
            events += smart_card_events(c, style, total_duration_s, fill, primary, active, lag,
                                        turn_end.get(k_card))
            continue
        if mode == "karaoke":
            # The card's word timings and completed phrase origin. A few
            # source tokens contain multiple words (e.g. "All right."); divide
            # only those token intervals, without changing the edit.
            timed: list[tuple[float, float, str]] = []
            for i, token in enumerate(toks):
                start = float(c["words"][i][0]) + lag
                end = (float(c["words"][i + 1][0]) + lag) if i + 1 < len(toks) else float(c["clear_s"]) + lag
                parts = token.split()
                for j, part in enumerate(parts):
                    timed.append((start + (end - start) * j / len(parts),
                                  start + (end - start) * (j + 1) / len(parts), part))
            for i, (start, end, _token) in enumerate(timed):
                start, end = max(0.0, start), min(float(total_duration_s), end)
                if _ass_time_up(end) <= _ass_time_up(start) or end <= start:
                    continue
                # Nathan 2026-09-28: "the line should already have everything
                # then red on just the word theyre currently saying". The whole
                # card shows from its FIRST spoken word (never before); only the
                # current word is red.
                if str(style.get("motion") or "") == "glide":
                    # glide (Nathan 2026-10-05): the line rises and fades in once, the red slides on (90 ms) and
                    # off the word before (150 ms), the line fades out over its last 100 ms
                    text = " ".join(f"{{\\c{fill}\\t(0,90,\\c{active})}}{word}{{\\c{fill}}}" if j == i
                                    else (f"{{\\c{active}\\t(0,150,\\c{fill})}}{word}{{\\c{fill}}}" if j == i - 1
                                          else word)
                                    for j, (_a, _b, word) in enumerate(timed))
                    ms = max(1, int(round((_ass_seconds_of(_ass_time_up(end))
                                           - _ass_seconds_of(_ass_time_up(start))) * 1000)))
                    m = re.match(r"\{\\(an\d)\\pos\((-?\d+),(-?\d+)\)\}", pos)
                    head = pos
                    if m and i == 0:
                        an, px, py = m.group(1), int(m.group(2)), int(m.group(3))
                        span_ms = int(round((float(timed[-1][1]) - float(timed[0][0])) * 1000))
                        head = (f"{{\\{an}\\move({px},{py + 36},{px},{py},0,{min(260, ms)})"
                                f"\\fad({min(120, ms, span_ms // 8)},{min(100, span_ms // 8) if i == len(timed) - 1 else 0})}}")
                    elif i == len(timed) - 1:
                        span_ms = int(round((float(timed[-1][1]) - float(timed[0][0])) * 1000))
                        head = pos[:-1] + f"\\fad(0,{min(100, span_ms // 8)})}}"
                else:
                    text = " ".join(f"{{\\c{active}}}{word}{{\\c{fill}}}" if j == i else word
                                    for j, (_a, _b, word) in enumerate(timed))
                    head = pos
                tint = f"{{\\c{fill}}}" if fill != primary else ""
                events.append(f"Dialogue: 0,{_ass_time_up(start)},{_ass_time_up(end)},Rail,,0,0,0,,{head}{tint}{text}")
            continue
        if mode == "static":
            start = max(0.0, float(c["start_s"]))
            end = min(float(total_duration_s), float(c["clear_s"]))
            if end - start >= 0.05:
                speaker_color = speaker_colors.get(str(c.get("speaker") or ""))
                color = f"{{\\c{speaker_color}}}" if speaker_color else ""
                events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Rail,,0,0,0,,{pos}{color}{' '.join(toks)}")
            continue
        for ev in c["events"]:
            start = max(0.0, float(ev["t"]))
            end = min(float(total_duration_s), float(ev["end"]))
            if end - start < 0.02:
                continue
            la, lb = int(ev["new_range"][0]), int(ev["new_range"][1])
            before = " ".join(toks[:la])
            newest = f"{{\\c{active}{pop_tag}}}{' '.join(toks[la:lb])}{{\\r}}"
            text = f"{before} {newest}" if before else newest
            events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Rail,,0,0,0,,{pos}{text}")
    out_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out_path


def measure_caption_centering(ass_path: Path, cards: Sequence[dict[str, Any]], style: dict[str, Any],
                              w: int = 1080, h: int = 1920, fps: int = 50) -> list[dict[str, Any]]:
    """MEASURE where each completed phrase actually lands: render the ASS on
    a black canvas with the same libass + fonts the short uses, grab one
    frame per phrase after its last chunk has settled, and take the bounding
    box of the bright (fill) pixels on the rail. Returns per-card
    {index, text, t, ink_left, ink_right, center, error_px} (error = centre −
    rail_x); cards whose life is too short to settle are reported with
    error None."""
    import numpy as np
    rail_x = float(style.get("rail_x", 540))
    rail_y = int(style.get("rail_y", 960))
    pop_s = float(style.get("pop_ms", 110)) / 1000.0
    karaoke = str(style.get("mode", "kinetic")).lower() == "karaoke"
    lag = float(style.get("reveal_lag_s", 0.0) or 0.0)
    # CAPTIONS 2.0: a two-line punch card reaches further from the rail than
    # one line; the pop has to settle before the box is read
    smart = karaoke and str(style.get("style", "classic")).lower() == "smart"
    settle_s = max(float(style.get("pop_ms", 110)),
                   float(((style.get("loudness") or {}).get("loud_pop_ms")) or 180)) / 1000.0 + 0.03
    band_px = 420 if smart else 160
    picks: list[tuple[int, float]] = []
    for k, c in enumerate(cards):
        evs = c.get("events") or []
        if not evs:
            continue
        if karaoke and smart and c.get("smart"):
            # a smart card's last word pops (up to loud_pop_ms): measure once it has settled
            last_t = float(c["words"][-1][0]) + lag
            lvl = ((c["smart"].get("level") or [0])[-1])
            settle = (settle_s if lvl > 0 else 0.05 if lvl < 0 and not c["smart"].get("punch")
                      else float(style.get("pop_ms", 110)) / 1000.0 + 0.03)
            t = min(last_t + settle, float(c["clear_s"]) + lag - 0.03)
            if t < last_t + settle - 0.005:
                continue
        elif karaoke:
            # the completed phrase exists only once its LAST word has started
            last_t = float(c["words"][-1][0]) + lag
            t = min(last_t + 0.05, float(c["clear_s"]) + lag - 0.03)
            if t < last_t + 0.02:
                continue
        else:
            last_t = float(evs[-1]["t"])
            t = min(last_t + pop_s + 0.06, float(c["clear_s"]) - 0.03)
            if t < last_t + pop_s + 0.01:
                continue
        picks.append((k, t))
    out: list[dict[str, Any]] = [{"index": k, "text": c["text"], "t": None, "ink_left": None, "ink_right": None,
                                  "center": None, "error_px": None} for k, c in enumerate(cards)]
    if not picks:
        return out
    frames = sorted({int(round(t * fps)) for _k, t in picks})
    sel = "+".join(f"eq(n\\,{n})" for n in frames)
    fonts_dir = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    rel = ffmpeg_fonts_dir(fonts_dir, ass_path.parent)
    dur = max(t for _k, t in picks) + 0.5
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={fps}:d={dur:.2f}",
         "-vf", f"ass={ass_path.name}:fontsdir='{rel}',select='{sel}'", "-fps_mode", "passthrough",
         "-frames:v", str(len(frames)), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, cwd=ass_path.parent)
    if proc.returncode != 0 or len(proc.stdout) < w * h * 3:
        raise RuntimeError("caption centering measurement failed: " + proc.stderr.decode("utf-8", "replace")[-300:])
    buf = np.frombuffer(proc.stdout, dtype=np.uint8)
    got = len(buf) // (w * h * 3)
    # Red fill is dark in grayscale. Measure all bright colour channels so
    # changing the active word cannot shift the calibrated phrase origin.
    imgs = buf[: got * w * h * 3].reshape(got, h, w, 3).max(axis=3)
    by_frame = {n: imgs[i] for i, n in enumerate(frames[:got])}
    y0, y1 = max(0, rail_y - band_px), min(h, rail_y + band_px)
    for k, t in picks:
        n = int(round(t * fps))
        if n not in by_frame:
            continue
        band = by_frame[n][y0:y1]
        cols = np.where((band > 100).any(axis=0))[0]
        rows = np.where((band > 100).any(axis=1))[0]
        if cols.size == 0:
            continue
        left, right = float(cols[0]), float(cols[-1] + 1)
        top, bottom = float(rows[0] + y0), float(rows[-1] + 1 + y0)
        center = (left + right) / 2.0
        out[k].update({"t": round(t, 3), "ink_left": left, "ink_right": right, "center": round(center, 1),
                       "error_px": round(center - rail_x, 1),
                       "ink_top": top, "ink_bottom": bottom, "center_y": round((top + bottom) / 2.0, 1),
                       "error_y_px": round((top + bottom) / 2.0 - rail_y, 1)})
    return out


def calibrate_caption_positions(cards: Sequence[dict[str, Any]], style: dict[str, Any], total_duration_s: float,
                                ass_path: Path, w: int = 1080, h: int = 1920, tolerance_px: float = 1.0,
                                rounds: int = 2) -> dict[str, Any]:
    """TRUE VISUAL CENTRING (visual polish 2026-09-06). Write the rail ASS
    from the predicted origins, measure each completed phrase's rendered
    ink centre on a black canvas, shift any phrase that is off by more than
    tolerance_px by its measured error (the whole phrase, so no reveal state
    moves relative to another), rewrite, re-measure. Returns
    {predicted_max_error_px, measured_before, measured_after, max_error_px,
    mean_error_px, per_card} and leaves the calibrated ASS at ass_path with
    card["x_left"] / card["center_error_px"] updated in place."""
    build_rail_ass(cards, style, total_duration_s, ass_path)
    before = measure_caption_centering(ass_path, cards, style, w, h)
    summary: dict[str, Any] = {
        "predicted_max_error_px": round(max((abs(float(c.get("predicted_center", 540)) - float(style.get("rail_x", 540)))
                                              for c in cards), default=0.0), 1),
        "measured_before": {"max_error_px": _max_abs(before), "mean_error_px": _mean_abs(before)},
        "rounds": 0,
    }
    current = before
    for _r in range(rounds):
        moved = 0
        for m in current:
            if m["error_px"] is None or abs(m["error_px"]) <= tolerance_px:
                continue
            cards[m["index"]]["x_left"] = int(cards[m["index"]]["x_left"]) - int(round(m["error_px"]))
            moved += 1
        if not moved:
            break
        summary["rounds"] += 1
        build_rail_ass(cards, style, total_duration_s, ass_path)
        current = measure_caption_centering(ass_path, cards, style, w, h)
    # vertical: the ink block (capitals) sits lower in the cell than its
    # middle, so centre the MEAN ink block on the rail with one uniform
    # offset for every phrase (the rail stays one line at one height).
    # Speaker-sided cards (spec §4) are anchored above / below the split on
    # purpose and are NOT pulled back onto it.
    sided = any(str(c.get("side") or "center") != "center" for c in cards)
    ys = [float(m["error_y_px"]) for m in current if m.get("error_y_px") is not None
          and str(cards[m["index"]].get("side") or "center") == "center"]
    y_off = round(sum(ys) / len(ys), 1) if ys else 0.0
    if abs(y_off) > 1.0 and not sided:
        style = dict(style, rail_y_offset=float(style.get("rail_y_offset", 0.0)) - y_off)
        build_rail_ass(cards, style, total_duration_s, ass_path)
        current = measure_caption_centering(ass_path, cards, style, w, h)
    summary["rail_y_offset"] = float(style.get("rail_y_offset", 0.0))
    ys2 = [float(m["error_y_px"]) for m in current if m.get("error_y_px") is not None]
    summary["vertical_error_px"] = {"before": y_off, "after_mean": round(sum(ys2) / len(ys2), 1) if ys2 else 0.0,
                                    "after_max": round(max(abs(v) for v in ys2), 1) if ys2 else 0.0}
    rail = float(style.get("rail_y", 960))
    side_rows = []
    for m in current:
        cards[m["index"]]["center_error_px"] = m["error_px"]
        cards[m["index"]]["measured_center"] = m["center"]
        cards[m["index"]]["center_error_y_px"] = m.get("error_y_px")
        side = str(cards[m["index"]].get("side") or "center")
        if m.get("ink_top") is None:
            continue
        ok = (m["ink_bottom"] <= rail if side == "above" else
              m["ink_top"] >= rail if side == "below" else m["ink_top"] < rail < m["ink_bottom"])
        ok = ok and _side_allowed(cards[m["index"]].get("speaker"), side)
        side_rows.append({"index": m["index"], "side": side, "speaker": cards[m["index"]].get("speaker"),
                          "ink_top": m["ink_top"], "ink_bottom": m["ink_bottom"], "ok": bool(ok)})
    summary["side_check"] = {"measured": len(side_rows), "failed": [r for r in side_rows if not r["ok"]],
                             "ok": bool(side_rows) and all(r["ok"] for r in side_rows)}
    summary["measured_after"] = {"max_error_px": _max_abs(current), "mean_error_px": _mean_abs(current)}
    summary["max_error_px"] = summary["measured_after"]["max_error_px"]
    summary["mean_error_px"] = summary["measured_after"]["mean_error_px"]
    summary["measured_phrases"] = sum(1 for m in current if m["error_px"] is not None)
    summary["per_card"] = current
    return summary


def _side_allowed(speaker: Any, side: str) -> bool:
    """A card may sit on a person's half only if that person is speaking:
    anyone outside the two tiles (counsel, clerk, probation - diarize
    "other") belongs on the seam (crowbar 7.1-13.6 s: counsel's line sat on
    the defendant's half and read as his)."""
    return side == "center" or str(speaker or "") in ("boyd", "defendant")


def _ass_rgb(color: Any) -> tuple[int, int, int] | None:
    """&HAABBGGRR -> (r, g, b); None when unset."""
    m = re.fullmatch(r"&H([0-9A-Fa-f]{2})?([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})&?", str(color or "").strip())
    if not m:
        return None
    b, g, r = (int(v, 16) for v in m.groups()[1:])
    return r, g, b


def side_sample(picks: Sequence[tuple[int, float]], cards: Sequence[dict[str, Any]],
                max_cards: int) -> list[tuple[int, float]]:
    """An even spread of at most `max_cards` picks, plus the first pick of
    every side the spread missed. A plain spread can skip a whole side: on
    2ke8yWbgfnk:5258 it took 14 of the cards and none of the lawyer's seam
    cards, so the gate proved nothing about where his lines were drawn."""
    if len(picks) <= max_cards:
        return list(picks)
    step = len(picks) / float(max_cards)
    spread = [picks[int(i * step)] for i in range(max_cards)]
    have = {str(cards[k].get("side") or "center") for k, _t in spread}
    for k, t in picks:
        side = str(cards[k].get("side") or "center")
        if side not in have:
            spread.append((k, t))
            have.add(side)
    return sorted(spread)


def caption_side_frames(sh_path: Path, ass_path: Path, cards: Sequence[dict[str, Any]], style: dict[str, Any],
                        max_cards: int = 14, w: int = 1080, h: int = 1920, fps: int = 50) -> dict[str, Any]:
    """PER-SPEAKER CAPTION SIDE, measured on the RENDERED FRAMES (spec §4:
    the defendant's captions just above the split, Boyd's just below).

    For a spread of cards, at a moment the whole phrase is drawn: the caption
    layer alone (the same .ass on black, same libass and fonts) gives the ink
    mask; the finished frame is then read at the same instant and the mask
    must be caption-coloured there (white or the red highlight) - proving the
    captions in the file are where the layer says - and the mask's rows must
    sit on the card's side of the seam. Replaces the "captions ON the seam"
    gate, which failed every correctly sided card."""
    import numpy as np
    rail = float(style.get("rail_y", 960))
    lag = float(style.get("reveal_lag_s", 0.0) or 0.0)
    seam = _ass_rgb(style.get("seam_color"))
    seam = None if seam is None else np.array(seam, dtype=np.int16)
    picks: list[tuple[int, float]] = []
    for k, c in enumerate(cards):
        if not c.get("words"):
            continue
        t = float(c["words"][-1][0]) + lag + 0.06
        if str(style.get("motion") or "") == "glide":
            # a glide card rises in over its first 0.26 s, its colours slide for 0.15 s after each word starts and
            # it fades over its last 0.1 s: look at it settled, after the last word's slide, before the exit
            t = min(max(float(c["words"][0][0]) + lag + 0.30,
                        float(c["words"][-1][0]) + lag + 0.20),
                    float(c["clear_s"]) + lag - 0.14)
        if t < float(c["clear_s"]) + lag - 0.03:
            picks.append((k, t))
    picks = side_sample(picks, cards, max_cards)
    rows: list[dict[str, Any]] = []
    if not picks:
        return {"ok": False, "rows": rows, "detail": "no card lives long enough to sample"}
    frames = sorted({int(round(t * fps)) for _k, t in picks})
    sel = "+".join(f"eq(n\\,{n})" for n in frames)
    fonts_dir = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    rel = ffmpeg_fonts_dir(fonts_dir, ass_path.parent)
    dur = max(t for _k, t in picks) + 0.5
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={fps}:d={dur:.2f}",
         "-vf", f"ass={ass_path.name}:fontsdir='{rel}',select='{sel}'", "-fps_mode", "passthrough",
         "-frames:v", str(len(frames)), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, cwd=ass_path.parent)
    if proc.returncode != 0:
        return {"ok": False, "rows": rows, "detail": "caption layer render failed"}
    buf = np.frombuffer(proc.stdout, dtype=np.uint8)
    got = len(buf) // (w * h * 3)
    layer = {n: buf[i * w * h * 3:(i + 1) * w * h * 3].reshape(h, w, 3) for i, n in enumerate(frames[:got])}
    for k, t in picks:
        n = int(round(t * fps))
        if n not in layer:
            continue
        ink = layer[n].max(axis=2) > 100
        ys, xs = np.where(ink)
        if ys.size == 0:
            continue
        fr = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{n / fps:.3f}", "-i", str(sh_path), "-frames:v", "1",
                             "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True)
        if fr.returncode != 0 or len(fr.stdout) < w * h * 3:
            continue
        img = np.frombuffer(fr.stdout[: w * h * 3], dtype=np.uint8).reshape(h, w, 3).astype(np.int16)
        lay = layer[n].astype(np.int16)
        core = ink & (layer[n].min(axis=2) > 200) | (ink & (layer[n][:, :, 0] > 200) & (layer[n][:, :, 1] < 60))
        if seam is not None:                                  # the neutral seam fill (other speakers)
            core = core | (ink & (np.abs(lay - seam).max(axis=2) < 12))
        px = img[core]
        white = (px.min(axis=1) > 185)
        red = (px[:, 0] > 170) & (px[:, 1] < 110) & (px[:, 2] < 110)
        grey = (np.abs(px - seam).max(axis=1) < 45) if seam is not None and px.size else np.zeros(len(px), bool)
        present = float((white | red | grey).mean()) if px.size else 0.0
        side = str(cards[k].get("side") or "center")
        top, bottom = float(ys.min()), float(ys.max() + 1)
        on_side = (bottom <= rail + 1 if side == "above" else top >= rail - 1 if side == "below"
                   else top < rail < bottom) and _side_allowed(cards[k].get("speaker"), side)
        rows.append({"card": k, "t": round(t, 3), "speaker": cards[k].get("speaker"), "side": side,
                     "ink_top": top, "ink_bottom": bottom, "present_frac": round(present, 3),
                     "ok": bool(on_side and present >= 0.6)})
    ok = bool(rows) and all(r["ok"] for r in rows)
    bad = [r for r in rows if not r["ok"]]
    return {"ok": ok, "rows": rows,
            "detail": (f"{len(rows)} card(s) sampled on the rendered frames, every one on its speaker's side"
                       if ok else f"{len(bad)}/{len(rows)} sampled card(s) off their side or missing in the frame")}


def _max_abs(ms: Sequence[dict[str, Any]]) -> float:
    vals = [abs(float(m["error_px"])) for m in ms if m.get("error_px") is not None]
    return round(max(vals), 1) if vals else 0.0


def _mean_abs(ms: Sequence[dict[str, Any]]) -> float:
    vals = [abs(float(m["error_px"])) for m in ms if m.get("error_px") is not None]
    return round(sum(vals) / len(vals), 2) if vals else 0.0


def _gray_frame(path: Path, t: float, vf: str) -> "np.ndarray | None":
    import numpy as np
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1",
         "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    return np.frombuffer(proc.stdout, dtype=np.uint8)


def measure_divider_y(path: Path, t: float, w: int = 1080, h: int = 1920,
                      band: tuple[int, int] = (900, 1020), margin_px: int = 50) -> float | None:
    """The row of the strongest horizontal edge around the expected divider,
    measured on the OUTER columns only (the caption block sits in the
    middle of the frame and would otherwise dominate). None if the frame
    cannot be read."""
    import numpy as np
    lo, hi = band
    buf = _gray_frame(path, t, f"scale={w}:{h}")
    if buf is None or buf.size < w * h:
        return None
    img = buf[: w * h].reshape(h, w).astype(float)
    cols = np.concatenate([img[:, :margin_px], img[:, w - margin_px:]], axis=1)
    diff = np.abs(np.diff(cols, axis=0)).mean(axis=1)       # diff[r] = |row r+1 - row r|
    seg = diff[lo:hi]
    r = int(np.argmax(seg)) + lo
    return float(r + 1)


def visual_qc(
    sh_path: Path,
    plan: dict[str, Any],
    comp: dict[str, Any],
    overlay: dict[str, Any],
    checks: list[dict[str, Any]],
    out_dir: Path,
) -> dict[str, Any]:
    """The review contact sheet and the deterministic composition record for
    ONE short: frames at the opening, the first speaker change, the first
    punch-in, the middle, the payoff and the last frame, tiled into
    visual_qc_contact.jpg; visual_qc.json with the per-frame composition
    data (divider, caption centre, subject anchors, punch scale, overlay
    boxes), the layout checks, and the divider measured on every frame —
    it must sit at the same row on normal and punched frames.

    A vision-capable reviewer can be plugged in later on the same inputs
    (the sheet + this JSON); it is not required for the checks here.
    """
    duration = float(plan.get("duration_s", 0.0))
    segments = plan.get("segments") or []
    focus = plan.get("segment_focus") or []
    punch = plan.get("segment_punch") or []
    offsets: list[float] = []
    acc = 0.0
    for a, b in segments:
        offsets.append(acc)
        acc += float(b) - float(a)

    def out_time(t_src: float) -> float | None:
        for (a, b), off in zip(segments, offsets):
            if float(a) - 1e-6 <= t_src <= float(b) + 1e-6:
                return off + (t_src - float(a))
        return None

    frames: list[tuple[str, float]] = [("opening", min(0.3, max(0.0, duration - 0.1)))]
    for i in range(1, len(segments)):
        if focus[i] != focus[i - 1]:
            frames.append(("first_speaker_change", offsets[i] + 0.3))
            break
    for i, p in enumerate(punch):
        if p:
            frames.append(("first_punch_in", offsets[i] + 0.4))
            break
    frames.append(("middle", duration / 2.0))
    payoff = next((b for b in plan.get("beats") or [] if b.get("role") == "payoff"), None)
    if payoff and payoff.get("ranges"):
        ot = out_time(float(payoff["ranges"][0][0]))
        if ot is not None:
            frames.append(("payoff", ot + 0.4))
    frames.append(("final", max(0.0, duration - 0.15)))
    frames = [(lab, min(max(0.0, t), max(0.0, duration - 0.05))) for lab, t in frames]

    out_dir.mkdir(parents=True, exist_ok=True)
    pngs: list[Path] = []
    records: list[dict[str, Any]] = []
    seg_layouts = comp.get("segments") or []
    for k, (label, t) in enumerate(frames):
        png = out_dir / f"_vqc_{k}_{label}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(sh_path),
                        "-frames:v", "1", "-vf", "scale=360:640", str(png)], capture_output=True)
        if png.exists():
            pngs.append(png)
        seg_idx = 0
        for i, off in enumerate(offsets):
            if off <= t + 1e-6:
                seg_idx = i
        lay = seg_layouts[seg_idx] if seg_idx < len(seg_layouts) else {}
        measured = measure_divider_y(sh_path, t)
        records.append({
            "label": label, "t_s": round(t, 3), "segment": seg_idx,
            "divider_y": lay.get("divider_y"), "measured_divider_y": measured,
            "caption_center": overlay.get("caption_center"),
            "top_subject": [lay.get("top", {}).get("subject_x"), lay.get("top", {}).get("subject_y")],
            "bottom_subject": [lay.get("bottom", {}).get("subject_x"),
                               (lay.get("bottom", {}).get("subject_y") or 0) + int(comp.get("divider_y", 960))],
            "punch": lay.get("punch", ""), "punch_scale": lay.get("punch_scale", 1.0),
            "overlay_boxes": overlay.get("boxes"),
        })
    sheet = out_dir / "visual_qc_contact.jpg"
    if pngs:
        inputs: list[str] = []
        for png in pngs:
            inputs += ["-i", str(png)]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex",
                        "".join(f"[{i}]" for i in range(len(pngs))) + f"hstack=inputs={len(pngs)}",
                        "-q:v", "3", str(sheet)], capture_output=True)
        for png in pngs:
            try:
                png.unlink()
            except OSError:
                pass
    measured = [r["measured_divider_y"] for r in records if r["measured_divider_y"] is not None]
    div_checks: list[dict[str, Any]] = []
    if measured:
        want = int(comp.get("divider_y", 960))
        div_checks.append({"check": "divider_measured_at_960", "ok": all(abs(m - want) <= 8 for m in measured),
                           "value": measured, "want": want})
        div_checks.append({"check": "divider_stable_normal_vs_punch", "ok": (max(measured) - min(measured)) <= 6,
                           "value": [min(measured), max(measured)]})
    else:
        div_checks.append({"check": "divider_measured_at_960", "ok": False, "value": None, "want": 960})
    all_checks = list(checks) + div_checks
    report = {
        "contact_sheet": str(sheet) if sheet.exists() else None,
        "frames": records,
        "checks": all_checks,
        "ok": all(c["ok"] for c in all_checks),
        "reviewer": "deterministic (a vision reviewer may be attached to the same sheet + json later)",
    }
    (out_dir / "visual_qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


# ------------------------------------------------------------------ renderers


SHORT_FLOOR_PATH = Path(__file__).resolve().parents[2] / "config" / "short_floor.json"
DAILY_CURVE = "0/0.02 0.25/0.31 0.5/0.57 0.75/0.80 1/0.97"


def short_grade_filter(cfg: dict[str, Any]) -> str:
    """The short's colour correction — ONE source for every short renderer.

    `config/short_floor.json` `grade.eq` is the house grade: solved by
    tools/solve_grade.py against SANCHEZ_SHORT_FINAL.mp4 (the short Nathan
    named as the one that looks right — "save everything as the normal floor
    when making future shorts", 2026-08-31) and applied to both tiles by the
    old manual chain (tools/short_engine.py / make_short.py, archived
    2026-09-29 in archive/2026-09-29-old-short-chain/). The daily renderer
    carried its own curves+eq instead (config output.short.color), so a
    daily short — legacy or SHORTS_EDITOR_V2 — never received the treatment
    the shipped shorts had. Traced 2026-09-06 on the first Flores render:
    both daily graphs contained the daily curve and neither contained the
    floor grade.

    color.source: short_floor (default) reads the floor and FAILS if the key
    is missing (the manual chain does the same — no silent default);
    short_floor_no_brightness reads the floor and drops its brightness term
    (the per-camera curves handle the highlights; see below); curve keeps
    the old daily block for reproducing earlier renders; none disables
    grading. Returns the filter fragment without a leading comma.
    """
    color = dict(cfg.get("color") or {})
    if not color.get("enabled", True):
        return ""
    source = str(color.get("source", "short_floor")).lower()
    if source == "none":
        return ""
    if source == "curve":
        curve = color.get("curve", DAILY_CURVE)
        return (f"curves=all='{curve}'"
                f",eq=saturation={float(color.get('saturation', 1.10)):.3f}"
                f":contrast={float(color.get('contrast', 1.05)):.3f}")
    floor = json.loads(SHORT_FLOOR_PATH.read_text(encoding="utf-8"))
    eq = floor["grade"]["eq"]                      # KeyError on purpose
    if not isinstance(eq, str) or not eq.startswith("eq="):
        raise ValueError(f"short_floor.json grade.eq is not an eq filter: {eq!r}")
    if source == "short_floor_no_brightness":
        # Nathan, 2026-09-06 ("b"): with each camera's highlights rolled off
        # BEFORE assembly (camera_grade_filter), the floor's global
        # brightness=-0.10 only darkens the faces — measured on Flores,
        # defendant face p50 134 -> 105, Boyd 116 -> 80. The common stage
        # keeps the floor's contrast and saturation, derived from the floor
        # file so the numbers stay its numbers, and drops the brightness term.
        params = [kv for kv in eq[len("eq="):].split(":") if not kv.strip().startswith("brightness=")]
        return "eq=" + ":".join(params) if params else ""
    return eq


def _concat_filter(
    segments: list[Segment], offset_s: float, join_fade_s: float = 0.015
) -> tuple[str, str, str]:
    """Build trim/concat filter chains for N segments of one input.

    Every join gets a 15ms fade on the audio only. A hard splice lands wherever
    the waveform happened to be, and joining two non-zero samples puts a step
    discontinuity into the signal — a click. It is inaudible as a fade at 15ms
    and it is the standard fix; the video stays a hard cut, because the jump
    IS the edit.

    This matters more now than it did with four hand-placed beats: trimming
    dead air turns a 4-piece cut into an 11-piece one, so the same short went
    from 3 joins to 10.
    """
    parts: list[str] = []
    for i, seg in enumerate(segments):
        a = max(0.0, seg.start_s - offset_s)
        b = max(a + 0.05, seg.end_s - offset_s)
        fade = ""
        if join_fade_s > 0:
            d = min(join_fade_s, (b - a) / 4.0)
            fade = (f",afade=t=in:st=0:d={d:.3f}"
                    f",afade=t=out:st={b - a - d:.3f}:d={d:.3f}")
        parts.append(
            f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}];"
            f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS{fade}[a{i}]"
        )
    pairs = "".join(f"[v{i}][a{i}]" for i in range(len(segments)))
    concat = f"{pairs}concat=n={len(segments)}:v=1:a=1[vc][ac]"
    return ";".join(parts), concat, "[vc]"


def camera_grade_filter(color_cfg: dict[str, Any] | None, role: str,
                        measured: str | None = None) -> str:
    """The PER-CAMERA correction for one tile, applied to that tile before
    the two are assembled (Nathan, 2026-09-06: the defendant camera's
    fluorescent ceiling blows out; the two cameras do not share exposure).

    `output.short.color.<role>` is either a filter fragment string or a dict
    with `curve` (a `curves=all=` point list — the same mechanism the daily
    grade used, so shadows and midtones can be held while the top of the
    range is rolled off) and/or `eq` (an `eq=` string, the floor's
    convention). Missing or empty → no per-camera stage. The common floor
    grade (short_grade_filter) still runs on the assembled frame afterwards.

    `measured` is the per-video highlight roll-off for this tile
    (highlights.plan_tile; "" = this camera has no hot spots). When
    `output.short.color.highlights.enabled` is on and a measurement is given,
    it REPLACES the role's fixed `curve` (Nathan 2026-10-05, "A: tame the hot
    spots"): the two must not stack and double-darken. The fixed curve stays
    reachable by turning highlights off. The role's `eq` is kept either way.
    """
    hl_on = bool(((color_cfg or {}).get("highlights") or {}).get("enabled"))
    use_measured = hl_on and measured is not None
    spec = (color_cfg or {}).get(role)
    if not spec:
        return (measured or "").strip().strip(",") if use_measured else ""
    if isinstance(spec, str):
        return spec.strip().strip(",")
    parts: list[str] = []
    curve = spec.get("curve")
    if use_measured:
        if measured:
            parts.append(measured.strip().strip(","))
    elif curve:
        parts.append(f"curves=all='{curve}'")
    eq = spec.get("eq")
    if eq:
        parts.append(str(eq) if str(eq).startswith("eq=") else f"eq={eq}")
    return ",".join(parts)


def camera_clarity_filter(clarity_cfg: dict[str, Any] | None, role: str | None) -> str:
    """The per-tile POST-SCALE clarity chain (visual polish 2026-09-06).
    output.short.clarity: {scale_flags, defendant, boyd, default} — each
    role maps to an ffmpeg filter fragment (e.g. cas=strength=0.35) or
    null/"" for none. The defendant tile carries the larger upscale, so it
    may take a modestly stronger pass than Boyd's. Applied after the tile
    scale and before the stack; captions burn in after the stack."""
    if not clarity_cfg or not clarity_cfg.get("enabled", True):
        return ""
    key = (role or "").lower()
    val = clarity_cfg.get(key, clarity_cfg.get("default"))
    return str(val) if val else ""


def _window_chain(spec: str, label: str) -> str:
    """The head of one tile's chain from input pad [label]: a plain
    `crop=...` window, or a blur-filled one (layout.Window.spec,
    `blurfill=W:H:PAD_LEFT:SIGMA|<valid crop>|<tile crop>`): the whole tile
    scaled to the window size and blurred behind, the valid crop overlaid at
    PAD_LEFT, so a subject at the tile's edge still lands in the middle
    (Nathan 2026-09-28: "they should always be in the middle")."""
    if not spec.startswith("blurfill="):
        return f"[{label}]{spec}"
    head, valid, tile = spec.split("|")
    ww, wh, pad_left, sigma = head[len("blurfill="):].split(":")
    return (f"[{label}]split=2[{label}bg][{label}fg];"
            f"[{label}bg]{tile},scale={ww}:{wh}:force_original_aspect_ratio=increase,crop={ww}:{wh},"
            f"gblur=sigma={sigma},eq=brightness=-0.06:saturation=0.8[{label}bb];"
            f"[{label}fg]{valid}[{label}ff];"
            f"[{label}bb][{label}ff]overlay={pad_left}:0")


def duo_punch_filter(
    segments: list[Segment],
    offset_s: float,
    windows: Sequence[tuple[str, str]],
    w: int,
    h: int,
    join_fade_s: float = 0.015,
    tile_filters: tuple[str, str] | None = None,
    scale_flags: str = "",
    tile_post: tuple[str, str] | None = None,
) -> str:
    """Per-segment picture for the FIXED 50/50 stack (layout.compose).

    `scale_flags` are swscale flags for the tile upscale (visual polish
    2026-09-06: lanczos+accurate_rnd+full_chroma_int instead of the default
    bicubic); `tile_post` = (top, bottom) chains applied AFTER the scale —
    the per-tile clarity (camera_clarity_filter). Captions are burned in
    later, after the stack, so they never pass through the clarity filter.

    `windows[i]` is (top_crop, bottom_crop) for segments[i] — the subject-
    centred base windows, or the punched window on the speaker's tile. Every
    segment scales both windows to w × h/2 and stacks them, so the divider is
    at h/2 on every frame and a punch-in is a zoom INSIDE a tile, never a
    change of the split. `tile_filters` = (top, bottom) per-camera grades
    (camera_grade_filter), applied to each tile BEFORE it is scaled and
    stacked. Same trims and 15 ms audio fades as _concat_filter, so the cut
    points are identical to the unpunched render.

    Returns the whole chain ending in [vv] (video) and [ac] (audio).
    """
    half = h // 2
    n = len(segments)
    tf_top, tf_bottom = tile_filters or ("", "")
    tf_top = f"{tf_top}," if tf_top else ""
    tf_bottom = f"{tf_bottom}," if tf_bottom else ""
    sf = f":flags={scale_flags}" if scale_flags else ""
    tp_top, tp_bottom = tile_post or ("", "")
    tp_top = f",{tp_top}" if tp_top else ""
    tp_bottom = f",{tp_bottom}" if tp_bottom else ""
    parts: list[str] = []
    for i, seg in enumerate(segments):
        a = max(0.0, seg.start_s - offset_s)
        b = max(a + 0.05, seg.end_s - offset_s)
        fade = ""
        if join_fade_s > 0:
            d = min(join_fade_s, (b - a) / 4.0)
            # A zero-gap split (made so a punch-in covers one line) is not a
            # cut: the audio runs straight through it, so no fade there.
            cont_in = i > 0 and abs(seg.start_s - segments[i - 1].end_s) <= 1e-3
            cont_out = i + 1 < n and abs(segments[i + 1].start_s - seg.end_s) <= 1e-3
            fade = (("" if cont_in else f",afade=t=in:st=0:d={d:.3f}")
                    + ("" if cont_out else f",afade=t=out:st={b - a - d:.3f}:d={d:.3f}"))
        parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS{fade}[a{i}]")
        top, bottom = windows[i]
        parts.append(
            f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS,split=2[l{i}][r{i}];"
            f"{_window_chain(top, f'l{i}')},{tf_top}scale={w}:{half}{sf}{tp_top},setsar=1[lt{i}];"
            f"{_window_chain(bottom, f'r{i}')},{tf_bottom}scale={w}:{half}{sf}{tp_bottom},setsar=1[rt{i}];"
            f"[lt{i}][rt{i}]vstack=inputs=2[vv{i}]"
        )
    vpairs = "".join(f"[vv{i}]" for i in range(n))
    apairs = "".join(f"[a{i}]" for i in range(n))
    return (";".join(parts)
            + f";{vpairs}concat=n={n}:v=1:a=0[vv]"
            + f";{apairs}concat=n={n}:v=0:a=1[ac]")


# The brand folder was moved into a per-project Desktop folder at some point
# and the old absolute path stopped resolving. _watermark_chain degrades to "no
# watermark" rather than failing the render, so every short since then went out
# unbranded with only a log line to say so. Candidates rather than one path,
# newest location first, so a move costs a warning instead of the mark.
from . import config as _paths  # noqa: E402 - machine paths

_INTRO_CANDIDATES = [
    Path(r"D:\Boyd Clips\boyd-brand\sting_v3.mp4"),   # 2026-09-28, 3.0s, "smoother and better"
    Path(__file__).resolve().parents[2] / "research" / "blender" / "renders" / "sting_v3.mp4",
    Path(r"D:\Boyd Clips\boyd-brand\sting_v2.mp4"),
    _paths.BRAND_DIR_LEGACY / "sting_v2.mp4",
    Path(__file__).resolve().parents[2] / "assets" / "brand" / "sting_v2.mp4",
]


def resolve_intro(configured: str | None = None) -> Path | None:
    """The branded sting that opens the long-form, or None.

    Candidates rather than one path, for the same reason the watermark uses
    them: the brand folder has already moved once, and the failure mode was a
    silent one - every render went out unbranded with a single log line to say
    so.

    sting_v2.mp4 is 2.6s at 1920x1080 WITH an audio stream. The _SLOW variants
    are 5.1-7.7s and silent; a silent branch forces render_longform to
    synthesise an anullsrc to keep concat happy, and 7.7s of branding in front
    of a cold open is retention paid for nothing.
    """
    if configured:
        p = Path(configured)
        return p if p.is_file() else None
    return next((p for p in _INTRO_CANDIDATES if p.is_file()), None)


_WATERMARK_CANDIDATES = [
    Path(r"D:\Boyd Clips\boyd-brand\watermarks_v2\wm_brand_halo_40.png"),
    _paths.BRAND_DIR_LEGACY / "watermarks_v2" / "wm_brand_halo_40.png",
    Path(__file__).resolve().parents[2] / "assets" / "brand" / "wm_brand_halo_40.png",
]
DEFAULT_WATERMARK = next(
    (p for p in _WATERMARK_CANDIDATES if p.is_file()), _WATERMARK_CANDIDATES[0]
)


def _watermark_chain(
    cfg: dict[str, Any],
    w: int,
    h: int,
    in_label: str,
    out_label: str,
    width_frac: float,
    wm_index: int = 1,
    y: int | list[int] | None = None,
    right_x: int | None = None,
) -> tuple[list[str], str]:
    """Overlay the channel mark top-right. Returns (extra ffmpeg inputs, filter).

    Top-right because YouTube's own player controls and branding watermark both
    live bottom-right, and the progress bar eats the bottom edge on hover. The
    The asset may carry its own alpha, but every enabled render also applies the
    configured opacity multiplier.  This keeps the logo faint even when a new
    source asset is more opaque than the current TTT mark.

    Explicitly disabled marks use a null pass-through. A configured missing
    asset is an error so a render cannot silently lose required branding.
    """
    raw = cfg.get("watermark", DEFAULT_WATERMARK)
    if raw in (None, False, ""):
        return [], f"[{in_label}]null[{out_label}]"
    path = Path(raw)
    if not path.is_file():
        raise FileNotFoundError(f"configured watermark not found: {path}")

    frac = float(cfg.get("watermark_width_frac", width_frac))
    opacity = float(cfg.get("watermark_opacity", 0.45))
    if not 0.0 < opacity < 1.0:
        raise ValueError("watermark_opacity must be greater than 0 and less than 1")
    margin = int(round(w * float(cfg.get("watermark_margin_frac", 0.035))))
    wm_w = int(round(w * frac))
    # `y` places the mark inside the PICTURE rather than inside the canvas. The
    # court's frame carries its own black band across the top, so the default
    # margin put the mark on black where it read as a channel bug rather than a
    # watermark over the footage.
    #
    # A list of positions puts one mark on each tile. When the 2-up is stacked
    # a single top-right mark lands on the upper participant only, leaving the
    # judge's half unbranded — castillo_FINAL.mp4 carries the mark over Judge
    # Boyd's tile, which is the house precedent.
    if str(cfg.get("watermark_position") or "") == "center":
        # Nathan 2026-10-05: "the TTT should be more faint, bigger, and directly in the middle ... just so you
        # can like barely see it" - one mark dead centre, drawn before (under) the captions.
        return (["-i", str(path.resolve())],
                f"[{wm_index}:v]scale={wm_w}:-1,format=rgba,colorchannelmixer=aa={opacity:.4f}[wm];"
                f"[{in_label}][wm]overlay=(W-w)/2:(H-h)/2[{out_label}]")
    tops = [margin] if y is None else ([y] if isinstance(y, int) else list(y))
    tops = [int(v) for v in tops]

    # `right_x` is the right edge of the PICTURE to hug, in canvas pixels. The
    # canvas edge is only the right place to hug when the footage fills the
    # frame. This docket's 2-up does not: measured on 2XkPnvstmRQ, Judge Boyd's
    # tile ends at x=1791 of 1920, so the canvas-relative default put 53 of the
    # mark's 115 px on the black beside her tile and the mark read as broken.
    # Half the outer margin inside the tile, so it sits as a corner bug rather
    # than floating.
    if right_x is None:
        x_expr = f"W-w-{margin}"
    else:
        x_expr = str(max(0, int(right_x) - wm_w - margin // 2))

    if len(tops) == 1:
        return (
            ["-i", str(path.resolve())],
            f"[{wm_index}:v]scale={wm_w}:-1,format=rgba,"
            f"colorchannelmixer=aa={opacity:.4f}[wm];"
            f"[{in_label}][wm]overlay={x_expr}:{tops[0]}[{out_label}]",
        )

    n = len(tops)
    parts = [f"[{wm_index}:v]scale={wm_w}:-1,format=rgba,"
             f"colorchannelmixer=aa={opacity:.4f},split={n}"
             + "".join(f"[wm{i}]" for i in range(n))]
    src = in_label
    for i, top in enumerate(tops):
        dst = out_label if i == n - 1 else f"{out_label}_{i}"
        parts.append(f"[{src}][wm{i}]overlay={x_expr}:{top}[{dst}]")
        src = dst
    return ["-i", str(path.resolve())], ";".join(parts)


# Cold open (R49). Nathan, 2026-09-02: "add a 5 second or so clip of the hook
# or drama later in the vid in the beginning of long form and put 'Coming
# up...' or something". The clip is BODY footage (same crop, scale, mark) cut
# from later in the same source, labelled, faded to black, and concatenated in
# front of the sting: cold open -> sting -> body. The label is the shorts'
# caption face (Anton, white, black outline) so it reads as the channel, not as
# a stock lower-third.
COLDOPEN_LABEL = "COMING UP..."
COLDOPEN_LABEL_FONT = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "Anton-Regular.ttf"
COLDOPEN_FADE_S = 0.35          # video + audio fade to black at the cold open's end
INTRO_FADE_IN_S = 0.5           # sting fades up from black (longform.intro_fade_in_s)
LONGFORM_CEILING_MARGIN = 1.5   # long-form limiter ceiling = -1.5 - 1.5 = -3.0 dBFS
COLDOPEN_MIN_S, COLDOPEN_MAX_S = 3.0, 9.0   # "5 second or so"
# "later in the vid": the hook must come from at least this far into the body,
# or it is the opening shown twice, not a tease.
COLDOPEN_MIN_AHEAD_S = 30.0
COLDOPEN_WORD_TAIL_S = 0.9      # a word's end when the next word is far away
COLDOPEN_LEAD_S = 0.15          # breath before the first word
_SENTENCE_END = (".", "?", "!")
_TRAIL_PUNCT = "\"')]"


def coldopen_span(words: Sequence[Word], moment_s: float | None, pieces: Sequence[Segment],
                  min_s: float = COLDOPEN_MIN_S, max_s: float = COLDOPEN_MAX_S,
                  ahead_s: float = COLDOPEN_MIN_AHEAD_S) -> tuple[tuple[float, float] | None, str]:
    """The R49 cold-open span for the daily route: (start, end) in source
    seconds, or (None, why).

    Starts a breath before the word at `moment_s` and runs to the first
    sentence end that is at least `min_s` away, never past `max_s`, never past
    the long-form piece that holds the moment, and never earlier than
    `ahead_s` into the body (render_longform refuses those, so they are
    refused here with a reason instead of a crash mid-render). Word ends are
    the next word's start, capped at COLDOPEN_WORD_TAIL_S, because the
    transcript carries start times only.
    """
    if moment_s is None:
        return None, "no money moment on the case"
    m = float(moment_s)
    piece = next((p for p in pieces if p.start_s <= m <= p.end_s), None)
    if piece is None:
        return None, f"money moment {m:.1f}s is not inside a long-form piece"
    body0 = min(p.start_s for p in pieces)
    if m - body0 < ahead_s:
        return None, f"money moment is {m - body0:.1f}s into the body; needs >= {ahead_s:.0f}s"
    ws = sorted((float(w.t), str(w.w)) for w in words if piece.start_s <= float(w.t) <= piece.end_s)
    if not ws:
        return None, "no transcript words inside the piece"
    k0 = max((i for i, (t, _) in enumerate(ws) if t <= m), default=0)
    c0 = max(piece.start_s, ws[k0][0] - COLDOPEN_LEAD_S, body0 + ahead_s)
    limit = min(piece.end_s, c0 + max_s)
    best = None          # first sentence end inside [min_s, max_s]
    last_ok = None       # last word end inside max_s
    for i in range(k0, len(ws)):
        t, txt = ws[i]
        nxt = ws[i + 1][0] if i + 1 < len(ws) else piece.end_s
        end = min(nxt, t + COLDOPEN_WORD_TAIL_S, limit)
        if end <= c0:
            continue
        if end - c0 > max_s + 1e-6 or t >= limit:
            break
        last_ok = end
        if txt.rstrip(_TRAIL_PUNCT).endswith(_SENTENCE_END) and end - c0 >= min_s:
            best = end
            break
    c1 = best if best is not None else last_ok
    if c1 is None or c1 - c0 < min_s:
        return None, f"could not fit {min_s:.0f}s of speech after {m:.1f}s inside the piece"
    return (round(c0, 3), round(c1, 3)), "ok"


def _ff_escape(text: str) -> str:
    """drawtext text= value: ffmpeg's filter parser eats : \\ ' and %."""
    return (text.replace("\\", "\\\\").replace(":", "\\:")
                .replace("'", "\\'").replace("%", "\\%"))


def _ff_path(path: Path) -> str:
    """fontfile= value on Windows: the drive colon has to be escaped."""
    return str(path).replace("\\", "/").replace(":", "\\:")


def coldopen_label_filter(w: int, h: int, label: str = COLDOPEN_LABEL,
                          font: Path = COLDOPEN_LABEL_FONT) -> str:
    """drawtext for the cold-open label: bottom-left, safe margins, sized to the
    canvas (the shorts' caption look). Raises if the font is missing - a cold
    open without its label is the defect, not a degraded render."""
    if not Path(font).is_file():
        raise FileNotFoundError(f"cold-open label font not found: {font}")
    size = int(round(h * 0.065))            # 70 px at 1080p
    border = max(2, int(round(size * 0.10)))
    margin_x = int(round(w * 0.045))
    margin_y = int(round(h * 0.08))
    return (f"drawtext=fontfile='{_ff_path(Path(font))}':text='{_ff_escape(label)}'"
            f":fontsize={size}:fontcolor=white:borderw={border}:bordercolor=black"
            f":x={margin_x}:y=h-th-{margin_y}")


def coldopen_label_box(w: int, h: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the region the label occupies - what the checker
    measures. Derived from the same numbers as the filter above."""
    size = int(round(h * 0.065))
    margin_x = int(round(w * 0.045))
    margin_y = int(round(h * 0.08))
    # Anton at `size` px: cap height ~0.72*size, "COMING UP..." ~3.6*size wide
    return (margin_x, h - margin_y - size, margin_x + int(3.8 * size), h - margin_y + border_pad(size))


def border_pad(size: int) -> int:
    return max(2, int(round(size * 0.10)))


# ------------------------------------------------------------------ loudness


def master_audio_module():
    """tools/master_audio.py: the Shorts' masterer, and the ONE place the
    loudness targets live (-14 LUFS integrated, -1.5 dBTP, fixed gain then a
    limiter). The long-form borrows its numbers and its gain+limiter chain
    rather than copying them. Missing is an error, not a silent skip."""
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "tools" / "master_audio.py"
    if not path.is_file():
        raise FileNotFoundError(f"loudness masterer missing: {path}")
    spec = importlib.util.spec_from_file_location("boyd_master_audio", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)            # type: ignore[union-attr]
    return mod


def _audio_concat_filter(segments: list[Segment], offset_s: float,
                         join_fade_s: float = 0.015) -> str:
    """The audio half of the Short's picture chain (duo_punch_filter), ending
    in [ac]: the same trims and the same join fades - none at a zero-gap
    split, none when join_fade_s is 0 - so the measured audio is the rendered
    audio."""
    parts = []
    n = len(segments)
    for i, seg in enumerate(segments):
        a = max(0.0, seg.start_s - offset_s)
        b = max(a + 0.05, seg.end_s - offset_s)
        fade = ""
        if join_fade_s > 0:
            d = min(join_fade_s, (b - a) / 4.0)
            cont_in = i > 0 and abs(seg.start_s - segments[i - 1].end_s) <= 1e-3
            cont_out = i + 1 < n and abs(segments[i + 1].start_s - seg.end_s) <= 1e-3
            fade = (("" if cont_in else f",afade=t=in:st=0:d={d:.3f}")
                    + ("" if cont_out else f",afade=t=out:st={b - a - d:.3f}:d={d:.3f}"))
        parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS{fade}[a{i}]")
    pairs = "".join(f"[a{i}]" for i in range(len(segments)))
    return ";".join(parts) + f";{pairs}concat=n={len(segments)}:v=0:a=1[ac]"


def measure_body_loudness(source: Path, segments: list[Segment], offset_s: float) -> dict[str, Any]:
    """Pass one of the long-form master: loudnorm's measurement of exactly the
    audio the body will carry (audio-only decode, a few seconds).

    Long-forms went out at -18 to -21 LUFS while the Shorts were mastered to
    -14, so a viewer arriving from a Short heard the hearing 4-7 dB quieter.
    """
    ma = master_audio_module()
    graph = (_audio_concat_filter(segments, offset_s)
             + f";[ac]loudnorm=I={ma.TARGET_I}:TP={ma.TARGET_TP}:LRA={ma.TARGET_LRA}"
               f":print_format=json[aout]")
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-vn", "-i", str(source),
         "-filter_complex", graph, "-map", "[aout]", "-f", "null", "-"],
        capture_output=True, text=True, timeout=1800,
    )
    m = re.search(r"\{[^{}]*input_i[^{}]*\}", proc.stderr, re.S)
    if proc.returncode != 0 or not m:
        raise RuntimeError("body loudness measurement failed: " + proc.stderr.strip()[-400:])
    meas = json.loads(m.group(0))
    gain = float(ma.TARGET_I) - float(meas["input_i"])
    # One pass (the Shorts' master loops until it measures clean): the sample
    # ceiling needs more room for AAC's inter-sample overshoot. Crowbar
    # 2026-09-28 at margin 0.5 (-2.0): true peak -0.9 dBTP, gate wants <= -1.0.
    ceiling = float(ma.TARGET_TP) - max(float(ma.CEILING_MARGIN), LONGFORM_CEILING_MARGIN)
    return {"input_i": float(meas["input_i"]), "input_tp": float(meas["input_tp"]),
            "input_lra": float(meas["input_lra"]), "target_i": float(ma.TARGET_I),
            "target_tp": float(ma.TARGET_TP), "gain_db": round(gain, 3),
            "ceiling_dbfs": ceiling, "chain": ma._chain(gain, ceiling),
            "audio_bitrate": ma.AUDIO_BITRATE}


STING_TARGET_I = -16.0   # just under the -14 body; sting_topple measured -30.8 (2026-09-28 audit)


def measure_sting_loudness(intro: Path, ceiling_db: float) -> dict[str, Any] | None:
    """The sting's own fixed gain + limiter to STING_TARGET_I, or None for a
    silent sting. Without it the sting played ~16 dB under the hearing."""
    if not _has_audio(Path(intro)):
        return None
    ma = master_audio_module()
    meas = ma.analyse(str(intro))
    gain = STING_TARGET_I - float(meas["input_i"])
    return {"input_i": float(meas["input_i"]), "input_tp": float(meas["input_tp"]),
            "target_i": STING_TARGET_I, "gain_db": round(gain, 3), "ceiling_dbfs": ceiling_db,
            "chain": ma._chain(gain, ceiling_db)}


def render_longform(
    source: Path,
    offset_s: float,
    segments: list[Segment],
    cfg: dict[str, Any],
    out_path: Path,
    crop: str | None = None,
    intro: Path | None = None,
    watermark_y: int | None = None,
    watermark_right_x: int | None = None,
    coldopen: tuple[float, float] | None = None,
    coldopen_label: str = COLDOPEN_LABEL,
    audio_master: dict[str, Any] | None = None,
    intro_master: dict[str, Any] | None = None,
    mute_spans: Sequence[Sequence[float]] = (),
) -> float:
    """The case, trimmed, behind the branded sting. The low-level encoder:
    the live path reaches it only through longform.build_longform, which plans
    the crop, cuts, mastering and watermark spot and gates the result.

    `intro` is REQUIRED (SPEC §4: the sting fades in, then the hearing). A
    missing sting used to render an unbranded long-form with one log line;
    it now raises here, whatever the caller.

    `intro` is concatenated in front of the body inside the same filter graph
    rather than by a second encode, so the court footage is compressed once.
    The watermark is applied to the BODY only — the intro is already branding
    and stacking the mark on top of it reads as a mistake.

    `audio_master` is measure_body_loudness()'s record: its fixed gain +
    limiter `chain` is applied to the body (and cold-open) audio before the
    concat, and the hearing lands at the Shorts' -14 LUFS.
    `intro_master` is measure_sting_loudness()'s record, applied to the sting
    the same way.

    `mute_spans` (SOURCE seconds, SAFETY_RULES R3) are silenced wherever they
    play, in the body and in the cold open.

    `coldopen` = (start_s, end_s) in SOURCE-absolute seconds (same frame of
    reference as `segments`): that span is rendered first - body treatment,
    the `coldopen_label` drawn bottom-left, a fade to black - then the intro,
    then the body. R49. Requires `intro`.

    `watermark_y` anchors the mark inside the picture instead of inside the
    canvas. Measured on this docket: the court's own frame carries a black band
    across its top 279 rows at 1080p, and the default margin dropped the mark
    into it, where it sat on black instead of over the footage.
    """
    if intro is None:
        raise ValueError("a long-form needs the branded sting in front (SPEC §4); "
                         "refusing to render without the intro")
    w, h = cfg.get("resolution", [1920, 1080])
    trims, concat, vlabel = _concat_filter(segments, offset_s)
    pre = f"{crop}," if crop else ""
    master = ""
    if audio_master:
        master = str(audio_master["chain"]).strip().strip(",") + ","

    if coldopen is not None:
        c0, c1 = float(coldopen[0]), float(coldopen[1])
        cold_min = float(cfg.get("coldopen_min_s", COLDOPEN_MIN_S))
        cold_max = float(cfg.get("coldopen_max_s", COLDOPEN_MAX_S))
        if not (cold_min <= c1 - c0 <= cold_max):
            raise ValueError(f"cold open {c1 - c0:.2f}s is outside "
                             f"{cold_min:.0f}-{cold_max:.0f}s")
        body0 = min(sg.start_s for sg in segments)
        body1 = max(sg.end_s for sg in segments)
        if not (body0 <= c0 and c1 <= body1):
            raise ValueError(f"cold open {c0:.2f}-{c1:.2f} is not inside the "
                             f"body {body0:.2f}-{body1:.2f}")
        if c0 - body0 < COLDOPEN_MIN_AHEAD_S:
            raise ValueError(f"cold open starts {c0 - body0:.1f}s into the body; "
                             f"it must come from later than {COLDOPEN_MIN_AHEAD_S:.0f}s "
                             f"(\"the hook or drama later in the vid\")")

    inputs: list[str] = ["-i", str(source)]
    if not Path(intro).is_file():
        raise FileNotFoundError(f"intro not found: {intro}")
    intro_idx = 1
    inputs += ["-i", str(Path(intro).resolve())]

    wm_index = 2
    wm_in, wm_filter = _watermark_chain(cfg, w, h, "vbase", "vwm", 0.06,
                                        wm_index=wm_index, y=watermark_y,
                                        right_x=watermark_right_x)
    if not wm_in:                      # no watermark file -> nothing to index
        wm_index = None
    inputs += wm_in

    # THE COLD OPEN GETS ITS OWN DECODER, SEEKED. Reading it as a sixth
    # `[0:v]trim` off input 0 makes the concat ask for the hook FIRST while the
    # split behind it is still pushing body frames from second one, so every
    # frame between the body's start and the hook is held in the graph.
    # Measured 2026-09-02 on CLAYTON (hook 409 s into the body, 1280x720):
    # "Error while filtering: Cannot allocate memory", frame=0, twice, with
    # 21 GB free - 409 s * 30 fps * 1.38 MB is ~17 GB of buffer. TORRES (hook
    # 337 s in) fit and hid the defect; every longer hearing hits it.
    # A second `-i` with an input `-ss` seeks straight to the hook and buffers
    # nothing. Input seek is frame-exact here: measured on this file,
    # `-ss T -i F` and `-i F -ss T` produced identical pixels (p99 |diff| 0),
    # and `trim=start=0` after the input seek gave the same frame again.
    cold_idx = None
    if coldopen is not None:
        cold_idx = 2 + (1 if wm_index is not None else 0)
        inputs += ["-ss", f"{max(0.0, float(coldopen[0]) - offset_s):.3f}",
                   "-i", str(source)]

    fps = cfg.get("fps", 30)
    scale_flags = str(cfg.get("scale_flags", "")).strip()
    scale_suffix = f":flags={scale_flags}" if scale_flags else ""
    clarity = str(cfg.get("clarity_filter", "")).strip().strip(",")
    clarity_suffix = f",{clarity}" if clarity else ""
    chain = (
        f"{vlabel}{pre}scale={w}:{h}:force_original_aspect_ratio=decrease{scale_suffix}"
        f"{clarity_suffix},"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"fps={fps}[vbase]"
    )
    parts = [trims, concat, chain, wm_filter]

    if True:  # the sting is always present (checked above)
        # Both branches must agree on pixel format, SAR, frame rate, sample
        # rate and channel layout or concat refuses to join them.
        parts.append("[vwm]format=yuv420p,setsar=1[vbody]")
        # Nathan, 2026-09-2x: "add the intro that fades in to the long form".
        # sting_v2 opens at luma ~36, not black, so without this the video
        # starts on a hard first frame. 0 disables it.
        fade_in = float(cfg.get("intro_fade_in_s", INTRO_FADE_IN_S))
        vfade = f"fade=t=in:st=0:d={fade_in:.3f}," if fade_in > 0 else ""
        afade = f"afade=t=in:st=0:d={fade_in:.3f}," if fade_in > 0 else ""
        parts.append(
            f"[{intro_idx}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"fps={fps},{vfade}format=yuv420p,setsar=1[iv]"
        )
        norm = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
        if _has_audio(Path(intro)):
            sting_gain = str(intro_master["chain"]).strip().strip(",") + "," if intro_master else ""
            parts.append(f"[{intro_idx}:a]{sting_gain}{afade}{norm}[ia]")
        else:
            # A silent intro still needs an audio stream, or concat drops it.
            parts.append(
                f"anullsrc=channel_layout=stereo:sample_rate=48000:"
                f"d={probe_duration(Path(intro)):.3f},{norm}[ia]"
            )
        parts.append(f"[ac]{mute_filter(map_spans_to_timeline(mute_spans, segments))}{master}{norm}[ab]")
        if coldopen is None:
            parts.append("[iv][ia][vbody][ab]concat=n=2:v=1:a=1[vout][aout]")
        else:
            # The cold open is the body's own treatment (crop, scale, mark)
            # on a second trim of the same input, plus the label and a fade
            # to black so the cut into the sting is not a hard splice.
            a0, a1 = max(0.0, c0 - offset_s), c1 - offset_s
            cdur = a1 - a0
            fade_st = max(0.0, cdur - COLDOPEN_FADE_S)
            if wm_index is not None:
                # the mark input is consumed once by wm_filter; split it
                parts[3] = wm_filter.replace(f"[{wm_index}:v]", "[wmsplit0]", 1)
                parts.insert(3, f"[{wm_index}:v]split=2[wmsplit0][wmsplit1]")
                # every intermediate label ([wm], [wm0], [vwm_0]) is renamed
                # or the two chains collide on the same pad name
                cwm = (wm_filter.replace("[wm", "[cm").replace("[vbase]", "[cbase]")
                       .replace("[vwm", "[cwm").replace(f"[{wm_index}:v]", "[wmsplit1]", 1))
            else:
                cwm = "[cbase]null[cwm]"
            parts.append(
                f"[{cold_idx}:v]trim=start=0:end={cdur:.3f},setpts=PTS-STARTPTS,"
                f"{pre}scale={w}:{h}:force_original_aspect_ratio=decrease{scale_suffix}"
                f"{clarity_suffix},"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,fps={fps}[cbase]"
            )
            parts.append(cwm)
            parts.append(
                f"[cwm]{coldopen_label_filter(w, h, coldopen_label)},"
                f"fade=t=out:st={fade_st:.3f}:d={COLDOPEN_FADE_S:.3f},"
                f"format=yuv420p,setsar=1[cv]"
            )
            parts.append(
                f"[{cold_idx}:a]atrim=start=0:end={cdur:.3f},asetpts=PTS-STARTPTS,"
                f"{mute_filter(map_spans_to_timeline(mute_spans, [Segment(c0, c1)]))}{master}afade=t=in:st=0:d=0.015,"
                f"afade=t=out:st={fade_st:.3f}:d={COLDOPEN_FADE_S:.3f},{norm}[ca]"
            )
            parts.append("[cv][ca][iv][ia][vbody][ab]concat=n=3:v=1:a=1[vout][aout]")
        amap = "[aout]"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(parts),
        "-map", "[vout]", "-map", amap,
        *encode_args(cfg),
        "-c:a", "aac", "-b:a", cfg.get("audio_bitrate", "192k"),
        "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(out_path),
    ])
    dur = probe_duration(out_path)
    if coldopen is not None:
        # What the checker (tools/check_coldopen.py) measures the file against.
        side = {
            "source": str(Path(source).resolve()),
            "src_start": round(c0, 3), "src_end": round(c1, 3),
            "duration_s": round(c1 - c0, 3), "label": coldopen_label,
            "body_start": round(min(sg.start_s for sg in segments), 3),
            "body_end": round(max(sg.end_s for sg in segments), 3),
            "label_box": list(coldopen_label_box(w, h)),
            "intro": str(intro), "intro_s": round(probe_duration(Path(intro)), 3),
            "offset_s": offset_s, "crop": crop,
            "fade_s": COLDOPEN_FADE_S, "canvas": [w, h], "fps": fps,
            "output_s": round(dur, 3),
        }
        out_path.with_name(out_path.name + ".coldopen.json").write_text(
            json.dumps(side, indent=1), encoding="utf-8")
    return dur


def _has_audio(path: Path) -> bool:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
         "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return "audio" in proc.stdout


def render_short(
    source: Path,
    offset_s: float,
    segments: list[Segment],
    cfg: dict[str, Any],
    ass_path: Path | None,
    out_path: Path,
    crop: str | None = None,
    bg_crop: str | None = None,
    tile_crops: tuple[str, str] | None = None,
    duo_punch: Sequence[tuple[str, str]] | None = None,
    duo_punch_filters: tuple[str, str] | None = None,
    duo_punch_post: tuple[str, str] | None = None,
    end_card: dict[str, Any] | None = None,
    mute_spans: Sequence[Sequence[float]] = (),
    engage_starts: Sequence[float] = (),
) -> float:
    """Render the short. `duo_punch` (SHORTS_EDITOR_V2) gives per-segment
    (top, bottom) windows for the fixed 50/50 stack from layout.compose —
    subject-centred, with the speaker's tile zoomed on a punched segment.
    Without it the render is exactly the static duo_fill / legacy path.

    THE END CARD is an always-on stage (spec/SPEC.md §4, 2026-09-28): the
    "FULL VIDEO OUT NOW" card over the last seconds and the wrapper's real
    whoosh at its start, in the same pass. `end_card` is the plan from
    cta.end_card_plan; when omitted it is planned here from output.short
    end_card on the planned duration. A missing whoosh raises.

    `mute_spans` (SOURCE seconds, SAFETY_RULES R3) are silenced wherever
    `segments` play them."""
    from . import cta as _cta_mod
    w, h = cfg.get("resolution", [1080, 1920])
    fps = cfg.get("fps", 30)
    if end_card is None:
        end_card = _cta_mod.end_card_plan(cfg, sum(s.duration for s in segments))
    # the audio fade at every join, from output.short join_fade_ms
    # (spec/REVERSE_EDIT.md "Cut craft decisions")
    join_fade_s = float(cfg.get("join_fade_ms", 15)) / 1000.0
    trims, concat, vlabel = _concat_filter(segments, offset_s, join_fade_s)
    # Strip the source's baked-in letterbox first, or the participants end up
    # occupying a fraction of the vertical canvas.
    pre = f"{crop}," if crop else ""

    # The blurred backdrop is built by scaling the frame to fill 9:16 and centre
    # cropping, which takes a narrow vertical column out of a 16:9 frame. When
    # that frame carries its own black bars the column is mostly bar, so the
    # "blurred fill" of CONTENT_SPEC §4 renders as flat black with a smear
    # through it — which is what shipped for JgvW7oCQxuI:6698 and 4zkUTUavW4I:116.
    #
    # A backdrop may use a crop the foreground cannot. Clipping a participant
    # out of the foreground loses the content; clipping one out of a blurred,
    # darkened backdrop loses nothing, so bg_crop is accepted on much weaker
    # agreement than `crop` and simply falls back to it when the frame is full.
    bg_pre = pre or (f"{bg_crop}," if bg_crop else "")

    mode = cfg.get("vertical_mode", "auto")
    if mode == "auto":
        mode, _ = choose_vertical_layout(source, crop, cfg)

    if mode == "duo_fill":
        # Both participants, each filling half the canvas exactly, so the
        # rendered frame has no black anywhere — not at the top, not between
        # the tiles, not at the bottom. The two windows must already be cropped
        # to the slot's aspect (w : h/2); plan_fill_window does that, and it is
        # the caller's job because choosing what the window centres on is an
        # editorial decision, not a property of the file.
        if not tile_crops:
            raise ValueError("duo_fill needs tile_crops (use plan_fill_window)")
        half = h // 2
        vertical = (
            f"{vlabel}split=2[l0][r0];"
            f"[l0]{tile_crops[0]},scale={w}:{half},setsar=1[lt];"
            f"[r0]{tile_crops[1]},scale={w}:{half},setsar=1[rt];"
            f"[lt][rt]vstack=inputs=2[vv]"
        )
    elif mode == "center_crop":
        vertical = (
            f"{vlabel}{pre}scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}[vv]"
        )
    elif mode == "split_stack":
        # A side-by-side Zoom layout letterboxed into 9:16 leaves the
        # participants tiny. Splitting the two tiles and stacking them fills
        # roughly four times as much of the canvas with the same pixels.
        sigma = max(2.0, float(cfg.get("blur_sigma", 28)) / 4.0)
        sw, sh = w // 4, h // 4

        # Each half gets its own crop when they were measured separately. The
        # halves are not the same shape on this docket, so one shared crop
        # leaves a black stripe between the stacked tiles — visible in
        # short_v2_*.mp4 before this existed.
        if tile_crops:
            left_pre, right_pre = (f"{c}," for c in tile_crops)
            bg_source = f"{tile_crops[1]},"   # the taller tile has more picture
        else:
            left_pre = f"{pre}crop=iw/2:ih:0:0,"
            right_pre = f"{pre}crop=iw/2:ih:iw/2:0,"
            bg_source = bg_pre

        # Anchored to the BOTTOM, not the top. The caption band is fixed by the
        # platform safe zone rather than by the layout, so the only free choice
        # left is which part of the picture sits under the text — and pushing
        # the stack down puts the lower participant's face below the captions
        # instead of behind them.
        vertical = (
            f"{vlabel}split=3[bg0][l0][r0];"
            f"[bg0]{bg_source}scale={sw}:{sh}:force_original_aspect_ratio=increase,"
            f"crop={sw}:{sh},gblur=sigma={sigma:.1f},"
            f"eq=brightness=-0.12:saturation=0.6,scale={w}:{h}[bgb];"
            f"[l0]{left_pre}scale={w}:-2[lt];"
            f"[r0]{right_pre}scale={w}:-2[rt];"
            f"[lt][rt]vstack=inputs=2[stk];"
            f"[bgb][stk]overlay=(W-w)/2:H-h-{STACK_BOTTOM_MARGIN}[vv]"
        )
    else:
        # Zoom court puts several people on screen; cropping to 9:16 removes
        # participants. Fit the whole frame and fill the gap with a blurred,
        # darkened copy of itself.
        #
        # The blur runs at quarter resolution and is then scaled up — visually
        # identical to a full-res gblur and several times faster.
        sigma = max(2.0, float(cfg.get("blur_sigma", 28)) / 4.0)
        darken = float(cfg.get("blur_darken", 0.55))
        sw, sh = w // 4, h // 4
        vertical = (
            f"{vlabel}split=2[bg0][fg0];"
            f"[bg0]{bg_pre}scale={sw}:{sh}:force_original_aspect_ratio=increase,"
            f"crop={sw}:{sh},gblur=sigma={sigma:.1f},"
            f"eq=brightness=-{(1 - darken) * 0.5:.3f}:saturation=0.7,"
            f"scale={w}:{h}[bgb];"
            f"[fg0]{pre}scale={w}:-2[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2[vv]"
        )

    # SHORTS_EDITOR_V2: per-segment windows on the fixed 50/50 stack. Same
    # trims, same cut points; the divider never moves.
    punched = bool(mode == "duo_fill" and duo_punch)
    punch_chain = ""
    if punched:
        if len(duo_punch) != len(segments):
            raise ValueError("duo_punch needs one (top, bottom) window per segment")
        clarity_cfg = cfg.get("clarity") or {}
        punch_chain = duo_punch_filter(segments, offset_s, duo_punch, w, h, join_fade_s=join_fade_s,
                                       tile_filters=duo_punch_filters,
                                       scale_flags=str(clarity_cfg.get("scale_flags", "") or ""),
                                       tile_post=duo_punch_post)

    tail = f"[vv]fps={fps}"

    # Colour correction — the SHORT FLOOR grade, one source for the legacy
    # and the V2 path alike (see short_grade_filter). It grades the PICTURE
    # before the captions burn in, so caption white is never lifted.
    grade = short_grade_filter(cfg)
    if grade:
        tail += "," + grade

    # The paragraphs below describe the daily curve that this block applied
    # until 2026-09-06; it is still available as color.source: curve.
    # Colour grade the PICTURE, before the captions are burned in.
    #
    # Order is the whole point. Grading after `ass=` would lift the caption
    # white too, and white is already at ceiling — it would clip the text
    # edges and eat the black outline that makes them readable. Everything
    # below therefore touches court footage only.
    #
    # The court's Zoom feed is flat and slightly grey. The naive fix is
    # `eq=brightness=...`, which raises every pixel including the ones already
    # near white — the jail scrubs, the paper on the bench and the overhead
    # lights blow out and the frame reads washed rather than bright.
    #
    # A curve fixes that: lift the shadows and midtones hard, then pull the
    # top end DOWN to 0.97 so the highlights roll off instead of clipping.
    # Brighter picture, whites intact.
    fonts_dir = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    # Hold the last frame BEFORE the captions and the card are burned. The card
    # starts after the last word, inside the hold, so a hold added after the
    # card cloned a frame without it (h0UH9b8ymco:2000 and crowbar: "end card
    # missing"); a hold added after the CAPTIONS froze the last caption on
    # screen under the card for the whole hold (robbery and target Shorts,
    # 2026-10-07: "FOR ANY TIME SERVED." over TEXAS TRIAL TRACKER). On the
    # clean held picture each caption clears at its own time.
    hold = float(end_card.get("hold_s") or 0.0)
    if hold > 0:
        tail += f",tpad=stop_mode=clone:stop_duration={hold:.3f}"
    if ass_path is not None:
        # ffmpeg's filter parser mangles Windows drive letters and backslashes,
        # so run with cwd set to the file's directory and reference it by name.
        tail += f",ass={ass_path.name}"
        # Project fonts travel with the repo rather than being installed into
        # Windows. Without this libass silently falls back to a default face,
        # which renders but looks nothing like the design.
        if fonts_dir.is_dir() and any(fonts_dir.iterdir()):
            rel = ffmpeg_fonts_dir(fonts_dir, ass_path.parent)
            tail += f":fontsdir='{rel}'"
    # the end card's text, burned last so nothing grades or covers it. Named
    # after the output: short.mp4 and vertical_source.mp4 render into the same
    # review folder, and a shared name let the second overwrite the first's.
    card_dir = ass_path.parent if ass_path is not None else out_path.parent
    card_dir.mkdir(parents=True, exist_ok=True)
    card_ass = _cta_mod.write_end_card_ass(end_card, card_dir / f"{out_path.stem}_end_card.ass")
    end_card["ass_path"] = str(card_ass)
    tail += f",ass={card_ass.name}:fontsdir='{ffmpeg_fonts_dir(fonts_dir, card_dir)}'"
    tail += "[vbase]"

    # Shorts are 1080 wide against a 1920-tall canvas, so the same 6% used on the
    # longform renders a 65px mark that vanishes on a phone. 11% matches its
    # apparent size on the 16:9 cut.
    # One mark per participant when the tiles are stacked. A single top-right
    # mark brands the upper tile only and leaves Judge Boyd's half bare;
    # castillo_FINAL.mp4 carries it over her tile, so both is the house look.
    wm_margin = int(round(w * float(cfg.get("watermark_margin_frac", 0.035))))
    wm_y: int | list[int] | None = None
    # SHORTS_EDITOR_V2 keeps ONE mark in its reserved top-right box
    # (layout.watermark_box): the second, seam-pinned mark of the legacy stack
    # would sit inside the caption rail on the divider.
    if (mode == "duo_fill" and cfg.get("watermark_per_tile", True) and not punched
            and str(cfg.get("watermark_position") or "") != "center"):
        wm_y = [wm_margin, h // 2 + wm_margin]
    wm_in, wm_filter = _watermark_chain(cfg, w, h, "vbase", "vwm", 0.11,
                                        y=wm_y)
    # The like + subscribe nudge (engage.py, Nathan 2026-09-29), over
    # everything but under nothing: added after the watermark.
    eg_in: list[str] = []
    if engage_starts:
        from . import engage as _engage
        eg_cfg = _engage.cfg_of(cfg)
        eg_frames = _engage.build_frames(eg_cfg)
        n_before = 1 + wm_in.count("-i") + _cta_mod.end_card_audio(end_card, 0, "x", "y")[0].count("-i")
        eg_in, eg_chain = _engage.ffmpeg_parts(engage_starts, eg_frames, eg_cfg, n_before, "vwm", "veg")
        wm_filter += ";" + eg_chain
        post = "[veg]format=yuv420p[vout]"
    else:
        post = "[vwm]format=yuv420p[vout]"

    mute = mute_filter(map_spans_to_timeline(mute_spans, segments))
    dialogue = "acm" if mute else "ac"
    cta_filters = f";[ac]{mute.rstrip(',')}[acm]" if mute else ""

    # the whoosh under the card's first frames (the approved wrapper's file,
    # trims and gain)
    card_idx = 1 + len(wm_in) // 2
    card_in, card_af = _cta_mod.end_card_audio(end_card, card_idx, dialogue, "aend")
    cta_filters += ";" + card_af
    audio_out = "[aend]"
    if engage_starts:
        snd_in, snd_af = _engage.audio_parts(engage_starts, eg_frames, n_before + len(engage_starts), "aend", "aeg")
        eg_in += snd_in
        cta_filters += ";" + snd_af
        audio_out = "[aeg]"

    if punched:
        filter_complex = f"{punch_chain};{tail};{wm_filter}{cta_filters};{post}"
    else:
        filter_complex = f"{trims};{concat};{vertical};{tail};{wm_filter}{cta_filters};{post}"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cwd = card_dir
    _run([
        "ffmpeg", "-y", "-i", str(source.resolve()), *wm_in, *card_in, *eg_in,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", audio_out,
        *encode_args(cfg),
        "-c:a", "aac", "-b:a", cfg.get("audio_bitrate", "160k"),
        "-movflags", "+faststart",
        str(out_path.resolve()),
    ], cwd=cwd)
    return probe_duration(out_path)


def encode_args(cfg: dict[str, Any]) -> list[str]:
    """Return the shared upload encode policy for any pipeline video.

    ``encode.mode: average_bitrate`` gives Shorts a measurable upload target;
    ``encode.mode: crf`` preserves the long-form CRF workflow.  Legacy top-level
    ``preset``/``crf`` keys remain valid so old fixtures and saved configs render
    reproducibly.
    """
    policy = dict(cfg.get("encode") or {})
    mode = str(policy.get("mode", "crf")).strip().lower()
    preset = str(policy.get("preset", cfg.get("preset", "medium")))
    args = ["-c:v", "libx264", "-preset", preset]
    if mode == "average_bitrate":
        bitrate = str(policy.get("video_bitrate", "")).strip()
        if not bitrate:
            raise ValueError("average_bitrate encode mode needs video_bitrate")
        args += ["-b:v", bitrate]
        if policy.get("minrate"):
            args += ["-minrate", str(policy["minrate"])]
        if policy.get("x264_params"):
            args += ["-x264-params", str(policy["x264_params"])]
    elif mode == "crf":
        args += ["-crf", str(policy.get("crf", cfg.get("crf", 20)))]
    else:
        raise ValueError(f"unknown encode mode: {mode}")
    # VBV caps apply to CRF as well as average-bitrate encodes.
    if policy.get("maxrate"):
        args += ["-maxrate", str(policy["maxrate"])]
    if policy.get("bufsize"):
        args += ["-bufsize", str(policy["bufsize"])]
    args += ["-pix_fmt", "yuv420p"]
    return args


def extract_thumbnail(source: Path, at_s: float, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    _run([
        "ffmpeg", "-y", "-ss", f"{max(0.0, at_s):.2f}", "-i", str(source),
        "-frames:v", "1", "-q:v", "2", str(out_path),
    ], timeout=300)
    return out_path


def plan_short_segments(
    case: dict[str, Any], cfg: dict[str, Any]
) -> list[Segment] | None:
    """Turn the model's four-beat plan into cut points.

    CONTENT_SPEC §3 and SAFETY_RULES R5: segments may drop material but must
    stay in the order they occurred. A plan that is out of order is rejected
    outright rather than silently sorted — out-of-order beats mean the model
    tried to build an exchange that did not happen.
    """
    raw = case.get("short_segments") or []
    if not raw:
        return None

    segments = [Segment(float(s["start_s"]), float(s["end_s"])) for s in raw]

    for a, b in zip(segments, segments[1:]):
        if b.start_s < a.end_s:
            return None

    # Never take audio from outside the case: the seconds before case_start
    # belong to the previous defendant, and splicing them in would put another
    # person's hearing into this clip.
    #
    # Clamp rather than reject. The model routinely opens the hook a few
    # seconds early because the quotable line sits near the boundary that
    # segmentation drew — observed 2026-08-10, where a hook starting 6s before
    # case_start discarded an otherwise valid 52s short. Clamping can only ever
    # shrink a segment toward the case, so it is strictly more conservative
    # than what was asked for, and it keeps the short.
    case_start, case_end = case["start_s"], case["end_s"]
    clamped: list[Segment] = []
    for s in segments:
        start = max(s.start_s, case_start)
        end = min(s.end_s, case_end)
        if end - start < 1.0:
            return None  # a beat lying (almost) wholly outside is a bad plan
        clamped.append(Segment(start, end))
    segments = clamped

    total = sum(s.duration for s in segments)
    if total < cfg.get("min_duration_s", 25):
        return None

    # Trim from the tail if over budget — the hook is worth more than the button.
    limit = cfg.get("max_duration_s", 59)
    if total > limit:
        kept: list[Segment] = []
        budget = limit
        for seg in segments:
            if budget <= 0.5:
                break
            if seg.duration <= budget:
                kept.append(seg)
                budget -= seg.duration
            else:
                kept.append(Segment(seg.start_s, seg.start_s + budget))
                budget = 0
        segments = kept
        if sum(s.duration for s in segments) < cfg.get("min_duration_s", 25):
            return None

    return segments
