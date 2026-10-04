# SHORTS_EDITOR_V2 — fixed 50/50 layout, subject centring, rail captions, no end card (2026-09-06)

Nathan's third-pass instructions after inspecting the corrected Flores
render: four visual changes, continuity untouched. Tests 148/148. Flores
rendered on the new layout (twice: the first exposed two phrase-planner
defects visible in the cards, fixed, rendered again — the second is the
deliverable). Thompson not rendered. Nothing uploaded.

## FILES CHANGED

| File | Change |
|---|---|
| `src/boydclips/layout.py` | **new** — fixed 1080×960 slots, `DIVIDER_Y = 960`; `Anchor`/`Window`; `center_window` (bounded-zoom centring with headroom/chin rules); `compose` (per-segment windows, punch = zoom inside the speaker's tile); `caption_box` / `watermark_box` / `overlay_layout` (the one overlay calculation, `overlay_collision` PASS/FAIL); `composition_checks` |
| `src/boydclips/captions.py` | **new** — phrase planner over kept-word INDICES (card boundaries, line break, one emphasis), never-split / glue / punctuation / breath rules, deterministic DP, provider hook with validation + fallback, `phrase_rule_violations` |
| `src/boydclips/render.py` | `duo_focus_filter` → `duo_punch_filter` (both tiles always 1080×960); `render_short(duo_punch=…)`; `build_rail_ass` (plain cards at `\an5\pos(540,960)`, one gold word, no animation, no end card); `visual_qc` (contact sheet, composition JSON, divider measured per frame); `focus_slot_margins` removed |
| `src/boydclips/shorts_editor.py` | captions via `captions.plan_phrases` (`caption_hard_breaks`, `caption_cards_for`); gates `captions_from_kept_words`, `captions_phrase_rules`, `captions_natural_length`, `caption_rail`; segments merge across speaker changes when neither is punched; slot-margin code removed |
| `src/boydclips/pipeline.py` | `_short_v2`: `_subject_anchors` (YuNet faces via `tools/identity.py`, median over frames), `layout.compose`, overlay QC before the render (refuses on collision), rail captions, no end card, `_watermark_size`, `_caption_provider`, visual QC after the render |
| `config/pipeline.yaml` | `focus_*` removed; `punch_zoom 1.08`, `center_max_zoom`, `center_tolerance_px`, `target_y_frac`; `captions.rail` block (font 120, 18 chars/line, rail 540/960, gold emphasis, planner: deterministic) |
| `spec/CONTENT_SPEC.md` | §1/§3 no end card for the V2 short; §4 fixed layout; §5 rail captions |
| `tests/test_pipeline.py` | punch graph, layout/centring/collision/visual-check tests, phrase planner + provider validation, rail ASS, punctuation/tail rule |
| `tools/short_plan_dryrun.py` | rail style |

## OLD VS NEW LAYOUT

| | Old (second render) | New |
|---|---|---|
| Split | 60/40 weighted by speaker focus: seam at y 768 or 1152, moving on every focus change | Fixed 50/50: top slot y 0–960, bottom slot y 960–1920, divider y = 960 on every segment |
| Roles | defendant top / Boyd bottom | same, fixed for the whole Short (tile map by recognition) |
| Tile window | `plan_fill_window` on the geometric centre of the source tile (defendant sat at x ≈ 356) | subject-centred window from a measured face anchor (`layout.center_window`) |
| Punch-in | 1.12 on the speaker's tile while the seam moved | 1.08 zoom inside the speaker's tile around its anchor; other tile and divider unchanged |
| Captions | on the speaker's tile, moving with focus (margins 700/828/892/1020) | on the divider rail, centre (540, 960), never moving |
| End card | legacy `Card` at the canvas centre (collided with the last caption) | none |
| Watermark | two marks in the legacy stack (one under the seam) | one, top-right reserved box |

Exact geometry (Flores): canvas 1080×1920; slots 1080×960; divider 960;
caption block x 60–1020, y 813.6–1106.4 (centre 540, 960); watermark x
923–1042, y 38–85.

## SUBJECT CENTERING

`Pipeline._subject_anchors` samples up to 10 frames inside the kept ranges
(segment start + 0.5 s and the midpoint of longer segments), runs the YuNet
detector already used by the thumbnail path (`tools/identity.faces_in`),
assigns each face to the tile containing its centre, keeps the largest per
tile per frame, and takes the median over frames → one stable anchor per
tile for the whole Short (no tracking, no jitter). Fallback when no face is
found: (0.5, 0.42), recorded as "geometric fallback".

`layout.center_window` then picks the smallest zoom (cap 1.5) that lets a
slot-shaped window sit centred on the anchor without leaving the tile, keeps
headroom above the face box and chin/shoulder room below it, and reports the
transformed anchor position and any residual.

Flores (7 frames each, YuNet):

| Tile | Anchor (fx, fy) | Face box | Window | Zoom | Subject X, Y in slot |
|---|---|---|---|---|---|
| top — defendant | 0.279, 0.339 | 0.106 × 0.238 | `crop=348:310:7:186` | 1.119 | **539.8**, 365.5 |
| bottom — Boyd | 0.548, 0.510 | 0.190 × 0.456 | `crop=390:348:795:186` | 1.000 | **540.1**, 489.8 (1449.8 on canvas) |

Punched Boyd window: `crop=362:322:809:212` (1.08), subject still at 540.

## CAPTION SYSTEM

Old grouping (legacy 3-word / 13-char, second render):
```
YOU DON'T DO / ANYTHING ON YOUR / PROBATION, AND ONCE / YOU'RE BROUGHT BACK /
FOR A MOTION / TO REVOKE, THEN / IT'S, WELL, I / CAN DO THIS, …
```
First V2 phrase-DP (first render): `AND SHE TOLD / ME THAT SHE / WAS`.

New grouping (12 consecutive cards, `|` = line break, `*` = the gold word):
```
 0.08  YOU DON'T | DO ANYTHING
 1.28  ON YOUR PROBATION,                 *PROBATION,
 2.32  AND ONCE YOU'RE | BROUGHT BACK
 4.44  FOR A MOTION | TO REVOKE,          *REVOKE,
 5.72  THEN IT'S, WELL,
 6.72  I CAN DO THIS,
 7.60  AND I CAN DO THAT.
 8.76  WHY CAN YOU | DO IT BEFOREHAND?
10.38  I JUST I | DON'T HAVE
11.46  NO EXCUSES, JUDGE.                 *EXCUSES,
12.50  I JUST I DON'T
14.22  I DON'T HAVE | THE KNOWLEDGE       *KNOWLEDGE
```
Every card is a `[start, end)` slice of the 112 kept words (the transcript
words mapped through the render segments, no absorb); `text` is those
tokens, censored and cased, nothing else. Hard breaks at the 3 segment
joins and the beat (speaker) changes: indices 35, 58, 67. Rules enforced
as costs/prohibitions: 3–7 words preferred (min 3 / max 8 / hard 9), never
split "Judge Boyd" / "Your Honor" / auxiliary+verb / article+noun /
preposition+object, no card ending on a glue word without a pause, the
speaker's punctuation and breath make boundaries cheap, a sentence-final
word stays with its sentence, two lines of ≤ 18 chars, balanced line break
that avoids splitting the same pairs. Emphasis: at most one word per card,
by priority (consequence nouns, numbers, story nouns/case key words,
negations, question words), never on two adjacent cards.

Provider: `captions.plan_phrases(words, style, hard_breaks, provider)` —
a provider returns index tuples `[start, end, line_break|None, emphasis|None]`
and never text; `validate_cards` refuses anything that does not partition
the words in order, crosses a hard break, ends or line-breaks on a
forbidden boundary or does not fit two lines, and the deterministic plan is
used instead (logged as `planner_used`). `captions.PROVIDERS` is the
registry (`captions.rail.planner`); empty today.

## CAPTION POSITION

`{\an5\pos(540,960)}` on every event (`build_rail_ass`); the caption box in
the overlay layout is centred at **(540.0, 960.0)**; `visual_qc.json`
records caption_center [540, 960] on all six frames — opening (punched),
first speaker change (unpunched), first punch-in, middle, payoff (punched),
final (punched). The divider measured on those frames: 960 / 960 / 960 /
960 / 960 / 960.

## END CARD

Removed from SHORTS_EDITOR_V2: `build_rail_ass` has no Card style and no
end-card event; `_short_v2` passes no end card; the plan records
`caption_rail.end_card: "none"`, the overlay layout `end_card: "none"`, and
`test_rail_ass_events_sit_on_the_divider_with_no_end_card` asserts no
"FULL CASE" / "FULL VIDEO" / Card event. The legacy path is untouched.

## OVERLAY QC

`layout.overlay_layout` (before the render):
```
caption    x 60.0  y 813.6  w 960   h 292.8  critical
watermark  x 923.0 y 38.0   w 119.0 h 47.1   critical
collisions: []            overlay_collision: PASS      end_card: none
```
A critical box intersecting the caption block fails the render before
ffmpeg runs; the legacy seam-pinned second watermark (y 998) is such a box
and is not drawn on this layout (test).

## TESTS (pytest: 148 passed)

Punch graph is fixed 50/50 and parses under ffmpeg; house grade in both
paths (unchanged); layout: divider fixed and punch inside the tile,
centring from a measured anchor (zoom bounded, never outside the tile),
overlay collision verdict, composition checks flag a moved divider and an
off-centre subject; rail ASS: one event per card on (540,960), no
animation, no end card, ≤ 1 gold word; phrase planner: reconstruction from
indices, never-split, hard breaks, provider validated/rejected/fallback and
cannot inject text, spoken punctuation and sentence tails; the V2 planner
tests (continuity, Q→A, captions over kept words) unchanged.

## FLORES RENDER

`out/review/2026-09-06_eWsve0icYUk_2284_v2short/short.mp4` — 30.44 s,
−14.0 LUFS, render QC 5/5, visual QC 13/13. Beside it: `short_plan.txt/json`
(edit plan + cards), `render_qc.json`, `manifest_v2short.json`
(composition, anchors, overlay, checks), `visual_qc_contact.jpg`,
`visual_qc.json`, `REVIEW_NOTES.md`.

## VISION REVIEW (not added)

`render.visual_qc` writes the contact sheet and the composition JSON; a
vision-capable reviewer would take exactly those two inputs and return a
verdict per check. Plug point: a callable configured under
`output.short.visual_review.provider`, called after `visual_qc`, its result
recorded beside the deterministic checks and never replacing them. Not
implemented; no new vision dependency is required for this fix.

## ADDENDUM (2026-09-06, later) — per-camera grade, active-word captions, conservative centring

Nathan paused the layout pass with three corrections; implemented, tests
150/150, one Flores render after his "b".

**Per-camera grade before assembly** (`render.camera_grade_filter`,
`duo_punch_filter(tile_filters=)`, config `output.short.color.defendant` /
`color.boyd`). Measured with `tools/grade_probe.py` on the Flores frames:

| defendant camera | p50 | p99 | blown ≥235 | ceiling p99 / blown | face p50 | face p90 |
|---|---|---|---|---|---|---|
| source | 139 | 253 | 14.3 % | 253 / 27.6 % | 138 | 172 |
| + `curves=all='0/0 0.25/0.25 0.5/0.49 0.65/0.62 0.75/0.69 0.85/0.75 1/0.82'` | 135 | 208 | 0 % | 208 / 0 % | 134 | 162 |
| + floor eq as is (A) | 106 | 185 | 0 % | 185 / 0 % | 105 | 135 |
| + floor eq without brightness (B, chosen) | 134 | 213 | 0 % | 213 / 0 % | 133 | 163 |

Boyd's camera: no per-camera curve (source face p50 116, background wall
16 % blown; a gentle curve was offered and not chosen). Common stage after
assembly: `color.source: short_floor_no_brightness` — the floor's
`contrast=1.08:saturation=1.50` derived from `short_floor.json`, its
`brightness=-0.10` dropped (it took the faces 134 → 105 and 116 → 80).
Rendered file: defendant ceiling p99 212 / 0 % blown, face 131; Boyd face
112.

**Active-word captions.** The planner picks phrase start/end and the line
break only (`captions.plan_phrases`, lexicon emphasis off). Each card is
drawn as one event per spoken word (`render.build_rail_ass`,
`emphasis_mode: active_word`): the phrase is on screen and stable, the
word being spoken is warm yellow (#FFD23F) from its own start to the next
word's start (`captions.active_sequence`, one rule for plan and render),
`active_scale` 1.0 by default (a scale reflows the line in libass). The
`semantic` fallback (one yellow word per card) and `none` remain
configurable.

**Centring.** `center_max_zoom` 1.5 → 1.15; a subject beyond the cap keeps
its residual (reported, `at_zoom_cap`) rather than a 4× upscale; the
punch-in zooms about the subject's existing slot position
(`layout.punch_window`) so it never reads as a sideways jump. Flores:
defendant zoom 1.12 (3.1×, x 539.7), Boyd 1.0 (2.77×, x 540.1).
