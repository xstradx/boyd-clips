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
