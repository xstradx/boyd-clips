"""Shared helpers for the Dec 8 rebuild lane (long-form + new Short).

Nothing here uploads, schedules, posts or messages. Output goes to a tray folder only.
The old pipeline (shorts/run.py) is untouched; we only *import* its measuring helpers
(media.py: ASR + YuNet faces, layout.py: Zoom tiles + Judge identity) from the main checkout.
"""
from __future__ import annotations
import difflib, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent                      # <worktree>/rebuild
MAIN = Path(os.environ.get("BOYD_MAIN", r"C:\Users\natha\Projects\boyd-clips"))
sys.path.insert(0, str(MAIN / "shorts"))
import media  # noqa: E402  (ASR, YuNet faces, true peak, posted index)
import layout as L  # noqa: E402  (tiles_of, faces_in, judge_score, censor)

FONTS = HERE / "fonts"
PROMPTS = HERE / "prompts"
SRC_ROOT = Path(os.environ.get("BOYD_SRC", r"D:\Boyd Clips\rebuild-src"))
TRAY_ROOT = Path(os.environ.get("BOYD_TRAY", r"D:\Boyd Clips\rebuild-tray"))
PHONE_ROOT = Path(os.environ.get("BOYD_PHONE", r"C:\Users\natha\OneDrive\Desktop\Boyd - New Videos To Check"))
LOG = TRAY_ROOT / "rebuild.log"
CHANNEL = "https://www.youtube.com/@judgestephanieboyd4233"   # UCiBt-ijBAoKLiWNwOYogbAQ (NOT ...3474)
CHANNEL_ID = "UCiBt-ijBAoKLiWNwOYogbAQ"
FPS = 30


def log(msg: str):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def run(cmd, check=True, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(map(str, cmd))[:300]}\n{p.stderr[-1500:]}")
    return p


def jload(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def jsave(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def sha16(p) -> str:
    return media.sha256(Path(p))[:16]


def ffesc(p) -> str:
    """Path for an ffmpeg filter argument (ass=..., fontsdir=...) on Windows."""
    s = str(Path(p).resolve()).replace("\\", "/")
    return s.replace(":", "\\:").replace("'", "\\'")


def hms(t: float) -> str:
    t = max(0, int(round(t)))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


# ------------------------------------------------------------------ source
def get_scene(vid: str, a: float, b: float, pad: float = 8.0) -> tuple[Path, float]:
    """Download source seconds [a-pad, b+pad] (best 720p/1080p H.264 + audio) once. Returns (file, source second of file t=0)."""
    s0, s1 = max(0, int(a - pad)), int(b + pad + 0.999)
    d = SRC_ROOT / vid
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"scene_{s0}_{s1}.mp4"
    if out.exists() and out.stat().st_size > 1_000_000:
        return out, float(s0)
    exe = shutil.which("yt-dlp") or "yt-dlp"
    # ORIGINAL English audio only: these streams also carry YouTube auto-dubbed tracks (Arabic, German, ...).
    fmts = ("bv*[height<=1080][vcodec^=avc1][protocol^=m3u8]+ba[format_note*=original][protocol^=m3u8]"
            "/bv*[height<=1080][vcodec^=avc1]+ba[format_note*=original]/bv*[height<=1080]+ba[language^=en]")
    log(f"source: downloading {vid} {hms(s0)}-{hms(s1)}")
    run([exe, "--no-warnings", "-q", "-f", fmts, "--download-sections", f"*{s0}-{s1}", "--merge-output-format", "mp4",
         "-o", str(d / f"scene_{s0}_{s1}.%(ext)s"), f"https://www.youtube.com/watch?v={vid}"], timeout=3600)
    if not out.exists():
        raise RuntimeError(f"source download produced no file for {vid} {s0}-{s1}")
    return out, float(s0)


def probe(p) -> dict:
    return media.probe(Path(p))


# ------------------------------------------------------------------ words
def asr(video: Path, cache: Path) -> dict:
    """faster-whisper large-v3 word timestamps of this file's own audio (cached by hash)."""
    return media.asr(Path(video), Path(cache))


def norm(s: str) -> list[str]:
    return media.norm_words(s)


def quote_found(quote: str, words: list[dict], near: float | None = None, window: float = 40.0, min_ratio: float = 0.8):
    """Is `quote` said (word-for-word, ASR-tolerant) in `words`, near second `near`? Returns (ok, ratio, t)."""
    q = norm(quote)
    if not q:
        return False, 0.0, None
    ws = [w for w in words if near is None or abs(w["start"] - near) <= window]
    toks = [norm(w["word"]) for w in ws]
    flat, idx = [], []
    for i, t in enumerate(toks):
        for x in t:
            flat.append(x)
            idx.append(i)
    best, bt = 0.0, None
    n = len(q)
    for i in range(0, max(1, len(flat) - n + 1)):
        for m in (n, n - 1, n + 1, n + 2):   # exact length first; small ASR insertions/drops allowed
            if m < 1:
                continue
            r = difflib.SequenceMatcher(None, q, flat[i:i + m]).ratio()
            if r > best:
                best, bt = r, ws[idx[i]]["start"] if idx else None
    return best >= min_ratio, round(best, 2), bt


# ------------------------------------------------------------------ models (Claude on the Max subscription, Codex on ChatGPT)
class ModelUnavailable(RuntimeError):
    """Claude is signed out or out of usage: the plan step stops the night; the advisory reviewer just skips."""


def _claude_env():
    exe = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    p = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=60, env=env)
    try:
        st = json.loads(p.stdout[p.stdout.find("{"):])
    except Exception:
        st = {}
    if st.get("authMethod") != "claude.ai" or not st.get("loggedIn"):
        raise ModelUnavailable("Claude CLI is not signed in on the claude.ai subscription; nothing built (Nathan signs in himself).")
    return exe, env


def claude(prompt: str, logdir: Path, tag: str, read_dirs: list[Path] = (), timeout=1800) -> str:
    """One headless Claude call (Read tool only, so it can look at images we point it to). Returns the text reply."""
    exe, env = _claude_env()
    logdir.mkdir(parents=True, exist_ok=True)
    (logdir / f"{tag}.prompt.md").write_text(prompt, encoding="utf-8")
    cmd = [exe, "-p", "--tools", "Read", "--allowedTools", "Read", "--setting-sources", "project",
           "--no-session-persistence", "--output-format", "text"]
    for d in read_dirs:
        cmd += ["--add-dir", str(d)]
    t0 = time.time()
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(logdir), timeout=timeout, env=env)
    (logdir / f"{tag}.reply.txt").write_text(p.stdout + "\n---stderr---\n" + p.stderr, encoding="utf-8")
    log(f"claude {tag}: exit {p.returncode} in {time.time() - t0:.0f}s")
    if re.search(r"usage limit|limit reached|hit your limit|credit balance", p.stdout + p.stderr, re.I):
        raise ModelUnavailable(f"Claude usage limit: {(p.stdout + p.stderr)[:200]}")
    return p.stdout


