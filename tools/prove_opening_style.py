"""Compare full-resolution reusable frames with the accepted source renderer.

No model calls or paid generation. The original scripts' functions are loaded
for comparison only; their expensive top-level renders are never executed.
"""
import argparse
import ast
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips.narrated_open import context, save


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--original-dir", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    for orientation, name in [("vertical", "build_open_v2.py"), ("landscape", "build_open_land.py")]:
        module, _ = context(a.manifest, orientation)
        source = (Path(a.original_dir) / name).read_text(encoding="utf-8")
        tree = ast.parse(source)
        original = {k: v for k, v in module.__dict__.items() if not k.startswith("__")}
        original.update(T_ASSAULT=module.T_IMPACT, T_TRUMP=module.T_GRAPHIC,
                        T_64=module.T_AGE, hat=module.graphic, _cache={})
        code = ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef)
                               and n.name != "dur"], type_ignores=[])
        exec(compile(code, name, "exec"), original)
        for n in (0, 12, 60, 85, 150, 255, 315):
            old, new = original["frame"](n), module.frame(n)
            equal = old.tobytes() == new.tobytes()
            checks.append({"orientation": orientation, "frame": n, "match": equal,
                           "sha256": hashlib.sha256(new.tobytes()).hexdigest()})
            if not equal:
                save(out / "frame-parity.json", checks)
                raise AssertionError(f"{orientation} frame {n} differs")
        module.frame(150).save(out / (orientation + "-proof.png"))
    save(out / "frame-parity.json", checks)
    print(f"{len(checks)}/{len(checks)} frames match original at full resolution")


if __name__ == "__main__":
    main()
