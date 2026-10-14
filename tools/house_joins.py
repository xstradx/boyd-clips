"""How the house long-form's parts join: cold open -> sting -> case-file intro -> body -> outro.

Nathan approved the "flow" opening on 2026-10-12 ("okay and yeah it looks better", before/after
D:/Boyd Clips/thumbfirst/longform_upgrade/intro_flow/fast/before_after_phone.mp4; prototype thumbfirst/intro_fast/).
It replaced the plain concat (each part faded out and the next one started cold) with overlapping joins:

  cold -> sting   the sting starts COLD_TO_STING s before the cold open ends, under the cold open's 0.25 s audio
                  fade; the picture dissolves over COLD_X s. The cold open's picture is cut at the last frame before a
                  caption line whose words are never heard there (cold_hold_s) and held.
  sting -> intro  the courtroom dissolves in over INTRO_X s, STING_VO_IN + PICTURE_LEAD / speed s into the sting; the
                  narration leads it by up to PICTURE_LEAD (entering as the sting's last swell decays). An intro whose
                  second scene comes early in the narration starts its narration later, so its live scene keeps its
                  date and court tag (house_intro.py LIVE_MIN); the picture's entry stays where it is.
  intro -> body   Boyd's first word comes GAP_END s after the narration's last word, over the card (a J-cut); the
                  card dissolves into the hearing over BODY_X s, BODY_X_AFTER s after she starts speaking. The body's
                  audio fades in over BODY_FADE_IN s.
  body -> outro   unchanged (the body fades to the outro's colour, then the outro).

Pure functions: plan() turns the part lengths and the narration's times into marks (seconds in the finished
video), graph() turns the marks into the ffmpeg filter graph the finish runs, parts() into the timeline's part spans
(they overlap now). tighten_pauses() and first_sound() are the two measurements the flow needs (the narration's
sentence pauses, the body's first speech). config `house.joins: concat` restores the old plain concat exactly
(house_intro.py and house_longform.py both read mode()).
"""
from __future__ import annotations

import numpy as np

MODES = ("flow", "concat")
FPS = 30
COLD_TO_STING = 0.30     # the sting starts this long before the cold open's end
COLD_X = 0.20            # cold open -> sting dissolve
STING_VO_IN = 1.95       # sting time where the narration enters (sting_topple's last swell decays 1.95-2.25 s)
PICTURE_LEAD = 1.04      # the narration's lead over the intro's picture, at most (1x s; house_intro.py PRE)
INTRO_X = 0.30           # sting -> intro picture dissolve
GAP_END = 0.38           # the narration's last word -> Boyd's first word
BODY_X_AFTER = 0.25      # the card -> body dissolve starts this long after Boyd's first word
BODY_X = 0.30            # card -> body dissolve
BODY_FADE_IN = 0.12      # the body's audio fades in over this
COLD_FADE = 0.25         # the cold open's audio fade-out (as the concat had it)
BODY_SPEECH_MAX = 1.5    # a measured first-speech later than this is a measuring error, not a pause to keep
AFMT = "aformat=sample_rates=48000:channel_layouts=stereo"
VFMT = "fps=30,format=yuv420p,setsar=1,settb=AVTB"


def mode(cfg=None) -> str:
    """config house.joins: "flow" (the default) or "concat" (the old plain concat, exactly)."""
    if cfg is None:
        from boydclips.config import load_config
        cfg = load_config()
    m = str(cfg.get("house.joins", "flow") or "flow").strip().lower()
    if m not in MODES:
        raise ValueError(f"config house.joins is {m!r}; it must be one of {MODES}")
    return m


