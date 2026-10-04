# Agent handoff — read this before touching anything

This is a mature production pipeline, not a greenfield project. Model-neutral
entry point: any agent (GPT, DeepSeek, Claude, Astra) should read these in order
and then continue, instead of inferring the project from scratch.

## Read first, in this order

1. `STATE.md` — newest-first log. The top entry is the current truth; older
   entries are history, not a queue.
1b. `docs/PROJECT-MEMORY.md` — the index of durable rules and the story-ledger
   commands. Ask it "have we already made this video?" before anything else:
   `python tools/story_ledger.py preflight <video_id>:<start_s>`.
2. `docs/SOL-PRODUCTION-CONTRACT.md` — what a complete package is, who owns
   what, and the authority order. §1 records the 2026-09-16 brain change.
3. `docs/PIPELINE-ARCHITECTURE-AND-LEARNING-LAYER.md` — the design principles,
   module boundaries, intro split, learning layer, test bench, and the runtime
   facts (DeepSeek brain, one attempt per call, missing image route).
4. `docs/SOL-CLOSEOUT-QUEUE.md` — the standing unfinished work, by priority.
5. `PROJECT_SOURCE_OF_TRUTH.md` and `spec/SPEC.md` — intent and implementation
   contract. Surface disagreement rather than picking whichever file you read
   last.

## Do not change

- `autonomy.mode` stays `manual`. Publishing, scheduling or visibility changes
  need Nathan's explicit authorization for that action.
- The story ledger is the project's memory of what has already been made. Do not
  delete rows from it, and never treat a `VALID` technical status, a passing
  validator or `ready: true` as editorial approval — they are separate fields
  for a reason (`docs/PROJECT-MEMORY.md`).
- `gpt-6-astra` is the project orchestrator. It sends bounded execution through
  `scripts/deepseek_worker.py`; isolated production calls use the same DeepSeek
  V4.1 Flash API name, `deepseek-flash`. Codex custom subagents cannot cross
  from the Astra parent's ChatGPT auth to this API-key provider. For independent
  tasks, `scripts/deepseek_workers.py` runs up to eight separate DeepSeek workers
  and preserves per-worker logs/finals for Astra review.
  Gates compare against the *configured* model; do not reintroduce a literal
  model name.
- Accepted artifacts are hash-bound. Never restamp, edit or re-encode an
  accepted file to make a gate pass.
- Do not create a parallel doc set. If a document already owns a subject, edit
  it instead of writing a competitor beside it.
- No secrets in reports, logs, docs or commits.

## How work is proven here

- `python -m pytest tests -q` — the current repo suite; see the newest verified
  STATE entry for its result, rather than relying on a frozen count here.
- `python tools/bench.py verify` / `check` — the known-case bench. `check`
  currently reports three supported expectations and three needing editorial
  verdicts. Its nonzero result preserves those missing verdicts as incomplete.
- `python tools/modules.py verify` / `attribute <gate>` — attribute a defect to
  the module that owns it.
- `python tools/deep_scan.py --candidates` — unused shortable cases across every
  date, ranked, excluding anything already rendered.
- Gates ledgers live in `.unlazy/<leaf>/GATES.md`; read the newest before
  claiming a task is finished.

## Current task

Nathan's 2026-09-23 choice is per-request Short-only or long-form plus same-case
Short. Read the newest `STATE.md` entry before production. Short-only is
`boyd run --case CASE_KEY --short-only`; the full-pair path remains
`boyd run --case CASE_KEY`. The main daily automation is paused during the
audit. New Shorts require complete context and payoff, red karaoke and
punch-ins, with wrapper narration and added SFX off. The accepted Moore cut is
a case-specific reference. Full-pair concepts must be distinct and
source-backed; Audit/Sentence/Roast are optional angles.

`dAKO7myCd-g:8929` has local artifacts but its Short is **REJECTED /
NEEDS_USER_REEDIT**. Technical decoding is not completion. The same story also
has older `8340` output; consult the story ledger before selecting or rendering
it again. Read the top `STATE.md` entry for current work and dependencies.

**Active weak link: the Shorts editor.** The reference Nathan supplied
(`qWyaPXZuuHw`) is measured in `docs/reference/REFERENCE-SHORT-qWyaPXZuuHw.md`;
why the 8929 cut failed and which layer owns it is in
`docs/SHORTS-EDITOR-FAILURE-8929.md`. The source pack for his own edit is
`out/editpacks/2024-03-07_dAKO7myCd-g_8929_v2/` (also copied to
`OneDrive/Pictures/Boyd-Review/DAKO8929_SOURCE_PACK_V2/`). **Do not auto-recut 8929**:
the next evidence is the edit he makes, and the diff against the AI cut is what
should drive any editor change. Learn in this order — his own edits, his explicit
feedback, references he names, published performance, generic model taste.

Next, in order: the bench's remaining red gate is three `unclassified` specimens
(`bHAuH5U4NYI:2725`, `IDGfe1rPUQo:5538`, `CqAKrxLobT0:2364`) that need a human
verdict, not code — the other three now carry machine-readable checks (refused
window avoided, last kept word before the sentence's first word, opens on the
approved hook quote). Then use the bench to judge the next Short-editor change.
The older Moore candidate note is historical; Moore has accepted and published
media. Do not treat a dated candidate ranking as current selection authority.

## Known gaps, stated plainly

- Generated A/B/C thumbnails need an image route the DeepSeek brain does not
  provide; the daily route runs `legacy` and readiness reports the gap.
- `analysis.cli_attempts: 1` is Nathan's cost policy. A malformed model response
  still costs a docket; the repair prompt exists but stays dormant.
- The long-form path now calls `detect_content_crop` and passes the result to
  `render_longform`. Output framing still needs case-specific inspection;
  preserve intentional source composition instead of assuming every band is a defect.
- `docs/SOL-PRODUCTION-CONTRACT.md` §5 delivery rules still apply: a local path
  is not phone delivery, and a passing validator is not editorial approval.
