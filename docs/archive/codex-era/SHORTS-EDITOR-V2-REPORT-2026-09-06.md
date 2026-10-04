> **Superseded in part (2026-09-06, later):** the first Flores render showed three regressions — a false Q→A cut, phrase-DP captions, and the missing house grade. Root causes and fixes: `docs/SHORTS-EDITOR-V2-REGRESSIONS-2026-09-06.md`. Sections 5 (cutting/captions) of this report describe the refused first version.

# SHORTS_EDITOR_V2 — implementation report (2026-09-06)

Status: **implemented, tests green, nothing rendered, nothing uploaded.**
Awaiting Nathan's review before any render. Dry plans for four stored cases
are in `out/short_plans/*.txt` / `*.json`.

## 1. FILES CHANGED

| File | Change |
|---|---|
| `spec/CONTENT_SPEC.md` | §2 amended for the story-preserving cap (first task); §3, §4, §5 amended for SHORTS_EDITOR_V2 (mini-story, 15 s floor, declared teaser, speaker focus, phrase cards / emphasis / filler omission) |
| `src/boydclips/shorts_editor.py` | **new** — planner: speaker turns, anchors, candidates, compression, duration fit, 100-pt score, disqualifiers, focus/punch/accents, caption cards, QC gates, `verify_same_case`, `verify_chronology`, `describe` |
| `src/boydclips/render.py` | `duo_focus_filter()` (per-segment weighted / single focus layout); `render_short(focus_plan=, punch_plan=, tile_full_crops=)`; `build_ass(precut=)` with colour-only emphasis words |
| `src/boydclips/pipeline.py` | `produce()` delegates the short to `_short_v2` (default) or `_short_legacy` (old code moved verbatim, `output.short.editor: legacy`); `_judge_tile_map`, `_master_short_audio`, `_short_render_qc`; manifest gains `short_editor`, `outputs.short.source_case_key`, `outputs.short.edit_plan`; REVIEW.txt states the refusal reason |
| `config/pipeline.yaml` | `output.short.editor`, `focus_enabled/style/share`, `punch_zoom`, `focus_margins`, `judge_tile`, `judge_tile_default`, `master_audio`, `planner.*` (floor 15, target 25–60, min_score 55, teaser, dead-air, punch/accent budgets) |
| `tools/short_plan_dryrun.py` | **new** — plan a stored case from its cached transcript, no media, no model, no credits |
| `tests/test_pipeline.py` | 14 new tests (`test_short_v2_*`, focus graph parse under ffmpeg, pre-cut ASS cards) |
| `docs/EDITORIAL-LAYER-MAP.md` | SHORTS_EDITOR_V2 section |
| `STATE.md` | entry |

Not changed: BOYD_EDITORIAL_V2 scoring/thresholds, packaging, thumbnails,
publishing, autonomy, the long-form path, `plan_short_segments` (kept for
legacy).

## 2. OLD SHORT FLOW → NEW SHORT FLOW

**Old.** Score-stage model writes `short_segments` (four_beat / single_moment)
→ `plan_short_segments` clamps to the case and trims the tail → static
two-tile `duo_fill` stack → 3-word grouped captions on speaker slots →
`render_short` → saved. No story check, no dead-air or procedure removal
inside a beat, no speaker framing, no loudness, refusal reads "beat plan
rejected".

**New.** `produce()` → `_short_v2`:
1. Plan on the transcript alone (no media touched). Refused → reason written
   (`short_plan.txt`, manifest `short_editor.refusal`), long-form ships.
2. Tile probe → judge recognition (`tools/identity.py`, or the configured
   default marked *unverified*) → ECAPA diarisation (advisory).
3. Final plan with tile map + diarised turns → `verify_same_case`,
   `verify_chronology`.
4. Captions from the plan's cards → render with per-segment focus →
   loudness master (`tools/master_audio.py`, −14 LUFS / −1.5 dBTP, video
   copied; raw kept as `short_raw.mp4`) → render QC (duration matches plan,
   ceiling, canvas, audio) → clip saved with the plan in the manifest.

## 3. SCORING (100)

