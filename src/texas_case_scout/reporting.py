"""Reproducible JSON and Markdown reports; no transmission or media retrieval."""
from __future__ import annotations

import json
from pathlib import Path

from .evaluation import draft_request, is_current, score_opportunity
from .models import utc_now


def _links(urls):
    return " ".join(f"[Source {i + 1}]({url})" for i, url in enumerate(dict.fromkeys(urls)))


def _statement(row):
    return row["text"] + " " + _links(row["source_urls"])


def build_results(cases, *, top=10):
    if type(top) is not int or not 1 <= top <= 10:
        raise ValueError("top must be 1 to 10")
    reviewed, incomplete = [], []
    for case in cases:
        if not is_current(case):
            incomplete.append({"case_id": case.case_id, "subject_name": case.defendant_name,
                               "reason": "STALE_EVALUATION" if case.evaluation else "NOT_EVALUATED"})
            continue
        score = score_opportunity(case, case.evaluation)
        reviewed.append({"case": case.to_dict(), "result": score, "draft_request": draft_request(case.evaluation)})
    ranked = sorted((c for c in reviewed if c["result"]["eligible"]), key=lambda r: (-r["result"]["score"], r["case"]["case_id"]))
    held = [c for c in reviewed if not c["result"]["eligible"]]
    return {"system_version": "TEXAS_CASE_SCOUT_V1", "generated_at": utc_now(), "top": ranked[:top],
            "other_reviewed": ranked[top:], "held": held, "incomplete": incomplete,
            "limitations": "Analyst-reviewed public evidence. Scores are editorial heuristics, not expected views. "
                            "Appeal absence is never proven by missing search results. No requests sent or media reused."}


def render_markdown(data):
    lines = ["# Texas Case Scout V1 — Top 10 opportunities", "", f"Generated {data['generated_at']}", "",
             data["limitations"], "", f"{len(data['top'])} ranked entries; {len(data['other_reviewed'])} additional eligible candidates; {len(data['held'])} held; {len(data['incomplete'])} incomplete. No padding.", "",
             "A numeric rank does not override a HOLD or SKIP recommendation. Read the recommendation and missing information before selecting a case.", ""]

    def entry(item, heading):
        case, result = item["case"], item["result"]
        review, research = case["evaluation"], case["research"]
        lines.extend([heading, "", f"**SCORE: {result['score']}/100** — {result['recommendation']}", "",
            "Components: " + "; ".join(f"{k}: {v}" for k, v in result["components"].items()), "",
            "**CASE**", "", _statement(review["summary"]), "",
            "**WHY PEOPLE KNOW IT**", "", review["rubric"]["story_recognition"]["reason"] + " " + _links(review["rubric"]["story_recognition"]["source_urls"]), "",
            "**CURRENT STATUS**", "", f"{research['status']}. {research['conclusion']['reason']}", "",
            f"Appeal: {research['appeal']['status']}. {research['appeal']['limitations']}", ""])
        fact_map = {f["id"]: f for f in research["facts"]}
        lines.extend([_links([url for fid in research["conclusion"]["fact_ids"] + research["appeal"]["fact_ids"] for url in fact_map[fid]["source_urls"]]), "",
                      "**ARREST STORY**", ""])
        lines.extend(f"{step['order']}. {step['when']}: {step['text']} {_links(step['source_urls'])}" for step in research["arrest_story"])
        if not research["arrest_story"]:
            lines.append("Original arrest details remain unverified.")
        lines.extend(["", "**LIKELY FOOTAGE** — predictions, not located recordings", ""])
        for kind, media in research["media"].items():
            urls = [url for fid in media["fact_ids"] for url in fact_map[fid]["source_urls"]]
            lines.append(f"- {kind}: {media['rating']}. {media['reason']} {_links(urls)}")
        lines.extend(["", "**FOOTAGE ALREADY ONLINE**", "", ", ".join(result["footage_availability"]), ""])
        for media in review["public_footage"]:
            lines.append(f"- {media['media_type']} / {media['scope']} / {media['basis']}: {media['description']} {_links(media['source_urls'])} Government source: {_statement(media['government_source'])}")
        sat = result["saturation"]
        lines.extend(["", "**YOUTUBE SATURATION**", "", f"{sat['score'] if sat['score'] is not None else 'UNKNOWN'}/100. Confidence: {sat['confidence']}. {sat['limitation']}", ""])
        for video in review["videos"]:
            lines.append(f"- [{video['title']}]({video['url']}) — {video['channel']}; uploaded {video['upload_date'] or 'unknown'}; views {video['views'] if video['views'] is not None else 'unknown'} at {video['observed_at']}; same police footage {video['same_police_footage']}; {video['reason']}")
        lines.extend(["", "**REQUEST READINESS**", "", result["request_readiness"]["request_ready"] + ". " + result["request_readiness"]["meaning"], "",
            "Target event: " + _statement(review["request"]["event"]), ""])
        for key, field in review["request"]["fields"].items():
            lines.append(f"- {key}: {field['value'] or 'UNKNOWN'} ({field['confidence']}). {_links(field['source_urls'])}")
        lines.extend(["", "**WHY THIS COULD WORK ON YOUTUBE**", "", _statement(review["why_youtube"]), "", "**FACTUAL TITLE OPTIONS**", ""])
        lines.extend(f"- {_statement(title)}" for title in review["titles"])
        lines.extend(["", "**MISSING INFORMATION / HOLDS**", ""])
        lines.extend(f"- {text}" for text in dict.fromkeys(research["missing_information"] + review["missing_information"]))
        lines.extend(["", "<details><summary>Draft request — human review only</summary>", "", item["draft_request"], "</details>", ""])

    for index, item in enumerate(data["top"], 1):
        entry(item, f"## {index}. {item['case']['defendant_name']} — {item['case']['county'] or 'county unknown'}")
    if data["other_reviewed"]:
        lines.extend(["## Additional scored candidates", "", "Full evidence and drafts for these candidates are retained in the JSON report and database.", ""])
        for item in data["other_reviewed"]:
            lines.append(f"- {item['case']['defendant_name']}: {item['result']['score']}/100 — {item['result']['recommendation']}")
        lines.append("")
    if data["held"]:
        lines.extend(["## Held candidates — not ready for the concluded-case shortlist", ""])
        for item in data["held"]:
            entry(item, f"### {item['case']['defendant_name']}")
    if data["incomplete"]:
        lines.extend(["## Not ranked", ""] + [f"- {r['subject_name']}: {r['reason']}" for r in data["incomplete"]])
    return "\n".join(lines) + "\n"


def write_reports(cases, directory: Path, *, top=10):
    data = build_results(cases, top=top)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in (("TOP-10.json", json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"),
                       ("TOP-10.md", render_markdown(data))):
        target = directory / name
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)
    return data
