from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.config import Settings
from app.database import get_session_factory, init_db, reset_engine
from app.main import create_app
from app.models import Clip, Project, SocialAccount
from app.security import TokenCipher
from app.services.analyzer import detect_audio_peaks
from app.services.subtitles import SubtitleSegment
from app.services.transcriber import transcribe_video
from fastapi.testclient import TestClient
from tests.conftest import create_synthetic_video


def test_streaming_audio_peaks_and_mkl_malloc_whisper_fallback(tmp_path: Path) -> None:
    vid = tmp_path / "tone.mp4"
    create_synthetic_video(vid, duration_sec=3.0)

    # Verify streaming Popen computes normalized peaks without subprocess.run
    with patch("app.services.analyzer.subprocess.run", side_effect=AssertionError("Must stream via Popen")):
        peaks = detect_audio_peaks(vid, window_sec=1.0)
    assert len(peaks) >= 2
    assert any(p.energy > 0.0 for p in peaks)

    # Verify Whisper mkl_malloc OOM error falls back automatically from small -> tiny
    loaded_models: list[tuple[str, int]] = []

    class TinyFakeModel:
        def transcribe(self, audio_input, **_kwargs):
            return iter([SimpleNamespace(start=0.1, end=0.9, text="Работает", words=[])]), SimpleNamespace(
                duration=1.0
            )

    def fake_loader(model_name: str, device: str, compute_type: str, cpu_threads: int = 4):
        loaded_models.append((model_name, cpu_threads))
        if model_name != "tiny":
            raise RuntimeError("mkl_malloc: failed to allocate memory")
        return TinyFakeModel()

    with (
        patch("app.services.transcriber.WHISPER_AVAILABLE", True),
        patch("app.services.transcriber._load_whisper_model", side_effect=fake_loader),
    ):
        segs = transcribe_video(vid, model_name="small", start_time=0.0, end_time=2.0)

    assert len(segs) == 1
    assert segs[0].text == "Работает"
    assert ("small", 4) in loaded_models
    assert ("tiny", 2) in loaded_models


