from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class WordTimestamp:
    word: str
    start: float
    end: float


@dataclass(slots=True)
class SubtitleSegment:
    start: float
    end: float
    text: str
    words: list[WordTimestamp] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "words": [
                {"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3)}
                for w in self.words
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubtitleSegment:
        words = [
            WordTimestamp(
                word=str(w.get("word", "")),
                start=float(w.get("start", 0.0)),
                end=float(w.get("end", 0.0)),
            )
            for w in data.get("words", [])
        ]
        return cls(
            start=float(data.get("start", 0.0)),
            end=float(data.get("end", 0.0)),
            text=str(data.get("text", "")),
            words=words,
        )


@dataclass(frozen=True, slots=True)
class SubtitleStyle:
    name: str
    label: str
    font_name: str
    font_size: int
    primary_colour: str  # ASS &HAABBGGRR (active karaoke highlighted color)
    secondary_colour: str  # ASS &HAABBGGRR (before karaoke highlight)
    outline_colour: str
    back_colour: str
    outline: int
    shadow: int
    bold: int = -1


SUBTITLE_PRESETS: dict[str, SubtitleStyle] = {
    "viral_yellow": SubtitleStyle(
        name="viral_yellow",
        label="Вирусный жёлтый",
        font_name="DejaVu Sans",
        font_size=62,
        primary_colour="&H0000E5FF",  # Bright gold/yellow in BGR
        secondary_colour="&H00FFFFFF",
        outline_colour="&H00000000",
        back_colour="&H80000000",
        outline=5,
        shadow=2,
    ),
    "neon_cyan": SubtitleStyle(
        name="neon_cyan",
        label="Неон-циан",
        font_name="DejaVu Sans",
        font_size=60,
        primary_colour="&H00FFE600",  # Cyan in BGR
        secondary_colour="&H00F4F4F5",
        outline_colour="&H00180909",
        back_colour="&H80000000",
        outline=5,
        shadow=3,
    ),
    "clean_white": SubtitleStyle(
        name="clean_white",
        label="Чистый белый",
        font_name="DejaVu Sans",
        font_size=56,
        primary_colour="&H00FFFFFF",
        secondary_colour="&H00B8B8C2",
        outline_colour="&H00000000",
        back_colour="&H90000000",
        outline=4,
        shadow=1,
    ),
    "bold_vpn": SubtitleStyle(
        name="bold_vpn",
        label="Дерзкий лайм",
        font_name="DejaVu Sans",
        font_size=64,
        primary_colour="&H006EFF22",  # Lime green in BGR
        secondary_colour="&H00FFFFFF",
        outline_colour="&H00000000",
        back_colour="&H90000000",
        outline=6,
        shadow=2,
    ),
}


def build_segments_from_words(
    words: list[WordTimestamp],
    max_words_per_segment: int = 4,
    max_chars_per_segment: int = 28,
    max_gap_sec: float = 0.85,
) -> list[SubtitleSegment]:
    """Group word timestamps into readable vertical-video subtitle segments."""
    if not words:
        return []

    segments: list[SubtitleSegment] = []
    bucket: list[WordTimestamp] = []

    def _flush() -> None:
        if not bucket:
            return
        text = " ".join(w.word.strip() for w in bucket if w.word.strip())
        segments.append(
            SubtitleSegment(
                start=bucket[0].start,
                end=max(bucket[-1].end, bucket[0].start + 0.2),
                text=text,
                words=list(bucket),
            )
        )
        bucket.clear()

    for word in words:
        clean = word.word.strip()
        if not clean:
            continue
        if bucket:
            gap = word.start - bucket[-1].end
            projected_chars = sum(len(w.word) + 1 for w in bucket) + len(clean)
            if (
                len(bucket) >= max_words_per_segment
                or projected_chars > max_chars_per_segment
                or gap > max_gap_sec
            ):
                _flush()
        bucket.append(WordTimestamp(word=clean, start=word.start, end=word.end))

    _flush()
    return segments


def _format_ass_time(seconds: float) -> str:
    total_cs = max(0, round(seconds * 100))
    cs = total_cs % 100
    total_sec = total_cs // 100
    sec = total_sec % 60
    total_min = total_sec // 60
    minutes = total_min % 60
    hours = total_min // 60
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return text.replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def _build_karaoke_line(segment: SubtitleSegment) -> str:
    if segment.words:
        parts: list[str] = []
        for idx, word in enumerate(segment.words):
            dur_cs = max(8, round((word.end - word.start) * 100))
            suffix = " " if idx < len(segment.words) - 1 else ""
            parts.append(f"{{\\kf{dur_cs}}}{_escape_ass_text(word.word)}{suffix}")
        return "".join(parts)

    tokens = [t for t in segment.text.split() if t]
    if not tokens:
        return ""
    total_cs = max(20, round((segment.end - segment.start) * 100))
    per_word_cs = max(8, total_cs // len(tokens))
    parts = []
    for idx, token in enumerate(tokens):
        suffix = " " if idx < len(tokens) - 1 else ""
        parts.append(f"{{\\kf{per_word_cs}}}{_escape_ass_text(token)}{suffix}")
    return "".join(parts)


def generate_ass_subtitles(
    segments: list[SubtitleSegment],
    output_path: Path | str,
    preset_name: str = "viral_yellow",
    crop_mode: str = "cinema_blur",
) -> Path:
    """Write a 1080x1920 ASS subtitle file with word-level karaoke highlighting."""
    style = SUBTITLE_PRESETS.get(preset_name, SUBTITLE_PRESETS["viral_yellow"])
    # In cinema_* modes, the 16:9 frame sits vertically centered (y=656..1264).
    # MarginV=430 places subtitles cleanly below the movie frame without overlapping TikTok UI.
    # In smart_crop mode, MarginV=260 places subtitles in the lower third above platform controls.
    margin_v = 430 if crop_mode.startswith("cinema") else 260

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style.font_name},{style.font_size},{style.primary_colour},{style.secondary_colour},{style.outline_colour},{style.back_colour},{style.bold},0,0,0,100,100,0,0,1,{style.outline},{style.shadow},2,64,64,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for seg in segments:
        if seg.end <= seg.start:
            continue
        karaoke = _build_karaoke_line(seg)
        if not karaoke:
            continue
        start_s = _format_ass_time(seg.start)
        end_s = _format_ass_time(seg.end)
        lines.append(f"Dialogue: 0,{start_s},{end_s},Default,,0,0,0,,{karaoke}\n")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    return out
