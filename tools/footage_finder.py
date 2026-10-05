#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""footage_finder.py - find EVERY public point of view of one police incident:
each officer's bodycam, dashcam, the interrogation, the 911 call, surveillance.

WHY THIS EXISTS
---------------
The earlier attempt (src/texas_case_scout) researched Texas court cases and
emitted "LIKELY FOOTAGE - predictions, not located recordings". It never
returned a single playable video, and Texas is the one state where bodycam is
not presumptively public (see BODYCAM-STATE.md). This tool starts from the
other end: from footage that is ALREADY PUBLIC, and works out which incidents
have the most distinct angles of it.

SOURCES (each an adapter returning the same Item shape)
  agency    Police-department YouTube channels in config/agencies.json, cached
            by tools/incidents.py. Official, often one video per officer.
  denver    Denver PD's public Google Drive folders, one file per camera
            (C.R.S. 24-31-902 forces release of every unedited recording).
  search    Keyless YouTube search over a query bank that covers every footage
            type: bodycam, dashcam, interrogation, 911, surveillance, jail.
  leads     The big assembly channels (Code Blue Cam, JCS, PoliceActivity ...)
            are read for WHICH incidents have footage out there; their uploads
            are never counted as angles, they only seed targeted searches.

PIPELINE
  collect  -> classify (footage type, source kind, people, places, date)
           -> cluster into cases -> expand the best cases with targeted
           searches ("<name> bodycam", "<name> interrogation" ...) -> recluster
           -> dedupe republications of the same footage -> score -> report.

An ANGLE is a distinct recording. The same interrogation re-uploaded by four
channels is ONE angle; two officers' bodycams of one stop are TWO. Republished
copies are detected by duration (+-3 s) plus a shared identity, and the
official or longest copy is kept.

    python tools/footage_finder.py --selftest
    python tools/footage_finder.py --run                 # collect+expand+report
    python tools/footage_finder.py --run --no-expand
    python tools/footage_finder.py --report              # re-report from the store
    python tools/footage_finder.py --case "Caleb Flynn"  # targeted build of one case

Output: data/finder/cases.json and data/finder/REPORT.html.
Nothing is downloaded; this finds and ranks. Media stays where it is published.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

OUT = os.path.join(ROOT, "data", "finder")
DB = os.path.join(OUT, "finder.sqlite3")
CACHE = os.path.join(OUT, "cache")
AGENCIES = os.path.join(ROOT, "config", "agencies.json")
DENVER_INDEX = os.path.join(ROOT, "config", "denver_incidents.json")
DENVER_PAGE = ("https://www.denvergov.org/Government/Agencies-Departments-Offices/"
               "Agencies-Departments-Offices-Directory/Police-Department/"
               "Publicly-Released-Recordings")

SEARCH_N = 40            # results per query; ytsearch is keyless and cheap
CACHE_DAYS = 3           # a query re-runs after this many days
WORKERS = 4
COMMON_NAME_ITEMS = 300  # expansion returns 40/query, so a famous case passes 60
DUP_TOL_S = 3            # same footage re-uploaded keeps its duration

# ------------------------------------------------------------------ vocab
FOOTAGE_TYPES = [
    ("interrogation", r"interrogat|police interview|detective interview|"
                      r"interview room|confession|questioned by (?:police|detectives)|"
                      r"\binterview with (?:police|detectives)|polygraph"),
    ("bodycam",   r"body[- ]?cam|body[- ]?worn|body camera|\bbwc\b|bodycamera"),
    ("dashcam",   r"dash[- ]?cam|dashboard camera|fleet camera|in[- ]car (?:video|camera)|patrol car video"),
    ("911",       r"\b911\b|\b9-1-1|dispatch audio|dispatch call|radio traffic|emergency call"),
    ("surveillance", r"surveillance|security (?:camera|footage|video)|cctv|doorbell|ring camera"),
    ("jail",      r"jail (?:video|footage|camera)|booking (?:video|room)|sally ?port|"
                  r"holding cell|in[- ]custody video"),
    ("aerial",    r"helicopter|air ?unit|drone footage|\bfoxtrot\b"),
    ("bystander", r"cell ?phone video|bystander video|witness video"),
    ("court",     r"sentencing|verdict|trial|court(?:room)?|testif|hearing|arraign"),
]
_FT = [(k, re.compile(p, re.I)) for k, p in FOOTAGE_TYPES]
PRIMARY_TYPES = {"interrogation", "bodycam", "dashcam", "911", "surveillance",
                 "jail", "aerial", "bystander"}

# Titles that are commentary or compilations, not a recording of one incident.
_COMPILATION = re.compile(
    r"compilation|\btop \d+|\bmost (?:viewed|shocking|insane)|best of|moments of 20|"
    r"\breacts?\b|reaction|lawyer (?:explains|reacts)|breakdown:|analysis|"
    r"\bpodcast\b|\bpart \d+ of|#shorts|\bshorts\b", re.I)
_GRAPHIC = re.compile(r"shoot|shot\b|fatal|killed|homicide|murder|death|dies|died|"
                      r"stabb|suicide|dead\b", re.I)
_LIVELY = re.compile(r"dui|dwi|drunk|pursuit|chase|resist|flee|evad|karen|entitled|"
                     r"arrest|traffic stop|fight|meltdown|tase|taser|standoff|"
                     r"barricad|breaks down|lies|caught", re.I)

# Channels that ASSEMBLE footage. Their uploads seed leads; never counted as angles.
ASSEMBLERS = {
    "code blue cam", "policeactivity", "police activity", "jcs - criminal psychology",
    "jcs criminal psychology", "explore with us", "ewu", "dr insanity", "mrbroken",
    "inspector ray", "detective williams", "real world police", "midwest safety",
    "the pd crew", "police overwatch", "law&crime network", "law & crime network", "rogue fugitive",
    "bodycam files", "police lights", "cop cams", "true crime today",
    "hidden killers with tony brueski: true crime today", "crime circus",
    "the interrogation room", "interrogation raw", "a&e", "court tv",
}
LEAD_CHANNELS = {
    # name -> channel videos URL. Read flat for WHICH incidents exist.
    "codebluecam": "https://www.youtube.com/@CodeBlueCam/videos",
    "policeactivity": "https://www.youtube.com/@PoliceActivity/videos",
    "jcs": "https://www.youtube.com/channel/UCYwVxWpjeKFWwu8TML-Te9A/videos",
    "ewu": "https://www.youtube.com/@EXPLOREWITHUS/videos",
    "drinsanity": "https://www.youtube.com/@DrInsanity/videos",
    "lawcrime": "https://www.youtube.com/channel/UCz8K1occVvDTYDfFo7N5EZw/videos",
}
LEAD_LIMIT = 60          # newest N per lead channel

_NEWS = re.compile(r"\bnews\b|^[KW][A-Z]{2,3}\b|\b(?:abc|nbc|cbs|fox|cnn|nbc|pbs|"
                   r"wral|wfaa|khou|kvue|ktvu|wsb|wtsp|wfla|wplg|local ?\d+|\d+ news|"
                   r"channel \d+|tv\b|times|post|tribune|herald|gazette|journal)", re.I)
_OFFICIAL = re.compile(r"police|sheriff|pd|police department|district attorney|"
                       r"attorney general|state patrol|highway patrol|marshals?|constable|"
                       r"department of public safety|atxn|critical incidents?", re.I)

