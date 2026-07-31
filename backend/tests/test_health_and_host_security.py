from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend import main as main_module


def test_liveness_does_not_depend_on_database_readiness(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        main_module,
        "database_is_ready",
        lambda _database: (_ for _ in ()).throw(
            AssertionError("liveness must not query the database")
        ),
    )

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]


def test_readiness_returns_sanitized_503_when_database_is_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        main_module,
        "database_is_ready",
        lambda _database: False,
    )

    response = client.get(
        "/health/ready",
        headers={"X-Request-ID": "readiness-request"},
    )

    assert response.status_code == 503
    assert response.headers["X-Request-ID"] == "readiness-request"
    assert response.json() == {
        "error": {
            "code": "http_503",
            "category": "server_error",
            "message": "Database readiness check failed.",
            "details": "Database readiness check failed.",
        },
        "message": "Database readiness check failed.",
        "request_id": "readiness-request",
    }
    assert "DATABASE_URL" not in response.text
    assert "postgres" not in response.text.casefold()


def test_unknown_host_is_rejected_with_structured_error(
    client: TestClient,
) -> None:
    response = client.get(
        "/health/live",
        headers={
            "Host": "attacker.example.test",
            "X-Request-ID": "host-request",
        },
    )

    assert response.status_code == 400
    assert response.headers["X-Request-ID"] == "host-request"
    assert response.json()["error"]["code"] == "invalid_host"
    assert "attacker.example.test" not in response.text
