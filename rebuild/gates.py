"""Checks on the finished file. BLOCKERS stop a video from reaching the tray as "ready"; WARNINGS are notes for the
reviewer and Nathan (HOW_WE_EDIT.md: face sharpness, exact caption timing and who's on top are notes, not walls).

Blockers: broken file, true peak over -1 dBTP, any burned text touching a face (measured: final minus clean, every
0.25 s, against every face YuNet finds), captions that aren't the words heard, profanity / cause numbers / never-show
names in text, already posted, a card or narration fact without a transcript quote, clipped audio, dead air, and the
opening line not landing in the first 3 s.
"""
from __future__ import annotations
import difflib, json, re, subprocess
from pathlib import Path
import lib, plan as planmod

STEP = 0.25


def face_overlap(final: Path, clean: Path, out_dir: Path, scale=0.5):
    """Decode clean + final in lockstep; anything the final adds (text) inside a face box is a hit."""
    import cv2
    import numpy as np
    pr = lib.probe(final)
    W, H = pr["width"], pr["height"]
    w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    args = lambda p: ["ffmpeg", "-v", "error", "-i", str(p), "-vf", f"fps={1 / STEP},scale={w}:{h}", "-f", "rawvideo",
                      "-pix_fmt", "bgr24", "-"]
    pa, pb = subprocess.Popen(args(clean), stdout=subprocess.PIPE), subprocess.Popen(args(final), stdout=subprocess.PIPE)
    hits, n, worst = [], 0, None
    k = np.ones((3, 3), np.uint8)
    while True:
        A, B = pa.stdout.read(w * h * 3), pb.stdout.read(w * h * 3)
        if len(A) < w * h * 3 or len(B) < w * h * 3:
            break
        a = np.frombuffer(A, np.uint8).reshape(h, w, 3)
        b = np.frombuffer(B, np.uint8).reshape(h, w, 3)
        t = (n + 0.5) * STEP
        n += 1
        mask = (np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > 60).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        if mask.sum() < 20:
            continue
        for (x0, y0, x1, y1) in lib.faces_out(a, up=3.0, min_score=0.7):
            gx0, gy0, gx1, gy1 = [int(round(v)) for v in lib.grow((x0, y0, x1, y1), 0.08, 0.15)]
            gx0, gy0 = max(0, gx0), max(0, gy0)
            px = int(mask[gy0:gy1, gx0:gx1].sum())
            area = max(1, (gx1 - gx0) * (gy1 - gy0))
            if px > max(12, 0.004 * area):
                hits.append({"t": round(t, 2), "face": [round(v / scale) for v in (x0, y0, x1, y1)], "text_px": px})
                if worst is None or px > worst[0]:
                    vis = b.copy()
                    cv2.rectangle(vis, (gx0, gy0), (gx1, gy1), (0, 0, 255), 2)
                    worst = (px, t, vis)
    for pr_ in (pa, pb):
        try:
            pr_.stdout.close()
        except Exception:  # noqa: BLE001
            pass
        if pr_.poll() is None:
            pr_.kill()
        pr_.wait(timeout=30)
    expect = int(min(lib.probe(clean).get("duration", 0), pr.get("duration", 0)) / STEP)
    if worst:
        out_dir.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_dir / f"FACE_OVERLAP_{worst[1]:.2f}.jpg"), worst[2])
    return {"frames_checked": n, "hits": hits, "expected": expect, "complete": n >= expect - 2}


def wave(final: Path, work: Path):
    import numpy as np
    import soundfile as sf
    wav = work / "listen.wav"
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-ac", "1", "-ar", "48000", str(wav)])
    x, sr = sf.read(str(wav), dtype="float32")
    win = int(0.1 * sr)
    n = len(x) // win
    db = np.array([20 * np.log10(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2)) + 1e-9) for i in range(n)])
    hot = np.abs(x) >= 0.995
    clip_runs = 0
    if hot.any():
        d = np.diff(np.concatenate([[0], hot.astype(int), [0]]))
        clip_runs = int(np.sum((np.where(d == -1)[0] - np.where(d == 1)[0]) >= 3))
    return db, clip_runs


