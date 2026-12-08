"""HTTP request correlation ID, lightweight telemetry capture, and security headers middleware."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import request_id_ctx
from app.modules.observability.telemetry import RequestMetricSample


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns correlation X-Request-ID, records bounded API latency, and adds security headers."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id[:64] if incoming_id else f"req_{uuid4().hex}"
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            collector = getattr(request.app.state, "telemetry_collector", None)
            if collector is not None:
                route_obj = request.scope.get("route")
                route_path = getattr(route_obj, "path", None) or request.url.path
                org_id = getattr(request.state, "organization_id", None) or (
                    request.headers.get("X-Organization-ID", "").strip() or None
                )
                collector.record(
                    RequestMetricSample(
                        timestamp=datetime.now(UTC),
                        organization_id=org_id,
                        method=request.method,
                        route_template=str(route_path)[:160],
                        status_code=status_code,
                        latency_ms=elapsed_ms,
                        is_error=status_code >= 500,
                        correlation_id=request_id,
                    )
                )
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        rl_headers = getattr(request.state, "rate_limit_headers", None)
        if isinstance(rl_headers, dict):
            for header_name, header_val in rl_headers.items():
                response.headers.setdefault(header_name, header_val)
        return response
