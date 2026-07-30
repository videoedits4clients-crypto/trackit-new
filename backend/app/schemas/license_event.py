"""
Pydantic schemas for the LicenseEvent resource.

No `LicenseEventUpdate` schema is defined here, deliberately.
`license_events` is an immutable audit ledger -- unlike Activation, there is
no plausible "correction" use case (letting anyone edit *what event
happened* is exactly what an audit trail must prevent). If a recorded event
turns out to be wrong, the fix is a new corrective event (e.g.
`ADMIN_NOTE`), never editing history.

`event_metadata` uses DIFFERENT alias handling on the input side
(`Create`, built from client JSON) versus the output side (`Read`/
`Response`, built `from_attributes=True` off the ORM object) -- this is not
an oversight, it was required by a real bug found during verification:

Pydantic's `from_attributes` validation looks up a field's *alias* via
`getattr(obj, alias)` before falling back to the field name. If
`event_metadata` used `alias="metadata"` on a schema validated from the ORM
object, that lookup becomes `getattr(license_event, "metadata")` -- which
does not raise, it silently returns SQLAlchemy's reserved
`Base.metadata` (the schema's `MetaData` registry), not our JSON column.
That was reproduced directly (`LicenseEventResponse.model_validate(evt)`
raised because it received a `MetaData` object where a dict was expected).

The fix: `Create` (populated from a client-supplied JSON dict, where
`"metadata"` is just a plain key with no collision) keeps `alias="metadata"`.
`Read`/`Response` (populated from the ORM object) use the plain field name
for validation and only a `serialization_alias="metadata"` so the outgoing
JSON shape still says `"metadata"` without ever reading the attribute by
that name off the ORM instance.
"""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import LicenseEventType


class LicenseEventBase(BaseModel):
    """Shared shape for client-supplied input (JSON dict source -- no ORM collision risk)."""

    model_config = ConfigDict(populate_by_name=True)

    event_type: LicenseEventType
    description: str | None = None
    actor: str | None = Field(default=None, max_length=200)
    event_metadata: dict | None = Field(default=None, alias="metadata")


class LicenseEventCreate(LicenseEventBase):
    """Payload to append one event to a license's audit trail."""

    license_id: UUID


class LicenseEventRead(BaseModel):
    """
    Full internal representation, populated `from_attributes=True` off the
    ORM object. Does NOT inherit `LicenseEventBase`'s alias for
    `event_metadata` -- see module docstring for the collision this avoids.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    event_type: LicenseEventType
    description: str | None
    actor: str | None
    event_metadata: dict | None = Field(default=None, serialization_alias="metadata")
    created_at: datetime


class LicenseEventResponse(BaseModel):
    """API-safe projection. Same `event_metadata` handling as `LicenseEventRead`."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    license_id: UUID
    event_type: LicenseEventType
    description: str | None
    actor: str | None
    event_metadata: dict | None = Field(default=None, serialization_alias="metadata")
    created_at: datetime