def test_clip_description_and_configurable_tag_suggestions_with_vpn_banner(
    test_settings: Settings, tmp_path: Path, monkeypatch
) -> None:
    from app.worker import process_project_task

    monkeypatch.setattr(
        "app.worker.transcribe_video",
        lambda *_args, **_kwargs: [
            SubtitleSegment(start=0.5, end=2.5, text="Романенко смешно пошутил!", words=[])
        ],
    )

    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)
    src = tmp_path / "interny_sample.mp4"
    create_synthetic_video(src, duration_sec=6.0, width=640, height=360, fps=12)

    try:
        with TestClient(app) as client:
            cfg_res = client.put(
                "/api/v1/settings",
                json={
                    "auto_generate_tags": True,
                    "auto_include_vpn_tag": True,
                    "default_base_tags": "#shorts, #рек",
                    "vpn_promo_tags": "#vpn, #быстрыйвпн",
                    "default_description_template": "Смотри {project} — {part} ({promo})",
                },
            )
            assert cfg_res.status_code == 200, cfg_res.text

            banner = client.post(
                "/api/v1/banners/generate",
                json={
                    "name": "Banner Template",
                    "brand_name": "TemplateBrand",
                    "headline": "Быстрый доступ",
                    "promo_code": "PROMO30",
                    "duration_sec": 1.0,
                    "fps": 8,
                },
            ).json()

            with patch("app.api.projects._enqueue_project"), src.open("rb") as f:
                proj = client.post(
                    "/api/v1/projects/upload",
                    data={
                        "title": "Интерны лучший момент",
                        "banner_id": banner["id"],
                        "slicing_mode": "blocks",
                        "block_duration_sec": "60",
                        "part_duration_sec": "30",
                        "max_clips": "1",
                    },
                    files={"file": ("interny.mp4", f, "video/mp4")},
                ).json()

            process_project_task(proj["id"], test_settings, queue=None)
            done = client.get(f"/api/v1/projects/{proj['id']}").json()
            assert done["status"] == "completed"
            clip = done["clips"][0]
            assert "Интерны лучший момент" in clip["description"]
            assert "TemplateBrand" in clip["description"]
            tags_lower = [t.lower() for t in clip["hashtags_json"]]
            assert "#shorts" in tags_lower
            assert "#рек" in tags_lower
            assert "#vpn" in tags_lower
            assert "#быстрыйвпн" in tags_lower
            assert "#templatebrand" in tags_lower
            assert "#интерны" in tags_lower

            # Update description & tags directly
            upd = client.patch(
                f"/api/v1/clips/{clip['id']}",
                json={"description": "Новое описание", "hashtags_json": ["#кастом", "#vpn"]},
            )
            assert upd.status_code == 200
            assert upd.json()["description"] == "Новое описание"
            assert upd.json()["hashtags_json"] == ["#кастом", "#vpn"]

            # On-demand tag suggestion reflects updated auto_include_vpn_tag=False
            client.put("/api/v1/settings", json={"auto_include_vpn_tag": False})
            sugg = client.post(f"/api/v1/clips/{clip['id']}/suggest-tags")
            assert sugg.status_code == 200
            s_data = sugg.json()
            assert "#vpn" in [t.lower() for t in s_data["vpn_tags"]]
            assert "#shorts" in [t.lower() for t in s_data["suggested_tags"]]
            assert "#vpn" not in [t.lower() for t in s_data["suggested_tags"]]

            # Apply description & tags across a whole block
            blk = client.post(
                "/api/v1/clips/apply-block-meta",
                json={
                    "project_id": proj["id"],
                    "block_index": clip["block_index"],
                    "description": "Блок: {part}",
                    "hashtags_json": ["#интерны", "#shorts"],
                },
            )
            assert blk.status_code == 200
            assert blk.json()["updated_count"] >= 1
            refetched = client.get(f"/api/v1/projects/{proj['id']}").json()["clips"][0]
            assert refetched["description"].startswith("Блок: Часть ")
    finally:
        reset_engine()


