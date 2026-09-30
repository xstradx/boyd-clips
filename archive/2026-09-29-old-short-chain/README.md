# Old Short chain (and old long-form builders), archived 2026-09-29

Nathan, 2026-09-29, after the old packaging was archived:

> "remove any other old bs you see"

(the same day, on packaging: *"kill the older version your version is it"*).

From this date there is ONE way a Short is made: `boyd run` -> `src/boydclips/pipeline.py`
-> `payoff_editor` (the brain edits from the whole-hearing `CASE_FILE.md`) ->
`render.render_short`. The long-form has one entry too, `longform.build_longform` (run by
`boyd run`; `scripts/rebuild_longform.py` and `scripts/build_case_longform.py` stay as thin
callers of it). Everything here is the parallel manual route that ran beside them. Nothing
was hard-deleted; paths mirror the live tree.

## What the live path still used, measured before the move

An import/reference graph of `src/boydclips/*` (code only, docstrings excluded, followed
transitively through `tools/`) reached the old chain through exactly one edge:
`tools/check_reveal.py --selftest` CONTROL 2 imported `caption_short` + `short_engine` to
render pass/fail controls. The pipeline itself calls only `check_reveal.voiced_gate` /
`envelope_db` / `voiced_onset` / `speech_floor`, which never touched them. CONTROL 2 was
removed (CONTROLS 5 and 6 already prove pass and fail on the live renderer,
`render.build_rail_ass`); the file before is `tools/check_reveal.pre-trim.py`. `render.py`
and `refine.py` named `make_short` / `short_engine` in docstrings only - no import, so
nothing had to move into a live module.

Kept live because the live path imports them: `tools/check_reveal.py`, `tools/check_short.py`
(post_queue), `tools/floor_stamp.py` (render), `tools/master_audio.py`, `tools/identity.py`,
`tools/expression.py`, `tools/align_words.py` (short_align), `tools/make_vertical_source.py`,
`tools/package_case.py`. Also kept on purpose: `tools/solve_grade.py` (it generated
`config/short_floor.json` `grade.eq`, which `render.short_grade_filter` reads) and
`research/longform_style/` (today's nurse long-form work).

## What is here and why

**The manual Short chain** (`tools/`): `short_chain.py` (R48's "one command"),
`make_short.py`, `short_engine.py`, `pick_window.py` (it encoded the retired *"NEVER include
the outcome"*), `caption_short.py`, `check_short_pace.py` (R58), `tighten.py`, `snap_cuts.py`,
`recut.py`, `short_timeline.py`, `check_short_entry.py`, `speakers.py`, `gatemode.py`, and the
fixtures only their selftests read (`tools/fixtures/timeline/`, `tile_boyd_sanchez.jpg`,
`tile_defendant_sanchez.jpg`).

**Its entry points and helpers** (`scripts/`): `make_short.py`, `make_short_auto.py`,
`caption_short.py`, `tighten_short.py`, `who_speaks.py`, `audit_cuts.py`, `check_vertical.py`;
the editor pages and studio (`build_editor.py`, `build_short_editor.py`,
`build_browse_editor.py`, `build_studio.py`, `studio.py`, `studio_server.py`,
`suggest_edit.py`, `index_moments.py`); `batch_vertical.py`, `run_case.py`,
`clip_moments.py`; the Thompson hand builds with the old 25-59 s window
(`build_thompson_formA.py`, `build_thompson_v3.py`, `caption_thompson_style.py`); the
caption-variant experiments (`caption_variants.py`, `calibrate_variants.py`,
`caption_edit.py`).

**Old long-form builders** (`scripts/`): `build_longform.py` + `build_body.py` (Castillo),
`build_arc.py`, `build_compilation.py`, `build_thompson_longform.py` (the last three already
said DEPRECATED 2026-09-28), and the Castillo document-card opening (`doc_cards.py`,
`real_doc_cards.py`, `eval_open.py`, `castillo_open.*`).

**Package modules nothing live imported** (`src/boydclips/`): `refine.py` (cut snapping for
make_short / suggest_edit), `spotlight.py` (the red ring + arrow Short treatment - Nathan
2026-09-28: *"on the short can you remove the wrapper of the voice the circle and arrow"*),
`arcs.py` (only `build_arc.py` read it).

**Tests** (`tests/`): `test_spotlight.py` whole; `test_audit_editor_whole_hearing.pre-trim.py`
(its `refine.fit_to_limit` test went with refine).

**Root docs** of the old engine: `GATES-shortengine.md`, `GATES-timeline.md`,
`GATES-shortlook.md`.

**Registry and checkers**: `spec/NATHAN_RULES.md` - 20 rows ARCHIVED with the date, R48
marked RETIRED, R58's check marked archived, rows added for the live `check_reveal.py` /
`check_short.py`, identity / master_audio / align_words / floor_stamp evidence re-pointed at
the live callers (before: `spec/NATHAN_RULES.pre-trim.md`). `tools/selftest_all.py` no longer
runs the chain's 11 selftests; `tools/check_rules_refs.py`'s build path is the `boyd run`
Short path (`pipeline.py`, `render.py`, `short_align.py`, `post_queue.py`) instead of
make_short / short_engine / short_chain; `tools/modules.py` drops spotlight. Pre-trim
copies of all three are in `tools/`. Smaller text fixes (git has the before): the
`render.short_grade_filter` and `cta.py` docstrings, `tools/reverse_edit.py`'s "our 45-59 s"
labels, and a RETIRED note over `spec/CONTENT_SPEC.md` §3 (Forms A/B, 25-59 s, 59 s ceiling).

Retention check: no `out/review/` folder lost its protection - none of the 217 was named only
by a moved tool or module.

## Rolling back

Copy a file back to its live path (drop `.pre-trim`) and restore the registry rows from the
pre-trim copy or git. Do not do this without Nathan: he retired this route.
