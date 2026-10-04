# STATE.md sections moved out 2026-10-04 (rules audit)

Superseded or older than a week; kept verbatim. History, not instructions.

## 2026-10-02 - Long-form graphics v3b framing correction
- Completed the requested local fix-up with `python tools/style_sheet_v3b.py`; outputs are in `out/review/style_sheet_v3b/`. V3 script and PNG hashes remained unchanged.
- Seven single-version stills plus 400px copies use approved sneaker footage: a tight defendant crop, a caption-free Boyd crop and the clean opening split. Removed pinned variants; paper dimensions are 85% of v3, with shadows above the y=900-1000 caption lane. Stamp ink now has broken contact, spatial pressure variation, faded edges and slight rotation.
- `motion_test.mp4` cuts approved opening seconds 0-5 and 35-40, with source audio. Slip enters, ellipse draws, completed mark holds three seconds, slip exits; stamp lands with scale-down and shake, then holds.
- Inspected all seven 1920x1080 stills, final 400px sheet, eleven extracted motion samples and three full-size motion frames. Fixed a follow-up-paper face overlap, a clipped old corner bug and overly pale stamp ink during review. Still face-region and caption-lane pixel checks pass.
- ffprobe confirms H.264 1920x1080, 30fps, 300 frames, 10.000 seconds and AAC audio. Full ffmpeg decode passes. Decoded audio SHA-256 matches the source-cut intermediate: 841e902893e1b7ec7209d2bb7ebb9f681af20a510bc4c5c26da6e1bc663f7144.
- Local design audition complete; inherited sample copy is not verified case information. Nathan's visual approval remains pending. No production or publishing changes.

## 2026-10-02 - Long-form graphics v3 (local style audition)
- Nathan requested the approved court-paper house look, replacing v2's subtitle-like dark bars.
- Added `tools/style_sheet_v3.py`; `python tools/style_sheet_v3.py` successfully generated
  ten 1920x1080 stills, ten 400x225 copies, SHEET.jpg, PHONE_CHECK.jpg, stakes and follow-up
  animation strips, source frames, five extracted house references, README.md and MANIFEST.json
  in `out/review/style_sheet_v3/`. V1 and v2 artifacts remain intact; pipeline code is unchanged.
- Directly loads house_intro's paper function and house_longform's shadow/clipping/easing functions
  without executing their top-level production work. Uses the house report's Courier Bold,
  cream fibres, paper grain and red marker geometry; adds cut slips, pinned placement and uneven stamp ink.
- Both original source tiles are retained (Boyd left, courtroom right), uniformly scaled into a
  1920x1080 black canvas with source-style margins; Zoom chrome and source name labels are excluded.
  This is a two-up source composition, not a full-bleed single-tile crop.
- Inspected all ten full-resolution stills and the final 400px phone sheet, plus both motion strips
  and the approved house-reference sheet. Tightened follow-up paper fit and moved section tab/bug
  onto the footage. Seven face regions remain pixel-identical to SOURCE.png in all rendered samples.
  The face check rejected an intermediate section-tab shadow overlap; moving the tab higher fixed it.
- Self-review: paper/type/marker identity is consistent across the elements; sample copy reads at
  400px, with the tiny translucent corner bug intentionally secondary. Ruling card is under 30% width.
  Nathan's visual verdict remains pending. Requested copy is a design sample, not verified case facts.

## 2026-10-02 - Long-form graphics v2 (rejected; retained for comparison)
- Nathan rejected v1 typography and scale. Added `tools/style_sheet_v2.py`; preserved v1.
- Inspected the approved sneaker opening at 12s (court tag) and 22s (paper graphics) before rendering.
- `python tools/style_sheet_v2.py` produced fourteen 1920x1080 stills, fourteen 400x225 copies,
  SHEET.jpg, PHONE_CHECK.jpg, SOURCE.png, MANIFEST.json and README.md in `out/review/style_sheet_v2/`.
- A uses translucent charcoal plates; B uses a soft gradient. Both use Archivo and TTTHeadline,
  sentence case, full-bleed real footage, 96px lower-thirds, 128px ruling cards and a small translucent TTT bug.
- Viewed every still at full resolution and every 400px version on the phone sheet; re-viewed the revised
  ruling pair at both sizes. Removed a decorative dot and tightened that plate after visual review.
  Final judgment: restrained broadcast/documentary appearance; small secondary labels remain intentionally quiet on phone.
