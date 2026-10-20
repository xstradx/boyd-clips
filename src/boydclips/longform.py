"""The long-form: ONE entry point, SPEC §4, gated on the finished file.

    build_longform(source, offset, windows, words, cfg, out_path, case=...)

Current duration rule (2026-10-16): story decides length, up to 20 minutes.
Legacy branded route: the sting fades in, then the
hearing starts at "court is calling"; the Zoom logo is cropped out; high
bitrate; chronological, never reordered; PAUSES STAY - "only cut if the screen
goes black or she says shes gonna call them back in a couple min"; the
watermark on the body only, never on the sting.

Before this module the long-form half of Pipeline.produce() was one of six
ways to build a long-form (scripts/rebuild_longform.py, build_case_longform.py,
build_arc.py, build_thompson_longform.py, build_compilation.py), each with its
own constants, its own sting path, its own dead-air rule and no check on what
it wrote. Every rule below now lives here once, and the finished file is
measured (post_render_gate) before anything downstream sees it: a gate failure
raises LongformGateError. There is no eight-minute padding requirement.
"""

from __future__ import annotations

import json
import math
import logging
import subprocess
from pathlib import Path
from typing import Any, Sequence

from . import capfit, render
from .render import Segment

log = logging.getLogger("boydclips.longform")

# SPEC §4: "8-20 minutes". Config output.longform.min/max_duration_s may only
# tighten these, and the gate reads the config numbers.
# Current direction: a complete story may be shorter than eight minutes.
# Keep the upper cap and configurable technical lower bound, with no padding.
SPEC_MIN_S, SPEC_MAX_S = 0.0, 1200.0

# Post-render gate defaults (config output.longform.gate overrides).
GATE_DEFAULTS: dict[str, float] = {
    "loudness_tolerance_lu": 1.0,     # -14 +/- 1 LUFS integrated
    "true_peak_max_dbtp": -1.0,       # master_audio targets -1.5 dBTP
    "min_video_kbps": 1500.0,         # see config for the measurement behind it
    "fade_black_luma": 8.0,           # first sting frame at most this bright
    "sting_match_mad": 6.0,           # rendered sting vs sting file, offset-corrected MAD
    "sting_box_p90": 10.0,            # mark box on the sting vs the sting file
    "watermark_ring_picture_frac": 0.6,
    "body_samples": 8,
}


class LongformHold(RuntimeError):
    """Editorial hold: the hearing cannot make a SPEC §4 long-form (too short
    once cut). run_daily() records it and moves on; nothing is rendered."""


class LongformGateError(RuntimeError):
    """The finished long-form failed a post-render check. The file stays on
    disk for inspection; the gate record is written beside it."""


# ------------------------------------------------------------------ helpers


def resolve_sting(lf_cfg: dict[str, Any]) -> Path:
    """The branded sting, or an error. There is no path that renders a
    long-form without it: not a missing asset, not intro_enabled: false."""
    if lf_cfg.get("intro_enabled", True) is False:
        raise LongformGateError(
            "output.longform.intro_enabled is false, but SPEC §4 requires the branded "
            "sting on every long-form; refusing to render without it")
    intro = render.resolve_intro(lf_cfg.get("intro_path"))
    if intro is None:
        raise LongformGateError(
            "the branded sting was not found (output.longform.intro_path / the brand "
            "folders); refusing to render a long-form without it")
    return intro


def exchange_start(case: dict[str, Any] | None, lo: float, hi: float) -> tuple[float | None, str]:
    """Earliest known second of the defendant's exchange inside [lo, hi]: the
    money moment, the hook, or the first Short beat. The court-call search
    never runs past it."""
    case = case or {}
    cands: list[tuple[Any, str]] = [((case.get("editorial") or {}).get("money_moment_s"),
                                     "editorial.money_moment_s"),
                                    (case.get("hook_start_s"), "hook_start_s")]
    for seg in case.get("short_segments") or []:
        if isinstance(seg, dict):
            cands.append((seg.get("start_s"), "short_segments"))
    best: tuple[float | None, str] = (None, "none on the case")
    for v, src in cands:
        try:
            t = float(v)
        except (TypeError, ValueError):
            continue
        if lo < t <= hi and (best[0] is None or t < best[0]):
            best = (t, src)
    return best


