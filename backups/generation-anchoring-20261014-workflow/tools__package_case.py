"""Evidence-backed title and thumbnail ideas, with a producer's recommendation.

    python tools/package_case.py casefile  REVIEW_DIR   # whole-hearing CASE_FILE.md + concepts.json
    python tools/package_case.py prepare   REVIEW_DIR   # pull the chosen frames, print the plan (free)
    python tools/package_case.py generate  REVIEW_DIR --approve [--only A]   # images (spends credits)

REVIEW_DIR is a finished Short's review folder (out/review/<date>_<vid>_<start>[_short_only]);
everything is written to <REVIEW_DIR minus _short_only>_package/.

Read this hearing and inspect its real frames. Choose three different reasons to watch,
then recommend the strongest supported idea. A/B/C are test slots, not creative formulas.
Review the actual generated image against its intended promise, at full and phone size.
Cold-reader reactions and feed rankings inform judgment; they never authorize automatic
rewrites or more image spending. Older saved layouts remain reproducible during repairs.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
# its sibling tools (feed_check, ...) import by name: loaded through `boyd package` (importlib, no tools/ on the
# path) prepare() failed "No module named feed_check" (2026-10-08)
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(1, str(ROOT / "tools"))

from boydclips.locked_packaging import TITLE_LEAD, title_opens_with_judge  # noqa: E402 - after sys.path
from boydclips.creative_direction import current as creative_direction
from boydclips import face_gate  # noqa: E402
from boydclips.face_gate import FACE_BRIEF  # noqa: E402

FACE_TRIES = 3              # images per slot before a slot whose faces stay unnatural is held

WINNER = Path(r"D:/Boyd Clips/boyd-brand/thumb_style_winner_2026-09-29.jpg")
PLAYBOOK = ROOT / "docs" / "reference" / "PACKAGING_PLAYBOOK.md"
LQ, RQ = "\u201c", "\u201d"
NL = "\n"

# Every thumbnail's words, all three angles and the Short cover. Nathan 2026-10-01 on B "BEST SNEAKER
# STORE / IN THE WORLD": "if there was person that's never seen a court clip before they should be able to
# understand what the video is AND want to watch it" - "remember that for this and the other thumbnails".
MAX_TITLE = 70   # Nathan's title ceiling (memory boyd-know-case-before-packaging)
# thumbnail words a phone can read: A is one line under two faces, C and each B label wrap onto two lines
# (A planned as Boyd's question has its own cap, MAX_QUESTION_WORDS, below)
MAX_WORDS, MAX_LABEL_WORDS = {"A": 5, "C": 6}, 6
# Nathan 2026-10-05, after the first unattended run on two new hearings ("1 2 and 3 pls"): (1) the pizza case file said
# "there is no heated argument in this hearing" and still made B - two calm faces and words that fit any court clip;
# (2) A and C were the same man at the same size and angle with different words, not "3 very different thumbnails
# each time to ab test"; (3) every face was calm, and in his frame test a flat face won 0 of 6.
# 2026-10-12 (Nathan's creative-restrictions audit): PICTURES and EXPRESSIONS are the words the writer is usually
# offered. A picture or expression outside them, a slot with no faces, a calm face, a repeated picture and a title that
# opens with Judge Boyd are recorded as advice (stranger_check "advisory"), never refused. Hard: accuracy, real frames
# (a face's burst sheet must exist), length limits, the owner's rejections, and a B declared as having no clash.
PICTURES = ("defendant close", "defendant wide", "boyd close", "both faces", "courtroom wide")
EXPRESSIONS = ("calm", "smug", "smirk", "grin", "laughing", "wide-eyed", "shocked", "angry", "shouting", "crying",
               "pleading", "eye-roll", "skeptical", "glaring", "disgusted")
NO_CLASH = "NONE"
# Slot A is Boyd's question. Nathan 2026-10-11, on why the long-form thumbnails were bad: "use a line from in there with
# judge Boyd grilling him and put quotations and a question mark and it would do good and then you make the title make
# sense with it". Every Short cover he liked was her own grilling question in quotes ("HITTING YOUR MOM?", "POINTING
# GUNS IN PEOPLE'S FACES?"). A plan whose A carries bet "boyd_question" is held to the checks in boyd_question_issues;
# an older saved A (no bet key) stays reproducible as it was.
BOYD_QUESTION = "boyd_question"
QUESTION_SUPPORT_SLACK_S = 45.0   # a cited spoken-support second must sit this close to where the question is said
# Nathan 2026-10-11 approved the thumbnail "AFTER YOU SHOOT THE HOUSE, WHAT DO YOU DO?" (9 words, her "And then after you
# shoot the house, what do you do?" without the leading "And then"). A quoted Boyd question may run to 10 words; a
# leading filler may be left off the front of her sentence. The rest of the verbatim run is unchanged: the words must still
# be a contiguous run of what she said, so a word dropped from the middle is not her sentence and is refused.
MAX_QUESTION_WORDS = 10
LEADING_FILLER = ("and then", "and", "so", "well", "okay")
LEADING_FILLER_TEXT = ", ".join(LEADING_FILLER)


def picture_of(concept: dict) -> str | None:
    """The slot's picture from PICTURES; the writer may add a description after it ("defendant close - head and chest")."""
    pic = str((concept or {}).get("picture") or "").strip().lower()
    return next((p for p in PICTURES if pic == p or pic.startswith(p + " ") or pic.startswith(p + "-")
                 or pic.startswith(p + ",") or pic.startswith(p + ":") or pic.startswith(p + ";")), None)
# Nathan 2026-10-04, on an interrogation thumbnail ("I'm not gay!" over a murder suspect): "anyone scrolling is gonna
# stop ... and now they wanna figure out why ... the pipeline has to write the thumbnail captions and titles where they
# wanna figure out why thats happening in judge boyds court room". And on the poll-worker set: "youre too literall you
# have to make it dramatic like defendant gets loud with judge ... the deputy stepping in was context for YOU".
WORDS_RULES = """Write for a stranger scrolling past with the sound off. The picture shows one real dramatic moment; the words make them need to know why it happened in a courtroom. Clear words in the wrong setting stop people (a murder suspect shouting "I'm not gay!" in an interrogation); riddles, clever references and plain charge labels get scrolled past. Sell the emotion a viewer will SEE (he gets loud with the judge, she lies to the judge's face, he won't back down), not the paperwork. Details you learned from the hearing (an officer's hand on an arm, a signed stipulation, a report line) help you understand the moment; they are not the words unless they ARE the drama. Title and thumbnail each carry half the story and never repeat the same main words. Truth: text in quotation marks is word for word what that person said (you may fill in the noun from the question they were answering, never change the meaning); never put invented words in Boyd's or anyone's mouth (a quoted Boyd question is stricter: a contiguous run of her real words, never filled in or reworded); attribute disputed claims; censor text profanity. There are no permanent approved phrases to imitate."""

# Measured 2026-10-04 (data/audience_2026-10-04/): our Studio CTR, the comments of 10M-view crime videos, and the
# giant channels' feeds. Evidence, not a template.
def _craft_block():
    """The compact cross-niche craft block from docs/THUMBNAIL_CRAFT.md (between its prompt-block markers).
    The doc is the one home for this guidance; a missing doc or marker is a bug, not a silent skip."""
    text = (ROOT / "docs" / "THUMBNAIL_CRAFT.md").read_text(encoding="utf-8")
    start, end = "<!-- prompt-block start -->", "<!-- prompt-block end -->"
    if start not in text or end not in text:
        raise RuntimeError("docs/THUMBNAIL_CRAFT.md lost its prompt-block markers")
    return text.split(start, 1)[1].split(end, 1)[0].strip()


CRAFT_BLOCK = _craft_block()

AUDIENCE_EVIDENCE = """Audience evidence: use only supplied, dated and comparable measurements. A prior hit is a clue, not a formula. Views alone do not establish CTR or retention, and a single video does not prove why an idea worked. If no comparable evidence is supplied, describe the creative idea as a hypothesis."""

FRAME = '{"t": source_second, "box": [x0, y0, x1, y1] = that person\'s Zoom tile in the 1280x720 source frame}'
PICTURE = f'one of {" | ".join(PICTURES)} - who is in it and how big; no two slots the same'
FACES = ('[{"who": "defendant" or "boyd", "t": source_second, "expression": one of ' + " | ".join(EXPRESSIONS)
         + ', "burst": "absolute path of the side-by-side sheet of the frames you compared for this face", '
         '"why": "why this frame beat the others in the burst"}] - every face shown, the biggest first')
