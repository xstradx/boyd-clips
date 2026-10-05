#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""incident_demand.py - did anything CRAZY happen? Ask the channels that
already cut it.

WHY
---
The first multi-angle cut (SLCPD 2022-08-14) was picked for its 9 angles and
was dull: Nathan, 2026-09-28, "nothing crazy reaklly happeend tho". Angle count
measures supply, not drama. The big channels (PoliceActivity, Code Blue Cam,
news) have already shown the world many of these incidents; their TITLE says
what happens ("Suspect Grabs Officer's Gun During Traffic Stop") and their
VIEW COUNT says whether people wanted to watch it. That is the best cheap
evidence of drama available before downloading a single file.

For every multi-angle agency incident in data/finder/cases.json, search YouTube
(keyless) for re-uploads by city + month (+ street), keep only results that
name the city AND the month or street, drop the agency's own upload, and keep
the most-viewed title.

    python tools/incident_demand.py --selftest
    python tools/incident_demand.py --run [--min-angles 3]
Writes data/finder/demand.json and prints a ranked shortlist.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import footage_finder as ff  # noqa: E402

OUT = os.path.join(ROOT, "data", "finder", "demand.json")
CITY = {"hpd": "Houston", "slcpd": "Salt Lake City", "denver": "Denver", "sparks": "Sparks",
        "anchorage": "Anchorage", "dcmpd": "DC", "aurora": "Aurora", "stlcounty": "St. Louis County",
        "phoenix": "Phoenix", "sapd": "San Antonio", "reno": "Reno", "lvmpd": "Las Vegas",
        "austin": "Austin", "tempe": "Tempe", "oakland": "Oakland", "fullerton": "Fullerton",
        "cspd": "Colorado Springs", "riverside": "Riverside County", "lasd": "Los Angeles County",
        "detroit": "Detroit"}
CITY_ALIASES = {"DC": ["DC", "D.C.", "Washington"], "Salt Lake City": ["Salt Lake", "SLC"],
                "St. Louis County": ["St. Louis", "St Louis"], "Las Vegas": ["Las Vegas", "LVMPD"]}
MONTHS = "January February March April May June July August September October November December".split()


def parse_key(key):
    agency, date, loc = (key.split("|") + ["", ""])[:3]
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date)
    month = "%s %s" % (MONTHS[int(m.group(2)) - 1], m.group(1)) if m else ""
    street = ""
    if loc and not loc.startswith("run "):
        street = re.sub(r"^\d+\s+(block\s+)?", "", loc).strip()
        street = re.sub(r"\b(n|s|e|w|st|ave|dr|rd|blvd|street|avenue|drive|road)\b\.?", "", street, flags=re.I)
        street = " ".join(w for w in street.split() if len(w) > 2)[:30]
    return agency, month, street


def queries(key):
    agency, month, street = parse_key(key)
    city = CITY.get(agency, agency)
    q = []
    if street:
        q.append("%s police bodycam %s %s" % (city, street, month.split(" ")[-1] if month else ""))
    if month:
        q.append("%s police bodycam %s" % (city, month))
    return [x.strip() for x in q if x.strip()]


def relevant(item, key):
    """The result must name the city AND (the month or the street). A
    'Houston police bodycam' hit from another month is a different incident."""
    agency, month, street = parse_key(key)
    city = CITY.get(agency, agency)
    text = "%s %s" % (item["title"], item.get("description") or "")
    names = CITY_ALIASES.get(city, [city])
    if not any(n.lower() in text.lower() for n in names):
        return False
    mon = month.split(" ")[0] if month else ""
    yr = month.split(" ")[-1] if month else ""
    by_month = bool(mon) and mon.lower() in text.lower() and yr in text
    by_street = bool(street) and all(w.lower() in text.lower() for w in street.split()[:2])
    return by_month or by_street


def probe(case):
    key = case["keys"][0]
    agency = key.split("|")[0]
    own = {a["url"] for a in case["angles"]}
    hits = []
    for q in queries(key):
        got, _ = ff.yt_search(q, n=20)
        for it in got:
            if it["url"] in own or ff._OFFICIAL.search(it["channel"] or ""):
                continue
            if relevant(it, key):
                hits.append(it)
    hits.sort(key=lambda x: -(x.get("views") or 0))
    seen, top = set(), []
    for h in hits:
        if h["url"] not in seen:
            seen.add(h["url"])
            top.append({k: h.get(k) for k in ("title", "channel", "views", "url", "duration")})
    return {"key": key, "name": case["name"], "angles": case["n_angles"], "types": case["types"],
            "max_views": top[0]["views"] if top else 0, "top": top[:4], "queries": queries(key)}


def run(min_angles=3):
    with open(os.path.join(ROOT, "data", "finder", "cases.json"), encoding="utf-8") as fh:
        cases = [c for c in json.load(fh) if c["keys"] and c["n_angles"] >= min_angles]
    out = []
    for i, c in enumerate(cases):
        r = probe(c)
        out.append(r)
        print("  %3d/%d %-48s %9s  %s" % (i + 1, len(cases), r["name"][:48], "{:,}".format(r["max_views"]),
                                         (r["top"][0]["title"][:60] if r["top"] else "-")))
    out.sort(key=lambda r: -r["max_views"])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    return out


def selftest():
    fails = []

    def t(c, w):
        if not c:
            fails.append(w)
        print("  %-4s %s" % ("ok" if c else "FAIL", w))
    a, m, s = parse_key("hpd|2026-07-06|4100 westheimer")
    t((a, m, s) == ("hpd", "July 2026", "westheimer"), "key -> agency, month, street")
    k = "hpd|2026-07-06|4100 westheimer"
    t(relevant({"title": "Houston Cop Shot on Westheimer, Bodycam Shows"}, k), "city + street matches")
    t(relevant({"title": "Bodycam: Houston officers, July 2026 standoff"}, k), "city + month matches")
    t(not relevant({"title": "Houston police bodycam March 2024 chase"}, k),
      "KNOWN-BAD: same city, different month and street is a different incident")
    t(not relevant({"title": "Westheimer-style standoff in Dallas July 2026"}, k),
      "KNOWN-BAD: street/month without the city does not match")
    t(parse_key("slcpd||run abc")[2] == "", "undated run key yields no street")
    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        return 1
    print("INCIDENT_DEMAND_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--min-angles", type=int, default=3)
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.run:
        run(a.min_angles)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
