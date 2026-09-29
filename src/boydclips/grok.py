"""Grok as an outside opinion (added 2026-09-29, Nathan: "i like 1 and 2").

Two uses, both advisory:

1. ``click_check`` - a second stranger-click critic. Claude writes the titles
   and also judged them, so it shared its own blind spots. Grok scores the
   same options cold; ``locked_packaging`` keeps the lower of the two scores.
2. ``case_buzz`` - is anyone already talking about a banked hearing (news, X)?
   Grok has live X search; Claude does not.

Grok runs through the installed Grok Build CLI with Nathan's Grok login, so
no API credits are spent. It is called headless and read-only: no shell, no
file edits, no media generation. ``isolated=True`` also switches off Grok's
Claude-compatibility scan, which otherwise loads ~/.claude/Claude.md and every
Claude skill into Grok's prompt (measured with ``grok inspect``, 2026-09-29).

Any failure raises GrokError; callers fall back to Claude alone.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

GROK = Path.home() / ".grok" / "bin" / "grok.exe"
BLOCKED_TOOLS = ",".join((
    "run_terminal_command", "search_replace", "write", "kill_command_or_subagent",
    # the three scheduler tools must be blocked together or the session fails to start
    "scheduler_create", "scheduler_delete", "scheduler_list", "workflow",
    "image_gen", "image_edit", "image_to_video", "reference_to_video",
))
_ISOLATE = {f"GROK_CLAUDE_{cell}_ENABLED": "false" for cell in ("SKILLS", "AGENTS", "RULES", "MCPS", "HOOKS")}


class GrokError(RuntimeError):
    pass


def available() -> bool:
    return GROK.exists()


def ask(prompt: str, schema: dict | None = None, *, isolated: bool = True,
        web: bool = True, timeout_s: int = 600) -> Any:
    """One headless Grok turn. With a schema the parsed JSON object is returned."""
    if not available():
        raise GrokError(f"Grok CLI not found at {GROK}")
    blocked = BLOCKED_TOOLS if web else BLOCKED_TOOLS + ",web_search,web_fetch,open_page," \
        "open_page_with_find,x_user_search,x_semantic_search,x_keyword_search,x_thread_fetch"
    cmd = [str(GROK), "-p", prompt, "--disallowed-tools", blocked, "--no-subagents"]
    if schema is not None:
        cmd += ["--json-schema", json.dumps(schema)]
    env = {**os.environ, **(_ISOLATE if isolated else {})}
    with tempfile.TemporaryDirectory(prefix="boyd-grok-") as cwd:
        try:
            done = subprocess.run(cmd + ["--cwd", cwd], cwd=cwd, env=env, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=timeout_s,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise GrokError(f"Grok timed out after {timeout_s} s") from exc
    out = (done.stdout or "").strip().lstrip("﻿")
    if done.returncode != 0 or not out:
        detail = (done.stderr or out or "").strip()[-600:]
        if "not authenticated" in detail.lower():
            raise GrokError("Grok login expired - open Grok Bot or run `grok` once and sign in")
        raise GrokError(f"Grok exited {done.returncode}: {detail}")
    if schema is None:
        return out
    try:
        return json.loads(json.loads(out)["text"])
    except (ValueError, KeyError, TypeError) as exc:
        raise GrokError(f"Grok returned unparseable JSON: {out[:400]}") from exc


def click_check(prompt: str, schema: dict, options: dict[str, Any], timeout_s: int = 300) -> dict:
    """The same stranger-click question Claude answers, asked of Grok cold.
    Web access is off: the judgement is about the words alone."""
    return ask(prompt + "\n\nOPTIONS:\n" + json.dumps(options, ensure_ascii=False, indent=1),
               schema, web=False, timeout_s=timeout_s)


BUZZ_VERSION = "grok-buzz-2026-09-29-v1"
BUZZ_PROMPT = """Today is {today}. A YouTube channel clips Judge Stephanie Boyd's 187th
District Court (Bexar County, San Antonio, Texas) livestream. Below are court
hearings it may clip. For each, find out whether anyone is ALREADY talking about
THIS court case: news articles (KSAT, KENS 5, WOAI/News 4, San Antonio
Express-News, MySA, national outlets) and posts on X. Use web search and your X
search tools.

