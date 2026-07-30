"""
Pydantic schemas for the desktop-facing activation flow.

Kept separate from `app.schemas.activation` (Phase 2's admin-facing
`ActivationCreate`/`Read`/`Response`, keyed by backend UUIDs) -- these are a
different shape entirely: the desktop app has a raw `license_key` string
and hardware info, never a backend `license_id`/`machine_id`.
"""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import LicenseStatus, LicenseTier


class ActivationRequest(BaseModel):
    """What the desktop app sends on every activation attempt and every subsequent check-in."""

    license_key: str = Field(..., max_length=512)
    machine_fingerprint: str = Field(..., max_length=255)
    computer_name: str | None = Field(default=None, max_length=255)
    windows_version: str | None = Field(default=None, max_length=100)
    cpu_name: str | None = Field(default=None, max_length=200)
    motherboard: str | None = Field(default=None, max_length=200)
    app_version: str | None = Field(default=None, max_length=50)


class ReleaseRequest(BaseModel):
    """Desktop-facing self-service "release seat" -- identifies the machine by key + fingerprint."""

    license_key: str = Field(..., max_length=512)
    machine_fingerprint: str = Field(..., max_length=255)


class LicenseSummary(BaseModel):
    """Just enough license state for the desktop app to cache locally after activating."""

    model_config = ConfigDict(from_attributes=True)

    tier: LicenseTier
    status: LicenseStatus
    max_devices: int
    current_devices: int
    expires_at: datetime | None


class ActivationResult(BaseModel):
    activated: bool
    machine_id: UUID
    license: LicenseSummary
