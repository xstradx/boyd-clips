"""LAB: assemble the long-form opening (cold open -> sting -> case-file intro -> hearing) so it flows, and cut the
matching BEFORE from the scheduled video. Production (tools/house_longform.py _final_cmd) is not touched.

What this does differently from the production finish (which concatenates the four parts end to end):
- Cold open edges: the picture starts on the first frame that shows the cold open's OWN first caption and ends on
  the last frame before the next caption appears; the audio starts in the dip before the first word with a 35 ms
  fade-in, and runs ~0.15 s past the picture cut (room tone only, before the next word) with a fade-out, so the last
  word is never faded and the cut never clicks. Edges measured for this case (see EDGES).
- Sting: picture untouched; its sound +5 dB (it peaked 12 LU under the hook), and the intro's music bed starts
  under it (the intro's pre-roll), so the hook never drops into digital silence.
- Intro: the lab intro (thumbfirst/intro_lab/house_intro_lab.py) is already at playback speed and plays 1:1. Its
  audio, gained to the body's loudness exactly as production measures it, is MIXED (not concatenated): pre-roll under
  the sting, post-roll (the bed's tail) under the hearing's first second.
- Hearing: starts on the frame the intro's hand-off footage runs into; the channel bug fades in over 0.5 s instead
  of popping on.

  python thumbfirst/intro_lab/opening_lab.py            # writes before.mp4 / after.mp4 into OUT
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HOUSE = Path(r"C:/Users/natha/Projects/boyd-clips/out/review/2023-02-27_lp5dYPkvM3U_9397_house")
LAB = Path(r"D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow/lab/mother")
OUT = Path(r"D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow")
STING = Path(r"D:/Boyd Clips/boyd-brand/sting_topple.mp4")
SCHEDULED = Path(r"D:/Boyd Clips/house_work/mother_house_longform_scheduled_20261008.mp4")
BODY = HOUSE / "full_body.mp4"
SR, FPS = 48000, 30
TOTAL = 42.0                       # both files run this long (the BEFORE's hearing starts at 29.88)
STING_GAIN_DB = 5.0
BUG_XY = (1687, 51)                # house_longform: WM_RECT[2] - logo width - pad, WM_RECT[1] - pad
STING_BG = "0x161A1E"              # the sting's first frame
# Cold-open edges in the rendered body (seconds of full_body.mp4), measured 2026-10-12:
#  - caption "Why do you think it's" starts at 104.16 (body.ass), so frame 3126 (104.200) is the first frame
#    without the leftover "Reason."; "it." sounds 104.075-104.20, "Why" starts 104.262 (10 ms RMS envelope, whisper
#    large-v3 hears "Why do you..." from 104.21 and 104.26) -> audio from 104.215 with a 35 ms fade-in.
#  - "...I said no contest." ends 111.92; caption "So well no..." starts 111.88 -> last picture frame 3356 (111.867),
#    cut at 111.900. Room tone 111.93-112.07, Boyd's "So" from 112.075 -> audio to 112.06, fade 111.93-112.06.
EDGES = {"v0": 3126, "v1": 3357, "a0": 104.215, "a_in": 0.035, "a_fade0": 111.93, "a1": 112.06}


def pcm(path, ss=None, t=None, af=None):
    cmd = ["ffmpeg", "-loglevel", "error"] + (["-ss", f"{ss:.4f}"] if ss is not None else []) + \
          (["-t", f"{t:.4f}"] if t is not None else []) + ["-i", str(path)] + (["-af", af] if af else []) + \
          ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode or not r.stdout:
        sys.exit(f"opening_lab: no audio from {path}")
    return np.frombuffer(r.stdout, np.float32).copy()


def lufs_of(x, af=""):
    tmp = LAB / "_lufs.f32"
    x.astype(np.float32).tofile(tmp)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(tmp),
                        "-af", (af + "," if af else "") + "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace")
    tmp.unlink()
    return float(re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)[-1])


def encode_args(crf=16):
    return ["-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-r", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def before():
    """The scheduled video's first TOTAL seconds, re-encoded with the same settings as the AFTER."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(SCHEDULED), "-t", f"{TOTAL}", *encode_args(),
                    "-c:a", "aac", "-b:a", "256k", "-ar", str(SR), "-ac", "2", "-movflags", "+faststart",
                    str(OUT / "mother_before.mp4")], check=True)


