"""thumbgen - thumbnail candidates for a Boyd Clips case, built by an image model from real frames.

    python thumbgen/make.py PERKINS                 # 3 candidates (A,B,C), identity-checked, contact sheet
    python thumbgen/make.py PERKINS --variants A,C  # subset
    python thumbgen/make.py PERKINS --t 5750 --t2 8160 --headline "WELL, LET'S GOOGLE."

What it does, in order:
  1. prep     - pull one native frame at the hook moment (and a second, independent frame),
                crop the two Zoom tiles, work out which tile is Judge Boyd (ArcFace vs her library).
                No grading, no upscaling, no matting.
  2. generate - run 3 Codex image_gen jobs in parallel, each a different approach, all fed the
                same real crops + the real frame + the verified headline.
  3. check    - ArcFace identity of every face in every candidate against the independent frame.
  4. sheet    - contact sheet at 320x180 and 168x94.
Nathan picks. Nothing here decides taste.
"""
import argparse, json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path("D:/Boyd Clips/thumbwork")
BOYD_LIB = ROOT / "assets/harvest/reactions/boyd"
PY = sys.executable

# ---------------------------------------------------------------- prompts
COMMON_IDENTITY = (
    "Attached: Image 1 = the DEFENDANT, a raw low-resolution crop from the court video - identity "
    "reference, this exact person. Image 2 = JUDGE STEPHANIE BOYD, raw crop - identity reference, "
    "this exact woman: rectangular clear-frame glasses, dark bob, black robe. Image 3 = the real "
    "video frame at the key moment, for the actual room and their true expressions. "
    "Both people must be the SAME PEOPLE as images 1 and 2 - reconstruct them faithfully and "
    "sharply from the low-res source: same features, skin tone, hair, glasses, clothing, and the "
    "expressions they actually have in image 3. Do not invent a new expression, do not beautify."
)
# BOYD_EDITORIAL_V2 PART 10 — what the builder is told about the STORY, and
# how it should pick and compose the people. Filled per case from
# cases.json[<CASE>]["editorial"] or the CLI; never a fixed style.
def editorial_brief(angle: str, moment: str, title: str, quote: str, dominant: str, why: str) -> str:
    if not any([angle, moment, title, quote, dominant, why]):
        return ""
    lines = ["EDITORIAL BRIEF (the thumbnail must serve this, and only this):"]
    if angle:    lines.append(f"- STORY ANGLE: {angle}")
    if moment:   lines.append(f"- MONEY MOMENT: {moment}")
    if title:    lines.append(f"- FINAL TITLE (do not repeat its words on the image): {title}")
    if quote:    lines.append(f"- VERIFIED THUMBNAIL QUOTE (the only text allowed, verbatim): {quote}")
    if dominant: lines.append(f"- WHO SHOULD VISUALLY DOMINATE: {dominant}")
    if why:      lines.append(f"- WHY: {why}")
    lines.append(
        "Image selection priority: (1) the person or people in the money moment, (2) a readable "
        "facial expression, (3) an interaction that reflects the story angle, (4) Judge Boyd's "
        "expression only when it is genuinely part of the story, (5) the defendant's expression only "
        "when it is, (6) a clean unobscured face, (7) a cleaner nearby frame over a weak one. "
        "Do not pick a frame because a mouth happens to be open. Do not manufacture an expression "
        "the source does not show. Do not make Judge Boyd look furious unless she was. Match the "
        "visual energy to the actual hearing: disbelief, seriousness, frustration, confusion, "
        "empathy, sternness, surprise or amusement — whichever the money moment actually carries."
    )
    return "\n".join(lines) + "\n\n"


