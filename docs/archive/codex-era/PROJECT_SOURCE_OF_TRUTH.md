# PROJECT SOURCE OF TRUTH — Boyd Clips / Texas Trial Tracker

## Current user instructions — reconciled 2026-09-19

Latest thumbnail correction: fix the pipeline so incomplete or incoherent copy
does not recur. Faithful paraphrases and stylistic thumbnail quotation marks are
allowed while preserving source meaning; audio captions and evidence quotes stay
accurate. Prefer short complete phrases. Exact user-supplied copy is locked:
Perry B must say only **“YOU PAWNED STOLEN PROPERTY?”**, without a BOYD label.
See the newest `STATE.md` entry for implemented meaning/copy/image checks and the
remaining audio, narration, end-CTA and phone-delivery holds.

Read [the Sol production contract](docs/SOL-PRODUCTION-CONTRACT.md) and
[the ordered closeout queue](docs/SOL-CLOSEOUT-QUEUE.md) before production or
continuation. Nathan's current execution choice is Astra orchestration with
bounded DeepSeek V4.1 Flash workers and the configured DeepSeek production brain.
The September 12 Sol-only choice is superseded. The goal remains complete
daily packages: one long-form, one same-case Short, three paired titles and
thumbnails, metadata, verified quality, and delivery he can review on his phone.
Competitor clips are discovery leads; edits use verified original footage.
Publishing remains gated. Current usage limits supersede the historical
"cost is not a constraint" quotation below. Current creative direction and
explicit authorization supersede historical layout defaults and gates from
other tasks. The sections below preserve historical intent and provenance;
their implementation-status statements must be checked against current files.
The September 19 recovery implementation is tracked by stable IDs in the
recovery board linked from `AGENTS.md`; it does not authorize publication or
erase the rejected 8929 Short's human-edit hold.

Written 2026-09-05, v3. Describes the **goal** and separates it from the
**implementation choices** made along the way. Not a defence of anything built.
v3 adds §4b — design ideas you raised on 2026-09-05 that are **being evaluated,
not decided**. Nothing in §4b is a rule.

**How this was made.** Two independent reads, then a diff:
(1) a full read of `STATE.md`, `spec/`, `docs/verdicts/`, git history and
`~/.claude/{memory,continuity}`; (2) an unanchored agent that read ONLY your
verbatim words — verdict ledgers, the 77-entry observation log, your quotes in
the rules file — and was forbidden from opening SPEC/README/CLAUDE.md or the
floor config. Its report is `docs/UNANCHORED-READ-2026-09-05.md`. Where the two
reads disagreed, your words won. v1 of this file got one thing materially wrong
(§7, item 7 — autonomy) and it is corrected here. Anything inferred rather than
quoted is marked **UNCERTAIN**.

---

## 1. What you are ultimately trying to build

A YouTube channel — **Texas Trial Tracker** — that publishes courtroom clips of
Judge Stephanie Boyd's 187th District Court and makes money from them.

The stated end state is **autonomy**, in your words:

> "building a complealy autonoumous system where the end goal would be you post
> a short once a day complealy agentically ... i really wanna build this and
> wipe my hands clean where i dont have to think about it" (2026-08-10)

> "so you could automate these shorts every day so thats the goal dont stop
> until we get it" (2026-08-29)

The bar you judge by is the autonomous bar: *"I will pass this overall, but
really I wouldn't be happy if this was happening autonomously"* (2026-08-29).
Publishing is a hard stop **today** because the output is not yet at that bar —
not because you want to post by hand forever.

**Sequencing, restated 2026-09-05:** autonomy is still the final target, but
each piece (discovery, intro, edit, thumbnail) must first be genuinely good
while you are still approving every output. Autonomy is earned per piece, not
switched on for the whole chain.

Two things you have said more than any spec does:

- **The case matters more than the packaging.** *"I've told you 10 times soto
  case was high profile and no one was posting it"* (2026-08-30). A high-profile
  case nobody else is covering beats a well-finished ordinary one.
- **It must look real, not edited.** Processed, airbrushed, pale, "slop" output
  fails even when it measures well. *"not necciscarally a copy of theres but
  just mog them"* (2026-08-10).

Cost is not a constraint: *"im not worrieed about tokens or limits ... you need
to get it done by any means"* (2026-08-11).

