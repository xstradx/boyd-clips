"""The SHORT's title and cover words: brain-written, checked against the
transcript, click-checked (Claude + Grok).

2026-09-29: this is no longer long-form packaging. Nathan: "kill the older
version your version is it" - long-form titles and thumbnails come only from
tools/package_case.py (three angles, spec/SPEC.md section 5). The brain call
below still writes A/B/C titles because the Short's title (the B title) and
its cover words are chosen from that same checked set; nothing downstream
reads, prints or offers the A/B/C pairs any more (pipeline pops them). The
long-form validate() route is in archive/2026-09-29-old-packaging/."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .case_names import _name_terms  # noqa: F401 - re-exported for tools/package_case.py
from .censor import censor

VERSION = "locked-abc-2026-09-22-v2"
COPY_VERSION = "source-concepts-2026-09-23-v1"
LAYOUTS = {"A": "audit_closeups_arrow", "B": "sentence_quote_defendant_arrow", "C": "roast_top_banner_defendant"}
FIELD_KEYS = ("violation", "outcome", "hook_line")
QUOTE_KEYS = ("issue_quote", "outcome_quote")
FIELD_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {key: {"type": "string"} for key in FIELD_KEYS + QUOTE_KEYS},
    "required": list(FIELD_KEYS + QUOTE_KEYS),
}
FIELD_PROMPT = """Extract grounded copy ingredients from one court clip, not titles.
violation: the specific thing this person did, 2-5 plain words a stranger can
picture ('kept texting his ex', 'broke into a church', 'drunk driving crash').
Preserve alleged/contested posture; do not claim guilt.
issue_quote: 4-25 words copied EXACTLY from the transcript that show that issue.
outcome: 2-10 words for Boyd's actual decision in this clip, copied from the
transcript. Include the full duration and unit when stated. A grant, denial,
extension, reset or other ruling counts. Never an offer, exposure, request,
hypothetical, old sentence or rejected disposition.
outcome_quote: the words Boyd says when she decides, copied EXACTLY (4-25 words);
it must contain the outcome words.
hook_line: Boyd's bluntest complete statement about this person, 2-5 words,
copied exactly; not a question.
If Boyd makes no decision in this clip, return outcome and outcome_quote empty.
"""


class NoDecision(ValueError):
    """The clip ends before Boyd rules; retrying the brain cannot fix that."""


# Titles are written by the brain from the transcript (Nathan, 2026-09-24: "with
# a good title not some bs title"; earlier: "titles are retarded" about the fixed
# templates below). The model writes them; check_titles() gates them; the
# accepted titles are saved in packaging_fields.json so a rerun reuses them.
# Every title, long-form A/B/C and Short. Nathan 2026-10-01: "fix the titles from now just better ctr like how I
# just told u with the thumbnails ... the first one should start with 20 year old handcuffed in the middle of his
# ect because I feel like it would be seen by a broader audience and judge Boyd shouldn't necessarily be front of
# title but you could put her in tags and description" (config packaging.longform.tags + both description
# templates carry her name).
TITLE_LEAD = """Titles - the same stranger test as the thumbnail words; the title is half of the click. Lead with
the person and what happened, for a broad audience that has never heard of Judge Boyd: "20-Year-Old Handcuffed in
the Middle of His Hearing", "She Showed Up to Court High on Meth". Never open a title with Judge Boyd - her name is
in the tags and description, where search finds it; later in a title only when she is part of what happened."""
_JUDGE_FIRST = re.compile(r"^\W*judge\b", re.I)


def title_opens_with_judge(title: str) -> bool:
    return bool(_JUDGE_FIRST.match(str(title)))


# 2026-09-29 audit: TITLE_PROMPT and CLICK_PROMPT below carried the rules the
# approved case-file method (spec/SPEC.md section 5, R64/R65) replaced - the
# "Judge Boyd + strong verb" title formula (every saved title read "Judge Boyd
# Shuts Down / Calls Out / Grills ...") and "Boyd's blunt verdict" as the
# thumbnail words, which produced THIS IS YOUR ATTORNEY (3S7qk31dXdU:1, rejected)
# and a critic that scored scolding lines 7+. The approved examples and
# rejections now sit in both prompts. TITLE_VERSION keys the saved-title cache.
TITLE_VERSION = "brain-titles-2026-10-01-v12-stranger"
TITLE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {**{key: {"type": "string"} for key in ("A", "B", "C", "A_thumb", "B_thumb", "C_banner",
                                                         "cover_text", "defendant_look")},
                   "overrides": {"type": "array", "items": {"type": "string"}}},
    "required": ["A", "B", "C", "A_thumb", "B_thumb", "C_banner", "cover_text", "defendant_look"],
}
TITLE_PROMPT = f"""Write the packaging for one Judge Boyd court clip. The audience skews
older. Each title is A/B tested with its own thumbnail words.

