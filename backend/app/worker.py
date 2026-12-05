from __future__ import annotations

import json
import logging
import os
import shutil
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_session_factory, init_db
from app.models import AppSetting, Banner, Clip, Project
from app.security import TokenCipher
from app.services.analyzer import HeuristicHighlightFinder, HybridHighlightAnalyzer, LLMHighlightFinder
from app.services.downloader import download_from_url
from app.services.ffmpeg_utils import extract_thumbnail, probe_video
from app.services.publisher import PublicationService
from app.services.queue import QUEUE_KEY, TaskQueue
from app.services.renderer import RenderOptions, render_clip
from app.services.subtitles import SubtitleSegment, generate_ass_subtitles
from app.services.tagging import build_clip_description, generate_clip_tags
from app.services.transcriber import transcribe_video

logger = logging.getLogger(__name__)


def _emit(
    queue: TaskQueue | None,
    db: Session,
    project: Project,
    *,
    status: str,
    progress_pct: int,
    stage_message: str,
    error_message: str | None = None,
) -> None:
    project.status = status
    project.progress_pct = progress_pct
    project.stage_message = stage_message
    project.error_message = error_message
    db.commit()
    if queue is not None:
        queue.publish_progress(
            project.id,
            {
                "project_id": project.id,
                "status": status,
                "progress_pct": progress_pct,
                "stage_message": stage_message,
                "error_message": error_message,
            },
        )


def _load_llm_finder(db: Session, settings: Settings) -> LLMHighlightFinder | None:
    cipher = TokenCipher(settings.app_secret_key)

    def _get(key: str, default: str = "") -> str:
        row = db.get(AppSetting, key)
        if row is None or not row.value:
            return default
        if row.value_encrypted:
            try:
                return cipher.decrypt(row.value)
            except Exception:
                return default
        return row.value

    provider = _get("llm_provider", settings.llm_provider)
    api_key = _get("llm_api_key", settings.llm_api_key)
    base_url = _get("llm_base_url", settings.llm_base_url)
    model = _get("llm_model", settings.llm_model)
    finder = LLMHighlightFinder(provider=provider, api_key=api_key, base_url=base_url, model=model)
    return finder if finder.is_configured else None


def _slice_segments_for_clip(
    segments: list[SubtitleSegment],
    start_time: float,
    end_time: float,
) -> list[dict[str, Any]]:
    sliced: list[dict[str, Any]] = []
    for seg in segments:
        if seg.end < start_time or seg.start > end_time:
            continue
        rel_start = max(0.0, seg.start - start_time)
        rel_end = max(rel_start + 0.15, min(end_time - start_time, seg.end - start_time))
        rel_words = [
            {
                "word": w.word,
                "start": round(max(0.0, w.start - start_time), 3),
                "end": round(max(0.05, min(end_time - start_time, w.end - start_time)), 3),
            }
            for w in seg.words
            if w.end >= start_time and w.start <= end_time
        ]
        sliced.append(
            {
                "start": round(rel_start, 3),
                "end": round(rel_end, 3),
                "text": seg.text,
                "words": rel_words,
            }
        )
    if not sliced:
        # Add concise placeholder caption when video has no speech
        clip_dur = max(1.0, end_time - start_time)
        sliced.append(
            {
                "start": 0.2,
                "end": round(min(clip_dur - 0.1, 2.8), 3),
                "text": "Смотри до конца!",
                "words": [],
            }
        )
    return sliced


def _resolve_banner(db: Session, settings: Settings, banner_id: str | None) -> tuple[Path | None, Banner | None]:
    if not banner_id:
        return None, None
    banner = db.get(Banner, banner_id)
    if banner is None:
        return None, None
    p = Path(banner.file_path)
    if not p.is_absolute():
        p = settings.storage_path / p
    return (p if p.exists() else None), banner


def _read_render_device(db: Session, settings: Settings) -> str:
    row = db.get(AppSetting, "render_device")
    val = (row.value if (row and row.value) else settings.render_device).lower().strip()
    return val if val in {"cpu", "gpu"} else "cpu"


def _split_block_parts(
    start_time: float,
    end_time: float,
    part_duration_sec: int,
) -> list[tuple[float, float]]:
    """Split a long block window into sequential short clip intervals."""
    total_dur = end_time - start_time
    part_len = max(5.0, float(part_duration_sec))
    if total_dur <= part_len * 1.25:
        return [(round(start_time, 2), round(end_time, 2))]

    parts: list[tuple[float, float]] = []
    cursor = start_time
    while cursor < end_time - 0.1:
        nxt = min(end_time, cursor + part_len)
        if end_time - nxt < max(6.0, part_len * 0.35) and nxt < end_time:
            nxt = end_time
        parts.append((round(cursor, 2), round(nxt, 2)))
        if nxt >= end_time:
            break
        cursor = nxt
    return parts


