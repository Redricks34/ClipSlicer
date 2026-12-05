from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.services.ffmpeg_utils import get_ffmpeg_bin, probe_video, subprocess_window_kwargs

ALLOWED_BANNER_EXTENSIONS = {".mp4", ".webm", ".mov", ".gif", ".png", ".webp"}
SUPPORTED_EFFECTS = ("pulse", "shimmer", "glow", "marquee", "bounce", "none")
SUPPORTED_LAYER_ANIMATIONS = ("none", "float", "pulse", "spin", "swing", "slide_in", "shake", "blink")


@dataclass(slots=True)
class BannerLayerConfig:
    id: str
    name: str
    image_path: str
    x_pct: float = 50.0
    y_pct: float = 50.0
    scale_pct: float = 70.0
    opacity: float = 1.0
    animation: str = "float"


@dataclass(slots=True)
class BannerGeneratorConfig:
    brand_name: str = "Template"
    headline: str = "Ваш рекламный текст или оффер"
    promo_code: str = "PROMO30"
    cta_text: str = "ПЕРЕЙТИ"
    primary_color: str = "#111114"
    secondary_color: str = "#27272A"
    accent_color: str = "#F4F4F5"
    text_color: str = "#FAFAFA"
    effect: str = "shimmer"
    width: int = 980
    height: int = 170
    top_margin: int = 64
    placement_x: int | None = None
    opacity: float = 0.96
    duration_sec: float = 3.0
    fps: int = 20
    logo_path: str | None = None
    show_background: bool = True
    show_cta: bool = True
    border_radius: int = 28
    layers: list[BannerLayerConfig] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BannerGeneratorConfig:
        raw_layers = data.get("layers") or []
        parsed_layers = [
            BannerLayerConfig(
                id=str(layer.get("id", f"layer-{idx}")),
                name=str(layer.get("name", "Слой")),
                image_path=str(layer.get("image_path", "")),
                x_pct=float(layer.get("x_pct", 50.0)),
                y_pct=float(layer.get("y_pct", 50.0)),
                scale_pct=float(layer.get("scale_pct", 70.0)),
                opacity=float(layer.get("opacity", 1.0)),
                animation=str(layer.get("animation", "float")),
            )
            for idx, layer in enumerate(raw_layers)
            if isinstance(layer, dict) and layer.get("image_path")
        ]
        px = data.get("placement_x")
        return cls(
            brand_name=str(data.get("brand_name", "Template")),
            headline=str(data.get("headline", "Ваш рекламный текст или оффер")),
            promo_code=str(data.get("promo_code", "PROMO30")),
            cta_text=str(data.get("cta_text", "ПЕРЕЙТИ")),
            primary_color=str(data.get("primary_color", "#111114")),
            secondary_color=str(data.get("secondary_color", "#27272A")),
            accent_color=str(data.get("accent_color", "#F4F4F5")),
            text_color=str(data.get("text_color", "#FAFAFA")),
            effect=str(data.get("effect", "shimmer")),
            width=int(data.get("width", 980)),
            height=int(data.get("height", 170)),
            top_margin=int(data.get("top_margin", 64)),
            placement_x=int(px) if px is not None else None,
            opacity=float(data.get("opacity", 0.96)),
            duration_sec=float(data.get("duration_sec", 3.0)),
            fps=int(data.get("fps", 20)),
            logo_path=data.get("logo_path"),
            show_background=bool(data.get("show_background", True)),
            show_cta=bool(data.get("show_cta", True)),
            border_radius=int(data.get("border_radius", 28)),
            layers=parsed_layers,
        )


@dataclass(slots=True)
class GeneratedBannerResult:
    video_path: Path
    preview_path: Path
    width: int
    height: int


def _hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (15, 23, 42)) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        return default
    try:
        return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    except ValueError:
        return default


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/tahomabd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _contrast_text(rgb: tuple[int, int, int]) -> tuple[int, int, int, int]:
    luminance = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255.0
    return (15, 23, 42, 255) if luminance > 0.58 else (255, 255, 255, 255)


