# Rules audit - 2026-10-04

Nathan: *"audit our boyd thing to make it work more efficient and consistent and take out the conflicting
stuff really"*. Goal: one current truth per rule, code that enforces it, less wasted work.

Precedence used: Nathan's newest dated words beat older text; `spec/SAFETY_RULES.md` and his hard stops
stand; Codex-era text (AGENTS.md, docs/SOL-*, `.unlazy/`, codex-era docs) never beats Claude-era text;
a genuine conflict between two of his own statements, or a taste call, goes to "Needs Nathan" below.

Backup of every rule file touched (repo .md, spec/, docs/, config/, prompts/, both memory stores, both
skills, the /boyd command, the two Facebook task SKILL.md files): `backups/rules-audit-20261004/`
(310 files, sizes verified; `MANIFEST.txt` maps each copy to its source; git-ignored because the memory
files are personal and the repo is public).

## 1. Where Boyd rules live (inventory)

| Place | Date (last change) | Authority after this audit |
|---|---|---|
| `spec/SAFETY_RULES.md` | 2026-10-04 | binds; outranks SPEC on safety |
| `spec/SPEC.md` | 2026-10-04 | binds; the contract; section 6 = what governs what |
| `spec/NATHAN_RULES.md` | 2026-10-04 | binds; his verbatim rules for the LIVE routes + checker registry |
| `spec/HOUSE_EDIT.md` | 2026-10-04 | binds; the long-form format |
| `spec/CONTENT_SPEC.md` | 2026-10-04 | binds (subordinate); daily unit, profanity mechanics, manifest |
| `spec/REVERSE_EDIT.md`, `spec/RECORDS-API.md`, `spec/LONGFORM_EDIT.md` | 09-29 / 08-29 / 10-04 | subordinate |
| `spec/THUMBNAIL_SPEC.md`, `spec/THUMBNAIL_RUBRIC.md` | 09-29 / 09-02 | archived compositor; bind nothing (THUMBNAIL_SPEC stays because `tools/floor_stamp.py` hashes it) |
| `config/pipeline.yaml`, `config/short_floor.json`, `prompts/*.md` | 10-04 / 09-29 / 09-29 | the numbers and prompts the code reads |
| `CLAUDE.md` | 2026-10-04 | entry point; index of canonical homes |
| `STATE.md` | 2026-10-04 | running state, not rules |
| `README.md` | 2026-10-04 | wiring |
| `AGENTS.md` | 2026-10-04 | a short note for Codex sessions (full Codex-era text archived) |
| `docs/VIDEO_QUEUE.md` | 2026-10-04 | the committed case list |
| `docs/reference/**` | to 10-04 | research; informs |
| `docs/archive/**`, `archive/**`, `docs/SOL-*.md`, `.unlazy/` | - | history |
| memory `C--\memory\boyd-*.md` (10 files) | 09-28 to 10-04 | Nathan's dated decisions (canonical for posting schedule, house style, packaging method, captions, hooks, Short length, rival data, goal, queue) |
| memory `C--Users-natha\memory\` boyd-clips-*, boyd-quality-floor, boyd-source-ends, profanity-audio-yes-text-no, nathan-channels-and-accounts, gold-word-captions, youtube-upload-method, encode-rules-dont-just-fix | 08-13 to 10-04 | older decisions; trimmed to what still stands |
| project memory `C--Users-natha-Projects-boyd-clips\memory` | - | empty |
| skill `boyd-thumbnail` | 2026-10-04 | how to make titles + thumbnails |
| skill `youtube-channel` | 2026-10-04 | how to post |
| command `/boyd` (`~/.claude/commands/boyd.md`) | 2026-10-04 | session orientation |
| scheduled tasks `ttt-facebook-reels`, `ttt-facebook-comments` | 2026-10-01 | standing Facebook Page work (no conflicts found) |
| Windows tasks: Boyd Local Daily Jobs, Ollama Serve (Boyd) | DISABLED (measured) | - |
| Windows task: Boyd Judge Watch | enabled, daily 9 PM | captions-only judge scan |

## 2. Conflict ledger

Quotes are from the pre-audit copies in `backups/rules-audit-20261004/` (file:line there).

| # | Topic | Conflicting statements | Wins + why | Action |
|---|---|---|---|---|
| 1 | Publishing / scheduling | CLAUDE.md:129 "**Publishing is a hard stop.** ... requires Nathan's confirmation in that turn"; CLAUDE.md:153 "no upload/publish/schedule/A-B-C pick without Nathan saying so"; SPEC.md:28 "Publishing always needs Nathan's OK in that turn"; NATHAN_RULES.md:193 R13; STATE.md:8; youtube-channel SKILL.md:15, :63 "only after Nathan has OK'd this upload in this turn"; boyd.md:77; nathan-channels-and-accounts.md "Publishing is still a hard stop" **vs** boyd-posting-schedule.md (2026-10-01): *"What do u mean just schedule ... don't stop on stuff like this tho just always do what's best"* - scheduling checked videos into the cadence is STANDING | 2026-10-01 is his newest explicit word and names the scope. Global agreement agrees: an existing authorization covers its scope | One rule everywhere: publishing needs his OK; standing OK to schedule finished, checked videos into long-form 8 AM / Short 12 PM Central; anything else public needs his OK in that turn. Home: SPEC section 6 + memory boyd-posting-schedule |
| 2 | Titles: names and lead | CLAUDE.md:153 "No defendant names in titles" vs memory "titles lead with the person" | **Not a conflict**: "lead with the person" = a description ("20-Year-Old Handcuffed..."), never the name. Both stand | NATHAN_RULES R14 now says both, with the checks that enforce them |
| 3 | Titles: Judge Boyd + formula | PACKAGING.md:101 "**Judge Boyd** when her action or reaction is the hook"; :148 "CONFIRMED - name the judge"; youtube-channel SKILL.md:183 same; CONTENT_SPEC.md:329 example "Judge Boyd revokes bond..."; `locked_packaging.build` fallback titles "Judge Boyd Confronts ...", "Judge Boyd {action} After ..." **vs** 2026-10-01: *"judge Boyd shouldn't necessarily be front of title but you could put her in tags and description"* | 2026-10-01 | PACKAGING.md archived; skill and CONTENT_SPEC rewritten; **code fixed** (fallback titles, test added) |
| 4 | Title rules source | youtube-channel SKILL.md:180 "live title rules are spec/PACKAGING.md ... BOYD_EDITORIAL_V2"; boyd-clips-production-rules.md:65 R41 "withhold the outcome ... check_title TITLE_OK" **vs** SPEC section 5 (09-29) + R14/R61-R65 + 10-01 title lead | 09-29 / 10-01 (R41 itself was retired 09-06) | Skill points at package_case TITLES.json + the 10-01 rules; memory line removed |
| 5 | Thumbnail words | SPEC.md:214 "The thumbnail is 2-4 plain words"; NATHAN_RULES R60 (09-07) "Prefer 2-5 words", "the withheld hook ... 'What does THAT mean? I need to click'"; boyd-thumbnail SKILL.md:30 "sees the thumbnail + title together" **vs** 2026-10-01: *"the thumbnail needs to be clickable by anyone don't go off of anchored rules holding you back on what to put on the thumbnail"* (judged with NO title; riddles like "YOU'RE JUST TIMING YOUR USE" rejected; legibility caps A 5 / C 6 / B 6) | 2026-10-01 | SPEC section 5, R64 and the skill rewritten; R60 moved to the archived-routes file |
| 6 | Thumbnail method / style | NATHAN_RULES R19 "Audit the Court is the placement reference", R33 "top of frame, sentence case, pure primary yellow", R3 "A only" arrow (09-28); STATE.md:548 "Thumbnails: arrow on A only"; boyd-clips-production-rules.md:92 *"use audits title style ... and the thumbnails as well"* (08-12); AGENTS.md:35 "red arrow on the defendant" **vs** 2026-09-29 three angles: *"fire, i need every future thumbnail to come out like this ... kill the older version your version is it"* | 2026-09-29 | Compositor-only rules (35 sections) moved verbatim to `docs/archive/NATHAN_RULES-archived-routes-2026-10-04.md`; STATE line and memory line rewritten; AGENTS.md archived |
| 7 | B slot | NATHAN_RULES R64:1756 "the B slot is the defendant ALONE" vs SPEC section 5 / skill / memory "B before/after; no consequence -> defendant alone" | Both 09-29; the three-angle lock came later that day and keeps "defendant alone" as B's fallback | R64 line rewritten to the lock |
| 8 | Long-form captions | boyd-clips-production-rules.md:17 "**Shorts: yes. Long-form: NO.**" (08-11) vs boyd-captions-quality (09-29) + HOUSE_EDIT captions | 09-29 | Memory line removed, pointer added |
| 9 | Short caption look | production-rules.md:19 "one word at a time ... scale up" (08-11); gold-word-captions.md:27 "current word turns gold, unspoken grey" (09-04); CONTENT_SPEC.md:252 "Max 22 characters, 2 lines, uppercase, lower band", V3 "warm yellow, 88-105-100 % pop" (09-06) **vs** SPEC section 4 (09-28): *"the line should already have everything then red on just the word theyre currently saying"* | 2026-09-28 | Memories rewritten (GOLD WORD kept as a named past look); CONTENT_SPEC caption sections removed |
| 10 | Short length | AGENTS.md:15 "Moore's exact 45-59-second"; CONTENT_SPEC Form A/B 25-59 s; NATHANS-EDIT.md:69 "Target 6-8 takes for a 55s short" **vs** 2026-09-28: *"there shouldnt be a set limit thats literally limiting you"* | 2026-09-28 | AGENTS.md, NATHANS-EDIT.md archived; CONTENT_SPEC section 3 points to SPEC |
| 11 | Reordering / cold open | SAFETY R5 "They may never reorder it"; CONTENT_SPEC "never a rearrangement"; NATHANS-EDIT.md:45 "He reorders freely ... legal in shorts", "runway instead of opening cold" **vs** 2026-09-29 hook rule (*"all of the shorts need a really strong hook"*) - one cold open, then the story in order | SAFETY's intent (no manufactured exchange) and the 09-29 hook rule agree once stated precisely; NATHANS-EDIT is a dated observation | SAFETY R5 gains one clarifying paragraph (code `verify_cold_open` already enforces it); NATHANS-EDIT archived |
| 12 | Short end card | CONTENT_SPEC.md:26 "carries NO end card" (09-06) vs SPEC section 4 "FULL VIDEO OUT NOW + whoosh" | SPEC (newer, governs) | CONTENT_SPEC rewritten |
| 13 | Long-form format | SPEC.md:187-191 "sting fades in, then start at court is calling ... *only cut if the screen goes black*"; CONTENT_SPEC.md:50 "sting_v2.mp4, 2.6s", :67 "No music. No sound effects. No added narration ... No zooms"; CLAUDE.md:56 "Edit - pauses stay; only a black screen..."; STATE.md:544; NATHAN_RULES R49 status "OFF ... his call"; STATE.md:520 "his call whether R49 stands" **vs** 2026-09-29 house style (*"okay so every video from now on will be made like that?"*), LONGFORM_EDIT "cold open on the best moment, then the sting", 10-01 cold open with both faces, 10-03 pro editor | 2026-09-29 to 10-04 | SPEC section 4 long-form now = HOUSE_EDIT; old route named as fallback; R49 status rewritten; STATE lines replaced; CONTENT_SPEC section 2 removed |
| 14 | Intro tag + names | HOUSE_EDIT.md:56 "Nothing looks names up yet: a person sets name_verified" vs code + memory (10-01 name+age from records; 10-04 narration says the verified name) | Code and his 10-01 / 10-04 words | HOUSE_EDIT Names rewritten; stale docstring in `tools/house_plan.py` fixed |
| 15 | Narration voice | STATE.md:369 "he records the line, ElevenLabs speech-to-speech"; house-edit memory "Voice history (superseded) ... TTT Narrator" vs 2026-10-01 *"lets just go back to the basics ... the regular v4 voice"* | 2026-10-01 | STATE line and memory rewritten (no superseded text left beside the rule) |
| 16 | Rules vs judgment | CLAUDE.md:112 "**When he states a new flaw, add the rule AND its check in the same turn**"; NATHAN_RULES "How this file is used" 2; encode-rules-dont-just-fix.md:36 **vs** 2026-09-30 *"youre putting to much rules now i feel like thats what makes slop"*, *"I'm not talking about just this video"*; 10-03 pro editor (checks are safety nets) | 2026-09-30 / 10-03 | One rule in CLAUDE.md, NATHAN_RULES and the memory: write it down, fix the judgment, checks for objective defects only |
| 17 | Local daily jobs | CLAUDE.md:152 "Boyd Local Daily Jobs at 19:10 / 22:10" (runs) vs STATE.md:423 "disabled (Nathan: turn off)" and Task Scheduler (measured 2026-10-04: **Disabled**) | Measured state + STATE | CLAUDE.md states it is disabled |
| 18 | Upload procedure | CLAUDE.md:136 "`scripts/ui2.ps1`"; youtube-upload-method.md:32 "`[U2]::Click(1865, 1293)`" vs youtube-channel skill (09-29) "`tools/studio_upload.ps1`, nothing else" | 2026-09-29 | Memory rewritten; MEMORY.md line; CLAUDE.md points at the skill |
| 19 | /boyd orientation | boyd.md:16 "CLAUDE.md and `PROJECT_SOURCE_OF_TRUTH.md`" (Codex-era, archived); "retractions at the bottom of STATE.md" (moved 09-29) | Claude-era CLAUDE.md | Command fixed; memory lines added |
| 20 | Picks | SPEC.md:124 "**Nathan sees picks as quoted lines** before anything is cut" vs 2026-09-30 goal (unattended runs) and 2026-10-04 *"keep a mental note of that so we have those video to for sure make"* (VIDEO_QUEUE) | 2026-10-04 | SPEC section 3 step 4 and R50: queue first, finder, quoted rows for anything new |
| 21 | Short floor selection | boyd-quality-floor.md:48 "`tools/pick_window.py` enforces it as a build gate" ("gave away the outcome", 08-31) vs SPEC section 4 (09-21) *"end on the jail sentence"* | 09-21 (short_floor.json already marks the block retired) | Memory rewritten. short_floor.json NOT edited: changing it restamps every pending Short |
| 22 | Hard rejects | CONTENT_SPEC.md:349 "Involves a juvenile, in any capacity", victim names, "would require context", addiction symptoms **vs** SAFETY R2/R3/R4 (09-29: *"just redact"*; uncertainty resolves to accept) and approved videos (the meth nurse) | SAFETY (outranks; newer) | CONTENT_SPEC section 7 removed |
| 23 | Mild swears | profanity memory / CLAUDE.md "censor it in every text surface" vs SPEC 09-28 *"Leave them"* (ass, damn, hell, piss) | Refinement, not a conflict | Added to the profanity memory and CONTENT_SPEC section 6; `censor()` verified to leave them |
| 24 | Production model | Codex recovery board "confirmed=deepseek-flash" (checked by `tools/check_recovery_structure.py`, run by `run_daily.ps1`) vs `analysis.backend: claude_cli` since the 09-28 handback | Claude-era | Not changed (Codex-era checker, already WARN-only); see efficiency proposal P3 |
| 25 | Codex sessions read AGENTS.md | Repo-root AGENTS.md (Codex era: Audit/Sentence/Roast, red arrow, 45-59 s) was injected into every cover_gen image session started inside the repo - proven: `~/.codex/sessions/2026/10/04/rollout-2026-10-04T02-37-40-...jsonl` (cwd `out/review/2026-07-21_XiWwYFPhPn0_10206_package/work/C_3`) contains its "September 22 packaging correction" text | Current rules | AGENTS.md replaced by a short note (follow the task's brief); full text archived |

Prompt checked and left alone: `prompts/judge_moments.md` (the `--moment` route) still drops a moment that
names a minor, where SAFETY R2 now mutes instead. That route has no mute support, so dropping is the safe
behaviour; changing the prompt alone would publish the name.

## 3. Needs Nathan

1. **Title length - hard 70 or overridable?** 2026-09-28: *"if opus knows something would be better but is
   limited because of the rules then over ride it ... that goes for everything tho like titles or thumbnails or
   styles"* - the Short's title writer still accepts a named override up to 100. The long-form writer
   (`tools/package_case.py`, b18dd8b, 2026-10-01) holds 70 with no override; that 70 is my rule from the
   redo set, not his words. Suggested pick: 70 hard for both (search and feeds cut longer titles).
2. **Names in Short captions.** Memory boyd-captions-quality (2026-09-29, "forever"): *"Defendant and
   third-party names ... never in caption text"* - but the live Short renderer does not mask names (the house
   long-form does), and STATE 2026-10-04 lists "captions: show verified defendant name vs drop it (asked)".
   2026-10-04: *"the voice should always say the persons actual name"*. Suggested pick: always mask third-party
   names; show the defendant's name in captions only once records-verified - then I wire the Short to match.
3. **Do image credits and narration fall under the standing OK?** CLAUDE.md/STATE: *"Image credits: every
   thumbnail generation needs his OK"* vs boyd-posting-schedule 2026-10-01: judgment calls are mine, *"Still
   never: ... spending beyond the video work itself (e.g. Grok top-up)"*. Suggested pick: credits for videos
   from VIDEO_QUEUE are covered (one image per slot, narration once per video), anything else asks.
4. **Blur entrance on captions (R37).** 2026-08-29: blur *"PICKED"*, *"never re-introduce \fscx"*; the live
   karaoke rail (from his 2026-09-28 *"the line should already have everything then red on just the word"*)
   shows cards with no entrance effect. Suggested pick: keep karaoke as is and retire the blur entrance.
5. **The full-case `vertical_source.mp4` on every run** (his 2026-09-23 Codex-era choice: short-only bundles
   carry "a vertical source"). It is for hand recuts; the editor pages that used it were archived 09-29.
   Measured: 107 files, 25.2 GB on a C: drive at 95 % (50 GB free); ~1.76 h of logged run time across 106
   builds since 09-28 (~60 s each). Suggested pick: make it opt-in (`--vertical-source`), and readiness stop
   requiring it.

## 4. Code and config vs the live rules

| Rule | Enforced by | Status |
|---|---|---|
| Titles never open with Judge Boyd | `locked_packaging.check_titles`, `package_case` vet rewrite | **Fixed**: the no-brain fallback titles still opened "Judge Boyd ..." - `tests/test_rules_audit_2026_10_04.py` (fails on the old code, passes now) |
| No names in titles / thumbnails | `check_titles` (names), `package_case` | enforced |
| Title <= 70 | `package_case` (hard); `check_titles` (overridable) | inconsistent - Needs Nathan 1 |
| Profanity censored in text | `censor()` in captions, titles, house overlays/pages/caption fixes; mild words kept | enforced (verified by calling `censor`) |
| Not Made for Kids | `publish.py` hardcodes `selfDeclaredMadeForKids: False`; readiness requires `not_made_for_kids`; Studio by the skill | enforced (API path); Studio step is manual |
| Caption model large-v3 | Short `output.short.align_model: large-v3`; house `words_large.json` | enforced. (`transcription.whisper_model: medium` is the scoring fallback only, not captions) |
| Short length: no fixed length, <= 3 min | `output.short.max_duration_s: 180`; no 45-59 anywhere in src | enforced |
| Hook first | `payoff_editor.hook_problem`, `verify_cold_open` | enforced |
| Long-form 8-20 min | old route: `longform.py` floor/cap; house route: **nothing** | **Fixed**: `boyd house --stage render` prints a LENGTH note (`house.length_note`, tested). A note, not a refusal |
| Floor stamps (Short) | written by `render.py`; checked by nobody before posting (readiness and the skill dropped it) | **Fixed in the skill**: youtube-channel 1d runs `tools/floor_stamp.py check <short.mp4>`. Not automated in code |
| Names masked in captions | house: `names_masked`; Short: **not masked** | Needs Nathan 2 |
| Posting schedule (8 AM / 12 PM, >= 7 days ahead) | none (Studio by hand) | **unautomated** |
| Stranger test, face gate | `package_case.vet` (Claude + Grok, title removed), `face_gate` | enforced; the final verdict stays manual (R65) |
| Case selection (queue first, entertaining) | none | **unautomated** (judgment) |
| Mild swears uncensored | `censor()` | enforced |
| Codex sessions get current rules | AGENTS.md note | fixed by content; Codex still reads whatever AGENTS.md says |

Pre-existing test failure fixed: `tests/test_house_plan.py::test_find_defendant_takes_the_record_spelling_or_says_why_not`
mocked `records.confirm_defendant` without the `hearing_text=` keyword added in 64a60de, so the lookup raised
and was swallowed.

## 5. Efficiency

Measured:
- Rule text read at the start of a Boyd session: CLAUDE.md 9,517 -> 6,240 bytes; NATHAN_RULES 128,718 ->
  ~67,300 (35 archived-route rules moved out, verbatim); CONTENT_SPEC 21,470 -> 4,272; STATE.md 73,231 ->
  ~58,400 (superseded sections archived). About 97 KB (~24k tokens) less to read for the same rules.
- AGENTS.md 19,679 -> ~900 bytes. Codex reads it in every image session started inside the repo (one per
  thumbnail slot, up to 3 tries each): ~4.7k tokens of stale instructions removed from each.
- Root clutter: 26 tracked scratch files -> `archive/2026-10-04-root-scratch/`; 22 ignored logs/wavs/jpg and
  the reserved-name `NUL` file -> `_scratch/root-2026-10-04/`; 9 GATES*.md, RECOMPILED-STATE.md and 22 dated
  Codex-era/August reports -> `docs/archive/`. Root .md files 16 -> 6; docs/ top-level .md 31 -> 11 (incl. this file).

Proposals (not done - each needs his OK or would touch running work):
- P1 `vertical_source.mp4` opt-in (Needs Nathan 5): ~60 s and ~240 MB per run; 25.2 GB on C: now.
- P2 `out/review` holds 78 GB on C: (773 mp4, 79.3 GB); C: is 95 % full while D: has 107 GB free and the
  house render already needs `--workdir D:`. Move finished review folders to `D:\Boyd Clips` (move, not
  delete) once the running batch is done.
- P3 `run_daily.ps1` runs `tools/check_recovery_structure.py`, a Codex-era checker that fails 4 of 23 checks
  by design (deepseek model selection, Codex board paths) and is logged as WARN. Retire it with its test.
- P4 `tools/check_caption.py` (R60, archived route) only runs inside `selftest_all`; nothing on the build
  path calls it. Retire with R60.
- P5 Logged time since 09-28 (31.9 h of timestamps): Short render + master 5.0 h, banger finder 5.0 h,
  download 2.1 h, case-file package 1.9 h, vertical source 1.8 h, Short edit 1.6 h (39 % unclassified).
  Gaps between log lines, so a rough split; the finder and the package are brain time and the largest
  levers after the vertical source. Not optimised here: a batch is rendering in another session.
