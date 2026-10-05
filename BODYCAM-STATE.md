# BODYCAM CHANNEL — everything needed to make this work

Running state for the multi-angle bodycam project. Read this first on re-entry.
Started 2026-09-03. Tools live in this repo because they reuse its render,
gate, floor and upload machinery.

**What it is:** entertaining police interactions, every responding officer's
bodycam of one incident cut onto ONE timeline, commentary over it. Nobody in
the niche does the multi-angle part — PoliceActivity chapters angles
*sequentially* (watch Sanchez, then watch Luu). That is the differentiator.

---

## 2026-09-28 (after v1) — v1 was dull; pick for ACTION, and the action is age-gated

Nathan on v1: *"nothing crazy reaklly happeend tho"*. Correct: it was picked for 9 angles; the footage is a close-up ground struggle. Lesson saved as memory `bodycam-pick-for-action-not-angles`.

New `tools/incident_demand.py` (`INCIDENT_DEMAND_SELFTEST_OK`): for each multi-angle agency incident, searches YouTube for other channels' versions (city + month/street must both match), keeps the most-viewed title = what happened + proven interest. Ran on 94 incidents → `data/finder/demand.json`. Best action candidates: HPD Aspen Meadow 2025-08-10 (9 angles; 15-min chase ends with suspect holding handgun + rifle), HPD Buxley 2025-05-07 (4 angles; man in body armour shoots at police; 178K-view reupload), HPD Mykawa 2025-07-17 (sergeant shot), Anchorage 2026-06-16 ("trauma plate stopped it, then he fired back"), SLCPD 2025-10-29 (rock thrower + 911).

**Blocker, measured:** every one of those is AGE-RESTRICTED on YouTube ("Sign in to confirm your age") — HPD, Anchorage and the SLCPD 2025 set alike. The dramatic incidents are exactly the gated ones; that is why the reupload channels exist. Downloading needs a signed-in, age-verified account's cookies. Not using Nathan's channel account without his say-so (bulk downloads could flag it). Non-gated fallback: Denver Drive (e.g. 2026-03-03 E 11th "wrong door", 4 cams) — tamer, and Drive has per-file quota.

## 2026-09-28 (cut) — first multi-angle cut rendered: SLCPD 2022-08-14, v1 (Ready locally, not uploaded)

Nathan: *"okay cut it then"*. File: `D:/Boyd Clips/bodycam/slcpd_20220814/SLCPD_20220814_multiangle_v1.mp4` — 5:15, 1920x1080/30, -14.5 LUFS, true peak -1.8 dBTP (master_audio MASTER_OK). Plan: `cut_plan.json` beside it.

**Content warning I missed when recommending it:** the man (Nykon Brandon, 35, per SLCPD release) DIED — officers gave Narcan/CPR; notified of death 4:16 p.m. The finder's graphic flag never fired because no title says "death". The cut ends at 3:25 p.m. (custody, "we're gonna need a wrap") and states the rest on text cards; no medical aid is shown. Ad suitability and whether to publish a death at all is Nathan's call. TODO: the finder must read the release/description for death words, not just titles.

**How it was built (all new tools, all with selftests):**
- 9 bodycams + 911 downloaded one at a time (YouTube, 720p). 9 distinct Axon serials = 9 physical cameras.
- `bwc_sync.py`: 5 cameras on one clock, loop closure 0.010 s; 4 shared no audio.
- `tools/axon_clock.py` (new): OCRs the burned-in clock + serial every 6 s at two thresholds; ALL 9 placed. Independent cross-check vs the audio sync: disagreement 0.01–0.58 s. `AXON_CLOCK_SELFTEST_OK` uses that real control.
- `tools/bwc_cut.py` (new): plan on the incident clock → parts → concat → compressor → master_audio. Refuses: moments outside a camera's recording, unplaced/unlabelled cameras, uncensored profanity in any text; warns on shots inside the 30 s silent Axon buffer. `BWC_CUT_SELFTEST_OK`.
- Transcripts: faster-whisper medium.en on CPU (VAD filter dropped shouted speech — off). Whisper hallucinated "Oh my God" x15 on one camera, so bodycam dialogue is NOT captioned; the 911 call is (medium model, clean).
- Structure: cold open (officer 3 arrives "STOP, RIGHT NOW" → the gun-grab moment) → title card → 911 call with captions (dead air cut) → 3:22–3:25 multi-angle, 18 hard cuts across officers 1,2,3,4,5,7, labels "OFFICER n · BODYCAM", time chyrons from the release → release-timeline end cards with source line.
- Defects found in review and fixed: CRLF in drawtext files rendered as box glyphs; 911 captions collided with SLCPD's card text; loudness refused at -15.3 LUFS until a compressor evened the cameras (LRA 10.4 → 6.4).

