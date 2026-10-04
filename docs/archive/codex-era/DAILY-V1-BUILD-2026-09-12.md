# Boyd Daily V1 build record — 2026-09-12

## Result

The repository now has one bounded daily path for a local review bundle:

1. Inspect at most six recent clips from the three proven daily competitor
   feeds. Read metadata and captions only.
2. Resolve useful competitor clips to exact phrase overlap in an original Judge
   Boyd court transcript. Competitor media is never used in the edit.
3. Rank all eligible new cases and unproduced bank cases together. Produce at
   most one best case; fall through after technical failure and skip honest
   editorial holds.
4. Expand recalled same-cause sittings into one ordered story. Give that same
   story to Producer Brain, the long-form editor, Shorts Brain, and packaging.
5. Use one bounded GPT-5.6 Sol Producer Brain call to require a complete
   long-form story, a complete same-case Short, and three distinct A/B/C
   title-thumbnail pairs. The existing editors perform the technical cut,
   caption, framing, audio, and visual QC work.
6. Accept a candidate only when the long-form, Short, all three direct thumbnail
   candidates, safety evidence, source case, and QC results agree. Stamp exact
   paths and SHA-256 hashes.
7. `boyd approve <case_key> --concept A|B|C` selects one title and its paired
   thumbnail and binds that approval to the exact artifact hash. Delivery can
   resume missing assets/platforms without re-uploading a recorded success.

## Hard limits

| Resource | Limit | Behavior at limit |
|---|---:|---|
| Complete daily output | 1 long-form + 1 same-case Short | Remaining cases stay banked |
| Competitor leads | 6 per run, 4 inspected per channel | Scan stops at the bound |
| GPT-5.6 Sol sessions | 20 total, including thumbnail retries | Run reserves enough for a complete bundle and fails before an extra session |
| Sol attempts | 1 per call | No silent paid retry |
| Generated thumbnail images | 9 per run | Another A/B/C set cannot start with fewer than 3 left |

Run records under `logs/daily-runs/` contain the candidate order, matched lead,
output paths, failures, analysis/Producer stage-model-prompt-input hashes,
thumbnail Sol-session count, and reported image count. Token use and cost remain
null because the current CLI route does not return measured values; the system
does not invent them.

## Competitor evidence used

The bounded feeds are AmericanJusticeFiles, Court Of Justice, and Boyd's Bench.
The supporting channel cadence, view medians, title patterns, thumbnail patterns,
and visible metadata/tag findings are in
`C:/Users/natha/OneDrive/Documents/ChatGPT/New project/Boyd-daily-channels-and-packaging-notes.md`.

The reusable patterns are defendant-centered real courtroom frames, short
high-contrast conflict text where the frame needs it, and titles that lead with
the behavior or consequence. The build keeps every claim tied to the original
court transcript and derives case-specific tags from the selected story. It
does not copy competitor video or fabricate a reaction. The original court
stream remains the quality ceiling; extra bitrate preserves available detail
but cannot restore detail missing from the source.

## Tomorrow behavior

`run_daily.ps1` holds a machine-wide single-run lock, runs the environment
doctor, executes one daily attempt, writes logs, and exits nonzero on a technical
failure or exhausted budget. A weak case or evidence-based Producer/Shorts Brain
hold is a clean no-output day. The driver no longer upgrades dependencies during
the run.

Three fresh live Sol day-equivalent rehearsals completed on 2026-09-12. Every
case produced a long-form, same-case Short, and complete direct A/B/C thumbnail
set, and all three manifests passed the posting-readiness validator. The run
also exposed and fixed live-only response-schema, evidence-timing, final-hearing
boundary, payoff-first Short ordering, and thumbnail-retry defects.

One efficiency limit remains measured: a recalled hearing with 11.5 minutes of
usable material across two sittings fetched the full 68.8-minute span between
them and took about 38 minutes. The finished bundle passed correctness and
readiness checks, but sparse multi-window retrieval is not implemented.

No upload or Studio mutation was run. New source captions can still be absent,
and Producer Brain may honestly return HOLD/SKIP on a future day.

Codex automation `boyd-daily-production` is active daily at 19:40
America/Chicago on the saved `boyd-clips` project. It runs the guarded driver,
validates any candidate, and reports its exact paths. It preserves manual mode
and does not approve packaging or upload.

`autonomy.mode` is still `manual` and `publish.youtube.api_audited` is still
false. A successful run therefore creates a review folder and does not upload
or public-post. Public delivery requires selection of an exact A/B/C pair and
working platform authorization. The live rehearsal requirement is now
satisfied.
