from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings
from app.config import Settings
from app.database import get_db
from app.models import AppSetting
from app.schemas import SettingsOut, SettingsUpdateRequest
from app.security import TokenCipher

router = APIRouter(prefix="/settings", tags=["settings"])

SECRET_KEYS = {"llm_api_key", "youtube_client_secret", "tiktok_client_secret"}


def _read_setting(db: Session, settings: Settings, key: str, default: str = "") -> str:
    row = db.get(AppSetting, key)
    if row is None or not row.value:
        return default
    if row.value_encrypted:
        try:
            return TokenCipher(settings.app_secret_key).decrypt(row.value)
        except Exception:
            return default
    return row.value


def _read_bool_setting(db: Session, settings: Settings, key: str, default: bool) -> bool:
    raw = _read_setting(db, settings, key, "true" if default else "false").lower().strip()
    return raw in {"1", "true", "yes"}


def _build_settings_out(db: Session, settings: Settings) -> SettingsOut:
    render_dev = _read_setting(db, settings, "render_device", settings.render_device).lower()
    if render_dev not in {"cpu", "gpu"}:
        render_dev = "cpu"
    return SettingsOut(
        llm_provider=_read_setting(db, settings, "llm_provider", settings.llm_provider),
        llm_base_url=_read_setting(db, settings, "llm_base_url", settings.llm_base_url),
        llm_model=_read_setting(db, settings, "llm_model", settings.llm_model),
        llm_api_key_set=bool(_read_setting(db, settings, "llm_api_key", settings.llm_api_key)),
        whisper_model=_read_setting(db, settings, "whisper_model", settings.whisper_model),
        render_device=render_dev,
        auto_delete_published_clips=_read_bool_setting(
            db, settings, "auto_delete_published_clips", settings.auto_delete_published_clips
        ),
        skip_series_intro=_read_bool_setting(
            db, settings, "skip_series_intro", settings.skip_series_intro
        ),
        auto_generate_tags=_read_bool_setting(
            db, settings, "auto_generate_tags", settings.auto_generate_tags
        ),
        auto_include_vpn_tag=_read_bool_setting(
            db, settings, "auto_include_vpn_tag", settings.auto_include_vpn_tag
        ),
        default_base_tags=_read_setting(db, settings, "default_base_tags", settings.default_base_tags),
        vpn_promo_tags=_read_setting(db, settings, "vpn_promo_tags", settings.vpn_promo_tags),
        default_description_template=_read_setting(
            db, settings, "default_description_template", settings.default_description_template
        ),
        ytdlp_proxy=_read_setting(db, settings, "ytdlp_proxy", settings.ytdlp_proxy),
        youtube_client_id=_read_setting(db, settings, "youtube_client_id", settings.youtube_client_id),
        youtube_redirect_uri=_read_setting(db, settings, "youtube_redirect_uri", settings.youtube_redirect_uri),
        youtube_client_secret_set=bool(
            _read_setting(db, settings, "youtube_client_secret", settings.youtube_client_secret)
        ),
        tiktok_client_key=_read_setting(db, settings, "tiktok_client_key", settings.tiktok_client_key),
        tiktok_redirect_uri=_read_setting(db, settings, "tiktok_redirect_uri", settings.tiktok_redirect_uri),
        tiktok_client_secret_set=bool(
            _read_setting(db, settings, "tiktok_client_secret", settings.tiktok_client_secret)
        ),
    )


@router.get("", response_model=SettingsOut)
def get_app_config(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SettingsOut:
    return _build_settings_out(db, settings)


@router.put("", response_model=SettingsOut)
def update_app_config(
    body: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> SettingsOut:
    cipher = TokenCipher(settings.app_secret_key)
    for key, val in body.model_dump(exclude_unset=True).items():
        if val is None:
            continue
        is_secret = key in SECRET_KEYS
        if is_secret and val == "":
            # Do not accidentally wipe existing secret on blank field unless explicitly desired
            continue
        if isinstance(val, bool):
            stored_val = "true" if val else "false"
        else:
            stored_val = cipher.encrypt(str(val)) if is_secret else str(val)
        row = db.get(AppSetting, key)
        if row is None:
            row = AppSetting(key=key, value=stored_val, value_encrypted=is_secret)
            db.add(row)
        else:
            row.value = stored_val
            row.value_encrypted = is_secret
    db.commit()
    return _build_settings_out(db, settings)