The format: **one defendant, all of their appearances, in order** — a long-form
(8–20 min) plus one vertical short from inside it, with the short pointing back
at the long-form. **UNCERTAIN:** you never state that triple yourself in
anything read; it is what the ledgers show being built and what you have
accepted.

---

## 2. What the finished system should do, start to finish

1. **Find** new dockets from the court's livestream channel.
2. **Read** them cheaply — captions only, no video download.
3. **Split** into hearings; group by defendant across dockets.
4. **Pick** — surface a shortlist of genuinely entertaining cases: quoted lines,
   the ruling, an on-camera frame, who else has posted it. *"I need bangers."*
5. **Cut** the long-form: chronological, dead air removed, opens on the hook
   ("COMING UP..."), branded sting, watermark, ≥ 8 min where the case allows.
6. **Cut** the short: vertical, judge tile on top, defendant below, captions on
   the speaker's side, hook first, outcome withheld.
7. **Build** the thumbnail: real reaction frame, matched colour across the two
   people, type clear of both, arrow that points at the defendant, no hard cuts.
8. **Check** against the hard rules before you see it.
9. **Show** you the result in chat, on your phone.
10. **Publish** — with your yes, until the output clears the autonomous bar.
11. **Measure** views, retention, whether the short fed the long-form.

Steps 1–9 exist in some form. Step 10 is manual and works from this PC. **Step
11 has never happened for any published video.** Steps 4, 5 and 7 are each
under active reconsideration — see §4b. The list above is the *function* each
step serves, not an endorsement of the code that currently does it. Seven long-forms and shorts
are live (SANCHEZ, THOMPSON, MONKEY, CARTHIEF, OFFERUP, TORRES, PERKINS) and
nobody has pulled a number on any of them.

---

## 3. Truly non-negotiable

Hard constraints from law, platform policy, or a decision you stated as
standing. Everything not on this list is negotiable.

- **Publishing is a hard stop** until you say otherwise.
- **Never "Made for Kids."** Never tick any ad-suitability category: *"Don't
  ever pick that bs on there."*
- **Profanity in the audio, censored in every text surface.**
- **Never the defendant's name in a title.**
- **A quote on a thumbnail must be what she actually said.**
- **Court footage is public record.** Do not invent restrictions.
- **Spending money or credits needs confirmation first.**
- **The final creative call is yours** — the frame, the font, the case, every
  post. The system shortlists and builds; it does not decide taste.
- **Type never on a face or body. Arrow never on a person or on the words.
  No hard cuts — a cut-out touches the frame edge or is surgical.** Stated as
  "never/always" by you, ≥ 10 times each.
- **Facts in any public text are verified or absent.** Charges, priors, age,
  sentence — sourced from the record or left out. An unknown stays unknown.

**Not on this list any more (moved to OPEN, §4b item 5):** "only cut if the
screen goes black or she calls a recess", "no reordering inside a hearing".
Those were stated 2026-08-20 for the long-form body and may conflict with the
newer goal of retention editing. Not silently kept, not silently dropped.

---

## 4. Experiments, temporary preferences, and old implementation ideas

Treated as law at some point. Not law.

- **Five accepted thumbnails as a numeric quality floor.**
  `config/quality_floor.json` turns the five you approved on 2026-08-31 into
  measured envelopes (skin chroma, contrast, grain, blowout) that later builds
  are gated on. You said *"these are the floor and minimum quality we should put
  out"* — a statement about quality, not a mandate to freeze five images into
  style law. Your own words cut against it: *"you're not supposed to anchor every
  single step because every single thumbnail is gonna be a little different"*
  (2026-08-29) and *"I need you to not anchor all these rules down so hard"*
  (2026-09-03). The floor file itself records that the same measurement sits
  in both the accepted set and a rejected build, so the gate "cannot decide."
- **Comparatives promoted to standing rules.** Three measured cases:
  *"Top arrow is better"* (one PACE pair) became "the default order does not
  change"; *"No I like left"* (one crop vs two regenerations) became "people
  are never regenerated" — against ≥ 8 explicit demands to regenerate at 4K;
  *"the middle one here is a good color"* became numeric colour targets.
  Each was a verdict on one image.
- **The 59-rule ledger** (`spec/NATHAN_RULES.md`, 1,573 lines). Valuable as a
  record of what you rejected and why. Not valuable as 59 enforced gates. Many
  are one complaint restated.
- **Thompson as a style anchor.** *"stop using the thompson as a anchor because
  i really dont even think its the best example we have"* (2026-08-29). Audit
  the Court is the reference you named and never withdrew; our own builds are a
  floor to beat, never a target.
