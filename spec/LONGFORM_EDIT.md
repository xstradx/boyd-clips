> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

# Long-form editing: the plan (2026-09-29, draft for Nathan)

**Status 2026-10-04:** phase 1 (one hearing) is built as the house pipeline; its format is
`spec/HOUSE_EDIT.md`, which wins where the two differ.

**Status 2026-10-18: history.** On 2026-10-14 Nathan chose a stripped-back long-form (SPEC section 4,
`tools/clean_cut.py`): story decides length with no eight-minute floor, and no evidence desk, papers or
banners. The 8-20 minute length and the case-file intro below are superseded. **[SUPERSEDED 2026-11-02 by docs/WHAT_WORKS.md: long-forms 5-8 min, cap 8:30]**

## Why

Pipeline long-forms (one raw hearing, only black screens and "call them back"
cut) get 50-600 views each in their first weeks; the Shorts from the same
cases get 1-4k. The Soto trial long-forms got 10k-72k. The long-form is the
weak link. (out/outcomes/2026-09-28.md)

## Decisions (Nathan, 2026-09-29)

- ~~Editing means tighten + structure~~ **Revised 2026-09-29 on body sample v2:** *"you too out too
  much actually irs supposed to be real court still"*. Inside the story the hearing plays straight
  through, pauses included; nothing inside a kept stretch is trimmed or frozen. What may still go is
  whole off-story stretches (paperwork, scheduling, other cases) before and after it.
- **Three formats**: one hearing, one defendant's saga, themed compilation.
- **Opening: cold open on the best moment, then the sting, then the story.**
- This replaces the SPEC §4 long-form rule *"only cut if the screen goes black
  or she says shes gonna call them back"*. SPEC §4 is updated when phase 1 ships.
- Unchanged: 8-20 min finished length, sting, Zoom logo crop, watermark on the **[SUPERSEDED 2026-11-02 by docs/WHAT_WORKS.md: long-forms 5-8 min, cap 8:30]**
  body only, profanity in audio and censored in text, no reordering except the
  one cold open.

## The shared editor (built once, used by all three formats)

Reuse what the Short route already proved, not a second editor:

1. **Lines + speakers**: the Short's alignment, speaker attribution (with the
   voice+lips locks), mumble filter and quiet-voice levelling.
2. **Brain edit, long-form prompt**: given the numbered lines of the hearing,
   the brain plans the story first (setup -> confrontation -> excuses -> ruling
   -> aftermath, only the beats the story has), then keeps lines. Cut: reading
   of conditions/waivers/oath, scheduling, Boyd's asides to the clerk, lawyer
   crosstalk, repeats, dead stretches. Keep: every line of the confrontation
   and the ruling, and the natural pauses inside them (a long-form can breathe;
   a Short cannot).
3. **Cut craft**: the Short's measured join pads and audio fades; hard picture
   cuts. Pauses inside a kept stretch stay (real court, see Decisions).
4. **Cold open**: the Short's hook or the payoff line (5-15 s), then the sting,
   then the story from its start. The existing R49 cold-open code is reused.
5. **Speed**: 1.0x (the 1.15x Short speed is not applied; open question below).

## The case file intro (Nathan, 2026-09-29: the main idea)

*"a motion intro where the defendants mug shot comes up and we explain their
charges and show if they have any priors, what theyre facing, and a summery"*

Order: cold open -> sting -> **case file** (~10-15 s) -> the story.

The case file is an animated card (Remotion, like the sting):
mugshot, name, the charge(s) in plain words, priors, what they're facing, a
one-line summary of what happens.

### Case file: decided (Nathan, 2026-09-29, from mockups T1-T4 and A-D)

