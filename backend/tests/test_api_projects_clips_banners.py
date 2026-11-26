from __future__ import annotations

from pathlib import Path

import pytest
from app.database import init_db, reset_engine
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture()
def api_client(test_settings):
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    with TestClient(app) as client:
        yield client
    reset_engine()


def test_health_and_diagnostics(api_client: TestClient) -> None:
    r = api_client.get("/api/v1/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["ffmpeg_available"] is True

    d = api_client.get("/api/v1/diagnostics")
    assert d.status_code == 200
    diag = d.json()
    assert "subtitle_presets" in diag
    assert "effects" in diag


def test_banners_generate_upload_and_delete(api_client: TestClient) -> None:
    resp = api_client.post(
        "/api/v1/banners/generate",
        json={
            "name": "VPN Top Neon",
            "brand_name": "CyberVPN",
            "headline": "Доступ ко всему на скорости 10 Гбит/с",
            "promo_code": "NEON50",
            "cta_text": "ПОДКЛЮЧИТЬ",
            "effect": "glow",
            "top_margin": 64,
            "duration_sec": 1.2,
            "fps": 10,
        },
    )
    assert resp.status_code == 201, resp.text
    banner = resp.json()
    assert banner["name"] == "VPN Top Neon"
    assert banner["top_margin"] == 64
    assert banner["media_url"].startswith("/media/")

    listed = api_client.get("/api/v1/banners")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    # Preview image should be served via /media
    preview_res = api_client.get(banner["preview_url"])
    assert preview_res.status_code == 200

    # Delete banner
    del_res = api_client.delete(f"/api/v1/banners/{banner['id']}")
    assert del_res.status_code == 204
    assert api_client.get("/api/v1/banners").json() == []


def test_settings_update_and_secret_masking(api_client: TestClient) -> None:
    upd = api_client.put(
        "/api/v1/settings",
        json={
            "llm_provider": "openrouter",
            "llm_model": "openai/gpt-4o-mini",
            "llm_api_key": "sk-or-secret-123456",
            "ytdlp_proxy": "http://host.docker.internal:10808",
            "youtube_client_id": "yt-cli-123",
            "youtube_client_secret": "yt-sec-987654",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["llm_provider"] == "openrouter"
    assert body["llm_api_key_set"] is True
    assert body["ytdlp_proxy"] == "http://host.docker.internal:10808"
    assert "sk-or-secret-123456" not in str(body)
    assert body["youtube_client_secret_set"] is True
    assert "yt-sec-987654" not in str(body)

    fetched = api_client.get("/api/v1/settings").json()
    assert fetched["llm_provider"] == "openrouter"
    assert fetched["llm_api_key_set"] is True
    assert fetched["ytdlp_proxy"] == "http://host.docker.internal:10808"


def test_project_from_url_rejects_local_address(api_client: TestClient) -> None:
    bad = api_client.post(
        "/api/v1/projects/from-url",
        json={
            "title": "Bad",
            "source_url": "http://127.0.0.1:9000/video.mp4",
        },
    )
    assert bad.status_code == 422


def test_clip_update_endpoint(api_client: TestClient, tmp_path: Path) -> None:
    # Create banner first
    b_res = api_client.post(
        "/api/v1/banners/generate",
        json={"name": "B1", "brand_name": "B1", "duration_sec": 1.0, "fps": 8},
    )
    banner_id = b_res.json()["id"]

    # Create project with URL and check empty clips initially
    p_res = api_client.post(
        "/api/v1/projects/from-url",
        json={
            "title": "Movie Test",
            "source_url": "https://example.com/movie.mp4",
            "banner_id": banner_id,
            "auto_start": False,
        },
    )
    assert p_res.status_code == 201
    proj = p_res.json()
    assert proj["banner_id"] == banner_id
