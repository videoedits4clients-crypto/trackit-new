"""
Admin API authentication.

Every admin-only route depends on `require_admin_auth` -- see
`app.api.v1.router` for the six fully-admin routers (customers,
licenses, machines, blacklist, license_events, stats), which apply it
once at router-inclusion time, and
`app.api.v1.endpoints.activations`/`app_versions` for the two routers
that mix genuinely public, desktop-facing routes with admin-only ones
on the SAME router and so apply it per-route instead.

Licensing itself -- verifying a customer's license key is genuine -- is
unrelated and unaffected: `app/core/license_signature.py`
Ed25519-verifies every key presented to `POST /activations` before it
ever touches the database, independent of anything in this file.

A single static key (`Settings.ADMIN_API_KEY`), checked via
`Authorization: Bearer <key>`, constant-time compared
(`secrets.compare_digest`) to avoid a timing side-channel. Deliberately
not a JWT/session scheme: there is exactly one operator today, using
Postman/curl directly, no login UI -- a shared static key is the
right-sized mechanism for that, not something to build a heavier scheme
for on spec. Revisit if/when a real multi-admin panel exists.

Fails closed: an empty/unconfigured `ADMIN_API_KEY` rejects every admin
request rather than silently leaving the API open -- a forgotten
environment variable should not reopen this.

A FastAPI dependency, not middleware (Milestone H). The two mixed
routers above are exactly why: a blanket per-request middleware check
would need its own hardcoded path-exemption list to reimplement what
FastAPI's routing already knows, and getting that list wrong in either
direction is a real risk -- block a legitimate desktop call, or leave
an admin route unprotected. A dependency applied exactly where needed
means "is this route protected" is always answered by looking at the
route itself, not a separate list in a different file.
"""
import secrets

from fastapi import Header

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_SCHEME_PREFIX = "Bearer "


def require_admin_auth(authorization: str | None = Header(default=None)) -> None:
    """
    FastAPI dependency -- add via `Depends(require_admin_auth)` to any
    route or router that should require the admin API key. Raises
    `UnauthorizedError` (401) on a missing, malformed, or wrong key.
    Returns `None`; callers use this for its side effect (raise or not),
    not its return value.
    """
    expected = get_settings().ADMIN_API_KEY
    if not expected:
        raise UnauthorizedError("Admin API is not configured -- no ADMIN_API_KEY is set.")

    if not authorization or not authorization.startswith(_SCHEME_PREFIX):
        raise UnauthorizedError("Missing or malformed Authorization header.")

    provided = authorization[len(_SCHEME_PREFIX):]
    if not secrets.compare_digest(provided, expected):
        raise UnauthorizedError("Invalid admin API key.")