| Dim | Max | Proxy |
|---|---|---|
| hook | 25 | first line is a question / tell / excuse / receipt / stakes, short first turn; procedure or boilerplate penalised; a teaser floors it at 18 |
| clarity | 20 | both speakers inside 15 s, a Boyd question in the setup, low jargon, no unknown speakers, 25–60 s |
| payoff | 25 | anchor kind (money moment 20, tell/receipt 16, answered excuse 15, model beat 13) + reaction + quotable line; procedural / acknowledgment payoff disqualifies; sub-2.5 s non-tell payoff −6 |
| escalation | 15 | speaker alternations across beats, excuse → Boyd answer, flat monologue penalised |
| quote | 10 | best 3–9-word sentence or clause (tells 9, receipt/excuse 8, question/stakes 7, confrontation 6) |
| visual | 5 | both tiles identified (5), map unknown (3), unknown speakers (2) |

Disqualifiers: outcome given away before the payoff, procedural payoff,
payoff missing, over the ceiling without cutting the payoff. Floor
`planner.min_score` 55. The editorial money moment wins a tie inside
`planner.money_moment_window` (6). These are proxies that rank; they do not
prove a short is good.

## 4. EDIT-PLAN FORMAT

`short_plan.json` (also `outputs.short.edit_plan`): `ruleset`, `case_key`,
`source_case_key`, `anchor {kind, t, turn, note}`, `beats[]` — `role`
(hook / setup / turn / payoff / reaction), `speaker`, `purpose`, `start_s`,
`end_s`, `ranges[]`, `focus` (boyd / defendant / duo), `punch_in`,
`audio_accent`, `text`, `dropped[]` (interior cuts), `trimmed[]` (front /
back trims) — `segments[]` in render order with `segment_focus[]` and
`segment_punch[]`, `teaser {start_s, end_s, text, source}` or null,
`nonlinear`, `duration_s`, `scores`, `total`, `disqualified[]`, `qc[]`
(gate / ok / detail / critical), `captions[]` (output-time cards with words,
margin, emphasis indices, fillers omitted), `alternatives[]`, `fit_log[]`,
`notes[]`, `tile_map`, `mismatch_with_scorer`. `short_plan.txt` is the
human view (`shorts_editor.describe`).

## 5. CUTTING / CAPTION / REFRAME LOGIC

- **Turns:** `>>` markers, mid-sentence markers merged, then every block
  re-split per sentence by what is said (bench vocabulary, tells, receipts,
  second person vs first person, deferential answers, counsel markers);
  diarisation overrides Boyd / not-Boyd when available.
- **Candidates:** anchor → payoff turn (moved to Boyd's answer if the anchor
  is on the other side) → the claim before it → setup back to a substantive
  opener within 30 s → a short reaction after. Long turns keep the sentences
  that do the beat's job; the payoff keeps its lead-in and the sentences the
  editorial quote covers (or the anchor line + the riff, stopping at
  procedure / acknowledgment / counsel).
- **Compression:** dead air > 1.2 s inside a beat shortened to 0.35 s a
  side; clerical sentences and duplicated lines dropped (max 2 interior cuts
  per beat, else the beat stays whole); every boundary in the silence around
  a word (`no_mid_word_cuts` gate); continuous beats with the same framing
  become one segment.
- **Duration:** over 59 s → drop setup, then reaction, then trim the claim
  and the hook from their fronts — never the payoff line. Under 15 s → extend
  only with the rest of the payoff turn, the exchange just before the hook,
  the reaction; otherwise refuse as too short.
- **Cold open:** when the natural hook scores under 14 and the payoff has a
  ≤ 3 s quotable line, that line is teased first and repeated in place;
  declared with its source range, `nonlinear: true`.
- **Captions:** phrase DP ported from `tools/caption_short.py` (glue words,
  KEEP_TOGETHER, pauses, punctuation), 1–4 words / 15 chars, 1–2 colour-only
  emphasis words (money-moment key words > numbers > lexicon), fillers
  omitted from text only, cards on the speaker's tile (`focus_margins` when
  focused, `slot_margins` otherwise), safe band 288..1248 gated.
- **Reframe:** focus = speaker's tile; a run of ≥ 3 turns under 3 s stays
  duo; the reaction beat looks at the reactor. `render.duo_focus_filter`
  re-splits the canvas per segment (weighted 60/40; `single` available).
  Punch-in ≤ 2 (payoff, then a Boyd hook question). Accents ≤ 2, flagged only.

## 6. SAME-CASE GUARANTEE

The plan reads only the case's span, is bound to `case_key`;
`verify_same_case` (key + ranges) and `verify_chronology` (order, declared
teaser only) run right before the render; the manifest carries
`outputs.short.source_case_key` and the whole plan. Tests: a plan for
`vid:95` is refused for `vid:4000` and for a case with other bounds; a
reordered segment list and an unrepeated teaser raise.

