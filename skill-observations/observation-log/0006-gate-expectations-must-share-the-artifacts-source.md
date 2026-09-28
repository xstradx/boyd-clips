---
id: 6
title: A gate must derive its expectation from the same source as the artifact
status: open
type: open-source
skill: [unlazy]
proposes_skill: []
siblings_checked: "gate-authoring family: unlazy, verify-and-stop — shared (both author acceptance checks); recorded against unlazy as the home, verify-and-stop inherits the rule"
area: authoring gates that can fail honestly
date: 2026-09-16
session_context: A render was refused by a caption gate that compared the output against a differently-derived word list
parked_until:
resolved:
resolution:
reference: .unlazy/takeover-2026-09-16/GATES.md
---

**Issue:** A caption check refused a render that was correct. The artifact (caption stream) was built from one word list; the check's expected value was derived from a *parallel* one (sentence segmentation instead of the beat list the captions used). They agreed in the common case and differed by exactly one word in the case that mattered — a plan whose first span starts mid-turn. Three different fixes to the input were refused before the real cause was found, because the check printed only the gate's name, and the failure read like a content defect.

**Suggested improvement:** In `unlazy`'s "Prove the oracle before you trust it", extend the existing "a measurement over a different pixel set is a different measurement" rule to input derivation: an expectation must be computed from the same source the artifact is produced from, and when an artifact builder already has the exact list it used, the gate takes that list rather than re-deriving one. Add the companion diagnostic rule: a gate that reports only pass/fail sends the operator to fix the artifact; make the failure print the two values it compared.

**Principle:** A gate that re-derives its expectation from a second source is testing agreement between two derivations, not the artifact — derive once, compare that, and print both sides when they differ.
