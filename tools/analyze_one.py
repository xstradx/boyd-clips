"""Analyse ONE docket by video id (segment + safety + banger finder) and print
its hearings ranked by banger - the step before `boyd run --case KEY`.

    python tools/analyze_one.py VIDEO_ID

Nothing is downloaded beyond captions and nothing is rendered or posted.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import discover  # noqa: E402
from boydclips.pipeline import Pipeline, setup_logging  # noqa: E402


def main() -> int:
    vid = sys.argv[1]
    pipe = Pipeline()
    setup_logging(pipe.cfg, False)
    meta = json.loads(subprocess.run(
        [discover.ytdlp_binary(), "--skip-download", "--no-warnings", "--js-runtimes", "node", "--extractor-args", "youtube:player_client=mweb", "-J", f"https://www.youtube.com/watch?v={vid}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300).stdout)
    docket = discover.Docket(video_id=vid, title=meta["title"], duration_s=float(meta.get("duration") or 0),
                             docket_date=discover.parse_docket_date(meta["title"]),
                             session=discover.parse_session(meta["title"]))
    pipe.store.add_docket(docket.video_id, docket.title, docket.docket_date, docket.duration_s)
    cases = pipe.analyze_docket(docket)
    for c in cases:
        b = c.get("banger") or {}
        key = pipe.store.case_key(vid, c["start_s"])
        print(f"{'PICK' if c.get('eligible') else '    '} {key:<22} {b.get('score', '-')!s:>2} "
              f"{b.get('flavour', ''):<22} {c.get('defendant_name', '?')[:28]:<28} "
              f"{(b.get('why') or c.get('ineligible_reason') or '')[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
