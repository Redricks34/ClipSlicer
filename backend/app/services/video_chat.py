from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx
import yt_dlp

logger = logging.getLogger(__name__)

_FILLER_RE = re.compile(
    r"\b(найди|найти|поищи|ищи|пожалуйста|покажи|подбери|скинь|дай|мне|ролик|ролики|видео|видос|выпуск|скачать|для|нарезки|длительностью|продолжительностью|и|более|больше|меньше|от|до|свыше|минимум|максимум|хотя|бы|а|теперь|еще|ещё|пж|пожалуйста)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ParsedSearchIntent:
    search_query: str
    min_duration_sec: int | None = None
    max_duration_sec: int | None = None


@dataclass(slots=True)
class VideoCandidate:
    id: str
    title: str
    url: str
    duration_sec: int | None
    duration_label: str
    channel: str
    view_count: int | None
    thumbnail_url: str


def format_duration_ru(seconds: int | None) -> str:
    if seconds is None or seconds <= 0:
        return "—"
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}ч {m:02d}м {s:02d}с"
    return f"{m}м {s:02d}с"


def _extract_duration_bounds(text: str) -> tuple[int | None, int | None, str]:
    lower = text.lower()
    min_sec: int | None = None
    max_sec: int | None = None
    cleaned = text

    # Range: "от 30 до 90 минут" / "от 1 до 2 часов"
    range_match = re.search(
        r"от\s+(\d+(?:[.,]\d+)?)\s*(?:до|-)\s*(\d+(?:[.,]\d+)?)\s*(час\w*|ч\b|мин\w*|м\b|сек\w*|с\b)",
        lower,
    )
    if range_match:
        v1 = float(range_match.group(1).replace(",", "."))
        v2 = float(range_match.group(2).replace(",", "."))
        unit = range_match.group(3)
        mult = 3600 if unit.startswith("ч") else (60 if unit.startswith("м") else 1)
        min_sec = int(round(v1 * mult))
        max_sec = int(round(v2 * mult))
        cleaned = cleaned[: range_match.start()] + " " + cleaned[range_match.end() :]
        return min_sec, max_sec, cleaned

    # "полтора часа"
    if "полтора часа" in lower:
        min_sec = 5400
        cleaned = re.sub(r"полтора\s+часа", " ", cleaned, flags=re.IGNORECASE)

    # Numbered durations with optional qualifiers: "на час и больше", "более 2 часов", "30 минут"
    unit_patterns = [
        (
            r"(?:на|от|более|больше|свыше|минимум|длиннее|не\s+менее|>=)?\s*"
            r"(\d+(?:[.,]\d+)?)\s*(час(?:а|ов)?|ч\b|мин(?:ут(?:ы|у)?)?|м\b|hour(?:s)?|hr(?:s)?|min(?:ute)?s?)"
            r"(?:\s*(?:и\s+(?:больше|более|выше|длиннее)|или\s+больше|\+))?",
            None,
        ),
        (
            r"(?:на|от|более|больше|свыше|минимум|длиннее)?\s*(час(?:а|ов)?)(?:\s*(?:и\s+(?:больше|более|длиннее)|\+))?",
            3600,
        ),
    ]
    for pat, fixed_val in unit_patterns:
        for m in re.finditer(pat, cleaned, flags=re.IGNORECASE):
            frag = m.group(0).lower()
            if fixed_val is not None:
                val_sec = fixed_val
            else:
                num = float(m.group(1).replace(",", "."))
                unit = m.group(2).lower()
                mult = 3600 if (unit.startswith("ч") or unit.startswith("h")) else 60
                val_sec = int(round(num * mult))
            if any(k in frag for k in ("до ", "меньше ", "короче ", "не более", "максимум")):
                max_sec = val_sec
            elif min_sec is None or val_sec > min_sec:
                min_sec = val_sec
            cleaned = cleaned.replace(m.group(0), " ")

    return min_sec, max_sec, cleaned


def _clean_topic(raw: str) -> str:
    tokens = [tok for tok in re.split(r"[\s,;!?]+", raw) if tok.strip()]
    kept = [t for t in tokens if not _FILLER_RE.fullmatch(t)]
    return " ".join(kept).strip()


def parse_search_intent_local(
    message: str,
    history: list[dict[str, str]] | None = None,
) -> ParsedSearchIntent:
    min_sec, max_sec, remainder = _extract_duration_bounds(message)
    topic = _clean_topic(remainder)

    if not topic and history:
        for item in reversed(history):
            if item.get("role") == "user":
                _, _, prev_rem = _extract_duration_bounds(item.get("content", ""))
                prev_topic = _clean_topic(prev_rem)
                if prev_topic:
                    topic = prev_topic
                    break

    if not topic:
        topic = message.strip()

    return ParsedSearchIntent(
        search_query=topic,
        min_duration_sec=min_sec,
        max_duration_sec=max_sec,
    )


