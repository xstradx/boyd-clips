# Boyd Clips - start here

Texas Trial Tracker: Judge Stephanie Boyd's 187th District Court livestream, clipped
into one house-style long-form and one Short per case. Rewritten 2026-10-04 as a
short entry point with one home per rule (the previous version is
`docs/archive/CLAUDE-before-2026-10-04.md`; why each line changed is in
`docs/RULES-AUDIT-2026-10-04.md`).

## Read in this order

1. **`STATE.md`** - what is rendered, posted, blocked and next, with the command that
   measured each claim. Update it as you work, not at the end.
2. **`spec/SPEC.md`** - the contract. Its section 6 says what governs what.
3. **`spec/HOUSE_EDIT.md`** for any long-form; **`spec/NATHAN_RULES.md`** before
   reporting a thumbnail, title or Short as done.
4. `README.md` only when the task touches how the pipeline is wired.

## Where the truth lives

| | |
|---|---|
| `spec/SAFETY_RULES.md` > `spec/SPEC.md` > `spec/NATHAN_RULES.md` > `config/pipeline.yaml` > `prompts/` > the other `spec/*.md` | **binds** |
| memory `C:\Users\natha\.claude\projects\C--\memory\boyd-*.md` and `...\C--Users-natha\memory\` (index: each `MEMORY.md`) | Nathan's dated words and decisions |
| `docs/reference/**` | research; informs, binds nothing |
| `docs/archive/**`, `archive/**`, `AGENTS.md`, `docs/SOL-*.md`, `.unlazy/` | history (`AGENTS.md` and the SOL docs are Codex-era, 2026-09-05 to 09-27) |

When two places disagree, Nathan's newest dated words win; fix the losing place in
the same turn (edit it, don't add a note beside it). Codex-era text never beats
Claude-era text. If two of his statements conflict and you can't tell which is
newer, ask him.

## One home per rule

| Topic | Canonical home |
|---|---|
| Publishing, scheduling, daily slots (long-form 8 AM, Short 12 PM Central) | SPEC section 6; memory `boyd-posting-schedule` |
| What a banger is; which case next (`docs/VIDEO_QUEUE.md` first) | SPEC sections 2-3; NATHAN_RULES R50; memory `boyd-goal-autonomous-good-videos` |
| Short format (hook first, no set length, defendant on top, karaoke captions) | SPEC section 4 |
| Long-form format (cold open, sting, case-file intro, narration, moves, names) | `spec/HOUSE_EDIT.md`; memory `boyd-house-edit-style` |
| Titles and thumbnails (three angles, stranger test with no title, titles lead with the person) | SPEC section 5; NATHAN_RULES R61-R65; skill `boyd-thumbnail`; memory `boyd-know-case-before-packaging` |
| Captions (large-v3, every line read, names masked) | memory `boyd-captions-quality`; `spec/HOUSE_EDIT.md` |
| Profanity (audio yes, text censored; ass/damn/hell/piss stay) | `spec/CONTENT_SPEC.md` section 6; memory `profanity-audio-yes-text-no` |
| Safety (minors, contact details, outcome inversion, no reordering) | `spec/SAFETY_RULES.md` |
| Floor stamps (a Short built on an old floor is rebuilt) | NATHAN_RULES R40 (`tools/floor_stamp.py`) |
| Posting in Studio | skill `youtube-channel` (`tools/studio_upload.ps1`) |

## A video is done when

1. the case's minutes are downloaded from the source stream;
2. the long-form is the house edit (`boyd house DIR --stage render`, watched back),
   8-20 minutes, sting `D:\Boyd Clips\boyd-brand\sting_topple.mp4`, watermark on
   the body only;
3. the Short has a real hook and comes out of `boyd run` with its render watch passing;
4. the long-form A/B/C (`tools/package_case.py`, `boyd package DIR --approve`) and
   the Short cover (`boyd thumbs --approve`) exist from real frames, judged as a
   stranger would at full and phone size;
5. nothing above silently fell back - a missing piece is a bug, not a preference.

## How to work on it

- **Fix the pipeline's judgment, not the video in front of you.** Nathan 2026-09-30:
  *"I'm not talking about just this video I'm talking about when it runs and makes a
  video by yourself I need to make sure it's good"*. Prove a fix with a clean re-run.
- Write his new rule down in its home the same turn. Add a runnable check for an
  objective defect (faces, names, profanity, sync, loudness, length); taste goes to
  the editor's judgment and the watch-back, not into more rules (2026-09-30:
  *"youre putting to much rules now i feel like thats what makes slop"*). Say out
  loud which rules are not automated.
- Before showing a build: `python tools/check_rules_refs.py` and
  `python tools/selftest_all.py` both print `ALL_OK`. His verdicts go to
  `docs/verdicts/team_A_verdicts.md` the same turn.
- Entertaining beats correct (2026-10-04, *"although you did it corectly its just
  not as entertaining"*). Never swap a case down for convenience.

## Standing rules

- Publishing needs Nathan's OK; finished, checked videos are scheduled into the daily
  slots without asking per batch (2026-10-01). Details: SPEC section 6.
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
- Brain: `analysis.backend: claude_cli`, model in `config/pipeline.yaml`; the house
  watch-back judge is Codex (`analysis.watch_backend`).
- Codex automations are paused in `~/.codex/automations`; don't re-enable them.
  Windows tasks "Boyd Local Daily Jobs" and "Ollama Serve (Boyd)" are DISABLED;
  "Boyd Judge Watch" runs daily at 9 PM. Facebook Reels / comments run as Claude
  scheduled tasks (`ttt-facebook-reels`, `ttt-facebook-comments`).
- The GitHub repo is public. Other sessions work in this repo: commit named paths
  only, never `git add -A`, and run `git status` first.