def _render_single_clip_record(db: Session, settings: Settings, project: Project, clip: Clip) -> None:
    if not project.source_path:
        raise RuntimeError("Project source video path is missing")
    source_path = Path(project.source_path)
    if not source_path.is_absolute():
        source_path = settings.storage_path / source_path

    clip_dir = settings.clips_dir / project.id
    clip_dir.mkdir(parents=True, exist_ok=True)
    ass_path = clip_dir / f"{clip.id}.ass"
    out_video = clip_dir / f"{clip.id}.mp4"
    out_thumb = clip_dir / f"{clip.id}.jpg"

    segs = [SubtitleSegment.from_dict(item) for item in (clip.subtitles_json or [])]
    if not segs and project.transcript_json:
        all_segs = [SubtitleSegment.from_dict(item) for item in project.transcript_json]
        sliced = _slice_segments_for_clip(all_segs, clip.start_time, clip.end_time)
        clip.subtitles_json = sliced
        segs = [SubtitleSegment.from_dict(item) for item in sliced]

    generate_ass_subtitles(
        segs,
        output_path=ass_path,
        preset_name=clip.subtitle_preset,
        crop_mode=clip.crop_mode,
    )

    render_device = _read_render_device(db, settings)
    banner_path, banner_obj = _resolve_banner(db, settings, clip.banner_id or project.banner_id)
    opts = RenderOptions(
        input_path=source_path,
        output_path=out_video,
        start_time=clip.start_time,
        end_time=clip.end_time,
        crop_mode=clip.crop_mode,
        banner_path=banner_path,
        banner_mime=banner_obj.mime_type if banner_obj else "video/webm",
        banner_width=banner_obj.width if banner_obj else 980,
        banner_height=banner_obj.height if banner_obj else 170,
        banner_top_margin=banner_obj.top_margin if banner_obj else 64,
        banner_x=banner_obj.placement_x if banner_obj else None,
        banner_opacity=banner_obj.opacity if banner_obj else 0.96,
        ass_path=ass_path,
        render_device=render_device,
    )
    render_clip(opts)
    extract_thumbnail(out_video, out_thumb, time_sec=min(0.8, max(0.1, (clip.end_time - clip.start_time) / 3)))

    clip.output_path = str(out_video)
    clip.thumbnail_path = str(out_thumb)
    clip.status = "ready"
    clip.error_message = None
    db.commit()


