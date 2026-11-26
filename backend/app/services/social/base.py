from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol


@dataclass(slots=True)
class OAuthTokenBundle:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None
    scopes: str
    external_id: str
    account_name: str
    avatar_url: str | None = None


@dataclass(slots=True)
class PublishResult:
    remote_post_id: str
    remote_url: str


class SocialPublisher(Protocol):
    platform: str

    def refresh_access_token(self, refresh_token: str) -> OAuthTokenBundle: ...

    def upload_video(
        self,
        *,
        access_token: str,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
        privacy_status: str,
        publish_at: datetime | None = None,
        publish_mode: str = "INBOX_DRAFT",
    ) -> PublishResult: ...
