"""
Activation ORM model.

An immutable append-only log of every activation attempt (success or
failure) for a license/machine pair. There is deliberately no
`updated_at`, no soft-delete flag, and existing rows must never be
overwritten to record a new attempt — always INSERT a new row. See
`app.repositories.activation_repository` for the enforced-by-convention
guardrail around this.

Phase 4 addendum: `machine_id` is nullable. `Machine` rows represent real
registered devices only (never created for a rejected activation attempt),
but a rejection can happen before any machine is registered at all
(blacklisted key, wrong status, expired, device limit reached against a
fingerprint never seen before) -- `machine_id=None` is exactly that case.
When a failure happens against an *already-registered* device, the real
`machine_id` is still used (see `app.services.activation_service`).
`ondelete="CASCADE"` is unchanged: nothing hard-deletes a `Machine` row in
this or any prior phase (deactivate/release/reset are all soft `active`
toggles), so it stays dormant -- only nullability changed here.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.utils.time import utc_now

if TYPE_CHECKING:
    from app.models.license import License
    from app.models.machine import Machine


class Activation(Base):
    """A single, immutable record of one activation attempt."""

    __tablename__ = "activations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    license_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    machine_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("machines.id", ondelete="CASCADE"), index=True, nullable=True
    )

    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # 45 chars fits IPv6
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)

    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    success: Mapped[bool] = mapped_column(nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    license: Mapped["License"] = relationship(back_populates="activations")
    machine: Mapped["Machine | None"] = relationship(back_populates="activations")

    def __repr__(self) -> str:
        return f"<Activation id={self.id} license_id={self.license_id} success={self.success}>"
