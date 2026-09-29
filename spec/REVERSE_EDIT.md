# Reverse-engineering the winning Shorts

Status: pilot done; stages 3 and 4 live 2026-09-29 (see Stages). Owner: Nathan.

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
3. **A comparison with our editor:** each of our rules set against what the
   winners actually do. Done for the pilot: the 45-59 s length, the
   2-cuts-per-10 s and 1.8 s-piece limits are gone (SPEC §4); the pads are
   measured (below). Chronological order stays, except the one hook cold open.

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
- The rule cut stays only as the fallback when no example loads or the brain
  call fails.

## Cut craft decisions

Stage 3, decided 2026-09-29 from the pilot (research/rival_shorts, 63 interior
cuts across 34 aligned winning Shorts; the ~290-Short run will replace these
numbers). Nathan: *"youre sopposed to mog still"* - their numbers are evidence,
not a template - and *"when correcting stuff dont just add take away the bs"*.
All numbers are reverse_edit's own measures (tools/reverse_edit.py `acoustic`,
`cut_craft`, `edge_fit`), so ours and theirs are the same ruler.

**Read the rival numbers with this in mind.** Boyd's stream is noise-gated
Zoom audio: 8-49 % of every source is digital silence, so reverse_edit's floor
sits at -76..-90 dBFS and "voice" is anything 24 dB above it (-52..-66 dBFS),
including gate-open room tone between words. A cut between two words of
running speech therefore measures as "inside the word" by up to seconds (their
-1104, -1142, -977 ms rows; our own brain cut: -2217 ms). The unweighted
medians (out -12 ms, in +22, join 127) mix those with real pause cuts. Their 13
cuts with a pause on both sides - the craft we can compare - measure out +41 ms
(IQR 25..153), in +138 (56..246), join 215 (117..399). The views-weighted join
(1024 ms) is one 3.2 M-view Short's single 60 s skip; one cut is not a rule.

| Parameter | Rivals | Verdict | Ours (target) | Config |
|---|---|---|---|---|
| Out-point after the kept word's voice | -12 ms all; +41 clean; 37/63 "inside" | **REJECT** the clip; keep the decay | +50 ms | `join_out_s: 0.14` |
| In-point before the next word's onset | +22 ms all; +138 clean; 29/63 "inside" | **ADOPT** a real lead, not their clip | +100 ms | `join_in_s: 0.11` |
| Pause heard at the join | 127 ms all; 215 clean | **ADOPT** tight (their range) | 150 ms | the two pads |
| Dead stretch > 2.5 s | trimmed pauses heard ~190 ms | **ADOPT**: the cut is a join like any other | out + in pads, as planned (was 2 x 300 ms; not separately measured) | `keep_gap_s` removed |
| Short gap in running speech | cut anywhere in it | **BEAT**: never past the middle of the gap, so the edge is not on the omitted word's attack | edge level at the out-point -24.8 -> -40.4 dB under speech (crowbar cut 1) | code |
| First frame vs first sound | -18 ms (27/34 start in a word) | **REJECT** | +40 ms | `head_pad_s: 0.05` |
| Last sample vs last sound | -3 ms (19/34 end in a word) | **REJECT**: the payoff rings out | ~+200 ms, then the end card | `final_tail_s: 0.25` (was 0.5) |
| Fade at a join | 0/0 ms at 47/63 | **BEAT**, but not with the 5-10 ms micro-fade first proposed: measured, it leaves clicks | 15 ms (kept) | `output.short.join_fade_ms: 15` |

**Fade measurement** (tools/cut_craft_check.py `--fades`, 43 joins of the
crowbar hearing, high-band > 3 kHz energy in the 4 ms at the splice): joins
with a click within 40 dB of the speech - hard 12 (worst -1.3 dB, as loud as
the speech's own highs), 5 ms 5 (worst -17), 10 ms 3, 15 ms 2 (worst -27),
20 ms 2 (-29). 15 ms is where the gain stops; it sits inside the pads, so it
takes nothing audible. Rival hard cuts click; ours do not.

**Verified** (tools/cut_craft_check.py: the live `_segments_for` ->
`_fit_to_audio` and the Short's audio join, rendered audio-only from
work/2ke8yWbgfnk/2ke8yWbgfnk_5258_5234.00-6163.00.mp4, then measured BLIND by
`reverse_edit.analyze_pair`). Every other line of the hearing, 43 planned
cuts, 40 measured, 31 with a source pause both sides:

| Median over pause cuts | before (0.18 / 0.05 / keep 0.3 / tail 0.5) | after | target |
|---|---:|---:|---:|
| out-point ms | 107 | 61 | 50 +- 30 |
| in-point ms | 40 | 98 | 100 +- 30 |
| pause heard at the join ms | 143 | 162 | 150 +- 30 |
| last sample after the last voice ms | 485 | 240 | ~200 |
| audible clips (tool says inside AND within 30 dB of speech) | 0 of 29 | 0 of 31 | 0 |

Before, the join pause was already ~143 ms: the "our keep_gap is much longer"
guess held only for dead-air trims (600 ms heard). What changed is where the
pause sits - less dead tail after the word, a real lead before the next one -
plus the dead-air join and the short-gap cap. The brain's 4 cuts of the
rendered crowbar Short all fall in running speech (no source pause), so the
tool cannot score them; the cap moved two out-points off the next word's
attack (edge -24.8 -> -40.4 dB, -23.5 -> -37.3 dB under speech). One edge
(5606.4 s) is a transcript boundary in continuous speech at speech level,
before and after - a line-choice problem, not a pad problem.

**Re-tune from the new data without code:** edit `output.short.cut_craft`
(targets) in config/pipeline.yaml, run `python tools/cut_craft_check.py`, and
move each pad by (target - measured median); pads live in
`output.short.banger`, the fade in `output.short.join_fade_ms`.

## Stages

1. **Pilot** (running): about 20 top rival Shorts, the controls, and a first
   report.
2. **Full run:** every Boyd Short on every rival channel, weighted report, and
   the example library.
3. **Cut-craft engine** (done 2026-09-29, "Cut craft decisions" above): apply
   the measured ms numbers in the render. Check it by re-measuring our own
   output with the same tool (tools/cut_craft_check.py).
4. **Example-driven story editor** (live 2026-09-28, `edit_examples.py`,
   EDIT_VERSION now v13-hook): held-out overlap median 0.36 vs 0.34 for the old
   rule prompt - not clearly better; `tools/eval_editor.py` re-scores it.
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
