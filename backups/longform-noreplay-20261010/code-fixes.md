# Code fixes, 2026-10-07 (team review of the five Shorts and the five repairs)

Scope: only `src/boydclips` and `tests` changed. Each changed file was first backed up to `backups/team-fixes-20261007/`. Nothing was committed, staged, stashed or reset. Tests ran with `TEMP`/`TMP` = `D:\tmp\boyd`.

**Final totals:** full suite `python -m pytest tests -q -p no:cacheprovider`: **1694 passed, 3 skipped, 0 failed**. `tools/check_rules_refs.py`: ALL_OK. `tools/selftest_all.py`: 29/29, ALL_OK. New regression tests are in `tests/test_team_fixes_20261007.py` (18 tests) and `tests/test_held_short_repair.py` (+6 tests).

Side note: during the run another session edited `src/boydclips/pipeline.py` (the rival-banger block) and `banger_finder.py` at 23:29. That edit landed while the suite was running and caused two transient line-number failures in `test_produce_failure_record.py`. They pass when re-run. My edits do not touch that block.

## Original defects

### 1. End-card whoosh: present, not missing
- **Measured.** In all five delivered files, cross-correlating `whoosh.wav` (trim 0.076-0.284 s) against the last 4 s gives NCC 0.957-0.998. The whoosh sits 1.86-1.93 s before the end, at the card's start. The render receipt shows about -12.4 dBFS, with a rise of about +7 dB over the speech before it. The audio in 100 ms steps confirms it: loud at the card start, then exactly -180 dB (digital zero) for about 1.6 s.
- **Cause of the silent tail.** This is by design and not a lost whoosh. The card starts at `speech_end_s` and is held on screen for `min_s` = 2 s. `render_short` freezes the last frame (`tpad=stop_mode=clone`) and pads the audio with digital zeros (`apad`) for `hold_s` (`cta.end_card_audio`). The 208 ms whoosh (190 ms at 1.1x) plays at the card's first frame, then the hold is silent.
- **Why the validator passed:** `cta.verify_whoosh` correctly finds the whoosh at the card start (NCC 1.00, lag +5 ms). Nothing is missing.
- **Change:** no change to the audio. A silent held card is a taste decision for Nathan. Options: a room-tone bed under the hold, a shorter `min_s`, or let the clip play instead of freezing.
- **Test:** `test_the_mixed_whoosh_lands_at_the_card_and_the_hold_is_silent`. It runs the real `end_card_audio` filter through ffmpeg. Positive check: the whoosh is audible at the card start. Negative checks: the same file judged for a whoosh 1 s earlier, and speech without the mix, both fail. It also pins down that the hold is silent.

### 2. Body caption frozen over the end card (02 robbery, 03 target)
- **Cause:** `render.py` burned `ass=captions.ass` and then added `tpad` clone. The cloned last frame already carried "FOR ANY TIME SERVED.", so it stayed on screen for the whole hold. A second, smaller cause: the last card's `clear_s` ran 0.26 s past the card start.
- **Change:**
  - `render.py:4119-4122`: the hold is now cloned before the captions are burned.
  - `captions.clear_before` (`captions.py:1024`), called at `pipeline.py:2067`: every caption clears by the end card's start. A word still being revealed keeps its own clear time.
- **Tests:** `test_the_held_frame_is_cloned_before_the_captions_are_burned` (with a no-hold control) and `test_the_last_caption_clears_when_the_end_card_comes_in`.

### 3. Single-word caption cards
- **Current code still produced them.** Replaying the burrito stream gives `['THE','WRONG'] ['TIMING.']`. Cause: a measured pause of `pause_break_s` or more is a hard break (`payoff_editor.caption_hard_breaks`). "TIMING." sat between a 0.9 s pause and a speaker change, so `_single_ok` counted it as a "lone" word.
- **Change:** `payoff_editor.caption_hard_breaks` (around line 556-590). A pause break is dropped when it would leave exactly one word between it and the next real boundary (a cut, a speaker change or another pause). Cuts and `>>` markers are untouched. Burrito now reads `THE WRONG TIMING.`.
- **Tests:** `test_a_pause_break_never_strands_one_word_on_its_own_card` (end to end through `plan_captions`) and the control `test_a_pause_break_with_room_on_both_sides_still_ends_the_card`.
- **Not fixed:** burrito's "IT" / "WAS IT WAS" / "REJECTED". These are one-word runs labelled `unknown`/`other`. That is a speaker-attribution problem, and no neighbour rule is safe: "IT" is 0.54 s after Boyd but belongs to the answer.

