"""Pydantic schemas for the Machine resource."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MachineBase(BaseModel):
    computer_name: str | None = Field(default=None, max_length=255)
    windows_version: str | None = Field(default=None, max_length=100)
    cpu_name: str | None = Field(default=None, max_length=200)
    motherboard: str | None = Field(default=None, max_length=200)
    app_version: str | None = Field(default=None, max_length=50)


class MachineCreate(MachineBase):
    """Payload recording a machine's first activation attempt against a license."""

    license_id: UUID
    machine_fingerprint: str = Field(..., max_length=255)


class MachineUpdate(BaseModel):
    """
    Partial update for mutable fields only. `license_id` and
    `machine_fingerprint` together identify the row and are not editable --
    changing either would describe a different machine/license pairing, not
    an update to the existing one.
    """

    computer_name: str | None = Field(default=None, max_length=255)
    windows_version: str | None = Field(default=None, max_length=100)
    cpu_name: str | None = Field(default=None, max_length=200)
    motherboard: str | None = Field(default=None, max_length=200)
    app_version: str | None = Field(default=None, max_length=50)
    last_seen: datetime | None = None
    active: bool | None = None


class MachineRead(MachineBase):
    """Full internal representation, mirrors the ORM model exactly."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    machine_fingerprint: str
    first_seen: datetime
    last_seen: datetime
    active: bool


class MachineResponse(BaseModel):
    """
    API-safe projection. Omits low-level hardware identifiers (fingerprint,
    CPU, motherboard) -- useful for support/diagnostics, not routine API
    consumption.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    computer_name: str | None
    app_version: str | None
    active: bool
    last_seen: datetime
