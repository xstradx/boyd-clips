"""Long-form title + thumbnail packaging, the method Nathan approved 2026-09-29.

    python tools/package_case.py casefile  REVIEW_DIR   # whole-hearing CASE_FILE.md + concepts.json
    python tools/package_case.py prepare   REVIEW_DIR   # pull the chosen frames, print the plan (free)
    python tools/package_case.py generate  REVIEW_DIR --approve   # A/B/C images (spends image credits)

REVIEW_DIR is a finished Short's review folder (out/review/<date>_<vid>_<start>[_short_only]);
everything is written to <REVIEW_DIR minus _short_only>_package/.

Why (spec/SPEC.md §5, NATHAN_RULES R64/R65): the old packaging worked from one transcript
window through fixed templates and scores, and made slop. This knows the whole case first,
writes the title and 2-4 thumbnail words as ONE pair a normal person understands at a glance,
and makes three different LOOKS: A two faces in the winner style, B the defendant alone,
C a different style. Nothing here decides whether a thumbnail is good: before anything is shown
to Nathan, a person (or the session) must honestly answer "would I click this?" (R65).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

WINNER = Path(r"D:/Boyd Clips/boyd-brand/thumb_style_winner_2026-09-29.jpg")
PLAYBOOK = ROOT / "docs" / "reference" / "PACKAGING_PLAYBOOK.md"

CONCEPTS_SCHEMA = """{
  "title": "plain YouTube title that tells the story (no names, every word true)",
  "thumb_text": "2-4 plain words for the thumbnail, all caps, no quotation marks unless Boyd/defendant said them verbatim",
  "highlight": "the last word(s) of thumb_text to colour (must be a suffix of thumb_text)",
  "defendant": "how to tell the defendant from everyone else in frame (clothes, position) - never counsel",
  "key_detail": "one visible object/state worth a red circle (chains, envelope, uniform...) or null",
  "frames": {"A_defendant": 0.0, "A_boyd": 0.0, "B": 0.0, "C": 0.0},
  "c_style": "box or stark",
  "why_click": "one honest sentence: why a stranger who never saw this would click, or say it is weak"
}"""


def _package_dir(review: Path) -> Path:
    return review.parent / (review.name.replace("_short_only", "") + "_package")


def _load(review: Path) -> dict:
    """Case facts for a review folder. The pipeline writes them to package_input.json when it
    calls run_after_render(); a Short-only manifest carries them itself."""
    given = review / "package_input.json"
    if given.is_file():
        return json.loads(given.read_text(encoding="utf-8"))
    m = json.loads((review / "manifest.json").read_text(encoding="utf-8"))
    src = m["source"]
    if not src.get("file_path"):
        raise SystemExit(f"{review}: manifest has no source file; re-run the case through `boyd run`")
    return {"case_key": m["case"]["case_key"], "video": src["video_id"], "section": src["file_path"],
            "offset": float(src["offset_s"]), "short_plan": str(review / "short_plan.txt"),
            "transcript": str(ROOT / "work" / src["video_id"] / f"{src['video_id']}.transcript.json")}


def run_after_render(review: Path, case_key: str, video_id: str, section: Path, offset: float) -> dict:
    """Called by the pipeline when a render finishes: case file + concepts + frames. Spends no
    image credits (generation waits for `boyd package ... --approve`). Returns the plan and
    writes PACKAGE.txt into the review folder for Nathan."""
    review = Path(review)
    (review / "package_input.json").write_text(json.dumps({
        "case_key": case_key, "video": video_id, "section": str(section), "offset": float(offset),
        "short_plan": str(review / "short_plan.txt"),
        "transcript": str(ROOT / "work" / video_id / f"{video_id}.transcript.json")}, indent=1), encoding="utf-8")
    casefile(review)
    plan = prepare(review)
    c = plan["concepts"]
    note = [
        "TITLE + THUMBNAIL (case-file method, spec/SPEC.md section 5 - replaces the older A/B/C lines in PACKAGING.txt)",
        f"Title:     {c['title']}",
        f"Thumbnail: {c['thumb_text']}",
        f"Why click: {c.get('why_click')}",
        f"Case file: {_package_dir(review) / 'CASE_FILE.md'}",
        f"Images (A two faces, B defendant alone, C {c.get('c_style')}): not generated yet -",
        f'  boyd package "{review}" --approve   (spends image credits; judge them before showing, R65)',
    ]
    (review / "PACKAGE.txt").write_text("\n".join(note) + "\n", encoding="utf-8")
    return plan


def _rival(video_id: str) -> str:
    seeds = sorted((ROOT / "out" / "viral_seed").glob("*.json"))
    if not seeds:
        return "unknown"
    data = json.loads(seeds[-1].read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else next((v for v in data.values() if isinstance(v, list)), [])
    rows = [x.get("rival") for x in items if x.get("video_id") == video_id and x.get("rival")]
    return "; ".join(f'{r.get("channel")}: "{r.get("rival_title")}" ({r.get("views")} views)' for r in rows[:2]) or "none known"


def casefile(review: Path) -> None:
    info, out = _load(review), _package_dir(review)
    out.mkdir(exist_ok=True)
    frames_dir = out / "frames_seen"
    prompt = f"""Build the CASE FILE for one Judge Stephanie Boyd hearing (187th District Court, Bexar County TX,
streamed on Zoom), then the title + thumbnail concept. Know the case like the back of your hand before you write a word.
Do NOT generate images, do NOT edit code, do NOT post anything.

