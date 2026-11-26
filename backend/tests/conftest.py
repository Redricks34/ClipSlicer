from __future__ import annotations

import subprocess
from pathlib import Path

import imageio_ffmpeg
import pytest
from app.config import Settings
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture()
def tmp_storage(tmp_path: Path) -> Path:
    storage = tmp_path / "storage"
    for sub in ("uploads", "projects", "banners", "clips", "temp", "fonts"):
        (storage / sub).mkdir(parents=True, exist_ok=True)
    return storage


@pytest.fixture()
def test_settings(tmp_path: Path, tmp_storage: Path) -> Settings:
    db_path = tmp_path / "test.db"
    return Settings(
        app_name="AutoTTVideo-Test",
        app_env="test",
        app_secret_key="test-secret-key-for-fernet-and-oauth-32bytes!",
        database_url=f"sqlite:///{db_path.as_posix()}",
        redis_url="",
        storage_dir=str(tmp_storage),
        llm_provider="none",
        youtube_client_id="yt-test-client",
        youtube_client_secret="yt-test-secret",
        youtube_redirect_uri="http://localhost:8000/api/v1/social/youtube/callback",
        tiktok_client_key="tt-test-key",
        tiktok_client_secret="tt-test-secret",
        tiktok_redirect_uri="http://localhost:8000/api/v1/social/tiktok/callback",
    )


@pytest.fixture()
def db_session(test_settings: Settings):
    from app.database import Base, configure_sqlite_pragmas

    engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    configure_sqlite_pragmas(engine)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session: Session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_synthetic_video(
    output_path: Path,
    duration_sec: float = 4.0,
    width: int = 1280,
    height: int = 720,
    fps: int = 24,
) -> Path:
    """Create a synthetic 16:9 MP4 video with audio tone using FFmpeg."""
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration_sec}:size={width}x{height}:rate={fps}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration_sec}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to create synthetic video: {proc.stderr}")
    return output_path
