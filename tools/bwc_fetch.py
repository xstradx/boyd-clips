#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bwc_fetch.py - download every angle of one incident into
D:/Boyd Clips/bodycam/<slug>/src, ready for axon_clock / bwc_sync / bwc_cut.

The dramatic incidents are age-restricted on YouTube (measured 2026-09-28:
HPD, Anchorage and SLCPD 2025 releases all answer "Sign in to confirm your
age"). --cookies firefox reads the login of the THROWAWAY account Nathan signs
into Firefox (his decision, 2026-09-28 - never his channel account).

One file at a time with a pause: 3 parallel downloads tripped YouTube's bot
check the same day. Stops at the first bot/age refusal and says which.

    python tools/bwc_fetch.py --list "Aspen Meadow"
    python tools/bwc_fetch.py --case "8800 Aspen Meadow" --slug hpd_20250810 --cookies firefox
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "D:/Boyd Clips/bodycam"
PAUSE_S = 15
FMT = "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b"
BLOCK = re.compile(r"confirm you.?re not a bot|confirm your age|sign in", re.I)


def find_case(needle):
    with open(os.path.join(ROOT, "data", "finder", "cases.json"), encoding="utf-8") as fh:
        cases = json.load(fh)
    hits = [c for c in cases if needle.lower() in c["name"].lower()
            or any(needle.lower() in k.lower() for k in c.get("keys", []))]
    return hits


def ytid(url):
    m = re.search(r"v=([-\w]{11})", url)
    return m.group(1) if m else None


def fetch(case, slug, cookies=None):
    d = os.path.join(BASE, slug, "src")
    os.makedirs(d, exist_ok=True)
    ids = [ytid(a["url"]) for a in case["angles"] if ytid(a["url"])]
    got, blocked = [], None
    for i, vid in enumerate(ids):
        if any(f.startswith(vid + ".") and f.endswith(".mp4") for f in os.listdir(d)):
            got.append(vid)
            continue
        cmd = ["yt-dlp", "-q", "--no-warnings", "-f", FMT, "--merge-output-format", "mp4",
               "--write-info-json", "-o", os.path.join(d, "%(id)s.%(ext)s"),
               "https://www.youtube.com/watch?v=%s" % vid]
        if cookies:
            cmd[1:1] = ["--cookies-from-browser", cookies]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = any(f.startswith(vid + ".") and f.endswith(".mp4") for f in os.listdir(d))
        err = (r.stderr or "").strip().splitlines()[-1:] or [""]
        print("  %-12s %s" % (vid, "ok" if ok else "FAIL " + err[0][:110]))
        if ok:
            got.append(vid)
        elif BLOCK.search(err[0]):
            blocked = err[0]
            break
        if i < len(ids) - 1:
            time.sleep(PAUSE_S)
    with open(os.path.join(BASE, slug, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, indent=1)
    print("%d/%d angles on disk in %s%s" % (len(got), len(ids), d,
                                           ("  ** stopped: " + blocked) if blocked else ""))
    return got, blocked


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list")
    ap.add_argument("--case")
    ap.add_argument("--slug")
    ap.add_argument("--cookies", help="browser to read the login from, e.g. firefox")
    a = ap.parse_args(argv)
    if a.list:
        for c in find_case(a.list):
            print("%-60s %d angles %s" % (c["name"][:60], c["n_angles"], c["types"]))
        return 0
    if a.case and a.slug:
        hits = find_case(a.case)
        if len(hits) != 1:
            print("need exactly one case matching %r, found %d" % (a.case, len(hits)))
            return 2
        _, blocked = fetch(hits[0], a.slug, a.cookies)
        return 3 if blocked else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
