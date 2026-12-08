# Rebuild progress (Dec 8, 2026, America/Chicago)
Code: box /workspace/boyd-system/rebuild/code/rebuild/ -> PC C:\Users\natha\Projects\boyd-clips-rebuild\rebuild\ (worktree, branch rebuild-dec8, NOT committed yet)
Sync: bash /workspace/boyd-system/rebuild/sync.sh -> CopyFromBox code.tgz -> _xfer\code.tgz -> tar xzf on PC
Entry points: rebuild/build.py, longform/build_long.py, shorts_v2/build_short.py, nightly.py, feed.py, gates.py, reviewer.py

## Done
- Full nightly flow ran end to end twice (v2, v3): build -> gates -> reviewer -> one fix round -> tray. Tray: D:\Boyd Clips\rebuild-tray\2026-12-08 + Desktop\Boyd - New Videos To Check\2026-12-08 (v3 outputs, 01:09).
- v3 scores: long NOT YET 6/10 (dead-air blocker: 3 gaps of ~1.7 s); Short NOT YET 7/10 (0 face hits; but 3 hook captions flagged "no face-free spot").
- feed.py --seed-top15 works (15 picks in D:\Boyd Clips\rebuild-tray\picks.json). Lock works.
- Codex read-only review done (model gpt-6-astra; config default gpt-6.2-sol is rejected): 12 items -> fixed 2-12 (lock atomic, face-overlap pipe hang/fail-open, feed retry, reviewer SystemExit, empty segments, word-boundary clipping, judge tag window, caption overlap, quote window, profanity per token, ps1 exit code). #1 (rebuild-src cache / picker_v2 runs_av writes) is by design.
- New: silence cutting measured on the audio (silencedetect) + ASR gaps; "N MINUTES LATER" tags on big jumps; number words don't end a card; Short room crop zooms on the defendant (2.5x cap).

## Open
- Short opening: setup line collides with hook caption at the seam; room crop still shows ceiling. Fix: crop from defendant's head, setup line at top band.
- v4 final render with all fixes -> verify frames -> Desktop + READ ME -> commit -> register task (disabled) -> box copies.
- 01:14 Short opening fixed (v4s): setup line in top band, hook captions over back wall, defendant 2.5x, 0 placement flags. Full v4 nightly run started 01:15 -> D:\Boyd Clips\rebuild-tray\_work\tear_v4 (plan: tear_v3\_plan_fix\plan.json).
- 01:16 task ttt-rebuild-nightly registered DISABLED (daily 1:00 AM).
- 01:33 FINAL v5 (D:\Boyd Clips\rebuild-tray\_work\tear_v5): long 196 s, Short 44.5 s, BOTH 0 blockers 0 warnings, 0 face hits; reviewer long NOT YET 5/10 (v4 same cut scored 7), Short SHIP 7/10. In Desktop\Boyd - New Videos To Check\2026-12-08 + READ ME.txt. Box copies: /workspace/boyd-system/rebuild/final/.
- 01:36 nightly --dry OK (would build GMFtr7ec1uc from TOP15). Committed cf3d588 on rebuild-dec8 (rebuild/ only). Task stays DISABLED: unattended path (new stream download + fresh Claude plan) not yet run end to end.

