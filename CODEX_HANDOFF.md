> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

# CODEX HANDOFF — read before anything else (Nathan, 2026-10-22)

This file overrides every older rule in Claude/Codex memory, backups/, archive/, and old STATE notes. If something conflicts, THIS wins, then CLAUDE.md.

## What the channel is
Texas Trial Tracker: Judge Stephanie Boyd (187th District Court, Bexar County) courtroom clips. Nathan's only monetized business.
People watch for BOYD'S PERSONALITY, not the legal process: her attitude, jokes and references while scolding, chewing people out, kicking people out, being harsh. The best clips are her personality landing on someone, with a clear, concrete consequence (8 YEARS, lost custody).
Core content is everyday cases. Big trials (Soto) are rare one-offs, not a pillar. Don't hunt for them.
Other channels post the same Boyd moments and beat our long-forms by 10–840x. Our Shorts win. Packaging and editing are the gap.

## Pick only clear winners
- Fewer picks beat weak ones. Skip anything borderline.
- Package first: plan the title, thumbnail, hook, script, pop-ups and Short ending BEFORE choosing the clip.
- Read Boyd's tone from the AUDIO (loudness, pitch, pace, pauses, gallery reaction), not just captions.
- Soft or unresolved endings ("probation, no contact") are weak picks.
- Check config/posted_videos.json first. Never re-post or move a public release.
- Ignore model scores. Nathan's eyes decide.

## Titles (non-negotiable)
- Consequence or confrontation first. Sound like a viewer, not a copywriter.
  Good: "He stopped reporting. Boyd gave him 8 months." / "Boyd wasn't buying it."
- NEVER: movie jokes, puns, Parent Trap, witty captions, THE CRAZIEST, cause numbers, "State v.", essays, procedure-only titles.
- Put defendant names in titles only for famous or already-newsworthy cases.
- NEVER invent or alter a quote. (The live Moore Short's "Reporting Is So Easy" was invented. Never again.) A cute joke stays in the video, not the title.
- Censor profanity in text. Never Made for Kids.

## Thumbnails (Nathan, 2026-10-25)
- A real 2-up frame: the real DEFENDANT (not the lawyer sharing his Zoom tile) and Boyd at the money moment, with the expressions they actually have there. Like Grok's 10-22 ones: test_cases/gun/out/gun_thumb_v2.png and vape/out/vape_thumb_v2.png (made by test_cases/thumbs.py).
- Pick the frame by knowing the case, then look at it by eye. The 10-21 versions had the lawyer, not the defendant, because nobody looked.
- Text: 2–4 words of verdict or consequence (8 YEARS, OVER $63, NOT BUYING IT), and/or Boyd's own grilling question, verbatim from the hearing, in quotation marks with a question mark ("HITTING YOUR MOM?", "POINTING GUNS IN PEOPLE'S FACES?"). Short enough to read at feed size. The title then makes sense of it.
- Nothing invented, reworded or paraphrased on the image. Her words or the consequence, exactly.
- thumbgen/make.py (gpt-image-2 via Codex) stays an option when a real frame can't carry it, not the rule.
- No arrows, heavy filters or red highlights.

## Description
2 sentences max.

## Editing
- Courtroom and Boyd always split-screen together.
- Cold open on Boyd's best line (15–35 s).
- One 10–15 s setup that ends on a question.
- Keep the mugshot intro under 10 s.
- Long-form: mostly the raw hearing, story decides length, with chapters and lower thirds.
- Gold Word captions. The red word-pop/highlight style is BANNED (Nathan: "slop").
- Pop-ups carry information only: corner fact cards, evidence mockups when they matter, one sentence stamp per video. No timelines (we only have courtroom footage).
- Push-ins are smooth and tasteful, timed to Boyd's tone peaks, never choppy.
- Keep her dramatic pauses. Cut fast on back-and-forth, slow on her windups.
- Audio: a quiet tension bed under narration and a hit on the consequence. NOTHING plays under Boyd.
- Mute minors' names (check by hand).
- Reference: Matt The Method.

## Narration
- ElevenLabs is always allowed (within existing credit).
- A consistent narrator persona: a court-watcher who knows Boyd's courtroom and has opinions. Never an AI summary.
- Short, punchy teases right before her tone peaks. No recap, never over her lines.

## Shorts
Every strong moment gets a long-form AND a Short. The Short is a trailer: it hooks with the strongest clear line, ends on the consequence, then "FULL HEARING ON THE CHANNEL."

## Workflow
- Review inbox: C:\Users\natha\Desktop\Boyd Clips\01 - Ready to Review. Recut from vertical_source.mp4. If PACKAGING.txt exists, rewrite from it without waiting for perfect prose.
- The A/B/C "Audit the Court / Sentence Dump / Shorts Roast" styles are RETIRED, even if a PACKAGING.txt still mentions them.
- Nothing posts or schedules without Nathan's yes after he watches it.
- Daily message to Nathan: under 150 words, one next action.

## Money and safety
- No paid Claude/OpenAI API calls. The cost ledger halt stays ON. Codex subscription use is fine but limited.
- Don't evade YouTube bot checks (no browser or cookie tricks).

## Archive
Boyd's term ends Dec 31, 2026. Archive her back catalogue now. The post-term plan is undecided.
