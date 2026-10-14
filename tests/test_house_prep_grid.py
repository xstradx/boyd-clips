"""house_prep accepts a verified Zoom grid (robbery ZoWTH78M-RE:7327, 2026-10-08: Boyd + the 187DC courtroom on the
top row, a jail-camera participant below, no letterbox band) and still refuses what it cannot verify. Fixtures are
real 320x180 layout-scan thumbnails (tests/fixtures/house_prep_layouts.npz): the robbery section, the mother
section (a 2-up) and the channel sting (no Zoom at all)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import house_prep as hp  # noqa: E402

FIX = np.load(Path(__file__).parent / "fixtures" / "house_prep_layouts.npz")


def _probes(name, grid):
    fr = FIX[name]
    ts = np.arange(len(fr), dtype=float) * 2.0          # spread over a 12 s case window
    probes, _bad = hp.probe_times(ts, fr, [0.0, 12.0], grid=grid)
    return probes


def test_the_grid_has_no_2up_probes_but_grid_probes():
    assert _probes("grid3", grid=False) == []                     # the old refusal: "only 0 usable probe frames"
    assert len(_probes("grid3", grid=True)) >= 5 or len(_probes("grid3", grid=True)) == len(FIX["grid3"])


def test_the_2up_still_probes_as_a_2up():
    assert len(_probes("twoup", grid=False)) == len(FIX["twoup"])


def _res(n, layout, ok=True, refusal=None):
    t = SimpleNamespace(x=0, y=0, w=10, h=10)
    return SimpleNamespace(ok=ok, refusal=refusal, tiles=[{}] * n, layout=layout,
                           boyd=t if ok else None, defendant=t if ok else None)


def test_tile_kind_accepts_a_verified_grid_and_refuses_the_rest():
    assert hp.tile_kind(_res(2, "grid")) == ("2up", None)
    assert hp.tile_kind(_res(3, "grid")) == ("grid", None)
    kind, why = hp.tile_kind(_res(1, "single"))
    assert kind is None and "not a Zoom 2-up or a verified grid" in why
    kind, why = hp.tile_kind(_res(3, "grid", ok=False, refusal="Boyd was not recognised in any tile"))
    assert kind is None and "not recognised" in why


ROBBERY = Path("D:/Boyd Clips/research/top-five-2026-10-06/robbery/source.mp4")
STING = Path("D:/Boyd Clips/boyd-brand/sting_topple.mp4")


@pytest.mark.skipif(not (ROBBERY.is_file() and STING.is_file()), reason="local source videos not present")
def test_real_identify_verifies_the_robbery_grid_and_refuses_a_non_zoom_video():
    from boydclips import short_tiles
    times = [8.0, 12.0, 16.0, 20.0, 24.0, 28.0]
    # without speech evidence the two non-Boyd tiles are ambiguous: refused, never guessed
    assert hp.tile_kind(short_tiles.identify(ROBBERY, 0.0, times))[0] is None

    def speaking(boyd_face, faces):
        # stands in for diarize.speaking_scores (house_prep's callback): the courtroom tile (top right) speaks
        return {k: (0.9 if f[0] > 640 and f[1] < 360 else 0.1) for k, f in faces.items()}
    res = short_tiles.identify(ROBBERY, 0.0, times, speech_activity=speaking)
    kind, why = hp.tile_kind(res)
    assert kind == "grid", why
    assert res.boyd.x < 640 and res.boyd.y < 360 and res.defendant.x >= 640 and res.defendant.y < 360
    no = short_tiles.identify(STING, 0.0, [0.5, 1.0, 1.5, 2.0, 2.5, 3.0])
    assert hp.tile_kind(no)[0] is None


def test_the_grid_uses_the_defendant_tile_the_short_verified():
    """robbery: the long-form's own speaking measure picked the jail-camera participant; the Short had verified
    the courtroom tile (top right)."""
    man = {"short_editor": {"tiles": {"ok": True, "top": {"role": "defendant", "x": 644, "y": 12, "w": 620, "h": 338},
                                      "bottom": {"role": "boyd", "x": 18, "y": 12, "w": 612, "h": 338}}}}
    rects = hp.short_tile_rects(man)
    assert rects == {"defendant": [644, 12, 620, 338], "boyd": [18, 12, 612, 338]}
    faces = {1: (900.0, 100.0, 80.0, 90.0), 2: (600.0, 450.0, 80.0, 90.0)}     # courtroom face, jail-camera face
    assert hp.short_defendant_scores(faces, rects["defendant"]) == {1: 1.0, 2: 0.0}
    assert hp.short_tile_rects({"short_editor": {"tiles": {"ok": False}}}) == {}  # control: unverified -> none


def test_the_whole_span_is_labelled_when_the_short_labels_do_not_cover_it(monkeypatch):
    """mother 2026-10-08: the Short's speakers_words.json covered only the Short; the rest was labelled Boyd."""
    assert hp.covers([10061.0, 10610.0], [10060.0, 10612.0])                 # within 5 s at both ends
    assert not hp.covers([10260.0, 10400.0], [10060.0, 10612.0])             # the Short only
    from boydclips import diarize
    seen = {}

    def fake(src, off, words, idx, region, boyd_face, defendant_face):
        seen.update(n=len(words), idx=idx, region=region, faces=(boyd_face, defendant_face),
                    sent=[w.sent_end for w in words])
        return SimpleNamespace(evidence=[{"i": i, "t": words[i].t, "e": words[i].e, "w": words[i].w,
                                          "label": "boyd"} for i in idx], as_dict=lambda: {"method": "fake"})
    monkeypatch.setattr(diarize, "attribute_words", fake)
    words = [{"t": 10070.0, "e": 10070.3, "w": "Why"}, {"t": 10070.3, "e": 10070.6, "w": "mom?"},
             {"t": 10700.0, "e": 10700.2, "w": "outside"}]
    ev, rec = hp.attribute_span(Path("src.mp4"), 9397.0, words, [10060.0, 10612.0],
                                {"boyd": [1, 2, 3, 4], "defendant": [5, 6, 7, 8]})
    assert seen["idx"] == [0, 1] and seen["region"] == (10060.0, 10612.0) and seen["faces"] == ((1, 2, 3, 4), (5, 6, 7, 8))
    assert seen["sent"] == [False, True, False] and len(ev) == 2 and rec == {"method": "fake"}


def test_the_plan_finds_the_case_record_when_speakers_live_in_the_house_folder(tmp_path, monkeypatch):
    import json as _json
    sys.path.insert(0, str(ROOT / "tools"))
    import house_plan
    review = tmp_path / "review"
    review.mkdir()
    (review / "manifest.json").write_text(_json.dumps({"case": {"defendant_name": "Ronnie Simmons"}}))
    house = tmp_path / "house"
    house.mkdir()
    monkeypatch.setattr(house_plan, "repo_path", lambda p: Path(p))
    terms = house_plan.case_name_terms({"speakers_words": str(house / "speakers_words.json"),
                                        "review_dir": str(review)})
    assert "simmons" in terms
