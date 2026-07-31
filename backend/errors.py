from __future__ import annotations

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .observability import request_id_context


def _sanitized_validation_errors(
    exc: RequestValidationError,
) -> list[dict[str, Any]]:
    """Expose locations and reasons without echoing submitted résumé/job text."""
    return [
        {
            "type": error.get("type", "validation_error"),
            "loc": error.get("loc", ()),
            "msg": error.get("msg", "Invalid value."),
        }
        for error in exc.errors()
    ]


def error_payload(
    *,
    code: str,
    message: str,
    details: Any = None,
    request_id: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    resolved_request_id = request_id or request_id_context.get()
    safe_category = category or (
        "rate_limit"
        if code == "rate_limit_exceeded"
        else "server_error"
        if code.startswith("internal_")
        else "request_error"
    )
    error: dict[str, Any] = {
        "code": code,
        "category": safe_category,
        "message": message,
    }
    if details is not None:
        error["details"] = jsonable_encoder(details)
    return {
        "error": error,
        # Preserve a top-level message for the existing browser API client.
        "message": message,
        "request_id": resolved_request_id,
    }


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
    category: str | None = None,
) -> JSONResponse:
    resolved_category = category or (
        "rate_limit"
        if status_code == 429
        else "server_error"
        if status_code >= 500
        else "request_error"
    )
    return JSONResponse(
        status_code=status_code,
        content=error_payload(
            code=code,
            message=message,
            details=details,
            category=resolved_category,
        ),
        headers=headers,
    )


def install_exception_handlers(app: FastAPI, logger) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            message = str(
                detail.get("message")
                or HTTPStatus(exc.status_code).phrase
            )
        elif isinstance(detail, str):
            message = detail
        else:
            message = HTTPStatus(exc.status_code).phrase
        return error_response(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=message,
            details=detail,
            headers=dict(exc.headers or {}),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            status_code=422,
            code="request_validation_error",
            message="Request validation failed.",
            details=_sanitized_validation_errors(exc),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "Unhandled application exception.",
            extra={
                "event": "unhandled_exception",
                "method": request.method,
                "route": getattr(
                    request.scope.get("route"), "path", "unmatched"
                ),
                "error_type": type(exc).__name__,
                "error_category": "internal_server_error",
            },
        )
        return error_response(
            status_code=500,
            code="internal_server_error",
            message="An unexpected server error occurred.",
        )
