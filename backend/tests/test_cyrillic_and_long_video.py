from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

from app.database import init_db, reset_engine
from app.main import create_app
from app.services.downloader import download_from_url
from app.services.ffmpeg_utils import probe_video
from fastapi.testclient import TestClient
from tests.conftest import create_synthetic_video


def test_probe_video_handles_cyrillic_filename_and_utf8_bytes(tmp_path: Path) -> None:
    vid = tmp_path / "Интерны： 4 Сезон, Серии 25, 26, 27.mp4"
    create_synthetic_video(vid, duration_sec=2.0, width=640, height=360)

    info = probe_video(vid)
    assert info.width == 640
    assert info.height == 360
    assert info.has_audio is True

    # Simulate UTF-8 bytes containing 0x98 (invalid in cp1251) in ffmpeg stderr
    orig_run = subprocess.run

    def fake_run(cmd, *args, **kwargs):
        if len(cmd) >= 2 and cmd[1] == "-i":
            assert kwargs.get("encoding") == "utf-8"
            assert kwargs.get("errors") == "replace"
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout="",
                stderr="Input #0, mov: title : Интерны\n  Duration: 00:00:02.00\n  Audio: aac",
            )
        return orig_run(cmd, *args, **kwargs)

    with (
        patch("app.services.ffmpeg_utils.get_ffprobe_bin", return_value=None),
        patch("app.services.ffmpeg_utils.subprocess.run", side_effect=fake_run),
    ):
        info2 = probe_video(vid)
    assert info2.duration_sec == 2.0
    assert info2.has_audio is True


def test_download_from_url_uses_ascii_disk_filename(tmp_path: Path) -> None:
    target_dir = tmp_path / "uploads"

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            assert "%(title)" not in self.opts["outtmpl"]
            out = Path(self.opts["outtmpl"].replace("%(ext)s", "mp4"))
            create_synthetic_video(out, duration_sec=1.5)
            return {"title": "Интерны： Серия 25", "requested_downloads": [{"filepath": str(out)}]}

    with patch("app.services.downloader.yt_dlp.YoutubeDL", FakeYDL):
        res = download_from_url("https://www.youtube.com/watch?v=abc123", target_dir)

    assert res.title == "Интерны： Серия 25"
    assert res.file_path.exists()
    assert res.file_path.name.isascii()


def test_transcribe_video_supports_window_slice_and_progress(tmp_path: Path) -> None:
    from types import SimpleNamespace

    import numpy as np
    from app.services.transcriber import _decode_audio_pcm16k, transcribe_video

    vid = tmp_path / "long_show.mp4"
    create_synthetic_video(vid, duration_sec=4.0)

    pcm = _decode_audio_pcm16k(vid, start_time=1.5, end_time=3.5)
    assert isinstance(pcm, np.ndarray)
    assert pcm.ndim == 1
    assert pcm.dtype == np.float32
    assert 28000 <= pcm.size <= 36000
    assert float(np.max(np.abs(pcm))) <= 1.0

    seen_calls: list[np.ndarray] = []
    progress_calls: list[tuple[float, float]] = []

    class FakeModel:
        def transcribe(self, audio_input, **_kwargs):
            assert isinstance(audio_input, np.ndarray)
            assert audio_input.dtype == np.float32
            seen_calls.append(audio_input)
            segs = [
                SimpleNamespace(
                    start=0.2,
                    end=1.2,
                    text="Смешной момент",
                    words=[
                        SimpleNamespace(word="Смешной", start=0.2, end=0.7),
                        SimpleNamespace(word="момент", start=0.7, end=1.2),
                    ],
                )
            ]
            return iter(segs), SimpleNamespace(duration=2.0)

    with (
        patch("app.services.transcriber.WHISPER_AVAILABLE", True),
        patch("app.services.transcriber._load_whisper_model", return_value=FakeModel()),
        patch(
            "faster_whisper.audio.decode_audio",
            side_effect=AssertionError("decode_audio must not be called"),
        ),
    ):
        segs = transcribe_video(
            vid,
            start_time=1.5,
            end_time=3.5,
            progress_callback=lambda done, total: progress_calls.append((done, total)),
        )

    assert len(seen_calls) == 1
    assert len(segs) == 1
    assert segs[0].start == 1.7  # shifted by +1.5s
    assert segs[0].end == 2.7
    assert progress_calls == [(1.2, 2.0)]


def test_worker_reuses_cached_url_video_and_safe_delete(test_settings, tmp_path: Path) -> None:
    from app.database import get_session_factory
    from app.models import Project
    from app.services.subtitles import SubtitleSegment
    from app.worker import process_project_task

    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    test_settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    cached_src = test_settings.uploads_dir / "cached_orig.mp4"
    create_synthetic_video(cached_src, duration_sec=6.0)
    assert cached_src.stat().st_size > 1024

    url = "https://www.youtube.com/watch?v=_yIbKw1z_D0"
    db = get_session_factory(test_settings)()
    try:
        failed_proj = Project(
            id="proj-failed-1",
            title="Интерны",
            source_type="url",
            source_url=url,
            source_path=str(cached_src),
            status="failed",
            progress_pct=100,
        )
        new_proj = Project(
            id="proj-new-2",
            title="Видео по ссылке",
            source_type="url",
            source_url=url,
            source_path=None,
            crop_mode="cinema_blur",
            subtitle_preset="clean_white",
            language="ru",
            max_clips=1,
            min_clip_sec=2,
            max_clip_sec=5,
            status="queued",
            progress_pct=5,
        )
        db.add_all([failed_proj, new_proj])
        db.commit()
    finally:
        db.close()

    try:
        with (
            patch(
                "app.worker.download_from_url",
                side_effect=AssertionError("Should reuse cached local video"),
            ),
            patch(
                "app.worker.transcribe_video",
                return_value=[SubtitleSegment(start=0.2, end=1.2, text="Привет мир", words=[])],
            ),
        ):
            process_project_task("proj-new-2", test_settings, queue=None)

        db2 = get_session_factory(test_settings)()
        try:
            refreshed = db2.get(Project, "proj-new-2")
            assert refreshed is not None
            assert refreshed.status == "completed"
            assert refreshed.title == "Интерны"
            assert refreshed.source_path is not None
            reused_path = Path(refreshed.source_path)
            assert reused_path.exists()
            assert len(refreshed.clips) >= 1
        finally:
            db2.close()

        with TestClient(app) as client:
            del_resp = client.delete("/api/v1/projects/proj-failed-1")
            assert del_resp.status_code == 204

        assert reused_path.exists()
    finally:
        reset_engine()


def test_delete_project_removes_source_upload_file(test_settings, tmp_path: Path) -> None:
    reset_engine()
    init_db(test_settings)
    app = create_app(settings_override=test_settings, enable_scheduler=False)

    src = tmp_path / "sample.mp4"
    create_synthetic_video(src, duration_sec=2.0)

    try:
        with TestClient(app) as client:
            with patch("app.api.projects._enqueue_project"):
                with src.open("rb") as f:
                    resp = client.post(
                        "/api/v1/projects/upload",
                        data={"title": "Cleanup Test"},
                        files={"file": ("Интерны.mp4", f, "video/mp4")},
                    )
            assert resp.status_code == 201
            project_id = resp.json()["id"]
            uploaded_files = list(test_settings.uploads_dir.glob("*.mp4"))
            assert len(uploaded_files) == 1

            del_resp = client.delete(f"/api/v1/projects/{project_id}")
            assert del_resp.status_code == 204
            assert list(test_settings.uploads_dir.glob("*.mp4")) == []
    finally:
        reset_engine()
