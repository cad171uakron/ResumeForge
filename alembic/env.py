from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from backend.config import ConfigurationError, normalize_database_url
from backend.database import Base

# Importing the persistence module registers every mapped class on Base.
from backend import experience_bank as _experience_bank  # noqa: F401,E402


config = context.config
environment = os.getenv("ENVIRONMENT", os.getenv("RESUMEFORGE_ENV", "development"))
database_url = (os.getenv("DATABASE_URL") or "").strip()
if environment.strip().casefold() == "production" and not database_url:
    raise ConfigurationError("DATABASE_URL is required for production migrations.")
database_url = normalize_database_url(
    database_url or config.get_main_option("sqlalchemy.url")
)
config.set_main_option(
    "sqlalchemy.url",
    database_url.replace("%", "%%"),
)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        render_as_batch=url.startswith("sqlite"),
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        hide_parameters=True,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            render_as_batch=connection.dialect.name == "sqlite",
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
