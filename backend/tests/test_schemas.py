from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.schemas import (
    BackgroundTheme,
    Beat,
    CaptionStyle,
    ScriptRequest,
    VideoType,
)


def _good_payload() -> dict:
    return {
        "type": "explainer",
        "title": "Why the Roman Empire actually fell",
        "voice": "af_heart",
        "background": "minecraft",
        "caption_style": "tiktok_bold_center",
        "beats": [
            {
                "text": "The Roman Empire didn't fall in a day.",
                "broll_prompt": "ancient roman ruins, cinematic",
            },
            {"text": "It collapsed under economic strain."},
        ],
    }


def test_valid_payload_parses() -> None:
    req = ScriptRequest.model_validate(_good_payload())
    assert req.type is VideoType.EXPLAINER
    assert req.background is BackgroundTheme.MINECRAFT
    assert req.caption_style is CaptionStyle.TIKTOK_BOLD_CENTER
    assert len(req.beats) == 2
    assert req.beats[1].broll_prompt is None


def test_unknown_top_level_field_rejected() -> None:
    bad = _good_payload()
    bad["extra"] = "nope"
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_unknown_beat_field_rejected() -> None:
    bad = _good_payload()
    bad["beats"][0]["lol"] = 1
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_invalid_voice_rejected() -> None:
    bad = _good_payload()
    bad["voice"] = "rm -rf /"
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_invalid_background_rejected() -> None:
    bad = _good_payload()
    bad["background"] = "halflife"
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_beat_count_caps() -> None:
    bad = _good_payload()
    bad["beats"] = [{"text": "hi"}] * 21
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_text_length_caps() -> None:
    bad = _good_payload()
    bad["beats"][0]["text"] = "x" * 281
    with pytest.raises(ValidationError):
        ScriptRequest.model_validate(bad)


def test_blank_text_rejected() -> None:
    with pytest.raises(ValidationError):
        Beat.model_validate({"text": "   "})


def test_control_chars_stripped_from_text() -> None:
    b = Beat.model_validate({"text": "hello\x07world"})
    assert "\x07" not in b.text


def test_broll_prompt_optional_and_normalized() -> None:
    b = Beat.model_validate({"text": "hi", "broll_prompt": "   "})
    assert b.broll_prompt is None
