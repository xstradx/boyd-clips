# PERKINS intro — ONE test TTS render, prepared 2026-09-06 (NOT sent)

Voice choice is a recommendation for this test, not a project rule.
Nothing below has been submitted. Cost figures are from `get_cost` preflights
(no job created) and the balance read at the time.

## Exact text (63 words, 4 paragraphs = 4 beats; blank line = natural pause)

```
Before she Googles anything — this is Charlie Ray Perkins. He's here for sentencing. And he wants probation.

He's already taken a plea deal in a gun case. It caps him at seven years — and the State is against probation.

He admits he was on parole. Admits he had a Glock. Can't say who sold it to him. And it came back stolen.

His lawyer says he was shot — that the bullet's still in his back. Judge Boyd wants proof.
```

No SSML tags: the connector's pass-through of `<break>` is unverified and a
read-aloud tag would waste the render. Paragraph breaks and dashes carry the
pauses.

## Route A — ElevenLabs through the Higgsfield connector (available now)

Tool `generate_audio`, params (**Nathan's picks 2026-09-06: Luc, rendered as take 1; then Dylan `b847bc29-f184-583a-8ad9-d1f1e16d1a60` for the next take** — same text, same params otherwise. Dylan measured on its 3 s preview: F0 152 Hz, spread 5.0 st, 146 WPM — a brighter, younger read than the reference; advisory only):

```json
{"model": "text2speech_v2", "variant": "elevenlabs",
 "voice_type": "preset", "voice_id": "04e867c7-9e41-5cff-80d3-5284e74d7bd1",
 "prompt": "<the text above>", "use_unlim": false}
```

- Voice: **Luc** (preset `04e867c7-9e41-5cff-80d3-5284e74d7bd1`) — chosen by
  Nathan. Measured on its 87 s preview (`voice_previews/Luc.mp3`): F0 median
  109.4 Hz, spread 3.58 st, voiced 0.56, **135 WPM** — pitch and expressiveness
  sit on the reference (104 Hz / ~3.5 st); pace is slower than the reference
  176 WPM and this route has no speed control. At 135 WPM the 63-word script
  runs ≈ 28 s before pauses, against a 23 s beat budget — either the intro
  grows to ~37 s, the script loses ~15 words, or pace is judged on the real
  render first (recommended: render, then decide). The candidates below were
  my measured recommendation and are superseded by his pick.
- Previously recommended: **Desmond** (preset). Measured on its preview: F0 median 104.8 Hz,
  expressiveness 3.25 st, voiced 0.87 — the closest of 34 male presets to the
  reference narrator (104 Hz / ~3.5 st, `VOICE_TARGET.md`). Preview is 3.2 s,
  so its pace (141 WPM) is not a reliable number.
- Alternates, measured: **Sterling** `dc382508-c8bd-443c-8cb2-46e57b8d2e6f`
  (89.6 Hz, 3.60 st, 161 WPM over a 21 s preview — most reliable read, a
  little slow); **Orion** `ed69c516-92d2-4b30-a967-617737a342e5` (105.7 Hz,
  4.11 st, 129 WPM, warmer). Full table:
  `D:/Boyd Clips/intro/voice_previews/_measurements.json`.
- **No speed / stability / style controls exist on this route** — the model
  exposes only `variant`, `voice_type`, `voice_id`. Pace is whatever the preset
  does. UNCERTAIN whether the preset is rendered by ElevenLabs' own voice
  library or a Higgsfield voice routed through the ElevenLabs engine.
- **Cost, preflighted: 1.35 credits** for the full text.
- Fallback on the same connector: `seed_audio` (ByteDance) has
  `speech_rate` / `pitch_rate` / `loudness_rate` knobs; preflight **2.8
  credits**. Not ElevenLabs.

## Route B — a direct ElevenLabs account (not on this machine today)

If you have or open an ElevenLabs account, the request I would send
(`POST /v1/text-to-speech/{voice_id}/with-timestamps`, per current docs):

- `model_id`: `eleven_multilingual_v2` — the stability model for long-form
  narration; supports `<break time="0.6s" />` between beats (max 3 s).
  `eleven_v3` is more expressive but uses `[pause]` tags and is less
  consistent take-to-take.
- `voice_settings`: `stability 0.55`, `similarity_boost 0.75`, `style 0.15`,
  `use_speaker_boost true`, `speed 1.0` (range 0.7–1.2; raise to ~1.05 only if
  the read lands under ~165 WPM).
- `apply_text_normalization`: `on` (spells out "seven", "2026" style numbers).
- `output_format`: `mp3_44100_128` (or `pcm_44100` if the plan allows).
- Voice: a low-mid American male narration voice from their library; pick by
  the same measurement (F0 ~104 Hz, ~3.5 st). Not chosen — needs the account
  to list voices.
- The `with-timestamps` response returns character alignment — better than
  whisper for landing highlights on words.
- Cost: billed per character (~380 characters here). Per-character rate for
  the plan not fetched — check the pricing page before the first render.

## After the render (either route), before anyone judges it

1. faster-whisper the file; diff against the script — names, "Glock",
   "probation", "seven years" must match.
2. Measure: duration (target ≈ 22 s), WPM, F0 median, pauses. Print beside the
   reference numbers.
3. Send the mp3 to Nathan in chat. His ear decides.
