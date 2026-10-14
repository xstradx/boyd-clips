"""The one home for long-form narration craft: the brief every writer loads, and its deterministic lint.

Why (Nathan 2026-10-12, on the Henson pilot narration): "the script writer is literally retarded and i dont like the
logic and reasoning or anything behind it its not intelligent at all i need a team to actually fix that so its
consisatnt". Before this file there were four briefs (PLAN_SYSTEM, EDIT_BRIEF, OPENING_BRIEF, the HOUSE_EDIT.md
template) that disagreed, and a hand-written arc plan followed none of them. Diagnosis and the three methods the
judges compared: D:/Boyd Clips/thumbfirst/longform_upgrade/v1/script/ (DIAGNOSIS.md, method_1-3.md). The brief below
is method 3 (the records-driven reporter, ranked first by one judge and a close second by two) with method 1's
order and method 2's want/cost framing grafted in, and every "still dumb" line the judges listed turned into a rule.

Loaded by tools/house_plan.py (PLAN_SYSTEM, EDIT_BRIEF, run_checks) and src/boydclips/narrated_open.py
(OPENING_BRIEF, and the voice gate in prepare()); tools/house_intro.py refuses to spend a voice take on a script that
fails lint(). The brief text must not contain curly braces: PLAN_SYSTEM is passed through str.format.

The lint only checks what a rule can check reliably (each check is proved on a failing and a passing script in
selftest()). Pronoun clarity, whether the human fact is the right one and whether a stranger follows the logic are
judgment; they are reviewed by reading the script as text, not by this file.
"""
from __future__ import annotations

import re

NARRATION_BRIEF = """NARRATION (intro.vo_script; in narrated mode opening.script is the same text). This is the only
narration brief; every narration, planned, edited or hand-written, follows it and must pass its checks before a voice
is made. Nathan 2026-10-12 on the old writer: "i dont like the logic and reasoning or anything behind it its not
intelligent at all ... fix that so its consistent".

The narrator is a smart court reporter who has read the file, not a form filler. After one listen a stranger must
know: who this is, what they did (and to whom), what the court already did for them, what they did with it, what is
decided today, and what it could cost them. Every sentence follows from the one before it.

STEP 1 - the record sheet (intro.record_sheet; every field one plain line ending in its source window or record id,
"" when the record has nothing for it). It is the understanding of the case and the thing to check when a script
reads wrong:
- deed: what the record says this person did, in everyday words, and to whom ("beat up his stepfather").
- history: what the court already decided or the chance it gave (probation, a deal, a second chance).
- turn: what they did with that chance, or what is new today (a new arrest, none of the 90 sober meetings).
- today: what this hearing decides, in plain words (keep him on probation or send him to prison).
- stakes: what can happen to them, tied to the deed ("prison for up to twenty years").
- human: ONE fact about a person in their life that makes a stranger care (his mother takes the stand for him, the
  five-year-old she brought along). Choose the fact a stranger would feel, never the easiest number to source.
- cold_open_says: the line the viewer has just heard in the cold open.
- first_line: the first courtroom line after the intro.

STEP 2 - the order. 1) the verified name and the deed in the first sentence, with its attribution; 2) the history;
3) the turn - the reason for today; 4) one human detail when it earns its place; 5) the stakes in plain words, tied to
the deed; 6) a last line that hands off to first_line (5 and 6 may be one sentence). Steps 1-3 always come first; a
funny case may hold the stakes back and end on what the judge is about to ask. The last line names the specific
thing this judge is about to ask or decide in THIS case - never a stock closer.

STEP 3 - the voice.
- Connect the facts the way a person talks: because, after, so, but, instead, still, when, then. Mix long and short
  sentences. A sentence that does not follow from the one before is trivia: cut it or link it.
- Past tense for what happened before, present tense for today.
- Say the meaning, not the picture: "in jail", never "in orange"; no clothing, uniforms, colours or tattoos.
- Plain words, not court words: "take his probation away and send him to prison", never "revoke"; "probation",
  never "deferred adjudication" or "community supervision"; "fleeing police in a car" or "leading police on a
  chase", never "evading arrest with a vehicle"; "a felony", never "a state jail felony" or a felony degree; the
  drug's name, never grams or "a controlled substance"; "if the judge says no, he could get up to four years",
  never "his deal allows up to four years"; name the relationship (his mother, a customer), never "complainant".
  No statute ranges unless the number is the story.
- Allegations stay allegations, with ONE attribution in the sentence that carries the deed: "police say" / "a
  police report said" (only read from a report or not yet decided), "the record says" (stipulated evidence), "he
  admits" (only when he pled true or guilty or said so on the record), "he was convicted" (only after a guilty
  finding). Never state an accusation as plain fact.
- Every he, she, her, him, they and it points to exactly one person or thing. When a second man or a second woman
  is in the story (a friend, his mother, a customer), name the judge again ("Judge Boyd") and name the other person by
  relationship ("his friend", "the man who shot at him"). Never "they" without saying who.
- No word said three times (the old Henson draft said "chance" three times in 20 seconds); never the same noun twice
  in a row ("a customer's card. The customer").
- ONE story question. A second mystery (a later twist, a public warning, "where he is now") goes on its own card
  later or in the cold-open text, never in the setup voice. Never a call to action ("stay to the end",
  "subscribe", "you won't believe") and never a question to the viewer.
- Never these stock lines: "stands before (the judge / Judge Boyd)", "Now the judge decides", "the judge doesn't
  have to follow the deal", "wants to know what he was thinking", "It started in 2022", "This is where it started".
- Read it aloud: no colon or dash a voice cannot say, no word collision at a sentence join ("the state. Stay"), no
  aside in the middle of a sentence ("After she left, the State says, her card ...": put "the State says" at the
  end). Spoken numbers in words.
- Fit the edit around it: never repeat the cold open's line, the name tag or the card word for word; explain what
  the cold open raised; do not spend the hearing's best line - leave it to the courtroom.

BINDING (unchanged): every fact said in the hearing or in a record, with its source; every spoken or shown number
said inside a source window (no number worked out from the transcript - say the court's own "a year and a half",
not a counted "19 months"); the records-verified first and last name in the first sentence and no other person's
name except Judge Boyd ("a man" / "a woman" / "a twenty-seven-year-old woman" only when no name is verified);
profanity censored; 42-58 words (real takes run about 3.2-3.4 words a second, so 58 words is about 17-18 s).
Scene cue words are chosen AFTER the script is written, from words it already says once - never add a word to hang
a picture on.

THE CARD (intro.card, three lines): the setup as one picture - lead-in (the deed or the turn) / BIG RED (the one
fact or stake that matters) / line under (the consequence or the other side). Each line must make sense read alone,
without the narration (never "IF SHE TAKES IT BACK" - "it" points at nothing). It never copies a narration sentence,
never carries a call to action or a promise ("STAY FOR ..."). A maximum stays "UP TO N"; a request says who asks;
every number is said in a source window; write "NONE", not "0", when nobody said zero.
"""