def _all_court_calls(words: Sequence[Any], lo: float, hi: float) -> list[float]:
    """Every "court is calling" in [lo, hi]: the recall points a call-back cut
    may resume at."""
    out: list[float] = []
    t = lo
    while t < hi:
        rec = render.court_call_search(words, [Segment(t, hi)], max_wait_s=hi - t, lead_s=0.0)
        if not rec["found"]:
            break
        out.append(float(rec["call_s"]))
        t = float(rec["call_s"]) + 1.0
    return out


def _gray(path: Path, t: float, size: tuple[int, int] | None = None):
    """One luma frame at `t` (seconds), optionally scaled."""
    import numpy as np

    vf = ["-vf", f"scale={size[0]}:{size[1]}"] if size else []
    w, h = size if size else render.probe_dimensions(path)
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, t):.3f}", "-i", str(path),
         "-frames:v", "1", *vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, timeout=120,
    )
    if len(proc.stdout) != w * h:
        raise RuntimeError(f"could not decode a frame of {Path(path).name} at {t:.2f}s")
    return np.frombuffer(proc.stdout, np.uint8).reshape(h, w).astype(np.float32)


def ring_picture_fraction(frame, box: Sequence[int], inner: int = 3, outer: int = 14) -> float:
    """Share of the ring just outside `box` = [x0, y0, x1, y1] that is picture
    (luma above render.PICTURE_LEVEL). A mark on a letterbox band has a black
    ring; a mark on footage has a lit one."""
    import numpy as np

    h, w = frame.shape
    x0, y0, x1, y1 = (int(v) for v in box)
    X0, Y0 = max(0, x0 - outer), max(0, y0 - outer)
    X1, Y1 = min(w, x1 + outer), min(h, y1 + outer)
    mask = np.zeros((h, w), bool)
    mask[Y0:Y1, X0:X1] = True
    mask[max(0, y0 - inner):min(h, y1 + inner), max(0, x0 - inner):min(w, x1 + inner)] = False
    if not mask.any():
        return 0.0
    return float((frame[mask] > render.PICTURE_LEVEL).mean())


def _video_kbps(path: Path) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=bit_rate", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    try:
        return float(proc.stdout.strip().rstrip(",")) / 1000.0
    except ValueError:
        return 0.0


# --------------------------------------------------------------------- gate


