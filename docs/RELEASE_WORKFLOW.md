# Release workflow: approved pairs, durable uploads, and Studio verification

This workflow releases selected existing artifacts. It does not rebuild media, generate thumbnails or narration, install a scheduler, create credentials, or turn a technical pass into content approval. The queue, dispatcher, publisher and Studio adapter have offline tests; the complete live platform path has not yet been verified. A pending Studio intent is unfinished work.

Short scheduling is disabled in the dispatcher and Studio adapter until pre-release dependency monitoring and its safe response are deployed. Content approval, packet flags and already prepared schedule intents cannot override this hold. The check command reports the Short as blocked even when its content preflight passes. Private upload, Related-video linking, public verification, and long-form timing retain their existing checks.

This closes new scheduling while a demonstrated dependency-monitoring gap remains: an already scheduled Short is not rechecked before its slot if the full video later becomes private or approval is withdrawn. A recurring pre-release audit and a verified response for affected private schedules must be implemented and rehearsed before calling the system autonomous. Existing remote schedules are not canceled by this code. Preserve public releases and Nathan's expressly excluded held story.

Run commands from `C:\Users\natha\Projects\boyd-clips`. Use the project's working Python interpreter, for example:

```powershell
$BoydPython = 'C:\Users\natha\AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $BoydPython -B -m boydclips.cli release --help
```

If `release` is absent, the dispatcher integration is not installed in that checkout. Do not substitute an older posting command. Examples below describe the installed `boydclips.release_dispatch` command surface. Angle-bracket values are placeholders, never approval evidence.

## Read first; apply explicitly

| Command | Without `--apply` | With `--apply` |
|---|---|---|
| `release list [--pair KEY]` | Reads queue entries | Not offered |
| `release check [--pair KEY]` | Checks exact packets and existing approval/rejection state | Not offered |
| `release import pair.json` | Validates and previews pair/slots | Persists the pair and reserved slots |
| `release dispatch [--limit 1]` | Checks and reports; no platform calls or claims | Performs bounded eligible work or persists a Studio handoff |
| `release timing request.json` | Previews an exact timing-only request | Persists its Studio intent; does not drive the browser |
| `release checkpoint payload.json` | Validates; returns `persisted: false` | Persists the callback checkpoint after rechecking authorization/holds |
| `release observe receipt.json` | Validates a browser receipt | Consumes its verified observation into durable workflow state |

Every child accepts `--queue-db PATH` and `--state-db PATH`. By default the queue is `release_queue.sqlite3` beside the configured state database. The existing approval/rejection database is opened read-only. Preview commands must not create or migrate either database. Use a private local queue location: resumable upload journals contain opaque session URIs and must not be committed, pasted into reports, or shared.

`--apply` permits that command's work; it does not manufacture missing approval, clear a hold, or override a changed asset. `dispatch` defaults to one action and accepts a bounded limit of 1-20. It is a single invocation, not a background worker.

## Cadence and pairing

The queue reserves **one post each calendar day at 10:00 AM America/Chicago**: long-form on the first day, its paired Short on the following day, then the next pair. UTC changes with daylight saving time; do not hard-code an offset. For example, October 15, 2026 at 10 AM is `2026-10-15T15:00:00Z`, while November 1 at 10 AM is `2026-11-01T16:00:00Z`.

Pair by the actual source case and evidence, not similar titles or topics. A Short can be scheduled/linked only after the exact paired long-form is observed public and the exact Related video is verified saved. A title match, an uploaded-private long-form, and an old observation of a similar case do not satisfy this dependency.

If a slot has passed, the queue stops instead of sending a past `publishAt` that could publish immediately. A replacement slot must be explicit and covered by its release authorization. Held videos remain held, including `5uEuEMxDCrY`; this workflow is not an instruction to resume that case.

## Prepare the selected release packets

Each pair points to one long-form packet and one Short packet. Each packet names the exact final video, selected thumbnail, metadata, channel and intended slot. The readiness gate reads actual bytes and existing rejection state before accepting its receipts.

