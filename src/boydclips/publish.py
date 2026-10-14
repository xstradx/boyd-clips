"""Stage 4 — publication.

The funnel constrains the order: the long-form must publish first so its URL
exists before the short's description is written. `publish_pair` enforces that;
nothing else should call the platform adapters directly.
"""

from __future__ import annotations

import os
import datetime as dt
import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from .config import Config
from . import readiness, upload_packaging
from .state import Store

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
TOKEN_PATH = Path(__file__).resolve().parents[2] / "config" / "youtube_token.json"
CLIENT_SECRET_PATH = Path(__file__).resolve().parents[2] / "config" / "youtube_client_secret.json"
TTT_CHANNEL_ID = "UCT5Fde6OzBSFRmxw5mPn2CA"
SCHEDULE_SCOPES = frozenset("https://www.googleapis.com/auth/" + name
                            for name in ("youtube", "youtube.force-ssl", "youtubepartner"))


@dataclass
class PublishResult:
    platform: str
    remote_id: str
    url: str
    privacy: str


class Publisher(Protocol):
    name: str

    def publish(
        self, video: Path, title: str, description: str, privacy: str, **kw: Any
    ) -> PublishResult: ...


class UploadJournal(Protocol):
    """Atomic, durable state replacement; caller holds the exclusive queue lease."""

    def get_upload(self, upload_key: str) -> dict[str, Any] | None: ...

    def save_upload(self, upload_key: str, state: dict[str, Any]) -> None: ...


class UploadHold(RuntimeError):
    """Manual reconciliation is required; never create a replacement upload."""


class UploadRetryRequired(RuntimeError):
    """Retry only by reconciling the same journal/session, with queue backoff."""


class ScheduleVerificationError(RuntimeError):
    """A schedule mutation has no independently verified remote receipt."""


class ScheduleCapabilityError(RuntimeError):
    """Existing authorization does not permit videos.update; no grant is requested."""


def _utc_time(value: str | dt.datetime) -> dt.datetime:
    if isinstance(value, str):
        value = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, dt.datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    return value.astimezone(dt.timezone.utc)


def _utc_text(value: dt.datetime) -> str:
    return _utc_time(value).isoformat().replace("+00:00", "Z")


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _bound_http_timeout(transport: Any) -> None:
    """Bound the existing authenticated transport, including cached sockets."""
    seen = set()
    node = transport
    while node is not None and id(node) not in seen:
        seen.add(id(node))
        # AuthorizedHttp and our lease wrapper delegate attribute reads. Setting
        # a delegated attribute would only shadow it on the wrapper, leaving the
        # actual socket transport unbounded. Find the node that owns timeout.
        owns_timeout = "timeout" in getattr(node, "__dict__", {}) or any(
            "timeout" in cls.__dict__ for cls in type(node).__mro__)
        if owns_timeout:
            prior = node.timeout
            timeout = min(float(prior), 60.0) if isinstance(prior, (int, float)) and prior > 0 and math.isfinite(prior) else 60.0
            node.timeout = timeout
            for connection in (getattr(node, "connections", None) or {}).values():
                if hasattr(connection, "timeout"):
                    connection.timeout = timeout
                sock = getattr(connection, "sock", None)
                if sock is not None:
                    sock.settimeout(timeout)
            return
        node = getattr(node, "http", None) or getattr(node, "_http", None)
    raise RuntimeError("Release transport needs a bounded HTTP timeout before platform access")


class _LeaseHttp:
    def __init__(self, transport: Any, guard: Callable[[], None]):
        self._http, self.guard = transport, guard

    def __getattr__(self, name: str) -> Any:
        return getattr(self._http, name)

    def request(self, *args: Any, **kwargs: Any) -> Any:
        self.guard()
        response = self._http.request(*args, **kwargs)
        self.guard()
        return response


# ---------------------------------------------------------------------- YouTube


