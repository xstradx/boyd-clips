"""The image-model session and the measurements cover_gen's QC reads.

Moved here 2026-09-29 from tools/thumb_direct.py when the direct_gen A/B/C route
was archived (archive/2026-09-29-old-packaging/). These pieces are what the kept
routes still use: `run_codex` is how cover_gen's runner (and so
tools/package_case.py) talks to the image model; the rest are the measurements
behind cover_gen.quality_checks on the Short cover. Behaviour is unchanged.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- the session


class UsageLimit(RuntimeError):
    """The subscription's rolling limit refused the session. Not a bug: wait
    for the time in the message (or buy credits - his call), then rerun."""


def generation_route_blocker(runner) -> str | None:
    """Refuse an image-reading outer model before generation can spend.

    A safe runner must explicitly declare that it does not send images to an
    interpreting model. The local FakeRunner is such a test control; it is not
    a production substitute. A native image-tool handoff remains separate.
    """
    from .llm import model_vision_enabled, thumbnail_generation_enabled
    if not (model_vision_enabled() or thumbnail_generation_enabled()) and getattr(runner, "uses_model_vision", True):
        return ("Generation route pending: this runner reads reference images through an outer Codex/Claude "
                "model, which Nathan disabled. Preserve the prepared prompt and references for a separately "
                "authorized native image-tool handoff; no safe CLI integration is configured. "
                "Likeness and taste still require manual review of the exact output.")
    return None


def _stage_image(src: Path, dst: Path, max_side: int = 1600) -> None:
    """Copy an attachment into the session dir as PNG, downscaled so the
    reference payload stays small."""
    from PIL import Image
    im = Image.open(src)
    if max(im.size) > max_side:
        r = max_side / max(im.size)
        im = im.resize((max(1, int(im.size[0] * r)), max(1, int(im.size[1] * r))), Image.LANCZOS)
    im.save(dst, "PNG", optimize=True)


def run_codex(prompt: str, attachments: list[tuple[str, Path]], workdir: Path, cfg: dict[str, Any],
              schema: Path, extra_args: list[str] | None = None) -> dict[str, Any]:
    """One codex exec session: images attached, workspace-write sandbox in
    `workdir`, structured final message matching `schema`. Returns the parsed JSON.

    `cfg["stage_max_side"]` (default 1600) caps the staged attachment size -
    cover_gen raises it so a 1920x1080 hearing frame reaches the model at its
    native pixels."""
    from .llm import ModelVisionDisabledError, model_vision_enabled, thumbnail_generation_enabled
    if not (model_vision_enabled() or thumbnail_generation_enabled()):
        # This agentic session attaches references and can inspect tool output.
        # Block before reading/staging files or starting a paid session.
        raise ModelVisionDisabledError(
            "image generation: outer Codex image interpretation is disabled; use the prepared native "
            "image-tool handoff only when generation for this video is authorized")
    workdir.mkdir(parents=True, exist_ok=True)
    staged: list[Path] = []
    max_side = int(cfg.get("stage_max_side") or 1600)
    for label, p in attachments:
        dst = workdir / f"{label}.png"
        if not dst.exists() or dst.stat().st_mtime < p.stat().st_mtime:
            _stage_image(p, dst, max_side=max_side)
        staged.append(dst)
    codex = shutil.which("codex") or shutil.which("codex.cmd")
    if not codex:
        raise RuntimeError("codex CLI not on PATH")
    last = workdir / "last_message.json"
    if last.exists():
        last.unlink()
    cmd = [codex, "exec"]
    for s in staged:
        cmd += ["-i", str(s)]
    if cfg.get("model"):
        cmd += ["-m", str(cfg["model"])]
    cmd += ["-c", f'model_reasoning_effort="{cfg.get("effort", "medium")}"',
            "--sandbox", "workspace-write", "--skip-git-repo-check",
            "-C", str(workdir), "-o", str(last), "--output-schema", str(schema)]
    if extra_args:
        cmd += extra_args
    cmd += ["-"]
    log = workdir / f"codex_{int(time.time())}.log"
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8", errors="replace",
                              stdout=fh, stderr=subprocess.STDOUT, timeout=float(cfg.get("timeout_s", 1800)))
    if not last.exists():
        tail = log.read_text(encoding="utf-8", errors="replace")
        errs = [line.strip() for line in tail.splitlines() if line.startswith("ERROR")]
        if any("usage limit" in e.lower() for e in errs):
            m = re.search(r"try again at ([^.]+)", " ".join(errs))
            raise UsageLimit(f"ChatGPT/Codex usage limit reached; try again at "
                             f"{m.group(1) if m else 'the time in the log'} (see {log})")
        raise RuntimeError(f"codex exec produced no final message (exit {proc.returncode}); "
                           f"{'; '.join(errs[-2:]) or 'no ERROR line'}; see {log}")
    raw = last.read_text(encoding="utf-8", errors="replace").strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise RuntimeError(f"final message is not JSON; see {log}")
        data = json.loads(m.group(0))
    data["_log"] = str(log)
    data["_exit"] = proc.returncode
    return data


# ---------------------------------------------------------------- measurements


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9$.%, ]+", " ", s.lower().replace("’", "'")).strip()


def _norm_tokens(s: str) -> list[str]:
    strip = ".,!?\"'“”:;"
    return [t.strip(strip) for t in _norm(s).split() if t.strip(strip)]


def text_mask(bgr):
    b, g, r = bgr[:, :, 0].astype(int), bgr[:, :, 1].astype(int), bgr[:, :, 2].astype(int)
    white = (r > 225) & (g > 225) & (b > 225)
    yellow = (r > 195) & (g > 165) & (b < 110)
    return (white | yellow)


def ink_mask(bgr):
    """Type ink only: bright pixels whose immediate surround is dark (the
    outline every thumbnail letter carries). Ceiling lights, white walls and
    the judge's collar are bright too, but their ring is not dark."""
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    bright = text_mask(bgr).astype(np.uint8)
    dark = (cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) < 70).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(bright, 8)
    keep = np.zeros(n, dtype=bool)
    k = np.ones((5, 5), np.uint8)
    for i in range(1, n):
        a, ch = stats[i, cv2.CC_STAT_AREA], stats[i, cv2.CC_STAT_HEIGHT]
        if a < 12 or ch > 0.40 * h or stats[i, cv2.CC_STAT_WIDTH] > 0.60 * w:
            continue
        x, y, cw = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP], stats[i, cv2.CC_STAT_WIDTH]
        y0, y1, x0, x1 = max(0, y - 6), min(h, y + ch + 6), max(0, x - 6), min(w, x + cw + 6)
        comp = (lab[y0:y1, x0:x1] == i).astype(np.uint8)
        ring = cv2.dilate(comp, k) - comp
        if ring.sum() == 0:
            continue
        if (dark[y0:y1, x0:x1] & ring).sum() / ring.sum() >= 0.45:
            keep[i] = True
    return keep[lab].astype(np.uint8)


