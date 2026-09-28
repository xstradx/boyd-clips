# Editorial-decision layer — where it lives (inspected 2026-09-06)

Read-only inspection. Nothing changed. Written so the editorial layer can be
replaced without touching the working mechanics around it.

## Two paths exist

**A. The daily pipeline** (`src/boydclips/pipeline.py`, `boyd run`): discover →
transcript → `Analyzer.segment` → `Analyzer.score` (safety + rubric, gates) →
select → `Analyzer.package` (titles, description, hook, thumbnail quote) →
render → `thumbnail.build` (Q3 builder) → publish (`autonomy.mode=manual`).
Every editorial decision on this path is a Claude call driven by a versioned
prompt file plus hard gates in `config/pipeline.yaml`.

**B. The manual/tool path** — what every posted video actually went through:
`tools/hearing_measure.py` (cut a docket into hearings, measure, `find_score` /
`rank_score`, `picker.json` gates) → `tools/banger_digest.py` (R50: quoted
lines, category scores) → a human pick → `config/cases.json` (hand-set
`judge_t`, `plate_t`, `white`/`yellow` thumbnail text, `kicker`, story note) →
`tools/short_chain.py` / `scripts/build_case_longform.py` / `tools/thumb_pipeline.py`
(now `thumbgen/`) → copy written by the session → `tools/check_title.py`
(R41 formula) → posted by hand. UNCERTAIN whether any of the seven live videos
ran path A end-to-end; their `cases.json` entries all carry hand-set values.

## The editorial files, by decision

| decision | mechanics (keep) | editorial content (replaceable) |
|---|---|---|
| transcript analysis / case boundaries | `transcribe.py`, `Transcript.render_for_llm`, `Analyzer._call`, `llm.py` schema/retry/repair, `SEGMENT_SCHEMA` | `prompts/segment_cases.md` (v1.0.0) |
| video selection (what is worth publishing) | `Analyzer.score` batching, `_valid_span`, `_check_gates`, ranking, `confirm_selection`, `run_daily` repeat-defendant preference, `hearing_measure.cut/measure` | `prompts/score_cases.md` (v1.1.0: safety R1–R4 + rubric dimensions), `config/pipeline.yaml` `analysis.rubric_weights` + `analysis.gates` (min_total_score 50, requires_pushback, requires_shortable), `config/picker.json`, `banger_digest.py` category weights |
| short moment (30 s) | `moments.py` scan/novelty/tells, `momentrun.py` | `prompts/judge_moments.md` (out_of_pocket rubric) |
| titles | `_trim_title`, `title_band_ok`, censor, `check_title.py` mechanics | `prompts/package_post.md` §Title rules, `spec/PACKAGING.md`, R41 text in `check_title.py` / `spec/NATHAN_RULES.md`, `title_grammar.py` measured formula |
| description | `package_post` schema fields, `PROCEEDING_LABELS`, publish ordering | `prompts/package_post.md` §Description, guilt-posture table |
| thumbnail copy | `split_thumbnail_quote`, `_quote_appears` (hook verified against transcript) | `package_post.md` thumbnail_quote rules; `cases.json` white/yellow on path B |
| thumbnail image | `thumbgen/make.py` (new), `thumbnail.py` (old Q3, still the daily default) | the per-case prompt/story text in `thumbgen/make.py` |

## What must NOT change when the editorial layer is swapped

- `llm.py` schema validation / JSON repair / retry; `SEGMENT_SCHEMA`,
  `SCORE_SCHEMA`, `PACKAGE_SCHEMA` field names (pipeline, DB rows and manifest
  read them). New rules change the *prompt text* and the *weights/gates*;
  changing schema fields means touching `state.py`, `pipeline.py`, `publish.py`.
- Safety gate ordering: safety before rubric (`_check_gates`), `SAFETY_RULES.md`.
- `censor()` on every text surface; guilt-posture wording; 70-char ceiling.
- `_quote_appears` verification of hook and thumbnail quote.
- `autonomy.mode=manual`.

## Known dead/unwired editorial config

