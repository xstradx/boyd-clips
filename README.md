# Boyd Clips

## Local production scope (2026-10-04)

- `python -m boydclips.cli run --at VIDEO:SECOND --short-only`: new Short and cover plan. It does not run long-form packaging or house planning.
- `python -m boydclips.cli repair-short "EXISTING_REVIEW_DIR" --reason "Keep the selected hook; correct this caption"`: uses the saved source, transcript and hearing; writes a new candidate, preserving the original and its selected title/cover. Review whether preserved packaging still fits.
- `python -m boydclips.cli package "REVIEW_DIR"`: long-form packaging, explicitly requested.
- `python -m boydclips.cli house "REVIEW_DIR" --stage all --resume`: reuse a verified unchanged prep/plan; otherwise run the missing work. Reviewed plans still require `--replan` before replacement.
- `python tools/run_case_batch.py VIDEO:SECOND --log logs/batch/NAME.log`: sequential explicit case batch with exact output receipts, streamed logs and terminal status. Reuse the same log to resume unchanged Short receipts. `--after` accepts only a parent log made by this tool; failure/deadline stops the waiter. The old dated batch scripts are historical and should not be relaunched.

Image and narration generation keep their existing approval requirements. One hearing has one writer across run, repair, house and packaging commands. A BUSY response identifies its lock; never remove it before checking for surviving workers. Long-form timeouts terminate the process tree started by that command.

Creative direction: `prompts/editorial_direction.md`. Old examples are optional research. Ratings advise; they do not trigger automatic copy rewrites. A new thumbnail can specify its own composition using real case frames.


Choose a workflow for one named case: `boyd run --case VIDEO_ID:START_SECONDS`
for a long-form plus same-case Short package, or add `--short-only` for one
Short, one cover, a vertical source, and review evidence. Use `boyd bank` to
find stored keys. A bare `boyd run` does not discover or
score dockets. Daily scoring requires `boyd run --daily`, or
`powershell -NoProfile -File .\run_daily.ps1 -Daily`. `boyd run --dry-run`
continues to inspect stored candidates without production. Existing scheduled
jobs are not automatically opted in. The main daily automation is paused during
the current audit.

