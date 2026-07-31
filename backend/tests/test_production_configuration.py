from __future__ import annotations

import logging

import pytest

from backend.config import (
    PRODUCTION_REQUIRED_VARIABLES,
    ConfigurationError,
    Settings,
)


def _set_complete_production_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://resume:secret@db.example.test/resumeforge",
        "FRONTEND_ORIGIN": "https://portfolio.example.test",
        "MAX_UPLOAD_SIZE_MB": "8",
        "TEMP_FILE_TTL_MINUTES": "20",
        "RATE_LIMIT_REQUESTS": "40",
        "RATE_LIMIT_WINDOW_SECONDS": "60",
        "LOG_LEVEL": "WARNING",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_production_requires_the_complete_public_environment_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    for name in PRODUCTION_REQUIRED_VARIABLES:
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ConfigurationError) as captured:
        Settings.from_environment()

    message = str(captured.value)
    for name in PRODUCTION_REQUIRED_VARIABLES:
        assert name in message


def test_production_settings_use_canonical_values_and_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_complete_production_environment(monkeypatch)

    configured = Settings.from_environment()

    assert configured.environment == "production"
    assert configured.database_url.startswith("postgresql+psycopg://")
    assert configured.frontend_origin == "https://portfolio.example.test"
    assert configured.cors_origins == ("https://portfolio.example.test",)
    assert configured.max_upload_bytes == 8 * 1024 * 1024
    assert configured.temp_file_ttl_minutes == 20
    assert configured.rate_limit_requests == 40
    assert configured.rate_limit_window_seconds == 60
    assert configured.log_level == logging.WARNING
    assert configured.docs_enabled is False


@pytest.mark.parametrize(
    ("name", "value", "expected_fragment"),
    [
        ("DATABASE_URL", "sqlite:///unsafe.db", "PostgreSQL"),
        ("FRONTEND_ORIGIN", "http://portfolio.example.test", "HTTPS"),
        ("FRONTEND_ORIGIN", "*", "explicit origin"),
        ("MAX_UPLOAD_SIZE_MB", "0", "between 1 and 25"),
        ("TEMP_FILE_TTL_MINUTES", "0", "between 1 and 1440"),
        ("RATE_LIMIT_REQUESTS", "0", "between 1 and 10000"),
        ("RATE_LIMIT_WINDOW_SECONDS", "0", "between 1 and 3600"),
        ("LOG_LEVEL", "VERBOSE", "standard Python log level"),
    ],
)
def test_production_rejects_unsafe_or_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    value: str,
    expected_fragment: str,
) -> None:
    _set_complete_production_environment(monkeypatch)
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=expected_fragment):
        Settings.from_environment()


def test_development_and_test_have_distinct_local_sqlite_defaults(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in PRODUCTION_REQUIRED_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("RESUMEFORGE_ENV", raising=False)

    monkeypatch.setenv("ENVIRONMENT", "development")
    development = Settings.from_environment()
    monkeypatch.setenv("ENVIRONMENT", "test")
    test = Settings.from_environment()

    assert development.database_url == "sqlite:///./resumeforge.db"
    assert test.database_url == "sqlite:///./resumeforge-test.db"
    assert development.docs_enabled is True
    assert test.docs_enabled is True
