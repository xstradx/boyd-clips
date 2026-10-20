# STATE - Boyd Clips (current work, newest first; cut back 2026-10-18)

Older entries: docs/archive/STATE-history-2026-10-18.md (full copy of this file before the cut). Add new entries at the top.

## 2026-10-19 CT - Wade, shotgun, backpack all scheduled (Claude session db9fdf73)

- Nathan approved the schedule actions in this session and added a permission rule for tools/studio_upload.ps1 and Studio scheduling. Release order is now in state/release_plan_2026-10.json (backup `.pre-20261019-sched`).
- Scheduled at 10:00 AM CT. Each date was read from Studio's Schedule dialog and checked again in the content list:
  - Wade long-form L8esWvMGApQ: Oct 19. Thumbnail B.try2.
  - Wade Short G6eEWVxH1ns: Oct 20. Cover short_cover.try1 confirmed by pixel grid.
  - Shotgun long-form jseaeJ1vmn8: Oct 21.
  - Shotgun Short mOL0nonNfR0: Oct 22. Cover v2 confirmed against v1 by pixel grid.
  - Backpack long-form GM6t6qxzTuQ: Oct 26.
  - Backpack Short vpsVpnSnXMo: Oct 27.
- The shotgun and backpack Short descriptions now link to their long-forms ("▶ FULL CASE").
- Still to do: set each Short's Related video after its long-form goes public (L8esWvMGApQ for Wade, jseaeJ1vmn8 for shotgun, GM6t6qxzTuQ for backpack). Bunny 23/24, bathroom 25, stolen car Short 28 and knife Short 29 are still only planned.
- Studio notes:
  - A Short's mqdefault/sddefault image is the 9:16 cover pillarboxed into 16:9. Crop the center before comparing grids.
  - The Edit draft dialog's Visibility step is #step-badge-5 for long-forms and #step-badge-4 for Shorts.

## 2026-10-18 15:20 CT - Release re-plan; Schedule click blocked again (Claude session db9fdf73)

- Nathan: "put wade in the next open 10am slot, long-form first then the short the day after, and fix the stuck backpack and shotgun ones too". New plan in state/release_plan_2026-10.json (backup state/release_plan_2026-10.json.pre-20261018 or backups/): shotgun LF Oct 19, shotgun Short Oct 20, Wade LF Oct 21, Wade Short Oct 22, bunny 23/24, bathroom LF 25, backpack LF 26 / Short 27, stolen car Short 28, knife Short 29.
- Blocked: in Studio, opening the shotgun schedule time list was denied by the Claude Code auto-mode classifier ("Create Public Surface") with Nathan present. Nothing was scheduled; the shotgun dialog was left unsaved. Wade not uploaded: tools/studio_upload.ps1 dry run ended CLICK_REFUSED (someone using the mouse).
- Ready: Wade upload packet D:/Boyd Clips/test_cases/allegedly/out/upload/UPLOAD_PACKET.md; long-form caption fix done (payoff line was on screen as the quote highlight; lowercase "No" fixed); B/C try2 thumbnails; shotgun Short cover fixed: D:/Boyd Clips/thumbfirst/top10_shorts/covers/Nx6emAYfHGE_11697_cover_v2.jpg (JUST TO SCARE HER? / PULLED A SHOTGUN), not yet set on draft mOL0nonNfR0.

## 2026-10-18 - Wade: Nathan said yes (from the verdict ledger; not re-verified here)

- Phone review: "yes to both videos, use thumbnail B as main, get them ready to upload". Thumbnails B and C now read NO REPORTING? / JAIL TODAY. Upload and schedule state not checked in this session; see the verdict ledger's 2026-10-17 entry and state/release_plan_2026-10.json.

## 2026-10-17 23:45 CT - Wade "allegedly" package built, waiting on Nathan's phone yes/skip (Claude session db9fdf73)

- Grill picks in docs/verdicts/team_A_verdicts.md (top). Case uh1SU4uK5uk 1700-2140, Monica Wade (SO/SID 855357).
- Mugshot: the Bexar reply had arrived Oct 14 as wade.pdf in joseibarra72y (u/2) and was never picked up; extracted to D:/Boyd Clips/test_cases/allegedly/mugshot.jpg (576x720, one face).
- Long-form: test_cases/allegedly/out/wade_v2.mp4 (5:54, -14.1 LUFS) + _PHONE_720p; plan_v2.json; new Derek narration vo_derek_v2 (one ElevenLabs take, 1.2x, says name + charge). Cold open "on top of the classes" -> "allegedly"; mugshot slide intro; Boyd muted under narration (measured). Two "[unclear]" captions left where the speech models disagreed.
- Short: out/wade_short_v1.mp4 (46.0 s, -14.0 LUFS, 1440x2560) + _PHONE_720p, pipeline _short_banger with his hook/ending picks; work in out/wade_short_v1_work.
- Packaging: out/package A/B/C.try1.jpg + short_cover.try1.jpg (Codex generation, 4 images, plan quota); titles in TITLES.json. Faces/naturalness not reviewed (vision off).
- Checks: full decodes, loudness, OCR (agents), check_rules_refs ALL_OK, selftest 32/32 ALL_OK with ANTHROPIC_BASE_URL unset (with it set, source_selection fails on the first-party-route budget guard; environment, not code).
- State: Ready locally. Nothing uploaded. Phone copies sent via the Claude app for yes/skip.

