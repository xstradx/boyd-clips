# Moore ElevenLabs narration

Current B-roll lead-in: `explanation_lead_in.mp4`, 164 frames / 5.466667 seconds at 30 fps, video only. Source: `work/Y3UGSc7Cx3Q/Y3UGSc7Cx3Q_7723_7699-8389.mp4`, source offset 7699, absolute range 8027.573333–8033.040. Uses the existing argument framing, grades and clarity from the accepted Moore composition. It ends exactly where the locked explanation starts. The wrapper inserts this footage under the VO so all of "I got the warrant..." and the subsequent argument remain audible after handback.

Current playback derivative: `voice_1p12.wav`, made locally with `atempo=1.12` after Nathan requested slightly faster narration. Pitch preserved; original generated audio retained. Duration 5.435329s. Cue offsets are divided by 1.12: defendant 0.257143s, Boyd 3.728571s. No new ElevenLabs generation. Details in `voice_1p12.json`.

Generated once through the official ElevenLabs API on 2026-09-21 after Nathan supplied the API key. No computer control, worker or Producer Brain. No subscription purchase or publication.

- Voice: Liam - Energetic, Social Media Creator
- Voice ID: TX3LPaxmHKxFdv7VOQHJ (verified with authenticated voice list and voice detail)
- Model: eleven_v3
- Stability: 0.5
- Requested output: mp3_44100_128
- Measured duration: 6.080 seconds
- Script: This defendant says probation told him not to turn himself in. Judge Boyd challenges that explanation.
- Defendant cue: 0.288 seconds from VO start
- Boyd cue: 4.176 seconds from VO start
- Timings: provider character alignment, converted to words in words.json. No extra ASR generation.
- SHA-256: 99fa9ff5f417a51762068d6d3521f4ee725f419dda56006f54c2ab553eddb211

The generation receipt contains public voice metadata and script only. API key is stored in ignored config/.env and is never included in narration receipts. The locked body and wrapper implementation remain unchanged.