- Transcript (whole docket, word times in SOURCE seconds): {info['transcript']}. Find where this hearing is called and
  where it ends (it is around the case {info['case_key']}); read ALL of it. Auto-captions: no speaker labels - infer.
- Video: {info['section']} - its t=0 is source second {info['offset']}. Pull frames with ffmpeg (every ~15 s plus key
  moments) into {frames_dir} and LOOK at them with Read. Zoom: Boyd has her own tile; the courtroom tile shows the
  defendant with counsel/deputies - learn who is who.
- The Short already cut from it: {info['short_plan']}
- Rival packaging of this hearing: {_rival(info['video'])}
- Read {PLAYBOOK} (what wins in this niche) before writing concepts.

Write {out / 'CASE_FILE.md'}: the story (who, charge, why here, what they claim, what Boyd does, exact outcome), the
5 most shocking facts with timestamps + verbatim proof, what we SEE (clothes, chains, objects, emotion, custody) with
frame files, Boyd's strongest reactions, what the rival sold and got wrong.

Then write {out / 'concepts.json'} exactly in this shape:
{CONCEPTS_SCHEMA}
The owner's rules for the words (approved 2026-09-29): be a normal person - look at the thumbnail and the title together
and know what you are about to watch. Plain YouTube language, not headline-speak, not a clever quote that needs the case,
not trying too hard. Examples he approved: thumb YOU ARE EXTREMELY HIGH / title She Showed Up to Court High on Meth;
WANTS A NEW LAWYER / Inmate Tries to Fire His Lawyer on the Day of His Trial; HE'S NOT A LAWYER / Rich Dad Tries to
Teach Judge Boyd the Law; LOST ALL 7 KIDS / Mom of 7 Lost All Her Kids, and Now She's Pregnant Again. Every word must be
true to the hearing (he only TRIED to fire the lawyer; she only ADMITTED smoking - not "high").
REJECTED by the owner, and why - never write words like these:
  THEN THIS IS YOUR ATTORNEY / NO NEW ATTORNEY  - a line from the middle of the story; no context, no hook
  THAT'S NOT A MISTAKE / YOU MADE CHOICES        - Boyd scolding; says nothing about what happened
  SPRAY-PAINTED HER RIMS                         - whose rims? makes no sense next to her face
  TRIAL DAY IN CHAINS / SHE BLAMED ONE ROOM / 7 KIDS. NONE WITH HER. - headline-speak, "trying too hard"
