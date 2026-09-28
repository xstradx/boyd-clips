"""SPEC §4 long-form: each rule with a positive and a negative control.

Pure planning functions are tested on synthetic inputs; the entry point
(longform.build_longform) and its post-render gate are tested end to end on a
small synthetic Zoom-style recording, rendered for real with ffmpeg.
"""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from boydclips import longform, render
from boydclips.render import Segment
from boydclips.transcribe import Word

HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg not on PATH")
MAIN_WORK = Path(r"C:/Users/natha/Projects/boyd-clips/work")


def _words(text: str, t0: float, step: float = 0.3) -> list[Word]:
    return [Word(t0 + i * step, w) for i, w in enumerate(text.split())]


# ------------------------------------------------------------ court is calling


def test_court_call_found_late_in_the_first_sitting():
    """IDGfe1rPUQo:8024 calls its case at +402 s; the old 90 s window missed it."""
    words = _words("waiting on the other matter", 8020.0) + _words("court is calling cause 2024", 8426.0)
    rec = render.court_call_search(words, [Segment(8020.0, 8900.0)], max_wait_s=600, not_after_s=8700.0)
    assert rec["found"] and rec["call_s"] == pytest.approx(8426.0)
    assert rec["start_s"] == pytest.approx(8425.92)
    # control: the old 90 s window does not reach it, and says why
    old = render.court_call_search(words, [Segment(8020.0, 8900.0)], max_wait_s=90)
    assert not old["found"] and old["bound"] == "max_wait" and "original start kept" in old["reason"]


def test_court_call_after_the_exchange_is_not_used():
    words = _words("court is calling", 500.0)
    rec = render.court_call_search(words, [Segment(100.0, 900.0)], max_wait_s=600, not_after_s=400.0)
    assert not rec["found"] and rec["bound"] == "exchange_start"
    # control: with the exchange later, the same call is used
    assert render.court_call_search(words, [Segment(100.0, 900.0)], max_wait_s=600,
                                    not_after_s=600.0)["found"]


def test_court_call_in_a_later_sitting_is_the_recall_not_the_opening():
    words = _words("court is calling", 350.0)
    pieces = [Segment(100.0, 300.0), Segment(340.0, 600.0)]
    rec = render.court_call_search(words, pieces, max_wait_s=600)
    assert not rec["found"] and rec["bound"] == "first_sitting_end"
    aligned, call = render.align_body_to_court_call(words, pieces, max_wait_s=600)
    assert call is None and aligned == pieces


def test_exchange_start_takes_the_earliest_known_beat():
    case = {"editorial": {"money_moment_s": 700.0}, "hook_start_s": 650.0,
            "short_segments": [{"start_s": 640.0}, {"start_s": 900.0}]}
    assert longform.exchange_start(case, 100.0, 1000.0) == (640.0, "short_segments")
    assert longform.exchange_start({}, 100.0, 1000.0) == (None, "none on the case")


# ----------------------------------------------------- pauses stay, SPEC cuts


def test_a_long_silence_is_not_cut():
    """Pauses stay. plan_spec_cuts has no silence input at all; a 60 s silent
    stretch survives because nothing black and no call-back is in it."""
    pieces = [Segment(100.0, 400.0)]
    out, cuts = render.plan_spec_cuts(pieces, black_spans=[], callbacks=[], resumes=[])
    assert out == pieces and cuts == []


def test_black_screen_is_cut_with_a_pad():
    pieces = [Segment(100.0, 400.0)]
    out, cuts = render.plan_spec_cuts(pieces, [(200.0, 230.0)], [], [])
    assert out == [Segment(100.0, 200.1), Segment(229.9, 400.0)]
    assert cuts[0]["kind"] == "black screen" and cuts[0]["cut"]
    # control: a black span outside the pieces cuts nothing
    assert render.plan_spec_cuts(pieces, [(10.0, 40.0)], [], [])[0] == pieces


