"""HTTP request correlation ID and security response headers middleware."""

from __future__ import annotations

from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import request_id_ctx


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns correlation X-Request-ID and baseline security headers."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id[:64] if incoming_id else f"req_{uuid4().hex}"
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        try:
            response = await call_next(request)
        finally:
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
