"""Body-cam records requests worth sending: closed cases with a wild arrest behind them.

Nathan, 2026-10-12: "start only requesting juicy body cams you know for sure they
have no reason to deny" and "score every case that pleads or gets convicted and
show me the top 3 with draft requests".

WHY ONLY CLOSED CASES
---------------------
Two 2026 requests were denied under Gov't Code 552.108(a)(1) because the
criminal case was still pending: the Soto murders, and the Zamarripa fatal
pursuit (Bexar R025850-032926, upheld by AG ruling OR2026-025375 on
2026-06-16). A case that ends in a guilty plea or a conviction has no pending
prosecution, so (a)(1) is gone. A case that ends any other way (dismissed,
acquitted) lets them withhold under (a)(2), so those are skipped too.

The other grounds an agency can still use, and which cases are therefore
skipped outright:
  - a death on scene (552.1085 sensitive crime-scene images),
  - a child or sex-crime victim (552.101 privacy),
  - an arrest inside someone's home (Occ. Code 1701.661: private-space
    recordings need the subject's written consent),
  - a jury conviction younger than a year (an appeal can still be pending).

Occ. Code 1701.661 also requires that the request give the date, approximate
time, location and a person involved. The jail record gives the date and the
name; time and location come from the arrest report, which the draft asks for
in the same request.

JUICINESS
---------
The court summary already says what happened. The score counts chaos at the
arrest (resisting, running, fighting officers, a chase, DWI field tests,
naked, a public place), adds the case's banger score, and stops there. It is a
ranking for Nathan to choose from, not a verdict; sending is his call.

READ-ONLY except for the out folder: nothing is sent from here.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# ------------------------------------------------------------------ rules

# Skip outright: the agency would have a lawful reason to withhold.
SKIP: dict[str, str] = {
    "death": r"\b(murder|manslaughter|homicide|killed|killing|death|died|dead|fatal(ly)?|deceased)\b",
    "child or sex victim": r"\b((1[0-7]|[1-9])-year-old|child|children|minor|juvenile|kid|kids|daughter|son|stepdaughter|sex|sexual|"
                           r"indecen\w*|porn\w*|lewd|grooming|online solicitation|trafficking|prostitut\w*|"
                           r"rape|molest\w*|sexual assault|age of consent)\b",
    "inside a home": r"\b(family violence|girlfriend|boyfriend|wife|husband|spouse|ex-?wife|ex-?girlfriend|"
                     r"dating violence|his home|her home|their home|the home|residence|apartment|"
                     r"burglary of (a )?habitation|home invasion|protective order)\b",
    "not finished": r"\b(dismiss\w*|acquit\w*|not guilty|mistrial|hung jury|reset|continu(ed|ance)|"
                    r"psi|pre-?sentence investigation|will be sentenced|sentencing (is |was )?(set|reset|"
                    r"scheduled|postponed)|to be sentenced|pending|return\w* .{0,30}\bfor (a |the )?(ruling|"
                    r"decision|sentencing)|deferred a finding of guilt, \w+ him to return)\b",
}

# Proof the case is over: a sentence or a deferred-adjudication order was pronounced.
CLOSED = re.compile(r"\b(sentenced|sentence of|years? (in|of) (prison|tdcj)|days? in (jail|state jail)|"
                    r"deferred adjudication|placed on (probation|community supervision)|"
                    r"probation (for|of) \d|community supervision (for|of) \d|takes \d+ (days|months|years)|"
                    r"credit for time served|adjudicated guilty|revoked .{0,40}(sentenced|years|months|days))",
                    re.I)

# Arrest-scene chaos, read from the court summary. Weights are deliberately coarse.
JUICE: list[tuple[str, int, str]] = [
    (r"\bassault\w* (on |against )?(a |an |the )?(public servant|peace officer|police officer|officer|deputy|deputies)\b", 5, "fought police"),
    (r"\b(resist\w* arrest|resisting)\b", 3, "resisted"),
    (r"\b(evad\w*|fled|flee\w*|ran from|took off|chase|pursuit)\b", 4, "ran / chase"),
    (r"\b(spit|spat|bit|biting|kick\w*|punch\w*|headbutt\w*|swung at)\b", 3, "violent with cops"),
    (r"\b(tase[dr]?|taser)\b", 3, "tased"),
    (r"\b(naked|nude|undressed|pants down)\b", 4, "naked"),
    (r"\b(dwi|driving while intoxicated|drunk|intoxicat\w*|blood alcohol|bac|field sobriety)\b", 2, "drunk"),
    (r"\b(high on|meth|pcp|fentanyl|on drugs|hallucinat\w*)\b", 2, "high"),
    (r"\b(crash\w*|wreck\w*|rammed|crashed into|hit a (pole|car|tree|building))\b", 3, "crash"),
    (r"\b(stole|stolen|carjack\w*)\b.{0,20}\b(car|vehicle|truck|police car|patrol car)\b", 3, "stolen car"),
    (r"\b(police car|patrol car|patrol unit|squad car|cop car)\b", 3, "police car"),
    (r"\b(terroristic threat\w*|threaten\w*)\b", 2, "threats"),
    (r"\b(machete|sword|katana|axe|hatchet|bat|crossbow|knife)\b", 2, "weapon"),
    (r"\b(bizarre|wild|absurd|strange|ridiculous|unhinged|rant\w*|screaming|yelling|cursing)\b", 2, "wild"),
    (r"\b(body ?cam\w*|body-worn|dash ?cam\w*|on video|video (showed|shows|captured)|recorded)\b", 4, "footage exists"),
    (r"\b(walmart|h-?e-?b|target|gas station|convenience store|parking lot|restaurant|hotel|motel|bar|"
     r"highway|interstate|loop 410|i-?35|i-?10|freeway|mall|airport|school zone)\b", 2, "public place"),
    (r"\b(claim\w*|insist\w*|blamed|excuse|lied)\b", 1, "excuse"),
]

# Where to file, by the jail record's arresting agency. Others get a note to find their portal.
PORTALS = {
    "bexar county sheriff": ("Bexar County Open Records Portal (Sheriff Records Request)",
                             "https://bexarcountytx.govqa.us/WEBAPP/_rs/supporthome.aspx"),
    "san antonio police": ("City of San Antonio Open Records Portal (Police Records Request)",
                           "https://sanantonio.govqa.us/WEBAPP/_rs/supporthome.aspx"),
}

RECENT_ARREST_YEARS = 5      # older footage may be past the agency's retention schedule
JURY_APPEAL_DAYS = 365


@dataclass
class Candidate:
    cause: str
    defendant: str
    docket_date: str
    video_id: str
    start_s: float
    proceeding: str
    posture: str
    summary: str
    banger: float = 0.0
    juice: int = 0
    reasons: list[str] = field(default_factory=list)
    skip: str = ""
    arrest: dict[str, Any] | None = None

    @property
    def score(self) -> float:
        return self.juice + self.banger

    @property
    def deferred_running(self) -> bool:
        """Deferred adjudication with no sentence: supervision is still running and the State can still
        move to adjudicate, so an agency may argue the case is not over. Ranked behind real sentences."""
        low = self.summary.lower()
        return "deferred" in low and not re.search(r"\b(sentenced|adjudicated guilty|found (him |her )?guilty)\b", low)

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}&t={int(self.start_s)}s"


def judge(text: str, docket_date: str, today: dt.date) -> tuple[str, int, list[str]]:
    """(skip reason or "", juice score, reasons) for one court summary."""
    low = (text or "").lower()
    for why, pat in SKIP.items():
        if re.search(pat, low):
            return why, 0, []
    if not CLOSED.search(low):
        return "no sentence or deferred order in the summary", 0, []
    if re.search(r"\bjury\b", low):
        try:
            if (today - dt.date.fromisoformat(docket_date)).days < JURY_APPEAL_DAYS:
                return "jury conviction under a year old (appeal window)", 0, []
        except ValueError:
            return "jury conviction with no known date", 0, []
    juice, reasons = 0, []
    for pat, w, label in JUICE:
        if re.search(pat, low):
            juice += w
            reasons.append(label)
    return "", juice, reasons


# ------------------------------------------------------------------ gather

def _bangers(root: Path) -> dict[tuple[str, float], tuple[float, str]]:
    """(video_id, start_s) -> (banger score, banger why) from every work/*/scored.json."""
    out: dict[tuple[str, float], tuple[float, str]] = {}
    for f in (root / "work").glob("*/scored.json"):
        try:
            cases = json.loads(f.read_text(encoding="utf-8")).get("cases") or []
        except (OSError, ValueError):
            continue
        for c in cases:
            b = c.get("banger") or {}
            if isinstance(b, dict) and b.get("score") is not None:
                out[(f.parent.name, round(float(c.get("start_s") or 0), 1))] = (
                    float(b.get("score") or 0), str(b.get("why") or ""))
    return out


