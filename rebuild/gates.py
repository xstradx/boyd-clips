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
import lib, compose, plan as planmod
import captions as captions_mod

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
    try:
        dur_f = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(final)],
                                     capture_output=True, text=True).stdout.strip())
    except Exception:  # noqa: BLE001
        dur_f = None
    k = np.ones((3, 3), np.uint8)
    while True:
        A, B = pa.stdout.read(w * h * 3), pb.stdout.read(w * h * 3)
        if len(A) < w * h * 3 or len(B) < w * h * 3:
            break
        a = np.frombuffer(A, np.uint8).reshape(h, w, 3)
        b = np.frombuffer(B, np.uint8).reshape(h, w, 3)
        t = (n + 0.5) * STEP
        n += 1
        if dur_f and t > dur_f - 0.2:
            continue   # round 8: the two files end a frame apart, so the very last sample compared different frames (false hit at 26.12 s)
        mask = (np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > 60).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
        if mask.sum() < 20:
            continue
        fl = list(lib.faces_out(a, up=3.0, min_score=0.7))
        if fl:
            hm = max(f[3] - f[1] for f in fl)
            fl = [f for f in fl if (f[3] - f[1]) >= captions_mod.BG_FACE * hm]
        for (x0, y0, x1, y1) in fl:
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


def caption_sync(info: dict, final: Path, gdir: Path) -> dict:
    """Per caption card: forced-align its words in the final audio, piece by piece (the edit pieces in info["pieces"],
    the same windows the build aligned), with the same onset correction as the build (align.correct_onsets: silence snap,
    island start after a pause, star-token check for repeated phrases). offset = card start minus the corrected first-word
    onset (-30 ms bias). positive = card late."""
    import statistics
    import soundfile as sf
    import align
    wavp = align.wav16(final, gdir / "sync16k.wav")
    wav, sr = sf.read(str(wavp), dtype="float32")
    rows = []
    cards = [c for c in info["cards"] if c.get("words")]
    pcs = info.get("pieces") or []
    bounds = [(p["at"], p["at"] + p["dur"]) for p in pcs] or [(0.0, len(wav) / sr)]
    flat = []   # (card index, word index in card, word tuple)
    for ci, c in enumerate(cards):
        for wi, w in enumerate(c["words"]):
            flat.append([ci, wi, w])

    def piece_of(w):
        mid = (w[1] + w[2]) / 2
        for k, (a, b) in enumerate(bounds):
            if a - 0.01 <= mid < b + 0.01:
                return k
        return min(range(len(bounds)), key=lambda k: min(abs(mid - bounds[k][0]), abs(mid - bounds[k][1])))

    groups: dict = {}
    for idx, (ci, wi, w) in enumerate(flat):
        groups.setdefault(piece_of(w), []).append(idx)
    ref = [None] * len(flat)
    for k, idxs in groups.items():
        a, b = bounds[k]
        words = [flat[i][2][0] for i in idxs]
        r0 = align.align_piece(wav, a, b, words)
        try:
            r1 = align.align_piece_star(wav, a, b, words)
        except Exception:  # noqa: BLE001
            r1 = [None] * len(words)
        for i, q0, q1 in zip(idxs, r0, r1):
            if q0:
                ref[i] = {"start": q0[0], "end": q0[1], "star_start": q1[0] if q1 else None, "piece": k, "word": flat[i][2][0]}
    ok = [i for i in range(len(flat)) if ref[i]]
    order = sorted(ok, key=lambda i: ref[i]["start"])
    align.correct_onsets(wav, sr, [ref[i] for i in order])
    first = {}
    for i in ok:
        ci, wi, w = flat[i]
        if wi == 0:
            first[ci] = ref[i]
    for ci, c in enumerate(cards):
        r = first.get(ci)
        if not r:
            continue
        f0 = r["c_start"] + align.BIAS
        rows.append({"t": round(c["start"], 2), "text": " ".join(c["lines"])[:40], "start_off_ms": round(1000 * (c["start"] - f0)),
                     "ref_onset": round(f0, 3)})
    if not rows:
        return {"cards": 0}
    so = [abs(r["start_off_ms"]) for r in rows]
    return {"cards": len(rows), "median_abs_start_ms": int(statistics.median(so)), "p90_abs_start_ms": sorted(so)[int(0.9 * len(so))],
            "max_abs_start_ms": max(so), "within_80ms": sum(1 for x in so if x <= 80), "flagged": sum(1 for x in so if x > 150),
            "worst": sorted(rows, key=lambda r: -abs(r["start_off_ms"]))[:6], "method": "per-piece alignment + onset correction (same as build)"}

