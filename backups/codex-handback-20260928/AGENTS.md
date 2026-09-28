# Boyd Clips

Project: `C:/Users/natha/Projects/boyd-clips`. Channel: Texas Trial Tracker.

## Current workflow choice — Nathan, 2026-09-23

Nathan chooses per request between a Short-only review bundle and a long-form
plus same-case Short package. Use `boyd run --case CASE_KEY --short-only` for one
Short, one source-portrait cover, a vertical source and review evidence. This
route skips long-form rendering and A/B/C. The full-pair route remains available
with `boyd run --case CASE_KEY`. Both routes remain local candidates until
review and separate release authorization; the main daily automation stays
paused during this audit.

For new Shorts, preserve complete context and payoff. Moore's exact 45–59-second
grilling, argument, callout and sentence sequence applies when that story fits;
its accepted source cut and fixture remain locked. Keep red karaoke captions and
speaker punch-ins. Wrapper narration and added sound effects are off for now.
For full packages, develop three distinct, source-backed title and thumbnail
concepts; Audit, Sentence and Roast are optional angles. Preserve accepted
case-specific artwork and wording. A pair recommendation must come from the
case evidence, not a fixed B rule.

## September 22 packaging correction — case-specific history

This records accepted Moore packaging and September 22 feedback. New full-pair
concepts follow the current workflow choice above. Nathan rejected paragraph
thumbnails, weak context, tiny Short-cover faces/type,
and strange-looking generated Boyd portraits. His latest wording correction
supersedes the earlier isolated FOUR YEARS / TEXTING HER long-form copy:
"wording needs more context" and "now youre going to prison" with an arrow
pointing to the defendant. B was the selected pair for that case.

- A Audit: one complete source-backed question/clause, at most 5 words,
  1–2 yellow words, large closeups, red arrow on the defendant.
- B Sentence: a short complete sentencing quote or outcome with explicit
  custody context. This case: NOW YOU'RE GOING TO PRISON, with an arrow identifying
  the defendant as the recipient. Do not revert this case to bare FOUR YEARS.
- C Roast: a 2–3 word top banner that identifies the violation. This case:
  VIOLATED NO-CONTACT ORDER. TEXTING HER alone was rejected as lacking context.
- Short cover: assets/reference/short_cover_moore.png is the visual reference.
  Large Boyd portrait above, large defendant portrait below, huge white/red
  2–4 word center stamp, curved red arrow and red circle. This case: FOUR YEARS.
  Produce short_cover.png by default, without requiring an old saved directive.
- For portrait corrections, preserve the selected composition and copy. Use an
  open-eye, forward-facing source reference for Boyd. Nathan rejected replacing
  the selected designs with the local compositor's different layouts. Its output
  is not an approved visual default. Do not overwrite a selected design to fix
  only a face. Inspect the resulting portrait in the actual final image.
- Save A.png, B.png, C.png and short_cover.png into the Desktop case folder AND
  directly into Desktop/BOYD TODAY. Verify copies by hash and print exact paths.
  Missing files are delivery failures; chat images do not establish file delivery.

These case-specific titles used Audit / Sentence / Roast templates from three
transcript-backed fields. Keep each title paired with its image. For this case,
the fallback was B when native matched-pair Test & Compare was unavailable.
A separately requested
Short is a separate asset, never an experiment arm. No duplicate uploads.
Package/render checks are not Nathan's visual approval or publication authority.
The accepted Moore cut and presentation are preserved; wrapper is currently off.

## Locked Moore Shorts reference — 2026-09-21

Nathan: "Lock the current Shorts editor as the permanent spec. Do not retune it."
The reference is the current 53.174-second Moore Short, `Y3UGSc7Cx3Q:7723`.
Preserve that case's locked selection in `src/boydclips/payoff_editor.py` and
`output.short` in `config/pipeline.yaml`: 45–59 seconds, Boyd grilling first,
keep the argument/callout, complete jail/sentence/revoke line last, source order.
Do not retune length, beats or saved cut points, reopen the six-second or
sentence-first versions, or let older generated editing profiles override this
decision. Only Nathan's new explicit instruction changes it. The reference
fixture is `tests/fixtures/payoff_moore_locked.json`.

