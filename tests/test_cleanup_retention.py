"""cleanup() deletes stale media only, keeps analysis caches, honours retention.*"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import pipeline  # noqa: E402
from boydclips.state import Store  # noqa: E402

DAY = 86400


def _file(path: Path, age_days: float, size: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    when = time.time() - age_days * DAY
    os.utime(path, (when, when))
    return path


def _pipe(tmp_path: Path, retention: dict) -> pipeline.Pipeline:
    pipe = object.__new__(pipeline.Pipeline)
    pipe.work = tmp_path / "work"
    pipe.store = Store(tmp_path / "state.db")
    values = {f"retention.{k}": v for k, v in retention.items()}
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: values.get(key, default))
    return pipe


def _publish(store: Store, video_id: str) -> None:
    store.add_docket(video_id, "t", "2026-09-01", 3600)
    key = store.save_case(video_id, {"start_s": 100.0, "end_s": 200.0}, 1)
    clip = store.save_clip(key, "longform", Path("x.mp4"), 60.0, "t", "", "v")
    store.record_publication(clip, "youtube", "abc", "https://youtu.be/abc", "private")


def test_old_media_goes_and_every_analysis_cache_stays(tmp_path):
    pipe = _pipe(tmp_path, {"work_days": 3, "posted_days": 90, "keep_transcripts_days": 365})
    w = pipe.work / "vidAAAAAAAA"
    caches = [
        _file(w / "vidAAAAAAAA.transcript.json", 30),
        _file(w / "vidAAAAAAAA.transcript.autocaps.json", 30),
        _file(w / "vidAAAAAAAA.transcript.spliced.json", 30),
        _file(w / "vidAAAAAAAA.transcript.whisper-medium.json", 30),
        _file(w / "scored.json", 30),
        _file(w / "bangers.json", 30),
        _file(w / "editorial_rationale.md", 30),
        _file(w / "short_plan.json", 30),
        _file(w / "longform.mp4.coldopen.json", 30),       # a .json despite the .mp4 in its name
    ]
    old_media = [
        _file(w / "vidAAAAAAAA_100.mp4", 10, size=1000),
        _file(w / "vidAAAAAAAA.m4a", 10),
        _file(w / "vidAAAAAAAA.full.mp4", 10),
        _file(w / "tmp" / "vidAAAAAAAA.f137.mp4.part", 10),
    ]
    fresh_media = _file(w / "vidAAAAAAAA_900.mp4", 1)
    counts = pipe.cleanup()
    assert all(p.exists() for p in caches), [p.name for p in caches if not p.exists()]
    assert not any(p.exists() for p in old_media)
    assert fresh_media.exists()
    assert not (w / "tmp").exists(), "a folder emptied by the sweep is removed"
    assert w.exists()
    assert counts["media_removed"] == 4 and counts["caches_removed"] == 0
    pipe.store.close()


def test_work_days_is_read_not_assumed(tmp_path):
    """Negative control on the config: the same 10-day-old section survives a
    14-day work_days."""
    pipe = _pipe(tmp_path, {"work_days": 14, "posted_days": 90, "keep_transcripts_days": 365})
    section = _file(pipe.work / "vidBBBBBBBB" / "vidBBBBBBBB_100.mp4", 10)
    pipe.cleanup()
    assert section.exists()
    pipe.store.close()


def test_posted_dockets_keep_their_media_for_posted_days(tmp_path):
    pipe = _pipe(tmp_path, {"work_days": 3, "posted_days": 90, "keep_transcripts_days": 365})
    _publish(pipe.store, "vidPOSTEDxx")
    kept = _file(pipe.work / "vidPOSTEDxx" / "vidPOSTEDxx_100.mp4", 30)
    expired = _file(pipe.work / "vidPOSTEDxx" / "vidPOSTEDxx.full.mp4", 120)
    unposted = _file(pipe.work / "vidOTHERxxx" / "vidOTHERxxx_100.mp4", 30)
    pipe.cleanup()
    assert kept.exists() and not expired.exists() and not unposted.exists()
    pipe.store.close()


def test_analysis_caches_expire_only_after_keep_transcripts_days(tmp_path):
    pipe = _pipe(tmp_path, {"work_days": 3, "posted_days": 90, "keep_transcripts_days": 365})
    w = pipe.work / "vidCCCCCCCC"
    ancient = _file(w / "vidCCCCCCCC.transcript.json", 400)
    old_scores = _file(w / "scored.json", 400)
    recent = _file(w / "bangers.json", 300)
    pipe.cleanup()
    assert not ancient.exists() and not old_scores.exists() and recent.exists()
    pipe.store.close()

    # 0 keeps analysis caches forever.
    pipe = _pipe(tmp_path, {"work_days": 3, "posted_days": 90, "keep_transcripts_days": 0})
    forever = _file(pipe.work / "vidDDDDDDDD" / "vidDDDDDDDD.transcript.json", 4000)
    pipe.cleanup()
    assert forever.exists()
    pipe.store.close()
