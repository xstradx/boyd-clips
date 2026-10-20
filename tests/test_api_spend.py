"""SDK backend cost tracking + per-case cap, against a fake client (no real calls)."""
import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from boydclips import llm
from boydclips.config import Config, apply_profile, load_config

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}},
          "required": ["a"], "additionalProperties": False}


class FakeNS:
    def __init__(self, owner):
        self.owner = owner

    @contextmanager
    def stream(self, **kw):
        self.owner.calls.append(kw)
        u = SimpleNamespace(input_tokens=1000, output_tokens=500,
                            cache_creation_input_tokens=0, cache_read_input_tokens=0)
        msg = SimpleNamespace(usage=u, stop_reason="end_turn", model=kw["model"],
                              content=[SimpleNamespace(type="text", text=json.dumps({"a": "x"}))])
        yield SimpleNamespace(get_final_message=lambda: msg)


class FakeClient:
    def __init__(self):
        self.calls = []
        self.messages = FakeNS(self)
        self.beta = SimpleNamespace(messages=FakeNS(self))


def backend(tmp_path, cap=1.0, model="claude-opus-5-5"):
    return llm.SdkBackend(model, "high", 1000, prices=None, cap_usd=cap, cap_unscoped_usd=0,
                          ledger=tmp_path / "spend.json", client=FakeClient())


def test_token_math_includes_cache():
    u = {"input": 1000, "output": 500, "cache_write": 2000, "cache_read": 10000}
    # opus: 1000*4 + 500*20 + 2000*5 + 10000*0.2 = 26000 / 1e6
    assert llm.usage_usd(u, "claude-opus-5-5") == pytest.approx(0.026)
    assert llm.usage_usd(u, "claude-sonnet-5-5") == pytest.approx((2000 + 5000 + 5000 + 2000) / 1e6)
    assert llm.usage_usd(u, "unknown-model") == pytest.approx(0.026)   # dearest, errs safe
    custom = {"claude-opus-5-5": {"input": 1, "output": 1, "cache_write": 1, "cache_read": 1}}
    assert llm.usage_usd(u, "claude-opus-5-5", custom) == pytest.approx(13500 / 1e6)


def test_ledger_accumulates_and_cap_blocks(tmp_path):
    be = backend(tmp_path, cap=0.05)
    llm.set_case("vid:100")
    try:
        assert be.complete("sys", "user", SCHEMA, "t") == {"a": "x"}
        assert be.last_usage["usd"] == pytest.approx(0.014)
        be.complete("sys", "user", SCHEMA, "t")
        be.complete("sys", "user", SCHEMA, "t")
        be.complete("sys", "user", SCHEMA, "t")                       # total0.056 >= local cap; shared worst-case guard is independent
        ledger = json.loads((tmp_path / "spend.json").read_text())
        assert ledger["vid:100"]["calls"] == 4
        assert ledger["vid:100"]["usd"] == pytest.approx(0.056)
        with pytest.raises(llm.ApiCapError, match="API cap reached for vid:100"):
            be.complete("sys", "user", SCHEMA, "t")
        assert len(be.client.calls) == 4
        llm.set_case("vid:200")                                       # another case is unaffected
        be.complete("sys", "user", SCHEMA, "t")
    finally:
        llm.set_case("")


def test_shared_route_disables_cache_fallback_and_premium_modes(tmp_path):
    be = backend(tmp_path)
    be.cache_user_min_chars = 10
    be.complete("sys", "x" * 50, SCHEMA, "t")
    kw = be.client.calls[0]
    assert 'cache_control' not in kw['system'][0]
    assert 'cache_control' not in kw['messages'][0]['content'][0]
    assert kw['service_tier']=='standard_only' and kw['inference_geo']=='global'
    assert 'fallbacks' not in kw and 'betas' not in kw and 'tools' not in kw
    be.complete("sys", "short", SCHEMA, "t")
    assert "cache_control" not in be.client.calls[1]["messages"][0]["content"][0]


def test_haiku_gets_no_fallback_beta(tmp_path):
    be = backend(tmp_path, model="claude-haiku-5-5")
    be.complete("s", "u", SCHEMA, "t")
    assert "fallbacks" not in be.client.calls[0]


def test_api_profile_resolves_to_sdk_and_stage_models():
    data = load_config()._data
    data["analysis"]["profile"] = "api"
    assert apply_profile(data) == "api"
    a = data["analysis"]
    assert a["backend"] == "sdk" and a["model"] == "claude-opus-5-5"
    assert a["fallback"] == {"enabled": False}
    assert a["api_cap_usd_per_case"] == 15
    assert a["stage_models"]["short_cold_check"] == "claude-sonnet-5-5"
    assert "short_edit" not in a["stage_models"] and "packaging_titles" not in a["stage_models"]
    assert a["banger_finder"]["model"] == "claude-sonnet-5-5"


def test_stage_backend_routes_sonnet_for_checks_only(tmp_path, monkeypatch):
    from boydclips.analyze import Analyzer
    cfg = load_config()
    monkeypatch.setattr(llm, "sdk_from_config",
                        lambda c, m, e=None, log=None: SimpleNamespace(name="sdk", model=m))
    az = Analyzer.__new__(Analyzer)
    az.cfg = cfg
    az.log = None
    az.backend = SimpleNamespace(name="sdk", model="claude-opus-5-5")
    assert az._stage_backend("short_cold_check").model == "claude-sonnet-5-5"
    assert az._stage_backend("short_edit") is az.backend
    assert az._stage_backend("packaging_titles") is az.backend
