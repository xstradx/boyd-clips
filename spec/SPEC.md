# Boyd Clips specification

Read `../CODEX_HANDOFF.md` first, then `../CLAUDE.md`. Those are the current authority. This specification supplies workflow details; older examples and feedback do not override them.

## 1. Product

Texas Trial Tracker features Judge Stephanie Boyd's personality in everyday courtroom cases. Select clear, compelling moments with a concrete consequence. Big trials are rare one-offs. Every strong moment receives a long-form and a Short trailer.

## 2. Selection

Fewer strong picks beat weak ones. Do not require a fixed number of exchanges, reject a Boyd lecture because the defendant is quiet, or fill three candidate slots. Read the hearing and assess delivery from audio, including pace, pitch, loudness, pauses and gallery reaction. A model score is not a selection decision. Soft or unresolved endings are weak candidates.

## 3. Preparation

Check `config/posted_videos.json` and the story ledger first. Preserve public releases and holds. Document verified source facts and timestamps in the case folder. Before rendering, write `PACKAGE.md` with the title and two alternatives, thumbnail concept/text, cold open, narration, sourced pop-ups, Short hook and consequence ending. Confirm quotes against the source. A package must work before a clip is selected.

`tools/tone_pass.py` gives a shortlist of about five spots per hearing with who said each line; on known hits its audio measurements did not locate the money moment (research/TONE_PASS_CALIBRATION_2026-10-25.md), so read the whole hearing and look at the frames. It cannot prove that a moment entertains. Nathan's eyes decide acceptance.

## 4. Format

Follow the handoff's Editing, Narration and Shorts sections exactly. Courtroom and Boyd stay together, including introductions and narration. Use Gold Word captions. Information-only pop-ups, one consequence stamp, smooth push-ins and meaningful pauses support the hearing. No timelines, red word pops or quote highlights. No music under Boyd.

Long-form: 15–35 second Boyd cold open; one 10–15 second setup ending on a question; mugshot intro under 10 seconds; mostly the raw hearing with chapters and lower thirds. Story decides duration, without an editorial minimum or arbitrary maximum.

Short: strongest clear opening, consequence ending, then “FULL HEARING ON THE CHANNEL.” Respect the platform's current technical limits. Preserve meaning and source order after the cold-open preview.

Use the local tools named in CLAUDE.md only after checking their actual capabilities. Legacy renderer contracts are implementation references, not creative authority.

## 5. Packaging

Follow the handoff's Titles, Thumbnails and Description sections. Consequence or confrontation first, plain viewer language, no invented quotes or witty movie titles. No forced title length. Defendant names in titles only for famous or already-newsworthy cases.

Thumbnails are a real 2-up frame of the defendant and Boyd at the money moment, with 2–4 words of verdict/consequence text and/or Boyd's verbatim grilling question in quotation marks with a question mark; nothing invented or reworded; look at the chosen frame by eye. `thumbgen/make.py` (gpt-image-2 via Codex, within authorized spending limits) is an option, not the rule. No arrows, heavy filters or red highlights. Retired Audit the Court / Sentence Dump / Shorts Roast styles do not apply. Descriptions are two sentences maximum.

## 6. Authority, safety and release

Nathan's current words govern, followed by CODEX_HANDOFF.md and CLAUDE.md. This file, safety references, planner prompts and renderer contracts are subordinate. Backups, archives, old STATE entries and historical verdicts retain evidence, not competing rules.

Preserve source meaning, attribution and identities. Never invent dialogue or consequences. Apply required redactions; manually check minors' name mutes. Censor profanity in text, leave audio profanity intact, and never declare Made for Kids. Keep exact source timestamps in manifests.

No paid Claude/OpenAI API calls; keep the cost ledger halted. ElevenLabs is allowed within existing credit. Do not evade YouTube bot checks. Looking at frames by eye is on since 2026-10-25; the pipeline's paid model-vision stage stays off under the spend rule.

No uploads, schedules or publishing without applicable authorization; nothing posts or schedules until Nathan watches and says yes. Never duplicate or move public releases. Preserve holds, verify the intended public long-form and Related video for its Short, and record exact delivery state. Cadence and technical checks do not substitute for approval.