Nathan's 2026-09-21 presentation update: "highlight the spoken word in red"
and "turn on Shorts punch-ins. Keep the locked editor. Red karaoke captions
stay." Keep the full caption phrase fixed, the current spoken word red and
all other words white. Enable the existing speaker-tile punch renderer on
the grill/callout/sentence beats (1–3 per Short, 1.08x default). These are
presentation settings only; the editor, duration, dialogue and cut points
remain locked. Controls: `output.short.captions.rail.mode: karaoke`,
`active_color: "&H000000FF"`, and `output.short.punch_ins.enabled: true`.

Nathan corrected the wrapper: live hook once, with `hit.wav` ending on "to do";
then play moving source B-roll immediately preceding the defendant's explanation,
with court audio muted and captions hidden under narration. Add this preceding
footage in the wrapper so the narration never consumes the start of his answer.
The defendant mention cues `ding.wav` and the red circle;
the Boyd mention cues `click.wav` and the red arrow. Each marker stays visible
from its cue until court audio and captions return; SFX play once at their cues.
Use the thicker bright-red arrow and slightly thicker circle. The current Moore
voice is sped up 12% locally with pitch preserved. After the VO, restore court
audio and red karaoke at the beginning of the explanation. Never freeze, rewind, insert a
replayed hook, or restart the body. Show `FULL VIDEO OUT NOW` with `whoosh.wav`
in the final 5 seconds. Use only the four supplied SFX, no extra sounds or
worker. Nathan subsequently authorized ElevenLabs for the narrator and explicitly
stopped browser/computer control to reduce usage. Use the direct API route in
`tools/elevenlabs_narration.py`; the recovered choice is Liam - Energetic, Social
Media Creator, Eleven v3, stability 50% (`assets/narration/elevenlabs_voice.json`).
The Moore wrapper now uses this ElevenLabs voice, ID `TX3LPaxmHKxFdv7VOQHJ`.
The key is in the ignored `config/.env`. Use provider timestamps for mention
cues; preserve the existing script unless Nathan requests a wording change.
`output.short.wrapper.enabled: false` disables the wrapper
while preserving the locked editor, red karaoke and punch-ins. The 45–59-second
editor and source cut points remain unchanged; the wrapper adds only the
requested preceding B-roll if Nathan enables that case-specific presentation.

## Current production scope - viral Boyd Shorts until further notice (2026-09-19)

Nathan: "for now until further notice get viral clips or clips from already viral judge boyd videos and then we clip them ourselves"; "always crop out the zoom logo in the bottom"; "crop, cut, make the short, make the thumbnail and thats it".

Find a proven-performing Judge Boyd moment, verify its original courtroom source, and use the best available original video/audio quality. Reuse a matching original download if it is already the best available. Make our own cut, crop out the bottom Zoom logo throughout, preserve the speaker and necessary context, export one vertical Short with minimal generation loss, and make one thumbnail matching the two saved September 19 Shorts references. Inspect the actual cut, audio, crop and thumbnail once. A high export bitrate cannot restore detail absent from the source. Keep basic source accuracy and duplicate checks. This narrower scope replaces the mandatory long-form pair, three thumbnail arms, added narration/intro/CTA and broad pipeline audits for current Shorts work. Existing upload authorization applies only to its stated video; creating this Short does not publish it. Do not create a new production framework to carry out this workflow.

## Keep work proportional (Nathan, 2026-09-19)

Nathan objected that overcomplication "used way too much yusage for nothing bassically".
Apply these working rules without building another enforcement system:

- Define the current deliverable and its observable completion check. The persistence instructions below mean finish that deliverable, not expand it into the entire backlog. Stop when it is complete and verified.
- Reuse unchanged accepted files and existing valid evidence. Do not regenerate an accepted thumbnail or repeat model reviews because another workflow normally expects three options. An explicit single-long-form scheduling request does not depend on an unfinished Short or A/B experiment.
- For creative feedback, compare several alternatives in one batch, make an editorial judgment, and review the result once. Another model call, review or rebuild needs a named defect or changed input and a specific purpose; do not repeat attempts merely to seek a passing opinion.
- Do not turn routine wording or taste corrections into new code, schemas, gates, tests or documentation projects. Repair the responsible layer only when an observed recurring defect requires it within the authorized scope. Small copy decisions, instruction edits and routine UI work do not need workers.
- Verify what changed and the requested outcome. Preserve source accuracy, identity, file integrity and actual platform-state checks; test counts do not establish creative quality. Reuse completed checks when their relevant inputs are unchanged.
- When a necessary external dependency blocks the deliverable, finish its essential preparation and report the exact blocker. Do not spend the waiting period on optional audits or unrelated improvements.

