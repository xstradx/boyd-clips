"""Frame prep for packaging: the sharpest open-eye frame, which Zoom tile
holds Judge Boyd, and each subject's measured face (prepare_packaging_frames).

cover_gen generates the A/B/C thumbnails and the Short cover from these native
source pixels. grade_image stays for the hand-build scripts.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageStat

from . import render

log = logging.getLogger("boydclips.thumbnail")

ROOT = Path(__file__).resolve().parents[2]


def _sharpest_frame(source: Path, around_s: float, window_s: float,
                    samples: int, work: Path) -> Path:
    """Pick the least motion-blurred frame near `around_s`.

    A single grab at the hook timestamp lands on a blurred frame often enough
    to matter - heads move constantly in a hearing, and a soft face is the
    difference between a thumbnail that reads at feed size and one that does
    not. Sharpness is edge energy: FIND_EDGES then the standard deviation of
    the result, which is a real measurement of the frame rather than a guess
    about which second looks good.
    """
    start = max(0.0, around_s - window_s / 2)
    step = window_s / max(1, samples - 1) if samples > 1 else 0.0

    best: tuple[float, Path] | None = None
    for i in range(samples):
        at = start + i * step
        path = work / f"cand_{i:02d}.png"
        proc = subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-ss", f"{at:.3f}", "-i", str(source), "-frames:v", "1", str(path)],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0 or not path.is_file():
            continue
        with Image.open(path) as img:
            edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
            score = ImageStat.Stat(edges).stddev[0]
        if best is None or score > best[0]:
            best = (score, path)

    if best is None:
        raise RuntimeError(f"could not extract any frame near {around_s:.1f}s")
    log.info("  thumbnail: picked frame at edge-energy %.1f of %d sampled",
             best[0], samples)
    return best[1]


def _judge_tile_side(frame: Path, tiles: tuple[str, str],
                     cfg: dict[str, Any]) -> tuple[str, str]:
    """Which detected tile holds Judge Boyd, and how that was decided.

    `subject_side` is an ASSUMPTION recorded in this module's docstring: it was
    measured on one 2026-04 stream and then applied to every one since, with the
    note that a flipped Zoom layout "puts the wrong person in the hero slot, and
    nothing downstream would notice". Measured on dAKO7myCd-g (2024-03-07): Boyd
    sits in the LEFT tile and the defendant's group on the right, so the
    assumption handed HER tile to the Q3 builder's defendant isolation, which
    refused ("cannot identify the defendant") and ended a run whose long-form was
    already rendered. Identity decides the side when it can and says so; the
    config value stays as the fallback and is recorded as unverified rather than
    presented as a measurement.
    """
    default = "left" if str(cfg.get("subject_side", "right")).lower() == "left" else "right"
    try:
        tools = ROOT / "tools"
        if str(tools) not in sys.path:
            sys.path.insert(0, str(tools))
        import cv2  # noqa: WPS433
        import identity  # noqa: WPS433

        bgr = cv2.imread(str(frame))
        if bgr is None:
            raise ValueError(f"cannot read {frame}")
        row, score = identity.find_judge(bgr)
        if row is not None and score >= identity.COSINE_SAME:
            centre_x = float(row[0]) + float(row[2]) / 2.0
            width, _height, left_x, _y = (int(v) for v in tiles[0].split("=", 1)[1].split(":"))
            side = "left" if centre_x < left_x + width else "right"
            return side, f"identity, cosine {score:.2f}"
        log.info("  thumbnail: Boyd not recognised in the hook frame (best cosine %.2f)",
                 score)
    except Exception as exc:  # noqa: BLE001 - recognition is evidence, never a gate
        log.info("  thumbnail: identity check unavailable (%s)", exc)
    return default, f"config subject_side={default} (unverified)"


def grade_image(img: "Image.Image", cfg: dict[str, Any] | None = None) -> "Image.Image":
    """Make the thumbnail read at feed size. Applied in place.

    Court Zoom footage is flat: low-contrast, slightly grey, softened by the
    court's own encoder and then again by YouTube's. At 210px wide in a feed
    that reads as murky next to a graded competitor thumbnail.

    Four passes, in this order, because order matters - saturating after a
    contrast lift amplifies whatever the contrast already clipped:

      1. contrast  - opens the flat greys
      2. colour    - the jail blues and the orange jumpsuits are the only
                     strong hues in frame; this is what carries at thumb size
      3. brightness- a small midtone lift, faces sit dark in this room
      4. unsharp   - the one that actually matters. YouTube re-encodes the
                     upload, so edge detail has to survive two compressions.

    Values are deliberately modest. Overcooking saturation is the tell that
    separates an amateur thumbnail from a graded one, and the measured
    competitor set is punchy but not lurid.
    """
    from PIL import ImageEnhance

    # Values corrected 2026-08-18 against @courtroomtime, measured winners
    # (n=15) vs our own output (n=17):
    #
    #   mean saturation   theirs 0.546   ours 0.343   (d = -2.14)
    #   mean value        theirs 0.516   ours 0.483
    #   clipped highlights theirs 0.076  ours 0.145   (we clip ~2x as much)
    #
    # So we were under-saturated AND over-clipped at the same time: contrast was
    # doing the work that saturation should have done. Saturation goes up hard,
    # contrast comes DOWN to stop crushing the top end, and brightness carries
    # the lift instead — their winners are brighter than their losers, while
    # their LOSERS are the over-saturated ones (0.575, d = -0.71). Punchy, not
    # lurid, is a measurable distinction and this sits on the right side of it.
    import numpy as np

    cfg = cfg or {}
    img = img.convert("RGB")

    # ---- tone curve, the same correction the VIDEO gets -------------------
    #
    # Nathan, 2026-08-23: "the same way you corrected the color to natural of
    # the short do that as well to the thumbnail maybe even bump it up a level
    # too". That correction is `curves=all='0/0.02 0.25/0.31 0.5/0.57
    # 0.75/0.80 1/0.97'` in config/pipeline.yaml, applied to every rendered
    # cut. The thumbnail was never getting it — it went straight to
    # contrast+saturation, which is why the plate reads flatter than the video
    # it is a thumbnail for.
    #
    # The curve does what raising contrast cannot: it lifts shadows and
    # midtones HARD while pulling the top end DOWN to 0.97, so the picture
    # brightens without the paper on the bench, the overhead lights and Judge
    # Boyd's collar blowing out. Contrast alone crushes both ends, which is the
    # measured defect in our own set (clipped highlights 0.145 against the
    # competitor's 0.076).
    #
    # `curve_strength` is the "bump". 1.0 is exactly the video's curve; above
    # 1.0 scales each control point's DISPLACEMENT from linear, so the shape
    # stays the same and only its depth changes — no new clipping is invented.
    pts = cfg.get("curve", [(0.0, 0.02), (0.25, 0.31), (0.5, 0.57),
                            (0.75, 0.80), (1.0, 0.97)])
    strength = float(cfg.get("curve_strength", 1.0))
    if pts and strength > 0:
        import numpy as _np
        xs = _np.array([p[0] for p in pts], dtype=_np.float64)
        ys = _np.array([p[1] for p in pts], dtype=_np.float64)
        ys = _np.clip(xs + (ys - xs) * strength, 0.0, 1.0)
        ramp = _np.interp(_np.linspace(0.0, 1.0, 256), xs, ys)
        lut = _np.clip(ramp * 255.0 + 0.5, 0, 255).astype("uint8")
        if cfg.get("curve_luma_only", False):
            # LUMA ONLY. MEASURED 2026-08-29: run per-channel, this curve is
            # concave -- slope 1.176 over the bottom quarter and 0.648 over the
            # top -- so it EXPANDS chroma in the shadows and COMPRESSES it in
            # the highlights. On the carthief build that is the whole of the
            # measured "skin goes grey as it brightens" defect: turning the
            # curve off moved the defendant's core-skin chroma-vs-luma slope
            # from -17.13 to +1.06 per 100Y and his key:fill from 1.42 to 2.11,
            # and the judge's from -4.92 to -1.39. Applying the identical LUT to
            # Y in YCbCr keeps the tone shape Nathan asked for on 2026-08-23
            # without the chroma side-effect, because Cb/Cr are untouched.
            y, cb, cr = img.convert("YCbCr").split()
            y = y.point(list(lut))
            img = Image.merge("YCbCr", (y, cb, cr)).convert("RGB")
        else:
            img = img.point(list(lut) * 3)

    img = ImageEnhance.Contrast(img).enhance(float(cfg.get("contrast", 1.06)))

    # Saturation and highlights are done in HSV, not with ImageEnhance.Color.
    #
    # Color() interpolates toward greyscale, which is LINEAR in saturation: a
    # near-neutral pixel stays near-neutral no matter the factor. Most of this
    # frame is exactly that — beige walls, black robes, grey suits — so a 1.55
    # factor moved the mean from 0.343 to 0.367 against a 0.52 target. The
    # colour that matters (orange jumpsuits, jail blues, wood) is a minority of
    # pixels and needs a gain applied to S directly.
    # ---- chroma denoise, BEFORE any saturation work ---------------------
    #
    # Nathan, 2026-08-28: "fix the background where its all bright and then it
    # looks blocky". Measured on the ceiling of SANCHEZ_thumbnail: chroma
    # deviation from neutral was 1.33 ungraded and 8.13 after this function —
    # the grade was manufacturing the blocking, not revealing it.
    #
    # The source is 4:2:0 YouTube video upscaled ~4x, so its chroma planes are
    # quarter-resolution and carry 16x16 block noise that is invisible until
    # saturation amplifies it. A median filter on Cb/Cr only removes that noise
    # while leaving luma — and therefore all real detail and edge sharpness —
    # untouched.
    if cfg.get("chroma_denoise", True):
        r = int(cfg.get("chroma_denoise_radius", 5))
        y, cb, cr = img.convert("YCbCr").split()
        cb = cb.filter(ImageFilter.MedianFilter(r))
        cr = cr.filter(ImageFilter.MedianFilter(r))
        img = Image.merge("YCbCr", (y, cb, cr)).convert("RGB")

    hsv = np.asarray(img.convert("HSV"), dtype=np.float32) / 255.0
    # 1.45, pulled back from 1.85. Nathan, 2026-08-18: "too saturated".
    #
    # 1.85 was fitted to hit @courtroomtime's measured winner mean of 0.522.
    # It got there (0.502) and still looked wrong — the wood ceiling in this
    # courtroom goes orange long before the faces and jumpsuits do, so matching
    # their FRAME mean over-cooks the one surface that dominates our source and
    # theirs does not. Their number was measured on their footage, not ours.
    s_gain = float(cfg.get("sat_gain", 1.45))

    # The additive floor is GONE. It read `S * gain + 0.06`, applied to every
    # pixel including near-neutral ones, which took a white ceiling pixel at
    # S~0.01 to 0.074 — a 7x lift on something that should stay white. Since
    # the source's chroma noise differs block to block, each block landed on a
    # different tint. That is the blocking Nathan saw.
    #
    # Its stated purpose was to drag the FRAME MEAN saturation up to
    # @courtroomtime's measured 0.546. That reason is dead: the 2026-08-23
    # winners-vs-losers pass measured saturation across 25 files on that channel
    # and it does not separate winners from losers at all — their losers came
    # out slightly MORE saturated (0.575 vs 0.546, trend running the wrong way).
    # So there is no target mean worth defending and no reason to cook neutrals.
    #
    # Instead the gain ramps in over the first `sat_knee` of saturation, so a
    # near-neutral pixel keeps a gain of ~1.0 and only real colour gets boosted.
    knee = float(cfg.get("sat_knee", 0.10))
    s_ch = hsv[:, :, 1]
    ramp = np.clip(s_ch / max(knee, 1e-6), 0.0, 1.0)
    hsv[:, :, 1] = np.clip(s_ch * (1.0 + (s_gain - 1.0) * ramp), 0.0, 1.0)

    # Highlight rolloff, because lifting brightness globally is what drove our
    # clipped-highlight fraction to 0.145 against their 0.076. A soft knee
    # compresses everything above `knee` into the remaining headroom instead of
    # pushing it through 1.0.
    v = hsv[:, :, 2] * float(cfg.get("brightness", 1.06))
    knee = float(cfg.get("highlight_knee", 0.80))
    ceil = float(cfg.get("highlight_ceiling", 0.985))
    hi = v > knee
    v[hi] = knee + (v[hi] - knee) / (1.0 + (v[hi] - knee) * 6.0) * (ceil - knee) / \
        max(1e-6, (ceil - knee))
    hsv[:, :, 2] = np.clip(v, 0.0, ceil)

    img = Image.fromarray((hsv * 255.0 + 0.5).astype(np.uint8), "HSV").convert("RGB")
    img = img.filter(ImageFilter.UnsharpMask(
        radius=float(cfg.get("sharpen_radius", 2.0)),
        percent=int(cfg.get("sharpen_percent", 115)),
        # Threshold raised from 3. At 3 the mask sharpened compression noise in
        # flat regions, which crisped the edges of exactly the chroma blocks
        # above. 10 leaves genuinely flat areas alone and still sharpens faces.
        threshold=int(cfg.get("sharpen_threshold", 10)),
    ))
    return img


def choose_frame(candidates, judge_crop):
    """Reject bilateral blinks and reading poses before judging sharpness."""
    import numpy as np
    tool_dir = str(ROOT / 'tools')
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    import expression
    w, h, x, y = map(int, judge_crop.removeprefix('crop=').split(':'))
    ranked = []
    for path in candidates:
        with Image.open(path) as raw:
            tile = raw.crop((x, y, x + w, y + h)).convert('RGB')
        faces = expression.blendshapes(np.asarray(tile)[:, :, ::-1].copy())
        if not faces:
            continue
        face = max(faces, key=lambda f: f['box'][2] * f['box'][3])
        shapes = face['shapes']
        if expression.eyes_shut(shapes) or shapes.get('_headDown', 0) > .45:
            continue
        sharp = ImageStat.Stat(tile.convert('L').filter(ImageFilter.FIND_EDGES)).stddev[0]
        ranked.append((expression.penalty(shapes), -sharp, path))
    if not ranked:
        raise ValueError('No open-eye, forward-facing Boyd frame; choose a different source moment')
    return min(ranked, key=lambda row: row[:2])[2]


def _defendant_box(boxes, near=None):
    """Which of a courtroom tile's faces (x, y, w, h, tile pixels) is the
    defendant. `near`: the defendant's face centre the Short measured (tile
    pixels) - the face that speaks while Boyd is silent. Without it, the
    leftmost of the two largest faces. That fallback put defence counsel on
    the WQMMqJp9s0g:4321 cover (2026-09-29: counsel stood left, the defendant
    at the mic on the right - Nathan: the wrong person on the thumbnail)."""
    ranked = sorted(boxes, key=lambda b: b[2] * b[3], reverse=True)
    if near is not None:
        nx, ny = near
        return min(ranked[:4], key=lambda b: (b[0] + b[2] / 2 - nx) ** 2 + (b[1] + b[3] / 2 - ny) ** 2)
    return min(ranked[:2], key=lambda b: b[0])


def near_in_tile(case: dict, crop) -> tuple[float, float] | None:
    """The Short's measured defendant face centre (source pixels, case key
    defendant_face_px) in the tile's own pixels, or None."""
    box = case.get("defendant_face_px")
    if not box:
        return None
    w, h, x, y = crop
    cx, cy = float(box[0]) + float(box[2]) / 2 - x, float(box[1]) + float(box[3]) / 2 - y
    return (cx, cy) if 0 <= cx <= w and 0 <= cy <= h else None


