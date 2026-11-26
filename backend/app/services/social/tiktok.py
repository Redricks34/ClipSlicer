from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from app.services.social.base import OAuthTokenBundle, PublishResult

TIKTOK_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_USER_INFO_URL = "https://open.tiktokapis.com/v2/user/info/"
TIKTOK_DIRECT_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
TIKTOK_INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
TIKTOK_SCOPES = "user.info.basic,video.upload,video.publish"


class TikTokPublisher:
    platform = "tiktok"

    def __init__(
        self,
        *,
        client_key: str,
        client_secret: str,
        redirect_uri: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.client_key = client_key.strip()
        self.client_secret = client_secret.strip()
        self.redirect_uri = redirect_uri.strip()
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self.client_key and self.client_secret)

    def _client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=120.0), True

    def build_auth_url(self, *, state: str, code_challenge: str) -> str:
        if not self.client_key:
            raise RuntimeError("TikTok OAuth client_key is not configured")
        params = {
            "client_key": self.client_key,
            "response_type": "code",
            "scope": TIKTOK_SCOPES,
            "redirect_uri": self.redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{TIKTOK_AUTH_URL}?{urlencode(params)}"

    def exchange_code(self, code: str, *, code_verifier: str) -> OAuthTokenBundle:
        client, close_after = self._client()
        try:
            resp = client.post(
                TIKTOK_TOKEN_URL,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "client_key": self.client_key,
                    "client_secret": self.client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": self.redirect_uri,
                    "code_verifier": code_verifier,
                },
            )
            resp.raise_for_status()
            tok = resp.json()
            access_token = tok["access_token"]
            refresh_token = tok.get("refresh_token")
            expires_in = int(tok.get("expires_in", 86400))
            expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)

            user_resp = client.get(
                TIKTOK_USER_INFO_URL,
                params={"fields": "open_id,display_name,avatar_url"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            user_resp.raise_for_status()
            user = user_resp.json().get("data", {}).get("user", {})

            return OAuthTokenBundle(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_at=expires_at,
                scopes=str(tok.get("scope", TIKTOK_SCOPES)),
                external_id=str(tok.get("open_id") or user.get("open_id") or "tiktok_user"),
                account_name=str(user.get("display_name") or "TikTok Account"),
                avatar_url=user.get("avatar_url"),
            )
        finally:
            if close_after:
                client.close()

    def refresh_access_token(self, refresh_token: str) -> OAuthTokenBundle:
        client, close_after = self._client()
        try:
            resp = client.post(
                TIKTOK_TOKEN_URL,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "client_key": self.client_key,
                    "client_secret": self.client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
            resp.raise_for_status()
            tok = resp.json()
            expires_in = int(tok.get("expires_in", 86400))
            return OAuthTokenBundle(
                access_token=tok["access_token"],
                refresh_token=tok.get("refresh_token") or refresh_token,
                expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
                scopes=str(tok.get("scope", TIKTOK_SCOPES)),
                external_id=str(tok.get("open_id") or ""),
                account_name="",
            )
        finally:
            if close_after:
                client.close()

    def upload_video(
        self,
        *,
        access_token: str,
        video_path: Path,
        title: str,
        description: str,
        tags: list[str],
        privacy_status: str = "PUBLIC_TO_EVERYONE",
        publish_at: datetime | None = None,
        publish_mode: str = "INBOX_DRAFT",
    ) -> PublishResult:
        del publish_at  # TikTok Content Posting API publishes immediately or to Inbox draft
        video_bytes = video_path.read_bytes()
        size = len(video_bytes)
        if size == 0:
            raise ValueError("Cannot upload empty video file to TikTok")

        tag_suffix = " ".join(f"#{t.lstrip('#')}" for t in tags[:10] if t.strip())
        clean_title = title.strip()
        clean_desc = description.strip()
        base_caption = clean_desc if clean_desc and clean_title.lower() in clean_desc.lower() else f"{clean_title}\n{clean_desc}".strip()
        caption = f"{base_caption} {tag_suffix}".strip()[:2200]

        is_direct = publish_mode == "DIRECT_POST"
        init_url = TIKTOK_DIRECT_INIT_URL if is_direct else TIKTOK_INBOX_INIT_URL

        payload: dict[str, Any] = {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size,
                "total_chunk_count": 1,
            }
        }
        if is_direct:
            tt_privacy = (
                privacy_status
                if privacy_status in {"PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"}
                else "PUBLIC_TO_EVERYONE"
            )
            payload["post_info"] = {
                "title": caption,
                "privacy_level": tt_privacy,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            }

        client, close_after = self._client()
        try:
            init_resp = client.post(
                init_url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                json=payload,
            )
            init_resp.raise_for_status()
            data = init_resp.json().get("data", {})
            publish_id = str(data.get("publish_id") or "")
            upload_url = str(data["upload_url"])

            put_resp = client.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(size),
                    "Content-Range": f"bytes 0-{size - 1}/{size}",
                },
                content=video_bytes,
            )
            put_resp.raise_for_status()
            return PublishResult(
                remote_post_id=publish_id or "tiktok_uploaded",
                remote_url="https://www.tiktok.com/creator-center/content",
            )
        finally:
            if close_after:
                client.close()
