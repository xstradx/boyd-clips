"""House-style prep: every number the planner and the renderer need, measured - never hand-typed.

Nathan 2026-09-29 ("okay then can you do that surgecily?", "just dont anchor"): each house long-form is planned fresh
from its own CASE_FILE.md, so the geometry, the layout breaks, the transcript and the face track are measured per case
here. This is step 1 of spec/HOUSE_EDIT.md; tools/house_plan.py reads PREP.json, tools/house_longform.py reads
words_large.json / track.npz (and the tile cache) from the same folder.

  python tools/house_prep.py out/review/<date>_<vid>_<start>_short_only[...]   (or the case's _package dir)
  python tools/house_prep.py DIR --force               # remake every step
  python tools/house_prep.py DIR --force words track   # remake only those steps

Writes out/review/<date>_<vid>_<start>_house/:
  PREP.json         source, offset, span, the Zoom tiles, the 16:9 crop on each person ("tiles" in EDIT_PLAN terms),
                    face priors, face_x_limits, layout breaks (boyd_off / fullcam), context prompt, per-step records,
                    and "plan_fields" - the block to copy into EDIT_PLAN.json. ok=false + refusal when the case cannot
                    be measured (not a Zoom 2-up, Boyd not verified, no defendant face): nothing is guessed.
  words_large.json  faster-whisper large-v3 (CUDA float16 when available, otherwise CPU int8; beam 5, word times),
                    over the span, initial_prompt = the case's
                    context prompt; [{"t","e","w","p"}] in SOURCE seconds.
  track.npz         per-frame face boxes "boyd" / "defendant" in each crop's own 1920x1080 frame (house_longform's
                    run_track logic: a face search every 6th frame (5/s) in a window around the last face, interpolated, 1 s median;
                    re-acquire from the prior after 1.5 s).
  tile cache        deferred until after planning: --tilecache-only caches the selected ranges and both crops
                    through research/longform_style/tilecache.py (D:\\Boyd Clips\\tilecache).

Steps (each skipped when its output exists and was made from the same inputs; a file this tool did not make is
never overwritten without --force, and a remade file's previous version is kept as <name>.<stamp><ext>):
  span -> tiles (short_tiles.identify) -> layout (4 fps scan) -> crops -> track -> words
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "tools", ROOT / "research/longform_style"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

W, H, FPS = 1920, 1080, 30            # the renderer's frame; the crops are upscaled to this
SW, SH = 1280, 720                    # the court's Zoom stream
PAD_S = 3.0                           # span = case window +- this
SCAN_FPS = 4                          # layout scan rate
TW, TH = 320, 180                     # layout scan thumbnail (1/4 scale)
N_PROBES = 14                         # identify() probe frames (as the Short pipeline uses)
SPARSE_EVERY_S = 5.0                  # full-resolution frames for labels and neighbour faces
FACE_CROP_MULT = 9.0                  # crop width = face width x this ...
CROP_MIN_W = 360                      # ... clamped to [360, tile width]
FACE_DOWN = 0.35                      # face centre this far down the crop
TILE_INSET = 6                        # short_tiles.TILE_INSET: identify() tiles are already inset this much
EDGE_SAFETY = 2                       # and the crop keeps this much more off the tile edge (green border bleed)
LABEL_H = 34                          # Zoom's name label (dark box + white name), bottom-left of the tile
FULLCAM_BAND = 60.0                   # mean grey of the letterbox band above the tiles: ~0 on a 2-up, ~180 full camera
BLACK_LEVEL, BLACK_FRAC, BLACK_MEAN = 30, 0.90, 30.0   # a tile is "off" when 90 % of it is under grey 30
TRACK_SIZE = (0.55, 1.6)              # run_track: a face this size relative to the prior, not a passer-by's
# ffmpeg -ss T (before -i) keeps every frame that is still on screen after T (pts + 1/fps > T): seeking half a
# frame early returned the frame BEFORE the one wanted (measured 2026-09-30 on h0UH9b8ymco: -ss 267.9833 gave the
# frame at 267.9667). A quarter frame late lands on frame k itself whatever the float rounding.
SEEK_IN = 0.25
WORKER_RAM_GB, WORKER_COMMIT_GB = 0.5, 0.9     # one face-detection worker + its ffmpeg decoder
PREP_NAME = "PREP.json"
STEPS = ("tiles", "layout", "crops", "track", "tilecache", "words", "speakers")


class Refusal(Exception):
    pass


def rel(p) -> str:
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def keep_previous(path: Path) -> Path | None:
    """Move an existing output aside (<stem>.<stamp><suffix>) before it is remade."""
    if not path.exists():
        return None
    dst = path.with_name(f"{path.stem}.{stamp()}{path.suffix}")
    path.rename(dst)
    return dst


# ------------------------------------------------------------------ inputs
NAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_([A-Za-z0-9_-]{11})_(\d+)(?:_(.*))?$")


def load_manifest(review: Path) -> dict:
    """The Short's manifest; for a Short the editor HELD (2026-10-04, pizza sequel: its cut started mid-sentence),
    the same case and source from FAILED.json + package_input.json - the long-form does not need the Short to have
    succeeded, only the hearing it was cut from."""
    if (review / "manifest.json").exists():
        return json.load(open(review / "manifest.json", encoding="utf-8"))
    failed = json.load(open(review / "FAILED.json", encoding="utf-8"))
    inp = json.load(open(review / "package_input.json", encoding="utf-8"))
    from boydclips.source_selection import held_house_manifest
    return held_house_manifest(failed, inp)


def resolve_case(arg: str) -> dict:
    d = Path(arg).resolve()
    if not d.is_dir():
        raise Refusal(f"not a directory: {arg}")
    m = NAME_RE.match(d.name)
    if not m:
        raise Refusal(f"{d.name!r} is not a <date>_<video id>_<start>[_...] case folder")
    prefix = f"{m.group(1)}_{m.group(2)}_{m.group(3)}"
    parent = d.parent

    def usable(x: Path) -> bool:
        return (x / "speakers_words.json").exists() and (
            (x / "manifest.json").exists() or ((x / "FAILED.json").exists() and (x / "package_input.json").exists()))

    prev = parent / (prefix + "_house") / PREP_NAME
    prev_review = None
    if prev.exists():
        try:
            prev_review = ROOT / json.load(open(prev, encoding="utf-8")).get("review_dir", "")
        except (ValueError, OSError):
            prev_review = None
    if usable(d):
        review = d
    elif prev_review is not None and prev_review.is_dir() and usable(prev_review):
        review = prev_review                  # the review folder this case's house prep was made from
    else:
        # a package (or house / thumbs) folder: its Short's review folder. The plain _short_only wins; otherwise
        # the rebuild with the newest speakers_words.json.
        cands = sorted((x for x in parent.glob(prefix + "_short_only*") if x.is_dir() and usable(x)),
                       key=lambda x: (x.name != prefix + "_short_only", -(x / "speakers_words.json").stat().st_mtime))
        if not cands:
            raise Refusal(f"no {prefix}_short_only* folder with manifest.json + speakers_words.json next to {d.name}")
        review = cands[0]
    man = load_manifest(review)
    case, srcrec = man.get("case") or {}, man.get("source") or {}
    if "start_s" not in case or "end_s" not in case or not srcrec.get("file_path"):
        raise Refusal(f"{rel(review)}: its manifest (or held-Short record) has no case start_s/end_s or source.file_path")
    src = Path(srcrec["file_path"])
    if not src.is_absolute():
        src = ROOT / src
    if not src.exists():
        raise Refusal(f"section file missing: {src}")
    sec_json = Path(str(src) + ".section.json")
    if not sec_json.exists():
        raise Refusal(f"section record missing: {rel(sec_json)}")
    sec = json.load(open(sec_json, encoding="utf-8"))
    offset = float(sec["t0_source_s"])
    if srcrec.get("offset_s") is not None and abs(float(srcrec["offset_s"]) - offset) > 0.01:
        raise Refusal(f"offset mismatch: manifest {srcrec['offset_s']} vs section t0_source_s {offset}")
    from boydclips.source_selection import (require_house_manifest, require_historical_house_plan,
        file_record, HOUSE_CONTRACT_VERSION, SelectionHold)
    from boydclips.creative_direction import current
    historical = man.get("legacy_source_evidence")
    try:
        if historical is not None:
            require_historical_house_plan({"case":case.get("case_key"), "source":str(src), "offset":offset,
                "speakers_words":str(review / "speakers_words.json"), "legacy_source_evidence":historical,
                "source_selection":man.get("source_selection"),
                "source_selection_artifact":man.get("source_selection_artifact")})
        else:
            require_house_manifest(man,current())
            if srcrec.get("sha256") != file_record(src)["sha256"]:
                raise SelectionHold("house source media differs from the source-bound manifest")
    except SelectionHold as exc:
        raise Refusal(str(exc)) from exc
    pkg = parent / (prefix + "_package")
    return {"prefix": prefix, "review": review, "package": pkg if pkg.is_dir() else None,
            "case_file": (pkg / "CASE_FILE.md") if (pkg / "CASE_FILE.md").exists() else None,
            "house": parent / (prefix + "_house"), "manifest": man, "case_key": case.get("case_key"),
            "case_window": [float(case["start_s"]), float(case["end_s"])],
            "story_windows": case.get("story_windows"), "source": src, "offset": offset,
            "section_window": [float(v) for v in sec.get("section_window_s", [offset, offset + 1e9])],
            "speakers_words": review / "speakers_words.json",
            "short_region": (man.get("short_editor") or {}).get("region"),
            "short_segments": (man.get("short_editor") or {}).get("source_segments") or [],
            "short_tiles": short_tile_rects(man),
            # where Boyd is on screen, when the case window opens on a stretch without her (dead-bodies July 28,
            # KWyT3gIkj_o 2026-10-12: the recording plays with only the courtroom and the witness on Zoom)
            "identity_window": case.get("identity_window"),
            # Nathan 2026-10-12 ("Allow speaker view"): a hearing streamed in Zoom speaker view (one camera, whoever
            # talks) is cut the way Zoom shows it. Per-case manifest flag; never inferred.
            "speaker_view": bool(case.get("speaker_view")),
            "source_selection": man.get("source_selection"),
            "source_selection_artifact": man.get("source_selection_artifact"),
            "source_contract_required": HOUSE_CONTRACT_VERSION if historical is None else None,
            "manifest_path": (review / "manifest.json" if (review / "manifest.json").is_file() else
                {"kind": "held_short_input", "failed": file_record(review / "FAILED.json"),
                 "package_input": file_record(review / "package_input.json")}),
            "legacy_source_evidence": historical,
            "speaker_faces": case.get("speaker_faces") or {}}


def short_tile_rects(man: dict) -> dict:
    """{"boyd": [x, y, w, h], "defendant": [x, y, w, h]} the Short verified (manifest short_editor.tiles:
    top = defendant, bottom = Boyd), or {}."""
    tiles = (man.get("short_editor") or {}).get("tiles") or {}
    if not tiles.get("ok"):
        return {}
    out = {}
    for k in ("top", "bottom"):
        t = tiles.get(k) or {}
        if t.get("role") in ("boyd", "defendant") and all(t.get(v) is not None for v in ("x", "y", "w", "h")):
            out[t["role"]] = [int(t["x"]), int(t["y"]), int(t["w"]), int(t["h"])]
    return out if len(out) == 2 else {}


def short_defendant_scores(faces: dict, rect) -> dict:
    """identify()'s speech callback for a grid with the Short's verified defendant tile: the face inside that
    tile is the defendant. On a three-person grid the long-form's own speaking measure over the whole hearing
    chose the jail-camera participant (robbery 2026-10-08) where the Short had verified the courtroom tile."""
    x, y, w, h = rect
    return {k: (1.0 if x <= float(f[0]) + float(f[2]) / 2 <= x + w and y <= float(f[1]) + float(f[3]) / 2 <= y + h
                else 0.0) for k, f in faces.items()}


def probe_video(src: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(src)],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    num, den = (float(v) for v in st["r_frame_rate"].split("/"))
    return {"w": int(st["width"]), "h": int(st["height"]), "fps": num / den, "duration": float(j["format"]["duration"])}


# ------------------------------------------------------------------ context prompt
# Whisper's initial_prompt: the court plus the case's own legal vocabulary, taken ONLY from words its CASE_FILE.md
# uses (no names: the case file masks the defendant, and a vocabulary list cannot carry a third party's).
COURT = "Judge Stephanie Boyd, 187th District Court, Bexar County, Texas."
VOCAB = {
    "hearing": [
        "plea hearing", "jury trial", "bench trial", "trial setting", "sentencing", "compliance hearing",
        "revocation hearing", "motion to revoke", "motion to adjudicate", "bond hearing", "pretrial", "plea bargain",
        "plea offer", "open plea", "deferred adjudication", "community supervision", "probation", "parole",
        "indictment", "appointed attorney", "court-appointed", "attorney shopping", "punishment range",
        "counter-offer", "the State's file", "no contest", "guilty plea"],
    "charge": [
        "possession of a controlled substance", "controlled substance", "penalty group one", "penalty group 1",
        "less than one gram", "state jail felony", "third degree felony", "second degree felony",
        "first degree felony", "class A misdemeanor", "class B misdemeanor", "misdemeanor", "felony", "DWI",
        "driving while intoxicated", "intoxication assault", "intoxication manslaughter", "family violence",
        "aggravated assault", "deadly weapon", "assault", "burglary of a habitation", "burglary of a vehicle",
        "burglary", "aggravated robbery", "robbery", "theft", "shoplifting", "evading arrest",
        "unlawful possession of a firearm", "unlawful carrying", "firearm", "tampering with evidence", "fraud",
        "forgery", "credit card abuse", "identity theft", "criminal trespass", "criminal mischief",
        "protective order", "stalking", "harassment", "manslaughter", "murder", "sexual assault",
        "injury to a child", "endangering a child", "prostitution", "trafficking", "delivery", "methamphetamine",
        "meth", "cocaine", "heroin", "fentanyl", "marijuana", "THC", "Xanax", "positive"],
    "program": [
        "felony drug court", "drug court", "veterans court", "mental health court", "TAP evaluation", "SAFP", "ISF",
        "intermediate sanction facility", "substance abuse", "inpatient", "outpatient", "rehab", "random UAs",
        "urinalysis", "drug test", "drug patch", "sweat patch", "ankle monitor", "GPS monitor", "SCRAM",
        "ignition interlock", "BIPP", "anger management", "parenting class", "life skills course",
        "anti-theft course", "theft course", "community service", "restitution", "court costs", "counseling",
        "GED", "curfew", "no contact", "probation officer", "field visits", "employment"],
    "custody": [
        "custody", "handcuffs", "remanded", "TDCJ", "state jail", "prison", "jail", "warrant", "capias", "bond",
        "deputy", "red jumpsuit", "jumpsuit", "admin segregation", "trustee"],
}
PROMPT_MAX = 600


# Sections about the hearing itself; the rival / packaging / unverified sections talk about other cases and guesses
# (h0UH9b8ymco's rival section mentions someone else's "bond hearing").
NOT_THE_HEARING = re.compile(r"rival|angle|pair|title|thumbnail|frames|packag|unverified|caveat|short editor", re.I)


def context_prompt(text: str) -> str:
    parts = re.split(r"(?m)^(?=## )", text)
    low = "\n".join(p for p in parts if not (p.startswith("## ") and NOT_THE_HEARING.search(p.splitlines()[0]))).lower()
    groups, taken = [], []
    for terms in VOCAB.values():
        found = []
        for term in terms:
            m = re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"s?(?![a-z0-9])", low)
            if m and not any(term.lower() in f.lower() for f in taken):
                found.append((m.start(), term))
                taken.append(term)
        groups.append([f for _, f in sorted(found)])
    prompt = COURT
    for g in groups:
        take = []
        for term in g:
            trial = prompt + " " + ", ".join(take + [term]) + "."
            if len(trial) > PROMPT_MAX:
                break
            take.append(term)
        if take:
            s = ", ".join(take)
            prompt += " " + s[0].upper() + s[1:] + "."
    return prompt


# large-v3 sometimes writes a whole 30 s window as lowercase run-on text with no sentence ends, and the captions then
# cannot split at sentences or speaker turns (2026-10-08: mother 638 words, games 934 words in one run). Heard again as
# its own clip, the same stretch comes back punctuated (games 3565-3665: 0 -> 22 sentence ends).
RUN_ON_WORDS = 40


def _ends(ws: list[dict]) -> int:
    return sum(x["w"][-1:] in ".?!" for x in ws)


def run_ons(tw: list[dict], min_words: int = RUN_ON_WORDS) -> list[tuple[int, int]]:
    """Index ranges [i, j) of at least min_words words with no . ? ! inside (the last word may end one)."""
    out, st = [], 0
    for i, x in enumerate(tw):
        if x["w"][-1:] in ".?!":
            if i + 1 - st >= min_words:
                out.append((st, i + 1))
            st = i + 1
    if len(tw) - st >= min_words:
        out.append((st, len(tw)))
    return out


REPUNCTUATE_PASSES = 3


def _widen(tw: list[dict], i: int, j: int, n: int) -> tuple[int, int]:
    """[i, j) grown by n whole sentences on each side, so a later pass starts the clip somewhere else."""
    for _ in range(n):
        while i > 0:
            i -= 1
            if i == 0 or tw[i - 1]["w"][-1:] in ".?!":
                break
        while j < len(tw):
            j += 1
            if tw[j - 1]["w"][-1:] in ".?!":
                break
    return i, j


def repunctuate(model, wav: Path, tw: list[dict], t0: float, prompt: str) -> tuple[list[dict], list[tuple]]:
    """Re-hear each run-on stretch as its own clip; keep the new words only when they carry more sentence ends and
    about the same number of words (a re-hearing that drops or invents speech is not kept). A stretch still run-on
    after a pass is heard again with one more sentence of context on each side (games 2026-10-08: one pass left
    3565-3610 lowercase)."""
    from faster_whisper import decode_audio
    audio, redone = None, []
    for k in range(REPUNCTUATE_PASSES):
        found = run_ons(tw)
        if not found:
            break
        audio = decode_audio(str(wav), sampling_rate=16000) if audio is None else audio
        tw, done = _repunctuate_pass(model, audio, tw, t0, prompt, found, k)
        redone += done
    return tw, sorted(redone)


def _repunctuate_pass(model, audio, tw, t0, prompt, found, widen):
    redone = []
    for i, j in reversed(found):
        i, j = _widen(tw, i, j, widen)
        a, b = max(t0, tw[i]["t"] - 0.3), tw[j - 1]["e"] + 0.3
        clip = audio[int((a - t0) * 16000): int((b - t0) * 16000)]
        segs, _ = model.transcribe(clip, word_timestamps=True, beam_size=5, initial_prompt=prompt,
                                   condition_on_previous_text=False)
        try:
            new = [{"t": round(float(w_.start) + a, 3), "e": round(float(w_.end) + a, 3), "w": w_.word.strip(),
                    "p": round(float(w_.probability), 3)} for sg in segs for w_ in sg.words]
        except IndexError:
            # faster-whisper's word aligner can fail on a segment with no text tokens (bunny w2TCZ6P6Y0s
            # 2026-10-12, find_alignment IndexError); this pass only improves punctuation, so keep the old words
            continue
        new = [x for x in new if x["t"] < b]
        old = tw[i:j]
        if new and _ends(new) > _ends(old) and 0.8 <= len(new) / len(old) <= 1.25:
            tw = tw[:i] + new + tw[j:]
            redone.append((a, b, _ends(old), _ends(new)))
    tw.sort(key=lambda x: x["t"])
    return tw, list(reversed(redone))


# ------------------------------------------------------------------ layout scan
def decode_gray(src: Path, t0_file: float, dur: float, fps: float | None, size=(TW, TH)) -> np.ndarray:
    vf = (f"fps={fps}," if fps else "") + f"scale={size[0]}:{size[1]}:flags=area,format=gray"
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t0_file):.4f}", "-t", f"{dur:.4f}", "-i", str(src),
                          "-vf", vf, "-f", "rawvideo", "-"], capture_output=True).stdout
    n = len(out) // (size[0] * size[1])
    return np.frombuffer(out[: n * size[0] * size[1]], np.uint8).reshape(n, size[1], size[0])


def probe_times(ts: np.ndarray, fr: np.ndarray, cw, grid: bool = False) -> tuple[list[float], np.ndarray]:
    """identify() probe times across the case window and the frames ruled out. The Zoom 2-up rules out the
    full court camera (the band above the tiles lights up) and a 2-up with one camera black. A grid (three
    or more tiles, no letterbox band - robbery ZoWTH78M-RE:7327, 2026-10-08) only rules out black frames:
    identify() then measures the grid itself and verifies Boyd's face, exactly as the Short does."""
    black = fr.reshape(len(fr), -1).mean(1) < 8
    if grid:
        bad = black
    else:
        mid = fr[:, int(0.28 * TH):int(0.72 * TH)]
        half_off = [((h_ < BLACK_LEVEL).reshape(len(fr), -1).mean(1) >= BLACK_FRAC) for h_ in
                    (mid[:, :, :TW // 2], mid[:, :, TW // 2:])]
        bad = fullcam_flags(fr, band_rows(None)) | black | half_off[0] | half_off[1]
    probes = []
    for k in range(N_PROBES):
        want = cw[0] + (cw[1] - cw[0]) * (k + 0.5) / N_PROBES
        ok_i = np.where(~bad & (np.abs(ts - want) <= 15))[0]
        if len(ok_i):
            probes.append(round(float(ts[ok_i[np.argmin(np.abs(ts[ok_i] - want))]]), 2))
    return sorted(set(probes)), bad


def tile_kind(res) -> tuple[str | None, str | None]:
    """("2up" | "grid", None) for an identify() result the long-form can use, else (None, the refusal). A grid is
    accepted when identify() verified Boyd's tile by face and chose the defendant's tile, as the Short pipeline
    does; the other tiles are ignored. Anything else - an unverified Boyd, one camera - is refused."""
    if not res.ok:
        return None, res.refusal
    n = len(res.tiles)
    if n == 2:
        return "2up", None
    if n >= 3 and str(res.layout).startswith("grid") and res.boyd is not None and res.defendant is not None:
        return "grid", None
    return None, f"not a Zoom 2-up or a verified grid: {n} camera tiles ({res.layout})"


def cache_ranges(house: Path, span, margin: float = 2.0) -> list[list[float]]:
    """Source spans worth caching: the whole span until an edit plan exists; then the span minus the plan's
    cuts (+- margin), merged. The renderer computes any uncached frame live, so this only trades disk for
    speed (2026-10-08: whole-span caches were 13-25 GB per long-form and filled D:)."""
    plan_path = Path(house) / "EDIT_PLAN.json"
    if not plan_path.is_file():
        return [list(span)]
    try:
        cuts = sorted((float(c[0]), float(c[1])) for c in json.load(open(plan_path, encoding="utf-8")).get("cuts") or [])
    except (OSError, ValueError, TypeError, IndexError):
        return [list(span)]
    out, at = [], float(span[0])
    for a, b in cuts:
        if b <= at or a >= span[1]:
            continue
        if a - margin > at:
            out.append([at, min(float(span[1]), a + margin)])
        at = max(at, b - margin)
    if at < span[1]:
        out.append([at, float(span[1])])
    return [r for r in out if r[1] - r[0] > 0.05] or [list(span)]


SPEAKER_GAP_S = 5.0


def covers(rng, span) -> bool:
    """The Short's speakers_words.json range covers the span within SPEAKER_GAP_S at each end."""
    return bool(rng) and rng[0] <= span[0] + SPEAKER_GAP_S and rng[1] >= span[1] - SPEAKER_GAP_S


def attribute_span(src: Path, off: float, words: list[dict], span, faces: dict) -> tuple[list[dict], dict]:
    """diarize.attribute_words over the whole span on large-v3's words (the pipeline's own attribution: voices
    tied to the identified faces, lips where no speech window covers a word). Returns (evidence rows in
    speakers_words.json's format, the attribution record)."""
    from types import SimpleNamespace

    from boydclips import diarize
    ws = [SimpleNamespace(t=float(x["t"]), e=float(x["e"]), w=str(x["w"]), aligned=True, measured=True,
                          sent_end=str(x["w"]).rstrip().endswith((".", "?", "!")), turn_hint=False)
          for x in sorted(words, key=lambda x: x["t"])]
    idx = [i for i, x in enumerate(ws) if span[0] <= x.t <= span[1]]
    att = diarize.attribute_words(src, off, ws, idx, (float(span[0]), float(span[1])),
                                  tuple(faces["boyd"]), tuple(faces["defendant"]))
    return att.evidence, att.as_dict()


def band_rows(tile_top: float | None) -> tuple[int, int]:
    """Rows (thumbnail scale) of the letterbox band above the tiles."""
    y1 = int(0.2 * TH) if tile_top is None else int((tile_top - TILE_INSET - 8) / (SH / TH))
    return 2, max(4, y1)


def fullcam_flags(thumbs: np.ndarray, rows) -> np.ndarray:
    return thumbs[:, rows[0]:rows[1], :].reshape(len(thumbs), -1).mean(1) > FULLCAM_BAND


def off_flags(thumbs: np.ndarray, rect) -> np.ndarray:
    """The tile is black (camera off: Zoom shows only the name)."""
    x, y, w, h = (int(round(v / (SW / TW))) for v in rect)
    t = thumbs[:, y:y + h, x:x + w].reshape(len(thumbs), -1)
    return ((t < BLACK_LEVEL).mean(1) >= BLACK_FRAC) & (t.mean(1) < BLACK_MEAN)


def to_spans(times: np.ndarray, flags: np.ndarray, step: float) -> list[list[float]]:
    spans = []
    for t, f in zip(times, flags):
        if not f:
            continue
        if spans and t - spans[-1][1] <= step * 1.01:
            spans[-1][1] = t
        else:
            spans.append([t, t])
    return [[a - step / 2, b + step / 2] for a, b in spans]


def refine_spans(src: Path, offset: float, spans, flagfn, clip) -> list[list[float]]:
    """Frame-accurate edges: decode +-0.4 s around each edge at the native 30 fps; clipped to `clip` (the span)."""
    out = []
    for a, b in spans:
        edges = []
        for e, want in ((a, True), (b, False)):
            k_lo = max(0, int(round((e - 0.4 - offset) * FPS)))
            fr = decode_gray(src, (k_lo + SEEK_IN) / FPS, 0.8, None)
            if not len(fr):
                edges.append(e)
                continue
            ts = offset + (k_lo + np.arange(len(fr))) / FPS
            fl = flagfn(fr)
            if want:   # first flagged frame
                idx = np.where(fl)[0]
                edges.append(float(ts[idx[0]]) if len(idx) else e)
            else:      # first unflagged frame after the last flagged one
                idx = np.where(fl)[0]
                after = np.where(~fl[idx[-1] + 1:])[0] if len(idx) else []
                edges.append(float(ts[idx[-1] + 1 + after[0]]) if len(idx) and len(after) else e)
        a2, b2 = max(clip[0], edges[0]), min(clip[1], max(edges[1], edges[0] + 1 / FPS))
        if b2 > a2:
            out.append([round(a2, 3), round(b2, 3)])
    return out


def in_spans(t: float, spans) -> bool:
    return any(a <= t < b for a, b in spans)


# ------------------------------------------------------------------ crops
def decode_sparse(src: Path, offset: float, span, every: float) -> list[tuple[float, np.ndarray]]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{span[0] - offset:.4f}", "-t", f"{span[1] - span[0]:.4f}",
                          "-i", str(src), "-vf", f"fps=1/{every}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True).stdout
    n = len(raw) // (SW * SH * 3)
    arr = np.frombuffer(raw[: n * SW * SH * 3], np.uint8).reshape(n, SH, SW, 3)
    return [(span[0] + k * every, arr[k]) for k in range(n)]


def measure_label(frames, tile) -> tuple[list[int], str]:
    """Zoom's name label at the bottom-left of the tile: 34 px tall, as wide as the white name text (measured per
    frame: the run of white columns from the tile's left edge, median over frames) plus its dark box's padding."""
    x, y, w, h = tile
    rx0, ry1 = x - TILE_INSET, y + h + TILE_INSET
    rights = []
    for _t, fr in frames:
        g = fr[max(0, ry1 - 26):ry1 - 6, rx0:x + w].min(axis=2).max(axis=0)   # white: every channel bright
        white = np.where(g > 200)[0]
        last = None
        for cidx in white:
            if (last is None and cidx > 40) or (last is not None and cidx - last > 16):
                break
            last = cidx
        if last is not None:
            rights.append(rx0 + last)
    if len(rights) >= max(2, len(frames) // 3):
        right, how = int(np.median(rights)) + 10, f"measured on {len(rights)}/{len(frames)} frames"
    else:
        right, how = int(rx0 + 0.45 * (w + 2 * TILE_INSET)), "not measurable - assumed 45% of the tile"
    return [rx0, ry1 - LABEL_H, right - rx0, LABEL_H], how


def overlaps(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def fit_crop(face, tile, label) -> tuple[list[int], list[str]]:
    """16:9 crop on one person: centred on the face, face 35 % down, width clamp(face_w*9, 360, tile width), inside
    the (already inset) tile and clear of the name label."""
    fx, fy, fw, fh = face
    cx, cy = fx + fw / 2, fy + fh / 2
    x0, y0 = tile[0] + EDGE_SAFETY, tile[1] + EDGE_SAFETY
    x1, y1 = tile[0] + tile[2] - EDGE_SAFETY, tile[1] + tile[3] - EDGE_SAFETY
    notes = []

    def place(bottom):
        w = min(max(fw * FACE_CROP_MULT, CROP_MIN_W), x1 - x0)
        if w * 9 / 16 > bottom - y0:
            w = (bottom - y0) * 16 / 9
        w = int(w) - int(w) % 2
        h = int(round(w * 9 / 16))
        x = int(round(min(max(cx - w / 2, x0), x1 - w)))
        y = int(round(min(max(cy - FACE_DOWN * h, y0), bottom - h)))
        return [x, y, w, h]

    r = place(y1)
    if overlaps(r, label):
        r = place(min(y1, label[1] - 2))
        notes.append("kept above the name label")
    if r[2] < CROP_MIN_W:
        notes.append(f"tile allows only {r[2]} px (< {CROP_MIN_W})")
    if abs((r[0] + r[2] / 2) - cx) > 2:
        notes.append(f"face {cx - r[0]:.0f} px from the crop's left edge (not centred: tile edge)")
    return r, notes


def to_crop_frame(box, crop):
    """Source-pixel box (x, y, w, h) -> [cx, cy, w] in the crop's own 1920x1080 frame."""
    x, y, w, h = box
    sx, sy = W / crop[2], H / crop[3]
    return [round((x + w / 2 - crop[0]) * sx, 1), round((y + h / 2 - crop[1]) * sy, 1), round(w * sx, 1)]


def neighbour_limits(frames, crop, prior, breaks) -> tuple[list[float], dict]:
    """face_x_limits for the defendant: halfway to the nearest other adult-size face standing beside them (a lawyer,
    a deputy) seen in 2+ sparse frames, so the tracker cannot jump to them."""
    import cv2
    from identity import faces_in
    x, y, w, h = crop
    pts = []
    for t, fr in frames:
        if in_spans(t, breaks):
            continue
        for r in faces_in(cv2.resize(fr[y:y + h, x:x + w], (W, H)), 0.6):
            if TRACK_SIZE[0] * prior[2] < r[2] < TRACK_SIZE[1] * prior[2]:
                pts.append((float(r[0] + r[2] / 2), t))
    pts.sort()
    groups = []
    for cx, t in pts:
        if groups and cx - groups[-1][-1][0] <= prior[2]:
            groups[-1].append((cx, t))
        else:
            groups.append([(cx, t)])
    people = [(float(np.median([p[0] for p in g])), len({p[1] for p in g})) for g in groups]
    people = [p for p in people if p[1] >= 2]
    if not people:
        return [0.0, float(W)], {"people": [], "note": "no faces of his size in the sparse frames"}
    me = min(range(len(people)), key=lambda i: abs(people[i][0] - prior[0]))
    mx = people[me][0]
    left = [p[0] for p in people if p[0] < mx - 0.5 * prior[2]]
    right = [p[0] for p in people if p[0] > mx + 0.5 * prior[2]]
    lo = (max(left) + mx) / 2 if left else 0.0
    hi = (min(right) + mx) / 2 if right else float(W)
    return [round(lo, 1), round(hi, 1)], {"people": [[round(p[0], 1), p[1]] for p in people], "defendant_x": round(mx, 1),
                                          "of_frames": len(frames)}


# ------------------------------------------------------------------ track (house_longform.run_track, parallel)
_DET = {}
# Measured 2026-10-10 (out/team-2026-10-07/fast-track.md): the YuNet pass on a 1920x1080 upscale of each crop is ~99 % of
# the track step. The old settings were every 2nd frame (15 samples/s) at full 1920x1080; the defaults below sample
# every 6th frame (5/s; run_track interpolates between samples, then the 1 s median) at 0.5 scale.
TRACK_STEP = 6                        # frames between face samples (30 fps source): 2 = the old 15/s
TRACK_DET_SCALE = 1.0                 # detector input = crop upscaled to (W, H) x this; 1.0 = the old full size


TRACK_ROI = True                      # search a window around the last face (whole frame on a miss and every few seconds)
ROI_PAD, ROI_QUANT, ROI_FULL_EVERY = 1.0, 64, 15   # window = face +-1 face size; shapes in 64 px steps; whole frame every 15th sample


_CV_THREADS = 1                       # OpenCV threads per detection worker; run_track sets it through the pool initializer


def cv_threads_for(workers: int) -> int:
    """OpenCV threads for each of `workers` detection processes: the cores auto_workers leaves free, shared out, at
    most 8. When memory caps the pool at 1-2 workers, one thread each left most of the CPU idle (2026-10-12 Henson
    pilot: 1 worker, 1156 s for a 741 s span, CPU ~50 %). Measured on real 8QtrkTf2HIY crops (1920x1080 YuNet):
    1 thread 182 ms, 4 threads 93 ms, 8 threads 58 ms per detect, and the faces are bit-identical at 1, 4 and 8."""
    return max(1, min(8, ((os.cpu_count() or 8) - 4) // max(1, int(workers))))


def _init_worker(threads: int = 1):
    global _CV_THREADS
    _CV_THREADS = max(1, int(threads))


def _detector(scale: float = 1.0):
    """One YuNet per worker and input scale (identical to identity.faces_in(img, 0.6) at scale 1.0)."""
    key = round(float(scale), 4)
    if key not in _DET:
        import cv2
        import identity
        cv2.setNumThreads(_CV_THREADS)
        _DET[key] = cv2.FaceDetectorYN.create(identity.YUNET, "", (int(round(W * key)), int(round(H * key))), 0.6, 0.3, 5000)
    return _DET[key]


def sample_frames(tnf: int, step: int) -> list[int]:
    """Frame numbers that get a face search: 0, step, 2*step ... below tnf."""
    return list(range(0, int(tnf), max(1, int(step))))


def interp_track(samples: np.ndarray, tnf: int, window: int = 15) -> np.ndarray:
    """(tnf, 4) boxes from sparse samples (NaN rows = no sample): linear interpolation to every frame, then the 1 s
    running median the renderer's face-follow expects (+-window frames)."""
    a = np.array(samples, np.float32)
    idx = np.where(~np.isnan(a[:, 0]))[0]
    for j in range(4):
        a[:, j] = np.interp(np.arange(tnf), idx, a[idx, j])
    return np.array([np.median(a[max(0, n - window):n + window + 1], 0) for n in range(tnf)], np.float32)


def roi_window(box, pad: float = ROI_PAD, quant: int = ROI_QUANT):
    """Window (x0, y0, x1, y1) in the 1920x1080 crop frame around a face box: pad x the face's width/height each side,
    sizes rounded up to `quant` pixels (few distinct detector shapes), clamped to the frame."""
    x, y, w, h = box[:4]
    cx, cy = x + w / 2, y + h / 2
    ww = min(W, max(quant, int(-(-(2 * pad + 1) * w // quant) * quant)))
    wh = min(H, max(quant, int(-(-(2 * pad + 1) * h // quant) * quant)))
    x0 = int(min(max(0, round(cx - ww / 2)), W - ww))
    y0 = int(min(max(0, round(cy - wh / 2)), H - wh))
    return x0, y0, x0 + ww, y0 + wh


def faces_in_crop(det, fr, crop, last, scale: float, full: bool):
    """Faces (x, y, w, h in the crop's 1920x1080 frame) in one source crop. With `last` (the previous search's best
    face) and not `full`, only a window around it is searched at the same pixel scale as a whole-frame search; no face
    there -> the whole frame is searched. Returns (faces, searched_whole_frame)."""
    import cv2
    x, y, w, h = crop
    sub = fr[y:y + h, x:x + w]
    fx, fy = W / w, H / h
    if last is not None and not full:
        x0, y0, x1, y1 = roi_window(last)
        sx0, sy0 = int(x0 / fx), int(y0 / fy)
        sx1, sy1 = min(w, int(-(-x1 // fx))), min(h, int(-(-y1 // fy)))
        piece = sub[sy0:sy1, sx0:sx1]
        pw, ph = int(round((sx1 - sx0) * fx * scale)), int(round((sy1 - sy0) * fy * scale))
        if pw >= 64 and ph >= 64:
            det.setInputSize((pw, ph))
            _, r = det.detect(cv2.resize(piece, (pw, ph)))
            if r is not None and len(r):
                ox, oy = sx0 * fx, sy0 * fy
                return [[float(f[0]) / scale + ox, float(f[1]) / scale + oy, float(f[2]) / scale, float(f[3]) / scale]
                        for f in r], False
    det.setInputSize((int(round(W * scale)), int(round(H * scale))))
    _, r = det.detect(cv2.resize(sub, (int(round(W * scale)), int(round(H * scale)))))
    return ([] if r is None else [[float(v) / scale for v in f[:4]] for f in r]), True


def _detect_job(job):
    """Faces in each crop on every `step`-th frame n0..n1 of the span (house_longform.run_track's per-frame part)."""
    src, t_file, n0, n1, crops, skip = job[:6]
    step = job[6] if len(job) > 6 else 2
    scale = job[7] if len(job) > 7 else 1.0
    use_roi = job[8] if len(job) > 8 else False
    det = _detector(scale)
    # -threads 2: the same frames (md5-identical, 300 frames of 8QtrkTf2HIY) with 146 MB peak instead of 200 MB per
    # decoder; the detector, not the decoder, is the bottleneck (0.45 s per 300 frames either way).
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{t_file:.4f}", "-i", str(src),
                            "-frames:v", str(n1 - n0),
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    out = {}
    last = {k: None for k in crops}
    since_full = {k: 0 for k in crops}
    for n in range(n0, n1):
        raw = dec.stdout.read(SW * SH * 3)
        if len(raw) < SW * SH * 3:
            break
        if n % step:
            continue
        fr = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
        row = {}
        for k, crop in crops.items():
            if n in skip.get(k, ()):
                last[k] = None
                continue
            if use_roi:
                full = since_full[k] >= ROI_FULL_EVERY
                faces, whole = faces_in_crop(det, fr, crop, last[k], scale, full)
                since_full[k] = 0 if whole else since_full[k] + 1
                last[k] = max(faces, key=lambda f: f[2]) if faces else None
            else:
                faces, _ = faces_in_crop(det, fr, crop, None, scale, True)
            row[k] = faces
        out[n] = row
    dec.stdout.close()
    try:
        dec.wait(timeout=30)
    except subprocess.TimeoutExpired:
        dec.kill()
    return out


def run_track(src: Path, offset: float, span, crops, priors, limits, breaks, workers: int,
              step: int = TRACK_STEP, det_scale: float = TRACK_DET_SCALE, roi: bool = TRACK_ROI) -> tuple[dict, dict]:
    tnf = int((span[1] - span[0]) * FPS)
    samples = sample_frames(tnf, step)
    skip = {k: set() for k in crops}
    for n in samples:          # no face search where the tile is not the person (measured layout breaks)
        t = span[0] + n / FPS
        if in_spans(t, breaks["fullcam"]):
            skip["boyd"].add(n)
            skip["defendant"].add(n)
        elif in_spans(t, breaks["boyd_off"]):
            skip["boyd"].add(n)
        elif in_spans(t, breaks.get("defendant_off", [])):
            skip["defendant"].add(n)
    block = step * -(-300 // step)       # whole number of steps per block, so every block samples the same frames
    jobs = [(src, span[0] - offset + (n0 + SEEK_IN) / FPS, n0, min(tnf, n0 + block), crops,
             {k: {n for n in v if n0 <= n < n0 + block} for k, v in skip.items()}, step, det_scale, roi)
            for n0 in range(0, tnf, block)]
    cands = {}
    with ProcessPoolExecutor(workers, initializer=_init_worker, initargs=(cv_threads_for(workers),)) as ex:
        for part in ex.map(_detect_job, jobs):
            cands.update(part)
    # the sequential choice, exactly as run_track: nearest to where they were, a face their size, inside the limits
    out = {k: np.full((tnf, 4), np.nan, np.float32) for k in crops}
    prev = {k: tuple(v) for k, v in priors.items()}
    lost = {k: 0 for k in crops}
    for n in samples:
        row = cands.get(n)
        if row is None:
            break
        for k in crops:
            cs = [r for r in row.get(k, []) if TRACK_SIZE[0] * priors[k][2] < r[2] < TRACK_SIZE[1] * priors[k][2]]
            lim = limits.get(k)
            if lim:
                cs = [r for r in cs if lim[0] <= r[0] + r[2] / 2 <= lim[1]]
            px, py, _ = prev[k] if lost[k] < 45 else priors[k]
            best = min(cs, key=lambda r: np.hypot(r[0] + r[2] / 2 - px, r[1] + r[3] / 2 - py), default=None)
            if best is not None and np.hypot(best[0] + best[2] / 2 - px, best[1] + best[3] / 2 - py) < 380:
                out[k][n] = best[:4]
                prev[k] = (best[0] + best[2] / 2, best[1] + best[3] / 2, best[2])
                lost[k] = 0
            else:
                lost[k] += step
    stats = {}
    for k in crops:
        a = out[k]
        idx = np.where(~np.isnan(a[:, 0]))[0]
        if len(idx):
            out[k] = interp_track(a, tnf)
        else:                            # never seen: the prior box (recorded as a failure below)
            cx, cy, w = priors[k]
            a[:] = (cx - w / 2, cy - 0.6 * w, w, 1.2 * w)
            out[k] = interp_track(a, tnf)
        gaps = np.diff(np.concatenate([[-step], idx, [tnf]])) if len(idx) else np.array([tnf])
        lost_runs, run0 = [], None                       # searched and not found, 3 s or longer
        found = set(int(v) for v in idx)
        for n in samples + [tnf]:
            miss = n < tnf and n not in found and n not in skip[k]
            if miss and run0 is None:
                run0 = n
            elif not miss and run0 is not None:
                if (n - run0) / FPS >= 3.0:
                    lost_runs.append([round(span[0] + run0 / FPS, 2), round(span[0] + n / FPS, 2)])
                run0 = None
        stats[k] = {"detected": int(len(idx)), "of": int(len(samples)),
                    "searched": int(len(samples) - len(skip[k])),
                    "longest_gap_s": round(float(gaps.max()) / FPS, 2), "lost_over_3s": lost_runs}
    return out, stats


def auto_workers(what: str = "face-detection") -> int:
    """Worker processes (face detection, tile cache): cores minus 4, capped by free memory. Measured 2026-09-30: 16
    detection workers beside a running render and a 12-worker tile cache ran the machine out of commit ("The paging
    file is too small", cv2 "bad allocation")."""
    try:
        from run_chunks import memory_gb
        ram, commit = memory_gb()
    except Exception:  # noqa: BLE001
        ram, commit = 8.0, 12.0
    n = max(1, min(12, (os.cpu_count() or 8) - 4, int((ram - 2.0) // WORKER_RAM_GB),
                   int((commit - 4.0) // WORKER_COMMIT_GB)))
    print(f"          ({ram:.1f} GB RAM free, {commit:.1f} GB commit headroom -> {n} {what} workers)")
    return n


# ------------------------------------------------------------------ steps
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("case_dir")
    ap.add_argument("--force", nargs="*", default=None, metavar="STEP",
                    help=f"remake steps (none listed = all): {', '.join(STEPS)}")
    ap.add_argument("--workers", type=int, default=0, help="face-detection processes (0 = size from free memory)")
    ap.add_argument("--tilecache-only", action="store_true",
                    help="build the tile cache for the spans the edit plan keeps (run after the plan; writes TILECACHE.json)")
    ap.add_argument("--plan", default=None, help="the EDIT_PLAN.json to cache for (default: the house folder's)")
    args = ap.parse_args()
    from boydclips import case_lock
    with case_lock.folder(Path(args.case_dir)):
        if args.tilecache_only:
            return tilecache_only(args)
        return _main_locked(args)


def tilecache_only(args) -> int:
    """The tile cache for an existing prep, limited to the spans the edit plan plays (+-2 s). Writes TILECACHE.json
    (never PREP.json: the plan's input fingerprint covers PREP.json). Frames already cached - at any quality - are
    kept. Without a plan the whole span is cached, as before."""
    c = resolve_case(args.case_dir)
    house = c["house"]
    prep = json.load(open(house / PREP_NAME, encoding="utf-8"))
    if prep.get("ok") is not True:
        print(f"tilecache REFUSED - prep is not complete ({prep.get('refusal')})")
        return 2
    import tilecache
    src, off, span, crops = c["source"], c["offset"], prep["span"], prep["tiles"]
    plan = Path(args.plan) if args.plan else house / "EDIT_PLAN.json"
    ranges = cache_ranges(plan.parent, span) if plan.is_file() and plan.name == "EDIT_PLAN.json" \
        else cache_ranges(house, span)
    frames = frames_of(ranges, off, span, prep["video"]["duration"])
    missing = {who: sum(not tilecache.complete(tilecache.cache_dir(src, who, crops[who]) / f"{k:06d}.jpg")
                        for k in frames) for who in crops}
    rec = {"ranges": ranges, "cached_frames": len(frames), "plan": rel(plan) if plan.is_file() else None,
           "dirs": {w: str(tilecache.cache_dir(src, w, crops[w])) for w in crops}}
    rc = 0
    if any(missing.values()):
        t0 = time.time()
        cmd = [sys.executable, str(ROOT / "research/longform_style/tilecache.py"), "--src", str(src),
               "--offset", f"{off}", "--workers", str(args.workers or auto_workers("tile-cache"))]
        for a_, b_ in ranges:
            cmd += ["--span", f"{a_}", f"{b_}"]
        for who in ("boyd", "defendant"):
            cmd += ["--tile", who, *[str(v) for v in crops[who]]]
        log = house / "tilecache.log"
        # GPU first (Nathan 2026-10-12: "switch whatever can go to the gpu"): research/longform_style/tilecache_gpu.py
        # writes the same files ~13x faster (knife case: 47 frames/s vs 3.7 with the RAM-capped CPU pool; SSIM vs the
        # CPU tile 0.989-0.994). It needs a Python with CUDA torch (BOYD_GPU_PYTHON, default miniconda's). Whatever
        # it leaves missing, the CPU builder below still makes.
        gpu_py = os.environ.get("BOYD_GPU_PYTHON", str(Path.home() / "miniconda3" / "python.exe"))
        if gpu_py and os.environ.get("BOYD_TILECACHE_GPU", "1") != "0" and Path(gpu_py).is_file():
            gcmd = [gpu_py, str(ROOT / "research/longform_style/tilecache_gpu.py")] + cmd[2:]
            gcmd[gcmd.index("--workers") + 1] = "10"
            with open(house / "tilecache_gpu.log", "w") as fh:
                grc = subprocess.run(gcmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT)).returncode
            rec.update(gpu_returncode=grc, gpu_seconds=round(time.time() - t0, 1))
        with open(log, "w") as fh:
            rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT),
                                env=dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")).returncode
        missing = {who: sum(not tilecache.complete(tilecache.cache_dir(src, who, crops[who]) / f"{k:06d}.jpg")
                            for k in frames) for who in crops}
        rec.update(returncode=rc, log=rel(log), seconds=round(time.time() - t0, 1))
    rec.update(ok=rc == 0 and not any(missing.values()), missing=missing,
               updated=time.strftime("%Y-%m-%d %H:%M:%S"))
    (house / "TILECACHE.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(f"tilecache {len(ranges)} span(s), {len(frames)} frames x2, missing {missing}")
    # an incomplete cache is not fatal: house_longform renders any uncached frame live
    return 0


def frames_of(ranges, off, span, duration) -> list[int]:
    """Source frame numbers of `ranges`, inside the prep span and the file."""
    k0 = int(round((span[0] - off) * FPS))
    k1 = min(int(round((span[1] - off) * FPS)), int(duration * FPS))
    return sorted({k for a_, b_ in ranges for k in range(max(k0, int(round((a_ - off) * FPS))),
                                                         min(k1, int(round((b_ - off) * FPS))))})


def _main_locked(args):
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")     # inherited by the worker processes
    force = set(STEPS) if args.force == [] else set(args.force or [])
    bad = force - set(STEPS)
    if bad:
        sys.exit(f"unknown step(s) for --force: {', '.join(sorted(bad))}")

    try:
        c = resolve_case(args.case_dir)
    except Refusal as exc:
        sys.exit(f"REFUSED: {exc}")
    house = c["house"]
    house.mkdir(exist_ok=True)
    prep_path = house / PREP_NAME
    prep = {}
    if prep_path.exists():
        prep = json.load(open(prep_path, encoding="utf-8"))
        if prep.get("tool") != "tools/house_prep.py":
            print(f"  (an existing {PREP_NAME} not written by this tool kept as {keep_previous(prep_path).name})")
            prep = {}
    steps = prep.setdefault("steps", {})
    src, off = c["source"], c["offset"]
    vid = probe_video(src)

    def save():
        prep["tool"] = "tools/house_prep.py"
        prep["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        tmp = prep_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(prep, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(prep_path)

    def refuse(step, reason):
        prep["ok"] = False
        prep["refusal"] = f"{step}: {reason}"
        prep.pop("plan_fields", None)       # nothing for the planner to copy from a refused prep
        steps[step] = {**steps.get(step, {}), "ok": False, "refusal": reason}
        save()
        print(f"{step:9s} REFUSED - {reason}")
        print(f"PREP.json ok=false: {prep['refusal']}")
        sys.exit(2)

    def fresh(step, fp, *files):
        """True when the step must run. A file this tool did not make (no record) is not overwritten without
        --force; a remade file's previous version is kept."""
        rec = steps.get(step) or {}
        exist = [f for f in files if Path(f).exists()]
        if step in force:
            for f in exist:
                keep_previous(Path(f))
            return True
        if rec.get("inputs") == fp and rec.get("ok") and len(exist) == len(files):
            return False
        if exist and not rec.get("inputs"):
            raise Refusal(f"{', '.join(Path(f).name for f in exist)} exists but was not made by house_prep for these "
                          f"inputs - rerun with --force {step} to remake it (the old file is kept)")
        for f in exist:
            keep_previous(Path(f))
        return True

    print("house dir:", rel(house))
    # ---- span
    sec_end = min(c["section_window"][1], off + vid["duration"])
    cw = [max(c["case_window"][0], off), min(c["case_window"][1], sec_end)]
    if cw[1] - cw[0] < 5:
        refuse("span", f"case window {c['case_window']} is not inside the section file {off}-{sec_end:.1f}")
    s0 = max(off, cw[0] - PAD_S)
    s1 = min(sec_end - 1.0 / FPS, cw[1] + PAD_S)
    s0 = off + round((s0 - off) * FPS) / FPS                  # on the source frame grid
    s1 = off + int((s1 - off) * FPS) / FPS
    span = [round(s0, 4), round(s1, 4)]
    notes = []
    if abs(vid["fps"] - FPS) > 0.01:
        notes.append(f"section file is {vid['fps']:.3f} fps; the renderer assumes {FPS}")
    sw = json.load(open(c["speakers_words"], encoding="utf-8"))
    sw_rng = [min(x["t"] for x in sw), max(x["e"] for x in sw)] if sw else [0, 0]
    if sw_rng[0] > span[0] + 5 or sw_rng[1] < span[1] - 5:
        notes.append(f"speakers_words.json covers {sw_rng[0]:.1f}-{sw_rng[1]:.1f} of span {span[0]:.1f}-{span[1]:.1f}: "
                     "house_longform labels words outside it as Boyd")
    prep.update({"ok": None, "refusal": None, "case": c["case_key"], "review_dir": rel(c["review"]),
                 "package_dir": rel(c["package"]) if c["package"] else None,
                 "case_file": rel(c["case_file"]) if c["case_file"] else None,
                 "source": rel(src), "offset": off, "section_window": [off, round(sec_end, 3)],
                 "video": vid, "speakers_words": rel(c["speakers_words"]), "speakers_words_range": sw_rng,
                 "case_window": c["case_window"], "span": span, "notes": notes})
    steps["span"] = {"ok": True, "span": span}
    save()
    print(f"span      {span[0]:.2f}-{span[1]:.2f} ({span[1] - span[0]:.1f} s; case {cw[0]:.1f}-{cw[1]:.1f} +-{PAD_S:g} s, "
          f"section {off:.1f}-{sec_end:.1f})")

    thumbs = None

    def scan():
        nonlocal thumbs
        if thumbs is None:
            t = time.time()
            fr = decode_gray(src, span[0] - off, span[1] - span[0], SCAN_FPS)
            thumbs = (span[0] + np.arange(len(fr)) / SCAN_FPS, fr)
            print(f"          (layout scan: {len(fr)} frames at {SCAN_FPS} fps in {time.time() - t:.0f} s)")
        return thumbs

    try:
        # ---- tiles: whose face is in which Zoom tile (the Short pipeline's identify, probes across the case)
        iw = [float(v) for v in c["identity_window"]] if c.get("identity_window") else cw
        fp_tiles = {"source": rel(src), "offset": off, "case_window": cw, "span": span}
        if iw != cw:
            fp_tiles["identity_window"] = iw
        if fresh("tiles", fp_tiles):
            t0 = time.time()
            ts, fr = scan()
            # no probe on the full court camera, a black frame, or a 2-up whose left or right camera is off
            probes, bad = probe_times(ts, fr, iw)
            grid_try = False
            if len(probes) < 5:
                # not the 2-up for most of the case: try it as a Zoom grid (identify() measures the tiles and
                # verifies Boyd's face; anything it cannot verify is still refused below)
                probes, bad = probe_times(ts, fr, iw, grid=True)
                grid_try = True
            if len(probes) < 5:
                refuse("tiles", f"only {len(probes)} usable probe frames in the case: {100 * float(bad.mean()):.0f}% of "
                                f"the span is black or not a Zoom layout - not the Zoom 2-up or grid layout")
            from boydclips import short_tiles

            # Who speaks to Boyd: whose lips move while the other voice speaks (diarize, ECAPA) - first over the
            # Short's own exchange, then over the Short's whole region, as pipeline.py's callback does. Over a whole
            # region counsel can out-talk the defendant: on 3S7qk31dXdU:1 (2026-09-30) the Short's region framed the
            # defence lawyer (0.97 vs 0.71) because he talks for 25 s before the defendant says a word.
            regions = []
            segs = [s_ for s_ in c["short_segments"] if span[0] <= s_[0] < s_[1] <= span[1]]
            if segs:
                regions.append((max(span[0], min(s_[0] for s_ in segs) - 2.0),
                                min(span[1], max(s_[1] for s_ in segs) + 2.0)))
            r_ = c["short_region"]
            regions.append(tuple(r_) if r_ and span[0] <= r_[0] < r_[1] <= span[1] else tuple(cw))
            spoke = []

            def speaking(boyd_face, faces):
                from boydclips import diarize
                if grid_try and c.get("short_tiles"):
                    sc = short_defendant_scores(faces, c["short_tiles"]["defendant"])
                    spoke.append({"from": "the Short's verified defendant tile", "tile": c["short_tiles"]["defendant"],
                                  "scores": {str(k): v for k, v in sc.items()}})
                    return sc
                sc = {}
                for reg in regions:
                    sc = diarize.speaking_scores(src, off, reg, boyd_face, faces) or {}
                    vals = sorted((v for v in sc.values() if v is not None), reverse=True)
                    spoke.append({"region": [round(v, 2) for v in reg],
                                  "scores": {str(k): round(v, 3) for k, v in sc.items() if v is not None},
                                  "faces": {str(k): [round(float(v), 1) for v in f] for k, f in faces.items()}})
                    if len(vals) >= 2 and vals[0] - vals[1] >= 0.15:
                        break
                return sc

            rec_f = house / "RECORDS.json"           # the records-verified name, when the case has one
            try:
                dname = json.loads(rec_f.read_text(encoding="utf-8")).get("name") if rec_f.is_file() else None
            except (OSError, ValueError):
                dname = None
            res = short_tiles.identify(src, off, probes, speech_activity=speaking, defendant_name=dname)
            rec = {"ok": False, "inputs": fp_tiles, "probes": probes, "identify": res.as_dict(), "speaking": spoke,
                   "seconds": round(time.time() - t0, 1)}
            steps["tiles"] = rec
            kind, why = tile_kind(res)
            if kind is None and c.get("speaker_view"):
                one = res.tiles[0] if len(res.tiles) == 1 else None
                if one is None or int(one.get("boyd_wins", 0)) < 3:
                    refuse("tiles", f"speaker view: Boyd not recognised on 3+ frames of the single camera ({why})")
                sf = c.get("speaker_faces") or {}
                tile = [one["x"], one["y"], one["w"], one["h"]]
                cx, cy = one["x"] + one["w"] / 2, one["y"] + one["h"] / 2
                centre = [cx - one["h"] * .15, cy - one["h"] * .25, one["h"] * .3, one["h"] * .38]
                rec.update({"ok": True, "layout_kind": "speaker",
                            "zoom_tiles": {"boyd": tile, "defendant": tile},
                            "faces": {"boyd": sf.get("boyd") or (list(res.boyd_face) if res.boyd_face else centre),
                                      "defendant": sf.get("defendant") or centre},
                            "speaker_view": f"Boyd recognised on {one.get('boyd_wins')}/{res.frames} frames"})
                save()
                print(f"tiles     speaker view: one camera {tile}, Boyd on {one.get('boyd_wins')}/{res.frames} frames")
                kind = "speaker"
            if kind is None:
                refuse("tiles", why)
            if kind == "speaker":
                pass
            elif grid_try and kind == "2up":
                refuse("tiles", "probes were taken off the 2-up filter but identify() found a 2-up - rerun with --force")
            if kind == "speaker":
                pass
            elif res.defendant_face is None:
                refuse("tiles", "the defendant's face could not be measured in their tile")
            if kind != "speaker":
              rec.update({"ok": True, "layout_kind": kind,
                        "zoom_tiles": {"boyd": [res.boyd.x, res.boyd.y, res.boyd.w, res.boyd.h],
                                                   "defendant": [res.defendant.x, res.defendant.y, res.defendant.w,
                                                                 res.defendant.h]},
                        "faces": {"boyd": [round(v, 1) for v in res.boyd_face],
                                  "defendant": [round(v, 1) for v in res.defendant_face]}})
            save()
            print(f"tiles     Boyd {rec['zoom_tiles']['boyd']} (cosine {res.boyd_score:.2f}, {res.boyd_frames}/{res.frames}) | "
                  f"defendant {rec['zoom_tiles']['defendant']} ({res.defendant_method}) [{rec['seconds']} s]")
        else:
            rec = steps["tiles"]
            print(f"tiles     kept: Boyd {rec['zoom_tiles']['boyd']} | defendant {rec['zoom_tiles']['defendant']}")
        zt, faces = steps["tiles"]["zoom_tiles"], steps["tiles"]["faces"]

        # ---- layout breaks: full court camera (the band above the tiles lights up) / a tile gone black
        fp_layout = {"source": rel(src), "span": span, "zoom_tiles": zt}
        if fresh("layout", fp_layout):
            t0 = time.time()
            ts, fr = scan()
            rows = band_rows(min(zt["boyd"][1], zt["defendant"][1]))
            grid = steps["tiles"].get("layout_kind") == "grid"
            if steps["tiles"].get("layout_kind") == "speaker":
                fc = np.ones(len(fr), dtype=bool)
            elif grid:
                # a grid has no letterbox band to watch for the full court camera; a camera going black is
                # still found per tile below
                fc = np.zeros(len(fr), dtype=bool)
            elif float(np.median(fr[:, rows[0]:rows[1], :])) > FULLCAM_BAND / 2:
                refuse("layout", "no dark letterbox band above the tiles for most of the span - not the Zoom 2-up layout")
            else:
                fc = fullcam_flags(fr, rows)
            bo = off_flags(fr, zt["boyd"]) & ~fc
            do = off_flags(fr, zt["defendant"]) & ~fc
            step = 1.0 / SCAN_FPS
            def fcf(f):
                return np.zeros(len(f), dtype=bool) if grid else fullcam_flags(f, rows)
            brk = {"fullcam": refine_spans(src, off, to_spans(ts, fc, step), fcf, span),
                   "boyd_off": refine_spans(src, off, to_spans(ts, bo, step),
                                            lambda f: off_flags(f, zt["boyd"]) & ~fcf(f), span),
                   "defendant_off": refine_spans(src, off, to_spans(ts, do, step),
                                                 lambda f: off_flags(f, zt["defendant"]) & ~fcf(f), span)}
            steps["layout"] = {"ok": True, "inputs": fp_layout, **brk, "samples": int(len(fr)), "band_rows": list(rows),
                               "seconds": round(time.time() - t0, 1)}
            save()
            took = f"[{steps['layout']['seconds']} s]"
        else:
            brk = {k: steps["layout"][k] for k in ("fullcam", "boyd_off", "defendant_off")}
            took = "(kept)"
        print(f"layout    fullcam {brk['fullcam']} | boyd_off {brk['boyd_off']} | defendant_off {brk['defendant_off']} {took}")
        breaks_all = brk["fullcam"] + brk["boyd_off"]
        # speaker view: the one camera IS the picture for the whole case, so crops/labels measure every frame
        crop_skip = [] if steps["tiles"].get("layout_kind") == "speaker" else breaks_all

        # ---- crops: a 16:9 window on each person, clear of Zoom's border and name label
        fp_crops = {"zoom_tiles": zt, "faces": faces, "span": span, "breaks": brk}
        if fresh("crops", fp_crops):
            t0 = time.time()
            sparse = [x for x in decode_sparse(src, off, span, SPARSE_EVERY_S) if not in_spans(x[0], crop_skip)]
            if len(sparse) < 3:
                refuse("crops", f"only {len(sparse)} usable full-resolution frames in the span")
            crops, priors, labels, cnotes = {}, {}, {}, {}
            for who in ("boyd", "defendant"):
                lab, how = measure_label(sparse, zt[who])
                crop, why = fit_crop(faces[who], zt[who], lab)
                crops[who], labels[who] = crop, {"rect": lab, "how": how}
                priors[who] = to_crop_frame(faces[who], crop)
                cnotes[who] = why
            limits, lrec = neighbour_limits(sparse, crops["defendant"], priors["defendant"], crop_skip)
            steps["crops"] = {"ok": True, "inputs": fp_crops, "crops": crops, "face_priors": priors,
                              "face_x_limits": {"defendant": limits}, "labels": labels, "notes": cnotes,
                              "neighbours": lrec, "sparse_frames": len(sparse), "seconds": round(time.time() - t0, 1)}
            save()
            took = f"[{steps['crops']['seconds']} s]"
        else:
            took = "(kept)"
        cr = steps["crops"]
        crops, priors, limits = cr["crops"], cr["face_priors"], cr["face_x_limits"]
        print(f"crops     Boyd {crops['boyd']} prior {priors['boyd']} | defendant {crops['defendant']} prior "
              f"{priors['defendant']} x-limits {limits['defendant']} {took}")

        # ---- the block house_plan copies into EDIT_PLAN.json
        pf = {"case": c["case_key"], "source": rel(src), "offset": off, "speakers_words": rel(c["speakers_words"]),
              "source_tiles": zt,
              "source_selection": c.get("source_selection"),
              "source_selection_artifact": c.get("source_selection_artifact"),
              "source_contract_required": c.get("source_contract_required"),
              "legacy_source_evidence": c.get("legacy_source_evidence"),
              "tiles": crops, "face_priors": priors, "face_x_limits": limits, "span": span,
              "boyd_off": brk["boyd_off"]}
        if brk["fullcam"]:
            pf["fullcam"] = max(brk["fullcam"], key=lambda s: s[1] - s[0])
            if len(brk["fullcam"]) > 1:
                notes.append(f"{len(brk['fullcam'])} full-camera spans {brk['fullcam']}; house_longform takes one "
                             f"('fullcam'), the longest is in plan_fields - the planner must handle the rest")
        prep.update({"zoom_tiles": zt, "faces": faces, "tiles": crops, "face_priors": priors, "face_x_limits": limits,
                     "source_selection": c.get("source_selection"),
                     "source_selection_artifact": c.get("source_selection_artifact"),
                     "boyd_off": brk["boyd_off"], "fullcam": brk["fullcam"], "defendant_off": brk["defendant_off"],
                     "plan_fields": pf})
        save()

        # ---- track: per-frame faces in both crops (1920x1080 crop frames)
        track_file = house / "track.npz"
        fp_track = {"source": rel(src), "span": span, "crops": crops, "face_priors": priors, "face_x_limits": limits,
                    "breaks": brk}
        if fresh("track", fp_track, track_file):
            t0 = time.time()
            # speaker view: the one camera is the picture everywhere, so faces are searched on every sample
            tbrk = dict(brk, fullcam=[]) if steps["tiles"].get("layout_kind") == "speaker" else brk
            out, stats = run_track(src, off, span, crops, priors, limits, tbrk, args.workers or auto_workers())
            tmp = house / "track.tmp.npz"
            np.savez(tmp, **out)
            steps["track"] = {"ok": all(s["detected"] > 0 for s in stats.values()), "inputs": fp_track,
                              "frames": int((span[1] - span[0]) * FPS), "stats": stats,
                              "seconds": round(time.time() - t0, 1)}
            save()                          # the record first: a record without its file is remade, never the reverse
            tmp.replace(track_file)
            took = f"[{steps['track']['seconds']} s]"
        else:
            took = "(kept)"
        st = steps["track"]
        print("track     " + " | ".join(f"{k} found on {v['detected']}/{v['searched']} searched samples "
                                        f"(longest gap {v['longest_gap_s']} s)" for k, v in st["stats"].items())
              + f" {took}")
        if not st["ok"]:
            refuse("track", "a person was never found in their crop: " + json.dumps(st["stats"]))

        # ---- tile cache: AFTER the edit plan (house.render_cmds runs `house_prep.py DIR --tilecache-only`), so a
        # first long-form caches only what the plan plays (2026-10-08: whole-hearing caches were 13-25 GB and
        # filled D:). Frames still uncached are rendered live by house_longform.
        print("tilecache deferred: runs after the edit plan (house render stage, --tilecache-only)")

        # ---- words: large-v3 with the case's context
        if not c["case_file"]:
            refuse("words", f"no CASE_FILE.md in {rel(c['package']) if c['package'] else c['prefix'] + '_package'} - "
                            "the transcript needs the case context (run `boyd run` for the case file first)")
        prompt = context_prompt(Path(c["case_file"]).read_text(encoding="utf-8"))
        prep["context_prompt"] = prompt
        pf["context_prompt"] = prompt
        save()
        words_file = house / "words_large.json"
        # large-v3 on the GPU when there is one (float16): on this PC's RTX 5080 a 30-minute span took tens of
        # minutes on the CPU in int8 while the GPU sat at 4% (2026-10-12, Henson pilot prep). CPU int8 stays the
        # fallback when no CUDA device is visible.
        try:
            import ctranslate2
            whisper_gpu = ctranslate2.get_cuda_device_count() > 0
        except Exception:  # noqa: BLE001 - no CUDA runtime: CPU
            whisper_gpu = False
        whisper_compute = "float16" if whisper_gpu else "int8"
        from boydclips.source_selection import file_record
        fp_words = {"source": rel(src), "span": span, "context_prompt": prompt, "model": "large-v3",
                    "media_sha256": file_record(src)["sha256"], "offset_s": off,
                    "compute_type": whisper_compute, "beam_size": 5, "condition_on_previous_text": False,
                    "repunctuate": [RUN_ON_WORDS, REPUNCTUATE_PASSES]}
        if fresh("words", fp_words, words_file):
            t0 = time.time()
            from faster_whisper import WhisperModel
            wav = house / "_span.wav"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{span[0] - off:.3f}", "-t",
                            f"{span[1] - span[0]:.3f}", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)], check=True)
            if whisper_gpu:
                model = WhisperModel("large-v3", device="cuda", compute_type="float16")
            else:
                model = WhisperModel("large-v3", device="cpu", compute_type="int8",
                                     cpu_threads=max(4, min(8, (os.cpu_count() or 8) // 3)))
            segs, info = model.transcribe(str(wav), word_timestamps=True, beam_size=5, initial_prompt=prompt,
                                          condition_on_previous_text=False)
            tw = [{"t": round(float(w_.start) + span[0], 3), "e": round(float(w_.end) + span[0], 3),
                   "w": w_.word.strip(), "p": round(float(w_.probability), 3)} for sg in segs for w_ in sg.words]
            tw, redone = repunctuate(model, wav, tw, span[0], prompt)
            if redone:
                print(f"words     re-heard {len(redone)} unpunctuated stretch(es): "
                      + ", ".join(f"{a:.0f}-{b:.0f} ({n0}->{n1} sentence ends)" for a, b, n0, n1 in redone))
            tmp = house / "words_large.tmp.json"
            json.dump(tw, open(tmp, "w"))
            wav.unlink()
            steps["words"] = {"ok": bool(tw), "inputs": fp_words, "count": len(tw),
                              "first": tw[0]["t"] if tw else None, "last": tw[-1]["e"] if tw else None,
                              "low_confidence": int(sum(x["p"] < 0.5 for x in tw)), "language": str(info.language),
                              "seconds": round(time.time() - t0, 1)}
            save()                          # the record first: a record without its file is remade, never the reverse
            tmp.replace(words_file)
            took = f"[{steps['words']['seconds']} s]"
        else:
            took = "(kept)"
        wr = steps["words"]
        print(f"words     {wr['count']} words {wr['first']}-{wr['last']}, {wr['low_confidence']} under p 0.5 "
              f"{took}; prompt {len(prompt)} chars")
        if not wr["ok"]:
            refuse("words", "large-v3 returned no words")

        # ---- speakers: the Short's speakers_words.json covers only the Short's region; past it house_longform
        # labelled every word Boyd (mother 2026-10-08, rebuilt by hand). When the span runs more than SPEAKER_GAP_S
        # past it, the pipeline's own diarize.attribute_words labels the whole span's large-v3 words.
        if not covers(sw_rng, span):
            sp_file = house / "speakers_words.json"
            fp_sp = {"words": steps["words"]["inputs"], "span": span, "faces": faces, "short_range": sw_rng}
            if fresh("speakers", fp_sp, sp_file):
                t0 = time.time()
                ev, record = attribute_span(src, off, json.load(open(words_file, encoding="utf-8")), span, faces)
                tmp = house / "speakers_words.tmp.json"
                tmp.write_text(json.dumps(ev, indent=0), encoding="utf-8")
                steps["speakers"] = {"ok": bool(ev), "inputs": fp_sp, "count": len(ev), "record": record,
                                     "seconds": round(time.time() - t0, 1)}
                save()
                tmp.replace(sp_file)
            rng = [min(x["t"] for x in json.load(open(sp_file, encoding="utf-8"))),
                   max(x["e"] for x in json.load(open(sp_file, encoding="utf-8")))]
            prep.update(speakers_words=rel(sp_file), speakers_words_range=rng,
                        speakers_words_short=rel(c["speakers_words"]))
            prep["plan_fields"]["speakers_words"] = rel(sp_file)
            prep["notes"] = [x for x in prep.get("notes", []) if not x.startswith("speakers_words.json covers")]
            save()
            print(f"speakers  the whole span {rng[0]:.1f}-{rng[1]:.1f} labelled by diarize.attribute_words "
                  f"(the Short's labels covered {sw_rng[0]:.1f}-{sw_rng[1]:.1f})")
        # Bind after ASR and whole-span speaker attribution, never before the
        # files actually consumed by the renderer are final.
        if c.get("source_contract_required"):
            from boydclips.source_selection import bind_house_inputs
            from boydclips.creative_direction import current
            bound = bind_house_inputs(c["manifest_path"], src, off, pf["speakers_words"], words_file,
                                      house / "HOUSE_SOURCE_CONTRACT.json", current())
            prep.update(bound)
            pf.update(bound)
        else:
            prep["legacy_source_evidence"] = c["legacy_source_evidence"]
    except Refusal as exc:
        step = next((s for s in STEPS if f"--force {s}" in str(exc)), "prep")
        refuse(step, str(exc))
    except Exception as exc:  # noqa: BLE001 - recorded, then re-raised with its traceback
        prep["ok"] = False
        prep["refusal"] = f"crashed: {type(exc).__name__}: {exc}"
        save()
        raise

    prep["ok"] = True
    prep["refusal"] = None
    save()
    print(f"PREP.json ok: {rel(prep_path)}")


if __name__ == "__main__":
    main()
