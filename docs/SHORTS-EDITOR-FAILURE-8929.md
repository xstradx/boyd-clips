# Why the 8929 Short cut failed — the EDL, measured

Case `dAKO7myCd-g:8929` (Andrew Garcia, cadet-tasing sentencing). The render
decoded, the bundle validated, Nathan rejected the cut on 2026-09-16. This is the
edit decision list reconstructed from the manifest's own plan plus the hearing
transcript, and the layer each defect belongs to.

## The cut as rendered

`out/review/2024-03-07_dAKO7myCd-g_8929/short.mp4` — 47.28 s, 4 segments, score
**65/100** (hook **7**/25, clarity 18/20, payoff 20/25, escalation **7**/15,
quote 8/10, visual 5/5).

| short start | short end | source start | source end | beat (role) | speaker | purpose / what it is |
| --- | --- | --- | --- | --- | --- | --- |
| 0.00 | 11.84 | 9175.38 | 9187.22 | hook | Boyd | Open the Short. The plan's own role string is `hook_context_turn_payoff`; the renderer re-labels the first segment "hook". Content: the baby's age, then the son hypothetical. |
| 11.84 | 13.62 | 9187.22 | 9189.00 | setup | defendant | The only reply from the defendant in the cut: "I would be unhappy." |
| 13.62 | 26.42 | 9189.00 | 9201.80 | turn | Boyd | "How unhappy would you be? Very unhappy… how would you think the work environment would be for your son…" |
| 26.42 | 47.28 | 9203.06 | 9223.92 | payoff | Boyd | The verdict: "…that's what you did… you deserve a conviction and I'm going to give you a conviction." |

Interior joins: three, all silence trims (0.00 s, 0.00 s, 1.26 s). The cut is a
**contiguous slice of the hearing**, not a constructed miniature.

## Confirmed defects (observable in the file and the plan)

1. **The first second is procedural.** The opening words are the baby's age and a
   "yes, ma'am". The line the case turns on — "somebody like you … is tasing him?"
   — does not arrive until ~8 s in. Measured: the editor scored the hook **7/25**
   and shipped it.
2. **The cut starts in the middle of the exchange it means to use.** Twelve
   seconds before its first frame the hearing contains the credibility collapse
   ("he's never seen anybody tased… he was just tasing people") — the escalation
   the Producer's own report calls the turn. The cut opens after it.
3. **There is no escalation.** Escalation is computed from speaker alternation
   and the plan has one 1.8 s reply from the defendant → **7/15**. One person
   talks for 44 of 47 seconds.
4. **The payoff beat is 20.9 s (44 % of the Short).** The strongest line
   ("you deserve a conviction and I'm going to give you a conviction") lands at
   ~15 s inside it, and the CTA then occupies the last ~5 s, so the piece
   continues after its best moment.
5. **The ending is the paperwork.** It stops on the conviction being announced,
   not on meaning — the hearing's actual closing lines (anti-bullying course,
   "understand the impact that you have when you bully people") are outside the
   window.
6. **Captions carry the setup.** ~50 caption changes over 47 s is in band, but
   the first three cards ("HE'S FOUR MONTHS OLD." / "HE WAS BORN, YES, MA'AM." /
   "FOUR MONTHS OLD.") are doing the storytelling work for a picture that has
   nothing to show yet.

## Hypothesis (not yet proven)

- The length is a symptom of the accepted plan rather than a rule: the Producer's
  `short_plan` chose one continuous "hook_context_turn_payoff" range, and the
  editor executes that sequence unless it violates a hard gate. Nothing in the
  pipeline asks "is this the strongest 45 seconds, or just the contiguous 45
  seconds that contains the money moment?"

## Which layer failed

Ordered by how much each one contributed:

| layer | verdict |
| --- | --- |
| **hook boundary selection** | primary. The plan's first range begins on the setup half of the money moment; the editor then *labels* that range "hook" (`shorts_editor.py:1983`) and defends it as the approved hook (`producer_alignment`, line 1765-1771). |
| **optimization objective** | primary. Acceptance is the **total** ≥ 55; a 7/25 hook rides through on a 20/25 payoff. There is no per-dimension floor on the hook and no rule that a weak hook must be re-opened later or teased. |
| **candidate discovery / escalation sourcing** | contributing. The escalation lives *before* the chosen window; nothing searches outward for a stronger opening beat. |
| **ending selection** | contributing. The payoff beat runs to the end of the exchange, so the CTA lands over the weakest part of it. |
| **teaser escape hatch** | contributing. `hook_teaser_below: 14` exists for exactly this case (hook 7 < 14) but the Producer-plan path bypasses the heuristic search where the teaser is built. |
| captions | minor. Density is fine; the cards expose a weak opening rather than causing it. |
| pacing / dead air | not a factor. Silences are already trimmed; the piece is wall-to-wall speech. |

**The mental model the editor is missing:** a Short is a constructed mini-story,
not a shortened section of a hearing. Its first seconds must create the question,
each beat must raise tension or reveal something, and context arrives only when
the viewer needs it. `shorts_editor.py` currently optimises for *a good payoff
inside one contiguous exchange*, which is why the failure is invisible to its own
score: 65/100 passed a cut the viewer rejected.

## What was NOT changed

No editor code was modified. The next evidence to weight is Nathan's own edit of
this hearing (the source pack is in `out/editpacks/2024-03-07_dAKO7myCd-g_8929/`),
and the comparison of his edit against this one is what should drive the editor
change.
