# thumbfirst - package a case before rendering it

Nathan, 2026-10-11: *"everybody gets to post the same exact footage, but really what only matters is the title and
thumbnail ... make something separate real quick to test our theory out, that just focuses on making the
thumbnails of the videos before it even renders the short and the long form video."*

Separate from the production pipeline: it only reads it (transcripts in `work/`, `state/clip_alignment.json`, the
section downloader in `src/boydclips/render.py`) and writes to `D:/Boyd Clips/thumbfirst/<case>/`. Thumbnails
are made two ways:

- `tf.py compose` builds a local composite from real frames (Pillow, Anton). It spends no image credits, but it
  lost on face quality against the AI-cleaned faces in rival thumbnails.
- `gen.py JOB.json ...` generates a thumbnail through the production image runner (`cover_gen.CodexRunner`) and
  face check (`face_gate`), unchanged, and runs jobs in parallel. It spends image generation. Nathan approved
  it for this experiment on 2026-10-11 (*"Okay I approve to fill the gap"*, after the local composites lost on
  face quality). Each result is checked against the real frames named in the job's `faces_from`.

## Flow

1. `python thumbfirst/tf.py cases` reads `docs/VIDEO_QUEUE.md` into `thumbfirst/cases.json`, with same-case
   rival uploads found in `state/clip_alignment.json`.
2. Per case: read the hearing (`transcript`), pull rival thumbnails and views (`rivals`), download the moments
   (`clip`), choose real frames (`frames`, `peek`), compose A/B/C (`compose SPEC.json`), write `package.json`.
3. `feed CASE` puts our thumbnails and the rivals' in one shuffled mock feed (`feed_blind.jpg`; the answer key
   is `feed_key.json`) for blind click judges.
4. `bestgrid ITEMS.json` and `board` lay every case's thumbnails side by side to rank which cases to make first.

The three slots follow spec/SPEC.md section 5: meaningfully different comparisons chosen per case from that
hearing's strongest truthful moments. Boyd's question, the clash, the fact and looks such as Face-Off and Freeze
Frame (2026-10-11) are treatments to choose from, not fixed categories every case must fill.

## Limits

- AI judges are advice, not CTR. The real test is YouTube Test & Compare on posted videos.
- Quotes come from auto-captions; verify against audio before production (`tools/package_case.py` does).
- Local composites use the raw 720p Zoom frames; rival thumbnails often use AI-cleaned faces. The
  production route (`boyd package --approve`) can rebuild a winning concept with clean faces on Nathan's OK.
