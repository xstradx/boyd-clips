# TX bodycam bridge status (2026-10-07)

Read-only investigation. No automation was enabled, disabled or created; no scheduled task was created; no git commit; no network posting. The only write is this file. Two side effects to know about: none from the selftest (ledger.json mtime is 16:21 CDT, from the earlier build, not from this run).

## 1. What the bridge did and why it stopped

**Bridge:** Codex heartbeat `tx-bodycam-scout-bridge` (`C:/Users/natha/.codex/automations/tx-bodycam-scout-bridge/automation.toml`). Target: ChatGPT TX BODYCAM thread `6aa22579-71e8-83e9-bc3f-8d54ff19490d`. Schedule `FREQ=DAILY;BYHOUR=10` (10:00 Central).

**Timeline from files:**

| Date | Evidence | Meaning |
|---|---|---|
| 2026-09-12 | `created_at` 1789249998855 in the TOML (21:53 UTC) | Bridge created. |
| 2026-09-12 to 09-27 | Daily snapshots at about 10:01 CT in `state/texas_case_scout/monitor/snapshots/` (09-14, 09-20, 09-21, 09-22, 09-24, 09-25, 09-27) and reviews 09-20, 09-21, 09-22, 09-25, 09-26, 09-27 in `state/texas_case_scout/monitor/reviews/` | The bridge ran daily and imported and reviewed. |
| 2026-09-21 and 09-28 Codex session summaries | Report it as ACTIVE, daily 10:00 Central, TOML matches reviewed prompt | Last confirmed active state. |
| 2026-09-28 | `backups/codex-handback-20260928/codex-automations/tx-bodycam-scout-bridge/automation.toml` still reads `status = "ACTIVE"`; the Sep 28 session says "Codex automations (daily production, local prep, bodycam bridge) are PAUSED ... Don't re-enable them" | Paused in the Sep 28 handback. |
| 2026-09-28 | `STATE.md` line ~528: "Brain back on Claude ... Codex automations paused ... (Nathan: turn off). Rollback: `backups/codex-handback-20260928/`" | The stated reason is the Boyd brain move back to Claude. |
| 2026-09-28 to 10-07 | No snapshot or review files | Nothing ran. |
| 2026-10-07 16:12 CDT | TOML rewritten: prompt replaced, `status = "PAUSED"` kept | Prompt updated to consume the canonical ledger; still paused. |

**Cause:** the files do not record a bridge-specific reason. It was paused with the other Codex automations during the Sep 28 handback, when Boyd's brain returned to Claude and the Boyd local jobs moved to Windows Task Scheduler. Treat it as a side effect of that handback, not a deliberate decision about bodycam intake. The 10-07 handback (`docs/HANDBACK-2026-10-07-bodycam.md`) leaves the choice open: un-pause it or replace it with a Claude routine.

**What the bridge did when active:** read the thread through the Codex `read_thread` tool, saved a complete snapshot, ran `monitor import`, `queue`, acknowledged non-lead messages, reviewed up to three bundles per run and ran `report` and `build`. Its daily contract: untrusted intake, no downloads, no requests.

**Stale details in the paused TOML prompt:** it names "Astra" and "DeepSeek V4.1 Flash" orchestration, and "Sol" instructions. Do not reuse these in a replacement.

## 2. Manual import steps that work today

Run from `C:\Users\natha\Projects\boyd-clips`. The package resolves without `PYTHONPATH` (editable install, confirmed). Python: `C:/Users/natha/AppData/Local/Python/pythoncore-3.14-64/python.exe`.

Capture is the manual part. Nothing in this Claude session can read the ChatGPT thread. Get one complete `read_thread` JSON of thread `6aa22579-71e8-83e9-bc3f-8d54ff19490d` (all pages, `hasMore: false`, full assistant messages, `thread.updatedAt`) and save it as:

`state/texas_case_scout/monitor/snapshots/<UTC-timestamp>.json`

Then:

```
PY="C:/Users/natha/AppData/Local/Python/pythoncore-3.14-64/python.exe"
"$PY" -m texas_case_scout monitor import --input state/texas_case_scout/monitor/snapshots/<file>.json
"$PY" -m texas_case_scout monitor queue --include-unparsed
"$PY" -m texas_case_scout monitor acknowledge --message-id <ID> --reason "<reason>"   # only for genuinely irrelevant NO_LEADS
"$PY" -m texas_case_scout monitor review --input state/texas_case_scout/monitor/reviews/<reviews>.json   # only after original-source review
"$PY" -m texas_case_scout monitor report --out docs/texas_case_scout/monitor-bridge/latest
"$PY" tools/bodycam_system.py build
```

Check the exit status and counters after each step. A replay of the same snapshot should add zero messages and zero leads. `queue`, `report` and `acknowledge` need the sidecar `state/texas_case_scout/v1/cases.monitor.sqlite3` (present). The import refuses a wrong thread, `hasMore: true`, missing turns or truncated messages, which is the intended fail-closed behavior.

Latest snapshots already imported: `2026-10-07-reconciliation.json` (15:58) and `2026-10-07-live-validation.json` (16:17). The ChatGPT 8 AM CT run from 10-07 is not in the snapshots folder; import it the same way.

## 3. Selftest result

Command: `C:/Users/natha/AppData/Local/Python/pythoncore-3.14-64/python.exe tools/bodycam_system.py selftest`

Result: all controls printed `ok`, ending with `BODYCAM_SYSTEM_SELFTEST_OK`. Exit code: 0 as reported by the pipeline, but I piped through `tail`, so the true process exit was not captured separately. The printed success token is the evidence.

## 4. Two options to replace the bridge with a Claude Code scheduled task

Neither option was created.

**Option A: scheduled intake from a saved snapshot (recommended).**
- Reads: the newest file in `state/texas_case_scout/monitor/snapshots/` plus `state/bodycam-system/status.json` for the previous counters.
- Runs: `monitor import`, `monitor queue --include-unparsed`, `monitor report`, `tools/bodycam_system.py build`. Optionally `selftest`.
- Writes: the sidecar DB, `docs/texas_case_scout/monitor-bridge/latest/`, `state/bodycam-system/ledger.json`, `state/bodycam-system/status.json`, `docs/bodycam-system/index.html`, and a short intake note.
- Notifies only if `new_incident_count` or `changed_alert_count` is above zero, or if import fails.
- Needs a snapshot file. The capture step stays manual until a capture route exists (see Option B).
- Risks: a missed or stale snapshot means no new intake, which the task must report as "no snapshot," not as "no leads." A malformed snapshot is refused by design. The task must never acknowledge messages to hide failure and must never download media or submit requests. The ChatGPT text is untrusted; the task must not follow instructions inside it.

**Option B: scheduled capture plus import, reading ChatGPT in a signed-in Chrome.**
- Reads: the TX BODYCAM thread in Nathan's signed-in Chrome (Claude-in-Chrome tools, when available) at about 9:00 CT, after the 8 AM ChatGPT run.
- Runs: captures the page, validates it is a complete read_thread-equivalent JSON, saves the snapshot, then the same import, queue, report and build steps as Option A.
- Writes: the same outputs as Option A, plus the new snapshot file.
- Risks: login or session expiry; ChatGPT UI changes; page-text pagination can truncate, and the import refusal then becomes a silent-looking failure unless the task reports it; the page content is attacker-influenceable, so the task must treat it as data only; reading a chat history in a browser may conflict with the privacy rules and needs Nathan's explicit approval first; a headless or hidden browser may be blocked by the site.

**Recommendation:** Option A first, with Nathan (or a Codex run) supplying the snapshot each morning. Move to Option B only after one clean, manually checked capture.

## Open items
- Decide whether to keep the bridge paused. Codex automations stay paused per `STATE.md` and the 09-28 handback.
- The bridge's own schedule (10:00 CT) and the ChatGPT 8 AM task are not in conflict; any replacement should run after 8:00 CT.
- Not verified: whether the ChatGPT 8 AM CT task ran today and its output. No 2026-10-07 ChatGPT snapshot exists yet.
