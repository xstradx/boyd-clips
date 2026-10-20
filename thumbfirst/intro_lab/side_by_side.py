"""LAB: one phone-sized comparison of the opening: BEFORE on top, AFTER below, played twice - first with the BEFORE's
sound, then with the AFTER's - so both can be seen in sync and each can be heard. 1080 x 1344 (fits a phone held
upright), H.264 + AAC, kept under 50 MB.

  python thumbfirst/intro_lab/side_by_side.py
"""
import shutil
import subprocess
from pathlib import Path

OUT = Path(r"D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow")
WORK = OUT / "lab" / "_sbs"
WORK.mkdir(parents=True, exist_ok=True)
shutil.copy("C:/Windows/Fonts/arialbd.ttf", WORK / "arialbd.ttf")
B, A = OUT / "mother_before.mp4", OUT / "mother_after.mp4"
DUR = 42.0
PW, PH, BAR = 1080, 608, 64


def bar(label, heard):
    col = "0xC81E1E" if heard else "0x202326"
    txt = (label + "   <<  SOUND ON THIS ONE") if heard else label
    return (f"color=c={col}:s={PW}x{BAR}:r=30:d={DUR},"
            f"drawtext=fontfile=arialbd.ttf:text='{txt}':fontcolor=white:fontsize=34:x=24:y=(h-text_h)/2")


def one_pass(heard, out):
    g = (f"[0:v]scale={PW}:{PH}:flags=lanczos,setsar=1,fps=30[b];[1:v]scale={PW}:{PH}:flags=lanczos,setsar=1,fps=30[a];"
         f"{bar('BEFORE  (scheduled video)', heard == 'before')}[tb];"
         f"{bar('AFTER  (lab prototype)', heard == 'after')}[ta];"
         f"[tb][b][ta][a]vstack=inputs=4,format=yuv420p[v];"
         f"[{0 if heard == 'before' else 1}:a]aresample=48000[aout]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(B), "-i", str(A), "-filter_complex", g,
                    "-map", "[v]", "-map", "[aout]", "-t", str(DUR), "-c:v", "libx264", "-preset", "slow", "-crf", "20",
                    "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                    "-ac", "2", str(out)], check=True, cwd=str(WORK))


def card(text1, text2, out, d=2.0):
    g = (f"color=c=0x15181D:s={PW}x{2 * (PH + BAR)}:r=30:d={d},"
         f"drawtext=fontfile=arialbd.ttf:text='{text1}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=h/2-90,"
         f"drawtext=fontfile=arialbd.ttf:text='{text2}':fontcolor=0xDDDDDD:fontsize=40:x=(w-text_w)/2:y=h/2+10[v];"
         f"anullsrc=r=48000:cl=stereo,atrim=duration={d}[a]")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-filter_complex", g, "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "160k", str(out)], check=True, cwd=str(WORK))


card(r"1 of 2\: LISTEN TO THE TOP", "BEFORE  (what is scheduled now)", WORK / "c1.mp4")
one_pass("before", WORK / "p1.mp4")
card(r"2 of 2\: LISTEN TO THE BOTTOM", "AFTER  (same narration take, re-timed)", WORK / "c2.mp4")
one_pass("after", WORK / "p2.mp4")
(WORK / "list.txt").write_text("".join(f"file '{n}'\n" for n in ("c1.mp4", "p1.mp4", "c2.mp4", "p2.mp4")))
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
                "-movflags", "+faststart", str(OUT / "mother_before_after_phone.mp4")], check=True, cwd=str(WORK))
print(OUT / "mother_before_after_phone.mp4", round((OUT / "mother_before_after_phone.mp4").stat().st_size / 1e6, 1), "MB")
