# STATE — Boyd Clips (current truth, 2026-09-29)

One page. Add dated lines under the right heading as work happens; move
anything older than a week or superseded to `docs/archive/`. The full running
log to 2026-09-29 (and the 2026-08/09 handoffs) is kept verbatim in
`docs/archive/STATE-history-2026-09-29.md` — history, not instructions.

Nothing is uploaded or published without Nathan's OK in that turn.
Launcher: `python -m boydclips.cli ...` (pythoncore-3.14; the PATH `boyd` lacks
cuBLAS, `.venv` lacks PIL). Commit named paths only — another session keeps
bodycam files and uncommitted CLAUDE.md / pipeline.yaml edits in this repo.

## STRATEGIC (2026-09-29, verified): the source ends Dec 31, 2026
- Judge Boyd LOST the March 3, 2026 Democratic primary to Stephanie Franco, who ran against the livestream; Franco is
  unopposed in November; Boyd's term ends 2026-12-31. After that, new 187th footage very likely stops, and her court
  channel (1,789 videos) may be deleted (OCA: "may be deleted immediately"). Sources + niche brief:
  docs/reference/niche/README.md. Decision for Nathan: archive the back catalogue now? Plan the Jan 2027 pivot.
- Big Boyd clip channels are dormant (Crimes & Courtrooms, Law & Justice USA, Time Served: ~0 uploads in 14 days) -
  the lane is open for the next 3 months.
- ARCHIVE started 2026-09-29 17:05 (Nathan: yes): all 1,789 court-channel videos -> D:\Boyd Clips\source-archive\
  captions\<date>_<id>.en-orig.json3 (word-timed auto-captions, the format transcribe.fetch_captions reads) + meta.jsonl
  (title, date, duration, views, description). ~2.3 MB/video, ~4 GB, ~2.5 h. Resumable: run resume_archive.sh
  (skips IDs already in captions/; yt-dlp never writes done.txt on --skip-download); archive.log ends 'FINISHED' when complete. Video files NOT archived (several TB).

## 2026-10-01 night - REDO SET 2 (Nathan: "I also wanted you to do these thumbnails as well and the spider monkey one, be efficient")
- Sources found by matching each posted video's YouTube auto-captions to work/*/transcript.json (rare 4-grams):
  11_PVRXnPRc tbcRFeUd8Ts:4960 | 1vxNnl1ULv4 GP0apLeja_k:2498 | 5A-NDNUB3ik eGhVTVTP3-A:7369 | A6gxdEg5kN0
  kAtSjdxZjLg:9755 (first 272 s; the rest is ZFzEhPbtP_g ~7920) | fDBeKRd8lxg JTvmXlUgm7o:3075 | iaJQCLjtW6c
  JTvmXlUgm7o:6719 | K-l3RAORY7Y d36sw82Db1o:4040 | LAwYIT-HH5U vRodU8tlEt0:130 | q0TmaHt4Jms qaIwPERIac8:5945 |
  wpfuNO92PzE hLkacu7GObk:1340 | YdbnLs6Z620 evuO7Mr3q7E:4765 (the pregnant woman is the 3rd hearing in that video) |
  Short fvpAA5dzC8Q 2XkPnvstmRQ:6232. o1S6Kbnckro is Judge Fletcher (not in our cache) - not redone.