def test_callback_is_cut_only_up_to_the_recall():
    words = (_words("All right I'll call them back in a couple minutes.", 200.0)
             + _words("court is calling the case again", 500.0))
    cbs = render.find_callbacks(words, 100.0, 900.0)
    assert len(cbs) == 1 and cbs[0]["said_s"] == pytest.approx(200.9)
    resumes = [500.0]
    out, cuts = render.plan_spec_cuts([Segment(100.0, 900.0)], [], cbs, resumes)
    assert out[0].end_s == pytest.approx(cbs[0]["end_s"]) and out[1].start_s == pytest.approx(499.92)
    assert cuts[0]["kind"].startswith("call-back") and cuts[0]["cut"]
    # control: with no recall in the piece, nothing is cut and the note says so
    out2, cuts2 = render.plan_spec_cuts([Segment(100.0, 900.0)], [], cbs, [])
    assert out2 == [Segment(100.0, 900.0)] and cuts2[0]["cut"] is False


def test_resets_are_not_call_backs():
    for text in ("Norma recall this for the end of June.",
                 "We'll call you back in three weeks.",
                 "So when do you want to call this back? Next week."):
        assert render.find_callbacks(_words(text, 10.0), 0.0, 100.0) == [], text
    assert render.find_callbacks(_words("I'm going to call you back in a few minutes okay", 10.0),
                                 0.0, 100.0)


@needs_ffmpeg
def test_blackdetect_finds_a_black_screen_inside_the_crop_not_the_letterbox(tmp_path):
    src = tmp_path / "b.mp4"
    # 2-up band in a letterbox; the band goes black from 4 s to 7 s
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=640x180:rate=30:duration=10",
                    "-vf", "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,4,7)',"
                           "pad=640:360:0:90", "-c:v", "libx264", "-preset", "ultrafast", str(src)],
                   check=True)
    spans = render.detect_black_spans(src, crop="crop=640:180:0:90", min_s=2.0)
    assert len(spans) == 1 and spans[0][0] == pytest.approx(4.0, abs=0.3) and spans[0][1] == pytest.approx(7.0, abs=0.3)
    # control: the letterboxed frame (bars black by design) is not a black screen
    # outside that span, and a sub-2 s blink is not one either
    assert render.detect_black_spans(src, crop="crop=640:180:0:90", min_s=4.0) == []


# --------------------------------------------------------------- the Zoom logo


