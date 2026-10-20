"""Measure the Short editor's cut craft on real audio with the rival-Short tool.

Cuts a real source section with the live segment code (payoff_editor
._segments_for -> _fit_to_audio on measured silences) and the live audio join
(render._audio_concat_filter: the same trims and join fades as the Short's
picture chain), then reverse-edits the result with
tools/reverse_edit.analyze_pair - blind, exactly as a rival Short is measured -
and compares each interior cut's out-point, in-point, pause heard at the join
and fades with the targets in config/pipeline.yaml output.short.cut_craft
(spec/REVERSE_EDIT.md "Cut craft decisions").

Two cuts of the crowbar hearing (2ke8yWbgfnk:5258):
  brain      the words the brain kept for the rendered Short (4 interior cuts)
  alternate  every other line of the hearing (dozens of cuts, most in pauses)

The targets are checked on the cuts whose source HAS a pause on both sides
(a stretch reverse_edit's own voice classifier calls non-voice inside the
measured silence) - the regime the rival numbers describe. A cut between two
words of running speech is reported, but reverse_edit hears the gate-open
room tone there as voice and calls any cut in it "inside the word".

    python tools/cut_craft_check.py                        # live config
    python tools/cut_craft_check.py --set join_out_s=0.18  # a variant
    python tools/cut_craft_check.py --fades 0,5,15         # join click by fade length

Audio only; no video is rendered. Exit 1 when a target is missed.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

from boydclips import payoff_editor as pe, render  # noqa: E402
from boydclips.config import load_config  # noqa: E402

# Data lives in the main checkout (work/ and out/ are not in git).
from boydclips.config import MAIN_CHECKOUT as DATA  # noqa: E402 - env BOYD_MAIN_CHECKOUT
SRC = DATA / "work" / "2ke8yWbgfnk" / "2ke8yWbgfnk_5258_5234.00-6163.00.mp4"
OFFSET = 5234.0
# the render of 2026-09-28 18:17 (short_plan.json + speakers_words.json); pass
# --plan-dir for another copy of the two files
PLAN_DIR = DATA / "out" / "review" / "2026-09-22_2ke8yWbgfnk_5258_b11"
KEYS = ("out_after_word_end_ms", "in_before_onset_ms", "join_pause_ms", "fade_out_ms", "fade_in_ms")


def live_cfg(overrides: dict | None = None) -> tuple[dict, dict]:
    """(editor cfg, cut-craft targets) from config/pipeline.yaml, with overrides."""
    short = load_config().get("output.short") or {}
    c = {**pe.BANGER_DEFAULTS, **(short.get("banger") or {})}
    c["join_fade_ms"] = float(short.get("join_fade_ms", 15))
    for k, v in (overrides or {}).items():
        c[k] = float(v)
    return c, dict(short.get("cut_craft") or {})


def scenario(name: str, plan_dir: Path = PLAN_DIR):
    """(kept lines, words) on the plan's own aligned word times."""
    plan = json.loads((plan_dir / "short_plan.json").read_text(encoding="utf-8"))
    aligned = json.loads((plan_dir / "speakers_words.json").read_text(encoding="utf-8"))
    words = [SimpleNamespace(t=float(w["t"]), e=float(w["e"]), w=str(w["w"])) for w in aligned]
    tok = lambda k: pe._Token(k, words[k].t, words[k].e, words[k].w)  # noqa: E731
    if name == "brain":
        pos = {int(w["i"]): k for k, w in enumerate(aligned)}
        keep = sorted(pos[int(w["i"])] for w in plan["word_stream"] if int(w["i"]) in pos)
        return [pe._Line([tok(k) for k in keep], 0, True)], words
    # alternate: lines broken at word gaps >= 0.25 s, every other line kept,
    # from the Short's first word to its last
    lo = min(float(w["src_t"]) for w in plan["word_stream"])
    hi = max(float(w["src_t"]) for w in plan["word_stream"])
    idx = [k for k, w in enumerate(words) if lo <= w.t <= hi and pe.strip_caption_artifact(w.w)]
    lines, cur = [], [idx[0]]
    for a, b in zip(idx, idx[1:]):
        if words[b].t - words[a].e >= 0.25:
            lines.append(cur)
            cur = []
        cur.append(b)
    lines.append(cur)
    return [pe._Line([tok(k) for k in ln], 0, True) for ln in lines[::2]], words


