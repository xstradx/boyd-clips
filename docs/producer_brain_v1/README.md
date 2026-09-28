# PRODUCER BRAIN V1

This is a review-gated pre-edit editorial layer. It converts one hearing already
resolved by the existing pipeline into evidence-scoped case material, accepts a
structured editorial plan, checks that plan against the cached transcript, and
renders the 17-section producer report.

## Architecture

`src/boydclips/producer_brain.py` has four bounded responsibilities:

1. `material_from_pipeline` adapts existing case, metadata, transcript, inspected
   frame, and optional public-record values without taking ownership from the
   current pipeline.
2. `prepare_request` creates a backend-neutral prompt/schema payload containing
   only the selected hearing. It never constructs or calls a model backend.
3. `validate_plan` enforces transcript/public-record provenance, long-form
   chronology, the 5–12 second cold-open range, title anonymity, package shape,
   same-hearing thumbnail frames, thumbnail score arithmetic, the nested
   `SHORTS_BRAIN_V1` decision and duration guards, and a payoff-safe long-form
   end-CTA decision.
4. `render_report` deterministically renders the required review document from a
   plan that has passed validation.

The daily seam is in `Pipeline.produce` after the selected same-case windows and
transcript are resolved. `Analyzer.producer_plan` makes one bounded Sol call,
this pure module validates the response, and the existing render/thumbnail
paths consume the validated plan. The daily run remains manual and review-gated.

## Review artifacts

- `real_case_input.json` — immutable local evidence manifest for the reviewed
  hearing, including transcript digest and same-hearing frame references.
- `real_case_plan.json` — structured Producer Brain decision record.
- `REAL_CASE_REPORT.md` — deterministic human-readable rendering of that plan.

The four-hearing evaluation is under `batch_2/`. `BATCH_REVIEW.md` compares two
`MAKE` decisions, one source-completeness `HOLD`, and one missing-payoff `SKIP`.
Each case directory contains its own evidence manifest, validated plan, report,
and inspected same-hearing frames.

Run the local oracle with:

```powershell
python tools/verify_producer_brain_v1.py
python tools/verify_producer_brain_v1.py --self-test
python tools/verify_producer_brain_batch_v1.py docs/producer_brain_v1/batch_2 --check-diversity --self-test
```

Both commands are offline. They do not render media, generate images, call a
paid service, or publish anything.

## Shorts Brain V1

Producer Brain now contains a versioned `SHORTS_BRAIN_V1` editorial handoff in
`short_plan`. It is not a second model or a replacement for the existing
`SHORTS_EDITOR_V2` implementation:

`PRODUCER_BRAIN_V1 case story → SHORTS_BRAIN_V1 decision and source sequence → SHORTS_EDITOR_V2 technical planning/rendering`

The nested brain independently returns `MAKE`, `HOLD`, or `SKIP`. A `MAKE` must
describe a complete 15–59 second mini-story using at least two unique,
chronological transcript ranges. `HOLD` preserves a promising idea when the
authorized source is incomplete or the current outline cannot fit honestly.
`SKIP` refuses footage with no truthful Short-sized setup, turn, and payoff.
Separated ranges require explicit chronology and causality protection.

This layer searches and judges only the evidence supplied in the selected
hearing. It does not diarize, caption, reframe, mix audio, or render video.
Those technical responsibilities remain with `SHORTS_EDITOR_V2`.

## Long-form end CTA

Every plan now includes a text-only `longform_end_cta` decision. A usable CTA
must begin after the verified payoff, preserve 0.5–1.5 seconds of breathing
room, reserve a 5–8 second end-screen window, use one related-video instruction,
and keep copy concise. `HOLD` and `SKIP` plans must return `NO_CTA`. The report
does not append video, build motion graphics, select a live YouTube target, or
configure clickable end-screen elements.
