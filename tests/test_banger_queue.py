"""The queue hands out hearings with real bangers, best first (spec/SPEC.md §2-§3).

Audit 2026-09-28: the bank ranked the retired rubric beside banger x 10, served
moments rows and jury trials, and run --daily put rival-posted cases first.
"""
import json
import sys
import types
from pathlib import Path
from unittest.mock import Mock

import pytest

from boydclips import analyze, banger_finder, competitor, pipeline
from boydclips.config import load_config
from boydclips.prior_work import PriorWork
from boydclips.state import Store

ROOT = Path(__file__).resolve().parents[1]


def _case(start, end, banger=None, **extra):
    case = {"start_s": float(start), "end_s": float(end), "total_score": 90.0,
            "eligible": True, "proceeding_type": "plea", "audio_quality": 5,
            "safety": {"safety_pass": True, "safety_rule_violations": []}}
    if banger is not None:
        case["banger"] = {"score": banger, "start_s": start + 5.0, "end_s": start + 30.0}
        case["total_score"] = banger * 10.0
    case.update(extra)
    return case


def _bank(store):
    return store.banked_cases(20, PriorWork(store.conn, None))


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.add_docket("vid", "docket", "2026-09-01", 9000)
    yield s
    s.close()


# ------------------------------------------------------------- bank ranking

def test_bank_ranks_by_banger_and_serves_only_banger_hearings(store, tmp_path):
    store.save_case("vid", _case(100, 700, banger=7), 1)
    store.save_case("vid", _case(1000, 1600, banger=9), 1)
    store.save_case("vid", _case(2000, 2600, total_score=99.0), 1)                    # rubric only
    store.save_case("vid", _case(3000, 3050, banger=10, source="moments"), None)       # moments row
    store.save_case("vid", _case(4000, 4600, banger=10, proceeding_type="trial_segment"), 1)
    store.save_case("vid", _case(5000, 5600, banger=10, eligible=False), None)         # ineligible
    store.save_case("vid", _case(6000, 6600, banger=10, superseded_by="vid:5900"), 1)
    rendered = store.save_case("vid", _case(7000, 7600, banger=10), 1)
    store.save_clip(rendered, "short", tmp_path / "s.mp4", 50, "t", "", "v")
    store.save_case("vid", _case(7100, 7500, banger=10), 1)                            # inside a rendered window

    assert [r["case_key"] for r in _bank(store)] == ["vid:1000", "vid:100"]
    assert _bank(store)[0]["banger_score"] == 9


def test_bank_lists_overlapping_windows_of_one_hearing_once(store):
    store.save_case("vid", _case(100, 700, banger=6), 1)
    store.save_case("vid", _case(400, 900, banger=8), 1)       # re-scored window of the same hearing
    store.save_case("vid", _case(900, 1200, banger=6), 1)      # touches, does not overlap
    assert [r["case_key"] for r in _bank(store)] == ["vid:400", "vid:900"]


def test_supersede_takes_the_old_row_out_of_the_queue(store):
    store.save_case("vid", _case(2825, 2900, banger=8), 1)
    store.supersede("vid:2825", "vid:2284")
    assert store.get_case("vid:2825")["superseded_by"] == "vid:2284"
    assert _bank(store) == []
    store.supersede("vid:2284", "vid:2284")                   # no row, same key: no-op
    assert store.get_case("vid:2284") is None


# ----------------------------------------------------------- daily priority

def test_best_banger_wins_and_unposted_beats_rival_posted_at_equal_banger():
    posted = {"competitor_lead": {"original_source_verified": True}}
    rows = [
        ({**posted, "banger": {"score": 8}}, 0),
        ({"banger": {"score": 8}}, 1),
        ({"banger": {"score": 6}, "total_score": 99}, 2),
        ({**posted, "banger": {"score": 9}}, 3),
    ]
    ordered = sorted(rows, key=lambda r: competitor.candidate_priority(*r))
    assert [order for _case, order in ordered] == [3, 1, 0, 2]


# ------------------------------------------------------------------ restamp

def _pipe(tmp_path, store):
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.store = store
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path / "out"
    pipe._analyzer = Mock()
    return pipe


def _bangers_json(tmp_path, video_id, bangers, version=banger_finder.VERSION):
    work = tmp_path / "work" / video_id
    work.mkdir(parents=True, exist_ok=True)
    (work / "bangers.json").write_text(json.dumps(
        {"version": version, "bangers": bangers, "ungrounded": [], "errors": []}), encoding="utf-8")


def _banger(start, score):
    return {"video_id": "vid", "start_s": start, "end_s": start + 30.0, "score": score,
            "flavour": "caught_lie", "why": "x", "exchange": [], "start_quote": "q", "end_quote": "q"}


def test_restamp_stamps_every_hearing_of_the_docket_without_a_model_call(store, tmp_path, monkeypatch):
    monkeypatch.setattr(banger_finder, "find", Mock(side_effect=AssertionError("no model call")))
    store.save_case("vid", _case(4400, 5000, eligible=False), None)   # X4fifbLpvYs:4400: never stamped
    store.save_case("vid", _case(6000, 6600), None)
    store.save_case("vid", _case(3000, 3050, source="moments"), None)
    _bangers_json(tmp_path, "vid", [_banger(4500.0, 8), _banger(6100.0, 4)])

    assert _pipe(tmp_path, store).restamp_bangers() == 2

    hit, miss = store.get_case("vid:4400"), store.get_case("vid:6000")
    assert hit["eligible"] and hit["banger"]["score"] == 8
    assert not miss["eligible"] and miss["banger"] is None            # score 4 is below min_score
    assert "banger" not in store.get_case("vid:3000")                 # moments rows untouched
    assert [r["case_key"] for r in _bank(store)] == ["vid:4400"]


