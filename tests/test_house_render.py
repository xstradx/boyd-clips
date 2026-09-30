"""Render-side guards of the house long-form (review 2026-09-30): the tile cache never serves a truncated JPEG, the
silence trims never cut into speech the transcript missed, and a missing brand asset stops the render. Small
synthetic inputs only (no footage, no ffmpeg)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "research" / "longform_style"))
import house_trim  # noqa: E402
import tilecache  # noqa: E402

from boydclips import house  # noqa: E402


# ---------------------------------------------------------------- tile cache
def test_a_truncated_tile_is_not_cached(tmp_path, monkeypatch):
    """2026-09-30: a killed worker left a JPEG without its end marker; cv2 decoded it grey and the video used it."""
    monkeypatch.setattr(tilecache, "ROOT", tmp_path)
    rect = (0, 0, 64, 36)
    d = tilecache.cache_dir("src.mp4", "boyd", rect)
    d.mkdir(parents=True)
    img = np.full((1080, 1920, 3), 120, np.uint8)
    tilecache._write(d / "000030.jpg", img)                              # a whole tile, written atomically
    whole = (d / "000030.jpg").read_bytes()
    assert whole[-2:] == b"\xff\xd9" and not list(d.glob("*.tmp"))
    (d / "000031.jpg").write_bytes(whole[: len(whole) // 2])            # what a killed writer leaves
    assert tilecache.complete(d / "000030.jpg") and not tilecache.complete(d / "000031.jpg")
    assert not tilecache.complete(d / "000099.jpg")                      # missing
    assert tilecache.get("src.mp4", 0.0, "boyd", rect, 1.0) is not None
    assert tilecache.get("src.mp4", 0.0, "boyd", rect, 31 / 30) is None  # the renderer computes it live instead
    assert tilecache.get("src.mp4", 0.0, "boyd", rect, 99 / 30) is None


# ---------------------------------------------------------------- silence trims
def _w(t, e, w="x"):
    return {"t": t, "e": e, "w": w}


WORDS = [_w(10.0, 10.5), _w(10.6, 11.0), _w(13.0, 13.4), _w(13.5, 14.0), _w(20.0, 20.4)]


def test_segments_are_the_renderers_word_only_rule():
    assert house_trim.segments(WORDS, 9.0, 21.0) == [(9.0, 11.3), (12.7, 14.3), (19.7, 21.0)]


def test_widen_moves_cut_edges_out_of_speech_the_transcript_missed():
    """Loud audio past a word's end (a word timed early) and just before the next word (a quiet reply the model
    missed) stays; quiet edges do not move; the edit's own ends never move."""
    s0, hop = 0.0, house_trim.HOP
    db = np.full(int(25 / hop), -120.0)
    db[int(11.3 / hop):int(11.6 / hop)] = -30                           # "segregation" ran on to 11.6
    db[int(12.2 / hop):int(12.7 / hop)] = -35                           # a reply before the next word at 13.0
    segs = house_trim.segments(WORDS, 9.0, 21.0)
    out = house_trim.widen(segs, db, s0, -50.0)
    assert out[0][0] == 9.0 and out[-1][1] == 21.0
    assert out[0][1] == pytest.approx(11.6 + house_trim.PAD, abs=0.03)
    assert out[1][0] == pytest.approx(12.2 - house_trim.PAD, abs=0.03)
    assert out[1][1] == pytest.approx(14.3) and out[2][0] == pytest.approx(19.7)     # quiet: untouched


def test_widen_drops_a_cut_that_shrinks_to_nothing_and_ignores_a_noisy_floor():
    hop = house_trim.HOP
    db = np.full(int(25 / hop), -120.0)
    db[int(11.3 / hop):int(12.7 / hop)] = -30                           # speech right across the "silence"
    out = house_trim.widen(house_trim.segments(WORDS, 9.0, 21.0), db, 0.0, -50.0)
    assert out[0] == (9.0, 14.3)                                         # no jump cut inside speech
    hiss = np.full(int(25 / hop), -45.0)                                 # a hissy line: floor -45 -> threshold -33
    assert house_trim.threshold(hiss, -50.0) == pytest.approx(-33.0)
    assert house_trim.widen(house_trim.segments(WORDS, 9.0, 21.0), hiss, 0.0, -50.0) == \
        [(9.0, 11.3), (12.7, 14.3), (19.7, 21.0)]


def test_cuts_clip_the_segments_and_drop_their_words():
    segs = house_trim.segments(WORDS, 9.0, 21.0)
    assert house_trim.clip_cuts(segs, []) is segs and house_trim.cut_words(WORDS, None) is WORDS
    assert house_trim.clip_cuts(segs, [[13.2, 20.1, "repeat"]]) == [(9.0, 11.3), (12.7, 13.2), (20.1, 21.0)]
    assert house_trim.clip_cuts(segs, [[12.9, 14.2, "x"]]) == [(9.0, 11.3), (19.7, 21.0)]   # slivers go too
    assert [x["t"] for x in house_trim.cut_words(WORDS, [[13.0, 14.0, "x"]])] == [10.0, 10.6, 20.0]


def test_soft_is_the_one_pole_low_pass():
    x = np.random.default_rng(1).normal(0, 0.3, 5000).astype(np.float32)
    a = float(np.exp(-2 * np.pi * 7000.0 / 48000))
    want, acc = np.empty_like(x), 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        want[i] = acc
    f = int(48000 * 0.004)
    want[:f] *= np.linspace(0, 1, f)
    assert np.allclose(house_trim.soft(x.copy(), 48000), want, atol=1e-6)


# ---------------------------------------------------------------- brand assets
def test_a_missing_brand_asset_stops_the_render(tmp_path, monkeypatch):
    from boydclips import config, longform
    sting = tmp_path / "sting_topple.mp4"
    sting.write_bytes(b"x")
    (tmp_path / "logo_transparent.png").write_bytes(b"x")
    (tmp_path / "sfx").mkdir()
    for k in house.SFX_NAMES:
        (tmp_path / "sfx" / f"{k}.mp3").write_bytes(b"x")
    cfg = config.Config({"output": {"longform": {"intro_enabled": True, "intro_path": str(sting)}}})
    monkeypatch.setattr(config, "load_config", lambda *a, **k: cfg)
    got = house.brand_assets()
    assert got["sting"] == sting and got["logo"] == tmp_path / "logo_transparent.png"
    (tmp_path / "sfx" / "sfx_boom.mp3").unlink()
    with pytest.raises(FileNotFoundError, match="sfx_boom.mp3"):
        house.brand_assets()
    cfg._data["output"]["longform"]["intro_enabled"] = False              # SPEC §4: never a long-form without it
    with pytest.raises(longform.LongformGateError):
        house.brand_assets()