def _picture(h, w, rng):
    """A smooth, moving stand-in for court footage (a coarse random field
    upsampled), 20-170 luma."""
    coarse = rng.uniform(20, 170, (max(2, h // 40), max(2, w // 40))).astype(np.float32)
    return np.asarray(Image.fromarray(coarse).resize((w, h), Image.BILINEAR), np.float32)


def _logo_frame(w=1280, h=720, band=(180, 540), full=False, logo_w=136, logo_xy=(1094, 650),
                logo=True, seed=0):
    """Zoom's wordmark is alpha-blended white: fitted on X4fifbLpvYs as
    logo = 0.53 * picture + 114 (grey 114 over black, 184 over 132)."""
    rng = np.random.default_rng(seed)
    f = np.zeros((h, w), np.float32)
    if full:
        f[:, :] = _picture(h, w, rng)
    else:
        f[band[0]:band[1], :] = _picture(band[1] - band[0], w, rng)
    if logo:
        tpl = render._zoom_template()
        lh = int(round(tpl.shape[0] * logo_w / tpl.shape[1]))
        t = np.asarray(Image.fromarray((tpl * 255).astype(np.uint8)).resize((logo_w, lh)),
                       np.float32) / 255.0
        x, y = logo_xy
        region = f[y:y + lh, x:x + logo_w]
        f[y:y + lh, x:x + logo_w] = region * (1 - 0.47 * t) + 243.0 * 0.47 * t
    return f


def _stack(**kw):
    return np.stack([_logo_frame(seed=i, **kw) for i in range(6)])


def test_logo_below_a_letterbox_band_is_excluded_by_the_band_crop():
    plan = render.plan_longform_crop(frames=_stack())
    assert plan["logo"]["found"] and plan["crop"] == "crop=1280:360:0:180"
    x0, y0, x1, y1 = plan["logo"]["box"]
    assert y0 >= 180 + 360, "the crop ends above the wordmark"


def test_full_frame_logo_is_cut_off_the_bottom():
    plan = render.plan_longform_crop(frames=_stack(full=True))
    assert plan["strategy"] == "cut_bottom"
    w, h, x, y = (int(v) for v in plan["crop"].split("=")[1].split(":"))
    assert y + h <= plan["logo"]["box"][1] and plan["kept_picture_frac"] > 0.85


def test_large_logo_variant_is_found_too():
    plan = render.plan_longform_crop(frames=_stack(full=True, logo_w=198, logo_xy=(1027, 632)))
    assert plan["logo"]["found"] and plan["logo"]["box"][2] - plan["logo"]["box"][0] == pytest.approx(198, abs=8)


def test_no_logo_is_reported_as_not_found():
    plan = render.plan_longform_crop(frames=_stack(logo=False))
    assert not plan["logo"]["found"] and plan["logo"]["score"] < render.ZOOM_LOGO_MIN_SCORE
    assert plan["crop"] == "crop=1280:360:0:180"      # the letterbox still goes


@pytest.mark.skipif(not MAIN_WORK.is_dir(), reason="cached court sections not on this machine")
@pytest.mark.parametrize("name,layout", [
    ("7yu90PKaVB0/7yu90PKaVB0_2964_2939-3042.mp4", "letterbox"),      # autocrop kept the top of "zoom"
    ("X4fifbLpvYs/X4fifbLpvYs_6963_6939-7021.mp4", "full frame"),     # no crop at all kept the whole logo
])
def test_real_court_sources_lose_the_wordmark(name, layout):
    src = MAIN_WORK / name
    if not src.is_file():
        pytest.skip(f"{name} not cached")
    frames = render.sample_gray_frames(src, 10)
    plan = render.plan_longform_crop(frames=frames)
    assert plan["logo"]["found"], "positive control: the wordmark is in the source"
    w, h, x, y = (int(v) for v in plan["crop"].split("=")[1].split(":"))
    lx0, ly0, lx1, ly1 = plan["logo"]["box"]
    assert lx1 <= x or lx0 >= x + w or ly1 <= y or ly0 >= y + h, "crop overlaps the wordmark"
    # The OLD crop (detect_content_crop) did overlap it: the audit's defect.
    old = render.detect_content_crop(src)
    ow, oh, ox, oy = (int(v) for v in old.split("=")[1].split(":")) if old else (1280, 720, 0, 0)
    assert not (lx1 <= ox or lx0 >= ox + ow or ly1 <= oy or ly0 >= oy + oh)


# ------------------------------------------------------------------ watermark


def test_watermark_anchor_lands_on_picture_not_the_band(tmp_path):
    mark = tmp_path / "wm.png"
    Image.new("RGBA", (400, 160), (255, 255, 255, 255)).save(mark)
    plan = render.plan_longform_crop(frames=_stack())
    wm = render.plan_watermark_anchor(plan, {"resolution": [1920, 1080], "watermark": str(mark)})
    px, py, pw, ph = wm["picture_canvas"]
    x0, y0, x1, y1 = wm["box_canvas"]
    assert py <= y0 and y1 <= py + ph and px <= x0 and x1 <= px + pw
    assert wm["on_picture_frac"] >= 0.95
    # control: the canvas-corner default (what produce() used) is on the black band
    assert 67 < py, "the default top margin (67 px) sits inside the letterbox"


def test_ring_picture_fraction_tells_band_from_picture():
    frame = np.zeros((1080, 1920), np.float32)
    frame[270:810, :] = 120.0
    assert longform.ring_picture_fraction(frame, [1700, 340, 1815, 388]) == 1.0
    assert longform.ring_picture_fraction(frame, [1700, 67, 1815, 115]) == 0.0


# ------------------------------------------------------------------ the sting


def test_render_longform_refuses_to_run_without_the_sting(tmp_path):
    with pytest.raises(ValueError, match="sting"):
        render.render_longform(tmp_path / "x.mp4", 0.0, [Segment(0, 1)], {}, tmp_path / "o.mp4",
                               intro=None)


def test_resolve_sting_refuses_missing_and_disabled(monkeypatch):
    monkeypatch.setattr(render, "resolve_intro", lambda *a: None)
    with pytest.raises(longform.LongformGateError, match="not found"):
        longform.resolve_sting({})
    with pytest.raises(longform.LongformGateError, match="requires the branded sting"):
        longform.resolve_sting({"intro_enabled": False})


# ------------------------------------------------ end to end: build + gate


def _synthetic_recording(path: Path, seconds: float = 24.0, full_frame: bool = False,
                         quiet_db: float = -30.0) -> None:
    """A Zoom-style recording: a moving 2-up band in a letterbox (or a full
    frame), the grey "zoom" wordmark burned in bottom-right, a quiet tone."""
    logo = path.with_name("logo_rgba.png")
    tpl = Image.open(render.ZOOM_WORDMARK).convert("L")
    rgba = Image.new("RGBA", tpl.size, (129, 129, 129, 0))
    rgba.putalpha(tpl)
    rgba.save(logo)
    band = "testsrc2=size=1280x720:rate=30" if full_frame else "testsrc2=size=1280x360:rate=30"
    pad = "" if full_frame else ",pad=1280:720:0:180"
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", f"{band}:duration={seconds}",
                    "-i", str(logo),
                    "-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={seconds}",
                    "-filter_complex", f"[0:v]format=yuv420p{pad}[b];[b][1:v]overlay=1094:650,format=yuv420p[v];"
                                       f"[2:a]volume={quiet_db}dB[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
                    "-c:a", "aac", "-b:a", "192k", str(path)], check=True)


def _sting(path: Path, volume_db: float = 0.0) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=0x606060:size=640x360:rate=30:duration=1.6", "-f", "lavfi", "-i",
                    "sine=frequency=880:sample_rate=48000:duration=1.6",
                    "-af", f"volume={volume_db}dB", "-vf", "drawbox=x=200:y=120:w=240:h=120:color=white:t=fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(path)], check=True)


@pytest.fixture()
def e2e(tmp_path, monkeypatch):
    src = tmp_path / "src.mp4"
    _synthetic_recording(src)
    sting = tmp_path / "sting.mp4"
    _sting(sting)
    mark = tmp_path / "wm.png"
    # light, like the real TTT mark (the gate compares luma)
    Image.new("RGBA", (300, 120), (240, 240, 230, 255)).save(mark)
    monkeypatch.setattr(longform, "SPEC_MIN_S", 5.0)
    cfg = {"resolution": [640, 360], "fps": 30, "intro_path": str(sting), "intro_fade_in_s": 0.5,
           "watermark": str(mark), "watermark_opacity": 0.9, "min_duration_s": 5, "max_duration_s": 1200,
           "encode": {"mode": "crf", "preset": "ultrafast", "crf": 18}, "frame_samples": 8,
           "gate": {"min_video_kbps": 50}}
    words = _words("waiting room chatter here", 1002.0) + _words("court is calling cause 2025 CR 1", 1006.0)
    return {"src": src, "sting": sting, "cfg": cfg, "words": words, "tmp": tmp_path}


def _build(e2e, name="lf.mp4", **kw):
    args = dict(source=e2e["src"], offset=1000.0, windows=[(1001.0, 1023.0)], words=e2e["words"],
                lf_cfg=e2e["cfg"], out_path=e2e["tmp"] / name, case={}, download={"test": True})
    args.update(kw)
    return longform.build_longform(**args)


@needs_ffmpeg
def test_build_longform_meets_spec_and_passes_its_gate(e2e):
    rec = _build(e2e)
    checks = {c["check"]: c for c in rec["gate"]["checks"]}
    assert rec["gate"]["ok"], [c for c in rec["gate"]["checks"] if not c["ok"]]
    assert rec["court_call"]["found"] and rec["source_timeline"]["segments"][0][0] == pytest.approx(1005.92)
    assert rec["frame"]["crop"] == "crop=1280:360:0:180" and rec["frame"]["logo"]["found"]
    assert checks["zoom logo absent"]["ok"]
    assert abs(checks["loudness"]["value"] + 14.0) <= 1.0 and rec["loudness"]["input_i"] < -20
    assert checks["watermark on picture"]["value"] >= 0.6
    side = json.loads((e2e["tmp"] / "lf.mp4.gate.json").read_text(encoding="utf-8"))
    assert side["gate"]["ok"]
    # R40: the youtube-channel skill runs `floor_stamp.py check` before posting.
    import floor_stamp
    assert rec["floor"]["kind"] == "short" and floor_stamp.check(rec["file_path"], verbose=False)[0]


@needs_ffmpeg
def test_longform_mutes_r3_spans_where_they_play(e2e):
    """SAFETY_RULES R3: a span inside the hearing is silent in the file at its
    recorded output time; a span outside every window changes nothing."""
    from boydclips import cta
    rec = _build(e2e, name="muted.mp4", mute_spans=[(1012.0, 1015.0), (1030.0, 1032.0)])
    assert rec["gate"]["ok"], [c for c in rec["gate"]["checks"] if not c["ok"]]
    out = rec["mutes"]["output_s"]
    assert len(out) == 1                                        # the outside span maps to nothing
    body0 = rec["source_timeline"]["segments"][0][0]           # the body follows the sting
    a, b = out[0]
    assert (a, b) == pytest.approx((1012.0 - body0 + rec["intro_s"], 1015.0 - body0 + rec["intro_s"]), abs=0.01)
    pcm = cta._pcm(Path(rec["file_path"]), sr=16000)

    def rms_db(t0: float, t1: float) -> float:
        seg = pcm[int(t0 * 16000):int(t1 * 16000)]
        return float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9))

    assert rms_db(a + 0.1, b - 0.1) < -60                       # muted
    assert rms_db(a - 2.0, a - 0.2) > -30 and rms_db(b + 0.2, b + 2.0) > -30   # control: the tone plays
    side = json.loads((e2e["tmp"] / "muted.mp4.gate.json").read_text(encoding="utf-8"))
    assert side["mutes"]["output_s"] == out


