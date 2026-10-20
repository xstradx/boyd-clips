"""Long-form titles + thumbnails: THREE ANGLES, the method Nathan approved 2026-09-29.

    python tools/package_case.py casefile  REVIEW_DIR   # whole-hearing CASE_FILE.md + concepts.json
    python tools/package_case.py prepare   REVIEW_DIR   # pull the chosen frames, print the plan (free)
    python tools/package_case.py generate  REVIEW_DIR --approve [--only A]   # images (spends credits)

REVIEW_DIR is a finished Short's review folder (out/review/<date>_<vid>_<start>[_short_only]);
everything is written to <REVIEW_DIR minus _short_only>_package/.

Nathan on the handcuffs set (2026-09-29): "fire, i need every future thumbnail to come out like
this ... kill the older version your version is it". What that version is:

  1. Know the case first: CASE_FILE.md from the whole hearing plus frames actually looked at.
  2. Three DIFFERENT angles, each its own title + words + real frames (A/B/C in YouTube's Test &
     Compare are three pitches, not one pitch in three looks):
       A  the moment  - defendant + Boyd, winner style, one line of words in the lower band
                        (curly quotes when it is Boyd's exact line: "PLACE THE HANDCUFFS ON HIM")
       B  before / after - two real frames side by side: how they walked in vs the consequence on
                        camera (cuffs, deputy), one short label per panel on a solid strip
       C  the fact    - stark close-up of the defendant, courtroom in black-and-white, the concrete
                        shocking fact in a red box (COCAINE AND METH)
  3. Real frames only. A face or an expression is never edited; if the look is wanted, find the
     real moment where the person has it (nurse A: the real eyes-rolled-up frame at 7679).
  4. Generate A first, look at it, then B and C. Judge every image as a stranger would, compare
     each generated face with its source frame (FACECHECK.jpg), and fix small artefacts (a stray
     period, a distracting background face) before anyone sees it (R65: only show what you'd click).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips.locked_packaging import TITLE_LEAD, title_opens_with_judge  # noqa: E402 - after sys.path
from boydclips import face_gate  # noqa: E402
from boydclips.face_gate import FACE_BRIEF  # noqa: E402

FACE_TRIES = 3              # images per slot before a slot whose faces stay unnatural is held

WINNER = Path(r"D:/Boyd Clips/boyd-brand/thumb_style_winner_2026-09-29.jpg")
PLAYBOOK = ROOT / "docs" / "reference" / "PACKAGING_PLAYBOOK.md"
LQ, RQ = "\u201c", "\u201d"
NL = "\n"

# Every thumbnail's words, all three angles and the Short cover. Nathan 2026-10-01 on B "BEST SNEAKER
# STORE / IN THE WORLD": "if there was person that's never seen a court clip before they should be able to
# understand what the video is AND want to watch it" - "remember that for this and the other thumbnails".
MAX_TITLE = 70   # Nathan's title ceiling (memory boyd-know-case-before-packaging)
# thumbnail words a phone can read: A is one line under two faces, C and each B label wrap onto two lines
MAX_WORDS, MAX_LABEL_WORDS = {"A": 5, "C": 6}, 6
WORDS_RULES = """Words rules - the owner's test: "if there was person that's never seen a court clip before they should
be able to understand what the video is AND want to watch it". From the picture, the words and the title together, a
stranger knows it is a judge and a courtroom, what happened there, and wants to see it. Words that could sit on a vlog
or any other video fail. Plain YouTube language, never headline-speak or a clever line that needs the case. Every
word true to the hearing. The words are read FIRST and often ALONE: they must name the concrete thing (cocaine,
a gun, prison, her son, her 60th birthday) - never "it", "that", "once or twice", "I'm done" whose subject is only
in the title. Read them with the title covered: if a stranger asks "what?", rewrite.
Say what the PERSON did or what happened to THEM - the act (the crime, the lie, the admission) and, when it fits,
the consequence. The judge's lecture, threat or question is not an act: WHY AM I GOING TO PRISON?, STOP LIVING
OFF YOUR MOM and JUDGE THREATENS 180 DAYS were all held - a stranger still can't tell what he did.
REJECTED by the owner - never write words like: THEN THIS IS YOUR ATTORNEY / NO NEW ATTORNEY (a mid-story line, no
hook); THAT'S NOT A MISTAKE / YOU MADE CHOICES (scolding, says nothing); SPRAY-PAINTED HER RIMS (makes no sense next to
her face); TRIAL DAY IN CHAINS / SHE BLAMED ONE ROOM / 7 KIDS. NONE WITH HER. (trying too hard); BEST SNEAKER STORE /
IN THE WORLD (his boast - nothing says court, could be a sneaker vlog); BOUGHT IT FROM KIDS (no context); ROBBED DRUG
DEALERS. JUDGE GAVE THEM $0 ("kinda weak it doesn't make sense" - two clauses jammed together, and "$0" only means
something once you know it is restitution); all three birthday-case captions, 2026-10-01 ("every single thumbnail
has a bad caption"): "YOU'RE JUST TIMING YOUR USE" (timing what?), TELLS JUDGE I'M DONE / 2 MIN LATER ONCE OR
TWICE A WEEK (done with what? the drug is never named), JUDGE WARNS HER SON MAY IDENTIFY HER BODY (a whole
sentence, reads as a riddle)."""

# Measured 2026-10-04 (data/audience_2026-10-04/): our Studio CTR, the comments of 10M-view crime videos, and the
# giant channels' feeds. Evidence, not a template.
AUDIENCE_EVIDENCE = """What people actually click and watch (measured 2026-10-04 - our own Studio numbers and the giants):
- Our best long-form CTR: "She Showed Up to Court High on Meth" 10.5% - a short plain sentence, one concrete shocking fact.
  Our worst: two-clause explainers - "Man in Jail Orange Says He Didn't Know the Car Was Stolen - The Judge Isn't Buying
  It" 0.8%, "Burglar Gets 18 Months, Then Hears He's on Track for Life in Prison" 0.9%, "Dad Wouldn't Turn Himself In
  Because of His Kids. He Got 8 Months" 2.1%. YouTube stops showing a low-CTR video, so a weak title kills the video.
- The giants' hits are one plain sentence with a twist or irony: "Mom Gets So Drunk Her Own 8-Year-Old Turns Her In"
  (9.8M), "Teen's Brilliant Escape Plan Ends With 71 Years in Prison" (3.8M), "What pretending to be crazy looks like"
  (67M). Their thumbnails are ONE real dramatic moment with a visible reaction and little or no text.
- Their viewers' top comments: they quote the sharpest exchange back word for word; they love a liar or a fake getting
  caught ("Stupid people always think others are dumber than they are"); they need a clear hero and villain and react
  to a sympathetic person (the kid who saved his siblings, the husband calling his dying wife "sweetie").
- High-profile stories people already heard of beat everything on our channel (the Soto trial, the rapper IZZY93)."""

FRAME = '{"t": source_second, "box": [x0, y0, x1, y1] = that person\'s Zoom tile in the 1280x720 source frame}'
CONCEPTS_SCHEMA = f"""{{
  "defendant": "how to tell the defendant from everyone else in frame (clothes, position) - never counsel or a deputy",
  "A": {{"angle": "the quote moment", "title": "...", "words": "at most 5 plain words, ALL CAPS (one line)", "highlight": "suffix of words to colour yellow",
         "quote": true_if_the_words_are_someone's_exact_line, "defendant_frame": {FRAME}, "boyd_frame": {FRAME},
         "defendant_look": "their real expression in that frame", "boyd_look": "hers"}},
  "B": {{"angle": "the irony / contrast", "title": "...", "left_label": "short", "right_label": "short - the pair reads as one story",
         "before_frame": {FRAME}, "after_frame": {FRAME}, "after_detail": "what in the after frame shows the consequence (cuffs, deputy...)"}},
  "C": {{"angle": "the curiosity", "title": "...", "words": "a few plain words, ALL CAPS", "frame": {FRAME}, "look": "their real expression"}},
  "why_click": {{"A": "one honest sentence", "B": "...", "C": "..."}}
}}"""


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


def slots(c: dict) -> dict:
    """{A,B,C: {title, thumb_text}} - what each Test & Compare pair says."""
    b = c["B"]
    return {"A": {"title": c["A"]["title"], "thumb_text": c["A"]["words"]},
            "B": {"title": b["title"], "thumb_text": f"{b['left_label']} / {b['right_label']}"},
            "C": {"title": c["C"]["title"], "thumb_text": c["C"]["words"]}}


def run_after_render(review: Path, case_key: str, video_id: str, section: Path, offset: float) -> dict:
    """Called by the pipeline when a render finishes: case file + concepts + frames. Spends no
    image credits (generation waits for `boyd package ... --approve`). Writes PACKAGE.txt."""
    review = Path(review)
    (review / "package_input.json").write_text(json.dumps({
        "case_key": case_key, "video": video_id, "section": str(section), "offset": float(offset),
        "short_plan": str(review / "short_plan.txt"),
        "transcript": str(ROOT / "work" / video_id / f"{video_id}.transcript.json")}, indent=1), encoding="utf-8")
    out = _package_dir(review)
    # the pipeline now writes the case file BEFORE the Short edit (the editor cuts from it);
    # don't pay for a second whole-hearing read after the render
    if not ((out / "CASE_FILE.md").is_file() and (out / "concepts.json").is_file()):
        casefile(review)
    try:
        check = vet(review)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - generate re-runs it before any credits
        check = {"error": f"{type(exc).__name__}: {exc}"}
    plan = prepare(review)
    c = plan["concepts"]
    note = ["TITLES + THUMBNAILS (three angles, spec/SPEC.md section 5)"]
    for k, s in slots(c).items():
        st = (check.get("scores") or {}).get(k)
        note += [f"{k} ({c[k]['angle']}):  {s['thumb_text']}", f"   title: {s['title']}",
                 f"   why click: {(c.get('why_click') or {}).get(k, '')}",
                 (f"   stranger: {st['score']}/10{' HELD' if k in check['failed'] else ''} - thinks: {st['about']}"
                  if st else f"   stranger: not run ({check.get('error', '')})")]
    note += [f"Case file: {_package_dir(review) / 'CASE_FILE.md'}",
             "Images not generated yet - generate A first, judge it, then B,C:",
             f'  boyd package "{review}" --approve --only A     (spends image credits)']
    (review / "PACKAGE.txt").write_text(NL.join(note) + NL, encoding="utf-8")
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
    sp = Path(info.get("short_plan") or "")
    short_line = (f"- The Short already cut from it: {sp}" if sp.is_file()
                  else "- No Short has been cut yet (this case file feeds the Short editor too).")
    prompt = f"""Build the CASE FILE for one Judge Stephanie Boyd hearing (187th District Court, Bexar County TX,
streamed on Zoom), then THREE title + thumbnail concepts. Know the case like the back of your hand before you write a word.
Do NOT generate images, do NOT edit code, do NOT post anything.

- Transcript (whole docket, word times in SOURCE seconds): {info['transcript']}. Find where this hearing is called and
  where it ends (it is around the case {info['case_key']}); read ALL of it. Auto-captions: no speaker labels - infer.
  Before a spoken line goes on a thumbnail, check it is really what was said (captions mishear).
- Video: {info['section']} - its t=0 is source second {info['offset']}. Pull frames with ffmpeg (every ~15 s plus key
  moments, and every 1 s around the key moments) into {frames_dir} and LOOK at them with Read. Zoom: Boyd has her own
  tile (her chambers); the courtroom tile shows the defendant with counsel/deputies - learn who is who, and measure
  each tile's pixel box in the 1280x720 frame.
{short_line}
- Rival packaging of this hearing: {_rival(info['video'])}
- Read {PLAYBOOK} (what wins in this niche) before writing concepts.

Write {out / 'CASE_FILE.md'}: the story (who, charge, why here, what they claim, what Boyd does, exact outcome), the
5 most shocking facts with timestamps + verbatim proof, what we SEE (clothes, cuffs, objects, emotion, custody) with
frame files, Boyd's strongest reactions, what the rival sold and got wrong.

Then write {out / 'concepts.json'} exactly in this shape:
{CONCEPTS_SCHEMA}
THE THREE ANGLES are THREE DIFFERENT BETS (owner 2026-10-04: "how are we going to make them choose OUR video over
everyone else's EVERYTIME"). YouTube's Test & Compare then shows which idea real viewers click, so the three must be
different ideas, not one idea in three looks. The angle fixes the layout; the words are yours.
{AUDIENCE_EVIDENCE}
  A  THE QUOTE MOMENT: the defendant + Boyd side by side at the line people would quote back in the comments (viewers
     of 10M-view crime videos quote the funniest/sharpest exchange word for word). Both REAL expressions must be
     reacting - Boyd mid-line, the defendant stunned, smirking, caught. Words: that line in quotes only if it tells the
     whole story to a stranger by itself ("YOU ARE EXTREMELY HIGH"); otherwise 1-4 plain words.
  B  THE IRONY / CONTRAST: two real frames whose CONTRAST is the story - smiling or cocky when they walked in vs the
     consequence landing on their face, cuffs, a deputy. The two faces must LOOK different; two near-identical
     portraits failed the feed test (2026-10-04 sequel B: "his similar expressions make the moment look subdued").
     With no visible contrast in the hearing, B is the single most emotional real frame of the defendant, big.
  C  THE CURIOSITY: one real frame and the fewest words that give a stranger the idea AND open a question they need
     answered (the 67M-view JCS hit is "What pretending to be crazy looks like" over a man in a hospital gown with one
     small line). From the thumbnail alone you feel the video and know roughly what it is about - never a riddle,
     never a label or a summary.
Examples show the level, not a template - write the best words for THIS case.
{WORDS_RULES}
Frames: real moments only, where the named person is clearly visible and their REAL expression fits - never plan to
edit an expression. Titles at most 70 characters. No defendant names; censor profanity. why_click: honest, per angle.
{TITLE_LEAD}"""
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read Write Glob Grep", "--output-format", "text"]
    print(f"case file -> {out} (headless Claude; a few minutes)")
    res = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=3600)
    (out / "casefile_run.log").write_text((res.stdout or "") + NL + (res.stderr or ""), encoding="utf-8")
    if not (out / "concepts.json").is_file():
        raise SystemExit(f"no concepts.json written - see {out / 'casefile_run.log'}")
    print(res.stdout[-2000:])


# The stream's highest-bitrate 720p formats (vp9 ~1.6 Mbps, avc1 HLS ~1.4 Mbps) against the ~0.3-0.5 Mbps copy the
# docket fetch keeps: cleaner faces give the image model less to re-draw (2026-10-01 face test, Porras A).
HQ_FORMAT = "609/232/247/398/bv*[height<=720]"


def _hq_full(video: str, t: float, dst: Path) -> bool:
    """A full 1280x720 still at source second `t` from the stream's best-bitrate format (a 2 s ranged fetch)."""
    clip = dst.with_name(dst.stem + "_hq.mp4")
    try:
        subprocess.run(["yt-dlp", "-q", "--no-warnings", "-f", HQ_FORMAT, "--download-sections",
                        f"*{max(0.0, t - 1):.2f}-{t + 1:.2f}", "-o", str(clip), "--force-overwrites",
                        f"https://www.youtube.com/watch?v={video}"], check=True, timeout=180, capture_output=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(clip), "-frames:v", "1", str(dst)],
                       check=True, timeout=60)
        return dst.is_file()
    except (subprocess.SubprocessError, OSError):
        return False
    finally:
        clip.unlink(missing_ok=True)


def _frame(section: str, offset: float, spec: dict, dst: Path, video: str = "") -> Path:
    """The real still for `spec` ({t, box}), cropped to that person's Zoom tile and upscaled 2x: from the stream's
    best-bitrate format when it can be fetched, else from the section. (Native-size crops with a 'keep it soft'
    brief made blurry faces on 2026-10-01 - Nathan: "look how blurry it is"; the approved sets used 2x.)"""
    from PIL import Image
    full = dst.with_name(dst.stem + "_full.png")
    if not (video and _hq_full(video, float(spec["t"]), full)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, float(spec['t']) - offset):.2f}", "-i",
                        section, "-frames:v", "1", str(full)], check=True)
    im = Image.open(full).convert("RGB")
    box = spec.get("box")
    if box:
        x0, y0, x1, y1 = (int(v) for v in box)
        im = im.crop((x0, y0, x1, y1))
        im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    im.save(dst)
    return dst