Strict limits - these are real people:
- Report only published coverage of this criminal case: headline, outlet, date, URL.
- Do not collect or report home addresses, relatives, employers, social media
  profiles, photos or anything else about the person beyond the case itself.
- A same-name hit only counts if the case details match (Bexar County, the
  charge or story in the summary, a plausible date). If unsure, it is not a match
  - say so in the note.
- Never invent URLs or stories. Only list a headline or post whose page you
  actually opened in this session; a search snippet alone is not enough. Every
  link is checked by a script afterwards and dead ones are thrown out. If you
  found nothing, say none - none is a normal, useful answer.

Also report, separately, whether Judge Boyd or the 187th District Court has been
discussed on X or in the news in the last 14 days, with URLs.

HEARINGS:
{hearings}
"""
BUZZ_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "cases": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {
                "case_key": {"type": "string"},
                "coverage": {"type": "string", "enum": ["none", "local", "national"]},
                "x_buzz": {"type": "string", "enum": ["none", "low", "high"]},
                "headlines": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {"outlet": {"type": "string"}, "date": {"type": "string"},
                                   "headline": {"type": "string"}, "url": {"type": "string"}},
                    "required": ["outlet", "date", "headline", "url"]}},
                "note": {"type": "string"},
            },
            "required": ["case_key", "coverage", "x_buzz", "headlines", "note"]}},
        "judge_mentions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": {"summary": {"type": "string"}, "url": {"type": "string"}},
            "required": ["summary", "url"]}},
    },
    "required": ["cases", "judge_mentions"],
}


_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/128.0 Safari/537.36"}


def verify_url(url: str, timeout_s: int = 15) -> str:
    """'ok', 'dead' or 'unknown'. Grok invents links: the first live buzz run
    (2026-09-29) reported a story about a named attorney whose KSAT and X
    links were both 404 - no such story could be found. X posts are checked
    through X's public oEmbed endpoint (a made-up status id is a 404 there).
    'unknown' = the site refused a script (403, timeout) - open it by hand."""
    import urllib.error
    import urllib.parse
    import urllib.request
    host = urllib.parse.urlparse(url).netloc.lower()
    if not host:
        return "dead"
    if host.removeprefix("www.") in ("x.com", "twitter.com"):
        url = "https://publish.twitter.com/oembed?url=" + urllib.parse.quote(url, safe="")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=timeout_s) as resp:
            return "ok" if resp.status < 400 else "dead"
    except urllib.error.HTTPError as exc:
        return "dead" if exc.code in (404, 410) else "unknown"
    except Exception:
        return "unknown"


def mark_links(result: dict) -> dict:
    """Stamp every URL with verify_url's verdict; an item whose links are all
    dead is marked dead so the report can drop it."""
    for case in result.get("cases", []):
        for h in case.get("headlines", []):
            h["link"] = verify_url(h.get("url", ""))
        links = [h["link"] for h in case.get("headlines", [])]
        case["verified"] = "ok" in links
        case["dead_links"] = links.count("dead")
    for m in result.get("judge_mentions", []):
        m["link"] = verify_url(m.get("url", ""))
    return result


def case_buzz(hearings: list[dict[str, Any]], today: str, timeout_s: int = 900) -> dict:
    """hearings: case_key, defendant, cause_number, proceeding_type, docket_date, summary."""
    prompt = BUZZ_PROMPT.format(today=today, hearings=json.dumps(hearings, ensure_ascii=False, indent=1))
    return mark_links(ask(prompt, BUZZ_SCHEMA, timeout_s=timeout_s))
