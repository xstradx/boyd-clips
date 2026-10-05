#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pov_audio.py - PROVE, from the audio, which uploads of a case are the same
recording and which are genuinely different cameras.

WHY TITLES ARE NOT ENOUGH
-------------------------
footage_finder.py groups uploads by name and footage type. It cannot tell
twelve re-edits of one interrogation from twelve different recordings, and it
cannot tell a second officer's bodycam from a news re-cut of the first. The
audio can.

THE MEASUREMENT (tools/bwc_sync.pair_match, spectral-flatness correlation)
Every pair of uploads is correlated. Two numbers decide the relationship:
  z      how far the best lag stands out from all other lags (>= 10 = real)
  peak r the Pearson correlation at that lag

Measured 2026-09-28, both sides of the line:
  same recording, re-encoded/trimmed/-6 dB/bandpassed (synthetic)  r = 0.957
  same recording, two channels' uploads of one interrogation (real) r = 0.970
  DIFFERENT cameras at the SAME scene, Denver 200 S Julian, 6 pairs r = 0.27-0.73

So:  z >= Z_ACCEPT and r >= R_SAME  -> SAME recording (a re-upload)
     z >= 15 and 0.25 <= r < R_SAME -> SHARED audio: a second camera of the same
                                    moment OR the same audio under commentary /
                                    court playback - a lead to check, not proof
     otherwise                      -> no trustworthy shared audio

Only SAME is proof. Two real officers' cameras and a court re-capture of one
911 call land in the same numeric range, so SHARED never counts as an angle.

    python tools/pov_audio.py --selftest
    python tools/pov_audio.py --case "Caleb Flynn" [--max 10]
    python tools/pov_audio.py --top 5          # the top named cases
Results: data/finder/audio/<case>.json, read by footage_finder --report.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import bwc_sync as bs  # noqa: E402

AUDIO = os.path.join(ROOT, "data", "finder", "audio")
R_SAME = 0.85          # between 0.73 (max, different cameras) and 0.957 (min, same)
Z_ACCEPT = bs.Z_ACCEPT
MIN_OVERLAP = 0.15     # a re-edit may carry only part of the tape
MAX_SECONDS = 2400     # first 40 min of each upload: bounds memory, covers the incident
MAX_DURATION = 3 * 3600
MAX_CANDIDATES = 10
DL_PAUSE_S = 20       # between downloads. 3 parallel downloads tripped YouTube's
                      # bot check after ~4 files (2026-09-28); it is IP rate-limiting
BOT = re.compile(r"confirm you.?re not a bot|sign in to confirm", re.I)


def safe(name):
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:60]


# ------------------------------------------------------------------ media
def fetch(url, vid):
    """-> (path, err). Full bestaudio at <=80 kbps; measured 18 min in 3.7 s.
    (Ranged --download-sections streams at ~2x realtime - far slower.)"""
    os.makedirs(AUDIO, exist_ok=True)
    for f in os.listdir(AUDIO):
        if f.startswith(vid + "."):
            return os.path.join(AUDIO, f), ""
    r = subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", "ba[abr<=80]/ba",
                        "-o", os.path.join(AUDIO, "%(id)s.%(ext)s"), url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=900)
    for f in os.listdir(AUDIO):
        if f.startswith(vid + ".") and not f.endswith(".part"):
            return os.path.join(AUDIO, f), ""
    return None, (r.stderr or "").strip().splitlines()[-1:] and (r.stderr or "").strip().splitlines()[-1][:160] or "no file"


def curve(path, seconds=MAX_SECONDS):
    cmd = ["ffmpeg", "-v", "error", "-t", str(seconds), "-i", path, "-f", "f32le",
           "-acodec", "pcm_f32le", "-ac", "1", "-ar", str(bs.SR), "-"]
    r = subprocess.run(cmd, capture_output=True)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    return bs.spectral_flatness(x) if len(x) > bs.SR * 5 else None


# ------------------------------------------------------------------ logic
Z_SHARED = 15.0       # a partial-audio claim needs a stronger peak than a full match.
                      # First live run 2026-09-28: 6 "links" between UNRELATED Epstein
                      # news clips, all z 10.5-13.0; real Denver camera pairs z 11-24.8.
R_SHARED = 0.25


def relate(off, z, r):
    """same   -> one recording (re-upload/re-encode).
    shared -> the two share part of their audio: EITHER a second camera of the
              same moment OR the same audio re-captured under commentary / court
              playback. On YouTube re-cuts the audio cannot tell these apart
              (measured: the Sarah Boone 911 call vs the same call 'played in
              court' scored z=21.7 r=0.535, inside the real second-camera range).
              Reported as a lead for eyes, never as a proven extra angle.
    none   -> no trustworthy shared audio."""
    if off is None or z < Z_ACCEPT:
        return "none"
    if r >= R_SAME:
        return "same"
    return "shared" if (z >= Z_SHARED and r >= R_SHARED) else "none"