QUERY_BANK = [
    # multi-angle bodycam
    "all angles bodycam officers released", "multiple body camera angles police released",
    "every officer bodycam released full", "police release body camera videos from officers",
    "critical incident video release body worn camera", "full unedited bodycam released",
    "bodycam footage released police department full video",
    "dashcam and bodycam released police", "police release dash cam body cam 911 call",
    "raw bodycam footage released arrest", "dui arrest bodycam full", "police chase dashcam full video released",
    "traffic stop bodycam full video released", "bodycam arrest released sheriff office",
    # interrogation
    "full interrogation video police released", "full police interview released suspect",
    "interrogation video released murder suspect", "police interrogation unedited full",
    "detectives interview suspect full video", "confession video released police",
    "interrogation footage released prosecutors", "police interview recording played in court",
    # other POVs
    "911 call released police bodycam", "surveillance video released police arrest",
    "jail video released booking", "helicopter footage police chase released",
]

US_STATES = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|"
             "Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|"
             "Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|"
             "Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|"
             "North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|"
             "South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|"
             "Wisconsin|Wyoming")
_STATE = re.compile(r"\b(%s)\b" % US_STATES)
_CITY_PD = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?) (?:police|PD|sheriff|County)\b")

# Capitalised words that are never part of a person's name in these titles.
_NOT_NAME = set("""
Police Department Officer Officers Deputy Deputies Sheriff Sheriffs Body Camera Cam Bodycam
Dashcam Dash Footage Video Videos Full Raw Unedited Released Release Releases New Watch Live
Critical Incident Interrogation Interview Interviews Confession Detective Detectives Court
Trial Sentencing Verdict Judge Jury County City State Street Avenue Road Drive Highway Man
Woman Mom Dad Teen Girl Boy Wife Husband Suspect Killer Murder Case The A An In On At Of For
And Or To From With After Before During Why How What When Who This That Chief Update Arrest
Arrested Chase Pursuit Traffic Stop Shooting Crash News Breaking Exclusive Part Day Night Year
January February March April May June July August September October November December
Monday Tuesday Wednesday Thursday Friday Saturday Sunday Office Agency Patrol Trooper Troopers
Highway Special Agent Agents Federal Fbi Dui Dwi Karen Crime True Story Documentary Episode
Official Public Safety Video Emergency Call Calls Audio Surveillance Jail Booking Cell Room
Explains Reacts Lawyer Attorney District General Channel Network Tv Show Real World Most Shocking
Caught Gets Tries Says Finds Found Goes Went Ends Ended Breaks Down Doesn Didn Can Not Will
Victim Victims Family Mother Father Son Daughter Brother Sister Girlfriend Boyfriend Kids Child
Florida Texas Georgia California Colorado Ohio Arizona Utah Illinois Wisconsin Houston Denver
Phoenix Chicago Dallas Austin Miami Orlando Tampa Atlanta Vegas Las San Antonio Los Angeles
Salt Lake Nevada North South East West New York Jersey Carolina Michigan Indiana Tennessee
""".split())


