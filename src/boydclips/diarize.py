"""Who is talking - Judge Boyd, or the person in front of her.

Captions in the approved Thompson short move to the speaker's half of the
frame. ASS supports that per Dialogue line via MarginV, and build_ass already
takes `turns` + `slot_margins`; the missing piece was ever knowing who is
speaking. v3 got it by hand-writing the turns for four beats.

WHAT WAS TRIED FIRST, and why it is not used:

  * Zoom's active-speaker highlight. detect_tile_crops insets every tile
    specifically to crop off "a bright green rectangle drawn just inside the
    tile border", so the signal ought to be in the pixels for free. Measured on
    RzjGikNbHMA with scripts/probe_speaker_highlight.py across 10 frames:
    green-dominance 0.0000 on BOTH tiles at every sample. The court's recording
    does not carry the highlight. Not usable.

  * pyannote / WhisperX. The right tool, and both need torch (~2.5GB) plus
    gated HuggingFace weights. Not installed here.

  * MFCC + 2-way agglomerative clustering, using only librosa and sklearn,
    which were already installed. Built and REJECTED on measurement. Checked
    against the transcript on RzjGikNbHMA:8485 it put "I thought it was
    discovery, but it may be plea deadline, **Judge**" and "We're going to have
    an investigator appointed, **Judge**" in Boyd's slot - both are counsel
    addressing her. MFCC captures channel and loudness as much as voice, and a
    docket has four speakers (judge, defendant, defence, State), so forcing two
    clusters splits on the wrong axis. Kept in git history; do not rebuild it.

WHAT THIS DOES INSTEAD. SpeechBrain's ECAPA-TDNN speaker encoder - the same
class of model as pyannote's, trained on VoxCeleb, but ungated and pure torch.
It emits a 192-d embedding per window that encodes WHO is speaking rather than
what the audio looks like. Windows are then clustered and smoothed.

Installed on CPU torch. pyannote and Resemblyzer were both attempted first and
both failed on this machine: pyannote needs gated HuggingFace weights, and
Resemblyzer depends on webrtcvad, which has no wheel for Python 3.14 and needs
a C toolchain to build.

Assignment of cluster -> person does NOT use pitch. Judge Boyd is female and
most defendants are male, so f0 looks like a free answer and is a trap: it
inverts on every female defendant, and this docket has several (Ganal, Gyos,
Diamond Garcia). The rule used instead is the one this repo already relies on
in dialogue_metrics.py - **Boyd runs the room and speaks most** - which holds
regardless of who is in front of her.

HONEST LIMITS. This is clustering, not speaker recognition. It has no model of
either voice, so it will mislabel when a third person speaks at length (an
attorney, a probation officer testifying), and short interjections inside
another speaker's turn get absorbed by the smoothing. It is good enough to put
captions on the right half of the screen and not good enough to caption a name.

2026-09-28: `diarize()` (whole file, "the bigger cluster is Boyd") is kept for
the legacy routes only. It mislabels whenever the defendant or an attorney
talks more than Boyd in the file. The Short uses `attribute_words()`, which
ties the voices to FACES: Boyd's tile is known by face recognition
(short_tiles), so the windows where her lips move and the defendant's do not
seed "Boyd's voice", the opposite windows seed "the other voice", and every
speech window is then labelled by the ECAPA embedding nearest to those seeds.
Turn markers (">>") hold one speaker per turn. The method, the unknown share
and any diarisation failure are returned for the manifest - never skipped.

Three speakers, not two (2026-09-28): "not Boyd" is not "the defendant".
Counsel, the clerk, probation and family were all labelled defendant, and the
Short editor treated a lawyer's "he used a crowbar to get into the church" as
his line. `split_third_voice` names the defendant's voice from the windows
where HIS lips move, and a non-Boyd window far from that voice while his
lips are still is "other".
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import tempfile
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

log = logging.getLogger("boydclips.diarize")


def _patch_speechbrain_lazy_import() -> None:
    """Work around a SpeechBrain 1.1.0 crash on Python 3.14.

    from_hparams calls inspect.stack() to find its caller. On 3.14 that walk
    touches SpeechBrain's LazyModule.__getattr__ for the optional k2_fsa
    integration, which tries to import k2, which is not installed — and the
    whole call dies with "Lazy import of LazyModule(...k2_fsa) failed".

    The real defect is the exception TYPE. inspect asks `hasattr(module,
    '__file__')`, and hasattr only swallows AttributeError — LazyModule raises
    ImportError, which propagates and kills the caller. Seeding module names
    was tried first and is whack-a-mole: k2_fsa, then
    integrations.huggingface.wordemb, and so on for every optional extra.

    So convert the exception instead. A lazy module whose optional dependency
    is absent genuinely does not have the attribute, and AttributeError is what
    "does not have it" means — inspect then skips the frame and moves on. Real
    attribute access on a real lazy module is untouched.

    The version matrix is why this exists rather than a pin: 1.1.0 is the only
    release that works with torchaudio 2.11 (1.0.2 calls
    torchaudio.list_audio_backends, removed in 2.x), and 1.1.0 is the one that
    carries the lazy-import shim.
    """
    try:
        from speechbrain.utils import importutils
    except Exception:                                     # pragma: no cover
        return
    lazy = getattr(importutils, "LazyModule", None)
    if lazy is None or getattr(lazy, "_boyd_patched", False):
        return

    original = lazy.__getattr__

    def __getattr__(self, attr):                          # noqa: N807
        try:
            return original(self, attr)
        except ImportError as exc:
            raise AttributeError(attr) from exc

    lazy.__getattr__ = __getattr__
    lazy._boyd_patched = True

BOYD = "boyd"
DEFENDANT = "defendant"

WIN_S = 0.75          # analysis window
HOP_S = 0.25          # window hop
SMOOTH_WIN = 7        # median-filter width, in hops (~1.75s)
MIN_TURN_S = 0.8      # turns shorter than this are absorbed into the neighbour


def _extract_wav(source: Path, out: Path, sr: int = 16000) -> Path:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(source),
         "-ac", "1", "-ar", str(sr), "-vn", str(out)],
        check=True, capture_output=True, timeout=900,
    )
    return out


def diarize(source: Path, sr: int = 16000) -> list[tuple[float, str]]:
    """Return [(start_seconds, speaker), ...] over the whole file.

    Times are in the file's own timeline. The caller maps them onto the short's
    edited timeline the same way it maps words.
    """
    import librosa
    import numpy as np
    import torch
    from sklearn.cluster import AgglomerativeClustering

    _patch_speechbrain_lazy_import()
    from speechbrain.inference.speaker import EncoderClassifier

    with tempfile.TemporaryDirectory(prefix="boyd-diar-") as td:
        wav = _extract_wav(source, Path(td) / "a.wav", sr)
        y, sr = librosa.load(str(wav), sr=sr, mono=True)

    win = int(WIN_S * sr)
    hop = int(HOP_S * sr)
    if len(y) < win * 2:
        return []

    starts, chunks = [], []
    for i in range(0, len(y) - win, hop):
        seg = y[i:i + win]
        # Silence carries no voice; embedding it would create a third group and
        # scatter the turn boundaries.
        if float(np.sqrt(np.mean(seg ** 2))) < 0.008:
            continue
        chunks.append(seg)
        starts.append(i / sr)

    if len(chunks) < 8:
        log.info("  diarize: too little speech to cluster (%d windows)", len(chunks))
        return []

    from speechbrain.utils.fetching import LocalStrategy

    encoder = EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb",
        savedir=str(Path(__file__).resolve().parents[2] / "assets" / "ecapa"),
        run_opts={"device": "cpu"},
        # Windows refuses symlinks without Developer Mode or admin, and
        # from_hparams symlinks the checkpoint out of the HF cache by default —
        # WinError 1314. COPY costs ~80MB of disk once and needs no privilege.
        local_strategy=LocalStrategy.COPY,
    )
    embs = []
    for k in range(0, len(chunks), 64):          # batched; CPU, so keep it small
        batch = torch.tensor(np.stack(chunks[k:k + 64]), dtype=torch.float32)
        with torch.no_grad():
            e = encoder.encode_batch(batch).squeeze(1)
        embs.append(e.cpu().numpy())
    X = np.concatenate(embs, axis=0).astype(np.float64)

    # Cosine geometry: speaker embeddings are trained so that the ANGLE between
    # two vectors encodes same-speaker-or-not. Clustering on raw Euclidean
    # distance would let loudness, which lives in the magnitude, leak back in —
    # the exact failure the MFCC version had.
    X /= (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    labels = AgglomerativeClustering(
        n_clusters=2, metric="cosine", linkage="average"
    ).fit_predict(X)

    # Median smoothing. Raw per-window labels flicker on breaths and plosives;
    # a caption that changes side for 250ms reads as a glitch, not as dialogue.
    sm = labels.copy()
    half = SMOOTH_WIN // 2
    for i in range(len(labels)):
        lo, hi = max(0, i - half), min(len(labels), i + half + 1)
        sm[i] = int(np.round(np.median(labels[lo:hi])))

    # Which cluster is the judge: the one holding the most speech. Not pitch -
    # see the module docstring.
    totals = {c: int((sm == c).sum()) for c in (0, 1)}
    boyd_cluster = max(totals, key=lambda c: totals[c])
    who = {boyd_cluster: BOYD, 1 - boyd_cluster: DEFENDANT}

    turns: list[tuple[float, str]] = []
    for t, lab in zip(starts, sm):
        name = who[int(lab)]
        if not turns or turns[-1][1] != name:
            turns.append((float(t), name))

    # Drop turns too short to be real, then re-merge equal neighbours.
    pruned: list[tuple[float, str]] = []
    for i, (t, name) in enumerate(turns):
        end = turns[i + 1][0] if i + 1 < len(turns) else starts[-1] + WIN_S
        if end - t < MIN_TURN_S and pruned:
            continue
        if pruned and pruned[-1][1] == name:
            continue
        pruned.append((t, name))

    log.info("  diarize: %d turns (%d windows, boyd holds %.0f%%)",
             len(pruned), len(sm), 100.0 * totals[boyd_cluster] / len(sm))
    return pruned


# ====================================================================== identity-tied speakers

OTHER = "other"           # a third voice: counsel, the clerk, probation, family


def apply_speaker_overrides(labels: dict[int, str], words, overrides) -> list[dict]:
    """Reviewed speaker corrections for a case (case_overrides.json "speaker_overrides": [[start_s, end_s,
    label], ...]): every word starting inside a span takes the label. For voices the attribution cannot
    separate: counsel standing in the defendant's tile, lips moving on the same picture (burrito,
    2026-10-07: "Yes, I spoke with the brother..." captioned as the defendant). Returns what changed."""
    allowed = {BOYD, DEFENDANT, OTHER, UNKNOWN}
    changed = []
    for a, b, label in overrides or []:
        if label not in allowed or not float(a) < float(b):
            raise ValueError(f"speaker override {[a, b, label]} needs start < end and a label in {sorted(allowed)}")
        for i, w in enumerate(words):
            if float(a) <= float(w.t) < float(b) and labels.get(i) != label:
                changed.append({"i": i, "t": float(w.t), "w": w.w, "from": labels.get(i), "to": label})
                labels[i] = label
    return changed
UNKNOWN = "unknown"
HZ = 10.0                 # visual and loudness sampling rate


def speech_level(source: Path, offset: float, region: tuple[float, float], hz: float = HZ):
    """(times, level_db) of the audio over `region` (source seconds)."""
    import numpy as np
    a, b = region
    proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, a - offset):.3f}", "-t", f"{b - a:.3f}",
                           "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                          capture_output=True, timeout=600)
    y = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    step = int(16000 / hz)
    n = len(y) // step
    if n == 0:
        return np.zeros(0), np.zeros(0)
    rms = np.sqrt((y[: n * step].reshape(n, step) ** 2).mean(axis=1) + 1e-12)
    return a + (np.arange(n) + 0.5) / hz, 20 * np.log10(rms)


def face_motion(source: Path, offset: float, region: tuple[float, float],
                face: tuple[float, float, float, float], hz: float = HZ):
    """(times, lip_energy): frame-to-frame change inside the MOUTH of a face
    box (source pixels), minus the change of the upper face - so a head that
    nods is not read as a mouth that talks."""
    import numpy as np
    a, b = region
    x, y, w, h = face
    size = 32

    def roi(x0, y0, x1, y1):
        x0, y0 = int(max(0, x0)), int(max(0, y0))
        ww, hh = max(8, int(x1 - x0)), max(8, int(y1 - y0))
        ww -= ww % 2
        hh -= hh % 2
        proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, a - offset):.3f}", "-t", f"{b - a:.3f}",
                               "-i", str(source), "-vf", f"fps={hz},crop={ww}:{hh}:{x0}:{y0},scale={size}:{size},format=gray",
                               "-f", "rawvideo", "-"], capture_output=True, timeout=900)
        n = len(proc.stdout) // (size * size)
        return np.frombuffer(proc.stdout[: n * size * size], dtype=np.uint8).reshape(n, size, size).astype(np.float32)

    mouth = roi(x + 0.2 * w, y + 0.58 * h, x + 0.8 * w, y + 1.02 * h)
    upper = roi(x + 0.1 * w, y + 0.05 * h, x + 0.9 * w, y + 0.45 * h)
    n = min(len(mouth), len(upper))
    if n < 6:
        return np.zeros(0), np.zeros(0)
    # A Zoom participant's picture updates slower than the stream's frame
    # rate, so consecutive samples are often identical (a frame difference of
    # 0, measured on RC Curtis 2026-09-28). The motion of a region is its
    # pixel spread over a short window instead: five samples, 0.5 s.
    k = 5

    def spread(stack):
        out = np.empty(n)
        for i in range(n):
            lo, hi = max(0, i - k // 2), min(n, i + k // 2 + 1)
            out[i] = float(stack[lo:hi].std(axis=0).mean())
        return out

    # Head motion is only partly discounted: a speaker who gestures moves
    # the whole face too (RC Curtis), so a full subtraction erased his speech.
    e = np.maximum(0.0, spread(mouth[:n]) - 0.15 * spread(upper[:n]))
    return a + (np.arange(n) + 0.5) / hz, e


def _robust_z(v):
    import numpy as np
    if len(v) == 0:
        return v
    med = float(np.median(v))
    mad = float(np.median(np.abs(v - med))) * 1.4826
    # a floor on the scale: a mostly-still signal has a MAD near zero and
    # would blow every movement up to thousands of sigmas
    return (v - med) / max(mad, 0.5 * float(np.std(v)), 1e-3)


def _smooth(v, k: int = 5):
    import numpy as np
    if len(v) < k:
        return v
    pad = k // 2
    vv = np.pad(v, (pad, pad), mode="edge")
    return np.array([np.median(vv[i:i + k]) for i in range(len(v))])


_ECAPA_CACHE: dict[tuple, Any] = {}


def _ecapa_windows(source: Path, offset: float, region: tuple[float, float], sr: int = 16000,
                   win_s: float = 0.75, hop_s: float = 0.25):
    """(centres, embeddings) of the speech windows in `region` (ECAPA,
    cosine-normalised); cached per source and region within the process."""
    key = (str(Path(source).resolve()), round(float(offset), 3), round(float(region[0]), 2),
           round(float(region[1]), 2), sr, win_s, hop_s)
    if key not in _ECAPA_CACHE:
        _ECAPA_CACHE[key] = _ecapa_windows_uncached(source, offset, region, sr, win_s, hop_s)
    return _ECAPA_CACHE[key]


def _ecapa_windows_uncached(source: Path, offset: float, region: tuple[float, float], sr: int = 16000,
                            win_s: float = 0.75, hop_s: float = 0.25):
    import numpy as np
    import torch

    _patch_speechbrain_lazy_import()
    from speechbrain.inference.speaker import EncoderClassifier
    from speechbrain.utils.fetching import LocalStrategy

    a, b = region
    proc = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, a - offset):.3f}", "-t", f"{b - a:.3f}",
                           "-i", str(source), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                          capture_output=True, timeout=600)
    y = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    win, hop = int(win_s * sr), int(hop_s * sr)
    starts, chunks = [], []
    for i in range(0, max(0, len(y) - win), hop):
        seg = y[i:i + win]
        if float(np.sqrt(np.mean(seg ** 2))) < 0.008:
            continue
        chunks.append(seg)
        starts.append(a + (i + win / 2.0) / sr)
    if len(chunks) < 8:
        return np.zeros(0), np.zeros((0, 192))
    encoder = EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb",
        savedir=str(Path(__file__).resolve().parents[2] / "assets" / "ecapa"),
        run_opts={"device": "cpu"}, local_strategy=LocalStrategy.COPY)
    embs = []
    for k in range(0, len(chunks), 64):
        batch = torch.tensor(np.stack(chunks[k:k + 64]), dtype=torch.float32)
        with torch.no_grad():
            embs.append(encoder.encode_batch(batch).squeeze(1).cpu().numpy())
    X = np.concatenate(embs, axis=0).astype(np.float64)
    X /= (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    return np.array(starts), X


VOICE_REFERENCE = Path(__file__).resolve().parents[2] / "config" / "boyd_voice_reference.npy"
# Measured 2026-09-28 on three held-out hearings (the reference was built from
# 21 OTHER cached sections): windows of Boyd speaking score 0.38-0.41 mean
# cosine to the reference (p10 0.21-0.28), the defendant 0.07-0.15 (p90
# 0.12-0.27).
VOICE_BOYD, VOICE_OTHER, VOICE_SPLIT = 0.33, 0.18, 0.26


def load_voice_reference(path: Path = VOICE_REFERENCE):
    """Boyd's voice (unit ECAPA embedding), or None. Built by
    tools/build_boyd_voice_reference.py the way config/boyd_reference.npy is
    built for her face: from hearings where she is recognised, her speech
    being the windows where her lips move most."""
    import numpy as np
    if not Path(path).is_file():
        return None
    ref = np.load(path).astype(np.float64).reshape(-1)
    return ref / (np.linalg.norm(ref) + 1e-9)


def voice_windows(X, voice_ref, margin: float = 0.04):
    """(labels, record) from Boyd's VOICE: every window's cosine to her
    reference seeds her voice (>= VOICE_BOYD) and the other voice (<=
    VOICE_OTHER); the two voices are then re-centred on THIS hearing's own
    audio and each window goes to the nearer one (a window about equally
    close stays unknown). Too few seeds: one threshold on the reference."""
    import numpy as np
    s = X @ voice_ref
    rec: dict[str, Any] = {"voice_reference": str(VOICE_REFERENCE.name),
                           "ref_cosine_quartiles": [round(float(q), 3) for q in np.percentile(s, [25, 50, 75])]}
    b, o = s >= VOICE_BOYD, s <= VOICE_OTHER
    rec.update(boyd_seeds=int(b.sum()), other_seeds=int(o.sum()))
    if b.sum() >= 4 and o.sum() >= 4:
        cb = X[b].mean(axis=0)
        co = X[o].mean(axis=0)
        cb /= np.linalg.norm(cb) + 1e-9
        co /= np.linalg.norm(co) + 1e-9
        score = X @ cb - X @ co
        labels = np.where(score > margin, BOYD, np.where(score < -margin, DEFENDANT, UNKNOWN)).astype(object)
        rec.update(method="ECAPA voices named by Boyd's voice reference, re-centred on this hearing",
                   centroid_cosine=round(float(cb @ co), 3))
        return labels, rec
    labels = np.where(s >= VOICE_SPLIT + 0.03, BOYD, np.where(s <= VOICE_SPLIT - 0.03, DEFENDANT, UNKNOWN)).astype(object)
    rec["method"] = "ECAPA windows against Boyd's voice reference (one threshold)"
    return labels, rec


def label_windows(centres, X, lip_t, lip_diff, seed_z: float = 0.6, margin: float = 0.04):
    """Label ECAPA windows boyd / defendant / unknown - voices from the
    audio, NAMES from the lips.

    The voices are separated by clustering the embeddings into two (k-means
    on the unit sphere); the cluster during which Boyd's lips move more is
    hers - never "the bigger cluster" (the old rule, wrong whenever the
    defendant or counsel out-talks her). A window about equally close to both
    voices stays unknown. When the clusters do not differ in lip motion the
    names are unverified; lip-seeded centroids are then tried, else every
    window is unknown. `lip_diff`: Boyd's lip z (or Boyd - defendant) at
    lip_t. Returns (labels, record)."""
    import numpy as np
    n = len(centres)
    rec: dict[str, Any] = {"windows": int(n)}
    if n == 0:
        return np.array([], dtype=object), dict(rec, method="no speech windows")
    v = np.interp(centres, lip_t, lip_diff) if len(lip_t) else np.zeros(n)
    boyd_seed, other_seed = v > seed_z, v < -seed_z
    rec.update(boyd_seeds=int(boyd_seed.sum()), other_seeds=int(other_seed.sum()))
    if n >= 8:
        from sklearn.cluster import KMeans
        km = KMeans(n_clusters=2, n_init=10, random_state=0).fit(X)
        lab = km.labels_
        cen = km.cluster_centers_ / (np.linalg.norm(km.cluster_centers_, axis=1, keepdims=True) + 1e-9)
        m = [float(v[lab == c].mean()) if (lab == c).any() else 0.0 for c in (0, 1)]
        gap = abs(m[0] - m[1])
        rec.update(cluster_sizes=[int((lab == c).sum()) for c in (0, 1)],
                   cluster_lip_means=[round(x, 3) for x in m], centroid_cosine=round(float(cen[0] @ cen[1]), 3))
        if gap >= 0.25:
            boyd_c = int(np.argmax(m))
            score = X @ cen[boyd_c] - X @ cen[1 - boyd_c]
            out = np.where(score > margin, BOYD, np.where(score < -margin, DEFENDANT, UNKNOWN)).astype(object)
            rec["method"] = "ECAPA voices (2 clusters) named by Boyd's lip motion"
            return out, rec
        rec["unverified"] = f"the voices' lip motion differs by {gap:.2f} only - no identity from clustering"
    if boyd_seed.sum() < 4 or other_seed.sum() < 4:
        rec.setdefault("unverified", "too few lip seeds")
        rec["method"] = "no verified voice identity"
        return np.array([UNKNOWN] * n, dtype=object), rec
    labels = np.where(boyd_seed, BOYD, np.where(other_seed, DEFENDANT, UNKNOWN)).astype(object)
    for _round in range(2):
        cb = X[labels == BOYD].mean(axis=0)
        co = X[labels == DEFENDANT].mean(axis=0)
        cb /= np.linalg.norm(cb) + 1e-9
        co /= np.linalg.norm(co) + 1e-9
        score = X @ cb - X @ co
        labels = np.where(score > margin, BOYD, np.where(score < -margin, DEFENDANT, UNKNOWN)).astype(object)
        if (labels == BOYD).sum() < 2 or (labels == DEFENDANT).sum() < 2:
            break
    rec.update(method="ECAPA voices seeded by lip motion on the identified tiles",
               centroid_cosine=round(float(cb @ co), 3))
    return labels, rec


# Measured 2026-09-28 on the crowbar hearing (2ke8yWbgfnk:5258) with the
# defendant's own face box: on windows of lines read as his (first person,
# answering Boyd) his lip z is p10 2.27 and the window's cosine to his voice
# p10 0.23 / median 0.46; on counsel's and probation's lines ("he used a
# crowbar", "the evaluation was done") lip z p90 0.30 and cosine p95 0.21.
DEF_SEED_Z = 2.0          # his lips clearly move: the window seeds his voice
OTHER_FAR = 0.22          # a window this far from his voice is not his
STILL_Z = 1.0             # below this his lips are not moving


def split_third_voice(centres, X, labels, lip_t, lip_def):
    """Split the non-Boyd windows into the defendant and "other".

    The defendant's voice is the centroid of the non-Boyd windows where HIS
    lips move (lip z >= DEF_SEED_Z), trimmed three times to the half nearest
    it (a seed can be his mouth moving while counsel talks). A non-Boyd
    window then is "other" when it is far from that voice (cosine <
    OTHER_FAR) and his lips are still; far but with his lips moving is a
    conflict and stays unknown. Boyd's lips are not asked: they keep moving
    for a beat after her own line, and requiring them still gave counsel's
    first words ("Well, the criminal mission...") to her (crowbar, measured
    2026-09-28) - her voice is already excluded. Nothing is split without enough
    seeds - every non-Boyd window stays the defendant's, as before.
    Returns (labels, record)."""
    import numpy as np
    labels = np.array(labels, dtype=object)
    nb = labels == DEFENDANT
    if not len(lip_t) or not len(centres) or not np.any(lip_def):
        return labels, {"ok": False, "why": "no lip signal on the defendant's face"}
    zd = np.interp(centres, lip_t, lip_def)
    seeds = nb & (zd >= DEF_SEED_Z)
    rec: dict[str, Any] = {"defendant_seeds": int(seeds.sum())}
    if seeds.sum() < 8:
        return labels, dict(rec, ok=False, why="his lips move in fewer than 8 non-Boyd windows")

    def unit(v):
        return v / (np.linalg.norm(v) + 1e-9)

    cd = unit(X[seeds].mean(axis=0))
    for _round in range(3):
        cs = X @ cd
        cd = unit(X[seeds & (cs >= np.median(cs[seeds]))].mean(axis=0))
    cs = X @ cd
    far = nb & (cs < OTHER_FAR)
    still = zd < STILL_Z
    labels[far & still] = OTHER
    labels[far & ~still] = UNKNOWN
    rec.update(ok=True, seed_cosine_median=round(float(np.median(cs[seeds])), 3),
               other_windows=int((far & still).sum()), conflict_windows=int((far & ~still).sum()),
               defendant_windows=int((labels == DEFENDANT).sum()))
    return labels, rec


@dataclass
class Attribution:
    labels: dict[int, str] = field(default_factory=dict)
    method: str = "none"
    unknown_frac: float = 1.0
    record: dict[str, Any] = field(default_factory=dict)
    # per-word evidence (time, word, first-pass label, final label, lip z of
    # each face) - written next to the render, kept out of the manifest
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        counts: dict[str, int] = {}
        for v in self.labels.values():
            counts[v] = counts.get(v, 0) + 1
        return {"method": self.method, "unknown_frac": round(self.unknown_frac, 3), "counts": counts,
                **self.record}


def _majority_fill(labels: dict[int, str], group: Sequence[int], top: str,
                   locked: frozenset = frozenset()) -> int:
    """Give `top` (the group's majority) to its unknown words and to runs of
    at most 2 dissenting words - the 0.75 s voice windows smear a label a
    word or two across a turn. A longer dissenting run is a real speaker
    and is kept: eWsve0icYUk:2284 (2026-09-28) had auto-captions with few
    '>>' markers, so one "turn" held both people and the majority step
    relabelled 249 of the defendant's words as Boyd. A locked word (voice and
    lips agree) is never relabelled. Returns words changed."""
    changed, run = 0, []
    for i in list(group) + [None]:
        if i is not None and i in locked:
            run = []
            continue
        if i is not None and labels[i] not in (UNKNOWN, top):
            run.append(i)
            continue
        if 0 < len(run) <= 2:
            for j in run:
                labels[j] = top
            changed += len(run)
        run = []
        if i is not None and labels[i] == UNKNOWN:
            labels[i] = top
            changed += 1
    return changed


def _turn_start(w: Any) -> bool:
    """A possible turn change before this word: a caption '>>' marker, or the
    hint hearing_asr left where such a marker mapped onto a heard word (the
    heard words carry no '>>' text). Used only to SPLIT runs - it never
    names a speaker (the one-speaker-per-'>>'-turn step reads text markers
    alone)."""
    return ">>" in str(w.w) or bool(getattr(w, "turn_hint", False))


def _ends(w: Any) -> bool:
    """A sentence ends after this word: the aligner / recogniser marked one,
    or the token carries . ? ! - but not a title like "Ms." (the recogniser
    punctuates "Ms. Garcia", and a one-word "Ms." sentence would be settled
    as a whole answer below)."""
    from .short_align import ends_sentence
    text = str(w.w).strip()
    if re.search(r"[.?!][\"')\]]*$", text):
        return ends_sentence(text)          # a punctuated token: its punctuation decides
    return bool(getattr(w, "sent_end", False))


def _breath_groups(words: Sequence[Any], idx: Sequence[int]) -> list[list[int]]:
    """Runs of words joined by < 0.12 s of silence. A '>>' caption turn
    marker always starts a new run: the aligner often gives zero gap across
    a turn, and one run spanning it let the next speaker's majority relabel
    the last words of the previous one (crowbar 2ke8yWbgfnk:5258, 2026-09-28:
    the defendant's "to get something to eat." joined to Boyd's ">> No, you
    used a crowbar..." and was captioned on her side). A heard word's
    turn_hint (the marker mapped onto hearing_asr's words) splits the same way."""
    groups: list[list[int]] = []
    prev_end = None
    for i in idx:
        t0 = float(words[i].t)
        if groups and prev_end is not None and t0 - prev_end < 0.12 and not _turn_start(words[i]):
            groups[-1].append(i)
        else:
            groups.append([i])
        e = getattr(words[i], "e", None)
        prev_end = float(e) if e is not None else t0 + 0.3
    return groups


def _sentences(words: Sequence[Any], idx: Sequence[int]) -> list[list[int]]:
    """Sentences for the one-speaker-per-sentence step. A sentence ends where
    the aligner marked one (sent_end) OR the caption word carries . ? ! - the
    same end the lock step above uses. Of3WRJrWw0U:6925 (2026-09-29): with
    sent_end unset, "...use more meth. No. And who knows what will end up
    happening." ran together past 20 words, the step skipped it, and Boyd's
    "And who" stayed on the defendant's half of the Short."""
    out: list[list[int]] = []
    cur: list[int] = []
    for n, i in enumerate(idx):
        cur.append(i)
        if _ends(words[i]) or n == len(idx) - 1:
            out.append(cur)
            cur = []
    return out


_ACK = re.compile(r"^(?:all right|alright|okay|ok|thank you|thanks|mm-?hmm|uh-?huh|um|uh)[.!?,]*$", re.I)


def _answers_to_questions(words: Sequence[Any], idx: Sequence[int], labels: dict, locked, settled: set) -> int:
    """Give a short answer (1-3 words, not a question, not an acknowledgment) that
    directly follows the other party's question to the one who was asked, when it
    carries the asker's label and is not locked. Returns words changed."""
    changed = 0
    sents = _sentences(words, idx)
    other = {BOYD: DEFENDANT, DEFENDANT: BOYD}
    for prev, cur in zip(sents, sents[1:]):
        if not 1 <= len(cur) <= 3 or len(prev) < 2:
            continue
        q = str(words[prev[-1]].w).strip()
        text = " ".join(str(words[j].w) for j in cur).strip()
        if not q.endswith("?") or text.endswith("?") or _ACK.match(text):
            continue
        e = getattr(words[prev[-1]], "e", None)
        gap = float(words[cur[0]].t) - float(e if e is not None else words[prev[-1]].t)
        if gap > 1.5:
            continue
        known = [labels[j] for j in prev if labels.get(j) in (BOYD, DEFENDANT)]
        if not known:
            continue
        asker = max(set(known), key=known.count)
        if any(j in locked for j in cur) or not all(labels.get(j) in (asker, UNKNOWN) for j in cur):
            continue
        for j in cur:
            labels[j] = other[asker]
            settled.add(j)
            changed += 1
    return changed


def attribute_words(source: Path, offset: float, words: Sequence[Any], indices: Sequence[int],
                    region: tuple[float, float], boyd_face, defendant_face) -> Attribution:
    """A speaker for every word in `indices`: "boyd" | "defendant" | "other"
    | "unknown" ("other": counsel, the clerk, probation, family).

    Evidence, in order: ECAPA speech windows labelled by Boyd's voice and
    split into the defendant and other voices by HIS lips
    (split_third_voice), then the lips alone where no
    speech window covers a word, then one speaker per '>>' turn by majority.
    A diarisation failure is recorded (record["diarization"]["error"]) and the
    lips carry the attribution alone - it is never silently skipped.

    `words` may be hearing_asr's heard words (every one measured and aligned,
    punctuated by the recogniser): their sentence ends drive the
    one-speaker-per-sentence step, and a caption '>>' survives on them only
    as turn_hint, which splits breath groups and lock units but never
    relabels a turn."""
    import numpy as np
    att = Attribution()
    rec: dict[str, Any] = {"region": [round(region[0], 3), round(region[1], 3)]}
    idx = [i for i in indices if strip_word(words[i].w)]
    lip_t, lip_boyd, lip_def = np.zeros(0), np.zeros(0), np.zeros(0)
    try:
        tb, eb = face_motion(source, offset, region, boyd_face)
        td, ed = face_motion(source, offset, region, defendant_face) if defendant_face else (tb, np.zeros_like(eb))
        n = min(len(eb), len(ed))
        lip_t = tb[:n]
        lip_boyd = _smooth(_robust_z(eb[:n]), 5)
        lip_def = _smooth(_robust_z(ed[:n]), 5) if defendant_face else np.zeros(n)
        rec["visual"] = {"ok": True, "samples": int(n), "hz": HZ,
                         "defendant_face": bool(defendant_face)}
    except Exception as exc:  # noqa: BLE001
        rec["visual"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    win_labels = None
    try:
        centres, X = _ecapa_windows(source, offset, region)
        # Boyd's VOICE names the voices (config/boyd_voice_reference.npy);
        # without a reference, Boyd's lips name the two voice clusters. The
        # defendant's lips only pick his tile - a far courtroom camera or a
        # frozen Zoom feed does not say who is talking.
        ref = load_voice_reference()
        if ref is not None and len(centres):
            win_labels, drec = voice_windows(X, ref)
        else:
            win_labels, drec = label_windows(centres, X, lip_t, lip_boyd, seed_z=0.8)
        win_labels, drec["third_voice"] = split_third_voice(centres, X, win_labels, lip_t, lip_def)
        if len(win_labels):
            win_labels = _smooth_labels(list(win_labels), 5)
        rec["diarization"] = {"ok": True, **drec}
    except Exception as exc:  # noqa: BLE001
        rec["diarization"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        centres = np.zeros(0)
    labels: dict[int, str] = {}
    by_source = {"diarization": 0, "lips": 0, "turn": 0}
    for i in idx:
        t0 = float(words[i].t)
        e = getattr(words[i], "e", None)
        t1 = float(e) if e is not None and float(e) > t0 else t0 + 0.35
        lab = UNKNOWN
        if win_labels is not None and len(centres):
            near = [win_labels[k] for k in range(len(centres)) if t0 - 0.2 <= centres[k] <= t1 + 0.2]
            known = [x for x in near if x != UNKNOWN]
            if known:
                top = max(set(known), key=known.count)
                if known.count(top) >= 0.6 * len(known):
                    lab = top
                    by_source["diarization"] += 1
        if lab == UNKNOWN and len(lip_t):
            sel = (lip_t >= t0 - 0.15) & (lip_t <= t1 + 0.15)
            if sel.any():
                v = float(lip_boyd[sel].mean())
                # Boyd's lips still is "not Boyd"; it is the defendant only
                # when his lips move (or his face is unknown)
                if v >= 1.0 or (v <= -0.8 and (not defendant_face or float(lip_def[sel].mean()) >= STILL_Z)):
                    lab = BOYD if v > 0 else DEFENDANT
                    by_source["lips"] += 1
        labels[i] = lab
    first_pass = dict(labels)

    def lip_mean(arr, t0, t1):
        if not len(lip_t):
            return None
        sel = (lip_t >= t0 - 0.15) & (lip_t <= t1 + 0.15)
        return round(float(arr[sel].mean()), 2) if sel.any() else None

    # The voice and the speaker's own moving lips agreeing is the strongest
    # evidence there is; no smoothing below overrides it. Of3WRJrWw0U:3461
    # (2026-09-29): the defendant's "no. Okay." and "one night." had voice
    # AND lips on her (lips 3.5 vs 0) and a 2-word majority fill gave them
    # to Boyd - the same miss as X6UH's "From who?".
    locked = set()
    for i in idx:
        lab = labels[i]
        if lab not in (BOYD, DEFENDANT) or not len(lip_t) or (lab == DEFENDANT and not defendant_face):
            continue
        t0 = float(words[i].t)
        e = getattr(words[i], "e", None)
        t1 = float(e) if e is not None and float(e) > t0 else t0 + 0.35
        own, other = ((lip_mean(lip_boyd, t0, t1), lip_mean(lip_def, t0, t1)) if lab == BOYD
                      else (lip_mean(lip_def, t0, t1), lip_mean(lip_boyd, t0, t1)))
        if own is not None and other is not None and own >= 1.0 and own >= other + 0.5:
            locked.add(i)
    # ...but only where it names most of the sentence: one agreeing word at
    # the edge of a turn is the smear (her lips still moving from "Yes,
    # ma'am." into Boyd's "All right." on X4fifbLpvYs:4400)
    kept_locks, unit = set(), []
    for n, i in enumerate(idx):
        if unit and _turn_start(words[i]):
            unit = []
        unit.append(i)
        if _ends(words[i]) or n == len(idx) - 1 or _turn_start(words[idx[n + 1]]):
            for lab in (BOYD, DEFENDANT):
                mine = [j for j in unit if j in locked and labels[j] == lab]
                if len(mine) > len(unit) / 2:
                    kept_locks.update(mine)
            unit = []
    locked = frozenset(kept_locks)
    # People change turns at a pause, not mid-breath: words joined by less
    # than 0.12 s of silence (measured starts/ends) take their group's
    # majority - the 0.75 s voice windows smear a label across a boundary.
    for g in _breath_groups(words, idx):
        known = [labels[i] for i in g if labels[i] != UNKNOWN]
        if len(g) >= 3 and known:
            top = max(set(known), key=known.count)
            if known.count(top) >= 0.7 * len(known):
                by_source["breath_group"] = by_source.get("breath_group", 0) + _majority_fill(labels, g, top, locked)
    # A sentence the aligner heard (short_align.AWord.sent_end) is one
    # speaker's: a clear majority names it.
    # `settled`: words a sentence majority decided, and one-word sentences
    # ("Marilyn.", "No.") - a whole answer, not a smear. The one-word flip
    # and the '>>' turn step below may not overrule them: on Of3WRJrWw0U:6925
    # (2026-09-29) the flip moved her "Marilyn." and "No." to Boyd once the
    # sentence step had given his next words to him, and a misplaced '>>'
    # kept Boyd's "And when you're drug tested..." opening on her half.
    settled: set[int] = set()
    for sentence in _sentences(words, idx):
        known = [labels[j] for j in sentence if labels[j] != UNKNOWN]
        if len(sentence) == 1 and known and _ends(words[sentence[0]]) \
                and re.search(r"[.?!][\"')\]]*$", str(words[sentence[0]].w).strip()):
            settled.add(sentence[0])
        # only a real sentence: a run the aligner never punctuated is not one
        if 3 <= len(sentence) <= 20 and known:
            top = max(set(known), key=known.count)
            if known.count(top) >= 0.6 * len(known):
                by_source["sentence"] = by_source.get("sentence", 0) + _majority_fill(labels, sentence, top, locked)
                settled.update(j for j in sentence if labels[j] == top)
    # An answer belongs to the one who was asked: a 1-3 word sentence right after a
    # question (< 1.5 s) that got the asker's label is the other party's answer unless
    # voice and lips locked it. Vh8fUoWofxs:5076 (2026-09-30): "what breakfast was
    # this? eggs." - Boyd reading with her head down, weak lips on both tiles, and the
    # defendant's "eggs." was captioned on Boyd's half (the nurse "Marilyn." twin).
    by_source["answer"] = by_source.get("answer", 0) + _answers_to_questions(words, idx, labels, locked, settled)
    # a one-word flip between two runs of the same speaker is the 0.75 s
    # window smearing across a boundary, not a turn ("WHAT" alone on the
    # other side of the split)
    order = [i for i in idx if labels.get(i) != UNKNOWN]
    for k in range(1, len(order) - 1):
        a, b, c = labels[order[k - 1]], labels[order[k]], labels[order[k + 1]]
        if a == c and b != a and order[k] not in locked and order[k] not in settled:
            labels[order[k]] = a
            by_source["smoothed"] = by_source.get("smoothed", 0) + 1
    # one speaker per '>>' turn when the turn has a clear majority
    turns: list[list[int]] = []
    for i in idx:
        if not turns or ">>" in str(words[i].w):
            turns.append([])
        turns[-1].append(i)
    if any(">>" in str(words[i].w) for i in idx):
        for turn in turns:
            known = [labels[i] for i in turn if labels[i] != UNKNOWN]
            if len(known) >= 2:
                top = max(set(known), key=known.count)
                if known.count(top) >= 0.65 * len(known):
                    by_source["turn"] += _majority_fill(labels, turn, top, locked | frozenset(settled))
        rec["turn_markers"] = len(turns)
    att.labels = labels
    by_source["locked"] = len(locked)

    for i in idx:
        t0 = float(words[i].t)
        e = getattr(words[i], "e", None)
        t1 = float(e) if e is not None and float(e) > t0 else t0 + 0.35
        att.evidence.append({"i": i, "t": round(t0, 3), "e": round(t1, 3), "w": str(words[i].w),
                             "first": first_pass.get(i), "label": labels.get(i),
                             "lip_boyd": lip_mean(lip_boyd, t0, t1), "lip_def": lip_mean(lip_def, t0, t1)})
    unknown = sum(1 for v in labels.values() if v == UNKNOWN)
    att.unknown_frac = unknown / max(1, len(labels))
    parts = []
    if (rec.get("diarization") or {}).get("ok"):
        parts.append(rec["diarization"].get("method", "diarization"))
    if (rec.get("visual") or {}).get("ok"):
        parts.append("lip motion on the identified tiles")
    if rec.get("turn_markers"):
        parts.append("'>>' turn markers")
    att.method = " + ".join(parts) or "none"
    rec["decided_by"] = by_source
    att.record = rec
    return att


def strip_word(w: str) -> str:
    from .render import strip_caption_artifact
    return strip_caption_artifact(w)


def _smooth_labels(labels: list[str], k: int = 5) -> list[str]:
    """Majority filter over neighbouring windows (keeps 'unknown' only when
    no side has a majority)."""
    out = []
    half = k // 2
    for i in range(len(labels)):
        near = labels[max(0, i - half): i + half + 1]
        known = [x for x in near if x != UNKNOWN]
        if not known:
            out.append(UNKNOWN)
            continue
        top = max(set(known), key=known.count)
        out.append(top if known.count(top) > len(near) / 2 else labels[i])
    return out


def speaking_scores(source: Path, offset: float, region: tuple[float, float],
                    boyd_face, faces: dict[int, tuple[float, float, float, float]]) -> dict[int, float]:
    """For picking the defendant's tile: whose lips move when the OTHER
    VOICE speaks.

    The speech windows are split into Boyd's voice and the other voice by
    ECAPA, seeded by Boyd's own lips alone (her mouth moving -> her voice;
    speech while her mouth is still -> the other voice). A candidate's score
    is its mean lip z during the other voice minus during Boyd's voice: the
    person answering her scores high, a bystander or a moving camera does not.
    (Measured 2026-09-28 on 06RuZWBg1EM: the loudness-only version picked
    the courtroom camera over RC Curtis on Zoom.)"""
    import numpy as np
    tb, eb = face_motion(source, offset, region, boyd_face)
    if not len(eb):
        return {}
    zb = _smooth(_robust_z(eb), 5)
    centres, X = _ecapa_windows(source, offset, region)
    if not len(centres):
        return {}
    ref = load_voice_reference()
    labels, _rec = voice_windows(X, ref) if ref is not None else label_windows(centres, X, tb, zb, seed_z=0.8)
    labels = np.array(labels, dtype=object)
    out: dict[int, float] = {}
    for k, face in faces.items():
        tk, ek = face_motion(source, offset, region, face)
        if len(ek) < 10:
            continue
        zk = np.interp(centres, tk, _smooth(_robust_z(ek), 3))
        other, boyd = labels == DEFENDANT, labels == BOYD
        if other.sum() < 3 or boyd.sum() < 3:
            continue
        out[k] = float(zk[other].mean() - zk[boyd].mean())
    return out