Human review receipts may cite **existing historical approval of that exact artifact**. Recover the actual feedback, reviewer, timestamp and artifact association from the accepted deliverable or existing record; do not fabricate them. There is no blanket requirement to watch an unchanged accepted artifact again merely because it enters this queue. A replaced file, unclear artifact identity, applicable later rejection, or a material revision needs the corresponding evidence resolved. Technical checks and AI scores cannot fill a missing human review.

The following is a schema template, not an approved package:

```json
{
  "case_key": "<source-video-id>:<case-start>",
  "kind": "longform",
  "channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA",
  "title": "<selected approved title>",
  "description": "<selected approved description>",
  "tags": ["judge boyd", "courtroom"],
  "audience": "not_made_for_kids",
  "schedule": {"at": "2026-10-15T10:00:00-05:00"},
  "video": {"path": "<final-video-path>", "sha256": "<actual-video-SHA256>"},
  "thumbnail": {
    "path": "<selected-thumbnail-path>",
    "sha256": "<actual-thumbnail-SHA256>",
    "status": "accepted"
  },
  "cut_review": {
    "status": "accepted",
    "source": "explicit_operator",
    "reviewed_by": "<actual human reviewer>",
    "reviewed_at": "<actual review timestamp with timezone>",
    "evidence": "<specific historical/current feedback and exact artifact reference>",
    "video_sha256": "<actual-video-SHA256>"
  },
  "thumbnail_review": {
    "status": "accepted",
    "source": "explicit_operator",
    "reviewed_by": "<actual human reviewer>",
    "reviewed_at": "<actual review timestamp with timezone>",
    "evidence": "<specific selected-cover approval reference>",
    "video_sha256": "<actual-video-SHA256>",
    "thumbnail_sha256": "<actual-thumbnail-SHA256>"
  },
  "release_approval": {
    "approved_by": "Nathan",
    "source": "explicit_operator",
    "approved_at": "<actual applicable authorization timestamp with timezone>",
    "evidence": "<Nathan's applicable authorization and its source>",
    "release_hash": "<computed exact-packet hash>"
  }
}
```

For the Short, use `kind: "short"`, its actual selected files/reviews, and the following day's 10 AM slot. Relative asset paths resolve beside their packet. The release hash binds case/story identity, kind, channel, title, description, tags, audience, schedule, never-published eligibility, both asset hashes and any existing-upload binding. Changing those requires a matching applicable authorization record; changing a machine-specific file location alone does not change the content hash.

To print a packet's hash without granting approval or writing the packet:

```powershell
& $BoydPython -B -c "import json,sys; from boydclips.readiness import release_packet_hash; print(release_packet_hash(json.load(open(sys.argv[1],encoding='utf-8'))))" 'C:\private\releases\longform.json'
```

Populate `release_approval` only from actual authorization. The readiness gate also refuses an approval predating the selected reviews, and refuses an applicable equal/newer rejection unless subsequent actual review and authorization resolve it. Dates without an unambiguous timezone are insufficient.

### An already uploaded video needs an exact upload binding

Do not infer that a Studio video contains these local bytes from its title. When a packet imports an existing ID, add an `existing_upload` receipt bound to its ID, channel, local video hash and release hash:

```json
{
  "youtube_video_id": "<actual-existing-video-id>",
  "existing_upload": {
    "remote_id": "<same-existing-video-id>",
    "channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA",
    "video_sha256": "<exact selected video hash>",
    "release_hash": "<exact selected release hash>",
    "source": "explicit_operator",
    "recorded_by": "<actual human operator>",
    "recorded_at": "<actual binding timestamp with timezone>",
    "evidence": "<upload receipt/log and exact artifact association>"
  }
}
```

