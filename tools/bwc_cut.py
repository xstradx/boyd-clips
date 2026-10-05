#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bwc_cut.py - render a multi-angle bodycam cut from a plan on the INCIDENT CLOCK.

The plan names moments in wall-clock time ("15:23:26") and which camera to
show. Each camera's position in its own file comes from sync/stamps.json
(tools/axon_clock.py, burned-in clock, cross-checked against the audio sync of
tools/bwc_sync.py), so a cut from camera A at 15:23:40 to camera B continues
at the same instant.

Style (from the measured references, docs in memory bodycam-channel-references):
hard cuts only; a persistent officer label top-left on every shot - that IS
the angle-switch signal; the Axon stamp is left visible (authenticity); audio
follows the camera on screen. Cards carry facts from the agency's own release
and name it as the source - never invented documents.

PLAN (json):
  {"out": "...mp4", "labels": {"<video id>": "OFFICER 1"},
   "segments": [
     {"type": "cam",  "cam": "<id>", "from": "15:22:03", "to": "15:22:14"},
     {"type": "card", "lines": ["..."], "dur": 5, "source": "SLCPD release"},
     {"type": "clip", "file": "src/x.mp4", "in": 5.0, "out": 35.0,
      "captions": [[5.3, 12.0, "text"], ...]}]}

    python tools/bwc_cut.py --selftest
    python tools/bwc_cut.py --plan "D:/Boyd Clips/bodycam/<incident>/cut_plan.json"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

W, H, FPS = 1920, 1080, 30
FONT = "C\\:/Windows/Fonts/arialbd.ttf"
BUFFER_S = 30.0     # Axon pre-event buffer: video with NO audio (SLCPD release notes)
_PROFANE = re.compile(r"\b(fuck\w*|shit\w*|bitch\w*|ass(?:hole)?|damn|goddamn\w*|motherfuck\w*)\b", re.I)


def clock(s):
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def censor(text):
    """Standing rule: profanity stays in the AUDIO, is censored in every TEXT surface."""
    return _PROFANE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), text)


def cam_window(seg, stamps):
    st = stamps[seg["cam"]]
    if st.get("start") is None:
        raise ValueError("camera %s has no clock read - cannot place it" % seg["cam"])
    a = clock(seg["from"]) - st["start"]
    b = clock(seg["to"]) - st["start"]
    if a < 0 or b > st["duration"] + 0.05 or b <= a:
        raise ValueError("%s %s-%s is outside that camera's recording (%.1f-%.1f s)" % (
            seg["cam"], seg["from"], seg["to"], a, b))
    return a, b


def validate(plan, stamps):
    """Every problem, not the first one. A plan that shows a camera during
    its silent pre-event buffer is flagged: the cut would go mute."""
    problems, warns = [], []
    for i, s in enumerate(plan["segments"]):
        if s["type"] == "cam":
            try:
                a, b = cam_window(s, stamps)
                if a < BUFFER_S:
                    warns.append("seg %d: %s starts %.1f s into its file - inside the %d s silent buffer"
                                 % (i, s["cam"], a, BUFFER_S))
            except (ValueError, KeyError) as e:
                problems.append("seg %d: %s" % (i, e))
            if s["cam"] not in plan.get("labels", {}):
                problems.append("seg %d: camera %s has no label" % (i, s["cam"]))
        for line in s.get("lines", []) + [c[2] for c in s.get("captions", [])]:
            if censor(line) != line:
                problems.append("seg %d: uncensored profanity in on-screen text: %r" % (i, line))
    return problems, warns


def _txt(tmpdir, name, text):
    p = os.path.join(tmpdir, name)
    # Write LF-only. Windows text mode writes CRLF, and drawtext renders the
    # CR as a missing-glyph box at every line end (seen on v1 cards).
    with open(p, "w", encoding="utf-8", newline=chr(10)) as fh:
        fh.write(text)
    return p.replace("\\", "/").replace(":", "\\:")


def _enc():
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]