def _guard(c: dict, review: Path) -> dict:
    """The standing text rules, enforced in code: profanity censored, no defendant name,
    titles within YouTube's 100 characters, highlight a suffix of the words."""
    import re
    from boydclips.censor import censor
    from boydclips.locked_packaging import _name_terms
    for k in ("A", "B", "C"):
        for key in ("title", "words", "highlight", "left_label", "right_label"):
            if c[k].get(key):
                c[k][key] = censor(" ".join(str(c[k][key]).split()))
        if len(c[k]["title"]) > 100:
            raise ValueError(f"concepts.json {k} title is over 100 characters")
    hi, words = c["A"].get("highlight") or "", c["A"]["words"]
    if not words.upper().endswith(hi.upper()):
        c["A"]["highlight"] = words.split()[-1]
    manifest, given = review / "manifest.json", review / "package_input.json"
    case = (json.loads(manifest.read_text(encoding="utf-8")).get("case") or {}) if manifest.is_file() else         (json.loads(given.read_text(encoding="utf-8")).get("case") or {}) if given.is_file() else {}
    texts = {f"{k} {s}": v for k, sl in slots(c).items() for s, v in sl.items()}
    for term in _name_terms(case):
        for where, text in texts.items():
            if re.search(rf"\b{re.escape(term)}\b", text, re.I):
                raise ValueError(f"concepts.json {where} uses the defendant's name ({term}); rewrite it")
    return c


