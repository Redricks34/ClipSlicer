from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from app.services.subtitles import SubtitleSegment, WordTimestamp, build_segments_from_words

logger = logging.getLogger(__name__)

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


def transcribe_video(
    video_path: Path | str,
    *,
    language: str = "auto",
    model_name: str = "small",
    device: str = "auto",
    compute_type: str = "int8",
) -> list[SubtitleSegment]:
    """Transcribe speech with word-level timestamps using faster-whisper if installed."""
    if not WHISPER_AVAILABLE:
        logger.info("faster-whisper is not installed in this environment; skipping ASR transcription")
        return []

    model = _load_whisper_model(model_name, device, compute_type)
    if model is None:
        return []

    lang_arg = None if language in {"auto", "", None} else language
    try:
        segments_iter, _info = model.transcribe(
            str(video_path),
            language=lang_arg,
            word_timestamps=True,
            vad_filter=True,
        )
        segments_list = list(segments_iter)
    except Exception as exc:
        if device == "cuda":
            logger.warning("CUDA Whisper failed (%s); falling back to CPU int8", exc)
            cpu_model = _load_whisper_model(model_name, "cpu", "int8")
            if cpu_model is None:
                return []
            segments_iter, _info = cpu_model.transcribe(
                str(video_path),
                language=lang_arg,
                word_timestamps=True,
                vad_filter=True,
            )
            segments_list = list(segments_iter)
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
                            start=float(w.start),
                            end=float(w.end),
                        )
                    )
        elif getattr(seg, "text", "").strip():
            fallback_segments.append(
                SubtitleSegment(
                    start=float(seg.start),
                    end=float(seg.end),
                    text=seg.text.strip(),
                    words=[],
                )
            )

    if words:
        return build_segments_from_words(words)
    return fallback_segments
