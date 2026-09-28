# Story ledger — reconciliation report

Generated 2026-09-17T00:54:35+00:00 by `python tools/story_ledger.py report`.

Internal record. Defendant names come from public court records and are
identifiers here only — they never appear in titles or thumbnail text.

## Counts

- stories: **51**
- hearings/sources mapped: **47**
- artifacts recorded: **245**
- stories with a long-form: **49**
- stories with a Short: **48**
- stories with both: **48**
- stories with an APPROVED artifact: **1**
- stories with a REJECTED / NEEDS_USER_REEDIT artifact: **1**
- stories recorded as PUBLISHED: **5**
- stories blocked from selection: **8**

## Artifact editorial states

| editorial status | artifacts |
| --- | --- |
| UNREVIEWED | 181 |
| SUPERSEDED | 62 |
| NEEDS_USER_REEDIT | 1 |
| APPROVED | 1 |

## Stories with more than one source (grouped hearings)

| story | sources | windows |
| --- | --- | --- |
| `cause:2023cr10327` | 2 | dAKO7myCd-g:8340,dAKO7myCd-g:8929 |
| `cause:2026cr00002360` | 2 | IDGfe1rPUQo:5538,IDGfe1rPUQo:8988 |
| `cause:2026cr005509` | 2 | Ybf6tkzq0b8:0,Ybf6tkzq0b8:4669 |
| `cause:2026cr4388` | 2 | XCNZrVkpzNo:8355,XCNZrVkpzNo:8355 |

## Stories by review state

| review state | stories |
| --- | --- |
| UNREVIEWED | 45 |
| APPROVED | 3 |
| REJECTED | 2 |
| NEEDS_USER_REEDIT | 1 |

## Stories by publication state

| publication | stories |
| --- | --- |
| NONE | 45 |
| PUBLISHED | 5 |
| UNKNOWN | 1 |

## Uncertain — needs a human

| story | label | why uncertain |
| --- | --- | --- |
| `archive:monkey` | MONKEY | confidence NEEDS_REVIEW |
| `archive:spider-monkey` | published 2026-08-27: Spider Monkey | confidence NEEDS_REVIEW |
| `archive:teen-shot-his-friend-in-the-face` | published 2026-08-11: Teen Shot His Friend In The Face | confidence NEEDS_REVIEW |

## dAKO7myCd-g reconciled

- One story: cause **2023 CR 10327**, docket `dAKO7myCd-g` (2024-03-07),
  defendant Andrew Garcia — the cadet-tasing sentencing.
- Three scored rows for it: `8320` (score 88, Producer verdict HOLD - window ended
  mid-answer), `8340` (score 94, rendered 2026-09-06: long-form 1163.6 s + Short
  52.8 s, never approved or published) and `8929` (score 91, rendered 2026-09-16:
  long-form 561.5 s + Short 47.3 s).
- Why selection missed it: the store keys work by case (`video:start`), the 8929 row
  had `cause_number = unknown`, and the old guard could only match an exact case key
  or an exact cause number. A re-scored row of the same hearing looked brand new.
- Current status: long-form technical state VALID for both renders, no editorial
  verdict recorded; the 8929 **Short is editorially REJECTED / NEEDS_USER_REEDIT**
  (user, 2026-09-16). The story is blocked from selection until the user's own edit
  exists; a revisit needs an explicit reason recorded through the ledger.
- Prior work that also belongs to this story: a Producer Brain floor review
  (`docs/producer_brain_v1/batch_2/garcia_officer_sentencing/`), thumbnail
  art-direction briefs and direct-gen ORIGINALs under `D:/Boyd Clips/thumbwork/` and
  `D:/Boyd Clips/ORIGINAL-ASSETS-2026-09-07/GARCIA/`.

## Uncertain / needs review

A story that exists only by surname resemblance is never merged automatically: see
`StoryLedger.match`, which returns POSSIBLE_MATCH and blocks unattended selection
until a human settles identity. The same-surname trap is live in this project:
`GARCIA_J` (Javier Garcia, 2026 CR4388, source XCNZrVkpzNo) is a different story
from Andrew Garcia on dAKO7myCd-g.

## How to ask the question

```
python tools/story_ledger.py preflight dAKO7myCd-g:8929
python tools/story_ledger.py stories --with-packages
```

The pipeline prints the same block before it touches a candidate, and unattended
selection refuses a story that already has a package unless the ledger carries an
explicit revisit reason.