## Execution contract (updated 2026-09-20 at Nathan's request)

Make small, routine and clearly bounded changes directly. Do not launch an
Astra/DeepSeek worker for instruction edits, narrow fixes, focused tests,
copying files or ordinary repository work. Workers are optional only when
Nathan explicitly asks for delegation or when a genuinely large task has an
independent bounded part whose benefit justifies the added process. The
pipeline's configured production model remains `deepseek-flash`; that model
choice does not require worker orchestration. If a worker is used, preserve
non-overlapping scope and verify its live changes before accepting them.

Work the whole task, not the first step of it. A turn does not end after
reading a file, making a plan, one edit, one command, finding one bug, writing
docs, or starting a process. The loop is: read the current state and handoff,
decide the next concrete action, execute it, inspect the result, test or
validate it, repair what failed, then immediately continue to the next action
while the objective is unfinished — updating `STATE.md` after meaningful
milestones. Repeat until a legitimate stop condition, not until the first
deliverable.

**Legitimate stops** are a missing credential, an inaccessible external
service, missing hardware or source material, a permission that cannot be
granted safely and automatically, or a genuine human decision: no accepted
rule answers it, several materially different choices are valid, or choosing
automatically could damage accepted behaviour. Anything else is not a stop.

Finished means all four of: implementation done, validation done, the actual
output inspected, and state/handoff updated. When reporting, say plainly
whether a cause is confirmed, likely, or still a hypothesis.

These end a turn without finishing the work and are banned in this project:
"here is what I would do next", "the next step is", "I can proceed if you'd
like", "say go and I'll continue". If a process was launched, monitor it to
completion, inspect its outputs, and continue the downstream workflow.

## Start here

For recovered cross-chat work, use the existing `conversation-recovery` skill
and `C:/Users/natha/OneDrive/Documents/ChatGPT/New project/conversation-recovery/items.json`.
That file indexes work and evidence; this project's current user instructions,
configuration and owning documents govern implementation. Run
`python tools/check_recovery_structure.py` to detect instruction and scheduler
drift before production. Update the owning project and the same recovery IDs
after a verified repair. Do not revive rejected or paused work from old chats.

0. `docs/AGENT_HANDOFF.md` — the model-neutral entry point: read order, what not
   to change, how work is proven here, the current task, and the known gaps.
0b. `docs/PROJECT-MEMORY.md` — durable rules and the story ledger. Before
   selecting, rendering or packaging anything, ask the ledger whether the story
   has already been made: `python tools/story_ledger.py preflight <video>:<start>`.
   A `VALID` technical status is not editorial approval, and a story already on
   record is refused unless the operator states a revisit reason.
1. Read the newest entry in `STATE.md` and inspect the working tree.
2. For Boyd production, review, delivery, or continuation, read `docs/SOL-PRODUCTION-CONTRACT.md`. It captures Nathan's current complete-package requirements. Read `docs/WEEKLY-RULE-COVERAGE-2026-09-12.md` for source-linked cross-chat rules and runtime conflicts; do not assume supervisor instructions or example images reach isolated model calls automatically. For unfinished work, also read `docs/SOL-CLOSEOUT-QUEUE.md` and continue its first unresolved priority after verifying the current files.
3. Read `PROJECT_SOURCE_OF_TRUTH.md` for the intended outcome, unresolved choices, and provenance. Its uncertain claims remain uncertain.
4. Read the relevant part of `spec/SPEC.md` and its supporting specs. Read `README.md` when changing pipeline wiring.

Nathan's current request overrides inherited project defaults. `spec/SAFETY_RULES.md` supplies the project's safety contract; do not treat its legal or platform assertions as freshly verified facts. Within older project documentation, the intent document explains the outcome and SPEC describes the implementation contract. Surface disagreements rather than choosing whichever file was read last. `docs/reference/` informs; `docs/archive/` is historical.

