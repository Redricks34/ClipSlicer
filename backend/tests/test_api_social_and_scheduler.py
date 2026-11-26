from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from app.database import get_session_factory, init_db, reset_engine
from app.main import create_app
from app.models import Clip, Project, SocialAccount
from app.security import TokenCipher, sign_oauth_state
from app.services.social.base import OAuthTokenBundle
from fastapi.testclient import TestClient


@pytest.fixture()
def social_client(test_settings):
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    with TestClient(app) as client:
        yield client
    reset_engine()


def test_social_oauth_start_and_callback_flow(social_client: TestClient, test_settings) -> None:
    yt_start = social_client.get("/api/v1/social/youtube/auth-url")
    assert yt_start.status_code == 200
    assert "accounts.google.com" in yt_start.json()["auth_url"]

    tt_start = social_client.get("/api/v1/social/tiktok/auth-url")
    assert tt_start.status_code == 200
    assert "tiktok.com/v2/auth/authorize" in tt_start.json()["auth_url"]

    valid_state = sign_oauth_state({"platform": "youtube"}, secret=test_settings.app_secret_key)
    bundle = OAuthTokenBundle(
        access_token="acc-yt-1",
        refresh_token="ref-yt-1",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        scopes="youtube.upload",
        external_id="UC_888",
        account_name="VPN Shorts Channel",
    )
    with patch("app.services.social.youtube.YouTubePublisher.exchange_code", return_value=bundle):
        cb = social_client.get(
            "/api/v1/social/youtube/callback",
            params={"code": "auth-code", "state": valid_state},
            follow_redirects=False,
        )
    assert cb.status_code in {200, 302, 307}

    accounts = social_client.get("/api/v1/social/accounts").json()
    assert len(accounts) == 1
    assert accounts[0]["account_name"] == "VPN Shorts Channel"
    assert accounts[0]["platform"] == "youtube"

    # Invalid state rejected
    bad_cb = social_client.get(
        "/api/v1/social/youtube/callback",
        params={"code": "x", "state": "tampered.state"},
    )
    assert bad_cb.status_code == 400

    # Delete account
    del_res = social_client.delete(f"/api/v1/social/accounts/{accounts[0]['id']}")
    assert del_res.status_code == 204
    assert social_client.get("/api/v1/social/accounts").json() == []


def test_publication_batch_schedule_and_cancel(social_client: TestClient, test_settings, tmp_path: Path) -> None:
    clip_file = tmp_path / "clip.mp4"
    clip_file.write_bytes(b"mp4bytes")

    db = get_session_factory(test_settings)()
    try:
        proj = Project(title="BatchProj", source_type="upload", status="completed")
        db.add(proj)
        db.flush()
        clip = Clip(
            project_id=proj.id,
            title="Funny Cut",
            hook_text="Wait!",
            viral_score=91,
            start_time=0.0,
            end_time=20.0,
            output_path=str(clip_file),
            status="ready",
            hashtags_json=["#vpn"],
        )
        cipher = TokenCipher(test_settings.app_secret_key)
        acc = SocialAccount(
            platform="tiktok",
            account_name="TT Promo",
            external_id="tt_1",
            access_token_enc=cipher.encrypt("tt-tok"),
            tiktok_publish_mode="INBOX_DRAFT",
        )
        db.add_all([clip, acc])
        db.commit()
        clip_id, acc_id = clip.id, acc.id
    finally:
        db.close()

    # Update tiktok mode
    mode_res = social_client.patch(f"/api/v1/social/accounts/{acc_id}", json={"tiktok_publish_mode": "DIRECT_POST"})
    assert mode_res.status_code == 200
    assert mode_res.json()["tiktok_publish_mode"] == "DIRECT_POST"

    sched = social_client.post(
        "/api/v1/publications/batch",
        json={
            "clip_ids": [clip_id],
            "account_ids": [acc_id],
            "interval_hours": 3,
        },
    )
    assert sched.status_code == 201
    jobs = sched.json()
    assert len(jobs) == 1
    assert jobs[0]["status"] == "scheduled"

    listed = social_client.get("/api/v1/publications").json()
    assert len(listed) == 1

    cancel_res = social_client.post(f"/api/v1/publications/{jobs[0]['id']}/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
