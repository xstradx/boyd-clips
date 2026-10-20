"""House-style planner: writes a case's EDIT_PLAN.json (spec/HOUSE_EDIT.md) and PLAN_REVIEW.txt.

Nathan 2026-09-29: "just dont anchor". Every case is planned fresh from its own CASE_FILE.md and transcript. The
brain gets this case's case file, its transcript (numbered sentences, source seconds, rough speaker labels), PREP's
layout breaks and the rules from spec/HOUSE_EDIT.md - never another case's plan.

  python tools/house_plan.py <house_dir> [--out EDIT_PLAN.json] [--no-brain-captions] [--reuse-brain | --fresh-brain] [--replan]
  python tools/house_plan.py <house_dir> --check      # re-check the plan as it is now (after a person's edits)

A plan a person reviewed or edited (plan_check.planner_sha256 no longer matches, a "review" block, or no stamp at all)
is never replaced without --replan: exit 4, nothing called. --check never calls the brain and never edits the plan: it
runs every deterministic check on a copy (anything the checks would drop is a blocker; what they would change is
listed), the renderer's placement once (an overlay it cannot place is a blocker) and the caption mirror, rewrites
PLAN_REVIEW.txt (the old one is kept as .bak-<stamp>) and exits 3 while blockers remain. `boyd house --stage render`
runs it first.

Input (tools/house_prep.py fills <house_dir>): PREP.json (source, offset, tiles, face_priors, face_x_limits, span,
boyd_off, fullcam, context_prompt, speakers_words, case, case_file), words_large.json, track.npz.

Steps:
  1. brain call 1 (schema enforced): story beats, edit, cold open, shots, pages, overlays, names, the intro block
  2. deterministic checks + repairs in code: times inside span / edit, cold open 3-10 s on word boundaries, no
     overlay within 0.6 s of a page, brackets only on a steady full-screen defendant, beats words once each and in
     order, every intro fact near transcript words that share its key terms, every number on screen said, no
     names, profanity censored, text fits the renderer's cards. Anything code cannot repair goes back to the brain
     once (repair call); what still fails is listed as a BLOCKER.
  3. tools/house_longform.py plan: every overlay it cannot place is moved later in 0.5 s steps (up to 4 s) and
     shortened (min 2.5 s), then dropped with the reason recorded.
  4. captions (Nathan's standing rule): low-confidence words and repeated sentences are re-heard with faster-whisper
     medium.en (no prompt); brain call 2 reads every caption line against the case file and returns fixes, which
     code validates (existing words, no names, censored, placeholders only) before they go in.
  5. EDIT_PLAN.json (an existing one is backed up first) + PLAN_REVIEW.txt, which a person reads before rendering.

Renderer runs happen in <house_dir>/_plan_check/ (copies of words_large.json and track.npz), so the case's own
body.ass and render files are never touched. Exit code: 0 plan written, 3 plan written but BLOCKERS remain (listed at
the top of PLAN_REVIEW.txt), 4 a reviewed plan exists (not replaced), 1 failure.
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import logging
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import house_trim  # noqa: E402  (the renderer's silence trims, shared)
from boydclips.house import (in_mute, mute_spans_for_edit, plan_fingerprint, plan_reviewed,  # noqa: E402
                             scored_mute_spans)
from intro_scenes import SCENE_KINDS, problems as scene_problems, scenes_of  # noqa: E402
from intro_scenes import MAX_BROLL, broll_catalog, broll_clip, broll_library  # noqa: E402  (licensed intro B-roll)
from boydclips.narrated_open import OPENING_SCHEMA
from boydclips.narration_brief import NARRATION_BRIEF, lint as narration_lint  # noqa: E402  (the one narration brief)
from boydclips.payoff_editor import COLD_CHECK_PROMPT, COLD_CHECK_SCHEMA, COLD_CHECK_VERSION, cold_check_text

LOG = logging.getLogger("house_plan")
RENDERER = ROOT / "tools" / "house_longform.py"
SPEC = ROOT / "spec" / "HOUSE_EDIT.md"
GIVEN_NAMES = ROOT / "config" / "given_names.txt"

# Mirrors of tools/house_longform.py (read from its code 2026-09-29): silence trim, frame rate, the solver's page pad
GAP, KEEP, FPS = 1.0, 0.3, 30
PAGE_PAD = 0.6
COLD_PAGE_GAP = 1.2          # a report page's edge vs the cold open's two-shot (page fade + 0.45 s slide)
MIN_DUR = 2.5
MAX_SHIFT = 4.0
TRIM_EDGE_DB = -50.0          # new plans: the renderer moves cut edges out of speech the transcript missed (house_trim)
SPEAKER_GAP_OK = 5.0          # seconds of the edit speakers_words.json may leave uncovered before it is flagged
# a rough speaking rate for the length estimate: the narration is Nathan's own take (ElevenLabs speech-to-speech) or TTS
# (53 words in 17.76 s on the nurse intro, 2026-09-29)
VO_WPS = 2.98
VO_MIN_S, VO_MAX_S = 13.0, 21.0            # 14-20 s, the nurse intro's length (a warning, not a blocker)
BEATS = ("freeze", "desk", "paper", "card")      # the classic intro order (a plan without intro.scenes)
BOYD_TAG = ["boyd", "JUDGE STEPHANIE BOYD", "187TH DISTRICT COURT"]
ALLOWED_NAMES = {"stephanie", "boyd"}       # the judge's name is on screen by design
PLACEHOLDER = re.compile(r"\[[a-z][a-z' -]{1,30}\]")   # [inaudible], [mumbles], [his name], [co-defendant]

STOP = set("""a an the and or but nor of to in on at for with by from into onto over under about after before as if so
than then that this these those there here it its is are was were be been being am do does did done have has had having
will would can could should may might must shall not no yes yeah okay ok i me my mine we us our you your yours he him
his she her hers they them their theirs who whom whose what which when where why how all any some each every just only
very also too up out off again once ever still even more most much many such own same other another s t""".split())
GENERIC = {"judge", "stephanie", "boyd", "court", "honor", "defendant", "maam", "ma'am", "sir", "case", "hearing"}
# words on the case-file paper that are labels or fixed facts of the court, not claims about the case
FILE_LABELS = {"charge", "level", "range", "before", "hearing", "offense", "status", "court", "district", "county",
               "bexar", "texas", "187th", "cause", "state", "v", "vs", "judge", "stephanie", "boyd", "san", "antonio",
               "as", "read", "record", "said", "the", "of", "amount", "fine", "plea", "setting", "counsel"}
NUMWORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUMWORDS.update({w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())})
MONTHS = "JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split()

FONT = {"head": ROOT / "assets/fonts/TTTHeadline-Regular.ttf", "arch": ROOT / "assets/fonts/Archivo-Var.ttf",
        "anton": ROOT / "assets/fonts/Anton-Regular.ttf", "mono": Path("C:/Windows/Fonts/consola.ttf"),
        "monob": Path("C:/Windows/Fonts/consolab.ttf"), "hand": Path("C:/Windows/Fonts/segoeprb.ttf"),
        "arialb": Path("C:/Windows/Fonts/arialbd.ttf"), "courbd": Path("C:/Windows/Fonts/courbd.ttf")}
# house_longform report page: 900 px wide, Courier Bold 38, text from y 200 in 60 px lines; drawn from y >= 64
PAGE_W, PAGE_MAX_H = 900, 1080 - 64 - 40
_FONTS: dict = {}


class RendererError(RuntimeError):
    pass


# ============================================================ small helpers

def text_w(font: str, size: int, s: str, var: str | None = None) -> float | None:
    """Rendered width in px with the renderer's own font, or None when the font file is missing."""
    k = (font, size, var)
    if k not in _FONTS:
        from PIL import ImageFont
        try:
            f = ImageFont.truetype(str(FONT[font]), size)
            if var:
                f.set_variation_by_name(var)
        except OSError:
            f = None
        _FONTS[k] = f
    return None if _FONTS[k] is None else _FONTS[k].getlength(s)


def overlaps(a0, a1, b0, b1) -> bool:
    return a0 < b1 and b0 < a1


def fmt_t(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def censor(text: str) -> str:
    from boydclips.censor import censor as _c
    return _c(text)


def core_of(w: str) -> str:
    """The word the renderer's name mask compares (house_longform: x["w"].strip(".,?!"))."""
    return w.strip(".,?!")


def _numbers(tokens: list[str], lone_one: bool = True) -> list[str]:
    """Spelled numbers to digits so "two years" and "2 years" compare equal ("eight hundred" -> 800). With
    lone_one=False a "one" standing alone stays a word ("no one" is not a number to fact-check)."""
    out, run, cur, total = [], [], 0, 0
    for t in tokens + [None]:
        if t in NUMWORDS:
            cur += NUMWORDS[t]
            run.append(t)
        elif t in ("hundred", "thousand"):
            if t == "hundred":
                cur = max(cur, 1) * 100
            else:
                total += max(cur, 1) * 1000
                cur = 0
            run.append(t)
        else:
            if run:
                out.append("one" if run == ["one"] and not lone_one else str(total + cur))
                run, cur, total = [], 0, 0
            if t is not None:
                out.append(t)
    return out


def _stem(t: str) -> str:
    t = t[:-2] if t.endswith("'s") else t.strip("'")
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf) and not t.isdigit():
            return t[: -len(suf)]
    return t


def norm_tokens(text: str, lone_one: bool = True) -> list[str]:
    # "$10,000" - and large-v3's split form "$10 ,000" - are one number
    text = re.sub(r"(?<=\d)\s*,(?=\d{3}\b)", "", text.lower())
    return _numbers(re.findall(r"[a-z0-9']+", text.replace("-", " ")), lone_one)


def key_terms(text: str) -> list[str]:
    """Content words of a fact (stopwords and the court's own words removed, numbers as digits, crude stems)."""
    out = []
    for t in norm_tokens(text):
        t = t.strip("'")
        if not t or t in STOP or t in GENERIC:
            continue
        if t.isdigit() or len(t) >= 3:
            out.append(_stem(t))
    return out


def numbers_in(text: str, lone_one: bool = True) -> set[str]:
    """Every number in the text as digits, ordinals too ("4TH" -> "4": a number on screen all the same)."""
    toks = norm_tokens(text, lone_one)
    return {t for t in toks if t.isdigit()} | \
        {m.group(1) for t in toks if (m := re.fullmatch(r"(\d+)(?:st|nd|rd|th)", t))}


def has_word(text: str, term: str) -> bool:
    return re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text, re.I) is not None


# ============================================================ inputs

def load_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def repo_path(p) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def load_prep(house: Path) -> dict:
    """PREP.json as tools/house_prep.py writes it: its "plan_fields" block holds the renderer-ready fields (one
    "fullcam" span, the longest); the top level keeps every full-camera span, "defendant_off" and "ok"."""
    prep = load_json(house / "PREP.json")
    if prep.get("ok") is False:
        raise SystemExit(f"{house / 'PREP.json'}: prep refused - {prep.get('refusal')}")
    fc = prep.get("fullcam")
    fc_all = [list(s) for s in fc] if fc and isinstance(fc[0], (list, tuple)) else ([list(fc)] if fc else [])
    prep.update(prep.get("plan_fields") or {})
    fc1 = prep.get("fullcam")
    if fc1 and isinstance(fc1[0], (list, tuple)):          # no plan_fields: the renderer takes the longest one
        fc1 = max(fc1, key=lambda s: s[1] - s[0])
    prep["fullcam"] = list(fc1) if fc1 else None
    prep["fullcam_all"] = fc_all or ([prep["fullcam"]] if prep["fullcam"] else [])
    prep["defendant_off"] = [list(s) for s in prep.get("defendant_off") or []]
    prep["case"] = prep.get("case") or prep.get("case_key") or ""
    prep["case_file"] = prep.get("case_file") or prep.get("casefile") or prep.get("case_file_md") or ""
    for k in ("source", "offset", "tiles", "span", "speakers_words"):
        if prep.get(k) in (None, ""):
            raise SystemExit(f"{house / 'PREP.json'}: missing {k!r}")
    if not prep["case_file"]:                     # package_case writes it beside the house folder
        guess = house.parent / (house.name.replace("_house", "_package")) / "CASE_FILE.md"
        if not guess.is_file():
            raise SystemExit(f"{house / 'PREP.json'}: no case_file and no {guess}")
        prep["case_file"] = str(guess)
    return prep


def case_date(prep: dict, house: Path) -> str:
    """'JUNE 3, 2025' from PREP.date or the house folder's <YYYY-MM-DD>_ prefix (the stream date)."""
    raw = str(prep.get("date") or "")
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw) or re.match(r"(\d{4})-(\d{2})-(\d{2})_", house.name)
    if not m:
        return ""
    d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def case_name_terms(prep: dict) -> set[str]:
    """Defendant-name words from the case record (boydclips.case_names._name_terms, as package_case uses it)."""
    from boydclips.case_names import _name_terms
    case = {}
    man = repo_path(prep["speakers_words"]).parent / "manifest.json"
    if not man.is_file() and prep.get("review_dir"):
        # speakers_words.json made by house_prep over the whole span lives in the house folder; the case record
        # stays in the review folder
        man = repo_path(prep["review_dir"]) / "manifest.json"
    if man.is_file():
        try:
            case = load_json(man).get("case") or {}
        except (OSError, ValueError):
            case = {}
    if prep.get("defendant_name"):
        case = dict(case, defendant_name=prep["defendant_name"])
    return {t.lower() for t in _name_terms(case)} - ALLOWED_NAMES


def given_names() -> set[str]:
    try:
        return {w for line in GIVEN_NAMES.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
                for w in line.split()}
    except OSError:
        return set()


def join_tokens(words: list[dict], keep_min_p: bool = True) -> list[dict]:
    """Whisper splits "ma 'am", "15 -year -old": join them as the renderer does (it keeps the first word's p;
    for review we keep the lowest)."""
    out: list[dict] = []
    for x in words:
        if "[" in x["w"]:
            continue
        if out and x["w"][:1] in "-'" and x["t"] - out[-1]["e"] < 0.3:
            p = min(out[-1].get("p", 1.0), x.get("p", 1.0)) if keep_min_p else out[-1].get("p", 1.0)
            out[-1] = dict(out[-1], w=out[-1]["w"] + x["w"], e=x["e"], p=p)
        else:
            out.append(dict(x))
    return out


class Speakers:
    """Nearest-word speaker labels from speakers_words.json (rough: lawyers are often labelled boyd)."""

    def __init__(self, rows: list[dict], labels: set[str] | None = None):
        rows = sorted((r for r in rows if labels is None or r.get("label") in labels), key=lambda r: r["t"])
        self.rows, self.ts = rows, [r["t"] for r in rows]

    def near(self, t: float, within: float = 1.5, default=None):
        if not self.rows:
            return default
        i = bisect.bisect_left(self.ts, t)
        cands = [j for j in (i - 1, i) if 0 <= j < len(self.rows)]
        j = min(cands, key=lambda k: (abs(self.ts[k] - t), k))
        return self.rows[j]["label"] if abs(self.ts[j] - t) < within else default


def split_sentences(words: list[dict], label=lambda x: x.get("label"), mutes=()) -> list[list[dict]]:
    """The renderer's caption sentence rule: break at . ? !, a pause over 1.5 s, a muted span (SAFETY_RULES R3) or a
    speaker change after 0.3 s; a title ("Mr.", "Ms.") never ends a sentence - it stays with the name after it
    (tools/house_longform.py TITLES)."""
    sents, cur = [], []
    for x in words:
        gap = x["t"] - cur[-1]["e"] if cur else 0
        title = bool(cur) and cur[-1]["w"].lower() in ("mr.", "mrs.", "ms.", "dr.")
        at_mute = bool(cur) and any(cur[-1]["e"] <= ma and mb <= x["t"] for ma, mb in mutes)
        if cur and (gap > 1.5 or at_mute or (cur[-1]["w"][-1:] in ".?!" and not title)
                    or (label(x) != label(cur[-1]) and gap > 0.3 and not title)):
            sents.append(cur)
            cur = []
        cur.append(x)
    if cur:
        sents.append(cur)
    return sents


LABEL_NAME = {"boyd": "BOYD", "defendant": "DEFENDANT", "other": "OTHER", "unknown": "?", None: "?"}


def transcript_for_brain(words: list[dict], spk: Speakers) -> tuple[str, list[dict]]:
    """Numbered sentences with source times and a rough speaker; low-confidence words marked word(?)."""
    for x in words:
        x["spk"] = spk.near(x["t"])
    rows, lines = [], []
    for i, s in enumerate(split_sentences(words, label=lambda x: x["spk"]), 1):
        labs = [x["spk"] for x in s]
        who = max(set(labs), key=labs.count)
        text = " ".join(x["w"] + ("(?)" if x.get("p", 1.0) < 0.5 else "") for x in s)
        rows.append({"id": f"S{i:03d}", "a": s[0]["t"], "b": s[-1]["e"], "who": who, "text": text})
        lines.append(f"S{i:03d} [{s[0]['t']:.1f}-{s[-1]['e']:.1f}] {LABEL_NAME.get(who, '?')}: {text}")
    return "\n".join(lines), rows


def words_between(words: list[dict], a: float, b: float) -> list[dict]:
    return [x for x in words if a <= x["t"] < b]


def text_between(words, a, b) -> str:
    return " ".join(x["w"] for x in words_between(words, a, b))


# ============================================================ the renderer's caption model (mirror)

