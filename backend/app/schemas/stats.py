"""Pydantic schema for the GET /stats dashboard summary endpoint."""
from pydantic import BaseModel


class StatsResponse(BaseModel):
    customers: int
    licenses: int
    active_licenses: int
    machines: int
    latest_version: str | None
