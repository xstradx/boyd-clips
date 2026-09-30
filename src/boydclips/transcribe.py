"""Stage 1 — get a word-timed transcript without downloading any video.

This is the load-bearing efficiency decision in the whole pipeline. The channel
publishes 1.5–3 hour streams, often twice a day. Downloading all of that to find
one good case would be ~15 GB/week. YouTube's auto-captions are free, available
on this channel, and carry per-word timings in the json3 format — enough to both
analyse the docket and cut it frame-accurately later.

Video is only ever downloaded for the handful of minutes we actually publish.
"""

from __future__ import annotations

import dataclasses
import glob
import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

log = logging.getLogger("boydclips")


@dataclass
class Word:
    t: float   # seconds from video start
    w: str


@dataclass
class Transcript:
    video_id: str
    words: list[Word] = field(default_factory=list)
    source: str = "auto_captions"
    # The cache file this transcript was read from or written to ("" when it
    # never touched disk). Provenance only: not serialised, not compared.
    cache_path: str = field(default="", compare=False, repr=False)

    @property
    def duration_s(self) -> float:
        return self.words[-1].t if self.words else 0.0

    def sha256(self) -> str:
        """Digest of exactly the words and source the pipeline used."""
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()

    def provenance(self) -> dict[str, Any]:
        """What a manifest records about the transcript a clip was cut from."""
        return {"source": self.source, "sha256": self.sha256(),
                "words": len(self.words), "cache_file": self.cache_path or None}

    def slice(self, start_s: float, end_s: float) -> list[Word]:
        return [w for w in self.words if start_s <= w.t <= end_s]

    def text_between(self, start_s: float, end_s: float) -> str:
        return " ".join(w.w for w in self.slice(start_s, end_s))

    def to_json(self) -> str:
        return json.dumps(
            {
                "video_id": self.video_id,
                "source": self.source,
                "words": [{"t": round(w.t, 3), "w": w.w} for w in self.words],
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_json(cls, raw: str) -> "Transcript":
        data = json.loads(raw)
        return cls(
            video_id=data["video_id"],
            source=data.get("source", "auto_captions"),
            words=[Word(t=w["t"], w=w["w"]) for w in data["words"]],
        )

    def render_for_llm(self, window_s: float = 10.0) -> str:
        """Timestamped lines for the analysis prompts.

        Grouping to ~10s windows rather than emitting per-word keeps a 3-hour
        docket around 35-45k tokens while preserving enough timing granularity
        for the model to return usable cut points.
        """
        if not self.words:
            return ""

        lines: list[str] = []
        bucket: list[str] = []
        bucket_start = self.words[0].t

        for w in self.words:
            if w.t - bucket_start >= window_s and bucket:
                lines.append(f"[{_hhmmss(bucket_start)}] {' '.join(bucket)}")
                bucket = []
                bucket_start = w.t
            bucket.append(w.w)

        if bucket:
            lines.append(f"[{_hhmmss(bucket_start)}] {' '.join(bucket)}")
        return "\n".join(lines)


def _hhmmss(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def hhmmss(seconds: float) -> str:
    return _hhmmss(seconds)


def fetch_captions(video_id: str, work_dir: Path, language: str = "en") -> Transcript | None:
    """Download auto-captions in json3 and parse to word timings.

    Returns None when the video has no usable English captions, which is the
    signal for the Whisper fallback.
    """
    from .discover import ytdlp_binary  # noqa: PLC0415 - one resolved binary

    work_dir.mkdir(parents=True, exist_ok=True)
    stem = work_dir / video_id

    # YouTube's "Sign in to confirm you're not a bot" wall hits the default
    # client after bursts of requests (2026-09-28: it blocked every caption
    # fetch while mweb still answered). Try the default, then clients that
    # still get through; stop at the first that writes a caption file.
    proc = None
    for client in CAPTION_CLIENTS:
        extra = ["--extractor-args", f"youtube:player_client={client}"] if client else []
        proc = subprocess.run(
            [
                ytdlp_binary(), "--no-warnings", "--ignore-config",
                "--js-runtimes", "node", *extra,
                "--skip-download",
                "--write-auto-subs", "--write-subs",
                "--sub-langs", f"{language}.*,{language}",
                "--sub-format", "json3",
                "-o", str(stem),
                f"https://www.youtube.com/watch?v={video_id}",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        if glob.glob(str(stem) + f".{language}*.json3") or "not a bot" not in (proc.stderr or ""):
            break

    matches = sorted(glob.glob(str(stem) + f".{language}*.json3"))
    if not matches:
        if proc.returncode != 0:
            raise RuntimeError(f"caption fetch failed: {proc.stderr.strip()[:400]}")
        return None

    # YouTube often exposes several near-identical English tracks (en, en-orig,
    # en-US). Prefer the plain tag so the choice is stable rather than whatever
    # sorts first.
    exact = str(stem) + f".{language}.json3"
    chosen = Path(exact) if exact in matches else Path(matches[0])

    words = parse_json3(chosen.read_text(encoding="utf-8"))
    if not words:
        return None
    return Transcript(video_id=video_id, words=words, source="auto_captions")


CAPTION_CLIENTS = ("", "mweb", "web_safari", "tv")


def parse_json3(raw: str) -> list[Word]:
    """Parse YouTube's json3 caption format into a flat word stream.

    json3 events carry `tStartMs` plus a `segs` list, where each segment has
    `utf8` text and an optional `tOffsetMs` from the event start. Events without
    `segs` are window/style definitions and carry no text. Auto-captions also
    emit rolling-duplicate events for the scroll-up effect; those are marked
    with `aAppend` and must be skipped or every word appears twice.
    """
    data = json.loads(raw)
    words: list[Word] = []

    for event in data.get("events", []):
        if event.get("aAppend"):
            continue
        segs = event.get("segs")
        if not segs:
            continue
        base_ms = event.get("tStartMs", 0)
        for seg in segs:
            text = (seg.get("utf8") or "").strip()
            if not text or text == "\n":
                continue
            t = (base_ms + seg.get("tOffsetMs", 0)) / 1000.0
            words.append(Word(t=t, w=text))

    words.sort(key=lambda w: w.t)
    return words


# Whisper turns silence into words. R14bev_wRBc (whisper:medium, 2026-09-20)
# carries 141 lone "you" tokens exactly 30 s apart - one per empty decoding
# window through the dead air of a Zoom docket. Two guards, both used by the
# fallback here and by tools/whisper_splice.py:
#   1. faster-whisper's Silero VAD, so windows without speech are never decoded;
#   2. Whisper's own no-speech rule on whatever still comes back: a segment the
#      model itself scores as probably-not-speech AND low-confidence is dropped
#      (the thresholds openai-whisper uses to skip a window).
# condition_on_previous_text=False stops one hallucination seeding the next.
WHISPER_OPTIONS: dict[str, Any] = {
    "vad_filter": True,
    "vad_parameters": {"min_silence_duration_ms": 500},
    "condition_on_previous_text": False,
}
NO_SPEECH_PROB = 0.6
LOW_AVG_LOGPROB = -1.0


def _is_hallucinated_segment(seg: Any) -> bool:
    no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
    avg_logprob = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
    return no_speech > NO_SPEECH_PROB and avg_logprob < LOW_AVG_LOGPROB


def words_from_segments(segments: Iterable[Any], offset_s: float = 0.0) -> tuple[list[Word], int]:
    """Word timings from faster-whisper segments, minus hallucinated segments.

    Returns (words, dropped_segment_count). `offset_s` shifts every time onto
    the source clock (a span transcribed from a cut starts at 0).
    """
    words: list[Word] = []
    dropped = 0
    for seg in segments:
        if _is_hallucinated_segment(seg):
            dropped += 1
            continue
        for w in (getattr(seg, "words", None) or []):
            token = w.word.strip()
            if token:
                words.append(Word(t=round(offset_s + float(w.start), 3), w=token))
    return words, dropped


def transcribe_whisper(video_id: str, work_dir: Path, model: str = "medium") -> Transcript:
    """Fallback for streams published without auto-captions.

    Downloads audio only (not video) and runs faster-whisper locally with the
    silence guards above. Rare enough on this channel that it is not on the hot
    path.
    """
    try:
        from faster_whisper import WhisperModel  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError(
            "No captions available and faster-whisper is not installed. "
            "Install with: pip install faster-whisper"
        ) from exc
    from .discover import ytdlp_binary  # noqa: PLC0415

    work_dir.mkdir(parents=True, exist_ok=True)
    audio = work_dir / f"{video_id}.m4a"

    if not audio.exists():
        subprocess.run(
            [
                ytdlp_binary(), "--no-warnings", "--ignore-config",
                "-f", "bestaudio[ext=m4a]/bestaudio",
                "-o", str(audio),
                f"https://www.youtube.com/watch?v={video_id}",
            ],
            check=True,
            timeout=3600,
        )

    whisper = WhisperModel(model, device="auto", compute_type="auto")
    segments, _ = whisper.transcribe(str(audio), word_timestamps=True, language="en",
                                     **WHISPER_OPTIONS)
    words, dropped = words_from_segments(segments)
    if dropped:
        log.info("  whisper: dropped %d no-speech/looping segment(s)", dropped)
    return Transcript(video_id=video_id, words=words, source=f"whisper:{model}")


# Phrases the auto-captions reliably get wrong, applied to every transcript.
#
# "Bexar" is pronounced "bear", and YouTube transcribes it phonetically EVERY
# time: 176 occurrences of "Bear County" across 29 cached transcripts, zero
# correct. This is not a per-clip typo — it is the county's name, it reaches
# burned-in captions, titles, descriptions AND the text the scoring model reads,
# and local viewers notice it immediately.
#
# Keys are matched case-insensitively across word boundaries; the replacement
# preserves the original token count so word timings stay aligned.
PHRASE_FIXES: dict[str, str] = {
    "bear county": "Bexar County",
    "bear kounty": "Bexar County",
}

# Nathan heard and locked this one Perry line against the source audio.  It is
# case-specific: the same auto-caption text elsewhere must remain untouched.
CASE_PHRASE_FIXES: dict[str, dict[str, str]] = {
    "oL6lV6gCyOc": {
        "when i made them choices back then it ain't nothing like that one":
            "when I made them choices back then it ain't nothin' like now",
        "y'all stipulated to you": "y'all stipulated to.",
    },
}

# Local large-v3 and medium.en independently recover the negation in this
# exact phone-dispute answer. Evidence: posting-recovery-implementation-2026-09-19
# media-qc/short-asr*.json. Match source time and original token so another
# speaker or case saying "would" never inherits this correction.
CASE_WORD_FIXES: dict[str, tuple[tuple[float, str, str], ...]] = {
    "IDGfe1rPUQo": ((6536.239, "would", "wouldn't"),),
    # Her answer to "So what type of drugs?" (2026-09-29). Auto-captions:
    # "math and veteran."; local large-v3 on the source audio: "for meth and
    # vitamins", and Boyd's next line is "when's the last time you used meth?".
    "Of3WRJrWw0U": ((7648.56, "math", "meth"), (7649.04, "veteran.", "vitamins.")),
}


def _retext(word: Any, text: str) -> Any:
    """`word` with new text and every other field kept. The fixes also run
    on hearing_asr's words (short_align.AWord: end, sentence end, measured
    flags); rebuilding them as a bare Word dropped all of that."""
    if dataclasses.is_dataclass(word) and not isinstance(word, type):
        return dataclasses.replace(word, w=text)
    return Word(t=word.t, w=text)


def apply_phrase_fixes(words: list[Word]) -> tuple[list[Word], int]:
    """Correct known mistranscriptions in place, preserving timing.

    Only equal-length replacements are supported on purpose. Substituting a
    different number of tokens would require inventing timestamps, and a
    caption whose timing has drifted is worse than one with a wrong word.
    """
    if not words:
        return words, 0
    lowered = [w.w.lower().strip(".,?!:;") for w in words]
    fixed = 0
    for wrong, right in PHRASE_FIXES.items():
        wt, rt = wrong.split(), right.split()
        if len(wt) != len(rt):
            continue
        n = len(wt)
        for i in range(len(words) - n + 1):
            if lowered[i:i + n] == wt:
                for k in range(n):
                    # keep any trailing punctuation the original token carried
                    tail = ""
                    orig = words[i + k].w
                    while orig and orig[-1] in ".,?!:;":
                        tail = orig[-1] + tail
                        orig = orig[:-1]
                    words[i + k] = _retext(words[i + k], rt[k] + tail)
                fixed += 1
    return words, fixed


def apply_case_phrase_fixes(video_id: str, words: list[Word],
                            time_tol: float = 0.001) -> tuple[list[Word], int]:
    """Apply source-verified fixes for one video while retaining word starts.

    A shorter correction leaves the final spurious ASR token empty.  The word
    list and every retained token timestamp therefore keep their original
    indices; caption consumers already ignore empty tokens.

    `time_tol`: how far a word may start from a CASE_WORD_FIXES time. The
    fixes pin caption tokens (exact); hearing_asr's words of the same
    utterance start up to ~1.4 s earlier, so it passes a wider tolerance -
    the original token must still match exactly.
    """
    fixes = CASE_PHRASE_FIXES.get(video_id, {})
    if not words:
        return words, 0
    lowered = [w.w.lower().strip(".,?!:;\"") for w in words]
    fixed = 0
    for wrong, right in fixes.items():
        wt, rt = wrong.lower().split(), right.split()
        n = len(wt)
        for i in range(len(words) - n + 1):
            if lowered[i:i + n] != wt:
                continue
            replacement = rt + [""] * (n - len(rt))
            for k, token in enumerate(replacement):
                words[i + k] = _retext(words[i + k], token)
            fixed += 1
    for source_t, wrong, right in CASE_WORD_FIXES.get(video_id, ()):
        near = [i for i, word in enumerate(words) if abs(word.t - source_t) < time_tol and word.w == wrong]
        if near:
            i = min(near, key=lambda k: abs(words[k].t - source_t))
            words[i] = _retext(words[i], right)
            fixed += 1
    return words, fixed


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temporary file in the same folder and os.replace, so a
    reader never sees a half-written transcript and a crash leaves the old one."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _model_slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model) or "default"


def cache_file(work_dir: Path, video_id: str, source: str = "auto_captions",
               whisper_model: str = "medium") -> Path:
    """Where a transcript of this source is cached.

    The default transcript (auto-captions, or the whisper fallback a stream
    without captions got) keeps the historical name every tool reads. An
    explicit whisper request is its own file per model, so asking for whisper
    can never be answered with cached auto-captions.
    """
    if source == "whisper":
        return Path(work_dir) / f"{video_id}.transcript.whisper-{_model_slug(whisper_model)}.json"
    return Path(work_dir) / f"{video_id}.transcript.json"


def splice_file(work_dir: Path, video_id: str) -> Path:
    """tools/whisper_splice.py output: the default transcript with re-transcribed
    spans, kept beside it instead of overwriting it."""
    return Path(work_dir) / f"{video_id}.transcript.spliced.json"


def is_caption_loop(text: str) -> bool:
    """An auto-caption glitch: one token holding a phrase repeated 3+ times
    ("10 two 10 two 10 two 10 two", X4fifbLpvYs 4835.2 s - three tokens at the
    same instant). Nobody says that; the real words sit around it, so the
    token is dropped before the finder, the editor or the captions see it."""
    words = text.replace(">>", " ").split()
    return len(words) >= 4 and loop_unit(words) is not None


def loop_unit(words: list[str]) -> int | None:
    """n when `words` are one 1-3 word phrase repeated 3+ times (the last
    pass may be cut off: "10 two 10 two 10"), else None."""
    for n in (1, 2, 3):
        if len(words) >= 3 * n and all(words[i].lower() == words[i % n].lower() for i in range(len(words))):
            return n
    return None


def load_cached(path: Path, video_id: str, *, persist: bool = False) -> Transcript:
    """Read a cached transcript and apply the known-name fixes in memory.

    Applied on read as well as on write, so transcripts cached before the fix
    map existed are corrected without re-downloading anything. When `persist`,
    a corrected file is rewritten atomically; if that fails (another process
    holds the file) the corrected words are still returned.
    """
    t = Transcript.from_json(path.read_text(encoding="utf-8"))
    t.words = [w for w in t.words if not is_caption_loop(w.w)]
    t.words, n = apply_phrase_fixes(t.words)
    t.words, case_n = apply_case_phrase_fixes(video_id, t.words)
    t.cache_path = str(path)
    if n + case_n and persist:
        try:
            atomic_write_text(path, t.to_json())
        except OSError as exc:
            log.warning("  transcript: fixes applied in memory only; %s not rewritten: %s",
                        path.name, exc)
    return t


def _with_splice(base: Transcript, work_dir: Path, video_id: str) -> Transcript:
    """The spliced transcript when one exists and was built on this exact base."""
    path = splice_file(work_dir, video_id)
    if not path.is_file():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("  transcript: splice file %s unreadable (%s); using the base", path.name, exc)
        return base
    base_sha = (raw.get("splice") or {}).get("base_sha256")
    if base_sha != base.sha256():
        log.warning("  transcript: %s was built on a different base transcript "
                    "(base changed since the splice); using the base, re-run whisper_splice",
                    path.name)
        return base
    spliced = load_cached(path, video_id, persist=False)
    return spliced


def get_transcript(
    video_id: str,
    work_dir: Path,
    *,
    source: str = "auto_captions",
    language: str = "en",
    whisper_fallback: bool = True,
    whisper_model: str = "medium",
) -> Transcript:
    """Cached transcript resolution. Transcripts are small and worth keeping —
    they make backfilling and re-scoring free.

    The cache is keyed by source: `source="whisper"` reads and writes its own
    file per model (cache_file). Any other source is the default transcript;
    a whisper_splice result built on it is preferred when present.
    """
    work_dir = Path(work_dir)
    cache = cache_file(work_dir, video_id, source, whisper_model)
    if source == "whisper":
        if cache.exists():
            return load_cached(cache, video_id, persist=True)
        # A caption-less stream's whisper fallback of the same model is the
        # same transcript under the default name.
        default = cache_file(work_dir, video_id)
        if default.exists():
            cached = Transcript.from_json(default.read_text(encoding="utf-8"))
            if cached.source == f"whisper:{whisper_model}":
                return load_cached(default, video_id, persist=True)
    elif cache.exists():
        return _with_splice(load_cached(cache, video_id, persist=True), work_dir, video_id)

    transcript: Transcript | None = None

    if source in ("auto_captions", "auto_captions_then_whisper"):
        transcript = fetch_captions(video_id, work_dir, language)

    if transcript is None and (source == "whisper" or whisper_fallback):
        transcript = transcribe_whisper(video_id, work_dir, whisper_model)

    if transcript is None:
        raise RuntimeError(f"no transcript available for {video_id}")

    transcript.words, _ = apply_phrase_fixes(transcript.words)
    transcript.words, _ = apply_case_phrase_fixes(video_id, transcript.words)
    work_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(cache, transcript.to_json())
    transcript.cache_path = str(cache)
    return transcript
