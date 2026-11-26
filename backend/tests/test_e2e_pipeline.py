from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.database import get_session_factory, init_db, reset_engine
from app.main import create_app
from app.models import SocialAccount
from app.security import TokenCipher
from app.services.ffmpeg_utils import probe_video
from fastapi.testclient import TestClient
from tests.conftest import create_synthetic_video


def test_full_e2e_pipeline_upload_banner_render_and_autopilot(test_settings, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("app.worker.transcribe_video", lambda *_args, **_kwargs: [])
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    # Create synthetic 16:9 source video (4 seconds)
    src_video = tmp_path / "movie_scene.mp4"
    create_synthetic_video(src_video, duration_sec=4.0, width=1280, height=720)

    # Add a connected social account for autopilot check
    db = get_session_factory(test_settings)()
    try:
        cipher = TokenCipher(test_settings.app_secret_key)
        acc = SocialAccount(
            platform="youtube",
            account_name="AutoShortsYT",
            external_id="UC_AUTO",
            access_token_enc=cipher.encrypt("tok"),
            refresh_token_enc=cipher.encrypt("ref"),
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        db.add(acc)
        db.commit()
        acc_id = acc.id
    finally:
        db.close()

    try:
        with TestClient(app) as client:
            # 1. Generate top animated VPN banner
            banner_res = client.post(
                "/api/v1/banners/generate",
                json={
                    "name": "E2E VPN Top",
                    "brand_name": "FastVPN",
                    "headline": "Безлимитный VPN для всех",
                    "promo_code": "E2E",
                    "cta_text": "ЖМИ",
                    "effect": "shimmer",
                    "top_margin": 64,
                    "duration_sec": 1.2,
                    "fps": 10,
                },
            )
            assert banner_res.status_code == 201
            banner_id = banner_res.json()["id"]

            # 2. Upload video and start full processing pipeline with autopilot
            with src_video.open("rb") as f:
                proj_res = client.post(
                    "/api/v1/projects/upload",
                    data={
                        "title": "E2E Movie Clip",
                        "crop_mode": "cinema_blur",
                        "subtitle_preset": "viral_yellow",
                        "language": "auto",
                        "max_clips": "1",
                        "min_clip_sec": "2",
                        "max_clip_sec": "4",
                        "banner_id": banner_id,
                        "autopilot_enabled": "true",
                        "autopilot_account_ids": acc_id,
                        "autopilot_interval_hours": "2",
                    },
                    files={"file": ("movie_scene.mp4", f, "video/mp4")},
                )
            assert proj_res.status_code == 201, proj_res.text
            project_id = proj_res.json()["id"]

            # 3. Wait for in-process worker to complete processing
            deadline = time.time() + 45.0
            final_project = None
            while time.time() < deadline:
                p = client.get(f"/api/v1/projects/{project_id}").json()
                if p["status"] in {"completed", "failed"}:
                    final_project = p
                    break
                time.sleep(0.25)

            assert final_project is not None, "Pipeline timed out"
            assert final_project["status"] == "completed", f"Pipeline failed: {final_project.get('error_message')}"
            assert len(final_project["clips"]) >= 1

            clip = final_project["clips"][0]
            assert clip["status"] == "ready"
            assert clip["media_url"]

            # Verify rendered MP4 via /media and probe_video
            dl = client.get(f"/api/v1/clips/{clip['id']}/download")
            assert dl.status_code == 200
            rendered_copy = tmp_path / "downloaded_clip.mp4"
            rendered_copy.write_bytes(dl.content)
            info = probe_video(rendered_copy)
            assert info.width == 1080
            assert info.height == 1920
            assert info.duration_sec >= 1.5

            # 4. Verify autopilot scheduled a publication job
            pubs = client.get("/api/v1/publications").json()
            assert len(pubs) == 1
            assert pubs[0]["clip_id"] == clip["id"]
            assert pubs[0]["account_id"] == acc_id
            assert pubs[0]["status"] == "scheduled"
    finally:
        reset_engine()
