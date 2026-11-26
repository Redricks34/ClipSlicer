from __future__ import annotations

from pathlib import Path

from app.services.subtitles import (
    SUBTITLE_PRESETS,
    SubtitleSegment,
    WordTimestamp,
    build_segments_from_words,
    generate_ass_subtitles,
)


def test_build_segments_from_words_wraps_lines() -> None:
    words = [
        WordTimestamp(word="Смотри", start=0.0, end=0.4),
        WordTimestamp(word="что", start=0.45, end=0.7),
        WordTimestamp(word="случилось", start=0.75, end=1.2),
        WordTimestamp(word="в", start=1.25, end=1.4),
        WordTimestamp(word="самом", start=1.45, end=1.8),
        WordTimestamp(word="конце", start=1.85, end=2.3),
        WordTimestamp(word="фильма!", start=2.35, end=2.9),
    ]
    segments = build_segments_from_words(words, max_words_per_segment=4)
    assert len(segments) == 2
    assert segments[0].text == "Смотри что случилось в"
    assert segments[1].text == "самом конце фильма!"
    assert segments[0].start == 0.0
    assert segments[1].end == 2.9


def test_generate_ass_subtitles_karaoke_cyrillic_and_presets(tmp_path: Path) -> None:
    segments = [
        SubtitleSegment(
            start=0.5,
            end=2.2,
            text="Быстрый VPN без лагов",
            words=[
                WordTimestamp(word="Быстрый", start=0.5, end=0.9),
                WordTimestamp(word="VPN", start=0.95, end=1.3),
                WordTimestamp(word="без", start=1.35, end=1.7),
                WordTimestamp(word="лагов", start=1.75, end=2.2),
            ],
        )
    ]

    for preset_name in ("viral_yellow", "neon_cyan", "clean_white", "bold_vpn"):
        assert preset_name in SUBTITLE_PRESETS

    cinema_ass = tmp_path / "cinema.ass"
    generate_ass_subtitles(
        segments,
        output_path=cinema_ass,
        preset_name="viral_yellow",
        crop_mode="cinema_blur",
    )
    content_cinema = cinema_ass.read_text(encoding="utf-8")
    assert "[Script Info]" in content_cinema
    assert "PlayResX: 1080" in content_cinema
    assert "PlayResY: 1920" in content_cinema
    assert r"\kf" in content_cinema
    assert "Быстрый" in content_cinema

    smart_ass = tmp_path / "smart.ass"
    generate_ass_subtitles(
        segments,
        output_path=smart_ass,
        preset_name="neon_cyan",
        crop_mode="smart_crop",
    )
    content_smart = smart_ass.read_text(encoding="utf-8")
    assert r"\kf" in content_smart
    # cinema_blur puts subtitles lower (below centered 16:9 frame) or different MarginV vs smart_crop
    assert content_cinema != content_smart


def test_generate_ass_subtitles_from_edited_text_without_words(tmp_path: Path) -> None:
    edited = [
        SubtitleSegment(start=0.0, end=1.8, text="Отредактированная строка субтитров", words=[]),
    ]
    out = tmp_path / "edited.ass"
    generate_ass_subtitles(edited, output_path=out, preset_name="bold_vpn", crop_mode="cinema_dark")
    txt = out.read_text(encoding="utf-8")
    assert "Отредактированная" in txt
    assert r"\kf" in txt
