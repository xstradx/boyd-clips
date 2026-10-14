"""Render a sourced opening, or prepare the optional opening in a house plan."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips import narrated_open as opening


def main():
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest")
    group.add_argument("--house-plan")
    p.add_argument("--orientation", choices=["vertical", "landscape"], default="vertical")
    p.add_argument("--out")
    p.add_argument("--approve-voice", action="store_true")
    a = p.parse_args()
    if a.house_plan:
        path = Path(a.house_plan).resolve()
        plan = opening.load(path)
        choice = plan.get("opening") or {"mode": "dialogue"}
        if choice.get("mode") == "dialogue":
            print("opening: direct courtroom dialogue; no narrated asset needed")
            return 0
        if a.approve_voice:
            # the long-form narration is held to the one narration brief before any voice spend (2026-10-12); the
            # Short opener shares narrated_open but not this brief, so the gate lives here, on the house-plan path
            from boydclips.narration_brief import lint
            intro = plan.get("intro") or {}
            bad, _ = lint(choice.get("script", ""), card=intro.get("card") or [], sheet=intro.get("record_sheet"))
            if bad:
                print("opening: NOT voiced - the script fails the narration brief:\n  " + "\n  ".join(bad))
                return 4
        faces = {}
        for slot in ("defendant", "boyd"):
            x, y, w, h = plan["tiles"][slot]
            cx, cy, fh = plan["face_priors"][slot]
            cx, cy, fh = x + cx*w/1920., y + cy*h/1080., fh*h/1080.
            faces[slot] = [cx - fh*.4, cy - fh/2., fh*.8, fh]
        bug_png = path.parent / "ttt_bug.png"
        if not bug_png.is_file():
            # house_longform.py writes ttt_bug.png only when the body renders, which is AFTER this step; a fresh work
            # folder had none (knife dxpgWApXbzs 2026-10-12, "No such file ... ttt_bug.png"). Same recipe as
            # house_longform.py: the TTT logo at 150 px, a soft 60 % shadow, 55 % opacity.
            from PIL import Image, ImageFilter
            from boydclips.house import brand_assets
            lg = Image.open(brand_assets()["logo"]).convert("RGBA")
            lg = lg.resize((150, int(lg.height * 150 / lg.width)), Image.LANCZOS)
            pad = 16
            bug = Image.new("RGBA", (lg.width + 2 * pad, lg.height + 2 * pad), (0, 0, 0, 0))
            sh = Image.new("RGBA", lg.size, (0, 0, 0, 0))
            sh.putalpha(lg.split()[-1].point(lambda v: int(v * 0.6)))
            bug.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), (pad + 2, pad + 3))
            bug.alpha_composite(lg, (pad, pad))
            bug.putalpha(bug.split()[-1].point(lambda v: int(v * 0.55)))
            bug.save(bug_png)
        manifest = opening.prepare(choice, path.parent / "narrated_open",
            ROOT / plan["source"], plan["offset"], plan["intro"]["bg_span"][0],
            plan["tiles"], faces, path.parent / "ttt_bug.png", a.approve_voice)
        out, orientation = path.parent / "narrated_open" / "opening_landscape.mp4", "landscape"
    else:
        if not a.out:
            p.error("--manifest requires --out")
        manifest, out, orientation = a.manifest, a.out, a.orientation
    result = opening.render(manifest, out, orientation)
    print(f"opening: {result['output']} ({result['duration_s']:.2f}s, {result['style']})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except opening.VoiceApprovalRequired as exc:
        print(str(exc))
        raise SystemExit(4)
