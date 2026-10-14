"""Offline failure controls for durable uploads and scheduling existing IDs."""
from __future__ import annotations

import copy
import datetime as dt
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from boydclips import publish
from boydclips.config import Config


NOW = dt.datetime(2026, 10, 14, 12, tzinfo=dt.timezone.utc)
SLOT = "2026-10-15T15:00:00Z"


class Journal:
    def __init__(self):
        self.rows = {}
        self.events = []
        self.fail_phase = None
        self.failure = RuntimeError
        self.active = True
        self.lease_checks = 0

    def check_lease(self, key):
        self.lease_checks += 1
        if not self.active:
            raise RuntimeError("stale lease")

    def get_upload(self, key):
        return copy.deepcopy(self.rows.get(key))

    def save_upload(self, key, state):
        if state.get("phase") == self.fail_phase:
            self.fail_phase = None
            raise self.failure("simulated journal failure")
        self.rows[key] = copy.deepcopy(state)
        self.events.append(copy.deepcopy(state))


class Reply(dict):
    def __init__(self, code, **headers):
        super().__init__(headers)
        self.status = code


class FakeMedia:
    def __init__(self, path):
        self.path = Path(path)

    def size(self):
        return self.path.stat().st_size

    def mimetype(self):
        return "video/mp4"


class FakeTransport:
    """Server state survives client restarts; no HTTP library or network."""
    def __init__(self, journal):
        self.journal = journal
        self.events = []
        self.initializations = 0
        self.offset = 0
        self.complete = False
        self.break_at = None
        self.expired = False
        self.payload = b""
        self.timeout = None
        self.expire_after_response = False

    def request(self, uri, method="GET", body=None, headers=None, **kwargs):
        headers = headers or {}
        if method == "POST":
            self.events.append("init")
            self.initializations += 1
            assert self.journal.rows["asset-1"]["phase"] == "intent"
            return Reply(200, location="https://upload.test/session-1"), b""
        assert method == "PUT"
        # A session must have been made durable before even a probe/media PUT.
        assert self.journal.rows["asset-1"]["session_uri"] == uri
        if self.expired:
            self.events.append("expired")
            return Reply(404), b""
        if headers.get("Content-Range", "").startswith("bytes */"):
            self.events.append("probe")
            if self.complete:
                return Reply(201), json.dumps({"id": "video-1"}).encode()
            return Reply(308, **({"range": f"bytes=0-{self.offset - 1}"} if self.offset else {})), b""
        self.events.append("media")
        self.payload += body
        self.offset += len(body)
        self.complete = self.offset == 10
        if self.expire_after_response:
            self.journal.active = False
        if self.break_at == self.offset:
            self.break_at = None
            raise ConnectionError("lost acknowledgement; https://upload.test/session-1")
        if self.complete:
            return Reply(201), json.dumps({"id": "video-1"}).encode()
        return Reply(308, range=f"bytes=0-{self.offset - 1}"), b""


class FakeRequest:
    """The relevant google HttpRequest protocol, including its probe-on-resume."""
    def __init__(self, http, media):
        self.http = http
        self.media = media
        self.uri = "https://youtube.test/insert"
        self.resumable_uri = None
        self.resumable_progress = 0
        self._in_error_state = False

    def process(self, response, content):
        if response.status in {200, 201}:
            self._in_error_state = False
            return None, json.loads(content)
        if response.status == 308:
            self._in_error_state = False
            self.resumable_progress = int(response.get("range", "0--1").split("-")[-1]) + 1 if response.get("range") else 0
            return SimpleNamespace(), None
        raise RuntimeError("server failure")

    def next_chunk(self, num_retries=0):
        assert num_retries == 0
        if self.resumable_uri is None:
            response, _ = self.http.request(self.uri, method="POST", body="metadata", headers={})
            self.resumable_uri = response["location"]
        elif self._in_error_state:
            response, content = self.http.request(self.resumable_uri, method="PUT", headers={
                "Content-Range": f"bytes */{self.media.size()}", "Content-Length": "0"})
            status, result = self.process(response, content)
            if result:
                return status, result
        data = self.media.path.read_bytes()[self.resumable_progress:self.resumable_progress + 4]
        response, content = self.http.request(self.resumable_uri, method="PUT", body=data, headers={
            "Content-Range": f"bytes {self.resumable_progress}-{self.resumable_progress + len(data) - 1}/{self.media.size()}"})
        return self.process(response, content)