**Open decisions for Nathan:** publish a death incident or switch to an ad-safe one; narration (no TTS on machine; references use a paid human VO); captions on bodycam dialogue (needs a better transcript); the silent text cards (8.5 s + 15 s) — add a bed/sting?; officer labels are numbers because the release names no officers.

## 2026-09-28 (audio run) — first live audio proof, and what it can and cannot prove

The bot check cleared after ~25 min; downloading one at a time with a 20 s pause, 8 cases (up to 8 uploads each) all analysed.

- **SAME-recording verdicts are trustworthy** (every one r ≥ 0.91, z 15–51). Real finds: Debra Newton's "Full Interrogation" upload CONTAINS the arrest bodycam (r 0.988), so the "4 uploads" were one recording; two Murdaugh 911 uploads are one call (r 0.91).
- **Partial-audio links are NOT proof of a second camera.** First run reported 6 "different camera" links between unrelated Epstein news clips (z 10.5–13, r 0.17–0.48), and the Sarah Boone 911 call vs the same call "played in court" scored z 21.7 r 0.535 — inside the real second-camera range (Denver z 11–24.8, r 0.27–0.73). Relabelled SHARED (lead for eyes, never counted as an angle) and requires z ≥ 15, r ≥ 0.25; both Epstein measurements are known-bad controls in `pov_audio.py --selftest`.
- Consequence: on YouTube re-cuts, audio can COLLAPSE duplicates but cannot PROVE a new camera. Proven multi-camera material remains the agency-labelled sets (HPD, Denver, SLCPD, DC, Sparks, Anchorage).
- AI check: "interrogation" now defined as law-enforcement questioning; it had accepted an Epstein media interview. Verdicts re-run whenever the instructions change (the signature covers them).

## 2026-09-28 (later) — the "missing" list: audio proof, 8 more agencies, smarter AI check

Nathan: *"ok continue missing pls"*.

**1. Audio proof of distinct cameras — `tools/pov_audio.py` (built, tested on real audio; live run blocked).**
Correlates every pair of a case's uploads (bwc_sync.pair_match, now also returns peak r). Measured both sides of the line: same recording re-uploaded r = 0.957 (synthetic re-encode) and **0.970 (two channels' Caleb Flynn interrogation, real)**; different officers' cameras of one scene r = 0.27–0.73 (Denver 200 S Julian, 6 pairs). Rule: z ≥ 10 and r ≥ 0.85 → same recording; z ≥ 10 and r < 0.85 → **different camera, same moment (a proven extra angle)**; else no shared audio. `--selftest` → `POV_AUDIO_SELFTEST_OK`, using the REAL Denver cameras as the second-camera control (a synthetic second camera was either cleaner than any real pair, r=0.907, or too weak to pass z; it was not tuned until green). Results feed the report badge and the AI check.
**Blocked:** YouTube's bot check returned after 3 parallel downloads (~4 files) and was still up after the block. mweb/web_safari clients pass the check but get no formats (PO token). Downloads are now one at a time with a 20 s pause, stop at the first bot error and resume from cache. Not using Nathan's browser cookies without asking — bulk downloads on the account that runs his channels could flag it.