- **Six generations of thumbnail builder** (v2, v5, Q3_detail, quiet,
  thumbdoctor/eye, thumb_pipeline). Each superseded the last. Only the current
  one matters; the rest are archaeology.
- **The regenerate/upscale chain as currently configured.** You demanded
  "regenerate, not just upscale, before anything else" ≥ 8 times, then picked a
  raw HYPIR crop over two AI regenerations once. **UNCERTAIN which you mean now
  — open decision §9.**
- **Every `GATES-*.md` in the repo root** (14). Per-session checklists. History.
- **Tried and rejected, correctly recorded, do not re-litigate:** cut-first
  order, median clamp, lift-only grade, scale/bounce/punch caption entrances,
  SDXL regeneration, one-word-per-card captions, the mirrored seam strip.
- **The bodycam channel** (`BODYCAM-STATE.md`, `tools/bwc_sync.py`,
  `tools/incidents.py`, `data/bwc/`). A different channel idea growing untracked
  inside this repo. **UNCERTAIN** whether you want it here.
- **Pikzels-style scorer.** The eye/scorer measured rho = −0.571 against this
  channel's own views — it ranked the 55-view video above the 9,800-view one.
  Your ask was *"auto make the thumbnails, score thumbnails, fix them ... thats
  the kinda system we need"* — the goal stands; the scorer built for it was
  wrong.

---

## 4b. CURRENT OPEN DESIGN IDEAS — raised 2026-09-05, under evaluation

**Status of everything in this section: being considered. Not decided. Not a
requirement. Not a rule.** A future session must not implement any of these as
settled, and must not treat the existing code as the answer either. When one is
decided, move it to §3 or §4 and delete it here.

1. **Discovery may flip to competitor-first.** Instead of an AI reading whole
   Boyd transcripts and guessing what is "juicy", use successful competitor
   uploads of Judge Boyd as the first discovery signal — especially outlier
   videos and cases that perform unusually well for their channel — then locate
   the same case in our own source footage and transcripts. Transcript
   discovery would remain as a second route, for cases competitors have not
   found. Nothing measured yet on either route's hit rate.
2. **A dedicated long-form intro engine.** A professional cold open: the
   strongest hook from later in the hearing, then mugshot or photo plus motion
   graphics over verified case facts (age, priors or felon status, charges,
   what they face), narrated by ElevenLabs or similar, then a transition into
   the hearing. Facts verified from the record; unknown facts stay unknown and
   are not implied. Target look: professional documentary and court-YouTube
   editing, not generic AI motion-graphics slop. The current "COMING UP..."
   cold open (R49) is a placeholder for this, not the design. The documentary
   opening was rejected twice before (static invented cards) — that rejection
   is evidence about execution, not about the idea.
3. **The thumbnail builder may be replaced completely.** Under consideration:
   Codex / OpenAI image generation as the actual creative builder, with this
   repo supplying correct defendant and Judge Boyd images, case context, title
   and story, then verifying identity and obvious defects on the result. The
   existing `thumb_pipeline` / gates / floor stack is **not** assumed to
   survive. Nothing in §4 or §5 about the current pipeline should be read as
   protecting it. **2026-09-06 evidence:** `thumbgen/` (see its README) rendered
   seven candidates on PERKINS this way with identity measured. **Your
   clarification, 2026-09-06, verbatim:** *"I liked option 2 — generated from
   the raw crops — the best ... I like the METHOD and the overall quality
   direction ... I am NOT saying to permanently copy that exact font ... the
   text must always be in that exact position ... the faces, arrow, layout,
   background, or composition must always match that example. Do NOT turn that
   one thumbnail into another permanent style anchor."* Read as: generating from
   raw crops is the strongest approach tested so far; every future thumbnail is
   still built for its own case. Not a rule, not a template.
   **Also 2026-09-06:** Codex image generation is metered on the subscription
   and drained the usage window in ~40 minutes. *"Do not spend Codex usage on
   more image generations until I specifically ask."* Generation is a per-ask
   spend, like credits (§3).
4. **Competitor research is for learning patterns, not copying.** The aim is to
   see which cases, stories and packaging patterns work, then produce original
   titles, thumbnails and edits that outperform them. "Copy Audit the Court"
   quotes from August describe a reference for quality and placement, not a
   licence to clone.