def gather(root: Path, today: dt.date | None = None) -> list[Candidate]:
    """Every pled-guilty / convicted case in the bank, one row per cause number (latest hearing wins)."""
    today = today or dt.date.today()
    db = sqlite3.connect(root / "state" / "pipeline.db")
    rows = db.execute(
        "SELECT c.video_id, c.start_s, c.defendant, c.cause_number, c.proceeding_type, c.guilt_posture, "
        "c.payload, COALESCE(d.docket_date, '') FROM cases c LEFT JOIN dockets d USING(video_id) "
        "WHERE c.guilt_posture IN ('pled_guilty', 'convicted')").fetchall()
    bangers = _bangers(root)
    best: dict[str, Candidate] = {}
    for vid, start, name, cause, proc, posture, payload, day in rows:
        try:
            p = json.loads(payload)
        except ValueError:
            p = {}
        summary = str(p.get("summary") or "")
        key = (cause or "").strip().upper() or f"{vid}:{start}"
        if not name or not summary:
            continue
        bscore, bwhy = bangers.get((vid, round(float(start), 1)), (0.0, ""))
        text = f"{summary} {bwhy}"
        for tok in re.findall(r"[A-Za-z]{3,}", name):         # "Chase Anthony Lopez" is not a chase
            text = re.sub(rf"\b{re.escape(tok)}\b", " ", text, flags=re.I)
        skip, juice, reasons = judge(text, day, today)
        c = Candidate(key, name, day, vid, float(start), proc or "", posture or "", summary,
                      bscore, juice, reasons, skip)
        prev = best.get(key)
        if prev is None or (c.docket_date, c.start_s) > (prev.docket_date, prev.start_s):
            best[key] = c
    return list(best.values())


