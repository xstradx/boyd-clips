# How we edit (draft for Nathan to OK)
One page. If this page and an older file disagree, this page wins once Nathan says yes.

## The one test
A stranger on a phone, with sound, can say in one sentence **who is in trouble, why, and what happened**, and wants to see the end.

## A Short, start to finish (example: the fire-extinguisher hearing)
1. **Second 1 is the strongest line, with the person in trouble on screen.**
   Not "She doesn't want you" (recap). Yes: *"Don't give me attitude, because I don't have to follow this agreement. You can go to trial."*
2. **Say who and what in 3 seconds, only if the line doesn't.** One small line at the top: *"She ended it. He came back with a fire extinguisher."* One tag per person, once: *THE DEFENDANT, 23*.
3. **Keep the back-and-forth, and keep what each reply answers.** If she says *"there's no such thing as 'she won't let me leave'"*, his *"she never let me"* stays in.
4. **End on the outcome.** Her voice plus a card: *1 YEAR STATE JAIL, SUSPENDED · 3 YEARS PROBATION · NO CONTACT*. No "come back tomorrow".
5. **Length:** whatever the story needs (usually 30–60 s).

## How it looks
- **Layout:** judge on top (880 px), thin divider, the room on the bottom (1032 px). Frame the bottom for what's being reacted to (him *and* his lawyer, the deputy walking up, the family), not one face blown up. Don't zoom past ~2.5×. A slow push-in on the key line is fine.
- **Captions:** each card is a whole phrase you can read in one glance: *"I don't have to / follow this agreement"*, not *"SPRAYING THE"*.
  - **Font (round 4, Dec 8 — Nathan: "the words placing and font looks like ai slop"):** Fira Sans Extra Condensed SemiBold, white, sentence case with normal punctuation, NO key-word highlight, no outline blob, no pop-in, one fixed size. Matched to the 5.3M-view Judging Judges Short and the 2.1M Court Tapes long-form (frames in `caption_refs_2026-12-08`).
  - **Placement:** Short = ONE line (2–5 words) centred on the seam between the tiles on a dark box; long = 1–2 lines (≤ 9 words) in the black band under the panels, top edge fixed. Never on a face (the card moves only if a face is there).
  - (Old: Barlow ExtraBold + yellow key word, floating 2-line blocks that changed size — retired as the "AI caption" look.)
- **Extras:** one role tag each, an outcome card, and at most one circle or arrow when it's unclear who's being talked about. No sound effects or music under the court audio.
- **Sound:** clean joins (already good), no clipped yells, loud enough (−14 LUFS).

## A long-form (example: the meth hit, 97k)
1. **0–3 s:** a consequence line: *"This is why you're going into custody. You are extremely high today."*
2. **Round 4 (Dec 8): no sting, no TTS narration, no case card.** Hard cut from the cold open into the hearing; the context comes as one small silent lower-third over the live hearing for ~4.5 s (plan `long.context` {main, sub}, else built from the case-card rows). Facts checked. (Old: ≤ 1 s sting + narration + case card — Nathan: "sounds like ai".)
3. **Then the hearing,** mostly raw. Tiles filling the frame, lower thirds once, 2-line captions at the bottom.
4. **Outcome card, chapters,** a title that names the person, the act and the twist, and a thumbnail with Boyd's real reaction plus the person (≤ 3 words, nothing on faces).
5. **5–10 min** unless the story keeps going (the dealer hit ran 16 min).

## What blocks a video (only these)
Kids, minors' names, cause numbers, uncensored profanity in text, already posted, captions that aren't the words, broken files, true peak over −1 dB, and a fact that's wrong.
Everything else (face sharpness, exact caption timing, who's on top) is a note for the reviewer, not a wall.

## Review
- **One** stranger-test review that watches *and listens* to the phone-size video, **one** fix, then it goes to Nathan or gets dropped.
- **Facebook:** the same file plus a one-line context post. Make sure the captions and outcome card aren't hidden by Facebook's buttons.

Pictures: `mocks/THIS_IS_THE_BAR.jpg`, `mocks/fireext_BEFORE_AFTER.jpg`, `mocks/captions_OPTIONS.jpg`, `mocks/handcuff_FRAMING_BEFORE_AFTER.jpg`, `mocks/longform_BEFORE_AFTER.jpg`.

## Caption placement (Nathan, Dec 7)
Never put captions over a face. Layouts change shot to shot (judge on top or bottom, different Zoom tiles, faces in different spots), so placement is decided per shot, not fixed:
- Detect the face boxes for every shot, and keep the caption out of them with some padding, including the face being reacted to.
- Pick the clearest band (usually the seam between the judge and the room, or below the room), and stay inside the Shorts and Reels safe zones so the platform buttons don't cover it.
- If no band is clear, shrink the caption or move it to the other band. Never cover a face.
- The reviewer checks every caption frame for overlap with a face and flags any hit.
