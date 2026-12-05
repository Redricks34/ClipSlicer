from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from app.models import Clip, Project, PublicationJob, SocialAccount
from app.security import TokenCipher
from app.services.publisher import PublicationService
from app.services.social.tiktok import TikTokPublisher
from app.services.social.youtube import YouTubePublisher


def test_youtube_oauth_and_resumable_upload(tmp_path: Path) -> None:
    video_file = tmp_path / "short.mp4"
    video_file.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 1024)

    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if "oauth2.googleapis.com/token" in str(request.url):
            body = request.content.decode("utf-8")
            if "grant_type=authorization_code" in body:
                return httpx.Response(
                    200,
                    json={
                        "access_token": "yt-acc-1",
                        "refresh_token": "yt-ref-1",
                        "expires_in": 3600,
                        "scope": "https://www.googleapis.com/auth/youtube.upload",
                    },
                )
            return httpx.Response(200, json={"access_token": "yt-acc-2", "expires_in": 3600})
        if "youtube/v3/channels" in str(request.url):
            return httpx.Response(
                200,
                json={"items": [{"id": "UC_TEST", "snippet": {"title": "My VPN Channel"}}]},
            )
        if "upload/youtube/v3/videos" in str(request.url) and request.method == "POST":
            return httpx.Response(
                200,
                headers={"Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=abc123"},
            )
        if "upload_id=abc123" in str(request.url) and request.method == "PUT":
            return httpx.Response(200, json={"id": "YT_VID_999"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    yt = YouTubePublisher(
        client_id="yt-id",
        client_secret="yt-sec",
        redirect_uri="http://localhost:8000/api/v1/social/youtube/callback",
        http_client=client,
    )

    auth_url = yt.build_auth_url(state="state123")
    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query)
    assert qs["client_id"] == ["yt-id"]
    assert qs["state"] == ["state123"]

    tokens = yt.exchange_code("code-xyz")
    assert tokens.access_token == "yt-acc-1"
    assert tokens.external_id == "UC_TEST"
    assert tokens.account_name == "My VPN Channel"

    refreshed = yt.refresh_access_token("yt-ref-1")
    assert refreshed.access_token == "yt-acc-2"

    result = yt.upload_video(
        access_token="yt-acc-2",
        video_path=video_file,
        title="Смешной момент",
        description="Подключай VPN",
        tags=["vpn", "shorts"],
        privacy_status="private",
        publish_at=datetime(2026, 12, 1, 15, 0, tzinfo=UTC),
    )
    assert result.remote_post_id == "YT_VID_999"
    assert "youtube.com/shorts/YT_VID_999" in result.remote_url


def test_tiktok_oauth_pkce_and_publish_modes(tmp_path: Path) -> None:
    video_file = tmp_path / "tt.mp4"
    video_file.write_bytes(b"1" * 2048)

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        url = str(request.url)
        if "open.tiktokapis.com/v2/oauth/token/" in url:
            return httpx.Response(
                200,
                json={
                    "access_token": "tt-acc-1",
                    "refresh_token": "tt-ref-1",
                    "expires_in": 86400,
                    "open_id": "tt-open-1",
                    "scope": "user.info.basic,video.publish,video.upload",
                },
            )
        if "open.tiktokapis.com/v2/user/info/" in url:
            return httpx.Response(
                200,
                json={"data": {"user": {"open_id": "tt-open-1", "display_name": "ClipMasterTT"}}},
            )
        if "inbox/video/init" in url:
            return httpx.Response(
                200,
                json={"data": {"publish_id": "pub_inbox_1", "upload_url": "https://upload.tiktok.test/part"}},
            )
        if "post/publish/video/init" in url:
            return httpx.Response(
                200,
                json={"data": {"publish_id": "pub_direct_1", "upload_url": "https://upload.tiktok.test/part"}},
            )
        if "upload.tiktok.test/part" in url and request.method == "PUT":
            return httpx.Response(201)
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    tt = TikTokPublisher(
        client_key="tt-key",
        client_secret="tt-sec",
        redirect_uri="http://localhost:8000/api/v1/social/tiktok/callback",
        http_client=client,
    )

    auth_url = tt.build_auth_url(state="st-tt", code_challenge="chal-abc")
    assert "code_challenge=chal-abc" in auth_url
    assert "client_key=tt-key" in auth_url

    tokens = tt.exchange_code("tt-code", code_verifier="ver-abc")
    assert tokens.account_name == "ClipMasterTT"
    assert tokens.external_id == "tt-open-1"

    inbox_res = tt.upload_video(
        access_token="tt-acc-1",
        video_path=video_file,
        title="Тест TikTok",
        description="Описание",
        tags=["vpn"],
        privacy_status="SELF_ONLY",
        publish_mode="INBOX_DRAFT",
    )
    assert inbox_res.remote_post_id == "pub_inbox_1"

    direct_res = tt.upload_video(
        access_token="tt-acc-1",
        video_path=video_file,
        title="Прямой пост",
        description="Описание",
        tags=["vpn"],
        privacy_status="PUBLIC_TO_EVERYONE",
        publish_mode="DIRECT_POST",
    )
    assert direct_res.remote_post_id == "pub_direct_1"
    assert any("inbox/video/init" in u for u in seen_urls)
    assert any("post/publish/video/init" in u for u in seen_urls)


def test_tiktok_http_200_error_raises_descriptive_runtime_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "error": "invalid_request",
                "error_description": "Code verifier or code challenge is invalid.",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    tt = TikTokPublisher(
        client_key="tt-key",
        client_secret="tt-sec",
        redirect_uri="http://127.0.0.1:8765/api/v1/social/tiktok/callback",
        http_client=client,
    )
    with pytest.raises(RuntimeError, match="Code verifier or code challenge is invalid"):
        tt.exchange_code("bad-code", code_verifier="bad-verifier")


def test_cross_platform_privacy_mapping(tmp_path: Path) -> None:
    video_file = tmp_path / "priv.mp4"
    video_file.write_bytes(b"video-bytes" * 32)

    seen_tt_payloads: list[dict] = []

    def tt_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "post/publish/video/init" in url:
            seen_tt_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                json={"data": {"publish_id": "pub_priv_1", "upload_url": "https://upload.tiktokapis.com/priv"}},
            )
        if "upload.tiktokapis.com/priv" in url:
            return httpx.Response(201, text="ok")
        return httpx.Response(404)

    tt = TikTokPublisher(
        client_key="tt-key",
        client_secret="tt-sec",
        redirect_uri="http://localhost:8000/api/v1/social/tiktok/callback",
        http_client=httpx.Client(transport=httpx.MockTransport(tt_handler)),
    )
    tt.upload_video(
        access_token="tok",
        video_path=video_file,
        title="Private clip",
        description="Desc",
        tags=["#shorts", "#test"],
        privacy_status="private",
        publish_mode="DIRECT_POST",
    )
    assert seen_tt_payloads[0]["post_info"]["privacy_level"] == "SELF_ONLY"
    assert "#shorts" in seen_tt_payloads[0]["post_info"]["title"]

    seen_yt_meta: list[dict] = []

    def yt_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "upload/youtube/v3/videos" in url and request.method == "POST":
            seen_yt_meta.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, headers={"Location": "https://upload.example/priv-session"})
        if "upload.example/priv-session" in url:
            return httpx.Response(200, json={"id": "yt_priv_1"})
        return httpx.Response(404)

    yt = YouTubePublisher(
        client_id="yt-id",
        client_secret="yt-sec",
        redirect_uri="http://localhost:8000/api/v1/social/youtube/callback",
        http_client=httpx.Client(transport=httpx.MockTransport(yt_handler)),
    )
    yt.upload_video(
        access_token="tok",
        video_path=video_file,
        title="Private short",
        description="Desc",
        tags=["#shorts"],
        privacy_status="SELF_ONLY",
    )
    assert seen_yt_meta[0]["status"]["privacyStatus"] == "private"


