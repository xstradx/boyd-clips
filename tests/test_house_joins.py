"""tools/house_joins.py: the flow opening's marks, filter graph and timeline spans (Nathan approved the flow
2026-10-12: "okay and yeah it looks better"), and the two measurements it needs."""
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_joins as hj  # noqa: E402

# the prototype's mother opening (thumbfirst/intro_fast/after_marks.json): cold open 8.023 s, sting_topple 3.242667 s,
# the narration's last word 16.04 s into the intro's audio (1x, its pre-roll 1.04 s), Boyd's first word 0.474 s into
# the body, the intro at 1.12x
PROTO = dict(cold_s=8.023, sting_s=3.242667, body_s=232.334, body_speech_s=0.474,
             intro={"picture_s": 15.95, "audio_preroll_s": 1.04, "narration_s": [0.0, 16.0395]}, speed=1.12)


class Cfg:
    def __init__(self, d):
        self.d = d

    def get(self, k, default=None):
        return self.d.get(k, default)


def test_mode_defaults_to_flow_and_refuses_unknown():
    assert hj.mode(Cfg({})) == "flow"
    assert hj.mode(Cfg({"house.joins": "concat"})) == "concat"
    assert hj.mode(Cfg({"house.joins": " Flow "})) == "flow"
    with pytest.raises(ValueError):
        hj.mode(Cfg({"house.joins": "xfade"}))


HALF = 0.5 / 30 + 1e-9                     # each part starts on the 30 fps frame grid: within half a frame


def on_grid(t):
    return abs(t * 30 - round(t * 30)) < 1e-6


def test_offsets_are_the_approved_prototypes():
    j = hj.plan(**PROTO)
    assert j["sting_start"] == pytest.approx(8.023 - 0.30, abs=HALF)            # S = cold_end - 0.30
    assert j["intro_picture"] == pytest.approx(j["sting_start"] + 1.95 + 1.04 / 1.12, abs=HALF)
    assert j["intro_audio"] == pytest.approx(j["intro_picture"] - 1.04 / 1.12)  # the narration leads by PRE / SPEED
    assert j["narration_end"] == pytest.approx(j["intro_audio"] + 16.0395 / 1.12)
    assert j["body_start"] == pytest.approx(j["narration_end"] + 0.38 - 0.474, abs=HALF)   # Boyd 0.38 s after it
    assert j["body_dissolve"] == pytest.approx(j["body_start"] + 0.474 + 0.25, abs=HALF)   # her first word + 0.25
    assert all(on_grid(j[k]) for k in ("sting_start", "intro_picture", "body_start", "body_dissolve", "body_skip"))
    assert j["end"] == pytest.approx(j["body_start"] + 232.334)
    # the prototype's measured marks (after_marks.json)
    for k, v in (("sting_start", 7.723), ("intro_audio", 9.673), ("intro_picture", 10.602), ("narration_end", 23.994),
                 ("body_start", 23.9), ("body_dissolve", 24.624)):
        assert j[k] == pytest.approx(v, abs=0.03), k
    # the intro's picture is used until the body has dissolved in
    assert j["intro_picture"] + j["intro_shown"] == pytest.approx(j["body_dissolve"] + hj.BODY_X)


def test_a_late_narration_keeps_the_pictures_entry():
    # an intro whose second scene's word comes early: house_intro starts its narration after the picture (no audio
    # pre-roll); the picture still enters where the approved flow put it, the narration where its audio says
    late = {**PROTO, "intro": {"picture_s": 18.5, "audio_preroll_s": 0.0, "narration_s": [1.46, 17.5]}}
    j, ref = hj.plan(**late), hj.plan(**PROTO)
    assert j["intro_picture"] == pytest.approx(ref["intro_picture"])
    assert j["intro_audio"] == pytest.approx(j["intro_picture"])
    assert j["narration_end"] == pytest.approx(j["intro_audio"] + 17.5 / 1.12)
    assert j["body_start"] == pytest.approx(j["narration_end"] + 0.38 - 0.474, abs=HALF)


def test_graph_joins_with_dissolves_and_a_summed_mix():
    j = hj.plan(**PROTO)
    g = hj.graph(j, bug_xy=(1700, 40), body_fade_at=231.834, intro_gain_db=10.4)
    assert f"xfade=transition=fade:duration=0.2:offset={hj._off(j['sting_start'])}" in g      # cold -> sting
    assert f"xfade=transition=fade:duration=0.3:offset={hj._off(j['intro_picture'])}" in g    # sting -> intro
    assert f"xfade=transition=fade:duration=0.3:offset={hj._off(j['body_dissolve'])}" in g    # card -> body
    assert hj._off(7.7333333) == "7.7328"                       # a hair before the frame, so the dissolve starts on it
    for k in ("sting_start", "intro_audio", "body_start"):
        assert f"adelay={hj._ms(j[k])}:all=1" in g
    assert "amix=inputs=4:normalize=0" in g
    assert "atempo=1.12,volume=10.40dB,alimiter=limit=0.84:level=disabled" in g
    assert "afade=t=in:d=0.12" in g                                               # the body's sound fades in
    assert "afade=t=out:st=7.773:d=0.25" in g                                     # the cold open's fade, as before
    # the body's picture enters at the body time its sound has reached (the prototype played it 0.72 s late)
    assert f"trim=start_frame={round(j['body_skip'] * 30)}," in g
    assert "overlay=1700:40,fade=t=out:st=231.834:d=0.5:color=0x15181D" in g      # bug + fade to the outro, as before
    assert g.endswith("[jv][ja][jo][joa]concat=n=2:v=1:a=1[v][a]")


