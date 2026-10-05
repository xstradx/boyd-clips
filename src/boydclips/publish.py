"""Stage 4 — publication.

The funnel constrains the order: the long-form must publish first so its URL
exists before the short's description is written. `publish_pair` enforces that;
nothing else should call the platform adapters directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .config import Config
from . import readiness, upload_packaging
from .state import Store

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_PATH = Path(__file__).resolve().parents[2] / "config" / "youtube_token.json"
CLIENT_SECRET_PATH = Path(__file__).resolve().parents[2] / "config" / "youtube_client_secret.json"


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


# ---------------------------------------------------------------------- YouTube


class YouTubePublisher:
    name = "youtube"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    def _service(self) -> Any:
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise RuntimeError(
                "YouTube publishing needs the Google client libraries:\n"
                "  pip install google-api-python-client google-auth-oauthlib"
            ) from exc

        creds = None
        if TOKEN_PATH.exists():
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), YOUTUBE_SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not CLIENT_SECRET_PATH.exists():
                    raise RuntimeError(
                        f"Missing {CLIENT_SECRET_PATH.name}.\n"
                        "Create an OAuth desktop client in Google Cloud Console with the\n"
                        "YouTube Data API v3 enabled, download the JSON, and save it there.\n"
                        "Then run: boyd auth youtube"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(CLIENT_SECRET_PATH), YOUTUBE_SCOPES
                )
                creds = flow.run_local_server(port=0)
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

        return build("youtube", "v3", credentials=creds, cache_discovery=False)

    def authorize(self) -> None:
        self._service()

    def test_and_compare(self, remote_id: str, variants: list[dict]) -> dict:
        # Verified against the current public v3 discovery document. thumbnails.set
        # sets one image; the API exposes no native matched title/thumbnail experiment.
        # Studio uploads follow UPLOAD.txt and check the channel's actual test UI.
        return {"status": "unavailable", "video_id": remote_id,
                "reason": "YouTube Data API has no native title/thumbnail Test & Compare endpoint."}

    def set_thumbnail(self, remote_id: str, path: Path) -> None:
        from googleapiclient.http import MediaFileUpload
        self._service().thumbnails().set(
            videoId=remote_id, media_body=MediaFileUpload(str(path), mimetype=(
                "image/png" if path.suffix.lower() == ".png" else "image/jpeg")),
        ).execute()

    def publish(
        self, video: Path, title: str, description: str, privacy: str, **kw: Any
    ) -> PublishResult:
        from googleapiclient.http import MediaFileUpload

        pkg = kw.get("packaging") or {}
        # The case-file package's pairs, already verified by readiness and handed
        # over by upload_packaging.prepare (the only long-form route, 2026-09-29).
        pairs = kw.get("pairs") or {}
        if not pairs:
            raise ValueError("upload needs the case-file package's checked A/B/C pairs")
        selected_label = kw.get("selected_label")
        if selected_label not in pairs or title != pairs[selected_label]["title"]:
            raise ValueError("upload title must match the selected packaging pair")
        service = self._service()
        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": kw.get("tags") or self.cfg.get("packaging.longform.tags", []),
                "categoryId": str(self.cfg.get("publish.youtube.category_id", "25")),
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True)
        request = service.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            _, response = request.next_chunk()

        vid = response["id"]

        # The house style (spec/PACKAGING.md) is a quote thumbnail, and nothing
        # was ever applying it — videos went up on whatever frame YouTube chose.
        # Never fatal: custom thumbnails need a phone-verified channel, and a
        # rejected thumbnail must not lose an upload that already succeeded.
        self._thumbnail_error = None
        thumb = kw.get("thumbnail")
        if thumb and Path(thumb).is_file():
            try:
                service.thumbnails().set(
                    videoId=vid,
                    media_body=MediaFileUpload(str(thumb), mimetype=(
                        "image/png" if Path(thumb).suffix.lower() == ".png" else "image/jpeg")),
                ).execute()
            except Exception as exc:
                self._thumbnail_error = str(exc)

        return PublishResult(
            platform=self.name,
            remote_id=vid,
            url=f"https://www.youtube.com/watch?v={vid}",
            privacy=privacy,
        )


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