## 7. EXAMPLE DRY PLANS (`tools/short_plan_dryrun.py`, quotes supplied from the eval)

| Case | Result | Beats |
|---|---|---|
| Flores `eWsve0icYUk:2284` (conflict) | OK 82/100, 34.0 s, 4 segments | hook Boyd "Explain to me why your phone being stolen interferes with your ability to get a GED." → turn defendant (phone stolen, emails) → payoff Boyd "So, why didn't you go to the library? You had a chance to commit a failure to identify and an evading on foot. So, why you couldn't evade, run towards your local library… last time I checked…" (punch-in) → reaction "Yes, ma'am." |
| Jimenez `k6O8Ev7XZjU:5773` (quiet consequence) | OK 65/100, 38.0 s, 5 segments | counsel's plea (deferred, "she's looking at 20 years") → Boyd "So, I just have to look at evidence before me… I don't think you'd be a good candidate, but I can tell you right now, I'm not going to send you to 12 years…" (punch-in) → "Yes, ma'am." — counsel's two turns are text-labelled boyd/defendant; diarisation fixes that in production |
| Thompson `JgvW7oCQxuI:8279` (best case) | OK 75/100, 25.6 s, 5 segments | "…my ex-wife never came home that night." → Boyd "So, who told you she was dead?" → "The police cuz I'm telling you it's true…" → Boyd "are you assuming they're dead or you know they're dead?" (punch-in) → "I'm going by what they told me. I'm assuming." Hook 9/25 (defendant statement) — the money moment beat a 77 alternative through the window |
| Gunther `oL6lV6gCyOc:7163` (routine) | OK 84/100, 25.6 s | "is there anything else you need from the court?" → "just your help" → conditions → "And today is my 7-month sobriety." → "Oh, congratulations…" — coherent but benign; the proxies reward its alternation. The case is SKIP at the editorial layer, so it is never made |

Each plan passed all QC gates; alternatives and their failed gates are listed in the `.txt`.

## 8. TESTS (pytest: 139 passed)

Tie to case; exchange beats isolated loud line; payoff never trimmed to
fit; 18 s story not padded; dead air + procedural sentence removed; cuts on
word boundaries; teaser declared and repeated in place; reordered segments
/ unrepeated teaser refused; captions phrase-sized, KEEP_TOGETHER, fillers
omitted, emphasis ≤ 2, timed; focus follows speaker, punch budget, rapid
exchange → duo, unknown tiles → duo; QC invariants; routine case refused
with reason, weak candidate refused with score, out-of-span money moment
ignored; `duo_focus_filter` graph shape + parses and runs under ffmpeg
(testsrc → null); pre-cut ASS cards carry emphasis and margins. Plus the
existing 125.

## 9. RISKS / LIMITATIONS

- **Speaker labels are text-derived in the planner.** Boyd's first-person
  reasoning and counsel's argument misread on some sentences (Jimenez).
  Production adds ECAPA diarisation (Boyd / not-Boyd) on top; counsel vs
  defendant stays text-only. A wrong label puts a caption on the wrong tile
  and a focus on the wrong person — cosmetic, and visible in review.
- **Judge tile:** recognition via `tools/identity.py` (SFace, YuNet);
  fallback is `judge_tile_default: right`, recorded as *unverified*. Wrong →
  focus and slots swap. The legacy path had the same silent assumption.
- **Score proxies** reward alternation and questions; a benign well-formed
  exchange scores like a fight (Gunther 84). Case-level editorial decides
  what gets made; this layer decides how.
- **No real render was run** (per instruction). The focus graph is verified
  by shape and by an ffmpeg parse/run on a synthetic source; a first real
  render should be inspected at 100 %: weighted layout, seam, captions on
  the right tile, watermark position (single mark when focused), mastering.
- **Single-tile focus** would be a ~5x upscale from a 720p two-up; default
  is the weighted two-shot. Revisit if a higher-resolution source appears.
- **Audio accents:** flagged in the plan; no assets, nothing added to the
  audio. Loudness mastering is on.
- **Teaser** only fires for a weak hook with a ≤ 3 s quotable payoff line;
  none of the four dry runs used it.
- **Tunables** (`planner.*`) were set against these four cases; every one is
  a default to be revisited by looking at rendered output, not a rule.
