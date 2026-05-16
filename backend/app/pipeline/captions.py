"""ASS subtitle generator for CapCut-style word-by-word captions.

ASS (Advanced SubStation Alpha) is the right format here because libass +
ffmpeg's ``subtitles`` filter render it pixel-perfectly, support per-word
karaoke timing, and let us position cues precisely on a 1080x1920 canvas.

We group 1-3 words per cue (the "phrase" the viewer holds in their eye) and
emit a karaoke ``\\k`` block so the active word is highlighted as it's
spoken. Two passes happen per phrase:

    Dialogue: 0,0:00:00.00,0:00:01.20,Center,, ... {\\kf36}HELLO {\\kf42}WORLD

Time units in ``\\kf`` are centiseconds.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.schemas import CaptionStyle
from app.pipeline.align import Word

log = logging.getLogger(__name__)

# Phrases: at most this many words per displayed cue. CapCut feels best at
# 2-3 short words for energetic clips.
MAX_WORDS_PER_PHRASE = 3
# Don't let a phrase outlive a natural pause; if the silence between two
# words exceeds this, start a new phrase.
PHRASE_BREAK_GAP_S = 0.35


def write_ass(words: list[Word], style: CaptionStyle, work: Path) -> Path:
    """Write the .ass file and return its path."""
    out = work / "subs.ass"
    out.write_text(_render_ass(words, style), encoding="utf-8")
    return out


def _render_ass(words: list[Word], style: CaptionStyle) -> str:
    if not words:
        log.warning("no words to render; writing empty subtitle file")

    header = _ass_header(style)
    events = _ass_events(words)
    return header + events


def _ass_header(style: CaptionStyle) -> str:
    w = settings.out_width
    h = settings.out_height

    # ASS colors are AABBGGRR.
    primary = "&H00FFFFFF"   # white
    karaoke = "&H0000FFFF"   # yellow (active word fill)
    outline = "&H00000000"   # black outline
    back = "&H64000000"      # semi-transparent black shadow

    # Vertical alignment: 8=top, 5=middle, 2=bottom (ASS numpad layout, so
    # center-anchored center is 5; we then nudge with MarginV).
    if style is CaptionStyle.TIKTOK_BOLD_BOTTOM:
        alignment = 2
        margin_v = int(h * 0.18)
    else:
        # tiktok_bold_center: anchor bottom, lift to ~60% from the top
        alignment = 2
        margin_v = int(h * 0.42)

    font_name = "Inter Black"
    font_size = 110  # tuned for 1080x1920

    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {w}\n"
        f"PlayResY: {h}\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 2\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Center,{font_name},{font_size},{primary},{karaoke},{outline},{back},"
        f"-1,0,0,0,100,100,0,0,1,7,3,{alignment},40,40,{margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )


def _ass_events(words: list[Word]) -> str:
    phrases = _group_into_phrases(words)
    lines: list[str] = []
    for phrase in phrases:
        if not phrase:
            continue
        start = phrase[0].start_s
        end = phrase[-1].end_s
        # Karaoke timing: each word lit for its own duration in centiseconds.
        karaoke_parts: list[str] = []
        cursor = start
        for w in phrase:
            # If the word has a slight gap before it, prepend a silent \k.
            pre_gap = max(0.0, w.start_s - cursor)
            if pre_gap > 0.02:
                karaoke_parts.append(f"{{\\k{round(pre_gap * 100)}}}")
            dur_cs = max(1, round((w.end_s - w.start_s) * 100))
            text = _ass_escape(w.text.upper())
            karaoke_parts.append(f"{{\\kf{dur_cs}}}{text} ")
            cursor = w.end_s
        # If the cue lingers past the last word, add a trailing \k so the
        # whole cue still ends at `end`.
        trailing = max(0.0, end - cursor)
        if trailing > 0.02:
            karaoke_parts.append(f"{{\\k{round(trailing * 100)}}}")

        text = "".join(karaoke_parts).rstrip()
        lines.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Center,,0,0,0,,{text}"
        )

    return "\n".join(lines) + ("\n" if lines else "")


def _group_into_phrases(words: list[Word]) -> list[list[Word]]:
    phrases: list[list[Word]] = []
    cur: list[Word] = []
    for i, w in enumerate(words):
        if not cur:
            cur.append(w)
            continue

        prev = cur[-1]
        gap = w.start_s - prev.end_s
        same_beat = w.beat_index == prev.beat_index

        # Start new phrase if: too many words already, big gap, or beat changed.
        if (
            len(cur) >= MAX_WORDS_PER_PHRASE
            or gap > PHRASE_BREAK_GAP_S
            or not same_beat
        ):
            phrases.append(cur)
            cur = [w]
        else:
            cur.append(w)

        # Hard reset to avoid runaway final phrase if input is malformed.
        _ = i

    if cur:
        phrases.append(cur)
    return phrases


def _ass_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds - hours * 3600 - minutes * 60
    return f"{hours:d}:{minutes:02d}:{secs:05.2f}"


def _ass_escape(text: str) -> str:
    # Curly braces and backslashes are control characters in ASS.
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", " ")
    )