# ------------------------------------------------------------------ arrest lookup

def find_arrest(c: Candidate, search: Callable[[str], dict] | None = None,
                today: dt.date | None = None) -> dict[str, Any] | None:
    """The booking this case came from: SO number, arrest date, arresting agency, charges.

    Accepted only when exactly one person (SO number) carries the name and that
    person has a booking before the hearing whose charge shares two words with the
    court summary. Anything looser returns None and the case is not drafted.
    """
    if search is None:
        from .records import jail_search
        search = lambda q: jail_search(q, size=100)          # noqa: E731
    today = today or dt.date.today()
    toks = [t.upper() for t in re.findall(r"[A-Za-z]+", c.defendant) if len(t) > 1]
    if len(toks) < 2:
        return None
    first, last = toks[0], toks[-1]
    said = {w.upper() for w in re.findall(r"[A-Za-z]{4,}", c.summary)}
    hearing = c.docket_date or today.isoformat()
    people: dict[str, list[dict]] = {}
    hits: list[dict] = []
    for q in dict.fromkeys((" ".join(toks), f"{first} {last}")):
        hits = search(q).get("hits") or []
        if any(last in str(h.get("defendantName") or "").upper() for h in hits):
            break
    for h in hits:
        nm = str(h.get("defendantName") or "").upper()
        lasts, _, rest = nm.partition(",")
        if last not in re.findall(r"[A-Z]+", lasts) or first not in re.findall(r"[A-Z]+", rest):
            continue
        booked = str(h.get("bookingDate") or "")[:10]
        if not re.match(r"\d{4}-\d{2}-\d{2}$", booked) or booked < "1990" or booked > hearing:
            continue
        charges = [str(x.get("chargeDescription") or "").strip() for x in h.get("charges") or []]
        words = {w for w in re.findall(r"[A-Z]{4,}", " ".join(charges).upper())}
        overlap = len(words & said)
        if overlap < 2:
            continue
        agency = ", ".join(sorted({str(a.get("arrestingAgency") or "").strip()
                                   for a in h.get("arrests") or [] if a.get("arrestingAgency")}))
        people.setdefault(str(h.get("defendantSONum")), []).append(
            {"so_number": str(h.get("defendantSONum")), "name": nm.title(), "arrest_date": booked,
             "agency": agency, "charges": charges, "booking": h.get("bookingNumber"), "_overlap": overlap})
    if len(people) != 1:
        return None
    best = max(next(iter(people.values())), key=lambda b: (b["_overlap"], b["arrest_date"]))
    best.pop("_overlap")
    # the booking itself can carry a skip the court summary did not mention (a family-violence charge)
    if re.search(SKIP["inside a home"] + "|" + SKIP["child or sex victim"] + "|" + SKIP["death"]
                 + r"|\bfam(ily)?\b|married|household", " ".join(best["charges"]).lower()):
        return None
    return best


