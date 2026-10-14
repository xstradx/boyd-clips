"""Positive and negative controls for the local motion-asset boundary."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

SPEC = importlib.util.spec_from_file_location("motion_asset", Path(__file__).resolve().parents[1] / "tools/motion_asset.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    source = tmp_path / "asset/index.html"
    source.parent.mkdir()
    source.write_text('<div data-composition-id="main" data-width="2" data-height="2" data-duration="1" data-fps="2">Probe</div>', encoding="utf-8")
    runtime = tmp_path / "runtime"
    cli = runtime / "node_modules/hyperframes/bin/hyperframes.mjs"
    cli.parent.mkdir(parents=True)
    cli.write_text("local-cli", encoding="utf-8")
    (cli.parent.parent / "package.json").write_text(json.dumps({"version": M.VERSION}), encoding="utf-8")
    browser = runtime / "browser/chrome-headless-shell.exe"
    browser.parent.mkdir()
    browser.write_bytes(b"local-browser")
    (runtime / "runtime.json").write_text(json.dumps({"browser": "browser/chrome-headless-shell.exe", "browser_sha256": M.sha(browser), "cli_sha256": M.sha(cli)}), encoding="utf-8")
    state = {"calls": [], "create": True, "decode_fail": False, "alpha": bytes([0, 255, 128, 0]), "mutate": False,
             "metadata": {"streams": [{"codec_type": "video", "width": 2, "height": 2, "nb_read_frames": "2", "avg_frame_rate": "2/1", "codec_name": "prores", "pix_fmt": "yuva444p12le"}], "format": {"duration": "1"}}}

    def fake_run(command, **kwargs):
        state["calls"].append((command, kwargs))
        if "render" in command:
            if state.get("cli_fail"):
                raise ValueError("CLI failed")
            if state["create"]:
                Path(command[command.index("--output") + 1]).write_bytes(b"one-candidate")
            if state["mutate"]:
                source.write_text(source.read_text("utf-8") + "changed", encoding="utf-8")
            return b"local render log"
        if "-show_streams" in command:
            return json.dumps(state["metadata"]).encode()
        if "alphaextract" in command:
            return state["alpha"]
        if "null" in command:
            if state["decode_fail"]:
                raise ValueError("Actual decoder failure")
            return b""
        if "--version" in command:
            if command[0] == "node" and len(command) == 2:
                return state.get("node_version", "v22.13.1").encode()
            return (M.VERSION if command[0] == "node" else "Headless Shell 152.0.7977.30").encode()
        return b"FFmpeg local version\n"

    monkeypatch.setattr(M, "run", fake_run)
    output = tmp_path / "new.mov"
    kwargs = dict(width=2, height=2, duration=1, fps=2, runtime=runtime, node="node", ffmpeg="ffmpeg", ffprobe="ffprobe")
    return source, output, runtime, state, kwargs


def test_one_candidate_pending_receipt_and_local_flags(fixture, monkeypatch):
    source, output, runtime, state, kwargs = fixture
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-real-key")
    receipt = M.render(source, output, **kwargs)
    assert output.read_bytes() == b"one-candidate"
    assert receipt["output_sha256"] == M.sha(output)
    assert receipt["source_sha256"]["index.html"] == M.sha(source)
    assert receipt["visual_quality"] is None and receipt["human_review_required"] is True
    assert receipt["legal_source_truth"] == "unverified"
    assert receipt["status"] == "TECHNICAL_RENDER_VERIFIED_REVIEW_PENDING"
    rendered = [(cmd, args) for cmd, args in state["calls"] if "render" in cmd]
    assert len(rendered) == 1
    cmd, args = rendered[0]
    assert all(flag in cmd for flag in ("--strict-all", "--no-best-effort", "--no-browser-gpu"))
    assert cmd[cmd.index("--workers") + 1] == "1"
    assert Path(cmd[cmd.index("--output") + 1]).is_relative_to(runtime)
    assert "OPENAI_API_KEY" not in args["env"]
    assert args["env"]["HYPERFRAMES_SKIP_SKILLS"] == "1"
    assert Path(args["env"]["USERPROFILE"]).is_relative_to(runtime)


@pytest.mark.parametrize("existing", ["output", "receipt"])
def test_existing_binding_preserved_before_runner(fixture, existing):
    source, output, _, state, kwargs = fixture
    path = output if existing == "output" else output.with_suffix(".mov.receipt.json")
    path.write_bytes(b"accepted original")
    with pytest.raises(ValueError, match="existing"):
        M.render(source, output, **kwargs)
    assert path.read_bytes() == b"accepted original" and not state["calls"]


@pytest.mark.parametrize("mode", ["missing_browser", "changed_browser", "old_node", "cli_failed", "zero_exit_missing", "decode_failed", "source_changed"])
def test_failure_keeps_final_absent(fixture, mode):
    source, output, runtime, state, kwargs = fixture
    if mode == "missing_browser":
        (runtime / "browser/chrome-headless-shell.exe").unlink()
    elif mode == "changed_browser":
        (runtime / "browser/chrome-headless-shell.exe").write_bytes(b"different")
    elif mode == "old_node":
        state["node_version"] = "v20.1.0"
    elif mode == "cli_failed":
        state["cli_fail"] = True
    elif mode == "zero_exit_missing":
        state["create"] = False
    elif mode == "decode_failed":
        state["decode_fail"] = True
    else:
        state["mutate"] = True
    with pytest.raises(ValueError):
        M.render(source, output, **kwargs)
    assert not output.exists() and not output.with_suffix(".mov.receipt.json").exists()


@pytest.mark.parametrize("bad_alpha", [bytes([255] * 4), bytes(4), bytes(3)])
def test_opaque_empty_or_partial_alpha_refused(fixture, bad_alpha):
    source, output, _, state, kwargs = fixture
    state["alpha"] = bad_alpha
    with pytest.raises(ValueError, match="alpha"):
        M.render(source, output, **kwargs)
    assert not output.exists()


@pytest.mark.parametrize("key,value", [("width", 3), ("height", 3), ("nb_read_frames", "1"), ("avg_frame_rate", "3/1")])
def test_actual_measurement_mismatch_refused(fixture, key, value):
    source, output, _, state, kwargs = fixture
    state["metadata"]["streams"][0][key] = value
    with pytest.raises(ValueError, match="differ"):
        M.render(source, output, **kwargs)
    assert not output.exists()


@pytest.mark.parametrize("extra", ['<script src="https://example.com/x.js"></script>', '<script>fetch("/api");</script>', '<img src="missing.png">'])
def test_remote_dynamic_network_or_missing_resource_before_runner(fixture, extra):
    source, output, _, state, kwargs = fixture
    source.write_text(source.read_text("utf-8") + extra, encoding="utf-8")
    with pytest.raises(ValueError):
        M.render(source, output, **kwargs)
    assert not state["calls"] and not output.exists()


def test_declared_target_and_env_file_fail_before_runner(fixture):
    source, output, _, state, kwargs = fixture
    kwargs["width"] = 3
    with pytest.raises(ValueError, match="Declared"):
        M.render(source, output, **kwargs)
    kwargs["width"] = 2
    (source.parent / ".env").write_text("not-secret=fixture", encoding="utf-8")
    with pytest.raises(ValueError, match="credential"):
        M.render(source, output, **kwargs)
    assert not state["calls"]


def test_css_and_script_local_asset_bytes_bound(fixture):
    source, output, _, _, kwargs = fixture
    (source.parent / "assets").mkdir()
    image = source.parent / "assets/diagram.png"
    image.write_bytes(b"local asset fixture")
    (source.parent / "style.css").write_text('body{background:url("assets/diagram.png")}', encoding="utf-8")
    receipt = M.render(source, output, **kwargs)
    assert receipt["source_sha256"][str(Path("assets/diagram.png"))] == M.sha(image)


def test_actual_duration_mismatch_refused(fixture):
    source, output, _, state, kwargs = fixture
    state["metadata"]["format"]["duration"] = "2"
    with pytest.raises(ValueError, match="duration"):
        M.render(source, output, **kwargs)
    assert not output.exists()


def test_run_nonzero_is_failure(monkeypatch):
    class Failed:
        returncode = 7
        def communicate(self, **kwargs):
            return b"", b"decoder broke"
    monkeypatch.setattr(M.subprocess, "Popen", lambda *a, **k: Failed())
    with pytest.raises(ValueError, match="decoder broke"):
        M.run(["fake"])


def test_timeout_targets_only_owned_tree_and_preserves_log(tmp_path, monkeypatch):
    calls = []
    class TimedOut:
        pid, returncode = 43210, None
        def communicate(self, **kwargs):
            if self.returncode is None:
                raise subprocess.TimeoutExpired(["owned-render"], 180, output=b"candidate retained", stderr=b"control timeout")
            return b"candidate retained", b"control timeout"
        def poll(self):
            return self.returncode
        def kill(self):
            self.returncode = -9
    process = TimedOut()
    monkeypatch.setattr(M.subprocess, "Popen", lambda *a, **k: process)
    def cleanup(command, **kwargs):
        calls.append((command, kwargs))
        process.returncode = -9
        return subprocess.CompletedProcess(command, 0, b"", b"")
    monkeypatch.setattr(M.subprocess, "run", cleanup)
    log = tmp_path / "render.log"
    with pytest.raises(ValueError, match="43210"):
        M.run(["owned-render"], log_path=log)
    assert b"candidate retained" in log.read_bytes() and b"control timeout" in log.read_bytes()
    assert len(calls) == 1
    assert calls[0][0][1:] == ["/PID", "43210", "/T", "/F"]
    assert calls[0][1]["creationflags"] == subprocess.CREATE_NO_WINDOW