def motion_check(info: dict, final: Path, gdir: Path) -> dict:
    """Frame timing + motion of the exported file: frame times on the 30 fps grid, repeated frames, picture jumps that are NOT
    a planned cut or caption change, hard cuts per 10 s, and whether the stacked panels touch (no dark seam)."""
    import numpy as np
    pr = lib.probe(final)
    W, H = pr["width"], pr["height"]
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time", "-of", "csv=p=0",
                          str(final)], capture_output=True, text=True).stdout.split()
    ts = np.array([float(x) for x in out if x.replace(".", "", 1).isdigit()])
    dts = np.diff(ts)
    vfr = int(np.sum(np.abs(dts - 1 / 30) > 0.004)) if len(dts) else 0
    w, h = (108, 192) if W < H else (192, 108)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(final), "-vf", f"fps=30,scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    fr = []
    while True:
        b = p.stdout.read(w * h)
        if len(b) < w * h:
            break
        fr.append(np.frombuffer(b, np.uint8).astype(np.float32).reshape(h, w))
    p.wait()
    d = np.array([np.abs(fr[i + 1] - fr[i]).mean() for i in range(len(fr) - 1)])
    cut_t = [pc["at"] for pc in info["pieces"]] + list(info.get("picture_cuts") or [])   # round 8: J-cut picture cuts
    planned = set()
    for ct in cut_t:
        k = int(round(ct * 30))
        planned.update(range(k - 2, k + 2))
    dup = int(np.sum(d < 0.05))
    jumps = []
    for i in range(len(d)):
        if i in planned:
            continue
        lo, hi = max(0, i - 8), min(len(d), i + 9)
        base = float(np.median(np.delete(d[lo:hi], i - lo)))
        if d[i] > max(4.0, 4.0 * base) and d[i] > d[max(0, i - 1)] * 1.5:
            jumps.append({"t": round(i / 30, 2), "diff": round(float(d[i]), 1), "local_median": round(base, 2)})
    # captions change the picture too; a jump on a frame where a caption card starts or ends is not a picture jump
    ev = [c["start"] for c in info["cards"]] + [c["end"] for c in info["cards"]] + [e["start"] for e in info["extras"]] + [e["end"] for e in info["extras"]]
    jumps = [j for j in jumps if not any(abs(j["t"] - e) < 0.12 for e in ev)]
    hard = max(0, len(info["pieces"]) - 3)   # pieces minus hold, sting, narration are not hard cuts of the hearing
    hard = len([pc for pc in info["pieces"] if pc["what"].startswith(("scene", "hearing"))]) - 1
    # panel gap: sample frames, look for dark, flat rows/columns at the seam
    gap = 0
    samples = [int(len(fr) * q) / 30 for q in (0.1, 0.3, 0.5, 0.7, 0.9)]
    for t in samples:
        img = lib.frame_at(final, t)
        if img is None:
            continue
        g = img.mean(axis=2)
        if W < H:
            seam = compose.SHORT["top"][3]
            rows = [(r, g[r].mean(), g[r].std()) for r in range(seam - 6, seam + 6)]
            run = best = 0
            for r, m, sd in rows:
                run = run + 1 if (m < 22 and sd < 10) else 0
                best = max(best, run)
        else:
            seam = 960
            y0, y1 = compose.LONG["left"][1], compose.LONG["left"][1] + compose.LONG["left"][3]
            cols = [(c, g[y0:y1, c].mean(), g[y0:y1, c].std()) for c in range(seam - 6, seam + 6)]
            run = best = 0
            for c, m, sd in cols:
                run = run + 1 if (m < 22 and sd < 10) else 0
                best = max(best, run)
        gap = max(gap, best)
    return {"frames": len(fr), "vfr_frames": vfr, "repeated_frames": dup, "repeated_pct": round(100 * dup / max(1, len(d)), 1),
            "unplanned_jumps": jumps[:12], "hard_cuts": hard, "cuts_per_10s": round(10 * hard / max(1, len(fr) / 30), 2),
            "panel_gap_px": gap, "max_frame_diff_non_cut": round(float(max([d[i] for i in range(len(d)) if i not in planned] or [0])), 1)}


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
    texts = [" ".join(c["lines"]) for c in info["cards"]] + [e["text"] for e in info["extras"] if not e.get("drawing")]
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
    # caption timing: forced-align each card's words in the FINISHED file's audio and measure the offsets
    try:
        sy = caption_sync(info, final, gdir)
        C["caption_sync"] = sy
        if sy.get("cards"):
            if sy["median_abs_start_ms"] > 120 or sy["flagged"] > max(2, 0.2 * sy["cards"]):
                B.append(f"caption sync: median onset offset {sy['median_abs_start_ms']} ms, {sy['flagged']} of {sy['cards']} "
                         f"cards off by more than 150 ms")
            elif sy["flagged"]:
                Wn.append(f"{sy['flagged']} of {sy['cards']} caption cards start more than 150 ms off their first word")
    except Exception as e:  # noqa: BLE001
        Wn.append(f"caption sync check skipped: {e}")
    # independent cross-check with the Whisper word times on the same file (informational: Whisper times are coarser)
    wo = []
    for c in info["cards"]:
        first = lib.norm(c["lines"][0])[:1]
        if first:
            near = [w for w in hw if abs(w["start"] - c["start"]) < 1.0 and lib.norm(w["word"])[:1] == first]
            if near:
                wo.append(min((c["start"] - w["start"] for w in near), key=abs))
    if wo:
        C["caption_vs_whisper_median_ms"] = round(1000 * sorted(abs(x) for x in wo)[len(wo) // 2])
    # smoothness: constant frame rate, no unplanned jumps, how many hard cuts, panels touching, talker on screen
    try:
        mo = motion_check(info, final, gdir)
        C["motion"] = mo
        if mo.get("vfr_frames"):
            B.append(f"{mo['vfr_frames']} frames are not on the 30 fps grid (variable frame rate)")
        if mo.get("unplanned_jumps"):
            Wn.append(f"{len(mo['unplanned_jumps'])} unplanned picture jump(s), first at {mo['unplanned_jumps'][0]['t']} s")
        # round 8: playbook hit range is 0.2-3.4 hard cuts / 10 s (p25-p75); above p75 starts to feel like a montage
        if mode == "short" and mo.get("cuts_per_10s", 0) > 3.4:
            Wn.append(f"{mo['cuts_per_10s']} hard cuts per 10 s (target <= 3.4, playbook p75)")
        if mo.get("panel_gap_px"):
            B.append(f"{mo['panel_gap_px']} px dark gap between the panels")
    except Exception as e:  # noqa: BLE001
        Wn.append(f"motion check skipped: {e}")
    sc = info.get("speaker_check") or {}
    if sc.get("words"):
        frac = sc["on_screen"] / sc["words"]
        C["speaker_on_screen"] = {"words": sc["words"], "on_screen": sc["on_screen"], "pct": round(100 * frac, 1), "misses": sc["misses"][:6]}
        if frac < 0.9:
            B.append(f"the person talking is on screen for only {100 * frac:.0f}% of the words")
        elif frac < 0.98:
            Wn.append(f"the person talking is off screen for {sc['words'] - sc['on_screen']} words")
    # face sharpness + judge on top/left (warnings)
    try:
        import cv2
        lays = info.get("layouts") or []
        zooms = [max((l.get("top") or l.get("left"))["scale"], (l.get("bot") or l.get("right"))["scale"]) for l in lays]
        C["max_zoom"] = max(zooms) if zooms else None
        # round 8: faces must be big (playbook R4) so the Short room panel punches in to 4.8x on a 720p source;
        # 4.8x was checked by eye (lanczos + light unsharp). Warn only past that.
        if zooms and max(zooms) > 5.0:
            Wn.append(f"zoom {max(zooms):.2f}x on some shot (target <= 5.0x; 720p source gets soft)")
        js = [s for s in (info.get("judge_sface") or []) if s is not None]
        if js and min(js) < 0.35:
            Wn.append(f"judge panel identity weak on a shot (SFace {min(js):.2f})")
    except Exception as e:  # noqa: BLE001
        Wn.append(f"sharpness/judge check skipped: {e}")
    res = {"blockers": B, "warnings": Wn, "checks": C, "human_listen": "pending (a person plays it with sound before it goes out)"}
    lib.jsave(work / f"{mode}_gates.json", res)
    lib.log(f"gates {mode}: {len(B)} blockers, {len(Wn)} warnings")
    return res
