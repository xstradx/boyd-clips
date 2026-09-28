#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""denver.py - harvest Denver PD's publicly released incident recordings.

WHY DENVER IS THE BEST SOURCE FOUND
-----------------------------------
Colorado C.R.S. s24-31-902 forces agencies to release ALL UNEDITED recordings of
an incident within 21 days. Denver complies by publishing one public Google
Drive folder per incident, one file per camera, directly downloadable - no
records request, no fee, no YouTube age-gate, no bot check.

Measured 2026-09-03: the 2025-08-23 traffic stop at 200 S Julian Street is
published as TWELVE separate camera files. Compare with the two YouTube-based
sources: HPD names its officers but age-restricts every upload, and SLCPD posts
angles under identical titles. Denver is the only one that is both multi-angle
and freely downloadable.

Denver also releases the ORDINARY incidents, which is what the channel actually
wants - Traffic Stop, Trespass, Obstruction, Theft, Warrant, Vehicle Search -
not only officer-involved shootings. Per docs/reference/LONGFORM-ANTIPATTERNS.md
2.1 those ordinary ones are the ad-safe ones.

Denver blurs before release (nudity, sexual assault, medical emergencies,
minors, home interiors), so no redaction work is needed on our side.

AUDIO ONLY BY DEFAULT. One angle is ~376 MB; twelve is ~4.5 GB. Sync needs only
the audio, so ffmpeg streams each file over HTTP and writes an 8 kHz mono wav
(~5 MB, ~22 s per angle) without ever storing the video. Pull video later, for
the angles that actually make the cut.

    python tools/denver.py --selftest
    python tools/denver.py --list
    python tools/denver.py --files <FOLDER_ID>
    python tools/denver.py --audio <FOLDER_ID> --out data/bwc/sync/<name>
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "config", "denver_incidents.json")
UA = "Mozilla/5.0"

# The releases page. Folder ids are stable; the page is re-read by --refresh.
PAGE = ("https://www.denvergov.org/Government/Agencies-Departments-Offices/"
        "Agencies-Departments-Offices-Directory/Police-Department/"
        "Publicly-Released-Recordings")

# Incident kinds that are ad-safe and entertaining rather than a death.
_ORDINARY = re.compile(
    r"traffic stop|trespass|obstruction|theft|warrant|vehicle search|arrest|"
    r"protest|contact|auto theft", re.I)
_GRAPHIC = re.compile(r"shooting|homicide|death|fatal", re.I)


def _opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", UA)]
    return op


def folder_files(folder_id, timeout=60):
    """-> [(file_id, name)] for a public Drive folder.

    Drive server-renders the listing, so the names arrive as
    aria-label="<name> Video Shared" and the ids as data-id on the same row.
    Neither alone is enough: data-id repeats three times per row and the labels
    carry no id. The document is therefore walked ONCE in order, binding each
    new data-id to the next label that follows it - which is why this is a
    single regex alternation over both patterns rather than two searches.
    """
    op = _opener()
    url = "https://drive.google.com/drive/folders/%s" % folder_id
    html = op.open(url, timeout=timeout).read().decode("utf-8", "replace")
    toks = re.finditer(
        r'data-id="([-\w]{20,})"|aria-label="([^"]+?)\s+(?:Video|Audio|PDF|File|Image)\s+Shared"',
        html)
    cur, out, seen = None, [], set()
    for m in toks:
        if m.group(1):
            cur = m.group(1)
        elif m.group(2) and cur and cur not in seen:
            seen.add(cur)
            out.append((cur, m.group(2)))
    return out


def direct_url(file_id):
    """Drive serves an HTML interstitial for anything large before it serves
    the file. The confirm token lifts it; usercontent is the host that actually
    streams the bytes."""
    return ("https://drive.usercontent.google.com/download"
            "?id=%s&export=download&confirm=t" % file_id)


