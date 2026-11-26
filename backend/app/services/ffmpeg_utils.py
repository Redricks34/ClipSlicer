from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import imageio_ffmpeg


def subprocess_window_kwargs() -> dict[str, Any]:
    """Hide console windows for spawned FFmpeg/child processes on Windows."""
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def subprocess_text_kwargs() -> dict[str, Any]:
    """Force UTF-8 decoding with replacement to prevent cp1251 crashes on Windows."""
    return {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "check": False,
        **subprocess_window_kwargs(),
    }


@dataclass(slots=True)
class VideoInfo:
    width: int
    height: int
    duration_sec: float
    fps: float
    has_audio: bool


def get_ffmpeg_bin() -> str:
    """Return path to ffmpeg executable (system PATH or bundled imageio-ffmpeg)."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def get_ffprobe_bin() -> str | None:
    """Return path to ffprobe if installed on the system."""
    return shutil.which("ffprobe")


@lru_cache(maxsize=1)
def detect_gpu_encoder() -> str | None:
    """Probe available hardware H.264 encoder (NVENC / QSV / AMF / MediaFoundation)."""
    ffmpeg = get_ffmpeg_bin()
    for encoder in ("h264_nvenc", "h264_qsv", "h264_amf", "h264_mf"):
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=256x256:d=0.1",
            "-frames:v",
            "2",
            "-c:v",
            encoder,
            "-f",
            "null",
            "-",
        ]
        try:
            proc = subprocess.run(cmd, timeout=8, **subprocess_text_kwargs())
            if proc.returncode == 0:
                return encoder
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def escape_ffmpeg_filter_path(path: Path | str) -> str:
    """Escape a file path for FFmpeg filter arguments (Windows-safe)."""
    posix = Path(path).resolve().as_posix()
    return posix.replace(":", r"\:")


def _parse_ffmpeg_duration_and_audio(ffmpeg_stderr: str) -> tuple[float, bool]:
    duration = 0.0
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", ffmpeg_stderr)
    if match:
        hours, minutes, seconds = match.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    has_audio = "Audio:" in ffmpeg_stderr
    return duration, has_audio


def probe_video(video_path: Path | str) -> VideoInfo:
    """Probe width, height, duration, fps, and audio presence of a media file."""
    path = Path(video_path)
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")

    ffprobe = get_ffprobe_bin()
    if ffprobe:
        cmd = [
            ffprobe,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(path),
        ]
        proc = subprocess.run(cmd, **subprocess_text_kwargs())
        if proc.returncode == 0 and (proc.stdout or "").strip():
            data = json.loads(proc.stdout)
            streams = data.get("streams", [])
            v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
            has_audio = any(s.get("codec_type") == "audio" for s in streams)
            duration = float(data.get("format", {}).get("duration") or 0.0)
            if v_stream:
                fps_raw = v_stream.get("r_frame_rate", "24/1")
                if "/" in fps_raw:
                    num, den = fps_raw.split("/", 1)
                    fps = float(num) / max(float(den), 1.0)
                else:
                    fps = float(fps_raw)
                return VideoInfo(
                    width=int(v_stream.get("width", 0)),
                    height=int(v_stream.get("height", 0)),
                    duration_sec=duration,
                    fps=fps,
                    has_audio=has_audio,
                )

    # Fallback: OpenCV + ffmpeg -i (works seamlessly on Windows with imageio-ffmpeg)
    ffmpeg = get_ffmpeg_bin()
    proc = subprocess.run([ffmpeg, "-i", str(path)], **subprocess_text_kwargs())
    stderr_text = proc.stderr or ""
    duration_ff, has_audio = _parse_ffmpeg_duration_and_audio(stderr_text)

    cap = cv2.VideoCapture(str(path))
    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
    finally:
        cap.release()

    duration_cv = (frame_count / fps) if (fps > 0 and frame_count > 0) else 0.0
    duration = duration_ff if duration_ff > 0 else duration_cv

    # Parse dimensions from ffmpeg stderr if OpenCV returned 0 (e.g. some WebM alpha streams)
    if width == 0 or height == 0:
        dim_match = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", stderr_text)
        if dim_match:
            width = int(dim_match.group(1))
            height = int(dim_match.group(2))

    if width == 0 or height == 0:
        raise ValueError(f"Could not inspect video dimensions for {path}")

    return VideoInfo(
        width=width,
        height=height,
        duration_sec=duration,
        fps=fps if fps > 0 else 24.0,
        has_audio=has_audio,
    )


def extract_thumbnail(video_path: Path | str, output_path: Path | str, time_sec: float = 0.5) -> Path:
    """Extract a JPEG thumbnail frame from a video file."""
    ffmpeg = get_ffmpeg_bin()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{max(0.0, time_sec):.2f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "3",
        str(out),
    ]
    proc = subprocess.run(cmd, **subprocess_text_kwargs())
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f"Failed to extract thumbnail: {proc.stderr or ''}")
    return out