def _integrated_lufs(path: Path, seconds: float) -> float:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-t", f"{seconds}", "-i", str(path),
                           "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True)
    return float(json.loads(proc.stderr[proc.stderr.rindex("{"):proc.stderr.rindex("}") + 1])["input_i"])


@needs_ffmpeg
def test_a_quiet_sting_is_brought_up_to_just_under_the_hearing(e2e):
    """2026-09-28 audit: sting_topple measured -30.8 LUFS in front of a -14 body."""
    quiet = e2e["tmp"] / "quiet_sting.mp4"
    _sting(quiet, volume_db=-30.0)
    assert _integrated_lufs(quiet, 1.6) < -40                      # the input really is quiet
    rec = _build(e2e, name="quiet.mp4", lf_cfg={**e2e["cfg"], "intro_path": str(quiet)})
    assert rec["gate"]["ok"]
    assert rec["loudness"]["sting"]["target_i"] == render.STING_TARGET_I
    # the 0.5 s fade-in costs a little of the 1.6 s sting's integrated level
    assert -19.0 <= _integrated_lufs(Path(rec["file_path"]), 1.6) <= -14.0


@needs_ffmpeg
def test_gate_fails_when_the_logo_is_left_in(e2e):
    with pytest.raises(longform.LongformGateError, match="zoom logo absent"):
        _build(e2e, name="logo.mp4", crop_override="crop=1280:720:0:0")
    assert not (e2e["tmp"] / "logo.mp4.floor.json").exists()      # a failed gate is never stamped


