"""One-off long-form A/B/C for the handcuffs hearing h0UH9b8ymco:6582 (Nathan 2026-09-29:
"make the thumbnail for handcuffed in court"). Three different angles, real frames only,
via the same cover_gen runner package_case uses."""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from boydclips import cover_gen  # noqa: E402
import package_case as pc  # noqa: E402

PKG = ROOT / "out/review/2023-08-14_h0UH9b8ymco_6582_package"
F = PKG / "frames_v2"
OUT = PKG / "redesign"
OUT.mkdir(exist_ok=True)
NL = "\n"
LQ, RQ = "“", "”"


def tile(sec, side):
    """The real Zoom tile: left = Boyd's chambers, right = courtroom camera (this stream)."""
    im = Image.open(F / f"f_{sec}.png").convert("RGB")
    box = (12, 186, 632, 534) if side == "BOYD" else (642, 186, 1266, 534)
    p = OUT / f"{side}_{sec}.png"
    im.crop(box).resize((1240, 696), Image.LANCZOS).save(p)
    return p


DEF = ("the young man in the bright red short-sleeve polo with a white-tipped collar, curly dark hair, standing at "
       "the podium microphone. NOT a lawyer, not a deputy.")
HEAD = ("Use case: compositing / identity-preserve. One finished YouTube long-form thumbnail, exact 16:9 landscape. "
        "The inputs are real stills from a Zoom-streamed court hearing (Judge Stephanie Boyd, 187th District Court) "
        "and the ONLY source of people, faces, clothing and objects. Judge Boyd is on Zoom from her own chambers "
        "(flag, flowers behind her) - never place her in the courtroom. The courtroom camera is low resolution: "
        "sharpen faithfully, never change a face.")
KEEP = ("Keep every real person's exact likeness, age, skin, hair, clothing and REAL expression as in the frames - "
        "never redraw, beautify or change an expression, never invent props or events. Crisp, natural colour. "
        "No Zoom labels, borders or logos. Keep the bottom-right corner clear.")


def jobs():
    a = (f"{HEAD} Input 3 is the WINNER style reference: copy its framing, colour grade and typography, never its "
         f"people or words.{NL}Two people, both big, heads level. LEFT: the defendant ({DEF}) from input 1, chest-up, "
         f"stunned blank stare, hands behind his back, exactly as in the frame. RIGHT: Judge Boyd from input 2, index "
         f"finger raised, eyes on the camera, mid-sentence, exactly as in the frame. Real backgrounds softly blurred."
         f"{NL}TYPOGRAPHY like the winner: ONE line of tall condensed ultra-heavy sans-serif (Anton style), all caps, "
         f"~13% of the height, ~92% of the width, lower band, never over a face; curly quotation marks around it; "
         f"white {LQ}PLACE THE, bright yellow HANDCUFFS ON HIM{RQ}; thick black outline, soft shadow. Exact words: "
         f"PLACE THE HANDCUFFS ON HIM. No other words.{NL}{KEEP}")
    b = (f"{HEAD}{NL}STYLE: before/after split, two vertical panels side by side with a thin white divider. LEFT panel "
         f"from input 1: the defendant ({DEF}) standing free at the podium, arms at his sides, chest-up, big. RIGHT "
         f"panel from input 2: the same young man seen from behind, silver handcuffs on his wrists, the bald male "
         f"deputy holding his arm and walking him out - keep the cuffs and deputy exactly as in the frame. Each panel "
         f"gets one short label on a solid strip at the bottom of the panel, heavy condensed all-caps sans-serif: "
         f"LEFT 'WALKED IN FREE' white on black, RIGHT 'LEFT IN CUFFS' white on red. Exact words only those two "
         f"labels.{NL}{KEEP}")
    c = (f"{HEAD}{NL}STYLE: stark close-up. The defendant ({DEF}) from input 1, blank stare, face and shoulders filling "
         f"the RIGHT 55% in natural colour (his red shirt stays red); the rest is the real courtroom darkened and "
         f"desaturated almost to black-and-white. Text top-left in a SOLID bright-red rectangle, white heavy rounded "
         f"sans-serif (Montserrat Black), 2 lines, tilted -3 degrees: COCAINE / AND METH. Exact words: COCAINE AND "
         f"METH. No other words, no punctuation.{NL}{KEEP}")
    return {
        "A": ([tile(6768, "CT"), tile(6763, "BOYD"), pc.WINNER], a, f"{LQ}PLACE THE HANDCUFFS ON HIM{RQ}"),
        "B": ([tile(6600, "CT"), tile(6998, "CT")], b, "WALKED IN FREE / LEFT IN CUFFS"),
        "C": ([tile(6722, "CT")], c, "COCAINE AND METH"),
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
