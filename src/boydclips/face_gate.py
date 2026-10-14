"""Faces on every generated thumbnail and Short cover: the real person, crisp, not uncanny.

Nathan 2026-10-01: "look at judge boyds face it looks all uncanny" - "make sure that never happens to any
thumbnail pls" (Robinson A; robbery C v1 with Boyd's dark eyes turned blue-grey), then on the softened remake
"still looks like slop look how blurry it is you're figure out what's causing u to produce slop and fix".

What was measured (2026-10-01, D:\\Boyd Clips\\review_tmp, STATE.md):
- Blur was caused by this module's first FACE_BRIEF ("keep the frame's soft, slightly low-resolution look") plus
  native-size stills: every face made with it measured 2-6x less sharp (Laplacian variance at a 160 px face) than
  the approved set (jail-deputy B 161 -> 27). The crisp sentence below with 2x stills measured 535-725 on robbery C.
- A vision critic cannot judge "uncanny" the way Nathan does: asked broadly it failed his approved thumbnails too;
  given a calibration sheet it passed his rejects. Asked only for CONCRETE defects (a different-looking person,
  changed or glassy eyes) it caught robbery C v1 and passed 5 of 6 approved images. So the check below is narrow,
  blur is measured, and subtle polish is left to the human review (R65) - a pass is evidence, not the verdict.
"""
from __future__ import annotations

from pathlib import Path

SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"faces": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "properties": {
        "who": {"type": "string"}, "same_person": {"type": "boolean"}, "natural": {"type": "boolean"},
        "note": {"type": "string"}}, "required": ["who", "same_person", "natural", "note"]}}},
    "required": ["faces"]}
PROMPT = """You check YouTube thumbnails made from real court-hearing frames. The first images are the REAL frames
(low-resolution Zoom stills); the LAST image is the generated thumbnail. The channel owner ACCEPTS crisp, polished,
retouched-looking faces - that is normal for thumbnails and is NOT a defect. He REJECTS only these concrete defects:
1. a different-looking person: face shape, features, apparent age or build visibly changed (a lookalike, de-aged);
2. changed eyes: a different eye colour (e.g. dark brown eyes turned blue-grey), glassy, doll-like or oversized eyes;
3. a blurry face: soft-focus, smeared or low-resolution-looking at thumbnail size.
For every real person in the thumbnail answer same_person (no defect 1) and natural (no defect 2 or 3), with a
short note naming the defect if there is one."""
VERSION = "face-gate-2026-10-01-v3"

# The brief's face sentence (package_case.HEAD and the Short cover brief). v1 asked to keep the frame's softness and
# produced blurry faces; this one won the robbery C re-test (sharp, her real eyes and age).
FACE_BRIEF = ("Faces: keep each person exactly as in the frames - the same face shape, features, eye colour and eye "
              "shape, skin tone and age. Low-resolution faces: sharpen faithfully into a crisp, in-focus photo with "
              "real skin texture and lines - never blurry or soft, never re-drawn younger, smoother or airbrushed, "
              "never recoloured, glassy or enlarged eyes, never glossy lips.")

# Laplacian variance of a main face resized to 160 px wide. Approved faces measured 56-1082 (most >= 140); the
# softened set 15-67. Below this a face is blurry whatever the critic says.
MIN_FACE_SHARPNESS = 40


# Faces the blur floor skips (the critic still judges them). Measured 2026-10-01 on held slots that were crisp:
# - the C style turns the background black-and-white and blurs it on purpose; with the hero's face hidden behind
#   his hands (eWsve C) a grey background face became the "largest" one and measured 2. Those faces have mean
#   saturation 3-14; every face in the approved and soft-reject sets measured 58-114.
# - a crisp profile (eWsve B, the defendant looking down) measured 7: smooth side-on skin has little Laplacian
#   detail. YuNet's eye landmarks sit 0.03-0.22 of the box width apart on turned faces, 0.31-0.50 on faces that
#   look at the camera, which is where the soft rejects were.
MIN_FACE_SATURATION = 25
MIN_EYE_SPAN = 0.25


