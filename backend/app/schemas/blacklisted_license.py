"""Pydantic schemas for the BlacklistedLicense resource."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BlacklistedLicenseBase(BaseModel):
    license_key: str = Field(..., max_length=512)
    reason: str | None = None
    created_by: str | None = Field(default=None, max_length=200)


class BlacklistedLicenseCreate(BlacklistedLicenseBase):
    """Payload to add a license key to the blacklist."""


class BlacklistedLicenseUpdate(BaseModel):
    """
    Only `reason` is editable -- e.g. correcting a typo in the recorded
    justification. `license_key` and `created_by` identify who blacklisted
    what and are not meant to change after the fact.
    """

    reason: str | None = None


class BlacklistedLicenseRead(BlacklistedLicenseBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime


class BlacklistedLicenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_key: str
    reason: str | None
    created_at: datetime
