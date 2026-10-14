"""Transcribe every Boyd stream that has no transcript yet and register it for analysis.

Nathan 2026-10-05: "Transcribe the 78 streams that have no transcript (including the Sept 3 aunt one) and add them
to the backlog analysis". The aunt reel's stream (9TQcWf_XA_Q) was invisible to every finder because it was never
transcribed (docs/FB_SAVED_FINDS_2026-10-05.md).

Lists the channel (streams + videos tabs), keeps ids without work/<id>/<id>.transcript.json, fetches YouTube
auto-captions through the pipeline's own get_transcript (same format and phrase fixes), spaced out because bursts
trip YouTube's 429 / bot wall. Streams whose captions fail are retried with Whisper only with --whisper.
Each transcribed stream is added to state/pipeline.db as status 'transcribed', which tools/analyze_backlog.py picks up.

    python tools/transcribe_missing.py [--gap 25] [--whisper] [--ids ID ...]
Log: logs/transcribe_missing.log
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import discover                     # noqa: E402
from boydclips.config import load_config          # noqa: E402
from boydclips.state import Store                 # noqa: E402
from boydclips.transcribe import (Transcript, apply_case_phrase_fixes, apply_phrase_fixes,  # noqa: E402
                                  atomic_write_text, cache_file, get_transcript, words_from_segments)

_BATCHED = None


def whisper_batched(vid: str, model: str = "medium") -> Transcript:
    """Streams with no YouTube captions. faster-whisper's batched pipeline on the GPU: a 5.5 h stream in 2.5 min
    instead of 30 (the pipeline's sequential fallback). Checked 2026-10-05 on 9TQcWf_XA_Q against its captions:
    12,506 vs 12,924 words, every 10-minute stretch covered, the aunt exchange verbatim. Same cache file, source
    and phrase fixes as transcribe.get_transcript."""
    global _BATCHED
    from faster_whisper import BatchedInferencePipeline, WhisperModel
    work = ROOT / "work" / vid
    work.mkdir(parents=True, exist_ok=True)
    audio = work / f"{vid}.m4a"
    if not audio.exists():
        subprocess.run([discover.ytdlp_binary(), "--no-warnings", "--ignore-config", "-f", "bestaudio[ext=m4a]/bestaudio",
                        "-o", str(audio), f"https://www.youtube.com/watch?v={vid}"], check=True, timeout=3600,
                       capture_output=True)
    if _BATCHED is None:
        _BATCHED = BatchedInferencePipeline(WhisperModel(model, device="cuda", compute_type="float16"))
    segs, _ = _BATCHED.transcribe(str(audio), batch_size=16, word_timestamps=True, language="en",
                                  condition_on_previous_text=False, vad_filter=True)
    words, _ = words_from_segments(segs)
    if not words:
        raise RuntimeError("whisper heard no speech")
    tr = Transcript(video_id=vid, words=words, source=f"whisper:{model}")
    tr.words, _ = apply_phrase_fixes(tr.words)
    tr.words, _ = apply_case_phrase_fixes(vid, tr.words)
    cache = cache_file(work, vid)
    atomic_write_text(cache, tr.to_json())
    tr.cache_path = str(cache)
    return tr

CHANNEL = "https://www.youtube.com/@judgestephanieboyd4233"
LOG = ROOT / "logs" / "transcribe_missing.log"


def channel_ids() -> dict[str, str]:
    out: dict[str, str] = {}
    for tab in ("streams", "videos"):
        p = subprocess.run([discover.ytdlp_binary(), "--flat-playlist", "--no-warnings", "--print",
                            "%(id)s|%(title)s", f"{CHANNEL}/{tab}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        for line in p.stdout.splitlines():
            if "|" in line:
                vid, title = line.split("|", 1)
                out.setdefault(vid.strip(), title.strip())
    return out


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    print(msg, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gap", type=float, default=25.0, help="seconds between caption fetches")
    ap.add_argument("--whisper", action="store_true", help="Whisper (audio download) when captions fail")
    ap.add_argument("--ids", nargs="*", default=None)
    ap.add_argument("--ids-file", default="", help="file with one video id per line")
    a = ap.parse_args()

    titles = channel_ids()
    if a.ids_file:
        a.ids = [x.strip() for x in open(a.ids_file, encoding="utf-8") if x.strip()]
    todo = a.ids or [v for v in titles if not (ROOT / "work" / v / f"{v}.transcript.json").exists()]
    log(f"start: {len(titles)} channel videos, {len(todo)} without a transcript")
    store = Store(load_config().path("paths.state_db"))
    ok = fail = 0
    for i, vid in enumerate(todo):
        title = titles.get(vid, vid)
        try:
            try:
                tr = get_transcript(vid, ROOT / "work" / vid, whisper_fallback=False)
            except Exception:
                if not a.whisper:
                    raise
                tr = whisper_batched(vid)
        except Exception as exc:                                  # recorded, retried on the next run
            fail += 1
            log(f"FAIL {vid} {title[:60]} :: {str(exc)[:200]}")
        else:
            ok += 1
            if store.get_docket_row(vid) is None:
                store.add_docket(vid, title, discover.parse_docket_date(title), float(tr.duration_s or 0.0))
            row = store.get_docket_row(vid)
            if row["status"] in ("discovered", "error"):
                store.mark_docket(vid, "transcribed", transcribed_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
            log(f"OK   {vid} {len(tr.words)} words {tr.source} {title[:60]}")
            audio = ROOT / "work" / vid / f"{vid}.m4a"
            if audio.exists():          # C: is nearly full; the transcript is what we keep
                audio.unlink()
        if i + 1 < len(todo):
            time.sleep(a.gap)
    log(f"end: {ok} transcribed, {fail} failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