CONCEPTS_SCHEMA = f"""{{
  "defendant": "how to tell the defendant from everyone else in frame (clothes, position) - never counsel or a deputy",
  "A": {{"bet": "{BOYD_QUESTION}", "angle": "BOYD'S QUESTION: the grilling question she puts to the defendant and why a viewer needs the answer", "viewer_promise": "the answer the viewer needs: what he says back or what he did",
         "support": [{{"t": source_second, "detail": "the verified question, word for word, and who is asking", "source": "transcript reference or inspected clip path", "kind": "spoken"}}],
         "composition": "how her question and the frames are arranged", "title": "the context or answer-tease that makes the question make sense (who he is, what happens); never repeats the question's words",
         "words": "Boyd's real question to the defendant, a contiguous run of her words, ALL CAPS, at most {MAX_QUESTION_WORDS} words, ending with ?", "highlight": "suffix of words to colour yellow",
         "quote": true, "speaker": "boyd", "defendant_frame": {FRAME} (their real reaction to it), "boyd_frame": {FRAME} (her, asking it),
         "defendant_look": "their real expression and gesture as she asks", "boyd_look": "her real expression as she asks it",
         "picture": "{PICTURE}", "faces": {FACES}}},
  "B": {{"angle": "THE CLASH: the most heated real moment between the defendant and Boyd", "viewer_promise": "the confrontation they want to watch",
         "clash_seen": "the verified heated exchange (raised voice, arguing back, refusing, cut off, someone stepping in, or Boyd confronting the lie with the proof) and its source second - or {NO_CLASH} if this hearing has none",
         "support": [{{"t": source_second, "detail": "verified line or observed event", "source": "inspected frame/clip path or transcript reference", "kind": "spoken"}}],
         "composition": "both faces big, each showing its real reaction: the defendant mid-gesture, Boyd's real reaction, words in the space between", "title": "...", "left_label": "first half of one short sentence naming the conflict", "right_label": "second half - the pair reads as one sentence",
         "before_frame": {FRAME} (the defendant at the heated moment), "after_frame": {FRAME} (Boyd's real reaction to it) or null, "after_detail": "what Boyd's face or gesture shows in that frame",
         "picture": "{PICTURE}", "faces": {FACES}}},
  "C": {{"angle": "THE FACT: the single most shocking concrete fact or outcome", "viewer_promise": "the 'wait, what?' they want explained",
         "support": [{{"t": source_second, "detail": "verified line or observed event", "source": "inspected frame/clip path or transcript reference", "kind": "audio"}}],
         "composition": "a picture that looks different from A's at a glance, the fact in big words", "title": "...", "words": "the fact in a few plain words, ALL CAPS", "frame": {FRAME}, "look": "their real expression",
         "picture": "{PICTURE}", "faces": {FACES}}},
  "why_click": {{"A": "one honest sentence", "B": "...", "C": "..."}},
  "producer_selection": {{"slot": "A, B or C", "reason": "why this is the strongest supported reason to watch",
    "strongest_alternative": "the strongest other idea from this hearing", "why_not_alternative": "the tradeoff",
    "distinctness": {{"A": "its particular viewer promise", "B": "how its promise differs", "C": "how its promise differs"}}}}
}}"""


def _package_dir(review: Path) -> Path:
    return review.parent / (review.name.replace("_short_only", "") + "_package")


def _load(review: Path) -> dict:
    """Case facts for a review folder. The pipeline writes them to package_input.json when it
    calls run_after_render(); a Short-only manifest carries them itself."""
    given = review / "package_input.json"
    if given.is_file():
        return json.loads(given.read_text(encoding="utf-8"))
    m = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    src = m["source"]
    if not src.get("file_path"):
        raise SystemExit(f"{review}: manifest has no source file; re-run the case through `boyd run`")
    return {"case_key": m["case"]["case_key"], "video": src["video_id"], "section": src["file_path"],
            "offset": float(src["offset_s"]), "short_plan": str(review / "short_plan.txt"),
            "transcript": str(ROOT / "work" / src["video_id"] / f"{src['video_id']}.transcript.json")}


def slots(c: dict) -> dict:
    """{A,B,C: {title, thumb_text}} - what each Test & Compare pair says."""
    b = c["B"]
    return {"A": {"title": c["A"]["title"], "thumb_text": c["A"]["words"]},
            "B": {"title": b["title"], "thumb_text": f"{b['left_label']} / {b['right_label']}"},
            "C": {"title": c["C"]["title"], "thumb_text": c["C"]["words"]}}


def run_after_render(review: Path, case_key: str, video_id: str, section: Path, offset: float) -> dict:
    """Called by the pipeline when a render finishes: case file + concepts + frames. Spends no
    image credits (generation waits for `boyd package ... --approve`). Writes PACKAGE.txt."""
    review = Path(review)
    (review / "package_input.json").write_text(json.dumps({
        "case_key": case_key, "video": video_id, "section": str(section), "offset": float(offset),
        "short_plan": str(review / "short_plan.txt"),
        "transcript": str(ROOT / "work" / video_id / f"{video_id}.transcript.json")}, indent=1), encoding="utf-8")
    out = _package_dir(review)
    # the pipeline now writes the case file BEFORE the Short edit (the editor cuts from it);
    # don't pay for a second whole-hearing read after the render
    if not ((out / "CASE_FILE.md").is_file() and (out / "concepts.json").is_file()):
        casefile(review)
    try:
        check = vet(review)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - generate re-runs it before any credits
        check = {"error": f"{type(exc).__name__}: {exc}"}
    plan = prepare(review)
    c = plan["concepts"]
    note = ["TITLES + THUMBNAILS (three angles, spec/SPEC.md section 5)"]
    for k, s in slots(c).items():
        st = (check.get("scores") or {}).get(k)
        note += [f"{k} ({c[k]['angle']}):  {s['thumb_text']}", f"   title: {s['title']}",
                 f"   why click: {(c.get('why_click') or {}).get(k, '')}",
                 (f"   stranger: {st['score']}/10{' HELD' if k in check['failed'] else ''} - thinks: {st['about']}"
                  if st else f"   stranger: not run ({check.get('error', '')})")]
        note += [f"   advice: {n}" for n in advisory_notes(check).get(k, [])]
    chosen = plan.get("recommended_slot")
    note += [f"Case file: {_package_dir(review) / 'CASE_FILE.md'}",
             f"Producer recommendation: {chosen or 'not recorded; legacy package' }.",
             "Images not generated yet - inspect the recommendation, then approve the requested slots:",
             f'  boyd package "{review}" --approve --only {chosen or "A"}     (spends image credits; explicit request required)']
    (review / "PACKAGE.txt").write_text(NL.join(note) + NL, encoding="utf-8")
    return plan


