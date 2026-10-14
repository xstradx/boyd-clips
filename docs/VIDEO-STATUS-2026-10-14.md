# Video diagnosis and repairs — October 14, 2026

The parallel team independently challenged the media checks, completion status, generation routes and creative assumptions. Peer review found additional defects, which were repaired and retested. Root inspected live changes, verified actual baseline backups, ran affected checks, and assembled one separate local candidate. No Claude/Codex vision, paid generation, upload or publication was used. The held lawyer-recording video and its assets remain untouched.

## Observed platform state

At **03:32 Central**, Studio content lists were read through browser DOM text at https://studio.youtube.com/channel/UCT5Fde6OzBSFRmxw5mPn2CA/content. These observations were not refreshed after the local repairs.

| Case | Long-form | Paired Short |
| --- | --- | --- |
| Target | Scheduled October 14; YlUpaM0uBbA | Public October 13; 3LtvCXbpXOw |
| Knife | Draft | Draft |
| Backpack | Draft | Draft |
| Shotgun | Draft | Draft |
| Stolen car | Draft | Draft |
| Bunny | Draft | Draft |
| Bathroom | Two drafts with the same title; fixed/censored identity not reopened | No paired Short in the batch schedule |

Drafts were matched by visible title; rows did not expose draft IDs. Retained SCHEDULE.json IDs are historical upload receipts. Dates in unfinished dialogs are not schedules. No visibility or schedule was changed. Local SCHEDULE.json was corrected while preserving prior status strings.

## Existing media and receipts

Root fully decoded all seven non-held long-forms and five paired Shorts with mandatory video/audio streams and strict error handling. **All 12 passed**, with stable files and recorded SHA256 hashes. A deliberately truncated MP4 failed the same decoder control. Evidence: `_scratch/video-audit-20261014/full-decodes.json` and `decode-negative-control.json`. This establishes integrity, not captions, entertainment, phone delivery or publication.

Six body renders match their current plan fingerprints, words and per-case provenance (`root-source-provenance.json`). Original assembled finals lack their complete original input hashes; current hashes cannot retroactively prove historical assembly.

Root reconciled six watch-only failures to **candidate / not_reviewed / assembly_binding=unknown / technical_status=NOT_REVERIFIED**, with actual-file backups. Original video hashes are unchanged. Old AI opinions and failure receipts remain recoverable history. These candidates are not accepted reuse, and neither queue nor direct calls automatically remake them. Evidence: `legacy-reconciliation.json`, `root-status-verification.json`, and `backups/legacy-review-pending-20261014-root/MANIFEST.json`. Bathroom is outside this six-case queue reconciliation.

## Repairs

- **Model routes:** shared, direct and cached Claude/Codex image transports block before sampling, staging or retries. Text planning remains available. Missing review is pending, never approval or an automatic rerender.
- **Media checks:** decode failures, missing mandatory frames/streams, malformed or truncated audio and missing loudness summaries fail explicitly. Valid silence, declared absent source audio and known EOF handles remain supported.
- **Join comparisons:** consistent representations retain the MAE threshold of 4.0. Live card comparisons measure 1.098–1.170. Untagged cards require explicit assumptions; static sampled similarity does not establish exact matrix history or temporal alignment. Unsupported overlay comparisons remain unknown.
- **Reuse:** new receipts bind actual final bytes, the original arc recipe and every distinct declared media/audio/overlay/stamp/sidecar/records input. Inputs are captured before assembly and checked afterward. Same-path changed bytes, missing inputs and omitted hashes fail controls. Legacy hashes stay unknown.
- **Generation and artwork:** prohibited Codex sessions stop before spending. Unknown face review never drives retries or claims likeness. Accepted covers and review bindings survive new generation; separate candidates promote only after explicit exact-byte review. Actual image decoding rejects truncated JPEGs; free-form support contents remain unverified.
- **Creative judgment:** Nathan's any-speaker choice now reaches actual hook checks and fallbacks, preserving whole thoughts, identity, context and order. A/B/C proposals use distinct source promises rather than fixed slot roles. Advisory critics default off. Scores no longer imply publishing or virality.

## Real assembly proof

Root stitched the existing knife recipe into a separate `fresh-candidate/knife-candidate.mp4`: **415.633 seconds, −14.0 LUFS, −2.9 dBTP**, scoped technical PASS, seven bound inputs and a complete successful video/audio decode. Root validated the live provenance API. Evidence: `_scratch/video-audit-20261014/fresh-candidate/verification.json`. The production original remains unchanged. This proves local assembly, not entertainment or approval to replace it.

## Claude and reference learning

The [Matt The Method brief](reference/MATT-METHOD-2026-10-14.md) records the viewer question, immediate context and real payoff. Creator anecdotes, posting prescriptions and algorithm guarantees did not become rules.

The third reference teaches independent code-driven motion assets and precise revisions. Claude's global entry now explicitly loads the Boyd project, and the shared brief feeds the actual house, Short and packaging text prompts. [VIDEO-TOOLS.md](VIDEO-TOOLS.md) selects FFmpeg for ordinary edits/cards, existing Remotion for reusable compositions, and a bounded local HyperFrames route for richer explanatory assets. The production SDK cannot load Claude Code plugins. Claude/Codex image interpretation stays disabled.

The actual `tools/motion_asset.py` route is implemented with a durable ignored runtime, pinned HyperFrames and dedicated headless browser. Root ran it, verified all 90 RGBA frames of a three-second transparent moving asset, checked its source/output hashes and confirmed no owned runtime processes remained. Existing outputs are preserved; timeout cleanup targets only the job's own tree. This was a synthetic tool proof, not a new case edit or an aesthetic approval. Evidence: `hyperframes-probe/root-verification.json`. Root also captured the actual packaging callback before transport and verified shared-brief/no-vision/any-speaker/motion intent in all three real stage prompts (`root-shared-prompt-verification.json`), without a model call.

## Root verification

| Affected suite | Result |
| --- | --- |
| Generation, accepted-cover preservation, no-vision and planning | 170 passed |
| Frame/audio/source binding and hook/context/case selection | 207 passed |
| Batch/watch/CLI status and no-vision | 135 passed |
| House-plan/cache/intro family | 154 passed |
| Local motion helper | 25 passed |
| check_rules_refs.py | ALL_OK |
| selftest_all.py | 31/31 suites, ALL_OK |

Counts overlap; they are not a unique combined total. Seven stale house-plan failures were repaired in tests only: narration now matches the existing 42–58-word contract; current two-shot and explicit legacy modes retain negative controls. Production layout and gates were not weakened. Tests made no real model/image calls. Root verified task backup bytes; unrelated dirty work remains preserved.

## Limits

Original assembly provenance and relevant editorial review remain pending for six preserved legacy candidates. Native image generation is a separately authorized, untested automatic integration. Drafts remain drafts. No virality, automatic aesthetic judgment or phone delivery is claimed.

The initial snapshot found 32 editor_iq and 30 Resolve helpers, about 13.3 GiB private bytes and 0.86 GiB working set, zero sampled CPU and roughly 15 GiB free RAM. This proves accumulation, not the cause of slow rendering. No processes were stopped. editor_iq's capability call stalled; Desktop Commander/Windows MCP were not exposed. Installed local alternatives include FFmpeg 8.0.1, OpenCV, RapidOCR, Tesseract, faster-whisper and Windows OCR.