# ------------------------------------------------------------------ marks
def plan(cold_s: float, sting_s: float, body_s: float, body_speech_s: float = 0.0, intro: dict | None = None,
         speed: float = 1.12, cold_hold_s: float | None = None) -> dict:
    """The marks of the flow opening, in seconds of the finished video.

    cold_s        the cold open's length; cold_hold_s: cold-open time of the last frame to show (None: its end)
    sting_s       the sting's length
    body_s        the body's length (the file the finish plays, replays included)
    body_speech_s where the body's first speech starts, body time (first_sound())
    intro         None (the plan chose its own opening: no case-file intro), or the intro's sidecar
                  (casefile_intro.json): picture_s (1x), audio_preroll_s (1x seconds of audio before the picture, 0 to
                  PICTURE_LEAD) and narration_s ([first word start, last word end] in 1x audio time; None or missing:
                  no narration)
    speed         the intro plays this much faster than it was made (house_longform INTRO_SPEED)

    Every part's start is on the 30 fps frame grid, so each part's picture and sound start together.
    Returned: sting_start, intro_audio, intro_picture, narration_end (None without narration), body_start (body t=0),
    body_dissolve, body_skip (body time the body's picture enters at), end (the body's end, where the outro starts),
    cold_end, cold_hold, intro_shown (seconds of the intro's picture used), plus the inputs."""
    if cold_s <= COLD_TO_STING + COLD_X:
        raise ValueError(f"joins: the cold open is {cold_s:.2f} s - too short to dissolve into the sting")
    hold = cold_s if cold_hold_s is None else min(max(float(cold_hold_s), 1.0 / FPS), cold_s)
    s0 = _fr(cold_s - COLD_TO_STING)
    j = {"cold_end": cold_s, "cold_hold": hold, "sting_start": s0, "sting_s": sting_s, "body_s": body_s,
         "speed": speed, "intro": None if intro is None else dict(intro)}
    nar = (intro or {}).get("narration_s")
    if intro is None:                                   # sting -> body
        x = _fr(s0 + sting_s - BODY_X)
        j.update(intro_audio=None, intro_picture=None, narration_end=None, intro_shown=0.0, body_start=x,
                 body_dissolve=x, body_speech=0.0)
    elif not nar:                                       # an intro with no narration plays as a clip
        v0 = _fr(s0 + sting_s - INTRO_X)
        a0 = v0 - float(intro.get("audio_preroll_s", 0.0)) / speed
        x = _fr(v0 + float(intro["picture_s"]) / speed - BODY_X)
        j.update(intro_audio=a0, intro_picture=v0, narration_end=None, intro_shown=x + BODY_X - v0, body_start=x,
                 body_dissolve=x, body_speech=0.0)
    else:
        sp = min(max(float(body_speech_s), 0.0), BODY_SPEECH_MAX)
        v0 = _fr(s0 + STING_VO_IN + PICTURE_LEAD / speed)     # the picture's entry is fixed to the sting
        a0 = v0 - float(intro.get("audio_preroll_s", 0.0)) / speed
        vo_end = a0 + float(nar[1]) / speed
        b0 = _fr(vo_end + GAP_END - sp)
        x = _fr(b0 + sp + BODY_X_AFTER)
        j.update(intro_audio=a0, intro_picture=v0, narration_end=vo_end, body_start=b0, body_dissolve=x,
                 body_speech=sp, intro_shown=x + BODY_X - v0)
        if v0 < s0 + COLD_X:
            raise ValueError(f"joins: the intro's picture ({v0:.2f} s) would start inside the cold -> sting dissolve")
        if x < v0 + INTRO_X:
            raise ValueError(f"joins: the body ({x:.2f} s) would dissolve in before the intro has ({v0:.2f} s)")
        if b0 < a0:
            raise ValueError(f"joins: the body ({b0:.2f} s) would start before the narration ({a0:.2f} s)")
    j["body_skip"] = j["body_dissolve"] - j["body_start"]
    j["end"] = j["body_start"] + body_s
    return j


def parts(j: dict, total_s: float | None = None) -> dict:
    """The timeline's part spans (seconds of the finished video). They overlap at the joins: the sting starts under
    the cold open, the intro (heard from its narration, seen until the body has dissolved in) under the sting, the
    body (from its t=0, where Boyd's first word is timed from) under the card. Without an intro the intro span is
    empty at the body's start, as the concat recorded it."""
    s0 = j["sting_start"]
    if j["intro"] is None:
        intro = [j["body_start"], j["body_start"]]
    else:
        intro = [min(j["intro_audio"], j["intro_picture"]), j["body_dissolve"] + BODY_X]
    out = {"cold_open": [0.0, j["cold_end"]], "sting": [s0, s0 + j["sting_s"]], "intro": intro,
           "body": [j["body_start"], j["end"]], "outro": [j["end"], j["end"] if total_s is None else total_s]}
    return {k: [round(a, 3), round(b, 3)] for k, (a, b) in out.items()}


