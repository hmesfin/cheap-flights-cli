"""Pytest configuration and fixtures."""

import os
from pathlib import Path

import pytest

from flight_tickets.api.cache import get_cache


def pytest_configure(config):
    """Configure pytest before tests run."""
    # Set env var before any modules are imported. Settings skip .env when
    # this is set (see config.py), so the real .env is never read or moved.
    os.environ["PYTEST_RUNNING"] = "1"


@pytest.fixture(autouse=True)
def clear_response_cache():
    """The API response cache is process-global; don't leak it across tests."""
    get_cache().clear()
    yield
    get_cache().clear()


@pytest.fixture
def temp_config_file(tmp_path: Path) -> Path:
    """Create a temporary config file."""
    config_content = """
[app]
default_origin = "MSP"
flexible_days = 3
max_stops = 2
layover_limit_minutes = 300

[database]
path = "/data/test.db"
timeout_seconds = 30

[api]
timeout_seconds = 10
max_retries = 3
retry_delay_seconds = 1
cache_ttl_seconds = 3600

[scheduler]
enabled = true
days_of_week = ["tuesday", "wednesday"]
hour = 8
minute = 0

[output]
table_format = "simple"
show_currency = "USD"
"""
    config_file = tmp_path / "config.toml"
    config_file.write_text(config_content)
    return config_file


@pytest.fixture
def mock_env_vars(monkeypatch) -> None:
    """Set mock environment variables."""
    monkeypatch.setenv("FLIGHT_API_PROVIDER", "amadeus")
    monkeypatch.setenv("AMADEUS_CLIENT_ID", "test_client_id")
    monkeypatch.setenv("AMADEUS_CLIENT_SECRET", "test_client_secret")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
