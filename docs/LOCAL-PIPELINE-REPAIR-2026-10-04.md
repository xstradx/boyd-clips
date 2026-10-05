# Local Boyd pipeline repair — 2026-10-04

Installed locally after Nathan requested a simpler pipeline with creative freedom and a rising quality standard. His clarification: “weve grown out of that and are moving quality up.” He confirmed recognizable branding and factual accuracy, with his feedback first, comparable YouTube results next, and AI ratings as advice.

## What changed

- The current editor brief is `prompts/editorial_direction.md`, read by Short editing, title writing, packaging, house planning/editing/watch and Short cover prompts. Past approval applies to that artifact at that time; it is not a permanent creative template. The entry instructions no longer require loading the accumulated historical rule catalog for every creative decision.
- New Short edits no longer automatically load three rival examples or refuse to run when the example library is empty. Explicit comparisons still work. New covers no longer require September reference images.
- Fixed creative categories and old approved/rejected phrase lists were removed from the active copy prompts. New long-form concepts can specify their own composition using real case frames, without attaching the old winner image. Existing saved compositions remain intact.
- Low AI copy ratings are recorded as advice, without automatic score-chasing rewrites. Source checks, explicit rejections, real-face checks and review requirements remain. No audience performance claim is inferred from a passing test.
- `run --short-only` no longer starts long-form packaging or house preparation. `repair-short DIR --reason "..."` preserves the selected hearing, verified source, title, cover and original cut, passes the requested correction to the editor and writes a new candidate revision.
- Case locks cover run, repair, house, package and direct prep/plan/package tools. Verified plan receipts permit `house --stage all --resume` without replacing reviewed plans. Timeout handling stops the owned child process tree.
- `tools/run_case_batch.py` uses exact output receipts, streamed logs, terminal failure states and bounded parent waits. Named-case runs producing no clip now fail. Old dated batch scripts should not be relaunched.
- New outputs save the actual merged transcript, including measured word metadata. Older outputs can reconstruct it from existing ASR caches only, and must match the original hash. A missing cache refuses the repair rather than starting recognition or guessing.

## Verification

- Installed repository: **1,379 passed, 3 skipped**, `pytest -q -ra --disable-warnings --maxfail=3`.
- Skips: one explicitly opt-in real recognition test; two missing cached-video fixtures. No new paid generation or production render was started for these checks.
- `tools/selftest_all.py`: **29/29 suites pass, ALL_OK**.
- `tools/check_rules_refs.py`: **ALL_OK**.
- Positive and negative tests cover competing writers, exact-case receipts, changed/missing sources, original-file preservation, requested-correction payload, cache-only refusal, preserved timing metadata, resume invalidation, failed batches, no automatic score rewrites and real child-process timeout cleanup.
- Existing poll-worker Short `QfKjHJ1A4KM:8182`: source hash matches; all 21,864 merged transcript words reconstructed from its saved caches with the exact original transcript hash. No recognition or render was needed.

These checks prove execution and evidence handling. They do not prove that the next video will be entertaining. Review a new candidate against the current standard and record the specific verdict on that artifact. A renderer limitation is not a taste rule; report it before choosing a different creative result.

## Using the repaired system

Start the next production task in a fresh Claude chat pointed at this project's `CLAUDE.md`. The existing large conversation still contains earlier examples and instructions. Use the current entry files rather than replaying that conversation as the brief.

For one correction:

```text
python -m boydclips.cli repair-short "EXISTING_REVIEW_DIR" --reason "The exact correction Nathan requested"
```

For an explicit sequential new batch, see `python tools/run_case_batch.py --help`. It does not spend narration credits unless the corresponding flag is supplied with existing authorization. Image generation and publication keep their approval boundaries.

## Existing work and rollback

GitHub was untouched. Existing media, selected copy, publication state and unrelated edits were preserved. The already-running dated batch was not restarted or killed. It loaded old code; protections apply to new commands. At the final process check, the second legacy batch was working on the pizza case, not idle. The first log's `BATCH DONE` is not editorial approval: its last poll-worker watch result was `REVISE`.

Verified byte backups, including uncommitted source and configuration, are in:

- `backups/local-repair-20261004T224325Z/`
- `backups/local-repair-20261004T224836Z/`

Each directory has `INSTALL.json` with before/after hashes. Restore only named files after comparing their current hashes, so later work is not overwritten. Configuration changed only the default Short style-reference list; production and review models were preserved.

Full test logs and the source/transcript verification receipts are in this chat's `boyd-local-repair-2026-10-04` folder. This is a completed local systems repair, not a published or creatively approved video.
