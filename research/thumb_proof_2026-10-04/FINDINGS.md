# Thumbnail proof: what separates winners from losers (2026-10-04)

The research agent wrote this; it was saved by the main session because the agent could not write report files.
Data, scripts and contact sheets are in this folder: `winners.jpg`, `losers.jpg`, `data.csv`, `raw_scores.csv`,
`thumbs/`, `review/`, plus `compute.py`, `select_and_fetch.py`, `sheets.py`, `coding.py`, `analyze.py` and `analyze2.py`.

## Method

The sample covers 15 long-form channels with real footage: Court Cam (A&E, only titles containing "Court Cam"),
Law&Crime, JCS, Tangled Web Interrogations, Audit the Court, Real World Police, Code Blue Cam, PoliceActivity, EWU
Bodycam, Midwest Safety, Dr Insanity, Body Cam Watch, and three Boyd clippers (Courtroom Time, Court Of Justice and
Boyd's Court). Smaller Boyd clippers whose median video gets fewer than 250 views were excluded as too noisy.

- **Data:** up to 120 recent uploads per channel. Shorts, streams over 3 hours and videos younger than 21 days were
  dropped.
- **Two scores:**
  - **Outlier** = views / the channel's median.
  - **Local** = views / the median of the 10 uploads on either side. This controls for the channel growing or
    shrinking over time.
- **Winners:** the top 4 outliers per channel (60 thumbnails).
- **Losers:** the bottom 2 outliers per channel, plus the 2 with the lowest local score that are at least 45 days
  old (56 thumbnails).
- **Coding:** each thumbnail was coded for 12 features.
- **Main comparison:** a within-channel count with an exact sign test. Footage and audience are the same within a
  channel, so a difference there comes from the packaging.

## Data table

| Feature | Winners (60) | Losers (56) | Channels W>L | Channels W<L | Sign test p |
|---|---|---|---|---|---|
| Narrator-label text | 8% | 21% | 0 | 7 | **0.016** |
| Text restates the title | 13% | 27% | 1 | 6 | 0.13 |
| Person's own quote | 30% | 25% | 5 | 2 | 0.45 |
| No added text | 62% | 54% | 4 | 2 | 0.69 |
| Dark frame (luminance < 95) | 8% | 21% | 2 | 6 | 0.29 |
| Subject's face readable | 75% | 59% | 6 | 2 | 0.29 |
| Smug or smiling subject | 18% | 7% | 6 | 2 | 0.29 |
| Shock or distress face | 25% | 34% | 3 | 6 | 0.51 |
| Conflict moment | 27% | 34% | 3 | 4 | 1.0 |
| Arrow or circle | 18% | 23% | 0 | 3 | 0.25 |
| AI-generated look | 20% | 18% | 0 | 0 | n/a |
| Close-up framing | 7% | 14% | 3 | 4 | 1.0 |
| 3+ faces | 27% | 27% | 5 | 5 | 1.0 |

When a thumbnail had text, it was the person's own words in 78% of winners (18 of 23) and 54% of losers (14 of 26).
Mean outlier score: winners 13.7x, losers 0.26x.

## Findings

1. **The person's own words, or no text, beat a narrator label.** Labels appear on 8% of winners vs 21% of losers.
   In all 7 channels where the two groups differed, the losers had more labels (p = 0.016, the only significant
   result). Examples:
   - Courtroom Time: "YOU'RE GOING TO JAIL FOR LIFE" got 23.6x; "FAKE LAWYER" got 0.10x.
   - Body Cam Watch: "I just want a discount." got 3.5x; "$180k Scam Exposed" got 0.04x.
2. **Thumbnail text that adds to the title beats text that repeats it.** 13% of winners vs 27% of losers repeat the
   title; 6 channels point this way and 1 the other. This is a direction, not a significant result. Examples:
   - The title "RICH GIRL Skips Court for VACATION" with "I DO WHAT I WANT!!" on the thumbnail got 23.6x.
   - The title "WILD KAREN ATTITUDE" with "WILD KAREN" on the thumbnail got 0.38x.
3. **On bodycam, daylight beats a dark night frame.** Dark frames are 8% of winners vs 21% of losers. The likely
   reason is that night footage can't be read at phone size. This is not a general rule about brightness.
4. **A readable face of the person the story is about beats a scene without one.** 75% of winners vs 59% of
   losers; 6 channels point this way and 2 the other.
5. **A calm or smug subject before the fall beats the physical fight.** Conflict frames are 27% of winners vs 34%
   of losers. Smug or smiling faces are 18% vs 7%; shock or distress faces are 25% vs 34%. The pattern: the title
   names the threat, and the thumbnail shows the person who doesn't know yet.
6. **The same template both wins and loses, so the story is the variable.** In 5 channels, winners and losers use
   an identical template and still differ by 10x to 1000x. Audit the Court's one Judge Boyd video quotes her ("I'm
   ready to send you to jail") and got 0.22x.
7. **In interrogation footage, two people reacting beat a single close-up, in one channel only.** At Tangled Web, 4
   of 4 winners show two people and 4 of 4 losers are single close-ups. Pooled across channels it splits evenly, so
   it is not a general rule.

## What did NOT separate winners from losers

- **AI vs real look:** each channel uses one look for everything, so this data can't test it.
- **Arrows:** never helped (0 channels for, 3 against).
- **Conflict, anger and number of faces:** no difference.
- **Text length:** 3.9 vs 3.5 words.
- **Text vs no text:** 4 channels to 2.
- **Saturation:** no difference.
- **A dominant judge's face:** no difference.
- **Title features:** ALL-CAPS words, numbers, opening with a person, and length came out about even. Reveal words
  ("realizes", "has no idea", "secret") leaned toward winners, 7 channels to 3, but not significantly.

## Published evidence (numbers only)

- **YouTube's own Test & compare:** up to 3 thumbnails or titles, run for up to 2 weeks. The winner is picked by
  watch-time share, not CTR. Title testing rolled out 2025-12-09.
  - https://support.google.com/youtube/answer/13861714
  - https://support.google.com/youtube/answer/16391400
- **Eden, Aug 2026:** 507,478 videos across 8,691 channels, with each video measured against its own channel's
  baseline. Thumbnail features moved breakout rates by about 2-4 points: faces 84.2% vs 82.2%, text present 86.6%
  vs 83.2%, only 4-6 word text cleared the noise. Title specificity (about 10 points) and video length mattered far
  more. https://eden.so/blog/what-makes-a-good-youtube-thumbnail/
- **1of10, about 300k videos (secondhand):** faces give about zero lift overall, multiple faces beat one face, and
  text helps when it is under about 10 characters.
- **vidIQ, 500 breakouts (unverified, page returned 403):** a face appears in 69% of breakouts.

## Caveats

- **Small sample:** 60 vs 56 thumbnails across 15 channels. About 23 features were tested, so even the p = 0.016
  result could be chance.
- **One coder:** a single person did the coding.
- **Story strength isn't controlled:** famous cases win on fame alone.
- **Views mix several things:** views blend CTR, retention and traffic source, and impressions weren't visible.
- **Approximate dates:** upload dates are only known roughly.
- **Rounded views:** YouTube rounds view counts.
