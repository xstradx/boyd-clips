# SHORTS & REELS CRAFT PLAYBOOK
Written 2026-12-08 (night) for the Texas Trial Tracker pipeline and for Codex. Topic: what makes a vertical short (YouTube Shorts, Instagram Reels, Facebook Reels) good and widely watched, in ANY niche. Judge Boyd is only one slice.

Honesty tags: **[OFFICIAL]** = platform doc or staff statement. **[MEASURED]** = we measured it ourselves on 28 downloaded hit Shorts (table below). **[3RD-PARTY]** = creator/vendor study, dated, read with bias in mind. **UNVERIFIED** = plausible but not proven. Nothing here is a guarantee of views.

Where the data lives (on the box: `/workspace/boyd-system/rebuild/research_shorts/`; on PC N: `C:\Users\natha\Projects\boyd-clips-rebuild\_xfer\research_shorts\`, not committed) (`REFERENCE_TABLE.csv`, `frame_grids_hooks/`, `per_video_grids/`, scripts). Our own Short measured with the same tools: row `OURS` in the table.

---
## 0. THE ONE-PARAGRAPH VERSION
A Short wins or loses in the first second (viewer swipes or stays), then on whether each next few seconds gives a reason to keep watching, then on whether the ending was worth it (replay / send to a friend). The *moment* (the funny, shocking, emotional or surprising thing) matters more than any editing trick: the biggest court Short in our sample (23.7M views) is ONE unedited 48-second shot from a Texas Zoom hearing. Editing's job is to remove everything that is not that moment, put the speaker's face big on screen, keep the words readable and perfectly timed, keep the sound clean, and never leave dead time. Amateur-looking = slow start, small faces, static stretches, mistimed or default-looking captions, audio that jumps at cuts, an ending that trails off.

---
## TOP 8 LESSONS (plain words)
1. The first second decides everything: start mid-sentence on the strongest line, with a one-line hook on screen. No intro, logo, or silence.
2. The moment beats the edit. Pick a moment a stranger reacts to in 3 seconds; then edit only to protect it.
3. Never let the picture sit still: change something every 3–8 seconds, never more than 10 seconds static.
4. Faces big and on the person talking. Cut to the reaction when the line lands.
5. Captions: 1–4 words, one line, one highlighted word, fixed band, never on a face or the platform buttons, timed to the exact spoken word, names spelled right.
6. Sound is half of "looks professional": −14 LUFS, no clipping, no clicks at cuts, constant room tone, J/L cut offsets, real laughs/ums kept.
7. Open a question early, pay it off at 55–85% of the clip, then hold the reaction and stop within ~1 second. No outro.
8. Add something that is yours (context line, analysis). Caption-only re-posts of someone else's footage are exactly what Meta and Instagram deprioritise and YouTube can call reused.

---
## 1. HOW THE PLATFORMS RANK SHORTS / REELS (what the official docs actually say)

**YouTube Shorts**
- Each Short is shown to a viewer; YouTube counts whether they **chose to watch or swiped away** ("Viewed vs. swiped away", "Shown in feed" are Studio metrics). Ranking uses % who chose to view, **average view duration, average % viewed**, then likes and post-watch **satisfaction surveys**. No required threshold is published. [OFFICIAL: YouTube Help "Search & discovery tips - Shorts"; "Understand your content performance for YouTube's recommendation system" (Appeal / Engagement / Satisfaction)]
- Distribution expands in waves while each new audience responds well, and stops when response drops; no hidden "quality score". [OFFICIAL staff via Creator Insider: Todd Beaupre, 2026-09-01; Todd Sherman 2023; Jenny Hoyos 2024-12 — reported by Fliki 2026-11-09, secondary]. Exact batch sizes, thresholds ("must hit 70% viewed") are folklore — **UNVERIFIED**.
- Since **2025-03-31** a Short view counts at every start/replay with no minimum watch; the old stricter count is "engaged views" and still drives monetisation. [OFFICIAL: YouTube Help, via ViewMade academy]
- YouTube says it normalises for length (a 15 s Short is not automatically beaten by 60 s). [OFFICIAL staff, Sherman]
- Monetisation: since **2025-07-15** "inauthentic content" (mass-produced / templated / repetitive) is ineligible; reused content (clips, compilations, reactions) can monetise only with **significant original commentary, substantive modification, or entertainment value**. AI use is allowed. [OFFICIAL: YouTube Help "channel monetization policies"; YPP Q&A thread 2025-07]

**Instagram Reels**
- Top three ranking signals: **watch time, likes, sends (shares via DM)** — watch the insights "average watch time, likes per reach, sends per reach". Likes weigh slightly more for followers, sends slightly more for non-followers. No published weights (any "sends = 5x a like" claim is **UNVERIFIED**). [OFFICIAL: Mosseri 2025-01-21; repeated on Colin & Samir 2026-10-26 per getkeyframes 2026-11-01]
- Originality: accounts that mostly post others' content are **not recommended to non-followers** (reels first; extended to photos/carousels 2026-04-30). Credit, watermark, minor crop, caption-only edits do not count as transformation; commentary / remix / own words do. Third-party watermarks can limit reach. [OFFICIAL: Mosseri; PetaPixel 2026-04-30; Instagram Creators FAQ + original-content guidelines]

**Facebook Reels**
- Meta's ranking page lists predictions for: how long you'll watch, whether you'll **watch vs skip**, **watch to completion**, keep watching more reels, plus engagement. Inputs include how many times the reel was watched to completion by others. [OFFICIAL: transparency.meta.com Facebook Reels, updated 2026-06-19]
- Original content gets priority; **"simply watching along, reacting, stitching clips, narrating what's on screen, adding borders / captions / speed changes" = unoriginal and deprioritised**. Original views+watch time on FB roughly doubled H2-2025 vs H2-2024. [OFFICIAL: about.fb.com 2026-03-13]
- Hook = text + visual + audio in the first few seconds; Meta tells creators to track **3-second views** and retention and A/B test hooks. [OFFICIAL: Meta Business "The Science of the Hook" 2025-12-15; Facebook for Creators post]

**What that means for us (derived):**
1. Everything is decided per viewer, per swipe. Seconds 0–1 decide "viewed vs swiped"; the rest decides average % viewed / completion.
2. Likes + sends + replays are the afterglow. A Short people forward ("you have to see this judge") beats a "good" Short nobody forwards.
3. **Originality risk is real for a clips channel on all three platforms.** A court clip with only captions is the exact "minor edits" pattern Meta/Instagram deprioritise and YouTube can treat as reused. Each Short needs visible added value (see R8 "Original value"). How strictly this is enforced on us is **UNVERIFIED**.

---
## 2. EVIDENCE BASE
**Our own measurement [MEASURED]**: 28 Shorts downloaded with yt-dlp (no cookies) from the user's PC (the box IP gets a YouTube bot-check; Instagram/Facebook downloads need a login and were skipped — Reels could NOT be measured directly; Shorts are used as the proxy, which is why platform differences are flagged). Niches: court/justice (7), challenge/stunt (4), reaction/streamer (4), commentary/explainer (5), podcast clip (3), storytime-acted (2), sports (3), interview/vox (1), debate (1). Views 0.13M – 665M (median ~3.5M; Hormozi at 0.13M is included as a *style* reference, not a hit). Note several "Shorts" are old viral videos re-uploaded as Shorts. Method: ffmpeg scene detection, YuNet face boxes, RapidOCR on frames every 0.25 s, faster-whisper word times (VAD on), ffmpeg ebur128 loudness. Limits: OCR text boxes mix captions with graphics (words-per-card is approximate); scene detection misses soft cuts, so we also report "change events" (scene score > 0.04 at 216 px) — a noisy proxy; 28 videos is a sample, not a study. All per-video numbers: `REFERENCE_TABLE.csv`.

**Dated third-party studies [3RD-PARTY]** (small samples, vendor interests — treat as hypotheses that our data partly confirms):
- PandaStudio "7 laws of retention editing", 22 top videos, measured 2026-07 (published 2026-07-04): speech or payoff by 2.5 s; something visibly changes every 3–8 s (median ~5); open a loop in 5 s and pay it off at 55–85% of runtime; shorts burn captions 1–6 words, one emphasis mechanism; keep fillers/laughs, trim between beats; graphics never cover a face; end on the payoff, no outro. Also "Ali Abdaal measured" (same site).
- ViralMint, 943 viral Shorts, 2026-10-25: **35% have no speech in the first 3 s** (visual/music carries the opening); when they talk, median first word at 0.1 s, 76% within 0.5 s; hook *wording patterns* (question/number/"you") did NOT separate a creator's hits from their flops (102 pairs) — **the idea, first image, payoff and timing decide, not formula phrases.**
- ShortLens, 575 Shorts / 18 channels, 2026-09-15: crossing 100% average-viewed (a loop) helped in 2 of 5 matched groups — a coin flip; do not engineer loops at the cost of the payoff.
- Academic preprint (OSF, "The Second Decision"): losing viewers in the first moments was *not* uniformly bad on "format" channels; losses after the 20% mark were mostly unrelated to views. Treat as UNVERIFIED, interesting only.
- Fix It In Post, 60 iPhone screenshots, 2026-10-08: UI covers on 1080x1920 — Shorts top 204 / bottom 378 / right column 175 px wide from y 1032; Reels top 234 / bottom 278 / right 135 from y 1077; FB Reels top 211 / bottom 220 / right 171 from y 993. Safe core ≈ y 260–1500, x 43–880. Captions y 1200–1450 is the lowest safe band.
- Audio guides (SoClip, UGCut, cut.express 2026): finish near **−14 LUFS integrated, true peak ≤ −1 dBTP**, duck music ~6 LU under voice (80–150 ms attack, 300–500 ms release).
- Dialogue-editing guides (Monk Creatives, FILMPAC, Epidemic Sound): cut at natural pauses/just before stop consonants, **6–12 frame audio crossfades**, continuous room tone under cuts, J-cut (next sound leads), L-cut (current voice continues over the next picture); don't crossfade every cut.
- AI-slop tells (Shootsta, Green Frog Labs, Crackly 2026): generic visuals unrelated to script, uniform 3–4 s cuts, drifting camera, flat voiceover cadence/wrong emphasis, mispronounced names, default-styled mistimed captions.
- Caption timing guides (BBC Subtitle Guidelines; noupload.tools / Rhinehart 2026): captions start at speech onset, never lead speech by >1.5 s, ≥ ~0.3 s per word, ~25 chars/line for 9:16.

---
## 3. WHAT THE 28 HITS ACTUALLY LOOK LIKE [MEASURED]  (n=28 unless noted; p25 / median / p75)

| Measure | p25 | median | p75 | Notes |
|---|---|---|---|---|
| Length (s) | 31 | 46 | 60 | 21 of 28 ≤ 60 s; shortest 7 s, longest 79 s |
| Speech starts (s) (23 spoken) | 0.0 | **0.0** | 0.0 | 21 of 23 start within 0.5 s; **5 of 28 are music/visual-only openings** |
| Words in first 3 s | 7.5 | 10 | 12.5 | median ≈ 200 wpm opening |
| Speaking rate (wpm) | 147 | 185 | 226 | fast, continuous; gaps are trimmed |
| Hard cuts / 10 s | 0.2 | 1.6 | 3.4 | some of the biggest hits barely cut |
| Visual change events / 10 s (>0.04) | 3.0 | 5.3 | 14 | noisy proxy (zooms, overlays, b-roll) |
| **Longest static stretch (s)** | 4.0 | **7.4** | 12.1 | p90 = 18 s. 18 of 28 never hold > 10 s |
| Median shot length (s) | 2.0 | 3.7 | 10.5 | |
| Face height / frame height (largest face) | 10.8% | 17.5% | 31.6% | podcast/talking-head clips 30–53% |
| Text/graphics on screen in first 1 s | | 23 of 28 | | title, label, caption, or lower-third |
| Burned captions/text ≥ 50% of the time | | 16 of 28 | | 12 do not (court/podcast/sports TV clips lean on picture + title) |
| Caption text height @1080 wide (px) | 51 | 68 | 104 | |
| Caption vertical centre (% of height) | 39 | 59 | 68 | mid-lower band; almost none hug the very bottom |
| Words per caption card | 2 | 2 (4 in heavily captioned) | 6 | 1–3 words for fast talkers |
| Caption cards per 10 s | 8 | 15 (20 if captioned) | 26 | |
| Integrated loudness (LUFS) | −24 | −16.6 | −13.4 | 11 of 28 in −18…−12; 9 are quiet (< −20, raw TV/news audio) |
| True peak (dBFS) | −7 | −1.3 | +0.2 | 9 of 28 clip above 0 dBFS — still hits; do not copy |
| Tail after last spoken word (s) | 0.4 | 1.2 | 5.8 | 13 of 23 end within 1.5 s of last word |
| First vs last frame similar (loop-like) | | 4 of 28 | | seamless loop is NOT the norm |

Reading the table (what is evidence, what is inference):
- **No single editing style.** Hormozi: 1 cut/10 s but big face (32%) + word captions. MrBeast: dense overlays, constant motion. Dhar Mann: acted, cuts to close-ups, thin small captions. Court TV clips: nearly raw. The *constants* are: the first second already has speech or an obvious visual event; faces are large when someone talks; nothing sits dead for long; text never fights the picture.
- **The raw moment can win alone**: Guardian "I'm not a cat" (23.7M, 48 s, 394th District Court Texas live-stream capture, zero cuts, text title only); WSJ "Father attacks daughter's killer" (15.9M, 47 s, almost no editing). When the event is that strong, over-editing hurts. When the moment is weaker (our usual case) pacing, framing and sound carry more of the load. (Inference.)
- Official/studio TV clips (Judge Judy, Judge Mathis, Divorce Court) use **multi-camera coverage cuts** every ~2–3 s that follow the speaker, with reaction shots; many have no captions at all and quiet audio. We cannot copy the multi-cam (our source is Zoom) but we CAN copy "show whoever is talking, cut to the reaction when the line lands".

Frame grids: `frame_grids_hooks/HOOKS_first3s_all_1..4.jpg` (every video, frames at 0, 0.5 … 3, 4, 5 s) and `per_video_grids/<id>_first16s_every0.5s.jpg`, `<id>_full_40frames.jpg`.

---
## 4. THE RULES (numeric targets). Priority order = how much each moves a swipe/retention decision.

### R1. The first second must already be the video. (hook)
- Speech starts **at 0.0–0.5 s** (21/23 hits) — first frame is mid-sentence. Never: logo, "hey guys", AI intro, title card with silence, fade-in, music sting before words.  [MEASURED + PandaStudio + ViralMint]
- Or a visual event/readable title in frame 1 if there is no speech (35% of viral Shorts open silent per ViralMint; 5/28 here) — then something must MOVE in the first second.
- The first sentence must be a **verdict, claim, question, tension or surprise** the viewer can't answer yet. For court: the judge's cutting line or the defendant's absurd claim, not procedure ("All parties in the matter of…" is the Woke-Zone/Judge-Judy style opening *that works only because the moment after it is wild*).
- Put a **hook line on screen in the first 1 s** (23/28 hits have some text in 0–1 s). One line, ≤ 8 words, in the graphics zone (upper area, never on a face), readable in 1 s; it should be the *question the video answers* ("She said she'd been crying. The judge didn't buy it."). Keep it up ~3–5 s or the whole video if it's a title (Johnny Harris keeps one title for the full video).
- Meta says text + visual + audio hook together. [OFFICIAL]

### R2. Open a loop, close it late.
- A reason to stay must exist by second 3 and the payoff should land at **~55–85% of runtime**, not at 95–100% and not at 20%. [3RD-PARTY PandaStudio; MEASURED partly — verify per video]
- Revealing the sentence early is allowed now (Nathan decision, tonight), so the loop for court clips is *how/why/how she reacts*, not "what is the sentence": show the sentence at ~70–80% then **hold the reaction** (face) for the last 1.5–3 s.
- Length: 20–45 s for a single exchange; hits run to 60 s only if every 5 s earns it. Cut anything that does not change the viewer's feeling. Target **p25–median: 30–46 s**.

### R3. Never let the picture sit dead. (pacing)
- Something visible must change **every 3–8 s** (median ≈ 5): hard cut to the other speaker/reaction, punch-in/out, b-roll/cutaway, caption emphasis moves are NOT enough alone, graphic overlay changes. Longest static stretch **≤ 8 s target, ≤ 10 s hard limit** (hit median 7.4 s, 18/28 ≤ 10 s). [MEASURED + PandaStudio]
- Use **motivated** cuts: cut when the speaker changes, on a reaction, on a key word. Not a metronome (uniform 3–4 s cuts = AI-slop tell).
- A slow punch-in (3–8% over 3–6 s) on a talking face is the cheapest "change"; reset it on each new sentence. A punch-in jump of 10–20% on an emphasised word is fine; do not do it more than ~1 per 3 s.
- Hard cuts alone ≈ 1.6 / 10 s median; do not conclude "cut less" — editors substitute zooms, overlays, shot changes.

### R4. Faces: big, eyes high, switch to whoever is speaking.
- Largest face height ≈ **18–32% of frame height** for talking shots (median 17.5, p75 31.6; podcast/talking head 30–53%). Under ~12% for the speaker = "tiny talking head" tell.
- Eyes at about the upper third of the frame (y ≈ 600–700 of 1920) and inside the safe core. Never cut off the top of the head badly; leave ~5% headroom.
- **Frame the person who is talking.** When the lawyer speaks show the lawyer. When the line lands on someone, cut/hold on their reaction 0.5–2 s. (Judge Judy/Mathis clips do this every 2–3 s.) Two stacked panels (judge/defendant) are fine only if the *speaker's* panel gets the bigger area or a punch-in, and the listener's panel is not a dead wide shot with a tiny face.
- Don't stack two panels where one is a wide room shot with a face < 10% — crop tighter (zoom into the face) or drop to single speaker framing.
- Keep a consistent crop within a shot; no drift/wobble; no mid-sentence reframes.

### R5. Captions: readable, exact, out of the way. (Shorts/Reels: burn in; long-form: no)
- Burned captions are normal in Shorts/Reels (16/28 here ≥ 50% of the time; PandaStudio 13/13 shorts). If a clip has none (12/28 in our sample, mostly raw TV/news/podcast), it won because the moment carried it — don't use that as a reason to skip them for a fast-talking, hard-to-hear court clip.
- **Cards of 1–4 words** (hit median 2, ≤ 6 hard cap), **one line**, ≈ 15–25 characters; cards change every ~0.4–0.9 s (≈ 15–20 cards per 10 s for continuous speech).
- **Text height ≈ 60–100 px at 1080 wide** (hit median 68, p75 104). Bold sans, white fill, dark outline/shadow, sentence case (or ALL CAPS if consistent). No box behind (Nathan dislikes the box; fine).
- **ONE emphasis mechanism**: highlight the single key word (colour) *or* bold, not both, not every word.
- Position: inside the safe core, **y-centre ≈ 45–62% of frame height** (hit median 59%, p25 39%), never below y ≈ 1500 px (platform UI), never covering a face. Fixed band for the whole video (don't jump around). On our stacked Shorts the seam is the home (Nathan rule); on single-shot long-form follow the old bottom band.
- **Timing: caption appears at the first phoneme of its first word (±0.05 s), disappears at the end of its last word (+0–0.15 s).** Never leads speech; never lags > 0.15 s. Each word ≥ ~0.3 s visible for fast talkers is impossible → group words, not slow speech. Words must be correct (names!): verify proper nouns against the case file.
- No flicker: when a caption changes there must be no frame with both or neither (unless a pause ≥ 0.3 s).
- Caption must never overlap the platform right-hand column (x > 880 at y > 1000).

### R6. Audio is half the edit.
- Finish at **−14 ±1.5 LUFS integrated, true peak ≤ −1 dBTP** (guides; YouTube normalises loud files down, so over-loud buys nothing). Hits range wildly (−26…−8 LUFS) because many are raw; **clipping (TP > 0) is an amateur tell**, not a hit trait.
- **No audible click/jump at any cut.** Cut on silence or just before a plosive; use **6–12 frame (≈ 0.2–0.4 s at 30 fps; 0.05–0.15 s for tight speech) audio crossfades**; keep a continuous room-tone bed under the whole video so cuts don't drop to digital silence (our gap RMS −49 dBFS = digital hush between cuts is a tell; a −50…−40 dBFS room tone floor is fine and constant).
- **J/L cuts**: let the next speaker's first word begin 4–8 frames *before* the picture cut (J), or keep the current speaker's voice 4–8 frames *over* the reaction cut (L). Picture and sound cutting on the exact same frame feels robotic.
- Music: optional and quiet. Podcast/court "dry" often wins (PandaStudio: dry podcast clips); if used: instrumental, −20…−24 LUFS under voice, ducked ≥ 6 LU under speech, no lyrics. A rising riser/whoosh only at a real transition, not every cut.
- Keep real texture (laughs, ums, breaths) — trim *between* beats, not *inside* sentences (PandaStudio Law 5). Smoothing stutters out of speech is how it starts to sound AI-made.
- No synthetic voiceover to open a real-court clip. Flat TTS cadence is the single strongest AI-slop tell (3RD-PARTY).

### R7. Ending: land and stop.
- Last 1.5–3 s = the completed payoff (the sentence + her reaction). **Cut within ~0.3–1.2 s after the last word** (median tail 1.2 s; 13/23 within 1.5 s). No "thanks for watching", no fade-out, no end card, no outro.
- Avoid ending mid-word or mid-breath (clipped last syllable is an amateur tell). Add a 4–8 frame audio fade-out of room tone only.
- Loops: only 4/28 hits loop seamlessly; evidence that loops help is a coin flip (ShortLens). Don't engineer one at the cost of the payoff. If the last line naturally rhymes with the first (judge's opening line returns in the sentence) that's a free loop.
- Replay/send triggers that cost nothing: a line people want to quote, a reaction face on the last frame.

### R8. Original value (platform rule, not style).
- Each Short must carry something we made: a 1-line context card ("Defendant violated probation 3 times"), correct case facts, analysis/commentary text or narration *in the creator's own voice*, a chosen sharp edit of the moment. Pure re-captioned court footage is the pattern Facebook/Instagram say they deprioritise and YouTube reviewers can call reused. Do not add fake AI narration to fix this — add genuine context. (Enforcement against us: UNVERIFIED.)
- No third-party watermarks. Native vertical 1080x1920, ≥ 1080 wide source scaling quality; avoid upscaled blur panels.

---
## 5. DO / DON'T (quick list)
DO
- Start on the strongest line, mid-sentence, with a one-line on-screen hook in 0–1 s.
- Show the speaker; cut to the reaction on the line that lands; keep face big (≥ 18% of frame height).
- Keep every static stretch ≤ 8 s; add a push-in or a cut.
- 1–4 word cards, one emphasised word, fixed band, exact timing, proper nouns verified.
- −14 LUFS, TP ≤ −1, crossfade every cut, room tone under all, J/L offsets.
- End 0.3–1.2 s after the payoff word.
- Add visible original value (context card, analysis).
- Hold (no cut) on an emotional face for 1.5–3 s after the key line — real footage preferred over a freeze frame.

DON'T
- Intro sting, logo, AI/TTS voice, slow fade-in, watermark, "like and subscribe".
- Center captions on a face; put captions in the bottom 420 px; use a box behind text (Nathan); highlight every word.
- Tiny faces, wide room shots as a "panel", two panels with the speaker's panel smaller.
- Dead static panels > 10 s; uniform metronome cuts; zoom every sentence.
- Clipped last word, clipped first word, silence gaps that expose the cut, loudness jumps between clips.
- Freeze-frame "reaction" that visibly freezes (reads as fake) — use a punch-in on live footage or skip.
- Spoiler-less mystery that never pays: open the loop and pay it.

---
## 6. AMATEUR / AI-MADE TELLS — checklist (a viewer feels these within 2 seconds)
1. Starts with anything other than the content (logo, silence, black, "intro", title card with no speech).
2. Opening line is procedure, not tension.
3. Speaker's face smaller than ~12% of frame, or the speaking person isn't the one on screen.
4. Picture does not change for > 8–10 s.
5. Captions: default font/placement, box behind, 5+ words, every word lit, changing position, appear before the voice or after it, misspelled names, flicker/double-lines, overlap a face or the UI column.
6. Audio: click/pop at a cut; digital silence between lines; loudness jumps; clipping; voice cut mid-vowel; music louder than speech; synthetic voice.
7. Cuts on the same frame for picture + sound everywhere (no J/L), metronome cut timing.
8. Visible seams: gap between stacked panels, mismatched colour/brightness between panels, different scale, blurred bars used as filler, dead black area.
9. Frozen frame passed off as a reaction; stutter/jump at a "smoothed" cut; picture jump in source left in.
10. Ending: trailing off, silence > 1.5 s, outro card, clipped last syllable.
11. Everything the same: every Short of the day has the same intro/zoom/caption beat pattern (template feel → "inauthentic/repetitive" risk on YouTube).
12. No identifiable "why this moment" — the Short is a random slice.

---
## 7. PRO TECHNIQUES WORTH COPYING
- **Speaker-follow framing**: cut/hold on whoever is speaking, reaction shot on the punchline (TV court clips every 2–3 s). Detect speaker by voice clusters + mouth motion (our `speakers.diarize`), not Zoom's green border.
- **J-cut / L-cut** (4–8 frames): next line's audio leads in; current voice carries over the reaction.
- **Audio crossfade 6–12 frames + room tone** at every dialogue cut.
- **Matched framing across cuts**: same eye-line height, same face scale for the same person each time they appear.
- **Withheld payoff** (Diary of a CEO style [3RD-PARTY]): title promises it, payoff lands 55–80%.
- **One emphasis system** (Ali Abdaal: mutating overlay; Hormozi: single-word emphasis; MrBeast: motion graphics) used consistently.
- **Reserved caption band** designed first; graphics fit around it (PandaStudio Law 6).
- **Punch-in as cut substitute** on talking heads.
- **Cut after the payoff word**; end on a face.

---
## 8. HOW EACH RULE CAN BE CHECKED AUTOMATICALLY (gate ideas; do NOT claim "ship" unless these pass)
Existing gates: `gates.py`, `reviewer.py`. Suggested new checks (all computable from the final MP4 + word timings; reuse `align.py`/`captions.py` data when available):

| # | Rule | Gate (pass condition) | How |
|---|---|---|---|
| G1 | First word ≤ 0.5 s | `first_word_start ≤ 0.5` and first frame not black (mean luma > 20) | word json + ffmpeg frame 0 |
| G2 | Hook text | OCR finds text in 0–1.5 s whose y-centre in 8–35% and not on a face box; ≤ 8 words | RapidOCR + YuNet |
| G3 | No dead stretch | longest span with scene-score ≤ 0.04 (216 px) ≤ 8 s warn / 10 s fail | ffmpeg select scene (see `change.py`) — add a zoom/motion measure for slow push-ins |
| G4 | Face size | speaker face height ≥ 18% of frame (warn < 14%) for ≥ 80% of speech time | YuNet per 0.25 s, match to active speaker |
| G5 | Speaker shown | at each speech segment the framed person == diarised speaker ≥ 90% of the time | `speakers.diarize` + face box in the active panel |
| G6 | Caption size/pos | OCR box height 60–100 px (1080-wide), y-centre 40–62%, never > y 1500, no overlap with a face box, x < 880 at y > 1000 | OCR + faces |
| G7 | Caption cards | words per card ≤ 4 (hard 6); card duration 0.25–1.6 s; no card with 2 lines | card json from the ASS file (exact, no OCR needed) |
| G8 | Caption timing | for every word: |caption_start − word_start| ≤ 0.08 s; |caption_end − word_end| ≤ 0.15 s | compare .ass events to whisper/aligned word json |
| G9 | Caption spelling | every capitalised token in captions ∈ case-facts name list or dictionary; no repeated card | text diff vs plan |
| G10 | Loudness | −15.5 ≤ LUFS ≤ −12.5, TP ≤ −1.0, LRA ≤ 6 | ffmpeg ebur128 |
| G11 | Cut clicks | at every cut time: RMS of 20 ms window across the cut doesn't jump > 6 dB and no sample discontinuity > threshold; audio xfade present (fade in+out at cut) | decode audio around cut_times |
| G12 | Room tone | no digital-silence run > 80 ms (RMS < −70 dBFS) inside the video | ffmpeg `silencedetect=n=-70dB:d=0.08` |
| G13 | J/L offset | ≥ 30% of speaker-change cuts have audio onset offset 3–10 frames from the picture cut | cut times vs word onsets |
| G14 | Ending | last word end → last frame in 0.3–1.5 s; last 0.3 s audio not clipped (fade-out ≥ 4 frames); no text card in last 1 s | word json + OCR |
| G15 | Panel gap / seams | for stacked layout: no uniform-colour row between panels; luma step at seam ≤ threshold; seam row identical across frames | per-frame row stats |
| G16 | Frozen-frame | consecutive 0.25 s frames with pixel diff = 0 and mouth audio present > 0.5 s = fail (unless declared hold ≤ 2 s) | frame diff |
| G17 | Template check | compare today's Short signature (caption style, hook pattern, cut count) to last 7 days; fail if identical in ≥ 4 of 5 | feed history |
| G18 | Payoff placement | payoff word (sentence/reaction key line from plan) at 55–85% of runtime (warn > 90%) | plan + word json |
| G19 | Added value | plan must include a context card or commentary element (non-empty) | plan json |
| G20 | Safe zones | no text/face edge within top 260 px or bottom 420 px or x > 880 (right column) | OCR + faces |

Metric scripts to start from (run with `/workspace/shorts_research/venv`; copies in `research_shorts/`): `measure.py` (all of the above in one pass), `change.py` (change events/static stretch), `ocr_only.py`, `aggregate.py`.

---
## 9. COURT / JUSTICE SLICE (one slice, not the whole thing)
- What won in our sample: the **moment + a title that states it** (“I’m not a cat” — Zoom filter lawyer; father attacks killer; Depp bodyguard laughing; "fastest Judge Judy case ever"). Absurdity, rage, humiliation, reversal, surprising honesty. Not procedure, not the sentence by itself.
- Clip shape: 15–50 s, starts mid-line, hold on the reaction, stop. TV shows use multi-cam cuts to the speaker/reaction; Zoom courts need punch-ins, speaker-follow and reaction holds instead.
- Pick test (derived): would a stranger understand and react within 3 s with no context? If the first 3 s need explaining, add the one-line hook text or pick a different moment.
- Titles/hook lines should name the tension, not the case number.

---
## 10. THINGS WE COULD NOT PROVE (UNVERIFIED)
- Exact ranking weights or "% viewed needed" thresholds on any platform.
- That seamless loops improve reach (ShortLens: coin flip).
- That caption style (font, box vs no box) changes reach; evidence here is only what hits look like, plus Nathan's taste.
- Instagram/Facebook Reels craft numbers specifically: we could not download Reels without login. We used YouTube Shorts as a proxy and Meta's own docs for ranking.
- Our face/OCR/caption counts carry detector error (OCR merges graphics and captions; scene detection misses soft cuts).
- That our channel would be treated as "unoriginal" — risk only.
- Audio of two reference downloads (Law&Crime Depp, WSJ father) read as silent/unmeasured: possibly missing audio tracks in the download.

---
## 11. GAP ANALYSIS: OUR CURRENT SHORT vs THE PLAYBOOK
File measured (not edited): `/workspace/boyd-system/rebuild/final/SHORT_-a6B47V7sIk_1799.mp4`, 1080x1920, 34.5 s, 30 fps. Measured 2026-12-08 with the same tools (row `OURS` in `REFERENCE_TABLE.csv`; `per_video_grids/OURS_*.jpg`). Good news first: speech starts at 0.0 s mid-line (strong hook), loudness −14.2 LUFS / TP −1.5 dBTP (in spec), no intro/outro/AI voice/box, caption size 76–92 px and 29 cards at about +0.06 s median vs word onsets (consistent with exact timing; whisper itself is ±0.1 s so "exact to the frame" is UNVERIFIED), captions sit on the seam and cover neither face.

Biggest gaps, in priority order:
1. **Dead picture for the whole clip (R3).** Zero cuts, 4 change events in 34.5 s (hit median ≈ 5 per 10 s ≈ 18 expected), longest static stretch **18.2 s** (hit median 7.4 s, p90 18 s; our limit 10 s). Nothing zooms, cuts or reacts, so viewers feel "a recording", the strongest amateur tell. Fix: speaker-follow cuts/reaction holds on the line that lands, slow push-ins that reset per sentence, a change every 3–8 s.
2. **Faces too small / wasted frame (R4).** Judge face ≈ 18.8% of frame height (acceptable, low-end). The **defendant is a wide room shot with her face ≈ 10% of frame height** (visual estimate; detector missed it — below the 12% "tiny face" tell), and the bottom **≈ 14.6% of the frame (y 1640–1920) is dead black/blur** that could give both faces ~15% more height. The crying defendant — the emotional payload — is the smallest thing on screen.
3. **No on-screen hook line, and the payoff comes at the very end (R1, R2).** Only a small red "THE DEFENDANT" label in 0–1 s; no sentence telling the viewer what the tension is. The key line "three years in prison" ends at 32.8 s = **95% of runtime** (target 55–85%), so the loop is closed at the last second with ≈ 1.7 s of tail and no reaction beat that you can see time for. Fix: one-line hook (≤ 8 words) in 0–1 s in the top graphics zone; put the sentence at ~70–80% and hold the live reaction after it.
4. **No original value on screen (R8 — platform risk).** The Short is captions over the court's own footage; Meta/Instagram name caption-only/minor edits as unoriginal and YouTube requires added commentary/context for reused footage. Add a real context line (who/what/why in the creator's own words) or analysis; do not add synthetic narration. (Enforcement on us UNVERIFIED.)
5. **Caption/audio polish vs pro practice (R5, R6).** Cards average ≈ 4 words (hit median 2, cap 4–6) at ≈ 10 cards/10 s (hit 15–20); caption y wobbles 850–866 px (should be fixed); no evidence of J/L cuts or crossfade at the speech trims — the audio edit points should be checked (G11–G13) and a constant room-tone floor guaranteed; ending is clean (1.66 s tail) but should be 0.3–1.2 s. Also one frozen-frame/hold must not read as fake.
Not gaps: opening line, loudness, no box, caption size, no outro.

---
## 12. SOURCES (with dates)
Official / platform
- YouTube Help: "Search & discovery tips – Shorts" (support.google.com/youtube/answer/11914225), accessed 2026-12-08.
- YouTube Help: "Understand your content performance for YouTube's recommendation system" (…/answer/16559650), accessed 2026-12-08.
- YouTube Studio announcement: "2 New Performance Metrics for Shorts" (Shown in feed; Viewed vs swiped away) — YouTube video WqWZq3vaNac.
- YouTube Help: "YouTube channel monetization policies" (…/answer/1311392) — inauthentic content update 2025-07-15; "Response to creator questions about YPP policies (July 2025)".
- Meta transparency centre: "Facebook Reels" AI system, updated 2026-06-19 (transparency.meta.com/features/explaining-ranking/fb-reels).
- Meta newsroom: "Rewarding Original Creators on Facebook", 2026-03-13 (about.fb.com/news/2026/03/…).
- Meta Business: "The Science of the Hook: How to Supercharge Your Reels Performance", 2025-12-15.
- Facebook for Creators: "Create – Best practices"; post "4 key insights to monitor" (2026-02-24).
- Instagram: Adam Mosseri, ranking signals video 2025-01-21 (via Social Media Today 2025-01-22); original-content / aggregator update, Mosseri video reported by PetaPixel 2026-04-30; Instagram for Creators FAQ & "Original Content Guidelines".
- YouTube staff statements via Fliki "YouTube Shorts Algorithm Explained" (updated 2026-11-09): Todd Beaupre (Creator Insider 2026-09-01), Todd Sherman (2023-08), Jenny Hoyos (2024-12) — secondary reporting.
Creator/editor/measurement studies [3RD-PARTY]
- PandaStudio (writepanda.ai): "The 7 laws of retention editing, from 22 top videos", 2026-07-04; "How to edit YouTube Shorts like Ali Abdaal, measured" (2026).
- ViralMint: "Do Viral Hooks Work? We Matched 102 Viral Shorts With the Same Creator's Flops", data 2026-10-25.
- ShortLens: "Is over 100% retention good on a YouTube Short?", measured 2026-09-15.
- OSF preprint "The Second Decision: Where Early Retention Loss Falls in YouTube Shorts" (doi 10.31235/osf.io/c2evy_v1) — not peer-reviewed as far as we could tell.
- getkeyframes.com: "How the Instagram algorithm works in 2026", checked 2026-11-01 (Mosseri 2026-10-26 quote, secondary). Buffer "How the Instagram Algorithm Works: Up-to-Date 2026 Guide". postd.ai "Instagram algorithm 2026".
- Fix It In Post: "How to Shoot Vertical Video That Survives the Reels, TikTok and Shorts Interface", 2026-10-08 (60-screenshot measurement, Sept 2026).
- Audio: SoClip "Audio for Shorts: Loudness, Clarity and Music"; UGCut "LUFS for TikTok, Reels and Shorts"; cut.express "How to Duck Music Under Voice" (2026).
- Dialogue editing: Monk Creatives "talking-head video raw rushes to final cut"; FILMPAC "5 tricks to seamlessly edit dialogue"; Epidemic Sound "J-cuts vs. L-cuts".
- Captions: BBC Subtitle Guidelines v1.2.5 (March 2026); noupload.tools "Captions for short video"; Rhinehart Studio "Captions for Shorts, Reels and TikTok".
- AI-slop tells: Shootsta "AI Slop Video", Green Frog Labs "AI Video Quality Checklist (2026)", Crackly "AI slop videos: how to spot".
Our measurements: `REFERENCE_TABLE.csv` (28 YouTube Shorts, downloaded 2026-12-08; video IDs and view counts inside).