class _UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def analyse(curves):
    """curves: list of flatness curves (None allowed). -> (edges, recordings)
    recordings: list of lists of indices that are ONE recording."""
    n = len(curves)
    edges = []
    for i, j in itertools.combinations(range(n), 2):
        if curves[i] is None or curves[j] is None:
            continue
        off, z, papr, r = bs.pair_match(curves[i], curves[j], min_overlap=MIN_OVERLAP)
        edges.append({"a": i, "b": j, "offset": off, "z": round(z, 1), "r": round(r, 3),
                      "rel": relate(off, z, r)})
    uf = _UF(n)
    for e in edges:
        if e["rel"] == "same":
            uf.union(e["a"], e["b"])
    groups = {}
    for i in range(n):
        if curves[i] is not None:
            groups.setdefault(uf.find(i), []).append(i)
    return edges, list(groups.values())


# ------------------------------------------------------------------ case
def candidates(case_name, max_n=MAX_CANDIDATES):
    import footage_finder as ff
    items = ff.load_items(ff.db())
    for it in items:
        if not it.get("incident_key"):
            it["types"] = ff.footage_types(it["title"]) or []
        it["people"] = ff.people(it["title"])
        it["compilation"] = bool(ff._COMPILATION.search(it["title"]))
    for g in ff.cluster(items):
        c = ff.build_case(g)
        if c["name"].lower() != case_name.lower():
            continue
        rank = {"official": 0, "news": 1, "other": 2}
        ms = [m for m in g if m["kind"] != "assembler" and not m.get("compilation")
              and m["uid"].startswith("yt:") and set(m["types"]) & ff.PRIMARY_TYPES
              and 0 < (m.get("duration") or 0) <= MAX_DURATION]
        # breadth first: the best upload of every type, then the rest by rank
        ms.sort(key=lambda m: (rank.get(m["kind"], 9), -(m.get("views") or 0)))
        out, seen_t = [], set()
        for m in ms:
            t = next(t for t in m["types"] if t in ff.PRIMARY_TYPES)
            if t not in seen_t:
                out.append(m)
                seen_t.add(t)
        for m in ms:
            if len(out) >= max_n:
                break
            if m not in out:
                out.append(m)
        return out[:max_n]
    return []