def after():
    rec = json.load(open(LAB / "intro_ext.json"))
    pre, post, dur_i, nf_i = rec["pre"], rec["post"], rec["dur"], rec["nf"]
    cold_s = (EDGES["v1"] - EDGES["v0"]) / FPS
    sting_s = 96 / FPS
    t_sting, t_intro = cold_s, cold_s + sting_s
    t_body = t_intro + nf_i / FPS
    body_s = TOTAL - t_body
    n = int(SR * TOTAL)
    mix = np.zeros(n + SR, np.float32)

    def put(x, t):
        i = int(round(t * SR))
        k = min(len(x), len(mix) - i)
        mix[i:i + k] += x[:k]

    # cold open audio (L-cut: runs past the picture cut, room tone only)
    v0t = EDGES["v0"] / FPS
    ca = pcm(BODY, EDGES["a0"], EDGES["a1"] - EDGES["a0"])
    fi = int(EDGES["a_in"] * SR)
    ca[:fi] *= np.linspace(0, 1, fi) ** 2
    j = int((EDGES["a_fade0"] - EDGES["a0"]) * SR)
    ca[j:] *= np.linspace(1, 0, len(ca) - j) ** 1.5
    put(ca, EDGES["a0"] - v0t)
    # sting sound, louder
    put(pcm(STING)[: int(sting_s * SR)] * 10 ** (STING_GAIN_DB / 20), t_sting)
    # intro audio: gained like production (integrated loudness of the intro span, as played, to -14 LUFS through
    # the same limiter; at most 2 dB past the plain gain), then laid with its pre- and post-roll
    ext = np.fromfile(LAB / "intro_ext.f32", np.float32)
    span = ext[int(pre * SR): int((pre + dur_i) * SR)]
    g0 = g = -14.0 - lufs_of(span)
    for _ in range(2):
        g += -14.0 - lufs_of(span, f"volume={g:.2f}dB,alimiter=limit=0.84:level=disabled")
    g = min(g, g0 + 2.0)
    print(f"intro gain {g:+.2f} dB (plain {g0:+.2f})")
    put(ext * 10 ** (g / 20), t_intro - pre)
    # the hearing
    ba = pcm(BODY, 0.0, body_s + 0.5)
    f = int(0.008 * SR)
    ba[:f] *= np.linspace(0, 1, f)
    put(ba, t_body)
    mix = mix[:n]
    (LAB / "after_mix.f32").write_bytes(mix.astype(np.float32).tobytes())
    v_fade = cold_s - 0.15
    graph = (f"[0:v]trim=start_frame={EDGES['v0'] - 3090}:end_frame={EDGES['v1'] - 3090},setpts=PTS-STARTPTS,"
             f"fps={FPS},format=yuv420p,setsar=1,fade=t=out:st={v_fade:.3f}:d=0.15:color={STING_BG}[v0];"
             f"[1:v]scale=1920:1080,fps={FPS},format=yuv420p,setsar=1,trim=end_frame=96,setpts=PTS-STARTPTS[v1];"
             f"[2:v]fps={FPS},format=yuv420p,setsar=1,setpts=PTS-STARTPTS[v2];"
             f"[4:v]format=rgba,fade=t=in:st=0.25:d=0.5:alpha=1[bug];"
             f"[3:v]trim=end={body_s:.3f},setpts=PTS-STARTPTS[b];[b][bug]overlay={BUG_XY[0]}:{BUG_XY[1]}:shortest=1,"
             f"fps={FPS},format=yuv420p,setsar=1[v3];"
             f"[v0][v1][v2][v3]concat=n=4:v=1:a=0[v];"
             f"[5:a]alimiter=limit=0.84:level=disabled,aresample={SR}[a]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y",
                    "-ss", "103.0", "-i", str(BODY), "-i", str(STING), "-i", str(LAB / "intro_video.mp4"),
                    "-i", str(BODY), "-loop", "1", "-framerate", str(FPS), "-t", f"{body_s:.3f}", "-i", str(HOUSE / "ttt_bug.png"),
                    "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(LAB / "after_mix.f32"),
                    "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *encode_args(),
                    "-c:a", "aac", "-b:a", "256k", "-ac", "2", "-t", f"{TOTAL}", "-movflags", "+faststart",
                    str(OUT / "mother_after.mp4")], check=True)
    parts = {"cold_open": [0.0, round(cold_s, 3)], "sting": [round(t_sting, 3), round(t_intro, 3)],
             "intro": [round(t_intro, 3), round(t_body, 3)], "body": [round(t_body, 3), TOTAL],
             "intro_gain_db": round(g, 2), "intro_scenes": [[k, a, round(t_intro + e, 3)] for k, a, s, e in rec["scenes"]],
             "narration_words": [[w_, round(t_intro + a, 3), round(t_intro + b, 3)] for w_, a, b in rec["words"]]}
    json.dump(parts, open(OUT / "mother_after.parts.json", "w"), indent=1)
    print("after:", {k: v for k, v in parts.items() if k in ("cold_open", "sting", "intro", "body")})


if __name__ == "__main__":
    which = sys.argv[1:] or ["before", "after"]
    if "before" in which:
        before()
    if "after" in which:
        after()