COMMON_LOOK = (
    "Photographic, sharp, natural skin with normal highlights - not pale, not blue, not airbrushed, "
    "not plastic. Clean natural edges, no outline, no glow. Background = the real room from the "
    "frame, softly blurred, slightly darkened so the faces are the brightest thing. "
    "No arrows, circles, logos, extra people, weapons, or any words other than the headline. "
    "Must read instantly at phone size."
)
VARIANTS = {
    # A: top band headline, both people below it. Safest text placement.
    "A": lambda hl, story, brief="": (
        f"{COMMON_IDENTITY}\n\n{brief}Make a finished 16:9 (1664x936) professional YouTube thumbnail.\n\n"
        f"Verified story: {story} Invent nothing else.\n\n"
        "Layout, strict: a headline band across the TOP holding the text; both people BELOW it, "
        "chest-up, large, heads never rising into the band, text never touching hair, face or "
        "clothing. Defendant on the LEFT, Judge Boyd on the RIGHT.\n"
        f"Text, verbatim, nothing else: \"{hl}\" - huge bold condensed sans-serif, bright yellow with "
        f"a thin dark edge, one line in the top band.\n\n{COMMON_LOOK}"
    ),
    # B: headline in the gap between the two faces, faces as large as possible.
    "B": lambda hl, story, brief="": (
        f"{COMMON_IDENTITY}\n\n{brief}Make a finished 16:9 (1664x936) professional YouTube thumbnail, "
        "editorial and cinematic.\n\n"
        f"Verified story: {story} Invent nothing else.\n\n"
        "Layout: defendant tight chest-up on the LEFT, Judge Boyd tight chest-up on the RIGHT, both "
        "as large as the frame allows, a clear vertical gap between them. Warm rim light on both so "
        "they separate from the darker room.\n"
        f"Text, verbatim, nothing else: \"{hl}\" stacked in the central gap in very large bold "
        "condensed sans-serif, bright yellow, touching neither person.\n\n"
        f"{COMMON_LOOK}"
    ),
    # C: edit the real frame itself - keeps the true pixels as the starting point.
    "C": lambda hl, story, brief="": (
        "Use the built-in image_gen tool in EDIT mode on Image 3 (the real frame).\n\n"
        f"{COMMON_IDENTITY}\n\n{brief}"
        "Image 3 is a two-tile court video call: the defendant in one tile (the larger person "
        "beside them in a suit is their ATTORNEY - remove the attorney), Judge Boyd in the other.\n"
        "Turn it into a finished 16:9 (1664x936) professional YouTube thumbnail: remove letterbox, "
        "tile borders, on-screen labels and the Zoom logo; enlarge the defendant (LEFT) and Judge "
        "Boyd (RIGHT) to chest-up, each about a third of the frame, keeping their exact faces and "
        "expressions from the frame.\n"
        f"Verified story: {story} Invent nothing else.\n"
        f"Add the headline \"{hl}\" verbatim in a band across the TOP: huge bold condensed "
        "sans-serif, bright yellow with a thin dark edge, touching neither person.\n\n"
        f"{COMMON_LOOK}"
    ),
}
TAIL = ("\n\nThen copy the generated PNG to ./out.png in the current directory with one shell "
        "command. Final reply: only \"out.png\".")

# ---------------------------------------------------------------- helpers
def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)

def ffmpeg_frame(video, t, out):
    r = run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(out)])
    if r.returncode or not Path(out).exists():
        sys.exit(f"ffmpeg failed at t={t}: {r.stderr}")

def tile_crops(frame_png, out_dir, tag):
    """Left and right Zoom tiles of the court's 2-up stream, as raw rectangles."""
    from PIL import Image
    im = Image.open(frame_png); W, H = im.size
    y0, y1 = int(H * 0.24), int(H * 0.78)
    left = im.crop((0, y0, int(W * 0.30), y1))          # defendant stands at the left mic
    right = im.crop((int(W * 0.70), y0, W, y1))
    lp, rp = out_dir / f"{tag}_left.png", out_dir / f"{tag}_right.png"
    left.save(lp); right.save(rp)
    return lp, rp