def _rival(video_id: str) -> str:
    seeds = sorted((ROOT / "out" / "viral_seed").glob("*.json"))
    if not seeds:
        return "unknown"
    data = json.loads(seeds[-1].read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    rows = [x.get("rival") for x in items if x.get("video_id") == video_id and x.get("rival")]
    return "; ".join(f'{r.get("channel")}: "{r.get("rival_title")}" ({r.get("views")} views)' for r in rows[:2]) or "none known"


def casefile(review: Path, *, concepts: bool = True) -> None:
    info, out = _load(review), _package_dir(review)
    out.mkdir(exist_ok=True)
    frames_dir = out / "frames_seen"
    sp = Path(info.get("short_plan") or "")
    short_line = (f"- The Short already cut from it: {sp}" if sp.is_file()
                  else "- No Short has been cut yet (this case file feeds the Short editor too).")
    prompt = creative_direction() + "\n\n" + f"""Build the CASE FILE for one Judge Stephanie Boyd hearing (187th District Court, Bexar County TX,
streamed on Zoom), then THREE title + thumbnail concepts. Know the case like the back of your hand before you write a word.
Do NOT generate images, do NOT edit code, do NOT post anything.

- Transcript (whole docket, word times in SOURCE seconds): {info['transcript']}. Find where this hearing is called and
  where it ends (it is around the case {info['case_key']}); read ALL of it. Auto-captions: no speaker labels - infer.
  Before a spoken line goes on a thumbnail, check it is really what was said (captions mishear).
- Video: {info['section']} - its t=0 is source second {info['offset']}. Before deciding the key moments, scan the
  whole hearing visually with frames about every 10-15 s plus visible scene changes. Look for changes in posture,
  expressions, movement, people approaching or physical contact even when the transcript sounds routine. Inspect
  a bounded sequence around promising visual changes (about every 1 s over 10-20 s; a few frames per second for
  brief contact) and compare it with the spoken exchange. Save inspected frames/clips under {frames_dir}.
  Consider vocal escalation where you can actually review the audio; never infer tone from capitals or claim to
  have heard audio you did not inspect. Record that limitation. Zoom: Boyd has her own
  tile (her chambers); the courtroom tile shows the defendant with counsel/deputies - learn who is who, and measure
  each tile's pixel box in the 1280x720 frame.
{short_line}
- Rival packaging of this hearing: {_rival(info['video'])}
- Historical packaging research at {PLAYBOOK} is optional, for a specific comparison only; it is not current direction.

Write {out / 'CASE_FILE.md'}: the story (who, charge, why here, what they claim, what Boyd does, exact outcome), the
5 most dramatic moments a stranger would stop scrolling for, ranked - emotion you can SEE and HEAR (someone losing
their temper, arguing back, lying to the judge's face, refusing, breaking down, getting shut down mid-excuse), not
the charge - with timestamps and spoken/visual/audio evidence, the defendant's own lines that the hearing proves false
or that sound wrong in a courtroom (denials, excuses, defiance), what we SEE (clothes, cuffs,
objects, expressions, movement or contact) with frame/clip files, Boyd's strongest reactions, her sharpest grilling
questions to the defendant (word for word, source second, ranked by how badly a viewer wants the answer), and what the rival
sold and got wrong. Compare audiovisual moments as well as lines. Describe observed contact precisely: an officer
touching an arm does not by itself establish arrest, restraint, intent or a custody order. State uncertainty.

The CASE_FILE.md is also read by the Short editor BEFORE it chooses the cut. Include these source headers on
their own lines (replace the window placeholders with the verified hearing bounds, in source seconds):
Source: `{info['video']}`
Case window: SOURCE_START-SOURCE_END source seconds.

Include the exact heading `## Verified visual moments`. Under it, record only events whose footage you actually
inspected, using this format (substitute real timestamps, a verbatim grounded quote and existing absolute paths):
1. **SOURCE_START-SOURCE_END: concise observed event.**
   - Transcript: "exact spoken quote of at least three words" at SOURCE_TIME.
   - Visible action: what the inspected sequence actually shows, including uncertainty or limits.
   - Evidence frame: [Frame](<absolute/path/to/inspected-frame.jpg>).
   - Evidence clip: [Clip](<absolute/path/to/inspected-clip.mp4>).
Each numbered range must be no more than 40 seconds, wholly inside this hearing, and include the quoted speech
and enough context to see the action. Keep continuation bullets indented and do not insert blank lines inside
an item. Include at least one real inspected local frame or clip link; omit the other if it does not exist.
Never create a claimed event or an evidence path merely to satisfy the format. Acceptable existing evidence
files are jpg/jpeg/png/webp or mp4/mkv/webm. Words prove the spoken exchange, not the visible action. These are
candidate observations, not mandatory hooks or proof that the strongest moment is visual.
If no event was verified, write the heading followed by: No verified visual moments found in the inspected footage.
If footage could not be inspected, explicitly report that limitation instead of inventing an event.

Then write {out / 'concepts.json'} exactly in this shape:
{CONCEPTS_SCHEMA}
A/B/C are three different bets on why a stranger clicks, the same three every case (Nathan 2026-10-04: "3 very
different thumbnails each time to ab test"):
A BOYD'S QUESTION - Judge Boyd's own grilling question to the defendant, word for word, in quotation marks, ending
  with a question mark (Nathan 2026-10-11: "use a line from in there with judge Boyd grilling him and put quotations
  and a question mark ... and then you make the title make sense with it"; every Short cover he liked was her question
  in quotes, "HITTING YOUR MOM?", "POINTING GUNS IN PEOPLE'S FACES?"). Pick the question with the MOST tension: the one
  a viewer most wants answered, where she is cornering him, doubting him or refusing to let a story stand and the
  answer is not obvious. Not a routine question (name, plea, "do you understand?") and not a lecture line. The words
  are a contiguous run of what she really said, at most {MAX_QUESTION_WORDS} words (fewer is stronger when the question
  still stands whole): you may cut words from the front or the back of her sentence to fit, and a leading filler
  ({LEADING_FILLER_TEXT}) is the first thing to cut, but never reword, reorder, drop a word from the middle or
  fill anything in, and read it against the transcript (captions mishear). Set bet "{BOYD_QUESTION}", speaker "boyd", quote true, and put the verified question in support as a
  "spoken" row at its source second. The thumbnail does not have to explain the case: it makes a stranger NEED to know
  what he says back or what he did. The TITLE supplies the context or the answer-tease (who he is, what happens) and
  must make sense with the question, in different words. Pick boyd_frame where she asks it and defendant_frame for his
  real reaction (eyes up, caught, defiant). The defendant's own line is not slot A any more: it can still be C's words
  or part of B's labels when it IS the fact or the clash (quoted word for word, attributed to him).
B THE CLASH - the most heated real moment between the defendant and Boyd: raised voice, arguing back, pleading,
  being cut off, someone stepping in, or Boyd confronting the lie with the proof. Both faces big, his gesture and
  her real reaction. The words name the confrontation as drama in plain words a stranger gets instantly, never the
  charge. If this hearing has no real clash, set B.clash_seen to "{NO_CLASH}" (still fill B's other keys): B is then held
  and A/C run as a two-way test. A held B is a correct result; a padded one is not (two calm faces won 22% in
  Nathan's ratings, and "SHE ASKS WHY / HE HAS NO ANSWER" fit any court clip).
C THE FACT - the one concrete fact or outcome that makes people say "wait, what?" (the age, the deal vs the
  sentence, the absurd reason), in a picture that looks different from A's.
Three different pictures (Nathan: "3 very different thumbnails each time to ab test"): give each slot a picture
from {", ".join(PICTURES)}, no two slots the same. The same person at the same size twice is one thumbnail with new
words. If A is the defendant close, C can be Boyd's real reaction to the fact (boyd close), the defendant at a
different moment shown wider (defendant wide: the podium, the deputies, the cuffs) or the whole courtroom tile.
Faces that react: for every face you put on a thumbnail, pull a burst of that person's tile around the moment (a
frame every 0.25-0.5 s across about 8 s), put them side by side in one sheet under {frames_dir}, look at it, and
pick the frame whose expression is most wrong for the moment. Record each face in "faces", biggest first, with that
sheet's path. "calm" is an honest answer and is never refused (it is only noted as advice): a flat face won 0 of 6 in
Nathan's frame test, and a small reacting inset does not rescue it (insets won 1 of 12). When the defendant never reacts,
the reacting face is often Boyd's - make her the main face. A picture with no face (the evidence object, a wide room)
may have an empty "faces" list.
What Nathan's 126 rated test thumbnails showed (docs/taste_bank, 2026-10-05) - evidence for choosing, not a template:
- Words that won: a LIE or denial the viewer can tell is false ("IT WASN'T MINE.", "I DON'T STEAL CARS" from the man
  who stole a car), Boyd calling the lie ("I DON'T BELIEVE YOU."), or the shocking act in plain words with its
  context ("JAIL GUARD TASED HIS OWN TRAINEES"). Words that lost: shrugs and dodges ("I DON'T KNOW, MA'AM.",
  "I CANNOT REMEMBER ANY NAMES"), Boyd's lecture lines, side jokes, and a bare charge label.
- Picture that won: the defendant alone, big, with their strongest real expression (42% yes vs 22% for two faces).
  Two people won only when Boyd holds the proof (a signed confession) or is calling out the lie; two calm faces lose.
- Lettering: big condensed letters with a thick black outline and NO box behind them. White, yellow, or white with
  a yellow last word all won on the same image; strips, bars and boxes behind the words lost. Quotes keep their
  quotation marks ("yes but with quotations").
- The frame sets the ceiling: with a flat frame no words won (0 of 6); with the defendant's smirk or worried face
  4 of 6 lines won. Lines that lost even on good frames: side jokes ("JUDGE WOULD BAN HIM FROM PIZZA"), a bare
  charge label ("64 AND PUNCHED AN ELECTION WORKER"), a sympathetic line with no twist ("ALL I WANTED TO DO WAS
  GO VOTE"), and lines longer than about six words.
- Choosing the frame (frame test, same words, only the moment changed): won = eyes up and visible with a face that is
  wrong for the moment - smug chin-up, a big grin, or wide-eyed like they just got caught mid-denial. Lost = eyes
  down, face hidden in hands, head down, pleading, or flat mid-sentence talking. Single verdicts are noisy (the same
  idea re-rendered flipped yes/no), so these are patterns across cases, not rules about one image.
Decide from the ranked dramatic moments, not from the charge: each slot's picture is one of the strongest moments
you found. The three must not share the same main words; each sells a different reason to click. Never invent an
argument the footage does not show.
For EVERY slot add viewer_promise (what the viewer wants to see resolved or experience, not just the topic)
and support (a nonempty list of {{"t": source_seconds, "detail": "the verified line, visible event or heard vocal
change supporting it", "source": "inspected frame/clip path or transcript reference", "kind": "spoken"}}).
For each support item choose kind from spoken, visual or audio according to what was actually inspected;
the example kinds do not assign evidence types to slots. Source references and observed detail are required.
Before finalising words, check each slot as a stranger: would they stop on the picture and words, and would
a plain label of the charge (what happened on paper) lose to the emotion this hearing actually shows? If so, rewrite.
A thumbnail is not an explanation: it makes the viewer need to know what happens, and the title makes it make sense.
A quoted Boyd question that leaves the answer open is doing its job.
In producer_selection recommend one slot, explain the strongest alternative and its tradeoff, and say how the
three viewer promises differ. Different wording, colours or faces alone do not make different promises. If the
case does not support three strong distinct ideas, say that in distinctness; do not invent one to fill a slot.
Choose each composition to communicate its promise at phone size; why_click explains why it could work.
Frames: A supplies Boyd asking the question (boyd_frame) + the defendant's real reaction (defendant_frame; either
may be used small or left out if it weakens the question), B supplies the defendant at the heated moment
(before_frame) + Boyd's real reaction (after_frame), C supplies the frame for its own picture.
Add a composition string to each slot describing the fresh arrangement of its real frames and exact text.
Keep recognizable typography and natural courtroom footage. Do not copy an old winner's composition or expressions.
{AUDIENCE_EVIDENCE}
{WORDS_RULES}
{CRAFT_BLOCK}
Frames: real moments only, where the named person is clearly visible and their REAL expression fits - never plan to
edit an expression. Titles at most 70 characters. No defendant names; censor profanity. why_click: honest, per angle.
{TITLE_LEAD}"""
    if not concepts:
        prompt = prompt.split("Then write ", 1)[0].replace(
            "streamed on Zoom), then THREE title + thumbnail concepts.", "streamed on Zoom).")
        prompt += "\nWrite only CASE_FILE.md and its evidence frames. Do not write or modify concepts, titles, thumbnails or other case assets."
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read Write Glob Grep", "--output-format", "text"]
    print(f"case file -> {out} (headless Claude; a few minutes)")
    from boydclips.config import load_config
    from boydclips.planning_agent import run as run_planning_agent
    res = run_planning_agent(cmd, load_config(), ROOT, out, "casefile", timeout=3600, case_context=info,
                             permitted_files=["CASE_FILE.md", "concepts.json"] if concepts else ["CASE_FILE.md"])
    (out / "casefile_run.log").write_text((res.stdout or "") + NL + (res.stderr or ""), encoding="utf-8")
    expected = out / ("concepts.json" if concepts else "CASE_FILE.md")
    if res.returncode or not expected.is_file():
        raise SystemExit(f"case file failed (exit {res.returncode}), expected {expected.name} - see {out / 'casefile_run.log'}")
    if concepts:
        if notes := validate_new_concepts(json.loads(expected.read_text(encoding="utf-8")), Path(info["transcript"])):
            print(f"concepts accepted; unusual treatments recorded (advice only): {json.dumps(notes, ensure_ascii=False)}")
    print(res.stdout[-2000:])


# The stream's highest-bitrate 720p formats (vp9 ~1.6 Mbps, avc1 HLS ~1.4 Mbps) against the ~0.3-0.5 Mbps copy the
# docket fetch keeps: cleaner faces give the image model less to re-draw (2026-10-01 face test, Porras A).
HQ_FORMAT = "609/232/247/398/bv*[height<=720]"


def _hq_full(video: str, t: float, dst: Path) -> bool:
    """A full 1280x720 still at source second `t` from the stream's best-bitrate format (a 2 s ranged fetch)."""
    clip = dst.with_name(dst.stem + "_hq.mp4")
    try:
        subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", HQ_FORMAT, "--download-sections",
                        f"*{max(0.0, t - 1):.2f}-{t + 1:.2f}", "-o", str(clip), "--force-overwrites",
                        f"https://www.youtube.com/watch?v={video}"], check=True, timeout=180, capture_output=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(clip), "-frames:v", "1", str(dst)],
                       check=True, timeout=60)
        return dst.is_file()
    except (subprocess.SubprocessError, OSError):
        return False
    finally:
        clip.unlink(missing_ok=True)


