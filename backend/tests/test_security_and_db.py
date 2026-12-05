from __future__ import annotations

import hashlib

import pytest
from app.config import Settings
from app.models import AppSetting, Banner, Clip, Project, PublicationJob, SocialAccount
from app.security import TokenCipher, generate_pkce_pair, sign_oauth_state, verify_oauth_state
from cryptography.fernet import InvalidToken


def test_settings_defaults_and_paths(tmp_storage: object) -> None:
    s = Settings(_env_file=None, storage_dir=str(tmp_storage))
    assert s.app_name == "ClipSlicer"
    assert s.is_sqlite is True
    assert s.storage_path.exists()
    assert s.banners_dir.name == "banners"


def test_token_cipher_roundtrip_and_isolation() -> None:
    c1 = TokenCipher("first-secret-key")
    c2 = TokenCipher("second-secret-key")

    token = "ya29.a0AfH6SMBx-secret-access-token"
    encrypted = c1.encrypt(token)
    assert encrypted != token
    assert c1.decrypt(encrypted) == token

    with pytest.raises(InvalidToken):
        c2.decrypt(encrypted)


def test_pkce_pair_and_oauth_state() -> None:
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43
    assert len(challenge) >= 43
    assert verifier != challenge

    tt_verifier, tt_challenge = generate_pkce_pair(challenge_encoding="hex")
    assert tt_challenge == hashlib.sha256(tt_verifier.encode("ascii")).hexdigest()
    assert len(tt_challenge) == 64

    secret = "oauth-signing-secret"
    state = sign_oauth_state({"platform": "tiktok", "verifier": verifier}, secret=secret)
    payload = verify_oauth_state(state, secret=secret, max_age_seconds=300)
    assert payload["platform"] == "tiktok"
    assert payload["verifier"] == verifier

    with pytest.raises(ValueError):
        verify_oauth_state(state, secret="wrong-secret", max_age_seconds=300)


def test_database_models_and_cascade_delete(db_session) -> None:
    banner = Banner(
        name="FastVPN Top",
        source_type="generated",
        file_path="banners/fastvpn.webm",
        preview_path="banners/fastvpn.png",
        width=980,
        height=170,
        top_margin=64,
        opacity=0.95,
        config_json={"brand_name": "FastVPN", "promo_code": "CLIP20"},
    )
    db_session.add(banner)
    db_session.flush()

    project = Project(
        title="Funny Movie Cut",
        source_type="url",
        source_url="https://example.com/movie.mp4",
        crop_mode="cinema_blur",
        subtitle_preset="viral_yellow",
        language="ru",
        banner_id=banner.id,
        status="queued",
    )
    db_session.add(project)
    db_session.flush()

    clip = Clip(
        project_id=project.id,
        banner_id=banner.id,
        title="Epic Joke",
        hook_text="Wait for the ending!",
        reason="High laughter and punchline",
        viral_score=92,
        start_time=12.5,
        end_time=44.0,
        crop_mode="cinema_blur",
        subtitle_preset="viral_yellow",
        subtitles_json=[{"start": 0.0, "end": 1.5, "text": "Привет мир", "words": []}],
        hashtags_json=["#shorts", "#vpn"],
        status="pending",
    )
    db_session.add(clip)
    db_session.flush()

    account = SocialAccount(
        platform="youtube",
        account_name="PromoChannel",
        external_id="UC12345",
        access_token_enc="enc_acc",
        refresh_token_enc="enc_ref",
        tiktok_publish_mode="INBOX_DRAFT",
    )
    db_session.add(account)
    db_session.flush()

    job = PublicationJob(
        clip_id=clip.id,
        account_id=account.id,
        platform="youtube",
        title="Epic Joke #Shorts",
        description="Use code CLIP20",
        tags_json=["shorts", "movie"],
        privacy_status="public",
        status="scheduled",
    )
    setting = AppSetting(key="llm_provider", value_encrypted=False, value="none")
    db_session.add_all([job, setting])
    db_session.commit()

    assert db_session.query(Project).count() == 1
    assert db_session.query(Clip).count() == 1
    assert db_session.query(PublicationJob).count() == 1

    # Deleting project should cascade to clips and publication jobs
    db_session.delete(project)
    db_session.commit()

    assert db_session.query(Project).count() == 0
    assert db_session.query(Clip).count() == 0
    assert db_session.query(PublicationJob).count() == 0
    # Banner and SocialAccount remain intact
    assert db_session.query(Banner).count() == 1
    assert db_session.query(SocialAccount).count() == 1