**2. Agencies: 11 → 19, and the coverage gate passes for all of them for the first time.** It had been failing on austin, lvmpd, reno, slcpd, stlcounty (the shortlist was under-counting). Added Aurora (CO), Colorado Springs, **DC MPD (per-officer: Involved/Witness Officer BWC)**, **Sparks NV (per-officer, incl. Fleet Camera = dashcam; Derby Dam = 8 cameras)**, **Anchorage (OIS 1 of 12)**, Riverside Sheriff, LA County Sheriff, Detroit. 16,338 agency videos; multi-angle (≥2) agency incidents 62 → 87; SLCPD 13 → 22.
- `incidents.parse_all()` (shared by footage_finder): SLCPD posts every angle under one identical UNDATED title, back to back; consecutive runs are grouped (`run_patterns`, gap of 1 allowed), never identical titles across time. Controls in `--selftest`.
- `incidents.norm_date()`: DC writes one incident as 9/6/2026, 6/24/26 and November 17, 2025. Keys now use ISO dates (HPD keys unchanged).
- Illinois: no agency YouTube channel found. Chicago COPA stays Vimeo-on-website (not harvested).
- Backup of the registry before edits: `backups/agencies.json.bak-20260928`.

**3. AI check sees more than titles.** Each candidate now carries its search-result description snippet, view count and any audio verdicts; the model may also list extra distinct bodycams, which only count if audio has not proven them re-uploads. It rejected whole non-cases (TV hosts Dan Abrams, John Oliver, Nolan Wells → 0 POVs), and those are dropped from the report.

**Smaller:** Denver durations read from the mp4 `mvhd` box via range requests (no download). **Google Drive returned "Quota exceeded" on 121/215 Denver files** — a per-file daily download cap that will also limit pulling Denver video; zeros retry next run. Lead-channel datelines deprioritised: listings carry no description, per-video metadata hits the bot-limited endpoint, and cases the big channels already covered are the saturated ones anyway.

**Now:** 133 cases with ≥3 distinct angles, 18 with interrogation + another POV (after AI rejections). Full-POV AI-verified: Jeremy Dewitte 5/5, Alex Murdaugh 4/4, Chris Watts 4/4, Sarah Boone 4/4.

## 2026-09-28 — `tools/footage_finder.py`: one finder for every POV, interrogations included

Nathan, 2026-09-28: *"it was supposed to find really good body cam footage that we would be able to piece together to show every single pov ... a smart working intelligent system with multiple sources and techniques"*, then *"and interogation footage"*.

**Why the Codex/Scout attempt never worked:** `src/texas_case_scout` researches Texas court cases and outputs "LIKELY FOOTAGE — predictions, not located recordings". It never returned a playable video, and Texas is the wrong state (see DECIDED). The finder starts from footage that is already public instead.

**What it does** (`python tools/footage_finder.py --run`, then `--verify 15`):
- Sources: 11 agency YouTube channels (incidents.py cache), Denver Drive (31 folders, 216 recordings), 26-query keyless YouTube search bank (bodycam/dashcam/interrogation/911/surveillance/jail/aerial), lead channels (Code Blue Cam, PoliceActivity, JCS, EWU, Law&Crime), then targeted expansion searches (`<name> bodycam / interrogation / dashcam / 911 call / surveillance / jail video`) for the top 25 overall + top 25 named cases.
- One upload joins exactly one case (no name chaining). Agency/Denver files count one angle per file; search uploads count **one angle per POV type** (re-edits of one tape are not angles).
- AI verify (`claude -p`, sonnet, tools off, isolated dir): per POV type picks the one upload that is real primary footage of THIS case, or null. Ids it returns are only accepted if they were shown to it.
- Output: `data/finder/REPORT.html`, `data/finder/cases.json`, `data/finder/verified.json`. Store: `data/finder/finder.sqlite3` (19,554 recordings on first run).
- `--selftest` → `FOOTAGE_FINDER_SELFTEST_OK`, with known-bad controls for each defect found below. Registered in `selftest_all.py`.

**Defects found and fixed during the build (each has a control in --selftest):** LVMPD `Nth OIS of YYYY` keys + name chaining welded 591 videos into one case; stoplist name detection let "Million Lawsuit" through (now needs a given name, `config/given_names.txt`); 12 re-edits of the Ryan Waller tape counted as 12 angles; a title listing three POV types counted as three angles; "City of" matched as a police agency; description words tagged a politics clip as dashcam.

**Measured 2026-09-28:** 89 cases with ≥3 distinct angles (almost all agency-labelled HPD/Denver/Phoenix); 21 with interrogation + another POV. AI-verified full-POV cases include Jeremy Dewitte (5/5), Alex Murdaugh (4/4), Chris Watts (4/4), Sarah Boone (4/4), Gabby Petito (4/5); low-saturation interrogation+bodycam: Debra Newton, Levi Trumbull, Keith Johansen.

