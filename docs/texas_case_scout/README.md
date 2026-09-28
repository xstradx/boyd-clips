# TEXAS_CASE_SCOUT_V1

Phases 1–5 and the bounded Phase 6 run are complete. Start with the [latest Top 10](phase6/TOP-10.md),
[run evidence and limitations](phase6/RUN-NOTES.md), [next-run playbook](RUN-SCOUT.md)
and [current architecture and commands](PHASES-4-5.md). [Phases 2–3](PHASES-2-3.md) describe
discovery and research. Earlier Phase 1/4 text below is historical; the current
config is version 4. Live discovery and factual interpretation remain analyst-assisted.

## Historical Phase 1 inspection

An isolated offline sibling package in `src/texas_case_scout`. Its eventual
purpose is to find recently concluded/high-interest Texas criminal cases,
research arrests, assess likely police footage, check existing online footage
and YouTube saturation, and rank opportunities. Only the storage and command
skeleton exists in this phase.

## Repository inspection and reuse decision

Inspected the current working tree on 2026-09-10 before implementation. The task
directory was empty; the existing project is `C:/Users/natha/Projects/boyd-clips`.
It already contained substantial uncommitted work, which is preserved.

| Area | Existing infrastructure | Decision for Scout |
| --- | --- | --- |
| State and authority | Latest `STATE.md`, `PROJECT_SOURCE_OF_TRUTH.md`, `CLAUDE.md`, `spec/SPEC.md`, `spec/SAFETY_RULES.md`; bodycam work also has `BODYCAM-STATE.md` | Add a dated Scout entry to STATE. Boyd editorial and courtroom-footage assumptions do not become Scout policies. |
| Packaging and CLI | `pyproject.toml`: setuptools, `src/` discovery, `boyd = boydclips.cli:main`; `boydclips/cli.py`: argparse, `main(argv)`, integer exit codes | Reuse the build and CLI conventions; add a separate entry point. No new dependencies. |
| Config | `boydclips/config.py` loads `config/pipeline.yaml`, `.env`, Boyd rubric and production-path validation | Keep separate. Package one canonical `defaults/TEXAS_CASE_SCOUT_V1.json`, avoiding a wheel that needs the repository's config directory. |
| Web/search/browser | `boydclips/records.py`: Bexar-specific urllib client with pacing/backoff; `scripts/case_dossier.py`: roster enrichment tied to `state/pipeline.db`; some scripts open local HTML with `webbrowser`; `.firecrawl/` is ignored cache/artifact storage | No general browser/search abstraction found in inspected source. Do not import or call these in Phase 1. Evaluate narrow source adapters later. |
| YouTube | `boydclips/discover.py`: yt-dlp channel docket metadata; `tools/case_search.py`: ytsearch, Boyd/name/cause/title matching, own/source channel exclusions, writes `config/cases.json`; `tools/incidents.py`: agency-channel harvest into `data/bwc/` | No calls/imports. Useful reference for later transport, provenance and identity tests, but matching assumptions and destination paths are Boyd/bodycam-specific. |
| Database | `boydclips/state.py`: stdlib sqlite3, parameterized SQL, JSON payloads, transactions; tables cover dockets/cases/clips/publications/ledger | Reuse these techniques, not the Store implementation or database. Scout owns a separate SQLite file, application ID and schema version. |
| LLM | `boydclips/llm.py`: Backend protocol, Claude CLI/SDK adapters, JSON repair/validation, retries, optional logger; factory reads `analysis.*` | Possible later text-extraction seam after an explicit adapter decision. No wrapper or model call added now. Its validation subset is not a complete general JSON Schema validator. |
| Logging | Standard library named loggers; `pipeline.setup_logging` configures daily files from Boyd config | Reuse standard logging with `texas_case_scout` namespace. CLI verbose messages go to stderr; no Boyd log setup or import-time logging configuration. |
| Caching | `pipeline.analyze_docket` uses versioned `scored.json`; transcripts live under work paths; LLM SDK uses prompt cache hints; `case_search` records dated checks; incidents cache JSON under `data/bwc/` | Reuse version/provenance discipline. No shared cache service found; no research cache built or existing cache consumed in Phase 1. SQLite holds candidates, not fabricated cached research. |
| Scoring | `editorial.py` defines `BOYD_EDITORIAL_V2`, mirrored by analysis/prompts/config; moments and incidents also have domain-specific scores | Do not reuse weights, thresholds, ranking, or Boyd eligibility. Scout score/count fields are null and research statuses remain unchecked. |
| Tests | pytest in `tests/`, temp databases and monkeypatched external calls; `tools/selftest_all.py` is a broader media/checker suite | Add offline Scout tests in a separate directory and run the existing pytest suite. Media renders/thumbnail selftests are outside this skeleton's change surface. |
| Pipeline boundary | `boydclips/cli.py` imports Pipeline; Pipeline opens the production Store on construction and lazily creates Analyzer; run flows through discovery/transcription/scoring/rendering/publishing | Scout imports none of `boydclips`, never constructs its Pipeline, never shares its state/config/cache, and has no publish or records-request command. |

## Files and storage contract

- `config.py` validates exact V1 config keys and rejects every enabled live
  capability. Config loading never reads `.env` or opens the database.
