# ChatGPT thumbnail guide (decision guide + prompts)
Written Dec 8, 2026 (CT). Nathan: thumbnails are made BY HAND in ChatGPT (newest image model), from the real court frames, and the approach must be chosen from the video's type, title and story. **Not through the API.** The build writes a filled-in version of this guide for every new video (`THUMB_PLAN.md` in the tray, see "How the build uses this").

## 0. What the research says (dated sources, read Dec 8, 2026)
| Source | What it gave us |
|---|---|
| OpenAI "Image prompting" guide for GPT-Image-2.6 (developers.openai.com/cookbook/examples/multimodal/image-gen-models-prompting-guide) | Say what must stay the same ("change only X", list identity/lighting/layout to preserve). Put exact text in quotes, describe position and typography, say "no extra text", check spelling. Ask for "photorealistic / real photograph" and name materials and lighting. Refine ONE thing at a time and repeat the details to preserve; re-state constraints if the image drifts. Identity pattern: "Do not change her face, facial features, skin tone... Preserve her exact likeness, expression, hairstyle, and proportions." Custom sizes are multiples of 16, ratio 1:3 to 3:1 (API example 1536x864 = 16:9). |
| OpenAI image generation guide (developers.openai.com/api/docs/guides/image-generation) | Current models are the GPT-Image-2.6 pair (Sunburst = precise/detailed edits, Flare = fast). ChatGPT picks its own version in the app: use whatever ChatGPT's image tool is today; ask it nothing about model names. |
| The Limitless Jess, "ChatGPT Images 2.0: prompts..." (Substack, 2026) | Template: "Use the uploaded image as the PRIMARY face and likeness reference... exact facial features, skin tone, hair, no stylisation of the face"; subject 40-50% of frame, clear high-emotion expression, face first then text then supporting visual; headline short and readable. |
| thumbnailmaker.so, "ChatGPT Thumbnail" (2026) | Order that works: shape, one subject, exact words, look, empty corner. Say "16:9 landscape (1280 x 720)" twice, because "landscape" alone can return 3:2. Words in quotes, 5 or fewer, "no other text anywhere". Name the skin ("natural skin texture, visible pores, real light") because the default is airbrushed. One specific emotion word. Keep bottom-right empty (video length badge). If the same word fails twice, generate with no text and add the words ourselves. |
| tipsmake.com, "How to Create a YouTube Thumbnail in ChatGPT" (2026) | Label the images ("Image 1 = judge, Image 2 = defendant"). Do not ask for "keep everything" and "add large text" at once: name the edit area. Refine one problem per turn: "Keep the image unchanged. Replace only the headline...". Check phone size: spelling, face = source, invented objects. |
| ChatCut, "GPT Image 2 prompts" (2026) | Leave the headline out of the first pass so a good face isn't regenerated to fix a typo; shrink to 320 px wide to test. |