## Round 2 (Dec 8, ~3:40 AM) - Nathan's feedback after watching
1 long-form: case card 3-4 s, defendant bigger, trim police-report drag, re-render (old -> _v1)
2 NATHAN_SAID append (shorts may show sentence) + RETIRED_RULES + no spoiler flags
3 enable nightly (schtasks proof)
4 thumbnail = OpenAI newest image model from real frames, 2-3 options, reviewer picks; old -> _v1
5 Short choppy/jumpy -> find causes, fix, prove with motion checks
6 no gap between stacked panels (Short + long)
7 framing follows the active speaker (lawyer shows when lawyer talks), smooth pans on phrase boundaries; reviewer checks it
- 03:46 Thumbnail (ChatGPT by hand) research done: thumbs/CHATGPT_THUMB_PROMPT.md (decision guide, 7 types, rival study sheets in thumbs/rival_study/), refs in thumbs/refs/. TODO: thumbplan.py wiring.
- Observed: Zoom green talker border is NOT a reliable speaker signal (room tile green while judge talks) -> use mouth motion + audio.
- Plan for captions sync: forced alignment (torchaudio MMS_FA on PC, torch 2.13 cpu present) per piece of the FINAL cut audio; gate re-aligns on final mp4 and measures offset per phrase.
- 04:20 v10 full build (tear_v10): Short 45.3 s NOT YET 8/10 (speaker mislabel 23.5-29.2 flagged), long 190 s NOT YET 5/10. Nightly ENABLED (Ready, next 12/9 1:00 AM CT).
- 04:30 speakers.diarize: merge same-voice clusters (cos>=0.85), median mouth evidence. Test: 236-242 "young lady" stays room1 (lawyer) - voice cluster = lawyer's 165-187 voice; trusting voice over reviewer's text guess. Short caption safe zone bottom 1344->1480.
- 04:33 committed WIP 52d2dc3 on rebuild-dec8; v11 full build started -> D:\Boyd Clips\rebuild-tray\_work\tear_v11
- 04:45 tear_v11: long trimmed by hand from the fresh plan (261 s -> 185.6 s; police read-out cut to "hit him with the vehicle"; 40-75 history, paperwork, trial scheduling cut). Case card piece 3.83 s. Short 49.2 s: gates 0/0, caption sync median 10 ms / max 28 ms, speaker 145/145, motion 0 jumps, panel gap 0 px; reviewer SHIP 8/10.
- 04:47 thumbplan classifier fixed (presence-capped scores, quote speaker leads) -> judge clapback (also emotional/crying). Tag size 56 on Shorts; "four -year -old" joined.
- 04:52 Short fix round -> tear_v12 (cut "number two...reached", end on "three years in prison").
- 04:58 tear_v12 finished: Short 39.8 s, reviewer SHIP 8/10; long NOT YET 7/10 (dead air blocker).
- 05:15 tear_v13: long 158.7 s, 0 blockers, reviewer NOT YET 8/10; Short NOT YET 7/10 (four-year-old detour). -> tear_v14 = tag fix + Short detour cut.
- 05:19 tear_v14 built (long 158.7 s, Short 34.5 s); rechecks still running at 05:23.
- 05:24 WRAP-UP started (interrupted during copy to box; box final/ has only v1_0133).
- 05:32 tear_v14 checks done: Short 34.5 s SHIP 8/10 (gates 0/0, caption median 11 ms max 28 ms, speaker 109/109); long 158.7 s NOT YET 8/10 (gates 0 blockers, 2 warnings: 6 caption cards >150 ms, "jump" at 154.23 = judge waving papers in source, not an edit cut). No further fix round (wrap-up: don't start anything new); remaining: full-frame blurred case card (still full-frame, 3.83 s), lawyer plea-history middle.
- Tray: old LONG/SHORT/THUMB already renamed _v1. PC staging: _xfer\final (videos hash-match tear_v14).
- 05:40 tray: new LONG (158.8 s) + SHORT (34.5 s) + THUMB_PLAN + thumb_refs folder + CHATGPT_THUMB_PROMPT.md in Desktop 2026-12-08; old as _v1. Box: /workspace/boyd-system/rebuild/final/ (videos, contacts, before_after/, thumb_refs/ incl. thumbs/refs + THUMB_PLAN).
- 05:45 tray TODAY.md/.txt + READ ME.txt: ROUND 2 block prepended (old text kept). Wrap-up done. No new fix round.

## Round 3 (Dec 8, 5:27 AM brief) - Nathan approved fixing the long-form; start from tear_v14
List: (1) lower-third case card over live picture, 3-4 s; (2) tighten lawyer plea-offer history ~80-107 s; (3) fix cause of 6 caption cards >150 ms (worst 746 ms), all cards within 150 ms; (4) no caption card split across sentences, both formats (re-render Short only if it changes). Then re-render, gates + reviewer with sound, tray (current -> _v2), box final/, commit rebuild-dec8.
- 06:18 RESUMED after interruption (nothing from round 3 was logged before). Box code has uncommitted round-3 edits from before the break: punct.py (new), captions.py (sentence-end flush), build.py + graphics.py (lower-third live case card). Not yet synced/committed.
- 06:18 PC check: no tear_v15 in D:\Boyd Clips\rebuild-tray\_work (latest tear_v14). PC rebuild-dec8 clean at 5076790; PC code lacks the box round-3 edits.
- 06:41 Caption-offset cause found (tear_v14 long): the 6 gate flags are 3 real caption errors + 3 false gate readings.
  REAL: 132.32 'Yes,' ~0.65 s EARLY (speech starts 132.98) - CTC places the low-confidence word in the silence before it.
        90.77 'We're going to cancel' ~0.6 s LATE - the lawyer repeats 'we're going to' 3x (whisper medium) but the caption text has it once; no-star CTC lands on a later repeat, the star-token model lands on the first (90.19). Only this word + its 'going' differ between star/no-star across both formats.
        12.38 'So are we going forward' ~0.25 s LATE - CTC onset unstable with window; energy shows speech onset 12.13 after a 0.3 s silence.
  FALSE gate flags: 128.01 and 96.66 (gate onset in silence), 138.45 (gate latched on previous question's tail 137.93).
  Fix (shared by build + gate): A) onset in silence -> next speech-island start; B) first word after a silence inside the same piece, onset >150 ms into the island -> island start; C) star-token onset earlier by >150 ms and in speech and after previous word -> use it. Simulated on tear_v14: fixes 132.32->132.96, 90.77->90.16, 12.38->12.10; moves 74.99 'with' -> 74.79 (fricative /w/ onset 74.80 in high band); all others within 45 ms.