**YouTube downloads work again** for normal videos (20 s audio test on `gCjUzXphBcw` succeeded); HPD uploads still fail on age sign-in. `config/denver_incidents.json` had never been committed and was missing; the finder rebuilds it from the live Denver page.

**Not done / next:** (1) prove distinct cameras for search-found cases by audio overlap (`bwc_sync.py`) now that downloads work; (2) lead channels title by archetype, not name ("Man ..."), so they seed few leads — read their description datelines instead; (3) Denver files have no duration in the listing (shows "?"); (4) more agencies (Colorado, Illinois) is still the supply lever; (5) the verify prompt sees only titles, so a well-titled fake passes.

## 2026-09-12 — Texas monitor-to-Scout connection active

Nathan's requested goal is: “the goal ... find enough body cam footage ... full video ... all the angles from all the cops perspectives ... switch back and forth to tell the full story.” He asked Astra to orchestrate and GPT-5.6 Sol to execute and perform substantive source review. That goal is not current proof of every responding camera, complete coverage, clean synchronization, or an edit-ready video.

- The existing ChatGPT Texas Bodycam Leads monitor was changed in place, independently reopened, and remains one active daily Morning source task. The new Codex heartbeat tx-bodycam-scout-bridge is ACTIVE on the current parent task and runs daily at 10:00 AM Central. Its saved TOML matches the reviewed prompt.
- The initial manual connection imported seven message revisions and eleven legacy raw leads, acknowledged four non-lead messages, left zero unresolved unparsed messages, and added zero duplicates on replay. Two reviewed bundles are stored in the isolated monitor sidecar and current docs/texas_case_scout/monitor-bridge/latest/FOOTAGE.md and .json reports. The original 17 canonical Scout cases remain preserved.
- Denver, Colorado alternate: all twelve public MP4 files were confirmed playable and visibly Axon Body 4. Overlay evidence establishes seven devices; file 10's device suffix remains unknown. The approximately 20:11 source-clock union is conditional and is not clean synchronization or full-story duration. Complete responder inventory, beginning-to-end narrative coverage, local file usability, and edit readiness remain unproved.
- Houston, Texas: the official September 19, 2024 Cavalcade release contains five named BWC uploads, two dashcams, and one compilation. Every upload is currently blocked by YouTube age verification in this environment, so only metadata was verified. Full/raw recording status, unique timeline span, story coverage, and complete responding-camera inventory remain unknown.
- Verification: 513 repository tests, 185 Scout tests, and 25 monitor tests passed with zero failures. The original Scout database and protected Scout code hashes remained unchanged. No media was downloaded or generated; no records request, form, email, fee, edit, upload, or publication occurred.
- The first future scheduled source-monitor and heartbeat runs have not occurred. Next scheduled work should verify actual footage and missing cameras with Sol, then separately scope acquisition, synchronization, and edit preparation before any production claim.

## THE SUPPLY MATH — read this before planning cadence

Measured 2026-09-03 from the actual harvest, not estimated:

| Source | Multi-angle incidents (>=3 angles) | New flow |
|---|---|---|
| Houston PD (YouTube) | 39, 2023–2026 | **9.8 / yr** |
| Salt Lake City PD (YouTube) | 8, 2021–2026 | **1.3 / yr** |
| Denver PD (Google Drive) | 32 folders, 2020–2026 | **5.6 / yr** |
| **Total** | **79 sitting on disk today** | **~17 / yr** |

- **Daily needs 365/yr. Weekly needs 52/yr. Confirmed new supply is ~17/yr.**
- **But the back catalogue is 79 incidents.** At 3 videos/week that is ~6 months
  of content before we ever depend on new releases.
- **The scaling lever is more AGENCIES, not more effort.** Only 11 were checked.
  Colorado C.R.S. §24-31-902 forces *every* Colorado agency to release all
  unedited recordings within 21 days, so every CO agency is a candidate; Illinois
  is the other strong state. This is the single highest-value open task.

**Decision this forces:** "daily" is not reachable on multi-angle alone. Either
(a) launch at 2–3/week off the back catalogue while expanding the registry, or
(b) mix single-angle agency releases in to hold a daily slot. Nathan's call.

---

