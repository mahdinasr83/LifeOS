"""Standardized domain exceptions and unified FastAPI error responses."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("lifeos.exceptions")


class LifeOSException(Exception):
    """Base application exception producing a consistent JSON error envelope."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "internal_error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ValidationError(LifeOSException):
    def __init__(self, message: str, *, code: str = "validation_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=422, details=details)


class NotFoundError(LifeOSException):
    def __init__(self, message: str, *, code: str = "not_found", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=404, details=details)


class ConflictError(LifeOSException):
    def __init__(self, message: str, *, code: str = "conflict", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=409, details=details)


class AuthenticationError(LifeOSException):
    def __init__(self, message: str = "Authentication required.", *, code: str = "unauthorized", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=401, details=details)


class AuthorizationError(LifeOSException):
    def __init__(self, message: str = "Forbidden.", *, code: str = "forbidden", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=403, details=details)


class MigrationError(LifeOSException):
    def __init__(self, message: str, *, code: str = "migration_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=500, details=details)


class ExternalServiceError(LifeOSException):
    def __init__(self, message: str, *, code: str = "external_service_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=502, details=details)


def _error_payload(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach unified JSON error handlers to a FastAPI application."""

    @app.exception_handler(LifeOSException)
    async def handle_lifeos_exception(_request: Request, exc: LifeOSException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "request_validation_error",
                "Invalid request payload or parameters.",
                {"errors": exc.errors()},
            ),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error during %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                "internal_server_error",
                "An unexpected internal server error occurred.",
            ),
        )