class Executable:
    def __init__(self, fn):
        self.fn = fn

    def execute(self, num_retries=0):
        assert num_retries == 0
        return self.fn()


class Service:
    def __init__(self, journal):
        self.transport = FakeTransport(journal)
        self._http = self.transport
        self.authenticated_channels = ["channel-1"]
        self.channel_reads = 0
        self._boyd_existing_scopes = frozenset({"https://www.googleapis.com/auth/youtube.force-ssl"})
        self.insert_builds = 0
        self.reads = 0
        self.updates = []
        self.remote = {"id": "video-1", "snippet": {"channelId": "channel-1"}, "status": {
            "privacyStatus": "private", "uploadStatus": "processed", "license": "youtube",
            "embeddable": False, "publicStatsViewable": False, "containsSyntheticMedia": True,
            "selfDeclaredMadeForKids": False}}
        self.lost_update_ack = False
        self.ignore_update = False
        self.missing = False

    def videos(self):
        return self

    def channels(self):
        return self

    def insert(self, **kwargs):
        self.insert_builds += 1
        assert kwargs["body"]["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
        return FakeRequest(self.transport, kwargs["media_body"])

    def list(self, part, id=None, mine=None):
        if mine:
            assert part == "id"
            def channels():
                self.channel_reads += 1
                return {"items": [{"id": channel} for channel in self.authenticated_channels]}
            return Executable(channels)
        assert part == "status,snippet"
        def read():
            self.reads += 1
            return {"items": [] if self.missing else [copy.deepcopy(self.remote)]}
        return Executable(read)

    def update(self, part, body):
        assert part == "status"
        def update():
            self.updates.append(copy.deepcopy(body))
            if not self.ignore_update:
                self.remote["status"].update(body["status"])
            if self.lost_update_ack:
                raise ConnectionError("lost update acknowledgement")
            return copy.deepcopy(self.remote)
        return Executable(update)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"0123456789")
    journal = Journal()
    service = Service(journal)
    config = Config({"publish": {"youtube": {"enabled": True, "api_audited": True, "channel_id": "channel-1"}},
                     "packaging": {"longform": {"tags": ["court"]}}})
    def factory():
        publisher = publish.YouTubePublisher(config, journal=journal, allow_interactive_auth=False)
        monkeypatch.setattr(publisher, "_service", lambda **kw: service)
        monkeypatch.setattr(publisher, "_media_upload", FakeMedia)
        return publisher
    return video, journal, service, config, factory


def upload(factory, video, **kwargs):
    return factory().upload_private(video, "Approved title", "Approved description", upload_key="asset-1", **kwargs)


def test_session_precedes_media_and_remote_id_precedes_return(setup):
    video, journal, service, _, factory = setup
    result = upload(factory, video)
    assert result.remote_id == "video-1" and result.privacy == "private"
    assert [row["phase"] for row in journal.events] == ["intent", "session", "session", "session", "uploaded"]
    assert journal.rows["asset-1"]["remote_id"] == result.remote_id
    assert service.transport.payload == video.read_bytes()
    assert service.transport.timeout == 60
    assert journal.lease_checks > len(service.transport.events) * 2


def test_stale_lease_stops_before_first_media_request(setup, monkeypatch):
    video, journal, service, _, factory = setup
    original = journal.save_upload
    def expire_after_session(key, state):
        original(key, state)
        if state["phase"] == "session":
            journal.active = False
    monkeypatch.setattr(journal, "save_upload", expire_after_session)
    with pytest.raises(publish.UploadRetryRequired):
        upload(factory, video)
    assert service.transport.events == ["init"]
    assert service.transport.payload == b""


