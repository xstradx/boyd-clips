"""Turn a fast Studio pull (tools/audience/fast_pull.md) into state/studio/<id>.json.

Input: the compact text the in-page loop prints (one video per line,
`id|S/L|len_s|published_unix|views|avd_ms|avg_pct_viewed|stayed|impressions|ctr|r0,...,r99|title`).
Studio's retention card returns 100 points spread evenly over the video, so
point i sits at second i * duration / 99.

Existing fields in a video's file (for example test_compare) are kept; the
numbers this pull measures are overwritten.

    python tools/audience/fast_pull_import.py research/audience/2026-10-08_fastpull/pull.txt
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "state" / "studio"


def num(s: str):
    s = s.strip()
    if not s:
        return None
    v = float(s)
    return int(v) if v.is_integer() else v


def main(path: str) -> None:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    meta = json.loads(lines[0][1:]) if lines and lines[0].startswith("#") else {}
    captured = meta.get("at") or datetime.now(timezone.utc).isoformat()
    STUDIO.mkdir(parents=True, exist_ok=True)
    n = 0
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("|")
        vid, kind, length, pub, views, avd_ms, avp, stayed, impr, ctr, ret = parts[:11]
        title = "|".join(parts[11:])
        length = int(length)
        curve = [float(x) for x in ret.split(",") if x != ""]
        step = length / (len(curve) - 1) if len(curve) > 1 else 0
        f = STUDIO / f"{vid}.json"
        rec = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        rec.update({
            "video_id": vid,
            "title": title,
            "kind": "short" if kind == "S" else "long",
            "published_at": datetime.fromtimestamp(int(pub), timezone.utc).isoformat(),
            "captured_at": captured,
            "captured_by": "tools/audience/fast_pull.md (Studio get_cards replay in Nathan's Chrome)",
            "range": "lifetime",
            "duration_s": length,
            "views": num(views),
            "average_view_duration_s": round(int(avd_ms) / 1000, 1),
            "average_view_percentage": num(avp),
            "retention": [{"t_s": round(i * step, 1), "pct": p} for i, p in enumerate(curve)],
        })
        for key, val in (("stayed_to_watch_pct", num(stayed) if kind == "S" else None), ("impressions", num(impr)),
                         ("impressions_ctr_pct", num(ctr))):
            if val is not None:
                rec[key] = val
            elif key == "stayed_to_watch_pct" and kind == "L":
                rec.pop(key, None)
        f.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        n += 1
    print(f"wrote {n} files to {STUDIO}")


if __name__ == "__main__":
    main(sys.argv[1])
