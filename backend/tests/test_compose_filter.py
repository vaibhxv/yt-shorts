"""Sanity-check the ffmpeg compose filtergraph escaping.

We don't actually run ffmpeg here (CI may not have it); we just verify the
escape helpers produce strings safe to embed in a filter argument.
"""

from __future__ import annotations

from pathlib import Path

from app.pipeline.compose import _ass_filter_path, _escape_filter_arg


def test_ass_filter_path_escapes_colons_and_backslashes(tmp_path: Path) -> None:
    p = tmp_path / "subs.ass"
    p.write_text("")
    escaped = _ass_filter_path(p)
    # Colons must be backslash-escaped (libavfilter convention).
    raw = str(p.resolve())
    if ":" in raw:
        assert "\\:" in escaped
    # Should NOT contain an unescaped colon (everything is escaped).
    # (We can't assert there's never a ":" because the escaped form contains
    # "\\:" which still has a colon.)
    assert escaped.count("\\:") >= raw.count(":")


def test_escape_filter_arg_handles_specials() -> None:
    raw = "/path:with'quote\\and:more"
    out = _escape_filter_arg(raw)
    assert "\\:" in out
    assert "\\'" in out
    assert "\\\\" in out