def text_geometry(bgr, cfg: dict[str, Any]) -> dict[str, Any]:
    """Where the type sits: bounding box of the letter clusters, whether it
    touches the margin, the tallest line as a frame fraction."""
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    m = ink_mask(bgr)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 21), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        return {"found": False}
    comps = [(stats[i, cv2.CC_STAT_AREA], i) for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] > 0.0005 * w * h]
    if not comps:
        return {"found": False}
    comps.sort(reverse=True)
    keep = [i for _a, i in comps[:8]]
    ys, xs = np.where(np.isin(lab, keep))
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    margin = float(cfg["text_margin_frac"])
    touches = x0 < margin * w or y0 < margin * h or x1 > (1 - margin) * w or y1 > (1 - margin) * h
    tallest = max(stats[i, cv2.CC_STAT_HEIGHT] for i in keep)
    return {"found": True, "bbox": [int(x0), int(y0), int(x1), int(y1)], "touches_margin": bool(touches),
            "boxes": [[int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                       int(stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH]),
                       int(stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT])] for i in keep],
            "height_frac": round(float(tallest) / h, 3), "cover": round(float(m.mean()), 4)}


def text_face_overlap(geometry: dict[str, Any], faces: list[dict[str, Any]]) -> float:
    """Measure actual type clusters, excluding empty space between separate blocks."""
    import numpy as np
    boxes = geometry.get("boxes") or [geometry["bbox"]]
    overlap = 0.0
    for face in faces:
        fx, fy, fw, fh = map(int, face["box"])
        covered = np.zeros((max(1, fh), max(1, fw)), dtype=bool)
        for x0, y0, x1, y1 in boxes:
            left, right = max(0, x0 - fx), min(fw, x1 - fx)
            top, bottom = max(0, y0 - fy), min(fh, y1 - fy)
            if left < right and top < bottom:
                covered[top:bottom, left:right] = True
        overlap = max(overlap, float(covered.mean()))
    return overlap


def ocr_words(bgr, width: int = 336) -> list[tuple[str, float]]:
    try:
        import cv2
        from rapidocr_onnxruntime import RapidOCR
    except Exception:  # noqa: BLE001
        return []
    h, w = bgr.shape[:2]
    small = cv2.resize(bgr, (width, int(round(h * width / w))), interpolation=cv2.INTER_AREA)
    res, _ = RapidOCR()(small)
    out = []
    for r in (res or []):
        try:
            out.append((str(r[1]), float(r[2])))
        except Exception:  # noqa: BLE001
            continue
    return out