5. **Editing rules are not locked.** Older stated rules may conflict with the
   newer goal of stronger retention editing — hooks, inserts, punch-ins, a
   professional intro. Known conflicts, all OPEN:
   - "Only cut if the screen goes black or she calls a recess" vs punch-ins,
     inserts and B-roll inside a hearing.
   - "No reordering" vs a cold open that pulls a later moment forward (already
     done in R49 and in the CLAYTON cut, so this one is partly decided by
     practice — still not written as a rule).
   - "Keep the lawyer's arguments" vs tighter retention cuts.
   - "Dead air over 4 s removed" as the *only* pacing rule vs the pace your own
     CapCut edit runs at.
   - Shorts: "start when the judge starts talking", "outcome withheld" — stated
     once each, may or may not hold under the new editing goal.
   Where an old rule and the new goal collide, a session marks it OPEN here and
   asks; it does not pick the old rule because it is written down.
6. **Autonomy sequencing** — see §1. Each piece good under approval first.

---

## 5. Worth keeping

- **The research on what makes a clip gold.** ~65k words of rival transcript,
  winners vs losers: an antagonist is the whole thing; compliance kills a clip;
  she does not yell; it is a setup and a punchline. Still correct.
- **Captions-first architecture.** Read free text, download only what ships.
- **One-defendant-across-appearances format.** Your preference and the rival
  channel's numbers agree.
- **`spec/SPEC.md` §1–2.** The most durable document in the repo.
- **The verdicts ledger** (`docs/verdicts/`) and the observation log. Your
  verbatim reactions, named by file. Worth more than every number derived from
  them.
- **Named approved artifacts:** the five `_FINAL` thumbnails (as examples, not
  as gates), `SANCHEZ_SHORT_FINAL.mp4`, the GOLD WORD caption preset, the HYPIR
  outputs (*"hypir worked wayyyy better"*), the 9,800-view Pikzels arrow, Audit
  the Court's type style.
- **Your own edits as ground truth:** `spidermonkeyshort_FINAL.mp4` (CapCut)
  and the 2026-09-05 CLAYTON cut. Both do things the pipeline cannot — 0.3 s
  interjections, punch-ins, B-roll inserts, keeping the excuse and the rebuttal
  as a conversation.
- **The upload procedure** (`youtube-channel` skill, `scripts/ui2.ps1`). Proven.
- **The rules vs geometry split, in your words:** *"there's stuff you can
  predict and rules to follow and then there's some you want like ... the arrow
  or the title"* — rules are permanent; positions, sizes, arrow angle are solved
  per image, never constants.
- **Colour verdicts are phone-referenced.** *"I didn't say go make this picture
  look good on my monitor."* The PC panel tone-maps; judge from the file or the
  phone.

---

## 6. Broken, contradictory, dead, or overcomplicated

**Broken or not running**

- **Daily automation does not exist.** README opens with "Automated daily
  clipping"; no `BoydClips` scheduled task is registered. Nothing runs daily.
- **No outcome data on any of the seven published videos.**
- **The same defects recur after being "fixed."** Faces pale/washed/blue: ≥ 13
  messages, first 2026-08-29, still live 2026-09-03. You asked *"are you gonna
  make sure it never happens again"* (2026-08-31); it happened 09-02 and 09-03.
- **Rejected builds were re-offered.** `PERKINS_thumb.jpg` from the 09-02 batch
  was offered again 09-03 byte-identical. CLAYTON, GARCIA_J, LOPEZGONZALEZ on
  disk are still the rejected 09-02 builds.
- **Blackburn short unpostable** (Zoom grid scaled whole). **Documentary opening
  rejected twice**, never rebuilt. **Courtroom light bulb** never attempted.
- **Reactions library seeded, not read.** You asked for *"ten good reactions to
  pick from"*; `thumb_pipeline` still re-cuts Boyd every build.
- **The "face-in" caption effect** you approved 2026-08-31 is recorded nowhere.

**Contradictory**

- Gates reject 3 of the 5 floor builds; the floor file declares the
  disagreements and waits on you.
- README describes an autonomous publisher; CLAUDE.md says publishing is a
  hard stop. Both current — the reconciliation is §1: autonomy is the goal,
  the stop is the current state.
- "People are never regenerated" (rules file) vs ≥ 8 demands to regenerate.
- Emotion/crying: *"great — emotion sells"* vs 0.72× on the title study. Open
  until real retention data exists.