# ------------------------------------------------------------------ the filter graph
def graph(j: dict, *, bug_xy: tuple[int, int], body_fade_at: float, intro_gain_db: float = 0.0,
          inputs: dict | None = None) -> str:
    """The finish's filter graph for these marks, ending in [v][a]. Inputs as house_longform's final command passes
    them: 0 cold open, 1 sting, 2 body, 3 intro (any file when there is none), 4 outro, 5 the TTT bug png.
    body_fade_at: body time where the body fades to the outro's colour (as the concat did)."""
    ix = {"cold": 0, "sting": 1, "body": 2, "intro": 3, "outro": 4, "bug": 5, **(inputs or {})}
    c, s, b, i, o, g = (ix[k] for k in ("cold", "sting", "body", "intro", "outro", "bug"))
    sp = j["speed"]
    end = j["end"]
    fc = [
        # the cold open: picture to its hold frame, held while it dissolves; audio faded out at its end, as before
        f"[{c}:v]fps=30,format=yuv420p,setsar=1,settb=AVTB,trim=0:{j['cold_hold']:.3f},setpts=PTS-STARTPTS,"
        f"tpad=stop_mode=clone:stop_duration=1[jc]",
        f"[{c}:a]{AFMT},afade=t=out:st={j['cold_end'] - COLD_FADE:.3f}:d={COLD_FADE},atrim=0:{j['cold_end']:.3f},"
        f"asetpts=PTS-STARTPTS[jca]",
        f"[{s}:v]scale=1920:1080,setpts=PTS-STARTPTS,{VFMT},tpad=stop_mode=clone:stop_duration=1[js]",
        f"[{s}:a]{AFMT},adelay={_ms(j['sting_start'])}:all=1[jsa]",
        # the body: the bug and the fade to the outro's colour as before; its picture enters at body_skip so picture
        # and sound stay in sync (the body's sound starts at body_start, under the card)
        f"[{b}:v][{g}:v]overlay={int(bug_xy[0])}:{int(bug_xy[1])},fade=t=out:st={body_fade_at:.3f}:d=0.5:color=0x15181D,"
        f"{VFMT},trim=start_frame={round(j['body_skip'] * FPS)},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=1[jb]",
        f"[{b}:a]afade=t=out:st={body_fade_at:.3f}:d=0.5,{AFMT},afade=t=in:d={BODY_FADE_IN},"
        f"adelay={_ms(j['body_start'])}:all=1[jba]",
        f"[jc][js]xfade=transition=fade:duration={COLD_X}:offset={_off(j['sting_start'])}[jx1]",
    ]
    mix = ["[jca]", "[jsa]"]
    if j["intro"] is not None:
        fc += [
            f"[{i}:v]setpts=PTS/{sp},{VFMT},tpad=stop_mode=clone:stop_duration=2,trim=0:{j['intro_shown'] + 0.05:.3f},"
            f"setpts=PTS-STARTPTS[ji]",
            f"[{i}:a]atempo={sp},volume={intro_gain_db:.2f}dB,alimiter=limit=0.84:level=disabled,aresample=48000,"
            f"{AFMT},adelay={_ms(j['intro_audio'])}:all=1[jia]",
            f"[jx1][ji]xfade=transition=fade:duration={INTRO_X}:offset={_off(j['intro_picture'])}[jx2]",
            f"[jx2][jb]xfade=transition=fade:duration={BODY_X}:offset={_off(j['body_dissolve'])},trim=0:{end:.3f},"
            f"setpts=PTS-STARTPTS[jv]",
        ]
        mix.append("[jia]")
    else:
        fc.append(f"[jx1][jb]xfade=transition=fade:duration={BODY_X}:offset={_off(j['body_dissolve'])},"
                  f"trim=0:{end:.3f},setpts=PTS-STARTPTS[jv]")
    mix.append("[jba]")
    fc += [
        # summed, never normalised (each part keeps the level the finish measured for it)
        "".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=longest,apad,atrim=0:{end:.3f},"
        f"asetpts=PTS-STARTPTS[ja]",
        f"[{o}:v]{VFMT}[jo];[{o}:a]{AFMT}[joa]",
        "[jv][ja][jo][joa]concat=n=2:v=1:a=1[v][a]",
    ]
    return ";".join(fc)


def _fr(t: float) -> float:
    """t on the 30 fps frame grid: a part that starts on a frame keeps its picture and its sound together exactly."""
    return round(t * FPS) / FPS


def _off(t: float) -> str:
    """An xfade offset that starts the dissolve on the frame at t (xfade starts at the first frame >= offset)."""
    return f"{t - 0.0005:.4f}"


def _ms(t: float) -> int:
    return max(0, int(round(t * 1000)))