**Rules that follow from this (apply to every video):**
1. Upload the real frames first; label them Image 1, Image 2, ... and say which face is whose.
2. Pass 1 = layout + faces, **no text**. Pass 2 = text only ("change only the text"). Pass 3+ = one fix per turn.
3. Always include: "Do not change facial features, skin tone, hair, glasses, age or expression of anyone. Same people as the references. No new people, objects, logos, watermarks, badges or extra text."
4. Ask for "photographic, natural skin texture, visible pores, real fluorescent courtroom light, no airbrushing, no glow, no HDR". That is the anti-slop line.
5. Ask for 16:9 twice ("16:9 landscape, 1280x720 proportions"). Download PNG. The tray step resizes to exactly 1280x720.
6. Quotes on the thumbnail are **verbatim words from the hearing** (`transcript quote found: yes`). Never "fake", "guilty", names, or a cause number. Defendant is accused until the record says otherwise.
7. Keep the bottom-right 15% free of text (YouTube's timestamp badge). Check at 320 px wide.
8. Source frames are 720p Zoom tiles (a face is ~60-120 px wide). ChatGPT will rebuild detail; that is why every prompt says to preserve likeness and why we upload the tight close-crops, not only the whole grid. Compare the output face with the reference before keeping it.

## 1. What winning rival thumbnails do (from the rival dataset)
Data: `rivals/RIVAL_CLIPS_DATASET.csv` (1,454 non-Texas-Trial-Tracker rows; 918 long-forms with views). Long-forms were bucketed into types by title keywords; views are not CTR and the buckets overlap. Median views of all rival long-forms: **8.7k**.
| Type (title keywords) | n | Median views | Best examples (views, id) |
|---|---|---|---|
| Lawyer clash | 63 | 27k | FAKE IMPOSTER ATTORNEY BUSTED (1.2M, `_2WLgHSoQp8`), BAILIFF FORCEFULLY REMOVES AGGRESSIVE ATTORNEY (520k, `fQiNbvWdaK4`), LAWYER SNAPS AT JUDGE! (261k, `4TeuvMbHPg0`), "HE WAS R*PED IN PRISON..." (339k, `cgId2rs5P2Q`) |
| Contempt / arrest | 22 | 52k | same bailiff video (520k), "THIS IS A COURTROOM." bubble (216k, `dNy2Z0Olkvc`), ARRESTED & BANNED (163k, `1VUCOlBw49U`), BACK AGAIN! Arrested Next Day (117k, `QQVzS1YWwDU`) |
| Judge clapback / lecture | 99 | 17k | SHE IS BACK ! 2 CASES (766k, `Q6l62iAgFKs`), ENTITLED BRAT ! BACK AGAIN !! (419k, `mstbuxfkTkM`) |
| Absurd / funny | 18 | 23k | wide odd-moment frame with no words (300k, `8ckIYOasNVs`), JUDGE BOYD VS CPS / IS ANYONE CHECKING ON KIDS? (257k, `Mp5WBBsNAd0`) |
| Emotional / crying / family | 161 | 8.6k | EVIL TO THE CORE / YOUR KID IS ...... (1.0M, `I2zGAorxwns`), BROUGHT MOM! HE'S BACK! (747k, `PfzL8EOMJNI`), purple quote boxes on the "low-cut blouse" excuse (580k, `1dgglHYIElw`) |
| Defendant meltdown / excuse / lies | 108 | 7.9k | ANOTHER COP BUSTED LYING (569k, `sMc9WotVuVc`), COPS BUSTED DELETING EVIDENCE! (459k, `hZciBJcDxNM`), SHE'S BACK MORE LIES! (229k, `DIF0ENDRAcI`) |
| Sentencing / outcome | 301 | 7.4k | "In Jail Since JANUARY?" (2.1M, `Z-v1pBtteCg`), "SOMETIMES SOMETHING IS SO HORRENDOUS, PRISON IS THE ONLY OPTION." (1.2M, `-30mGkPRRCE`), YOU ARE NOT LEAVING HERE ! (1.1M, `rYs2JFtIlJA`), defendant PANICS over sentence (1.1M, `aLLuJcxipBA`) |
Contact sheets I looked at: `/workspace/boyd-system/rebuild/thumbs/rival_study/sheet_<type>.jpg`. Only the thumbnails that downloaded are in them (23 of 35; Courtroom Time's didn't). What I saw, eyeballed, not measured:
- Every winner uses **real Zoom/court frames** (wide two-tile frames or one tile), not staged art, with **2-5 words of huge yellow or white caps** on a black or navy block, often with "!" or "?" or "BACK AGAIN".
- Faces: usually two, the judge on the right and the defendant/lawyer on the left, each 25-45% of the frame width; the top 2.1M one has two faces each ~40%. The judge's pose varies (pointing, hand on cheek, listening).
- Winners name the **role or the twist** ("ATTORNEY", "COPS", "MOM", "SHE'S BACK"), not the legal term. Losers (earlier study): labels and legal words; 8 of 10 long winners carried a first-person quote.
- Words complement the title: the title gives the story ("Judge Boyd SHUTS DOWN ... Attorney"), the thumbnail gives one punch word or the defendant's own line.

## 2. Decision guide: pick the recipe from the video
**Step 1. Classify** by the strongest thing a stranger would repeat to a friend (`THUMB_PLAN.md` does this from the title and transcript). If two fit, take the first in this priority: contempt/arrest > lawyer clash > defendant meltdown > judge clapback > emotional > sentencing > absurd. The second becomes the "also" (it can supply the words or the outcome).

| Type | Who is on it, and expression | Frame to pull | Words | Colors | Layout | Words vs title |
|---|---|---|---|---|---|---|
| **Judge clapback / lecture** | Judge large (35-45% width) mid-line, mouth open, eyes on the camera or the defendant; defendant smaller, reacting. | The second the judge says the punch line (peak mouth/eyebrows), not the calm lead-in. | Judge's own line, verbatim, 3-5 words, in quotation marks ("I DON'T SEE A TEAR"). | White or yellow caps, black outline; bar/box navy or black. | Judge one side, defendant the other, words on the empty third; judge facing inward. | Title gives case + outcome; thumbnail gives the quote. Never both. |
| **Defendant meltdown / excuse / lies** | The defendant, one face 45-55% of the frame, the exact face of the excuse (crying, shouting, smirk); judge small/blurred or off. | The frame mid-excuse, eyes up, mouth open. | The excuse verbatim or the twist ("MORE LIES!", 3-4 words). | Yellow on navy/black; red accent on the one key word. | One dominant face + words on the opposite half. | Title says who/what; thumbnail is the line they said. |
| **Lawyer clash** | Lawyer AND judge: lawyer gesturing/arguing (left), judge reacting (right). Each 30-40%. | The peak of the argument: hand up, mouth open, judge's raised eyebrow. | Role + verb, 2-4 words ("LAWYER SNAPS AT JUDGE!"), or his quote. | Yellow/white caps; red label chip for the warning. | Two faces facing each other with the words under or between. | Title names the case; thumbnail names the move. |
| **Emotional / crying** | The crying person alone, close, tears and eyes visible; judge small or absent. Never exaggerate the expression. | The most sincere frame, not the loudest. | Their line or a short question ("YOUR KID IS ......"), 2-4 words. | Warm white/yellow on navy; no neon. | Face fills a half; text on the other. | Title = story; thumbnail = the one line that breaks the heart. |
| **Sentencing / outcome** | Defendant (in jumpsuit if real) + judge, both big (~40% each), serious faces. | The moment the sentence is said or the second after. | The number or the verbatim ruling, 2-4 words ("3 YEARS" / "YOU ARE NOT LEAVING HERE"). | Yellow number on black/navy; one color for the number. | Defendant left, judge right, number in the lower third (not bottom-right). | Title says why; thumbnail carries only the number/ruling. Shorts may show the sentence; Nathan Dec 8. |
| **Absurd / funny** | The odd thing in the real frame (the object, the outfit, the pose) plus one reacting face. | The frame where the oddness is plain; wide shot is OK. | 0-3 words, or none; the line if funny ("IT'S JUST FOR FUN!"). | Bright yellow/white. | Wide real frame, circle/arrow only if the picture needs it. | Title explains; thumbnail shouldn't explain. |
| **Contempt / arrest** | The bailiff/handcuff moment OR the judge pointing; the person being removed visible. | The moment of movement (hand on the arm, finger point). | Action + role, 2-4 words ("ARRESTED NEXT DAY"). | Yellow/white on black; red label for the action. | Wide two-tile frame; words top or bottom, off faces. | Title gives who and why; thumbnail the action. |

**Universal checks (every type):** one focal subject, at most three elements including the words; face first, text second; eyes visible; phone-size test at 320 px; words verbatim and findable in the transcript; no names/cause numbers; no invented people or props; bottom-right free; the thumbnail does not repeat the title.

## 3. Routine (what a human or the build does per video)
1. Read the title and the transcript summary (plan.json: `title`, `narration`, `hook`, `facts`, `roles`).
2. Classify (table above). Write `type` and `also`.
3. Pick the recipe row: who, expression, frame moment, word style, colors, layout.
4. Choose reference frames: the build pulls the peak frames (judge + the person who carries the story) at the moment named in `thumb_quote.near`, writes native tile PNGs and close-crop 1920x1080 upscales into `thumb_refs/`.
5. Choose the words: from `thumb_quote` (verbatim), 2-5 words, never a repeat of the title.
6. Fill the prompt template below; the build writes it to `THUMB_PLAN.md`.
7. In ChatGPT: upload the refs in the listed order, paste PROMPT 1 (no text), then PROMPT 2 (text), then at most two follow-ups. Make 3 options (words A, B, C). Save PNGs into the tray folder `thumb_options/`.
8. Pick with the reviewer or a human using the 320 px check.

## 4. Reusable template (fill the <> parts)
PROMPT 1 (layout and faces, no text):
```
Make a YouTube thumbnail, 16:9 landscape (1280 x 720 proportions, not 3:2).
Use the uploaded images as the ONLY likeness references: Image 1 is <JUDGE ROLE + NAME>, Image 2 is <PERSON 2 ROLE>. Keep their exact facial features, skin tone, hair, glasses, age and expression. Do not stylize or beautify faces. No new people.
Layout: <LAYOUT FROM THE RECIPE ROW>. Faces large, <FACE SIZE>. Expression: <ONE WORD each>.
Leave a clean <WHERE> area empty for words. Keep the bottom-right corner empty.
Look: a real photograph from a courtroom video call, natural skin texture, visible pores, real fluorescent office light, high contrast, sharp eyes, no airbrushing, no glow, no HDR, no cartoon, no painting.
No text at all in this pass. No logos, watermarks, badges, extra objects.
```
PROMPT 2 (text only):
```
Keep the image exactly as it is: same faces, same pose, same background, same crop. Change only the text: add the words "<WORDS>" in <COLOR> heavy sans-serif capitals with a thick black outline, <WHERE>, as large as fits without touching any face. Spell exactly as written. No other text anywhere.
```
Follow-up A (face drifted): `Image <N> shows the real person. Make the face match it exactly (eyes, nose, mouth, skin tone, hair). Change only the face; keep everything else.`
Follow-up B (text wrong/small): `Change only the text: it must read exactly "<WORDS>". Make it 20% larger, keep the position, keep faces clear.`
Follow-up C (too glossy/clutter): `Remove anything that was not in the references (extra objects, glow, sparkles, gradients). Keep faces and text unchanged. Make it look like a plain photograph.`

## 5. WORKED EXAMPLE: this case (-a6B47V7sIk, 0:29:59-0:39:52)
- **Title now:** "She Hit a Man With Her Car, Then Stalled 10 Court Dates. Judge: 'I Don't See a Tear.' 2 Years Became 3". It already contains the quote, so the thumbnail must not repeat it. Suggested title if the thumbnail uses the tear line: "She Hit a Man With Her Car, Then Turned Down 2 Years. Judge Boyd Made It 3".
- **Story:** defendant, tearful, in court for the 10th time, turned down a 2-year offer that morning; judge: "I don't see a tear falling from your eye"; sentence 3 years. Hook, and the clash, are in the first 3 s.
- **Classification:** `type = judge clapback` (the quote is what a stranger repeats), `also = sentencing` (2 became 3). Defendant is crying but the cry is what the judge is rejecting, so the emotion row supplies the face, not the words.
- **Recipe:** judge (left) mid-line, large; defendant (right) tearful, large; two faces about 40% each; words = judge's verbatim line; yellow on the key word; no lawyer (he is stone-faced in every frame; he shows in the video, not the thumbnail).
- **Reference frames (exported):** `/workspace/boyd-system/rebuild/thumbs/refs/`. Upload in this order: Image 1 = `7_JUDGE_closecrop_t129.8_1920.png` (judge, tear line), Image 2 = `6_DEFENDANT_closecrop_t128.8_1920.png` (defendant, tears). Extras if you want a wider look: `1_JUDGE_peak...`, `3_DEFENDANT_peak...`, `5_ROOM_twoshot...`, `0_FULL_zoom_grid...` (layout only, never as a face reference). Native 626x328 tiles are included next to the upscales; the sources are 720p, so the faces are soft and ChatGPT will rebuild them: always check likeness.
- **Words (3 options):**
  - **A:** "I DON'T SEE A TEAR" (judge verbatim, 5 words; lead option). Yellow on "TEAR".
  - **B:** "TWO WAS A GOOD OFFER" (lawyer/judge verbatim, shows the twist; use if the title keeps the tear quote).
  - **C:** "3 YEARS" (the outcome, 2 words; use with a title that does not state the sentence).
- **PROMPT 1 (exact, paste after uploading Image 1 = judge, Image 2 = defendant):**
```
Make a YouTube thumbnail, 16:9 landscape (1280 x 720 proportions, not 3:2).
Use the uploaded images as the ONLY likeness references: Image 1 is the judge (a Black woman judge with a dark bob haircut and rimless-style glasses, in a black robe, speaking). Image 2 is the defendant (a young woman with short dark choppy bangs, tearful, in an olive-green top, microphone at her chin). Keep their exact facial features, skin tone, hair, glasses, age and expression. Do not stylize or beautify faces. No new people.
Layout: judge on the LEFT, defendant on the RIGHT, as if two video-call tiles side by side, each face large, about 40% of the frame width, eyes sharp and looking forward. Expressions: judge stern, mid-sentence; defendant tearful and anguished. Real courtroom backgrounds from the references: judge's flag and flowers on the left, courtroom ceiling lights on the right.
Leave a clean dark band across the lower third empty for words. Keep the bottom-right corner empty.
Look: a real photograph from a courtroom video call, natural skin texture, visible pores, real fluorescent office light, high contrast, sharp eyes, no airbrushing, no glow, no HDR, no cartoon, no painting.
No text at all in this pass. No logos, watermarks, badges or extra objects.
```
- **PROMPT 2 (text; option A):**
```
Keep the image exactly as it is: same faces, same pose, same background, same crop. Change only the text: add the words "I DON'T SEE A TEAR" in heavy white sans-serif capitals with a thick black outline, on two lines in the lower-left to lower-centre, as large as fits without touching any face, with the word "TEAR" in bright yellow. Put the whole phrase inside quotation marks. Spell exactly as written. No other text anywhere. Keep the bottom-right corner empty.
```
  (Options B/C: same prompt with `"TWO WAS A GOOD OFFER"` (emphasize "GOOD") or `"3 YEARS"` (yellow, bigger, two words only).)
- **Follow-up edits (use only if needed):**
  1. `Image 2 shows the real defendant. Make her face match it exactly (eyes, brows, nose, mouth, skin tone, short dark bangs). Change only her face; keep everything else the same.`
  2. `Change only the text: it must read exactly "I DON'T SEE A TEAR". Make it 20% larger, keep the position, keep both faces completely clear of text.`
  3. `Remove anything that was not in the references (extra objects, glow, sparkles, gradients, any added text). Keep faces and the words unchanged. It should look like a plain photograph.`
- **After ChatGPT:** save as `thumb_options/A.png`, `B.png`, `C.png` in the tray; the tray step makes 1280x720 JPGs under 2 MB and the reviewer picks.
- **Honest limits:** source is 720p; the defendant's face is the best close crop but still soft. If ChatGPT drifts the face twice, use PROMPT 1 with only the close-crop as Image 1 and "recreate this person" and compare at 320 px.

## 6. How the build uses this
`rebuild/thumbplan.py` (called by `build.py` for every long-form): classifies the type from plan.json, picks the peak frames, writes refs + `THUMB_PLAN.md` (type, also, who/expression/moment/words/colors/layout, the filled PROMPT 1 and 2, three word options, follow-ups) into the tray next to the video. The nightly tray gets it automatically.