# ------------------------------------------------------------------ the deterministic lint
# Each pattern below was measured on the 16 planner scripts on disk (2026-10-12) and the judges' notes; see selftest().

_CTA = [r"\bstay (?:to|till|until|for) the end\b", r"\bstick around\b", r"\bkeep watching\b", r"\bwatch (?:to|till|until) the end\b",
        r"\bsubscribe\b", r"\byou won'?t believe\b", r"\bcomment below\b", r"\bwhere (?:he|she|they) (?:is|are) now\b",
        r"\bstay for\b"]
_STOCK = [r"\bstands? before\b", r"\bnow the judge decides\b", r"\b(?:does ?n[o']t|does not) have to follow the deal\b",
          r"\bwhat (?:he|she) was thinking\b", r"\b(?:it|this|that|everything) (?:all )?(?:started|began)\b",
          r"\bthis is where it\b"]
_JARGON = [(r"\brevok\w*|\brevocation\b", "revoke -> take his probation away / send him to prison"),
           (r"\badjudicat\w*|\bdeferred\b", "deferred adjudication -> probation"),
           (r"\bcommunity supervision\b", "community supervision -> probation"),
           (r"\bcontrolled substance\b|\bgrams?\b", "grams / controlled substance -> the drug's name, or 'drugs'"),
           (r"\bpunishable\b", "punishable by ... -> say the stake only when the number is the story"),
           (r"\bstate jail felony\b|\b(?:first|second|third)[- ]degree felony\b", "felony degree -> 'a felony'"),
           (r"\bevading arrest\b", "evading arrest -> fleeing police / leading police on a chase"),
           (r"\bcomplainant\b", "complainant -> the relationship (his mother, a customer)"),
           (r"\bmotion to\b", "a motion to ... -> what is asked for, in plain words"),
           (r"\bthe evidence he agreed to\b|\bhis deal allows\b|\bher deal allows\b", "plea wording -> plain words")]
_PICTURE = r"\b(?:orange|jumpsuit|jail uniform|scrubs|tattoo\w*)\b"
_TEASE = [r"\bends up\b", r"\boff the record\b", r"\bturns out\b", r"\bwhat happens next\b", r"\blittle does\b",
          r"\bpublic warning\b"]