What clicks (the owner's verdicts, 2026-09-29): a normal person looks at the
title and the thumbnail words together and knows what they are about to watch.
Plain YouTube language that tells the story. Approved pairs: YOU ARE EXTREMELY
HIGH / She Showed Up to Court High on Meth; WANTS A NEW LAWYER / Inmate Tries
to Fire His Lawyer on the Day of His Trial; HE'S NOT A LAWYER / Rich Dad Tries
to Teach Judge Boyd the Law; LOST ALL 7 KIDS / Mom of 7 Lost All Her Kids, and
Now She's Pregnant Again.
What does not: a line from the middle of the story ("THIS IS YOUR ATTORNEY"),
Boyd scolding that says nothing about what happened ("THAT'S NOT A MISTAKE",
"YOU MADE CHOICES", "YOU'RE NOT A CHILD"), headline-speak and trying too hard
("TRIAL DAY IN CHAINS", "SHE BLAMED ONE ROOM"), questions, jokes and quirky
labels ("CROWBAR FOR SNACKS"), details that need the case ("SURGERY IN
EUROPE"), fragments, comma-joined headlines ("BROKE INTO CHURCH, JAILED").
All thumbnail words read like something a person says out loud.

short_story (else best_moment) is the story the Short tells; everything sells it.
A: what the person did or claimed that Boyd catches. A_thumb: Boyd's exact
  words, 2-5 words, ONLY a line that states the whole situation by itself
  ("YOU ARE EXTREMELY HIGH"); never a scolding line or a mid-story line.
B: the court's actual outcome, with the duration when there is one. B_thumb:
  that outcome in 1-4 plain words, max 24 characters ("8 MONTHS IN JAIL").
C: what the person did. C_banner: 2-4 words about it ("TEXTED HER AGAIN",
  "IN BED ON ZOOM"); different from B_thumb.
cover_text (the vertical Short's cover): 1-4 words, max 24 characters, from what
  the Short shows: the consequence ("8 MONTHS") or Boyd's cutting line when it
  states the whole situation on its own ("REPORTING IS SO EASY").
defendant_look: shocked, scared, angry, smug, nervous or serious - to fit the titles.

Titles: 15-70 characters that tell the story in plain words: who the person
is and what they did or what happened to them. Never the "Judge Boyd + verb"
formula (Shuts Down, Calls Out, Grills, Shreds).
{TITLE_LEAD} At most 3 ALL-CAPS words. Three
different angles. Facts only from the transcript; numbers only from what the
court actually ordered - never an offer, a choice or a maximum. Keep
alleged/contested posture. No names except Judge Boyd. No puns.
overrides: if breaking a length or caps limit makes one clearly better, break it
and add "rule: why" (title_length, caps, a_thumb_length, b_thumb_length,
c_banner_length, cover_length).
"""
# Nathan 2026-09-28 on the Moore C thumbnail ("SURGERY IN EUROPE"): "idek who
# would click on that". The title rules can't decide clickability, so a second
# brain call judges each pair the way a scroller meets it: title + thumbnail
# words only, no transcript, no legal background.
CLICK_MIN = 7                  # was 6; Nathan rejected a pair the critic scored 8 (crowbar C)
DEFENDANT_LOOKS = ("shocked", "scared", "angry", "smug", "nervous", "serious")
CLICK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {label: {"type": "object", "additionalProperties": False,
                           "properties": {"score": {"type": "integer"}, "reason": {"type": "string"}},
                           "required": ["score", "reason"]} for label in ("A", "B", "C", "cover")},
    "required": ["A", "B", "C", "cover"],
}
CLICK_PROMPT = """You judge YouTube packaging for a Judge Boyd court-clip channel
whose audience skews older. For each option you see ONLY a video title and the
big words on its thumbnail (the cover option is a vertical Short), and - when
given - what the picture shows. No transcript, no legal background. Would a
stranger scrolling on a phone stop and click? Score each 1-10, strictly: most
court clips are 3-5.
The owner's test (2026-10-01): "if there was person that's never seen a court
clip before they should be able to understand what the video is AND want to
watch it". Both halves: someone who has never seen a court clip knows from
these alone that it is a judge and a courtroom, and what happened there - and
wants to see it. Words that could sit on a vlog or any other kind of video fail.
The channel owner's real rejections:
  REJECTED: "BEST SNEAKER STORE IN THE WORLD" (the defendant's boast - nothing
  says court or what happened; it could be a sneaker vlog),
  "BOUGHT IT FROM KIDS" (weak, no context - bought what? why is this in court?),
  "ROBBED DRUG DEALERS. JUDGE GAVE THEM $0" ("doesn't make sense": two clauses
  jammed together; "$0" means nothing until you know it is restitution),
  "I'M EXTENDING YOU" (no act - a stranger can't tell what happened),
  "BROKE INTO CHURCH, JAILED" (headline-speak nobody says out loud), "SURGERY IN
  EUROPE" (needs the case), "WHAT IF SHE CHEATED?", "LEAVE OR ACCEPT IT!", "THE
  PHONE QUESTION", "NO TRUST LEFT", "THIS IS YOUR ATTORNEY" (a line from the
  middle of the story), "THAT'S NOT A MISTAKE" / "YOU MADE CHOICES" (the judge
  scolding - says nothing about what happened), "TRIAL DAY IN CHAINS" (trying
  too hard), and all three of one case's captions ("every single thumbnail has a
  bad caption"): "YOU'RE JUST TIMING YOUR USE" (timing what?), "TELLS JUDGE I'M
  DONE / 2 MIN LATER ONCE OR TWICE A WEEK" (done with what? the drug is never
  named), "JUDGE WARNS HER SON MAY IDENTIFY HER BODY" (a riddle of a sentence).
  APPROVED: "YOU ARE EXTREMELY HIGH" with "She Showed Up to Court High on Meth";
  "WANTS A NEW LAWYER" with "Inmate Tries to Fire His Lawyer on the Day of His Trial".
Score 7+ only when, from the title and the words together, a stranger knows what
they are about to watch and wants to see it: what this person did or what
happened to them, in plain words. The judge scolding or lecturing them is not
that. A question, pun, joke, quirky label, fragment, legal term, or
a line that could sit on any probation clip scores 2-5 however clever it sounds;
a funny title does not rescue weak big words. Never mark an option down for
revealing the outcome.
The owner's second test (2026-10-04): "would this make it to the algorithm".
YouTube pushes what cold viewers choose: in Browse and Suggested that is the
click (people who never heard of the channel), and in the Shorts feed it is
not swiping away in the first second, so a Short cover or title has to be
understood at a glance with the sound off. Score as that cold viewer, not as
a fan of court clips. One short reason each.
"""
_STOP = set("a an the i you he she it we they me him her us them my your his its our "
            "their is am are was were be been do did does to of in on at for and or but "
            "so that this why how when what with would could should not no".split())
_NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUMBER_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90})


def _duration_forms(duration: str) -> set[str]:
    """'four years' -> {'four years', '4 years', '4 year', 'four year'}."""
    words = _normal(duration).replace("-", " ").split()
    unit = words[-1].rstrip("s")
    head = words[:-1]
    num = sum(_NUMBER_WORDS.get(w, 0) for w in head) if not all(w.isdigit() for w in head) \
        else int("".join(head))
    forms = {" ".join(head)}
    if num:
        forms.add(str(num))
    return {f"{h} {u}" for h in forms for u in (unit, unit + "s")}


def _prefix_in(term: str, text_norm: str, n: int = 4) -> bool:
    return f" {term[:n]}" in f" {text_norm}"


def _heard(term: str, text_norm: str) -> bool:
    """The word, or a close form of it, is in the text: a shared 4-letter
    prefix, or one letter apart ("drank" / "drink" - bHAuH5U4NYI:8338's cover
    was held for saying "drank" of a Short that says "drink")."""
    if _prefix_in(term, text_norm):
        return True
    for word in set(text_norm.split()):
        if abs(len(word) - len(term)) <= 1 and len(term) >= 4:
            if len(word) == len(term) and sum(a != b for a, b in zip(word, term)) <= 1:
                return True
    return False


# Numbers from the one word map above (a separate copy here missed "thirteen" .. "nineteen").
_NUM_ALT = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
_DUR = re.compile(rf"\b(\d+|{_NUM_ALT})(?:[- ](one|two|three|four|five|"
                  r"six|seven|eight|nine))?[- ](day|month|year)s?\b", re.I)


# Words that make a time in a title read as the court's sentence.
_SENTENCE_WORDS = re.compile(r"\b(jail|prison|custody|sentenc\w*|probation|gets?|given|serves?|serving|locked)\b",
                             re.I)


def _durations_in(text: str) -> set[tuple[int, str]]:
    out = set()
    text = text.replace("\u2011", "-")
    for m in _DUR.finditer(text):
        if re.match(r"[-\s]*olds?\b", text[m.end():], re.I):
            continue                    # an age ("20-Year-Old"), not a sentence
        head = m.group(1).lower()
        n = int(head) if head.isdigit() else _NUMBER_WORDS.get(head, 0)
        if m.group(2):
            n += _NUMBER_WORDS.get(m.group(2).lower(), 0)
        out.add((n, m.group(3).lower()))
    return out


def _ordered_durations(transcript_text: str) -> set[tuple[int, str]]:
    """Durations said in a sentence that is not an offer, a choice or a
    hypothetical. Crowbar: "sentence him to three years in prison or I'll
    continue him" is a choice (never '3 YEARS' on a thumbnail); "That's a
    90-day program." is what he got."""
    out = set()
    for sentence in re.split(r"(?<=[.!?])\s+|>>", transcript_text):
        if _HYPOTHETICAL.search(sentence) or re.search(r"\bor\b|\bmaximum\b|\bminimum\b|\bfacing\b",
                                                       sentence, re.I):
            continue
        out |= _durations_in(sentence)
    return out


def check_titles(titles: dict, durations: list[str], forbidden: tuple[str, ...] = (),
                 transcript_text: str = "") -> dict:
    """Nathan's title rules that a machine can decide. Returns the cleaned copy or raises.

    {"titles": [A, B, C], "B_thumb": str|None, "C_banner": str|None}. The two
    thumbnail texts are optional so older saved packages still validate.
    Not automated (prompt only, report it): no puns, no guilt beyond the ruling,
    and "good title not bs" itself.
    """
    if not isinstance(titles, dict) or not {"A", "B", "C"} <= set(titles) \
            or not set(titles) <= {"A", "B", "C", "A_thumb", "B_thumb", "C_banner", "cover_text",
                                   "defendant_look", "overrides"}:
        raise ValueError("titles: need exactly A, B and C (+ optional B_thumb, C_banner)")
    out = [censor(" ".join(str(titles[k]).split())).strip(' "“”') for k in "ABC"]
    # Nathan 2026-09-28: "if opus knows something would be better but is limited
    # because of the rules then over ride it ... that goes for everything tho
    # like titles or thumbnails or styles". STYLE rules below yield to a named
    # override with a reason; facts (grounding, no names), censoring, the
    # hashtag/emoji ban and YouTube's 100-character title limit never do.
    said = " ".join(str(o) for o in titles.get("overrides") or []).lower()

    def ov(rule: str) -> bool:
        return rule in said

    def names(label, text):
        for name in forbidden:
            if name and re.search(rf"\b{re.escape(name)}\b", text, re.I):
                raise ValueError(f"{label} uses a name ({name})")

    for label, title in zip("ABC", out):
        if len(title) > 100 or len(title) < 10:
            raise ValueError(f"title {label} is {len(title)} chars; YouTube allows at most 100")
        if not 15 <= len(title) <= 70 and not ov("title_length"):
            raise ValueError(f"title {label} is {len(title)} chars; must be 15-70")
        if re.search(r"#|\bstate v\.?|[\U0001F300-\U0001FAFF]", title, re.I):
            raise ValueError(f"title {label} has a hashtag, emoji or 'State v.'")
        caps = [w for w in re.findall(r"[A-Za-z']+", title) if len(w) > 1 and w.isupper()]
        if len(caps) > 3 and not ov("caps"):
            raise ValueError(f"title {label} has {len(caps)} ALL-CAPS words; max 3")
        names(f"title {label}", title)
        if title_opens_with_judge(title):
            raise ValueError(f"title {label} opens with Judge Boyd; lead with the person and what happened "
                             "(her name is in the tags and description)")
    if len({_normal(t) for t in out}) != 3:
        raise ValueError("titles: A, B and C must differ")

    def has_duration(text):
        norm = f" {_normal(text).replace('-', ' ')} "
        return any(f" {form} " in norm for d in durations for form in _duration_forms(d))

    ordered = _ordered_durations(transcript_text) | _durations_in(" ".join(durations))

    def grounded(label, text):
        bad = _durations_in(text) - ordered
        if transcript_text and bad:
            raise ValueError(f"{label} '{text}' states a time the court did not order "
                             f"({', '.join(f'{n} {u}' for n, u in sorted(bad))})")

    # A title may state any time that was SAID ("Hasn't Worked in 5 Years",
    # WQMMqJp9s0g:4321) unless it presents that time as the sentence; the
    # thumbnail texts below keep the ordered-only rule.
    spoken = _durations_in(transcript_text)
    for label, title in zip("ABC", out):
        if _SENTENCE_WORDS.search(title):
            grounded(f"title {label}", title)
        elif transcript_text and (bad := _durations_in(title) - ordered - spoken):
            raise ValueError(f"title {label} '{title}' states a time nobody said "
                             f"({', '.join(f'{n} {u}' for n, u in sorted(bad))})")
    if durations and not has_duration(out[1]):
        raise ValueError(f"title B must state the sentence ({durations[-1]})")
    a_thumb = b_thumb = c_banner = None
    if titles.get("A_thumb"):
        # Nathan 2026-09-28 on crowbar A "WHY ARE YOU NOT REPORTING?": would not
        # click. A's words were locked to the hook_line (a question) and the
        # click rewrite could only change titles. Now the brain picks Boyd's
        # bluntest line; it must still be her exact words.
        a_thumb = censor(" ".join(str(titles["A_thumb"]).split())).strip(' "“”').upper()
        if (not 2 <= len(a_thumb.split()) <= 6 or len(a_thumb) > 30) and not ov("a_thumb_length"):
            raise ValueError(f"A_thumb '{a_thumb}' must be 2-6 words, max 30 chars")
        if a_thumb.endswith("?"):
            raise ValueError(f"A_thumb '{a_thumb}' is a question; use Boyd's blunt statement")
        names("A_thumb", a_thumb)
        if transcript_text and f" {_normal(a_thumb)} " not in f" {_normal(transcript_text)} ":
            raise ValueError(f"A_thumb '{a_thumb}' is not Boyd's exact words from the transcript")
    if titles.get("B_thumb"):
        b_thumb = censor(" ".join(str(titles["B_thumb"]).split())).strip(' "“”').upper()
        if (not 1 <= len(b_thumb.split()) <= 4 or len(b_thumb) > 24) and not ov("b_thumb_length"):
            raise ValueError(f"B_thumb '{b_thumb}' must be 1-4 words, max 24 chars")
        if re.search(r"adjudicat|motion|pursuant|hereby", b_thumb, re.I):
            raise ValueError(f"B_thumb '{b_thumb}' uses legal jargon")
        if durations and not has_duration(b_thumb):
            raise ValueError(f"B_thumb must state the sentence ({durations[-1]})")
        grounded("B_thumb", b_thumb)
        names("B_thumb", b_thumb)
    if titles.get("C_banner"):
        c_banner = censor(" ".join(str(titles["C_banner"]).split())).strip(' "“”').upper()
        if (not 2 <= len(c_banner.split()) <= 5 or len(c_banner) > 26) and not ov("c_banner_length"):
            raise ValueError(f"C_banner '{c_banner}' must be 2-5 words, max 26 chars")
        names("C_banner", c_banner)
        if "," in c_banner:
            raise ValueError(f"C_banner '{c_banner}' is a comma-joined headline; say it like a person")
        grounded("C_banner", c_banner)
        if transcript_text:
            # Anchored, not transcribed: at least one real word from the hearing
            # ("TEXTED HER AGAIN", "EUROPE EXCUSE"); framing words are free.
            source = _normal(transcript_text)
            content = [w for w in _normal(c_banner).split() if len(w) >= 4 and w not in _STOP]
            if content and not any(_prefix_in(w, source) for w in content):
                raise ValueError(f"C_banner '{c_banner}' has no word from the hearing")
    cover = None
    if titles.get("cover_text"):
        # Nathan 2026-09-29 on "I'M EXTENDING YOU": "idk what bs is in the
        # pipeline that would produce that". The cover says the act and what
        # happened; a quote with no act meant nothing to a stranger.
        cover = censor(" ".join(str(titles["cover_text"]).split())).strip(' "“”').upper()
        if (not 1 <= len(cover.split()) <= 5 or len(cover) > 28) and not ov("cover_length"):
            raise ValueError(f"cover_text '{cover}' must be 1-5 words, max 28 chars")
        if "," in cover:
            raise ValueError(f"cover_text '{cover}' is a comma-joined headline; say it like a person")
        names("cover_text", cover)
        if cover.endswith("?"):
            raise ValueError(f"cover_text '{cover}' is a question")
        grounded("cover_text", cover)
        if transcript_text:
            source = _normal(transcript_text)
            content = [w for w in _normal(cover).split() if len(w) >= 4 and w not in _STOP
                       and not re.fullmatch(r"(?:day|month|year)s?", w)]     # times: grounded() above
            if content and not any(_prefix_in(w, source) for w in content):
                raise ValueError(f"cover_text '{cover}' has no word from the hearing")
    look = None
    if titles.get("defendant_look"):
        look = str(titles["defendant_look"]).strip().lower()
        if look not in DEFENDANT_LOOKS:
            raise ValueError(f"defendant_look '{look}' must be one of {', '.join(DEFENDANT_LOOKS)}")
    return {"overrides": [str(o) for o in titles.get("overrides") or []],
            "titles": out, "A_thumb": a_thumb, "B_thumb": b_thumb, "C_banner": c_banner, "cover_text": cover,
            "defendant_look": look}


# _name_terms lives in case_names.py; imported above (tools/package_case.py reads it from here).


def punch_words(text: str) -> list[str]:
    words = text.split()
    stop = set("a an the i you he she it we they me him her us them my your his its "
               "our their is am are was were be been do did does to of in on at for "
               "and or but so that this why how when what with would could should".split())
    chosen = [i for i, word in enumerate(words) if _normal(word) not in stop][-2:]
    for i in reversed(range(len(words))):
        if len(chosen) == 2:
            break
        if i not in chosen:
            chosen.append(i)
    return [words[i] for i in sorted(chosen)]


def _normal(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9*]+", censor(text).lower().replace("’", "'")))


def source_text(transcript, case: dict) -> str:
    windows = case.get("story_windows") or [[case["start_s"], case["end_s"]]]
    return " ".join(w.w for w in transcript.words
                    if any(float(a) <= w.t <= float(b) for a, b in windows))


def _dispositions(text: str) -> list[str]:
    # Require an affirmative court act, not merely a number or 'motion to revoke'.
    sentences = re.split(r"(?<=[.!?])\s+", text)
    affirmative = re.compile(
        r"\b(?:(?:i|the court|court)\s+(?:(?:am|m|is)\s+going\s+to\s+|will\s+|"
        r"hereby\s+)?(?:sentence|sentences|send|sends|revoke|revokes)|"
        r"(?:your probation|probation)\s+(?:is|will be)\s+revoked|"
        r"you\s+(?:will|shall)\s+serve)\b", re.I)
    hypothetical = re.compile(r"\b(?:if|could|would|might|maximum|minimum|up to|"
                              r"facing|previously|last time|was sentenced|were sentenced)\b", re.I)
    return [s for s in sentences if affirmative.search(_normal(s)) and not hypothetical.search(s)]


def _root(word: str) -> str:
    word = word.lower()
    for suffix in ("ion", "ing", "ied", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[:-len(suffix)]
    return word


def _issue_excerpt(issue: str, transcript_text: str) -> str:
    """Require every meaningful issue term near the others in the source."""
    skip = {"a", "an", "the", "you", "he", "she", "they", "him", "her", "his",
            "their", "to", "of", "in", "on", "at", "for", "under", "despite"}
    terms = [_root(word) for word in re.findall(r"[a-z0-9]+", _normal(issue))
             if word not in skip]
    if not terms:
        raise ValueError("packaging issue has no verifiable source terms")
    if re.search(r"\bviolation\b", issue, re.I) and not re.search(r"\balleged\b", issue, re.I):
        asserted = [sentence for sentence in re.split(r"(?<=[.!?])\s+", transcript_text)
                    if re.search(r"\bviolat(?:e|es|ed|ion|ions|ing)\b", sentence, re.I)
                    and not re.search(r"\b(?:no|not|never|alleged|accused)\b.{0,50}"
                                      r"\bviolat", sentence, re.I)]
        if not asserted:
            raise ValueError("packaging issue states an unproven violation")
    words = transcript_text.split()
    roots = [set(_root(word) for word in re.findall(r"[a-z0-9]+", _normal(raw)))
             for raw in words]
    for start in range(len(words)):
        seen = set().union(*roots[start:start + 40])
        if all(term in seen for term in terms):
            return " ".join(words[max(0, start - 3):min(len(words), start + 40)])
    raise ValueError("packaging issue contains a claim unsupported by the transcript")


_HYPOTHETICAL = re.compile(
    r"\b(?:if|could|would|might|up to|asking for|ask for|"
    r"previously|last time|was sentenced|were sentenced)\b", re.I)


def _excerpt(quote: str, transcript_text: str, label: str) -> str:
    """The quote must literally be in the transcript (punctuation/case ignored)."""
    if len(_normal(quote).split()) < 3:
        raise ValueError(f"packaging: {label} is too short to prove anything")
    if f" {_normal(quote)} " not in f" {_normal(transcript_text)} ":
        raise ValueError(f"packaging: {label} is not copied exactly from the transcript")
    return quote


def _unproven_violation(issue: str, transcript_text: str) -> None:
    if re.search(r"\bviolation\b", issue, re.I) and not re.search(r"\balleged\b", issue, re.I):
        asserted = [sentence for sentence in re.split(r"(?<=[.!?])\s+", transcript_text)
                    if re.search(r"\bviolat(?:e|es|ed|ion|ions|ing)\b", sentence, re.I)
                    and not re.search(r"\b(?:no|not|never|alleged|accused)\b.{0,50}"
                                      r"\bviolat", sentence, re.I)]
        if not asserted:
            raise ValueError("packaging issue states an unproven violation")


def _court_actions(text: str) -> list[str]:
    decisions = re.compile(
        r"\b(?:i|the court|court)\s+(?:(?:will|hereby)\s+)?"
        r"(?:grant|deny|dismiss|continue|order|find|rule)\b", re.I)
    hypothetical = re.compile(
        r"\b(?:if|could|would|might|may|up to|asking for|ask for|"
        r"previously|last time|was sentenced|were sentenced)\b", re.I)
    return list(dict.fromkeys(
        _dispositions(text) + [sentence for sentence in re.split(r"(?<=[.!?])\s+", text)
                               if decisions.search(sentence) and not hypothetical.search(sentence)]
    ))


def _action_label(court_line: str) -> str:
    line = court_line.lower()
    if re.search(r"\brevok(?:e|es|ed|ing)\b", line):
        return "Revokes Probation"
    if "prison" in line:
        return "Orders Prison Time"
    if "jail" in line or "confinement" in line:
        return "Orders Jail Time"
    for verb, label in (("deny", "Denies the Motion"), ("grant", "Grants the Motion"),
                        ("dismiss", "Dismisses the Matter"),
                        ("continue", "Continues the Hearing")):
        if re.search(rf"\b{verb}(?:s|ed)?\b", line):
            return label
    return "Issues a Ruling"


def _outcome_copy(outcome: str, court_line: str, transcript_text: str) -> str:
    duration = re.search(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
        r"twelve|eighteen|twenty|thirty|forty|fifty|sixty|ninety)"
        r"(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?\s+"
        r"(?:days?|months?|years?)\b", outcome, re.I)
    custody = "prison" if "prison" in court_line.lower() else "jail" if "jail" in court_line.lower() else ""
    quote = re.search(r"\bnow you(?:'|’)re going to (?:prison|jail)\b", transcript_text, re.I)
    if quote and custody and custody in quote.group(0).lower():
        return quote.group(0).upper()
    if duration and custody:
        return f"{duration.group(0)} in {custody}".upper()
    if re.search(r"\brevok(?:e|es|ed|ing)\b", court_line, re.I):
        return "PROBATION REVOKED"
    return outcome.upper()


def _issue_context(issue: str) -> str:
    """Make the checked issue read naturally without adding a new case claim."""
    if issue.lower() == "never reporting":
        return "a failure to report"
    if issue.lower() == "protective order contact":
        return "contact involving a protective order"
    if issue.lower().endswith(" violation"):
        return f"a {issue}"
    return issue


def _outcome_title(message: str) -> str:
    small = {"a", "an", "and", "in", "of", "the", "to"}
    return " ".join(word if index and word in small else word.capitalize()
                    for index, word in enumerate(message.lower().split()))


def build(fields: dict, transcript_text: str, titles: dict | None = None,
          forbidden: tuple[str, ...] = ()) -> dict:
    """Derive three different case concepts from verified transcript ingredients.

    `titles` = brain-written {"A","B","C"[, "B_thumb", "C_banner"]}; they replace
    the fixed templates after passing check_titles(). None keeps the templates.

    Fields with `issue_quote` / `outcome_quote` (2026-09-28) are proven by those
    exact quotes. The regex word-matching path below them stays only for saved
    3-field packages; on live cases it rejected true facts ("unsuccessfully
    discharged" vs "unsuccessful discharge", a sentence spoken without a verb).
    """
    keys = set(fields)
    quoted = keys == set(FIELD_KEYS + QUOTE_KEYS)
    if not quoted and keys != set(FIELD_KEYS):
        raise ValueError("packaging accepts violation, outcome, hook_line (+ issue_quote, outcome_quote)")
    clean = {key: censor(" ".join(str(value).split())).strip(' "“”')
             for key, value in fields.items()}
    if quoted and not clean["outcome"]:
        raise NoDecision("packaging: no court decision in this clip - it ends before Boyd rules")
    # Quoted path: the outcome is a fact anchor proven by outcome_quote, not the
    # visible copy (B_thumb is), so the brain may keep the full phrase ("send
    # you to eight months in the Bexar County Jail" failed 2-6 three times).
    for key, lo, hi in (("violation", 2, 5 if quoted else 4), ("outcome", 2, 10 if quoted else 6),
                        ("hook_line", 2, 5)):
        if not lo <= len(clean[key].split()) <= hi:
            raise ValueError(f"packaging: {key} must contain {lo}-{hi} words")
    issue, outcome, hook = (clean[key] for key in FIELD_KEYS)
    if f" {_normal(hook)} " not in f" {_normal(transcript_text)} ":
        raise ValueError("packaging: hook_line is not a transcript excerpt")
    if quoted:
        issue_excerpt = _excerpt(clean["issue_quote"], transcript_text, "issue_quote")
        _unproven_violation(issue, transcript_text)
        quote_norm = _normal(issue_excerpt)
        terms = [w for w in _normal(issue).split() if len(w) >= 4 and w not in _STOP]
        if terms and not any(_prefix_in(w, quote_norm) for w in terms):
            raise ValueError("packaging: violation has nothing in common with its issue_quote")
        court_line = _excerpt(clean["outcome_quote"], transcript_text, "outcome_quote")
        if f" {_normal(outcome.rstrip('.!?,;'))} " not in f" {_normal(court_line)} ":
            raise ValueError("packaging: outcome words are not inside outcome_quote")
        if _HYPOTHETICAL.search(court_line):
            raise ValueError("packaging: outcome_quote is a hypothetical or old sentence, not the ruling")
    else:
        issue_excerpt = _issue_excerpt(issue, transcript_text)
        if f" {_normal(outcome)} " not in f" {_normal(transcript_text)} ":
            raise ValueError("packaging: outcome is not a transcript excerpt")
        actions = _court_actions(transcript_text)
        supporting = [line for line in actions
                      if f" {_normal(outcome.rstrip('.!?,;'))} " in f" {_normal(line)} "]
        if not supporting:
            raise ValueError("packaging: outcome is not an actual court decision")
        court_line = supporting[-1]
    durations = re.findall(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
        r"twelve|eighteen|twenty|thirty|forty|fifty|sixty|ninety)"
        r"(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))? "
        r"(?:days?|months?|years?)\b", court_line, re.I)
    if durations and not any(_normal(duration) in _normal(outcome) for duration in durations):
        raise ValueError("packaging: outcome dropped the court's sentence duration")
    action = _action_label(court_line)
    visible = [hook.upper(), _outcome_copy(outcome, court_line, transcript_text), issue.upper()]
    issue_context = _issue_context(issue)
    question = hook.endswith("?")
    # The no-brain fallback follows the same title rules as the brain (TITLE_LEAD, 2026-10-01): the person and what
    # happened first, never "Judge Boyd + verb" and never a title that opens with the judge (2026-10-04 rules audit:
    # these three templates still did both).
    first = (f"Defendant Questioned About {issue_context}" if question
             else f"Defendant Confronted Over {issue_context}")
    if len(first) > 70:
        first = "Defendant Questioned in Court" if question else "Defendant Confronted in Court"
    second = f"The Court {action} After {issue_context}"
    if len(second) > 70:
        second = f"The Court {action}"
    consequence = (_outcome_title(visible[1]) if re.search(r"\b(?:jail|prison)\b", visible[1], re.I)
                   else f"The Court {action}")
    third = f'"{hook}" — {consequence}'
    template_titles = [first, second, third]
    brain_copy = None
    if titles is not None:
        brain_copy = check_titles(titles, durations, tuple(forbidden), transcript_text)
        titles = brain_copy["titles"]
        if brain_copy.get("A_thumb"):
            visible[0] = brain_copy["A_thumb"]
        if brain_copy["B_thumb"]:
            visible[1] = brain_copy["B_thumb"]
        if brain_copy["C_banner"]:
            visible[2] = brain_copy["C_banner"]
    else:
        titles = template_titles
    if len({_normal(item) for item in visible}) != 3:
        raise ValueError("packaging requires three distinct thumbnail messages")
    limit = 100 if brain_copy and any("title_length" in o.lower() for o in brain_copy.get("overrides") or []) else 70
    if len({_normal(title) for title in titles}) != 3 or any(len(title) > limit for title in titles):
        raise ValueError(f"packaging requires three distinct titles under {limit} characters")
    strong_custody = bool(durations and ("jail" in court_line.lower() or "prison" in court_line.lower()))
    spoken_consequence = bool(re.match(r"NOW YOU'RE GOING TO (?:JAIL|PRISON)$", visible[1]))
    if brain_copy is not None and brain_copy.get("B_thumb"):
        # SPEC 5: "B Sentence ... Default to publish"; Nathan 2026-09-28: only
        # "90 DAYS IN CUSTODY" would get clicks. The old branch below picked A
        # whenever the hook line was a question and shipped the weakest pair.
        recommended = "B"
        recommendation_reason = "B states what the court ordered, the copy that gets clicks."
    elif question and spoken_consequence:
        recommended = "C"
        recommendation_reason = "The sourced question and Boyd's spoken consequence form the clearest exchange."
    elif strong_custody:
        recommended = "B"
        recommendation_reason = "The court states a concrete custody duration and the image carries that decision."
    elif question:
        recommended = "A"
        recommendation_reason = "Boyd's sourced question makes the conflict clearest without overstating the ruling."
    else:
        recommended = "C"
        recommendation_reason = "The sourced Boyd line and verified court action make the clearest complete idea."
    styles = ["Question and conflict", "Court decision", "Exchange and consequence"]
    sources = [(brain_copy or {}).get("A_thumb") or hook, court_line, issue_excerpt]
    pairs = []
    for label, style, title, message, source in zip("ABC", styles, titles, visible, sources):
        dur = _DUR.search(message) if label == "B" else None
        yellow_words = (punch_words(message) if label == "A"
                        else dur.group(0).split() if dur else message.split()[-1:] if label == "B" else [])
        pairs.append({
            "label": label, "style": style, "layout": LAYOUTS[label],
            "title": title, "thumbnail_text": message,
            "thumbnail_yellow": " ".join(yellow_words),
            "thumbnail_yellow_words": yellow_words,
            "reason": f"{style}: the title supplies context; the image shows {message}.",
            "source_excerpt": censor(source),
        })
    extra = {}
    if brain_copy is not None:
        saved_titles = dict(zip("ABC", titles))
        saved_titles.update({k: brain_copy[k] for k in ("A_thumb", "B_thumb", "C_banner", "cover_text",
                                                        "defendant_look", "overrides") if brain_copy.get(k)})
        extra = {"defendant_look": brain_copy.get("defendant_look"),
                 "title_source": TITLE_VERSION,
                 "brain_titles": saved_titles,
                 "title_guard": {"forbidden_terms": list(forbidden)}}
    summary_title = titles["ABC".index(recommended)]
    return {
        **extra,
        "packaging_mode": VERSION, "copy_version": COPY_VERSION,
        "recommended_pair": recommended, "recommendation_reason": recommendation_reason,
        "fields": clean,
        "source_transcript": censor(transcript_text), "packaging_pairs": pairs,
        "longform_title": titles["ABC".index(recommended)],
        "short_title": titles["ABC".index(recommended)],
        "thumbnail_quote": visible["ABC".index(recommended)],
        "thumbnail_quote_yellow": pairs["ABC".index(recommended)]["thumbnail_yellow"],
        "short_cover_text": ((brain_copy or {}).get("cover_text") or (brain_copy or {}).get("B_thumb")
                             or (durations[-1] if durations else outcome)).upper(),
        "hook_line": hook, "hook_verified": True,
        # Description line 1: the checked title and B's ruling words, not the raw
        # court quote (its fillers read as noise); the quote stays in claim_evidence.
        "summary": censor(summary_title + ("" if summary_title[-1:] in ".!?" else ".")
                          + ("" if _normal(visible[1]) in _normal(summary_title)
                             else f" Outcome: {visible[1].capitalize()}.")),
        "claim_evidence": {"issue_source_excerpt": censor(issue_excerpt),
                           "hook_quote": hook, "court_action_quote": censor(court_line)},
        "upload_policy": {"video_count": 1, "test_and_compare": True,
                          "matched_title_thumbnail_test": True,
                          "fallback_pair": recommended,
                          # cover_gen.FINAL_NAMES: the generated set is JPEG
                          "fallback_files": [f"{label}.jpg" for label in "ABC" if label != recommended]},
    }


def angle_miss(cover: str, shown: str) -> str:
    """Why the cover sells something the Short never shows, or "" when it
    does not: a time must be spoken in the Short's kept lines, and every
    content word of any other cover must be heard there."""
    missing = _durations_in(cover) - _durations_in(shown)
    if missing:
        return (f"cover_text '{cover}' states {', '.join(f'{n} {u}' for n, u in sorted(missing))} "
                "but the Short never shows it; use what the Short shows")
    shown_norm = _normal(shown)
    lost = [w for w in _normal(cover).split() if len(w) >= 4 and w not in _STOP
            and w not in _NUMBER_WORDS and not _heard(w, shown_norm)]
    if lost:
        return f"cover_text '{cover}' says {', '.join(lost)}, which the Short never shows; use what the Short shows"
    return ""


def produce(analyzer, transcript, case: dict, case_key: str, review_dir: Path,
            short_story: dict | None = None) -> dict:
    """short_story: {viewer_question, hook_line, payoff_line, shown} from the
    rendered Short's plan (shown = its kept lines). The titles, A/B/C words and
    cover sell that story; angle_match records whether the cover is true for
    the Short."""
    text = source_text(transcript, case)
    story = {k: (short_story or {}).get(k) for k in ("viewer_question", "hook_line", "payoff_line")}
    shown = str((short_story or {}).get("shown") or "")
    # "quoted-fields-v2": bumped whenever FIELD_PROMPT changes (VERSION and
    # COPY_VERSION stay fixed so saved receipts remain readable).
    signature = hashlib.sha256((VERSION + COPY_VERSION + "quoted-fields-v2" + case_key
                                + text).encode()).hexdigest()
    path = review_dir / "packaging_fields.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    fields = saved.get("fields") if saved.get("signature") == signature else None
    if fields is None:
        # Up to three attempts, each told why the last was rejected (Moore
        # 2026-09-28: "failure to report" was rejected because the transcript
        # says "why didn't you report"; the next try broke the 2-4 word rule).
        hint, error = str(case.get("hook_quote") or ""), ""
        for _ in range(3):
            fields = analyzer.packaging_fields(text, hint, previous_error=error) if error \
                else analyzer.packaging_fields(text, hint)
            try:
                build(fields, text)
                break
            except NoDecision:
                break                   # the clip has no ruling; asking again cannot help
            except ValueError as exc:
                error = f"{exc}; rejected fields: {json.dumps(fields)}"
    pkg = build(fields, text)
    forbidden = _name_terms(case)
    title_sig = _title_signature(signature, pkg, story if shown else None)
    titles = saved.get("titles") if saved.get("title_signature") == title_sig else None
    if titles is None and callable(getattr(analyzer, "packaging_titles", None)):
        context = {
            "transcript": text,
            "court_decision": pkg["claim_evidence"]["court_action_quote"],
            "issue": pkg["fields"]["violation"],
            "names_to_avoid": list(forbidden),
        }
        if shown:
            context["short_story"] = story
        elif case.get("banger"):        # no Short to sell: the finder's pick
            context["best_moment"] = case["banger"]
        error, best, rule_error, off_angle = "", None, "", None
        rounds: list = []
        rule_tries = click_rounds = 0
        while rule_tries < 3 and click_rounds < 3:   # rule fixes and click rewrites budgeted apart
            titles = analyzer.packaging_titles(context, error)
            try:
                try:
                    copy = check_titles(titles, _durations_of(pkg), forbidden, text)
                except ValueError as exc:
                    # the C banner is optional: a bad one is dropped, not a held
                    # Short (h0UH9b8ymco:6582 held on 'TESTED POSITIVE FOR COCAINE',
                    # one character over, three times)
                    if not str(exc).startswith("C_banner") or not titles.get("C_banner"):
                        raise
                    titles = {k: v for k, v in titles.items() if k != "C_banner"}
                    copy = check_titles(titles, _durations_of(pkg), forbidden, text)
                miss = shown and angle_miss(
                    build(fields, text, titles=titles, forbidden=forbidden)["short_cover_text"], shown)
                if miss:
                    off_angle = titles
                    raise ValueError(miss)
            except ValueError as exc:
                rule_tries += 1
                error = rule_error = str(exc)
                continue
            click_rounds += 1
            clicks = _click_check(analyzer, copy, pkg)
            low = {k: v for k, v in (clicks or {}).items() if int(v.get("score", 0)) < CLICK_MIN}
            worst = min((int(v.get("score", 0)) for v in (clicks or {}).values()), default=10)
            if best is None or worst > best[2]:
                best = (titles, clicks, worst)
            rounds.append((titles, clicks or {}))
            if not low:
                break
            error = f"Your last copy {json.dumps(titles, ensure_ascii=False)} - a stranger would not click: " + "; ".join(
                f"{k} scored {v.get('score')} ({v.get('reason')})" for k, v in low.items()) + \
                ". Rewrite those so a stranger instantly wants to see this person and what happened."
        if best is None and off_angle is None:
            raise ValueError(f"brain titles failed the title rules three times: {rule_error}")
        # Off the Short's angle only: kept, and held by angle_match below.
        titles, clicks, worst = best or (off_angle, None, 0)
        if best is not None and len(rounds) > 1:
            titles, clicks = _best_pieces(titles, clicks, rounds, shown, fields, text, forbidden, pkg)
    else:
        clicks = saved.get("click_check") if titles is not None else None
    if titles is not None:
        pkg = build(fields, text, titles=titles, forbidden=forbidden)
        if clicks:
            # Advisory record, not part of validate(): a pair under CLICK_MIN
            # after three tries is shipped for review, flagged, never hidden.
            pkg["click_check"] = {"scores": clicks, "min_required": CLICK_MIN,
                                  "weak": sorted(k for k, v in clicks.items()
                                                 if int(v.get("score", 0)) < CLICK_MIN)}
    if shown:
        miss = angle_miss(pkg["short_cover_text"], shown)
        pkg["short_story"] = story
        pkg["angle_match"] = {"ok": not miss, "cover": pkg["short_cover_text"],
                              "detail": miss or "the cover's claim is shown in the Short"}
    record = {"signature": signature, "fields": pkg["fields"]}
    if titles is not None:
        record.update(title_signature=title_sig, titles=pkg["brain_titles"],
                      click_check=(pkg.get("click_check") or {}).get("scores"))
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return pkg


_PIECES = {"A": ("A", "A_thumb"), "B": ("B", "B_thumb"), "C": ("C", "C_banner"), "cover": ("cover_text",)}


def _best_pieces(titles, clicks, rounds, shown, fields, text, forbidden, pkg):
    """Each piece (A, B, C pair, cover) from the round where it scored best:
    bHAuH5U4NYI:8338 lost a passing cover because its round had a weak C.
    The merged copy must still pass the title rules and the Short's angle."""
    merged, scores = dict(titles), dict(clicks or {})
    for key, names in _PIECES.items():
        top = max(rounds, key=lambda r: int((r[1].get(key) or {}).get("score", 0)))
        if int((top[1].get(key) or {}).get("score", 0)) > int((scores.get(key) or {}).get("score", 0)):
            merged.update({n: top[0][n] for n in names if n in top[0]})
            scores[key] = top[1][key]
    if merged == titles:
        return titles, clicks
    try:
        check_titles(merged, _durations_of(pkg), forbidden, text)
        if shown and angle_miss(build(fields, text, titles=merged, forbidden=forbidden)["short_cover_text"], shown):
            return titles, clicks
    except ValueError:
        return titles, clicks
    return merged, scores


def _click_check(analyzer, copy: dict, pkg: dict) -> dict | None:
    """Stranger-click scores for the A/B/C pairs and the cover, or None when
    the analyzer has no critic (tests, legacy)."""
    if not callable(getattr(analyzer, "packaging_click_check", None)):
        return None
    visible = {p["label"]: p["thumbnail_text"] for p in pkg["packaging_pairs"]}
    options = {
        "A": {"title": copy["titles"][0], "thumbnail_words": copy.get("A_thumb") or visible["A"]},
        "B": {"title": copy["titles"][1], "thumbnail_words": copy.get("B_thumb") or visible["B"]},
        "C": {"title": copy["titles"][2], "thumbnail_words": copy.get("C_banner") or visible["C"]},
        "cover": {"short_title": copy["titles"][1],
                  "thumbnail_words": copy.get("cover_text") or copy.get("B_thumb") or visible["B"]},
    }
    result = analyzer.packaging_click_check(options)
    if not isinstance(result, dict):
        return None
    scores = {k: {"score": int((result.get(k) or {}).get("score", 0)),
                  "reason": str((result.get(k) or {}).get("reason", ""))} for k in options}
    return _with_grok(analyzer, options, scores)


def _with_grok(analyzer, options: dict, scores: dict) -> dict:
    """analysis.grok_critic: Grok scores the same options cold and each piece
    keeps the lower score, so a pair passes only when both critics would click.
    Claude wrote the titles and judged them too; Grok is the outside stranger.
    Grok down (login expired, timeout) = Claude's scores alone, noted."""
    cfg = getattr(analyzer, "cfg", None)
    if cfg is None or cfg.get("analysis.grok_critic") is not True:
        return scores
    from . import grok
    try:
        other = grok.click_check(CLICK_PROMPT, CLICK_SCHEMA, options)
    except grok.GrokError as exc:
        log = getattr(analyzer, "log", None)
        if callable(getattr(log, "warning", None)):
            log.warning("grok click critic skipped: %s", exc)
        return {k: {**v, "grok": None} for k, v in scores.items()}
    merged = {}
    for k, v in scores.items():
        g = other.get(k) or {}
        g_score = int(g.get("score", 0))
        low = g_score < v["score"]
        merged[k] = {"score": min(v["score"], g_score),
                     "reason": f"[grok] {g.get('reason', '')}" if low else v["reason"],
                     "claude": v["score"], "grok": g_score}
    return merged


def _durations_of(pkg: dict) -> list[str]:
    return re.findall(
        r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
        r"twelve|eighteen|twenty|thirty|forty|fifty|sixty|ninety)"
        r"(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))? "
        r"(?:days?|months?|years?)\b", pkg["claim_evidence"]["court_action_quote"], re.I)


def _title_signature(fields_signature: str, pkg: dict, story: dict | None = None) -> str:
    return hashlib.sha256((TITLE_VERSION + fields_signature + json.dumps(pkg["fields"], sort_keys=True)
                           + (json.dumps(story, sort_keys=True) if story else "")).encode()).hexdigest()