STRANGER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {k: {"type": "object", "additionalProperties": False,
                       "properties": {"about": {"type": "string"}, "score": {"type": "integer"},
                                      "reason": {"type": "string"}},
                       "required": ["about", "score", "reason"]} for k in "ABC"},
    "required": ["A", "B", "C"]}
STRANGER_NOTE = """
Here the options are the A/B/C thumbnails of one long-form video. For each, first write `about`: in one
plain sentence, what you think the video is, as someone who has never seen a court clip would guess from
these alone. Then score it."""
# Nathan 2026-10-01 on the birthday redo (11_PVRXnPRc): "every single thumbnail has a bad caption ... the thumbnail
# needs to be clickable by anyone". All three had passed at 7 because the critic read each caption WITH its title,
# and the title explained it ("YOU'RE JUST TIMING YOUR USE" + "...Timing Her Cocaine Use Around Court Drug Tests").
# Most of a feed decides on the picture before reading the title, so every slot is also judged with no title.
THUMB_ALONE_NOTE = """
THIS ROUND HAS NO TITLE: you see only the picture and the big words, the way most people meet a thumbnail in a
feed before reading anything else. The words must work by themselves: from them and the picture alone a stranger
knows what this person did or what happened to them in court, and wants to see it. A quote, label or phrase that
only makes sense once you read the title or know the case (who? what drug? once or twice WHAT? done with WHAT?)
scores 4 or below, however dramatic it sounds."""
# Nathan 2026-10-04, after the poll-worker set: the stranger test rewarded plain description while the feed test
# (tools/feed_check.py) rewarded the hook, and the rewriter kept falling back to a charge label. One judge now asks
# for both: understood AND picked over viral crime videos.
HOOK_NOTE = """
SCORE THE LOWER OF TWO THINGS. (1) From these alone a stranger understands what happened. (2) Shown in a phone feed
beside viral crime videos - "Mom Gets So Drunk Her Own 8-Year-Old Turns Her In" (9.8M views), "What pretending to
be crazy looks like" (67M), "Teen's Brilliant Escape Plan Ends With 71 Years in Prison" (3.8M) - they would tap
THIS one. A plain label that only names the charge or the sentence ("PUNCHED A POLL WORKER", "GOT PROBATION") has no
hook - no irony, excuse, reaction, contradiction or question - and scores at most 6 however clear it is."""
STRANGER_VERSION = "stranger-2026-10-04-understood-and-picked"