def test_lease_lost_during_http_cannot_write_ack_or_send_next_chunk(setup):
    video, journal, service, _, factory = setup
    service.transport.expire_after_response = True
    with pytest.raises(publish.UploadRetryRequired):
        upload(factory, video)
    assert service.transport.events == ["init", "media"]
    assert journal.rows["asset-1"]["bytes_acked"] == 0
    assert journal.rows["asset-1"]["phase"] == "session"
    journal.active = True  # A new lease owner can reconcile the durable session.
    service.transport.expire_after_response = False
    assert upload(factory, video).remote_id == "video-1"
    assert service.transport.initializations == 1
    assert service.transport.payload == video.read_bytes()


def test_authenticated_channel_reader_and_ambiguous_login_hold(setup):
    _, _, service, _, factory = setup
    assert factory().get_authenticated_channel_id() == "channel-1"
    for channels in ([], ["channel-1", "other"]):
        service.authenticated_channels = channels
        with pytest.raises(publish.UploadHold, match="missing or ambiguous"):
            factory().get_authenticated_channel_id()


def test_wrong_authenticated_channel_blocks_upload_before_intent(setup):
    video, journal, service, _, factory = setup
    service.authenticated_channels = ["wrong-channel"]
    with pytest.raises(publish.UploadHold, match="approved destination"):
        upload(factory, video)
    assert not journal.rows and service.insert_builds == 0


@pytest.mark.parametrize("mismatch", ["login", "video"])
def test_wrong_channel_cannot_schedule_existing_video(setup, mismatch):
    _, _, service, _, factory = setup
    if mismatch == "login":
        service.authenticated_channels = ["wrong-channel"]
    else:
        service.remote["snippet"]["channelId"] = "wrong-channel"
    with pytest.raises(publish.UploadHold, match="channel"):
        factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert not service.updates


def test_backend_lease_guard_fences_schedule_save(setup):
    _, _, service, _, factory = setup
    publisher = factory()
    def active():
        if service.reads:
            raise RuntimeError("lease expired during remote preflight")
    publisher.lease_guard = active
    with pytest.raises(RuntimeError, match="lease expired"):
        publisher.schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert not service.updates


def test_http_timeout_bounds_existing_authorized_transport_and_cached_socket():
    limits = []
    socket = SimpleNamespace(settimeout=lambda value: limits.append(value))
    connection = SimpleNamespace(timeout=None, sock=socket)
    http = SimpleNamespace(timeout=None, connections={"host": connection})
    class Authorized:
        def __init__(self, transport):
            self.http = transport
        def __getattr__(self, name):
            return getattr(self.http, name)
    authorized = Authorized(http)
    publish._bound_http_timeout(authorized)
    assert http.timeout == connection.timeout == 60 and limits == [60]
    assert "timeout" not in authorized.__dict__
    with pytest.raises(RuntimeError, match="bounded HTTP timeout"):
        publish._bound_http_timeout(object())


def test_lease_http_fences_the_actual_transport_before_and_after():
    state = {"active": True, "calls": 0}
    def guard():
        if not state["active"]:
            raise RuntimeError("stale transport owner")
    def request(*args, **kwargs):
        state["calls"] += 1
        state["active"] = False
        return "response"
    wrapped = publish._LeaseHttp(SimpleNamespace(request=request), guard)
    with pytest.raises(RuntimeError, match="stale transport owner"):
        wrapped.request("existing-session")
    assert state["calls"] == 1
    with pytest.raises(RuntimeError, match="stale transport owner"):
        wrapped.request("existing-session")
    assert state["calls"] == 1


@pytest.mark.parametrize("break_at", [4, 10])
def test_restart_queries_session_after_partial_or_final_lost_ack(setup, break_at):
    video, journal, service, _, factory = setup
    service.transport.break_at = break_at
    with pytest.raises(publish.UploadRetryRequired) as error:
        upload(factory, video)
    assert "https://" not in str(error.value)
    split = len(service.transport.events)
    result = upload(factory, video)
    assert result.remote_id == "video-1"
    assert service.transport.events[split] == "probe"
    assert service.transport.initializations == 1
    assert service.transport.payload == video.read_bytes()


