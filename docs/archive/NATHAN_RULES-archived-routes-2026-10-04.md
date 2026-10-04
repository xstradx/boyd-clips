# Nathan's rules for the ARCHIVED routes (moved out of spec/NATHAN_RULES.md 2026-10-04)

Verbatim sections, nothing reworded. They describe the local thumbnail compositor
(`tools/thumb_pipeline.py` and its gates, archived 2026-09-29 in `archive/2026-09-29-old-packaging/`)
and the old manual Short chain (`archive/2026-09-29-old-short-chain/`). Nathan retired both routes on
2026-09-29: *"kill the older version your version is it"* and *"remove any other old bs you see"*.
Long-form titles and thumbnails are now `tools/package_case.py` (spec/SPEC.md section 5); the Short is
`boyd run` -> payoff_editor -> render. These rules bind nothing. If a new route rebuilds one of these
looks, read the matching section here first: his verbatim words are the useful part.

---

## The count — where I have failed him most

**Recounted 2026-08-29 against all 1,156 sessions.** The figures below were
roughly half the truth, because the earlier mining missed his VOICE NOTES
(they arrive as transcription results, not user turns) and the live turns from
the same day. Corrected tallies: surgical cuts **8**, Boyd pale/washed **8**,
arrow **8**, spacing/size parity **8**, background rebuilt **7**, upscale AND
regenerate **6**, blown highlights **6**, reaction frame **6**.

| times said | rule | now checked by |
|---|---|---|
| 3 | Captions on the speaker's half | `tools/caption_short.py` turn-split + `tools/make_short.py` R35 VIOLATION |
| 3 | Surgical cuts, no severed limb | `tools/verify_build.py` gate K — longest visible straight edge ≤ 0.18 of the subject's span |
| 3 | The arrow must make sense | `_build_log.json` `arrow.on_face_px` — **WARNING only, not enforced**; ray-cast **NOT AUTOMATED** |
| 2 | A good reaction frame of the defendant | `tools/expression.py` measured pick (selftest in `tools/selftest_all.py`); `pick_reaction.py` is dead |
| 2 | Judge Boyd bright / washed out | `tools/verify_thumb.py` gate C on the canvas; the inside-the-matte check is **NOT AUTOMATED** (`verify_set.py --check pale` read a `.meta.json` nothing writes) |
| 1 | No bystander half-behind her | `tools/verify_build.py` gate L — judge-alpha coverage of any defendant-layer face outside 0.12–0.88 |
| 1 | Blown white spots | `tools/verify_build.py` gate J (faces) + `tools/verify_thumb.py` gate C; whole-frame blobs **NOT AUTOMATED** (`kill_hotspots.py` is dead) |
| 1 | Judge must not shrink | `thumb.py` solves `face_h_solved` and logs it; **no gate asserts the 300 px floor** |
| 2 | Upscale AND regenerate, never just upscale (R28) | HYPIR automated, Qwen **NOT** |
| 2 | No hard cuts - bleed off the edge (R29) | `tools/verify_build.py` gate K (added 2026-09-01; MONKEY_NEW fails it at x=1239); FIXED in the build by `thumb.cut()` growing the layer until the cliff leaves the canvas (`tools/thumb_pipeline.py --selftest`, `selftest_cut_edge`) |
| 1 | Rebuild the background when geometry changes (R30) | **NOT AUTOMATED** |
| 2 | Match layer brightness / white balance (R31) | `tools/verify_thumb.py` gate C + `tools/verify_build.py` gate F (face repaint) |
| 3 | Leave the grade alone - vibrance, not saturation (R32) | `tools/verify_build.py` gate I (skin chroma band); `verify_set.py` luma/S numbers retired — they contradict `config/quality_floor.json` |

---

### R2 — Surgical cuts, no severed limb
> "you cut the defendants whole arm off ... theres have to be surgical cuts not slop"
> "still could be more surgical way over all theres just too many little things"

CHECK: `tools/verify_build.py` gate K, on `_placed_alpha_*.png`. The longest
perfectly straight visible edge of a subject's silhouette (columns or rows, with
type ink and the other subject masked out) must be ≤ 0.18 of that subject's
span. Measured on the five accepted builds: 0.05–0.14; the 55%-drop rule this
replaced lived in `verify_set.py --check limb`, which nothing runs. The builder
additionally re-mattes after any move and REJECTS a move losing over 1% of area.

---

### R3 — The arrow must make sense
> "you need to rememeber t5o make the red arrow actually make sense"
> "how did you miss that???"

**WHERE, decided 2026-09-28** (sources disagreed: handoff A only, accepted
Porus set A+B, Moore recipe none). Nathan, asked directly: **"A only"** — the
red arrow goes on the defendant in the A (Audit) landscape thumbnail only. B, C
and the Short cover carry no arrow. readiness (src/boydclips/readiness.py) now
enforces this: A requires the arrow, B and C refuse it.

CHECK: **NOT ENFORCED.** `tools/thumb.py` writes `arrow.on_face_px` and
`arrow.on_any_face_px` to `_build_log.json` and prints a WARNING when they are
non-zero — it does not refuse. Zero overlap is necessary and NOT sufficient — a
build once scored a perfect 0% while aimed at empty ceiling. The ray cast from
the tip that must strike the defendant is **NOT AUTOMATED**. The 1500–6000 px
size band from `verify_set.py --check arrow` is retired: it was never run on a
shipped build.

Added 2026-09-02 (TORRES): the plate's gallery faces - every YuNet detection
below `SUBJECT_FACE_MIN_AREA` outside the subject layers - are a SOFT cost in
the arrow's 2D search (`ARROW_GALLERY_COST`), not a block. Before this the tip
sat on the man seated at counsel table between the two subjects: pixel-perfect
zero overlap with both subjects, and pointing at a stranger. Blocking gallery
faces outright would leave SANCHEZ (9-12 of them in the plate) with no clear
spot, so the cost is small enough that a subject or the type always wins and
large enough to slide off a stranger when a clear spot exists nearby. The log
records `arrow_placed.on_gallery_px` (0 on TORRES after the change; a non-zero
value is reported, not refused - the aim itself is still NOT AUTOMATED).

---

### R6 — Judge Boyd must not look washed out
> "in sanchez thumbnail boyd still looks so bright and pale, same thing in offer up"
> "boyds cut out looks washed out it needs to look good compare to the defendant"

CHECK: **NOT AUTOMATED inside her matte.** `verify_set.py --check pale` read a
`.meta.json` that nothing writes, so it never measured anything. What runs:
`tools/verify_thumb.py` gate C on the canvas, and `_build_log.json`
`boyd.L_before` / `skin_final.L` against `config/quality_floor.json`
`subject_L` (R40). Her matte interior still has to be measured, because: Canvas metrics cannot see her: OFFERUP shipped at mean luma 114.2 —
DARKER than both files he approved — and he still called it pale, because the
plate supplies the deep blacks while her layer floats 24–37 code values above
them. Measured: her black floor 28.2 against the plate's 0.1.

---

### R8 — No bystander half-behind her
> "it looks weird how his lawyer ir right behind judge boyd"

CHECK: `verify_set.py --check bystander`. Fully covered is fine and fully clear
is fine; 12%–88% coverage is the defect band.

---

### R9 — Judge Boyd must not shrink
> "the judge shrank and now looks weird"

CHECK: her face height must be ≥300px (Thompson 385, shipped CARTHIEF 336, the
collapsed failure 208). The builder REFUSES and tries another frame rather than
shipping her small.

---

### R10 — No blown white spots
> "the super bright white spots need to be fixed some how"

CHECK: on faces, `tools/verify_build.py` gate J and `tools/verify_thumb.py`
gate C. Whole-frame blobs over 250 px are **NOT AUTOMATED** — `kill_hotspots.py
--check <dir>` exists in `scripts/` and nothing on the build path runs it. The
fix is LOCAL to each blob; a global knee moved the mean 5.6 points and he could not see
any difference, because it spread the change everywhere and fixed nothing.

