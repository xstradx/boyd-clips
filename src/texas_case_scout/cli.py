"""Bounded discovery plans and replayable ingestion of public search/article results."""

from __future__ import annotations

import argparse
import json
import logging
import sqlite3
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from . import SYSTEM_VERSION
from .config import load_config
from .store import CandidateStore, StoreError

log = logging.getLogger("texas_case_scout")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="texas-case-scout", description="Texas Case Scout V1")
    parser.add_argument("--config", type=Path, help="versioned JSON config file")
    parser.add_argument("--db", type=Path, help="override the isolated SQLite database path")
    parser.add_argument("--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    scout = sub.add_parser("scout", help="generate search queries or ingest saved public-source results")
    mode = scout.add_mutually_exclusive_group()
    mode.add_argument("--queries", action="store_true", help="print queries for the connected search provider")
    mode.add_argument("--input", type=Path, help="JSON array of saved article/search results")
    scout.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    scout.add_argument("--limit", type=int, help="maximum case observations, capped at 10")
    scout.add_argument("--days", type=int, help="lookback window override, 1 to 365 days")
    evaluate = sub.add_parser("evaluate", help="import reviewed competition, request fields and editorial grades")
    evaluate.add_argument("--input", required=True, type=Path)
    report = sub.add_parser("report", help="write final JSON and Markdown from current local evidence")
    report.add_argument("--top", type=int, default=10)
    report.add_argument("--out", type=Path, required=True)
    youtube = sub.add_parser("youtube", help="collect metadata only; identity and footage claims require review")
    youtube.add_argument("case_id")
    youtube.add_argument("--live", action="store_true", help="execute three bounded searches, without downloading media")
    youtube.add_argument("--out", type=Path, help="save raw search results for review")
    research = sub.add_parser("research", help="import reviewed, sourced reports for up to ten saved candidates")
    research.add_argument("--input", required=True, type=Path, help="JSON array of research reports")
    footage = sub.add_parser("footage", help="plan public-media queries or import reviewed evidence; no fetching")
    mode = footage.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path, help="JSON array of availability reports for saved cases")
    mode.add_argument("--queries", metavar="CASE_ID", help="print two queries for one researched candidate")
    monitor = sub.add_parser("monitor", help="import TX BODYCAM inbox data and reviewed footage bundles")
    monitor_sub = monitor.add_subparsers(dest="monitor_command", required=True)
    monitor_import = monitor_sub.add_parser("import", help="import one complete read_thread JSON snapshot")
    monitor_import.add_argument("--input", required=True, type=Path)
    monitor_queue = monitor_sub.add_parser("queue", help="show footage-first queue and unreviewed leads")
    monitor_queue.add_argument("--include-unparsed", action="store_true")
    monitor_review = monitor_sub.add_parser("review", help="import 1 to 10 reviewed acquisition manifests")
    monitor_review.add_argument("--input", required=True, type=Path)
    monitor_ack = monitor_sub.add_parser("acknowledge", help="acknowledge one current non-lead message revision")
    monitor_ack.add_argument("--message-id", required=True)
    monitor_ack.add_argument("--reason", required=True)
    monitor_report = monitor_sub.add_parser("report", help="write footage bridge JSON and Markdown")
    monitor_report.add_argument("--out", required=True, type=Path)
    sub.add_parser("show", help="show a locally saved candidate").add_argument("case_id")
    sub.add_parser("refresh", help="report automatic refresh availability for a saved case").add_argument("case_id")
    return parser


