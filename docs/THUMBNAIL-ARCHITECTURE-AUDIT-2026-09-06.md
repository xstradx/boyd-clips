# Thumbnail architecture audit (2026-09-06)

Nathan's brief: Image 1 (our pipeline's Flores build) versus Image 2 (GPT-5.6
Sol, same assets). Image 2 is the bar. Audit the whole chain from raw case
assets to final QC, say whether to improve, replace or rebuild, and design the
system that reaches Image 2's level for arbitrary cases every day. No code
changed and no thumbnail generated in this pass.

Status note: Flores is already live (long-form `-6cZsTtZQxc` as an instant
Premiere, short `IUeMUrAz__c`), with Image 2 as the long-form thumbnail. This
audit is about the system, not about re-doing Flores.

## 0. Recommendation

**C. Rebuild the thumbnail maker around a new architecture** — an art-director
loop (story → concept → composition → render → critique) — while keeping the
current asset factory and the measured gates as services underneath it.

Why not A (improve the compositor): the compositor's decisions are fixed
before it sees the case. Title band top, defendant left / Boyd right at
locked centres, kicker band bottom, face height solved to fit *between*
them, one arrow last. Every tuning pass since 2026-08-29 has been a fight
inside that box (the verdict ledger has 87 negatives on it). Image 2 breaks
four of those fixed decisions at once (heads at the top edge, quote in the
middle, prop in the lower centre, no kicker). No parameter of the current
`thumb.py` reaches it.

Why not B alone (replace major portions): the parts worth keeping are not
"portions of the compositor", they are the stages *around* it — frame
picking by expression, alpha matting, HYPIR restore, identity-locked
regeneration, plate harvest, the reactions library, and the measured
refusal gates. Those survive as-is. What goes is the thing in the middle
that decides the picture.

## 1. Why Image 2 works — measured, then judged

Measured on the two files (YuNet faces, LAB, luma, ink masks):

| | Image 1 (pipeline) | Image 2 (Sol) |
|---|---|---|
| defendant face | 47 % of frame height, centre x 0.23, y 0.39–0.85 | 45 %, centre x 0.14, y 0.16–0.61 |
| Judge Boyd face | 45 %, centre x 0.77, y 0.34–0.80 | 43 %, centre x 0.84, y 0.15–0.58 |
| gap between faces | 0.33 of width | 0.50 of width |
| heads level (top delta) | 0.04 | 0.01 |
| defendant face L* / chroma | 104 / 18 | 126 / 28 |
| Boyd face L* / chroma | 109 / 16 | 107 / 18 |
| frame luma sd (contrast) | 67 | 76 |
| mean saturation | 92 | 116 |
| white ink | 2.4 % of frame, one line, rows 0.08–0.22 | 5.8 %, two lines, rows 0.03–0.45 |
| yellow ink | 5.0 %, split across title AND kicker | 4.0 %, one word pair in the quote |
| red accents | 1.8 % (arrow only) | 7.1 % (arrow, underline, prop strokes) |
| text elements | 2 (title + kicker) | 1 (the quote) |
| story prop | none | cracked phone with impact strokes |
| background (centre band) | blurred, grey, sigma 1.6 | sharper, darker, readable room |

So the faces are the SAME size. Scale is not the difference. The differences
are decisions:

1. **Placement.** Image 2 pushes both heads to the top corners and lets the
   shoulders bleed off the frame. The eyes sit on the upper third; the whole
   lower half is free for the story. Image 1 keeps a title band above the
   heads and a kicker band below them, so the faces are squeezed into the
   middle band with air above the hair and a floating look.
2. **One text element, made big.** The quote is the only words on Image 2,
   two lines, all caps, ~40 % of the frame tall, with a red underline that
   ties it to the phone. Image 1 has a one-line sentence-case title at 14 %
   of the frame plus a kicker at the bottom; at 168 px the kicker is
   unreadable and the title is thin. Two text elements compete and both lose.
3. **The prop tells the story.** A cracked phone in the lower centre is the
   claim made visible. The arrow, the underline and the impact strokes are
   one red accent system pointing at the excuse. Image 1 has an arrow with
   nothing to say; it points at a face that is already the largest thing in
   the frame.
4. **Hierarchy at feed size.** At 168×94 Image 2 reads: face — face — MY
   PHONE GOT STOLEN — phone. Image 1 reads: face — face — a line of text —
   grey room. The centre of Image 1 is the emptiest part of the picture.
