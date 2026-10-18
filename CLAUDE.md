# Boyd Clips - start here

Texas Trial Tracker: Judge Stephanie Boyd's 187th District Court livestream, cut into long-forms and Shorts.
Rewritten 2026-10-18 around Nathan's 2026-10-14 decisions. Previous entry points:
`docs/archive/CLAUDE-before-2026-10-18.md` and `docs/archive/CLAUDE-before-2026-10-04.md`.

## Read only what the task needs

1. `STATE.md`: current work, newest first. Older history is in `docs/archive/STATE-history-2026-10-18.md`;
   open it only to answer a specific question.
2. `docs/verdicts/team_A_verdicts.md`, top entries: Nathan's latest choices, verbatim.
3. `prompts/editorial_direction.md`: creative direction, shared with the pipeline's prompts. Tool choice:
   `docs/VIDEO-TOOLS.md`.
4. `spec/SPEC.md` and `spec/SAFETY_RULES.md` for product and safety rules; `README.md` for commands.

Nathan's current words outrank old approvals, memories and model-written summaries. An accepted example is
evidence about that artifact, not a template. Do not bulk-load old examples or turn each correction into a rule.

## How videos are made now (Nathan's 2026-10-14 grill, verdict ledger)

- **Fix first.** The new long-form recipe is proven case by case on the test cases ("consequences", Wade
  "allegedly"; $2 Coke not started). Porting it into the planner is still to do.
- **Long-form look: strip back.** Real in-person court-cam footage. Cold open, sting, a case card on a real
  frame (booking photo when records give one), then the hearing: courtroom on the left, Boyd on the right,
  the other side follows whoever she is talking to. Slow push-ins only on the biggest lines; light word pops,
  number callouts, one quote highlight, labels when someone new speaks; flow dissolves; a question end card.
  No desk/paper intro, banners or zoom tricks. Renderer: `tools/clean_cut.py` (plan JSON in, video out; see
  its docstring), intro: `tools/clean_intro.py`. The `boyd house` route and `spec/HOUSE_EDIT.md` describe the
  pre-Oct-14 look; use them only where Nathan asks for it.
- **Narration:** about 15-20 s of setup (who, what, what is at stake), Boyd muted under it; one bridging line
  only where a cut needs context. Names said aloud are records-verified.
- **Length:** the story decides. No eight-minute floor.
- **Shorts:** from `boyd run`. The weak spots he named: confusing hook, wrong person on screen, captions,
  drag. The hook is the strongest clear line from any speaker that makes sense to a stranger cold.
- **Case pick:** three picks with a one-line pitch each go to his phone; he taps one. In-person courtroom
  footage beats Zoom. A big live Texas trial with public footage jumps the line. `docs/VIDEO_QUEUE.md`
  (2026-10-04) is a candidate pool, not the order. Check `config/posted_videos.json` and the story ledger
  before cutting a case again.
- **Thumbnails:** real cut-outs and Codex image generation fed real frames. Three angles for the long-form
  plus a Short cover; stranger test with no title. Skill `boyd-thumbnail`; SPEC section 5.

## Release

- Nothing posts unseen. The night before, he gets a phone push with the private YouTube link and answers
  yes or skip. One post daily at 10 AM America/Chicago: long-form first, its Short the next day, once the
  long-form is public and set as the Short's Related video. Plan: `state/release_plan_2026-10.json`, run by
  the `ttt-release-nightly` Claude scheduled task (8 PM). Details: SPEC section 6, `docs/RELEASE_WORKFLOW.md`,
  skill `youtube-channel`.
- Never duplicate or move an existing public release. Holds in STATE stay until he lifts them.
- States are precise: Candidate / Ready locally / Uploaded-private / Scheduled / Published. A Windows path
  or localhost link is not delivery; he reviews on his phone.

## Standing rules

- Nathan, 2026-10-14: "please do not use vision with claude or codex anymore". Keep
  `analysis.model_vision.enabled: false`; `thumbnail_generation: true` opens only the image-generation
  session, never model review. Use transcripts, local OCR/OpenCV and DOM text. A skipped visual review is
  pending, not a pass, and not a reason to rerender.
- Image credits and ElevenLabs narration are spent only on his request for that video.
- Never "Made for Kids". Profanity stays in the audio and is censored in all text (ass, damn, hell, piss stay).
- No defendant or third-party names in titles, thumbnails or captions. Minors' names must not be audible
  either (SAFETY_RULES). `tools/clean_cut.py` has no audio mute step (checked 2026-10-18), so check the
  case's `safety.mute_spans` before rendering with it.
- Court footage is public record. Do not invent rights or privacy restrictions.
- Entertaining beats correct. Never swap a case down for convenience.
- Match the requested scope: one Short's correction uses `boyd repair-short DIR --reason "..."`; a recurring
  defect is fixed at its code layer.
- Record a durable rule only when Nathan makes one. His picks go to `docs/verdicts/team_A_verdicts.md` the
  same turn.
- Before showing a build: `python tools/check_rules_refs.py` and `python tools/selftest_all.py` both print
  `ALL_OK` (run selftest with `ANTHROPIC_BASE_URL` unset).

## Machine facts (checked 2026-10-18)

- Launcher: `python -m boydclips.cli ...` (pythoncore-3.14; the repo `.venv` lacks pytest, numpy and cv2).
  Media on `D:\Boyd Clips`; test cases in `D:\Boyd Clips\test_cases`; sting
  `D:\Boyd Clips\boyd-brand\sting_topple.mp4`.
- `config/pipeline.yaml`: `analysis.profile: api` (model `claude-opus-5-5`, billed to the API key). Claude Code
  plugins do not run inside the SDK route. Do not switch the profile as part of a media fix.
- Codex automations `boyd-*` are PAUSED; leave them. Windows tasks "Boyd Local Daily Jobs" and "Ollama Serve
  (Boyd)" are disabled; "Boyd Judge Watch" runs daily at 9 PM. Facebook reels, stories and comments run as
  Claude scheduled tasks (`ttt-facebook-*`).
- The GitHub repo is public and other sessions work here: `git status` first, commit named paths only, never
  `git add -A`.
