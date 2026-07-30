"""Pydantic schemas for the AppVersion resource (future auto-updater catalog)."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AppVersionBase(BaseModel):
    version: str = Field(..., max_length=50)
    minimum_supported: str | None = Field(default=None, max_length=50)
    download_url: str | None = Field(default=None, max_length=1000)
    release_notes: str | None = None
    is_latest: bool = False


class AppVersionCreate(AppVersionBase):
    """Payload to publish a new release."""


class AppVersionUpdate(BaseModel):
    """Partial update -- e.g. correcting release notes or toggling `is_latest`."""

    version: str | None = Field(default=None, max_length=50)
    minimum_supported: str | None = Field(default=None, max_length=50)
    download_url: str | None = Field(default=None, max_length=1000)
    release_notes: str | None = None
    is_latest: bool | None = None


class AppVersionRead(AppVersionBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    published_at: datetime


class AppVersionResponse(BaseModel):
    """
    Public projection meant to be consulted by the future desktop
    auto-updater. Nothing sensitive to trim here, so it mirrors `Read`.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: str
    minimum_supported: str | None
    download_url: str | None
    release_notes: str | None
    published_at: datetime
    is_latest: bool
