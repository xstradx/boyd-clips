# Thumbnail system — decision brief (2026-09-05)

Source: `PROJECT_SOURCE_OF_TRUTH.md` v3 §4b.3 plus repo evidence. No code changed.
Evidence used: ≥13 "pale/washed" complaints, ≥11 arrow, ≥10 surgical cuts;
two AI regenerations rejected as "slop" (2026-08-29) and one raw HYPIR crop
preferred over two Qwen regenerations (2026-09-03); HYPIR restore accepted
("wayyyy better"); your 9,800-view winner was made in Pikzels (an AI tool on
your own frames); six builder generations, 15 gates (9 rated "theatre"),
`quality_floor.json` gating on five approved images.

---

## A. Keep and simplify the current repo builder

**What it does.** Pick a reaction frame, HYPIR-restore, matte the two people,
composite onto a clean plate, add type + kicker + arrow, grade, run checks.
Same machine, fewer parts: keep `thumb_pipeline` + one checker; delete the rest.

**Deletes.** 5 dead builder generations, `GATES-*` files, the scorer/eye,
`quality_floor.json` as a gate (keep as examples), ~9 theatre gates, most of
the 59 rules as code. Keeps: HYPIR, matting, plate library, arrow solver.

**Still goes wrong.** The top three complaints (pale faces, arrow, cuts) have
survived six rebuilds. Simplifying does not fix the matting/colour problem
that produces "washed" faces from 720p Zoom footage. You remain the regression
test.

**Ease for you.** One command, shown in chat. Fine. But every fix is still a
code change you cannot make yourself.

**Best-looking?** Ceiling is bounded by the source: 720p, two cameras, blown
lights. It has produced the five you accepted and nothing better in three
weeks.

## B. Codex/OpenAI image generation as the creative builder

**What it does.** Repo supplies: the best real frame of the defendant, an
approved Boyd cut-out from the library, the case facts, the title angle, two
or three reference thumbnails. Codex generates the composition. Repo then
checks: is it the same defendant (face match against the source frame), is it
Boyd, is anything obviously wrong (text on a face, extra people, gibberish
type). You pick from 3–4 candidates.

**Deletes.** Almost all of it: matting, plate library, arrow solver, grade
solver, the floor, every build gate. Keeps: frame picker, Boyd library, one
identity check, one defect check, the upload step.

**Still goes wrong.**
- **Identity.** A generated image of a named criminal defendant that is not
  his real face is a fabrication. Current rubric hard-limits fixes to "frame,
  crop, type, grade — never a person" for this reason. Whether the model
  preserves a real face from a 720p frame well enough is **unmeasured**.
- **"Slop".** You rejected two AI regenerations on sight. Generated composites
  may read the same way. Unknown until tried.
- **Verbatim quote rule.** Generated type can drift; must be checked or
  overlaid by the repo.
- **Cost and rate limits** on every iteration.
- **Repeatability.** Same prompt, different result; "fix one thing" becomes
  "regenerate and hope" unless edits are done as image-edit calls.

**Ease for you.** Easiest by far. Natural-language edits ("make her bigger,
move the arrow") instead of code. Matches how you already work with Codex and
Pikzels.

**Best-looking?** Highest ceiling if the face holds. Your best-performing
thumbnail came from an AI tool, not from this repo. Biggest downside risk if it
doesn't.

## C. Hybrid — real-frame compositing first, AI only when needed

**What it does.** Repo produces the honest base: real frames, HYPIR restore,
Boyd from library, clean plate, people placed. Then an image-edit model
(Codex/OpenAI or similar) does the finishing the repo has failed at: matte
edges, colour match between the two cameras, lighting, plate treatment, type
and arrow placement. Real faces stay real pixels; AI touches everything around
them. Repo checks identity and defects at the end.

**Deletes.** Grade solver, floor gates, arrow solver, most colour surgery
(`skin_colour_fix`, dodge/burn, separation solve) — the parts that generated
the most complaints. Keeps: frame picker, HYPIR, matting, Boyd library, one
identity check.

**Still goes wrong.** Two systems to keep working. The handoff (what the repo
locks vs what AI may change) has to be explicit or faces get repainted. Still
some code fixes. Edit-model quality on courtroom footage unmeasured.

**Ease for you.** Middle. Base is automatic; finishing is conversational.

**Best-looking?** Likely the best *reliable* result: real faces (your "100%
real" rule) with professional finishing the repo cannot do. Lower ceiling than
B, much lower floor risk.

---

## Recommendation — a recommendation, not a decision

**Try C, with a B probe first.** One case, one afternoon, no code changes:

1. Hand Codex the PERKINS or CLAYTON inputs (real frame, Boyd cut-out, title
   angle, two references) and ask for a full thumbnail (B). Check the
   defendant's face against the source by eye and by face match.
2. Hand it the repo's composited base and ask only for finishing (C).
3. Put both beside the current repo build at phone size. You pick.

Decision rule after the probe: if B keeps the real face and you prefer it,
go B and delete the compositor. If B repaints faces or reads as slop, go C. If
neither beats the repo build, A — and the "pale faces" problem gets a fresh
approach rather than another tune.

Do not build any of the three until the probe has been looked at.

---

## Addendum 2026-09-06 — after the PERKINS probe

Seven renders were made (`D:/Boyd Clips/thumbwork/PERKINS_GEN/`, sheet
`BEST/SHEET_best_vs_old.jpg`). Nathan's verdict, verbatim: *"I liked option 2 —
generated from the raw crops — the best."* Scope he attached to it: *"I like the
METHOD and the overall quality direction ... I am NOT saying to permanently copy
that exact font ... Do NOT turn that one thumbnail into another permanent style
anchor."*

So: option **B** (image model builds from raw crops; repo supplies frames, text,
identity check) is the strongest approach tested. The C probe (hybrid on matted
cut-outs) also looked good but needs the old matting chain; A was not improved.
No decision to delete anything yet. Font, text position, layout, background and
composition are per-case choices, not carried forward from PERKINS.

Spend: Codex image generation is metered and hit the usage limit after ~13
generation attempts. No further generation until Nathan asks.
