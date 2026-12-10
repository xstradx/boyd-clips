# How we edit (draft for Nathan to OK)
One page. If this page and an older file disagree, this page wins once Nathan says yes.

## Round 8 (Dec 8 2026, late night CT): the craft playbook is the default
Source of the numbers: `docs/SHORTS_PLAYBOOK.md` (28 measured hits). Code: `rebuild/craft.py` (used by every build, nightly included).
Where this block disagrees with older lines lower on the page, this block wins.
- **Short layout:** two panels touching (judge top 900 px, room bottom 1020 px), filling the whole frame, no dead band. Faces big:
  judge ~3.0-3.45x, room ~4.2-4.8x (720p source, lanczos + light sharpen). The room panel follows whoever talks; on the line that lands it punches in on the person it lands on.
- **Pacing:** something visible changes every 3-8 s (hard cap 6 s Short / 7.5 s long): a cut on a real pause, or a punch-in level change on the speaker. Never a zoom move or wobble. Cuts land in the quietest 70 ms+ gap between words.
- **Hook line:** one small line at the top in the first second (`short.hook_text` in the plan), our own words, never a name, cause number or "guilty". It clears at the first cut.
- **Payoff:** the sentence ("three years") lands at 55-85% of a Short. Hold her reaction on real footage about 0.6-1 s after the last word. Fade the dialogue to silence. No end card, no name tags on Shorts.
- **Captions (Short):** old look (Barlow ExtraBold, white, outline + shadow, no box), one line, 1-3 words (max 4), one yellow word, ONE fixed y on the seam (975) for every card.
- **Captions (long):** unchanged old look, bottom band (y 930), 1-2 lines.
- **Sound:** every trim gets a 120 ms crossfade. The picture cut lags the sound by 4 frames (J-cut). Use the ambience already in the retained source audio. Target -14 LUFS and true peak <= -1 dBTP.
- **Long:** the same craft (speaker-follow punch-ins, change every few seconds, J-cuts, crossfades), the shocking fact in the cold open, payoff and a clean ~2 s end on real footage.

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
  - **Font (round 5, Dec 8 8:46 PM CT — Nathan [R3]: "I don't like the box around the words. I kinda like our old style."):** back to the OLD look from before round 4 (v16 Short / v18 long): Barlow ExtraBold, white, black outline + soft shadow, NO box / strip / band behind the words, at most one yellow key word (plan keywords, lit while the word is spoken). The round-4 Fira condensed + dark-box look is retired (see RETIRED_RULES.md).
  - **Placement (round 5 — Nathan [R3]: "always put the captions like right in the line between the judge and the defendant"; corrected round 7 — Nathan [R5], Dec 8 9:52 PM CT: "for the captions to be between them i meant on the shorts"):** the seam rule is **SHORTS ONLY**.
    - Short (judge top / room bottom, seam y 820): one steady lane at y 850, just under the seam (the seam crosses the top of the words); only a card that would touch the judge's chin steps down a little.
    - Long (judge left / defendant right): NOT on the seam. The old v18 spot (commit a9495c0): Barlow ExtraBold white, black outline + soft shadow, no box, 1–2 clean lines centred at y 915 in the black band under the pictures, never on a face, no one-word lines.
  - **Long-form picture (round 7, "you could just tell its edited poorly and sloppy instantly"):** one fixed framing for the whole video (same zoom and spot in every shot, smallest zoom that fills each panel, no pans); cuts land on the quietest point between words; Zoom-feed stutters are smoothed; the ending is real footage that fades out (no frozen still); all text (name tags, the context line, "LATER" tags, end card) in the same white outlined type, no boxes, no red bars.
    - Never on a face (face gate on the exported file).
  - Cards stay sentence-aware with phrase-boundary breaks and the timing from rounds 3–4 (forced alignment on the final audio).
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
