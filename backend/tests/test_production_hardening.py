from __future__ import annotations

import asyncio
import io
import logging
import uuid
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from httpx import Response
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser
from starlette.responses import JSONResponse

from backend.config import settings
from backend.docx_security import DOCX_MEDIA_TYPE
from backend.main import parse_resume
from backend.middleware import (
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    RequestContextMiddleware,
    SlidingWindowRateLimiter,
    StructuredCORSMiddleware,
)


def _assert_structured_error(
    response: Response,
    *,
    status_code: int,
    code: str,
) -> dict:
    assert response.status_code == status_code, response.text
    payload = response.json()
    assert payload["error"]["code"] == code
    assert payload["error"]["message"] == payload["message"]
    assert payload["request_id"] == response.headers["x-request-id"]
    assert payload["message"]
    return payload


def _minimal_docx(
    *,
    extra_part: str | None = None,
    content_types: str | None = None,
) -> bytes:
    content_types = content_types or (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.'
        'wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    relationships = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/'
        '2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body><w:p/></w:body></w:document>'
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document)
        if extra_part is not None:
            archive.writestr(extra_part, b"unsafe test payload")
    return output.getvalue()


def test_health_echoes_valid_request_id_and_security_headers(
    client: TestClient,
) -> None:
    request_id = "hardening.health-001"
    response = client.get(
        "/api/health",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "version": settings.app_version,
    }
    assert response.headers["x-request-id"] == request_id
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    # Readiness checks are intentionally exempt from application rate limiting.
    assert "x-ratelimit-limit" not in response.headers


def test_invalid_request_id_is_replaced_and_validation_errors_are_structured(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/jobs/analyze",
        json={},
        headers={"X-Request-ID": "contains spaces and is invalid"},
    )

    payload = _assert_structured_error(
        response,
        status_code=422,
        code="request_validation_error",
    )
    uuid.UUID(payload["request_id"])
    assert isinstance(payload["error"]["details"], list)
    assert payload["error"]["details"]


@pytest.mark.parametrize(
    ("filename", "media_type"),
    [
        ("resume.docx", "application/octet-stream"),
        ("resume.docx", "application/zip"),
        ("resume.pdf", DOCX_MEDIA_TYPE),
    ],
)
def test_parse_rejects_non_exact_docx_upload_metadata(
    client: TestClient,
    filename: str,
    media_type: str,
) -> None:
    response = client.post(
        "/api/resumes/parse",
        files={"file": (filename, b"not relevant", media_type)},
    )

    payload = _assert_structured_error(
        response,
        status_code=415,
        code="http_415",
    )
    assert "docx" in payload["message"].casefold()


def test_parse_accepts_official_docx_mime_type(
    client: TestClient,
    alex_resume_path: Path,
) -> None:
    with alex_resume_path.open("rb") as resume_file:
        response = client.post(
            "/api/resumes/parse",
            files={
                "file": (
                    alex_resume_path.name,
                    resume_file,
                    DOCX_MEDIA_TYPE,
                )
            },
        )

    assert response.status_code == 200, response.text
    assert response.json()["resume"]["filename"] == alex_resume_path.name
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_disguised_zip_is_rejected_as_invalid_docx(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/resumes/parse",
        files={
            "file": (
                "disguised.docx",
                b"PK\x03\x04this is not actually a ZIP archive",
                DOCX_MEDIA_TYPE,
            )
        },
    )

    payload = _assert_structured_error(
        response,
        status_code=422,
        code="http_422",
    )
    assert "valid docx" in payload["message"].casefold()


def test_docx_xml_entity_declarations_return_a_validation_error(
    client: TestClient,
) -> None:
    hostile_content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<!DOCTYPE Types [<!ENTITY resume "private candidate text">]>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        "&resume;"
        "</Types>"
    )
    response = client.post(
        "/api/resumes/parse",
        files={
            "file": (
                "hostile.docx",
                _minimal_docx(content_types=hostile_content_types),
                DOCX_MEDIA_TYPE,
            )
        },
    )

    payload = _assert_structured_error(
        response,
        status_code=422,
        code="http_422",
    )
    assert payload["message"] == "The uploaded file is not a valid DOCX package."