def first_json(text: str):
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S) or re.search(r"(\{.*\})", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def codex(prompt: str, cwd: Path, tag: str, timeout=3600) -> str:
    """One Codex run, read-only sandbox. Returns its last message."""
    exe = shutil.which("codex") or shutil.which("codex.cmd") or "codex"
    cwd.mkdir(parents=True, exist_ok=True)
    last = cwd / f"{tag}.last.md"
    (cwd / f"{tag}.prompt.md").write_text(prompt, encoding="utf-8")
    p = subprocess.run([exe, "exec", "-C", str(cwd), "--skip-git-repo-check", "-s", "read-only",
                        "-c", 'model_reasoning_effort="high"', "-o", str(last), "-"], input=prompt, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=str(cwd), timeout=timeout)
    (cwd / f"{tag}.log").write_text(p.stdout + "\n---\n" + p.stderr, encoding="utf-8")
    log(f"codex {tag}: exit {p.returncode}")
    return last.read_text(encoding="utf-8") if last.exists() else ""


# ------------------------------------------------------------------ faces on a rendered frame
def faces_out(img, up: float = 1.5, min_score: float = 0.72):
    """YuNet face boxes on an OUTPUT frame [(x0,y0,x1,y1)], detected on an upscale so small room faces count."""
    import cv2
    import numpy as np
    h, w = img.shape[:2]
    big = cv2.resize(img, (int(w * up), int(h * up)), interpolation=cv2.INTER_CUBIC) if up != 1 else img
    out = []
    for d in media.faces(big):
        x, y, fw, fh, sc = d
        if sc < min_score:
            continue
        out.append((x / up, y / up, (x + fw) / up, (y + fh) / up))
    return out


def grow(b, f=0.25, fy_top=0.45):
    """Pad a face box: sides/bottom by f*h, top by fy_top*h (hair)."""
    x0, y0, x1, y1 = b
    w, h = x1 - x0, y1 - y0
    return (x0 - f * w, y0 - fy_top * h, x1 + f * w, y1 + f * h)


def inter(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def frame_at(video: Path, t: float):
    import cv2
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1",
                        "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    if not r.stdout:
        return None
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
