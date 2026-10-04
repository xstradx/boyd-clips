# thumbnail.mode: direct_gen (2026-09-06)

Nathan's decision after the architecture audit: do not rebuild the
compositor. Give the image model the real assets and the story and let it
generate the finished thumbnails, the way he did by hand for Flores. Three
finished 1280×720 concepts per case for YouTube's thumbnail test.

## Flow

```
tools/thumb_direct.py CASE
  1. load_case         config/cases.json entry (or a case dict from the daily route)
  2. gather_assets     defendant cutouts (thumbwork/<CASE>), one Boyd cutout from the case +
                       the approved Boyd reaction library, the case plate + two harvested rooms;
                       fallback: frames from the video around the hook + BiRefNet alpha
  3. build_brief       story (copy description / note), money moment, verbatim lines the model
                       may print, facts with numbers, prop idea, forbidden name tokens
  4. build_prompt      the art-director brief: three concept FAMILIES, hard rules, the
                       self-review rubric, the budget (2 retries per concept, 9 images total)
  5. run_codex         ONE `codex exec` session: images attached with -i, workspace-write
                       sandbox in the work dir, --output-schema for a structured final message;
                       the model calls its built-in image_gen (gpt-image-2) with the
                       attachments as referenced_image_paths, looks at each result, retries
                       weak ones, copies finals to concept_A/B/C.png
  6. qc_concept        deterministic, per concept (below); pass -> <CASE>_<F>.jpg 1280x720
                       fail -> rejected/ and a follow-up session for that concept only,
                       inside the remaining budget
  7. variant_diffs     the three finals must differ at 168x94 (>= 12 mean-abs, the
                       measured "he can see it" floor)
  8. outputs           <CASE>_A/B/C.jpg, <CASE>_A/B/C.json sidecars, <CASE>_contact_sheet.jpg,
                       manifest.json (brief, assets, sessions, retries, QC, config)
```

Config: `packaging.thumbnail.mode: direct_gen` with a `direct:` block
(model, effort, budget, retries, identity_min, min_variant_diff, text and
face floors). The daily route (`pipeline._produce_thumbnail`) dispatches
through `thumbnail.build_for_mode`: direct first, legacy construction as
the fallback when no accepted A control comes back or anything raises.

## Concept families (families, not layouts)

- **A** defendant-only courtroom control: one subject, clean, minimal,
  one line of text, no prop unless it helps.
- **B** defendant + Judge Boyd reaction: both visible, her expression
  carries the tension.
- **C** strongest story-prop / art-directed concept: a prop or device if
  it makes the story instant; the highest-upside test.

At least one final must be A; the set is "complete" only with all three
and the variety floor passed.

## Deterministic QC per concept (`qc_concept`)

| gate | rule | calibration |
|---|---|---|
| dimensions | normalised to exactly 1280×720 JPEG q95 ≤ 2 MB (16:9 centre-crop if needed) | image_gen returns 1672×941 |
| text_present / text_inside_frame | ink = bright pixels whose ring is dark (the letter outline); box must stay ≥ 2 % from every edge | the accepted Image 2 and the probe sit at 2.5 % |
| text_size | tallest text line ≥ 9 % of frame height | readable at 168 px |
| text_readable_336 | OCR (RapidOCR) at 336 px recovers ≥ 60 % of the words the model says it printed | probe: 100 % |
| text_grounded | no profanity, ≤ 7 words, no defendant-name token, verbatim allowed line or transcript span, or a phrase whose numbers and content words are in the case | R16 / channel rules |
| faces_found / faces_not_cut | YuNet faces ≥ 15 % of height; none cut by the frame | |
| hero_face_size | largest face ≥ 28 % of height | Image 2: 45 % |
| identity_defendant / identity_boyd | SFace cosine vs the source crop ≥ 0.55; B needs both, A needs the defendant, C the defendant | measured 0.73–0.91 on real generated faces, 0.03–0.06 cross-identity |
| control_defendant_only | A must not contain Boyd (cosine < 0.55) | |
| text_clear_of_faces | text box overlaps no face by ≥ 10 % | |
| not_flat | luma sd ≥ 40 | |
| variety (set) | pairwise feed-size diff ≥ 12 | tools/check_variants measurement |

Not used on purpose: the old SIFT duplicate-face gate (15 false inliers on
Image 2), the quality-floor envelopes (calibrated on the compositor's own
renders), the fixed layout, the house-style checklist.

## Kept from the old path, as services

prepared cutouts and plates in `thumbwork/<CASE>/`, the approved Boyd
reaction library and harvested plates (`assets/harvest/`), `tools/identity.py`
(SFace), `tools/matting.py` (fallback extraction), `boydclips.censor`, the
feed-size diff from `tools/check_variants.py`, `tools/thumb_pipeline.py`
`prep()` remains the way to prepare assets for a new case until the
fallback extraction is proven.

## Bypassed

`tools/thumb.py` composition, `thumb_pipeline.build()` and its checklist,
`verify_thumb` gate D, `verify_build` E–L, `check_thumb_grade` envelopes,
`check_clutter` budget, `vs_accepted` sheets, the floor stamp. All still on
disk and reachable with `mode: legacy`.

## Costs and limits

ChatGPT-subscription path: no per-image charge; shares the rolling 5-hour
and weekly Codex/ChatGPT limits and the plan's image limits. About 60–90 s
per image plus the model's review. Hard cap 9 images per case.

## First run (2026-09-06 16:02)

`python tools/thumb_direct.py FLORES --out "D:/Boyd Clips/READY-TO-POST/FLORES/direct" --work "D:/Boyd Clips/thumbwork/FLORES/direct"`

- Assets gathered: defendant_surgical + defendant_colour, Boyd = the case's
  colour-corrected cutout + two approved library reactions (CARTHIEF angry,
  OFFERUP speaking), rooms = the case plate + a harvested CARTHIEF plate;
  staged at ≤ 1600 px.
- Brief: story from the posted description, money moment "My phone got
  stolen.", five allowed lines, three facts, forbidden tokens angel / flores
  / waris. Prompt 6.4 k chars.
- Session 1 attempt: `codex` shim not resolved on Windows (fixed:
  `shutil.which` → codex.CMD).
- Session 2: **refused by the platform** — "You've hit your usage limit …
  try again at 7:48 PM". The subscription's rolling limit (his Sol session +
  the bridge probe earlier today count against it). No image generated,
  nothing to QC. The tool now raises `UsageLimit` with the retry time and
  the daily route falls back to legacy on it.
- What IS verified on this machine today: the identical call shape produced
  the probe image (real faces, correct text) at 15:45; the QC gates pass that
  probe (identity 0.88 / 0.84, OCR 100 %, text 16 % tall, faces intact,
  2.5 % margin); the orchestration (retry, budget cap, sidecars, sheet,
  manifest) is covered by tests with a fake runner.

Next: rerun the same command after 7:48 PM (or after buying credits, his
call). Nothing else changes.
