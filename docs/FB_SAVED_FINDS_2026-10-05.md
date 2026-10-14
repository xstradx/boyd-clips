# Facebook saved reels → our source streams (2026-10-05)

Nathan, 2026-10-05: look at the reels he saved on Facebook, find each moment in our
transcripts so we can pull it ourselves from the original stream at full quality,
keep them in a list for later (not built yet, not added to VIDEO_QUEUE yet), and
explain why our finder missed them.

Method: downloaded the audio of all 10 saved reels, transcribed with Whisper large-v3
(`data/fb_saved_2026-10-05/reel_text.json`), matched 5-word phrases against all 1,722
stream transcripts in `work/*/*.transcript.json` (`match.py`, `matches.json`), then traced
each hit through `state/pipeline.db` and the 2026-10-04 entertainment finder (`diag.py`,
`diag.json`). 10 of 10 found. None has been posted by us.

Source quality: pull from the YouTube source stream at the timestamp below (best
available format), not from the reel.

## The list

| # | Saved reel (rival page) | Source stream | Moment (s) | Hearing window (s) | What it is |
|---|---|---|---|---|---|
| 1 | "You only get one mom!" (Law Justice) | lp5dYPkvM3U, 2023-02-27 | 10093-10161 | 9408-10726 | 32-year-old in court for hitting his mother; Boyd: "Why are you hitting your mom?" |
| 2 | "I don't understand…" careless woman (Law Justice) | K5qQyyhH_00, 2024-05-02 | 3737-3772 | 3277-4179 | Boyd on women letting grown men with no job live in their house (drug-court relapse case) |
| 3 | Aunt reality check (Justice Record) | 9TQcWf_XA_Q, 2026-09-03 afternoon | ~1900-1960 (00:31-00:33) | to find | Aunt who raised her nephew defends him; Boyd: "when it's our loved one we can't see things clearly" |
| 4 | Judge blasts mental-health funding (Justice Record) | 5C7tH8UVWPk, 2026-09-15 morning | 3732-3775 | 3526-4285 | Mentally ill defendant with nowhere to go; Boyd on the system |
| 5 | Little boy in a crime ring (courtroom uncut) | F8XrPJKyRE0, 2023-11-06 | 10977-11033 | 10282-11130 | Boyd on a five-year-old ending up with a record "because of you and your mother" (details unverified) |
| 6 | "Took an innocent life then smiled" 9-min (Courtroom Reports) | QmvEfrMMru4, 2022-08-30 | 5666-6059 | ~5640-6430 | Plea and sentencing, 2022 CR 2676 (full hearing, 9 min reel) |
| 7 | Judge catches her dodging questions (Justice Record) | 5C7tH8UVWPk, 2026-09-15 morning | 5833-5910 | 5782-6577 | Plea admonishments; defendant keeps dodging, Boyd: "I'm asking because legally I must" |
| 8 | "Why are you pointing guns in people's faces?" (courtroom uncut) | ZoWTH78M-RE, 2022-08-16 | 7531-7919 | 7329-8133 | Boyd: "Why are you pointing guns in people's faces? Why didn't you get a job?" (reel's age claim unverified) |
| 9 | "Judge Boyd lost all patience" / "I got life" (courtroom uncut) | 5Kj4wFtBthE, 2024-03-04 | 5259-5303 | 4001-6440 | Defendant cuts in ("I got life"), Boyd: "Stop, stop, time out" |
| 10 | "Chilling four-word answer" (courtroom uncut) | ycXsNBnijBg, 2025-07-14 | 3753-3801 | ~2330-6758 gap; find edges | Defendant asked why he did it; drove two blocks |

Links: `https://www.youtube.com/watch?v=<id>&t=<moment start>s`.

Before building any of these: the usual records check for the person, a layout
check, and the posted/outcomes check (none hit today).

## Why we missed them

1. **The finder cannot see lecture or emotional moments (7 of 9 transcribed ones).**
   The 2026-10-04 finder scores hearings only on keyword regexes (talks back, caught
   lying, Zoom chaos, absurd words, etc.), transcript laughter/applause, and YouTube
   rival views. Boyd scolding someone ("you only get one mom", the grown-men speech,
   mental-health funding, the aunt reality check, the five-year-old, "why point guns")
   contains none of those words, so these hearings scored zero on every signal and never
   entered the 93-hearing pool. These are exactly the moments the rival pages chose.
2. **Facebook rival pages are not tracked.** Rival proof only counts YouTube channels.
   Justice Record, Law Justice, courtroom uncut and Courtroom Reports are invisible to it.
3. **Most of these streams were transcribed but never analysed.** 7 of the 9 dockets are
   status `transcribed` with no `analyzed_at`, so the main pipeline never cut or scored
   cases in them (no `cases` rows). Only K5qQyyhH_00 was analysed.
4. **Hearing cutter gaps.** #6 (QmvEfrMMru4 at 5666) and #10 (ycXsNBnijBg at 3753) fall
   outside every hearing the cutter detected, so no signal could ever reach them.
5. **A span filter dropped #9.** The Haley Moy hearing did have signals (talks back,
   caught lying, 8.2k rival views) but runs 2,439 s, and the pool only accepts 150-2,100 s.
6. **78 streams have no transcript at all**, including #3's Sept 3 2026 afternoon
   docket and most of Sept 15 - Oct 5 2026. #3 was found from YouTube auto-captions.
7. **#2 was found and built, but the Short cut around the moment.** A Short exists
   (`out/review/2024-05-02_K5qQyyhH_00_3277_short_only`, Oct 1, not posted; titled on the
   18-month sentence). Its kept ranges skip 3737-3772, the exact speech the rival used,
   and the finder then marked the hearing `used`, so it was never surfaced again.

Update 2026-10-05 evening: fixes 1, 2, 3 (backlog running), 4, 5 are in; see STATE.md. Still open: transcribe the 78 untranscribed streams; repair the K5qQyyhH_00 Short to include the speech.

Originally not changed: Fixes to consider when Nathan
wants them: a "Boyd lecture" signal (long uninterrupted judge turns with second-person
moral language), Facebook rival pages as a proof source, run analysis on transcribed
dockets, transcribe the 78 missing streams, and raise the 2,100 s cap.