def test_crash_before_final_id_journal_commit_recovers_from_server(setup):
    video, journal, service, _, factory = setup
    journal.fail_phase, journal.failure = "uploaded", KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        upload(factory, video)
    assert "remote_id" not in journal.rows["asset-1"]
    assert service.transport.complete
    assert upload(factory, video).remote_id == "video-1"
    assert service.transport.initializations == 1
    assert service.transport.events[-1] == "probe"


def test_failed_session_journal_commit_prevents_first_media_byte(setup):
    video, journal, service, _, factory = setup
    journal.fail_phase, journal.failure = "session", KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        upload(factory, video)
    assert service.transport.events == ["init"]
    assert journal.rows["asset-1"]["phase"] == "intent"
    with pytest.raises(publish.UploadHold):
        upload(factory, video)
    assert service.transport.initializations == 1


def test_expired_unknown_session_is_held_and_never_reinserted(setup):
    video, journal, service, _, factory = setup
    service.transport.break_at = 4
    with pytest.raises(publish.UploadRetryRequired):
        upload(factory, video)
    service.transport.expired = True
    with pytest.raises(publish.UploadHold, match="expired"):
        upload(factory, video)
    assert journal.rows["asset-1"]["phase"] == "hold"
    calls = len(service.transport.events)
    with pytest.raises(publish.UploadHold):
        upload(factory, video)
    assert len(service.transport.events) == calls
    assert service.transport.initializations == 1


@pytest.mark.parametrize("change", ["bytes", "title"])
def test_same_key_changed_artifact_or_metadata_is_refused(setup, change):
    video, journal, service, _, factory = setup
    upload(factory, video)
    if change == "bytes":
        video.write_bytes(b"abcdefghij")
        action = lambda: upload(factory, video)
    else:
        action = lambda: factory().upload_private(video, "Other title", "Approved description", upload_key="asset-1")
    with pytest.raises(publish.UploadHold, match="different"):
        action()
    assert service.insert_builds == 1


def test_known_remote_id_is_reconciled_without_insert(setup):
    video, journal, service, config, factory = setup
    upload(factory, video)
    config._data["publish"]["youtube"]["api_audited"] = False
    assert upload(factory, video).remote_id == "video-1"
    assert service.insert_builds == 1 and service.reads == 1
    service.missing = True
    with pytest.raises(publish.UploadHold, match="Known video"):
        upload(factory, video)
    assert service.insert_builds == 1


def test_new_upload_still_requires_configured_gate(setup):
    video, journal, service, config, factory = setup
    config._data["publish"]["youtube"]["api_audited"] = False
    with pytest.raises(RuntimeError, match="eligibility gate"):
        upload(factory, video)
    assert not journal.rows and service.insert_builds == 0


def test_local_media_setup_failure_is_safe_to_retry_without_uncertain_intent(setup, monkeypatch):
    video, journal, service, _, factory = setup
    publisher = factory()
    def unavailable(path):
        raise ImportError("missing optional upload dependency")
    monkeypatch.setattr(publisher, "_media_upload", unavailable)
    with pytest.raises(ImportError):
        publisher.upload_private(video, "Approved title", "Approved description", upload_key="asset-1")
    assert not journal.rows and service.transport.initializations == 0
    assert upload(factory, video).remote_id == "video-1"


def test_unjournaled_upload_is_refused_before_transport(setup):
    video, _, service, config, _ = setup
    publisher = publish.YouTubePublisher(config)
    with pytest.raises(ValueError, match="durable journal"):
        publisher.upload_private(video, "title", "description", upload_key="asset-1")
    assert service.insert_builds == 0


def test_release_does_not_start_interactive_oauth(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "TOKEN_PATH", tmp_path / "absent-token.json")
    publisher = publish.YouTubePublisher(Config({}), allow_interactive_auth=False)
    with pytest.raises(RuntimeError, match="never starts a new OAuth flow"):
        publisher._service()