def process_project_task(project_id: str, settings: Settings, queue: TaskQueue | None = None) -> None:
    db = get_session_factory(settings)()
    try:
        project = db.get(Project, project_id)
        if project is None:
            logger.warning("Project %s not found in worker DB (%s)", project_id, settings.database_url)
            return

        # 1. Download if URL source (reuse already-cached local download if available)
        if project.source_type == "url" and not project.source_path:
            assert project.source_url is not None
            reused = False
            cached_candidates = db.scalars(
                select(Project)
                .where(
                    Project.source_url == project.source_url,
                    Project.id != project.id,
                    Project.source_path.is_not(None),
                )
                .order_by(Project.created_at.desc())
            ).all()
            for cached in cached_candidates:
                if not cached.source_path:
                    continue
                cached_file = Path(cached.source_path)
                if cached_file.is_file() and cached_file.stat().st_size > 1024:
                    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
                    reused_path = (
                        settings.uploads_dir / f"{uuid.uuid4().hex[:10]}{cached_file.suffix or '.mp4'}"
                    )
                    try:
                        os.link(cached_file, reused_path)
                    except OSError:
                        shutil.copy2(cached_file, reused_path)
                    project.source_path = str(reused_path)
                    if (
                        (not project.title or project.title == "Видео по ссылке")
                        and cached.title
                        and cached.title != "Видео по ссылке"
                    ):
                        project.title = cached.title[:190]
                    db.commit()
                    reused = True
                    break

            if not reused:
                _emit(
                    queue,
                    db,
                    project,
                    status="downloading",
                    progress_pct=10,
                    stage_message="Скачивание видео по ссылке...",
                )
                proxy_row = db.get(AppSetting, "ytdlp_proxy")
                proxy_val = proxy_row.value if (proxy_row and proxy_row.value) else settings.ytdlp_proxy
                last_emit_ts = [0.0]

                def _on_dl_progress(pct: float, msg: str) -> None:
                    now = time.monotonic()
                    if now - last_emit_ts[0] < 1.5 and pct < 99.0:
                        return
                    last_emit_ts[0] = now
                    mapped_pct = min(28, 10 + int(pct * 0.18))
                    _emit(queue, db, project, status="downloading", progress_pct=mapped_pct, stage_message=msg)

                dl = download_from_url(
                    project.source_url,
                    settings.uploads_dir,
                    proxy=proxy_val,
                    progress_callback=_on_dl_progress,
                )
                project.source_path = str(dl.file_path)
                if not project.title or project.title == "Видео по ссылке":
                    project.title = dl.title[:190]
                db.commit()

        assert project.source_path is not None
        src_path = Path(project.source_path)
        info = probe_video(src_path)
        project.duration_sec = info.duration_sec
        project.width = info.width
        project.height = info.height
        db.commit()

        # 2 & 3. Speech recognition + AI / Hybrid highlight analysis
        whisper_row = db.get(AppSetting, "whisper_model")
        whisper_model = whisper_row.value if (whisper_row and whisper_row.value) else settings.whisper_model
        render_device = _read_render_device(db, settings)
        asr_device = "cuda" if render_device == "gpu" else settings.whisper_device
        asr_compute = "float16" if asr_device == "cuda" else settings.whisper_compute_type

        is_blocks = (project.slicing_mode or "blocks") == "blocks"
        if is_blocks:
            eff_block = max(10, min(int(project.block_duration_sec or 180), max(10, int(info.duration_sec))))
            analyze_min = eff_block
            analyze_max = eff_block
        else:
            analyze_min = project.min_clip_sec
            analyze_max = project.max_clip_sec

        skip_intro_row = db.get(AppSetting, "skip_series_intro")
        skip_series_intro = (
            skip_intro_row.value.lower().strip() in {"1", "true", "yes"}
            if (skip_intro_row is not None and skip_intro_row.value is not None)
            else settings.skip_series_intro
        )

        llm_finder = _load_llm_finder(db, settings)
        analyzer = HybridHighlightAnalyzer(
            llm_finder=llm_finder,
            heuristic_finder=HeuristicHighlightFinder(),
        )

        segments: list[SubtitleSegment] = []
        if llm_finder is None and info.duration_sec > 600.0:
            # Fast path for long movies/series without cloud LLM: find highlights by audio/scenes first,
            # then transcribe only the selected block/clip windows for karaoke subtitles.
            _emit(queue, db, project, status="analyzing", progress_pct=30, stage_message="Поиск интересных сцен и аудио-пиков...")
            candidates = analyzer.analyze(
                video_path=src_path,
                duration_sec=info.duration_sec,
                segments=[],
                max_clips=project.max_clips,
                min_clip_sec=analyze_min,
                max_clip_sec=analyze_max,
                skip_series_intro=skip_series_intro,
            )
            total_cand = max(1, len(candidates))
            for idx, cand in enumerate(candidates, start=1):
                pct = 35 + int((idx - 1) / total_cand * 18)
                label = "блока" if is_blocks else "клипа"
                _emit(
                    queue,
                    db,
                    project,
                    status="transcribing",
                    progress_pct=pct,
                    stage_message=f"Распознавание речи для {label} {idx} из {total_cand}...",
                )
                clip_segs = transcribe_video(
                    src_path,
                    language=project.language,
                    model_name=whisper_model,
                    device=asr_device,
                    compute_type=asr_compute,
                    start_time=cand.start_time,
                    end_time=cand.end_time,
                )
                segments.extend(clip_segs)
            project.transcript_json = [seg.to_dict() for seg in segments]
            db.commit()
        else:
            _emit(queue, db, project, status="transcribing", progress_pct=30, stage_message="Распознавание речи (Whisper)...")
            last_asr_emit = [0.0]

            def _on_asr_progress(done_sec: float, total_sec: float) -> None:
                now = time.monotonic()
                if now - last_asr_emit[0] < 1.5:
                    return
                last_asr_emit[0] = now
                ratio = (done_sec / total_sec) if total_sec > 0 else 0.0
                pct = min(48, 30 + int(ratio * 18))
                _emit(
                    queue,
                    db,
                    project,
                    status="transcribing",
                    progress_pct=pct,
                    stage_message=f"Распознавание речи: {int(done_sec)} / {int(total_sec)} сек...",
                )

            segments = transcribe_video(
                src_path,
                language=project.language,
                model_name=whisper_model,
                device=asr_device,
                compute_type=asr_compute,
                progress_callback=_on_asr_progress,
            )
            project.transcript_json = [seg.to_dict() for seg in segments]
            db.commit()

            _emit(queue, db, project, status="analyzing", progress_pct=50, stage_message="ИИ ищет интересные и смешные моменты...")
            candidates = analyzer.analyze(
                video_path=src_path,
                duration_sec=info.duration_sec,
                segments=segments,
                max_clips=project.max_clips,
                min_clip_sec=analyze_min,
                max_clip_sec=analyze_max,
                skip_series_intro=skip_series_intro,
            )

        # Replace existing clips if reprocessing
        for old_clip in list(project.clips):
            db.delete(old_clip)
        db.flush()

        def _cfg_str(key: str, default: str) -> str:
            r = db.get(AppSetting, key)
            return r.value if (r is not None and r.value is not None) else default

        def _cfg_bool(key: str, default: bool) -> bool:
            return _cfg_str(key, "true" if default else "false").lower().strip() in {"1", "true", "yes"}

        auto_tags_enabled = _cfg_bool("auto_generate_tags", settings.auto_generate_tags)
        include_vpn_tags = _cfg_bool("auto_include_vpn_tag", settings.auto_include_vpn_tag)
        base_tags_csv = _cfg_str("default_base_tags", settings.default_base_tags)
        vpn_tags_csv = _cfg_str("vpn_promo_tags", settings.vpn_promo_tags)
        desc_template = _cfg_str("default_description_template", settings.default_description_template)
        _, project_banner = _resolve_banner(db, settings, project.banner_id)

        created_clips: list[Clip] = []
        for b_idx, cand in enumerate(candidates, start=1):
            if is_blocks:
                parts = _split_block_parts(
                    cand.start_time,
                    cand.end_time,
                    project.part_duration_sec or 30,
                )
                part_total = len(parts)
                for p_idx, (p_start, p_end) in enumerate(parts, start=1):
                    sliced_subs = _slice_segments_for_clip(segments, p_start, p_end)
                    block_label = f"Блок #{b_idx}: {cand.title}" if not cand.title.startswith("Момент #") else cand.title
                    part_title = f"{block_label} · Часть {p_idx}/{part_total}"[:195]
                    transcript_txt = " ".join(str(s.get("text", "")) for s in sliced_subs)
                    tags = generate_clip_tags(
                        project_title=project.title,
                        clip_title=part_title,
                        transcript_text=transcript_txt,
                        base_tags_csv=base_tags_csv,
                        vpn_promo_tags_csv=vpn_tags_csv,
                        banner=project_banner,
                        auto_generate=auto_tags_enabled,
                        include_vpn=include_vpn_tags,
                    )
                    desc = build_clip_description(
                        template=desc_template,
                        project_title=project.title,
                        clip_title=part_title,
                        hook_text=cand.hook_text,
                        part_index=p_idx,
                        part_total=part_total,
                        banner=project_banner,
                    )
                    c = Clip(
                        project_id=project.id,
                        banner_id=project.banner_id,
                        title=part_title,
                        description=desc,
                        hook_text=cand.hook_text,
                        reason=cand.reason,
                        viral_score=cand.viral_score,
                        block_index=b_idx,
                        block_title=block_label[:195],
                        part_index=p_idx,
                        part_total=part_total,
                        start_time=p_start,
                        end_time=p_end,
                        crop_mode=project.crop_mode,
                        subtitle_preset=project.subtitle_preset,
                        subtitles_json=sliced_subs,
                        hashtags_json=tags if tags else list(cand.hashtags),
                        status="rendering",
                    )
                    db.add(c)
                    created_clips.append(c)
            else:
                sliced_subs = _slice_segments_for_clip(segments, cand.start_time, cand.end_time)
                transcript_txt = " ".join(str(s.get("text", "")) for s in sliced_subs)
                tags = generate_clip_tags(
                    project_title=project.title,
                    clip_title=cand.title,
                    transcript_text=transcript_txt,
                    base_tags_csv=base_tags_csv,
                    vpn_promo_tags_csv=vpn_tags_csv,
                    banner=project_banner,
                    auto_generate=auto_tags_enabled,
                    include_vpn=include_vpn_tags,
                )
                desc = build_clip_description(
                    template=desc_template,
                    project_title=project.title,
                    clip_title=cand.title,
                    hook_text=cand.hook_text,
                    banner=project_banner,
                )
                c = Clip(
                    project_id=project.id,
                    banner_id=project.banner_id,
                    title=cand.title,
                    description=desc,
                    hook_text=cand.hook_text,
                    reason=cand.reason,
                    viral_score=cand.viral_score,
                    start_time=cand.start_time,
                    end_time=cand.end_time,
                    crop_mode=project.crop_mode,
                    subtitle_preset=project.subtitle_preset,
                    subtitles_json=sliced_subs,
                    hashtags_json=tags if tags else list(cand.hashtags),
                    status="rendering",
                )
                db.add(c)
                created_clips.append(c)
        db.commit()

        # 4. Render clips with top animated banner + karaoke subtitles
        total = max(1, len(created_clips))
        for idx, clip in enumerate(created_clips, start=1):
            pct = 55 + int((idx - 1) / total * 40)
            _emit(
                queue,
                db,
                project,
                status="rendering",
                progress_pct=pct,
                stage_message=f"Рендер клипа {idx} из {total} (9:16 + баннер + субтитры)...",
            )
            _render_single_clip_record(db, settings, project, clip)

        # 5. Autopilot scheduling if enabled
        if project.autopilot_enabled and project.autopilot_account_ids_json and created_clips:
            pub_service = PublicationService(db, settings)
            pub_service.schedule_batch(
                clip_ids=[c.id for c in created_clips],
                account_ids=list(project.autopilot_account_ids_json),
                start_at=datetime.now(UTC),
                interval_hours=project.autopilot_interval_hours,
            )

        _emit(queue, db, project, status="completed", progress_pct=100, stage_message=f"Готово: {len(created_clips)} клипов")
    except Exception as exc:
        logger.exception("Project %s failed", project_id)
        project = db.get(Project, project_id)
        if project is not None:
            _emit(
                queue,
                db,
                project,
                status="failed",
                progress_pct=100,
                stage_message="Ошибка обработки",
                error_message=str(exc)[:1000],
            )
    finally:
        db.close()


