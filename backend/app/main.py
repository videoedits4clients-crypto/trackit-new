"""
FastAPI application entrypoint / composition root.

Builds the `FastAPI` app instance and wires together everything defined
elsewhere: logging, settings, CORS, global exception handlers, and the
versioned API router. Deliberately thin — this file should only ever grow
by one line per new cross-cutting concern; actual behavior belongs in
`app.core` / `app.api` / `app.services`.

Admin API authentication (`app.core.security.require_admin_auth`) is a
FastAPI dependency applied per-router/per-route in `app.api.v1.router` and
the individual endpoint modules, not a middleware registered here — see
that module's docstring for why.

Run locally with: `uvicorn app.main:app --reload`
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import setup_logging
from app.core.request_context import RequestIDMiddleware

setup_logging()
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "%s v%s starting up in '%s' mode",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )
    yield
    logger.info("%s shutting down", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# Order matters: Starlette's add_middleware() inserts each new middleware at
# the FRONT of its internal list, and wraps the stack such that whichever
# one was added LAST ends up OUTERMOST (runs first on the request, last on
# the response) -- verified directly against Starlette's
# `build_middleware_stack()` source, not assumed. Added in this order:
#
#   CORS -> RequestID
#
# ...to get this actual wrap order (outermost to innermost):
#
#   RequestID -> CORS -> routes
#
# RequestID outermost: every request/response carries a correlation ID
# regardless of what happens downstream. CORS next: it must see every
# request, including ones a route's `require_admin_auth` dependency will
# later reject with a 401, so a browser gets a proper CORS-headered error
# instead of an opaque CORS failure. (Milestone H removed the Auth
# middleware that used to sit between these two -- admin authentication is
# now a per-route dependency, not a cross-cutting middleware; see
# `app.core.security`.)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)

register_exception_handlers(app)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/", tags=["root"], summary="Service info")
def root() -> dict:
    """Minimal landing payload — confirms the service identity and points to /docs."""
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "docs": "/docs",
    }