def _frame(section: str, offset: float, spec: dict, dst: Path, video: str = "") -> Path:
    """The real still for `spec` ({t, box}), cropped to that person's Zoom tile and upscaled 2x: from the stream's
    best-bitrate format when it can be fetched, else from the section. (Native-size crops with a 'keep it soft'
    brief made blurry faces on 2026-10-01 - Nathan: "look how blurry it is"; the approved sets used 2x.)"""
    from PIL import Image
    full = dst.with_name(dst.stem + "_full.png")
    if not (video and _hq_full(video, float(spec["t"]), full)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, float(spec['t']) - offset):.2f}", "-i",
                        section, "-frames:v", "1", str(full)], check=True)
    im = Image.open(full).convert("RGB")
    box = spec.get("box")
    if box:
        x0, y0, x1, y1 = (int(v) for v in box)
        im = im.crop((x0, y0, x1, y1))
        im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    im.save(dst)
    return dst


def _guard(c: dict, review: Path) -> dict:
    """The standing text rules, enforced in code: profanity censored, no defendant name,
    titles within YouTube's 100 characters, highlight a suffix of the words."""
    import re
    from boydclips.censor import censor
    from boydclips.locked_packaging import _name_terms
    for k in ("A", "B", "C"):
        for key in ("title", "words", "highlight", "left_label", "right_label"):
            if c[k].get(key):
                c[k][key] = censor(" ".join(str(c[k][key]).split()))
        if len(c[k]["title"]) > 100:
            raise ValueError(f"concepts.json {k} title is over 100 characters")
    if is_boyd_question(c["A"]):
        # the quotation marks are drawn from the quote flag (_briefs); a writer who typed them into the words keeps them
        c["A"]["words"], wrapped = _strip_wrapping_quotes(c["A"]["words"])
        if wrapped:
            c["A"]["quote"] = True
    hi, words = c["A"].get("highlight") or "", c["A"]["words"]
    if not words.upper().endswith(hi.upper()):
        c["A"]["highlight"] = words.split()[-1]
    manifest, given = review / "manifest.json", review / "package_input.json"
    case = (json.loads(manifest.read_text(encoding="utf-8")).get("case") or {}) if manifest.is_file() else         (json.loads(given.read_text(encoding="utf-8")).get("case") or {}) if given.is_file() else {}
    texts = {f"{k} {s}": v for k, sl in slots(c).items() for s, v in sl.items()}
    for term in _name_terms(case):
        for where, text in texts.items():
            if re.search(rf"\b{re.escape(term)}\b", text, re.I):
                raise ValueError(f"concepts.json {where} uses the defendant's name ({term}); rewrite it")
    return c


STRANGER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {k: {"type": "object", "additionalProperties": False,
                       "properties": {"about": {"type": "string"}, "score": {"type": "integer"},
                                      "reason": {"type": "string"}},
                       "required": ["about", "score", "reason"]} for k in "ABC"},
    "required": ["A", "B", "C"]}
STRANGER_NOTE = """
Here the options are the A/B/C thumbnails of one long-form video. For each, first write `about`: in one
plain sentence, what you think the video is, as someone who has never seen a court clip would guess from
these alone. Then score it.
A thumbnail may be the judge's own quoted question to the defendant (the quotation marks and the question mark are
the point). Judge it WITH its title as the pitch: the question is the hook and the title supplies the context or
the answer-tease. A thumbnail is not an explanation. It earns a high score when the question makes you need to know
what he says back or what he did, and loses points only when the question is generic, means nothing without knowing
the hearing, or the picture contradicts it."""
# Nathan 2026-10-01 on the birthday redo (11_PVRXnPRc): "every single thumbnail has a bad caption ... the thumbnail
# needs to be clickable by anyone". All three had passed at 7 because the critic read each caption WITH its title,
# and the title explained it ("YOU'RE JUST TIMING YOUR USE" + "...Timing Her Cocaine Use Around Court Drug Tests").
# Most of a feed decides on the picture before reading the title, so every slot is also judged with no title.
THUMB_ALONE_NOTE = """
THIS ROUND HAS NO TITLE: you see only the picture and the big words, the way most people meet a thumbnail in a
feed before reading anything else. Report what the actual words and picture communicate and what makes you want
to watch. Separate incomprehension from useful curiosity: the thumbnail need not explain every fact or reveal
the answer. A readable incident label is not automatically compelling, and a question is not automatically vague.
A quoted question from the judge may leave the answer open on purpose: that gap is the hook, so ask whether you
would wonder what the answer is, not whether it explains the case.
Do not invent context that only the title or knowledge of the hearing could supply."""
# Nathan 2026-10-04, after the poll-worker set: the stranger test rewarded plain description while the feed test
# (tools/feed_check.py) rewarded the hook, and the rewriter kept falling back to a charge label. One judge now asks
# for both: understood AND picked over viral crime videos.
HOOK_NOTE = """Rate the clarity and specific reason to watch THIS case. Explain the concrete strength or problem. Do not compare against a memorized winner or enforce an angle formula; ratings are advice, not an approval or a rewrite instruction."""
STRANGER_VERSION = "stranger-2026-10-11-boyd-question"


def _options(c: dict) -> dict:
    """What a scroller meets for each slot: title, the big words, and what the picture shows."""
    b = c["B"]
    pic_b = ("two panels: the defendant as they walked in, then " + (b.get("after_detail") or "the consequence")
             if b.get("after_frame") else "the defendant alone, big, in a courtroom")
    a_words = (f"{LQ}{c['A']['words']}{RQ}" if is_boyd_question(c["A"]) and c["A"].get("quote")
               else c["A"]["words"])   # a scroller sees the quotation marks on Boyd's question
    return {"A": {"title": c["A"]["title"], "thumbnail_words": a_words,
                  "picture": c["A"].get("composition") or "the defendant and the judge side by side"},
            "B": {"title": b["title"], "thumbnail_words": f"{b['left_label']} {b['right_label']}", "picture": b.get("composition") or pic_b},
            "C": {"title": c["C"]["title"], "thumbnail_words": c["C"]["words"],
                  "picture": c["C"].get("composition") or "close-up of the defendant, the courtroom behind in black and white, words in a red box"}}


_QUOTE = re.compile(r'[“"]([^”"]{3,})[”"]')


def _norm_words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split()


def unsaid_quotes(c: dict, transcript_words: list[str]) -> dict:
    """{slot: [quoted spans not said]} - a quote on a thumbnail or title must be in the hearing word for word
    (2026-10-04: the feed judge proposed "SHE SWUNG FIRST!" - wrong gender, never said - and the case-file writer
    nearly put Boyd's "it's self-defense" in the defendant's mouth)."""
    hay = " " + " ".join(transcript_words) + " "
    bad = {}
    for k in "ABC":
        texts = [str(c[k].get(x) or "") for x in ("title", "words", "left_label", "right_label")]
        miss = [q for t in texts for q in _QUOTE.findall(t) if " " + " ".join(_norm_words(q)) + " " not in hay]
        if miss:
            bad[k] = miss
    return bad


def is_boyd_question(concept: dict) -> bool:
    """A slot planned as Boyd's question. Older saved plans carry no bet and are not held to these checks."""
    return str((concept or {}).get("bet") or "").strip().lower() == BOYD_QUESTION


def word_cap(slot: str, concept: dict | None = None) -> int:
    """The most thumbnail words a phone can read for this slot: MAX_WORDS, except a slot A planned as Boyd's
    question, which may run to MAX_QUESTION_WORDS (her whole question, e.g. 9 words, beats a clipped one)."""
    if slot == "A" and is_boyd_question(concept or {}):
        return MAX_QUESTION_WORDS
    return MAX_WORDS[slot]


def _strip_wrapping_quotes(text: str) -> tuple[str, bool]:
    """(the text without a wrapping pair of double quotes, whether it had one)."""
    m = re.fullmatch(r'\s*[“"](.*?)[”"]\s*', text, re.S)
    return (m.group(1).strip(), True) if m else (text.strip(), False)


def _spoken_tokens(words: list[dict]) -> list[tuple[str, float, str]]:
    """The hearing as (normalised word, source second, caption word), censored the way the thumbnail's text is,
    so a masked word on the thumbnail still matches what was said."""
    from boydclips.censor import censor
    out = []
    for w in words:
        raw = str(w.get("w") or "")
        for n in _norm_words(censor(raw)):
            out.append((n, float(w.get("t") or 0.0), raw))
    return out


