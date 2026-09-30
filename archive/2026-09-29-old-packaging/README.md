# Old packaging, archived 2026-09-29

Nathan, 2026-09-29, after the handcuffs set built by `tools/package_case.py`:

> "kill the older version your version is it ... remove any other old bs you see"

and earlier the same day: *"fire, i need every future thumbnail to come out like this"*.

From this date the ONLY long-form title + thumbnail method is `tools/package_case.py`
(three angles: A the moment, B before/after, C the fact; real frames; images through
`cover_gen`'s runner; spec/SPEC.md section 5). Everything here is the packaging it
replaced. Nothing was hard-deleted; paths mirror the live tree.

## What is here and why

**The local compositor and its checkers** (`tools/`) - rejected 2026-09-24 (*"you ruined
those short thumbnails"*), off by default since, still run by `tools/selftest_all.py`:
`thumb_pipeline.py`, `thumb.py`, `thumb_type.py`, `verify_thumb.py`, `verify_build.py`,
`thumb_metrics.py`, `verify_thumb_metrics.py`, `check_thumb_grade.py`, `vs_accepted.py`,
`check_variants.py`, `check_clutter.py`, `floor_measure.py`, `check_floor_gates.py`,
`skin_colour_fix.py`, `_colour_target.py`, `_white_patch_corpus.py`, `library.py`
(the reactions library the compositor read), `sidebar_sheet.py` and `thumbeng/` (the
thumbnail engine research whose only wiring was the old boyd-thumbnail skill).

**The direct_gen A/B/C session** - `tools/thumb_direct.py` (+ `thumb_direct_schema.json`)
and `tools/thumb_recaption.py`. The pieces the kept routes still use (`run_codex`, the
text/OCR/face measurements behind the Short cover QC) moved, unchanged, to
`src/boydclips/image_gen.py`; its tests to `tests/test_image_gen.py`.

**The old long-form A/B/C route in the live modules** - kept here as the full files
before the trim (`*.pre-trim.py`; also in git at b5b3d00):
- `locked_packaging.pre-trim.py`: `validate()` (the locked-pair rebuild check readiness
  and upload used). The module stays live because the SHORT's title and cover words come
  from `produce()`; the pipeline now drops its A/B/C pairs (`pipeline._short_copy_only`)
  so nothing prints or offers them. `_name_terms` moved to `src/boydclips/case_names.py`
  (re-exported from locked_packaging for `tools/package_case.py`).
- `cover_gen.pre-trim.py`: the landscape plan (A_base composite, text-swap B/C, arrow-edit
  A), its prompts, arrow measurement, `pending_block`, `verify_landscape`, the A/B/C parts
  of `apply_generation` / `record_review` / `review_sheet` / `status`, the
  "OLD PACKAGING" PENDING note. Kept live: the Short cover step, `make_runner` / `Job` /
  `normalize` / `configured_settings` (package_case uses them), `verify_cover`.
- `readiness.pre-trim.py`: the locked / direct_gen / legacy-compositor candidate checks,
  `_require_packaging_pairs`, the non-cover_gen Short-cover branch. Readiness now refuses
  any long-form bundle without a case-file package, naming this route.
- `pipeline.pre-trim.py`: `_produce_thumbnail` (landscape planning), the old A/B/C lines
  in PACKAGING.txt / UPLOAD.txt, the `pkg["longform_title"]` fallback, compositor
  thumbnail delivery. `upload_packaging` / `publish` / `cli` pre-trim copies likewise.
- `readiness.py.bak`: a stray backup that sat in `src/boydclips/`.

**Tests** (`tests/`): `test_thumb_direct.py` whole; `*.pre-trim.py` copies of every test
file that was cut down (the removed tests covered only the routes above).

**Config**: `packaging.thumbnail.direct`, the landscape style ref, `text_band`,
`arrow_min_frac` / `arrow_absent_max_frac`, `max_images_per_approval: 5` and
`title_min_chars` were removed from `config/pipeline.yaml`; the file before is
`backups/pipeline.yaml.pre-oldpack-20260929`.

## Rolling back

Copy a file back to its live path (drop `.pre-trim`), restore the config backup, and
restore the selftest / NATHAN_RULES registry rows from git. Do not do this without
Nathan: he retired this route.
