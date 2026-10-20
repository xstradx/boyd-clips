# Banger finder misses vs Facebook rival reels (2026-10-07)

Inputs: `data/fb_rivals/trace_2026-10-07.json` (32 reels: 9 caught, 10 finder_missed, 13 not_analyzed),
`data/fb_rivals/reels.json`, `work/<id>/<id>.transcript.json`, `work/<id>/bangers.json`, `work/<id>/scored.json`,
finder `banger-finder-2026-10-05-v5` (`src/boydclips/banger_finder.py`). No repo code was changed.

View counts are only meaningful against the page's own baseline (from reels.json):
Justice Record median 7.8K (max 31K), courtroom uncut median 19K, Law Justice median 22K, Courtroom Reports median 5.5K.
8 of the 10 misses are Justice Record reels from three streams from late September. That page appears to clip recent
streams wholesale rather than picking the best moments, so its low numbers say little about a moment.

## Coverage check (were the moments actually read?)

- oA94a0pW5yI and d4mMB89SK6U are mixed docket and jury-trial streams. The finder therefore ran only on the non-jury
  hearing spans (11 and 8 windows). All the missed moments fall inside a hearing span that was read:
  - oA94a0pW5yI hearings: 952-1662 plea (theft, deferred), 1689-2477 sentencing (repeat felony DWI),
    2646-3175 plea (injury to a child), 3480+ jury trial (skipped).
  - d4mMB89SK6U: 100-767 plea (harassment of a public servant).
  The "finder_missed" label is therefore correct. These are judgment misses, not coverage holes.
- **The oA94a0pW5yI cluster is mostly one case.** There are 6 reels on this stream, not 7. Four of them
  (1743, 2034, 2115 and 2345 s; 31K + 21K + 6.7K + 5K = 64K views) come from one 13-minute hearing at 1689-2477,
  a repeat felony DWI sentencing. The other two are separate hearings: 1263 s is the theft plea and 2737 s is the
  injury-to-a-child plea.
- nu13XEjoRCE 9406 s is not a case-level miss. Two moments in the same hearing (8023-9718, the hidden voice recorder
  and the threat about immigration status) were already found: 9213 s (6, what_they_did) and 9566 s (6, reversal).
  That case is eligible. The rival simply clipped the defendant's statement in between.

## Per moment

### Misses