def render_cam(seg, stamps, labels, src_dir, out, tmpdir, i):
    a, b = cam_window(seg, stamps)
    src = os.path.join(src_dir, seg["cam"] + ".mp4")
    lab = _txt(tmpdir, "lab%d.txt" % i, labels[seg["cam"]] + "  \u00b7  BODYCAM")
    vf = ("scale=%d:%d:flags=lanczos,setsar=1,"
          "drawtext=fontfile='%s':textfile='%s':x=48:y=44:fontsize=44:fontcolor=white:"
          "box=1:boxcolor=black@0.55:boxborderw=14" % (W, H, FONT, lab))
    if seg.get("chyron"):
        ch = _txt(tmpdir, "chy%d.txt" % i, censor(seg["chyron"]))
        vf += (",drawtext=fontfile='%s':textfile='%s':x=48:y=h-150:fontsize=46:fontcolor=white:"
               "box=1:boxcolor=0x0b1a33@0.85:boxborderw=18:enable='lt(t,%.1f)'" % (FONT, ch, seg.get("chyron_s", 4)))
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a, "-to", "%.3f" % b, "-i", src,
           "-vf", vf, "-af", "aresample=48000", *_enc(), out]
    subprocess.run(cmd, check=True)


def render_card(seg, out, tmpdir, i):
    dur = float(seg.get("dur", 5))
    lines = [censor(x) for x in seg["lines"]]
    size = seg.get("size", 58)
    step = int(size * 1.45)
    y0 = (H - step * len(lines)) // 2 - 30
    # one drawtext per line so every line is CENTRED (a multi-line textfile
    # is left-aligned as a block)
    parts = []
    for k, line in enumerate(lines):
        if not line.strip():
            continue
        f = _txt(tmpdir, "card%d_%d.txt" % (i, k), line)
        parts.append("drawtext=fontfile='%s':textfile='%s':x=(w-text_w)/2:y=%d:fontsize=%d:fontcolor=white"
                     % (FONT, f, y0 + k * step, size))
    vf = ",".join(parts) if parts else "null"
    if seg.get("source"):
        srcf = _txt(tmpdir, "src%d.txt" % i, "SOURCE: " + seg["source"])
        vf += (",drawtext=fontfile='%s':textfile='%s':x=(w-text_w)/2:y=h-110:fontsize=28:"
               "fontcolor=0xb8c2d6" % (FONT, srcf))
    vf += ",fade=t=in:st=0:d=0.25,fade=t=out:st=%.2f:d=0.25" % (dur - 0.25)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0b0f17:s=%dx%d:r=%d:d=%.2f" % (W, H, FPS, dur),
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "%.2f" % dur,
           "-vf", vf, *_enc(), out]
    subprocess.run(cmd, check=True)


def render_clip(seg, src_dir, out, tmpdir, i):
    a, b = float(seg["in"]), float(seg["out"])
    name = os.path.basename(seg["file"])
    src = os.path.join(src_dir, name if os.path.splitext(name)[1] else name + ".mp4")
    vf = "scale=%d:%d:flags=lanczos,setsar=1" % (W, H)
    for k, (t0, t1, text) in enumerate(seg.get("captions", [])):
        f = _txt(tmpdir, "cap%d_%d.txt" % (i, k), censor(text))
        vf += (",drawtext=fontfile='%s':textfile='%s':x=(w-text_w)/2:y=%d:fontsize=%d:fontcolor=white:"
               "box=1:boxcolor=black@0.7:boxborderw=18:enable='between(t,%.2f,%.2f)'"
               % (FONT, f, seg.get("caption_y", H - 200), seg.get("caption_size", 48), t0 - a, t1 - a))
    if seg.get("label"):
        lab = _txt(tmpdir, "clab%d.txt" % i, seg["label"])
        vf += (",drawtext=fontfile='%s':textfile='%s':x=48:y=44:fontsize=44:fontcolor=white:"
               "box=1:boxcolor=black@0.55:boxborderw=14" % (FONT, lab))
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a, "-to", "%.3f" % b, "-i", src,
           "-vf", vf, "-af", "aresample=48000", *_enc(), out]
    subprocess.run(cmd, check=True)


