# Boyd Clips - start here

Texas Trial Tracker: Judge Stephanie Boyd's 187th District Court livestream, clipped
into one house-style long-form and one Short per case. Rewritten 2026-10-04 as a
short entry point with one home per rule (the previous version is
`docs/archive/CLAUDE-before-2026-10-04.md`; why each line changed is in
`docs/RULES-AUDIT-2026-10-04.md`).

## Read only the current task's context

1. `STATE.md`: current artifacts and active work. Old entries are history, not a queue.
2. `prompts/editorial_direction.md`: current creative direction, shared with the actual editor and packaging prompts.
   For tool selection or an additional motion asset, use `docs/VIDEO-TOOLS.md`.
3. `spec/SPEC.md` and `spec/SAFETY_RULES.md`: product, source truth and operational boundaries. For a house edit, also read the renderer contract in `spec/HOUSE_EDIT.md`.
4. Consult `README.md` for commands and `spec/NATHAN_RULES.md` for a specific technical check. Do not load the historical rule catalog as a creative checklist.

Nathan's current words outrank old approvals, memories and model-written summaries, regardless of which model wrote them. An accepted example is evidence about that artifact at that time. Research and archives are optional references for a stated question, never default templates. Do not bulk-load old examples or convert each taste correction into another standing rule.

Own the creative judgment: identify the strongest source-backed reason to watch, inspect the finished artifact, and fix the specific weakness before handing it over. Nathan's examples communicate intent; they do not automatically prescribe a layout or technique. Preserve what he explicitly likes when correcting one thing. Readability, a valid render and an AI score do not establish that the creative work is good. The shared brief and existing package reviews carry this reasoning; do not add another global rule catalog.

## One home per rule

| Topic | Canonical home |
|---|---|
| Publishing, scheduling, one daily 10 AM Central slot (long-form, then matching Short next day) | SPEC section 6; memory `boyd-posting-schedule` |
| What a banger is; which case next (`docs/VIDEO_QUEUE.md` first) | SPEC sections 2-3; NATHAN_RULES R50; memory `boyd-goal-autonomous-good-videos` |
| Short format (hook first, no set length, defendant on top, karaoke captions) | SPEC section 4 |
| Long-form format (clear source opening, chronological story, optional context devices) | `prompts/editorial_direction.md`; `spec/HOUSE_EDIT.md` for renderer constraints |
| Titles and thumbnails (three angles, stranger test with no title, titles lead with the person) | SPEC section 5; NATHAN_RULES R61-R65; skill `boyd-thumbnail`; memory `boyd-know-case-before-packaging` |
| Captions (large-v3, every line read, names masked) | memory `boyd-captions-quality`; `spec/HOUSE_EDIT.md` |
| Profanity (audio yes, text censored; ass/damn/hell/piss stay) | `spec/CONTENT_SPEC.md` section 6; memory `profanity-audio-yes-text-no` |
| Safety (minors, contact details, outcome inversion, no reordering) | `spec/SAFETY_RULES.md` |
| Floor stamps (a Short built on an old floor is rebuilt) | NATHAN_RULES R40 (`tools/floor_stamp.py`) |
| Posting in Studio | skill `youtube-channel` (`tools/studio_upload.ps1`) |

## A complete new video package is done when

For a bounded repair, only the requested artifact is rebuilt and reviewed. A complete new package needs:

1. the case's minutes are downloaded from the source stream;
2. the long-form is the house edit (`boyd house DIR --stage render`, with scoped technical and editorial checks recorded),
   story decides length, up to 20 minutes; the branded route uses sting `D:\Boyd Clips\boyd-brand\sting_topple.mp4`, watermark on
   the body only;
3. the Short has a real source-backed hook and comes out of `boyd run` with its technical checks recorded; unavailable model watch is `not_reviewed`, never approval or an automatic reason to rebuild;
4. the long-form A/B/C (`tools/package_case.py`, `boyd package DIR --approve`) and
   the Short cover (`boyd thumbs --approve`) exist from real frames, judged as a
   stranger would at full and phone size;
