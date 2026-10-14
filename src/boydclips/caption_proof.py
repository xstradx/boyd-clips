"""Caption proof for the Short: name mask, AI proofread, second listen, hard block.

Nathan 2026-10-05 ("the subtitles correct"; approved "Subtitle proofread + name
block: AI proofread checked by a second listen; no render with a name or
unchecked word"). Observed on the shipped poll-worker Short (QfKjHJ1A4KM:8182):
the defendant's full name on screen while Boyd read the confession, "WELL THIS /
TEXAS." for "Well, this is Texas", and no layer that could fix a word - the
Short editor (payoff_editor) only chooses line numbers.

What this module does to the Short's DISPLAY word stream (the audio is never
touched):

1. NAME MASK. Names to hide come from the case (defendant_name), the case's
   house plan when one exists (names_masked, records-checked intro name), the
   proofreader's own list of names it read in the stream, and the caller's
   extra names. A run of name words shows as one placeholder, the rest are
   dropped - the long-form's names_masked convention (first word -> "[his
   name]", surname -> ""). The Short's caption layer strips anything in square
   brackets (render.strip_caption_artifact), so the placeholder is drawn in
   round brackets: "(his name)". Judge Stephanie Boyd's own name stays.
2. AI PROOFREAD. One call to the configured analyzer backend with the case file
   and the numbered word stream; it returns word-range fixes {start, end, text}
   and the names it found.
3. SECOND LISTEN. Every fix is checked against the audio: the exact source span
   (+-0.3 s) is cut from the Short's source and re-transcribed with
   faster-whisper large-v3 twice - with the proposed text as initial_prompt and
   without any prompt - and again with +-2.5 s and +-4 s of context (large-v3
   often hears nonsense on a 1-2 s slice), plus medium.en as an independent
   ear on the context windows. Every window is clipped to the Short's kept
   stretch, so the ear hears what the Short plays. Only the decoded words
   between the span's stream neighbours count. A fix is accepted only when a
   decode hears it (most of its words, F1 better than the original's); a
   prompted decode alone counts only when confident and no unprompted decode
   confidently sides with the original (a prompt can be parroted back).
   Word timings are kept: a same-length fix keeps every word's time; a fix
   with a different word count takes the decode's word times inside the
   original span, or spreads inside it, never before the span starts.
4. PROFANITY. Every display word goes through censor.censor.
5. HARD BLOCK. The verdict holds the Short when a listed name or an obvious
   full name survives in the display text, when a fix the proofreader marked
   must_fix could not be verified, or when the proofread could not run.

The proofread runs once per Short: the AI answer and every listen are cached
in review_dir/caption_proof.json by a hash of the stream's words, so a
render-watch re-render does not call the AI again.
"""
from __future__ import annotations

import hashlib
import json
import math
import logging
import re
import tempfile
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable, Sequence

from .censor import censor, has_profanity

log = logging.getLogger("boydclips.caption_proof")

VERSION = "caption_proof_v1"
CACHE_NAME = "caption_proof.json"
ROOT = Path(__file__).resolve().parents[2]
GIVEN_NAMES = ROOT / "config" / "given_names.txt"

PAD_S = 0.3                 # the second listen hears the fix's span +- this
# ... and once more with this much context either side: on a 1-2 s slice large-v3 often hears nonsense
# (measured 2026-10-05 on "Well, this is Texas": the +-0.3 s slice decoded "Well, there's a bit of this.",
# the +-2.5 s window "Well, this is Texas."). Only words inside the fix's own span are judged in either.
CONTEXT_S = 2.5
# A second, independent ear: the original captions came from large-v3 itself, so its own re-decode tends to
# repeat them. medium.en heard "Well, this is Texas." in both context windows where large-v3 heard
# "this Texas." (2026-10-05); large-v3-turbo agreed with medium.en.
SECOND_MODELS = ("medium.en",)
WIDE_S = 4.0                # a third window: the decode of a word this short shifts with the window's edges
DEFAULT_PLACEHOLDER = "[name]"
ALLOWED_NAMES = {"stephanie", "boyd"}        # the judge's name is on screen by design
MAX_FIX_WORDS = 14          # a proofread fix replaces at most this many words

# Capitalised words that are not people: places on this docket, titles, the
# court's own vocabulary, months and days. A full-name run made only of these
# is not a name.
NOT_NAMES = frozenset("""
texas bexar county san antonio austin dallas houston el paso fort worth harris travis tarrant hidalgo comal
guadalupe kendall medina atascosa wilson uvalde laredo corpus christi
georgia south north carolina dakota new york mexico california florida louisiana oklahoma arkansas tennessee
alabama mississippi virginia west washington oregon nevada arizona colorado utah idaho montana wyoming nebraska
kansas missouri iowa minnesota wisconsin illinois indiana ohio michigan kentucky pennsylvania jersey maryland
delaware connecticut massachusetts vermont maine hampshire rhode island alaska hawaii america american united
states usa us u.s. army navy marine marines corps air force military coast guard
state court district judge honor your sir ma'am officer deputy detective sergeant sheriff police department
office county's city town street road avenue highway interstate loop drive lane boulevard park church school
college university hospital center walmart hEB h-e-b heb target home depot lowe's mcdonald's whataburger
pizza hut domino's dominos taco bell burger king wendy's starbucks subway kroger walgreens cvs costco sam's
t-mobile verizon sprint at&t cricket metropcs amazon uber lyft doordash facebook instagram snapchat tiktok youtube
google iphone samsung toyota nissan honda
cps tdcj ice fbi dps dwi dui bac ua uas pti saf safp safpf
january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday christmas thanksgiving easter
god christ lord bible okay ok alright all right yes no yeah nope
english spanish mexican black white hispanic latino
the a an and or but of in on at to for with by from is are was were be
""".split())

# Titles that make the next capitalised word a person's name.
TITLES = frozenset({"mr", "mrs", "ms", "miss", "mister", "dr", "officer", "deputy", "detective", "sergeant",
                    "sgt", "trooper", "attorney", "counselor", "lieutenant", "lt", "captain", "agent"})