### 4. Test failures
- **Mock in manifest.** `llm.backend_str` (`llm.py:931`) accepts only a real non-empty string. `llm.routing` uses it for model and backend name, and `supports_images` is kept only when it is a bool. `pipeline.py:3299` uses it for `analysis_model` and falls back to the configured model. The 7 failing tests pass, and no test was weakened.
- **end_card None vs 'FULL VIDEO OUT NOW'.** The manifest records the end card the render actually verified, so the test stub was wrong: it recorded no card. `tests/test_short_only.py` now stubs a recorded card (`TEXAS TRIAL TRACKER`) and asserts the manifest copies it.

### 5. `test_house_cli.py` disk failures
- These were environmental: C: was low on space. They now pass, after C: was freed. Not changed.

## Added by the coordinator during the repairs

| Defect | Cause | Change | Tests |
|---|---|---|---|
| Held repair refused bounded sections (target, robbery) | `_held_inputs` required the section to cover the whole hearing | Section must overlap the hearing. Window clamped to source coverage; plan must lie inside it. Records `hearing_window_s` / `source_window_s` (`short_repair.py` around 98-140) | `test_bounded_section_that_starts_inside...`, `..._misses_the_plan_is_still_refused` |
| Render-only folders (mother, burrito) not repairable | No manifest and no FAILED.json | `_rendered_record` (`short_repair.py:57`): uses the folder's `short_render_result.json` plus the store's hearing window | `test_a_render_only_folder_is_repaired...` |
| Repair `--reason` never reached the caption proof | `caption_proof.proof` ignored `case["edit_request"]` | Prompt gets a REQUESTED CORRECTION section (`caption_proof.py:429`). Cache key includes the request (`:731`). The second listen still decides | `test_the_repair_request_reaches_the_caption_proofreader` |
| "Y 'ALL" / "MA 'AM" | Aligner splits contractions; joiner added a space | `captions._CONTRACTION_TAIL` merges in `normalize_stream` (`captions.py:252`). `caption_proof.norm_tokens` compares them as one word | 3 tests |
| Like/subscribe pop-up covered the defendant's reply | `engage.plan` avoided only zooms and faces | Non-judge beat spans are also kept clear (`engage.py:328-332`) | `test_the_nudge_never_covers_the_defendants_reply` |
| End card said FULL VIDEO OUT NOW on Short-only cases | The brand card existed only as a config hack in `render_finish.py:179` | `cta.result_has_longform` / `with_end_card_text` (`cta.py:92-106`), applied at `pipeline.py:1754`. Repair passes `related_longform` from the original manifest | `test_full_video_card_only_when_a_longform_exists`, `test_a_repair_keeps_the_end_card...` |
| Disk filled mid-render | No preflight | `render.disk_preflight` (`render.py:39`) at the start of `_short_banger`, on the review and temp drives (`output.short.min_free_gb`, default 3) | `test_disk_preflight_refuses_a_nearly_full_drive` |
| "I HAVE NO EXCUSES" showed as "EXCUSES" | "stacked" rule treated timed words sharing one start as auto-caption junk | Kept when ends rise and run into the next word; starts spread (`captions.py:389`). New QC gate `SPOKEN_WORDS_CAPTIONED` (`:1124`) holds the Short if timed words are dropped | `test_timed_words_on_one_start_keep_their_card`, `test_caption_qc_fails_when_timed_spoken_words...` |
| Defendant's reply 25 LU under Boyd, "nothing to fix" | `min_speech_s` = 3 s excluded the 0.45 s reply | `min_level_speech_s` = 0.4: gain-only lift, capped at `max_lift_db` (`audio_clean.py:61, 499`). Verify still decides | `test_a_brief_reply_far_under_the_judge...` |
| Repair fell back to an unrelated rule cut (games) | `_brain_cut` returned the rule cut after 3 rejected tries | With `repair_request`, refuses with the guardrail reason (`payoff_editor.py:1974, 2136`). The no-brain check sits only at the final plan call (`pipeline.py:1897`); an earlier version blocked the pre-plan and was fixed the same night | `test_a_repair_refuses_instead_of_shipping_the_rule_cut`, `test_a_repair_request_does_not_stop_the_transcript_only_pre_plan` |
| Fonts path broke across drives | `os.path.relpath` raises across drives | `render.ffmpeg_fonts_dir` (`render.py:28`): relative when on the same drive, otherwise escaped absolute `C\:/...`. Used in render and cta, and in two test helpers | `test_fonts_dir_works_when_the_work_folder_is_on_another_drive` (real ffmpeg load) |
| Crash left REPAIR.json "running" and the lock in place | A killed process never runs `finally` | Receipts record the pid; the next repair marks a dead one "interrupted". `case_lock.pid_alive` (psutil). A busy lock now says whether its owner ENDED. It is still never auto-deleted (module design: children may still run) | `test_a_killed_repair_is_marked_interrupted...` |
| "And so because" dropped | `_CUT_LEAD` trimmed "because" as filler | "because" removed from `_CUT_LEAD` (`payoff_editor.py:685`) | `test_a_cut_lead_trim_never_leaves_a_mid_sentence_entry` |
| Burrito's reviewed cut_omit and defendant_x lost on repair | They lived only in `render_finish.py` | `short_repair.case_overrides` reads `case_overrides.json` in the review folder and copies it into the attempt. Written for burrito: `out/review/2024-08-15_DvhWK_BfG6A_11900_short_only/case_overrides.json`. Mother needs none (no omit, no x) | `test_a_repair_applies_the_cases_reviewed_overrides` |
| Brain's edit tries not saved | None | `pipeline._short_banger` writes `brain_edit_tries.json` (each reply and the guard feedback it was given). The feedback already reached the brain on tries 2-3 | none (logging wrapper; not unit-tested) |

