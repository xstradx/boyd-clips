# Bodycam system - reconciliation

Source-linked reconciliation of this repository. Chat claims are untrusted input;
every entry below points at a local file or a stated external verifier. Provenance was
recorded at read time; re-verify live before acting.

## Verified setup facts

- Agency caches group to 87 multi-angle incidents offline (recomputed, not read from a summary).  _(source: config/agencies.json + data/bwc/*.json)_
- Monitor inbox carries 34 distinct lead key(s) across 11 snapshot(s); all are untrusted claims.  _(source: state/texas_case_scout/monitor/snapshots)_
- Monitor parsing categories: assistant messages 209, NO_LEADS 81, malformed 0, rejected snapshots 0, older revisions ignored 0.  _(source: state/texas_case_scout/monitor/snapshots)_
- Reviewed acquisition manifests: 6 manifest(s) covering 5 unique incident(s).  _(source: state/texas_case_scout/monitor/reviews)_
- Local bodycam inventory read as metadata only: 2 folder(s), 176 file(s).  _(source: D:\Boyd Clips\bodycam)_

## Concrete contradictions discovered from files

- **Cached multi-angle snapshot is stale**
  - Claim: `data/bwc/incidents.json` is the current multi-angle inventory.
  - Observed: The committed snapshot holds 47 incidents; recomputing the agency caches yields 87.
  - Evidence: data/bwc/incidents.json (47 items) vs config/agencies.json + data/bwc/*.json via incidents.group()
- **State doc contradicts the Texas-first request**
  - Claim: The prior BODYCAM-STATE.md DECIDED said Texas is the wrong state and Denver is the best source.
  - Observed: The current request sets Texas first for shootings, gunfire, armed confrontations and homicide investigations.
  - Evidence: state\bodycam-system\backups\BODYCAM-STATE.pre-canonical-2026-10-07.md (retired history); BODYCAM-STATE.md canonical entry; config/bodycam_system.json scope.priority_state=TX
- **State doc treats the SLCPD death cut as an open publish decision**
  - Claim: The prior BODYCAM-STATE.md listed the SLCPD 2022-08-14 cut as open to publish.
  - Observed: It is now retained as a rejected historical example only.
  - Evidence: state\bodycam-system\backups\BODYCAM-STATE.pre-canonical-2026-10-07.md; config/bodycam_system.json known_rejections
- **Local media inventory is non-Texas**
  - Claim: The footage-first system has Texas material locally.
  - Observed: Local inventory under D:\Boyd Clips\bodycam holds 2 folder(s), 176 file(s); none is a Texas incident, and one is the rejected SLCPD cut.
  - Evidence: D:\Boyd Clips\bodycam (metadata only)

## Retired assumptions

- Retired: "Texas is the wrong state" / "Denver is the best source". These were
  DECIDED directives in `BODYCAM-STATE.md`, contradicted by the current request
  (Texas first). Prior text is preserved under `state/bodycam-system/backups/`.
- Retired: angle count as selection quality. The rejected SLCPD 2022-08-14 cut was
  chosen for nine angles and was dull; it stays a rejected historical example.
- Retired: the acquisition bridge as editorial readiness. Its states are
  acquisition-only and never `READY_TO_EDIT`.

## Untrusted input boundary

- Current read_thread snapshot: `TX BODYCAM`
  - File: `state/texas_case_scout/monitor/snapshots/2026-10-07-reconciliation.json`
  - Thread id `6aa22579-71e8-83e9-bc3f-8d54ff19490d` matches the claimed source thread `6aa22579-71e8-83e9-bc3f-8d54ff19490d`
  - schemaVersion 1; page hasMore=False; 1 turn(s); 10 message(s)
  - Trust: UNTRUSTED chat claims. Imported as claims, never as verified footage.

## Orchestration evidence by reference

- Historical desktop cache: `C:/Users/natha/Documents/Codex/2026-10-07/i-want-you-to-reconcile-all/grok-bodycam-cache.json`.
  It is dated historical and untrusted. Bodycam entries `t0u,t0s0,t1u,t1s0,t2u,t2s0`
  show the old records-request-first scout; the current public-first request supersedes it.
- `grok.com/automations` live UI showed two Conch tasks and one Boyd task, with no bodycam
  task. The Grok Bot cloud scheduler is separate; live state remains unverified.
- Active ChatGPT task `6aa227b2f40c8191b4edebd12d6de65d` was updated IN PLACE this turn,
  preserved the `TX_BODYCAM_MONITOR_V1` contract, and is enabled daily at 8AM CT. Prompt
  backup/revised files are in the orchestration folder.
- Firecrawl monitor list returned empty. The local Codex bridge remains PAUSED.
- HPD live sampling review: `state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json`.
  This CLI records it as evidence by reference and does not certify complete playback.

## Unresolved external task verification boundary

This tool cannot verify and does not claim: live platform state, the age-gate status of
YouTube uploads, availability of records, actual decodability or synchronization of
local media, editorial quality, or whether any configured monitor/heartbeat task has run
since it was set up. The media inventory was read as metadata only.

## Source inventory read for this build

```json
{
 "agency_channels": {
  "incidents": 87,
  "unparsed_titles": 14353
 },
 "demand": {
  "entries": 94,
  "present": true
 },
 "finder_cases": {
  "cases": 5435,
  "keyless_cases": 4030,
  "keyless_output": "state/bodycam-system/unidentified_leads.json",
  "present": true,
  "texas_cases": 145
 },
 "local_media": {
  "bytes": 5173952268,
  "files": 176,
  "folders": 2,
  "present": true,
  "root": "D:\\Boyd Clips\\bodycam"
 },
 "monitor": {
  "accepted_snapshots": 11,
  "assistant_messages": 209,
  "errors": 0,
  "ignored_older": 0,
  "leads": 34,
  "malformed": 0,
  "no_leads": 81,
  "rejected_snapshots": 0,
  "snapshots": 11
 },
 "monitor_board": {
  "bundles": 8,
  "present": true
 },
 "reviews": {
  "manifests": 6,
  "unique_incidents": 5
 },
 "snapshot": {
  "claimed_source_thread": "6aa22579-71e8-83e9-bc3f-8d54ff19490d",
  "file": "state/texas_case_scout/monitor/snapshots/2026-10-07-reconciliation.json",
  "has_more": false,
  "message_count": 10,
  "present": true,
  "schema_version": 1,
  "thread_id": "6aa22579-71e8-83e9-bc3f-8d54ff19490d",
  "thread_title": "TX BODYCAM",
  "trust": "UNTRUSTED",
  "turn_count": 1
 }
}
```
