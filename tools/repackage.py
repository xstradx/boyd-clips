"""Re-package a video that is already posted, by the current method (tools/package_case.py).

    python tools/repackage.py CASE_KEY START END --name "Defendant Name" [--posted VIDEO_ID]

Nathan 2026-10-01: "go through all the other videos thumbnails and titles and redo them all in our new style".
Older posts have no review folder the case-file route can read, and their source sections were cleaned up. This
downloads the hearing's section again (render.download_section), writes out/review/repack_<vid>_<start>/
package_input.json (with the defendant's name, so package_case's no-names guard has it), and stops. Then:

    boyd package out/review/repack_<vid>_<start>                    # case file + concepts (free)
    boyd package out/review/repack_<vid>_<start> --approve --only A # stranger test, then images
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips.render import download_section  # noqa: E402


def prepare(case_key: str, start: float, end: float, name: str, posted: str = "") -> Path:
    vid = case_key.split(":")[0]
    transcript = ROOT / "work" / vid / f"{vid}.transcript.json"
    if not transcript.is_file():
        raise SystemExit(f"no transcript {transcript}")
    review = ROOT / "out" / "review" / f"repack_{vid}_{int(float(start))}"
    review.mkdir(parents=True, exist_ok=True)
    section, t0 = download_section(vid, start, end, ROOT / "work" / vid / f"{vid}_{int(float(start))}.mp4")
    (review / "package_input.json").write_text(json.dumps({
        "case_key": case_key, "video": vid, "section": str(section), "offset": float(t0),
        "short_plan": str(review / "short_plan.txt"), "transcript": str(transcript),
        "case": {"case_key": case_key, "defendant_name": name}, "posted_video": posted,
        "window": [float(start), float(end)]}, indent=1), encoding="utf-8")
    print(f"{review}  section {section} (t0 {t0:.2f})")
    return review


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("case_key")
    ap.add_argument("start", type=float)
    ap.add_argument("end", type=float)
    ap.add_argument("--name", required=True, help="the defendant's name (kept out of every title and thumbnail)")
    ap.add_argument("--posted", default="", help="the posted YouTube video id being re-packaged")
    a = ap.parse_args()
    prepare(a.case_key, a.start, a.end, a.name, a.posted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
