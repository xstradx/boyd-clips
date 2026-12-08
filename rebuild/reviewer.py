"""The stranger-test reviewer (JUDGE_PROMPT.md). It WATCHES and LISTENS: phone-size frames of the actual render
(dense in the first seconds) plus what the file's own audio says, with loud jolts, crosstalk-like bursts and silences
marked. Advisory only: logged next to the video, never blocks alone. At most one fix round (see nightly/build)."""
from __future__ import annotations
import json, shutil
from pathlib import Path
import lib


def sheets(final: Path, mode: str, out: Path) -> list[Path]:
    """Contact sheets of the render at PHONE size (Short 360x640, long-form 640x360), timestamps burned in yellow."""
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    dur = lib.probe(final)["duration"]
    if mode == "short":
        times = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0] + [t for t in range(4, int(dur), 2)] + [max(0, dur - 0.5)]
        fw, fh, cols = 360, 640, 6
    else:
        times = [0.0, 0.5, 1.0, 2.0, 3.0] + list(range(5, 61, 4)) + list(range(70, int(dur), 20)) + [max(0, dur - 0.5)]
        fw, fh, cols = 640, 360, 4
    font = ImageFont.truetype(str(lib.FONTS / "Barlow-ExtraBold.ttf"), 30)
    frames = []
    for t in times:
        img = lib.frame_at(final, t)
        if img is None:
            continue
        import cv2
        img = cv2.resize(img, (fw, fh), interpolation=cv2.INTER_AREA)
        pil = Image.fromarray(img[:, :, ::-1])
        d = ImageDraw.Draw(pil)
        d.text((8, 6), f"{int(t // 60)}:{t % 60:04.1f}", font=font, fill=(255, 230, 0), stroke_width=3, stroke_fill=(0, 0, 0))
        frames.append(pil)
    per = cols * (2 if mode == "short" else 4)
    paths = []
    for k in range(0, len(frames), per):
        grp = frames[k:k + per]
        rows = (len(grp) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * fw, rows * fh), (0, 0, 0))
        for i, f in enumerate(grp):
            sheet.paste(f, ((i % cols) * fw, (i // cols) * fh))
        p = out / f"sheet_{k // per + 1}.jpg"
        sheet.save(p, quality=85)
        paths.append(p)
    return paths


def hearing(final: Path, gdir: Path) -> str:
    """What a listener hears: timed words grouped in lines, with loudness marks (jolts, raised voices, silences)."""
    import numpy as np
    import soundfile as sf
    words = lib.asr(final, gdir)["words"]
    wav = gdir / "rev.wav"
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-ac", "1", "-ar", "16000", str(wav)])
    x, sr = sf.read(str(wav), dtype="float32")
    win = int(0.25 * sr)
    db = np.array([20 * np.log10(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2)) + 1e-9) for i in range(len(x) // win)])
    med = float(np.median(db[db > -60])) if (db > -60).any() else -30
    lines, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > 0.6 or len(cur) >= 12):
            lines.append(cur); cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    out, last_end = [], 0.0
    for ln in lines:
        a, b = ln[0]["start"], ln[-1]["end"]
        if a - last_end >= 1.2:
            out.append(f"[{last_end:6.1f}-{a:6.1f}] (no one speaks, {a - last_end:.1f} s)")
        seg = db[int(a / 0.25):max(int(a / 0.25) + 1, int(b / 0.25))]
        peak = float(seg.max() - med) if len(seg) else 0
        mark = " (LOUD, raised voice)" if peak >= 8 else (" (louder)" if peak >= 5 else (" (quiet, hard to hear)" if peak < -6 else ""))
        out.append(f"[{a:6.1f}-{b:6.1f}]{mark} " + " ".join(w["word"] for w in ln))
        last_end = b
    return "\n".join(out)


PROMPT = """{judge}

This time you judge ONE finished {kind} ({dur:.0f} s), the actual render, the way a phone viewer gets it.
- LOOK: Read the contact sheets in this folder: {sheets}. They are the real video at phone size; the yellow number is the
  second. The first sheet is dense around 0:00-0:03 on purpose.
- LISTEN: below is what the video's own audio says, timed, with loudness marks a listener would feel (LOUD = raised
  voice / jolt; long silences are listed). Treat it as what you hear.
{hearing}

{facts}
Title it would go out with: {title}

Answer in the order of the stranger test (quote words, name seconds), then ONE JSON object:
{{"HOOK":0-2,"WHO":0-2,"CLASH":0-2,"PAYOFF":0-2,"READABLE":0-2,"total":0-10,"friend_sentence":"...",
 "verdict":"SHIP" or "NOT YET",
 "fixes":[{{"at_s":0,"problem":"...","fix":"a concrete edit: cut X, start at Y, move the caption off Z"}}],   // at most 3, only real ones
 "seen_and_heard":"one line on what the picture and sound add (or fail to)"}}
"""


def review(final: Path, mode: str, title: str, work: Path, tag="review", facts: str = "") -> dict:
    d = work / f"_{tag}_{mode}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    sh = sheets(final, mode, d)
    hear = hearing(final, work / "_gates")
    (d / "hearing.txt").write_text(hear, encoding="utf-8")
    judge = (lib.PROMPTS / "JUDGE_PROMPT.md").read_text(encoding="utf-8")
    prompt = PROMPT.format(judge=judge, kind="YouTube Short (9:16)" if mode == "short" else "YouTube long-form (16:9)",
                           dur=lib.probe(final)["duration"], sheets=", ".join(p.name for p in sh), hearing=hear, title=title, facts=facts)
    raw = lib.claude(prompt, d, "judge", read_dirs=[d])
    js = {}
    i = raw.rfind('"HOOK"')
    if i >= 0:
        a, b = raw.rfind("{", 0, i), raw.rfind("}")
        try:
            js = json.loads(raw[a:b + 1])
        except Exception:
            js = lib.first_json(raw[a:]) or {}
    res = {"verdict": js.get("verdict"), "total": js.get("total"), "scores": {k: js.get(k) for k in ("HOOK", "WHO", "CLASH", "PAYOFF", "READABLE")},
           "friend_sentence": js.get("friend_sentence"), "fixes": js.get("fixes") or [], "seen_and_heard": js.get("seen_and_heard"),
           "notes": raw[:raw.rfind("{", 0, max(0, i))].strip()[-3000:] if i >= 0 else raw[-3000:], "sheets": [str(p) for p in sh], "advisory": True}
    lib.jsave(work / f"{mode}_{tag}.json", res)
    lib.log(f"reviewer {mode}: {res['verdict']} {res['total']}/10 - {res['friend_sentence']}")
    return res


FACTS_HEAD = """Nathan's Dec 8 notes: judge each of these four SPECIFICALLY (PASS/FAIL, with seconds), in addition to the stranger test.
 1. CHOPPY / JUMPY: does the picture jump, snap or flicker anywhere other than a clean cut on a phrase boundary? Are there too many
    hard cuts for the length? (measured numbers below; the contact sheets are sampled every ~2 s, so also trust the numbers)
 2. THE TALKER IS ON SCREEN: at each moment the voice belongs to the judge, the lawyer or the defendant; the person shown big
    must be that person. The timeline below says who the soundtrack says is talking and which person the room panel was
    framed on; check it against the frames. A lawyer talking while only the defendant is shown is a FAIL.
 3. CAPTION SYNC: the words on screen appear on the word they start with and the yellow word lands on that word (measured below).
 4. SEAM: the two stacked pictures touch edge to edge with no dark/blurred gap between them.
Outcome spoilers are fine (Nathan, Dec 8): never mark down a Short for showing or saying the sentence.
"""


def facts_text(info: dict, gates_res: dict) -> str:
    C = (gates_res or {}).get("checks", {})
    mo, sy = C.get("motion") or {}, C.get("caption_sync") or {}
    out = [FACTS_HEAD, "MEASURED (the file itself):"]
    out.append(f"- hard cuts: {mo.get('hard_cuts')} ({mo.get('cuts_per_10s')} per 10 s); frame-rate irregular frames: {mo.get('vfr_frames')}; "
               f"repeated frames: {mo.get('repeated_pct')}%; unplanned picture jumps: {len(mo.get('unplanned_jumps') or [])} "
               f"{[j['t'] for j in (mo.get('unplanned_jumps') or [])][:6]}; panel gap: {mo.get('panel_gap_px')} px")
    if sy.get("cards"):
        out.append(f"- caption timing vs the voice: median onset offset {sy['median_abs_start_ms']} ms, p90 {sy['p90_abs_start_ms']} ms, "
                   f"{sy['flagged']} of {sy['cards']} cards over 150 ms, {sy['within_80ms']} within 80 ms")
    tl = info.get("speaker_timeline") or []
    if tl:
        out.append("TALKER TIMELINE (output seconds: who talks -> whose face the room panel is framed on; the judge panel always shows the judge):")
        for r in tl[:40]:
            out.append(f"  {r['t0']:6.1f}-{r['t1']:6.1f}  {r['talking']:<18} room panel: {r['room_panel_shows']}")
    return "\n".join(out)
