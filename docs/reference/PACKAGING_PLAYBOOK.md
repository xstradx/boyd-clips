# Packaging Playbook: titles and thumbnails for Texas Trial Tracker

Written 2026-09-29 from new research. It does not inherit the old pipeline's rules.
Data, scripts and the scored catalog are in `research/packaging_2026-09-29/`.

## TL;DR (read this if nothing else)

1. **Within a channel, packaging style barely moves views. The story does.** Each channel uses one thumbnail template, but its best video still gets 5x to 53x more views than its worst (p90/p10). Simple image features and title-style features show almost no correlation with views inside a channel (details in section 2).
2. **The one story trait that repeats across channels is status inversion.** Someone who is normally safe is the one in trouble: a lawyer, cop, nurse, teacher, "honor student", or the court itself. Titles like this win in 13 of 16 channels, and 10x outliers are twice as common (7.8% vs 3.9%).
3. **Concrete, odd detail beats generic verdict slogans.** Examples: "30 year old warrant", "9 months in jail waiting for treatment", "shirtless", "gold grills", "lawyer listed in the protective order". Slogans like "Judge Boyd SHOWS NO MERCY", "Dropped the Hammer" and "Then Said THIS" land right at channel median (1.0x).
4. **Real frames can win.** AI-staged scenes make up about half of the rival winners, and about half of the rival losers too. Real-frame thumbnails won 777K for a Boyd clip (Court Trials TV), 3.3M (Audit the Court) and 347K (Time Served). AI scenes are not the lever, and they carry policy and defamation risk.
5. **Our own channel proves the point.** 16 Boyd hearing long-forms had competent two-face thumbnails and got 34 to 623 views each. The Savanah Soto trial, a named murder case with local news interest, got 16K to 62K using the same craft. The bottleneck is the story and demand for it. The font is not the problem.

---

## 0. Method (so you can judge how much to trust this)

- **Channels (25 fetched, 18 scored).** Every channel that surfaced for "Judge Boyd" / "Judge Stephanie Boyd" searches (yt-dlp `ytsearch100`, 4 queries), plus large general court channels. I used `yt-dlp --flat-playlist -J --playlist-end 200` on each `/videos` tab, then kept long-form only (at least 3 min): 3,004 videos.
  - Boyd-heavy: Courtroom Time (courtroomtime), Court Trials TV Network, Court Of Justice, AmericanJusticeFiles, Boyd's Bench, Boyd's Court, Juridocs, Trial Tales, Courtroom Reality Network, Sovereign Files, Time Served Court Watch.
  - General: Law&Crime Network, COURT TV, Audit the Court, Courtroom Consequences (verified, 42 videos, median 874K), Judge Fleischer TV, Fleischer Files, Courtroom USA.
  - Dropped from scoring as too small or noisy (median under 100 views): SUSBITCHIOUS, Trial & Truth, Court Clash, Courtroom Justice TV. "Judge Stephanie Boyd" has only 5 full-stream uploads.
- **Outlier score.** Views divided by the median of the 25 neighbouring uploads on the same channel (±12 by upload order). This adjusts for channel growth. The 4 newest uploads per channel are excluded as too young. Flat playlists do not return upload dates, so the score uses upload order as a stand-in for age.
- **Studied set.** The top 3 and bottom 2 per channel by outlier score, plus the next-best overall: 60 winners and 36 losers. I downloaded maxres thumbnails, viewed all 96 at 640x360 in contact sheets, and viewed all 96 again at 168x94 (feed size). I also viewed a random 30 Boyd thumbnails from 6 rival channels at 168x94, and our own 20 long-form thumbnails.
- **Quantitative tests (all within-channel, so channel size cancels out).**
  - 28 title features and 13 story archetypes (regex), comparing the median outlier score with vs without each feature, per channel, pooled.
  - 8 image features on all 3,004 thumbnails (brightness, saturation, contrast, Haar face count and face area, red and yellow pixel share, edge density), Spearman correlation per channel.
