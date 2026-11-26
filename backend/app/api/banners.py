from __future__ import annotations

import base64
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, serialize_banner
from app.config import Settings
from app.database import get_db
from app.models import Banner
from app.schemas import BannerGenerateRequest, BannerOut, BannerUpdateRequest
from app.services.banner_engine import (
    ALLOWED_BANNER_EXTENSIONS,
    BannerGeneratorConfig,
    BannerLayerConfig,
    generate_animated_banner,
    validate_and_inspect_banner,
)
from app.services.ffmpeg_utils import extract_thumbnail

router = APIRouter(prefix="/banners", tags=["banners"])


@router.get("", response_model=list[BannerOut])
def list_banners(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[BannerOut]:
    items = db.scalars(select(Banner).order_by(Banner.created_at.desc())).all()
    return [serialize_banner(b, settings) for b in items]


@router.post("/generate", response_model=BannerOut, status_code=status.HTTP_201_CREATED)
def generate_banner(
    body: BannerGenerateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> BannerOut:
    banner_id = str(uuid.uuid4())
    banner_dir = settings.banners_dir / banner_id
    banner_dir.mkdir(parents=True, exist_ok=True)

    logo_path: str | None = None
    if body.logo_base64:
        raw_b64 = body.logo_base64.split(",", 1)[-1]
        try:
            logo_bytes = base64.b64decode(raw_b64)
            logo_file = banner_dir / "logo.png"
            logo_file.write_bytes(logo_bytes)
            logo_path = str(logo_file)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid logo image: {exc}") from exc

    layer_configs: list[BannerLayerConfig] = []
    stored_layers: list[dict] = []
    for idx, layer in enumerate(body.layers):
        layer_path: Path | None = None
        if layer.image_base64:
            raw_b64 = layer.image_base64.split(",", 1)[-1]
            try:
                img_bytes = base64.b64decode(raw_b64)
                layer_path = banner_dir / f"layer_{idx}.png"
                layer_path.write_bytes(img_bytes)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid layer image: {exc}") from exc
        elif layer.image_url and layer.image_url.startswith("/media/"):
            rel = layer.image_url.removeprefix("/media/").lstrip("/")
            candidate = (settings.storage_path / rel).resolve()
            try:
                candidate.relative_to(settings.banners_dir.resolve())
                if candidate.is_file():
                    layer_path = banner_dir / f"layer_{idx}.png"
                    shutil.copy2(candidate, layer_path)
            except ValueError:
                layer_path = None
        if layer_path is None:
            continue

        layer_configs.append(
            BannerLayerConfig(
                id=layer.id,
                name=layer.name,
                image_path=str(layer_path),
                x_pct=layer.x_pct,
                y_pct=layer.y_pct,
                scale_pct=layer.scale_pct,
                opacity=layer.opacity,
                animation=layer.animation,
            )
        )
        stored_layers.append(
            {
                "id": layer.id,
                "name": layer.name,
                "image_url": f"/media/banners/{banner_id}/{layer_path.name}",
                "x_pct": layer.x_pct,
                "y_pct": layer.y_pct,
                "scale_pct": layer.scale_pct,
                "opacity": layer.opacity,
                "animation": layer.animation,
            }
        )

    cfg = BannerGeneratorConfig(
        brand_name=body.brand_name,
        headline=body.headline,
        promo_code=body.promo_code,
        cta_text=body.cta_text,
        primary_color=body.primary_color,
        secondary_color=body.secondary_color,
        accent_color=body.accent_color,
        text_color=body.text_color,
        effect=body.effect,
        width=body.width,
        height=body.height,
        top_margin=body.top_margin,
        placement_x=body.placement_x,
        opacity=body.opacity,
        duration_sec=body.duration_sec,
        fps=body.fps,
        logo_path=logo_path,
        show_background=body.show_background,
        show_cta=body.show_cta,
        border_radius=body.border_radius,
        layers=layer_configs,
    )

    video_path = banner_dir / "banner.webm"
    preview_path = banner_dir / "preview.png"
    generate_animated_banner(cfg, output_video_path=video_path, output_preview_path=preview_path)

    cfg_dump = body.model_dump(exclude={"logo_base64", "layers"})
    cfg_dump["layers"] = stored_layers

    banner = Banner(
        id=banner_id,
        name=body.name,
        source_type="generated",
        file_path=str(video_path),
        preview_path=str(preview_path),
        mime_type="video/webm",
        width=body.width,
        height=body.height,
        top_margin=body.top_margin,
        placement_x=body.placement_x,
        opacity=body.opacity,
        config_json=cfg_dump,
    )
    db.add(banner)
    db.commit()
    db.refresh(banner)
    return serialize_banner(banner, settings)


@router.post("/upload", response_model=BannerOut, status_code=status.HTTP_201_CREATED)
def upload_banner(
    file: UploadFile = File(...),
    name: str = Form("Загруженный баннер"),
    width: int = Form(980),
    height: int = Form(170),
    top_margin: int = Form(64),
    placement_x: int | None = Form(None),
    opacity: float = Form(0.96),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> BannerOut:
    ext = Path(file.filename or "banner.mp4").suffix.lower()
    if ext not in ALLOWED_BANNER_EXTENSIONS:
        raise HTTPException(status_code=422, detail=f"Неподдерживаемый формат баннера: {ext}")

    banner_id = str(uuid.uuid4())
    banner_dir = settings.banners_dir / banner_id
    banner_dir.mkdir(parents=True, exist_ok=True)
    target = banner_dir / f"uploaded{ext}"
    with target.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    try:
        src_w, src_h, mime_type = validate_and_inspect_banner(target)
    except Exception as exc:
        shutil.rmtree(banner_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    preview_path = banner_dir / "preview.jpg"
    if ext in {".png", ".webp"}:
        preview_path = target
    else:
        try:
            extract_thumbnail(target, preview_path, time_sec=0.2)
        except Exception:
            preview_path = None

    banner = Banner(
        id=banner_id,
        name=name,
        source_type="uploaded",
        file_path=str(target),
        preview_path=str(preview_path) if preview_path else None,
        mime_type=mime_type,
        width=width or src_w,
        height=height or src_h,
        top_margin=top_margin,
        placement_x=placement_x,
        opacity=opacity,
        config_json={"source_width": src_w, "source_height": src_h},
    )
    db.add(banner)
    db.commit()
    db.refresh(banner)
    return serialize_banner(banner, settings)


@router.patch("/{banner_id}", response_model=BannerOut)
def update_banner(
    banner_id: str,
    body: BannerUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> BannerOut:
    banner = db.get(Banner, banner_id)
    if banner is None:
        raise HTTPException(status_code=404, detail="Banner not found")
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(banner, field, val)
    db.commit()
    db.refresh(banner)
    return serialize_banner(banner, settings)


@router.delete("/{banner_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_banner(
    banner_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> None:
    banner = db.get(Banner, banner_id)
    if banner is None:
        raise HTTPException(status_code=404, detail="Banner not found")
    banner_dir = settings.banners_dir / banner_id
    db.delete(banner)
    db.commit()
    shutil.rmtree(banner_dir, ignore_errors=True)
