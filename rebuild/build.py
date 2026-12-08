"""Build ONE scene into a long-form (16:9) and a Short (9:16), the new way, into a work folder. Never uploads.

  python rebuild/build.py --vid=<video_id> --start S --end S [--out DIR] [--notes "picker notes"] [--only short|long]
  (use --vid=ID with "=": many Boyd stream ids start with "-")
"""
from __future__ import annotations
import argparse, json, shutil, time
from pathlib import Path
import lib, compose, captions, graphics, plan as planmod

W_OF = {"short": (1080, 1920), "long": (1920, 1080)}


def seg_words(words, a, b, o, k):
    out = []
    for w in words:
        if w["start"] >= a - 0.05 and w["end"] <= b + 0.12:
            out.append({"start": w["start"] - a + o, "end": min(w["end"], b) - a + o, "word": w["word"], "seg": k})
    return out


def silences(src, a, b, min_d, noise_db=-48):
    """Real silent stretches (source-file seconds) inside [a, b], measured on the audio itself."""
    import re, subprocess
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src), "-vn",
                        "-af", f"silencedetect=n={noise_db}dB:d={min_d}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    st = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", p.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", p.stderr)]
    out = []
    for i, s0 in enumerate(st):
        s1 = en[i] if i < len(en) else b - a
        out.append((a + max(0.0, s0), a + s1))
    return out


def tighten(segs, words, max_gap, src=None):
    """Real viewers hear a long silence as 'nothing is happening'. Cut out in-segment gaps longer than max_gap (s):
    word gaps from the ASR, plus true silences measured on the audio (ASR word times can stretch over silence).
    Each kept piece keeps a small lead-in and decay tail."""
    out = []
    for oi, s in enumerate(segs):
        ws = [w for w in words if w["start"] >= s["start"] - 0.05 and w["end"] <= s["end"] + 0.12]
        cuts = []   # (from, to) source seconds to remove
        for p, q in zip(ws, ws[1:]):
            if q["start"] - p["end"] > max_gap:
                cuts.append((p["end"] + 0.30, q["start"] - 0.12))
        if src is not None:
            for a, b in silences(src, s["start"], s["end"], max_gap):
                if a > s["start"] + 0.2 and b < s["end"] - 0.2:
                    cuts.append((a + 0.25, b - 0.25))
        cuts = sorted(c for c in cuts if c[1] - c[0] > 0.2)
        merged = []
        for c in cuts:
            if merged and c[0] <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], c[1]))
            else:
                merged.append(c)
        a = s["start"]
        pieces = []
        for c0, c1 in merged:
            pieces.append((a, c0)); a = c1
        pieces.append((a, s["end"]))
        kept = [(x, y) for x, y in pieces if y - x >= 0.35]
        if len(kept) <= 1 and not merged:
            out.append({**s, "orig": oi}); continue
        for x, y in kept:
            out.append({**s, "start": round(x, 3), "end": round(y, 3), "orig": oi})
    return out


def later_tag(t, gap_s, mode, track):
    """A small 'N MINUTES LATER' tag where the edit jumps far ahead in the hearing, so the jump isn't a mystery."""
    m = max(1, round(gap_s / 60))
    text = f" {m} MINUTE{'S' if m > 1 else ''} LATER "
    w, h = len(text) * 24 + 40, 62
    st = captions.STYLE[mode]
    if mode == "short":
        pos = captions.place_box(w, h, track.during(t, t + 1.6), st["safe"], 300)
    else:
        pos = (960, 45)   # the empty band above the panels
    if not pos:
        return None
    return {"start": t, "end": t + 1.6, "style": "Tag", "cx": pos[0], "cy": pos[1], "text": text,
            "box": (pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2), "tags": ""}


def map_box(box, panel, px0, py0, ow, oh):
    """Source-px face box -> output px for a panel at (px0,py0) of size ow x oh."""
    x, y, w, h = panel["crop"]
    s = panel["scale"]
    offy = 0
    if panel.get("fill"):
        ch = min(oh, panel["content_h"])
        offy = 0 if panel.get("align") == "top" else (oh - ch) // 2
    return (px0 + (box[0] - x) * s, py0 + offy + (box[1] - y) * s, px0 + (box[2] - x) * s, py0 + offy + (box[3] - y) * s)


