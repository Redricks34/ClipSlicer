from __future__ import annotations

import base64
import io
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from app.config import Settings
from app.database import get_session_factory, init_db, reset_engine
from app.main import create_app
from app.models import Clip, Project, PublicationJob, SocialAccount
from app.security import TokenCipher
from app.services.publisher import PublicationService
from app.services.renderer import RenderOptions, build_ffmpeg_command, render_clip
from app.services.social.base import PublishResult
from app.services.subtitles import SubtitleSegment
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import inspect
from tests.conftest import create_synthetic_video


def test_sqlite_schema_migration_adds_missing_columns(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE projects (
                id VARCHAR(36) PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                source_type VARCHAR(32) NOT NULL DEFAULT 'upload',
                status VARCHAR(32) NOT NULL DEFAULT 'created'
            );
            CREATE TABLE clips (
                id VARCHAR(36) PRIMARY KEY,
                project_id VARCHAR(36) NOT NULL,
                title VARCHAR(200) NOT NULL,
                start_time FLOAT NOT NULL,
                end_time FLOAT NOT NULL
            );
            CREATE TABLE banners (
                id VARCHAR(36) PRIMARY KEY,
                name VARCHAR(150) NOT NULL,
                file_path VARCHAR(512) NOT NULL
            );
            CREATE TABLE publication_jobs (
                id VARCHAR(36) PRIMARY KEY,
                clip_id VARCHAR(36) NOT NULL,
                account_id VARCHAR(36) NOT NULL,
                platform VARCHAR(32) NOT NULL,
                title VARCHAR(220) NOT NULL
            );
            INSERT INTO projects (id, title) VALUES ('legacy-1', 'Legacy Project');
            """
        )
        conn.commit()
    finally:
        conn.close()

    reset_engine()
    settings = Settings(
        app_secret_key="test-secret-key-for-fernet-and-oauth-32bytes!",
        database_url=f"sqlite:///{db_path.as_posix()}",
        redis_url="",
        storage_dir=str(tmp_path / "storage"),
    )
    try:
        init_db(settings)
        from app.database import get_engine

        inspector = inspect(get_engine(settings))
        proj_cols = {c["name"] for c in inspector.get_columns("projects")}
        clip_cols = {c["name"] for c in inspector.get_columns("clips")}
        banner_cols = {c["name"] for c in inspector.get_columns("banners")}
        job_cols = {c["name"] for c in inspector.get_columns("publication_jobs")}

        assert {"slicing_mode", "block_duration_sec", "part_duration_sec"} <= proj_cols
        assert {"block_index", "block_title", "part_index", "part_total"} <= clip_cols
        assert "placement_x" in banner_cols
        assert {"batch_group_id", "queue_order"} <= job_cols
    finally:
        reset_engine()


def test_gpu_cpu_render_command_and_fallback(test_settings: Settings, tmp_path: Path) -> None:
    vid = tmp_path / "src.mp4"
    create_synthetic_video(vid, duration_sec=2.0)
    out = tmp_path / "out.mp4"

    opts_cpu = RenderOptions(
        input_path=vid,
        output_path=out,
        start_time=0.0,
        end_time=1.5,
        render_device="cpu",
    )
    cmd_cpu = build_ffmpeg_command(opts_cpu)
    assert "libx264" in cmd_cpu

    opts_gpu = RenderOptions(
        input_path=vid,
        output_path=out,
        start_time=0.0,
        end_time=1.5,
        render_device="gpu",
    )
    with patch("app.services.renderer.detect_gpu_encoder", return_value="h264_nvenc"):
        cmd_gpu = build_ffmpeg_command(opts_gpu)
    assert "h264_nvenc" in cmd_gpu

    # Fallback: if GPU command fails, render_clip retries with libx264 (CPU)
    import subprocess

    orig_run = subprocess.run
    seen_encoders: list[str] = []

    def fake_run(cmd, *args, **kwargs):
        if "h264_nvenc" in cmd:
            seen_encoders.append("h264_nvenc")
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="nvenc error")
        if "libx264" in cmd:
            seen_encoders.append("libx264")
        return orig_run(cmd, *args, **kwargs)

    with (
        patch("app.services.renderer.detect_gpu_encoder", return_value="h264_nvenc"),
        patch("app.services.renderer.subprocess.run", side_effect=fake_run),
    ):
        res_path = render_clip(opts_gpu)
    assert res_path.exists()
    assert seen_encoders == ["h264_nvenc", "libx264"]

    # Settings & Health endpoint
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    try:
        with (
            patch("app.api.health.detect_gpu_encoder", return_value="h264_nvenc"),
            TestClient(app) as client,
        ):
            upd = client.put(
                "/api/v1/settings",
                json={"render_device": "gpu", "auto_delete_published_clips": "false"},
            )
            assert upd.status_code == 200
            data = upd.json()
            assert data["render_device"] == "gpu"
            assert data["auto_delete_published_clips"] is False

            health = client.get("/api/v1/health").json()
            assert health["gpu_encoder"] == "h264_nvenc"
            assert health["render_device"] == "gpu"
    finally:
        reset_engine()


def test_blocks_mode_default_splits_long_moment_into_parts(
    test_settings: Settings, tmp_path: Path, monkeypatch
) -> None:
    from app.worker import process_project_task

    monkeypatch.setattr(
        "app.worker.transcribe_video",
        lambda *_args, **_kwargs: [SubtitleSegment(start=1.0, end=5.0, text="Тест субтитр", words=[])],
    )

    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    src = tmp_path / "long_moment.mp4"
    create_synthetic_video(src, duration_sec=65.0, width=640, height=360, fps=12)

    try:
        with TestClient(app) as client:
            with patch("app.api.projects._enqueue_project"), src.open("rb") as f:
                resp = client.post(
                    "/api/v1/projects/upload",
                    data={
                        "title": "Block Split Test",
                        "block_duration_sec": "60",
                        "part_duration_sec": "20",
                        "max_clips": "1",
                    },
                    files={"file": ("long_moment.mp4", f, "video/mp4")},
                )
            assert resp.status_code == 201, resp.text
            proj = resp.json()
            assert proj["slicing_mode"] == "blocks"
            assert proj["block_duration_sec"] == 60
            assert proj["part_duration_sec"] == 20
            pid = proj["id"]

            process_project_task(pid, test_settings, queue=None)
            done = client.get(f"/api/v1/projects/{pid}").json()
            assert done["status"] == "completed", done.get("error_message")
            clips = done["clips"]
            assert len(clips) == 3
            assert [c["block_index"] for c in clips] == [1, 1, 1]
            assert [c["part_index"] for c in clips] == [1, 2, 3]
            assert [c["part_total"] for c in clips] == [3, 3, 3]
            assert all(c["status"] == "ready" for c in clips)
            assert clips[0]["end_time"] - clips[0]["start_time"] == 20.0
    finally:
        reset_engine()


def test_banner_mini_editor_alpha_layers_animations_and_placement(
    test_settings: Settings, tmp_path: Path
) -> None:
    # Create an RGBA transparent PNG sticker in memory
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for x in range(16, 48):
        for y in range(16, 48):
            img.putpixel((x, y), (255, 220, 40, 220))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    sticker_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/banners/generate",
                json={
                    "name": "Alpha Sticker Overlay",
                    "brand_name": "",
                    "headline": "",
                    "promo_code": "",
                    "cta_text": "",
                    "effect": "none",
                    "width": 1040,
                    "height": 420,
                    "placement_x": 20,
                    "top_margin": 1200,
                    "show_background": False,
                    "show_cta": False,
                    "duration_sec": 1.0,
                    "fps": 10,
                    "layers": [
                        {
                            "id": "s1",
                            "name": "Sticker",
                            "image_base64": sticker_b64,
                            "x_pct": 50.0,
                            "y_pct": 50.0,
                            "scale_pct": 60.0,
                            "opacity": 0.9,
                            "animation": "spin",
                        }
                    ],
                },
            )
            assert resp.status_code == 201, resp.text
            b = resp.json()
            assert b["width"] == 1040
            assert b["height"] == 420
            assert b["placement_x"] == 20
            assert b["top_margin"] == 1200
            assert len(b["config_json"]["layers"]) == 1

            cmd = build_ffmpeg_command(
                RenderOptions(
                    input_path=tmp_path / "in.mp4",
                    output_path=tmp_path / "out.mp4",
                    start_time=0.0,
                    end_time=2.0,
                    banner_path=tmp_path / "banner.webm",
                    banner_x=b["placement_x"],
                    banner_top_margin=b["top_margin"],
                    banner_width=b["width"],
                    banner_height=b["height"],
                )
            )
            fc = cmd[cmd.index("-filter_complex") + 1]
            assert "overlay=20:1200:shortest=1" in fc
    finally:
        reset_engine()


def test_video_finder_chat_parses_russian_duration_and_filters_ytdlp(test_settings: Settings) -> None:
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    fake_entries = [
        {
            "id": "short1",
            "title": "Интерны смешные моменты 15 минут",
            "duration": 900,
            "channel": "ComedyTV",
            "view_count": 50000,
            "url": "https://www.youtube.com/watch?v=short1",
        },
        {
            "id": "long1",
            "title": "Интерны 4 сезон все серии подряд 1 час 12 минут",
            "duration": 4330,
            "channel": "ТНТ",
            "view_count": 420000,
            "url": "https://www.youtube.com/watch?v=long1",
        },
        {
            "id": "long2",
            "title": "Интерны сборник серий 2 часа",
            "duration": 7400,
            "channel": "Сериалы",
            "view_count": 900000,
            "url": "https://www.youtube.com/watch?v=long2",
        },
    ]

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, query, download=False):
            return {"entries": fake_entries}

    try:
        with (
            patch("app.services.video_chat.yt_dlp.YoutubeDL", FakeYDL),
            patch("app.services.video_chat._call_llm_assistant", return_value=None),
            TestClient(app) as client,
        ):
            resp = client.post(
                "/api/v1/assistant/chat",
                json={"message": "найди ролик интернов на час и больше", "history": []},
            )
            assert resp.status_code == 200, resp.text
            data = resp.json()
            assert data["parsed_min_duration_sec"] == 3600
            assert "интернов" in data["search_query"].lower()
            ids = [v["id"] for v in data["videos"]]
            assert "short1" not in ids
            assert ids == ["long1", "long2"]
            assert data["reply"]
    finally:
        reset_engine()


def test_block_queue_intervals_reorder_and_auto_delete_after_publish(
    test_settings: Settings, tmp_path: Path
) -> None:
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    db = get_session_factory(test_settings)()
    try:
        cipher = TokenCipher(test_settings.app_secret_key)
        acc1 = SocialAccount(
            platform="youtube",
            account_name="YT Main",
            external_id="UC_1",
            access_token_enc=cipher.encrypt("t1"),
            expires_at=datetime.now(UTC) + timedelta(hours=4),
        )
        acc2 = SocialAccount(
            platform="tiktok",
            account_name="TT Second",
            external_id="TT_2",
            access_token_enc=cipher.encrypt("t2"),
            expires_at=datetime.now(UTC) + timedelta(hours=4),
        )
        proj = Project(title="Show", source_type="upload", status="completed")
        db.add_all([acc1, acc2, proj])
        db.flush()

        clip_dir = test_settings.clips_dir / proj.id
        clip_dir.mkdir(parents=True, exist_ok=True)
        clips: list[Clip] = []
        for idx in range(1, 4):
            mp4 = clip_dir / f"c{idx}.mp4"
            ass = clip_dir / f"c{idx}.ass"
            jpg = clip_dir / f"c{idx}.jpg"
            mp4.write_bytes(b"mp4-content")
            ass.write_text("[Script Info]", encoding="utf-8")
            jpg.write_bytes(b"jpg-content")
            c = Clip(
                project_id=proj.id,
                title=f"Блок 1 · Часть {idx}/3",
                start_time=(idx - 1) * 30.0,
                end_time=idx * 30.0,
                block_index=1,
                block_title="Блок 1",
                part_index=idx,
                part_total=3,
                output_path=str(mp4),
                thumbnail_path=str(jpg),
                status="ready",
            )
            db.add(c)
            clips.append(c)
        db.commit()
        clip_ids = [c.id for c in clips]
        acc1_id, acc2_id = acc1.id, acc2.id
    finally:
        db.close()

    try:
        with TestClient(app) as client:
            start_at = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
            batch = client.post(
                "/api/v1/publications/batch",
                json={
                    "clip_ids": clip_ids,
                    "account_ids": [acc1_id],
                    "interval_minutes": 30,
                    "start_at": start_at.isoformat(),
                },
            )
            assert batch.status_code == 201, batch.text
            jobs = batch.json()
            assert len(jobs) == 3
            t0 = datetime.fromisoformat(jobs[0]["scheduled_at"].replace("Z", "+00:00"))
            t1 = datetime.fromisoformat(jobs[1]["scheduled_at"].replace("Z", "+00:00"))
            t2 = datetime.fromisoformat(jobs[2]["scheduled_at"].replace("Z", "+00:00"))
            assert int((t1 - t0).total_seconds()) == 1800
            assert int((t2 - t1).total_seconds()) == 1800

            # Reorder job 1 and job 2
            reordered = client.post(
                "/api/v1/publications/reorder",
                json={"job_ids": [jobs[1]["id"], jobs[0]["id"], jobs[2]["id"]]},
            )
            assert reordered.status_code == 200
            r_jobs = reordered.json()
            assert r_jobs[0]["id"] == jobs[1]["id"]
            assert r_jobs[0]["queue_order"] == 0

            # Multi-account auto-cleanup test on clip_ids[0]
            j_multi = client.post(
                "/api/v1/publications",
                json={"clip_id": clip_ids[0], "account_id": acc2_id, "publish_now": False},
            ).json()

            class FakePub:
                def upload_video(self, **_kwargs):
                    return PublishResult(remote_post_id="rem-1", remote_url="https://example.com/1")

            db2 = get_session_factory(test_settings)()
            try:
                svc = PublicationService(db2, test_settings)
                # Publish first job -> second job (acc2) is still scheduled, so file must stay!
                svc.execute_job(
                    db2.get(PublicationJob, jobs[0]["id"]),
                    publisher_overrides={"youtube": FakePub(), "tiktok": FakePub()},
                )
                c0 = db2.get(Clip, clip_ids[0])
                assert c0.output_path is not None and Path(c0.output_path).exists()

                # Publish remaining job -> all jobs for c0 finished -> files auto-deleted!
                mp4_path = Path(c0.output_path)
                ass_path = mp4_path.with_suffix(".ass")
                jpg_path = Path(c0.thumbnail_path)
                svc.execute_job(
                    db2.get(PublicationJob, j_multi["id"]),
                    publisher_overrides={"youtube": FakePub(), "tiktok": FakePub()},
                )
                db2.refresh(c0)
                assert c0.status == "published_cleaned"
                assert c0.output_path is None
                assert c0.thumbnail_path is None
                assert not mp4_path.exists()
                assert not ass_path.exists()
                assert not jpg_path.exists()
            finally:
                db2.close()
    finally:
        reset_engine()


def test_file_manager_lists_and_deletes_fragments_safely(test_settings: Settings, tmp_path: Path) -> None:
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    db = get_session_factory(test_settings)()
    try:
        up = test_settings.uploads_dir / "source_movie.mp4"
        up.write_bytes(b"video-data-12345")
        proj = Project(title="Movie", source_type="upload", source_path=str(up), status="completed")
        db.add(proj)
        db.flush()

        clip_dir = test_settings.clips_dir / proj.id
        clip_dir.mkdir(parents=True, exist_ok=True)
        frag = clip_dir / "frag1.mp4"
        frag_ass = clip_dir / "frag1.ass"
        frag.write_bytes(b"fragment-bytes")
        frag_ass.write_text("[Script Info]", encoding="utf-8")

        c = Clip(
            project_id=proj.id,
            title="Frag 1",
            start_time=0.0,
            end_time=30.0,
            output_path=str(frag),
            status="ready",
        )
        db.add(c)
        db.commit()
        clip_id = c.id
    finally:
        db.close()

    try:
        with TestClient(app) as client:
            listing = client.get("/api/v1/files")
            assert listing.status_code == 200
            payload = listing.json()
            assert payload["uploads_bytes"] >= 16
            assert payload["clips_bytes"] >= 14
            rel_paths = {item["relative_path"] for item in payload["items"]}
            frag_rel = f"clips/{proj.id}/frag1.mp4"
            assert frag_rel in rel_paths

            # Reject path traversal outside storage media dirs
            bad = client.post("/api/v1/files/delete", json={"paths": ["../test.db"]})
            assert bad.status_code in {400, 403, 422}

            # Delete fragment safely
            ok = client.post("/api/v1/files/delete", json={"paths": [frag_rel]})
            assert ok.status_code == 200
            assert ok.json()["deleted_count"] == 1
            assert not frag.exists()
            assert not frag_ass.exists()

            db2 = get_session_factory(test_settings)()
            try:
                c_after = db2.get(Clip, clip_id)
                assert c_after is not None
                assert c_after.output_path is None
                assert c_after.status == "deleted_file"
            finally:
                db2.close()
    finally:
        reset_engine()
