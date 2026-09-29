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
    LONG-FORM   the hearing it came from, 8-20 min

The whole job, in his words:

> "find banger judge boyd clip ... then we clip them ourselves so we have the
> highest quality and bit rate, then we crop it, always crop out the zoom logo
> in the bottom, so crop, cut, make the short, make the thumbnail and thats it
> its so so so simple"

No stacked workers, skills or scorers in the default path. Publishing always
needs Nathan's OK in that turn.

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
4. **Nathan sees picks as quoted lines** before anything is cut. Auto-captions
   are checked against the audio before a cut.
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
- **The brain cuts by example**, not from a rule list: it gets the 3 most
  similar winning rival Shorts as KEPT/CUT source text
  (`edit_examples.py`, research/rival_shorts/examples) and cuts ours the same
  way. Cut craft (pads, fades) is measured: spec/REVERSE_EDIT.md.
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
- Branded sting fades in (`output.longform.intro_enabled`, `intro_fade_in_s`),
  then start at "court is calling".
- Crop the Zoom logo. High bitrate. Chronological, never reordered.
- Pauses stay: *"only cut if the screen goes black or she says shes gonna call
  them back in a couple min"*.
- Watermark on the body only, never on the sting.

---

## 5. PACKAGING

### Titles

Brain-written from the transcript (*"titles are retarded"* about the old
templates; *"with a good title not some bs title"*). Boomers respond to *"a big
sentance in the title and thumbnail"*. Third person, Judge Boyd + a strong verb
+ who the person is in the story + what happened. No defendant names, no puns.
Code: `locked_packaging.TITLE_PROMPT` and `check_titles()`.

### Thumbnails — A/B/C matched pairs, one upload, Test & Compare

- **A Audit:** ≤5 words, 1-2 yellow, red arrow on the defendant. **The only
  thumbnail with an arrow** (Nathan 2026-09-28: "A only").
- **B Sentence:** the outcome huge, e.g. FOUR YEARS. Default to publish.
- **C Roast:** a 2-3 word banner.

Decided 2026-09-28: text top or bottom — *"depends"*: the band that is open
and keeps every letter off both faces (bottom when both are open;
`packaging.thumbnail.generate.text_band: auto`). Short cover words —
*"depends"*: the brain picks per case between the consequence ("8 MONTHS")
and Boyd's cutting line when it stands on its own ("REPORTING IS SO EASY"),
from what the Short shows (`cover_text`).

Every thumbnail word reads like something a person says: no comma-joined
headline, no quote that needs the case. Nathan 2026-09-29 on "BROKE INTO
CHURCH, JAILED" / "CROWBARRED CHURCH, LOCKED UP": *"those thumbnails you just
showed me are slop"* (`locked_packaging.TITLE_PROMPT`, refused in
`check_titles`).

Rules: text never on faces; defendant left, Boyd right, heads level; arrow
last, never over a face; natural colour (no pale or blue Boyd, no harsh white on
faces); clean cutouts, no hard crops that cut off arms. Faces by expression: Boyd
mid-sentence, brows down, facing the camera (never a pressed-lip stare); the
defendant's look fits the titles (R62).

Every cover he loved was **image-model generation from real hearing frames plus
style references** — recipe
`out/review/2026-09-21_Moore-final-package/evidence/thumbnail-prompts.md`,
approved cover `assets/reference/short_cover_moore.png`. The local compositor
that replaced it was rejected 2026-09-24: *"you ruined those short thumbnails"*.
Generation spends credits — his approval first. `spec/NATHAN_RULES.md` holds
every thumbnail rule with its checker.

---

## 6. WHAT GOVERNS WHAT

1. `spec/SPEC.md` — this file.
2. `spec/SAFETY_RULES.md` — safety only; outranks this file on safety.
3. `spec/NATHAN_RULES.md` — his rules with their checkers.
4. `config/pipeline.yaml` — the numbers the code reads.
5. `prompts/*.md` — what the model is asked.
6. `spec/CONTENT_SPEC.md`, `spec/PACKAGING.md`, `spec/RECORDS-API.md` —
   subordinate. Where one disagrees with this file, this file wins.

`docs/**` binds nothing. Codex-era documents (`AGENTS.md`, `docs/SOL-*.md`,
`.unlazy/`, `docs/archive/codex-era/`) are history.
`docs/SOL-PRODUCTION-CONTRACT.md` stays in place only because
`src/boydclips/stage_context.py` loads its §4/§5 into prompts at runtime.

### Standing rules

- Profanity: leave it in the audio, censor every text surface. Mild words
  (ass, damn, hell, piss) stay uncensored — Nathan 2026-09-28: "Leave them".
- Never declare Made for Kids.
- **Publishing is a hard stop** and needs Nathan's confirmation in that turn.
  Rendering locally does not.
- Court footage is public record. Do not invent rights or privacy restrictions;
  if a real one applies, quote it.
- Every published clip's manifest records its source timestamps
  (SAFETY_RULES R7).
- Other judges later: Simpson, Fletcher, Raquel West.