def fetch_audio(file_id, dest, sr=8000, timeout=900):
    """Stream the remote mp4 and write mono wav. Video is never stored."""
    cmd = ["ffmpeg", "-v", "error", "-i", direct_url(file_id),
           "-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", "-y", dest]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode != 0 or not os.path.exists(dest):
        return False, (r.stderr or b"").decode("utf-8", "replace")[-200:]
    return True, ""


def fetch_video(file_id, dest, timeout=3600):
    """Download the full mp4. ~376 MB per angle, so these go to D: with the
    other renders, never into OneDrive (5 GB quota, standing rule)."""
    op = _opener()
    r = op.open(direct_url(file_id), timeout=120)
    if "video" not in (r.headers.get("Content-Type") or ""):
        return False, "not video: %s" % r.headers.get("Content-Type")
    total = int(r.headers.get("Content-Length") or 0)
    got = 0
    tmp = dest + ".part"
    with open(tmp, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
    if total and abs(got - total) > 1024:
        os.remove(tmp)
        return False, "short read %d/%d" % (got, total)
    os.replace(tmp, dest)
    return True, ""


def probe(path):
    """Frame timing facts that decide whether the file can be cut safely.
    SWGDE 19-V-005: read per-frame packet times, never r_frame_rate - a
    released bodycam file is a transcode and may carry variable frame timing,
    including timing that CHANGES MID-FILE where the silent pre-event buffer
    was encoded differently from the active portion."""
    def q(args):
        r = subprocess.run(["ffprobe", "-v", "error"] + args + [path],
                           capture_output=True, text=True)
        return (r.stdout or "").strip()
    info = q(["-select_streams", "v:0", "-show_entries",
              "stream=r_frame_rate,avg_frame_rate,codec_name,width,height,nb_frames",
              "-of", "default=nw=1"])
    dur = q(["-show_entries", "format=duration", "-of", "default=nw=1:nk=1"])
    ctime = q(["-show_entries", "format_tags=creation_time", "-of", "default=nw=1:nk=1"])
    pts = q(["-select_streams", "v:0", "-read_intervals", "%+#600",
             "-show_entries", "frame=pkt_pts_time,best_effort_timestamp_time",
             "-of", "csv=p=0"])
    deltas = []
    vals = []
    for line in pts.splitlines():
        for tok in line.replace(",", " ").split():
            try:
                vals.append(float(tok))
                break
            except ValueError:
                continue
    vals = sorted(v for v in vals if v == v)
    for a, b in zip(vals, vals[1:]):
        d = b - a
        if 0 < d < 5:
            deltas.append(d)
    vfr = None
    if len(deltas) > 20:
        med = sorted(deltas)[len(deltas) // 2]
        spread = sum(1 for d in deltas if abs(d - med) > 0.25 * med) / float(len(deltas))
        vfr = spread > 0.02
    return {"info": info, "duration": dur, "creation_time": ctime,
            "frame_deltas": len(deltas), "vfr": vfr}


def safe_name(name, idx):
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    base = re.sub(r"\.mp4$", "", base, flags=re.I)
    return "%02d_%s.wav" % (idx, base[:60])


def load_index():
    if not os.path.exists(INDEX):
        return {"incidents": []}
    with open(INDEX, encoding="utf-8") as fh:
        return json.load(fh)


def cmd_list():
    idx = load_index()
    inc = idx.get("incidents", [])
    if not inc:
        print("no index at %s" % INDEX)
        return 2
    print("DENVER PD PUBLICLY RELEASED RECORDINGS  (C.R.S. 24-31-902)")
    print("=" * 92)
    print("%-12s %-9s %-46s %s" % ("DATE", "CLASS", "LOCATION / KIND", "FOLDER"))
    print("-" * 92)
    for i in inc:
        kind = "GRAPHIC" if i.get("graphic") else ("ordinary" if i.get("ordinary") else "-")
        print("%-12s %-9s %-46s %s" % (i["date"], kind, i["label"][:46], i["folder"]))
    print("-" * 92)
    print("%d incidents; %d ordinary (ad-safe), %d graphic"
          % (len(inc), sum(1 for i in inc if i.get("ordinary") and not i.get("graphic")),
             sum(1 for i in inc if i.get("graphic"))))
    return 0


def cmd_files(folder_id):
    fs = folder_files(folder_id)
    print("%d files" % len(fs))
    for fid, n in fs:
        print("   %s  %s" % (fid, n))
    return 0 if fs else 3


def cmd_audio(folder_id, out):
    os.makedirs(out, exist_ok=True)
    fs = folder_files(folder_id)
    if not fs:
        print("no files listed for %s" % folder_id)
        return 3
    print("%d camera files; streaming audio only" % len(fs))
    ok = 0
    for i, (fid, name) in enumerate(fs, 1):
        dest = os.path.join(out, safe_name(name, i))
        if os.path.exists(dest) and os.path.getsize(dest) > 1000:
            print("   %2d/%d  cached   %s" % (i, len(fs), os.path.basename(dest)))
            ok += 1
            continue
        good, err = fetch_audio(fid, dest)
        print("   %2d/%d  %-8s %s%s" % (i, len(fs), "ok" if good else "FAIL",
                                        os.path.basename(dest),
                                        "" if good else "  " + err))
        ok += bool(good)
    print("%d/%d audio tracks in %s" % (ok, len(fs), out))
    return 0 if ok >= 2 else 3


def selftest():
    fails = []

    def t(cond, what):
        if not cond:
            fails.append(what)
        print("  %-4s %s" % ("ok" if cond else "FAIL", what))

    print("direct_url builds the post-interstitial host")
    u = direct_url("ABC123")
    t("drive.usercontent.google.com" in u, "uses the usercontent host")
    t("confirm=t" in u, "carries the confirm token that lifts the interstitial")

    print("safe_name")
    t(safe_name("200 S Julian St - Traffic Stop 1.mp4", 3) ==
      "03_200_S_Julian_St_-_Traffic_Stop_1.wav", "spaces and slashes sanitised, index prefixed")
    t(safe_name("a/b\\c:d.mp4", 1).startswith("01_"), "path separators cannot escape the directory")

    print("classification of incident labels")
    t(bool(_ORDINARY.search("200 S Julian Street - Traffic Stop")), "traffic stop is ordinary")
    t(bool(_GRAPHIC.search("E. Colfax Avenue - Officer-Involved Shooting")), "OIS is graphic")
    t(not _GRAPHIC.search("2500 Block 15th Street - Vehicle Search"),
      "KNOWN-BAD CONTROL: a vehicle search is not flagged graphic")

    print("folder parsing binds each id to the label that FOLLOWS it")
    html = ('<div data-id="AAAAAAAAAAAAAAAAAAAAAA"><div data-id="AAAAAAAAAAAAAAAAAAAAAA">'
            '<div aria-label="Stop 1.mp4 Video Shared"></div></div></div>'
            '<div data-id="BBBBBBBBBBBBBBBBBBBBBB">'
            '<div aria-label="Stop 2.mp4 Video Shared"></div></div>')
    toks = re.finditer(
        r'data-id="([-\w]{20,})"|aria-label="([^"]+?)\s+(?:Video|Audio|PDF|File|Image)\s+Shared"',
        html)
    cur, out, seen = None, [], set()
    for m in toks:
        if m.group(1):
            cur = m.group(1)
        elif m.group(2) and cur and cur not in seen:
            seen.add(cur)
            out.append((cur, m.group(2)))
    t(out == [("AAAAAAAAAAAAAAAAAAAAAA", "Stop 1.mp4"),
              ("BBBBBBBBBBBBBBBBBBBBBB", "Stop 2.mp4")],
      "a repeated data-id is bound once, to its own label")

    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        for f in fails:
            print("   - %s" % f)
        return 1
    print("DENVER_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--files", metavar="FOLDER_ID")
    ap.add_argument("--audio", metavar="FOLDER_ID")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.list:
        return cmd_list()
    if a.files:
        return cmd_files(a.files)
    if a.audio:
        if not a.out:
            print("--audio needs --out")
            return 2
        return cmd_audio(a.audio, a.out)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
