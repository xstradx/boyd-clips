# Bodycam system - operator guide

One canonical, footage-first operating system. Offline and deterministic: it
reads local caches and writes a ledger, shortlist, gap queue and dashboard. This CLI
never touches the network, downloads media, files records requests, spends credits,
publishes, or sends messages. The wider operating workflow may inspect current public
agency pages and caches outside the CLI and record the resulting evidence by reference.

## Commands

```powershell
python tools/bodycam_system.py build      # ledger + shortlist + dashboard
python tools/bodycam_system.py shortlist  # print the default shortlist
python tools/bodycam_system.py selftest   # offline positive/negative controls
python tests/test_bodycam_system.py       # the same controls as tests
```

## Readiness states (acquisition-only, never editorial approval)

- `READY_FOR_STORY_REVIEW`: reviewed setup + action + resolution, a unique usable
  timeline covering a positive declared edit, existing nonempty playback receipt with
  relevant recording IDs, and sync receipt evidence when more than one camera is in play.
- `ACTIONABLE_INCOMPLETE`: at least one actually inspected, event-matched recording with
  useful coverage and a positive explicit duration exists; story evidence is incomplete.
- `ACCESS_BLOCKED`: at least one known camera is access-blocked, even when other public
  angles exist.
- `UNVERIFIED`: cached pages, monitor claims, or headline leads only; unknown stays unknown.
- `REJECTED_ROUTINE`: excluded from the default shortlist (routine, or an existing
  editorial rejection kept as a historical example).

A passing render, a camera count, a runtime total or an AI score never produce
`READY_FOR_STORY_REVIEW`.

## URL identity boundary

Watch/short/embed/youtu.be aliases of the same YouTube ID collapse to one media identity.
Different-ID re-uploads remain separate media identities and require separate inspection
evidence; a re-upload does not add a camera angle merely because it has a new URL.

## Source adapters and how to refresh them

### agency_channels (cached_inventory)

- Reads: `data/bwc`
- Produces: per-agency channel video listings keyed by config/agencies.json
- Refresh: `python tools/incidents.py --harvest --report --json data/bwc/incidents.json`
- Network: refresh only; this tool reads the cache
- Note: Agency-uploaded per-officer files. Grouping is reuse of incidents.group(), not a new crawler.

### footage_finder_cases (cached_inventory)

- Reads: `data/finder/cases.json`
- Produces: typed recordings per incident (bodycam/dashcam/interrogation/911/surveillance/jail)
- Refresh: `python tools/footage_finder.py --run`
- Network: refresh only
- Note: Search-found uploads are unverified leads. Types are title-derived, not inspection.

### incident_demand (cached_claim)

- Reads: `data/finder/demand.json`
- Produces: most-viewed third-party title per agency incident (what happened + proven interest)
- Refresh: `python tools/incident_demand.py --run --min-angles 3`
- Network: refresh only
- Note: Third-party titles are claims about content, not evidence of footage.

### incidents_summary (cached_summary)

- Reads: `data/bwc/incidents.json`
- Produces: dated multi-angle summary snapshot
- Refresh: `python tools/incidents.py --report --json data/bwc/incidents.json`
- Network: refresh only
- Note: Dated snapshot; the ledger recomputes from agency caches and records any drift as a contradiction.

### monitor_snapshots (monitor_inbox)

- Reads: `state/texas_case_scout/monitor/snapshots`
- Produces: TX BODYCAM conversation leads (untrusted)
- Refresh: `python -m texas_case_scout monitor import --input state/texas_case_scout/monitor/snapshots/<snapshot>.json`
- Network: refresh only (read_thread capture is external)
- Note: Assistant/agent messages only. Ordinary conversation is classified NO_LEADS; malformed payloads are UNPARSED; latest thread.updatedAt/message revision wins by incident key. Chat claims and report URLs are untrusted metadata candidates, never factual source verification.

### monitor_reviews (reviewed_manifest)

- Reads: `state/texas_case_scout/monitor/reviews`
- Produces: reviewed acquisition manifests with recordings, inventory, access and sync evidence
- Refresh: `python -m texas_case_scout monitor review --input <reviewed-manifests.json>`
- Network: refresh only
- Note: The only source that can carry inspected matching-media evidence into the ledger. Cached pages and monitor claims remain UNVERIFIED.

