"""Grok researches the court-clip niche and writes a reference brief.

Nathan, 2026-09-29: "can grok bot go gain knoledge about our neiche to help
you work and understand better". Grok has live X and web search; Claude does
not. Output goes to docs/reference/niche/ - research that informs and binds
nothing (CLAUDE.md), and rival findings are knowledge, not a template (memory
boyd-rival-data-no-anchoring).

Every URL in the brief is opened by script afterwards; dead links are struck
through and counted, because Grok invents links (first buzz run, 2026-09-29).

    python tools/grok_niche_research.py [--topic KEY ...]
"""
from __future__ import annotations

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips import grok  # noqa: E402

CONTEXT = """Today is {today}. You are researching for a small YouTube channel, Texas Trial
Tracker, that clips Judge Stephanie Boyd's 187th District Court (Bexar County,
San Antonio, Texas) public livestream into long videos and Shorts: probation
revocations, sentencings, pleas, bond hearings. The audience skews older.

Rules: use web search and your X search tools. Only state things you found;
give a real URL for every claim with numbers (views, subscribers, dates). Only
cite pages you actually opened. If you could not find something, say "not
found" - that is useful. No filler, no generic YouTube advice that would apply
to any channel. Markdown, tight, headed sections.
"""

TOPICS = {
    "landscape": """TOPIC: the court-clip YouTube niche right now.
- The 10 biggest channels posting courtroom / judge clips (Law&Crime, Court TV, and the
  smaller clip channels). For each: subscribers, typical views per video and per Short in the
  last 90 days, upload cadence, long-form vs Shorts mix, and the one thing they do that
  seems to drive their views.
- Which channels specifically clip Judge Stephanie Boyd, and their top 10 Boyd videos by
  views (title, views, date, URL).
- Which judges' livestreams are the most clipped (Boyd, Fleischer, Simpson, etc.) and how
  Boyd compares.
- Gaps: what viewers ask for in comments that nobody makes.""",
    "boyd": """TOPIC: Judge Stephanie Boyd herself and her court.
- Background: career, elections, reputation, anything newsworthy in 2025-2026.
- The Texas Commission on Judicial Conduct public warning (2026) related to her YouTube
  channel / conduct: what it said, and whether it changed how or whether her court is
  livestreamed.
- Her livestream: where it is posted, schedule, anything announced about stopping,
  restricting or changing it.
- Her most famous moments and catchphrases that clip channels and commenters repeat.
- Public sentiment on X and in YouTube comments: what people love or hate about her.""",
    "audience": """TOPIC: who watches court clips and why.
- Audience demographics and viewing habits for courtroom content (age, gender, device,
  time of day) - cite studies or creator reports.
- The most common reactions and themes in comments on top judge-clip videos (quote short
  real examples with URLs).
- What makes court Shorts go viral in 2026 vs long-form: hooks, lengths, captions, the
  first 3 seconds, title patterns - from creator interviews, case studies or data.""",
    "policy": """TOPIC: YouTube rules and money for court-clip channels in 2025-2026.
- YouTube Partner Program 'reused content' / 'inauthentic content' policy: current text,
  2025-2026 changes, and documented cases of court-clip or livestream-clip channels
  demonetized or approved. What reviewers accept as 'significant original commentary'.
- Advertiser-friendly guidelines that commonly hit court clips (profanity, violence,
  sensitive events) and how clip channels handle them.
- Copyright / fair use and public court livestreams: any takedowns or disputes involving
  judge livestream clips.
- Typical RPM for court / true-crime content in 2026.""",
}


def verify_links(text: str) -> tuple[str, dict[str, int]]:
    urls = sorted(set(u.rstrip(").,;]*>'\"") for u in re.findall(r"https?://[^\s)>\]]+", text)))
    with ThreadPoolExecutor(8) as pool:
        verdict = dict(zip(urls, pool.map(grok.verify_url, urls)))
    for url, v in verdict.items():
        if v == "dead":
            text = text.replace(url, f"~~{url}~~ (DEAD LINK - claim unverified)")
        elif v == "unknown":
            text = text.replace(url, f"{url} (not opened by script)")
    counts = {k: list(verdict.values()).count(k) for k in ("ok", "unknown", "dead")}
    return text, counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", nargs="*", choices=sorted(TOPICS), default=sorted(TOPICS))
    args = ap.parse_args()
    today = date.today().isoformat()
    out_dir = ROOT / "docs" / "reference" / "niche"
    out_dir.mkdir(parents=True, exist_ok=True)

    def run(key):
        try:
            body = grok.ask(CONTEXT.format(today=today) + "\n" + TOPICS[key], timeout_s=1200)
        except grok.GrokError as exc:
            return key, f"_Grok failed: {exc}_", {}
        body, counts = verify_links(body)
        return key, body, counts

    with ThreadPoolExecutor(len(args.topic)) as pool:
        results = list(pool.map(run, args.topic))

    for key, body, counts in results:
        header = (f"# Niche research: {key} ({today})\n\n"
                  f"Written by Grok (live web + X search), links checked by script: "
                  f"{counts.get('ok', 0)} opened, {counts.get('unknown', 0)} not openable by script, "
                  f"{counts.get('dead', 0)} dead (struck through - treat those claims as unverified).\n"
                  "Research only: informs, binds nothing. Rival patterns are knowledge, not a template.\n\n")
        path = out_dir / f"{today}_{key}.md"
        path.write_text(header + body.strip() + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}  links ok {counts.get('ok', 0)} / "
              f"unknown {counts.get('unknown', 0)} / dead {counts.get('dead', 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