# Given names (config/given_names.txt) that are also everyday words: masked only
# where they read as a name (mid-sentence and capitalised, beside another
# capitalised word or after a title).
COMMON_WORD_NAMES = frozenset({
    "mark", "grant", "chase", "bill", "faith", "joy", "summer", "dawn", "rose", "ray", "lee", "rob", "rod", "jan",
    "jay", "max", "miles", "gene", "may", "june", "april", "august", "autumn", "angel", "destiny", "charity",
    "grace", "hunter", "taylor", "jordan", "dallas", "austin", "brooke", "holly", "penny", "rocky", "chance",
    "cole", "drew", "harry", "frank", "guadalupe", "jesus", "will", "carter", "mason", "christian", "justice",
    "sierra", "savannah", "crystal", "amber", "cliff", "clay", "dale", "glen", "glenn", "lance", "pat", "sky",
    "tex", "tiger", "rex", "precious", "heaven", "king", "major", "noel", "ivy", "jade", "ruby", "pearl",
    "bailey", "beau", "beverly", "brandy", "carol", "colby", "dakota", "dean", "earl", "eve", "ginger",
    "hope", "iris", "jack", "jean", "jewel", "joe", "kelly", "kerry", "lane", "lincoln", "marshall", "misty",
    "norman", "page", "paige", "parker", "perry", "price", "reed", "rich", "robin", "ross", "sally", "sandy",
    "shelby", "sterling", "stone", "terry", "tony", "tracy", "tyson", "van", "violet", "wade", "wayne", "wells",
    "whitney", "willie", "wyatt", "young", "allen", "angela", "nolan",
})

KINDS = ["misheard", "missing_word", "extra_word", "hallucinated", "unintelligible", "other"]

_STR = {"type": "string"}
_INT = {"type": "integer"}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "fixes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"start": _INT, "end": _INT, "text": _STR,
                           "kind": {"type": "string", "enum": KINDS},
                           "must_fix": {"type": "boolean"}, "reason": _STR},
            "required": ["start", "end", "text", "kind", "must_fix", "reason"]}},
        "names": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"start": _INT, "end": _INT, "replacement": _STR, "who": _STR},
            "required": ["start", "end", "replacement", "who"]}},
        "notes": _STR,
    },
    "required": ["fixes", "names", "notes"],
}

SYSTEM = """You proofread the burned-in captions of one YouTube Short cut from a Judge Stephanie Boyd hearing
(187th District Court, Bexar County, Texas) for Texas Trial Tracker. The captions come from faster-whisper large-v3.
Every word is numbered: [k]word. The channel owner's standing rules for captions:
- Real quotes only. Fix a word only when the transcript plainly misheard it and the context of the case and the
  sentence tells you what was said ("you literally know the context, you can put 2 and 2 together"): a word that
  makes no sense where a case term, a place, a program or a plain everyday word fits both the sound and the story,
  or a short word the recogniser dropped ("this Texas" where she says "this is Texas").
- Never a guessed quote. If you cannot tell what was said, leave the words alone. Do not polish grammar, do not
  remove stammers or repeated words a person really said, do not add words nobody said, do not rewrite a line that
  is right. Most lines are right: an empty fixes list is a normal answer.
- A word that was never said (a recogniser hallucination) can be removed: text "".
- No names of the defendant or any third party in caption text. Judge Boyd's own name is fine. List EVERY person's
  name in the stream under names (first and last name words, nicknames, a name in a document she reads aloud),
  with a replacement placeholder in square brackets like "[his name]", "[her name]", "[the complainant]",
  "[his lawyer]". Never write a name inside a fix's text.
- Profanity stays as said; the renderer censors it. Numbers as digits.
Each fix: start and end are the word numbers of the words it replaces (inclusive, one speaker, at most 14 words),
text is the COMPLETE corrected text of exactly those words with their punctuation, kind says what was wrong,
must_fix is true only when the caption as it stands misstates what was said in a way a viewer would be misled by
(a wrong word, a dropped word that changes the sense), and reason says what you heard in the context. Every fix is
checked by an independent second listen of that exact audio; a fix the audio does not support is thrown away."""

Listen = Callable[[float, float, "str | None"], list[dict[str, Any]]]


# ---------------------------------------------------------------- tokens


def _core(w: str) -> str:
    return str(w).strip(".,?!;:\"()[]{}").strip("'")


def _base(core: str) -> str:
    low = core.lower()
    if low.endswith("'s"):
        return core[:-2]
    return core


_NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
        "8": "eight", "9": "nine", "10": "ten", "11": "eleven", "12": "twelve", "20": "twenty", "100": "hundred"}


def norm_tokens(text: str) -> list[str]:
    """Lower-case comparison tokens: punctuation off, hyphens split, small numbers as words."""
    out = []
    # a contraction the aligner split ("y 'all", "ma 'am") is one spoken word: compared as "y'all"
    # against the second listen (target repair, 2026-10-07)
    text = re.sub(r"\s+'(all|am|s|t|re|ve|ll|d|m)\b", r"'\1", str(text).replace("\u2019", "'"),
                  flags=re.IGNORECASE)
    for w in re.split(r"[\s\-]+", text):
        w = re.sub(r"[^a-z0-9']", "", w.lower()).strip("'")
        if not w:
            continue
        out.append(_NUM.get(w, w))
    return out


def f1(target: Sequence[str], got: Sequence[str]) -> float:
    if not target and not got:
        return 1.0
    if not target or not got:
        return 0.0
    m = sum(b.size for b in SequenceMatcher(None, list(target), list(got), autojunk=False).get_matching_blocks())
    if not m:
        return 0.0
    p, r = m / len(got), m / len(target)
    return round(2 * p * r / (p + r), 3)


def recall(target: Sequence[str], got: Sequence[str]) -> float:
    """Share of the target's tokens heard, in order."""
    if not target:
        return 1.0
    m = sum(b.size for b in SequenceMatcher(None, list(target), list(got), autojunk=False).get_matching_blocks())
    return round(m / len(target), 3)


def stream_key(stream: Sequence[dict[str, Any]]) -> str:
    rows = [[x.get("i"), str(x["w"]), round(float(x.get("src_t") or 0.0), 2)] for x in stream]
    return hashlib.sha256(json.dumps([VERSION, rows], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]


def _src_e(x: dict[str, Any]) -> float:
    return float(x["src_t"]) + max(0.02, float(x.get("e", x["t"])) - float(x["t"]))


# ---------------------------------------------------------------- names


def given_names() -> set[str]:
    try:
        return {w for line in GIVEN_NAMES.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
                for w in line.split()}
    except OSError:
        return set()


def display_placeholder(rep: str) -> str:
    """The long-form placeholder "[his name]" as the Short draws it: "(his name)" (the Short's caption layer
    strips square brackets). Lower-case, letters and spaces only; "" stays "" (the word is dropped)."""
    rep = str(rep or "").strip()
    if not rep:
        return ""
    inner = re.sub(r"[^a-z' -]", "", rep.strip("[]() ").lower()).strip()
    return f"({inner or 'name'})"


def _name_words(name: str) -> list[str]:
    skip = {"state", "of", "texas", "v", "vs", "the", "jr", "sr", "ii", "iii", "iv"}
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]+", str(name or ""))
            if len(w) > 1 and w.lower() not in skip and w.lower() not in ALLOWED_NAMES]


