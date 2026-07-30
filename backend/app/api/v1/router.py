"""
Aggregates every v1 endpoint router into a single `api_router`.

Kept separate from `app.main` so that adding a new resource later (e.g.
`licenses`) is a two-line change here — one import, one `include_router`
call — rather than a change to application startup/composition code.
"""
from fastapi import APIRouter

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

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(customers.router, prefix="/customers", tags=["customers"])
api_router.include_router(licenses.router, prefix="/licenses", tags=["licenses"])
api_router.include_router(machines.router, prefix="/machines", tags=["machines"])
api_router.include_router(app_versions.router, prefix="/versions", tags=["versions"])
api_router.include_router(blacklist.router, prefix="/blacklist", tags=["blacklist"])
api_router.include_router(
    license_events.router, prefix="/license-events", tags=["license-events"]
)
api_router.include_router(stats.router, prefix="/stats", tags=["stats"])
api_router.include_router(activations.router, prefix="/activations", tags=["activations"])
