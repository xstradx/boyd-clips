"""Like + subscribe nudge (engage.py; Nathan 2026-09-29: "come up during the
good parts make it clean and subtle nothing tacky")."""
import subprocess

import numpy as np
import pytest
from PIL import Image

from boydclips import engage, layout
from boydclips.render import Segment


def seg(a, b):
    return Segment(a, b)


def beat(a, b, key=False, punch=False):
    return {"start_s": a, "end_s": b, "key": key, "punch_in": punch}


SEGS = [seg(100.0, 140.0)]          # output t = source - 100


def test_it_follows_a_good_line_not_the_hook_or_the_end_card():
    beats = [beat(101, 103, key=True), beat(110, 112, key=True), beat(137, 138, key=True)]
    got = engage.plan(beats, SEGS, 40.0, end_card_start_s=38.0)
    assert got == [12.25]                        # after the line ending at 12 s
    # control: the hook-time key line (ends 3 s) and the one into the end card are skipped


def test_at_most_two_and_spaced_out():
    beats = [beat(100 + t, 101 + t, key=True) for t in (6, 9, 20, 24)]
    got = engage.plan(beats, SEGS, 40.0, end_card_start_s=38.0)
    assert got == [7.25, 21.25]


def test_never_while_the_top_tile_is_zoomed():
    beats = [beat(110, 112, key=True), beat(126, 127, key=True)]
    got = engage.plan(beats, SEGS, 40.0, end_card_start_s=38.0, top_punched=[(11.0, 16.0)])
    assert got == [27.25]


def test_off_switch_and_fallback():
    assert engage.plan([beat(110, 112, key=True)], SEGS, 40.0, 38.0, sh_cfg={"engage": {"enabled": False}}) == []
    assert engage.plan([], SEGS, 40.0, 38.0) == [18.0]            # no marked line: 45% in


def test_the_unit_sits_in_the_ceiling_band_clear_of_captions_and_watermark():
    b = engage.box(engage.cfg_of({}))
    assert b.y2 < 300 and b.y > 120                               # above the subject, under the top UI
    wm = layout.watermark_box({})
    assert not b.intersects(wm)
    assert b.y2 < layout.DIVIDER_Y - 200                          # far from the caption rail
    assert b.w < 0.4 * layout.CANVAS_W                            # subtle: well under half the width


def test_the_animation_fills_the_like_and_presses_subscribe():
    first, mid, last = engage.frame(0.0, 3.0), engage.frame(2.0, 3.0), engage.frame(2.99, 3.0)
    assert np.asarray(first)[..., 3].max() < 10                   # fades in from nothing
    assert np.asarray(last)[..., 3].max() < 40                    # and out
    early = np.asarray(engage.frame(0.5, 3.0).convert("RGB")).astype(int)
    late = np.asarray(mid.convert("RGB")).astype(int)
    red = lambda a: ((a[..., 0] > 180) & (a[..., 1] < 80)).sum()  # noqa: E731
    assert red(early) > 2000 and red(late) < 50                   # red SUBSCRIBE -> grey SUBSCRIBED


@pytest.mark.skipif(subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode != 0, reason="ffmpeg")
def test_the_overlay_chain_renders(tmp_path):
    c = engage.cfg_of({})
    frames = engage.build_frames(c, tmp_path / "frames")
    ins, chain = engage.ffmpeg_parts([1.0], frames, c, 1, "base", "out")
    out = tmp_path / "o.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=5:r=30", *ins,
                    "-filter_complex", f"[0:v]null[base];{chain}", "-map", "[out]", "-t", "5", str(out)], check=True)
    def at(t):
        p = tmp_path / f"f{t}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(out), "-frames:v", "1", str(p)], check=True)
        return np.asarray(Image.open(p).convert("RGB")).astype(int)
    b = engage.box(c)
    y, x = int(b.y + b.h / 2), int(b.x + b.w / 2)
    assert abs(at(0.5)[y, x] - 128).max() < 12                    # not yet
    assert abs(at(2.2)[y, x] - 128).max() > 30                    # on screen
    assert abs(at(4.6)[y, x] - 128).max() < 12                    # gone


def test_never_over_the_defendants_face():
    """Vh8fUoWofxs:5076 (2026-09-30): the nudge sat across his eyes twice."""
    b = engage.box(engage.cfg_of({}))
    face_on_pill = layout.Box(b.x + 50, b.y - 20, 180, 200, "top_face", True)
    face_low = layout.Box(400, 500, 180, 200, "top_face", True)
    beats = [beat(110, 112, key=True), beat(126, 127, key=True)]
    faces = [(t, face_on_pill) for t in range(10, 17)] + [(t, face_low) for t in range(26, 32)]
    got = engage.plan(beats, SEGS, 40.0, end_card_start_s=38.0, top_faces=faces)
    assert got == [27.25]                    # skipped 12.25 (face under the pill); 27.25 is clear
    control = engage.plan(beats, SEGS, 40.0, end_card_start_s=38.0)
    assert control[0] == 12.25


def test_top_face_boxes_maps_a_tracked_face_onto_the_canvas():
    tile = "crop=640:360:0:0"
    win = layout.Window(crop="crop=320:284:160:0", zoom=1.0, subject_x=540.0, subject_y=240.0, residual_x=0.0)
    a = layout.Anchor(0.5, 0.25, 0.1, 0.2, "yunet face", 1, 0.22)
    got = layout.top_face_boxes([win], tile, [(105.0, a)], [(100.0, 140.0)])
    assert len(got) == 1 and abs(got[0][0] - 5.0) < 1e-6
    f = got[0][1]
    assert 400 < f.x + f.w / 2 < 680 and 0 < f.y + f.h / 2 < 400          # centred, high in the top slot