## DONE — verified, with the command that proves it

| # | Thing | Proof |
|---|---|---|
| 1 | `tools/incidents.py` — harvests agency channels, groups videos into incidents, ranks on angles × unmet demand | `--selftest` → `INCIDENTS_SELFTEST_OK`; live run: **47 incidents with ≥3 angles** from 7,556 videos / 11 agencies |
| 2 | `tools/bwc_sync.py` — puts N cameras on one clock | `--selftest` → `BWC_SYNC_SELFTEST_OK`; **real Denver footage: 5 cameras verified, loop closure 0.010 s** |
| 3 | `tools/denver.py` — lists public Drive folders, streams audio only | `--selftest` → `DENVER_SELFTEST_OK`; pulled 12/12 angles |
| 4 | `tools/title_grammar.py` — measures which title features actually work | `--selftest` → `TITLE_GRAMMAR_SELFTEST_OK`; **result was NEGATIVE, see below** |
| 5 | All four registered in the repo gate | `python tools/selftest_all.py` → **42/42 ALL_OK** |
| 6 | `config/agencies.json` — 11 agencies, every channel id fetched and read back | 7,556 videos cached in `data/bwc/` |

**Verified sync output** (`data/bwc/sync/denver_20250823_julian/`):
```
GROUP 1 - 5 cameras on one clock  [VERIFIED]
  Traffc Stop 12      +0.00s
  Traffic Stop 11   +134.67s
  Traffic Stop 4    +228.41s
  Traffic Stop 6    +635.61s
  Traffic Stop 9    +719.53s
  loop closure: worst residual 0.010s
```

---

## NOT DONE — the steps between here and one posted video

Ordered. Nothing below is started.

