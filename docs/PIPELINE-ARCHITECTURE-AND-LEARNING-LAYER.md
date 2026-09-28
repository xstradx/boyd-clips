# Pipeline architecture and learning layer

Status: **partly implemented; reconciled 2026-09-19.** Written from Nathan's
ChatGPT threads on September 16. The six-case bench, module ownership checker,
story ledger and editing profile now exist. Full human-edit learning, accepted
documentary output and phone review remain unproven. A specification is not
evidence that every feature is complete.

Sources (read 2026-09-16, signed-in ChatGPT, Nathan's account):

- *Shorts review workflow* — the design principles and the module boundaries.
  https://chatgpt.com/c/6aa70143-5484-83e9-aae4-20ffc65bb851
- *INTRO INFO* — the intro splits into a motion system and an info/story system.
  https://chatgpt.com/c/6aa4b46b-3db0-83ea-926f-80f8dcf79f95
- *INTRO EDIT* — validate Producer Brain on more hearings before wiring the intro.
- *NEW THUMBNAIL* — put architecture in the repo, then send short commands.
- *Pipeline Steps Remaining* — the takeover/audit instruction to Codex.

## 1. Principles

1. **One primary model per job.** No frontier model reviewing another frontier
   model by default. Deterministic checks handle everything a computer can
   verify; the model is called for judgment, and escalated only when a check
   fails or the case is genuinely uncertain.
2. **Cheap checks before expensive work.** Order every stage so a failing
   precondition is caught before money is spent: plan validation, word-edge and
   continuity gates, hash binding, then render, then editorial review.
3. **Small modules, replaced individually.** Case finder → Intro → Short editor
   → Thumbnail → Title → Publisher. If the Short editor is bad, improve the
   Short editor; do not let one session wander across ten files.
4. **Rules do not live in prompts by default.** Separate hard rules (spec files),
   learned preferences (below), examples (references), and the current case
   (per-run input). A correction becomes a rule or a test, not another paragraph
   in a prompt.
5. **Success is Nathan's time, not autonomy.** The metric is how little of his
   time it takes to produce something he would actually publish. Ninety seconds
   choosing between three excellent thumbnails beats burning usage trying to
   delete those ninety seconds.
6. **Nothing is "done" until it is proven on real output.** Tests prove checks;
   they do not prove a video is good. Editorial review, whole-video playback and
   platform state are separate claims and are reported separately.

## 2. Module boundaries

| Module | Owns | Does not own |
| --- | --- | --- |
| Case finder | discovery, transcription, segmentation, scoring, selection | editing, packaging |
| Intro | documentary narration, motion system, cold open | the case body |
| Short editor | hook, beats, captions, punches, CTA, the Short's own thumbnail | the long-form cut |
| Thumbnail | A/B/C concepts, meaning review, generated or composited images | titles |
| Title | paired titles, descriptions, tags | on-screen text of the Short |
| Publisher | upload, visibility, scheduling, related video | editorial judgment |

Rule: a defect is repaired at the module that owns it. A shared fix is re-checked
across every package it touches.

## 3. The intro split

Two independent systems, with the editorial brain validated before committing
to a reusable motion treatment:

- **Motion system** — how the defendant enters, how shots move, text animation,
  background dimming, transitions, SFX, timing. Once it looks right it is reusable
  for every case.
- **Info/story system** — which facts are chosen, in what order, what the narrator
  says, what is left out, how much context is enough without slowing the video.
  This changes case by case.

Standing decision from *INTRO EDIT*: do not build motion graphics on top of an
unproven brain. First run Producer Brain over several very different hearings,
including at least one it should refuse as a SKIP, and only then connect it to
the narration system.

## 4. Learning layer

The point is to stop making Nathan repeat himself. Two tiers:

- **Corrections as data.** When Nathan rejects a Short or a thumbnail, record
  the artifact hash, what he said, and which rule it maps to. Rejections with a
  reason are the raw material; the reason is what generalises.
- **Preferences as rules.** A correction that will recur becomes either a spec
  rule in `spec/` or a gate in code with a bad-control test. If it cannot be
  written as either, it is an example, and examples live in `docs/reference/`.

Explicitly **not** in scope: retraining a model or letting the system decide on
Nathan's behalf that he "probably would have approved" something. Human approval
stays where taste is the question.

## 5. Test bench

Every major pipeline change runs against a fixed set of known cases **before** it
runs against the daily system. The set should cover, at minimum: a boring case, a
chaotic defendant, a money issue, a probation revocation, a lawyer-heavy hearing,
and one case that should be rejected outright. Each bench case keeps its
expected outcome, so a change that ruins a previously good case is visible before
it ships.

The bench exists in `bench/bench.json`; use `tools/bench.py verify` for artifact
hashes and `tools/bench.py check` for expectations. On September 19, six cases
hash-verified: three had supported expectations and three required editorial
verdicts. Missing verdicts remain incomplete, not passing tests.

## 6. Runtime facts this spec must respect

Recorded so the next session does not re-derive them:

- `gpt-6-astra` is the orchestrator. Bounded execution runs through
  `scripts/deepseek_worker.py`; isolated production calls use DeepSeek V4.1
  Flash through API name `deepseek-flash`. This process boundary is necessary
  because a ChatGPT-authenticated parent cannot spawn an API-key-provider child.
  Readiness and the Short-thumbnail directive compare artifacts against the
  **configured** model, never a literal.
- `analysis.cli_attempts: 1` is Nathan's cost policy ("one attempt per call"). A
  malformed response currently costs a docket. The repair prompt exists in
  `src/boydclips/llm.py` and stays dormant until he raises the count.
- Image generation (`packaging.thumbnail.mode: direct_gen`) needs an image route
  the DeepSeek brain does not provide; the daily route runs `legacy` and readiness
  reports the missing A/B/C candidates as a note.
- `prompts/` holds the versioned prompts; `producer_brain.py` refuses to run if a
  prompt file's version does not match the code that loads it.

## 7. Current implementation and remaining work

1. Reuse the existing bench and record the three missing human verdicts.
2. Reuse `tools/modules.py` to attribute failures to their owning module.
3. Preserve the 8929 human-edit hold. Compare the supplied edit when available,
   then verify any editor repair against the bench and the actual output.

`state/pipeline.db` already holds `stories`, `story_decisions`, `story_feedback`
and `short_edit_profile`. Their existence does not prove an end-to-end learning
cycle. The current editing evidence is in `docs/SHORTS-EDITING-PROFILE.md`.