def _lines(sent):
    """tools/house_longform.py _lines, verbatim: a long sentence split into even lines of at most 8 words."""
    n = len(sent)
    k = -(-n // 8)
    cuts, start = [], 0
    for j in range(1, k):
        ideal = round(n * j / k)
        near = [i for i in range(max(start + 2, ideal - 2), min(n - 2, ideal + 2) + 1) if sent[i - 1]["w"][-1:] == ","]
        cut = min(near, key=lambda i: abs(i - ideal)) if near else ideal
        cuts.append(cut)
        start = cut
    bounds = [0] + cuts + [n]
    return [sent[bounds[i]:bounds[i + 1]] for i in range(len(bounds) - 1)]


def plan_loudness(plan: dict):
    """The source's loudness frames over the span when the plan widens cut edges (house_trim), else None."""
    if plan.get("trim_edge_db") is None:
        return None
    return house_trim.loudness(repo_path(plan["source"]), float(plan["offset"]), *plan["span"])


def plan_mutes(plan: dict, raw_words: list[dict]) -> list[tuple[float, float]]:
    """The source spans tools/house_longform.py silences for this plan (its MUTES, SAFETY_RULES R3): the scorer's
    mute_spans widened to whole words, the ones that play. [] when the stream has no scored.json: the renderer
    refuses such a plan (a blocker in --check), and the mirror only mirrors."""
    try:
        return mute_spans_for_edit(scored_mute_spans(plan.get("case")), raw_words, plan["edit"], plan.get("cuts", []),
                                   plan.get("cold_open_omit"))
    except FileNotFoundError:
        return []


def caption_model(plan: dict, raw_words: list[dict], speaker_rows: list[dict], db=None, mutes=None) -> dict:
    """What tools/house_longform.py will caption for this plan: its word pipeline (join, caption_fixes, names,
    word_fixes, labels, cuts), silence segments and caption lines, each line with source and body times. Checked against
    the body.ass the renderer writes (see captions_check). `db`: plan_loudness(plan), read from the source when the
    plan widens cut edges and it is not given. `mutes`: plan_mutes(plan, raw_words) when not given; no word from
    inside one is shown (the returned "words" are the shown ones), and no line runs across or into one."""
    mutes = plan_mutes(plan, raw_words) if mutes is None else list(mutes)
    tw = join_tokens(house_trim.drop_bracket_words(raw_words), keep_min_p=True)
    for a, b, text in plan.get("caption_fixes", []):
        tw = [x for x in tw if not a <= x["t"] < b]
        ws = text.split()
        for i, w_ in enumerate(ws):
            t0 = a + (b - a) * i / len(ws)
            tw.append({"t": round(t0, 3), "e": round(t0 + (b - a) / len(ws) * 0.9, 3), "w": w_, "p": 1.0, "fix": True})
    tw.sort(key=lambda x: x["t"])
    names = dict(plan.get("names_masked", {}))
    tw = house_trim.drop_masked(tw, names)                    # mirrors house_longform: masked names left out
    wf = {**house_trim.WORD_FIXES, **plan.get("word_fixes", {})}
    for x in tw:
        x["w"] = wf.get(x["w"], x["w"])
    lab = Speakers(speaker_rows, set(plan["tiles"]))
    for x in tw:
        x["label"] = lab.near(x["t"], 1.5, "boyd")
    tw = house_trim.cut_words(tw, plan.get("cuts", []))
    e0, e1 = plan["edit"]
    shown = [x for x in tw if not in_mute(x, mutes)] if mutes else tw     # the silence trims still see every word
    ew = [x for x in shown if e0 <= x["t"] < e1]
    from boydclips.source_selection import protected_story_spans
    segs = house_trim.segments(tw, e0, e1, GAP, KEEP,
                               protected=protected_story_spans(plan.get("source_selection")))
    if plan.get("trim_edge_db") is not None:
        segs = house_trim.widen(segs, plan_loudness(plan) if db is None else db, plan["span"][0],
                                float(plan["trim_edge_db"]))
    segs = house_trim.clip_cuts(segs, plan.get("cuts", []))
    frames = [int(round((b_ - a_) * FPS)) for a_, b_ in segs]
    out_a = [sum(frames[:i]) / FPS for i in range(len(frames))]
    dur = sum(frames) / FPS

    def out_of(s):
        for (sa, sb), oa in zip(segs, out_a):
            if s < sa:
                return oa
            if s < sb:
                return oa + s - sa
        return dur

    subs = []
    for sent in split_sentences([dict(x) for x in ew], mutes=mutes):
        sent[0] = dict(sent[0], w=sent[0]["w"][:1].upper() + sent[0]["w"][1:])
        for ln in _lines(sent):
            subs.append([ln[0]["t"], min([ln[-1]["e"] + 0.15, ln[0]["t"] + 1.2 + 0.45 * len(ln)]
                                         + [ma for ma, _ in mutes if ma >= ln[-1]["e"]]),
                         " ".join(y["w"] for y in ln), ln])
    for i in range(len(subs) - 1):
        subs[i][1] = min(subs[i][1], subs[i + 1][0])
    lines = []
    for a_, b_, txt, ln in subs:
        if b_ <= e0 or a_ >= e1:
            continue
        oa, ob = out_of(max(a_, e0)), out_of(min(b_, e1))
        if ob - oa < 0.05:
            continue
        lines.append({"a": a_, "b": b_, "oa": oa, "ob": ob, "text": txt, "words": ln, "who": ln[0]["label"]})
    return {"lines": lines, "segs": segs, "dur": dur, "out_of": out_of, "words": shown, "mutes": mutes}


def parse_ass(path: Path) -> list[tuple[str, str, str]]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("Dialogue:"):
            f = line[len("Dialogue:"):].split(",", 9)
            out.append((f[1].strip(), f[2].strip(), f[9]))
    return out


# ============================================================ deterministic checks and repairs

class Notes:
    """What the checks found and changed. blockers must be fixed before render; warnings are for the reader."""

    def __init__(self):
        self.blockers: list[str] = []
        self.warnings: list[str] = []
        self.changes: list[str] = []
        self.dropped: list[str] = []

    def to_brain(self) -> list[str]:
        return list(self.blockers)


def _clip(a, b, lo, hi):
    return max(a, lo), min(b, hi)


def snap_edit(plan: dict, words: list[dict], n: Notes):
    """Edit start/end never inside a word."""
    s0, s1 = plan["span"]
    a0, a1 = _clip(*plan["edit"], s0, s1)
    e0, e1 = a0, a1
    # Compare against the planned times, not the moved ones: a moved end can land inside the
    # next word and walk on through a run of words (2026-10-08 games: 4310 -> 4325).
    for x in words:
        if x["t"] < a0 < x["e"]:
            e0 = max(s0, x["t"] - 0.1)
        if x["t"] < a1 < x["e"]:
            e1 = min(s1, x["e"] + 0.3)
    if [round(e0, 2), round(e1, 2)] != [round(v, 2) for v in plan["edit"]]:
        n.changes.append(f"edit {plan['edit']} -> [{e0:.2f}, {e1:.2f}] (inside span, not mid-word)")
    plan["edit"] = [round(e0, 2), round(e1, 2)]
    if e1 - e0 < 30:
        n.blockers.append(f"edit {plan['edit']} is under 30 s - the story needs its whole hearing")


def fix_cold_open(plan: dict, words: list[dict], n: Notes):
    """3-10 s inside the edit (the finisher cuts it from the finished body), on word boundaries, whole sentences
    when it must be shortened or lengthened."""
    e0, e1 = plan["edit"]
    c0, c1 = plan["cold_open"]
    orig = (c0, c1)
    c0, c1 = _clip(c0, c1, e0, e1)
    ws = [x for x in words if e0 <= x["t"] < e1]
    inside = [x for x in ws if c0 <= (x["t"] + x["e"]) / 2 <= c1]
    if not inside:
        n.blockers.append(f"cold_open {list(orig)} has no words inside the edit")
        return
    first, last = inside[0], inside[-1]
    if last["e"] - first["t"] > 10.0:                     # shorten: end on the last sentence end within 10 s
        ends = [x for x in inside if x["e"] - first["t"] <= 10.0 and x["w"][-1:] in ".?!"]
        last = ends[-1] if ends else [x for x in inside if x["e"] - first["t"] <= 10.0][-1]
    if last["e"] - first["t"] < 3.0:                      # lengthen: through the next sentence end within 10 s
        more = [x for x in ws if x["t"] > last["t"] and x["e"] - first["t"] <= 10.0]
        ends = [x for x in more if x["w"][-1:] in ".?!" and x["e"] - first["t"] >= 3.0]
        if ends:
            last = ends[0]
        elif more and more[-1]["e"] - first["t"] >= 3.0:
            last = more[-1]
    i0, i1 = ws.index(first), ws.index(last)
    prev_e = ws[i0 - 1]["e"] if i0 > 0 else e0
    next_t = ws[i1 + 1]["t"] if i1 + 1 < len(ws) else e1
    c0 = max(e0, prev_e, first["t"] - 0.1)
    c1 = min(e1, next_t, last["e"] + 0.2)
    if not 3.0 <= c1 - c0 <= 10.0:
        n.blockers.append(f"cold_open {list(orig)}: no 3-10 s run of whole words fits there ({c1 - c0:.1f} s)")
    if (round(c0, 2), round(c1, 2)) != (round(orig[0], 2), round(orig[1], 2)):
        n.changes.append(f"cold_open {[round(v, 2) for v in orig]} -> [{c0:.2f}, {c1:.2f}] (whole words, 3-10 s, inside edit)")
    plan["cold_open"] = [round(c0, 2), round(c1, 2)]


MAX_PUSHES, MAX_BANNERS = 3, 2       # legibility limits (PLAN_SYSTEM); enforced here, not only asked for
MAX_PUNCHES, MAX_REPLAYS = 4, 2
REPLAY_S = (2.0, 8.0)                 # a body replay's moment, seconds


def cap_banners(plan: dict, n: Notes):
    """At most MAX_BANNERS stakes banners, the first ones kept."""
    seen = 0
    kept = []
    for o in plan.get("overlays", []):
        if o["kind"] == "banner":
            seen += 1
            if seen > MAX_BANNERS:
                n.dropped.append(f"banner {o['payload'][0]!r}: more than {MAX_BANNERS} banners")
                continue
        kept.append(o)
    plan["overlays"] = kept


def fix_ranges(plan: dict, n: Notes):
    """react / two_shots / pushes / pages inside the edit; react before the defendant leaves."""
    e0, e1 = plan["edit"]
    leaves = plan.get("defendant_leaves")
    s0, s1 = plan["span"]
    if leaves is not None and not s0 <= leaves <= s1:
        n.changes.append(f"defendant_leaves {leaves} is outside the span -> null")
        plan["defendant_leaves"] = leaves = None
    for key, lo_len in (("react", 1.0), ("two_shots", 2.0), ("boyd_shots", 1.0)):
        if key == "boyd_shots" and "boyd_shots" not in plan:
            continue                                         # an optional, hand-added field
        kept = []
        for r in plan.get(key, []):
            a, b = _clip(r[0], r[1], e0, e1)
            if key == "react" and leaves is not None:
                b = min(b, leaves + 1.0)
            if b - a < lo_len:
                n.dropped.append(f"{key} {r[:2]} ({r[2] if len(r) > 2 else ''}): outside the edit or after the defendant left")
                continue
            if (a, b) != (r[0], r[1]):
                n.changes.append(f"{key} {r[:2]} -> [{a:.2f}, {b:.2f}]")
            kept.append([round(a, 2), round(b, 2)] + list(r[2:]))
        plan[key] = kept
    if plan.get("push"):                                     # a one-push plan from before 2026-10-03
        legacy = list(plan.pop("push")[:2]) + [plan.pop("push_why", "")]
        plan.setdefault("pushes", []).insert(0, legacy)
    pushes = []
    for r in sorted(plan.get("pushes", []), key=lambda r: r[0]):
        a, b = _clip(r[0], r[1], e0, e1)
        if b - a < 2.0:
            n.dropped.append(f"push {r[:2]}: outside the edit")
            continue
        if pushes and a < pushes[-1][1]:
            n.dropped.append(f"push {r[:2]}: overlaps the push at {pushes[-1][:2]}")
            continue
        if len(pushes) == MAX_PUSHES:
            n.dropped.append(f"push {r[:2]}: more than {MAX_PUSHES} push-ins (none of them would land)")
            continue
        if (a, b) != (r[0], r[1]):
            n.changes.append(f"push {r[:2]} -> [{a:.2f}, {b:.2f}]")
        pushes.append([round(a, 2), round(b, 2)] + list(r[2:3]))
    if pushes or "pushes" in plan:
        plan["pushes"] = pushes
    punches = []
    for r in sorted(plan.get("punches", []), key=lambda r: r[0]):
        a, b = _clip(r[0], r[1], e0, e1)
        if b - a < 0.8:
            n.dropped.append(f"punch {r[:2]}: outside the edit")
            continue
        b = min(b, a + 6.0)                                  # a punch is a beat, not a scene
        if any(overlaps(a, b, p[0], p[1]) for p in pushes) or (punches and a < punches[-1][1]):
            n.dropped.append(f"punch {r[:2]}: overlaps a push-in or another punch")
            continue
        if len(punches) == MAX_PUNCHES:
            n.dropped.append(f"punch {r[:2]}: more than {MAX_PUNCHES} punch-ins")
            continue
        punches.append([round(a, 2), round(b, 2)] + list(r[2:3]))
    if punches or "punches" in plan:
        plan["punches"] = punches
    replays = []
    for r in sorted(plan.get("replays", []), key=lambda r: r[0]):
        a, b = r[0], r[1]
        if not (e0 <= a and b <= e1):
            n.dropped.append(f"replay {r[:2]}: outside the edit")
            continue
        if not REPLAY_S[0] <= b - a <= REPLAY_S[1]:
            n.dropped.append(f"replay {r[:2]}: must be {REPLAY_S[0]:g}-{REPLAY_S[1]:g} s")
            continue
        if any(overlaps(a, b, c0, c1) for c0, c1, *_ in plan.get("cuts", [])):
            n.dropped.append(f"replay {r[:2]}: part of it is cut out of the video")
            continue
        if replays and a < replays[-1][1] + 10.0:
            n.dropped.append(f"replay {r[:2]}: within 10 s of another replay")
            continue
        if len(replays) == MAX_REPLAYS:
            n.dropped.append(f"replay {r[:2]}: more than {MAX_REPLAYS} replays")
            continue
        replays.append([round(a, 2), round(b, 2)] + list(r[2:3]))
    if replays or "replays" in plan:
        plan["replays"] = replays
    pages = []
    for p in plan.get("pages", []):
        spans = [[max(a, e0), min(b, e1)] for a, b in p["spans"] if min(b, e1) - max(a, e0) > 0.3]
        if not spans:
            n.dropped.append(f"page {p['title']!r}: its reading is outside the edit")
            continue
        on, off = min(p["on"], spans[0][0]), max(p["off"], spans[-1][1])
        on, off = max(on, e0), min(off, e1)
        p.update(on=round(on, 2), off=round(off, 2), spans=[[round(a, 2), round(b, 2)] for a, b in spans])
        pages.append(p)
    plan["pages"] = sorted(pages, key=lambda p: p["on"])


def display_words(plan: dict, words: list[dict]) -> list[dict]:
    """Words as the renderer shows them: names masked, word_fixes applied (caption_fixes come later)."""
    nm = plan.get("names_masked", {})
    wf = {**house_trim.WORD_FIXES, **plan.get("word_fixes", {})}
    return [dict(x, w=wf.get(x["w"], x["w"])) for x in house_trim.drop_masked(words, nm)]   # mirrors house_longform


def page_words(spans, dwords) -> list[str]:
    """house_longform report_words: the words read in each span, joined with commas across spans."""
    out: list[dict] = []
    for a, b in spans:
        part = [dict(x) for x in dwords if a <= x["t"] < b]
        if out and part:
            out[-1]["w"] = out[-1]["w"].rstrip(".,") + ","
            part[0]["w"] = part[0]["w"][0].lower() + part[0]["w"][1:]
        out += part
    return [x["w"] for x in out]


def page_height(ws: list[str]) -> float | None:
    """house_longform layout_page's page height for these words (None when Courier Bold is missing)."""
    if not ws:
        return 300.0
    txt = list(ws)
    txt[0] = "..." + txt[0][0].upper() + txt[0][1:]
    txt[-1] = txt[-1].rstrip(".,") + "..."
    sp = text_w("courbd", 38, " ")
    if sp is None:
        return None
    x, y = 50.0, 200.0
    for t in txt:
        wl = text_w("courbd", 38, t)
        if x + wl > PAGE_W - 50:
            x, y = 50.0, y + 60
        x += wl + sp
    return y + 60 + 70


def fix_pages(plan: dict, words: list[dict], n: Notes):
    """A page is up only around what is read (1 s either side), and must fit the frame: a page too tall for its
    readings is split into one page per reading; a single reading that still does not fit is a blocker."""
    dwords = display_words(plan, words)
    out = []
    for p in plan.get("pages", []):
        on, off = max(p["on"], p["spans"][0][0] - 1.0), min(p["off"], p["spans"][-1][1] + 1.0)
        if on - p["on"] > 0.5 or p["off"] - off > 0.5:
            n.changes.append(f"page {p['title']!r} {p['on']}-{p['off']} -> {on:.1f}-{off:.1f} (up only while it is read)")
        parts = [dict(p, on=round(on, 2), off=round(off, 2))]
        h = page_height(page_words(p["spans"], dwords))
        if h is not None and h > PAGE_MAX_H and len(p["spans"]) > 1:
            parts = [dict(p, on=a, off=b, spans=[[a, b]]) for a, b in p["spans"]]
            n.changes.append(f"page {p['title']!r}: its {len(p['spans'])} readings make a {h:.0f} px page (the frame "
                             f"holds {PAGE_MAX_H}); split into one page per reading")
        for q in parts:
            hq = page_height(page_words(q["spans"], dwords))
            if hq is not None and hq > PAGE_MAX_H:
                n.blockers.append(f"page {q['title']!r} reading {q['spans']} is {hq:.0f} px tall; the frame holds "
                                  f"{PAGE_MAX_H} - shorten the span")
            out.append(q)
    total = sum(q["off"] - q["on"] for q in out)
    if total > 60:
        n.warnings.append(f"report pages cover {total:.0f} s of the hearing (the footage sits in a small window meanwhile)")
    plan["pages"] = sorted(out, key=lambda q: q["on"])


def in_page(plan: dict, a: float, b: float, pad: float = PAGE_PAD) -> bool:
    return any(overlaps(a, b, p["on"] - pad, p["off"] + pad) for p in plan.get("pages", []))


def in_fullcam(plan: dict, a: float, b: float) -> bool:
    spans = plan.get("fullcam_all") or ([plan["fullcam"]] if plan.get("fullcam") else [])
    return any(overlaps(a, b, s[0], s[1]) for s in spans)


def in_defendant_off(plan: dict, a: float, b: float) -> bool:
    return any(overlaps(a, b, s[0], s[1]) for s in plan.get("defendant_off") or [])


def check_layout_breaks(plan: dict, n: Notes):
    """house_longform shows ONE full-court-camera span whole (plan "fullcam"); any other one inside the edit would
    render as tile crops of the court camera. The defendant's tile black: no react there."""
    e0, e1 = plan["edit"]
    main = plan.get("fullcam")
    for s in plan.get("fullcam_all") or []:
        if main and list(s) == list(main):
            continue
        if overlaps(e0, e1, s[0], s[1]):
            n.blockers.append(f"a second full-court-camera span {s} is inside the edit; the renderer shows only "
                              f"{main} whole - move the edit off it (or the renderer must learn several)")
    for r in plan.get("react", []):
        if in_defendant_off(plan, r[0], r[1]):
            n.warnings.append(f"react {r[:2]} overlaps the defendant's tile being black {plan['defendant_off']}")
    for r in plan.get("two_shots", []):              # the renderer shows Boyd there; a planned two-shot would be black
        if in_defendant_off(plan, r[0], r[1]):
            n.blockers.append(f"two_shot {r[:2]} overlaps the defendant's tile being black {plan['defendant_off']} - "
                              "move it off that span")


def check_cold_open_slide(plan: dict, n: Notes):
    """The cold open is cut from the finished body: a two-shot that starts sliding just before (or at) its first frame
    opens the video mid-slide with Boyd's panel squeezed (jumpsuit, 2026-09-30: two-shot 130.8, cold open 130.72).
    Such a two-shot starts 0.6 s before the cold open instead (the slide takes 0.45 s)."""
    c0, c1 = plan["cold_open"]
    for r in plan.get("two_shots", []):
        if c0 - 0.5 < r[0] <= c0 + 0.3 and r[1] > c0:
            new = round(max(plan["edit"][0], c0 - 0.6), 2)
            n.changes.append(f"two_shot {r[:2]} starts {r[0] - c0:+.2f} s from the cold open {plan['cold_open']}: "
                             f"moved to {new} so the video does not open mid-slide")
            r[0] = new
    # The hook shows both of them (Nathan 2026-10-01: "in the begginging intro it only shows the judge and not him i
    # think thats a bad opening"): a cold open no two-shot covers gets one, settled before its first frame.
    covered = any(r[0] <= c0 - 0.5 and r[1] >= c1 for r in plan.get("two_shots", []))
    a, b = round(max(plan["edit"][0], c0 - 0.6), 2), round(min(plan["edit"][1], c1 + 0.4), 2)
    # Whatever the renderer would show instead of the two faces gives way around the hook, two-shot planned or not.
    # A react (full screen on him) - the renderer drops a two-shot that touches one - keeps what is left on either
    # side (h0UH9b8ymco:11381, 2026-10-01: react 12229.6-12252.5 around the dirty-test hook opened on him only).
    for r in list(plan.get("react", [])):
        if r[0] < b and a < r[1]:
            plan["react"].remove(r)
            kept = [p for p in ([r[0], a, *r[2:]], [b, r[1], *r[2:]]) if p[1] - p[0] >= 2.0]
            plan["react"].extend(kept)
            n.changes.append(f"react {r[:2]} gives way to the cold open's two-shot [{a}, {b}]: "
                             f"now {[p[:2] for p in kept] or 'dropped'}")
    plan.get("react", []).sort()
    # A report page wins over a two-shot in the renderer: the page splits around the hook, its readings before and
    # after kept (8BpyYIAS6b8:2532, 2026-10-01: the cocaine hook opened on the RESTITUTION CLAIMS page, Boyd small).
    for p in list(plan.get("pages", [])):
        # COLD_PAGE_GAP: the page's fade and the two-shot's 0.45 s slide must not meet (at a 0.6 s gap the
        # renderer's QC refused 4 frames of "page x divider", 8BpyYIAS6b8:2532)
        if p["on"] < b + COLD_PAGE_GAP - 1e-6 and a - COLD_PAGE_GAP + 1e-6 < p["off"]:  # touching edges are clear
            plan["pages"].remove(p)
            before = [s for s in p["spans"] if s[1] <= a - COLD_PAGE_GAP]
            after = [s for s in p["spans"] if s[0] >= b + COLD_PAGE_GAP]
            parts = ([dict(p, off=round(min(p["off"], a - COLD_PAGE_GAP), 2), spans=before)] if before else []) + \
                    ([dict(p, on=round(max(p["on"], b + COLD_PAGE_GAP), 2), spans=after,
                           subtitle=f"{p.get('subtitle') or 'As read by the Court'} (continued)")] if after else [])
            plan["pages"].extend(parts)
            n.changes.append(f"page {p['title']!r} {p['on']}-{p['off']} gives way to the cold open's two-shot "
                             f"[{a}, {b}]: now {[(q['on'], q['off']) for q in parts] or 'dropped'}")
    plan.get("pages", []).sort(key=lambda q: q["on"])
    if not covered:
        for r in [r for r in plan.get("two_shots", []) if r[0] <= b and a <= r[1]]:  # merge with any it touches
            a, b = min(a, r[0]), max(b, r[1])
            plan["two_shots"].remove(r)
        plan.setdefault("two_shots", []).append([a, b, "Hook: both faces for the cold open."])
        plan["two_shots"].sort()
        n.changes.append(f"cold open {plan['cold_open']} had no two-shot: added two_shot [{a}, {b}] so it opens on both")


def check_opening_mode(plan: dict, n: Notes):
    """A dialogue opening renders NO narrated case-file intro. The mother long-form's first render lost its intro
    that way with nothing saying so (2026-10-08). Dialogue mode needs its reason in the plan (blocker without one) and is always
    named in the plan check, so the choice is never silent."""
    opening = plan.get("opening") or {}
    if opening and (plan.get("intro") or {}).get("mugshot"):
        n.blockers.append("intro.mugshot is configured but opening.mode bypasses the entire case-file intro. "
                          "The name cue, mugshot and desk scenes will not render. Restore the requested "
                          "case-file route (remove opening) before rendering, or explicitly change the "
                          "intro request; do not silently discard it.")
    if opening.get("mode") != "dialogue":
        return
    reason = str(opening.get("reason") or "").strip()
    if len(reason.split()) < 4:
        n.blockers.append("opening.mode is 'dialogue', which renders NO narrated case-file intro, and opening.reason "
                          "does not say why - explain why this hearing needs no narration, or restore the requested "
                          "case-file intro. Audience performance remains a hypothesis without comparable dated evidence.")
    else:
        n.warnings.append(f"NO NARRATED INTRO: opening.mode is 'dialogue' - {reason}")


COLD_OPEN_RULE = "noreplay-2026-10-10"       # stamped on plans made under Nathan's no-replay decision
COLD_OPEN_CUT_WHY = "cold open not replayed (Nathan 2026-10-10)"
COLD_CUT_REACH = 5.0                         # most seconds the cut may grow to reach a sentence boundary


def cut_cold_open_from_body(plan: dict, words: list[dict], n: Notes):
    """Nathan 2026-10-10: the cold-open line is not replayed in the body. Plans stamped with COLD_OPEN_RULE get the
    cold open's span cut out of the body, widened (up to COLD_CUT_REACH s each way, inside the edit) to the sentence
    boundaries around it so no half-sentence is left dangling; the lines before and after stay. The cut is recorded
    in plan["cuts"] with COLD_OPEN_CUT_WHY. Idempotent."""
    if plan.get("cold_open_rule") != COLD_OPEN_RULE:
        return
    c0, c1 = plan["cold_open"]
    e0, e1 = plan["edit"]
    if c1 <= c0 or c0 < e0 or c1 > e1:
        return
    ws = [x for x in words if e0 <= x["t"] < e1]
    a, b = c0, c1
    first = next((i for i, x in enumerate(ws) if (x["t"] + x["e"]) / 2 >= c0), None)
    last = max((i for i, x in enumerate(ws) if (x["t"] + x["e"]) / 2 <= c1), default=None)
    if first is not None and last is not None and first <= last:
        i = first                                            # back to the sentence start
        while i > 0 and ws[i - 1]["w"][-1:] not in ".?!" and ws[first]["t"] - ws[i - 1]["t"] <= COLD_CUT_REACH:
            i -= 1
        if i == 0 or ws[i - 1]["w"][-1:] in ".?!":
            a = min(a, max(e0, ws[i - 1]["e"] if i > 0 else e0, ws[i]["t"] - 0.1))
        else:
            n.warnings.append(f"cold open cut starts mid-sentence at {c0:.1f}: no sentence start within {COLD_CUT_REACH:g} s")
        j = last                                             # forward to the sentence end
        while j + 1 < len(ws) and ws[j]["w"][-1:] not in ".?!" and ws[j + 1]["e"] - ws[last]["e"] <= COLD_CUT_REACH:
            j += 1
        if ws[j]["w"][-1:] in ".?!" or j + 1 >= len(ws):
            nxt = ws[j + 1]["t"] if j + 1 < len(ws) else e1
            b = max(b, min(e1, nxt, ws[j]["e"] + 0.2))
        else:
            n.warnings.append(f"cold open cut ends mid-sentence at {c1:.1f}: no sentence end within {COLD_CUT_REACH:g} s")
    a, b = round(a, 2), round(b, 2)
    plan["cold_open_omit"] = [a, b]            # the renderer takes the cold open first, then cuts this from the body
    cuts = [list(c) for c in plan.get("cuts", [])]
    if any(c[0] <= a and c[1] >= b for c in cuts):
        return
    hit = [c for c in cuts if c[0] < b and c[1] > a]         # overlapping cuts merge into one
    cuts = [c for c in cuts if c not in hit]
    whys = [str(c[2]) for c in hit if len(c) > 2 and c[2]]
    a2, b2 = min([a] + [c[0] for c in hit]), max([b] + [c[1] for c in hit])
    cuts.append([a2, b2, "; ".join(whys + [COLD_OPEN_CUT_WHY])])
    plan["cuts"] = sorted(cuts, key=lambda c: c[0])
    n.changes.append(f"cuts: cold open span [{a2}, {b2}] omitted from the body - {COLD_OPEN_CUT_WHY}")


def check_cold_open_replay(plan: dict, n: Notes):
    """The Short's rule (REPEAT_HOOK removed, 2026-10-09): a hook line is not played a second time. The house body
    plays the whole edit, so a cold open inside it is heard again in full unless a cut takes it out. Plans stamped
    COLD_OPEN_RULE (Nathan 2026-10-10: no replay) BLOCK on a replay; older, already-reviewed plans only warn, so their
    folders stay renderable."""
    if plan.get("cold_open_rule") == "declared_longform_preview_preserve_chronology":
        plan["preview_replay_status"] = "Declared LF preview; chronological body retains the original exchange."
        return
    c0, c1 = plan["cold_open"]
    e0, e1 = plan["edit"]
    if c1 <= c0 or c0 < e0 or c1 > e1:
        return
    left = c1 - c0 - sum(max(0.0, min(c1, b) - max(c0, a)) for a, b, *_ in plan.get("cuts", []))
    if left >= 0.9 * (c1 - c0):
        msg = (f"COLD OPEN REPLAYED: the cold open {c0:.1f}-{c1:.1f} is played again in full in the body "
               f"({left:.1f} of {c1 - c0:.1f} s, {c0 - e0:.0f} s into the edit). The Short never repeats its hook line")
        if plan.get("cold_open_rule") == COLD_OPEN_RULE:
            n.blockers.append(msg + "; Nathan decided 2026-10-10 the long-form body does not replay it - cut it from the body")
        else:
            n.warnings.append(msg + "; cut it from the body, or keep the repeat only if the hearing needs that line in context")


def _norm_line(s: str) -> str:
    return " ".join(str(s).split())


def check_cold_record(plan: dict, words: list[dict], n: Notes):
    """The stranger test on the cold open's line, as recorded in plan["opening_check"]. A missing record, a record for
    another line, a failed test or a test that could not run all BLOCK: an unrun check never passes an opening."""
    c0, c1 = plan["cold_open"]
    line = censor(text_between(words, c0, c1))
    rec = plan.get("opening_check")
    if not isinstance(rec, dict) or "pass" not in rec:
        n.blockers.append("opening has no stranger-test record - run tools/house_plan.py <house> --cold-check "
                          "(one model call on the cold-open line; the plan is not re-planned)")
    elif _norm_line(rec.get("line", "")) != _norm_line(line):
        n.blockers.append(f"the cold open changed after its stranger test (tested {str(rec.get('line'))[:80]!r}, "
                          f"now {line[:80]!r}) - run tools/house_plan.py <house> --cold-check")
    elif not rec["pass"]:
        n.blockers.append(f"opening failed the stranger test: {rec.get('missing') or rec.get('reason') or 'no reason given'}"
                          f" (line {line[:80]!r})")


def check_speaker_coverage(plan: dict, n: Notes):
    """house_longform labels every word outside speakers_words.json's range as Boyd: no auto two-shots there, and
    the defendant's or a lawyer's lines play over her shot (jumpsuit 2026-09-30: covered to 539.4, edit to 634.5).
    Lists the uncovered seconds and every caption-bearing word run there, so the reader adds react / two_shots."""
    rng = plan.get("speakers_words_range")
    if not rng:
        return
    e0, e1 = plan["edit"]
    gaps = [(e0, min(e1, rng[0])), (max(e0, rng[1]), e1)]
    gaps = [(a, b) for a, b in gaps if b - a > SPEAKER_GAP_OK]
    for a, b in gaps:
        n.warnings.append(f"REVIEW-REQUIRED: speakers_words.json covers {rng[0]:.1f}-{rng[1]:.1f}; the edit's "
                          f"{a:.1f}-{b:.1f} ({b - a:.0f} s) is labelled Boyd whoever speaks - add react / two_shots "
                          "for every line there that is not hers (see EVERY CAPTION LINE)")


def fix_overlay_times(plan: dict, n: Notes):
    """Overlays with a time sit inside the edit and never within 0.6 s of a report page (moved just past the page
    while still close to when the thing was said, else dropped)."""
    e0, e1 = plan["edit"]
    kept = []
    for o in plan["overlays"]:
        if o.get("at") is None:
            kept.append(o)
            continue
        at, dur, what = float(o["at"]), float(o["dur"]), f"{o['kind']} {o['payload'][-1]!r}"
        if not e0 <= at < e1 - MIN_DUR:
            n.dropped.append(f"{what}: at {at} is outside the edit {plan['edit']}")
            continue
        if at + dur > e1:
            dur = e1 - at
        if in_page(plan, at, at + dur):
            said = float(o.get("said_at", at))
            opts = []
            for p in plan["pages"]:
                opts.append(p["off"] + PAGE_PAD + 0.1)                       # just after the page
                opts.append(p["on"] - PAGE_PAD - 0.1 - dur)                  # or just before it
            opts = [t for t in opts if said - 0.5 <= t <= said + 8.0 and e0 <= t and t + MIN_DUR <= e1]
            moved = None
            for t in sorted(opts, key=lambda t: abs(t - at)):
                d = min(dur, e1 - t)
                while d >= MIN_DUR and in_page(plan, t, t + d):
                    d -= 0.5
                if d >= MIN_DUR:
                    moved = (t, d)
                    break
            if moved is None:
                n.dropped.append(f"{what}: overlaps a report page and there is no room beside it")
                continue
            n.changes.append(f"{what}: {at:.2f}+{dur:.1f}s -> {moved[0]:.2f}+{moved[1]:.1f}s (clear of the report page)")
            at, dur = moved
        o["at"], o["dur"] = round(at, 2), round(dur, 2)
        kept.append(o)
    plan["overlays"] = kept


# Both faces stay on screen (Nathan 2026-10-12, on the Henson pilot: "i dont like how you switch it back and fourth
# you could do it once if it makes sense but then they should always be in view at the same time"). The renderer's
# body is the two-shot whoever speaks ("shot_default": "both"); a full-screen single shot - a react span on him or a
# boyd_shots span on her - is kept at most SINGLE_MAX times per segment, and only where it makes sense: an overlay
# placed in it (a slam, brackets) or one person holding the floor (MONOLOGUE_SHARE of the words over at least
# MONOLOGUE_MIN_S). Every other one becomes a two-shot. Measured layout breaks (defendant_off / boyd_off / fullcam)
# are not planned shots and are left as prep measured them.
SINGLE_MAX = 1
MONOLOGUE_MIN_S = 8.0
MONOLOGUE_SHARE = 0.85


def normalise_shots(plan: dict, n: Notes):
    """At most SINGLE_MAX react / boyd_shots spans survive (the one that makes most sense); the rest become two-shots."""
    if plan.get("shot_default", "both") != "both":
        return                                               # a plan that asked for the old speaker-following cut
    plan["shot_default"] = "both"
    singles = [("react", r) for r in plan.get("react", [])] + [("boyd_shots", r) for r in plan.get("boyd_shots") or []]
    if not singles:
        return
    try:
        rows = load_json(repo_path(plan["speakers_words"]))
    except (KeyError, OSError, ValueError):
        rows = []
    timed = [o for o in plan.get("overlays", []) if o.get("at") is not None and o["kind"] in ("banner", "brackets",
                                                                                               "popup")]

    def why_keep(kind, r):
        a, b = r[0], r[1]
        if any(a - 0.3 <= o["at"] < b for o in timed):
            return 2, "an overlay sits on this full-screen face"
        who = "defendant" if kind == "react" else "boyd"
        ws = [x for x in rows if a <= x["t"] < b]
        if b - a >= MONOLOGUE_MIN_S and ws and sum(x.get("label") == who for x in ws) / len(ws) >= MONOLOGUE_SHARE:
            return 1, f"{who} holds the floor ({b - a:.0f} s)"
        return 0, ""

    ranked = sorted(singles, key=lambda kr: (why_keep(*kr)[0], kr[1][1] - kr[1][0]), reverse=True)
    keep = [kr for kr in ranked if why_keep(*kr)[0] > 0][:SINGLE_MAX]
    for kind, r in singles:
        if any(r is k[1] for k in keep):
            continue
        plan[kind].remove(r)
        why = r[2] if len(r) > 2 else ""
        if in_defendant_off(plan, r[0], r[1]):
            n.changes.append(f"{kind} {r[:2]} dropped: the defendant's tile is black there (the renderer shows Boyd)")
            continue
        plan.setdefault("two_shots", []).append([r[0], r[1], f"both in view (was {kind}: {why})"])
        n.changes.append(f"{kind} {r[:2]} -> two_shot: one full-screen shot per segment, both faces in view "
                         f"otherwise (Nathan 2026-10-12)")
    for kind, r in keep:
        n.warnings.append(f"the one full-screen shot: {kind} {r[:2]} ({why_keep(kind, r)[1]})")
    plan.get("two_shots", []).sort()


BRACKET_SLIDE_S = 3.5          # a bracket this soon after its line still reads as the same moment


def fix_brackets(plan: dict, n: Notes):
    """Brackets need the defendant full screen with a steady face: inside a react range (added or widened here),
    never in the Zoom full-court view, never after they leave. (The solver also crashes on brackets whose person is
    never on screen - house_longform resolve_overlays: min() of an empty sequence.)"""
    leaves = plan.get("defendant_leaves")
    kept = []
    for o in plan["overlays"]:
        if o["kind"] != "brackets":
            kept.append(o)
            continue
        a, b = o["at"], o["at"] + o["dur"]
        what = f"brackets {o['payload'][1]!r} at {a}"

        def unsteady(a, b):
            return in_fullcam(plan, a, b) or in_defendant_off(plan, a, b) or (leaves is not None and b > leaves)

        def taken(w):
            return in_page(plan, *w, pad=0.5) or any(overlaps(*w, t[0], t[1]) for t in plan["two_shots"])

        if unsteady(a, b):
            n.dropped.append(f"{what}: the defendant's face is not steady on screen there (full-court view, tile "
                             "black or gone)")
            continue
        if plan.get("shot_default", "both") == "both":       # the body is a two-shot: brackets sit in his half
            if in_page(plan, a - 0.5, b + 0.5, pad=0.5):
                n.dropped.append(f"{what}: a report page is there")
                continue
            kept.append(o)
            continue
        want = (round(a - 0.5, 2), round(b + 0.5, 2))
        if taken(want) and not any(r[0] <= a - 0.3 and b + 0.3 <= r[1] for r in plan["react"]):
            # A two-shot holds that second - most often the cold open's, which shows both faces. Just after it,
            # still within BRACKET_SLIDE_S, reads as the same moment (h0UH9b8ymco:11381, 2026-10-01: 'DIRTY' at his
            # admission sat under the hook's two-shot and the plan blocked).
            ends = [t[1] for t in plan["two_shots"] if overlaps(*want, t[0], t[1])]
            a2 = round(max(ends) + 0.5, 2) if ends else None
            w2 = (round(a2 - 0.5, 2), round(a2 + o["dur"] + 0.5, 2)) if ends else None
            if ends and a2 - a <= BRACKET_SLIDE_S and not taken(w2) and not unsteady(a2, a2 + o["dur"]):
                n.changes.append(f"{what}: a two-shot holds that second; moved to {a2}")
                o["at"], a, b, want = a2, a2, a2 + o["dur"], w2
                what = f"brackets {o['payload'][1]!r} at {a}"
            else:
                n.dropped.append(f"{what}: needs the defendant full screen but a two-shot or a page is there")
                continue
        if any(r[0] <= a - 0.3 and b + 0.3 <= r[1] for r in plan["react"]):
            kept.append(o)
            continue
        touching = [r for r in plan["react"] if overlaps(want[0], want[1], r[0], r[1])]
        if touching:
            r = touching[0]
            r[0], r[1] = min(r[0], want[0]), max(r[1], want[1])
            n.changes.append(f"react widened to {r[:2]} so {what} sits on the full-screen defendant")
        else:
            plan["react"].append([want[0], want[1], f"steady full screen for the brackets '{o['payload'][1]}'"])
            n.changes.append(f"react {list(want)} added so {what} sits on the full-screen defendant")
        kept.append(o)
    plan["react"].sort(key=lambda r: r[0])
    plan["overlays"] = kept


def _wrap2(text: str, fits) -> tuple[str, str] | None:
    ws = text.split()
    for i in range(1, len(ws)):
        l1, l2 = " ".join(ws[:i]), " ".join(ws[i:])
        if fits(l1) and fits(l2):
            return l1, l2
    return None


def fix_overlay_text(plan: dict, n: Notes):
    """Upper-case labels, censored, and short enough for the renderer's cards (measured with its fonts)."""
    kept = []
    for o in plan["overlays"]:
        p = [censor(" ".join(str(v).split())) for v in o["payload"]]
        k = o["kind"]
        if k == "popup":
            p[0] = p[0].upper()
            def fits(s):
                w = text_w("arch", 30, s, "Regular")
                return len(s) <= 38 and (w is None or w <= 630)
            if not (fits(p[1]) and fits(p[2])):
                w2 = _wrap2(f"{p[1]} {p[2]}", fits)
                if not w2:
                    n.dropped.append(f"popup {p[0]!r}: definition does not fit two lines of 38 characters")
                    continue
                n.changes.append(f"popup {p[0]!r}: definition re-wrapped to {list(w2)}")
                p[1], p[2] = w2
            tw = text_w("head", 36, p[0])
            if tw is not None and tw > 628:
                n.dropped.append(f"popup {p[0]!r}: the term is too long for the card")
                continue
        elif k == "brackets":
            p[1] = p[1].upper()
            tw = text_w("head", 50, p[1])
            if len(p[1]) > 22 or (tw is not None and tw + 56 > 640):
                n.dropped.append(f"brackets {p[1]!r}: label too long (max ~22 characters)")
                continue
        elif k == "banner" and len(p) > 1 and p[1] == "slam" and len(p[0]) > 16:
            n.dropped.append(f"banner {p[0]!r}: too long to slam (max ~16 characters)")
            continue
        elif k == "banner":
            p[0] = p[0].upper()
            tw = text_w("head", 60, p[0])
            if len(p[0]) > 30 or (tw is not None and tw + 56 > 1100):
                n.dropped.append(f"banner {p[0]!r}: too long (max ~30 characters)")
                continue
        elif k == "tag":
            p[1], p[2] = p[1].upper(), p[2].upper()
            tw = text_w("arch", 24, p[2], "SemiBold")
            if tw is not None and tw > 640:                     # never truncated: a cut fact line is a new fact
                n.blockers.append(f"defendant_tag_line {p[2]!r} is too long for the name tag ({tw:.0f} px > 640)")
        o["payload"] = p
        kept.append(o)
    plan["overlays"] = kept


def said_near(words: list[dict], text: str, t: float, before: float = 8.0, after: float = 3.0) -> tuple[bool, list[str]]:
    """True when the transcript words around t share the text's key terms (all its numbers, and two terms when it
    has four or more)."""
    near = key_terms(" ".join(x["w"] for x in words if t - before <= x["t"] <= t + after))
    have, want = set(near), key_terms(text)
    shared = sorted(set(want) & have)
    nums_ok = all(v in have for v in want if v.isdigit())
    ok = bool(shared) and nums_ok and (len(set(want)) < 4 or len(shared) >= 2)
    return ok, shared


def check_overlay_facts(plan: dict, words: list[dict], n: Notes):
    """Every pop-up term, bracket label and banner must be said in the hearing near its time; unsupported ones
    are dropped (facts rule). Every number on screen is said: a number in a pop-up's definition that is not said near
    it drops the pop-up, one in the defendant's tag line that the hearing never says is a blocker. The tag line's and
    a definition's other words are the editor's: any that the hearing never uses are listed REVIEW-REQUIRED."""
    all_text = " ".join(x["w"] for x in words)
    said_nums, said_terms = numbers_in(all_text), set(key_terms(all_text))
    kept = []
    for o in plan["overlays"]:
        k, p = o["kind"], o["payload"]
        if k == "tag":
            if p[0] == "defendant":
                ok, _ = said_near(words, p[2], (plan["span"][0] + plan["span"][1]) / 2, 1e6, 1e6)
                if not ok:
                    n.warnings.append(f"tag line {p[2]!r}: its words are not in the transcript - check it against the record")
                for num in sorted(numbers_in(p[2], lone_one=False) - said_nums):
                    n.blockers.append(f"tag line {p[2]!r}: the number {num} is never said in the hearing")
            kept.append(o)
            continue
        text = p[0] if k in ("popup", "banner") else p[1]
        t = float(o.get("said_at", o["at"]))
        ok, shared = said_near(words, text, t, before=8.0, after=6.0)
        if not ok:
            n.dropped.append(f"{k} {text!r}: not said near {t:.1f} (the transcript there does not share its words)")
            continue
        if k == "popup":
            near = numbers_in(" ".join(x["w"] for x in words if t - 30 <= x["t"] <= t + 30))
            unsaid = sorted(numbers_in(f"{p[1]} {p[2]}", lone_one=False) - near)
            if unsaid:
                n.dropped.append(f"popup {p[0]!r}: its definition shows {unsaid}, not said within 30 s of {t:.1f}")
                continue
            new = sorted(set(key_terms(f"{p[1]} {p[2]}")) - said_terms)
            if new:
                n.warnings.append(f"REVIEW-REQUIRED: popup {p[0]!r} definition \"{p[1]} {p[2]}\" - {new} are the "
                                  "editor's words, not the hearing's: check it is true to this case and implies "
                                  "nothing about the defendant the hearing does not say")
        o["support"] = shared
        kept.append(o)
    plan["overlays"] = kept


def check_scenes(intro: dict, plan: dict, n: Notes):
    """The composed intro (Nathan 2026-10-03: "id want it to make it"): playable by house_intro (the rules in
    tools/intro_scenes.py), every scene's word once in the narration and in scene order."""
    sc = scenes_of(intro)
    n.blockers.extend(scene_problems(sc, plan.get("span"), {"defendant": plan.get("defendant_off") or [],
                                                          "boyd": plan.get("boyd_off") or []}))
    # every scene's word: once in the narration, letters only, in scene order (house_intro keys each scene to it)
    toks = intro["vo_script"].split()
    low = [t.lower().strip(".,;:!?\"'()") for t in toks]
    pos = []
    for x in sc[1:]:
        k, w = x.get("kind"), str(x.get("at", "")).lower().strip(".,")
        if not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", w or "-"):
            n.blockers.append(f"intro scene {k} word {w!r} must be one plain word of letters (no digits, $ or punctuation)")
            continue
        hits = [i for i, t in enumerate(low) if t == w]
        if len(hits) != 1:
            n.blockers.append(f"intro scene {k} word {w!r} occurs {len(hits)} times in vo_script (must be exactly once)")
            continue
        raw = toks[hits[0]]
        if re.search(r"[?!:;\"()]", raw) or raw[:1] in "\"'(":
            n.blockers.append(f"intro scene {k} word {w!r} is written {raw!r}: only a trailing . or , may touch it")
            continue
        pos.append((k, hits[0]))
    if [p for _, p in pos] != sorted(p for _, p in pos) or len({p for _, p in pos}) < len(pos):
        n.blockers.append("intro scenes' words must come in the narration in scene order "
                          f"(found {[k for k, _ in sorted(pos, key=lambda kp: kp[1])]})")
    intro["_beat_pos"] = dict(pos)
    # 4. the name + age tag types on in the freeze (Nathan 2026-10-01: "always put their name and age")
    kinds = [x.get("kind") for x in sc]
    if intro.get("name_verified") and "freeze" not in kinds:
        n.blockers.append("intro has a verified name but no freeze scene - the name and age tag only appears there "
                          "(Nathan: \"always put their name and age\")")
    # 2. a replay plays over about as long as its slot in the narration (it slows to fill at most 1.5x its length)
    def word_idx(x):
        hits = [k for k, t in enumerate(low) if t == str(x.get("at", "")).lower().strip(".,")]
        return hits[0] if hits else None
    idx = [0] + [word_idx(x) for x in sc[1:]]
    for i, x in enumerate(sc):
        if x.get("kind") != "replay" or idx[i] is None:
            continue
        nxt = next((j for j in idx[i + 1:] if j is not None), len(toks))
        slot = (nxt - idx[i]) / VO_WPS
        clip = float(x.get("b", 0)) - float(x.get("a", 0))
        if slot > clip * 1.5 + 0.5:
            n.blockers.append(f"intro replay {x.get('a')}-{x.get('b')} is {clip:.1f} s but runs under ~{slot:.1f} s "
                              "of narration - lengthen it or start the next scene sooner")
    # 3. a broll (licensed stock, labelled ILLUSTRATIVE IMAGERY): a video plays at 1x and house_intro holds its last
    # frame only briefly, so its clip must cover about its slot; a broll gone in a blink is not worth its cut
    lib = None
    for i, x in enumerate(sc):
        if x.get("kind") != "broll" or idx[i] is None:
            continue
        nxt = next((j for j in idx[i + 1:] if j is not None), len(toks))
        slot = (nxt - idx[i]) / VO_WPS
        if slot < 1.5:
            n.warnings.append(f"intro broll {x.get('asset')!r} runs under only ~{slot:.1f} s of narration - start it "
                              "on an earlier word or leave the picture as it is")
        if lib is None:
            try:
                lib = broll_library()
            except (OSError, ValueError):
                lib = {}                                   # scene_problems already blocked the unreadable library
        a = lib.get(str(x.get("asset")))
        if a and a.get("kind") == "video" and a.get("usable"):
            c0, c1 = broll_clip(x, a, slot + 0.3)
            if c1 - c0 < slot - 0.5:
                n.blockers.append(f"intro broll {x.get('asset')!r} plays {c1 - c0:.1f} s of video ({c0:g}-{c1:g}) but "
                                  f"runs under ~{slot:.1f} s of narration - give it a longer src (usable "
                                  f"{a['usable'][0]:g}-{a['usable'][1]:g}) or start the next scene sooner")
    words_n = len(toks) + sum(1 for t in toks if re.search(r"\d", t))      # digits are spoken as ~2 words
    est = words_n / VO_WPS
    intro["_vo_est_s"] = round(est, 1)
    if not VO_MIN_S <= est <= VO_MAX_S:
        n.warnings.append(f"vo_script is ~{est:.1f} s ({len(toks)} words at {VO_WPS} words/s) - check it still feels short")


def check_beats(intro: dict, n: Notes):
    """check_scenes on the intro alone (no footage to check replays against)."""
    check_scenes(intro, {"span": [float("-inf"), float("inf")]}, n)


def check_intro_layout(intro: dict, n: Notes):
    """The intro's papers, note and card, measured with house_intro's fonts and page sizes - the ones its scenes
    show (a composed intro without the desk needs no case file)."""
    kinds = {x.get("kind") for x in scenes_of(intro)}
    keys = [k for k, _ in intro["file_lines"]]
    if "desk" in kinds and intro["circle"] not in keys:
        n.blockers.append(f"intro circle {intro['circle']!r} is not a key in file_lines (house_intro needs it)")
    if len(intro["file_lines"]) > 18:
        n.blockers.append(f"intro file_lines has {len(intro['file_lines'])} lines; the case file paper holds 18")
    for k, t in intro["file_lines"]:
        w = text_w("mono", 32, t)
        if w is not None and w > 900:
            n.blockers.append(f"intro file line {t!r} is too wide for the case file paper ({w:.0f} px > 900)")
    paper_lines = intro.get("paper_lines") or []
    if "paper" in kinds and "z1" not in [k for k, _ in paper_lines]:
        n.blockers.append("intro paper_lines has no 'z1' line (the first highlighted quote)")
    if len(paper_lines) > 8:
        n.blockers.append(f"intro paper_lines has {len(paper_lines)} lines; the record paper holds 8")
    for k, t in paper_lines:
        w = text_w("mono", 32, t)
        if w is not None and w > 740:
            n.blockers.append(f"intro paper line {t!r} is too wide for the record paper ({w:.0f} px > 740)")
    w = text_w("monob", 36, intro["paper_title"])
    if w is not None and w > 740:
        n.blockers.append(f"intro paper_title {intro['paper_title']!r} is too wide ({w:.0f} px > 740)")
    note = intro.get("note") or ""                   # optional: no note, no sticky note on the desk
    for line in note.split("\n"):
        w = text_w("hand", 40, line)
        if w is not None and w > 300:
            n.blockers.append(f"intro note line {line!r} is too wide for the sticky note ({w:.0f} px > 300)")
    if len(note.split("\n")) > 3:
        n.blockers.append("intro note has more than 3 lines")
    card = intro_card(intro)
    if "card" not in kinds:
        pass
    elif card is None:
        n.blockers.append(f"intro card must be three lines [lead-in, big line, line under it], got {intro['card']}")
    else:
        for line, (font, size) in zip(card, (("arialb", 54), ("anton", 230), ("arialb", 48))):
            w = text_w(font, size, line)
            if w is not None and w > 1760:
                n.blockers.append(f"intro card line {line!r} is too wide for the slam card ({w:.0f} px > 1760)")
        if not card[1].strip():
            n.blockers.append("intro card's big line (card[1]) is empty")
    title = intro.get("paper_title", "")
    if re.search(r"\b(TRANSCRIPT|OFFICIAL|COURT RECORD|MINUTES)\b", title.upper()) and \
            any(k and k[0] in "zc" for k, _ in intro.get("paper_lines", [])):
        n.blockers.append(f"intro paper_title {title!r} reads as an official court record, but its quotes are our "
                          "own transcription - title it for what it is (e.g. \"FROM THE HEARING\")")


def intro_card(intro: dict) -> list[str] | None:
    """The card as house_intro draws it: [lead-in, big line, line under it]; None when it is not three lines."""
    card = [str(t) for t in intro.get("card", [])]
    return card if len(card) == 3 else None


def check_intro_sources(intro: dict, words: list[dict], plan: dict, n: Notes):
    """Every fact in the intro sits at transcript seconds whose words share its key terms; every number on the intro
    (narration, papers, note, card) is said inside some fact's window; quoted record lines are in the transcript."""
    s0, s1 = plan["span"]
    results, windows = [], []
    intro["sources"] = sources_as_list(intro)
    for src in intro["sources"]:
        a, b, fact = float(src["a"]), float(src["b"]), src["fact"]
        if not (s0 - 1 <= a <= s1 + 1 and s0 - 1 <= b <= s1 + 1 and a <= b):
            results.append((fact, a, b, False, [], "outside the transcribed span"))
            n.blockers.append(f"intro fact {fact!r} at {a}-{b} is outside the transcribed span {plan['span']}")
            continue
        near = " ".join(x["w"] for x in words if a - 2 <= x["t"] <= b + 2)
        windows.append(near)
        have, want = set(key_terms(near)), key_terms(fact)
        shared = sorted(set(want) & have)
        nums_ok = all(v in have for v in want if v.isdigit())
        ok = bool(shared) and nums_ok and (len(set(want)) < 4 or len(shared) >= 2)
        why = "" if ok else ("a number in it is not said there" if not nums_ok else "the transcript there does not share its words")
        results.append((fact, a, b, ok, shared, why))
        if not ok:
            n.blockers.append(f"intro fact {fact!r}: {why} ({a:.1f}-{b:.1f}: \"{near[:140]}\")")
        if b - a > 60:
            n.warnings.append(f"intro fact {fact!r} cites a {b - a:.0f} s window; tighten it")
    said_nums = set().union(*[numbers_in(w) for w in windows]) if windows else set()
    # a maximum said as "up to N" is never shown as a flat N ("FACING 2 YEARS" when the judge said up to two years)
    upto = set()
    for w in windows:
        tk = norm_tokens(w)
        upto |= {tk[i + 2] for i in range(len(tk) - 2) if tk[i] == "up" and tk[i + 1] == "to" and tk[i + 2].isdigit()}
    claims = [("card", " ".join(intro_card(intro) or intro["card"]))]
    claims += [("vo_script", s) for s in re.split(r"(?<=[.!?])\s+", intro["vo_script"]) if re.search(r"\bfac(e|es|ing)\b", s, re.I)]
    for where, t in claims:
        low = " ".join(norm_tokens(t, lone_one=False))
        for num in sorted(numbers_in(t, lone_one=False) & upto):
            # "STATE: 10 YEARS" / "his lawyer asks for seven" is an offer, not the maximum stated flat
            if re.search(r"\b(state|lawyer|defense|asks?|wants?|recommend\w*|offer\w*)\b", low):
                continue
            if not re.search(rf"\b(up to|as much as|max|maximum|at most) {num}\b", low):
                n.blockers.append(f"intro {where} {t!r} shows {num} flat, but the hearing says \"up to {num}\" - say up to")
    date_nums = numbers_in(intro.get("date", "").replace(",", " "))
    texts = [("vo_script", intro["vo_script"]), ("note", intro.get("note") or ""), ("card", " ".join(intro["card"]))]
    texts += [("file line", t) for _, t in intro["file_lines"]]
    texts += [("paper line", t) for _, t in intro.get("paper_lines") or []]
    for where, t in texts:
        for num in sorted(numbers_in(t, lone_one=False) - said_nums - date_nums - {"187"}):
            n.blockers.append(f"intro {where} {t!r}: the number {num} is not said in any cited fact window")
    all_terms = set(key_terms(" ".join(x["w"] for x in words)))
    for k, t in intro.get("paper_lines") or []:
        if k and k[0] in "zc" or '"' in t:
            want = key_terms(t)
            miss = [v for v in want if v not in all_terms]
            if want and len(miss) > 0.3 * len(want):
                n.blockers.append(f"intro paper line {t!r} reads as a quote but {miss} are not in the transcript")
    unsupported = set()
    src_terms = set().union(*[set(key_terms(w)) for w in windows]) if windows else set()
    labels = {_stem(w) for w in FILE_LABELS} | set(key_terms(intro.get("date", "")))
    for _, t in intro["file_lines"]:
        for v in key_terms(t):
            if v not in src_terms and v not in labels and not v.isdigit() and v not in date_nums:
                unsupported.add(v)
    if unsupported:
        n.warnings.append(f"intro file_lines words not in any cited fact window (check against the record): {sorted(unsupported)}")
    intro["_source_check"] = results


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                     "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}


def _years(s: str) -> int | None:
    s = s.lower().replace("-", " ").split()
    if not s:
        return None
    if s[0].isdigit():
        return int(s[0])
    n = _TENS.get(s[0], _ONES.get(s[0]))
    if n is not None and n >= 20 and len(s) > 1 and s[1] in _ONES:
        n += _ONES[s[1]]
    return n


def heard_defendant(words: list[dict]) -> tuple[list[str], int | None]:
    """The defendant's name as the court reads it on the record ("are you Josue Torres Ramirez?", "State of Texas
    versus ...") - candidates, longest first - and the age they give ("how old are you? 20 years old")."""
    text = " ".join(str(w["w"]) for w in words)
    # how a court actually reads a name (XiWwYFPhPn0:10206, 2026-10-04: "State v. Jacob Harris", "are you the same
    # Jacob Harris", "State your name for the record. Jacob Montreal Harris", "the defendant, Jacob N. Harris" - the
    # old "are you|versus|vs" pattern found none of them, and the previous case's name was used instead)
    nm = r"((?:[A-Z][A-Za-z'\-]+ (?:[A-Z]\. )?){1,3}[A-Z][A-Za-z'\-]+)"
    lead = (r"\b(?i:are you(?: the same)?,?(?: M[rs]s?\.)?|versus|vs?\.|state your (?:full )?name(?: for the record)?"
            r"\W+|the defendant,)")
    names = [re.sub(r" [A-Z]\. ", " ", n_) for n_ in re.findall(lead + r" *" + nm, text)]
    names = [n_ for n_ in names if n_.split()[0].lower() not in ("mr", "ms", "mrs", "who", "the", "all", "right")
             and len(n_.split()) >= 2]
    names = sorted(dict.fromkeys(names), key=lambda x: -len(x.split()))
    num = (r"\d{1,2}|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|"
           r"seven|eight|nine))?|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen")
    m = re.search(r"how old are you\W+(?:i'm |i am )?(" + num + r")\b", text, re.I)  # "28." or "20 years old"
    return names, (_years(m.group(1)) if m else None)


def last_call_words(prep: dict, before_s: float, reach_s: float = 3 * 3600) -> list[dict]:
    """The docket transcript from the court's last case call before `before_s` up to it: a clip that starts
    mid-hearing has the call (and the name read with it) before its span (8BpyYIAS6b8:2532, called at 2571, span
    from 3448)."""
    vid = str(prep.get("case") or "").split(":")[0]
    p = ROOT / "work" / vid / f"{vid}.transcript.json"
    if not vid or not p.is_file():
        return []
    w = [x for x in (load_json(p).get("words") or []) if before_s - reach_s <= float(x["t"]) < before_s]
    calls = [i for i, x in enumerate(w) if str(x["w"]).lower().strip(".,") == "calling"]
    return [{"w": str(x["w"])} for x in w[calls[-1]:]] if calls else []


def find_defendant(words: list[dict], date: str) -> tuple[dict | None, str]:
    """Name + age for the intro tag (Nathan 2026-10-01: "in the beggening where it boxes their face and says 'the
    defendant' on the side you should always put their name and age"): the name read on the record, its spelling
    and the age confirmed by boydclips.records.confirm_defendant. (record or None, why not)."""
    names, age = heard_defendant(words)
    if not names:
        return None, "no name read on the record (\"are you ...\" / \"versus ...\") in the span"
    try:
        day = dt.datetime.strptime(date, "%B %d, %Y").date()
    except ValueError:
        return None, f"no hearing date ({date!r}) to compute the age"
    from boydclips import records
    # the call often reads the name twice, each time partly ("versus Jacob Christian delion", "are you Jacob
    # Delon"): the pieces together find the record; confirm_defendant still needs every word in one person
    merged = " ".join(dict.fromkeys(w for n in names[:4] for w in n.split()))
    try:
        for heard in ([merged] if len(names) > 1 else []) + names[:4]:
            rec = records.confirm_defendant(heard, day, age, hearing_text=" ".join(str(w["w"]) for w in words))
            if rec:
                return {**rec, "heard": heard, "age_heard": age}, ""
    except Exception as exc:  # noqa: BLE001 - the county site is down or walled: the tag waits for a person
        return None, f"records lookup failed ({type(exc).__name__}: {exc})"[:300]
    return None, (f"no single jail record matches {names[:4]}" + (f" at age {age}" if age is not None else "")
                  + " - check the spelling by hand")


def check_intro_name(intro: dict, n: Notes):
    """The tag shows a real name only when name_verified is true, with the record that proves the spelling:
    intro.name_record {"name", "source"} (written by the planner from house_prep's find_defendant lookup, or by hand)."""
    if not intro.get("name_verified"):
        n.warnings.append("REVIEW-REQUIRED: the intro tag says THE DEFENDANT, not the name and age ("
                          f"{intro.get('name_lookup') or 'no name record'}) - add intro.name, age, name_verified and "
                          "name_record {name, source} once the spelling is checked")
        return
    rec = intro.get("name_record") or {}
    if not isinstance(intro.get("age"), int) or not 14 <= intro["age"] <= 99:
        n.warnings.append(f"REVIEW-REQUIRED: the intro tag has the name but no age ({intro.get('age')!r})")
    if not (str(rec.get("name", "")).strip() and str(rec.get("source", "")).strip()):
        n.blockers.append("intro.name_verified is true but intro.name_record has no name + source (the record that "
                          "proves the spelling) - add it or set name_verified false")
    elif str(rec["name"]).strip().upper() != str(intro.get("name", "")).strip().upper():
        n.blockers.append(f"intro.name {intro.get('name')!r} differs from its record {rec['name']!r}")


def sources_as_list(intro: dict) -> list[dict]:
    """intro.sources in the checks' list form. The written plan keeps the spec's {fact: "a-b"} (finalize_sources);
    a hand-edited plan may hold either. Non-time values ("stream date") are not transcript windows."""
    src = intro.get("sources", [])
    if isinstance(src, list):
        return [dict(s) for s in src]
    out = []
    for fact, win in src.items():
        m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\s*", str(win))
        if m:
            out.append({"fact": fact, "a": float(m.group(1)), "b": float(m.group(2))})
    return out


def check_intro_times(intro: dict, plan: dict, n: Notes):
    """The background clip needs ~intro length + 1 s of footage of the defendant at the podium; stills in frame."""
    s0, s1 = plan["span"]
    leaves = plan.get("defendant_leaves")
    end = min(s1, leaves) if leaves is not None else s1
    need = 1.6 + intro.get("_vo_est_s", 17.0) + 1.4 + 1.0
    a, b = intro["bg_span"]
    a = max(a, s0)
    if a + need > end:
        a2 = max(s0, end - need)
        n.changes.append(f"intro bg_span start {intro['bg_span'][0]} -> {a2:.1f} (needs {need:.0f} s of the defendant before {end:.1f})")
        a = a2
    intro["bg_span"] = [round(a, 1), round(max(b, a + need), 1)]
    for k, lim in (("still_def", end), ("still_boyd", s1)):
        t = intro[k]
        if not s0 <= t <= lim:
            n.changes.append(f"intro {k} {t} is outside the footage it needs -> {min(max(t, s0), lim - 1):.1f}")
            intro[k] = round(min(max(t, s0), lim - 1), 1)
    for a_, b_ in plan.get("boyd_off", []):
        if a_ <= intro["still_boyd"] < b_:
            n.warnings.append(f"intro still_boyd {intro['still_boyd']} is while Boyd's tile is black")


def normalise_names(plan: dict, words: list[dict], n: Notes):
    """names_masked as the renderer needs it: exact transcript spellings (it compares the word with . , ? ! stripped),
    possessives too, never the judge's own name."""
    nm = {}
    for k, v in plan.get("names_masked", {}).items():
        parts = [core_of(p) for p in k.split() if core_of(p)]
        for j, part in enumerate(parts):              # the renderer masks one word at a time
            if part.lower() in ALLOWED_NAMES:
                n.changes.append(f"names_masked: {part!r} removed (Judge Boyd's own name stays)")
                continue
            nm[part] = censor(v.strip()) if j == 0 else ""
    low = {k.lower(): v for k, v in nm.items()}
    prev_masked = False
    for x in words:
        core = core_of(x["w"])
        base = core[:-2] if core.lower().endswith("'s") else core
        v = low.get(base.lower())
        if v is not None and core not in nm:
            nm[core] = (v + core[len(base):]) if v else ""
        if prev_masked and core.lower() in ("jr", "sr", "ii", "iii", "iv") and core not in nm:
            nm[core] = ""                              # "Roberto Avalos Jr." -> "[co-defendant]."
            n.changes.append(f"names_masked: {core!r} after a masked name dropped too")
        prev_masked = core in nm
    plan["names_masked"] = nm


def name_terms(plan: dict, extra: set[str]) -> set[str]:
    terms = {k.lower() for k in plan.get("names_masked", {}) if len(k) >= 3} | set(extra)
    terms = {t[:-2] if t.endswith("'s") else t for t in terms}
    return {t for t in terms if t not in ALLOWED_NAMES and t not in STOP}


def defendant_line(prep: dict) -> str:
    """The prompt's DEFENDANT line: the records-verified name (and age) the narration says, or why there is none."""
    rec = prep.get("name_record") or {}
    if rec.get("name") and rec.get("source"):
        return f"{rec['name']}" + (f", age {rec['age']}" if rec.get("age") else "") + " (records-verified)"
    return f"no verified name ({prep.get('name_lookup') or 'not looked up'}) - say 'a man' / 'a woman'"


def verified_name_terms(intro: dict) -> set[str]:
    """The words of the records-verified defendant name: the only name the narration may (and must) say."""
    if not intro.get("name_verified"):
        return set()
    return {w.strip(".,").lower() for w in str(intro.get("name") or "").split() if len(w.strip(".,")) > 1}


def check_names(plan: dict, terms: set[str], n: Notes):
    """No defendant or third-party name in any on-screen text (overlays dropped, page titles and intro blocked)."""
    def hits(text):
        return sorted(t for t in terms if has_word(text, t))
    kept = []
    for o in plan["overlays"]:
        h = hits(" ".join(o["payload"][1:] if o["kind"] in ("tag", "brackets") else o["payload"]))
        if h:
            n.dropped.append(f"{o['kind']} {o['payload']}: shows a name ({h})")
            continue
        kept.append(o)
    plan["overlays"] = kept
    for p in plan.get("pages", []):
        h = hits(p["title"] + " " + p.get("subtitle", ""))
        if h:
            n.blockers.append(f"page title {p['title']!r} shows a name ({h})")
    it = plan["intro"]
    texts = [it["vo_script"], it.get("note") or "", it["paper_title"], *(intro_card(it) or it["card"]),
             *[t for _, t in it["file_lines"]], *[t for _, t in it.get("paper_lines") or []]]
    own = verified_name_terms(it)
    for i_, t in enumerate(texts):
        h = hits(t)
        if i_ == 0:                                       # the narration may say the verified defendant name, only
            h = [x for x in h if x.lower() not in own]
        if h:
            n.blockers.append(f"intro text {t!r} shows a name ({h}); names appear only on a record-verified tag")
    if own and not any(has_word(it["vo_script"], w_) for w_ in own):
        # Nathan 2026-10-04: "the voice should always say the persons actual name"
        n.blockers.append(f"the narration does not say the defendant's name ({it.get('name')}); say it in the first "
                          "sentence")
    for a, b, t in plan.get("caption_fixes", []):
        if hits(t):
            n.blockers.append(f"caption fix {a}-{b} {t!r} shows a name")


def censor_plan(plan: dict, words: list[dict], n: Notes):
    """Profanity stays in the audio and is censored in every text: overlays, pages, intro, caption fixes and, via
    word_fixes, every profane word the transcript captions."""
    it = plan["intro"]
    for key in ("vo_script", "note", "paper_title"):
        if key in it:
            it[key] = censor(it[key])
    it["card"] = [censor(t) for t in it["card"]]
    it["file_lines"] = [[k, censor(t)] for k, t in it["file_lines"]]
    it["paper_lines"] = [[k, censor(t)] for k, t in it.get("paper_lines") or []]
    for p in plan.get("pages", []):
        p["title"], p["subtitle"] = censor(p["title"]), censor(p.get("subtitle", ""))
    plan["caption_fixes"] = [[a, b, censor(t)] for a, b, t in plan.get("caption_fixes", [])]
    wf = {k: censor(v) for k, v in plan.get("word_fixes", {}).items()}
    for x in words:
        c = censor(x["w"])
        if c != x["w"] and x["w"] not in wf:
            wf[x["w"]] = c
            n.changes.append(f"word_fixes: {x['w']!r} -> {c!r} (profanity censored in captions)")
    plan["word_fixes"] = wf


def check_word_fixes(plan: dict, words: list[dict], terms: set[str], n: Notes):
    """word_fixes keys are exact transcript tokens (the renderer swaps whole tokens everywhere). The brain sometimes
    copies the transcript's low-confidence mark "(?)" into the key; that is stripped. Every occurrence a fix hits in
    the edit is listed, so a one-off fix that also rewrites a correct word elsewhere is visible."""
    tokens = {x["w"] for x in words}
    e0, e1 = plan["edit"]
    wf = {}
    for k, v in plan.get("word_fixes", {}).items():
        k2 = k.replace("(?)", "").strip()
        if k2 != k:
            n.changes.append(f"word_fixes {k!r}: the transcript's (?) mark removed from the key")
        k = k2
        if k not in tokens:
            n.dropped.append(f"word_fixes {k!r} -> {v!r}: that token is not in the transcript")
            continue
        if any(has_word(v, t) for t in terms):
            n.dropped.append(f"word_fixes {k!r} -> {v!r}: introduces a name")
            continue
        hits = [x["t"] for x in words if x["w"] == k and e0 <= x["t"] < e1]
        if len(hits) > 1:
            n.warnings.append(f"word_fixes {k!r} -> {v!r} rewrites {len(hits)} words, at {[round(t, 1) for t in hits]} "
                              "- check each one was misheard")
        wf[k] = v
    plan["word_fixes"] = wf


def unmasked_names(plan: dict, words: list[dict], given: set[str]) -> list[str]:
    """Capitalised given names in the edit's captions that names_masked does not cover (for the reader)."""
    e0, e1 = plan["edit"]
    nm = plan.get("names_masked", {})
    out = []
    for x in words:
        core = core_of(x["w"])
        base = core[:-2] if core.endswith("'s") else core
        if e0 <= x["t"] < e1 and base in given and base.lower() not in ALLOWED_NAMES and core not in nm:
            out.append(f"{base} @ {x['t']:.1f}")
    return out


def run_checks(plan: dict, words: list[dict], extra_names: set[str]) -> Notes:
    """Every deterministic check and repair, in order. Mutates plan; returns what it found and did."""
    n = Notes()
    snap_edit(plan, words, n)
    fix_cold_open(plan, words, n)
    fix_ranges(plan, n)
    check_layout_breaks(plan, n)
    cut_cold_open_from_body(plan, words, n)
    check_cold_open_slide(plan, n)
    check_opening_mode(plan, n)
    check_cold_open_replay(plan, n)
    check_speaker_coverage(plan, n)
    normalise_names(plan, words, n)
    fix_pages(plan, words, n)
    terms = name_terms(plan, extra_names)
    censor_plan(plan, words, n)
    check_word_fixes(plan, words, terms, n)
    fix_overlay_text(plan, n)
    fix_overlay_times(plan, n)
    check_overlay_facts(plan, words, n)
    cap_banners(plan, n)
    fix_brackets(plan, n)
    normalise_shots(plan, n)
    check_names(plan, terms, n)
    from boydclips.source_selection import require_house_plan,SelectionHold
    from boydclips.creative_direction import current
    try:
        plan["source_selection_check"] = require_house_plan(plan,current())
    except SelectionHold as exc:
        n.blockers.append("source selection: " + str(exc))
    if (plan.get("opening") or {}).get("mode") == "dialogue":
        return n  # No absent narration/card may be resurrected or linted as mandatory.
    it = plan["intro"]
    check_scenes(it, plan, n)
    check_intro_layout(it, n)
    check_intro_sources(it, words, plan, n)
    check_intro_times(it, plan, n)
    check_intro_name(it, n)
    check_narration(it, plan, words, n)
    return n


def check_narration(intro: dict, plan: dict, words: list[dict], n: Notes):
    """The narration brief's deterministic checks (src/boydclips/narration_brief.py, Nathan 2026-10-12: "the script
    writer ... its not intelligent at all ... fix that so its consisatnt"): calls to action, stock lines, court words,
    the picture instead of the meaning, a second mystery, a bare date ending, the deed and the stakes from
    intro.record_sheet, and no word-for-word repeat of the cold open. Blockers here; check_existing lists them as
    REVIEW-REQUIRED instead, because the hard stop is the voice take (house_intro / narrated_open refuse to voice a
    script that fails them)."""
    if (plan.get("opening") or {}).get("mode") == "dialogue":
        return
    co = plan.get("cold_open") or {}
    a, b = (co.get("a"), co.get("b")) if isinstance(co, dict) else (list(co) + [None, None])[:2]
    cold = text_between(words, float(a), float(b)) if a is not None and b is not None else ""
    blockers, warnings = narration_lint(intro.get("vo_script", ""), card=intro_card(intro) or intro.get("card") or [],
                                        cold_open=cold, sheet=intro.get("record_sheet"))
    n.blockers.extend(blockers)
    n.warnings.extend(warnings)


# ============================================================ brain call 1: the plan

def _obj(props: dict, req=None) -> dict:
    return {"type": "object", "properties": props, "required": list(req or props), "additionalProperties": False}


NUM, STR = {"type": "number"}, {"type": "string"}


def _arr(item):
    return {"type": "array", "items": item}


_SPAN = _obj({"a": NUM, "b": NUM, "why": STR})
PLAN_SCHEMA = _obj({
    "story": _arr(_obj({"beat": {"type": "string", "enum": ["hook", "stakes", "build", "climax", "resolution"]},
                        "a": NUM, "b": NUM, "what": STR})),
    "edit": _SPAN, "cuts": _arr(_SPAN), "cold_open": _SPAN, "react": _arr(_SPAN), "two_shots": _arr(_SPAN),
    "pushes": _arr(_SPAN), "punches": _arr(_SPAN), "replays": _arr(_SPAN),
    "defendant_leaves": NUM,
    "pages": _arr(_obj({"on": NUM, "off": NUM, "spans": _arr(_obj({"a": NUM, "b": NUM})), "title": STR,
                        "subtitle": STR, "why": STR})),
    "defendant_tag_line": STR,
    "brackets": _arr(_obj({"at": NUM, "dur": NUM, "label": STR, "said_at": NUM, "why": STR})),
    "popups": _arr(_obj({"at": NUM, "dur": NUM, "term": STR, "line1": STR, "line2": STR, "said_at": NUM, "why": STR})),
    "banners": _arr(_obj({"at": NUM, "dur": NUM, "text": STR, "style": {"type": "string", "enum": ["typed", "slam"]},
                          "said_at": NUM, "why": STR})),
    "names_masked": _arr(_obj({"name": STR, "replacement": STR})),
    "word_fixes": _arr(_obj({"heard": STR, "said": STR, "why": STR})),
    "intro": _obj({
        "vo_script": STR,
        "scenes": _arr(_obj({"kind": {"type": "string", "enum": list(SCENE_KINDS)}, "at": STR, "a": NUM, "b": NUM,
                             "tile": {"type": "string", "enum": ["defendant", "boyd"]},
                             "asset": STR, "src": _arr(NUM), "why": STR})),
        "file_lines": _arr(_obj({"key": STR, "text": STR})),
        "circle": STR, "paper_title": STR,
        "paper_lines": _arr(_obj({"key": STR, "text": STR})),
        "note": STR, "card": _arr(STR),              # three lines; check_intro_layout blocks any other count
        "bg_span": _obj({"a": NUM, "b": NUM}), "still_def": NUM, "still_boyd": NUM,
        "sources": _arr(_obj({"fact": STR, "a": NUM, "b": NUM})),
        "record_sheet": _obj({k: STR for k in ("deed", "history", "turn", "today", "stakes", "human",
                                                "cold_open_says", "first_line")}),
    }),
}, req=["story", "edit", "cold_open", "react", "two_shots", "pushes", "punches", "replays", "defendant_leaves", "pages", "defendant_tag_line",
        "brackets", "popups", "banners", "names_masked", "word_fixes"])      # "cuts" and inactive "intro" are optional
PLAN_SCHEMA["properties"]["opening"] = OPENING_SCHEMA
# Existing alternate-opening plans remain readable. New case-file plans omit
# this override; requiring it forced the renderer to bypass their intro scenes.


def spec_rules() -> str:
    """The standing rules and renderer constraints from spec/HOUSE_EDIT.md (not its schema example)."""
    text = SPEC.read_text(encoding="utf-8")
    rules = re.search(r"## Standing rules.*?(?=\n## Schema)", text, re.S)
    rend = re.search(r"Renderer constraints the planner must respect.*", text, re.S)
    return "\n\n".join(m.group(0).strip() for m in (rules, rend) if m)


from boydclips.creative_direction import current as creative_direction


def _broll_catalog_text() -> str:
    """The licensed B-roll catalog for the planner (id, kind, what it shows); braces doubled for PLAN_SYSTEM.format."""
    try:
        text = broll_catalog(broll_library()) or "  (empty: use no broll)"
    except (OSError, ValueError) as exc:
        text = f"  (unreadable: {type(exc).__name__}; use no broll)"
    return "\n".join("    " + line.strip() for line in text.splitlines()).replace("{", "{{").replace("}", "}}")

PLAN_SYSTEM = creative_direction() + "\n\n" + """LONG-FORM OPENING: choose from this hearing's complete exchanges.
Use opening.mode='dialogue' when the source itself makes the goal, disagreement and stakes clear; intro may then
be omitted. A sourced context label may explain the situation without replacing a speaker's argument. Any speaker
may open. Use the case-file narration route only when it adds necessary clarity; then supply intro and follow the
narration/source checks below. Do not add narration, cards, a minimum duration, or a stock setup merely to fill a
schema. Preserve an explicitly approved component in a bounded revision. An explicitly requested mugshot/name
component cannot silently disappear into an alternate opening. Existing narrated alternate openings keep their
source-checked script in intro.vo_script as well as opening.script.

You are the editor of Texas Trial Tracker, a YouTube channel that turns Judge Stephanie Boyd's
Zoom-streamed hearings (187th District Court, Bexar County, Texas) into documentary-style long-form videos. You plan ONE
case from its own case file and its own transcript. There is no template and no example to copy: every choice comes
from this case's story.

Before choosing the opening, compare the transcript's strongest exchanges with any VERIFIED VISUAL MOMENTS in
this case file. A documented expression, movement or interaction can make an exchange more compelling than an
offense-summary line. Consider those observations together with the actual dialogue and surrounding context;
neither a ranked line nor a visual event automatically wins. Transcript words establish what was said; source
images/video establish what was visible. Do not turn contact into a claim of arrest or invent speech from a frame.
When a chosen hook depends on visible action, keep that action inside the selected source span and visible in the
shot. Do not obscure it with a close-up, page or overlay. If the available framing cannot show it, flag the limitation
for review rather than claiming the action is shown. This changes selection, not the accepted caption or brand style.

HOW TO THINK (Nathan 2026-10-03: "be the pro editor that edits based off knowing this like the back of their hand",
"sometimes it doesn't always fit perfect with the template"): you are a professional editor in this niche, not a
form filler. Read the whole hearing first and know the story - who this is, what they did, the turn, the payoff.
Then edit THIS hearing: decide where a stranger would get bored or confused and what fixes it there (cut it, hold a
face, show both faces, push in, explain a term, show what is being read, mark the proof, state the stakes - or do
nothing because the moment carries itself). Every move has a reason in this story; a move with no reason is
clutter. The tools below are a toolbox, not a checklist: no field has to be used, and the counts given are
legibility limits, not targets. Real court footage, readable captions and the channel identity remain consistent;
the opening/context devices are chosen for this story.

THE AVAILABLE PARTS (use only the components this story needs):
1. Cold open: 3-10 s cut from the hearing - the moment that makes a stranger need to know what happens. Often the
   climax line, but not always: sometimes the best hook is a question or a reaction, and the climax is saved.
2. Channel sting.
3. Optional case-file intro: a calm documentary narrator only when selected. The narration validator applies to
   that route, not dialogue openings. Give each sentence a context/stakes job; do not pad an intro or hearing.
4. The hearing from edit.a to edit.b, in order. Silences over 1 s are trimmed automatically. Both faces stay on
   screen the whole way: the body is a two-shot (the defendant and Boyd side by side, each on the side that faces the
   other, measured per courtroom) whoever speaks - Nathan 2026-10-12: "i dont like how you switch it back and fourth
   you could do it once if it makes sense but then they should always be in view at the same time". You add at most
   ONE full-screen react, push-ins on it, report pages, cuts and overlays.
   END where the story ends: the beat that lands (the ruling and the reaction to it), not leftover procedure.
5. Outro: "Do you agree with Judge Boyd?" (Nathan asked for it; it is the comment prompt).

RULES (spec/HOUSE_EDIT.md - binding):
{rules}

HOW TO FILL EACH FIELD. All times are SOURCE seconds exactly as printed in the transcript. Every "why" names the story
beat the choice serves, in a few plain words.
- story: the beats in order - hook, stakes, build (one or more), climax, resolution - each with its source seconds and
  one plain sentence of what happens. Every overlay and page must serve one of these beats; add nothing decorative.
- edit: the story's first and last second. The hearing plays continuously in between, so a is where the story starts
  (standard plea admonishments, waivers, exhibit pauses and scheduling at the start may be left out) and b is after
  the resolution. Both must be inside the transcript.
- cuts: optional - a stretch inside edit that only repeats what was already shown or is pure paperwork (e.g. the
  same conditions read again for a second case, cause numbers) may be left out; otherwise the hearing plays in order.
  A long list read aloud (every missed month, every item, every condition) is repetition once the viewer has the
  point: keep its start, its end and the answer to it, and let a report page show the whole list - do not make the
  viewer sit through the full recital. Likewise a rambling, half-finished explanation that never lands may be trimmed
  to the part the next exchange depends on. A cut never removes context the viewer needs or changes what someone
  meant; real court still plays as real court (Nathan: "you cut out too much ... it's supposed to be real court
  still") - trim repetition, never the confrontation. Once the sentence lands, the story ends on his reaction and the
  goodbye: conditions read after it that raise a subject the video never explained (no contact with a named person,
  with minors, a program request, jail credit, appeal rights) are cut - they make a stranger ask a question the video
  will not answer (the watch-back flagged it three times on the first real run).
- cold_open: 3-10 s inside edit, a complete line or two (start at a sentence start, end at a sentence end). It must
  leave a question OPEN: tension that the hearing has not resolved yet (a confrontation, a threat, a line that makes
  you ask "what did he do?" or "what is she going to do?"). An exchange that answers itself inside the clip (an
  apology and a polite reply, a question and its full answer) closes the question before the video starts.
- react: at most ONE per video, and only when it truly makes sense to drop Boyd's face: the one moment his face
  alone carries the story (the ruling landing on him, with the banner beside it) or a long stretch where he holds the
  floor. 3-30 s. Usually [] - the two-shot already shows his reaction. Any extra is turned into a two-shot.
- two_shots: the body is already a two-shot; list a range only to mark a moment (the hook line), 4-25 s, optional.
- pushes: slow push-ins (an 8 % zoom over the range) on the one full-screen react (a two-shot does not zoom), 5-30 s each, where tension
  builds and you want the viewer leaning in - usually the climax, sometimes also the admission. Not overlapping,
  0-3 ([] for none); too many and none of them land.
- punches: fast punch-ins (a 12 % zoom that snaps in in 0.2 s) on a full-screen face for the beat that hits - the
  admission, the look, the one word - 0.8-6 s each, 0-4, never during a push-in. A push builds; a punch hits.
- replays: a moment shown AGAIN right after it plays - a quick rewind, then the moment, tagged REPLAY - for the line
  a viewer will want to hear twice (the contradiction, the jaw-dropper). 2-8 s each, inside the edit, not cut,
  0-2, at least 10 s apart. It is a repeat, so only when the moment earns it; most hearings need none. Not for a line
  that is already plain and lands the first time (a punch-in does that job), and never in the run-up to the ruling,
  where it stalls the momentum the confrontation built.
- defendant_leaves: the source second the defendant is walked out of frame (from the case file's observations), -1 if
  they never leave.
- pages: a report page shows the words the judge (or a lawyer) READS from a record - conditions, plea terms, a report -
  as a document whose words highlight as they are spoken. Only where a record is read aloud; 0-2 pages; spans = the
  reading's time ranges; title = the record's plain name in capitals; subtitle e.g. "As read by the Court".
- defendant_tag_line: the fact line under "THE DEFENDANT" on their name tag: capitals, <= 32 characters, said in the
  hearing (usually the charge in plain words).
- brackets: red corner brackets around the defendant's face with a short capital label (<= 20 characters) at the
  moment that proves a beat (an admission, a number they say). His face must be still (not walking or leaning into
  the camera); it sits in his half of the two-shot, never across a page. 0-2. said_at = when the label's words are
  said.
- popups: a LEGAL TERM card for a term said in the hearing that an ordinary viewer would not know: term in capitals,
  a plain-words explanation in two lines of <= 38 characters each, true to how the term is used in this case, and
  never revealing anything the hearing has not shown yet at that moment (no spoilers of the outcome). at = just
  after the term is said, dur 3.5-5 s, never within 1 s of a report page. 0-3. said_at = when the term is said.
- banners: a red line that states a stakes or outcome fact at the moment it lands - what the State asks for, what the
  defendant faces, the ruling - so a viewer who half-heard it still gets it. Capitals, <= 24 characters, said in the
  hearing (a maximum stays "UP TO N", a warning stays conditional). 0-2. said_at = when it is said.
  style: "typed" (types on, a light boom) or "slam" (big red line slammed in with a shake and a heavy boom, <= 16
  characters) - slam the one line that lands hardest (usually the sentence), type the rest.
- names_masked: EVERY person's name said in the transcript except Judge Stephanie Boyd - the defendant, co-defendants,
  partners, relatives, friends, victims, named lawyers or officers. One entry per word, spelled exactly as the
  transcript spells it (first and last names separately). replacement: "" to drop the word, or a placeholder in square
  brackets like "[his name]", "[co-defendant]", "[her son]" where dropping it would break the sentence.
- word_fixes: a whole-word caption correction applied everywhere (heard -> said), only when the transcript plainly
  mishears a recurring term (a program, a place). heard = the exact token including its punctuation. Usually empty.
- intro: the case-file intro, COMPOSED BY YOU for this case from scenes (Nathan 2026-10-03: "is that still a
  template?? id want it to make it"). The narrator reads vo_script; the scenes play under it, each starting on a word
  of the narration. Pick the scenes this story needs and their order - do not default to the same intro every time:
  - live: the defendant's live tile with a REC viewfinder, the date and the court's name.
  - replay: a 1.5-8 s moment from the hearing (a = start, b = end, source seconds; tile = defendant or boyd) playing
    silently under the narration with a REPLAY marker - the reaction, the admission, the judge's look - when seeing it
    says more than a paper would. Never the moment the cold open already showed; 0-2.
  - freeze: the live frame freezes on the defendant's face and their name tag types on (must come right after live).
  - desk: an evidence desk; the CASE FILE paper (file_lines) with the line whose key = circle circled as the voice
    says it; an optional sticky note (note).
  - paper: the camera moves across the desk to a second paper titled paper_title (paper_lines): lines z1+z2
    highlight, then c1+c2 (must come right after desk).
  - card: a slam card ending the intro - card[0] small lead-in / card[1] huge red / card[2] (must be last).
  - broll: licensed stock imagery from the B-ROLL LIBRARY below (asset = its id), filling the screen under the
    narration, always labelled ILLUSTRATIVE IMAGERY. Use it where the existing picture would hold one still too long
    (roughly over 6 s on the frozen face or one paper) while the narration describes something the hearing's footage
    cannot show - the car, the child, the night, the place. Pick the asset whose content matches the words being
    said and start it on that word; the timing is chosen for this story, never a fixed second. It is illustrative,
    never presented as footage of the case. Do not use it where the footage or a paper itself carries the moment, or
    when no asset fits the words. 0-""" + str(MAX_BROLL) + """, never the first scene. src: [start, end] seconds of a
    video asset (inside its usable range and about as long as the narration it plays under - it plays at 1x), or []
    for a photo or to start a video at its default point.
""" + "    B-ROLL LIBRARY (config/broll_library.json; id (kind): what it shows):\n" + _broll_catalog_text() + """
  The classic order (live, freeze, desk, paper, card) is one choice, not the default. A strong reaction can replace a
  paper; a story told by what was said may skip the desk; a quiet case may need no card.
  - record_sheet: deed, history, turn, today, stakes, human, cold_open_says, first_line - filled FIRST, as the
    NARRATION brief at the end of these instructions says, each one plain line ending in its source window.
  - vo_script: written from record_sheet by the NARRATION brief at the end of these instructions (the only narration
    brief; the checks hold it to it). It SAYS THE DEFENDANT'S NAME - the records-verified name given above the case
    file ("DEFENDANT:"), first and last name, in the first sentence (Nathan 2026-10-04: "the voice should always say
    the persons actual name") - and no other person's name except Judge Boyd; only when no verified name is given
    does it say "a man" / "a woman"; 42-58 words. The papers are circled and highlighted as the voice says what is
    on them. Never reuse another case's sentences.
  - scenes: in play order. The first has at "" (it starts the intro); every other scene's at is one plain word from
    vo_script, used once, in spoken order, where that scene should start. a, b and tile matter only for a replay (use
    0, 0, "defendant" otherwise); asset and src only for a broll (use "" and [] otherwise); why = what this scene does
    for THIS story.
  - file_lines: capitals, <= 44 characters each, only what the hearing says; key "" on every line except the one to
    circle. (Only shown with a desk scene; give [] and circle "" without one. Same for paper_* without a paper scene
    and card without a card scene.)
  - circle: the key of the circled file line (e.g. "lvl").
  - paper_title: the record the second paper shows, capitals, <= 30 characters. When it shows quotes from the hearing
    (our own transcription) it is titled for that, e.g. "FROM THE HEARING" - never "TRANSCRIPT", "OFFICIAL" or
    "COURT RECORD", which claim an official record.
  - paper_lines: lines of <= 36 characters holding a short VERBATIM quote from the transcript split over two lines
    (keys z1, z2) and, if you want, a second one (c1, c2); any other line key "".
  - note: optional ("" for none): the plain stakes in a few words, lines of <= 12 characters separated by a newline.
  - card: [lead-in, big line, line under it], capitals, written by THE CARD in the NARRATION brief -
    lead-in <= 30 characters, big line <= 16, line under it <= 28. There is no fixed wording; write this case's.
  - bg_span: at least 25 s where the defendant stands in their tile, before they leave (the intro's live background
    and its freeze frame come from its first seconds).
  - still_def / still_boyd: a source second where the defendant / Boyd is in frame, facing the camera.
  - sources: EVERY fact in vo_script, file_lines, paper_lines, note and card -> the tight transcript window [a, b]
    (<= 30 s) where it is said; fact = the fact in a few words using the transcript's own words. Every number shown
    or spoken in the intro must be said inside one of these windows. The date comes from the stream, not a source.
""" + "\n" + NARRATION_BRIEF

PLAN_USER = """CASE {case}  -  hearing streamed {date}
Transcribed span: {s0:.1f}-{s1:.1f} source seconds.
Zoom layout breaks measured by prep (no brackets while the full court camera shows or the defendant's tile is black;
the renderer can show only ONE full-court-camera span, {fullcam_main} - keep any other one out of the edit):
  Boyd's tile black: {boyd_off}
  defendant's tile black: {defendant_off}
  full court camera: {fullcam}

DEFENDANT: {defendant}

=== CASE FILE (this case only) ===
{case_file}

=== TRANSCRIPT (faster-whisper large-v3 with case context; S### [start-end] SPEAKER: text) ===
Speaker labels are rough (from lip movement: lawyers and the prosecutor are often labelled BOYD). word(?) marks a
low-confidence word: never put it on screen or in the narration.
{transcript}
"""


# ============================================================ brain call 1b: the editor pass
# Nathan 2026-09-30: "I'm not talking about just this video I'm talking about when it runs and makes a video by
# yourself I need to make sure it's good". The draft plan is reviewed once as a whole video - judgment, not a
# checklist - before captions and placement. The editor sees the same field instructions as the planner.
EDIT_BRIEF = creative_direction() + "\n\n" + """You are the senior editor of Texas Trial Tracker. A junior editor planned a long-form video of one Judge
Stephanie Boyd hearing; you get their plan, the case file and the transcript. Before anything is rendered, watch the
video in your head the way a stranger on YouTube would - cold open, channel sting, the case-file intro with its
narration, the hearing, the outro - and make it better. The owner's words: "remember you're telling a story with your
editing", "don't just add stuff", "if you can make the video more entertaining then always go ahead and do that", and
the narration is calm documentary narration (Nathan: "the regular v4 voice and script were better").

Things a good editor notices (judge the whole video, not a checklist):
- Does the opening make you want to keep watching? The cold open and the narration should set up a question the
  hearing pays off - the cold open must not give away what the narration then teases.
  Compare the strongest source-backed alternative within the current request and renderer. In editor_notes,
  explain why a stranger cares, why the next beat earns their attention, and where this hearing pays it off.
  Comparable dated audience results can inform that judgment; without them, performance is a hypothesis.
- Does the narration follow the NARRATION brief? Read record_sheet, then the cold open, the narration and the first
  courtroom line in that order, as a stranger: do you know who this is, what they did, what the court already did,
  what is decided today and what it could cost? Is every "he/she/they/it" clear, every court word translated, and
  does the last line hand off to the first courtroom line? Rewrite it (and its scene words) if not.
- Does every overlay, page and pop-up tell you something the footage and captions don't? Cut what just repeats the
  caption on screen, explains in jargon, or decorates.
- Does the climax land clean, on a face, or is it buried under graphics?
- Does the cold open leave a question open, or does the exchange answer itself before the sting?
- Is every replay a line worth hearing twice, and none of them stalling the run-up to the ruling?
- Where does it drag? A long list read aloud, a rambling explanation that never lands, a stretch that only repeats
  what the viewer already saw (the same conditions read again for a
  second case) or is pure paperwork (cause numbers, appeal forms) can be left out with "cuts". Otherwise the hearing
  plays in order - it is real court, not a montage.
- Do the intro papers read like evidence that matters to this story, or like filler?

Every fact on screen and in the narration must still be said in the hearing (or a record) - keep the plan's sources
honest when you change something. Return the whole revised plan in the same shape, and in "editor_notes" say in a few
plain sentences what you changed and why. If the plan is already good, change little."""

# ============================================================ brain call 1c: the revision after the watch-back
# Nathan 2026-10-03: "be the pro editer". tools/house_watch.py watches the FINISHED render as a viewer; when it says
# revise, house_plan.py --revise WATCH.json hands its notes and the plan that was rendered to the editor once.
WATCH_BRIEF = creative_direction() + "\n\n" + """THIS IS A REVISION AFTER THE WATCH-BACK. The plan below was rendered, and a senior editor watched the
finished video the way a stranger on YouTube would. Their notes are below, with the times in the finished video and
the source seconds they point at. Fix what they found with the plan's tools (edit start/end, cuts, cold open, react,
two-shots, push-ins, punch-ins, replays, pages, brackets, pop-ups, banners, the intro and its scenes). A note is evidence about the video, not an order:
if a suggested fix would break a rule or a fact, solve the problem another way or leave it and say why. Keep what
works - this is a revision, not a re-plan. In "editor_notes" say what you changed for each note, or why not."""

EDIT_SCHEMA = json.loads(json.dumps(PLAN_SCHEMA))
EDIT_SCHEMA["properties"]["editor_notes"] = STR
EDIT_SCHEMA["required"].append("editor_notes")



BRAIN_CACHE_VERSION = 2      # records before this lack the schema / backend / model identity and never match


def _sha256(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def brain_cache_identity(sys_: str, user_: str, schema: dict, backend_name: str, model: str) -> dict:
    """What a saved brain answer must have answered to be reused: the exact system + user text, the schema and the
    selected backend and model. prompt_sha256 is the hash --reuse-brain has always matched on."""
    return {"cache_version": BRAIN_CACHE_VERSION,
            "prompt_sha256": _sha256(sys_ + "\n" + user_),
            "system_sha256": _sha256(sys_), "user_sha256": _sha256(user_),
            "schema_sha256": _sha256(json.dumps(schema, sort_keys=True, ensure_ascii=False)),
            "selected_backend": str(backend_name), "selected_model": str(model)}


def brain_answer_fits(answer, schema) -> bool:
    """Apply the same structured-answer validation as the live backend before reusing an answer."""
    from boydclips.llm import validate
    return isinstance(answer, dict) and not validate(answer, schema)


def load_brain_answer(cp: Path, identity: dict, schema: dict):
    """The saved answer to exactly this request (a fresh copy, so a caller's edits never reach the file), or None:
    unreadable, unfinished, older-format or other-request records are misses, never a pass."""
    import copy
    try:
        saved = json.loads(Path(cp).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(saved, dict) or saved.get("status") != "answered":
        return None
    if any(saved.get(k) != v for k, v in identity.items()):
        return None
    answer = saved.get("answer")
    return copy.deepcopy(answer) if brain_answer_fits(answer, schema) else None


def cached_brain_call(cp: Path, label: str, sys_: str, user_: str, schema: dict, backend, backend_name: str,
                      model: str, fresh: bool = False):
    """Normal planning (2026-10-12): a retry reuses the answer saved for this exact request (system, user, schema,
    selected backend + model) instead of paying for the whole chain again; anything else calls the model.
    fresh=True (--fresh-brain) always calls. A failed call raises and writes nothing; an answer that does not fit the
    schema is returned to the caller's own checks but never saved. Returns (answer, "cache" | "model")."""
    identity = brain_cache_identity(sys_, user_, schema, backend_name, model)
    if not fresh:
        hit = load_brain_answer(cp, identity, schema)
        if hit is not None:
            return hit, "cache"
    res = backend.complete(sys_, user_, schema, label)
    if brain_answer_fits(res, schema):
        rec = {**identity, "status": "answered", "label": label, "answer": res,
               "backend": getattr(backend, "name", None), "model": getattr(backend, "model", None),
               "route": getattr(backend, "last_route", None), "fresh": bool(fresh),
               "written": dt.datetime.now().isoformat(timespec="seconds")}
        tmp = Path(cp).with_name(Path(cp).name + ".tmp")
        tmp.write_text(json.dumps(rec, indent=1), encoding="utf-8")
        tmp.replace(cp)
    return res, "model"


def brain_backend():
    from boydclips.config import load_config
    from boydclips.llm import build_backend
    cfg = load_config()
    return build_backend(cfg, log=LOG), str(cfg.get("analysis.backend")), str(cfg.get("analysis.model"))


def assemble(prep: dict, b: dict, date: str) -> dict:
    """The brain's structured answer -> EDIT_PLAN.json (spec/HOUSE_EDIT.md schema; "why" kept beside each choice)."""
    plan = {"case": prep["case"], "source": prep["source"], "offset": float(prep["offset"]),
            "source_selection": prep.get("source_selection"),
            "source_selection_artifact": prep.get("source_selection_artifact"),
            "speakers_words": prep["speakers_words"], "tiles": prep["tiles"],
            "cold_open_rule": COLD_OPEN_RULE}
    for key in ("source_contract_required", "source_contract", "source_contract_artifact", "source_words",
                "legacy_source_evidence"):
        if prep.get(key) is not None:
            plan[key] = prep[key]
    from boydclips.source_selection import require_house_plan
    from boydclips.creative_direction import current
    require_house_plan(plan, current(), evidence_only=True)
    if prep.get("source_selection"):
        plan["cold_open_rule"] = "declared_longform_preview_preserve_chronology"
    for k in ("face_priors", "face_x_limits", "boyd_off", "fullcam", "sides", "source_tiles"):
        if prep.get(k) not in (None, [], {}):
            plan[k] = prep[k]                               # sides: tools/house_facing.py (Boyd looks toward him)
    if len(prep.get("fullcam_all") or []) > 1:              # the renderer shows one; the checks know them all
        plan["fullcam_all"] = prep["fullcam_all"]
    if prep.get("defendant_off"):
        plan["defendant_off"] = prep["defendant_off"]
    if prep.get("speakers_words_range"):                    # the checks flag an edit that runs past it
        plan["speakers_words_range"] = prep["speakers_words_range"]
    plan["trim_edge_db"] = TRIM_EDGE_DB                    # cut edges never inside speech the transcript missed
    plan["span"] = [float(v) for v in prep["span"]]
    plan["story"] = [[round(s["a"], 2), round(s["b"], 2), s["beat"], s["what"]] for s in b["story"]]
    plan["edit"] = [b["edit"]["a"], b["edit"]["b"]]
    plan["edit_why"] = b["edit"]["why"]
    if b.get("cuts"):
        plan["cuts"] = [[c["a"], c["b"], c["why"]] for c in b["cuts"] if c["b"] > c["a"]]
    plan["cold_open"] = [b["cold_open"]["a"], b["cold_open"]["b"]]
    plan["cold_open_why"] = b["cold_open"]["why"]
    plan["react"] = sorted([[r["a"], r["b"], r["why"]] for r in b["react"] if r["b"] > r["a"]])
    plan["two_shots"] = sorted([[r["a"], r["b"], r["why"]] for r in b["two_shots"] if r["b"] > r["a"]])
    plan["pushes"] = sorted([[r["a"], r["b"], r["why"]] for r in b["pushes"] if r["b"] - r["a"] > 0.5])
    plan["punches"] = sorted([[r["a"], r["b"], r["why"]] for r in b.get("punches", []) if r["b"] > r["a"]])
    plan["replays"] = sorted([[r["a"], r["b"], r["why"]] for r in b.get("replays", []) if r["b"] > r["a"]])
    plan["defendant_leaves"] = None if b["defendant_leaves"] < 0 else float(b["defendant_leaves"])
    plan["pages"] = [{"on": p["on"], "off": p["off"], "spans": [[s["a"], s["b"]] for s in p["spans"]],
                      "title": p["title"], "subtitle": p["subtitle"] or "As read by the Court", "why": p["why"]}
                     for p in b["pages"]]
    ov = [{"kind": "tag", "at": None, "dur": 3.4, "payload": list(BOYD_TAG), "why": "who is judging (standard)"},
          {"kind": "tag", "at": None, "dur": 3.0, "payload": ["defendant", "THE DEFENDANT", b["defendant_tag_line"]],
           "why": "who is on trial and for what"}]
    ov += [{"kind": "brackets", "at": x["at"], "dur": x["dur"], "payload": ["defendant", x["label"]],
            "said_at": x["said_at"], "why": x["why"]} for x in b["brackets"]]
    ov += [{"kind": "popup", "at": x["at"], "dur": x["dur"], "payload": [x["term"], x["line1"], x["line2"]],
            "said_at": x["said_at"], "why": x["why"]} for x in b["popups"]]
    ov += [{"kind": "banner", "at": x["at"], "dur": x["dur"],
            "payload": [x["text"]] + (["slam"] if x.get("style") == "slam" else []), "said_at": x["said_at"],
            "why": x["why"]} for x in b["banners"]]
    plan["overlays"] = ov
    plan["caption_fixes"] = []
    plan["names_masked"] = {x["name"]: x["replacement"] for x in b["names_masked"]}
    plan["word_fixes"] = {x["heard"]: x["said"] for x in b["word_fixes"]}
    plan["word_fixes_why"] = {x["heard"]: x["why"] for x in b["word_fixes"]}
    plan["context_prompt"] = prep.get("context_prompt", "")
    it = b.get("intro")
    if it is None:
        if (b.get("opening") or {}).get("mode") != "dialogue":
            raise ValueError("choose a dialogue opening or supply a source-backed intro")
        it = {"vo_script":"","scenes":[],"file_lines":[],"circle":"","paper_title":"","paper_lines":[],
              "note":"","card":[],"bg_span":{"a":b["edit"]["a"],"b":b["edit"]["a"]},
              "still_def":b["edit"]["a"],"still_boyd":b["edit"]["a"],"sources":[]}
    if b.get("opening"):
        opening = dict(b["opening"])
        if opening.get("mode") == "narrated":
            if " ".join(opening["script"].split()) != " ".join(it["vo_script"].split()):
                raise ValueError("long-form opening narration must use the source-checked intro script")
            opening["source_evidence"] = list(it["sources"])
        plan["opening"] = opening
    rec = prep.get("name_record") or {}
    verified = bool(rec.get("name") and rec.get("source"))       # only a record-checked spelling goes on the tag
    plan["intro"] = {
        "date": date, "name": rec.get("name", "") if verified else "", "name_verified": verified,
        "age": rec.get("age") if verified else None,
        "vo_script": " ".join(it["vo_script"].split()),
        "scenes": [dict({"kind": x["kind"], "at": x["at"].strip(), "why": x["why"]},
                        **({"a": x["a"], "b": x["b"], "tile": x["tile"]} if x["kind"] == "replay" else {}),
                        **({"asset": str(x.get("asset", "")).strip()} if x["kind"] == "broll" else {}),
                        **({"src": [float(v) for v in x["src"]]}
                           if x["kind"] == "broll" and len(x.get("src") or []) == 2 else {}))
                   for x in it["scenes"]],
        # the classic keys the review and older tools read: each scene kind -> the word it lands on
        "beats": {x["kind"]: x["at"].strip() for x in it["scenes"] if x["kind"] in BEATS},
        "file_lines": [[x["key"] or None, x["text"].upper()] for x in it["file_lines"]],
        "circle": it["circle"],
        "paper_title": it["paper_title"].upper(),
        "paper_lines": [[x["key"] or None, x["text"]] for x in it["paper_lines"]],
        "note": it["note"].replace("\\n", "\n"),
        "card": [t.upper() for t in it["card"]],             # three lines; check_intro_layout blocks any other count
        "bg_span": [it["bg_span"]["a"], it["bg_span"]["b"]], "still_def": it["still_def"], "still_boyd": it["still_boyd"],
        "sources": [{"fact": s["fact"], "a": s["a"], "b": s["b"]} for s in it["sources"]],
        # the narration's record sheet (narration_brief.py): kept so --check and the voice gate re-check against it
        **({"record_sheet": dict(it["record_sheet"])} if it.get("record_sheet") else {}),
    }
    if verified:
        plan["intro"]["name_record"] = rec
    elif prep.get("name_lookup"):
        plan["intro"]["name_lookup"] = prep["name_lookup"]
    return plan


def finalize_sources(plan: dict):
    """intro.sources in the spec's shape {fact: "a-b"}; the checked detail stays in intro_sources_checked."""
    it = plan["intro"]
    it["sources_checked"] = [{"fact": f, "window": [a, b], "ok": ok, "shared_terms": sh, "problem": why}
                             for f, a, b, ok, sh, why in it.pop("_source_check", [])]
    it["sources"] = {s["fact"]: f"{s['a']:.1f}-{s['b']:.1f}" for s in it["sources"]}
    it["sources"]["date"] = "stream date"
    for k in [k for k in it if k.startswith("_")]:
        it.pop(k)


# ============================================================ the renderer's placement solver

PLACED_RE = re.compile(r"^placed (\w+)\s+(.*?)\s+(\S+)\s+\((-?\d+), (-?\d+), (-?\d+), (-?\d+)\) at\s+([\d.]+)s\s*$")
FAIL_RE = re.compile(r"^PLACEMENT FAIL \(dropped\): (\w+) (.*)$")
DUR_RE = re.compile(r"^(\d+(?:\.\d+)?) s, (\d+) segments")


def parse_plan_output(stdout: str) -> dict:
    placed, fails, dur = [], [], None
    for line in stdout.splitlines():
        m = PLACED_RE.match(line.rstrip())
        if m:
            placed.append({"kind": m.group(1), "label": m.group(2).strip(), "slot": m.group(3),
                           "rect": [int(m.group(i)) for i in range(4, 8)], "t_out": float(m.group(8))})
            continue
        m = FAIL_RE.match(line.rstrip())
        if m:
            fails.append({"kind": m.group(1), "key": m.group(2).strip()})
            continue
        m = DUR_RE.match(line)
        if m and dur is None:
            dur = float(m.group(1))
        # with cold_open_omit the "<dur> s, N segments" line is the RENDERED body (cold span still in, what
        # run_chunks splits); the caption mirror is the FINAL body, which the renderer prints on its cold-open line
        # (dead bodies -2mn6E0yv4I 2026-10-12: "renderer 1064.3 s, mirror 1056.0 s" = the 8.34 s omit span)
        m = re.search(r"\| rendered body [\d.]+ s, final body ([\d.]+) s", line)
        if m:
            dur = float(m.group(1))
    return {"placed": placed, "fails": fails, "dur": dur}


def ov_label(o: dict) -> str:
    p = o["payload"]
    return str(p[1] if o["kind"] in ("tag", "brackets") else p[0])


def match_placements(overlays: list[dict], res: dict) -> list[dict]:
    """Per overlay: {"status": placed|fail|missing, ...} from the renderer's printed lines (it prints the label for
    a placed overlay and payload[:2] for a dropped one)."""
    used_p, used_f, out = set(), set(), []
    for o in overlays:
        st = {"status": "missing"}
        for i, p in enumerate(res["placed"]):
            if i not in used_p and p["kind"] == o["kind"] and p["label"] == ov_label(o).strip():
                used_p.add(i)
                st = dict(p, status="placed")
                break
        else:
            key = repr(tuple(o["payload"][:2]))
            for i, f in enumerate(res["fails"]):
                if i not in used_f and f["kind"] == o["kind"] and f["key"] == key:
                    used_f.add(i)
                    st = {"status": "fail"}
                    break
        out.append(st)
    return out


def run_renderer(stage: str, plan: dict, check_dir: Path) -> str:
    path = check_dir / "EDIT_PLAN.check.json"
    path.write_text(json.dumps(plan, indent=1), encoding="utf-8")
    r = subprocess.run([sys.executable, str(RENDERER), stage, "--plan", str(path)], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", timeout=1800)
    if r.returncode:
        raise RendererError(f"house_longform.py {stage} exited {r.returncode}: {(r.stderr or r.stdout)[-1500:]}")
    return r.stdout


def placement_candidates(o: dict, plan: dict) -> list[tuple[float, float]]:
    """Later in 0.5 s steps up to 4 s at the planned length, then the same at 2.5 s; only times the other rules
    allow (inside the edit, clear of pages, brackets on their react range)."""
    e0, e1 = plan["edit"]
    at0, d0 = o.get("_orig", (o["at"], o["dur"]))
    if o["at"] is None:                                    # tags place themselves; only their length can change
        return [(None, d) for d in (d0 - 0.5, d0 - 1.0) if d >= MIN_DUR]
    shifts = [0.5 * k for k in range(1, int(MAX_SHIFT / 0.5) + 1)]
    cands = [(at0 + s, d0) for s in shifts]
    if d0 > MIN_DUR:
        cands += [(at0 + s, MIN_DUR) for s in [0.0] + shifts]
    ok = []
    for at, d in cands:
        if at + d > e1 or in_page(plan, at, at + d):
            continue
        if o["kind"] == "brackets" and plan.get("shot_default", "both") != "both" and \
                not any(r[0] <= at - 0.3 and at + d + 0.3 <= r[1] for r in plan["react"]):
            continue
        ok.append((round(at, 2), round(d, 2)))
    return ok


def solve_placements(plan: dict, check_dir: Path, n: Notes, max_runs: int = 40) -> tuple[list[dict], dict, int]:
    """Run the renderer's plan stage; move or shorten what it cannot place; drop what still fails, with the reason."""
    runs = 0
    tries: dict[int, list] = {}
    while True:
        out = run_renderer("plan", plan, check_dir)
        runs += 1
        res = parse_plan_output(out)
        status = match_placements(plan["overlays"], res)
        bad = [i for i, s in enumerate(status) if s["status"] != "placed"]
        if not bad or runs >= max_runs:
            break
        drop = []
        for i in bad:
            o = plan["overlays"][i]
            o.setdefault("_orig", (o["at"], o["dur"]))
            if i not in tries:
                tries[i] = placement_candidates(o, plan)
            if tries[i]:
                o["at"], o["dur"] = tries[i].pop(0)
            else:
                drop.append(i)
        for i in sorted(drop, reverse=True):
            o = plan["overlays"].pop(i)
            why = ("no position clear of faces, captions, the divider and other overlays"
                   if status[i]["status"] == "fail" else "no clean shot of that person long enough for it")
            n.dropped.append(f"{o['kind']} {o['payload']} (planned at {o['_orig'][0]}, {o['_orig'][1]} s): the "
                             f"renderer could not place it after moving it up to {MAX_SHIFT:.0f} s later and "
                             f"shortening it to {MIN_DUR} s - {why}")
            tries = {(j - 1 if j > i else j): v for j, v in tries.items() if j != i}
    for s, o in zip(status, plan["overlays"]):
        orig = o.pop("_orig", None)
        if orig and (orig[0], orig[1]) != (o["at"], o["dur"]):
            n.changes.append(f"{o['kind']} {ov_label(o)!r}: {orig[0]}+{orig[1]}s -> {o['at']}+{o['dur']}s "
                             "(the renderer could not place it where planned)")
    if any(s["status"] != "placed" for s in status):
        n.blockers.append(f"placement still failing after {runs} renderer runs: "
                          f"{[ov_label(o) for s, o in zip(status, plan['overlays']) if s['status'] != 'placed']}")
    return status, res, runs


# ============================================================ captions

def suspicious_spans(lines: list[dict], max_spans: int = 40) -> list[dict]:
    """Where the captions are most likely wrong: words under p 0.5 and repeated sentences (large-v3 invents repeats)."""
    marks = []
    for ln in lines:
        for x in ln["words"]:
            if not x.get("fix") and x.get("p", 1.0) < 0.5:
                marks.append((x["t"], x["e"], x.get("p", 1.0), f"low confidence: {x['w']}({x.get('p', 1.0):.2f})"))
    seen: dict[str, dict] = {}
    for ln in lines:
        key = " ".join(re.findall(r"[a-z0-9']+", ln["text"].lower()))
        if len(key.split()) >= 3:
            if key in seen:
                for l2 in (seen[key], ln):
                    marks.append((l2["a"], l2["words"][-1]["e"], 0.0, f"repeated line: \"{ln['text']}\""))
            else:
                seen[key] = ln
    marks.sort()
    spans = []
    for a, b, p, why in marks:
        if spans and a - spans[-1]["b"] < 1.0:
            s = spans[-1]
            s["b"] = max(s["b"], b)
            s["p"] = min(s["p"], p)
            if why not in s["why"]:
                s["why"].append(why)
        else:
            spans.append({"a": a, "b": b, "p": p, "why": [why]})
    for s in spans:
        s["a"], s["b"] = round(s["a"] - 0.3, 2), round(s["b"] + 0.3, 2)
    return sorted(sorted(spans, key=lambda s: s["p"])[:max_spans], key=lambda s: s["a"])


def relisten(spans: list[dict], source: Path, offset: float) -> None:
    """A second opinion on each suspicious span: faster-whisper medium.en, no prompt, 1 s of context each side."""
    if not spans:
        return
    import numpy as np
    from faster_whisper import WhisperModel
    model = WhisperModel("medium.en", device="cpu", compute_type="int8")
    for s in spans:
        pa, pb = s["a"] - 1.0, s["b"] + 1.0
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{pa - offset:.3f}", "-t", f"{pb - pa:.3f}",
                              "-i", str(source), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             capture_output=True).stdout
        audio = np.frombuffer(raw, np.float32)
        if audio.size < 1600:
            s["alt"] = ""
            continue
        segs, _ = model.transcribe(audio, language="en", beam_size=5, word_timestamps=True,
                                   condition_on_previous_text=False, vad_filter=False)
        ws = [(w.start + pa, w.end + pa, w.word.strip()) for sg in segs for w in (sg.words or [])]
        s["alt"] = " ".join(w for a, b, w in ws if s["a"] - 0.25 <= (a + b) / 2 <= s["b"] + 0.25)
        s["alt_wide"] = " ".join(w for a, b, w in ws)          # with its 1 s of context: evidence for a fix


CAP_SCHEMA = _obj({
    "fixes": _arr(_obj({"line": STR, "text": STR,
                        "kind": {"type": "string", "enum": ["misheard", "unintelligible", "hallucinated", "other"]},
                        "why": STR})),
    "notes": STR,
})

CAP_SYSTEM = """You proofread the burned-in captions of one Judge Stephanie Boyd hearing before it is rendered for
Texas Trial Tracker. The captions come from faster-whisper large-v3 run with case context. The channel owner's
standing rules for captions:
- Read every line against the case file. Fix misheard words from context ("you literally know the context, you can put
  2 and 2 together"): a word that makes no sense where a case term, a program name or a plain everyday word fits both
  the sound and the story.
- Truly unintelligible speech becomes "[inaudible]" (or "[mumbles]" when the person mumbles). Never a guessed quote: if
  neither transcription nor the context tells you what was said, do not invent it.
- A line that was never said (a whisper hallucination, often a repeat of a nearby line) is removed: text "".
- No names of the defendant or third parties in caption text. They already appear as placeholders like [his name] or
  [co-defendant]: keep those placeholders and never write a name. Judge Boyd's own name is fine.
- Profanity is censored in text (f***, s***). Numbers as digits.
- Do not rewrite a correct line, do not polish grammar, do not add words nobody said.
For each line that must change return its id and the COMPLETE corrected text of that line. When the fix moves words
across a line break (a word heard on the wrong side of it, a sentence split in the wrong place), give 2-3 adjacent
lines as one range, e.g. "L075-L076", with the complete corrected text of those lines together as plain running
text - no "/" or other separators between the lines (the renderer re-breaks the lines itself). Lines with
low-confidence words, word(?), carry a second transcription (faster-whisper medium.en, no prompt) as evidence; read
every other line too."""


def caption_prompt(case_file: str, lines: list[dict], spans: list[dict]) -> str:
    out = ["=== CASE FILE ===", case_file, "", "=== CAPTION LINES (L### [source start-end] SPEAKER: text) ==="]
    for i, ln in enumerate(lines, 1):
        ln["id"] = f"L{i:03d}"
        text = " ".join(x["w"] + ("(?)" if not x.get("fix") and x.get("p", 1.0) < 0.5 else "") for x in ln["words"])
        out.append(f"{ln['id']} [{ln['a']:.1f}-{ln['words'][-1]['e']:.1f}] {LABEL_NAME.get(ln['who'], '?')}: {text}")
        for s in spans:
            if overlaps(ln["a"], ln["words"][-1]["e"] + 0.01, s["a"], s["b"]):
                out.append(f"      flagged ({'; '.join(s['why'])}); medium.en re-listen of {s['a']:.1f}-{s['b']:.1f}: "
                           f"\"{s.get('alt', '')}\"")
    return "\n".join(out)


def validate_caption_fixes(fixes: list[dict], lines: list[dict], plan: dict, terms: set[str], n: Notes,
                           spans: list[dict] = (), case_file: str = "", words: list[dict] = ()) -> list[list]:
    """Each fix replaces 1-3 adjacent caption lines: its [a, b) holds their existing words, never overlaps another
    fix, shows no name (masked with the plan's placeholders), is censored, uses only lower-case [placeholders], and
    brings in no word that neither transcription heard and the case file does not have (Nathan: never a guessed
    quote). A word only medium.en heard is kept but marked EAR-CHECK for the reader."""
    case_terms = set(key_terms(case_file))
    by_id = {ln["id"]: i for i, ln in enumerate(lines)}
    out, used = [], []
    nm_low = {k.lower(): v for k, v in plan.get("names_masked", {}).items()}
    e0, e1 = plan["edit"]
    for f in fixes:
        m = re.fullmatch(r"\s*(L\d+)\s*(?:-\s*(L\d+))?\s*", str(f.get("line", "")))
        i = by_id.get(m.group(1)) if m else None
        j = by_id.get(m.group(2)) if m and m.group(2) else i
        if i is None or j is None or not 0 <= j - i <= 2:
            n.dropped.append(f"caption fix {f}: no such line (or not 1-3 adjacent lines)")
            continue
        old = " ".join(lines[k]["text"] for k in range(i, j + 1))
        src = [x for k in range(i, j + 1) for x in lines[k]["words"] if not x.get("fix")]
        if not src:
            n.dropped.append(f"caption fix {f['line']}: the line has no transcript words to replace")
            continue
        a = max(e0, round(src[0]["t"] - 0.005, 3))            # a word may start exactly on the edit start
        b = round(max(src[-1]["e"], src[-1]["t"] + 0.02), 3)
        if j + 1 < len(lines):                    # never reach into the next line's first word
            b = max(round(src[-1]["t"] + 0.01, 3), min(b, round(lines[j + 1]["words"][0]["t"] - 0.005, 3)))
        if not e0 <= a < b <= e1 + 1.0:
            n.dropped.append(f"caption fix {f['line']}: outside the edit")
            continue
        if any(overlaps(a, b, u0, u1) for u0, u1 in used):
            n.dropped.append(f"caption fix {f['line']}: overlaps another fix")
            continue
        # the brain sometimes marks its line breaks with "/" or "|": never speech, and they would render literally
        raw = " ".join(w for w in str(f["text"]).split() if not re.fullmatch(r"[/|\\]+[.,?!]*", w))
        raw = re.sub(r"\s+([.,?!])", r"\1", raw)
        raw = house_trim.strip_name_placeholders(raw)        # "[name]" left out, as the renderer does
        groups = re.findall(r"\[[^\[\]]*\]", raw)
        if any(not PLACEHOLDER.fullmatch(g) for g in groups) or raw.count("[") != len(groups) \
                or raw.count("]") != len(groups):
            n.dropped.append(f"caption fix {f['line']} {raw!r}: only lower-case placeholders like [inaudible] or "
                             "[his name] may be in brackets")
            continue
        toks = []
        for w in raw.split():
            if "[" in w or "]" in w:                  # part of a placeholder (checked above)
                toks.append(w)
                continue
            core = w.strip(".,?!;:\"")
            base = core[:-2] if core.lower().endswith("'s") else core
            if base.lower() in nm_low or base.lower() in terms:
                rep = nm_low.get(base.lower(), "")
                n.changes.append(f"caption fix {f['line']}: name {core!r} masked as {rep!r} (left out)")
                # left out, as house_trim.drop_masked does for the captions (Nathan 2026-10-12): a title before it
                # goes too, its end punctuation moves onto the previous word
                if toks and toks[-1].lower().rstrip(",") in house_trim.HONORIFICS:
                    toks.pop()
                end = "".join(ch for ch in w[len(w.rstrip(".,?!")):] if ch in ".?!")
                if end and toks and not toks[-1].endswith((".", "?", "!")):
                    toks[-1] = toks[-1].rstrip(",") + end
                continue
            toks.append(w)
        if toks and old[:1].isupper() and toks[0][:1].islower():
            toks[0] = toks[0][:1].upper() + toks[0][1:]           # the line still starts a sentence
        text = censor(" ".join(toks))
        # a replaced line that ended a sentence still ends one, or the renderer runs it into the next speaker's line
        if text and re.search(r"[.?!]$", old) and not re.search(r"[.?!][\"')\]]*$", text):
            text += "."
        if text == old:
            continue
        if len(text.split()) > 2 * len(src) + 6:
            n.dropped.append(f"caption fix {f['line']} {text!r}: far longer than what was heard - reads as invented")
            continue
        plain = " ".join(w for w in re.sub(r"\[[^\]]*\]", " ", text).split() if "*" not in w)
        new = set(key_terms(plain)) - set(key_terms(old))
        alt = set(key_terms(" ".join(s.get("alt_wide", s.get("alt", "")) for s in spans
                                     if overlaps(a - 1.0, b + 1.0, s["a"], s["b"]))))
        near = set(key_terms(" ".join(x["w"] for x in words if a - 10 <= x["t"] <= b + 10)))
        guessed = sorted(new - alt - case_terms - near)
        if guessed:
            n.dropped.append(f"caption fix {f['line']} {text!r}: {guessed} heard by neither transcription and not in "
                             "the case file - a guessed quote")
            continue
        only_alt = sorted((new & alt) - case_terms - near)
        evidence = f"EAR-CHECK: only medium.en heard {only_alt}" if only_alt else ""
        used.append((a, b))
        out.append([a, b, text, f["line"], old, f.get("kind", ""), f.get("why", ""), evidence])
    return out


def captions_check(plan: dict, raw_words, speaker_rows, check_dir: Path) -> tuple[dict, int, list[str]]:
    """Run the renderer's captions stage (writes body.ass in the check folder) and prove the mirror matches it."""
    out = run_renderer("captions", plan, check_dir)
    m = re.search(r"caption lines:\s*(\d+)", out)
    count = int(m.group(1)) if m else -1
    ass = parse_ass(check_dir / "body.ass")
    model = caption_model(plan, raw_words, speaker_rows)
    probs = []
    if len(ass) != len(model["lines"]):
        probs.append(f"caption mirror has {len(model['lines'])} lines, body.ass has {len(ass)}")
    for i, ((_, _, t), ln) in enumerate(zip(ass, model["lines"])):
        if t != ln["text"]:
            probs.append(f"caption mirror line {i + 1} differs from body.ass: {ln['text']!r} vs {t!r}")
            break
    model["ass"] = ass
    return model, count, probs


# ============================================================ review

def write_review(path: Path, plan: dict, n: Notes, info: dict, cap: dict, status: list[dict]):
    it = plan["intro"]
    words = cap["words"]                       # as shown: names masked, fixes applied
    heard = display_words(plan, info["words"])  # what large-v3 heard, names masked
    out_of = cap["out_of"]
    L = []
    add = L.append
    add(f"PLAN REVIEW - {plan['case']}  ({info['house']})")
    add(f"plan: {info['out']}")
    if info.get("check"):
        add(f"written {dt.datetime.now():%Y-%m-%d %H:%M} by tools/house_plan.py --check: the plan AS IT IS NOW (after "
            "any hand edits) - no brain call, nothing re-heard, the plan file not changed")
    else:
        add(f"written {dt.datetime.now():%Y-%m-%d %H:%M} by tools/house_plan.py; brain {info['backend']} {info['model']}")
    add("Read all of it before rendering. Every time is a SOURCE second; 'body m:ss' is the time in the hearing part.")
    add("")
    if n.blockers:
        add(f"BLOCKERS - fix these in the plan before rendering ({len(n.blockers)}):")
        L.extend(f"  ! {b}" for b in n.blockers)
    else:
        add("BLOCKERS: none")
    add("")
    add(f"STORY (body {cap['dur']:.0f} s = {fmt_t(cap['dur'])} after silence trims; edit {plan['edit'][0]:.1f}-{plan['edit'][1]:.1f})")
    add(f"  edit: {plan.get('edit_why', '')}")
    if plan.get("editor_notes"):
        add(f"  editor pass: {plan['editor_notes']}")
    for a, b, beat, what in plan.get("story", []):
        add(f"  {beat:10s} {a:7.1f}-{b:7.1f}  body {fmt_t(out_of(a))}  {what}")
    c0, c1 = plan["cold_open"]
    add(f"  COLD OPEN {c0:.2f}-{c1:.2f} ({c1 - c0:.1f} s): \"{text_between(words, c0, c1)}\"")
    add(f"     why: {plan.get('cold_open_why', '')}")
    oc = plan.get("opening_check")
    if isinstance(oc, dict) and "pass" in oc:
        add(f"     STRANGER TEST: {'PASS' if oc['pass'] else 'FAIL'} on {str(oc.get('line'))[:100]!r} - "
            f"{oc.get('missing') or oc.get('reason') or ''} ({len(oc.get('tries') or [])} try)")
    else:
        add("     STRANGER TEST: not recorded")
    add("")
    add("SHOTS")
    for a, b, why in plan.get("cuts", []):
        add(f"  cut       {a:7.1f}-{b:7.1f}  ({b - a:.1f} s left out)  {why}")
    for key in ("react", "two_shots", "boyd_shots"):
        for r in plan.get(key, []):
            add(f"  {key:9s} {r[0]:7.1f}-{r[1]:7.1f}  body {fmt_t(out_of(r[0]))}  {r[2] if len(r) > 2 else ''}")
    for r in plan.get("pushes", []) + ([plan["push"] + [plan.get("push_why", "")]] if plan.get("push") else []):
        add(f"  push      {r[0]:7.1f}-{r[1]:7.1f}  body {fmt_t(out_of(r[0]))}  {r[2] if len(r) > 2 else ''}")
    for key in ("punches", "replays"):
        for r in plan.get(key, []):
            add(f"  {key[:-2] if key == 'punches' else 'replay':9s} {r[0]:7.1f}-{r[1]:7.1f}  body {fmt_t(out_of(r[0]))}  "
                f"{r[2] if len(r) > 2 else ''}")
    add(f"  defendant leaves: {plan.get('defendant_leaves')}")
    add("")
    add("REPORT PAGES")
    for p in plan.get("pages", []):
        add(f"  {p['title']} ({p['subtitle']})  on {p['on']:.1f} off {p['off']:.1f}  body {fmt_t(out_of(p['on']))}")
        add(f"     why: {p.get('why', '')}")
        for a, b in p["spans"]:
            add(f"     reads {a:.1f}-{b:.1f}: \"{text_between(words, a, b)}\"")
    if not plan.get("pages"):
        add("  none")
    add("")
    add("OVERLAYS (placement = what tools/house_longform.py plan printed)")
    for o, s in zip(plan["overlays"], status):
        when = "auto (first clean shot)" if o["at"] is None else f"{o['at']:.2f} for {o['dur']:.1f} s"
        pl = (f"placed {s['slot']} at body {fmt_t(s['t_out'])}" if s["status"] == "placed" else f"NOT PLACED ({s['status']})")
        add(f"  {o['kind']:8s} {' | '.join(o['payload'])}")
        add(f"           {when}; {pl}")
        add(f"           why: {o.get('why', '')}")
        if o.get("said_at") is not None:
            sa = float(o["said_at"])
            add(f"           said {sa:.1f}: \"{text_between(words, sa - 4, sa + 4)}\"")
    add("")
    add("INTRO (tools/house_intro.py)")
    if it["name_verified"]:
        add(f"  date {it['date']}; tag: {it['name']}, AGE {it.get('age')} (verified against "
            f"{it.get('name_record', {}).get('source')})")
    else:
        add(f"  date {it['date']}; tag: THE DEFENDANT (name_verified false: {it.get('name_lookup') or 'no record'})")
    add(f"  narration (~{info.get('vo_est', 0):.1f} s estimated at {VO_WPS} words/s):")
    add(f"    \"{it['vo_script']}\"")
    add("  scenes: " + " -> ".join(f"{x['kind']}" + (f"@{x['at']}" if x.get("at") else "") +
                                     (f" [{x['a']}-{x['b']} {x['tile']}]" if x["kind"] == "replay" else "") +
                                     (f" [{x.get('asset')}" + (f" {x['src'][0]:g}-{x['src'][1]:g}" if x.get("src")
                                                               else "") + ", ILLUSTRATIVE IMAGERY]"
                                      if x["kind"] == "broll" else "")
                                     for x in scenes_of(it)))
    add("  case file paper:")
    L.extend(f"    {'(circled) ' if k == it['circle'] else '          '}{t}" for k, t in it["file_lines"])
    add(f"  record paper: {it['paper_title']}")
    L.extend(f"    [{k or '  '}] {t}" for k, t in it.get("paper_lines") or [])
    add(f"  sticky note: {it.get('note') or ''!r}; card: {' / '.join(intro_card(it) or it['card'])}")
    add(f"  background {it['bg_span']}, stills defendant {it['still_def']} Boyd {it['still_boyd']}")
    add("  sources (each fact -> the transcript at that time):")
    for sc in it.get("sources_checked", []):
        a, b = sc["window"]
        add(f"    [{'ok' if sc['ok'] else 'FAIL'}] {sc['fact']}  @ {a:.1f}-{b:.1f}  shared {sc['shared_terms']}"
            + (f"  - {sc['problem']}" if sc["problem"] else ""))
        add(f"          \"{text_between(words, a - 1, b + 1)[:300]}\"")
    add("")
    add("NAMES masked in captions: " + (", ".join(f"{k}->{v!r}" for k, v in plan["names_masked"].items()) or "none"))
    if info.get("unmasked"):
        add("  possible names NOT masked (check each): " + ", ".join(info["unmasked"]))
    if cap.get("mutes"):                              # only plans with spans get this line
        om = plan.get("cold_open_omit")
        add("MUTED (SAFETY_RULES R3; the scorer's mute_spans widened to whole words): silent in the audio, no caption "
            "or page word from inside: " + ", ".join(
                f"{a:.2f}-{b:.2f} " + ("in the cold-open span" if om and a < om[1] and b > om[0]
                                       else f"body {fmt_t(out_of(a))}") for a, b in cap["mutes"]))
    add("WORD FIXES: " + (", ".join(f"{k}->{v}" for k, v in plan["word_fixes"].items()) or "none"))
    add("")
    add(f"CHANGES MADE BY THE CHECKS ({len(n.changes)})")
    L.extend(f"  - {c}" for c in n.changes)
    add(f"DROPPED ({len(n.dropped)})")
    L.extend(f"  - {c}" for c in n.dropped)
    add(f"WARNINGS ({len(n.warnings)})")
    L.extend(f"  - {c}" for c in n.warnings)
    add("")
    add("CAPTIONS")
    add(f"  suspicious spans re-heard with medium.en: {len(info['spans'])}")
    for s in info["spans"]:
        add(f"    {s['a']:.1f}-{s['b']:.1f} {'; '.join(s['why'])}")
        add(f"        large-v3: \"{text_between(heard, s['a'], s['b'])}\"   medium.en: \"{s.get('alt', '')}\"")
    add(f"  caption fixes applied: {len(info['fixes'])}{' (brain caption review skipped: --no-brain-captions)' if info.get('no_brain_captions') else ''}")
    for a, b, text, lid, old, kind, why, ev in info["fixes"]:
        add(f"    {lid} {a:.2f}-{b:.2f} [{kind}] \"{old}\" -> \"{text}\"  ({why})" + (f"  <<< {ev}" if ev else ""))
    for p in info.get("cap_probs", []):
        add(f"  ! {p}")
    add(f"  renderer caption count: {info.get('cap_count')}")
    add("")
    add("EVERY CAPTION LINE (after fixes; ~ = a word under p 0.5 that no fix replaced)")
    for ln in cap["lines"]:
        low = any(not x.get("fix") and x.get("p", 1.0) < 0.5 for x in ln["words"])
        add(f"  {'~' if low else ' '} src {ln['a']:7.1f}  body {fmt_t(ln['oa']):>6s}  {LABEL_NAME.get(ln['who'], '?'):9s} {ln['text']}")
    add("")
    add("RUNTIMES: " + ", ".join(f"{k} {v:.0f} s" for k, v in info["times"].items()))
    add("")
    add("NEXT (after a person has read this and fixed any blocker; after editing the plan, re-check it first):")
    add(f"  boyd house \"{info['house']}\" --stage check")
    add(f"  boyd house \"{info['house']}\" --stage render --workdir \"D:/Boyd Clips/house_work\"")
    add("  (render = this check, the disk preflight, the intro, the overlay layers, the chunked body and the finish;")
    add("   add --approve-voice when the intro narration must be generated - it spends ElevenLabs credits)")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# ============================================================ --normalise-shots: Nathan's 2026-10-12 layout, no brain

def normalise_existing(house: Path, out: Path, review: Path, check_dir: Path) -> int:
    """Both faces in view and Boyd on the side she looks from, applied to a plan already written (no brain call): the
    sides come from PREP.json's measured facing (measured now when PREP has none), then normalise_shots. The plan is
    backed up before it is written; then the --check pass runs on the result."""
    import house_facing
    plan = load_json(out)
    n = Notes()
    prep_path = house / "PREP.json"
    prep = load_json(prep_path) if prep_path.is_file() else {}
    fac = prep.get("facing")
    if not fac:
        fac = house_facing.measure(plan, house)
        if prep_path.is_file():
            house_facing.write_prep(house, fac)
    if plan.get("sides") != fac["sides"]:
        n.changes.append(f"sides {plan.get('sides')} -> {fac['sides']} ({fac['why']})")
        plan["sides"], plan["sides_why"] = fac["sides"], fac["why"]
    normalise_shots(plan, n)
    for c in n.changes:
        print("  CHANGE:", c)
    for w in n.warnings:
        print("  NOTE:", w)
    if n.changes or plan.get("shot_default") != load_json(out).get("shot_default"):
        shutil.copy2(out, out.with_name(f"{out.name}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}"))
        out.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"normalised {out}")
    return check_existing(house, out, review, check_dir)


# ============================================================ --check: the plan as a person left it

def check_existing(house: Path, out: Path, review: Path, check_dir: Path) -> int:
    """Every deterministic check on a COPY of the plan as it is now (what they would drop is a blocker, what they
    would change is listed), the renderer's placement once (an overlay it cannot place is a blocker) and the caption
    mirror; PLAN_REVIEW.txt rewritten for this plan (the old one kept as .bak-<stamp>). No brain call; the plan file
    is never written. Returns 3 while blockers remain, else 0."""
    import copy
    t0 = time.time()
    if not out.is_file():
        raise SystemExit(f"{out}: no plan to check")
    plan = load_json(out)
    raw_words = load_json(house / "words_large.json")
    words = join_tokens(raw_words)
    speaker_rows = load_json(repo_path(plan["speakers_words"]))
    try:
        prep = load_prep(house)
    except (SystemExit, OSError, ValueError):
        prep = {}
    extra_names = case_name_terms({"speakers_words": plan["speakers_words"],
                                   **({"defendant_name": prep["defendant_name"]} if prep.get("defendant_name") else {})})
    chk = copy.deepcopy(plan)
    if not chk.get("speakers_words_range") and speaker_rows:
        chk["speakers_words_range"] = [min(r["t"] for r in speaker_rows), max(r.get("e", r["t"]) for r in speaker_rows)]
    for k in ("fullcam_all", "defendant_off"):
        if prep.get(k) and not chk.get(k):
            chk[k] = prep[k]
    n = run_checks(chk, words, extra_names)
    # a plan already rendered with its voice keeps rendering (lighting / layout repairs); its narration's failures are
    # listed, and house_intro refuses the NEXT voice take until the script passes (check_narration)
    nb = [b for b in n.blockers if b.startswith("narration brief:")]
    n.blockers = [b for b in n.blockers if b not in nb]
    n.warnings[:0] = [f"REVIEW-REQUIRED (blocks the next voice take): {b}" for b in nb]
    check_cold_record(chk, words, n)
    would_change, would_drop = n.changes, n.dropped
    n.changes, n.dropped = [], []
    n.blockers += [f"the checks would drop: {d} - fix or remove it in the plan" for d in would_drop]
    n.warnings += [f"the checks would change (NOT applied; edit the plan if it should be): {c}" for c in would_change]
    try:
        res = parse_plan_output(run_renderer("plan", plan, check_dir))
        status = match_placements(plan.get("overlays", []), res)
    except RendererError as exc:
        n.blockers.append(str(exc))
        res, status = {"dur": None}, [{"status": "missing"}] * len(plan.get("overlays", []))
    for o, s in zip(plan.get("overlays", []), status):
        if s["status"] != "placed":
            n.blockers.append(f"the renderer cannot place {o['kind']} {ov_label(o)!r} ({s['status']}) - move its "
                              "at/dur (off a slide, a page, a face) or drop it")
    cap, cap_count, cap_probs = captions_check(plan, raw_words, speaker_rows, check_dir)
    if res.get("dur") is not None and abs(res["dur"] - cap["dur"]) > 0.05:
        cap_probs.append(f"body length: renderer {res['dur']} s, mirror {cap['dur']:.1f} s")
    for p in plan.get("pages", []):
        h = page_height(page_words(p["spans"], cap["words"]))
        if h is not None and h > PAGE_MAX_H:
            n.blockers.append(f"page {p['title']!r} {p['spans']} is {h:.0f} px tall (frame holds {PAGE_MAX_H})")
    disp = copy.deepcopy(plan)
    disp.setdefault("names_masked", {})
    disp.setdefault("word_fixes", {})
    for p in disp.get("pages", []):
        p.setdefault("subtitle", "As read by the Court")
    disp["intro"]["sources_checked"] = [{"fact": f, "window": [a, b], "ok": ok, "shared_terms": sh, "problem": why}
                                        for f, a, b, ok, sh, why in chk["intro"].get("_source_check", [])]
    why_by = {(round(w["a"], 3), round(w["b"], 3)): w for w in plan.get("caption_fixes_why", [])}
    heard = display_words(plan, words)
    fixes = []
    for a_, b_, text in plan.get("caption_fixes", []):
        w = why_by.get((round(a_, 3), round(b_, 3)), {})
        fixes.append([a_, b_, text, w.get("line", ""), w.get("heard") or text_between(heard, a_, b_),
                      w.get("kind", "hand"), w.get("why", ""), w.get("evidence", "")])
    info = {"house": house, "out": out, "backend": "check", "model": "", "words": words, "spans": [], "fixes": fixes,
            "cap_count": cap_count, "cap_probs": cap_probs, "times": {"check": time.time() - t0},
            "vo_est": chk["intro"].get("_vo_est_s", 0.0), "unmasked": unmasked_names(plan, words, given_names()),
            "no_brain_captions": False, "check": True}
    if review.exists():
        shutil.copy2(review, review.with_name(f"{review.name}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}"))
    write_review(review, disp, n, info, cap, status)
    print(f"check {out}: {len(n.blockers)} blockers, {len(n.warnings)} warnings, "
          f"{sum(s['status'] == 'placed' for s in status)}/{len(status)} overlays placed, {cap_count} caption lines, "
          f"body {cap['dur']:.1f} s; {review} rewritten")
    for b in n.blockers:
        print("  BLOCKER:", b)
    return 3 if n.blockers else 0


# ============================================================ main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("house_dir", type=Path)
    ap.add_argument("--out", default="EDIT_PLAN.json", help="plan file (relative to the house dir)")
    ap.add_argument("--no-brain-captions", action="store_true", help="skip brain call 2 (caption fixes)")
    ap.add_argument("--no-editor", action="store_true", help="skip brain call 1b (the editor pass over the draft)")
    ap.add_argument("--reuse-brain", action="store_true",
                    help="reuse the brain answers saved in _plan_check/ from an earlier run (no model calls; a step "
                         "with no saved answer is skipped)")
    ap.add_argument("--fresh-brain", action="store_true",
                    help="ask the model again even when _plan_check/ holds an answer to this exact request (a normal "
                         "run reuses it, so a retry does not repay the whole chain)")
    ap.add_argument("--replan", action="store_true",
                    help="replace an EDIT_PLAN.json a person reviewed or edited (it is backed up first)")
    ap.add_argument("--revise", type=Path, default=None,
                    help="WATCH.json from tools/house_watch.py: revise the rendered plan once from the watch-back's "
                         "notes (instead of planning from scratch)")
    ap.add_argument("--recaption", action="store_true",
                    help="keep the existing (reviewed) plan's edit and redo only its captions: drop the caption fixes, "
                         "re-listen, run the caption brain call on the current words_large.json, re-place the overlays "
                         "and write (the plan is backed up). For a transcript that changed under a reviewed plan")
    ap.add_argument("--check", action="store_true",
                    help="re-check the existing plan as it is (no brain, no edits); rewrite PLAN_REVIEW.txt; exit 3 "
                         "while blockers remain")
    ap.add_argument("--normalise-shots", action="store_true",
                    help="no brain: both faces in view (at most one full-screen shot, the rest two-shots) and the "
                         "two-shot sides from the measured facing (tools/house_facing.py, kept in PREP.json); the plan "
                         "is backed up and written, then checked as --check does")
    ap.add_argument("--cold-check", action="store_true",
                    help="run the stranger test (one model call) on the existing plan's cold-open line and record it in "
                         "the plan; no re-plan. For a plan made before the test existed; exit 3 when it fails")
    a = ap.parse_args(argv)
    if a.fresh_brain and a.reuse_brain:
        ap.error("--fresh-brain and --reuse-brain contradict each other")
    from boydclips import case_lock
    from boydclips import llm
    with case_lock.folder(Path(a.house_dir)), llm.case_scope(case_lock.folder_key(Path(a.house_dir))):
        return _main_locked(a)


def _main_locked(a):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    house = a.house_dir.resolve()
    out = Path(a.out)
    out = out if out.is_absolute() else house / out
    review = (out.with_name(out.name.replace("EDIT_PLAN", "PLAN_REVIEW", 1)) if "EDIT_PLAN" in out.name
              else out.with_name(out.stem + "_REVIEW.json")).with_suffix(".txt")
    if a.recaption and (a.check or a.replan or a.revise is not None or not out.is_file()):
        raise SystemExit("--recaption needs an existing plan and cannot be combined with --check, --replan or --revise")
    if not a.check and not a.cold_check and not a.normalise_shots and not a.replan and not a.recaption and out.exists():  # before anything is called or spent
        try:
            kept = plan_reviewed(load_json(out))
        except (OSError, ValueError) as exc:
            kept = f"unreadable ({type(exc).__name__}): left alone"
        if kept:
            LOG.error("%s exists and was reviewed (%s); NOT re-planned. Re-check it: house_plan.py %s --check; "
                      "replace it (backed up): --replan", out, kept, house)
            return 4
    check_dir = house / "_plan_check"
    check_dir.mkdir(exist_ok=True)
    watch, base_answer = None, None
    if a.revise is not None:                               # the watch-back's revision: needs the answer it rendered
        if a.check or a.reuse_brain:
            raise SystemExit("--revise cannot be combined with --check or --reuse-brain")
        watch = load_json(a.revise)
        if watch.get("verdict") != "revise":
            raise SystemExit(f"--revise: {a.revise} says {watch.get('verdict')!r}, not 'revise'; nothing to do")
        cur = load_json(out) if out.exists() else None
        if (cur or {}).get("watch_revision"):
            raise SystemExit(f"--revise: {out.name} is already a watch-back revision; one revision per video")
        fin = check_dir / "brain_final.json"
        saved = load_json(fin) if fin.is_file() else None
        sha = ((cur or {}).get("plan_check") or {}).get("planner_sha256")
        if not saved or not sha or saved.get("planner_sha256") != sha:
            raise SystemExit(f"--revise: {fin} does not belong to {out.name} (planned before 2026-10-03, or "
                             "re-planned since); re-plan with --replan first")
        rendered = (watch.get("timeline") or {}).get("plan_sha256")
        if rendered != render_stamp(out, house / "words_large.json"):
            raise SystemExit(f"--revise: {a.revise} watched a render of another version of {out.name}")
        base_answer = saved["answer"]
    for f in ("words_large.json", "track.npz"):
        if not (house / f).is_file():
            raise SystemExit(f"{house / f} is missing (tools/house_prep.py writes it)")
        shutil.copy2(house / f, check_dir / f)
    if a.normalise_shots:
        return normalise_existing(house, out, review, check_dir)
    if a.cold_check:
        return cold_check_existing(house, out)
    if a.check:
        return check_existing(house, out, review, check_dir)
    times: dict[str, float] = {}
    t_all = time.time()

    prep = load_prep(house)
    if not prep.get("sides"):                              # Boyd's facing decides the two-shot sides (2026-10-12)
        try:
            import house_facing
            fac = house_facing.measure(prep, house)
            house_facing.write_prep(house, fac)
            prep["sides"] = fac["sides"]
            LOG.info("two-shot sides %s (%s)", fac["sides"], fac["why"])
        except Exception as exc:                           # a failed measurement keeps the house default, said so
            LOG.warning("two-shot sides not measured (%s): defendant LEFT, Boyd RIGHT", exc)
    case_file = repo_path(prep["case_file"]).read_text(encoding="utf-8")
    raw_words = load_json(house / "words_large.json")
    words = join_tokens(raw_words)
    speaker_rows = load_json(repo_path(prep["speakers_words"]))
    spk = Speakers(speaker_rows)
    date = case_date(prep, house)
    if not (prep.get("name_record") or {}).get("name"):
        rec, why = find_defendant(words, date)
        if rec is None and why.startswith("no name read"):
            # the span's own words first: its age answer wins, the call only adds the name
            rec, why = find_defendant(words + last_call_words(prep, float(prep["span"][0])), date)
        prep["name_record"], prep["name_lookup"] = rec, why
        LOG.info("intro tag: %s", prep["name_record"] or f"THE DEFENDANT ({prep['name_lookup']})")
    transcript, _ = transcript_for_brain([dict(x) for x in words], spk)
    extra_names = case_name_terms(prep)

    backend, backend_name, model = (None, "reused", "") if a.reuse_brain else brain_backend()
    user = PLAN_USER.format(case=prep["case"], date=date or "unknown", s0=prep["span"][0], s1=prep["span"][1],
                            boyd_off=prep.get("boyd_off") or "none", fullcam=prep.get("fullcam_all") or "none",
                            fullcam_main=prep.get("fullcam") or "none", defendant_off=prep.get("defendant_off") or "none",
                            case_file=case_file, transcript=transcript, defendant=defendant_line(prep))
    user = audience_user(user)
    system = PLAN_SYSTEM.format(rules=spec_rules())
    (check_dir / "brain_plan_prompt.txt").write_text(system + "\n\n=====USER=====\n" + user, encoding="utf-8")

    def call(label, sys_, user_, schema, cache):
        """One brain call; the answer is saved with the identity of the exact request it answered.
        --reuse-brain (offline, no model at all) only reuses an answer to the identical prompt (a caption answer for
        other lines would fix the wrong lines); otherwise it returns None and the step is skipped. A normal run
        reuses a saved answer only when prompt, schema, backend and model all match, and calls the model otherwise
        (cached_brain_call); --fresh-brain always calls."""
        cp = check_dir / cache
        if a.reuse_brain:
            sha = _sha256(sys_ + "\n" + user_)
            saved = load_json(cp) if cp.is_file() else None
            if not saved or saved.get("prompt_sha256") != sha:
                LOG.info("--reuse-brain: no saved %s answer for this exact prompt; step skipped", label)
                return None
            return saved["answer"]
        t0 = time.time()
        LOG.info("brain call %s (%s %s) ...", label, backend_name, model)
        res, source = cached_brain_call(cp, label, sys_, user_, schema, backend, backend_name, model,
                                        fresh=a.fresh_brain)
        times[label] = time.time() - t0
        if source == "cache":
            LOG.info("brain call %s: reused the saved answer to this exact request (%s; --fresh-brain to re-ask)",
                     label, cp.name)
        else:
            LOG.info("brain call %s done in %.0f s", label, times[label])
        return res

    if a.recaption:                                        # the reviewed edit as it is; only the captions are redone
        # (mother 2026-10-09: the words were re-heard with punctuation, and the old fixes, written for the old
        # words, doubled words such as "So So" and "cause cause")
        plan = load_json(out)
        plan["caption_fixes"] = []
        plan.pop("caption_fixes_why", None)
        n = run_checks(plan, words, extra_names)
        check_cold_record(plan, words, n)
        return finish_plan(a, house, out, review, check_dir, prep, case_file, raw_words, words, speaker_rows,
                           extra_names, plan, n, None, plan["intro"].get("_vo_est_s", 0.0), times, t_all,
                           backend_name, model, call)
    if base_answer is not None:                            # 1c. revise the rendered plan from the watch-back
        plan, n, b_final = revise_from_watch(call, prep, date, words, extra_names, system, user, base_answer, watch,
                                             cur)
        plan["watch_revision"] = {"watch": str(a.revise.resolve()), "verdict": watch.get("verdict"),
                                  "notes_in": len(watch.get("notes") or [])}
    else:
        plan, n, b_final = plan_and_edit(call, prep, date, words, extra_names, system, user, a.no_editor, times)
    plan, n, b_final = stranger_gate(call, prep, date, words, extra_names, system, user, plan, n, b_final)
    vo_est = plan["intro"].get("_vo_est_s", 0.0)
    finalize_sources(plan)
    return finish_plan(a, house, out, review, check_dir, prep, case_file, raw_words, words, speaker_rows,
                       extra_names, plan, n, b_final, vo_est, times, t_all, backend_name, model, call)


def plan_and_edit(call, prep, date, words, extra_names, system, user, no_editor, times):
    """Brain calls 1 (plan) and 1b (editor pass), each with one blocker repair. Returns (plan, notes, the brain
    answer the plan was assembled from)."""
    # 1. the plan
    b1 = call("house_plan", system, user, PLAN_SCHEMA, "brain_plan.json")
    if b1 is None:
        raise SystemExit("--reuse-brain: no saved plan answer for these exact inputs (case file / transcript changed?)")
    plan = assemble(prep, b1, date)
    t0 = time.time()
    n = run_checks(plan, words, extra_names)
    times["checks"] = time.time() - t0
    if n.blockers:                                          # one repair round for what code cannot fix
        LOG.info("%d blockers after the checks; asking the brain to repair once", len(n.blockers))
        fix_user = (user + "\n\n=== YOUR PREVIOUS PLAN ===\n" + json.dumps(b1, indent=1) +
                    "\n\n=== PROBLEMS THE CHECKS FOUND (fix every one; keep everything else unchanged) ===\n" +
                    "\n".join(f"- {x}" for x in n.to_brain()))
        b2 = call("house_plan_repair", system, fix_user, PLAN_SCHEMA, "brain_plan_repair.json")
        if b2 is not None:
            plan2 = assemble(prep, b2, date)
            n2 = run_checks(plan2, words, extra_names)
            n2.changes.insert(0, f"brain repair round answered {len(n.blockers)} blockers: {n.blockers}")
            if len(n2.blockers) <= len(n.blockers):
                plan, n = plan2, n2
                plan["_repaired"] = True
            else:
                n.warnings.append("the brain's repair made things worse; kept the first plan")
    b_cur = b2 if plan.pop("_repaired", False) else b1
    if not no_editor:                                      # 1b. the editor pass: the whole video, judged once
        ed_user = user + "\n\n=== THE JUNIOR EDITOR'S PLAN (revise it) ===\n" + json.dumps(b_cur, indent=1)
        if n.warnings:                                     # what the checks measured - information, not orders
            ed_user += ("\n\n=== WHAT THE CHECKS MEASURED ON THIS DRAFT (information, not orders) ===\n" +
                        "\n".join(f"- {x}" for x in n.warnings))
        be = call("house_edit_review", system + "\n\n" + EDIT_BRIEF, ed_user, EDIT_SCHEMA, "brain_edit_review.json")
        if be is None:
            n.warnings.append("editor pass skipped: no saved answer for these exact inputs")
        else:
            notes = be.pop("editor_notes", "")
            be_used = be
            plan_e = assemble(prep, be, date)
            ne = run_checks(plan_e, words, extra_names)
            if ne.blockers:                                # the editor fixes its own slips once; never thrown away
                rep_user = (ed_user + "\n\n=== YOUR REVISED PLAN ===\n" + json.dumps(be, indent=1) +
                            "\n\n=== PROBLEMS THE CHECKS FOUND (fix every one; keep your edits otherwise) ===\n" +
                            "\n".join(f"- {x}" for x in ne.to_brain()))
                be2 = call("house_edit_repair", system + "\n\n" + EDIT_BRIEF, rep_user, EDIT_SCHEMA,
                           "brain_edit_repair.json")
                if be2 is not None:
                    notes = be2.pop("editor_notes", "") or notes
                    plan_e2 = assemble(prep, be2, date)
                    ne2 = run_checks(plan_e2, words, extra_names)
                    if len(ne2.blockers) <= len(ne.blockers):
                        plan_e, ne, be_used = plan_e2, ne2, be2
            if len(ne.blockers) <= len(n.blockers):
                plan, n = plan_e, ne
                plan["editor_notes"] = notes
                b_cur = be_used
            else:
                n.warnings.append(f"the editor pass left more blockers ({ne.blockers}); kept the draft plan. "
                                  f"Its notes: {notes}")
    return plan, n, b_cur


def run_cold_check(call, plan: dict, words: list[dict], tag: str) -> dict:
    """The stranger test: a separate model call that sees ONLY the cold-open line (the Short's COLD_CHECK prompt).
    A call that cannot run or answers nothing is a fail."""
    line = censor(text_between(words, *plan["cold_open"]))
    verdict, err = None, ""
    try:
        verdict = call("house_cold_check", COLD_CHECK_PROMPT, cold_check_text(line), COLD_CHECK_SCHEMA,
                       f"brain_cold_check_{tag}.json")
    except Exception as exc:  # noqa: BLE001 - an unrun check never passes an opening
        err = type(exc).__name__
    if not isinstance(verdict, dict):
        return {"line": line, "pass": False, "missing": "",
                "reason": f"the cold check could not run{f' ({err})' if err else ''}", "error": True,
                "version": COLD_CHECK_VERSION}
    return {"line": line, "pass": bool(verdict.get("pass")), "missing": str(verdict.get("missing") or ""),
            "reason": str(verdict.get("reason") or ""), "version": COLD_CHECK_VERSION}


def stranger_gate(call, prep, date, words, extra_names, system, user, plan, n, b_cur):
    """After the plan picks its cold open: the stranger test. A fail goes back to the brain once, with the reason,
    to re-plan the cold open; the answer is checked again. Whatever is left is recorded in plan["opening_check"]
    and, if it still fails, blocks the render (check_cold_record). Returns (plan, notes, answer)."""
    tries = [run_cold_check(call, plan, words, "1")]
    if not tries[0]["pass"] and not tries[0].get("error"):
        why = tries[0]["missing"] or tries[0]["reason"]
        fix_user = (user + "\n\n=== YOUR PREVIOUS PLAN ===\n" + json.dumps(b_cur, indent=1) +
                    "\n\n=== THE STRANGER TEST FAILED ON YOUR COLD OPEN ===\n"
                    f"A stranger who hears only this line cannot tell who is involved and what is happening: "
                    f"{tries[0]['line']!r}\nWhat they cannot tell: {why}\n"
                    "Choose a different cold open (still 3-10 s, a complete line or two, inside the edit) that says who is "
                    "involved and what is happening without knowing the story. Change the cold open and what must follow "
                    "from it; keep everything else exactly as it is.")
        b2 = call("house_cold_replan", system, fix_user, PLAN_SCHEMA, "brain_cold_replan.json")
        if isinstance(b2, dict):
            plan2 = assemble(prep, b2, date)
            n2 = run_checks(plan2, words, extra_names)
            if len(n2.blockers) <= len(n.blockers):
                for k in ("editor_notes", "watch_revision"):
                    if k in plan:
                        plan2[k] = plan[k]
                n2.changes.insert(0, f"cold open re-planned after it failed the stranger test: {tries[0]['line'][:80]!r}"
                                     f" - {why}")
                plan, n, b_cur = plan2, n2, b2
                tries.append(run_cold_check(call, plan, words, "2"))
            else:
                n.warnings.append("the cold-open re-plan made things worse; kept the first plan")
    plan["opening_check"] = {**tries[-1], "tries": tries}
    check_cold_record(plan, words, n)
    return plan, n, b_cur


def cold_check_existing(house: Path, out: Path) -> int:
    """--cold-check: one stranger-test call on the cold open of the plan as it is. The plan is not re-planned; only
    its opening_check record is written (backed up first). Exit 3 when the opening fails."""
    plan = load_json(out)
    words = join_tokens(load_json(house / "words_large.json"))
    check_dir = house / "_plan_check"
    check_dir.mkdir(exist_ok=True)
    backend, backend_name, model = brain_backend()

    def call(label, sys_, user_, schema, cache):
        res = backend.complete(sys_, user_, schema, label)
        (check_dir / cache).write_text(json.dumps({"label": label, "answer": res}, indent=1), encoding="utf-8")
        return res

    rec = run_cold_check(call, plan, words, "existing")
    plan["opening_check"] = {**rec, "tries": [rec]}
    shutil.copy2(out, out.with_name(f"{out.name}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}"))
    out.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"stranger test {'PASS' if rec['pass'] else 'FAIL'}: {rec['line'][:100]!r} - "
          f"{rec['missing'] or rec['reason']}")
    return 0 if rec["pass"] else 3


def audience_user(user: str) -> str:
    """The channel's own audience evidence (research/AUDIENCE_LESSONS.md editor brief, incl. its long-form section),
    appended to the planner's message the way the Short editor gets `audience_evidence`. Nothing when there is none."""
    from boydclips.audience import editor_brief
    brief = editor_brief()
    if not brief:
        return user
    return (user + "\n\n=== AUDIENCE EVIDENCE (what real viewers of THIS channel did - evidence, never a template; "
            "the long-form section applies to this video) ===\n" + brief)


def rendered_summary(plan: dict) -> dict:
    """The editing decisions of the plan that was rendered, as the renderer read them."""
    keys = ("edit", "cuts", "cold_open", "react", "two_shots", "boyd_shots", "pushes", "push", "punches", "replays",
            "pages", "overlays")
    return {k: plan[k] for k in keys if k in plan}


def revise_from_watch(call, prep, date, words, extra_names, system, user, base, watch, rendered):
    """Brain call 1c: the rendered plan's answer + the watch-back's notes -> a revised answer, with one blocker
    repair. A revision that still has blockers is written with them, and the render refuses it (exit 3)."""
    # The saved model answer can predate a manually selected intro route. The
    # rendered plan is authoritative for that choice and its attached photo.
    base = dict(base)
    if rendered.get("opening"):
        base["opening"] = rendered["opening"]
    else:
        base.pop("opening", None)
    mugshot = (rendered.get("intro") or {}).get("mugshot")

    def assemble_revision(answer):
        plan = assemble(prep, answer, date)
        if mugshot:
            plan["intro"]["mugshot"] = mugshot
        return plan

    rev_user = (user + "\n\n=== YOUR PLAN ANSWER (revise this; same shape) ===\n" + json.dumps(base, indent=1) +
                "\n\n=== THE PLAN AS IT WAS RENDERED (after the checks clipped, moved or dropped things - the "
                "watch-back describes THIS) ===\n" + json.dumps(rendered_summary(rendered), indent=1) +
                "\n\n=== THE WATCH-BACK OF THE FINISHED RENDER ===\n" + watch_notes_text(watch))
    if mugshot:
        rev_user += ("\n\nThe case-file intro retains its attached mugshot: " + str(mugshot) +
                     ". Keep the name cue and photo visible; do not replace this intro with an alternate opening. "
                     "The attachment is preserved by the revision code, not generated by the model.")
    brief = system + "\n\n" + EDIT_BRIEF + "\n\n" + WATCH_BRIEF
    b = call("house_watch_revise", brief, rev_user, EDIT_SCHEMA, "brain_watch_revise.json")
    if b is None:
        raise SystemExit("--revise: the revision call returned nothing")
    notes = b.pop("editor_notes", "")
    plan = assemble_revision(b)
    n = run_checks(plan, words, extra_names)
    if n.blockers:
        rep_user = (rev_user + "\n\n=== YOUR REVISED PLAN ===\n" + json.dumps(b, indent=1) +
                    "\n\n=== PROBLEMS THE CHECKS FOUND (fix every one; keep your edits otherwise) ===\n" +
                    "\n".join(f"- {x}" for x in n.to_brain()))
        b2 = call("house_watch_repair", brief, rep_user, EDIT_SCHEMA, "brain_watch_repair.json")
        if b2 is not None:
            notes2 = b2.pop("editor_notes", "")
            plan2 = assemble_revision(b2)
            n2 = run_checks(plan2, words, extra_names)
            if len(n2.blockers) <= len(n.blockers):
                plan, n, b, notes = plan2, n2, b2, notes2 or notes
    plan["editor_notes"] = notes
    return plan, n, b


def watch_notes_text(watch: dict) -> str:
    """The watch-back's verdict and notes as plain lines for the editor."""
    out = [f"verdict: {watch.get('verdict')}", f"as a viewer: {watch.get('viewer_summary', '')}"]
    for k in ("opening", "ending"):
        v = watch.get(k) or {}
        if v:
            out.append(f"{k}: {'works' if v.get('works') else 'does NOT work'} - {v.get('note', '')}")
    for x in watch.get("notes") or []:
        sa, sb = x.get("src_a"), x.get("src_b")
        src = f"source {sa:.1f}-{sb:.1f}" if isinstance(sa, (int, float)) and isinstance(sb, (int, float)) and sb > 0 \
            else "no source time (cold open / sting / intro / outro)"
        out.append(f"- [{x.get('severity')}/{x.get('kind')}] video {float(x.get('final_s') or 0):.1f}s, {src}: "
                   f"{x.get('problem')} -> fix: {x.get('fix')}")
    return "\n".join(out)


def render_stamp(plan_path: Path, words_path: Path) -> str:
    """The stamp house_longform.plan_stamp() puts on a render (and its timeline): the plan file's bytes + the
    words file's bytes."""
    import hashlib
    h = hashlib.sha256(Path(plan_path).read_bytes())
    h.update(Path(words_path).read_bytes() if Path(words_path).is_file() else b"")
    return h.hexdigest()


def finish_plan(a, house, out, review, check_dir, prep, case_file, raw_words, words, speaker_rows, extra_names,
                plan, n, b_final, vo_est, times, t_all, backend_name, model, call):
    """Captions, placement and the write - the same for a fresh plan and a watch-back revision."""

    # 2. captions first: a caption fix moves words, which moves the silence trims and so every overlay's body time
    t0 = time.time()
    cap, cap_count, cap_probs = captions_check(plan, raw_words, speaker_rows, check_dir)
    spans = suspicious_spans(cap["lines"])
    LOG.info("captions: %d lines, %d suspicious spans; re-listening with medium.en", len(cap["lines"]), len(spans))
    relisten(spans, repo_path(prep["source"]), float(prep["offset"]))
    times["relisten"] = time.time() - t0
    fixes = []
    if not a.no_brain_captions:
        terms = name_terms(plan, extra_names)
        cap_user = caption_prompt(case_file, cap["lines"], spans)
        (check_dir / "brain_captions_prompt.txt").write_text(CAP_SYSTEM + "\n\n=====USER=====\n" + cap_user, encoding="utf-8")
        b3 = call("house_captions", CAP_SYSTEM, cap_user, CAP_SCHEMA, "brain_captions.json")
        if b3 is None:
            n.warnings.append("caption review skipped: no saved brain answer for these exact caption lines")
        else:
            fixes = validate_caption_fixes(b3["fixes"], cap["lines"], plan, terms, n, spans, case_file, words)
            plan["caption_fixes"] = [f[:3] for f in fixes]
            if b3.get("notes"):
                n.warnings.append(f"caption reviewer notes: {b3['notes']}")
    plan["caption_fixes_why"] = [{"a": f[0], "b": f[1], "line": f[3], "heard": f[4], "kind": f[5], "why": f[6],
                                  "evidence": f[7]}
                                 for f in fixes]

    # 3. placement against the real solver, on the final captions
    t0 = time.time()
    try:
        status, res, runs = solve_placements(plan, check_dir, n)
    except RendererError as exc:
        n.blockers.append(str(exc))
        status, res, runs = [{"status": "missing"}] * len(plan["overlays"]), {"dur": None}, 0
    times["placement"] = time.time() - t0
    LOG.info("placement: %d renderer runs, %d overlays placed", runs, sum(s["status"] == "placed" for s in status))
    t0 = time.time()
    cap, cap_count, cap_probs = captions_check(plan, raw_words, speaker_rows, check_dir)   # the final caption lines
    if res.get("dur") is not None and abs(res["dur"] - cap["dur"]) > 0.05:
        cap_probs.append(f"body length: renderer {res['dur']} s, mirror {cap['dur']:.1f} s")
    for p in plan.get("pages", []):                  # the page text after caption fixes still fits the frame
        h = page_height(page_words(p["spans"], cap["words"]))
        if h is not None and h > PAGE_MAX_H:
            n.blockers.append(f"page {p['title']!r} {p['spans']} is {h:.0f} px tall after the caption fixes "
                              f"(frame holds {PAGE_MAX_H})")
    times["captions_check"] = time.time() - t0
    unmasked = unmasked_names(plan, words, given_names())

    # 4. write
    plan["plan_check"] = {"tool": "tools/house_plan.py", "written": f"{dt.datetime.now():%Y-%m-%d %H:%M}",
                          "brain": f"{backend_name} {model}".strip(), "blockers": n.blockers,
                          "placement_runs": runs, "caption_lines": cap_count,
                          # what the planner wrote; a hand edit changes the plan's fingerprint, and a changed or
                          # missing stamp keeps it from being re-planned over (--replan)
                          "planner_sha256": plan_fingerprint(plan)}
    if out.exists():
        bak = out.with_name(f"{out.name}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(out, bak)
        LOG.info("backed up the existing %s to %s", out.name, bak.name)
    out.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    if b_final is not None:                                # what --revise starts from after a watch-back
        (check_dir / "brain_final.json").write_text(json.dumps(
            {"planner_sha256": plan["plan_check"]["planner_sha256"], "answer": b_final}, indent=1,
            ensure_ascii=False), encoding="utf-8")
    times["total"] = time.time() - t_all
    info = {"house": house, "out": out, "backend": backend_name, "model": model, "words": words, "spans": spans,
            "fixes": fixes, "cap_count": cap_count, "cap_probs": cap_probs, "times": times, "vo_est": vo_est,
            "unmasked": unmasked, "no_brain_captions": a.no_brain_captions}
    write_review(review, plan, n, info, cap, status)
    LOG.info("wrote %s and %s (%d blockers, %d warnings, %d dropped) in %.0f s", out.name, review.name,
             len(n.blockers), len(n.warnings), len(n.dropped), times["total"])
    return 3 if n.blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
