# Facebook saved reels, round 2: why the picker missed rival winners (2026-10-07)

Nathan, 2026-10-07: *"on the facebook i saved alot of judge boyd videos that other accounts have posted go look
which ones perform good and then see why you didnt catch the good performing ones when you pick the transcripts
and update that ... fix where it catches all those winning casses"*.

Follows `docs/FB_SAVED_FINDS_2026-10-05.md` (round 1, 10 reels, all different from today's 10).

## Today's saved reels

| Reel | Page | Views | Length (min) | Our stream @ s | Docket | Picker stage after fixes |
|---|---|---|---|---|---|---|
| Prosecutor Wants 18 Years, Judge Saw One Detail | Courtroom Reports | 63,000 | 18.8 | DE17FBqkySA 4232 | 2025-12-09 | caught (finder 7) |
| Mother tortured his son | courtroom uncut | 51,000 | 1.5 | JE1O726RNkc 5224 | 2022-08-31 | not analysed yet (backlog, rival-first) |
| Judge Rejects Sweet Plea & Doubles Sentence | Real Trial Files | 28,000 | 19.9 | _PFkxHV5LOw 9687 + 0DE76e6DXEo 4449 | 2025-04-14/15 | aligned today (two-day case) |
| 2 year old shot himself | courtroom uncut | 25,000 | 1.3 | aMvv2DoIMEg 3983 | 2023-12-14 | not analysed yet |
| Murderer Killed 3 People In Park | Akizea Geior | 18,000 | 27.8 | hbeaPdz_OWY 5953 | 2023-04-10 | not analysed yet |
| "You can't own a goldfish!" | Law Justice | 18,000 | 0.8 | V6Rl8aveN-c 2921 | 2025-10-28 | caught (finder 6 -> 7 in v6 proof) |
| He kidnapped and tortured | courtroom uncut | 14,000 | 1.3 | 46Rh2_yk2kg 15041 | 2023-05-01 | not analysed yet |
| Judge shocked brother shot and ran | courtroom uncut | 12,000 | 1.3 | GAR8JZ8Afv8 12509 | 2023-02-03 | not analysed yet |
| Family Violence Changes Everything | Justice Record | 8,900 | 0.9 | oA94a0pW5yI 2738 | 2026-09-25 | caught (saved by Nathan -> rival-proven) |
| Arrogant Woman's Attitude Vanished | Courtroom Reports | 8,600 | 18.2 | eq0SEC3rUak 7036 | 2025-08-14 | caught (finder 5) |

All 10 are Boyd. Across every tracked rival reel (33 aligned to our streams), the picker now reaches 17; the other
16 are 11 in streams the restarted backlog has not read yet (all queued first) and 5 low-value finder misses
(1.0-3.7K views, or a hearing already caught nearby).

## Why we missed them (first stage that lost each moment)

1. **The analysis backlog stopped (biggest, 11-14 of 33).** `tools/analyze_backlog.py` stopped on 2026-10-06 13:00
   after 6 Claude CLI failures in a row (usage limit) and was never restarted; 975 transcribed streams were never
   read by the finder. It also ran strictly newest-first, so the 2022-2024 streams rivals clip most were last.
2. **The Facebook aligner rejected long reels.** Courtroom Reports / Real Trial Files / Akizea Geior post 18-28 min
   full hearings; the aligner looked for the reel in one 400 s window, so they could never match.
3. **Matches were never retried.** A reel that found no stream stayed `no_boyd_match` forever, even after its stream
   was transcribed (the 10K aunt reel from round 1 sat unmatched for two days).
4. **Same hearing in two streams.** "Family Violence" matched two streams almost equally and was thrown out as
   ambiguous; "Sweet Plea" spans a case heard over two days.
5. **Two new rival pages were not tracked** (Real Trial Files, Akizea Geior), and Nathan's own Saved list was
   not read by the daily scout.
6. **One real finder judgment miss worth catching:** the 2026-09-25 DWI hearing (oA94a0pW5yI 1689-2477, 4 rival
   reels, 64K views). The State asked for 6 years; Boyd went another way with a personal reason ("you'll be out in
   two or three years ... back to drinking"). The prompt only counted the defendant's own expectation as a reversal.
   Details: `data/fb_rivals/miss_analysis_2026-10-07.md` (agent analysis). The other finder misses were judged not
   worth chasing: their views came from the title (plea paperwork, kindness, a system aside).
7. Checked and ruled out: the "jury trial" skip. 539 h are labelled trial and skipped, but an audit of 25 spans
   found the label accurate (~0.2% docket mislabelled; `data/fb_rivals/trial_span_audit_2026-10-07.md`).

## Fixes (2026-10-07)

- `tools/analyze_backlog.py`: rival-proven streams first, then newest; restarted 23:45 (2 workers, hidden); on 6 failures in a row it now pauses an hour and retries instead of stopping for good.
- `tools/fb_rivals.py`: window scales with reel length; every transcribed reel is re-aligned each run; same-hearing
  duplicates and two-day cases accepted (boilerplate shared by 3+ streams still rejected); pages Real Trial Files
  and Akizea Geior tracked; `saved` command marks Nathan's saves; page names fixed; page medians written out.
- `src/boydclips/banger_finder.py` v6: reversal includes Boyd overruling a specific State/defense ask with a
  personal reason; a quotable punchline inside conditions is a lecture; system commentary and kindly granting the
  deal are never bangers; scoring guidance. Proof `tools/prove_banger_finder.py`: 29/29 (24 positives incl. 3 new,
  5 negatives incl. 1 new), `out/banger_proof/20261007-233152.json`.
- Rival-proven route: `banger_finder.rival_bangers` + `pipeline._apply_bangers`. A rival moment is a candidate
  even if the model read past it when Nathan saved it, or when it has >= 5K views and beats its page's median by
  1.5x (`analysis.banger_finder.rival_min_views`, `rival_page_ratio`). Safety, audio and Short-viability gates
  unchanged.
- `tools/trace_rival_hits.py`: the regression number. Prints the stage each rival winner reaches; `caught N/M`.
- Daily scout `ttt-fb-rival-scout`: also reads Nathan's Saved list and the two new pages (backup SKILL.md.bak-20261007).

Not changed: the jury-trial policy (SPEC section 2). The audit found 71 trial spans with jury-out passages
(lawyer vs judge); reading them would partly reverse that rule and is Nathan's call.