An alternative `source: "uploader_journal"` must match the queue's durable uploader journal; it cannot be asserted from memory. An existing-upload binding's identity and evidence fields are included in the release hash; only its circular `release_hash` field is excluded. Populate the binding first, compute the hash, then record that hash in both approval and binding. The top-level ID assigned by a new upload stays outside the hash. Set `never_published: true` only when supported by actual eligibility/history evidence; private visibility alone does not prove this.

## Describe, preview and import a pair

```json
{
  "pair_key": "<stable unique release-pair key>",
  "case_key": "<source-video-id>:<case-start>",
  "first_day": "2026-10-15",
  "channel_id": "UCT5Fde6OzBSFRmxw5mPn2CA",
  "pairing_verified": true,
  "pairing_evidence": "<actual source relationship and timestamps>",
  "longform_packet": "longform.json",
  "short_packet": "short.json"
}
```

Packet paths resolve beside this descriptor. Occupied pair dates push the proposed pair forward; timing-only reservations also prevent collisions. The packets must authorize the resulting reserved slots. A changed existing entry is refused rather than silently replacing a reviewed release. Explicitly related co-defendants can use different case keys only with real relationship evidence. The Target mother/daughter hearings have a verified co-defendant relationship; topic similarity alone would not establish one.

```powershell
& $BoydPython -B -m boydclips.cli release import 'C:\private\releases\pair.json'
& $BoydPython -B -m boydclips.cli release import 'C:\private\releases\pair.json' --apply
& $BoydPython -B -m boydclips.cli release list
& $BoydPython -B -m boydclips.cli release check --pair '<pair-key>'
& $BoydPython -B -m boydclips.cli release dispatch --limit 1
& $BoydPython -B -m boydclips.cli release dispatch --limit 1 --apply
```

Read the returned status. `uploaded_private` is not `scheduled`; `scheduled` is not `public`; `studio_pending` is none of those. The dispatcher rechecks packets/holds and exact video/channel identity, and renews its queue lease around external work.

## Supported platform capabilities and current limits

Explicit connection is separate from release execution. `python -m boydclips.cli auth youtube`
only reports the required single `youtube.force-ssl` scope and expected TTT channel.
After the actual local OAuth client and Google's displayed permissions are approved,
the operator uses `auth youtube --confirm-youtube-access`. The supported local flow
opens Nathan's own browser; Google consent remains his step. It accepts a desktop
client JSON at `config/youtube_client_secret.json`, verifies scope and exact channel,
and saves the token locally. No password, client JSON or token belongs in chat.
This preparation alone creates no access and does not enable API uploads or Shorts.

