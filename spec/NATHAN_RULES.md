> **READ `docs/WHAT_WORKS.md` FIRST (Nov 2, 2026). It overrides every older conflicting rule below and elsewhere** (length targets over 8 min, titles with sentence numbers or ", Then", "never open with Judge Boyd", the defendant-left/Boyd-right thumbnail template). Every video's packaging file must carry its ticked checklist.

> Historical implementation/reference material. Read `../CODEX_HANDOFF.md`, then `../CLAUDE.md` first. Conflicting creative recipes, spending permissions and route claims below are superseded. Retain this file for technical references and historical evidence only.

# Nathan's rules — every one he has had to state, and what checks it

He said, 2026-08-29:

> "i noticed that i have to keep repeating myself multiple times for each and
> every one and you keep brining me the same exact flaws give or take with all of
> them and you have taken them all as a fix and you didnt rememeber them"

**Current use (2026-10-04):** a reference for specific source-integrity and technical checks, plus dated feedback. Nathan now explicitly wants room for fresh judgment and experiments. Past acceptance does not make an example a permanent template. Do not load this whole catalog to guide a new creative decision. Current creative direction lives in `prompts/editorial_direction.md`; older taste entries cannot override it. Objective checks remain testable; subjective observations are not automatically defects to encode.

**Scope (2026-10-04).** This file records checks and dated decisions for the LIVE routes:
long-form titles and thumbnails from `tools/package_case.py` (spec/SPEC.md section 5),
the Short cover from cover_gen, the Short from `boyd run` -> payoff_editor -> render,
and the house long-form (spec/HOUSE_EDIT.md). The rules written for the archived
local compositor and the old manual Short chain (R2, R3, R6, R8-R10, R17, R19-R21,
R23, R27-R33, R38, R39, R41-R45, R48, R51-R57, R59, R60) were moved verbatim to
`docs/archive/NATHAN_RULES-archived-routes-2026-10-04.md` after Nathan retired those
routes on 2026-09-29 (*"kill the older version your version is it"*, *"remove any
other old bs you see"*). Rule numbers are not reused. The checker registry below
still lists every checker any rule ever named, with its state.

---

## Rules, with their checks

### R1 — Type never on a face or body
> "the words should never be on defendants or judges face or body"

CHECK on the live route: **NOT AUTOMATED.** The package_case and cover_gen briefs
tell the image model to keep type off faces and bodies, and every image is read
by eye at full size and at phone size before it is shown (R65). The old
compositor measured this (`ink_vs_subjects()`, archived with `tools/thumb.py`).

### R4 — Captions on the speaking person's half
> "everytime the defendant talks the captions must be on his side of the screen and when judge boyd talks her captions are on her side"
> "i need you to master the captions too because i told you"
> "captyiosn are still not 100% correct on the speakers side"

CHECK: blocks are forced to end at speaker turns so none straddles two voices;
attribution is audio-visual correlation (9/9 on hand-labelled windows against
4/9 for raw motion); verified on the RENDERED file, not the detector.

### R5 — A good reaction frame of the defendant
> "i need you to always make sure you get a good frame of the defandant like with a good reaction"

CHECK: measured since 2026-09-28 - R62 below (`tools/expression.py` scores the
defendant on the look the title needs). Whether the reaction reads right to a
person is still judged by eye.

### R7 — Her eyes level and directed, never down
> frames where she looks down are rejected; a hand mid-gesture adds drama, a hand resting on her chin does not

**NOT AUTOMATED.** Three automated gaze metrics all failed to reproduce his eye.
Stays a contact-sheet choice. Saying so is the honest state; inventing a metric
that does not work is worse.

### R11 — Profanity: audio yes, text never
Leave it in the audio, censor it in every text surface — captions, titles,
thumbnails, descriptions, on-screen cards, docs.

### R12 — Never "Made for Kids"
Declare Not Made for Kids on the channel, uploads and streams.

### R13 — Publishing needs his OK
Uploading, posting or making anything public needs Nathan's OK. Rendering
locally does not. **Superseded 2026-10-14:** one post daily at 10:00 AM Central
(long-form, then its Short the next day), and nothing posts until Nathan answers
yes on his phone the night before (SPEC section 6). The text below is the
2026-10-01 version. **Standing OK (2026-10-01):** a finished, checked video is
scheduled into the daily slots (long-form 8:00 AM, Short 12:00 PM Central)
without asking per batch: *"What do u mean just schedule ... don't stop on stuff
like this tho just always do what's best"*. Anything else that goes public
(publishing outside those slots, changing a live video's title or thumbnail,
deleting a live A/B test) still needs his OK in that turn. Canonical home: memory
`boyd-posting-schedule`.

### R14 — Never the defendant's name in a title
Titles and thumbnails carry no defendant or third-party names. Titles lead with
a description of the person and what happened ("20-Year-Old Handcuffed in the
Middle of His Hearing", Nathan 2026-10-01), never with Judge Boyd (her name goes
in the tags and description). CHECK: `locked_packaging.check_titles` (names,
judge-first) and `tools/package_case.py` (names, judge-first rewrite).

### R15 — Court footage is public record
Do not invent rights, defamation or privacy restrictions. Quote the actual text
of a real restriction or say it has not been checked.

---

## Rules found by mining all 87 of his messages (2026-08-29)

He asked: *"all the stuff ive been telling you since weve been making them can you
go back and take note??"* — so the whole transcript was extracted rather than
worked from memory. These are the ones that were NEVER encoded. Several explain
failures that kept recurring.

### R16 — A quote must be what she ACTUALLY said
> "Not 100% of the time is it 100% what she really said"

His words, early on, about thumbnail copy. Any line in quotes must appear
verbatim in the transcript. CHECK: `tools/check_title.py "<title>" --transcript
<file>` refuses a quoted span that is not verbatim (R16). For thumbnail words the
package_case brief requires the exact line; checking it against the audio before
it goes on an image is still done by hand (`make_thumbnail_quiet.py`, the old
refusal, is dead).

### R18 — It must look 100% real
> "still looking 100% real just more about the placing of stuff and lighting"
> "that trhumnail is slop0 take nots from audit the courts thumbnails"

No effect that reads as a graphic. This is why the cut-out carries NO outline
stroke (0 of 12 competitor thumbnails have one), why the magnifier construction
was rejected (two Judge Boyds in one frame), and why a severed limb is fatal
rather than cosmetic.

### R22 — Captions: not small, not long
> "i dont like how theyre small and long on the short"
> "i like d (ay yo?) but still needs to be bigger ( AYYYOOOO??)"
> "also bump down the captions to c instead of d"

Live route: 2-4 word karaoke cards (spec/SPEC.md section 4, Nathan 2026-09-28),
sized by `config/pipeline.yaml` `output.short.captions.rail`. The 156 px /
18-character setting he picked on 2026-08-29 belonged to the old chain.

### R24 — Videos must actually play
> "btw it keeps saying something wenty wrong when you try to play a viodeo"

`-pix_fmt yuv420p`, always. Four shorts shipped as High 4:4:4 Predictive, which
no consumer hardware decoder plays. The live renderer (`src/boydclips/render.py`)
and the house renderer encode yuv420p; `readiness.probe_video` reads the file
before release. (`make_short.py` / `short_engine.py`, which gated it on the old
chain, are archived.)

### R25 — Frame choice, in his own reasoning
> "i like C on car theif A and B on sanchez and C on offerup because of how jusge boyd is positiononed in them because the other shots of her dont make sense or are bad because shes not looking in some but in sanchez case i picked a and b becase her hand added a little more drama"

Two separate criteria, and he gave the reason for each: her eyes must be
DIRECTED (not looking away or down), and a hand MID-GESTURE adds drama. See R7 —
still not automated.

### R26 — A/B test titles and thumbnails
> "Okay and also ab test all the captions and thumbnails for these videos"

YouTube Test & Compare optimises WATCH TIME, not CTR — worth saying out loud
whenever a test is proposed, because it is not what he is asking it to measure.

---

## How this file is used

1. Before reporting any thumbnail or short as done, run the checks.
2. When he states a new rule, ADD IT HERE in the same turn. Fix the complaint where
   the decision is made (the planner's or editor's judgment, the renderer), not in
   the one video in front of you. Add a runnable check when the defect is
   objective (faces, names, profanity, sync, loudness, length); taste goes into
   the editor's judgment and the watch-back, not into more rules - Nathan
   2026-09-30: *"youre putting to much rules now i feel like thats what makes
   slop"*, and *"I'm not talking about just this video I'm talking about when it
   runs and makes a video by yourself"*.
3. When a rule cannot be automated, say so out loud in the report. A silent
   NOT AUTOMATED is how these regressed in the first place.

## R34 — A caption word is NEVER readable before it is spoken

**REFINED 2026-09-28** by Nathan: *"i like for it to be the kareoke type words so
the line should already have evrrything then thered on just the word theyre
currently saying"*. Within a card the whole line shows, red on the current
word. The reason for R34 still holds at CARD level: a card appears on its first
spoken word, and cards break at every speaker change and at pauses >= 0.35 s,
so "exactly" after Boyd's pause is still not on screen early. Gate:
`tools/check_reveal.voiced_gate` on the rendered audio - every card's first
word and every red highlight lands on voiced sound (> -45 dBFS within
0.15 s); the pauses are measured silences, not transcript gaps (2026-09-28:
the old whisper gate re-timed to the words it then checked, and could not fail).
*Stated 2026-08-29, once.* His words:

> "where it really matters is for example when Judge Boyd says because you're
> not in his life pause pause pause pause pause, and then the girl goes exactly
> ... it says cause you're not in his life and then it shows the word exactly
> like I already knew she was gonna say that see that's where it really matters
> right there in those type of moments"

**The defect was structural, not stylistic.** `build_snap` painted every word of
a card at `card[0].start`. Measured on SANCHEZ: card `"life. Exactly."` ran
3.20→4.12 while "Exactly." is spoken at 3.88 — the punchline was legible **0.68s
early**, so every reaction, every gotcha and every landed line in the whole short
arrived pre-announced. This is the single highest-value caption defect found so
far: it does not make the captions look bad, it makes the CONTENT not work.

**Rule:** a word may be drawn no earlier than its own `start`. Cards still group
(he approved 3 words / ~12 chars), but grouping is a LAYOUT decision and must
never be a TIMING decision.

**CHECK** — `caption_short.REVEAL` must not be `"off"`. Automated proof, run on
any short before it is called done:

    for every card, for every word w after the first:
        assert no Dialogue event containing w has start < w.start

Measured proof for SANCHEZ, frame diff at t=3.50 (before "Exactly." is spoken):
`off` vs `reserve` = 20,778 px differ, bbox x444-742 — that block of pixels IS
the spoiler. At t=4.00 the two are identical (12 px, encoder noise).

Two ways to satisfy it, both implemented:
  - `reserve` — full card laid out, unspoken words at `\alpha&HFF&`. Nothing
    moves, but the visible text sits off-centre until the card completes.
  - `build`   — only spoken words drawn; the line re-centres as it grows.

**Do not "fix" this by shortening cards.** One word per card satisfies the timing
but is the karaoke look he rejected on 2026-08-29 ("like it's kereokee or
something"). Grouping stays; only the paint time changes.

## R35 — A caption card never crosses a sentence or a speaker turn
*Stated 2026-08-29, and it supersedes R34 as the real cause.* His words:

> "let's just say Judge Boyd is talking, and then the defendant starts talking.
> And their beginning of the other person's sentence is at the end of the
> sentence in the video. So, like, you kind of already hear what they say.
> Basically, you need to learn when to start the sentences because I don't
> really want that pop in, pop out effect all fast like that. That's not what
> I'm saying. Like, yes, it is nice, but that's not all it's about."

**Read that last line carefully.** R34's per-word reveal was a real fix for a
real defect, and he still rejected it, because it treated a SEGMENTATION bug as
an ANIMATION problem. `cards()` cut purely on a character budget, so a card
could hold the tail of one speaker's sentence plus the head of the other's.
Measured on SANCHEZ: 7 of 78 cards straddled a sentence end, 2 mixed two
speakers, the worst being `"life. Exactly."` — Judge Boyd's last word and the
defendant's entire reply in one card. No reveal trick repairs that; the boundary
is simply in the wrong place.

**Rule:** a card boundary is forced at
  1. terminal punctuation `. ! ?`
  2. a pause longer than 0.60s
  3. **a change of speaker**

The character budget only ever splits *within* one speaker's sentence.

**Speaker is measured, not guessed** — `tools/speakers.py`. The two tiles are
locked-off cameras, so whoever's mouth is moving is talking: face box per tile
(OpenCV Haar; mediapipe 1.x dropped `solutions`), mouth ROI = lower 45%, motion
energy per frame, compared **per sentence**. Per-WORD comparison measured 28
speaker changes in 49s — flapping every 0.3s through a continuous monologue,
because frame differencing sees head turns and hands too. Per-sentence gives 6,
and the turn structure matches the court record.

**CHECK** — `make_short.py` raises `R35 VIOLATION` unless
`straddle == 0 and mixed-speaker == 0`. Measured on V11: 81 cards, 0 and 0.
Known-answer test the detector must pass: `"life."` = top (bench),
`"Exactly."` = bot (defendant).

**Do not** reach for a reveal/fade/karaoke effect when a caption feels like it
gives something away. Check the card boundaries first.

## R36 — Cards break where the PHRASE ends, not where the counter runs out
*Stated 2026-08-29:* **"Those captions don't match. Now they just feel off."**

R35 fixed sentence and speaker boundaries and he still rejected it, because
inside a sentence the cards were still cut by a character counter. Measured on
V11's 81 cards, that produced:

    "that, Your" | "Honor, but I"        "tell people, if" | "you're not"
    "And I don't" | "know if you"        "for your" | "children."
    "You haven't" | "learned" (0.22s)    "I am, Your" | "Honor." (0.14s)

25 of 81 cards ended on a stranded function word. A counter cannot know where a
phrase ends. Checked first and ruled out: transcript accuracy (two independent
Whisper passes agree 98.7%) and sync (median 60 ms). It was purely phrasing.

**Rule:** boundaries inside a sentence are chosen by minimising a cost, not by a
counter — `caption_short.split_phrase()`, an exact DP over the sentence.

    - the speaker's own pause is the strongest cue and is a bonus
    - a comma / semicolon is a bonus
    - ending on a glue word (a, the, your, for, and, to, is, you're, ...) is a
      heavy penalty  -> GLUE_FORWARD
    - "Your Honor" / "Yes sir" and similar can never be split -> KEEP_TOGETHER
    - a card under 0.42s on screen is penalised as a flash

**Budget, measured — do not widen further:**

| max_chars | max_words | cards | mean ch | ends-on-glue | flashes |
|---|---|---|---|---|---|
| 18 | 3 | 77 | 12.1 | 25 | 3 |
| **20** | **4** | **66** | **14.3** | **11** | **1** |
| 22 | 4 | 63 | 15.0 | 10 | 1 |
| 24 | 4 | 61 | 15.5 |  9 | 2 |

20/4 buys 14 fewer bad breaks for 2.2 characters of line length. Past that it
stops paying and the lines start creeping toward the edges, which he has
rejected twice.

**CHECK** — `make_short.py` prints `ends-on-glue`. Investigate above ~15 on a
50s clip.

## R37 — Caption entrance is BLUR. No scale animation, ever.
*Settled 2026-08-29 by pick, after three rejections.*

He rejected `scale` ("popping all big on every syllable"), then `bounce`, then
the whole family — *"I don't really want that pop in, pop out effect all fast
like that"*, then *"I just don't like the animation"*. Four options were shown
using four different properties instead of four tunings of the same one:

    1 none   hard cut, no animation
    2 fade   opacity only, 70 ms
    3 lift   rises 20 px into place, 130 ms
    4 blur   defocus 6 -> 0 over 120 ms, with a 60 ms fade   <-- PICKED

Tag: `{\pos(cx,seam)\fad(60,60)\blur6\t(0,120,\blur0)}`

**Never re-introduce `\fscx`/`\fscy` on a caption entrance.** It has been
rejected three separate times. If a future note says the captions feel dead, the
answer is a different PROPERTY, not a bigger scale move — that is the mistake
that cost three rounds here.

Lesson recorded alongside: showing four options that differ in KIND took one
round. Showing variations of one effect took three.

Live route (2026-10-04): the karaoke rail (`render.build_rail_ass`, mode
`karaoke`) shows each card whole from its first spoken word with no scale move,
so "never scale" holds. The blur entrance is NOT in the live renderer; whether he
still wants it on the karaoke cards is open (docs/RULES-AUDIT-2026-10-04.md,
Needs Nathan).

### R40 — A floor change means every pending artifact is rebuilt

> "Okay but that short was made off the old rules or whatever and should be
> made with our new ones how me did all the steps for the most recent ones u
> made" — 2026-08-31 17:17

The OFFERUP short had been rendered before `config/short_floor.json` existed
and I was about to post it as-is. An artifact carries the rules it was built
under; if the floor moved after the render, the file is stale even though it
plays. Nothing on disk said which rules a file was built with, so nothing could
refuse it.

CHECK: `tools/floor_stamp.py`. Every thumbnail build writes the SHA-256 of
`config/quality_floor.json` + `spec/THUMBNAIL_SPEC.md` into
`_build_log.json["floor"]`; every short writes the hash of
`config/short_floor.json` to a `<short>.floor.json` sidecar.
`python tools/floor_stamp.py check <artifact>` refuses when the stamp is not
the current hash, and the youtube-channel skill runs it before anything is
posted (§1d).

### R46 — The DEFENDANT is the top tile of a short, Judge Boyd the bottom - by recognition, never by side

Nathan 2026-09-28, asked directly "Short layout: which person goes on TOP?":
**"Defendant on top"**. Boyd's tile is found by face recognition (`tools/identity.py`,
SFace vs `config/boyd_reference.npy`), never by left/right - Boyd sits LEFT in some
streams and RIGHT in others, and a side guess once rendered TORRES upside down.
Captions follow: the defendant's just above the split, Boyd's just below
(spec/SPEC.md section 4).

CHECK: the live route stacks by recognition (`src/boydclips/short_tiles.py`) and
the layout QC in `render` measures the output. The 2026-09-02 version of this rule
(judge on top, `scripts/make_short.py judge_tile()`, `short_engine.gate_judge_top`)
is in `docs/archive/NATHAN_RULES-archived-routes-2026-10-04.md`.

### R47 — The loudness a short ships at is proved on the encoded file, and the gain is one fixed number

2026-09-02. **Not his verbatim words - measured.** The floor he accepted
(`config/short_floor.json` audio block: -14 LUFS +/- 1, true peak <= -1.0,
2026-08-31) is a number on the FILE, and the chain that was supposed to hit it
never did what its code said. `tools/master_audio.py` ran `loudnorm ...
linear=true` for pass two; that flag is a request, and loudnorm silently
falls back to its DYNAMIC mode whenever the linear gain would push the true
peak past its TP target. Speech has a 15-20 dB crest; the target leaves
12.5 dB; so it fell back on essentially every court file. Measured on
TORRES_tight.mp4: `"normalization_type" : "dynamic"`, a -0.9 dBTP peak at
0.3 s (the gain riding up through the silent head into the first word), and
the engine refused the short. Every file mastered before this date went
through that mode, including `TORRES_LONGFORM_MASTERED.mp4`; the shipped
`OFFERUP_LONGFORM.mp4` (`ESSF8lSkNN4`) was never mastered at all
(-21.9 LUFS, TP -5.6 - `scripts/build_case_longform.py` does not master).

**Rule.** Pass one measures; pass two is `volume=+G dB` (G = -14 - measured
I) then `alimiter` with `level=disabled`, ceiling TARGET_TP - 0.5; AAC at
384 kbps (YouTube's upload spec; the native encoder re-grew peaks 0.3 dB at
192k, ~0 at 256k/384k); then the ENCODED file is measured and, if its true
peak is above -1.5, the ceiling is lowered by the overshoot and it is encoded
again (up to 4 passes) or master() raises. A mastering exception in
`tools/short_engine.py` is a failed `master` gate and a REFUSED build - until
this date it fell back to a single-pass loudnorm and the report passed as
long as a file existed.

CHECK: `tools/master_audio.py --selftest` (in `tools/selftest_all.py`):
A tone 12 dB under comes back at target; B a correct file barely moves;
C `tools/fixtures/speech_overshoot_torres.mp4` (first 8 s of the TORRES short,
crest 14.7 dB) - the CONTROL runs the old chain on it and must read
`dynamic`, then master() must land -14 +/- 1 with LRA unchanged (+/- 0.5, a
linear gain cannot change LRA, dynamic mode does) and encoded TP <= -1.5;
D a stand-in encoder that re-grows peaks 3 dB on pass one must force a
second pass. `tools/short_engine.py gate_loudness` measures the output
against the floor. **NOT AUTOMATED:** whether a file that raises should be
delivered at all (it is not - the engine refuses; he has not said otherwise).

### R49 — A long-form opens on the hook, labelled "COMING UP...", before the sting

**Since 2026-10-14** the approved long-form is the stripped-back clean-cut
look (SPEC section 4): cold open first, then the sting and a case card on a real
frame; no case-file desk intro. **Where it lived (2026-10-04):** the house long-form
(spec/HOUSE_EDIT.md, the approved long-form from 2026-09-29 to 10-14) always opens on its cold open - the plan's
`cold_open`, a complete line or two with both faces (Nathan 2026-10-01: *"in the
begginging intro it only shows the judge and not him i think thats a bad
opening"*) - then the sting and the case-file intro. The old `boyd run` long-form,
kept only as a fallback, has `output.longform.coldopen_enabled: false`; the text
below describes that builder's version with the "COMING UP..." label. The Short's
cold open is a separate rule (SPEC section 4 "Hook first").

2026-09-02: *"Also I think you should add a 5 second or so clip of the hook or
drama later in the vid in the beginning of long form and put "Coming up…" or
something"*.

**What was wrong.** Every long-form to date opened on the branded sting and
then the hearing from its first word. The best five seconds of the case sat
five or ten minutes in, behind the docket call and the swearing-in, and the
viewer had nothing to stay for. The short had a hook (R36/R38); the long-form
had an intro.

**Rule.** `scripts/build_case_longform.py --coldopen A:B` (source-absolute
seconds; the short's hook piece is the default candidate) renders
`cold open -> sting -> body` in ONE encode (`render.render_longform(coldopen=)`):
the span gets the body's own crop / scale / mark, the label
`render.COLDOPEN_LABEL` ("COMING UP...", Anton, white on a black border,
bottom-left, `h * 0.065`), a 0.35 s fade to black and matching afade, then
the sting, then the body. Bounds: 3-9 s ("5 second or so"), inside the body,
and at least 30 s after the body starts ("later in the vid" - the opening
shown twice is not a tease). The renderer writes `<out>.coldopen.json`
(source, src span, body span, label box, intro length, crop, canvas) - that is
what the checker measures the FILE against. A build without `--coldopen`
is refused unless `--no-coldopen` is passed, and then it says so on its own
output ("NO COLD OPEN"). Both builders refuse a missing sting.

CHECK: `tools/check_coldopen.py OUT.mp4` (run by
`scripts/build_case_longform.py` on its own output; a FAIL is a refused
build; in `tools/selftest_all.py`) measures on the file: the frame 2.5 s in
is the SOURCE frame at `src_start + 2.5` after the same crop (p99 |diff| <=
12, label box masked; measured on TORRES: same frame 3, one second away 36,
the opening 145) and matches the hook better than the body's opening; the
label box holds >= 1500 more near-white pixels than the untouched source
frame during the cold open and <= 600 more after it; the last cold-open frame
is near black (mean luma <= 40) and its last 0.1 s of audio is under half the
middle's RMS; the frame at `cold + sting/2` is the sting's own; the duration
matches the sidecar. `--selftest` renders a synthetic hearing with the cold
open (PASS) and without it beside the good sidecar (CONTROL: must FAIL on the
footage comparison AND the missing label), a file with no sidecar (refused),
the renderer refusing a hook from the opening and a cold open without the
sting, and the REAL known-bad `tools/fixtures/torres_longform_pre_r49_head.mp4`
(the first 20 s of the pre-R49 TORRES long-form - sting, then the docket
call - beside the real R49 sidecar: must fail the footage comparison, p99
139, and the label, +0 px; SKIPPED out loud when the source is not on the
machine).
**NOT AUTOMATED:** whether the span chosen IS the hook - which five seconds
carry the drama is taste; the short's hook piece is the default and he picks
otherwise. Whether "COMING UP..." is the wording he wants ("or something").

### R50 — A shortlist is judged for entertainment and read before it reaches him

2026-09-02, on a five-case shortlist I delivered from the picker's density
score without reading one hearing: *"I think you have to use observer skill to
actually pic actual entertaining banger clips"* and *"Shouldn't u upgraded the
picker with task observer? Or did u already"*. I had not. The picker
(`tools/hearing_measure.py`, `config/picker.json`) measures questions per
minute, narrative and sentencing - it finds hearings. It does not know what a
viewer stays for, and I handed him its ordering as if it did.

Since 2026-10-14 Nathan picks the next case himself: three candidates with a
one-line pitch go to his phone and he taps one; in-person courtroom footage is
preferred and a big live Texas trial jumps the line (SPEC section 3). The queue
below is a candidate pool. 2026-10-04: the next cases come from `docs/VIDEO_QUEUE.md` first (Nathan: *"keep
a mental note of that so we have those video to for sure make"*), found by the
entertainment finder (two-AI "text a friend" test,
`docs/reference/entertaining_finder_2026-10-04.md`). Entertaining beats correct:
never swap a case down for convenience (*"although you did it corectly its just
not as entertaining"*).

RULE: no case is proposed to him from a rank score alone. Every shortlist row
carries (1) `tools/banger_digest.py` entertainment score and its hit
categories - family confrontation, prison + disbelief, heinous facts, begging,
sharp questions, notoriety, the categories measured on his own catalog
(`data/catalog_vs_picker.json`) - (2) three or more quoted lines from the
hearing with offsets, read by me, (3) the ruling, (4) a frame proving the
defendant is on camera, (5) the rival count from `tools/case_search.py`. A row
missing any of the five is not a pick, it is a lead.

CHECK: `tools/banger_digest.py --selftest` (a synthetic hearing with a gun, a
son, begging and a revocation must score more than 3x a reset-and-PSI hearing,
and the speaker-turn split must find every `>>` turn); on real rows
`tools/banger_digest.py --rows FILE` prints the score, the categories and the
quoted lines per hearing. Not automated, said out loud: whether the lines are
funny or shocking is still read by me, and the digest is not normalised per
minute - a long hearing accumulates hits.

### R58 - a short must carry as much talking per second as the ones he accepted

**CHECK ARCHIVED 2026-09-29:** `tools/check_short_pace.py` ran inside the retired
`tools/short_chain.py` and went with it to `archive/2026-09-29-old-short-chain/`. The
rule (read the scene, not the hook line) stands; on the live route the brain picks the
span from the case file. NOT AUTOMATED on the live route.

Nathan, 2026-09-03, on the PERKINS short an hour after it went live: *"Short was
kinda underwhelming and slow, boring"*.

Every gate in the chain had passed it - CHAIN_OK, SHORT_OK, FLOOR_OK, cuts on
speech boundaries, loudness, captions on the seam, judge on top. Nothing measured
whether anything was HAPPENING. Words per minute on the delivered file:

    SANCHEZ   235.6    accepted
    OFFERUP   226.3    accepted
    CARTHIEF  200.0    accepted
    TORRES    195.0    posted
    -------------------------------------------
    PERKINS   138.3    "slow, boring"   <- 29% under the lowest accepted
    PERKINS   225.0    the rebuild      -> passes

The cause is upstream of the editor. The span was picked to MATCH THE TITLE HOOK
("let's Google" - a 1.4 s line) instead of being read as a scene, so the short
inherited a 27.1 s single unbroken turn - a lawyer reading a news article aloud,
an address and a date - and ended on "does anybody know what time that was?".
The span that replaced it (the stolen gun: "Who did you buy it from?" / "I don't
really know like that.") runs 15.7 turns/min with a 7.4 s longest turn.

RULE: the title hook and the short's span are two different decisions. Pick the
span by reading the scene (`tools/banger_digest.py`, R50) - short answers, no long
unbroken turn - then write the title from what is in it. A hook line is not a scene.

CHECK: `tools/check_short_pace.py`, run inside `tools/short_chain.py` as step 4b;
under the floor is a REFUSED build, not a warning. The floor is
`min(accepted) - 5%` read from `config/short_floor.json` `pace.accepted`, so it
moves when the corpus moves and is never a hand-tuned number (R51's construction).
The CONTROL that proves the gate can fail is `PERKINS_SHORT.mp4`, the one he
called slow. Re-cutting a slow span tighter does not reach the floor - the tool
says so in its failure text.

NOT AUTOMATED: whether a scene is actually funny or shocking. wpm says a short is
not DEAD; it cannot say it is good.

## Checker registry (verified by `tools/check_rules_refs.py`)

Every `*.py` named anywhere in this file has a row, and the state is measured
against the disk and the build path (the `BUILD_PATH` list in
`tools/check_rules_refs.py` - since 2026-09-29 `tools/package_case.py`,
`src/boydclips/cover_gen.py`, the shorts path, `tools/selftest_all.py`,
`tools/floor_stamp.py` - and the two skill files). WIRED = a build-path file
invokes it. ORPHAN = on disk, nothing invokes it. STALE = orphan whose
thresholds contradict the current floor. MISSING = not on disk. MANUAL = a human
runs it on purpose. ARCHIVED = retired on purpose, gone from the live tree, a
copy kept under `archive/` (2026-09-29: the old local-compositor / A/B/C
thumbnail checkers, Nathan: *"kill the older version your version is it"*). The
rules that name an ARCHIVED checker describe the old compositor; long-form
titles and thumbnails are now made and judged by `tools/package_case.py`
(spec/SPEC.md section 5).

Later on 2026-09-29 the old manual Short chain went the same way (Nathan: *"remove any
other old bs you see"*): `tools/short_chain.py`, `tools/make_short.py`,
`tools/short_engine.py`, their helpers and checkers, the editor / studio pages and the
old long-form builders are ARCHIVED in `archive/2026-09-29-old-short-chain/`. The build
path's Short entries are now `src/boydclips/pipeline.py`, `src/boydclips/render.py`,
`src/boydclips/short_align.py` and `src/boydclips/post_queue.py` - the ONE route, `boyd run` -> `payoff_editor` -> `render.render_short`.
R48 and R58, and the CHECK lines of R34-R38 / R46 / R47 that name an ARCHIVED tool, describe
that retired chain; on the live Short the reveal is gated by `tools/check_reveal.py`
(`voiced_gate`, in the pipeline), the render by `render_watch`, the review folder by
`tools/check_short.py`, the loudness by `tools/master_audio.py`.

Measured 2026-09-01. `python tools/check_rules_refs.py` re-measures and fails
the selftest suite when a row lies.

| checker | state | evidence |
|---|---|---|
| `tools/caption_short.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: `tools/make_short.py`, `tools/short_engine.py`, `tools/selftest_all.py` (`--selftest` since 2026-09-01: reveal / entrance / speaker-side controls) |
| `tools/make_short.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: `tools/short_engine.py` |
| `tools/short_engine.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: boyd-thumbnail skill; top of the shorts path; `tools/selftest_all.py` (`--selftest` G1-G11 since 2026-09-02 - G11 is R46 judge-on-top, fixtures from the reference; G1-G10 since 2026-09-01: every caption / cut / audio constant is read from `config/short_floor.json`, none left in code) |
| `tools/speakers.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: `tools/make_short.py` |
| `tools/identity.py` | WIRED | `tools/selftest_all.py` (leave-one-out selftest); the Short path: `src/boydclips/pipeline.py` + `src/boydclips/short_tiles.py` (R46 judge tile by recognition), `src/boydclips/thumbnail.py`, `src/boydclips/image_gen.py` (the `tools/thumb_pipeline.py` caller was archived 2026-09-29; the `tools/short_engine.py` / `scripts/make_short.py` callers went with the old Short chain the same day) |
| `tools/master_audio.py` | WIRED | R47 - the Short's masterer: `src/boydclips/pipeline.py` and `src/boydclips/render.py` (-14 LUFS / -1.5 dBTP); `tools/selftest_all.py` (`--selftest` A-D, control fixture `tools/fixtures/speech_overshoot_torres.mp4`). Its old-chain callers (`tools/short_engine.py`, `scripts/make_short.py`, `scripts/build_body.py`, `scripts/build_longform.py`) were archived 2026-09-29 |
| `tools/short_chain.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: R48 - the ONLY short render entry: `scripts/make_short.py --no-master` -> `tools/align_words.py` -> `tools/tighten.py --tail auto` -> `tools/short_engine.py` (must print `SHORT_OK`) -> composed `.map.json`; emitted by `scripts/build_short_editor.py`, `scripts/build_editor.py`, `scripts/build_browse_editor.py`, run by `scripts/batch_vertical.py`, `scripts/studio_server.py`; `tools/selftest_all.py` (`--selftest`) |
| `tools/short_timeline.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: 2026-09-03 - the renderer gets a TIMELINE. `scripts/make_short.py` was hard-wired to ONE input (`inputs = ["-i", src]`), so every short was a 2-up crop of one continuous video and a tease card, a cutaway, a still or an end card could not be expressed at all. Element types court/clip/still/card, each normalised to 1080x1920 and concatenated; overlays declared per element. `tools/selftest_all.py` (`--selftest`: renders all four types; CONTROLS - two identical court elements must read as NO cut, a missing asset must be refused with its path named, an unknown type must be refused) |
| `tools/check_floor_ref.py` | WIRED | 2026-09-03 - no floor NUMBER may be stated as current in prose (`references/floor.md` published a table whose every row was wrong; grain min 23.3 vs a real 0.9-1.7, skin chroma MAX 18.6 vs a real MIN 19.1 - the two shapes of "cheap" and "washed"); `tools/selftest_all.py` (`--selftest` uses the exact shipped table as the known-bad control, plus a live scan of the skill files) |
| `tools/check_short_pace.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: R58 - the wpm envelope of his accepted shorts; run by `tools/short_chain.py` as step 4b (under the floor = REFUSED build); `tools/selftest_all.py` (`--selftest`: accepted shorts pass, `PERKINS_SHORT.mp4` - the one he called slow - is the control and must fail) |
| `tools/check_short_entry.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: R48 - `tools/selftest_all.py` (`--selftest` with the old studio_server command as the CONTROL, then the scan of `scripts/*editor*.py`, `scripts/studio*.py`, `scripts/batch_vertical.py`) |
| `tools/tighten.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: R35/R47/R48 shorts path, run by `tools/short_chain.py` (`--tail auto` = `measured_tail`, `--timemap` for the engine's cut gate); `tools/selftest_all.py` (`--selftest`, reverb-tail control, auto-tail vs fixed-tail control) |
| `tools/snap_cuts.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: `tools/tighten.py` (silences), `tools/short_engine.py`; `tools/selftest_all.py` (`--selftest`) |
| `tools/align_words.py` | WIRED | word timestamps for the Short: `src/boydclips/short_align.py` (`align_region`, the aligner the Short's captions and `tools/check_reveal.py` are calibrated on). Its R48 caller `tools/short_chain.py` was archived 2026-09-29 |
| `scripts/build_case_longform.py` | MANUAL | long-form body builder; run by hand per case; R47: does NOT master - `tools/master_audio.py` runs on its output before posting; R49: `--coldopen A:B` required (or `--no-coldopen`, said out loud), runs `tools/check_coldopen.py` on its output |
| `tools/check_coldopen.py` | WIRED | R49 - run by `scripts/build_case_longform.py` on the rendered file (FAIL = refused build); `tools/selftest_all.py` (`--selftest`: synthetic with/without cold open, no-sidecar, renderer refusals, `tools/fixtures/torres_longform_pre_r49_head.mp4` + real sidecar as the real known-bad) |
| `tools/banger_digest.py` | WIRED | R50 - entertainment layer on the picker; `tools/selftest_all.py` (`--selftest`: banger vs reset-hearing control 3x, turn split); `--rows` on `state/recent_hearings_*.json` for a shortlist |
| `tools/check_thumb_grade.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: R51 - grade envelope + shared-plate gate; `tools/selftest_all.py` (`--selftest`: accepted five pass, the five he rejected 2026-09-02 all fail); run per build beside `tools/verify_thumb.py` |
| `tools/vs_accepted.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: R52 - the six-up comparison sheet against the accepted five; `tools/selftest_all.py` (`--selftest`: missing sheet refused, stale sheet refused); read at 100% before any build is shown |
| `tools/hearing_measure.py` | MANUAL | R50 - the density picker (questions/min, narrative, MTR); run by hand over a stream to produce the rows the digest reads; finds hearings, does not judge them |
| `scripts/build_body.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: older long-form builder; calls `tools/master_audio.py` |
| `scripts/build_short_editor.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - editor page builder, run by hand per case; the page's Copy button emits `tools/short_chain.py` and nothing else (`tools/check_short_entry.py`) |
| `scripts/build_editor.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - editor page builder, run by hand per case; emits `tools/short_chain.py` (`tools/check_short_entry.py`) |
| `scripts/build_browse_editor.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - browse-editor page builder, run by hand per case; emits `tools/short_chain.py` (`tools/check_short_entry.py`) |
| `scripts/batch_vertical.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - batch short renderer, run by hand; runs `tools/short_chain.py` per cut (`tools/check_short_entry.py`) |
| `scripts/studio_server.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - the studio's Render button, started by hand; `run_render` runs `tools/short_chain.py` (`tools/check_short_entry.py`) |
| `scripts/studio.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: R48 - one-command editor builder, run by hand; its `scripts/make_short.py` call renders the PLAYER file `VERTICAL_<id>.mp4` (the whole hearing), not a short - the only raw render `tools/check_short_entry.py` allows, tied to that filename |
| `scripts/build_longform.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was MANUAL: older long-form builder; calls `tools/master_audio.py` |
| `scripts/make_short.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was WIRED: R46/R48 - the raw 2-up render (`--seg START:END ... --no-master`), run by `tools/short_chain.py` as step one and never emitted by an editor page (`tools/check_short_entry.py`); the engine gates its output. `scripts/studio.py` also runs it for the editor's PLAYER file, which is not a short |
| `tools/thumb.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/thumb_pipeline.py` |
| `tools/thumb_type.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/thumb.py` (every title/kicker render goes through `render_runs`), `tools/thumb_pipeline.py` (`build()` resolves `type_style`, refuses unknown names, prints the R45 tells), `tools/selftest_all.py`. R45 — presets, underline-in-ink control, `house == thumb.py constants`, `tells()` with `house` as the known-bad control |
| `tools/thumb_pipeline.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/verify_build.py`; top of the thumbnail path; `tools/selftest_all.py` (`--selftest` since 2026-09-01 proves `judge_from_library()` on the real `prep()`: same-case reuse, by-name override, auto vs video, and every refusal) |
| `tools/verify_thumb.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/thumb_pipeline.py`, both skills, `tools/selftest_all.py`. Gate D (duplicate face, never waived) got a validity floor 2026-09-01: a pair with a side under `MIN_DESC`=20 SIFT descriptors is printed UNMEASURABLE, not scored - MONKEY_S failed D on 5 RANSAC inliers between the monkey's face (367 descriptors) and a 20x22 px blurred gallery face (11); RANSAC always marks its 4-point sample as inliers. Real duplicates YuNet can detect measure 32-141 descriptors / 8-55 inliers (same-size, 50 px and 30-40 px pastes on four references); tiny gallery faces 3-11. Controls `D-50px-dup` (still FAILS) and `D-floor-blob-unmeasurable` in `--selftest`. **Fit check 2026-09-01:** the floor was not enough - MONKEY_audit_now_ul failed D on 9 RANSAC inliers between the monkey (340 descriptors) and a 24x30 px gallery face (24). A real duplicate is the same pixels resized to 160x160, so its homography is near-identity (paste sweep 30-100 px on three references: scale 0.89-1.15, anisotropy <= 1.15, perspective <= 0.14); the false positive fit scale 0.45, anisotropy 9.0, perspective 2.41. `_fit_geometry` rejects inliers on a transform no duplicate gives (`FIT_ANISO` 2.0, `FIT_PERSP` 0.5; scale 0.5-2.0 and translation 120 px as sanity bounds) and prints `D rejected fit: ...`. Fixture `tools/fixtures/gateD_falsepos_monkey_vs_24px_gallery.png` (the real pair) is a selftest control: `D-falsepos-fixture-reproduces` + `D-falsepos-rejected-by-fit`. **Cost, said out loud:** the smallest cleanly caught duplicate is now 40 px (MONKEY/OFFERUP/CARTHIEF/SANCHEZ) and 50 px (THOMPSON/MONKEY_S); the 30 px SANCHEZ and 40 px MONKEY_S catches before this were degenerate fits right by luck. **NOT AUTOMATED:** below that the DETECTOR does not fire, so a duplicate that small is invisible to D - said out loud, not closed |
| `tools/verify_build.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/thumb_pipeline.py` (`build()` returns `ok and _ok` since 2026-09-01), `tools/selftest_all.py`, both skills |
| `tools/expression.py` | WIRED | `tools/selftest_all.py`. 2026-09-01: eyeLookDown penalty replaced by a head-pitch cost + lid ramp; FLOOR 0.04 anchored on the approved minimum (SANCHEZ 0.0520 full-cutout); the approved CARTHIEF cutout no longer scores 0.0 (the `tools/thumb_pipeline.py` / `tools/thumb.py` / `tools/library.py` callers were archived 2026-09-29; `src/boydclips/thumbnail.py` still uses it for the Short cover frame) |
| `tools/check_registry.py` | WIRED | `tools/selftest_all.py` (the `tools/verify_build.py` gate H caller was archived 2026-09-29) |
| `tools/_white_patch_corpus.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was MANUAL: R57 - the measurement that DISPROVED three white-patch hypotheses on 2026-09-03 (per-pixel face lift, biggest bright blob, head contrast range). Kept so the next session does not re-invent them: none separates his accepted five from the builds he rejected |
| `tools/_colour_target.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was MANUAL: R56 - the one-off measurement that produced the corpus skin band (his designer sheet + the five accepted builds). Re-run by hand when the accepted set changes; nothing on the build path calls it |
| `tools/skin_colour_fix.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: R56 - `tools/thumb_pipeline.py` (between HYPIR and the matte, writes `<who>_colour.png` and never overwrites `<who>_hypir.png`), `tools/verify_build.py` gate F (residual target), `tools/selftest_all.py` |
| `tools/check_rules_refs.py` | WIRED | `tools/selftest_all.py` |
| `tools/selftest_all.py` | MANUAL | the runner itself; CLAUDE.md requires it to print `ALL_OK` before a build is shown (the boyd-thumbnail skill stopped naming it when it was rewritten for `tools/package_case.py`, 2026-09-29) |
| `tools/check_reveal.py` | WIRED | R34 on the live Short: `src/boydclips/pipeline.py` runs `voiced_gate` on the rendered .ass against the rendered audio (every card and red highlight must land on voiced sound; `voiced_onset` repairs early cards); `tools/selftest_all.py` (`--selftest`: shipped OFFERUP V7 .ass fails, live karaoke build passes, voiced gate fails 0.3 s early). CONTROL 2 (the old `caption_short` generator) was removed 2026-09-29 with the old Short chain |
| `tools/check_short.py` | WIRED | `src/boydclips/post_queue.py` - one checker for a finished review folder against every defect Nathan has flagged (opener, mid-sentence starts, the ending, caption side, reveal via `tools/check_reveal.py`, chopped words / dead air, profanity, weak copy, render_watch criticals); `--selftest` runs known-bad folders |
| `tools/package_case.py` | WIRED | 2026-09-29 - the ONLY long-form title + thumbnail method (three angles: A the moment, B before/after, C the fact; real frames; spec/SPEC.md section 5). boyd-thumbnail skill; run by `boyd run` (`pipeline._case_package`) and `boyd package DIR [--approve]`; images through `src/boydclips/cover_gen.py`'s runner |
| `tools/thumbeng/variety.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: boyd-thumbnail skill (R39). Its 0.30 limit rejects all five accepted builds (max pair 0.455) — a report, not a ship gate |
| `tools/sidebar_sheet.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: boyd-thumbnail skill - the 168 px sheet is read into the chat with every build he is shown |
| `tools/floor_stamp.py` | WIRED | `src/boydclips/render.py` (writes `<video>.floor.json` for every render), `tools/selftest_all.py`; youtube-channel skill §1d runs `check` before posting (the `tools/thumb_pipeline.py` and `tools/short_engine.py` stamp callers were archived 2026-09-29) |
| `tools/check_title.py` | WIRED | BOYD_EDITORIAL_V2 title validation (accuracy refusals + editorial flags from `src/boydclips/editorial.py`; title rules now in spec/SPEC.md section 5 and R14). `tools/selftest_all.py`; youtube-channel skill §1c runs it on all three title variants (with `--transcript`) before anything is typed into Studio or the A/B test is set |
| `tools/check_caption.py` | WIRED | R60 - `tools/thumb_recaption.py` (imports it; a refusal exits 3 before any render; flags printed and stored in the sidecar `qc.caption_check`), `tools/selftest_all.py` (`--selftest`: listed filler / profanity refused, misspelling / title-repeat / over-length flagged, his `WHO TASED YOU?` passes clean) (the `tools/thumb_recaption.py` caller was archived 2026-09-29) |
| `tools/thumb_recaption.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: R60 - boyd-thumbnail skill (the re-caption command); re-captions a direct_gen final in place without regenerating the image (loose ink mask + BiRefNet subject alpha, two-pass inpaint, house Anton type, then `thumb_direct.qc_concept` + `old_type_removed` + `no_old_type_residue`); backs the previous final up to `superseded_captions/`. Control measured 2026-09-07: Rodriguez's grey `YEAH, I RELAPSED.` left 54,143 residue px under the strict mask and 0 under the loose one |
| `tools/thumb_direct.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: thumbnail.mode direct_gen (2026-09-06): `src/boydclips/thumbnail.py` (`build_direct`, the daily route's first thumbnail path; the rerun and batch scripts under scripts/ call the same entry), `tools/thumb_recaption.py` (its `qc_concept` gates re-run on every re-caption); tests in tests/test_thumb_direct.py. Design + gate table: docs/THUMBNAIL-DIRECT-GEN-2026-09-06.md |
| `tools/check_variants.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/selftest_all.py`; boyd-thumbnail skill §3 runs it on every set of variants before they are shown to him |
| `tools/check_clutter.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/selftest_all.py`; boyd-thumbnail skill §3 runs it beside `verify_build.py`; `tools/thumb.py` writes the exact ink mask it reads |
| `tools/check_floor_gates.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/selftest_all.py` (selftest + the audit) — every gate in `verify_build.py` must pass the five accepted builds in `config/quality_floor.json["files"]`, or the floor file must declare the disagreement by case and gate (`gate_disagreements`). 2026-09-01: the gates as tuned rejected 3 of the 5 |
| `tools/harvest.py` | MANUAL | R44 — `backgrounds` fills the plate library `tools/thumb_pipeline.py` reads; `reactions` fills `assets/harvest/reactions/boyd/` (sharpness + openness score, not blendshapes) |
| `tools/library.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/thumb_pipeline.py` (`judge_from_library()`, called from `prep()` - the compositor READS the library since 2026-09-01: own-case reuse when the cutout is usable, `library:<CASE>` by name, `auto` ranks the library against the searched frame by expression), `tools/selftest_all.py`; R44 — `seed-boyd` syncs the five approved cutouts with their usable / defects state from `quality_floor.json[gate_disagreements]` (MONKEY UNUSABLE F/J/K), `list` prints WIRED-via-judge_from_library |
| `tools/case_search.py` | WIRED | `tools/thumb_pipeline.py` (`build()` runs `check(case)` as a build gate since 2026-09-01: no `posted_by`, or a search older than `STALE_DAYS`=14, fails the build), `tools/selftest_all.py` (`--selftest` + `--check --all --recorded`). CLAUDE.md 2026-08-30: *"search YouTube for the defendant / case and record who has posted it in config/cases.json"* - was a manual step nothing checked (its `tools/thumb_pipeline.py` build-gate caller was archived 2026-09-29; now `tools/selftest_all.py` only) |
| `tools/floor_measure.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-packaging/ - old local-compositor / A/B/C thumbnail route retired (Nathan: *"kill the older version your version is it"*; long-form packaging is `tools/package_case.py` only). Was WIRED: `tools/selftest_all.py` (`--selftest` + `--check`): the generator for `config/quality_floor.json[per_case, envelope]` - the house style is now what `thumb.py`'s own separation solve measures on the five accepted builds, and `--check` goes STALE when the file and a fresh measurement disagree. The 2026-08-31 numbers had no generator and did not reproduce |
| `tools/verify_variety.py` | MISSING | named by R39 on 2026-08-31; never existed — the code is `tools/thumbeng/variety.py` |
| `tools/thumb_measure.py` | MISSING | named by R39 on 2026-08-31; never existed (retired the same day) |
| `scripts/verify_set.py` | STALE | no caller since `verify_build --set` was removed 2026-09-01; luma band 122±12 fails 4/5 accepted builds, chroma ceiling 6.5 fails 3/5; `--check all` crashes on rembg CUDA OOM; `--check pale` reads a `.meta.json` nothing writes |
| `scripts/kill_hotspots.py` | ORPHAN | R10 — whole-frame blob check, never on the build path |
| `scripts/make_short_auto.py` | ARCHIVED | 2026-09-29, archive/2026-09-29-old-short-chain/ - the old manual Short chain retired (Nathan: *"remove any other old bs you see"*; the ONE Short route is `boyd run` -> `src/boydclips/pipeline.py` -> `payoff_editor` -> `render.render_short`). Was ORPHAN: R24 — superseded by `tools/make_short.py` + `tools/short_engine.py` |
| `scripts/make_thumbnail_quiet.py` | ORPHAN | R16 — the only transcript-grep refusal, dead |
| `scripts/pick_reaction.py` | ORPHAN | superseded by `tools/expression.py` |
| `scripts/thumb_Q3_detail.py` | ORPHAN | the old builder; called `verify_set.py`; called by nothing |

---

### R61 - every title + thumbnail pair has to make a stranger click

2026-09-28, on the Moore set's third thumbnail ("SURGERY IN EUROPE"): *"that
video and the 3rd thumbnail is just retarded because idek who would click on
that"*.

CHECK: **AUTOMATED, model-judged.** `locked_packaging._click_check` runs a
separate brain call that sees only what a scroller sees (title + thumbnail words;
the cover with its short title; no transcript) and scores each pair 1-10.
Anything under `CLICK_MIN` (6) is rewritten with the reason attached; rule
retries and click rewrites have separate budgets. A pair still under 6 after
three rounds ships FLAGGED in `pkg["click_check"]["weak"]` for Nathan's review,
never hidden. The critic is told the older audience likes a big concrete
sentence, so B is not marked down for revealing the outcome. Measured on Moore:
C went "SURGERY IN EUROPE" -> "YEAR-LONG CUSTODY" (3) -> "SKIPPED 5 MONTHS" (5);
B 7; the case itself stays weak (A, C flagged) - consistent with his verdict.
NOT AUTOMATED: whether the critic's taste matches his; his verdicts are the
ground truth (docs/verdicts/team_A_verdicts.md).

---

### R62 - Boyd mid-sentence facing the camera, the defendant's face fitting the title

2026-09-28: *"it would be a whole lot better if the pictures it got of the judge
and defendant were better like if the judge always looks upset angry or
displeased thats good and then defendant should be fitting to whatever the
title is"*.

CHECK: **AUTOMATED (measured faces).** `thumbnail.expressive_frames` samples the
whole banger exchange at 2 fps (max 150 frames) and scores each person's Zoom
tile separately with MediaPipe blendshapes (tools/expression.py): Boyd on
`boyd_look` - mid-sentence (landmark lip gap), brows down, facing the lens;
pressed lips cost; a face turned to profile or eyes cast away from the
defendant's tile score 0. 2026-09-29, Nathan on the crowbar set: *"those
thumbnails you just showed me are slop i need you to find out why and fix the
source issue"*. The profile it replaced (`boyd_displeased`: frown/pressed lips,
sideways glance vetoed) picked the window's most-pressed mouth - a blank stare -
and scored both approved Moore frames 0. Measured on both hearings at 2 fps
(research/thumb_frames/): approved Moore t8288.5 top 6.5%, t7955 top 8.0%;
the rejected crowbar t5629 scores 0. The defendant is scored on the look the
title step chose (`defendant_look`: shocked/scared/angry/smug/nervous/serious,
falling back to the titles' words); `nervous` no longer counts pressed lips
(on crowbar they were its whole score - a blank stare off camera). Blinks and reading poses are vetoed. Each person's best moment
is taken separately and Boyd's tile is pasted into the defendant's frame (tiles
are separate Zoom panels). Scores and times land in packaging-subjects.json
`expression`. Crowbar re-run 2026-09-29 (research/thumb_frames/crowbar_pick.py):
Boyd 0.915 at 5667.2 s (talking, facing the lens), defendant nervous 0.232 at
5625.7 s (inner brows up, talking).
NOT AUTOMATED: whether the look reads right to a person; a mild hearing may not
contain an angry Boyd at all - the search takes her strongest talking,
facing moment available.

---

### R63 - thumbnail words read like something a person says

2026-09-29, on "BROKE INTO CHURCH, JAILED" / "CROWBARRED CHURCH, LOCKED UP":
*"those thumbnails you just showed me are slop i need you to find out why and
fix the source issue"*. The cause was the act+outcome cover rule, which
produced comma-joined headline-speak. Covers are back to Moore's form: the
consequence ("8 MONTHS") or Boyd's cutting line when it stands alone.

CHECK: **AUTOMATED.** `locked_packaging.check_titles` refuses a comma-joined
C_banner or cover_text, a question as cover, and a cover with no word from the
hearing; both rejected texts are in `TITLE_PROMPT` as bad examples.
NOT AUTOMATED: whether the words sound natural beyond the comma test.

### R64 - know the whole case before making a thumbnail; the words must explain the picture

Nathan, 2026-09-29, after hand-worded long-form thumbnails built from the Short's
quotable lines: *"its retarded that youre going so strictly off the words like thats
your ownly context of the video?? youre supposed to knmow everything about the video
like the back of your hand then you make the thumbnail"* / *"because then you could
actually make it make sense"*. Earlier the same day: *"the guys thumbnail ... just
doesnt have good context or hook no ones gonna click on that"* ("THEN THIS IS YOUR
ATTORNEY"), and the winner he picked: *"the very first you are extreamly high is a
winning thumbnail"* - a line that tells the whole situation on its own.

Also that day: *"i wanted them to be just the defendant like how the other channels do
it ir how audit the court does it"*. The three-angle lock later that day made B the
before/after (how they walked in vs the consequence on camera); the defendant
alone, big, is B when there is no consequence on camera (spec/SPEC.md section 5).

RULE: before any thumbnail, a CASE_FILE.md for the hearing (whole hearing transcript +
frames looked at: story, outcome, shocking facts with timestamps, what we SEE, Boyd's
reactions, what the rival sold). Concepts come from the case file, not from a single
transcript window. Words may be a true caption, not only a quote. Every concept passes:
a stranger who never saw the video understands the situation from the image + words,
and the thumbnail must also work with NO title (Nathan 2026-10-01: *"the thumbnail
needs to be clickable by anyone don't go off of anchored rules"*; package_case vet
scores each slot with the title removed).
Style reference: `D:\Boyd Clips\boyd-brand\thumb_style_winner_2026-09-29.jpg` (one line
of tall condensed heavy type across ~90% width, lower band, two big faces).

CHECK: **NOT AUTOMATED.** Whether the words make sense to a stranger is judged by eye
and reported out loud every time. The existence of CASE_FILE.md next to the package is
checkable but not yet wired.

Approved 2026-09-29: *"yeah i like that do that from now on with the thumbnails"* / *"and titles"* -
the case-file method in spec/SPEC.md §5 is the default for every long-form title and thumbnail.

### R65 - only show a thumbnail you would click yourself

Nathan, 2026-09-29: *"dont even present me a thumbnail if you think its ass or retarded idc what the
pipeline rules say judge it and be honest and if you would click on it based off of that title and
thumbnail"*. Also: *"you have to be a normal person, look at the thumbnail, and title and understand
what youre about to watch"*; *"theyre all just retarded like youre almost trying to hard"*.

RULE: before presenting, look at each title+thumbnail at full and sidebar size as a stranger would.
Would you click? Do you know what you're about to watch? If not, fix or drop it; say out loud what was
dropped and why. Pipeline scores (click check, QC) are evidence only, never the verdict.

Nathan, 2026-10-01, on sneaker B "BEST SNEAKER STORE / IN THE WORLD" (repeat #2 after "BOUGHT IT FROM
KIDS" the same morning): *"Best sneaker store in the world is retarded because like I've said before if
there was person that's never seen a court clip before they should be able to understand what the video
is AND want to watch it"* - *"So remember that for this and the other thumbnails"*. Every long-form
thumbnail and every Short cover: a never-seen-court person knows it is a judge/courtroom, what happened,
and wants to watch. A held slot beats a filler one.

CHECK: partly automated (2026-10-01) - `tools/package_case.py` vet(): locked_packaging.CLICK_PROMPT (the
owner's test verbatim) judges A/B/C, Claude + Grok cold, before image credits; a slot under CLICK_MIN gets
up to 2 rewrites, then generate() refuses it (tests/test_case_package.py). The Short cover's click critic
carries the same prompt. **The verdict stays MANUAL** - my honest judgement, stated every time.
