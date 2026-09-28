# BODYCAM CHANNEL — everything needed to make this work

Running state for the multi-angle bodycam project. Read this first on re-entry.
Started 2026-09-03. Tools live in this repo because they reuse its render,
gate, floor and upload machinery.

**What it is:** entertaining police interactions, every responding officer's
bodycam of one incident cut onto ONE timeline, commentary over it. Nobody in
the niche does the multi-angle part — PoliceActivity chapters angles
*sequentially* (watch Sanchez, then watch Luu). That is the differentiator.

---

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