@needs_ffmpeg
def test_gate_fails_when_the_mark_sits_on_the_letterbox(e2e, monkeypatch):
    real = render.plan_watermark_anchor

    def corner(plan, cfg, width_frac=0.06):
        wm = real(plan, cfg, width_frac)
        wm = dict(wm, watermark_y=8)                      # the old canvas-margin default
        x0, y0, x1, y1 = wm["box_canvas"]
        wm["box_canvas"] = [x0, 8, x1, 8 + (y1 - y0)]
        return wm

    monkeypatch.setattr(render, "plan_watermark_anchor", corner)
    with pytest.raises(longform.LongformGateError, match="watermark on picture"):
        _build(e2e, name="wm.mp4")


@needs_ffmpeg
def test_gate_fails_an_unmastered_render(e2e, monkeypatch):
    real = render.measure_body_loudness

    def unmastered(*a, **k):
        m = real(*a, **k)
        return dict(m, gain_db=0.0, chain="anull")

    monkeypatch.setattr(render, "measure_body_loudness", unmastered)
    with pytest.raises(longform.LongformGateError, match="loudness"):
        _build(e2e, name="quiet.mp4")


@needs_ffmpeg
def test_gate_fails_without_the_fade_in(e2e):
    e2e["cfg"]["intro_fade_in_s"] = 0
    with pytest.raises(longform.LongformGateError, match="sting fades in"):
        _build(e2e, name="nofade.mp4")