def _question_spots(tokens: list[tuple[str, float, str]], question: list[str]) -> list[int]:
    """Start index of every place the whole question run is said, word for word."""
    n = len(question)
    if not n:
        return []
    return [i for i in range(len(tokens) - n + 1)
            if tokens[i][0] == question[0] and [t[0] for t in tokens[i:i + n]] == question]


def _sentence_end(tokens: list[tuple[str, float, str]], last: int) -> str:
    """The mark the caption puts at the end of the sentence the word at `last` sits in ('' when none is near)."""
    for j in range(last, min(last + 20, len(tokens))):
        tail = tokens[j][2].rstrip("\"'”’)]")[-1:]
        if tail in ("?", ".", "!"):
            return tail
    return ""


def boyd_question_issues(concept: dict, tokens: list | None = None) -> list[str]:
    """Why a slot A planned as Boyd's question must be held ([] = it stands). Nathan 2026-10-11: her own grilling
    question to the defendant, in quotation marks, ending with a question mark. `tokens` is _spoken_tokens of the
    hearing (None = no transcript: only the checks that need none run). The transcript has no speaker labels, so
    "Boyd as speaker" is the declared speaker plus a spoken support row at the second she says it."""
    from boydclips.censor import censor
    issues = []
    speaker = re.sub(r"[^a-z ]", "", str(concept.get("speaker") or "").lower()).strip()
    if not re.fullmatch(r"(judge )?(stephanie )?boyd", speaker):
        issues.append(f"slot A is Boyd's question, so its speaker must be boyd (got {concept.get('speaker')!r}); "
                      "the defendant's own line belongs in C or B")
    body, wrapped = _strip_wrapping_quotes(str(concept.get("words") or ""))
    shown = censor(body)
    if not (concept.get("quote") is True or wrapped):
        issues.append("Boyd's question must be in quotation marks (quote: true)")
    if shown.count("?") != 1 or not shown.endswith("?") or re.search(r"[.!](\s|$)", shown):
        issues.append(f'Boyd\'s question must be one question ending with "?" (got {shown!r})')
    question = _norm_words(shown)
    if len(question) < 2:
        issues.append("Boyd's question needs at least two words")
    spoken = [r for r in (concept.get("support") or []) if isinstance(r, dict) and r.get("kind") == "spoken"]
    if not spoken:
        issues.append("support needs a spoken row: her question word for word at its source second")
    if tokens is not None and len(question) >= 2:
        spots = _question_spots(tokens, question)
        if not spots:
            issues.append(f"Boyd never said {shown!r} word for word in the hearing transcript: use a contiguous run of "
                          "her real words (captions mishear, so recheck the audio)")
        else:
            if all(_sentence_end(tokens, i + len(question) - 1) in (".", "!") for i in spots):
                issues.append(f"the transcript has her saying {shown!r} as a statement, not a question: pick a "
                              "question she really asked")
            heard = [tokens[i][1] for i in spots]
            cited = [float(r["t"]) for r in spoken if isinstance(r.get("t"), (int, float)) and not isinstance(r["t"], bool)]
            if cited and not any(abs(t - h) <= QUESTION_SUPPORT_SLACK_S for t in cited for h in heard):
                issues.append(f"the spoken support seconds {cited} are not where she says it "
                              f"(source second {', '.join(f'{h:.0f}' for h in heard[:3])})")
    return issues


def b_has_no_clash(c: dict) -> bool:
    """A new plan's B whose writer explicitly declared that the hearing has no real clash (clash_seen starts with NONE).
    That declaration is the only thing that holds B: a B with no clash_seen, or a blank one, is a normal concept (the
    2026-10-12 creative-restrictions repair; a clash is still never invented, so a declared NONE stays held)."""
    b = c.get("B") or {}
    return str(b.get("clash_seen") or "").strip().upper().startswith(NO_CLASH)


def picture_holds(c: dict) -> dict:
    """What a new plan's pictures show, before any image credits: B declared with no real clash (the only hold: there is
    nothing true to show), and two things that are ADVICE only since the 2026-10-12 repair - a slot whose faces are all
    calm and a slot that repeats an earlier slot's picture. Legacy plans carry none of these keys.
    Faces are listed biggest first: a calm main face is not rescued by a reacting inset (insets won 1 of 12 in
    Nathan's ratings); with two faces at equal size one reacting face carries it (Boyd calling the lie)."""
    no_clash = ["B"] if b_has_no_clash(c) else []

    def calm(f) -> bool:
        return isinstance(f, dict) and str(f.get("expression") or "").strip().lower() == "calm"

    all_calm = [k for k in "ABC" if k not in no_clash and isinstance(c[k].get("faces"), list) and c[k]["faces"]
                and (all(calm(f) for f in c[k]["faces"]) if picture_of(c[k]) == "both faces"
                     else calm(c[k]["faces"][0]))]
    seen, same = {}, {}
    for k in "ABC":
        pic = picture_of(c[k]) or str(c[k].get("picture") or "").strip().lower()
        if k in no_clash or not pic:
            continue
        if pic in seen:
            same[k] = seen[pic]
        else:
            seen[pic] = k
    return {"no_clash": no_clash, "all_calm": all_calm, "same_picture": same}


def treatment_notes(c: dict) -> dict:
    """Picture and expression words outside the writer's usual lists. They are recorded, never refused: the lists are
    suggestions for the writer (2026-10-12 creative-restrictions repair). {"picture_unlisted": {slot: picture},
    "expression_unlisted": {slot: [expression, ...]}}; empty parts are left out."""
    pictures, expressions = {}, {}
    for k in "ABC":
        concept = c.get(k) or {}
        pic = str(concept.get("picture") or "").strip()
        if pic and picture_of(concept) is None:
            pictures[k] = pic
        faces = concept.get("faces") if isinstance(concept.get("faces"), list) else []
        odd = [str(f["expression"]) for f in faces if isinstance(f, dict)
               and str(f.get("expression") or "").strip() and f["expression"] not in EXPRESSIONS]
        if odd:
            expressions[k] = odd
    return {key: val for key, val in (("picture_unlisted", pictures), ("expression_unlisted", expressions)) if val}


def advisory_notes(res: dict) -> dict:
    """{slot: [plain-words note]} for everything stranger_check recorded as advice (never a hold)."""
    adv, notes = res.get("advisory") or {}, {}
    for k in adv.get("judge_first", []):
        notes.setdefault(k, []).append("the title opens with Judge Boyd (her name also works in the tags and description)")
    for k in adv.get("all_calm", []):
        notes.setdefault(k, []).append("every face on it is calm (a flat face won 0 of 6 in Nathan's frame test); a reacting "
                                       "frame may sell the moment better, if the hearing has one")
    for k, other in (adv.get("same_picture") or {}).items():
        notes.setdefault(k, []).append(f"it repeats {other}'s picture; a different picture makes a stronger comparison")
    for k, pic in (adv.get("picture_unlisted") or {}).items():
        notes.setdefault(k, []).append(f"picture {pic!r} is outside the usual list ({', '.join(PICTURES)}); allowed")
    for k, odd in (adv.get("expression_unlisted") or {}).items():
        notes.setdefault(k, []).append(f"expression {', '.join(odd)} is outside the usual list; allowed")
    return notes


