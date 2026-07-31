from __future__ import annotations

import ipaddress
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit


class ConfigurationError(ValueError):
    """Raised when an environment variable would create an unsafe runtime."""


PRODUCTION_REQUIRED_VARIABLES = (
    "DATABASE_URL",
    "FRONTEND_ORIGIN",
    "MAX_UPLOAD_SIZE_MB",
    "TEMP_FILE_TTL_MINUTES",
    "RATE_LIMIT_REQUESTS",
    "RATE_LIMIT_WINDOW_SECONDS",
    "LOG_LEVEL",
)


def _validate_production_contract() -> None:
    """Require the complete public deployment contract without fallbacks."""
    missing = [
        name
        for name in PRODUCTION_REQUIRED_VARIABLES
        if not (os.getenv(name) or "").strip()
    ]
    if missing:
        joined = ", ".join(missing)
        raise ConfigurationError(
            f"Production configuration is missing required variables: {joined}."
        )


def _csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _environment_value(
    name: str,
    *,
    legacy_name: str | None = None,
    default: str | None = None,
) -> str | None:
    """Read a public setting while retaining a transitional legacy alias."""
    raw = os.getenv(name)
    if raw is None and legacy_name is not None:
        raw = os.getenv(legacy_name)
    return default if raw is None else raw


def _boolean(
    name: str,
    default: bool,
    *,
    legacy_name: str | None = None,
) -> bool:
    raw = _environment_value(name, legacy_name=legacy_name)
    if raw is None:
        return default
    normalized = raw.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"{name} must be true or false.")