def _emit(data: dict, *, error: bool = False, ascii_only: bool = False) -> None:
    print(json.dumps(data, ensure_ascii=ascii_only, indent=2), file=sys.stderr if error else sys.stdout)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    try:
        cfg = load_config(args.config, database_path=args.db)
        if args.command == "monitor":
            from .monitor import MonitorStore, monitor_database_path, write_board
            sidecar = monitor_database_path(cfg.database_path)
            if args.monitor_command in {"queue", "report", "acknowledge"} and not sidecar.exists():
                raise ValueError("monitor command requires an existing sidecar database")
            if args.monitor_command == "import":
                snapshot = json.loads(args.input.read_text(encoding="utf-8"))
                with MonitorStore(sidecar) as monitor_store:
                    result = monitor_store.import_snapshot(snapshot)
                _emit({**result, "sidecar_database_path": str(sidecar)})
                return 0
            if args.monitor_command == "review":
                reviews = json.loads(args.input.read_text(encoding="utf-8"))
                case_ids = {review.get("case_link", {}).get("case_id")
                            for review in reviews if isinstance(review, dict)
                            and isinstance(review.get("case_link"), dict)}
                cases = None
                if case_ids:
                    if not cfg.database_path.exists():
                        raise ValueError("canonical case links require an existing Scout database")
                    with CandidateStore(cfg.database_path) as store:
                        cases = {case_id: store.get(case_id) for case_id in case_ids}
                with MonitorStore(sidecar) as monitor_store:
                    count = monitor_store.save_reviews(reviews, cases=cases)
                _emit({"status": "monitor_reviews_saved", "count": count,
                       "sidecar_database_path": str(sidecar)})
                return 0
            if args.monitor_command == "acknowledge":
                with MonitorStore(sidecar) as monitor_store:
                    result = monitor_store.acknowledge_message(args.message_id, args.reason)
                _emit({"status": "monitor_message_acknowledged", **result})
                return 0
            with MonitorStore(sidecar) as monitor_store:
                queue = monitor_store.list_queue(
                    include_unparsed=args.monitor_command == "report" or args.include_unparsed
                )
            if args.monitor_command == "queue":
                # Raw ChatGPT messages can contain private-use citation glyphs
                # that Windows console encodings cannot print directly.
                _emit(queue, ascii_only=True)
            else:
                data = write_board(queue, args.out)
                _emit({"status": "monitor_report_saved", "bundle_count": len(data["bundles"]),
                       "unreviewed_count": len(data["unreviewed_leads"]),
                       "unparsed_count": len(data["unparsed_messages"]),
                       "directory": str(args.out.resolve())})
            return 0
        if args.command in {"evaluate", "report", "youtube"}:
            enabled = cfg.youtube_enabled if args.command == "youtube" else cfg.scoring_enabled
            if not enabled:
                raise ValueError(f"{args.command} is disabled in this config")
            if not cfg.database_path.exists():
                raise ValueError("this command requires an existing Scout database")
            with CandidateStore(cfg.database_path) as store:
                if args.command == "evaluate":
                    saved = store.save_evaluation_batch(json.loads(args.input.read_text(encoding="utf-8")))
                    _emit({"status": "evaluation_saved", "count": len(saved), "case_ids": [c.case_id for c in saved]})
                elif args.command == "report":
                    from .reporting import write_reports
                    data = write_reports(store.list_candidates(limit=10000), args.out, top=args.top)
                    _emit({"status": "report_saved", "top_count": len(data["top"]), "held_count": len(data["held"]),
                           "incomplete_count": len(data["incomplete"]), "directory": str(args.out.resolve())})
                else:
                    from .youtube import collect, generate_queries
                    case = store.get(args.case_id)
                    if case is None:
                        _emit({"status": "not_found", "case_id": args.case_id}, error=True)
                        return 1
                    queries = generate_queries(case)
                    if args.live and args.out is None:
                        raise ValueError("live metadata collection requires --out for its review log")
                    rows = [dict(subject_name=case.defendant_name, **collect(q)) for q in queries] if args.live else []
                    data = {"case_id": case.case_id, "queries": queries, "search_performed": args.live,
                            "requires_identity_review": True, "results": rows}
                    if args.out:
                        args.out.parent.mkdir(parents=True, exist_ok=True)
                        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    _emit(data)
                    if any(not r["success"] for r in rows):
                        return 2
            return 0
        if args.command == "scout" and (args.queries or args.input):
            from .discovery import generate_queries, ingest_results
            if not cfg.discovery_enabled:
                raise ValueError("discovery is disabled in this config")
            days = args.days if args.days is not None else cfg.lookback_days
            if type(days) is not int or not 1 <= days <= 365:
                raise ValueError("days must be between 1 and 365")
            if args.queries:
                _emit({"queries": [asdict(q) for q in generate_queries(args.as_of, days)],
                       "executor": "connected public-web search; save results for --input"})
                return 0
            limit = args.limit if args.limit is not None else cfg.candidate_limit
            if not 1 <= limit <= cfg.candidate_limit:
                raise ValueError(f"limit must be between 1 and {cfg.candidate_limit}")
            rows = json.loads(args.input.read_text(encoding="utf-8"))
            with CandidateStore(cfg.database_path) as store:
                report = ingest_results(rows, store, as_of=args.as_of, lookback_days=days, limit=limit)
            _emit(report)
            return 0
        if args.command in {"research", "footage"}:
            if not cfg.research_enabled:
                raise ValueError("research is disabled in this config")
            if not cfg.database_path.exists():
                raise ValueError("research requires an existing Scout database")
            if args.command == "footage" and args.queries:
                from .availability import generate_queries
                with CandidateStore(cfg.database_path) as store:
                    case = store.get(args.queries)
                    if case is None:
                        _emit({"status": "not_found", "case_id": args.queries}, error=True)
                        return 1
                    _emit({"case_id": case.case_id, "queries": generate_queries(case), "search_performed": False})
                return 0
            reports = json.loads(args.input.read_text(encoding="utf-8"))
            with CandidateStore(cfg.database_path) as store:
                saved = store.save_research_batch(reports) if args.command == "research" else store.save_availability_batch(reports)
            _emit({"status": "research_saved" if args.command == "research" else "availability_saved",
                   "count": len(saved), "case_ids": [c.case_id for c in saved]})
            return 0
        # Reading an absent case must not create an empty database as a side effect.
        if args.command != "scout" and not cfg.database_path.exists():
            _emit({"status": "not_found", "case_id": args.case_id}, error=True)
            return 1
        with CandidateStore(cfg.database_path) as store:
            if args.command == "scout":
                log.info("opened local Scout store at %s", cfg.database_path)
                _emit({"system_version": SYSTEM_VERSION, "status": "scaffold_only",
                       "database_path": str(cfg.database_path), "candidate_count": store.count(),
                       "discovery_performed": False,
                       "message": "Local store opened; use scout --queries or scout --input for discovery."})
                return 0
            case = store.get(args.case_id)
            if case is None:
                _emit({"status": "not_found", "case_id": args.case_id}, error=True)
                return 1
            if args.command == "show":
                _emit(case.to_dict())
                return 0
            _emit({"status": "not_implemented", "case_id": args.case_id,
                   "refresh_performed": False,
                   "message": "Automatic refresh is unavailable; import reviewed evidence with research --input."})
            return 3
    except (OSError, ValueError, TypeError, sqlite3.Error, StoreError) as exc:
        _emit({"status": "error", "message": str(exc)}, error=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