@pytest.mark.parametrize("actual_grants", [None, ["https://www.googleapis.com/auth/youtube.upload"]])
def test_cached_scope_metadata_survives_refresh_without_any_scope_request(tmp_path, monkeypatch, actual_grants):
    stored = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl"]
    token = tmp_path / "cached-token.json"
    token.write_text(json.dumps({"scopes": stored}), encoding="utf-8")
    monkeypatch.setattr(publish, "TOKEN_PATH", token)
    modules = {}
    for name in ("google", "google.auth", "google.auth.transport", "google.auth.transport.requests",
                 "google.oauth2", "google.oauth2.credentials", "google_auth_oauthlib",
                 "google_auth_oauthlib.flow", "googleapiclient", "googleapiclient.discovery"):
        module = types.ModuleType(name)
        module.__path__ = []
        modules[name] = module
        monkeypatch.setitem(sys.modules, name, module)
    calls = []
    class Credentials:
        valid, expired, refresh_token = False, True, "fixture-only"
        granted_scopes = None
        @classmethod
        def from_authorized_user_file(cls, *args, **kwargs):
            calls.append((args, kwargs))
            credentials = cls()
            credentials.scopes = json.loads(Path(args[0]).read_text(encoding="utf-8"))["scopes"]
            return credentials
        def refresh(self, request):
            self.valid = True
            self.granted_scopes = actual_grants
        def to_json(self):
            return json.dumps({"scopes": self.scopes})
    modules["google.auth.transport.requests"].Request = type("Request", (), {})
    modules["google.oauth2.credentials"].Credentials = Credentials
    modules["google_auth_oauthlib.flow"].InstalledAppFlow = SimpleNamespace(
        from_client_secrets_file=lambda *a, **kw: pytest.fail("new OAuth flow requested"))
    service = SimpleNamespace()
    modules["googleapiclient.discovery"].build = lambda *a, **kw: service
    publisher = publish.YouTubePublisher(Config({}), allow_interactive_auth=False)
    assert publisher._service() is service
    assert calls == [((str(token),), {})]
    assert json.loads(token.read_text(encoding="utf-8"))["scopes"] == stored
    assert service._boyd_existing_scopes == frozenset(stored if actual_grants is None else actual_grants)


@pytest.mark.parametrize("scopes", [[], ["https://www.googleapis.com/auth/youtube.upload"]])
def test_missing_existing_schedule_capability_gives_actionable_error_without_api_call(setup, scopes):
    _, _, service, _, factory = setup
    service._boyd_existing_scopes = frozenset(scopes)
    with pytest.raises(publish.ScheduleCapabilityError, match="No extra permissions were requested"):
        factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert service.channel_reads == service.reads == 0 and not service.updates


def test_schedule_existing_preserves_status_and_verifies_fresh_read(setup):
    _, _, service, config, factory = setup
    config._data["publish"]["youtube"]["api_audited"] = False
    result = factory().schedule_existing("video-1", "2026-10-15T10:00:00-05:00", never_published=True, now=NOW)
    assert result["verified"] and result["publish_at"] == SLOT
    assert service.reads == 2
    assert service.updates == [{"id": "video-1", "status": {
        "privacyStatus": "private", "publishAt": SLOT, "license": "youtube", "embeddable": False,
        "publicStatsViewable": False, "containsSyntheticMedia": True, "selfDeclaredMadeForKids": False}}]
    assert "uploadStatus" not in service.updates[0]["status"]
    assert "relatedVideoId" not in service.updates[0]["status"]


@pytest.mark.parametrize("when", ["2026-10-14T11:59:59Z", "2026-10-14T12:00:00Z", "2026-10-15T10:00:00"])
def test_past_or_naive_schedule_refused_before_network(setup, when):
    _, _, service, _, factory = setup
    with pytest.raises(ValueError):
        factory().schedule_existing("video-1", when, never_published=True, now=NOW)
    assert service.reads == 0 and not service.updates