5. nothing above silently fell back - a missing piece is a bug, not a preference.

## How to work on it

- Nathan, 2026-10-14: "please do not use vision with claude or codex anymore". Keep `analysis.model_vision.enabled: false`. One exception, same day (grill, verdict ledger): thumbnails may be real cut-outs AND Codex image generation fed real case frames (`analysis.model_vision.thumbnail_generation: true`); that only opens the generation session, never model review or judging of images. Diagnose files, jobs, captions, timing and platform state with existing CLI tools, transcripts, local OCR/OpenCV and browser DOM text first. Do not replace an unavailable visual review with a pass, and do not rerender because that review was skipped.
- Match the requested scope. A correction to one Short uses `boyd repair-short DIR --reason "the requested correction"`; preserve the source, selected case, title and cover. Fix a recurring objective defect at its responsible code layer and verify it without rebuilding unrelated media.
- Record a durable rule only when Nathan actually makes one. Put current case feedback and an experiment's reason in that artifact's existing review notes; do not promote them into global instructions. Objective defects need checks; taste needs judgment and review. Use his feedback first, comparable audience results next, AI scores as advice.
- Before showing a build: `python tools/check_rules_refs.py` and
  `python tools/selftest_all.py` both print `ALL_OK`. His verdicts go to
  `docs/verdicts/team_A_verdicts.md` the same turn.
- Entertaining beats correct (2026-10-04, *"although you did it corectly its just
  not as entertaining"*). Never swap a case down for convenience.

## Standing rules

- Publishing needs Nathan's OK. On 2026-10-14 he chose one post daily at 10 AM
  America/Chicago: long-form first, its matching Short the next day. Existing public
  releases are not duplicated or moved. The full video must be public and its exact
  ID verified as the Short's Related video before release. Preserve content approvals
  and holds. Workflow ownership does not approve rejected or unreviewed content.
  The current queue timing change is authorized. Details: SPEC section 6.
- Image credits (`boyd package --approve`, `boyd thumbs --approve`) and ElevenLabs
  narration (`--approve-voice`) are spent only on his request for that video.
- Never "Made for Kids". Profanity stays in the audio and is censored in every text.
- No defendant or third-party names in titles, thumbnails or captions; the intro tag
  and narration say the records-verified name (spec/HOUSE_EDIT.md).
- Court footage is public record. Do not invent rights or privacy restrictions; quote
  a real one or say it has not been checked.
- States are precise: Candidate / Ready locally / Uploaded-private / Scheduled / Published.
  Nathan reviews on his phone: a Windows path or localhost link is not delivery.

## Machine facts (checked 2026-10-04)

- Launcher: `python -m boydclips.cli ...` (pythoncore-3.14 has every dependency; the
  repo `.venv` lacks pytest, numpy and cv2). Media and renders live on `D:\Boyd Clips`.
- Brain (rechecked 2026-10-14): active `analysis.profile: api`, SDK text model
  `claude-opus-5-5`, as selected by `config/pipeline.yaml`. Claude Code plugins do not
  run inside this SDK route. Claude/Codex model vision is disabled; old watch opinions
  are history, and unavailable review remains pending. Do not infer the live model
  from an older entry or silently switch it as part of a media repair.
- Codex automations are paused in `~/.codex/automations`; don't re-enable them.
  Windows tasks "Boyd Local Daily Jobs" and "Ollama Serve (Boyd)" are DISABLED;
  "Boyd Judge Watch" runs daily at 9 PM. Facebook Reels / comments run as Claude
  scheduled tasks (`ttt-facebook-reels`, `ttt-facebook-comments`).
- The GitHub repo is public. Other sessions work in this repo: commit named paths
  only, never `git add -A`, and run `git status` first.