def test_publication_service_staggered_scheduling_and_due_execution(db_session, test_settings, tmp_path: Path) -> None:
    clip_file = tmp_path / "ready_clip.mp4"
    clip_file.write_bytes(b"video-data" * 100)

    proj = Project(title="Stream", source_type="upload", status="completed")
    db_session.add(proj)
    db_session.flush()

    clips = []
    for i in range(3):
        c = Clip(
            project_id=proj.id,
            title=f"Clip {i + 1}",
            hook_text="Хук",
            viral_score=90 - i,
            start_time=0.0,
            end_time=20.0,
            output_path=str(clip_file),
            status="ready",
            hashtags_json=["#vpn", "#shorts"],
        )
        db_session.add(c)
        clips.append(c)

    cipher = TokenCipher(test_settings.app_secret_key)
    account = SocialAccount(
        platform="youtube",
        account_name="PromoYT",
        external_id="UC999",
        access_token_enc=cipher.encrypt("yt-token"),
        refresh_token_enc=cipher.encrypt("yt-ref"),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(account)
    db_session.commit()

    service = PublicationService(db_session, test_settings)
    base_start = (datetime.now(UTC) + timedelta(hours=2)).replace(microsecond=0)
    jobs = service.schedule_batch(
        clip_ids=[c.id for c in clips],
        account_ids=[account.id],
        start_at=base_start,
        interval_hours=4,
    )
    assert len(jobs) == 3
    assert jobs[0].scheduled_at.replace(tzinfo=UTC) == base_start
    assert jobs[1].scheduled_at.replace(tzinfo=UTC) == base_start + timedelta(hours=4)
    assert jobs[2].scheduled_at.replace(tzinfo=UTC) == base_start + timedelta(hours=8)

    # Mark first job due now and run due execution with mock publisher
    jobs[0].scheduled_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()

    class StubPublisher:
        def upload_video(self, **_kwargs):
            from app.services.social.base import PublishResult

            return PublishResult(remote_post_id="VID_OK", remote_url="https://youtube.com/shorts/VID_OK")

    processed = service.run_due_jobs(publisher_overrides={"youtube": StubPublisher()})
    assert processed == 1
    refreshed = db_session.get(PublicationJob, jobs[0].id)
    assert refreshed is not None
    assert refreshed.status == "published"
    assert refreshed.remote_post_id == "VID_OK"