# ------------------------------------------------------------------ measurements
def first_sound(x: np.ndarray, sr: int, db: float = -40.0) -> float:
    """Seconds to the first 10 ms window louder than db dBFS (RMS) in mono float audio x; 0.0 when none is."""
    k = max(1, sr // 100)
    n = len(x) // k
    if n == 0:
        return 0.0
    rms = np.sqrt((np.asarray(x[: n * k], np.float64).reshape(n, k) ** 2).mean(1))
    hot = np.nonzero(20 * np.log10(rms + 1e-12) > db)[0]
    return round(float(hot[0]) * k / sr, 3) if len(hot) else 0.0


def cold_hold(lines: list[tuple[float, float]], pieces: list[tuple[float, float]]) -> float | None:
    """Cold-open time of the last frame to show: the frame before the first caption line that appears inside the
    cold open's last piece with words after its end (never heard there). lines: each caption line's [start, end of
    its last word] and pieces: the cold open's [a, b], both in the body's (rendered) seconds. A line whose words are
    all heard but whose display runs past the cut does not count. None when no line does."""
    if not pieces:
        return None
    pa, pb = pieces[-1]
    acc = sum(b - a for a, b in pieces[:-1])
    late = [a for a, b in lines if pa < a < pb and b > pb + 0.5 / FPS]
    return round(acc + min(late) - pa, 3) if late else None


def tighten_pauses(x: np.ndarray, sr: int, words: list, gap: float = 0.28, xfade: float = 0.01):
    """The pause at each sentence end of a narration take (a word ending in . ? !) shortened to `gap`, every word
    kept. The pause is measured on the audio itself (the longest run of 10 ms frames under -50 dBFS between the
    sentence's last word and the next one, +-0.25 s); silence is removed from its middle, keeping at least 60 ms of
    tail and 40 ms before the onset, with an `xfade` crossfade so the breath tails stay.
    Returns (audio, words with times shifted by what was removed before them, report)."""
    x = np.asarray(x, np.float32)
    k = sr // 100
    n = len(x) // k
    if n == 0 or len(words) < 2:
        return x.copy(), [list(w) for w in words], {"cuts": [], "gaps": []}
    env = 20 * np.log10(np.sqrt((x[: n * k].astype(np.float64).reshape(n, k) ** 2).mean(1)) + 1e-9)
    loud = env > -50
    fps_env = sr / k
    cuts, report = [], []
    for i in range(len(words) - 1):
        if not str(words[i][0]).rstrip('"').endswith((".", "?", "!")):
            continue
        a, b = float(words[i][2]), float(words[i + 1][1])
        lo, hi = max(0, int((a - 0.25) * fps_env)), min(n, int((b + 0.25) * fps_env))
        best, run0 = (0, 0), None
        for f in range(lo, hi):
            if not loud[f]:
                run0 = f if run0 is None else run0
                if f + 1 - run0 > best[1] - best[0]:
                    best = (run0, f + 1)
            else:
                run0 = None
        o, on = best[0] / fps_env, best[1] / fps_env
        g = on - o
        rm = max(0.0, g - gap)
        report.append({"after": words[i][0], "gap_before": round(g, 3), "gap_after": round(g - rm, 3)})
        if rm > 0:
            cuts.append((o + 0.06 + (g - 0.06 - 0.04 - rm) / 2, rm))
    if not cuts:
        return x.copy(), [list(w) for w in words], {"cuts": [], "gaps": report}
    X = max(1, int(xfade * sr))
    fade = np.linspace(0, 1, X, dtype=np.float32)
    y, last = [], 0
    for c0, rm in cuts:
        i0, i1 = int(c0 * sr), int((c0 + rm) * sr)
        seg = x[last:i0].copy()
        if y:                                           # crossfade into the previous piece's tail
            y[-1][-X:] = y[-1][-X:] * (1 - fade) + seg[:X] * fade
            seg = seg[X:]
        y.append(seg)
        last = i1 - X
    seg = x[last:].copy()
    y[-1][-X:] = y[-1][-X:] * (1 - fade) + seg[:X] * fade
    y.append(seg[X:])

    def shift(t):
        return t - sum(rm for c0, rm in cuts if c0 < t)

    new_words = [[w[0], round(shift(float(w[1])), 3), round(shift(float(w[2])), 3)] + list(w[3:]) for w in words]
    return (np.concatenate(y).astype(np.float32), new_words,
            {"cuts": [[round(a, 3), round(r, 3)] for a, r in cuts], "gaps": report})