def cut(c: dict, lines, words, src: Path = SRC, offset: float = OFFSET, out: Path | None = None):
    """Plan the segments on the measured silences and render the joined audio."""
    sil = render.detect_silences(src, noise_db=float(c["silence_db"]), min_silence_s=float(c["min_silence_s"]))
    c = {**c, "verified_audio_silences": [[a + offset, b + offset] for a, b in sil]}
    segs = pe._segments_for(lines, words, c)
    out = out or ROOT / "_scratch" / "cut_craft" / "cut.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    graph = render._audio_concat_filter(segs, offset, join_fade_s=float(c["join_fade_ms"]) / 1000.0)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex", graph, "-map", "[ac]",
                    "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(out)], check=True, timeout=600)
    return segs, pe._silences(c), out


def measure(wav: Path, segs, src: Path = SRC, offset: float = OFFSET) -> dict:
    """reverse_edit's blind measurement of the joined audio against the source."""
    import reverse_edit as rev
    span = (segs[0].start_s - 5.0, segs[-1].end_s + 5.0)
    r = rev.analyze_pair(wav, src, offset, span, wav.parent / "measure", want_picture=False, known_src_words=[])
    if not r.get("ok"):
        raise RuntimeError(f"reverse_edit could not align the cut: {r.get('why')}")
    return r


def source_pauses(segs, sil, r: dict, src: Path = SRC, offset: float = OFFSET) -> list[tuple]:
    """Per planned interior cut: (its source time, the out edge's silence
    holds a non-voice stretch, the in edge's does, the source level at the
    out edge and at the in edge in dB under the hearing's speech - the 95th
    percentile of reverse_edit's 5 ms levels). The pause flags come from
    reverse_edit's own classifier on the source: a property of the hearing,
    not of our pads."""
    import reverse_edit as rev
    a0, b0 = r["span"]
    ac = rev.acoustic(rev.decode(rev.excerpt_wav(src, a0 - offset, b0 - a0,
                                                 Path(r.get("_cache", ROOT / "_scratch" / "cut_craft" / "measure"))
                                                 / f"src_{int(a0)}_{int(b0)}.wav"), rev.SR))

    def pause(t: float) -> bool:
        span = pe._silence_at(sil, t)
        if not span:
            return False
        i0, i1 = (int(round((x - a0 - ac["t0"]) / ac["hop"])) for x in span)
        return bool(np.any(ac["cls"][max(i0, 0):max(i1, 0)] != 2))
    speech = float(np.percentile(ac["db"], 95))

    def level(t: float) -> float:
        i = int(round((t - a0 - ac["t0"]) / ac["hop"]))
        return round(float(ac["db"][max(i - 5, 0):i + 5].max()) - speech, 1)
    return [(a.end_s, pause(a.end_s), pause(b.start_s), level(a.end_s - 0.003), level(b.start_s + 0.003))
            for a, b in zip(segs, segs[1:]) if b.start_s - a.end_s > 1e-3]


