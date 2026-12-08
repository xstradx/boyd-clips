# Rebuild lane (Dec 8, 2026): one scene -> a long-form AND a Short, the new way

Branch `rebuild-dec8`, worktree `C:\Users\natha\Projects\boyd-clips-rebuild`. The old pipeline in
`C:\Users\natha\Projects\boyd-clips\shorts\` is untouched; this lane only *imports* its measuring helpers
(`shorts/media.py` for Whisper + YuNet faces, `shorts/layout.py` for Zoom tiles + Judge Boyd's face ID).

**It never uploads, schedules, posts or messages.** Output goes to `D:\Boyd Clips\rebuild-tray\<date>\` and a copy to
`C:\Users\natha\OneDrive\Desktop\Boyd - New Videos To Check\<date>\` (OneDrive, so Nathan can open it on his phone),
with a `TODAY.md` / `TODAY.txt`.

## One command
    python rebuild\nightly.py                                  # what the 1:00 AM task runs
    python rebuild\nightly.py --dry                            # feed + which scene it would build
    python rebuild\nightly.py --vid=-a6B47V7sIk --start 1799 --end 2392   # a given scene (use --vid=ID, ids can start with "-")
    python rebuild\feed.py --seed-top15 --no-streams           # load the rival study's 15 unclipped scenes as backlog
    powershell -File rebuild\register_task.ps1 [-Enable]       # (re)create the Windows task "ttt-rebuild-nightly"

## Steps (files)
1. **Feed** (`feed.py`): newest streams on @judgestephanieboyd4233 -> `picker_v2/find2.py` (long-form spans) and the
   rivals-draft prompt (Short spans; AUC 0.84 vs 0.73 on held-out rival Shorts) -> `D:\Boyd Clips\rebuild-tray\picks.json`.
2. **Source** (`lib.get_scene`): that hearing only, best H.264 + the ORIGINAL English audio (these streams also carry
   YouTube auto-dubbed Arabic/German/... tracks; a plain "best audio" can grab a dub).
3. **Plan** (`plan.py`, `prompts/plan.md`): Claude (Max subscription) picks the hook, the Short (setup -> clash inside
   3 s, ~45-50 s, ends on the outcome), the long-form segments (paperwork cut), <= 45 words of narration, the case card,
   the outcome card, the thumbnail quote. Every segment is given as exact words and the code finds the times; every
   fact needs a transcript quote. One retry with the list of problems.
4. **Picture** (`compose.py`): per shot, Zoom tiles + Judge Boyd (SFace) + everyone in the room; judge on top / room
   below (Short), judge left / room right (long-form); max 2.5x; blur-fill instead of over-zooming.
5. **Long-form** (`build.py` + `graphics.py`): cold open on the hook (2-6 s) -> 0.7 s sting -> narration over a case
   card on a blurred real frame -> the hearing -> outcome card + 1.6 s hold. Chapters. Thumbnail = one real frame with
   the person's own words big, placed off every face.
6. **Short**: setup + clash, room framing, role tags once, setup line only if needed, outcome card, 1.6 s hold.
7. **Captions** (`captions.py`): whole phrases, 1-2 lines, Barlow ExtraBold, white + <= 1 yellow word; each card placed
   from the faces on screen during it (YuNet every 0.25 s on the clean render), inside the Shorts safe zone.
8. **Checks** (`gates.py`): blockers = broken file, true peak > -1 dBTP, text touching a face (final minus clean, every
   0.25 s), captions != heard words, profanity / cause numbers / never-show names, already posted, an unquoted fact,
   clipped audio, dead air, opening line not in the first 3 s. Warnings = zoom, judge identity, caption timing, no
   early loud jolt. Whisper large-v3 listens to the export; a human listen is still marked pending.
9. **Reviewer** (`reviewer.py`): the stranger test (`prompts/JUDGE_PROMPT.md`) on phone-size frames + what the audio
   says (loud / quiet / silences). Advisory. If NOT YET with concrete fixes: ONE re-plan + rebuild; the fixed cut is
   kept only if it has no blockers and scores at least as high.
10. **Tray** (`nightly.py`): copies + `TODAY.md` with phone paths, the first words you hear, the reviewer's note.

See `RETIRED_RULES.md` for which old rules this lane does not follow (nothing was deleted).

## Added after the first test renders (Dec 8, 1 AM)
- Dead air is cut by measuring the audio (ffmpeg silencedetect) plus ASR word gaps (long-form > 1.2 s, Short > 0.9 s).
- "N MINUTES LATER" tag wherever the edit skips more than a minute of the hearing.
- Short: the room panel zooms (2.5x max) on the defendant, with space above her head for captions; the setup line sits in the top band so the spoken hook gets the middle.
- Number words never end a caption card ("three / years" can't split).
- Codex read-only review fixes: atomic lock, face-overlap check can't hang or pass silently, feed retries failed streams, reviewer can't block delivery, empty plans rejected, word-boundary clipping, caption cards never overlap, profanity checked per word, nightly.ps1 returns the real exit code.
- `longform/build_long.py` and `shorts_v2/build_short.py` build a single lane.