def test_never_published_must_be_explicit_and_public_cannot_be_rescheduled(setup):
    _, _, service, _, factory = setup
    with pytest.raises(ValueError, match="never-published"):
        factory().schedule_existing("video-1", SLOT, never_published=False, now=NOW)
    assert service.reads == 0
    service.remote["status"]["privacyStatus"] = "public"
    with pytest.raises(ValueError, match="private"):
        factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert not service.updates


def test_schedule_time_is_rechecked_after_slow_remote_preflight(setup, monkeypatch):
    _, _, service, _, factory = setup
    ticks = iter([NOW, dt.datetime(2026, 10, 15, 15, 0, 1, tzinfo=dt.timezone.utc)])
    monkeypatch.setattr(publish, "_utc_now", lambda: next(ticks))
    with pytest.raises(ValueError, match="passed during preflight"):
        factory().schedule_existing("video-1", SLOT, never_published=True)
    assert service.reads == 1 and not service.updates


def test_already_scheduled_is_idempotent(setup):
    _, _, service, _, factory = setup
    service.remote["status"]["publishAt"] = SLOT
    assert factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)["verified"]
    assert not service.updates


def test_lost_schedule_ack_is_reconciled_by_id(setup):
    _, _, service, _, factory = setup
    service.lost_update_ack = True
    assert factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)["verified"]
    assert len(service.updates) == 1


def test_schedule_update_success_with_wrong_readback_is_not_success(setup):
    _, _, service, _, factory = setup
    service.ignore_update = True
    with pytest.raises(publish.ScheduleVerificationError):
        factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert len(service.updates) == 1


def test_lost_schedule_ack_and_wrong_readback_requires_reconciliation(setup):
    _, _, service, _, factory = setup
    service.lost_update_ack = service.ignore_update = True
    with pytest.raises(publish.ScheduleVerificationError, match="uncertain"):
        factory().schedule_existing("video-1", SLOT, never_published=True, now=NOW)
    assert len(service.updates) == 1


def _auth_fixture(tmp_path, monkeypatch, *, cached=None, granted=None, channel=None, token_scope=None):
    """Entire consent flow and channel lookup are offline fakes."""
    scope = "https://www.googleapis.com/auth/youtube.force-ssl"
    token = tmp_path / "token.json"
    old = json.dumps({"scopes": cached, "marker": "existing"})
    if cached is not None:
        token.write_text(old, encoding="utf-8")
    client = tmp_path / "client.json"
    client.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(publish, "TOKEN_PATH", token)
    monkeypatch.setattr(publish, "CLIENT_SECRET_PATH", client)
    events = []
    modules = {}
    for name in ("google", "google.auth", "google.auth.transport", "google.auth.transport.requests",
                 "google.oauth2", "google.oauth2.credentials", "google_auth_oauthlib",
                 "google_auth_oauthlib.flow", "googleapiclient", "googleapiclient.discovery"):
        module = types.ModuleType(name)
        module.__path__ = []
        modules[name] = module
        monkeypatch.setitem(sys.modules, name, module)
    class Credentials:
        valid, expired, refresh_token = True, False, "fixture"
        def __init__(self, scopes, actual=None):
            self.scopes, self.granted_scopes = scopes, actual
        @classmethod
        def from_authorized_user_file(cls, *args, **kwargs):
            assert args == (str(token),) and not kwargs
            events.append("load")
            return cls(cached)
        def to_json(self):
            return json.dumps({"scopes": list(self.granted_scopes or self.scopes), "marker": "new"})
    class Flow:
        oauth2session = SimpleNamespace(token={"scope": token_scope} if token_scope else {})
        @classmethod
        def from_client_secrets_file(cls, path, scopes):
            events.append(("flow", path, scopes))
            return cls()
        def run_local_server(self, **kwargs):
            events.append(("consent", kwargs))
            return Credentials([scope], granted)
    service = Service(Journal())
    service.authenticated_channels = [channel or publish.TTT_CHANNEL_ID]
    modules["google.oauth2.credentials"].Credentials = Credentials
    modules["google.auth.transport.requests"].Request = type("Request", (), {})
    modules["google_auth_oauthlib.flow"].InstalledAppFlow = Flow
    modules["googleapiclient.discovery"].build = lambda *a, **kw: service
    return publish.YouTubePublisher(Config({})), token, old, events, service


