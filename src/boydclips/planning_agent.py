"""Portable case writer: model proposes text, Python writes bounded artifacts.

The live native Codex writer reported read-only and produced no file. This
route uses its verified structured-output backend instead. Source reads and
frame extraction happen locally, and only two named text artifacts may change.

Three routes, chosen by the live analysis backend:
  claude_cli (profile opus)  the agentic `claude -p` writer with its own tools (stdin prompt), Codex proposals when
                             the subscription is out of usage;
  sdk (profile api)          the Anthropic SDK backend: same prompt, no tools, so the source text is supplied and the
                             model returns file proposals that Python writes. Billed to the case-scoped spend
                             ledger (llm.case_scope) and stopped by its cap; it never falls back to the Max login.
                             No images are supplied (the SDK backend is text-only), so no frame is claimed.

When model vision is disabled, every route uses text proposals without agentic
tools. The configured router retains its normal usage fallback and case budget.
"""
import json
import os
from pathlib import Path
import subprocess

from .creative_direction import current
from .llm import build_backend, UsageFallbackBackend, usage_exhausted, model_vision_enabled


def run(claude_cmd, cfg, root, output_dir, label, timeout=1800, case_context=None, permitted_files=None):
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    router = build_backend(cfg)
    portable = isinstance(router, UsageFallbackBackend)
    primary = router.primary if portable else router
    sdk = not portable and primary.name == "sdk"
    if not portable and not sdk and primary.name != "claude_cli":
        raise RuntimeError("case writer requires a Claude route (claude_cli with optional Codex fallback, or sdk)")
    # Same current creative brief and file contract for both models. This is
    # case research/copy only; the image generation stage remains separate.
    # The caller's prompt may already open with the shared direction (tools/package_case.py does): it is
    # appended only when absent, never twice (2026-10-08).
    direction = current()
    prompt = str(claude_cmd[2]) + ("" if direction.strip() and direction.strip() in str(claude_cmd[2])
                                   else "\n\nCURRENT SHARED EDITOR DIRECTION:\n" + direction) + f"""
\nWORK SCOPE: Read hearing evidence and existing local assets. Write only the
requested case-file/packaging assets beneath {output_dir}. The repository is
{root}; use absolute script paths when invoking existing helpers. Do not edit
repository code or configuration. Do not generate images or narration, call
paid APIs, publish, upload, schedule, or send messages. Frame extraction from
existing footage is allowed. Preserve source attribution and censor displayed
profanity. Follow the requested output file contract; a summary is insufficient.
"""
    route = {"primary_model": primary.model, "backend": "sdk" if sdk else "claude_cli",
             "model": primary.model, "reason": "primary"}
    if not model_vision_enabled():
        # An agentic Read tool can inspect images outside llm.complete's image
        # guard. Use the existing bounded text writer before launching any tools.
        return _propose(router, prompt, label, root, output_dir, case_context, permitted_files, route,
                        vision=False, timeout=timeout)
    if sdk:
        # The same prompt the CLI gets on stdin goes to the SDK as the system prompt; the source text goes in the
        # user message. Spend lands in the case-scoped ledger inside SdkBackend.complete (ApiCapError propagates:
        # the run stops, it is never rerouted to the Max CLI).
        return _propose(primary, prompt, label, root, output_dir, case_context, permitted_files, route,
                        vision=False, timeout=timeout)
    proc = None
    if not portable or not router._limited():
        # The prompt goes on stdin, never in argv: Windows caps a command line at 32,767 characters and a
        # full case-file prompt is longer ("[WinError 206] The filename or extension is too long",
        # boyd package, 2026-10-08). `claude -p` with no prompt argument reads it from stdin.
        cmd = [*claude_cmd[:2], *claude_cmd[3:], "--model", primary.model]
        proc = subprocess.run(cmd, input=prompt, cwd=str(root), capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout,
                              creationflags=(0x08000000 if os.name == "nt" else 0))
        if portable and usage_exhausted((proc.stderr or "") + "\n" + (proc.stdout or "")):
            router.mark_limited()
        else:
            # An unknown failure or refusal must not be routed around.
            (output_dir / (label + ".route.json")).write_text(json.dumps(route, indent=2), encoding="utf-8")
            return proc
    route.update(backend="codex_cli", model=router.fallback.model,
                 reason="subscription_usage_exhausted")
    return _propose(router.fallback, prompt, label, root, output_dir, case_context, permitted_files, route,
                    vision=True, timeout=timeout)