def join_clicks(wav: Path, segs, absolute: bool = False) -> list[float]:
    """Per join: high-band (> 3 kHz) energy in the 4 ms around the splice over
    the median of the 25 ms on either side (dB). A step discontinuity is a
    broadband click; 0 dB = the splice is as quiet as what surrounds it.
    absolute=True: the splice's high-band level against the speech's (the
    95th percentile of 4 ms high-band levels over the whole cut), dB."""
    from scipy.signal import butter, sosfiltfilt
    import reverse_edit as rev
    y = rev.decode(wav, 48000).astype(np.float64)
    hp = sosfiltfilt(butter(4, 3000, btype="high", fs=48000, output="sos"), y) ** 2
    ref = np.percentile(np.convolve(hp, np.ones(192) / 192, "valid")[::96], 95)
    out, t = [], 0.0
    for a, b in zip(segs, segs[1:]):
        t += round(a.end_s - OFFSET, 3) - round(a.start_s - OFFSET, 3)   # the trims are ms-rounded
        if b.start_s - a.end_s <= 1e-3:
            continue
        j = int(round(t * 48000))
        core = hp[j - 96:j + 96].mean()
        ring = np.concatenate([hp[j - 1440:j - 240], hp[j + 240:j + 1440]])
        out.append(10 * np.log10((core + 1e-15) / ((ref if absolute else np.median(ring)) + 1e-15)))
    return out


def score(r: dict, flags, targets: dict) -> dict:
    cuts = [{k: c.get(k) for k in KEYS + ("removed_s", "src_out", "curve", "out_lands_on", "in_lands_on")}
            for c in r["cuts"]]
    for c in cuts:            # the planned cut this measured one is (blind pieces can merge)
        near = min(flags, key=lambda f: abs(f[0] - c["src_out"]), default=None)
        hit = bool(near) and abs(near[0] - c["src_out"]) < 0.25
        c["source_pause"] = tuple(near[1:3]) if hit else None
        c["edge_level_db"] = tuple(near[3:5]) if hit and len(near) > 3 else None
    clean = [c for c in cuts if c.get("source_pause") == (True, True)]

    def med(rows, k):
        v = [x[k] for x in rows if x[k] is not None]
        return round(statistics.median(v), 1) if v else None
    ht = r.get("head_tail") or {}
    res = {"cuts": cuts, "n_cuts": len(cuts), "n_pause_cuts": len(clean),
           "median_all": {k: med(cuts, k) for k in KEYS}, "median_pause_cuts": {k: med(clean, k) for k in KEYS},
           "head_before_first_onset_ms": ht.get("head_before_first_onset_ms"),
           "tail_after_last_voice_ms": ht.get("tail_after_last_voice_ms"), "checks": {}}
    tol = float(targets.get("tolerance_ms", 30))
    m = res["median_pause_cuts"]
    for name, key in (("out_ms", "out_after_word_end_ms"), ("in_ms", "in_before_onset_ms"),
                      ("join_pause_ms", "join_pause_ms")):
        if name in targets and m[key] is not None:
            res["checks"][name] = {"target": targets[name], "median": m[key],
                                   "ok": abs(m[key] - float(targets[name])) <= tol}
    if clean:
        # REJECT clipping: where the source has a pause, no edge cuts AUDIBLE
        # voice. reverse_edit's voice class reaches down to ~-66 dBFS on this
        # gated audio (floor + 24 dB), so an edge it calls "inside the word"
        # may sit in a decay 40 dB under the speech; an audible clip is one it
        # calls inside AND whose source level is within audible_db of the
        # speech (no level known: counted as audible).
        aud = float(targets.get("audible_db", -30))

        def clipped(c, k, side):
            lvl = c.get("edge_level_db")
            return (c[k] if c[k] is not None else 0) < 0 and (lvl is None or lvl[side] > aud)
        clips = [c["src_out"] for c in clean
                 if clipped(c, "out_after_word_end_ms", 0) or clipped(c, "in_before_onset_ms", 1)]
        inside = sum(1 for c in clean if (c["out_after_word_end_ms"] or 0) < 0 or (c["in_before_onset_ms"] or 0) < 0)
        res["checks"]["no_clip"] = {"audible_clips_at_s": clips, "tool_calls_inside_voice": inside,
                                    "of": len(clean), "ok": not clips}
    return res