def _call_llm_assistant(
    message: str,
    intent: ParsedSearchIntent,
    candidates: list[VideoCandidate],
    *,
    llm_provider: str = "none",
    llm_api_key: str = "",
    llm_base_url: str = "",
    llm_model: str = "gpt-4o-mini",
) -> str | None:
    """Ask configured LLM or free keyless Pollinations endpoint for a natural Russian reply."""
    if llm_provider not in {"", "none"} and (llm_api_key or llm_provider == "ollama"):
        base_map = {
            "openai": "https://api.openai.com/v1",
            "openrouter": "https://openrouter.ai/api/v1",
            "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
            "ollama": "http://localhost:11434/v1",
        }
        url = (llm_base_url or base_map.get(llm_provider, "")).rstrip("/") + "/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if llm_api_key:
            headers["Authorization"] = f"Bearer {llm_api_key}"
        model = llm_model or "gpt-4o-mini"
    else:
        # Free keyless AI fallback
        url = "https://text.pollinations.ai/openai"
        headers = {"Content-Type": "application/json"}
        model = "openai"

    found_summary = "\n".join(
        f"- {v.title} ({v.duration_label}) [{v.url}]" for v in candidates[:5]
    ) or "Ничего подходящего не найдено."
    prompt = (
        f"Запрос пользователя: {message}\n"
        f"Поисковый запрос: {intent.search_query}\n"
        f"Мин. длительность (сек): {intent.min_duration_sec or 'не задана'}\n"
        f"Найденные видео:\n{found_summary}\n\n"
        "Ответь пользователю кратко на русском (1-2 предложения), отметь найденные варианты и подскажи, "
        "что можно сразу нажать «Скачать и нарезать»."
    )
    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": "Ты встроенный помощник AutoTTVideo по подбору видео для нарезки."},
            {"role": "user", "content": prompt},
        ],
    }
    try:
        with httpx.Client(timeout=4.5) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = str(data["choices"][0]["message"]["content"] or "").strip()
            if text.startswith("```"):
                text = json.dumps(text)  # fallback safe guard not needed, keep clean
            return text[:600] if text else None
    except Exception as exc:
        logger.debug("Optional LLM assistant call skipped: %s", exc)
        return None


def search_videos_ytdlp(
    query: str,
    *,
    min_duration_sec: int | None = None,
    max_duration_sec: int | None = None,
    proxy: str = "",
    limit: int = 6,
) -> list[VideoCandidate]:
    queries = [query.strip()]
    if min_duration_sec and min_duration_sec >= 2400:
        queries.append(f"{query.strip()} все серии подряд полностью")

    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "socket_timeout": 12,
    }
    if proxy.strip():
        ydl_opts["proxy"] = proxy.strip()

    seen_ids: set[str] = set()
    results: list[VideoCandidate] = []

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        for q in queries:
            if not q:
                continue
            try:
                info = ydl.extract_info(f"ytsearch15:{q}", download=False)
            except Exception as exc:
                logger.warning("yt-dlp search failed for '%s': %s", q, exc)
                continue
            entries = (info or {}).get("entries") or []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                vid = str(entry.get("id") or "")
                url = str(entry.get("url") or entry.get("webpage_url") or "")
                if vid and not url.startswith("http"):
                    url = f"https://www.youtube.com/watch?v={vid}"
                if not url or (vid and vid in seen_ids):
                    continue

                raw_dur = entry.get("duration")
                dur_int = int(raw_dur) if raw_dur is not None else None
                if min_duration_sec is not None and (dur_int is None or dur_int < min_duration_sec):
                    continue
                if max_duration_sec is not None and (dur_int is None or dur_int > max_duration_sec):
                    continue

                if vid:
                    seen_ids.add(vid)
                thumb = str(entry.get("thumbnail") or "")
                if not thumb and vid:
                    thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                results.append(
                    VideoCandidate(
                        id=vid or url[-11:],
                        title=str(entry.get("title") or "Видео без названия"),
                        url=url,
                        duration_sec=dur_int,
                        duration_label=format_duration_ru(dur_int),
                        channel=str(entry.get("channel") or entry.get("uploader") or "YouTube"),
                        view_count=int(entry["view_count"]) if entry.get("view_count") is not None else None,
                        thumbnail_url=thumb,
                    )
                )
                if len(results) >= limit:
                    return results
    return results


def handle_video_chat(
    *,
    message: str,
    history: list[dict[str, str]] | None = None,
    proxy: str = "",
    llm_provider: str = "none",
    llm_api_key: str = "",
    llm_base_url: str = "",
    llm_model: str = "gpt-4o-mini",
) -> dict[str, Any]:
    intent = parse_search_intent_local(message, history=history)
    videos = search_videos_ytdlp(
        intent.search_query,
        min_duration_sec=intent.min_duration_sec,
        max_duration_sec=intent.max_duration_sec,
        proxy=proxy,
        limit=6,
    )

    ai_reply = _call_llm_assistant(
        message,
        intent,
        videos,
        llm_provider=llm_provider,
        llm_api_key=llm_api_key,
        llm_base_url=llm_base_url,
        llm_model=llm_model,
    )
    if not ai_reply:
        if videos:
            dur_note = (
                f" от {format_duration_ru(intent.min_duration_sec)}"
                if intent.min_duration_sec
                else ""
            )
            ai_reply = (
                f"Найдено {len(videos)} видео по запросу «{intent.search_query}»{dur_note}. "
                "Выберите ролик и нажмите «Скачать и нарезать» или «В форму»."
            )
        else:
            ai_reply = (
                f"По запросу «{intent.search_query}» подходящие видео не найдены. "
                "Попробуйте уточнить название или проверить прокси в настройках."
            )

    return {
        "reply": ai_reply,
        "search_query": intent.search_query,
        "parsed_min_duration_sec": intent.min_duration_sec,
        "parsed_max_duration_sec": intent.max_duration_sec,
        "videos": [
            {
                "id": v.id,
                "title": v.title,
                "url": v.url,
                "duration_sec": v.duration_sec,
                "duration_label": v.duration_label,
                "channel": v.channel,
                "view_count": v.view_count,
                "thumbnail_url": v.thumbnail_url,
            }
            for v in videos
        ],
    }
