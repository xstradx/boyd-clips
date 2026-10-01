import pytest

from boydclips import analyze
from boydclips.config import load_config


class Backend:
    def __init__(self):
        self.calls = 0

    def complete(self, system, user, schema, label):
        self.calls += 1
        return {"ok": True}


def test_sol_call_limit_stops_before_an_extra_backend_call():
    cfg = load_config()
    cfg._data["analysis"]["max_model_calls_per_run"] = 2
    worker = analyze.Analyzer.__new__(analyze.Analyzer)
    worker.cfg = cfg
    worker.log = None
    worker.backend = Backend()
    worker.prompt_versions = {}
    worker.calls_used = 0

    worker._call("segment_cases", "one", {})
    worker._call("segment_cases", "two", {})
    with pytest.raises(analyze.ModelCallLimitError, match="2/2"):
        worker._call("segment_cases", "three", {})

    assert worker.backend.calls == 2
    assert [event["status"] for event in worker.usage_events] == ["complete", "complete"]
    assert all(event["input_sha256"] for event in worker.usage_events)


def test_analysis_reserves_final_sol_call_for_bundle_completion():
    cfg = load_config()
    cfg._data["analysis"]["max_model_calls_per_run"] = 2
    worker = analyze.Analyzer.__new__(analyze.Analyzer)
    worker.cfg = cfg
    worker.log = None
    worker.backend = Backend()
    worker.prompt_versions = {}
    worker.calls_used = 0
    worker.reserved_calls = 1

    worker._call("segment_cases", "selection", {})
    with pytest.raises(analyze.ModelCallLimitError, match="1 reserved"):
        worker._call("segment_cases", "would spend completion reserve", {})

    assert worker.backend.calls == 1


def test_production_limits_are_explicit_and_global():
    cfg = load_config()
    assert cfg.require("output.clips_per_day") == 1
    # 20 -> 40 (2026-10-01): `run --at` spends segment + every score batch before the case (10-16 calls on
    # long dockets); 5iW28a3oTWA:4030 died at 20/20 in packaging titles after its Short rendered
    assert cfg.require("analysis.max_model_calls_per_run") == 40
    assert cfg.require("analysis.cli_attempts") == 1
    assert cfg.require("output.max_thumbnail_images_per_run") == 9
    # one approval generates one image: the Short cover (the long-form A/B/C are
    # tools/package_case.py's, one --approve per slot)
    # the Short cover + up to 2 remakes when face_gate finds an unnatural face (2026-10-01)
    assert cfg.require("packaging.thumbnail.generate.max_images_per_approval") == 3


