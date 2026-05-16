from __future__ import annotations

import importlib
import sys


def _reload(isolated_settings):
    sys.modules.pop("app.pipeline.encoding", None)
    return importlib.import_module("app.pipeline.encoding")


def test_libx264_when_explicit(isolated_settings) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "video_encoder": "libx264", "use_nvenc": True}
    )
    enc = _reload(isolated_settings)
    assert enc.use_nvenc() is False
    args = enc.video_codec_args()
    assert args[1] == "libx264"
    assert "-crf" in args


def test_nvenc_when_explicit(isolated_settings) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "video_encoder": "h264_nvenc", "use_nvenc": False}
    )
    enc = _reload(isolated_settings)
    assert enc.use_nvenc() is True
    args = enc.video_codec_args()
    assert args[1] == "h264_nvenc"
    assert "-cq" in args


def test_auto_uses_nvenc_when_flag_set(isolated_settings) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "video_encoder": "auto", "use_nvenc": True}
    )
    enc = _reload(isolated_settings)
    assert enc.use_nvenc() is True


def test_auto_defaults_to_libx264_without_flag(isolated_settings) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "video_encoder": "auto", "use_nvenc": False}
    )
    enc = _reload(isolated_settings)
    assert enc.use_nvenc() is False


def test_fast_preset_picks_lower_quality(isolated_settings) -> None:
    from app.core import config

    config.settings = config.Settings(
        **{**config.settings.__dict__, "video_encoder": "libx264"}
    )
    enc = _reload(isolated_settings)
    slow = enc.video_codec_args(fast=False)
    fast = enc.video_codec_args(fast=True)
    # CRF value follows '-crf' flag; fast should have a higher (worse) CRF.
    crf_slow = int(slow[slow.index("-crf") + 1])
    crf_fast = int(fast[fast.index("-crf") + 1])
    assert crf_fast > crf_slow
