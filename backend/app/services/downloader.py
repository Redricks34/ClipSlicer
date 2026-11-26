from __future__ import annotations

import ipaddress
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

from app.services.ffmpeg_utils import get_ffmpeg_bin


@dataclass(slots=True)
class DownloadResult:
    file_path: Path
    title: str


def validate_url(url: str) -> str:
    """Validate an external HTTP/HTTPS video URL and block local/private targets."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http and https URLs are supported")
    host = (parsed.hostname or "").lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        raise ValueError("Localhost URLs are not allowed")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Private IP URLs are not allowed")
    except ValueError as exc:
        if "Private IP" in str(exc) or "Localhost" in str(exc):
            raise
    return cleaned


def _sanitize_stem(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9А-Яа-яЁё_-]+", "_", name).strip("_")
    return safe[:60] or "video"


def download_from_url(
    url: str,
    target_dir: Path | str,
    *,
    proxy: str = "",
    progress_callback: Callable[[float, str], None] | None = None,
) -> DownloadResult:
    """Download video from YouTube, Twitch, Kick, TikTok, or direct link via yt-dlp."""
    valid_url = validate_url(url)
    dest_dir = Path(target_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    uid = uuid.uuid4().hex[:10]
    outtmpl = str(dest_dir / f"{uid}_%(title).50s.%(ext)s")
    ffmpeg_bin = str(Path(get_ffmpeg_bin()).resolve())

    def _hook(status_dict: dict) -> None:
        if progress_callback is None:
            return
        st = status_dict.get("status")
        if st == "downloading":
            total = status_dict.get("total_bytes") or status_dict.get("total_bytes_estimate") or 0
            downloaded = status_dict.get("downloaded_bytes") or 0
            pct = (downloaded / total * 100.0) if total > 0 else 0.0
            speed = status_dict.get("speed")
            speed_str = f" ({speed / (1024 * 1024):.1f} МБ/с)" if speed else ""
            progress_callback(min(100.0, pct), f"Скачивание видео: {pct:.0f}%{speed_str}")
        elif st == "finished":
            progress_callback(100.0, "Обработка загруженного видео...")

    ydl_opts: dict = {
        "outtmpl": outtmpl,
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*+ba/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ffmpeg_location": ffmpeg_bin,
        "socket_timeout": 30,
        "progress_hooks": [_hook],
    }
    if proxy.strip():
        ydl_opts["proxy"] = proxy.strip()

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(valid_url, download=True)
        title = str(info.get("title") or "Видео по ссылке")
        file_path: Path | None = None
        requested = info.get("requested_downloads") or []
        if requested and requested[0].get("filepath"):
            file_path = Path(requested[0]["filepath"])
        if file_path is None or not file_path.exists():
            # Fallback to searching directory by prefix
            matches = sorted(dest_dir.glob(f"{uid}_*"))
            if matches:
                file_path = matches[0]
        if file_path is None or not file_path.exists():
            raise RuntimeError("yt-dlp finished without producing an output video file")

    return DownloadResult(file_path=file_path, title=title)


def save_uploaded_video(src_file, filename: str, target_dir: Path | str) -> DownloadResult:
    """Stream an uploaded video file object safely to target_dir."""
    dest_dir = Path(target_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower() or ".mp4"
    if ext not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
        raise ValueError(f"Unsupported video format: {ext}")
    stem = _sanitize_stem(Path(filename).stem)
    out_path = dest_dir / f"{uuid.uuid4().hex[:10]}_{stem}{ext}"
    with out_path.open("wb") as out:
        shutil.copyfileobj(src_file, out, length=1024 * 1024)
    return DownloadResult(file_path=out_path, title=Path(filename).stem or "Загруженное видео")