def _composite_alpha_layers(
    canvas: Image.Image,
    layers: list[BannerLayerConfig],
    t_norm: float,
    phase: float,
) -> Image.Image:
    w, h = canvas.size
    for layer in layers:
        lpath = Path(layer.image_path)
        if not lpath.exists():
            continue
        try:
            src = Image.open(lpath).convert("RGBA")
        except OSError:
            continue

        anim = layer.animation if layer.animation in SUPPORTED_LAYER_ANIMATIONS else "none"
        target_h = max(16, int(h * max(0.08, min(1.5, layer.scale_pct / 100.0))))
        if anim == "pulse":
            target_h = max(16, int(target_h * (1.0 + 0.10 * math.sin(phase))))
        aspect = src.width / max(1, src.height)
        target_w = max(16, int(round(target_h * aspect)))
        img = src.resize((target_w, target_h), Image.Resampling.LANCZOS)

        dx, dy = 0, 0
        if anim == "float":
            dy = round(math.sin(phase) * max(4.0, h * 0.055))
        elif anim == "slide_in":
            dx = round(math.sin(phase) * max(6.0, w * 0.045))
        elif anim == "shake":
            dx = round(math.sin(phase * 3.0) * 5.0)
            dy = round(math.cos(phase * 3.0) * 3.0)
        elif anim == "spin":
            img = img.rotate(-(t_norm * 360.0), resample=Image.Resampling.BICUBIC, expand=True)
        elif anim == "swing":
            img = img.rotate(math.sin(phase) * 12.0, resample=Image.Resampling.BICUBIC, expand=True)

        alpha_factor = max(0.05, min(1.0, layer.opacity))
        if anim == "blink":
            alpha_factor *= 0.45 + 0.55 * (0.5 + 0.5 * math.sin(phase))
        if alpha_factor < 0.999:
            alpha = img.getchannel("A").point(lambda a, af=alpha_factor: int(a * af))
            img.putalpha(alpha)

        cx = int(w * (max(0.0, min(100.0, layer.x_pct)) / 100.0)) + dx
        cy = int(h * (max(0.0, min(100.0, layer.y_pct)) / 100.0)) + dy
        paste_x = cx - img.width // 2
        paste_y = cy - img.height // 2

        layer_canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        layer_canvas.paste(img, (paste_x, paste_y), img)
        canvas = Image.alpha_composite(canvas, layer_canvas)
    return canvas