@needs_ffmpeg
def test_gate_notices_the_wrong_sting(e2e):
    rec = _build(e2e, name="ok.mp4")
    other = e2e["tmp"] / "other_sting.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=640x360:rate=30:duration=1.6", "-f", "lavfi", "-i",
                    "sine=duration=1.6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(other)], check=True)
    gate = longform.post_render_gate(Path(rec["file_path"]), dict(rec, intro_path=str(other)), e2e["cfg"])
    assert not {c["check"]: c for c in gate["checks"]}["sting present"]["ok"]


@needs_ffmpeg
def test_gate_notices_a_mark_on_the_sting(e2e):
    rec = _build(e2e, name="clean.mp4")
    x0, y0, x1, y1 = rec["watermark"]["box_canvas"]
    marked = e2e["tmp"] / "marked.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", rec["file_path"], "-i", rec["watermark"]["watermark"],
                    "-filter_complex", f"[1:v]scale={x1 - x0}:{y1 - y0},format=rgba,colorchannelmixer=aa=0.45[m];"
                                       f"[0:v][m]overlay={x0}:{y0}:enable='lt(t,1.6)'[v]",
                    "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "copy",
                    str(marked)], check=True)
    checks = {c["check"]: c for c in longform.post_render_gate(marked, rec, e2e["cfg"])["checks"]}
    assert not checks["no watermark on the sting"]["ok"]
    # control: the clean render passes the same check
    clean = {c["check"]: c for c in rec["gate"]["checks"]}
    assert clean["no watermark on the sting"]["ok"]


@needs_ffmpeg
def test_gate_fails_under_the_bitrate_floor(e2e):
    e2e["cfg"]["gate"] = {"min_video_kbps": 10_000_000}
    with pytest.raises(longform.LongformGateError, match="video bitrate"):
        _build(e2e, name="lowbr.mp4")


@needs_ffmpeg
def test_too_short_hearing_is_a_hold_not_a_crash(e2e, monkeypatch):
    monkeypatch.setattr(longform, "SPEC_MIN_S", 480.0)
    e2e["cfg"]["min_duration_s"] = 480
    with pytest.raises(longform.LongformHold, match="under the 480s long-form floor"):
        _build(e2e, name="short.mp4")
    assert not (e2e["tmp"] / "short.mp4").exists(), "a hold renders nothing"
    # a moment is exempt from the floor (it is a Short's source, not a long-form)
    rec = _build(e2e, name="moment.mp4", is_moment=True)
    assert rec["gate"]["ok"]
