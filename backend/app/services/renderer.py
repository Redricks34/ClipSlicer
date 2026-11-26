from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from app.services.ffmpeg_utils import (
    detect_gpu_encoder,
    get_ffmpeg_bin,
    probe_video,
    subprocess_text_kwargs,
)
from app.services.reframer import compute_smart_crop_x, track_subject_x_positions

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RenderOptions:
    input_path: Path
    output_path: Path
    start_time: float
    end_time: float
    crop_mode: str = "cinema_blur"  # cinema_blur | cinema_dark | smart_crop
    banner_path: Path | None = None
    banner_mime: str = "video/webm"
    banner_width: int = 980
    banner_height: int = 170
    banner_top_margin: int = 64
    banner_x: int | None = None
    banner_opacity: float = 0.96
    ass_path: Path | None = None
    ass_filename: str | None = None
    smart_crop_x: int | None = None
    render_device: str = "cpu"  # cpu | gpu


def _banner_input_args(banner_path: Path, banner_mime: str) -> list[str]:
    ext = banner_path.suffix.lower()
    args: list[str] = []
    if ext == ".gif" or banner_mime == "image/gif":
        args.extend(["-ignore_loop", "0"])
    elif ext in {".png", ".webp"}:
        args.extend(["-loop", "1"])
    else:
        args.extend(["-stream_loop", "-1"])
        if ext == ".webm" or banner_mime == "video/webm":
            args.extend(["-c:v", "libvpx-vp9"])
    args.extend(["-i", str(banner_path.resolve())])
    return args


def build_ffmpeg_command(opts: RenderOptions, *, has_audio: bool = True) -> list[str]:
    """Build FFmpeg command producing 1080x1920 vertical video with top animated banner and karaoke ASS."""
    ffmpeg = get_ffmpeg_bin()
    duration = max(0.2, opts.end_time - opts.start_time)

    cmd: list[str] = [
        ffmpeg,
        "-y",
        "-ss",
        f"{max(0.0, opts.start_time):.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(opts.input_path.resolve()),
    ]

    has_banner = opts.banner_path is not None
    if has_banner and opts.banner_path is not None:
        cmd.extend(_banner_input_args(opts.banner_path, opts.banner_mime))

    # Build base 1080x1920 canvas according to crop_mode
    filters: list[str] = []
    if opts.crop_mode == "smart_crop":
        if opts.smart_crop_x is not None:
            crop_expr = f"crop=ih*9/16:ih:{opts.smart_crop_x}:0"
        else:
            crop_expr = "crop=ih*9/16:ih:(iw-ih*9/16)/2:0"
        filters.append(f"[0:v]{crop_expr},scale=1080:1920,setsar=1[base]")
    elif opts.crop_mode == "cinema_dark":
        filters.append(
            "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=#090D16,setsar=1[base]"
        )
    else:
        # cinema_blur: blurred 9:16 ambient background + centered uncropped 16:9 clip
        filters.append("[0:v]split=2[bg_src][fg_src]")
        filters.append(
            "[bg_src]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=28,eq=brightness=-0.18:saturation=1.1[bg]"
        )
        filters.append("[fg_src]scale=1080:-2:force_original_aspect_ratio=decrease[fg]")
        filters.append("[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[base]")

    current_label = "base"

    # Banner overlay at configurable position across the 1080x1920 screen
    if has_banner:
        alpha = max(0.1, min(1.0, opts.banner_opacity))
        x_expr = f"{max(0, min(1080, opts.banner_x))}" if opts.banner_x is not None else "(W-w)/2"
        y_pos = max(0, min(1880, opts.banner_top_margin))
        filters.append(
            f"[1:v]scale={opts.banner_width}:{opts.banner_height}:force_original_aspect_ratio=decrease,"
            f"format=rgba,colorchannelmixer=aa={alpha:.2f}[ban]"
        )
        filters.append(
            f"[{current_label}][ban]overlay={x_expr}:{y_pos}:shortest=1[with_banner]"
        )
        current_label = "with_banner"

    ass_name = opts.ass_filename or (opts.ass_path.name if opts.ass_path else None)
    if ass_name:
        filters.append(f"[{current_label}]ass={ass_name}[vout]")
        current_label = "vout"

    filter_complex = ";".join(filters)
    cmd.extend(["-filter_complex", filter_complex, "-map", f"[{current_label}]"])

    if has_audio:
        cmd.extend(["-map", "0:a:0?", "-c:a", "aac", "-b:a", "128k"])
    else:
        cmd.append("-an")

    video_codec_args = _select_video_codec_args(opts.render_device)
    cmd.extend(
        [
            "-t",
            f"{duration:.3f}",
            *video_codec_args,
            "-movflags",
            "+faststart",
            str(opts.output_path.resolve()),
        ]
    )
    return cmd


def _select_video_codec_args(render_device: str) -> list[str]:
    if render_device == "gpu":
        gpu_enc = detect_gpu_encoder()
        if gpu_enc == "h264_nvenc":
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p"]
        if gpu_enc == "h264_qsv":
            return ["-c:v", "h264_qsv", "-global_quality", "22", "-pix_fmt", "nv12"]
        if gpu_enc == "h264_amf":
            return ["-c:v", "h264_amf", "-rc", "cqp", "-qp_i", "22", "-qp_p", "22", "-pix_fmt", "yuv420p"]
        if gpu_enc == "h264_mf":
            return ["-c:v", "h264_mf", "-b:v", "6M", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]


def render_clip(opts: RenderOptions) -> Path:
    """Render a vertical 1080x1920 clip with top animated banner and ASS karaoke subtitles."""
    opts.output_path.parent.mkdir(parents=True, exist_ok=True)
    info = probe_video(opts.input_path)

    if opts.crop_mode == "smart_crop" and opts.smart_crop_x is None:
        positions = track_subject_x_positions(
            opts.input_path,
            start_time=opts.start_time,
            end_time=opts.end_time,
        )
        avg_center = sum(positions) / len(positions) if positions else (info.width / 2.0)
        opts.smart_crop_x = compute_smart_crop_x(
            source_w=info.width,
            source_h=info.height,
            center_x=avg_center,
        )

    cwd = str(opts.ass_path.parent.resolve()) if opts.ass_path else None
    cmd = build_ffmpeg_command(opts, has_audio=info.has_audio)
    proc = subprocess.run(cmd, cwd=cwd, **subprocess_text_kwargs())
    if (proc.returncode != 0 or not opts.output_path.exists()) and opts.render_device == "gpu":
        logger.warning("GPU FFmpeg render failed (code=%s); falling back to CPU libx264", proc.returncode)
        cpu_opts = replace(opts, render_device="cpu")
        cmd_cpu = build_ffmpeg_command(cpu_opts, has_audio=info.has_audio)
        proc = subprocess.run(cmd_cpu, cwd=cwd, **subprocess_text_kwargs())

    if proc.returncode != 0 or not opts.output_path.exists():
        err_tail = (proc.stderr or "")[-1500:]
        raise RuntimeError(f"FFmpeg render failed (code {proc.returncode}): {err_tail}")
    return opts.output_path
