"""An evidence-playback segment for a house arc: a recording played in open court, shown on the real court footage.

Built for the dead-bodies arc (Nathan 2026-10-12: "do the dead bodies one with both days stitched together like
henson, the july 28 recording part is the best part"). On July 28 the stream shows only the courtroom camera and the
witness while the State plays the recording, so the house renderer (fixed Boyd/defendant tiles) cannot cut it. This
tool keeps both people on screen the whole time - the defendant listening (left) and the person in the other camera
(right) - plays the real courtroom audio of the recording, and burns word-timed captions from a large-v3 transcript of
that audio. Excerpts are joined with a short dip to dark so skipped time is never hidden. Profanity stays in the
audio and is censored in the captions (spec/CONTENT_SPEC.md section 6).

    python tools/house_recording.py SPEC.json

SPEC: {"out", "source", "offset", "words": words json [{t,e,w}], "excerpts": [[a, b], ...] (source seconds),
       "left": {"box": [x,y,w,h], "label"}, "right": {"box": [...], "label"},
       "title": [line1, line2], "highlight": ["dead", "bodies", "everywhere"]}
Optional (added 2026-10-13 for the July 28 testimony; a spec without them renders exactly as before):
  excerpt as a dict {"a", "b", "tag", "dot": false (no blinking red dot by the tag), "tag_color": "0xFFCD5A",
                     "keep": [[a1, b1], [a2, b2], ...]} - the kept spans inside one complete thought (long pauses
                     trimmed with a hard cut, as the house body trims silences; no dip, the dip still marks skipped
                     time between excerpts); caption lines never run across a trimmed pause
  "layouts": [{"from": t, "left": [x,y,w,h], "right": [x,y,w,h], "skip_frames": 0}, ...] - the camera boxes by
             source time, for a Zoom re-layout inside the segment (a kept span that crosses a "from" is cut there on
             the frame; skip_frames: that many frames from the switch show the first good frame, sound unchanged)
  "threads": 4 (ffmpeg thread cap), "lufs": -14.0 (static gain to that integrated loudness, peaks limited at -1.5 dBTP)
  "lines": "even" - captions as whole sentences split into even lines (the house body's way), not 6-word chunks
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from boydclips.censor import censor as _shared_censor  # noqa: E402
FONTS = ROOT / "assets" / "fonts"
SFX = Path("D:/Boyd Clips/boyd-brand/sfx")
W, H, FPS = 1920, 1080, 30
DIP = 0.35                       # seconds of dip to dark at each excerpt join
TITLE_S = 2.6
CENSOR = {"fuck": "f**k", "fucking": "f***ing", "fucked": "f***ed", "shit": "s**t", "bitch": "b***h"}


def censor(word):
    """Profanity censored by the project's shared censor (src/boydclips/censor.py: plurals, possessives, compounds).
    The old five-word map here left "shit's" bare in the bathroom arc's captions (2026-10-13)."""
    return _shared_censor(word)


def ass_time(t):
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def masked(word, mask):
    core = re.sub(r"[^A-Za-z]", "", word)
    for name, repl in mask.items():
        if core.lower() == name.lower():
            return word.replace(core, repl)
    return word