def post_render_gate(path: Path, record: dict[str, Any], lf_cfg: dict[str, Any]) -> dict[str, Any]:
    """Measure the FINISHED long-form against SPEC §4. Returns
    {"ok": bool, "checks": [{"check", "ok", "value", "want"}...]}.

    Every check reads the file, not the settings that produced it: the
    sting's pixels at its own timestamps, the logo matcher on body frames,
    the ring of picture around the mark, integrated loudness and true peak
    from ebur128, the encoded video bitrate.
    """
    import numpy as np

    g = dict(GATE_DEFAULTS)
    g.update({k: float(v) for k, v in (lf_cfg.get("gate") or {}).items() if k in GATE_DEFAULTS})
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, value: Any, want: str) -> None:
        checks.append({"check": name, "ok": bool(ok), "value": value, "want": want})

    path = Path(path)
    dur = render.probe_duration(path)
    floor = float(lf_cfg.get("min_duration_s", SPEC_MIN_S))
    cap = float(lf_cfg.get("max_duration_s", SPEC_MAX_S))
    if record.get("is_moment"):
        check("duration", math.isfinite(dur) and 0 < dur <= cap + 0.5, round(dur, 2),
              f"<= {cap:.0f}s (moment: the 8-minute floor does not apply)")
    else:
        check("duration", math.isfinite(dur) and 0 < dur and floor - 0.5 <= dur <= cap + 0.5,
              round(dur, 2), f"positive duration, {floor:.0f}-{cap:.0f}s")

    w, h = render.probe_dimensions(path)
    want_wh = list(lf_cfg.get("resolution", [1920, 1080]))
    check("canvas", [w, h] == want_wh, f"{w}x{h}", f"{want_wh[0]}x{want_wh[1]}")

    # -- sting present, faded in, unmarked
    intro = Path(record["intro_path"])
    intro_s = float(record["intro_s"])
    t_sting = float(record.get("coldopen_s") or 0.0)
    fade = float(record.get("intro_fade_in_s", 0.0))
    small = (640, 360)
    first = _gray(path, t_sting + 0.001, small)
    check("sting fades in from black", fade > 0 and float(first.mean()) <= g["fade_black_luma"],
          round(float(first.mean()), 2), f"fade > 0 and first sting frame luma <= {g['fade_black_luma']}")
    # The rendered sting against the sting FILE, best of +/-3 frames, after
    # removing the global level offset (the sting file and the render differ
    # by a constant ~4 levels of range conversion, measured on sting_v2).
    probe_t = min(intro_s - 0.2, max(fade + 0.4, intro_s * 0.55))
    got = _gray(path, t_sting + probe_t, small)
    best = None
    for k in range(-3, 4):
        ref = _gray(intro, max(0.0, probe_t + k / 30.0), small)
        d = got - ref
        d = np.abs(d - np.median(d))
        if best is None or d.mean() < best[0]:
            best = (float(d.mean()), d)
    mad, diff = best
    check("sting present", mad <= g["sting_match_mad"], round(mad, 2),
          f"frame at {probe_t:.2f}s matches the sting file (offset-corrected MAD <= {g['sting_match_mad']})")
    wm = record.get("watermark") or {}
    if wm.get("box_canvas"):
        # The mark on the sting shows as a LOCAL difference in its own box.
        # Measured on the real sting_v2 + wm_brand_halo_40 at 0.45: p90 of the
        # box difference 1 as rendered, 30+ with the mark burned on.
        bx = wm["box_canvas"]
        sx, sy = small[0] / w, small[1] / h
        b = [int(bx[0] * sx), int(bx[1] * sy), int(np.ceil(bx[2] * sx)), int(np.ceil(bx[3] * sy))]
        p90 = float(np.percentile(diff[b[1]:b[3], b[0]:b[2]], 90))
        check("no watermark on the sting", p90 <= g["sting_box_p90"], round(p90, 2),
              f"p90 difference in the mark's box on the sting <= {g['sting_box_p90']}")

    # -- body frames: logo absent, mark on picture
    body0 = t_sting + intro_s + 0.5
    n = int(g["body_samples"])
    times = [body0 + (dur - body0 - 0.5) * (i + 0.5) / n for i in range(n)]
    body = np.stack([_gray(path, t) for t in times])
    logo = render.detect_zoom_logo(frames=body)
    check("zoom logo absent", not logo["found"], round(logo["score"], 3),
          f"no static wordmark match >= {render.ZOOM_LOGO_MIN_SCORE} on the body frames")
    if wm.get("box_canvas"):
        fr = [ring_picture_fraction(f, wm["box_canvas"]) for f in body]
        ring = float(np.median(fr))
        check("watermark on picture", ring >= g["watermark_ring_picture_frac"], round(ring, 3),
              f"median share of picture around the mark >= {g['watermark_ring_picture_frac']}")
    else:
        check("watermark on picture", False, None, "a watermark placement record")

    # -- loudness
    ma = render.master_audio_module()
    i_lufs, lra, tp = ma.measure(str(path))
    check("loudness", abs(i_lufs - ma.TARGET_I) <= g["loudness_tolerance_lu"], round(i_lufs, 2),
          f"{ma.TARGET_I} +/- {g['loudness_tolerance_lu']} LUFS")
    check("true peak", tp <= g["true_peak_max_dbtp"], round(tp, 2),
          f"<= {g['true_peak_max_dbtp']} dBTP")

    # -- bitrate
    kbps = _video_kbps(path)
    check("video bitrate", kbps >= g["min_video_kbps"], round(kbps, 1), f">= {g['min_video_kbps']:.0f} kbps")

    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "logo_best_box": logo.get("best_box"), "lra_lu": round(lra, 2)}


