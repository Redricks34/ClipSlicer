from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np

from app.services.ffmpeg_utils import get_ffmpeg_bin, subprocess_window_kwargs
from app.services.subtitles import SubtitleSegment

logger = logging.getLogger(__name__)

LLM_PROVIDER_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "ollama": "http://localhost:11434/v1",
}

EMOTIONAL_KEYWORDS = {
    "смешно",
    "прикол",
    "жесть",
    "ого",
    "серьёзно",
    "серьезно",
    "шок",
    "ахах",
    "хаха",
    "невозможно",
    "секрет",
    "обман",
    "правда",
    "смех",
    "круто",
    "вау",
    "бро",
    "смотри",
    "слушай",
    "wtf",
    "lol",
    "crazy",
    "insane",
    "secret",
    "wait",
    "funny",
    "bro",
}


@dataclass(slots=True)
class AudioPeak:
    time_sec: float
    energy: float  # normalized [0, 1]


@dataclass(slots=True)
class HighlightCandidate:
    start_time: float
    end_time: float
    title: str
    hook_text: str
    reason: str
    viral_score: int
    hashtags: list[str] = field(default_factory=lambda: ["#shorts", "#fyp", "#кино"])


def detect_audio_peaks(video_path: Path | str, window_sec: float = 1.0) -> list[AudioPeak]:
    """Decode audio via streaming FFmpeg pipe into mono 8kHz PCM and compute normalized RMS per window."""
    path = Path(video_path)
    if not path.exists():
        return []

    ffmpeg = get_ffmpeg_bin()
    sample_rate = 8000
    cmd = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "s16le",
        "-",
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        **subprocess_window_kwargs(),
    )
    chunk_samples = max(1, int(sample_rate * window_sec))
    chunk_bytes = chunk_samples * 2
    rms_values: list[float] = []
    assert proc.stdout is not None
    try:
        while True:
            buf = proc.stdout.read(chunk_bytes)
            if not buf or len(buf) < 2:
                break
            usable_len = len(buf) - (len(buf) % 2)
            samples = np.frombuffer(buf[:usable_len], dtype=np.int16).astype(np.float32)
            if len(samples) == 0:
                continue
            rms = float(np.sqrt(np.mean(np.square(samples))))
            rms_values.append(rms)
    finally:
        proc.stdout.close()
        proc.wait()

    if not rms_values:
        return []
    max_rms = max(rms_values) or 1.0
    return [
        AudioPeak(time_sec=round(idx * window_sec, 2), energy=round(val / max_rms, 4))
        for idx, val in enumerate(rms_values)
    ]


