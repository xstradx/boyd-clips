# Analyst brief: why viewers swiped or left (one YouTube Short per packet)

You get a packet for a courtroom YouTube Short (Judge Boyd, Texas). It has the
real retention curve from YouTube Studio (audience % per second; above 100 means
people rewatching on loop), the exact words spoken each second (Whisper), the
"stayed to watch" % (share of people in the Shorts feed who did NOT swipe away in
the first moments - the hook verdict), detected cliffs (seconds where an unusual
share of the remaining audience left), and frame images at 0.3 s, 1.5 s, 3 s and
just after each cliff.

For each packet:
1. Read the packet file. Open every listed frame image with the Read tool and look at it.
2. Write ONE JSON file to `C:\Users\natha\Projects\boyd-clips\_scratch\retention\notes\<VIDEO_ID>.json`:

```json
{
  "id": "...",
  "opening_0_3s": {
    "said": "exact words in the first 3 s",
    "speaker": "judge | defendant | lawyer | narrator | other | unclear",
    "is_question_or_statement": "question | statement | fragment",
    "on_screen": "what the frames show: who is in frame, text overlays, captions, layout, anything striking",
    "understandable_cold": true,
    "what_a_stranger_learns_in_3s": "one sentence",
    "tension_present": "none | implied | explicit - and what it is"
  },
  "cliffs": [
    {"second": 27, "loss_pct": 17.2,
     "happening": "what is said/shown in the 3 s before and at the cliff",
     "likely_reason": "the most likely reason a viewer left HERE, tied to the words/frames (e.g. the payoff already landed, a repeated beat, procedure, speaker mumbling, question answered, dead air, confusing jump cut). Say 'unclear' if it is not visible.",
     "confidence": "high | medium | low"}
  ],
  "end_behavior": "what the last 3 s are and whether the curve shows a loop exit or a cliff",
  "notes": "anything else a video editor should know, max 2 sentences"
}
```

Rules: describe what is actually in the words and frames; never invent dialogue.
If the transcript looks wrong for a second, say so. Keep each field short.
Do not modify any other file. Final message: one line per video, `id: <=20-word summary of the hook and the biggest cliff reason`.
