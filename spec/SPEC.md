# THE SPEC

**This file governs. If anything else in the repo disagrees with it, this wins
and the other file is wrong.**

Rewritten 2026-09-28 at Nathan's request: *"overwrite the old bs stuff that was
written in there by the other ais the stuff that makes slop"*. Everything here
is either his own words (quoted) or a rule he has confirmed. The previous text,
including the research tables and dead ends, is kept at
`docs/archive/codex-era/SPEC-before-2026-09-28-rewrite.md`. It binds nothing.

---

## 1. THE PRODUCT

Judge Stephanie Boyd, 187th District Court, clipped for Texas Trial Tracker.

    SHORT       the banger moment, as long as it takes (max 3 min), vertical
    LONG-FORM   the hearing it came from, 8-20 min, house style (spec/HOUSE_EDIT.md)

The whole job, in his words:

> "find banger judge boyd clip ... then we clip them ourselves so we have the
> highest quality and bit rate, then we crop it, always crop out the zoom logo
> in the bottom, so crop, cut, make the short, make the thumbnail and thats it
> its so so so simple"

No stacked workers, skills or scorers in the default path. Publishing needs
Nathan's OK (section 6 says what is already OK'd).

---

## 2. WHAT A BANGER IS

**Anything entertaining that happens in court that a regular everyday person
would find entertaining without having to know law.** The proof is people
arguing in the comments — his near-breakout video had exactly that.

> "im trying to clip strictly bangers, u know like drama but it has to have back
> and fourth or like the judge has to call out the defendant on their bs"

> "a banger is ANYTHING entertaing that happens in the court"

> "it's also when people have ridiculous excuses"

> "she goes off on people and really calls people out and people give up their
> right to stay silent and they have to talk"

> "it's dead serious but funny to us or like oh damn, or when she scolds a
> person for doing something bad so also it's when it's harsh too"

> "sometimes judge Boyd warns them then throws them in the slammer"

### Two flavours

1. **The caught lie / ridiculous excuse.** Someone gives an excuse that sounds
   fine to them and ridiculous to everyone else. Boyd puts a hole in it. They
   have to answer, and they are stuck.
   - Maurice Brown blames the pandemic for a violation from 2017 — she does not
     believe the pandemic started in 2017.
   - Tabarus Warren sold a rental item on Marketplace and "doesn't know why".
2. **Visible foolery.** You can *see* it on the screen.
   - RC Curtis in bed on Zoom saying he is at work.
   - Kevin Jenkins in shorts — in 29 years he never owned pants?
   - Richard Ortiz brought "a king-size bed into court as an exhibit".

### The test (every candidate, read from the spoken lines)

1. **Two people answer each other at least twice.** She asks or catches; they
   answer; she hits the answer. "Yes, ma'am" is not an answer.
2. **If her lines alone tell the whole story, drop it.** A monologue is not the
   product, and neither is a compliant defendant — compliance kills a clip.
3. **A stranger can take a side from the words in the clip.** No legal
   background, no case summary needed.
4. **It ends on the catch or their answer.** A jail number can land after that.
   **A sentence alone is never the banger.**

Exception for visible foolery: a sight gag you can picture (smoking on Zoom,
in bed, no pants) plus Boyd reacting to it passes even when the person barely
speaks — the sight gag is the other half of the exchange. (Found by the proof
run 2026-09-28: Williams smoking on Zoom failed rules 1-2 as written.)

Exception for consequence on camera: Boyd scolds someone hard and the
consequence lands right there — *"Deputy Laura could you do me a favor, could
you place the handcuffs on him please"* — passes even when the person barely
speaks. Evidence: that exact moment is the rival channel's most-viewed Boyd
video (891k, "Judge Boyd Shuts Down Mom's Courtroom Disrespect!"), and it is
Nathan's own *"sometimes judge Boyd warns them then throws them in the
slammer"*. Reading a report or conditions aloud with no consequence still drops.

### Always drop

Resets, paperwork, late lawyers, scheduling, Boyd reading conditions to a quiet
defendant, a lawyer doing all the talking, jury trials (closed-room Zoom audio).

### His picks, 2026-08-21