---

### R17 — Colour must match ACROSS videos, not just look right alone
> "did you edit the colors on those to match with the last one we did?"

Asked on 2026-08-27 and I have broken it repeatedly since: CARTHIEF 118.6,
SANCHEZ 147.1, OFFERUP 155.9 mean luma — three videos of the same channel that do
not match each other. This is the ROOT of the "really brifht" complaint two days
later. A per-image grade that ignores the previous videos is the bug.

CHECK: the envelope in `config/quality_floor.json` (`subject_L`, `background_L`,
`separation_dL` per accepted case), enforced by R40's `tools/floor_stamp.py`.
The `verify_set.py --check luma` band (122 ± 12) is retired: measured
2026-09-01, four of the five ACCEPTED builds fail it (CARTHIEF 108.5, MONKEY
109.2, OFFERUP 102.3, THOMPSON 109.1) — a band that rejects what he approved is
the wrong band. NOT SUFFICIENT on its own; see R6.

---

### R19 — Audit the Court is the placement reference
> "okay now look at their placment all you have to do is literally copy all of it but with the otther stuff"

Their geometry is measured in `research/reference/competitor/thumbs/` (12 JPEGs,
view count in the filename). The shipped Thompson thumbnail is our own clone of
it and is the spec: type x23 y31, cap 71px = 0.0986 H, white→yellow at 0.466 W,
arrow 105x76 = 0.41% of frame with ZERO pixels on a person.

---

### R20 — The arrow adapts to each thumbnail
> "can you make the red arrows better fiiting in each thumbnail? like maybe move it or turn it or make it bigger depending on the thumbnail"

Not a fixed position. Angle, size and placement are solved per image against
where the people actually are. Covered by R3's check plus the builder's
full-circle search for clear space.

---

### R21 — Type must not overlap either person
> "try to fit \"in my court!\" without it overlapping on either of them"

Stronger than R1: not just faces — neither person. Type sits in clear space.

---

### R23 — The font must not look low quality
> "yes and if you look the font is off and looks way lower quality"

TTT Headline = Archivo frozen at weight 900 / width 70. Identified by matching
the shipped Thompson quote: 26 characters spanning 1049px at cap 71. Montserrat
Black gives cap 52 at that width and Archivo SemiCond SemiBold gives 68 — both
far too light. Do not substitute.

---

## Asked and never answered

---

### Q1 — Ambiance and zooms on the shorts
> "also what do you think aboyut the shorts are they missing ambiance?? maybe little zooms on thhe hook or key words or dramatic zooms?? idk what do you think dont anchor anything"

Asked 2026-08-28. **Never answered.** He explicitly asked for an opinion and
said not to anchor him. Still open.

---

### R27 — Every position is SOLVED per frame, never a fixed value

Nathan, 2026-08-29, verbatim: *"every time you have to move anyones position
just know it shouldnt be something set but choosen based off of what you have to
work with"* — said while asking, of the GTA thumbnail, that the defendant sit
closer to the middle "so hes not too far to boyd or too far from his attoryny".

**The rule:** any placement — how far the defendant scoots, where the arrow tip
goes, the judge's headroom, the gap between subjects — is DERIVED from what is
in that particular frame. A constant that happened to look right on one hearing
is not a setting, it is a coincidence that will be wrong on the next one.

**Why this keeps biting, measured:** the arrow tip was a fixed fraction and
landed on a defendant's face three separate times. `subject_side` defaults to
"right" and Judge Boyd is on the LEFT in CARTHIEF, so unattended it traces the
wrong person. `--auto-plate` on CARTHIEF ranked every candidate at 0.0% clear.
Three separate constants standing in for a measurement.

**The check:** for the defendant, solve for the midpoint of the gap between the
judge's inner edge and the attorney rather than applying a fixed pixel shift;
clamp to `--max-area-loss` so no limb is ever severed; and PRINT the derived
value together with the two edges it came from, so a wrong solve shows up in the
log instead of shipping silently.

**Status: NOT AUTOMATED YET.** The old `scoot()` in `thumb_Q3_detail.py` took a
`shift` the caller chose; that script is dead and `tools/thumb.py` has no
spacing solver at all. Until the solver exists, say out loud every time a
position was set by hand rather than derived — a silent constant is how all
three failures above happened.

---

## Rules from the 29 Aug screen recording + the SANCHEZ session

Source: `D:\Screen Recordings\screen-2026-08-29_101437.mp4` (9:56, narrated) and
his live notes while reviewing SANCHEZ the same afternoon. Transcript:
`docs/transcripts/2026-08-29_thumbnail-lesson.txt`. His stated goal:

> *"this is not something you're anchoring in, this is - I'm showing you this so
> you can learn how to make these thumbnails a hundred percent by yourself."*

> *"I will pass this overall, but really I wouldn't be happy if this was
> happening autonomously."*

---

### R28 - Upscale AND regenerate, every time, before any other edit

> *"I gave you an open source thing. You need to use that every single time. The
> open source upscaler gets used every single time, and once it's upscaled then
> you can add the outlines, you can change the colors... then you could lay this over."*

> *"you need to upscale Judge Boyd - and not just upscale, you need to actually
> regenerate the picture."*

He showed a 3-up off his own screen: `1 REAL raw tile 612x338` / `2 MY SDXL
attempt (slop)` / `3 HYPIR restore 4x 2448x1352`. **Slop is his word for the SDXL
attempt.** HYPIR is at `D:\AI-Models\HYPIR`; working invocation in
`tools/run_hypir.sh`. Licence is NON-COMMERCIAL and he has been told and said
*"if it works then use it"* - decided, do not re-litigate.

**But HYPIR alone is not the whole instruction.** 2026-08-29 he said the second
half had been dropped: *"like when you go tell an AI, make this picture look like
it was taken in 4k, and it's remaking the person to its best ability... it's a
remade AI picture of the person that looks hyper realistic. I gave you that local
stuff to do that already."* That is **Qwen-Image-Edit 2511**, which was sitting
on disk unwired the whole time:

| | |
|---|---|
| unet | `D:/AI-Models/comfyui/unet/qwen-image-edit-2511-Q5_K_M.gguf` |
| text encoder | `text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors` |
| vae | `vae/qwen_image_vae.safetensors` |
| lora | `loras/Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors` |

Order is fixed: **HYPIR restore -> Qwen regenerate -> cut -> composite -> grade.**

CHECK: assert both stages ran on every person layer and log the tile sizes.
**Status: HYPIR automated; Qwen NOT AUTOMATED YET** (ComfyUI had no venv, no
`extra_model_paths.yaml` and no GGUF node until 2026-08-29).

---

### R29 - No hard cuts. Every cut edge falls outside the frame

> *"There should never be, like, showing hard cuts in the thumbnail... what you
> really could have done was expanded her to make her bigger, and the top of her
> body could have touched the screen. It should always touch the screen or the
> edges, and it should not show any hard cuts like that."*

A matte that stops inside the frame reads as a sticker. **The fix is always
SCALE** - never a stretched, mirrored or cloned extension to reach the edge.

Precisely: a *cut* edge is one inherited from the source tile boundary (the Zoom
frame ending at her chest). Those must land outside the canvas. A subject's real
left/right silhouette may sit inside the frame - an earlier "must touch 2 edges"
version of this rule was too strict and forced her absurdly large.

