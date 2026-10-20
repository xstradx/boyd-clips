---
name: boyd-thumbnail
description: Build a Texas Trial Tracker thumbnail. Use for ANY Boyd Clips thumbnail work - new builds, rebuilds, variations, fixing one Nathan has rejected. Carries the build ORDER, the vertical budget, the gates that run inside every build, and every rule he has had to state more than once. Read before touching a thumbnail, not after he rejects it.
---

# Boyd thumbnail

Nathan, 2026-08-31: *"I'm basically teaching you, not a step by step, but
showing you how we build and correcting mistakes to not happen when you
generate future thumbnails all on your own."*

Everything here was a correction he had to make out loud. If a rule is here,
he has already paid for it once. The evidence behind the rules lives in
`references/` and in `spec/NATHAN_RULES.md` (every rule, verbatim, with its
CHECK and a registry that says whether the check is actually wired).

## The one thing that causes almost every rejection

**He states a defect. I fix it in the image in front of me. It returns on the
next thumbnail.** The fix is never the image - it is the constraint, encoded,
in the same turn. His words, #120 (2026-08-31): *"I've mentioned this fix so
many times for different thumbnails but everytime you make one you have the
same problems"*. The cause was measured: nine checkers in `tools/` and
`scripts/` had no caller. A check that nothing runs is prose.

Three habits that follow from it:

- **When a rule is encoded for one element, cover its siblings at once.** The
  title was asserted never to touch a face from day one; the kicker had no such
  rule and overlapped Boyd by 13,206px. Ask: *what else does this sentence
  apply to?*
- **Every new check goes into `tools/selftest_all.py`** and into the Checker
  registry at the bottom of `spec/NATHAN_RULES.md`. `python
  tools/check_rules_refs.py` measures whether every checker named in the rules
  is wired, orphaned, stale or missing, and fails the suite when a row lies.
- **Every verdict he gives is appended to `docs/verdicts/team_A_verdicts.md`
  in the same turn** (next P/N number, timestamp, verbatim words, what it was
  about). The ledger was built once on 2026-08-29 and then not appended, so the
  2026-08-31 verdicts had to be mined back out of the chat.

## BUILD ORDER - the arrow is LAST

His rule, 2026-08-31: *"the arrow should be last so you can always make sure it
doesn't look sloppy"*.

    1. pick the FRAME       tools/expression.py - the moment in the transcript
                            the headline comes from; blendshapes, never by eye
    2. solve the LAYOUT     face_h from the vertical budget, not typed
    3. place the SUBJECTS   heads level (R38) unless judge_head_dy says otherwise
    4. TITLE                asserted never to touch a face
    5. KICKER               solved to clear the lowest face, full size
    6. look pass / grade
    7. ARROW - only once everything above is confirmed good

Build with `--no-arrow` while iterating. Add it at the end.

**Libraries (R44).** Plates come from `assets/harvest/backgrounds/` and the
pipeline already picks the flattest one across every case - never build a
plate by hand. Boyd cutouts: `assets/harvest/reactions/boyd/index.json` holds
the five approved cutouts with their expression profile, seeded by
`python tools/library.py seed-boyd`. **The compositor does not read it yet** -
say so every time a build re-cuts Boyd from a fresh frame, and check the
index first for a reaction that already fits the words.

## THE VERTICAL BUDGET

720px, three things, none may touch:

    title    0 -> ~190
    faces  190 -> 190 + hair + face_h
    kicker  the rest, and it needs ~140px of ink to read at 168px sidebar

`face_h` is **not a preference, it is what fits**:

    available = kicker_ink_top - title_bottom - HEAD_GAP
    face_h    = available / (1 + tallest_hair_ratio)

Set `"solve_face_h": true` in `config/cases.json` and it derives itself. This is
why Boyd kept "sitting low": her bob carries far more silhouette above her eyes
than a defendant's head, so at a shared `face_h` her FACE lands lower even with
their heads perfectly level.

## Rules he has stated more than once

