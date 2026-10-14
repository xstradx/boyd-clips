"""Render a chosen local HTML overlay; technical evidence never approves taste or facts."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".cache/boyd-motion"
VERSION = "0.8.156"
LOCAL_LIBRARY_SHA256 = {"c174bfce53a729418d57a8ad8625e7247c793a22fef8e2851e3cfa3de9cd8280"}  # Verified GSAP 3.14.2


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run(command, *, log_path=None, **kwargs):
    hidden = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=hidden, **kwargs)
    try:
        stdout, stderr = process.communicate(timeout=180)
    except subprocess.TimeoutExpired as expired:
        stdout, stderr = expired.output or b"", expired.stderr or b""
        cleanup = "direct process"
        if os.name == "nt":
            taskkill = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/taskkill.exe")
            try:
                result = subprocess.run([taskkill, "/PID", str(process.pid), "/T", "/F"], capture_output=True,
                                        timeout=15, creationflags=hidden)
                cleanup = f"owned tree taskkill rc={result.returncode}"
            except (OSError, subprocess.SubprocessError) as error:
                cleanup = f"owned tree cleanup failed: {error}"
        if process.poll() is None:
            process.kill()
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            for pipe in (process.stdout, process.stderr):
                if pipe:
                    pipe.close()
        if log_path:
            Path(log_path).write_bytes(stdout + b"\n" + stderr + f"\nTimeout PID {process.pid}: {cleanup}\n".encode())
        raise ValueError(f"Command timed out; PID {process.pid}: {cleanup}") from expired
    if log_path:
        Path(log_path).write_bytes(stdout + b"\n" + stderr)
    if process.returncode:
        raise ValueError(f"Command failed ({process.returncode}): {stderr.decode('utf-8', 'replace')[-1200:]}")
    return stdout


class Composition(HTMLParser):
    def __init__(self):
        super().__init__()
        self.roots, self.resources = [], []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "data-composition-id" in values:
            self.roots.append(values)
        for key in ("src", "href"):
            if values.get(key) and not values[key].startswith("#"):
                self.resources.append(values[key])


def source_manifest(html, width, height, duration, fps):
    parser = Composition()
    parser.feed(html.read_text(encoding="utf-8"))
    if not parser.roots:
        raise ValueError("HTML has no declared composition")
    root = parser.roots[0]
    expected = {"data-width": width, "data-height": height, "data-duration": duration, "data-fps": fps}
    if any(float(root.get(k, "nan")) != v for k, v in expected.items()):
        raise ValueError("Declared composition dimensions/duration/fps differ from the requested target")
    base = html.parent
    if any(base.glob(".env*")):
        raise ValueError("Use a dedicated asset directory without environment/credential files")
    files = {html}
    for reference in parser.resources:
        if ":" in reference or reference.startswith(("/", "\\")):
            raise ValueError("Only relative local resources are allowed")
        path = (base / reference.split("?", 1)[0]).resolve()
        if not path.is_relative_to(base) or not path.is_file():
            raise ValueError(f"Missing or external local resource: {reference}")
        files.add(path)
    # A local authored code contract, not a sandbox for untrusted JavaScript.
    files |= {p for p in base.rglob("*") if p.is_file()
              and not any(part.startswith(".") for part in p.relative_to(base).parts)}
    if any(not p.resolve().is_relative_to(base) for p in files):
        raise ValueError("Resource escapes the selected asset directory")
    code = {p for p in files if p.suffix in {".html", ".js", ".css"}}
    for path in code:
        if not path.resolve().is_relative_to(base):
            raise ValueError("Code resource escapes the selected asset directory")
        if sha(path) in LOCAL_LIBRARY_SHA256:
            continue
        content = path.read_text(encoding="utf-8")
        content = content.replace("http://www.w3.org/2000/svg", "").replace("http://www.w3.org/1999/xhtml", "")
        if re.search(r"(?:https?|wss?)://|[\"']\s*//|\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|importScripts)\s*\(", content):
            raise ValueError(f"Remote/network resource code is outside this local render route: {path.name}")
    return {str(p.relative_to(base)): sha(p) for p in sorted(files)}


def environment(runtime):
    env = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_API_KEY", "_TOKEN", "_SECRET"))}
    for key in ("GOOGLE_API_KEY", "HYPERFRAMES_VERTEX_SERVICE_ACCOUNT", "HYPERFRAMES_VERTEX_PROJECT_ID", "NODE_OPTIONS"):
        env.pop(key, None)
    profile = runtime / "profile"
    for part in ("AppData/Roaming", "AppData/Local", "tmp"):
        (profile / part).mkdir(parents=True, exist_ok=True)
    env.update({"USERPROFILE": str(profile), "APPDATA": str(profile / "AppData/Roaming"),
                "LOCALAPPDATA": str(profile / "AppData/Local"), "TEMP": str(profile / "tmp"),
                "TMP": str(profile / "tmp"), "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1",
                "HYPERFRAMES_NO_UPDATE_CHECK": "1", "HYPERFRAMES_NO_AUTO_INSTALL": "1",
                "HYPERFRAMES_SKIP_SKILLS": "1", "CI": "1", "NO_COLOR": "1"})
    env.pop("PRODUCER_HEADLESS_SHELL_PATH", None)
    return env


def preflight(runtime, node, ffmpeg, ffprobe, env):
    manifest = json.loads((runtime / "runtime.json").read_text(encoding="utf-8"))
    cli = runtime / "node_modules/hyperframes/bin/hyperframes.mjs"
    browser = runtime / manifest["browser"]
    package = json.loads((runtime / "node_modules/hyperframes/package.json").read_text(encoding="utf-8"))
    if package["version"] != VERSION or not cli.is_file():
        raise ValueError(f"Pinned HyperFrames {VERSION} is unavailable")
    if not browser.resolve().is_relative_to(runtime) or browser.name != "chrome-headless-shell.exe" or not browser.is_file():
        raise ValueError("Dedicated headless shell is missing; GUI Chrome is not this route")
    if sha(browser) != manifest["browser_sha256"] or sha(cli) != manifest["cli_sha256"]:
        raise ValueError("Runtime files differ from the verified runtime receipt")
    node_version = run([node, "--version"], env=env).decode().strip()
    if int(node_version.lstrip("v").split(".")[0]) < 22:
        raise ValueError("Node 22 or newer is required")
    versions = {"node": node_version, "hyperframes": run([node, str(cli), "--version"], env=env).decode().strip(),
                "browser": run([str(browser), "--version"], env=env).decode().strip(),
                "ffmpeg": run([ffmpeg, "-version"], env=env).decode().splitlines()[0],
                "ffprobe": run([ffprobe, "-version"], env=env).decode().splitlines()[0]}
    if versions["hyperframes"] != VERSION:
        raise ValueError("Unexpected CLI version")
    env.update({"HYPERFRAMES_BROWSER_PATH": str(browser), "HYPERFRAMES_FFMPEG_PATH": ffmpeg,
                "HYPERFRAMES_FFPROBE_PATH": ffprobe})
    return cli, versions


def verify(output, ffmpeg, ffprobe, width, height, duration, fps, env):
    if not output.is_file() or output.stat().st_size == 0:
        raise ValueError("Renderer returned without a nonempty candidate")
    metadata = json.loads(run([ffprobe, "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(output)], env=env))
    video = next((s for s in metadata["streams"] if s["codec_type"] == "video"), {})
    frames = round(duration * fps)
    num, den = map(int, video.get("avg_frame_rate", "0/1").split("/"))
    if (video.get("width"), video.get("height"), int(video.get("nb_read_frames", 0))) != (width, height, frames) or num / den != fps:
        raise ValueError("Candidate dimensions, frame count, or fps differ from the target")
    if abs(float(metadata["format"]["duration"]) - duration) > 0.5 / fps:
        raise ValueError("Candidate duration differs from the target")
    run([ffmpeg, "-v", "error", "-xerror", "-i", str(output), "-map", "0:v:0", "-f", "null", "-"], env=env)
    alpha = run([ffmpeg, "-v", "error", "-xerror", "-ss", str(duration / 2), "-i", str(output), "-frames:v", "1",
                 "-vf", "alphaextract", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"], env=env)
    if len(alpha) != width * height or min(alpha) != 0 or max(alpha) == 0:
        raise ValueError("Midpoint alpha does not contain transparent and visible pixels")
    return {"decoded_frames": frames, "duration_seconds": float(metadata["format"]["duration"]),
            "width": width, "height": height, "fps": fps, "codec": video["codec_name"],
            "pixel_format": video["pix_fmt"], "midpoint_alpha_min": min(alpha), "midpoint_alpha_max": max(alpha)}


def render(html, output, *, width, height, duration, fps=30, runtime=RUNTIME, node=None, ffmpeg=None, ffprobe=None):
    html, output, runtime = Path(html).resolve(), Path(output).resolve(), Path(runtime).resolve()
    receipt_path = output.with_suffix(output.suffix + ".receipt.json")
    if output.suffix.lower() != ".mov" or os.path.lexists(output) or os.path.lexists(receipt_path):
        raise ValueError("Choose a new .mov output path; existing output/receipt is preserved")
    if min(width, height, duration, fps) <= 0 or abs(duration * fps - round(duration * fps)) > 1e-6:
        raise ValueError("Target must have positive dimensions/duration/fps and an integral frame count")
    sources = source_manifest(html, width, height, duration, fps)
    env = environment(runtime)
    node, ffmpeg, ffprobe = node or shutil.which("node"), ffmpeg or shutil.which("ffmpeg"), ffprobe or shutil.which("ffprobe")
    if not all((node, ffmpeg, ffprobe)):
        raise ValueError("Node, FFmpeg, and FFprobe must be available")
    cli, versions = preflight(runtime, node, ffmpeg, ffprobe, env)
    job = runtime / "jobs" / uuid.uuid4().hex
    job.mkdir(parents=True)
    candidate = job / "candidate.mov"
    command = [node, str(cli), "render", str(html.parent), "--composition", html.name, "--format", "mov", "--output", str(candidate),
               "--fps", str(fps), "--workers", "1", "--no-browser-gpu", "--no-best-effort", "--strict-all"]
    run(command, cwd=html.parent, env=env, log_path=job / "render.log")
    measured = verify(candidate, ffmpeg, ffprobe, width, height, duration, fps, env)
    if source_manifest(html, width, height, duration, fps) != sources:
        raise ValueError("Source files changed during rendering; candidate retained, not promoted")
    receipt = {"status": "TECHNICAL_RENDER_VERIFIED_REVIEW_PENDING", "source_html": str(html), "source_sha256": sources,
               "output": str(output), "output_sha256": sha(candidate), "versions": versions, "command": command,
               "runtime": str(runtime), "candidate": str(candidate), "measurements": measured,
               "visual_quality": None, "human_review_required": True, "legal_source_truth": "unverified",
               "scope": "Local authored HTML render and numeric checks; no models, media generation, cloud, or publishing"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination, candidate.open("rb") as source:
        shutil.copyfileobj(source, destination)
    with receipt_path.open("x", encoding="utf-8") as destination:
        json.dump(receipt, destination, indent=2)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    for name, kind in (("width", int), ("height", int), ("duration", float)):
        parser.add_argument(f"--{name}", type=kind, required=True)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()
    try:
        print(json.dumps(render(**vars(args)), indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Motion asset held: {error}\n")


if __name__ == "__main__":
    main()
