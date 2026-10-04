# Long-form intro engine — design brief

2026-09-06. Design only. Nothing built, nothing generated. Evidence cited is on
disk: `spec/RECORDS-API.md`, `src/boydclips/records.py`,
`research/reference/competitor/{EDITING_SPEC,VOICE_TARGET}.md`,
`docs/reference/LONGFORM-ANTIPATTERNS.md`, memory
`boyd-clips-production-rules` / `bodycam-channel-references`, and R49 in
`spec/NATHAN_RULES.md`.

**Goal.** A 20–35 s cold open per long-form: a hook from later in the hearing,
then a narrated, motion-graphic setup on real records — who this is, why they
are in court, what is at stake — then straight into the hearing.

**What already exists.** R49 renders `hook (3–9 s) → "COMING UP..." → sting
(2.6 s) → body` in one encode and checks it on the file. A 52 s document-card
opening was built in August (`scripts/build_open.py`, `doc_cards.py`,
`animate_docs.py`) and rejected twice: static, and the cards were invented.
Your words then: *"theres no motion at all?? ... the card is supposed to fly in
... slowly zoom in on the relavent thing and then actually highlight it"* and
real records, actual Texas statutes, real news footage, evidence photos, an
aerial view. Those two rejections are the spec's floor.

**Note on the body rules.** `CONTENT_SPEC` says the body has no music, no
narration, no zooms. This module adds all three *before* the body only. The
body stays the record. That is a SPEC amendment when built (SOT §4b.5).

---

## 1. Flow, source to finished intro

```
case key ──> transcript + video already on disk (work/<vid>/)
   │
   ├─ 1 FACTS      records API by cause number → fact sheet (each fact: value, source, url/time, confidence)
   ├─ 2 HOOK       3 candidate spans from the transcript, ruling block excluded → Nathan picks one
   ├─ 3 SCRIPT     narration drafted ONLY from the fact sheet (every sentence cites a fact id) → Nathan approves
   ├─ 4 VOICE      one TTS render → word timestamps (faster-whisper) → pronunciation diff
   ├─ 5 GRAPHICS   3–5 beats from a fixed template set, each beat bound to a real document + the narrated word it lands on
   ├─ 6 ASSEMBLE   hook → beats over narration → transition → re-entry line of the hearing → body  (one ffmpeg encode, sidecar json)
   └─ 7 CHECK      fact audit, PII, pronunciation, sync, motion, loudness, duration, no spoiler → contact strip → Nathan
```

Timing target (his 20–35 s): hook 4–8 s · narrated setup 14–24 s (a beat every
~5 s, which is what the reference channel measures at) · transition ≤ 1.5 s.
The sting either drops or moves to after the intro; your call (§9).

Re-entry rule (yours, 2026-08-11): after the hook, do not restart at the docket
call — cut in at the line that sets up the scene.

## 2. AI-decided vs deterministic

| AI (language model) | Deterministic / template |
|---|---|
| propose 3 hook spans with the quoted lines and why each works | exclude the ruling block; enforce 3–9 s, ≥ 30 s into body, ends on Boyd's line not the answer |
| draft the narration from the fact sheet | reject any sentence whose fact id is missing; word budget from the measured 176 WPM |
| choose which 3–5 facts carry the setup | which template each fact type uses (record card, charge card, statute card, court frame, map) |
| suggest the one-line "why keep watching" tease | tease may not contain the outcome vocabulary (sentence, years, denied, granted, prison, probation revoked) |
| — | all timing: card in/out, zoom, highlight start = narrated word time from whisper |
| — | fonts, colours, motion curves, safe margins, loudness, output size |
| — | every check in §7 |

The model never sees the internet, the ruling, or anything outside the fact
sheet and the pre-hook transcript. It writes; it does not verify.

## 3. Facts: what, where, and how verified

Every fact carries `value · source · retrieved-at · confidence (record / stated-in-court / press / unknown)`. **Unknown stays unknown: no card, no sentence.**