def render(plan_path):
    with open(plan_path, encoding="utf-8") as fh:
        plan = json.load(fh)
    base = os.path.dirname(os.path.abspath(plan_path))
    with open(os.path.join(base, "sync", "stamps.json"), encoding="utf-8") as fh:
        stamps = json.load(fh)
    problems, warns = validate(plan, stamps)
    for w in warns:
        print("  warn: " + w)
    if problems:
        for p in problems:
            print("  PLAN PROBLEM: " + p)
        raise SystemExit(2)
    src_dir = os.path.join(base, "src")
    parts_dir = os.path.join(base, "parts")
    os.makedirs(parts_dir, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="bwccut_")
    parts = []
    for i, s in enumerate(plan["segments"]):
        out = os.path.join(parts_dir, "p%03d.mp4" % i)
        if s["type"] == "cam":
            render_cam(s, stamps, plan["labels"], src_dir, out, tmpdir, i)
        elif s["type"] == "card":
            render_card(s, out, tmpdir, i)
        elif s["type"] == "clip":
            render_clip(s, src_dir, out, tmpdir, i)
        parts.append(out)
        print("  part %02d %-5s %s" % (i, s["type"], s.get("cam") or s.get("file") or s.get("lines", [""])[0][:40]))
    lst = os.path.join(parts_dir, "list.txt")
    with open(lst, "w", encoding="utf-8") as fh:
        for p in parts:
            fh.write("file '%s'\n" % p.replace("\\", "/"))
    raw = os.path.join(base, plan["out"].replace(".mp4", "_raw.mp4"))
    # Bodycam audio swings from a whisper to a scream at the chest mic, and
    # each camera has its own AGC. Measured on SLCPD 2022-08-14: LRA 10.4 LU,
    # true peak +0.6 dBFS - master_audio's limiter then could not reach -14
    # LUFS (got -15.3, refused). A gentle compressor first evens the cameras.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c:v", "copy", "-af",
                    "acompressor=threshold=-20dB:ratio=3:attack=5:release=250:makeup=2",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", raw], check=True)
    final = os.path.join(base, plan["out"])
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, os.path.join(here, "master_audio.py"), raw, "--out", final], check=True)
    print("wrote %s" % final)
    return final


def selftest():
    fails = []

    def t(c, w):
        if not c:
            fails.append(w)
        print("  %-4s %s" % ("ok" if c else "FAIL", w))
    stamps = {"A": {"start": clock("15:21:34"), "duration": 362.0},
              "B": {"start": clock("15:23:03"), "duration": 273.0},
              "U": {"start": None, "duration": 100.0}}
    a, b = cam_window({"cam": "A", "from": "15:22:34", "to": "15:22:44"}, stamps)
    t(abs(a - 60) < 1e-6 and abs(b - 70) < 1e-6, "clock time -> file time")
    good = {"labels": {"A": "OFFICER 1", "B": "OFFICER 2"}, "segments": [
        {"type": "cam", "cam": "A", "from": "15:22:34", "to": "15:22:44"},
        {"type": "cam", "cam": "B", "from": "15:23:40", "to": "15:23:50"}]}
    p, w = validate(good, stamps)
    t(not p and not w, "a valid plan passes clean")
    bad = {"labels": {"A": "OFFICER 1"}, "segments": [
        {"type": "cam", "cam": "B", "from": "15:22:00", "to": "15:22:10"},
        {"type": "cam", "cam": "U", "from": "15:22:00", "to": "15:22:10"},
        {"type": "card", "lines": ["He said fuck this"]}]}
    p, w = validate(bad, stamps)
    t(any("outside" in x for x in p), "KNOWN-BAD: a moment before a camera started is refused")
    t(any("no clock read" in x for x in p), "KNOWN-BAD: an unplaced camera is refused, not guessed")
    t(any("no label" in x for x in p), "KNOWN-BAD: an unlabelled camera is refused")
    t(any("profanity" in x for x in p), "KNOWN-BAD: uncensored profanity in on-screen text is refused")
    _, w2 = validate({"labels": {"A": "O"}, "segments": [
        {"type": "cam", "cam": "A", "from": "15:21:40", "to": "15:21:50"}]}, stamps)
    t(bool(w2), "a shot inside the silent pre-event buffer is flagged")
    t(censor("got his ass") == "got his a**", "censor keeps the first letter")
    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        return 1
    print("BWC_CUT_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--plan")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.plan:
        render(a.plan)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