def rerender_clip_task(clip_id: str, settings: Settings, queue: TaskQueue | None = None) -> None:
    db = get_session_factory(settings)()
    try:
        clip = db.get(Clip, clip_id)
        if clip is None:
            return
        project = db.get(Project, clip.project_id)
        if project is None:
            return
        clip.status = "rendering"
        clip.error_message = None
        db.commit()
        _render_single_clip_record(db, settings, project, clip)
        if queue is not None:
            queue.publish_progress(
                project.id,
                {"project_id": project.id, "clip_id": clip.id, "status": "clip_ready"},
            )
    except Exception as exc:
        logger.exception("Rerender clip %s failed", clip_id)
        clip = db.get(Clip, clip_id)
        if clip is not None:
            clip.status = "failed"
            clip.error_message = str(exc)[:1000]
            db.commit()
    finally:
        db.close()


def handle_task_message(message: dict[str, Any], settings: Settings, queue: TaskQueue | None = None) -> None:
    task_type = message.get("type")
    payload = message.get("payload") or {}
    logger.info("Processing task type=%s payload=%s", task_type, payload)
    if task_type == "process_project":
        process_project_task(str(payload["project_id"]), settings, queue)
    elif task_type == "rerender_clip":
        rerender_clip_task(str(payload["clip_id"]), settings, queue)
    elif task_type == "publish_due":
        db = get_session_factory(settings)()
        try:
            PublicationService(db, settings).run_due_jobs()
        finally:
            db.close()


def run_worker_loop() -> None:  # pragma: no cover - standalone Docker worker entrypoint
    import redis

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [worker] %(levelname)s %(message)s")
    settings = get_settings()
    init_db(settings)
    queue = TaskQueue(settings)
    if not settings.redis_url.strip():
        raise RuntimeError("REDIS_URL must be set when running standalone worker process")

    r = redis.Redis.from_url(settings.redis_url.strip(), decode_responses=True)
    logger.info("AutoTTVideo worker connected to Redis, waiting for jobs...")
    last_scheduler_tick = 0.0
    while True:
        item = r.blpop(QUEUE_KEY, timeout=2)
        if item:
            _, raw = item
            try:
                msg = json.loads(raw)
                handle_task_message(msg, settings, queue)
            except Exception:
                logger.exception("Failed to process queued message: %s", raw)

        now = time.monotonic()
        if now - last_scheduler_tick >= settings.scheduler_poll_interval_seconds:
            last_scheduler_tick = now
            db = get_session_factory(settings)()
            try:
                PublicationService(db, settings).run_due_jobs()
            except Exception:
                logger.exception("Worker scheduled publication poll failed")
            finally:
                db.close()


if __name__ == "__main__":  # pragma: no cover
    run_worker_loop()