| rule | where it is enforced |
|---|---|
| Type never touches a face - TITLE **and** KICKER | `thumb.ink_vs_subjects()`: `title_on_subject_px == 0` and `kicker_on_face_px == 0` asserted; `kicker_on_subject_px` (kicker over a BODY) logged only - it is 13k-41k px on every accepted build |
| Heads level with Boyd's (R38) | `head_top_delta <= 2 + abs(judge_head_dy)` |
| Both faces equally bright | midpoint balance, `face_l_bias` trims per face |
| Good reaction, matching the words (R30) | `tools/expression.py`, profile from the headline, wired into `prep()` |
| Surgical cuts, no severed limb, no bystander | BiRefNet matte, alpha only; gates K and L |
| Element budget: 2 subjects, 1 title, <=1 kicker, ONE pointer (R43) | `tools/check_clutter.py` - refuses over budget or over ink 0.226 |
| Variants he chooses between must differ at feed size (R42) | `tools/check_variants.py` - refuses pairs under 12 mean-abs at 168x94 |
| Built under the current floor, or rebuilt (R40) | `tools/floor_stamp.py check` - a moved floor makes the file STALE |
| Never the station burn-in ("187TH DC") | crop must exclude it - check the source frame |
| Profanity censored in ALL text | titles, kickers, descriptions |
| Type is a NAMED preset he picked; its cheap tells are said out loud (R45) | `tools/thumb_type.py` - `type_style` in `cases.json` must be a `STYLES` key (`house` = the accepted 2026-08-31 treatment, byte-identical, default until he locks one); `build()` refuses an unknown name and prints `cheap tells (R45, reported not refused)` - glow / heavy_outline / anton_lowercase. Options for him = a SHEET of builds through the compositor the same turn (P36 asked 08-29, delivered 09-01). Whether it LOOKS generic is NOT AUTOMATED - his call |

## What NOT to do, each learned the expensive way

- **Do not hand-tune constants in a loop.** On one thumbnail I tuned `face_h`
  3x, `bg_blur` 3x, `def_c`/`jud_c` 5x - each fix breaking a previous one. If a
  value needs a third adjustment, it should be DERIVED, not typed.
  `references/derivations.md` has the slope method for face brightness.
- **Do not trust gate A.** `flat_g_p90 <= 0.30` is derived from an approved set
  of n=2, and `SANCHEZ_thumbnail_FINAL.jpg` - which SHIPPED - measures 0.4055.
  Report it, do not tune the image to satisfy it.
- **SHIPPED IS NOT GOOD.** Nathan, 2026-08-31: *"The thumbnails we've shipped
  aren't perfect btw, they just sufficed."* Every threshold "derived from the
  approved set" is a FLOOR - the level below which something is definitely
  wrong - never a target. Never argue "the shipped one measures X, so X is fine".
- **Do not Lanczos-upscale a plate.** It smooths, which is what the flatness
  metric measures. Use a HYPIR-restored plate from the library.
- **Do not judge at 1280px.** Judge at 168x94, the size YouTube serves.
- **Do not add a fix that needs another fix.** That is the signal the structure
  is wrong. An overflow clamp added this way broke heads-level on a build that
  had just passed.
- **Do not offer "levels" he cannot see.** -8/-14/-20% background darkening
  measured 4.4/7.5/10.5 code values at feed size; his whole reply was *"I don't
  see levels"*. `check_variants.py` refuses that now; run it before showing.
