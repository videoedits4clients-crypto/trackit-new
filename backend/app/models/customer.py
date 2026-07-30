"""
Customer ORM model.

A customer is the billing/identity record a license belongs to. Customers
are soft-deleted (`deleted_at`) rather than hard-deleted: `License.customer_id`
has `ondelete="RESTRICT"`, so the database itself refuses to hard-delete a
customer row that still has license rows attached. Soft delete is therefore
the only supported way to "remove" a customer while preserving license and
billing history for accounting/audit purposes.
"""
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.license import License


class Customer(TimestampMixin, Base):
    """A paying customer who owns zero or more licenses."""

    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)

    payment_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    payment_order_id: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Soft delete marker: NULL = active. See module docstring for why this
    # exists instead of a hard DELETE.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    licenses: Mapped[list["License"]] = relationship(
        back_populates="customer",
        cascade="save-update, merge",
    )

    def __repr__(self) -> str:
        return f"<Customer id={self.id} email={self.email!r}>"