def arcface_side(lp, rp):
    """Which tile is Judge Boyd? Compare each against her approved library. Returns 'left'/'right'."""
    sys.path.insert(0, str(ROOT / "thumbgen"))
    import idcheck, numpy as np
    lib = []
    for p in sorted(BOYD_LIB.glob("*approved.png")):
        _, fs = idcheck.faces_with_embeddings(str(p))
        if fs: lib.append(fs[0]["emb"])
    if not lib:
        return "right"  # court default: Judge Boyd tile on the right
    lib = np.mean(lib, axis=0); lib /= np.linalg.norm(lib)
    def score(p):
        _, fs = idcheck.faces_with_embeddings(str(p))
        return max((float(lib @ f["emb"]) for f in fs), default=-1)
    sl, sr = score(lp), score(rp)
    print(f"  boyd-side: left={sl:.3f} right={sr:.3f}")
    return "left" if sl > sr else "right"

def quoted_phrases_in_transcript(headline, transcript_json):
    """Every "quoted" phrase in the headline must occur in the word transcript. Returns misses."""
    if not transcript_json or not Path(transcript_json).exists():
        return ["(no transcript on disk - quote NOT verified)"]
    words = json.load(open(transcript_json, encoding="utf-8"))["words"]
    text = " ".join(re.sub(r"^>>\s*", "", w["w"]) for w in words)
    norm = lambda s: re.sub(r"[^a-z0-9 ]+", "", s.lower().replace("’", "'"))
    text_n = norm(text)
    return [q for q in re.findall(r'"([^"]+)"', headline) if norm(q) not in text_n]

