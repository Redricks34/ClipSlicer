from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from app.services.analyzer import (
    HeuristicHighlightFinder,
    HybridHighlightAnalyzer,
    LLMHighlightFinder,
    detect_audio_peaks,
    detect_scene_changes,
)
from app.services.downloader import download_from_url, validate_url
from app.services.subtitles import SubtitleSegment, WordTimestamp
from tests.conftest import create_synthetic_video


def test_validate_url_blocks_private_and_non_http() -> None:
    assert validate_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    with pytest.raises(ValueError):
        validate_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_url("http://127.0.0.1:8000/secret")
    with pytest.raises(ValueError):
        validate_url("http://localhost/admin")


def test_download_from_url_invokes_ytdlp(tmp_path: Path) -> None:
    target_dir = tmp_path / "downloads"
    captured_opts: dict = {}
    progress_events: list[tuple[float, str]] = []

    class FakeYDL:
        def __init__(self, opts):
            captured_opts.update(opts)
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            for hook in self.opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 512, "total_bytes": 1024, "speed": 2048})
                hook({"status": "finished"})
            out = target_dir / "sample_video.mp4"
            out.parent.mkdir(parents=True, exist_ok=True)
            create_synthetic_video(out, duration_sec=2.0)
            return {"title": "Funny Movie Scene", "requested_downloads": [{"filepath": str(out)}]}

    with patch("app.services.downloader.yt_dlp.YoutubeDL", FakeYDL):
        result = download_from_url(
            "https://www.youtube.com/watch?v=abc123",
            target_dir,
            proxy="http://host.docker.internal:10808",
            progress_callback=lambda pct, msg: progress_events.append((pct, msg)),
        )

    assert result.file_path.exists()
    assert result.title == "Funny Movie Scene"
    assert captured_opts["proxy"] == "http://host.docker.internal:10808"
    assert any(pct == 50.0 for pct, _ in progress_events)

    import yt_dlp
    from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

    ffmpeg_loc = Path(captured_opts["ffmpeg_location"])
    assert ffmpeg_loc.is_file()
    assert FFmpegPostProcessor(yt_dlp.YoutubeDL({"ffmpeg_location": str(ffmpeg_loc)})).available is True


def test_detect_audio_peaks_and_scene_changes(tmp_path: Path) -> None:
    video_path = tmp_path / "source.mp4"
    create_synthetic_video(video_path, duration_sec=4.0)

    peaks = detect_audio_peaks(video_path, window_sec=1.0)
    assert len(peaks) >= 3
    assert all(0.0 <= p.energy <= 1.0 for p in peaks)

    scenes = detect_scene_changes(video_path, sample_fps=2.0)
    assert isinstance(scenes, list)


def test_heuristic_highlight_finder_produces_valid_clips() -> None:
    segments = [
        SubtitleSegment(
            start=i * 4.0,
            end=i * 4.0 + 3.5,
            text=f"Очень смешная шутка номер {i}?! Да ладно!",
            words=[WordTimestamp(word="Шутка", start=i * 4.0, end=i * 4.0 + 0.8)],
        )
        for i in range(15)
    ]
    finder = HeuristicHighlightFinder()
    clips = finder.find_highlights(
        duration_sec=65.0,
        segments=segments,
        audio_peaks=[],
        scene_changes=[12.0, 35.0, 50.0],
        max_clips=3,
        min_clip_sec=15,
        max_clip_sec=30,
    )
    assert 1 <= len(clips) <= 3
    for clip in clips:
        assert 15.0 <= (clip.end_time - clip.start_time) <= 30.0
        assert 0 <= clip.viral_score <= 100
        assert clip.hook_text


def test_llm_highlight_finder_and_fallback() -> None:
    mock_payload = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "clips": [
                                {
                                    "start": 5.0,
                                    "end": 25.0,
                                    "title": "Неожиданная развязка",
                                    "hook": "Смотри до 20 секунды!",
                                    "reason": "Сильный эмоциональный поворот",
                                    "viral_score": 94,
                                    "hashtags": ["#кино", "#прикол", "#shorts"],
                                }
                            ]
                        }
                    )
                }
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_payload))
    client = httpx.Client(transport=transport)

    llm = LLMHighlightFinder(
        provider="openai",
        api_key="sk-test",
        model="gpt-4o-mini",
        http_client=client,
    )
    segments = [SubtitleSegment(start=4.0, end=26.0, text="Ну ничего себе поворот!", words=[])]
    clips = llm.find_highlights(duration_sec=40.0, segments=segments, max_clips=2, min_clip_sec=15, max_clip_sec=35)
    assert len(clips) == 1
    assert clips[0].title == "Неожиданная развязка"
    assert clips[0].viral_score == 94

    # Fallback when LLM endpoint returns 500
    bad_transport = httpx.MockTransport(lambda req: httpx.Response(500, json={"error": "down"}))
    bad_client = httpx.Client(transport=bad_transport)
    hybrid = HybridHighlightAnalyzer(
        llm_finder=LLMHighlightFinder(provider="openai", api_key="sk-test", model="gpt-4o-mini", http_client=bad_client),
        heuristic_finder=HeuristicHighlightFinder(),
    )
    fallback_clips = hybrid.analyze(
        video_path=None,
        duration_sec=40.0,
        segments=segments,
        max_clips=2,
        min_clip_sec=15,
        max_clip_sec=30,
    )
    assert len(fallback_clips) >= 1
