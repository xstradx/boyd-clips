> **Superseded in part (2026-09-06, later):** the caption fix here (legacy 3-word grouping on speaker slots) and the 60/40 focus layout were replaced the same day by the fixed 50/50 layout with captions on the divider rail — `docs/SHORTS-EDITOR-V2-LAYOUT-2026-09-06.md`. The continuity fix stands.

# SHORTS_EDITOR_V2 — the three regressions and their fixes (2026-09-06)

Nathan inspected the first V2 render of Flores (`eWsve0icYUk:2284`) and
named three regressions. This records the root cause of each, what changed,
and the corrected Flores render. Nothing uploaded, nothing published, no
thumbnail work, Thompson not rendered.

## ROOT CAUSES

### 1. Semantic continuity (the false Q→A at 5.7 s)

V2's first planner ASSEMBLED beats: it walked back from the payoff over the
turns it liked (skipping "procedural" ones), trimmed the front of the
defendant's answer to "the first excuse sentence" (`_turn_sentences`),
trimmed the payoff's lead-in sentences (`_payoff_sentences`) and appended a
reaction after a skipped sentence. Nothing looked at what those trims
skipped. On Flores that produced:

```
KEPT   46:49.9–46:55.5  Boyd:   "Explain to me why your phone being stolen interferes with your ability to get a GED."
SKIPPED 46:55.5–47:14.7  Flores: "Well, I I mean, as soon as I enrolled into the class into like into the school, I had got a email
                                  and they were telling me about enrolling that I had would have to show up on this day and this day
                                  and I did show up. I I don't remember what it was called, but I did show up and I I did talk to some lady"
KEPT   47:14.7–47:21.2  Flores: "and she told me that she was going to send me emails and I never got a Well, I mean, my my phone had got stolen…"
SKIPPED 47:21.2–47:31.2  Boyd:   "Well, here's the thing. You can go to the library and use their computer. And guess what? They give you 45 minutes for free."
KEPT   47:31.2–47:51.9  Boyd:   "So, why didn't you go to the library? You had a chance to commit a failure to identify…"
SKIPPED 47:51.9–47:57.6  Boyd:   "can still get on a computer and access your email."
KEPT   47:57.7–47:58.5  Flores: "Yes, ma'am."
```

Three of the four joins skipped substantive dialogue; the first turned a
question into a false answer.

### 2. Captions

V2 introduced its own caption path: a phrase-DP port of
`tools/caption_short.split_phrase` cutting 1–4-word cards (target 12 chars,
min 0.42 s), filler omission, 1–2 emphasis words, built per beat from
source-time words and mapped into output time by a second mapper inside the
planner; `render.build_ass(precut=…)` then drew those cards and skipped the
legacy grouping. Result: "AND SHE TOLD" / "ME THAT SHE" / "WAS". The legacy
path (`group_words`: 3 words a card, 13 chars a line, verbatim) was never
used by V2.

### 3. Colour correction

V2 did NOT bypass the daily grade. Both the legacy and the V2 ffmpeg graphs
for the Flores plan were captured (`render._run` intercepted) and both
carried the same stage:
`[vv]fps=30,curves=all='0/0.02 0.25/0.31 0.5/0.57 0.75/0.80 1/0.97',eq=saturation=1.100:contrast=1.050,ass=…[vbase]`,
and the rendered frame measured p50 122 against the source's 102 — the curve
was applied. What the shipped shorts have that the daily renderer never had,
in either path, is the **SHORT FLOOR grade**: `config/short_floor.json`
`grade.eq = eq=brightness=-0.10:contrast=1.08:saturation=1.50`, solved by
`tools/solve_grade.py` against SANCHEZ_SHORT_FINAL.mp4 and applied to both
tiles by the manual chain (`tools/make_short.py` / `short_engine.py`). The
daily path — legacy and V2 — graded with its own curve instead, so the V2
render did not look like the shorts he has been shipping.

## FILES CHANGED

