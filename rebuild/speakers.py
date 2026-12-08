"""Who is talking, per moment, from the picture (mouth motion at each face) - used to frame the speaker.

Zoom's green "talker" border is NOT trusted (in this footage the room tile can be green while the judge talks). Instead,
for every face we track how much the mouth region changes between frames, minus how much the upper face (brows/eyes)
changes (head and compression motion), smoothed over ~0.4 s. A person is "talking" when that score is clearly above their
own quiet level. The decision is turned into phrase-boundary switches with a minimum dwell, so framing never ping-pongs."""
from __future__ import annotations
import subprocess
from pathlib import Path
import numpy as np
import lib

FPS = 12.5


def _frames(src: Path, a: float, b: float, fps=FPS):
    pr = lib.probe(src)
    W, H = pr["width"], pr["height"]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src), "-vf", f"fps={fps}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    while True:
        buf = p.stdout.read(W * H)
        if len(buf) < W * H:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W)
    p.wait()


def _rois(box):
    x0, y0, x1, y1 = box
    fw, fh = x1 - x0, y1 - y0
    mouth = (int(x0 + 0.2 * fw), int(y0 + 0.58 * fh), int(x1 - 0.2 * fw), int(y1 + 0.08 * fh))
    upper = (int(x0 + 0.1 * fw), int(y0), int(x1 - 0.1 * fw), int(y0 + 0.42 * fh))
    return mouth, upper


