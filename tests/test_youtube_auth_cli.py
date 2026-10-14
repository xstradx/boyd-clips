"""Connection CLI is inert by default and prints only public metadata."""
import json

from boydclips import cli, publish
from boydclips.config import Config


def test_auth_without_confirmation_does_not_construct_publisher(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: Config({}))
    def forbidden(*args, **kwargs):
        raise AssertionError("Default auth must not touch an OAuth service")
    monkeypatch.setattr(cli, "YouTubePublisher", forbidden)
    assert cli.main(["auth", "youtube"]) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "confirmation_required"
    assert out["requested_scopes"] == ["https://www.googleapis.com/auth/youtube.force-ssl"]
    assert out["expected_channel_id"] == publish.TTT_CHANNEL_ID


def test_explicit_auth_passes_setup_flag_and_emits_only_whitelisted_metadata(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: Config({}))
    calls = []
    class Publisher:
        def __init__(self, config):
            pass
        def authorize(self, **kwargs):
            calls.append(kwargs)
            return {"channel_id": publish.TTT_CHANNEL_ID, "scopes": publish.YOUTUBE_SCOPES,
                    "token": "fixture-not-a-real-token"}
    monkeypatch.setattr(cli, "YouTubePublisher", Publisher)
    assert cli.main(["auth", "youtube", "--confirm-youtube-access"]) == 0
    out = capsys.readouterr().out
    assert "fixture-not-a-real-token" not in out
    assert set(json.loads(out)) == {"status", "channel_id", "scopes"}
    assert calls == [{"allow_new_grant": True}]


def test_failed_auth_does_not_echo_private_error_data(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda: Config({}))
    class Publisher:
        def __init__(self, config):
            pass
        def authorize(self, **kwargs):
            raise RuntimeError("fixture-private-response-data")
    monkeypatch.setattr(cli, "YouTubePublisher", Publisher)
    assert cli.main(["auth", "youtube", "--confirm-youtube-access"]) == 1
    out = capsys.readouterr().out
    assert "fixture-private-response-data" not in out
    assert json.loads(out)["error_type"] == "RuntimeError"