The thumbnail words must make sense to a stranger who sees ONLY the picture and the words - a quote is fine only when it
states the whole situation by itself (YOU ARE EXTREMELY HIGH does; THIS IS YOUR ATTORNEY does not). Write 5 candidate
pairs in CASE_FILE.md, judge each as that stranger, and put the best in concepts.json. If none would honestly get a
click, say so in why_click. Frames are source seconds where the named person is clearly visible and their real
expression fits. No defendant names; censor profanity."""
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read Write Glob Grep", "--output-format", "text"]
    print(f"case file -> {out} (headless Claude; a few minutes)")
    res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=3600)
    (out / "casefile_run.log").write_text((res.stdout or "") + "\n" + (res.stderr or ""), encoding="utf-8")
    if not (out / "concepts.json").is_file():
        raise SystemExit(f"no concepts.json written - see {out / 'casefile_run.log'}")
    print(res.stdout[-2000:])


def _frame(section: str, offset: float, src_s: float, dst: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, src_s - offset):.2f}", "-i", section,
                    "-frames:v", "1", str(dst)], check=True)
    return dst


def _guard(c: dict, review: Path) -> dict:
    """The standing text rules, enforced in code. 2026-09-29 audit: the old route ran every
    title and thumbnail word through censor() and a defendant-name check; this tool only
    ASKED the headless writer to, so a missed swear or a surname went straight into
    PACKAGE.txt, TITLE.txt and the image brief."""
    import re
    from boydclips.censor import censor
    from boydclips.locked_packaging import _name_terms
    for key in ("title", "thumb_text", "highlight"):
        if c.get(key):
            c[key] = censor(" ".join(str(c[key]).split()))
    manifest = review / "manifest.json"
    case = (json.loads(manifest.read_text(encoding="utf-8")).get("case") or {}) if manifest.is_file() else {}
    for term in _name_terms(case):
        for key in ("title", "thumb_text"):
            if re.search(rf"\b{re.escape(term)}\b", str(c.get(key) or ""), re.I):
                raise ValueError(f"concepts.json {key} uses the defendant's name ({term}); rewrite it")
    return c


def prepare(review: Path) -> dict:
    info, out = _load(review), _package_dir(review)
    c = _guard(json.loads((out / "concepts.json").read_text(encoding="utf-8")), review)
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    frames = {k: str(_frame(info["section"], info["offset"], float(v), fdir / f"{k}.png"))
              for k, v in c["frames"].items() if v is not None}
    plan = {"concepts": c, "frames": frames, "section": info["section"]}
    (out / "PLAN.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    print(f"TITLE  {c['title']}\nTHUMB  {c['thumb_text']}  (highlight: {c['highlight']})\n"
          f"A two faces (winner style)  B defendant alone  C {c['c_style']} style\n"
          f"why click: {c.get('why_click')}\nframes -> {fdir}\n"
          "Look at the frames. Would a stranger click this title + thumbnail? (R65) Then: generate --approve")
    return plan


def _briefs(c: dict, frames: dict) -> dict:
    text, hi = c["thumb_text"], c["highlight"]
    white = text[: len(text) - len(hi)].strip() if text.upper().endswith(hi.upper()) else text
    keep = ("Keep every real person's exact likeness, age, skin, hair, clothing and REAL expression as in the frames - "
            "never redraw, beautify or change an expression, never invent props or events. Crisp, natural colour. "
            "No Zoom labels, borders, letterbox or logos. Keep the bottom-right corner clear.")
    who = f"The defendant is: {c['defendant']}. Never put counsel, deputies or anyone else in their place."
    typo = (f"TYPOGRAPHY copied from the WINNER reference: ONE line of tall condensed ultra-heavy sans-serif (Anton / "
            f"Impact style), all caps, about 15-16% of the image height, about 85-90% of the width, lower band, "
            f"baseline ~7% above the bottom, never over a face; white {white}, bright yellow {hi}; thick black outline "
            f"and soft shadow. Exact words: {text}. No other words.")
    a = (f"Two people. LEFT: the defendant, chest-up, real face from input 1. RIGHT: Judge Stephanie Boyd in her black "
         f"robe, mid-sentence, from input 2. Both large, heads level, real courtroom background softly blurred.")
    b = ("ONE person only: the defendant alone, big, centred, chest-up (show the key detail if it is on them); real "
         "courtroom softly blurred behind; no judge, no one else. True-crime channel style.")
    styles = {
        "box": (f"STYLE: news-style boxed caption, deliberately different from a bottom band: the words sit in a SOLID "
                f"bright-red rectangle TOP-LEFT (~45% width), white heavy rounded-bold sans-serif (Montserrat Black), "
                f"1-2 lines, tilted -3 degrees. The defendant big. Boyd presides over Zoom from her own chambers: she "
                f"may appear ONLY as a small clean inset panel of her own frame (input 2), top-right - never standing "
                f"or sitting inside the courtroom, never on a bench, never beside the defendant. Only people who are "
                f"in input 1 may appear in the scene, each with their own face (2026-09-29: a generated C put Boyd "
                f"on a bench in the courtroom and changed the defendant's face). "
                + (f"One thick red circle around: {c['key_detail']}." if c.get("key_detail") else "No circle.")),
        "stark": ("STYLE: stark close-up, deliberately different from a bottom band: the defendant's face and shoulders "
                  "fill the RIGHT 55% in natural colour; the rest is the real courtroom darkened and desaturated almost "
                  "to black-and-white. SMALL sharp text (~9% of height) top-left, white heavy sans-serif, last word red."),
    }
    head = ("Use case: compositing / identity-preserve. One finished YouTube long-form thumbnail, exact 16:9 "
            "landscape. The frames are real stills from a Zoom-streamed court hearing (Judge Stephanie Boyd, 187th "
            "District Court) and the ONLY source of people, faces, clothing and objects.")
    return {
        "A": ([frames["A_defendant"], frames["A_boyd"], str(WINNER)],
              f"{head} Input 3 is the WINNER: copy its framing, colour grade and typography, never its people or "
              f"words.\n{who}\n{a}\n{keep}\n{typo}"),
        "B": ([frames["B"], str(WINNER)],
              f"{head} Input 2 is the WINNER: copy its colour grade and typography, never its people or words.\n"
              f"{who}\n{b}\n{keep}\n{typo}"),
        "C": ([frames["C"], frames["A_boyd"]],
              f"{head}\n{who}\n{styles[c.get('c_style') or 'box']}\nExact words: {text} (no other words).\n{keep}"),
    }


def generate(review: Path, only: list[str]) -> None:
    from boydclips import cover_gen
    out = _package_dir(review)
    plan = json.loads((out / "PLAN.json").read_text(encoding="utf-8"))
    s = cover_gen.configured_settings()
    runner = cover_gen.make_runner(s)
    for slot, (inputs, brief) in _briefs(plan["concepts"], plan["frames"]).items():
        if only and slot not in only:
            continue
        job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief=brief,
                            text=plan["concepts"]["thumb_text"],
                            inputs=[("source_frame" if Path(p) != WINNER else "style_ref", Path(p)) for p in inputs],
                            out_name=f"{slot}.png")
        res = runner.generate(job, out / "work" / slot)
        cover_gen.normalize(Path(res["file"]), out / f"{slot}.jpg", cover_gen.LANDSCAPE)
        print(slot, "->", out / f"{slot}.jpg", "images:", res["images_generated_total"])
    (out / "TITLE.txt").write_text(plan["concepts"]["title"] + "\n", encoding="utf-8")
    print("Judge each at full size and 168px before showing anyone (R65).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("casefile", "prepare", "generate"))
    ap.add_argument("review_dir", type=Path)
    ap.add_argument("--approve", action="store_true", help="generate: Nathan's OK to spend image credits")
    ap.add_argument("--only", default="", help="generate: comma list of A,B,C")
    a = ap.parse_args()
    review = a.review_dir.resolve()
    if a.step == "casefile":
        casefile(review)
    elif a.step == "prepare":
        prepare(review)
    else:
        if not a.approve:
            print("generate spends image credits: pass --approve (Nathan's OK)")
            return 2
        generate(review, [x.strip().upper() for x in a.only.split(",") if x.strip()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