def test_parts_overlap_at_the_joins():
    j = hj.plan(**PROTO)
    p = hj.parts(j, total_s=j["end"] + 6.6)
    assert p["cold_open"] == [0.0, 8.023]
    assert p["sting"][0] < p["cold_open"][1]                    # the sting starts under the cold open
    assert p["intro"][0] == pytest.approx(9.673, abs=0.03)      # heard from the narration's first sample
    assert p["intro"][0] < p["sting"][1]
    assert p["body"][0] < p["intro"][1]                         # the body's sound starts under the card
    assert p["body"][0] == pytest.approx(j["body_start"], abs=0.001)
    assert p["outro"] == [round(j["end"], 3), round(j["end"] + 6.6, 3)]


def test_cold_open_with_a_replayed_moment_and_a_late_caption():
    # the cold open is the body's [100.0, 108.0] (replayed there in context); a caption line appears at 107.8 and its
    # words run to 109.2 (heard only in the body): the cold open's picture holds the frame before it
    lines = [(99.0, 101.0), (101.2, 104.0), (104.1, 107.6), (107.8, 109.2), (109.3, 111.0)]   # [start, last word end]
    hold = hj.cold_hold(lines, [(100.0, 108.0)])
    assert hold == pytest.approx(7.8)
    assert hj.cold_hold([(104.1, 107.95)], [(100.0, 108.0)]) is None   # a line that ends with the cut is heard
    assert hj.cold_hold([(107.7, 107.98)], [(100.0, 108.0)]) is None   # heard, though its display runs past the cut
    assert hj.cold_hold(lines, [(90.0, 92.0), (100.0, 108.0)]) == pytest.approx(2.0 + 7.8)   # two pieces
    j = hj.plan(**{**PROTO, "cold_s": 8.0, "cold_hold_s": hold, "body_s": 240.0 + 9.5})      # + a 9.5 s replay insert
    assert j["cold_hold"] == pytest.approx(7.8) and j["cold_end"] == 8.0
    g = hj.graph(j, bug_xy=(0, 0), body_fade_at=249.0)
    assert "trim=0:7.800,setpts=PTS-STARTPTS,tpad=stop_mode=clone" in g      # held while it dissolves
    assert "atrim=0:8.000" in g                                               # its sound plays to the end
    assert hj.parts(j)["body"][1] - hj.parts(j)["body"][0] == pytest.approx(249.5, abs=0.002)


def test_no_intro_dissolves_sting_into_body():
    j = hj.plan(cold_s=6.0, sting_s=3.242667, body_s=300.0, body_speech_s=0.5, intro=None)
    assert j["intro_audio"] is None and j["narration_end"] is None
    assert j["body_start"] == pytest.approx(5.7 + 3.242667 - 0.3, abs=HALF) and on_grid(j["body_start"])
    assert j["body_skip"] == 0.0
    g = hj.graph(j, bug_xy=(0, 0), body_fade_at=299.5)
    assert "[3:v]" not in g and "[3:a]" not in g
    assert "amix=inputs=3:normalize=0" in g
    p = hj.parts(j)
    assert p["intro"] == [p["body"][0], p["body"][0]]           # an empty intro span, as the concat recorded it


def test_intro_without_narration_plays_as_a_clip():
    j = hj.plan(cold_s=6.0, sting_s=3.0, body_s=300.0, body_speech_s=0.5,
                intro={"picture_s": 11.2, "audio_preroll_s": 0.0, "narration_s": None}, speed=1.12)
    assert j["intro_picture"] == pytest.approx(5.7 + 3.0 - 0.3, abs=HALF)
    assert j["intro_audio"] == pytest.approx(j["intro_picture"])
    assert j["body_dissolve"] == pytest.approx(j["intro_picture"] + 10.0 - 0.3, abs=HALF)
    assert j["body_start"] == j["body_dissolve"]
    assert "amix=inputs=4" in hj.graph(j, bug_xy=(0, 0), body_fade_at=299.5)


def test_impossible_orders_are_refused():
    with pytest.raises(ValueError):
        hj.plan(**{**PROTO, "cold_s": 0.4})
    with pytest.raises(ValueError):                             # a narration too short for its own picture
        hj.plan(**{**PROTO, "intro": {"picture_s": 2.0, "audio_preroll_s": 1.04, "narration_s": [0.0, 0.3]}})


