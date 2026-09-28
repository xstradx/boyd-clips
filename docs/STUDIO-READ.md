# Studio read: what to capture for `boyd outcomes`

Retention curves and Test & Compare results exist only in YouTube Studio (no
API credentials on this PC). The `youtube-channel` skill reads them in Nathan's
logged-in Chrome. This file says exactly what that read writes so
`boyd outcomes` can use it. Reading Studio changes nothing on YouTube; do not
click Apply, Stop test, or edit anything while capturing.

## Where

One file per video: `state/studio/<video_id>.json` in the main repo. Overwrite
the file on each read (the ledger in `state/outcomes.jsonl` keeps the public
counters over time; the Studio file is the latest reading). `boyd outcomes`
ignores a file whose `video_id` does not match its filename.

## Format

```json
{
  "video_id": "6zc39IsZg9E",
  "captured_at": "2026-09-28T15:10:00-05:00",
  "captured_by": "youtube-channel skill, Studio in Nathan's Chrome",
  "range": "lifetime",
  "average_view_duration_s": 21.4,
  "average_view_percentage": 64.3,
  "stayed_to_watch_pct": 71.2,
  "impressions": 18400,
  "impressions_ctr_pct": 4.1,
  "retention": [
    {"t_s": 0, "pct": 100},
    {"t_s": 3, "pct": 88},
    {"t_s": 10, "pct": 74},
    {"t_s": 30, "pct": 52}
  ],
  "test_compare": {
    "kind": "title",
    "status": "winner",
    "winner": "B",
    "ended_at": "2026-09-27",
    "variants": [
      {"label": "A", "title": "...", "thumbnail_text": "...", "watch_time_share_pct": 30.1},
      {"label": "B", "title": "...", "thumbnail_text": "...", "watch_time_share_pct": 45.0},
      {"label": "C", "title": "...", "thumbnail_text": "...", "watch_time_share_pct": 24.9}
    ]
  }
}
```

Leave out any field Studio does not show. Do not write 0 for a missing number.

## What to capture, and where it is in Studio

Studio -> Content -> the video -> **Analytics**, range **Lifetime**:

| field | where |
|---|---|
| `average_view_duration_s` | Engagement tab, "Average view duration" (convert m:ss to seconds) |
| `average_view_percentage` | Engagement tab, "Average percentage viewed" |
| `stayed_to_watch_pct` | Shorts only: Engagement tab, "Viewed vs. swiped away", the Viewed % |
| `impressions`, `impressions_ctr_pct` | Reach tab, "Impressions" and "Impressions click-through rate" (long-forms; Shorts often show none) |
| `retention` | Engagement tab, "Audience retention" chart: hover and record `pct` at 0, 3, 5, 10, 15, 20, 30 s and then every 15 s to the end for a Short; for a long-form at 0, 15, 30, 60 s, then every 60 s. `t_s` is the video second, `pct` the absolute audience % the tooltip shows (not the "typical" comparison line) |

Studio -> the video -> **Details** -> **Test & compare** (only when a test was run):

| field | where |
|---|---|
| `test_compare.kind` | `title`, `thumbnail`, or `title_thumbnail`, whichever was tested |
| `test_compare.status` | `winner` when Studio names a winner; `running`; `inconclusive` when it says no clear winner |
| `test_compare.winner` | the label (A/B/C, in the order Studio lists them) of the variant Studio marks as winner or "Performed best" |
| `variants[].title` / `thumbnail_text` | the exact text of each variant; `thumbnail_text` is the words on that thumbnail |
| `variants[].watch_time_share_pct` | the watch-time share Studio shows for each variant |
| `test_compare.ended_at` | date the test ended (YYYY-MM-DD) |

## What `boyd outcomes` does with it

- Adds average % viewed, retention at 30 s, stayed-to-watch and the test winner
  to the video's row in `out/outcomes/REPORT.md` and `state/outcomes.jsonl`.
- Every test with `status: "winner"` goes into `research/packaging_results.json`:
  the winning variant under `approved`, the others under `rejected`, each with
  its title, thumbnail text, watch-time share, video id and review folder. That
  file is rebuilt from `state/studio/` on every run, so fix a wrong capture in
  the Studio file, not in the results file. Running and inconclusive tests are
  not written as results.

Which videos still need a read: the last line of `out/outcomes/REPORT.md`
("Studio reads missing for ...").
