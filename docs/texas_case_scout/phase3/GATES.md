# Gates: Texas Case Scout Phase 3

Scope: verify only the eight saved Phase 2 candidates, reconstruct available arrest facts and predict media. No new discovery, footage lookup, YouTube, scoring or records requests.

Solo sequence: validate evidence contract -> source checks -> persist reports -> offline regression and boundary checks -> STATE and report.

- [x] G1: Sourced facts, requested statuses, bounded batch, appeal uncertainty, media references and persistence round-trip pass positive and negative tests.
  CHECK: python -m pytest tests/texas_case_scout -q
  EXPECT: passed
  EVIDENCE: 88 Scout tests passed within the final full run. Deliberately removing provenance validation caused the expected failure; restored guard passed.
- [x] G2: Full suite and fresh-process Boyd startup pass.
  CHECK: python -m pytest tests -q
  EXPECT: passed
  EVIDENCE: Full suite: 298 passed in 9.02s, including 210 existing tests and fresh-process Boyd startup.
- [x] G3: All eight reports persist; every fact/story has a source; all eleven media types have ratings/reasons; missing fields and appeal limits are explicit.
  EVIDENCE: Eight reports reopened and validated: 48 sourced facts, 88 media ratings, stable case IDs and first_seen, SQLite integrity ok/schema 1.
- [x] G4: Report/STATE document limitations, exact Phase 4 handoff and no changes to Boyd code/config.
  EVIDENCE: REPORT.md and PHASES-2-3.md retain evidence and limitations. STATE.md records the exact handoff. Baseline hash comparison found no unexpected Boyd/config/test changes.
