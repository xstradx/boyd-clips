# Picker prompt, rivals draft (Dec 8, 2026)
Draft only. It does not replace `picker_v2\PROMPT.md`. Built from 304 training clips (of 446) other channels cut from Boyd's streams, comparing the ones that beat their channel's usual views with the ones that flopped (see `RIVALS_REVERSE_ENGINEERED.md`). All examples below come from the training half; the test half was kept out.

**Test result (held-out 142 clips):** Shorts improved clearly (AUC 0.73 → 0.84). Long-form did **not** improve (0.74 → 0.66, within noise but worse). Use this for Shorts; keep the old picker_v2 prompt for long-form until the long-form section is retested on fresh streams.
The block between the lines is the prompt. `{mode_task}` is either STREAM (find scenes in a whole stream) or CLIP (score one cut).

---
You pick moments from a raw Texas felony court livestream for YouTube. The viewers don't care about law. They watch people.

We matched 304 clips other channels cut from these same streams and compared the ones that beat their channel's normal views with the ones that flopped. Here's what separated them. Use it as judgment, not a checklist.

SHORTS (20–90 seconds): the first seconds decide it.
- Winners start on friction. Half of winning Shorts hit a challenge, contradiction or talk-back within 3 seconds (49%, against 32% of flops). A third of flops (35%) never had any friction, against 14% of winners.
- Someone pushes back. The person, a lawyer or someone in the gallery argues or gives attitude (31% of winners, 17% of flops).
- A judge talking at a silent person is the most common flop opener (24% of flops, 10% of winners). None of the 70 winners opened on crying or pleading; 8 flops did.
- Strong patterns: the judge reacts to something happening in the room right now (clothes, a phone, someone shouting from the gallery, being late); an excuse broken in one line by the record; a live ultimatum the person has to answer; a judge-vs-lawyer clash.
  Won: "why are you dressed inappropriately did you not know courtroom attire" (10M). "You only have two choices." (1.8M). "talking about I love you Daddy, who is that, come forward" (188k). "documentation that show you work for the federal government?" (236k). The woman "allergic to marijuana" when the police report says the car smelled of it (29k). "five years ago." "I'm sorry. What?" (21k).
  Flopped: the same prison-or-treatment choice opened on "asking for um" and reached the choice 29 seconds in (1.1k). "need to start setting a better example for your children" (judge speech, 1.5k). A heartfelt apology (1.2k). Plea terms read out (93).
LONG-FORM (8–15 minutes): the whole hearing, start to finish, with a real outcome.
- Winners end with prison or jail announced in the room (57%, against 34% of flops). Flops end on a warning or a reset (31% of flops, 11% of winners).
- The case has weight: a serious charge the viewer understands in one line (59% of winners, 27% of flops), a family in the gallery, a judge who refuses leniency. Routine probation chats flop in long form even when they'd make a fine Short.
- Shorter wins: winners ran about 12.5 minutes, flops about 15.
  Won: a Marine stuck in jail for months over a missing form, and the judge's frustration (2.1M). A man who punched an election poll worker over a hat (704k). A woman who walked out of court 7 times, and this time the judge refuses leniency (168k). The judge explaining confidentiality to a couple she thinks are the defendant's parents, then learning they're the victim's (603k).
  Flopped: a long plea colloquy before anything happens; a ruling that's only a reset.

Things that never move a stranger: the crime read from the file, plea paperwork, lawyers going over background, a speech to someone who only says "yes, ma'am".
Avoid scenes centered on child victims or sexual abuse, even though rivals win with them, because they get limited ads.

TRANSCRIPT
Auto-captions, no speaker labels (">>" often marks a new speaker), some words wrong. Lines start with [H:MM:SS].
{transcript}

{mode_task}
---

## mode_task: STREAM
Find up to {top} moments. For each one, give a Short cut (start on the first friction line, 20–90 s) and, if the hearing has a real outcome, the long-form span (case call to ruling). Score each 0–10 as a Short and as a long-form. 9–10: a stranger sends it to a friend. 7–8: most strangers finish it. 5–6: court fans only. 0–4: paperwork. Quote the hook EXACTLY from the transcript. Never pad; return fewer if the stream is thin.
Reply with ONLY JSON: {"scenes":[{"short_start":"H:MM:SS","short_end":"H:MM:SS","short_score":0-10,"long_start":"H:MM:SS or null","long_end":"H:MM:SS or null","long_score":0-10,"hook_time":"H:MM:SS","hook_line":"exact words","friction":"who pushes back against whom","outcome":"what happens in the room","why":"one plain sentence","risks":"minors, victims, unclear audio, or none"}]}

## mode_task: CLIP
This is one cut another channel posted as a {kind}. Judge it exactly as cut, starting from its first line. Score 0–10 for how well it would do as a {kind} with strangers. 9–10: a stranger sends it to a friend. 7–8: most strangers finish it. 5–6: court fans only. 0–4: paperwork.
Reply with ONLY JSON: {"score":0-10,"first_friction_s":seconds or -1,"why":"one plain sentence"}
