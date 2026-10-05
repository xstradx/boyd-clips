#!/usr/bin/env python3
"""incidents.py - find police incidents whose bodycam is ALREADY PUBLIC from
multiple officers, and rank them.

WHY THIS EXISTS
---------------
Police departments publish their own critical-incident footage on YouTube, and
several publish ONE VIDEO PER OFFICER. Measured 2026-09-03, HPD Critical
Incidents:

    HPD Critical Incident - 2026-07-06 at 4100 Westheimer - Mejia
    HPD Critical Incident - 2026-07-06 at 4100 Westheimer - Gutierrez
    ... 10 officer angles for one incident, ~150 views each

while the channels that ASSEMBLE this genre do 1.3M-22M a video. The raw
material is free, structured, and unwatched. This tool finds it.

SOURCING. yt-dlp (on PATH, measured), no API key, `--flat-playlist` per agency
channel. Same mechanism as tools/case_search.py, which searches for a case;
this one enumerates a channel and GROUPS its videos into incidents.

THE GROUPING KEY is the agency's own title convention. HPD writes
"<date> at <address> - <officer>", so date+address is the incident and the
trailing name is the angle. Every agency has its own; config/agencies.json
carries one ordered pattern list per agency and the parse is refused rather
than guessed when none match (an unparsed title is REPORTED, never silently
dropped - see check_unparsed()).

USAGE
    python tools/incidents.py --selftest
    python tools/incidents.py --harvest              # all enabled agencies
    python tools/incidents.py --harvest hpd sapd     # named agencies
    python tools/incidents.py --report               # ranked shortlist
    python tools/incidents.py --report --min-angles 3 --json out.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENCIES = os.path.join(ROOT, "config", "agencies.json")
CACHE = os.path.join(ROOT, "data", "bwc")

YTDLP_TIMEOUT = 300      # a 255-video channel took ~40 s; 300 is slack, measured
SLEEP_S = 1.5            # between channels, same politeness as case_search
MIN_ANGLES = 2           # an "incident" needs at least two officer angles to matter

# Words that mark an incident as one where somebody was shot or died. Per
# docs/reference/LONGFORM-ANTIPATTERNS.md 2.1 those are LIMITED ADS at best
# ("any bodycam frame containing a body even partially"), so they are flagged,
# not dropped - the flag drives ordering, and it is Nathan's call whether to use
# them.
_GRAPHIC = re.compile(
    r"\b(?:officer[- ]involved shooting|ois\b|shooting|shot|fatal|homicide|"
    r"death|died|deceased|suicide|stabbing|in[- ]custody death)\b", re.I)

# The entertaining, ad-safe end of the same channels: DWI, pursuit, resisting.
_LIVELY = re.compile(
    r"\b(?:dwi|dui|intoxicat|pursuit|chase|resist|evading|assault on a|"
    r"disorderly|traffic stop|arrest of|hit\s*&\s*run|hit and run|"
    r"barricad|standoff|burglar|robbery|theft)\b", re.I)


# ------------------------------------------------------------------ registry
def load_agencies(path=AGENCIES):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def cache_path(key):
    return os.path.join(CACHE, "%s.json" % key)


# ------------------------------------------------------------------ harvest
def ytdlp_channel(url, timeout=YTDLP_TIMEOUT):
    """-> (entries, err). Flat channel listing, no download."""
    cmd = ["yt-dlp", url, "--flat-playlist", "--dump-single-json",
           "--no-download", "--no-warnings", "-q",
           "--extractor-args", "youtubetab:approximate_date"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return None, "yt-dlp not on PATH"
    except subprocess.TimeoutExpired:
        return None, "yt-dlp timed out after %ds" % timeout
    if r.returncode != 0 or not r.stdout.strip():
        return None, (r.stderr or "").strip()[-300:] or "exit %d, empty" % r.returncode
    try:
        d = json.loads(r.stdout)
    except ValueError as e:
        return None, "bad JSON from yt-dlp: %s" % e
    return (d.get("entries") or []), ""


def harvest(keys=None, path=AGENCIES, sleep_s=SLEEP_S, verbose=True):
    """Fetch each agency channel to data/bwc/<key>.json. -> {key: (n, err)}"""
    reg = load_agencies(path)
    os.makedirs(CACHE, exist_ok=True)
    out = {}
    todo = [(k, a) for k, a in reg["agencies"].items()
            if (keys is None and a.get("enabled", True)) or (keys and k in keys)]
    for i, (key, ag) in enumerate(todo):
        entries, err = ytdlp_channel(ag["url"])
        if entries is None:
            out[key] = (0, err)
            if verbose:
                print("  %-14s FAIL  %s" % (key, err))
        else:
            rows = [{"id": e.get("id"), "title": e.get("title") or "",
                     "duration": e.get("duration") or 0,
                     "view_count": e.get("view_count") or 0,
                     "url": e.get("url") or ""}
                    for e in entries if e.get("id")]
            with open(cache_path(key), "w", encoding="utf-8") as fh:
                json.dump({"agency": key, "channel": ag.get("name", key),
                           "fetched": time.strftime("%Y-%m-%d %H:%M:%S"),
                           "videos": rows}, fh, indent=1)
            out[key] = (len(rows), "")
            if verbose:
                print("  %-14s %4d videos" % (key, len(rows)))
        if i < len(todo) - 1:
            time.sleep(sleep_s)
    return out


def load_cached(key):
    p = cache_path(key)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ parsing
def parse_title(title, patterns):
    """-> dict(date, loc, officer) or None. Patterns tried in order; the first
    that matches wins. `officer` is None for an agency's own combined video."""
    for pat in patterns:
        m = re.search(pat, title, re.I)
        if not m:
            continue
        g = m.groupdict()
        loc = (g.get("loc") or "").strip(" -–—.,")
        date = (g.get("date") or "").strip()
        if not loc and not date:
            continue
        officer = (g.get("officer") or "").strip(" -–—.,") or None
        if officer:
            # "Sauceda 1" / "Sauceda 2" are two cameras on one officer; "L.
            # Houston" carries an initial; "Greenhaw BWC" carries a suffix.
            officer = re.sub(r"\s*\b(?:bwc|body ?cam(?:era)?|dash ?cam)\b\s*", " ",
                             officer, flags=re.I).strip()
            officer = re.sub(r"\s+", " ", officer)
            if not officer:
                officer = None
        return {"date": date, "loc": loc, "officer": officer}
    return None


_MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def norm_date(s):
    """Any of the date spellings agencies use -> YYYY-MM-DD, else the input.
    DC MPD writes ONE incident as '9/6/2026', '6/24/26' and 'November 17,
    2025' across its angle titles; keyed raw, those angles would split."""
    t = (s or "").strip()
    m = re.match(r"^(\d{4})[-\s](\d{1,2})[-\s](\d{1,2})$", t)
    if m:
        return "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2}|\d{4})$", t)
    if m:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        return "%d-%02d-%02d" % (y, int(m.group(1)), int(m.group(2)))
    m = re.match(r"^([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})$", t)
    if m and m.group(1).lower() in _MONTHS:
        return "%s-%02d-%02d" % (m.group(3), _MONTHS[m.group(1).lower()], int(m.group(2)))
    return t


def incident_key(agency, parsed):
    """The grouping key. Location is normalised so '4100 Westheimer' and
    '4100  westheimer.' land together."""
    loc = re.sub(r"[^a-z0-9 ]+", " ", parsed["loc"].lower())
    loc = re.sub(r"\s+", " ", loc).strip()
    return "%s|%s|%s" % (agency, norm_date(parsed["date"]), loc)


def strip_variants(title, ag):
    """Remove the markers that distinguish a REPUBLICATION of the same footage
    from a genuinely different camera. SAPD posts '[RAW ]...: 600 Aurora Ave'
    (a raw cut and an edited cut of one incident); ATXN posts a '- Espanol'
    duplicate of every briefing. Neither pair is two angles, and counting them
    as such would report single-angle incidents as multi-angle - the exact
    false positive this whole tool exists to avoid."""
    t = title
    for k in ("variant_prefix", "variant_suffix"):
        pat = ag.get(k)
        if pat:
            t = re.sub(pat, "", t, flags=re.I)
    return t.strip()


def run_family(title, ag):
    """-> a family string when `title` is one of the agency's UNDATED
    run-titles, else None. SLCPD posts every angle of an incident back to back
    under one identical, undated title ('SLCPD Releases Body-Worn Camera
    Footage in Officer Involved Critical Incident' x6), and the same title
    recurs for a different incident months later. Grouping identical titles
    would weld those incidents together; grouping CONSECUTIVE uploads does
    not. The family drops the footage-kind words so a run's '...Releases 9-1-1
    Calls' joins the '...Releases Body-Worn Camera Footage' beside it."""
    for pat in ag.get("run_patterns") or []:
        if re.search(pat, title, re.I):
            fam = re.sub(r"body[- ]worn(?:[- ]camera)?(?: footage| video)?|9-?1-?1 calls?|bwc(?: videos?)?",
                         "", title, flags=re.I)
            return re.sub(r"[^a-z]+", " ", fam.lower()).strip()
    return None