CHECK: `tools/verify_build.py` gate K — a source-boundary edge that lands inside
the canvas shows up as a long perfectly straight run in the placed alpha.
Validated 2026-09-01: MONKEY_NEW fails with a 203 px vertical cut at x=1239
(Boyd's right shoulder, chair visible beyond it, 0.38 of her span); the five
accepted builds measure 0.05–0.14.

FIX, in the compositor (2026-09-01): `tools/thumb.py` `find_cliff()` finds a
source-boundary cliff in a layer's alpha (a straight far-side run of at least
gate K's 0.18 of the span) and `Thumb.cut()` grows the layer in 3% steps until
that cliff is outside the canvas - scale, exactly as he said. Logged per layer
in `_build_log.json["cut_edge"]` (`grew`, `cliffs`, `unresolvable`); proved by
`tools/thumb_pipeline.py --selftest` (`selftest_cut_edge`). MONKEY_S, built
this way: Boyd's right cliff (494 of 1250 rows at column 1279) -> layer grown
x1.305, gate K 0.03. A mirrored seam-bleed strip (`seam_bleed`, the MONKEY_K
build) was written the same day and REMOVED - it is the "mirrored or cloned
extension" the rule forbids.

Every text element lives in the case file, like the title. MONKEY_K rebuilt
without "YOUR OWNER HATES YOU" because the kicker had only ever been passed on
the command line; the monkey grew into the space the kicker reserves and the
build silently changed shape. `kicker` and `kicker_split` are now read from
`config/cases.json`, and a split that is not a prefix of the kicker refuses the
build (`KICKER_SPLIT_MISMATCH`) instead of quietly rendering all-yellow.

---

### R30 - A change that moves the subject means the background is REBUILT

> *"the background, it's just not what it should be. And I know I told you to make
> her smaller, so that's probably why the background got all distorted. So instead,
> next time, if I tell you to make a change like that where it's gonna affect the
> background, you have to go back and just redo the background."* - 2026-08-29

Any change to scale, crop, or position invalidates the background. Regenerate it
at the new geometry - never scale, stretch, or letterbox the one already built.
This applies to his *own* mid-flight requests: "make her smaller" is an
instruction to rebuild, not to resize what is on screen.

CHECK: the background must be produced from the source plate at the final crop
geometry in the same run. **Status: NOT AUTOMATED YET.**

---

### R31 - Match the two layers, and the defendant's side is the reference

**CORRECTION 2026-08-29.** An earlier version of this rule claimed he REVERSED
himself on Judge Boyd's tint, and marked the morning's "leave it alone" note as
superseded. That was my misreading and it is withdrawn.

Checked against all 126 dated verdicts: *"honestly we don't have to do that, I
kind of like how it is right now"* was a **pass on one image**, sitting between
rejections before it and after it. He has complained that Boyd is pale, washed
out, or blue against the defendant's side **eight separate times** - tied for the
most-repeated complaint on record. There was never a reversal to supersede.

> *"only pay attention to the defendant and attorney the way their colors are.
> Idk why but judge boyd has that bluish tint and that's not how I like it but
> the other side is good"*

> *"now the defendant looks dark - you're supposed to have the defendant as bright
> as the judge"*

1. **White balance Boyd TO the defendant plate**, never the reverse. Cause is
   known and is not a bug to chase: *"there was two different cameras filming this
   and Judge Boyd at this time."*
2. **Equalise face brightness.** Lift the defendant UP to the judge - never pull
   the judge down. Measured on SANCHEZ: defendant face 120.7 vs judge 146-151.
3. The mechanism that actually caused the washed-out skin was NOT the brightness
   match on its own - a linear RGB multiply is saturation-invariant. It was the
   per-channel highlight knee, running six times per build, measured at -11 to -14
   saturation points on skin highlights, plus clipping.

CHECK: `tools/verify_thumb.py` gate C (subject face median L*, approved 144-160)
and per-layer face-box luma within 8.

CHECK (repaint, added 2026-09-01, restructured 2026-09-02): `tools/verify_build.py`
gate F - each face's skin chroma drift from its OWN raw crop (`judge_raw.png`,
`defendant_raw.png`), and the two drifts must agree within
`MAX_CHROMA_IMBALANCE = 2.5`. The accepted THOMPSON measures 10.5 / 8.1,
imbalance 2.4. A face that is repainted harder than the other is the "bluish
tint" complaint by another route.

**Measured conflict, 2026-09-02, TORRES.** The last skin stage in
`tools/thumb.py` drove BOTH faces to the same absolute chroma
(`SKIN_CHROMA_TARGET` 20.6). With sources 12.3 (Boyd, library cutout) and 16.5
(Torres) that is drift 7.5 vs 3.4 - imbalance 4.1, gate F refused it, and no
amount of tuning the pull (0.35 / 0.15 / 0.0 all failed) could pass it, because
the two rules contradicted each other whenever the sources sat more than ~2.5
apart. THOMPSON had only passed because its sources happened to sit close. The
fix is structural, not a parameter: the stage now applies ONE SHARED LIFT - the
pair's mean lands on the target and each face keeps its own offset (TORRES:
lift +5.7, goals 19.0 / 22.2, drift 5.7 / 4.4, imbalance 1.3, PASS). The build
log records it as `skin_chroma_lift`. Gate I (R32) still bounds the absolute
band, so a very muted pair cannot hide behind parity.

---

### R32 - Leave the grade alone. Vibrance, not saturation

Measured across all 12 Audit the Court thumbnails: saturation 56-130 (mean ~90),
luma 81-144, contrast sd 55-79, and **12/12 read brighter at the top than the
bottom**. No vignette, no scrim, no saturation push.

> *"the color is supposed to be a little saturated but more than anything it's
> supposed to pop"* ... then, after I pushed saturation: *"that's not the right
> pop I was talking about"* ... then *"saturation might have been a tiny bit too
> much, I think vibrancy should be better"*

Pop is **local contrast and subject separation**, not chroma. Use vibrance (lift
the muted, leave the loud alone). Targets come from `work/repair/HS_REMAKE.jpg`,
which he picked himself - *"the middle one here is a good color"* - measured on
the DEFENDANT side only: **S 99.0, luma 85.6, sd 70.3, face luma 108.7**.

Also: **blown highlights are a defect.** SANCHEZ measured 36.6% of the top third
over 215 before recovery. He called it *"the heavy over exposure from the
courtroom lights behind her."*

CHECK: skin chroma — `tools/verify_build.py` gate I against the measured band,
and `config/quality_floor.json` `skin_chroma` per accepted case (R40). The
`verify_set.py` numbers above are retired: its 6.5 chroma ceiling fails three of
the five ACCEPTED builds (MONKEY 19.3, SANCHEZ 20.5, THOMPSON 26.8). The >215
fraction in the top third is **NOT AUTOMATED**.

---

### R33 - Type: top of frame, sentence case, pure primary yellow

From the measured Audit set: cap height **0.0773 H (~56px)**, yellow **#FEFB03**
(a pure primary - not gold, not amber), white **#FFFFFF**, arrow red **#FD0101**.
**Zero all-caps in 12/12** - every title is a sentence-case accusatory quote, 4-9
words.

**Corrected 2026-09-01:** the earlier "stroke 9.5px pure black" was wrong. Zoomed
on the Audit's top-viewed thumbnails (`scratchpad/audit_top_zoom.jpg`) the edge
is a **soft dark halo with no hard outline** on a wide grotesque; the Audit's
CURRENT 2026 look (`scratchpad/audit_now_zoom.jpg`) is Anton-class caps with a
**~5 px stroke plus a soft halo**. What was measured as a 9.5 px stroke was the
halo's dark core. The sentence-case rule stands; the stroke number does not.

He asked 2026-08-29 for *"a little bit more click baity type font"* and options to
pick from; the options are the presets in R45. Whatever is picked must stay
sentence case on the title (the kicker is deliberately ALL CAPS).

CHECK: **NOT AUTOMATED.** `tools/thumb.py` records `type.size` / `type.cap` in
`_build_log.json` but nothing asserts cap height or fill; the check in
`verify_set.py --check type` never ran on a shipped build. Sentence case on the
title is asserted by nothing - the title text comes from `config/cases.json`
as written.

---

## R38 — Their heads must be LEVEL with Judge Boyd's head
*Stated 2026-08-30:* **"you kept making this choice to put the defendant so low
and idk why. I never said that. Their head should be level with Boyd's head."**

"You kept making this choice" — it was in every build. Measured across the set:

