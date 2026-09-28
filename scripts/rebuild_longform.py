"""Rebuild a stored case's long-form - a THIN CALLER of the one long-form entry
point, `boydclips.longform.build_longform` (SPEC §4).

The case's sittings come from the store (Store.case_windows, recessed-and-
recalled hearings included), padded exactly as Pipeline.produce pads them; the
section comes from the download cache, and only a section whose sidecar proves
it covers the hearing is used. Everything else - the sting, the "court is
calling" start, the Zoom-logo crop, pauses kept, the -14 LUFS master, the
watermark on picture, 8-20 minutes, the post-render gate - is build_longform's.

Until 2026-09-28 this script cut every pause over 4 s (the retired CONTENT_SPEC
number, not Nathan's rule), rendered with a hardcoded 1.4 s sting.mp4 and
rendered WITHOUT a sting when it was missing. See git history for that code.

    python scripts/rebuild_longform.py JgvW7oCQxuI:6698 [--dest out.mp4]
    python scripts/rebuild_longform.py KEY --source work/<vid>/<file>.mp4 --offset 6674.0
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from boydclips import longform, render                          # noqa: E402
from boydclips.config import load_config                        # noqa: E402
from boydclips.state import Store                               # noqa: E402
from boydclips.transcribe import Transcript                     # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def cached_section(video_id: str, lo: float, hi: float) -> tuple[Path, float] | None:
    """The first cached section whose sidecar proves it covers [lo, hi]."""
    for p in sorted((ROOT / "work" / video_id).glob("*.mp4")):
        ok, _why = render.validate_section(p, lo, hi)
        if ok:
            return p, float(render.read_section_sidecar(p)["t0_source_s"])
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case_key")
    ap.add_argument("--dest", default=None)
    ap.add_argument("--source", default=None, help="a section file (needs --offset if it has no sidecar)")
    ap.add_argument("--offset", type=float, default=None)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    cfg = load_config(ROOT / "config" / "pipeline.yaml")
    lf_cfg = dict(cfg.require("output.longform"))
    store = Store(ROOT / "state" / "pipeline.db")
    case = store.get_case(a.case_key)
    if case is None:
        print(f"{a.case_key}: no such case")
        return 1
    video_id = a.case_key.split(":")[0]
    windows = store.case_windows(video_id, float(case["start_s"])) or [(case["start_s"], case["end_s"])]
    pad_b, pad_a = float(lf_cfg.get("pad_before_s", 4.0)), float(lf_cfg.get("pad_after_s", 3.0))
    lf_windows = [(max(0.0, s - pad_b), e + pad_a) for s, e in windows]
    lo, hi = lf_windows[0][0], lf_windows[-1][1]

    if a.source:
        source = Path(a.source)
        side = render.read_section_sidecar(source) or {}
        offset = a.offset if a.offset is not None else side.get("t0_source_s")
        if offset is None:
            print("  REFUSING: --source has no sidecar; pass --offset")
            return 1
    else:
        found = cached_section(video_id, lo, hi)
        if not found:
            print(f"{a.case_key}: no cached section with a sidecar covers {lo:.1f}-{hi:.1f}; "
                  f"run `boyd run --case {a.case_key}` or pass --source/--offset")
            return 1
        source, offset = found

    tpath = ROOT / "work" / video_id / f"{video_id}.transcript.json"
    words = Transcript.from_json(tpath.read_text(encoding="utf-8")).words
    dest = Path(a.dest) if a.dest else ROOT / "out" / "rebuild" / f"{a.case_key.replace(':', '_')}_longform.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        rec = longform.build_longform(
            source=source, offset=float(offset), windows=lf_windows, words=words, lf_cfg=lf_cfg,
            out_path=dest, case=case, is_moment=case.get("source") == "moments")
    except longform.LongformHold as exc:
        print(f"  HOLD: {exc}")
        return 1
    except longform.LongformGateError as exc:
        print(f"  REFUSED: {exc}")
        return 1
    print(f"  rendered {rec['duration_s']:.1f}s -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
