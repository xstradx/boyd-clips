# STATE — Boyd Clips (current truth, 2026-09-29)

One page. Add dated lines under the right heading as work happens; move
anything older than a week or superseded to `docs/archive/`. The full running
log to 2026-09-29 (and the 2026-08/09 handoffs) is kept verbatim in
`docs/archive/STATE-history-2026-09-29.md` — history, not instructions.

Nothing is uploaded or published without Nathan's OK in that turn.
Launcher: `python -m boydclips.cli ...` (pythoncore-3.14; the PATH `boyd` lacks
cuBLAS, `.venv` lacks PIL). Commit named paths only — another session keeps
bodycam files and uncommitted CLAUDE.md / pipeline.yaml edits in this repo.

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