def _options(c: dict) -> dict:
    """What a scroller meets for each slot: title, the big words, and what the picture shows."""
    b = c["B"]
    pic_b = ("two panels: the defendant as they walked in, then " + (b.get("after_detail") or "the consequence")
             if b.get("after_frame") else "the defendant alone, big, in a courtroom")
    return {"A": {"title": c["A"]["title"], "thumbnail_words": c["A"]["words"],
                  "picture": "the defendant and the judge side by side"},
            "B": {"title": b["title"], "thumbnail_words": f"{b['left_label']} {b['right_label']}", "picture": pic_b},
            "C": {"title": c["C"]["title"], "thumbnail_words": c["C"]["words"],
                  "picture": "close-up of the defendant, the courtroom behind in black and white, words in a red box"}}


_QUOTE = re.compile(r'[“"]([^”"]{3,})[”"]')


def _norm_words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split()


def unsaid_quotes(c: dict, transcript_words: list[str]) -> dict:
    """{slot: [quoted spans not said]} - a quote on a thumbnail or title must be in the hearing word for word
    (2026-10-04: the feed judge proposed "SHE SWUNG FIRST!" - wrong gender, never said - and the case-file writer
    nearly put Boyd's "it's self-defense" in the defendant's mouth)."""
    hay = " " + " ".join(transcript_words) + " "
    bad = {}
    for k in "ABC":
        texts = [str(c[k].get(x) or "") for x in ("title", "words", "left_label", "right_label")]
        miss = [q for t in texts for q in _QUOTE.findall(t) if " " + " ".join(_norm_words(q)) + " " not in hay]
        if miss:
            bad[k] = miss
    return bad


