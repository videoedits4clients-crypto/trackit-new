"""
Application-wide exception types and global exception handlers.

Two things live here, deliberately kept together:

1. `AppError` and its subclasses — a small hierarchy of domain-level errors
   that services/business logic can raise WITHOUT importing FastAPI or
   knowing about HTTP status codes (e.g. a future `LicenseNotFoundError`
   just raises `NotFoundError("license not found")`).
2. `register_exception_handlers(app)` — translates those exceptions, plus
   FastAPI's own `RequestValidationError` and any unhandled `Exception`,
   into one consistent JSON error shape: `{"success": false, "error":
   {"code", "message"}}`. API consumers therefore only ever need to parse
   one error format, regardless of what failed inside the request, and can
   branch on the same top-level `success` key every successful response
   also carries (see `app.schemas.common.SuccessResponse`).

Phase 3 addendum: `_error_response()` gained the `"success": false` key to
match the envelope every endpoint now uses on success. Everything else --
the `AppError` hierarchy, handler registration, logging -- is unchanged
from Phase 1.

Also carries `request_id` (the current request's correlation ID, from
`app.core.request_context`) on every error response, so a customer/support
report referencing an error can be matched back to the exact log lines and
any audit event it produced.

Phase 4 addendum: `AppError.__init__` gained an optional `error_code`
override, mirroring the `status_code` override it already had. Activation
rejections need several distinct codes (`blacklisted`,
`license_status_invalid`, `license_expired`, `device_limit_reached`,
`invalid_signature`) that share only two HTTP statuses (403, 409) --
overriding `error_code` per-raise avoids writing five near-identical
exception classes for what's really the same two status codes with
different messages. One new class, `ForbiddenError` (403), covers the
403 cases; `ConflictError` (already existed) covers the device-limit case.
"""
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.request_context import get_request_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for all application-raised (as opposed to framework) errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "internal_error"

    def __init__(
        self, message: str, *, status_code: int | None = None, error_code: str | None = None
    ):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "not_found"


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "conflict"


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "forbidden"


class UnauthorizedError(AppError):
    """Missing or invalid credentials -- distinct from `ForbiddenError` (403),
    which is for an authenticated-but-not-permitted case. This project has no
    such case yet (the one caller, `require_admin_auth`, only ever has "no
    valid key" to report), but keeping the two separate matches their actual
    HTTP semantics rather than reusing 403 for both."""

    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "unauthorized"


class ServiceUnavailableError(AppError):
    """A required backend capability isn't configured -- e.g. license
    signing before `LICENSE_SIGNING_PRIVATE_KEY_B64` is set. Distinct from
    a client-caused error: the request itself was valid, retrying it
    immediately won't help."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "service_unavailable"


def _error_response(status_code: int, error_code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "request_id": get_request_id(),
            "error": {"code": error_code, "message": message},
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach every global exception handler to the given FastAPI app instance."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        logger.warning("AppError on %s %s: %s", request.method, request.url.path, exc.message)
        return _error_response(exc.status_code, exc.error_code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        logger.info(
            "Validation error on %s %s: %s", request.method, request.url.path, exc.errors()
        )
        content = {
            "success": False,
            "request_id": get_request_id(),
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
            },
        }
        if get_settings().DEBUG:
            content["error"]["details"] = exc.errors()
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=content)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error_response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "internal_error",
            "An unexpected error occurred.",
        )
