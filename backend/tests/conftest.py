import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from app.core.config import Settings


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if config.option.basetemp is not None:
        return

    # Give each run its own workspace so different Windows users never
    # have to remove each other's private pytest directories.
    root = Path(__file__).resolve().parents[1] / ".pytest-tmp"
    root.mkdir(exist_ok=True)
    run = TemporaryDirectory(dir=root)
    config.add_cleanup(run.cleanup)
    config.option.basetemp = str(Path(run.name) / "fixtures")


@pytest.fixture
def clean_env(monkeypatch):
    for key in list(os.environ):
        if key.lower() in Settings.model_fields:
            monkeypatch.delenv(key)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