def stranger_check(out: Path, c: dict, critics=None, transcript: Path | None = None) -> dict:
    """Nathan's stranger test on A/B/C, before any image credits: Claude, then Grok cold, each slot keeps the
    lower score (locked_packaging's critic, the same one the Short cover gets). Saved in concepts.json per slot,
    under the words it judged: only a slot whose words changed is judged again (2026-10-01: the same A scored
    7 then 6 when it was re-judged beside a rewritten B). A pass is evidence, not the verdict (R65)."""
    import hashlib
    from boydclips import locked_packaging as lp
    options = _options(c)
    shas = {k: hashlib.sha256((lp.TITLE_VERSION + STRANGER_VERSION + json.dumps(v, sort_keys=True)).encode()).hexdigest()[:16]
            for k, v in options.items()}
    saved = c.get("stranger_check") or {}
    scores = {k: v for k, v in (saved.get("scores") or {}).items() if v.get("sha") == shas.get(k)}
    todo = [k for k in "ABC" if k not in scores]
    if todo:
        schema = {**STRANGER_SCHEMA, "properties": {k: STRANGER_SCHEMA["properties"][k] for k in todo},
                  "required": todo}
        answered = {k: set() for k in todo}
        for name, ask in (critics if critics is not None else _critics(schema)):
            for view in ("with title", "thumbnail alone"):
                shown = {k: (options[k] if view == "with title" else
                             {kk: vv for kk, vv in options[k].items() if kk != "title"}) for k in todo}
                try:
                    got = ask(lp.CLICK_PROMPT + STRANGER_NOTE + HOOK_NOTE + (THUMB_ALONE_NOTE if view == "thumbnail alone" else ""),
                              shown)
                except Exception as exc:  # noqa: BLE001 - one critic down: the other's scores stand, noted
                    print(f"stranger check: {name} unavailable ({type(exc).__name__}: {exc})")
                    continue
                for k in todo:
                    g = got.get(k) or {}
                    answered[k].add(view)
                    score = int(g.get("score", 0))
                    if k not in scores or score < scores[k]["score"]:
                        scores[k] = {"score": score, "about": str(g.get("about", "")),
                                     "reason": f"[{name}, {view}] {g.get('reason', '')}", "sha": shas[k]}
        if any(len(v) < 2 for v in answered.values()) and all(k in scores for k in todo):
            # a slot judged only with its title is not judged: the title can carry weak words
            raise RuntimeError("stranger check: the thumbnail-alone view got no answer")
        if any(k not in scores for k in todo):
            raise RuntimeError("stranger check: no critic answered")
    judge_first = [k for k in "ABC" if title_opens_with_judge(options[k]["title"])]
    # Nathan's title rule is 70 characters (2026-10-01 redo set 2: the case-file writer kept writing 83-86 for B/C
    # while this route only enforced YouTube's 100); an over-long title fails like a weak one and gets rewritten.
    too_long = [k for k in "ABC" if len(options[k]["title"]) > MAX_TITLE]
    # Words a phone can read: the birthday A "JUDGE CATCHES HER COCAINE DRUG TEST TRICK" (7 words) rendered as one
    # small line, unreadable at feed size (2026-10-01). Legibility only - what the words say stays free.
    too_wordy = [k for k in "ABC" if (max(len(str(c["B"].get(x) or "").split()) for x in ("left_label", "right_label"))
                                      > MAX_LABEL_WORDS if k == "B" else len(str(c[k]["words"]).split()) > MAX_WORDS[k])]
    # Nathan's verdict outranks the critic: a slot he rejected fails until its words change (2026-10-01, robbery C
    # "ROBBED DRUG DEALERS. JUDGE GAVE THEM $0" passed the critic at 7: "C is kinda weak it doesn't make sense")
    # editor_rejected: the same gate for the reviewer's verdict (R65 - only show what you would click), labelled
    # as the editor's so it is never passed off as Nathan's (2026-10-01: Perry C "MOM BANNED FROM WORKING WITH
    # KIDS" - a standard probation condition sold as the shocking fact)
    owner = {k: ("" if who == "owner_rejected" else "editor: ") + r["why"]
             for who in ("editor_rejected", "owner_rejected") for k, r in (c.get(who) or {}).items()
             if k in options and r.get("words") == options[k]["thumbnail_words"]}
    tpath, unsaid = transcript, {}
    quote_check = bool(tpath and Path(tpath).is_file())
    if quote_check:
        tw = _norm_words(" ".join(w["w"] for w in json.loads(Path(tpath).read_text(encoding="utf-8")).get("words", [])))
        unsaid = unsaid_quotes(c, tw)
    res = {"min": lp.CLICK_MIN, "scores": scores, "judge_first": judge_first, "too_long": too_long, "too_wordy": too_wordy, "owner_rejected": owner,
           "unsaid_quotes": unsaid, "quote_check_ran": quote_check,
           "failed": [k for k in "ABC" if scores[k]["score"] < lp.CLICK_MIN or k in judge_first or k in too_long
                      or k in too_wordy or k in owner or k in unsaid]}
    c["stranger_check"] = res
    (out / "concepts.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def _critics(schema: dict = STRANGER_SCHEMA) -> list:
    from boydclips.config import load_config
    from boydclips.llm import ClaudeCliBackend
    cfg = load_config()
    be = ClaudeCliBackend(model=str(cfg.get("analysis.model")), timeout_s=600)
    critics = [("claude", lambda prompt, opts: be.complete(
        prompt, json.dumps(opts, ensure_ascii=False, indent=1), schema, "package_stranger_check"))]
    if cfg.get("analysis.grok_critic") is True:
        from boydclips import grok
        critics.append(("grok", lambda prompt, opts: grok.click_check(prompt, schema, opts)))
    return critics


def _rewrite(review: Path, failed: list[str], res: dict) -> None:
    """One rewrite of the failed slots by the case-file writer, told what the stranger thought it was."""
    out = _package_dir(review)
    c_now = json.loads((out / "concepts.json").read_text(encoding="utf-8"))
    why = NL.join(f"  {k}: the stranger thought it was \"{res['scores'][k]['about']}\" and scored it "
                  f"{res['scores'][k]['score']}/10 - {res['scores'][k]['reason']}"
                  + (" | the title opens with Judge Boyd" if k in res.get("judge_first", []) else "")
                  + (f" | the title is {len(_options(json.loads((out / 'concepts.json').read_text(encoding='utf-8')))[k]['title'])}"
                     f" characters, over {MAX_TITLE}: shorten ONLY the title, keep the words"
                     if k in res.get("too_long", []) else "")
                  + (f" | the thumbnail has too many words to read on a phone (A at most {MAX_WORDS['A']}, C {MAX_WORDS['C']}, each B label"
                     f" {MAX_LABEL_WORDS}): fewer, bigger words that still say what happened"
                     if k in res.get("too_wordy", []) else "")
                  + (f" | THE OWNER REJECTED IT: {res['owner_rejected'][k]}" if k in res.get("owner_rejected", {}) else "")
                  + (f" | these quotes were never said in the hearing: {res['unsaid_quotes'][k]}" if k in res.get("unsaid_quotes", {}) else "")
                  + (f" | FEED TEST: lost to the viral videos (ranked {fn['rank']} of 6); the viewer read it as "
                     f"\"{fn['about']}\" and said: {fn['fix']} - use the idea only if it is TRUE to the hearing"
                     if (fn := (c_now.get("feed_notes") or {}).get(k)) else "")
                  for k in failed)
    prompt = f"""The thumbnail concepts in {out / 'concepts.json'} failed the stranger test for {', '.join(failed)}:
{why}
Read {out / 'CASE_FILE.md'} and rewrite ONLY those slots in concepts.json - the words (or B's labels) and the title,
and the frame only if the new words need a different real moment ({FRAME}). Keep each slot's angle and every other
key as it is, including "stranger_check" and "feed_notes". Do NOT generate images, edit code or post anything.
Each slot is its own BET and must stay that bet: A the quote moment (the line people would quote back, both faces
reacting), B the irony / contrast, C the curiosity. The words must BOTH tell a stranger what happened AND hook them
over viral crime videos - never fall back to a plain label of the charge or sentence.
{AUDIENCE_EVIDENCE}
TRUTH: every word true to the hearing. Text in quotation marks must be what was said, word for word, by the person
it is pinned on - check the transcript. A claim the defendant makes is attributed ("SAYS ...", "TELLS JUDGE ...");
a fact he disputes or that only a police report states is never written as fact. Never invent a quote.
{WORDS_RULES}
{TITLE_LEAD}
No defendant names; censor profanity; titles at most 70 characters."""
    cmd = ["claude", "-p", prompt, "--allowedTools", "Bash Read Write Edit Glob Grep", "--output-format", "text"]
    print(f"stranger test failed for {', '.join(failed)}: rewriting (headless Claude)")
    res_run = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=1800)
    (out / "rewrite_run.log").write_text((res_run.stdout or "") + NL + (res_run.stderr or ""), encoding="utf-8")