def _propose(backend, prompt, label, root, output_dir, case_context, permitted_files, route, *, vision, timeout):
    """One structured call that returns file proposals, which Python validates and writes. `vision`: the backend is
    shown the sampled stills (Codex); the SDK backend is text-only, so it is told so and none are claimed."""
    vision = vision and model_vision_enabled()
    context, images = source_context(case_context() if callable(case_context) else case_context, root, output_dir,
                                     frames=vision)
    permitted = set(permitted_files if permitted_files is not None else ["CASE_FILE.md", "concepts.json"])
    if not permitted:
        raise ValueError("portable writer: no permitted outputs")
    schema = {"type": "object", "additionalProperties": False, "properties": {
        "files": {"type": "array", "items": {"type": "object", "additionalProperties": False,
            "properties": {"name": {"type": "string", "enum": sorted(permitted)},
                           "content": {"type": "string"}}, "required": ["name", "content"]}},
        "limitations": {"type": "array", "items": {"type": "string"}}},
        "required": ["files", "limitations"]}
    supplied = ("All available\nsource text and inspected frames are supplied below." if vision else
                "All available\nsource text is supplied below; no image, frame, audio or video is shown to you.")
    system = prompt + f"""\nPORTABLE OUTPUT CONTRACT: You have no local tools. {supplied} Return the requested file
contents as JSON proposals, not a claim that you wrote them. Only CASE_FILE.md
and concepts.json may be proposed; follow the original requested schemas. Cite
only supplied source text/frame paths. Do not invent frame inspections, burst
sheets, official record searches, audio observations, identity or age. Report
unsupplied evidence as a limitation and hold unsupported visual concepts. The
local caller will write the checked artifacts. No generated media or commands.
"""
    user = json.dumps(context, ensure_ascii=False)
    if vision:
        backend.timeout_s = timeout
        data = backend.complete(system, user, schema, label + "_portable", images=images)
    else:
        data = backend.complete(system, user, schema, label + ("_sdk" if backend.name == "sdk" else "_text"))
    apply_proposals(output_dir, data["files"], permitted)
    route.update(backend=backend.name, model=backend.model)
    actual_route = getattr(backend, "last_route", None)
    if isinstance(actual_route, dict):
        route.update(actual_route)
    route["token_usage"] = backend.last_usage
    route["limitations"] = data["limitations"]
    route["write_method"] = "structured_proposals_applied_locally"
    proc = subprocess.CompletedProcess([], 0, stdout="Wrote: " + ", ".join(x["name"] for x in data["files"]), stderr="")
    route["returncode"] = proc.returncode
    (output_dir / (label + ".route.json")).write_text(json.dumps(route, indent=2), encoding="utf-8")
    return proc


def source_context(info, root, output, frames=True):
    """Whole available source section, nearby call, and honest frame samples (none when `frames` is False)."""
    context, images = {"case": info or {}, "existing_files": {}, "frames": []}, []
    for name in ("CASE_FILE.md", "concepts.json"):
        p = output / name
        if p.is_file():
            context["existing_files"][name] = p.read_text(encoding="utf-8")
    if not info:
        return context, images
    from .narrated_open import duration, run as local_run
    source = root / info["section"]
    offset = float(info["offset"])
    length = duration(source)
    transcript_path = root / info["transcript"]
    transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
    hearing = info.get("hearing_context") or {}
    text_start = min(offset - 120, float(hearing.get("start_s") or offset))
    text_end = max(offset + length + 60, float(hearing.get("end_s") or offset + length))
    words = [w for w in transcript.get("words", []) if text_start <= float(w["t"]) <= text_end]
    if not words:
        raise RuntimeError("portable case writer: no transcript for the available hearing source")
    context["source_bounds_s"] = [offset, offset + length]
    context["transcript_bounds_s"] = [text_start, text_end]
    context["hearing_context"] = hearing
    context["transcript_path"] = str(transcript_path)
    context["transcript_words"] = [{k: w[k] for k in ("t", "w", "e", "aligned") if k in w} for w in words]
    if not frames:
        context["inspection_scope"] = "transcript text only; no frames, audio playback or video were supplied"
        return context, images
    context["inspection_scope"] = "12 sampled stills; no audio playback or continuous visual inspection"
    frames_dir = output / "frames_seen"
    frames_dir.mkdir(exist_ok=True)
    for i in range(12):
        second = min(max(.1, length * (i + .5) / 12), max(.1, length - .1))
        frame = frames_dir / f"portable_{offset + second:.2f}.jpg"
        if not frame.is_file():
            local_run(["ffmpeg", "-v", "error", "-y", "-ss", str(second), "-i", str(source),
                       "-frames:v", "1", "-q:v", "3", str(frame)], capture_output=True)
        if not frame.is_file():
            raise RuntimeError("portable case writer: missing required source frame")
        images.append(frame)
        context["frames"].append({"image_index": i + 1, "source_s": offset + second, "path": str(frame)})
    return context, images


def apply_proposals(output, files, permitted=None):
    """Validate the entire proposal before writing; preserve previous contents."""
    import hashlib
    import shutil
    allowed = {"CASE_FILE.md", "concepts.json"} & set(permitted if permitted is not None else ["CASE_FILE.md", "concepts.json"])
    names = [x["name"] for x in files]
    if not files or len(set(names)) != len(names) or any(name not in allowed for name in names):
        raise ValueError("portable writer: invalid or duplicate output file")
    for entry in files:
        if not str(entry["content"]).strip():
            raise ValueError("portable writer: empty file proposal")
        if entry["name"] == "concepts.json":
            if not isinstance(json.loads(entry["content"]), dict):
                raise ValueError("portable writer: concepts must be a JSON object")
    for entry in files:
        p = Path(output) / entry["name"]
        if p.exists():
            sha = hashlib.sha256(p.read_bytes()).hexdigest()[:12]
            shutil.copy2(p, p.with_name(p.name + "." + sha + ".bak"))
        tmp = p.with_name(p.name + ".pending")
        tmp.write_text(entry["content"], encoding="utf-8")
        os.replace(tmp, p)
