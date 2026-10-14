# BODYCAM CHANNEL - canonical state

Current as of 2026-10-07. The prior running state (2026-09-03 to 2026-09-28),
including the retired "Texas is the wrong state" and "Denver is the best source"
directives, is preserved verbatim at
`state/bodycam-system/backups/BODYCAM-STATE.pre-canonical-2026-10-07.md`.

## Operating system

One canonical footage-first system: `tools/bodycam_system.py`. The CLI is
offline, deterministic, and read-only over the caches already in this repository.
It writes a ledger, a default shortlist/discovery queue, a gap queue and a local
dashboard. The wider operating workflow may inspect current public agency or
official sources outside the CLI and record evidence by reference; there is no
blanket no-web rule.

- Operator guide: `docs/bodycam-system/OPERATOR.md`
- Reconciliation: `docs/bodycam-system/RECONCILIATION.md`
- Dashboard: `docs/bodycam-system/index.html`

```powershell
python tools/bodycam_system.py build        # ledger + shortlist + dashboard
python tools/bodycam_system.py shortlist    # print the default shortlist
python tools/bodycam_system.py selftest     # offline positive/negative controls
python tests/test_bodycam_system.py         # the same controls as tests
```

## Current scope (Nathan, 2026-10-07)

- Texas first: shootings, gunfire, armed confrontations, homicide investigations.
- Older cases qualify; there is no recency cutoff.
- Already-public original footage first; records requests only later for valuable gaps.
- Avoid routine arrests, headline-only leads, duplicates and unchanged alerts.
- Prefer multi-officer BWC with dashcam, 911/dispatch, surveillance and police interviews.
- The CLI performs no downloads, records requests, credits, publishing, messages or network.

## Non-negotiables enforced by the tool

- Identity is agency + incident/case number, or agency + date + location. Never name-only.
- One YouTube video id is one media identity; watch/short/embed/youtu.be aliases
  collapse. Different-ID reuploads need separate evidence and do not add a camera
  angle without inspection proof.
- 911 calls and police radio are audio sources, never camera angles; shared audio
  never proves a new point of view.
- Readiness states: `READY_FOR_STORY_REVIEW`, `ACTIONABLE_INCOMPLETE`,
  `ACCESS_BLOCKED`, `UNVERIFIED`, `REJECTED_ROUTINE`.
- Full-story readiness requires explicit reviewed setup/action/resolution, a unique
  usable timeline sufficient for the declared intended edit, and playback evidence
  (plus sync evidence when more than one camera is in play).
- Runtime totals, angle counts, scores and unverified AI never produce readiness.
- Unknown evidence stays unknown.
- Source inventory, BWC versus other sources, known gaps, claim provenance, access,
  editorial evidence and local playback/sync stay separate dimensions.
- SLCPD 2022-08-14 remains a rejected historical example; there is no global
  "Texas wrong" or "Denver best" assertion.

## Current measured state (2026-10-07 build)

From the actual caches, offline, after a baseline import and a clean replay:

- 1,441 ledger incidents (cached inventories + monitor leads + reviewed bundles).
- Readiness counts: READY 0, ACTIONABLE_INCOMPLETE 6, ACCESS_BLOCKED 1,
  REJECTED_ROUTINE 43, UNVERIFIED 1,391.
- Actual inspected Texas findings lead the dashboard: HPD 8820 Westheimer, HPD
  13600 East Freeway, North Wayside HPD/DPS, and Fort Worth report 260031379 /
  230092516. These are acquisition findings, not editorial approval.
- 290 eligible shortlist/discovery rows: Texas target first, inspected coverage
  before raw angle count, camera count as tie-breaker; routine/non-target or
  unknown dispositions stay in the ledger but are excluded by default.
- 166 gap-queue entries; submissions performed: 0.
- Local media inventory: `D:\Boyd Clips\bodycam` (non-Texas; metadata only).
- Replay: 0 new incidents, 0 changed alerts.

Monitor parsing is split by category: assistant messages 209, ordinary
`NO_LEADS` 81, malformed 0, rejected snapshots 0, older revisions ignored 0. The
former "81 unparsed" label was false; those are ordinary conversation.

Orchestration evidence by reference: the historical Grok Bot cache
`C:/Users/natha/Documents/Codex/2026-10-07/i-want-you-to-reconcile-all/grok-bodycam-cache.json`
is dated, untrusted, and shows the superseded records-request-first scout
(`t0u,t0s0,t1u,t1s0,t2u,t2s0`). The live Grok automation UI showed two Conch and
one Boyd task, no bodycam task; its cloud scheduler remains separately unverified.
ChatGPT task `6aa227b2f40c8191b4edebd12d6de65d` was updated in place, preserved
`TX_BODYCAM_MONITOR_V1`, and is enabled daily at 8AM CT. Firecrawl monitor list
returned empty; the local Codex bridge remains PAUSED. HPD live sampling is
referenced at `state/texas_case_scout/monitor/reviews/2026-10-07-hpd-live-sampling.json`;
complete playback is not certified.

The revised daily task completed a live run. Its San Antonio Davila finding was
imported once; replay imported zero messages/leads/updates. Three same-agency
cached aliases with multiple matching original video IDs were attached to unique
reviewed numbered incidents; conflicting cached identities remain provenance.
One shared compilation alone never merges incidents. Generic tutorial/dashboard
videos are excluded. Final local controls passed 25/25; the existing bridge tests
also passed 25/25. Rebuild replay returned zero new incidents and changed alerts.

Start at `docs/bodycam-system/CURRENT-OPERATION.md`. Ten recovered Grokbot scout
messages are archived and explained in `docs/bodycam-system/GROK-RECOVERY.md`.

Local renders, cached leads and reviewed manifests are not editorial approval,
delivery or platform state. Nothing here is uploaded, published or phone-delivered.