def test_tighten_pauses_keeps_every_word():
    sr = 44100
    tone = lambda d: (0.3 * np.sin(2 * np.pi * 220 * np.arange(int(d * sr)) / sr)).astype(np.float32)  # noqa: E731
    sil = lambda d: np.zeros(int(d * sr), np.float32)                                                  # noqa: E731
    x = np.concatenate([sil(0.1), tone(1.0), sil(0.9), tone(0.8), sil(0.2), tone(0.5), sil(0.3)])
    words = [["One", 0.1, 0.6], ["two.", 0.6, 1.1], ["Three", 2.0, 2.8], ["four,", 3.0, 3.5]]
    y, nw, rep = hj.tighten_pauses(x, sr, words, 0.28)
    assert len(rep["cuts"]) == 1 and rep["gaps"][0]["gap_before"] == pytest.approx(0.9, abs=0.02)
    assert rep["gaps"][0]["gap_after"] == pytest.approx(0.28, abs=0.01)
    removed = (len(x) - len(y)) / sr
    assert removed == pytest.approx(0.62, abs=0.01)
    assert [w[0] for w in nw] == [w[0] for w in words]
    assert nw[1] == words[1] and nw[2][1] == pytest.approx(2.0 - removed, abs=0.01)
    # the comma pause is not a sentence end: untouched
    assert nw[3][1] - nw[2][2] == pytest.approx(words[3][1] - words[2][2], abs=1e-6)
    y2, nw2, rep2 = hj.tighten_pauses(x, sr, [["no", 0.1, 1.1], ["end", 2.0, 2.8]], 0.28)
    assert rep2["cuts"] == [] and len(y2) == len(x)


def test_first_sound():
    sr = 48000
    x = np.zeros(sr * 2, np.float32)
    x[int(0.47 * sr):] = 0.2
    assert hj.first_sound(x, sr) == pytest.approx(0.47, abs=0.011)
    assert hj.first_sound(np.zeros(sr, np.float32), sr) == 0.0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")
def test_graph_runs_and_keeps_the_body_in_sync(tmp_path):
    """The graph on small synthetic parts: it runs, ends where the marks say, and the body's flash and beep (body
    t=2.0) land together at body_start + 2.0."""
    def mk(name, v, a, d):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", v, "-f", "lavfi", "-i", a, "-t", str(d),
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                        str(tmp_path / name)], check=True)
    sz = "s=1920x1080:r=30"
    mk("cold.mp4", f"color=c=red:{sz}:d=4", "sine=f=440:d=4:sample_rate=48000", 4)
    mk("sting.mp4", f"color=c=blue:{sz}:d=3.242667", "sine=f=660:d=3.242667:sample_rate=48000", 3.242667)
    mk("intro.mp4", f"color=c=green:{sz}:d=5", "anullsrc=r=48000:cl=mono:d=6.04", 6.04)
    mk("body.mp4", f"color=c=black:{sz}:d=4,drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='between(t,2,2.1)'",
       "aevalsrc='if(between(t,2,2.1),0.5*sin(2*PI*1000*t),0)':s=48000:d=4", 4)
    mk("outro.mp4", f"color=c=gray:{sz}:d=1", "anullsrc=r=48000:cl=stereo:d=1", 1)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=40x20:d=1", "-frames:v",
                    "1", str(tmp_path / "bug.png")], check=True)
    j = hj.plan(cold_s=4.0, sting_s=3.242667, body_s=4.0, body_speech_s=0.0, speed=1.12,
                intro={"picture_s": 5.0, "audio_preroll_s": 1.04, "narration_s": [0.0, 4.0]})
    g = hj.graph(j, bug_xy=(1800, 40), body_fade_at=3.5, intro_gain_db=0.0)
    out = tmp_path / "out.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y"] + sum((["-i", str(tmp_path / f)] for f in (
        "cold.mp4", "sting.mp4", "body.mp4", "intro.mp4", "outro.mp4", "bug.png")), []) +
        ["-filter_complex", g, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
         "-c:a", "aac", str(out)], check=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                               capture_output=True, text=True, check=True).stdout)
    assert dur == pytest.approx(j["end"] + 1.0, abs=0.08)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-vf", "scale=16:9", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    luma = np.frombuffer(raw, np.uint8).reshape(-1, 144).mean(1)
    flash = [i / 30 for i, v in enumerate(luma) if v > 200 and i / 30 > j["body_dissolve"] + hj.BODY_X]
    pcm = np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(out), "-ac", "1", "-ar", "48000",
                                        "-f", "f32le", "-"], capture_output=True, check=True).stdout, np.float32)
    after = pcm[int((j["body_start"] + 1.0) * 48000):]
    beep = j["body_start"] + 1.0 + hj.first_sound(after, 48000, db=-20.0)
    want = j["body_start"] + 2.0
    assert flash and flash[0] == pytest.approx(want, abs=0.5 / 30)    # the flash frame is the beep's frame
    assert beep == pytest.approx(want, abs=0.012)
