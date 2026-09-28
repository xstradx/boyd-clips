# TEXAS_CASE_SCOUT_V1: Phase 4

Phase 4 adds public-media evidence for the existing eight candidates. Six were
checked for media; Richards and Nicks remain held pending sentencing. Legal
status flags remain unchanged. Public-source access gaps are recorded, not
interpreted as completed clerk searches or proof that an appeal does not exist.

See the [availability report](phase4/REPORT.md) and the
[updated arrest evidence](phase4/RESEARCH.md). Phase 3's report remains a dated
historical snapshot. No discovery expansion, YouTube search/saturation, scoring,
records request, production Boyd run, image generation or thumbnail work occurred.

## Architecture and invariants

- `availability.py` validates reviewed evidence, generates two queries for one
  saved defendant and renders a portable report. It performs no network calls.
- `CandidateCase.availability` is an optional schema-1 JSON report. Existing
  candidate payloads load with `None`. SQLite schema/application ID stay at
  1/0x54534331; no table migration or new dependency is needed.
- `CandidateStore.save_availability_batch` imports 1–10 existing researched
  candidates atomically. It rejects duplicate IDs, missing cases, changed
  subject names, stale checks and a digest that differs from current research.
  IDs, first_seen, created_at, research and original provenance are preserved.
- Every media lead names the event and scope. The same defendant can have
  multiple arrest events. An incident clip does not establish capture footage;
  another defendant's arrest does not establish this defendant's arrest.
- Evidence levels are `REFERENCED_RECORDING`, `PUBLISHER_REPORT`,
  `PUBLIC_CLIP_INSPECTED` and `NEWS_COVERAGE_ONLY`. An inspection needs a public
  media URL, method, time, observations and coverage. Sampled frames prove
  neither audio nor complete coverage. News-only evidence uses media type OTHER.
- Custodian leads distinguish agency-role inference from a confirmed holder.
  All live custodian findings are inferences. Retention and release eligibility
  remain UNKNOWN; a camera policy does not establish an individual recording.
- All findings cite registered HTTP(S) sources. URLs with credentials and
  YouTube hosts are rejected. A failed search can have no result URLs, but must
  record its query, outcome and limits. There is no "no footage exists" status.
- Human review must verify that sources support claims. Schema validation
  cannot establish truth, authenticate a video or confirm a custodian's holdings.

`online_footage_status=reviewed` means a dated review exists, not that footage is
public or that all media types were checked. Held cases retain `not_checked`.
Predictions remain separately in `research.media`; counts, scoring and YouTube
fields remain unset. Multiple media types can refer to one publisher clip:
the two inspected Song leads have **one** shared public stream URL.

Each availability report stores a SHA-256 digest of the exact research reviewed.
Later research imports retain the old report as dated evidence. Consumers must
call `availability.is_current(case)` before using it as current evidence; the
rendered report shows this flag. An old report cannot be reimported against
changed research. The importer preserves transactional rollback on all errors.

## CLI and configuration

Existing config v3's reviewed-research capability also gates these local
evidence imports and query plans. No live executor or new capability is added.
Config v1/v2 remain compatible and cannot enable reviewed research.

Run from the repository root. Global `--db`/`--config` options precede commands.

```powershell
python -m texas_case_scout footage --queries CASE_ID
python -m texas_case_scout research --input state/texas_case_scout/batches/2026-09-10-phase4-research.json
python -m texas_case_scout footage --input state/texas_case_scout/batches/2026-09-10-availability.json
python -m texas_case_scout show CASE_ID
```

The query command prints a plan only and refuses pending prosecutions. Import
returns count and IDs. Missing query IDs exit 1; malformed inputs or unavailable
research/store exit 2. No missing database is created. Automatic `refresh`
remains unimplemented. Exact batch replay is idempotent until newer evidence
supersedes it; research must be imported before dependent availability reports.

## Evidence and handoff

Runtime inputs, final snapshot and run manifest are in
`state/texas_case_scout/batches/`. Private local evidence under
`state/texas_case_scout/phase4-evidence/` includes the publisher HTML used to find
the public stream and four sampled frames. These are source captures, not
generated images or production thumbnail assets. Public report links are the
portable evidence; runtime storage is ignored by Git.

The next phase should start from the eight stored reports and the unresolved
items in REPORT.md. Resolve Machado-Hernandez's entered sentence, White's
post-trial filing, Song's current official federal docket and separate state
status, and the remaining criminal cause numbers. Keep Richards/Nicks held
until a sentence is verified. Confirm precise arrest events and original media
before treating publisher excerpts or agency-role inferences as usable assets.
YouTube saturation, scoring and records requests still require a separately
authorized phase. Completion here does not authorize them.