def portal_for(agency: str) -> tuple[str, str]:
    low = agency.lower()
    for key, val in PORTALS.items():
        if key in low:
            return val
    return (f"{agency or 'the arresting agency'} - find its public-information request page", "")


# ------------------------------------------------------------------ drafts

def draft(c: Candidate) -> str:
    a = c.arrest or {}
    try:
        d = dt.date.fromisoformat(a.get("arrest_date", ""))
        when = f"{d:%B} {d.day}, {d.year}"
    except (ValueError, TypeError):
        when = a.get("arrest_date", "")
    hearing = c.docket_date or "a recent hearing"
    charges = "; ".join(x.title() for x in a.get("charges") or []) or "the charges in the cause below"
    return f"""Subject: Public Information Act Request - body-worn and dash camera, arrest of {a.get('name', c.defendant)} on {when}

Pursuant to the Texas Public Information Act (Texas Government Code Chapter 552) and Texas Occupations Code Section 1701.661, I am requesting the following records:

1. All body-worn camera recordings from every officer present at the arrest of {a.get('name', c.defendant)} (SO# {a.get('so_number', '')}, booking {a.get('booking', '')}) on {when} by {a.get('agency', 'your agency')}, from first contact through transport.
2. All in-car (dash) camera recordings from every unit involved in that incident.
3. The offense/incident report and the arrest report, including the approximate time and the location of the arrest.

Identifying details (Occupations Code 1701.661(a)): date {when}; person involved {a.get('name', c.defendant)}; charges booked: {charges}. The approximate time and the specific location are in the arrest report requested in item 3; if your office needs them stated before processing items 1 and 2, please release item 3 first and I will respond with them right away.

This incident is not part of a pending prosecution. The resulting case, Cause No. {c.cause}, was concluded by a judgment in the 187th District Court of Bexar County on {hearing}, so Section 552.108(a)(1) does not apply, and the case ended in a conviction or deferred adjudication, so Section 552.108(a)(2) does not apply.

I do not agree to the withholding of any information without a ruling from the Office of the Attorney General. If any portion is withheld, please cite the specific exception for that portion and release the rest. Electronic copies (MP4 and PDF) are preferred. Please tell me in advance if the cost will exceed $40.

Thank you,
Jose Ibarra
"""