# Measured and NOT made a check (2026-10-12): the count of linking words (because, after, so, but ...) and the sentence
# lengths do not separate the old list-of-facts scripts from the judges' preferred rewrites (old Henson v0 and the
# method-3 Henson both average 11.6 words a sentence; the judges' pick for the mother case has no linking word). A
# list of facts is caught instead by what it leaves out: the deed and the stakes from the record sheet (below).
# attribution words do not count as saying the deed ("a police report said" alone is not the deed)
_ATTRIB = {"police", "report", "reports", "said", "says", "record", "records", "state", "charged", "admits"}
_STOP = set("""a an the and or but so of to in on at for with from by as is are was were be been being he she his her
him they them their it its this that these those who what when where why how not no yes than then now there here
has have had do does did can could would should will may might just only also into out up down over after before
again once one two three four five six seven eight nine ten twenty years year judge boyd""".split())


def words_of(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", str(text).lower().replace("-", " "))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(str(text).split())) if s.strip()]


def _find(pats, text):
    low = " ".join(str(text).lower().split())
    return [m.group(0) for p in pats for m in [re.search(p, low)] if m]


def _ngrams(ws, n):
    return {" ".join(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def lint(script: str, *, card=(), cold_open: str = "", sheet: dict | None = None) -> tuple[list[str], list[str]]:
    """(blockers, warnings) for one narration. Empty script -> nothing (no narrated intro)."""
    B, W = [], []
    text = " ".join(str(script or "").split())
    if not text:
        return B, W
    ws = words_of(text)
    sents = sentences(text)
    n = len(text.split())
    if not 42 <= n <= 58:
        B.append(f"narration brief: {n} words - the narration is 42-58 words (14-20 s)")
    for hit in _find(_CTA, text):
        B.append(f"narration brief: call to action {hit!r} - never ask the viewer to stay, subscribe or wait")
    for hit in _find(_STOCK, text):
        B.append(f"narration brief: stock line {hit!r} - say the specific thing this judge is about to ask or decide")
    for pat, fix in _JARGON:
        m = re.search(pat, text.lower())
        if m:
            B.append(f"narration brief: court word {m.group(0)!r} - plain words instead ({fix})")
    m = re.search(_PICTURE, text.lower())
    if m:
        B.append(f"narration brief: {m.group(0)!r} describes the picture - say the meaning ('in jail'), not the clothes")
    for hit in _find(_TEASE, text):
        B.append(f"narration brief: {hit!r} opens a second mystery - one story question per setup; a twist goes on its "
                 "own card")
    if "?" in text:
        B.append("narration brief: a question in the narration - state it; no questions to the viewer")
    if sents and len(words_of(sents[-1])) <= 5 and re.search(r"\b(?:19|20)\d\d\b", sents[-1]):
        B.append(f"narration brief: the last sentence {sents[-1]!r} is a bare date bridge - end on the hand-off to the "
                 "first courtroom line or on the stakes")
    if re.search(r"\w:\s", text) or re.search(r"\s[-–—]\s", text):
        W.append("narration brief: a colon or dash in the narration - a voice cannot read it; use a full stop or 'and'")
    sh = sheet or {}
    for field, label in (("deed", "what they did"), ("stakes", "what it could cost")):
        val = re.sub(r"\(.*?\)|\[.*?\]|\bs\d\b.*$", "", str(sh.get(field) or ""))
        keys = sorted({w for w in words_of(val) if len(w) >= 4 and w not in _STOP and w not in _ATTRIB
                       and not w.isdigit()})
        if sheet is not None and not keys:
            B.append(f"narration brief: intro.record_sheet.{field} is empty - the narration must say {label}")
            continue
        said = [k for k in keys if k in ws or (len(k) > 5 and any(w.startswith(k[:5]) for w in ws))]
        if keys and 2 * len(said) < len(keys):          # at least half of the sheet's own words for it
            B.append(f"narration brief: the narration never says {label} (record_sheet.{field}: {sh.get(field)!r}; "
                     f"it says {said or 'none'} of {keys})")
    cw = words_of(cold_open)
    if len(cw) >= 6:
        rep = _ngrams(ws, 6) & _ngrams(cw, 6)
        if rep:
            B.append(f"narration brief: repeats the cold open word for word ({sorted(rep)[0]!r}) - explain it instead")
    card_txt = " ".join(str(c) for c in (card or []))
    for hit in _find(_CTA, card_txt):
        B.append(f"narration brief: the card carries a call to action {hit!r}")
    for line in card or []:
        lw = words_of(line)
        if len(lw) >= 4 and " ".join(lw) in " ".join(ws):
            W.append(f"narration brief: card line {line!r} copies the narration - the card should add a picture of it")
    # read-aloud: word collision at a sentence join ("the state. Stay")
    for a, b in zip(sents, sents[1:]):
        wa, wb = words_of(a), words_of(b)
        if wa and wb and len(wa[-1]) >= 3 and len(wb[0]) >= 3 and wa[-1][:3] == wb[0][:3] and wa[-1] != wb[0]:
            W.append(f"narration brief: {wa[-1]!r} / {wb[0]!r} collide at a sentence join - a voice slurs them")
    counts = {}
    for w in ws:
        if len(w) >= 5 and w not in _STOP:
            counts[w] = counts.get(w, 0) + 1
    for w, c in counts.items():
        if c >= 3:
            W.append(f"narration brief: {w!r} is said {c} times - say it once or twice")
    return B, W


# ------------------------------------------------------------------ proof: every check on a failing and a passing script
HENSON_SHEET = {"deed": "a police report said he beat up his stepfather (s1 10818.9-10841)",
                "stakes": "prison for up to twenty years (s2 10964.1-10973.3)"}
_BAD_V0 = ("Thomas Henson is twenty, in orange, and back in front of Judge Boyd with a new arrest. If she revokes his "
           "probation, he faces up to twenty years. What she tells him off the record ends up in a public warning from "
           "the state. Stay to the end to see where he is now. It started in 2022.")
# the Henson arc narration written by this brief (2026-10-12); HENSON_OLD_VS_NEW.md has its sources
_GOOD = ("A police report said Thomas Henson beat up his stepfather, and in 2022 Judge Boyd still gave him probation. "
         "Then he skipped all ninety sober meetings she ordered and landed in jail for fleeing officers in a car. Now "
         "she decides if he goes to prison for that assault, up to twenty years. Rewind to his first hearing.")


def selftest() -> None:
    def has(msgs, frag):
        return any(frag in m for m in msgs)
    # failing control: the pilot narration Nathan rejected, with its card
    b, w = lint(_BAD_V0, card=["IF SHE REVOKES HIS PROBATION", "UP TO 20 YEARS", "STAY FOR WHERE HE IS NOW"],
                sheet=HENSON_SHEET)
    for frag in ("call to action", "court word 'revokes'", "describes the picture", "second mystery",
                 "bare date bridge", "never says what they did", "never says what it could cost", "the card carries",
                 "stock line"):
        assert has(b, frag), (frag, b)
    assert has(w, "collide"), w
    # passing control: the rewrite, its card and the real cold open
    b, w = lint(_GOOD, card=["SHE ORDERED 90 SOBER MEETINGS", "HE DID NONE", "NOW: UP TO 20 YEARS"],
                sheet=HENSON_SHEET, cold_open="Do you want to be passed around for ramen noodle? Because that's "
                                              "what's going to happen.")
    assert not b and not w, (b, w)
    # each remaining check flips on a one-change variant of the passing script
    b, _ = lint(_GOOD, sheet={"deed": "she stole a truck from a dealership", "stakes": "prison for up to twenty years"})
    assert has(b, "never says what they did") and not has(b, "what it could cost"), b
    b, _ = lint(_GOOD, sheet={})
    assert has(b, "record_sheet.deed is empty"), b
    b, _ = lint(_GOOD, cold_open="and in 2022 Judge Boyd still gave him probation")
    assert has(b, "repeats the cold open"), b
    assert has(lint(_GOOD.replace("Rewind to his", "Rewind to his first: hearing"))[1], "colon or dash")
    assert has(lint(" ".join(_GOOD.split()[:30]) + ".")[0], "30 words")
    assert has(lint(_GOOD.replace("landed in jail", "landed in orange"))[0], "describes the picture")
    assert has(lint(_GOOD.replace("goes to prison", "gets revoked"))[0], "court word")
    assert has(lint(_GOOD.replace("Rewind to his first hearing.", "Now the judge decides."))[0], "stock line")
    assert has(lint(_GOOD.replace("Rewind to his first hearing.", "It all started in 2022."))[0], "bare date bridge")
    assert has(lint(_GOOD.replace("Rewind to his first hearing.", "Stay to the end."))[0], "call to action")
    assert has(lint(_GOOD.replace("Rewind to his first hearing.", "What happens next?"))[0], "question")
    assert has(lint(_GOOD.replace("ninety sober meetings", "ninety sober meetings, sober meetings"))[1], "said 3 times") is False
    assert has(lint(_GOOD.replace("stepfather", "stepfather stepfather stepfather"))[1], "said 3 times")
    assert lint("") == ([], [])
    # the planner scripts on disk before this brief (D:/Boyd Clips/house_work, out/review): every one of the 16 failed
    # at least one blocker except Rosales 2330, which the stranger test failed for having no stakes (DIAGNOSIS.md)


if __name__ == "__main__":
    selftest()
    print("ALL_OK narration_brief selftest")
