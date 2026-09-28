"""Re-transcribe ONE case span with faster-whisper and splice it into a COPY of
the docket's cached transcript.

    python tools/whisper_splice.py <video_id> <start_s> <end_s> [--model large-v3-turbo] [--pad 8]

Why (2026-09-06): the 2024 dockets' auto-captions are the old lowercase,
unpunctuated kind and they are garbled where it matters - Alonzo's short
would have burned in "do you SOLLY swear", "for a SPOTED S judge", "we WAVE
the other violations". Captions must be what was said (CONTENT_SPEC §5), so
the case's own span is transcribed again from the fetched docket audio
(work/<vid>/<vid>.full.mp4) with word timestamps, and those words replace
the auto-caption words inside [start-pad, end+pad]. Everything outside the
span is untouched and the timeline is the same audio clock, so the store rows,
hook and money-moment timestamps stay valid.

2026-09-28 changes:
- The result goes to <vid>.transcript.spliced.json. The main
  <vid>.transcript.json is never rewritten; transcribe.get_transcript prefers
  the spliced file only while it was built on the current main transcript
  (base_sha256). A second splice builds on the first, so spans accumulate.
- Silence guard (vad_filter + the no-speech rule, transcribe.WHISPER_OPTIONS):
  without it whisper invents "Thank you." / "you" in every empty 30 s window.
- Splice edges: whisper re-hears the words of an utterance that straddles the
  span boundary, which the kept auto-captions outside the span already carry,
  so captions read "have the have the right". Those duplicates are dropped.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips.transcribe import (  # noqa: E402
    WHISPER_OPTIONS, Transcript, Word, apply_phrase_fixes, atomic_write_text, cache_file,
    load_cached, splice_file, words_from_segments,
)

EDGE_WINDOW_S = 3.0      # how far outside the span a duplicated word may sit
EDGE_NEAR_S = 1.5        # a duplicate must start this close to the span edge
EDGE_MAX_TOKENS = 6


def transcribe_span(audio_src: Path, start_s: float, end_s: float, model: str,
                    threads: int = 8) -> tuple[list[Word], int]:
    """Whisper words for [start_s, end_s] on the source clock, and the number of
    no-speech segments dropped."""
    from faster_whisper import WhisperModel
    with tempfile.TemporaryDirectory(prefix="boyd-whisper-") as td:
        wav = Path(td) / "span.wav"
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", f"{start_s:.3f}", "-i", str(audio_src), "-t", f"{end_s - start_s:.3f}",
                        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], check=True)
        wm = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
        segments, _info = wm.transcribe(str(wav), word_timestamps=True, language="en", beam_size=5,
                                        **WHISPER_OPTIONS)
        return words_from_segments(segments, offset_s=start_s)


def merge_apostrophes(words: list[Word]) -> tuple[list[Word], int]:
    """faster-whisper sometimes emits a contraction as two tokens ("y" +
    "'all", "ma" + "'am.", "5" + "'10\","). A token that starts with an
    apostrophe belongs to the word before it; the earlier start time is kept."""
    out: list[Word] = []
    merged = 0
    for w in words:
        if out and w.w[:1] in ("'", "’") and len(w.w) > 1:
            out[-1] = Word(t=out[-1].t, w=out[-1].w + w.w)
            merged += 1
        else:
            out.append(w)
    return out, merged


def _norm(token: str) -> str:
    return re.sub(r"[^a-z0-9]", "", token.lower().replace("’", "").replace("'", ""))


def dedupe_edges(before: list[Word], new: list[Word], after: list[Word],
                 lo: float, hi: float) -> tuple[list[Word], int]:
    """Drop whisper words that repeat the kept auto-caption words at either edge.

    `before`/`after` are the kept words outside [lo, hi]. At the left edge the
    longest run of whisper words that repeats the last kept words (or a partial
    word whisper heard from the tail of the last kept word) is dropped; the same
    mirrored at the right edge. Only words within EDGE_NEAR_S of the edge count,
    so a real repetition inside the span is never touched.
    """
    out = list(new)
    dropped = 0
    tail = [w for w in before if w.t >= lo - EDGE_WINDOW_S][-EDGE_MAX_TOKENS:]
    if tail and out and out[0].t <= lo + EDGE_NEAR_S:
        for k in range(min(len(tail), len(out), EDGE_MAX_TOKENS), 0, -1):
            if [_norm(w.w) for w in tail[-k:]] == [_norm(w.w) for w in out[:k]] and _norm(out[0].w):
                out, dropped = out[k:], dropped + k
                break
        else:
            first, last = _norm(out[0].w), _norm(tail[-1].w)
            if len(first) >= 2 and last.endswith(first) and last != first and tail[-1].t >= lo - 1.0:
                out, dropped = out[1:], dropped + 1
    head = [w for w in after if w.t <= hi + EDGE_WINDOW_S][:EDGE_MAX_TOKENS]
    if head and out and out[-1].t >= hi - EDGE_NEAR_S:
        for k in range(min(len(head), len(out), EDGE_MAX_TOKENS), 0, -1):
            if [_norm(w.w) for w in out[-k:]] == [_norm(w.w) for w in head[:k]] and _norm(out[-1].w):
                out, dropped = out[:-k], dropped + k
                break
        else:
            end, nxt = _norm(out[-1].w), _norm(head[0].w)
            if len(end) >= 2 and nxt.startswith(end) and nxt != end and head[0].t <= hi + 1.0:
                out, dropped = out[:-1], dropped + 1
    return out, dropped


def splice_words(current: list[Word], new: list[Word], lo: float, hi: float) -> tuple[list[Word], dict]:
    """Replace the words inside [lo, hi] with `new`, deduplicating the edges."""
    before = [w for w in current if w.t < lo]
    after = [w for w in current if w.t > hi]
    replaced = [w for w in current if lo <= w.t <= hi]
    new, edge_dupes = dedupe_edges(before, new, after, lo, hi)
    merged = sorted(before + new + after, key=lambda w: w.t)
    return merged, {"auto_words_replaced": len(replaced), "edge_duplicates_dropped": edge_dupes}


def splice(video_id: str, start_s: float, end_s: float, model: str = "large-v3-turbo",
           pad: float = 8.0, work_root: Path | None = None, transcribe=transcribe_span) -> dict:
    from boydclips.render import full_docket_path    # heavy import; only for a real run

    work = (work_root or (ROOT / "work")) / video_id
    main = cache_file(work, video_id)
    out_path = splice_file(work, video_id)
    full = full_docket_path(video_id, work)
    if not full.exists():
        raise SystemExit(f"no fetched docket at {full}; run tools/fetch_docket.py {video_id}")
    base = load_cached(main, video_id)            # never rewritten here
    base_sha = base.sha256()
    current, spans = base, []
    if out_path.is_file():
        previous = json.loads(out_path.read_text(encoding="utf-8"))
        if (previous.get("splice") or {}).get("base_sha256") == base_sha:
            current = Transcript.from_json(out_path.read_text(encoding="utf-8"))
            spans = list(previous["splice"].get("spans") or [])
    lo, hi = max(0.0, start_s - pad), end_s + pad
    t0 = time.time()
    new, no_speech_dropped = transcribe(full, lo, hi, model)
    new, fixed = apply_phrase_fixes(new)
    new, joined = merge_apostrophes(new)
    took = time.time() - t0
    merged, stats = splice_words(current.words, new, lo, hi)
    spans.append({"span": [lo, hi], "model": model, "vad_filter": True,
                  "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **stats})
    src = base.source if "whisper" in base.source else f"{base.source}+whisper:{model}"
    out = Transcript(video_id=video_id, words=merged,
                     source=src + "".join(f"@{int(s['span'][0])}-{int(s['span'][1])}" for s in spans))
    payload = json.loads(out.to_json())
    payload["splice"] = {"base_file": main.name, "base_sha256": base_sha, "spans": spans}
    atomic_write_text(out_path, json.dumps(payload, ensure_ascii=False))
    rep = {"video_id": video_id, "written": str(out_path), "main_transcript_untouched": str(main),
           "span": [lo, hi], "model": model, "seconds": round(took, 1),
           "whisper_words": len(new), "no_speech_segments_dropped": no_speech_dropped,
           "phrase_fixes": fixed, "apostrophes_joined": joined, **stats,
           "sample": " ".join(w.w for w in new[:40])}
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video_id")
    ap.add_argument("start_s", type=float)
    ap.add_argument("end_s", type=float)
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--pad", type=float, default=8.0)
    a = ap.parse_args()
    splice(a.video_id, a.start_s, a.end_s, a.model, a.pad)
    return 0


if __name__ == "__main__":
    sys.exit(main())