- `analysis.notoriety` — `enabled: false`; nothing reads it (verified in the
  file's own note, 2026-08-18).
- `requires_self_contained` — retired, replaced by `requires_pushback`.
- `banger_digest.py` and `hearing_measure.py` are NOT called by `pipeline.py`;
  they are the manual path.

## Where new "Judge Boyd rules" would land

1. Selection: `prompts/score_cases.md` PART 2 dimensions + `analysis.rubric_weights` + `analysis.gates`; mirror in `hearing_measure.find_score/rank_score` and `banger_digest` weights so both paths agree.
2. Titles/descriptions/thumbnail text: `prompts/package_post.md` + `spec/PACKAGING.md` + `tools/check_title.py` (its scoring formula), keeping the schema.
3. Short moment: `prompts/judge_moments.md`.
4. Thumbnail story/prompt: `thumbgen/make.py` variant prompts (no numeric rules).
Bump each prompt's `version:`; `Analyzer.prompt_versions` records it in the manifest.

---

## Implemented 2026-09-06 — BOYD_EDITORIAL_V2

The editorial layer above was replaced; the mechanics were not. One definition
of a good Judge Boyd video now lives in `src/boydclips/editorial.py` and every
reader quotes it:

| decision | file | what changed |
|---|---|---|
| rubric + gate + tiers | `src/boydclips/editorial.py` (new) | seven dimensions on their own maxima (story_engine 20, payoff 20, boyd_factor 15, stakes 15, clarity 10, packaging 15, thumbnail 5), gate reasons, tiers A 85 / MAKE 78 / HOLD 70, repeat tie-break window 3, title/quote flags, rationale block |
| selection prompt | `prompts/score_cases.md` v2.0.0+BOYD_EDITORIAL_V2 | safety first (unchanged), then the editorial eligibility gate, story angle, seven scores, tiers, mini-story shortability |
| selection code | `src/boydclips/analyze.py` | `scores` dims from editorial.DIMENSIONS; additive `editorial` block (gate, story angle, money moment, title angles, weakness, decision); total = clamped sum; `_check_gates` order safety → editorial gate → tier → audio → shortable; rationale logged per candidate |
| config | `config/pipeline.yaml`, `src/boydclips/config.py` | rubric_weights = the maxima; gates min_total_score 78 / hold_threshold 70 / requires_editorial_gate; requires_pushback and rank_multiplier inert and marked deprecated; tie_break_window 3 |
| packaging prompt | `prompts/package_post.md` v3.0.0+BOYD_EDITORIAL_V2 | title objective + rules 1–9 + families + generate/score/select, title↔thumbnail complementarity, verbatim 2–6-word quote, formulaic 3-paragraph description; additive `packaging_rationale` field |
| title checker | `tools/check_title.py` | accuracy refusals unchanged; editorial flags from editorial.py; measured niche signals reported, no longer scored |
| spec | `spec/PACKAGING.md` | Titles section rewritten to the ruleset; measured notes demoted to background |
| short moments | `prompts/judge_moments.md` v2.0.0+BOYD_EDITORIAL_V2 | mini-story (setup → tension → payoff), five-part score inside the existing `out_of_pocket` field, cut rules |
| manual path | `tools/banger_digest.py`, `tools/hearing_measure.py`, `config/picker.json` | proxies labelled by dimension with weights from editorial.PROXIES (charge words demoted, reveal/excuse added); `--editorial` runs the daily prompt on a hearing and prints the same rationale; ranking gate → total → story → payoff → packaging |
| thumbnails | `thumbgen/make.py` | editorial brief (story angle, money moment, final title, verified quote, who dominates, why) + image-selection priority injected into the per-case prompt; renderer untouched |
| audit trail | `src/boydclips/pipeline.py` | `work/<vid>/editorial_rationale.md` sidecar; warning when a cached docket predates the ruleset |
| evaluation | `tools/editorial_eval.py` (new) | re-scores stored cases with the current brain, optional packaging, markdown table |
| tests | `tests/test_pipeline.py` | rubric/prompt/config agreement, gate order, HOLD/SKIP naming, clamped sum, repeat tie-break |

Not changed: `transcribe.py`, `llm.py`, `Analyzer._call`, batching, `censor()`,
guilt posture, `_quote_appears`, `_trim_title` / 70 ceiling, publish ordering,
`autonomy.mode=manual`, DB schema, manifest structure, `SPEC_VERSION`.

## Stabilisation pass 2026-09-06 (before acceptance)

1. **Cache versioning** — `work/<vid>/scored.json` is now
   `{"rubric_version": <score_cases prompt version>, "cases": [...]}` and every
   scored case carries the same stamp (`analyze.RUBRIC_VERSION_KEY`). The
   version mechanism is the existing one: prompt front matter →
   `Analyzer.prompt_versions` → manifest, the same string the `rescores`
   table already keys on. `analyze.score_cache_load()` rejects a bare list
   (retired rubric) or any other version; `analyze_docket` then re-scores
   instead of reusing; `run_case` re-scores a stale DB row under the current
   prompt (safety gate included, full docket) and refuses unless it clears
   the current gates; `scripts/backfill_analyse.py` no longer counts a stale
   cache as done; `scripts/rescore.py` writes the versioned shape.
2. **One packaging authority** — `spec/NATHAN_RULES.md` R41 is RETIRED and
   points at `spec/PACKAGING.md` § Titles (BOYD_EDITORIAL_V2); the checker
   registry row and the youtube-channel skill §1c point the same way.
3. **Repeat-defendant tie-break wired** — `Pipeline._repeat_tiebreak()` runs
   on the ELIGIBLE list in `run_daily` after every gate; repeat =
   `repeats.find_episodes` (≥ `min_dockets` distinct dockets in the store);
   ordering = `editorial.tiebreak_order` (window from
   `analysis.repeat_defendant.tie_break_window`, default 3). No multiplier;
   HOLD/SKIP never reach it; failure leaves the order untouched; manual
   confirmation unchanged.
4. **Legacy scripts** — `scripts/shortlist_brief.py`, `peek_rescore.py`,
   `rescore_repeats.py` (+ their caller `repeat_shortlist.py`) carry a LEGACY
   banner in the docstring and on stderr; dimension reads now come from
   `editorial.DIMENSIONS`. They are the 2026-08-18 repeat-shortlist workflow,
   not on the daily path.
5. **Production scoring context (finding, not changed)** — see the session
   report / STATE.md.

## Story-preserving long-form cap — 2026-09-06

`produce()` used to enforce `output.longform.max_duration_s` by walking the
dead-air-trimmed pieces from the front and cutting the tail. Replaced by
`src/boydclips/capfit.py`:

- PROTECTED, must survive whole: the first `setup_s` (90) of the case; the
  money-moment window `money_moment_s − payoff_lead_s (30) … + payoff_aftermath_s
  (60)`; the last `ending_s` (45). Anchors = protected + the model's own
  `short_segments` beats.
- Money moment resolved from existing structured outputs, in order:
  `editorial.money_moment_s` → `short_segments` turn/button/moment →
  `hook_start_s` → none (setup + ending only). Out-of-span values ignored, said so.
- Fill: every anchor grows outward by the same radius r; r is the largest
  radius whose kept free time fits the budget. What is dropped is the free
  material farthest from any anchor. Interior cut edges snap outward to the
  nearest transcript pause within 3 s (never inward, never into a protected
  region). Kept ranges are intersected with the original pieces so no dead-air
  cut is bridged; slivers under `min_piece_s` are dropped.
- If protected regions alone exceed the cap: `CapFitError` with the numbers;
  `run_daily` logs it as a production failure and the docket stays pending.
  Nothing is truncated silently.
- The plan (protected / anchors / kept / dropped / money-moment source) rides
  into the manifest under `outputs.longform.cap_fit`.
- Config: `output.longform.cap_fit`. Dry run without media or model calls:
  `tools/cap_fit_dryrun.py CASE_KEY [--money-moment T] [--cap N] [--no-trim]`.
- Correction to the earlier finding: under production settings (dead-air
  25 s) Jimenez trims to 1,135 s and already fits; the tail-cut only bit on
  cases with fewer long pauses. The planner is exercised by those.

## SHORTS_BRAIN_V1 — review-only editorial handoff (2026-09-12, implemented, not wired)

`PRODUCER_BRAIN_V1` now owns the upstream Short judgment inside its validated
`short_plan`: an independent `MAKE`, `HOLD`, or `SKIP`, the watchability reason,
known limitation, chronological source sequence, and explicit truthfulness
guard. `MAKE` must fit a complete 15–59 second mini-story; an incomplete source
or an honest outline that cannot fit becomes `HOLD`. This is a versioned
contract, not another model call or renderer.

The intended handoff is `PRODUCER_BRAIN_V1 → SHORTS_BRAIN_V1 →
SHORTS_EDITOR_V2`. It is deliberately not connected to `Pipeline` yet and does
not diarize, caption, reframe, mix, render, upload, or publish. The existing V2
editor below retains those technical responsibilities and must independently
prove the final artifact.

## SHORTS_EDITOR_V2 — the short's own editor (2026-09-06, implemented, awaiting review)

**Where it lives.** `src/boydclips/shorts_editor.py` (planner, scoring, QC,
plan format), `render.duo_focus_filter` + `render_short(focus_plan=…)` +
`render.build_ass(precut=…)` (renderer hooks), `Pipeline._short_v2` /
`_short_legacy` / `_judge_tile_map` / `_master_short_audio` /
`_short_render_qc` in `pipeline.py`, `tools/short_plan_dryrun.py`,
config under `output.short` (`editor`, `focus_*`, `judge_tile*`,
`master_audio`, `planner.*`), tests `test_short_v2_*`,
`test_render_focus_graph_is_well_formed_and_parses`,
`test_build_ass_precut_cards_carry_emphasis`.

**Old flow.** Score-stage model writes `short_segments` → `plan_short_segments`
clamps/tail-trims → static duo stack → grouped 3-word captions → render.
Nothing checked the beats told a story; a refusal read "beat plan rejected".

**New flow.** `produce()` → `_short_v2`: plan on the transcript alone (turns
from `>>` markers, re-split per sentence by what is said, diarisation
overriding Boyd / not-Boyd when available) → anchors (money moment, model
beats, tells, receipts, answered excuses) → candidate mini-stories
(setup → turn → payoff → reaction) → compression (dead air, procedure,
duplicates; cuts only in the silence around words) → duration fit (setup
first, reaction, claim front; payoff line never; extension only with the
story's own material) → 100-point score, disqualifiers → QC gates → the
winner, or an explicit refusal → tile probe + judge recognition + diarisation
→ final plan → captions from the plan's cards → render with per-segment focus
→ loudness master (`tools/master_audio.py`) → render QC → clip saved, plan in
the manifest (`outputs.short.edit_plan`, `source_case_key`, `short_editor`).

**Same-case guarantee.** One case row drives both cuts: the plan reads only
the case's span, is bound to `case_key`, and `verify_same_case` /
`verify_chronology` re-check the binding, the ranges and the order right
before the render.

**Known limits (measured on the dry runs, see
`out/short_plans/*.txt`).** Text-only speaker labels misread Boyd's
first-person reasoning monologues as the defendant on some sentences;
production has ECAPA diarisation on top, dry runs do not. The score proxies
reward alternation, so a benign but well-formed exchange (Gunther) scores
well — the case-level editorial decision (SKIP) is what keeps it unmade.
No audio-accent assets exist; accents are flagged in the plan only.

**2026-09-06, after Nathan's review of the first Flores render — three
regressions fixed** (full account:
`docs/SHORTS-EDITOR-V2-REGRESSIONS-2026-09-06.md`): the planner no longer
assembles beats — the body is one contiguous window with audited joins
(`interior_cuts`, `question_answer`, `verify_continuity`); captions are the
legacy `group_words` cards via the shared `render.caption_cards`, built from
the kept words mapped through the render segments; the colour correction is
the SHORT FLOOR grade (`render.short_grade_filter`) on both render paths.

**2026-09-06, third pass — the fixed courtroom layout** (full account:
`docs/SHORTS-EDITOR-V2-LAYOUT-2026-09-06.md`): `src/boydclips/layout.py`
(50/50 slots, divider 960, subject-centred windows from measured anchors,
punch inside the tile, the one overlay layout + collision QC),
`src/boydclips/captions.py` (phrase planner over kept-word indices, provider
hook), `render.duo_punch_filter` / `build_rail_ass` / `visual_qc`. No end
card on the V2 short.