def _identity():
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import identity  # noqa: E402
    return identity


def faces_and_identity(bgr, refs: dict[str, Path], cfg: dict[str, Any],
                       others: dict[str, Path] | None = None) -> dict[str, Any]:
    """YuNet faces on the final frame; SFace cosine against the source crops.
    Reports which reference each large face matches best.

    `others` maps a reference name to a second image of that person (e.g. the
    style reference's Boyd): each face also gets `cosine_other[name]`, its
    cosine to the face in that image most like the source crop."""
    import cv2
    try:
        I = _identity()
    except Exception as exc:  # noqa: BLE001
        return {"error": f"identity unavailable: {exc}", "faces": []}
    h, w = bgr.shape[:2]
    rows = sorted(I.faces_in(bgr, 0.5), key=lambda r: -(r[2] * r[3]))
    big = [r for r in rows if r[3] >= 0.15 * h][:3]
    ref_vec: dict[str, Any] = {}
    for who, p in refs.items():
        im = cv2.imread(str(p), cv2.IMREAD_UNCHANGED)
        if im is None:
            continue
        if im.ndim == 3 and im.shape[2] == 4:
            im = cv2.cvtColor(im, cv2.COLOR_BGRA2BGR)
        rr = sorted(I.faces_in(im, 0.5), key=lambda r: -(r[2] * r[3]))
        if rr:
            ref_vec[who] = I.embed(im, rr[0])
    other_vec: dict[str, Any] = {}
    for who, p in (others or {}).items():
        im = cv2.imread(str(p), cv2.IMREAD_COLOR)
        if im is None or who not in ref_vec:
            continue
        vecs = [I.embed(im, r) for r in I.faces_in(im, 0.5)]
        if vecs:
            other_vec[who] = max(vecs, key=lambda v: float(I.cosine(v, ref_vec[who])))
    faces = []
    for r in big:
        x, y, fw, fh = (int(v) for v in r[:4])
        cut = x < 2 or y < 2 or x + fw > w - 2 or y + fh > h - 2
        best, best_s, other = None, -1.0, {}
        if ref_vec:
            v = I.embed(bgr, r)
            for who, rv in ref_vec.items():
                s = float(I.cosine(v, rv))
                if s > best_s:
                    best, best_s = who, s
            other = {who: round(float(I.cosine(v, ov)), 3) for who, ov in other_vec.items()}
        faces.append({"box": [x, y, fw, fh], "height_frac": round(fh / h, 3), "cut_by_frame": bool(cut),
                      "match": best, "cosine": round(best_s, 3), "cosine_other": other})
    return {"faces": faces, "refs": sorted(ref_vec)}


_DIGIT_LOOKALIKE = {"o": "0", "i": "1", "l": "1", "|": "1", "s": "5", "b": "8", "z": "2"}


def recovered_copy_words(expected: list[str], ocr: list[str], currency_numbers: tuple[str, ...] = ()) -> set[int]:
    """OCR may merge adjacent words. Require the whole chunk to match a sequence.

    Heavy display type reads digits as look-alike letters (crowbar B: "90" came
    back "9O"). Where the EXPECTED character is a digit, its look-alike letter
    counts; lengths and every other character must still match ("9" or "80"
    never pass for "90")."""
    # A pipe touching a letter or digit may be a "1"; a free-standing one is noise.
    def compact(s: str) -> str:
        return re.sub(r"[^a-z0-9|]|(?<![a-z0-9])\|(?![a-z0-9])", "", s.lower())

    want = [compact(word) for word in expected]
    recovered: set[int] = set()

    def same(word: str, key: str) -> bool:
        return len(word) == len(key) and all(
            w == k or (w.isdigit() and _DIGIT_LOOKALIKE.get(k) == w) for w, k in zip(word, key))

    for chunk in ocr:
        # Dollar glyphs are often read as S. Only normalize an explicitly
        # planned dollar amount, with every digit intact (S200 cannot match $20).
        chunk = re.sub(r"(?<![A-Za-z0-9])[Ss]([0-9]+)(?![A-Za-z0-9])",
                       lambda m: '$' + m[1] if m[1] in currency_numbers else m[0], chunk)
        # Real OCR also returns complete spaced lines in one box.
        for part in chunk.split():
            key = compact(part)
            recovered.update(i for i, word in enumerate(want) if key and same(word, key))
        token = compact(chunk)
        if not token:
            continue
        for start in range(len(want)):
            joined = ""
            for end in range(start, len(want)):
                joined += want[end]
                if same(joined, token):
                    recovered.update(range(start, end + 1))
                    break
                if len(joined) >= len(token):
                    break
    return recovered