| | face-top delta |
|---|---|
| SANCHEZ_APPROVED (his own approved file) | **0 px** |
| MONKEY | +10 |
| THOMPSON | -12 |
| OFFERUP | +25 |
| CARTHIEF | +33 |

The one he approved has them level. Everything built since drifted.

**It is not an eye-line problem.** The eye lines were already level to within
1-4px (CARTHIEF 400.6 vs 401.8; SANCHEZ 372.3 vs 376.3). It is HEAD EXTENT:
Boyd's bob puts her silhouette top far above the defendant's, so with faces
centred she still reads as higher and he reads as sunk.

**Rule:** both subjects are placed by the TOP OF THE HEAD, on the same row,
`HEAD_GAP = 14` px below the title's lowest ink. `cut(..., top_y=)` does this and
`build()` asserts `head_top_delta <= 2`.

This replaced an 8-pass nudge loop that pushed subjects down only until the
HIGHER of the two cleared the title — which by construction left the other one
low by however much their hair differed. The loop was the mechanism of the bug.

**Anchor on the SUBJECT's head, not the layer's topmost pixel.** First attempt
anchored on `alpha.min()` over the whole cut-out; CARTHIEF's cut-out also
contains the attorney standing behind, so his head became the anchor and the
thumbnail showed the wrong man — while the heads-level assert reported delta 0.
Search only the columns within 0.9x the face width of the subject's own face.

---

## R39 — judge the thumbnail at 168x94, never at 1280, and never against itself

**Stated by:** nobody. I found it on 2026-08-30 by finally rendering our four
thumbnails at the size YouTube serves them, beside Audit the Court's four
biggest, and looking at the sheet. It is the direct answer to his
2026-08-30 complaint: *"it's like you don't actually visually see it and judge
it harsh visually before confirming ... you have no sense of taste."*

He was describing a real mechanism, not a vibe. I had been confirming every
thumbnail as a 1280px file on a 49" OLED. The sidebar serves 168x94.

**Measured, same judge, same courtroom:**

| | ours (n=4) | Audit the Court (n=12) |
|---|---|---|
| text bands | 1, 1, 2, 3 | 10 of 12 have exactly ONE |
| ink cover | 0.11 0.11 0.17 0.20 | their four biggest: 0.09 0.05 0.07 0.10 |
| layout self-similarity | mean 0.32, max 0.46 | mean 0.09, max 0.26 |
| structure surviving downscale (r) | mean 0.749 | mean 0.840 |
| feed attention share | 8.6-9.8% | median 7.4% |

Our thumbnails do NOT fail to get noticed - they out-pull the competitor median.
They fail by being **the same image four times**: identical headline band,
identical red arrow angle, identical yellow kicker, identical two-up head crop.
A channel whose thumbnails are a template competes against its own back
catalogue, and attention in a feed goes to whatever breaks the pattern of its
neighbours.

**CHECK:** `python tools/thumbeng/variety.py OUT.jpg` — layout similarity at
168×94 against everything already shipped, limit 0.30;
`python tools/thumbeng/variety.py --selftest`. Text bands and ink cover are
measured by R43's `tools/check_clutter.py`. `python tools/sidebar_sheet.py`
builds the 168 px comparison sheet (manual). The `tools/verify_variety.py` and
`tools/thumb_measure.py` this line used to name never existed on disk.

**All five accepted thumbnails FAIL this gate** — pairwise 0.23–0.46, max
MONKEY–THOMPSON 0.455 (measured 2026-09-01). That is the finding, not a bug, and
it is why variety is NOT a ship gate: a gate that rejects the set he approved is
calibrated to the competitor, not to him. It stays a report.

**Correlation caveat, stated so it is not overclaimed later:** across the same 12
competitor thumbnails, NO single measured property (dominance, roundtrip r,
figure/ground, face size, face count, saturation, warmth, luminance, balance)
correlates with view count at n=12 significance (all |rho| < 0.587). View count
is not CTR. So these thresholds describe what winners in this niche look like -
they do not prove the image caused the win, and only Nathan's own Studio CTR
can settle that.

---

### R41 — RETIRED 2026-09-06. Titles are brain-written (spec/SPEC.md §5)

**Superseded again 2026-09-28:** the live titles and thumbnail words are
written by the brain (`locked_packaging.TITLE_PROMPT`), gated by
`check_titles()` and the R61 click check. BOYD_EDITORIAL_V2 below is the
2026-09-06 system, kept as history.

**There was one live title system and it was not this section.** The rules were
in `spec/PACKAGING.md` § Titles — BOYD_EDITORIAL_V2 (one story only · promise a
real payoff · specific curiosity · "Judge Boyd" when her action is the hook ·
plain spoken English · hard max 70, target 45–65 · no empty hype · title
families · generate-score-select), with the machine-readable copy in
`src/boydclips/editorial.py`, validated by `tools/check_title.py` (the
old `prompts/package_post.md` packager was archived 2026-09-29; titles
are written by `locked_packaging`). Nathan, 2026-09-06: the title communicates
the most interesting change, conflict, reveal, decision, consequence or
behaviour; the EVENT creates the excitement, not adjectives.

What this section used to say, kept only as history: on 2026-09-03 the earlier
"withhold the outcome" refusal was measured refusing seven of the nine
best-performing Judge Boyd titles and was deleted; a formula read off the
100k+ corpus (`[who + what] + Judge Boyd + [reaction verb] + [outcome]`, CAPS
payoff word, ~85 chars) replaced it for three days. That formula is now
retired too: its reaction-verb / CAPS / outcome signals are still *reported*
by `check_title.py` as measured niche facts, but they no longer score or
refuse anything. The only refusals are accuracy: uncensored profanity, and a
quoted span that is not verbatim in the transcript (R16).

CHECK: `python tools/check_title.py "<title>" [--transcript <file>]` —
`TITLE_OK` plus editorial `flag` lines; `--selftest` requires that no winning
title in the corpus is refused, that the v2 example titles carry no editorial
flag, and that generic clickbait / hype / docket language is flagged.

NOT AUTOMATED: whether a title is actually a good hook. The checker says a
title is accurate and not obviously weak; it cannot say the case is worth
clicking. Do not add a second title system here.

---

### R42 — Variants must differ at feed size

> "I don't see levels" — #41, 2026-08-29 21:26

I offered three background-darkening "levels" at −8 / −14 / −20%. Measured
2026-09-01 by `tools/check_variants.py` (`feed_diff`: 1280×720 → 168×94
INTER_AREA, gray, mean absolute difference; background darkened under the
placed subject alphas): **4.4 / 7.5 / 10.5** code values — and he could not
see any of them. Pairs he did tell apart: the two CARTHIEF title variants
12.5, MONKEY A vs B 14.2, circle vs arrow 46.8. A pair he called the same
(MONKEY_B vs B2) is 9.9. A choice he cannot perceive is not a choice; it is a
delay.

CHECK: `python tools/check_variants.py A.jpg B.jpg [...]` — every pair must
differ by ≥ 12 mean-abs code values at 168×94. The margin between the largest
invisible level (10.5) and the smallest distinguished pair (12.5) is thin and
is printed with every verdict; a pair he calls identical above 12 moves the
threshold up. `--selftest` proves the ×0.80 level still fails (10.47) and
MONKEY A vs B still passes (14.17).

---

### R43 — The frame has an element budget

> "Ehh now it looks just a like but too cluttered but the spacing looks better
> over all" — #110, 2026-08-31 07:23

Two subjects, a title, a kicker, an arrow AND a circle were on one 1280×720
frame. Budget: at most two subjects, one title block, at most one kicker, ONE
pointer (arrow or circle, never both).

