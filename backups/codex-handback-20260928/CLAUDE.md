# Boyd Clips

Project: `C:/Users/natha/Projects/boyd-clips`. Channel: Texas Trial Tracker.

## Start here

1. Read the newest entry in `STATE.md` and inspect the working tree.
2. Read `PROJECT_SOURCE_OF_TRUTH.md` for the intended outcome, unresolved choices, and provenance. Its uncertain claims remain uncertain.
3. Read the relevant part of `spec/SPEC.md` and its supporting specs. Read `README.md` when changing pipeline wiring.

Nathan's current request overrides inherited project defaults. `spec/SAFETY_RULES.md` supplies the project's safety contract; do not treat its legal or platform assertions as freshly verified facts. Within older project documentation, the intent document explains the outcome and SPEC describes the implementation contract. Surface disagreements rather than choosing whichever file was read last. `docs/reference/` informs; `docs/archive/` is historical.

## Product and current implementation

The goal is compelling courtroom videos with reliable local production, followed by publishing within Nathan's authorization. Autonomy is earned through demonstrated quality at each stage.

The existing daily route is `src/boydclips/pipeline.py`: discover, transcript, segment/score, select, render, package, publish. Its thumbnail adapter is `src/boydclips/thumbnail.py`, which currently uses the Q3 builder by default. The separate `tools/thumb_pipeline.py` workflow has different inputs and checks. Never claim that improving one automatically upgrades the other.

Case selection, chronology, thumbnail composition, color, and short pacing need evidence from the actual source and output. Scores help find candidates; they do not make the final editorial decision. Source quotations must support titles and captions. Preserve an explicitly locked user edit; do not replace it with an older automatic selection.

## Defaults versus requirements

- Current long-form/short format, duo layout, arrow, kicker, reference images, and grade envelopes are implementation defaults or historical preferences. Evaluate them against the current task; do not lock every creative result to an accepted example.
- Use `~/.claude/skills/boyd-thumbnail/SKILL.md` for its available construction methods. Its historical examples and measurements do not override current intent.
- `BOYD_GATES=advise` reports existing taste and defect findings without stopping the legacy builder. A completed advisory build is a candidate, not evidence of readiness. `BOYD_GATES=refuse` restores the existing veto when the task calls for it.
- Missing or corrupt required files cannot count as a finished package. Check the exact output paths, current contents, and relevant processing provenance.
- A test of a checker is not a test of a generated video. Validate the artifact separately: decode, audio, framing, captions, source context, and visual inspection as relevant.

## Finish the authorized package

For a requested long-form and short, verify the selected source, edit, required branding, captions, short, thumbnail, title, and description. Report any intentionally omitted item. Keep the short's platform link separate from its rendered call to action: text on screen does not create YouTube's related-video setting.

Use precise states:

- **Candidate:** generated; review or checks remain.
- **Ready locally:** the exact files were checked and the requested package is complete.
- **Uploaded/private:** platform state verified; not public.
- **Published:** public platform result verified.

Do not report `tools/selftest_all.py` or `tools/check_rules_refs.py` as proof that all production paths are covered. Run relevant regressions after code changes and inspect each failed check; do not tune thresholds merely to turn results green.

## Boundaries and continuity

- Publishing and uploads require explicit authorization covering the action. This upgrade request does not authorize publishing. Preserve `autonomy.mode=manual` until Nathan changes that scope.
- Preserve profanity in source audio; censor it in channel text. Do not invent unsupported claims or automatically answer platform attestations without checking their factual basis.
- Keep defendant names out of titles, following the standing channel preference.
- Preserve existing state, source assets, user edits, and uncommitted work. Back up files before changing configuration.
- Update the newest `STATE.md` entry with completed work, commands and results, unresolved work, and the next action. Older dated entries remain history.