# ------------------------------------------------------------------ run

def run(root: Path, top: int = 3, lookup_limit: int = 25, out_dir: Path | None = None,
        search: Callable[[str], dict] | None = None, today: dt.date | None = None,
        sent: set[str] | None = None) -> dict[str, Any]:
    today = today or dt.date.today()
    sent = sent if sent is not None else load_sent(root)
    cands = gather(root, today)
    skipped: dict[str, int] = {}
    for c in cands:
        if c.skip:
            skipped[c.skip] = skipped.get(c.skip, 0) + 1
    pool = sorted((c for c in cands if not c.skip and c.juice > 0 and c.cause not in sent),
                  key=lambda c: (not c.deferred_running, c.score, c.docket_date), reverse=True)
    picked: list[Candidate] = []
    unmatched: list[str] = []
    cutoff = (today - dt.timedelta(days=365 * RECENT_ARREST_YEARS)).isoformat()
    for c in pool[:lookup_limit]:
        try:
            c.arrest = find_arrest(c, search, today)
        except Exception as exc:                             # county server hiccup: try the next one
            unmatched.append(f"{c.cause} {c.defendant}: lookup failed ({exc.__class__.__name__})")
            continue
        if not c.arrest:
            unmatched.append(f"{c.cause} {c.defendant}: no single matching booking")
            continue
        if c.arrest["arrest_date"] < cutoff:
            unmatched.append(f"{c.cause} {c.defendant}: arrest {c.arrest['arrest_date']} is past retention risk")
            continue
        picked.append(c)
        if len(picked) >= top:
            break
    report = {
        "generated": today.isoformat(),
        "closed_cases_scored": len(cands),
        "eligible": len(pool),
        "skipped": dict(sorted(skipped.items(), key=lambda kv: -kv[1])),
        "unmatched": unmatched,
        "top": [{
            "cause": c.cause, "defendant": c.defendant, "hearing": c.docket_date, "clip": c.url,
            "score": c.score, "juice": c.juice, "banger": c.banger, "why": c.reasons, "deferred_running": c.deferred_running,
            "summary": c.summary, "arrest": c.arrest,
            "file_at": portal_for((c.arrest or {}).get("agency", "")),
            "draft": draft(c),
        } for c in picked],
    }
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "candidates.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        (out_dir / "TOP.md").write_text(render_md(report), encoding="utf-8")
    return report


def render_md(report: dict[str, Any]) -> str:
    lines = [f"# Body-cam requests - top picks {report['generated']}", "",
             f"{report['closed_cases_scored']} closed cases scored; {report['eligible']} pass every rule. "
             "Nothing has been sent.", ""]
    for i, t in enumerate(report["top"], 1):
        a = t["arrest"] or {}
        portal, link = t["file_at"]
        lines += [f"## {i}. {t['defendant']} - {t['cause']} (score {t['score']:g})", "",
                  f"- Why it's juicy: {', '.join(t['why'])}; banger {t['banger']:g}",
                  "- Case status: " + ("deferred adjudication still running - small risk they call it unfinished"
                                       if t["deferred_running"] else "sentenced - case over"),
                  f"- Court: {t['summary']}",
                  f"- Hearing: {t['hearing']} - {t['clip']}",
                  f"- Arrest: {a.get('arrest_date')} by {a.get('agency')}, SO {a.get('so_number')}, "
                  f"charges {'; '.join(a.get('charges') or [])}",
                  f"- File at: {portal}" + (f" - {link}" if link else ""), "",
                  "```", t["draft"].strip(), "```", ""]
    lines += ["## Skipped", ""] + [f"- {k}: {v}" for k, v in report["skipped"].items()]
    return "\n".join(lines) + "\n"


SENT_FILE = Path("state") / "bwc_requests_sent.json"


