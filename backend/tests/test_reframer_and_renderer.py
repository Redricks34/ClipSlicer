from __future__ import annotations

from pathlib import Path

from app.services.banner_engine import BannerGeneratorConfig, generate_animated_banner
from app.services.ffmpeg_utils import probe_video
from app.services.reframer import compute_smart_crop_x, track_subject_x_positions
from app.services.renderer import RenderOptions, build_ffmpeg_command, render_clip
from app.services.subtitles import SubtitleSegment, WordTimestamp, generate_ass_subtitles
from tests.conftest import create_synthetic_video


def test_smart_crop_x_clamping_and_smoothing() -> None:
    x0 = compute_smart_crop_x(source_w=1920, source_h=1080, target_aspect=9 / 16, center_x=100.0)
    assert x0 == 0
    x_max = compute_smart_crop_x(source_w=1920, source_h=1080, target_aspect=9 / 16, center_x=1900.0)
    crop_w = int(round(1080 * (9 / 16)))
    assert x_max == 1920 - crop_w


def test_track_subject_positions_on_synthetic_video(tmp_path: Path) -> None:
    vid = tmp_path / "stream.mp4"
    create_synthetic_video(vid, duration_sec=2.0, width=1280, height=720)
    positions = track_subject_x_positions(vid, start_time=0.0, end_time=2.0)
    assert len(positions) >= 1
    assert all(0 <= p <= 1280 for p in positions)


def test_build_ffmpeg_command_places_banner_at_top_for_all_modes(tmp_path: Path) -> None:
    banner_path = tmp_path / "banner.webm"
    ass_path = tmp_path / "subs.ass"
    banner_path.write_bytes(b"fake")
    ass_path.write_text("[Script Info]\n", encoding="utf-8")

    for mode in ("cinema_blur", "cinema_dark", "smart_crop"):
        opts = RenderOptions(
            input_path=tmp_path / "in.mp4",
            output_path=tmp_path / f"out_{mode}.mp4",
            start_time=0.0,
            end_time=3.0,
            crop_mode=mode,
            banner_path=banner_path,
            banner_mime="video/webm",
            banner_width=980,
            banner_height=170,
            banner_top_margin=64,
            banner_opacity=0.95,
            ass_filename=ass_path.name,
            smart_crop_x=300,
        )
        cmd = build_ffmpeg_command(opts)
        joined = " ".join(cmd)
        assert "-stream_loop -1" in joined
        assert "-c:v libvpx-vp9" in joined
        assert "overlay=(W-w)/2:64:shortest=1" in joined
        assert "ass=subs.ass" in joined


def test_render_clip_end_to_end_real_ffmpeg(tmp_path: Path) -> None:
    source_video = tmp_path / "movie.mp4"
    create_synthetic_video(source_video, duration_sec=4.0, width=1280, height=720)

    banner_cfg = BannerGeneratorConfig(
        brand_name="TestVPN",
        headline="Лучший VPN",
        promo_code="TOP1",
        cta_text="GO",
        effect="pulse",
        duration_sec=1.5,
        fps=10,
    )
    banner_res = generate_animated_banner(
        banner_cfg,
        output_video_path=tmp_path / "banner.webm",
        output_preview_path=tmp_path / "banner.png",
    )

    ass_path = tmp_path / "clip.ass"
    segments = [
        SubtitleSegment(
            start=0.2,
            end=2.6,
            text="Проверка караоке субтитров",
            words=[
                WordTimestamp(word="Проверка", start=0.2, end=0.9),
                WordTimestamp(word="караоке", start=0.95, end=1.7),
                WordTimestamp(word="субтитров", start=1.75, end=2.6),
            ],
        )
    ]
    generate_ass_subtitles(segments, output_path=ass_path, preset_name="viral_yellow", crop_mode="cinema_blur")

    out_clip = tmp_path / "final_clip.mp4"
    opts = RenderOptions(
        input_path=source_video,
        output_path=out_clip,
        start_time=0.5,
        end_time=3.5,
        crop_mode="cinema_blur",
        banner_path=banner_res.video_path,
        banner_mime="video/webm",
        banner_width=banner_res.width,
        banner_height=banner_res.height,
        banner_top_margin=64,
        banner_opacity=0.96,
        ass_path=ass_path,
    )
    render_clip(opts)

    assert out_clip.exists()
    info = probe_video(out_clip)
    assert info.width == 1080
    assert info.height == 1920
    assert 2.3 <= info.duration_sec <= 3.7
    assert info.has_audio is True
