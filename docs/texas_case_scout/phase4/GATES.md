# Texas Case Scout Phase 4 acceptance

Scope: Use the eight saved candidates. Recheck unresolved disposition/custody evidence, assess public footage availability for the six candidates beyond pending prosecution, identify supported custodian leads, and persist results. Richards/Nicks remain held. No new discovery, YouTube saturation/search, scoring, records requests or Boyd changes.

- [x] Source-backed availability distinguishes a referenced recording, a publisher clip lead, and inspected public media; unsuccessful searches never mean no recording exists.
- [x] Existing reports/IDs/timestamps survive; bounded atomic imports reject wrong identities, unsupported media claims, stale inputs and invalid URLs.
- [x] Live results, exact queries, custodian evidence and unresolved legal/custody flags persist for all eight existing candidates.
- [x] Relevant tests and Boyd startup pass; STATE.md and Phase 4 report record results and next starting point.

Reuse: SourceReference, CandidateCase JSON payload, CandidateStore transactions, argparse and offline tests. Stop after Phase 4 evidence and checks; no next-phase integration.

Evidence: 334 passing tests; eight persisted reviews; 59 facts; 12 media leads (one unique inspected clip); 16 inferred custodians. SQLite integrity and pre-phase protected-file hashes pass. The historical STATE bytes are preserved exactly. See REPORT.md, RESEARCH.md and the runtime Phase 4 run manifest.
