"""Every generated thumbnail and Short cover keeps real, natural faces.

Nathan 2026-10-01: "look at judge boyds face it looks all uncanny" - "make sure that never happens to any
thumbnail pls" (Robinson A "ROBBER TRIES BIG WORDS ON THE JUDGE", robbery C "DRUG DEALERS ASKED A JUDGE FOR THEIR
COCAINE BACK"). The image model re-draws a low-resolution Zoom face from scratch, sometimes airbrushed, de-aged and
glassy-eyed, however the brief is worded. A vision check compares each generated face with the real frame it came
from; the caller regenerates a failed image and holds it after the last try.

Measured before use (2026-10-01, research note in STATE.md): it flagged both images Nathan named, passed Garcia A,
and also flagged Porras A's Boyd (stricter than him - a false alarm costs one regeneration, a miss reaches him).
SSIM and SFace identity could not tell these apart (approved faces scored the same or lower).
"""
from __future__ import annotations

from pathlib import Path

SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"faces": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "properties": {
        "who": {"type": "string"}, "same_person": {"type": "boolean"}, "natural": {"type": "boolean"},
        "note": {"type": "string"}}, "required": ["who", "same_person", "natural", "note"]}}},
    "required": ["faces"]}
PROMPT = """You check YouTube thumbnails made from real court-hearing frames. The first images are the REAL frames
(low-resolution Zoom stills). The LAST image is the generated thumbnail. For every real person in the thumbnail,
compare their face with their real frame and answer:
- same_person: is it recognisably the same individual (face shape, features, age), not a lookalike?
- natural: does the face look like a real photograph of that person - real skin texture and lines, her or his
  real age and features - and NOT airbrushed, plastic, waxy, over-smoothed, beautified, de-aged, with enlarged
  or glassy eyes, glossy lips, or an uncanny "AI face" look? Softness from the low-resolution source is fine and
  natural. Be strict: the channel owner rejects faces that look "uncanny".
One short note each."""
VERSION = "face-gate-2026-10-01-v1"

# The brief's face sentence (package_case.HEAD; cover_gen's cover brief carries the same intent). The old line,
# "Low-resolution faces: sharpen faithfully, never change a face.", invited the re-draw; this one won a controlled
# 4-way test on Porras A (2026-10-01) with high-bitrate stills.
FACE_BRIEF = ("Faces: copy them EXACTLY as they are in the frames - the same face shape, eye size, nose, lips, skin "
              "tone and real skin texture (lines, pores, under-eye). Keep the frame's soft, slightly low-resolution "
              "look instead of adding detail. Never smooth, airbrush, brighten or even out skin, never enlarge eyes, "
              "gloss lips or make anyone look younger or more polished.")


def check(generated: Path, sources: list[Path], backend=None) -> dict:
    """{"ok": bool, "faces": [...], "why": str}. ok only when every face is the same person AND natural."""
    if backend is None:
        from .config import load_config
        from .llm import ClaudeCliBackend
        backend = ClaudeCliBackend(model=str(load_config().get("analysis.model")), timeout_s=600)
    res = backend.complete(PROMPT, "Real frames first, generated thumbnail last.", SCHEMA, "face_gate",
                           images=[Path(s) for s in sources] + [Path(generated)])
    faces = list(res.get("faces") or [])
    bad = [f for f in faces if not (f.get("same_person") and f.get("natural"))]
    return {"ok": bool(faces) and not bad, "faces": faces, "version": VERSION,
            "why": "; ".join(f"{f.get('who')}: {f.get('note')}" for f in bad) if bad else
                   ("" if faces else "no face judged")}