### monitor_board (cached_board)

- Reads: `docs/texas_case_scout/monitor-bridge/latest/FOOTAGE.json`
- Produces: monitor queue production states and unreviewed leads
- Refresh: `python -m texas_case_scout monitor report --out docs/texas_case_scout/monitor-bridge/latest`
- Network: refresh only
- Note: Cross-checks the acquisition status this ledger records separately.

### local_media (local_inventory)

- Reads: `D:/Boyd Clips/bodycam`
- Produces: local file metadata and existing probe/sync/cut receipts
- Refresh: `python tools/bodycam_system.py build`
- Network: none
- Note: Metadata only. File existence is not playback evidence; readiness receipts must exist, be nonempty and name relevant recording IDs.

### grok_x_search (manual_future_source)

- Reads: `C:/Users/natha/Projects/grok-bot`
- Produces: live X search leads (not used by this build)
- Refresh: `powershell -File C:/Users/natha/Projects/grok-bot/ask-grok.ps1 -PromptFile <prompt.md> -OutFile <out.md>`
- Network: manual, outside this tool
- Note: Grok's live X search is a possible future discovery adapter. It is not bodycam-configured today and is never run by this build.

## Identity and duplicate rules

Identity is agency + incident/case number, or agency + date + location. A subject
name never participates. Watch/short/embed/youtu.be aliases of one video are one media
identity. Different-ID reuploads need separate evidence. 911 calls and police radio are
audio sources, never camera angles; shared audio never proves a new point of view.

## Story-review overlay

Drop reviewed story reviews in `state/bodycam-system/story_reviews/*.json`. This file
is the only path to `READY_FOR_STORY_REVIEW` and is never written by the tool:

```json
{
 "schema_version": 1,
 "review_id": "00000000-0000-0000-0000-000000000000",
 "checked_at": "2026-01-01T00:00:00+00:00",
 "identity": {
  "agencies": [
   "Austin Police Department"
  ],
  "incident_number": null,
  "date": "2024-04-27",
  "location": "7905 San Felipe Boulevard"
 },
 "declared_edit_seconds": 600,
 "unique_timeline_seconds": 900,
 "timeline_basis": "UNION_OF_SYNCED_CAMERAS",
 "timeline": {
  "cameras": [
   "officer-a-bwc",
   "officer-b-bwc"
  ]
 },
 "timeline_evidence": "state/bodycam-system/evidence/<file>.json",
 "story": {
  "setup": true,
  "action": true,
  "resolution": true,
  "notes": "reviewed",
  "source_urls": [
   "https://..."
  ]
 },
 "playback": {
  "status": "VERIFIED",
  "method": "ffprobe+playback",
  "evidence_path": "...",
  "source_urls": [
   "https://..."
  ]
 },
 "sync": {
  "status": "VERIFIED",
  "method": "bwc_sync",
  "evidence_path": "..."
 }
}
```

## Gap queue

`state/bodycam-system/gap_queue.json` lists exact gaps for later public search or a
records request. Submissions are never performed here (`submissions_performed: 0`).

## This build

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

Baseline: False. New incidents this run: 0. Changed alerts: 0.

Total ledger incidents: 1441.

## Current orchestration evidence (by reference)

- Historical desktop Grok Bot cache:
  `C:/Users/natha/Documents/Codex/2026-10-07/i-want-you-to-reconcile-all/grok-bodycam-cache.json`.
  It is dated historical and untrusted. Bodycam entries `t0u,t0s0,t1u,t1s0,t2u,t2s0`
  show the old records-request-first scout; the current request is public-first and supersedes it.
- `grok.com/automations` live UI showed two Conch tasks and one Boyd task, with no bodycam
  task. The Grok Bot cloud scheduler is separate; its live state is unverified.
- Active ChatGPT task `6aa227b2f40c8191b4edebd12d6de65d` was updated IN PLACE this turn,
  preserved the `TX_BODYCAM_MONITOR_V1` contract, and is enabled daily at 8AM CT. Prompt
  backup/revised files live in the orchestration folder.
- Firecrawl monitor list returned empty. The local Codex bridge remains PAUSED.
- Orchestrator HPD live sampling is referenced at
  `state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json`; complete
  playback is not certified by this CLI.