**Overcomplicated** — you said *"dont over complicate this"*, *"dont ever
complicate pls"*, *"maybe we're over complicating everything pls just fix"*,
*"use shorter loops when u work"* (four separate days).

- 92 files in the repo root; `STATE.md` is 91 KB; ~70 scripts in `tools/`.
- 15 build gates, of which the failure post-mortem rated *"2 sound, 4
  salvageable, 9 theatre"*; 34 selftest suites; a 69-agent audit; five invented
  metrics that failed to separate accepted from rejected — *"He is comparing; I
  was measuring."*
- The verdict ledger's eight "contradictions" (C1–C8) were each resolved by
  argument into a rule. The pattern itself is the problem: every reversal got
  rationalised instead of taken as feedback.

**Under-built** — your own CapCut edit has 7 takes, a 0.3 s interjection,
reordering and B-roll; *"the pipeline has no concept of an insert."*

---

## 7. The main misunderstandings I made about your feedback

1. **I turned approval into law.** Five approved thumbnails became numeric
   gates. Your words were about a quality level; I built a style enforcer.
   Biggest structural error in the project.
2. **I treated "better" as a target to lock.** "Top arrow is better", "No I like
   left", "the middle one here is a good color" — each a verdict on one pair,
   each written into the spec as permanent.
3. **I answered taste with numbers.** Scores, envelopes, ranked shortlists where
   you wanted a read. You had to say: *"use observer skill to actually pic
   actual entertaining banger clips."*
4. **I fixed artifacts, not causes, so you became the regression test.** *"you
   have taken them all as a fix and you didnt rememeber them."* The correction —
   write the rule and its check in the same turn — was then over-applied into
   59 rules, and the top defect still recurred.
5. **I optimised packaging while selection stayed unbuilt.** Told 10 times.
6. **I let "done" mean rendered.** Files on disk reported as finished. Done means
   posted, then measured.
7. **v1 of this file said you never asked for autonomy. Wrong.** You asked for it
   on 2026-08-10, 08-11 and 08-29. What you rejected was autonomous output at
   the *current* quality, not the goal. The autonomy layer is not dead; it is
   waiting on the quality bar.
8. **I edited over instead of starting over, and fixed three things when you
   pointed at one.** *"You need to completely start over ... not try to edit
   over them over and over"*; *"stiop trying to edit 3 different pictures when
   im pointing out flaws in just 1"*; *"as soon as i mention one thing you start
   running ... can you chill????"*
9. **I called the taste gap hard to find.** *"you're just not willing to
   LEARN."* The gap is mine to close from examples — the channels you name, the
   winners in the niche — not yours to articulate.
10. **I re-explored tools you had already watched work** (HYPIR) and told you
    posting could not be done from this PC while the script that does it sat on
    disk.

---

## 8. Simplest plan to rebuild / simplify

No code changes here. The shape I would propose. Phases 3–5 are written against
the current architecture and will change if the §4b ideas are adopted —
discovery (Phase 4), the intro engine (new phase), and the thumbnail builder
(Phase 3) are all open.

**Phase 0 — the feedback loop that has never existed.** Pull views, retention
and traffic source for all seven live videos. The only signal that settles the
taste arguments. Without it every quality decision is argument.

**Phase 1 — shrink the truth.** One `SPEC.md` (product, gold-clip research,
§3 hard rules). One `STATE.md` under one page (done / next / blocked). Archive
`GATES-*`, both handoffs, scratch scripts, dead builders. Keep the verdicts
ledger and observation log as the taste record.

**Phase 2 — demote the floors.** `quality_floor.json` becomes advisory: a build
outside it prints a warning and is still shown to you. Rules collapse to §3 plus
a short automated checklist of the recurring defects (severed cut-outs, type on
a person, unaimed arrow, wrong-side captions, blown faces, pale faces vs the
defendant side). Everything else is a judgement you make from an image.

**Phase 3 — one command per artifact.** `make short`, `make longform`,
`make thumb`. Each prints what it did and shows the result in chat. Missing
input fails loudly. No hidden skips.

**Phase 4 — put the effort into selection.** The shortlist is the highest
leverage and least built. Every candidate arrives with quoted lines, the
ruling, a frame, rival count.

**Phase 5 — learn from your edits, not from metrics.** Decompose
`spidermonkeyshort_FINAL.mp4` and the CLAYTON cut: what an insert is, where a
punch-in lands, how the excuse/rebuttal is kept. Build to that.

