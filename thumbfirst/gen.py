"""Generated thumbnails for the thumbnail-first experiment (spends image generation; Nathan approved 2026-10-11,
"Okay I approve to fill the gap", after the local real-frame composites lost on face quality).

    python thumbfirst/gen.py JOB.json [JOB.json ...]   # runs the jobs in parallel, then the face check

JOB.json: {"out": "...jpg", "brief": "...", "inputs": [["source_frame", "path"], ["defendant_crop", "path"], ...],
           "faces_from": ["path", ...]}   # real frames the face check compares against
Uses the production image runner (src/boydclips/cover_gen.CodexRunner) and face check (face_gate), unchanged.
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import cover_gen, face_gate  # noqa: E402
from boydclips.face_gate import FACE_BRIEF  # noqa: E402


def run(job_path: Path, results: dict) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    out = Path(job["out"])
    work = out.parent / "work" / out.stem
    try:
        runner = cover_gen.make_runner(cover_gen.configured_settings())
        j = cover_gen.Job(step="A_base", kind="composite", orientation="landscape",
                          brief=job["brief"] + "\n\n" + FACE_BRIEF, text="",
                          inputs=[(lab, Path(p)) for lab, p in job["inputs"]], out_name=out.stem + ".png")
        res = runner.generate(j, work)
        cover_gen.normalize(Path(res["file"]), out, cover_gen.LANDSCAPE)
        from PIL import Image
        im = Image.open(out)
        im.resize((360, 202), Image.LANCZOS).save(out.with_name(out.stem + "_phone.jpg"), quality=92)
        verdict = face_gate.check(out, [Path(p) for p in job.get("faces_from", [])])
        results[str(job_path)] = {"file": str(out), "images": res["images_generated_total"], "face": verdict}
    except Exception as exc:  # noqa: BLE001 - report every job
        results[str(job_path)] = {"error": f"{type(exc).__name__}: {exc}"}


def main() -> None:
    results: dict = {}
    threads = [threading.Thread(target=run, args=(Path(p), results)) for p in sys.argv[1:]]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(json.dumps(results, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
