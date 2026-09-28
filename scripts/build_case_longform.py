"""Build one case's long-form from explicit in/out points - a THIN CALLER of
the one long-form entry point, `boydclips.longform.build_longform`.

`rebuild_longform.py` looks its boundaries up in the store, and the store is
built by `find_called_hearings.py`, which splits on the phrase "the court is
calling". The court does not always say it. On 2XkPnvstmRQ that miss merges two
defendants into one 19.5-minute span, which breaks the one-defendant-per-video
rule silently. So this takes the two boundaries as arguments instead of
trusting the segmenter, and hands them to build_longform, which does
everything else exactly as the daily pipeline does (SPEC §4): the sting fading
in, the "court is calling" start, the Zoom-logo crop, pauses kept (only a black
screen or an explicit call-back is cut), the -14 LUFS master, the watermark on
picture, 8-20 minutes, and the post-render gate.

Until 2026-09-28 this script carried its own copies of all of that: a 4 s
silence cutter, a hardcoded 1.4 s sting.mp4, a light/dark watermark picker, no
loudness master, and a --two-up crop. Those copies are gone; see git history.

    python scripts/build_case_longform.py \
        --source work/2XkPnvstmRQ/<section>.mp4 --in 5915.92 --out-s 6739.30 \
        --dest "out/review/<case>/longform.mp4" [--offset 5895.0] [--coldopen A:B]

Boundaries are SOURCE time (the full stream's clock), the same units the
transcript uses. `--offset` is where the section file starts in that clock; it
is read from the section's sidecar when there is one, and required otherwise
(getting it wrong shifts every cut, so it is never guessed).
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from boydclips import longform, render                          # noqa: E402
from boydclips.config import load_config                        # noqa: E402
from boydclips.transcribe import Transcript                     # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--offset", type=float, default=None,
                    help="source-time position of the section's first frame "
                         "(default: the section sidecar's t0)")
    ap.add_argument("--in", dest="t_in", type=float, required=True)
    ap.add_argument("--out-s", dest="t_out", type=float, required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--transcript", default=None,
                    help="transcript json (default: work/<video_id>/<video_id>.transcript.json)")
    ap.add_argument("--video-id", default=None, help="default: the sidecar's, else the file's prefix")
    ap.add_argument("--crop", default=None, help="explicit crop=W:H:X:Y overriding the logo-excluding plan")
    ap.add_argument("--coldopen", default=None, metavar="A:B",
                    help="R49 cold open, SOURCE-absolute seconds (3-9 s, later than 30 s into the body)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    source = Path(a.source)
    if not source.is_file():
        print(f"source not found: {source}")
        return 1
    side = render.read_section_sidecar(source) or {}
    offset = a.offset if a.offset is not None else side.get("t0_source_s")
    if offset is None:
        print("  REFUSING: no --offset and the section has no sidecar to read t0 from")
        return 1
    video_id = a.video_id or side.get("video_id") or source.name.split("_")[0]
    tpath = Path(a.transcript) if a.transcript else ROOT / "work" / video_id / f"{video_id}.transcript.json"
    if not tpath.is_file():
        print(f"  REFUSING: transcript not found: {tpath}")
        return 1
    words = Transcript.from_json(tpath.read_text(encoding="utf-8")).words

    cfg = load_config(ROOT / "config" / "pipeline.yaml")
    lf_cfg = dict(cfg.require("output.longform"))
    coldopen = None
    if a.coldopen:
        c0, c1 = (float(v) for v in a.coldopen.split(":"))
        coldopen = {"start_s": c0, "end_s": c1}
        lf_cfg["coldopen_enabled"] = True

    out = Path(a.dest)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        rec = longform.build_longform(
            source=source, offset=float(offset), windows=[(a.t_in, a.t_out)], words=words,
            lf_cfg=lf_cfg, out_path=out, case={}, producer_cold_open=coldopen,
            crop_override=a.crop, download=side or None)
    except longform.LongformHold as exc:
        print(f"  HOLD: {exc}")
        return 1
    except longform.LongformGateError as exc:
        print(f"  REFUSED: {exc}")
        return 1
    print(f"  rendered {rec['duration_s']:.1f}s ({rec['duration_s'] / 60:.1f} min) -> {out}")
    if coldopen is not None:
        # R49 CHECK, measured on the FILE: tools/check_coldopen.py
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_coldopen.py"), str(out)],
                           capture_output=True, text=True)
        print(r.stdout.rstrip())
        if r.returncode != 0:
            print("  REFUSING: cold open check failed on the rendered file")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