The official API path uses **existing credentials only**, preserving their stored grants on load and refresh. Missing credentials produce a Studio handoff; this command never begins OAuth, creates keys, changes scopes or enables an account setting. Scheduling requires an existing `videos.update` grant (`youtube`, `youtube.force-ssl`, or `youtubepartner`); the configured upload-only scope alone does not provide it. No new grant is requested. See the [official authorization contract](https://developers.google.com/youtube/v3/docs/videos/update). New API uploads remain blocked unless the existing configured API eligibility gate permits them. Do not change that gate to make a command succeed. The API uploader starts private; the existing video ID is scheduled separately.

The public YouTube Data API does not expose the native Short Related-video field. Related video is a Studio operation. The injected `tools/studio_release.mjs` adapter supports reading existing videos, verifying public state, scheduling existing eligible videos and setting the exact Related video. It does not upload media, create a browser connection, authenticate, publish immediately, or create native A/B tests. A handoff for an unsupported upload is still pending; do not represent it as completed or invent a receipt.

Use **Nathan's browser** through the supported Browser runtime, with a fresh claimed tab and current channel/video identity. After restart, discover fresh browser/tab IDs through the documented runtime rather than reusing old handles. Keep model vision disabled; this adapter uses DOM text and ordinary supported locators. Do not use raw CDP, private Studio endpoints, hidden application state, cookie/profile extraction, debug-port changes, a custom helper protocol, or a remote browser as a substitute for his authenticated session.

At the inspection checkpoint, no supported local browser runtime was callable in this task. That is a current capability block, not evidence that his Chrome is signed out. Installed plugin files or running Chrome processes do not prove an authenticated Studio connection. Restore the supported tool surface before attempting the handoff.

## Complete a Studio handoff and consume its receipt

`dispatch --apply` returns a persisted `intent` for pending Studio work. Preserve that exact object; do not hand-edit IDs, approval fields, hashes or dates. The operation selects the adapter method:

| Intent operation | Adapter method |
|---|---|
| `reconcile` | `reconcile(intent)` |
| `verify_public` | `verifyPublic(intent)` |
| `schedule` | `scheduleExisting(intent)` |
| `link_related` | `setRelatedVideo(intent)` |

Construct the adapter with the freshly claimed supported BrowserTab and a real `onCheckpoint` bridge. The module intentionally does not supply either connection. It refuses mutation without the bridge. Unknown UI, a missing exact-ID link, unsaved edits, or an unavailable control remains blocked/pending.

### The checkpoint bridge must invoke the CLI and return its actual acknowledgement

The host controlling the browser must perform this sequence when `onCheckpoint(payload)` is called:

1. Write the complete payload as UTF-8 JSON to a private local checkpoint file. It contains `schema: "ttt.studio-checkpoint.v1"`, the full exact intent, binding, `intentDigest`, phase, observation time and before-state evidence.
2. Through the authorized host execution surface, invoke the command below against the **same queue and state database** used for the handoff. Do not execute shell commands in the browser page or through browser DOM evaluation.
3. Require a successful exit, parse its JSON stdout, and return that actual object to the callback. A failed command or mismatched acknowledgement must throw/stop the browser operation.

```powershell
& $BoydPython -B -m boydclips.cli release checkpoint 'C:\private\releases\checkpoint.json' --queue-db 'C:\private\release_queue.sqlite3' --state-db '<existing-state-db>' --apply
```

The successful acknowledgement has `persisted: true`, `approvalRevalidated: true`, the same `intentDigest`, the exact callback `phase`, and a fresh UTC `checkedAt`. The adapter checks that acknowledgement time is no earlier than one second before the callback observation, no more than 30 seconds in the future, and no more than 30 seconds old. Never hard-code those values or reuse an old acknowledgement. A preview acknowledgement has `persisted: false` and cannot authorize Save. Timing-only edits use both `before_timing_edit` and `before_save`; normal mutations use `before_save`. Each callback needs its own real CLI acknowledgement; the pre-edit acknowledgement cannot authorize Save. A bridge that has not been connected to host execution is an integration gap, not an operational posting path.

The adapter selects the visible time dropdown option, reads date/time/displayed offset before Save, waits for Save completion, reloads the exact edit page, and reads the persisted values. Related video similarly requires an exact target ID after reload and fresh evidence that the paired long-form is public. The current picker may exclude scheduled/private long-forms; retain `dependency_pending` rather than link an older similar case.

Save the adapter's actual complete returned receipt as UTF-8 JSON. Its schema is `ttt.studio-receipt.v1`; it echoes the intent/binding/digest and includes before/after DOM evidence and hashes. Successful statuses are `verified_success` or `verified_no_op`, with `verified: true` and `persistedReadback: true`. Changed saves require the persisted checkpoint. Short operations also require the actual `longFormObservation`. Do not construct those fields from a prepared intent or a button click.

```powershell
& $BoydPython -B -m boydclips.cli release observe 'C:\private\releases\studio-receipt.json' --queue-db 'C:\private\release_queue.sqlite3' --state-db '<existing-state-db>'
& $BoydPython -B -m boydclips.cli release observe 'C:\private\releases\studio-receipt.json' --queue-db 'C:\private\release_queue.sqlite3' --state-db '<existing-state-db>' --apply
```

Observe promptly: the consumer requires evidence after the intent was created and within its five-minute freshness window. It verifies exact video/channel IDs, DOM hashes, target schedule or Related ID, current approval/holds, and the checkpoint when applicable. An exit code alone is not platform success; inspect the returned status. `observed_verified` records the verified observation. A blocked or pending adapter receipt remains pending. Already-consumed receipts cannot be applied again.

## Recovery without replacement uploads

| Observed condition | Required behavior |
|---|---|
| File/metadata differs from the approved packet | Stop and resolve the exact revision/authorization; do not restamp an old review |
| Current hold, later rejection, or ambiguous pairing | Stop; preserve evidence and assets |
| Upload interrupted with a saved resumable session | Reconcile/resume the same session and stable upload key under its current lease |
| Upload completion ID saved before the worker stopped | Reconcile that ID; do not insert another video |
| Intent exists but no session or usable final ID | Hold unknown outcome for reconciliation; do not erase the journal or re-upload blindly |
| Session expired with unknown completion | Hold; expiration does not establish that no video was created |
| Lease is expired/replaced | Stale worker stops; current bound journal/transport guard rejects its work |
| Browser capability absent, save outcome unknown, or receipt stale | Preserve the intent and reobserve the exact existing video; never assume Save failed and repeat blindly |
| Long-form is not actually public or Related video cannot be verified | Keep the Short dependency pending |
| Bounded retries exhausted | Stop for reconciliation rather than loop indefinitely |

Use `release list`, `release check`, and preview `release dispatch` to inspect local state. Default commands do not poll YouTube. An applied dispatch performs only its bounded eligible work. Do not delete or manually rewrite queue rows to escape a hold. No recurrence, OS task, daemon or cloud automation is installed by these modules; a future run requires an explicitly configured operator/runner.

## October 14 Target: timing-only authorization

The separate `target-reschedule-request.json` records Nathan's authorization to move existing scheduled long-form **YlUpaM0uBbA**, channel **UCT5Fde6OzBSFRmxw5mPn2CA**, source case **xks19yN2uQg:5010**, from the observed October 14 8 AM Central slot to **October 14, 2026, 10 AM America/Chicago / 15:00 UTC**. Its scope is `timing_only_existing_scheduled_video`.

This authorizes that timing change only. It does not approve content, thumbnails, a new upload, an unrelated Target Short, or any other held/pending video. It does not need invented file hashes or newly fabricated content-review receipts. The original request file is hash-bound to its persisted intent and rechecked at the checkpoints.

```powershell
& $BoydPython -B -m boydclips.cli release timing 'C:\Users\natha\Documents\Codex\2026-10-14\task\target-reschedule-request.json'
& $BoydPython -B -m boydclips.cli release timing 'C:\Users\natha\Documents\Codex\2026-10-14\task\target-reschedule-request.json' --apply
```

Then execute the dispatcher's exact returned `intent` through the supported browser adapter and checkpoint bridge, and consume the real receipt with `release observe`. Preserve its authorization path/hash, creation time and other fields. The adapter's `timingRequestToIntent` convenience normalizer does not replace that persisted dispatcher intent. The adapter requires fresh evidence that it is still the same currently scheduled video, or a verified no-op if it already matches the requested slot. If it has become public or the requested time has passed, stop; the old request does not authorize moving a public release or applying a past timestamp. Until Save/reload evidence is consumed, report this timing change as **unverified**, regardless of the request file's existence.

## Relevant implementation

- `src/boydclips/readiness.py`: selected asset/review/release packet checks and release hash.
- `src/boydclips/release_queue.py`: calendar slots, IDs, leases, holds, bounded recovery and upload journals.
- `src/boydclips/release_dispatch.py`: preview/apply boundary, current preflight, exact channel binding, Studio intents/checkpoints/observations.
- `src/boydclips/publish.py`: existing-credential API operations, durable private uploads and independent schedule readback.
- `tools/studio_release.mjs`: injected supported BrowserTab adapter; no browser bootstrap or uploader.

Passing offline tests verifies these local controls. It does not prove a live upload, a saved Related video, a scheduled/published release, a working browser bridge, or an installed recurring runner.