@pytest.mark.parametrize(
    ("unsafe_part", "message_fragment"),
    [
        ("../outside.txt", "unsafe zip part path"),
        ("word/vbaProject.bin", "macro-enabled"),
    ],
)
def test_unsafe_ooxml_parts_are_rejected(
    client: TestClient,
    unsafe_part: str,
    message_fragment: str,
) -> None:
    response = client.post(
        "/api/resumes/parse",
        files={
            "file": (
                "unsafe.docx",
                _minimal_docx(extra_part=unsafe_part),
                DOCX_MEDIA_TYPE,
            )
        },
    )

    payload = _assert_structured_error(
        response,
        status_code=422,
        code="http_422",
    )
    assert message_fragment in payload["message"].casefold()


def test_declared_request_size_limit_returns_structured_413(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/jobs/analyze",
        content=b"{}",
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(settings.max_request_bytes + 1),
        },
    )

    payload = _assert_structured_error(
        response,
        status_code=413,
        code="request_too_large",
    )
    assert payload["error"]["details"] == {
        "max_bytes": settings.max_request_bytes
    }
    assert response.headers["connection"] == "close"


def test_upload_size_limit_returns_413_before_docx_parsing(
    client: TestClient,
) -> None:
    oversized = b"PK" + b"0" * (settings.max_upload_bytes - 1)
    assert len(oversized) == settings.max_upload_bytes + 1

    response = client.post(
        "/api/resumes/parse",
        files={"file": ("oversized.docx", oversized, DOCX_MEDIA_TYPE)},
    )

    payload = _assert_structured_error(
        response,
        status_code=413,
        code="http_413",
    )
    assert str(settings.max_upload_bytes) in payload["message"]


def test_sliding_window_rate_limiter_resets_after_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = iter((100.0, 100.1, 100.2, 105.2))
    monkeypatch.setattr(
        "backend.middleware.time.monotonic",
        lambda: next(clock),
    )
    limiter = SlidingWindowRateLimiter(
        requests=2,
        window_seconds=5,
        max_clients=100,
    )

    assert limiter.check("client") == (True, 1, 0)
    assert limiter.check("client") == (True, 0, 0)
    allowed, remaining, retry_after = limiter.check("client")
    assert (allowed, remaining) == (False, 0)
    assert retry_after >= 1
    assert limiter.check("client") == (True, 1, 0)


async def _rate_limit_test_app(scope, receive, send) -> None:
    await JSONResponse({"status": "ok"})(scope, receive, send)


def test_rate_limit_middleware_sets_headers_and_returns_structured_429() -> None:
    limited_app = RequestContextMiddleware(
        RateLimitMiddleware(
            _rate_limit_test_app,
            requests=2,
            window_seconds=60,
            max_clients=100,
            exempt_paths=(),
        ),
        logger=logging.getLogger("resumeforge.tests.rate_limit"),
    )

    limited_client = TestClient(limited_app)
    try:
        first = limited_client.get("/api/test")
        second = limited_client.get("/api/test")
        rejected = limited_client.get("/api/test")
    finally:
        limited_client.close()

    assert first.status_code == 200
    assert first.headers["x-ratelimit-limit"] == "2"
    assert first.headers["x-ratelimit-remaining"] == "1"
    assert second.status_code == 200
    assert second.headers["x-ratelimit-remaining"] == "0"
    payload = _assert_structured_error(
        rejected,
        status_code=429,
        code="rate_limit_exceeded",
    )
    assert payload["message"] == "Too many requests. Try again later."
    assert rejected.headers["x-ratelimit-limit"] == "2"
    assert rejected.headers["x-ratelimit-remaining"] == "0"
    assert int(rejected.headers["retry-after"]) >= 1


