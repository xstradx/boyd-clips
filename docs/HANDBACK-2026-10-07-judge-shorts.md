# Handback from Codex/DeepSeek: Judge Boyd Shorts (2026-10-07)

Work was handed to Codex, which ran DeepSeek workers while Claude usage was out. This is what they left.

## Five local Shorts (done as local review exports, not approved for posting)

Folder: `out/five-shorts-2026-10-06/` (MP4s, README.md, receipt.json, index.html, review sheets).

| Case | Defendant | Length | How it was made |
|---|---|---|---|
| mother | Ronnie Simmons (6 yrs deferred adjudication) | 42.30 s | new DeepSeek render-only finish |
| burrito | Michael Daniel Hernandez (charge rejected) | 41.10 s | new DeepSeek render-only finish |
| robbery | Phillip Thomas Washington (22 yrs) | 39.60 s | reused earlier checked export |
| target | Elizabeth Teresa Massiel (18 mo state jail) | 44.00 s | reused earlier checked export |
| games | Ethan Anthony Rosales (4 yrs) | as exported | reused earlier checked export |

Known limits they reported:
- mother and burrito never got the vision render-watch (DeepSeek has no vision).
- No one listened to the audio; only local metrics and transcripts.
- Titles, thumbnails and covers were not made. Nothing uploaded.

Full brief they worked from: `.codex-workers/five-shorts-handoff.md`. Their result: `.codex-workers/five-shorts-deepseek.final.txt`.

## Pipeline change: model profile switch

`config/pipeline.yaml` now has `analysis.profile` with `opus` and `deepseek` profiles. **It is currently set to `deepseek`.** Now that Claude is back, switch it to `opus` before running the normal pipeline.

- With DeepSeek, the vision watch is skipped and the Short is marked `editorial_review_required` rather than passed.
- Parity check: body 1.10x, opener 1.25x, watermark alpha 0.24, 1440x2560 CRF11 slow, matching the accepted style.
- Tests: 265 focused passed, check_rules_refs ALL_OK, selftest_all 29/29 (Codex-run on host Python).
- Evidence: `.codex-workers/opus-style-fallback*.final.txt`, `.codex-workers/opus-style-parent-verification.json`. Backups: `backups/opus-style-fallback-20261007`, `backups/opus-style-fallback-fix-20261007`, `backups/five-shorts-20261006`.

## Still open

1. Switch profile back to `opus` (Nathan decides).
2. Real vision watch-back on mother and burrito; watch all five for story, not just metrics.
3. Titles, thumbnails, covers for all five (boyd-thumbnail method).
4. Scheduling per the posting schedule once approved.
5. Large uncommitted working tree in this repo; nothing committed by Codex.
