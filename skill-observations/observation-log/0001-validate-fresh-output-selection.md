---
id: 1
title: Validate fresh output selection across every candidate source
status: open
type: internal
skill: [lean-build, verify-and-stop]
proposes_skill: []
siblings_checked: "build-and-verify: lean-build, verify-and-stop, surgical-patch - shared with build and verification; bug repair remains instance-specific"
area: acceptance gates and persisted-output deduplication
date: 2026-09-12
session_context: Producing three new autonomous courtroom video packages after earlier review bundles existed locally
parked_until:
resolved:
resolution:
reference: .unlazy/three-new-packages-2026-09-12/baseline.json
---

**Issue:** A pipeline excluded previously rendered cases from its bank path but let the same cases re-enter through newly discovered cached-score rows, so a request for new output could silently rebuild old work.

**Suggested improvement:** For production tasks that require fresh artifacts, capture a pre-run artifact baseline, apply the same persisted-output exclusion to every candidate source, and make the final verifier reject baseline paths and hashes.

**Principle:** Freshness is an end-to-end property. Enforce it at selection and again at delivery instead of trusting one intake path.