RUN_GAP = 1   # one unrelated upload may sit inside a run (measured: SLCPD idx 65)


def parse_all(key, ag, videos):
    """-> [(video, base_title, parsed_or_None)], in channel order. Parsed by
    the agency's patterns first; undated run-titles get a run key."""
    pats = ag.get("patterns") or []
    out, run_id, run_fam, gap = [], None, None, 0
    for v in videos:
        base = strip_variants(v["title"], ag)
        p = parse_title(base, pats)
        if p and not p["date"] and p["loc"] == base.strip(" -–—.,")                 and run_family(base, ag) is not None:
            # a catch-all "whole title" parse carries no identity; for a
            # run-title the upload order is the identity, so the run wins
            p = None
        if p is None:
            fam = run_family(base, ag)
            if fam is not None:
                if fam != run_fam or run_id is None:
                    run_id, run_fam = v["id"], fam
                gap = 0
                p = {"date": "", "loc": "run %s" % run_id, "officer": None}
            else:
                gap += 1
                if gap > RUN_GAP:
                    run_id, run_fam = None, None
        out.append((v, base, p))
    return out


def group(agency_keys=None, min_angles=MIN_ANGLES, path=AGENCIES):
    """-> (incidents, unparsed). Each incident carries its angle list.

    An ANGLE is one camera. Three conventions, all measured 2026-09-03:
      * officer named in the title (HPD)            -> one angle per officer
      * identical titles repeated (SLCPD `OICI`)    -> one angle per video
      * one combined edit per incident (everyone)   -> a single angle
    """
    reg = load_agencies(path)
    buckets = defaultdict(lambda: {"videos": [], "combined": []})
    unparsed = []
    for key, ag in reg["agencies"].items():
        if agency_keys and key not in agency_keys:
            continue
        data = load_cached(key)
        if not data:
            continue
        shared = bool(ag.get("angles_share_title"))
        for v, base, p in parse_all(key, ag, data["videos"]):
            if not p:
                unparsed.append({"agency": key, "title": v["title"], "id": v["id"]})
                continue
            b = buckets[incident_key(key, p)]
            b["agency"] = key
            b["channel"] = data.get("channel", key)
            b["date"] = p["date"]
            b["loc"] = p["loc"]
            b["shared_title"] = shared
            row = dict(v, officer=p["officer"], base_title=base)
            if p["officer"] or shared:
                b["videos"].append(row)
            else:
                b["combined"].append(row)

    incidents = []
    for k, b in buckets.items():
        angles = b["videos"]
        if not b.get("shared_title"):
            # Collapse republications of one camera: same normalised title =
            # same footage. Only skipped where the agency is KNOWN to publish
            # separate angles under one title.
            seen, uniq = set(), []
            for v in angles:
                sig = (v["base_title"].lower(), v["officer"] or "")
                if sig in seen:
                    continue
                seen.add(sig)
                uniq.append(v)
            angles = uniq
        if len(angles) < min_angles:
            continue
        allv = angles + b["combined"]
        b["key"] = k
        b["videos"] = angles
        b["angles"] = len(angles)
        b["runtime_s"] = sum(v["duration"] for v in allv)
        b["views_total"] = sum(v["view_count"] for v in allv)
        b["views_max"] = max([v["view_count"] for v in allv] or [0])
        blob = " ".join(v["title"] for v in allv)
        b["graphic"] = bool(_GRAPHIC.search(blob))
        b["lively"] = bool(_LIVELY.search(blob))
        incidents.append(b)
    return incidents, unparsed


# ------------------------------------------------------------------ scoring
def score(inc):
    """Rank on the two axes the plan names: how many angles are already public,
    and how little attention the incident has had. Deliberately NOT a single
    opaque number - the components are printed so a bad rank is diagnosable."""
    angles = inc["angles"]
    mins = inc["runtime_s"] / 60.0
    # Angle count is the moat: nobody else assembles these.
    s = 10.0 * angles
    # Enough material to cut a long-form. The winners run 13-39 min.
    s += 12.0 if mins >= 13 else (6.0 if mins >= 6 else 0.0)
    # Unwatched is the opportunity; a video already at 100k has been seen.
    s += 10.0 if inc["views_max"] < 2000 else (5.0 if inc["views_max"] < 20000 else 0.0)
    # Ad-safety and entertainment, per LONGFORM-ANTIPATTERNS 2.1.
    if inc["lively"]:
        s += 8.0
    if inc["graphic"]:
        s -= 6.0
    inc["score"] = round(s, 1)
    return inc["score"]