def load_sent(root: Path) -> set[str]:
    try:
        return {str(x).upper() for x in json.loads((root / SENT_FILE).read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return set()


def mark_sent(root: Path, cause: str) -> None:
    done = sorted(load_sent(root) | {cause.strip().upper()})
    (root / SENT_FILE).write_text(json.dumps(done, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ selftest

def selftest() -> None:
    today = dt.date(2026, 10, 12)
    ok = judge("He pleaded guilty to assault on a public servant after he ran from deputies in a Walmart "
               "parking lot and spit on one; sentenced to 3 years in prison.", "2026-09-01", today)
    assert ok[0] == "" and ok[1] >= 10, ok
    assert judge("Pleaded guilty to murder; sentenced to 40 years.", "2026-09-01", today)[0] == "death"
    assert judge("Pleaded guilty to indecency with a child; sentenced to 5 years.", "2026-09-01",
                 today)[0] == "child or sex victim"
    assert judge("Assault family violence on his girlfriend; sentenced to 2 years.", "2026-09-01",
                 today)[0] == "inside a home"
    assert judge("Pleaded guilty; sentencing reset pending a PSI.", "2026-09-01", today)[0] == "not finished"
    assert judge("Pleaded guilty to evading arrest.", "2026-09-01", today)[0].startswith("no sentence")
    assert judge("A jury convicted him of evading arrest; sentenced to 4 years.", "2026-06-01",
                 today)[0].startswith("jury")
    assert judge("A jury convicted him of evading arrest; sentenced to 4 years.", "2025-06-01", today)[0] == ""

    hit = {"defendantName": "DOE, JOHN Q", "bookingDate": "2025-03-01T00:00:00", "defendantSONum": "123",
           "bookingNumber": "B1", "charges": [{"chargeDescription": "EVADING ARREST DETENTION W/VEH"}],
           "arrests": [{"arrestingAgency": "San Antonio Police Department"}]}
    other = dict(hit, defendantSONum="999")
    c = Candidate("2025CR1", "John Doe", "2026-09-01", "v", 0, "plea", "pled_guilty",
                  "Doe pleaded guilty to evading arrest with a vehicle; sentenced to 2 years.")
    got = find_arrest(c, lambda q: {"hits": [hit]}, today)
    assert got and got["so_number"] == "123" and "San Antonio" in got["agency"], got
    assert find_arrest(c, lambda q: {"hits": [hit, other]}, today) is None      # two people: refuse
    late = dict(hit, bookingDate="2026-09-20T00:00:00")
    assert find_arrest(c, lambda q: {"hits": [late]}, today) is None            # booked after the hearing
    fam = dict(hit, bookingNumber="B2", charges=[{"chargeDescription": "EVADING ARREST DET W/VEH"},
                                                 {"chargeDescription": "ASSAULT CAUSES BODILY INJURY FAMILY MEMBER"}])
    assert find_arrest(c, lambda q: {"hits": [fam]}, today) is None             # family charge on the booking
    older = dict(hit, bookingNumber="B0", bookingDate="2024-01-01T00:00:00",
                 charges=[{"chargeDescription": "EVADING ARREST DETENTION W/VEH"}])
    newer = dict(hit, bookingNumber="B9", bookingDate="2025-08-01T00:00:00",
                 charges=[{"chargeDescription": "THEFT PROPERTY"}])
    assert find_arrest(c, lambda q: {"hits": [older, newer]}, today)["booking"] == "B0"
    c.arrest = got
    d = draft(c)
    assert "552.108(a)(1) does not apply" in d and "without a ruling" in d and "123" in d, d
    assert portal_for("San Antonio Police Department")[1].startswith("https://sanantonio")
    assert c.deferred_running is False
    assert Candidate("x", "A B", "", "v", 0, "", "", "placed on deferred adjudication").deferred_running
    print("bwc_requests selftest OK")


if __name__ == "__main__":
    selftest()
