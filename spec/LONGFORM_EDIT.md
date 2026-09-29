# Long-form editing: the plan (2026-09-29, draft for Nathan)

## Why

Pipeline long-forms (one raw hearing, only black screens and "call them back"
cut) get 50-600 views each in their first weeks; the Shorts from the same
cases get 1-4k. The Soto trial long-forms got 10k-72k. The long-form is the
weak link. (out/outcomes/2026-09-28.md)

## Decisions (Nathan, 2026-09-29)

- Editing means **tighten + structure**: cut paperwork, dead air and off-topic
  chatter; keep the story in order; let the big moments breathe.
- **Three formats**: one hearing, one defendant's saga, themed compilation.
- **Opening: cold open on the best moment, then the sting, then the story.**
- This replaces the SPEC §4 long-form rule *"only cut if the screen goes black
  or she says shes gonna call them back"*. SPEC §4 is updated when phase 1 ships.
- Unchanged: 8-20 min finished length, sting, Zoom logo crop, watermark on the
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
   cuts. Dead air over 2.5 s inside a kept stretch is trimmed.
4. **Cold open**: the Short's hook or the payoff line (5-15 s), then the sting,
   then the story from its start. The existing R49 cold-open code is reused.
5. **Speed**: 1.0x (the 1.15x Short speed is not applied; open question below).

## Phase 1: one hearing, tightened

- Input: a case the pipeline already renders.
- Output: 8-20 min. A hearing that tightens to under 8 min is not padded; it
  becomes a saga or compilation candidate (the handcuffs case is 7 min).
- **Checks (tools/check_longform.py, a pass is required before review):**
  cold open present and from the story; sting follows it; no cut inside a word
  (-30 dB at every join); no silence over 2.5 s; no paperwork stretch over
  20 s (the same paperwork patterns the Short editor refuses); ends on the
  ruling or its aftermath; 8-20 min; -14 LUFS; watermark on the body only.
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

The existing A/B/C title + thumbnail pairs and click check apply, with the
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

Phase 1 (editor + checks + two side-by-side renders) -> Nathan's verdict ->
Phase 2 on Saul Lacuna -> Phase 3.
