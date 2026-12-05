from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AutoTTVideo"
    app_env: str = "development"
    app_secret_key: str = "dev-insecure-secret-change-in-production"
    database_url: str = "sqlite:///./storage/autottvideo.db"
    redis_url: str = ""
    storage_dir: str = "./storage"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # LLM settings
    llm_provider: str = "none"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    # Whisper & Render settings
    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"
    render_device: str = "cpu"  # cpu | gpu
    auto_delete_published_clips: bool = True
    skip_series_intro: bool = True

    # Smart tagging & description defaults
    auto_generate_tags: bool = True
    auto_include_vpn_tag: bool = True
    default_base_tags: str = "#shorts,#рек,#fyp,#рекомендации"
    vpn_promo_tags: str = "#vpn,#впн,#обходблокировок"
    default_description_template: str = ""

    # Downloader / yt-dlp
    ytdlp_proxy: str = ""

    # YouTube OAuth2
    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    youtube_redirect_uri: str = "http://localhost:8000/api/v1/social/youtube/callback"

    # TikTok OAuth2
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = "http://localhost:8000/api/v1/social/tiktok/callback"

    # Scheduler
    scheduler_poll_interval_seconds: int = Field(default=30, ge=5)

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        for sub in ("uploads", "projects", "banners", "clips", "temp", "fonts"):
            (path / sub).mkdir(parents=True, exist_ok=True)
        return path

    @property
    def uploads_dir(self) -> Path:
        return self.storage_path / "uploads"

    @property
    def projects_dir(self) -> Path:
        return self.storage_path / "projects"

    @property
    def banners_dir(self) -> Path:
        return self.storage_path / "banners"

    @property
    def clips_dir(self) -> Path:
        return self.storage_path / "clips"

    @property
    def temp_dir(self) -> Path:
        return self.storage_path / "temp"

    @property
    def fonts_dir(self) -> Path:
        return self.storage_path / "fonts"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