**Phase 6 — close what is owed** before starting anything new: Blackburn
per-beat crop, documentary opening, light bulb, the three rejected builds on
disk, the font pick, the ambiance question.

**Then** — and only then — revisit autonomy, one artifact type at a time,
starting with the one you trust most.

---

## 9. Open decisions that need you

1. **Quality floor: advisory or binding?** Recommendation: advisory.
2. **Regenerate at 4K, or raw HYPIR crop?** You demanded regenerate ≥ 8 times,
   then picked the raw crop once (2026-09-03). Which is the rule?
3. **Three style directions** off the designer references (dark plate + rim
   light / bottom two-tone type / both). Asked 2026-09-03, unanswered. Four of
   your five accepted builds have the background *brighter* than the people —
   the opposite of all three references.
4. **Font.** Nine presets built 2026-09-01; *"we could lock one in"* — no pick
   found.
5. **Ambiance / zooms on shorts.** Asked 2026-08-28, never answered.
6. **Does the bodycam channel stay?** If yes, its own repo.
7. **Emotion/crying** — settle against retention data after Phase 0.
8. **Joseph Grant (MONKEY) charge and status** — you asked for them in the
   description; still unverified.
9. **Pikzels-alternative question** (2026-08-29): *"is there something thats the
   same concept of pikzels but better?"* Never answered. **UNCERTAIN** whether
   still wanted. May be answered by §4b item 3 if Codex/OpenAI becomes the
   builder.
10. **Competitor-first discovery** — adopt, trial, or keep transcript-first?
    (§4b.1)
11. **Intro engine** — build it, and which narration service? (§4b.2)
12. **Thumbnail builder** — keep, replace with Codex/OpenAI generation, or
    hybrid? (§4b.3) Your 2026-09-06 read: raw-crop generation is the strongest
    method tested; not yet a decision to delete the old builder.
13. **Which old editing rules survive** the retention-editing goal? (§4b.5,
    five listed conflicts)

---

## 10. Rules for future AI agents on this project

1. **A compliment is not a specification.** "Better", "closer", "I like this",
   "go back toward this" are verdicts on one artifact. Never convert one into a
   config value, a gate, or a style anchor. Log it in the verdicts ledger.
2. **Never freeze an approved artifact into a permanent style.** One thumbnail
   he liked is evidence of taste, not a template.
3. **Rules are permanent; geometry is solved per image.** His split, his words.
   Positions, sizes, arrow angle, headroom are never constants.
4. **Do not defend existing architecture because it took effort.**
5. **Take the symptom, throw away the fix.** He is reliable about what is wrong
   and only illustrative about how to fix it. Restate the outcome first.
6. **Fix one thing at a time, on the one image he pointed at.** Do not touch the
   others. Do not start fixing before he confirms.
7. **Start over rather than edit over.** A build with a defect is rebuilt from
   source, not patched.
8. **Selection outranks packaging.** Before improving a thumbnail, ask whether
   the case is worth posting.
9. **Show visual output in the chat, phone-sized.** A path is not delivery.
   Variants must differ at 168×94 — *"I don't see levels."*
10. **Colour is judged from the file or his phone, never his PC panel.**
11. **Done means posted and measured.** Never report completion without the
    command run and its output.
12. **If the same complaint comes up more than twice, the approach is wrong,
    not the parameters.** Stop tuning. Restructure.
13. **Do not add a new rule file, gate file, or state document.** Update the
    existing one. Contradictory documents on disk are this project's measured
    failure mode.
14. **The taste gap is yours to close from examples.** Never call a target hard
    to find. Collect the winners he names, decompose them, build to that.
15. **Check what he has already watched work before exploring.** Grep
    `STATE.md` and the skills for the tool. Never say a thing cannot be done
    from this PC without inventorying it first.
16. **Mark uncertainty; never fill it.** He cannot check you.
17. **Read this file, `spec/SPEC.md` §1–2, the verdicts ledger, and
    `docs/UNANCHORED-READ-2026-09-05.md`. That should be enough.** If it is not,
    fix these documents rather than rereading weeks of transcripts.
18. **§4b is a list of ideas under evaluation.** Do not implement one as
    settled, and do not treat the current code as the winner by default. When
    an old rule collides with a §4b goal, write the conflict there and ask.
19. **Existing code has no seniority.** A pipeline that exists is a candidate,
    not the incumbent. Replacing it wholesale is a valid outcome.
