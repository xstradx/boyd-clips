---
id: 4
title: Verify narration motion and caption-track handoff in the delivered video
status: open
type: internal
skill: [unlazy, task-observer]
proposes_skill: []
siblings_checked: "Compared completion gates with observation capture. The verification lesson belongs to unlazy; task-observer records the user correction without imposing one visual style on other tasks."
area: video artifact and integration verification
date: 2026-09-12
session_context: Nathan rejected the Perry Short's frozen narration visuals and requested moving courtroom B-roll, narrator captions, and an immediate return to the normal edit.
parked_until:
resolved:
resolution:
reference: tools/rebuild_existing_short.py
---

The earlier narration renderer looped two PNG plates with zoompan. A technically moving output therefore did not establish that the underlying courtroom footage advanced. Its verification also checked that the narration recipe existed without proving that narrator captions appeared. Nathan identified both weaknesses during review.

For narration B-roll, verify advancing source frames rather than only frame differences caused by zoom. Inspect the complete narration interval and both boundaries. Verify that the original dialogue and its captions are absent during the montage, every narrator phrase has a timed caption, and the normal audio/layout/caption track resumes together. Preserve the user's exact selected voice take by hash. A local rebuild helper alone does not prove that the daily pipeline consumes the same feature.
