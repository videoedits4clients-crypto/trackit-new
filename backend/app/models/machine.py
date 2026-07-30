"""
Machine ORM model.

One row per device that has activated a given license. `(license_id,
machine_fingerprint)` is unique — the same physical machine re-activating
the same license should update its existing row (bump `last_seen`), not
create a duplicate. A machine belongs to exactly one license; if the DB row
for a license is ever removed, its machines are removed with it
(`ondelete="CASCADE"`) since a machine record has no meaning independent of
the license it was activated against.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.utils.time import utc_now

if TYPE_CHECKING:
    from app.models.activation import Activation
    from app.models.license import License


class Machine(Base):
    """A device that has activated a license."""

    __tablename__ = "machines"
    __table_args__ = (
        UniqueConstraint("license_id", "machine_fingerprint", name="uq_machines_license_fingerprint"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    license_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE"), index=True, nullable=False
    )

    machine_fingerprint: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    computer_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    windows_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cpu_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    motherboard: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # The TrackIt desktop app's own version string (e.g. "43.0.0") reported by
    # this machine at last contact -- distinct from the `app_versions` table,
    # which is the server-side catalog of published releases.
    app_version: Mapped[str | None] = mapped_column(String(50), nullable=True)

    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)

    license: Mapped["License"] = relationship(back_populates="machines")
    activations: Mapped[list["Activation"]] = relationship(
        back_populates="machine", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<Machine id={self.id} license_id={self.license_id} fingerprint={self.machine_fingerprint[:12]}...>"
