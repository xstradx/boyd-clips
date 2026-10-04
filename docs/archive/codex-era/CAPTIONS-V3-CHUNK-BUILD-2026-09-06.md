# Captions V3: caption for meaning, chunk build (2026-09-06)

Nathan's verdict on the word-by-word kinetic captions: the speaker-reset
architecture is right and stays; the states were "too literal and too
hyperactive". This pass changes captions only. Continuity, grading, layout,
centring, the hard speaker boundaries, the one-line rule and the fixed rail
are untouched. Nothing was rendered.

## What changed

### 1. Display-only disfluency cleanup, audited (`captions.clean_disfluencies`)

The audio is never touched. The caption text may omit words that carry no
meaning, and every omission is recorded per source word in the plan
(`caption_audit`: source index, word, time, speaker, kept, reason, note).
Rules run inside one speaker run and never across a speaker change:

| reason | what | example |
|---|---|---|
| `filler` | um, uh, er, mm, hmm | `um` → omitted |
| `repeat` | an immediate exact repetition of 1–3 words; the completed (later) occurrence is kept | `I don't I don't have` → `I don't have` |
| `restart` | a subject pronoun restarting within two words | `I just I don't` → `I just don't` |
| `abandoned_fragment` | at the END of a speaker run only: a mid-sentence tail of 2–6 function words with no content word, ending in a verbal stumble (no / yeah / okay / well / like / so) | `… the knowledge to that I didn't No, no.` → omitted, audit notes the negation inside |

Never omitted: numbers (digits or spelled), names (a capitalised word that is
not sentence-initial and not a common word), negation, admissions, denials,
and a repeated `no` / `yes` / `never` / `not` that opens an answer or follows
a sentence end (that is emphasis: `No, no, I didn't do that.` keeps both).
The cleaner can be switched off (`clean_disfluencies: false`).

Ordering: cleanup → speaker runs → phrase planning → reveal chunks. The QC
gate `DISPLAY_AUDIT` checks that every displayed word maps to its source
word in order and that every omission has one of the four reasons;
`captions_from_kept_words` still checks the SOURCE stream against the kept
words mapped through the shared timeline.

### 2. Chunk build instead of a pop per word (`captions.reveal_chunks`)

A phrase is revealed in 1–3 chunks on its most natural interior boundaries
(pause, punctuation, phrase opener; never a forbidden boundary; at least two
words per chunk). The number of reveals follows the phrase's life on the
rail at about `density_target` (1.5) changes per second, capped at
`max_chunks` (3): a 1.1 s four-word phrase reveals in two steps, a 0.6 s one
in one. Each reveal is one ASS event: earlier chunks white and unmoving, the
new chunk in the active yellow with the single 88 → 105 → 100 % pop over
110 ms. The left anchor is fixed per phrase (pre-centred on the measured
completed width), so nothing already visible moves.

`captions.density` reports visual changes per second (reveals plus clears
that leave the rail empty). QC gate `DENSITY`: ≤ 3 reveals per phrase and
the clip average ≤ `density_max` (2.5).

### 3. Readability of the phrase itself

- A sentence never ends inside a phrase (`THAT. WHY` is impossible;
  abbreviations such as `Mr.` are exempt).
- Dangling ends are forbidden unless the delivery pauses there: articles,
  prepositions, auxiliaries, `I / we / they / he / she`, and `you / it` when
  they are the subject of the next clause (`DID YOU | STOP`, `IF YOU |
  DON'T`) but not as objects (`CAN YOU DO IT | BEFOREHAND?`).
- Verb + particle pairs are never split (`BROUGHT | BACK`).
- A phrase replaced within 0.35 s is a flicker and costs 15 (this is what
  turned `WHY` (0.2 s) into `WHY CAN YOU DO IT` / `BEFOREHAND?`).
- A phrase of pure function words is penalised; target 4 words, 2–6
  typical, hard maximum 7.
- Font 84 px Anton (measured: a five-word phrase of ~25 characters is
  ~950 px, inside the 960 px safe width; at 96 only four words fit). One
  line only; wider phrases split, never wrap or shrink.

## Flores validation (plan `out/short_plans/flores_v2g.json`, no render)

