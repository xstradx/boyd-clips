"""Owner's no-vision policy blocks model transport, while text remains usable."""
import json
import subprocess
from pathlib import Path

import pytest

from boydclips import llm
from boydclips.config import Config, load_config


SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}},
          "required": ["answer"], "additionalProperties": False}


def make_backend(monkeypatch, kind):
    monkeypatch.setattr(llm.shutil, "which", lambda name: f"C:/fake/{name}.exe")
    cls = llm.ClaudeCliBackend if kind == "claude" else llm.CodexCliBackend
    return cls(model="test-model", attempts=1)


def no_transport(*args, **kwargs):
    pytest.fail("disabled vision reached model transport")


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_direct_image_call_stops_before_transport_or_retry(monkeypatch, tmp_path, kind):
    backend = make_backend(monkeypatch, kind)
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm.subprocess, "run", no_transport)
    monkeypatch.setattr(llm.SdkBackend, "_stream", no_transport)
    monkeypatch.setattr(backend, "_invoke", no_transport)
    # Even a missing image must be refused before file access or model work.
    with pytest.raises(llm.ModelVisionDisabledError, match="vision is disabled"):
        backend.complete("system", "look", SCHEMA, "image-check", images=[tmp_path / "missing.jpg"])
    assert backend.cli_runs == 0
    assert backend.supports_images is False


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_cached_backend_internal_image_transport_cannot_bypass_policy(monkeypatch, tmp_path, kind):
    backend = make_backend(monkeypatch, kind)
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm.subprocess, "run", no_transport)
    image = tmp_path / "cached.jpg"
    if kind == "codex":
        backend._images = [image]
        call = lambda: backend._invoke("prompt", SCHEMA, "cached-check", 1)
    else:
        call = lambda: backend._invoke("system", "prompt", "cached-check", 1, [image])
    with pytest.raises(llm.ModelVisionDisabledError):
        call()


@pytest.mark.parametrize("kind", ["claude", "codex"])
def test_text_transport_still_works_without_image_flags(monkeypatch, kind):
    backend = make_backend(monkeypatch, kind)
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    seen = []

    def run(command, **kwargs):
        seen.append((command, kwargs))
        assert "--image" not in command
        assert "--input-format" not in command
        if kind == "codex":
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"answer":"text works"}', encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "", "")
        return subprocess.CompletedProcess(command, 0,
            json.dumps({"is_error": False, "result": '{"answer":"text works"}'}), "")

    monkeypatch.setattr(llm.subprocess, "run", run)
    assert backend.complete("system", "plain text", SCHEMA, "text-check") == {"answer": "text works"}
    assert len(seen) == 1
    assert backend.cli_runs == 1


def test_existing_backend_observes_current_policy(monkeypatch):
    from boydclips import config
    policy = Config({"analysis": {"model_vision": {"enabled": True}}})
    monkeypatch.setattr(config, "load_config", lambda: policy)
    backend = make_backend(monkeypatch, "codex")
    assert backend.supports_images is True
    policy._data["analysis"]["model_vision"]["enabled"] = False
    assert backend.supports_images is False
    monkeypatch.setattr(llm.subprocess, "run", no_transport)
    with pytest.raises(llm.ModelVisionDisabledError):
        backend.complete("system", "look", SCHEMA, "cached", images=[Path("unused.jpg")])


@pytest.mark.parametrize("profile", ["opus", "api", "api_bulk", "deepseek"])
def test_live_policy_survives_profile_overrides(monkeypatch, profile):
    monkeypatch.setenv("BOYD_PROFILE", profile)
    assert load_config().get("analysis.model_vision.enabled") is False
    assert llm.model_vision_enabled() is False


def test_missing_policy_fails_closed(monkeypatch):
    from boydclips import config
    monkeypatch.setattr(config, "load_config", lambda: Config({"analysis": {}}))
    assert llm.model_vision_enabled() is False


def test_unreadable_policy_fails_closed(monkeypatch):
    from boydclips import config
    from yaml import YAMLError

    def bad_config():
        raise YAMLError("malformed policy")

    monkeypatch.setattr(config, "load_config", bad_config)
    assert llm.model_vision_enabled() is False