# An INDEPENDENT test for "this title is about a bodycam/critical incident",
# deliberately written without reference to any agency's parse pattern. It is
# the denominator for coverage, so it must not share logic with the thing it
# judges - otherwise the check would agree with the parser by construction.
_RELEVANT = re.compile(
    r"critical incident|body[- ]?worn|bodycam|body cam|officer[- ]involved|"
    r"\bois\b|\boici\b|video release|dash ?cam", re.I)


def check_coverage(unparsed, cached_by_agency, floor=0.90):
    """Of the titles that INDEPENDENTLY look like incident releases, what
    fraction did the agency's pattern actually parse?

    This replaced a per-agency cap on raw unparsed fraction, which was the
    wrong oracle twice over. Measured against a whole channel, the number is
    dominated by content that is correctly unparsed - ATXN is the City of
    Austin channel and 99% of it is council meetings - so the threshold says
    nothing about the pattern and can be raised until it passes. Worse, that
    is exactly what tuning a gate to go green looks like from the inside.

    Coverage against an independently-detected denominator cannot be fixed
    that way: the only way to raise it is to make the pattern match more of
    the videos that are genuinely incident releases.
    """
    miss = defaultdict(list)
    for u in unparsed:
        if _RELEVANT.search(u["title"]):
            miss[u["agency"]].append(u["title"])
    rows, ok = [], True
    for key, videos in sorted(cached_by_agency.items()):
        rel = [v for v in videos if _RELEVANT.search(v["title"])]
        if not rel:
            continue
        missed = len(miss[key])
        cov = (len(rel) - missed) / float(len(rel))
        good = cov >= floor
        ok = ok and good
        rows.append((key, len(rel) - missed, len(rel), cov, good, miss[key][:4]))
    return ok, rows


# ------------------------------------------------------------------ report
def report(min_angles=MIN_ANGLES, limit=40, as_json=None, path=AGENCIES):
    incidents, unparsed = group(min_angles=min_angles, path=path)
    totals = {}
    reg = load_agencies(path)
    for key in reg["agencies"]:
        d = load_cached(key)
        if d:
            totals[key] = len(d["videos"])
    total = sum(totals.values())
    for inc in incidents:
        score(inc)
    incidents.sort(key=lambda i: -i["score"])

    print("MULTI-ANGLE INCIDENTS  (>=%d officer angles, already public)" % min_angles)
    print("=" * 100)
    print("%5s %4s %7s %8s  %-9s %-11s %s" %
          ("SCORE", "ANG", "RUNTIME", "TOPVIEWS", "FLAGS", "DATE", "AGENCY / LOCATION"))
    print("-" * 100)
    for inc in incidents[:limit]:
        flags = ("GRAPHIC " if inc["graphic"] else "") + ("lively" if inc["lively"] else "")
        print("%5.1f %4d %6.1fm %8s  %-9s %-11s %s / %s" % (
            inc["score"], inc["angles"], inc["runtime_s"] / 60.0,
            "{:,}".format(inc["views_max"]), flags or "-", inc["date"],
            inc["agency"], inc["loc"][:44]))
    print("-" * 100)
    print("%d incidents with >=%d angles, from %d cached videos across %d agencies" %
          (len(incidents), min_angles, total, len(totals)))
    by_agency = defaultdict(int)
    for inc in incidents:
        by_agency[inc["agency"]] += 1
    print("multi-angle incidents by agency: %s" %
          (", ".join("%s=%d" % kv for kv in sorted(by_agency.items(), key=lambda x: -x[1])) or "none"))
    print()
    cached = {}
    for key in reg["agencies"]:
        dd = load_cached(key)
        if dd:
            cached[key] = dd["videos"]
    ok, rows = check_coverage(unparsed, cached)
    print("PATTERN COVERAGE - of titles that independently look like incident")
    print("releases, how many did the agency's own pattern parse? (floor 90%)")
    for key, got, rel, cov, good, samples in rows:
        print("   %-10s %4d/%-4d  %5.1f%%  %s" %
              (key, got, rel, 100 * cov, "ok" if good else "** BELOW FLOOR **"))
        if not good:
            for t_ in samples:
                print("        missed: %s" % t_[:78])
    print("COVERAGE: %s" % ("OK" if ok else "**FAIL** - a pattern is missing; the shortlist is under-counting"))
    if as_json:
        with open(as_json, "w", encoding="utf-8") as fh:
            json.dump(incidents, fh, indent=1)
        print("wrote %s" % as_json)
    return incidents, ok


