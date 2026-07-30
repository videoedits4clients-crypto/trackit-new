"""
Request correlation ID.

A per-request ID, readable from anywhere during that request (logging,
exception handlers, service-layer audit events) without threading it
through every function call. Uses `contextvars.ContextVar` rather than a
plain module-level variable or `threading.local` because this app mixes
async middleware with sync route handlers/repositories -- FastAPI runs sync
`def` endpoints via `anyio.to_thread.run_sync`, which deliberately copies
the calling `contextvars.Context` into the worker thread, so a value set
here before `call_next()` remains visible deep inside a sync repository
call. A plain global would leak across concurrent requests; `threading.local`
would not survive that thread hop at all.

`RequestIDMiddleware` must be the OUTERMOST middleware (added last in
`app.main`, see the ordering note there) so every response -- including
ones a later middleware short-circuits -- carries the same ID.
"""
import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_REQUEST_ID_HEADER = "X-Request-ID"
_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """The current request's correlation ID, or None outside a request context."""
    return _request_id_var.get()


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Assigns a correlation ID to every request: reuses an incoming
    `X-Request-ID` header if the caller (or an upstream proxy) supplied one,
    otherwise generates a new one. Always echoes it back as a response
    header, and clears the contextvar afterward so it can never leak into
    an unrelated request.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get(_REQUEST_ID_HEADER) or uuid.uuid4().hex
        token = _request_id_var.set(request_id)
        try:
            response = await call_next(request)
        finally:
            _request_id_var.reset(token)
        response.headers[_REQUEST_ID_HEADER] = request_id
        return response
