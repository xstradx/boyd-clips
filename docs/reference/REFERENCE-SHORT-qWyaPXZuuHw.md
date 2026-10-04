# Reference Short analysed — `qWyaPXZuuHw` (Judgment Lane)

Supplied by Nathan on 2026-09-17 as a **good** Short and a taste reference.
Fetched and inspected on this machine (no paid services, nothing published).
Everything below is measured from the file, not from the title or metadata.

## What was inspected

| | |
| --- | --- |
| video | https://www.youtube.com/shorts/qWyaPXZuuHw |
| title / channel | "Defendant Sentenced After ASSAULTING Woman Who Bailed Him Out!" — Judgment Lane |
| file | `.unlazy/reference-short-qWyaPXZuuHw/ref.mp4` (AV1, 360x640, 30 fps, 121.79 s) |
| captions | YouTube auto captions (`ref.en.vtt`), cleaned into a word stream |
| public counts at fetch | 710,586 views, 46,507 likes, uploaded 2026-04-12 |

## Measured structure

| metric | value |
| --- | --- |
| total duration | **121.8 s** (a 2-minute Short, not 45-60 s) |
| hard cuts | **0** until 121.6 s — the whole piece is one continuous courtroom feed |
| layout | fixed 50/50 stacked tiles, judge on top, defendant below |
| burned-in captions | **none** (the captions on YouTube are auto-generated, not part of the picture) |
| narration | ~24 words, starting at 4.6 s and finishing by 11 s |
| graphics | one thick red arrow drawn over the judge's tile during the narration (~5-10 s); a question card ("WHEN SOMEONE REOFFENDS THIS QUICKLY, IS THE OUTCOME JUSTIFIED?") held from ~114 s to the last frame |
| silences > 0.6 s | **two** in 122 s (108.1 s, 0.82 s; the final 0.99 s) |
| caption changes | ~1 per second (1.07/s over the file) |

## The edit grammar, in order

| time | what happens |
| --- | --- |
| 0.00-4.6 | **Hook = the judge's own accusation, verbatim, from a later moment:** "And she picks you up and brings you back home, and then you beat her up. So, what is wrong with you?" No preamble, no case name, no docket. |
| 4.6-11.1 | **Narration states the stakes in one sentence:** "When this defendant assaulted the woman who helped him get out of custody, the judge reviewed the police report and found no reason to go easy on him." A red arrow points at the judge while she speaks. |
| 11.1-114 | **The hearing itself, in its own order** — the counts, the plea and the agreed punishment range, the defendant, the judge's examination, the sentence. Nothing is re-ordered or replayed. |
| 114-123 | **Ending = the judge's moral close** ("until you figure out why you feel the need to put your hands on people in anger, you should not be in anybody's relationship") with the rhetorical question card held to the last frame. No CTA, no channel branding, no end card. |

## Why it works (editorial, not stylistic)

1. **It opens on the emotional peak, in the judge's own voice.** The first words are
   the accusation. Curiosity is created by a question the viewer cannot answer
   ("what is wrong with you?") — nothing has to be explained first.
2. **Context is one sentence, and it is about stakes, not procedure.** 24 words:
   who he is to her, what he did, what the judge concluded. It never lists counts,
   dates or statutes before the audience cares.
3. **It withholds the outcome through the middle.** The narration says the judge
   "found no reason to go easy on him"; the actual sentence arrives at the end.
4. **Continuity is the engagement device.** Zero cuts means nothing is
   re-ordered, so every line lands in the room's real time; the audience is
   watching a hearing, not a montage.
5. **Graphics do the pointing, not more cuts.** One arrow during the exposition,
   one question card at the end. Both direct attention; neither replaces footage.
6. **It ends on meaning, not on the paperwork.** The last words are the judge's
   thesis about the man, not a sentence read off a sheet.
7. **No dead air survives.** Two sub-second gaps in two minutes.

## What does NOT transfer

- The 2-minute runtime. Texas Trial Tracker's Shorts are 45-55 s; the *structure*
  transfers, the length does not.
- The narration track. The project has no approved narrator voice asset
  (`docs/archive/codex-era/NARRATOR-ROUTE-BRIEF-2026-09-06.md`), so the same job must be done by
  selecting a stronger opening line or a short on-screen card.
- The near-360p picture. It performs anyway — support for the claim that grammar
  beats resolution, not a licence to lower our encode targets.

## Evidence on disk

- `ref.mp4`, `ref.en.vtt`, `reference_words.json`, `reference_transcript_clean.txt`
- `frames/`: `frame_0.png` … `frame_121.5.png`, `opening_strip.png`, `boundary_strip.png`,
  `frame_8_big.png` (the red arrow), `contact.jpg`
- scripts: `parse_vtt.py`, `clean_transcript.py`, `find_annotation.py`
