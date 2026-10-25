# tone_pass calibration against known hits (2026-10-25)

Question (Nathan): does `tools/tone_pass.py` put its peaks on the money moment of clips we already know worked?

## Test

- 18 known hits: 10 rival reels Nathan saved or that beat their page's median (`docs/FB_SAVED_FINDS_2026-10-05.md`,
  `data/fb_rivals/miss_analysis_2026-10-07.md`) and our 8 biggest Boyd Shorts (`research/audience/2026-10-07/hook_bank.json`,
  5.4K to 61K views; source times found by matching each hook line in `work/*/*.transcript.json`). Plus one rival flop
  (3.7K, a system aside) that should not win.
- The money line is the reel's key quote or the Short's opening hook. A hit is a peak 5 s before to 10 s after it.
- Each case ran tone_pass unchanged over its hearing (or +/-6 min around the hook when the hearing edges are unknown),
  with audio from YouTube (`yt-dlp -f 140` sections) and the stream's own transcript.
- Audio-to-caption alignment was checked per case (energy vs word-rate cross-correlation): 0 s offset on all 19.
- Data, per-case JSON and scripts: `D:\Boyd Clips\research\tone_calibration_2026-10-25\` (`analyze.py`, `cases.json`, `table.md`).

## Result

| scorer | money line in top 5 | money line is #1 | money window vs all windows (50 = chance) |
|---|---|---|---|
| tone_pass as built | 3/18 (chance is about 2/18) | 2/18 | 68th percentile |
| same, docket reading muted | 4/18 | 2/18 | 69th |
| words + audio (who she is talking to, docket muted, pitch, landing) | 8/18 | 2/18 | 82nd |
| words only, no audio at all | 9/18 | 2/18 | 89th |

About 18% of tone_pass's top 5 peaks were docket reading: "Court is calling 2026 CR...", cause numbers, plea questions.
The flop was never in the top 15 under any scorer.

Which signal marks the money moment (its 11 s window against every other 11 s window in the hearing; 50 = ordinary):
loudness 64, pitch 50, speech rate 67, pause before 52, silence after 27, "you" words 68, ECAPA "is Boyd" 63.
No audio signal stands out. The money lines are ordinary in volume and pitch, and they are followed by more talk, not silence.

Per case: `D:\Boyd Clips\research\tone_calibration_2026-10-25\table.md`.

## What it means

- tone_pass's ranking is close to chance at finding the moment. Boyd's money lines are not louder or higher; she is dry.
  The old moment prompt already said so ("Volume is not a score; she is not loud").
- What marks the moment in this sample is her words aimed at the person: "why are you...", "let me tell you...",
  "you only...", plus stakes (mom, kids, job, prison). A words-only scorer with docket and oath lines muted put the money
  line in the top 5 for half the cases.
- No scorer picked the #1 moment more than 2 times out of 18. Any scorer here is a shortlist (about 5 spots per hearing
  for a person to read and watch), not a picker.
- tone_pass's ECAPA voice match still has a use: confirming who said a line (it caught a case whose best lines were the
  prosecutor's). It is not a ranking signal.

## Change made (2026-10-25, Nathan approved)

`tools/tone_pass.py` now ranks with the words-only scorer (`shortlist_score`), with docket, plea and oath reading
muted, and each peak carries `who` (ECAPA voice over +/-2 s: Boyd / not Boyd / mixed). The per-second audio columns
are unchanged, so `tools/tone_edit.py` still reads `delivery` and `boyd`. Re-scored on the saved cases with the tool's
own code: top 5 for 10 of 18 (the extra oath phrases moved one case from #6 to #5), #1 for 2, flop never in the
top 15. End-to-end run on the guns hearing: the top 3 are the "why are you pointing guns / call your mom" lecture,
where the old top 2 were a reset request and "Court is calling...". Previous version:
`backups/tone-shortlist-20261025/tone_pass.py`.

Plea admonishments added to the mute (2026-10-25, Nathan approved). On the newest queue hearing (y3WgzOYKGIs
1222-3670, the shorts case) two of the top 5 were standard plea warnings ("could sentence you up to 10 years... $10,000
fine", "has anyone threatened you, coerced you"). The mute now also covers sentence range, voluntariness,
representation, citizenship, indictment and competency lines. After the change that hearing's top 5 has no plea
boilerplate: the shorts payoff ("But you look fine") is #1 and the "dressed appropriately, everyone else take note"
callback is #3. The calibration stays at top 5 for 10 of 18 and #1 for 2. Still missed on that hearing: the main
shorts rant (#22; Boyd talks about the defendant to her lawyer, not to her) and the meth admission (not ranked; the
moment is the defendant's answer). Run: `D:\Boyd Clips\research\tone_runs\y3WgzOYKGIs_1222\`.

## Limits

18 cases. The Shorts' "money line" is the hook we chose, so it partly measures our own past choice. The words-only
scorer's word lists were written with the ten rival reels in view (5 of 10 in the top 5) and then checked on the eight
Shorts it had not seen (5 of 8), so the 10 of 18 is partly in-sample. One fresh hearing has been tried (the shorts case
above).
Misses under every scorer: goldfish (said while reading conditions), aunt, "I got life", four-word answer, grown men,
mercy. Those moments live in the other person's answer or in delivery a meter cannot hear. Nobody listened by ear.
