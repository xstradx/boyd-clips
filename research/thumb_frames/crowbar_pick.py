"""Re-run the production face search (thumbnail.expressive_frames) on the crowbar
banger window, save Boyd's pick + 3 runner-ups and the rejected 2026-09-28 pick.

Window and tiles are the ones in out/review/2026-09-22_2ke8yWbgfnk_5258/thumbs/
inputs/packaging-subjects.json (searched 5618.679-5686.28 s, Boyd tile right).
"""
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import expression  # noqa: E402

if not Path(expression.MODEL).exists():
    expression.MODEL = r"C:\Users\natha\Projects\boyd-clips\models\face_landmarker.task"
from boydclips import thumbnail  # noqa: E402

VIDEO = Path(r"C:\Users\natha\Projects\boyd-clips\work\2ke8yWbgfnk\2ke8yWbgfnk_5258_5234.00-6163.00.mp4")
OFFSET = 5234.0
CROPS = {"boyd": (628, 348, 646, 186), "defendant": (628, 348, 6, 186)}
CASE = {"start_s": 5258.0, "end_s": 6163.0, "banger": {"start_s": 5621.679, "end_s": 5683.28},
        "defendant_look": sys.argv[1] if len(sys.argv) > 1 else "nervous"}
OUT = Path(__file__).resolve().parent
REJECTED_S = 5628.679

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    got = thumbnail.expressive_frames(VIDEO, OFFSET, CASE, CROPS, work, {})
    # every Boyd frame's score, for the runner-ups (same frames, same scorer)
    away = "eyeLookOutRight"
    lo = got["searched"][0] - OFFSET
    rows = []
    for i, p in enumerate(sorted(work.glob("expr_*.png"))):
        with Image.open(p) as raw:
            img = raw.convert("RGB")
        shapes, _ = thumbnail._tile_faces(img, CROPS["boyd"], expression, "boyd")
        if shapes is None:
            continue
        rows.append((expression.boyd_look(shapes, away), lo + i / 2.0 + OFFSET, p, shapes))
    rows.sort(key=lambda r: -r[0])
    # runner-ups at least 1 s from the pick and each other (neighbouring frames are near-duplicates)
    picks = []
    for r in rows:
        if all(abs(r[1] - q[1]) >= 1.0 for q in picks):
            picks.append(r)
        if len(picks) == 4:
            break
    rej = min(rows, key=lambda r: abs(r[1] - REJECTED_S))
    tiles = []
    for label, (sc, t, p, sh) in [("NEW PICK", picks[0])] + [(f"runner-up {k}", r) for k, r in enumerate(picks[1:], 1)] \
            + [("REJECTED 09-28 pick", rej)]:
        w, h, x, y = CROPS["boyd"]
        with Image.open(p) as raw:
            im = raw.convert("RGB").crop((x, y, x + w, y + round(h * .93)))
        im = im.crop((150, 20, 628, 323)).resize((478 * 2 // 2, 303))
        tile = Image.new("RGB", (im.width, im.height + 44), "black")
        tile.paste(im, (0, 44))
        d = ImageDraw.Draw(tile)
        press = (sh.get("mouthPressLeft", 0) + sh.get("mouthPressRight", 0)) / 2
        brow = (sh.get("browDownLeft", 0) + sh.get("browDownRight", 0)) / 2
        d.text((4, 2), f"{label}  t{t:.1f}s  boyd_look {sc:.3f}", fill="white")
        d.text((4, 22), f"lipGap {sh.get('_lipGap', 0):.3f} browDown {brow:.3f} press {press:.3f} "
                        f"turned {sh.get('_turned', 0):.2f}", fill="yellow")
        tiles.append(tile)
    sheet = Image.new("RGB", (tiles[0].width * 3, tiles[0].height * 2), "black")
    for k, t in enumerate(tiles):
        sheet.paste(t, ((k % 3) * t.width, (k // 3) * t.height))
    sheet.save(OUT / "crowbar_boyd_pick_2026-09-29.png")
    Image.open(got["boyd"]["path"]).save(OUT / "crowbar_new_pick_frame.png")
    Image.open(got["defendant"]["path"]).save(OUT / "crowbar_defendant_pick_frame.png")
    summary = {"boyd": {k: v for k, v in got["boyd"].items() if k not in ("key", "path")},
               "defendant": {k: v for k, v in got["defendant"].items() if k not in ("key", "path")},
               "defendant_profile": got["defendant_profile"], "searched": got["searched"],
               "frames_scored": got["frames_scored"],
               "runner_ups": [{"source_s": round(t, 2), "score": round(sc, 4)} for sc, t, _, _ in picks[1:]],
               "rejected_pick": {"source_s": round(rej[1], 2), "score": round(rej[0], 4)}}
    print(json.dumps(summary, indent=1))
    (OUT / "crowbar_pick_2026-09-29.json").write_text(json.dumps(summary, indent=1))
