"""Picker feed: new Boyd streams -> ranked candidates in the tray's pick list (TRAY_ROOT/picks.json). Never uploads.

  python rebuild/feed.py                 # check the channel's newest streams, pick the new ones, refresh picks.json
  python rebuild/feed.py --seed-top15    # also load the rival study's UNCLIPPED_TOP15 list as backlog candidates
  python rebuild/feed.py --show          # print the pick list

Long-form spans come from picker_v2 (find2.py: read + hear + see). Short spans come from the rivals-draft prompt
(PROMPT_rivals_draft.md, which beat the old prompt on Shorts: AUC 0.84 vs 0.73). Source channel:
@judgestephanieboyd4233 (UCiBt-ijBAoKLiWNwOYogbAQ).
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
import lib

PICKS = lib.TRAY_ROOT / "picks.json"
STATE = lib.TRAY_ROOT / "feed_state.json"
PICKER = lib.MAIN / "picker_v2"


def secs(h):
    if h is None or h == "":
        return None
    if isinstance(h, (int, float)):
        return float(h)
    p = [float(x) for x in str(h).split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(p)))


def load():
    return lib.jload(PICKS, {"picks": []})


def save(d):
    lib.jsave(PICKS, d)


def add(d, c):
    for p in d["picks"]:
        if p["vid"] == c["vid"] and abs(p["start"] - c["start"]) < 60:
            p.update({k: v for k, v in c.items() if k not in ("status",) and v is not None})
            return
    d["picks"].append({**c, "status": "new", "added": time.strftime("%Y-%m-%d %H:%M")})


def recent_streams(n=6):
    exe = "yt-dlp"
    p = lib.run([exe, "--no-warnings", "--flat-playlist", "--playlist-end", str(n), "--print", "%(id)s\t%(title)s",
                 f"https://www.youtube.com/channel/{lib.CHANNEL_ID}/streams"], check=False, timeout=300)
    out = []
    for ln in p.stdout.splitlines():
        if "\t" in ln:
            vid, title = ln.split("\t", 1)
            out.append((vid.strip(), title.strip()))
    return out


def run_find2(vid):
    py = lib.MAIN / ".venv" / "Scripts" / "python.exe"
    lib.log(f"feed: find2 {vid} (read + hear + see)")
    p = subprocess.run([str(py if py.exists() else sys.executable), str(PICKER / "find2.py"), vid], cwd=str(lib.MAIN),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2 * 3600)
    (lib.TRAY_ROOT / "_feed").mkdir(parents=True, exist_ok=True)
    (lib.TRAY_ROOT / "_feed" / f"find2_{vid}.log").write_text(p.stdout[-20000:] + "\n---\n" + p.stderr[-20000:], encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(f"find2 exit {p.returncode} (log: _feed/find2_{vid}.log)")
    return lib.jload(PICKER / "runs_av" / vid / "picks_av.json", {})


def caption_lines(vid):
    d = PICKER / "audio" / vid
    caps = sorted(d.glob("*.json3")) if d.exists() else []
    if not caps:
        return []
    sys.path.insert(0, str(PICKER))
    import audio_scan  # noqa: E402
    ev = audio_scan.caption_events(str(caps[0]))
    lines, cur, t0 = [], [], None
    for t, w in ev:
        if cur and (t - t0 > 8 or len(cur) > 18):
            lines.append((t0, " ".join(cur))); cur = []
        if not cur:
            t0 = t
        cur.append(w)
    if cur:
        lines.append((t0, " ".join(cur)))
    return lines


def rivals_short_pass(vid, top=4):
    """The rivals-draft prompt in STREAM mode over the whole caption transcript."""
    lines = caption_lines(vid)
    if not lines:
        return []
    tmpl = (lib.PROMPTS / "PROMPT_rivals_draft.md").read_text(encoding="utf-8")
    body = tmpl.split("---", 2)[1] if tmpl.count("---") >= 2 else tmpl
    task = tmpl.split("## mode_task: STREAM", 1)[1].split("## mode_task: CLIP")[0].strip().replace("{top}", str(top))
    tr = "\n".join(f"[{lib.hms(t)}] {x}" for t, x in lines)
    prompt = body.replace("{transcript}", tr).replace("{mode_task}", task)
    raw = lib.claude(prompt, lib.TRAY_ROOT / "_feed" / vid, "rivals_stream")
    js = lib.first_json(raw) or {}
    words = [{"start": t, "end": t + 1, "word": x} for t, x in lines]
    out = []
    for s in js.get("scenes", []):
        ok, r, _ = lib.quote_found(s.get("hook_line", ""), words, near=secs(s.get("hook_time")), window=60, min_ratio=0.85)
        s["hook_checked"] = r
        if ok:
            out.append(s)
    return out


def ingest(vid, title=""):
    d = load()
    pv = run_find2(vid)
    for c in pv.get("looked", []):
        if (c.get("final") or 0) >= 5.5:
            add(d, {"vid": vid, "stream_title": title, "start": float(c["start_s"]), "end": float(c["end_s"]),
                    "long_score": c.get("final"), "hook": c.get("hook_line"), "hook_time": c.get("hook_time"),
                    "why": c.get("clash"), "source": "picker_v2"})
    for s in rivals_short_pass(vid):
        ls, le = secs(s.get("long_start")), secs(s.get("long_end"))
        ss, se = secs(s.get("short_start")), secs(s.get("short_end"))
        if ss is None:
            continue
        a, b = (ls, le) if ls is not None and le is not None and le - ls >= 120 else (max(0, ss - 120), se + 60)
        add(d, {"vid": vid, "stream_title": title, "start": a, "end": b, "short_span": [ss, se],
                "short_score": s.get("short_score"), "long_score": s.get("long_score"), "hook": s.get("hook_line"),
                "hook_time": s.get("hook_time"), "why": s.get("why"), "risks": s.get("risks"), "source": "rivals_draft"})
    save(d)


def seed_top15():
    txt = (lib.PROMPTS / "UNCLIPPED_TOP15.md").read_text(encoding="utf-8")
    d = load()
    for blk in re.split(r"\n## \d+\. ", txt)[1:]:
        name = blk.split("\n", 1)[0].strip()
        m = re.search(r"`([\w-]{11})`", blk)
        sm = re.search(r"\*\*Short:\*\* ([\d:]+)–([\d:]+) \(score (\d+)\)", blk)
        lm = re.search(r"\*\*Long-form:\*\* ([\d:]+)–([\d:]+) \(score (\d+)\)", blk)
        hm = re.search(r"\*\*Hook \(([\d:]+)\):\*\* \"(.+?)\"", blk)
        wm = re.search(r"\*\*Watch for:\*\* (.+)", blk)
        if not (m and sm):
            continue
        ss, se = secs(sm.group(1)), secs(sm.group(2))
        a, b = (secs(lm.group(1)), secs(lm.group(2))) if lm else (max(0, ss - 150), se + 90)
        if b - a > 20 * 60:   # very long hearings (a trial inside): keep the long-form to the 20 min around the Short
            a, b = max(a, ss - 15 * 60), min(b, se + 5 * 60)
        add(d, {"vid": m.group(1), "stream_title": name, "start": a, "end": b, "short_span": [ss, se],
                "short_score": int(sm.group(3)), "long_score": int(lm.group(3)) if lm else None,
                "hook": hm.group(2) if hm else "", "hook_time": hm.group(1) if hm else "", "why": name,
                "risks": wm.group(1) if wm else "", "source": "unclipped_top15 (UNVERIFIED until watched)"})
    save(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-new", type=int, default=2); ap.add_argument("--seed-top15", action="store_true")
    ap.add_argument("--show", action="store_true"); ap.add_argument("--no-streams", action="store_true")
    x = ap.parse_args()
    if x.seed_top15:
        seed_top15()
    if not x.no_streams:
        st = lib.jload(STATE, {"seen": []})
        new = [(v, t) for v, t in recent_streams() if v not in st["seen"]][: x.max_new]
        for vid, title in new:
            try:
                ingest(vid, title)
            except Exception as e:  # noqa: BLE001
                lib.log(f"feed: {vid} failed (will retry next night): {e}")
                continue
            st["seen"].append(vid)
            lib.jsave(STATE, st)
    if x.show or True:
        for p in sorted(load()["picks"], key=lambda p: (p["status"] != "new", -(p.get("short_score") or 0) - (p.get("long_score") or 0))):
            print(f"{p['status']:6} {p['vid']} {lib.hms(p['start'])}-{lib.hms(p['end'])} S{p.get('short_score')} "
                  f"L{p.get('long_score')} [{p['source'][:14]}] {str(p.get('hook'))[:60]}")


if __name__ == "__main__":
    main()
