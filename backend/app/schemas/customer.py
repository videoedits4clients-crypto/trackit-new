"""
Pydantic schemas for the Customer resource.

`Read` mirrors the ORM model exactly (via `from_attributes=True`) and is
meant for internal/admin use. `Response` is the trimmed, API-facing
projection -- it omits `payment_provider`/`payment_order_id`, which are
internal billing-reconciliation details, not something a typical API
consumer needs back.
"""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CustomerBase(BaseModel):
    name: str = Field(..., max_length=200)
    email: EmailStr = Field(..., max_length=320)
    country: str | None = Field(default=None, max_length=2, description="ISO 3166-1 alpha-2 code")
    payment_provider: str | None = Field(default=None, max_length=50)
    payment_order_id: str | None = Field(default=None, max_length=200)


class CustomerCreate(CustomerBase):
    """Payload to create a new customer."""


class CustomerUpdate(BaseModel):
    """Partial update -- every field optional; unset fields are left unchanged."""

    name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = Field(default=None, max_length=320)
    country: str | None = Field(default=None, max_length=2)
    payment_provider: str | None = Field(default=None, max_length=50)
    payment_order_id: str | None = Field(default=None, max_length=200)


class CustomerRead(CustomerBase):
    """Full internal representation, mirrors the ORM model."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CustomerResponse(BaseModel):
    """Trimmed, API-safe projection."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: EmailStr
    country: str | None
    created_at: datetime
