# Viral court Shorts: describe the opening (Haiku)

Each assigned Short has:
- `meta/<id>.json`: title, channel, views, and `heatmap`, YouTube's public "Most replayed" curve. It has 100 segments with values 0-1, where 1 is the most replayed part. It can be null.
- `words/<id>.json`: the words in the first 9 s as `[start, end, word]`.
- three frames: `frames/<id>_0.3.jpg`, `_1.5.jpg` and `_3.0.jpg`.

All paths are under `C:\Users\natha\Projects\boyd-clips\work\viral\`.

For each id, Read its meta and words files, open all three frames with Read and look at them, then write
`notes/<id>.json`:

```json
{
  "id": "...",
  "said_0_3s": "exact words in the first 3 s",
  "speaker_0_3s": "judge | defendant | lawyer | narrator | victim/family | other | none",
  "opening_kind": "accusation | consequence/sentence | shocking fact | question | excuse/plea | outburst/reaction | narration | procedure | other",
  "stake_in_first_sentence": "the concrete stake or shock a stranger learns in the first sentence, or 'none'",
  "resolved_within_3s": true,
  "on_screen_text_0s": "exact big text overlay on the first frame, or 'none'",
  "text_overlay_style": "none | headline banner | captions only | headline + captions",
  "first_frame": "who and what is in frame, layout (split screen? single face? zoom?), emotion visible",
  "visual_motion_0_3s": "what changes between the 0.3 s, 1.5 s and 3 s frames (cut, zoom, new person, nothing)",
  "heatmap_peak_segment": "index 0-99 of the max heatmap value, or null",
  "heatmap_shape": "one short phrase, e.g. 'peak at start then flat', 'second peak at 60% = payoff replayed'"
}
```

Describe only what is in the files and frames, and never invent words. Write only inside `notes\`.
Final message: one line per id with views and opening_kind.
