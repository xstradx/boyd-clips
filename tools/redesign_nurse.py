"""One-off redesign of the nurse long-form A/B/C (Nathan 2026-09-29: "redesign them ...
with the updated new info and your own opinion what a winning thumbnail would be").
Three different angles, real frames only, via the same cover_gen runner package_case uses."""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from boydclips import cover_gen  # noqa: E402
import package_case as pc  # noqa: E402

PKG = ROOT / "out/review/2025-06-03_Of3WRJrWw0U_6925_package"
F = PKG / "frames_v2"
OUT = PKG / "redesign"
OUT.mkdir(exist_ok=True)


def tile(sec, side):
    """The real Zoom tile: left = courtroom camera, right = Boyd's chambers."""
    im = Image.open(F / f"f_{sec}.png").convert("RGB")
    box = (0, 186, 638, 534) if side == "L" else (642, 186, 1280, 534)
    p = OUT / f"{side}_{sec}.png"
    im.crop(box).resize((1276, 696), Image.LANCZOS).save(p)
    return p


DEF = ("the woman in the white T-shirt with thin grey/red horizontal stripes, long dark wavy hair, tattooed forearms. "
       "NOT the older white-haired man in the grey suit and red tie (her lawyer), not the uniformed deputy.")
HEAD = ("Use case: compositing / identity-preserve. One finished YouTube long-form thumbnail, exact 16:9 landscape. "
        "The inputs are real stills from a Zoom-streamed court hearing (Judge Stephanie Boyd, 187th District Court) "
        "and the ONLY source of people, faces, clothing and objects. Judge Boyd is on Zoom from her own chambers "
        "(portrait and flowers behind her) - never place her in the courtroom.")
KEEP = ("Keep every real person's exact likeness, age, skin, hair, clothing and REAL expression as in the frames - "
        "never redraw, beautify or change an expression, never invent props or events. Crisp, natural colour. "
        "No Zoom labels, borders or logos. Keep the bottom-right corner clear.")


def jobs():
    return {
        "A": ([tile(7644, "L"), tile(7641, "R"), pc.WINNER],
              f"{HEAD} Input 3 is the WINNER style reference: copy its framing, colour grade and typography, never its "
              f"people or words.\nTwo people, both big, heads level. LEFT: the defendant ({DEF}) from input 1, "
              f"head cocked, lips pushed out, exactly as in the frame. RIGHT: Judge Boyd from input 2, cheek resting "
              f"on her hand, flat unimpressed stare, glasses on, exactly as in the frame. Real backgrounds softly "
              f"blurred.\nTYPOGRAPHY like the winner: ONE line of tall condensed ultra-heavy sans-serif (Anton style), "
              f"all caps, ~15% of the height, ~85% of the width, lower band, never over a face; white METH AND, "
              f"bright yellow VITAMINS; thick black outline, soft shadow. Exact words: METH AND VITAMINS. No other "
              f"words.\n{KEEP}", "METH AND VITAMINS"),
        "B": ([tile(7612, "L"), tile(7784, "L")],
              f"{HEAD}\nSTYLE: before/after split, two vertical panels side by side with a thin white divider. LEFT "
              f"panel from input 1: the defendant ({DEF}) standing at the podium, chest-up, big. RIGHT panel from "
              f"input 2: the same woman with the uniformed female deputy directly behind her holding her arms behind "
              f"her back (custody on camera) - keep the deputy exactly as in the frame, no handcuffs unless visible. "
              f"Each panel gets one short label in a heavy condensed all-caps sans-serif at the bottom of the panel "
              f"on a solid black strip: LEFT 'SHOWED UP HIGH' (white), RIGHT 'LEFT IN CUSTODY' (bright red). Exact "
              f"words only those two labels.\n{KEEP}", "SHOWED UP HIGH / LEFT IN CUSTODY"),
        "C": ([tile(7575, "L")],
              f"{HEAD}\nSTYLE: stark close-up. The defendant ({DEF}) from input 1, head tilted to one side, eyes "
              f"half shut, exactly as in the frame, face and shoulders filling the RIGHT 55% in natural colour; the "
              f"rest is the real courtroom darkened and desaturated almost to black-and-white. Text top-left in a "
              f"SOLID bright-red rectangle, white heavy rounded sans-serif (Montserrat Black), 2 lines, tilted -3 "
              f"degrees: USED METH / YESTERDAY. Exact words: USED METH YESTERDAY. No other words.\n{KEEP}",
              "USED METH YESTERDAY"),
    }


def main(only):
    runner = cover_gen.make_runner(cover_gen.configured_settings())
    for slot, (inputs, brief, text) in jobs().items():
        if only and slot not in only:
            continue
        job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief=brief, text=text,
                            inputs=[("style_ref" if Path(p) == pc.WINNER else "source_frame", Path(p)) for p in inputs],
                            out_name=f"{slot}.png")
        res = runner.generate(job, OUT / "work" / slot)
        cover_gen.normalize(Path(res["file"]), OUT / f"{slot}.jpg", cover_gen.LANDSCAPE)
        print(slot, "->", OUT / f"{slot}.jpg")


if __name__ == "__main__":
    main(sys.argv[1].split(",") if len(sys.argv) > 1 else [])