def stranger_check(out: Path, c: dict, critics=None, transcript: Path | None = None) -> dict:
    """Nathan's stranger test on A/B/C, before any image credits: Claude, then Grok cold, each slot keeps the
    lower score (locked_packaging's critic, the same one the Short cover gets). Saved in concepts.json per slot,
    under the words it judged: only a slot whose words changed is judged again (2026-10-01: the same A scored
    7 then 6 when it was re-judged beside a rewritten B). A pass is evidence, not the verdict (R65)."""
    import hashlib
    from boydclips import locked_packaging as lp
    options = _options(c)
    shas = {k: hashlib.sha256((lp.TITLE_VERSION + STRANGER_VERSION + json.dumps(v, sort_keys=True)).encode()).hexdigest()[:16]
            for k, v in options.items()}
    saved = c.get("stranger_check") or {}
    scores = {k: v for k, v in (saved.get("scores") or {}).items() if v.get("sha") == shas.get(k)}
    todo = [k for k in "ABC" if k not in scores]
    if todo:
        schema = {**STRANGER_SCHEMA, "properties": {k: STRANGER_SCHEMA["properties"][k] for k in todo},
                  "required": todo}
        answered = {k: set() for k in todo}
        for name, ask in (critics if critics is not None else _critics(schema)):
            for view in ("with title", "thumbnail alone"):
                shown = {k: (options[k] if view == "with title" else
                             {kk: vv for kk, vv in options[k].items() if kk != "title"}) for k in todo}
                try:
                    got = ask(lp.CLICK_PROMPT + STRANGER_NOTE + HOOK_NOTE + (THUMB_ALONE_NOTE if view == "thumbnail alone" else ""),
                              shown)
                except Exception as exc:  # noqa: BLE001 - one critic down: the other's scores stand, noted
                    print(f"stranger check: {name} unavailable ({type(exc).__name__}: {exc})")
                    continue
                for k in todo:
                    g = got.get(k) or {}
                    answered[k].add(view)
                    score = int(g.get("score", 0))
                    if k not in scores or score < scores[k]["score"]:
                        scores[k] = {"score": score, "about": str(g.get("about", "")),
                                     "reason": f"[{name}, {view}] {g.get('reason', '')}", "sha": shas[k]}
        if any(len(v) < 2 for v in answered.values()) and all(k in scores for k in todo):
            # a slot judged only with its title is not judged: the title can carry weak words
            raise RuntimeError("stranger check: the thumbnail-alone view got no answer")
        if any(k not in scores for k in todo):
            raise RuntimeError("stranger check: no critic answered")
    # advice only (2026-10-12): a title that opens with Judge Boyd is noted, never a hold
    judge_first = [k for k in "ABC" if title_opens_with_judge(options[k]["title"])]
    # Nathan's title rule is 70 characters (2026-10-01 redo set 2: the case-file writer kept writing 83-86 for B/C
    # while this route only enforced YouTube's 100); an over-long title fails like a weak one and gets rewritten.
    too_long = [k for k in "ABC" if len(options[k]["title"]) > MAX_TITLE]
    # Words a phone can read: the birthday A "JUDGE CATCHES HER COCAINE DRUG TEST TRICK" (7 words) rendered as one
    # small line, unreadable at feed size (2026-10-01). Legibility only - what the words say stays free.
    too_wordy = [k for k in "ABC" if (max(len(str(c["B"].get(x) or "").split()) for x in ("left_label", "right_label"))
                                      > MAX_LABEL_WORDS if k == "B" else len(str(c[k]["words"]).split()) > word_cap(k, c[k]))]
    holds = picture_holds(c)
    # Nathan's verdict outranks the critic: a slot he rejected fails until its words change (2026-10-01, robbery C
    # "ROBBED DRUG DEALERS. JUDGE GAVE THEM $0" passed the critic at 7: "C is kinda weak it doesn't make sense")
    # editor_rejected: the same gate for the reviewer's verdict (R65 - only show what you would click), labelled
    # as the editor's so it is never passed off as Nathan's (2026-10-01: Perry C "MOM BANNED FROM WORKING WITH
    # KIDS" - a standard probation condition sold as the shocking fact)
    owner = {k: ("" if who == "owner_rejected" else "editor: ") + r["why"]
             for who in ("editor_rejected", "owner_rejected") for k, r in (c.get(who) or {}).items()
             if k in options and r.get("words") and r["words"] in (options[k]["thumbnail_words"], c[k].get("words"))}
    tpath, unsaid, tokens = transcript, {}, None
    quote_check = bool(tpath and Path(tpath).is_file())
    if quote_check:
        heard = json.loads(Path(tpath).read_text(encoding="utf-8")).get("words", [])
        unsaid = unsaid_quotes(c, _norm_words(" ".join(w["w"] for w in heard)))
        tokens = _spoken_tokens(heard)
    # Boyd's question (slot A): her real words, a question, in quotation marks, her speaking - held when not
    boyd_q = {k: bad for k in "ABC" if is_boyd_question(c.get(k)) and (bad := boyd_question_issues(c[k], tokens))}
    # failed = accuracy, legibility limits, the owner's explicit rejections, and a B the writer declared has no clash
    # (nothing true to show). Subjective picture and title habits are recorded under "advisory", never in "failed"
    # (Nathan 2026-10-12 creative-restrictions repair); the same lists also stay at the top level for older readers.
    res = {"min": lp.CLICK_MIN, "scores": scores, "judge_first": judge_first, "too_long": too_long, "too_wordy": too_wordy, "owner_rejected": owner,
           "unsaid_quotes": unsaid, "boyd_question": boyd_q, "quote_check_ran": quote_check, **holds,
           "advisory_low": [k for k in "ABC" if scores[k]["score"] < lp.CLICK_MIN],
           "advisory": {"judge_first": judge_first, "all_calm": holds["all_calm"], "same_picture": holds["same_picture"],
                        **treatment_notes(c)},
           "failed": [k for k in "ABC" if k in too_long or k in too_wordy or k in owner or k in unsaid or k in boyd_q
                      or k in holds["no_clash"]]}
    c["stranger_check"] = res
    (out / "concepts.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def _critics(schema: dict = STRANGER_SCHEMA) -> list:
    from boydclips.config import load_config
    from boydclips.llm import build_backend
    cfg = load_config()
    be = build_backend(cfg)
    critics = [("claude", lambda prompt, opts: be.complete(
        prompt, json.dumps(opts, ensure_ascii=False, indent=1), schema, "package_stranger_check"))]
    if cfg.get("analysis.grok_critic") is True:
        from boydclips import grok
        critics.append(("grok", lambda prompt, opts: grok.click_check(prompt, schema, opts)))
    return critics


def _rewrite(review: Path, failed: list[str], res: dict) -> None:
    """One rewrite of the failed slots by the case-file writer, told what the stranger thought it was."""
    out = _package_dir(review)
    c_now = json.loads((out / "concepts.json").read_text(encoding="utf-8"))
    notes = advisory_notes(res)
    why = NL.join(f"  {k}: the stranger thought it was \"{res['scores'][k]['about']}\" and scored it "
                  f"{res['scores'][k]['score']}/10 - {res['scores'][k]['reason']}"
                  + (f" | the title is {len(_options(json.loads((out / 'concepts.json').read_text(encoding='utf-8')))[k]['title'])}"
                     f" characters, over {MAX_TITLE}: shorten ONLY the title, keep the words"
                     if k in res.get("too_long", []) else "")
                  + (f" | the thumbnail has too many words to read on a phone (A at most {MAX_WORDS['A']}, or {MAX_QUESTION_WORDS} for Boyd's question, C {MAX_WORDS['C']}, each B label"
                     f" {MAX_LABEL_WORDS}): fewer, bigger words that still say what happened"
                     if k in res.get("too_wordy", []) else "")
                  + (f" | ADVICE ONLY, not a reason it failed: {'; '.join(notes[k])}" if k in notes else "")
                  + (f" | THE OWNER REJECTED IT: {res['owner_rejected'][k]}" if k in res.get("owner_rejected", {}) else "")
                  + (f" | these quotes were never said in the hearing: {res['unsaid_quotes'][k]}" if k in res.get("unsaid_quotes", {}) else "")
                  + (f" | NOT A VALID BOYD QUESTION: {'; '.join(res['boyd_question'][k])}" if k in res.get("boyd_question", {}) else "")
                  + (f" | FEED TEST: lost to the viral videos (ranked {fn['rank']} of 6); the viewer read it as "
                     f"\"{fn['about']}\" and said: {fn['fix']} - use the idea only if it is TRUE to the hearing"
                     if (fn := (c_now.get("feed_notes") or {}).get(k)) else "")
                  for k in failed)
    prompt = f"""The thumbnail concepts in {out / 'concepts.json'} failed the stranger test for {', '.join(failed)}:
{why}
Read {out / 'CASE_FILE.md'} and rewrite ONLY those slots in concepts.json - the words (or B's labels) and the title,
and the frame only if the new words need a different real moment ({FRAME}) or the problem is the picture or a calm
face; then update that slot's picture and faces too (a new burst sheet under {out / 'frames_seen'}). Keep each slot's angle and every other
key as it is, including "stranger_check" and "feed_notes". Do NOT generate images, edit code or post anything.
Keep each slot's bet as planned (for example A Boyd's question, B the clash, C the fact). The words (with the title) must
tell a stranger what is at stake AND make them need the answer, over viral crime videos - never fall back to a plain label
of the charge or sentence. A slot planned as Boyd's question stays her own question: a contiguous run of her real words,
in quotation marks, ending with "?", bet "{BOYD_QUESTION}", speaker "boyd", quote true; if it was held for the words, pick
a different real question she asked (more tension, or one that is really a question), never a reworded one.
{AUDIENCE_EVIDENCE}
TRUTH: every word true to the hearing. Text in quotation marks must be what was said, word for word, by the person
it is pinned on - check the transcript. A claim the defendant makes is attributed ("SAYS ...", "TELLS JUDGE ...");
a fact he disputes or that only a police report states is never written as fact. Never invent a quote.
{WORDS_RULES}
{TITLE_LEAD}
No defendant names; censor profanity; titles at most 70 characters."""
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read Write Edit Glob Grep", "--output-format", "text"]
    print(f"stranger test failed for {', '.join(failed)}: rewriting (headless Claude)")
    from boydclips.config import load_config
    from boydclips.planning_agent import run as run_planning_agent
    res_run = run_planning_agent(cmd, load_config(), ROOT, out, "rewrite", timeout=1800, case_context=lambda: _load(review),
                                 permitted_files=["concepts.json"])
    (out / "rewrite_run.log").write_text((res_run.stdout or "") + NL + (res_run.stderr or ""), encoding="utf-8")


def _transcript_of(review: Path) -> Path | None:
    """The hearing transcript for the quote check; None when the case record has none (the check then
    reports itself not run in stranger_check's result)."""
    try:
        return Path(_load(review)["transcript"])
    except (OSError, KeyError, ValueError, SystemExit):
        return None


def vet(review: Path, want: str = "ABC", critics=None, rounds: int = 0) -> dict:
    """Record advice; hold objective defects and explicit rejections. Rewrites require an explicit request."""
    out = _package_dir(review)

    def check() -> dict:
        return stranger_check(out, _guard(json.loads((out / "concepts.json").read_text(encoding="utf-8")), review),
                              critics, transcript=_transcript_of(review))

    res = check()
    for _ in range(rounds):
        # a B held for having no real clash stays held: a rewrite would have to invent one
        failed = [k for k in res["failed"] if k in want and k not in res.get("no_clash", [])]
        if not failed:
            break
        _rewrite(review, failed, res)
        res = check()
    notes = advisory_notes(res)
    for k in "ABC":
        s = res["scores"][k]
        print(f"stranger {k}: {s['score']}/10 {'HELD' if k in res['failed'] else 'ok'} - thinks: {s['about']}")
        for note in notes.get(k, []):
            print(f"  advice {k}: {note}")
    return res


def validate_new_concepts(c: dict, transcript: Path | None = None) -> dict:
    """New work must contain its reasoning; legacy input remains readable elsewhere. A slot marked as Boyd's question
    (bet boyd_question) is checked word for word against the hearing's transcript when given. Accuracy and real frames
    are hard: support evidence, a composition, any face's existing burst sheet, a producer selection. Which slot sells
    what, the picture word, whether faces appear and the expression word are the writer's choice (2026-10-12): unusual
    values are recorded, not refused. Returns the advisory notes (treatment_notes), {} when there are none."""
    from feed_check import support_issue
    tokens = None
    if transcript and Path(transcript).is_file():
        tokens = _spoken_tokens(json.loads(Path(transcript).read_text(encoding="utf-8")).get("words", []))
    for slot in "ABC":
        concept = c.get(slot) or {}
        if issue := support_issue(concept):
            raise ValueError(f"new concept {slot}: {issue}")
        if not str(concept.get("composition") or "").strip():
            raise ValueError(f"new concept {slot} needs its own composition")
        if is_boyd_question(concept):
            if issues := boyd_question_issues(concept, tokens):
                raise ValueError(f"new concept {slot}: " + "; ".join(issues))
        if slot == "B" and b_has_no_clash(c):
            continue   # declared no clash: held, never generated, so no picture plan needed
        faces = concept.get("faces")
        if faces is None:
            continue   # an object-led or wide picture may show no face
        if not isinstance(faces, list):
            raise ValueError(f"new concept {slot}: faces must be a list (empty when the picture shows no face)")
        for face in faces:
            if not isinstance(face, dict) or not isinstance(face.get("expression"), str) or not face["expression"].strip():
                raise ValueError(f"new concept {slot}: each face needs an expression (any plain word for what it shows)")
            if not Path(str(face.get("burst") or "")).is_file():
                raise ValueError(f"new concept {slot}: the burst sheet for {face.get('who')} does not exist "
                                 f"({face.get('burst')}) - compare real frames before choosing one")
    if producer_choice(c) is None:
        raise ValueError("new concepts need an explicit producer selection and alternative rationale")
    return treatment_notes(c)


def producer_choice(c: dict) -> str | None:
    """An explicit supported recommendation; legacy packages have no inferred choice."""
    choice = c.get("producer_selection")
    if choice is None:
        return None
    if not isinstance(choice, dict) or choice.get("slot") not in ("A", "B", "C"):
        raise ValueError("producer_selection needs an explicit A, B or C slot")
    if choice["slot"] == "B" and b_has_no_clash(c):
        raise ValueError("producer_selection cannot be B: B is held because the hearing has no real clash")
    for key in ("reason", "strongest_alternative", "why_not_alternative"):
        if not isinstance(choice.get(key), str) or not choice[key].strip():
            raise ValueError(f"producer_selection is missing {key}")
    if any(not str((choice.get("distinctness") or {}).get(k) or "").strip() for k in "ABC"):
        raise ValueError("producer_selection must compare all three viewer promises")
    from feed_check import support_issue
    slot = choice["slot"]
    if issue := support_issue(c[slot]):
        raise ValueError(f"producer selection {slot}: {issue}")
    return slot


def _write_selected_title(out: Path, c: dict) -> None:
    slot = producer_choice(c)
    if slot:
        (out / "TITLE.txt").write_text(c[slot]["title"] + NL, encoding="utf-8")
    elif not (out / "TITLE.txt").is_file():
        # Compatibility for old consumers; this is not a producer recommendation.
        (out / "TITLE.txt").write_text(str(c.get("title") or c["A"]["title"]) + NL, encoding="utf-8")
    if slot is None:
        print("Legacy package: existing/default headline retained; no producer selection recorded.")


def prepare(review: Path) -> dict:
    info, out = _load(review), _package_dir(review)
    c = _guard(json.loads((out / "concepts.json").read_text(encoding="utf-8")), review)
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    specs = {"A_defendant": c["A"]["defendant_frame"], "A_boyd": c["A"]["boyd_frame"],
             "B_before": c["B"]["before_frame"], "B_after": c["B"].get("after_frame"), "C": c["C"]["frame"]}
    frames = {k: str(_frame(info["section"], info["offset"], v, fdir / f"{k}.png", info.get("video", "")))
              for k, v in specs.items() if v}
    chosen = producer_choice(c)
    pairs = slots(c)
    if chosen:
        c["title"], c["thumb_text"] = pairs[chosen]["title"], pairs[chosen]["thumb_text"]
    else:
        c.setdefault("title", c["A"]["title"])
        c.setdefault("thumb_text", c["A"]["words"])
    plan = {"concepts": c, "frames": frames, "section": info["section"], "slots": pairs,
            "selection_status": "recommended" if chosen else "legacy_unselected",
            "recommended_slot": chosen}
    (out / "PLAN.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    for k, s in slots(c).items():
        print(f"{k} {c[k]['angle']:14s} {s['thumb_text']}  |  {s['title']}")
    print(f"frames -> {fdir}\nProducer recommendation: {chosen or 'not recorded (legacy package)'}. "
          "Inspect the intended promise and real frames before approving the requested image slots.")
    return plan


# Look and lettering from Nathan's rated tests (docs/taste_bank, 2026-10-04/05): "remember this is reality court",
# "less ai like and a little grainy" (light grain is added after generation by tools/realify.py), "too much white in
# the background", "hands are retarded", "yes but with quotations"; the model twice invented a channel tag.
KEEP = ("Keep every real person's exact likeness, age, skin, hair, clothing and REAL expression as in the frames - "
        "never redraw, beautify or change an expression, never invent props or events. "
        "LOOK: a real still from the Zoom court stream, just cleaner - natural camera angles (the courtroom camera low "
        "at the podium mic looking up at the defendant; Boyd from her own webcam), neutral natural colour with no "
        "amber or cinematic grade, real skin and fabric texture with no airbrushing or studio sharpness. The ceiling "
        "lights and bright walls sit clearly darker than the faces. Every visible hand is a clean, natural, still "
        "hand; crop out any hand that is motion-blurred in the frame. "
        "LETTERING unless the composition says otherwise: huge condensed heavy white letters with a thick black "
        "outline, last word bright yellow, NO box, strip or bar behind the words, in the emptiest part of the frame, "
        "never over any part of a head or face. "
        "A quoted line keeps its curly quotation marks. Render only the exact text given: no channel name, logo, "
        "tag or extra caption. No Zoom labels, borders or logos. Keep the bottom-right corner clear.")
HEAD = ("Use case: compositing / identity-preserve. One finished YouTube long-form thumbnail, exact 16:9 landscape. "
        "The inputs are real stills from a Zoom-streamed court hearing (Judge Stephanie Boyd, 187th District Court) "
        "and the ONLY source of people, faces, clothing and objects. Judge Boyd is on Zoom from her own chambers - "
        "never place her in the courtroom. " + FACE_BRIEF)


def _briefs(c: dict, frames: dict) -> dict:
    who = f"The defendant is: {c['defendant']}. Never put counsel, deputies or anyone else in their place."
    a = c["A"]
    words, hi = a["words"], a.get("highlight") or a["words"].split()[-1]
    white = words[: len(words) - len(hi)].strip()
    quote = bool(a.get("quote"))
    q = (f" Curly quotation marks around the line ({LQ} before the first word, {RQ} after the last, same colours "
         f"as the words next to them).") if quote else " No quotation marks."
    brief_a = (f"{HEAD} Input 3 is the WINNER style reference: copy its framing, colour grade and typography, never its "
               f"people or words.{NL}{who}{NL}Two people, both big, heads level. LEFT: the defendant from input 1, "
               f"chest-up - {a.get('defendant_look', 'their real expression')}, exactly as in the frame. RIGHT: Judge "
               f"Boyd from input 2 - {a.get('boyd_look', 'mid-sentence')}, exactly as in the frame. Real backgrounds "
               f"softly blurred.{NL}TYPOGRAPHY like the winner: ONE line of tall condensed ultra-heavy sans-serif "
               f"(Anton style), all caps, 13-16% of the height, 85-92% of the width, lower band, never over a face; "
               f"white {white}, bright yellow {hi}; thick black outline, soft shadow.{q} Exact words: {words}. No "
               f"other words, no period.{NL}{KEEP}")
    b = c["B"]
    if frames.get("B_after"):
        brief_b = (f"{HEAD}{NL}{who}{NL}STYLE: before/after split, two vertical panels side by side with a thin "
                   f"white divider. LEFT panel from input 1: the defendant as they walked in, chest-up, big. RIGHT "
                   f"panel from input 2: the consequence on camera - {b.get('after_detail', '')} - kept exactly as in "
                   f"the frame (show cuffs only if they are visible there). Each panel gets one short label on a solid "
                   f"strip at the bottom, heavy condensed all-caps sans-serif: LEFT '{b['left_label']}' white on "
                   f"black, RIGHT '{b['right_label']}' white on red, each label fitting its panel with margins. Exact "
                   f"words: only those two labels, no punctuation.{NL}{KEEP}")
        b_inputs = [frames["B_before"], frames["B_after"]]
    else:
        brief_b = (f"{HEAD} Input 2 is the WINNER style reference for colour and typography only.{NL}{who}{NL}ONE "
                   f"person only: the defendant from input 1, big, centred, chest-up, real courtroom softly blurred. "
                   f"Two lines of Anton-style caps in the lower band: line 1 white '{b['left_label']}', line 2 yellow "
                   f"'{b['right_label']}'. Exact words only those.{NL}{KEEP}")
        b_inputs = [frames["B_before"], str(WINNER)]
    cc = c["C"]
    brief_c = (f"{HEAD}{NL}{who}{NL}STYLE: stark close-up. The defendant from input 1 - {cc.get('look', 'real expression')} "
               f"- face and shoulders filling the RIGHT 55% in natural colour; the rest is the real courtroom darkened "
               f"and desaturated almost to black-and-white, background faces soft and dark. Text top-left in a SOLID "
               f"bright-red rectangle, white heavy rounded sans-serif (Montserrat Black), 2 lines, tilted -3 degrees. "
               f"Exact words: {cc['words']}. No other words, no punctuation.{NL}{KEEP}")
    briefs = {
        "A": ([frames["A_defendant"], frames["A_boyd"], str(WINNER)], brief_a, f"{LQ}{words}{RQ}" if quote else words),
        "B": (b_inputs, brief_b, f"{b['left_label']} / {b['right_label']}"),
        "C": ([frames["C"]], brief_c, cc["words"]),
    }
    # Existing saved plans keep their accepted composition. New plans supply
    # their own idea and receive only this hearing's real frames, no old winner.
    for slot in "ABC":
        if composition := str(c[slot].get("composition") or "").strip():
            inputs, _, text = briefs[slot]
            inputs = [p for p in inputs if str(p) != str(WINNER)]
            briefs[slot] = (inputs,
                           f"{HEAD}{NL}{who}{NL}COMPOSITION: {composition}{NL}"
                           f"Recognizable channel type: bold condensed, high contrast, readable on a phone. "
                           f"Natural courtroom colour. Fit the text without covering faces. "
                           f"Exact text, no additional words: {text}.{NL}{KEEP}", text)
        if promise := str(c[slot].get("viewer_promise") or "").strip():
            inputs, brief, text = briefs[slot]
            briefs[slot] = (inputs, brief + f"{NL}VIEWER PROMISE: {promise}{NL}"
                            f"Supporting hearing evidence: {json.dumps(c[slot].get('support') or [], ensure_ascii=False)}. "
                            "Communicate this idea through the supplied real frames and exact approved text. "
                            "Evidence describes what happened; it does not authorize inventing a visible event.", text)
    return briefs


def _facecheck(out: Path, plan: dict) -> None:
    """FACECHECK.jpg: each generated image next to the real frames it came from, for the
    identity check (a generated face must still be that person)."""
    from PIL import Image
    src = {"A": ["A_defendant", "A_boyd"], "B": ["B_before", "B_after"], "C": ["C"]}
    rows = []
    for k in "ABC":
        if not (out / f"{k}.jpg").is_file():
            continue
        tiles = [Image.open(plan["frames"][f]).convert("RGB") for f in src[k] if plan["frames"].get(f)]
        tiles = [t.resize((int(t.width * 360 / t.height), 360)) for t in tiles]
        gen = Image.open(out / f"{k}.jpg").convert("RGB").resize((640, 360))
        w = sum(t.width for t in tiles) + 660
        row = Image.new("RGB", (w, 370), "black")
        x = 0
        for t in tiles:
            row.paste(t, (x, 5)); x += t.width + 5
        row.paste(gen, (x + 15, 5))
        rows.append(row)
    if rows:
        sheet = Image.new("RGB", (max(r.width for r in rows), 370 * len(rows)), "black")
        for i, r in enumerate(rows):
            sheet.paste(r, (0, i * 370))
        sheet.save(out / "FACECHECK.jpg", quality=88)


HELD_FILE = "HELD.json"


def _write_held(out: Path, vetted: dict, want: list[str]) -> None:
    """Record in one place the slots deliberately left without an image. A held slot is a correct
    two-way test (spec/SPEC.md section 5); readiness and upload accept a missing A/B/C image only
    when it is named here, so an image missing for no recorded reason is still a failure. A slot
    whose image exists is never held, and a later run that makes it removes it from the record."""
    path = out / HELD_FILE
    try:
        prior = json.loads(path.read_text(encoding="utf-8")).get("held") or {}
    except (OSError, ValueError, AttributeError):
        prior = {}
    held = {k: str(v) for k, v in prior.items() if k in ("A", "B", "C") and not (out / f"{k}.jpg").is_file()}
    for k in want:
        if (out / f"{k}.jpg").is_file():
            held.pop(k, None)
        elif k in (vetted.get("no_clash") or []):
            held[k] = "no real clash in the hearing: held, the other slots run as a two-way test"
        elif k in (vetted.get("failed") or []):
            held[k] = "held by an objective defect or an explicit rejection (see concepts.json stranger_check)"
        else:
            held[k] = "no try kept real, natural faces (see FACE_GATE.json)"
    path.write_text(json.dumps({"held": dict(sorted(held.items()))}, indent=1, ensure_ascii=False),
                    encoding="utf-8")


def generate(review: Path, only: list[str]) -> None:
    from boydclips import cover_gen
    out = _package_dir(review)
    # Cold-reader advice and objective checks precede spending. Scores never trigger a remake.
    want = only or list("ABC")
    if any(k not in ("A", "B", "C") for k in want):
        raise ValueError("--only accepts A, B and/or C")
    vetted = vet(review, "".join(want))
    held = [k for k in vetted["failed"] if k in want]
    # a held slot no longer stops the others (2026-10-04: one held A blocked B and C that passed)
    if held:
        print(f"HELD {', '.join(held)}: objective defect or explicit rejection - see {out / 'concepts.json'} "
              f"(stranger_check); fix the words, then generate those again")
    only = [k for k in want if k not in held]
    if not only:
        raise SystemExit(f"HELD {', '.join(held)}: nothing passed the stranger test")
    plan = prepare(review)
    runner = cover_gen.make_runner(cover_gen.configured_settings())
    sources = {"A": ["A_defendant", "A_boyd"], "B": ["B_before", "B_after"], "C": ["C"]}
    gate_log = out / "FACE_GATE.json"
    gates = json.loads(gate_log.read_text(encoding="utf-8")) if gate_log.is_file() else {}
    for slot, (inputs, brief, text) in _briefs(plan["concepts"], plan["frames"]).items():
        if only and slot not in only:
            continue
        # every real face checked against its real frame; a failed image is made again, then held (face_gate)
        for attempt in range(1, FACE_TRIES + 1):
            job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief=brief, text=text,
                                inputs=[("style_ref" if Path(p) == WINNER else "source_frame", Path(p)) for p in inputs],
                                out_name=f"{slot}.png")
            res = runner.generate(job, out / "work" / f"{slot}_{attempt}")
            trial = out / f"{slot}.try{attempt}.jpg"
            cover_gen.normalize(Path(res["file"]), trial, cover_gen.LANDSCAPE)
            verdict = face_gate.check(trial, [Path(plan["frames"][f]) for f in sources[slot] if plan["frames"].get(f)])
            gates.setdefault(slot, []).append({"attempt": attempt, "file": trial.name, **verdict})
            gate_log.write_text(json.dumps(gates, indent=1, ensure_ascii=False), encoding="utf-8")
            if verdict["ok"]:
                trial.replace(out / f"{slot}.jpg")
                # light grain after the face check (Nathan 2026-10-05: "i only like the lightest level")
                sys.path.insert(0, str(ROOT / "tools"))
                from realify import realify
                from PIL import Image
                try:
                    realify(Image.open(out / f"{slot}.jpg"), 1).save(out / f"{slot}.jpg", quality=95)
                except OSError as exc:  # not a readable image: keep the file, say the grain was not added
                    print(f"{slot}: light grain NOT added ({exc})")
                print(slot, "->", out / f"{slot}.jpg", f"faces real (try {attempt})")
                break
            print(f"{slot} try {attempt}: face not natural - {verdict['why']}")
        else:
            (out / f"{slot}.jpg").unlink(missing_ok=True)
            print(f"HELD {slot}: no try kept real, natural faces ({FACE_TRIES} images) - see {gate_log}")
    _write_held(out, vetted, want)
    _write_selected_title(out, plan["concepts"])
    (out / "TITLES.json").write_text(json.dumps(plan["slots"], indent=1), encoding="utf-8")
    _facecheck(out, plan)
    # Review the actual pixels. A cold feed reaction is followed by an informed
    # comparison with the intended promise; both advise, neither spends again.
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import feed_check
        made = "".join(k for k in "ABC" if (not only or k in only) and (out / f"{k}.jpg").is_file())
        results = feed_check.check_package(out, made)
        print(feed_check.report({k: results[k] for k in made if k in results}))
    except Exception as exc:                       # noqa: BLE001 - the images stand; say the check did not run
        print(f"FEED CHECK DID NOT RUN: {exc}")
        return
    print(f"Judge each at full size and 168px, and read {out / 'FACECHECK.jpg'} before showing anyone (R65).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("casefile", "prepare", "generate"))
    ap.add_argument("review_dir", type=Path)
    ap.add_argument("--approve", action="store_true", help="generate: Nathan's OK to spend image credits")
    ap.add_argument("--only", default="", help="generate: comma list of A,B,C")
    a = ap.parse_args()
    review = a.review_dir.resolve()
    from boydclips import case_lock
    from boydclips import llm
    with case_lock.folder(review), llm.case_scope(case_lock.folder_key(review)):
        return _main_locked(a, review)


def _main_locked(a, review):
    if a.step == "casefile":
        casefile(review)
    elif a.step == "prepare":
        prepare(review)
    else:
        if not a.approve:
            print("generate spends image credits: pass --approve (Nathan's OK)")
            return 2
        generate(review, [x.strip().upper() for x in a.only.split(",") if x.strip()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