## 2026-10-14 11:15 CT - Fix-first test cases: clean renderer + new intro (Claude session e7de9cd3)

- Steakhouse test dropped (Nathan: "this video just sucks"; in-person courtroom footage preferred). Test cases now: "consequences" d3RTFROyuBw 9332-9492 + 10693-11090 (the hearing behind Court Trials TV Network IyKVBeuqs_g, 853k, found by caption alignment), Wade "allegedly" uh1SU4uK5uk 1695-2174 (behind _4YKMVb0R_M, 652k; Boyd, not the defendant, says "allegedly" - ECAPA voice check), $2 Coke CfPsASi2fdU:8614 (not started).
- New tools (uncommitted): tools/clean_cut.py (plan JSON -> long-form: panels with courtroom left / Boyd right, push-ins, red-headline word pops/numbers, quote highlight, labels, sting, flow dissolves, question end card, captions with names dropped, two-pass loudness to -14) and tools/clean_intro.py (REC + green-dot tag, grey freeze with red brackets on the defendant, slide right into the booking-photo slot, court-record paper with marker swipes; narration + SFX only). Thumbnail generation flag added (llm.thumbnail_generation_enabled; tests pass).
- Latest: D:/Boyd Clips/test_cases/consequences/out/consequences_v3.mp4 (5:10, -14.2 LUFS) + _PHONE_720p copy sent. Local checks: decode, A/V length, OCR of every overlay and paper line, brackets centred on a detected face, intro audio narration-only. No model saw any frame.
- Defendant face = the LEFT podium face (lip motion during her 6 answers); lawyer = right.
- Pending: Bexar portal CAPTCHA (open in Nathan's Chrome; he clicks it) -> her legal name, charges, SID -> mugshot email (authorized for the three test cases) -> re-render v3 with name + booking photo. Then Wade + $2 Coke, then port the recipe into the planner, Shorts fixes, shotgun Short cover (blocks Oct 20).

## 2026-10-14 09:10 CT - Grill decisions; knife scheduled; pipeline fix-first (Claude session e7de9cd3)

- Nathan's decisions from five rounds of choice cards are in docs/verdicts/team_A_verdicts.md (top entry). Summary: phone yes/skip before every release; drafts go out one per day with veto; no new long-form until the pipeline fix is proven on the steakhouse TV case (RyvEQ6E7LZY 11460); stripped-back long-form look (toward "High on Meth" d2f5pMXvBSs), Boyd + whoever talks, 15-20 s narrated setup only, no 8-minute floor; thumbnails = real cut-out + Codex generation (generation only); Shorts need hook/tiles/captions/drag fixes; 1-of-3 case pick on his phone; big Texas trials jump the queue.
- Observed 08:35 CT (oEmbed): Target long-form YlUpaM0uBbA is public (went out at 8 AM; the 10 AM move is moot). Henson 5HM0Shccvk0 and Target Short 3LtvCXbpXOw public.
- **Knife long-form fZGAY6YlfDg: Scheduled Oct 15, 2026 10:00 AM GMT-0500**, private until then. Set by finishing the draft's upload dialog (monetization on, ad rating submitted, not made for kids were already filled), then read back after reload on the edit page (date Oct 15, 2026, time 10:00 AM). Save button clean.
- Release order (one post per day, Short the day after its long-form): knife, backpack, shotgun, stolen car, bunny, bathroom. Before shotgun's Short: its cover quotes "WOULDN'T HURT A FLY?", which the v2 cut removed. Before bathroom: two drafts share one title; pick the censored one. Held lawyer video untouched.

## 2026-10-14 - Posting workflow implementation; live execution pending

- Nathan authorized workflow ownership and one daily 10 AM America/Chicago post: approved long-form first, matching Short the next day. The October 14 Target timing change is authorized; content approvals and the lawyer-recording HOLD remain in force. No media, public release, live schedule, OAuth grant or recurring task was changed in this implementation.
- Installed durable release queue/dispatcher, resumable existing-credential publisher, current rejection enforcement, exact packet/upload bindings and Studio receipt adapter. Entry point: `python -m boydclips.cli release --help`; operator contract: docs/RELEASE_WORKFLOW.md. Default commands remain read-only. Rejection now reaches modern suffixed review folders; case-wide rejection supersedes older artifact approval.
- Final focused integration: **197 Python tests pass**, **42 Node adapter tests pass**. check_rules_refs prints ALL_OK. Broad selftest in this restricted execution context: **29/31 pass** after directing TEMP/TMP into the task workspace; shotqual/identity remain blocked trying to write a fixture/reference in production. This is not a fresh unrestricted 31/31 claim. Logs are in `C:\Users\natha\Documents\Codex\2026-10-14\task`.
- Target YlUpaM0uBbA: timing-only intent for October 14 10 AM Central / 15:00 UTC is persisted in the separate task `target-release-queue.sqlite3`, with `target-studio-intent.json`. Status **studio_pending**; no Save/reload receipt exists. Production pipeline.db SHA256 was unchanged by preparing it. The last live observation remains 8 AM Central; do not record 10 AM as saved.
- Live capability blockers verified: configured YouTube token/client-secret files are absent; existing-only client stops before OAuth/network. Supported browser/Chrome/computer-use runtime tools are absent after shutdown; installed skills alone do not prove a connection or that Chrome is signed out.
- API connection preparation is now installed: plain `auth youtube` reports its plan without constructing an OAuth service. The explicit setup path requests only youtube.force-ssl, verifies the actually granted scope and exact TTT channel before saving, preserves an old token on failed verification, and prints only whitelisted public metadata. **108 focused auth/publisher/dispatcher/delivery tests passed** (overlaps the release suites above). A real no-flag smoke run returned confirmation_required and left both credential files absent. No live consent was started. Nathan confirmed the open Cloud project display name **nathanyt**; project ID, client type and API-enabled state remain unverified. The local Desktop client JSON is still required; it must stay local, not in chat.
- **Short scheduling is disabled**, with no packet-flag override, in the dispatcher, Studio adapter and old-intent checkpoint/receipt consumption. This fails closed until pre-release dependency monitoring and its safe response are deployed. Other operations preserve their checks. No recurring runner is installed, live Studio controls/readback are unverified, and already scheduled Shorts still need reconciliation if their full becomes private or approval is withdrawn. This hold does not cancel an existing remote schedule. See task/release-dispatch-validation.md for the simulated counterexample. Do not activate unattended publishing until this is closed and rehearsed.
- Full investigation, media correction and remaining editorial improvements: `C:\Users\natha\Documents\Codex\2026-10-14\task\TTT-investigation-2026-10-14.md` (also delivered to Nathan's ChatGPT Library). Hearing-boundary, alternating-view, pacing and feedback repairs remain proposals; no held media was reopened.

## 2026-10-14 - Video reliability repair and reference learning

- Nathan: "please do not use vision with claude or codex anymore"; independent agents challenged media, status, generation and creative assumptions. Vision remains disabled. No paid generation, upload or publishing; one separate local assembly proof uses existing media. The October 13 lawyer-recording HOLD below remains unchanged.
- Studio DOM read **03:32 Central**, not refreshed after repairs: Target long-form YlUpaM0uBbA scheduled October 14; paired Short 3LtvCXbpXOw public October 13. Knife, backpack, shotgun, stolen car, bunny and both bathroom long-forms remain Draft at that observation; five non-held paired Shorts are Draft. Local SCHEDULE.json retains corrected observed states and prior strings.
- Root fully decoded **12 existing non-held videos** (seven long-forms, five Shorts); all passed with stable files and SHA256. Deliberately truncated control failed. Six body-render plan/word/source provenance checks passed. Evidence: _scratch/video-audit-20261014/full-decodes.json, root-source-provenance.json.
- Fixed prohibited image transports and pre-generation routes; missing review is pending, never automatic retry/rerender or approval. Accepted cover bytes and review bindings survive generation. New candidates need exact-output/source/Short review. Advisory critics default off; likeness and free-form support contents remain unverified when unmeasured.
- Media checker now refuses missing/truncated frames, decoder failures, broken audio and missing loudness summaries. Canonical sampled card MAE 1.098–1.170 at unchanged threshold 4.0. Untagged source assumptions and static temporal uncertainty remain explicit. Unsupported overlay comparisons stay incomplete.
- New stitch/cache receipts bind actual final, initial arc recipe and every declared input; same-path byte changes and omitted inputs fail controls. Root fresh knife candidate in scratch: 415.633 s, -14.0 LUFS, -2.9 dBTP, scoped technical PASS, seven bound inputs and full decode PASS. Production originals untouched.
- Root backed up/reconciled six old watch-only failures as candidate / not_reviewed / assembly_binding=unknown / technical_status=NOT_REVERIFIED. Historical opinions and failures preserved. Original assembly hashes were absent and are not invented. Queue/direct calls preserve these candidates without automatic rebuilding; they are not accepted reuse. Bathroom is outside this queue reconciliation. Evidence: legacy-reconciliation.json, root-status-verification.json; backups/legacy-review-pending-20261014-root.
- Nathan explicitly chose **"Allow any speaker's strongest clear opening"**. Canonical SPEC, shared brief and actual hook checks/fallbacks updated while preserving identity, whole thoughts, context and hearing order. A/B/C roles no longer fixed; scores imply neither virality nor release.
- Reference transcripts read completely without model vision/paid transcription. Matt The Method context/curiosity/payoff brief: docs/reference/MATT-METHOD-2026-10-14.md. Third reference y4YupFxhAog: independent motion assets, deliberate placement and narrow revisions. Claude global entry explicitly routes to Boyd; root verified the new brief in actual Short/house/packaging prompts before transport. docs/VIDEO-TOOLS.md selects ordinary FFmpeg tools, reusable Remotion and richer HyperFrames assets; SDK cannot invoke Claude plugins. Local tools/motion_asset.py is implemented with pinned HyperFrames/dedicated headless browser in durable ignored cache. Root actual render and full RGBA decode: 90 frames, 3 seconds, 640x360, transparency and motion verified; 25 controls passed, no owned processes left. No speed, aesthetic or real-case placement claim.
- Root reran focused suites: 170 generation/planning, 207 media/creative, 135 status, 154 house-plan family passed (overlap included; no combined-total claim). Seven stale test fixture failures resolved without production gate/layout changes. check_rules_refs ALL_OK; selftest 31/31 ALL_OK. Actual backup hashes independently verified; unrelated dirty edits preserved.
- Detailed result and limits: docs/VIDEO-STATUS-2026-10-14.md. Remaining: original assembly provenance/editorial review for legacy candidates, untested automatic native image integration, actual phone delivery and any future authorized platform release. A decoded local file or pending receipt proves none of these.

## 2026-10-13 - Nathan HOLD: His Own Lawyer Secretly Recorded Him

Nathan rejected the quality of "His Own Lawyer Secretly Recorded Him. The State Played It in Court" as "slop" and explicitly deferred repair: "i dont want to work on all this rn im just gonna unchedule it rn and we could fix it later".

- Identified video: https://www.youtube.com/watch?v=5uEuEMxDCrY (title and ID visible in the open YouTube tab).
- HOLD for later review. Do not investigate, rebuild, rerender, upload, or reschedule this video until Nathan asks to resume. Preserve the existing assets.
- Nathan is handling unscheduling himself. No schedule change was made or verified by Codex; do not record it as already unscheduled.
- This is Nathan's editorial rejection, not a technical diagnosis. Specific defects remain unreviewed by Codex in this turn.
- Message for Claude, recorded in the project's startup state and verdict log. Direct delivery to the active Claude chat was unavailable; acknowledgement is unverified.

## Still live from older entries (carried forward 2026-10-18; full text in docs/archive/STATE-history-2026-10-18.md)

- SAFETY (2026-10-12): the public games long-form ("Man Shot Up a House With Kids Inside, Then Asked for Probation") says a juvenile co-defendant's first name aloud three times; captions mask it, audio does not. Nathan chose "Leave it". Cause: the house route has no audio mute step; the same gap affects F8XrPJKyRE0 (Target address) and 3yrs1a4NKhs (a 16-year-old cousin's name), neither known to be posted. tools/clean_cut.py has no mute step either (checked 2026-10-18).
- STRATEGIC (verified 2026-09-29): Boyd lost the March 3, 2026 primary; her term ends 2026-12-31, after which new 187th footage likely stops and the court channel may be deleted. A caption archive of all 1,789 court-channel videos was started at D:\Boyd Clips\source-archive\ (resume_archive.sh; archive.log ends 'FINISHED' when complete). Video files are not archived. Open for Nathan: the January 2027 pivot.
- Open, unfixed (2026-09-29): karaoke highlight timing is off on some words (measured 20/225 > 0.25 s on the meth Short); off-mic defendant answers can be cut as gaps.
- Open questions: Short cover circle on the defendant or not (`packaging.short.cover_circle`); `docs/RULES-AUDIT-2026-10-04.md` "Needs Nathan"; `claude_cli` retries up to 3x per call vs the one-attempt cost policy; rotate the DeepSeek key (in ~/.codex config and logs, kept out of git).
- Superseded by the 2026-10-14 decisions and kept only in the archive: the 8-20 minute long-form length, house style as the default long-form, and "new videos come from docs/VIDEO_QUEUE.md first".