# ------------------------------------------------------------------ store
SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
  uid TEXT PRIMARY KEY,           -- platform:id
  source TEXT, url TEXT, title TEXT, channel TEXT, channel_id TEXT,
  duration REAL, views INTEGER, description TEXT,
  kind TEXT,                      -- official | news | assembler | other
  types TEXT,                     -- json list of footage types
  people TEXT, places TEXT, date TEXT, officer TEXT, incident_key TEXT,
  found_by TEXT,                  -- json list of queries/adapters that returned it
  first_seen TEXT, last_seen TEXT
);
"""


def db():
    os.makedirs(OUT, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def upsert(con, it):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    row = con.execute("SELECT found_by, first_seen FROM items WHERE uid=?", (it["uid"],)).fetchone()
    found = set(json.loads(row["found_by"])) if row else set()
    found.update(it.get("found_by") or [])
    con.execute(
        "INSERT OR REPLACE INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (it["uid"], it["source"], it["url"], it["title"], it.get("channel", ""),
         it.get("channel_id", ""), it.get("duration") or 0, it.get("views") or 0,
         it.get("description", ""), it["kind"], json.dumps(it["types"]),
         json.dumps(it["people"]), json.dumps(it["places"]), it.get("date", ""),
         it.get("officer") or "", it.get("incident_key") or "",
         json.dumps(sorted(found)), row["first_seen"] if row else now, now))


def load_items(con):
    out = []
    for r in con.execute("SELECT * FROM items"):
        d = dict(r)
        for k in ("types", "people", "places", "found_by"):
            d[k] = json.loads(d[k] or "[]")
        out.append(d)
    return out


# ------------------------------------------------------------------ classify
# Generic release words. They say footage exists, not what kind - so they
# mean bodycam only when no specific type is named ("9-1-1 Call From ...
# Officer Involved Critical Incident" is a 911 call, not a bodycam).
_GENERIC_BWC = re.compile(r"critical incident|officer[- ]involved", re.I)


def footage_types(text):
    out = [k for k, rx in _FT if rx.search(text)]
    if not out and _GENERIC_BWC.search(text):
        out = ["bodycam"]
    return out


def source_kind(channel, official_ids=()):
    c = (channel or "").strip()
    cl = c.lower()
    if cl in ASSEMBLERS or any(a in cl for a in ("code blue", "policeactivity", "jcs",
                                                  "explore with us", "insanity", "law&crime",
                                                  "law & crime", "court tv", "true crime", "overwatch")):
        return "assembler"
    if _OFFICIAL.search(c) and not _NEWS.search(c):
        return "official"
    if _NEWS.search(c):
        return "news"
    return "other"


_NAME_SEQ = re.compile(r"\b([A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?)(?:\s+([A-Z]\.?))?\s+"
                       r"([A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?)\b")


def _given_names():
    p = os.path.join(ROOT, "config", "given_names.txt")
    out = set()
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if not line.startswith("#"):
                    out.update(line.split())
    return out


GIVEN = _given_names()


def people(text):
    """Person names (First Last) from a title. Conservative: both words must be
    capitalised, neither may be a vocabulary/place word. 'Caleb Flynn' passes;
    'Houston Police' and 'Body Camera' do not."""
    out = []
    # 'SARAH BOONE bodycam' -> 'Sarah Boone bodycam': shouting titles are common
    t = re.sub(r"\b[A-Z]{2,}\b", lambda m: m.group(0).title(), text)
    t = re.sub(r"['’]s\b", "", t, flags=re.I)
    for m in _NAME_SEQ.finditer(t):
        a, b = m.group(1), m.group(3)
        if a in _NOT_NAME or b in _NOT_NAME or a not in GIVEN:
            continue
        name = "%s %s" % (a, b)
        if name not in out:
            out.append(name)
    return out


def places(text):
    out = []
    for m in _STATE.finditer(text):
        out.append(m.group(1))
    for m in _CITY_PD.finditer(text):
        c = m.group(1)
        if c not in ("The", "A") and c not in out:
            out.append(c)
    return out


_DATE_RX = [
    (re.compile(r"\b(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b"), "mdy"),
]


def find_date(text):
    for rx, kind in _DATE_RX:
        m = rx.search(text)
        if m:
            g = m.groups()
            y, mo, d = (g[0], g[1], g[2]) if kind == "ymd" else (g[2], g[0], g[1])
            return "%s-%02d-%02d" % (y, int(mo), int(d))
    return ""


def classify(it):
    text = "%s %s" % (it["title"], it.get("description", ""))
    # POV type comes from the TITLE only. A description mentioning "dashcam"
    # in passing tagged a politics clip as dashcam footage (2026-09-28).
    it.setdefault("types", footage_types(it["title"]))
    it.setdefault("kind", source_kind(it.get("channel", "")))
    it.setdefault("people", people(it["title"]))
    it.setdefault("places", places(text))
    it.setdefault("date", find_date(it["title"]))
    it["compilation"] = bool(_COMPILATION.search(it["title"]))
    return it


# ------------------------------------------------------------------ yt-dlp
def _ytdlp(target, extra=(), timeout=240):
    cmd = ["yt-dlp", target, "--flat-playlist", "--dump-single-json",
           "--no-download", "--no-warnings", "-q"] + list(extra)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    if r.returncode != 0 or not r.stdout.strip():
        return None, (r.stderr or "").strip()[-200:] or "exit %d" % r.returncode
    try:
        return json.loads(r.stdout).get("entries") or [], ""
    except ValueError as e:
        return None, str(e)


def _cached(key, fn, days=CACHE_DAYS):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, hashlib.sha1(key.encode()).hexdigest()[:16] + ".json")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < days * 86400:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)["entries"], ""
    entries, err = fn()
    if entries is not None:
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"key": key, "entries": entries}, fh)
    return entries, err


def _yt_item(e, source, found_by):
    return {"uid": "yt:%s" % e["id"], "source": source,
            "url": "https://www.youtube.com/watch?v=%s" % e["id"],
            "title": e.get("title") or "", "channel": e.get("channel") or e.get("uploader") or "",
            "channel_id": e.get("channel_id") or "", "duration": e.get("duration") or 0,
            "views": e.get("view_count") or 0, "description": e.get("description") or "",
            "found_by": [found_by]}


def yt_search(q, n=SEARCH_N):
    entries, err = _cached("search:%d:%s" % (n, q),
                           lambda: _ytdlp("ytsearch%d:%s" % (n, q)))
    if entries is None:
        return [], err
    return [_yt_item(e, "search", "q:" + q) for e in entries if e.get("id")], ""


# ------------------------------------------------------------------ adapters
def src_search(queries, verbose=True):
    items, errs = [], []
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for q, (got, err) in zip(queries, ex.map(yt_search, queries)):
            items += got
            if err:
                errs.append((q, err))
            if verbose:
                print("  search %-58s %3d%s" % (q[:58], len(got), "  ERR " + err[:60] if err else ""))
    return items, errs


def src_agency(verbose=True):
    """Official agency channels, via incidents.py's cache and grouping. Each
    per-officer video keeps its incident_key so angles group exactly."""
    import incidents as inc
    reg = inc.load_agencies(AGENCIES)
    items = []
    for key, ag in reg["agencies"].items():
        data = inc.load_cached(key)
        if not data:
            continue
        for v, base, p in inc.parse_all(key, ag, data["videos"]):
            if not p:
                continue
            it = {"uid": "yt:%s" % v["id"], "source": "agency:%s" % key,
                  "url": "https://www.youtube.com/watch?v=%s" % v["id"],
                  "title": v["title"], "channel": data.get("channel", key),
                  "duration": v.get("duration") or 0, "views": v.get("view_count") or 0,
                  "kind": "official",
                  # agencies that post angles under one shared title carry no
                  # officer; each video is still its own camera
                  "officer": p["officer"] or ("video %s" % v["id"] if ag.get("angles_share_title") else None),
                  "incident_key": inc.incident_key(key, p),
                  "date": _norm_date(p["date"]), "found_by": ["agency:%s" % key]}
            classify(it)
            if not it["types"]:
                it["types"] = ["bodycam"]
            items.append(it)
    if verbose:
        print("  agency channels: %d incident videos" % len(items))
    return items


def _norm_date(s):
    s = (s or "").strip()
    d = find_date(s)
    if d:
        return d
    m = re.match(r"([A-Z][a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})", s)
    if m:
        try:
            mo = time.strptime(m.group(1)[:3], "%b").tm_mon
            return "%s-%02d-%02d" % (m.group(3), mo, int(m.group(2)))
        except ValueError:
            pass
    return s


def denver_index(refresh=False):
    """Denver's releases page -> [{date, label, folder, url}]. Rebuilt from the
    live page (the old index file was never committed and is gone)."""
    if os.path.exists(DENVER_INDEX) and not refresh:
        with open(DENVER_INDEX, encoding="utf-8") as fh:
            return json.load(fh)["incidents"]
    req = urllib.request.Request(DENVER_PAGE, headers={"User-Agent": "Mozilla/5.0"})
    page = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    inc = []
    for m in re.finditer(r"<h2>(.*?)</h2>(.*?)(?=<h2>|$)", page, re.S):
        head = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        f = re.search(r"drive\.google\.com/drive/folders/([-\w]+)", m.group(2))
        if not f:
            continue
        dm = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*-\s*(.*)$", head)
        date = "%s-%02d-%02d" % (dm.group(3), int(dm.group(1)), int(dm.group(2))) if dm else ""
        label = (dm.group(4) if dm else head).replace("�", "-").replace("–", "-")
        inc.append({"date": date, "label": label, "folder": f.group(1),
                    "graphic": bool(_GRAPHIC.search(label)),
                    "ordinary": not _GRAPHIC.search(label)})
    with open(DENVER_INDEX, "w", encoding="utf-8") as fh:
        json.dump({"_readme": "Built by tools/footage_finder.py from %s" % DENVER_PAGE,
                   "fetched": time.strftime("%Y-%m-%d"), "incidents": inc}, fh, indent=1)
    return inc


def _mvhd_seconds(b):
    import struct
    i = b.find(b"mvhd")
    if i < 0 or len(b) < i + 36:
        return 0
    if b[i + 4] == 1:
        ts, dur = struct.unpack(">IQ", b[i + 24:i + 36])
    else:
        ts, dur = struct.unpack(">II", b[i + 16:i + 24])
    return round(dur / float(ts), 1) if ts and dur else 0


def mp4_duration(url, nbytes=65536, tail=1 << 20, timeout=30):
    """Seconds, from the mp4 'mvhd' box - range requests only, no download.
    Axon usually writes 'moov' at the front (measured on a Denver file
    2026-09-28); some Denver exports put it at the END, so the last `tail`
    bytes are read when the head has none. -> 0 if neither has it.
    Drive answers some files with an HTML 'Quota exceeded' page (a per-file
    daily download cap, seen on 121/215 Denver files 2026-09-28); those read
    as 0 and are retried on the next run."""
    def get(rng):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": rng})
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.read(), r.headers.get("Content-Range") or ""
    try:
        head, cr = get("bytes=0-%d" % (nbytes - 1))
        d = _mvhd_seconds(head)
        if d:
            return d
        total = int(cr.rsplit("/", 1)[-1]) if "/" in cr else 0
        if total > nbytes:
            body, _ = get("bytes=%d-%d" % (max(0, total - tail), total - 1))
            return _mvhd_seconds(body)
    except Exception:
        return 0
    return 0


def src_denver(verbose=True, refresh=False):
    import denver
    items = []
    idx = denver_index(refresh)

    def files(i):
        try:
            return i, _cached("denver:%s" % i["folder"],
                              lambda: ([{"id": a, "name": b} for a, b in denver.folder_files(i["folder"])], ""),
                              days=30)[0] or []
        except Exception as e:  # one dead folder must not kill the run
            return i, []
    durs_p = os.path.join(CACHE, "denver_durations.json")
    durs = {}
    if os.path.exists(durs_p):
        with open(durs_p, encoding="utf-8") as fh:
            durs = json.load(fh)
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        listing = list(ex.map(files, idx))
        need = [f["id"] for _, fs in listing for f in fs
                if not durs.get(f["id"]) and re.search(r"\.(mp4|mov|m4v)$", f["name"], re.I)]
        for fid, d in zip(need, ex.map(lambda x: mp4_duration(denver.direct_url(x)), need)):
            durs[fid] = d
    with open(durs_p, "w", encoding="utf-8") as fh:
        json.dump(durs, fh)
    if True:
        for i, fs in listing:
            key = "denver|%s|%s" % (i["date"], i["label"].lower())
            for f in fs:
                if not re.search(r"\.(mp4|mov|avi|m4v|wav|mp3|m4a)$", f["name"], re.I):
                    continue
                it = {"uid": "gd:%s" % f["id"], "source": "denver",
                      "url": "https://drive.google.com/file/d/%s/view" % f["id"],
                      "title": "%s - %s - %s" % (i["date"], i["label"], f["name"]),
                      "channel": "Denver Police Department (Drive)", "kind": "official",
                      "incident_key": key, "date": i["date"], "officer": f["name"],
                      "duration": durs.get(f["id"]) or 0,
                      "places": ["Denver", "Colorado"], "found_by": ["denver"]}
                classify(it)
                if re.search(r"\.(wav|mp3|m4a)$", f["name"], re.I) and not it["types"]:
                    it["types"] = ["911"]
                if not it["types"]:
                    it["types"] = ["bodycam"]
                items.append(it)
    if verbose:
        print("  denver: %d folders, %d recordings" % (len(idx), len(items)))
    return items


def src_leads(verbose=True):
    """Newest uploads of the assembly channels. -> (items, lead queries)."""
    items, queries = [], []
    for key, url in LEAD_CHANNELS.items():
        entries, err = _cached("chan:%s" % url,
                               lambda u=url: _ytdlp(u, ["--playlist-end", str(LEAD_LIMIT)]), days=2)
        if entries is None:
            if verbose:
                print("  leads %-14s FAIL %s" % (key, err[:80]))
            continue
        n = 0
        for e in entries:
            if not e.get("id"):
                continue
            it = _yt_item(e, "leads:%s" % key, "leads:%s" % key)
            it["kind"] = "assembler"
            classify(it)
            items.append(it)
            for p in it["people"][:1]:
                queries.append(p)
                n += 1
        if verbose:
            print("  leads %-14s %3d videos, %2d named people" % (key, len(entries), n))
    return items, sorted(set(queries))


# ------------------------------------------------------------------ cluster
def _identity(it):
    """-> set of identity tokens that can join two items into one case."""
    ids = set()
    if it.get("incident_key"):
        # An agency's own title is authoritative; officer and street names in
        # it must never chain this incident to a different one.
        return {"key:" + it["incident_key"]}
    for p in it.get("people") or []:
        ids.add("person:" + p.lower())
    return ids


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def cluster(items):
    """Each item joins exactly ONE case - no chaining.

    Union-find over every name in a title welded unrelated cases together:
    one "Murdaugh 911 call ... like Gabby Petito" title bridged two cases, and
    a few such bridges made one 367-upload blob (measured 2026-09-28, the #1
    'Gabby Petito' case held Murdaugh, Tiger Woods and Tyler Robinson videos).
    So an agency item goes to its incident_key, and any other item goes to the
    single person it names who is referenced most across the whole store -
    the case it is most likely ABOUT."""
    freq = defaultdict(int)
    for it in items:
        for t in _identity(it):
            freq[t] += 1
    groups = defaultdict(list)
    for it in items:
        ids = _identity(it)
        if not ids:
            groups["solo:" + it["uid"]].append(it)
            continue
        order = {"person:" + p.lower(): n for n, p in enumerate(it.get("people") or [])}
        best = max(ids, key=lambda t: (freq[t], -order.get(t, 0)))
        groups[best].append(it)
    return list(groups.values())


def dedupe(members):
    """Collapse republications. Two items are the same recording when their
    durations agree within DUP_TOL_S and they share a footage type (or neither
    has one). Keeps official > news > other > assembler, then longest."""
    rank = {"official": 0, "news": 1, "other": 2, "assembler": 3}
    ms = sorted(members, key=lambda m: (rank.get(m["kind"], 9), -(m.get("duration") or 0)))
    kept = []
    for m in ms:
        d = m.get("duration") or 0
        dup = None
        for k in kept:
            kd = k.get("duration") or 0
            if d and kd and abs(d - kd) <= DUP_TOL_S and (
                    set(m["types"]) & set(k["types"]) or not (m["types"] or k["types"])):
                # two officers' cameras on one agency incident are never dupes
                if m.get("officer") and k.get("officer") and m["officer"] != k["officer"]:
                    continue
                dup = k
                break
        if dup:
            dup.setdefault("copies", []).append(m["url"])
        else:
            kept.append(dict(m, copies=[]))
    return kept


def _per_type(cands):
    """Search-found uploads cannot prove they are different cameras: twelve
    channels re-cutting one interrogation have twelve different lengths.
    Measured 2026-09-28 on 'Ryan Waller' - 12 'angles', all the same tape.
    So each POV TYPE counts once, represented by the best source, and the rest
    ride along as copies. Only files an agency itself labels (incident_key)
    count one angle per file. Proving two uploads are different cameras needs
    their audio (tools/bwc_sync.py), not their titles."""
    rank = {"official": 0, "news": 1, "other": 2, "assembler": 3}
    # One upload is one recording: a title that lists "interrogation, bodycam
    # and 911" is still ONE video and fills ONE POV slot. Uploads naming the
    # fewest types are placed first, each into a type not yet covered.
    by_type = defaultdict(list)
    for m in sorted(cands, key=lambda m: len([t for t in m["types"] if t in PRIMARY_TYPES])):
        ts = [t for t in m["types"] if t in PRIMARY_TYPES]
        if not ts:
            continue
        t = next((t for t in ts if t not in by_type), ts[0])
        by_type[t].append(m)
    out = []
    for t, ms in by_type.items():
        ms.sort(key=lambda m: (rank.get(m["kind"], 9), -(m.get("duration") or 0)))
        rep = dict(ms[0])
        rep["types"] = [t] + [x for x in rep["types"] if x != t]
        rep["copies"] = list(rep.get("copies") or []) + [m["url"] for m in ms[1:]]
        rep["uploads"] = len(ms)
        out.append(rep)
    return out


def build_case(members):
    kept = [m for m in dedupe(members)]
    usable = [m for m in kept if m["kind"] != "assembler" and not m.get("compilation")
              and set(m["types"]) & PRIMARY_TYPES]
    keyed = [m for m in usable if m.get("incident_key")]
    # Same rule as tools/incidents.py: an agency video with no officer is the
    # agency's COMBINED edit (a briefing), not a camera. It is the case's one
    # angle only when no per-camera video exists.
    agency = [m for m in keyed if m.get("officer")] or keyed[:1]
    angles = agency + _per_type([m for m in usable if not m.get("incident_key")])
    ids = {id(m) for m in usable}
    other = [m for m in kept if id(m) not in ids]
    ppl = defaultdict(int)
    plc = defaultdict(int)
    for m in members:
        for p in m.get("people") or []:
            ppl[p] += 1
        for p in m.get("places") or []:
            plc[p] += 1
    types = defaultdict(int)
    for a in angles:
        # the slot a recording fills is its FIRST primary type; the other
        # words in its title describe the same one video
        t = next((t for t in a["types"] if t in PRIMARY_TYPES), None)
        if t:
            types[t] += 1
    assembled = [m for m in members if m["kind"] == "assembler"]
    blob = " ".join(m["title"] for m in members)
    c = {
        "name": _case_name(members, ppl),
        "people": [p for p, _ in sorted(ppl.items(), key=lambda x: -x[1])][:4],
        "places": [p for p, _ in sorted(plc.items(), key=lambda x: -x[1])][:3],
        "date": next((m["date"] for m in members if m.get("date")), ""),
        "angles": sorted(angles, key=lambda a: (a["types"][0] if a["types"] else "", -(a["duration"] or 0))),
        "context": other,
        "types": dict(types),
        "n_angles": len(angles),
        "official": sum(1 for a in angles if a["kind"] == "official"),
        "minutes": round(sum(a["duration"] or 0 for a in angles) / 60.0, 1),
        "uploads": sum(a.get("uploads") or 1 for a in angles),
        "verified_cameras": bool(agency),
        "assembled_views": max([m["views"] or 0 for m in assembled] or [0]),
        "assembled_by": sorted({m["channel"] for m in assembled}),
        "graphic": bool(_GRAPHIC.search(blob)),
        "lively": bool(_LIVELY.search(blob)),
        "keys": sorted({m["incident_key"] for m in members if m.get("incident_key")}),
    }
    score_case(c)
    return c


def _case_name(members, ppl):
    keyed = [m for m in members if m.get("incident_key")]
    if keyed:
        k = keyed[0]["incident_key"].split("|")
        return "%s - %s (%s)" % (k[1], k[2].title(), k[0].upper())
    if ppl:
        return max(ppl.items(), key=lambda x: x[1])[0]
    return members[0]["title"][:70]


def score_case(c):
    """Components printed with the score, so a bad rank is diagnosable.
    The product is EVERY point of view, so distinct angles and distinct
    footage TYPES dominate; interrogation is the second pillar of the format."""
    parts = {}
    parts["angles"] = min(c["n_angles"], 10) * 6.0
    parts["pov_types"] = 8.0 * len(c["types"])
    parts["interrogation"] = 12.0 if "interrogation" in c["types"] else 0.0
    parts["runtime"] = 10.0 if c["minutes"] >= 20 else (5.0 if c["minutes"] >= 8 else 0.0)
    parts["official"] = 6.0 if c["official"] else 0.0
    v = c["assembled_views"]
    parts["saturation"] = -12.0 if v > 2_000_000 else (-6.0 if v > 300_000 else 0.0)
    parts["lively"] = 5.0 if c["lively"] else 0.0
    parts["graphic"] = -4.0 if c["graphic"] else 0.0
    c["score_parts"] = parts
    c["score"] = round(sum(parts.values()), 1)
    return c["score"]


# ------------------------------------------------------------------ expand
def expansion_queries(case):
    """Targeted searches that go and get the POVs a case is missing."""
    qs = []
    who = case["people"][:2]
    where = case["places"][0] if case["places"] else ""
    have = set(case["types"])
    for p in who:
        for t, words in (("bodycam", "bodycam"), ("interrogation", "interrogation"),
                         ("dashcam", "dashcam"), ("911", "911 call"),
                         ("surveillance", "surveillance video"), ("jail", "jail video")):
            if t not in have or t == "bodycam":
                qs.append("%s %s" % (p, words))
    if not who and case["keys"] and where:
        qs.append("%s police %s bodycam" % (where, case["date"]))
    return qs


# ------------------------------------------------------------------ verify
VERIFY_MODEL = "claude-sonnet-5"
VERIFY_PER_TYPE = 6       # candidates shown to the model per POV slot
VERIFY_SYSTEM = """You audit search results for a true-crime editor who cuts every
point of view of ONE police incident together: each officer's bodycam, dashcam,
the police interrogation/interview, the 911 call, surveillance, jail video.

