from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AppSetting, Clip, PublicationJob, SocialAccount
from app.security import TokenCipher
from app.services.social.tiktok import TikTokPublisher
from app.services.social.youtube import YouTubePublisher

logger = logging.getLogger(__name__)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class PublicationService:
    """Manages OAuth credentials, scheduled publication queues, retries, and autopilot."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.cipher = TokenCipher(settings.app_secret_key)

    def _get_setting(self, key: str, default: str = "") -> str:
        row = self.db.get(AppSetting, key)
        if row is None or not row.value:
            return default
        if row.value_encrypted:
            try:
                return self.cipher.decrypt(row.value)
            except Exception:
                return default
        return row.value

    def build_youtube_publisher(self) -> YouTubePublisher:
        return YouTubePublisher(
            client_id=self._get_setting("youtube_client_id", self.settings.youtube_client_id),
            client_secret=self._get_setting("youtube_client_secret", self.settings.youtube_client_secret),
            redirect_uri=self._get_setting("youtube_redirect_uri", self.settings.youtube_redirect_uri),
        )

    def build_tiktok_publisher(self) -> TikTokPublisher:
        return TikTokPublisher(
            client_key=self._get_setting("tiktok_client_key", self.settings.tiktok_client_key),
            client_secret=self._get_setting("tiktok_client_secret", self.settings.tiktok_client_secret),
            redirect_uri=self._get_setting("tiktok_redirect_uri", self.settings.tiktok_redirect_uri),
        )

    def schedule_single(
        self,
        *,
        clip_id: str,
        account_id: str,
        title: str | None = None,
        description: str = "",
        tags: list[str] | None = None,
        privacy_status: str = "public",
        scheduled_at: datetime | None = None,
    ) -> PublicationJob:
        clip = self.db.get(Clip, clip_id)
        if clip is None:
            raise ValueError("Clip not found")
        account = self.db.get(SocialAccount, account_id)
        if account is None:
            raise ValueError("Social account not found")

        job = PublicationJob(
            clip_id=clip.id,
            account_id=account.id,
            platform=account.platform,
            title=(title or clip.title)[:200],
            description=description or clip.hook_text or clip.title,
            tags_json=tags if tags is not None else list(clip.hashtags_json or []),
            privacy_status=privacy_status,
            scheduled_at=_ensure_utc(scheduled_at) or datetime.now(UTC),
            status="scheduled",
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def schedule_batch(
        self,
        *,
        clip_ids: list[str],
        account_ids: list[str],
        start_at: datetime | None = None,
        interval_hours: int = 3,
        privacy_status: str = "public",
        description_template: str = "",
    ) -> list[PublicationJob]:
        base = _ensure_utc(start_at) or datetime.now(UTC)
        created: list[PublicationJob] = []
        for idx, clip_id in enumerate(clip_ids):
            clip = self.db.get(Clip, clip_id)
            if clip is None:
                continue
            slot_time = base + timedelta(hours=max(0, idx * interval_hours))
            for account_id in account_ids:
                account = self.db.get(SocialAccount, account_id)
                if account is None:
                    continue
                desc = description_template.strip() or clip.hook_text or clip.title
                job = PublicationJob(
                    clip_id=clip.id,
                    account_id=account.id,
                    platform=account.platform,
                    title=clip.title[:200],
                    description=desc,
                    tags_json=list(clip.hashtags_json or []),
                    privacy_status=privacy_status,
                    scheduled_at=slot_time,
                    status="scheduled",
                )
                self.db.add(job)
                created.append(job)
        self.db.commit()
        for job in created:
            self.db.refresh(job)
        return created

    def execute_job(
        self,
        job: PublicationJob,
        *,
        publisher_overrides: dict[str, Any] | None = None,
    ) -> PublicationJob:
        clip = self.db.get(Clip, job.clip_id)
        account = self.db.get(SocialAccount, job.account_id)
        if clip is None or account is None or not clip.output_path:
            job.status = "failed"
            job.error_message = "Missing clip video or connected account"
            self.db.commit()
            return job

        video_path = Path(clip.output_path)
        if not video_path.exists():
            job.status = "failed"
            job.error_message = f"Clip file missing: {video_path}"
            self.db.commit()
            return job

        publishers = {
            "youtube": self.build_youtube_publisher(),
            "tiktok": self.build_tiktok_publisher(),
        }
        if publisher_overrides:
            publishers.update(publisher_overrides)

        publisher = publishers.get(account.platform)
        if publisher is None:
            job.status = "failed"
            job.error_message = f"Unsupported platform: {account.platform}"
            self.db.commit()
            return job

        job.status = "publishing"
        job.attempts += 1
        self.db.commit()

        try:
            access_token = self.cipher.decrypt(account.access_token_enc)
            exp = _ensure_utc(account.expires_at)
            if exp is not None and exp <= datetime.now(UTC) + timedelta(minutes=2) and account.refresh_token_enc:
                refresh_tok = self.cipher.decrypt(account.refresh_token_enc)
                refreshed = publisher.refresh_access_token(refresh_tok)
                access_token = refreshed.access_token
                account.access_token_enc = self.cipher.encrypt(refreshed.access_token)
                if refreshed.refresh_token:
                    account.refresh_token_enc = self.cipher.encrypt(refreshed.refresh_token)
                account.expires_at = refreshed.expires_at
                self.db.commit()

            result = publisher.upload_video(
                access_token=access_token,
                video_path=video_path,
                title=job.title,
                description=job.description,
                tags=list(job.tags_json or []),
                privacy_status=job.privacy_status,
                publish_mode=account.tiktok_publish_mode,
            )
            job.status = "published"
            job.remote_post_id = result.remote_post_id
            job.remote_url = result.remote_url
            job.error_message = None
            job.next_retry_at = None
        except Exception as exc:
            logger.exception("Publication job %s failed", job.id)
            job.error_message = str(exc)[:1000]
            if job.attempts < 3:
                job.status = "scheduled"
                delay_min = 5 * (2 ** (job.attempts - 1))
                job.next_retry_at = datetime.now(UTC) + timedelta(minutes=delay_min)
                job.scheduled_at = job.next_retry_at
            else:
                job.status = "failed"
        self.db.commit()
        self.db.refresh(job)
        return job

    def run_due_jobs(self, *, publisher_overrides: dict[str, Any] | None = None) -> int:
        now = datetime.now(UTC)
        stmt = select(PublicationJob).where(PublicationJob.status == "scheduled")
        jobs = list(self.db.scalars(stmt).all())
        count = 0
        for job in jobs:
            sched = _ensure_utc(job.scheduled_at)
            if sched is None or sched <= now:
                self.execute_job(job, publisher_overrides=publisher_overrides)
                count += 1
        return count
