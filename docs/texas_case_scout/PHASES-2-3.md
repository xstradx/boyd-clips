# Texas Case Scout V1: discovery and reviewed research

## Scope and boundaries

Scout remains a sibling package to `boydclips`, with its own config and SQLite
file. No Boyd imports, credentials, database, search helper, model wrapper,
scoring or thumbnail implementation is shared. Existing Boyd files were checked
against the Phase 2 baseline and remain unchanged.

Phase 2 generates multi-source public-web queries and ingests saved text, HTML,
search excerpts or explicitly labeled reviewed summaries. A connected search
provider or analyst executes the queries; this package is not an autonomous
crawler. Extraction is deterministic and conservative, not an LLM researcher.
It currently extracts one defendant per input observation. Split multi-defendant
articles into individually reviewed observations, retaining the same source URL.

Phase 3 accepts reviewed evidence for 1–10 existing candidates per atomic batch.
It does not call the web, search for footage, search YouTube or submit requests.
The current live research was performed by the agent against the eight saved
Phase 2 candidates. No further candidates were discovered in Phase 3.

## Data contracts

- `discovery.py`: four query groups across news/government sources, a configurable
  90-day development window, HTML paragraph/metadata ingestion and candidate
  extraction. Original incident dates can be much older. Publication-date
  proxies, missing names/counties and assisted summaries require review.
- `normalize.py`: Unicode/name/county/case-number normalization and canonical
  URLs retaining meaningful query identifiers. Identity uses named subjects
  plus case/jurisdiction, shared source, or corroborating event information.
  Name alone and unnamed observations never auto-merge. Conflicting identifiers
  veto merging; co-defendants remain separate. Ambiguous matches remain separate
  with review notes. Sources merge without losing canonical candidate IDs.
- `models.py`: additive optional candidate fields and an optional `research`
  report. Old JSON records remain readable. Legacy coarse `case_status` is a
  discovery field; `research.status` is the authoritative Phase 3 classification.
- `research.py`: six requested statuses; sourced facts, referenced chronological
  story entries, all 19 arrest fields, all 11 media types, search logs and missing
  information. Empty arrest-field references mean unknown. Narrative chronology
  and source support require analyst review; schema checks cannot establish truth.
- `store.py`: transactionally matches/merges discovery and imports research.
  Research cannot create candidates, cross defendant identity, overwrite a newer
  check, or exceed ten cases per batch. A bad batch rolls back entirely.
  Replaying discovery preserves reviewed status and research. `first_seen` and
  IDs remain stable; `last_checked` advances. Subsequent discovery does not
  automatically revise a reviewed legal conclusion.

SQLite remains schema 1/application ID `0x54534331`; additive research is stored
in the existing JSON payload. No DDL migration or Boyd database change occurs.
Research payloads have their own schema version 1. Legacy arrest summary columns
may remain null: use `research.arrest_fields` and referenced facts for sourced
details, including approximate or conflicting dates.

Config v1 remains offline; v2 permits discovery; v3 permits discovery and reviewed
research imports. YouTube, scoring and records-request flags remain false.
The packaged v3 config limits discovery to ten observations and 90 days.

`NO_ACTIVE_APPEAL_FOUND` is a limited search outcome, never a claim that no appeal
exists. `FINISHED_STRONG_CANDIDATE` requires sentence evidence plus a documented
official docket check; web-index misses cannot qualify. An active appeal stays
visible in the case status. A pending sentence is `ACTIVE_PROSECUTION`.
Mandatory punishment mentioned in a conviction release does not establish that
a sentencing judgment was entered. All current cases retain unresolved checks;
none was labeled `FINISHED_STRONG_CANDIDATE`.

Media ratings estimate likely recording, not current existence, custody,
retention, legal access or publication. HIGH/MEDIUM/LOW ratings require evidence
references and an inference reason. All online-footage and YouTube fields remain
unchecked; scores remain null. Incident bodycam mentioned incidentally by a
prosecutor is evidence of a recording, not a finding that footage is online.

## Commands (run from the repository root)

```powershell
python -m texas_case_scout scout --queries --as-of 2026-09-10
python -m texas_case_scout scout --input state/texas_case_scout/batches/2026-09-10-discovery.json --as-of 2026-09-10 --limit 10
python -m texas_case_scout show CASE_ID
python -m texas_case_scout research --input state/texas_case_scout/batches/2026-09-10-research.json
```

Global `--db`/`--config` options precede the command. `scout` without flags still
opens the local scaffold and performs no discovery. `refresh CASE_ID` still
returns exit 3: automatic refresh is not implemented. `research --input` updates
saved reports explicitly. The console executable may not be on PATH; module
invocation works with the existing editable install.

## Saved run and source limitations

The live batch contains ten source observations representing eight defendants;
two syndicated Steveson stories merged with the OAG original. These are not three
independent confirmations. The input is labeled `reviewed_summary`, so this is
an assisted discovery/replay test, not an automatic article-extraction benchmark.
Fixtures separately exercise raw text and HTML extraction.

Persistence: `state/texas_case_scout/v1/cases.sqlite3` (ignored runtime data).
Replay input, Phase 2 snapshot, research input and final candidate snapshot are
under `state/texas_case_scout/batches/`. [REPORT.md](phase3/REPORT.md) retains
sources, all facts, timelines, media ratings, unknown fields and appeal logs.

- NBC DFW returned 403; its dated publisher search excerpt supports White's
  disposition provisionally. KXAN blocked crawling; broad discovery returned
  out-of-window developments despite date filters, which were excluded.
- Texas appellate portal returned 403. Named official-domain index searches
  are incomplete and were not represented as clerk or TDCJ checks.
- Song's matched Fifth Circuit docket is a Justia mirror current through
  August 22, 2026. Official PACER access required authentication. Later docket
  changes and any separate state prosecution remain unresolved.
- HPD dates Arceneaux's arrest September 14, 2023; KPRC says January 2025.
  The contemporaneous police release takes precedence; both claims are retained.
- DPS has an apparent 2005/2025 typo in Song's incident narrative; independent
  DOJ chronology and other DPS text support 2025.
- Steveson's historical clerk listing and OAG release use different district
  designations. His June 5, 2024 custody began on firearm/parole matters; the
  capital-murder charge followed in February 2025. White's federal firearm
  custody and other defendants' arrests likewise remain distinct.

## Verification and exact Phase 4 handoff

Phase 2: 274 tests passed. Final Phase 3: **298 passed in 9.02s**, zero failures
(88 Scout, 210 existing). Fresh-process guards exercise Boyd startup separately
and reject Scout/Boyd cross-imports and external operations. Removing the fact
provenance guard caused the expected failing regression; restoring it passed.
SQLite integrity is `ok`; eight original IDs/first-seen timestamps survived
research import/reopen. All eight reports validate, containing 48 sourced facts
and 88 media predictions. A temporary test-fixture construction error was fixed
before the final passing run.

Phase 4 starts with the saved eight reports, not a discovery run. Resolve
judgment/case-number and appeal flags first: Song's latest docket; White's
post-trial lead; Machado-Hernandez's sentencing judgment; remaining clerk
checks. Richards and Nicks await sentencing and should be held aside. Confirm
arrest-date/custody gaps before associating agency records with a case.

Then use evidence-backed media types and agencies to assess public footage
availability and custodians within the next authorized phase. Keep recording
likelihood, verified existence, public URL, retention and release eligibility
separate. YouTube saturation, scoring and records requests are not implemented
or authorized by completion of this phase.