Full printout: `out/short_plans/flores_v2g_captions.txt`
(`python tools/caption_states.py out/short_plans/flores_v2g.json --switch 1 --before 5 --after 15`).

112 kept words → 102 displayed (10 omitted, all in the defendant's run) →
28 one-line phrases, 34 reveals; 56 visual changes over 30.56 s =
**1.83 per second**. All caption QC gates PASS.

The defendant's run, source → display:

```
source : I just [I] don't have no excuses, Judge. I just [I] [don't] [I] don't have the knowledge [to] [that] [I] [didn't] [No,] [no.]
display: I just don't have no excuses, Judge. I just don't have the knowledge
```

How the two sequences Nathan named now render:

```
I JUST I DON'T HAVE            ->  10.38  `I JUST`                  (yellow, pop)
                                   11.18  `I JUST DON'T HAVE`       (I JUST white, DON'T HAVE yellow, pop)
                                   11.46  `NO EXCUSES, JUDGE.`      (one reveal; clears 12.44)
THE KNOWLEDGE TO THAT I /      ->  12.50  `I JUST`                  (his second start; clears 13.54)
DIDN'T NO, NO.                     14.26  `DON'T HAVE`              (the completed "I don't have", restart I omitted)
                                   14.50  `DON'T HAVE THE KNOWLEDGE`
                                   15.58  clear (speaker reset); the trailing "to that I didn't No, no."
                                          is not captioned (audit: abandoned_fragment, negation inside)
                                   16.74  BOYD `HERE'S THE THING.`
```

`I JUST DON'T HAVE THE KNOWLEDGE` as one line measures 1080 px at 84 px, so
it splits on the 1.7 s pause after `just`; the alternative (a smaller font
for one phrase) was rejected earlier as inconsistent sizing.

Boyd's opening, as phrases with their reveal chunks:

```
YOU DON'T DO ANYTHING / ON YOUR PROBATION, / AND ONCE / YOU'RE BROUGHT BACK /
FOR A MOTION | TO REVOKE, / THEN IT'S, / WELL, I CAN DO THIS, / AND I CAN DO THAT. /
WHY CAN YOU DO IT / BEFOREHAND?
```

## Open judgement calls for Nathan

- The abandoned fragment `to that I didn't No, no.` contains "didn't". The
  rule omits it because it is a mid-sentence trailing stumble with no
  proposition; the audit flags the negation so the call is visible. If he
  wants it shown, `clean_disfluencies: false` shows everything, or the
  fragment rule can be narrowed to fragments without negation.
- `AND ONCE` and `THEN IT'S,` stand as short two-word phrases because the
  sentence around them does not fit a line at 84 px in any other split
  that respects the boundary rules.

## Files

- `src/boydclips/captions.py`: `clean_disfluencies`, `map_hard_breaks`,
  `reveal_chunks`, `plan_captions` (cards + display + audit + density),
  `density`, `kinetic_qc` gates `DISPLAY_AUDIT` and `DENSITY`, refined
  boundary rules.
- `src/boydclips/render.py`: `build_rail_ass` emits one event per reveal
  chunk (`new_range`), the chunk yellow with the pop, earlier text plain.
- `src/boydclips/shorts_editor.py`: `caption_cards_for` returns the whole
  caption result; `qc_gates` checks the source stream and runs the kinetic
  QC on the display stream with the audit; `ShortPlan.caption_style`,
  `caption_audit`, `caption_density` recorded in the plan JSON.
- `src/boydclips/pipeline.py` `_short_v2`: records displayed/omitted words,
  reveals and density in the manifest.
- `config/pipeline.yaml` `captions.rail`: font 84, target 4 / 2–6 / hard 7,
  `max_chunks`, `min_chunk_words`, `density_target`, `density_max`,
  `clean_disfluencies`.
- `tools/caption_states.py`: prints the audit, source → display per run,
  phrases with chunks, states around a switch, density, QC.
- Tests: `test_display_cleanup_is_conservative_and_audited`,
  `test_reveal_chunks_follow_density_and_natural_breaks`; the kinetic and
  ASS-structure tests now assert chunk events. 153 pass.