- **Do not describe a thumbnail you have not looked at.** Twice a subagent's
  report was relayed as if seen and the file did not match (*"You're
  hallucinating like crazy"*). Read the JPEG before saying anything about it.
- **Do not stop on a title-string refusal.** A blocked string is a rewrite
  job (keep the angle, change the words), not a reason to hand back.

## The gates. Prose did not work; these fail the build.

Nathan, 2026-08-31: *"Okay but are you gonna make sure it never happens again"*.

`tools/verify_build.py` runs INSIDE every `thumb_pipeline.py` build and the
exit code carries the verdict (`build()` returns `ok and _ok` since
2026-09-01). It is not a separate command anyone has to remember:

    E  matte softness   hair must matte softer than cloth, transition >= 7.5px
    F  skin chroma      the two faces' drift from their OWN source crops must
                        not differ by more than 2.5
    G  hard rim         rim_mode must be 'none'/'glow' and glow <= 0.12
    I  skin chroma      inside his accepted band - pale is a defect too.
                        The band is READ from config/quality_floor.json at
                        run time, never typed here (a prose number rots; a
                        stale 14.5 sat here against a real floor of 19.1 and
                        that is what 'washed' looks like).
    J  face blowout     no face over MAX_FACE_BLOWOUT paper-white
    K  no hard cut      longest pixel-straight visible matte edge under limit
                        (the MONKEY x=1239 cut is the control)
    L  no bystander     each subject alpha is one island; no second face
                        12-88% behind the judge
    H  no orphans       every checker in tools/ has a caller

Every build also gets a floor stamp (`_build_log.json["floor"]`), the exact
ink mask (`_overlay_mask.png`, `log["ink"]`) and the placed layers
(`_placed_alpha_*.png`, `_placed_rgb_defendant.png`) so the standalone checks
below measure the build, not a guess about it.

Standalone, before he sees anything:

    python tools/verify_thumb.py OUT.jpg                 # A posterisation, C blown, D duplicate face (never waived)
    python tools/check_clutter.py WORKDIR OUT.jpg        # R43 element budget + ink cover vs accepted max 0.226
    python tools/check_variants.py A.jpg B.jpg [C.jpg]   # R42 - only when offering a choice
    python tools/thumbeng/variety.py OUT.jpg             # R39 - report only; its 0.30 fails all five accepted
    python tools/floor_stamp.py check WORKDIR            # R40 - before any publish

`python tools/selftest_all.py` proves the whole apparatus still fails on its
controls - 14 suites, one command. Run it after touching any metric. A gate
validated only on good input is indistinguishable from a gate that always
passes, so every gate has a control that carries the defect.

Two notes on building gates:

- **Gate the cause when the symptom will not measure.** Three pixel metrics
  failed to separate a deliberately hard-rimmed control from the good build
  (Boyd sits against a bright ceiling). G asserts the one setting a hard
  outline can come from instead.
- **Controls are constructed, never old renders.** OFFERUP_v18/v19 geometry
  drifted and the selftest compared different pixels. Synthetic crushed alphas
  and synthetic build logs cannot drift.

**Orphans are a bug, not a tidy-up.** Moving a still-relevant checker to
`scripts/archive/` to quiet gate H is the exact failure it exists to catch.
`spec/NATHAN_RULES.md` registry lists what is WIRED / ORPHAN / STALE / MISSING
right now; the old `verify_set` script is STALE (its bands fail 4/5 accepted
builds) and `verify_build --set` no longer exists - do not cite either.

**When a gate fails: measure the stage, do not turn a constant.** The first
action is to print the failing quantity after every stage of the pass and
name the stage that moved it. A second re-run with a different constant is
the signal to stop and restructure. Measured 2026-09-02 (TORRES, gate F):
three re-runs of `SKIN_SAT_PULL` all failed because the final skin stage drove
both faces to one absolute chroma while F is a parity rule - the two were
jointly unsatisfiable for any constant once the sources sat >2.5 apart. The
fix was structural (one shared lift, `skin_chroma_lift` in the build log).
When two gates share a quantity (I absolute band, F parity), prove them
jointly satisfiable on the floor files, not on the one build that passed.

## The caption is the withheld hook, never the summary (R60, 2026-09-07)

His words on the five 2026-09-06 direct_gen thumbnails: *"some of them read
like transcript summaries instead of high-CTR thumbnail copy"*. Target:
*"What does THAT mean? I need to click."* Not: *"the thumbnail already told
me the story."* Method he set, every thumbnail:

1. Read the transcript span, name the strongest ACTUAL hook (contradiction,
   consequence, money, crazy admission, ultimatum, verified repeat
   behaviour, a specific detail). Not the scorer's money moment by default.
2. Write FIVE candidates, rank them for CTR, pick #1, say why. Show him the
   table (VIDEO | CURRENT | 5 OPTIONS | WINNER | WHY) before touching pixels.
3. 2-5 words, phone-readable, fully supported by the source, nothing
   invented (`JAYWALKING. 6 YEARS.` was rejected: it implies the sentence was
   for jaywalking). `AGAIN?!` only when the repeat is verified.
4. Never: *"Judge Boyd Reacts"*, *"Courtroom Drama"*, *"He Says..."*, *"She
   Explains..."*, *"Defendant Tells Court..."*, *"BIG MISTAKE"*.
5. The caption COMPLEMENTS the title. If the title carries the ultimatum, the
   caption carries the crime (Garcia: title = 30 days or the conviction,
   caption = `WHO TASED YOU?`). His own style example `30 DAYS OR A RECORD?`
   was wrong for that video for exactly this reason.
6. Spellcheck: `python tools/check_caption.py "<CAPTION>" --title "<title>"
   --transcript work/<vid>/<vid>.transcript.json --from S --to E` - refuses
   the filler and profanity, flags a word the hearing never said.

Re-captioning a finished direct_gen JPEG without regenerating the image:

    python tools/thumb_recaption.py out/review/<dir> "WHO *TASED*|YOU?" [--x --y --max-w --wipe X0 Y0 X1 Y1] --apply

`|` breaks the line, `*word*` is the yellow run. It inpaints the old type
(loose ink mask - the generated type can be textured grey, not white; the
BiRefNet subject alpha keeps the shoulder intact; two passes so background
fills from background and the ink that sat on the shirt fills from the
shirt), typesets the house Anton preset in the same column, runs the
direct_gen gates plus `old_type_removed`, and only `--apply` moves the
previous final into `superseded_captions/`. Read the result at 1280 AND zoom
the shoulder seam before showing him: the gates passed a smeared shoulder
twice on 2026-09-07 and only the zoom caught it.

Swapping it onto a scheduled video in Studio (2026-09-07, five times): Studio
opens on his PERSONAL channel - switch to Texas Trial Tracker via the avatar
menu first, or the deep link `/video/<id>/edit` shows "Oops, something went
wrong". Go Content -> click the title -> `find` the thumbnail file input ->
`file_upload` a copy staged under `_upload/` -> Save -> read "Changes saved"
and the new thumb in the row. The auto-mode classifier denied 4 of 9
identical calls; one retry passed each time.

## When the floor moves, everything pending is rebuilt

#157: *"that short was made off the old rules or whatever and should be made
with our new ones"*. A rule change re-opens every rendered-but-unposted
artifact. `floor_stamp.py check` says STALE for anything built under a
different `config/quality_floor.json` / `spec/THUMBNAIL_SPEC.md` (thumbs) or
`config/short_floor.json` (shorts). A missing stamp is STALE too.

**A folder called READY-TO-POST is not a verdict.** 2026-09-03: I offered him a
thumbnail out of `READY-TO-POST/PERKINS/` after passing A/C/D, floor_stamp and
ffprobe. It was byte-identical to
`tools/fixtures/rejected_2026_09_02/PERKINS_thumb.jpg` — one of the five he had
rejected the day before. R51-R55 were written *because* of that rejection and
landed hours AFTER the batch wrote those files; a STATUS.md lists the gates that
existed when it was written, not the ones that exist now.

So, before ANY thumbnail you did not build this session is shown or posted:

    python tools/check_thumb_grade.py CASE OUT.jpg     # R51 envelope + shared plate
    python tools/vs_accepted.py OUT.jpg --label CASE   # then READ the sheet at 100%
    cmp OUT.jpg tools/fixtures/rejected_2026_09_02/CASE_thumb.jpg   # must differ

The `rejected_*` fixture directory is a list of things he said no to. Diffing
against it is one line and is the cheapest catch there is.

## Ours is dark-on-bright, not bright-on-dark

R57, 2026-09-03: *"the faces all washed and white where its hard to really see
their face"*. FOUR of the five he accepted put the BACKGROUND brighter than the
people (negative `separation_dL`); only OFFERUP is positive. A dark plate
makes the subjects the brightest thing in frame, and the LOOK stage then scales
the whole canvas up to hit its luma constant — that is the wash, and no amount
of work on the faces fixes it. The plate is now clamped into the accepted
`background_L` envelope read from `config/quality_floor.json` at run time. If
a build measures `background_L` below that envelope, or `separation_dL`
strongly positive, the plate is the bug, not the skin. Print the live numbers
with `python tools/floor_measure.py --check`; never quote them from here.

## Show him the picture, in the chat

Six messages in one evening were *"Lemme see"* / *"Show me here pls"* / *"I'm
on my phone I can't see the videos"*. Read the JPEG into the conversation
(full and the 168px sidebar sheet from `tools/sidebar_sheet.py`) and say what
to look at. Never a path, never an Explorer window (#60: *"Close them pls"*).
His OLED adds ~40 saturation points the file does not have - measure the file,
he checks on his phone.

## When he states something new

- **Measurable?** Add the gate to `tools/verify_build.py` (build path) or a
  `tools/check_*.py` with `--selftest`, add it to `selftest_all.py` and the
  registry, validate against a known-bad control - same turn.
- **Not measurable?** `spec/NATHAN_RULES.md` with his verbatim words and the
  date, and the CHECK line says NOT AUTOMATED so it is reported out loud.
- **A conflict with the evidence?** Tell him once, record his call, do not
  re-litigate. Current one: he asked to *"exaggerate ... facial reactions"*;
  the niche evidence (`references/niche-evidence.md`) says real specific beats
  win and rage faces underperform.

## Commands

    # iterate without the arrow
    python tools/thumb_pipeline.py OFFERUP --work "D:/Boyd Clips/thumbwork/OFFERUP" \
        --white '"Do you want' --yellow 'a jury trial?"' \
        --kicker "WORST EXCUSE EVER..." --no-arrow --out OUT.jpg

    # measured frame selection, standalone
    python tools/expression.py VIDEO T0 T1 "the headline" --side right

    # libraries
    python tools/library.py list                  # plates WIRED, reactions NOT WIRED
    python tools/library.py seed-boyd             # re-sync the five approved cutouts

    # gates - verify_build runs automatically inside every build
    python tools/verify_thumb.py OUT.jpg
    python tools/check_clutter.py WORKDIR OUT.jpg
    python tools/check_variants.py A.jpg B.jpg
    python tools/floor_stamp.py check WORKDIR
    python tools/selftest_all.py                  # 14 suites, ALL_OK
    python tools/check_rules_refs.py              # registry vs disk, ALL_OK

## Per-case config keys that solve rather than hardcode

`solve_face_h`, `expression_window`, `expression_side`, `judge_head_dy`,
`face_l_bias`, `face_l_target`, `bg_blur`, `def_c`, `jud_c`, `defendant_src`,
`extra` (third element + circle), `solo`. Still hand-typed and honestly so:
`defendant_at` - which person in the tile is the defendant is a fact about the
case, not the image (`references/derivations.md`).

## References

- `references/floor.md` - the five accepted 2026-08-31 builds, their measured
  values, and what this build has that earlier ones did not.
- `references/derivations.md` - derived vs typed fields, the tile-divider
  trap, face-brightness slope, subject edges, source softness.
- `references/niche-evidence.md` - the sourced court-clip niche comparisons
  and the 231-vs-259 result: no image feature predicts views. Case selection
  is the lever (#68: the Soto case nobody else was posting).
- `references/shorts.md` - shorts have their own floor and their own window
  rule; never grade a short against the thumbnail floor.
- `spec/NATHAN_RULES.md` - R1-R49 verbatim with CHECK lines and the registry.
  R48: a short comes out of `tools/short_chain.py` only. R49: a long-form
  opens on its hook ("COMING UP...") before the sting - the cold open and
  the thumbnail draw from the SAME hook moment, so pick it once (the short's
  hook piece) and hand the span to `scripts/build_case_longform.py --coldopen`.
- `docs/verdicts/team_A_verdicts.md` - the ledger; append every verdict.
