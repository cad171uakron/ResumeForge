from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect

from backend import experience_bank as _experience_bank  # noqa: F401
from backend import main
from backend.database import Base


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_initial_migration_upgrades_and_matches_sqlalchemy_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alembic_command = pytest.importorskip("alembic.command")
    alembic_config = pytest.importorskip("alembic.config")
    autogenerate_api = pytest.importorskip("alembic.autogenerate.api")
    migration_module = pytest.importorskip("alembic.migration")

    database_path = tmp_path / "migration-parity.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("DATABASE_URL", database_url)
    configuration = alembic_config.Config(str(PROJECT_ROOT / "alembic.ini"))

    alembic_command.upgrade(configuration, "head")

    migration_engine = create_engine(database_url)
    try:
        with migration_engine.connect() as connection:
            context = migration_module.MigrationContext.configure(connection)
            differences = autogenerate_api.compare_metadata(
                context,
                Base.metadata,
            )
        assert differences == []
        assert set(inspect(migration_engine).get_table_names()) == {
            "alembic_version",
            "evidence_records",
            "evidence_skill",
            "experience_banks",
            "resumes",
            "skills",
        }
    finally:
        migration_engine.dispose()


def test_production_lifespan_never_calls_create_all(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_all_calls: list[object] = []
    monkeypatch.setattr(
        main,
        "settings",
        SimpleNamespace(environment="production", app_version="test"),
    )
    monkeypatch.setattr(main, "_cleanup_expired_uploads", lambda _event: None)
    monkeypatch.setattr(
        main.Base.metadata,
        "create_all",
        lambda **kwargs: create_all_calls.append(kwargs),
    )
    async def exercise_lifespan() -> None:
        async with main.lifespan(main.app):
            pass

    asyncio.run(exercise_lifespan())

    assert create_all_calls == []