def build_ass(spec, timeline, path):
    """Caption lines of up to 6 words (or a sentence end), placed on the output timeline; highlight words in red."""
    words = json.loads(Path(spec["words"]).read_text(encoding="utf-8"))
    # a title + masked name reads as plain words ("Detective Zagala" -> "the detective"), no brackets
    # (Nathan 2026-10-12: masked names are left out / never look unfinished)
    mask = spec.get("mask", {})
    for i, w in enumerate(words):
        core = re.sub(r"[^A-Za-z]", "", w["w"])
        if core in mask and i and re.sub(r"[^a-z]", "", words[i - 1]["w"].lower()) in ("detective", "officer", "mr", "ms", "mrs"):
            words[i - 1] = dict(words[i - 1], w="")
    words = [w for w in words if w["w"]]
    hl = {h.lower() for h in spec.get("highlight", [])}
    events = []
    for (a, b), t0, pcs in timeline:
        # each kept piece's output start; a word timed inside a trimmed pause starts at the next piece
        offs, o = [], t0
        for pa, pb, *_r in pcs:
            offs.append(o)
            o += pb - pa

        def piece(x):
            return next((j for j, (pa, pb, *_r) in enumerate(pcs) if x < pb), len(pcs) - 1)
        placed = []
        for w in [w for w in words if a <= w["t"] < b]:
            j = piece(w["t"])
            pa, pb = pcs[j][0], pcs[j][1]
            placed.append(dict(w, _s=offs[j] + (max(w["t"], pa) - pa), _o=offs[j], _pa=pa, _pb=pb))
        if spec.get("lines") == "even":
            # whole sentences (a change of speaker, when the words carry one, or a 1.5 s gap also ends one), each
            # split into even lines of at most 7 words / 44 characters, preferring a comma near each split, so a
            # question never leaves its last word alone on a line
            sent = []
            for w in placed:
                if sent and ((w.get("s") and sent[-1].get("s") and w["s"] != sent[-1]["s"])
                             or w["_s"] - (sent[-1]["_o"] + min(sent[-1]["e"], sent[-1]["_pb"]) - sent[-1]["_pa"]) > 1.5):
                    events += even_lines(sent)
                    sent = []
                sent.append(w)
                if w["w"].endswith((".", "?", "!")) and w["w"].lower() not in ("mr.", "mrs.", "ms.", "dr."):
                    events += even_lines(sent)
                    sent = []
            if sent:
                events += even_lines(sent)
            continue
        line = []
        for w in placed:
            line.append(w)
            if len(line) >= 6 or w["w"].endswith((".", "?", "!", ",")):
                events.append(line)
                line = []
        if line:
            events.append(line)
    out = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
           "MarginR, MarginV, Encoding",
           "Style: Cap,Archivo,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,1,0,0,0,100,100,0,0,1,4,2,2,80,80,90,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    starts = [line[0]["_s"] for line in events]
    for i, line in enumerate(events):
        s = starts[i]
        last = line[-1]
        e = last["_o"] + (min(last["_pb"], last["e"] + 0.35) - last["_pa"])
        if i + 1 < len(events):
            e = min(e, starts[i + 1])          # one caption line at a time: ASS stacks overlapping events
        mask = spec.get("mask", {})
        txt = " ".join("{\\c&H3C3CFF&}" + censor(masked(w["w"], mask)) + "{\\c&HFFFFFF&}"
                       if re.sub(r"[^a-z]", "", w["w"].lower()) in hl else censor(masked(w["w"], mask)) for w in line)
        out.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Cap,,0,0,0,,{txt}")
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