def _transcript_of(review: Path) -> Path | None:
    """The hearing transcript for the quote check; None when the case record has none (the check then
    reports itself not run in stranger_check's result)."""
    try:
        return Path(_load(review)["transcript"])
    except (OSError, KeyError, ValueError, SystemExit):
        return None


def vet(review: Path, want: str = "ABC", critics=None, rounds: int = 2) -> dict:
    """The stranger test with up to `rounds` rewrites. Returns the final check; its "failed" slots are held."""
    out = _package_dir(review)

    def check() -> dict:
        return stranger_check(out, _guard(json.loads((out / "concepts.json").read_text(encoding="utf-8")), review),
                              critics, transcript=_transcript_of(review))

    res = check()
    for _ in range(rounds):
        failed = [k for k in res["failed"] if k in want]
        if not failed:
            break
        _rewrite(review, failed, res)
        res = check()
    for k in "ABC":
        s = res["scores"][k]
        print(f"stranger {k}: {s['score']}/10 {'HELD' if k in res['failed'] else 'ok'} - thinks: {s['about']}")
    return res


def prepare(review: Path) -> dict:
    info, out = _load(review), _package_dir(review)
    c = _guard(json.loads((out / "concepts.json").read_text(encoding="utf-8")), review)
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    specs = {"A_defendant": c["A"]["defendant_frame"], "A_boyd": c["A"]["boyd_frame"],
             "B_before": c["B"]["before_frame"], "B_after": c["B"].get("after_frame"), "C": c["C"]["frame"]}
    frames = {k: str(_frame(info["section"], info["offset"], v, fdir / f"{k}.png", info.get("video", "")))
              for k, v in specs.items() if v}
    # pipeline + readiness read one headline pair; A is it
    c["title"], c["thumb_text"] = c["A"]["title"], c["A"]["words"]
    plan = {"concepts": c, "frames": frames, "section": info["section"], "slots": slots(c)}
    (out / "PLAN.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    for k, s in slots(c).items():
        print(f"{k} {c[k]['angle']:14s} {s['thumb_text']}  |  {s['title']}")
    print(f"frames -> {fdir}\nLook at the frames. Would a stranger click each pair? (R65) Then: generate --approve --only A")
    return plan


KEEP = ("Keep every real person's exact likeness, age, skin, hair, clothing and REAL expression as in the frames - "
        "never redraw, beautify or change an expression, never invent props or events. Crisp, natural colour. "
        "No Zoom labels, borders or logos. Keep the bottom-right corner clear.")
HEAD = ("Use case: compositing / identity-preserve. One finished YouTube long-form thumbnail, exact 16:9 landscape. "
        "The inputs are real stills from a Zoom-streamed court hearing (Judge Stephanie Boyd, 187th District Court) "
        "and the ONLY source of people, faces, clothing and objects. Judge Boyd is on Zoom from her own chambers - "
        "never place her in the courtroom. " + FACE_BRIEF)


def _briefs(c: dict, frames: dict) -> dict:
    who = f"The defendant is: {c['defendant']}. Never put counsel, deputies or anyone else in their place."
    a = c["A"]
    words, hi = a["words"], a.get("highlight") or a["words"].split()[-1]
    white = words[: len(words) - len(hi)].strip()
    quote = bool(a.get("quote"))
    q = (f" Curly quotation marks around the line ({LQ} before the first word, {RQ} after the last, same colours "
         f"as the words next to them).") if quote else " No quotation marks."
    brief_a = (f"{HEAD} Input 3 is the WINNER style reference: copy its framing, colour grade and typography, never its "
               f"people or words.{NL}{who}{NL}Two people, both big, heads level. LEFT: the defendant from input 1, "
               f"chest-up - {a.get('defendant_look', 'their real expression')}, exactly as in the frame. RIGHT: Judge "
               f"Boyd from input 2 - {a.get('boyd_look', 'mid-sentence')}, exactly as in the frame. Real backgrounds "
               f"softly blurred.{NL}TYPOGRAPHY like the winner: ONE line of tall condensed ultra-heavy sans-serif "
               f"(Anton style), all caps, 13-16% of the height, 85-92% of the width, lower band, never over a face; "
               f"white {white}, bright yellow {hi}; thick black outline, soft shadow.{q} Exact words: {words}. No "
               f"other words, no period.{NL}{KEEP}")
    b = c["B"]
    if frames.get("B_after"):
        brief_b = (f"{HEAD}{NL}{who}{NL}STYLE: before/after split, two vertical panels side by side with a thin "
                   f"white divider. LEFT panel from input 1: the defendant as they walked in, chest-up, big. RIGHT "
                   f"panel from input 2: the consequence on camera - {b.get('after_detail', '')} - kept exactly as in "
                   f"the frame (show cuffs only if they are visible there). Each panel gets one short label on a solid "
                   f"strip at the bottom, heavy condensed all-caps sans-serif: LEFT '{b['left_label']}' white on "
                   f"black, RIGHT '{b['right_label']}' white on red, each label fitting its panel with margins. Exact "
                   f"words: only those two labels, no punctuation.{NL}{KEEP}")
        b_inputs = [frames["B_before"], frames["B_after"]]
    else:
        brief_b = (f"{HEAD} Input 2 is the WINNER style reference for colour and typography only.{NL}{who}{NL}ONE "
                   f"person only: the defendant from input 1, big, centred, chest-up, real courtroom softly blurred. "
                   f"Two lines of Anton-style caps in the lower band: line 1 white '{b['left_label']}', line 2 yellow "
                   f"'{b['right_label']}'. Exact words only those.{NL}{KEEP}")
        b_inputs = [frames["B_before"], str(WINNER)]
    cc = c["C"]
    brief_c = (f"{HEAD}{NL}{who}{NL}STYLE: stark close-up. The defendant from input 1 - {cc.get('look', 'real expression')} "
               f"- face and shoulders filling the RIGHT 55% in natural colour; the rest is the real courtroom darkened "
               f"and desaturated almost to black-and-white, background faces soft and dark. Text top-left in a SOLID "
               f"bright-red rectangle, white heavy rounded sans-serif (Montserrat Black), 2 lines, tilted -3 degrees. "
               f"Exact words: {cc['words']}. No other words, no punctuation.{NL}{KEEP}")
    return {
        "A": ([frames["A_defendant"], frames["A_boyd"], str(WINNER)], brief_a, f"{LQ}{words}{RQ}" if quote else words),
        "B": (b_inputs, brief_b, f"{b['left_label']} / {b['right_label']}"),
        "C": ([frames["C"]], brief_c, cc["words"]),
    }


def _facecheck(out: Path, plan: dict) -> None:
    """FACECHECK.jpg: each generated image next to the real frames it came from, for the
    identity check (a generated face must still be that person)."""
    from PIL import Image
    src = {"A": ["A_defendant", "A_boyd"], "B": ["B_before", "B_after"], "C": ["C"]}
    rows = []
    for k in "ABC":
        if not (out / f"{k}.jpg").is_file():
            continue
        tiles = [Image.open(plan["frames"][f]).convert("RGB") for f in src[k] if plan["frames"].get(f)]
        tiles = [t.resize((int(t.width * 360 / t.height), 360)) for t in tiles]
        gen = Image.open(out / f"{k}.jpg").convert("RGB").resize((640, 360))
        w = sum(t.width for t in tiles) + 660
        row = Image.new("RGB", (w, 370), "black")
        x = 0
        for t in tiles:
            row.paste(t, (x, 5)); x += t.width + 5
        row.paste(gen, (x + 15, 5))
        rows.append(row)
    if rows:
        sheet = Image.new("RGB", (max(r.width for r in rows), 370 * len(rows)), "black")
        for i, r in enumerate(rows):
            sheet.paste(r, (0, i * 370))
        sheet.save(out / "FACECHECK.jpg", quality=88)


def generate(review: Path, only: list[str], _retry: bool = False) -> None:
    from boydclips import cover_gen
    out = _package_dir(review)
    # the stranger test before any credits; a rewrite may change words or frames, so the plan is re-made
    want = only or list("ABC")
    held = [k for k in vet(review, "".join(want))["failed"] if k in want]
    # a held slot no longer stops the others (2026-10-04: one held A blocked B and C that passed)
    if held:
        print(f"HELD {', '.join(held)}: failed the stranger test after a rewrite - see {out / 'concepts.json'} "
              f"(stranger_check); fix the words, then generate those again")
    only = [k for k in want if k not in held]
    if not only:
        raise SystemExit(f"HELD {', '.join(held)}: nothing passed the stranger test")
    plan = prepare(review)
    runner = cover_gen.make_runner(cover_gen.configured_settings())
    sources = {"A": ["A_defendant", "A_boyd"], "B": ["B_before", "B_after"], "C": ["C"]}
    gate_log = out / "FACE_GATE.json"
    gates = json.loads(gate_log.read_text(encoding="utf-8")) if gate_log.is_file() else {}
    for slot, (inputs, brief, text) in _briefs(plan["concepts"], plan["frames"]).items():
        if only and slot not in only:
            continue
        # every real face checked against its real frame; a failed image is made again, then held (face_gate)
        for attempt in range(1, FACE_TRIES + 1):
            job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief=brief, text=text,
                                inputs=[("style_ref" if Path(p) == WINNER else "source_frame", Path(p)) for p in inputs],
                                out_name=f"{slot}.png")
            res = runner.generate(job, out / "work" / f"{slot}_{attempt}")
            trial = out / f"{slot}.try{attempt}.jpg"
            cover_gen.normalize(Path(res["file"]), trial, cover_gen.LANDSCAPE)
            verdict = face_gate.check(trial, [Path(plan["frames"][f]) for f in sources[slot] if plan["frames"].get(f)])
            gates.setdefault(slot, []).append({"attempt": attempt, "file": trial.name, **verdict})
            gate_log.write_text(json.dumps(gates, indent=1, ensure_ascii=False), encoding="utf-8")
            if verdict["ok"]:
                trial.replace(out / f"{slot}.jpg")
                print(slot, "->", out / f"{slot}.jpg", f"faces real (try {attempt})")
                break
            print(f"{slot} try {attempt}: face not natural - {verdict['why']}")
        else:
            (out / f"{slot}.jpg").unlink(missing_ok=True)
            print(f"HELD {slot}: no try kept real, natural faces ({FACE_TRIES} images) - see {gate_log}")
    (out / "TITLE.txt").write_text(plan["concepts"]["A"]["title"] + NL, encoding="utf-8")
    (out / "TITLES.json").write_text(json.dumps(plan["slots"], indent=1), encoding="utf-8")
    _facecheck(out, plan)
    # Nathan 2026-10-04: "how are we going to make them choose OUR video over everyone else's EVERYTIME".
    # Each image in a phone feed among the giant crime channels' hits; a loss is remade before anyone sees it.
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import feed_check
        made = "".join(k for k in "ABC" if (not only or k in only) and (out / f"{k}.jpg").is_file())
        results = feed_check.check_package(out, made)
        print(feed_check.report({k: results[k] for k in made if k in results}))
    except Exception as exc:                       # noqa: BLE001 - the images stand; say the check did not run
        print(f"FEED CHECK DID NOT RUN: {exc}")
        return
    lost = [k for k in made if not results.get(k, {}).get("won")]
    if lost and not _retry:
        _feed_retry(review, out, lost, results)
    print(f"Judge each at full size and 168px, and read {out / 'FACECHECK.jpg'} before showing anyone (R65).")


