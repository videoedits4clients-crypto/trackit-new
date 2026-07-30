"""
Pydantic schemas for the Activation resource.

See `app.models.activation` -- this is an append-only audit log. The
`Update` schema here is intentionally narrow; read its docstring before
using it.

Phase 4 addendum: `machine_id` is `UUID | None` throughout, matching the
now-nullable column -- a rejected activation attempt against a
never-before-seen fingerprint has no `Machine` row to reference (`Machine`
rows are never created for rejected attempts, see
`app.services.activation_service`).
"""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ActivationBase(BaseModel):
    ip_address: str | None = Field(default=None, max_length=45)
    country: str | None = Field(default=None, max_length=2)
    success: bool
    failure_reason: str | None = Field(default=None, max_length=500)


class ActivationCreate(ActivationBase):
    """Payload recording one activation attempt. `activated_at` defaults server-side."""

    license_id: UUID
    machine_id: UUID | None = None


class ActivationUpdate(BaseModel):
    """
    Deliberately NOT a general-purpose update. Activations are an
    append-only audit log (see the ORM model's docstring) -- this only
    allows correcting `country`/`failure_reason` (e.g. a bad IP geolocation
    lookup), never `success`, which would let someone falsify what actually
    happened. Routine activation handling should always `create` a new row,
    never call this.
    """

    country: str | None = Field(default=None, max_length=2)
    failure_reason: str | None = Field(default=None, max_length=500)


class ActivationRead(ActivationBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    machine_id: UUID | None
    activated_at: datetime


class ActivationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    machine_id: UUID | None
    success: bool
    failure_reason: str | None
    activated_at: datetime