def check(info: dict, P: dict, work: Path, vid: str, scene_src_s: tuple) -> dict:
    mode = info["mode"]
    final, clean = Path(info["final"]), Path(info["clean"])
    gdir = work / "_gates"
    gdir.mkdir(parents=True, exist_ok=True)
    B, Wn, C = [], [], {}
    pr = lib.probe(final)
    want = (1080, 1920) if mode == "short" else (1920, 1080)
    C["file"] = pr
    if (pr["width"], pr["height"]) != want or not pr["has_audio"] or pr["duration"] < 10:
        B.append(f"file: {pr['width']}x{pr['height']}, audio={pr['has_audio']}, {pr['duration']:.1f}s")
    if mode == "short" and pr["duration"] > 62:
        Wn.append(f"Short runs {pr['duration']:.0f}s (rivals' winners median 47 s)")
    tp, lufs, _ = lib.media.true_peak(final)
    C["true_peak"], C["lufs"] = tp, lufs
    if tp is None or tp > -1.0:
        B.append(f"true peak {tp} dBTP (> -1)")
    # faces
    fo = face_overlap(final, clean, gdir)
    C["face_overlap"] = {"frames_checked": fo["frames_checked"], "hits": len(fo["hits"]), "first": fo["hits"][:5]}
    if not fo.get("complete", True):
        B.append(f"face-overlap check read only {fo['frames_checked']} of ~{fo['expected']} frames (can't vouch for faces)")
    if fo["hits"]:
        B.append(f"text touches a face in {len(fo['hits'])} of {fo['frames_checked']} checked frames "
                 f"(first at {fo['hits'][0]['t']}s)")
    if info.get("caption_flags"):
        B.append(f"{len(info['caption_flags'])} caption cards had no face-free spot")
    # text rules
    texts = [" ".join(c["lines"]) for c in info["cards"]] + [e["text"] for e in info["extras"]]
    alltext = " ".join(texts)
    for tx in texts:   # per element and per token: a censored word ("f***") is fine, a raw one anywhere is not
        raw = " ".join(t for t in re.split(r"\s+", tx) if "*" not in t)
        if lib.L.PROF.search(raw):
            B.append(f"uncensored profanity in on-screen text: {tx[:40]!r}")
            break
    if planmod.CAUSE_NO.search(alltext):
        B.append("cause number in on-screen text")
    for nm in P.get("never_show") or []:
        if nm and len(nm) > 2 and nm.lower() in alltext.lower():
            B.append(f"never-show item on screen: {nm}")
    bad_facts = [f for f in P.get("facts", []) if not f.get("found")]
    if bad_facts:
        B.append(f"{len(bad_facts)} card/narration facts without a transcript quote")
    # already posted (same source within 60 s)
    try:
        for src, sec, pvid, case in lib.media.posted_index():
            if src == vid and scene_src_s[0] - 60 <= sec <= scene_src_s[1] + 60:
                B.append(f"already posted from this scene: {pvid} ({case})")
    except Exception as e:  # noqa: BLE001
        Wn.append(f"posted check unavailable: {e}")
    # listen: what the file really says
    heard = lib.asr(final, gdir)
    hw = heard["words"]
    C["asr_model"] = heard["model"]
    cap_tok = lib.norm(" ".join(" ".join(c["lines"]) for c in info["cards"]))
    heard_tok = lib.norm(" ".join(w["word"] for w in hw))
    ratio = difflib.SequenceMatcher(None, cap_tok, heard_tok, autojunk=False).ratio()
    C["captions_vs_heard"] = round(ratio, 3)
    if ratio < 0.8:
        B.append(f"captions match the heard words only {ratio:.2f}")
    hook_words = lib.norm(P["hook"]["text"])[:6]
    first3 = lib.norm(" ".join(w["word"] for w in hw if w["start"] < 3.0))
    m = difflib.SequenceMatcher(None, hook_words, first3).find_longest_match(0, len(hook_words), 0, len(first3))
    lands = m.size >= min(3, len(hook_words))
    if mode == "short":
        ha = P.get("short", {}).get("hook_at")
        C["hook_at_s"] = ha
        lands = lands or (ha is not None and ha <= 3.0)
    C["opening_line_in_first_3s"] = {"ok": lands, "heard_first_3s": " ".join(w["word"] for w in hw if w["start"] < 3.0)}
    if not lands:
        B.append("the opening (clash) line doesn't land in the first 3 s")
    db, clip_runs = wave(final, gdir)
    C["clip_runs"] = clip_runs
    if clip_runs:
        B.append(f"{clip_runs} clipped audio runs")
    if hw:
        s0, s1 = hw[0]["start"], hw[-1]["end"]
        quiet = [i * 0.1 for i, v in enumerate(db) if v < -50 and s0 < i * 0.1 < s1]
        runs, cur = [], []
        for t in quiet:
            if cur and t - cur[-1] > 0.15:
                runs.append(cur); cur = []
            cur.append(t)
        if cur:
            runs.append(cur)
        dead = [(r[0], r[-1]) for r in runs if r[-1] - r[0] >= 1.5]
        C["dead_air"] = dead
        if dead:
            B.append(f"dead air: {[(round(a, 1), round(b, 1)) for a, b in dead][:3]}")
    # early loud jolt (rivals: winners have +5.5..6.8 dB in the first 3 s) - a note, not a rule
    import numpy as np
    if len(db) > 40:
        med = float(np.median(db[db > -60])) if (db > -60).any() else -30
        jolt = float(db[:30].max() - med)
        C["first3s_jolt_db"] = round(jolt, 1)
        if jolt < 4:
            Wn.append(f"no loud jolt in the first 3 s (+{jolt:.1f} dB over median; rival winners had +5.5 to +6.8)")
    # caption timing (warning): each card's first word vs when it's heard
    offs = []
    for c in info["cards"]:
        first = lib.norm(c["lines"][0])[:1]
        if not first:
            continue
        near = [w for w in hw if abs(w["start"] - c["start"]) < 1.5 and lib.norm(w["word"])[:1] == first]
        if near:
            offs.append(min(abs(w["start"] - c["start"] - 0.05) for w in near))
    if offs:
        offs.sort()
        C["caption_timing_median_s"] = round(offs[len(offs) // 2], 3)
        if offs[len(offs) // 2] > 0.25:
            Wn.append(f"captions run {offs[len(offs) // 2]:.2f} s off the voice (median)")
    # face sharpness + judge on top/left (warnings)
    try:
        import cv2
        lays = info.get("layouts") or []
        zooms = [max((l.get("top") or l.get("left"))["scale"], (l.get("bot") or l.get("right"))["scale"]) for l in lays]
        C["max_zoom"] = max(zooms) if zooms else None
        if zooms and max(zooms) > 2.5:
            Wn.append(f"zoom {max(zooms):.2f}x on some shot (target <= 2.5x)")
        js = [s for s in (info.get("judge_sface") or []) if s is not None]
        if js and min(js) < 0.35:
            Wn.append(f"judge panel identity weak on a shot (SFace {min(js):.2f})")
    except Exception as e:  # noqa: BLE001
        Wn.append(f"sharpness/judge check skipped: {e}")
    res = {"blockers": B, "warnings": Wn, "checks": C, "human_listen": "pending (a person plays it with sound before it goes out)"}
    lib.jsave(work / f"{mode}_gates.json", res)
    lib.log(f"gates {mode}: {len(B)} blockers, {len(Wn)} warnings")
    return res