| fact | primary source | fallback | never |
|---|---|---|---|
| name, cause number | the docket call in the transcript (e.g. "The court is calling 2026 CR4753 State versus …") | hearings portlet by cause number (exact zero-padded form) | name-only matching — use the SID (`defendantSONum`) to join records |
| age | DOB from Jail Search → age on hearing date | — | the DOB itself on screen |
| charges, degree, statute, offence date | `Charges('{longCaseId}')` (ROA) | jail search `charges[]` | paraphrasing the charge |
| what they face | degree → Tex. Penal Code §12.32–12.35 range (fetched page, screenshotted) | plea cap / State's ask as **stated in court** (transcript, attributed) | guessing a range |
| priors / felon status | `DispositionEvents` (convictions) + Jail Search history (bookings back to 1989) | "the court was told he was on parole" (transcript, attributed) | calling a booking a conviction |
| probation / parole / custody now | `CombinedEvents` docket sheet; Jail Search `releaseDate == null` = in custody | said in court, attributed | — |
| bond, attorney, bondsman | jail-activity CSVs (7-day expiry — archive daily) | — | `Address1` (home address; stripped at ingest, `records._strip_pii`) |
| news coverage | firecrawl/yt-dlp search on name + county; anything read into the record in court | — | unverified social posts |
| photo of the defendant | a real frame from the hearing (always available) | mugshot via the SO-number email request (days; exact address UNCERTAIN in memory) | third-party mugshot aggregators |
| location / aerial | `out/source/map/` prototype (Esri z19 + OSM) | none | showing it unless the imagery licence is confirmed for monetised use (UNCERTAIN) |

Sheet is written to `config/cases.json[<CASE>].facts` and shown to you before
step 3. A fact you strike is deleted, not hidden.

## 4. Hook without spoiling the payoff

- **Payoff = the ruling and anything that reveals it**: the sentence, the
  number of years, granted/denied, "remain in custody", the deputy called up.
  Deterministic: the ruling block is located (last judge turns containing that
  vocabulary; for PERKINS it is recall 2, 7977–8387) and is off-limits for the
  hook, the tease and the narration.
- **Hook = the sharpest Boyd line before the payoff**, cut so it ends on her
  question or verdict-of-character, before the answer lands. Her line, not the
  defendant's (every on-screen line the reference channel uses is a judge
  question or imperative; your example: *"you shot somebody in the face"*).
- Candidates come from the transcript scored by the categories already in
  `tools/banger_digest.py` (confront, disbelief, family, sharp question), 3–9 s,
  ≥ 30 s into the body. Three are shown with their quoted lines. You pick
  (R50: read, not ranked). `judge_t` in `cases.json` stays the default.
- The tease after the hook opens a loop and does not close it: *"…but the
  State had already pulled the police report."* — never *"…and she gave him two
  years."*

## 5. Narration

- 45–75 words for 15–25 s at the measured reference pace (176–178 WPM). Short
  declarative sentences. Present tense for the hearing, past for the record.
- Order: who (age, charge, what they face) → why today (the motion / the plea /
  the violation) → the unresolved question the hook raised. No adjectives the
  record does not support; no "shocking", no "you won't believe".
- Every sentence maps to a fact id or a transcript timestamp; attributed claims
  are attributed in the copy ("his lawyer told the court…").
