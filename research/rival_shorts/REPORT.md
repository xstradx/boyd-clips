# Rival Shorts, reverse-edited against the source stream

Generated 2026-09-29 11:37 by `python tools/reverse_edit.py report` (spec/REVERSE_EDIT.md, pilot stage 1).

- Candidates listed: 900 Shorts on 9 rival channels (284 with Boyd in the title). Analyzed: 192. Aligned to the source: **140**.
- Views weight every statistic below (a Short with 6.3 M views counts 6.3 M times); the unweighted value is shown beside it so one giant does not hide the rest. `views_rel` = views / that channel's median Short.

## Headline (computed)

- **82/140 aligned Shorts (57% of their views) are ONE continuous piece of the stream** - no interior cut at all.
- Length: views-weighted median 35.7 s; 37/140 fall inside our 45-59 s window.
- First frame vs the first voiced sound: median -70 ms (106/140 start INSIDE sound); last sample vs the last voiced sound: median -8 ms (85/140 end inside sound). No head/tail fades: 131/140 hard in, 128/140 hard out.
- Loudness: median -12.4 LUFS integrated, true peak median 0.0 dBFS (66/140 clip above 0 dBFS). Ours (control render): -14.6 LUFS, TP -1.9 dBFS.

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
| 23 | [09p46U-2MkI](https://www.youtube.com/shorts/09p46U-2MkI) She Fired in Family Fight#courtroomdrama | Court Of Justice | 20,000 | 1.1 | 32.62 | 1 | 0.0 | 0 | 31.94 | 31.94 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 24 | [7iA9Xsk0Nsw](https://www.youtube.com/shorts/7iA9Xsk0Nsw) Reality Hits Hard#courtroomdrama #judges | Court Of Justice | 20,000 | 1.1 | 42.21 | 1 | 0.0 | 0 | 41.82 | 41.82 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 25 | [ND8sBIZZ1QU](https://www.youtube.com/shorts/ND8sBIZZ1QU) Prison or Probation? #courtroomdrama #ju | Court Of Justice | 20,000 | 1.1 | 34.78 | 2 | 0.29 | 1 | 17.28 | 12.47 | 14.3 | yes | boyd statement | sentence/consequence | crosstalk/mixed 1 |
| 26 | [Cm66gfQ9r-M](https://www.youtube.com/shorts/Cm66gfQ9r-M) No More Lies❌😱 #courtroomdrama #judgeste | Court Of Justice | 19,000 | 1.0 | 53.57 | 1 | 0.0 | 0 | 53.32 | 53.32 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 27 | [ejmjkTZZtcM](https://www.youtube.com/shorts/ejmjkTZZtcM) Life IMPRISONMENT-Judge Boyd #judgesteph | Court Clash | 19,000 | 3.6 | 109.71 | 3 | 0.18 | 1 | 35.74 | 34.23 | 176.23 | yes | unknown speaker | sentence/consequence | second exchange skipped 1, boyd aside 1 |
| 28 | [t0tbq547B0c](https://www.youtube.com/shorts/t0tbq547B0c) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 19,000 | 13.6 | 57.96 | 16 | 2.59 | 7 | 1.8 | 0.35 | 15.97 | yes | boyd statement | burn/statement (Boyd) | boyd aside 9, repeat 1, crosstalk/mixed 2, pause 2, filler 1 |
| 29 | [wWh9fZYOUzo](https://www.youtube.com/shorts/wWh9fZYOUzo) Prison or Probation?#courtroomdrama #jud | Court Of Justice | 19,000 | 1.0 | 38.22 | 2 | 0.26 | 1 | 19.06 | 5.87 | 17.27 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 30 | [3CFqtWXIlxc](https://www.youtube.com/shorts/3CFqtWXIlxc) Toddler in Danger#courtroomdrama #judges | Court Of Justice | 18,000 | 0.9 | 41.8 | 2 | 0.24 | 1 | 20.74 | 9.03 | 34.72 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 31 | [7kgvSP55xFE](https://www.youtube.com/shorts/7kgvSP55xFE) Smoking With One Year Old😱 #courtroomdra | Court Of Justice | 18,000 | 0.9 | 41.4 | 1 | 0.0 | 0 | 41.18 | 41.18 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 32 | [FtpRMBESVOQ](https://www.youtube.com/shorts/FtpRMBESVOQ) 6 Cases One Victim #courtroomdrama #judg | Court Of Justice | 18,000 | 0.9 | 36.71 | 1 | 0.0 | 0 | 36.49 | 36.49 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 33 | [MJEDw2eGcL0](https://www.youtube.com/shorts/MJEDw2eGcL0) Family Secrets Revealed #courtroomdrama  | Court Of Justice | 18,000 | 0.9 | 42.24 | 1 | 0.0 | 0 | 41.75 | 41.75 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 34 | [U9merv3LlR8](https://www.youtube.com/shorts/U9merv3LlR8) USA Taxpayers Are Tired Says Judge Boyd  | Boyd's Court | 17,000 | 10.0 | 56.7 | 1 | 0.0 | 0 | 56.63 | 56.63 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 35 | [0OrrhFCOL5U](https://www.youtube.com/shorts/0OrrhFCOL5U) Using Drugs#courtroomdrama #judgestephan | Court Of Justice | 14,000 | 0.7 | 32.14 | 1 | 0.0 | 0 | 32.07 | 32.07 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 36 | [TbKerD6ewq0](https://www.youtube.com/shorts/TbKerD6ewq0) 20 Years Warning😱 #courtroomdrama #judge | Court Of Justice | 12,000 | 0.6 | 30.26 | 1 | 0.0 | 0 | 29.39 | 29.39 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 37 | [OFzaFBnU3O8](https://www.youtube.com/shorts/OFzaFBnU3O8) "You Deserve That Bench! — Heartfelt Pra | Trial & Truth | 11,000 | 3.9 | 48.18 | 1 | 0.0 | 0 | 48.09 | 48.09 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 38 | [F5lFEDlxXD0](https://www.youtube.com/shorts/F5lFEDlxXD0) “She’s All I Have” Backfires#courtroomdr | Court Of Justice | 10,000 | 0.5 | 29.05 | 1 | 0.0 | 0 | 28.83 | 28.83 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 39 | [ZK6Qc1mcN8I](https://www.youtube.com/shorts/ZK6Qc1mcN8I) “Four Year’s in Prison”-Judge Boyd😱 #jud | Court Clash | 10,000 | 1.9 | 59.23 | 7 | 1.01 | 5 | 3.43 | 0.6 | 6.13 | yes | boyd statement | burn/statement (Boyd) | filler 3, boyd aside 3 |
| 40 | [b2AXQFojG48](https://www.youtube.com/shorts/b2AXQFojG48) Judge Boyd Blames Attorneys!  Gets SNAPP | SUSBITCHIOUS (@Bex | 10,000 | 12.7 | 45.88 | 1 | 0.0 | 0 | 45.68 | 45.68 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 41 | [hJdIWlbo0dw](https://www.youtube.com/shorts/hJdIWlbo0dw) Your Life Is NOT Over’ #courtroomdrama # | Court Of Justice | 10,000 | 0.5 | 17.6 | 1 | 0.0 | 0 | 17.29 | 17.29 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 42 | [xeaPizHzMK4](https://www.youtube.com/shorts/xeaPizHzMK4) Failed To Report #courtroomdrama #judges | Court Of Justice | 9,400 | 0.5 | 38.1 | 1 | 0.0 | 0 | 38.0 | 38.0 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 43 | [hiOr3mDzLcI](https://www.youtube.com/shorts/hiOr3mDzLcI) Attorney Grills Judge Boyd - Is This Cou | SUSBITCHIOUS (@Bex | 8,900 | 11.3 | 60.84 | 1 | 0.0 | 0 | 60.26 | 60.26 | 0 | yes | boyd statement | sentence/consequence |  |
| 44 | [Wd7dOK5fjHU](https://www.youtube.com/shorts/Wd7dOK5fjHU) METH IN CAR WITH 3 YEARS OLD SON😱 #Judge | Court Of Justice | 8,500 | 0.5 | 34.37 | 1 | 0.0 | 0 | 34.16 | 34.16 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 45 | [A5NBtvt0bVY](https://www.youtube.com/shorts/A5NBtvt0bVY) A Man Is Dead #courtroomdrama #judgestep | Court Of Justice | 7,600 | 0.4 | 32.25 | 1 | 0.0 | 0 | 32.08 | 32.08 | 0 | yes | boyd statement | sentence/consequence |  |
| 46 | [aLkWz6CCFYA](https://www.youtube.com/shorts/aLkWz6CCFYA) Pregnant Mom On 3rd DWI🤰 #courtroomdrama | Court Of Justice | 7,400 | 0.4 | 41.77 | 1 | 0.0 | 0 | 41.67 | 41.67 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 47 | [TBgSzBoz35k](https://www.youtube.com/shorts/TBgSzBoz35k) Broke Kids Hopes #courtroomdrama #judges | Court Of Justice | 7,300 | 0.4 | 35.32 | 1 | 0.0 | 0 | 35.22 | 35.22 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 48 | [nDEXiYi39S8](https://www.youtube.com/shorts/nDEXiYi39S8) Judge Boyd EXPOSES Him in Seconds 😳⚖️. # | Trial & Truth | 7,100 | 2.5 | 58.56 | 1 | 0.0 | 0 | 58.48 | 58.48 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 49 | [S2ervxanZAk](https://www.youtube.com/shorts/S2ervxanZAk) She Almost Killed Someone 😭 #courtroomdr | Court Of Justice | 6,900 | 0.4 | 36.15 | 1 | 0.0 | 0 | 35.87 | 35.87 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 50 | [WWkk-Q39wKQ](https://www.youtube.com/shorts/WWkk-Q39wKQ) 10 Years For Using Drugs😱 #courtroomdram | Court Of Justice | 6,800 | 0.4 | 22.43 | 1 | 0.0 | 0 | 22.34 | 22.34 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 51 | [p5lO6rqJ4Dg](https://www.youtube.com/shorts/p5lO6rqJ4Dg) He Contacted His Victim From Jail. Big M | Boyd's Court | 6,800 | 4.0 | 55.15 | 2 | 0.18 | 1 | 23.18 | 15.54 | 40.37 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 52 | [Rju3vbo6JaY](https://www.youtube.com/shorts/Rju3vbo6JaY) Robbery With 1-Year-Old 😳🚨 #courtroomdra | Court Of Justice | 6,700 | 0.3 | 43.65 | 1 | 0.0 | 0 | 43.58 | 43.58 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 53 | [FLSbM26RhXw](https://www.youtube.com/shorts/FLSbM26RhXw) DWI Mother Crashed With 4-Year-Old 🚨 #co | Court Of Justice | 6,500 | 0.3 | 37.64 | 1 | 0.0 | 0 | 37.43 | 37.43 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 54 | [KPazDfPlyg0](https://www.youtube.com/shorts/KPazDfPlyg0) Your Child Will Not Recognise You-Judge  | Court Clash | 5,600 | 1.1 | 43.07 | 2 | 0.23 | 1 | 21.45 | 10.43 | 0 | NO | boyd statement | sentence/consequence | reorder 1 |
| 55 | [9FeRGQ4Af-U](https://www.youtube.com/shorts/9FeRGQ4Af-U) "Judge Boyd: No Pets—Not Even a Goldfish | Trial & Truth | 5,300 | 1.9 | 39.01 | 1 | 0.0 | 0 | 38.16 | 38.16 | 0 | yes | boyd question | burn/statement (Boyd) |  |
| 56 | [Fo36Da3eYU4](https://www.youtube.com/shorts/Fo36Da3eYU4) “Judge Boyd SLAMS Mom for Teaching Kids  | Trial & Truth | 5,000 | 1.8 | 51.2 | 2 | 0.2 | 1 | 25.57 | 24.44 | 4.66 | yes | boyd statement | burn/statement (Boyd) | dead air 1 |
| 57 | [NizomlBYV8c](https://www.youtube.com/shorts/NizomlBYV8c) 20 Years😱 #judgeboyd #judgestephanieboyd | Court Clash | 5,000 | 0.9 | 39.68 | 3 | 0.5 | 1 | 11.67 | 5.87 | 124.79 | yes | boyd statement | sentence/consequence | boyd aside 1, second exchange skipped 1 |
| 58 | [etmdVpWiCGc](https://www.youtube.com/shorts/etmdVpWiCGc) Judge Boyd Defense Attorney’s Argument T | Just Scrapping | 4,900 | 7.5 | 97.97 | 21 | 2.04 | 4 | 4.41 | 0.44 | 69.83 | NO | unknown speaker | statement (speaker unknown) | reorder 1, boyd aside 3, filler 4, pause 2, crosstalk/mixed 10 |
| 59 | [fInYdmqAVVc](https://www.youtube.com/shorts/fInYdmqAVVc) She Doesn’t Want You #courtroomdrama #pr | Court Of Justice | 4,900 | 0.3 | 23.85 | 1 | 0.0 | 0 | 23.46 | 23.46 | 0 | yes | boyd statement | sentence/consequence |  |
| 60 | [D9n9y55GSd0](https://www.youtube.com/shorts/D9n9y55GSd0) Inspiring Judge Boyd Shares Her Life Sto | Boyd's Court | 4,700 | 2.8 | 57.24 | 1 | 0.0 | 0 | 56.33 | 56.33 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 61 | [73ILBXNxChI](https://www.youtube.com/shorts/73ILBXNxChI) Nearly Killed Her Kids?😱Judge Boyd Deman | Court Of Justice | 4,200 | 0.2 | 34.25 | 2 | 0.29 | 1 | 16.93 | 4.63 | 0 | NO | boyd statement | burn/statement (Boyd) | reorder 1 |
| 62 | [AD2gpHa9W18](https://www.youtube.com/shorts/AD2gpHa9W18) Judge Boyd Got ANGRY On BLACK EXCELLENCE | Boyd's Court | 4,200 | 2.5 | 53.34 | 3 | 0.37 | 1 | 17.13 | 15.1 | 199.74 | yes | boyd statement | sentence/consequence | pause 1, second exchange skipped 1 |
| 63 | [v-h5H9OhYeU](https://www.youtube.com/shorts/v-h5H9OhYeU) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 4,200 | 3.0 | 58.35 | 6 | 0.86 | 2 | 7.79 | 1.58 | 9.8 | yes | boyd statement | burn/statement (Boyd) | boyd aside 3, filler 1, crosstalk/mixed 1 |
| 64 | [WU63OxTrzK0](https://www.youtube.com/shorts/WU63OxTrzK0) Not Paying For 3 Year Old😱 #courtroomdra | Court Of Justice | 4,100 | 0.2 | 27.19 | 1 | 0.0 | 0 | 27.11 | 27.11 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 65 | [7fw3DB9kX7Q](https://www.youtube.com/shorts/7fw3DB9kX7Q) "Why Risk It All?"#courtroomdrama #justi | Court Of Justice | 3,900 | 0.2 | 30.95 | 1 | 0.0 | 0 | 30.82 | 30.82 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 66 | [_jtzqVs0J-g](https://www.youtube.com/shorts/_jtzqVs0J-g) "Judge Boyd Exposes His Lies: 'You Knew  | Trial & Truth | 3,900 | 1.4 | 53.38 | 1 | 0.0 | 0 | 52.81 | 52.81 | 0 | yes | boyd question | burn/statement (Boyd) |  |
| 67 | [vhKwcUMWlKE](https://www.youtube.com/shorts/vhKwcUMWlKE) Judge Boyd's Final Words to 20-Year-Old  | Final verdict file | 3,900 | 4.0 | 60.05 | 1 | 0.0 | 0 | 60.0 | 60.0 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 68 | [w1aaUws7nnQ](https://www.youtube.com/shorts/w1aaUws7nnQ) Judge Boyd Warns 20 Years😱😱 #judgestepha | Court Clash | 3,800 | 0.7 | 20.48 | 2 | 0.49 | 1 | 10.17 | 6.87 | 0 | NO | boyd statement | sentence/consequence | reorder 1 |
| 69 | [NLsqh5bRwZM](https://www.youtube.com/shorts/NLsqh5bRwZM) No Job,No Insurance,Chronic Pain😱 #judge | Court Clash | 3,700 | 0.7 | 40.36 | 3 | 0.5 | 1 | 13.2 | 11.27 | 202.17 | NO | boyd statement | burn/statement (Boyd) | reorder 1, second exchange skipped 1 |
| 70 | [LVP58lQqooo](https://www.youtube.com/shorts/LVP58lQqooo) Judge Boyd - Therapeutic Community Benef | SUSBITCHIOUS (@Bex | 3,600 | 4.6 | 47.72 | 2 | 0.21 | 1 | 23.15 | 19.27 | 0.7 | yes | boyd statement | burn/statement (Boyd) | crosstalk/mixed 1 |
| 71 | [lMZ5dNh4up0](https://www.youtube.com/shorts/lMZ5dNh4up0) HE FIRED AT BAR😱🔫 #courtroomdrama #judge | Court Of Justice | 3,500 | 0.2 | 33.48 | 1 | 0.0 | 0 | 32.9 | 32.9 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 72 | [RwOBDEaUz4Y](https://www.youtube.com/shorts/RwOBDEaUz4Y) Judge Laughs at Attorny Explaination #at | Boyd's Court | 3,400 | 2.0 | 29.35 | 1 | 0.0 | 0 | 26.36 | 26.36 | 0 | yes | unknown speaker | statement (speaker unknown) |  |
| 73 | [_1A8Qw_GseM](https://www.youtube.com/shorts/_1A8Qw_GseM) She Haven't Met Her Grandchild's Since C | Boyd's Court | 3,400 | 2.0 | 46.56 | 2 | 0.21 | 1 | 23.17 | 6.13 | 45.33 | yes | boyd statement | sentence/consequence | second exchange skipped 1 |
| 74 | [gN1SOFiF1nU](https://www.youtube.com/shorts/gN1SOFiF1nU) Judge Boyd: Final Sentence, Less Jail, M | SUSBITCHIOUS (@Bex | 3,400 | 4.3 | 48.0 | 9 | 1.67 | 3 | 2.24 | 0.71 | 9.75 | yes | unknown speaker | burn/statement (Boyd) | pause 3, crosstalk/mixed 1, boyd aside 4 |
| 75 | [kIeQsO_lKNk](https://www.youtube.com/shorts/kIeQsO_lKNk) “Judge Boyd Shuts Down ‘Black Excellence | Trial & Truth | 3,200 | 1.1 | 51.2 | 1 | 0.0 | 0 | 50.53 | 50.53 | 0 | yes | boyd statement | sentence/consequence |  |
| 76 | [tYNTh5NZSyA](https://www.youtube.com/shorts/tYNTh5NZSyA) He Fired Shots at Stray Cat For Entering | Boyd's Court | 3,200 | 1.9 | 33.69 | 2 | 0.3 | 1 | 16.8 | 3.0 | 193.47 | yes | boyd statement | statement (speaker unknown) | second exchange skipped 1 |
| 77 | [0TCmpeMaXKU](https://www.youtube.com/shorts/0TCmpeMaXKU) Judge Boyd slams wheelchair defendant fo | SUSBITCHIOUS (@Bex | 3,100 | 3.9 | 146.29 | 13 | 0.82 | 4 | 5.0 | 0.9 | 274.71 | yes | boyd statement | statement (speaker unknown) | clerk/procedure 1, boyd aside 2, second exchange skipped 3, repeat 1, crosstalk/mixed 2, pause 3 |
| 78 | [Gkd-A8IwpOY](https://www.youtube.com/shorts/Gkd-A8IwpOY) Chasing Her With Knife 🔪😱 #judgestephani | Court Of Justice | 3,100 | 0.2 | 31.16 | 2 | 0.32 | 1 | 15.27 | 4.06 | 0 | NO | boyd statement | burn/statement (Boyd) | reorder 1 |
| 79 | [r_zzzxwNCuw](https://www.youtube.com/shorts/r_zzzxwNCuw) JUDGE MADE HER CRY  #judgeboyd #courtroo | Boyd's Court | 3,100 | 1.8 | 26.68 | 1 | 0.0 | 0 | 26.6 | 26.6 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 80 | [wImQsddFcs4](https://www.youtube.com/shorts/wImQsddFcs4) Attorney shows major attitude with Judge | SUSBITCHIOUS (@Bex | 3,000 | 3.8 | 101.54 | 7 | 0.59 | 2 | 8.89 | 1.78 | 4.45 | yes | boyd statement | burn/statement (Boyd) | boyd aside 3, crosstalk/mixed 2, pause 1 |
| 81 | [9j9asGXLSYg](https://www.youtube.com/shorts/9j9asGXLSYg) Judge Boyd EXPOSES Fake Military Story i | Trial & Truth | 2,900 | 1.0 | 59.81 | 1 | 0.0 | 0 | 59.34 | 59.34 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 82 | [MVfLy6HyAxs](https://www.youtube.com/shorts/MVfLy6HyAxs) Judge Boyd Says: Cheating Isn’t an Excus | Trial & Truth | 2,800 | 1.0 | 49.64 | 2 | 0.2 | 1 | 23.52 | 7.66 | 24.51 | yes | boyd statement | sentence/consequence | boyd aside 1 |
| 83 | [ZB3hgML1JG4](https://www.youtube.com/shorts/ZB3hgML1JG4) Judge Boyd Got Angry  #courtroom #judgeb | Boyd's Court | 2,800 | 1.6 | 35.71 | 1 | 0.0 | 0 | 35.63 | 35.63 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 84 | [Am3z8iK6IPQ](https://www.youtube.com/shorts/Am3z8iK6IPQ) Judge Boyd has always had no sympathy fo | Courtroom Justice  | 2,700 | 1.9 | 56.22 | 10 | 1.6 | 4 | 4.64 | 0.81 | 7.36 | yes | unknown speaker | burn/statement (Boyd) | repeat 2, filler 1, boyd aside 4, crosstalk/mixed 1, pause 1 |
| 85 | [q_tSHJzC1Lk](https://www.youtube.com/shorts/q_tSHJzC1Lk) "She Rolled Up the Window & Drove Off! 🚨 | Trial & Truth | 2,400 | 0.8 | 58.07 | 2 | 0.17 | 1 | 28.91 | 8.98 | 0 | NO | boyd statement | burn/statement (Boyd) | reorder 1 |
| 86 | [l6D43gxaLgk](https://www.youtube.com/shorts/l6D43gxaLgk) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 2,300 | 1.6 | 52.52 | 2 | 0.19 | 1 | 26.09 | 21.5 | 37.96 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 87 | [3hRCAkNnwIc](https://www.youtube.com/shorts/3hRCAkNnwIc) Nasty Court Appointed Attorney is rude t | SUSBITCHIOUS (@Bex | 2,200 | 2.8 | 68.71 | 9 | 1.16 | 2 | 7.4 | 2.3 | 18.66 | yes | boyd statement | statement (speaker unknown) | pause 1, crosstalk/mixed 5, boyd aside 1, repeat 1 |
| 88 | [o4WRjXaiYxo](https://www.youtube.com/shorts/o4WRjXaiYxo) Judge Boyd SHUTS DOWN Woman Who Ran From | Final verdict file | 2,100 | 2.2 | 159.36 | 1 | 0.0 | 0 | 159.28 | 159.28 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 89 | [0BS1wyWap4s](https://www.youtube.com/shorts/0BS1wyWap4s) Domestic Violence Assault Rejection Case | Boyd's Court | 2,000 | 1.2 | 30.14 | 2 | 0.33 | 1 | 15.03 | 5.87 | 0 | NO | boyd question | sentence/consequence | reorder 1 |
| 90 | [QQBd6Ral0W4](https://www.youtube.com/shorts/QQBd6Ral0W4) Judge Boyd SHOCKED By Leslie Martinez’s  | Final verdict file | 1,800 | 1.9 | 96.06 | 1 | 0.0 | 0 | 96.0 | 96.0 | 0 | yes | boyd question | burn/statement (Boyd) |  |
| 91 | [YQiB_3VS95c](https://www.youtube.com/shorts/YQiB_3VS95c) Judge Boyd hearing on Robert James Quino | Just Scrapping | 1,800 | 2.8 | 178.65 | 2 | 0.06 | 1 | 73.07 | 1.37 | 2.8 | yes | boyd statement | burn/statement (Boyd) | crosstalk/mixed 1 |
| 92 | [T0SyPYBtbjw](https://www.youtube.com/shorts/T0SyPYBtbjw) Judge Boyd Inspiring Back Story You Need | Boyd's Court | 1,700 | 1.0 | 57.21 | 1 | 0.0 | 0 | 57.13 | 57.13 | 0 | yes | boyd statement | sentence/consequence |  |
| 93 | [VU8FlIgb0Tg](https://www.youtube.com/shorts/VU8FlIgb0Tg) Judge Boyd Didn't Gave him any Chance😨   | Boyd's Court | 1,700 | 1.0 | 56.42 | 1 | 0.0 | 0 | 56.33 | 56.33 | 0 | yes | boyd question | statement (speaker unknown) |  |
| 94 | [VUA39jIYaNo](https://www.youtube.com/shorts/VUA39jIYaNo) Why Are Courts So Slow? Judge Boyd Expla | SUSBITCHIOUS (@Bex | 1,700 | 2.2 | 35.2 | 1 | 0.0 | 0 | 35.02 | 35.02 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 95 | [Zla8njydi58](https://www.youtube.com/shorts/Zla8njydi58) final SENTENCING moment of case  #courtr | Boyd's Court | 1,700 | 1.0 | 54.92 | 1 | 0.0 | 0 | 54.51 | 54.51 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 96 | [0FuTFk9SMnM](https://www.youtube.com/shorts/0FuTFk9SMnM) 1000$ Foe Shorts at Walmart   #courtroom | Boyd's Court | 1,600 | 0.9 | 59.28 | 2 | 0.17 | 1 | 29.6 | 21.37 | 15.8 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 97 | [HKnbei5Q21Y](https://www.youtube.com/shorts/HKnbei5Q21Y) Judge Boyd says I'm not accepting this p | Just Scrapping | 1,600 | 2.5 | 32.55 | 7 | 1.84 | 3 | 3.18 | 1.59 | 303.33 | yes | boyd statement | burn/statement (Boyd) | second exchange skipped 3, boyd aside 3 |
| 98 | [OJCYWU66XAE](https://www.youtube.com/shorts/OJCYWU66XAE) Driving with Drugs😱 #justiceserved #judg | Court Clash | 1,600 | 0.3 | 47.74 | 1 | 0.0 | 0 | 47.33 | 47.33 | 0 | yes | unknown speaker | statement (speaker unknown) |  |
| 99 | [msUQfqYkmO4](https://www.youtube.com/shorts/msUQfqYkmO4) After 7 Years Karma Hits Him And Victim  | Boyd's Court | 1,600 | 0.9 | 50.99 | 2 | 0.2 | 1 | 25.47 | 25.0 | 0 | NO | unknown speaker | sentence/consequence | reorder 1 |
| 100 | [9odfrQZvf0g](https://www.youtube.com/shorts/9odfrQZvf0g) Judge Boyd I'd been kicked out of this h | Just Scrapping | 1,500 | 2.3 | 124.71 | 1 | 0.0 | 0 | 124.56 | 124.56 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 101 | [EKvrzmcSYcY](https://www.youtube.com/shorts/EKvrzmcSYcY) “Judge Boyd WARNS Mom: ‘Your Baby Is Smo | Trial & Truth | 1,500 | 0.5 | 51.27 | 1 | 0.0 | 0 | 51.2 | 51.2 | 0 | yes | boyd statement | statement (speaker unknown) |  |
| 102 | [dDEhuM-8-tM](https://www.youtube.com/shorts/dDEhuM-8-tM) Judge Boyd left speechless! Court Appoin | SUSBITCHIOUS (@Bex | 1,500 | 1.9 | 96.36 | 9 | 0.83 | 3 | 11.14 | 0.46 | 5.64 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1, pause 6, filler 1 |
| 103 | [-BM6-jfkaeA](https://www.youtube.com/shorts/-BM6-jfkaeA) Part 1  Drug Test Failed Judge Boyd Foun | Boyd's Court | 1,400 | 0.8 | 62.76 | 1 | 0.0 | 0 | 62.7 | 62.7 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 104 | [HeewRRtqpAo](https://www.youtube.com/shorts/HeewRRtqpAo) He Rejected Treatment... Then Judge Boyd | Final verdict file | 1,400 | 1.4 | 142.76 | 1 | 0.0 | 0 | 142.17 | 142.17 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 105 | [TMAV8HhvxTg](https://www.youtube.com/shorts/TMAV8HhvxTg) Judge Boyd: Shocking List Daughter's Cre | SUSBITCHIOUS (@Bex | 1,400 | 1.8 | 47.09 | 12 | 2.34 | 6 | 2.46 | 1.27 | 18.53 | yes | boyd statement | burn/statement (Boyd) | boyd aside 6, filler 1, pause 4 |
| 106 | [mSOTfvpIbtE](https://www.youtube.com/shorts/mSOTfvpIbtE) Judge Boyd's Scathing Verdict 10 Years f | SUSBITCHIOUS (@Bex | 1,400 | 1.8 | 62.14 | 3 | 0.32 | 1 | 20.16 | 14.03 | 1.34 | yes | boyd statement | burn/statement (Boyd) | crosstalk/mixed 1, pause 1 |
| 107 | [uTuXPLg3F1Y](https://www.youtube.com/shorts/uTuXPLg3F1Y) Judge Boyd Shocks #judgestephanieboyd #j | Court Clash | 1,400 | 0.3 | 86.47 | 1 | 0.0 | 0 | 86.39 | 86.39 | 0 | yes | unknown speaker | sentence/consequence |  |
| 108 | [zif2YYKy3ik](https://www.youtube.com/shorts/zif2YYKy3ik) Judge Boyd You Need To Get Your Mind Aro | Just Scrapping | 1,400 | 2.1 | 43.77 | 4 | 0.69 | 2 | 7.48 | 0.77 | 105.96 | yes | boyd statement | burn/statement (Boyd) | second exchange skipped 2, boyd aside 1 |
| 109 | [JIC9LzC_Cfw](https://www.youtube.com/shorts/JIC9LzC_Cfw) Judge Boyd Attorney Blames Kid’s mother  | Just Scrapping | 1,300 | 2.0 | 71.96 | 14 | 1.81 | 5 | 4.14 | 0.48 | 68.61 | yes | unknown speaker | statement (speaker unknown) | crosstalk/mixed 6, boyd aside 1, filler 3, pause 2, second exchange skipped 1 |
| 110 | [Uc9n24AGmx4](https://www.youtube.com/shorts/Uc9n24AGmx4) Old Man Started Crying But Judge Boyd Di | Boyd's Court | 1,300 | 0.8 | 57.21 | 1 | 0.0 | 0 | 57.03 | 57.03 | 0 | yes | unknown speaker | statement (speaker unknown) |  |
| 111 | [fg7dkQlkJas](https://www.youtube.com/shorts/fg7dkQlkJas) judge boyd advice to criminal  #judgeboy | Boyd's Court | 1,300 | 0.8 | 63.62 | 1 | 0.0 | 0 | 63.53 | 63.53 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 112 | [yEOmSvughQI](https://www.youtube.com/shorts/yEOmSvughQI) Judge Boyd DESTROYS Defendant's Excuses  | Final verdict file | 1,300 | 1.3 | 147.96 | 1 | 0.0 | 0 | 147.69 | 147.69 | 0 | yes | unknown speaker | sentence/consequence |  |
| 113 | [1bLaTFt8ukA](https://www.youtube.com/shorts/1bLaTFt8ukA) Part 2/2 #courtroom #judge #judgefleisch | Courtroom Justice  | 1,200 | 0.9 | 149.37 | 57 | 3.62 | 7 | 1.77 | 0.46 | 164.24 | yes | boyd statement | burn/statement (Boyd) | boyd aside 22, filler 8, crosstalk/mixed 8, pause 15, second exchange skipped 1 |
| 114 | [667XXK0gKTc](https://www.youtube.com/shorts/667XXK0gKTc) Judge Boyd's Warning Every Parent Needs  | Final verdict file | 1,200 | 1.2 | 105.07 | 1 | 0.0 | 0 | 105.0 | 105.0 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 115 | [H49AZzykPQg](https://www.youtube.com/shorts/H49AZzykPQg) Judge Boyd sentences Gabriel Marcos Prie | Just Scrapping | 1,200 | 1.8 | 173.82 | 28 | 1.55 | 4 | 3.83 | 0.74 | 320.35 | yes | boyd question | burn/statement (Boyd) | boyd aside 13, pause 3, second exchange skipped 2, lawyer 1, repeat 5, crosstalk/mixed 2, filler 1 |
| 116 | [Q_OwxhgFxrc](https://www.youtube.com/shorts/Q_OwxhgFxrc) Judge Boyd DESTROYS Shoplifting Suspect' | Final verdict file | 1,200 | 1.2 | 175.19 | 1 | 0.0 | 0 | 175.13 | 175.13 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 117 | [y3MoOjeKK_8](https://www.youtube.com/shorts/y3MoOjeKK_8) Judge Asks Defendant Strick Question "Wh | Boyd's Court | 1,200 | 0.7 | 57.21 | 1 | 0.0 | 0 | 56.4 | 56.4 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 118 | [9Vz-GBXF7jc](https://www.youtube.com/shorts/9Vz-GBXF7jc) He Started  crying in court after confes | Boyd's Court | 1,100 | 0.7 | 54.1 | 1 | 0.0 | 0 | 53.91 | 53.91 | 0 | yes | unknown speaker | statement (speaker unknown) |  |
| 119 | [DYVzk0Zfe7o](https://www.youtube.com/shorts/DYVzk0Zfe7o) Judge Boyd DESTROYS Robbery Suspect Over | Final verdict file | 1,100 | 1.1 | 174.54 | 1 | 0.0 | 0 | 173.76 | 173.76 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 120 | [FOaboQ_fVFM](https://www.youtube.com/shorts/FOaboQ_fVFM) Judge Boyd makes pregnant repeat offende | SUSBITCHIOUS (@Bex | 1,100 | 1.4 | 111.39 | 15 | 1.26 | 4 | 3.32 | 0.82 | 99.46 | NO | boyd question | statement (speaker unknown) | reorder 1, second exchange skipped 1, boyd aside 5, crosstalk/mixed 5, pause 2 |
| 121 | [FluSTsP_Hvg](https://www.youtube.com/shorts/FluSTsP_Hvg) Judge Boyd Inspiring Back Story You Need | Boyd's Court | 1,100 | 0.7 | 57.21 | 1 | 0.0 | 0 | 57.17 | 57.17 | 0 | yes | boyd question | statement (speaker unknown) |  |
| 122 | [T83YfQhJK98](https://www.youtube.com/shorts/T83YfQhJK98) Judge Boyd's One Question Left Him Speec | Final verdict file | 1,100 | 1.1 | 142.9 | 1 | 0.0 | 0 | 142.8 | 142.8 | 0 | yes | unknown speaker | burn/statement (Boyd) |  |
| 123 | [X6HmQxgMlOo](https://www.youtube.com/shorts/X6HmQxgMlOo) Tears Couldn't Change Judge Boyd's Decis | Final verdict file | 1,100 | 1.1 | 171.8 | 2 | 0.06 | 1 | 62.38 | 45.78 | 144.27 | yes | unknown speaker | burn/statement (Boyd) | second exchange skipped 1 |
| 124 | [bf8Be-KQNlU](https://www.youtube.com/shorts/bf8Be-KQNlU) Judge Boyd’s On The Time She Stole an Um | Just Scrapping | 1,100 | 1.7 | 154.58 | 15 | 0.91 | 3 | 5.15 | 0.91 | 301.94 | yes | boyd statement | burn/statement (Boyd) | boyd aside 4, second exchange skipped 3, crosstalk/mixed 3, pause 3, filler 1 |
| 125 | [hetunRm8zo0](https://www.youtube.com/shorts/hetunRm8zo0) Part 1/2 #courtroom #judge #judgefleisch | Courtroom Justice  | 1,100 | 0.8 | 116.24 | 43 | 3.53 | 7 | 1.97 | 0.21 | 46.61 | yes | unknown speaker | burn/statement (Boyd) | crosstalk/mixed 10, boyd aside 11, pause 7, filler 8, repeat 5 |
| 126 | [2y15QTAbDLc](https://www.youtube.com/shorts/2y15QTAbDLc) Judge Gives Brutal Truth to Opioid Addic | Trial & Truth | 1,000 | 0.3 | 58.75 | 1 | 0.0 | 0 | 58.57 | 58.57 | 0 | yes | boyd statement | sentence/consequence |  |
| 127 | [540yUwmRIRI](https://www.youtube.com/shorts/540yUwmRIRI) Judge Boyd Courtroom Etiquette | SUSBITCHIOUS (@Bex | 1,000 | 1.3 | 29.54 | 2 | 0.34 | 1 | 9.27 | 4.06 | 0.69 | yes | unknown speaker | statement (speaker unknown) | crosstalk/mixed 1 |
| 128 | [9ESig5axUhg](https://www.youtube.com/shorts/9ESig5axUhg) Judge Boyd sentences “Why You Keep Doing | Just Scrapping | 1,000 | 1.5 | 92.25 | 12 | 1.19 | 3 | 5.72 | 0.91 | 292.92 | NO | boyd question | burn/statement (Boyd) | reorder 1, boyd aside 3, second exchange skipped 3, crosstalk/mixed 2, pause 2 |
| 129 | [R8NR7fy2wR8](https://www.youtube.com/shorts/R8NR7fy2wR8) Part 2  Drug Test Failed Judge Boyd Foun | Boyd's Court | 1,000 | 0.6 | 59.91 | 1 | 0.0 | 0 | 58.96 | 58.96 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 130 | [XVMgLwDqdlE](https://www.youtube.com/shorts/XVMgLwDqdlE) Judge Boyd Catches Defendant Lying About | Final verdict file | 1,000 | 1.0 | 143.08 | 2 | 0.07 | 1 | 69.86 | 21.52 | 32.3 | yes | boyd statement | burn/statement (Boyd) | boyd aside 1 |
| 131 | [ZN7CUSZ89es](https://www.youtube.com/shorts/ZN7CUSZ89es) Judge Boyd On Dropout From School. #cour | Boyd's Court | 1,000 | 0.6 | 36.71 | 1 | 0.0 | 0 | 36.6 | 36.6 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 132 | [l4tloMGqQUc](https://www.youtube.com/shorts/l4tloMGqQUc) Judge Boyd sentences Gerardo Nunez | Just Scrapping | 1,000 | 1.5 | 178.93 | 31 | 1.68 | 6 | 3.26 | 0.96 | 359.37 | yes | boyd statement | statement (speaker unknown) | boyd aside 9, second exchange skipped 2, crosstalk/mixed 4, pause 10, dead air 2, repeat 2, filler 1 |
| 133 | [ny5XR3dcckM](https://www.youtube.com/shorts/ny5XR3dcckM) Judge Boyd advises Sheppard Jepson Felon | Just Scrapping | 1,000 | 1.5 | 152.18 | 2 | 0.07 | 1 | 53.4 | 42.04 | 1.44 | yes | unknown speaker | burn/statement (Boyd) | boyd aside 1 |
| 134 | [qS3e6IHoMFU](https://www.youtube.com/shorts/qS3e6IHoMFU) Judge Boyd #court  #judge #judgefleische | Courtroom Justice  | 1,000 | 0.7 | 58.35 | 6 | 0.86 | 2 | 7.79 | 1.58 | 9.8 | yes | boyd statement | burn/statement (Boyd) | boyd aside 3, filler 1, crosstalk/mixed 1 |
| 135 | [vDlGUvkN7po](https://www.youtube.com/shorts/vDlGUvkN7po) "Judge Boyd: I Wanted to Be Perry Mason… | Trial & Truth | 1,000 | 0.3 | 60.09 | 1 | 0.0 | 0 | 59.38 | 59.38 | 0 | yes | boyd statement | burn/statement (Boyd) |  |
| 136 | [fY6XiGq9T84](https://www.youtube.com/shorts/fY6XiGq9T84) Judge Boyd Sentences David Jordan | Just Scrapping | 981 | 1.5 | 120.86 | 11 | 0.83 | 3 | 7.36 | 2.58 | 286.67 | yes | boyd statement | statement (speaker unknown) | filler 1, crosstalk/mixed 1, boyd aside 5, second exchange skipped 2, repeat 1 |
| 137 | [sckkhmuTJ78](https://www.youtube.com/shorts/sckkhmuTJ78) Regret After Robbery for his 2 Month Old | Boyd's Court | 974 | 0.6 | 56.22 | 1 | 0.0 | 0 | 56.13 | 56.13 | 0 | yes | unknown speaker | sentence/consequence |  |
| 138 | [aNgUs1RwJ9I](https://www.youtube.com/shorts/aNgUs1RwJ9I) Judge Boyd - Probation and Reporting | SUSBITCHIOUS (@Bex | 960 | 1.2 | 61.3 | 5 | 0.65 | 2 | 14.42 | 3.66 | 3.78 | yes | boyd question | burn/statement (Boyd) | repeat 2, boyd aside 1, pause 1 |
| 139 | [QtSRJ1f6gkg](https://www.youtube.com/shorts/QtSRJ1f6gkg) Judge Boyd Wasn't Buying Her Excuses #co | Final verdict file | 943 | 1.0 | 173.71 | 2 | 0.06 | 1 | 86.74 | 53.57 | 14.61 | yes | unknown speaker | statement (speaker unknown) | boyd aside 1 |
| 140 | [D3oZcOvDzhs](https://www.youtube.com/shorts/D3oZcOvDzhs) Judge Boyd Gives Felon One Final Chance  | Final verdict file | 926 | 0.9 | 162.56 | 1 | 0.0 | 0 | 161.83 | 161.83 | 0 | yes | boyd statement | burn/statement (Boyd) |  |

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
- [hFQpTJyfqiU](https://www.youtube.com/shorts/hFQpTJyfqiU) (9,700 views, Court Clash): sped up x1.10 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.1, 0 pieces.
- [0SVoS366tQs](https://www.youtube.com/shorts/0SVoS366tQs) (3,800 views, Courtroom Justice TV): only 2/41 shingles matched in 10WdhfSDheY
- [SqJ29544LLk](https://www.youtube.com/shorts/SqJ29544LLk) (2,600 views, Courtroom Justice TV): sped up x1.11 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.11, 20 pieces.
- [6vZF_nTAeGc](https://www.youtube.com/shorts/6vZF_nTAeGc) (2,500 views, Courtroom Justice TV): sped up x1.35 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.35, 14 pieces.
- [5b2htm97TOA](https://www.youtube.com/shorts/5b2htm97TOA) (2,400 views, Courtroom Justice TV): no 6-word shingle of the Short in any local stream transcript (1722 streams)
- [DHBiIMzTm20](https://www.youtube.com/shorts/DHBiIMzTm20) (2,200 views, Courtroom Justice TV): sped up x1.08 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.08, 12 pieces.
- [9hrLJ2fa4TE](https://www.youtube.com/shorts/9hrLJ2fa4TE) (1,900 views, Boyd's Court): source span too wide (2972 s) - a compilation?
- [Jk-BFFveaUg](https://www.youtube.com/shorts/Jk-BFFveaUg) (1,700 views, Courtroom Justice TV): only 3/353 shingles matched in -3VYYH9qur8
- [vRWOTRspsn0](https://www.youtube.com/shorts/vRWOTRspsn0) (1,500 views, Courtroom Justice TV): no 6-word shingle of the Short in any local stream transcript (1722 streams)
- [TjXYfm9Q7y8](https://www.youtube.com/shorts/TjXYfm9Q7y8) (1,400 views, Final verdict files (Justice Served)): source span too wide (1916 s) - a compilation?
- [npA-TDXgkYQ](https://www.youtube.com/shorts/npA-TDXgkYQ) (1,400 views, Courtroom Justice TV): no 6-word shingle of the Short in any local stream transcript (1722 streams)
- [zvVIT2JkaRs](https://www.youtube.com/shorts/zvVIT2JkaRs) (1,400 views, Courtroom Justice TV): sped up x1.11 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.11, 16 pieces.
- [Tj_mFC1JWU4](https://www.youtube.com/shorts/Tj_mFC1JWU4) (1,300 views, Courtroom Justice TV): only 45% of the Short matched the source at sample level (pieces [24.865, 35.687] s) - the rest is non-source or processed audio
- [bJHj5jNWWEM](https://www.youtube.com/shorts/bJHj5jNWWEM) (1,300 views, Final verdict files (Justice Served)): source span too wide (2042 s) - a compilation?
- [nQJMn5Gj6ZA](https://www.youtube.com/shorts/nQJMn5Gj6ZA) (1,300 views, Just Scrapping): source span too wide (1761 s) - a compilation?
- [oqT1AZsra2I](https://www.youtube.com/shorts/oqT1AZsra2I) (1,300 views, Courtroom Justice TV): only 1/284 shingles matched in UtydTa4kZhk
- [GqfkHq1sXKw](https://www.youtube.com/shorts/GqfkHq1sXKw) (1,200 views, Final verdict files (Justice Served)): source span too wide (2568 s) - a compilation?
- [I5v8pSPtafo](https://www.youtube.com/shorts/I5v8pSPtafo) (1,200 views, Courtroom Justice TV): only 1/55 shingles matched in -cRA3EImC8M
- [NCO7GsT3NA0](https://www.youtube.com/shorts/NCO7GsT3NA0) (1,200 views, Courtroom Justice TV): no 6-word shingle of the Short in any local stream transcript (1722 streams)
- [WQno1fek31o](https://www.youtube.com/shorts/WQno1fek31o) (1,200 views, Courtroom Justice TV): no 6-word shingle of the Short in any local stream transcript (1722 streams)
- [_PzkRMUg6Ss](https://www.youtube.com/shorts/_PzkRMUg6Ss) (1,200 views, Courtroom Justice TV): only 1/106 shingles matched in -JgetRnaYV4
- [aVs-ASNDyHc](https://www.youtube.com/shorts/aVs-ASNDyHc) (1,200 views, SUSBITCHIOUS (@BexarCountyJudge)): sped up x0.97 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x0.97, 1 pieces.
- [jps-JMEpW-E](https://www.youtube.com/shorts/jps-JMEpW-E) (1,200 views, Courtroom Justice TV): only 1% of the Short matched the source at sample level (pieces [0.531] s) - the rest is non-source or processed audio
- [7WlPbHpgV_M](https://www.youtube.com/shorts/7WlPbHpgV_M) (1,100 views, Final verdict files (Justice Served)): source span too wide (2972 s) - a compilation?
- [BOTh1gtXRjU](https://www.youtube.com/shorts/BOTh1gtXRjU) (1,100 views, SUSBITCHIOUS (@BexarCountyJudge)): source span too wide (1938 s) - a compilation?
- [C0oZLkZs_rE](https://www.youtube.com/shorts/C0oZLkZs_rE) (1,100 views, Courtroom Justice TV): only 2/36 shingles matched in alwcH2wr8zE
- [Dzf2CYyhwUM](https://www.youtube.com/shorts/Dzf2CYyhwUM) (1,100 views, Final verdict files (Justice Served)): source span too wide (2972 s) - a compilation?
- [PFj1zMLSlFY](https://www.youtube.com/shorts/PFj1zMLSlFY) (1,100 views, Courtroom Justice TV): only 1/28 shingles matched in UeK9PBRISPg
- [Vb_45v_lVA4](https://www.youtube.com/shorts/Vb_45v_lVA4) (1,100 views, Courtroom Justice TV): only 2/66 shingles matched in 6FpCkwyoVbc
- [0O9lEzw1OFg](https://www.youtube.com/shorts/0O9lEzw1OFg) (1,000 views, Final verdict files (Justice Served)): source span too wide (2990 s) - a compilation?
- [CJgNBW87n6I](https://www.youtube.com/shorts/CJgNBW87n6I) (1,000 views, SUSBITCHIOUS (@BexarCountyJudge)): coarse matches (151 runs) not confirmed by the 48 kHz waveform (best piece explains 14% of the Short's energy, GCC sharpness 10.3; needs >= 25% and 2.5) - music bed, pitch/speed processing, or a different recording Word-level: speed x1.0, 3 pieces.
- [VfD-0Ed_ijg](https://www.youtube.com/shorts/VfD-0Ed_ijg) (1,000 views, Courtroom Justice TV): only 1/104 shingles matched in 1Uhep1QirbM
- [axpI63_wqzo](https://www.youtube.com/shorts/axpI63_wqzo) (1,000 views, Courtroom Justice TV): only 1/197 shingles matched in 8QtrkTf2HIY
- [iKN4QUZZm9o](https://www.youtube.com/shorts/iKN4QUZZm9o) (1,000 views, Final verdict files (Justice Served)): source span too wide (1993 s) - a compilation?
- [n6b7JmYafAA](https://www.youtube.com/shorts/n6b7JmYafAA) (1,000 views, Boyd's Court): coarse matches (4 runs) not confirmed by the 48 kHz waveform (best piece explains 95% of the Short's energy, GCC sharpness 2.6; needs >= 25% and 2.5) - music bed, pitch/speed processing, or a different recording Word-level: speed x1.0, 11 pieces.
- [ua5ywU-VPwU](https://www.youtube.com/shorts/ua5ywU-VPwU) (1,000 views, Just Scrapping): sped up x1.15 (word-level fit) - the waveform cannot be sample-aligned; word-level pieces only (+-0.2 s) Word-level: speed x1.15, 4 pieces.
- [vBe1pnHT-y4](https://www.youtube.com/shorts/vBe1pnHT-y4) (922 views, Courtroom Justice TV): only 3/336 shingles matched in ocBWCGgLZ2g
- [xulaYlTullQ](https://www.youtube.com/shorts/xulaYlTullQ) (922 views, Courtroom Justice TV): only 1/350 shingles matched in -JjBHn8BLFU
- [xLzvFvxMb40](https://www.youtube.com/shorts/xLzvFvxMb40) (921 views, Courtroom Justice TV): only 1% of the Short matched the source at sample level (pieces [0.388] s) - the rest is non-source or processed audio
- [9CU_MLp9UX8](https://www.youtube.com/shorts/9CU_MLp9UX8) (919 views, Courtroom Justice TV): only 1/94 shingles matched in 8n_p7i4y6Vk
- [qJz3QWwFgDM](https://www.youtube.com/shorts/qJz3QWwFgDM) (917 views, Courtroom Justice TV): only 4/337 shingles matched in EW7rtMnh1nU

## Story edit, across Shorts (views-weighted median, IQR)

- Length (s): **35.7 (IQR 35.4..55.2; unweighted 50.3; n=140)**
- Pieces kept: **1 (IQR 1..2; unweighted 1; n=140)**
- Cuts per 10 s: **0.00 (IQR 0.00..0.18; unweighted 0.00; n=140)**
- Most cuts in any 10 s: **0 (IQR 0..1; unweighted 0; n=140)**
- Median piece (s): **34.3 (IQR 26.2..34.9; unweighted 34.9; n=140)**
- Shortest piece (s): **34.36 (IQR 16.32..34.86; unweighted 34.11; n=140)**
- Source removed inside the span (s): **0.0 (IQR 0.0..47.7; unweighted 0.0; n=140)**
- Source span covered (s): **35 (IQR 35..109; unweighted 57; n=140)**
- Short continues after the last source piece (s): **0.55 (IQR 0.55..2.21; unweighted 0.09; n=140)**
- Head: first word starts after the in-point (ms): **-13 (IQR -31..-12; unweighted -70; n=140)**
- Opening in-point, s into Boyd's turn: **0.2 (IQR 0.2..0.3; unweighted 1.0; n=111)**
- Tail after the last word (ms, source audio): **-236 (IQR -241..-83; unweighted -8; n=140)**
- Opens on: boyd statement 100 (99% of views), unknown speaker 29 (1% of views), boyd question 11 (0% of views)
- Ends on: sentence/consequence 27 (67% of views), burn/statement (Boyd) 84 (31% of views), statement (speaker unknown) 29 (2% of views)
- Chronological: True 129 (100% of views), False 11 (0% of views)
- What the removed pieces were (count, seconds): boyd aside 134 (1054 s), crosstalk/mixed 71 (161 s), pause 70 (55 s), filler 36 (26 s), second exchange skipped 31 (2926 s), repeat 21 (39 s), reorder 11 (0 s), dead air 3 (14 s), clerk/procedure 1 (6 s), lawyer 1 (1 s)

## Cut craft, per cut (views-weighted)

- Cuts measured: 379; junction pinned to <= 5 ms: 184 (the rest sit in silence where the switch cannot be pinned; their pause lengths are still exact).
- Out-point after the last word's acoustic end (ms; negative = clipped into the word): **637 (IQR -118..923; unweighted -5; n=379)**
- In-point before the next word's onset (ms; negative = starts inside the word): **302 (IQR -55..303; unweighted 32; n=379)**
- Pause heard at the join (ms): **1197 (IQR 816..1221; unweighted 196; n=379)**
- ...the source's own pause at the out-point (ms): **1429 (IQR 1379..1453; unweighted 485; n=171)**
- ...the source's own pause at the in-point (ms): **1704 (IQR 1699..1709; unweighted 490; n=214)**
- Audio fade-out (ms, 0 = hard): **0 (IQR 0..30; unweighted 0; n=356)**
- Audio fade-in (ms): **0 (IQR 0..0; unweighted 0; n=356)**
- Picture cut minus audio cut (ms; + = J-cut, audio first; picture detector UNVERIFIED on rival Shorts, see Picture editing): **-357 (IQR -384..-1; unweighted -1; n=277)**
- Out-point lands on: room tone/silence 79 (57% of views), voiced sound 211 (39% of views), breath/noise 89 (4% of views)
- In-point lands on: room tone/silence 169 (59% of views), voiced sound 161 (39% of views), breath/noise 49 (2% of views)
- Picture vs sound (unverified): L (picture leads) 112 (61% of views), sync 50 (31% of views), J (audio leads) 115 (5% of views), no picture cut found 102 (2% of views)
- Transition: sequential 242 (64% of views), inserted: non-source audio 92 (34% of views), inserted: inserted silence 16 (1% of views), crossfade 23 (1% of views), inserted: overlap: both pieces audible together (mixed / long crossfade) 6 (0% of views)

### First in-point and last out-point of each Short (the edit every Short has)

- First frame before the first voiced sound (ms; negative = starts inside a word): **-13 (IQR -31..-12; unweighted -70; n=140)**
- Last sample after the last voiced sound (ms; negative = stops inside a word): **-236 (IQR -241..-83; unweighted -8; n=140)**
- Fade-in at the head (ms): **0 (IQR 0..0; unweighted 0; n=140)**
- Fade-out at the tail (ms): **0 (IQR 0..0; unweighted 0; n=140)**
- Head lands on: voiced sound 112, room tone/silence 16, breath/noise 12
- Tail lands on: voiced sound 86, room tone/silence 30, breath/noise 24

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
| wWh9fZYOUzo | 19,000 | 32.281 | 17.268 | boyd aside | 62.4 | 139.1 | 201.5 | 0/0 | sequential | room tone/silence | room tone/silence | -30.8 | 53.5 | Some people prefer prison they're like let me just do prison and be done with it |
| t0tbq547B0c | 19,000 | 33.256 | 0.467 | filler | 32.6 | 48.7 | 81.3 | 0/0 | sequential | room tone/silence | room tone/silence | -55.8 | 59.8 | you |
| ejmjkTZZtcM | 19,000 | 34.270 | 144.8 | second exchange skipped | 1206.1 | 192.8 | 1398.9 | 0/0 | sequential | breath/noise | room tone/silence | -36.2 | 0.2 | all right any questions from the state no judge all right i'll hear argument uh  |
| ejmjkTZZtcM | 19,000 | 73.936 | 31.428 | boyd aside | -316.7 | -1171.7 | 0.0 | None/None | crossfade | voiced sound | voiced sound | -36.1 | 0.0 | tell you this before you 100 say yes yes people will say that when they're in cu |
| 3CFqtWXIlxc | 18,000 | 9.069 | 34.716 | boyd aside | 265.2 | -107.8 | 499.2 | 0/0 | inserted: inserted silence | room tone/silence | voiced sound | 214.7 | 30.2 | I mean that's what we need to get to the point of because in the PSI report she' |
| ZK6Qc1mcN8I | 10,000 | 18.503 | 0.6 | filler | -89.2 | 40.2 | 40.2 | 0/0 | sequential | voiced sound | room tone/silence | 563.8 | 6.0 | you |
| ZK6Qc1mcN8I | 10,000 | 19.103 | 1.233 | filler | -75.2 | -35.2 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -36.2 | 0.0 | and |
| ZK6Qc1mcN8I | 10,000 | 22.536 | 0.667 | boyd aside | 3.5 | -18.2 | 3.5 | 0/0 | sequential | voiced sound | voiced sound | -36.2 | 0.2 | so what |
| ZK6Qc1mcN8I | 10,000 | 23.803 | 0.433 | boyd aside | -23.2 | 14.8 | 14.8 | 0/0 | sequential | voiced sound | room tone/silence | -36.2 | 1.0 | what I |
| ZK6Qc1mcN8I | 10,000 | 27.270 | 0.8 | filler | -57.2 | 0.2 | 0.2 | 0/0 | sequential | voiced sound | voiced sound | -36.3 | 1.2 | and you |
| ZK6Qc1mcN8I | 10,000 | 28.936 | 2.4 | boyd aside | 33.5 | -43.5 | 33.5 | 0/0 | sequential | breath/noise | voiced sound | -36.2 | 0.0 | so I am trying to figure out what have |
| p5lO6rqJ4Dg | 6,800 | 30.869 | 40.367 | boyd aside | -116.9 | -1144.8 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -29.5 | 0.0 | ma' is there anything that you do not understand all right and does is your mom  |
| KPazDfPlyg0 | 5,600 | 10.470 | -49.433 | reorder | 79.8 | -48.5 | 79.8 | 0/0 | sequential | room tone/silence | voiced sound | -36.3 | 0.0 |  |
| NizomlBYV8c | 5,000 | 5.902 | 15.62 | boyd aside | 612.7 | 152.9 | 419.6 | 0/120 | inserted: overlap: both pieces audible together (mixed / long crossfade) | room tone/silence | breath/noise | -1.8 | 59.8 | I was wrong I just want to be clinging sober and not break the law that's all th |
| Fo36Da3eYU4 | 5,000 | 26.766 | 4.658 | dead air | -231.3 | 226.3 | 226.3 | None/None | crossfade | voiced sound | room tone/silence | -6.1 | 2.5 |  |
| NizomlBYV8c | 5,000 | 27.970 | 109.167 | second exchange skipped | 549.1 | -17.8 | 549.1 | 0/0 | sequential | room tone/silence | voiced sound | -236.3 | 0.0 | uh say what is Mr rendon's criminal history do you have criminal history and wha |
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
| 73ILBXNxChI | 4,200 | 4.970 | -60.79 | reorder | -95.1 | -143.0 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -36.3 | 0.0 |  |
| AD2gpHa9W18 | 4,200 | 15.133 | 2.404 | pause | -5.6 | -73.0 | 37.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | 0.4 | 54.2 |  |
| v-h5H9OhYeU | 4,200 | 21.475 | 0.867 | boyd aside | -39.2 | -58.4 | 533.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | -274.6 | 50.8 | them and as |
| v-h5H9OhYeU | 4,200 | 25.492 | 0.635 | filler | -94.4 | -2.2 | 234.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 408.2 | 37.5 | and |
| AD2gpHa9W18 | 4,200 | 32.303 | 197.333 | second exchange skipped | 41.1 | -242.5 | 41.1 | 0/0 | sequential | room tone/silence | voiced sound | -36.2 | 59.8 | so don't wear like Excellence if you're not showing it yes ma'am all right are y |
| v-h5H9OhYeU | 4,200 | 32.998 | 0.956 | boyd aside | -114.7 | -1.5 | 556.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 6.0 | yes all right |
| v-h5H9OhYeU | 4,200 | 41.862 | 6.432 | boyd aside | -4.8 | -234.4 | 3830.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 171.7 | 6.0 | court you're going to remain in custody until uh drug |
| v-h5H9OhYeU | 4,200 | 47.273 | 0.906 | crosstalk/mixed | -257.5 | -193.6 | 406.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 93.4 | 44.8 | and you need to |
| w1aaUws7nnQ | 3,800 | 13.536 | -235.567 | reorder | 76.2 | 418.5 | 494.7 | 0/0 | sequential | room tone/silence | breath/noise | -36.3 | 0.0 |  |
| NLsqh5bRwZM | 3,700 | 11.303 | -119.067 | reorder | -298.9 | -214.5 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | 130.4 | 0.0 |  |
| NLsqh5bRwZM | 3,700 | 26.870 | 202.167 | second exchange skipped | 229.2 | 18.2 | 247.4 | 0/0 | sequential | room tone/silence | room tone/silence | 130.4 | 4.2 | for medication of that and now he The Fear Factor for going to probation is thro |
| LVP58lQqooo | 3,600 | 20.623 | 0.7 | crosstalk/mixed | 7.7 | 543.3 | 551.0 | None/None | crossfade | breath/noise | room tone/silence | 419.4 | 6.2 | ah |
| gN1SOFiF1nU | 3,400 | 1.990 | 1.267 | pause | -32.0 | 194.0 | 481.0 | 0/0 | inserted: non-source audio | voiced sound | room tone/silence | -23.4 | 5.8 |  |
| gN1SOFiF1nU | 3,400 | 3.357 | 0.68 | crosstalk/mixed | -310.8 | 41.8 | 41.8 | 0/0 | sequential | voiced sound | room tone/silence | -124.0 | 50.0 | ask |
| gN1SOFiF1nU | 3,400 | 10.650 | 2.868 | boyd aside | -59.1 | -37.5 | 367.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 150.0 | 59.8 | it. >> All |
| gN1SOFiF1nU | 3,400 | 21.777 | 0.68 | boyd aside | -4.9 | 132.9 | 132.9 | 0/0 | sequential | voiced sound | room tone/silence | -77.2 | 20.2 | Give |
| gN1SOFiF1nU | 3,400 | 33.388 | 0.971 | boyd aside | -147.3 | -63.1 | 691.0 | 0/0 | inserted: non-source audio | voiced sound | breath/noise | -154.4 | 52.2 | be uh restitution |
| _1A8Qw_GseM | 3,400 | 40.270 | 45.333 | second exchange skipped | -304.9 | 742.5 | 742.5 | 0/0 | sequential | voiced sound | breath/noise | -402.8 | 0.2 | be honest with me they should be negative all right what do you mean should be t |
| gN1SOFiF1nU | 3,400 | 41.394 | 1.341 | boyd aside | -978.4 | -7.1 | 701.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 339.7 | 33.5 | Aldrego and |
| gN1SOFiF1nU | 3,400 | 43.542 | 1.38 | pause | 22.2 | 246.8 | 269.0 | 30/120 | sequential | breath/noise | room tone/silence | -8.9 | 8.0 |  |
| gN1SOFiF1nU | 3,400 | 44.254 | 0.56 | pause | 5.9 | 209.1 | 215.0 | 120/120 | sequential | breath/noise | breath/noise | None | 2.8 |  |
| tYNTh5NZSyA | 3,200 | 30.636 | 193.467 | second exchange skipped | -35.9 | 164.2 | 164.2 | 0/0 | sequential | voiced sound | breath/noise | -36.2 | 2.5 | understand so is there any type of class available all right so I'll order 150 h |
| Gkd-A8IwpOY | 3,100 | 4.111 | -26.514 | reorder | 14.9 | 240.1 | 319.0 | 0/0 | inserted: non-source audio | room tone/silence | breath/noise | 355.7 | 59.8 |  |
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
| wImQsddFcs4 | 3,000 | 4.341 | 1.246 | boyd aside | 0.2 | -5.7 | 146.2 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | 163.9 | 32.2 | plea. >> Okay. |
| wImQsddFcs4 | 3,000 | 20.966 | 0.24 | boyd aside | -1503.3 | -637.7 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -11.8 | 0.0 | you've |
| wImQsddFcs4 | 3,000 | 72.246 | 0.822 | crosstalk/mixed | -17.4 | -2.1 | 102.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | -507.7 | 40.5 | this |
| wImQsddFcs4 | 3,000 | 74.126 | 0.844 | crosstalk/mixed | -74.4 | -2.6 | 124.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | -18.5 | 48.8 | it |
| wImQsddFcs4 | 3,000 | 84.806 | 0.64 | boyd aside | 21.7 | -18.7 | 21.7 | 0/0 | sequential | room tone/silence | voiced sound | -54.7 | 1.0 | been |
| wImQsddFcs4 | 3,000 | 92.526 | 0.66 | pause | 71.7 | 300.3 | 372.0 | 120/120 | sequential | breath/noise | room tone/silence | 99.9 | 14.5 |  |
| MVfLy6HyAxs | 2,800 | 39.550 | 24.512 | boyd aside | -119.5 | -13.1 | 2202.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 33.8 | uas proof of employment within 30 days there should be no employment as a home h |
| Am3z8iK6IPQ | 2,700 | 1.336 | 0.746 | repeat | -3.2 | 15.3 | 361.3 | 0/80 | inserted: non-source audio | voiced sound | room tone/silence | None | 33.8 | it was |
| Am3z8iK6IPQ | 2,700 | 8.891 | 0.533 | filler | -2.4 | 21.8 | 187.8 | 10/120 | inserted: non-source audio | voiced sound | room tone/silence | None | 9.5 | and I |
| Am3z8iK6IPQ | 2,700 | 14.262 | 1.528 | boyd aside | -139.6 | -118.7 | 427.0 | 40/0 | inserted: non-source audio | voiced sound | voiced sound | None | 41.2 | apologize |
| Am3z8iK6IPQ | 2,700 | 21.768 | 0.589 | boyd aside | -0.6 | -10.3 | 188.0 | 120/120 | inserted: non-source audio | voiced sound | voiced sound | None | 8.2 | there was |
| Am3z8iK6IPQ | 2,700 | 30.294 | 0.678 | boyd aside | -14.9 | 20.9 | 197.9 | 120/60 | inserted: non-source audio | voiced sound | room tone/silence | None | 5.0 | time it |
| Am3z8iK6IPQ | 2,700 | 41.095 | 1.049 | crosstalk/mixed | -43.7 | -2.2 | 181.0 | 120/120 | inserted: non-source audio | voiced sound | voiced sound | None | 6.5 | again |
| Am3z8iK6IPQ | 2,700 | 44.254 | 1.185 | boyd aside | -80.2 | -32.5 | 284.0 | 0/60 | inserted: non-source audio | voiced sound | voiced sound | 156.6 | 32.2 | it your |
| Am3z8iK6IPQ | 2,700 | 45.348 | 0.4 | pause | 26.7 | 165.0 | 191.7 | 0/0 | sequential | breath/noise | room tone/silence | -2.9 | 52.5 |  |
| Am3z8iK6IPQ | 2,700 | 49.416 | 0.651 | repeat | 8.3 | 26.9 | 285.2 | 80/120 | inserted: non-source audio | breath/noise | room tone/silence | None | 8.0 | ma'am all right |
| q_tSHJzC1Lk | 2,400 | 9.062 | -48.849 | reorder | 62.7 | 294.1 | 356.8 | 120/120 | sequential | room tone/silence | breath/noise | -153.5 | 4.2 |  |
| l6D43gxaLgk | 2,300 | 28.377 | 37.958 | boyd aside | 365.9 | 298.0 | -17738.1 | 0/0 | inserted: overlap: both pieces audible together (mixed / long crossfade) | room tone/silence | breath/noise | 489.6 | 59.8 | driving so I'm taking away your privilege to drive once you've shown to the cour |
| 3hRCAkNnwIc | 2,200 | 2.319 | 0.5 | pause | 45.3 | 427.7 | 473.0 | None/None | crossfade | breath/noise | room tone/silence | 183.5 | 3.0 |  |
| 3hRCAkNnwIc | 2,200 | 10.120 | 3.066 | crosstalk/mixed | -93.0 | -9.6 | 406.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 57.0 | 59.8 | a uh forensic |
| 3hRCAkNnwIc | 2,200 | 17.928 | 1.46 | crosstalk/mixed | -294.1 | 0.1 | 0.1 | 0/0 | sequential | voiced sound | voiced sound | 23.7 | 0.0 | Your |
| 3hRCAkNnwIc | 2,200 | 30.388 | 0.84 | crosstalk/mixed | 1.0 | 169.0 | 170.0 | 0/0 | sequential | voiced sound | room tone/silence | 109.3 | 40.2 | just the |
| 3hRCAkNnwIc | 2,200 | 36.429 | 1.561 | boyd aside | -11.5 | -0.8 | 542.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | -226.4 | 39.8 | keep. >> I'm |
| 3hRCAkNnwIc | 2,200 | 52.869 | 1.093 | crosstalk/mixed | -95.4 | -1.4 | 253.0 | 2/0 | inserted: inserted silence | voiced sound | voiced sound | 50.2 | 40.8 | we |
| 3hRCAkNnwIc | 2,200 | 55.797 | 8.48 | crosstalk/mixed | 17.9 | 682.1 | 700.0 | 60/120 | sequential | breath/noise | breath/noise | 159.3 | 6.8 | All |
| 3hRCAkNnwIc | 2,200 | 63.209 | 1.66 | repeat | 123.8 | -24.9 | 123.8 | 0/0 | sequential | breath/noise | voiced sound | 21.3 | 0.2 | >> All right. |
| 0BS1wyWap4s | 2,000 | 24.236 | -72.6 | reorder | 77.1 | 455.8 | 532.9 | 0/0 | sequential | breath/noise | room tone/silence | -36.2 | 4.8 |  |
| YQiB_3VS95c | 1,800 | 1.407 | 2.802 | crosstalk/mixed | -542.6 | -6.1 | 462.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 47.5 | Good |
| HKnbei5Q21Y | 1,600 | 3.236 | 52.699 | second exchange skipped | 49.2 | -57.7 | 49.2 | 0/0 | sequential | room tone/silence | voiced sound | -66.5 | 0.0 | the fact I don't these stipulations you can't just cross out that you're not sti |
| HKnbei5Q21Y | 1,600 | 6.096 | 0.54 | boyd aside | 74.4 | 57.5 | 131.9 | None/None | crossfade | room tone/silence | room tone/silence | -223.5 | 1.8 | can't |
| HKnbei5Q21Y | 1,600 | 15.226 | 126.733 | second exchange skipped | 65.1 | -58.0 | 65.1 | 0/0 | sequential | breath/noise | voiced sound | -43.8 | 0.0 | >> Well, judge, she doesn't have to stipulate to her. He's pleading no contest.  |
| 0FuTFk9SMnM | 1,600 | 21.403 | 15.8 | boyd aside | -95.6 | 172.5 | 172.5 | 0/0 | sequential | voiced sound | room tone/silence | -36.2 | 1.0 | that |
| HKnbei5Q21Y | 1,600 | 22.901 | 0.92 | boyd aside | -95.4 | 93.4 | 93.4 | 0/0 | sequential | voiced sound | room tone/silence | -44.9 | 3.2 | theft with |
| HKnbei5Q21Y | 1,600 | 24.496 | 86.926 | second exchange skipped | 361.6 | 518.6 | 880.2 | 120/120 | sequential | room tone/silence | room tone/silence | -38.4 | 25.8 | don't know why she paid the amount to the Junior League because she's not stipul |
| msUQfqYkmO4 | 1,600 | 25.970 | -293.2 | reorder | 54.4 | 172.5 | 226.9 | 0/0 | sequential | room tone/silence | breath/noise | -36.3 | 1.2 |  |
| HKnbei5Q21Y | 1,600 | 26.404 | 35.512 | boyd aside | 154.5 | -78.2 | 154.5 | 0/0 | sequential | room tone/silence | voiced sound | -78.0 | 0.0 | >> Okay. We'll we'll we'll redo the paperwork. Would you accept if we just simpl |
| dDEhuM-8-tM | 1,500 | 15.126 | 0.92 | boyd aside | -95.1 | 93.0 | 93.0 | 0/0 | sequential | voiced sound | room tone/silence | None | 2.2 | theft with |
| dDEhuM-8-tM | 1,500 | 38.446 | 0.64 | pause | -105.3 | 164.3 | 164.3 | 0/0 | sequential | voiced sound | room tone/silence | -12.5 | 0.0 |  |
| dDEhuM-8-tM | 1,500 | 48.486 | 0.56 | pause | -186.3 | 93.3 | 93.3 | 0/0 | sequential | voiced sound | room tone/silence | -52.5 | 0.0 |  |
| dDEhuM-8-tM | 1,500 | 48.946 | 0.82 | filler | -57.3 | 150.3 | 150.3 | 0/0 | sequential | voiced sound | room tone/silence | -512.5 | 0.2 | um |
| dDEhuM-8-tM | 1,500 | 52.086 | 0.5 | pause | 290.9 | 19.1 | 310.0 | 120/0 | sequential | room tone/silence | breath/noise | -19.3 | 0.5 |  |
| dDEhuM-8-tM | 1,500 | 64.006 | 0.64 | pause | -53.3 | 77.3 | 77.3 | 0/0 | sequential | voiced sound | room tone/silence | 60.9 | 0.0 |  |
| dDEhuM-8-tM | 1,500 | 75.145 | 1.04 | pause | 21.3 | 245.7 | 267.0 | 30/120 | sequential | breath/noise | room tone/silence | 21.3 | 0.8 |  |
| dDEhuM-8-tM | 1,500 | 80.086 | 0.52 | pause | -50.3 | 41.3 | 41.3 | 0/0 | sequential | voiced sound | room tone/silence | -19.1 | 0.0 |  |
| TMAV8HhvxTg | 1,400 | 3.434 | 1.9 | boyd aside | -73.0 | -301.0 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -166.9 | 6.0 | uh, going |
| zif2YYKy3ik | 1,400 | 6.365 | 52.642 | second exchange skipped | 110.8 | -2601.5 | 110.8 | 120/0 | sequential | room tone/silence | breath/noise | -25.2 | 9.5 | There's to be 90 days in the Bexar County Jail as a condition of probation. And  |
| TMAV8HhvxTg | 1,400 | 14.369 | 1.22 | filler | 51.6 | 111.3 | 162.9 | 0/0 | sequential | breath/noise | room tone/silence | -135.9 | 59.8 | uh, |
| zif2YYKy3ik | 1,400 | 15.024 | 51.639 | second exchange skipped | 40.1 | -1668.8 | 328.1 | 0/0 | inserted: non-source audio | breath/noise | voiced sound | 258.4 | 16.8 | There's to be no contact with Robert Leone or Lillian Gonzalez. And there's to b |
| TMAV8HhvxTg | 1,400 | 16.494 | 1.225 | pause | -325.6 | -226.6 | 105.0 | 2/0 | inserted: non-source audio | voiced sound | voiced sound | -160.6 | 33.5 |  |
| TMAV8HhvxTg | 1,400 | 17.873 | 1.26 | pause | -175.2 | 141.2 | 141.2 | 0/0 | sequential | voiced sound | room tone/silence | -140.1 | 0.0 |  |
| TMAV8HhvxTg | 1,400 | 20.113 | 1.49 | pause | -88.5 | -101.5 | 90.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | -13.1 | 48.8 |  |
| mSOTfvpIbtE | 1,400 | 20.343 | 0.92 | crosstalk/mixed | -28.5 | 186.4 | 186.4 | 120/0 | sequential | voiced sound | breath/noise | None | 3.8 | did |
| TMAV8HhvxTg | 1,400 | 21.634 | 0.693 | boyd aside | -127.2 | -72.6 | 173.0 | 2/60 | inserted: non-source audio | voiced sound | voiced sound | None | 4.8 | 7224 |
| TMAV8HhvxTg | 1,400 | 23.333 | 0.54 | boyd aside | 290.8 | -109.8 | 290.8 | 0/0 | sequential | room tone/silence | voiced sound | -133.4 | 0.8 | Another |
| TMAV8HhvxTg | 1,400 | 26.140 | 1.3 | pause | -43.3 | 440.3 | 440.3 | 0/0 | sequential | voiced sound | room tone/silence | 93.1 | 59.8 |  |
| TMAV8HhvxTg | 1,400 | 33.400 | 1.274 | boyd aside | -24.5 | -20.5 | 674.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 400.0 | 0.8 | Ross. Then |
| mSOTfvpIbtE | 1,400 | 34.314 | 0.42 | pause | 45.4 | 471.6 | 517.0 | None/None | crossfade | breath/noise | room tone/silence | -314.0 | 1.5 |  |
| TMAV8HhvxTg | 1,400 | 38.153 | 0.76 | boyd aside | -68.2 | -40.9 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -153.4 | 0.8 | Best, |
| TMAV8HhvxTg | 1,400 | 40.193 | 6.872 | boyd aside | -308.2 | -54.4 | 2832.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 340.0 | 16.0 | Wine, and More, Chili's. So |
| zif2YYKy3ik | 1,400 | 42.702 | 1.675 | boyd aside | -15.1 | -4.4 | 215.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 274.2 | 41.8 | children. That's |
| JIC9LzC_Cfw | 1,300 | 3.288 | 0.5 | crosstalk/mixed | 64.3 | -171.3 | 64.3 | 0/0 | sequential | breath/noise | voiced sound | None | 2.8 | there |
| JIC9LzC_Cfw | 1,300 | 12.648 | 0.68 | crosstalk/mixed | -7.8 | 31.8 | 31.8 | 0/0 | sequential | voiced sound | room tone/silence | 31.5 | 2.8 | problem |
| JIC9LzC_Cfw | 1,300 | 22.408 | 0.62 | crosstalk/mixed | -218.8 | 142.8 | 142.8 | 0/0 | sequential | voiced sound | breath/noise | None | 0.2 | works |
| JIC9LzC_Cfw | 1,300 | 25.718 | 0.66 | boyd aside | 281.5 | 212.5 | 494.0 | 120/120 | sequential | room tone/silence | room tone/silence | 41.1 | 1.0 | b you |
| JIC9LzC_Cfw | 1,300 | 36.448 | 0.96 | filler | -410.8 | 89.8 | 89.8 | 0/0 | sequential | voiced sound | room tone/silence | 22.1 | 1.5 | uh |
| JIC9LzC_Cfw | 1,300 | 38.543 | 0.58 | pause | 23.4 | 110.6 | 134.0 | 60/30 | sequential | breath/noise | breath/noise | None | 1.8 |  |
| JIC9LzC_Cfw | 1,300 | 42.688 | 1.098 | filler | -104.7 | 4.4 | 202.4 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | 21.5 | 43.8 | uh |
| JIC9LzC_Cfw | 1,300 | 43.368 | 0.72 | crosstalk/mixed | -77.8 | 155.8 | 155.8 | 0/0 | sequential | voiced sound | breath/noise | -391.4 | 7.2 | was |
| JIC9LzC_Cfw | 1,300 | 45.178 | 59.855 | second exchange skipped | 406.1 | -23.9 | 406.1 | 0/0 | sequential | room tone/silence | voiced sound | -32.5 | 0.0 | He doesn't really have the support. All the support is actually in Spokane uh wh |
| JIC9LzC_Cfw | 1,300 | 49.713 | 0.6 | crosstalk/mixed | -436.8 | 124.8 | 124.8 | 0/0 | sequential | voiced sound | breath/noise | 36.8 | 0.0 | uh that |
| JIC9LzC_Cfw | 1,300 | 51.753 | 1.2 | crosstalk/mixed | -24.0 | 106.0 | 106.0 | 0/0 | sequential | voiced sound | room tone/silence | -1.1 | 3.2 | that |
| JIC9LzC_Cfw | 1,300 | 60.753 | 0.56 | filler | -201.8 | -22.2 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | 7.8 | 0.0 | Um |
| JIC9LzC_Cfw | 1,300 | 64.888 | 0.58 | pause | 31.6 | 237.4 | 269.0 | 0/0 | sequential | breath/noise | room tone/silence | 76.6 | 59.8 |  |
| H49AZzykPQg | 1,200 | 2.008 | 24.068 | boyd aside | 18.0 | -27.0 | 226.0 | 40/0 | inserted: inserted silence | breath/noise | voiced sound | 191.8 | 2.0 | Honor. Counsel, have you received all discovery? Did you review it with your cli |
| 1bLaTFt8ukA | 1,200 | 8.204 | 1.336 | boyd aside | -535.5 | -3.4 | 635.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | -329.3 | 35.0 | great and I |
| H49AZzykPQg | 1,200 | 10.656 | 0.6 | pause | -3.9 | -43.1 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -22.9 | 0.0 |  |
| 1bLaTFt8ukA | 1,200 | 12.697 | 0.133 | boyd aside | -5.3 | 161.9 | 161.9 | 120/0 | sequential | voiced sound | room tone/silence | None | 3.2 | the |
| 1bLaTFt8ukA | 1,200 | 15.626 | 0.067 | filler | 71.4 | 152.9 | 224.3 | 120/0 | sequential | room tone/silence | room tone/silence | None | 4.0 | I |
| H49AZzykPQg | 1,200 | 17.675 | 12.262 | boyd aside | -595.5 | 1.8 | 1103.8 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 59.8 | it to be opposite. No objection, Your Honor. All right, did you review the court |
| 1bLaTFt8ukA | 1,200 | 21.345 | 2.761 | boyd aside | 96.3 | -69.0 | 2256.3 | 0/60 | inserted: non-source audio | room tone/silence | voiced sound | None | 59.8 | no no how long did you have this vehicle almost |
| 1bLaTFt8ukA | 1,200 | 24.279 | 0.3 | crosstalk/mixed | 23.2 | 123.5 | 146.7 | 120/0 | sequential | breath/noise | room tone/silence | -321.7 | 17.5 | did |
| 1bLaTFt8ukA | 1,200 | 25.489 | 0.557 | pause | -93.4 | -4.9 | 257.0 | 120/60 | inserted: non-source audio | voiced sound | voiced sound | -230.5 | 2.5 |  |
| 1bLaTFt8ukA | 1,200 | 26.335 | 0.187 | pause | -10.3 | 229.4 | 229.4 | None/None | crossfade | voiced sound | room tone/silence | 692.2 | 4.5 |  |
| 1bLaTFt8ukA | 1,200 | 26.978 | 0.234 | filler | 28.9 | 153.6 | 182.5 | 120/0 | sequential | breath/noise | room tone/silence | 48.9 | 6.8 | so |
| H49AZzykPQg | 1,200 | 30.713 | 124.324 | second exchange skipped | 25.8 | -10.5 | 329.8 | 0/0 | inserted: inserted silence | breath/noise | voiced sound | 287.2 | 32.2 | If you have a plea with the state, the court does not have to follow your plea.  |
| 1bLaTFt8ukA | 1,200 | 32.233 | 0.834 | crosstalk/mixed | 26.8 | 560.7 | 186.5 | 120/0 | inserted: overlap: both pieces audible together (mixed / long crossfade) | breath/noise | room tone/silence | None | 32.5 | insurance |
| H49AZzykPQg | 1,200 | 34.956 | 67.667 | second exchange skipped | 135.7 | -2511.8 | 402.7 | 0/0 | inserted: non-source audio | breath/noise | voiced sound | 11.1 | 32.0 | any evidence? She objects to the exhibit one and all of that. No objection, your |
| H49AZzykPQg | 1,200 | 37.681 | 10.12 | boyd aside | -31.1 | -99.9 | 0.0 | 10/30 | sequential | voiced sound | voiced sound | -14.1 | 1.5 | will defer finding of guilt, as you've applied for deferred adjudication. Are yo |
| 1bLaTFt8ukA | 1,200 | 38.465 | 0.567 | boyd aside | -215.4 | -32.8 | 0.0 | 40/120 | sequential | voiced sound | voiced sound | 274.0 | 1.0 | that |
| 1bLaTFt8ukA | 1,200 | 39.689 | 0.303 | pause | -78.2 | 18.9 | 255.9 | 120/60 | inserted: non-source audio | voiced sound | room tone/silence | None | 15.2 |  |
| 1bLaTFt8ukA | 1,200 | 43.320 | 0.133 | pause | 28.7 | 125.8 | 154.5 | 120/120 | sequential | room tone/silence | room tone/silence | 323.6 | 3.0 |  |
| 1bLaTFt8ukA | 1,200 | 44.339 | 0.334 | boyd aside | 50.3 | 122.0 | 172.3 | 120/120 | sequential | breath/noise | room tone/silence | -28.1 | 1.2 | if |
| 1bLaTFt8ukA | 1,200 | 45.479 | 0.214 | pause | 232.8 | 63.5 | 296.3 | None/None | crossfade | room tone/silence | room tone/silence | None | 8.8 |  |
| H49AZzykPQg | 1,200 | 50.376 | 0.52 | lawyer | 46.3 | -16.3 | 46.3 | 0/0 | sequential | room tone/silence | voiced sound | -9.5 | 1.2 | or the state of |
| 1bLaTFt8ukA | 1,200 | 50.627 | 0.54 | boyd aside | -38.9 | 31.9 | 204.9 | 0/120 | inserted: non-source audio | voiced sound | room tone/silence | None | 1.0 | if |
| 1bLaTFt8ukA | 1,200 | 52.079 | 0.4 | filler | 335.9 | -252.4 | 335.9 | 0/0 | sequential | room tone/silence | voiced sound | 72.8 | 11.8 | you |
| H49AZzykPQg | 1,200 | 54.106 | 0.991 | boyd aside | 36.1 | -15.7 | 247.1 | 50/0 | inserted: inserted silence | breath/noise | voiced sound | 194.0 | 3.0 | Spell |
| 1bLaTFt8ukA | 1,200 | 55.404 | 0.2 | filler | 141.4 | -5.6 | 141.4 | 0/0 | sequential | breath/noise | voiced sound | -82.5 | 39.8 | and |
| 1bLaTFt8ukA | 1,200 | 56.527 | 0.567 | pause | 27.0 | 133.8 | 160.8 | 120/0 | sequential | breath/noise | room tone/silence | None | 2.8 |  |
| H49AZzykPQg | 1,200 | 58.256 | 4.18 | repeat | 121.3 | -12.3 | 121.3 | 0/0 | sequential | breath/noise | voiced sound | -22.9 | 0.0 | Yes. All right. |
| 1bLaTFt8ukA | 1,200 | 58.299 | 0.133 | boyd aside | 100.7 | 2.8 | 103.5 | 0/120 | sequential | room tone/silence | voiced sound | 392.7 | 5.0 | have |
| 1bLaTFt8ukA | 1,200 | 60.014 | 0.2 | boyd aside | -35.8 | 188.6 | 188.6 | 120/0 | sequential | voiced sound | room tone/silence | 112.3 | 2.2 | they |
| H49AZzykPQg | 1,200 | 60.167 | 3.498 | repeat | -23.8 | -1.4 | 398.0 | 0/0 | inserted: inserted silence | voiced sound | voiced sound | 299.6 | 39.5 | Former friend. Former friend. Former, |
| H49AZzykPQg | 1,200 | 62.916 | 0.6 | boyd aside | 40.3 | 132.7 | 173.0 | 0/0 | sequential | breath/noise | breath/noise | -16.2 | 0.2 | And the |
| 1bLaTFt8ukA | 1,200 | 65.114 | 0.234 | pause | -7.6 | 172.1 | 172.1 | 120/0 | sequential | voiced sound | room tone/silence | 217.6 | 3.8 |  |
| 1bLaTFt8ukA | 1,200 | 66.002 | 0.133 | pause | 67.1 | 103.4 | 170.5 | 0/0 | sequential | room tone/silence | breath/noise | -36.5 | 37.5 |  |
| H49AZzykPQg | 1,200 | 67.330 | 2.395 | boyd aside | -1.9 | -11.2 | 1195.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 236.8 | 59.8 | All right. Uh Ms. |
| H49AZzykPQg | 1,200 | 69.430 | 0.98 | boyd aside | 36.7 | 224.3 | 261.0 | 0/0 | sequential | breath/noise | breath/noise | None | 59.8 | there's |
| 1bLaTFt8ukA | 1,200 | 73.234 | 1.9 | boyd aside | -79.9 | 42.6 | 1509.6 | 120/0 | inserted: non-source audio | voiced sound | room tone/silence | None | 59.8 | no I don't right now all right does |
| H49AZzykPQg | 1,200 | 74.642 | 2.66 | pause | -1.3 | 350.3 | 350.3 | None/None | crossfade | voiced sound | breath/noise | None | 26.0 |  |
| 1bLaTFt8ukA | 1,200 | 75.770 | 2.778 | boyd aside | -31.2 | -3.2 | 2144.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | -261.0 | 43.2 | no she doesn't she uh step does oh your |
| H49AZzykPQg | 1,200 | 77.451 | 3.985 | repeat | 8.7 | -314.5 | 2233.7 | 50/0 | inserted: non-source audio | breath/noise | voiced sound | None | 21.8 | Proof of employment within 45 mm, since |
| 1bLaTFt8ukA | 1,200 | 79.537 | 0.254 | boyd aside | -1.0 | -5.5 | 153.0 | 60/0 | inserted: non-source audio | voiced sound | voiced sound | None | 38.8 | and does |
| 1bLaTFt8ukA | 1,200 | 81.669 | 1.8 | boyd aside | -45.2 | 3.3 | 1369.3 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | None | 44.8 | no she doesn't J all right |
| 1bLaTFt8ukA | 1,200 | 84.820 | 0.585 | crosstalk/mixed | -40.5 | 84.0 | 536.0 | 120/0 | inserted: non-source audio | voiced sound | room tone/silence | 665.7 | 59.8 | stepfather |
| H49AZzykPQg | 1,200 | 86.908 | 3.42 | boyd aside | 18.7 | -9.0 | 1178.7 | 0/0 | inserted: non-source audio | breath/noise | voiced sound | None | 41.5 | Regular reporting by |
| 1bLaTFt8ukA | 1,200 | 88.837 | 0.369 | filler | -43.5 | 20.7 | 189.7 | 120/80 | inserted: non-source audio | voiced sound | room tone/silence | None | 4.8 | and |
| 1bLaTFt8ukA | 1,200 | 90.429 | 0.1 | boyd aside | 126.3 | 52.6 | 178.9 | 0/120 | sequential | room tone/silence | room tone/silence | 395.4 | 3.0 | somebody |
| H49AZzykPQg | 1,200 | 91.756 | 0.96 | boyd aside | -333.8 | 109.8 | 109.8 | 0/0 | sequential | voiced sound | room tone/silence | 10.9 | 0.0 | TAP |
| H49AZzykPQg | 1,200 | 94.336 | 0.94 | boyd aside | 225.2 | -222.2 | 225.2 | 0/0 | sequential | breath/noise | voiced sound | None | 0.0 | Uh follow |
| 1bLaTFt8ukA | 1,200 | 94.639 | 0.1 | boyd aside | 91.4 | 161.4 | 252.8 | 120/0 | sequential | room tone/silence | room tone/silence | 89.2 | 4.0 | then |
| 1bLaTFt8ukA | 1,200 | 97.125 | 0.08 | pause | 229.0 | 24.8 | 253.8 | None/None | crossfade | room tone/silence | room tone/silence | None | 5.5 |  |
| 1bLaTFt8ukA | 1,200 | 98.958 | 1.194 | crosstalk/mixed | -64.7 | -4.8 | 227.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | None | 34.8 | title |
| H49AZzykPQg | 1,200 | 99.725 | 5.78 | crosstalk/mixed | 13.5 | 128.5 | 142.0 | 30/120 | sequential | breath/noise | room tone/silence | None | 2.8 | If you're |
| 1bLaTFt8ukA | 1,200 | 100.847 | 2.259 | boyd aside | -77.1 | -279.0 | 1892.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | None | 34.5 | but hey I got a great deal you see |
| 1bLaTFt8ukA | 1,200 | 103.572 | 0.55 | pause | -107.3 | -5.5 | 183.0 | 120/50 | inserted: non-source audio | voiced sound | voiced sound | None | 1.0 |  |
| 1bLaTFt8ukA | 1,200 | 104.414 | 36.434 | boyd aside | -8.0 | -20.6 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | None | 31.5 | going is there an amount to pay for the complainant I guess it's amount for use  |
| H49AZzykPQg | 1,200 | 104.979 | 1.82 | repeat | 4.5 | 72.5 | 77.0 | 50/120 | sequential | breath/noise | room tone/silence | None | 2.2 | All right. |
| H49AZzykPQg | 1,200 | 107.433 | 4.258 | repeat | -0.1 | -126.1 | 1358.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 44.8 | one time per week until |
| 1bLaTFt8ukA | 1,200 | 107.480 | 0.114 | crosstalk/mixed | 240.9 | 46.6 | 287.5 | None/None | crossfade | breath/noise | room tone/silence | 394.7 | 4.0 | thank |
| 1bLaTFt8ukA | 1,200 | 107.876 | 0.801 | crosstalk/mixed | -34.8 | 143.0 | 143.0 | 0/0 | sequential | voiced sound | room tone/silence | -2.1 | 56.8 | you three |
| H49AZzykPQg | 1,200 | 109.944 | 2.62 | crosstalk/mixed | 13.5 | 142.5 | 156.0 | 0/0 | sequential | breath/noise | breath/noise | 89.3 | 56.5 | Field |
| 1bLaTFt8ukA | 1,200 | 110.080 | 1.201 | boyd aside | 53.7 | 102.2 | 155.9 | 120/0 | sequential | breath/noise | room tone/silence | None | 11.0 | adjudication there's |
| 1bLaTFt8ukA | 1,200 | 112.287 | 96.634 | second exchange skipped | -53.9 | 133.0 | 133.0 | 120/0 | sequential | voiced sound | room tone/silence | None | 2.8 | any to Francis party h rty y 120 hours of community service restitution I'll ord |
| 1bLaTFt8ukA | 1,200 | 113.253 | 0.29 | boyd aside | -17.8 | -2.2 | 223.0 | 30/0 | inserted: non-source audio | voiced sound | voiced sound | None | 36.8 | drive |
| 1bLaTFt8ukA | 1,200 | 115.938 | 0.3 | crosstalk/mixed | 65.0 | 119.8 | 184.8 | 120/0 | sequential | room tone/silence | room tone/silence | None | 4.8 | do |
| 1bLaTFt8ukA | 1,200 | 123.950 | 1.033 | boyd aside | -393.4 | -263.2 | 799.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | -193.0 | 21.8 | understand sure |
| 1bLaTFt8ukA | 1,200 | 127.303 | 0.133 | boyd aside | -8.2 | 153.7 | 153.7 | 120/0 | sequential | voiced sound | room tone/silence | None | 3.8 | if |
| 1bLaTFt8ukA | 1,200 | 129.349 | 0.067 | filler | 137.1 | 76.1 | 213.2 | 120/120 | sequential | room tone/silence | room tone/silence | None | 4.2 | and |
| 1bLaTFt8ukA | 1,200 | 131.728 | 1.888 | boyd aside | -29.9 | -4.6 | 1488.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 370.8 | 37.0 | they're gonna have an issue we had |
| H49AZzykPQg | 1,200 | 133.438 | 2.22 | pause | 63.4 | 309.5 | 372.9 | None/None | crossfade | breath/noise | room tone/silence | None | 29.5 |  |
| 1bLaTFt8ukA | 1,200 | 135.465 | 1.2 | crosstalk/mixed | -128.6 | -7.4 | 266.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 204.3 | 36.0 | about a |
| 1bLaTFt8ukA | 1,200 | 136.407 | 0.334 | boyd aside | -38.9 | 153.2 | 153.2 | 2/40 | sequential | voiced sound | room tone/silence | None | 1.0 | ended |
| H49AZzykPQg | 1,200 | 136.463 | 4.98 | boyd aside | 28.0 | 221.0 | 249.0 | 120/120 | sequential | breath/noise | breath/noise | 4.2 | 2.5 | Uh take |
| 1bLaTFt8ukA | 1,200 | 137.747 | 0.067 | pause | -66.6 | 167.9 | 167.9 | 120/0 | sequential | voiced sound | breath/noise | None | 3.0 |  |
| 1bLaTFt8ukA | 1,200 | 139.255 | 0.067 | pause | -6.7 | 180.0 | 180.0 | 120/0 | sequential | voiced sound | room tone/silence | None | 4.2 |  |
| 1bLaTFt8ukA | 1,200 | 141.107 | 0.1 | pause | -10.7 | 187.7 | 187.7 | 120/0 | sequential | voiced sound | room tone/silence | None | 4.5 |  |
| H49AZzykPQg | 1,200 | 141.956 | 0.68 | filler | -16.5 | 34.4 | 34.4 | 0/0 | sequential | voiced sound | room tone/silence | -22.7 | 5.2 | Uh |
| H49AZzykPQg | 1,200 | 142.696 | 26.3 | boyd aside | -944.7 | -45.3 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -295.6 | 0.0 | a request for anything else? No judge. Is there anything else you need from the  |
| 1bLaTFt8ukA | 1,200 | 142.798 | 0.067 | pause | -12.7 | 179.9 | 179.9 | 120/0 | sequential | voiced sound | room tone/silence | None | 3.8 |  |
| H49AZzykPQg | 1,200 | 143.756 | 7.52 | boyd aside | -779.4 | 109.4 | 109.4 | 0/0 | sequential | voiced sound | room tone/silence | -22.7 | 2.0 | thing, in this court, to be successful on probation, communication is key. If th |
| 1bLaTFt8ukA | 1,200 | 144.214 | 0.4 | filler | 66.4 | 131.2 | 197.6 | 120/0 | sequential | room tone/silence | room tone/silence | 196.5 | 2.8 | and |
| 1bLaTFt8ukA | 1,200 | 146.706 | 0.673 | filler | -76.9 | 30.1 | 202.1 | 120/80 | inserted: non-source audio | voiced sound | room tone/silence | 374.5 | 4.8 | you |
| 1bLaTFt8ukA | 1,200 | 147.719 | 0.1 | pause | 58.3 | 146.6 | 204.9 | 2/40 | sequential | breath/noise | room tone/silence | 29.1 | 1.0 |  |
| hetunRm8zo0 | 1,100 | 1.618 | 0.234 | crosstalk/mixed | 74.9 | 96.5 | 171.4 | 120/120 | sequential | room tone/silence | room tone/silence | 50.0 | 8.0 | her |
| FOaboQ_fVFM | 1,100 | 1.828 | -97.15 | reorder | -22.9 | -266.8 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -61.6 | 0.0 |  |
| hetunRm8zo0 | 1,100 | 3.135 | 12.578 | boyd aside | 88.2 | 22.7 | 1988.9 | 0/60 | inserted: non-source audio | room tone/silence | breath/noise | -398.9 | 59.8 | M she's obviously not available so what are you asking for I'm asking judge if I |
| bf8Be-KQNlU | 1,100 | 6.453 | 5.12 | boyd aside | -1290.2 | 120.1 | 120.1 | 0/0 | sequential | voiced sound | room tone/silence | 13.4 | 0.0 | I have parties announce for the state of Texas? >> Are |
| hetunRm8zo0 | 1,100 | 7.842 | 8.4 | crosstalk/mixed | 18.8 | 112.0 | 130.8 | 120/0 | sequential | breath/noise | breath/noise | None | 4.5 | possible at least two weeks to give her an opportunity to I'll bring |
| bf8Be-KQNlU | 1,100 | 8.352 | 88.76 | second exchange skipped | 222.5 | 127.5 | 350.0 | 120/120 | sequential | breath/noise | room tone/silence | 414.8 | 1.0 | >> Council, are there any applications? >> No. >> Mr. um Garza, did you receive  |
| hetunRm8zo0 | 1,100 | 9.341 | 1.701 | crosstalk/mixed | 152.2 | -4.7 | 152.2 | 120/5 | sequential | breath/noise | voiced sound | None | 1.0 | week I'm |
| FOaboQ_fVFM | 1,100 | 10.703 | 49.629 | second exchange skipped | -1105.8 | -38.8 | 0.0 | None/None | crossfade | voiced sound | voiced sound | -35.9 | 0.5 | I have parties announced? >> And for the defense. >> Good morning, Judge Alonso  |
| hetunRm8zo0 | 1,100 | 13.450 | 1.939 | crosstalk/mixed | -10.0 | -2.7 | 571.0 | 80/0 | inserted: non-source audio | voiced sound | voiced sound | -303.2 | 32.2 | take |
| hetunRm8zo0 | 1,100 | 14.234 | 0.299 | pause | -17.0 | 27.4 | 192.4 | 80/60 | inserted: non-source audio | voiced sound | breath/noise | -386.4 | 7.2 |  |
| hetunRm8zo0 | 1,100 | 14.651 | 0.467 | crosstalk/mixed | -17.3 | 182.2 | 182.2 | 0/0 | sequential | voiced sound | room tone/silence | -2.9 | 12.2 | to |
| bf8Be-KQNlU | 1,100 | 18.823 | 70.28 | second exchange skipped | 310.8 | 143.1 | 453.9 | 120/120 | sequential | room tone/silence | room tone/silence | 43.5 | 0.0 | you have a plea with the state, the court does not have to follow your plea. If  |
| hetunRm8zo0 | 1,100 | 19.501 | 2.139 | crosstalk/mixed | 21.4 | -2.1 | 591.4 | 120/0 | inserted: non-source audio | breath/noise | voiced sound | None | 43.8 | no |
| bf8Be-KQNlU | 1,100 | 19.733 | 2.88 | boyd aside | -14.1 | 76.1 | 76.1 | 0/0 | sequential | voiced sound | room tone/silence | 66.8 | 54.8 | punishment is be assessed at 8 years in the prison. There's |
| hetunRm8zo0 | 1,100 | 20.488 | 0.166 | filler | -6.6 | 85.3 | 185.3 | 80/0 | inserted: non-source audio | voiced sound | breath/noise | None | 59.8 | you |
| hetunRm8zo0 | 1,100 | 23.229 | 0.434 | crosstalk/mixed | -68.4 | 170.6 | 170.6 | 120/0 | sequential | voiced sound | breath/noise | 361.5 | 6.0 | when |
| hetunRm8zo0 | 1,100 | 25.217 | 0.614 | repeat | 233.5 | 41.5 | 275.0 | None/None | crossfade | room tone/silence | room tone/silence | None | 10.5 | I tell |
| hetunRm8zo0 | 1,100 | 25.863 | 0.133 | repeat | 17.2 | 143.3 | 160.5 | 0/0 | sequential | breath/noise | room tone/silence | 163.5 | 59.8 | you got |
| hetunRm8zo0 | 1,100 | 28.978 | 0.2 | pause | 50.4 | 145.4 | 195.8 | 120/0 | sequential | breath/noise | room tone/silence | None | 3.0 |  |
| FOaboQ_fVFM | 1,100 | 29.476 | 3.247 | boyd aside | -686.5 | -1.4 | 0.0 | 0/60 | sequential | voiced sound | voiced sound | -9.6 | 0.0 | that you? >> All right. State |
| hetunRm8zo0 | 1,100 | 31.960 | 0.167 | pause | 11.3 | 200.8 | 212.1 | 120/0 | sequential | breath/noise | room tone/silence | None | 6.2 |  |
| bf8Be-KQNlU | 1,100 | 34.533 | 38.68 | boyd aside | 344.8 | -41.9 | 344.8 | 0/0 | sequential | room tone/silence | voiced sound | 33.5 | 1.8 | you understand with an affirmative finding of family violence, you're not allowe |
| hetunRm8zo0 | 1,100 | 38.303 | 0.334 | filler | 13.8 | 127.5 | 141.3 | 120/0 | sequential | room tone/silence | room tone/silence | None | 5.0 | and |
| bf8Be-KQNlU | 1,100 | 39.573 | 79.08 | second exchange skipped | -35.2 | 155.2 | 155.2 | 0/0 | sequential | voiced sound | room tone/silence | 26.9 | 0.2 | any evidence? >> Yes, your honor. At this time, state ordered into evidence at e |
| hetunRm8zo0 | 1,100 | 41.214 | -0.154 | pause | 98.1 | 19.8 | -103.1 | 0/120 | inserted: overlap: both pieces audible together (mixed / long crossfade) | breath/noise | room tone/silence | None | 59.8 |  |
| hetunRm8zo0 | 1,100 | 42.455 | 0.652 | boyd aside | -91.3 | 23.6 | 208.6 | 120/60 | inserted: non-source audio | voiced sound | room tone/silence | None | 5.2 | y'all |
| hetunRm8zo0 | 1,100 | 43.569 | 1.268 | crosstalk/mixed | -60.0 | 142.1 | 142.1 | 0/0 | sequential | voiced sound | room tone/silence | 107.7 | 59.8 | there all |
| hetunRm8zo0 | 1,100 | 43.991 | 0.1 | pause | -22.2 | 150.1 | 150.1 | 120/0 | sequential | voiced sound | breath/noise | -314.1 | 3.2 |  |
| hetunRm8zo0 | 1,100 | 45.682 | 0.639 | boyd aside | -95.9 | -6.0 | 205.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | None | 39.5 | then |
| X6HmQxgMlOo | 1,100 | 45.813 | 144.266 | second exchange skipped | -767.9 | -604.6 | -1734.0 | 0/0 | inserted: overlap: both pieces audible together (mixed / long crossfade) | voiced sound | voiced sound | None | 35.0 | not addressing the mental health issues? I don't know that, Judge. All right, ca |
| FOaboQ_fVFM | 1,100 | 46.116 | 5.131 | boyd aside | -7.6 | -33.7 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -49.6 | 0.0 | >> True. >> True. >> Any objections? >> No objections. Did you |
| hetunRm8zo0 | 1,100 | 48.669 | 0.1 | filler | -27.0 | 156.9 | 156.9 | 120/0 | sequential | voiced sound | breath/noise | None | 3.8 | and |
| hetunRm8zo0 | 1,100 | 50.636 | 0.868 | boyd aside | -22.1 | 170.6 | 170.6 | 120/0 | sequential | voiced sound | room tone/silence | -219.3 | 8.2 | but things |
| bf8Be-KQNlU | 1,100 | 50.943 | 2.82 | crosstalk/mixed | 64.1 | 239.9 | 304.0 | 120/120 | sequential | room tone/silence | room tone/silence | 157.5 | 0.0 | >> Ask the court to follow the agreement. |
| hetunRm8zo0 | 1,100 | 51.929 | 0.147 | pause | 39.8 | 233.3 | 273.1 | None/None | crossfade | breath/noise | room tone/silence | None | 5.8 |  |
| FOaboQ_fVFM | 1,100 | 57.807 | 1.005 | boyd aside | 45.3 | -35.2 | 45.3 | 0/0 | sequential | breath/noise | voiced sound | -40.3 | 31.2 | eight? Court |
| hetunRm8zo0 | 1,100 | 57.864 | 0.242 | filler | -17.4 | 30.3 | 205.3 | 120/50 | inserted: non-source audio | voiced sound | room tone/silence | 293.6 | 12.8 | and you know |
| hetunRm8zo0 | 1,100 | 59.768 | 0.147 | filler | 266.2 | 41.9 | 308.1 | None/None | crossfade | room tone/silence | room tone/silence | None | 9.5 | I |
| FOaboQ_fVFM | 1,100 | 60.090 | 16.022 | boyd aside | -1123.2 | -87.2 | 0.0 | 0/40 | sequential | voiced sound | voiced sound | -22.9 | 0.0 | there proposed agreement? >> No. Judge is requesting that you and based on thing |
| hetunRm8zo0 | 1,100 | 65.395 | 0.1 | filler | 40.0 | 134.9 | 174.9 | 120/0 | sequential | room tone/silence | room tone/silence | None | 2.2 | know |
| hetunRm8zo0 | 1,100 | 67.857 | 1.265 | repeat | -18.0 | -2.5 | 1065.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 577.8 | 45.2 | I'm like no we're not |
| FOaboQ_fVFM | 1,100 | 68.730 | 7.66 | boyd aside | 45.2 | -136.4 | 45.2 | 0/0 | sequential | breath/noise | voiced sound | -29.6 | 0.0 | Um >> All right. So, uh probation. Yes, judge. >> Is |
| hetunRm8zo0 | 1,100 | 70.611 | 0.1 | boyd aside | 89.1 | -14.2 | 89.1 | 120/120 | sequential | room tone/silence | voiced sound | 259.7 | 1.2 | you're |
| hetunRm8zo0 | 1,100 | 73.147 | 0.447 | crosstalk/mixed | 250.2 | 33.5 | 283.7 | None/None | crossfade | room tone/silence | room tone/silence | None | 2.5 | we're |
| bf8Be-KQNlU | 1,100 | 77.170 | 2.1 | crosstalk/mixed | 152.5 | 11.5 | 164.0 | 120/20 | sequential | breath/noise | breath/noise | None | 15.5 | uh a |
| hetunRm8zo0 | 1,100 | 78.675 | 0.08 | pause | 227.7 | 65.1 | 292.8 | None/None | crossfade | room tone/silence | room tone/silence | None | 5.2 |  |
| hetunRm8zo0 | 1,100 | 80.571 | 0.267 | filler | 198.7 | -1.6 | 198.7 | 0/0 | sequential | room tone/silence | voiced sound | None | 16.0 | I |
| FOaboQ_fVFM | 1,100 | 82.841 | 2.435 | crosstalk/mixed | -172.0 | -0.5 | 575.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 35.0 | SAT. Um once |
| bf8Be-KQNlU | 1,100 | 84.713 | 2.18 | pause | 221.8 | -35.8 | 221.8 | 0/0 | sequential | breath/noise | voiced sound | -413.1 | 0.0 |  |
| FOaboQ_fVFM | 1,100 | 85.242 | 6.935 | crosstalk/mixed | 35.4 | -221.0 | 35.4 | 0/0 | sequential | breath/noise | voiced sound | -41.6 | 0.0 | um I did look over previous information from the last MTR. This |
| hetunRm8zo0 | 1,100 | 85.303 | 1.474 | boyd aside | 4.9 | 76.3 | 520.2 | 120/0 | inserted: non-source audio | breath/noise | breath/noise | 349.2 | 59.8 | here so |
| hetunRm8zo0 | 1,100 | 87.532 | 1.494 | crosstalk/mixed | -84.6 | -3.1 | 226.0 | 50/0 | inserted: non-source audio | voiced sound | voiced sound | -345.0 | 40.5 | alive |
| FOaboQ_fVFM | 1,100 | 88.367 | 1.24 | pause | -249.6 | 61.6 | 61.6 | 0/0 | sequential | voiced sound | room tone/silence | None | 0.0 |  |
| hetunRm8zo0 | 1,100 | 88.952 | 1.028 | boyd aside | -88.0 | -13.7 | 427.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 270.7 | 38.5 | do me |
| bf8Be-KQNlU | 1,100 | 89.700 | 1.02 | pause | 5.0 | 283.0 | 288.0 | 0/0 | sequential | breath/noise | room tone/silence | 333.0 | 59.8 |  |
| hetunRm8zo0 | 1,100 | 90.224 | 0.273 | repeat | -107.6 | 26.2 | 199.2 | 120/80 | inserted: non-source audio | voiced sound | room tone/silence | 166.7 | 2.0 | I always |
| bf8Be-KQNlU | 1,100 | 91.252 | 6.684 | boyd aside | -77.7 | -6.6 | 2244.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 32.8 | is? Let me give you an example. If |
| FOaboQ_fVFM | 1,100 | 91.687 | 0.56 | crosstalk/mixed | -128.6 | 35.6 | 35.6 | 0/0 | sequential | voiced sound | room tone/silence | None | 0.0 | she |
| hetunRm8zo0 | 1,100 | 92.077 | 0.543 | repeat | 21.1 | 5.8 | 135.9 | 120/120 | inserted: non-source audio | breath/noise | breath/noise | None | 1.8 | I want |
| FOaboQ_fVFM | 1,100 | 94.479 | 2.413 | crosstalk/mixed | 369.3 | -5.6 | 369.3 | 0/0 | sequential | breath/noise | voiced sound | -45.6 | 0.0 | She wasn't accepted into NS. She |
| FOaboQ_fVFM | 1,100 | 97.354 | 0.68 | pause | -152.6 | 91.6 | 91.6 | 0/0 | sequential | voiced sound | room tone/silence | None | 0.0 |  |
| hetunRm8zo0 | 1,100 | 97.830 | 0.467 | filler | -7.5 | 178.4 | 178.4 | 120/0 | sequential | voiced sound | room tone/silence | None | 2.5 | I |
| bf8Be-KQNlU | 1,100 | 98.588 | 0.54 | crosstalk/mixed | -0.7 | 693.7 | 693.7 | None/None | crossfade | voiced sound | room tone/silence | None | 6.2 | me |
| hetunRm8zo0 | 1,100 | 100.408 | 0.991 | boyd aside | -56.1 | -416.6 | 590.0 | 120/5 | inserted: non-source audio | voiced sound | voiced sound | 492.6 | 0.8 | just |
| bf8Be-KQNlU | 1,100 | 102.067 | 1.3 | pause | -13.1 | 302.1 | 302.1 | None/None | crossfade | voiced sound | room tone/silence | None | 7.8 |  |
| hetunRm8zo0 | 1,100 | 103.809 | 2.859 | boyd aside | -9.0 | -8.4 | 1592.0 | 80/0 | inserted: non-source audio | voiced sound | voiced sound | None | 39.0 | possible and as my brother says wait |
| hetunRm8zo0 | 1,100 | 108.199 | 0.4 | boyd aside | 17.4 | 173.3 | 190.7 | 120/0 | sequential | breath/noise | room tone/silence | None | 6.5 | I'm |
| FOaboQ_fVFM | 1,100 | 110.534 | 2.5 | crosstalk/mixed | 232.3 | 73.6 | 305.9 | 0/0 | sequential | room tone/silence | breath/noise | 33.0 | 59.8 | her |
| hetunRm8zo0 | 1,100 | 114.400 | 0.851 | boyd aside | -22.5 | -15.1 | 650.0 | 0/5 | inserted: non-source audio | voiced sound | voiced sound | -85.8 | 30.0 | so we can |
| bf8Be-KQNlU | 1,100 | 150.953 | 0.5 | filler | 179.1 | 65.8 | 244.9 | 0/0 | sequential | room tone/silence | room tone/silence | 113.3 | 59.8 | You |
| 9ESig5axUhg | 1,000 | 1.006 | -373.921 | reorder | -232.7 | -479.2 | 118.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 60.4 | 5.8 |  |
| 9ESig5axUhg | 1,000 | 7.520 | 5.12 | boyd aside | -1290.2 | 120.1 | 120.1 | 0/0 | sequential | voiced sound | room tone/silence | -19.9 | 0.0 | I have parties announce for the state of Texas? >> Are |
| l4tloMGqQUc | 1,000 | 8.754 | 5.28 | boyd aside | 271.7 | 107.3 | 379.0 | 0/0 | sequential | room tone/silence | breath/noise | None | 34.0 | I have parties announce for the state? >> This is for Mr. Nunes. >> And |
| 9ESig5axUhg | 1,000 | 9.418 | 88.76 | second exchange skipped | 222.5 | 127.5 | 350.0 | 120/120 | sequential | breath/noise | room tone/silence | 381.5 | 2.8 | >> Council, are there any applications? >> No. >> Mr. um Garza, did you receive  |
| l4tloMGqQUc | 1,000 | 11.095 | 44.22 | boyd aside | 193.1 | 15.9 | 209.0 | 0/0 | sequential | breath/noise | room tone/silence | -27.8 | 53.5 | >> Council, have you received all discovery? Did you review with your client? >> |
| 540yUwmRIRI | 1,000 | 14.880 | 0.685 | crosstalk/mixed | -53.2 | 0.0 | 85.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 59.8 | based on |
| 9ESig5axUhg | 1,000 | 19.895 | 70.28 | second exchange skipped | 315.8 | 138.1 | 453.9 | 120/80 | sequential | room tone/silence | room tone/silence | 5.1 | 5.5 | you have a plea with the state, the court does not have to follow your plea. If  |
| 9ESig5axUhg | 1,000 | 20.800 | 2.88 | boyd aside | -14.1 | 76.1 | 76.1 | 0/0 | sequential | voiced sound | room tone/silence | None | 56.0 | punishment is be assessed at 8 years in the prison. There's |
| qS3e6IHoMFU | 1,000 | 21.475 | 0.866 | boyd aside | -38.9 | -58.4 | 533.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | -274.8 | 50.8 | them and as |
| XVMgLwDqdlE | 1,000 | 21.555 | 32.301 | boyd aside | -587.2 | 105.5 | 105.5 | 0/0 | sequential | voiced sound | room tone/silence | -55.1 | 8.5 | this what do you use was this a one time thing excuse me please all right so wha |
| l4tloMGqQUc | 1,000 | 23.930 | 110.98 | second exchange skipped | 322.9 | 222.0 | 544.9 | 120/120 | sequential | room tone/silence | room tone/silence | None | 12.8 | you have a plea with the state, the court does not have to follow your plea. If  |
| qS3e6IHoMFU | 1,000 | 25.492 | 0.635 | filler | -94.5 | -2.2 | 234.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | 408.4 | 38.0 | and |
| l4tloMGqQUc | 1,000 | 31.327 | 5.02 | boyd aside | -1096.4 | 95.4 | 95.4 | 0/0 | sequential | voiced sound | room tone/silence | 6.4 | 2.0 | no application for community supervision. The state recommends deferred adjudica |
| qS3e6IHoMFU | 1,000 | 32.998 | 0.956 | boyd aside | -114.7 | -1.5 | 556.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | None | 6.0 | yes all right |
| 9ESig5axUhg | 1,000 | 35.600 | 38.68 | boyd aside | 344.8 | -41.9 | 344.8 | 0/0 | sequential | room tone/silence | voiced sound | 0.1 | 1.8 | you understand with an affirmative finding of family violence, you're not allowe |
| l4tloMGqQUc | 1,000 | 37.812 | 38.219 | boyd aside | 73.0 | -25.5 | 252.0 | 0/0 | inserted: non-source audio | room tone/silence | voiced sound | 121.0 | 39.5 | >> Defense? >> Yes, your honor. >> State, is that the judge? >> Did you review t |
| 9ESig5axUhg | 1,000 | 40.640 | 79.08 | second exchange skipped | -35.2 | 155.2 | 155.2 | 0/0 | sequential | voiced sound | room tone/silence | -6.5 | 0.2 | any evidence? >> Yes, your honor. At this time, state ordered into evidence at e |
| qS3e6IHoMFU | 1,000 | 41.862 | 6.431 | boyd aside | -4.8 | -233.3 | 3828.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | -428.3 | 5.8 | court you're going to remain in custody until uh drug |
| l4tloMGqQUc | 1,000 | 43.306 | 83.68 | second exchange skipped | -21.9 | -2396.3 | 0.0 | 25/40 | sequential | voiced sound | voiced sound | -39.7 | 1.2 | any evidence. >> Judge, reference to exhibit number one and all of its touch. >> |
| l4tloMGqQUc | 1,000 | 46.366 | 4.08 | boyd aside | 130.0 | -2.5 | 409.0 | 0/0 | inserted: non-source audio | room tone/silence | voiced sound | None | 37.2 | The court will defer finding of guilt as you apply for deferred adjudication. Ar |
| qS3e6IHoMFU | 1,000 | 47.272 | 0.908 | crosstalk/mixed | -259.3 | -193.5 | 407.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 128.5 | 44.8 | and you need to |
| l4tloMGqQUc | 1,000 | 48.868 | 6.109 | boyd aside | 182.3 | -398.6 | -208.7 | 0/0 | inserted: overlap: both pieces audible together (mixed / long crossfade) | breath/noise | breath/noise | 64.9 | 55.8 | honor. >> Anything you wish to say on behalf of your client? Your honor, we're j |
| 9ESig5axUhg | 1,000 | 52.009 | 2.82 | crosstalk/mixed | 64.3 | 239.6 | 303.9 | 120/120 | sequential | room tone/silence | room tone/silence | 123.9 | 0.0 | >> Ask the court to follow the agreement. |
| ny5XR3dcckM | 1,000 | 65.502 | 1.44 | boyd aside | -2.6 | 336.5 | 336.5 | 0/0 | sequential | voiced sound | room tone/silence | None | 59.8 | right. |
| l4tloMGqQUc | 1,000 | 73.656 | 1.62 | boyd aside | -13.8 | 281.8 | 281.8 | 120/0 | sequential | voiced sound | room tone/silence | 143.7 | 6.2 | adult, |
| l4tloMGqQUc | 1,000 | 76.285 | 0.6 | crosstalk/mixed | -39.9 | 127.9 | 127.9 | 30/0 | sequential | voiced sound | room tone/silence | -351.9 | 2.0 | girlfriend. |
| 9ESig5axUhg | 1,000 | 78.224 | 2.1 | crosstalk/mixed | 140.2 | -156.3 | 140.2 | 120/30 | sequential | breath/noise | breath/noise | None | 1.5 | uh a |
| l4tloMGqQUc | 1,000 | 82.412 | 1.42 | pause | 283.4 | 272.6 | 556.0 | 10/5 | sequential | breath/noise | room tone/silence | None | 2.5 |  |
| l4tloMGqQUc | 1,000 | 83.940 | 2.34 | boyd aside | 2.8 | 362.2 | 365.0 | 40/120 | sequential | voiced sound | breath/noise | -439.9 | 8.5 | mom? >> That's That's his group. |
| 9ESig5axUhg | 1,000 | 85.780 | 2.18 | pause | 221.8 | -35.8 | 221.8 | 0/0 | sequential | breath/noise | voiced sound | -446.5 | 0.0 |  |
| l4tloMGqQUc | 1,000 | 89.098 | 1.16 | crosstalk/mixed | 14.2 | 540.8 | 555.0 | 0/0 | sequential | breath/noise | room tone/silence | 368.4 | 59.8 | right. |
| 9ESig5axUhg | 1,000 | 90.767 | 1.02 | pause | 5.0 | 283.0 | 288.0 | 0/0 | sequential | breath/noise | room tone/silence | 333.1 | 59.8 |  |
| l4tloMGqQUc | 1,000 | 92.696 | 3.62 | dead air | -102.0 | 215.0 | 215.0 | 0/0 | sequential | voiced sound | breath/noise | -29.4 | 34.0 |  |
| l4tloMGqQUc | 1,000 | 96.198 | 0.9 | crosstalk/mixed | 6.3 | 410.7 | 417.0 | 10/120 | sequential | breath/noise | room tone/silence | 135.0 | 6.5 | mom. |
| l4tloMGqQUc | 1,000 | 99.156 | 1.62 | repeat | 264.0 | -43.0 | 264.0 | 0/0 | sequential | breath/noise | voiced sound | -22.8 | 0.0 | >> All right. |
| l4tloMGqQUc | 1,000 | 100.880 | 1.26 | crosstalk/mixed | -19.8 | 407.8 | 407.8 | 0/0 | sequential | voiced sound | room tone/silence | None | 34.8 | do. |
| l4tloMGqQUc | 1,000 | 103.871 | 1.429 | pause | -136.5 | -43.4 | 489.0 | 120/0 | inserted: non-source audio | voiced sound | voiced sound | -503.8 | 2.0 |  |
| l4tloMGqQUc | 1,000 | 105.316 | 1.08 | pause | -210.7 | 233.7 | 233.7 | 0/0 | sequential | voiced sound | room tone/silence | -16.1 | 1.5 |  |
| l4tloMGqQUc | 1,000 | 107.159 | 0.5 | pause | 4.4 | 409.6 | 414.0 | None/None | crossfade | breath/noise | room tone/silence | 40.8 | 9.2 |  |
| l4tloMGqQUc | 1,000 | 109.023 | 0.86 | pause | 14.8 | 167.2 | 182.0 | 120/0 | sequential | breath/noise | breath/noise | 209.8 | 8.8 |  |
| l4tloMGqQUc | 1,000 | 116.088 | 1.18 | pause | 37.5 | 178.5 | 216.0 | 0/0 | sequential | breath/noise | room tone/silence | 78.4 | 59.8 |  |
| l4tloMGqQUc | 1,000 | 119.351 | 1.1 | pause | 8.7 | 300.3 | 309.0 | 120/0 | sequential | breath/noise | room tone/silence | None | 18.2 |  |
| l4tloMGqQUc | 1,000 | 120.476 | 1.36 | pause | -116.7 | 103.7 | 103.7 | 0/0 | sequential | voiced sound | room tone/silence | -9.3 | 0.8 |  |
| l4tloMGqQUc | 1,000 | 121.837 | 0.58 | pause | -20.7 | 290.7 | 290.7 | 0/0 | sequential | voiced sound | room tone/silence | 129.6 | 42.5 |  |
| l4tloMGqQUc | 1,000 | 131.803 | 0.54 | pause | 95.2 | 320.9 | 416.1 | None/None | crossfade | room tone/silence | room tone/silence | 130.4 | 1.8 |  |
| l4tloMGqQUc | 1,000 | 160.616 | 1.62 | repeat | -495.8 | 0.7 | 0.7 | 0/0 | sequential | voiced sound | voiced sound | -16.0 | 35.5 | Yeah. All right. |
| l4tloMGqQUc | 1,000 | 164.507 | 5.86 | dead air | -2.3 | 374.3 | 374.3 | 0/0 | sequential | voiced sound | breath/noise | 159.3 | 59.8 |  |
| l4tloMGqQUc | 1,000 | 166.426 | 1.85 | filler | -70.5 | -43.4 | 110.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 73.8 | 59.8 | Uh, |
| l4tloMGqQUc | 1,000 | 172.712 | 29.28 | boyd aside | -919.0 | -32.6 | 0.0 | 120/20 | sequential | voiced sound | voiced sound | None | 1.5 | you review the document entitled trial court certification of defendants's right |
| fY6XiGq9T84 | 981 | 9.427 | 4.02 | filler | 54.8 | 148.2 | 203.0 | 30/120 | sequential | breath/noise | breath/noise | 6.5 | 4.8 | >> and |
| fY6XiGq9T84 | 981 | 12.542 | 5.66 | crosstalk/mixed | 177.8 | 169.2 | 347.0 | 80/120 | sequential | breath/noise | room tone/silence | -8.5 | 8.2 | Jordan >> and |
| fY6XiGq9T84 | 981 | 15.117 | 35.38 | boyd aside | 315.3 | 87.7 | 403.0 | 0/0 | sequential | room tone/silence | room tone/silence | 16.0 | 59.8 | >> Council, have you received all discovery? Did you review it with your client? |
| fY6XiGq9T84 | 981 | 27.337 | 79.52 | second exchange skipped | -575.7 | 47.7 | 47.7 | 0/0 | sequential | voiced sound | room tone/silence | -4.0 | 0.0 | you understand? >> Yes, sir. >> If you have a plea bargain agreement with the st |
| fY6XiGq9T84 | 981 | 32.897 | 1.84 | boyd aside | 178.3 | 42.6 | 220.9 | 0/0 | sequential | room tone/silence | room tone/silence | 2.7 | 59.8 | are no applications. This |
| fY6XiGq9T84 | 981 | 40.257 | 22.32 | boyd aside | 155.3 | 46.7 | 202.0 | 0/0 | sequential | room tone/silence | room tone/silence | 9.5 | 36.8 | >> Defense, is that the plea? >> It is your honor. >> State, is that the plea? > |
| fY6XiGq9T84 | 981 | 45.257 | 92.12 | second exchange skipped | -68.6 | 98.6 | 98.6 | 0/0 | sequential | voiced sound | room tone/silence | 9.4 | 1.0 | >> State any evidence. >> State offers under evidence states exhibit one with al |
| fY6XiGq9T84 | 981 | 76.417 | 44.2 | boyd aside | 232.3 | -116.3 | 232.3 | 0/0 | sequential | room tone/silence | voiced sound | 16.1 | 0.0 | going to request the therapeutic community and there'll be no unsupervised conta |
| fY6XiGq9T84 | 981 | 79.049 | 0.54 | repeat | 248.7 | 38.3 | 287.0 | 50/40 | sequential | room tone/silence | room tone/silence | -16.2 | 13.2 | You're going |
| fY6XiGq9T84 | 981 | 97.328 | 1.069 | boyd aside | 262.4 | -21.3 | 811.4 | 60/0 | inserted: inserted silence | room tone/silence | voiced sound | None | 4.8 | Uh when |
| aNgUs1RwJ9I | 960 | 3.699 | 0.52 | repeat | -242.8 | -157.2 | 0.0 | 0/0 | sequential | voiced sound | voiced sound | -12.1 | 0.0 | >> Um when I |
| aNgUs1RwJ9I | 960 | 19.899 | 1.741 | repeat | -860.8 | -597.8 | 441.0 | 0/0 | inserted: non-source audio | voiced sound | voiced sound | 413.5 | 53.2 | would have to call and I'm a plumber. In |
| aNgUs1RwJ9I | 960 | 34.759 | 0.7 | boyd aside | 62.2 | -96.2 | 62.2 | 0/0 | sequential | room tone/silence | voiced sound | 268.6 | 0.0 | that. |
| aNgUs1RwJ9I | 960 | 38.465 | 0.82 | pause | -0.0 | 227.0 | 227.0 | 0/0 | sequential | voiced sound | room tone/silence | 15.4 | 46.0 |  |
| QtSRJ1f6gkg | 943 | 53.543 | 14.613 | boyd aside | 230.7 | 287.9 | 518.6 | None/None | crossfade | room tone/silence | room tone/silence | -43.1 | 14.0 | all right any other questions um J so we have no no no more questions for the wi |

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
| 09p46U-2MkI | 20,000 | [720, 1280]/60 | 2.12 step x0.956 top 56.7; 4.48 step x1.071 top 123.3 | 0 | [47, 50] | 63/25 | 7 | 1.0 | 464, None | -10.4 | 0.1 | 4.5 | 1 |
| 7iA9Xsk0Nsw | 20,000 | [720, 1280]/60 | 11.33 step x0.915 top 33.3; 16.33 step x0.959 top -6.7; 18.20 step x1.05 top -20.0; 21.33 step x0.944 top 233.3 | 0 | [0, 93] | 1/22 | -93 | None | 814, None | -7.5 | 1.2 | -10.6 | 0 |
| ND8sBIZZ1QU | 20,000 | [720, 1280]/60 |  | 3 | [43, 80] | 68/206 | 37 | 0.0 | 783, None | -11.3 | 0.2 | -18.3 | 0 |
| Cm66gfQ9r-M | 19,000 | [720, 1280]/60 | 10.97 step x0.933 top -13.3; 41.40 step x0.96 top 20.0; 46.33 step x0.96 top -46.7 | 3 | [0, 87] | 3/18 | 3 | 72.0 | 128, None | -7.8 | 1.2 | -10.8 | 0 |
| ejmjkTZZtcM | 19,000 | [720, 1280]/60 | 0.20 step x1.055 bot 20.0; 1.18 step x1.1 bot -136.7; 1.72 step x0.928 bot -23.3; 3.00 step x0.829 bot -20.0; 3.67 step x0.942 bot 26.7; 4.03 step x0.935 bot -66.7 | 34 | [70, 83] | 1055/231 | -17 | 0.0 | 314, None | -12.3 | 0.2 | -13.1 | 0 |
| t0tbq547B0c | 19,000 | [720, 1280]/30 |  | 20 | [40, 77] | 9/13 | -33 | 12.0 | 21977, None | -12.0 | -1.6 | -8.9 | 7 |
| wWh9fZYOUzo | 19,000 | [720, 1280]/60 | 35.80 step x0.961 top 40.0 | 3 | [0, 77] | 5/28 | -30 | 9.5 | 520, None | -9.4 | 1.5 | -10.8 | 0 |
| 3CFqtWXIlxc | 18,000 | [720, 1280]/60 |  | 4 | [43, 97] | 18/35 | -87 | 3.5 | 916, None | -11.0 | 0.4 | -9.9 | 0 |
| 7kgvSP55xFE | 18,000 | [720, 1280]/60 | 3.82 step x1.044 top -563.3; 7.68 step x0.96 top -716.7; 18.32 step x1.049 top -603.3 | 8 | [50, 83] | 29/25 | -32 | 3.0 | 581, None | -11.8 | 0.1 | -13.3 | 0 |
| FtpRMBESVOQ | 18,000 | [720, 1280]/60 |  | 8 | [37, 77] | 45/205 | -117 | 0.0 | 3311, None | -7.3 | 1.3 | -7.6 | 0 |
| MJEDw2eGcL0 | 18,000 | [720, 1280]/60 |  | 0 | [0, 97] | 3/69 | -73 | 47.5 | 657, None | -9.6 | 1.2 | -3.7 | 1 |
| U9merv3LlR8 | 17,000 | [720, 1280]/30 |  | 0 | [13, 80] | 1/1 | 40 | None | 443, None | -19.7 | -4.8 | -16.1 | 0 |
| 0OrrhFCOL5U | 14,000 | [720, 1280]/60 |  | 1 | [77, 100] | 312/425 | 0 | 0.0 | 316, None | -9.5 | 0.2 | -11.9 | 0 |
| TbKerD6ewq0 | 12,000 | [720, 1280]/60 | 15.97 step x1.047 top -93.3 | 0 | [0, 77] | 7/21 | -27 | 3.0 | 1556, None | -8.6 | 0.9 | -10.2 | 0 |
| OFzaFBnU3O8 | 11,000 | [720, 1280]/30 | 30.86 step x1.041 top 84.2 | 5 | [47, 100] | 1/81 | -321 | None | 521, None | -19.6 | -6.1 | -18.2 | 0 |
| F5lFEDlxXD0 | 10,000 | [720, 1280]/60 | 0.77 step x0.961 top -3.3 | 5 | [47, 83] | 1/79 | 537 | None | 538, None | -9.2 | 0.1 | -11.4 | 0 |
| ZK6Qc1mcN8I | 10,000 | [720, 1280]/30 | 12.50 step x0.961 top 260.0; 19.07 step x1.057 top -373.3; 22.50 step x1.093 bot 40.0; 23.77 step x1.203 top 46.7; 23.77 step x0.893 bot 46.7; 27.23 step x0.873 top -46.7 | 59 | [37, 47] | 370/55 | -13 | 1.0 | 5314, None | -17.4 | -0.4 | -22.1 | 2 |
| b2AXQFojG48 | 10,000 | [720, 1280]/30 | 1.80 step x1.088 bot -20.0; 31.17 step x0.858 bot -73.3; 40.17 step x0.622 bot -53.3 | 32 | [27, 83] | 88/27 | -20 | 0.5 | 603, None | -18.1 | -1.9 | -7.6 | 0 |
| hJdIWlbo0dw | 10,000 | [720, 1280]/60 |  | 1 | [3, 73] | 1/8 | -67 | None | 241, None | -7.3 | 1.0 | -5.7 | 0 |
| xeaPizHzMK4 | 9,400 | [720, 1280]/60 |  | 3 | [47, 50] | 43/8 | -40 | 3.0 | 904, None | -10.3 | 0.1 | -13.4 | 0 |
| hiOr3mDzLcI | 8,900 | [720, 1280]/30 | 10.03 step x1.043 bot 173.3; 13.80 step x0.961 bot 20.0 | 20 | [27, 83] | 83/20 | 0 | 1.0 | 1396, None | -14.6 | 0.5 | 4.2 | 1 |
| Wd7dOK5fjHU | 8,500 | [720, 1280]/60 | 3.18 step x1.048 top 163.3; 6.75 step x1.047 top 50.0; 9.68 step x0.953 top 83.3; 15.08 step x1.041 top -176.7; 17.72 step x1.046 top 56.7; 18.85 step x0.953 top 110.0 | 0 | [3, 70] | 2/13 | -50 | None | 566, None | -16.6 | -2.2 | -17.6 | 0 |
| A5NBtvt0bVY | 7,600 | [720, 1280]/60 |  | 1 | [0, 73] | 6/34 | -110 | 5.0 | 473, None | -9.6 | 0.6 | -16.0 | 0 |
| aLkWz6CCFYA | 7,400 | [720, 1280]/60 |  | 1 | [3, 53] | 2/39 | -10 | 3.0 | 513, None | -10.8 | 0.1 | -12.6 | 0 |
| TBgSzBoz35k | 7,300 | [720, 1280]/60 |  | 2 | [0, 47] | 18/41 | -47 | 3.0 | 458, None | -17.7 | -0.7 | -17.0 | 0 |
| nDEXiYi39S8 | 7,100 | [720, 1280]/30 | 1.47 ramp x0.935 bot -131.7; 11.51 step x0.919 top 91.5; 25.93 step x1.07 top -54.1; 50.62 step x0.927 top -452.8 | 5 | [3, 90] | 22/13 | 2 | 1.0 | 291, None | -19.7 | -3.2 | -13.8 | 0 |
| S2ervxanZAk | 6,900 | [720, 1280]/60 | 35.88 step x1.065 top 293.3 | 5 | [47, 87] | 39/16 | -17 | 3.0 | 363, None | -11.6 | 0.1 | -15.7 | 0 |
| WWkk-Q39wKQ | 6,800 | [720, 1280]/60 | 19.88 step x0.91 top 3.3; 20.33 step x1.045 top 73.3; 21.63 step x1.068 top 473.3 | 2 | [0, 53] | 46/12 | 20 | 0.5 | 930, None | -9.5 | 1.0 | -13.1 | 0 |
| p5lO6rqJ4Dg | 6,800 | [720, 1280]/50 |  | 7 | [13, 83] | 2/30 | -10 | None | 8687, None | -13.0 | 0.1 | -19.6 | 1 |
| Rju3vbo6JaY | 6,700 | [720, 1280]/60 |  | 4 | [50, 53] | 54/1 | -50 | 3.0 | 334, None | -8.7 | 0.8 | -12.7 | 0 |
| FLSbM26RhXw | 6,500 | [720, 1280]/60 |  | 0 | [0, 77] | 1/34 | -100 | None | 270, None | -7.1 | 1.5 | -5.3 | 0 |
| KPazDfPlyg0 | 5,600 | [720, 1280]/30 |  | 7 | [47, 53] | 263/47 | -27 | 1.0 | 853, None | -25.1 | -8.7 | -23.9 | 0 |
| 9FeRGQ4Af-U | 5,300 | [720, 1280]/30 |  | 0 | [13, 80] | 0/40 | nan | None | 950, None | -19.9 | -4.9 | -17.0 | 0 |
| Fo36Da3eYU4 | 5,000 | [720, 1280]/30 |  | 0 | [3, 93] | 1/50 | -200 | None | 390, None | -12.8 | 0.0 | -19.4 | 0 |
| NizomlBYV8c | 5,000 | [720, 1280]/30 | 5.90 step x1.109 top -480.0; 27.73 step x0.814 top 213.3; 27.93 step x1.12 bot -126.7 | 6 | [43, 53] | 214/49 | 7 | 1.0 | 1163, None | -26.3 | -8.8 | -34.9 | 0 |
| etmdVpWiCGc | 4,900 | [720, 1280]/30 | 31.73 step x1.085 top -108.3; 35.27 step x1.087 top -451.4; 37.00 step x0.936 bot 103.6; 43.28 step x1.046 bot 56.6; 55.26 step x0.944 bot -184.8; 56.79 step x1.073 bot -109.9 | 5 | [23, 100] | 27/31 | -80 | 2.0 | 905, None | -20.2 | -3.1 | -18.8 | 2 |
| fInYdmqAVVc | 4,900 | [720, 1280]/60 | 9.68 step x0.948 top 63.3 | 4 | [10, 87] | 0/25 | nan | None | 2707, None | -6.7 | 1.1 | -6.7 | 0 |
| D9n9y55GSd0 | 4,700 | [720, 1280]/30 |  | 2 | [33, 93] | 1/4 | 493 | None | 1017, 0.871 | -11.1 | 0.0 | -14.8 | 0 |
| 73ILBXNxChI | 4,200 | [720, 1280]/60 | 16.35 step x1.041 top 30.0; 29.18 step x1.044 top -76.7 | 1 | [0, 67] | 2/6 | 60 | None | 589, None | -10.0 | 0.2 | -18.4 | 0 |
| AD2gpHa9W18 | 4,200 | [720, 1280]/30 | 32.27 step x0.933 bot -333.3 | 2 | [13, 73] | 1/0 | -333 | None | 236, None | -18.4 | -4.7 | -32.0 | 0 |
| v-h5H9OhYeU | 4,200 | [720, 1280]/30 | 26.37 step x1.042 top 66.7; 36.17 ramp x1.064 top 66.7 | 10 | [13, 80] | 22/14 | 33 | 4.0 | 672, None | -12.4 | -0.9 | -13.1 | 5 |
| WU63OxTrzK0 | 4,100 | [720, 1280]/60 | 10.65 step x1.074 top -70.0 | 1 | [50, 90] | 2/91 | 137 | 0.0 | 1251, None | -12.8 | 0.1 | -17.8 | 0 |
| 7fw3DB9kX7Q | 3,900 | [720, 1280]/60 | 12.27 step x0.958 top 186.7 | 0 | [3, 53] | 0/48 | nan | None | 232, None | -7.2 | 1.3 | -5.5 | 0 |
| _jtzqVs0J-g | 3,900 | [720, 1280]/30 |  | 3 | [73, 93] | 2/159 | -41 | None | 543, 0.463 | -18.3 | -4.2 | -12.8 | 0 |
| vhKwcUMWlKE | 3,900 | [720, 1280]/60 | 2.93 step x1.046 top -126.7; 4.10 step x0.957 top 80.0; 5.20 step x1.051 top 100.0; 19.77 step x1.041 top 206.7; 26.40 step x0.96 top 80.0; 29.67 step x1.062 top -73.3 | 4 | [47, 53] | 67/131 | -33 | 3.0 | 467, None | -15.9 | -1.6 | -12.6 | 0 |
| w1aaUws7nnQ | 3,800 | [720, 1280]/30 | 13.50 step x0.952 bot 60.0 | 29 | [43, 53] | 131/14 | -27 | 0.0 | 560, None | -12.9 | 0.2 | -20.3 | 0 |
| NLsqh5bRwZM | 3,700 | [720, 1280]/30 |  | 59 | [7, 87] | 5/83 | 53 | None | 496, None | -20.9 | -4.1 | -20.5 | 0 |
| LVP58lQqooo | 3,600 | [480, 854]/30 |  | 13 | [20, 77] | 225/0 | 8 | 0.0 | 317, None | -11.6 | 0.0 | -17.1 | 1 |
| lMZ5dNh4up0 | 3,500 | [720, 1280]/60 |  | 0 | [0, 73] | 2/50 | 248 | None | 463, None | -6.5 | 1.3 | -6.8 | 0 |
| RwOBDEaUz4Y | 3,400 | [720, 1280]/30 |  | 0 | [47, 80] | 0/13 | nan | None | 4650, None | -11.8 | 0.0 | -13.4 | 0 |
| _1A8Qw_GseM | 3,400 | [720, 1280]/30 |  | 2 | [3, 83] | 2/2 | 123 | None | 1656, None | -11.0 | 0.5 | -10.9 | 0 |
| gN1SOFiF1nU | 3,400 | [720, 1280]/30 | 20.33 step x1.047 bot -66.7 | 17 | [17, 90] | 6/0 | 20 | 7.0 | 676, None | -19.0 | -2.6 | -11.1 | 4 |
| kIeQsO_lKNk | 3,200 | [720, 1280]/30 |  | 1 | [0, 83] | 1/16 | -9 | None | 890, None | -12.3 | 0.5 | -16.7 | 0 |
| tYNTh5NZSyA | 3,200 | [720, 1280]/30 |  | 6 | [13, 77] | 1/6 | -200 | None | 512, None | -11.5 | 0.0 | -14.4 | 0 |
| 0TCmpeMaXKU | 3,100 | [720, 1280]/30 | 5.60 step x0.804 bot 180.0; 8.47 step x1.355 bot 166.7; 16.63 step x1.056 bot 153.3; 26.83 step x1.043 bot -6.7; 61.10 step x0.924 bot -100.0; 74.23 ramp x0.946 top -66.7 | 10 | [3, 83] | 36/0 | -23 | 2.0 | 206, None | -22.5 | -7.5 | -26.5 | 0 |
| Gkd-A8IwpOY | 3,100 | [720, 1280]/30 | 11.10 step x1.04 top 60.0 | 1 | [3, 90] | 11/22 | -13 | 3.0 | 821, None | -8.0 | 0.9 | -9.6 | 1 |
| r_zzzxwNCuw | 3,100 | [720, 1280]/30 |  | 0 | [47, 57] | 32/71 | -57 | 3.0 | 380, None | -13.2 | -0.1 | -16.9 | 0 |
| wImQsddFcs4 | 3,000 | [720, 1280]/30 | 0.60 step x1.047 top 60.6; 1.03 step x1.043 bot 14.4; 9.28 step x0.944 bot -204.1; 20.65 step x1.05 top 74.0; 20.65 ramp x1.069 bot -79.1; 22.39 step x1.054 top -11.0 | 52 | [3, 53] | 122/0 | 7 | 1.0 | 781, None | -23.2 | -7.5 | -21.5 | 0 |
| 9j9asGXLSYg | 2,900 | [720, 1280]/30 |  | 3 | [0, 53] | 5/92 | -39 | 17.0 | 585, None | -20.3 | -5.2 | -11.3 | 0 |
| MVfLy6HyAxs | 2,800 | [720, 1280]/30 | 2.10 step x1.053 top -57.9; 14.88 step x0.937 top 41.5; 23.82 step x0.952 top 203.8; 30.73 step x0.958 top -1119.3; 40.11 step x0.946 bot -1323.3 | 2 | [80, 100] | 56/0 | 8 | 0.0 | 654, None | -17.7 | -0.8 | -10.0 | 1 |
| ZB3hgML1JG4 | 2,800 | [720, 1280]/30 |  | 18 | [17, 83] | 0/7 | nan | None | 612, None | -11.0 | 0.3 | -13.8 | 0 |
| Am3z8iK6IPQ | 2,700 | [720, 1280]/30 | 9.94 step x0.955 top -16.7 | 0 | [13, 60] | 32/24 | -21 | 4.0 | 2976, None | -12.6 | -0.9 | -17.5 | 8 |
| q_tSHJzC1Lk | 2,400 | [720, 1280]/30 |  | 3 | [0, 100] | 3/34 | -98 | None | 553, None | -20.5 | -6.2 | -21.1 | 0 |
| l6D43gxaLgk | 2,300 | [720, 1280]/30 | 31.77 step x1.053 top -93.3 | 27 | [67, 87] | 65/0 | -13 | 1.0 | 11664, None | -12.4 | -0.8 | -1.1 | 2 |
| 3hRCAkNnwIc | 2,200 | [720, 1280]/30 | 0.70 step x0.929 top 180.7; 2.74 ramp x1.152 bot 76.5; 10.18 step x1.098 top 196.8; 10.71 step x0.946 top 30.7; 12.25 step x0.858 bot 65.6; 21.05 ramp x1.059 top 354.6 | 18 | [10, 53] | 177/0 | -0 | 0.0 | 548, None | -23.7 | -8.3 | -24.2 | 1 |
| o4WRjXaiYxo | 2,100 | [720, 1280]/60 | 138.30 step x1.041 bot 40.0 | 1 | [47, 53] | 577/1 | -33 | 1.0 | 1119, None | -14.2 | 0.0 | -6.5 | 0 |
| 0BS1wyWap4s | 2,000 | [720, 1280]/30 | 17.60 step x0.953 top 120.0 | 4 | [43, 93] | 11/132 | 220 | 0.0 | 420, None | -10.3 | 0.1 | -14.6 | 0 |
| QQBd6Ral0W4 | 1,800 | [720, 1280]/30 | 2.00 step x0.953 top -40.0 | 2 | [13, 97] | 5/83 | 60 | 4.0 | 881, None | -14.2 | -0.6 | -14.8 | 0 |
| YQiB_3VS95c | 1,800 | [720, 1280]/30 | 15.97 step x1.113 top -93.3; 147.17 step x1.092 top 626.7; 147.37 step x0.956 bot 826.7; 151.13 step x1.048 bot ; 151.97 step x1.095 bot ; 153.57 step x1.099 bot  | 25 | [27, 90] | 178/32 | 243 | 0.0 | 32014, None | -20.8 | 0.1 | -27.2 | 2 |
| T0SyPYBtbjw | 1,700 | [720, 1280]/30 |  | 2 | [33, 90] | 1/4 | 473 | None | 294, None | -11.3 | 0.1 | -14.4 | 0 |
| VU8FlIgb0Tg | 1,700 | [720, 1280]/30 |  | 3 | [53, 90] | 0/16 | nan | None | 625, None | -11.8 | 0.1 | -14.0 | 0 |
| VUA39jIYaNo | 1,700 | [720, 1280]/30 | 3.00 step x0.856 bot 20.0 | 1 | [27, 83] | 13/13 | 7 | 6.0 | 541, None | -16.8 | -1.5 | -7.7 | 0 |
| Zla8njydi58 | 1,700 | [720, 1280]/30 |  | 4 | [67, 93] | 0/181 | nan | None | 1805, None | -11.1 | 0.0 | -14.0 | 0 |
| 0FuTFk9SMnM | 1,600 | [720, 1280]/30 | 41.20 step x1.065 top -40.0 | 20 | [17, 77] | 1/0 | -53 | None | 1741, None | -17.4 | -3.8 | -28.1 | 0 |
| HKnbei5Q21Y | 1,600 | [720, 1280]/30 | 3.17 step x0.955 top -30.2; 9.88 step x0.798 top -43.5; 10.78 step x1.047 top 37.4; 13.88 step x1.284 top 180.5; 14.41 step x1.041 top -85.6; 22.09 step x1.043 top 208.7 | 11 | [0, 53] | 29/0 | -1 | 1.0 | 2494, None | -23.0 | -7.9 | -19.9 | 2 |
| OJCYWU66XAE | 1,600 | [720, 1280]/30 | 1.40 ramp x0.902 bot -206.7; 1.57 step x0.956 bot 86.7 | 61 | [47, 83] | 17/249 | 47 | 2.0 | 980, None | -21.9 | -6.2 | -19.6 | 0 |
| msUQfqYkmO4 | 1,600 | [720, 1280]/30 | 37.47 step x1.041 top 46.7 | 2 | [73, 100] | 9/177 | -40 | 6.0 | 771, None | -12.4 | 0.2 | -16.0 | 0 |
| 9odfrQZvf0g | 1,500 | [720, 1280]/30 | 2.77 ramp x1.066 top -77.0; 21.72 ramp x0.917 top -98.1; 22.19 ramp x0.897 bot -97.5; 22.56 ramp x0.93 bot 116.2; 24.76 ramp x0.939 bot -8.4; 26.16 ramp x0.943 top 113.0 | 25 | [37, 77] | 107/427 | -28 | 2.0 | 274, None | -24.4 | -7.8 | -28.2 | 0 |
| EKvrzmcSYcY | 1,500 | [720, 1280]/30 | 11.21 step x0.956 top 71.2; 50.68 step x1.09 top 104.0 | 5 | [0, 93] | 0/60 | nan | None | 610, None | -11.6 | 0.0 | -19.3 | 0 |
| dDEhuM-8-tM | 1,500 | [720, 1280]/30 | 1.63 step x1.04 bot -46.7; 12.73 step x0.939 top -66.7; 16.67 step x1.045 top -73.3; 18.07 step x0.96 top -93.3; 21.33 step x1.047 top 33.3; 24.10 step x0.924 top -260.0 | 37 | [3, 53] | 128/0 | 7 | 1.0 | 323, None | -22.6 | -6.5 | -23.1 | 0 |
| -BM6-jfkaeA | 1,400 | [720, 1280]/30 |  | 3 | [13, 80] | 0/0 | nan | None | 244, None | -15.3 | -3.2 | -13.2 | 0 |
| HeewRRtqpAo | 1,400 | [720, 1280]/30 | 1.20 step x1.076 top -20.0; 29.80 step x1.157 top 100.0; 30.50 step x0.956 top 300.0; 62.03 step x0.955 top 33.3; 65.43 step x0.958 top -226.7; 77.63 step x0.939 top -86.7 | 37 | [50, 93] | 11/445 | 20 | 3.0 | 316, None | -9.7 | 0.1 | -2.6 | 1 |
| TMAV8HhvxTg | 1,400 | [720, 1280]/30 |  | 1 | [40, 83] | 7/4 | -47 | 7.5 | 1210, None | -17.7 | -3.3 | -10.0 | 5 |
| mSOTfvpIbtE | 1,400 | [720, 1280]/30 |  | 3 | [40, 83] | 17/17 | -27 | 3.0 | 217, 0.77 | -18.6 | -3.6 | -11.1 | 0 |
| uTuXPLg3F1Y | 1,400 | [720, 1280]/60 |  | 0 | [43, 53] | 254/0 | -23 | 1.0 | 2111, None | -22.0 | -2.7 | -32.3 | 0 |
| zif2YYKy3ik | 1,400 | [720, 1280]/30 | 2.84 ramp x0.804 bot -436.7; 3.54 step x0.951 bot -203.1; 7.27 step x1.043 bot -186.1; 18.79 step x0.954 top 85.4 | 32 | [73, 97] | 101/106 | -18 | 0.0 | 310, None | -15.5 | -1.9 | -23.8 | 1 |
| JIC9LzC_Cfw | 1,300 | [720, 1280]/30 | 3.64 step x1.045 bot 57.0; 15.65 step x0.943 bot -151.0; 25.76 step x0.922 bot -140.9; 34.77 ramp x0.938 bot -11.7; 34.87 step x0.96 bot 28.2; 36.47 step x0.943 bot -170.2 | 10 | [23, 100] | 23/14 | -50 | 1.0 | 679, None | -19.5 | -2.6 | -22.8 | 0 |
| Uc9n24AGmx4 | 1,300 | [720, 1280]/30 |  | 0 | [67, 93] | 4/289 | 133 | 0.0 | 1014, 2.847 | -11.5 | 0.0 | -11.4 | 0 |
| fg7dkQlkJas | 1,300 | [720, 1280]/30 | 5.50 step x0.957 top -60.0; 8.80 ramp x1.085 top -180.0; 42.73 step x1.04 top 213.3; 45.77 step x0.961 top -33.3; 48.47 ramp x1.08 top -73.3; 55.70 step x1.063 top 60.0 | 3 | [0, 80] | 3/51 | 33 | 20.0 | 663, None | -9.0 | 0.2 | -11.6 | 0 |
| yEOmSvughQI | 1,300 | [720, 1280]/60 | 44.60 step x0.961 top -80.0; 68.57 step x1.081 top 146.7; 110.07 step x0.957 top 66.7; 112.53 step x0.955 top -446.7; 123.30 step x1.043 top 60.0; 124.53 step x0.889 top 113.3 | 3 | [0, 100] | 29/341 | 67 | 9.0 | 138, None | -10.8 | 0.4 | -6.9 | 0 |
| 1bLaTFt8ukA | 1,200 | [720, 1280]/30 |  | 2 | [27, 80] | 132/42 | -24 | 3.0 | 274, None | -12.3 | -0.9 | -13.2 | 18 |
| 667XXK0gKTc | 1,200 | [720, 1280]/30 | 63.47 ramp x0.921 top -33.3; 65.23 ramp x1.056 top -66.7; 65.53 ramp x1.081 top 126.7; 66.67 ramp x0.909 top -133.3 | 3 | [33, 97] | 32/101 | -37 | 5.0 | 210, None | -11.7 | 0.8 | -9.7 | 0 |
| H49AZzykPQg | 1,200 | [720, 1280]/30 | 91.77 step x0.909 top 86.7 | 16 | [47, 97] | 9/1 | 87 | 0.0 | 11145, 8.625 | -21.9 | -6.0 | -23.4 | 6 |
| Q_OwxhgFxrc | 1,200 | [720, 1280]/30 | 93.67 ramp x0.931 top -73.3; 94.50 step x1.043 top 100.0; 95.33 ramp x0.936 top -26.7; 98.43 ramp x0.951 top -240.0; 103.73 ramp x1.054 top -46.7; 103.97 step x1.042 top -13.3 | 13 | [47, 57] | 238/347 | -30 | 2.0 | 315, None | -15.6 | -0.7 | -11.2 | 0 |
| y3MoOjeKK_8 | 1,200 | [720, 1280]/30 |  | 1 | [67, 93] | 1/270 | 160 | None | 834, 0.781 | -11.3 | 0.1 | -14.6 | 0 |
| 9Vz-GBXF7jc | 1,100 | [720, 1280]/30 |  | 0 | [50, 97] | 0/24 | nan | None | 752, None | -21.5 | -3.9 | -16.8 | 0 |
| DYVzk0Zfe7o | 1,100 | [720, 1280]/30 | 2.73 ramp x0.909 bot -720.0; 67.27 ramp x0.95 top 166.7; 75.43 ramp x0.95 bot 313.3; 107.40 ramp x1.062 bot -140.0; 114.17 ramp x0.932 top 53.3; 116.43 ramp x1.073 bot 40.0 | 16 | [43, 73] | 113/146 | 0 | 4.0 | 844, None | -12.2 | 0.1 | -11.3 | 1 |
| FOaboQ_fVFM | 1,100 | [720, 1280]/30 | 62.13 ramp x1.063 top 13.3 | 8 | [40, 83] | 50/78 | -33 | 1.0 | 266, None | -23.2 | -7.6 | -20.5 | 1 |
| FluSTsP_Hvg | 1,100 | [720, 1280]/30 |  | 2 | [57, 93] | 0/33 | nan | None | 484, None | -11.3 | 0.1 | -10.9 | 0 |
| T83YfQhJK98 | 1,100 | [720, 1280]/30 | 8.73 ramp x0.919 bot -93.3; 32.23 step x0.917 top 93.3; 32.87 step x1.054 top -73.3; 104.27 step x1.064 top 116.7; 105.80 ramp x0.952 bot -23.3; 128.50 step x1.048 top -10.0 | 2 | [47, 53] | 190/256 | -20 | 2.0 | 26, None | -15.1 | 0.1 | -10.9 | 0 |
| X6HmQxgMlOo | 1,100 | [720, 1280]/30 | 13.00 ramp x0.937 top -200.0; 13.60 ramp x0.912 top -200.0; 13.73 step x0.948 top -266.7; 17.07 ramp x1.076 top 20.0; 44.50 ramp x1.154 top -26.7; 44.50 ramp x1.155 bot -60.0 | 25 | [47, 57] | 422/12 | -10 | 1.0 | 48924, None | -12.8 | 0.9 | -8.2 | 10 |
| bf8Be-KQNlU | 1,100 | [720, 1280]/30 |  | 11 | [30, 83] | 14/91 | -50 | 5.0 | 275, None | -23.0 | -7.4 | -23.5 | 1 |
| hetunRm8zo0 | 1,100 | [720, 1280]/30 |  | 4 | [47, 83] | 101/173 | -20 | 3.0 | 259, None | -12.5 | -0.6 | -14.9 | 19 |
| 2y15QTAbDLc | 1,000 | [720, 1280]/30 | 3.10 ramp x0.914 bot -3.2; 3.84 ramp x1.065 bot 57.4; 4.14 step x1.045 bot 157.5; 14.35 step x1.049 top 107.7; 17.98 step x1.044 top -75.4; 27.79 ramp x0.933 bot 28.0 | 1 | [0, 93] | 0/46 | nan | None | 386, None | -22.2 | -6.9 | -16.9 | 0 |
| 540yUwmRIRI | 1,000 | [480, 854]/30 | 15.19 step x0.827 bot 53.3; 18.22 step x0.832 bot 98.5; 20.94 step x0.675 bot 61.2; 21.45 ramp x1.067 bot 67.9; 24.17 step x0.772 bot 268.1; 26.02 step x1.105 bot 176.8 | 14 | [0, 87] | 189/3 | 1 | 0.0 | 376, None | -14.5 | 0.0 | -17.8 | 2 |
| 9ESig5axUhg | 1,000 | [720, 1280]/30 |  | 10 | [30, 87] | 18/64 | -47 | 4.5 | 273, None | -23.5 | -8.2 | -22.8 | 0 |
| R8NR7fy2wR8 | 1,000 | [720, 1280]/30 |  | 2 | [13, 93] | 0/7 | nan | None | 1347, None | -15.6 | -1.4 | -12.8 | 0 |
| XVMgLwDqdlE | 1,000 | [720, 1280]/60 | 21.50 step x0.955 bot 180.0 | 3 | [43, 50] | 145/267 | 7 | 3.0 | 4181, None | -18.1 | -2.9 | -12.7 | 0 |
| ZN7CUSZ89es | 1,000 | [720, 1280]/30 | 0.17 step x0.957 top 166.7; 8.17 step x0.958 top -33.3; 9.30 step x0.951 top -20.0 | 1 | [0, 73] | 0/0 | nan | None | 471, None | -7.9 | 1.4 | -9.9 | 0 |
| l4tloMGqQUc | 1,000 | [720, 1280]/30 | 103.30 step x0.948 top 100.0 | 52 | [50, 73] | 14/35 | 87 | 7.0 | 4113, 3.366 | -16.9 | -1.5 | -13.8 | 3 |
| ny5XR3dcckM | 1,000 | [720, 1280]/30 |  | 20 | [43, 57] | 25/5 | -150 | 0.0 | 44284, None | -17.9 | -1.5 | -12.8 | 8 |
| qS3e6IHoMFU | 1,000 | [720, 1280]/30 |  | 13 | [13, 60] | 53/15 | 40 | 3.0 | 672, None | -12.4 | -0.9 | -13.1 | 5 |
| vDlGUvkN7po | 1,000 | [720, 1280]/30 |  | 0 | [17, 80] | 2/62 | -39 | 4.0 | 653, None | -14.0 | -0.7 | -12.5 | 0 |
| fY6XiGq9T84 | 981 | [720, 1280]/30 |  | 10 | [3, 57] | 7/0 | 13 | 95.0 | 8160, 7.56 | -20.0 | -5.5 | -23.8 | 1 |
| sckkhmuTJ78 | 974 | [720, 1280]/30 |  | 0 | [13, 80] | 0/24 | nan | None | 876, None | -13.2 | 0.1 | -12.8 | 0 |
| aNgUs1RwJ9I | 960 | [480, 854]/30 |  | 14 | [23, 83] | 454/0 | -2 | 0.0 | 501, None | -12.4 | 0.1 | -16.8 | 1 |
| QtSRJ1f6gkg | 943 | [720, 1280]/30 | 5.73 step x0.959 top -146.7; 56.97 step x0.953 top -133.3 | 19 | [47, 53] | 598/0 | -33 | 1.0 | 308, None | -8.0 | 1.2 | -3.9 | 0 |
| D3oZcOvDzhs | 926 | [720, 1280]/30 | 5.43 ramp x0.92 bot 146.7; 5.70 step x0.961 bot 180.0; 6.83 ramp x1.065 bot -220.0; 9.90 step x0.925 top -60.0; 50.37 step x0.931 top -153.3; 63.50 step x0.96 top 140.0 | 4 | [17, 83] | 58/151 | -37 | 5.0 | 883, None | -18.8 | -2.6 | -15.1 | 0 |

- Zoom lands vs nearest word onset (ms, negative = before the word): **-50 (IQR -108..17; unweighted -23; n=537)**
- Caption card appears vs its word's onset (ms, negative = early): **-27 (IQR -103..90; unweighted -17; n=8694)**
- Integrated loudness (LUFS): **-8.4 (IQR -12.2..-8.1; unweighted -12.4; n=140)**

## Against our editor's rules

| Our rule | What the aligned winners do (views-weighted) | Verdict |
|---|---|---|
| 45-59 s (SPEC §4, output.short) | 37/140 Shorts inside (27% of views); median 35.7 s | BROKEN by winners |
| max 2 cuts / 10 s (pacing guard) | 122/140 comply (100% of views) | keep |
| no stretch < 1.8 s (one allowed) | 128/140 comply (100% of views) | keep |
| chronological only | 129/140 chronological (100% of views) | keep |
| end on the sentence / consequence | 27/140 (67% of views) | keep |
| tail pad 180 ms after a line's last word | out-point 637 ms after the word end | compare |
| head pad 50 ms before a line's first word | in-point 302 ms before the onset | compare |
| pauses > 1.2 s cut to 0.3 s a side (<= 0.6 s heard) | pause heard at a join 1197 ms | compare |
| 15 ms fade out + in at every join | fade-out 0 ms, fade-in 0 ms | compare |
| picture and sound cut together | picture minus audio -357 ms; kinds {'L (picture leads)': {'n': 112, 'view_share': 0.6113918628303752}, 'sync': {'n': 50, 'view_share': 0.3117159091221481}, 'J (audio leads)': {'n': 115, 'view_share': 0.053463838008872264}, 'no picture cut found': {'n': 102, 'view_share': 0.023428390038604505}} | compare |
| final tail 0.5 s then end card | video ends -236 ms after the last word (source audio); Short runs 0.5529769545627619 s past the last piece | compare |
| head pad 50 ms / final tail 0.5 s at the Short's ends | head -13 ms, tail -236 ms (negative = inside the word) | compare |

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
| Story | One continuous stretch of the stream, no interior cut | 82/140 Shorts, 57% of views | **ADOPT** | The exchange plays uninterrupted, so it reads as real. Default to one continuous stretch; cut inside it only to drop dead air or paperwork, never to chop the argument. |
| Story | Length | views-weighted median 35.7 s (IQR 35.4..55.2); 37/140 inside 45-59 s | **ADOPT (as a range, not a target)** | Let the exchange set the length: start on the press, stop on the consequence. The forced 45-59 s window is gone (spec). |
| Story | Ends on the sentence / consequence | 27/140 Shorts, 67% of views | **ADOPT** | The biggest hit ends on: sentence/consequence. The consequence is the payoff; ending there is not a rival quirk. |
| Story | Chronological | 129/140 | **ADOPT** | No teasers or reordering among the winners measured. |
| Cut craft | First frame starts inside a word | 106/140 start inside voiced sound (median -70 ms) | **REJECT** | A clipped first syllable is sloppiness. BEAT: first frame 30-80 ms before the first onset, no fade (they use none either). |
| Cut craft | Last sample inside a word | 85/140 end inside voiced sound (median -8 ms) | **REJECT** | BEAT: let the last word ring out 150-300 ms, then the end card - never cut the consequence line's last syllable. |
| Sound | Loudness / clipping | median -12.4 LUFS, true peak median 0.0 dBFS, 66/140 over 0 dBFS; ours -14.6 LUFS / -1.9 dBTP | **BEAT** | Being louder than our -14.6 LUFS is plausibly part of the scroll-stop, clipping is not: master near -10 LUFS with a true-peak limiter at -1 dBTP. |
| Packaging | Hashtag-stuffed titles | 87/140 titles carry 3+ hashtags | **REJECT** | Spam titles; packaging stays under SPEC §5. |
| Picture | Picture-only cuts over continuous audio | NOT MEASURED reliably on rival Shorts (caption cards and motion trigger the detector; see the detector check). The frames checked by eye on the two biggest Shorts show a static 2-up with changing captions | **UNDECIDED** | Measure by source-frame matching before deciding anything. |
| Picture | Punch-ins (step zoom, then back out) | 11 zoom-ins in 6/10 Shorts; scale median 1.048; 10 instant steps; on Boyd's tile 10/11; lands vs nearest word onset median -7 ms, |<=70 ms| 7/11 | **ADOPT the timing, BEAT the choice** | Instant punch on a word onset (+-1 frame), on the speaking tile. Rivals punch on any word; we punch on the line's key word (the number, the sentence, the burn) and only there. |

## Precision and limits

- Offsets are sample-accurate (GCC-PHAT at 48 kHz, parabolic sub-sample peak; per-piece spread reported as `offset_spread_ms`). Cut junctions come from a parametric fit (fade-out ending at J, fade-in starting at J, or an overlapping crossfade) on the residual against both source pieces; `ambiguity_ms` is the range of J within 2 % of the best fit. A cut inside digital silence has no evidence of where it is; its pause length is still exact.
- Picture cuts are frame-quantised (1 frame = 33 ms at 30 fps); a J/L offset under half a frame is reported as sync.
- Caption events come from a bright/saturated text mask in the caption band, no OCR; 'card' = most of the text changed, 'highlight' = mostly coloured pixels moved.
- Speakers come from Boyd's voice reference (ECAPA, src/boydclips/diarize.py); 'other' lumps defendant, lawyers and clerk. Removal labels use words + speaker + keywords, not a human read.
- A Short cut from a stream that is not in our 1,700+ local transcripts cannot be aligned; it is listed under 'Not aligned' with the reason.