- **What this cannot tell you.** Impressions and CTR are private, so every number here is views. Views are driven by impressions (the story, the audience's appetite, channel authority) times CTR (packaging). Nothing in this data separates the two cleanly. Where I say "cause", it is my judgement, labelled as such.

---

## 1. The data: videos studied

Style column: **AI** = AI-generated/staged scene (fake people, poses or expressions). **Real** = actual court or bodycam frame, sometimes with a real commentator. Profanity is censored. x = outlier score.

### 1a. Winners (42 of the 60 studied)

| # | Channel | Title | Views | x | Thumb words | Style | Why it won (my read) |
|---|---|---|---:|---:|---|---|---|
| 39 | Juridocs | Courtroom Stunned: Judge Finds Lawyer Listed in Protective Order | 621K | 621 | none | AI, 2 men in suits | Status inversion: the lawyer is the problem. No text needed. |
| 40 | Juridocs | The Judge Saw ONE Detail That Changed Everything | 1.7M | 378 | none | AI, bearded man in orange + lawyer | Pure curiosity gap. Probably an algorithm fluke; same template elsewhere does 1x. |
| 24 | Courtroom USA | Judge Fleischer NO MERCY: Sending Defendants to Jail \| Ultimate Compilation | 223K | 434 | GOES WITH YOU! + cuffs icon | Real, split | Compilation of the channel's strongest payoff (jail on the spot). |
| 0 | AmericanJusticeFiles | Honor Student's Priceless Reaction After Hearing a Massive Prison Sentence! | 715K | 217 | "I'M NOT GOING TO PRISON, JUDGE" | AI | Status inversion (honor student) + belief-vs-outcome. Thumb = her claim, title = the payoff. |
| 25 | Courtroom USA | He Tried to Be the Boss In Jail — Judge West Sends Him to Prison | 128K | 181 | HOW ABOUT PRISON INSTEAD? | Real, split, cuffed defendant | Real judge quote as thumb. Cuffs visible. |
| 51 | Trial Tales | She Spent 9 Months in Jail Waiting for Treatment — Judge Boyd Took Matters Into Her Own Hands | 221K | 170 | MOTHER BREAKS DOWN! | AI crying woman + AI Boyd | Injustice + Boyd as rescuer. Concrete number (9 months). |
| 26 | Courtroom USA | Lawyer FIRES Client In Court! Judge Fleischer Reacts | 376K | 112 | LAWYER FIRES CLIENT | Real, split | Status inversion / role oddity. Thumb repeats the title noun phrase. |
| 54 | Courtroom USA | Man Arrested for 30 Year Old Warrant, Causes Courtroom Confusion | 377K | 109 | 30 YEAR OLD WARRANT! | Real, split + "WOW!" bubble | Concrete oddity with a number. |
| 18 | Courtroom Reality | Judge Boyd Kept Asking "WHY?"... Then He Said THIS | 61K | 106 | YOU DID WHAT? | AI Boyd gasping | Curiosity + an exaggerated Boyd face (fabricated expression). |
| 55 | Courtroom USA | After His 5th DWI, Judge West Decides His Fate | 39K | 99 | His 5th DWI | Real, split | Repeat offence count = stakes. |
| 19 | Courtroom Reality | Judge Boyd Was Heartbroken After Learning Why This Father Hit His 2-Year-Old Son | 29K | 95 | HEARTBREAKING | AI, Boyd crying | Boyd emotion + question (why?). |
| 33 | Fleischer Files | I WAS STILL IN JAIL! — Judge Fleischer Exposes The Court's Massive Mistake | 753K | 80 | SHE WAS INNOCENT - WRONG ARREST / I WAS STILL IN JAIL! / COURT'S MASSIVE MISTAKE | Real, defendant circled | Institutional failure: the court is the villain. Too much text, won anyway. |
| 27 | Court Trials TV | MOTHER gets SHOCKED SHE is GOING to JAIL! Judge Boyd No Mercy! | 777K | 78 | YOU ARE NOT LEAVING HERE ! | **Real Boyd frame**, defendant between deputies | Custody on camera. Real Boyd quote. Yellow condensed type on a navy band. |
| 57 | Courtroom USA | She Denied It…Until Judge West Played the Video | 39K | 64 | I HAVE VIDEO | Real, split | Caught-lying with a concrete mechanism (the video). |
| 58 | Juridocs | Entitled Woman Thinks She Can Just Ignore Court Fees | 167K | 60 | I REFUSE TO PAY! | Real + red arrow | Belief-vs-reality. Her claim as the thumb. |
| 59 | Juridocs | Greedy Family Tries to Cheat a Victim, Learns a Brutal Legal Lesson | 195K | 48 | LIED UNDER OATH | Real, gallery person circled | Villain plus a moral payoff. |
| 21 | Courtroom Time | Judge Boyd Faces "Out of Control Visitor Mom" To a Shocking Sentence Outcome — Update | 281K | 48 | NASTY VISITOR MOM / UPDATE 2026 | AI scene + real Boyd face + red arrow | A gallery member (not the defendant) melts down. Sequel tag. |
| 6 | Boyd's Bench | RAP*D 5 Year-Old Brutally & Now Wants Probation — Judge Boyd Loses Control & Hammers Max Sentence | 48K | 44 | none | AI lineup | Outrage: heinous crime + asks for probation. |
| 9 | Boyd's Court | She Did a Crime So Atrocious Even The Lawyer Couldn't Talk About it—Judge Boyd Orders Sentence | 55K | 72 | none | AI lineup | Withheld crime (curiosity) + the lawyer's reaction as proof. |
| 41 | Juridocs | Judge DESTROYS Plea Deal: 5 Years Becomes 8 in Seconds! | 136K | 65 | NO MERCY FOR YOU! | AI-styled defendant + Boyd | Concrete numbers of the reversal (5 to 8). |
| 29 | Court Trials TV | Woman Shows Up Inappropriately Dressed for Court! Judge EXPLODES! | 290K | 37 | UPDATE | Real, bonnet and pyjama top visible | The outfit is the hook. You see it instantly. |
| 28 | Court Trials TV | DEFENDANT KEEPS ARGUING with Judge! GETS MAX PRISON! | 210K | 39 | none | Real, orange jumpsuit at podium | Defiance leading to consequence. Raw frame, no text. |
| 2 | AmericanJusticeFiles | Cocky Teen's Attitude Vanishes After Hearing a Massive Prison Sentence! | 173K | 24 | "BROKE 19 PROBATIONS!" + arrow | AI | Attitude arc. Thumb gives the fact, title gives the arc. |
| 7 | Boyd's Bench | Arrogant Boy's Attitude Vanishes After Hearing Massive Sentence | 150K | 33 | CAUGHT AGAIN! | AI, same man x3 (hoodie, suit, jumpsuit) | Costume-change arc (free clothes to jumpsuit). |
| 1 | AmericanJusticeFiles | She's BACK With NEW Food Stamp Fraud — Judge Drops MASSIVE Sentence! | 114K | 32 | "SHE IS BACK AGAIN!" | AI, same woman x3 | Return / sequel. |
| 49 | Time Served | Judge Gives Her One Chance—She Comes Back, PRISON | 190K | 15 | BACK IN CUFFS | **Real before/after** (street clothes, then jumpsuit crying) | The real-frame version of the costume-change arc. |
| 48 | Time Served | Prison Bully Hospitalizes Staff—Judge Gives Consecutive Years | 347K | 32 | none | Real, letterboxed wide frame | The story carried it. The thumbnail is plain. |
| 12 | Court Of Justice | Woman With 9 DUI's Thinks She'll Walk Free — Judge RIPS Into Her | 179K | 27 | PIECE OF SH*T! + red arrow | AI, smug woman arms crossed | Belief-vs-reality + number (9 DUIs). Same template also produced 424-view losers. |
| 13 | Court Of Justice | She Stole $150k From Widow's Life Savings — Judge RAGES & Slaps Max Prison | 128K | 19 | BIGGEST SCAMMER EVER! | AI | Villain with a concrete dollar figure. |
| 22 | Courtroom Time | Judge Boyd & Judge Simpson BUST Women Being NASTY in Zoom Court \| Top 6 | 313K | 26 | BUSTED HAVING $EX IN COURT!! | AI woman + real judges | Sexual taboo on Zoom. |
| 23 | Courtroom Time | Judge Boyd Faces "STUBBORN DAD" Who Fights the Lawyer and Makes It Worse With a Satisfying Ending | 231K | 23 | DAD ATTACK LAWYER / STOP!! / UPDATE | AI fight + real Boyd | Client vs his own lawyer. Promises a payoff ("satisfying ending"). |
| 3 | Audit the Court | Judge Orders Attorney's Arrest but it IMMEDIATELY Backfires! | 3.3M | 5.9 | Arrest him right now! + red arrow | Real frame | Status inversion (attorney arrested) + reversal. Sentence-case text with a yellow highlight. |
| 4 | Audit the Court | When a Cop's Testimony IMMEDIATELY Backfires in Court! | 1.4M | 5.4 | This cop was lying! + arrow | Real frame + real commentator | Status inversion (cop). |
| 5 | Audit the Court | This is What Happens When You Hire the RIGHT Attorney for the Job! | 1.6M | 4.3 | That is not the law! | Real + commentator | Competence porn: someone checks the system. |
| 30 | COURT TV | Kidnapped Girl's Rescue Uncovers Chilling Murder Tree | 656K | 24 | none (logo) | Real photos | Big named case. No text needed. |
| 42 | Law&Crime | Truth About Pastor's Wife: Mica Miller Case Reignites | 2.1M | 7.3 | none (logo) | Real photos | Named case + status (pastor). |
| 15 | Courtroom Consequences | Killers Who Showed NO Remorse in Court... | 7.2M | 13 | IT WAS WORTH IT (fake sign) | AI fabricated scene | Fabricated imagery on a compilation channel. Do not copy. |
| 46 | Sovereign Files | She Arrived High for Court — Judge Boyd SENTENCES Her to Prison on the Spot | 36K | 5.1 | SIX YEARS PRISON... NO MORE CHANCES! | Crying woman + Boyd (upscaled) | On-the-spot consequence with a number. |
| 45 | Sovereign Files | Child S*x Abuse Defendant Begged for Bond Reduction — Judge Boyd REFUSES Major Drop, Sets $130K | 10K | 18 | I CAN'T MAKE IT! + arrow | AI | Begging vs refusal. Dollar figure. |
| 35 | Fleischer Files | Judge Fleischer STUNNED After Defendant Cheats Ankle Monitor in Dead Body Case | 117K | 12 | THERE'S A DEAD BODY? / THIS GOT DARK FAST... | Real, defendant circled | Escalation twist inside a routine hearing. |
| 36 | Judge Fleischer TV | Judge Fleischer GOES BONKERS: "Third Case and I Revoke Everything!" | 20K | 12 | none | Raw Zoom screenshot | Title carries it. The raw frame is weak but a real quote is in the title. |

### 1b. Losers (22 of the 36 studied)

| # | Channel | Title | Views | x | Thumb words | Style | What went wrong (my read) |
|---|---|---|---:|---:|---|---|---|
| 64 | Boyd's Bench | Injured victim using deadly weapon --Judge Boyd Wants Maximum Sentence | 23 | 0.03 | none | AI lineup | Charge-sheet wording, no person or story. Same template as its 150K winner. |
| 65 | Boyd's Bench | Fight With Her Mother Over a Boyfriend Ends in Felony — Judge Boyd Reads Her To Filth | 58 | 0.02 | none | AI lineup | Low-stakes family spat. Identical look to the winners. |
| 66 | Boyd's Court | 7 Deadly Felonies 7 Probations & Now He Wants One Last Chance—Judge Boyd SLAMS Prison | 121 | 0.1 | none | AI lineup | Routine repeat offender + generic "SLAMS". |
| 67 | Boyd's Court | KILLING ONE RABBIT AND SNAKE—Judge Crushed Man With 8 Years | 69 | 0.1 | none | AI, 2 men in suits | Thumb shows nothing about the story (no animal, no defendant). |
| 68 | Court Of Justice | Attacking Judge Backfires Instantly — Gets MASSIVE Reality Check | 984 | 0.1 | I'M NOT GOING TO PRISON! + arrow | AI | Same claim-quote format as a 715K winner. Vague title ("attacking judge"?). |
| 69 | Court Of Justice | Ran Over Elderly Woman & Left Her To Die — Still Wants Probation \| Judge SNAPS | 424 | 0.07 | EVIL TO THE BONE! | AI smirking man in "NO WORRIES" shirt | Formula identical to winners. Story too similar to the channel's last 50. |
| 60 | AmericanJusticeFiles | Judge Sniffs Out "Predators" Posing As Perfect Family — INSTANT JUSTICE | 234 | 0.07 | none | AI | Vague accusation, scare quotes, no concrete fact. |
| 61 | AmericanJusticeFiles | MONSTER Denied Everything In Court — Then Judge Reads The Police Report | 124 | 0.04 | "JUST 10...Y E @R...0 L D" (obfuscated) | AI | Child-victim bait with obfuscated text. Likely suppressed or ad-limited; unreadable. |
| 90 | Sovereign Files | He Kissed a 7 Year Old & Asked to Kiss His P*nis — Judge Boyd TEARS Apart Excuses | 13 | 0.01 | 15 YEARS PRISON... NO MORE CHANCES! | AI + Boyd | Graphic child-sex detail in the title. Almost certainly limited distribution. |
| 91 | Sovereign Files | She Kicked a Cop With Steel Toed Boots — Judge Boyd DESTROYS Her Excuses | 35 | 0.01 | RAN FROM COPS... CAUGHT ANYWAY. | AI + Boyd | Same template as its 36K winner. Thumb text says a different story from the title. |
| 72 | Courtroom Reality | Sovereign Citizen Says "I Don't Understand"… Judge's Response SHUTS It Down Instantly | 25 | 0.2 | STOP PLAYING! | AI | Wrong judge for the channel's audience (not Boyd). Generic words. |
| 74 | Courtroom Time | Judge Boyd SLAMS an Out-of-Control Veteran Case Then Top 4 Military Court Moments Explode | 2.5K | 0.2 | CRAZY MILITARY | AI arrest + Boyd | Sympathetic defendant (veteran) framed as a villain. Mushy "Top 4" stacking. |
| 75 | Courtroom Time | Judge Tortured By Exhausting FAKE LAWYER Playing Games In Court | 1.1K | 0.1 | FAKE LAWYER + arrow | AI | "Exhausting" / "tortured" promises a tedious watch. |
| 76 | Courtroom USA | Defendant Changes His Mind Before Pleading Guilty, Judge Fleischer Reacts | 1.8K | 0.2 | CONFUSED DEFENDANT | Real | Nothing at stake. A "reacts" title with no stated act. |
| 77 | Courtroom USA | Lawyer GRILLS Detective For Allegedly Mishandling Investigation | 116 | 0.2 | CALLED OUT | Real, faces tiny | Procedural. No readable face at feed size. "Allegedly" drains stakes. |
| 78 | Court Trials TV | JUDGE SENDS VETERAN with PTSD to PRISON! | 3.4K | 0.2 | I SERVED MY COUNTRY | Real wide frame | Audience sympathy runs against the framing. Wide shot, tiny faces. |
| 79 | Court Trials TV | Sovereign Citizen Gets Window Smashed by State Trooper! | 946 | 0.1 | ARRESTED ! | Bodycam | Off-niche for a court channel. |
| 82 | Fleischer Files | Defandent Misses Court 3 Times — Judge Fleischer Sends Him To Jail On The Spot | 589 | 0.2 | JAIL ON SPOT | AI judge with gavel, no defendant | Judge-only thumbnail: no conflict and no second person. Typo in title. |
| 83 | Fleischer Files | It's So Hard to Be a Black Man Today… Judge Fleischer Full Court Moment | 2.5K | 0.1 | NOT EVEN FOR JESUS | AI Jesus + judge | Judge-only, gimmick imagery. Title does not say what happens. |
| 84 | Judge Fleischer TV | Defiant Defendant Refuses Lawyer & Argues With Judge in Court! | 1.0K | 0.3 | ARE (burned subtitle) | Raw Zoom grab | "Random frame grab" with no emotion. |
| 86 | Juridocs | 10 Years Later: Courtroom Shock as Dad Demands Paternity Test! | 923 | 0.1 | none | Real CCTV wide, faces unreadable | No face, no emotion. The story idea is fine but invisible in the thumbnail. |
| 88 | Law&Crime | Drunk Cop Gets Behind the Wheel: Police | 48K | 0.1 | none | Bodycam + mugshot | Status inversion without a crime anyone will remember. Even L&C's floor is 48K. |

---

## 2. What the numbers say (tests, not opinions)

**Test of the prior claim "no simple image feature predicted views; case selection mattered most": the image half HOLDS. The "case selection" half is supported indirectly.**

| Test (within channel, 18 channels, 3,004 videos) | Result |
|---|---|
| Brightness, saturation, contrast, red share, yellow share | Median Spearman rho between -0.05 and +0.03. Sign flips across channels. **No effect.** |
| Face count / face area (Haar) | rho +0.06 / +0.02, positive in 12/18. **Negligible.** |
| Edge density (proxy for text or busyness) | rho +0.04, positive in 14/18. **Negligible.** |
| Title ALL-CAPS words, "!", quotes, dash/pipe two-part, length over 70 or under 50, ellipsis, digits, emoji | 0.88x to 1.02x. **No effect.** Quotes (0.91x) and emoji (0.88x) lean slightly negative. |
| Insult labels (entitled / arrogant / Karen / punk / monster / nasty) | 1.00x. **No lift**, even though every rival uses them. |
| Violent judge verbs (SLAMS / DESTROYS / RIPS / SNAPS / HAMMERS) | 1.00x. **No lift.** |
| Profession / status in title (lawyer, cop, nurse, teacher, pastor, honor student, court's mistake) | **1.19x, positive in 13/16 channels. 10x-outlier rate 7.8% vs 3.9%.** Strongest signal found. |
| Reaction words (shock, breaks down, cries, regret, vanishes) | 1.11x, positive in 12/16. Weak but consistent. |
| "Update" / "Part" / return | 1.38x, but only 2 channels. Suggestive. |
| Duration | rho +0.08, positive in 13/18, stronger (+0.2 to +0.34) on real-frame channels. Weak. |
| Spread within a channel with a fixed template | p90/p10 = 5x to 53x. The template is constant, so the variance comes from something else: the story, and what the algorithm does with it. |
| AI-staged vs real thumbnail | ~30/60 winners AI, ~20/36 losers AI. **AI does not separate winners from losers.** |

What I conclude: packaging style (colour, caps, font, arrows, AI polish) is table stakes and not a differentiator. The same template produced 179K and 424 views on Court Of Justice, 150K and 23 views on Boyd's Bench, and 313K and 1.1K on Courtroom Time. The one packaging-adjacent signal that survives is **what kind of person and situation the title names**. That is story selection surfaced through the title, which is why "case selection matters most" and "the title names the situation" are the same finding seen from two sides.

**Our own channel (Texas Trial Tracker), for context.** 16 Boyd hearing long-forms using a polished two-face + yellow-caps template got 34 to 623 views (median about 110). Four Savanah Soto trial long-forms, with similar craft, got 16K to 62K. The best Boyd hearing (623) was "Judge Boyd Offered a Cop 30 Days in Jail", which is status inversion (n=1, anecdote only).

---

## 3. Principles, ranked by evidence strength

**Strong** = holds within channel across many channels, or across the whole studied set. **Medium** = repeated across several channels but small n. **Weak / judgement** = my belief from viewing, not measured.

### P1 (strong). Choose the hearing for its situation first. Packaging multiplies a story; it cannot rescue a dull one.
- Court Of Justice, one template: "Woman With 9 DUI's Thinks She'll Walk Free" got 179K. "Ran Over Elderly Woman... Still Wants Probation" got 424.
- Our channel: the Soto trial got 62K. "Judge Boyd Questions His Stolen Phone Excuse" got 52. The craft was the same.
- Boyd's Bench: 150K vs 23 with the same AI-lineup template.
- Cause or correlation: I believe this is causal. A template held constant is a natural control. The residual is story plus algorithm luck.

### P2 (strong). Status inversion is the most reliable story trait. The person in trouble is someone who is normally safe.
- "Judge Orders Attorney's Arrest but it IMMEDIATELY Backfires!" (3.3M, Audit the Court)
- "Courtroom Stunned: Judge Finds Lawyer Listed in Protective Order" (621K, 621x)
- "Honor Student's Priceless Reaction After Hearing a Massive Prison Sentence!" (715K, 217x)
- Also: "Lawyer FIRES Client" (376K), "I WAS STILL IN JAIL! — ...Court's Massive Mistake" (753K), "Judge Boyd Delivers Her First LIFE SENTENCE After a Lawyer Tries to Remove Her From the Case" (179K).
- Measured: positive in 13/16 channels, and it doubles the 10x-outlier rate. Correlation. I believe it is partly causal, because novelty is what earns a click from a viewer who has seen 500 "Judge SLAMS defendant" videos.

### P3 (strong). One concrete, odd, checkable detail beats any adjective.
- "Man Arrested for 30 Year Old Warrant" (377K, 109x): the thumb is just "30 YEAR OLD WARRANT!"
- "She Spent 9 Months in Jail Waiting for Treatment" (221K, 170x)
- "Woman Shows Up Inappropriately Dressed for Court!" (290K): the bonnet and pyjama top are visible in the frame.
- Also: "Pregnant Repeat Thief... Judge Boyd Pointed Out the Gold Grills" (17x), "He Shows Up SHIRTLESS…" (146K, 12x), "5 Years Becomes 8 in Seconds" (65x).
- Counter-evidence: generic slogans ("NO MERCY", "Dropped the Hammer", "Then Said THIS", "INSTANT JUSTICE") measured 1.00 to 1.02x.

### P4 (strong). Style tokens are neutral. Do not spend effort on them, and do not treat them as a rule.
- ALL CAPS, "!", insult labels, SLAMS/DESTROYS verbs, red, yellow, arrows, saturation, face size: all measured about 1.0x or rho about 0.
- Winners exist with zero text (Juridocs 1.7M and 621K, Time Served 347K, Court TV 656K, Law&Crime 2.1M) and with three text blocks (Fleischer Files 753K).

### P5 (medium). The thumbnail needs a readable human face showing a readable emotion or state. Judge-alone and wide shots lose.
- Losers: Fleischer Files "JAIL ON SPOT" and "NOT EVEN FOR JESUS" (judge only, 589 and 2.5K); Juridocs paternity test (CCTV wide, 923); Courtroom USA "CALLED OUT" (faces tiny, 116).
- Winners nearly all show the defendant or the person in trouble at chest-up size, plus a second face (judge or lawyer) or a visible state change (cuffs, jumpsuit, tears).
- Exception: Time Served 347K was a wide frame. The story was strong enough.

### P6 (medium). The before/after "costume change" (free clothes to jumpsuit or cuffs) is a repeatable winning layout, and we can do it with real frames.
- Time Served "BACK IN CUFFS" (190K, real frames: street clothes, then jumpsuit crying)
- Boyd's Bench "CAUGHT AGAIN!" (150K, AI)
- AmericanJusticeFiles "SHE IS BACK AGAIN!" (114K, AI)
- Court Trials TV "MOTHER gets SHOCKED SHE is GOING to JAIL!" (777K): the moment of custody between deputies.

### P7 (medium). Split thumbnail text from title text: the thumb states the claim or fact, the title states the arc or outcome. Repeating the one key noun is fine.
- Complement: thumb "I'M NOT GOING TO PRISON, JUDGE" + title "...Reaction After Hearing a Massive Prison Sentence" (715K). Thumb "BROKE 19 PROBATIONS!" + title "Cocky Teen's Attitude Vanishes..." (173K). Thumb "I REFUSE TO PAY!" + title "Entitled Woman Thinks She Can Just Ignore Court Fees" (167K).
- Repeat also works when the phrase is the oddity itself: "30 YEAR OLD WARRANT!", "LAWYER FIRES CLIENT", "His 5th DWI" (all Courtroom USA winners).
- Loser tell: the thumb text contradicts or drifts from the title. Sovereign Files "RAN FROM COPS... CAUGHT ANYWAY." on a title about kicking a cop (35 views).

### P8 (medium). Sequels and returns ("UPDATE", "She's BACK") over-perform.
- "Judge Boyd Faces 'Out of Control Visitor Mom'... — Update" (281K, 48x)
- "UPDATE Judge Boyd SHE IS BACK! ARRESTED the NEXT DAY!!" (75K, 12x)
- "Judge Gives Her One Chance—She Comes Back, PRISON" (190K)
- Measured 1.38x, but in only 2 channels. Boyd's docket has repeat appearances, which gives us a natural series.

### P9 (medium). Sympathy framing, where Boyd helps or is moved, is under-used and wins on the channels that try it.
- "She Spent 9 Months in Jail Waiting for Treatment — Judge Boyd Took Matters Into Her Own Hands" (170x)
- "Judge Boyd Was Heartbroken After Learning Why This Father Hit His 2-Year-Old Son" (95x)
- "Judge Boyd Listened to His Family... Then Made a Heartbreaking Decision" (46x)
- Measured sympathy archetype: 1.12x overall. Veteran-as-villain framing lost twice (0.2x, Courtroom Time and Court Trials TV).

### P10 (weak / judgement). At feed size (168x94), only one text block of 2 to 4 words survives, and a solid band behind it survives best.
- Verified by viewing: "YOU DID WHAT?", "NASTY VISITOR MOM", "BACK IN CUFFS" and "30 YEAR OLD WARRANT!" read at 168px. Two-line captions ("SIX YEARS PRISON... NO MORE CHANCES!") and burned subtitles did not.
- Not measured against views (text presence showed no effect). Treat it as a legibility floor, not a growth lever.

### P11 (strong, as risk). Graphic child-sex details and obfuscated text ("@R...0 L D", "P*nis") sit at the very bottom.
- Sovereign Files 13 views; AmericanJusticeFiles 124.
- Likely suppression or limited ads. Correlation, but the policy mechanism is known (see LONGFORM-ANTIPATTERNS 1.10, 2.1).

---

## 4. Title formulas

### Win (use these shapes; fill them with a true, specific detail)

| Formula | Real examples | Notes |
|---|---|---|
| **[Normally-safe role] + [does the wrong thing] — [Judge] + [consequence or reversal]** | "Judge Orders Attorney's Arrest but it IMMEDIATELY Backfires!" (3.3M) · "Lawyer FIRES Client In Court! Judge Fleischer Reacts" (376K) · "Judge Boyd Offered a Cop 30 Days in Jail. He Took the Conviction." (ours, 623, our best hearing) | Our strongest shape. Roles: lawyer, cop, nurse, teacher, pastor, CPS worker, honor student, veteran-in-uniform (careful), the court itself. |
| **[Label + number] Thinks [belief] — Judge [response]** | "Woman With 9 DUI's Thinks She'll Walk Free — Judge RIPS Into Her" (179K) · "Lady Thinks She's Innocent Because She Was the Getaway Driver" (96x) · "Entitled Woman Thinks She Can Just Ignore Court Fees" (167K) | The belief must be something the viewer instantly knows is wrong. |
| **[Concrete odd fact] as the whole premise** | "Man Arrested for 30 Year Old Warrant, Causes Courtroom Confusion" (377K) · "She Spent 9 Months in Jail Waiting for Treatment — Judge Boyd Took Matters Into Her Own Hands" (221K) · "He Shows Up SHIRTLESS… Then Judge Boyd Delivers 30 Years" (146K) | Odd fact first. Judge name second or not at all. |
| **[Attitude] + Vanishes / Reaction after [sentence]** | "Honor Student's Priceless Reaction After Hearing a Massive Prison Sentence!" (715K) · "Cocky Teen's Attitude Vanishes After Hearing a Massive Prison Sentence!" (173K) | Promises a visible face change. Only use it when the footage has that face change. |
| **Numbers that show a reversal** | "Judge DESTROYS Plea Deal: 5 Years Becomes 8 in Seconds!" (136K) · ours: "The State wanted two years. Her lawyer wanted 180 days. Judge Boyd gave neither." (381, a good shape on a weak story) | Two numbers beat an adjective. |
| **Return / sequel** | "She's BACK With NEW Food Stamp Fraud" (114K) · "Judge Gives Her One Chance—She Comes Back, PRISON" (190K) · "...— Update" (281K) | Link Part 1 in the description and an end screen. |
| **Named case (trials)** | "Christopher Preciado Found GUILTY — Reaction & Family Impact Statements \| Savanah Soto Murder Trial" (ours, 62K) · "Truth About Pastor's Wife: Mica Miller Case Reignites" (2.1M) | Search demand does the work. Put the case name in the title. |

Length: winners span 45 to 100 characters, and length measured neutral. Keep the hook inside the first ~50 characters, because mobile truncates the rest.

### Lose (stop doing these)
- **Slogan with no situation:** "Judge Boyd SHOWS NO MERCY", "...Then DROPPED THE HAMMER", "Judge Boyd Had ENOUGH…", "Then Said THIS". These sit at 1.0x, and a Courtroom Reality mid-pack full of them got 100 to 480 views.
- **Charge-sheet language:** "Unauthorized Use of a Vehicle — Judge Boyd's Final Warning Was Unforgettable" (0.95x). "Injured victim using deadly weapon --Judge Boyd Wants Maximum Sentence" (23 views).
- **Compilation stacking in one title:** "...Then Top 4 Military Court Moments Explode" (0.2x). "Top 5 Wild Court Moments" is Courtroom Time's median format, not its winner format.
- **Graphic or obfuscated sex-crime detail:** 13 to 124 views, plus a policy risk.
- **Understated sentence-case on low stakes (our recent style):** "He says his family was murdered. Judge Boyd checks." (78). "Judge Boyd Questions His Stolen Phone Excuse" (52). The tone is fine. The problem is that the situation is small and the title does not show stakes (years, custody, a role).
- **Sympathetic defendant framed as the villain:** "JUDGE SENDS VETERAN with PTSD to PRISON!" (0.2x).

---

## 5. Thumbnail layouts

### Layouts that win (in order of fit for us)

1. **Two-face conflict, real frames.** Person-in-trouble on the left (chest-up, readable emotion); Boyd on the right, cropped from the bench cam at a moment she is actually speaking. One 2-to-4-word text block on a solid band (bottom third) or top-left.
   - Examples: Court Trials TV "YOU ARE NOT LEAVING HERE !" (777K, real Boyd); Courtroom USA "HOW ABOUT PRISON INSTEAD?" (128K); "I HAVE VIDEO".
   - Note: this is also our current layout. It is not the problem; the stories are (P1).
2. **Before/after of the same person.** Street clothes, then jumpsuit, cuffs or tears, from the same hearing (custody taken on camera) or from a prior appearance.
   - Example: Time Served "BACK IN CUFFS" (190K). No judge needed.
3. **The visible oddity alone.** When the hook is something you can see (outfit, bonnet, shirtless, a gold grill, a phone held up), show just that person, big, with no text or one word ("UPDATE").
   - Example: Court Trials TV (290K).
4. **Status-inversion pair.** The lawyer or cop who is in trouble, with an arrow or circle only if the frame has several people and the viewer could not otherwise find the subject.
   - Example: Audit the Court "Arrest him right now!" (3.3M) uses exactly one arrow for exactly that reason.
5. **No text.** Valid when the image tells the story by itself (Juridocs 1.7M, 621K; Time Served 347K). Use it as one arm of an A/B test.

### Text rules (legibility floor, not a growth lever)
- One block, 2 to 4 words, readable at 168x94. A solid band or heavy outline behind it. Never across a face.
- The words are **a real quote from the hearing** (Boyd's line or the defendant's claim) **or a checkable fact** ("5TH DWI", "9 MONTHS WAITING", "30 YEAR OLD WARRANT"). Never an invented quote. Rivals do invent them; see THUMBNAIL-MEASURED on why that is our worst risk.
- Complement the title (claim in the thumb, outcome in the title). Repeating the one key noun is fine.
- Keep the bottom-right corner clear (duration badge).

### Arrows, circles, red
- They help only when the subject is small or not obvious in a multi-person frame (Audit the Court, Fleischer Files circled defendant). Measured red share: rho -0.05. They do not add clicks by themselves.
- One arrow at most. Never on a face that is already the biggest thing in frame.

### Slop to avoid (seen in this sample)
- **AI-staged "lineup" people** posed at the camera in a glossy courtroom (Boyd's Bench, Boyd's Court, AmericanJusticeFiles, Court Of Justice, Trial Tales). These are fake defendants presented as real case participants. Half the losers look exactly like this.
- **AI-altered Boyd expressions** (gasping, crying, screaming) that she never made (Courtroom Reality, Trial Tales, Courtroom Time). This fabricates a real judge's reaction: defamation-adjacent, and it gets "misleading" reports.
- **Fabricated events:** escape through a window, "IT WAS WORTH IT" signs (Courtroom Consequences). The views are real (7.2M), but the product is fiction about real proceedings.
- **Stock or AI gimmick props:** Jesus, hooded demon, cartoon cuffs, emoji faces, speech bubbles with invented lines.
- **Obfuscated text** ("10...Y E @R...0 L D") and asterisked graphic words in the thumbnail.
- **Raw Zoom grabs with burned subtitles, and wide CCTV shots with no readable face.**
- **Three text blocks.** Fleischer Files won once that way; at 168px it is noise.
- **One identical template across the whole channel,** so every thumbnail looks like the last one at feed size (Courtroom Time; our own 16). Keep a family look, but vary the layout type by story.

---

## 6. Method: packaging ONE new Boyd hearing

### Step 1: Know the case (10 minutes, from the transcript)
Fill in:
- **Who:** role labels (mom, 19-year-old, nurse, cop, lawyer, veteran, repeat visitor, someone in the gallery).
- **Wants:** probation, bond reduction, plea, early release.
- **Claims:** the excuse, verbatim, with a timestamp.
- **Boyd does:** her key line verbatim, and what she orders.
- **Numbers:** years, DWIs, days, dollars, number of motions to revoke.
- **Visible change on camera:** cuffs, tears, custody, an outfit.
- **Oddest concrete fact:** one line.
- **Is there a Part 1 or Part 2?**

### Step 2: Choose the angle (the decision that matters)
Score the hearing against these, in order:
1. Status inversion (P2)
2. A concrete oddity you can state in 5 words (P3)
3. Belief vs reality ("thinks she'll walk")
4. Custody or costume change on camera (P6)
5. Return / sequel (P8)
6. Boyd helps or is moved (P9)
7. Lawyer vs judge, or client vs own lawyer

**If it hits none of them, do not make it a long-form. Cut it as a Short or skip it.** Our 16 low-stakes hearings are the evidence.

### Step 3: Write 5 title/thumbnail pairs, each from a different angle or detail
Template per pair:

```
Title:     [role + number or odd fact] [claim/act] — Judge Boyd [verb of what she actually did]
Frame:     which real frame (timestamp), whose face, what emotion/state
Thumb txt: 2-4 words, verbatim quote or checkable fact, not the title restated
```

Worked example (the "cop" hearing we already posted, repackaged):
1. **Status inversion.** Title "A Cop Chose a Conviction Over 30 Days in Jail — Judge Boyd Let Him". Frame: the officer at the podium, Boyd mid-sentence. Thumb text: "COP TASED CO-WORKER".
2. **Belief vs reality.** "He Thought Being a Cop Would Get Him Probation" / frame: his face at the offer / thumb "30 DAYS?"
3. **Number reversal.** "Jail or a Conviction? The Cop Took the One That Ends His Career" / Boyd + officer / thumb "YOUR CHOICE".
4. **Raw fact.** "Police Officer Tased His Own Co-Worker. Here's What Judge Boyd Offered." / frame: officer alone / no text.
5. **Question.** "Would You Take 30 Days in Jail to Keep Your Badge?" / two-face / thumb "30 DAYS OR RECORD".

Each claim must be checked against the transcript before use.

### Step 4: Checks before choosing
- **Truth:** every quoted word appears verbatim in the transcript. Every number is right. The title's promise happens in the video, and early enough.
- **168px test:** render the thumbnail at 168x94 next to 11 current rival Boyd thumbnails. Can you tell whose face and what state in under 1 second? Is it distinguishable from the rivals?
- **Policy:** no victim photos, no minors' faces, no graphic detail in the text, no AI-altered faces of real people.
- **Keep the pair consistent:** the thumb text and title describe the same moment (loser #91 drifted).

### Step 5: Pick A/B/C for Test & Compare
- Take the three pairs with **the most different angles**. Do not use three colour variants of one idea. The research says style tokens are neutral, so testing them wastes the test.
- A = best angle, two-face. B = second angle, or the same angle as before/after or no-text. C = the "raw fact / no text" version.
- If Studio offers title variants, pair each thumbnail with its own title from Step 3. Otherwise test thumbnails only and keep the title fixed at A's.
- Caveats:
  - Test & Compare picks by watch-time share, not CTR.
  - At our current ~100 to 600 views per long-form it will often return "inconclusive". Let it run to completion, do not edit mid-test, and log the result anyway.
  - After 10+ tests, look for which **angle type** wins. That is our own data replacing this document.

---

## 7. How we beat rivals (not copy them)

1. **Be the only Boyd channel whose thumbnails are real.** Almost every Boyd rival with views uses AI-staged people or AI-altered Boyd faces. The data shows the AI look gives no click advantage (half the losers use it). It adds misleading-content and defamation risk and makes the rivals interchangeable. Real frames plus verbatim quotes give us trust and a policy-safe channel, and our thumbnails look different in a feed full of the same glossy fakes. Our own tagline could state it: real footage, real quotes.
2. **Pick hearings by angle, not by volume.** Rivals post 1 to 3 videos a day with the same "SLAMS / NO MERCY" framing, and most land at 0.1x to 1x. Post fewer, and only hearings that pass Step 2. Status inversion, concrete oddities and returns are where the 10x videos come from.
3. **Own the sequel.** Boyd's docket has repeat appearances. Track defendants across hearings and package the return ("She Came Back 3 Weeks Later"). Rivals do this ad hoc and it is their best-performing tag.
4. **Own the trials.** The Soto trial made our channel (62K long-form, 865K Short). Named cases with local news coverage bring search demand that no thumbnail can create. When the 187th or another Bexar court has a trial with press interest, cover it day by day with the case name in every title.
5. **Use the kind-Boyd angle rivals ignore.** Rival Boyd titles lean heavily on punitive framing (SLAMS / NO MERCY / DESTROYS). Yet three of the top four outliers across Trial Tales and Courtroom Reality were sympathy or rescue stories (170x, 95x, 46x). That angle suits real footage and does not need an invented expression.
6. **Stop reusing one template.** Keep a channel identity (colour and typeface), but choose the layout type per story (two-face, before/after, oddity-alone, no-text).
7. **Measure ourselves, not the rivals.** After each upload, log the angle type, layout type and Test & Compare result. Rival data is a starting point, not a template (standing preference: beat rivals, do not copy their patterns).

---

## Caveats

- Views are not CTR. This data cannot separate "more impressions" from "better click-through".
- Outlier scores come from flat playlists without upload dates. Neighbour-median normalisation handles growth but not seasonality or one-off algorithm spikes (Juridocs 1.7M looks like one).
- Regex categories are crude. The status-inversion signal (13/16 channels) is the only title-level result I would call robust. The "update" and "sympathy" results rest on small n.
- The thumbnail style labels (AI / real) and the "why it won" column are my visual judgement from viewing, not measurements.