- Legal terms, dates, cause numbers and dollar amounts are the TTS failure
  points (VOICE_TARGET). Script spells them for speech ("twenty twenty-six C R
  four seven five three") and §7 checks them.
- Voice: one fixed preset, low-mid male, level and unhurried (reference: F0
  ~104 Hz, F0 spread ~3.5 st, pauses 250–340 ms). Same voice every video.
  Routes on this machine: ElevenLabs through the Higgsfield connector
  (`generate_audio`, `text2speech_v2` / `elevenlabs`, credits — preflight with
  `get_cost`), or a direct ElevenLabs account (none on this PC today). No local
  TTS installed. Any render is spend: one line first, then ask.
- Profanity in narration or on cards is censored (standing rule).

## 6. Motion graphics

- **Real documents only.** A card is a screenshot of the actual portal page,
  the actual statute page, the actual article, or the actual court frame —
  with the source's own branding visible. If the document does not exist, the
  beat does not exist.
- **A small fixed template set**, so every video looks like the same channel:
  `record-card` (document over a blurred copy of itself, slight rotation, fly
  in, slow push toward the relevant line, highlighter draws across it as the
  word is spoken), `charge-strip` (lower-third fact line), `court-frame`
  (the defendant in the room, slow push), `statute-card`, `date-card`,
  `map` (only if licensed). Measured reference values are the starting point
  (rotation ≈ 5°, hold ≈ 5–9 s, hard cuts, no dissolves, highlighter
  `#FDC501`), not law.
- **Timing is data, not animation-by-hand.** Each beat is `{template, asset,
  focus box, highlight box, narrated word → start time}`; the renderer reads
  word timestamps and lands the highlight on the word. That is the mechanism
  you asked for and the August build lacked.
- **Renderer options on this machine, untested for this job:** Playwright
  1.57 (installed) driving an HTML/CSS template to per-frame PNGs → ffmpeg;
  Remotion (not installed, no cost); Blender 5.0 (installed, proven for Animal
  Hospital, heavier). DaVinci Resolve: MCP servers run but `Resolve.exe` is
  not at the default path — UNCERTAIN. Recommendation for the test: Playwright
  + HTML templates, because the design system is then plain CSS you can look
  at in a browser and adjust without a render.
- Sound: CC0 whoosh/gavel already in `assets/sfx` (licence verified
  2026-08-11). Music bed under narration only, never under court audio
  (ANTIPATTERNS 1.2); source is your pick (none on disk).

## 7. Checks before an intro is accepted

Printed per intro; a failure is a refused build, not a warning.

1. **Fact audit** — every on-screen string and every narrated sentence resolves to a fact id with a source; nothing from the ruling block; nothing marked unknown appears.
2. **PII** — no home address, no full DOB, no victim or minor names.
3. **Pronunciation** — faster-whisper on the TTS output vs the script: names, cause number, dates, amounts must match; a miss re-renders that line only.
4. **Sync** — each highlight starts within ±150 ms of its narrated word.
5. **Motion** — every card beat shows measurable movement (the August `eval_open.py` M1/M3 push-in and motion-mean checks exist and were right; they were ignored, not wrong).
6. **Spoiler** — tease and narration contain none of the outcome vocabulary; hook span precedes the ruling block.
7. **Duration** 20–35 s; hook 3–9 s; re-entry lands on the chosen setup line.
8. **Loudness** — intro matched to the mastered body (−14 LUFS, −1.5 dBTP), no clipping across the transition.
9. **Text never over a face** in the hook or court-frame beats.
10. **Your eyes** — a frame strip in chat plus the file; nothing ships on a checker alone.

## 8. Simplest real test: PERKINS

Facts already in hand from the transcript: cause 2026 CR4753; sentencing after
a plea with a seven-year cap; State asked for seven; he told the court he was
on parole, driving without a licence, with a Glock that came back stolen; his
lawyer said he had been shot months earlier; an article dated 2025-09-12 was
read in court. Ruling (two years) exists and is off-limits.

1. Pull records by cause number (`records.py` §3/§8/§9 endpoints, paced) → fact sheet with sources → show you. ~1 hour, no spend.
2. Three hook candidates from the transcript with lines quoted (the "Well, let's Google" moment is one; the R49 default). You pick.
3. Narration draft, ≤ 70 words, every sentence tagged with its fact id. You approve.
4. One TTS render of the approved script (preflight cost first, then ask). Whisper it, diff it.
5. Four beats, hand-assembled once: court frame → charge card (real ROA screenshot) → statute range card → article card if the article is findable; highlights timed off the whisper words. Playwright/HTML templates.
6. Assemble with the existing R49 path extended (hook → intro → re-entry) and run §7.
7. Show you a frame strip + the file. Verdict goes in the verdicts ledger.

Automate only what survived the verdict. The second case (CLAYTON: MTR, two
violations pled true, ISF) proves generality before anything runs unattended.

## 9. Your calls

- Sting: keep after the intro, or drop it for the long-form.
- "COMING UP..." label: keep on the hook, or let the narration carry it.
- Narration route: ElevenLabs via the connector (credits) vs a direct account.
- Music bed under narration: yes/no, and the source.
- Aerial/map beats: only with a confirmed imagery licence — worth pursuing?
- Mugshot requests: send per case (days of latency) or default to the court frame.
