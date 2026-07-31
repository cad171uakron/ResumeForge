from __future__ import annotations

import json
import logging
from io import StringIO
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.middleware import RequestContextMiddleware
from backend.observability import JsonLogFormatter


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_request_logs_are_structured_and_never_contain_submitted_text() -> None:
    secret_content = (
        "PRIVATE_JOB_DESCRIPTION alex.candidate@example.test "
        "C:\\Users\\candidate\\resume.docx"
    )
    output = StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(JsonLogFormatter())
    logger = logging.getLogger("resumeforge.tests.log-safety")
    previous_handlers = logger.handlers[:]
    previous_propagate = logger.propagate
    previous_level = logger.level
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    test_app = FastAPI()

    @test_app.post("/api/crash")
    async def crash(_payload: dict[str, str]) -> None:
        raise RuntimeError(secret_content)

    test_app.add_middleware(
        RequestContextMiddleware,
        logger=logger,
        hsts_enabled=True,
    )

    try:
        with TestClient(test_app, raise_server_exceptions=False) as client:
            response = client.post(
                "/api/crash",
                json={"job_description": secret_content},
                headers={"X-Request-ID": "log-safety-request"},
            )
    finally:
        logger.handlers = previous_handlers
        logger.propagate = previous_propagate
        logger.setLevel(previous_level)

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "log-safety-request"
    assert response.headers["Strict-Transport-Security"].startswith(
        "max-age=31536000"
    )
    assert secret_content not in response.text
    assert secret_content not in output.getvalue()
    assert "alex.candidate@example.test" not in output.getvalue()
    assert "C:\\Users\\candidate" not in output.getvalue()

    records = [json.loads(line) for line in output.getvalue().splitlines()]
    request_record = next(
        record for record in records if record.get("event") == "http_request"
    )
    assert request_record["request_id"] == "log-safety-request"
    assert request_record["method"] == "POST"
    assert request_record["route"] == "/api/crash"
    assert request_record["status_code"] == 500
    assert request_record["error_category"] == "server_error"
    assert isinstance(request_record["duration_ms"], (int, float))
    assert request_record["timestamp"]
    assert request_record["level"] == "INFO"

    exception_record = next(
        record
        for record in records
        if record.get("event") == "unhandled_exception"
    )
    assert exception_record["error_type"] == "RuntimeError"
    assert exception_record["error_category"] == "internal_server_error"
    assert "exception" not in exception_record


def test_nginx_access_log_excludes_query_strings_and_full_request_lines() -> None:
    configuration = (PROJECT_ROOT / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    log_format = configuration.split("log_format json", 1)[1].split(
        ";", 1
    )[0]

    assert '"method":"$request_method"' in log_format
    assert '"route":"$safe_log_route"' in log_format
    assert '"request_id":"$safe_request_id"' in log_format
    assert '"error_category":"$safe_error_category"' in log_format
    assert '"request":"$request"' not in log_format
    assert "$remote_addr" not in log_format
    assert "$uri" not in log_format
    assert "$request_uri" not in log_format
    assert "$args" not in log_format
    assert "$query_string" not in log_format
    assert 'default "unmatched";' in configuration
    assert "proxy_set_header Host $http_host;" in configuration


def test_unknown_url_text_is_not_written_to_application_logs() -> None:
    secret_path_text = "PRIVATE_RESUME_alex.candidate@example.test"
    output = StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(JsonLogFormatter())
    logger = logging.getLogger("resumeforge.tests.unknown-path-log-safety")
    previous_handlers = logger.handlers[:]
    previous_propagate = logger.propagate
    previous_level = logger.level
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    test_app = FastAPI()
    test_app.add_middleware(RequestContextMiddleware, logger=logger)

    try:
        with TestClient(test_app) as client:
            response = client.get(f"/api/{secret_path_text}")
    finally:
        logger.handlers = previous_handlers
        logger.propagate = previous_propagate
        logger.setLevel(previous_level)

    assert response.status_code == 404
    assert secret_path_text not in output.getvalue()
    request_record = next(
        json.loads(line)
        for line in output.getvalue().splitlines()
        if json.loads(line).get("event") == "http_request"
    )
    assert request_record["route"] == "unmatched"
    assert "path" not in request_record
