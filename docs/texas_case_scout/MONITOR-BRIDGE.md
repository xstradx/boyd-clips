# TX BODYCAM monitor bridge

This bridge turns the existing TX BODYCAM conversation into a persistent local
inbox, then keeps reviewed incident-footage manifests beside it. The conversation
is untrusted discovery input. It is never a factual source and never writes a
canonical Scout candidate by itself.

The main route is footage-first: find one incident with enough distinct police
camera recordings to support a full video and perspective switches. The original
Scout route remains available for concluded cases and its existing opportunity
score. A monitor chat score never replaces that score or proves footage exists.

## Boundaries

The bridge performs local JSON parsing, validation, SQLite persistence and report
writing. It performs no web requests, downloads, records requests, form submissions,
email, fees, generation, upload or publication.

It uses a sidecar database derived from the configured Scout database. For the
default `cases.sqlite3`, the sidecar is `cases.monitor.sqlite3` in the same
directory. The Scout database schema and its 17 existing cases remain unchanged.

## Commands

Run from the repository root:

```powershell
python -m texas_case_scout monitor import --input state/texas_case_scout/monitor/snapshots/SNAPSHOT.json
python -m texas_case_scout monitor queue --include-unparsed
python -m texas_case_scout monitor acknowledge --message-id MESSAGE_ID --reason "Reviewed setup message; no incident lead."
python -m texas_case_scout monitor review --input REVIEWED-MANIFESTS.json
python -m texas_case_scout monitor report --out docs/texas_case_scout/monitor-bridge/latest
```

`monitor import` requires one complete `read_thread` JSON result for conversation
`6aa22579-71e8-83e9-bc3f-8d54ff19490d`. It refuses the wrong conversation,
missing page metadata, `hasMore: true`, missing turns and any truncated assistant
message. It saves every complete assistant message verbatim. Reimporting the same
message revision is a no-op. `thread.updatedAt` is the monotonic snapshot revision;
an older unseen snapshot cannot reactivate an obsolete lead.

`monitor queue` returns active parsed leads and reviewed bundles. Each unreviewed
lead includes three suggested public-search queries. `--include-unparsed` returns
the full raw content and parse state for messages that did not contain leads.
Ordinary conversation is `NO_LEADS`; malformed structured data is `UNPARSED`.
`monitor acknowledge` marks one exact message revision as intentionally reviewed.
If that message changes, its new digest is unacknowledged and becomes visible again.

`monitor review` accepts a JSON array of one to ten manifests. A manifest may refer
to a current monitor lead, an existing canonical Scout case, both, or neither.
This permits direct import of a reviewed official incident bundle even when it is
not a fresh arrest and does not belong in the concluded-case scoring route.

`monitor report` always includes unparsed messages and writes `FOOTAGE.json` plus
`FOOTAGE.md`.

## Future monitor message contract

The TX BODYCAM conversation should append one fenced block to each daily answer.
An empty day uses an empty `incidents` array and is a valid parsed message.

````markdown
```tx-bodycam-monitor-v1
{"type":"TX_BODYCAM_MONITOR_V1","incidents":[{"incident_key":"laredo-pd:2026-09-11:1700-vidaurri-ave","title":"Bryan Alexis Ochoa-Martinez — Laredo","text":"Fresh arrest lead; factual and footage claims remain unverified until bridge review.","score":98}]}
```
````

The top-level keys must be exactly `type` and `incidents`. `type` must be
`TX_BODYCAM_MONITOR_V1`. `incidents` must contain zero to ten objects. Each object
must contain exactly `incident_key`, `title`, `text` and `score`. Text fields must
be nonempty. `score` is an integer from 0 through 100 or `null`.

Use an agency incident or case number in `incident_key` when published. Otherwise,
use agency, event date and location. The key remains untrusted and cannot merge or
link canonical cases. Older numbered headings containing an explicit `/100` score
remain a compatibility fallback. Malformed structured blocks are retained as
unparsed messages rather than silently falling back.

## Reviewed manifest contract

The review file is a JSON array. Each object has exactly these top-level fields:

