from __future__ import annotations

import re
import threading
import time
import uuid
from collections import OrderedDict, deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import error_response
from .observability import request_id_context


_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

_KNOWN_ROUTES = {
    "/api/health",
    "/api/jobs/analyze",
    "/api/matches/generate",
    "/api/resumes/export",
    "/api/resumes/parse",
    "/api/rewrites/generate",
    "/api/rewrites/validate",
    "/docs",
    "/docs/oauth2-redirect",
    "/health/live",
    "/health/ready",
    "/openapi.json",
    "/redoc",
}


def _headers(scope: Scope) -> Headers:
    return Headers(scope=scope)


def _request_id(scope: Scope) -> str:
    candidate = _headers(scope).get("x-request-id", "")
    if candidate and _REQUEST_ID_RE.fullmatch(candidate):
        return candidate
    return str(uuid.uuid4())


def _client_ip(scope: Scope) -> str:
    # Uvicorn updates scope["client"] only when the immediate peer matches its
    # --forwarded-allow-ips policy. Never reinterpret forwarding headers here.
    client = scope.get("client")
    return str(client[0]) if client else "unknown"


def _route_label(scope: Scope) -> str:
    """Return a bounded route template without logging arbitrary URL text."""
    route = scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path:
        return route_path
    request_path = str(scope.get("path", ""))
    return request_path if request_path in _KNOWN_ROUTES else "unmatched"


def _host_without_port(value: str) -> str:
    value = value.strip().casefold()
    if value.startswith("[") and "]" in value:
        closing_bracket = value.index("]")
        hostname = value[1:closing_bracket]
        remainder = value[closing_bracket + 1 :]
        if remainder:
            if not remainder.startswith(":") or not remainder[1:].isdigit():
                return ""
            if not 1 <= int(remainder[1:]) <= 65535:
                return ""
        return hostname
    if value.count(":") > 1:
        return ""
    hostname, separator, port = value.partition(":")
    if separator and (
        not port.isdigit() or not 1 <= int(port) <= 65535
    ):
        return ""
    return hostname


class AllowedHostMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_hosts: tuple[str, ...],
    ) -> None:
        self.app = app
        self.allowed_hosts = tuple(
            host.casefold() for host in allowed_hosts
        )

    def _allowed(self, host: str) -> bool:
        return any(
            host == pattern
            or (
                pattern.startswith("*.")
                and host.endswith(pattern.removeprefix("*"))
                and host != pattern.removeprefix("*.")
            )
            for pattern in self.allowed_hosts
        )

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        host = _host_without_port(_headers(scope).get("host", ""))
        if not host or not self._allowed(host):
            await error_response(
                status_code=400,
                code="invalid_host",
                message="The request Host header is not allowed.",
            )(scope, receive, send)
            return
        await self.app(scope, receive, send)


class StructuredCORSMiddleware(CORSMiddleware):
    @staticmethod
    def _is_same_origin(scope: Scope, origin: str) -> bool:
        host = _headers(scope).get("host", "").strip().casefold()
        scheme = str(scope.get("scheme", "http")).casefold()
        return bool(host) and origin.rstrip("/").casefold() == f"{scheme}://{host}"

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] == "http" and scope.get("method") != "OPTIONS":
            origin = _headers(scope).get("origin")
            if (
                origin
                and not self._is_same_origin(scope, origin)
                and not self.is_allowed_origin(origin=origin)
            ):
                await error_response(
                    status_code=403,
                    code="cors_origin_rejected",
                    message="The request Origin is not allowed.",
                )(scope, receive, send)
                return
        await super().__call__(scope, receive, send)

    def preflight_response(self, request_headers: Headers):
        response = super().preflight_response(request_headers)
        if response.status_code < 400:
            return response
        safe_headers = {
            key: value
            for key, value in response.headers.items()
            if key.casefold() not in {"content-length", "content-type"}
        }
        reason = response.body.decode("utf-8", errors="replace")
        return error_response(
            status_code=400,
            code="cors_preflight_rejected",
            message="CORS preflight request rejected.",
            details={"reason": reason},
            headers=safe_headers,
        )


class RequestContextMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        logger,
        hsts_enabled: bool = False,
    ) -> None:
        self.app = app
        self.logger = logger
        self.hsts_enabled = hsts_enabled

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id(scope)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        state["client_ip"] = _client_ip(scope)
        token = request_id_context.set(request_id)
        started = time.perf_counter()
        response_status = 500
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal response_status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                response_status = int(message["status"])
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = (
                    "camera=(), microphone=(), geolocation=()"
                )
                if self.hsts_enabled:
                    headers["Strict-Transport-Security"] = (
                        "max-age=31536000; includeSubDomains"
                    )
                path = str(scope.get("path", ""))
                if path.startswith("/api/") or path.startswith("/health/"):
                    headers.setdefault("Cache-Control", "no-store")
                    headers.setdefault(
                        "Content-Security-Policy",
                        "default-src 'none'; frame-ancestors 'none'",
                    )
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception as exc:
            self.logger.error(
                "Unhandled application exception.",
                extra={
                    "event": "unhandled_exception",
                    "method": scope.get("method"),
                    "route": _route_label(scope),
                    "error_type": type(exc).__name__,
                    "error_category": "internal_server_error",
                },
            )
            if response_started:
                raise
            await error_response(
                status_code=500,
                code="internal_server_error",
                message="An unexpected server error occurred.",
            )(scope, receive, send_with_headers)
        finally:
            duration_ms = round(
                (time.perf_counter() - started) * 1000, 2
            )
            self.logger.info(
                "HTTP request completed.",
                extra={
                    "event": "http_request",
                    "method": scope.get("method"),
                    "route": _route_label(scope),
                    "status_code": response_status,
                    "duration_ms": duration_ms,
                    "error_category": (
                        "none"
                        if response_status < 400
                        else (
                            "client_error"
                            if response_status < 500
                            else "server_error"
                        )
                    ),
                },
            )
            request_id_context.reset(token)


class _RequestBodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_length = _headers(scope).get("content-length")
        if content_length:
            try:
                declared_length = int(content_length)
            except ValueError:
                await error_response(
                    status_code=400,
                    code="invalid_content_length",
                    message="Content-Length must be an integer.",
                )(scope, receive, send)
                return
            if declared_length < 0:
                await error_response(
                    status_code=400,
                    code="invalid_content_length",
                    message="Content-Length must not be negative.",
                )(scope, receive, send)
                return
            if declared_length > self.max_bytes:
                await error_response(
                    status_code=413,
                    code="request_too_large",
                    message="The request body exceeds the configured size limit.",
                    details={"max_bytes": self.max_bytes},
                    headers={"Connection": "close"},
                )(scope, receive, send)
                return

        consumed = 0

        async def limited_receive() -> Message:
            nonlocal consumed
            message = await receive()
            if message["type"] == "http.request":
                consumed += len(message.get("body", b""))
                if consumed > self.max_bytes:
                    raise _RequestBodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _RequestBodyTooLarge:
            await error_response(
                status_code=413,
                code="request_too_large",
                message="The request body exceeds the configured size limit.",
                details={"max_bytes": self.max_bytes},
                headers={"Connection": "close"},
            )(scope, receive, send)


class SlidingWindowRateLimiter:
    def __init__(
        self,
        *,
        requests: int,
        window_seconds: int,
        max_clients: int,
    ) -> None:
        self.requests = requests
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._clients: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            timestamps = self._clients.get(key)
            if timestamps is None:
                if len(self._clients) >= self.max_clients:
                    self._clients.popitem(last=False)
                timestamps = deque()
                self._clients[key] = timestamps
            else:
                self._clients.move_to_end(key)
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= self.requests:
                retry_after = max(
                    1, int(self.window_seconds - (now - timestamps[0])) + 1
                )
                return False, 0, retry_after
            timestamps.append(now)
            remaining = max(0, self.requests - len(timestamps))
            return True, remaining, 0


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        requests: int,
        window_seconds: int,
        max_clients: int,
        exempt_paths: tuple[str, ...] = (
            "/api/health",
            "/health/live",
            "/health/ready",
        ),
    ) -> None:
        self.app = app
        self.limit = requests
        self.window_seconds = window_seconds
        self.exempt_paths = set(exempt_paths)
        self.limiter = SlidingWindowRateLimiter(
            requests=requests,
            window_seconds=window_seconds,
            max_clients=max_clients,
        )

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") == "OPTIONS"
            or scope.get("path") in self.exempt_paths
            or not str(scope.get("path", "")).startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return

        state = scope.get("state") or {}
        client = str(state.get("client_ip") or _client_ip(scope))
        # Isolate each route and method so an expensive parsing burst cannot
        # exhaust the quota for validation or export.
        key = ":".join(
            (
                client,
                str(scope.get("method", "")),
                str(scope.get("path", "")),
            )
        )
        allowed, remaining, retry_after = self.limiter.check(key)
        if not allowed:
            await error_response(
                status_code=429,
                code="rate_limit_exceeded",
                message="Too many requests. Try again later.",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(self.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )(scope, receive, send)
            return

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-RateLimit-Limit"] = str(self.limit)
                headers["X-RateLimit-Remaining"] = str(remaining)
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)
