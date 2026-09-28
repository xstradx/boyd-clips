---
id: 2
title: Prove relaxed acceptance with the underlying source evidence
status: open
type: internal
skill: [surgical-patch, verify-and-stop, unlazy]
proposes_skill: []
siblings_checked: "No registry exists. Compared installed build-and-verify siblings: surgical-patch, verify-and-stop and unlazy share this evidence rule; lean-build scope selection is not the defect."
area: regression gates and semantic evidence
date: 2026-09-12
session_context: Reviewing a paused video pipeline whose range-coverage gate was relaxed to accommodate silence
parked_until:
resolved:
resolution:
reference: tests/test_daily_v1_story.py
---

**Observed:** A percentage coverage allowance made a real silence trim pass, but also admitted missing spoken words. Automatic title padding and quote stitching obscured separate editorial failures. A planner-only test never exercised report serialization, which then crashed on a real render.

**Suggested improvement:** Before relaxing an acceptance gate, identify what the old measurement approximates and measure the underlying evidence. For video cuts, test spoken-word preservation and independently measured audio silence. Require bad controls for a missing negation, lost payoff, reordered ranges and a transcript gap containing sound. Exercise the plan through its report and render handoff, not just its constructor.

**Scope:** Shared verification methodology; this is not a request to change installed skills automatically.
