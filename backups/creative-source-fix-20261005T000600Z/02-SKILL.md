---
name: boyd-thumbnail
description: Build Texas Trial Tracker (Judge Boyd) long-form titles + thumbnails and Short covers. Use for ANY Boyd Clips thumbnail or title work - new sets, redesigns, fixes. The only method is three angles from real frames (tools/package_case.py), locked by Nathan 2026-09-29.
---

# Boyd thumbnail - three angles

Nathan, 2026-09-29, on the handcuffs set: *"fire, i need every future thumbnail to come out
like this ... kill the older version your version is it ... well 3 versions"*. The old routes
(compositor, cover_gen landscape A/B/C, TITLE_PROMPT/click-check copy) are archived; the
previous version of this skill is `SKILL.md.bak-3angle-20260929`.


**Updated 2026-10-04 (Nathan: "how are we going to make them choose OUR video over everyone else's EVERYTIME"):**
the three slots are now three different BETS - A the quote moment, B the irony/contrast (faces must look
different, else one big emotional frame), C the curiosity - briefed with measured evidence
(`docs/reference/audience_what_wins_2026-10-04.md`). After generation `tools/feed_check.py` puts each image in a
phone feed among giant crime-channel hits and Codex picks one; a loss is remade before showing. Calibration: a real
347K-view Court TV thumbnail ranked 5/6 in that feed, so rank, not only "won", is the measure for court content.
Never take a feed fix that invents a quote (it suggested "SHE SWUNG FIRST!" - wrong gender, never said).

## The method

1. **Know the case first.** `boyd package <review_dir>` (or `python tools/package_case.py
   casefile/prepare`) writes `CASE_FILE.md` from the WHOLE hearing plus frames actually looked
   at, and `concepts.json` with three angles. Read the case file. *"youre supposed to knmow
   everything about the video like the back of your hand."* Check any spoken line against the
   audio before it goes on a thumbnail (captions mishear: "math and veteran" was "meth and vitamins").
2. **Three different pitches - each its own title, words and real frames:**
   - **A the moment** - defendant + Boyd side by side in the winner style
     (`D:/Boyd Clips/boyd-brand/thumb_style_winner_2026-09-29.jpg`), one line of Anton caps in
     the lower band, white then yellow; curly quotes when it's the exact line.
     *"PLACE THE HANDCUFFS ON HIM"*, *"YOU ARE EXTREMELY HIGH"*.
   - **B before/after** - how they walked in vs the consequence on camera (real cuffs, deputy),
     two panels, one label each on solid strips (white on black / white on red):
     WALKED IN FREE / LEFT IN CUFFS. No consequence on camera -> the defendant alone, big.
   - **C the fact** - stark close-up, courtroom black-and-white, the concrete shocking fact in a
     red box: COCAINE AND METH, USED METH YESTERDAY.
3. **Words and titles** (Nathan 2026-10-01, standing):
   - The thumbnail must work with **NO title**: *"the thumbnail needs to be clickable by anyone
     don't go off of anchored rules holding you back on what to put on the thumbnail"*. A
     never-seen-court stranger knows from the picture + words alone that it is a judge/courtroom,
     what happened, and wants to watch. `package_case vet()` scores each slot with and without its
     title (Claude + Grok, cold) before any credit is spent; a slot that fails is HELD - a 2-way
     test beats a filler third.
   - The angles fix the picture layout only; the words are free for THIS case. Name the concrete
     thing (cocaine, prison, her 60th birthday); a quote only when it tells the whole story alone.
     Legibility caps: A one line of 5 words or fewer, C 6, B labels 6.
   - Titles lead with the person and what happened (*"20-Year-Old Handcuffed in the Middle of His
     Hearing"*), never open with Judge Boyd - her name goes in the tags and description. Titles
     at most 70 characters.
   - Plain, true, never headline-speak (*"youre almost trying to hard"*). Rejected forever: THEN
     THIS IS YOUR ATTORNEY, THAT'S NOT A MISTAKE, SPRAY-PAINTED HER RIMS, TRIAL DAY IN CHAINS,
     BOUGHT IT FROM KIDS, BEST SNEAKER STORE IN THE WORLD, YOU'RE JUST TIMING YOUR USE. No
     defendant names; profanity censored.
4. **Generate A first** (`boyd package DIR --approve --only A`), look at it at full size and
   168 px, then B,C. Image generation spends credits: Nathan's request for the set is the OK;
   one image per slot, then fix, don't reroll blindly. Every A/B/C and Short cover goes through
   the face gate (`boydclips.face_gate`, vision check against the real frames: remade up to 3x,
   then held) - Nathan 2026-10-01: *"make sure that never happens to any thumbnail pls"*.
5. **Judge like a stranger, then fix, then show.** Read `FACECHECK.jpg` (each image next to its
   source frames): a sharpened face must still be that person. Fix small artefacts yourself
   (stray period -> inpaint; distracting background face -> darken; unreadable label -> re-set on
   a strip). *"take a step back and really judge ... dont tell me show me"*. Only show what you'd
   click (R65).

## Never

- **Edit a real person's face or expression.** When he wants a look ("make her look geeked
  out"), find the REAL frame where they have it (nurse, 7679: eyes rolled up) and rebuild.
- Put Boyd inside the courtroom - she's on Zoom from her chambers. A generated C once seated
  her on a bench and changed the defendant's face; it was thrown out.
- Show him a path or describe an image you haven't looked at. Send the images in chat.

## Short covers

`boyd thumbs --manifest <review>/manifest.json --approve --only cover` makes the vertical
cover from real frames (one image). Upload it in Studio on the edit page and reload to confirm
it saved - on 2026-09-29 the upload-dialog thumbnail silently didn't stick.

## Record

Every verdict goes to `docs/verdicts/team_A_verdicts.md` the same turn; state lines to
STATE.md. Approved sets so far: nurse (Of3WRJrWw0U:6925) A/B/C, handcuffs (h0UH9b8ymco:6582)
A/B/C - both in `out/review/*_package/redesign/` and the Desktop `Long-form thumbnails` folder.