| # | Reel (views, page) | Stream @ s | What it is | Why it got views | Most likely rejecting rule | Worth catching? |
|---|---|---|---|---|---|---|
| 1 | "Six Years Wasn't The Answer" (31K, JR, 4x page median) | oA94a0pW5yI 2034-2089 | Repeat DWI (the lawyer says it is his 4th). The State opposes probation and wants 6 years in prison. Boyd refuses: "6 years prison you'll probably be out in two or three years... and go back to drinking... I don't like pushing the can down the road." | The judge overrules the prosecutor and gives a common-sense reason a stranger can agree or argue with. The title frames it as a twist. | Test 2 (Boyd's lines alone tell the story) and test 1 (the defendant only says "Yes"). It is not a boyd_lecture because it is reasoning, not a harsh call-out. It is not read as a reversal because the expectation (prison) was set by the State, not by "they or their lawyer". The lawyer's long pitch before it also matches "lawyers doing all the talking". | **YES**, the best miss in the set. |
| 2 | "Ten Years Suspended" (21K, JR) | oA94a0pW5yI 2115-2164 | Same hearing, the payoff: "you are going to go into custody today", then drug court or SAFP, then 10 years probated. Includes a light moment ("You have both. Okay, great. Yay."). | The ruling itself: custody today, but no prison. | Test 4 ("a sentence number alone is never a banger") plus test 2. | Yes, as part of #1 (one span). |
| 3 | "Judge Says He Won't Leave" (6.7K, JR) | oA94a0pW5yI 1743-1797 | Same hearing, the setup: "you were upset because they cut you off at the bar... You don't remember it?", then the State asks for 6 years, then "It's clear to the court you have an alcohol problem. Either way you're not going to be leaving court today." | A cut-off-at-the-bar detail plus "not leaving today". The title is misleading. | Test 1 (the defendant's answers are not captioned) and test 2. Read alone, it is the State's ask with no payoff. | Only as part of #1. Below the page median. |
| 4 | "The Judge Takes A Chance" (5K, JR) | oA94a0pW5yI 2345-2387 | Same hearing, the closing: "This is the court taking a chance on you... you could have easily killed someone and you've been to prison before", then the State corrects her ("you never been to prison"), then "You dress better than some attorneys." | A warm and stern close. | Plea formalities (it starts with the appeal and firearms admonishments) plus the generic-advice exclusion ("one day at a time"). | No on its own. 5K is below the page median. |
| 5 | "Family Violence Changes Everything" (8.9K, JR) | oA94a0pW5yI 2737-2902 | Pure plea admonishments for injury to a child, elderly or disabled person (no contest, deferred, affirmative family-violence finding). No reaction, no exchange. Sentencing was reset 3 weeks. | Only the title and the serious charge. The content is boilerplate. | NEVER list: "plea formalities" and "serious charge read with no reaction". Correct reject. | **NO.** Keep it rejected. It proves Justice Record views are driven by the title. |
| 6 | "Judge Digs Into Her Past" (1.4K, JR) | oA94a0pW5yI 1263-1627 | Theft plea. Boyd asks about a tattoo, CPS, drugs, her sister's kids and "why do you continue to steal", then refers her to drug court and the Esperanza (trafficking) court and promises early termination if she finishes mechanic school. | It barely got any. The defendant's answers are inaudible or uncaptioned. | Garbled captions plus test 1 (only Boyd's questions are captioned, so there is no answer to hit). Correct reject on this transcript. | NO. |
| 7 | "Defendant Blames Police For Escalation" (1.4K, JR) | d4mMB89SK6U 484-530 | Mental-health call that "escalated because one of these officers..." Boyd moves on to the conditions. | Low. | Test 1 (one half-line, no catch) and lawyers doing the talking. | NO. |
| 8 | "Judge Calms Down Terrified Defendant" (1.0K, JR) | d4mMB89SK6U 459-504 | "No need to be afraid... I'm going to give it to you." A kind moment, then the deal is granted. | Low. | Test 1 and test 4. Boyd follows the plea. | NO. |
| 9 | "Courtroom emotional" (16K, courtroom uncut, below its 19K median) | nu13XEjoRCE 9406-9437 | The defendant (voice recorder hidden behind a friend's headboard) gives a sworn statement: "that was not a threat to his immigration status... a comment I made out of fear". The rival overlaid a fake "a mother's worst nightmare" caption. | Emotional framing that the rival added. | The defendant's lone statement has no back-and-forth (test 1). The same case is already caught at 9213 and 9566. | No as a separate moment. The case is already eligible. |
| 10 | "Judge Blasts Mental Health Funding" (3.7K, JR) | 5C7tH8UVWPk 3732-3775 | A homeless arson defendant is kept in custody for a DDRF evaluation that is not available until January 2027. Boyd: "nobody has any money for mental health unless it's election time." | A system or political aside. | A deliberate negative (commentary on the system, not aimed at the person). Correct reject. | **NO. Keep it negative.** 3.7K is half the page median on a page that posts everything. |

### Borderline catches (score 5-6), for contrast

| Reel (views) | Stream @ s | Finder | Note |
|---|---|---|---|
| "Destroyed His Ego In 30 Seconds" (83K, courtroom uncut, 4x median) | ucEysyE4EuY 6253 | 6 boyd_lecture | "Do you like your hair? ... in prison they cut your hair off." This is the 2nd most-viewed reel in the whole set, yet it scored only 6. The prompt says a sharp boyd_lecture is top tier, but this personal and quotable line still landed at the bottom of the passing range. **A calibration miss: it should be 8.** |
| "You can't own a goldfish!" (18K, LJ, below median) | V6Rl8aveN-c 2921-3051 | 6 boyd_lecture (found at 3038) | The hook "not a single pet, not even a goldfish" is said *while reading conditions*, and the prompt says "reading conditions... is NOT a lecture". The finder only found the later off-record "Animals are helpless" part. |
| "Judge Catches Her Dodging Questions" (11K, JR) | 5C7tH8UVWPk 5833 | 6 caught_lie | "If you're going to be dishonest with me... 'at parties' doesn't answer my question." Correct flavour. A 6-7 is fair. |
| "Judge Gives Aunt A Reality Check" (10K, JR) | 9TQcWf_XA_Q 1891 | 6 boyd_lecture | The aunt answers with her nephew's backstory (family who speak). Fair at 6-7. |
| "Arrogant Woman's Attitude Vanished" (8.6K, Courtroom Reports, a 1090 s compilation) | eq0SEC3rUak 7863 | 5 argues_back | "Two choices, no third choice." A compilation reel, so its views say little about this one moment. 5 is fine. |

## Patterns

1. **Boyd overrules one side and says why (judge-vs-prosecutor).** Moments #1-#3. This is the only real, high-value
   miss pattern: 52K views across two reels of one hearing. The structure is a stated ask (the State wants N years
   in prison, or the defense wants probation), then Boyd going another way, then her plain-language reason. The
   defendant barely speaks, so tests 1-2 kill it. The current "reversal" flavour only counts an expectation held by
   "they or their lawyer", so a prosecutor's ask being refused does not register as the turn.
2. **A punchline inside conditions or a warning.** "Not even a goldfish", and "do you like your hair". This is caught
   but under-scored. The "reading conditions is NOT a lecture" clause pulls these down even when the line is the most
   quotable thing in the hearing.
3. **A defendant's lone emotional statement.** #9. The case is already covered, so no change is needed.
4. **Title-only reels (plea boilerplate, kindness, system asides).** #5-#8 and #10. Their views come from titles or
   from the page's reach. **Do not chase these.** Several are exactly the known negatives (plea formalities, system
   commentary).

What did *not* show up as a pattern: "family violence context" (#5 is pure boilerplate) and "defendant refuses to
leave" (#3's title is misleading, since Boyd says *he* won't leave because he is going into custody).

## Proposed PROMPT revision (minimal)

Four edits. Everything else stays as it is.

**(a) reversal: add the overruled ask.** Replace the reversal bullet with:

```
- reversal: an expectation set on camera is overturned on camera - they or
  their lawyer expect to go home, be reinstated or get probation, and Boyd
  orders custody, revokes or sends them away (or the reverse). It also counts
  when the prosecutor or the defense asks for something specific (N years in
  prison, probation, release) and Boyd openly goes another way and says why in
  plain words aimed at this person ("6 years prison, you'll be out in two or
  three years and back to drinking - I don't like pushing the can down the
  road"). The ask and her answer must both be on camera. Her reason must be
  about this person, not about the system, funding, politics or the docket. A
  sentence that simply follows the plea deal is not a reversal.
```

**(b) boyd_lecture: a punchline inside conditions counts.** Append to the end of the boyd_lecture bullet, after
"is NOT a lecture.":

```
  But a condition or warning turned into a quotable personal punchline IS one
  ("not a single pet, not even a goldfish"; "do you like your hair? in prison
  they cut it off").
```

**(c) NEVER list: guard against the widened rules.** Append to the NEVER paragraph:

```
Boyd's comments on the system (funding, politics, the jail, backlogs) rather
than at the person; Boyd kindly granting the deal she was asked for.
```

**(d) Score guidance.** Replace the score bullet's sentence after "top tier." with:

```
  A sharp, personal, quotable boyd_lecture line is 7+. A reversal where the
  only reaction is Boyd's own reasoning (the person barely speaks) is 6; 7+
  needs the person or family reacting or a line strangers would quote.
  8+ = post it today; below 5 don't return it.
```

Why (d) matters: the pipeline's min_score is 5, so a 6 makes the Laura hearing eligible. Meanwhile the proof's
FALSE_SCORE is 7, so even if the widened reversal clause brushes against a negative at 6, the proof still passes.

### Risk check against the known negatives

| Negative | Risk after the edit | Why |
|---|---|---|
| Late-lawyer reset (aI8GLUUI05Q) | none | There is no ask and no ruling. |
| Escobar paperwork mix-up | none | Already on the NEVER list. There is no ruling. |
| Probation report read aloud (h0UH9b8ymco 6613-6700) | **low-medium** | Under the widened reversal, the model may start the span at the *expectation* and set start_quote before 6700, so it overlaps the dud. Watch this in the proof run. If it trips, add "start_quote = where the ask is made, not the report" to the reversal start_quote instruction. |
| Mental-health funding aside (5C7tH8UVWPk 3732-3775) | **medium** | At 3601-3745 the State recommends deferred adjudication and Boyd keeps him in custody for DDRF. Read literally, that is "the reverse" of an ask. Edits (c) and (d) should hold it at 6 or below, which passes because FALSE_SCORE is 7. If the proof flags it at 7+, narrow the dud span to the aside itself (about 3755-3775). Do **not** drop the negative. |
| Routine plea admonishments | none, if anything lower | Edit (a) adds "a sentence that simply follows the plea deal is not a reversal". Edit (c) adds "kindly granting the deal". |

### Positives to add to `tools/prove_banger_finder.py` POSITIVES

```python
# Facebook rival reels 2026-10-07 (data/fb_rivals/miss_analysis_2026-10-07.md)
("Overrules State: six years wasn't the answer (31k+21k)", "oA94a0pW5yI", 2030, 150),  # target 1970-2180
("Lecture: do you like your hair (83k)", "ucEysyE4EuY", 6253, 60),                    # caught at 6, lock it in
("Lecture: not even a goldfish", "V6Rl8aveN-c", 2960, 120),                          # optional; hook in conditions
```

Notes:
- The prove script scans t±720 s (1310-2750 here). That covers the end of the theft plea, the whole Laura hearing,
  and the start of the injury-to-a-child plea. The jury trial does not start until 3480, so no jury audio is read.
- Do not add #5-#10 or the theft or harassment pleas.
- Optional negative: ("Plea admonishments, injury to a child", "oA94a0pW5yI", 2737, 2902, 2640, 3180). This is a
  rival-clipped (8.9K) boilerplate plea and would catch over-reach from the "serious charge" angle.

## Other observations

- The new `rival_min_views: 5000` fallback (pipeline.py, added today) would admit #5 (8.9K, pure plea boilerplate)
  as "rival_proven". Justice Record's median is 7.8K, so 5K is below that page's own baseline. Consider making the
  threshold relative to each page (for example ≥1.5x the page median) or requiring a finder score ≥3 near the span.
  With a 1.5x-median rule, the Justice Record bar is 11.7K: #1 (31K) and #2 (21K) pass, while #3-#5 (6.7K, 5K, 8.9K)
  and #10 do not.
- Without the Pedro Laura hearing, the oA94a0pW5yI stream has no usable banger. The hearing is one coherent case (a
  repeat DWI, the State asks for prison, Boyd gives custody plus drug court or SAFP plus 10 years probated, then a
  mistaken "you've been to prison" that the State corrects, then "you dress better than some attorneys"). It is a
  decent long-form candidate even though no single exchange passes test 1.
