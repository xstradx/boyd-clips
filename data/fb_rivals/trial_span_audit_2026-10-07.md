# trial_segment span audit (2026-10-07)

Question: are the 539 h of `trial_segment` spans (234 longer than 50 min) hiding ordinary docket hearings?

Short answer: no. The label is accurate. Docket content inside trial_segment spans is well under 1% of the time. The big losses are dead air (about 17%) and a policy choice (SPEC section 2 drops jury trials). A few small mislabels exist and can be rescued cheaply.

## Method

- Data: `work/*/scored.json` cases with `proceeding_type == "trial_segment"`. That is 390 rows and 538.8 h. Five rows are exact duplicate mirrors of the same stream (same start and end, different video id), which leaves 385 distinct spans and 530.3 h.
- By year, rows: 2024 = 113, 2025 = 207, 2026 = 68 (plus 1 from 2023 and 1 undated).
- Sample: 25 spans, stratified. 15 were longer than 50 min and 10 were 15 min or shorter, spread across 2023-2026. For each I read the transcript text at 5 evenly spaced points and computed a per-5-minute profile of word count, docket markers and jury markers.
- Population checks on all 385 distinct spans:
  - word-count bins for dead air;
  - docket phrase search ("how do you plead", "court is calling", "next case", "state of texas versus", "motion to revoke" and similar);
  - jury-context hit counts per span.
- Positive control: the 3-minute docket-marker bins flagged about 6.8 h of "docket" across the population. I read 12 of the flagged windows. Every one was a trial punishment phase (probation eligibility, community supervision conditions, deferred adjudication explained to a witness) or a trial reading a plea. All were false positives. That sets the real docket share at roughly zero and shows keyword counting alone cannot find docket inside trials.

## Sample verdicts (25 spans)

| Category | Count | Spans |
|---|---|---|
| Real jury trial | 18 | E91LxkOubbg (voir dire), F7RUNCPkbd0, oA94a0pW5yI, PCYX1oap7WI, 4dD9-W0IexI (charge and closings), 2ks4a-kHG9I, vxg2qQHrCeY, A_2yub7w1as, nWkWEjol89g, lQAGSSGE9YI, 4lY6Sx0iIBk, XiWwYFPhPn0, c-6_45POQV0, 1qlHG9hG8AI (punishment phase), 4zkUTUavW4I, 9hW7kh5WCsA, uhAWoxEl2ow (charge conference), 8XIagVFR7P8 (verdict) |
| Trial-adjacent, no jury (closing-time talk, mistrial ruling, ready/lunch scheduling) | 3 | IPgb02mrhDs, D1KUxuqopi0, oUfUxsIU2hw 11370-11418 |
| Mixed (trial plus a docket item inside the span) | 2 | 4EZMo4VgR0Q 11936-12045 (alternate excused, then a docket case "Rudy Gonzalez"), BPvbmLi7iCg 4993-5330 (strike conference, then a defendant is told "your new attorney ... reset form") |
| Docket mislabelled as trial | 2 | j0cCXt3tNMQ 0-169 (judge says "I'm going to call the docket"), oUfUxsIU2hw 4782-4958 (late defendant surrendered, remand without bond, a tardiness scolding) |
| Dead air | present in 6 of the 15 long spans | silent runs of 15 to 55 min (oA94 about 25 min, PCYX about 35 min, vxg2 about 55 min, A_2yub 15 min, 4zkU about 35 min, c-6_ about 15 min) |

No long span (more than 50 min) was a docket mislabelled as a trial. Every long span was a real jury trial.

Why oA94a0pW5yI is fine: stream title "MORN DOC & J...". The segmenter already cut the docket pieces out. The cases before 3480 s (plea, sentencing, probation revocation, plea) are separate non-trial rows. The 3480-10827 s span is Israel Cortez's murder trial: a detective on the stand, an objection sustained, a lunch break. It also contains about 25 min of near-silence.

## Population estimate

- Dead air: with 3-minute bins and fewer than 60 words, 93 h of the 548 h of bins counted (duplicates included) are silent. That is about 17%.
- Docket share of trial_segment time: effectively below 0.5%. Evidence:
  - 34 distinct spans have 3 or fewer jury-context words (jury, objection, witness, exhibit, verdict and so on). They total 1.34 h, which is 0.25% of 530 h. Of those, only about 5 are ordinary docket material: oUfUxsIU2hw 4782-4958 and 10395-10478, j0cCXt3tNMQ 0-169, 4VGopM5hWYo 1265-1305 (cases dismissed because a witness is gone) and BC2OL43iSv4 7263-7820 (a case set for jury selection). Together they are well under 0.2 h.
  - No span contains an unrelated docket case call after the first four minutes. The only "court is calling 20xx CR" hits were the trial itself being called back on the record.
  - Docket matters that are interleaved while the jury is on break are already split out by the segmenter into their own rows (checked on 0Y1-5CK0j6U, 9hW7kh5WCsA, oUfUxsIU2hw, j0cCXt3tNMQ, 4EZMo4VgR0Q). In those streams the trial rows and the status, plea, sentencing and bond rows alternate correctly.
