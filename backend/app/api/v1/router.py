"""
Aggregates every v1 endpoint router into a single `api_router`.

Kept separate from `app.main` so that adding a new resource later (e.g.
`licenses`) is a two-line change here — one import, one `include_router`
call — rather than a change to application startup/composition code.

Milestone H: `dependencies=[Depends(require_admin_auth)]` gates every route
on a router here, so it's the right place to require it for a fully-admin
resource in one line. `activations` and `app_versions` are NOT listed here
even though most of their routes are admin-only — each mixes in a
genuinely public, desktop-facing route (`POST /activations`,
`POST /activations/release`, `GET /versions/latest`), so those two apply
the dependency per-route instead, directly in their own endpoint modules.
"""
from fastapi import APIRouter, Depends

from app.api.v1.endpoints import (
    activations,
    app_versions,
    blacklist,
    customers,
    health,
    license_events,
    licenses,
    machines,
    stats,
)
from app.core.security import require_admin_auth

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(
    customers.router, prefix="/customers", tags=["customers"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(
    licenses.router, prefix="/licenses", tags=["licenses"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(
    machines.router, prefix="/machines", tags=["machines"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(app_versions.router, prefix="/versions", tags=["versions"])
api_router.include_router(
    blacklist.router, prefix="/blacklist", tags=["blacklist"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(
    license_events.router, prefix="/license-events", tags=["license-events"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(
    stats.router, prefix="/stats", tags=["stats"],
    dependencies=[Depends(require_admin_auth)],
)
api_router.include_router(activations.router, prefix="/activations", tags=["activations"])