- `models.py` defines `CandidateCase` and `SourceReference`. Candidates carry
  UUID identity, TX jurisdiction, county/court/case number, defendant/charges,
  case status/disposition/date, interest context, arrest fields, source URLs
  with retrieval timestamps, explicit research states, and creation/update
  timestamps. All test records are synthetic; source URLs are never fetched.
- `store.py` defines the SQL schema and `CandidateStore.save/get/count/list_candidates`.
  Scalar identity/status/date/version columns support filtering; the JSON
  payload preserves the whole candidate and its sources. Saves validate before
  writing, update one UUID idempotently, preserve creation time, and roll back
  errors. A caller supplies `updated_at` when changing a candidate.
- SQLite uses `application_id = 0x54534331` and `user_version = 1`. Opening is
  idempotent. Unrelated or unsupported-version databases are refused without
  migrations; the Boyd database is never a migration target.
- Packaged defaults resolve storage relative to the invocation directory:
  `state/texas_case_scout/v1/cases.sqlite3`. Invoke from the repository root for
  the normal project-local store; `state/` is already ignored by git. A custom
  config's relative path resolves against its own directory; `--db` resolves
  against the invocation directory. No candidate database is shipped in git.
- There is no name-based deduplication, cache, researcher, discovery adapter,
  scoring function, scheduler, or records-request client yet. Placeholder
  research states/counts/scores cannot be marked complete through the V1 model.

## Commands

Install/register the console entry point from the repository root using the
existing Python environment:

```powershell
python -m pip install --no-deps --no-build-isolation -e .
texas-case-scout scout
texas-case-scout show CASE_ID
texas-case-scout refresh CASE_ID
```

`python -m texas_case_scout` provides the same command tree. Global options go
before the subcommand, for example `texas-case-scout --db C:/temp/scout.db scout`.

On this machine the editable package was re-registered without changing
dependencies. Its console scripts are installed in
`C:/Users/natha/AppData/Local/Python/pythoncore-3.14-64/Scripts`, which is not on
the current shell's PATH. Use `python -m texas_case_scout scout` (and the same
show/refresh arguments), or invoke `texas-case-scout.exe` by its full path.
No global PATH setting was changed.

| Command | Phase 1 behavior | Exit |
| --- | --- | --- |
| `scout` | Create/open the isolated store and print JSON `scaffold_only`, saved count and `discovery_performed: false`. Creates no cases. | 0 |
| `show CASE_ID` | Print the stored candidate as JSON. | 0 |
| `refresh CASE_ID` | Verify a saved case exists, then print JSON `not_implemented` and `refresh_performed: false`; no case updates. | 3 |
| Missing case/store | Print JSON `not_found` to stderr; an absent store is not created by show/refresh. | 1 |
| Bad config/database | Print JSON `error` to stderr. | 2 |

`scout` succeeding means the local skeleton opened successfully; it does not
mean a discovery run completed or that zero interesting cases exist.

## Exact Phase 2 starting point

Start at `src/texas_case_scout/cli.py:main`, specifically the `scout` branch that
currently emits `scaffold_only`, and use `CandidateCase` / `SourceReference` /
`CandidateStore.save` as the existing input/output boundary.

1. Define the first bounded discovery source and what counts as recently
   concluded/high-interest. Decide recency and source policy explicitly; this
   phase has not invented thresholds or made legal/footage availability claims.
2. Add `src/texas_case_scout/discovery.py` with a source-result-to-candidate path,
   starting with saved synthetic source fixtures. Persist source URL, retrieved
   timestamp and support for jurisdiction/disposition. Retain unknown facts.
3. Add stable source identity/deduplication tests before repeated discovery can
   create duplicate UUIDs. Do not merge cases just because names match.
4. Wire that path to the `scout` branch only when the next phase's source and
   live-execution scope are authorized. Update versioned config validation and
   tests together; record any required schema migration explicitly.

Arrest research, footage likelihood, online footage checks, YouTube saturation,
opportunity scoring and refresh stay unavailable until their respective phases
are implemented. Records requests remain outside this system's current scope.

Run `python -m pytest tests/texas_case_scout -q` first, then `python -m pytest
tests -q`. The boundary suite starts fresh interpreters, rejects attempted Boyd
imports from Scout, rejects networking/subprocesses, and separately tests Boyd
imports/config/Pipeline startup using a temporary database. Positive controls
prove the guards actually reject prohibited operations.

## Phase 1 verification (2026-09-10)

- Before implementation: `python -m pytest tests -q` — 210 passed in 8.58s.
- Final combined suite: same command — 251 passed in 8.93s (210 existing,
  41 Scout), zero failures.
- Deliberately enabling discovery in the packaged config caused the config
  test to fail; deliberately inserting a Boyd import into Scout caused the
  boundary test to fail. Both temporary mutations were restored before the
  passing final run.
- Wheel built with `python -m pip wheel --no-deps --no-build-isolation ... .`.
  Verified the wheel includes the canonical config and both console entries;
  Scout ran from that wheel under `python -I` in a temporary directory.
- Installed Boyd/Scout console `--help` and empty Scout startup passed. Tests
  also exercised Boyd imports/config/Pipeline initialization with an isolated
  temporary database, with external calls blocked.
- No live discovery, research, YouTube query, model invocation, records
  request, or production pipeline run was performed.