- Estimate: docket share of trial_segment time is about 0.1 to 0.3%, which is 0.5 to 1.5 h of 530 h.
- Also inside trial_segment: bench trials (no jury). Summary text names at least 4 (2LH9U4MDL4U 838-3686, kNKVlXKlwYk 2800-8419, l6MdqjaHcc0 250-2467, m7RQN5zJ2_Q 1766-2412), about 3 h. SPEC says jury trials are dropped because of closed-room Zoom audio. I did not check the audio of the bench trials. They are tagged as jury trials only because the prompt says "any part of a jury trial", and the segmenter has no bench-trial label.
- Also inside trial_segment: moments with the jury out. 71 of 385 spans contain a jury-out, charge-conference, mistrial or bench-waiver passage (145 mentions). Examples: D1KUxuqopi0 (mistrial granted), 4lY6Sx0iIBk at about 12880 s (defense says the State withheld material). These are lawyer-versus-judge arguments, not docket. They are a possible hidden-moment source but a policy question, not a mislabel.

## Where trial_segment is decided

- `prompts/score_cases.md` line 58 (stage 2 score pass): `trial_segment (any part of a jury trial)`, one line in the proceeding_type list. Stage 1 (`prompts/segment_cases.md`) never mentions trials. It only splits cases and marks housekeeping as `administrative`.
- `src/boydclips/analyze.py` line 28: enum for `proceeding_type`.
- `src/boydclips/pipeline.py` `_apply_bangers`, lines 535-537: builds `jury = {id(c) ... == "trial_segment"}`. The finder is called with `only=hearings` (all non-jury case windows, each padded 30 s) when any jury case exists. Lines 565-568 mark jury cases `eligible=False` with the reason "jury trial segment - closed-room Zoom audio (SPEC section 2)".
- `src/boydclips/state.py` line 305, `bankable()`: a second exclusion (`proceeding_type != "trial_segment"`). A rescued case must get a different `proceeding_type` or both places need the same change.
- `src/boydclips/discover.py` lines 61-68, 115: stream-level handling. A stream whose title says it is only a jury trial is dropped at discovery. A "docket_and_jury" stream is kept.
- Policy source: `spec/SPEC.md` line 120 ("Always drop ... jury trials (closed-room Zoom audio)").

## Proposed minimal fix

Do not widen the finder over trial spans as a whole. 98%+ of the span time is trial testimony the SPEC drops on purpose, and about 17% is silence. The real, small fix is to stop mislabelled short spans and bench trials from being thrown out with the real trials. Two small changes, both in `_apply_bangers`:

1. Marker gate on the jury set, `pipeline.py` line 535. Replace the label-only test with a check of the actual words:
   ```python
   JURY_RE = re.compile(r"\bjur(y|ors?)\b|ladies and gentlemen|objection|sustained|overruled|"
                        r"witness|testif|\bexhibit|voir dire|\bpanel\b|\bverdict|closing argument|"
                        r"opening statement|charge conference")
   def _is_real_jury(case, transcript):
       dur = case["end_s"] - case["start_s"]
       text = transcript.text_between(case["start_s"], case["end_s"]).lower()
       hits = len(JURY_RE.findall(text))
       return not (dur < 600 and hits <= 3)      # short and no jury vocabulary -> read it
   jury = {id(c) for c in scored
           if c.get("proceeding_type") == "trial_segment" and _is_real_jury(c, transcript)}
   ```
   Effect on the 385 spans: about 5 spans, under 0.2 h, rescued (tardy defendant remanded, case dismissed because a witness is gone, pre-docket housekeeping). Zero risk to the long trials, which all have dozens of jury-context hits (lowest long span has 19 hits in 138 min).
   Keep `bankable()` in sync: it must read the same decision, for example by setting `proceeding_type` to `"other"` for rescued cases before the banger pass, so `state.py` line 305 does not drop them again.

2. Optional, needs Nathan's decision (this is a policy change, not a bug): bench trials. Add a `bench_trial` value to the enum (`analyze.py` line 28) and tell stage 2 (`prompts/score_cases.md` line 58) that `trial_segment` means jury present, and `bench_trial` means the defendant waived a jury. About 3 h of text would become readable. First check one bench-trial audio file by ear, because SPEC drops jury trials for the Zoom audio and bench trials may sound the same.

Not recommended: splitting long trial spans and reading the pieces. The segmenter already splits docket from trial correctly, and silence plus testimony is not what the SPEC wants.

## Open question for the owner

The loss here is not mislabels. It is the policy. If the goal is to see more entertaining moments, the 71 spans with jury-out passages (judge arguing with lawyers outside the jury, mistrial rulings) are the real hidden material, and a narrow finder pass over only those windows (marker line plus 60 s each side) would read roughly 145 windows instead of 530 h. That would reverse part of SPEC section 2, so it should be his call.
