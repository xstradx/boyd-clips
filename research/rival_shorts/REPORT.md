# Rival Shorts, reverse-edited against the source stream

Generated 2026-09-28 14:36 by `python tools/reverse_edit.py report` (spec/REVERSE_EDIT.md, pilot stage 1).

- Candidates listed: 900 Shorts on 9 rival channels (284 with Boyd in the title). Analyzed: 17. Aligned to the source: **12**.
- Views weight every statistic below (a Short with 6.3 M views counts 6.3 M times); the unweighted value is shown beside it so one giant does not hide the rest. `views_rel` = views / that channel's median Short.

## Method checks (controls)

- **Own-Short control** (our render 2ke8yWbgfnk_5258_v5, truth = short_plan.json): pieces 5/5 found; interior cut points in SOURCE time within **0.5 ms** (all: [0.5, -0.2, 0.5, 0.3, 0.5, -0.2, 0.5, 0.3]); fades found [[15, 15, 0.0], [15, 15, 0.0], [15, 0, 0.0], [15, 15, 0.0]] vs rendered 15 ms; our render's audio sits a constant 4.98 ms late against its own timeline. Captions: 48/48 caption-card changes detected within 100 ms (median 20.0 ms, p90 |err| 26.7 ms). Punch-ins found: [(20.433, 1.078, 'top'), (22.7, 0.93, 'top'), (26.3, 1.079, 'bot'), (31.9, 0.938, 'bot'), (50.833, 1.098, 'bot'), (52.033, 1.037, 'bot')] vs rendered [(20.42, 'defendant'), (26.315, 'boyd'), (50.825, 'boyd')] (config punch_zoom 1.08; the <1 steps are the zoom returning).
- **Negative control** - another Boyd hearing (GUOzwzGiPYU_4661_4637.00-5227.00.mp4), 60 s: matched=False (confident windows 97%, window NCC median 0.689, p99 0.968).
- **Negative control** - our own Short vs a stretch of the same stream it was not cut from: matched=False (confident windows 97%, window NCC median 0.708, p99 0.953).
- **Negative control** - narration voice + whoosh/gavel sfx: matched=False (confident windows 92%, window NCC median 0.646, p99 0.874).
- Coarse window threshold NCC >= 0.55; unrelated audio p99 = 0.96. Every piece must also pass the 48 kHz waveform check (GCC-PHAT peak sharpness >= 2.5, gain within 12 dB of the Short's median).
- **Synthetic control** (known hard cut, 40 ms crossfade, 30+30 ms fades, reorder, 0.4 s inserted sweep, J +100 ms / L -100 ms picture, 1.15x punch-in, 1.5 s freeze): pieces 5/5; piece-edge errors (ms) [0.0, 0.0, 0.4, -0.3, -199.7, -0.03, 0.37, -0.3, -2.0, 0.0].
  - cut at 8.3333: curve sequential, fade out/in 0/0 ms, overlap 0.0, inserted 0.0 s, reorder False, picture None ms (no picture cut found)
  - cut at 14.1671: curve crossfade, fade out/in None/None ms, overlap 40, inserted 0.0 s, reorder False, picture None ms (no picture cut found)
  - cut at 20.1663: curve sequential, fade out/in 30/30 ms, overlap 0.0, inserted 0.0 s, reorder True, picture 0.4 ms (sync)
  - cut at 23.6647: curve inserted: non-source audio, fade out/in 0/0 ms, overlap None, inserted 0.202 s, reorder False, picture 2.0 ms (sync)
  - zooms found: [{'half': 'bot', 't': 27.0, 'kind': 'step', 'ramp_ms': 33.333333333333336, 'scale': 1.152}]; holds: [{'t0': 14.1, 't1': 16.666666666666668}, {'t0': 16.7, 't1': 17.166666666666668}, {'t0': 26.133333333333333, 't1': 26.833333333333332}, {'t0': 29.066666666666666, 't1': 30.2}, {'t0': 31.066666666666666, 't1': 32.56666666666667}]; non-source: [{'t0': 23.66, 't1': 23.87, 'rms_dbfs': -25.7}]

## Per Short

| # | Short | channel | views | x chan | dur s | pieces | cuts/10s | max cuts/10s | median piece s | shortest s | removed s | chrono | opens on | ends on | removed (what) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|
| 1 | [WnBftaB_GGw](https://www.youtube.com/shorts/WnBftaB_GGw) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 6,300,000 | 331.6 | 35.46 | 1 | 0.0 | 0 | 35.4 | 35.4 | 0 | yes | boyd statement | sentence/consequence |  |
| 2 | [mMiPmSnZfPk](https://www.youtube.com/shorts/mMiPmSnZfPk) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 3,200,000 | 2285.7 | 55.38 | 2 | 0.18 | 1 | 27.15 | 17.09 | 59.42 | yes | boyd question | burn/statement (Boyd) | second exchange skipped 1 |
| 3 | [39YfMzrEKzQ](https://www.youtube.com/shorts/39YfMzrEKzQ) Probation Or Prison?#courtroomdrama #jud | Court Of Justice | 1,800,000 | 94.7 | 39.36 | 2 | 0.25 | 1 | 19.23 | 7.33 | 4.47 | yes | boyd statement | sentence/consequence | boyd aside 1 |
| 4 | [9TgSYdSI_U8](https://www.youtube.com/shorts/9TgSYdSI_U8) Prison Or Probation?#courtroomdrama #jud | Court Of Justice | 116,000 | 6.1 | 35.85 | 2 | 0.28 | 1 | 8.05 | 1.88 | 1.93 | yes | boyd statement | statement (speaker unknown) | pause 1 |
| 5 | [9N0wPcdnybI](https://www.youtube.com/shorts/9N0wPcdnybI) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 73,000 | 3.8 | 39.45 | 1 | 0.0 | 0 | 39.01 | 39.01 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 6 | [oAoZU0ptkTw](https://www.youtube.com/shorts/oAoZU0ptkTw) Probation or Jail?#courtroomdrama #judge | Court Of Justice | 69,000 | 3.6 | 26.7 | 2 | 0.37 | 1 | 13.32 | 12.0 | 25.47 | yes | boyd statement | sentence/consequence | boyd aside 1 |
| 7 | [0L0qQKBvQrA](https://www.youtube.com/shorts/0L0qQKBvQrA) Stop Playing Games❌ #courtroomdrama #jud | Court Of Justice | 44,000 | 2.3 | 34.16 | 1 | 0.0 | 0 | 34.06 | 34.06 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 8 | [TVUHDcsEEVE](https://www.youtube.com/shorts/TVUHDcsEEVE) 4 Year Old Could be Dead😱🔪 #courtroomdra | Court Of Justice | 35,000 | 1.8 | 42.82 | 1 | 0.0 | 0 | 42.73 | 42.73 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 9 | [GZ2jOyXgtRQ](https://www.youtube.com/shorts/GZ2jOyXgtRQ) Why Are You Alive? #courtroomdrama #judg | Court Of Justice | 34,000 | 1.8 | 39.29 | 1 | 0.0 | 0 | 39.2 | 39.2 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 10 | [ZGjsM5jeb2Q](https://www.youtube.com/shorts/ZGjsM5jeb2Q) DWI With Her Kids#courtroomdrama #judges | Court Of Justice | 30,000 | 1.6 | 38.75 | 1 | 0.0 | 0 | 38.62 | 38.62 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 11 | [DzIwDjuBiKE](https://www.youtube.com/shorts/DzIwDjuBiKE) Father of 4 Faces 15 Years 😱#courtroomdr | Court Of Justice | 29,000 | 1.5 | 40.82 | 2 | 0.24 | 1 | 20.36 | 4.93 | 15.15 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 12 | [MnrV2gWNTNs](https://www.youtube.com/shorts/MnrV2gWNTNs) Using Meth While Pregnant😱🤰 #courtroomdr | Court Of Justice | 28,000 | 1.5 | 46.28 | 1 | 0.0 | 0 | 46.13 | 46.13 | 0 | yes | boyd statement | statement (speaker unknown) |  |

### Not aligned

- [LgeCpdGKyi4](https://www.youtube.com/shorts/LgeCpdGKyi4) (1,900,000 views, Courtroom Justice TV): only 4/652 shingles matched in D1KUxuqopi0
- [K9N31dlhllo](https://www.youtube.com/shorts/K9N31dlhllo) (702,000 views, Courtroom Justice TV): only 1/158 shingles matched in KtUPVDARUMs
- [zEk0oI2oFC8](https://www.youtube.com/shorts/zEk0oI2oFC8) (610,000 views, Courtroom Justice TV): only 1/572 shingles matched in cxApCV_usBQ
- [AslG-k5LIBE](https://www.youtube.com/shorts/AslG-k5LIBE) (600,000 views, Courtroom Justice TV): only 4/497 shingles matched in VWwAwAm2WI4
- [aBo1oIqRZA8](https://www.youtube.com/shorts/aBo1oIqRZA8) (88,000 views, Courtroom Justice TV): coarse matches (183 runs) not confirmed by the 48 kHz waveform (GCC-PHAT sharpness / gain check)

## Story edit, across Shorts (views-weighted median, IQR)

- Length (s): **35.8 (IQR 35.3..47.8; unweighted 39.3; n=12)**
- Pieces kept: **1 (IQR 1..2; unweighted 1; n=12)**
- Cuts per 10 s: **0.00 (IQR 0.00..0.21; unweighted 0.00; n=12)**
- Most cuts in any 10 s: **0 (IQR 0..1; unweighted 0; n=12)**
- Median piece (s): **34.3 (IQR 24.3..35.8; unweighted 34.7; n=12)**
- Shortest piece (s): **34.33 (IQR 14.99..35.82; unweighted 34.73; n=12)**
- Source removed inside the span (s): **0.0 (IQR 0.0..31.6; unweighted 0.0; n=12)**
- Source span covered (s): **38 (IQR 35..66; unweighted 41; n=12)**
- Short continues after the last source piece (s): **0.03 (IQR 0.02..0.67; unweighted 0.06; n=12)**
- Head: first word starts after the in-point (ms): **-89 (IQR -118..-41; unweighted -91; n=12)**
- Opening in-point, s into Boyd's turn: **3.5 (IQR 1.2..5.3; unweighted 1.0; n=12)**
- Tail after the last word (ms, source audio): **-23 (IQR -39..-4; unweighted 177; n=12)**
- Opens on: boyd statement 11 (73% of views), boyd question 1 (27% of views)
- Ends on: sentence/consequence 3 (69% of views), burn/statement (Boyd) 5 (29% of views), statement (speaker unknown) 4 (2% of views)
- Chronological: True 12 (100% of views)
- What the removed pieces were (count, seconds): boyd aside 3 (45 s), pause 1 (2 s), second exchange skipped 1 (59 s)

## Cut craft, per cut (views-weighted)

- Cuts measured: 5; junction pinned to <= 5 ms: 3 (the rest sit in silence where the switch cannot be pinned; their pause lengths are still exact).
- Out-point after the last word's acoustic end (ms; negative = clipped into the word): **724 (IQR 92..1210; unweighted 406; n=5)**
- In-point before the next word's onset (ms; negative = starts inside the word): **507 (IQR -42..548; unweighted -17; n=5)**
- Pause heard at the join (ms): **1016 (IQR 843..1213; unweighted 821; n=5)**
- ...the source's own pause at the out-point (ms): **1426 (IQR 1277..1442; unweighted 1154; n=3)**
- ...the source's own pause at the in-point (ms): **1714 (IQR 1705..1848; unweighted 1838; n=2)**
- Audio fade-out (ms, 0 = hard): **0 (IQR 0..17; unweighted 0; n=5)**
- Audio fade-in (ms): **0 (IQR 0..0; unweighted 0; n=5)**
- Picture cut minus audio cut (ms; + = J-cut, audio first): **-287 (IQR -684..-10; unweighted -26; n=5)**
- Out-point lands on: breath/noise 1 (61% of views), voiced sound 2 (35% of views), room tone/silence 2 (4% of views)
- In-point lands on: room tone/silence 2 (64% of views), voiced sound 3 (36% of views)
- Picture vs sound: L (picture leads) 4 (65% of views), sync 1 (35% of views)
- Transition: inserted: non-source audio 2 (96% of views), sequential 3 (4% of views)

## Picture, captions, sound (per Short)

| Short | views | size/fps | zooms (t s, scale, vs word ms) | picture-only cuts | caption band % | caption events: card/highlight | card vs word onset ms (median) | words/card | end: after last word ms, freeze s | LUFS | TP dBFS | residual under speech dB | non-source regions |
|---|---:|---|---|---:|---|---|---:|---:|---|---:|---:|---:|---|
| WnBftaB_GGw | 6,300,000 | [720, 1280]/60 |  | 17 | [50, 80] | 6/78 | -63 | 4.0 | 777, None | -8.1 | 1.2 | -7.9 | 0 |
| mMiPmSnZfPk | 3,200,000 | [720, 1280]/30 | 24.77 ramp x0.947 bot -373.3; 25.07 step x0.977 bot -273.3; 25.20 step x0.979 bot -140.0; 25.23 step x0.978 bot -106.7; 42.30 step x1.028 bot -1060.0; 54.47 ramp x1.051 bot  | 12 | [67, 87] | 105/3 | -33 | 0.0 | 2760, None | -12.2 | -0.9 | -8.3 | 0 |
| 39YfMzrEKzQ | 1,800,000 | [720, 1280]/60 | 0.52 step x1.036 top 216.7; 1.25 step x0.977 top -90.0; 1.82 step x1.021 top 176.7; 2.22 step x0.98 top 76.7; 2.92 step x1.024 top -23.3; 3.05 step x1.027 top -50.0 | 132 | [47, 50] | 38/7 | -17 | 3.0 | 1158, None | -9.2 | 1.1 | -8.6 | 1 |
| 9TgSYdSI_U8 | 116,000 | [720, 1280]/60 | 0.08 step x1.024 top 83.3; 0.15 step x1.022 top -110.0; 6.38 step x1.025 top 63.3; 9.85 step x1.031 top 170.0; 9.95 step x1.023 top -130.0; 10.98 step x1.024 top -416.7 | 71 | [43, 50] | 44/5 | 27 | 3.0 | 19312, None | -11.6 | 0.1 | -15.1 | 3 |
| 9N0wPcdnybI | 73,000 | [720, 1280]/60 | 3.97 step x0.975 top -833.3; 5.40 step x0.978 top 120.0; 5.77 step x1.048 top 186.7; 7.33 step x0.967 top -166.7; 7.43 step x0.966 top -66.7; 7.47 step x0.961 top -33.3 | 45 | [47, 73] | 7/15 | -77 | 4.5 | 1911, None | -16.5 | -0.4 | -16.3 | 0 |
| oAoZU0ptkTw | 69,000 | [720, 1280]/60 | 18.12 step x0.977 top -283.3; 18.20 step x0.907 top -200.0; 18.22 step x0.889 top -183.3; 18.23 step x0.965 top -166.7; 18.25 ramp x0.961 top -66.7; 18.48 step x0.916 top 83.3 | 16 | [80, 100] | 172/348 | 15 | 0.0 | 1443, None | -7.9 | 1.1 | -8.0 | 0 |
| 0L0qQKBvQrA | 44,000 | [720, 1280]/60 | 6.60 step x0.978 top 60.0; 14.73 step x1.029 top -6.7; 20.30 step x0.976 top -160.0; 24.97 step x1.024 top -53.3; 28.53 step x0.977 top -46.7; 28.63 step x0.978 top 53.3 | 7 | [40, 53] | 119/477 | -13 | 0.0 | 597, None | -13.3 | 0.0 | -14.4 | 0 |
| TVUHDcsEEVE | 35,000 | [720, 1280]/60 | 0.28 step x0.979 top 23.3; 6.32 step x1.031 top -303.3; 20.48 step x1.021 top -96.7; 26.42 step x1.028 top -183.3; 27.58 step x0.979 top -56.7; 28.08 step x1.034 top -56.7 | 46 | [0, 53] | 6/27 | -78 | 12.0 | 618, None | -9.3 | 0.2 | -12.1 | 0 |
| GZ2jOyXgtRQ | 34,000 | [720, 1280]/60 | 0.23 step x1.04 top 53.3; 0.30 step x1.038 top 120.0; 0.33 step x0.975 top 153.3; 1.70 step x1.022 top -40.0; 16.52 ramp x1.037 top 63.3; 18.28 ramp x0.951 top -170.0 | 22 | [0, 50] | 15/21 | -63 | 4.5 | 728, None | -12.5 | 0.1 | -16.1 | 0 |
| ZGjsM5jeb2Q | 30,000 | [720, 1280]/60 |  | 25 | [43, 83] | 24/31 | -23 | 4.0 | 674, None | -9.0 | 0.6 | -9.2 | 0 |
| DzIwDjuBiKE | 29,000 | [720, 1280]/60 | 1.38 step x1.039 top -596.7; 20.18 step x0.971 top 83.3; 37.88 step x0.972 top 383.3; 37.95 step x0.951 top 450.0; 4.95 step x1.097 bot -10.0 | 21 | [0, 80] | 2/95 | -10 | None | 501, None | -11.6 | 0.1 | -26.7 | 0 |
| MnrV2gWNTNs | 28,000 | [720, 1280]/30 | 5.40 step x0.975 top 40.0; 5.47 step x0.968 top 26.7; 5.53 step x0.977 top -26.7; 5.63 step x0.971 top -26.7; 8.20 step x1.021 top 60.0; 10.97 ramp x0.942 top -33.3 | 52 | [0, 90] | 5/160 | -80 | 7.5 | 1177, None | -10.2 | 0.5 | -10.9 | 0 |

- Zoom lands vs nearest word onset (ms, negative = before the word): **-1 (IQR -103..160; unweighted -8; n=188)**
- Caption card appears vs its word's onset (ms, negative = early): **-27 (IQR -107..93; unweighted -13; n=491)**
- Integrated loudness (LUFS): **-8.9 (IQR -11.8..-8.1; unweighted -10.9; n=12)**

## Against our editor's rules

| Our rule | What the aligned winners do (views-weighted) | Verdict |
|---|---|---|
| 45-59 s (SPEC §4, output.short) | 2/12 Shorts inside (27% of views); median 35.8 s | BROKEN by winners |
| max 2 cuts / 10 s (pacing guard) | 12/12 comply (100% of views) | keep |
| no stretch < 1.8 s (one allowed) | 12/12 comply (100% of views) | keep |
| chronological only | 12/12 chronological (100% of views) | keep |
| end on the sentence / consequence | 3/12 (69% of views) | keep |
| tail pad 180 ms after a line's last word | out-point 724 ms after the word end | compare |
| head pad 50 ms before a line's first word | in-point 507 ms before the onset | compare |
| pauses > 1.2 s cut to 0.3 s a side (<= 0.6 s heard) | pause heard at a join 1016 ms | compare |
| 15 ms fade out + in at every join | fade-out 0 ms, fade-in 0 ms | compare |
| picture and sound cut together | picture minus audio -287 ms; kinds {'sync': {'n': 1, 'view_share': 0.34522439585730724}, 'L (picture leads)': {'n': 4, 'view_share': 0.6547756041426928}} | compare |
| final tail 0.5 s then end card | video ends -23 ms after the last word (source audio); Short runs 0.026738271604938274 s past the last piece | compare |

## Precision and limits

- Offsets are sample-accurate (GCC-PHAT at 48 kHz, parabolic sub-sample peak; per-piece spread reported as `offset_spread_ms`). Cut junctions come from a parametric fit (fade-out ending at J, fade-in starting at J, or an overlapping crossfade) on the residual against both source pieces; `ambiguity_ms` is the range of J within 2 % of the best fit. A cut inside digital silence has no evidence of where it is; its pause length is still exact.
- Picture cuts are frame-quantised (1 frame = 33 ms at 30 fps); a J/L offset under half a frame is reported as sync.
- Caption events come from a bright/saturated text mask in the caption band, no OCR; 'card' = most of the text changed, 'highlight' = mostly coloured pixels moved.
- Speakers come from Boyd's voice reference (ECAPA, src/boydclips/diarize.py); 'other' lumps defendant, lawyers and clerk. Removal labels use words + speaker + keywords, not a human read.
- A Short cut from a stream that is not in our 1,700+ local transcripts cannot be aligned; it is listed under 'Not aligned' with the reason.
