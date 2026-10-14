"""Tile cache footprint (2026-10-08: whole-span q95 caches filled D: to 0 bytes)."""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research/longform_style"))
sys.path.insert(0, str(ROOT / "tools"))


def test_root_and_quality_are_configurable(monkeypatch, tmp_path):
    import tilecache
    monkeypatch.delenv("BOYD_TILECACHE_ROOT", raising=False)
    monkeypatch.delenv("BOYD_TILECACHE_QUALITY", raising=False)
    root, quality = tilecache._settings()
    assert str(root).replace("\\", "/").rstrip("/").endswith("Boyd Clips/tilecache") and quality == 90   # defaults
    monkeypatch.setenv("BOYD_TILECACHE_ROOT", str(tmp_path / "cache"))
    monkeypatch.setenv("BOYD_TILECACHE_QUALITY", "85")
    assert tilecache._settings() == (tmp_path / "cache", 85)
    mod = importlib.reload(tilecache)
    assert mod.cache_dir("x/src.mp4", "boyd", (1, 2, 3, 4)) == tmp_path / "cache" / "src" / "boyd_1_2_3_4"
    monkeypatch.delenv("BOYD_TILECACHE_ROOT")
    monkeypatch.delenv("BOYD_TILECACHE_QUALITY")
    importlib.reload(tilecache)


def test_q90_tiles_are_smaller_and_look_the_same():
    import cv2
    import tilecache
    rng = np.random.default_rng(3)
    frame = cv2.GaussianBlur(rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8), (0, 0), 3)
    img = cv2.cvtColor(np.asarray(tilecache.make_tile(frame, (84, 14, 544, 306))), cv2.COLOR_RGB2BGR)
    sizes = {q: len(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1]) for q in (95, 90)}
    assert sizes[90] < 0.85 * sizes[95]
    dec = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1], cv2.IMREAD_COLOR)
    assert float(np.abs(dec.astype(int) - img.astype(int)).mean()) < 3.0


def test_with_an_edit_plan_only_the_played_spans_are_cached(tmp_path):
    import house_prep as hp
    span = [100.0, 400.0]
    assert hp.cache_ranges(tmp_path, span) == [span]                    # control: no plan yet, the whole span
    (tmp_path / "EDIT_PLAN.json").write_text(json.dumps({"cuts": [[150.0, 250.0, "why"], [300.0, 320.0, "x"]]}))
    got = hp.cache_ranges(tmp_path, span, margin=2.0)
    assert got == [[100.0, 152.0], [248.0, 302.0], [318.0, 400.0]]
    kept = sum(b - a for a, b in got)
    assert kept < 0.7 * (span[1] - span[0])


def test_the_render_chain_caches_tiles_after_the_plan_check(tmp_path):
    from boydclips import house
    steps = house.render_cmds(tmp_path)
    names = [n for n, _ in steps]
    assert names.index("check") < names.index("tilecache") < names.index("preflight") < names.index("chunks")
    cmd = dict(steps)["tilecache"]
    assert cmd[1].endswith("house_prep.py") and "--tilecache-only" in cmd
    assert cmd[cmd.index("--plan") + 1].endswith("EDIT_PLAN.json")


def test_tilecache_only_caches_the_plan_spans_and_never_rewrites_prep(tmp_path, monkeypatch):
    import types

    import house_prep as hp
    house = tmp_path / "x_house"
    house.mkdir()
    prep = {"ok": True, "span": [100.0, 400.0], "tiles": {"boyd": [1, 2, 3, 4], "defendant": [5, 6, 7, 8]},
            "video": {"duration": 1000.0}}
    (house / hp.PREP_NAME).write_text(json.dumps(prep))
    before = (house / hp.PREP_NAME).read_bytes()
    (house / "EDIT_PLAN.json").write_text(json.dumps({"cuts": [[150.0, 250.0, "x"]]}))
    monkeypatch.setattr(hp, "resolve_case", lambda d: {"house": house, "source": tmp_path / "src.mp4", "offset": 90.0})
    made = set()
    fake_tc = types.SimpleNamespace(complete=lambda p: str(p) in made,
                                    cache_dir=lambda src, who, rect: tmp_path / who)
    monkeypatch.setitem(sys.modules, "tilecache", fake_tc)
    seen = {}

    def run(cmd, **kw):
        seen["cmd"] = cmd
        spans = [(float(cmd[i + 1]), float(cmd[i + 2])) for i, a in enumerate(cmd) if a == "--span"]
        for who in ("boyd", "defendant"):
            for a, b in spans:
                for k in range(int(round((a - 90) * 30)), int(round((b - 90) * 30))):
                    made.add(str(tmp_path / who / f"{k:06d}.jpg"))
        return hp.subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(hp.subprocess, "run", run)
    args = types.SimpleNamespace(case_dir=str(house), plan=None, workers=2)
    assert hp.tilecache_only(args) == 0
    spans = [(float(seen["cmd"][i + 1]), float(seen["cmd"][i + 2])) for i, a in enumerate(seen["cmd"]) if a == "--span"]
    assert spans == [(100.0, 152.0), (248.0, 400.0)]                     # the cut 150-250 is not cached
    rec = json.loads((house / "TILECACHE.json").read_text())
    assert rec["ok"] and rec["missing"] == {"boyd": 0, "defendant": 0}
    assert (house / hp.PREP_NAME).read_bytes() == before                 # the plan's input fingerprint stays valid
    # control: an incomplete prep refuses
    (house / hp.PREP_NAME).write_text(json.dumps({**prep, "ok": False, "refusal": "tiles"}))
    assert hp.tilecache_only(args) == 2