def codex_job(name, prompt, images, workdir, results):
    workdir.mkdir(parents=True, exist_ok=True)
    cmd = [shutil.which("codex") or shutil.which("codex.cmd") or "codex", "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", "--ephemeral"]
    for im in images:
        cmd += ["-i", str(im)]
    cmd += ["-"]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, input=prompt + TAIL, capture_output=True, text=True, cwd=str(workdir), timeout=900)
        ok = (workdir / "out.png").exists()
        err = (r.stderr or "") + (r.stdout or "")
        m = re.search(r"usage limit.*?(try again at [^\n.]+)", err, re.S)
        tail = ("USAGE LIMIT - " + m.group(1)) if m else err.strip()[-300:]
        (workdir / "codex.log").write_text(err, encoding="utf-8")
        results[name] = {"ok": ok, "secs": round(time.time() - t0), "tail": tail}
    except subprocess.TimeoutExpired:
        results[name] = {"ok": False, "secs": 900, "tail": "TIMEOUT"}
    except Exception as e:
        results[name] = {"ok": False, "secs": round(time.time() - t0), "tail": f"SPAWN ERROR {e}"}

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--variants", default="A,B,C")
    ap.add_argument("--t", type=float, help="hook moment (stream seconds); default judge_t from cases.json")
    ap.add_argument("--t2", type=float, help="independent second frame for the identity check; default plate_t")
    ap.add_argument("--headline", help="text on the thumbnail; default white+yellow from cases.json")
    ap.add_argument("--story", help="one verified sentence for the model; default from cases.json note")
    ap.add_argument("--angle", help="STORY ANGLE (BOYD_EDITORIAL_V2); default cases.json editorial.story_angle")
    ap.add_argument("--moment", help="MONEY MOMENT; default cases.json editorial.money_moment")
    ap.add_argument("--title", help="the final title, so the image does not repeat it")
    ap.add_argument("--quote", help="the VERIFIED thumbnail quote (overrides --headline as the on-image text)")
    ap.add_argument("--dominant", help="who should visually dominate, e.g. 'the defendant, mid-explanation'")
    ap.add_argument("--why", help="one line on why that person/expression serves the story")
    ap.add_argument("--run", default=time.strftime("%m%d-%H%M"))
    a = ap.parse_args()

    cases = json.load(open(ROOT / "config/cases.json", encoding="utf-8"))
    c = cases[a.case]
    video = ROOT / c["video"]; off = float(c.get("offset", 0))
    t = a.t if a.t is not None else float(c["judge_t"])
    t2 = a.t2 if a.t2 is not None else float(c.get("plate_t") or t + 60)
    ed = c.get("editorial") or {}
    headline = a.quote or a.headline or f"{c.get('white','').strip()} {c.get('yellow','').strip()}".strip()
    story = a.story or c.get("story") or ed.get("story_angle") or ""
    brief = editorial_brief(a.angle or ed.get("story_angle", ""), a.moment or ed.get("money_moment", ""),
                            a.title or ed.get("final_title", ""), a.quote or ed.get("thumbnail_quote", ""),
                            a.dominant or ed.get("dominant", ""), a.why or ed.get("why", ""))
    if brief:
        print("[editorial] brief attached: " + "; ".join(l[2:] for l in brief.splitlines()[1:] if l.startswith("- "))[:300])
    out = MEDIA / f"{a.case}_GEN" / a.run
    refs = out / "refs"; refs.mkdir(parents=True, exist_ok=True)

    print(f"[prep] {a.case}  video={video.name}  t={t}  t2={t2}")
    f1, f2 = refs / "frame_hook.png", refs / "frame_indep.png"
    ffmpeg_frame(video, t - off, f1); ffmpeg_frame(video, t2 - off, f2)
    l1, r1 = tile_crops(f1, refs, "hook"); l2, r2 = tile_crops(f2, refs, "indep")
    side = arcface_side(l1, r1)
    judge_ref, def_ref = (l1, r1) if side == "left" else (r1, l1)
    judge_ind, def_ind = (l2, r2) if side == "left" else (r2, l2)
    print(f"  Judge Boyd is on the {side}; defendant ref={def_ref.name} judge ref={judge_ref.name}")

    tr = ROOT / c["transcript"] if c.get("transcript") else None
    misses = quoted_phrases_in_transcript(f'"{headline}"', tr)
    print(f"[text] headline: {headline}  -> {'VERBATIM in transcript' if not misses else 'NOT a verbatim quote (fine if it is a description, not a quote)'}")
    if story == "":
        print("  WARNING no --story given and cases.json has none; the model gets only the headline")

    variants = [v.strip() for v in a.variants.split(",") if v.strip()]
    print(f"[generate] {variants} in parallel ...")
    results, threads = {}, []
    for v in variants:
        prompt = VARIANTS[v](headline, story, brief)
        (out / v).mkdir(parents=True, exist_ok=True)
        (out / v / "prompt.txt").write_text(prompt, encoding="utf-8")
        th = threading.Thread(target=codex_job, args=(v, prompt, [def_ref, judge_ref, f1], out / v, results))
        th.start(); threads.append(th)
    for th in threads: th.join()
    for v in variants:
        r = results.get(v, {"ok": False, "secs": 0, "tail": "no result"})
        print(f"  {v}: {'ok' if r['ok'] else 'FAILED ' + r['tail'][-120:]} {r['secs']}s")

    print("[check] identity vs the independent frame (same person, different moment):")
    good = []
    for v in variants:
        p = out / v / "out.png"
        if not p.exists(): continue
        r = run([PY, str(ROOT / "thumbgen/idcheck.py"), str(p), "--ref", f"defendant={def_ind}", "--ref", f"judge={judge_ind}"])
        lines = [l for l in r.stdout.splitlines() if l.startswith("  face") or l.startswith("baseline")]
        print(f"  {v}:"); [print("   " + l) for l in lines]
        good.append(f"{v}={p}")
    if good:
        sheet = out / "sheet.jpg"
        run([PY, str(ROOT / "thumbgen/sheet.py"), str(sheet)] + good)
        print(f"[sheet] {sheet}")
    print(f"[done] {out}")

if __name__ == "__main__":
    main()
