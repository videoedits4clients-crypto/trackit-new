"""
BlacklistedLicense ORM model.

Stores `license_key` as a plain indexed string, deliberately NOT a foreign
key to `licenses.id`. A blacklist entry must be checkable independently of
whether a matching `licenses` row exists at all -- e.g. blocking a leaked or
guessed key that was never actually issued, or one whose original `licenses`
row has since been purged. Validation should always check this table by raw
key string, never via a join.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.utils.time import utc_now


class BlacklistedLicense(Base):
    """A license key that must always be rejected, regardless of `licenses` state."""

    __tablename__ = "blacklisted_licenses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    license_key: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    def __repr__(self) -> str:
        return f"<BlacklistedLicense id={self.id} license_key={self.license_key!r}>"
