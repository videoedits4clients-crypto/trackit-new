"""
LicenseEvent ORM model.

An immutable, append-only audit trail: every important thing that happens
to a license (created, activated, blacklisted, refunded, ...) should produce
one row here. Never updated in place, and — unlike `Activation` — there is
no plausible "correction" use case for an audit ledger entry, so no `Update`
Pydantic schema exists for this table (see `app.schemas.license_event`).
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import LicenseEventType
from app.utils.time import utc_now

if TYPE_CHECKING:
    from app.models.license import License


class LicenseEvent(Base):
    """One immutable audit-log entry for a license."""

    __tablename__ = "license_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    license_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE"), index=True, nullable=False
    )

    event_type: Mapped[LicenseEventType] = mapped_column(
        SAEnum(
            LicenseEventType,
            native_enum=False,
            length=32,
            create_constraint=True,
            name="ck_license_events_event_type",
        ),
        nullable=False,
        index=True,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Mapped under a different Python attribute name than the DB column:
    # `metadata` is a reserved attribute on every SQLAlchemy declarative
    # class (`DeclarativeBase.metadata` is the schema's `MetaData` object),
    # so a mapped attribute literally named `metadata` raises
    # `InvalidRequestError` at class-definition time. The DB column is still
    # named `metadata` exactly as specified -- only the Python-side name
    # differs. Pydantic schemas mirror this with `Field(alias="metadata")`
    # so the JSON wire shape still says "metadata".
    event_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    license: Mapped["License"] = relationship(back_populates="events")

    def __repr__(self) -> str:
        return f"<LicenseEvent id={self.id} license_id={self.license_id} type={self.event_type.value}>"
