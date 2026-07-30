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


def _csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _boolean(name: str, default: bool) -> bool:
    raw = os.getenv(name)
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
) -> int:
    raw = os.getenv(name)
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
) -> float:
    raw = os.getenv(name)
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


def _validate_origin(origin: str, *, production: bool) -> str:
    if origin == "*":
        raise ConfigurationError(
            "RESUMEFORGE_CORS_ORIGINS must list explicit origins; '*' is not allowed."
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
            f"Invalid origin {origin!r} in RESUMEFORGE_CORS_ORIGINS."
        )
    if (
        production
        and parsed.scheme != "https"
        and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ConfigurationError(
            f"Production CORS origin {origin!r} must use HTTPS."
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
    cors_origins: tuple[str, ...]
    allowed_hosts: tuple[str, ...]
    docs_enabled: bool
    log_level: int
    max_upload_bytes: int
    max_request_bytes: int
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
        environment = os.getenv("RESUMEFORGE_ENV", "development").strip().casefold()
        if environment not in {"development", "test", "production"}:
            raise ConfigurationError(
                "RESUMEFORGE_ENV must be development, test, or production."
            )
        production = environment == "production"

        cors_default = (
            ""
            if production
            else "http://localhost:5173,http://127.0.0.1:5173"
        )
        cors_origins = tuple(
            _validate_origin(origin, production=production)
            for origin in _csv(
                os.getenv("RESUMEFORGE_CORS_ORIGINS", cors_default)
            )
        )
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

        log_level_name = os.getenv("RESUMEFORGE_LOG_LEVEL", "INFO").upper()
        log_level = logging.getLevelNamesMapping().get(log_level_name)
        if not isinstance(log_level, int):
            raise ConfigurationError(
                "RESUMEFORGE_LOG_LEVEL must be a standard Python log level."
            )

        return cls(
            environment=environment,
            app_version="0.3.0",
            database_url=normalize_database_url(
                os.getenv("DATABASE_URL", "sqlite:///./resumeforge.db")
            ),
            cors_origins=cors_origins,
            allowed_hosts=allowed_hosts,
            docs_enabled=_boolean("RESUMEFORGE_ENABLE_DOCS", not production),
            log_level=log_level,
            max_upload_bytes=max_upload_bytes,
            max_request_bytes=max_request_bytes,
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
                "RESUMEFORGE_RATE_LIMIT_REQUESTS",
                120,
                minimum=1,
                maximum=10000,
            ),
            rate_limit_window_seconds=_integer(
                "RESUMEFORGE_RATE_LIMIT_WINDOW_SECONDS",
                60,
                minimum=1,
                maximum=3600,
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