- Batch: D:\Boyd Clips\repack_jobs3.txt -> repack_fetch3.sh + repack_driver3.py (log repack_driver3.log).
- Spider monkey Short cover DONE locally: out/review/repack_short_2XkPnvstmRQ_6232/short_cover.jpg (frame 6262 -
  Boyd's eyes open; face gate ok, sharpness 101/167), staged _upload/redo/fvpAA5dzC8Q/cover.jpg. New title
  "He Came for a Plea Deal. The Judge Asked Where the Spider Monkey Was #shorts" (TITLE_OK). Studio thumbnail upload
  BLOCKED by the auto-mode classifier [Create Public Surface]; title edit undone, nothing saved.
- 2026-10-02 ~00:30: redo set 2 images DONE (review sheets out/review/redo2_sheet1.jpg + sheet2.jpg, sent to Nathan).
  New rules c75e9f2 + 9666748 (thumbnail judged with no title, free words, legibility caps, act not lecture). Held
  (2-way tests): A on thug-disbelief, IZZY93, pleading thug, pregnant; C on credit card. Known nit: entitled-punk B right
  label "JUDGE HE SHOULDVE GOT PRISON" lost its punctuation. Rubio cover remade (LIED ABOUT METH IN COURT; first try
  circled counsel because my hand re-prepare dropped defendant_face_px). Galvan cover done. Studio apply still blocked.
- Nathan asked to be reminded after this: add more popular viral judges.

## 2026-10-01
- CASE FILE + concepts (no images, no spend) for repack qaIwPERIac8:5945 (posted q0TmaHt4Jms, 321 views): out/review/
  repack_qaIwPERIac8_5945_package/. Ex-girlfriend stalking/assault/evading; asked 4 yrs, Boyd gave the 8-yr cap.
  "SHE DON'T WANT YOU ANYMORE" (7202) confirmed by captions + Whisper; captions' "I was that person" (7157) is
  DISPUTED by Whisper, so it is not used. Brief said "no rivals": yt-dlp found 5 plus ours (Trial Tales 1.5K, Court Tapes 1.2K, ...),
  all under 1.6K views. Already in custody, so B uses ASKED FOR 4 / GOT 8 YEARS. Awaiting Nathan's stranger-test review.
- CASE FILE + concepts (no images, no spend) for repack 3FMy2Kvu3UA:3703 (posted lwpngpcZvd0, 3 yrs prison, State asked 2):
  out/review/repack_3FMy2Kvu3UA_3703_package/{CASE_FILE.md,concepts.json}; lines checked with faster-whisper small.en.
  A "YOU'RE NOT IN HIS LIFE" / B SAID SHE CHANGED -> GOT 3 YEARS (no cuffs on camera) / C KICKED OUT OF REHAB. Awaiting Nathan.
- PUBLISHED (instant Premiere, Nathan: "INSTANT PREMIER"): handcuffs LONG-FORM h0UH9b8ymco:6582, video LrORjaboxjI
  (https://youtu.be/LrORjaboxjI), file D:\Boyd Clips\handcuffs_longform_2023-08-14.mp4 (Sep 29 v4 render, old graded
  look - Nathan: "its fine to post"). Title A "Judge Boyd Had a 20-Year-Old Handcuffed in the Middle of His Hearing";
  Test & Compare title+thumbnail A/B/C from Desktop "11 Handcuffed - A/B/C" (B "He Walked Into Court Free and Left in
  Handcuffs", C "20 Years Old and Testing Positive for Cocaine and Meth on Probation"). Not made for kids, monetization
  on, ads "None of the above". Handcuffs Short l3TuDJT7Xjs Related video -> LrORjaboxjI (checked on the public page).
  Nurse Short mgGRdGq9j2M already links to d2f5pMXvBSs (checked). Replies posted as TTT: @AaronProvince "Show the
  whole video" -> link; @rockbrown8779 "10 years for what" -> felony probation, third motion to revoke, up to 10
  years if revoked, charge not stated, link; @suzzzzzzy "zoom or split screen?" -> both (Zoom + courtroom camera).
- Narration back to basics (Nathan: "cut that whole idea lets just go back to the basics ... the regular v4 voice and
  script were better"): Eric, eleven_v4, one take, calm documentary script (planner prompt restored, nurse example).
  Custom voice / take-picking / UTMOS work removed (house_voice.py, voice_metrics.py, research/voice).
- Stolen-car 8BpyYIAS6b8:5127 remade: new hook (Boyd: "So you're 18. So you bought a stolen vehicle from somebody
  who's younger than you... I don't know what the world is coming to.") as a two-shot + documentary narration,
  caption "Act of rebellion." fixed.
- SCHEDULED (Nathan: "post the short at 12 pm and the long form at 6 pm"):
  - Short uXE5ws9JrTU "He Bought a Stolen Car From Kids in an Instagram Group Chat", public Oct 1 2026 12:00 PM,
    cover "KNEW THE CAR WAS STOLEN" (Nathan: "bought it from kids is weak and not context"; the brain's "TWO FELONIES
    AT 18" had failed the click check; PENDING + manifest fingerprints updated, backups *.bak-twofelonies and
    short_cover.boughtitfromkids.jpg), checked after reload. Description links the long-form.
  - Long-form 5ETics0XJ5E "He Told Judge Boyd He Knew the Car Was Stolen When He Bought It", public Oct 1 2026 6:00 PM,
    Test & Compare title+thumbnail A/B/C (B "18, Two Felonies, No Diploma, and He Quit School Over Wearing Slides",
    C "He Bought a Stolen Car From Minors on Instagram"), monetization on with mid-rolls, ads "None of the above".
  - TODO after 6 PM: set the Short's Related video to 5ETics0XJ5E (the picker lists only public videos).
- Two more full packages (Nathan: "make 2 more videos from begging to end the whole package"; NOT to post without his OK):
  - Sneaker dropout h0UH9b8ymco:11381: Short rendered, but it ENDED ON BOYD'S SET-UP ("Tell the truth, shame the
    devil") with his answer "Dirty, man." cut off. Cause measured: payoff_editor's under-3-words fragment rule
    trimmed the answer, then the question. Fixed (b4a200d, EDIT_VERSION v23, tests/test_audit_editor_short_answer.py
    fails on the old code); Short to be re-cut with --revisit-reason after its house plan finishes.
    Thumbnails: A `DRUG TEST? "DIRTY, MAN"` (was "DIRTY, MAN" alone; concepts.json.bak-dirtyman) stranger 7/10;
    C rewritten by the pipeline to "JUDGE DOUBLED HIS PROBATION" (State asked 2, Boyd gave 4: 11638/12159/12360;
    old C.2yearsbecame4.jpg) stranger 7/10, regenerated + shown; B HELD - Nathan rejected "BEST SNEAKER STORE /
    IN THE WORLD" ("if there was person that's never seen a court clip before they should be able to understand
    what the video is AND want to watch it" ... "remember that for this and the other thumbnails"); two pipeline
    rewrites (6/10, backstory) and my "NO MONEY FOR A STORE? / BUT I HAD SHOES" (4/10) all failed -> plan an A/C
    2-way test. Stranger test now gates every A/B/C before credits (9d976da). Cover waits for the re-cut (the
    pipeline itself held "4 YEARS PROBATION": the Short never shows it).
  - Grok critic DOWN: "Grok Build usage balance exhausted" (HTTP 402) - checks run on Claude alone until it refills.
    UPDATE 12:40: Short RE-CUT by the fixed editor (old folder in out/review/_superseded/...v1-ended-on-setup):
    67 s, ends on "Dirty, man.", render_watch ok, sent. Cover: the pipeline held its own "4 YEARS DEFERRED"
    (jargon); replaced with "ADMITS HE'LL FAIL DRUG TEST" + Short title "He Told the Judge His Drug Test Would
    Come Back Dirty" (critic 7/7; backups *.bak-4yearsdeferred), generated + sent. Long-form plan: cold open now
    both faces (ab4fed2), DIRTY bracket moved to 12247.18, intro tag JOSUE TORRES RAMIREZ / AGE 20 (5b08b1a),
    marked reviewed; RENDERED 12:52: D:\Boyd Clips\sneaker_longform_2023-08-14.mp4 (641.2 s, -14.2 LUFS). Frames
    checked: cold open both faces throughout, sting, JOSUE TORRES RAMIREZ / AGE 20 tag, highlighted paper, judge
    tag, report pages, two-shot through the admission, DIRTY bracket at 483 s, end card. Opening 40 s sent
    (D:\Boyd Clips\phone\sneaker_longform_opening_40s.mp4). Package = Short + cover + long-form + A/C (B held).
    READY LOCALLY - not posted (needs Nathan's OK).
  - 9-year robbery deal 8BpyYIAS6b8:2532: Short 83 s, loops "I will tell you this" -> "You're lucky ... nine
    years" hook, render_watch ok, sent (phone copy D:\Boyd Clips\phone\robbery_short_2532_phone.mp4 - the full
    file is 30.1 MB, over the 30 MB phone limit). Its case package CRASHED mid-run (ImportError TITLE_LEAD: I
    edited package_case.py while the run was live) so no house plan was made; `boyd house ... --stage all` started
    12:35 (D:\Boyd Clips\house_8Bpy_2532.log). A/B/C generated + sent, stranger 7/7/7: A "ASKED THE JUDGE FOR 7
    YEARS" (rewritten from "LUCKY TO GET 9 YEARS"), B "BEGGED FOR PROBATION / GOT 9 YEARS" (real deputy frame), C
    "ROBBED DRUG DEALERS / JUDGE GAVE THEM $0" (rewritten). Cover: pipeline held "9 YEARS" (5/10) -> "ROBBED DRUG
    DEALERS AT GUNPOINT" (7/10; stipulations: co-defendants pointed handguns, deadly-weapon finding; he says he had
    no gun himself, so no "pulled a gun"), generated + sent. Short title "Man Gets 9 Years in Prison for Armed
    Robbery of Drug Dealers". Defendant called as "Jacob Christian ..." - name tag via the new lookup at plan time.
- REDO ALL (Nathan: "go through all the other videos thumbnails and titles and redo them all in our new style";
  scope answers: "Boyd clips only", "A/B/C test each"). 17 Boyd long-forms (not the Soto series, not today's 3 or
  the nurse; OGj_eLUXjrk is Unlisted - skipped). Each: tools/repackage.py (full-docket fetch + local cut ->
  out/review/repack_<vid>_<start>) -> case file -> stranger test (+rewrites) -> A/B/C images -> show -> Studio
  title+thumbnail A/B test + tags. Batch: D:\Boyd Clips\repack_driver.py (log repack_driver.log), jobs in
  repack_jobs.txt / repack_jobs2.txt; Garcia fml1wsqWN5I run by hand first. Source map (posted -> case):
  EPK7BJoPn5M Y3UGSc7Cx3Q:8659 | AFlXF1ez68Q Y3UGSc7Cx3Q:7723 | qLhDyrD1f4M oL6lV6gCyOc:736 | lvvPd7URzr8
  H_hXwF2dl7E:3540 | A__5ADe36Ys mvGmUbuS0sU:6650 | WLK5P-I03sg bHAuH5U4NYI:4383 | UEqhw3ZfsrU jdzBCVXENUk:3840 |
  fml1wsqWN5I dAKO7myCd-g:8340 | -6cZsTtZQxc eWsve0icYUk:2284 | yL4Ylx15HIY TZsrm_Kwx2s:11060.4 | 9mrARjeKJd8
  QzcSk3BNYqI:3484.2 | BmM4AsCk86g GUOzwzGiPYU:4669.6 | ESSF8lSkNN4 l19Ijva3Rsk:10570 | vLCkL_X1tWE
  EwwnbiAQtFk:3574 | lwpngpcZvd0 3FMy2Kvu3UA:3703 | gMdQwkaFGMw JgvW7oCQxuI:6746 (found by transcript search) |
  2tJ0z89Ks-I jbspc5zq__g:7904 (found) | onrbxvMjkFU 39p9MGKHNcQ:554 (found; Amber Cortez).
- FACES (Nathan: "judge boyds face it looks all uncanny" ... "make sure that never happens to any thumbnail", then
  "still looks like slop look how blurry it is ... figure out what's causing u to produce slop and fix"):
  measured cause of BLUR = my first face fix (brief "keep the frame's soft look" + native stills) - every face made
  with it 2-6x less sharp than the approved set. Fixed (0cc73e0, then main-face-only blur floor): crisp faithful
  brief (same eye colour/age), 2x stills from the best-bitrate format, face_gate = measured blur floor 40 + narrow
  critic (different person / changed or glassy eyes). A broad "uncanny" critic failed approved thumbnails and a
  calibration sheet let rejects through - don't go back. Remade crisp: robbery C (535), both Short covers
  (sneaker 101/686, robbery 208/761). Jail-deputy fml1wsqWN5I live test back on its ORIGINAL B/C (B.orig/C.orig;
  my soft remakes had gone live briefly). regate_driver (D:\Boyd Clips\regate_driver.py) is re-checking every
  redo set + remaking soft ones.
- Robbery long-form re-rendered (cold open was on the RESTITUTION page; planner now splits a page around the hook
  with a 1.2 s gap): D:\Boyd Clips\robbery_longform_2024-07-09.mp4, 1112.7 s, opens on both faces, QC 0.
- SCHEDULED (Nathan OK'd "schedule the finished videos and shorts you made today"; standing cadence in memory
  boyd-posting-schedule: 8 AM long / 12 PM Short daily, >= 1 week ahead). All: not made for kids, ads "None of the
  above" (Safe for ads), tags incl. judge boyd / judge stephanie boyd, schedule read back after reload.
  - Oct 2 8:00 AM long Jhm0OTE2Cbg "He Just Got Probation, Then Told Judge Boyd His Drug Test Would Come Back Dirty",
    monetization + mid-rolls. A/B/C test NOT set yet (waits for the face-gated A/B/C).
  - Oct 2 12:00 PM Short xkqLo0bFzY8 "He Told the Judge His Drug Test Would Come Back Dirty", cover ADMITS HE'LL FAIL
    DRUG TEST (crisp remake, seen after reload), description links Jhm0OTE2Cbg.
  - Oct 3 8:00 AM long UaFdUHpVt7I "He Robbed Drug Dealers, Then Asked for 7 Years Instead of 9 - The Judge Said He
    Was Lucky", monetization + mid-rolls. A/B/C test NOT set yet.
  - Oct 3 12:00 PM Short yab_N6VlZzE "He Robbed Drug Dealers at Gunpoint, Then Asked the Judge for 7 Years" (the
    pipeline's "Man Gets 9 Years..." scored 7; this one 8 on CLICK_PROMPT), cover ROBBED DRUG DEALERS AT GUNPOINT
    (seen after reload), description links UaFdUHpVt7I.
  - TODO: Related video on both Shorts once each long-form is public (picker lists public videos only).
  - studio_upload.ps1: the first live run REFUSED ("file-name box changed") on all 3 uploads, the retry handed the
    file every time - looks like the Open dialog's autocomplete rewrites the box once; not yet fixed in the script.
- Face gate v3 (c9eb29d): the blur floor held two crisp eWsve images after 3 tries each (grey C-style background
  face measured 2 with the hero's face behind his hands; a crisp profile measured 7). Faces with saturation < 25 or
  eye span < 0.25 box width are no longer measured; soft rejects still fail (tests/test_face_gate_floor.py, negative
  control checked). eWsve B/C = their try3, passed v3 incl. the critic. regate_driver restarted on v3 (skips the 8
  sets already checked).
- Every thumbnail made while the soft brief was live (14:10-15:02) moved to *.softbrief.jpg for a crisp remake,
  gate pass or not (8Bpy A measured 47, h0UH A 67 - visibly soft): 39p9 A, h0UH A+B, 8Bpy A, 3FMy B+C, bHAu A.
  h0UH/8Bpy are at the end of the driver's list; 39p9/3FMy/bHAu go through regate_followup.py (below).
- Grok critic is down: "Grok Build usage balance exhausted" (402) - stranger checks run on Claude alone until
  Nathan tops it up (not done: costs money).
- Held by the stranger test -> agent rewrites (15-16:00), applied to concepts.json (backups *.pre-*-20261001):
  - Perry oL6l C: MOM PAWNED STOLEN JEWELRY BECAUSE HER TEEN SAID SO / "Mom Gets a Felony After Her Teen Told Her to
    Pawn a Stolen Bracelet" (agent scored 8, 7; grounded 1267-1270, 1334-1350, 1563). The "$20" angle scored 4-6.
  - Moore Y3UG_7723 A: WOULDN'T TURN HIMSELF IN BECAUSE OF HIS KIDS / "Dad Wouldn't Turn Himself In Because of His
    Kids. He Got 8 Months" (7, 7; grounded 8033-8040, 8067-8072, 8288-8291); looks de-Europed.
  - still running: eWsve A, jbspc A (held at 5 by the driver's vet at 15:36).
  - Both applied slots are re-vetted by the driver when it reaches them; it generates them if they pass.
- Gate gap (16:00): H_hX A (Robinson, "ROBBER TRIES BIG WORDS", 13:45) is the image Nathan called uncanny at 13:59
  ("the one thats uncanny is the first robber tries big words on the judge thumbnail") - it was never remade and
  face gate v3 passed it (airbrushed skin + glossy lips on Boyd; the critic prompt accepts polished faces). Moved to
  A.uncanny-nathan.jpg, remake queued. Prevention is the brief (no airbrush / glossy lips since 0cc73e0); the gate
  does not catch this defect - human review stays required.
- Redo sets NOT yet live on Studio (only fml1wsqWN5I runs a test, on its original B/C). Shown to Nathan 16:05,
  face-checked against FACECHECK.jpg: Eww vLCkL_X1tWE, GUOz BmM4AsCk86g, jdzB UEqhw3ZfsrU, 39p9 onrbxvMjkFU.
  Second batch shown ~16:15: H_hX lvvPd7URzr8 (A remade 15:50, Boyd no longer airbrushed), 3FMy lwpngpcZvd0,
  bHAu WLK5P-I03sg, JgvW gMdQwkaFGMw, eWsve -6cZsTtZQxc (B+C only). Waiting on Nathan's OK to apply.
- eWsve A stays held: agent pick "ACCUSED OF RUNNING FROM POLICE AGAIN" scored 6, 6 in the pipeline check (the
  "accused of" softens it); the pipeline's own rewrite ($55 fees) 6; toddler / phones / jail-has-room quotes 4,
  "PAID $55 IN 2 YEARS, OWES $6,399" 6. Plan: 2-way test B vs C. concepts.json holds the agent pick (headless
  $55 version saved as concepts.json.headless-55-20261001).
- jbspc A rewritten (agent, 7 in 5 of 6 runs): "REST OF YOUR LIFE IN PRISON" (quote, Boyd 8982.8-8983.6) /
  "Burglar Gets 18 Months, Then Hears He's on Track for Life in Prison"; made 15:52, gate ok, face-checked.
  Shown with l19I ESSF8lSkNN4 (driver remade 15:52) - 11 sets now waiting on Nathan's OK.
- Nathan OK'd (16:25): "Yeah upload them all but on the stolen car one don't add where it says 3 years probation
  thumbnail just a and c pls" -> l19I ESSF8lSkNN4 = A + C only. Staged _upload/redo/<vid>_<slot>.jpg + plan.json
  (titles all TITLE_OK, length flags only). Studio: edit page -> title "A/B Testing" -> "Title and thumbnail" ->
  3 file-loaders (DOM order = slots 1-3) + 3 title boxes -> Set test. vLCkL_X1tWE dialog filled (A/B/C images +
  titles) but NOT set: the auto-mode permission classifier denied the next browser step as "[Production Deploy]".
  No live video changed yet. Waiting for Nathan to clear that.
- Nathan 16:55: "Ok" -> Studio A/B tests applied (Title and thumbnail, each verified "Running..." after reload):
  vLCkL_X1tWE, BmM4AsCk86g, UEqhw3ZfsrU, onrbxvMjkFU, lvvPd7URzr8, lwpngpcZvd0, WLK5P-I03sg, gMdQwkaFGMw,
  -6cZsTtZQxc (B+C), 2tJ0z89Ks-I, ESSF8lSkNN4 (A+C). Tags: base set added where missing, kept under the 500-char
  limit (-6cZs hit 509 -> dropped my 'zoom court'). Old stopped/finished tests were replaced (BmM4 thumbnail test
  Sep 5-6 winner LICENSE DENIED; ESSF8 thumbnail test Sep 5-6 winner LOST THE KEY?; -6cZs title test Sep 6-20 no
  winner). Studio quirks: the A/B dialog exists twice in the DOM (pick the visible one); typing goes to the video
  player (its 'f' key = fullscreen) unless the title box really has focus - insert titles with focus() +
  execCommand('insertText'), tags the same + one Return key.
  Continued (all verified "Running..." after reload unless noted): Jhm0OTE2Cbg sneaker A+C and UaFdUHpVt7I robbery
  A/B/new C both read "Ineligible" while scheduled (start when public - CHECK Oct 2 / Oct 3 after 8 AM; robbery's
  shown thumbnail is now A, the blue-eyed C is gone), A__5ADe36Ys, qLhDyrD1f4M, 9mrARjeKJd8, AFlXF1ez68Q,
  EPK7BJoPn5M (replaced a running old-style 'When Judge Boyd...' test with no data yet). Old tests replaced: A__5
  title Sep 10-24, qLhD title+thumb Sep 12-26, 9mrA thumb, yL4Y thumb Sep 5-19 - all 'not enough impressions'.
  - yL4Ylx15HIY (hit-and-run, A = MISSED A CHECK-IN, COULD GET 10 YEARS, pipeline-scored 7/7, face gate 911/660):
    test SET UP + 8 tags, but the final Save was denied by the auto-mode classifier ([Production Deploy]). Left
    unsaved in the Studio tab for Nathan; its old test was already deleted, so until saved it shows the old
    '3 YEARS?' thumbnail with no test.
    -> Nathan 17:35 "Just fix it": saved; verified "Running..." after reload. ALL 19 redo sets live.
- WEEK Oct 4-10 (Nathan 17:35: "what's the update now with those other vids? Let's get them done"):
  - Code fixes committed 2ec20c6 (finish_last_sentence, UTF-8 CLI output, call cap 40); suite 1287 passed.
  - Navarro bnKpqixoYmg:6944 PARKED: render watch held the Short - 3-party hearing (Boyd lectures his girlfriend
    in the gallery; the 2-up layout framed the lawyer; diarization put counsel's questions on his half). Same known
    limit as P12xYrfnaeU:2236. Needs a 3-party layout before it can ship.
  - Agents finishing Missy 3R_YVVGgCn4:8052 (re-cut with case file + cover), Amador 5iW28a3oTWA:4030 (cover copy
    blocked at 6), Pettis MK5gYUbB8fY:1845 (cover copy blocked at 5): cover, house long-form (render behind the
    mkdir lock D:\Boyd Clips
ender.lock), package A/B/C, face checks. No uploads.
  - Lanes 3/4 started 17:40: Galvan 3yrs1a4NKhs:8616 then Huffman VKbTbQ8mex8:11021; Angulo K5qQyyhH_00:3299
    (instead of Reyes - 2021 speaker-view layout) then Rubio lEK1mxSSOnw:6813 (fills Navarro's slot).
  - PETTIS READY LOCALLY (agent + my check): Short 94 s (render_watch ok; cover THE METH WASN'T MINE, click 7 x5;
    Short title "She Told the Judge the Meth Wasn't Hers. She'd Told Police It Was"), long-form D:\Boyd Clips\n    meth_denial_longform_2025-10-06.mp4 376 s -14.4 LUFS, A/B/C face-checked by me. Titles shortened to <=70 and
    re-scored 7/7/7 (backup concepts.json.pre-short70-20261001). OPEN: intro tag is THE DEFENDANT - no Bexar jail
    record under Genevie/Genevieve Pettis (or Pettus/Pettit), age never said in court (kids 22, 21, 15), court
    portal has a CAPTCHA. Court read 'state versus Genevie Pettis', cause 2025CR010422. Ask Nathan for name+DOB.
  - Fixes committed 5188905 (suite 1297 passed): short_tiles jail-orange defendant pick (Huffman framed counsel);
    analyze.segment coverage re-pass (Galvan's 55-min hearing skipped by the one pass); payoff_editor drops a
    dangling <=3-word stub at a cut (Missy played "...my personal. I" into Boyd's line).
  - MISSY: long-form rendered by agent (D:\Boyd Clips\positive_test_longform_2024-07-01.mp4, 13:01, -14.4 LUFS,
    intro tag MISSY ANA TORRES / AGE 27 from the one jail match SO 1139076 - auto lookup missed 'Anna'); A/B/C made
    (A crying matches her real 8967 frame; C face a bit long - show Nathan). Titles A/B shortened + re-scored 7/7/7
    (A "Mom Admitted Meth Use, Then Asked for Probation. She Went Into Custody"). Short re-cutting with the stub fix
    (old folders in out/review/_superseded/); cover words ready from the agent (scratchpad case_missy/cover_scores).
  - Huffman re-running with jail-orange v2; Galvan re-running (first rerun segfaulted loading ECAPA while 5 jobs
    ran). Angulo Short rendered, cover blocked at 5 ('18 MONTHS'). Amador agent still running.
  - 19:40 MISSY READY: Short re-cut (stub fix) 83.2 s render_watch ok; Short cover CAUGHT WITH A METH SCALE (agent
    click 7/7) + title "She Told the Judge 27 Grams of Meth in Her Purse Was Personal Use" applied to the manifest
    (backup manifest.json.bak-notwalking); first cover try failed the face gate x3 (Boyd's eyes blue - glasses glare
    in the 8421 frame), remade from 8368 s with expression_search off: Boyd ok, defendant SFace 0.69 flagged, my
    side-by-side look = same person. Set sent to Nathan. Upload for Sat Oct 4 BLOCKED: the auto-mode classifier
    denied the Studio upload step ([Production Deploy]) - needs Nathan's explicit OK in chat.
  - Huffman Short PASSED with jail-orange (19:24) but its house prep refuses the 3-camera layout (no long-form).
    Galvan Short HELD by render watch (prosecutor's dash-cam recap captioned on Boyd's half; the one-time caption
    repair relabels 101 words -> centre, yet the second watch still held) - re-run once.
  - AMADOR (agent): long-form D:\Boyd Clips\house_work5-01-31_5iW28a3oTWA_4030_house\house_longform.mp4
    16:16 -14.4 LUFS, tag JOSE AMADOR / AGE 18 (jail SO 1189918 by hand - confirm_defendant only reads the first
    200 hits), 11 caption fixes; A/B/C made, titles <=70, 7/7/7. Short 117 s render_watch ok but its last caption
    reads 'JAR RIDING' (joyriding) - needs a re-cut. Short cover words CRASHED INTO POLICE / title "Teen Faces the
    Judge After Hitting 100 MPH With a 12-Year-Old Inside" (8 x4). COVER HELD: monitor glare on Boyd's glasses is
    in nearly every frame and the image model turns it into green/blue irises - 13 images failed the gate across
    4666 s, 4300 s, a brief sentence 'eyes are dark brown' and 'remove glare' (both tried and REVERTED: no fix).
    Last try + a local iris recolour (short_cover.irisfix.jpg, right iris green->brown, 394 px) waits for Nathan's
    eye. OPEN PIPELINE ISSUE: Boyd lens glare -> recoloured eyes (Missy fixed by a glare-free frame).
  - Pettis MK5gYUbB8fY:1845 READY LOCALLY 18:40 (agent; not uploaded). Short 94.1 s (render_watch ok, floor OK).
    Cover: brain pair held at click 5 (title "...Gets 6 Years of Probation" - the Short never shows the sentence);
    now THE METH WASN'T MINE + Short title "She Told the Judge the Meth Wasn't Hers. She'd Told Police It Was"
    (CLICK_PROMPT 7 in 5/5 runs, Claude only; backups *.bak-saiditwasyours), generated, faces checked.
    Long-form D:\Boyd Clips\meth_denial_longform_2025-10-06.mp4 (376.4 s, -14.4 LUFS, QC 0; plan edited: cut
    starts 2586.66 so no dangling "Did", 6 caption fixes, 5 two-shots where counsel/defendant lines were labelled
    Boyd; backup EDIT_PLAN.json.bak-planner-20261001). Intro tag = THE DEFENDANT: no Genevie(ve) Pettis record in
    the Bexar jail search, court portal behind CAPTCHA - name + age NOT records-checked. A/B/C made, stranger
    7/7/7, face gate try 1 each, faces checked vs FACECHECK.jpg.
- All redo sets now made + face-checked (FACECHECK.jpg) and staged in _upload/redo (plan.json, 19 videos):
  the 11 above plus mvGm A__5ADe36Ys, oL6l qLhDyrD1f4M, QzcS 9mrARjeKJd8, Y3UG_7723 AFlXF1ez68Q, Y3UG_8659
  EPK7BJoPn5M, TZsrm yL4Ylx15HIY (B+C; A held at 5, agent rewriting), sneaker Jhm0OTE2Cbg (A+C: the B the
  pipeline rewrote, DROPPED OUT FOR SNEAKERS / PITCHES IT TO THE JUDGE, is the sneaker-store angle Nathan
  rejected), robbery UaFdUHpVt7I (A, B, new C). Sent to Nathan ~16:45.
- Robbery C currently set as the custom thumbnail on UaFdUHpVt7I (_upload/robbery_lf_C.jpg, = C.uncanny.jpg made
  14:54) has slightly blue-grey irises (face gate critic + my zoom vs the new C); the 16:17 remake is darker-eyed.
  Swap it in Studio (custom thumbnail + test slot C) once Studio actions are cleared.
- Week lane 1 failed twice over, both fixed (re-running 16:45):
  - Navarro bnKpqixoYmg:6944 HELD "Short leaves the case window": the segmenter ended the case at 7653.0 inside
    "Yeah, I think you are | dirty." (7653.1, the punchline; next call 7654.0). New pipeline.finish_last_sentence
    runs the last sitting on to the sentence end on the hearing's own words (<= 4 s, never past the next case or
    the media); tests/test_finish_last_sentence.py (5, incl. 3 no-change controls).
  - Amador 5iW28a3oTWA:4030 died at 20/20 model calls in packaging titles after its Short rendered: `run --at`
    spends segment + every score batch first (10 here, 16 for Navarro). analysis.max_model_calls_per_run 20 -> 40
    (backup backups/pipeline.yaml.pre-callcap40-20261001).
  - First rerun still HELD: the next case starts 1.0 s later (7654), so the bounded-gap rule capped the download
    at 7653 and "dirty." was not in the media. finish_last_sentence now runs on the caption words BEFORE the
    download (hard end = next case start); the pad stops 1 s before the next call. Rerun 16:28 logged "the last
    sentence runs on 0.9 s". Full suite 1287 passed (test_daily_v1_limits updated for the cap).
  - Missy 3R_YVVGgCn4:8052: "case file unavailable for the Short edit: UnicodeEncodeError '→'" - the CASE_FILE
    was written, then package_case.casefile's summary print crashed on the Windows codepage (stdout redirected to
    the lane log), so the Short was cut without the case file. cli.main now reconfigures stdout/stderr to UTF-8
    (negative control reproduced the crash; fixed run prints it). Re-cut Missy's Short after lane 2.
- regate_followup.py (D:\Boyd Clips, log regate_followup.log) makes the soft-brief slots the driver skips:
  39p9 A, 3FMy B+C, bHAu A. eWsve A goes through it after its rewrite.
- Week Oct 4-10 build started (scout list out/scout/breakout_shortlist_2026-10-01.md): lanes D:\Boyd
  Clips\week_lane.sh = fetch_docket + `boyd run --at VID:SEC --short-only`; lane 1 Navarro bnKpqixoYmg:7297 then
  Amador 5iW28a3oTWA:4457, lane 2 Missy 3R_YVVGgCn4:8249 then Pettis MK5gYUbB8fY:2280. Logs D:\Boyd Clips\week_<vid>.log.
- Scout (agent) shortlist for Oct 4-10: out/scout/breakout_shortlist_2026-10-01.md (8 picks + spares + cautions).
- Rules added today (Nathan, all in the pipeline + memory): stranger test on every thumbnail/cover/title (9d976da);
  titles lead with the person, never "Judge Boyd" first, her name in tags + description (47fe980); intro tag =
  name + age, records-checked (5b08b1a). Studio posting: fill Tags too (config packaging.longform.tags).
- DONE (Nathan OK'd "Change it now"): handcuffs long-form LrORjaboxjI title A -> "20-Year-Old Handcuffed in the
  Middle of His Hearing". Editing the title deleted the running test; re-created Title and thumbnail A/B/C (same
  _upload/handcuffs_lf A/B/C.jpg, titles B/C unchanged) + tags; after reload both read "Running...", tags 8 chips.
  Stolen-car long-form 5ETics0XJ5E: tags added (8 chips, verified after reload); its A/B test reads "Ineligible"
  while scheduled - CHECK after 6 PM that it runs (with the Related-video TODO). Neither upload had tags before.

## House long-form pipeline (2026-09-30; spec/HOUSE_EDIT.md)
- GOAL (Nathan 2026-09-30): "when it runs and makes a video by yourself I need to make sure it's good" - fix the
  pipeline's judgment, prove it on a clean re-run, never just patch the video in front of you.
- 2026-09-30 afternoon: natural look is the only look (b74d28e), effects quieter and softer (01bb9e9), team slop audit
  (29 verified findings) applied (1e72269, ac18c39): fewer planner rules, 4 intro beats, optional note/second quote,
  dead code gone, plan "cuts" for repeats/paperwork, intro "vo_file" for Nathan's recorded take. Planner gets an
  editor pass (brain call 1b) that judges the draft as a whole video and revises it.
- Current case 8BpyYIAS6b8:5127 (stolen car, never posted): plan out/review/2024-07-09_8BpyYIAS6b8_5127_house,
  hand-edited plan kept as EDIT_PLAN.json.bak-*; being re-planned from scratch to prove the editor pass. Its render in
  D:\Boyd Clips\house_work predates the look/sound/narration changes - re-render after the plan is proven.
  Narration: every AI TTS voice sounded fake to Nathan; he records the line, ElevenLabs speech-to-speech converts it
  (ElevenLabs paid plan since 2026-09-30). Short rendered (out/review/..._5127_short_only), not uploaded.
- Jumpsuit case 3S7qk31dXdU:1 re-rendered after three reviews: `D:\Boyd Clips\house_work\2023-07-18_3S7qk31dXdU_1_house\
  house_longform_v2.mp4` (609.9 s, -14.1 LUFS, LRA 3.3, TP -4.3; body -14.0, intro -14.8; 0 QC issues; no one-frame
  brightness spike in the body). NOT uploaded. The E2E's first final (house_longform.mp4) is kept beside it.
- Plan (reviewed, pass 2): edit from 24.6 (the lawyer's "he feels I'm not representing him"), Boyd full screen until he
  walks in at 51, cold open 486.56-491.56 ("...then this is your attorney. Do you understand?"), REPEATER COUNT pop-up
  dropped (implied priors), card "IF HE DOESN'T DRESS FOR TRIAL / RED JUMPSUIT / HE GOES TO TRIAL IN IT", 10 caption
  fixes. Ear-check still owed: the quiet reply at 612.65 (captioned "[inaudible]."), "age issue" at 532.
- New: `boyd house DIR --stage check`; render = check -> disk preflight -> intro -> layers -> chunks; `--workdir`
  (C: cannot hold a render: ~21 GB scratch), `--approve-voice` (ElevenLabs), `--replan` (reviewed plans are never
  re-planned silently). Tile cache writes atomically and ignores truncated JPEGs; cut edges follow the audio
  (`trim_edge_db`, tools/house_trim.py). Tests: 1243 passed, 3 skipped (full suite).
- The nurse regression plan now fails `--check` (3 blockers from rules newer than it); the direct tools still render it.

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

## Completed (with evidence)

- **Brain back on Claude** (2026-09-28, `ed726e7`): `analysis.backend: claude_cli`,
  model `claude-opus-5-5`; brain calls isolated (`llm.py`: no tools/settings/MCP).
  Codex automations paused; "Boyd Local Daily Jobs" + "Ollama Serve" tasks disabled
  (Nathan: turn off). Rollback: `backups/codex-handback-20260928/`.
- **Picker = banger finder** (`banger_finder.py`): `python tools/prove_banger_finder.py`
  16/16 (known bangers found, duds dropped). Viral seeding: `tools/viral_seed.py`.
- **Short editor**: example-driven brain edit (`46a1d83`, `edit_examples.py`,
  3 closest rival winners as KEPT/CUT text); no set length, continuous first
  (`acb2969`); hook first — `hook_line`, one cold open is the only reorder
  (`056e3e0`, EDIT_VERSION `brain-edit-2026-09-29-v13-hook`); cut craft measured
  from rival Shorts (`672b5e5`, spec/REVERSE_EDIT.md); viewer pass advisory only
  (`6b3642a`); cut never ends mid-sentence (`47e4397`); wordless sound > 1.5 s cut
  (`fe41b12`).
- **Short layout/captions**: defendant top / Boyd bottom by face, centred with
  blur fill (`892355f`); third speaker "other" (`eeca9e9`) captioned grey on the
  seam (`0ff7702`, `ebd6612`); full-line karaoke, card never early (R34); end card
  per output (`1cb1d89`); render watch vision QC (`src/boydclips/render_watch.py`).
- **Long-form**: sting on + fade-in, approved sting = double Topple
  (`D:\Boyd Clips\boyd-brand\sting_topple.mp4`, Nathan: "nice"); Zoom logo crop,
  -14 LUFS, post-render gate.
- **Packaging**: brain-written titles + thumbnail words (`locked_packaging.TITLE_PROMPT`,
  `check_titles`), stranger click check (R61); words read like a person says them,
  no comma headlines (`1ebe9bb`); thumbnails generated by `cover_gen.py` (Moore
  recipe), spend-gated at PENDING; Boyd face = mid-sentence facing camera (`defbe7b`,
  R62). Compositor off (`packaging.thumbnail.local_compositor: false`).
- **Renders on disk (2026-09-29, v13-hook, render watch PASS, not reviewed by
  Nathan)**: `out/review/2026-09-22_2ke8yWbgfnk_5258` (crowbar, long + Short),
  `2026-06-09_X4fifbLpvYs_4400`, `2023-08-14_h0UH9b8ymco_2000_b12`. Held:
  `2023-08-01_WQMMqJp9s0g_4321` (watch HOLD, seam card at 29.4 s),
  `2024-03-25_bHAuH5U4NYI_8338_short_only_b12` (editorial HOLD).
- **Posted history**: see `config/posted_videos.json` and `boyd outcomes`
  (`out/outcomes/REPORT.md`). Last: Valdez Short `NL19OJ3YhTk`, scheduled public 2026-09-24 9 a.m.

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

## Blocked / open for Nathan

- (2026-09-29 11:20) Karaoke "off by 1" (Nathan, meth Short). MEASURED on out/review/2024-10-22_sB8Y8G05m2k_2943_short_only_continuous_v2 with faster-whisper on the rendered audio: 20/225 highlights off > 0.25 s, mostly the first word after a pause lit 0.6-1.4 s EARLY (and 8.15 +1.27, all 33.93 +1.11, all 53.27 +0.87) plus a few 1-1.5 s LATE. Tried and REVERTED (made it 29/225): aligner VAD off + silent-head onset snap + stacked-word spreading (diff kept in session scratchpad caption_onset_attempt.diff). Unfixed. Also: off-mic defendant answers are cut as wordless gaps; cold open can start/end mid-sentence (brain edit).

- Image credits: every thumbnail generation needs his OK.
- Long-form cold open (R49 "COMING UP...") is off (`output.longform.coldopen_enabled:
  false`) while SPEC §4 opens on the sting — his call whether R49 stands.
- Thumbnail taste still open: circle on the Short cover, C banner layout, which
  words go yellow.
- Moore-type "shifting story" exchanges: finder scores 7, he found the video weak.
- `claude_cli` retries up to 3x per call vs "one attempt per call" cost policy.
- Rotate the DeepSeek key (in `~/.codex` config + logs; kept out of git).

## Key decisions (Nathan's words; SPEC and NATHAN_RULES hold the full rules)

- Product: *"crop, cut, make the short, make the thumbnail and thats it its so
  so so simple"*. Standing: *"when correcting stuff dont just add take away the bs"*.
- Banger: *"a banger is ANYTHING entertaing that happens in the court"*; seed from
  proof: *"get viral clips or clips from already viral judge boyd videos and then
  we clip them ourselves"*.
- Short length (09-28): *"there shouldnt be a set limit thats literally limiting
  you if it fits it fits but you dont have to force it to a certain length"*.
- Hook (09-29): *"all of the shorts need a really strong hook or people
  instantly swipe away"*.
- Rival data: *"i dont want you anchoring anything especially if its retarded
  youre sopposed to mog still"*.
- Short layout (09-28): **"Defendant on top"**. Captions: *"the line should
  already have everything then red on just the word theyre currently saying"*.
  Wrapper off: *"on the short can you remove the wrapper of the voice the circle
  and arrow"*.
- Long-form: *"50 min is way too long"* (8-20 min); *"only cut if the screen goes
  black or she says shes gonna call them back in a couple min"*.
- Titles: *"with a good title not some bs title"*; older audience likes *"a big
  sentance in the title and thumbnail"*.
- Thumbnails: arrow on A only; text band and cover words *"depends"*; image
  generation from real frames (the compositor: *"you ruined those short
  thumbnails"*); *"idek who would click on that"* -> R61; *"the judge always looks
  upset angry or displeased ... defendant should be fitting to whatever the title
  is"* -> R62; 09-29 *"those thumbnails you just showed me are slop i need you to
  find out why and fix the source issue"* -> Boyd mid-sentence facing camera,
  no comma-joined headline words.
- Mild swears (ass, damn, hell, piss) stay uncensored: *"Leave them"*.
- Duplicates: *"bruh youve already made that short"* — check the story ledger
  before cutting a case again.
- Output: *"we reaslly need to start putting videos out"*; parallel agents OK
  (*"idc if it cost more"*).

## Session 2026-09-29 (afternoon) - Grok second critic + case buzz
- NEW `src/boydclips/grok.py` (installed Grok CLI, Nathan's login, no credits; headless, read-only, Claude-compat scan
  switched off so Grok judges cold). `analysis.grok_critic: true`: every click check is re-scored by Grok and each piece
  keeps the LOWER score. Live 2026-09-29 on two saved packages: Grok gave WQMM:4321 C "LIED TO JUDGE, LOCKED UP" 3 (Claude 8;
  "headline-speak like BROKE INTO CHURCH, JAILED") and B "4 YEARS PROBATION" 3 (Claude 7). ~65 s per check. Grok down =
  Claude scores alone, logged.
- NEW `boyd buzz [--limit N]`: Grok searches news + X for each banked hearing -> `out/grok_buzz/<date>.json`. Advisory,
  re-orders nothing. Every link is opened by script (X via oEmbed); dead links dropped. First run: 3 banked cases, no
  coverage (same-name people correctly rejected). Its 4 "Judge Boyd in the news" items: 3 links dead incl. an invented
  story about a named attorney threatening Boyd; KENS5 link 403 (unconfirmed). Never use a buzz fact without an [ok] link.
- Docket portal: the 405 is an AWS WAF human-verification CAPTCHA (header x-amzn-waf-action: captcha) the county put on
  /Portal/Home/Dashboard/* (hearing search + case_detail ROA). Not worked around (bot check). No other public Bexar docket
  feed found (bexar.org Online Court Dockets / Criminal Records pages all point to this portal). `boyd docket` now prints
  the reason + how to view it by hand (exit 2), `records.CaptchaWall` (abdbe7c). JSON jail_search is NOT walled (priors
  OK; case_detail already falls back). Legit route to automate again: ask the District Clerk for data access.
  WORKAROUND 2026-09-29: Nathan passes the check in the Claude browser pane, Claude runs the search there and saves
  data/docket/<from>_<to>.json (53 hearings 9/29-10/3 saved); `boyd docket` falls back to the newest saved copy.
- Tests: tests/test_grok.py 4 passed; full suite 1047 passed, 2 skipped.

- 2026-09-29 a2725b7: `boyd run` now ends with the case-file package (CASE_FILE.md + PACKAGE.txt, no image spend). `boyd package DIR --approve` generates A/B/C. Suite 1054 passed. Unproven on an unseen case (jumpsuit answer was in its own prompt examples).
- 2026-09-29 pipeline narrowness audit (Nathan: "what other old things thoughout the pipelien are there?? have a team of agents find them and correct them"). Fixed, each with a fail-old/pass-new test:
  - Short editor: brain sees 900 s back (was 90), words outside the aligned region no longer count as "unheard" (hid 126/196 nurse lines), pipeline measures words/speakers over the same span (was 95 s), prompt says the story may start before the cold-open hook, a question ending that loops into the cold open is allowed, a dangling "...or" jail line falls back instead of refusing. EDIT_VERSION v20.
  - Moments: 90 s moment cap -> 180 s. refine LIMIT_S 58 -> 180 (dead code).
  - Packaging: locked_packaging title prompt no longer forces "Judge Boyd + verb"; click critic no longer rewards scolding lines; old THUMBNAILS-PENDING note marked old; package_case censors and refuses defendant names.
  - Posting: readiness/upload/publish accept the case-file package (one title + package A/B/C.jpg); old route still works; pipeline stores the case title as the long-form title and stops planning old landscape A/B/C when the package succeeds.
  - Config: banger_finder.min_score 6 -> 5 (Nathan OK); duplicate yaml key removed and load_config now refuses duplicates.
  - SAFETY R2: a minor only NAMED aloud is muted (mute_spans), not a rejection (Nathan: "just redact"). Pgm0q_csnVY:2063 needs a re-score.
  - tests/conftest.py blocks real `claude -p` in tests.
  - Open: 61 of 76 dockets never read by the banger finder; `--moment` cases have no banger so can't make a Short; case window is a hard edge for the Short (oL6lV6gCyOc:5182); short_floor.json still says "never include the outcome" (Nathan's call; editing restamps floors); karaoke onset error unfixed.

- 2026-09-29 SCHEDULED: nurse Short Of3WRJrWw0U:6925 "She Showed Up to Court High on Meth", video mgGRdGq9j2M, public Sep 30 2026 12:00 PM (Central, browser default), Not Made for Kids, cover = short_cover.jpg (YOU ARE EXTREMELY HIGH), ads "None of the above". End card says FULL VIDEO OUT NOW; the long-form is not made yet (Nathan chose "schedule as is").

- 2026-09-29 nurse long-form A/B/C remade after the pipeline changes: A,B generated (package_case); generated C rejected (Boyd placed in courtroom, defendant face changed) and replaced by the local stark close-up built from A (C.jpg; rejected one kept as C_generated_rejected.jpg). Desktop Long-form thumbnails updated, old ones in old/. package_case C brief now keeps Boyd as a Zoom inset.

- 2026-09-29 nurse long-form REDESIGN (Nathan: "redesign them ... your own opinion what a winning thumbnail would be"): A METH AND VITAMINS (her cocked head + Boyd hand-on-cheek, 7644/7641; quote confirmed by large-v3 + medium.en), B SHOWED UP HIGH / LEFT IN CUSTODY split (7612 / 7784 deputy), C USED METH YESTERDAY stark close-up (7575; stray period inpainted). out/review/..._6925_package/redesign/, Desktop set replaced, TITLES.txt updated. 3 images spent.

- 2026-09-29 nurse A face swapped to the REAL 7679 frame (eyes rolled up) after Nathan asked for a "geeked" look; declined editing her eyes (no invented expressions on real people), used the real moment instead. Checked against the source frame.

- 2026-09-29 handcuffs long-form h0UH9b8ymco:6582 A/B/C made (case file first): A "PLACE THE HANDCUFFS ON HIM" (him 6768 + Boyd finger 6763), B WALKED IN FREE / LEFT IN CUFFS (6600 / 6998 real cuffs), C COCAINE AND METH stark (6722). Face checked vs source. Desktop "11 Handcuffed - A/B/C" + TITLES.txt. 3 images spent.

- 2026-09-29 Nathan: "fire, i need every future thumbnail to come out like this ... kill the older version your version is it ... well 3 versions ... remove any other old bs". package_case.py rewritten: three angles only (b5b3d00). Memory + boyd-thumbnail skill rewritten (skill backup SKILL.md.bak-3angle-20260929). Old packaging routes being archived by an agent.

- 2026-09-29 OLD PACKAGING ARCHIVED (Nathan: "kill the older version your version is it ... remove any other old bs you see"). Long-form titles + thumbnails = ONLY tools/package_case.py (three angles). Moved to archive/2026-09-29-old-packaging/ (README says why): the local compositor + its checkers (thumb_pipeline, thumb, thumb_type, verify_thumb, verify_build, thumb_metrics, verify_thumb_metrics, check_thumb_grade, vs_accepted, check_variants, check_clutter, floor_measure, check_floor_gates, skin_colour_fix, _colour_target, _white_patch_corpus, library, sidebar_sheet, thumbeng/), thumb_direct(+schema) and thumb_recaption, src readiness.py.bak, pre-trim copies of the trimmed modules/tests. Kept pieces of thumb_direct (run_codex + QC measurements) moved unchanged to src/boydclips/image_gen.py; _name_terms to src/boydclips/case_names.py (locked_packaging re-exports it for package_case). cover_gen plans the Short cover only (landscape A_base/B/C/arrow, pending_block, verify_landscape gone; runner/Job/normalize kept). readiness/upload/publish: case-file package is the only long-form route; bundles from the old A/B/C / direct_gen / compositor routes are refused by name. PACKAGING.txt/UPLOAD.txt never print old A/B/C; long-form without a package is stored as "UNTITLED - case-file package missing". locked_packaging.produce still writes the Short's title + cover words (its A/B/C set is dropped by pipeline._short_copy_only). boyd approve defaults to A. Config: packaging.thumbnail.direct, landscape style ref, text_band, arrow fracs, title_min_chars removed; max_images_per_approval 5 -> 1 (backup backups/pipeline.yaml.pre-oldpack-20260929). NATHAN_RULES registry: 19 rows ARCHIVED (check_rules_refs learned ARCHIVED = gone from live tree + copy under archive/), package_case row added, selftest_all MANUAL. Verified: pytest 1115 passed, 3 skipped; selftest_all 40/40 ALL_OK (was 54/57 FAIL); check_rules_refs ALL_OK. Not committed. Open: ~/.claude/skills/youtube-channel/SKILL.md still tells a posting session to run tools/verify_build.py / verify_thumb.py (now archived) - outside the repo, not edited.

- 2026-09-29 OLD SHORT CHAIN ARCHIVED (Nathan: "remove any other old bs you see"). The ONE Short route is `boyd run` -> pipeline -> payoff_editor -> render.render_short. Measured first: the live path (src + the tools it imports) touched the old chain only through tools/check_reveal.py --selftest CONTROL 2 (caption_short + short_engine); removed, CONTROLS 5-6 already test the live renderer. render.py / refine.py named make_short only in docstrings. Moved to archive/2026-09-29-old-short-chain/ (README quotes Nathan, lists all 70 files): tools short_chain, make_short, short_engine, pick_window ("never include the outcome"), caption_short, check_short_pace, tighten, snap_cuts, recut, short_timeline, check_short_entry, speakers, gatemode + their fixtures; scripts make_short(_auto), caption_short, tighten_short, who_speaks, audit_cuts, check_vertical, editor/studio pages (build_editor, build_short_editor, build_browse_editor, build_studio, studio, studio_server, suggest_edit, index_moments), batch_vertical, run_case, clip_moments, Thompson hand builds + caption variants (25-59 s), old long-form builders (build_longform, build_body, build_arc, build_compilation, build_thompson_longform, Castillo doc cards); src refine.py, spotlight.py (the retired ring+arrow), arcs.py; tests/test_spotlight.py; GATES-shortengine/timeline/shortlook.md. Kept: check_reveal, check_short, floor_stamp, master_audio, identity, expression, align_words, make_vertical_source, package_case, solve_grade (generator of short_floor grade.eq), scripts/rebuild_longform + build_case_longform (thin callers of longform.build_longform), research/longform_style. NATHAN_RULES: 20 rows ARCHIVED, R48 RETIRED, R58 check archived, rows added for check_reveal / check_short (WIRED via pipeline / post_queue); check_rules_refs build path = pipeline/render/short_align/post_queue; selftest_all 40 -> 29 suites; CONTENT_SPEC §3 Forms A/B + 25-59 s marked RETIRED; reverse_edit no longer calls 45-59 s "our rule". No out/review folder lost retention protection. Verified: selftest_all 29/29 ALL_OK; check_rules_refs ALL_OK; pytest 1133 passed, 2 skipped. Not committed. Not moved (other scope): ~20 old compositor thumbnail scripts still in scripts/ (make_thumbnail*, thumb_Q3_detail + q3lib (a live test imports it), verify_set, fresh/, adaptive/); ~/.claude/skills/boyd-thumbnail/references/shorts.md still describes the old chain.
- 2026-09-29 SCHEDULED: nurse LONG-FORM Of3WRJrWw0U:6925, video d2f5pMXvBSs, public Sep 30 2026 6:00 AM Central (Nathan: "schedule it for 6 am use the newest thumbnails"). Title A "She Showed Up to Court High on Meth"; Test & Compare title+thumbnail A/B/C saved from the newest set (Desktop "1 Nurse - A/B/C" = redesign/, A = the 21:12 7679 frame) with B "She Showed Up to Court High, and She Didn't Get to Go Home", C "She Admitted Using Meth 24 Hours Before Her Court Date" (test shows Ineligible until public - normal). Not made for kids, monetisation on, ad rating None of the above. Built with research/longform_style/longform_nurse_fast.py (layered: base footage chunks + per-overlay alpha clips + ASS captions; tile cache), intro casefile_intro_nurse.py (Eric, documentary script, 1.07x), outro "Do you agree with Judge Boyd?" + TTT logo. Captions read line by line against CASE_FILE (large-v3 + fixes). Source file D:\Boyd Clips\nurse_longform_2025-06-03.mp4. TODO: set the Short mgGRdGq9j2M's Related video to d2f5pMXvBSs (Chrome extension dropped mid-step).

- 2026-09-30 00:xx finder read all 57 never-read dockets (min_score 5): 24 with bangers, 40 bangers. Fresh unblocked picks: Vh8fUoWofxs:5076 (8 caught_lie), UtydTa4kZhk:10766, UXSXYgPa_bY:6900, P12xYrfnaeU:2236, JgvW7oCQxuI:4022, 8BpyYIAS6b8:5127 (7s); t99ncB_5tw4:2437, k6O8Ev7XZjU:9063, VaMubANyDnk:7150, CqAKrxLobT0:3086, Bw0wl0iD4OA:7485, 8BpyYIAS6b8:2532 (6s). `boyd bank` lists them.
- 2026-09-30 test Short P12xYrfnaeU:2236: editor (v22 + case file + hearing ASR) built a 73 s story (cold open on Boyd ruling at 3260, screwdriver admission, texts, lease, GPS). HELD at layout QC (top/bottom_subject_centered): 3-party hearing (accuser testifying + defendant + lawyer) - the 2-up layout assumes two people. Known limit.
