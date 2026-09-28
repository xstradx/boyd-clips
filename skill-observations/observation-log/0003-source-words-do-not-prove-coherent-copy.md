---
id: 3
title: Source words do not prove coherent copy
status: open
type: internal
skill: [boyd-thumbnail, unlazy, verify-and-stop]
proposes_skill: []
siblings_checked: "Compared thumbnail construction with completion and verification skills; this concerns their shared handoff from source evidence to displayed wording."
area: editorial meaning and generated artifact verification
date: 2026-09-12
session_context: Nathan rejected two technically passing courtroom thumbnails because their fragments did not make sense together.
parked_until:
resolved:
resolution:
reference: src/boydclips/thumbnail_copy.py
---

**Observed:** "YOU BEING THE ADULT" and "PROBABLY HAUNTED" / "YOU SHOULDN'T"
passed source-word checks but failed ordinary reading. A seven-word default
encouraged incomplete thoughts. The user explicitly permits faithful paraphrases
and stylistic quotation marks in thumbnail text; evidence quotes stay verbatim.

**Suggested improvement:** Review meaning before image spending. Require a
complete idea, coherent response, preserved source meaning and complementary
title. Bind the review to exact copy/title/evidence and bind rendered-copy checks
to image bytes. Keep negative controls for missing negation, stale approval and
old image reuse. OCR can merge words; match complete letter sequences rather
than lowering recall or accepting omitted meaning-changing words.

**Scope:** Applied in this project. Installed global skills were not modified.
