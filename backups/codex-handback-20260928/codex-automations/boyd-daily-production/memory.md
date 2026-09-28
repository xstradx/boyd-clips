# boyd-daily-production — automation memory

## 2026-09-19 17:36–17:52 CDT (run)

Read: AGENTS.md, newest STATE entry, SOL-PRODUCTION-CONTRACT, SOL-CLOSEOUT-QUEUE,
live config (brain `deepseek-v4-pro`, `packaging.thumbnail.mode: legacy`,
`autonomy.mode: manual`), hub + local job state.

Decided **HOLD** — no `run_daily.ps1`, no new MP4, no image, no model call. The
reason is two live dependencies, not caution: (1) a new run cannot produce the
three A/B/C thumbnails because `direct_gen` needs an image route the provider and
this session both lack; (2) phone delivery has no authorised route (hub 9123
refused; local prep/review job failing since 2026-09-13 because Ollama is down on
11434). Local prep was deliberately not re-run: it would fail identically.

Done and verified (bounded local work, no credits):
- Added the Short hook floor (`shorts_editor.DEFAULTS["hook_min_score"]=14`,
  `config/pipeline.yaml output.short.planner.hook_min_score`), a declared teaser
  satisfies it. Bad control = the recorded 8929 Producer plan: accepted at floor
  0 (hook 7/25, total 68, the exact rendered EDL), refused at floor 14.
- Added `last_word_completes_a_line` + critical gate `ending_is_a_complete_line`
  after the saved 2725 Short was found to end mid-sentence on "...here's the
  thing I" with all technical gates green.
- `pytest tests -q` → 595 passed; bench/modules/story-ledger verify ok; full
  decodes rc=0 for 6130, 2725, 8988 longforms + Shorts.
- Fixed stale pointers: 6130's `DELIVERY-POST-2026-09-13.md` and the closeout
  queue named pre-re-cut Short hashes; corrected in place. Wrote a first
  hash-bound `DELIVERY.md` in each of the three P0 review directories.
- Recorded, not gated: 2725's A/B pairing reasons name the wrong labels;
  6130's 9:16 thumbnail is bound to a superseded Short and unreviewed.

Not repeated next run: don't re-run the 8929/2725/8988 plan replays (results are
in `.unlazy/hookfloor-2026-09-19/`), don't restamp stale hashes, don't run the
local prep job while Ollama is down, don't look for thumbnails in a top-level
directory listing — they are nested in `thumb_direct/`.

Waiting on Nathan: the thumbnail image route decision, or the 8929 edit that
should drive the next Short-editor change.

## 2026-09-19 19:42–19:55 CDT (run)

Outcome: **HOLD**. No `run_daily.ps1`, MP4 render, image generation, upload,
hosting, A/B/C selection, YouTube change, or publication. Current prompt
requires GPT-5.6 Sol and forbids fallback; live config is `deepseek-flash`
because Sol is unreachable. Thumbnail mode remains `legacy`, so a new run
cannot provide generated A/B/C. `autonomy.mode=manual` stayed unchanged.

Completed local repair: corrected the saved `bHAuH5U4NYI:2725` A/C pairing
reasons so each names its own title, without changing media bytes. Added a
readiness negative control that refuses a reason naming another label's title.
Focused tests 11 passed; full suite 603 passed; selftests 51/51 ALL_OK; rules
references ALL_OK.

Verified current state: no active daily run and no 2026-09-19 audit record.
Called default readiness validation on all three P0 manifests; each refused at
recorded `gpt-5.6-sol` versus configured `deepseek-flash` before media probing.
Opened all nine nested A/B/C images at full resolution and 168x94 feed size;
text was readable and clear of faces, but no editorial approval was claimed.

Local integrations: hub 9123 and Ollama 11434 refused connections. Today's
prep was missing; the one allowed prep attempt failed with WinError 10061.
Latest prep remains 2026-09-12, latest review is absent, shared hub file is
stale. No board mutation occurred. Phone delivery remains blocked because no
authorized remote or attachment playback route exists.

Current prompts align A/B/C family names and conditional two-speaker labels,
but versioned isolated-stage rule binding and verified visual observations are
still incomplete. Do not claim current-rule compliance. Evidence and updated
handoff: `.unlazy/boyd-daily-2026-09-19/GATES.md`, top of `STATE.md`, and top of
`docs/SOL-CLOSEOUT-QUEUE.md`.

## 2026-09-20T19:50:29.972417-05:00 — current P0 HOLD

No daily run/new media/image generation/platform change. deepseek-flash/manual and all ceilings verified; startup 28/28. One read-only worker completed but could not write JSON or use real pytest in its sandbox; root real pytest 24 passed and persisted the decisive evidence. All three original default-readiness calls refuse old Sol provenance before probing. Six exact MP4s/nine nested images hash-inventoried; all nine images inspected full size and feed size. No full playback/listening or editorial approval. Existing prevention gates and stage hashes remain; no new code defect established. 2725/8988 saved edits remain defective; 6130 original vertical binding stale. Recovery long-form/accepted A hashes match; recovery has no complete manifest, B/C rejected. Refreshed three original receipts plus recovery DELIVERY.md; preserved old receipts in .unlazy/boyd-daily-2026-09-20/receipt-backups.

Today's prep and yesterday review are complete deterministic fallbacks with verified dated hashes, so do not rerun prep. Hub 9123 refused. Native imagegen exists in this session but configured daily legacy route is still incomplete. No exposed native MP4 attachment route and no authorized hosting/upload; phone delivery BLOCKED. Reuse these hash-bound audits and do not repeat image reviews/tests absent changed inputs. STATE and closeout queue updated. Evidence: .unlazy/boyd-daily-2026-09-20/.

## 2026-09-21T19:47:59.553630-05:00 — daily SKIP; locked-rule prompt repair

Moore pair already published today under separate authorization. Six final files match package hashes; both public metadata URLs return HTTP 200 with expected author/titles. No new run/model/image/platform action. Repaired reproducible isolated-stage drift: contract editorial excerpt and Producer prompt now carry September 21 locked 45–59s chronological grilling/argument/complete-sentence ending and override historical profile; prompt/code version 1.3.4. Existing focused tests updated; 105 passed, startup 28/28. Accepted editor, cuts, config and media unchanged.

All original P0 manifests, six MP4s and nine nested images unchanged from prior audit; reused evidence instead of new renders/reviews. Default readiness still refuses old Sol provenance. Moore original manifest refuses Short title equal to C; final package.json is not candidate schema. Preserve accepted titles; no bypass. Inspected final A/B/C full/phone size, readable, same composition; no three-family claim. Updated four DELIVERY receipts, STATE and queue. No full playback/listening or phone access verification. Prep/review hashes valid; no rerun; hub refused. Backlog delivery blocked pending native attachment or authorized remote route/playback; legacy image route and Moore-only narrator also block arbitrary next pair. Evidence: .unlazy/boyd-daily-2026-09-21/. Do not rerun unchanged image/hash/test reviews next time; retain 8929 human-edit hold and current accepted Moore files.

Final verification 2026-09-21T19:49:38.181239-05:00: 105 focused tests passed after clarifying that 45-59 seconds bounds kept body duration, not the total source-timestamp span. Bounded diff saved in this-run.diff; live configuration still matches the prep snapshot.