CHECK: `python tools/check_clutter.py <work> [out.jpg]` — counts the elements
from `_build_log.json` (`boyd`/`defendant`/`extra`, `type`, `kicker`, `arrow`,
`extra_circle`) and refuses more than two subjects, more than one kicker, or
more than one pointer; measures the ink of the graphics (title + kicker +
arrow + circle) at 168×94 and refuses anything above the maximum of the five
accepted builds. Measured 2026-09-01 on the five `_NEW` builds: OFFERUP 0.192,
CARTHIEF 0.218, SANCHEZ 0.226, MONKEY 0.201, THOMPSON 0.217 → ceiling
**0.226**. The number is printed with the accepted maximum beside it. Builds
from 2026-09-01 on carry the exact mask (`_build_log.json["ink"]`,
`_overlay_mask.png`); older builds are reconstructed (kicker and circle
redrawn from the log, arrow = red in its box, title = stroked fill in its
band; kicker redraw vs pixels IoU 0.94 on SANCHEZ). `--selftest` proves
arrow+circle refuses and a second title line (0.281) refuses.

---

### R44 — Plates and Boyd reactions are a library, not a per-build harvest

> "go look at some real footage in the courtroom, take a screenshot when
> there's no defendant or no lawyer standing there, save it as the background
> ... You should have presets of a couple different backgrounds to pick from.
> Same thing with Judge Boyd. You should have, like, ten good reactions to pick
> from ... you always save those cutouts of Judge Boyd so you could reuse
> them." — #32, 2026-08-29 19:54

The pipeline re-derived a background and a Boyd cutout from scratch on every
build, which is why the attorney-behind-her and the flat-mush background kept
coming back. An asset he approved once is the floor for the next build.

Two libraries, and they are in different states - say which every time:

- **Plates - WIRED.** `assets/harvest/backgrounds/<CASE>/bg_<CASE>_<t>.png` +
  `index.json`, filled by `python tools/harvest.py backgrounds <case> --n 8`.
  `tools/thumb_pipeline.py` picks the flattest plate across EVERY case on every
  build (rejects sd<5, ranks by `flat_g_p90` after the 1.6 blur). Measured
  2026-09-01: 13 plates over 3 cases (CARTHIEF 3, MONKEY 4, SANCHEZ 6), and all
  five accepted build logs say `crop_source: "clean harvested plate"`.
- **Boyd reactions - SEEDED, NOT READ.** `assets/harvest/reactions/boyd/` +
  `index.json`, seeded 2026-09-01 by `python tools/library.py seed-boyd` from
  the five approved `judge_surgical.png` (OFFERUP, CARTHIEF, SANCHEZ, MONKEY,
  THOMPSON - the floor, never AUTOTEST), each with its face box and its
  `tools/expression.py` blendshape profile. `python tools/harvest.py reactions
  <case>` adds more, but scores on sharpness + mouth openness, not blendshapes.
  `tools/thumb_pipeline.py` does not read this library; every build still
  re-cuts Boyd from the reaction frame.

CHECK: `python tools/library.py list` prints both libraries with their WIRED /
NOT WIRED state, and `seed-boyd` re-syncs the five (idempotent, `--selftest`
proves a changed source is re-copied). **The reactions half is NOT AUTOMATED:**
until `tools/thumb_pipeline.py` reads `assets/harvest/reactions/boyd/`, say so
every time a build harvests a fresh cutout. Finding from the seed: the scorer
gives the approved CARTHIEF cutout 0.0 on every profile (eyes-look-down +
blink penalties) - the expression scorer is calibrated on a hearing sample, not
on his approvals, and would have rejected a face he accepted. Validate it
against the five before trusting it to pick.

---

### R45 — The type is a named preset he picked, and its cheap tells are said out loud

2026-09-01, on MONKEY_S: *"Maybe throw in a underline under hates you"* /
*"Also maybe make the words look so generic and cheap"* / *"And maybe not*"*.
Third time on the type: N17 2026-08-29 *"font is off and looks way lower quality"*,
P36 2026-08-29 *"a little bit more click baity type font so tweak it and give me
multiple options to pick from and we could lock one in"* - the options were never
delivered, so the complaint came back.

Symptom, not fix: the TYPE reads generic and cheap. The underline is his
illustrative fix. Measured on MONKEY_S, the three tells of cheap type are:

1. a **coloured glow behind the key word** (HATES YOU had a red glow),
2. a **uniform 7-10 px outline as the only edge device** - the offset shadow is
   smaller than the outline, so it disappears inside it,
3. **Anton set in sentence case** (Anton is a caps face; lowercase Anton is the
   generic-clickbait default).

What the references do instead (`.firecrawl/type/`, research 2026-09-01): the
Audit's top-viewed = wide grotesque, sentence case, no stroke, soft halo; the
Audit 2026 = Anton-class caps, ~5 px stroke + halo, 17% H; Court TV winners =
condensed caps, hard stroke, hard offset shadow; his own top 3 = Archivo 900 /
Montserrat 800, no stroke, deep soft shadow.

**Rule.** Every build's type is a named preset in `tools/thumb_type.py` `STYLES`
(`house`, `audit`, `audit_ul`, `audit_now`, `audit_now_ul`, `client`, `client_ul`,
`crt`, `crt_ul`), selected by `type_style` in `config/cases.json`; `house` is
byte-identical to the accepted 2026-08-31 treatment and stays the default until he
locks one in. Colours are NOT a style property (R33 owns them). Every build
prints which of the three tells its preset carries. The option sheet he asked
for is `D:/Boyd Clips/thumbwork/MONKEY_S_type/SHEET_full.jpg` (+ `SHEET_kicker`,
`SHEET_title`), nine builds on MONKEY_S's own inputs.

Measured on the sheet: the kicker's width fit (0.62 W, 20 chars) drives a wide
grotesque down to size 55-56 against Anton's 89 - the channels that use wide
faces run a **2-line kicker**, which is a compositor layout change, not a style.
The wide presets (`audit*`, `client*`) are therefore not fairly judged at one
line.

CHECK: `tools/thumb_type.py` (selftest in `tools/selftest_all.py`) - every preset
renders; the underline is in the ink mask (a control places it on a face box and
R1 sees it); `house` equals `thumb.py`'s constants; `tells()` reports `house` =
glow + heavy_outline + anton_lowercase (the known-bad control) and the clean
presets = none. `tools/thumb_pipeline.py build()` refuses an unknown
`type_style` (`TYPE_STYLE_UNKNOWN`) instead of falling back to house, and prints
`cheap tells (R45, reported not refused): ...` on every build; the list is in
`_build_log.json[type_tells]`. **NOT AUTOMATED:** whether a preset LOOKS generic
is his call - the checker names the tells he has already identified, nothing
judges taste. Say so on every build.

---

### R48 — Every short is rendered by ONE command, and that command is the whole chain

**RETIRED 2026-09-29.** The one command is now `boyd run` (pipeline -> payoff_editor ->
`render.render_short`); `tools/short_chain.py`, `tools/check_short_entry.py` and every
page / script below are archived in `archive/2026-09-29-old-short-chain/` (Nathan:
*"remove any other old bs you see"*). Kept below as history.

2026-09-01, on the editor pages: *"Can you fix the short editor as well
after"*. 2026-09-02, asked whether every short from the editor pages should get
the engine's treatment: *"Okay then make it have it pls"*.

**What was wrong.** The shorts path that TORRES shipped through was four
commands typed by hand: `scripts/make_short.py --no-master` (raw 2-up) ->
`tools/align_words.py --model large-v3` -> `tools/tighten.py --timemap` ->
`tools/short_engine.py` (gates + floor stamp). Every entry a person would
actually use - the three editor pages (`scripts/build_short_editor.py`,
`scripts/build_editor.py`, `scripts/build_browse_editor.py`), the batch
renderer (`scripts/batch_vertical.py`) and the studio server's Render button
(`scripts/studio_server.py`) - emitted or ran the FIRST command only. A short
made from an editor page had no alignment, no tightening, none of R34 / R35 /
R36 / R38 / R46 / R47 and no floor stamp; it was the old short by another
door. The tail after the last word was a second hand-typed number
(`--tail 1.47` on TORRES) - a step that gets skipped is a step that gets
skipped.

