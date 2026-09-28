# Reverse-engineering the winning Shorts

Status: building (pilot started 2026-09-28). Owner: Nathan.

## The idea, in Nathan's words

> "reverse engineer the competitions editing like for example you see their
> winning short, you run it against the original clip and be able to see what
> they cut out down to the very second ... do that to a lot and actually get the
> precise instructions to what has worked time and time again ... and just
> forget the old editor if that works"
>
> "im talking about really reverse engeering down to the millisec would teach
> you almost like hands on editing"

## What it means

Rival channels cut their Shorts from the same public Judge Boyd livestream we
have. Every one of their Shorts is a finished edit of footage we own a copy of.
If we line each Short up against the original stream to the millisecond, we can
read back every decision their editor made, including:

- what they kept and what they threw away
- where exactly each cut lands, relative to the words and breaths
- when the picture changes compared with the sound
- when they zoom, when captions appear, and how they end

Doing that across hundreds of Shorts, weighted by how many views each got,
turns "what makes a good edit" from our guesses into measured facts. We then
edit the way the proven winners edit, and we can score our own editor against
theirs.

We measure their editing only. We never reuse their files, graphics, captions
or audio. Our Shorts are always cut from our own copy of the public stream.

## Evidence, not a template

Nathan, 2026-09-28: *"i dont want you anchoring anything especially if its
retarded youre sopposed to mog still"*. Every rival number is a hypothesis.
Adopt a pattern only when it plausibly drives the views (continuous audio,
ending on the consequence). Reject rival sloppiness even when it has views
(clipped audio above 0 dBFS, words chopped at the head, spammy titles). Aim
past them: tighter hooks, cleaner sound, better captions. Nathan's own old
limits get the same test; the forced 45-59 s length is gone.

## What gets measured

### 1. The story edit: which moments, in what order
- Where the Short starts relative to the exchange: on Boyd's question, on the
  defendant's excuse, or cold on the punchline.
- Every piece kept, as a source interval `[src_start, src_end]` mapped to
  `[short_start, short_end]`.
- Every piece removed between two kept pieces: its length and the exact words
  removed. Each removal is labelled: pause, filler, repeat, lawyer, clerk,
  crosstalk, off-topic, or a second exchange skipped.
- Whether anything is reordered (for example a teaser pulled to the front) and
  how far it moved.
- What the last line is: the sentence, the consequence, a burn, the
  defendant's reaction, or a question. Also how long after that line the Short
  ends.
- Total length, number of pieces, cuts per 10 s, and median, shortest and
  longest piece.

### 2. The cut craft, to the millisecond
Measured for every cut, from the waveform, not from transcript timestamps:
- **Out-point:** ms after the last word's acoustic end (or inside it, if they
  clip it).
- **In-point:** ms before the next word's onset.
- **Silence and breath kept:** how much is left on each side, and whether the
  cut lands on a breath, in room tone, or mid-syllable.
- **Audio transition:** hard cut or crossfade, and the fade length in ms.
- **Picture against sound:** the frame where the picture jumps compared with
  the audio cut point. This gives J-cut and L-cut offsets in ms, and how often
  each is used.
- **Speed:** any speed-up or slowdown, and any pause shortened rather than
  removed.

### 3. The picture
- The layout used (stacked, split, single speaker, full frame) and when it
  switches.