def test_authorize_default_blocks_before_service_or_oauth(monkeypatch):
    publisher = publish.YouTubePublisher(Config({}))
    monkeypatch.setattr(publisher, "_service", lambda **kw: pytest.fail("service called"))
    with pytest.raises(RuntimeError, match="confirmation required"):
        publisher.authorize()


def test_confirmed_authorize_requests_only_management_scope_and_returns_verified_identity(tmp_path, monkeypatch):
    scope = "https://www.googleapis.com/auth/youtube.force-ssl"
    publisher, token, _, events, service = _auth_fixture(tmp_path, monkeypatch, granted=[scope])
    assert publisher.authorize(allow_new_grant=True) == {"channel_id": publish.TTT_CHANNEL_ID, "scopes": [scope]}
    assert [e[2] for e in events if isinstance(e, tuple) and e[0] == "flow"] == [[scope]]
    assert ("consent", {"port": 0, "access_type": "offline", "prompt": "consent",
                         "authorization_prompt_message": ""}) in events
    assert json.loads(token.read_text(encoding="utf-8"))["marker"] == "new"
    assert service.channel_reads == 1 and service._http.timeout == 60


def test_confirmed_authorize_reconsents_for_valid_upload_only_token(tmp_path, monkeypatch):
    scope = "https://www.googleapis.com/auth/youtube.force-ssl"
    publisher, _, _, events, _ = _auth_fixture(tmp_path, monkeypatch,
        cached=["https://www.googleapis.com/auth/youtube.upload"], granted=[scope])
    publisher.authorize(allow_new_grant=True)
    assert len([e for e in events if isinstance(e, tuple) and e[0] == "flow"]) == 1


@pytest.mark.parametrize("granted", [None, ["https://www.googleapis.com/auth/youtube.upload"]])
def test_unverified_or_partial_new_grant_preserves_existing_token(tmp_path, monkeypatch, granted):
    publisher, token, old, _, service = _auth_fixture(tmp_path, monkeypatch,
        cached=["https://www.googleapis.com/auth/youtube.upload"], granted=granted)
    with pytest.raises(publish.ScheduleCapabilityError, match="not verified"):
        publisher.authorize(allow_new_grant=True)
    assert token.read_text(encoding="utf-8") == old
    assert service.channel_reads == 0


def test_new_grant_wrong_channel_preserves_existing_token(tmp_path, monkeypatch):
    publisher, token, old, _, _ = _auth_fixture(tmp_path, monkeypatch,
        cached=["https://www.googleapis.com/auth/youtube.upload"],
        granted=["https://www.googleapis.com/auth/youtube.force-ssl"], channel="wrong-channel")
    with pytest.raises(publish.UploadHold, match="differs"):
        publisher.authorize(allow_new_grant=True)
    assert token.read_text(encoding="utf-8") == old


def test_sufficient_valid_cached_token_is_verified_without_new_consent(tmp_path, monkeypatch):
    scope = "https://www.googleapis.com/auth/youtube.force-ssl"
    publisher, token, old, events, service = _auth_fixture(tmp_path, monkeypatch, cached=[scope])
    assert publisher.authorize(allow_new_grant=True)["scopes"] == [scope]
    assert events == ["load"] and service.channel_reads == 1
    assert token.read_text(encoding="utf-8") == old


def test_new_grant_can_verify_actual_oauth_token_scope(tmp_path, monkeypatch):
    scope = "https://www.googleapis.com/auth/youtube.force-ssl"
    publisher, token, _, _, _ = _auth_fixture(tmp_path, monkeypatch, token_scope=scope)
    assert publisher.authorize(allow_new_grant=True)["scopes"] == [scope]
    assert token.exists()
