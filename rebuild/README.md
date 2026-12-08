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
4. **Picture** (`compose.py`, `speakers.py`): per shot, Zoom tiles + Judge Boyd (SFace); judge on top / room below (Short),
   judge left / room right (long-form). The two panels TOUCH edge to edge (no divider, no filler inside a panel); the only
   soft band is the bottom 280 px of the Short, under the Shorts buttons. The room panel follows whoever is talking:
   voices are clustered (WavLM x-vectors), each voice is matched to the face whose mouth moves while it talks, and the
   panel glides (0.55 s smoothstep) to that person at phrase boundaries (>= 1.4 s dwell). The judge panel is always the judge.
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


## Round 2 changes (Dec 8, 2026, after Nathan watched the first test videos)
- **Choppy / jumpy Short:** segments snap to phrase boundaries (`snap_segments`), pauses are only cut above 1.4 s (Short) / 1.8 s
  (long) and any piece under 1.5 s is folded back into its neighbour; the planner is told "at most 5 segments, each >= 4 s".
  Panels are cropped by a smoothly moving window on an integer-pixel scaled tile (no crop snapping); constant 30 fps.
  `gates.py motion_check` measures frame times, repeated frames, unplanned jumps, hard cuts per 10 s.
- **Captions on the exact word:** `align.py` forced-aligns every caption word in the FINAL cut's audio (torchaudio MMS_FA,
  calibrated -30 ms start bias); a card appears on its first word's onset, clears at its last word's end (+60 ms, min 0.45 s);
  the yellow word turns on only while it is spoken (ASS `\t`). `gates.py caption_sync` re-aligns the exported file per run of
  cards and reports the offset per phrase (80 ms target, 150 ms flag; blocker if the median > 120 ms or > 20% flagged).
- **Spoilers are fine in Shorts** (Nathan, Dec 8; replaces the Sept 13-14 rule): see `RETIRED_RULES.md`; prompts and the
  reviewer never mark a Short down for showing the sentence.
- **Long-form:** the narrated case card is <= 12 words / 2 rows and about 3-4 s; police-report read-outs are trimmed to 20-25 s
  by the planner; the defendant gets the Short's zoom (2.6x) and is followed when talking.
- **Thumbnails are made by hand in ChatGPT** from real frames: `thumbplan.py` classifies the video (7 types), exports sharp
  reference frames and writes `THUMB_PLAN.md` (filled prompts, three word options) into the tray. Guide:
  `prompts/CHATGPT_THUMB_PROMPT.md`. The old frame+text composite is only a draft in the work folder.
- **Reviewer** gets four explicit checks (choppiness, talker on screen, caption sync, seam) plus the measured numbers and a
  who-talks-when / who-is-framed timeline (`reviewer.facts_text`).
