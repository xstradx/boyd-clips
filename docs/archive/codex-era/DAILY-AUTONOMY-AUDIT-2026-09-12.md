# Boyd daily production: completed audit and staged implementation plan

Audited September 12, 2026. Scope: existing production pipeline, saved outputs, local tooling, and competitor research. This document separates code evidence, saved-media checks, editorial judgment, and platform proof. It does not authorize publishing or a large production build.

## Decision

Extend the existing pipeline. Keep BOYD_EDITORIAL_V2, the chronological long-form renderer and cap-fit protections, SHORTS_EDITOR_V2, caption/layout checks, the reaction library, and the new Producer Brain/Shorts Brain contracts. The main problem is that these parts do not yet form one reliable daily editorial and delivery process.

The first implementation stage should establish a trustworthy local candidate/review bundle: one shared case boundary, one global daily selection, complete packaging, and enforced readiness. Upload and scheduling work follows that foundation.

Use GPT-5.6 Sol through Codex for editorial reasoning. Do not silently fall back to Claude or Astra. No Astra inference is needed for the next implementation stage. Thumbnail image generation is a separate tool cost, even when Sol orchestrates it.

## 1. Current authority and operating state

Current user instructions take precedence. Repository authority is the newest `STATE.md` entry, `PROJECT_SOURCE_OF_TRUTH.md`, `spec/SPEC.md`, then `spec/SAFETY_RULES.md`. Historical comments about unrestricted spending, Claude, fixed creative templates, or repeat-hearing support do not override the present request.

- `autonomy.mode` remains `manual`; YouTube API audit flag remains false. No platform change was made during this audit.
- The read-only database inventory contained 1,701 dockets, 853 case rows, 62 rendered clip rows, zero recorded publications, and one rejected ledger entry. Zero local publication rows is not a claim about the live channel.
- Of the dockets, 1,651 were transcribed, 43 analyzed, three discovered, one complete, and three without an eligible case.
- No matching installed daily Windows task was found. `run_daily.ps1` exists, but an unattended daily run has not been demonstrated.
- Producer Brain and nested Shorts Brain are deliberately isolated review contracts. They are not connected to the daily production route.

## 2. What works, with limits

| Component | Current evidence | Limit |
|---|---|---|
| Ingest and transcripts | Court stream discovery; cached transcripts; automatic captions then local Whisper fallback | Daily selection does not start from competitors or fall back to the archive |
| Editorial scoring | Versioned BOYD_EDITORIAL_V2 scoring, deterministic weighted score, MAKE/HOLD/SKIP thresholds, source-time grounding | Scores individual extracted cases before recalled windows are merged |
| Long-form editing | Same-cause window merge; ordered segments; silence removal; protected setup, payoff and ending; cap-fit refusal | Fixed protected windows cannot establish that every substantive argument survives |
| Short editing | Existing V2 planner, source binding, chronology/continuity checks, vertical layout, captions, audio and CTA machinery | Daily Short can receive a narrower source case than the long-form |
| Producer/Shorts Brain | Backend-neutral request and validation contracts; source-backed decisions; three packaging concepts; intro/context/end-CTA plans | Not integrated with daily planning or rendering |
| Thumbnails | Direct image route, legacy local compositor, reaction library and identity/color checks | Three accepted concepts and the final publication selection are not enforced |
| Delivery | Long-form first, Short description link, some file checks, API audit refusal, recorded publication uniqueness | Approval/QC boundary, partial recovery and crash reconciliation are incomplete |

Saved-media audit: 31 manifests reference existing non-empty long-form files; 30 reference Short files; five explicitly bind a thumbnail. Six manifests declare `candidate`; 25 omit a status. Twenty-seven expected output bindings are absent or unresolved, mostly legacy thumbnail declarations. Some corresponding legacy image files exist; this is not a count of missing physical assets.

Four videos from Rodriguez and Alonzo were freshly probed: long-form H.264/AAC at 1920×1080/30 fps; Shorts H.264/AAC at 1080×1920/30 fps. Both sampled Shorts passed a full decode. Sampled contact sheets show readable captions and usable framing. This does not prove full dialogue accuracy, entertainment quality, all 31 packages, or a ready-to-post backlog.

