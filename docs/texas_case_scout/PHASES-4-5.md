# Texas Case Scout V1 — footage, competition and opportunity reviews

The package supports discovery/deduplication, sourced case-status and arrest
reviews, public-media evidence, metadata-only YouTube collection, deterministic
scores, draft request preparation and Markdown/JSON reports. Discovery and
evidence interpretation still require an analyst or a connected coding agent;
the package does not claim to be an unattended researcher.

## Commands

Run from `C:/Users/natha/Projects/boyd-clips`:

```powershell
python -m texas_case_scout scout --queries --days 90
python -m texas_case_scout scout --input reviewed-discovery.json --limit 10
python -m texas_case_scout research --input reviewed-research.json
python -m texas_case_scout footage --input reviewed-availability.json
python -m texas_case_scout youtube CASE_ID --live --out raw-youtube.json
python -m texas_case_scout evaluate --input reviewed-evaluations.json
python -m texas_case_scout report --top 10 --out docs/texas_case_scout/latest
```

The YouTube command performs three searches of seven results each. It saves raw
metadata for identity review and never treats a search hit as an accepted case
or verified footage. `youtube CASE_ID` without `--live` only prints its query
plan. An explicit saved metadata search can add victim names, spelling variants
or a discovered creator title. Dates from flat search remain null; optional
watch-page metadata retrieval supplies exact upload dates. Observed views are
integers or null. No media, cookies, paid API, browser session or Boyd helper is
used. `yt-dlp` must be installed; the current live check used version 2026.08.19.

## Persistence and freshness

Config version 4 enables discovery, research, YouTube metadata search and scoring.
Versions 1–3 retain their earlier capability restrictions. Records requests stay
disabled in every version; there is no send, submit, email or payment command.
Config loading and report generation do not start network calls.

SQLite retains schema version 1 and application ID `0x54534331`. A new optional
`evaluation` JSON record extends existing candidate payloads without modifying
the table schema. Imports accept one to ten existing cases atomically, check
subject identity, timestamps and the exact research/availability fingerprint,
and merge sources. Prior evidence remains readable. Changed research, case
identity fields or availability invalidates the current score and keeps the
historical review visibly stale. Reports do not rank stale evaluations.

The earlier `availability` schema remains a public-web evidence contract.
YouTube findings belong in `evaluation`, avoiding a silent change to old
evidence-level semantics. A reference to a recording is not a located recording.
Generic news coverage is not `NEWS_SITE_SHOWS_FOOTAGE`. A news package may be
classified from an explicit publisher description, with that evidence level
displayed. Exact footage identity requires visual review; metadata yields at
most `LIKELY`. No new media files were retrieved during these phases.

## Saturation rubric

This is a bounded search heuristic, not a measurement of all of YouTube:

| Score | Evidence |
| --- | --- |
| 0 | At least three successful distinct searches; no accepted exact-case videos. |
| 25 | Local news, official coverage or small creator results. |
| 50 | At least one exact-case creator video with 5,000 observed views. |
| 75 | A creator video with 100,000 observed views, or two videos with at least 25,000 views each that appear to contain the same police footage. |
| 100 | Visually matched police footage on at least three distinct channels, each with at least 100,000 observed views. |

Unknown/failed searches do not imply zero competition. Missing views never
become invented numbers. Duplicates collapse by canonical video ID. Related
cases remain recorded separately and cannot inflate exact-case competition.
Even a successful set has at most medium confidence because search coverage is
limited. An incomplete search set earns no low-competition score bonus.

## Opportunity rubric

The exact user weights are retained: recognition 25, police interaction 20,
low saturation 20, acquisition 15, completeness 10 and packaging 10.
Recognition, interaction, acquisition and packaging use source-backed editorial
grades from 0 to 5, scaled linearly to their weights. The common anchors are:
0 unreviewed/unsupported; 1 weak; 2 limited; 3 credible; 4 strong; 5 exceptional.
Each grade includes its reasoning. Acquisition considers recording references,
identified agencies, age, event identifiers and access uncertainty. Recognition
uses demonstrated coverage or audience interest. Packaging rewards a clear,
factual premise, not graphic details.

Low saturation contributes `20 * (100 - saturation) / 100` only after a complete
bounded search. Completeness contributes two points each for sourced incident
date, arrest date/time, location, arresting agency and a verified sentence. A
populated field is not proof of a precise timestamp; gaps stay in the report.
Total scores are editorial priorities, not predicted views or legal clearance.

`ACTIVE_PROSECUTION`, `ACTIVE_APPEAL_FOUND`, unverified sentencing and unknown
status remain held outside the concluded-case ranking. Sentenced cases with
incomplete appeal checks remain conditional and visibly labeled. `NO_ACTIVE_APPEAL_FOUND`
never becomes “NO APPEAL.” Saturation at 75+ produces `SKIP_SATURATION` regardless
of a high weighted score. Acquisition grade 0–1 produces `SKIP_WEAK_FOOTAGE`.

## Request readiness

Current [Texas Code of Criminal Procedure Art. 2B.0112(a)](https://statutes.capitol.texas.gov/Docs/CR/pdf/CR.2B.pdf)
requires a recording date and approximate time, a specific location and a known
subject name for a bodycam request. The old Occupations Code citation was
recodified. Operational readiness additionally needs an identified agency and
records route. Court/incident numbers are useful optional identifiers, not a
substitute for those statutory particulars. Federal records require separate
federal FOIA review; state rules are not applied to the U.S. Marshals or FBI.

`YES` means those six operational fields are known (an approximate, sourced
time is allowed). `PARTIAL` means information is missing or uncertain. `NO`
means even the subject or agency is missing. It does not establish that footage
exists, was retained, is releasable or costs nothing. Each field names its
source and confidence. The target event keeps incident response, later arrest,
interview and booking distinct.

Drafts are explicitly for human review, expose placeholders/uncertainties and
prohibit fees without separate written approval. No draft is sent, submitted
or treated as a legal attestation. Exact source agencies and routes still need
a human check before requesting records.

## Phase 5 verification snapshot

Eight prior candidates evaluated: four conditional sentenced cases and four
status holds. Six received bounded footage and competition review; the two
pending sentencing cases stayed unsearched. Twenty-four YouTube searches and
watch-page checks yielded 44 accepted unique competing videos. False hits,
including a different Christopher Trevino case and unrelated viral bodycam
videos, were excluded. Song's major creator coverage was found by following an
external video reference and then verifying YouTube metadata.

The Phase 5 report includes four ranked cases, four holds, all scores, 44 videos,
event-specific draft fields, source-linked facts and three factual title options
per case. Cases were not added merely to fill ten slots. Original police media
is publicly represented for White (jail interrogation) and Song (incident
bodycam/surveillance); neither finding proves a public original arrest file or
permission to reuse a news package.

Verification: 159 Scout tests passed. Full current repository pytest suite:
449 passed. This includes Boyd startup/import isolation controls. The three
interrupted-build failures were outdated configuration fixtures; version 1–3
restrictions and version 4 permissions now pass together. These tests do not
prove source completeness, footage rights or future unattended production.

The subsequent bounded Phase 6 run is complete: 17 cases, ten ranked entries,
two additional scored cases and five holds. Final proof: 160 Scout tests and
451 tests in the repository tests directory. See `phase6/RUN-NOTES.md` and
`phase6/VERIFICATION.json`. Use `RUN-SCOUT.md` for another agent-assisted run.