def detect_scene_changes(
    video_path: Path | str,
    sample_fps: float = 1.5,
    diff_threshold: float = 28.0,
) -> list[float]:
    """Detect timestamps of significant visual scene cuts using OpenCV frame histogram/luma delta."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        total_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        est_duration = (total_frames / fps) if (fps > 0 and total_frames > 0) else 0.0
        eff_sample_fps = 0.5 if est_duration > 600.0 else sample_fps
        step = max(1, int(round(fps / max(0.25, eff_sample_fps))))
        prev_gray: np.ndarray | None = None
        scene_times: list[float] = []
        frame_idx = 0
        while True:
            if not cap.grab():
                break
            if frame_idx % step == 0:
                ret, frame = cap.retrieve()
                if not ret:
                    break
                small = cv2.resize(frame, (160, 90))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                if prev_gray is not None:
                    diff = float(np.mean(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32))))
                    if diff >= diff_threshold:
                        scene_times.append(round(frame_idx / fps, 2))
                prev_gray = gray
            frame_idx += 1
        return scene_times
    finally:
        cap.release()


class HeuristicHighlightFinder:
    """Local fallback highlight selector using speech density, punctuation, audio peaks, and scene cuts."""

    def find_highlights(
        self,
        *,
        duration_sec: float,
        segments: list[SubtitleSegment],
        audio_peaks: list[AudioPeak],
        scene_changes: list[float],
        max_clips: int = 5,
        min_clip_sec: int = 15,
        max_clip_sec: int = 60,
    ) -> list[HighlightCandidate]:
        if duration_sec <= 0.5:
            return []

        eff_min = min(float(min_clip_sec), max(1.0, duration_sec))
        eff_max = min(float(max_clip_sec), duration_sec)
        default_pref = 35.0 if eff_max <= 65.0 else eff_max
        target_len = min(eff_max, max(eff_min, min(default_pref, duration_sec * 0.9)))

        if duration_sec <= eff_min + 2.0:
            return [
                HighlightCandidate(
                    start_time=0.0,
                    end_time=round(duration_sec, 2),
                    title="Яркий момент",
                    hook_text="Смотри до конца!",
                    reason="Короткий ролик целиком (локальный анализ)",
                    viral_score=78,
                    hashtags=["#shorts", "#reels", "#момент"],
                )
            ]

        step = max(3.0, target_len / 3.0)
        candidates: list[tuple[float, float, float, str]] = []
        cursor = 0.0
        while cursor + eff_min <= duration_sec + 0.1:
            end = min(duration_sec, cursor + target_len)
            start = max(0.0, end - target_len)

            # Score audio energy
            win_peaks = [p.energy for p in audio_peaks if start <= p.time_sec <= end]
            audio_score = (sum(win_peaks) / len(win_peaks)) * 35.0 if win_peaks else 15.0

            # Score scene dynamism
            win_scenes = [s for s in scene_changes if start <= s <= end]
            scene_score = min(20.0, len(win_scenes) * 4.5)

            # Score transcript hooks and emotional triggers
            win_segs = [seg for seg in segments if seg.end >= start and seg.start <= end]
            joined_text = " ".join(seg.text for seg in win_segs)
            lower_text = joined_text.lower()
            kw_hits = sum(1 for kw in EMOTIONAL_KEYWORDS if kw in lower_text)
            punct_hits = joined_text.count("!") + joined_text.count("?")
            text_score = min(40.0, len(win_segs) * 3.0 + kw_hits * 7.0 + punct_hits * 3.5)

            total_score = min(98.0, 38.0 + audio_score + scene_score + text_score)
            snippet = (win_segs[0].text[:65] if win_segs else "Динамичный фрагмент видео").strip()
            candidates.append((total_score, round(start, 2), round(end, 2), snippet))
            cursor += step

        candidates.sort(key=lambda item: item[0], reverse=True)

        selected: list[HighlightCandidate] = []
        for score, start, end, snippet in candidates:
            overlaps = any(not (end <= s.start_time + 2.0 or start >= s.end_time - 2.0) for s in selected)
            if overlaps:
                continue
            idx = len(selected) + 1
            selected.append(
                HighlightCandidate(
                    start_time=start,
                    end_time=end,
                    title=f"Момент #{idx}: {snippet[:42]}" if snippet else f"Лучший момент #{idx}",
                    hook_text=snippet if len(snippet) > 8 else "Смотри этот момент до конца!",
                    reason="Отобрано по пикам громкости, смене сцен и эмоциональной речи",
                    viral_score=int(round(score)),
                    hashtags=["#shorts", "#tiktok", "#лучшее"],
                )
            )
            if len(selected) >= max_clips:
                break

        selected.sort(key=lambda c: c.start_time)
        return selected


class LLMHighlightFinder:
    """OpenAI-compatible LLM highlight extractor (OpenAI, OpenRouter, Gemini, Ollama)."""

    def __init__(
        self,
        *,
        provider: str,
        api_key: str = "",
        model: str = "gpt-4o-mini",
        base_url: str = "",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.provider = provider.lower().strip()
        self.api_key = api_key.strip()
        self.model = model.strip() or "gpt-4o-mini"
        self.base_url = (base_url.strip() or LLM_PROVIDER_BASE_URLS.get(self.provider, "")).rstrip("/")
        self._client = http_client

    @property
    def is_configured(self) -> bool:
        if self.provider in {"", "none"} or not self.base_url:
            return False
        if self.provider != "ollama" and not self.api_key:
            return False
        return True

    def find_highlights(
        self,
        *,
        duration_sec: float,
        segments: list[SubtitleSegment],
        max_clips: int = 5,
        min_clip_sec: int = 15,
        max_clip_sec: int = 60,
    ) -> list[HighlightCandidate]:
        if not self.is_configured:
            raise RuntimeError("LLM provider is not configured")

        transcript_lines = "\n".join(
            f"[{seg.start:.1f}-{seg.end:.1f}] {seg.text}" for seg in segments[:250]
        )
        if not transcript_lines:
            transcript_lines = f"[0.0-{duration_sec:.1f}] (Без распознанной речи — опирайся на длительность)"

        prompt = (
            "Ты — редактор вирусных Shorts/TikTok/Reels. Найди самые смешные, интригующие или динамичные моменты.\n"
            f"Длительность видео: {duration_sec:.1f} сек. Нужно до {max_clips} непересекающихся клипов "
            f"длительностью от {min_clip_sec} до {max_clip_sec} сек.\n"
            "Верни ТОЛЬКО валидный JSON вида:\n"
            '{"clips":[{"start":10.0,"end":35.0,"title":"...","hook":"...","reason":"...","viral_score":90,"hashtags":["#shorts"]}]}\n\n'
            f"Транскрипция:\n{transcript_lines}"
        )

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": "Respond only with strict JSON."},
                {"role": "user", "content": prompt},
            ],
        }
        if self.provider in {"openai", "openrouter"}:
            payload["response_format"] = {"type": "json_object"}

        client = self._client or httpx.Client(timeout=60.0)
        close_after = self._client is None
        try:
            resp = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        finally:
            if close_after:
                client.close()

        content = data["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.strip("`").removeprefix("json").strip()
        parsed = json.loads(content)
        raw_clips = parsed.get("clips") if isinstance(parsed, dict) else parsed
        if not isinstance(raw_clips, list):
            raise ValueError("LLM response did not contain a clips list")

        results: list[HighlightCandidate] = []
        for item in raw_clips:
            start = max(0.0, float(item.get("start", 0.0)))
            end = min(duration_sec, float(item.get("end", start + min_clip_sec)))
            if end - start < max(2.0, min_clip_sec * 0.4):
                continue
            results.append(
                HighlightCandidate(
                    start_time=round(start, 2),
                    end_time=round(end, 2),
                    title=str(item.get("title") or "Вирусный клип")[:180],
                    hook_text=str(item.get("hook") or "")[:280],
                    reason=str(item.get("reason") or "Отобрано ИИ"),
                    viral_score=max(1, min(100, int(item.get("viral_score", 80)))),
                    hashtags=[str(t) for t in (item.get("hashtags") or ["#shorts", "#viral"])[:8]],
                )
            )
            if len(results) >= max_clips:
                break
        return results


class HybridHighlightAnalyzer:
    """Combines Whisper transcript, audio/scene heuristics, and optional LLM selection."""

    def __init__(
        self,
        *,
        llm_finder: LLMHighlightFinder | None = None,
        heuristic_finder: HeuristicHighlightFinder | None = None,
    ) -> None:
        self.llm_finder = llm_finder
        self.heuristic_finder = heuristic_finder or HeuristicHighlightFinder()

    def analyze(
        self,
        *,
        video_path: Path | str | None,
        duration_sec: float,
        segments: list[SubtitleSegment],
        max_clips: int = 5,
        min_clip_sec: int = 15,
        max_clip_sec: int = 60,
    ) -> list[HighlightCandidate]:
        if self.llm_finder and self.llm_finder.is_configured:
            try:
                llm_clips = self.llm_finder.find_highlights(
                    duration_sec=duration_sec,
                    segments=segments,
                    max_clips=max_clips,
                    min_clip_sec=min_clip_sec,
                    max_clip_sec=max_clip_sec,
                )
                if llm_clips:
                    return llm_clips
            except Exception as exc:
                logger.warning("LLM highlight finder failed, falling back to heuristics: %s", exc)

        audio_peaks = detect_audio_peaks(video_path) if video_path else []
        scene_changes = detect_scene_changes(video_path) if video_path else []
        return self.heuristic_finder.find_highlights(
            duration_sec=duration_sec,
            segments=segments,
            audio_peaks=audio_peaks,
            scene_changes=scene_changes,
            max_clips=max_clips,
            min_clip_sec=min_clip_sec,
            max_clip_sec=max_clip_sec,
        )