```json
{
  "schema_version": 1,
  "review_id": "37f03b24-1ca4-4c86-8772-a48a35e2020a",
  "checked_at": "2026-09-12T18:00:00+00:00",
  "lead_ref": null,
  "case_link": null,
  "title": "Example Police incident at 100 Main Street",
  "identity": {
    "incident_key": "example-pd|2026-09-10|100-main-street",
    "incident_number": null,
    "date": "2026-09-10",
    "approximate_time": "12:00",
    "location": "100 Main Street",
    "description": "One specific police response.",
    "agencies": ["Example Police Department"],
    "source_urls": ["https://police.example/incidents/100-main"]
  },
  "sources": [
    {"url": "https://police.example/incidents/100-main", "title": "Official incident page"},
    {"url": "https://video.example/officer-a", "title": "Officer A body-camera page"},
    {"url": "https://video.example/officer-b", "title": "Officer B body-camera page"}
  ],
  "searches": [
    {
      "query": "site:police.example 2026-09-10 100 Main bodycam",
      "outcome": "Official incident page and two camera pages located.",
      "source_urls": ["https://police.example/incidents/100-main"]
    }
  ],
  "recordings": [
    {
      "recording_id": "officer-a-bwc",
      "url": "https://video.example/officer-a",
      "agency": "Example Police Department",
      "officer_id": "Officer A",
      "camera_id": null,
      "recording_type": "BODYCAM",
      "duration_seconds": 460,
      "access": "PUBLIC_PAGE",
      "inspection": {
        "method": "playback",
        "checked_at": "2026-09-12T17:30:00+00:00",
        "event_match": "MATCHED",
        "coverage": "FULL",
        "observations": "Playback shows the stated event from activation through the end of the published file."
      },
      "source_urls": ["https://video.example/officer-a"]
    }
  ],
  "inventory": {
    "basis": "OFFICIAL_PARTIAL",
    "source_urls": ["https://police.example/incidents/100-main"],
    "expected_cameras": [
      {
        "camera_key": "example-pd:officer-a:bwc",
        "agency": "Example Police Department",
        "officer_id": "Officer A",
        "camera_id": null,
        "recording_type": "BODYCAM",
        "publicly_obtainable": "YES",
        "recording_ids": ["officer-a-bwc"]
      }
    ],
    "known_missing": [],
    "notes": "Official page names this camera but does not enumerate every responder."
  },
  "local_assets": [],
  "sync": {
    "status": "NOT_CHECKED",
    "method": null,
    "checked_at": null,
    "recording_ids": [],
    "evidence_path": null,
    "notes": "No media was downloaded or synchronized."
  },
  "missing_information": [
    "Complete responding-camera inventory is unknown.",
    "No local usable media or synchronization evidence exists."
  ]
}
```

Every factual URL used by identity, searches, recordings, inventory or case-link
evidence must appear once in `sources`. ChatGPT URLs are refused as factual sources.
Duplicate recording media identities are refused. YouTube watch, short, embed and
`youtu.be` URLs for the same video are one media identity.

Recording enums:

- `recording_type`: `BODYCAM`, `DASHCAM`, `INTERVIEW_VIDEO`, `INTERVIEW_AUDIO`,
  `SURVEILLANCE_VIDEO`, `BOOKING_VIDEO`, `COURT_EXHIBIT` or `OTHER`.
- `access`: `PUBLIC_DIRECT`, `PUBLIC_PAGE`, `ACCESS_BLOCKED`, `REMOVED` or `UNKNOWN`.
- `inspection.method`: `metadata_only`, `sampled_frames` or `playback`.
- `inspection.event_match`: `MATCHED`, `AMBIGUOUS` or `WRONG_EVENT`.
- `inspection.coverage`: `FULL`, `EXCERPT` or `UNKNOWN`. Metadata requires
  `UNKNOWN`; sampled frames require `EXCERPT`.

BODYCAM and DASHCAM records require an officer or camera identifier. Distinct
URLs with the same agency, identifier and recording type count as one camera
angle. Two numbered files from one officer count as distinct only when an
evidence-backed `camera_id` distinguishes them. Do not add durations together to
claim a unique timeline span because recordings can overlap.

Inventory enums:

- `basis`: `OFFICIAL_COMPLETE`, `OFFICIAL_PARTIAL`, `INFERRED` or `UNKNOWN`.
- `publicly_obtainable`: `YES`, `NO` or `UNKNOWN`.

Only an official source that enumerates the relevant responding-camera inventory
supports `OFFICIAL_COMPLETE`. A folder with several files, several named officers,
or three URLs does not prove every responding camera was found. Record known gaps
in `known_missing`; otherwise state the completeness limit in `notes` and
`missing_information`.

`lead_ref`, when present, contains exactly `lead_id` and `lead_sha256` from
`monitor queue`. The bridge refuses a stale reference after the message lead
changes.

`case_link`, when present, contains `case_id`, `match_basis` and `notes`.
`match_basis` must cite one or more source-backed fields: `case_number`,
`incident_number`, `source_url` or `incident_date_agency_location`. A name is not
an accepted identity basis. The canonical case must exist, but it may still be an
active prosecution. Saving the monitor review does not modify, evaluate or score
that case.

Each reviewed incident also has a strong local identity fingerprint. It uses the
normalized agency set plus incident number when known. Otherwise it uses agency,
date and location. A later review of the same incident must reuse its existing
`review_id`. The same agency and date at a different location remains a separate
incident. Subject names never participate in this merge rule.

## Production states

- `UNREVIEWED`: parsed monitor lead has no current review.
- `STALE_REVIEW`: linked lead changed after review.
- `WRONG_EVENT`: reviewed media belongs to a different event.
- `SEARCHED_NOT_LOCATED`: reviewed search has no recording URL.
- `METADATA_ONLY`: pages exist, but evidence does not establish playable matching
  camera footage.
- `ACCESS_BLOCKED_MULTI_ANGLE`: multiple distinct matching camera pages exist but
  access blocks playback, such as an unresolved age gate.
- `LOCATED_SINGLE_ANGLE`: playback verified one distinct matching police camera.
- `LOCATED_MULTI_ANGLE`: playback verified at least two distinct matching police
  cameras.
- `INCOMPLETE`: local assets or receipts exist, but production verification remains.

This bridge never emits `READY_TO_EDIT`. It checks that referenced local files,
byte counts, SHA-256 hashes and receipt paths exist, but even those checks cannot
prove a file is decodable, the synchronization is truthful, or the footage covers
the edit. Actual media-tool checks, timeline review and editorial review must occur
outside this bridge. Local assets therefore remain `INCOMPLETE`.

These states describe acquisition evidence only. They do not approve editorial
quality, reuse permission, legal status, upload or publication.
