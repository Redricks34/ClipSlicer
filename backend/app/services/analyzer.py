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

INTRO_OUTRO_KEYWORDS = (
    "в предыдущей серии",
    "в предыдущих сериях",
    "ранее в сериале",
    "смотрите в следующей",
    "в следующей серии",
    "в главных ролях",
    "в ролях",
    "автор сценария",
    "авторы сценария",
    "режиссер",
    "режиссёр",
    "продюсер",
    "композитор",
    "оператор-постановщик",
    "производство",
    "телеканал",
    "подписывайтесь на канал",
    "подпишись на канал",
    "ставьте лайк",
    "previously on",
    "next time on",
    "executive producer",
    "directed by",
    "written by",
    "starring",
)


def _merge_intervals(intervals: list[tuple[float, float]], gap: float = 6.0) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted((min(a, b), max(a, b)) for a, b in intervals if b > a)
    merged: list[tuple[float, float]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + gap:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _overlap_seconds(start: float, end: float, intervals: list[tuple[float, float]]) -> float:
    total = 0.0
    for a, b in intervals:
        if b <= start or a >= end:
            continue
        total += min(end, b) - max(start, a)
    return total


def _detect_repeated_theme_intervals(
    audio_peaks: list[AudioPeak],
    duration_sec: float,
) -> list[tuple[float, float]]:
    """Detect recurring TV series intro/outro theme songs across multi-episode compilations."""
    if duration_sec < 1200.0 or len(audio_peaks) < 600:
        return []

    # Build dense 1-second energy curve
    total_sec = int(max(duration_sec, audio_peaks[-1].time_sec + 1))
    curve = np.zeros(total_sec, dtype=np.float32)
    for p in audio_peaks:
        idx = int(round(p.time_sec))
        if 0 <= idx < total_sec:
            curve[idx] = max(curve[idx], float(p.energy))

    med = float(np.median(curve))
    win = 24  # 24-second theme fingerprint
    min_gap_sec = 600  # at least 10 minutes between episode intros
    if total_sec <= win + min_gap_sec:
        return []

    found: list[tuple[float, float]] = []
    # Check candidate theme windows in the first 4 minutes (covers immediate intro & post-cold-open intro)
    search_limit = min(240, total_sec - win - min_gap_sec)
    n_pos = total_sec - win + 1
    windows = np.lib.stride_tricks.sliding_window_view(curve, win)
    means = windows.mean(axis=1)
    stds = windows.std(axis=1)

    for start_t in range(0, max(1, search_limit), 4):
        if means[start_t] < max(0.35, med * 1.1) or stds[start_t] < 0.015:
            continue
        tmpl = (windows[start_t] - means[start_t]) / (stds[start_t] * np.sqrt(win))

        valid_from = start_t + min_gap_sec
        if valid_from >= n_pos:
            break
        later = windows[valid_from:]
        later_means = means[valid_from:]
        later_stds = stds[valid_from:]

        # Normalized Pearson correlation across all later windows
        denom = np.where(later_stds >= 0.015, later_stds * np.sqrt(win), np.inf)
        centered = later - later_means[:, None]
        corrs = (centered @ tmpl) / denom

        matches = np.where((corrs >= 0.82) & (later_means >= max(0.35, med * 1.05)))[0]
        if matches.size > 0:
            found.append((max(0.0, float(start_t - 4)), min(duration_sec, float(start_t + win + 6))))
            last_m = -9999
            for rel_idx in matches:
                m_t = valid_from + int(rel_idx)
                if m_t - last_m < 30:
                    continue
                last_m = m_t
                found.append((max(0.0, float(m_t - 4)), min(duration_sec, float(m_t + win + 6))))

    return _merge_intervals(found, gap=12.0)


def detect_intro_outro_intervals(
    *,
    duration_sec: float,
    segments: list[SubtitleSegment],
    audio_peaks: list[AudioPeak],
    scene_changes: list[float],
) -> list[tuple[float, float]]:
    """Identify likely TV series intros, opening title montages, recaps, and end credits."""
    if duration_sec < 120.0:
        return []

    raw_intervals: list[tuple[float, float]] = []

    # 1. Standard TV episode / compilation opening & closing splash/credits margins
    if duration_sec >= 600.0:
        raw_intervals.append((0.0, 45.0))
        raw_intervals.append((max(0.0, duration_sec - 50.0), duration_sec))

    # 2. Transcript intro/recap/credits keyword detection
    if segments:
        for seg in segments:
            low = seg.text.lower()
            if any(kw in low for kw in INTRO_OUTRO_KEYWORDS):
                raw_intervals.append((max(0.0, seg.start - 5.0), min(duration_sec, seg.end + 8.0)))

    # 3. Sustained loud music-wall + rapid montage / sparse speech detector
    if len(audio_peaks) >= 30:
        energies = np.array([p.energy for p in audio_peaks], dtype=np.float32)
        p75 = float(np.percentile(energies, 75))
        music_flags: list[tuple[float, float]] = []
        win_sec = 12.0
        step_sec = 3.0
        t = 0.0
        while t + win_sec <= duration_sec + 0.1:
            w_end = min(duration_sec, t + win_sec)
            w_peaks = [p.energy for p in audio_peaks if t <= p.time_sec <= w_end]
            if len(w_peaks) >= 6:
                arr = np.array(w_peaks, dtype=np.float32)
                mean_e = float(arr.mean())
                cv = float(arr.std()) / max(mean_e, 1e-4)
                is_loud_music_wall = mean_e >= max(0.55, p75 * 1.12) and cv <= 0.28
                if is_loud_music_wall:
                    cuts = sum(1 for s in scene_changes if t <= s <= w_end)
                    cuts_per_sec = cuts / max(1.0, w_end - t)
                    has_rapid_montage = cuts_per_sec >= 0.30
                    near_edge = t < 240.0 or w_end > duration_sec - 150.0
                    sparse_speech = False
                    if segments:
                        w_words = sum(
                            len(seg.text.split())
                            for seg in segments
                            if seg.end >= t and seg.start <= w_end
                        )
                        sparse_speech = w_words < 6
                    if has_rapid_montage or sparse_speech or near_edge:
                        music_flags.append((t, w_end))
            t += step_sec

        for a, b in _merge_intervals(music_flags, gap=6.0):
            span = b - a
            if 15.0 <= span <= 120.0:
                raw_intervals.append((max(0.0, a - 2.0), min(duration_sec, b + 3.0)))

    # 4. Recurring theme-song detection across multi-episode compilations
    raw_intervals.extend(_detect_repeated_theme_intervals(audio_peaks, duration_sec))

    return _merge_intervals(raw_intervals, gap=6.0)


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
        skip_series_intro: bool = True,
        excluded_intervals: list[tuple[float, float]] | None = None,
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

        excl: list[tuple[float, float]] = []
        if skip_series_intro:
            excl = (
                excluded_intervals
                if excluded_intervals is not None
                else detect_intro_outro_intervals(
                    duration_sec=duration_sec,
                    segments=segments,
                    audio_peaks=audio_peaks,
                    scene_changes=scene_changes,
                )
            )

        step = max(3.0, target_len / 3.0)
        clean_candidates: list[tuple[float, float, float, str]] = []
        fallback_candidates: list[tuple[float, float, float, str]] = []
        cursor = 0.0
        while cursor + eff_min <= duration_sec + 0.1:
            end = min(duration_sec, cursor + target_len)
            start = max(0.0, end - target_len)
            win_len = max(1.0, end - start)

            # Score audio energy (prefer dynamic speech/laughter over brickwalled music walls)
            win_peaks = [p.energy for p in audio_peaks if start <= p.time_sec <= end]
            if win_peaks:
                arr = np.array(win_peaks, dtype=np.float32)
                mean_e = float(arr.mean())
                cv = float(arr.std()) / max(mean_e, 1e-4)
                audio_score = mean_e * 32.0 + min(6.0, cv * 10.0)
                if skip_series_intro and mean_e >= 0.65 and cv <= 0.22:
                    audio_score *= 0.45
            else:
                audio_score = 15.0

            # Score scene dynamism (penalize ultra-rapid title-sequence montage cuts)
            win_scenes = [s for s in scene_changes if start <= s <= end]
            cuts_per_sec = len(win_scenes) / win_len
            if skip_series_intro and cuts_per_sec >= 0.45:
                scene_score = 4.0
            else:
                scene_score = min(20.0, len(win_scenes) * 4.5)

            # Score transcript hooks and emotional triggers
            win_segs = [seg for seg in segments if seg.end >= start and seg.start <= end]
            joined_text = " ".join(seg.text for seg in win_segs)
            lower_text = joined_text.lower()
            kw_hits = sum(1 for kw in EMOTIONAL_KEYWORDS if kw in lower_text)
            punct_hits = joined_text.count("!") + joined_text.count("?")
            text_score = min(40.0, len(win_segs) * 3.0 + kw_hits * 7.0 + punct_hits * 3.5)

            overlap_sec = _overlap_seconds(start, end, excl) if excl else 0.0
            overlap_ratio = overlap_sec / win_len

            base_score = min(98.0, 38.0 + audio_score + scene_score + text_score)
            snippet = (win_segs[0].text[:65] if win_segs else "Динамичный фрагмент видео").strip()

            if excl and (overlap_sec >= 8.0 or overlap_ratio >= 0.15):
                penalized = max(10.0, base_score - overlap_ratio * 55.0 - min(25.0, overlap_sec * 0.5))
                fallback_candidates.append((penalized, round(start, 2), round(end, 2), snippet))
            else:
                clean_candidates.append((base_score, round(start, 2), round(end, 2), snippet))
            cursor += step

        clean_candidates.sort(key=lambda item: item[0], reverse=True)
        fallback_candidates.sort(key=lambda item: item[0], reverse=True)
        ordered_candidates = clean_candidates + fallback_candidates

        selected: list[HighlightCandidate] = []
        for score, start, end, snippet in ordered_candidates:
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
        skip_series_intro: bool = True,
        excluded_intervals: list[tuple[float, float]] | None = None,
    ) -> list[HighlightCandidate]:
        if not self.is_configured:
            raise RuntimeError("LLM provider is not configured")

        excl = list(excluded_intervals or [])
        transcript_lines = "\n".join(
            f"[{seg.start:.1f}-{seg.end:.1f}] {seg.text}" for seg in segments[:250]
        )
        if not transcript_lines:
            transcript_lines = f"[0.0-{duration_sec:.1f}] (Без распознанной речи — опирайся на длительность)"

        intro_rule = ""
        if skip_series_intro:
            intro_rule = (
                "СТРОГО ИГНОРИРУЙ заставки сериалов (опенинги/интро), титры, отбивки "
                "«в предыдущей серии» / «смотрите далее», рекламу и музыкальные нарезки без диалогов. "
                "Выбирай только полноценные сюжетные сцены и смешные/интересные диалоги.\n"
            )
            if excl:
                ranges_str = ", ".join(f"{a:.0f}-{b:.0f}с" for a, b in excl[:10])
                intro_rule += f"НЕ включай автоматически найденные интервалы заставок/титров: {ranges_str}.\n"

        prompt = (
            "Ты — редактор вирусных Shorts/TikTok/Reels. Найди самые смешные, интригующие или динамичные моменты.\n"
            f"Длительность видео: {duration_sec:.1f} сек. Нужно до {max_clips} непересекающихся клипов "
            f"длительностью от {min_clip_sec} до {max_clip_sec} сек.\n"
            f"{intro_rule}"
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
        min_valid_len = max(2.0, min_clip_sec * 0.4)
        for item in raw_clips:
            start = max(0.0, float(item.get("start", 0.0)))
            end = min(duration_sec, float(item.get("end", start + min_clip_sec)))
            if skip_series_intro and excl:
                # Trim edges if an intro/outro interval touches the beginning or end of the clip
                for a, b in excl:
                    if a <= start < b < end:
                        start = b
                    elif start < a < end <= b:
                        end = a
                overlap = _overlap_seconds(start, end, excl)
                if overlap >= 8.0 or overlap / max(1.0, end - start) >= 0.2:
                    continue
            if end - start < min_valid_len:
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
        skip_series_intro: bool = True,
    ) -> list[HighlightCandidate]:
        audio_peaks: list[AudioPeak] | None = None
        if self.llm_finder and self.llm_finder.is_configured:
            try:
                excluded: list[tuple[float, float]] = []
                if skip_series_intro:
                    audio_peaks = detect_audio_peaks(video_path) if video_path else []
                    excluded = detect_intro_outro_intervals(
                        duration_sec=duration_sec,
                        segments=segments,
                        audio_peaks=audio_peaks,
                        scene_changes=[],
                    )
                llm_clips = self.llm_finder.find_highlights(
                    duration_sec=duration_sec,
                    segments=segments,
                    max_clips=max_clips,
                    min_clip_sec=min_clip_sec,
                    max_clip_sec=max_clip_sec,
                    skip_series_intro=skip_series_intro,
                    excluded_intervals=excluded,
                )
                if llm_clips:
                    return llm_clips
            except Exception as exc:
                logger.warning("LLM highlight finder failed, falling back to heuristics: %s", exc)

        if audio_peaks is None:
            audio_peaks = detect_audio_peaks(video_path) if video_path else []
        scene_changes = detect_scene_changes(video_path) if video_path else []
        excluded_all = (
            detect_intro_outro_intervals(
                duration_sec=duration_sec,
                segments=segments,
                audio_peaks=audio_peaks,
                scene_changes=scene_changes,
            )
            if skip_series_intro
            else []
        )
        return self.heuristic_finder.find_highlights(
            duration_sec=duration_sec,
            segments=segments,
            audio_peaks=audio_peaks,
            scene_changes=scene_changes,
            max_clips=max_clips,
            min_clip_sec=min_clip_sec,
            max_clip_sec=max_clip_sec,
            skip_series_intro=skip_series_intro,
            excluded_intervals=excluded_all,
        )