def run(c: dict, targets: dict, name: str, out: Path, plan_dir: Path = PLAN_DIR) -> dict:
    lines, words = scenario(name, plan_dir)
    segs, sil, wav = cut(c, lines, words, out=out)
    r = measure(wav, segs)
    r["_cache"] = str(wav.parent / "measure")
    s = score(r, source_pauses(segs, sil, r), targets)
    s["scenario"] = name
    s["segments"] = [[round(x.start_s, 3), round(x.end_s, 3)] for x in segs]
    s["planned_interior_cuts"] = sum(1 for a, b in zip(segs, segs[1:]) if b.start_s - a.end_s > 1e-3)
    s["join_click_db"] = [round(x, 1) for x in join_clicks(wav, segs)]
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", default=[], help="override a cut parameter, key=value")
    ap.add_argument("--scenario", action="append", default=[], choices=("brain", "alternate"))
    ap.add_argument("--fades", default="", help="comma list of join fades (ms) to compare for clicks")
    ap.add_argument("--json", type=Path, default=None, help="write the full result here")
    ap.add_argument("--plan-dir", type=Path, default=PLAN_DIR)
    a = ap.parse_args()
    c, targets = live_cfg(dict(kv.split("=", 1) for kv in a.set))
    work = ROOT / "_scratch" / "cut_craft"
    report, ok = {"params": {k: c[k] for k in ("head_pad_s", "join_out_s", "join_in_s", "final_tail_s",
                                               "join_fade_ms", "silence_db") if k in c},
                  "targets": targets}, True
    print("params", report["params"])
    for name in a.scenario or ["brain", "alternate"]:
        s = run(c, targets, name, work / f"{name}.wav", a.plan_dir)
        report[name] = s
        print(f"[{name}] {s['n_cuts']} cuts measured of {s['planned_interior_cuts']} planned; "
              f"{s['n_pause_cuts']} with a source pause both sides")
        for cc in s["cuts"]:
            print(f"   {cc['src_out']:>10.3f} out {cc['out_after_word_end_ms']!s:>8} in {cc['in_before_onset_ms']!s:>8} "
                  f"join {cc['join_pause_ms']!s:>7} fade {cc['fade_out_ms']}/{cc['fade_in_ms']} pause {cc['source_pause']}")
        print("   median, pause cuts:", s["median_pause_cuts"])
        print("   median, all cuts:  ", s["median_all"])
        print("   head", s["head_before_first_onset_ms"], "tail", s["tail_after_last_voice_ms"],
              "join click dB median/max", round(float(np.median(s["join_click_db"])), 1) if s["join_click_db"] else None,
              max(s["join_click_db"], default=None))
        for k, v in s["checks"].items():
            print(f"   {'OK  ' if v['ok'] else 'FAIL'} {k}: {v}")
            ok &= v["ok"]
    if a.fades:
        lines, words = scenario("alternate", a.plan_dir)
        report["fades"] = {}
        for f in (float(x) for x in a.fades.split(",")):
            segs, _sil, wav = cut({**c, "join_fade_ms": f}, lines, words, out=work / f"fade_{f:g}.wav")
            k = join_clicks(wav, segs)
            ka = join_clicks(wav, segs, absolute=True)
            report["fades"][f"{f:g}"] = {"median_db": round(float(np.median(k)), 2), "p90_db": round(float(np.percentile(k, 90)), 2),
                                         "max_db": round(float(max(k)), 2), "n": len(k), "over_6db": sum(1 for x in k if x > 6),
                                         "vs_speech_median_db": round(float(np.median(ka)), 1),
                                         "vs_speech_max_db": round(float(max(ka)), 1),
                                         "over_minus40_vs_speech": sum(1 for x in ka if x > -40)}
            print(f"fade {f:g} ms: join click {report['fades'][f'{f:g}']}")
    if a.json:
        a.json.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
