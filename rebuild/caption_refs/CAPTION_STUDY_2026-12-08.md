# Caption + opening study, Dec 8 2026 (round 4)

Why: Nathan, Dec 8 7:35 PM CT: "Kinda boring beginning sounds like ai and the words placing and font looks like ai slop".
Frames: `frames/` (sheets per video; `raw/` = first 30 s of Shorts / 75 s of long-forms, public, yt-dlp, nothing posted).
Font names are visual matches against fonts on the box (`frames/font_match2.png`); the exact rival fonts are UNVERIFIED.

| Video (views) | Channel | Format | Font look | Weight | Size | Position | Case / punctuation | Highlight | Words per card |
|---|---|---|---|---|---|---|---|---|---|
| M-yokPJU1qQ (5.3M) | Judging Judges | Short | condensed humanist sans (closest: Fira Sans Extra Condensed) | SemiBold | ~6% of width per letter height | ONE line on a black band at the seam between judge and room tiles | sentence case, full punctuation ("No, those are dollar treats.") | none | 3-5 |
| DuEKvBj2ZTM (4.3M) | GavelGazers Court Watch | Short | condensed grotesk (Impact/Anton-like), blue fill, black edge | Heavy | ~6% | one line on the seam | lowercase except sentence start, commas kept | none | 2-4 |
| c3YgvacJE-g (2.9M) | Judge Fleischer TV | Short | geometric heavy (Montserrat-like) | Black | big | 2 lines over the seam | ALL CAPS | yellow/red word + emoji | 2-3 | <- the "AI caption" look |
| WQcYkFvNZoo (51k) | Judge Fleischer Chronicles | Short | rounded sans in a yellow pill | Medium | small | seam | sentence case | none | 6-8 | <- low performer |
| Z-v1pBtteCg (2.1M) | Court Tapes | long | plain sans (Roboto/Arial-like) | Regular | ~3.5% of height | 1-2 lines in the black band under the picture | lowercase, no punctuation | none | 5-9 |
| _2WLgHSoQp8 (1.2M), rYs2JFtIlJA (1.1M) | Court Trials TV Network | long | yellow condensed (Bebas-like) narration text | Bold | big | band | Title/caps | green/yellow words | 10+ | <- templated "Today we are in Judge Boyd's courtroom" / "Coming up ..." intro |
| -30mGkPRRCE (1.2M), 1dgglHYIElw (580k) | People in Court | long | no burned captions | - | - | - | - | - | - | disclaimer + logo intro |
| I2zGAorxwns (1.0M) | Trainwreck Entertainment | long | no burned captions in the hearing | - | - | - | - | - | - | |
| bPQpYa_WqZk (809k) | The Wise Guy | long | no burned captions | - | - | - | - | - | - | cartoon logo sting |
| Ek3Ah3NZYVo (693k) | Audit the Court | long | no burned captions | - | - | - | - | - | - | logo + disclaimer + news slides |

Blocked by YouTube's bot check (skipped, no cookies used): WnBftaB_GGw, Dd4Htt6_SHw, BTfvLlnUMbM, lb-ty0eSIR4, _-WRN7q01OY.

## What we picked (now the builder's default, rebuild/captions.py STYLE)
- Font: Fira Sans Extra Condensed SemiBold (OFL), white, sentence case, normal punctuation from medium.en, no key-word highlight, no outline blob, no pop-in, one fixed size.
- Short: ONE line, 2-5 words, on a dark box at one steady height just under the seam (the judge-face padding keeps it off her chin), phrase-aware DP splits (no card ending on "the"/"to").
- Long: 1-2 lines (<= 9 words) in the black band under the panels, top edge fixed at y 778, 74 px.
- Never on a face: same YuNet face-avoid placement + the gate that checks every 0.25 s.

## Opening
- Top winners open on a clash in the first 3 s (RIVALS_REVERSE_ENGINEERED.md: clash within 3 s, 47% of winners vs 29% of losers).
- Big long-form channels use branded stings, disclaimers or narration text; Nathan says ours "sounds like ai", so none of that: cold open on the real clapback, hard cut into the hearing, one silent lower-third.