- A defendant who argues back and will not accept it: **the best kind of video**
- A defendant caught in a clear lie: **top tier, always post**
- Lawyer does all the talking, defendant barely speaks: **skip**
- Crying or begging: *"great - emotion sells"*
- Family in the room who speak: adds drama, better if she goes after them
- Case type does not matter: *"whatever has the best exchange"*

---

## 3. FINDING THEM

**Read the captions. Do not rank cases.** The old scorer looked for "a story" —
a sentence, a sad fact, a reset — and kept missing the fight. It is replaced,
not repaired.

1. **Seed from proof first** (his standing order): *"for now until further notice
   get viral clips or clips from already viral judge boyd videos and then we clip
   them ourselves"*. Find the moment in a video that already went viral, match
   it to the original 187th stream, and re-clip from the source.
2. **Then any stream, any date.** The brain reads caption windows against §2's
   test and returns: the quoted back-and-forth, which flavour, and one line on
   why a regular person would care.
3. **The finder is proven before it is trusted.** It must find the known
   bangers (Warren, Brown, Chavez, Castillo, Morales, Curtis, Williams, Jenkins,
   Ortiz, plus the posted Porus, Moore and Valdez) and must reject the known
   duds (the late-lawyer reset, the paperwork mix-up).
4. **The next cases come from `docs/VIDEO_QUEUE.md` first** - the list Nathan
   committed 2026-10-04 (*"keep a mental note of that so we have those video to
   for sure make"*), found by the entertainment finder
   (`docs/reference/entertaining_finder_2026-10-04.md`). Anything new proposed to
   him is a quoted-lines row (NATHAN_RULES R50). Pick on entertainment: never swap
   a case down for convenience (2026-10-04, *"although you did it corectly its
   just not as entertaining"*). Auto-captions are checked against the audio
   before a cut.
5. **Search YouTube for the case** and record who has already posted it. A
   high-profile case nobody else posted beats a well-packaged ordinary one;
   where someone has posted it, *"we will do it better and add more"*.

Safety runs separately (`spec/SAFETY_RULES.md`) and outranks this file on
safety.

---

## 4. FORMAT

### Short (locked 2026-09-21)

- *"Boyd grilling him, keep the argument, end on the jail sentence"* — or a
  teaser cut on the line itself, like Valdez's "five years".
- **No set length** (Nathan 2026-09-28: *"you could do both there shouldnt be
  a set limit thats literally limiting you if it fits it fits but you dont
  have to force it to a certain length"*). The only limits: YouTube's Shorts
  maximum (3 minutes), and a Short must hold a hook and a payoff. The viewer
  pass (payoff_editor.WATCH_PROMPT) is advisory only: recorded, never obeyed.
  It scored the rivals' own winners 5/10 (a 6.3M-view Short 3/10).
- **One continuous stretch first.** 25 rival Shorts aligned to the source
  (research/rival_shorts/REPORT.md, views-weighted): 18/25 are one uncut piece;
  median 35.8 s (3/25 inside the old 45-59 s); they open on a Boyd line ~5 s
  into her turn and end on the sentence/consequence (69% of views) or her burn
  (29%); always chronological. When they cut, it is one cut skipping a Boyd
  aside or a second exchange. So: cut only what a viewer would skip (aside,
  paperwork, crosstalk, a dead stretch, a second exchange). Natural pauses
  stay; only a dead stretch over 2.5 s is cut.
- **Hook first** (Nathan 2026-09-29: *"the crow bar one the hook needs to be
  str0onger for example it should start with her saying why are you going to a
  church thinking its okay to break in with a crowbar ... all of the shorts need
  a really strong hook or people instantly swipe away"*). The first 3 s are Boyd
  naming what the person did (payoff_editor.hook_problem). The brain names
  `hook_line`; the Short starts on it where the story starts (or within its
  first 3 s), else plays it first as a cold open, then the story in order. That
  one cold open is the only reordering (payoff_editor.verify_cold_open). The
  rivals never reorder (above); this is where we beat them, not copy them.
- **The brain sees examples**, not a rule list: it gets the 3 most similar
  rival Shorts as KEPT/CUT source text (`edit_examples.py`,
  research/rival_shorts/examples) as evidence to beat, not a template. Cut craft (pads, fades) is measured: spec/REVERSE_EDIT.md.
- No dead air at the head: start when Boyd starts talking.
- Crop out the Zoom logo and the attorney box. **Defendant on top, Boyd on the
  bottom** (Nathan 2026-09-28: "Defendant on top"; NATHAN_RULES R46), both
  centred, same size. Boyd's tile is found by face recognition, never by
  left/right.
- Captions: 2-4 word cards, the WHOLE line shown with red on the word being
  said (Nathan 2026-09-28: *"the line should already have everything then red
  on just the word theyre currently saying"*). A card appears on its first
  spoken word, never before, and never spans a speaker change or a pause
  (>= 0.35 s), so the next line is not readable early (R34). The defendant's
  just above the split, Boyd's just below. Anyone else (lawyers, clerk,
  probation, family) is "other": grey captions on the seam. Punch-ins ON.
- Wrapper OFF (voiceover, circle, arrow — *"on the short can you remove the
  wrapper of the voice the circle and arrow"*).
- End: **"FULL VIDEO OUT NOW" + whoosh.** On upload the long-form is set as the
  Short's Related video; the long-form publishes first.

### Long-form

- **8-20 minutes** (*"50 min is way too long"*). Under ~6-7 min is too thin.
- **House style is the long-form** (Nathan 2026-09-29: *"okay so every video from
  now on will be made like that?"*). `spec/HOUSE_EDIT.md` is the format: cold
  open (both faces) -> sting -> case-file intro (Eric narration, papers
  highlighted, the records-verified name and age on the tag) -> the hearing in
  order as real court, off-story stretches left out, story-serving moves
  (name tags, pop-ups, punch-ins, replays), natural colour, then the watch-back.
  Edited like a pro, per video, not by a template (2026-10-03).
- Crop the Zoom logo. High bitrate. Watermark on the body only, never on the
  sting.
- The old `boyd run` long-form (sting, then the raw hearing from "court is
  calling", only black screens and "call them back" cut) is the fallback when a
  house render cannot be made, said so in the review.

---

## 5. PACKAGING

**Replaced 2026-09-29.** Nathan: *"yeah i like that do that from now on with the
thumbnails"* / *"and titles"*, after the case-file thumbnails
(`out/review/_casefile_thumbs_2026-09-29/`). The earlier template rules
(A Audit / B Sentence / C Roast, brain TITLE_PROMPT, click-check scores) are
superseded - he: *"do not use the pipeline as a anchor ... it was so narrow and
thats why it kept making slop"*. Research behind this: `docs/reference/PACKAGING_PLAYBOOK.md`. The old
packaging spec (Audit-benchmark titles, BOYD_EDITORIAL_V2, the A/B/C pair route) is
`docs/archive/PACKAGING-2026-08-18-to-09-23.md`.

### Method (titles and thumbnails, every long-form)

1. **Know the case.** `CASE_FILE.md` from the WHOLE hearing: story, exact
   outcome, the shocking facts with timestamps, what we SEE (clothes, chains,
   envelope, pregnancy, custody), Boyd's reactions, what the rival sold and got
   wrong. Frames are looked at, not guessed (R64).
2. **Title + thumbnail words as one pair a normal person understands.** Look at
   the thumbnail and title together: do you know what you're about to watch?
   Plain YouTube language, not headline-speak, not a clever quote that needs the
   case. The thumbnail words are plain and free per case (a concrete fact, or
   Boyd's line when it tells the whole story alone), short enough to read on a
   phone (A one line of 5 words or fewer, C 6, B labels 6), and the thumbnail
   must work with NO title (Nathan 2026-10-01: *"the thumbnail needs to be
   clickable by anyone don't go off of anchored rules holding you back"*). The
   title tells the story and leads with the person and what happened, never with
   Judge Boyd (her name goes in the tags and description). Approved examples: YOU ARE EXTREMELY HIGH / She Showed
   Up to Court High on Meth; WANTS A NEW LAWYER / Inmate Tries to Fire His Lawyer
   on the Day of His Trial; HE'S NOT A LAWYER / Rich Dad Tries to Teach Judge Boyd
   the Law; STOLE A CAR; LOST ALL 7 KIDS / Mom of 7 Lost All Her Kids, and Now
   She's Pregnant Again. Every word true to the hearing (no "fired" when he only
   tried, no "high" when she only admitted smoking).
3. **Three angles for Test & Compare** (approved 2026-09-29 on the handcuffs
   set: *"fire, i need every future thumbnail to come out like this"*), each its
   own title + words + real frames:
   A = **the moment** - defendant + Boyd, winner style
   (`D:/Boyd Clips/boyd-brand/thumb_style_winner_2026-09-29.jpg`: one line of
   tall condensed heavy type in the lower band; curly quotes when it is Boyd's
   exact line, "PLACE THE HANDCUFFS ON HIM");
   B = **before / after** - how they walked in vs the consequence on camera
   (cuffs, deputy), one short label per panel (WALKED IN FREE / LEFT IN CUFFS);
   C = **the fact** - stark close-up of the defendant, courtroom in
   black-and-white, the concrete shocking fact in a red box (COCAINE AND METH).
   Real frames only; a face or expression is never edited; the defendant is the
   person the Short tracked, never counsel.
4. **Honest gate (R65).** Only show Nathan a title+thumbnail you would click
   yourself. If it is weak, fix it or drop it - no pipeline check overrides this.

Tool: `tools/package_case.py` (case file -> concepts -> frames -> `boyd package
DIR --approve` spends image credits), run by `boyd run` after the render. It is
the ONLY long-form title + thumbnail method: Nathan 2026-09-29, *"kill the older
version your version is it"*. The old locked A/B/C pairs, cover_gen's landscape
A/B/C plan, direct_gen and the local compositor are archived
(`archive/2026-09-29-old-packaging/`); approval and publish refuse a bundle
without a case-file package. The Short's title and cover words still come from
`locked_packaging.produce` (brain-written, click-checked) and its cover image
from cover_gen (`boyd thumbs --approve`). Profanity censored in all text; no
defendant names; no invented expressions or events.

## 6. WHAT GOVERNS WHAT

1. `spec/SPEC.md` — this file.
2. `spec/SAFETY_RULES.md` — safety only; outranks this file on safety.
3. `spec/NATHAN_RULES.md` — his rules with their checkers.
4. `config/pipeline.yaml` — the numbers the code reads.
5. `prompts/*.md` — what the model is asked.
6. `spec/HOUSE_EDIT.md` (the long-form), `spec/CONTENT_SPEC.md`,
   `spec/RECORDS-API.md`, `spec/REVERSE_EDIT.md`,
   `spec/LONGFORM_EDIT.md` (the 2026-09-29 plan behind HOUSE_EDIT) —
   subordinate. Where one disagrees with this file, this file wins.
   `spec/THUMBNAIL_SPEC.md` and `spec/THUMBNAIL_RUBRIC.md` describe the archived
   compositor and bind nothing (THUMBNAIL_SPEC stays in place only because
   `tools/floor_stamp.py` hashes it).

`docs/**` binds nothing. Codex-era documents (`AGENTS.md`, `docs/SOL-*.md`,
`.unlazy/`, `docs/archive/codex-era/`) are history.
`docs/SOL-PRODUCTION-CONTRACT.md` is history too; its loader
(`stage_context.py`) was archived 2026-09-29.

### Standing rules

- Profanity: leave it in the audio, censor every text surface. Mild words
  (ass, damn, hell, piss) stay uncensored — Nathan 2026-09-28: "Leave them".
- Never declare Made for Kids.
- **Publishing needs Nathan's OK.** Rendering locally does not. Standing OK
  (2026-10-01, *"What do u mean just schedule ... don't stop on stuff like this
  tho just always do what's best"*): finished, checked videos are scheduled into
  the daily slots - long-form 8:00 AM, Short 12:00 PM Central - without asking
  per batch. Anything else public (outside those slots, changing a live video,
  deleting a live A/B test) needs his OK in that turn.
- Court footage is public record. Do not invent rights or privacy restrictions;
  if a real one applies, quote it.
- Every published clip's manifest records its source timestamps
  (SAFETY_RULES R7).
- Other judges later: Simpson, Fletcher, Raquel West.
