"""
Authentication placeholder — for the ADMIN API only.

Licensing itself (verifying a customer's license key is genuine) is fully
implemented and does NOT depend on this file: `app/core/license_signature.py`
Ed25519-verifies every key presented to `POST /activations` before it ever
touches the database. That's real cryptographic authentication of the
*license key*, already live.

What remains genuinely unimplemented is authentication of the *caller* of
the admin CRUD API (`/customers`, `/licenses`, `/machines`, `/blacklist`,
`/app-versions`, `/license-events`, `/stats`) — those routes accept any
request from anyone who can reach this backend, with no API key or JWT
check at all. That is a real, known gap: fine for admin/Postman-only
internal use (this project's scope so far), but it must be closed with a
real auth scheme before this backend (or its admin routes specifically) is
ever exposed on the open internet.

`AuthPlaceholderMiddleware` exists so that seam is ready when that auth
scheme is designed:

- The composition root (`app.main`) already has the `add_middleware(...)`
  call wired in, in the correct position (after CORS, before routes execute).
- When real auth is designed, only THIS file changes — verify a header,
  raise `HTTPException(401)` on failure, attach the principal to
  `request.state` on success. `app.main` and every route stay untouched.

Currently it is a strict no-op: it forwards every request unmodified.
"""
import logging

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)


class AuthPlaceholderMiddleware(BaseHTTPMiddleware):
    """No-op stand-in for future ADMIN API authentication (see module docstring)."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # TODO(admin-auth): verify an API key / JWT here for the admin CRUD
        # routes once that auth scheme is designed, and reject unauthenticated
        # requests to them. Does NOT affect /activations' license-key
        # verification, which is separate and already implemented
        # (app/core/license_signature.py). Until this is done, every
        # request passes through unchecked.
        return await call_next(request)
