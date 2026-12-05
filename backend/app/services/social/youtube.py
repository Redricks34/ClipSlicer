from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from app.services.social.base import OAuthTokenBundle, PublishResult

YOUTUBE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
YOUTUBE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"
YOUTUBE_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YOUTUBE_SCOPES = " ".join(
    [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
    ]
)


class YouTubePublisher:
    platform = "youtube"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.client_id = client_id.strip()
        self.client_secret = client_secret.strip()
        self.redirect_uri = redirect_uri.strip()
        self._http_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _client(self) -> tuple[httpx.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx.Client(timeout=120.0), True

    def build_auth_url(self, *, state: str) -> str:
        if not self.client_id:
            raise RuntimeError("YouTube OAuth client_id is not configured")
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": YOUTUBE_SCOPES,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{YOUTUBE_AUTH_URL}?{urlencode(params)}"

    def exchange_code(self, code: str) -> OAuthTokenBundle:
        client, close_after = self._client()
        try:
            resp = client.post(
                YOUTUBE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            resp.raise_for_status()
            tok = resp.json()
            access_token = tok["access_token"]
            refresh_token = tok.get("refresh_token")
            expires_in = int(tok.get("expires_in", 3600))
            expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)

            ch_resp = client.get(
                YOUTUBE_CHANNELS_URL,
                params={"part": "snippet", "mine": "true"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            ch_resp.raise_for_status()
            items = ch_resp.json().get("items") or []
            channel = items[0] if items else {}
            snippet = channel.get("snippet", {})
            thumbs = snippet.get("thumbnails", {})
            avatar = thumbs.get("default", {}).get("url")
            return OAuthTokenBundle(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_at=expires_at,
                scopes=str(tok.get("scope", YOUTUBE_SCOPES)),
                external_id=str(channel.get("id") or "youtube_channel"),
                account_name=str(snippet.get("title") or "YouTube Channel"),
                avatar_url=avatar,
            )
        finally:
            if close_after:
                client.close()

    def refresh_access_token(self, refresh_token: str) -> OAuthTokenBundle:
        client, close_after = self._client()
        try:
            resp = client.post(
                YOUTUBE_TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            resp.raise_for_status()
            tok = resp.json()
            expires_in = int(tok.get("expires_in", 3600))
            return OAuthTokenBundle(
                access_token=tok["access_token"],
                refresh_token=tok.get("refresh_token") or refresh_token,
                expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
                scopes=str(tok.get("scope", YOUTUBE_SCOPES)),
                external_id="",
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
        privacy_status: str = "public",
        publish_at: datetime | None = None,
        publish_mode: str = "DIRECT_POST",
    ) -> PublishResult:
        del publish_mode  # YouTube uses privacy_status + publishAt
        video_bytes = video_path.read_bytes()
        clean_title = title.strip()[:90]
        if "#shorts" not in clean_title.lower():
            clean_title = f"{clean_title} #Shorts"[:100]

        yt_privacy_map = {
            "public": "public",
            "private": "private",
            "unlisted": "unlisted",
            "PUBLIC_TO_EVERYONE": "public",
            "SELF_ONLY": "private",
            "MUTUAL_FOLLOW_FRIENDS": "unlisted",
        }
        status_block: dict[str, Any] = {
            "privacyStatus": yt_privacy_map.get(privacy_status, "public"),
            "selfDeclaredMadeForKids": False,
        }
        if publish_at is not None:
            status_block["privacyStatus"] = "private"
            status_block["publishAt"] = publish_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        tag_suffix = " ".join(f"#{t.lstrip('#')}" for t in tags[:15] if t.strip())
        full_desc = description.strip()
        if tag_suffix and tag_suffix.split()[0].lower() not in full_desc.lower():
            full_desc = f"{full_desc}\n\n{tag_suffix}".strip()

        metadata = {
            "snippet": {
                "title": clean_title,
                "description": full_desc[:4500],
                "tags": [t.lstrip("#") for t in tags[:15]],
                "categoryId": "24",  # Entertainment
            },
            "status": status_block,
        }

        client, close_after = self._client()
        try:
            init_resp = client.post(
                YOUTUBE_UPLOAD_URL,
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Length": str(len(video_bytes)),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=metadata,
            )
            init_resp.raise_for_status()
            upload_url = init_resp.headers["Location"]

            put_resp = client.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(video_bytes)),
                },
                content=video_bytes,
            )
            put_resp.raise_for_status()
            data = put_resp.json()
            video_id = str(data["id"])
            return PublishResult(
                remote_post_id=video_id,
                remote_url=f"https://www.youtube.com/shorts/{video_id}",
            )
        finally:
            if close_after:
                client.close()