You get one case and candidate YouTube uploads grouped by the POV type a keyword
guessed. For each type pick the single best upload that IS primary recorded
footage of that type from THIS case (raw or lightly edited release, news upload
of the release, agency upload). Reject: commentary, podcasts, reaction/lawyer
breakdowns, documentaries/recaps, courtroom coverage, other cases, and uses of
the word in another sense ("enhanced interrogation", a politics story).
"interrogation" means law enforcement (police, detectives, FBI agents,
investigators) questioning a suspect or witness on record. A media interview,
podcast, deposition or documentary sit-down is NOT an interrogation.
Prefer the official agency or the longest clean news upload. If none qualifies,
return null for that type. Do not invent ids. Descriptions are search
snippets; use them to tell raw footage from recaps. AUDIO EVIDENCE lines are
measurements, not guesses: prefer them over titles. Also say in one line what the
incident is, and whether multiple distinct officer bodycams appear to exist
(only if titles say so, e.g. "second officer", "multiple angles").

Reply with JSON only:
{"incident": str, "state": str|null,
 "picks": {"<type>": {"id": str, "why": str} | null, ...},
 "multi_bodycam_evidence": str|null}"""


def _claude_json(system, prompt, model=VERIFY_MODEL, timeout=240):
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(system)
        sp = fh.name
    neutral = os.path.join(OUT, "_neutral")
    os.makedirs(neutral, exist_ok=True)
    try:
        r = subprocess.run(["claude", "-p", "--output-format", "json", "--model", model,
                            "--system-prompt-file", sp, "--setting-sources", "",
                            "--tools", "", "--strict-mcp-config", "--no-session-persistence"],
                           input=prompt, cwd=neutral, capture_output=True, text=True,
                           encoding="utf-8", timeout=timeout)
    finally:
        os.unlink(sp)
    if r.returncode != 0:
        raise RuntimeError("claude exited %d: %s" % (r.returncode, (r.stderr or "")[:200]))
    env = json.loads(r.stdout)
    txt = env.get("result") or ""
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        raise RuntimeError("no JSON in reply: %r" % txt[:200])
    return json.loads(m.group(0))


def _audio_evidence(name, shown):
    """Lines stating what tools/pov_audio.py PROVED about the shown uploads."""
    p = os.path.join(OUT, "audio", re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:60] + ".json")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as fh:
        a = json.load(fh)
    idof = {}
    for u in a["uploads"]:
        m = re.search(r"v=([-\w]{11})", u["url"])
        if m and m.group(1) in shown:
            idof[a["uploads"].index(u)] = m.group(1)
    out = []
    for e in a["edges"]:
        if e["a"] in idof and e["b"] in idof and e["rel"] != "none":
            out.append("- id=%s and id=%s: %s (r=%.2f)" % (
                idof[e["a"]], idof[e["b"]],
                "SAME recording (re-upload)" if e["rel"] == "same"
                else "share part of their audio (a second camera of the same moment, OR the same audio re-captured under commentary/court playback - not proof of a new angle)", e["r"]))
    return out


def verify_prompt(case, members):
    by_type = defaultdict(list)
    for m in members:
        if m["kind"] == "assembler" or m.get("compilation"):
            continue
        for t in m["types"]:
            if t in PRIMARY_TYPES:
                by_type[t].append(m)
    rank = {"official": 0, "news": 1, "other": 2}
    lines = ["CASE: %s  (places: %s)" % (case["name"], ", ".join(case["places"]) or "?")]
    shown = {}
    for t, ms in sorted(by_type.items()):
        ms.sort(key=lambda m: (rank.get(m["kind"], 9), -(m.get("duration") or 0)))
        lines.append("\n[%s]" % t)
        for m in ms[:VERIFY_PER_TYPE]:
            vid = m["uid"].split(":", 1)[1]
            shown[vid] = m
            desc = re.sub(r"\s+", " ", m.get("description") or "")[:200]
            lines.append("- id=%s | %s | channel: %s (%s) | %s | %s views%s" % (
                vid, m["title"][:140], m["channel"][:40], m["kind"], _fmt_dur(m["duration"]),
                "{:,}".format(m.get("views") or 0), (" | desc: " + desc) if desc else ""))
    audio = _audio_evidence(case["name"], shown)
    if audio:
        lines.append("\nAUDIO EVIDENCE (measured by cross-correlating the uploads' soundtracks):")
        lines += audio
    return "\n".join(lines), shown


def verify_cases(con, top=15, verbose=True):
    """AI pass over the top NAMED cases. Agency/Denver cases skip it: their
    files are labelled by the department itself."""
    items = load_items(con)
    cases = rank(items)
    groups = {id(c): None for c in cases}
    by_name = defaultdict(list)
    for g in cluster(items):
        by_name[build_case(g)["name"]].append(g)
    vpath = os.path.join(OUT, "verified.json")
    done = {}
    if os.path.exists(vpath):
        with open(vpath, encoding="utf-8") as fh:
            done = json.load(fh)
    todo = [c for c in cases if not c["keys"] and c["people"]][:top]
    for c in todo:
        g = by_name[c["name"]][0]
        prompt, shown = verify_prompt(c, g)
        # the instructions are part of the question: change them, re-ask
        sig = hashlib.sha1((VERIFY_SYSTEM + VERIFY_MODEL + prompt).encode()).hexdigest()[:12]
        if done.get(c["name"], {}).get("sig") == sig:
            continue
        try:
            v = _claude_json(VERIFY_SYSTEM, prompt)
        except Exception as e:
            print("  verify %-24s FAIL %s" % (c["name"][:24], str(e)[:80]))
            continue
        picks = {}
        for t, p in (v.get("picks") or {}).items():
            if p and p.get("id") in shown:        # never trust an id we did not show
                m = shown[p["id"]]
                picks[t] = {"url": m["url"], "title": m["title"], "channel": m["channel"],
                            "duration": m["duration"], "views": m["views"], "kind": m["kind"],
                            "why": p.get("why", "")}
        picked = {p_["url"] for p_ in picks.values()}
        extra = []
        for x in v.get("extra_bodycams") or []:
            m = shown.get((x or {}).get("id"))
            if m and m["url"] not in picked:
                extra.append({"url": m["url"], "title": m["title"], "channel": m["channel"],
                              "duration": m["duration"], "views": m["views"], "kind": m["kind"],
                              "why": x.get("why", "")})
        done[c["name"]] = {"sig": sig, "incident": v.get("incident"), "state": v.get("state"),
                           "picks": picks, "extra_bodycams": extra,
                           "multi_bodycam_evidence": v.get("multi_bodycam_evidence"),
                           "checked": time.strftime("%Y-%m-%d %H:%M")}
        if verbose:
            print("  verify %-24s %d/%d POVs confirmed: %s" % (
                c["name"][:24], len(picks), len(c["types"]), ", ".join(sorted(picks))))
        with open(vpath, "w", encoding="utf-8") as fh:
            json.dump(done, fh, indent=1)
    return done


# ------------------------------------------------------------------ run
def collect(expand=True, top_expand=25, verbose=True, extra_queries=()):
    con = db()
    print("COLLECT")
    items = []
    items += src_agency(verbose)
    try:
        items += src_denver(verbose)
    except Exception as e:
        print("  denver FAIL %s" % e)
    lead_items, lead_q = src_leads(verbose)
    items += lead_items
    got, errs = src_search(list(QUERY_BANK) + list(extra_queries), verbose)
    items += got
    lead_searches = []
    for p in lead_q:
        lead_searches += ["%s bodycam" % p, "%s interrogation" % p]
    got, e2 = src_search(lead_searches, verbose=False)
    items += got
    errs += e2
    print("  lead follow-ups: %d searches, %d results" % (len(lead_searches), len(got)))
    for it in items:
        classify(it)
        upsert(con, it)
    con.commit()

    if expand:
        cases = rank(load_items(con))
        # Two lanes: the best cases overall (mostly agency multi-angle, which
        # carry no names) and the best NAMED cases, which is where the
        # interrogation-plus-bodycam builds come from.
        named = [c for c in cases if c["people"] and not c["keys"]]
        qs = []
        for c in cases[:top_expand] + named[:top_expand]:
            qs += expansion_queries(c)
        qs = sorted(set(qs))
        print("EXPAND  %d targeted searches (top %d overall + top %d named)" % (len(qs), top_expand, top_expand))
        got, e3 = src_search(qs, verbose=False)
        errs += e3
        for it in got:
            classify(it)
            upsert(con, it)
        con.commit()
    if errs:
        print("  %d searches failed, e.g. %s" % (len(errs), errs[0]))
    return con


def rank(items):
    # Re-derive from the title every time, so a vocabulary fix applies to
    # everything already in the store without a re-collect.
    for it in items:
        if not it.get("incident_key"):
            it["types"] = footage_types(it["title"]) or []
        it["people"] = people(it["title"])
        it["places"] = places("%s %s" % (it["title"], it.get("description") or ""))
        it["compilation"] = bool(_COMPILATION.search(it["title"]))
    cases = [build_case(g) for g in cluster(items)]
    cases = [c for c in cases if c["n_angles"] >= 1]
    cases.sort(key=lambda c: -c["score"])
    return cases


def _trim(a):
    return {k: a.get(k) for k in ("url", "title", "channel", "kind", "types", "duration",
                                  "views", "officer", "copies", "uploads")}


def _audio_same_urls(name):
    p = os.path.join(OUT, "audio", re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:60] + ".json")
    if not os.path.exists(p):
        return set()
    with open(p, encoding="utf-8") as fh:
        a = json.load(fh)
    u = [x["url"] for x in a["uploads"]]
    return {frozenset((u[e["a"]], u[e["b"]])) for e in a["edges"] if e["rel"] == "same"}


def apply_verified(cases):
    """Overlay the AI verdicts: a verified case keeps ONLY the confirmed POVs."""
    vpath = os.path.join(OUT, "verified.json")
    if not os.path.exists(vpath):
        return cases
    with open(vpath, encoding="utf-8") as fh:
        ver = json.load(fh)
    for c in cases:
        v = ver.get(c["name"])
        if not v or c["keys"]:
            continue
        c["verified"] = {"incident": v.get("incident"), "state": v.get("state"),
                         "multi_bodycam_evidence": v.get("multi_bodycam_evidence")}
        c["rejected"] = sorted(set(c["types"]) - set(v["picks"]))
        c["angles"] = [dict(p, types=[t], copies=[], why=p.get("why")) for t, p in sorted(v["picks"].items())]
        # extra bodycams only count when the audio did not prove them re-uploads
        same = _audio_same_urls(c["name"])
        for x in v.get("extra_bodycams") or []:
            if not any(frozenset((x["url"], a["url"])) in same for a in c["angles"]):
                c["angles"].append(dict(x, types=["bodycam"], copies=[], why=x.get("why")))
        c["types"] = dict(defaultdict(int, {}))
        for a in c["angles"]:
            c["types"][a["types"][0]] = c["types"].get(a["types"][0], 0) + 1
        c["n_angles"] = len(c["angles"])
        c["minutes"] = round(sum(a["duration"] or 0 for a in c["angles"]) / 60.0, 1)
        c["official"] = sum(1 for a in c["angles"] if a["kind"] == "official")
        score_case(c)
    # a case the AI check found NO real footage for (a TV host's name, a
    # commentator) is not a case at all
    cases = [c for c in cases if c["n_angles"] > 0]
    cases.sort(key=lambda c: -c["score"])
    return cases


def report(con, limit=60):
    cases = apply_verified(rank(load_items(con)))
    os.makedirs(OUT, exist_ok=True)
    js = [{k: v for k, v in c.items() if k not in ("angles", "context")} |
          {"angles": [_trim(a) for a in c["angles"]],
           "context": [_trim(a) for a in c["context"][:10]]} for c in cases]
    with open(os.path.join(OUT, "cases.json"), "w", encoding="utf-8") as fh:
        json.dump(js, fh, indent=1)
    write_html(cases[:limit], os.path.join(OUT, "REPORT.html"), n_items=len(load_items(con)))
    print()
    print("%5s %3s %-28s %6s %9s  %s" % ("SCORE", "ANG", "POV TYPES", "MIN", "SATURATED", "CASE"))
    print("-" * 110)
    for c in cases[:limit]:
        print("%5.1f %3d %-28s %6.1f %9s  %s" % (
            c["score"], c["n_angles"], ",".join("%s%d" % (t[:5], n) for t, n in sorted(c["types"].items()))[:28],
            c["minutes"], "{:,}".format(c["assembled_views"]) if c["assembled_views"] else "-",
            c["name"][:50]))
    multi = [c for c in cases if c["n_angles"] >= 3]
    both = [c for c in cases if "interrogation" in c["types"] and
            (set(c["types"]) - {"interrogation"})]
    print("-" * 110)
    print("%d cases; %d with >=3 distinct angles; %d with interrogation AND another POV" %
          (len(cases), len(multi), len(both)))
    print("wrote data/finder/cases.json and data/finder/REPORT.html")
    return cases


def _fmt_dur(s):
    if not s:
        return "?"
    s = int(s)
    return "%d:%02d" % (s // 60, s % 60) if s < 3600 else "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def _audio_summary(name):
    p = os.path.join(OUT, "audio", re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:60] + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        a = json.load(fh)
    return {"recordings": len(a["recordings"]), "scene": len(a.get("shared_links") or []),
            "complete": a.get("complete", False), "uploads": len(a["uploads"]),
            "analysed": sum(1 for u in a["uploads"] if u.get("analysed"))}


def write_html(cases, path, n_items=0):
    e = html.escape
    rows = []
    for i, c in enumerate(cases, 1):
        chips = "".join('<span class="chip t-%s">%s ×%d</span>' % (t, t, n)
                        for t, n in sorted(c["types"].items(), key=lambda x: -x[1]))
        flags = ""
        au = _audio_summary(c["name"])
        if au:
            flags += '<span class="flag %s">audio: %d distinct recording%s%s%s</span>' % (
                "f" if au["complete"] else "s", au["recordings"], "" if au["recordings"] == 1 else "s",
                (", %d shared-audio lead%s" % (au["scene"], "" if au["scene"] == 1 else "s")) if au["scene"] else "",
                "" if au["complete"] else " (partial: %d/%d analysed)" % (au["analysed"], au["uploads"]))
        if c.get("verified"):
            flags += '<span class="flag f">AI-verified POVs</span>'
            if c.get("rejected"):
                flags += '<span class="flag g">rejected: %s</span>' % e(", ".join(c["rejected"]))
        if c["graphic"]:
            flags += '<span class="flag g">graphic</span>'
        if c["assembled_views"]:
            flags += '<span class="flag s">already done: %s views (%s)</span>' % (
                "{:,}".format(c["assembled_views"]), e(", ".join(c["assembled_by"][:2])))
        else:
            flags += '<span class="flag f">not assembled by the big channels</span>'
        angles = "".join(
            '<tr><td>%s</td><td><a href="%s" target="_blank" rel="noopener">%s</a>%s</td>'
            '<td>%s</td><td class="k-%s">%s</td><td class="n">%s</td><td class="n">%s</td></tr>' % (
                e(",".join(a["types"])), e(a["url"]), e(a["title"][:110]),
                (' <span class="dup">+%d copies</span>' % len(a["copies"])) if a.get("copies") else "",
                e(a["channel"][:40]), a["kind"], a["kind"], _fmt_dur(a["duration"]),
                "{:,}".format(a["views"] or 0))
            for a in c["angles"])
        parts = " · ".join("%s %+g" % (k, v) for k, v in c["score_parts"].items() if v)
        rows.append("""