def collect_names(case: dict[str, Any] | None = None, review_dir: Path | None = None,
                  extra: Sequence[str] | dict[str, str] = ()) -> dict[str, dict[str, str]]:
    """{lower word: {"rep": placeholder for the first word of a run, "source": where it came from}}."""
    names: dict[str, dict[str, str]] = {}

    def add(full: str, rep: str, source: str) -> None:
        for j, w in enumerate(_name_words(full)):
            low = _base(w).lower()
            if low in ALLOWED_NAMES or len(low) < 2:
                continue
            if low not in names:
                names[low] = {"rep": rep if j == 0 else "", "source": source}
            elif j == 0 and not names[low]["rep"] and rep:
                names[low]["rep"] = rep

    case = case or {}
    if case.get("defendant_name") and str(case["defendant_name"]).lower() not in ("unknown", "?"):
        add(str(case["defendant_name"]), "[his name]", "case.defendant_name")
    for key in ("names", "third_party_names", "party_names"):
        for n in case.get(key) or []:
            add(str(n.get("name") if isinstance(n, dict) else n), "[name]", f"case.{key}")
    if review_dir is not None:
        for rep_name, rep, source in _house_names(Path(review_dir)):
            add(rep_name, rep, source)
    if isinstance(extra, dict):
        for k, v in extra.items():
            add(k, v, "extra")
    else:
        for k in extra:
            add(k, DEFAULT_PLACEHOLDER, "extra")
    return names


def _house_names(review_dir: Path) -> list[tuple[str, str, str]]:
    """The case's long-form plan: names_masked (one entry per word, "" = dropped) and the records-checked
    intro name. Read-only; absent for a Short built before the house plan."""
    out: list[tuple[str, str, str]] = []
    try:
        from .house import house_dir
        hdir = house_dir(review_dir)
    except Exception:  # noqa: BLE001 - not a case folder (tests, scratch)
        return out
    plan_p = hdir / "EDIT_PLAN.json"
    try:
        plan = json.loads(plan_p.read_text(encoding="utf-8")) if plan_p.is_file() else {}
    except (OSError, ValueError):
        plan = {}
    rec = (plan.get("intro") or {}).get("name_record") or {}
    if (plan.get("intro") or {}).get("name_verified") and rec.get("name"):
        out.append((str(rec["name"]), "[his name]", "house intro.name_record (records-checked)"))
    for k, v in (plan.get("names_masked") or {}).items():
        if "(?)" in k:
            continue
        out.append((k, str(v or ""), "house names_masked"))
    return out


def _sentence_initial(stream: Sequence[dict[str, Any]], k: int) -> bool:
    if k == 0:
        return True
    prev = str(stream[k - 1]["w"]).rstrip("\"')")
    return prev.endswith((".", "?", "!")) or stream[k - 1].get("speaker") != stream[k].get("speaker")


def _capitalised(w: str) -> bool:
    c = _core(w)
    return bool(c) and c[0].isupper() and c.lower() not in ("i", "i'm", "i've", "i'd", "i'll")


def find_names(stream: Sequence[dict[str, Any]], names: dict[str, dict[str, str]],
               given: set[str] | None = None) -> list[dict[str, Any]]:
    """Every word that reads as a person's name: [{k, word, why, listed}]. listed=True for the case's own
    names and the given-names list (masked), False for an obvious full name no list knows (blocks)."""
    given = given_names() if given is None else given
    given_low = {g.lower() for g in given}
    hits: dict[int, dict[str, Any]] = {}
    toks = [str(x["w"]) for x in stream]
    for k, w in enumerate(toks):
        if w.startswith("("):
            continue                                    # an earlier mask's placeholder
        core = _core(w)
        low = _base(core).lower()
        if not low or low in ALLOWED_NAMES:
            continue
        if low in names:
            hits[k] = {"k": k, "word": w, "why": names[low]["source"], "listed": True}
            continue
        if not _capitalised(w) or low in NOT_NAMES:
            continue
        nxt = toks[k + 1] if k + 1 < len(toks) else ""
        prv = _core(toks[k - 1]).lower().rstrip(".") if k else ""
        beside_cap = (_capitalised(nxt) and _core(nxt).lower() not in NOT_NAMES and not _sentence_initial(stream, k + 1)) \
            or (k > 0 and _capitalised(toks[k - 1]) and not _sentence_initial(stream, k)
                and _core(toks[k - 1]).lower() not in NOT_NAMES)
        after_title = prv in TITLES
        if k > 0 and toks[k - 1].startswith("(") and not re.search(r"[.,?!;:]$", toks[k - 1])                 and not _sentence_initial(stream, k):
            hits[k] = {"k": k, "word": w, "why": "capitalised right after a masked name", "listed": False}
            continue
        if _base(core) in given and low in given_low:
            if low in COMMON_WORD_NAMES and not ((beside_cap or after_title) and not _sentence_initial(stream, k)):
                continue
            hits[k] = {"k": k, "word": w, "why": "given_names.txt", "listed": True}
            continue
        if after_title and low not in TITLES:
            hits[k] = {"k": k, "word": w, "why": f"after the title {prv!r}", "listed": False}
            continue
        if beside_cap and low not in TITLES and (not _sentence_initial(stream, k) or (
                _capitalised(nxt) and not _sentence_initial(stream, k + 1))):
            hits[k] = {"k": k, "word": w, "why": "capitalised full-name run", "listed": False}
    # a name run: a capitalised word right after a listed name word is its surname
    for k in sorted(hits):
        j = k + 1
        if not hits[k]["listed"]:
            continue
        while j < len(toks) and (j not in hits or not hits[j]["listed"]) and _capitalised(toks[j]) and _core(toks[j]).lower() not in NOT_NAMES \
                and not _sentence_initial(stream, j) and not re.search(r"[.,?!;:]$", toks[j - 1]):
            hits[j] = {"k": j, "word": toks[j], "why": f"surname after {toks[k]!r}", "listed": hits[k]["listed"]}
            j += 1
    return [hits[k] for k in sorted(hits)]


