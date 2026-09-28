# PRODUCER BRAIN V1 — FOUR-HEARING REVIEW

## Result

Producer Brain passes this editorial-choice test. Across four cached hearings, GPT-5.6 Sol made two `MAKE` decisions, one `HOLD`, and one `SKIP`. It did not treat the existing selector decision as an order: the Garcia hearing entered as a high-scoring `MAKE`, but Sol held it because the authorized source window ends before the answer and sentence.

The revised intro instruction also produced materially more spoken, story-led writing. The four samples lead with human conflict, use only the facts needed to understand the hearing, and end on an unresolved question or pressure point. They no longer open like docket summaries.

This is enough evidence to trust Producer Brain as a review-gated input to the future intro/narration layer. It is not evidence for automatic production. Cold-open boundaries and garbled legal terms still need an audio check before editing or narration.

The same plans now also prove a separate Shorts judgment without creating a
duplicate editor. `SHORTS_BRAIN_V1` chooses whether the hearing contains a
truthful 15–59 second mini-story and hands source ranges to the existing
`SHORTS_EDITOR_V2` for later technical work. It is not wired into production.

## Decisions

| Hearing | Type | Decision | Editorial judgment |
| --- | --- | --- | --- |
| Sumi mental-health plea | Plea | `MAKE` | A routine plea changes when Boyd finds a mental-health warning and tests whether ordinary probation is enough. The sentence lands first; specialty-court placement stays conditional. |
| Garcia officer sentencing | Sentencing | `HOLD` | Strong accusation-versus-family-pressure story, but the selected footage ends mid-answer before the final choice and sentence. Sol refused to invent or reach past the authorized boundary. |
| Castro cruise/trial conflict | Motion hearing | `MAKE` | The lawyer's Saturday cruise supplies the hook, but the plan preserves the serious manslaughter-trial stakes and his client-centered explanation. It does not turn the silent accused into the speaker. |
| Reyes continuance | Sentencing | `SKIP` | The victim-family deposition request is unusual, but the hearing produces only a request for a firm date. It ends before the date, continuance ruling, deposition, or sentence. Curiosity exists; payoff does not. |

## Shorts Brain decisions

| Hearing | Short decision | Planned kept time | Editorial judgment |
| --- | --- | ---: | --- |
| Original Alonzo review | `MAKE` | 45.1s | The explanation, Boyd's three-part compliance audit, and the changed conditions form a complete excuse-to-consequence mini-story. |
| Sumi mental-health plea | `MAKE` | 57.0s | The routine plea changes around diagnosis, medication, and whether ordinary probation offers enough structure. Medical claims and specialty-court placement remain qualified. |
| Castro cruise/trial conflict | `HOLD` | 130.0s | The story is strong, but the current eight-range outline is more than twice the 59-second ceiling. It needs an audio-checked compression pass that preserves both the scheduling conflict and counsel's client-centered concern. |
| Garcia officer sentencing | `HOLD` | 36.6s | The confrontation fits, but the authorized source ends as the defendant begins answering and before the sentence. Holding avoids another question-without-answer Short. |
| Reyes continuance | `MAKE` | 31.4s | Although the long-form plan is `SKIP`, Boyd's demand for a firm date and refusal to rule yet make a complete, modest procedural Short. It cannot imply the continuance was granted or denied. |

These independent results are the useful proof: a strong long-form hearing can
still produce an overlong Short `HOLD`, while a weak long-form hearing can still
contain a complete Short. The Castro duration gate also caught a concrete flaw
in the earlier outline instead of passing it downstream.

## Voice samples

### Sumi

> Everything looked settled. She had pleaded no contest, and the deal was built to keep a six-year prison sentence suspended while she served probation. Then Judge Boyd reached one line in the report: the defendant had been hearing voices. What looked like a routine plea had become a harder question—was ordinary probation enough, or did she need something more structured?

### Garcia

> He had supervised cadets inside the Bexar County Jail. Now he was asking Judge Boyd to spare him a conviction after pleading guilty to tampering with a government record. Prosecutors said at least five people accused him of tasing them without consent. With a new baby at home and a wedding ahead, his reason for staying out of jail was about to collide with what prosecutors said happened to those cadets.

### Castro

> One lawyer had two clocks running: a manslaughter trial and a Saturday cruise he'd already paid for. A man's future was on the line, and the lawyer said the case was too big to rush. Judge Boyd had already heard about the vacation. The question was simple: would the trial move, or would everyone be back in court on Saturday?

### Reyes

> Sentencing was supposed to be next. But his lawyer said the victim's family needed him first—for a deposition in their wrongful-death case against the bar. Even the State agreed to give them more time. Judge Boyd had one problem: no one could tell her exactly when the deposition would happen.

## What the test proved

- Story selection: Sol found a different central engine in each hearing instead of summarizing every dramatic fact.
- Restraint: allegations, self-reported medical information, and incomplete outcomes remain attributed or explicitly uncertain.
- Context control: the intros exclude details that belong to later turns or do not change the viewer's understanding.
- Payoff discipline: one promising case was held for missing source completion; one was skipped because the footage never resolves its premise.
- Package honesty: the Reyes thumbnail hypotheses all score below 80 rather than manufacturing stronger emotion from neutral frames.

## Remaining limits

- Listen to every proposed cold-open boundary before an edit.
- Confirm garbled charge, program, and legal terms against audio or a reliable record before narration.
- Extend the Garcia source boundary before reconsidering `MAKE`.
- Thumbnail scores are editorial estimates, not performance evidence.
- A `MAKE` is an editorial handoff, not proof of caption quality, audio quality,
  reframing, render integrity, or viewer retention.

## Long-form CTA decisions

- Sumi and Castro: `USE`, but only after the complete payoff, 0.75 seconds of breathing room, then a seven-second next-case end-screen window.
- Garcia: `NO_CTA` because the authorized source ends before the sentencing choice.
- Reyes: `NO_CTA` because the rejected hearing never supplies a ruling or sentence.
- The original Alonzo review also uses the same payoff-safe seven-second plan.

The spoken default is “For another Judge Boyd hearing, watch the next case on screen.” The future editor must select and verify the actual related video. The rendered file and YouTube's clickable end-screen configuration remain separate later steps.

## Local Short review renders — 2026-09-12

The three `MAKE` decisions are now watchable through the existing
`SHORTS_EDITOR_V2` presentation stack. This is downstream review evidence, not
automatic pipeline integration or publishing approval.

| Short | Rendered duration | Current evidence |
| --- | ---: | --- |
| Alonzo | 46.44s | Existing authored render reverified against the current source/order, caption, format, loudness, and duration checks. |
| Sumi | 57.14s | New local render. The first frame-safe pass expanded to 60.09s and was refused; the redundant payoff lead-in was removed without dropping the conditional acceptance language. |
| Reyes | 34.63s | New local render. Four garbled auto-caption tokens were corrected one-for-one from a local large-v3-turbo review transcript with their original source times and evidence retained in the cut sheet/build record. |

All three pass 18 local checks: full decode, 1080×1920 canvas, 30 fps,
AAC audio, duration/plan agreement, loudness, true peak, black-frame edges,
reviewed caption corrections, transcript order, caption/source order, ASS
presence, cut boundaries, and same-case range bounds. Contact-sheet layout
inspection also passed. The user still needs to watch them end to end and make
the final editorial call.

No thumbnail render, image generation, live research, upload, publishing,
Studio mutation, or paid external service was used.