def _feed_retry(review: Path, out: Path, lost: list[str], results: dict) -> None:
    """One remake of each slot that lost the feed test, rewritten with the feed viewer's notes; the better-ranked
    version is kept with its own title and words (Nathan 2026-10-04: "how are we going to make them choose OUR
    video over everyone else's EVERYTIME"). A rewrite that fails the stranger or truth check keeps the first one."""
    import shutil
    c = json.loads((out / "concepts.json").read_text(encoding="utf-8"))
    first = {k: {"concept": json.loads(json.dumps(c[k])), "feed": results[k]} for k in lost}
    for k in lost:
        shutil.copyfile(out / f"{k}.jpg", out / f"{k}.v1.jpg")
        if (out / f"FEED_{k}.jpg").is_file():
            shutil.copyfile(out / f"FEED_{k}.jpg", out / f"FEED_{k}.v1.jpg")
    c["feed_notes"] = {k: {"rank": results[k].get("ours_rank"), "about": results[k].get("ours_about", ""),
                           "fix": results[k].get("fix", "")} for k in lost}
    (out / "concepts.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"feed test lost for {', '.join(lost)}: rewriting with the feed notes, one remake each")
    _rewrite(review, lost, c.get("stranger_check") or {"scores": {k: {"about": "", "score": 0, "reason": ""} for k in lost}})
    try:
        generate(review, lost, _retry=True)
    except SystemExit as exc:
        print(f"remake held ({exc}); keeping the first version of {', '.join(lost)}")
    now = json.loads((out / "FEED_CHECK.json").read_text(encoding="utf-8"))
    c = json.loads((out / "concepts.json").read_text(encoding="utf-8"))
    for k in lost:
        new, old = now.get(k, {}), first[k]["feed"]
        remade = new.get("ours_rank") is not None and (out / f"{k}.jpg").stat().st_mtime > (out / f"{k}.v1.jpg").stat().st_mtime
        if remade and int(new["ours_rank"]) <= int(old.get("ours_rank") or 99):
            print(f"{k}: remake kept (feed rank {old.get('ours_rank')} -> {new['ours_rank']})")
            continue
        shutil.copyfile(out / f"{k}.v1.jpg", out / f"{k}.jpg")
        if (out / f"FEED_{k}.v1.jpg").is_file():
            shutil.copyfile(out / f"FEED_{k}.v1.jpg", out / f"FEED_{k}.jpg")
        c[k] = first[k]["concept"]
        now[k] = old
        print(f"{k}: first version kept (feed rank {old.get('ours_rank')}; remake {new.get('ours_rank', 'not made')})")
    (out / "concepts.json").write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "FEED_CHECK.json").write_text(json.dumps(now, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "TITLES.json").write_text(json.dumps(slots(c), indent=1), encoding="utf-8")
    (out / "TITLE.txt").write_text(c["A"]["title"] + NL, encoding="utf-8")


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
