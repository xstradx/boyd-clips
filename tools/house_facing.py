"""Which way Boyd (and the defendant) face in a hearing's Zoom tiles, and so which side each sits on in the two-shot.

Nathan 2026-10-12: "when judge boyds camera is facing the other way then put her on the other side it just depends
what court room she was in". Her chambers camera differs between hearings: in some she looks off to screen-left, in
others to screen-right. In the two-shot she sits on the side from which she looks toward the defendant (facing
screen-right -> she is on the LEFT, he is on the right). Boyd's facing wins; when hers is frontal or unclear, his
decides the same way; when both are unclear the house default stays (defendant LEFT, Boyd RIGHT).

Measured, never guessed: frames sampled across the edit, each tile cropped exactly as the renderer crops it (1920x1080),
YuNet's five landmarks on the face nearest the house_prep track box, and the yaw proxy
    (nose x - eye midpoint x) / eye distance          > 0: the head turns toward screen-right.
A direction needs |median| >= YAW_MIN and SIGN_AGREE of the samples on that side.

  python tools/house_facing.py <house_dir or EDIT_PLAN.json> [--write-prep] [--write-plan] [--stills DIR]

--write-prep stores {"facing": ..., "plan_fields": {"sides": ...}} in the house folder's PREP.json; --write-plan sets
"sides" and "sides_why" in the plan (the renderer reads "sides"; tools/house_longform.py).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

W, H = 1920, 1080
N_SAMPLES = 24
YAW_MIN = 0.10           # median yaw proxy below this is "front" (no clear direction)
SIGN_AGREE = 0.65        # share of the samples that must turn the same way
DEFAULT_SIDES = {"left": "defendant", "right": "boyd"}


def _plan_and_house(arg: Path) -> tuple[dict, Path, Path]:
    p = arg if arg.suffix == ".json" else arg / "EDIT_PLAN.json"
    return json.load(open(p, encoding="utf-8")), p.parent, p


def _frame(src: Path, t: float, tile) -> np.ndarray | None:
    x, y, w, h = tile
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", "-vf",
                          f"crop={w}:{h}:{x}:{y},scale={W}:{H}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy() if len(raw) == W * H * 3 else None


def _yaw(face) -> float:
    rex, rey, lex, ley, nx, ny = (float(v) for v in face[4:10])
    d = abs(lex - rex)
    return (nx - (rex + lex) / 2) / d if d > 4 else float("nan")


def measure(plan: dict, folder: Path, stills: Path | None = None, tag: str = "") -> dict:
    from identity import faces_in
    import cv2
    src = Path(plan["source"])
    src = src if src.is_absolute() else ROOT / src
    off = float(plan.get("offset", 0.0))
    s0 = float(plan["span"][0])
    e0, e1 = (float(v) for v in plan.get("edit") or plan["span"])
    try:
        track = np.load(folder / "track.npz")
    except OSError:
        track = None
    out = {}
    for who in ("boyd", "defendant"):
        ys, shots = [], []
        for t in np.linspace(e0 + 2.0, e1 - 2.0, N_SAMPLES):
            fr = _frame(src, t - off, plan["tiles"][who])
            if fr is None:
                continue
            faces = faces_in(fr, 0.6)
            if not faces:
                continue
            if track is not None and who in track.files:
                k = min(max(int(round((t - s0) * 30)), 0), len(track[who]) - 1)
                bx, by, bw, bh = (float(v) for v in track[who][k])
                if np.isfinite(bx) and bw > 10:
                    cx, cy = bx + bw / 2, by + bh / 2
                    faces = sorted(faces, key=lambda f: (f[0] + f[2] / 2 - cx) ** 2 + (f[1] + f[3] / 2 - cy) ** 2)
                    f = faces[0]
                    if abs(f[0] + f[2] / 2 - cx) > 0.8 * max(bw, f[2]):
                        continue                     # the tracked person is not detected here: skip, never another face
                else:
                    f = max(faces, key=lambda f: f[2] * f[3])
            else:
                f = max(faces, key=lambda f: f[2] * f[3])
            y = _yaw(f)
            if np.isfinite(y):
                ys.append(y)
                if stills is not None and len(shots) < 6:
                    shots.append((t, fr, f, y))
        med = float(np.median(ys)) if ys else 0.0
        agree = float(np.mean([np.sign(v) == np.sign(med) for v in ys])) if ys else 0.0
        facing = ("right" if med > 0 else "left") if (abs(med) >= YAW_MIN and agree >= SIGN_AGREE) else "front"
        out[who] = {"facing": facing, "yaw_median": round(med, 3), "agree": round(agree, 2), "samples": len(ys)}
        if stills is not None and shots:
            tiles = []
            for t, fr, f, y in shots:
                img = fr.copy()
                x, yy, w, h = (int(v) for v in f[:4])
                cv2.rectangle(img, (x, yy), (x + w, yy + h), (0, 0, 255), 6)
                nx, ny = int(f[8]), int(f[9])
                cv2.circle(img, (nx, ny), 12, (0, 255, 255), -1)
                ex = int((f[4] + f[6]) / 2)
                cv2.arrowedLine(img, (ex, ny), (int(ex + np.sign(y) * max(160, abs(y) * 900)), ny), (0, 255, 0), 10,
                                tipLength=0.3)
                cv2.putText(img, f"{t:.0f}s yaw {y:+.2f}", (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 2.6, (255, 255, 255), 6)
                tiles.append(cv2.resize(img, (640, 360)))
            while len(tiles) % 3:
                tiles.append(np.zeros_like(tiles[0]))
            rows = [np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
            sheet = np.vstack(rows)
            band = np.zeros((70, sheet.shape[1], 3), np.uint8)
            cv2.putText(band, f"{tag} {who}: faces {facing.upper()} (median yaw {med:+.2f}, {agree:.0%} agree, "
                        f"n={len(ys)})", (16, 48), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 3)
            stills.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(stills / f"facing_{tag}_{who}.jpg"), np.vstack([band, sheet]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    out["sides"], out["why"] = sides_for(out)
    return out


def sides_for(f: dict) -> tuple[dict, str]:
    """Boyd sits where she looks toward him; her facing wins, his decides when hers is unclear."""
    b, d = f.get("boyd", {}).get("facing"), f.get("defendant", {}).get("facing")
    if b == "right":
        return {"left": "boyd", "right": "defendant"}, "Boyd faces screen-right: she sits LEFT, looking toward him"
    if b == "left":
        return dict(DEFAULT_SIDES), "Boyd faces screen-left: she sits RIGHT, looking toward him"
    if d == "right":
        return dict(DEFAULT_SIDES), "Boyd frontal; the defendant faces screen-right: he sits LEFT"
    if d == "left":
        return {"left": "boyd", "right": "defendant"}, "Boyd frontal; the defendant faces screen-left: he sits RIGHT"
    return dict(DEFAULT_SIDES), "no clear facing: house default (defendant LEFT, Boyd RIGHT)"


def write_prep(folder: Path, f: dict) -> None:
    """The measurement and the sides it implies go into PREP.json ("plan_fields" is what the planner copies)."""
    p = folder / "PREP.json"
    prep = json.loads(p.read_text(encoding="utf-8"))
    prep["facing"] = f
    prep.setdefault("plan_fields", {})["sides"] = f["sides"]
    p.write_text(json.dumps(prep, indent=1), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path, help="house folder or its EDIT_PLAN.json")
    ap.add_argument("--write-prep", action="store_true")
    ap.add_argument("--write-plan", action="store_true")
    ap.add_argument("--stills", type=Path, default=None)
    a = ap.parse_args(argv)
    plan, folder, plan_path = _plan_and_house(a.target)
    tag = folder.name.replace("_house", "")
    f = measure(plan, folder, a.stills, tag)
    print(json.dumps({"house": str(folder), **f}))
    if a.write_prep and (folder / "PREP.json").is_file():
        write_prep(folder, f)
    if a.write_plan:
        plan["sides"], plan["sides_why"] = f["sides"], f["why"]
        plan_path.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
