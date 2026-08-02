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


class DeviceListRequest(BaseModel):
    """
    Self-service device list -- `machine_fingerprint` is the caller's OWN
    fingerprint, used only to mark which returned device is `is_current`,
    not to filter the list.
    """

    license_key: str = Field(..., max_length=512)
    machine_fingerprint: str = Field(..., max_length=255)


class DeviceInfo(BaseModel):
    """
    One active device on a license, for self-service display. Deliberately
    excludes `machine_fingerprint` -- the desktop app never needs another
    device's raw fingerprint, only enough to let a human recognize which
    machine is which (same "don't expose identifying secrets" convention
    as `Machine.__repr__`/`_event_metadata`). Always constructed explicitly
    (never via `model_validate` on a `Machine` row directly) since
    `is_current` isn't one of that model's own fields.
    """

    machine_id: UUID
    computer_name: str | None
    windows_version: str | None
    cpu_name: str | None
    app_version: str | None
    last_seen: datetime
    is_current: bool


class DeviceListResult(BaseModel):
    devices: list[DeviceInfo]


class DeviceReleaseRequest(BaseModel):
    """Self-service release of a specific device by its backend `machine_id`, authorized by license key."""

    license_key: str = Field(..., max_length=512)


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