## Reported, not changed
- **No-fallback scope:** applies to repairs only (`edit_request` / `repair_request`). A normal `boyd run` can still ship the guarded rule cut, which keeps its own hook, ending and dangling checks. This was not widened.
- **Not done, because no clean, testable rule was found:**
  - minimum on-screen hold for one-word replies (`_clear_time` already holds to the next card minus the gap);
  - turn-initial "I" given to Boyd;
  - "yes ma'am" keeping Boyd's label after `--break-at`;
  - counsel labelled as the defendant;
  - burrito's `unknown`/`other` speaker flicker;
  - repair keeping `previous_edit` unless asked (the editor already receives `previous_edit` and the request);
  - the assembled target cut overrunning the brain's notes: the brain picks whole lines and its notes are not instructions; breaks are needed for trims.
- **Whoosh hold silence:** see defect 1. A taste choice for Nathan.

## Late addition: the assembled cut diverged from the brain's plan (burrito runs 1-2, target run 1)

- **Root cause, three parts:**
  1. **Omitted rows were offered.** The burrito case file's verified visual moment (12330.72-12353.92) added its lines to the brain's candidate rows without the `cut_omit` filter. The omitted "cigar time..." (12353.489) and "reac" rows therefore came back as numbered rows 29-30, while rows 27-28 (unheard) were missing.
  2. **The brain counted instead of reading `n`.** The brain counted rows instead of reading each row's `n`. It meant "29-35 = regards ... charge." but named 29-30 = cigar/reac. `_brain_cut` silently dropped any number not offered, so the shift went unnoticed.
  3. **The ending check judged the last transcript fragment, not the sentence.** The transcript split counsel's sentence into "...proceed with the" and "charge.". The bad-ending trim removed "charge." (under 3 words), then the now-dangling line, so the Short ended on "Stop this foolishness."
- **Change (`payoff_editor._brain_cut`):**
  - `cut_omit` is applied after every way a line reaches the brain (visual events, `--offer`).
  - A keep that names numbers which were not offered goes back to the brain as feedback, listing the nearby rows' `n@start` values. It is no longer silently dropped.
  - The ending and fragment checks judge the joined last sentence: adjacent lines no more than 1 s apart, where the earlier line does not end a sentence.
  - `pipeline` now also saves the offered rows (n, start_s, speaker, text) in `brain_edit_tries.json`.
- **Tests:**
  - `test_reviewed_omissions_are_never_offered_and_a_miscounted_keep_is_sent_back`
  - `test_a_split_last_sentence_keeps_the_brains_ending` (with a one-word-fragment control)
- **Totals after this change:** 1700 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.
- **Not reproduced:** the exact real line list. Only the offered row count was saved, so the brain's view was rebuilt from its reason text and the assembled beats. Rows are now saved, so the next run can be checked directly.
- **Tattoo line:** the mid-sentence tattoo line came from the brain asking for a word-level trim. The editor keeps whole lines only, so the line was kept whole.

## Late addition 2: burrito run 3 still ended on "Stop this foolishness."

