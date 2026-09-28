---
id: 5
title: Literal model pins turn a provider swap into a wall of false refusals
status: open
type: open-source
skill: [migration]
proposes_skill: []
siblings_checked: "migration family: migration, safe-refactor, surgical-patch — shared lesson (hunt literal environment values when the environment changes); migration is the home, siblings need no separate entry"
area: provider/model migration
date: 2026-09-16
session_context: Moving a video pipeline's reasoning model from one vendor to another and closing everything that broke because of it
parked_until:
resolved:
resolution:
reference: .unlazy/takeover-2026-09-16/GATES.md
---

**Issue:** Swapping the model behind an agent pipeline broke code that had nothing to do with model choice. Four separate places compared artifacts or recipes against a *literal* model name — a readiness gate, a recipe validator, a thumbnail builder's default, and a review gate that also stamped that literal name into the record it wrote. Each one refused correctly-produced output, and the failure looked like a content bug rather than a configuration assumption. A fifth place recorded the old model as a *default* when the config key was absent, so the manifest would have named a model that never ran.

**Suggested improvement:** In `migration`, add a first step to provider/model swaps: grep the whole repository for the outgoing model's exact string and classify every hit as (a) a historical record or doc, (b) a default value, or (c) a comparison. Fix (b) and (c) before running anything, because both produce failures that look like content or QC problems. State the rule that a gate may only ever compare against *the configured* value, never a literal it hopes is configured.

**Principle:** When an environment value changes, every literal copy of the old value becomes a false gate: a swap is not done until the old value survives only inside history and documentation.
