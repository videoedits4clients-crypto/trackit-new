"""
License ORM model.

Represents one issued license row. Cryptographic verification of the
license remains entirely the desktop app's responsibility (Ed25519 in
`core/licensing.py`) — this backend never verifies or re-derives a
signature. It only records what was issued, its lifecycle status, and which
machines have activated it. `license_key` / `license_hash` are written once,
at creation, by whatever process issues the key (currently the desktop
keygen tooling) — they are treated here as immutable identity fields, not
values this backend generates.

`license_hash` is indexed (not unique) per the current spec: it exists for
fast/defense-in-depth lookups without always handling the raw key, and is
kept only as indexed rather than unique in case a future hashing scheme
allows recomputation/rotation without a hard uniqueness guarantee.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import LicenseStatus, LicenseTier
from app.models.mixins import TimestampMixin
from app.utils.time import utc_now

if TYPE_CHECKING:
    from app.models.activation import Activation
    from app.models.customer import Customer
    from app.models.license_event import LicenseEvent
    from app.models.machine import Machine


class License(TimestampMixin, Base):
    """A single issued license, owned by one customer, activated on N machines."""

    __tablename__ = "licenses"
    __table_args__ = (
        CheckConstraint("max_devices >= 1", name="ck_licenses_max_devices_positive"),
        CheckConstraint("current_devices >= 0", name="ck_licenses_current_devices_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    license_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    license_hash: Mapped[str] = mapped_column(String(128), index=True, nullable=False)

    tier: Mapped[LicenseTier] = mapped_column(
        SAEnum(LicenseTier, native_enum=False, length=16, create_constraint=True, name="ck_licenses_tier"),
        nullable=False,
    )
    status: Mapped[LicenseStatus] = mapped_column(
        SAEnum(LicenseStatus, native_enum=False, length=16, create_constraint=True, name="ck_licenses_status"),
        nullable=False,
        default=LicenseStatus.ACTIVE,
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True, nullable=False
    )

    max_devices: Mapped[int] = mapped_column(nullable=False)
    current_devices: Mapped[int] = mapped_column(nullable=False, default=0)

    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_validation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    customer: Mapped["Customer"] = relationship(back_populates="licenses")
    machines: Mapped[list["Machine"]] = relationship(
        back_populates="license", cascade="all, delete-orphan", passive_deletes=True
    )
    activations: Mapped[list["Activation"]] = relationship(
        back_populates="license", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list["LicenseEvent"]] = relationship(
        back_populates="license", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<License id={self.id} tier={self.tier.value} status={self.status.value}>"