def mask_names(stream: list[dict[str, Any]], ks: dict[int, str], tag: str = "name"
               ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Replace each run of name positions ks {k: placeholder} with one placeholder word (the run's first
    placeholder, or "(name)"), the other words dropped. Returns (stream, masks)."""
    out: list[dict[str, Any]] = []
    masks: list[dict[str, Any]] = []
    k = 0
    n = len(stream)
    while k < n:
        if k not in ks:
            out.append(stream[k])
            k += 1
            continue
        j = k
        while j + 1 < n and j + 1 in ks and stream[j + 1].get("speaker") == stream[k].get("speaker") \
                and not re.search(r"[.?!;:]$", str(stream[j]["w"])):
            j += 1
        run = stream[k:j + 1]
        reps = [ks[m] for m in range(k, j + 1) if ks[m]]
        rep = display_placeholder(reps[0]) if reps else display_placeholder(DEFAULT_PLACEHOLDER)
        last = str(run[-1]["w"])
        tail = re.search(r"[.,?!;:\"']*$", last).group(0)
        poss = "'s" if _core(last).lower().endswith("'s") else ""
        new = dict(run[0], w=rep + poss + tail, e=run[-1].get("e", run[-1]["t"]), proof=tag)
        out.append(new)
        masks.append({"k": [k, j], "said": " ".join(str(x["w"]) for x in run), "shown": new["w"],
                      "t": round(float(run[0]["t"]), 3)})
        k = j + 1
    return out, masks


# ---------------------------------------------------------------- the proofreader


def stream_lines(stream: Sequence[dict[str, Any]], gap_s: float = 0.6) -> list[tuple[int, int]]:
    lines: list[tuple[int, int]] = []
    a = 0
    for k in range(1, len(stream) + 1):
        if k == len(stream) or stream[k].get("speaker") != stream[k - 1].get("speaker") \
                or float(stream[k]["t"]) - float(stream[k - 1].get("e", stream[k - 1]["t"])) > gap_s:
            lines.append((a, k))
            a = k
    return lines


def prompt(stream: Sequence[dict[str, Any]], case_file: str = "", names: dict[str, dict[str, str]] | None = None,
           max_case_chars: int = 14000, request: str = "") -> str:
    out = ["=== CASE FILE ===", (case_file or "(none)")[:max_case_chars], ""]
    if request.strip():
        # `boyd repair-short --reason` (2026-10-07: a requested caption correction never reached the proofreader).
        # A fix proposed for it is still checked by the second listen like any other.
        out += ["=== REQUESTED CORRECTION (operator's repair request: propose a fix for every caption word it "
                "names; the audio decides) ===", request.strip(), ""]
    if names:
        out += ["=== NAMES ALREADY KNOWN (masked in captions; list them under names wherever they appear) ===",
                ", ".join(sorted(names)), ""]
    out.append("=== THE SHORT'S CAPTION WORDS (L## [output start-end s] SPEAKER: [k]word ...) ===")
    for n, (a, b) in enumerate(stream_lines(stream), 1):
        spk = str(stream[a].get("speaker") or "?").upper()
        words = " ".join(f"[{k}]{stream[k]['w']}" for k in range(a, b))
        out.append(f"L{n:02d} [{float(stream[a]['t']):.1f}-{float(stream[b - 1].get('e', stream[b - 1]['t'])):.1f}] "
                   f"{spk}: {words}")
    return "\n".join(out)


def ask(analyzer: Any, user: str) -> dict[str, Any]:
    """One structured call through the pipeline's analyzer (budgeted and logged like every other stage)."""
    if hasattr(analyzer, "_complete"):
        if hasattr(analyzer, "prompt_versions"):
            analyzer.prompt_versions["caption_proof"] = VERSION
        return analyzer._complete("caption_proof", VERSION, SYSTEM, user, SCHEMA)
    return analyzer.complete(SYSTEM, user, SCHEMA, "caption_proof")      # a bare llm backend


# ---------------------------------------------------------------- the second listen


def whisper_listen(source: Path, offset: float, model: str = "large-v3") -> Listen:
    """listen(src_a, src_b, prompt) -> [{w, t, e, p}] in source seconds: faster-whisper (short_align's shared
    model) on the exact source slice, temperature 0, no VAD (the slice is already the span)."""
    from . import short_align

    def listen(a: float, b: float, initial_prompt: str | None) -> list[dict[str, Any]]:
        m, _dev = short_align.model(model)
        with tempfile.TemporaryDirectory(prefix="boyd-proof-") as td:
            wav = short_align.extract_audio(Path(source), a - float(offset), b - a, Path(td) / "slice.wav")
            segs, _info = m.transcribe(str(wav), language="en", word_timestamps=True, vad_filter=False,
                                       beam_size=5, temperature=0.0, condition_on_previous_text=False,
                                       initial_prompt=initial_prompt or None)
            rows = []
            for s in segs:
                for w in (s.words or []):
                    tok = w.word.strip()
                    if tok:
                        rows.append({"w": tok, "t": round(a + float(w.start), 3), "e": round(a + float(w.end), 3),
                                     "p": round(float(w.probability), 3)})
        return rows
    return listen


def _inside(rows: Sequence[dict[str, Any]], a: float, b: float, slack: float = 0.1) -> list[dict[str, Any]]:
    return [r for r in rows if a - slack <= (float(r["t"]) + float(r["e"])) / 2 <= b + slack]


def _first_tok(w: str) -> str:
    return (norm_tokens(w) or [""])[0]


def span_rows(rows: Sequence[dict[str, Any]], a: float, b: float,
              anchors: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The decoded words that stand for the fix's span [a, b]: the words between the decode's copy of the
    stream word just before the span and the one just after it (each found within 0.7 s of where the stream
    has it), so a decode whose timestamps drift a little still lines up; by time where no neighbour is
    found."""
    anchors = anchors or {}
    li = ri = None
    if anchors.get("left"):
        tok, t = anchors["left"]
        near = [i for i, r in enumerate(rows) if _first_tok(r["w"]) == tok and abs(float(r["t"]) - t) <= 0.7]
        li = min(near, key=lambda i: abs(float(rows[i]["t"]) - t)) if near else None
    if anchors.get("right"):
        tok, t = anchors["right"]
        near = [i for i, r in enumerate(rows) if _first_tok(r["w"]) == tok and abs(float(r["t"]) - t) <= 0.7
                and (li is None or i > li)]
        ri = min(near, key=lambda i: abs(float(rows[i]["t"]) - t)) if near else None
    if li is not None and ri is not None:
        return list(rows[li + 1:ri])
    # one neighbour only (the span ends or starts the Short): the decoded words on the open side are taken by
    # count, as many as the longer reading plus one, and only those starting within 0.5 s of the span
    n_max = int(anchors.get("n_max") or 0) + 1
    if li is not None:
        return [r for r in rows[li + 1:] if float(r["t"]) <= b + 0.5][:n_max]
    if ri is not None:
        return [r for r in rows[:ri] if float(r["e"]) >= a - 0.5][-n_max:]
    return _inside(rows, a, b)


def _mean_p(rows: Sequence[dict[str, Any]]) -> float:
    return round(sum(float(r.get("p", 0.0)) for r in rows) / len(rows), 3) if rows else 0.0


def judge(old: str, new: str, plain: Sequence[dict[str, Any]], prompted: Sequence[dict[str, Any]],
          a: float, b: float, anchors: dict[str, Any] | None = None) -> dict[str, Any]:
    """accepted / rejected / unverified for one fix, from one window's two decodes, judged only on the words
    heard inside the fix's span [a, b] (source s).

    supported: the unprompted decode matches the fix better than the original (F1 >= 0.67, confident), or
    the prompted decode does (F1 >= 0.6, mean p >= 0.5) while the unprompted decode does not confidently side
    with the original; either way at least 3/4 of the fix's words must be heard. contradicted: the unprompted decode, confidently (mean p >= 0.5), matches the original
    clearly better than the fix - the only ground for a rejection."""
    pin, qin = span_rows(plain, a, b, anchors), span_rows(prompted, a, b, anchors)
    ot, nt = norm_tokens(old), norm_tokens(new)
    pt, qt = norm_tokens(" ".join(r["w"] for r in pin)), norm_tokens(" ".join(r["w"] for r in qin))
    pp, qp = _mean_p(pin), _mean_p(qin)
    ev = {"plain": " ".join(r["w"] for r in pin), "prompted": " ".join(r["w"] for r in qin),
          "plain_full": " ".join(r["w"] for r in plain), "prompted_full": " ".join(r["w"] for r in prompted),
          "f1_old_plain": f1(ot, pt), "f1_new_plain": f1(nt, pt),
          "f1_old_prompted": f1(ot, qt), "f1_new_prompted": f1(nt, qt), "plain_mean_p": pp, "prompted_mean_p": qp,
          "recall_new_plain": recall(nt, pt), "recall_new_prompted": recall(nt, qt)}
    if not nt:                                         # a removal: the words must not be in the audio
        if ev["f1_old_plain"] >= 0.5 and pp >= 0.5:
            return dict(ev, status="rejected", contradicted=True, by="unprompted decode hears the words the fix removes")
        if not pt or ev["f1_old_plain"] < 0.34:
            return dict(ev, status="accepted", contradicted=False, by="unprompted decode hears none of the removed words")
        return dict(ev, status="unverified", contradicted=False, by="unprompted decode partly hears the removed words")
    # the original came from this same model, so a plain decode repeating it is weak on its own: it rejects the
    # fix only when the decode told what the fix says (the prompted decode) still does not hear it either
    contradicted = pp >= 0.5 and (ev["f1_old_plain"] - ev["f1_new_plain"] > 0.2 or
                                  (ev["f1_old_plain"] >= 0.6 and ev["f1_old_plain"] > ev["f1_new_plain"]))         and ev["f1_new_prompted"] <= ev["f1_old_prompted"]
    # support needs most of the fix's own words heard (recall >= 0.75): "this is." does not prove
    # "this is Texas." (poll-worker Short, 2026-10-05: the Short's audio there is "Well, this is a different-")
    sup_plain = (ev["f1_new_plain"] >= ev["f1_old_plain"] + 0.05 and ev["f1_new_plain"] >= 0.67 and pp >= 0.4
                 and ev["recall_new_plain"] >= 0.75)
    sup_prompt = (ev["f1_new_prompted"] >= ev["f1_old_prompted"] + 0.05 and ev["f1_new_prompted"] >= 0.6
                  and qp >= 0.5 and ev["recall_new_prompted"] >= 0.75 and not contradicted)
    if sup_plain:
        return dict(ev, status="accepted", contradicted=False, by="unprompted decode")
    if sup_prompt:
        return dict(ev, status="accepted", contradicted=False,
                    by="prompted decode (confident; the unprompted decode does not confidently say otherwise)")
    if contradicted:
        return dict(ev, status="rejected", contradicted=True, by="unprompted decode confidently hears the original")
    return dict(ev, status="unverified", contradicted=False, by="neither decode supports the fix")


def combine(verdicts: dict[str, dict[str, Any]], removal: bool = False, primary: str | None = None) -> dict[str, Any]:
    """One status from every ear's and window's verdict: accepted when a decode heard the fix unprompted, or
    a prompted decode supports it and none confidently contradicts it; rejected when a decode contradicts it
    and none supports it; otherwise unverified. A removal is rejected by any decode that confidently hears
    the words (a decode that drops words proves nothing)."""
    if removal:
        con = [k for k, v in verdicts.items() if v.get("contradicted")]
        if con:
            return {"status": "rejected", "by": f"{con[0]}: {verdicts[con[0]]['by']}", "window": con[0]}
    acc = [k for k, v in verdicts.items() if v["status"] == "accepted"]
    heard = [k for k in acc if verdicts[k]["by"].startswith("unprompted")]
    con = [k for k, v in verdicts.items() if v.get("contradicted")]
    # The independent ear (a model other than the one that wrote the transcript), unprompted and confident,
    # hearing the ORIGINAL better than the fix: the ears disagree, so the source word stands. Burrito run 4
    # (2026-10-07): large-v3 heard "sons" in its narrow windows, medium.en heard "son" (p 0.71) in the wide
    # one, and the caption changed the judge's words to "Y'ALL ARE MY SONS."
    doubt = [k for k, v in verdicts.items() if primary and not k.startswith(primary + "/")
             and float(v.get("plain_mean_p") or 0.0) >= 0.5
             and float(v.get("f1_old_plain") or 0.0) > float(v.get("f1_new_plain") or 0.0)]
    if heard and doubt:
        return {"status": "unverified", "by": f"ears disagree ({heard[0]} hears the fix, {doubt[0]} hears the original)"}
    if heard:                                   # the model heard the fix with no hint: the strongest evidence
        return {"status": "accepted", "by": f"{heard[0]}: {verdicts[heard[0]]['by']}", "window": heard[0]}
    if acc and not con:
        # A decode told what to hear is not proof (2026-10-05: 'anger.' -> 'any.' passed that way): unverified.
        return {"status": "unverified", "by": f"only a prompted decode supports it ({acc[0]})"}
    if con and not acc:
        return {"status": "rejected", "by": f"{con[0]}: {verdicts[con[0]]['by']}", "window": con[0]}
    if acc and con:
        return {"status": "unverified", "by": f"windows disagree ({acc[0]} supports, {con[0]} contradicts)"}
    return {"status": "unverified", "by": "no window supports the fix"}


# ---------------------------------------------------------------- applying a fix


def retime(old: Sequence[dict[str, Any]], new_words: Sequence[str], heard: Sequence[dict[str, Any]],
           tag: str) -> list[dict[str, Any]]:
    """The fix's words with times inside the original span [old[0].t, old[-1].e] (output clock).

    Same word count: every word keeps its measured time. Otherwise a word that matches an old word keeps that
    word's time (the aligner's measurement the reveal gate already trusts); an added word takes the second
    listen's time only when it falls between its placed neighbours, else it shares the slot of the word before
    it (the second half of that word's span) - so nothing is drawn before the span starts and the order never
    reverses. The pipeline's reveal gate still checks every word on the rendered audio."""
    t0, t1 = float(old[0]["t"]), float(old[-1].get("e", old[-1]["t"]))
    shift = float(old[0]["t"]) - float(old[0]["src_t"])          # source -> output inside one segment
    n = len(new_words)
    if n == len(old):
        out = [dict(x, w=w, proof=tag) for x, w in zip(old, new_words)]
        return out
    starts: list[float | None] = [None] * n
    ends: list[float | None] = [None] * n
    base: list[dict[str, Any] | None] = [None] * n
    otok = [_first_tok(x["w"]) for x in old]
    ntok = [_first_tok(w) for w in new_words]
    for op, i1, i2, j1, j2 in SequenceMatcher(None, otok, ntok, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for i, j in zip(range(i1, i2), range(j1, j2)):
                starts[j], ends[j], base[j] = float(old[i]["t"]), float(old[i].get("e", old[i]["t"])), old[i]
    htok = [_first_tok(r["w"]) for r in heard]
    for op, i1, i2, j1, j2 in SequenceMatcher(None, htok, ntok, autojunk=False).get_opcodes():
        if op != "equal":
            continue
        for i, j in zip(range(i1, i2), range(j1, j2)):
            if starts[j] is not None:
                continue
            st = float(heard[i]["t"]) + shift
            lo = max([starts[q] for q in range(j) if starts[q] is not None] or [t0])
            hi = min([starts[q] for q in range(j + 1, n) if starts[q] is not None] or [t1])
            if lo < st < hi:
                starts[j], ends[j] = st, min(float(heard[i]["e"]) + shift, hi)
    j = 0
    while j < n:                                   # the rest, between their placed neighbours
        if starts[j] is not None:
            j += 1
            continue
        m = j
        while m < n and starts[m] is None:
            m += 1
        prev_s = starts[j - 1] if j > 0 else None
        lo = max(ends[j - 1] if j > 0 and ends[j - 1] is not None else t0, t0)
        hi = starts[m] if m < n else t1
        if hi - lo < 0.08 * (m - j):               # no room: the second half of the previous word's slot
            lo = (prev_s + (hi - prev_s) * 0.5) if prev_s is not None else t0
        step = max(0.0, hi - lo) / (m - j)
        for q in range(j, m):
            starts[q], ends[q] = lo + step * (q - j), lo + step * (q - j + 1)
        j = m
    out = []
    prev = t0
    for q, w in enumerate(new_words):
        st = max(prev, float(starts[q]), t0)
        nxt = next((float(starts[r]) for r in range(q + 1, n)), t1)
        en = max(min(float(ends[q] or st), nxt if q + 1 < n else t1), st + 0.02)
        src = base[q] or next((base[r] for r in range(q - 1, -1, -1) if base[r]), old[0])
        out.append(dict(src, w=w, t=round(st, 3), e=round(en, 3), src_t=round(st - shift, 3), proof=tag))
        prev = st
    return out


def _kept_stretch(segments: Sequence[Sequence[float]] | None, a: float, b: float) -> tuple[float, float]:
    """The source range of the Short's kept stretch around [a, b]: abutting segments merged; unbounded when
    the segments are unknown or none holds the span."""
    if not segments:
        return float("-inf"), float("inf")
    merged: list[list[float]] = []
    for s0, s1 in sorted((float(x[0]), float(x[1])) for x in segments):
        if merged and s0 - merged[-1][1] <= 0.02:
            merged[-1][1] = max(merged[-1][1], s1)
        else:
            merged.append([s0, s1])
    for s0, s1 in merged:
        if s0 - 0.05 <= a and b <= s1 + 0.05:
            return s0, s1
    return float("-inf"), float("inf")


def _straddles_cut(words: Sequence[dict[str, Any]]) -> bool:
    shifts = [float(x["t"]) - float(x["src_t"]) for x in words]
    return max(shifts) - min(shifts) > 0.05


# ---------------------------------------------------------------- the whole proof


def _load_cache(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if data.get("version") == VERSION else {"version": VERSION}
    except (OSError, ValueError):
        return {"version": VERSION}


def _save_cache(path: Path, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        log.warning("  caption proof: cache not written (%s)", exc)


def proof(stream: Sequence[dict[str, Any]], *, analyzer: Any = None, case: dict[str, Any] | None = None,
          case_file: str = "", review_dir: Path | None = None, source: Path | None = None, offset: float = 0.0,
          cfg: dict[str, Any] | None = None, listen: Listen | None = None, extra_names: Any = (),
          given: set[str] | None = None, segments: Sequence[Sequence[float]] | None = None
          ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(display stream, report). report["ok"] False with report["hold"] = the reason means the Short must
    not render. Words this changes are new dicts; every other word is the caller's own dict.

    segments: the Short's kept source ranges. Every listening window is clipped to the kept stretch that holds
    the fix, so the second listen hears what the Short plays, never words past a cut (2026-10-05: unclipped,
    the ear heard "This is Texas" said 0.3-0.6 s after the poll-worker Short's last frame)."""
    cfg = dict(cfg or {})
    pad = float(cfg.get("pad_s", PAD_S))
    ctx = float(cfg.get("context_s", CONTEXT_S))
    wide = float(cfg.get("wide_s", WIDE_S))
    stream = list(stream)
    report: dict[str, Any] = {"version": VERSION, "ok": False, "hold": None, "words_in": len(stream),
                              "masks": [], "fixes_accepted": [], "fixes_rejected": [], "fixes_unverified": [],
                              "fixes_invalid": [], "names_left": [], "ai": {}, "cached": False}
    if not stream:
        report.update(ok=True)
        return stream, report
    names = collect_names(case, review_dir, extra_names)
    report["names_known"] = {k: v["source"] for k, v in sorted(names.items())}
    request = str((case or {}).get("edit_request") or "").strip()
    key = stream_key(stream)
    if request:
        # a new request asks the proofreader again instead of reusing the unrequested answer
        key += "-" + hashlib.sha256(request.encode("utf-8")).hexdigest()[:8]
        report["edit_request"] = request
    cache_path = Path(review_dir) / CACHE_NAME if review_dir is not None else None
    cache = _load_cache(cache_path) if cache_path else {"version": VERSION}
    entry = cache.get("streams", {}).get(key) or {}
    report["stream_key"] = key

    # 1. the proofreader (one call per stream, cached)
    ai = entry.get("ai")
    if ai is None and cfg.get("ai", True):
        if analyzer is None:
            ai = {"error": "no analyzer"}
        else:
            try:
                ai = ask(analyzer, prompt(stream, case_file or str((case or {}).get("case_file") or ""), names,
                                         request=request))
            except Exception as exc:  # noqa: BLE001 - recorded; the verdict decides
                ai = {"error": f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"}
        if "error" not in ai and cache_path:
            cache.setdefault("streams", {})[key] = entry = {"ai": ai, "listens": entry.get("listens", {})}
            _save_cache(cache_path, cache)
    else:
        report["cached"] = ai is not None
    ai = ai or {"fixes": [], "names": [], "notes": "proofread off (caption_proof.ai: false)"}
    report["ai"] = {k: v for k, v in ai.items() if k in ("notes", "error")}
    report["ai"]["fixes_proposed"] = len(ai.get("fixes") or [])
    report["ai"]["names_proposed"] = [dict(n, said=" ".join(str(stream[k]["w"]) for k in
                                                           range(max(0, int(n["start"])),
                                                                 min(len(stream), int(n["end"]) + 1))))
                                      for n in ai.get("names") or [] if isinstance(n.get("start"), int)]

    # names the proofreader read in the stream join the mask list
    ai_names: dict[int, str] = {}
    for n in ai.get("names") or []:
        try:
            a_, b_ = int(n["start"]), int(n["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 0 <= a_ <= b_ < len(stream) or b_ - a_ > 5:
            continue
        for k in range(a_, b_ + 1):
            low = _base(_core(stream[k]["w"])).lower()
            if low in ALLOWED_NAMES or not low:
                continue
            ai_names[k] = str(n.get("replacement") or DEFAULT_PLACEHOLDER) if k == a_ else ""
            names.setdefault(low, {"rep": ai_names[k], "source": f"proofreader ({n.get('who', '')})"})

    # 2. the fixes, validated, then each checked by the second listen
    listens = entry.setdefault("listens", {}) if cache_path else {}
    primary = str(cfg.get("model", "large-v3"))
    if callable(listen):
        ears: dict[str, Listen] = {primary: listen}
    elif isinstance(listen, dict):
        ears = dict(listen)
    elif source is not None and cfg.get("second_listen", True):
        ears = {m: whisper_listen(Path(source), float(offset), m)
                for m in [primary, *[x for x in cfg.get("second_models", SECOND_MODELS) if x != primary]]}
    else:
        ears = {}
    listen_fn = ears or None
    used: list[tuple[int, int]] = []
    accepted: list[tuple[int, int, list[str], dict[str, Any]]] = []
    for f in ai.get("fixes") or []:
        rec = {"start": f.get("start"), "end": f.get("end"), "text": f.get("text", ""), "kind": f.get("kind"),
               "must_fix": bool(f.get("must_fix")), "reason": f.get("reason", "")}
        try:
            a_, b_ = int(f["start"]), int(f["end"])
        except (KeyError, TypeError, ValueError):
            report["fixes_invalid"].append(dict(rec, why="no word range"))
            continue
        if not 0 <= a_ <= b_ < len(stream) or b_ - a_ + 1 > MAX_FIX_WORDS:
            report["fixes_invalid"].append(dict(rec, why="word range out of the stream or too long"))
            continue
        old_words = stream[a_:b_ + 1]
        rec["old"] = " ".join(str(x["w"]) for x in old_words)
        rec["t"] = round(float(old_words[0]["t"]), 3)
        if any(not (b_ < u0 or a_ > u1) for u0, u1 in used):
            report["fixes_invalid"].append(dict(rec, why="overlaps another fix"))
            continue
        if len({x.get("speaker") for x in old_words}) > 1:
            report["fixes_invalid"].append(dict(rec, why="crosses a speaker change"))
            continue
        if _straddles_cut(old_words):
            report["fixes_invalid"].append(dict(rec, why="crosses a cut in the Short"))
            continue
        text = " ".join(w for w in str(f.get("text") or "").split() if not re.fullmatch(r"[/|\\]+", w))
        words_new = text.split()
        # never a name in a fix: a name word becomes the placeholder, the rest of its run is dropped
        cleaned: list[str] = []
        for w in words_new:
            if re.fullmatch(r"\[[a-z][a-z' -]{1,30}\][.,?!]*", w):
                cleaned.append(w)
                continue
            low = _base(_core(w)).lower()
            if low in names and low not in ALLOWED_NAMES:
                rec.setdefault("names_masked_in_fix", []).append(w)
                if names[low]["rep"]:
                    cleaned.append(names[low]["rep"] + re.search(r"[.,?!;:]*$", w).group(0))
                continue
            cleaned.append(w)
        if any("[" in w for w in cleaned):
            cleaned = [re.sub(r"\[([a-z' -]+)\]", lambda m: display_placeholder(m.group(1)), w) for w in cleaned]
        words_new = cleaned
        rec["text"] = " ".join(words_new)
        if norm_tokens(rec["text"]) == norm_tokens(rec["old"]) and rec["text"].count(",") == rec["old"].count(","):
            report["fixes_invalid"].append(dict(rec, why="no change"))
            continue
        if len(words_new) > 2 * len(old_words) + 4:
            report["fixes_invalid"].append(dict(rec, why="far longer than what was heard - reads as invented"))
            continue
        if norm_tokens(rec["text"]) == norm_tokens(rec["old"]):
            # punctuation only: nothing to hear, nothing a viewer is misled by - applied without a listen
            rec["verdict"] = {"status": "accepted", "by": "punctuation only (same words)"}
            accepted.append((a_, b_, words_new, rec))
            used.append((a_, b_))
            report["fixes_accepted"].append(rec)
            continue
        if listen_fn is None:
            rec["verdict"] = {"status": "unverified", "by": "no audio to listen to"}
            report["fixes_unverified"].append(rec)
            continue
        sa, sb = float(old_words[0]["src_t"]), _src_e(old_words[-1])
        seg_lo, seg_hi = _kept_stretch(segments, sa, sb)
        # The transcript can end a word early (poll-worker 2026-10-05: "Texas" ran a second past its end), so the
        # judged span of the stretch's last word runs to the stretch's end.
        # Only at the END of a kept stretch: inside a stretch the extra audio belongs to other lines and let a
        # decode "hear" words nobody said ("I would continue" -> "I will defend myself", 2026-10-05).
        nxt = stream[b_ + 1].get("src_t") if b_ + 1 < len(stream) else None
        if (nxt is None or float(nxt) > seg_hi) and math.isfinite(seg_hi) and seg_hi > sb:
            sb = min(seg_hi, sb + 2.0)
        prompt_text = rec["text"].replace("(", "").replace(")", "")
        windows = [(ear, w, wp) for ear in ears for w, wp in (("exact", pad), ("context", ctx), ("wide", wide))
                   if ear == primary or w != "exact"]
        anchors: dict[str, Any] = {}
        shift = float(old_words[0]["t"]) - float(old_words[0]["src_t"])
        for side, kk in (("left", a_ - 1), ("right", b_ + 1)):
            if 0 <= kk < len(stream) and stream[kk].get("src_t") is not None                     and abs(float(stream[kk]["t"]) - float(stream[kk]["src_t"]) - shift) <= 0.05                     and _first_tok(stream[kk]["w"]):
                anchors[side] = (_first_tok(stream[kk]["w"]), float(stream[kk]["src_t"]))
        anchors["n_max"] = max(len(old_words), len(words_new))
        rec["anchors"] = anchors
        verdicts: dict[str, dict[str, Any]] = {}
        heard_by: dict[str, dict[str, Any]] = {}
        failed = None
        for ear, wname, wpad in windows:
            lk = f"{ear}|{sa:.3f}-{sb:.3f}|{wpad}|{seg_lo:.3f}-{seg_hi:.3f}|{prompt_text}"
            heard = listens.get(lk)
            if heard is None:
                try:
                    w0, w1 = max(sa - wpad, seg_lo), min(sb + wpad, seg_hi)
                    heard = {"window": [round(w0, 3), round(w1, 3)],
                             "plain": ears[ear](w0, w1, None),
                             "prompted": ears[ear](w0, w1, prompt_text)}
                    listens[lk] = heard
                except Exception as exc:  # noqa: BLE001
                    failed = f"{ear}: {type(exc).__name__}: {exc}"
                    break
            heard_by[f"{ear}/{wname}"] = heard
            verdicts[f"{ear}/{wname}"] = judge(rec["old"], rec["text"], heard["plain"], heard["prompted"], sa, sb,
                                               anchors)
        if failed:
            rec["verdict"] = {"status": "unverified", "by": f"second listen failed: {failed}"}
            report["fixes_unverified"].append(rec)
            continue
        v = combine(verdicts, removal=not norm_tokens(rec["text"]), primary=primary)
        rec["verdict"] = dict(v, windows=verdicts)
        rec["span_src"] = [round(sa, 3), round(sb, 3)]
        if v["status"] == "accepted":
            wv = verdicts[v["window"]]
            h = heard_by[v["window"]]
            rec["_heard"] = span_rows(h["plain"] if wv["by"].startswith("unprompted") else h["prompted"], sa, sb,
                                      anchors)
            accepted.append((a_, b_, words_new, rec))
            used.append((a_, b_))
            report["fixes_accepted"].append(rec)
        elif v["status"] == "rejected":
            report["fixes_rejected"].append(rec)
        else:
            report["fixes_unverified"].append(rec)
    if cache_path and entry:
        cache.setdefault("streams", {})[key] = entry
        _save_cache(cache_path, cache)

    # 3. apply: fixes first (positions refer to the original stream), names mapped through
    out: list[dict[str, Any]] = []
    name_ks: dict[int, str] = {}
    by_start = {a_: (b_, ws, rec) for a_, b_, ws, rec in accepted}
    k = 0
    while k < len(stream):
        if k in by_start:
            b_, ws, rec = by_start[k]
            heard = rec.pop("_heard", [])
            out += retime(stream[k:b_ + 1], ws, heard, "fix") if ws else []
            k = b_ + 1
            continue
        if k in ai_names:
            name_ks[len(out)] = ai_names[k]
        out.append(stream[k])
        k += 1
    for rec in report["fixes_accepted"]:
        rec.pop("_heard", None)
    # every name word, from any list, in the fixed stream
    for hit in find_names(out, names, given):
        if hit["listed"]:
            low = _base(_core(hit["word"])).lower()
            name_ks.setdefault(hit["k"], (names.get(low) or {}).get("rep", DEFAULT_PLACEHOLDER)
                               if low in names else DEFAULT_PLACEHOLDER)
    out, masks = mask_names(out, name_ks)
    report["masks"] = masks

    # 4. profanity in the text
    censored = 0
    for q, x in enumerate(out):
        c = censor(str(x["w"]))
        if c != x["w"]:
            out[q] = dict(x, w=c)
            censored += 1
    report["censored_words"] = censored

    # 5. the verdict
    left = [h for h in find_names(out, names, given)]
    report["names_left"] = [{"word": h["word"], "t": round(float(out[h["k"]]["t"]), 3), "why": h["why"]} for h in left]
    profane = [x["w"] for x in out if has_profanity(str(x["w"]))]
    holds = []
    if "error" in ai:
        holds.append(f"the caption proofread could not run ({ai['error']})")
    if left:
        holds.append("a name would show in the captions: " + ", ".join(
            f"{h['word']!r} @ {h['t']:.1f}s ({h['why']})" for h in report["names_left"]))
    must = [r for r in report["fixes_unverified"] if r.get("must_fix")]
    if must and cfg.get("hold_on_unverified_must_fix", True):
        holds.append("a required caption fix could not be verified by the second listen: " + "; ".join(
            f"{r['old']!r} -> {r['text']!r} @ {r['t']:.1f}s ({r['verdict']['by']})" for r in must))
    if profane:
        holds.append(f"profanity left in caption text: {profane}")
    report["words_out"] = len(out)
    report["ok"] = not holds
    report["hold"] = "; ".join(holds) or None
    return out, report


def review_lines(report: dict[str, Any] | None) -> list[str]:
    """REVIEW.txt lines: every mask, fix, rejection and the verdict."""
    if not report:
        return []
    out = [f"  caption proof: {'PASS' if report.get('ok') else 'HOLD - ' + str(report.get('hold'))}"
           f" ({report.get('words_in')} words -> {report.get('words_out')}; AI "
           f"{'cached' if report.get('cached') else 'called'})"]
    out += [f"    name masked @ {m['t']:.1f}s: {m['said']!r} -> {m['shown']!r}" for m in report.get("masks", [])]
    for label, key in (("fix ACCEPTED", "fixes_accepted"), ("fix rejected", "fixes_rejected"),
                       ("fix UNVERIFIED", "fixes_unverified"), ("fix invalid", "fixes_invalid")):
        for r in report.get(key, []):
            v = r.get("verdict") or {}
            ev = "".join(f" [{w}: plain {wv.get('plain')!r} p{wv.get('plain_mean_p')}, prompted "
                         f"{wv.get('prompted')!r} p{wv.get('prompted_mean_p')}]"
                         for w, wv in (v.get("windows") or {}).items())
            out.append(f"    {label} @ {r.get('t', 0):.1f}s: {r.get('old')!r} -> {r.get('text')!r} "
                       f"({v.get('by') or r.get('why')}){ev}")
    return out
