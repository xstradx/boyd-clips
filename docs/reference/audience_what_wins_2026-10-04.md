# What our audience actually clicks - measured 2026-10-04

Nathan: "we need to know what people really like to get more audience" / "how are we going to make them choose OUR video over everyone else's EVERYTIME" / "what if theirs suck too".
Raw numbers: `data/audience_2026-10-04/studio_2026-10-04.md`.

## 1. Our own Studio numbers (lifetime)
- Best Boyd CTR: "She Showed Up to Court High on Meth" 10.5% (78k impressions, 20.5k views). Short sentence, one concrete shocking fact.
- Worst: two-clause explainers, 0.8-2.2% ("...Says He Didn't Know the Car Was Stolen - The Judge Isn't Buying It" 0.8%). Low CTR = YouTube stops showing it.
- High-profile stories dwarf everything (Soto trial 3 of the top 3; rapper IZZY93 Short 79% stayed, 40k views).
- Shorts stayed-to-watch: channel 76.4%; best 84.6% (birthday reality check), worst 42.1% (gang member early release).

## 2. What viewers of 10M-view crime videos say (top comments, read in Chrome)
- They quote the sharpest exchange back word for word ("I hear voices" / "That's called thinking", 81K likes).
- A liar or fake getting caught ("Stupid people always think others are dumber than they are").
- Clear hero and villain; a sympathetic person (the 8-year-old who saved his siblings, the husband calling his wife "sweetie").
- Anger at the system ("the judges who let them out").

## 3. What the giants' feed looks like
- Titles: one plain sentence with a twist or irony. "Mom Gets So Drunk Her Own 8-Year-Old Turns Her In" (9.8M).
- Thumbnails: ONE real dramatic moment with a visible reaction, little or no text.

## 4. Feed test (tools/feed_check.py)
Our thumbnail + title among giant hits at phone size; Codex picks one. First test: pizza-sequel B LOST (rank 3/6): "his similar expressions make the moment look subdued"; fix = his real shocked reaction. JCS won on curiosity.

## What changed in the pipeline
- `tools/package_case.py`: A/B/C are three different bets - A the quote moment, B the irony/contrast (faces must look different), C the curiosity - with this evidence in the brief.
- `generate` runs the feed test after the images; a slot that loses is remade before Nathan sees it.
- Shared click check (`locked_packaging.CLICK_PROMPT`) scores as a cold viewer: "would this make it to the algorithm".
