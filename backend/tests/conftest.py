"""Test setup.

We point the SQLite store and outputs/tmp at a fresh per-test temp dir so
nothing leaks between tests and the developer's real DB/outputs are never
touched.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture()
def isolated_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a Settings-like environment rooted under tmp_path."""

    # Reset module-level singletons (jobs store, worker queue) between tests
    # so each test gets a fresh DB pointed at tmp_path.
    for mod in [
        "app.api.jobs",
        "app.api.schema",
        "app.core.worker",
        "app.core.jobs",
        "app.core.config",
        "app.main",
    ]:
        sys.modules.pop(mod, None)

    monkeypatch.setenv("CORS_ORIGIN", "http://localhost:5173")
    monkeypatch.chdir(tmp_path)

    # Import after env is set, then swap the module-level `settings` for one
    # whose paths are rooted under tmp_path. Because conftest pops the
    # affected modules from sys.modules above, every test gets a fresh
    # import that picks up this overridden settings object.
    config = importlib.import_module("app.core.config")
    overrides = {
        **config.settings.__dict__,
        "db_path": tmp_path / "test.sqlite",
        "outputs_dir": tmp_path / "outputs",
        "tmp_dir": tmp_path / "tmp",
        "backgrounds_dir": tmp_path / "bg",
        "assets_dir": tmp_path / "assets",
        "fonts_dir": tmp_path / "assets" / "fonts",
    }
    config.settings = config.Settings(**overrides)
    config.ensure_dirs()
    yield config.settings