- Look: **T1 frosted glass** - translucent panel over the hearing footage, which
  keeps playing behind as B-roll (*"translucent so the court footage could be in
  the background like b roll"*). Brand colours from the sting.
- B-roll: the courtroom camera, the defendant standing at the podium.
- Transition in: **camera-shutter sound + flash**; the **mugshot pops first**,
  then each line **types out as the narrator says it** (*"it could start typing
  out the info as youre saying it"*).
- Explained by an **AI voiceover**: ElevenLabs v4 (Nathan: *"lets use the voice anyways"*). The web app
  renders library voices on eleven_v4_exp; the API on the free plan only allows the built-in voices.
  Voice not picked yet (rounds: v4 library voices with tags; natural round Rowan/Asher/Roger/Chris).
  Script style: conversational, few or no delivery tags (*"super natural ... i dont want people
  thinking its an ai"*).
- **Police light bar behind the glass** (Nathan picked "light bar - quad flash, a bit softer"):
  10 heads along the bottom edge, quad-flash red left / blue right, soft bloom, dimmed to 25%
  behind the panel (scratchpad lights3.py, K_HEAD 0.75, K_BLOOM 0.30, K_POP 0.15).
- Lines: charge + offense level, priors, what he's facing, why he's in court
  today + one-line summary. About **12 s**.
- Mugshots: Nathan has a source; wired last (*"ik how to get the mug shots we
  could do that last"*). The county portal's HasMugshot flags were False on
  every booking tried, 2005-2026.

Where each fact comes from (every fact on screen must have a source record):

| Shows | Source | Status |
|---|---|---|
| Charges, offense level | Bexar court portal case detail (`records.case_detail`) | wired, needs the case found |
| Priors | same person's other cases / bookings: jail search + court portal, matched on SO number AND date of birth, never name alone | search wired; matching rule to build |
| What they're facing | Texas punishment range for the offense level (Penal Code 12.21-12.35, e.g. state jail felony 180 days-2 years, third degree 2-10 years), plus what the State asked for if said in court | table to build |
| Summary | the brain, from the transcript; checked against it | to build |
| Mugshot | NOT FOUND YET: the jail search returns no photo field. The jailing detail page may carry one - unverified | must verify first |

Accuracy rules (these are real people, and a wrong prior on screen is
defamation-grade wrong):
- A prior is shown only when the record's SO number or date of birth matches
  this case's defendant. A name match alone is never shown.
- Arrests are labelled as arrests; only a disposition says "convicted".
- Charges read "charged with" unless the hearing shows a conviction or plea.
- No fact without a source record; a card with a missing fact drops that line
  rather than guessing. The source of every line is written to the review
  folder.
- Profanity censored, as everywhere.

## Legal-term pop-ups

When Boyd or a lawyer says a technical term, a small card explains it in
plain words, timed to the word (the Short's word alignment gives the time):
"motion to revoke" -> "the State is asking to end his probation and send him
to jail"; "deferred adjudication" -> "probation where a clean finish means no
conviction"; "state jail felony", "MTR", "adjudicate", "time served",
"concurrent" ...

- A fixed glossary written once and reviewed by Nathan, not definitions the
  brain invents per video (they must be right every time).
- One pop-up per term per video (the first time it is said), bottom-left,
  3-4 s, never over a face or a caption.
- Check: every pop-up's term is actually said within 0.5 s of it (aligned
  words), and no term appears twice.

## House style (Nathan, 2026-09-29): "thats really how i want my videos edited in that style"

After four designed directions missed (*"idk im not feeling them"*), Nathan chose from real
crime-channel frames (research/style_refs/crime_channel_refs_2026-09-29.jpg: Code Blue Cam,
Dr Insanity, Court Cam, JCS, Law&Crime) and liked all of them. The videos are edited in that
language - small, quick, documentary moves layered on the real footage, not one big graphic card:
- name + age tag beside the person (**no arrow**: *"the arrow was kinda retarded"*, 2026-09-29)
- red date / time cards
- the court or police record on screen with the key line highlighted
- red boxes, corner brackets and circles on who matters
- REC / CCTV viewfinder framing and a location lower third
- an evidence desk (mugshot, charge sheet, booking record as photos and papers) with a camera push
- freeze-frame with a shutter on the key moment
**Approved prototype (2026-09-29):** research/longform_style/crimestyle_prototype.py (render:
casefile_crimestyle.mp4, sample data). Nathan: *"this is insanly fire theres a few things that could be
better but yes u finally understand"*. Beats, timed to the voiceover: REC viewfinder + court lower third +
red date card -> court record with the key line highlighted -> freeze + shutter + red brackets + name/age tag
-> evidence desk push with the charge highlighted -> pan to priors, red circle -> big red
"UP TO N YEARS" card -> live footage, red box + tags. Police lights left out (not in the references).
The case-file intro is built from these moves, each timed to a line of the voiceover; the same
moves are available inside the tightened hearing (e.g. brackets on the defendant when caught out).

## Body edit (Nathan, 2026-09-29, samples v1-v3 in research/longform_style/)

- **Style 2**: full screen on whoever is talking, reaction cutaways on the big lines; no shot under
  1.5 s, reactions under 1.2 s dropped, slow push-in on every shot, natural colour (2026-09-30: no tint, vignette or grain).
- **No chapter cards** (*"i dont like how its the report and then the other one at the end"*).
- **TTT colours** (*"use the ttt colors"*): ground #15181D, ink #F2EEE3, accent #D42B2B, muted #A8A49C,
  TTT Headline for headings, Archivo for body text. The highlighter on the paper page stays yellow.
- **Report page: split, key lines only** - the footage steps aside into a framed window and the page
  comes in from the left only while Boyd reads the worst lines; the highlight follows her voice word
  by word.
- **Sounds: the v2 set** (Nathan picked "v2 sounds, TTT colors" after hearing set D in v3): typing
  clicks under typed text, whoosh on pop-ups and page out, paper on page in, boom on the years banner.
  2026-09-30: *"a little loud ... could be more refined"* - all effects lowered and softened.
- **Edit length:** the hearing plays in order; silences over 1 s are trimmed to 0.3 s each side (v4,
  "v2 cut, a bit longer"). A stretch that only repeats (the same conditions read again for a second case) or is
  pure paperwork may be left out (plan key "cuts", spec/HOUSE_EDIT.md). No freeze: the handcuffs moment stays live footage.
- **Placement** (*"make sure you master the placements of everything because the wrong placement is
  what makes it retarded"*): faces tracked on every shot (YuNet); each overlay is placed once for its
  whole life by a solver; hard rules - never on a head (with margin), never on the subtitle band or
  another overlay, never within 64 px of the frame edge; tags sit low beside the person; a frame-by-
  frame QC re-checks what was drawn and the render is not shown with any issue.

## Phase 1: one hearing

- Input: a case the pipeline already renders.
- Output: 8-20 min. A hearing that tightens to under 8 min is not padded; it **[SUPERSEDED 2026-11-02 by docs/WHAT_WORKS.md: long-forms 5-8 min, cap 8:30]**
  becomes a saga or compilation candidate (the handcuffs case is 7 min).
- **Checks (tools/check_longform.py, a pass is required before review):**
  cold open present and from the story; sting follows it; no cut inside a word
  (-30 dB at every join); no silence over 2.5 s; no paperwork stretch over
  20 s (the same paperwork patterns the Short editor refuses); ends on the
  ruling or its aftermath; 8-20 min; -14 LUFS; watermark on the body only. **[SUPERSEDED 2026-11-02 by docs/WHAT_WORKS.md: long-forms 5-8 min, cap 8:30]**
  Negative controls: the old raw long-form must FAIL the paperwork and dead-air
  checks.
- First targets: crowbar (2ke8yWbgfnk:5258) and one probation revocation,
  side by side with their old raw long-forms for Nathan.

## Phase 2: one defendant's saga

- Find every appearance: transcript search on the court's spoken name (all
  caption spellings), confirmed by date order and the jail SO number where the
  county has it. Saul Lacuna, first: 2021-03-31, 05-05/06, 07-22, 10-05,
  2022-11-16, 2023-08-14 (handcuffed).
- Each appearance is tightened by the shared editor to its key exchange.
- A plain date card between appearances ("MAY 2021 - THE PLEA").
- Cold open on the final consequence; chronological after the sting.
- Checks: phase 1 checks per segment, plus every card's date matches its
  stream's docket date.

## Phase 3: themed compilation

- Pick 5-8 bangers of one theme from the bank (the finder's labels:
  caught_lie, argues_back, consequence_on_camera), none already posted as a
  long-form.
- Each is one tightened exchange with a short title card; ordered to escalate;
  cold open on the strongest.
- Checks: phase 1 checks per segment; no case repeated; theme label shared.

## Packaging

The case-file package applies (`tools/package_case.py`, three angles; the old
A/B/C pairs were retired 2026-09-29), with the
channel's own results as evidence: the quote + concrete sentence titles
("Sentences Him to 4 Years", 3.7k views/day) beat vague ones. The Short is
linked to its long-form (Related video) when both exist.

## How we know it worked

Views per day against the old long-forms, and audience retention. Retention
needs the YouTube Analytics API, which has no credentials on this PC yet
(youtube-channel skill §2: a one-time Google Cloud OAuth client, then one
consent click from Nathan). Without it we are judging by views alone.

## Open questions for Nathan

1. Speed-up on long-forms: 1.0x (recommended) or 1.15x like the Shorts?
2. Cold open: a "COMING UP" card over it, or just the clip?
3. Date/title cards in sagas and compilations: plain text on black
   (recommended) or over the picture?

## Order of work

0. Verify the mugshot source (the rest of the case file does not depend on it).
1. Phase 1: tightened editor + checks + case file + term pop-ups, two
   side-by-side renders -> Nathan's verdict.
2. Phase 2 on Saul Lacuna. 3. Phase 3.
