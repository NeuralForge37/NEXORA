"""Domain exceptions and RFC 7807 ProblemDetails FastAPI handlers."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx

logger = logging.getLogger("nexora.errors")


class AppError(Exception):
    """Base application error rendered as RFC 7807 ProblemDetails."""

    def __init__(
        self,
        status_code: int,
        error_type: str,
        title: str,
        detail: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.error_type = error_type
        self.title = title
        self.detail = detail
        self.headers = headers or {}


class UnauthorizedError(AppError):
    def __init__(self, detail: str = "Authentication credentials are missing or invalid.") -> None:
        super().__init__(401, "https://nexora.local/errors/unauthorized", "Unauthorized", detail)


class ForbiddenError(AppError):
    def __init__(self, detail: str = "You do not have permission to perform this action.") -> None:
        super().__init__(403, "https://nexora.local/errors/forbidden", "Forbidden", detail)


class NotFoundError(AppError):
    def __init__(self, detail: str = "The requested resource was not found.") -> None:
        super().__init__(404, "https://nexora.local/errors/not-found", "Not Found", detail)


class ConflictError(AppError):
    def __init__(self, detail: str = "The resource conflicts with existing state.") -> None:
        super().__init__(409, "https://nexora.local/errors/conflict", "Conflict", detail)


class ValidationDomainError(AppError):
    def __init__(self, detail: str = "Input failed domain validation.") -> None:
        super().__init__(422, "https://nexora.local/errors/validation", "Validation Error", detail)


class RateLimitError(AppError):
    def __init__(self, retry_after: int, detail: str = "Too many requests. Please slow down.") -> None:
        super().__init__(
            429,
            "https://nexora.local/errors/rate-limited",
            "Rate Limit Exceeded",
            detail,
            headers={"Retry-After": str(retry_after)},
        )


class ServiceUnavailableError(AppError):
    def __init__(
        self,
        detail: str = "Required security or backend service is temporarily unavailable.",
        retry_after: int = 5,
    ) -> None:
        super().__init__(
            503,
            "https://nexora.local/errors/service-unavailable",
            "Service Unavailable",
            detail,
            headers={"Retry-After": str(retry_after)},
        )


def _problem_response(
    *,
    status_code: int,
    error_type: str,
    title: str,
    detail: str,
    instance: str,
    correlation_id: str,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": error_type,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "correlation_id": correlation_id,
    }
    if errors is not None:
        body["errors"] = errors
    resp_headers = {"X-Request-ID": correlation_id}
    if headers:
        resp_headers.update(headers)
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
        headers=resp_headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe, consistent RFC 7807 exception handlers to the FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        return _problem_response(
            status_code=exc.status_code,
            error_type=exc.error_type,
            title=exc.title,
            detail=exc.detail,
            instance=str(request.url.path),
            correlation_id=correlation_id,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        safe_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])),
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return _problem_response(
            status_code=422,
            error_type="https://nexora.local/errors/request-validation",
            title="Request Validation Failed",
            detail="One or more request fields failed validation.",
            instance=str(request.url.path),
            correlation_id=correlation_id,
            errors=safe_errors,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        return _problem_response(
            status_code=exc.status_code,
            error_type=f"https://nexora.local/errors/http-{exc.status_code}",
            title="HTTP Error",
            detail=str(exc.detail) if exc.detail else "Request could not be processed.",
            instance=str(request.url.path),
            correlation_id=correlation_id,
        )

    @app.exception_handler(OperationalError)
    async def handle_db_operational_error(
        request: Request, exc: OperationalError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        err_text = str(exc.orig or exc).lower()
        logger.exception(
            "Database operational error",
            extra={
                "extra_data": {
                    "path": str(request.url.path),
                    "exc_type": "OperationalError",
                    "correlation_id": correlation_id,
                }
            },
        )
        if any(
            marker in err_text
            for marker in (
                "no such column",
                "no such table",
                "undefined column",
                "does not exist",
            )
        ):
            return _problem_response(
                status_code=503,
                error_type="https://nexora.local/errors/database-migration-required",
                title="Database Migration Required",
                detail=(
                    "Database schema is out of date and pending migrations must be applied "
                    "before this request can complete. Contact the platform administrator."
                ),
                instance=str(request.url.path),
                correlation_id=correlation_id,
            )
        return _problem_response(
            status_code=503,
            error_type="https://nexora.local/errors/database-unavailable",
            title="Database Temporarily Unavailable",
            detail="Database service could not complete the request. Please retry shortly.",
            instance=str(request.url.path),
            correlation_id=correlation_id,
        )

    @app.exception_handler(IntegrityError)
    async def handle_db_integrity_error(
        request: Request, exc: IntegrityError
    ) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        logger.warning(
            "Database integrity constraint conflict",
            extra={
                "extra_data": {
                    "path": str(request.url.path),
                    "exc_type": type(exc).__name__,
                    "correlation_id": correlation_id,
                }
            },
        )
        return _problem_response(
            status_code=409,
            error_type="https://nexora.local/errors/conflict",
            title="Conflict",
            detail="The requested change conflicts with an existing record.",
            instance=str(request.url.path),
            correlation_id=correlation_id,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = getattr(request.state, "request_id", request_id_ctx.get())
        logger.exception(
            "Unhandled server exception",
            extra={"extra_data": {"path": str(request.url.path), "exc_type": type(exc).__name__}},
        )
        return _problem_response(
            status_code=500,
            error_type="https://nexora.local/errors/internal-server-error",
            title="Internal Server Error",
            detail="An unexpected internal error occurred. Reference correlation_id for support.",
            instance=str(request.url.path),
            correlation_id=correlation_id,
        )