def test_restamp_ignores_a_bangers_json_from_another_finder_version(store, tmp_path):
    store.save_case("vid", _case(4400, 5000, eligible=False), None)
    _bangers_json(tmp_path, "vid", [_banger(4500.0, 8)], version="banger-finder-old")
    assert _pipe(tmp_path, store).restamp_bangers() == 0
    assert "banger" not in store.get_case("vid:4400")


# ---------------------------------------------------- run --case remapping

def _remapping_pipe(tmp_path, store, monkeypatch, new_start):
    pipe = _pipe(tmp_path, store)
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: object())
    monkeypatch.setattr(analyze, "current_rubric_version", lambda: "current")
    pipe._analyzer.score = lambda *a, **k: [_case(new_start, new_start + 400, banger=8,
                                                  rubric_version="current")]
    pipe._apply_bangers = lambda docket, transcript, cases: cases
    # produce() refuses made work before any download: its first step
    pipe.produce = Mock(side_effect=lambda docket, case, **k: pipe._story_memory(docket, case)
                        or {"review_dir": "review"})
    store.save_case("vid", _case(2825, 2900, banger=8, rubric_version="old"), 1)
    return pipe


def test_run_case_supersedes_old_row_and_refuses_an_already_rendered_window(store, tmp_path, monkeypatch):
    pipe = _remapping_pipe(tmp_path, store, monkeypatch, 2284)
    made = store.save_case("vid", _case(2284, 2684, banger=8), 1)
    store.save_clip(made, "short", tmp_path / "s.mp4", 50, "t", "", "v")

    assert pipe.run_case("vid:2825") is None
    assert store.get_case("vid:2825")["superseded_by"] == "vid:2284"

    assert pipe.run_case("vid:2825", revisit_reason="new edit") == {"review_dir": "review"}


def test_run_case_renders_a_remapped_window_that_has_no_clip(store, tmp_path, monkeypatch):
    pipe = _remapping_pipe(tmp_path, store, monkeypatch, 2284)
    assert pipe.run_case("vid:2825") == {"review_dir": "review"}
    assert store.get_case("vid:2825")["superseded_by"] == "vid:2284"


# ------------------------------------------------------------------ run --at

def test_run_at_renders_the_hearing_holding_that_second(store, tmp_path):
    pipe = _pipe(tmp_path, store)
    pipe.analyze_docket = Mock(return_value=[_case(100, 700, eligible=False), _case(6700, 7000, banger=8)])
    pipe.run_case = Mock(return_value={"review_dir": "review"})

    assert pipe.run_at("vid", 6792.0) == {"review_dir": "review"}
    assert pipe.run_case.call_args.args == ("vid:6700",)

    pipe.run_case.reset_mock()
    assert pipe.run_at("vid", 8000.0) is None                     # no hearing holds that second
    assert pipe.run_at("unknown-vid", 10.0) is None               # docket never stored
    pipe.run_case.assert_not_called()


# ----------------------------------------------------- whisper CPU fallback

def _fake_whisper(monkeypatch, cuda_fails):
    class Model:
        def __init__(self, size, device, compute_type):
            self.device = device

        def transcribe(self, audio, **kw):
            def segments():
                if self.device == "cuda" and cuda_fails:
                    raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                yield from ()
            return segments(), None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    monkeypatch.setitem(sys.modules, "ctranslate2",
                        types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import align_words
    return align_words


@pytest.mark.parametrize("cuda_fails, device", [(True, "cpu"), (False, "cuda")])
def test_aligner_falls_back_to_cpu_when_cuda_fails_at_transcribe(monkeypatch, cuda_fails, device):
    align_words = _fake_whisper(monkeypatch, cuda_fails)
    model, got = align_words._model("large-v3")
    assert got == device and model.device == device


@pytest.mark.parametrize("at, code", [("X6UHdjrHx0c", 2), ("X6UHdjrHx0c:abc", 2)])
def test_cli_at_needs_video_and_seconds(at, code):
    from boydclips import cli
    args = cli.build_parser().parse_args(["run", "--at", at])
    assert cli.cmd_run(args) == code


def test_cli_at_is_routed_to_run_at(monkeypatch):
    from boydclips import cli
    calls = []

    class FakePipe:
        cfg = Mock(get=lambda *a, **k: "manual")

        def run_at(self, video_id, seconds, **kw):
            calls.append((video_id, seconds, kw["workflow"]))

        cleanup = close = lambda self: None

    monkeypatch.setattr(cli, "Pipeline", FakePipe)
    monkeypatch.setattr(cli, "setup_logging", lambda *a, **k: None)
    args = cli.build_parser().parse_args(["run", "--at", "X6UHdjrHx0c:6791.6", "--short-only"])
    assert cli.cmd_run(args) == 1  # a requested case with no output is a failure
    assert calls == [("X6UHdjrHx0c", 6791.6, "short_only")]