def test_cors_wraps_outer_middleware_413_and_429_errors() -> None:
    origin = "https://frontend.example"

    size_limited_app = RequestContextMiddleware(
        CORSMiddleware(
            BodySizeLimitMiddleware(_rate_limit_test_app, max_bytes=4),
            allow_origins=[origin],
            allow_methods=["POST"],
        ),
        logger=logging.getLogger("resumeforge.tests.body_limit_cors"),
    )
    size_client = TestClient(size_limited_app)
    try:
        too_large = size_client.post(
            "/api/test",
            content=b"12345",
            headers={
                "Content-Length": "5",
                "Origin": origin,
            },
        )
    finally:
        size_client.close()
    assert too_large.status_code == 413
    assert too_large.headers["access-control-allow-origin"] == origin

    rate_limited_app = RequestContextMiddleware(
        CORSMiddleware(
            RateLimitMiddleware(
                _rate_limit_test_app,
                requests=1,
                window_seconds=60,
                max_clients=100,
                exempt_paths=(),
            ),
            allow_origins=[origin],
            allow_methods=["GET"],
        ),
        logger=logging.getLogger("resumeforge.tests.rate_limit_cors"),
    )
    rate_client = TestClient(rate_limited_app)
    try:
        accepted = rate_client.get("/api/test", headers={"Origin": origin})
        rejected = rate_client.get("/api/test", headers={"Origin": origin})
    finally:
        rate_client.close()
    assert accepted.status_code == 200
    assert rejected.status_code == 429
    assert rejected.headers["access-control-allow-origin"] == origin


def test_cors_allows_configured_origin_and_rejects_unknown_origin(
    client: TestClient,
) -> None:
    preflight_headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, X-Request-ID",
    }
    allowed = client.options(
        "/api/jobs/analyze",
        headers={"Origin": settings.cors_origins[0], **preflight_headers},
    )
    denied = client.options(
        "/api/jobs/analyze",
        headers={"Origin": "https://attacker.example", **preflight_headers},
    )

    assert allowed.status_code == 200, allowed.text
    assert (
        allowed.headers["access-control-allow-origin"]
        == settings.cors_origins[0]
    )
    assert "POST" in allowed.headers["access-control-allow-methods"]
    assert "content-type" in allowed.headers[
        "access-control-allow-headers"
    ].casefold()
    assert denied.status_code == 400
    assert denied.json()["error"]["code"] == "cors_preflight_rejected"
    assert denied.json()["request_id"] == denied.headers["x-request-id"]
    assert "access-control-allow-origin" not in denied.headers

    denied_simple_request = client.post(
        "/api/jobs/analyze",
        headers={"Origin": "https://attacker.example"},
        json={"description": "Synthetic SQL analyst role."},
    )
    assert denied_simple_request.status_code == 403
    assert (
        denied_simple_request.json()["error"]["code"]
        == "cors_origin_rejected"
    )
    assert (
        denied_simple_request.json()["request_id"]
        == denied_simple_request.headers["x-request-id"]
    )
    assert "access-control-allow-origin" not in denied_simple_request.headers


def test_cors_preserves_same_origin_reverse_proxy_requests() -> None:
    cors_app = StructuredCORSMiddleware(
        _rate_limit_test_app,
        allow_origins=["https://separate-frontend.example"],
        allow_methods=["POST"],
    )
    same_origin_client = TestClient(
        cors_app,
        base_url="http://portfolio.example:8080",
    )
    try:
        response = same_origin_client.post(
            "/api/test",
            headers={"Origin": "http://portfolio.example:8080"},
        )
    finally:
        same_origin_client.close()

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


class _RollbackOnlySession:
    def __init__(self) -> None:
        self.rolled_back = False

    def rollback(self) -> None:
        self.rolled_back = True


def test_uploads_stay_in_memory_and_route_closes_file_on_rejection() -> None:
    assert MultiPartParser.spool_max_size == settings.max_request_bytes
    assert settings.max_request_bytes > settings.max_upload_bytes

    upload = UploadFile(
        file=io.BytesIO(b"not a ZIP package"),
        size=len(b"not a ZIP package"),
        filename="resume.docx",
        headers=Headers({"Content-Type": DOCX_MEDIA_TYPE}),
    )
    session = _RollbackOnlySession()

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(parse_resume(file=upload, db=session))  # type: ignore[arg-type]

    assert exc_info.value.status_code == 422
    assert session.rolled_back is True
    assert upload.file.closed is True
