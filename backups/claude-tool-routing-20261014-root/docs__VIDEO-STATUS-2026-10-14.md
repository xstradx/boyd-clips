# Video diagnosis — October 14, 2026

Observed at 03:32 Central. Scope: current non-held Boyd batch. No Claude/Codex vision, generation credits, new renders, uploads, or publishing used. The rejected lawyer-recording video remains held and its assets were not inspected.

## Actual platform state

Read directly from the Texas Trial Tracker Studio content lists through browser DOM text:
`https://studio.youtube.com/channel/UCT5Fde6OzBSFRmxw5mPn2CA/content`.

| Case | Long-form, live Studio | Paired Short, live Studio |
| --- | --- | --- |
| Target | Scheduled October 14; video YlUpaM0uBbA | Public October 13; video 3LtvCXbpXOw |
| Knife | Draft | Draft |
| Backpack | Draft | Draft |
| Shotgun | Draft | Draft |
| Stolen car | Draft | Draft |
| Bunny | Draft | Draft |
| Bathroom | Two drafts with the same title; fixed/censored identity not re-opened | No paired Short in the batch schedule |

Draft status was matched by visible title. Draft rows do not expose video-ID links in the list; retained IDs in SCHEDULE.json are historical upload receipts. Scheduled dates written into an unfinished upload dialog are not live schedules. No visibility or schedule was changed during this investigation.

## Local files and production status

Root independently probed all seven non-held final MP4s. They exist with nonzero bytes, H.264/AAC, 1920×1080, 30 fps, and valid durations. Evidence: `_scratch/video-audit-20261014/media-probes.json`. This proves container/stream metadata only, not full decode, audio accuracy, entertainment, or editorial acceptance. Five corresponding non-held Short files also exist and were probed by the inventory agent.

No FFmpeg, WSL, or Bash render process was running during the live process snapshot. The batch ended October 13 at 14:09 according to `D:/Boyd Clips/thumbfirst/longform_upgrade/batch/STATUS.txt`.

Six single-case `.house-rendered.json` receipts still say `watch.verdict=revise`; their `.failed` receipts say editorial review is required. Final stitched MP4s nevertheless exist. STATE records subsequent editorial decisions to ship several. These decisions were not reconciled into the machine receipts. Queue exit 0 proves the runner ended, not that each video was accepted or scheduled.

Shotgun and bunny finish logs contain `ARC_MEASURED_WITH_FAILURES` and tracebacks. Independent adversarial replay identifies a comparison-representation problem: the current grayscale path reports MAE 4.2–4.4, while consistent decoded representations compare below threshold. Their outcome cards have no color-matrix tags; the producer suggests FFmpeg's BT.601 default, but missing tags do not prove it. Root replay on shotgun measured 4.40 versus 0.95 after normalization; evidence `_scratch/video-audit-20261014/matrix-controls.json`. The earlier claim that matrix metadata or offset tests proved exact frame alignment was too strong. Nearby offsets on static cards also pass and can score slightly better. These numbers establish sampled similarity, not exact temporal alignment or whole-video quality. The checker also silently swallowed decoder failures and forced overlapping-overlay joins to pass. Those are separate validity defects being repaired without relaxing thresholds.

## Why the workflow became expensive

The active API profile still selected Codex vision for house watch-back. Other routes directly constructed Claude vision, bypassing the main backend profile. Repeated watch-back REVISE results, real defects, editorial suggestions, changed plans, and rerenders appear throughout STATUS. Vision verdicts were mixed with render failure and delivery status. A render itself does not consume model tokens.

There is also accumulated MCP infrastructure: 32 editor_iq Python processes and 30 Resolve-helper Python processes in one snapshot. Their private bytes total about 13.3 GiB; working sets total about 0.86 GiB. Sampled CPU activity was zero and about 15 GiB physical RAM remained free. This is process accumulation, not proof it caused render slowness. No processes were stopped. The editor_iq capabilities call stalled and was canceled; it is not a verified working replacement.

## Simpler operating route

Use existing process/receipt checks for job state; ffprobe for file metadata; bounded FFmpeg decode and filters for corruption, silence, black, freeze, and loudness; ASS/transcript/timeline parsing for caption wording and source order; OpenCV/local OCR for specific crop, layout, and burned-in text questions; browser DOM text for Studio state. FFmpeg 8.0.1, OpenCV, RapidOCR, Tesseract, faster-whisper, and Windows OCR are installed. Desktop Commander and Windows MCP were not exposed in this session.

Reuse existing checkers (`scripts/gate/checks.py`, `scripts/verify_render.py`, `scripts/caption_probe.py`, `tools/house_opening_review.py`) when their measured property is relevant. Do not build a second framework to duplicate them. Subjective visual quality and entertainment remain unreviewed by these measurements.

The no-vision repair is implemented: a global config policy blocks Claude/Codex image transport, direct and cached backends obey it, house/Short watches stop before sampling and record unresolved review, and packaging writers use existing bounded text proposals. Skipped review does not trigger a Short rerender. Root inspected actual diffs, verified all 12 baseline backup hashes, and ran 81 decisive tests, all passing; the worker's broader affected suite reports 366 passing. No real model calls were used for tests. Text editorial models and local measurements remain usable. No automatic rerender is justified merely because model vision was disabled.

Remaining thumbnail limitation: existing paid generation precedes its now-blocked model face gate. That route needs preflight or a local/manual review path before the next approved spend. No new thumbnail generation was started. Platform drafts remain drafts; this investigation did not authorize or perform publication.