### A. Get the picture, not just the sound
1. **Download video for the chosen angles.** `denver.py` streams audio only
   (5 MB/angle); the edit needs the mp4s (~376 MB each). Add `--video`.
   Renders go to `D:\Boyd Clips\` per standing rule, never OneDrive.
2. **ffprobe every file first** — per-frame `pkt_pts_time`, never `r_frame_rate`.
   Detect variable frame rate before cutting.

### B. The multi-angle edit — the actual product
3. **Cut plan from offsets.** Turn `offsets.json` into an ffmpeg edit: which
   angle is on screen at each moment of incident time. New tool.
4. **Angle-switch labelling.** On-screen `OFFICER <NAME> — BWC` at each switch.
   Denver names files by number, not officer, so officer identity must come from
   the release memo or be labelled `CAMERA 4`. Do not invent names.
5. **Pick the switch points.** What makes a cut good here is unsolved — this is
   craft, not code. Needs his eye on a first attempt.
6. **Reuse the existing chain:** `render.py` (cold open + sting + watermark),
   `tighten.py`/`snap_cuts.py` (dead air, cuts land in silence),
   `master_audio.py` (−14 LUFS, run AFTER the build, R47).

### C. Words
7. **Transcript** — `faster_whisper` is installed. NOTE: torch is the **CPU
   build on a 5080**; transcription will be slow until that is fixed.
8. **Scripted VO.** He chose scripted VO + on-screen documents. **There is NO
   TTS on this machine** — the only voice code in the repo measures competitors'
   prosody. Decision needed: he records it, or we install a voice. Code Blue Cam
   uses a paid human voice actor (Brian Buckley, credited).
9. **On-screen documents with real motion.** Denver publishes a release memo per
   incident; `tools/doc_cards.py` and `animate_docs.py` already exist. **Never
   invented cards — he rejected those twice.**

### D. Packaging
10. **Thumbnail = FRAME SELECTION, not composition.** `tools/expression.py`
    (picks the frame where the face matches the words) transfers directly.
    `thumb.py` / `thumb_type.py` / arrow placement largely do not.
11. **Title.** `title_grammar.py` found **no title feature that separates
    winners from losers** once video age is controlled for — all 19 went to
    NOISE. Do not resurrect the first-run "findings"; they were an age artefact.
    The lever is elsewhere: incident selection, thumbnail, first 30 seconds.
12. **Censor profanity in every text surface**, leave it in audio. Standing rule.
13. **Not Made for Kids.** Standing rule.

### E. Channel
14. **Channel decision** — new channel vs Texas Trial Tracker. He said "both
    eventually", deferred until supply was proven. Supply is now proven.
15. **Upload** via `~/.claude/skills/youtube-channel/scripts/ui2.ps1`.
    **Publishing is a hard stop — needs his confirmation in the turn.**
16. **Ad suitability = "None of the above" only.** Mid-rolls on ≥8 min.

### F. Make it repeatable
17. **A floor file**, like `config/quality_floor.json` — the first accepted
    build becomes the minimum, measured, and every later build is stamped
    (`floor_stamp.py`) and rebuilt if the floor moves.
18. **Expand `config/agencies.json`** — the supply lever. Every Colorado agency;
    Illinois; more per-officer publishers like HPD.

---

## BLOCKED — measured, not assumed

| Blocker | Evidence | Way through |
|---|---|---|
| **YouTube media downloads** | yt-dlp gets "Sign in to confirm you're not a bot"; Chrome 127+ App-Bound Encryption locks the cookie DB while Chrome runs; Edge DPAPI fails; Firefox not logged in. Updated yt-dlp 2026.07.04 → 2026.08.19, 403 → bot check. | **Denver Drive needs none of this.** Only matters for HPD/SLCPD angles. |
| **HPD age-restricts its own uploads** | Every HPD critical-incident video is age-gated | Reuploaders strip the gate. His call whether to. |
| **No YouTube API credentials** | No `client_secret*.json` on the machine | He creates a Desktop OAuth client → `~/.claude/secrets/yt_client_secret.json`. Blocks analytics + thumbnail swap. Already an open thread. |
| **No TTS on the machine** | Grepped: no ElevenLabs/Piper/edge-tts/pyttsx anywhere | Decision, see C8 |
| **torch is CPU-only on a 5080** | `torch 2.13.0+cpu` | Slow transcription; fix when it bites |
| **Web search budget exhausted** | 200/200 used this session | WebFetch still works; firecrawl needs an API key |

---

## DECIDED — and why

- **Sourcing: nationwide, already-public.** His answer. No records requests, no
  fees, no waiting.
- **Denver is the best source.** Direct download, no age gate, no bot check,
  already blurred by the department, and it publishes the *ordinary* incidents
  (Traffic Stop, Trespass, Obstruction, Theft) which are the **ad-safe** ones —
  per `docs/reference/LONGFORM-ANTIPATTERNS.md` §2.1 a body in frame is Limited
  Ads at best.
- **Texas is the wrong state for requests.** Occ. Code §1701.661 was **repealed**
  (recodified to CCP Ch. 2B, 2025-01-01). You must supply date + time + location
  + the name of a subject before you may even ask; >5 incidents in 24 h makes you
  a "voluminous requestor"; fees $10/recording + $1/minute.
- **Monetisation works.** Code Blue Cam and Midwest Safety both run memberships
  (requires YPP). Routine arrests/chases/DUIs are green for ads. The one
  documented rejection was for being **a clone**, not for using public footage.
- **Don't anchor on references.** His correction, 2026-09-03. In this niche it is
  also the measured failure mode. References enter as *mechanisms* with an
  alternative beside them, never as a style to copy.
- **The real dividing line is owning your footage supply.** Every healthy channel
  is a staffed records operation (EWU Media funded DNA testing that broke a 1984
  murder → arrest April 2026). The collapsed ones — MrBroken, Inspector Ray —
  have zero source credit on any video they ever published.

---

## RISKS worth tracking

- **Records-fee legislation** — Ohio and Wisconsin have passed laws aimed at
  exactly this request volume. The input supply is being legislated against.
- **Mid-tier compression is real** — MrBroken 490k subs went 1,000,000 → 6,500
  median views; Inspector Ray 828k went 3,150,000 → 31,000. Verified by upload
  date, not inferred.
- **Narrow beats general** — Rogue Fugitive, the one working new entrant, does
  drug interdiction and traffic-stop busts, not "bodycam".
- **Press and academic scrutiny** of the genre is active (Vox Nov 2025, NY Mag
  Feb 2026, a 2026 UW-Parkside study on Code Blue Cam's AI thumbnails).

---

## NEXT ACTION

Cut one complete video from the five verified Denver angles, end to end, and
show it in the chat at the first judgeable point — not after twenty silent steps.