def mouth_scores(src: Path, a: float, b: float, people: dict[str, tuple]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """people: {name: (x0,y0,x1,y1) in source px}. Returns times (s from a) and a smoothed score per person."""
    prev = None
    raw = {k: [] for k in people}
    rois = {k: _rois(v) for k, v in people.items()}
    n = 0
    for g in _frames(src, a, b):
        g = g.astype(np.float32)
        if prev is not None:
            for k, (m, u) in rois.items():
                dm = np.abs(g[m[1]:m[3], m[0]:m[2]] - prev[m[1]:m[3], m[0]:m[2]]).mean()
                du = np.abs(g[u[1]:u[3], u[0]:u[2]] - prev[u[1]:u[3], u[0]:u[2]]).mean()
                raw[k].append(max(0.0, dm - 0.5 * du))
        else:
            for k in rois:
                raw[k].append(0.0)
        prev = g
        n += 1
    t = np.arange(n) / FPS
    k5 = max(1, int(0.4 * FPS))
    sm = {k: np.convolve(np.array(v, np.float32), np.ones(k5) / k5, mode="same") for k, v in raw.items()}
    return t, sm


def talking(t: np.ndarray, sm: dict[str, np.ndarray], quiet: dict[str, float] | None = None, ratio=1.6, floor=0.35):
    """Per sample: the name of the person talking, or None. `quiet` = each person's quiet level (e.g. 25th percentile over
    the whole scene); falls back to this window's own."""
    names = list(sm)
    q = {k: (quiet or {}).get(k, float(np.percentile(sm[k], 25))) for k in names}
    out = []
    for i in range(len(t)):
        best, bs = None, 0.0
        for k in names:
            lvl = max(sm[k][i], 0.0)
            rel = lvl / max(q[k], floor)
            if lvl > floor and rel > ratio and rel > bs:
                best, bs = k, rel
        out.append(best)
    return out


def phrase_labels(t_labels, words: list[dict], t0: float, min_dwell=1.4, default="room0"):
    """Turn per-sample talkers into one speaker per word, then into runs that only switch at word gaps and last at least
    `min_dwell` s. words: [{'start','end'}] in the same time base as t0 + sample time. Returns per-word names."""
    if not words:
        return []
    def at(tt):
        i = int(round((tt - t0) * FPS))
        return t_labels[i] if 0 <= i < len(t_labels) else None
    per = []
    for w in words:
        votes = {}
        tt = w["start"]
        while tt <= w["end"]:
            v = at(tt)
            if v:
                votes[v] = votes.get(v, 0) + 1
            tt += 1 / FPS
        per.append(max(votes, key=votes.get) if votes else None)
    # fill unknowns with the previous known, then the next known, then default
    last = None
    for i, v in enumerate(per):
        if v is None:
            per[i] = last
        else:
            last = v
    nxt = None
    for i in range(len(per) - 1, -1, -1):
        if per[i] is None:
            per[i] = nxt
        else:
            nxt = per[i]
    per = [v or default for v in per]
    # enforce minimum dwell: absorb short runs into the previous run
    runs = []
    for i, v in enumerate(per):
        if runs and runs[-1][0] == v:
            runs[-1][2] = i
        else:
            runs.append([v, i, i])
    k = 1
    while k < len(runs):
        v, i0, i1 = runs[k]
        dur = words[i1]["end"] - words[i0]["start"]
        if dur < min_dwell and (k + 1 >= len(runs) or True):
            runs[k - 1][2] = i1
            runs.pop(k)
            if k < len(runs) and runs[k][0] == runs[k - 1][0]:
                runs[k - 1][2] = runs[k][2]
                runs.pop(k)
            continue
        k += 1
    out = [None] * len(words)
    for v, i0, i1 in runs:
        for i in range(i0, i1 + 1):
            out[i] = v
    return out


# ---------------------------------------------------------------- diarization (voices) mapped onto faces (mouths)
_XV = {}


def _xvec_model():
    if "m" not in _XV:
        from transformers import AutoFeatureExtractor, WavLMForXVector
        _XV["fe"] = AutoFeatureExtractor.from_pretrained("microsoft/wavlm-base-plus-sv")
        _XV["m"] = WavLMForXVector.from_pretrained("microsoft/wavlm-base-plus-sv").eval()
    return _XV


SAME_VOICE = 0.85
OVERRIDE = 9.0   # per-chunk mouth override disabled: body motion made it worse than the voice clusters


def _chunks(words, max_gap=0.35, max_len=3.0, min_len=0.6):
    """Group consecutive words into utterance chunks [(i0, i1, t0, t1)] (word indices inclusive)."""
    out, i0 = [], 0
    for i in range(1, len(words) + 1):
        brk = i == len(words) or words[i]["start"] - words[i - 1]["end"] > max_gap or words[i]["end"] - words[i0]["start"] > max_len
        if brk:
            t0, t1 = words[i0]["start"], words[i - 1]["end"]
            if t1 - t0 >= min_len:
                out.append((i0, i - 1, t0, t1))
            i0 = i
    return out


def diarize(src: Path, a: float, b: float, words: list[dict], work: Path, k=5, mouth=None) -> list[str]:
    """One speaker name per word in `words` (source seconds): 'judge', 'room0', 'room1', ... Voices are clustered with a
    WavLM x-vector model; each voice cluster is then matched to the face whose mouth moves most while that voice talks."""
    import json, torch, soundfile as sf
    from scipy.optimize import linear_sum_assignment
    from sklearn.cluster import AgglomerativeClustering
    work.mkdir(parents=True, exist_ok=True)
    cache = work / f"diar_{int(a)}_{int(b)}.json"
    key = {"n": len(words), "a": a, "b": b, "v": 5, "k": k}
    if cache.exists():
        d = json.loads(cache.read_text())
        if d.get("key") == key:
            return d["labels"]
    wavp = work / f"diar_{int(a)}_{int(b)}.wav"
    lib.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(src), "-vn", "-ac", "1",
             "-ar", "16000", "-c:a", "pcm_s16le", str(wavp)])
    y, sr = sf.read(str(wavp), dtype="float32")
    X = _xvec_model()
    ch0 = _chunks(words)
    ch, embs = [], []
    for i0, i1, t0, t1 in ch0:
        seg = y[max(0, int((t0 - a) * sr)):int((t1 - a) * sr)]
        if len(seg) < int(0.3 * sr):
            continue
        ch.append((i0, i1, t0, t1))
        inp = X["fe"](seg, sampling_rate=sr, return_tensors="pt")
        with torch.inference_mode():
            e = X["m"](**inp).embeddings[0]
        embs.append(torch.nn.functional.normalize(e, dim=-1).numpy())
    embs = np.stack(embs)
    k = max(1, min(k, len(embs)))
    cl = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(embs) if k > 1 else np.zeros(len(embs), int)
    names = list(mouth[1]) if mouth else []
    t_m, sm = mouth if mouth else (None, {})
    p90 = {n: float(np.percentile(sm[n], 90)) or 1.0 for n in names}
    # per-chunk visual evidence: mouth motion of each person while this chunk is spoken, in units of their own p90
    V = np.array([[float(np.mean(sm[n][int((t0 - a) * FPS):int((t1 - a) * FPS) + 1])) / p90[n] for n in names]
                  for (_, _, t0, t1) in ch]) if names else np.zeros((len(ch), 0))
    dur = np.array([t1 - t0 for (_, _, t0, t1) in ch])
    Vc = V - (V * dur[:, None]).sum(0, keepdims=True) / dur.sum()      # remove each person's baseline
    # Voices first: clusters whose centroids are nearly the same voice (same speaker, normal vs raised/soft) are ONE speaker.
    cent = np.stack([embs[cl == c].mean(0) for c in range(k)])
    cent /= np.linalg.norm(cent, axis=1, keepdims=True) + 1e-9
    grp = list(range(k))
    def find(x):
        while grp[x] != x:
            x = grp[x]
        return x
    for i in range(k):
        for j in range(i + 1, k):
            if float(cent[i] @ cent[j]) >= SAME_VOICE:
                grp[find(j)] = find(i)
    gid = np.array([find(c) for c in cl])
    # then faces: which person's mouth moves while this voice talks (median, outliers clipped: body motion is not talking)
    Vk = np.clip(V, 0, 1.3)
    cname, small = {}, set()
    for g in set(gid.tolist()):
        m = gid == g
        if names and dur[m].sum() >= 15.0:
            med = np.array([np.median(Vk[m][:, j]) for j in range(len(names))]) - np.array([np.median(Vk[:, j]) for j in range(len(names))])
            cname[g] = names[int(np.argmax(med))]
        else:
            small.add(g)
    for g in small:                                     # tiny voice group: decide chunk by chunk from mouths
        cname[g] = None
    cl = gid
    score = Vc
    lab = [None] * len(words)
    for n_, ((i0, i1, t0, t1), c) in enumerate(zip(ch, cl)):
        nm = cname[int(c)] or (names[int(np.argmax(Vc[n_]))] if names else "judge")
        if names and nm in names:                      # a chunk whose own mouths clearly disagree with its voice cluster
            j_best, j_cur = int(np.argmax(Vc[n_])), names.index(nm)
            if j_best != j_cur and Vc[n_][j_best] - Vc[n_][j_cur] > OVERRIDE and Vc[n_][j_best] > 0.3:
                nm = names[j_best]
        for i in range(i0, i1 + 1):
            lab[i] = nm
    # words in chunks too short to embed: take the neighbour's label
    last = None
    for i in range(len(lab)):
        if lab[i] is None:
            lab[i] = last
        else:
            last = lab[i]
    nxt = None
    for i in range(len(lab) - 1, -1, -1):
        if lab[i] is None:
            lab[i] = nxt
        else:
            nxt = lab[i]
    lab = [v or "judge" for v in lab]
    cache.write_text(json.dumps({"key": key, "labels": lab, "clusters": {str(i): cname[i] for i in cname},
                                 "names": names}))
    return lab
