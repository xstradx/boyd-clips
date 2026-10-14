# Audience learning loop: where viewers swiped or left, and why

Output: `research/AUDIENCE_LESSONS.md`. Its editor-brief block reaches the Short
edit brain as `audience_evidence` (`src/boydclips/audience.py`). The first full
read was 2026-10-07 (`research/audience/2026-10-07/`).

Run it every few weeks, or after about 10 new Shorts have been up for 3+ days
(Studio lags 2-3 days).

## 1. Read Studio (Nathan's logged-in Chrome, read-only)

**Use the fast pull first: `fast_pull.md`** (2026-10-08). It asks Studio's own
analytics endpoint for every video at once: about 0.1 s per video, 79 videos in
under 10 s, Shorts and long-forms. The per-page reader below is the fallback.

There are no API credentials on this PC, so the numbers come from the Studio
page itself. `studio_retention_reader.js` opens a video's Analytics >
Engagement tab, reads "Stayed to watch", the average view duration and the
audience-retention chart line (SVG path -> seconds and %, scaled from the
chart's own axis labels), and saves the result in the page's localStorage under
`boyd_ret_<id>`.

Measured gotchas (2026-10-07):
- The Chrome window the extension drives is usually hidden. Studio does not
  render charts in a hidden tab, and Chrome throttles chained timers there. The
  reader fakes `visibilityState` and drives rendering with plain timeouts. Use
  one fresh page per video. Switching videos in place with `pushState`
  sometimes left the previous video's chart in the DOM.
- Store the reader once:
  `localStorage.setItem("boyd_grab", <the file's text with "return " before its last line>)`.
  Then, for each video, run `navigate` to
  `https://studio.youtube.com/video/<ID>/analytics/tab-overview/period-default` followed by
  `await (new Function('return (async()=>{'+localStorage.getItem('boyd_grab')+'})()'))()`.
  Batch three or four videos per `browser_batch`. Each run prints the sidebar title,
  so a mismatched video is visible.
- The y-axis varies (150%, 180% ...) because Shorts loop. The reader scales from
  whatever labels it finds.
- Do not build auth headers for Studio's internal API. Read only what the page shows.
- To get the data out, put `JSON.stringify` of every `boyd_ret_*` value into
  a `<main>` element and use `get_page_text`. `javascript_tool` truncates long
  return values.

Write each reading to `state/studio/<id>.json` in the `docs/STUDIO-READ.md`
format (`stayed_to_watch_pct`, `average_view_duration_s`, `duration_s`,
`retention` as `{t_s, pct}`). Then `python -m boydclips.cli outcomes --no-fetch`
puts the numbers on the outcomes report.

## 2. Line the curves up with what was said

    python tools/audience/learn.py

This downloads the posted files, transcribes them (large-v3, word timings),
finds each Short's cliffs, grabs frames, and writes one packet per Short
to `work/audience/packets/`.

## 3. Describe every opening and cliff (Haiku swarm)

One Haiku agent per 4-5 packets, each following
`research/audience/2026-10-07/ANALYST_BRIEF.md`. They write
`notes/<id>.json`: what is said and shown in the first 3 s, and the likely
reason at each cliff, with confidence.

## 4. Decide what is true (Opus)

Opus reads the numbers and notes and tests each idea against all Shorts
before it goes in the lessons. On 2026-10-07 the silence and end-card ideas
were tested and showed no effect, so they are recorded as such. It then
rebuilds `research/audience/hook_bank.json`, re-runs the blind judge test
(`research/audience/2026-10-07/calibration/run.py`), checks each Short's
`plan.story.hook_alternatives` against its real swipe rate, and rewrites
`research/AUDIENCE_LESSONS.md`, keeping its editor-brief block short.