# ------------------------------------------------------------- the entry point


def _public(plan: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in plan.items() if not k.startswith("_")}


def build_longform(
    *,
    source: Path,
    offset: float,
    windows: Sequence[tuple[float, float]],
    words: Sequence[Any],
    lf_cfg: dict[str, Any],
    out_path: Path,
    case: dict[str, Any] | None = None,
    is_moment: bool = False,
    crop_override: str | None = None,
    download: dict[str, Any] | None = None,
    mute_spans: Sequence[Sequence[float]] = (),
) -> dict[str, Any]:
    """Plan, render and gate one long-form. Returns the manifest record.

    `windows` are the hearing's sittings in SOURCE seconds, padded, in order;
    `offset` is the source time of `source`'s first decoded frame (the
    section sidecar's t0). Raises LongformHold (editorial: too short once cut)
    or LongformGateError (a SPEC §4 property is missing from the file).
    `mute_spans` (SOURCE seconds) are silenced wherever they play
    (SAFETY_RULES R3) and recorded under "mutes".
    """
    lf_cfg = dict(lf_cfg)
    case = dict(case or {})
    source = Path(source)
    out_path = Path(out_path)

    # 0. The sting. First, so a missing asset costs nothing.
    intro = resolve_sting(lf_cfg)
    intro_s = render.probe_duration(intro)
    fade_in = float(lf_cfg.get("intro_fade_in_s", render.INTRO_FADE_IN_S))

    pieces = sorted((Segment(float(a), float(b)) for a, b in windows), key=lambda s: s.start_s)
    if not pieces:
        raise LongformHold("no hearing windows to render")
    lo, hi = pieces[0].start_s, pieces[-1].end_s
    src_dur = render.probe_duration(source)
    if offset > lo + 0.05 or offset + src_dur < hi - 0.5:
        raise LongformGateError(
            f"source covers {offset:.2f}-{offset + src_dur:.2f}, the hearing needs {lo:.2f}-{hi:.2f}")

    # 1. "court is calling" (SPEC §4), bounded by the exchange it must precede.
    ex_s, ex_src = exchange_start(case, lo, hi)
    court = {"enabled": bool(lf_cfg.get("start_at_court_call", True))}
    if court["enabled"]:
        rec = render.court_call_search(
            words, pieces,
            max_wait_s=float(lf_cfg.get("court_call_max_wait_s", 600.0)),
            lead_s=float(lf_cfg.get("court_call_lead_s", 0.08)),
            not_after_s=ex_s)
        court.update(rec, exchange_start_s=ex_s, exchange_source=ex_src)
        if rec["found"]:
            call = float(rec["start_s"])
            pieces = [Segment(max(p.start_s, call), p.end_s) for p in pieces if p.end_s > call]
            log.info("  opening: body enters on 'court is calling' at %.2fs (+%.1fs)",
                     call, call - lo)
        else:
            log.warning("  opening: %s", rec["reason"])

    # 2. The frame: crop out the Zoom logo, find picture for the mark. Planned
    #    from frames inside the hearing, not the download margin.
    body_lo, body_hi = pieces[0].start_s - offset, pieces[-1].end_s - offset
    frames = render.sample_gray_frames(source, int(lf_cfg.get("frame_samples", 16)),
                                       t0=body_lo, t1=body_hi)
    frame = render.plan_longform_crop(frames=frames)
    crop = frame["crop"] if crop_override is None else crop_override
    if crop_override is not None:
        frame["crop_override"] = crop_override
    wm = render.plan_watermark_anchor(frame, lf_cfg)
    log.info("  frame: %s (%s); logo %s; mark at y=%s right_x=%s",
             crop, frame["strategy"],
             f"at {frame['logo']['box']} score {frame['logo']['score']}" if frame["logo"]["found"]
             else "not found", wm.get("watermark_y"), wm.get("watermark_right_x"))

    # 3. SPEC §4 cuts: black screen, explicit call-back. Pauses stay.
    black_file = render.detect_black_spans(
        source, crop, min_s=float(lf_cfg.get("black_min_s", render.BLACK_MIN_S)))
    black = [(a + offset, b + offset) for a, b in black_file]
    callbacks = render.find_callbacks(words, pieces[0].start_s, hi)
    resumes = _all_court_calls(words, pieces[0].start_s, hi)
    raw_s = sum(p.duration for p in pieces)
    pieces, cuts = render.plan_spec_cuts(pieces, black, callbacks, resumes)
    cut_s = raw_s - sum(p.duration for p in pieces)
    log.info("  cuts: %d black-screen / call-back cut(s), %.1fs removed; pauses kept",
             sum(1 for c in cuts if c.get("cut")), cut_s)

    # 4. Duration: SPEC 8-20 min on the finished file (sting included).
    floor = max(SPEC_MIN_S, float(lf_cfg.get("min_duration_s", SPEC_MIN_S)))
    cap = min(SPEC_MAX_S, float(lf_cfg.get("max_duration_s", SPEC_MAX_S)))
    lf_cfg["min_duration_s"], lf_cfg["max_duration_s"] = floor, cap
    coldopen_on = bool(lf_cfg.get("coldopen_enabled", False))
    reserve = intro_s + (float(lf_cfg.get("coldopen_max_s", render.COLDOPEN_MAX_S)) if coldopen_on else 0.0)
    planned = sum(p.duration for p in pieces)
    if planned + intro_s < floor and not is_moment:
        raise LongformHold(
            f"hearing is {planned:.0f}s after the SPEC §4 cuts ({planned + intro_s:.0f}s with the "
            f"sting), under the {floor:.0f}s long-form floor (SPEC §4: 8-20 min)")
    cap_plan = None
    if planned + reserve > cap:
        gaps = capfit.word_gaps(words, pieces[0].start_s, hi)
        cap_plan = capfit.plan_cap_fit(pieces, cap - reserve, case, lf_cfg.get("cap_fit") or {},
                                       gaps=gaps)
        pieces = cap_plan.pieces
        planned = sum(p.duration for p in pieces)
        for line in capfit.describe(cap_plan).splitlines():
            log.warning("  cap: %s", line)
    starts = [p.start_s for p in pieces]
    if starts != sorted(starts):
        raise LongformGateError("long-form pieces are out of chronological order; "
                                "refusing to render reordered proceedings")
    selection = case.get("source_selection_receipt") or {}
    if selection:
        from .source_selection import SelectionHold, require_story_spans
        try:
            require_story_spans(selection, [[p.start_s,p.end_s] for p in pieces])
        except SelectionHold as exc:
            raise LongformHold(str(exc)) from exc

    # 5. Cold open (R49), when enabled.
    coldopen = None
    coldopen_note = "disabled"
    if coldopen_on:
        mm, mm_src = capfit.resolve_money_moment(case, pieces[0].start_s, hi)
        coldopen, coldopen_note = render.coldopen_span(words, mm, pieces)
        coldopen_note = f"{coldopen_note} (moment from {mm_src})"

    # 6. Loudness, pass one: measure exactly the body audio.
    master = render.measure_body_loudness(source, pieces, offset)
    log.info("  audio: body measures %.1f LUFS -> %+.1f dB to %.0f LUFS",
             master["input_i"], master["gain_db"], master["target_i"])
    lf_cfg.setdefault("audio_bitrate", master["audio_bitrate"])
    sting_master = render.measure_sting_loudness(intro, master["ceiling_dbfs"])
    if sting_master:
        log.info("  audio: sting measures %.1f LUFS -> %+.1f dB to %.0f LUFS",
                 sting_master["input_i"], sting_master["gain_db"], sting_master["target_i"])

    # 7. Render.
    log.info("  render: long-form (%d pieces, %.0fs body + %.1fs sting)", len(pieces), planned, intro_s)
    duration = render.render_longform(
        source, offset, pieces, lf_cfg, out_path, crop=crop, intro=intro,
        watermark_y=wm.get("watermark_y"), watermark_right_x=wm.get("watermark_right_x"),
        coldopen=coldopen, audio_master=master, intro_master=sting_master, mute_spans=mute_spans)
    body_at = (coldopen[1] - coldopen[0] if coldopen else 0.0) + intro_s
    mutes = {"rule": "SAFETY_RULES R3: contact details muted, not rejected",
             "source_s": [[float(a), float(b)] for a, b in mute_spans],
             "output_s": ([[a, b] for a, b in render.map_spans_to_timeline(mute_spans, [Segment(*coldopen)])]
                          if coldopen else [])
             + [[round(a + body_at, 3), round(b + body_at, 3)]
                for a, b in render.map_spans_to_timeline(mute_spans, pieces)]}
    if mutes["source_s"]:
        log.info("  mutes: %d span(s) -> %s s in the file", len(mutes["source_s"]), mutes["output_s"])

    record: dict[str, Any] = {
        "file_path": str(out_path),
        "duration_s": duration,
        "is_moment": bool(is_moment),
        "intro_path": str(intro), "intro_s": round(intro_s, 3), "intro_fade_in_s": fade_in,
        "coldopen": {"span": list(coldopen) if coldopen else None, "note": coldopen_note},
        "coldopen_s": round(coldopen[1] - coldopen[0], 3) if coldopen else 0.0,
        "cap_fit": cap_plan.as_dict() if cap_plan else None,
        "court_call": court,
        "mutes": mutes,
        "frame": _public(frame),
        "watermark": wm,
        "cuts": {"rule": "SPEC §4: pauses stay; only a black screen or an explicit call-back is cut",
                 "removed_s": round(cut_s, 3), "items": cuts,
                 "black_spans_s": [[round(a, 3), round(b, 3)] for a, b in black]},
        "loudness": {**{k: v for k, v in master.items() if k != "chain"},
                     "sting": {k: v for k, v in sting_master.items() if k != "chain"} if sting_master else None},
        "source_timeline": {
            "source_path": str(source.resolve()),
            "offset_s": offset,
            "segments": [[p.start_s, p.end_s] for p in pieces],
            "court_call_start_s": court.get("start_s"),
            "intro_path": str(intro),
            "intro_duration_s": round(intro_s, 3),
            "download": download if download is not None else render.read_section_sidecar(source),
        },
    }

    # 8. The gate, on the finished file.
    gate = post_render_gate(out_path, record, lf_cfg)
    record["gate"] = gate
    out_path.with_name(out_path.name + ".gate.json").write_text(
        json.dumps(record, indent=1, default=str), encoding="utf-8")
    for c in gate["checks"]:
        log.info("  gate: %-26s %s  %s (want %s)", c["check"], "ok  " if c["ok"] else "FAIL",
                 c["value"], c["want"])
    if not gate["ok"]:
        bad = "; ".join(f"{c['check']}={c['value']} (want {c['want']})"
                        for c in gate["checks"] if not c["ok"])
        raise LongformGateError(f"{out_path.name} failed the long-form gate: {bad}")
    record["floor"] = render.stamp_floor(out_path)
    return record
