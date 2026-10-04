# Project memory — where the durable knowledge lives

This is an index, not a copy. Each rule has exactly one canonical home; read it
there. If a rule changes, change it at the source and leave this list alone.

## Ask this first: have we already made this video?

```bash
python tools/story_ledger.py preflight <video_id>:<start_s>     # one candidate
python tools/story_ledger.py stories --with-packages            # every story
python tools/story_ledger.py report                             # counts + reconciliation
```

The ledger lives in `state/pipeline.db` (`stories`, `story_sources`,
`story_artifacts`, `story_decisions`, `story_feedback`, `short_edit_profile`)
and is built from evidence by `tools/story_ledger.py build`. It records one row
per STORY, not per case row: a re-scored hearing that produced `8320`, `8340` and
`8929` is **one** story with three sources.

`Pipeline.produce()` prints the same block before any download and refuses a
story that is already on record unless the operator states a reason
(`boyd run --case <key> --revisit-reason "<why>"`). Unattended selection and
`tools/deep_scan.py --candidates` consult the same ledger.

## Status vocabulary — two dimensions, never one

An artifact carries `technical_status` (MISSING / GENERATED / VALID / BROKEN /
SUPERSEDED), `editorial_status` (UNREVIEWED / REVIEWED / APPROVED / REJECTED /
NEEDS_USER_REEDIT / SUPERSEDED) and `publication_status` (NONE /
DELIVERED_FOR_REVIEW / DRAFTED / PUBLISHED / UNKNOWN).

**A file that decodes, a bundle that validates, or `ready: true` is not
editorial approval.** The record for `dAKO7myCd-g:8929` is the standing example:
`TECHNICAL_SHORT_STATUS = VALID` and `EDITORIAL_SHORT_STATUS = NEEDS_USER_REEDIT`.

## Canonical rules for production

| subject | canonical source |
| --- | --- |
| what a complete package is; who owns what; authority order | `docs/SOL-PRODUCTION-CONTRACT.md` |
| the current task, newest-first history | `STATE.md` |
| model-neutral entry point and read order | `docs/AGENT_HANDOFF.md` |
| pipeline architecture, module boundaries, learning layer, test bench | `docs/PIPELINE-ARCHITECTURE-AND-LEARNING-LAYER.md` |
| standing unfinished work by priority | `docs/SOL-CLOSEOUT-QUEUE.md` |
| long-form and Short content contract | `spec/CONTENT_SPEC.md`, `spec/SPEC.md` |
| safety contract (legal/platform claims are not freshly verified) | `spec/SAFETY_RULES.md` |
| packaging house style | `spec/PACKAGING.md` |
| Shorts editing preferences learned from reviews | `docs/SHORTS-EDITING-PROFILE.md` |
| thumbnail construction and inspection | `~/.agents/skills/boyd-thumbnail/SKILL.md` |
| runtime knobs (durations, CTA, layout, model, limits) | `config/pipeline.yaml` |
| cross-chat rule coverage, with sources | `docs/WEEKLY-RULE-COVERAGE-2026-09-12.md` |

## Standing user decisions that must not be re-litigated by an agent

- Publishing, scheduling and visibility changes need Nathan's explicit
  authorization for that action; `autonomy.mode` stays `manual`.
- Profanity stays in the audio and is censored in every text surface.
- Defendant names stay out of titles.
- "Made for Kids" is always **No** on these channels.
- One `RENDER A|B|C` command is one image, and a local render or a
  `READY-TO-POST` folder is not approval.
- If Nathan rejects a Short cut: do not regenerate random alternatives. Build a
  compact source pack of the strongest moments, let him assemble the Short, then
  diff the two edits into `docs/SHORTS-EDITING-PROFILE.md`.

## Work that is lost when it is only in a chat

Write it to disk the moment it is decided: a verdict into the ledger
(`story_decisions` / `story_feedback`), a rule into its canonical file above, a
completed milestone into `STATE.md`.

## Manual video library — permanent numbers (2026-09-20)

The active manual 20-case library is `D:/Boyd Clips/Manual Video Library`. Resolve numbered requests using `_library/library.json` and `VIDEO LIST.txt`; numbers do not change when posted. Read the September 20 STATE entry for verification and the verified-post archive procedure. This library does not run the production pipeline or a background poller.

