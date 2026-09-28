# Visual polish pass (2026-09-06): caption size, true centring, motion, clarity, encode

Nathan's brief after render 5: captions could be bigger, they do not look
centred, the pop looks mechanical, the picture could be clearer. Visual
polish only: no change to the phrase planner, speaker resets, display
cleanup, continuity, layout or grading logic.

## The finding that explains two of the four complaints

libass (like VSFilter) treats the ASS `Fontsize` as the font's CELL height
(OS/2 `usWinAscent + usWinDescent`), not the em size. For Anton that factor
is 3550 / 2048 = 1.7334, so `Fontsize 84` rendered a 48 px em: measured on
a black canvas, `YOU DON'T DO ANYTHING` came out 423 px wide against the
732 px the planner had measured with PIL at em 84 (ratio 0.577), with a cap
height of 42 px (2.2 % of the frame).

Consequences in every render up to render 5:

- the captions were small (a 48 px em, not the 84–104 px em the spec
  intended);
- the phrase origin `x_left = 540 − width/2` used the PIL width, so each
  phrase was placed for a line 1.73× wider than the one drawn — the drawn
  line sat left of centre by roughly a fifth of its width (measured before
  the fix: mean 143 px, max 205 px).

Fix: `render.ass_font_scale(font)` reads `unitsPerEm`, `usWinAscent` and
`usWinDescent` from the TTF and `build_rail_ass` writes
`Fontsize = em × 1.7334`, so the intended em is what libass draws. Widths
the planner measures with PIL now match the rendered ink within a few
pixels (kerning): `YOU DON'T DO ANYTHING` PIL 840 / rendered 839.

## 1. Caption size

| | old (render 5) | new (render 6) |
|---|---|---|
| intended em | 84 px | 96 px |
| rendered em | 48 px | 96 px |
| cap height | 42 px | 85 px (4.4 % of 1920) |
| safe width | 960 (60 px margins) | 980 (50 px margins) |
| ASS Fontsize | 84 | 166.4 |

Representative Flores phrases, advance width at em 96 (all inside 980 px):
`YOU DON'T DO ANYTHING` 840, `I JUST DON'T HAVE` 644, `NO EXCUSES, JUDGE.`
715, `IT TAKES MORE KNOWLEDGE` 968, `ALL YOU HAVE TO SAY IS,` 861. Phrases
that no longer fit split earlier by the unchanged planner rules (28 → 30
phrases, 34 → 35 reveals, density 1.83 → 1.87 changes/s).

## 2. True visual centring

- `captions.caption_origin`: the completed phrase's origin is
  `540 − (visual_left + visual_right)/2` where the visual box is the PIL ink
  box (first glyph's left bearing to the last glyph's right edge) plus the
  symmetric 6 px outline plus the 2 px shadow on the right. Every reveal
  state of the phrase uses this one origin; earlier words never move.
- `render.measure_caption_centering`: renders the ASS on a black canvas
  with the same libass and fonts, grabs one frame per phrase after its last
  chunk has settled, and takes the bounding box of the fill pixels on the
  rail. `render.calibrate_caption_positions` shifts any phrase whose
  measured centre is off by more than 1 px, rewrites the ASS and
  re-measures. It also measures the ink block vertically and applies ONE
  uniform `rail_y_offset` so the block of capitals is centred on the
  divider (the cell's middle sits 11 px above the ink's middle).
- Flores: predicted max error 0.5 px, measured before calibration max
  2.5 px (mean 1.05), after one round max 1.0 px (mean 0.58) over 30
  phrases; vertical +11.0 px → offset −11 → mean 0.0, max 4.0.
- QC value `caption_visual_center_error_px` (max over phrases) in the
  manifest, with the per-phrase list; target ≤ 10 px, measured 1.0.

## 3. Motion

One override block on the NEW chunk only (earlier words are plain text at
the same origin):

```
\fscx92\fscy92\alpha&HFF&
\t(0,60,0.7,\alpha&H00&)          opacity 0 -> 100 % over 60 ms, ease-out
\t(0,55,0.6,\fscx106\fscy106)     92 -> 106 % over 55 ms, ease-out (accel 0.6)
\t(55,110,1.3,\fscx100\fscy100)   106 -> 100 % over 55 ms, ease-in (accel 1.3)
```

libass's `\t` accel exponent is the renderer's easing mechanism. Sampled
states: 0 ms 92 % / 0 %; 15 ms 98.4 / 38; 30 ms 101.7 / 62; 55 ms 106 / 94;
70 ms 104.9 / 100; 110 ms 100 / 100. One overshoot, no bounce, no fade on
the line, no movement of the visible words.

## 4–5. Clarity, per tile

Tile chain (after the crop, before the stack; captions burn in after the
stack so they never pass through it):

| tile | old | new |
|---|---|---|
| defendant (3.1× upscale) | `curves…,scale=1080:960,setsar=1` | `curves…,scale=1080:960:flags=lanczos+accurate_rnd+full_chroma_int,cas=strength=0.40,setsar=1` |
| Boyd | `scale=1080:960,setsar=1` | `scale=1080:960:flags=lanczos+accurate_rnd+full_chroma_int,cas=strength=0.30,setsar=1` |

Chosen from a six-variant experiment on the real tiles
(`clarity_experiment/`): bicubic, lanczos, lanczos + cas 0.3 / 0.5,
lanczos + unsharp 0.5, spline36 + cas 0.4. Lanczos alone changes little
(the source is soft); cas 0.3–0.5 roughly doubles the Laplacian variance of
the eye region with no visible halo; unsharp 0.5 matches it with harder
edges. cas is contrast-adaptive, which is why it does not ring on the
compressed edges. Render 6 vs render 5 at 100 % (`clarity_compare/`):
defendant eyes 8.3 → 13.2, defendant uniform 6.5 → 9.6, guard uniform 19.4
→ 23.8, Boyd eyes 36.4 → 43.3 (Laplacian variance), clipped pixels
unchanged or lower. Skin is not crunchy; no white halos at the collar or
the seal.

## 6. Encode

| | old | new |
|---|---|---|
| codec | libx264 High | libx264 High |
| preset / crf | medium / 20 | slow / 17 |
| pixel format | yuv420p | yuv420p |
| fps, size | 30, 1080×1920 | 30, 1080×1920 |
| result | 13.2 MB, ~3.5 Mbps | 23.4 MB, 5.9 Mbps |

`render.encode_args(cfg)` reads `output.short.preset` / `crf`.

## Files

- `src/boydclips/captions.py`: `text_ink_box`, `caption_origin`, DEFAULTS
  (font 96, safe 980, eased pop keys).
- `src/boydclips/render.py`: `ass_font_scale`, `build_rail_ass` (Fontsize
  mapping, `x_left` origin, `rail_y_offset`, eased pop tag),
  `measure_caption_centering`, `calibrate_caption_positions`,
  `camera_clarity_filter`, `duo_punch_filter(scale_flags, tile_post)`,
  `render_short(duo_punch_post)`, `encode_args`.
- `src/boydclips/pipeline.py` `_short_v2`: calibration before the render,
  clarity per role, manifest `captions.visual_center`,
  `caption_visual_center_error_px`, `clarity`, `encode`.
- `config/pipeline.yaml`: captions.rail font 96 / safe 980 / pop keys;
  output.short crf 17, preset slow, clarity block.
- Tests: `test_visual_polish_clarity_scaler_and_encode`,
  `test_caption_size_and_visual_centering`; 156 pass.
