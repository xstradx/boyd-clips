# Narrator route brief — 2026-09-06

Nathan's verdict on the Luc take: *"The voices still sound obviously AI to me."*
The target is cadence, believable pauses, conversational documentary delivery,
imperfect but controlled emphasis — not pitch numbers. Measurements below are
context only. Nothing generated for this brief.

## What was checked

- This PC: no TTS engine installed (repo python, Fooocus CUDA venv, HF cache,
  ComfyUI, Ollama all empty of speech models). RTX 5080 16 GB, CUDA torch in
  the Fooocus venv. Nothing to run today without an install.
- Connector (`text2speech_v2`): engines elevenlabs / minimax / seed_speech /
  vibe_voice / cozy_voice; preset voices only, or a **voice element you create
  from a recording** (`create_voice`); zero delivery controls. Preflight for the
  63-word script: elevenlabs 1.35, minimax 1.35, vibe_voice 0.9 credits.
  `seed_audio` (ByteDance) 2.8 credits, has speech_rate / pitch and accepts an
  audio reference (zero-shot clone).
- Blind-vote arena (Artificial Analysis, updated Aug 2026): #1 Cartesia Sonic
  3.6, #2 Inworld TTS-2, #3 Qwen-Audio-3.0-TTS-Plus, #7 Breeze TTS 2 (best
  open weights), #8 ElevenLabs v3 Conversational, #14 Eleven v3, #15 MiniMax
  Speech 2.8 HD, #34 ElevenLabs Multilingual v2. Chatterbox, Fish, OpenAI rank
  outside the top 15. Arena = "which sounds more natural", pairwise, by ear.
- Practitioner reviews say Multilingual v2 with stability 0.35–0.45, similarity
  0.75–0.85, style 0.15–0.25 reads less robotic than defaults; v3 is more
  expressive but less consistent take-to-take.
- Licences that block a monetised channel from self-hosting: Breeze TTS 2
  weights (non-commercial), Higgs Audio v3 (non-commercial). Clear: Qwen3-TTS
  (Apache 2.0, 3 s clone, natural-language delivery instructions, 0.6B/1.7B,
  Jan 2026), Chatterbox (MIT, 10 s clone, exaggeration/CFG, paralinguistic
  tags, embeds an inaudible Perth watermark), VibeVoice (MIT, long-form).
- YouTube's own disclosure page, verbatim: disclosure is required when content
  is realistic and *"makes a real person appear to say or do something they
  didn't do"*; NOT required for *"Cloning one's own voice to create voice overs
  or dubs"*. A generic synthetic narrator that is nobody real is not listed on
  either side — unresolved in the policy text; blogs disagree.

## The four routes, plain English

**1. Current preset route (connector, preset voices).** Cheap and instant, but
the presets are engineered to sound clean, the engine decides every pause, and
there is no knob to turn. This is the sound he just rejected. Dead end for
"human"; keep only for scratch timing.

**2. Direct ElevenLabs account, more control.** Starter $6/mo (30k credits ≈
45 min of speech, instant clone, commercial licence); Creator for professional
clone. Multilingual v2 with low stability, `<break time="0.7s"/>` between
beats, punctuation for cadence; or v3 with tags like [sighs] / [pause].
Character timestamps come back for free (highlight sync). Blind listeners rank
ElevenLabs mid-table now, so control helps but it is not the top of the field.
Needs his sign-up and card. Alternatives with the same shape: Cartesia (arena
#1, Pro $5, instant clone) and Inworld (arena #2, 70 free minutes on-demand,
instant clone, $25/1M chars). OpenAI gpt-4o-mini-tts takes plain-English
delivery instructions ("tired, conversational, no announcer") but reviewers
put its quality below ElevenLabs; needs an OpenAI API key (the ChatGPT
subscription does not include it).

**3. Local on this PC.** Nothing installed today. Qwen3-TTS 1.7B or Chatterbox
would run on the 5080. Free, unlimited takes — and "natural" is found by
iterating, which is exactly what credits punish. Cost is an afternoon of
Windows install risk and one more moving part. Quality below the arena top
but with a real-voice clone and instruction control it is plausible. Not the
first move; the right move if route 2 or 4 shows the clone works and the bill
for iterating starts to matter.

**4. A custom, consistent narrator instead of presets.** Three ways:
- **His own voice, cloned.** 60–90 s of him talking naturally into any mic →
  a voice element on the connector (no new account), or an instant clone on
  ElevenLabs/Cartesia/Inworld, or a local clone. A real, imperfect timbre is
  the biggest single lever against "sounds AI" (judgement, not measured); the
  engine still owns the delivery. YouTube policy says cloning your own voice
  for voice-overs needs no disclosure.
- **A hired human** reading the ~65-word intro per video. The only route that
  is human by definition. Same person every time = consistent. Costs money and
  a day of turnaround per video (price not fetched); works against the
  autonomy goal but intros are one paragraph.
- **A licensed library narrator** (ElevenLabs voice library "documentary"
  category = real people's professional clones). More human than presets,
  still model delivery.
- Never: cloning a narrator from someone else's YouTube channel.

## Recommendation (a recommendation, not a rule)

**Route 4a first, on the connector — a clone of a real voice, one render.**
It is the simplest change with the largest expected gain, needs no new account,
and costs about one credit. Whose voice is his call: his own is the obvious
candidate (no disclosure question, always available, consistent forever).

**What we test once:**

0. *Free, before any render:* he records the 63-word script once, plus ~60 s
   of ordinary talking, on his phone or the Beats Pill. We listen to the raw
   human read first. That recording is the reference every later take is
   judged against — and the clone sample.
1. *One render, ~1.35 credits (+ `create_voice` cost, not yet preflighted):*
   voice element from the 60 s clip → `text2speech_v2` / elevenlabs → the same
   script. Sent to him beside Luc take 1 and his own raw read. Ear decides.
2. Only if the timbre helps but the delivery is still stiff: direct ElevenLabs
   Starter, same sample, Multilingual v2, stability ~0.4, style ~0.2, breaks
   between beats, one render (~380 of 30,000 credits). His sign-up.
3. Only if credits start to gate iteration: Qwen3-TTS locally with the same
   clip and a delivery instruction, unlimited takes.

If he would rather not use his own voice, step 0 becomes: pick a consenting
person, or price a human narrator for the intro lines.