- Final render passed exact-pixel checks for six face regions. Initial overlap failures correctly caught
  background faces; moved larger cards lower and tightened gradient falloff. Archivo 48px cap height measured 33px.
- Nathan subsequently rejected v2: it reads as subtitles, A/B are nearly identical and lack identity.
  Sample wording is not verified for the pictured case.
  No production configuration, accepted house video, or publishing state changed.

## 2026-10-02 - Long-form graphics style audition v1 (rejected; retained for comparison)
- Added `tools/style_sheet.py`; `python tools/style_sheet.py` renders fourteen 1920x1080 stills,
  `out/review/style_sheet/1A.png` through `7B.png`, plus `SHEET.jpg`, `PHONE_CHECK.jpg`,
  `SOURCE.png`, `MANIFEST.json` and `README.md`. A = clean network; B = bold true crime.
- Source: existing `D:\Boyd Clips\docket_cache\8BpyYIAS6b8.full.mp4`, 5200 seconds (01:26:40).
  Cropped the central court picture to omit the bottom Zoom logo; scaled uniformly, with no face edits.
  Requested copy is marked as sample copy, not verified claims about the pictured hearing.
- Read the long-form/render/house entry points, `tools/house_intro.py` paper renderer and Remotion sting
  palette/type. Reused Oswald/Anton/Arial/Consolas, charcoal/ivory/red and paper-yellow accents.
- Opened all fourteen final PNGs at full resolution and the 384px-wide phone comparison. Enlarged court
  location text and the bug label after review. No text/face overlaps observed; pixel comparisons preserve
  all eight manually marked face regions, including background people. All graphics remain outside the
  court picture. Dimensions and output hashes are recorded in the manifest.
- Complete as a style audition. Awaiting Nathan's look selection; no pipeline code or configuration changed.

## Session 2026-09-29 (late morning) - update
- PUBLISHED public 2026-09-29: handcuffs Short https://youtube.com/shorts/l3TuDJT7Xjs - title "Judge Boyd Has a 20-Year-Old
  Probationer Handcuffed and Sent to Lockup", cover HANDCUFFED IN COURT. Long-form for h0UH:6582 rendering; set its link
  in the Short's description / related video when posted.
- SENT (not posted): handcuffs Short h0UH9b8ymco:6582 v2 - opens on "Deputy Laura ... place the handcuffs on him
  please", loops at the end (Nathan asked); cover "HANDCUFFED IN COURT" generated earlier (new run proposes
  "HANDCUFFED AT 20", not generated). bHAu 8338 Short passes all checks; its cover is still weak ("PROBATION
  EXTENDED", click 5) - proposed "WOOHOO I'M FREE", awaiting Nathan.
- New: `boyd run --case K --hook "words"` (Nathan names the opening line; loops when it is the ending).
- Fixed: mumble lines, connector-start cuts, speaker smoothing vs voice+lips (locks), tail framing, same-instant
  word crash, optional C banner dropped not held, age != sentence in title grounding, per-piece best packaging,
  check_short false alarms. Anchor sweep 3d64d6a (edit prompt no longer "cut like the rivals"; punch_zoom 1.08).
- HELD: Of3W:3461 (Boyd in profile at webcam edge at payoff); Pgm0:10740 (edit kept reporter dictation);
  Pgm0:5819 (Boyd face ghosted at tail - source); WQMM:5612 (short-interjection speaker cards); W62c:4616
  (layout QC top_subject_centered). Short interjections ("OKAY", "YES MA'AM") still mislabelled - top defect.
- 7 packages stamped TITLE v10 need rebuild before posting (crowbar, X6UH, h0UH 2000, Of3W...).

## Session 2026-09-29 (morning) — where things stand (read before continuing)
- SENT to Nathan (none posted): crowbar 2ke8yWbgfnk:5258 (86 s, hook-first) + thumb B "90 DAYS IN CUSTODY"
  (real Boyd mid-sentence; side-by-side vs Moore sent, awaiting his verdict); bHAu 8338 (40 s); X4fi 4400 (77 s).
- Nathan's latest asks: every Short needs a really strong hook (done: hook_line + cold open); cut Spanish-to-
  interpreter dead air (done: wordless_s 1.5); thumbnails were "slop" (fixed: no comma headlines, Boyd frame
  mid-sentence); after Boyd's question cut straight to the answer, no mumbling (done: _mumbled lines dropped,
  commit "Mumbled lines are never offered"); endings must be statements (done: trim trailing question/fragment;
  rule cut never ships filler opener / bad ending).
