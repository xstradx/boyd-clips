"""Assemble the AFTER opening: cold open -> sting -> case-file intro -> body, with eased joins.

Every part is the same material as the scheduled long-form (cold open and body cut from the finished file, the brand
sting, the intro re-rendered by house_intro_fast.py from the same narration take with tightened pauses). Only
timing, easing and joins change:
  cold -> sting   0.22 s dissolve; the sting starts under the cold open's audio fade (its first hit lands as the
                  last word ends)
  sting -> intro  the narration starts while the sting's last swell decays (0.3 s overlap); the courtroom dissolves
                  in over 0.3 s as the logo fades (J-cut: the voice leads the picture by PRE)
  intro -> body   Boyd's first line starts GAP_END s after the narration's last word, over the card (J-cut), and the
                  card dissolves into the hearing 0.25 s after she starts speaking; music bed fades under her
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINAL = "D:/Boyd Clips/house_work/mother_house_longform_scheduled_20261008.mp4"
STING = "D:/Boyd Clips/boyd-brand/sting_topple.mp4"
OUT = Path("D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow/fast")
WORK = HERE / "work"
SPEED = 1.12                       # house_longform INTRO_SPEED
PRE = 1.04                         # house_intro_fast INTRO_PRE (1x seconds of narration before the picture)

COLD_END = 8.023                   # timeline.json parts.cold_open
BODY_IN = 29.873                   # timeline.json parts.body[0]
BODY_SPEECH = 30.347 - BODY_IN     # first speech in the body (silencedetect on the final)
BODY_KEEP = 45.0 - BODY_IN         # the before clip ends 45.0 s in; the after ends on the same body frame

S = COLD_END - 0.30                # sting starts under the cold open's fade, before the next line's caption shows
STING_SWELL_TAIL = 1.95            # sting-time where the narration enters (its last swell decays 1.95-2.25 s)
A0 = S + STING_SWELL_TAIL          # intro audio (narration first sample) starts here
V0 = A0 + PRE / SPEED              # intro picture t=0
words = json.load(open(WORK / "vo_words.json"))
VO_TRIM = 0.04                     # house_intro load() trims the take's leading silence (onset measured at 0.04 s)
vo_end = A0 + (words[-1][2] - VO_TRIM) / SPEED
GAP_END = 0.38                     # narration's last word -> Boyd's first word
B = vo_end + GAP_END - BODY_SPEECH  # body (audio and picture) starts here
X_BODY = B + BODY_SPEECH + 0.25    # card -> hearing dissolve starts 0.25 s after she starts speaking
X_DUR = 0.3
intro_len = X_BODY + X_DUR - V0 + 0.05
END = B + BODY_KEEP


def lufs_of(path, af):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", af + ",ebur128", "-f",
                        "null", "-"], capture_output=True, text=True, errors="replace")
    return float(re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)[-1])


# intro gain: as house_longform (measure the chain's output, two corrections, the limiter in the loop)
g = -14.0 - lufs_of(WORK / "intro_audio.wav", f"atempo={SPEED}")
for _ in range(2):
    g += -14.0 - lufs_of(WORK / "intro_audio.wav", f"atempo={SPEED},volume={g:.2f}dB,alimiter=limit=0.84:level=disabled")
print(f"intro gain {g:+.2f} dB")

V = "fps=30,format=yuv420p,setsar=1,settb=AVTB"
fc = [
    # the cold open's picture holds its last frame before the next line's caption appears (7.80 s, a line whose
    # words are cut off) while it dissolves into the sting
    f"[0:v]trim=0:7.79,setpts=PTS-STARTPTS,{V},tpad=stop_mode=clone:stop_duration=0.4[c]",
    f"[1:v]scale=1920:1080,setpts=PTS-STARTPTS,{V}[s]",
    f"[2:v]setpts=PTS/{SPEED},{V},tpad=stop_mode=clone:stop_duration=1,trim=0:{intro_len:.3f},setpts=PTS-STARTPTS[i]",
    f"[0:v]trim={BODY_IN}:{BODY_IN + BODY_KEEP},setpts=PTS-STARTPTS,{V}[b]",
    f"[c][s]xfade=transition=fade:duration=0.2:offset={S:.3f}[cs]",
    f"[cs][i]xfade=transition=fade:duration=0.3:offset={V0:.3f}[csi]",
    f"[csi][b]xfade=transition=fade:duration={X_DUR}:offset={X_BODY:.3f},trim=0:{END:.3f}[v]",
    # audio: each part placed at its start, summed (no normalisation)
    f"[0:a]atrim=0:{COLD_END},asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo[ca]",
    f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={int(S * 1000)}:all=1[sa]",
    f"[3:a]atempo={SPEED},volume={g:.2f}dB,alimiter=limit=0.84:level=disabled,aresample=48000,"
    f"aformat=sample_rates=48000:channel_layouts=stereo,adelay={int(round(A0 * 1000))}:all=1[ia]",
    f"[0:a]atrim={BODY_IN}:{BODY_IN + BODY_KEEP},asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,"
    f"afade=t=in:d=0.12,adelay={int(round(B * 1000))}:all=1[ba]",
    f"[ca][sa][ia][ba]amix=inputs=4:normalize=0:duration=longest,atrim=0:{END:.3f}[a]",
]
cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", FINAL, "-i", STING, "-i", str(WORK / "intro_video.mp4"),
       "-i", str(WORK / "intro_audio.wav"), "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
       "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
       str(OUT / "after.mp4")]
subprocess.run(cmd, check=True)
marks = {"sting_start": S, "narration_start": A0, "intro_picture": V0, "narration_end": vo_end, "body_start": B,
         "boyd_first_word": B + BODY_SPEECH, "card_to_body_dissolve": X_BODY, "end": END, "intro_gain_db": g}
json.dump({k: round(v, 3) for k, v in marks.items()}, open(HERE / "after_marks.json", "w"), indent=1)
print(json.dumps({k: round(v, 3) for k, v in marks.items()}))