def _tile_faces(frame_img, crop, expression, role, near=None):
    """Blendshapes of the subject in one Zoom tile (defendant: _defendant_box,
    the same rule as subject_face)."""
    import numpy as np
    w, h, x, y = crop
    tile = frame_img.crop((x, y, x + w, round(y + h * .93))).convert('RGB')
    faces = expression.blendshapes(np.asarray(tile)[:, :, ::-1].copy())
    if not faces:
        return None, tile
    if role == 'defendant':
        pick = _defendant_box([tuple(f['box'][:4]) for f in faces], near)
        face = next(f for f in faces if tuple(f['box'][:4]) == pick)
    else:
        face = max(faces, key=lambda f: f['box'][2] * f['box'][3])
    return face['shapes'], tile


def expressive_frames(source: Path, offset: float, case: dict, crops: dict, work: Path,
                      cfg: dict) -> dict | None:
    """Nathan 2026-09-28: "if the judge always looks upset angry or displeased
    thats good and then defendant should be fitting to whatever the title is".

    Samples the whole banger exchange (or the anchor +-15 s) at `expression_fps`
    and scores each person's tile separately: Boyd on expression.boyd_look
    (mid-sentence, facing the lens, brows down; eyes turned away from the
    defendant's tile do not count),
    the defendant on the look the title step chose (fallback: the profile the
    titles' words imply). Blinks and reading poses are vetoed by
    expression.score. Returns each person's best frame, or None when no face
    scores (the caller keeps the sharpest-frame pick).
    """
    tool_dir = str(ROOT / 'tools')
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    import expression
    banger = case.get('banger') or {}
    if banger.get('start_s') is not None:
        lo, hi = float(banger['start_s']) - 3.0, float(banger['end_s']) + 3.0
    else:
        anchor = float(case.get('packaging_frame_s', case.get('hook_start_s', case.get('start_s'))))
        lo, hi = anchor - 15.0, anchor + 15.0
    lo = max(lo, float(case.get('start_s', lo)))
    hi = min(hi, float(case.get('end_s', hi)))
    fps = float(cfg.get('expression_fps', 2.0))
    max_frames = int(cfg.get('expression_max_frames', 150))
    dur = max(1.0, hi - lo)
    fps = min(fps, max_frames / dur)
    start_v = max(0.0, lo - float(offset))
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start_v:.3f}",
         "-i", str(source), "-t", f"{dur:.3f}", "-vf", f"fps={fps:.4f}",
         str(work / "expr_%04d.png")], capture_output=True, text=True, timeout=600)
    paths = sorted(work.glob("expr_*.png"))
    if proc.returncode != 0 or not paths:
        return None
    look = str(case.get('defendant_look') or '').lower()
    def_profile = look if look in expression.PROFILES else expression.profile_for(case.get('look_headline', ''))
    # Eyes turned AWAY from the defendant's tile: screen-right when Boyd's tile
    # is the right-hand one (eyeLookOutLeft reads screen-left on this camera).
    away_eye = 'eyeLookOutRight' if crops['boyd'][2] > crops['defendant'][2] else 'eyeLookOutLeft'
    best = {'boyd': None, 'defendant': None}
    for i, path in enumerate(paths):
        t_video = start_v + i / fps
        with Image.open(path) as raw:
            frame_img = raw.convert('RGB')
        for role in ('boyd', 'defendant'):
            near = near_in_tile(case, crops[role]) if role == 'defendant' else None
            shapes, tile = _tile_faces(frame_img, crops[role], expression, role, near)
            if shapes is None:
                continue
            if role == 'boyd':
                score = expression.boyd_look(shapes, away_eye)
            else:
                score = expression.score(shapes, def_profile)
            if score <= 0:
                continue
            sharp = ImageStat.Stat(tile.convert('L').filter(ImageFilter.FIND_EDGES)).stddev[0]
            key = (round(score, 4), sharp)
            if best[role] is None or key > best[role]['key']:
                best[role] = {'key': key, 'path': path, 'score': round(score, 4),
                              'video_s': round(t_video, 3), 'source_s': round(t_video + float(offset), 3),
                              'shapes': {k: round(float(shapes.get(k, 0.0)), 3) for k in (
                                  '_lipGap', '_turned', 'browDownLeft', 'browDownRight', 'browInnerUp',
                                  'eyeLookOutLeft', 'eyeLookOutRight', 'mouthPressLeft', 'mouthPressRight')}}
    if not best['boyd'] or not best['defendant']:
        return None
    return {'boyd': best['boyd'], 'defendant': best['defendant'], 'defendant_profile': def_profile,
            'boyd_profile': 'boyd_look', 'searched': [round(lo, 3), round(hi, 3)],
            'frames_scored': len(paths)}


