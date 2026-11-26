from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings
from app.config import Settings
from app.database import get_db
from app.models import PublicationJob, SocialAccount
from app.schemas import (
    BatchScheduleRequest,
    OAuthUrlOut,
    PublicationJobOut,
    PublicationRequest,
    SocialAccountOut,
    SocialAccountUpdateRequest,
)
from app.security import TokenCipher, generate_pkce_pair, sign_oauth_state, verify_oauth_state
from app.services.publisher import PublicationService

router = APIRouter(tags=["social"])


def _serialize_account(acc: SocialAccount) -> SocialAccountOut:
    return SocialAccountOut(
        id=acc.id,
        platform=acc.platform,
        account_name=acc.account_name,
        external_id=acc.external_id,
        avatar_url=acc.avatar_url,
        tiktok_publish_mode=acc.tiktok_publish_mode,
        expires_at=acc.expires_at,
        created_at=acc.created_at,
    )


def _serialize_job(job: PublicationJob) -> PublicationJobOut:
    return PublicationJobOut(
        id=job.id,
        clip_id=job.clip_id,
        account_id=job.account_id,
        platform=job.platform,
        title=job.title,
        description=job.description,
        tags_json=list(job.tags_json or []),
        privacy_status=job.privacy_status,
        scheduled_at=job.scheduled_at,
        status=job.status,
        attempts=job.attempts,
        remote_post_id=job.remote_post_id,
        remote_url=job.remote_url,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _upsert_account(db: Session, settings: Settings, platform: str, bundle) -> SocialAccount:
    cipher = TokenCipher(settings.app_secret_key)
    stmt = select(SocialAccount).where(
        SocialAccount.platform == platform,
        SocialAccount.external_id == bundle.external_id,
    )
    existing = db.scalar(stmt)
    if existing is None:
        existing = SocialAccount(
            platform=platform,
            account_name=bundle.account_name,
            external_id=bundle.external_id,
            avatar_url=bundle.avatar_url,
            access_token_enc=cipher.encrypt(bundle.access_token),
            refresh_token_enc=cipher.encrypt(bundle.refresh_token) if bundle.refresh_token else None,
            expires_at=bundle.expires_at,
            scopes=bundle.scopes,
            tiktok_publish_mode="INBOX_DRAFT",
        )
        db.add(existing)
    else:
        existing.account_name = bundle.account_name
        existing.avatar_url = bundle.avatar_url
        existing.access_token_enc = cipher.encrypt(bundle.access_token)
        if bundle.refresh_token:
            existing.refresh_token_enc = cipher.encrypt(bundle.refresh_token)
        existing.expires_at = bundle.expires_at
        existing.scopes = bundle.scopes
    db.commit()
    db.refresh(existing)
    return existing


@router.get("/social/accounts", response_model=list[SocialAccountOut])
def list_accounts(db: Session = Depends(get_db)) -> list[SocialAccountOut]:
    rows = db.scalars(select(SocialAccount).order_by(SocialAccount.created_at.desc())).all()
    return [_serialize_account(a) for a in rows]


@router.patch("/social/accounts/{account_id}", response_model=SocialAccountOut)
def update_account(
    account_id: str,
    body: SocialAccountUpdateRequest,
    db: Session = Depends(get_db),
) -> SocialAccountOut:
    acc = db.get(SocialAccount, account_id)
    if acc is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    acc.tiktok_publish_mode = body.tiktok_publish_mode
    db.commit()
    db.refresh(acc)
    return _serialize_account(acc)


@router.delete("/social/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: str, db: Session = Depends(get_db)) -> None:
    acc = db.get(SocialAccount, account_id)
    if acc is None:
        raise HTTPException(status_code=404, detail="Social account not found")
    db.delete(acc)
    db.commit()


@router.get("/social/youtube/auth-url", response_model=OAuthUrlOut)
def youtube_auth_url(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OAuthUrlOut:
    pub = PublicationService(db, settings).build_youtube_publisher()
    if not pub.client_id:
        raise HTTPException(status_code=400, detail="YouTube Client ID не настроен в Настройках")
    state = sign_oauth_state({"platform": "youtube"}, secret=settings.app_secret_key)
    return OAuthUrlOut(platform="youtube", auth_url=pub.build_auth_url(state=state))


@router.get("/social/youtube/callback")
def youtube_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    try:
        payload = verify_oauth_state(state, secret=settings.app_secret_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.get("platform") != "youtube":
        raise HTTPException(status_code=400, detail="OAuth state platform mismatch")

    pub = PublicationService(db, settings).build_youtube_publisher()
    bundle = pub.exchange_code(code)
    acc = _upsert_account(db, settings, "youtube", bundle)
    return HTMLResponse(
        f"<html><body><h3>YouTube канал '{acc.account_name}' подключён!</h3>"
        "<p>Можно закрыть эту вкладку и вернуться в AutoTTVideo.</p></body></html>"
    )


@router.get("/social/tiktok/auth-url", response_model=OAuthUrlOut)
def tiktok_auth_url(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OAuthUrlOut:
    pub = PublicationService(db, settings).build_tiktok_publisher()
    if not pub.client_key:
        raise HTTPException(status_code=400, detail="TikTok Client Key не настроен в Настройках")
    verifier, challenge = generate_pkce_pair()
    state = sign_oauth_state({"platform": "tiktok", "verifier": verifier}, secret=settings.app_secret_key)
    return OAuthUrlOut(platform="tiktok", auth_url=pub.build_auth_url(state=state, code_challenge=challenge))


@router.get("/social/tiktok/callback")
def tiktok_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    try:
        payload = verify_oauth_state(state, secret=settings.app_secret_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.get("platform") != "tiktok":
        raise HTTPException(status_code=400, detail="OAuth state platform mismatch")

    verifier = str(payload.get("verifier") or "")
    pub = PublicationService(db, settings).build_tiktok_publisher()
    bundle = pub.exchange_code(code, code_verifier=verifier)
    acc = _upsert_account(db, settings, "tiktok", bundle)
    return HTMLResponse(
        f"<html><body><h3>TikTok аккаунт '{acc.account_name}' подключён!</h3>"
        "<p>Можно закрыть эту вкладку и вернуться в AutoTTVideo.</p></body></html>"
    )


@router.get("/publications", response_model=list[PublicationJobOut])
def list_publications(db: Session = Depends(get_db)) -> list[PublicationJobOut]:
    rows = db.scalars(select(PublicationJob).order_by(PublicationJob.created_at.desc())).all()
    return [_serialize_job(j) for j in rows]


@router.post("/publications", response_model=PublicationJobOut, status_code=status.HTTP_201_CREATED)
def create_publication(
    body: PublicationRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PublicationJobOut:
    svc = PublicationService(db, settings)
    try:
        job = svc.schedule_single(
            clip_id=body.clip_id,
            account_id=body.account_id,
            title=body.title,
            description=body.description,
            tags=body.tags,
            privacy_status=body.privacy_status,
            scheduled_at=datetime.now(UTC) if body.publish_now else body.scheduled_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if body.publish_now:
        job = svc.execute_job(job)
    return _serialize_job(job)


@router.post("/publications/batch", response_model=list[PublicationJobOut], status_code=status.HTTP_201_CREATED)
def batch_schedule_publications(
    body: BatchScheduleRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[PublicationJobOut]:
    svc = PublicationService(db, settings)
    jobs = svc.schedule_batch(
        clip_ids=body.clip_ids,
        account_ids=body.account_ids,
        start_at=body.start_at,
        interval_hours=body.interval_hours,
        privacy_status=body.privacy_status,
        description_template=body.description_template,
    )
    return [_serialize_job(j) for j in jobs]


@router.post("/publications/{job_id}/publish-now", response_model=PublicationJobOut)
def publish_job_now(
    job_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PublicationJobOut:
    job = db.get(PublicationJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Publication job not found")
    svc = PublicationService(db, settings)
    job = svc.execute_job(job)
    return _serialize_job(job)


@router.post("/publications/{job_id}/cancel", response_model=PublicationJobOut)
def cancel_publication_job(job_id: str, db: Session = Depends(get_db)) -> PublicationJobOut:
    job = db.get(PublicationJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Publication job not found")
    job.status = "cancelled"
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


@router.post("/publications/{job_id}/retry", response_model=PublicationJobOut)
def retry_publication_job(
    job_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PublicationJobOut:
    job = db.get(PublicationJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Publication job not found")
    job.attempts = 0
    job.error_message = None
    job.status = "scheduled"
    job.scheduled_at = datetime.now(UTC)
    db.commit()
    job = PublicationService(db, settings).execute_job(job)
    return _serialize_job(job)
