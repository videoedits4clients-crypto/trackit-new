"""
Health-check endpoint.

Used by Railway's health checks and any external uptime monitor to confirm
the service is up AND can reach its database — not just that the process is
alive. Deliberately has no auth and no business logic: it must keep working
even if every other subsystem is failing, so an operator can tell "the
process is up but the DB is down" apart from "the process is dead".
"""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("", response_model=HealthResponse, summary="Health check")
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()

    try:
        db.execute(text("SELECT 1"))
        database_status = "ok"
    except Exception:
        logger.exception("Health check database ping failed")
        database_status = "unreachable"

    return HealthResponse(
        status="ok" if database_status == "ok" else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        database=database_status,
    )
