from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings
from app.config import Settings
from app.database import get_db
from app.models import AppSetting
from app.security import TokenCipher
from app.services.video_chat import handle_video_chat

router = APIRouter(prefix="/assistant", tags=["assistant"])


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class AssistantChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list)


@router.post("/chat")
def assistant_chat(
    body: AssistantChatRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    cipher = TokenCipher(settings.app_secret_key)

    def _get(key: str, default: str = "", encrypted: bool = False) -> str:
        row = db.get(AppSetting, key)
        if row is None or not row.value:
            return default
        if encrypted or row.value_encrypted:
            try:
                return cipher.decrypt(row.value)
            except Exception:
                return default
        return row.value

    proxy = _get("ytdlp_proxy", settings.ytdlp_proxy)
    return handle_video_chat(
        message=body.message,
        history=[{"role": h.role, "content": h.content} for h in body.history],
        proxy=proxy,
        llm_provider=_get("llm_provider", settings.llm_provider),
        llm_api_key=_get("llm_api_key", settings.llm_api_key, encrypted=True),
        llm_base_url=_get("llm_base_url", settings.llm_base_url),
        llm_model=_get("llm_model", settings.llm_model),
    )