The two sampled long-form files average roughly 1.49 and 1.84 Mb/s including audio; Shorts roughly 5.40 and 6.80 Mb/s. Bitrate alone cannot determine visual quality. Record source quality and compare a short encode sample before adopting a higher-quality preset. The audited Garcia original tops out at 720p/30 fps; rendering 1080p or raising bitrate cannot recover missing original detail.

## 3. Confirmed blockers, in priority order

1. **Publication is not a trustworthy approval boundary.** A local fake-publisher probe accepted invalid non-empty MP4 bytes with no manifest or editorial approval. Assisted mode can call publication immediately after production. Auto promotion readiness is displayed but not enforced. Keep manual mode until the boundary is fixed.
2. **Partial upload cannot resume.** If long-form succeeds and the Short fails, a pair-wide duplicate guard blocks the retry. A second fake run made no upload attempt. There is also a crash window after remote success and before the result is recorded.
3. **Long-form and Short do not share one canonical story.** Long-form/package expand same-cause windows; the Short receives the original extracted case. Later recalled outcomes may be unavailable to Short planning and earlier scoring. The Garcia source checked in this audit contains its outcome; it is not a reproduced instance of that general defect.
4. **One daily pair is not enforced.** A two-docket local probe with a limit of one produced two selections. The limit is applied inside each docket loop. There is no global candidate comparison or archive fallback when discovery is empty.
5. **Thumbnail generation and publication disagree.** Direct generation accepts A without requiring accepted A/B/C. Publication ignores that selected path and looks for sibling `thumbnail_quote.jpg`, which may be missing or stale. Two inspected sets change composition but repeat the same quote across A/B/C; that is not three distinct psychological hooks.
6. **Approval and completion records can mislead.** Repeated approval commands can inflate the 30-success threshold; approval can be recorded before checking for clips. CLI exit zero can accompany incomplete delivery. Docket completion and successful publication are conflated.
7. **Run ownership and durable queues are missing.** There is no process lock, independent delivery queue, or reliable remote reconciliation after a crash. The scheduled wrapper also upgrades a dependency on every run, making unattended behavior less reproducible.
8. **Review mode and cost controls are incomplete.** The current dry-run route can call analysis before its no-render guard. Manual mode can render images. There is no enforced per-run model/image allowance or consolidated cost ledger.

Detailed code locations and local reproductions: [source audit](../.unlazy/audit-completion-2026-09-12/source-audit.md), [delivery audit](../.unlazy/audit-completion-2026-09-12/delivery-audit.md).

## 4. Small repairs made during this audit

- Caption cut positions now cross the caption API as original source-word indices. A focused daily-handoff regression failed before the correction and passes after it. Independent wrong-index/correct-index controls verify why the change is necessary.
- Added an authenticated Codex CLI analysis backend and explicitly pinned analysis and thumbnail orchestration to `gpt-5.6-sol`, medium effort. Analysis defaults to one attempt, with no automatic Claude/Astra fallback. Doctor checks Codex login. The prior configuration is backed up; explicit legacy routing remains available for rollback. [Migration evidence](../.unlazy/audit-completion-2026-09-12/sol-evidence.md) records command isolation and failure checks. Mocked tests are not a live model-production benchmark.

## 5. Reuse, duplication and retirement

- Reuse Producer Brain and nested Shorts Brain rather than creating another editorial agent/schema. Integrate the existing material adapter after source windows are resolved and before final packaging/edits.
- Keep one active Short planner. Legacy/manual timeline and renderer helpers remain available for reproduction until parity is proven; do not treat every script as an equally supported production route.
- Keep direct thumbnails as the configured route and the compositor as an explicit fallback. Preserve useful reaction assets and approved cutouts. Raw harvested reactions are not automatically approved library entries.
- The active analyzer packaging schema returns one title and quote. The separate Producer Brain defines three pairs. Connect these contracts; avoid adding a third packaging format.
- `tools/verify_thumb_metrics.py` references a missing historical Claude temporary fixture directory. Restore versioned known-good/known-bad fixtures before treating that check as valid. Identity self-tests rebuild a shared reference file and require approved crops; they are not harmless read-only checks.
- Legacy Claude backends can remain for explicit rollback compatibility; they must not be selected by the current production configuration or used as automatic fallback. Remove them only in a separately verified cleanup.
- Keep unrelated Texas Case Scout work isolated. Three pre-existing test failures concern its configuration version/capability contract; they are not Boyd production regressions and were not repaired here.

