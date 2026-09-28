# Gates: TEXAS_CASE_SCOUT_V1 Phase 1

Scope: Inspect the repository, build an isolated offline candidate/store/CLI skeleton, prove Boyd compatibility, and record the Phase 2 handoff. No discovery, research, YouTube calls, scoring, or records requests.

Work sequence (solo): inspect and baseline -> models/config/store/CLI -> unit and compatibility checks -> state and handoff.

- [x] G1: Repository inspection covers all requested infrastructure and records reuse decisions.
  EVIDENCE: 2026-09-10 manual source review recorded in README.md: state/authority, config, web/browser, YouTube, SQLite, LLMs, logging, caches, CLI/build, scoring, tests, and Boyd/bodycam boundaries; no remote tools were invoked.

- [x] G2: Scout config, candidate validation, persistence, and CLI behavior pass offline tests including invalid-input controls.
  CHECK: python -m pytest tests/texas_case_scout/test_skeleton.py -q
  EXPECT: passed
  EVIDENCE: exit=0; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\natha\Projects\boyd-clips; path=e664ef287f63/57 entries; output=......................................                                   [100%] | 38 passed in 0.10s

- [x] G3: Scout imports and commands stay isolated and Boyd imports/startup pass in temporary storage.
  CHECK: python -m pytest tests/texas_case_scout/test_boundaries.py -q
  EXPECT: passed
  EVIDENCE: exit=0; shell=C:\WINDOWS\system32\cmd.exe; cwd=C:\Users\natha\Projects\boyd-clips; path=e664ef287f63/57 entries; output=...                                                                      [100%] | 3 passed in 0.62s

- [x] G4: Existing tests show no new regression, existing Boyd source/config stays unchanged, and the installed CLI runs.
  EVIDENCE: PowerShell, cwd C:/Users/natha/Projects/boyd-clips, exit 0: baseline python -m pytest tests -q = 210 passed in 8.58s; final = 251 passed in 8.93s. SHA256 comparison: 61 existing source/config/test/spec/prompt files unchanged; STATE history byte-preserved; only pyproject entry/package-data additions. PACKAGE_SMOKE_OK: wheel/config/both entries verified, Scout executed from wheel, installed Boyd/Scout help and Scout empty startup passed. Console Scripts directory absent from PATH; module invocation documented.

- [x] G5: STATE.md records the delivered skeleton, measured checks, limitations, and exact Phase 2 starting point.
  EVIDENCE: Read the prepended 2026-09-10 STATE entry and README handoff: Phase 2 begins at cli.py:main scout branch, fixture-based discovery normalization and source identity/deduplication before live wiring. Prior STATE bytes checked unchanged. No live discovery, research, YouTube, LLM, records request, or production run.

Oracle controls: temporarily enabling live_discovery in the packaged config
caused the default-config test to fail (exit 1, one expected failure).
Temporarily adding a Boyd import to Scout caused the offline boundary test to
fail (exit 1, one expected failure). Both mutations were restored before the
passing G2/G3 checks. The boundary suite also exercises actual socket and
subprocess API calls under rejecting guards before relying on those guards.