- **Evidence:** in `repair_65d089da9a/brain_edit_tries.json` the brain kept rows 34 ("Yes, I spoke ... proceed with the", 12383.40) and 35 ("charge.", 12385.96) correctly, but `_brain_cut` returned 15 lines without them.
- **Root cause:** `--break-at 12385.96` broke after the last word that starts 0.15 s or more before it, which was "the". That gave the line "...proceed with the" `forced_end=True`. `_ends_sentence` treats `forced_end` as a sentence end, so the new last-sentence join did not join the two lines. "charge." failed the 3-word rule on its own, and then "...with the" failed as dangling, so both were trimmed.
- **Change (`payoff_editor`):**
  - `_cut_breaks` moves a break to the sentence end when that end is no more than 2 words and 1 s away.
  - The ending's last-sentence join judges the words (punctuation and the aligner's sentence ends) instead of `forced_end`.
- **Also fixed: card "TEXT. REGARDS" across the cut at 47 s.**
  - Cause: `normalize_stream` merges split tokens ("y" + "'all", and hyphen tails), which shortens the stream. `map_hard_breaks` then read the caller's cut positions against the shorter stream, so every cut after a merge landed one word late.
  - My contraction join made this happen more often; the hyphen merge already had the same fault.
  - Change: `captions.stream_positions` maps cut positions through the merges, using each entry's `pos`.
- **Tests:** all three use the real run-3 words.
  - `test_a_break_just_short_of_the_sentence_end_snaps_to_it`
  - `test_a_forced_break_line_still_joins_its_sentence_at_the_ending`
  - `test_a_merged_contraction_never_moves_a_cut_onto_the_next_card`
- **Totals:** 1703 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.
- **Expected result:** with `--break-at 12386.6`, with `12385.96` (now snapped), or with no break, the counsel line ends on "charge." and is kept as the ending.

## Late addition 3: mother repair_6fc9e493e3 caption defects

- **D2, the "I" in "I said no contest" was missing.**
  - Cause: the pronoun-restart rule in `captions.clean_disfluencies` treated "I mean I" like "I just I" and removed the second "I". The new SPOKEN_WORDS_CAPTIONED gate only checked the "stacked" rule.
  - Fix: verbs that take a whole clause (mean, think, guess, know, believe, feel, suppose, hope, swear, thought) join the reporting-verb exception, so the pronoun after them is kept as a subject.
  - The gate now also fails when a restart or stutter removes a word that was heard for 0.3 s or longer. A real stutter is quick; this "I" lasted 0.76 s.
- **D1, "YOUR MOTHER I" on Boyd's card.**
  - Rule, in `captions.normalize_stream`: a single word labelled with the previous speaker moves to the next speaker when both of these hold:
    - it starts 0.8 s or more after that previous speaker's last word ended;
    - the next speaker's word starts within 0.15 s of it.
  - Speakers labelled unknown are never changed.
  - Result on the real words: Boyd's card reads "YOUR MOTHER", and the defendant's cards read "I MEAN" / "I COULD SIT" / ... / "I MEAN I" / "SAID NO CONTEST SO". All QC gates pass.
- **The repair re-added a 14 s rant** (`_repair_stretch_edges`).
  - Fix: in a repair, edge growth adds only lines of up to 4 s (`REPAIR_EDGE_MAX_S`). A longer line is not added; the mid-sentence check sends the reason back to the brain instead.
  - Normal runs are unchanged.
- **Tests:** 4 new tests, using the real mother words where it applies, each with a control.
- **Totals:** 1707 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 4: burrito run 4 leftovers (repair_ae1b221053)