def even_lines(sent, max_words=7, max_chars=44):
    """One sentence as the fewest even caption lines within max_words / max_chars, a comma near a split preferred."""
    n = len(sent)
    k = -(-n // max_words)
    while True:
        cuts, start = [], 0
        for j in range(1, k):
            ideal = round(n * j / k)
            near = [i for i in range(max(start + 1, ideal - 2), min(n - 1, ideal + 2) + 1) if sent[i - 1]["w"][-1:] == ","]
            cut = min(near, key=lambda i: abs(i - ideal)) if near else max(ideal, start + 1)
            cuts.append(cut)
            start = cut
        bounds = [0] + cuts + [n]
        lines = [sent[bounds[i]:bounds[i + 1]] for i in range(k)]
        if k >= n or all(len(" ".join(w["w"] for w in ln)) <= max_chars for ln in lines):
            return [ln for ln in lines if ln]
        k += 1


def half(src_label, box):
    """ffmpeg chain for one half: crop the camera, clean and upscale it to 960x1080 (cover)."""
    x, y, w, h = box
    return (f"crop={w}:{h}:{x}:{y},hqdn3d=2:2:4:4,scale=960:1080:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop=960:1080,unsharp=5:5:0.7")


def grid(t, off):
    """A source second on the source's frame grid (piece edges must be whole frames so picture and sound stay equal)."""
    return off + round((t - off) * FPS) / FPS


def layout_at(spec, t):
    """The two camera boxes in force at source second t."""
    cur = None
    for lay in sorted(spec.get("layouts") or [], key=lambda x: float(x.get("from", 0))):
        if t >= float(lay.get("from", 0)) - 1e-6:
            cur = lay
    if cur is None:
        return spec["left"]["box"], spec["right"]["box"]
    return cur["left"], cur["right"]


def pieces_of(spec, keep, off):
    """[(pa, pb, left_box, right_box, cut_before, skip)]: the kept spans split at each layout change; cut_before is
    True where time was removed just before the piece (a trimmed pause), False at a layout split (continuous sound);
    skip is the layout's "skip_frames" for a piece that starts on its switch (Zoom draws a re-laid-out tile black for a
    frame: those frames show the first good one instead, the sound runs on)."""
    lays = [x for x in spec.get("layouts") or [] if float(x.get("from", 0)) > 0]
    switches = {grid(float(x["from"]), off): int(x.get("skip_frames", 0)) for x in lays}
    out = []
    for k, (pa, pb) in enumerate(keep):
        pa, pb = grid(pa, off), grid(pb, off)
        cuts = [pa] + sorted(s for s in switches if pa < s < pb) + [pb]
        for j in range(len(cuts) - 1):
            lb, rb = layout_at(spec, (cuts[j] + cuts[j + 1]) / 2)
            out.append((cuts[j], cuts[j + 1], lb, rb, k > 0 and j == 0, switches.get(cuts[j], 0)))
    return out


def measure_lufs(path, threads):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *threads, "-f", "concat", "-safe", "0", "-i", str(path),
                        "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    if not m:
        raise SystemExit(f"loudness not measured: {r.stderr[-400:]}")
    return float(m[-1])


def main(spec_path):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    out = Path(spec["out"])
    work = out.with_suffix("")
    work.mkdir(parents=True, exist_ok=True)
    src, off = spec["source"], float(spec["offset"])
    raw = spec["excerpts"]
    exc = [(float(e["a"]), float(e["b"])) if isinstance(e, dict) else tuple(map(float, e)) for e in raw]
    tags = [(e.get("tag") if isinstance(e, dict) else spec.get("tag", "RECORDING PLAYED IN COURT")) for e in raw]
    th = ["-threads", str(int(spec["threads"]))] if spec.get("threads") else []
    # kept pieces per excerpt: a plain excerpt (no "keep", no "layouts") is one piece with the spec's two boxes and is
    # rendered exactly as before; otherwise every edge sits on the source frame grid
    plain = [not (isinstance(e, dict) and e.get("keep")) and not spec.get("layouts") for e in raw]
    pcs_all = []
    for e, (a, b), pl in zip(raw, exc, plain):
        if pl:
            pcs_all.append([(a, b, spec["left"]["box"], spec["right"]["box"], False, 0)])
            continue
        keep = [tuple(map(float, k)) for k in ((e.get("keep") if isinstance(e, dict) else None) or [[a, b]])]
        bad = (any(k1 <= k0 for k0, k1 in keep) or any(keep[i + 1][0] < keep[i][1] for i in range(len(keep) - 1))
               or keep[0][0] < a - 1e-6 or keep[-1][1] > b + 1e-6)
        if bad:
            raise SystemExit(f"excerpt {a}-{b}: keep spans must be in order, inside the excerpt: {keep}")
        pcs_all.append(pieces_of(spec, keep, off))
    # output timeline: title, then each excerpt with a dip between
    title_s = TITLE_S if spec.get("title") else 0.0      # no title: a bare excerpt (the arc's cold open)
    # the dip clip is whole frames (0.35 s -> 11 frames) and the concat keeps sound on the picture, so a frame-exact
    # spec places its captions on the dip's real length (a plain spec keeps its old timing)
    dip_t = DIP if all(plain) else -(-round(DIP * FPS * 1000) // 1000) / FPS
    timeline, t = [], title_s
    for i, ((a, b), pcs) in enumerate(zip(exc, pcs_all)):
        timeline.append(((a, b), t, pcs))
        t += sum(pb - pa for pa, pb, *_r in pcs) + (dip_t if i < len(exc) - 1 else 0)
    total = t
    ass = work / "recording.ass"
    build_ass(spec, timeline, ass)
    # one clip per excerpt (two halves side by side + labels), then concat with dips, then captions
    parts = []
    L, R = spec["left"], spec["right"]
    zoom = f"zoompan=z='min(1.0+0.0006*on,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"
    for i, ((a, b), pcs, pl) in enumerate(zip(exc, pcs_all, plain)):
        p = work / f"ex{i}.mp4"
        if pl:
            fc = (f"[0:v]split[l][r];[l]{half('l', L['box'])}[lv];[r]{half('r', R['box'])}[rv];"
                  f"[lv][rv]hstack,drawbox=x=958:y=0:w=4:h=1080:color=black@0.9:t=fill,"
                  f"{zoom}[v];"
                  f"[0:a]afade=t=in:d=0.08,afade=t=out:st={b - a - 0.12:.3f}:d=0.12[a]")
            ss, span, frames = a, b - a, []
        else:
            # the kept pieces, each with the boxes of its layout, joined by hard cuts (a 12 ms fade either side of a
            # trimmed pause, none at a layout split where the sound is continuous); one push-in over the excerpt
            ss = pcs[0][0]
            dur = sum(pb - pa for pa, pb, *_r in pcs)
            chains, cat = [], ""
            for j, (pa, pb, lb, rb, cut, skip) in enumerate(pcs):
                s0, s1 = pa - ss, pb - ss
                fi = ",afade=t=in:d=0.012" if cut else ""
                fo = f",afade=t=out:st={s1 - s0 - 0.012:.4f}:d=0.012" if j + 1 < len(pcs) and pcs[j + 1][4] else ""
                hold = f",tpad=start_mode=clone:start_duration={skip / FPS:.4f}" if skip else ""
                chains.append(f"[0:v]trim=start={s0 + skip / FPS:.4f}:end={s1:.4f},setpts=PTS-STARTPTS{hold},"
                              f"split[l{j}][r{j}];"
                              f"[l{j}]{half('l', lb)}[lv{j}];[r{j}]{half('r', rb)}[rv{j}];[lv{j}][rv{j}]hstack[v{j}];"
                              f"[0:a]atrim=start={s0:.4f}:end={s1:.4f},asetpts=PTS-STARTPTS{fi}{fo}[a{j}]")
                cat += f"[v{j}][a{j}]"
            fc = (";".join(chains) + f";{cat}concat=n={len(pcs)}:v=1:a=1[vc][ac];"
                  f"[vc]drawbox=x=958:y=0:w=4:h=1080:color=black@0.9:t=fill,{zoom}[v];"
                  f"[ac]afade=t=in:d=0.08,afade=t=out:st={dur - 0.12:.3f}:d=0.12[a]")
            span, frames = pcs[-1][1] - ss + 0.5, ["-frames:v", str(round(dur * FPS)), "-t", f"{dur:.4f}"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", *th, "-ss", f"{ss - off:.3f}", "-t", f"{span:.3f}", "-i", src,
                        "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "h264_nvenc", "-preset", "p5",
                        "-rc", "constqp", "-qp", "14", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-ar", "48000",
                        "-ac", "2", *frames, str(p)], check=True)
        parts.append(p)
    # title over the first frame of excerpt 0, blurred; then the excerpts with dips (dark frames + room tone at -30 dB)
    title = work / "title.mp4"
    l1, l2 = spec.get("title") or ("", "")
    fnt = (FONTS / "TTTHeadline-Regular.ttf").as_posix().replace(":", "\\:")
    arch = (FONTS / "Archivo-Var.ttf").as_posix().replace(":", "\\:")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *th, "-i", str(parts[0]), "-i", str(SFX / "sfx_whoosh.mp3"),
                    "-filter_complex",
                    f"[0:v]trim=end_frame=1,loop=loop={int(TITLE_S * FPS)}:size=1,setpts=N/{FPS}/TB,gblur=sigma=18,"
                    f"eq=brightness=-0.25,"
                    f"drawtext=fontfile='{fnt}':text='{l1}':fontsize=150:fontcolor=white:x=(w-tw)/2:y=(h/2)-150:"
                    f"alpha='min(1,t/0.3)',"
                    f"drawtext=fontfile='{arch}':text='{l2}':fontsize=58:fontcolor=0xFFCD5A:x=(w-tw)/2:y=(h/2)+40:"
                    f"alpha='min(1,max(0,(t-0.25)/0.3))',"
                    f"drawbox=x=(w/2)-260:y=(h/2)-118:w=34:h=34:color=red:t=fill:enable='gte(t,0.2)*lt(mod(t,1),0.6)'[v];"
                    f"[1:a]volume=-6dB,apad,atrim=0:{TITLE_S},aformat=sample_rates=48000:channel_layouts=stereo[a]",
                    "-map", "[v]", "-map", "[a]", "-t", f"{TITLE_S}", "-r", str(FPS), "-c:v", "h264_nvenc",
                    "-preset", "p5", "-rc", "constqp", "-qp", "14", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le",
                    str(title)], check=True)
    dip = work / "dip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *th, "-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r={FPS}:d={DIP}",
                    "-f", "lavfi", "-i", f"anoisesrc=c=pink:a=0.003:d={DIP}:r=48000", "-ac", "2",
                    "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "14", "-pix_fmt", "yuv420p",
                    "-c:a", "pcm_s16le", str(dip)], check=True)
    seq = [title] if title_s else []
    for i, p in enumerate(parts):
        seq.append(p)
        if i < len(parts) - 1:
            seq.append(dip)
    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in seq), encoding="utf-8")
    lbl = (f"drawtext=fontfile='{arch}':text='{L['label']}':fontsize=44:fontcolor=white:box=1:boxcolor=black@0.6:"
           f"boxborderw=14:x=40:y=40:enable='gte(t,{title_s})',"
           f"drawtext=fontfile='{arch}':text='{R['label']}':fontsize=44:fontcolor=white:box=1:boxcolor=black@0.6:"
           f"boxborderw=14:x=1000:y=40:enable='gte(t,{title_s})',"
           "")
    for ((a, b), t0, pcs), tag, e in zip(timeline, tags, raw):      # the tag only while that excerpt plays
        if not tag:
            continue
        ed = e if isinstance(e, dict) else {}
        win = f"between(t,{t0:.3f},{t0 + sum(pb - pa for pa, pb, *_r in pcs):.3f})"
        dot = ed.get("dot", True)                     # the blinking red dot marks recorded evidence
        if dot:
            lbl += f",drawbox=x=40:y=126:w=26:h=26:color=red:t=fill:enable='{win}*lt(mod(t,1),0.6)'"
        lbl += (f",drawtext=fontfile='{arch}':text='{tag}':fontsize=36:fontcolor={ed.get('tag_color', '0xFF5A50')}:"
                f"box=1:boxcolor=black@0.6:boxborderw=10:x={80 if dot else 40}:y=122:enable='{win}'")
    lbl = lbl.replace(",,", ",").rstrip(",")
    af = []
    if spec.get("lufs") is not None:
        gain = float(spec["lufs"]) - measure_lufs(lst, th)
        af = ["-af", f"volume={gain:.2f}dB,alimiter=limit={10 ** (-1.5 / 20):.4f}:level=0:latency=1"]
        print(f"loudness: gain {gain:+.2f} dB to {float(spec['lufs']):.1f} LUFS")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *th, "-f", "concat", "-safe", "0", "-i", str(lst), *af,
                    "-vf", f"{lbl},subtitles='{ass.as_posix().replace(':', chr(92) + ':')}':fontsdir="
                    f"'{FONTS.as_posix().replace(':', chr(92) + ':')}'",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS), *th,
                    "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", str(out)], check=True)
    print(f"{out} ({total:.2f} s planned)")


if __name__ == "__main__":
    main(sys.argv[1])
