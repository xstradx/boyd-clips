"""Make a clean 9:16 version of court footage using the same stacked framing as Shorts.

Two callers: the CLI below, and Pipeline.produce through `make_vertical_source`,
which writes review_dir/vertical_source.mp4 — the WHOLE downloaded case section
(not the short's window), so the case can be recut by hand.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from boydclips import render
from boydclips.config import load_config

# Each half of the 1080x1920 canvas is 1080x960. render_short's duo_fill needs
# the two windows already cropped to that shape — plan_fill_window does it here,
# because what the window centres on is an editorial decision, not a property of
# the source file.
SLOT_ASPECT = 1080 / 960


def make_vertical_source(source: Path, out_path: Path, cfg: dict | None = None) -> Path:
    """Render the whole of `source` as a clean 9:16 file for manual recutting.

    Same measured framing as the Shorts — the Zoom tiles are detected, each is
    narrowed to its 1080x960 slot and the two are stacked 50/50 — with no
    captions, no CTA, no punch-ins and no intro. It renders from 0.0 to the end
    of the file, so the caller decides what "the case" is by what it downloads
    or passes in. No model calls are made.

    `cfg` defaults to the configured `output.short` block; vertical_mode and
    resolution are forced here so a fixed-layout short config cannot change the
    shape of this review artifact.
    """
    source = Path(source)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    vert_cfg = dict(cfg) if cfg is not None else dict(load_config().require("output.short"))
    vert_cfg["vertical_mode"] = "duo_fill"
    vert_cfg["resolution"] = [1080, 1920]

    duration = render.probe_duration(source)
    segments = [render.Segment(0.0, duration)]

    crop = render.detect_content_crop(source)
    tiles = render.detect_tile_crops(source)
    if not tiles:
        # One live tile, or halves that are not stably letterboxed: an honest
        # auto layout beats a forced duo that stacks a person beside furniture.
        vert_cfg["vertical_mode"] = "auto"
        tile_crops = None
    else:
        tile_crops = (
            render.plan_fill_window(tiles[0], SLOT_ASPECT),
            render.plan_fill_window(tiles[1], SLOT_ASPECT),
        )

    render.render_short(
        source,
        0.0,
        segments,
        vert_cfg,
        ass_path=None,    # no captions
        out_path=out_path,
        crop=crop,
        tile_crops=tile_crops,
        cta=None,         # no call to action
    )
    return out_path


def main() -> int:
    p = argparse.ArgumentParser(description="Render a clean 9:16 stacked version of a court clip.")
    p.add_argument("source", help="Path to the source video (usually the downloaded case clip)")
    p.add_argument("-o", "--out", help="Output path. Default: same folder as source, name_916.mp4")
    args = p.parse_args()

    source = Path(args.source).resolve()
    if not source.is_file():
        print(f"File not found: {source}")
        return 1

    out_path = Path(args.out).resolve() if args.out else source.with_name(source.stem + "_916.mp4")
    print(f"Source: {source}")
    print(f"Duration: {render.probe_duration(source):.1f}s")
    print("Detecting Zoom tiles and rendering the clean 9:16 file...")
    make_vertical_source(source, out_path)
    print("DONE")
    print(out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
