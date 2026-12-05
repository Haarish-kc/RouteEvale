from __future__ import annotations

import pytest

from app import config, gateway


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEAP_BASE_URL", "mock")
    monkeypatch.setenv("STRONG_BASE_URL", "mock")
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test_routeeval.db"))
    monkeypatch.setattr(config, "RETRY_BASE_DELAY", 0.0)
    gateway.reset_cache()
