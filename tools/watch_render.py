"""Run the render watch (src/boydclips/render_watch.py) on a finished review folder.

    python tools/watch_render.py out/review/<folder> [--out DIR]

Reads short.mp4, short_plan.json and the end-card start from manifest.json,
makes one vision brain call, prints the verdict and writes render_watch.json
plus the contact sheets to --out (default: the review folder).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from boydclips import render, render_watch  # noqa: E402
from boydclips.analyze import Analyzer  # noqa: E402
from boydclips.config import load_config  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    folder = args.folder
    out = args.out or folder
    out.mkdir(parents=True, exist_ok=True)
    video = folder / "short.mp4"
    plan = json.loads((folder / "short_plan.json").read_text(encoding="utf-8"))
    end_card_s = None
    manifest = folder / "manifest.json"
    if manifest.exists():
        rec = json.loads(manifest.read_text(encoding="utf-8")).get("short_editor") or {}
        end_card_s = (rec.get("end_card") or {}).get("start_s")
    result = render_watch.watch(Analyzer(load_config()), video, plan, render.probe_duration(video), out,
                                end_card_s=end_card_s)
    print("\n".join(render_watch.review_lines(result)))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
