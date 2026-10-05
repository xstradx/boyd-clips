# Finding entertaining hearings — 8 methods, run 2026-10-04

Why: the pizza sequel (2026-10-04) was correct but boring. Nathan: "think outside the box on how to get real entertaining clips" / "do all 8 and make the list of videos were gonna do".
Data: `data/ent_finder_2026-10-04/` (scripts, every hearing's signals, both AI verdicts).

| # | Method | Result |
|---|---|---|
| 1 | Live-chat spikes | Dead: her streams keep no chat replay (checked 4). Swapped for rival-clip comments; that scrape tripped YouTube's bot check and was stopped (not bypassed). |
| 2 | Timestamp comments on her streams | Weak: 323 streams read, 8 timestamp comments total. Not worth running again. |
| 3 | Rival proof | Works: 354 hearings mapped to rival uploads with view counts. Note: rivals' top-viewed ones often read as routine in transcript (visual moments). |
| 4 | Audio | Caption sound tags ([laughter], [applause]) over 7,049 hearings, plus a real loudness-spike count on finalists (half-second RMS > median +12 dB). |
| 5 | Faces/visual | Contact sheet -> Codex vision: layout, defendant face, visible reactions, visual score. |
| 6 | Text-a-friend test | Strongest filter. Claude Sonnet 5.5 on 93 candidates, Codex gpt-6.1-sol on 32 finalists; the two agree closely (top 5 both 7-8). Most candidates score 2-3 = routine. |
| 7 | Shorts as test market | Our Shorts that popped: Carl Robinson "Sounding Smart" (H_hXwF2dl7E), "Don't Put Jesus On Me" (mvGmUbuS0sU). Caution: Porus Short 22k views, its long-form 555 - a popped Short nominates, it does not prove. |
| 8 | Recurring characters | 180 names in 3+ streams (many common-name collisions). Real arcs: Thomas Henson (5 hearings 2022-2024, rival "BACK AGAIN" 1M views), Carl Robinson (2026-03 to 04). Verify identity with records before building. |

Pipeline: rank by method 6 (two AIs) after nominating with 3/4/5/7/8. Methods 4+5 need media; finalists without local video wait for YouTube to unblock (av_pass.py wait).