## 6. Target daily architecture

1. **Discover and index:** check selected competitor channels and the original court feed. Cache metadata and transcripts. Reuse existing archive cases.
2. **Resolve the original:** bind competitor video to original court video, cause/internal identity, ordered source windows, matching evidence and confidence. Hold ambiguous matches. Use the original source for edits.
3. **Cheap screening:** deterministic completeness, duplicates, duration, source quality and transcript signals; optionally a measured small local classifier. No frontier call for obvious rejects.
4. **Global editorial selection:** collect all viable new/archive candidates, merge story windows first, use existing editorial scoring and Sol Producer Brain for the shortlist, then choose one daily case or HOLD/SKIP. A weak day draws from the accepted backlog.
5. **One story, two edits:** long-form keeps chronology and substantive arguments; Shorts Brain chooses a truthful payoff-first sequence from the same canonical case. Existing renderers execute the approved plans.
6. **Three packaging pairs:** each has a distinct title, thumbnail concept and reason the pair works. Validate names, quotes, identity, phone readability and factual implications. Record generation and acceptance per concept.
7. **Targeted QC and repair:** verify the failing component and retry only that component within an explicit allowance. Store source/edit/output hashes and all decisions.
8. **Ready queue and delivery:** immutable reviewed package, explicit selected thumbnail, separate per-asset delivery state, draft upload, reconciliation, then scheduling only at the authorized maturity level.
9. **Results:** join later first-party performance to exact packaging revisions; assess watch time, retention and satisfaction alongside CTR.

## 7. Model/tool routing and usage

| Work | Preferred tool | Rule |
|---|---|---|
| Metadata, deduplication, source formats, indexing, manifests, render/QC measurements | Deterministic Python/SQLite/FFmpeg | Cache results; bound scan sizes |
| Transcript acquisition | Existing captions, then local Whisper | Reuse cached transcripts; audio-check decisive quotes |
| Rough overnight classification | Optional small local Ollama model | Benchmark first; do not load a model just because it is installed |
| Final shortlist, story interpretation, three packaging ideas, difficult editorial QC | GPT-5.6 Sol via Codex | Explicit model, bounded calls, no silent escalation |
| Thumbnails | Real frames/library first; image tool when authorized | Separate image allowance; Sol orchestration does not make image generation free |
| Exceptional unresolved reasoning | Astra only if specifically justified and approved | Not required for the next code stage |

The machine has an RTX 5080 with about 16 GB VRAM. Installed model files around 18–22 GB should not be assumed to fit wholly in VRAM or run efficiently overnight. No local inference benchmark was run. Caption caching, smaller transcript windows, score batching and deterministic QC already save work; preserve them.

The missing budget layer should record stage, model/tool, prompt/input hashes, input/output usage when available, attempts and image count. Stop before crossing the configured allowance. Subscription usage and image cost should not be presented as a made-up dollar estimate.

## 8. Minimum V1 changes and acceptance tests

| Stage | Smallest useful change | Proof before advancing |
|---|---|---|
| 1: Trustworthy local bundle | Shared ordered story windows; global winner; real plan-only/review boundary; immutable manifest and explicit thumbnail selection | Recalled-payoff fixture; two dockets produce one best choice; no-new-docket archive fallback; plan-only performs zero model/render/upload calls unless explicitly allowed |
| 2: Editorial/package integration | Wire existing Producer/Shorts Brain; three paired hooks; enforce accepted A/B/C; targeted repair allowances; best-source evidence | MAKE/HOLD/SKIP fixtures; long-form and Short bound to same story; distinct pair validation; missing/stale concept rejection; recorded format/fallback |
| 3: Professional presentation | Flexible branded factual intro; optional paused context interlude; safe CTA placement; preserve clean courtroom audio | One approved sample proves no narration over arguments, no face/caption collision, accurate quotes and complete ending |
| 4: Autonomous private drafts | Per-asset delivery state, approval and QC enforcement, idempotent resume, crash reconciliation, nonzero failed-run exit, process lock, ready backlog | Inject LF-success/Short-failure and crashes; retry missing assets only; invalid/unapproved/stale bundles never reach uploader; private status verified |
| 5: Scheduled daily operation | Install one scheduler only after rehearsal; enforce distinct accepted-run promotion; backlog depletion handling | Several observed complete review runs, then an explicitly approved private draft trial; public scheduling remains separately gated |
| 6: Learning | Import first-party analytics and A/B results keyed to exact assets | Historical revision join, unavailable metrics left unknown, retention/watch-time guard against CTR-only choices |

