from __future__ import annotations

from pydantic import BaseModel


class SettingsUpdateRequest(BaseModel):
    llm_provider: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None
    whisper_model: str | None = None
    render_device: str | None = None
    auto_delete_published_clips: str | bool | None = None
    skip_series_intro: str | bool | None = None
    auto_generate_tags: str | bool | None = None
    auto_include_vpn_tag: str | bool | None = None
    default_base_tags: str | None = None
    vpn_promo_tags: str | None = None
    default_description_template: str | None = None
    ytdlp_proxy: str | None = None
    youtube_client_id: str | None = None
    youtube_client_secret: str | None = None
    youtube_redirect_uri: str | None = None
    tiktok_client_key: str | None = None
    tiktok_client_secret: str | None = None
    tiktok_redirect_uri: str | None = None


class SettingsOut(BaseModel):
    llm_provider: str
    llm_base_url: str
    llm_model: str
    llm_api_key_set: bool
    whisper_model: str
    render_device: str
    auto_delete_published_clips: bool
    skip_series_intro: bool
    auto_generate_tags: bool
    auto_include_vpn_tag: bool
    default_base_tags: str
    vpn_promo_tags: str
    default_description_template: str
    ytdlp_proxy: str
    youtube_client_id: str
    youtube_redirect_uri: str
    youtube_client_secret_set: bool
    tiktok_client_key: str
    tiktok_redirect_uri: str
    tiktok_client_secret_set: bool