**Rule.** `tools/short_chain.py --video ID --seg S:E [--seg ...] --out X.mp4`
is the only way a short is rendered. It runs the four steps in order in
`D:/Boyd Clips/shortwork/<stem>/`, refuses (and removes the output and its
sidecars) if any step fails or the engine does not print `SHORT_OK`, composes
the raw `.map.json` through tighten's timemap so the editor's player-time ->
source-time map is still true after cuts, and always passes `--tail auto`:
`tools/tighten.py measured_tail` walks the silences after the last transcribed
word to the last AUDIBLE sound and adds the default margin (TORRES: 1.58 s
measured against the 1.47 typed; "please, your honor, please" at -30..-39 dB
that Whisper dropped is inside it). The editor pages, the batch renderer and
the studio server emit / run that command and nothing else; `--captions` /
`--no-captions` are accepted and ignored (captions are the engine's, always
on). The one raw render left is `scripts/studio.py`'s PLAYER file
(`VERTICAL_<id>.mp4`, the whole hearing the editor scrubs) - not a short, and
the exemption is tied to that filename.

CHECK: `tools/check_short_entry.py` (in `tools/selftest_all.py`) scans
`scripts/*editor*.py`, `scripts/studio*.py`, `scripts/batch_vertical.py`: no
non-comment quoted `make_short.py` (the player-file exemption needs
`VERTICAL_` within 3 lines), and every entry file carries a quoted
`short_chain.py`. Its `--selftest` runs the pre-2026-09-02 studio_server
command as the known-bad CONTROL (must be refused), a new `*editor*.py`
emitting the raw command (caught by the glob), and studio.py with the player
file renamed (refused). `tools/short_chain.py --selftest`: map composition
known answers, a seam-straddling segment, the refusal removes every sidecar,
step order in `chain()`, `--tail auto` is literally passed.
`tools/tighten.py --selftest`: auto tail reaches past the last audible sound
and stays inside the clip; the CONTROL fixed tail cuts inside audible audio.
**NOT AUTOMATED:** whether the measured tail is too LONG for taste (it keeps
everything audible; he has not said it should cut earlier).

---

### R51 - the cut-outs are graded to the accepted envelope, and no two builds share a plate

2026-09-02, on five thumbnails that had already passed A, C and D: *"I don't
like the way the judge and defendant look. Looks very cheap and
colored/brightness wrong and don't have that professional hd look"*. The old
gates measured posterisation, blow-out and duplicate faces - nothing measured
the GRADE, so five flat, crunchy builds shipped as SHIP.

Measured with `tools/floor_measure.py` (the code that derived the floor) on
the five he accepted against the five he rejected the same day:

| metric | accepted | rejected |
|---|---|---|
| `grain_hf` | 0.87-1.72 | 4.04-4.65 (4 of 5) - oversharpened |
| `background_L` | 107.2-149.1 | 90.8-101.8 (5 of 5) - plate too dark |
| `contrast_sd` | 78.2-82.8 | 72.4-77.9 (5 of 5) - flat |
| plate `bg_raw.png` | one per case | `9e01114e2875` on all five |

RULE: every thumbnail sits inside the accepted envelope (5% slack per end, so
the gate moves with the floor and is never hand-tuned), and its background
plate is its own. A batch that reuses one plate across cases posts as a wall
of the same image and is refused.

CHECK: `tools/check_thumb_grade.py CASE OUT.jpg --peers <other cases>` ->
`THUMB_GRADE_OK`; `--selftest` proves it both ways - the five accepted builds
pass, the five in `tools/fixtures/rejected_2026_09_02/` (the control he
rejected) all fail. Not automated, said out loud: "professional HD look" is
still read by eye at 100% before he sees it (`GATES-THUMBS-0902.md` G9).

---

### R52 - a thumbnail is compared to the accepted five before it is judged, and the people keep their own pixels

2026-09-02. Five rejected builds, then five invented scalar metrics from me
(skin chroma, micro-texture, hair alpha, face luminance, skin a*), none of
which separated his accepted builds from the rejected ones - one of them said
the opposite, and I reported another to him as clean off a 4-face sample when
it overlapped across ten. His words: *"Fix the reason why you're not able to
see or detect that maybe and find and fix root cause"* and *"maybe we're over
complicating everything pls just fix"*.

RULE 1 - COMPARE, DO NOT SCORE. `tools/vs_accepted.py OUT.jpg` builds the
six-up sheet (his five accepted + the candidate) and it is READ at 100% before
any thumbnail is gated or shown. On the first sheet the answer was immediate:
the accepted five are dark, dense and contrasty and ours was the only
high-key, flat, pale tile - nothing in the numbers had found that.

RULE 2 - THE PEOPLE KEEP THEIR OWN PIXELS. `BOYD_SIMPLE=1` disables the
subject colour surgery (rim glow, skin-saturation balance, skin-chroma lift,
skin L target). Measured on PACE: the white halo through her hair, the magenta
fringe on her collar and the plastic rim on his head all disappear.

RULE 3 - THE FRAME PICKER OWES REAL PIXELS. It scores expression only. It
returned a defendant frame with 11.7% of the scalp blown past L225 (the
bald-dome head he pointed at; a rescan found 0.1% at t=5150), and it picks
crops as small as 132-250 px that are then upscaled 4x, so most of the face is
invented - his accepted CARTHIEF started from 620 px. Face size in SOURCE
pixels and blow-out are selection criteria, not afterthoughts.

CHECK: `tools/vs_accepted.py --selftest` - no sheet is refused, a sheet older
than the thumbnail is refused (VS_ACCEPTED_SELFTEST_OK). Not automated, said
out loud every time: the comparison itself is mine, by eye, at 100%.

---

### R53 - nothing crushes a face's highlights after the restore

2026-09-02, after he said it five different ways (*"smooth and pale and just
not natural"*, *"looks like slop"*, *"2 different qualities in 1 thumbnail"*,
*"that's not fixed at all I don't think you're understanding"*): the airbrush
was `SUBJ_SHOULDER = 178.0` with `SUBJ_SHOULDER_K = 0.30`, a highlight clamp
applied to the SUBJECT layers only. Every subject pixel over L178 was crushed
to `178 + 0.30*(L-178)`, so a face whose specular lives at 190-230 came out as
uniform paste - while the background, which the clamp never touches, kept its
real photographic detail. That is the two-qualities defect, made by us.

Measured on PACE, same build, clamp the only difference: face highlight p99
210/213 -> 253/255, and the 1:1 crops go from flat paste to a lit side, a
shadow side, forehead specular and beard depth.

Proved NOT to be the cause, so nobody re-tests them:
- source resolution: the accepted builds started from FEWER real face pixels
  (CARTHIEF judge 103px, defendant 62px) than the rejected ones (PACE 129/66).
- the restore: HYPIR output at 1:1 has MORE skin micro-texture in the rejected
  builds (8.92 / 6.80) than the accepted ones (5.31 / 4.52). The pores survive
  the restore and die in the composite.
- the matte, the rim glow, the borrowed plate, the recycled library judge: all
  measured, all ruled out or fixed separately.

RULE: a highlight shoulder, dodge/burn or any tone compression that lands on
the subject layers and not on the plate is refused. `BOYD_SIMPLE=1` is the
path that ships until the compositor's defaults are re-derived; gate C already
catches a face that is genuinely blown, so the clamp is not load-bearing.

CHECK: `tools/check_thumb_grade.py` (R51 envelope) plus the face highlight
p99 recorded in the build log; the 1:1 A/B that proved it is
`D:/Boyd Clips/thumbwork/PACE/_shoulder_ab.jpg`. Not automated, said out loud:
the comparison itself (R52).

---

### R54 - the frame picker scores the LIGHT a face arrives in, not just the expression