5. **Depth by warmth and structure, not blur.** Subject-minus-background
   lightness is nearly the same in both (ΔL* +14 in Image 1, +11 in Image
   2), so plain brightness separation is not the difference. What differs:
   Image 2's faces are warmer and richer (defendant a*/b* 18.5/21.4 against
   12.3/12.5; Boyd's b* +6.1 against −2.1 — Image 1's Boyd sits on the cool
   side, which is his eight-times-repeated "washed / blue" complaint), and
   Image 2's room keeps its structure (people at desks, the bench, a
   readable depth cue) while sitting darker. Image 1 separates by blurring
   a shared library plate, which flattens the room to grey and leaves the
   subjects looking pasted on a soft backdrop. Separation should come from
   grade and light wrap on a real, structured room, not from Gaussian blur.
6. **Grade as one picture.** Image 2 is graded once: the orange scrubs, the
   pink collar and the skin share one warm key; contrast sd 76. Image 1
   grades per layer to per-layer targets (the spec's step 6) and the layers
   still read as three sources.
7. **Expression.** Image 2 uses a Boyd frame with her hand on her chin —
   bored, unconvinced. Image 1 uses the library's "serious" THOMPSON cutout.
   Both are real frames of her; the hand-on-chin one is *about* the excuse.
   The picker scored profiles, it did not score "reaction to THIS claim".
8. **Crispness.** Image 2's faces carry restored pore-level detail
   (regenerated, not only restored); Image 1's defendant is the HYPIR
   restore with a soft matte edge (gate E flagged the hair as harder than
   cloth, ratio 1.25 against the 1.4 floor). At feed size it reads as
   slightly waxy against a sharp room.

Everything in Image 2 pulls toward one click: *he says his phone got stolen;
she is not buying it.* Every element in Image 1 is present because the
template has a slot for it.

## 2. What in the current architecture causes those differences

(filled from the code map — see §3 for the map itself)

- **Layout is an input, not an output.** `thumb.py` has the arrangement
  typed into it (defendant LEFT cx 300, Boyd RIGHT cx 990, title band
  0–190, faces below, kicker at the bottom, arrow last; THUMBNAIL_SPEC §8.7
  calls these "locked values"). `face_h` is *solved* — but solved to fit the
  gap the bands leave. The picture is whatever is left after the template
  takes its slots.
- **Text is a slot, not a decision.** Title = one line, sentence case, top
  band; kicker = one line, caps, bottom band. The size is a consequence of
  the band width. There is no notion of "this case wants one big quote and
  nothing else", or "this case's quote is two lines". `check_clutter`'s
  element budget (2 subjects, 1 title, ≤1 kicker, one pointer) encodes the
  template as a rule.
- **No story stage.** Nothing upstream decides what the thumbnail is
  *about*. `white`/`yellow`/`kicker` are hand-typed in `config/cases.json`;
  `expression.py` picks a face for the words it is given. The pipeline
  cannot propose "a cracked phone" because it has no representation of the
  claim, only of the words.
- **No props, no scene elements.** The compositor knows plate, two subjects,
  title, kicker, arrow. There is no layer type for an object, an icon, a
  second frame, a document, a highlight box. Half of what makes Image 2
  clickable has no slot.
- **Depth is blur.** Separation is a Gaussian on the plate (measured
  ceiling sigma 1.6, §8.3) plus a glow. There is no relighting stage, no
  vignette-to-subject, no plate grade that darkens the room *relative* to
  the subjects. §4.1 of the spec already says "darker means LOCAL"; the
  compositor implements it as blur.
- **Per-layer grading to per-layer targets.** Step 6 grades each layer to
  its own measured L*/chroma target so the numbers match the accepted five.
  Matching five old files is not "one picture". Image 2 is one grade.
- **Reaction selection is profile-based.** `expression.py` scores
  blendshape profiles (angry / serious / speaking …). Image 2's Boyd is not
  an "angry" frame; it is the frame where her body language answers the
  defendant's line. That is a semantic match a blendshape profile cannot
  express.
- **Restore ≠ regenerate.** HYPIR restores; the regenerate step (R28) is
  off by default (Qwen weights were a stub; Gemini `nano_banana.py` runs one
  image on request). Image 2's faces are regenerated.
- **The QC gates are floors, not a critic.** A/C/D and E–L catch
  posterisation, blowout, duplicate face, hard rims, severed limbs,
  bystanders. Nothing scores composition, hierarchy, legibility at 168 px,
  or "does the picture say the story". `thumbeng/critique.py` exists but is
  wired to niche statistics that report `meaningful=False` on a 16-video
  channel, so it never gets a vote.
- **Autonomy ceiling is config authorship.** `cases.json` still carries
  hand-typed `defendant_at`, `white`, `yellow`, `kicker`, `plate_t`,
  `expression_window`. Building case #12 means a human authoring case #12.
  The 2026-08-31 audit said the same; it is still true.
- **Nothing refuses by default.** `BOYD_GATES` defaults to `advise`;
  `thumb_pipeline.build()` writes the JPEG first and then returns `True`
  whatever the gates said (1554–1562). The Flores build above printed
  `BUILD_GATES FAIL` (gate E) and `-> SHIP` in the same run. On the daily
  route (`src/boydclips/thumbnail.py`, the Q3 builder) there is **no**
  thumbnail QC at all — the only check between the builder and a candidate
  is "does PIL decode it" — and the rules registry lists that builder as an
  orphan while it is the daily default. The gates exist; the two paths that
  produce thumbnails do not obey them.
- **Frame picking has dead gates.** `expression.py`'s four search gates
  (`BLINK_MAX_REJECT`, `SHARP_FRAC`, `EYES_FRAC`, `ANCHOR_TAU`) are placeholder
  values that never fire, and the `check_frame_picker.py` their comment cites
  does not exist. R5 (a real reaction frame of the defendant), R7 (eyes
  level and directed), R3 (the arrow must make sense), R27 (positions solved
  per frame), R30 (background rebuilt when a subject moves) and R33 (type
  rules) are all marked NOT AUTOMATED or open in the rules file. Those six
  rules are, almost exactly, the list of what Image 2 gets right.
- **Two of the seven "measured" checks are not universal.** Gate D refuses
  Image 2 (see §6). `thumbeng/variety.py`'s 0.30 limit rejects all five
  accepted thumbnails, so it reports and never vetoes. Floors calibrated on
  five files from one process describe that process.

## 3. The current chain, stage by stage

Build path: `tools/thumb_pipeline.py` (2,161 lines, orchestrator) →
`tools/thumb.py` (2,357 lines, compositor, `Thumb.build()` at 1342) →
`tools/thumb_type.py` (611 lines, all glyph drawing) → gates. Entry points:
`prep()` 909, `build()` 1329, CLI 2107. Separate and not on this path:
`src/boydclips/thumbnail.py` (the daily route's Q3 adapter, 527 lines) and
`tools/thumbeng/` (10.6k lines of niche measurement / critique that reports
`meaningful=False` on this channel's sample size).

| stage | what it does | inputs it needs from `cases.json` | models / binaries | output | cached |
|---|---|---|---|---|---|
| 0 crop solve (`solve_crops` 152) | derives `judge_crop` / `plate_crop` when not typed: SFace finds Boyd, the Zoom active-speaker border finds the speaking tile, `defendant_at` picks which face | `video`, `offset`, `judge_t`, `plate_t`, `defendant_at` | SFace, YuNet, `tiles.py` | in-memory crops | no |
| 0b expression pick (`pick_expression_t` 1221) | MediaPipe blendshape profile from the headline words (`white`+`yellow` for Boyd, `kicker` for the defendant), ±25 s around `judge_t`/`plate_t`, light re-rank | `expression_window`, `expression_side`, the text | MediaPipe, YuNet, SFace (judge only) | new `judge_t` / `plate_t` | skipped once `*_raw.png` exists |
| 1 frames (`grab` 224) or library judge (`judge_from_library` 687) | ffmpeg one frame per crop; or one of 5 approved Boyd cutouts by blendshape profile | `judge_source` | ffmpeg | `judge_raw.png`, `defendant_raw.png` | existence only |
| 2 plate (`pick_clean_plate` 563) | picks the flattest of **4 shared library plates** (`assets/harvest/backgrounds`), trims 4 %, resizes, blurs σ 1.6 | none | none | `bg_raw.png` | yes |
| 3 HYPIR restore (`hypir` 236) | SD2 restorer, ×4 subjects, ×2 plate, fixed captions | none | HYPIR in the `wan2gp` env | `*_hypir.png` | existence only |
| 3b cut-first (`subject_cut_first` 285, default since 09-03) | matte → grey composite → HYPIR → re-matte → grey decontamination → skin fix | none | BiRefNet, HYPIR | `*_surgical.png`, `*_colour.png` | partly |
| 4 matte (`matte` 416) | BiRefNet-matting ONNX, alpha only, stray-island removal (gate L) | none | BiRefNet | RGBA | staleness-aware |
| 4b regenerate (`--regen`) | Qwen-Image-Edit, SFace ≥ 0.62 or revert | none | Qwen in `wan2gp` | overwrites `*_hypir.png` | **off by default** (measured worse 09-02); `nano_banana.py` (Gemini) is orphaned, no caller |
| 5 faces (`face_of` 512) | YuNet on the RAW crop ×4 | `plate_face_at`, `judge_face_at` | YuNet | `faces.json` | no |
| 6 build (`Thumb.build` 1342) | the fixed composition, see below | `white`, `yellow`, `kicker`, and 20 optional overrides | YuNet, MediaPipe | JPEG q95 + `.photo.jpg` + masks | never |
| 7 gates | house-style checklist (printed), `case_search.check`, `verify_build` E–L, `verify_thumb` A/C/D, floor stamp | `posted_by` (≤ 14 days) | — | exit code; the JPEG is written regardless | — |

Inside `Thumb.build()` the composition is:

- Canvas 1280×720. Defendant centre `(300, 392)`, Boyd centre `(990, 392)`
  — left / right is a constant, and two later stages re-derive "who is the
  defendant" from `x < W/2`.
- Title: one line, sentence case, cap height 0.125 H, origin (20, 26), fitted
  to 96.5 % of the width; its height is the only solved thing about it.
- Kicker: one line, caps, cap 0.167 H, starts at 0.81 H, pushed below the
  lowest face, shrinks 2 px at a time down to **30 px** (the declared
  `KICKER_MIN_CAP = 96` is never enforced).
- Face height: solved to fill `(kicker top − title bottom − gaps)`, divided
  by the taller hair ratio, both subjects the same, heads level (R38 assert).
  So every case gets: text band, two equal heads in the middle band, text
  band. Image 2's layout is unreachable by construction.
- Plate: shared library plate, highlights tamed, Gaussian σ ≤ 1.6, graded to
  `L* 82 / S 42`.
- Separation: a glow ring (`RIM_MODE='glow'`, no hard line) plus a final
  "separation solve" that grades the plate to `subject L* − 18.6`, clamped
  to the accepted five's background band.
- Tone stages that the checklist prints as `[x]` but that are switched OFF by
  the R57/R58 defaults (`SUBJ_TONE_LOCKED`, `FACE_FINAL_AT_HYPIR`): skin
  saturation balance (pull 0.0), face L* balance (pull 0.0), dodge & burn
  (0.0 / 0.0), highlight shoulder (off), skin target (bands 999). The
  "LOOK" pass runs and then restores the subjects wholesale. In other words
  the compositor's own grading has been disabled piece by piece after his
  rejections, and the picture is now HYPIR's colour on a blurred library
  plate with a glow.
- Arrow: aimed at the defendant's face box, 2D grid search away from
  subjects and type; always drawn unless `--no-arrow`.
- Grain 3.4 over the whole frame at the end; JPEG q95 4:4:4.

Config debt: `cases.json` carries 12 cases × up to 31 keys; `plate_t`,
`white`, `yellow` and `posted_by` are mandatory; `defendant_at` is typed
because "which face is the defendant" is a case fact the pipeline cannot
infer. Code debt found on the way: `Thumb.defendant_png` has no default
(any caller but the pipeline crashes), `Thumb.arrow()` and four constants
are dead, `grab`/`hypir` cache by existence so a changed timestamp silently
reuses the old frame, `comp_pro.py`'s light-wrap / rim / depth vocabulary
is imported by nothing (re-implemented inline), `nano_banana.py` is
uncalled.

## 4. Proposed architecture: an art-director loop

```
raw case assets ──► 1 UNDERSTAND ──► 2 CONCEPTS (3) ──► 3 CAST ──► 4 ASSETS ──► 5 COMPOSE ──► 6 RENDER ──► 7 CRITIQUE ──► 8 GATES ──► ship / iterate
                     (story)          (hypotheses)      (frames)    (cut/restore) (layout as   (one pass)   (vision     (measured
                                                                                  a solve)                  model)      floors)
```

### 4.1 UNDERSTAND — what is the clickable story? (model)
Input: the case's kept transcript, the editorial record (`editorial.py`
story_angle, money moment, receipts, tells), the packaging copy, the
transcript-timed sentences. Output, as JSON: the claim (what the defendant
says), the counter (what Boyd does), the stake (what he stands to lose), the
proof (the receipt line), the emotional beat (excuse / denial / disbelief /
admission / consequence), candidate quotes (2–6 verbatim words each, with
timestamps), and candidate VISUAL IDEAS: concrete objects or gestures that
make the claim visible ("a stolen phone", "$55 in two years", "the library",
"a jail door"). Every quote is verified verbatim against the transcript
(`check_title.py` already does this).

### 4.2 CONCEPTS — three visual hypotheses (model + rules)
For the title test, three concepts that differ in *what they bet on*, not in
placement. Families:

- **Claim vs judge** — his words, her reaction (Image 2's family).
- **Receipt** — the number or the document as the hero ("$55 / 2 YEARS",
  the file, the ledger), one face.
- **Consequence** — the ruling, the stake ("3 YEARS OR ISF"), Boyd alone or
  the defendant alone, dark.
- **Absurd explanation** — the object of the excuse as a prop, big.
- **Confrontation** — two faces, no prop, one question as the text.

Each concept is a structured brief: hero (who/what is biggest), supporting
subject (or none), prop (or none), text (one element, 2–6 words, which word
is the accent), mood (warm/cold, bright/dark), pointer (arrow / underline /
circle / none), and a one-line reason grounded in the transcript. A rule
layer rejects concepts that repeat the title's words, exceed the element
budget, or make a claim the footage does not support.

### 4.3 CAST — pick the frames for THIS brief (deterministic + model)
`expression.py` stays, but the brief now supplies the target as a
description of the reaction wanted ("unconvinced, hand on chin, eyes on
him") in addition to the profile. A vision model ranks the top-N blendshape
candidates against that description; the blendshape score keeps the
mechanical floor (eyes open, face level, no blink). Candidate frames come
from the whole case window, not from one typed `plate_t`. The reactions
library is offered as candidates alongside the case's own frames.

### 4.4 ASSETS — cut, restore, regenerate (deterministic, existing)
Unchanged services: sharpest-frame grab, HYPIR restore per crop, BiRefNet
alpha-only matte, identity-locked regeneration (Gemini path, SFace floor
0.62), plate harvest with the subject removed. Add one thing: a PROP
generator with the same identity-free rules — a photographic object on
transparent alpha from a text brief ("cracked smartphone, black, shattered
glass, isolated"), cached by brief hash, refused if a face appears in it
(gate D-style). Objects only, never people.

### 4.5 COMPOSE — layout as a solve against the brief (deterministic)
Replace the fixed bands with a constraint solver over named regions:

- hero face height ≥ 40 % of frame, heads may bleed off the top/side edges
  (edge contact is allowed and often wanted, §4.3 of the spec already says
  "touching an edge so no cut line shows");
- eyes of both subjects on the upper third unless the concept says otherwise;
- one text block, sized by *legibility at 168 px* (minimum x-height in
  feed pixels), placed in the largest free region not touching a face,
  allowed to overlap shoulders/room;
- prop placed in the region that connects text and hero; pointer only when
  the hero is not the largest element (Image 1's arrow fails this test);
- balance rules: subjects on opposite thirds, level heads, parity of face
  height unless the concept names one hero;
- the solve returns 2–3 candidate layouts per concept, each rendered small
  and scored by the critic (4.7).

### 4.6 RENDER — one picture (deterministic)
One float32 pass, as the spec already demands, but with a scene grade
instead of per-layer targets: key the subjects warm and bright, the room
darker and cooler by a *relative* offset (ΔL* between subject and
background, not absolute targets), a soft vignette toward the hero, subtle
light wrap on subject edges from the plate's dominant light, then grain.
Type: a named house style (keep `thumb_type.py`), but the concept decides
lines, case and accent word; the render decides size from the legibility
floor, not from the band width.

### 4.7 CRITIQUE — a vision model as the art director's eye (model)
Score each candidate at full size AND at 168×94 on a fixed rubric: story
read (does it say the claim?), hierarchy (first / second / third thing the
eye lands on), legibility (can the words be read at 168 px), naturalness
(pasted / floating / rim / mismatch of light), face quality (waxy, blown,
blurred), clutter, truthfulness (nothing implied that the footage lacks).
Structured output with a confidence; low-confidence scores are not trusted
over the deterministic gates. The critic can also propose one edit ("move
the quote down 8 %, shrink the prop") that feeds one more solve iteration,
bounded to two rounds.

### 4.8 GATES — the measured floors, unchanged (deterministic)
verify_thumb A/C/D and verify_build E–L stay as refusals; the floor stamp
stays. Add the new measured gates in §6.

## 5. Deterministic versus model

| decision | who | why |
|---|---|---|
| what the story is; three concept briefs | model (text) | semantic; grounded on the transcript; verified verbatim by code |
| quote verbatim, profanity, name rules | code | accuracy is a refusal, not taste |
| candidate frames (blink, level, sharp) | code (blendshapes, edge energy) | mechanical floors |
| which candidate matches the brief's reaction | model (vision) over top-N | semantic match |
| cut, restore, matte, harvest, identity check | code + local models | measured, deterministic, already proven |
| regenerate faces; generate props | generative model, identity-locked / face-free | the only route to "re-photographed" quality |
| layout | code (solver) | reproducible, testable, explainable |
| grade, vignette, wrap, grain, type | code | one pass, float32, measurable |
| composition / hierarchy / legibility / story-read score | model (vision) + code (168 px metrics) | taste needs an eye; floors need numbers |
| ship / refuse | code | gates are the contract; the critic advises |

Rule: the model proposes, the code disposes. Nothing the model says
changes a pixel without passing the solver and the gates.

## 6. Automatic QC (new gates alongside A/C/D and E–L)

First, a calibration finding. Our ship gates run on both images:

| gate | Image 1 (ours) | Image 2 (Sol) |
|---|---|---|
| A posterisation `flat_g_p90 ≤ 0.30` | 0.0013 PASS | 0.0119 PASS |
| C blown subject `subject_max_L ≤ 180` | 137 PASS | 161 PASS |
| D duplicate face (SIFT inliers < 1) | 0 PASS | **15 FAIL — "the defendant and Judge Boyd are the same person"** |

Gate D, which THUMBNAIL_SPEC §1 calls "absolute … valid on any image from
any source", refuses the thumbnail Nathan chose. SIFT finds 15 geometrically
consistent keypoint matches between two *different* regenerated faces
because regeneration gives both the same micro-texture and lighting. The
gate was calibrated on HYPIR-restored renders (0 inliers on all 15 approved
files) and does not survive a pipeline that regenerates faces. It has to be
re-based on identity (SFace cosine between the two subject faces, refuse
only when they are the same identity), which is a tool the repo already has
(`tools/identity.py`). Every other floor should be re-checked the same way
against Image 2 before it is allowed to veto the new pipeline: a floor that
refuses the target is a floor measured on the old process, not on quality.

- **Legibility at feed size.** Render at 168×94 and 336×189; the text
  block's x-height in feed pixels ≥ floor (measured from the accepted five
  and Image 2); stroke contrast between ink and its local background ≥
  floor; OCR the 336 px render and require the intended words back.
- **Hierarchy.** Saliency at 168 px (spectral residual or a small model):
  the hero must own the top saliency region; the text block second; nothing
  else above the prop.
- **Composition.** Heads level within tolerance; hero face ≥ 40 % height;
  no face cut by the frame *inside* the face box (bleed allowed below the
  chin and past the shoulder, never through the eyes); text never over a
  face (existing `ink_vs_subjects`), prop never over a face.
- **Clipping and tone.** Existing C (blown subject) plus: skin chroma band,
  ΔL* subject-minus-background ≥ floor (depth by light), no more than N %
  of frame at L* > 250.
- **Subject quality.** Existing E–L, plus a regeneration identity floor
  (SFace ≥ 0.62), and a "waxy" detector (local high-frequency energy on the
  face vs on the room; a face flatter than its background is refused).
- **Truthfulness.** Quote verbatim; prop noun appears in the transcript;
  title and thumbnail words do not repeat (unless the concept says so);
  no defendant name.
- **Variety.** `check_variants` at 168 px between the three concepts ≥
  floor (they must differ at feed size), and `thumbeng/variety.py` against
  the channel's own back catalogue.

## 7. Three concepts for the title test

Not three placements. Three hypotheses, each answering "why would someone
tap?" differently, chosen by the UNDERSTAND stage from different families
(§4.2), each with its own frames, prop decision, text and grade. Flores as
an illustration only (not a template):

- A claim vs judge: his quote, her unconvinced frame, the phone.
- B receipt: "$55 IN 2 YEARS" as the text, Boyd reading the file, no prop.
- C consequence: "3 YEARS OR ISF", the defendant alone, dark room.

The variety gate refuses a set whose members are closer than the floor at
168 px. Each concept carries its transcript grounding so the description and
title can be matched to it.

## 8. Keep, rewrite, delete

| code | verdict | why |
|---|---|---|
| `tools/matting.py` (BiRefNet alpha-only, guided-filter fallback) | **keep** | measured, alpha-only, the hair releases real strands |
| HYPIR restore call (`thumb_pipeline.hypir`, cut-first order) | **keep** as a service | the restore is sound; cut-first is his eye's choice (09-03) |
| `tools/expression.py` | **keep, extend** | blendshape floors stay; add the brief-aware re-rank over its top-N and search the whole case window |
| `tools/identity.py` (SFace) + the 0.62 identity floor | **keep** | the guard that makes regeneration publishable |
| `tools/regenerate.py` (Qwen) | **keep as fallback** | works but measured worse; Gemini path is the primary |
| `tools/nano_banana.py` (Gemini image) | **keep, wire in** | the model he asked for; today it has no caller; becomes the regeneration and prop service with the one-then-batch cost rule |
| `tools/harvest.py`, `tools/library.py`, `assets/harvest/*` | **keep** | plates and the five approved Boyd cutouts become *candidates*, not defaults |
| `tools/tiles.py`, `solve_crops`, `autocrop`, `defendant_at` handling | **keep** | the only code that knows which face is the defendant |
| `tools/skin_colour_fix.py` | **keep, demote** | a measured skin corrector; runs inside the scene grade, not as a stage of its own |
| `tools/thumb_type.py` (named styles, tells) | **keep** | type presets he picked; the concept decides lines/case/accent, the renderer sizes by legibility |
| `tools/verify_thumb.py` A/C, `tools/verify_build.py` E–L, `floor_stamp.py`, `quality_floor.json`, `check_variants.py`, `vs_accepted.py`, `check_thumb_grade.py` | **keep**, re-based | the measured floors stay refusals, but every threshold is re-checked against Image 2 and the accepted five together before it can veto the new pipeline; the envelope in `quality_floor.json` gets Image 2 added as an accepted file |
| `verify_thumb.py` gate D (SIFT duplicate face) | **rewrite** | refuses Image 2 (15 inliers between two different regenerated faces); becomes an SFace identity test between subject faces |
| `tools/gatemode.py` default `advise` on the thumbnail path | **change** | the new maker refuses by default; `advise` becomes an explicit flag for exploration runs |
| `tools/expression.py` dead gates (`BLINK_MAX_REJECT`, `SHARP_FRAC`, `EYES_FRAC`, `ANCHOR_TAU`) | **delete or measure** | placeholders that never fire, citing a checker that does not exist |
| `tools/check_registry.py` / `check_rules_refs.py` search patterns | **fix** | they cannot see builders under `src/` or generators like `nano_banana.py`; the registry row for the daily builder is wrong and nothing can catch it |
| `spec/NATHAN_RULES.md` R44 prose, `THUMBNAIL_SPEC.md` §5 (regenerate, "refuse to write"), §8.7 "locked" layout | **amend** | stale against the code today, and the layout lock is exactly what this audit retires |
| `tools/check_clutter.py` | **rewrite** | the element budget hard-codes the template (title + kicker + one pointer); becomes "≤ 1 text block, ≤ 1 pointer, ≤ 1 prop, ink ≤ floor" |
| `tools/thumb.py` `Thumb.build()` (placement, bands, face_h budget, arrow search, rim, look, separation solve, the disabled tone stages) | **delete** and replace with the solver + scene grade (§4.5–4.6) | the picture is the template's leftovers; half its grading is switched off; `comp_pro.py` already holds the compositing vocabulary the new renderer needs |
| `tools/comp_pro.py` | **keep, use** | light wrap / rim / dodge-burn / depth / grade primitives, deterministic, currently imported by nothing |
| `tools/thumb_pipeline.py` `prep()` | **rewrite** into services | the stage code survives; the hand-typed `plate_t` / `white` / `yellow` / `kicker` / `expression_window` inputs are replaced by the brief |
| `tools/thumb_pipeline.py` `build()` + house-style checklist | **delete** | the checklist reports stages that are off as `[x]`; the gates do the real work |
| `config/cases.json` thumbnail keys (`white`, `yellow`, `kicker`, `plate_t`, `judge_t`, `expression_window`, `def_c`, `jud_c`, `face_l_bias`, …) | **retire** as inputs; keep as a pinning cache | the brief produces them; a run may pin what it picked so a rebuild is reproducible |
| `tools/thumb_simple.py` | keep | the control arm; useful for A/B against the new path |
| `src/boydclips/thumbnail.py` (Q3 adapter) + `scripts/thumb_Q3_detail.py`, `make_thumbnail_v2.py` | **delete after cut-over** | a third, older construction; the daily route should call the new maker |
| `scripts/make_thumbnail.py`, `_auto`, `_quiet`, `_v3`, `_v4`, `_v5`, `thumb_Q1_noregroup.py`, `thumb_Q2_surgical.py`, `thumb_Q4_light.py`, `thumb_variants.py`, `thumb_picker.py`, `thumb_frames.py`, `thumb_eval.py`, `thumbdoctor.py`, `verify_thumbnail.py` | **archive** (move to `docs/archive/` or delete) | 14 earlier generations of the same idea; none is on a current path; every one is a place a future session can start from by mistake |
| `tools/thumbeng/*` (10.6k lines) | **keep separate, wire `variety.py` and `measure.py` only** | the niche grammar has no findings at n=16; the measurement and variety checks are useful |
| dead code: `Thumb.arrow()`, `ARROW_RETREAT_MAX`, `RIM_SPREAD`, `ARROW_NUDGE_X`, `BG_DARKEN`, the never-enforced `KICKER_MIN_CAP` | delete | with `thumb.py` |

## 9. Implementation plan

1. **Brief schema + UNDERSTAND** (model, text only). Input the case record;
   output the story brief and three concept briefs. Regression: golden
   briefs for the eight stored cases; every quote verified verbatim; every
   prop noun present in the transcript; title-word overlap rule.
2. **Layout solver** on named regions with the constraints in §4.5; unit
   tests with synthetic mattes (heads at edges, tall text, prop placement,
   pointer-only-when-needed). Property test: no solved layout puts ink or
   prop over a face box; hero ≥ 40 %.
3. **Scene grade** (relative ΔL*, vignette, light wrap) replacing per-layer
   targets; tests against the accepted five and Image 2 for ΔL*, skin chroma
   band, no blowout.
4. **Prop generator** (Gemini, face-free, cached, one-at-a-time cost rule);
   test: refuses on any detected face; alpha edge softness.
5. **Cast** — brief-aware candidate ranking over `expression.py`'s top-N;
   test: the Flores Boyd hand-on-chin frame ranks above the "serious"
   library cutout for the "unconvinced" brief.
6. **Critique** — vision rubric with structured output; calibration set =
   the 39 positive / 87 negative verdicts in the ledger; the critic must
   order accepted above rejected on held-out pairs before it gets a vote.
7. **Feed-size gates** (§6) wired into `verify_build`; fixtures from the
   rejected corpus must fail, the accepted five and Image 2 must pass.
8. **Three-concept run** end to end on the stored cases, sheets at 336 px
   for Nathan; then the daily route calls it.

Cost discipline: model calls per case ≈ 1 understand + 3 concept + ≤ 6 vision
critiques + ≤ 3 regenerations + ≤ 1 prop; one image before any batch, as the
standing rule says.

## 10. Regression tests

- Brief accuracy: quotes verbatim, nouns in transcript, no defendant name,
  no profanity, title/thumbnail non-repetition.
- Solver invariants (property-based): ink never over faces; hero size;
  heads level; edge bleed never through eyes; 3 candidates differ.
- Feed-size legibility on the accepted five + Image 2 (pass) and the
  rejected fixtures (fail) — 0 false positives, 0 false negatives, the same
  standard THUMBNAIL_SPEC §1 set for A–D.
- Critic calibration: AUC over the verdict ledger pairs ≥ 0.8 before the
  critic can veto; otherwise advisory.
- Identity: every regenerated face ≥ 0.62 SFace; every prop has 0 faces.
- Variety: three concepts ≥ floor apart at 168 px; against the back
  catalogue via `thumbeng/variety.py`.
- Determinism: same brief + same frames + same seed ⇒ byte-identical
  render (the model steps are cached by input hash).
- Existing suites stay green: `selftest_all.py`, `check_rules_refs.py`,
  verify_thumb / verify_build fixtures.
