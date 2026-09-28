# Run Texas Case Scout V1

This is the playbook for an agent-assisted public-source run. It is not an unattended crawler. The package generates queries, ingests reviewed evidence, collects bounded YouTube metadata, validates provenance, scores, persists and reports. An agent must execute public web searches and check identities and factual claims. Do not report a query plan or a successful empty import as completed research.

For the current footage-first TX BODYCAM route, use
`docs/texas_case_scout/MONITOR-BRIDGE.md`. That bridge accepts daily monitor leads
and standalone reviewed official incident bundles, then prioritizes actual
multi-camera availability. This original run remains the concluded-case discovery,
research and opportunity-scoring route.

## Scope and authority

Read the current `STATE.md`, repository `AGENTS.md`, this document and `PHASES-4-5.md`. Work only in the isolated Scout package, tests, documentation and `state/texas_case_scout/`. Preserve unrelated Boyd work. The existing implementation and schemas are the source of truth for imports; older Phase 1/4 restrictions in historical documents describe those earlier requests.

A normal run uses the previous 90 days for the **major development**, not the original crime. Seek approximately 20 legitimate Texas serious-crime cases across multiple public sources, including existing candidates. Do not force weak results to reach a number. Review and save research batches of at most ten; output at most ten ranked cases. Never merge solely by name. Keep co-defendants and different incidents separate.

No records requests, form submissions, emails, fees, paid services, image generation, publishing or media downloads are authorized by this playbook. Draft text is for human review only. News packages and private surveillance are not automatically reusable. Ordinary public search and metadata calls are sufficient; do not install a paid integration.

## Execution

1. Inspect the working tree, current config and isolated SQLite database. Back up the actual database through SQLite's backup API before changing records. Record the run date and preserve original IDs and `first_seen` values.
2. Generate a current query plan with `python -m texas_case_scout scout --queries --days 90`. Execute bounded searches using an available public web search tool. Use Texas/local news, DA releases, police/sheriff releases, clerk and court sources. Texas has no single statewide trial-court search. Distinguish article publication dates from disposition dates. Keep a source/exclusion log.
3. Save article/results as JSON following `discovery.ArticleResult`. Use `content_kind: reviewed_summary` when an agent writes the extracted account. Never label rewritten evidence as a raw article. Ingest through `scout --input PATH --days 90 --limit 10`, in bounded batches. Inspect extraction and deduplication results before proceeding.
4. Use `research.py`'s schema to verify disposition and reconstruct the original police encounter. Every retained fact needs a source URL. Search court/appellate records by jurisdiction and matched case identity. A missing result supports only `NO_ACTIVE_APPEAL_FOUND`; it is not appeal clearance. Use `SENTENCED_APPEAL_CHECK_NEEDED` when an official current docket was not checked. Keep active prosecution, active appeals and unverified sentencing explicit. Import using `research --input PATH`.
5. Search public footage for the strongest candidates with name, victim, agency, city, incident date and media terms. Keep incident response, initial detention, later warrant arrest, interview and booking separate. A reference to a trial recording is not a publicly located exhibit; a recorded interview may be audio only. Save the availability schema with `footage --input PATH`.
6. Collect metadata with `youtube CASE_ID --live --out PATH`. Each call uses three bounded searches. Follow a small number of meaningful external video leads when needed. Manually reject wrong-name, wrong-state, wrong-year and different-event hits. Save meaningful video titles, channels, canonical URLs, observed views and exact upload dates when available. Do not guess missing fields. Use metadata-only watch checks to resolve dates/identity; no media download. A broad incident query can find coverage that an exact name query misses.
7. Build an `evaluation.py` review for each researched candidate. Use the fixed 25/20/20/15/10/10 weights, sourced editorial reasons and three factual titles without the defendant's name. Do not reward graphic injuries. Classify public footage separately from predicted recording types. Review request fields against one specified event; do not borrow a scene-response time for a later arrest. Government case numbers and police incident numbers are distinct. Confirm the current agency records route. Oklahoma/federal custodians require their own jurisdiction review. Import through `evaluate --input PATH`.
8. Export with `python -m texas_case_scout report --top 10 --out docs/texas_case_scout/runs/YYYY-MM-DD`. This command reports all current evaluated database candidates; the agent must first check the run's recency scope. If old candidates fall outside the requested window, pass an explicitly filtered candidate list to `reporting.write_reports` and record that selection in the run log. Do not delete historical cases to filter a report.
9. Sanity-check the exact exported Top 10: duplicate identity, Texas jurisdiction, recent development, unresolved prosecution, appeal confidence, factual arrest chronology, original media source, major competing videos, unknown fields and source links. A high numeric score does not override `HOLD_STATUS`, `SKIP_SATURATION` or `SKIP_WEAK_FOOTAGE`.
10. Run `python -m pytest tests/texas_case_scout -q` and enough existing Boyd tests to cover imports/startup; after code changes, `python -m pytest tests -q` is the established complete tests directory. Verify SQLite integrity, current evidence digests, report/database identity, and preserved existing IDs/first_seen. Update `STATE.md` with exact results, remaining source gaps, output paths and the next action. Stop.

If public search is unavailable or a portal fails, record the failed check and preserve unknowns. Do not replace missing research with invented observations, a score of zero competition, or a claim that no appeal exists.

## Exact next-run command on this machine

The installed `codex exec --help` was inspected on September 12, 2026. From PowerShell:

```powershell
codex exec -C C:\Users\natha\Projects\boyd-clips "Read docs/texas_case_scout/RUN-SCOUT.md and run one bounded live scout: previous 90 days, top 10."
```

This launches an agent-assisted task with the installed Codex configuration. It does not schedule a recurring job. Model choice and public-search availability follow that configuration. The command syntax was checked; a fresh second Codex session was not launched as part of the completed run.

To regenerate the existing report without any new research:

```powershell
python -m texas_case_scout report --top 10 --out docs/texas_case_scout/phase6
```