<section class="case"><header><span class="rank">#%d</span><h2>%s</h2>
<span class="score" title="%s">%.0f</span></header>
%s<p class="meta">%s%s · %d angles · %.0f min of primary footage · %d official</p>
<div class="chips">%s %s</div>
<details%s><summary>Angles (%d)</summary><table><thead><tr><th>POV</th><th>Recording</th>
<th>Source</th><th>Kind</th><th>Len</th><th>Views</th></tr></thead><tbody>%s</tbody></table></details>
<p class="parts">%s</p></section>""" % (
            i, e(c["name"]), e(parts), c["score"],
            ('<p class="inc">%s</p>' % e(c["verified"]["incident"] or "")) if c.get("verified") else "",
            e(", ".join(c["places"])) + (" · " if c["places"] else ""), e(c["date"] or "date unknown"),
            c["n_angles"], c["minutes"], c["official"], chips, flags,
            " open" if i <= 5 else "", c["n_angles"], angles, e(parts)))
    doc = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Footage Finder</title>
<style>
:root{--bg:#0f1115;--card:#171a21;--ink:#e8eaf0;--mute:#9aa3b2;--line:#262b36;--acc:#5aa9ff;
--ok:#3ecf8e;--warn:#f5a524;--bad:#ff5d5d}
@media (prefers-color-scheme: light){:root:not([data-theme="dark"]){--bg:#f6f7f9;--card:#fff;--ink:#14171f;
--mute:#5b6473;--line:#e3e6ec;--acc:#1f6feb;--ok:#138a5b;--warn:#a86400;--bad:#c62828}}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px}
h1{font-size:22px;margin:0 0 4px}.sub{color:var(--mute);margin:0 0 20px}
.case{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:0 0 12px}
.case header{display:flex;align-items:center;gap:10px}.case h2{font-size:17px;margin:0;flex:1}
.rank{color:var(--mute);font-variant-numeric:tabular-nums}
.score{font-weight:700;font-size:18px;color:var(--acc);cursor:help}
.meta{color:var(--mute);margin:4px 0 8px}.inc{margin:6px 0 0}
.chip,.flag{display:inline-block;font-size:12px;padding:2px 8px;border-radius:99px;margin:0 4px 4px 0;
border:1px solid var(--line)}
.t-interrogation{border-color:#b07cff;color:#b07cff}.t-bodycam{border-color:var(--acc);color:var(--acc)}
.t-dashcam{border-color:var(--ok);color:var(--ok)}.t-911{border-color:var(--warn);color:var(--warn)}
.flag.g{color:var(--bad);border-color:var(--bad)}.flag.s{color:var(--warn);border-color:var(--warn)}
.flag.f{color:var(--ok);border-color:var(--ok)}
details{margin-top:6px}summary{cursor:pointer;color:var(--acc)}
.tw{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}
th,td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--line);vertical-align:top}
td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
a{color:var(--ink)}a:hover{color:var(--acc)}.dup{color:var(--mute);font-size:12px}
.k-official{color:var(--ok)}.k-news{color:var(--mute)}.parts{color:var(--mute);font-size:12px;margin:6px 0 0}
@media (max-width:640px){table{display:block;overflow-x:auto}}
</style></head><body><main>
<h1>Footage Finder</h1>
<p class="sub">@@N@@ cases ranked from @@ITEMS@@ public recordings · generated @@WHEN@@ · angle = distinct
recording (re-uploads collapsed) · hover a score for its components</p>
@@ROWS@@
</main></body></html>"""
    doc = (doc.replace("@@N@@", str(len(cases))).replace("@@ITEMS@@", "{:,}".format(n_items))
           .replace("@@WHEN@@", time.strftime("%Y-%m-%d %H:%M")).replace("@@ROWS@@", "".join(rows)))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)


