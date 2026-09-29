"""Scan a hearing window and dump Boyd + defendant tile blendshapes per frame.

usage: python scan_faces.py VIDEO OFFSET LO HI FPS OUT.json [FRAMES_DIR]
LO/HI are SOURCE seconds; OFFSET is where the video starts in source seconds.
Tiles are the 1280x720 two-up the 187th uses (Boyd right, defendant left),
cropped exactly as thumbnail._tile_faces crops them.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
import expression  # noqa: E402

if not Path(expression.MODEL).exists():   # worktrees do not carry the model
    expression.MODEL = r"C:\Users\natha\Projects\boyd-clips\models\face_landmarker.task"
from boydclips import thumbnail  # noqa: E402
from PIL import Image  # noqa: E402

CROPS = {"boyd": (628, 348, 646, 186), "defendant": (628, 348, 6, 186)}


def main():
    video, offset, lo, hi, fps, out = (sys.argv[1], float(sys.argv[2]), float(sys.argv[3]),
                                      float(sys.argv[4]), float(sys.argv[5]), sys.argv[6])
    frames = Path(sys.argv[7]) if len(sys.argv) > 7 else Path(out).with_suffix("")
    frames.mkdir(parents=True, exist_ok=True)
    if not list(frames.glob("f_*.png")):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{lo - offset:.3f}", "-i", video,
                        "-t", f"{hi - lo:.3f}", "-vf", f"fps={fps}", str(frames / "f_%05d.png")], check=True)
    rows = []
    for i, p in enumerate(sorted(frames.glob("f_*.png"))):
        img = Image.open(p).convert("RGB")
        row = {"t": round(lo + i / fps, 3), "path": str(p)}
        for role in ("boyd", "defendant"):
            shapes, _ = thumbnail._tile_faces(img, CROPS[role], expression, role)
            row[role] = None if shapes is None else {k: round(float(v), 4) for k, v in shapes.items()}
        rows.append(row)
    Path(out).write_text(json.dumps(rows))
    print(len(rows), "frames ->", out)


if __name__ == "__main__":
    main()