def _integer(
    name: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
    legacy_name: str | None = None,
) -> int:
    raw = _environment_value(name, legacy_name=legacy_name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer.") from exc
    if not minimum <= value <= maximum:
        raise ConfigurationError(
            f"{name} must be between {minimum} and {maximum}."
        )
    return value


def _floating(
    name: str,
    default: float,
    *,
    minimum: float,
    maximum: float,
    legacy_name: str | None = None,
) -> float:
    raw = _environment_value(name, legacy_name=legacy_name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be numeric.") from exc
    if not minimum <= value <= maximum:
        raise ConfigurationError(
            f"{name} must be between {minimum} and {maximum}."
        )
    return value


def normalize_database_url(value: str) -> str:
    """Select Psycopg 3 for provider URLs that omit a SQLAlchemy driver."""
    value = value.strip()
    if value.startswith("postgres://"):
        return "postgresql+psycopg://" + value.removeprefix("postgres://")
    if value.startswith("postgresql://"):
        return "postgresql+psycopg://" + value.removeprefix("postgresql://")
    return value


def _validate_origin(
    origin: str,
    *,
    production: bool,
    variable_name: str = "FRONTEND_ORIGIN",
) -> str:
    if origin == "*":
        raise ConfigurationError(
            f"{variable_name} must be an explicit origin; '*' is not allowed."
        )
    parsed = urlsplit(origin)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ConfigurationError(
            f"Invalid origin {origin!r} in {variable_name}."
        )
    if production and parsed.scheme != "https":
        raise ConfigurationError(
            f"Production {variable_name} must use HTTPS."
        )
    return origin.rstrip("/")


def _validate_host(host: str) -> str:
    if "://" in host or "/" in host or any(character.isspace() for character in host):
        raise ConfigurationError(
            f"Invalid host {host!r} in RESUMEFORGE_ALLOWED_HOSTS."
        )
    if host == "*":
        raise ConfigurationError(
            "RESUMEFORGE_ALLOWED_HOSTS must not contain an unrestricted '*'."
        )
    if "*" in host and not host.startswith("*."):
        raise ConfigurationError(
            "Host wildcards are supported only as a leading '*.'."
        )
    hostname = host.removeprefix("*.")
    if not hostname or hostname.startswith(".") or hostname.endswith("."):
        raise ConfigurationError(
            f"Invalid host {host!r} in RESUMEFORGE_ALLOWED_HOSTS."
        )
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        if len(hostname) > 253 or any(
            not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
            for label in hostname.split(".")
        ):
            raise ConfigurationError(
                f"Invalid host {host!r} in RESUMEFORGE_ALLOWED_HOSTS."
            )
    else:
        if host.startswith("*."):
            raise ConfigurationError(
                "IP addresses cannot use wildcard host matching."
            )
    return host


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    app_version: str
    database_url: str
    frontend_origin: str
    cors_origins: tuple[str, ...]
    allowed_hosts: tuple[str, ...]
    docs_enabled: bool
    log_level: int
    max_upload_bytes: int
    max_request_bytes: int
    temp_file_ttl_minutes: int
    docx_max_uncompressed_bytes: int
    docx_max_entries: int
    docx_max_compression_ratio: float
    rate_limit_requests: int
    rate_limit_window_seconds: int
    rate_limit_max_clients: int
    database_pool_size: int
    database_max_overflow: int

    @classmethod
    def from_environment(cls) -> "Settings":
        environment = (
            _environment_value(
                "ENVIRONMENT",
                legacy_name="RESUMEFORGE_ENV",
                default="development",
            )
            or ""
        ).strip().casefold()
        if environment not in {"development", "test", "production"}:
            raise ConfigurationError(
                "ENVIRONMENT must be development, test, or production."
            )
        production = environment == "production"
        if production:
            _validate_production_contract()

        database_value = os.getenv("DATABASE_URL")
        default_database_url = (
            "sqlite:///./resumeforge-test.db"
            if environment == "test"
            else "sqlite:///./resumeforge.db"
        )
        database_url = normalize_database_url(
            database_value or default_database_url
        )
        if production and not database_url.startswith(
            "postgresql+psycopg://"
        ):
            raise ConfigurationError(
                "Production DATABASE_URL must use PostgreSQL."
            )

        frontend_value = os.getenv("FRONTEND_ORIGIN")
        if frontend_value is not None:
            frontend_origin = _validate_origin(
                frontend_value.strip(),
                production=production,
            )
            cors_origins = (frontend_origin,)
        else:
            legacy_origins = _csv(
                os.getenv(
                    "RESUMEFORGE_CORS_ORIGINS",
                    "http://localhost:5173,http://127.0.0.1:5173",
                )
            )
            cors_origins = tuple(
                _validate_origin(
                    origin,
                    production=production,
                    variable_name="RESUMEFORGE_CORS_ORIGINS",
                )
                for origin in legacy_origins
            )
            if not cors_origins:
                raise ConfigurationError(
                    "FRONTEND_ORIGIN must contain an explicit origin."
                )
            frontend_origin = cors_origins[0]

        allowed_hosts = tuple(
            _validate_host(host)
            for host in _csv(
                os.getenv(
                    "RESUMEFORGE_ALLOWED_HOSTS",
                    "localhost,127.0.0.1,testserver",
                )
            )
        )
        if not allowed_hosts:
            raise ConfigurationError(
                "RESUMEFORGE_ALLOWED_HOSTS must contain at least one host."
            )

        if os.getenv("MAX_UPLOAD_SIZE_MB") is not None:
            max_upload_bytes = (
                _integer(
                    "MAX_UPLOAD_SIZE_MB",
                    10,
                    minimum=1,
                    maximum=25,
                )
                * 1024
                * 1024
            )
        else:
            max_upload_bytes = _integer(
                "RESUMEFORGE_MAX_UPLOAD_BYTES",
                10 * 1024 * 1024,
                minimum=64 * 1024,
                maximum=25 * 1024 * 1024,
            )
        max_request_default = max_upload_bytes + 1024 * 1024
        max_request_bytes = _integer(
            "RESUMEFORGE_MAX_REQUEST_BYTES",
            max_request_default,
            minimum=128 * 1024,
            maximum=30 * 1024 * 1024,
        )
        if max_request_bytes < max_upload_bytes + 64 * 1024:
            raise ConfigurationError(
                "RESUMEFORGE_MAX_REQUEST_BYTES must allow at least 64 KiB "
                "of multipart overhead beyond RESUMEFORGE_MAX_UPLOAD_BYTES."
            )

        log_level_name = (
            _environment_value(
                "LOG_LEVEL",
                legacy_name="RESUMEFORGE_LOG_LEVEL",
                default="INFO",
            )
            or ""
        ).upper()
        log_level = logging.getLevelNamesMapping().get(log_level_name)
        if not isinstance(log_level, int):
            raise ConfigurationError(
                "LOG_LEVEL must be a standard Python log level."
            )

        return cls(
            environment=environment,
            app_version="0.4.0",
            database_url=database_url,
            frontend_origin=frontend_origin,
            cors_origins=cors_origins,
            allowed_hosts=allowed_hosts,
            docs_enabled=_boolean("RESUMEFORGE_ENABLE_DOCS", not production),
            log_level=log_level,
            max_upload_bytes=max_upload_bytes,
            max_request_bytes=max_request_bytes,
            temp_file_ttl_minutes=_integer(
                "TEMP_FILE_TTL_MINUTES",
                30,
                minimum=1,
                maximum=1440,
                legacy_name="RESUMEFORGE_TEMP_FILE_TTL_MINUTES",
            ),
            docx_max_uncompressed_bytes=_integer(
                "RESUMEFORGE_DOCX_MAX_UNCOMPRESSED_BYTES",
                64 * 1024 * 1024,
                minimum=max_upload_bytes,
                maximum=256 * 1024 * 1024,
            ),
            docx_max_entries=_integer(
                "RESUMEFORGE_DOCX_MAX_ENTRIES",
                2048,
                minimum=16,
                maximum=10000,
            ),
            docx_max_compression_ratio=_floating(
                "RESUMEFORGE_DOCX_MAX_COMPRESSION_RATIO",
                250.0,
                minimum=10.0,
                maximum=1000.0,
            ),
            rate_limit_requests=_integer(
                "RATE_LIMIT_REQUESTS",
                120,
                minimum=1,
                maximum=10000,
                legacy_name="RESUMEFORGE_RATE_LIMIT_REQUESTS",
            ),
            rate_limit_window_seconds=_integer(
                "RATE_LIMIT_WINDOW_SECONDS",
                60,
                minimum=1,
                maximum=3600,
                legacy_name="RESUMEFORGE_RATE_LIMIT_WINDOW_SECONDS",
            ),
            rate_limit_max_clients=_integer(
                "RESUMEFORGE_RATE_LIMIT_MAX_CLIENTS",
                10000,
                minimum=100,
                maximum=1000000,
            ),
            database_pool_size=_integer(
                "RESUMEFORGE_DATABASE_POOL_SIZE",
                5,
                minimum=1,
                maximum=100,
            ),
            database_max_overflow=_integer(
                "RESUMEFORGE_DATABASE_MAX_OVERFLOW",
                10,
                minimum=0,
                maximum=200,
            ),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_environment()


settings = get_settings()