def test_publish_queue_preview_fields_description_and_drag_reorder(
    test_settings: Settings, tmp_path: Path
) -> None:
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    db = get_session_factory(test_settings)()
    try:
        cipher = TokenCipher(test_settings.app_secret_key)
        acc = SocialAccount(
            platform="youtube",
            account_name="YT Preview",
            external_id="UC_PREV",
            access_token_enc=cipher.encrypt("tok"),
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
        proj = Project(title="Preview Show", source_type="upload", status="completed")
        db.add_all([acc, proj])
        db.flush()

        cdir = test_settings.clips_dir / proj.id
        cdir.mkdir(parents=True, exist_ok=True)
        clips: list[Clip] = []
        for idx in (1, 2):
            mp4 = cdir / f"clip{idx}.mp4"
            jpg = cdir / f"clip{idx}.jpg"
            mp4.write_bytes(b"mp4-bytes")
            jpg.write_bytes(b"jpg-bytes")
            c = Clip(
                project_id=proj.id,
                title=f"Отрывок {idx}",
                description="Смешной отрывок",
                hashtags_json=["#интерны", "#vpn"],
                start_time=(idx - 1) * 30.0,
                end_time=idx * 30.0,
                block_index=1,
                part_index=idx,
                part_total=2,
                output_path=str(mp4),
                thumbnail_path=str(jpg),
                status="ready",
            )
            db.add(c)
            clips.append(c)
        db.commit()
        clip_ids = [c.id for c in clips]
        acc_id = acc.id
    finally:
        db.close()

    try:
        with TestClient(app) as client:
            start_at = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
            jobs = client.post(
                "/api/v1/publications/batch",
                json={
                    "clip_ids": clip_ids,
                    "account_ids": [acc_id],
                    "interval_minutes": 45,
                    "start_at": start_at.isoformat(),
                },
            ).json()
            assert len(jobs) == 2

            listed = client.get("/api/v1/publications").json()
            assert listed[0]["description"] == "Смешной отрывок"
            assert listed[0]["clip_thumbnail_url"].endswith(".jpg")
            assert listed[0]["clip_media_url"].endswith(".mp4")
            assert listed[0]["clip_duration_sec"] == 30.0
            assert listed[0]["block_index"] == 1
            assert listed[0]["part_index"] == 1
            assert listed[0]["part_total"] == 2

            # Update job description & tags
            patched = client.patch(
                f"/api/v1/publications/{jobs[0]['id']}",
                json={"description": "Новое описание в очереди", "tags_json": ["#новое", "#shorts"]},
            )
            assert patched.status_code == 200
            assert patched.json()["description"] == "Новое описание в очереди"
            assert patched.json()["tags_json"] == ["#новое", "#shorts"]

            # Reorder (simulate drag-and-drop swap)
            reordered = client.post(
                "/api/v1/publications/reorder",
                json={"job_ids": [jobs[1]["id"], jobs[0]["id"]]},
            ).json()
            assert reordered[0]["id"] == jobs[1]["id"]
            assert reordered[0]["queue_order"] == 0
            assert reordered[0]["scheduled_at"] < reordered[1]["scheduled_at"]
    finally:
        reset_engine()


def test_whisper_cuda_failure_remembers_cpu_fallback(monkeypatch, tmp_path: Path) -> None:
    import numpy as np
    from app.services import transcriber

    vid = tmp_path / "sample.mp4"
    vid.write_bytes(b"0" * 100)

    seen_devices: list[str] = []

    class FakeModel:
        def __init__(self, device: str) -> None:
            self.device = device

        def transcribe(self, *_args, **_kwargs):
            if self.device == "cuda":
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            seg = type("Seg", (), {"start": 0.0, "end": 1.0, "text": "Привет мир", "words": []})()
            return iter([seg]), type("Info", (), {"duration": 1.0})()

    transcriber._load_whisper_model.cache_clear()
    transcriber._has_cuda_whisper_libs.cache_clear()
    monkeypatch.setattr(transcriber, "_cuda_runtime_failed", False)
    monkeypatch.setattr(transcriber, "_has_cuda_whisper_libs", lambda: True)
    monkeypatch.setattr(transcriber, "WHISPER_AVAILABLE", True)
    monkeypatch.setattr(transcriber, "_decode_audio_pcm16k", lambda *_a, **_kw: np.ones(16000, dtype=np.float32))
    monkeypatch.setattr(
        transcriber,
        "WhisperModel",
        lambda _name, device="cpu", **_kw: (seen_devices.append(device), FakeModel(device))[1],
    )

    segs1 = transcriber.transcribe_video(vid, device="cuda", compute_type="float16")
    segs2 = transcriber.transcribe_video(vid, device="cuda", compute_type="float16")
    assert segs1 and segs1[0].text == "Привет мир"
    assert segs2 and segs2[0].text == "Привет мир"
    assert seen_devices == ["cuda", "cpu"]
    transcriber._load_whisper_model.cache_clear()


def test_startup_recovery_marks_stale_transcribing_project_failed(test_settings: Settings) -> None:
    reset_engine()
    init_db(test_settings)
    db = get_session_factory(test_settings)()
    try:
        proj = Project(title="Frozen Show", source_type="url", status="transcribing", progress_pct=44)
        db.add(proj)
        db.commit()
        proj_id = proj.id
    finally:
        db.close()

    try:
        app = create_app(settings_override=test_settings, enable_scheduler=False)
        with TestClient(app) as client:
            res = client.get("/api/v1/projects").json()
            found = next(item for item in res if item["id"] == proj_id)
            assert found["status"] == "failed"
            assert "Повторить обработку" in (found["error_message"] or "")
    finally:
        reset_engine()
