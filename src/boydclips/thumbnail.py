"""House-style thumbnail, built from the source video without hand-picked art.

This is the construction Nathan approved on the Thompson clip (2026-08-17):
the secondary subject over the courtroom plate on the left, the judge traced
out and composited on the right with a feathered, **unstroked** edge, a red
arrow pointing from empty space down into the secondary subject, and the quote
in a top band split white -> yellow.

All the pixel constants live in `scripts/make_thumbnail_v2.py`, measured from
`research/reference/competitor/THUMBNAILS.md`. This module does not restate
them. Its only job is to turn a video and a timestamp into the three images
that builder needs - background plate, subject plate, subject cut-out - so the
daily run produces the same construction that was approved by hand.

Two things here are assumptions rather than measurements, and both are config
knobs so they can be corrected rather than argued about:

  * `subject_side` - which half of the 2-up holds the judge. Measured on
    JgvW7oCQxuI only, where the right tile is the taller one (640x500 vs
    640x360) and holds Boyd. If the court's Zoom layout flips, this puts the
    wrong person in the hero slot, and nothing downstream would notice.
  * `arrow_tip` - where the arrow points. Held at the fraction used on the
    approved Thompson render.

NOTE ON THE ARROW, recorded so it is not rediscovered as a finding: across 60
measured thumbnails the red arrow is NOISE - it appears in 4/6 winners and 4/4
losers. It is here because Nathan chose this style, which is a legitimate
reason. It is not here because the data supports it.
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
BUILDER = ROOT / "scripts" / "make_thumbnail_v2.py"
# The construction Nathan approved 2026-08-29 ("q3 thumbnail is fire").
Q3_BUILDER = ROOT / "scripts" / "thumb_Q3_detail.py"
FALLBACK_BUILDER = ROOT / "scripts" / "make_thumbnail.py"

# rembg's DEFAULT model is BRIA RMBG-2.0, licensed CC BY-NC 4.0 -
# NON-COMMERCIAL. Running it on a monetised channel is a licence violation and
# nothing in rembg warns you. BiRefNet-portrait is MIT. Never call remove()
# here without naming a model.
MATTE_MODEL = "birefnet-portrait"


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


def producer_visual_evidence(
    source: Path,
    offset: float,
    case: dict[str, Any],
    out_dir: Path,
) -> list[dict[str, Any]]:
    """Extract bounded same-hearing frames for Producer Brain references."""
    windows = [
        (float(window[0]), float(window[1]))
        for window in (case.get("story_windows") or [[case["start_s"], case["end_s"]]])
    ]
    moments: list[float] = []
    hook = float(case.get("hook_start_s") or windows[0][0])
    if any(start <= hook <= end for start, end in windows):
        moments.append(hook)
    for start, end in windows:
        duration = end - start
        for fraction in (0.25, 0.5, 0.75):
            moments.append(start + duration * fraction)
    unique: list[float] = []
    for moment in moments:
        if not any(abs(moment - existing) < 1.0 for existing in unique):
            unique.append(moment)
        if len(unique) == 3:
            break
    if not unique:
        raise RuntimeError("no timestamp available for Producer Brain visual evidence")

    out_dir.mkdir(parents=True, exist_ok=True)
    evidence: list[dict[str, Any]] = []
    for index, source_time in enumerate(unique, start=1):
        work = out_dir / f"sample_{index}"
        work.mkdir(parents=True, exist_ok=True)
        picked = _sharpest_frame(
            source,
            max(0.0, source_time - float(offset)),
            window_s=3.0,
            samples=3,
            work=work,
        )
        target = out_dir / f"producer_frame_{index}.png"
        shutil.copy2(picked, target)
        evidence.append({
            "id": f"same-hearing-frame-{index}",
            "timestamp_s": source_time,
            "source_path": str(target.resolve()),
            "subject": "two_shot",
            "description": "Original same-hearing courtroom frame; identity is rechecked by thumbnail QC.",
            "same_hearing": True,
        })
    return evidence


def _crop_to(frame: Path, crop_arg: str, out: Path) -> Path:
    """Apply an ffmpeg `crop=w:h:x:y` argument to a still, with PIL."""
    w, h, x, y = (int(v) for v in crop_arg.split("=")[1].split(":"))
    with Image.open(frame) as img:
        img.convert("RGB").crop((x, y, x + w, y + h)).save(out, quality=95)
    return out


def _matte(subject: Path, out: Path) -> Path:
    """Trace the subject out of its tile with BiRefNet-portrait (MIT).

    9/12 of the measured competitor thumbnails are a cut-out over a second
    courtroom plate rather than a rectangular panel, and 0/12 put an outline
    stroke on it - the stroke is the loudest amateur tell in the diff. The
    stroke decision lives in the builder; this just produces the alpha.
    """
    from rembg import new_session, remove

    session = new_session(MATTE_MODEL)
    out.write_bytes(remove(subject.read_bytes(), session=session))
    with Image.open(out) as img:
        if img.mode != "RGBA" or not img.getchannel("A").getbbox():
            raise RuntimeError("matte came back empty - no subject was traced")
    return out


def _cover_map(src_w: int, src_h: int, w: int, h: int):
    """Replicate make_thumbnail_v2._cover so plate pixels can be located.

    _cover scales to fill then centre-crops. To place anything relative to a
    person in the plate, the same transform has to be applied to their
    coordinates - otherwise the mark is positioned in a frame that no longer
    exists.
    """
    scale = max(w / src_w, h / src_h)
    off_x = (round(src_w * scale) - w) / 2.0
    off_y = (round(src_h * scale) - h) / 2.0
    return lambda x, y: (x * scale - off_x, y * scale - off_y)


def _measured_arrow_tip(plate: Path, work: Path, subject_w: float,
                        canvas=(1280, 720)) -> tuple[float, float] | None:
    """Put the arrow tip in clear space above the secondary subject's head.

    A fixed fraction cannot know where anyone is standing, and the failure it
    produces is the arrow landing on the defendant's face - which is exactly
    what happened on the first Thompson render and again on the first
    automated one. So the head is measured: matte the plate, take the top of
    the alpha, and sit the tip a little above and to the right of it.

    Returns frame fractions, or None if nothing was traced (the caller then
    keeps the configured default).
    """
    try:
        cut = _matte(plate, work / "plate_cut.png")
    except Exception as exc:
        log.info("  thumbnail: plate matte failed (%s) - keeping configured arrow", exc)
        return None

    with Image.open(cut) as img:
        alpha = img.getchannel("A")
        box = alpha.getbbox()
        src_w, src_h = img.size
        if not box:
            return None
        # The APEX of the head, not the centre of the bounding box.
        #
        # The bbox spans everyone the matte caught - on this frame it also
        # traced the bailiff standing behind the defendant, which dragged the
        # centre half a frame to the right and put the arrow in the headline.
        # The topmost opaque row belongs to whoever is nearest the camera, and
        # its horizontal midpoint is that person's head.
        top_y = box[1]
        row = alpha.crop((0, top_y, src_w, min(top_y + 12, src_h)))
        cols = [x for x in range(src_w)
                if max(row.crop((x, 0, x + 1, row.height)).getdata()) > 16]
        if not cols:
            return None
        apex_x = (cols[0] + cols[-1]) / 2.0

    W, H = canvas
    to_canvas = _cover_map(src_w, src_h, W, H)
    head_x, head_y = to_canvas(apex_x, top_y)

    # Two hard constraints, both from the measured layout:
    #   * BELOW the text band - THUMBNAILS.md puts type at y 0.029-0.208 H, and
    #     an arrow inside it reads as a rendering fault, which is what the
    #     bbox-centre version produced.
    #   * LEFT of the composited subject panel, so it never overlaps the judge.
    tip_x = min(max(head_x + 0.05 * W, 0.10 * W), W * (1.0 - subject_w) - 0.05 * W)
    tip_y = min(max(head_y - 0.03 * H, 0.28 * H), 0.75 * H)
    return (tip_x / W, tip_y / H)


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


def _record_construction(out: Path, record: dict[str, Any]) -> Path:
    """Keep the construction audit beside the image it describes.

    The pipeline reads it into the manifest, so "which construction shipped and
    why" survives as a record rather than as a line in a log nobody re-reads.
    """
    try:
        (out.with_name(out.name + ".construction.json")).write_text(
            json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:  # the image is the deliverable; the note is evidence
        log.warning("  thumbnail: could not write the construction record (%s)", exc)
    return out


def build(
    source: Path,
    hook_s: float,
    white_part: str,
    yellow_part: str,
    out: Path,
    cfg: dict[str, Any] | None = None,
) -> Path:
    """Render the approved thumbnail for one clip. Returns `out`.

    Falls back to the single-plate builder when the source is not a stable
    2-up - a Zoom grid or a screen-share has no judge tile to trace, and a
    cut-out of the wrong rectangle is worse than no cut-out - and when the Q3
    construction refuses because the defendant cannot be isolated (a defendant
    who is not in jail scrubs, or a matte merged with another person). That
    refusal is a legitimate refusal to invent a cut-out, not a run-ending fault.
    """
    cfg = cfg or {}
    tip = cfg.get("arrow_tip", [0.30, 0.46])

    work = Path(tempfile.mkdtemp(prefix="boyd-thumb-"))
    try:
        frame = _sharpest_frame(
            source, hook_s,
            window_s=float(cfg.get("search_window_s", 6.0)),
            samples=int(cfg.get("frame_samples", 9)),
            work=work,
        )

        tiles = render.detect_tile_crops(source)
        if tiles is None:
            log.warning(
                "  thumbnail: no stable 2-up - falling back to the single-plate "
                "builder (no cut-out, no arrow)"
            )
            _run_builder(
                [sys.executable, str(FALLBACK_BUILDER), str(frame), str(out),
                 "--white", white_part, "--yellow", yellow_part],
                out,
            )
            return _record_construction(out, {
                "construction": "single_plate",
                "fallback_reason": "no stable 2-up in the source",
            })

        left_crop, right_crop = tiles
        subject_side, side_source = _judge_tile_side(frame, tiles, cfg)
        log.info("  thumbnail: judge tile is the %s one (%s)", subject_side, side_source)

        # ---- the construction Nathan approved, 2026-08-29: "q3 thumbnail is
        # fire". Until now this module hardcoded make_thumbnail_v2 while the
        # comment above the call claimed it produced "the construction Nathan
        # approved", so the unattended pipeline shipped something he had not
        # picked. That is the mechanical cause of the thumbnails reading as
        # slop: what shipped was never what he chose.
        #
        # The crops need no hand-tuning. detect_tile_crops returns ffmpeg crop
        # strings and thumb_Q3_detail takes the same w:h:x:y geometry, so the
        # only difference is the "crop=" prefix. Measured on CARTHIEF: the
        # detected pair is ('crop=612:338:18:190', 'crop=620:338:644:190'),
        # byte-identical to the judge_crop/plate_crop hand-written in
        # config/cases.json. Per-case tuning was never actually necessary.
        if cfg.get("q3", True):
            judge_c, plate_c = (
                (right_crop, left_crop) if subject_side == "right"
                else (left_crop, right_crop)
            )
            strip = lambda c: c.split("=", 1)[1] if c.startswith("crop=") else c
            cmd = [sys.executable, str(Q3_BUILDER),
                   "--video", str(source),
                   "--judge-t", f"{float(hook_s):.2f}",
                   "--judge-crop", strip(judge_c),
                   "--plate-t", f"{float(cfg.get('plate_s', hook_s)):.2f}",
                   "--plate-crop", strip(plate_c),
                   "--white", white_part, "--yellow", yellow_part,
                   "--out", str(out)]
            for flag, key in (("--cap", "cap"), ("--sat-gain", "sat_gain"),
                              ("--target-luma", "target_luma"),
                              ("--face-margin", "face_margin")):
                if key in cfg:
                    cmd += [flag, str(cfg[key])]
            log.info("  thumbnail: Q3 construction (%s)", Q3_BUILDER.name)
            try:
                _run_builder(cmd, out)
            except RuntimeError as exc:
                # The Q3 builder isolates the defendant by his scrubs and
                # refuses rather than cutting the wrong person (2026-08-28:
                # "you cut the defendants whole arm off in one theres have to
                # be surgical cuts not slop"). A defendant who is not in
                # custody has no scrubs, so that refusal is expected and is
                # answered with the approved single-plate fallback instead of
                # ending a run whose long-form is already rendered.
                if "cannot identify the defendant" not in str(exc):
                    raise
                log.warning(
                    "  thumbnail: Q3 refused to isolate the defendant (%s) - "
                    "shipping the single-plate construction; no cut-out of the "
                    "wrong person", exc,
                )
                _run_builder(
                    [sys.executable, str(FALLBACK_BUILDER), str(frame), str(out),
                     "--white", white_part, "--yellow", yellow_part],
                    out,
                )
                return _record_construction(out, {
                    "construction": "single_plate",
                    "subject_side": subject_side,
                    "side_source": side_source,
                    "fallback_reason": str(exc).splitlines()[0][:300],
                })
            # Q3 grades the picture in memory BEFORE drawing type, so the
            # file-in-place grade() below must not run over it - that is the
            # exact bug render.py documents for video captions.
            return _record_construction(out, {
                "construction": "q3",
                "subject_side": subject_side,
                "side_source": side_source,
            })

        subject_crop, plate_crop = (
            (right_crop, left_crop) if subject_side == "right"
            else (left_crop, right_crop)
        )

        plate = _crop_to(frame, plate_crop, work / "plate.jpg")
        subject = _crop_to(frame, subject_crop, work / "subject.jpg")
        cutout = _matte(subject, work / "cutout.png")

        # OFF by default, and this is a finding rather than a preference.
        #
        # Alpha geometry cannot tell which traced person is the defendant. On
        # the Thompson frame the matte also caught a standing bystander whose
        # head is higher in frame, so the "apex" belonged to him and the arrow
        # landed first in the headline and then on the judge's hair. Choosing
        # the right head needs face detection; until that exists the approved
        # fixed tip is the more reliable of two imperfect options, and every
        # candidate is eyeballed before anything posts anyway.
        if cfg.get("measure_arrow", False):
            measured = _measured_arrow_tip(
                plate, work, float(cfg.get("subject_panel_w", 0.38))
            )
            if measured:
                log.info("  thumbnail: arrow tip measured to (%.3f, %.3f), "
                         "clear of the subject's head", *measured)
                tip = list(measured)

        cmd = [sys.executable, str(BUILDER),
               "--bg", str(plate), "--subject", str(subject),
               "--cutout", str(cutout),
               "--white", white_part, "--yellow", yellow_part,
               # 0.52, up from 0.38. Nathan, 2026-08-18: "judge boyd could be
               # bigger". 0.38 was a panel-width read off a different channel;
               # @courtroomtime's hero faces measure 0.354 of frame HEIGHT and
               # ours were landing well under that at 0.38 W.
               "--subject-w", str(float(cfg.get("subject_w", 0.52))),
               "--subject-cx", str(float(cfg.get("subject_cx", 0.78))),
               "--out", str(out)]

        # Arrow OFF by default. Two reasons, both measured, neither a taste call:
        #
        # 1. It is NOISE. Across 60 measured thumbnails the red arrow appears in
        #    4/6 winners and 4/4 losers - it does not separate them.
        # 2. A fixed tip cannot know where anyone is standing, and it landed on
        #    a defendant's face three separate times (Thompson twice, Hernandez
        #    once, straight through her glasses). Auto-placement was tried and
        #    is worse: alpha geometry picks the tallest traced person, who is
        #    usually a bystander, so it went into the headline instead.
        #
        # Turning it on again needs face detection, not a better constant.
        if cfg.get("arrow", False):
            cmd += ["--arrow", f"{float(tip[0]):.3f},{float(tip[1]):.3f}"]

        _run_builder(cmd, out)
        if cfg.get("grade", True):
            grade(out, cfg.get("grade_params"))
            log.info("  thumbnail: graded for feed contrast")
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def grade(path: Path, cfg: dict[str, Any] | None = None) -> Path:
    """File-in-place wrapper around `grade_image`.

    WARNING: if the file already has type burned into it, this grades the type
    too. `render.py` documents why that is wrong for video — "grading after
    `ass=` would lift the caption white too ... it would clip the text edges and
    eat the black outline that makes them readable" — and the same applies here.
    Prefer `grade_image` on the picture BEFORE the type is drawn.
    """
    cfg = cfg or {}
    with Image.open(path) as im:
        out = grade_image(im.convert("RGB"), cfg)
    out.save(path, "JPEG", quality=int(cfg.get("jpeg_quality", 92)), subsampling=0)
    return path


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


def _run_builder(cmd: list[str], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not out.is_file():
        # Both streams, not stderr-first: a builder that exits through SystemExit
        # leaves its diagnostics ("defendant: no scrubs found") on stdout while
        # the message lands on stderr, and keeping only one of them cost a
        # diagnosis on 2026-09-16.
        stream_tails = [
            "\n".join(stream.strip().splitlines()[-6:])
            for stream in (proc.stderr or "", proc.stdout or "")
            if stream.strip()
        ]
        tail = "\n".join(stream_tails)
        raise RuntimeError(f"{Path(cmd[1]).name} failed: {tail}")
    return out


# ---------------------------------------------------------------- thumbnail.mode (2026-09-06)
#
# `direct_gen` (Nathan, 2026-09-06): the finished thumbnails are GENERATED by
# the image model from the real assets and the story (tools/thumb_direct.py,
# proven through the Claude<->Codex bridge), three concept families per case,
# QC'd here. The legacy construction below stays as the fallback until the
# new mode proves itself.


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


def _tile_faces(frame_img, crop, expression, role):
    """Blendshapes of the subject in one Zoom tile (defendant: leftmost of the
    two largest faces, the same rule as subject_face)."""
    import numpy as np
    w, h, x, y = crop
    tile = frame_img.crop((x, y, x + w, round(y + h * .93))).convert('RGB')
    faces = expression.blendshapes(np.asarray(tile)[:, :, ::-1].copy())
    if not faces:
        return None, tile
    faces.sort(key=lambda f: f['box'][2] * f['box'][3], reverse=True)
    face = min(faces[:2], key=lambda f: f['box'][0]) if role == 'defendant' else faces[0]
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
            shapes, tile = _tile_faces(frame_img, crops[role], expression, role)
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


def subject_face(image: "Image.Image", role: str) -> tuple[float, float, float, float]:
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
    faces.sort(key=lambda f: f[2] * f[3], reverse=True)
    # The defendant stands at the left lectern; counsel is the other large face.
    return min(faces[:2], key=lambda f: f[0]) if role == 'defendant' else faces[0]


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
        tiles = render.detect_tile_crops(source)
        if tiles is None:
            raise ValueError("A/B/C layouts need identifiable Boyd and defendant tiles")
        side, side_source = _judge_tile_side(frame, tiles, cfg)
        candidates = list(work.glob('cand_*.png')) or [frame]
        try:
            frame = choose_frame(candidates, tiles[0 if side == 'left' else 1])
        except ModuleNotFoundError as exc:
            if exc.name != "mediapipe":
                raise
            log.warning("  packaging: expression ranking unavailable; using the sharpest source frame")
        # Where the chosen candidate sits in the video, so the frame is traceable.
        start = max(0.0, around - window / 2)
        step = window / max(1, samples - 1) if samples > 1 else 0.0
        try:
            frame_video_s = round(start + int(Path(frame).stem.split("_")[-1]) * step, 3)
        except ValueError:
            frame_video_s = round(around, 3)
        crops = [tuple(map(int, crop.removeprefix("crop=").split(":"))) for crop in tiles]
        expr = None
        if cfg.get("expression_search", True):
            role_crops = dict(zip(("boyd", "defendant"), crops if side == "left" else crops[::-1]))
            try:
                expr = expressive_frames(source, offset, case, role_crops, work, cfg)
            except ModuleNotFoundError as exc:
                if exc.name != "mediapipe":
                    raise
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
        faces = {role: subject_face(im, role)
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


def build_locked_pairs(source: Path, offset: float, case: dict, pkg: dict,
                       review_dir: Path, cfg: dict) -> dict:
    """LOCAL COMPOSITOR - off by default (packaging.thumbnail.local_compositor).

    Nathan rejected its output 2026-09-24 ("you ruined those short thumbnails");
    the default route is cover_gen (generation from real frames). Kept so the
    flag can bring it back for comparison. Under the 2026-09-28 rule its B
    (which carries an arrow) no longer passes readiness.
    """
    from . import locked_packaging, packaging_art
    from .artifacts import require_thumbnail
    from .readiness import sha256_file

    pairs = locked_packaging.validate(pkg)
    paths, records = {}, {}
    with tempfile.TemporaryDirectory(prefix="locked-thumbs-", dir=review_dir) as temp:
        work = Path(temp)
        subjects_record = prepare_packaging_frames(source, offset, case, review_dir, cfg)
        side, side_source = subjects_record['subject_side'], subjects_record['side_source']
        faces = subjects_record['faces']
        with Image.open(subjects_record['boyd']) as im:
            boyd = im.convert('RGB')
        with Image.open(subjects_record['defendant']) as im:
            defendant = im.convert('RGB')

        for label in "ABC":
            pair = pairs[label]
            text, yellow = pair["thumbnail_text"], pair["thumbnail_yellow"]
            staged = work / f"{label}.png"
            canvas,geometry=packaging_art.landscape(label,defendant,boyd,faces,pair)
            canvas.save(staged)
            require_thumbnail(staged)
            paths[label] = str((review_dir / staged.name).resolve())
            records[label] = {"layout": pair["layout"], "title": pair["title"],
                              "thumbnail_text": text, "thumbnail_yellow": yellow,
                              "thumbnail_yellow_words": pair["thumbnail_yellow_words"],
                              "sha256": sha256_file(staged),"geometry":geometry}
        # Do not replace the previous usable set until all three rendered.
        for label in "ABC":
            (work / f"{label}.png").replace(paths[label])
    recommended = pkg["recommended_pair"]
    receipt = {"mode": locked_packaging.VERSION, "complete": True,
               "file_path": paths[recommended], "recommended_pair": recommended, "candidates": paths,
               "variants": records, "subject_side": side, "side_source": side_source,
               "status": "candidate", "review": "required", "model_calls_used": 0,
               "images_generated_total": 0}
    (review_dir / "thumbnail_copy.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    return receipt


def build_for_mode(cfg: dict[str, Any] | None, direct, legacy):
    """Run `direct` when cfg.mode == direct_gen and return its result; on
    None or any exception fall back to `legacy`. Both are zero-arg callables
    so the caller decides what each one does."""
    mode = str((cfg or {}).get("mode", "legacy")).lower()
    if mode == "direct_gen":
        try:
            r = _direct_build(direct)
            if r:
                return r
            log.warning("thumbnail direct_gen produced no accepted set; falling back to legacy")
        except Exception as exc:  # noqa: BLE001
            log.warning("thumbnail direct_gen failed (%s); falling back to legacy", exc)
        # Under direct_gen the legacy compositor is only the fallback. When it
        # raises too (2026-09-06: "cannot identify the defendant - pick another
        # frame" on Alonzo, after the long-form had rendered), the case keeps
        # its renders and the manifest records the missing thumbnail for the
        # direct_gen re-run (scripts/thumb_direct_rerun.py). In legacy mode the
        # exception still propagates: there a crash is the only signal.
        try:
            return _legacy_build(legacy)
        except Exception as exc:  # noqa: BLE001
            log.error("thumbnail legacy fallback failed too (%s); thumbnail MISSING, case continues", exc)
            return {"file_path": None, "status": "missing", "review": "required",
                    "mode": "none", "error": f"direct_gen and legacy both failed: {exc}"}
    return _legacy_build(legacy)


def _direct_build(direct):
    return direct()


def _legacy_build(legacy):
    return legacy()


def build_direct(source: Path, offset: float, case: dict[str, Any], pkg: dict[str, Any],
                 out_dir: Path, cfg: dict[str, Any] | None = None, *, resume: bool = False) -> dict[str, Any] | None:
    """The daily route's entry to direct_gen: a case dict assembled from the
    run (video, hook, packaging quote/description) instead of cases.json.
    Returns {file_path (the A control), candidates, manifest} or None."""
    from .pipeline import split_thumbnail_quote  # lazy: pipeline imports this module
    if pkg.get("producer_brain"):
        from .thumbnail_copy import require_review
        require_review(pkg)
    sys.path.insert(0, str(ROOT / "tools"))
    import thumb_direct as TD  # noqa: E402
    white, yellow = split_thumbnail_quote(pkg)
    # one work dir per case: the old fallback "case" made every route case share
    # thumbwork/case and reuse the first case's extracted defendant (2026-09-06)
    key = str(case.get("case_key") or case.get("key") or Path(source).stem).replace(":", "_")
    cdict = {
        "_key": key, "video": str(source), "offset": float(offset),
        "plate_t": float(case.get("hook_start_s", 0.0)), "call_t": float(case.get("start_s", 0.0)),
        "case_from": float(case.get("start_s", 0.0)), "case_to": float(case.get("end_s", 1e12)),
        "transcript": case.get("transcript") or "",
        "white": white, "yellow": yellow,
        "defendant": str(case.get("defendant_name") or case.get("defendant") or ""),
        "note": str(pkg.get("description") or pkg.get("summary") or ""),
        "story_angle": str(pkg.get("story_angle") or pkg.get("hook") or ""),
        "title_candidates": [
            str(pair.get("title") or "") for pair in pkg.get("packaging_pairs", [])
        ],
        "concept_directions": {
            str(pair.get("label") or ""): {
                "title": str(pair.get("title") or ""),
                "thumbnail_text": str(pair.get("thumbnail_text") or ""),
                "hypothesis": str(pair.get("thumbnail_hypothesis") or ""),
                "direction": pair.get("thumbnail_direction") or {},
            }
            for pair in pkg.get("packaging_pairs", [])
        },
        "hearing_date": str(case.get("hearing_date") or ""),
    }
    dcfg = dict((cfg or {}).get("direct") or {})
    work = out_dir / "thumb_direct_work"
    resume_args = {"resume": True} if resume else {}
    manifest = TD.run_case(key, out_dir / "thumb_direct", work, None, cfg=dcfg, case_dict=cdict, **resume_args)
    finals = manifest.get("finals") or {}
    complete = bool(manifest.get("complete")) and set(finals) == {"A", "B", "C"}
    return {"file_path": finals.get("A"), "status": "candidate" if complete else "incomplete",
            "review": "required",
            "candidates": finals, "contact_sheet": manifest.get("contact_sheet"),
            "manifest": str(out_dir / "thumb_direct" / "manifest.json"), "mode": "direct_gen",
            "model": str((manifest.get("config") or {}).get("model") or ""),
            "complete": complete,
            "images_generated_total": int(manifest.get("images_generated_total") or 0),
            "model_calls_used": int(manifest.get("model_calls_used") or 0)}