def layout_still(src, t, shot, lay, out: Path):
    import cv2
    img = lib.frame_at(src, t)
    tiles = shot["tiles"]
    for i, r in enumerate(tiles):
        col = (0, 215, 255) if i == shot["judge_tile"] else ((255, 255, 0) if i == shot["room_tile"] else (90, 90, 90))
        cv2.rectangle(img, (r[0], r[1]), (r[0] + r[2], r[1] + r[3]), col, 2)
        cv2.putText(img, "JUDGE" if i == shot["judge_tile"] else ("ROOM" if i == shot["room_tile"] else "other"),
                    (r[0] + 6, r[1] + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
    for k, p in enumerate(sorted(lay["room_people"], key=lambda p: p[0]), 1):
        cv2.rectangle(img, (int(p[0]), int(p[1])), (int(p[2]), int(p[3])), (0, 255, 0), 2)
        cv2.putText(img, f"P{k}", (int(p[0]), int(p[1]) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    cv2.imwrite(str(out), img)
    return out


def focus_idx(roles):
    for k in range(1, 6):
        if "DEFENDANT" in str((roles or {}).get(f"P{k}", "")).upper():
            return k - 1
    return None


def render_segments(src, segs, mode, work: Path, tag: str, roles=None):
    """Each segment is its own shot: measured, framed, rendered clean. Returns (clips, layouts, shots)."""
    clips, lays, shots = [], [], []
    for k, s in enumerate(segs):
        shot = compose.scan_shot(src, s["start"], s["end"])
        lay = compose.plan_layout(shot, mode, focus_idx(roles) if mode == "short" else None)
        g = compose.seg_gain(src, s["start"], s["end"])
        p = work / f"{tag}_{k:02d}.mkv"
        compose.render_shot(src, s["start"], s["end"], lay, p, gain_db=g)
        clips.append(p); lays.append(lay); shots.append(shot)
        lib.log(f"  {tag} {k}: {s['start']:.1f}-{s['end']:.1f} judge tile {shot['judge_tile']} (SFace {shot['judge_sface']:.2f}) "
                f"room {shot['room_tile']}, people {len(lay['room_people'])}, gain {g:+.1f} dB {shot['warn'] or ''}")
    return clips, lays, shots


def role_extras(lays, roles: dict, mode, t0, t1, track, judge_win=None):
    """One tag per person, once: under (or above) their face, never on a face."""
    ex = []
    if not lays:
        return ex
    lay = lays[0]
    if mode == "short":
        g = compose.SHORT
        room_panel, rp = lay["bot"], g["bot"]
        jp, jpp = lay["top"], g["top"]
    else:
        g = compose.LONG
        room_panel, rp = lay["right"], g["right"]
        jp, jpp = lay["left"], g["left"]
    people = sorted(lay["room_people"], key=lambda p: p[0])
    items = [("JUDGE STEPHANIE BOYD", [map_box(b, jp, jpp[0], jpp[1], jpp[2], jpp[3]) for b in lay["judge_box"]][:1], jpp)]
    for k, p in enumerate(people, 1):
        r = (roles or {}).get(f"P{k}")
        if r:
            mb = map_box(p, room_panel, rp[0], rp[1], rp[2], rp[3])
            if rp[0] <= (mb[0] + mb[2]) / 2 <= rp[0] + rp[2]:   # only tag people who are actually in the panel
                items.append((r.upper(), [mb], rp))
    st = captions.STYLE[mode]
    placed = []
    for text, fb, panel in items:
        a, b = (judge_win if (judge_win and "JUDGE" in text) else (t0, t1))
        faces = track.during(a, b)   # the faces on screen while THIS tag is up
        w, h = len(text) * 24 + 40, 62
        cx = (fb[0][0] + fb[0][2]) / 2 if fb else panel[0] + panel[2] / 2
        cx = min(max(cx, panel[0] + w / 2 + 10), panel[0] + panel[2] - w / 2 - 10)
        if mode == "short":
            cx = min(cx, st["safe"][2] - w / 2)
        pref = (fb[0][3] + 0.9 * (fb[0][3] - fb[0][1])) if fb else panel[1] + panel[3] - 60
        safe = (panel[0] + 10, max(panel[1] + 10, st["safe"][1] if mode == "short" else 0),
                panel[0] + panel[2] - 10, min(panel[1] + panel[3] - 10, st["safe"][3]))
        pos = captions.place_box(w, h, faces, safe, pref, cx=cx, avoid=placed)
        if pos:
            placed.append((pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2))
            ex.append({"start": a, "end": b, "style": "Tag", "cx": pos[0], "cy": pos[1], "text": f" {text} ",
                       "box": placed[-1], "tags": "\\3c&H002A2AD6&" if "JUDGE" not in text else ""})
    return ex


def build_format(mode, src, words, P, work: Path, scene_label: str):
    work.mkdir(parents=True, exist_ok=True)
    W, H = W_OF[mode]
    parts, cap_words, t = [], [], 0.0
    jumps = []   # (output time, seconds skipped in the source) where the edit leaps ahead
    info = {"mode": mode, "pieces": []}
    if mode == "short":
        segs = tighten(P["short"]["segments"], words, 0.9, src)
        clips, lays, shots = render_segments(src, segs, "short", work, "s", P.get("roles"))
        for k, (s, c) in enumerate(zip(segs, clips)):
            d = compose.duration(c)
            cap_words += seg_words(words, s["start"], s["end"], t, k)
            if k and s["orig"] != segs[k - 1]["orig"] and s["start"] - segs[k - 1]["end"] > 60:
                jumps.append((t, s["start"] - segs[k - 1]["end"]))
            info["pieces"].append({"what": f"scene {s['start']:.1f}-{s['end']:.1f}", "at": round(t, 2), "dur": round(d, 2)})
            parts.append(c); t += d
        hearing_t0 = 0.0
    else:
        hk = P["hook"]
        hclips, hlays, _ = render_segments(src, [hk], "long", work, "hook")
        d = compose.duration(hclips[0])
        cap_words += seg_words(words, hk["start"], hk["end"], 0, 0)
        parts.append(hclips[0]); info["pieces"].append({"what": "cold open", "at": 0, "dur": round(d, 2)}); t = d
        lastf = graphics.still(hclips[0], max(0, d - 0.05), work / "hook_last.png")
        sd = graphics.sting_clip(lastf, work / "sting.mkv")
        parts.append(work / "sting.mkv"); info["pieces"].append({"what": "sting", "at": round(t, 2), "dur": sd}); t += sd
        # narration + case card over a blurred real frame
        nar = P["long"].get("narration", "").strip()
        if nar:
            vw = graphics.tts(nar, work / "narration.mp3")
            graphics.case_card_png(P["long"].get("case_card", {}).get("rows", []), work / "case_card.png")
            nd, lead = graphics.narration_clip(graphics.still(hclips[0], d / 2, work / "bg.png"), work / "case_card.png",
                                               work / "narration.mp3", work / "narration.mkv",
                                               voice_end=(vw[-1]["end"] if vw else None))
            cap_words += [{"start": w["start"] + lead + t, "end": w["end"] + lead + t, "word": w["word"], "seg": "n"} for w in vw]
            parts.append(work / "narration.mkv"); info["pieces"].append({"what": "narration + case card", "at": round(t, 2), "dur": nd})
            t += nd
        hearing_t0 = t
        segs = tighten(P["long"]["segments"], words, 1.2, src)
        clips, lays, shots = render_segments(src, segs, "long", work, "l")
        for k, (s, c) in enumerate(zip(segs, clips)):
            d = compose.duration(c)
            cap_words += seg_words(words, s["start"], s["end"], t, k + 1)
            if k and s["orig"] != segs[k - 1]["orig"] and s["start"] - segs[k - 1]["end"] > 60:
                jumps.append((t, s["start"] - segs[k - 1]["end"]))
            info["pieces"].append({"what": f"hearing {s['start']:.1f}-{s['end']:.1f}", "at": round(t, 2), "dur": round(d, 2)})
            parts.append(c); t += d
    # a short hold on the last real frame so the outcome card lands
    last = graphics.still(parts[-1], max(0, compose.duration(parts[-1]) - 0.05), work / "last.png")
    hd = graphics.hold_clip(last, work / "hold.mkv", d=1.6, W=W, H=H)
    parts.append(work / "hold.mkv"); info["pieces"].append({"what": "hold on outcome", "at": round(t, 2), "dur": hd})
    t += hd
    clean = compose.concat(parts, work / "clean.mkv")
    total = compose.duration(clean)
    # captions placed around the faces actually on screen
    track = captions.FaceTrack(clean)
    cards = captions.chunk(cap_words, mode, P.get("keywords") or [])
    extras = []
    roles_at = (0.0, 2.8) if mode == "short" else (hearing_t0, hearing_t0 + 3.5)
    # Short: the room tags say who is in trouble right away; the judge's tag follows, so 0:00 isn't cluttered
    tags = role_extras(lays, P.get("roles") or {}, mode, roles_at[0], roles_at[1], track,
                       judge_win=(3.0, 5.6) if mode == "short" else None)
    extras += tags
    for jt, gap in jumps:
        e = later_tag(jt, gap, mode, track)
        if e:
            extras.append(e)
    st = captions.STYLE[mode]
    setup = (P.get("short", {}).get("setup_line") or "").strip() if mode == "short" else ""
    if setup:
        lines_ = [setup] if len(setup) <= 22 else [setup[:setup.rfind(" ", 0, len(setup) // 2 + 6)], setup[setup.rfind(" ", 0, len(setup) // 2 + 6) + 1:]]
        w, h = captions.text_box(lines_, 62, 6, mode)
        av = [e["box"] for e in extras if e["start"] < 3.0]
        # the top band above the judge's head first; the seam belongs to the spoken hook caption
        pos = captions.place_box(w, h, track.during(0, 3.0), (60, 60, 1020, 880), 130, avoid=av)
        if pos:
            extras.append({"start": 0.0, "end": 3.0, "style": "Top", "cx": pos[0], "cy": pos[1], "text": "\\N".join(lines_),
                           "box": (pos[0] - w / 2, pos[1] - h / 2, pos[0] + w / 2, pos[1] + h / 2)})
        else:
            info.setdefault("flags", []).append("setup line dropped: no face-free spot")
    oc = P.get("outcome_card") or {}
    if oc.get("main"):
        o0 = max(hearing_t0, total - hd - 4.5)
        main, sub = oc["main"].upper(), (oc.get("sub") or "").upper()
        cw = max(len(main) * 40, len(sub) * 26) + 80
        ch = 150 if sub else 100
        pos = None
        for _ in range(2):
            pos = captions.place_box(cw, ch, track.during(o0, total), st["safe"], st["pref_y"] + (260 if mode == "short" else -380))
            if pos:
                break
        if pos:
            txt = main + (f"\\N{{\\fs38}}{sub}" if sub else "")
            extras.append({"start": o0, "end": total, "style": "Card", "cx": pos[0], "cy": pos[1], "text": txt, "layer": 3,
                           "box": (pos[0] - cw / 2, pos[1] - ch / 2, pos[0] + cw / 2, pos[1] + ch / 2)})
        else:
            info.setdefault("flags", []).append("outcome card: no face-free spot")

    def avoid(a, b):
        return [e["box"] for e in extras if e["start"] < b and a < e["end"]]
    flags = captions.place_all(cards, track, mode, extra_avoid=avoid)
    ass = work / f"{mode}.ass"
    ass.write_text(captions.ass_header(mode) + "\n" + "\n".join(captions.ass_events(cards, extras)) + "\n", encoding="utf-8")
    final = work / f"{mode}_final.mp4"
    af = "acompressor=threshold=-22dB:ratio=2.5:attack=8:release=200,loudnorm=I=-14:TP=-1.5:LRA=11"
    lib.run(["ffmpeg", "-v", "error", "-y", "-i", str(clean), "-vf",
             f"ass='{lib.ffesc(ass)}':fontsdir='{lib.ffesc(lib.FONTS)}'", "-af", af, "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", str(final)])
    info.update({"final": str(final), "clean": str(clean), "duration": round(total, 2), "cards": cards, "extras": extras,
                 "caption_flags": flags, "hearing_t0": hearing_t0, "layouts": lays})
    # chapters / thumbnail (long-form)
    if mode == "long":
        ch = [("0:00", "Cold open and the case")]
        titles = P["long"].get("chapters") or []
        hp = [p for p in info["pieces"] if p["what"].startswith("hearing")]
        if titles and hp:
            idx = [0] + [round(i * len(hp) / len(titles)) for i in range(1, len(titles))]
            last_at = 0
            for ti, ix in zip(titles, idx):
                at = hp[min(ix, len(hp) - 1)]["at"]
                if at - last_at >= 10:
                    ch.append((lib.hms(at), ti)); last_at = at
        info["chapters"] = ch
        tq = P["long"].get("thumb_quote") or {}
        tt = hearing_t0 + 1.0
        for p, s in zip(hp, segs):
            n = float(tq.get("near") or -1)
            if s["start"] <= n <= s["end"]:
                tt = p["at"] + (n - s["start"]) + 0.6
        fr = graphics.still(clean, min(tt, total - 2), work / "thumb_frame.png")
        info["thumbnail"] = graphics.thumbnail(fr, tq.get("text") or P["hook"]["text"][:30], work / "thumbnail.jpg", lays[0],
                                               P.get("roles"))
    lib.jsave(work / f"{mode}_build.json", info)
    lib.log(f"{mode}: built {final.name} {total:.1f}s, {len(cards)} caption cards, {len(flags)} placement flags")
    return info


def build(vid, a, b, out: Path, notes="", only=None, P=None):
    out.mkdir(parents=True, exist_ok=True)
    src, off = lib.get_scene(vid, a, b)
    words = lib.asr(src, src.parent / "asr")["words"]
    if P is None:
        # what's on screen, for the editor
        mid = (a + b) / 2 - off
        shot = compose.scan_shot(src, max(0, mid - 20), mid + 20)
        lay = compose.plan_layout(shot, "short")
        still = layout_still(src, mid, shot, lay, out / "layout_still.jpg")
        P = planmod.make_plan(out / "_plan", words, notes, still)
        if not P.get("worth_it", True):
            lib.log("plan: the editor says a stranger would not keep watching; nothing built")
            return {"worth_it": False}
        if P.get("problems"):
            lib.log(f"plan problems after retry: {P['problems']}")
            raise RuntimeError(f"plan still has problems: {P['problems']}")
    lib.jsave(out / "plan.json", P)
    res = {"video_id": vid, "scene": [a, b], "source_file": str(src), "source_offset": off, "plan": P}
    for mode in ("long", "short"):
        if only and mode != only:
            continue
        res[mode] = build_format(mode, src, words, P, out / mode, f"{vid} {a}-{b}")
    lib.jsave(out / "build.json", {k: v for k, v in res.items() if k != "plan"})
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--vid", required=True); ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--end", type=float, required=True)
    ap.add_argument("--out", default=None); ap.add_argument("--notes", default=""); ap.add_argument("--only", default=None)
    ap.add_argument("--plan", default=None, help="reuse a saved plan.json (no model call)")
    x = ap.parse_args()
    out = Path(x.out or (lib.TRAY_ROOT / "_work" / f"{x.vid}_{int(x.start)}_{int(x.end)}_{time.strftime('%m%d_%H%M')}"))
    build(x.vid, x.start, x.end, out, x.notes, x.only, lib.jload(x.plan) if x.plan else None)