- 06:43 Onset correction implemented on box: align.align_piece_star, align.speech_runs, align.correct_onsets (A/B/C); align.align_words (build) calls it after alignment; gates.caption_sync rewritten to align per edit piece (info['pieces']) + same correction, so build and gate share one onset reference. Box code synced to PC (tar). Confirmed again: no tear_v15 on PC.
- 06:44 New gate on tear_v14 audio: long 4 flagged (the 3 real errors 132.32 -639, 90.77 +619, 12.38 +279, plus 74.99 'with' +196 which B moves to 74.79 = the /w/ fricative onset); false flags 96.66/128.01/138.45 gone. Short 0 flagged, max 22 ms. The build applies the same correction, so v15 cards should land on these references.
- 06:53 Sentence-aware captions (both formats): punct.py marks sentence ends from medium.en punctuation (cached); 2 stray early ends moved to the next word ('I don't want it | two.' fixed). captions.chunk flushes at sentence ends; a tiny fragment (1-2 words) joins a same-sentence neighbour if it fits 2 lines (never across a sentence end/cut/pause>0.7 s). Simulated on tear_v14 timings: Short 15 cards -> 15; the reported split 'To prison for three / years so either' is now 'For three years.' | 'So either you want to do this plea or not'; Short cards changed -> Short will be re-rendered. Long 78 -> 83 (more sentence breaks, e.g. 'All right.' alone).
- 06:53 Lawyer plea history trim in plan_v15 (copy of tear_v14 plan): long segment 168.3-187.8 -> keep 168.3-175.98 ('This morning, the offer was two ... she said, I don't want it two.') + 184.7-187.76 ('It's going to be three. Two was a good offer. We're going to give you three.'); 212.2-228.68 -> 217.40-228.68 (drops 'the state can revoke them at any time until the judge accepts them'; keeps 'and so it's three years right that's correct' + choice lines). Snap check: boundaries stay. ~14 s shorter.
- 06:53 tear_v15 build (long + short) started on PC -> D:\Boyd Clips\rebuild-tray\_work\tear_v15 (plan_final.json = plan_v15).
- 07:01 tear_v15 built: long 144.8 s (158.8 -> 144.8, lawyer plea history trimmed as planned), 79 cards; Short 34.5 s, 15 cards (sentence split fixed: 'For three years.' | 'So either you want to do this plea or not').
- 07:01 Lower-third live case card checked on frames 4.5 s and 6.5 s: both faces visible, card in caption band, 3.83 s (3.77-7.60). OK.
- 07:01 Gates long v15: 0 blockers, 2 warnings: 1 caption card >150 ms (75.02 'With her dad' +230 vs ref 74.79); 1 unplanned jump 140.3 s (same source moment as v14 154.23: judge waving papers, shifted by the trim). Caption sync median 1 ms, p90 19 ms, 77/79 within 80 ms.
- 07:01 Reviewer long v15: NOT YET 7/10 (v14 8/10). Fixes it lists: picture jump 140.3; procedure stretch 35-51; talker label/room framing 16.1-19.1. It no longer lists the case card or the lawyer plea history.
- 07:01 Cause of the remaining 'with' flag: the build aligned clean.mkv but the gate aligns the final mp4, whose audio is compressed+loudnormed (lifts the quiet /w/), so speech islands differed (clean island 75.05, final 74.82). Fix: align.wav16 gets af=FINAL_AF (same filter as the final render); build alignment now analyses final-sounding audio. Next: rebuild as tear_v16.
- 07:06 Short check on v15 (sentence-aware cards): gates 0 blockers / 0 warnings, caption sync median 3 ms, max 20 ms, 0 flagged. Reviewer SHIP 9/10 (v14 8/10). Reviewer notes (not in round-3 list): splice 18.8-24.5, no defendant reply at 18.1, quote split 'I want' / 'Probation'.
- 07:06 tear_v16 built with final-sounding alignment audio: long 144.8 s, Short 34.5 s. Build moved 'with' 75.02->74.82 (B) -> card 74.79; 'Yes,' 118.44->119.06 (A). Gates + reviewer running on v16 long and short.
- 07:08 RESUMED after 07:06 interruption (wrap-up only). Checking tear_v16 gate/reviewer outputs.
- 07:09 v16 gates+reviewer finished (both formats). LONG 144.8 s: gates 0 blockers / 1 warning (unplanned jump 140.3 s = judge waving papers in source, v14 same); caption sync median 0 ms, p90 16 ms, max 80 ms, 79/79 within 80 ms, 0 flagged. Reviewer NOT YET 7/10 (HOOK 2 WHO 2 CLASH 1 PAYOFF 1 READABLE 1). Listed: 35-51 procedure lecture (cut 35.1-49.4), 16.1-19.1 lawyer speaks but defendant on screen, 140.3 papers jump.
- 07:09 SHORT 34.5 s: gates 0/0; caption sync median 3 ms, p90 6 ms, max 15 ms, 0 flagged. Reviewer SHIP 9/10 (HOOK 2 WHO 2 CLASH 1 PAYOFF 2 READABLE 2).
- 07:16 Fix round (v17) for reviewer items:
  (a) 35-51 procedure: plan_v17 splits long segment 76.66-117.52 into 76.66-99.30 (ends after 'I don't know what you want me to say to that') + 116.75-117.52 ('What do you want to do?'). Drops 'Like, I understand. However, this is an evading... bring you back next week for jury trial.' Snap check: boundaries unchanged. ~17 s shorter.
  (b) 16.1-19.1 framing: source frame at 12 s shows the lawyer (bald man) standing on the RIGHT of the room tile, defendant left. The first hearing's room_people had 3 boxes: defendant, a second detection of the defendant overlapping it (733-808 / 794-846), lawyer (1106-1196). Label room1 (=lawyer) mapped to index 1 = the duplicate defendant box, and that box's window equals the defendant's, so no pan. Fix: compose._merge_overlaps merges horizontally overlapping detections (>50% of the smaller) before indexing. Only the first hearing had duplicates; other layouts have 2 separate people.
- 07:24 tear_v17 (first try): procedure cut applied (long 127.4 s) but framing fix did NOT apply: duplicate defendant boxes overlap only 27% of the smaller, threshold was 50%. Threshold lowered to 20% (other layouts: separate people never overlap, negative).
- 07:24 tear_v18 long (long only): people 2 in first hearing, room keys pan to lawyer at +8.19 s. Frame 17.0 s: lawyer (bald man) now in the room panel. 34.6 s: 'What do you want to do' right after the cut. Long 127.4 s, 71 cards. Gates + reviewer started on v18 long.
- 07:24 Short: v17 short vs v16 short: captions identical, video frames identical (framemd5), audio differs only by tiny AAC encoder noise (max 103/32768). Short unchanged -> keep v16 Short (gates 0/0, SHIP 9/10).
- 07:28 v18 long gates: 0 blockers / 1 warning (unplanned jump 122.87 s = the same source moment as v16 140.3 / v14 154.23, judge waving papers inside one piece, not an edit cut). Caption sync: 71 cards, median 3 ms, p90 15 ms, max 80 ms, 0 flagged.
- 07:28 v18 long reviewer: NOT YET 7/10 (same as v16 7/10). The 35-51 procedure and 16.1-19.1 framing items are gone from its list. New list: 122.87 papers jump, caption 'I don't want it two.' at 70 s, paperwork 97-115 s. Tie on score -> keep v18 (fixes the two requested items, 17 s shorter). No further fix round (wrap-up only).
- 07:28 Box final/: previous finals (tear_v14 long+short, contacts, long_gates, long_review) moved to final/v2_0540/.
- 07:31 Tray (Desktop 2026-12-08): previous LONG/SHORT renamed _v2 (oldest stay _v1); new LONG = tear_v18 (127.4 s), new SHORT = tear_v16 (34.5 s), hashes match box finals. TODAY.md/.txt: ROUND 3 block prepended (old text kept).
- 07:31 Box final/: new LONG (v18), SHORT (v16), contact_long/short.jpg (reviewer contact sheets stacked), long_gates.json, long_review.json (v18). Previous set in final/v2_0540/.
- 07:31 ROUND 3 WRAP-UP DONE. Open: long reviewer NOT YET 7/10 (papers-wave jump near end, caption 'I don't want it two.', plea paperwork before payoff); one-word 'So' card at 8.87 s.