# ------------------------------------------------------------------ selftest
HPD_PATS = [r"(?P<date>\d{4}-\d{2}-\d{2})\s+at\s+(?P<loc>.+?)(?:\s+-\s+(?P<officer>[^-]+))?$"]


def selftest():
    fails = []

    def t(cond, what):
        if not cond:
            fails.append(what)
        print("  %-4s %s" % ("ok" if cond else "FAIL", what))

    print("parse_title - the HPD convention")
    p = parse_title("HPD Critical Incident - 2026-08-08 at 8820 Westheimer - Leon", HPD_PATS)
    t(p and p["date"] == "2026-08-08", "date parsed")
    t(p and p["loc"] == "8820 Westheimer", "location parsed, officer not swallowed")
    t(p and p["officer"] == "Leon", "officer parsed")

    p2 = parse_title("HPD Critical Incident - 2026-08-08 at 8820 Westheimer", HPD_PATS)
    t(p2 and p2["officer"] is None, "agency combined video has no officer")
    t(p2 and p2["loc"] == "8820 Westheimer", "combined video parses same location")

    t(incident_key("hpd", p) == incident_key("hpd", p2),
      "an angle and the combined video share one incident key")

    p3 = parse_title("HPD Critical Incident - 2026-04-11 at 5400 Airline Drive - Greenhaw BWC", HPD_PATS)
    t(p3 and p3["officer"] == "Greenhaw", "'BWC' suffix stripped from officer name")

    p4 = parse_title("HPD Critical Incident - 2026-04-26 at 13600 East Freeway - L.  Houston", HPD_PATS)
    t(p4 and p4["officer"] == "L. Houston", "initial kept, whitespace collapsed")

    t(parse_title("Chief's Monthly Community Update", HPD_PATS) is None,
      "a non-incident title REFUSES to parse rather than guessing")

    print("incident_key - normalisation")
    a = parse_title("X - 2026-07-06 at 4100  Westheimer. - Mejia", HPD_PATS)
    b = parse_title("X - 2026-07-06 at 4100 westheimer - Day", HPD_PATS)
    t(incident_key("hpd", a) == incident_key("hpd", b),
      "case/space/punctuation differences group together")
    c = parse_title("X - 2026-07-01 at 4100 Westheimer - Mejia", HPD_PATS)
    t(incident_key("hpd", a) != incident_key("hpd", c),
      "KNOWN-BAD CONTROL: same address, different date does NOT group")
    d = parse_title("X - 2026-07-06 at 6200 Highway 6 - Mejia", HPD_PATS)
    t(incident_key("hpd", a) != incident_key("hpd", d),
      "KNOWN-BAD CONTROL: same date, different address does NOT group")

    print("norm_date - one incident, three spellings")
    t(norm_date("9/6/2026") == norm_date("September 6, 2026") == "2026-09-06", "m/d/yyyy == Month d, yyyy")
    t(norm_date("6/24/26") == "2026-06-24", "two-digit year")
    t(norm_date("Sept. 18, 2025") == "2025-09-18", "'Sept.' abbreviation")
    t(norm_date("2026-08-08") == "2026-08-08", "ISO unchanged (HPD keys stable)")
    t(norm_date("August 2024") == "August 2024", "KNOWN-BAD: a month-only date is left as-is, not guessed")

    print("strip_variants - a republication is not a second camera")
    sapd = {"variant_prefix": r"^\s*RAW\s+"}
    a = strip_variants("RAW San Antonio Police Critical Incident Video Release: 600 Aurora Ave", sapd)
    b = strip_variants("San Antonio Police Critical Incident Video Release: 600 Aurora Ave", sapd)
    t(a == b, "SAPD RAW cut and edited cut normalise to one title")
    atxn = {"variant_suffix": r"\s*-\s*Espa(?:n|ñ)ol\s*$"}
    t(strip_variants("Critical Incident Briefing - January 5th, 2021 - Alexander Gonzales - Espanol", atxn)
      == "Critical Incident Briefing - January 5th, 2021 - Alexander Gonzales",
      "ATXN Spanish duplicate normalises to the English title")
    t(strip_variants("HPD Critical Incident - 2026-08-08 at 8820 Westheimer - Leon", {}) ==
      "HPD Critical Incident - 2026-08-08 at 8820 Westheimer - Leon",
      "an agency with no variant rules is left untouched")

    print("run grouping - consecutive undated uploads, never across time")
    slc = {"angles_share_title": True, "patterns": [],
           "run_patterns": [r"releases body-worn camera footage in officer involved", r"invokes oici protocol"]}
    T = "SLCPD Releases Body-Worn Camera Footage in Officer Involved Critical Incident"
    vids = [{"id": "a", "title": T}, {"id": "b", "title": T}, {"id": "x", "title": "Chief update"},
            {"id": "y", "title": "Bike safety"}, {"id": "c", "title": T},
            {"id": "d", "title": "SLCPD Invokes OICI Protocol, Releases Body-Worn Camera Footage"},
            {"id": "e", "title": "SLCPD Invokes OICI Protocol, Releases 9-1-1 Calls"},
            {"id": "z", "title": "Car burglaries"},
            {"id": "f", "title": "SLCPD Invokes OICI Protocol, Releases Body-Worn Camera Footage"}]
    keys = {v["id"]: (p and incident_key("slcpd", p)) for v, _, p in parse_all("slcpd", slc, vids)}
    t(keys["a"] == keys["b"], "back-to-back identical titles share one incident")
    t(keys["c"] != keys["a"], "KNOWN-BAD: the same title after a 2-upload gap is a DIFFERENT incident")
    t(keys["d"] == keys["e"] == keys["f"], "a run's 911 upload and a 1-upload gap stay in the run")
    t(keys["x"] is None, "unrelated uploads stay unparsed")
    slc2 = dict(slc, patterns=[r"^(?P<loc>.*critical incident.*)$"])
    k2 = {v["id"]: (p and incident_key("slcpd", p)) for v, _, p in parse_all("slcpd", slc2, vids)}
    t(k2["a"] == k2["b"] and k2["c"] != k2["a"],
      "KNOWN-BAD: a catch-all whole-title pattern does not override run grouping")

    print("flags")
    t(bool(_GRAPHIC.search("Officer Involved Shooting at 100 Main")), "shooting flagged graphic")
    t(bool(_LIVELY.search("DWI Arrest of Councilman")), "DWI flagged lively")
    t(not _GRAPHIC.search("DWI Arrest of Councilman"), "a DWI arrest is not flagged graphic")

    print("check_coverage - the guard that stops a silent under-count")
    vids = [{"title": "HPD Critical Incident - 2026-08-08 at 1 Main - Leon"},
            {"title": "HPD Critical Incident - 2026-08-08 at 1 Main - Zhang"},
            {"title": "Chief's Monthly Community Update"}]
    okc, rows = check_coverage([], {"hpd": vids})
    t(okc and rows and rows[0][2] == 2,
      "irrelevant titles are excluded from the denominator, not counted as misses")
    okc2, rows2 = check_coverage(
        [{"agency": "hpd", "title": "HPD Critical Incident - 2026-08-08 at 1 Main - Zhang"}],
        {"hpd": vids})
    t(not okc2, "a MISSED incident title drops coverage below the floor and FAILS")
    okc3, _ = check_coverage([{"agency": "hpd", "title": "Chief's Monthly Community Update"}],
                             {"hpd": vids})
    t(okc3, "KNOWN-BAD CONTROL: an unparsed NON-incident title does not fail the gate")

    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        for f in fails:
            print("   - %s" % f)
        return 1
    print("INCIDENTS_SELFTEST_OK")
    return 0


# ------------------------------------------------------------------ cli
def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--harvest", nargs="*", metavar="AGENCY")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--min-angles", type=int, default=MIN_ANGLES)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--json", dest="as_json")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()
    if a.harvest is not None:
        print("harvesting %s" % (", ".join(a.harvest) if a.harvest else "all enabled agencies"))
        res = harvest(a.harvest or None)
        n = sum(v[0] for v in res.values())
        print("cached %d videos from %d agencies" % (n, len(res)))
        if not a.report:
            return 0
    if a.report:
        _, ok = report(min_angles=a.min_angles, limit=a.limit, as_json=a.as_json)
        return 0 if ok else 2
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