| File | Change |
|---|---|
| `src/boydclips/shorts_editor.py` | Rewritten core: body = contiguous window (`start_options` × `payoff_end`), `compress` (procedural / clerical answer / duplicate only), `audit_interior_cuts`, `question_answer_pairs`, `continuity_gaps` + `question_answer` gates, `verify_continuity`, plan carries `interior_cuts`, `question_answer`, `body_text`, `caption_turns`, `caption_margins`; captions via `render.caption_cards`; honorific guard on diarised labels; V2 phrase-DP / emphasis / filler code removed |
| `src/boydclips/render.py` | `short_grade_filter()` (floor grade, one source; `color.source: short_floor|curve|none`), `caption_cards()` (legacy grouping factored out), `build_ass` without `precut`/emphasis, `focus_slot_margins()` |
| `src/boydclips/pipeline.py` | `_short_v2`: captions from `map_words_to_timeline(transcript.words, plan.segments, absorb 0)` + plan turns/margins through legacy `build_ass`; `verify_continuity` before the render; canvas geometry to the planner |
| `config/pipeline.yaml` | `output.short.color.source: short_floor`; `focus_margins` removed (derived); `planner.max_window_s`; continuity rule noted |
| `spec/CONTENT_SPEC.md` | §3 continuity rule; §5 captions = legacy captions on the shared timeline map |
| `tests/test_pipeline.py` | V2 block rewritten (16 tests) + slot-lookup regression |
| `tools/short_plan_dryrun.py` | geometry args |
| `docs/EDITORIAL-LAYER-MAP.md`, `STATE.md` | updated |

## CONTINUITY FIX

Main body = contiguous conversation with compression. The only editorial
freedom is where the body starts (a turn start or a Boyd opener within
`planner.max_window_s` of the payoff) and where it ends (the payoff line —
the editorial quote's end when it matches, else the anchor line and up to
three more of the riff, stopping at procedure / acknowledgment / counsel —
optionally the rest of that riff and a short whole-turn reaction when
nothing is skipped). Inside the window only: dead air (> 1.2 s, kept 0.35 s
a side), clearly procedural sentences (FILLER / BOILER / SCHEDULING) plus
the one-line clerical answer to a procedural question, and adjacent repeated
wording. Every interior join is audited against the transcript
(`plan.interior_cuts`: after/before, gap, skipped text, classes); a join that
skips a substantive sentence fails `continuity_gaps`. Every kept genuine
question (question mark or "Explain to me / tell me / why…") is checked:
the next substantive kept sentence must be the next substantive sentence in
the source (`plan.question_answer`). `shorts_editor.verify_continuity`
re-runs the audit right before the render and raises on a false join, so a
hand-edited plan cannot slip one through either.

Old bad sequence (above) → new selected sequence:

```
00:43:43.6–00:43:53.9  Boyd:   "You don't do anything on your probation, and once you're brought back for a motion to revoke,
                                then it's, well, I can do this, and I can do that. Why can you do it beforehand?"
        join: 2.06 s of silence, nothing skipped
00:43:56.0–00:44:02.4  Flores: "I just I don't have no excuses, Judge. I just I don't I don't have the knowledge to that I didn't No, no."
        join: 0.0 s (framing change only)
00:44:02.4–00:44:05.1  Boyd:   "Here's the thing."
        join: 1.14 s of silence
00:44:06.2–00:44:17.3  Boyd:   "People have knowledge to commit crimes. The knowledge to do right, you don't even have to really have
                                knowledge to do right. It takes more knowledge to commit a crime because the kno…"
```