Stages 1 and 2 are the next substantive build. They can use Sol and local tests; Astra and media generation are unnecessary. The later sample render/image work needs its own bounded approval under the user's initial usage rule. No scheduler or recurring automation was installed during the audit.

## 9. Remaining requested features

Competitor-first scouting, a completed backlog, multi-appearance stories, documentary intros, paused context interludes, three distinct packaging tests, case-specific upload tags, stronger manifest enforcement, draft scheduling and performance learning all remain in the staged plan. None is silently dropped.

Multi-appearance support currently only changes a tie-break; it does not concatenate different hearings. Treat it as a separate ordered candidate type. Current upload tags come from static configuration; add factual case-specific terms after preserving useful channel tags. A rendered CTA does not create YouTube's related-video link or end screen; those require separate platform verification.

Competitor research is saved in the linked notes below: American Justice Files, Court of Justice and Boyd's Bench are the useful current daily comparison set; Court Trials TV Network is a mixed-judge supplement. Track age-adjusted typical views and regular posting, not isolated viral hits. Borrow story selection and packaging hypotheses, then verify original facts and build the channel's own edit. Public competitor views do not reveal their CTR or retention.

## 10. Verification and exact next action

Parent verification reproduced the source-selection and delivery defects with local fakes, including a missing-media rejection control. Caption regression and Producer Brain tests passed. The original Producer Brain oracle and batch diversity checks passed. Saved artifact probing and two complete Short decodes passed.

Final parent test command:

```text
python -m pytest tests -q --ignore=tests/test_local_section_cut.py -k 'not test_render_punch_graph_is_fixed_50_50_and_parses' -p no:cacheprovider --tb=no
```

Result: **357 passed, three failed, one deselected in 9.21 seconds**. The separate local-section render file and one named render test were intentionally excluded to honor this audit's no-new-render scope. All three failures already existed before the repairs and remain confined to `tests/texas_case_scout`: `test_cli_import_and_legacy_config_research_gate`, `test_packaged_defaults_are_versioned_offline_and_side_effect_free`, and `test_invalid_config_rejected[config_version-4]`. The overall repository suite is therefore not green.

The new Sol backend has 11 passing mocked tests. Its focused compatibility run passed 170 tests with one render test excluded. The caption repair plus Producer Brain subset passed 15 tests. `boyd doctor` freshly reports Codex CLI and account login available, manual mode, and YouTube unconfigured; environment readiness does not establish production readiness. Changed-file whitespace checks passed. Hash comparison against 85 initial files found no changes outside the intended production/config/documentation paths and `STATE.md`; an independently updated Shorts Brain state entry was preserved.

No full production run, model inference, image generation, new video render, upload, scheduling or public publishing was performed by this audit. These results establish the audit findings and bounded repairs, not unattended editorial quality.

Next action: approve the bounded Stage 1/2 implementation using Sol and local checks. Preserve manual mode while shared-source selection, package completeness and readiness become enforceable. This is the first larger build gate from the user's original brief; the audit itself is complete.

## Evidence index

- [Source/editorial findings](../.unlazy/audit-completion-2026-09-12/source-audit.md)
- [Delivery findings](../.unlazy/audit-completion-2026-09-12/delivery-audit.md)
- [Caption repair evidence](../.unlazy/audit-completion-2026-09-12/caption-evidence.md)
- [Sol migration evidence](../.unlazy/audit-completion-2026-09-12/sol-evidence.md)
- [Saved artifact measurements](../.unlazy/audit-completion-2026-09-12/saved-artifact-evidence.json)
- [Competitor research](<C:/Users/natha/OneDrive/Documents/ChatGPT/New project/Boyd-daily-channels-and-packaging-notes.md>)
- [Competitor thumbnail comparison](<C:/Users/natha/OneDrive/Documents/ChatGPT/New project/boyd-channel-packaging-2026-09-12/thumbnail-comparison.jpg>)