# ------------------------------------------------------------------ selftest
def selftest():
    fails = []

    def t(cond, what):
        if not cond:
            fails.append(what)
        print("  %-4s %s" % ("ok" if cond else "FAIL", what))

    print("footage types")
    t(footage_types("Caleb Flynn Police Interrogation") == ["interrogation"], "interrogation detected")
    t("bodycam" in footage_types("HPD Critical Incident - 2026-08-08 at 8820 Westheimer - Leon"),
      "agency critical incident = bodycam")
    t(set(footage_types("Police release dash cam, body cam and 911 call")) >= {"dashcam", "bodycam", "911"},
      "one title can carry three POV types")
    t(footage_types("Chief's Monthly Community Update") == [], "KNOWN-BAD: no type on a non-footage title")
    t(footage_types("SLCPD Releases 9-1-1 Call From October 29, 2025")[:1] == ["911"], "'9-1-1' spelling is a 911 call")
    t(footage_types("9-1-1Call From August 14, 2022 Officer Involved Critical Incident") == ["911"],
      "KNOWN-BAD: generic 'Officer Involved' does not turn a 911 call into bodycam")

    print("people")
    t(people("Caleb Flynn Police Interrogation") == ["Caleb Flynn"], "name before vocabulary")
    t(people("VIDEO: Police Interrogation of Richard Allen (October 26, 2022)") == ["Richard Allen"],
      "name after 'of'")
    t(people("Houston Police Body Camera Released") == [], "KNOWN-BAD: 'Houston Police' is not a person")
    t(people("Taylor Parker's full interrogation") == ["Taylor Parker"], "possessive stripped")

    print("source kind")
    t(source_kind("Phoenix Police Department") == "official", "PD channel official")
    t(source_kind("KHOU 11") == "news", "callsign news")
    t(source_kind("Code Blue Cam") == "assembler", "assembler")
    t(source_kind("Fox 4 News Police Coverage") == "news", "KNOWN-BAD: news about police is not official")
    t(source_kind("DaFoe11 City of win") != "official", "KNOWN-BAD: 'City of' alone is not an agency")

    print("cluster + dedupe")
    a = classify({"uid": "yt:1", "source": "s", "url": "u1", "title": "Caleb Flynn Police Interrogation",
                  "channel": "WSB-TV", "duration": 3685, "views": 10})
    b = classify({"uid": "yt:2", "source": "s", "url": "u2", "title": "Caleb Flynn full interrogation video",
                  "channel": "Some Uploader", "duration": 3686, "views": 5})
    c = classify({"uid": "yt:3", "source": "s", "url": "u3", "title": "Caleb Flynn bodycam arrest",
                  "channel": "Local 10 News", "duration": 612, "views": 5})
    d = classify({"uid": "yt:4", "source": "s", "url": "u4", "title": "Richard Allen interrogation",
                  "channel": "KHOU 11", "duration": 900, "views": 5})
    groups = cluster([a, b, c, d])
    t(len(groups) == 2, "two people -> two cases")
    cf_ = [g for g in groups if any(x["uid"] == "yt:1" for x in g)][0]
    case = build_case(cf_)
    t(case["n_angles"] == 2, "re-upload of the interrogation collapsed: 2 angles, not 3")
    t(set(case["types"]) == {"interrogation", "bodycam"}, "case carries both POV types")
    h1 = {"uid": "yt:h1", "source": "agency", "url": "h1", "title": "HPD CI - x - Leon", "channel": "HPD",
          "duration": 415, "kind": "official", "types": ["bodycam"], "officer": "Leon",
          "incident_key": "hpd|2026-08-08|8820 westheimer", "people": [], "places": []}
    h2 = dict(h1, uid="yt:h2", url="h2", officer="Luu", duration=416)
    t(len(dedupe([h1, h2])) == 2, "KNOWN-BAD: two officers with near-equal length are NOT dupes")
    t(len(cluster([h1, h2])) == 1, "same incident_key -> one case")

    rw = [classify({"uid": "yt:w%d" % i, "source": "s", "url": "w%d" % i,
                    "title": "Ryan Waller interrogation", "channel": "Uploader %d" % i,
                    "duration": d, "views": 1}) for i, d in enumerate((4231, 3403, 648))]
    t(build_case(rw)["n_angles"] == 1,
      "KNOWN-BAD: three re-edits of one interrogation (different lengths) are ONE angle")

    one = classify({"uid": "yt:o1", "source": "s", "url": "o1",
                    "title": "SARAH BOONE interrogation, bodycam and 911 call", "channel": "X",
                    "duration": 900, "views": 1})
    t(one["people"] == ["Sarah Boone"], "ALL-CAPS name recognised")
    t(build_case([one])["n_angles"] == 1, "KNOWN-BAD: one upload listing 3 POV types is ONE angle")

    x1 = classify({"uid": "yt:x1", "source": "s", "url": "x1", "title": "Gabby Petito bodycam",
                   "channel": "A", "duration": 100, "views": 1})
    x1b = dict(x1, uid="yt:x1b", url="x1b", title="Gabby Petito dashcam", types=["dashcam"])
    x2 = classify({"uid": "yt:x2", "source": "s", "url": "x2",
                   "title": "Alex Murdaugh 911 call like Gabby Petito", "channel": "B",
                   "duration": 200, "views": 1})
    x3 = classify({"uid": "yt:x3", "source": "s", "url": "x3", "title": "Alex Murdaugh interrogation",
                   "channel": "C", "duration": 300, "views": 1})
    gs = cluster([x1, x1b, x2, x3])
    t(not any({"yt:x1", "yt:x3"} <= {m["uid"] for m in g} for g in gs),
      "KNOWN-BAD: a title naming two people does NOT chain their cases together")

    cam = dict(h1, uid="yt:c1", url="c1", officer="Officer 1", duration=900)
    brief = dict(h1, uid="yt:c2", url="c2", officer=None, title="Derby Dam OIS CICB", duration=2400)
    t(build_case([cam, brief])["n_angles"] == 1,
      "KNOWN-BAD: an agency briefing beside a per-officer camera is NOT a second angle")
    t(build_case([brief])["n_angles"] == 1, "a briefing alone is its incident's one angle")

    print("scoring")
    t(case["score_parts"]["interrogation"] > 0, "interrogation scores")
    big = dict(case, assembled_views=5_000_000)
    score_case(big)
    t(big["score"] < case["score"], "a case already assembled at 5M views ranks lower")

    print()
    if fails:
        print("SELFTEST FAILED: %d" % len(fails))
        return 1
    print("FOOTAGE_FINDER_SELFTEST_OK")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--no-expand", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--case", help="build one named case: searches every POV for it")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--verify", type=int, metavar="N",
                    help="AI-check the top N named cases (claude CLI), then report")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.case:
        con = db()
        c0 = {"people": [a.case], "places": [], "types": {}, "keys": [], "date": ""}
        qs = expansion_queries(c0) + ["%s full video" % a.case, "%s police video released" % a.case]
        got, _ = src_search(qs)
        for it in got:
            classify(it)
            upsert(con, it)
        con.commit()
        cases = [c for c in rank(load_items(con)) if a.case.lower() in [p.lower() for p in c["people"]]]
        write_html(cases, os.path.join(OUT, "CASE.html"), n_items=len(got))
        for c in cases[:1]:
            print("\n%s - %d angles, %s" % (c["name"], c["n_angles"], c["types"]))
            for x in c["angles"]:
                print("  %-14s %8s  %-28s %s" % (",".join(x["types"])[:14], _fmt_dur(x["duration"]),
                                               x["channel"][:28], x["url"]))
        return 0
    if a.run:
        con = collect(expand=not a.no_expand)
        report(con, a.limit)
        return 0
    if a.verify:
        verify_cases(db(), top=a.verify)
        report(db(), a.limit)
        return 0
    if a.report:
        report(db(), a.limit)
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