Q/A audit: "Why can you do it beforehand?" → on screen "I just I don't have
no excuses, Judge." = source next substantive sentence. Why the phone
question is not in the corrected short: the contiguous window from "Explain
to me why your phone being stolen…" to the end of the library riff is 62 s
of source; it cannot fit under 59 s without cutting inside it, and the
riff alone from "Well, here's the thing." is a Boyd-only window that scored
below this exchange (both in the plan's alternatives).

Flores acceptance test: `test_short_v2_flores_question_is_followed_by_its_real_answer`
builds the exact transcript shape (question → real answer → "and she told
me…" → riff), asserts the planned body follows the question with "Well, I
mean, as soon as I enrolled", then hand-builds the old bad segment list
[question, "and she told me…", riff] and asserts `verify_continuity` raises
with the skipped answer in the message, `audit_interior_cuts` marks the join
SUBSTANTIVE, and `question_answer_pairs` names the substitution.

## CAPTION FIX

Legacy caption code is shared, not restored beside a second path: the
grouping that `build_ass` always used is now `render.caption_cards`
(`group_words` inside speaker runs, 3 words / 13 chars / 2 lines, censored,
verbatim including fillers), called by `build_ass` for the burn-in and by
the planner for the plan's `captions` record — one code path. The V2 cards
(`precut`, phrase DP, emphasis, filler omission) are deleted.

Timing: `render.map_words_to_timeline(transcript.words, plan.segments,
absorb_gap_s=0.0)` is the one source→output map. The same `plan.segments`
list drives the ffmpeg trims (picture + audio) and the caption words; the
speaker turns are mapped through the same segments by the planner
(`plan.caption_turns`, keyed `"<slot>|<layout>"`, margins from
`render.focus_slot_margins` so each slot keeps its legacy position relative
to its tile). A word in a cut sentence is outside every segment and never
reaches the screen; a teaser's words map once per occurrence. Gates:
`captions_from_kept_words` (every caption word is a kept word at its mapped
time), `captions_legacy_grouping`, `caption_safe_area`.

## COLOR FIX

`render.short_grade_filter(cfg)` returns `config/short_floor.json`
`grade.eq` verbatim (`eq=brightness=-0.10:contrast=1.08:saturation=1.50`),
and `render_short` applies it in the shared `[vv]fps=30,<grade>,ass=…[vbase]`
stage for the legacy graph and the V2 focused graph alike — the same
position the daily curve occupied, before the captions burn in. The old
daily block stays reachable as `color.source: curve` for reproducing earlier
renders. The floor's `grain.strength` (5, "his preference", applied by
`make_short.py` as `noise=alls=5:allf=t+u`) is NOT added — the ask was the
colour correction; grain is a separate decision. Verified on the corrected
file: Boyd-tile p50 74–79 versus the same source frame through the floor eq
(79); the first render measured 122.

## TESTS (pytest: 142 passed)

New / rewritten: case binding; Flores acceptance (real answer follows the
question, bad join refused, substitution named); only allowed material cut
(procedural + clerical answer + duplicate recorded, dead air compressed);
over the ceiling the start moves and the payoff stays whole; no padding;
word-boundary cuts; declared teaser with captions at both occurrences;
reorder refused; captions are the legacy grouping over kept words at mapped
times with the cut sentence absent; focus follows speaker within budget;
QC invariants incl. `interior_cuts` / `question_answer`; routine case
refused; focus graph parses under ffmpeg; **house grade in both render
graphs, byte-identical stage, `curves=` gone, curve/none still selectable**;
**build_ass follows the timeline map (cut words absent, "NINE" at 0:00:02.90,
teaser words twice)**; `focus_slot_margins` reproduces 700/1020 in duo and
keeps the same offset per tile; caption slot lookup by segment midpoint.

## FLORES RERENDER

`out/review/2026-09-06_eWsve0icYUk_2284_v2short/short.mp4` — 30.44 s,
1080x1920, −14.0 LUFS / −1.9 dBTP, render QC 5/5. Beside it:
`short_plan.txt` / `short_plan.json` (plan, audited joins, Q/A),
`render_qc.json`, `manifest_v2short.json`, `captions.ass`, `sheet.png`,
`frames_4up.png`, `REVIEW_NOTES.md`; the first render's evidence as
`v2a_bad_*`.

Observed and left alone (not one of the three): the legacy end card
overlaps the last caption in the focused layout (29 s).