def subject_face(image: "Image.Image", role: str, near=None) -> tuple[float, float, float, float]:
    """Reuse the local identity detector; refuse distant-face geometric guesses."""
    import numpy as np
    tool_dir = str(ROOT / "tools")
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    import identity
    rows = identity.faces_in(np.asarray(image.convert('RGB'))[:, :, ::-1].copy(), score=.6)
    faces = [tuple(map(float, row[:4])) for row in rows
             if .06 < (row[0] + row[2] / 2) / image.width < .94]
    if not faces:
        raise ValueError(f"Packaging needs a measured {role} face; choose another source frame")
    if role == 'defendant':
        return _defendant_box(faces, near)
    return max(faces, key=lambda f: f[2] * f[3])


def prepare_packaging_frames(source: Path, offset: float, case: dict, out_dir: Path,
                             cfg: dict) -> dict:
    """The frame prep every packaging route shares.

    The sharpest open-eye frame near the packaging moment, which Zoom tile holds
    Judge Boyd (identity first, config fallback recorded as unverified), and each
    subject's measured face. Every file written here keeps its NATIVE source
    pixels: nothing enlarges a face (the rejected compositor blew 63-83 px faces
    up 4-6x with Lanczos). Writes packaging-source.png, packaging-boyd.png,
    packaging-defendant.png and packaging-subjects.json into `out_dir`.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    anchor = float(case.get("packaging_frame_s", case.get("hook_start_s", case.get("start_s"))))
    window = float(cfg.get("search_window_s", 6))
    samples = int(cfg.get("frame_samples", 9))
    around = max(0.0, anchor - offset)
    with tempfile.TemporaryDirectory(prefix="packaging-frames-", dir=out_dir) as temp:
        work = Path(temp)
        frame = _sharpest_frame(source, around, window, samples, work)
        short_tiles = case.get("short_tiles") or {}
        if short_tiles.get("boyd") and short_tiles.get("defendant"):
            # The tiles the Short itself verified (short_tiles: Boyd by face recognition, the defendant by
            # speaking activity). On a multi-person Zoom grid the two-tile detector below paired a jail-camera
            # tile with the courtroom for robbery's cover (2026-10-08); the cover now shows the Short's people.
            # Keep the (left, right) order the rest of this function and the cover prompt's
            # "the right Zoom panel" wording assume: on ycXsNBnijBg:2330 Boyd is the RIGHT tile.
            boyd_t, def_t = str(short_tiles["boyd"]), str(short_tiles["defendant"])
            boyd_left = int(boyd_t.split(":")[2]) <= int(def_t.split(":")[2])
            tiles = (boyd_t, def_t) if boyd_left else (def_t, boyd_t)
            side = "left" if boyd_left else "right"
            side_source = "the Short's verified tiles (short_render_result.json)"
        else:
            tiles = render.detect_tile_crops(source)
            if tiles is None:
                raise ValueError("A/B/C layouts need identifiable Boyd and defendant tiles")
            side, side_source = _judge_tile_side(frame, tiles, cfg)
        candidates = list(work.glob('cand_*.png')) or [frame]
        no_boyd_here = None
        try:
            frame = choose_frame(candidates, tiles[0 if side == 'left' else 1])
        except ModuleNotFoundError as exc:
            if exc.name != "mediapipe":
                raise
            log.warning("  packaging: expression ranking unavailable; using the sharpest source frame")
        except ValueError as exc:
            # Only this few-second window: the expression search below scans
            # the whole exchange for Boyd's frame and pastes it in, so it gets
            # the say (3S7qk31dXdU:1, 2026-09-29: her hand on her chin for the
            # whole window, her best look minutes later).
            no_boyd_here = exc
        # Where the chosen candidate sits in the video, so the frame is traceable.
        start = max(0.0, around - window / 2)
        step = window / max(1, samples - 1) if samples > 1 else 0.0
        try:
            frame_video_s = round(start + int(Path(frame).stem.split("_")[-1]) * step, 3)
        except ValueError:
            frame_video_s = round(around, 3)
        crops = [tuple(map(int, crop.removeprefix("crop=").split(":"))) for crop in tiles]
        expr = None
        if no_boyd_here is not None and not cfg.get("expression_search", True):
            raise no_boyd_here
        if cfg.get("expression_search", True):
            role_crops = dict(zip(("boyd", "defendant"), crops if side == "left" else crops[::-1]))
            try:
                expr = expressive_frames(source, offset, case, role_crops, work, cfg)
            except ModuleNotFoundError as exc:
                if exc.name != "mediapipe":
                    raise
            if expr is None and no_boyd_here is not None:
                raise no_boyd_here
            if expr is None:
                log.warning("  packaging: no scorable faces in the exchange; keeping the sharpest frame")
            else:
                # One source frame for the generator: the defendant's best
                # moment with Boyd's tile from HER best moment pasted in. Zoom
                # tiles are separate panels, so the seam is the panel edge.
                bw, bh, bx, by = role_crops["boyd"]
                with Image.open(expr["defendant"]["path"]) as dframe, \
                        Image.open(expr["boyd"]["path"]) as bframe:
                    composite = dframe.convert("RGB")
                    composite.paste(bframe.convert("RGB").crop((bx, by, bx + bw, by + bh)), (bx, by))
                    frame = work / "expression_composite.png"
                    composite.save(frame)
                frame_video_s = expr["defendant"]["video_s"]
                log.info("  packaging: Boyd %s %.3f at %.1fs %s, defendant %s %.3f at %.1fs (%d frames)",
                         expr["boyd_profile"], expr["boyd"]["score"], expr["boyd"]["source_s"],
                         expr["boyd"]["shapes"], expr["defendant_profile"],
                         expr["defendant"]["score"], expr["defendant"]["source_s"], expr["frames_scored"])
        with Image.open(frame) as raw:
            frame_size = list(raw.size)
            subjects = [raw.crop((x, y, x + w, y + h)).convert("RGB") for w, h, x, y in crops]
        boyd, defendant = subjects if side == "left" else subjects[::-1]
        boyd_tile, defendant_tile = crops if side == "left" else crops[::-1]
        # Crop the source name labels off the bottom of each tile.
        boyd = boyd.crop((0, 0, boyd.width, round(boyd.height * .93)))
        defendant = defendant.crop((0, 0, defendant.width, round(defendant.height * .93)))
        faces = {role: subject_face(im, role, near_in_tile(case, defendant_tile) if role == 'defendant' else None)
                 for role, im in [('boyd', boyd), ('defendant', defendant)]}
        for role, im in [('boyd', boyd), ('defendant', defendant)]:
            im.save(out_dir / f'packaging-{role}.png')
        shutil.copy2(frame, out_dir / 'packaging-source.png')
    record = {
        'faces': faces,
        'source_frame': str((out_dir / 'packaging-source.png').resolve()),
        'source_search_anchor_s': anchor,
        'boyd': str((out_dir / 'packaging-boyd.png').resolve()),
        'defendant': str((out_dir / 'packaging-defendant.png').resolve()),
        'subject_side': side, 'side_source': side_source,
        'defendant_side': 'right' if side == 'left' else 'left',
        # tile boxes in frame pixels, (w, h, x, y) like ffmpeg's crop=
        'tiles': {'boyd': list(boyd_tile), 'defendant': list(defendant_tile)},
        'frame_size': frame_size,
        'frame_video_s': frame_video_s,
        'frame_source_s': round(frame_video_s + float(offset), 3),
        'source_video': str(Path(source).resolve()),
        'expression': None if expr is None else {
            role: {k: v for k, v in expr[role].items() if k not in ('key', 'path')}
            for role in ('boyd', 'defendant')} | {
            'defendant_profile': expr['defendant_profile'], 'boyd_profile': expr['boyd_profile'],
            'searched_source_s': expr['searched'], 'frames_scored': expr['frames_scored']},
    }
    (out_dir / 'packaging-subjects.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
    return record