Automated daily clipping of Judge Stephanie Boyd's 187th District Court
livestream ([`@judgestephanieboyd4233`](https://www.youtube.com/@judgestephanieboyd4233/streams)).

The full-pair workflow targets **one long-form video** and **one vertical Short**
from the same case. Short-only omits the long-form and its A/B/C. Production remains
in manual review mode. Current state: `STATE.md`; the contract: `spec/SPEC.md`.

---

## How it works

```
lead scan    inspect six recent competitor clips    metadata + captions only
   ↓         match exact phrases to original court footage
discover     list new original streams              metadata only
   ↓
transcribe   YouTube auto-captions → word timings   free, no video downloaded
   ↓
segment      split the docket into individual cases  brain (claude_cli)
   ↓
gate + find  safety rules first, then the banger finder  brain
   ↓
select       best banger among eligible hearings
   ↓
plan         Short edit (brain, by rival examples) + the Short's title/cover words
   ↓
render       download ONLY original court minutes, cut, caption, QC
   ↓
package      long-form title + A/B/C: tools/package_case.py, three angles (case file, no spend)
   ↓
house        long-form PLAN (house_prep + house_plan, spec/HOUSE_EDIT.md); the render is
   ↓         `boyd house DIR --stage render` (narration needs --approve-voice), then watch-back
   ↓         (the old render step's long-form is the fallback). NOTE 2026-10-14: this house step
   ↓         makes the pre-Oct-14 look; Nathan's approved stripped-back look is tools/clean_cut.py,
   ↓         run per case until it is ported into the planner (spec/SPEC.md section 4)
thumbnails   Short cover (cover_gen) + package A/B/C from real frames — PENDING until Nathan OKs spend
   ↓
publish      long-form first → URL → short          gated by autonomy.mode
```

**The design decision that matters most:** captions are fetched without
downloading video. A 3-hour docket is analysed as ~40k tokens of free text, and
only the 5–15 minutes that actually get published are ever downloaded. Running
the other way round would mean ~15 GB/week of video to find one good case.

---

## Setup

```powershell
cd C:\Users\natha\Projects\boyd-clips
python -m pip install -e .

claude auth login

python -m boydclips.cli doctor
```

**Launcher (2026-09-28): use `python -m boydclips.cli ...`** (pythoncore-3.14, the only interpreter with both PIL and nvidia cuBLAS); the `boyd` on PATH (Python312) lacks cuBLAS (`doctor` warns; alignment falls back to slow CPU) and `.venv` lacks PIL (every command exits naming the interpreter).

`doctor` checks yt-dlp, ffmpeg (including libass, needed for burned-in
captions), the configured backend, credentials, and your config. The brain is
the Claude CLI (`analysis.backend: claude_cli`, model in `config/pipeline.yaml`).
Image generation is a separate, spend-gated step (`boyd thumbs`). A healthy
environment does not prove editorial readiness.

**Keep yt-dlp current.** An old build once returned only 360p while 720p was
available. The daily driver does not upgrade software during a production run;
update yt-dlp separately after testing the update.

### Daily schedule

Publishing uses one daily 10 AM America/Chicago slot: the approved long-form,
then its matching Short the next day after the full video is verified public
and its native Related video is saved and read back. The durable
`python -m boydclips.cli release` workflow is read-only by default; see
[release operations and recovery](docs/RELEASE_WORKFLOW.md). Its recurring runner
and live Studio integration are not activated by installing the code. Short
scheduling currently fails closed until pre-release dependency monitoring is
deployed; a valid content approval cannot override that deployment hold.

The repository includes the guarded driver below, but this task does not install
the schedule automatically. Install it only after a reviewed live rehearsal:

```powershell
schtasks /create /tn "BoydClips" /sc daily /st 19:40 /f `
  /tr "powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\natha\Projects\boyd-clips\run_daily.ps1 -Daily"
```

19:40 is deliberate — afternoon dockets have ended and YouTube's auto-captions
have usually landed. Running earlier means analysing a docket whose captions
don't exist yet.

---

## Commands

| Command | What it does |
|---|---|
| `boyd doctor` | Environment and config check |
| `boyd discover` | List new dockets, touch nothing else |
| `boyd run --dry-run` | Rank locally banked cases only; zero discovery, model, download, or render work |
| `boyd run` | The full pipeline |
| `boyd approve <case_key> --concept A|B|C` | Bind approval to one exact title-thumbnail pair and artifact hashes |
| `boyd reject <case_key> --reason "..."` | Record rejection (`--safety` if safety-related) |
| `boyd stats` | Reliability ledger and autonomy promotion readiness |
| `boyd bank [--restamp]` | The queue: unrendered hearings holding a banger, best banger first (`--restamp` re-applies cached bangers.json first, no model call) |
| `boyd run --at VIDEO_ID:SECONDS` | Analyse that stream if needed, then render the hearing holding that second (viral-seed picks) |
| `boyd analyze` | Bank a stream's hearings; no download or render |
| `boyd thumbs --case KEY [--approve \| --reviewed]` | Thumbnail status; `--approve` spends image credits (Nathan's OK); `--reviewed` records his look |
| `boyd queue` / `boyd outcomes` | Posting order of Ready-locally folders / views and comments of posted videos |
| `boyd auth youtube` | Show connection requirements without login; `--confirm-youtube-access` starts the explicitly approved local OAuth setup |
| `boyd release-check <packet>` | Verify the selected long-form and thumbnail for manual Studio release; no production or upload |

`release-check` reads an existing release JSON packet and checks its exact video/thumbnail hashes, media, title, description and Not Made for Kids setting. It reuses the selected files without requiring a Short or unselected A/B/C arms. `local_files_verified` is an integrity result, not editorial approval, upload or scheduling confirmation. The full-package/API release checks remain unchanged.

---

## The files you'll actually edit

| File | Controls |
|---|---|
| `spec/SPEC.md` | **The contract.** The product, what makes a clip gold, selection, format, packaging. Wins over everything else |
| `spec/SAFETY_RULES.md` | What must never be published, and why. Outranks SPEC on safety |
| `config/pipeline.yaml` | Every threshold, duration, format, and platform switch |
| `prompts/*.md` | What the model is asked, versioned |
| `spec/HOUSE_EDIT.md`, `spec/CONTENT_SPEC.md` | The house long-form format; the daily unit, profanity mechanics and manifest |

`docs/reference/` is research and binds nothing. `docs/archive/` is superseded —
do not plan from it. See `spec/SPEC.md` §6 for the full order of authority.

Code doesn't hardcode policy. If output drifts, the fix belongs in one of
these — and because prompt versions are stamped into every clip's manifest, you
can always tell which version produced a given clip.

---

## Autonomy

`autonomy.mode` in `config/pipeline.yaml`:

- **`manual`** (current) — renders everything to `out/review/<date>_<id>/`,
  publishes nothing through the production pipeline. Each folder has a `REVIEW.txt` and a `manifest.json`.
  Explicit `release ... --apply` operations separately require their exact human
  approval packets and current holds to pass; manual mode is not itself approval.
- **`assisted`** — uploads as private/draft; you flip to public.
- **`auto`** — publishes with no human in the loop.

### Earning `auto`

Every `approve`/`reject` writes to the ledger, so promotion is a measurement
rather than a feeling. `boyd stats` reports against the gate in config:

```
min_consecutive_approvals: 30
max_safety_rejects: 0
```

Reject with `--safety` when the problem was a safety-rule miss rather than a
taste call. One safety miss resets the case for autonomy entirely — that
asymmetry is the point.

---

## Safety

These are real people, mostly presumed innocent, on the worst day of their
lives. The system enforces `spec/SAFETY_RULES.md` as a **hard gate before
anything is downloaded**: juveniles, sexual-offense victims, third-party
identifiers, jury material, and clips whose drama is someone's mental-health
crisis or poverty are dropped outright.

The rule that catches the most cases is R7 — *the clip must be honest standing
alone*. Courtroom exchanges routinely look outrageous once the surrounding
twenty minutes are removed, and the most misleading cut is frequently the most
engaging one. The model is instructed that **uncertainty resolves to
rejection**: a false reject costs one day's clip, a false accept can cost
considerably more.

Every clip writes a `manifest.json` with exact source timestamps, the full
scoring breakdown, the safety determination and its reasoning, and the model
and prompt versions used — so any published clip can be reconstructed and
explained in one step.

---

## Video treatment

The court's encoder bakes black bars into its own 16:9 frame, and the layout is
usually a side-by-side two-participant Zoom view. Naive handling produces a
short where the courtroom occupies about 15% of the screen.

`vertical_mode: auto` handles this: `cropdetect` strips the baked-in letterbox,
then content wider than 2.2:1 is treated as a 2-up and the tiles are **split and
stacked** — same pixels, roughly four times the screen coverage. Anything else
falls back to a blurred-fill letterbox. Captions are placed in whatever band the
chosen layout leaves free.

Center-crop exists as an option but will cut participants out of frame; it is
not the default for good reason.

---

## Limits and usage

Each run is capped at one complete long-form/Short pair, 20 model calls
(`analysis.max_model_calls_per_run`) and six competitor leads. Thumbnail
generation is never part of a run: it waits at PENDING for Nathan's OK
(5 images per approval). Exhausted
technical budgets return a failed-run signal; an honest editorial `HOLD` or weak
case returns a clean skip. Every run writes the call records, prompt/input hashes,
reported image count, candidates, failures, and output paths to
`logs/daily-runs/`. Token counts and cost stay `null` until measured data exists.

---

## Status

See `STATE.md`. `autonomy.mode` is `manual`; no daily schedule is installed;
nothing publishes without Nathan's OK.

**Not implemented:** TikTok and Instagram publishing. Both need platform
approval that hasn't happened yet, and Instagram additionally requires the video
at a public HTTPS URL (the Graph API won't take a file upload). The adapters
raise with setup instructions rather than failing silently, and one
unconfigured platform never blocks the others.
