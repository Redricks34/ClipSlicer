from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.services.ffmpeg_utils import get_ffmpeg_bin, subprocess_window_kwargs
from app.services.subtitles import SubtitleSegment, WordTimestamp, build_segments_from_words

logger = logging.getLogger(__name__)

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

try:
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    WHISPER_AVAILABLE = True
except ImportError:  # pragma: no cover - optional on lightweight Windows setups
    WhisperModel = None
    WHISPER_AVAILABLE = False


@lru_cache(maxsize=2)
def _load_whisper_model(model_name: str, device: str, compute_type: str):
    if not WHISPER_AVAILABLE or WhisperModel is None:
        return None
    resolved_device = device
    if resolved_device == "auto":
        resolved_device = "cpu"
    return WhisperModel(model_name, device=resolved_device, compute_type=compute_type)


def _decode_audio_pcm16k(
    video_path: Path | str,
    start_time: float | None = None,
    end_time: float | None = None,
) -> np.ndarray:
    """Decode audio via FFmpeg into a 16kHz mono float32 array to bypass PyAV 19 metadata_errors."""
    src = Path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")

    cmd: list[str] = [get_ffmpeg_bin(), "-nostdin", "-v", "error"]
    if start_time is not None and end_time is not None and end_time > start_time:
        cmd.extend(
            [
                "-ss",
                f"{max(0.0, start_time):.3f}",
                "-t",
                f"{max(0.5, end_time - start_time):.3f}",
            ]
        )
    cmd.extend(
        [
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-",
        ]
    )
    proc = subprocess.run(cmd, capture_output=True, check=False, **subprocess_window_kwargs())
    if proc.returncode != 0 or len(proc.stdout) < 2:
        logger.warning(
            "FFmpeg audio decode returned empty/error (code=%s) for %s",
            proc.returncode,
            src.name,
        )
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_video(
    video_path: Path | str,
    *,
    language: str = "auto",
    model_name: str = "small",
    device: str = "auto",
    compute_type: str = "int8",
    start_time: float | None = None,
    end_time: float | None = None,
    progress_callback: Callable[[float, float], None] | None = None,
) -> list[SubtitleSegment]:
    """Transcribe speech with word-level timestamps using faster-whisper if installed."""
    if not WHISPER_AVAILABLE:
        logger.info("faster-whisper is not installed in this environment; skipping ASR transcription")
        return []

    model = _load_whisper_model(model_name, device, compute_type)
    if model is None:
        return []

    audio_array = _decode_audio_pcm16k(video_path, start_time=start_time, end_time=end_time)
    if audio_array.size < 1600:
        return []

    lang_arg = None if language in {"auto", "", None} else language
    time_offset = (
        float(start_time)
        if (start_time is not None and end_time is not None and end_time > start_time)
        else 0.0
    )

    try:
        segments_iter, info = model.transcribe(
            audio_array,
            language=lang_arg,
            word_timestamps=True,
            vad_filter=True,
        )
        total_dur = float(getattr(info, "duration", 0.0) or 0.0)
        segments_list = []
        for seg in segments_iter:
            segments_list.append(seg)
            if progress_callback is not None:
                progress_callback(float(seg.end), total_dur)
    except Exception as exc:
        if device == "cuda":
            logger.warning("CUDA Whisper failed (%s); falling back to CPU int8", exc)
            cpu_model = _load_whisper_model(model_name, "cpu", "int8")
            if cpu_model is None:
                return []
            segments_iter, info = cpu_model.transcribe(
                audio_array,
                language=lang_arg,
                word_timestamps=True,
                vad_filter=True,
            )
            total_dur = float(getattr(info, "duration", 0.0) or 0.0)
            segments_list = []
            for seg in segments_iter:
                segments_list.append(seg)
                if progress_callback is not None:
                    progress_callback(float(seg.end), total_dur)
        else:
            raise

    words: list[WordTimestamp] = []
    fallback_segments: list[SubtitleSegment] = []

    for seg in segments_list:
        seg_words = getattr(seg, "words", None) or []
        if seg_words:
            for w in seg_words:
                txt = (getattr(w, "word", "") or "").strip()
                if txt:
                    words.append(
                        WordTimestamp(
                            word=txt,
                            start=round(float(w.start) + time_offset, 3),
                            end=round(float(w.end) + time_offset, 3),
                        )
                    )
        elif getattr(seg, "text", "").strip():
            fallback_segments.append(
                SubtitleSegment(
                    start=round(float(seg.start) + time_offset, 3),
                    end=round(float(seg.end) + time_offset, 3),
                    text=seg.text.strip(),
                    words=[],
                )
            )

    if words:
        return build_segments_from_words(words)
    return fallback_segments
