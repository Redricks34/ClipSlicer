from __future__ import annotations

import re

from app.models import Banner

_TITLE_STOPWORDS = {
    "сезон",
    "сезона",
    "серия",
    "серии",
    "серий",
    "сериалы",
    "подряд",
    "смотреть",
    "онлайн",
    "видео",
    "ролик",
    "ссылке",
    "часть",
    "блок",
    "момент",
    "моменты",
    "фрагмент",
    "динамичный",
    "лучший",
    "лучшее",
    "shorts",
    "video",
    "watch",
}

_TOPIC_RULES: list[tuple[tuple[str, ...], list[str]]] = [
    (("серия", "сезон", "сериал", "интерны", "кухня", "универ"), ["#сериал", "#комедия", "#юмор"]),
    (("смешн", "прикол", "ржать", "угар", "ахах", "шутк"), ["#юмор", "#смешное", "#приколы"]),
    (("стрим", "twitch", "kick", "донат", "рейдж", "катка"), ["#стрим", "#игры", "#нарезка"]),
    (("подкаст", "интервью", "разбор", "история"), ["#подкаст", "#интересное"]),
    (("фильм", "кино", "сцена", "актер"), ["#кино", "#фильм"]),
    (("мульт", "аниме", "cartoon"), ["#мультфильм", "#анимация"]),
]


def normalize_tag(raw: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_]+", "", raw.strip().lstrip("#")).lower()
    if not cleaned:
        return ""
    return f"#{cleaned}"


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        norm = normalize_tag(item)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def parse_tags_csv(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    tokens = re.split(r"[\s,;]+", raw.strip())
    return _dedupe(tokens)


def extract_content_tags(
    project_title: str,
    clip_title: str = "",
    transcript_text: str = "",
) -> list[str]:
    combined = f"{project_title} {clip_title} {transcript_text}".lower()
    tags: list[str] = []

    for keywords, mapped in _TOPIC_RULES:
        if any(k in combined for k in keywords):
            tags.extend(mapped)

    # Extract meaningful keywords from project & clip titles
    title_words = re.findall(r"[0-9A-Za-zА-Яа-яЁё_]{4,}", project_title)
    for word in title_words:
        w = word.lower()
        if w in _TITLE_STOPWORDS or w.isdigit():
            continue
        tags.append(f"#{w}")
        if len(tags) >= 8:
            break

    return _dedupe(tags)[:8]


def build_vpn_tags(vpn_promo_tags_csv: str, banner: Banner | None = None) -> list[str]:
    tags = parse_tags_csv(vpn_promo_tags_csv)
    if banner is not None:
        cfg = dict(banner.config_json or {})
        brand = str(cfg.get("brand_name") or "").strip()
        if brand:
            tags.append(normalize_tag(brand))
    return _dedupe(tags)[:6]


def suggest_clip_tags_grouped(
    *,
    project_title: str,
    clip_title: str,
    transcript_text: str,
    base_tags_csv: str,
    vpn_promo_tags_csv: str,
    banner: Banner | None,
    include_vpn: bool,
) -> dict[str, list[str]]:
    content_tags = extract_content_tags(project_title, clip_title, transcript_text)
    base_tags = parse_tags_csv(base_tags_csv)
    vpn_tags = build_vpn_tags(vpn_promo_tags_csv, banner=banner)

    combined: list[str] = [*content_tags, *base_tags]
    if include_vpn and (banner is not None or vpn_tags):
        combined.extend(vpn_tags)

    return {
        "suggested_tags": _dedupe(combined)[:15],
        "content_tags": content_tags,
        "base_tags": base_tags,
        "vpn_tags": vpn_tags,
    }


def generate_clip_tags(
    *,
    project_title: str,
    clip_title: str,
    transcript_text: str,
    base_tags_csv: str,
    vpn_promo_tags_csv: str,
    banner: Banner | None,
    auto_generate: bool,
    include_vpn: bool,
) -> list[str]:
    if not auto_generate:
        return []
    grouped = suggest_clip_tags_grouped(
        project_title=project_title,
        clip_title=clip_title,
        transcript_text=transcript_text,
        base_tags_csv=base_tags_csv,
        vpn_promo_tags_csv=vpn_promo_tags_csv,
        banner=banner,
        include_vpn=include_vpn and (banner is not None),
    )
    return grouped["suggested_tags"]


def build_clip_description(
    *,
    template: str,
    project_title: str,
    clip_title: str,
    hook_text: str,
    part_index: int | None = None,
    part_total: int | None = None,
    banner: Banner | None = None,
) -> str:
    part_str = f"Часть {part_index}/{part_total}" if part_index and part_total else ""
    promo_str = ""
    if banner is not None:
        cfg = dict(banner.config_json or {})
        brand = str(cfg.get("brand_name") or "").strip()
        promo = str(cfg.get("promo_code") or "").strip()
        if brand and promo:
            promo_str = f"{brand} (промо: {promo})"
        elif brand:
            promo_str = brand

    if template.strip():
        rendered = (
            template.replace("{project}", project_title.strip())
            .replace("{title}", clip_title.strip())
            .replace("{hook}", hook_text.strip())
            .replace("{part}", part_str)
            .replace("{promo}", promo_str)
        )
        return re.sub(r"\s{2,}", " ", rendered).strip(" ·—-")[:4000]

    parts = [p for p in (project_title.strip(), part_str, hook_text.strip()) if p]
    base_desc = " · ".join(parts) if parts else clip_title.strip()
    if promo_str:
        base_desc = f"{base_desc}\n{promo_str}"
    return base_desc[:4000]
