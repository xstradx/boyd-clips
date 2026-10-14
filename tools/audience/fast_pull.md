# Fast Studio pull: every video's retention in about 20 seconds

Measured 2026-10-08 on Texas Trial Tracker (96 videos listed, 79 public:
35 Shorts, 44 long-forms):

| step | time |
|---|---|
| open Studio, capture Studio's own request headers | 7.5 s |
| list every video on the channel (2 pages of 50) | 0.5 s |
| 3 analytics cards for all 79 public videos, 6 at a time | 8.0-8.9 s (**0.11 s per video**) |
| per-page screen reading, the old way (`studio_retention_reader.js`) | about 25-35 s per video, plus failures |

The slow part now is moving the text out of Chrome (see step 4), not Studio.

Read-only: it asks Studio for the same numbers the Analytics page shows. It
never clicks Apply, Save, Publish or changes a setting.

## How it works

Studio's Analytics page gets its numbers from one internal endpoint,
`POST https://studio.youtube.com/youtubei/v1/yta_web/get_cards?alt=json`. The
body names a screen entity (`{"videoId": ...}` or `{"channelId": ...}`), a time
period, and a list of card configs. Three cards are enough:

| card config | what comes back |
|---|---|
| `audienceRetentionHighlightsCardConfig: {}` | `videosData[0].retentionValues`: 100 points of the audience-retention line (absolute %, the same line the chart draws; point i is at second i * duration / 99), `metricTotals` (`views`, `avgViewDurationMillis`, `avgPercentageWatched`, and for Shorts `shortsFeedImpressionsVtr`), and Studio's own `highlights` (intro, dips, spikes) |
| `stackedBarCardConfig: {metric: "SHORTS_FEED_IMPRESSIONS_VTR"}` | Shorts "stayed to watch" (Viewed vs swiped away). Meaningless for long-forms |
| `keyMetricCardConfig` with `VIDEO_THUMBNAIL_IMPRESSIONS`, `VIDEO_THUMBNAIL_IMPRESSIONS_VTR`, `EXTERNAL_VIEWS`, `AVERAGE_WATCH_TIME` | thumbnail impressions and click-through rate (long-forms; Shorts show only non-feed impressions), views, average view duration (ms) |

Lifetime = `timePeriod: {referencePoint: "TIME_PERIOD_REFERENCE_POINT_SINCE_PUBLISH", timePeriodType: "ANALYTICS_TIME_PERIOD_TYPE_SINCE_PUBLISH", entity: {videoId}}`.

The video list comes from `POST /youtubei/v1/creator/list_creator_videos?alt=json`
with `filter: {and: {operands: [{channelIdIs: {value: <channel id>}}]}}`,
`pageSize: 50`, a small `mask` (videoId, title, lengthSeconds,
timePublishedSeconds, privacy, contentType) and `pageToken` from the previous
page's `nextPageToken`.

Both calls need Studio's signed request headers. A plain `fetch` with cookies
gets 401. The script does not build those headers: it keeps the headers Studio
itself attached to its own `get_cards` request (an XHR) in page memory and reuses
them. They are never printed, returned or saved. They stay valid for the session;
on a 401, rerun snippet 1.

## Steps (Claude in Chrome, one automation tab)

1. `navigate` the tab to `https://studio.youtube.com/`.
2. `javascript_tool`: paste SNIPPET 1 from `tools/audience/fast_pull.js` (wrap in
   `await`). It fakes a visible tab (the extension window is hidden), clicks
   Analytics, and waits until Studio's own `get_cards` call has been seen.
   Prints `headers captured`.
3. `javascript_tool`: paste SNIPPET 2. It lists the channel, pulls the cards for
   every public video and writes one line per video into an `<article>` on the
   page (it replaces the page body; reload Studio afterwards). Prints the
   timing header. Format per line:
   `id|S or L|duration_s|published_unix|views|avg_view_ms|avg_pct_viewed|stayed|impressions|ctr|r0,...,r99|title`
4. `get_page_text` returns the lines (about 35-50 KB for 79 videos). Save them to
   `research/audience/<date>_fastpull/pull.txt`. `javascript_tool` truncates
   long return values, so use `get_page_text`.
5. `python tools/audience/fast_pull_import.py research/audience/<date>_fastpull/pull.txt`
   writes `state/studio/<id>.json` for every video (keeps fields it does not
   measure, such as `test_compare`), then
   `python -m boydclips.cli outcomes --no-fetch`.
6. `python research/audience/2026-10-08_fastpull/analyze.py` prints each video's
   hook numbers (Shorts: stayed, keep at 3 s and 10 s; long-forms: % watching at
   10/30/60 s) and its biggest drops, and writes `metrics.json` beside it.

Tried and not used: posting the result to a local `127.0.0.1` receiver from the
Studio tab hung (Chrome now asks the user before a site may reach the local
network). If Nathan ever allows that once for studio.youtube.com, step 4 becomes
a single `fetch` and the whole pull is under a minute end to end.

## Checked against the screen read

On 2026-10-08 the fast pull matched the 2026-10-07 per-page reads for all 35
Shorts: stayed-to-watch within 0.2 point for 33 of them (the two newest moved
0.4 and 1.1 points with a day of new views), average view duration within 1 s
(except the 2-day-old poll-worker Short, 80 -> 87 s), curve points within 1-5
points (the old reader sampled the drawn line at whole seconds).
