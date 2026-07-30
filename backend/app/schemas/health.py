"""Pydantic schema for the health-check endpoint's response body."""
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok", "degraded"])
    app_name: str
    version: str
    environment: str
    database: str = Field(..., examples=["ok", "unreachable"])