- Punch-ins and zooms: the start frame, the ramp length, the scale, and the
  timing against the word they emphasise (for example, "zoom lands 120 ms
  before 'prison'").
- Who is on screen while each person talks.
- Holds and freeze frames, and the end card: when it starts relative to the
  last word, and how long it stays.

### 4. The captions
- Words per card, and whether they use full-line or word-by-word karaoke.
- Card on and off times against the spoken word's onset (early or late, in ms).
- Caption position per speaker.
- Highlight colour timing.

### 5. Sound
- Loudness (LUFS) and true peak.
- Music, sound effects or whooshes: where they sit relative to cuts, and their
  level against speech.
- Any voice-over or added text-to-speech.

### 6. Packaging (the same pass, cheap to add)
- Title, cover text and first frame, set against views, so edit patterns can be
  separated from packaging patterns.

## How it is measured

1. **Collect.** List every Judge Boyd Short on each rival channel with its
   view count, age and length (yt-dlp, metadata only).
2. **Download.** Get the Short itself (small, about 60 s) and time every word
   in it (faster-whisper).
3. **Find the source.** Match the Short's words against our stream transcripts
   (the shingle matcher in `scripts/align_clips.py`) to get the stream and
   rough span. If we do not have that stream yet, fetch its transcript.
4. **Coarse align.** Map each run of the Short's words to the source words.
   A break in continuity marks a cut.
5. **Fine align, to about 1 ms.** For each piece, cross-correlate the Short's
   waveform with the source waveform at full sample rate, then refine each cut
   edge to the sample.
6. **Picture pass.** Sample frames around every cut and every scale change.
   Find the frame where the image jumps, zoom scale changes (the tile's size
   and position over time) and caption-region changes.
7. **Label.** Tag each removed piece (pause, filler, lawyer and so on) from
   its words and speaker. Tag the ending type and the opening type.
8. **Aggregate.** Weight by views (and by views relative to that channel's
   usual performance, so a channel's normal output does not drown the real
   hits). Report median and spread for every measure, winners against flops.

## Proving the measurements are right

We don't trust any number until the method has been checked:
- **Own-Short control:** run the tool on one of our own renders, where we know
  every cut from `short_plan.json`. It must recover every cut point within a
  few ms and every kept piece exactly.
- **Negative control:** unrelated audio must produce no confident match.
- **Synthetic control:** cut a source span with known cuts, fades and J-cuts,
  and the tool must report them back.
- **Precision per result:** every recovered cut carries its correlation
  strength. Weak matches are marked and left out of the statistics.

## What we get out of it

1. **The rulebook** (`research/rival_shorts/REPORT.md` plus JSON): measured
   numbers that replace the guessed ones in SPEC §4 and `payoff_editor`.
   Examples of the form: out-point = word end + N ms; in-point = onset − N ms;
   N% of cuts are J-cuts by N ms; cuts per 10 s; opening type; ending type;
   zoom timing. Every rule states the Shorts it came from.
2. **The example library:** every aligned winning Short stored as a worked
   example: the source transcript of the span, what was kept, what was cut,
   and the craft numbers.
3. **A comparison with our editor:** each of our rules (45–59 s, at most 2
   cuts per 10 s, no piece under 1.8 s, chronological only, end on the
   sentence, pads) set against what the winners actually do. Any rule the
   winners break gets removed or changed.

## Replacing the old editor

- **Story choices:** for a new banger, pull the 3–5 most similar winning edits
  from the library (same kind of exchange, similar length). Give them to the
  brain as worked examples ("from this source they kept these lines, dropped
  these"), and have it cut ours the same way. The long rule list in
  `EDIT_PROMPT` gets shorter as rules are replaced by examples.
- **Cut craft:** deterministic code applies the measured millisecond numbers
  to every cut: out-point, in-point, fades, J/L-cuts, zoom timing, caption
  timing and end hold. No guessing.
- **Scoring:** hold out a set of rival Shorts, cut the same moments with our
  editor, and measure the overlap with the rival's cut (the share of kept time
  both chose) and the cut-craft error in ms. That number is how we know the
  editor improved, instead of asking Nathan to watch every render.
- The old rule-based editor stays as a fallback until the new one beats it on
  the held-out score and Nathan approves a few real renders.

## Stages

1. **Pilot** (running): about 20 top rival Shorts, the controls, and a first
   report.
2. **Full run:** every Boyd Short on every rival channel, weighted report, and
   the example library.
3. **Cut-craft engine:** apply the measured ms numbers in the render. Check it
   by re-measuring our own output with the same tool.
4. **Example-driven story editor:** held-out overlap score; switch over when it
   wins.
5. **Keep learning:** re-run on new rival Shorts weekly, and add our own posted
   Shorts' view results so the rulebook also learns from our channel.

## Limits

- It learns from what rivals did. The view weighting is what separates their
  hits from their misses. Views also depend on the case and the title, which
  is why packaging is recorded separately.
- A Short cut from a stream we do not have cannot be aligned. It is listed,
  not guessed.
- Rival re-encodes and any music under the speech lower the alignment
  precision. Each measurement carries its confidence.