1. **"Y'ALL ARE MY SONS."**
   - The proofreader suggested "sons" as an optional fix and said to keep "son." unless the second listen heard the plural.
   - The second listen was split. The large-v3 narrow windows and the medium.en context window heard "sons". The medium.en wide window heard "son" unprompted at p 0.71, and the large-v3 wide window heard "son" at p 0.43.
   - `combine` accepted the fix because one decode heard it unprompted. The independent ear's dissent did not count, because a rejection also required the prompted decode to fail.
   - Fix: `caption_proof.combine(primary=...)` now returns unverified ("ears disagree") when an independent ear (not the transcript's model), unprompted and confident (p 0.5 or more), prefers the original. An unverified optional fix is not applied, so "son." stands.
   - Test: replays the real recorded listens. The old rule accepts the fix, the new rule does not, and a control without the dissent still accepts.
2. **Counsel captioned as the defendant.**
   - No clean automatic rule exists. Counsel stands in the defendant's tile, and the lip score for the defendant moved during counsel's words (`lip_def` 1.5-1.8 on "Yes, I spoke with"), so both lips and voice point the wrong way.
   - Added a narrow, explicit mechanism instead: `case_overrides.json` `"speaker_overrides": [[start, end, label]]`. It is applied after attribution (`diarize.apply_speaker_overrides`, `pipeline._short_banger`) and recorded word by word in `short_editor.speaker_overrides`.
   - Written for burrito, in the original folder and in repair_ae1b221053: `[[12383.4, 12386.7, "other"]]`. The "other" speaker is shown in grey, straddling the divider line.
3. **Lone "IT" / "REJECTED".**
   - Rule in `captions.normalize_stream`: a run of words labelled unknown takes the previous speaker when it continues that speaker's sentence (the previous word does not end with . ? ! and the gap is 0.6 s or less). Otherwise it takes the next speaker if the gap is 0.6 s or less.
   - On the real words the stutter becomes one card, "IT WAS REJECTED", with no one-word cards.
   - The repeat cleaner drops the "it was, it was" repeats. That is a different presentation from the operator's suggested two cards, so check it on review.
- **Totals:** 1711 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 5: mother flash card; target ending regression

- **Mother run 3: the "I MEAN" card was on screen 0.12 s.**
  - Cause: fast speech. "I MEAN I" and "I MEAN I COULD" end on glue boundaries the planner forbids ("subject dangles", "auxiliary attaches"), so "I MEAN" was the only legal card.
  - The flicker penalty was flat, so it could not prefer a longer-lived card.
- **Changes, in `captions`:**
  - The flicker penalty is now graded.
  - `_unflicker` re-splits a card that would be replaced in under `MIN_VISIBLE_S` (0.25 s), together with the next two cards of the same speaker (no cut between them). It chooses 2-4 word cards that keep the shortest-lived card up longest; readability wins over the glue rules here.
  - New QC gate `CARD_VISIBLE`.
  - Real result: "I MEAN I COULD" (0.32 s) / "SIT HERE AND SAY" (0.60 s).
- **Target: the plan dropped the brain's rows 47-49.** I introduced this regression with the burrito ending fix.
  - Cause: the last-sentence join ignored every `--break-at` boundary. Rows 47-49 were joined into one span starting "when really what...", `_QUESTION_START` matched "what", and the ending trim removed all three rows.
  - Fix: a `--break-at` line end now counts as the end of a thought, unless the line stops on a dangling or fragment word. Burrito's "...proceed with the" still joins "charge."; target's three lines stay separate.
  - For a multi-line joined span, a question is judged by its own closing "?", not by a "what" in its first words.
- **Tests:** real-shaped tests for target rows 42-49 and mother's fast "I mean I could"; the burrito tests still pass.
- **"And so" at target 10976.72:** not changed. The cut-lead trim (bHAuH5U4NYI:8338) deliberately removes "and/so/well" at the start of a stretch after a cut. The line now starts "because of you and your mother, a five year old and the other children had to sit...", which is a complete sentence. Keeping "And so" would mean reversing that standing rule.
- **Totals:** 1713 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 6: games run 1 and target run 2

- **Games, "I JUST WENT" dropped.**
  - Cause: the word_stream builder snapped the line's first word "I" (3818.40) to the end of a measured silence that lies after "just went" (3818.925). The clamp that keeps output times in order then put I / just / went on one instant, and the cleaner dropped them as "stacked".
  - Fix in `payoff_editor`: after the snaps, times are put back in reading order. Words the transcript times apart keep at least a 40 ms step. Each word_stream row now also carries the transcript's own time (`tx_t`).
  - Safety net in `captions`: a stacked group whose transcript or source times differ by 0.1 s or more is kept as spoken speech. SPOKEN_WORDS_CAPTIONED fails if such a group is dropped.
  - A test reproduces the snap, and it fails without the fix.
- **Games rows 599 and 633 were never offered.**
  - Cause: the 320-line brief cap. `--offer` protected only the named line.
  - Fix: offered lines now bring their ±2 neighbours past the cap, as case-file citations already did.
- **Games original folder (no FAILED.json, no short_render_result.json):** repair now recovers a Short-only folder from its own `short_plan.json` case key and the store's hearing window. It still refuses when no `short.mp4` exists.
- **Target run 2.**
  - **Dropped words.** "ma'am" and "all right" were dropped by the same snap mechanism: all three landed on 11005.99. They are now kept by the 40 ms step and by the `tx_t` safety net, and the gate catches the case.
  - **"yes ma'am" labelled Boyd.** No clean automatic rule. `case_overrides.json` `speaker_overrides [[11004.0, 11005.1, "defendant"]]` is written to target's original folder and to repair_43ea163646.
  - **Unpunctuated last caption.** The Short's last caption word now gets a period when it has no end mark.
  - **Washed-out fades.** Caption fades are capped at one-eighth of the card's on-screen time (previously a fixed 120 ms in and 100 ms out). Long cards are unchanged.
  - **"JUST HER CHILD" and "WOULD ABOUT INVOLVE" are left as they are.** The second listen heard "just" unprompted on both models (p 0.97 and 0.68). For "about", the wide large-v3 window heard "about" and the exact window heard "with a bot". The audio has the words, so the proofreader's changes were rightly rejected.
- **Totals:** 1720 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 7: opening-line stranger test, grey "other" captions, target "ma'am" snap

- **Opening-line stranger test** (Nathan 2026-10-08, standing order; prompts/editorial_direction.md).
  - Check: after the brain's edit passes its other guardrails, `payoff_editor._brain_cut` runs a separate cold call (`analyzer.short_cold_check`, `COLD_CHECK_PROMPT`, version cold-opening-2026-10-08-v1). That call sees only the opening line.
  - On a fail, the brain gets the reason and its own hook_alternatives, inside the 3-try budget. If no opening passes, it is a HOLD ("no opening passed the stranger test"), never the rule cut. A check that cannot run counts as a fail.
  - Recorded in `plan.story.opening_check` (every try), in `short_editor.opening_check`, in the render_watch story context, and as a REVIEW.txt line.
  - Tests: 4 with a fake brain.
  - One real call per line, Opus profile (claude_cli, claude-opus-5-5), all correct:
    - "What was in that burrito?" FAIL
    - "you throw it so hard at your brother ... eye?" PASS
    - "Why did he do it?" FAIL
    - "Why are you hitting your mom?" PASS
- **Grey "other" captions.**
  - SPEC §4 says: "Anyone else ... is "other": grey captions on the seam."
  - The grey colour was chosen by the card's side only. With glide every card is centred, so it never fired.
  - Fix: `render._seam_or_primary` picks the seam colour for speakers other/unknown in both glide paths. Test included.
- **Target "ma'am".**
  - Cause: the silence snap moved the defendant's quiet "ma'am" (transcript 11004.76) to the silence end at 11005.99, onto Boyd's "all right".
  - Fix: a snap never carries a word past the next different speaker's first word; when it would, the word keeps its own time.
  - Tests: banger-script reproduction with a control, and the real target words captioned "YES MA'AM" (defendant) / "ALL RIGHT I'M ..." (Boyd).
- **Hook word "WAS" lit early (burrito run 5): not changed.** The aligner gives "was" 12297.77-12298.99, a 1.22 s word with the pause folded in. No measured silence lies inside it at -45 dB, so there is no evidence of its true onset. Any fixed offset (for example end minus 0.4 s) would be a guess, so I left it.
- **Totals:** 1727 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 8: reviewed line starts, readable grey, word fixes, cover tiles (Nathan-approved, 2026-10-08)

1. **Reviewed line start.**
   - New `case_overrides.json` key: `"line_starts": [[source_s, reason]]`.
   - `payoff_editor._line_starts` / `_banger_lines`: the line containing that word starts there, and the words before it in that line are dropped.
   - The line is marked `reviewed_start`. That makes it exempt from the mid-sentence-start guard and from edge regrowth, but only for that reviewed line.
   - Each start applied is recorded in `plan.notes`, with the words it dropped.
   - Burrito's original folder now has `[[12288.41, "reviewed opening ... drop 'he says that'"]]`.
   - Tests: the real run-7 words open on "you" and drop "he says that". Control: without the entry the line still opens "he says that". An unreviewed mid-sentence start still pulls its sentence back.
2. **Grey "other" captions.**
   - `config/pipeline.yaml` `seam_color` is now `&H00D0D0D0` (#D0D0D0, previously #BEBEBE); the config was backed up first.
   - Other-speaker cards already share the Rail style's outline (6) and shadow (2); there are no `\bord` overrides on any card. A test checks that the grey is light but not white and that other cards keep the full outline.
   - SPEC §4 ("grey captions on the seam") still holds.
3. **Reviewed word fix.**
   - New `case_overrides.json` key: `"word_fixes": [[source_s, heard, corrected, reason]]`. `captions.apply_word_fixes` applies it after the caption proof, so the proofreader cannot veto it. Caption text only; the audio is untouched.
   - Each entry is recorded in `short_editor.word_fixes`. If a reviewed fix finds no word, the Short is held.
   - Robbery's original folder has `[[7853.351, "excuses", "excuse", ...]]`.
4. **Cover tiles.**
   - `cover_gen.short_tiles(review_dir)` reads the Short's verified tiles (short_render_result.json `short_editor.tiles`: top = defendant, bottom = Boyd).
   - `thumbnail.prepare_packaging_frames` uses them instead of the two-tile detector whenever they exist.
   - A test checks that the detector is never called and that Boyd's verified crop is the one used.
- **Totals:** 1732 passed, 3 skipped. check_rules_refs and selftest_all: ALL_OK.

## Late addition 9: long-form prep on a 3-tile Zoom grid (robbery)

- **Problem:** `tools/house_prep.py` refused the robbery hearing ("only 0 usable probe frames ... not the Zoom 2-up layout"). Its probe filter and layout step assumed a 2-up with a letterbox band.
- **Changes (`tools/house_prep.py`):**
  - `probe_times()`: when the 2-up filter leaves fewer than 5 probes, prep retries as a grid and rules out only black frames.
  - `tile_kind()`: accepts a 2-up (2 tiles) or a verified grid (3 or more tiles, Boyd verified by face, defendant chosen). It still refuses an unverified Boyd, a single camera, or an ambiguous defendant.
  - In grid mode the defendant tile is the one the Short verified (manifest `short_editor.tiles`, via `short_tile_rects` / `short_defendant_scores`). Without that, the long-form's own whole-hearing speaking measure picked the jail-camera participant.
  - The layout step skips the letterbox-band refusal and full-camera detection for a grid. Per-tile camera-off detection is kept.
- **Tests:** `tests/test_house_prep_grid.py`. Fixtures are real layout-scan thumbnails in `tests/fixtures/house_prep_layouts.npz`. The real-identify test uses a labelled speech stub.
- **Real prep (no render):** the robbery hearing gives tiles grid, Boyd [18,12,612,338], defendant [644,12,620,338] (courtroom); layout and crops OK.
- **Suite:** 1 unrelated failure, `test_audience`. `research/AUDIENCE_LESSONS.md` was edited by another session at 16:28.
- **selftest story_ledger:** fails because 17 superseded `short_raw.mp4` files that the ledger still lists were deleted in the C: cleanup.

## Late addition 10: `claude -p` prompts on stdin; tile cache footprint (2026-10-08)

- **`boyd package` "[WinError 206] The filename or extension is too long".**
  - Fix in `planning_agent.run`, the argv path both package_case calls use: the prompt now goes on stdin. The shared direction is appended only when the caller's prompt lacks it; it used to appear twice.
  - The real CLI reads stdin with these flags; checked with an "STDIN_OK" reply.
  - Already on stdin: llm ClaudeCliBackend, footage_finder, the codex paths, image_gen.
  - Left alone: `src/boydclips/grok.py` still passes its prompt in argv, because the grok CLI's stdin handling was not verified.
  - Tests: `tests/test_planning_agent_stdin.py` covers a 45k-character prompt and a short prompt. Two package tests now read the prompt from stdin.
- **Tile cache.**
  - Location: `tilecache.ROOT` now comes from `BOYD_TILECACHE_ROOT`, then `paths.tilecache` (added to `config/pipeline.yaml`, default unchanged), then the old default.
  - JPEG quality: now 90 (was 95; override with `BOYD_TILECACHE_QUALITY` or `output.longform.tilecache_jpeg_quality`).
  - Measured on 12 real robbery tiles, size per frame and SSIM against the uncompressed tile:

    | Quality | Size per frame | SSIM (mean) | Size vs q95 |
    |---|---|---|---|
    | q95 | 241 KB | 0.9985 | 100 % |
    | q90 | 160 KB | 0.9973 (min 0.9971) | -34 % |
    | q85 | 127 KB | 0.9963 | -47 % |

  - Spans: when the house folder already has an EDIT_PLAN.json, house_prep caches only the span minus the plan's cuts (±2 s), and tilecache.py accepts several `--span`s. On a first prep there is no plan yet, so the whole span is still cached. The renderer computes any uncached frame live.
  - Tests: `tests/test_tilecache_settings.py`.
- **Full suite:** the remaining failures with TEMP on D: are environmental. D: has 1.1-1.4 GB free, so the disk preflights (house_cli and the Short's 3 GB check) refuse. With TEMP on C: (30 GB free) those files pass.

## Late addition 11: the tile cache runs after the edit plan (Nathan-approved, 2026-10-08)

- **Prep.** `tools/house_prep.py` prep no longer builds the tile cache. Tiles, layout, crops, track and words still run before the plan, as before.
- **New entry point.** `house_prep.py DIR --tilecache-only [--plan EDIT_PLAN.json]` caches only the spans the plan keeps: span minus cuts, ±2 s. It writes `TILECACHE.json` and never `PREP.json`, so the plan's input fingerprint (`PLAN_INPUTS.json`) stays valid. Frames already cached, at any quality, are kept. A frame left missing is not fatal, because `house_longform` renders uncached frames live.
- **Render chain.** `house.render_cmds` now runs check, then tilecache, then preflight, intro, layers, chunks.
- **Tests:** `tests/test_tilecache_settings.py` (render order; plan spans only; PREP.json unchanged; an incomplete prep refuses). `tests/test_house_cli.py` step lists were updated for the new step.
- **Dry check (no build, no render)** on `2024-01-05_tLU1eJWHqs8_6000_house`: 8 plan ranges, 21,810 of 25,740 frames (85 %), 0 missing. The saving depends on how much the plan cuts. The mother folder was not touched.
- **Totals:** 1743 passed, 4 skipped (TEMP on C:). check_rules_refs and selftest_all: ALL_OK.

## Late addition 12: long-form pipeline defects from the mother run (2026-10-08)

1. **`boyd package` without PYTHONPATH=tools.** `tools/package_case.py` puts its own `tools/` folder on `sys.path`, so `feed_check` imports when the CLI loads the file directly. Test: `tests/test_package_cli_path.py` runs a subprocess with only `src` on PYTHONPATH.
2. **Silent dialogue opening.** New `house_plan.check_opening_mode`:
   - `opening.mode` 'dialogue' renders no narrated case-file intro. Without a stated `opening.reason` of at least 4 words it is a blocker.
   - With a reason, it is shown as a warning, "NO NARRATED INTRO: ...".
   - Narrated mode is untouched.
   - Test in `tests/test_house_plan.py`.
3. **Speaker labels past the Short.**
   - House prep has a new "speakers" step after words. When the Short's `speakers_words.json` misses the house span by more than 5 s at either end, `diarize.attribute_words` labels the whole span. It uses the large-v3 words, the faces from the tiles step and the span as its region.
   - The result goes to `house/speakers_words.json`, and PREP.json and plan_fields are pointed at it. The Short's own file is untouched and recorded as `speakers_words_short`.
   - `house_plan.case_name_terms` falls back to the review folder's manifest for name masking.
   - Tests in `tests/test_house_prep_grid.py`.
- **Totals:** 1747 passed, 4 skipped (TEMP on C:). check_rules_refs and selftest_all: ALL_OK.

## 2026-10-10 Long-form hook upgrades enforced in code (tools/house_plan.py)

- Audience evidence: `audience_user()` appends `audience.editor_brief()` (incl. the long-form section) to the house planner message, so every planner call sees it (changes the prompt hash, so an old `--reuse-brain` cache misses once).
- Stranger test: after the plan (and editor pass / watch-back revision) `stranger_gate()` runs the Short's COLD_CHECK prompt on the cold-open line only. Fail -> one `house_cold_replan` call with the reason, then re-test. Result stored in `plan["opening_check"]` (line, pass, missing, reason, tries) and printed under COLD OPEN in PLAN_REVIEW.txt. Still failing, check unable to run, or no record -> plan-check BLOCKER "opening failed the stranger test: ..." (the render's check step refuses). `--check` and `--recaption` also enforce the record.
- Existing plans have no record, so `--check` blocks them until `python tools/house_plan.py <house> --cold-check` (one call, no re-plan, plan backed up) records a verdict. `opening_check` is excluded from the plan fingerprint (src/boydclips/house.py) so recording it does not make a reviewed plan look hand-edited.
- Replay: `check_cold_open_replay` WARNS when the cold open plays again in full in the body. Deliberately a warning: the house body plays the whole edit, all 14 existing house plans replay it, and a blocker would refuse every plan. Making it a blocker means cutting the cold open out of the body, which is a format decision for Nathan.
- Tests: tests/test_house_plan.py (7 new, fake brain). Backups: backups/longform-hooks-20261010/.
