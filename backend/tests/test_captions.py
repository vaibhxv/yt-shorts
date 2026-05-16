from __future__ import annotations

from pathlib import Path

from app.core.schemas import CaptionStyle
from app.pipeline.align import Word
from app.pipeline.captions import _ass_time, _group_into_phrases, write_ass


def _words(*items: tuple[str, float, float, int]) -> list[Word]:
    return [Word(text=t, start_s=s, end_s=e, beat_index=b) for t, s, e, b in items]


def test_ass_time_formats() -> None:
    assert _ass_time(0.0) == "0:00:00.00"
    assert _ass_time(1.5) == "0:00:01.50"
    assert _ass_time(65.25) == "0:01:05.25"
    assert _ass_time(3661.999) == "1:01:01.99" or _ass_time(3661.999) == "1:01:02.00"


def test_group_breaks_on_beat_boundary() -> None:
    words = _words(
        ("hello", 0.0, 0.3, 0),
        ("world", 0.3, 0.6, 0),
        ("next", 0.7, 0.9, 1),  # new beat
    )
    phrases = _group_into_phrases(words)
    assert len(phrases) == 2
    assert [w.text for w in phrases[0]] == ["hello", "world"]
    assert [w.text for w in phrases[1]] == ["next"]


def test_group_breaks_on_long_silence() -> None:
    words = _words(
        ("a", 0.0, 0.1, 0),
        ("b", 0.15, 0.25, 0),
        # 500 ms gap > PHRASE_BREAK_GAP_S
        ("c", 0.75, 0.85, 0),
    )
    phrases = _group_into_phrases(words)
    assert len(phrases) == 2


def test_group_caps_at_three_words() -> None:
    words = _words(
        ("a", 0.0, 0.1, 0),
        ("b", 0.1, 0.2, 0),
        ("c", 0.2, 0.3, 0),
        ("d", 0.3, 0.4, 0),
    )
    phrases = _group_into_phrases(words)
    assert len(phrases) == 2
    assert len(phrases[0]) == 3


def test_write_ass_produces_dialogue_lines(tmp_path: Path) -> None:
    words = _words(
        ("hello", 0.0, 0.3, 0),
        ("world", 0.3, 0.6, 0),
    )
    path = write_ass(words, CaptionStyle.TIKTOK_BOLD_CENTER, tmp_path)
    content = path.read_text(encoding="utf-8")
    assert "[Script Info]" in content
    assert "PlayResX: 1080" in content
    assert "PlayResY: 1920" in content
    assert "Dialogue:" in content
    # Words appear upper-cased per CapCut style.
    assert "HELLO" in content and "WORLD" in content
    # Karaoke marker present.
    assert "\\kf" in content


def test_write_ass_escapes_curly_braces(tmp_path: Path) -> None:
    words = _words(("hi{evil}", 0.0, 0.3, 0))
    path = write_ass(words, CaptionStyle.TIKTOK_BOLD_CENTER, tmp_path)
    content = path.read_text(encoding="utf-8")
    # The raw '{' must have been escaped.
    assert "HI\\{EVIL\\}" in content