class YouTubePublisher:
    name = "youtube"

    def __init__(self, cfg: Config, *, journal: UploadJournal | None = None,
                 allow_interactive_auth: bool = False, expected_channel_id: str | None = None):
        self.cfg = cfg
        self.journal = journal
        self.allow_interactive_auth = allow_interactive_auth
        self.expected_channel_id = expected_channel_id or cfg.get("publish.youtube.channel_id") or TTT_CHANNEL_ID
        self.lease_guard: Callable[[], None] | None = None

    def _bounded_service(self) -> Any:
        self._check_lease()
        service = self._service()
        transport = service._http
        while isinstance(transport, _LeaseHttp):
            transport = transport._http
        _bound_http_timeout(transport)
        service._http = _LeaseHttp(transport, self.lease_guard) if self.lease_guard is not None else transport
        self._check_lease()
        return service

    def _check_lease(self) -> None:
        if self.lease_guard is not None:
            self.lease_guard()

    def _execute(self, request: Any) -> Any:
        self._check_lease()
        response = request.execute(num_retries=0)
        self._check_lease()
        return response

    def get_authenticated_channel_id(self, *, _service: Any = None) -> str:
        service = _service if _service is not None else self._bounded_service()
        response = self._execute(service.channels().list(part="id", mine=True))
        channels = response.get("items") or []
        if len(channels) != 1 or not isinstance(channels[0].get("id"), str) or not channels[0]["id"]:
            raise UploadHold("Authenticated YouTube channel is missing or ambiguous")
        return channels[0]["id"]

    def _require_channel(self, service: Any) -> None:
        if self.get_authenticated_channel_id(_service=service) != self.expected_channel_id:
            raise UploadHold("Authenticated YouTube channel differs from the approved destination")

    def _service(self, *, allow_interactive_auth: bool | None = None) -> Any:
        interactive = self.allow_interactive_auth if allow_interactive_auth is None else allow_interactive_auth
        if not TOKEN_PATH.exists() and not interactive:
            raise RuntimeError("Existing YouTube credentials are required; release never starts a new OAuth flow")
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise RuntimeError(
                "YouTube publishing needs the Google client libraries:\n"
                "  pip install google-api-python-client google-auth-oauthlib"
            ) from exc

        creds = None
        if TOKEN_PATH.exists():
            # Passing upload-only scopes here would override broader grants already
            # recorded in the token and narrow them on refresh. Request no scopes.
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH))

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                raise RuntimeError("Existing YouTube credentials cannot be refreshed; explicit confirmed setup is required")
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

        service = build("youtube", "v3", credentials=creds, cache_discovery=False)
        scopes = getattr(creds, "granted_scopes", None)
        if scopes is None:
            scopes = getattr(creds, "scopes", None)
        service._boyd_existing_scopes = frozenset(scopes.split() if isinstance(scopes, str) else scopes or ())
        return service

    def authorize(self, *, allow_new_grant: bool = False) -> dict[str, Any]:
        """Explicit setup only; verify scope and channel before replacing a token."""
        if allow_new_grant is not True:
            raise RuntimeError("YouTube access confirmation required: this setup requests youtube.force-ssl; "
                               "confirm YouTube access explicitly before any login or grant")
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        def scopes_of(credentials: Any) -> frozenset[str]:
            values = getattr(credentials, "granted_scopes", None)
            if values is None:
                values = getattr(credentials, "scopes", None)
            return frozenset(values.split() if isinstance(values, str) else values or ())

        required = YOUTUBE_SCOPES[0]
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH)) if TOKEN_PATH.exists() else None
        changed = False
        if creds and required in scopes_of(creds) and not creds.valid and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            changed = True
        if not creds or not creds.valid or required not in scopes_of(creds):
            if not CLIENT_SECRET_PATH.exists():
                raise RuntimeError(f"Missing {CLIENT_SECRET_PATH.name}; provide the desktop client file before confirmed setup")
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), list(YOUTUBE_SCOPES))
            creds = flow.run_local_server(port=0, access_type="offline", prompt="consent",
                                          authorization_prompt_message="")
            changed = True
            granted = getattr(creds, "granted_scopes", None)
            if granted is None:
                granted = (getattr(getattr(flow, "oauth2session", None), "token", None) or {}).get("scope")
            verified_scopes = frozenset(granted.split() if isinstance(granted, str) else granted or ())
        else:
            verified_scopes = scopes_of(creds)
        if required not in verified_scopes:
            raise ScheduleCapabilityError("The required YouTube access was not verified as granted; existing token preserved")
        service = build("youtube", "v3", credentials=creds, cache_discovery=False)
        _bound_http_timeout(service._http)
        service._boyd_existing_scopes = verified_scopes
        channel_id = self.get_authenticated_channel_id(_service=service)
        if channel_id != self.expected_channel_id:
            raise UploadHold("Authorized channel differs from Texas Trial Tracker; existing token preserved")
        if changed:
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        return {"channel_id": channel_id, "scopes": sorted(verified_scopes)}

    def test_and_compare(self, remote_id: str, variants: list[dict]) -> dict:
        # Verified against the current public v3 discovery document. thumbnails.set
        # sets one image; the API exposes no native matched title/thumbnail experiment.
        # Studio uploads follow UPLOAD.txt and check the channel's actual test UI.
        return {"status": "unavailable", "video_id": remote_id,
                "reason": "YouTube Data API has no native title/thumbnail Test & Compare endpoint."}

    def set_thumbnail(self, remote_id: str, path: Path) -> None:
        from googleapiclient.http import MediaFileUpload
        service = self._bounded_service()
        self._require_channel(service)
        self.get_video_status(remote_id, expected_channel_id=self.expected_channel_id, _service=service)
        self._execute(service.thumbnails().set(
            videoId=remote_id, media_body=MediaFileUpload(str(path), mimetype=(
                "image/png" if path.suffix.lower() == ".png" else "image/jpeg")),
        ))

    def publish(
        self, video: Path, title: str, description: str, privacy: str, **kw: Any
    ) -> PublishResult:
        # Legacy pair callers still use the checked title/thumbnail contract.
        pairs = kw.get("pairs") or {}
        selected_label = kw.get("selected_label")
        if not pairs or selected_label not in pairs or title != pairs[selected_label]["title"]:
            raise ValueError("upload title must match the selected packaging pair")
        result = self._upload(video, title, description, privacy, upload_key=kw.get("upload_key", ""),
                              journal=kw.get("journal"), tags=kw.get("tags"))
        self._thumbnail_error = None
        thumb = kw.get("thumbnail")
        if thumb and Path(thumb).is_file():
            try:
                self.set_thumbnail(result.remote_id, Path(thumb))
            except Exception as exc:
                # The remote ID is already durable. A retry reuses it.
                self._thumbnail_error = str(exc)
        return result

    def get_video_status(self, remote_id: str, *, expected_channel_id: str | None = None,
                         _service: Any = None) -> dict[str, Any]:
        """Read one known video; a missing ID never authorizes another upload."""
        service = _service if _service is not None else self._bounded_service()
        response = self._execute(service.videos().list(part="status,snippet", id=remote_id))
        items = response.get("items") or []
        if len(items) != 1 or items[0].get("id") != remote_id or not isinstance(items[0].get("status"), dict):
            raise UploadHold("Known video could not be reconciled; retain its ID for manual review")
        if expected_channel_id and (items[0].get("snippet") or {}).get("channelId") != expected_channel_id:
            raise UploadHold("Remote video belongs to a different or unverified YouTube channel")
        return items[0]

    def verify_schedule(self, remote_id: str, publish_at: str | dt.datetime, *, _service: Any = None) -> dict[str, Any]:
        """An update response is not a receipt: independently read the saved status."""
        target = _utc_time(publish_at)
        remote = self.get_video_status(remote_id, expected_channel_id=self.expected_channel_id, _service=_service)
        status = remote["status"]
        try:
            matches = _utc_time(status.get("publishAt", "")) == target
        except (ValueError, TypeError):
            matches = False
        if (status.get("privacyStatus") != "private" or not matches
                or status.get("uploadStatus") in {"failed", "rejected", "deleted"}):
            raise ScheduleVerificationError("Remote privacy or publishAt did not match the approved schedule")
        return {"video_id": remote_id, "status": "scheduled", "privacy": "private",
                "publish_at": _utc_text(target), "verified": True,
                "observed_at": _utc_text(dt.datetime.now(dt.timezone.utc))}

    def schedule_existing(self, remote_id: str, publish_at: str | dt.datetime, *,
                          never_published: bool, now: dt.datetime | None = None) -> dict[str, Any]:
        """Schedule a known, eligible private upload. The queue owns approval/history.

        The API does not establish never-published history from a private status.
        The caller must supply that separately verified eligibility explicitly.
        Native Related video and Test & Compare remain Studio operations.
        """
        target = _utc_time(publish_at)
        if target <= _utc_time(now or _utc_now()):
            raise ValueError("publishAt must be in the future; a past time can publish immediately")
        if never_published is not True:
            raise ValueError("Scheduling requires verified never-published eligibility")
        service = self._bounded_service()
        if not SCHEDULE_SCOPES.intersection(getattr(service, "_boyd_existing_scopes", ())):
            raise ScheduleCapabilityError(
                "Existing YouTube credentials cannot schedule videos: videos.update requires an already granted "
                "youtube, youtube.force-ssl or youtubepartner scope. No extra permissions were requested; "
                "use Studio or explicitly configure suitable authorization.")
        self._require_channel(service)
        remote = self.get_video_status(remote_id, expected_channel_id=self.expected_channel_id, _service=service)
        status = remote["status"]
        if status.get("privacyStatus") != "private":
            raise ValueError("Only an eligible existing private video can be scheduled")
        if status.get("uploadStatus") in {"failed", "rejected", "deleted"}:
            raise ValueError("The remote upload is not eligible for scheduling")
        if status.get("publishAt"):
            try:
                if _utc_time(status["publishAt"]) == target:
                    return self.verify_schedule(remote_id, target, _service=service)
            except (ValueError, TypeError):
                pass
        # Preserve existing writable status fields: partial updates delete omitted
        # properties in the selected part. Never send read-only status fields.
        writable = {"embeddable", "license", "publicStatsViewable", "containsSyntheticMedia"}
        updated = {key: value for key, value in status.items() if key in writable}
        updated.update(privacyStatus="private", publishAt=_utc_text(target), selfDeclaredMadeForKids=False)
        if target <= _utc_time(now or _utc_now()):
            raise ValueError("publishAt passed during preflight; refusing a possible immediate publication")
        try:
            self._execute(service.videos().update(part="status", body={"id": remote_id, "status": updated}))
        except Exception:
            # A lost acknowledgement may follow a successful save. Read the same
            # video, never retry blindly or insert a replacement.
            try:
                return self.verify_schedule(remote_id, target, _service=service)
            except Exception:
                raise ScheduleVerificationError("Schedule save was uncertain; reconcile the same video ID") from None
        return self.verify_schedule(remote_id, target, _service=service)

    def _media_upload(self, video: Path) -> Any:
        from googleapiclient.http import MediaFileUpload
        return MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True)

    def upload_private(self, video: Path, title: str, description: str, *, upload_key: str,
                       journal: UploadJournal | None = None, tags: list[str] | None = None) -> PublishResult:
        """Upload an approved queue asset privately; caller owns release approval.

        A durable journal and an exclusive queue lease are required. The journal
        contains an opaque session URI and must stay in the local private state,
        never logs, reports or a public repository. This method sets no schedule.
        """
        return self._upload(video, title, description, "private", upload_key=upload_key,
                            journal=journal, tags=tags)

    def _upload(self, video: Path, title: str, description: str, privacy: str, *, upload_key: str,
                journal: UploadJournal | None = None, tags: list[str] | None = None) -> PublishResult:
        journal = journal if journal is not None else self.journal
        if journal is None or not upload_key:
            raise ValueError("YouTube upload requires a durable journal and stable upload_key")
        def check_lease() -> None:
            self._check_lease()
            guard = getattr(journal, "check_lease", None)
            if guard is not None:
                guard(upload_key)
        check_lease()
        if privacy != "private":
            raise ValueError("Reliable uploads must start private; release the existing ID separately")
        video = Path(video).resolve()
        before = video.stat()
        digest = readiness.sha256_file(video)
        if (video.stat().st_size, video.stat().st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise UploadHold("Upload source changed while its identity was checked")
        if before.st_size <= 0:
            raise ValueError("Cannot upload an empty file")
        body = {"snippet": {"title": title[:100], "description": description[:5000],
                            "tags": tags if tags is not None else self.cfg.get("packaging.longform.tags", []),
                            "categoryId": str(self.cfg.get("publish.youtube.category_id", "25"))},
                "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}
        binding = {"artifact_sha256": digest, "bytes_total": before.st_size,
                   "channel_id": self.expected_channel_id,
                   "request_signature": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}
        prior = journal.get_upload(upload_key)
        if prior is not None and not isinstance(prior, dict):
            raise UploadHold("Upload journal is malformed; manual reconciliation is required")
        state = dict(prior or {}, **binding) if prior is None else dict(prior)
        if prior is not None and any(prior.get(key) != value for key, value in binding.items()):
            raise UploadHold("Upload key belongs to different file bytes or metadata; retain the original receipt")
        if prior is not None and state.get("phase") == "hold":
            raise UploadHold("An earlier upload is held; manual reconciliation is required")
        if state.get("remote_id"):
            check_lease()
            remote = self.get_video_status(state["remote_id"], expected_channel_id=self.expected_channel_id)
            check_lease()
            return PublishResult(self.name, remote["id"], f"https://www.youtube.com/watch?v={remote['id']}",
                                 remote["status"].get("privacyStatus", "unknown"))
        if prior is not None and (state.get("phase") == "hold" or not state.get("session_uri")):
            raise UploadHold("An earlier upload has uncertain completion; manual reconciliation is required")
        if not self.cfg.get("publish.youtube.enabled") or not self.cfg.get("publish.youtube.api_audited", False):
            raise RuntimeError("New API uploads remain disabled by the configured YouTube eligibility gate")
        check_lease()
        service = self._bounded_service()
        self._require_channel(service)
        check_lease()

        def save(**changes: Any) -> None:
            check_lease()
            state.update(changes, updated_at=_utc_text(dt.datetime.now(dt.timezone.utc)))
            journal.save_upload(upload_key, dict(state))

        media = self._media_upload(video)
        request = service.videos().insert(part="snippet,status", body=body, media_body=media)
        transport = request.http
        _bound_http_timeout(transport)
        initial_uri = request.uri
        if prior is None:
            save(phase="intent", file_path=str(video), bytes_acked=0)

        class DurableTransport:
            def __getattr__(self, name: str) -> Any:
                return getattr(transport, name)

            def request(self, uri: str, method: str = "GET", body: Any = None,
                        headers: dict | None = None, **kwargs: Any) -> Any:
                check_lease()
                current = video.stat()
                if (current.st_size, current.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
                    save(phase="hold", reason="source_changed")
                    raise UploadHold("Upload source changed; retain the session for reconciliation")
                response, content = transport.request(uri, method=method, body=body, headers=headers, **kwargs)
                check_lease()
                code = int(response.status)
                if uri == initial_uri:
                    location = response.get("location")
                    if code not in {200, 201} or not location:
                        save(phase="hold", reason="session_initialization_uncertain")
                        raise UploadHold("Upload session initialization was uncertain; manual reconciliation is required")
                    # Google next_chunk immediately sends media after this return.
                    # A failed durable write therefore prevents the first byte.
                    save(phase="session", session_uri=location)
                elif method.upper() == "PUT":
                    if code in {200, 201}:
                        try:
                            remote_id = json.loads(content)["id"]
                            if not isinstance(remote_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", remote_id):
                                raise ValueError("invalid ID")
                        except (KeyError, TypeError, ValueError):
                            save(phase="hold", reason="completion_without_video_id")
                            raise UploadHold("Completed upload returned no usable video ID; reconcile manually") from None
                        # Save before the HTTP response returns to Google's client,
                        # thumbnail handling, or the queue's own transition.
                        save(phase="uploaded", remote_id=remote_id, bytes_acked=before.st_size)
                    elif code == 308:
                        received = response.get("range", "")
                        match = re.fullmatch(r"bytes=0-(\d+)", received) if received else None
                        if received and match is None:
                            save(phase="hold", reason="invalid_server_range")
                            raise UploadHold("The server returned an invalid resume offset")
                        acknowledged = int(match.group(1)) + 1 if match else 0
                        if acknowledged > before.st_size:
                            save(phase="hold", reason="invalid_server_range")
                            raise UploadHold("The server resume offset exceeds the source file")
                        save(phase="session", bytes_acked=acknowledged,
                             session_uri=response.get("location") or state["session_uri"])
                    elif code in {404, 410}:
                        save(phase="hold", reason="session_expired_completion_unknown")
                        raise UploadHold("Upload session expired with unknown completion; never re-upload blindly")
                return response, content

        request.http = DurableTransport()
        if prior is not None:
            request.resumable_uri = state["session_uri"]
            # Ask the server for the actual offset/final result before sending data.
            request._in_error_state = True
        response = None
        stalls = 0
        try:
            while response is None:
                acknowledged = state.get("bytes_acked", 0)
                _, response = request.next_chunk(num_retries=0)
                stalls = stalls + 1 if response is None and state.get("bytes_acked", 0) <= acknowledged else 0
                if stalls >= 3:
                    raise UploadRetryRequired("Upload made no progress; retry the saved session later")
        except UploadHold:
            raise
        except Exception as exc:
            # Exception messages from HTTP libraries may contain session URIs.
            # Persist a type only, and leave safe retries to the queue.
            try:
                save(last_error=type(exc).__name__)
            except Exception:
                pass  # A prior durable intent/session still prevents replacement.
            raise UploadRetryRequired("Upload interrupted; reconcile the saved session before retrying") from None
        if not state.get("remote_id") or response.get("id") != state["remote_id"]:
            save(phase="hold", reason="completion_receipt_mismatch")
            raise UploadHold("Upload completion did not match its durable receipt")
        after = video.stat()
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            save(phase="hold", reason="source_changed")
            raise UploadHold("Upload source changed; retain the known video ID")
        remote_id = state["remote_id"]
        return PublishResult(self.name, remote_id, f"https://www.youtube.com/watch?v={remote_id}", "private")


# ------------------------------------------------------------- TikTok / IG stubs


class TikTokPublisher:
    name = "tiktok"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def publish(self, video: Path, title: str, description: str, privacy: str, **kw: Any):
        token = os.environ.get("TIKTOK_ACCESS_TOKEN")
        if not token:
            raise RuntimeError(
                "TikTok publishing is not configured.\n"
                "It needs a TikTok for Developers app with the Content Posting API\n"
                "scope approved (review takes days to weeks). Until the app is\n"
                "audited, the API can only post to SELF_ONLY/draft.\n"
                "Set TIKTOK_ACCESS_TOKEN in config/.env once approved, then\n"
                "implement the FILE_UPLOAD init/upload/publish sequence here."
            )
        raise NotImplementedError(
            "TikTok Content Posting API call not implemented — add it once the "
            "app audit clears and the exact scopes granted are known."
        )


class InstagramPublisher:
    name = "instagram"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def publish(self, video: Path, title: str, description: str, privacy: str, **kw: Any):
        token = os.environ.get("IG_ACCESS_TOKEN")
        user_id = os.environ.get("IG_USER_ID")
        if not (token and user_id):
            raise RuntimeError(
                "Instagram publishing is not configured.\n"
                "Reels require a Business/Creator account linked to a Facebook Page\n"
                "and a Meta app with instagram_content_publish.\n"
                "The Graph API also requires the video to be at a public HTTPS URL —\n"
                "it does not accept direct file uploads — so this adapter needs a\n"
                "hosting step before it can work.\n"
                "Set IG_ACCESS_TOKEN and IG_USER_ID in config/.env."
            )
        raise NotImplementedError(
            "Instagram Reels publishing needs a public URL host for the media; "
            "wire that up before implementing the container/publish calls."
        )


def build_publishers(cfg: Config) -> dict[str, Publisher]:
    available: dict[str, Publisher] = {}
    if cfg.get("publish.youtube.enabled"):
        available["youtube"] = YouTubePublisher(cfg)
    if cfg.get("publish.tiktok.enabled"):
        available["tiktok"] = TikTokPublisher(cfg)
    if cfg.get("publish.instagram.enabled"):
        available["instagram"] = InstagramPublisher(cfg)
    return available


def privacy_for(cfg: Config, platform: str, mode: str) -> str:
    key = {"manual": "privacy_manual", "assisted": "privacy_assisted", "auto": "privacy_auto"}[mode]
    default = {"youtube": "private", "tiktok": "SELF_ONLY", "instagram": "private"}[platform]
    return cfg.get(f"publish.{platform}.{key}", default)


def publish_pair(
    cfg: Config,
    store: Store,
    *,
    longform: dict[str, Any] | None,
    short: dict[str, Any] | None,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Publish the day's pair, long-form first.

    The short's description is finalised only after the long-form URL is known.
    If the long-form fails to publish, the short is held back rather than posted
    with a dead link — a short with no destination is not a funnel, it is just
    a clip with a broken promise in the caption.
    """
    mode = cfg.require("autonomy.mode")
    report: dict[str, Any] = {
        "mode": mode, "longform": {}, "short": {}, "skipped": [], "complete": False,
    }

    if mode == "manual":
        report["skipped"].append(
            "autonomy.mode=manual — files rendered to out/review/, nothing published"
        )
        return report

    # An unaudited API project does not upload "as private" — it uploads to a
    # video that is LOCKED private, cannot be appealed, and cannot be made
    # public by hand (support.google.com/youtube/answer/7300965). The clip is
    # then recorded as published, and the duplicate guard above will refuse to
    # upload it ever again. So the cost of getting this wrong is not a wasted
    # request, it is a case permanently spent on a video nobody can watch.
    #
    # This is deliberately a refusal and not a warning: `assisted` mode reads
    # like a safe way to try the API, and it is the exact mode in which this
    # failure is invisible until someone opens the channel.
    if cfg.get("publish.youtube.enabled") and not cfg.get("publish.youtube.api_audited", False):
        report["skipped"].append(
            "REFUSING to upload: publish.youtube.api_audited is false. Videos sent "
            "through videos.insert from an unaudited project are locked private with "
            "no appeal, and this pipeline would then refuse to re-upload them. "
            "Either pass the YouTube API compliance audit and set api_audited: true, "
            "or publish through a path that is not the API."
        )
        return report

    if mode == "auto":
        gate = cfg.require("autonomy.promotion_gate")
        ready, why = store.promotion_ready(
            gate["min_consecutive_approvals"], gate["max_safety_rejects"]
        )
        if not ready:
            report["skipped"].append(f"REFUSING auto publication: {why}")
            return report

    # One strict boundary owns manifest, source, QC, thumbnail selection,
    # decodability, hashes and artifact-bound approval.
    evidence = readiness.validate_publish_bundle(longform or {}, short or {}, store=store)
    prepared = upload_packaging.prepare(evidence)
    selected_label = prepared["selected_label"]
    selected_pair = prepared["selected_pair"]

    publishers = build_publishers(cfg)
    if not publishers:
        report["skipped"].append("no platforms enabled in publish.*")
        return report

    longform_url = store.publication_url(longform["clip_id"], "youtube") if longform else None

    if longform:
        yt = publishers.get("youtube")
        if yt is None:
            report["skipped"].append(
                "long-form has no destination — YouTube is the only long-form platform"
            )
        elif longform_url:
            report["longform"] = {
                "platform": "youtube", "url": longform_url, "reused": True,
            }
        else:
            privacy = privacy_for(cfg, "youtube", mode)
            try:
                result = yt.publish(
                    Path(longform["file_path"]),
                    selected_pair["title"],
                    longform["description"],
                    privacy,
                    tags=longform.get("tags") or cfg.get("packaging.longform.tags", []),
                    thumbnail=Path(selected_pair["thumbnail"]),
                    packaging=prepared["packaging"], pairs=prepared.get("pairs"),
                    selected_label=selected_label,
                )
                store.record_publication(
                    longform["clip_id"], result.platform, result.remote_id, result.url, result.privacy
                )
                longform_url = result.url
                report["longform"] = {
                    "platform": "youtube", "url": result.url, "remote_id": result.remote_id,
                    "privacy": privacy, "reused": False,
                }
            except Exception as exc:
                report["longform"] = {
                    "error": f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
                }

        if yt is not None and longform_url:
            # The ID has already been recorded. Test/thumbnail failure must never
            # cause a second video upload on retry.
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(longform_url)
            remote_id = report["longform"].get("remote_id") or (
                parse_qs(parsed.query).get("v", [None])[0] or parsed.path.rstrip("/").split("/")[-1])
            try:
                if getattr(yt, "_thumbnail_error", None):
                    raise RuntimeError(f"pair {selected_label} thumbnail failed: {yt._thumbnail_error}")
                receipt_path = Path(prepared["desktop_case_folder"]) / "UPLOAD-RESULT.json"
                import json
                prior = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
                if (prior.get("video_id") == remote_id and prior.get("status") == "running"
                        and prior.get("verified") is True):
                    if (prior.get("signature") != prepared["signature"]
                            or prior.get("matched_pairs") is not True
                            or prior.get("labels") != [v["label"] for v in prepared["variants"]]):
                        raise ValueError("existing test does not match this package; retain its video ID")
                    report["packaging"] = prior
                else:
                    if report["longform"].get("reused") and hasattr(yt, "set_thumbnail"):
                        yt.set_thumbnail(remote_id, Path(selected_pair["thumbnail"]))
                    report["packaging"] = upload_packaging.apply(yt, remote_id, prepared)
            except Exception as exc:
                report["packaging"] = {"status": "failed", "video_id": remote_id, "error": str(exc)}
                report["skipped"].append("packaging unfinished; reuse this video, never re-upload")
                return report

    if short:
        if not longform_url:
            report["skipped"].append(
                "short withheld: no long-form URL to point at (the short exists to "
                "route traffic to the full case)"
            )
            return report

        description = cfg.require("packaging.short.description_template").format(
            hook_line=context["hook_line"],
            longform_url=longform_url,
            court=cfg.require("source.court"),
            hashtags=cfg.get("packaging.short.hashtags", ""),
        )
        store.set_clip_description(short["clip_id"], description)

        for name, publisher in publishers.items():
            existing = store.publication_url(short["clip_id"], name)
            if existing:
                report["short"][name] = {"url": existing, "reused": True}
                continue
            try:
                privacy = privacy_for(cfg, name, mode)
                result = publisher.publish(
                    Path(short["file_path"]), selected_pair["title"], description, privacy,
                    packaging=prepared["packaging"], pairs=prepared.get("pairs"), selected_label=selected_label,
                )
                store.record_publication(
                    short["clip_id"], result.platform, result.remote_id, result.url, result.privacy
                )
                report["short"][name] = {
                    "url": result.url, "privacy": privacy, "reused": False,
                }
            except Exception as exc:
                # One platform must not take down the others — and the failure
                # that matters most is a real API error (googleapiclient's
                # HttpError on quota, an auth RefreshError), not the stub
                # adapters' RuntimeError. Catching only the stubs would let a
                # transient YouTube error skip every remaining platform, which
                # is the exact case this guard exists to prevent.
                report["short"][name] = {
                    "error": f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
                }

    destinations = set(publishers)
    short_complete = bool(short) and destinations and all(
        report["short"].get(name, {}).get("url") for name in destinations
    )
    report["complete"] = bool(longform_url) and bool(short_complete)
    return report