## Product and current implementation

The goal is compelling courtroom videos with reliable local production, followed by publishing within Nathan's authorization. Autonomy is earned through demonstrated quality at each stage.

The existing daily route is `src/boydclips/pipeline.py`. The current configuration uses DeepSeek V4.1 Flash, Producer Brain, SHORTS_EDITOR_V2, and the legacy local thumbnail compositor because no generated-image route is available. The dormant direct A/B/C route runs through `tools/thumb_direct.py`. Read the live configuration before relying on this snapshot. The separate `tools/thumb_pipeline.py` compositor is not the configured daily route. Never claim that improving one automatically upgrades the other.

Case selection, chronology, thumbnail composition, color, and short pacing need evidence from the actual source and output. Scores help find candidates; they do not make the final editorial decision. Source quotations must support titles and captions. Preserve an explicitly locked user edit; do not replace it with an older automatic selection.

## Defaults versus requirements

- Current long-form/short format, duo layout, arrow, kicker, reference images, and grade envelopes are implementation defaults or historical preferences. Evaluate them against the current task; do not lock every creative result to an accepted example.
- Global thumbnail skills are optional construction references. They are not production prerequisites or parallel creative rules. Use current case evidence, selected layout, and this project's review checks for routine thumbnails and corrections.
- `BOYD_GATES=advise` reports existing taste and defect findings without stopping the legacy builder. A completed advisory build is a candidate, not evidence of readiness. `BOYD_GATES=refuse` restores the existing veto when the task calls for it.
- Missing or corrupt required files cannot count as a finished package. Check the exact output paths, current contents, and relevant processing provenance.
- A test of a checker is not a test of a generated video. Validate the artifact separately: decode, audio, framing, captions, source context, and visual inspection as relevant.

## Finish the authorized package

When Nathan explicitly resumes complete daily pairs, verify one long-form, one same-case Short, three distinct A/B/C title-thumbnail pairs with reasons, descriptions, factual tags, required branding/CTA, and source/QC evidence. A request for three daily examples means three such packages. Never silently reduce this to three Shorts or one thumbnail per case. Keep the Short's platform link separate from its rendered call to action: text on screen does not create YouTube's related-video setting.

Nathan is reviewing from a phone. A Windows path, localhost page, PC player, or copied local file does not establish phone delivery. Follow the contract's delivery procedure and show all three thumbnail candidates with their paired titles. Inspect the exact manifest and nested candidate paths before claiming an asset is missing. Inspect the rendered story before claiming its plan was executed.

Use precise states:

- **Candidate:** generated; review or checks remain.
- **Ready locally:** the exact files passed technical and editorial review and the requested local package is complete. This does not establish phone access or posting.
- **Delivered for review:** the requested videos and all packaging candidates are accessible to Nathan, with delivery evidence recorded.
- **Uploaded/private:** platform state verified; not public.
- **Published:** public platform result verified.

Do not report `tools/selftest_all.py` or `tools/check_rules_refs.py` as proof that all production paths are covered. Run relevant regressions after code changes and inspect each failed check; do not tune thresholds merely to turn results green.

## Boundaries and continuity

- Publishing and uploads require explicit authorization covering the action. This upgrade request does not authorize publishing. Preserve `autonomy.mode=manual` until Nathan changes that scope.
- Preserve profanity in source audio; censor it in channel text. Do not invent unsupported claims or automatically answer platform attestations without checking their factual basis.
- Keep defendant names out of titles, following the standing channel preference.
- Use DeepSeek V4.1 Flash for production reasoning. Astra orchestrates and verifies; it is not an automatic production-call fallback. No automatic Claude or Sol fallback. Preserve configured production limits; do not reset a failed run to evade its allowance.
- Use the requested caveman style in conversation: concise, accurate, no hidden omissions. Write durable project instructions in clear normal prose. Do not mistake brevity for permission to skip deliverables.
- Preserve existing state, source assets, user edits, and uncommitted work. Back up files before changing configuration.
- Update the newest `STATE.md` entry with completed work, commands and results, unresolved work, and the next action. Older dated entries remain history.