- IN FLIGHT: bHAu re-render proving the mumble cut (scratchpad batch16/bHAu_mumble.log) -> check it goes
  straight "why are you using drugs on this probation" -> "I was just a little stressed out", then send.
  Queue renders: h0UH9b8ymco:6582 (handcuffs), Of3WRJrWw0U:3461, Pgm0q_csnVY:10740 (batch16 logs).
  Full rival study running (reverse_edit run --top 0, ~288 Shorts) -> re-tune output.short.cut_craft after.
- HELD / known issues: h0UH:2000 (garbled captions at the ending - dropped); X6UH:6317 ("From who?" speaker
  repair missed); WQMM:4321, sB8Y:2943 (speaker/caption); 5OZS:816 (multi-tile Zoom, defendant tile ambiguous);
  kL:3159 (headroom). tools/selftest_all.py has 2 rows pointing at archived tools (file has another session's
  uncommitted edits - left alone).
- Thumbnail spend: Nathan approved generating the passing (>=7 click) pairs for the Shorts ("yes approved hurry").

## In progress

- Pipeline slop sweep (2026-09-29, parallel agents, Nathan: "take a look at
  everything quickly ... correct and remove it dont make it over complicated").

## Next

0i. (2026-09-29 18:30) APPROVED packaging method (commit 95f94cd): SPEC §5, R64/R65, tools/package_case.py
   (casefile -> prepare -> generate --approve). Approved long-form set + TITLES.txt on Desktop
   `BOYD READY 2026-09-29/Long-form thumbnails`. Tool test on 3S7qk31dXdU:1: run 1 picked the rejected
   "THIS IS YOUR ATTORNEY" -> rejections added to its prompt; run 2 picked WANTS A NEW LAWYER (but that
   answer is in its examples - first real test is a case it has never seen). Not wired into `boyd run` yet.

0h. (2026-09-29 17:30) Packaging rebuilt from knowledge, not the pipeline (R64). CASE_FILE.md per hearing in each out/review/*_lf_thumbs/.
   Playbook from 3,004 rival videos / 18 channels: docs/reference/PACKAGING_PLAYBOOK.md (+ research/packaging_2026-09-29/).
   Thumbnails: nurse set (MINE_1 / V2_B / V2_C, Nathan: "fire"); jumpsuit / law school / stolen car / seven kids A-B-C in
   out/review/_casefile_thumbs_2026-09-29/ (SHEET_*.jpg) - awaiting Nathan. Known risk: faces are 20-100 px in the Zoom tile, so the
   generator reconstructs them; stolen-car B side-eye is largely invented. Pipeline packaging not yet rewritten to this method.

0g. (2026-09-29 16:00) Long-form thumbnails WITHOUT long-form renders (Nathan: "you dont have to make the videos fully yet just the thumbnails").
   Audit of the brain A/B/C copy (Nathan: "im pretty sure theyre retarded"): B slot is always the sentence (scores 3-5), thumb repeats the
   title, report-style titles, arrow pointed at ceiling, identity QC failure still delivered, click check blind to the image. Built instead:
   out/review/*_lf_thumbs/MINE_*.jpg (Boyd's own line, no arrow) + LOUD_B (zoom+circle) / LOUD_C (arrow) for nurse + jumpsuit,
   AB_sheet_*.jpg. Scripts (session scratchpad): lfthumbs.py, mythumbs.py, myloud.py. Nathan approved exaggerated treatment, same words OK.
   Remaining: law school, stolen car, seven kids (inputs preparing).

0f. (2026-09-29 15:15) READY folder on Desktop: `BOYD READY 2026-09-29` (5 Shorts + covers + title txt): #1 nurse Of3WRJrWw0U:6925 (re-framed with
   `--defendant-x 245`), #5, #8, #9, #10. Not uploaded. Remaining 5 still blocked: #2 W62cPKxSFt8:4616 (counsel at tile edge, 179 s monologue cut),
   #3 X6UHdjrHx0c:6317 (Boyd's 'from who?' captioned on defendant half; 139 s), #4 5OZS4uy5J84:816 (right tile with --defendant-x 860, but brain
   cut fails the cut rules x3), #6 D1KUxuqopi0:13006 (admission mumbled; strict endings make the brain fail; prior render ends 'I might have'),
   #7 kL-bERpmFww:3159 (lying in bed, headroom). Commits 1a3e834, 8e1f538 + ending words.

0e. (2026-09-29 13:30) Covers generated + sent (1 image each, Codex): #5 3S7qk31dXdU:1 "NO NEW ATTORNEY", #8 dKkp-5UvZQs:9795
   "YOU'RE NOT AN ATTORNEY" (Short sent too), #9 zHchVGBX9iA:3129 "SMOKED WEED IN STOLEN CAR" (rims version rejected), #10 WQMMqJp9s0g:4321
   "SHE LOST ALL 7 KIDS" (wrong-person version discarded). Titles changed in each manifest to the higher click-score option (backups manifest.json.bak-*).
   Fixes committed 1a3e834. One image wasted (rims regenerated when a 6-word prepare failed). Still unfixed: #1 top tile = counsel, #2/#3/#6 cut problems
   (brain edit is cached - re-running gives the same cut), #4 ambiguous tile, #7 headroom.

0d. (2026-09-29 13:00) Top-10 breakout batch on editor v18 (`--at ... --short-only`), results:
   SENT to Nathan (render watch ok + frames checked): #5 jumpsuit `2023-07-18_3S7qk31dXdU_1_short_only` (cover step failed: no forward Boyd frame),
   #9 stolen car/weed `2025-08-19_zHchVGBX9iA_3129_short_only`, #10 seven kids `2023-08-01_WQMMqJp9s0g_4321_short_only`.
   NOT sent: #1 nurse (top tile is a man in a suit, not the defendant - watch passed it wrongly), #2 YouTube lawyer (cold open + ends on a question),
   #3 babies (140 s, ends mid-sentence 'you are not'), #6 mechanic (cut mid-sentence 'I will not give you any', ends 'being maybe'),
   HELD: #4 crystal ball (ambiguous defendant tile), #7 clothes (top_subject_headroom, she is lying in bed). #8 law school rendering.
   Changes: pre-brain plan no longer refuses a too-SHORT rule cut either (payoff_editor brain_trims; tests pass); viral-seed bangers
   added to work/3S7qk31dXdU and work/dKkp-5UvZQs bangers.json (backups *.bak-20260929-viralseed) - finder had scored them 5 / missed.

0c. (2026-09-29 10:15) Handcuffs Short rejected ("a brand new clip weve never seen"). New: meth-lie Short sB8Y8G05m2k:2943; brain cut rejected by Nathan (verdicts file); continuous re-cut hand-trimmed to `short_trim73.mp4`. Open defects: cold open can start/end mid-sentence; off-mic defendant answers are cut as wordless gaps; karaoke off-by-one reported, not reproduced. D1KUxuqopi0:13006 (mechanic) render in progress.

0b. (2026-09-29) Nathan passed on crowbar + X4fi ("so average"). Post-now pick: handcuffs Short `out/review/2023-08-14_h0UH9b8ymco_6582_short_only` (viral seed #4, rival 891k views; render_watch PASS; frames checked). Long-form render started: `boyd run --case h0UH9b8ymco:6582`. Fix: pre-brain plans no longer refuse a rule cut past 180 s (`plan_short(brain_trims=)`, `verify_banger(length_checked=)`); the brain's final plan still enforces the limit. W62cPKxSFt8:4616 then held on layout QC (top_subject_centered) and a 179 s mostly-monologue cut - dropped.

0. (2026-09-29) Post-now pick: crowbar Short `out/review/2026-09-22_2ke8yWbgfnk_5258/short.mp4` (render_watch PASS, 85.7 s, not in posted_videos.json; frames checked by eye). Sent to Nathan; he rejected it and X4fi as "so average" and wants a fresh, entertaining one. Rendering `boyd run --case 5OZS4uy5J84:5119 --short-only` (Solar: kids on probation + caught lying about other cases + prison); backup Pgm0q_csnVY:5819 (Zulak, 'your attorney hasn't gotten in trouble').

1. Show Nathan the v13-hook renders above (phone-size) and record his verdicts in
   `docs/verdicts/team_A_verdicts.md`.
2. Crowbar thumbnails: regenerate only with his OK (the 09-29 set was "slop";
   the face scorer is fixed, nothing regenerated). `boyd thumbs --case 2ke8yWbgfnk:5258 --approve`.
3. One full case end to end approved by Nathan before any daily automation.
4. Nathan picks on the viral-seed page (https://claude.ai/artifact/PpKR4idtJGgbZrxELRTANt).