def run_case(case_name, max_n=MAX_CANDIDATES, verbose=True):
    import footage_finder as ff
    cands = candidates(case_name, max_n)
    if not cands:
        print("no case named %r in the store" % case_name)
        return None
    if verbose:
        print("%s: %d candidate uploads" % (case_name, len(cands)))
    got, blocked = [], False
    for m in cands:
        vid = m["uid"].split(":", 1)[1]
        if blocked:
            cached = [f for f in os.listdir(AUDIO) if f.startswith(vid + ".")] if os.path.isdir(AUDIO) else []
            got.append((os.path.join(AUDIO, cached[0]), "") if cached else (None, "skipped: bot-blocked"))
            continue
        had = os.path.isdir(AUDIO) and any(f.startswith(vid + ".") for f in os.listdir(AUDIO))
        path, err = fetch(m["url"], vid)
        got.append((path, err))
        if err and BOT.search(err):
            blocked = True          # stop hammering; the cache makes a rerun resume here
        elif not had:
            ff.time.sleep(DL_PAUSE_S)
    curves, errs = [], {}
    for m, (path, err) in zip(cands, got):
        curves.append(curve(path) if path else None)
        if not path:
            errs[m["url"]] = err
    edges, recs = analyse(curves)
    idx = {i: m for i, m in enumerate(cands)}
    recordings = []
    for g in recs:
        ms = [idx[i] for i in g]
        types = sorted({next(t for t in m["types"] if t in ff.PRIMARY_TYPES) for m in ms})
        recordings.append({"members": [m["url"] for m in ms], "titles": [m["title"] for m in ms],
                           "types": types, "rep": ms[0]["url"],
                           "duration": max(m.get("duration") or 0 for m in ms)})
    # scene links between DIFFERENT recordings = proven extra camera angles
    rec_of = {i: k for k, g in enumerate(recs) for i in g}
    scene = sorted({tuple(sorted((rec_of[e["a"]], rec_of[e["b"]])))
                    for e in edges if e["rel"] == "shared" and rec_of[e["a"]] != rec_of[e["b"]]})
    out = {"case": case_name, "checked": ff.time.strftime("%Y-%m-%d %H:%M"),
           "thresholds": {"R_SAME": R_SAME, "Z_ACCEPT": Z_ACCEPT, "MIN_OVERLAP": MIN_OVERLAP},
           "uploads": [{"url": m["url"], "title": m["title"], "channel": m["channel"],
                        "types": m["types"], "duration": m["duration"], "kind": m["kind"],
                        "analysed": curves[i] is not None} for i, m in idx.items()],
           "download_errors": errs, "bot_blocked": blocked,
           "complete": all(c is not None for c in curves), "edges": edges, "recordings": recordings,
           "shared_links": [list(p) for p in scene]}
    os.makedirs(AUDIO, exist_ok=True)
    with open(os.path.join(AUDIO, safe(case_name) + ".json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    if verbose:
        print("  analysed %d/%d, %d distinct recordings, %d shared-audio links (second camera OR re-captured audio - needs eyes)"
              % (sum(1 for c in curves if c is not None), len(cands), len(recordings), len(scene)))
        for k, r in enumerate(recordings):
            print("   R%d %-24s %d upload(s)  %s" % (k, ",".join(r["types"])[:24], len(r["members"]),
                                                     r["titles"][0][:70]))
        for a, b in scene:
            print("   SHARED R%d <-> R%d  (second camera, or same audio under commentary - check)" % (a, b))
        for u, e in errs.items():
            print("   download failed %s: %s" % (u, e[:90]))
        if blocked:
            print("  ** YouTube bot check hit - stopped. Rerun later; downloaded files are cached. **")
    return out


# ------------------------------------------------------------------ selftest
def selftest():
    fails = []

    def t(cond, what):
        if not cond:
            fails.append(what)
        print("  %-4s %s" % ("ok" if cond else "FAIL", what))

    scene = bs._scene(seconds=60.0, seed=3)
    a = bs._camera(scene, 0.0, seed=11)
    same = a[int(4 * bs.SR):] * 0.5                       # re-upload: trimmed, quieter
    unrelated = bs._camera(bs._scene(seconds=60.0, seed=99), 0.0, seed=13)
    cs = [bs.spectral_flatness(x) for x in (a, same, unrelated)]
    edges, recs = analyse(cs)
    rel = {(e["a"], e["b"]): e for e in edges}
    print("synthetic  (r: re-upload=%.3f unrelated=%.3f)" % (rel[(0, 1)]["r"], rel[(0, 2)]["r"]))
    t(rel[(0, 1)]["rel"] == "same", "trimmed quieter re-upload -> SAME recording")
    t(rel[(0, 2)]["rel"] == "none", "KNOWN-BAD: a different incident shares no audio")
    t(len(recs) == 2, "re-upload collapses: 3 uploads -> 2 distinct recordings")

    # REAL second cameras. A synthetic second camera is either cleaner than
    # any real pair (r=0.907) or, with a wearer mixed in, too weak to pass z -
    # tuning it until green would test the fixture, not the method. Denver's
    # 200 S Julian stop: officer cameras 2 and 8, verified by loop closure.
    print("real Denver cameras (different officers, one traffic stop)")
    d = os.path.join(ROOT, "data", "bwc", "sync", "denver_20250823_julian")
    f2 = os.path.join(d, "03_200_S_Julian_St_-_Traffic_Stop_2.wav")
    f8 = os.path.join(d, "09_200_S_Julian_St_-_Traffic_Stop_8.wav")
    if os.path.exists(f2) and os.path.exists(f8):
        c2, c8 = curve(f2), curve(f8)
        off, z, papr, r = bs.pair_match(c2, c8, min_overlap=MIN_OVERLAP)
        print("           z=%.1f r=%.3f" % (z, r))
        t(relate(off, z, r) == "shared", "two real officers' cameras -> SHARED, not SAME")
    else:
        t(False, "real Denver fixture present (fetch: tools/denver.py --audio)")
    t(relate(1.0, 20.0, 0.73) == "shared", "r=0.73 (measured max between two real cameras) is NOT same")
    t(relate(1.0, 12.2, 0.205) == "none", "KNOWN-BAD: measured Epstein false link (z=12.2 r=0.21) is rejected")
    t(relate(1.0, 13.0, 0.197) == "none", "KNOWN-BAD: measured Epstein false link (z=13.0 r=0.20) is rejected")
    t(relate(1.0, 20.0, 0.957) == "same", "r=0.957 (measured re-encode) IS same")
    t(relate(1.0, 4.0, 0.99) == "none", "KNOWN-BAD: a weak peak (z<10) is never trusted, whatever r")
    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        return 1
    print("POV_AUDIO_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--case")
    ap.add_argument("--top", type=int, help="run the top N named cases from data/finder/cases.json")
    ap.add_argument("--max", type=int, default=MAX_CANDIDATES)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.case:
        run_case(a.case, a.max)
        return 0
    if a.top:
        with open(os.path.join(ROOT, "data", "finder", "cases.json"), encoding="utf-8") as fh:
            cases = [c for c in json.load(fh) if c["people"] and not c["keys"]][:a.top]
        for c in cases:
            run_case(c["name"], a.max)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
