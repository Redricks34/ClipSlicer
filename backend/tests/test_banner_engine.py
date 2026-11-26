from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from app.services.banner_engine import (
    BannerGeneratorConfig,
    generate_animated_banner,
    render_banner_frame,
    validate_and_inspect_banner,
)
from app.services.ffmpeg_utils import probe_video
from PIL import Image


@pytest.mark.parametrize("effect", ["pulse", "shimmer", "glow", "marquee", "bounce"])
def test_render_banner_frame_is_rgba_and_animates(effect: str) -> None:
    cfg = BannerGeneratorConfig(
        brand_name="ShieldVPN",
        headline="Быстрый VPN без ограничений",
        promo_code="MOVIE50",
        cta_text="ПОДКЛЮЧИТЬ",
        effect=effect,
        width=980,
        height=170,
    )
    frame_0 = render_banner_frame(cfg, t_norm=0.0)
    frame_mid = render_banner_frame(cfg, t_norm=0.35)

    assert frame_0.mode == "RGBA"
    assert frame_0.size == (980, 170)
    # Corner pixel outside rounded card should be transparent (alpha == 0)
    assert frame_0.getpixel((0, 0))[3] == 0

    arr0 = np.asarray(frame_0)
    arrm = np.asarray(frame_mid)
    assert not np.array_equal(arr0, arrm), f"Effect {effect} produced static frames"


def test_generate_animated_banner_creates_webm_and_preview(tmp_path: Path) -> None:
    logo_path = tmp_path / "logo.png"
    logo_img = Image.new("RGBA", (64, 64), (34, 211, 238, 255))
    logo_img.save(logo_path)

    cfg = BannerGeneratorConfig(
        brand_name="TurboVPN",
        headline="Смотри без тормозов",
        promo_code="FREE30",
        cta_text="ЖМИ",
        effect="shimmer",
        logo_path=str(logo_path),
        duration_sec=1.5,
        fps=12,
    )
    out_video = tmp_path / "banner.webm"
    out_preview = tmp_path / "banner.png"

    result = generate_animated_banner(cfg, output_video_path=out_video, output_preview_path=out_preview)
    assert result.video_path.exists()
    assert result.video_path.stat().st_size > 1000
    assert result.preview_path.exists()

    info = probe_video(result.video_path)
    assert info.width == cfg.width
    assert info.height == cfg.height
    assert info.duration_sec >= 1.0


def test_validate_uploaded_banner_rejects_invalid_formats(tmp_path: Path) -> None:
    bad_file = tmp_path / "evil.exe"
    bad_file.write_bytes(b"MZ12345")
    with pytest.raises(ValueError, match="Unsupported banner format"):
        validate_and_inspect_banner(bad_file)