2026-09-02. `pick_expression_t` scored what the face was DOING and nothing
else. It returned a defendant frame with 11.7% of the scalp blown past L235
(the bald-dome head he pointed at) and a judge frame with 16.7% of the face
under hard specular patches (*"It's the heavy white highlight on their
faces"*). A frame the light has already ruined cannot be rescued downstream.

RULE: the top expression candidates are re-ranked on two terms measured on the
SOURCE frame - fraction of the face over L*210, and fraction more than 45 L
above the face median - and the trade is printed
(`_rerank_on_light`, `tools/thumb_pipeline.py`). Expression still leads; light
vetoes a ruined frame. A hand-set `judge_t` bypasses all of this, so it is an
ANCHOR with `judge_expression_window`, never the final say.

---

### R55 - the last thing that touches a subject is a headroom pull, never a lift

The LOOK stage normalises GLOBAL luma to a constant. With a dark plate it
scales the whole canvas up, so faces that arrived correct leave clipped -
measured on PACE: Boyd reached the composite at 1.9% of her face over L*210
out of HYPIR and left at 16.8%, while the accepted SANCHEZ went 16.8% -> 1.5%
only because its plate was bright enough that LOOK had nothing to lift. Same
code, opposite result, decided by the plate.

RULE: after LOOK and every global operation, each subject is measured on gate
J's own metric (percent of face over L*210) and its luminance is scaled back
until it is under `BLOWN_CAP` (6%, against his accepted 0.1-6.7% and the
gate's 12% limit). It only ever darkens. Measured on PACE: gate J 16.8%/10.5%
FAIL -> 0.9%/4.6% PASS.

Derived at the same time, replacing invented constants: `SUBJ_SHOULDER`
178.0/0.30 -> 215.0/0.40. At 178 the shoulder crushed every face's specular
into paste (face p99 208, 0.0% over L235 - the look he rejected); with no
clamp at all faces ran 21-24% blown; 215/0.40 lands at p99 234 and 0.2-0.3%,
inside his accepted five (p99 188-255, 0.02-2.5%).

---

### R56 - a face's skin is corrected TO the accepted band, and the gate checks residual, not drift

Nathan, 2026-09-03, sending a thumbnail designer's before/after sheet: *"when i
said fix the colors this is what i meant like how thumbnail makers do it"* - and,
shown a raw HYPIR crop beside two AI regenerations, *"No I like left"*. So the
people are never regenerated; they are colour corrected.

MEASURED that day (`tools/_colour_target.py`), median skin in Lab:

| | skin a* | chroma |
|---|---|---|
| the designer's AFTER column | +11 … +14 | 18.6 - 22.2 |
| his five ACCEPTED thumbnails | +9 … +24 | 16.5 - 25.6 |
| PACE defendant (rejected) | +6 | 16.8 |
| **PACE judge (rejected)** | +8 | **9.9** |

Boyd was at less than HALF the skin chroma of every thumbnail he has accepted.
That is the "grey", "waxy", "colourless" complaint he has repeated since
2026-08-31, as a number for the first time - it was never sharpness and never
the upscaler.

RULE: between HYPIR and the matte, each subject is white-balanced on its own
face's skin pixels, its chroma restored to the corpus target (20.0) and its
black point put back. `tools/skin_colour_fix.py`. The HYPIR frame is never
overwritten - it is the artefact he said he liked, and every later comparison is
measured against it.

AND THE GATE HAD TO CHANGE WITH IT. Gate F keyed on drift from the source crop,
so it refused the correction he asked for: fixing a face that starts at 9.2
REQUIRES a large drift, and a large drift for her beside a small one for him
(16.8, nearly in band) is the signature of a CORRECT per-face correction, not a
defect. As written, gate F could only ever pass a build that left her grey. F now
measures each face's RESIDUAL from the corpus target instead. What it was
protecting against - the parity rule repainting her to match him - still fails,
proved against a control with the judge deliberately re-greyed
(`_CONTROL_greyjudge.jpg`: residual j=10.1 d=2.7, imbalance 7.4, FAIL) while the
corrected build passes at imbalance 1.0.

---

### R57 - the global look belongs to the plate; the subject's tone has one authority

Nathan, 2026-09-03: *"No no they still looked washed"*, then *"Like there's
something that you did to judge Boyd's face and the guy to have that bright
white effect"*.

**RETRACTION, recorded because it was told to him.** The first measurement said
the compositor was painting light onto the faces - 12.2% of the defendant's face
and 35.8% of Boyd's "lifted more than +8 L*". That number came from resizing one
detector's face box onto another detector's face box and differencing per pixel.
Two boxes from two detections are not the same pixel selection. Measured
alignment-free, every luminance percentile of both faces goes DOWN from crop to
composite (judge p50 49.4 -> 45.1, p90 67.5 -> 63.9, p99 80.8 -> 78.4). The
faces were never lifted.

**Three metrics were then tried and all three FAILED to separate** his accepted
five from the builds he rejected: per-pixel face lift, biggest bright blob as a
fraction of the face (rejected builds 0.00-0.90% sit INSIDE the accepted
0.00-1.78%, and the crop he said he liked measures 1.75%), and head+hair
contrast range (accepted 95.3-99.2, rejected 96.1-96.9). `tools/_white_patch_corpus.py`
keeps that disproof so it is not re-invented. A number that does not separate the
two sets is not a cause, and dressing one up as the cause is the failure this
repo keeps repeating.

**What the eyes settled, comparing Boyd at the same size across builds:** the
white on her face is in the PACE hearing's own footage of her, not in a stage.
Built from the approved `boyd_THOMPSON_approved.png` cutout instead of re-cut
from this hearing, the white is simply gone and her skin reads deep and black-
haired like the builds he accepted. The defendant's pale scalp IS in his source
frame and is a frame-picker problem (R54), not a grade problem.

**Two real defects were found and fixed on the way, both measured:**

1. `BOYD_SIMPLE=1` printed "chroma lift, skin L all disabled" and disabled
   neither. `face_L_balance` still ran at pull 0.60, dragging Boyd's face from
   L 108.0 toward the 135.5 midpoint she shares with the defendant. A switch
   whose message is untrue is worse than no switch: every "surgery off" build
   since was judged as if the surgery were off. Now `FACE_L_PULL = 0.0`.
2. The LOOK stage multiplies the WHOLE CANVAS - people included - until the
   frame's mean grey hits `LOOK["luma"]`. With a dark plate that is always a
   lift, and R55 only pulled a face back once it CLIPPED, so a face could be
   washed pale all the way to the blow-out cap and pass every gate. Measured on
   PACE: a mean **+6.65 L*** lift on subject pixels. Subjects are now snapshotted
   before LOOK and restored after it (`look_subject_locked` in the build log).

RULE: after R56 the subject's tone has ONE authority - the corrected crop. No
global stage (LOOK, SAT_TRIM, definition) and no parity stage (`face_L_balance`,
skin balance, chroma lift) may change a subject's face luminance or chroma. The
global look applies to the plate. The only stage still permitted to touch a
subject is R55's headroom pull, which only ever darkens.

---

### R59 - the plate is graded into his accepted band, not to a borrowed constant

Nathan, 2026-09-03: *"Okay but correct the color"* / *"the faces all washed and
white where its hard to really see their face"*.

Measured, his accepted five against the batch build:

    case       subject_L  background_L     dL
    OFFERUP        126.1        107.2   +18.9
    CARTHIEF        91.2        137.8   -46.6
    SANCHEZ         86.3        144.1   -57.8
    MONKEY         106.7        124.3   -17.6
    THOMPSON        94.2        149.1   -54.9
    PERKINS        106.3         89.2   +17.1   <- the build he rejected

FOUR of the five he accepted put the BACKGROUND brighter than the people. The
separation solve chased `SEPARATION_DL = +18.6`, a median from an outside
68-thumbnail corpus, and its own comment called a brighter background "the
'subjects don't pop' defect" - i.e. the code named his accepted look as a defect
and graded it out. A dark plate then makes the subjects the brightest thing in
frame, and the LOOK stage lifts the whole canvas to reach its luma constant.
(R57 stops that lift touching subjects; this rule stops the plate being dark in
the first place. They are complementary - R57 protects the people, R59 fixes the
ground they stand on.)

RULE: `SEPARATION_DL` stays the AIM, but the plate it produces is clamped into
the `background_L` envelope of his accepted builds, read from
`config/quality_floor.json`. `BG_L_MIN` / `BG_L_MAX` in `tools/thumb.py`,
overridable with `BOYD_BG_L_MIN` for a build that wants the corpus median rather
than its floor.

**REJECTED, 2026-09-03, same day: the corpus MEDIAN as the clamp floor.** I
rebuilt PERKINS with `BOYD_BG_L_MIN=137.8` (the median of his accepted plates)
and showed it to him next to the build that was live. His verdict: *"No you made
it worse"*. Measured, what the median actually did: whole-frame mean L 100.9 ->
112.2, so the bright, busy courtroom behind the people started competing with
them, and the subjects sat at L 92.5 against a 136.3 plate (dL -43.8) - they
recede. **Use the band FLOOR (107.2), not the median.** The live build sits at
107.5 and is the one he kept.

MY ERROR, recorded because it is the reusable part: I presented the median build
as better *because it passed THUMB_GRADE (R51) where the live one failed
`contrast_sd`*. A floor is not a ranking. Passing a gate the other build fails
does not make a build better, and a gate must never be quoted at him as a reason
to prefer a picture. R52 says the comparison is read, not scored; that applies to
my own builds against each other, not just against the accepted five.

CHECK: `tools/check_thumb_grade.py` (R51) already measures `background_L` and
`contrast_sd` against the accepted envelope - this rule is what makes a build
able to pass it. PERKINS rebuilt: `background_L 89.2 -> 135.6`,
`contrast_sd 73.0 -> 82.1`, `dL +17.1 -> -29.6`, THUMB_GRADE_FAIL -> THUMB_GRADE_OK.

NOTE, 2026-09-03: this rule was first written as "R57" while a parallel session
was writing a DIFFERENT R57 in this file. Renumbered to R59 on discovery. Two
rules under one number is the accumulate-don't-supersede failure, so check the
highest rule number in this file before claiming the next one.

---

### R60 - the thumbnail caption is the withheld hook, never a summary of the case

Nathan, 2026-09-07, on the five 2026-09-06 direct_gen thumbnails: *"The current
captions are weak because some of them read like transcript summaries instead
of high-CTR thumbnail copy."* The target: *"'What does THAT mean? I need to
click.' NOT: 'Oh, the thumbnail already told me the story.'"* His style
examples: `30 DAYS OR A RECORD?`, `25 YEARS`, `BACK AGAIN?!`, `I MAKE MONEY
MOVE`, `CONSECUTIVE`; *"AGAIN?! only when repeat behavior is actually
verified"*.

The rule, in his own terms:

- Identify the strongest ACTUAL story hook from the transcript, then write
  five candidates, rank them for CTR, pick one. Prefer *"curiosity, shock,
  consequence, contradiction, money, a crazy admission, an ultimatum, repeat
  behavior, or another specific story detail"*.
- Prefer 2-5 words, instantly readable on a phone.
- *"Make sure the chosen caption is fully supported by the source and does
  not invent anything."* (`JAYWALKING. 6 YEARS.` was rejected on this: it
  implies the sentence was for jaywalking.)
- Never the generic filler: *"Judge Boyd Reacts", "Courtroom Drama", "He
  Says...", "She Explains...", "Defendant Tells Court...", "BIG MISTAKE"*.
- *"Do not simply summarize the case."* `I CANNOT REMEMBER ANY NAMES.` was
  a summary of his dodge; `WHO TASED YOU?` is the contradiction that makes
  the hearing.
- *"Spellcheck every caption before use."*
- *"Make sure the thumbnail caption complements the video title instead of
  repeating the same information."* Garcia's title already carried the
  30-days-or-conviction ultimatum, so `30 DAYS OR A RECORD?` - his own style
  example - was the wrong caption for THAT video.

What was applied on the five (2026-09-07): `I CANNOT REMEMBER ANY NAMES.`
-> `WHO TASED YOU?`; `25 YEARS` -> `TEXTED FROM HIS PHONE`; `Y'ALL LET ME
OUT.` -> `SO IT'S OUR FAULT?`; `I HAVE EVOLVED.` (repeated the title's joke)
-> `A GUN FOR A GOLD CHAIN`; `YEAH, I RELAPSED.` -> `DON'T PUT JESUS ON ME.`

CHECK: `tools/check_caption.py` REFUSES the listed filler, profanity and a
defendant-name token, and FLAGS (advice, printed) a word count outside 2-5,
two or more content words shared with the title, and any word not spoken in
the hearing (the transcript is the dictionary - there is no spellchecker on
this machine). `tools/thumb_recaption.py` runs it before a pixel moves and
exits 3 on a refusal; `tools/thumb_direct.py`'s `text_grounded` gate still
proves the line is verbatim or built from case words. NOT AUTOMATED: whether
the line is the STRONGEST hook, and whether it withholds rather than tells -
the five-candidate ranking is written out for him every time.


---

## R46 as written 2026-09-02 (judge on top; reversed 2026-09-28)

**REVERSED 2026-09-28 by Nathan, asked directly:** "Short layout: which person
goes on TOP?" -> **"Defendant on top"**. The recognition rule below still holds
(find Boyd's tile by face, never by left/right); only the order flips: Boyd's
tile goes on the BOTTOM, the defendant's on top. The 2026-09-02 text below is
kept as history of why recognition is required; where it says judge-on-top it
is superseded. Captions follow: defendant's just above the split, Boyd's just
below (spec/SPEC.md §4).

2026-09-02. **Not his verbatim words - measured from the reference.** The short
he accepted as the reference (2026-08-31: *"Short that you made look nicer than
the original footage was Sanchez"*, `SANCHEZ_SHORT_FINAL.mp4`) and the shipped
`OFFERUP_SHORT.mp4` (`LqAneu_GSOM`) both stack **Judge Boyd on top, the defendant
on the bottom**, and `tools/speakers.py` labels every mouth on that assumption
(*"the top tile is the bench, the bottom tile is the defendant"*). His
speaker-side caption rule (R9: *"when boyd is talking her captions are on her
half of the screen"*) only works if the halves are the same halves every time.

The defect: `scripts/make_short.py` stacked the LEFT source tile on top.
Boyd sits LEFT in CARTHIEF and RIGHT in SANCHEZ, OFFERUP and TORRES
(`config/pipeline.yaml` `subject_side: right` is labelled an ASSUMPTION). TORRES
rendered upside down - defendant top, judge bottom - and the engine died inside
`speakers.py` (`face not found (top=True bot=False)`: her downward-looking face
in the wrong tile) before any gate printed.

**Rule.** The judge tile is found by RECOGNITION (`tools/identity.py`, SFace vs
`config/boyd_reference.npy`, same-person line 0.363) on frames sampled across
the clip in each `detect_tile_crops` tile, and stacked on top; `defendant_at`
must land inside the other tile or the build aborts loudly. Measured 2026-09-02,
median cosine over 8 frames, top / bottom: SANCHEZ_SHORT_FINAL 0.855 / 0.288,
OFFERUP_SHORT 0.688 / 0.150, the upside-down TORRES 0.248 / 0.698.

CHECK: `scripts/make_short.py judge_tile()` picks the tile (aborts when neither
tile reaches the line, or when `defendant_at` disagrees); `tools/short_engine.py
gate_judge_top()` measures the OUTPUT (median Boyd score top >= 0.363 and top >
bottom) and is wired into the gate tuple as `judge on top`; a renderer crash is
now a failed `render` gate, not an escape. Controls in `--selftest` G11:
`tools/fixtures/tile_boyd_sanchez.jpg` + `tile_defendant_sanchez.jpg` (the
reference's own halves at 5.0 s) stacked judge-top -> PASS (0.797 / 0.228),
swapped -> FAIL (0.136 / 0.798). This manual-chain gate still asserts the OLD
judge-on-top order; the live route (`short_tiles`, by recognition) puts the
defendant on top as he decided 2026-09-28.