def face_sharpness(image: Path) -> list[int]:
    """Sharpness of the main faces: at least 15% of the image height AND at least 60% of the largest face - the C
    style blurs background people on purpose (jail-deputy C's counsel measured 2-3 and held the slot) - in colour
    and facing the camera (see MIN_FACE_SATURATION / MIN_EYE_SPAN)."""
    import cv2
    root = Path(__file__).resolve().parents[2]
    im = cv2.imread(str(image))
    if im is None:
        return []
    h, w = im.shape[:2]
    det = cv2.FaceDetectorYN.create(str(root / "models" / "yunet2023.onnx"), "", (w, h), 0.6, 0.3, 5000)
    _, found = det.detect(im)
    out = []
    rows = [] if found is None else list(found)
    top = max((r[3] for r in rows), default=0)
    for r in rows:
        x, y, fw, fh = (int(v) for v in r[:4])
        if fh < 0.15 * h or fh < 0.6 * top:
            continue
        if ((r[4] - r[6]) ** 2 + (r[5] - r[7]) ** 2) ** 0.5 < MIN_EYE_SPAN * fw:
            continue
        face = im[max(0, y):y + fh, max(0, x):x + fw]
        if face.size == 0:
            continue
        if cv2.cvtColor(face, cv2.COLOR_BGR2HSV)[..., 1].mean() < MIN_FACE_SATURATION:
            continue
        crop = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
        crop = cv2.resize(crop, (160, max(1, int(160 * crop.shape[0] / max(1, crop.shape[1])))))
        out.append(int(cv2.Laplacian(crop, cv2.CV_64F).var()))
    return out


def local_review(generated: Path, sources: list[Path]) -> dict:
    """Local measurements with explicit manual likeness review, never a model call."""
    try:
        from PIL import Image
        with Image.open(generated) as image:
            image.load()
        sharp = face_sharpness(Path(generated))
        measured = bool(sharp)
        measurement = {"status": "measured" if measured else "not_measured",
                       "reason": "" if measured else "no eligible frontal colour face measured",
                       "ok": all(s >= MIN_FACE_SHARPNESS for s in sharp) if measured else None}
    except Exception as exc:  # a missing detector is unavailable evidence, never a face pass
        sharp = []
        measurement = {"status": "unavailable", "ok": None,
                       "reason": f"{type(exc).__name__}: {exc}"}
    return {"ok": None, "status": "manual_review_required", "faces": [], "sharpness": sharp,
            "sharpness_measurement": measurement, "version": VERSION,
            "source_validation": {"status": "unverified",
                                  "missing_files": [str(p) for p in sources if not Path(p).is_file()]},
            "same_person": None, "natural": None,
            "why": "Claude/Codex vision disabled; likeness, eyes and naturalness need manual review. "
                   "Local sharpness measures blur only."}


def check(generated: Path, sources: list[Path], backend=None) -> dict:
    """{"ok": bool, "faces": [...], "sharpness": [...], "why": str}: ok only when no main face is blurry (measured)
    and the critic finds none of the concrete defects."""
    from .llm import model_vision_enabled
    if not model_vision_enabled():
        return local_review(generated, sources)
    sharp = face_sharpness(Path(generated))
    blurry = [s for s in sharp if s < MIN_FACE_SHARPNESS]
    if backend is None:
        from .config import load_config
        from .llm import ClaudeCliBackend
        backend = ClaudeCliBackend(model=str(load_config().get("analysis.model")), timeout_s=600)
    res = backend.complete(PROMPT, "Real frames first, generated thumbnail last.", SCHEMA, "face_gate",
                           images=[Path(s) for s in sources] + [Path(generated)])
    faces = list(res.get("faces") or [])
    bad = [f for f in faces if not (f.get("same_person") and f.get("natural"))]
    why = [f"{f.get('who')}: {f.get('note')}" for f in bad]
    if blurry:
        why.insert(0, f"blurry face (sharpness {blurry} < {MIN_FACE_SHARPNESS})")
    if not faces:
        why.append("no face judged")
    return {"ok": not why, "faces": faces, "sharpness": sharp, "version": VERSION, "why": "; ".join(why)}
