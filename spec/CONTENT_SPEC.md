> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

# CONTENT SPEC — Boyd Clips

**Subordinate to `spec/SPEC.md`** (and to `spec/SAFETY_RULES.md` on safety).
This file keeps only what SPEC does not already say: the daily unit, the
manifest, and the profanity mechanics. Where it once restated SPEC it now points
there, so there is one rule per topic.

**Spec version: 1.1.0** (stamped into every clip's manifest by
`config.SPEC_VERSION`). Text consolidated 2026-10-04; the format the code
produces did not change. The previous text, with the September Short planners,
the kinetic-caption notes and the old hard-reject list, is
`docs/archive/CONTENT_SPEC-before-2026-10-04.md` and binds nothing.

---

## 1. The daily unit

One case produces **one publishable pair**:

| Piece | What it is | Where it goes |
|---|---|---|
| **Long-form** | The case, stripped-back look (SPEC §4, `tools/clean_cut.py`); story decides length, up to 20 min | YouTube (primary) |
| **Short** | A vertical hook cut from inside that case; no set length (SPEC §4) | Shorts, then Facebook Reels |

The Short routes viewers to the long-form. It ends on "FULL VIDEO OUT NOW"
(SPEC §4), its Related video is set to the long-form, and its description
carries the long-form URL. **The long-form publishes first**: since 2026-10-14
there is one post daily at 10:00 AM Central, the long-form, then its Short the
next day (SPEC §6; memory `boyd-posting-schedule`), so the Short can point at a
live long-form.

---

## 2. Long-form

`spec/SPEC.md` §4 governs, and the `tools/clean_cut.py` docstring is the
renderer contract (`spec/HOUSE_EDIT.md` is the pre-2026-10-14 route). Pauses and
dead air: `spec/SPEC.md` §4 governs. Never cut mid-sentence; never reorder
speech (SAFETY_RULES R5) - the cold open previews one line and the hearing then
plays in order.

---

## 3. Short

`spec/SPEC.md` §4 governs: hook first, one continuous stretch first, no set
length (YouTube's 3-minute cap is the only limit), defendant on top and Boyd on
the bottom by face recognition, 2-4 word karaoke captions with the current word
red, "FULL VIDEO OUT NOW" at the end.

---

## 4. Captions (every surface)

- **Verbatim.** Auto-caption errors are corrected against what was actually
  said; never improved, paraphrased or punched up. A guess that cannot be
  justified is "[inaudible]".
- Long-form captions: faster-whisper large-v3 with case context, every line read
  against the case file before render (spec/HOUSE_EDIT.md; memory
  `boyd-captions-quality`). Short captions: large-v3 word timings
  (`output.short.align_model`).
- Profanity censored (section 6). Names: see spec/HOUSE_EDIT.md "Names".

---

## 5. Titles

A title is a factual claim the clip itself proves (SAFETY_RULES R6). How titles
are written - plain words, lead with the person and what happened, never open
with Judge Boyd, no defendant names, three angles for Test & Compare - is SPEC
§5 and NATHAN_RULES R14 / R61-R65.

---

## 6. Profanity — audio uncensored, text always censored

Nathan, 2026-08-13: *"leave the sound in but always cencor it in the text pls."*
Mild words (ass, damn, hell, piss) stay uncensored - Nathan 2026-09-28: *"Leave
them"*.

**Audio ships as recorded.** Bleeping testimony edits what a witness actually
said, and primary-source fidelity is this channel's entire claim.

**Every text surface is censored** - burned-in captions, SRT/VTT sidecars,
titles, descriptions, thumbnails, on-screen cards, chapter names, and the shot
lists and dossiers in this repo. Text is what gets indexed, thumbnailed and read
out of context.

Code: `src/boydclips/censor.py` (`scripts/censor.py` is the command-line entry
point):

```python
from censor import censor, has_profanity
caption = censor(line)     # "I shouldn't have f***ing told him anything"
```

Style is first letter, asterisks, trailing letters - `f***ing`. Never delete the
word and never paraphrase it.

A quote in our own notes may have been sanitised at write time and is not
evidence of what was said. Check the transcript before trusting a quote from our
own documents.

---

## 7. Manifest

Every rendered clip writes `manifest.json` beside it: spec version, source video
ID, exact source timestamps, transcript excerpt, the scoring breakdown, the
safety determination with reasoning, the model and prompt versions used, and the
generated title/description. If a clip is ever challenged, this reconstructs in
one step what was published, from where, and why (SAFETY_RULES R7).
