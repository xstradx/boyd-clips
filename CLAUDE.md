> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

# Boyd Clips — start here

Read `CODEX_HANDOFF.md` first, then this file. Nathan's current request governs; the handoff overrides older memory, backups, archives, STATE entries and conflicting specifications. This file supplies working details, not a competing creative recipe.

## Current direction

Texas Trial Tracker is built around Boyd's personality landing on someone, with a clear consequence. Everyday cases are the core. Choose only clear winners; do not fill a quota or hunt for big trials. Plan the package before selecting the clip. Ignore model scores; Nathan decides.

Judgment, not templates. Nathan (2026-10-25) liked Grok's 2026-10-22 thumbnails (`D:\Boyd Clips\test_cases\gun\out\gun_thumb_v2.png`, `vape\out\vape_thumb_v2.png`) for the thinking behind them, not as a look to copy: know the case, put the real defendant and Boyd at the money moment, and let the consequence be the words. Every title, thumbnail, hook and cut should be reasoned from the case the same way.

The handoff is the source of truth for titles, thumbnails, descriptions, editing, narration and Shorts. In particular:

- Titles lead with consequence or confrontation in a viewer's voice. No forced character count, movie joke, pun, invented quote or procedure-only headline. Defendant names appear in titles only for famous or already-newsworthy cases.
- Thumbnails are a real 2-up frame of the defendant and Boyd at the money moment with 2–4 words of verdict/consequence text (`D:\Boyd Clips\test_cases\thumbs.py` made the ones Nathan liked); `thumbgen/make.py` (gpt-image-2 via Codex) is an option, not the rule. Look at every thumbnail by eye: the 10-21 ones had the lawyer. The text is 2–4 consequence words and/or Boyd's verbatim grilling question in quotation marks with a question mark (Nathan 2026-10-11, confirmed 2026-10-25); nothing invented or reworded. No arrows, heavy filters or red highlights.
- Keep courtroom and Boyd together throughout. Use Gold Word captions, smooth push-ins, source-backed information cards and one consequence stamp. No red word pops or timelines. Music never plays under Boyd.
- Long-form: Boyd cold open of 15–35 seconds, one 10–15 second setup ending on a question, mugshot intro under 10 seconds, then mostly the raw hearing with chapters and lower thirds. Story decides length; no minimum or padding.
- Each strong moment gets a long-form and a Short. The Short opens on the strongest clear line, ends on the consequence, then “FULL HEARING ON THE CHANNEL.”
- Descriptions are at most two sentences. Narration is a consistent court-watcher voice with opinions, short teases before tone peaks, never a recap or over Boyd.

## Read only what this task needs

- `STATE.md`: current delivery facts and holds. Older entries are history, not new work orders or standing creative rules.
- `docs/verdicts/team_A_verdicts.md`: source feedback for the relevant case. Preserve exact user quotes; do not generalize past approvals.
- `prompts/editorial_direction.md`: concise direction consumed by the planner.
- `spec/SPEC.md`: workflow and evidence requirements; `spec/SAFETY_RULES.md`: applicable source-integrity and redaction checks, subordinate to the handoff.
- `docs/VIDEO-TOOLS.md` and `README.md`: commands and tool details, verified before use. `docs/NARRATOR.md`: voice guidance.
- `spec/HOUSE_EDIT.md` and `spec/NATHAN_RULES.md`: legacy renderer/checker references only. Do not load their old creative recipes as current instructions.

## Work sequence

1. Check `git status`; preserve other sessions' edits. Commit named paths only, never `git add -A`.
2. Check `config/posted_videos.json` and the story ledger before choosing or recutting a case. Never duplicate or move a public release.
3. Review inbox: `C:\Users\natha\Desktop\Boyd Clips\01 - Ready to Review`. Recut from `vertical_source.mp4`. If `PACKAGING.txt` exists, rewrite from it without waiting for perfect prose. Its retired A/B/C styles do not apply.
4. Read the hearing and check its audio. `tools/tone_pass.py` gives a shortlist of spots to read and watch: it ranks by Boyd's words aimed at the person (docket, plea and oath reading muted) and labels who is speaking with the ECAPA voice check. On 18 known hits it put the money line in its top 5 for 10 and ranked it first for 2, so read the whole hearing too; it is not a picker or a score gate (`research/TONE_PASS_CALIBRATION_2026-10-25.md`). Loudness and pitch did not mark money moments; use them for edit timing only.
5. Write `PACKAGE.md` before rendering: title and two alternates, thumbnail concept and exact text, cold-open line, narration beats, sourced information cards, Short hook and final consequence line. Quotes must be verbatim with source timestamps. Skip a case that cannot carry a strong package.
6. Build with the current local renderer contract (`tools/clean_cut.py`, `tools/clean_intro.py`; local Shorts can use `tools/short_cut.py`). Verify tool capabilities before relying on them. An existing route is not proof it implements the handoff. The legacy `boyd house` look requires Nathan to request it.
7. Verify captions, speaker identities, sources and mute spans. Minors' names must be muted and checked by hand. Confirm the selected renderer actually applies required mutes before rendering.
8. Before presenting a build, run `python tools/check_rules_refs.py` and `python tools/selftest_all.py` (with `ANTHROPIC_BASE_URL` unset). Both must print `ALL_OK`. Then look at the thumbnail, the Short cover and sample frames of the cold open, intro and payoff by eye, as a stranger would, and say what was looked at. Technical checks do not prove entertainment, sound quality or visual acceptance.

## Permissions and delivery

- No paid Claude/OpenAI/LLM API calls. Keep the cost ledger halted. Codex subscription use is allowed but limited.
- ElevenLabs is allowed within existing credit. Buying more credit needs authorization.
- Looking is on (Nathan, 2026-10-25, lifted the 2026-10-14 no-vision rule everywhere): before a build, thumbnail or Short cover goes to Nathan, look at its frames by eye and say what was checked. `analysis.model_vision.enabled` stays `false` only because it is the pipeline's paid-API vision stage (the spend rule above), not because looking is banned. Claude cannot hear audio: delivery is judged from the transcript, the frames, `tools/tone_pass.py`'s who-said-it labels and Nathan's ear. Nathan's own review is still the acceptance; report it as pending until it happens.
- Censor profanity in text; leave it in audio. Never Made for Kids. Do not invent or alter quotes.
- No defendant or third-party names in thumbnails, captions or descriptions. The title exception above does not authorize names there. Narration does say the records-verified defendant name and charges (Nathan 2026-10-14 and 2026-10-17; `docs/NARRATOR.md`), never a victim's or a minor's. Preserve applicable privacy mutes.
- Do not evade YouTube bot checks with browser or cookie tricks.
- No upload, scheduling or publishing without the applicable Nathan authorization. Nothing posts or schedules without his yes after watching it. Preserve holds.
- Existing cadence: approved long-form first, matching Short the following day, at 10 AM America/Chicago. Timing alone is not approval. Verify the matching public long-form and native Related video before release.
- Report exact state: Candidate / Ready locally / Uploaded-private / Scheduled / Published. A local file is not phone delivery or human acceptance.
- Daily message: under 150 words, one next action.

## Local implementation notes

Media normally lives under `D:\Boyd Clips`; verify the task's actual paths. Use `python -m boydclips.cli` only after checking the selected route's costs and behavior. Do not switch `config/pipeline.yaml` profiles as an incidental fix. Leave paused automations paused; inspect live state before reporting a schedule.

Boyd's term ends December 31, 2026. Preserve the back catalogue under the handoff's archive direction; the post-term content plan remains undecided.
