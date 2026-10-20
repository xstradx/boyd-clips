# Audience lessons: where real viewers swiped or left

Source: YouTube Studio, read 2026-10-07 for all 35 public Shorts on Texas Trial
Tracker (Analytics > Engagement, lifetime): "stayed to watch" (the share of
Shorts-feed viewers who did not swipe away) and the audience-retention curve,
read off the chart second by second. The posted files were downloaded and
transcribed (large-v3, word timings), and every cliff was matched to the words
and frames at that second. Evidence: `research/audience/2026-10-07/`
(raw Studio numbers, per-video notes, hook bank, the blind judge test).
Re-read 2026-10-08 for all 79 public videos (35 Shorts, 44 long-forms) with the
fast pull (`tools/audience/fast_pull.md`, about 0.1 s per video); the Shorts
numbers matched the screen read. Long-form evidence:
`research/audience/2026-10-08_fastpull/` (`metrics.json`, `longform_openings.json`).

Read this as audience evidence, not a rulebook. 32 of the Shorts are Boyd
hearings; many have under 2,000 views, so single curves are noisy. Patterns
below are kept only when several Shorts agree or one effect is very large.

## What was measured

| finding | evidence | strength |
|---|---|---|
| Replaying the cold-open line where it was said costs more viewers than anything else in the video | the 5 s after the replay began was the worst or near-worst 5 s of the Short: meth (mgGRdGq9j2M) 26% lost vs 6% typical, stolen car (uXE5ws9JrTU) 16% vs 3%, Google (7bzmB2KX0uk) 13% vs 7% | strong. Fixed in code 2026-10-07: the cold open is never replayed |
| Almost every Short has a cliff at second 4-7: the beat right after the hook | 27 of 35 curves; the analysts tie it to the same few things: the next line restates the hook, a probation or plea recital, the defendant's excuse monologue, or Boyd's general lecture before the facts | strong pattern, cause per video medium |
| The Shorts that hold through second 10 follow the hook with a NEW, sharper question or a choice | meth: "You are extremely high today" then "when you're drug tested today, what are you going to be positive for" (kept 80% of its second-0 audience through second 10; the channel median is 67%); "jail today in handcuffs for 30 days, or a conviction" (78%); Day 5 "the evidence tells us the story" then the mismatch (74%) | medium |
| Mid-video cliffs come when a question that was already answered gets answered again, or an excuse rambles after the point landed | gang Short (AQSXir0b4Tc) 17% at 27 s, right after Boyd said "okay, that makes sense" and he repeated the prison answer; vape-pen Short (f9M1gD41vMw) 7% at 17 s on the pastor excuse after the point was made; Day 5 lost 15% at 58 s once the verdict line landed | medium |
| The second 2-5 cliff is in our biggest Shorts too, not just the small ones | in 33 of 35 curves the steepest 3 s starts at second 2-5. It is there in every Short over 20K views (865K Soto Day 1: screams, then a still photo and exposition; 61K "brawl": then a counter-offer and a stranger's name; 40K rapper: then a probation-reporting explanation; 28K "why am I going to prison": then a protective-order lecture), each losing 9-14% of its starting audience in those 3 s | strong (about 1.1M views). Re-checked 2026-10-08 |
| Stayed-to-watch goes with reach; the hold after the hook does not on its own | across 35 Shorts, stayed % and views correlate (r = 0.42), as does average % viewed (0.46); % kept from second 0 to 10 does not (0.07). Shorts over 5K views: median stayed 77.7% vs 70.5% for the rest | medium (correlation; older Shorts had different packaging and timing) |
| Silence is not the problem | 18 trimmed pauses of 1.2 s+ lost no more than ordinary seconds (2.3% vs 3.0% per 2 s) | measured: no effect |
| The "FULL VIDEO OUT NOW" end card is not the problem | Shorts with the card visible at the end lose 1.6x their body rate in the last 5 s; Shorts without it also lose 1.6x | measured: no effect |
| No simple label predicts the swipe rate | "understandable cold" (analyst label) 70.3% vs 70.8%; judge-first 70.3%, defendant-first 69.1% | measured: no effect |

## The hook: highest and lowest stayed-to-watch (Boyd hearings)

Highest (80-81%): "now you're going to prison because you continue to contact
[a person who says they don't want you]" - "And now you're asking me for mercy"
- "Wait, you're saying your ex-wife and your children were killed?" - "This is
why you're going in custody. You are extremely high today." - narrated "This
64-year-old man assaulted a poll worker because he refused to remove his Trump hat."

Lowest (42-62%): "Are you a gang member?" / "No ma'am" (42%: the tension is
answered in one second) - "So what are you doing with your life other than
evading?" (59%: a lecture with no stake) - "You don't do anything on your
probation" (62%) - "Not only did Ms. Diaz shoot Christopher Jones in the back"
(62%: strangers' names read from the record) - "I found that there was another
man inside her bedroom" (62%: his story, who-is-who unclear).

What the top group shares: the first sentence puts a concrete stake or a shock
about THIS person on the table - prison, mercy, dead family, high in court, an
assault over a hat - and it is open: the viewer does not yet know how it ends.
What the bottom group shares: the opening is a probation lecture, someone's
backstory, names a stranger cannot place, or a question whose answer arrives
before the viewer cares.

## Can a model predict the swipe rate from the opening words?

Blind test (calibration/run.py): Opus saw the first 3.5 s and the next ~5 s of
words for the 32 Boyd Shorts and predicted stayed-to-watch. Zero-shot it put
61-62% of pairs in the right order (Spearman 0.27-0.31); shown the real results
for half and asked about the other half, 62% (0.34). Chance is 50%. A model's
hook score is a weak signal: useful to compare candidates, never proof. The edit
records its hook alternatives so the next read can check which choice the
audience preferred.

## Long-forms (2026-10-08, 44 videos)

Studio's long-form curve has 100 points, so on a 10-minute video one point is
6 s; read the first minute as % still watching at 10, 30 and 60 s. Most of our
recent house edits have under 700 views, so only one long-form here
(the meth video, 47K views) is strong evidence on its own. The 13 posted files
on this PC were transcribed at 0-60 s and at every big drop
(`longform_openings.json`); the Soto trial videos and the 2024-25 manual
uploads are not on this PC.

| finding | evidence | strength |
|---|---|---|
| Reach follows the click, not the hook | views go with thumbnail click-through (r = 0.63 across 44 long-forms) and not with % still watching at 30 s (0.08). Long-forms over 1K views: median CTR 7.1%; under 200 views: 3.1%. The small ones actually hold slightly better at 30 s (69% vs 65.5%) | medium-strong for the ranking; packaging is the lever for long-form reach |
| The first 30 s is where long-forms lose the most | in 31 of 44 the steepest window is the first one measured (from 15 s); median 65% still watching at 30 s and 55% at 60 s, while the next 4 minutes (60 s to 5 min) cost a median 15 more points | strong |
| The best first minute: cold open, a short narrated case file, then straight into the judge confronting the defendant | meth (47K views): "You are extremely high today", sting, 20 s narrated charge and stakes, then Boyd's questions at 27 s; 73% at 30 s, 66% at 60 s. Same shape on the handcuffs video (87% / 89%, 70 views) and the drug-dealer robbery (84% / 78%, 57 views) | medium (one large video plus two tiny ones) |
| Procedure right after the hook or the case file is where the first minute bleeds | poll worker (296 views): good narrated cold open, then the deferred-finding paperwork and "follow the agreement" at 25-45 s; the window from 35 s lost 22% of the audience, 48% left at 60 s. Cold open followed by a case call, parties announcing and the probation history read aloud: cookie (209 views) 44% at 30 s; jail deputy (630 views, 16 s with no speech after the cold open) 56%; missed probation (266 views, 22 s before anyone speaks) 56%. Sting straight into the case call with no cold open: 52-68% at 30 s (5 videos, 85-611 views) | medium (pattern repeats across 9 videos, all small) |
| Later drops land on dead air and paperwork, not on confrontations | the drops after the first minute are conditions read out, appeal waivers, lawyers with "no more questions", off-record breaks, a phone ringing, and the State reading allegations month by month. The exception is a defendant's long monologue (robbery video, 12% at 195 s) | medium |
| A long-form's last 5% always falls | viewers leave on the closing admonishments and the end screen; not a defect by itself | measured |

**Decision to verify (Nathan, 2026-10-10):** the long-form cold-open line is not replayed in the body (planner cuts it; tools/house_plan.py). Verify against the mother video's retention vs later long-forms; this is a decision, not a measured finding.

## Beyond our channel: 20,444 court Shorts (2026-10-08)

`research/audience/viral_2026-10-08/`. Scanned 129 court channels (20,444 Shorts). Compared each channel's mega-hits (10x+ its median, 0.7-21M views) with its own flops (under half the median): 55 vs 55 on GavelGazers, Judge Fleischer TV, A&E and Evidence Eye. Same channel, same style, same audience. Openings were transcribed (first 9 s) and described by analysts with the frames.

- **The opening's FORM does not separate hits from flops.** Opening type (question, accusation, sentence), who speaks first, a stake in the first sentence, on-screen text at frame 0 and visual motion all appear at nearly the same rates in hits and flops (every gap inside the noise for 55 vs 55).
- **The opening's CONTENT does.** Shown both openings of a same-channel pair blind, Opus picked the viral one 38/54 times from the first 9 s of words (70%, twice; chance 50%, p ~ 0.002), 33/54 from the first 3 s (61%), and 30/54 when the titles were added (56%: titles mislead). The judge needs the hook AND the beat after it.
- **What the hits open on (Opus reading the pairs):** the judge reacting to the PERSON in front of her - their record ("Wow, you have been a very busy person. Let's go through your stuff"), their state ("You smell of alcohol... Are you drunk?"), their look ("Did you think you were coming to the club today?"), something absurd they said - often with an escalation already promised (counting the cases, reading the list). **What the flops open on:** the CASE - bond, violation, "in the fraudulent use case", case status, a generic lecture ("Nothing worse than a person who lies to a judge"). This matches our own Shorts: the low ones opened on probation lectures and case recitals.

## Facebook Reels (2026-10-08)

`research/audience/fb/`. Meta reports Views and 3-second views per Reel; 3-second rate = hook rate. Our reposted Shorts: 46-82%. It falls as a Reel spreads to colder audiences ("She doesn't want you anymore": 81% stayed on YouTube, 46% of 505K Facebook views), so two versions are compared at similar view counts, never one big Reel against a small one. YouTube and Facebook rates disagree; a Facebook test speaks for Facebook.

## Live test: pizza hook A/B

`tLU1eJWHqs8:6000`, same 12 pieces of the hearing. A opens cold on "There is to be no contact with Pizza Hut." (`out/review/2024-01-05_tLU1eJWHqs8_6000_short_only`); B plays in hearing order from "And then you order pizza from?" (`..._short_only_repair_5246455faf`). Same caption, same encode, Facebook Reels at 7 PM on consecutive days (B Tue Oct 13, A Wed Oct 14). Opus's prediction was logged before any result: A, 72% (`research/audience/fb/pizza_ab_prediction.json`). Next case: swap the day order.

<!-- editor-brief:start -->
Audience evidence from this channel's own Shorts (YouTube Studio, 2026-10-07, re-checked 2026-10-08; 35 Shorts). Evidence about what lost or kept real viewers, not a template:
- The opening sentence that kept the most feed viewers (80-81% stayed) put a concrete stake or shock about this person on the table, still unresolved: prison for contacting someone who doesn't want him; "now you're asking me for mercy"; "your ex-wife and your children were killed?"; "You are extremely high today." The weakest (42-62%) opened on a probation lecture, a life lecture with no stake, strangers' names read from the record, the defendant's backstory, or a yes/no question answered in the next second ("Are you a gang member?" "No ma'am": 42%).
- The beat right after the hook (about seconds 2-7) is where our Shorts lose the most people: the steepest drop of 33 of 35 curves starts at second 2-5, including every Short over 20K views. The ones that held followed the hook with a new, sharper question or a choice ("what are you going to be positive for?"; "jail today in handcuffs, or a conviction"). The ones that bled followed it with a restatement of the hook, a plea or probation recital, a rambling excuse, or a lecture before the facts.
- Viewers left when a question that was already answered got answered again, when an excuse kept going after the point landed, and when the cold-open line played a second time (the worst 5 s of every Short that did it).
- Across 20,444 court Shorts on other channels, each channel's 10x hits and its own flops open in the same FORM (question, accusation, who speaks first, text on screen). What differs is WHAT the opening is about: hits open on the judge reacting to the person in front of her (their record, their state, their look, something absurd they said), often with an escalation already promised; flops open on the case (bond, violation, case status, a generic lecture). Opus picked the hit 70% of the time from the first 9 seconds of words, only 61% from the first 3 - the hook and the beat after it work as one unit.
- Trimmed pauses and the end card showed no measurable effect.
<!-- editor-brief:end -->

## How to refresh this

1. Pull Studio for every video at once (`tools/audience/fast_pull.md`, about
   20 s in Chrome), import with `tools/audience/fast_pull_import.py`, and print
   hooks and drops with `research/audience/2026-10-08_fastpull/analyze.py`.
2. `python tools/audience/learn.py` downloads the posted files, transcribes
   them, finds the cliffs and writes analyst packets.
3. Haiku analysts describe each opening and cliff (`ANALYST_BRIEF.md`); Opus
   reads the notes and the numbers and rewrites this file, keeping only what
   several Shorts agree on, and re-runs the blind judge test.
