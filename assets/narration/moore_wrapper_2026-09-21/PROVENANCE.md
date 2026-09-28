# Moore wrapper narration draft

Created locally on 2026-09-21 for the continuous-wrapper correction. This is
a review draft; Nathan has not approved this particular voice or wording.
No ElevenLabs, external speech API, worker or voice cloning was used.

Voice: Microsoft David Desktop, Windows System.Speech/SAPI, rate 0.
Format: mono PCM16, 16 kHz. An explicit output rate keeps SpeakProgress word
positions consistent with the saved WAV. Original events are retained in
`alignment.raw.json`; the adjusted cue times are in `alignment.json`.

Text: "This defendant says probation told him not to turn himself in. Judge
Boyd challenges that explanation."

Source grounding: the locked Moore argument includes the defendant attributing
that advice to probation and Boyd distinguishing it from an instruction not
to surrender. The narration attributes the claim to the defendant.

`voice_raw.wav` is the original 7.510-second synthesis. `voice.wav` removes
only silence at 3.750–4.250 and after 6.780, yielding 6.280 seconds. The first
defendant mention starts at 0.340 seconds; Boyd starts at 4.335 seconds.
No spoken words were removed. The wrapper plays this over the continuing
courtroom pictures with court audio/captions muted, then resumes at the next
word without replaying any picture or dialogue.
