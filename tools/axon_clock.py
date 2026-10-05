#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""axon_clock.py - read the burned-in Axon clock and camera serial from every
video of an incident, and put cameras the AUDIO could not link on one clock.

WHY
---
bwc_sync.py links cameras that heard the same sounds. Cameras that arrived
later, or stood apart, share no audio and stay UNLINKED (SLCPD 2022-08-14: 5 of
9 bodycams linked, 4 not). Axon burns a wall clock and the camera serial into
every frame (`2022-08-14 15:22:18 -0600` / `AXON BODY 3 X6031984Y`), which
places any camera on the incident clock with 1 s resolution, and says which
physical camera each release file came from.

METHOD. Sample a frame every SAMPLE_S seconds; crop the stamp; threshold the
white text at two brightness levels (a single level failed on half the frames -
sunlight behind the text); OCR each; keep only reads that parse as the full
`<incident date> HH:MM:SS`; the video's start = median(clock - t). A result
needs MIN_AGREE reads within 1.5 s of the median, else it is reported as
unread rather than guessed.

    python tools/axon_clock.py --selftest
    python tools/axon_clock.py --dir "D:/Boyd Clips/bodycam/<incident>" --date 2022-08-14
Writes <dir>/sync/stamps.json.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import statistics
import subprocess
import sys

TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
SAMPLE_S = 6.0
MIN_AGREE = 3
# 1280x720 YouTube copies: stamp line 1 at x 810-1185, y 15-40; line 2 below.
CLOCK_CROP = "crop=390:30:800:12"
SERIAL_CROP = "crop=390:30:800:40"
THRESHOLDS = (190, 215)
_SER = re.compile(r"X\s?6\d{6}[A-Z0-9]")


def _ocr(path, t, crop, thr, whitelist):
    png = path + ".ocr.png"
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.2f" % t, "-i", path, "-frames:v", "1",
                    "-vf", "%s,scale=iw*4:ih*4,format=gray,lutyuv=y='if(gt(val,%d),0,255)'" % (crop, thr),
                    "-y", png], capture_output=True)
    if not os.path.exists(png):
        return ""
    r = subprocess.run([TESS, png, "stdout", "--psm", "7", "-c",
                        "tessedit_char_whitelist=%s" % whitelist],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    os.remove(png)
    return (r.stdout or "").strip()


def parse_clock(txt, date):
    """-> seconds of day, or None. The DATE must read exactly - a read whose
    date is garbled is not trusted for its time either."""
    m = re.search(re.escape(date) + r"\s+(\d{2}):(\d{2}):(\d{2})", txt)
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if h > 23 or mi > 59 or s > 59:
        return None
    return h * 3600 + mi * 60 + s


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def read_video(path, date, sample_s=SAMPLE_S):
    dur = duration(path)
    starts, serials = [], []
    t = 1.0
    while t < dur - 0.5:
        for thr in THRESHOLDS:
            c = parse_clock(_ocr(path, t, CLOCK_CROP, thr, "0123456789-: "), date)
            if c is not None:
                starts.append(c - t)
                break
        s = _SER.search(_ocr(path, t, SERIAL_CROP, THRESHOLDS[0],
                             "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ").replace(" ", ""))
        if s:
            serials.append(s.group(0))
        t += sample_s
    return summarise(starts, serials, dur)


def summarise(starts, serials, dur):
    out = {"duration": dur, "reads": len(starts), "start": None, "agree": 0,
           "serial": None, "serial_votes": 0}
    if starts:
        med = statistics.median(starts)
        agree = [x for x in starts if abs(x - med) <= 1.5]
        out["agree"] = len(agree)
        if len(agree) >= MIN_AGREE:
            out["start"] = round(statistics.median(agree), 2)
    if serials:
        best = max(set(serials), key=serials.count)
        out["serial"], out["serial_votes"] = best, serials.count(best)
    return out


def hhmmss(x):
    return "-" if x is None else "%02d:%02d:%05.2f" % (x // 3600, x % 3600 // 60, x % 60)


def run_dir(d, date):
    res = {}
    for f in sorted(glob.glob(os.path.join(d, "src", "*.mp4"))):
        vid = os.path.splitext(os.path.basename(f))[0]
        r = read_video(f, date)
        res[vid] = r
        print("  %-14s start %s  (%d/%d reads agree)  camera %s (%d votes)" % (
            vid, hhmmss(r["start"]), r["agree"], r["reads"], r["serial"], r["serial_votes"]))
    os.makedirs(os.path.join(d, "sync"), exist_ok=True)
    with open(os.path.join(d, "sync", "stamps.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    return res


def selftest():
    fails = []

    def t(c, w):
        if not c:
            fails.append(w)
        print("  %-4s %s" % ("ok" if c else "FAIL", w))
    t(parse_clock("2022-08-14 15:24:36 -8600", "2022-08-14") == 15 * 3600 + 24 * 60 + 36, "clean read")
    t(parse_clock("2622-08-14 15:24:36 -8600", "2022-08-14") is None,
      "KNOWN-BAD: a garbled DATE is not trusted for its time")
    t(parse_clock("2022-08-14 15:74:36", "2022-08-14") is None, "KNOWN-BAD: impossible minute rejected")
    s = summarise([100.0, 100.4, 99.8, 160.0], [], 60)
    t(s["start"] is not None and abs(s["start"] - 100.0) < 0.5, "an outlier read does not move the start")
    t(summarise([100.0, 140.0], [], 60)["start"] is None,
      "KNOWN-BAD: two disagreeing reads are UNREAD, not averaged")
    # real control: audio-verified SLCPD cameras (bwc_sync loop closure 0.010 s)
    d = r"D:\Boyd Clips\bodycam\slcpd_20220814"
    off = os.path.join(d, "sync", "offsets.json")
    st = os.path.join(d, "sync", "stamps.json")
    if os.path.exists(off) and os.path.exists(st):
        with open(off, encoding="utf-8") as fh:
            o = json.load(fh)
        with open(st, encoding="utf-8") as fh:
            s = json.load(fh)
        grp = o["groups"][0]["offsets"] if "groups" in o else {}
        pairs = [(k.replace(".wav", ""), v) for k, v in grp.items()]
        pairs = [(k, v) for k, v in pairs if s.get(k, {}).get("start") is not None]
        if len(pairs) >= 2:
            base_k, base_v = pairs[0]
            errs = [abs((s[k]["start"] - s[base_k]["start"]) - (v - base_v)) for k, v in pairs[1:]]
            print("       audio-vs-clock disagreement: %s s" % ", ".join("%.2f" % e for e in errs))
            t(max(errs) <= 1.5, "clock agrees with independent AUDIO sync within 1.5 s (real footage)")
        else:
            t(False, "real control: need >=2 audio-synced cameras with a clock read")
    else:
        print("  skip real control (no SLCPD sync on disk)")
    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        return 1
    print("AXON_CLOCK_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dir")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.dir and a.date:
        run_dir(a.dir, a.date)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
