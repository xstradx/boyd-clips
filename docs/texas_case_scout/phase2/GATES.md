# Gates: Texas Case Scout Phase 2

Scope: Build multi-source discovery query generation, article/result ingestion,
candidate extraction, normalization and conservative case deduplication. Run one
small live discovery test near ten case observations, persist the canonical
candidates and record the Phase 3 starting point. No arrest research, bodycam
lookup, YouTube saturation, scoring, or records requests.

Work sequence (solo): inspect/baseline -> discovery and canonical merge ->
offline fixtures/compatibility -> bounded live input -> saved evidence/state.

- [x] G1: Discovery queries, extraction, normalization, deduplication, missing fields and source merging pass positive and negative fixture tests.
  CHECK: python -m pytest tests/texas_case_scout/test_discovery.py -q
  EXPECT: passed
  EVIDENCE: 23 discovery tests passed; 64 Scout tests passed including guard controls.

- [x] G2: Existing skeleton and Boyd startup tests pass with legacy records/config preserved.
  CHECK: python -m pytest tests -q
  EXPECT: passed
  EVIDENCE: Full suite: 274 passed in 8.91s. Legacy schema/config and fresh-process Boyd startup passed.

- [x] G3: The bounded live batch is saved with source URLs, date basis, discovered/deduplicated counts and source limitations.
  EVIDENCE: 10 reviewed source observations saved as 8 canonical candidates, 2 duplicate merges. Batch and Phase 2 candidate snapshot are under state/texas_case_scout/batches/.

- [x] G4: Existing Boyd code/config remains unchanged and STATE.md has an exact Phase 3 handoff.
  EVIDENCE: Changes confined to Scout source/tests/docs and STATE.md since the Phase 2 baseline; Phase 3 begins with the saved eight candidates.
