# Rival Shorts, reverse-edited against the source stream

Generated 2026-09-28 15:56 by `python tools/reverse_edit.py report` (spec/REVERSE_EDIT.md, pilot stage 1).

- Candidates listed: 900 Shorts on 9 rival channels (284 with Boyd in the title). Analyzed: 45. Aligned to the source: **34**.
- Views weight every statistic below (a Short with 6.3 M views counts 6.3 M times); the unweighted value is shown beside it so one giant does not hide the rest. `views_rel` = views / that channel's median Short.

## Headline (computed)

- **22/34 aligned Shorts (57% of their views) are ONE continuous piece of the stream** - no interior cut at all.
- Length: views-weighted median 36.0 s; 10/34 fall inside our 45-59 s window.
- First frame vs the first voiced sound: median -18 ms (27/34 start INSIDE sound); last sample vs the last voiced sound: median -3 ms (19/34 end inside sound). No head/tail fades: 31/34 hard in, 32/34 hard out.
- Loudness: median -12.2 LUFS integrated, true peak median 0.1 dBFS (18/34 clip above 0 dBFS). Ours (control render): -14.6 LUFS, TP -1.9 dBFS.

## Method checks (controls)

- **Own-Short control** (our render 2ke8yWbgfnk_5258_v5, truth = short_plan.json): pieces 5/5 found; interior cut points in SOURCE time within **0.5 ms** (all: [0.5, -0.2, 0.5, 0.3, 0.5, -0.2, 0.5, 0.3]); fades found [[15, 15, 0.0], [15, 15, 0.0], [15, 0, 0.0], [15, 15, 0.0]] vs rendered 15 ms; our render's audio sits a constant 4.98 ms late against its own timeline. Captions: 48/48 caption-card changes detected within 100 ms (median 20.0 ms, p90 |err| 26.7 ms). Punch-ins found: [(20.433, 1.078, 'top'), (22.7, 0.93, 'top'), (26.3, 1.079, 'bot'), (31.9, 0.921, 'bot'), (50.833, 1.098, 'bot')] vs rendered [(20.42, 'defendant'), (26.315, 'boyd'), (50.825, 'boyd')] (config punch_zoom 1.08; the <1 steps are the zoom returning).
- **Negative control** - another Boyd hearing (GUOzwzGiPYU_4661_4637.00-5227.00.mp4), 60 s: matched=False (confident windows 97%, window NCC median 0.689, p99 0.968).
- **Negative control** - our own Short vs a stretch of the same stream it was not cut from: matched=False (confident windows 97%, window NCC median 0.708, p99 0.953).
- **Negative control** - narration voice + whoosh/gavel sfx: matched=False (confident windows 92%, window NCC median 0.646, p99 0.874).
- Coarse window threshold NCC >= 0.55; unrelated audio p99 = 0.96. Every piece must also pass the 48 kHz waveform check (GCC-PHAT peak sharpness >= 2.5, gain within 12 dB of the Short's median).
- **Synthetic control** (known hard cut, 40 ms crossfade, 30+30 ms fades, reorder, 0.4 s inserted sweep, J +100 ms / L -100 ms picture, 1.15x punch-in, 1.5 s freeze): pieces 5/5; piece-edge errors (ms) [0.0, 0.0, 0.4, -0.3, 31.8, -0.03, 0.37, -0.3, -0.4, -0.1].
  - cut at 8.3333: curve sequential, fade out/in 0/0 ms, overlap 0.0, inserted 0.0 s, reorder False, picture 100.0 ms (J (audio leads))
  - cut at 14.1671: curve crossfade, fade out/in None/None ms, overlap 40, inserted 0.0 s, reorder False, picture None ms (no picture cut found)
  - cut at 20.1663: curve sequential, fade out/in 30/30 ms, overlap 0.0, inserted 0.0 s, reorder True, picture 0.4 ms (sync)
  - cut at 23.6663: curve inserted: non-source audio, fade out/in 0/0 ms, overlap None, inserted 0.432 s, reorder False, picture 0.4 ms (sync)
  - zooms found: [{'half': 'bot', 't': 27.0, 'kind': 'step', 'ramp_ms': 33, 'scale': 1.152}]; holds: [{'t0': 14.1, 't1': 16.666666666666668}, {'t0': 16.7, 't1': 17.166666666666668}, {'t0': 26.133333333333333, 't1': 26.833333333333332}, {'t0': 29.066666666666666, 't1': 30.2}, {'t0': 31.066666666666666, 't1': 32.56666666666667}]; non-source: [{'t0': 23.67, 't1': 24.1, 'rms_dbfs': -26.0}]

## Per Short

| # | Short | channel | views | x chan | dur s | pieces | cuts/10s | max cuts/10s | median piece s | shortest s | removed s | chrono | opens on | ends on | removed (what) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|
| 1 | [WnBftaB_GGw](https://www.youtube.com/shorts/WnBftaB_GGw) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 6,300,000 | 331.6 | 35.46 | 1 | 0.0 | 0 | 34.81 | 34.81 | 0 | yes | boyd statement | sentence/consequence |  |
| 2 | [mMiPmSnZfPk](https://www.youtube.com/shorts/mMiPmSnZfPk) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 3,200,000 | 2285.7 | 55.38 | 2 | 0.18 | 1 | 26.34 | 16.77 | 59.97 | yes | boyd statement | burn/statement (Boyd) | second exchange skipped 1 |
| 3 | [39YfMzrEKzQ](https://www.youtube.com/shorts/39YfMzrEKzQ) Probation Or Prison?#courtroomdrama #jud | Court Of Justice | 1,800,000 | 94.7 | 39.36 | 2 | 0.25 | 1 | 19.21 | 7.29 | 4.47 | yes | boyd statement | sentence/consequence | repeat 1 |
| 4 | [9N0wPcdnybI](https://www.youtube.com/shorts/9N0wPcdnybI) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 73,000 | 3.8 | 39.45 | 1 | 0.0 | 0 | 38.55 | 38.55 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 5 | [oAoZU0ptkTw](https://www.youtube.com/shorts/oAoZU0ptkTw) Probation or Jail?#courtroomdrama #judge | Court Of Justice | 69,000 | 3.6 | 26.7 | 2 | 0.37 | 1 | 13.28 | 11.92 | 25.55 | yes | boyd statement | sentence/consequence | boyd aside 1 |
| 6 | [0L0qQKBvQrA](https://www.youtube.com/shorts/0L0qQKBvQrA) Stop Playing Games❌ #courtroomdrama #jud | Court Of Justice | 44,000 | 2.3 | 34.16 | 1 | 0.0 | 0 | 34.06 | 34.06 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 7 | [TVUHDcsEEVE](https://www.youtube.com/shorts/TVUHDcsEEVE) 4 Year Old Could be Dead😱🔪 #courtroomdra | Court Of Justice | 35,000 | 1.8 | 42.82 | 1 | 0.0 | 0 | 42.73 | 42.73 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 8 | [GZ2jOyXgtRQ](https://www.youtube.com/shorts/GZ2jOyXgtRQ) Why Are You Alive? #courtroomdrama #judg | Court Of Justice | 34,000 | 1.8 | 39.29 | 1 | 0.0 | 0 | 39.2 | 39.2 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 9 | [ZGjsM5jeb2Q](https://www.youtube.com/shorts/ZGjsM5jeb2Q) DWI With Her Kids#courtroomdrama #judges | Court Of Justice | 30,000 | 1.6 | 38.75 | 1 | 0.0 | 0 | 38.47 | 38.47 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 10 | [DzIwDjuBiKE](https://www.youtube.com/shorts/DzIwDjuBiKE) Father of 4 Faces 15 Years 😱#courtroomdr | Court Of Justice | 29,000 | 1.5 | 40.82 | 2 | 0.24 | 1 | 20.36 | 4.93 | 15.15 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 11 | [MnrV2gWNTNs](https://www.youtube.com/shorts/MnrV2gWNTNs) Using Meth While Pregnant😱🤰 #courtroomdr | Court Of Justice | 28,000 | 1.5 | 46.28 | 1 | 0.0 | 0 | 46.13 | 46.13 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 12 | [-hl-lXkaAAI](https://www.youtube.com/shorts/-hl-lXkaAAI) DWI Mother With Kids #courtroomdrama #ju | Court Of Justice | 27,000 | 1.4 | 47.58 | 1 | 0.0 | 0 | 47.27 | 47.27 | 0 | yes | boyd statement | sentence/consequence |  |
| 13 | [GbrJQJzsNZs](https://www.youtube.com/shorts/GbrJQJzsNZs) Trust Is Everything 💯 #courtroomdrama #j | Court Of Justice | 26,000 | 1.4 | 36.11 | 1 | 0.0 | 0 | 36.01 | 36.01 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 14 | [IzqoiTKbOCk](https://www.youtube.com/shorts/IzqoiTKbOCk) Attorney Asks Judge Boyd Whether Court D | SUSBITCHIOUS (@Bex | 26,000 | 33.1 | 60.0 | 1 | 0.0 | 0 | 59.8 | 59.8 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 15 | [575ATfDvmm4](https://www.youtube.com/shorts/575ATfDvmm4) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 25,000 | 1.3 | 39.08 | 2 | 0.26 | 1 | 18.77 | 6.3 | 42.67 | yes | boyd statement | sentence/consequence | boyd aside 1 |
| 16 | [KelDsMgDAiI](https://www.youtube.com/shorts/KelDsMgDAiI) Probation Failed #courtroomdrama #judgeb | Court Of Justice | 25,000 | 1.3 | 43.86 | 1 | 0.0 | 0 | 43.69 | 43.69 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 17 | [1uG3m5Et8PM](https://www.youtube.com/shorts/1uG3m5Et8PM) Judge Boyd Gives No Mercy: Only 2 Choice | Trial & Truth | 24,000 | 8.4 | 40.19 | 1 | 0.0 | 0 | 39.79 | 39.79 | 0 | yes | boyd statement | sentence/consequence |  |
| 18 | [AJYat8S0ROc](https://www.youtube.com/shorts/AJYat8S0ROc) Slapped for Not Eating #courtroomdrama # | Court Of Justice | 24,000 | 1.3 | 43.47 | 1 | 0.0 | 0 | 42.76 | 42.76 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 19 | [bOUDst5dhTQ](https://www.youtube.com/shorts/bOUDst5dhTQ) Grief or Guilt? #courtroomdrama #judgest | Court Of Justice | 23,000 | 1.2 | 37.36 | 1 | 0.0 | 0 | 36.86 | 36.86 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 20 | [M_caUusrpUo](https://www.youtube.com/shorts/M_caUusrpUo) Priceless Life… Or Prison?#courtroomdram | Court Of Justice | 22,000 | 1.2 | 25.03 | 1 | 0.0 | 0 | 24.55 | 24.55 | 0 | yes | boyd question | sentence/consequence |  |
| 21 | [g8JxAA-wZmM](https://www.youtube.com/shorts/g8JxAA-wZmM) Judge Boyd Advice #courtroomdrama #judge | Court Clash | 22,000 | 4.2 | 26.42 | 1 | 0.0 | 0 | 26.37 | 26.37 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 22 | [exce5mEcnFc](https://www.youtube.com/shorts/exce5mEcnFc) Judge Boyd Advices#courtroomdrama #judge | Court Of Justice | 21,000 | 1.1 | 40.61 | 1 | 0.0 | 0 | 40.43 | 40.43 | 0 | yes | boyd statement | sentence/consequence |  |
| 23 | [ND8sBIZZ1QU](https://www.youtube.com/shorts/ND8sBIZZ1QU) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 20,000 | 1.1 | 34.78 | 2 | 0.29 | 1 | 17.28 | 12.47 | 14.3 | yes | boyd statement | sentence/consequence | crosstalk/mixed 1 |
| 24 | [t0tbq547B0c](https://www.youtube.com/shorts/t0tbq547B0c) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 19,000 | 13.6 | 57.96 | 16 | 2.59 | 7 | 1.8 | 0.35 | 15.97 | yes | boyd statement | burn/statement (Boyd) | boyd aside 9, repeat 1, crosstalk/mixed 2, pause 2, filler 1 |
| 25 | [U9merv3LlR8](https://www.youtube.com/shorts/U9merv3LlR8) USA Taxpayers Are Tired Says Judge Boyd  | Boyd's Court | 17,000 | 10.0 | 56.7 | 1 | 0.0 | 0 | 56.63 | 56.63 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 26 | [OFzaFBnU3O8](https://www.youtube.com/shorts/OFzaFBnU3O8) "You Deserve That Bench! — Heartfelt Pra | Trial & Truth | 11,000 | 3.9 | 48.18 | 1 | 0.0 | 0 | 48.09 | 48.09 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 27 | [b2AXQFojG48](https://www.youtube.com/shorts/b2AXQFojG48) Judge Boyd Blames Attorneys!  Gets SNAPP | SUSBITCHIOUS (@Bex | 10,000 | 12.7 | 45.88 | 1 | 0.0 | 0 | 45.68 | 45.68 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 28 | [hiOr3mDzLcI](https://www.youtube.com/shorts/hiOr3mDzLcI) Attorney Grills Judge Boyd - Is This Cou | SUSBITCHIOUS (@Bex | 8,900 | 11.3 | 60.84 | 1 | 0.0 | 0 | 60.26 | 60.26 | 0 | yes | boyd statement | sentence/consequence |  |
| 29 | [p5lO6rqJ4Dg](https://www.youtube.com/shorts/p5lO6rqJ4Dg) He Contacted His Victim From Jail. Big M | Boyd's Court | 6,800 | 4.0 | 55.15 | 2 | 0.18 | 1 | 23.18 | 15.54 | 40.37 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 30 | [etmdVpWiCGc](https://www.youtube.com/shorts/etmdVpWiCGc) Judge Boyd Defense Attorney’s Argument T | Just Scrapping | 4,900 | 7.5 | 97.97 | 21 | 2.04 | 4 | 4.41 | 0.44 | 69.83 | NO | unknown speaker | statement (speaker unknown) | reorder 1, boyd aside 3, filler 4, pause 2, crosstalk/mixed 10 |
| 31 | [vhKwcUMWlKE](https://www.youtube.com/shorts/vhKwcUMWlKE) Judge Boyd's Final Words to 20-Year-Old  | Final verdict file | 3,900 | 4.0 | 60.05 | 1 | 0.0 | 0 | 60.0 | 60.0 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 32 | [LVP58lQqooo](https://www.youtube.com/shorts/LVP58lQqooo) Judge Boyd - Therapeutic Community Benef | SUSBITCHIOUS (@Bex | 3,600 | 4.6 | 47.72 | 2 | 0.21 | 1 | 23.15 | 19.27 | 0.7 | yes | boyd statement | burn/statement (Boyd) | crosstalk/mixed 1 |
| 33 | [gN1SOFiF1nU](https://www.youtube.com/shorts/gN1SOFiF1nU) Judge Boyd: Final Sentence, Less Jail, M | SUSBITCHIOUS (@Bex | 3,400 | 4.3 | 48.0 | 9 | 1.67 | 3 | 2.24 | 0.71 | 9.75 | yes | unknown speaker | burn/statement (Boyd) | pause 3, crosstalk/mixed 1, boyd aside 4 |
| 34 | [0TCmpeMaXKU](https://www.youtube.com/shorts/0TCmpeMaXKU) Judge Boyd slams wheelchair defendant fo | SUSBITCHIOUS (@Bex | 3,100 | 3.9 | 146.29 | 13 | 0.82 | 4 | 5.0 | 0.9 | 274.71 | yes | boyd statement | statement (speaker unknown) | clerk/procedure 1, boyd aside 2, second exchange skipped 3, repeat 1, crosstalk/mixed 2, pause 3 |

### Not aligned

- [LgeCpdGKyi4](https://www.youtube.com/shorts/LgeCpdGKyi4) (1,900,000 views, Courtroom Justice TV): only 4/652 shingles matched in D1KUxuqopi0
- [K9N31dlhllo](https://www.youtube.com/shorts/K9N31dlhllo) (702,000 views, Courtroom Justice TV): only 1/158 shingles matched in KtUPVDARUMs
- [zEk0oI2oFC8](https://www.youtube.com/shorts/zEk0oI2oFC8) (610,000 views, Courtroom Justice TV): only 1/572 shingles matched in cxApCV_usBQ
- [AslG-k5LIBE](https://www.youtube.com/shorts/AslG-k5LIBE) (600,000 views, Courtroom Justice TV): only 4/497 shingles matched in VWwAwAm2WI4
- [9TgSYdSI_U8](https://www.youtube.com/shorts/9TgSYdSI_U8) (116,000 views, Court Of Justice): only 43% of the Short matched the source at sample level (pieces [14.211, 1.34] s) - the rest is non-source or processed audio
- [aBo1oIqRZA8](https://www.youtube.com/shorts/aBo1oIqRZA8) (88,000 views, Courtroom Justice TV): sped up x1.27 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.27, 12 pieces.
- [4cA-fJs-isU](https://www.youtube.com/shorts/4cA-fJs-isU) (23,000 views, Courtroom Justice TV): only 1% of the Short matched the source at sample level (pieces [0.336] s) - the rest is non-source or processed audio
- [K9L0wMRG4BQ](https://www.youtube.com/shorts/K9L0wMRG4BQ) (16,000 views, Courtroom Justice TV): only 13% of the Short matched the source at sample level (pieces [5.828, 1.779] s) - the rest is non-source or processed audio
- [1iHdUkM2-Lo](https://www.youtube.com/shorts/1iHdUkM2-Lo) (11,000 views, SUSBITCHIOUS (@BexarCountyJudge)): coarse matches (2 runs) not confirmed by the 48 kHz waveform (best piece explains 22% of the Short's energy, GCC sharpness 4.8; needs >= 25% and 2.5) - music bed, pitch/speed processing, or a different recording Word-level: speed x1.0, 10 pieces.
- [n0Ln2ataZF4](https://www.youtube.com/shorts/n0Ln2ataZF4) (11,000 views, Courtroom Justice TV): coarse matches (244 runs) not confirmed by the 48 kHz waveform (best piece explains 9% of the Short's energy, GCC sharpness 12.1; needs >= 25% and 2.5) - music bed, pitch/speed processing, or a different recording Word-level: speed x0.99, 0 pieces.
- [aJ-fvhadfrc](https://www.youtube.com/shorts/aJ-fvhadfrc) (10,000 views, Courtroom Justice TV): sped up x1.27 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.27, 12 pieces.

## Story edit, across Shorts (views-weighted median, IQR)

- Length (s): **36.0 (IQR 35.4..55.2; unweighted 43.1; n=34)**
- Pieces kept: **1 (IQR 1..2; unweighted 1; n=34)**
- Cuts per 10 s: **0.00 (IQR 0.00..0.18; unweighted 0.00; n=34)**
- Most cuts in any 10 s: **0 (IQR 0..1; unweighted 0; n=34)**
- Median piece (s): **34.2 (IQR 25.7..35.0; unweighted 36.4; n=34)**
- Shortest piece (s): **34.24 (IQR 16.33..35.03; unweighted 36.44; n=34)**
- Source removed inside the span (s): **0.0 (IQR 0.0..45.0; unweighted 0.0; n=34)**
- Source span covered (s): **36 (IQR 35..90; unweighted 47; n=34)**
- Short continues after the last source piece (s): **0.57 (IQR 0.55..1.64; unweighted 0.08; n=34)**
- Head: first word starts after the in-point (ms): **-13 (IQR -30..-12; unweighted -18; n=34)**
- Opening in-point, s into Boyd's turn: **0.2 (IQR 0.2..0.3; unweighted 0.4; n=30)**
- Tail after the last word (ms, source audio): **-192 (IQR -257..-77; unweighted -3; n=34)**
- Opens on: boyd statement 29 (99% of views), unknown speaker 4 (0% of views), boyd question 1 (0% of views)
- Ends on: sentence/consequence 10 (69% of views), burn/statement (Boyd) 15 (29% of views), statement (speaker unknown) 9 (1% of views)
- Chronological: True 33 (100% of views), False 1 (0% of views)
- What the removed pieces were (count, seconds): boyd aside 22 (199 s), crosstalk/mixed 17 (66 s), pause 10 (9 s), filler 5 (5 s), second exchange skipped 4 (278 s), repeat 3 (10 s), clerk/procedure 1 (6 s), reorder 1 (0 s)

## Cut craft, per cut (views-weighted)

- Cuts measured: 63; junction pinned to <= 5 ms: 30 (the rest sit in silence where the switch cannot be pinned; their pause lengths are still exact).
- Out-point after the last word's acoustic end (ms; negative = clipped into the word): **613 (IQR -118..910; unweighted -12; n=63)**
- In-point before the next word's onset (ms; negative = starts inside the word): **262 (IQR -52..316; unweighted 22; n=63)**
- Pause heard at the join (ms): **1024 (IQR 809..1212; unweighted 127; n=63)**
- ...the source's own pause at the out-point (ms): **1430 (IQR 1349..1505; unweighted 524; n=25)**
- ...the source's own pause at the in-point (ms): **1700 (IQR 1670..1705; unweighted 494; n=33)**
- Audio fade-out (ms, 0 = hard): **0 (IQR 0..30; unweighted 0; n=62)**
- Audio fade-in (ms): **0 (IQR 0..0; unweighted 0; n=62)**
- Picture cut minus audio cut (ms; + = J-cut, audio first; picture detector UNVERIFIED on rival Shorts, see Picture editing): **-221 (IQR -386..-3; unweighted -9; n=59)**
- Out-point lands on: room tone/silence 12 (60% of views), voiced sound 38 (38% of views), breath/noise 13 (2% of views)
- In-point lands on: room tone/silence 27 (61% of views), voiced sound 29 (38% of views), breath/noise 7 (1% of views)
- Picture vs sound (unverified): L (picture leads) 27 (63% of views), sync 12 (33% of views), J (audio leads) 20 (3% of views), no picture cut found 4 (0% of views)
- Transition: sequential 47 (65% of views), inserted: non-source audio 12 (35% of views), inserted: inserted silence 3 (0% of views), crossfade 1 (0% of views)

### First in-point and last out-point of each Short (the edit every Short has)

- First frame before the first voiced sound (ms; negative = starts inside a word): **-13 (IQR -30..-12; unweighted -18; n=34)**
- Last sample after the last voiced sound (ms; negative = stops inside a word): **-192 (IQR -257..-77; unweighted -3; n=34)**
- Fade-in at the head (ms): **0 (IQR 0..0; unweighted 0; n=34)**
- Fade-out at the tail (ms): **0 (IQR 0..0; unweighted 0; n=34)**
- Head lands on: voiced sound 29, room tone/silence 3, breath/noise 2
- Tail lands on: voiced sound 19, breath/noise 8, room tone/silence 7

### Every interior cut

| Short | views | at s | removed s | label | out after word end ms | in before onset ms | join pause ms | fade out/in ms | curve | out lands on | in lands on | picture ms | pinned ms | removed words |
|---|---:|---:|---:|---|---:|---:|---:|---|---|---|---|---:|---:|---|
| mMiPmSnZfPk | 3,200,000 | 16.951 | 59.967 | second exchange skipped | 909.5 | 302.8 | 1212.3 | 0/0 | sequential | room tone/silence | room tone/silence | -384.3 | 2.8 | please e all |
| 39YfMzrEKzQ | 1,800,000 | 31.168 | 4.47 | repeat | -118.2 | -55.8 | 821.0 | 30/0 | inserted: non-source audio | voiced sound | voiced sound | -0.9 | 1.0 | guilty. The court |
| oAoZU0ptkTw | 69,000 | 14.676 | 25.546 | boyd aside | 406.9 | -310.6 | 481.9 | 0/120 | inserted: non-source audio | room tone/silence | voiced sound | -26.3 | 59.8 | okay all right so we're going to put this on the record so uh have you had a cha |
| DzIwDjuBiKE | 29,000 | 4.971 | 15.148 | boyd aside | -1104.4 | -17.0 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -21.5 | 0.0 | I know it's it go deeper than what it is 4 A.M it's real under a bunch of emotio |
| 575ATfDvmm4 | 25,000 | 31.309 | 42.675 | boyd aside | -312.1 | -33.5 | 708.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 374.5 | 26.0 | conditions she doesn't need a new tap does she her case expired November 9th of  |
| ND8sBIZZ1QU | 20,000 | 22.124 | 14.3 | crosstalk/mixed | -2.5 | 672.4 | 672.4 | 0/0 | sequential | voiced sound | room tone/silence | 325.9 | 29.8 | I would like to say difficult okay |
| t0tbq547B0c | 19,000 | 3.856 | 3.567 | boyd aside | 40.8 | -524.5 | 40.8 | 0/0 | sequential | breath/noise | voiced sound | -155.7 | 47.5 | attire what you no I did not I'm sorry what to be |
| t0tbq547B0c | 19,000 | 5.522 | 3.533 | boyd aside | -1142.9 | -1552.4 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -155.6 | 1.0 | here's the thing and your coun will tell you I used |
| t0tbq547B0c | 19,000 | 6.960 | 0.3 | boyd aside | 36.3 | 55.7 | 92.0 | 0/120 | sequential | room tone/silence | room tone/silence | 73.1 | 7.2 | I used |
| t0tbq547B0c | 19,000 | 9.689 | 0.333 | boyd aside | 41.1 | 21.5 | 62.6 | 0/0 | sequential | breath/noise | room tone/silence | -89.0 | 58.0 | but then |
| t0tbq547B0c | 19,000 | 12.460 | 0.755 | boyd aside | -112.9 | -84.3 | 455.0 | 0/30 | inserted: non-source audio | voiced sound | voiced sound | -26.4 | 11.0 | days |
| t0tbq547B0c | 19,000 | 13.262 | 1.12 | boyd aside | -37.2 | 38.4 | 125.4 | 0/0 | inserted: non-source audio | voiced sound | breath/noise | 271.0 | 59.8 | so for |
| t0tbq547B0c | 19,000 | 13.990 | 0.3 | boyd aside | 24.5 | 92.5 | 117.0 | 0/0 | sequential | breath/noise | room tone/silence | -456.4 | 59.8 | I don't |
| t0tbq547B0c | 19,000 | 18.696 | 1.533 | repeat | 155.0 | -252.3 | 155.0 | 0/0 | sequential | room tone/silence | voiced sound | -396.2 | 1.8 | if you come to |
| t0tbq547B0c | 19,000 | 24.027 | 1.291 | crosstalk/mixed | -197.5 | -8.4 | 291.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 72.6 | 46.0 | jeans |
| t0tbq547B0c | 19,000 | 24.724 | 0.3 | pause | -12.0 | 28.1 | 28.1 | 0/0 | sequential | voiced sound | breath/noise | -57.1 | 59.8 |  |
| t0tbq547B0c | 19,000 | 25.322 | 1.4 | boyd aside | 10.4 | -30.4 | 10.4 | 0/0 | sequential | breath/noise | voiced sound | -22.3 | 42.8 | shirt that's |
| t0tbq547B0c | 19,000 | 26.356 | 0.267 | boyd aside | -12.3 | 25.6 | 25.6 | 0/0 | sequential | voiced sound | breath/noise | 11.1 | 59.8 | because |
| t0tbq547B0c | 19,000 | 27.956 | 0.5 | pause | -53.6 | 55.6 | 55.6 | 0/0 | sequential | voiced sound | room tone/silence | -155.6 | 59.8 |  |
| t0tbq547B0c | 19,000 | 29.890 | 0.3 | crosstalk/mixed | 56.5 | 137.5 | 194.0 | 0/0 | sequential | room tone/silence | room tone/silence | 10.3 | 59.8 | that |
| t0tbq547B0c | 19,000 | 33.256 | 0.467 | filler | 32.6 | 48.7 | 81.3 | 0/0 | sequential | room tone/silence | room tone/silence | -55.8 | 59.8 | you |
| p5lO6rqJ4Dg | 6,800 | 30.869 | 40.367 | boyd aside | -116.9 | -1144.8 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -29.5 | 0.0 | ma' is there anything that you do not understand all right and does is your mom  |
| etmdVpWiCGc | 4,900 | 0.972 | -36.324 | reorder | -834.6 | -43.1 | 0.0 | 60/5 | sequential | voiced sound | voiced sound | -70.6 | 0.8 |  |
| etmdVpWiCGc | 4,900 | 9.913 | 5.033 | boyd aside | 12.5 | -5.7 | 12.5 | 30/2 | sequential | breath/noise | voiced sound | -36.4 | 1.0 | >> That is the recommendation, your honor. Um, |
| etmdVpWiCGc | 4,900 | 10.356 | 0.88 | filler | 45.7 | 123.3 | 169.0 | 80/120 | sequential | breath/noise | room tone/silence | -479.4 | 1.5 | and |
| etmdVpWiCGc | 4,900 | 23.140 | 7.328 | boyd aside | -977.8 | -81.7 | 0.0 | 60/0 | sequential | voiced sound | voiced sound | -50.7 | 0.0 | upon the charge that they weren't other children. Um, I just want the court to k |
| etmdVpWiCGc | 4,900 | 27.549 | 0.72 | pause | -44.8 | 82.7 | 82.7 | 0/0 | sequential | voiced sound | room tone/silence | 12.0 | 6.0 |  |
| etmdVpWiCGc | 4,900 | 29.589 | 1.0 | pause | -95.8 | 166.8 | 166.8 | 0/0 | sequential | voiced sound | room tone/silence | 74.1 | 1.0 |  |
| etmdVpWiCGc | 4,900 | 31.368 | 4.26 | boyd aside | 3.0 | 398.0 | 401.0 | 50/120 | sequential | voiced sound | breath/noise | 364.1 | 0.8 | >> Why? |
| etmdVpWiCGc | 4,900 | 35.229 | 2.18 | crosstalk/mixed | -117.8 | 39.8 | 39.8 | 0/0 | sequential | voiced sound | room tone/silence | 39.7 | 2.5 | uh >> Spoke |
| etmdVpWiCGc | 4,900 | 39.695 | 1.444 | crosstalk/mixed | 1.3 | -161.0 | 1.3 | 0/0 | sequential | voiced sound | voiced sound | -22.0 | 0.0 | here. She |
| etmdVpWiCGc | 4,900 | 42.925 | 0.5 | crosstalk/mixed | 64.3 | -171.3 | 64.3 | 0/0 | sequential | breath/noise | voiced sound | None | 2.8 | there |
| etmdVpWiCGc | 4,900 | 52.285 | 0.68 | crosstalk/mixed | -7.8 | 31.8 | 31.8 | 0/0 | sequential | voiced sound | room tone/silence | 0.5 | 36.5 | problem |
| etmdVpWiCGc | 4,900 | 56.826 | 6.064 | crosstalk/mixed | -439.0 | -82.0 | 0.0 | 0/25 | sequential | voiced sound | voiced sound | -35.9 | 0.2 | and the his father was healthy but his father also works so |
| etmdVpWiCGc | 4,900 | 59.911 | 0.66 | crosstalk/mixed | 280.6 | 213.4 | 494.0 | 120/120 | sequential | room tone/silence | room tone/silence | 49.3 | 1.0 | b you |
| etmdVpWiCGc | 4,900 | 65.935 | 32.013 | crosstalk/mixed | -850.1 | -122.2 | 0.0 | 0/0 | sequential | breath/noise | voiced sound | -35.7 | 0.0 | and um one of the times was his father went to church and uh did not take the yo |
| etmdVpWiCGc | 4,900 | 72.968 | 0.9 | crosstalk/mixed | 48.2 | -331.2 | 48.2 | 0/0 | sequential | breath/noise | voiced sound | 38.4 | 0.0 | se sex |
| etmdVpWiCGc | 4,900 | 73.568 | 1.28 | filler | -378.8 | 95.8 | 95.8 | 0/0 | sequential | voiced sound | room tone/silence | 39.0 | 1.0 | uh |
| etmdVpWiCGc | 4,900 | 82.208 | 0.68 | filler | -132.8 | 223.8 | 223.8 | 0/0 | sequential | voiced sound | room tone/silence | 40.9 | 0.0 | and |
| etmdVpWiCGc | 4,900 | 89.168 | 1.566 | crosstalk/mixed | -98.7 | 7.9 | 513.9 | 0/0 | inserted: non-source audio | voiced sound | breath/noise | 21.1 | 37.5 | clear um my |
| etmdVpWiCGc | 4,900 | 94.668 | 0.6 | crosstalk/mixed | -21.8 | -207.2 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | None | 0.0 | this |
| etmdVpWiCGc | 4,900 | 95.787 | 2.044 | filler | -107.2 | -650.7 | 344.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 41.7 | 40.8 | uh |
| LVP58lQqooo | 3,600 | 20.623 | 0.7 | crosstalk/mixed | 7.7 | 543.3 | 551.0 | None/None | crossfade | breath/noise | room tone/silence | 419.4 | 6.2 | ah |
| gN1SOFiF1nU | 3,400 | 1.990 | 1.267 | pause | -32.0 | 194.0 | 481.0 | 0/0 | inserted: non-source audio | voiced sound | room tone/silence | -23.4 | 5.8 |  |
| gN1SOFiF1nU | 3,400 | 3.357 | 0.68 | crosstalk/mixed | -310.8 | 41.8 | 41.8 | 0/0 | sequential | voiced sound | room tone/silence | -124.0 | 50.0 | ask |
| gN1SOFiF1nU | 3,400 | 10.650 | 2.868 | boyd aside | -59.1 | -37.5 | 367.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 150.0 | 59.8 | it. >> All |
| gN1SOFiF1nU | 3,400 | 21.777 | 0.68 | boyd aside | -4.9 | 132.9 | 132.9 | 0/0 | sequential | voiced sound | room tone/silence | -77.2 | 20.2 | Give |
| gN1SOFiF1nU | 3,400 | 33.388 | 0.971 | boyd aside | -147.3 | -63.1 | 691.0 | 0/0 | inserted: non-source audio | voiced sound | breath/noise | -154.4 | 52.2 | be uh restitution |
| gN1SOFiF1nU | 3,400 | 41.394 | 1.341 | boyd aside | -978.4 | -7.1 | 701.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 339.7 | 33.5 | Aldrego and |
| gN1SOFiF1nU | 3,400 | 43.542 | 1.38 | pause | 22.2 | 246.8 | 269.0 | 30/120 | sequential | breath/noise | room tone/silence | -8.9 | 8.0 |  |
| gN1SOFiF1nU | 3,400 | 44.254 | 0.56 | pause | 5.9 | 209.1 | 215.0 | 120/120 | sequential | breath/noise | breath/noise | None | 2.8 |  |
| 0TCmpeMaXKU | 3,100 | 6.473 | 6.04 | clerk/procedure | 278.4 | -286.4 | 278.4 | 0/0 | sequential | room tone/silence | voiced sound | -6.8 | 3.2 | I have parties announce for the record? Florida for the state. >> Donald Wilson  |
| 0TCmpeMaXKU | 3,100 | 10.081 | 38.565 | boyd aside | 514.2 | 0.6 | 619.8 | 0/0 | inserted: inserted silence | room tone/silence | voiced sound | 18.7 | 59.8 | >> Council, have you received all discovery? Did you review it with your client? |
| 0TCmpeMaXKU | 3,100 | 23.388 | 69.265 | second exchange skipped | 372.9 | 183.6 | 621.5 | 0/0 | inserted: inserted silence | room tone/silence | room tone/silence | 45.3 | 37.0 | you have a plea with the state, the court does not have to follow your plea. If  |
| 0TCmpeMaXKU | 3,100 | 24.413 | 3.8 | repeat | -13.6 | 97.6 | 97.6 | 0/0 | sequential | voiced sound | room tone/silence | None | 40.0 | punishment is be assessed at two years in the state jail facility. There's |
| 0TCmpeMaXKU | 3,100 | 26.853 | 2.48 | boyd aside | -1964.6 | -106.4 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -20.1 | 0.0 | recommends community supervision. They will |
| 0TCmpeMaXKU | 3,100 | 31.733 | 47.6 | second exchange skipped | 281.2 | 45.8 | 327.0 | 0/0 | sequential | room tone/silence | room tone/silence | 33.5 | 59.8 | you understand that to be the plea? >> Yes, your honor. >> Defense? >> Yes, your |
| 0TCmpeMaXKU | 3,100 | 36.733 | 101.24 | second exchange skipped | -10.6 | 126.6 | 126.6 | 0/0 | sequential | voiced sound | room tone/silence | -0.1 | 0.2 | >> State any evidence? >> Yes, sir. State states exhibit one in all. >> No objec |
| 0TCmpeMaXKU | 3,100 | 89.582 | 0.56 | crosstalk/mixed | -5.5 | 66.4 | 66.4 | 10/80 | sequential | voiced sound | room tone/silence | -14.8 | 1.2 | for |
| 0TCmpeMaXKU | 3,100 | 97.133 | 1.4 | crosstalk/mixed | -142.6 | -14.4 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | 0.0 | 0.0 | uh uh family |
| 0TCmpeMaXKU | 3,100 | 105.153 | 1.439 | pause | -20.6 | -3.5 | 139.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | 13.3 | 34.2 |  |
| 0TCmpeMaXKU | 3,100 | 142.857 | 1.18 | pause | 153.0 | 245.9 | 398.9 | 10/120 | sequential | breath/noise | room tone/silence | -23.6 | 1.5 |  |
| 0TCmpeMaXKU | 3,100 | 145.313 | 1.14 | pause | 292.4 | -138.4 | 292.4 | 0/0 | sequential | room tone/silence | voiced sound | -13.2 | 0.0 |  |

## Picture, captions, sound (per Short)

| Short | views | size/fps | zooms (t s, scale, vs word ms) | picture-only cuts | caption band % | caption events: card/highlight | card vs word onset ms (median) | words/card | end: after last word ms, freeze s | LUFS | TP dBFS | residual under speech dB | non-source regions |
|---|---:|---|---|---:|---|---|---:|---:|---|---:|---:|---:|---|
| WnBftaB_GGw | 6,300,000 | [720, 1280]/60 |  | 2 | [50, 80] | 6/78 | -63 | 4.0 | 777, None | -8.1 | 1.2 | -7.9 | 1 |
| mMiPmSnZfPk | 3,200,000 | [720, 1280]/30 | 24.77 ramp x0.947 bot -373.3; 25.23 step x0.951 bot -106.7; 54.47 ramp x1.051 bot  | 43 | [67, 87] | 105/3 | -33 | 0.0 | 2760, None | -12.2 | -0.9 | -8.3 | 1 |
| 39YfMzrEKzQ | 1,800,000 | [720, 1280]/60 | 5.15 step x1.043 top -860.0; 31.40 step x0.951 top 460.0; 32.92 step x1.045 top -63.3; 34.12 step x1.063 top 16.7; 36.18 step x0.924 top 3.3; 37.82 step x1.049 top -3.3 | 7 | [47, 50] | 38/7 | -17 | 3.0 | 1158, None | -9.2 | 1.1 | -8.6 | 1 |
| 9N0wPcdnybI | 73,000 | [720, 1280]/60 | 5.77 step x1.048 top 186.7; 7.47 step x0.928 top -33.3; 27.33 step x0.926 top 13.3; 27.80 step x0.95 top -40.0; 30.43 step x1.048 top -66.7; 30.70 step x1.041 top -40.0 | 4 | [47, 73] | 7/15 | -77 | 4.5 | 1911, None | -16.5 | -0.4 | -16.3 | 0 |
| oAoZU0ptkTw | 69,000 | [720, 1280]/60 | 18.22 step x0.778 top -183.3; 18.23 ramp x0.927 top -66.7; 18.62 step x0.925 top 16.7 | 2 | [80, 100] | 172/348 | 15 | 0.0 | 1443, None | -7.9 | 1.1 | -8.0 | 0 |
| 0L0qQKBvQrA | 44,000 | [720, 1280]/60 | 14.73 step x1.041 top -6.7 | 0 | [40, 53] | 119/477 | -13 | 0.0 | 597, None | -13.3 | 0.0 | -14.4 | 0 |
| TVUHDcsEEVE | 35,000 | [720, 1280]/60 |  | 0 | [0, 53] | 6/27 | -78 | 12.0 | 618, None | -9.3 | 0.2 | -12.1 | 0 |
| GZ2jOyXgtRQ | 34,000 | [720, 1280]/60 | 0.23 step x1.04 top 53.3 | 2 | [0, 50] | 15/21 | -63 | 4.5 | 728, None | -12.5 | 0.1 | -16.1 | 0 |
| ZGjsM5jeb2Q | 30,000 | [720, 1280]/60 |  | 6 | [43, 83] | 24/31 | -23 | 4.0 | 674, None | -9.0 | 0.6 | -9.2 | 0 |
| DzIwDjuBiKE | 29,000 | [720, 1280]/60 | 4.95 step x1.097 bot -10.0; 20.18 step x0.959 top 83.3; 37.95 step x0.939 top 450.0 | 6 | [0, 80] | 2/95 | -10 | None | 501, None | -11.6 | 0.1 | -26.7 | 0 |
| MnrV2gWNTNs | 28,000 | [720, 1280]/30 | 5.63 step x0.959 top -26.7; 10.97 ramp x0.942 top -33.3; 14.00 step x1.045 top -40.0; 31.00 ramp x1.061 top -200.0 | 7 | [0, 90] | 5/160 | -80 | 7.5 | 1177, None | -10.2 | 0.5 | -10.9 | 0 |
| -hl-lXkaAAI | 27,000 | [720, 1280]/60 |  | 0 | [43, 47] | 62/10 | -18 | 3.0 | 418, None | -13.7 | 0.0 | -14.2 | 0 |
| GbrJQJzsNZs | 26,000 | [720, 1280]/60 | 3.37 ramp x1.097 top -56.7; 3.47 step x1.05 top -73.3; 8.17 step x0.945 top -93.3; 10.87 step x0.92 top -93.3; 16.12 ramp x1.061 top 136.7; 16.23 ramp x1.094 top -46.7 | 11 | [0, 83] | 5/29 | -73 | 5.0 | 607, None | -12.2 | 0.1 | -16.3 | 0 |
| IzqoiTKbOCk | 26,000 | [720, 1280]/30 | 31.27 step x1.047 bot -13.3 | 7 | [30, 83] | 70/26 | 20 | 2.0 | 560, None | -17.7 | -1.7 | -9.1 | 0 |
| 575ATfDvmm4 | 25,000 | [720, 1280]/60 |  | 0 | [0, 47] | 13/20 | 55 | 4.0 | 1319, None | -7.4 | 1.2 | -9.1 | 1 |
| KelDsMgDAiI | 25,000 | [720, 1280]/60 |  | 0 | [43, 47] | 51/6 | -73 | 3.0 | 1042, None | -10.5 | 0.2 | -12.9 | 0 |
| 1uG3m5Et8PM | 24,000 | [718, 1280]/30 |  | 1 | [3, 93] | 0/40 | nan | None | 694, None | -20.1 | -5.7 | -16.4 | 0 |
| AJYat8S0ROc | 24,000 | [720, 1280]/60 |  | 0 | [43, 50] | 44/16 | -48 | 3.0 | 1118, None | -8.4 | 0.9 | -10.5 | 0 |
| bOUDst5dhTQ | 23,000 | [720, 1280]/60 |  | 32 | [43, 97] | 29/21 | -13 | 3.0 | 601, None | -7.8 | 0.3 | -10.7 | 1 |
| M_caUusrpUo | 22,000 | [720, 1280]/60 |  | 0 | [0, 83] | 3/130 | -7 | 1.5 | 931, None | -9.7 | 0.1 | -13.2 | 0 |
| g8JxAA-wZmM | 22,000 | [720, 1280]/30 | 25.93 ramp x1.073 bot 613.3 | 46 | [43, 80] | 56/123 | -23 | 1.0 | 644, None | -19.2 | -6.3 | -15.3 | 0 |
| exce5mEcnFc | 21,000 | [720, 1280]/60 |  | 31 | [0, 90] | 3/72 | 3 | 22.5 | 632, None | -9.4 | 0.1 | -13.2 | 0 |
| ND8sBIZZ1QU | 20,000 | [720, 1280]/60 |  | 3 | [43, 80] | 68/206 | 37 | 0.0 | 783, None | -11.3 | 0.2 | -18.3 | 0 |
| t0tbq547B0c | 19,000 | [720, 1280]/30 |  | 20 | [40, 77] | 9/13 | -33 | 12.0 | 21977, None | -12.0 | -1.6 | -8.9 | 7 |
| U9merv3LlR8 | 17,000 | [720, 1280]/30 |  | 0 | [13, 80] | 1/1 | 40 | None | 443, None | -19.7 | -4.8 | -16.1 | 0 |
| OFzaFBnU3O8 | 11,000 | [720, 1280]/30 | 30.86 step x1.041 top 84.2 | 5 | [47, 100] | 1/81 | -321 | None | 521, None | -19.6 | -6.1 | -18.2 | 0 |
| b2AXQFojG48 | 10,000 | [720, 1280]/30 | 1.80 step x1.088 bot -20.0; 31.17 step x0.858 bot -73.3; 40.17 step x0.622 bot -53.3 | 32 | [27, 83] | 88/27 | -20 | 0.5 | 603, None | -18.1 | -1.9 | -7.6 | 0 |
| hiOr3mDzLcI | 8,900 | [720, 1280]/30 | 10.03 step x1.043 bot 173.3; 13.80 step x0.961 bot 20.0 | 20 | [27, 83] | 83/20 | 0 | 1.0 | 1396, None | -14.6 | 0.5 | 4.2 | 1 |
| p5lO6rqJ4Dg | 6,800 | [720, 1280]/50 |  | 7 | [13, 83] | 2/30 | -10 | None | 8687, None | -13.0 | 0.1 | -19.6 | 1 |
| etmdVpWiCGc | 4,900 | [720, 1280]/30 | 31.73 step x1.085 top -108.3; 35.27 step x1.087 top -451.4; 37.00 step x0.936 bot 103.6; 43.28 step x1.046 bot 56.6; 55.26 step x0.944 bot -184.8; 56.79 step x1.073 bot -109.9 | 5 | [23, 100] | 27/31 | -80 | 2.0 | 905, None | -20.2 | -3.1 | -18.8 | 2 |
| vhKwcUMWlKE | 3,900 | [720, 1280]/60 | 2.93 step x1.046 top -126.7; 4.10 step x0.957 top 80.0; 5.20 step x1.051 top 100.0; 19.77 step x1.041 top 206.7; 26.40 step x0.96 top 80.0; 29.67 step x1.062 top -73.3 | 4 | [47, 53] | 67/131 | -33 | 3.0 | 467, None | -15.9 | -1.6 | -12.6 | 0 |
| LVP58lQqooo | 3,600 | [480, 854]/30 |  | 13 | [20, 77] | 225/0 | 8 | 0.0 | 317, None | -11.6 | 0.0 | -17.1 | 1 |
| gN1SOFiF1nU | 3,400 | [720, 1280]/30 | 20.33 step x1.047 bot -66.7 | 17 | [17, 90] | 6/0 | 20 | 7.0 | 676, None | -19.0 | -2.6 | -11.1 | 4 |
| 0TCmpeMaXKU | 3,100 | [720, 1280]/30 | 5.60 step x0.804 bot 180.0; 8.47 step x1.355 bot 166.7; 16.63 step x1.056 bot 153.3; 26.83 step x1.043 bot -6.7; 61.10 step x0.924 bot -100.0; 74.23 ramp x0.946 top -66.7 | 10 | [3, 83] | 36/0 | -23 | 2.0 | 206, None | -22.5 | -7.5 | -26.5 | 0 |

- Zoom lands vs nearest word onset (ms, negative = before the word): **-58 (IQR -154..16; unweighted -12; n=70)**
- Caption card appears vs its word's onset (ms, negative = early): **-27 (IQR -107..93; unweighted -13; n=1371)**
- Integrated loudness (LUFS): **-8.4 (IQR -12.2..-8.1; unweighted -12.2; n=34)**

## Against our editor's rules

| Our rule | What the aligned winners do (views-weighted) | Verdict |
|---|---|---|
| 45-59 s (SPEC §4, output.short) | 10/34 Shorts inside (28% of views); median 36.0 s | BROKEN by winners |
| max 2 cuts / 10 s (pacing guard) | 30/34 comply (100% of views) | keep |
| no stretch < 1.8 s (one allowed) | 31/34 comply (100% of views) | keep |
| chronological only | 33/34 chronological (100% of views) | keep |
| end on the sentence / consequence | 10/34 (69% of views) | keep |
| tail pad 180 ms after a line's last word | out-point 613 ms after the word end | compare |
| head pad 50 ms before a line's first word | in-point 262 ms before the onset | compare |
| pauses > 1.2 s cut to 0.3 s a side (<= 0.6 s heard) | pause heard at a join 1024 ms | compare |
| 15 ms fade out + in at every join | fade-out 0 ms, fade-in 0 ms | compare |
| picture and sound cut together | picture minus audio -221 ms; kinds {'sync': {'n': 12, 'view_share': 0.33384516497643196}, 'J (audio leads)': {'n': 20, 'view_share': 0.02960291386944722}, 'no picture cut found': {'n': 4, 'view_share': 0.0029102985287816027}, 'L (picture leads)': {'n': 27, 'view_share': 0.6336416226253392}} | compare |
| final tail 0.5 s then end card | video ends -192 ms after the last word (source audio); Short runs 0.5655566097406705 s past the last piece | compare |
| head pad 50 ms / final tail 0.5 s at the Short's ends | head -13 ms, tail -192 ms (negative = inside the word) | compare |

## Picture editing (top 10 Shorts by views)

Frames before|after every picture change: `research/rival_shorts/picture/<id>/cut_<ms>.jpg`; all rows in `research/rival_shorts/picture/picture_study.json`. Faces: YuNet + SFace against Boyd's reference (tools/identity.py); speaker: Boyd's voice reference on the source words. No human has checked these labels yet - look at the thumbnails before trusting a count.

**Detector check first.** Picture-change detection (one-frame decorrelation of the text-masked frame, per half) found 5/6 known picture changes on our own render (false positives at [12.067]) and 1/5 on the synthetic Short (false positives []). Jump cuts inside one static camera change the frame by < 1 %, the same order as a caption card appearing, so **picture-only cut counts below are NOT reliable measurements**; the thumbnails are there to be looked at. The interim report's '4-132 picture-only cuts per Short' came from an older diff detector and were caption highlights and hand motion (checked by eye on WnBftaB_GGw and mMiPmSnZfPk: static 2-up, captions changing). Punch-in zooms ARE reliable: 3/3 on our render at the right frame and scale (1.078-1.098 vs 1.08 configured), 1/1 on the synthetic (1.152 vs 1.15). The fix for cuts is to compare every Short frame with the source frame the audio alignment says it should show (needs the source video sections) - next step.

| Short | views | dur s | picture changes (unverified) | with audio cut | shots: median s (IQR) | layouts after a change | shown vs speaking | timing | zooms in/out |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [WnBftaB_GGw](https://www.youtube.com/shorts/WnBftaB_GGw) | 6,300,000 | 35.5 | 2 | 0 | 11.8 (6.7..17.0) | 2-up stack 2 | both shown 2 | mid-word 1, in a pause 1 | 0/0 |
| [mMiPmSnZfPk](https://www.youtube.com/shorts/mMiPmSnZfPk) | 3,200,000 | 55.4 | 45 | 2 | 0.8 (0.4..1.7) | 2-up stack 45 | both shown 45 | mid-word 20, on a word onset 18, turn change 3 | 1/2 |
| [39YfMzrEKzQ](https://www.youtube.com/shorts/39YfMzrEKzQ) | 1,800,000 | 39.4 | 7 | 0 | 1.7 (1.0..2.0) | 2-up stack 7 | both shown 7 | mid-word 4, on a word onset 2, between words (no pause) 1 | 4/3 |
| [9TgSYdSI_U8](https://www.youtube.com/shorts/9TgSYdSI_U8) | 116,000 | 35.9 | 1 | 0 | 17.9 (17.2..18.7) | 2-up stack 1 | both shown 1 | on a word onset 1 | 1/0 |
| [9N0wPcdnybI](https://www.youtube.com/shorts/9N0wPcdnybI) | 73,000 | 39.5 | 4 | 0 | 1.0 (0.1..15.1) | 2-up stack 4 | both shown 4 | between words (no pause) 3, on a word onset 1 | 3/4 |
| [oAoZU0ptkTw](https://www.youtube.com/shorts/oAoZU0ptkTw) | 69,000 | 26.7 | 4 | 2 | 5.1 (4.8..7.0) | 2-up stack 4 | both shown 3, speaker unknown 1 | mid-word 2, on a word onset 2 | 0/3 |
| [0L0qQKBvQrA](https://www.youtube.com/shorts/0L0qQKBvQrA) | 44,000 | 34.2 | 0 | 0 | 34.2 (34.2..34.2) |  |  |  | 1/0 |
| [TVUHDcsEEVE](https://www.youtube.com/shorts/TVUHDcsEEVE) | 35,000 | 42.8 | 0 | 0 | 42.8 (42.8..42.8) |  |  |  | 0/0 |
| [GZ2jOyXgtRQ](https://www.youtube.com/shorts/GZ2jOyXgtRQ) | 34,000 | 39.3 | 2 | 0 | 9.9 (6.4..18.2) | 2-up stack 2 | both shown 2 | on a word onset 1, turn change 1 | 1/0 |
| [ZGjsM5jeb2Q](https://www.youtube.com/shorts/ZGjsM5jeb2Q) | 30,000 | 38.8 | 6 | 0 | 1.3 (0.4..6.6) | 2-up stack 6 | both shown 5, listener shown 1 | mid-word 2, on a word onset 2, between words (no pause) 2 | 0/0 |

- Shot length between picture changes (s): **1.2 (IQR 0.6..2.0; unweighted 1.3; n=81)**
- Picture-only changes happen: mid-word 26 (44% of views), on a word onset 26 (38% of views), in a pause 4 (10% of views), turn change 4 (6% of views), between words (no pause) 7 (3% of views)
- After the change the frame shows: both shown 66, listener shown 1
- Layout before -> after: 2-up stack -> 2-up stack 67
- Picture change vs the nearest word onset (ms): median 60, IQR -60..197 (n=63)
- Zooms: 23 in 7/10 Shorts; in 11, out 12; scale median 0.951; steps 20, ramps 3; zoom-in lands vs word onset median -7 ms; on a key-word guess 6/11; tile shows the speaker 7/11.

## Patterns: ADOPT / REJECT / BEAT

Nathan, 2026-09-28: *"i dont want you anchoring anything especially if its retarded youre sopposed to mog still"*. These are hypotheses from the rivals' hits, not rules; each says what we do instead.

| Area | Pattern | Evidence (aligned Shorts) | Verdict | What we do |
|---|---|---|---|---|
| Story | One continuous stretch of the stream, no interior cut | 22/34 Shorts, 57% of views | **ADOPT** | The exchange plays uninterrupted, so it reads as real. Default to one continuous stretch; cut inside it only to drop dead air or paperwork, never to chop the argument. |
| Story | Length | views-weighted median 36.0 s (IQR 35.4..55.2); 10/34 inside 45-59 s | **ADOPT (as a range, not a target)** | Let the exchange set the length: start on the press, stop on the consequence. The forced 45-59 s window is gone (spec). |
| Story | Ends on the sentence / consequence | 10/34 Shorts, 69% of views | **ADOPT** | The biggest hit ends on: sentence/consequence. The consequence is the payoff; ending there is not a rival quirk. |
| Story | Chronological | 33/34 | **ADOPT** | No teasers or reordering among the winners measured. |
| Cut craft | First frame starts inside a word | 27/34 start inside voiced sound (median -18 ms) | **REJECT** | A clipped first syllable is sloppiness. BEAT: first frame 30-80 ms before the first onset, no fade (they use none either). |
| Cut craft | Last sample inside a word | 19/34 end inside voiced sound (median -3 ms) | **REJECT** | BEAT: let the last word ring out 150-300 ms, then the end card - never cut the consequence line's last syllable. |
| Sound | Loudness / clipping | median -12.2 LUFS, true peak median 0.1 dBFS, 18/34 over 0 dBFS; ours -14.6 LUFS / -1.9 dBTP | **BEAT** | Being louder than our -14.6 LUFS is plausibly part of the scroll-stop, clipping is not: master near -10 LUFS with a true-peak limiter at -1 dBTP. |
| Packaging | Hashtag-stuffed titles | 24/34 titles carry 3+ hashtags | **REJECT** | Spam titles; packaging stays under SPEC §5. |
| Picture | Picture-only cuts over continuous audio | NOT MEASURED reliably on rival Shorts (caption cards and motion trigger the detector; see the detector check). The frames checked by eye on the two biggest Shorts show a static 2-up with changing captions | **UNDECIDED** | Measure by source-frame matching before deciding anything. |
| Picture | Punch-ins (step zoom, then back out) | 11 zoom-ins in 6/10 Shorts; scale median 1.048; 10 instant steps; on Boyd's tile 10/11; lands vs nearest word onset median -7 ms, |<=70 ms| 7/11 | **ADOPT the timing, BEAT the choice** | Instant punch on a word onset (+-1 frame), on the speaking tile. Rivals punch on any word; we punch on the line's key word (the number, the sentence, the burn) and only there. |

## Precision and limits

- Offsets are sample-accurate (GCC-PHAT at 48 kHz, parabolic sub-sample peak; per-piece spread reported as `offset_spread_ms`). Cut junctions come from a parametric fit (fade-out ending at J, fade-in starting at J, or an overlapping crossfade) on the residual against both source pieces; `ambiguity_ms` is the range of J within 2 % of the best fit. A cut inside digital silence has no evidence of where it is; its pause length is still exact.
- Picture cuts are frame-quantised (1 frame = 33 ms at 30 fps); a J/L offset under half a frame is reported as sync.
- Caption events come from a bright/saturated text mask in the caption band, no OCR; 'card' = most of the text changed, 'highlight' = mostly coloured pixels moved.
- Speakers come from Boyd's voice reference (ECAPA, src/boydclips/diarize.py); 'other' lumps defendant, lawyers and clerk. Removal labels use words + speaker + keywords, not a human read.
- A Short cut from a stream that is not in our 1,700+ local transcripts cannot be aligned; it is listed under 'Not aligned' with the reason.