def render_banner_frame(cfg: BannerGeneratorConfig, t_norm: float) -> Image.Image:
    """Render a single RGBA frame for an animated banner with alpha layers at normalized time t_norm in [0, 1)."""
    w, h = cfg.width, cfg.height
    phase = (t_norm % 1.0) * 2.0 * math.pi
    effect = cfg.effect if cfg.effect in SUPPORTED_EFFECTS else "shimmer"

    c1 = _hex_to_rgb(cfg.primary_color, (17, 17, 20))
    c2 = _hex_to_rgb(cfg.secondary_color, (39, 39, 42))
    accent = _hex_to_rgb(cfg.accent_color, (244, 244, 245))
    txt_rgb = _hex_to_rgb(cfg.text_color, (250, 250, 250))

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pad = 8
    y_offset = round(math.sin(phase) * 5.0) if effect == "bounce" else 0
    card_rect = (pad, pad + y_offset, w - pad, h - pad + y_offset)
    card_w = card_rect[2] - card_rect[0]
    card_h = card_rect[3] - card_rect[1]

    if cfg.show_background:
        radius = min(max(0, cfg.border_radius), card_h // 2)
        mask = Image.new("L", (w, h), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.rounded_rectangle(
            card_rect, radius=radius, fill=int(255 * max(0.2, min(1.0, cfg.opacity)))
        )

        bg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bg_draw = ImageDraw.Draw(bg)
        glow_boost = 0.0
        if effect == "glow":
            glow_boost = 0.25 * (0.5 + 0.5 * math.sin(phase))

        for x in range(card_rect[0], card_rect[2], 4):
            ratio = (x - card_rect[0]) / max(1, card_w)
            r = int(min(255, c1[0] * (1 - ratio) + c2[0] * ratio + accent[0] * glow_boost * 0.4))
            g = int(min(255, c1[1] * (1 - ratio) + c2[1] * ratio + accent[1] * glow_boost * 0.4))
            b = int(min(255, c1[2] * (1 - ratio) + c2[2] * ratio + accent[2] * glow_boost * 0.4))
            bg_draw.line([(x, card_rect[1]), (x + 3, card_rect[3])], fill=(r, g, b, 255), width=4)

        if effect == "shimmer":
            sweep_x = int(card_rect[0] - 120 + (card_w + 240) * (t_norm % 1.0))
            shimmer_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            shimmer_draw = ImageDraw.Draw(shimmer_layer)
            poly = [
                (sweep_x - 50, card_rect[3]),
                (sweep_x + 20, card_rect[1]),
                (sweep_x + 95, card_rect[1]),
                (sweep_x + 25, card_rect[3]),
            ]
            shimmer_draw.polygon(poly, fill=(255, 255, 255, 48))
            bg = Image.alpha_composite(bg, shimmer_layer)

        canvas.paste(bg, (0, 0), mask)
        draw = ImageDraw.Draw(canvas)
        border_alpha = 210 if effect != "glow" else int(140 + 115 * (0.5 + 0.5 * math.sin(phase)))
        border_width = 3 if effect != "glow" else int(3 + 2 * (0.5 + 0.5 * math.sin(phase)))
        draw.rounded_rectangle(
            card_rect, radius=radius, outline=(*accent, border_alpha), width=border_width
        )
    else:
        draw = ImageDraw.Draw(canvas)

    # Custom alpha-channel image layers rendered cleanly inside the frame
    if cfg.layers:
        canvas = _composite_alpha_layers(canvas, cfg.layers, t_norm=t_norm, phase=phase)
        draw = ImageDraw.Draw(canvas)

    has_text = bool(cfg.brand_name.strip() or cfg.headline.strip() or cfg.promo_code.strip())
    icon_size = max(52, min(96, card_h - 36))
    icon_x = card_rect[0] + 22
    icon_y = card_rect[1] + (card_h - icon_size) // 2

    logo_loaded = False
    if cfg.logo_path and Path(cfg.logo_path).exists():
        try:
            logo = Image.open(cfg.logo_path).convert("RGBA").resize((icon_size, icon_size))
            canvas.paste(logo, (icon_x, icon_y), logo)
            logo_loaded = True
        except OSError:
            logo_loaded = False

    if not logo_loaded and has_text and cfg.show_background:
        draw.rounded_rectangle(
            (icon_x, icon_y, icon_x + icon_size, icon_y + icon_size),
            radius=18,
            fill=(*accent, 235),
        )
        shield_font = _load_font(max(22, icon_size // 2), bold=True)
        initials = (cfg.brand_name[:2] or "VP").upper()
        draw.text(
            (icon_x + icon_size // 2, icon_y + icon_size // 2),
            initials,
            font=shield_font,
            fill=_contrast_text(accent),
            anchor="mm",
        )

    if has_text:
        text_x = icon_x + icon_size + 22 if (logo_loaded or cfg.show_background) else card_rect[0] + 26
        base_scale_h = min(h, 240)
        brand_font = _load_font(max(24, int(base_scale_h * 0.22)), bold=True)
        headline_font = _load_font(max(18, int(base_scale_h * 0.14)), bold=False)
        promo_font = _load_font(max(18, int(base_scale_h * 0.14)), bold=True)

        brand_y = card_rect[1] + int(card_h * 0.30)
        if cfg.brand_name.strip():
            draw.text((text_x, brand_y), cfg.brand_name, font=brand_font, fill=(*txt_rgb, 255), anchor="lm")

        if cfg.promo_code.strip():
            if cfg.brand_name.strip():
                brand_bbox = draw.textbbox((text_x, brand_y), cfg.brand_name, font=brand_font, anchor="lm")
                pill_x = brand_bbox[2] + 16
            else:
                pill_x = text_x
            promo_label = f"ПРОМО: {cfg.promo_code.strip()}"
            p_bbox = draw.textbbox((0, 0), promo_label, font=promo_font)
            pw = p_bbox[2] - p_bbox[0] + 22
            ph = 32
            if pill_x + pw < w - (240 if cfg.show_cta else 20):
                draw.rounded_rectangle(
                    (pill_x, brand_y - ph // 2, pill_x + pw, brand_y + ph // 2),
                    radius=10,
                    fill=(*accent, 42),
                    outline=(*accent, 190),
                    width=2,
                )
                draw.text(
                    (pill_x + pw // 2, brand_y),
                    promo_label,
                    font=promo_font,
                    fill=(*accent, 255),
                    anchor="mm",
                )

        headline_y = card_rect[1] + int(card_h * 0.68)
        headline_text = cfg.headline.strip()
        if headline_text:
            if effect == "marquee":
                shift = int(26 * math.sin(phase))
                draw.text(
                    (text_x + shift, headline_y),
                    headline_text,
                    font=headline_font,
                    fill=(*txt_rgb, 225),
                    anchor="lm",
                )
            else:
                draw.text(
                    (text_x, headline_y),
                    headline_text,
                    font=headline_font,
                    fill=(*txt_rgb, 225),
                    anchor="lm",
                )

    if cfg.show_cta and cfg.cta_text.strip():
        scale = 1.0 + (0.06 * math.sin(phase) if effect == "pulse" else 0.0)
        cta_w = int(206 * scale)
        cta_h = int(68 * scale)
        cta_cx = card_rect[2] - 128
        cta_cy = card_rect[1] + card_h // 2
        cta_rect = (
            cta_cx - cta_w // 2,
            cta_cy - cta_h // 2,
            cta_cx + cta_w // 2,
            cta_cy + cta_h // 2,
        )
        draw.rounded_rectangle(cta_rect, radius=20, fill=(*accent, 255))
        cta_font = _load_font(max(20, int(24 * scale)), bold=True)
        draw.text(
            (cta_cx, cta_cy),
            cfg.cta_text.strip(),
            font=cta_font,
            fill=_contrast_text(accent),
            anchor="mm",
        )

    return canvas


def generate_animated_banner(
    cfg: BannerGeneratorConfig,
    output_video_path: Path | str,
    output_preview_path: Path | str,
) -> GeneratedBannerResult:
    """Render an animated transparent WebM (VP9 yuva420p) banner and a PNG preview."""
    video_out = Path(output_video_path)
    preview_out = Path(output_preview_path)
    video_out.parent.mkdir(parents=True, exist_ok=True)
    preview_out.parent.mkdir(parents=True, exist_ok=True)

    total_frames = max(6, int(round(cfg.duration_sec * cfg.fps)))
    ffmpeg = get_ffmpeg_bin()

    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{cfg.width}x{cfg.height}",
        "-r",
        str(cfg.fps),
        "-i",
        "-",
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuva420p",
        "-auto-alt-ref",
        "0",
        "-b:v",
        "1200k",
        "-an",
        str(video_out),
    ]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        **subprocess_window_kwargs(),
    )
    assert proc.stdin is not None
    try:
        for idx in range(total_frames):
            t_norm = idx / total_frames
            frame = render_banner_frame(cfg, t_norm=t_norm)
            if idx == 0:
                frame.save(preview_out, format="PNG")
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait(timeout=120)
    except Exception:
        proc.kill()
        raise

    if ret != 0 or not video_out.exists():
        raise RuntimeError(f"FFmpeg banner encoding failed: {stderr_bytes.decode('utf-8', errors='ignore')}")

    return GeneratedBannerResult(
        video_path=video_out,
        preview_path=preview_out,
        width=cfg.width,
        height=cfg.height,
    )


def validate_and_inspect_banner(file_path: Path | str) -> tuple[int, int, str]:
    """Validate uploaded banner format and return (width, height, mime_type)."""
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext not in ALLOWED_BANNER_EXTENSIONS:
        raise ValueError(f"Unsupported banner format: {ext}")

    if ext in {".png", ".webp"}:
        with Image.open(path) as img:
            return img.width, img.height, f"image/{ext.lstrip('.')}"

    info = probe_video(path)
    mime_map = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".gif": "image/gif",
    }
    return info.width, info.height, mime_map.get(ext, "application/octet-stream")
