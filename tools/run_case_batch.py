"""Run an explicitly selected local case batch with receipts and bounded waits."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips.batch import run_batch


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", help="Source VIDEO_ID:SECOND for each requested hearing")
    parser.add_argument("--log", type=Path, required=True, help="Stable batch log; reuse it to resume verified receipts")
    parser.add_argument("--after", type=Path, help="Log of a parent run made by this tool (uses its status file)")
    parser.add_argument("--pick-quote", help="Anchor one selected hearing on these spoken words")
    parser.add_argument("--approve-voice", action="store_true", help="Render; requires existing narration-spend approval for these videos")
    args = parser.parse_args(argv)
    if args.pick_quote and len(args.cases) != 1:
        parser.error("--pick-quote applies to exactly one case")
    extra = ["--pick-quote", args.pick_quote] if args.pick_quote else []
    return run_batch([(case, extra) for case in args.cases], args.log,
                     after=args.after, approve_voice=args.approve_voice)


if __name__ == "__main__":
    raise SystemExit(main())
