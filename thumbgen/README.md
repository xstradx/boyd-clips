# thumbgen — thumbnails for Boyd Clips, rebuilt 2026-09-06

One command per case. An image model (gpt-image-2 via the `codex` CLI, on the
ChatGPT subscription) builds the thumbnail from real frames of the real people.
The repo only supplies the frames, the verified text, an identity check and a
contact sheet. Nathan picks.

    python thumbgen/make.py PERKINS --t 5750 --t2 8160 \
        --headline "WELL, LET'S GOOGLE." \
        --story "He told the court he had been shot ...; Judge Boyd said 'Well, let's Google.'"

Output: `D:/Boyd Clips/thumbwork/<CASE>_GEN/<run>/{A,B,C}/out.png` + `sheet.jpg`.
About 90 s per candidate, three run in parallel. No GPU model, no matting, no
grading, no upscaling, no floor file, no gates.

## Why the old system kept failing (measured on PERKINS, 2026-09-06)

The source is a 1280×720 Zoom 2-up. The defendant's face is ~60–90 px tall in
the raw frame. Every old defect traces back to fighting that with pixel maths:

| complaint (times he said it) | actual cause in the old chain |
|---|---|
| pale / washed / blue faces (≥13) | two cameras, two white balances; then a *global* grade solved to numeric targets from other thumbnails, RGB multiplies carrying chroma, a highlight clamp crushing speculars, HYPIR + skin-fix + dodge/burn stacked. The judge tile enters blue and every stage moved it a little. |
| bad cut-outs / hard edges (≥10) | matting a 90 px face; tile borders inside the crop become pixel-straight cliffs; grow/scale hacks to push the cliff off canvas. |
| wrong-looking reaction (≥8) | no gaze/expression detector works on this footage; "expression" was a score, and the scorer gave an approved cut-out 0.0. |
| arrow / composition (≥11) | arrow placed at a canvas fraction then nudged; spacing solved by constants; solver optimised overlap, not meaning. |
| passed the gates, still bad | gates measured similarity to five approved JPEGs. The same number sat in the accepted set and a rejected build; team_C rated 9 of 15 gates "theatre"; the scorer was anti-correlated with views (rho −0.57). |

None of those are fixable by another rule. They are all consequences of
reconstructing 90 px faces by hand.

## What replaced it, and the evidence

A generative image model reconstructs the two people from raw crops **and keeps
identity**, measured with ArcFace against a frame the model never saw:

| candidate | defendant | judge | note |
|---|---|---|---|
| same person, different real frame (baseline) | 0.776 | 0.68 | what "same person" scores on this footage |
| different people (negative) | −0.002 | | |
| old repo build R59 (real pixels) | 0.887 | 0.899 | vs the frame it was cut from, so inflated |
| generated, real expressions, raw crops (V5) | 0.703 | 0.677 | |
| generated, real expressions, HYPIR crops (V2) | 0.772 | 0.608 | HYPIR not needed |
| generated, hybrid edit of a matted composite (V3) | 0.752 | 0.612 | best look, but needs the old matting |
| generated, **invented** expression (V4) | 0.583 | 0.539 | identity drifts when you ask for a new face |
| edit of a no-matte rectangle paste-up (V7) | 0.540 | | defendant drifted |

Seven approaches were rendered and inspected at 100% and at 320×180 / 168×94
(`D:/Boyd Clips/thumbwork/PERKINS_GEN/SHEET_all7.jpg`). Nathan's verdict
2026-09-06: *"I liked option 2 — generated from the raw crops — the best ... I
like the METHOD and the overall quality direction."* He also said, in the same
message, that this does NOT fix the font, text position, layout, background or
composition, and must not become a style anchor. So what follows is evidence
about the *method*, and the PERKINS images are examples, not templates. What
held across the seven renders:

- **Real expressions, not requested ones.** Feed the real frame and say "the
  expression they actually have". Asking for "pleading, eyebrow up" cost 0.2 on
  identity and made both people look like cousins of themselves.
- **Raw crops are enough.** HYPIR-restored refs did not score or look better.
- **Text placement is a per-case choice.** In these seven, a top band never
  touched a face; text between the faces worked when asked for explicitly and
  slipped once when not. Neither is the house layout — the prompt for each case
  says where the text goes for that case.
- **The real room** comes through when the plate/frame is attached; without it
  the model invents a generic mahogany courtroom.
- The model fixed, in one pass, the exact things 59 rules failed to: warm skin
  on the judge tile, soft hair edges, matched lighting, big legible type.

## Spend rule

Codex image generation runs on the ChatGPT subscription's usage window. Seven
renders plus six failed attempts drained it in ~40 minutes on 2026-09-06
(`ERROR: You've hit your usage limit`). Treat every `image_gen` call as spend:
**one render to prove a change, then stop and ask before a batch, a second case,
or any scheduled retry.** Never schedule generation to run unattended.
`make.py` fires three renders per run — that is three units of spend.

## The workflow in plain English

1. **Pick the moment.** `--t` is the hook second in the stream (default
   `judge_t` in `config/cases.json`). `--t2` is any other second of the same
   hearing, used only to check identity.
2. **Prep.** Pull both native frames with ffmpeg, cut the left and right Zoom
   tiles as plain rectangles, ask ArcFace which tile is Judge Boyd (against her
   approved cut-out library), so no per-case "side" setting.
3. **Verify the text.** The headline is checked word-for-word against the
   transcript and reported VERBATIM or NOT. Descriptions are allowed; quotes
   must be verbatim. `--story` is one sentence you stand behind; it is the only
   case context the model gets.
4. **Generate three approaches in parallel:**
   A — headline band on top, both people below (safest);
   B — headline stacked in the gap between the two faces (biggest faces);
   C — edit the real frame itself (most "real", smallest faces).
5. **Check identity** of every face in every candidate against the independent
   frame. Numbers are printed, not gated: a drop well below the baseline means
   "look closely", not "reject".
6. **Contact sheet** at phone sizes. Nathan looks, picks, or says what is wrong.
7. **Iterate by prompt**, not by code: change `--story`, `--headline`, `--t`,
   or the variant text in `make.py`. One change, one regeneration.

## What still needs Nathan

- The pick, every time. The sheet is for him.
- The hook moment (`--t`) when the case file has no `judge_t`, and the headline
  angle. The transcript check only proves a quote is real, not that it is good.
- Whether a generated background (V1 style, invented room) is acceptable at all
  or the real room is required. Both are shown; nothing here decides it.

## Remaining failure modes

- **Identity is a similarity score, not a guarantee.** A candidate can score
  0.7 and still have a subtly wrong mouth. Always look at 100%.
- **Sub-100 px faces** (wide-shot hearings, three-tile grids) may not carry
  enough for reconstruction; check the score against the baseline printed for
  that hearing.
- **Rate limits / outages** on the subscription stall a run; each variant times
  out at 15 min and is reported FAILED rather than faked.
- **Text drift.** gpt-image-2 renders type well but can drop a period or
  re-case a word. The sheet shows it; the transcript check does not.
- **Glasses on/off.** Boyd wears glasses in some sittings and not others; the
  ref frame decides. Use `--t` from a moment that matches the short.
- **A generic invented room** when no plate is attached; the frame is always
  attached by `make.py` so this only happens if prompts are edited.
